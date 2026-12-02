#!/usr/bin/env python3
"""Convert calibrated spectral radiance in HDF5 to an absolute Bayer RAW.

This is the strict sensor path.  Unlike ``linear32_to_camera_raw.py`` it never
infers a white point from the image and it never treats display RGB as a photon
spectrum.  The input must contain observer-frame spectral radiance and explicit
optics/sensor response curves on the same wavelength grid.

Required HDF5 datasets (names are configurable):

* ``/radiance_lambda``: ``[height, width, wavelength]`` float array,
  unit attribute exactly ``W m-2 sr-1 m-1``;
* ``/wavelength_m``: strictly increasing wavelength in metres, unit ``m``;
* ``/sensor/qe_r``, ``qe_g``, ``qe_b``: quantum efficiency in ``[0, 1]``;
* ``/optics/transmission``: dimensionless throughput in ``[0, 1]``.

The radiance dataset must additionally identify spectral radiance about each
pixel's chief ray in the observer-local orthonormal rest frame, with steradian
as its angular measure.  The file must opt in to an admitted analytic-SI or
measured-SI-traceable calibration and provide non-empty provenance.  Unit text
alone is not sufficient to enable an absolute photon claim.

The strict on-axis photoelectron expectation is

    N_e = p^2 pi sin^2(arctan(1/(2 N_f))) * Delta_tau
          * integral L_lambda T(lambda) QE(lambda) lambda/(h c) d lambda.

``Delta_tau`` is observer proper shutter time.  Shot/dark/read noise and the
electronic ISO gain are applied only after this expectation is formed. Photon
and dark charge is clipped by full well before read noise is added; read noise
therefore cannot consume charge capacity and its negative tail is not silently
clipped at zero.  The output is a little-endian uint16 RGGB mosaic plus JSON
provenance and float32 charge/electron audit buffers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import h5py
import numpy as np


PLANCK_J_S = 6.62607015e-34
LIGHT_M_S = 299792458.0
RADIANCE_UNIT = "W m-2 sr-1 m-1"
WAVELENGTH_UNIT = "m"
DIMENSIONLESS_UNIT = "1"
OBSERVER_RADIANCE_FRAME = "observer-rest-frame"
SPECTRAL_DENSITY_CONVENTION = "per-unit-wavelength"
MODEL_VERSION = "absolute_spectral_camera_raw_v2"
RADIOMETRIC_QUANTITY = "spectral-radiance"
SOLID_ANGLE_UNIT = "sr"
ANGULAR_SAMPLE_SEMANTICS = "chief-ray-specific-intensity-v1"
RADIANCE_COORDINATE_SYSTEM = "observer-local-orthonormal-rest-frame-v1"
CALIBRATION_STATUSES = frozenset(
    {"analytic-si-model-v1", "measured-si-traceable-v1"}
)
ETENDUE_FINITE_CONE = "finite-cone-on-axis-v1"
ETENDUE_PARAXIAL_LEGACY = "paraxial-on-axis-legacy-v1"


@dataclass(frozen=True)
class SensorConfig:
    f_number: float
    pixel_pitch_m: float
    shutter_proper_seconds: float
    full_well_electrons: float
    read_noise_electrons_rms: float
    dark_current_electrons_per_second: float
    conversion_gain_electrons_per_adu_iso100: float
    iso: float
    adc_bits: int
    black_level_adu: int
    shot_noise: bool
    seed: int
    prnu_sigma: float = 0.0
    dsnu_electrons_rms: float = 0.0
    realization_mode: str = "stochastic"
    etendue_model: str = ETENDUE_FINITE_CONE

    def validate(self) -> None:
        positive = {
            "f-number": self.f_number,
            "pixel pitch": self.pixel_pitch_m,
            "observer proper shutter": self.shutter_proper_seconds,
            "full well": self.full_well_electrons,
            "conversion gain": self.conversion_gain_electrons_per_adu_iso100,
            "ISO": self.iso,
        }
        for name, value in positive.items():
            if not math.isfinite(value) or value <= 0.0:
                raise ValueError(f"{name} must be finite and > 0")
        nonnegative = {
            "read noise": self.read_noise_electrons_rms,
            "dark current": self.dark_current_electrons_per_second,
            "PRNU sigma": self.prnu_sigma,
            "DSNU": self.dsnu_electrons_rms,
        }
        for name, value in nonnegative.items():
            if not math.isfinite(value) or value < 0.0:
                raise ValueError(f"{name} must be finite and >= 0")
        if not 8 <= self.adc_bits <= 16:
            raise ValueError("adc bits must be in [8, 16]")
        max_adu = (1 << self.adc_bits) - 1
        if not 0 <= self.black_level_adu < max_adu:
            raise ValueError("black level must be inside the ADC range")
        if self.realization_mode not in {"expectation", "stochastic"}:
            raise ValueError("realization mode must be 'expectation' or 'stochastic'")
        if self.etendue_model not in {
            ETENDUE_FINITE_CONE,
            ETENDUE_PARAXIAL_LEGACY,
        }:
            raise ValueError("unsupported pixel etendue model")


@dataclass(frozen=True)
class SensorRealization:
    """Separated charge/readout stages for one sensor exposure."""

    collected_charge_electrons: np.ndarray
    measured_electron_equivalent: np.ndarray
    digital: np.ndarray
    audit: dict[str, float | str | bool]


@dataclass(frozen=True)
class DatasetNames:
    radiance: str = "/radiance_lambda"
    wavelength: str = "/wavelength_m"
    qe_r: str = "/sensor/qe_r"
    qe_g: str = "/sensor/qe_g"
    qe_b: str = "/sensor/qe_b"
    transmission: str = "/optics/transmission"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input-hdf5", required=True)
    p.add_argument("--output-raw", required=True)
    p.add_argument("--radiance-dataset", default=DatasetNames.radiance)
    p.add_argument("--wavelength-dataset", default=DatasetNames.wavelength)
    p.add_argument("--qe-r-dataset", default=DatasetNames.qe_r)
    p.add_argument("--qe-g-dataset", default=DatasetNames.qe_g)
    p.add_argument("--qe-b-dataset", default=DatasetNames.qe_b)
    p.add_argument("--transmission-dataset", default=DatasetNames.transmission)
    p.add_argument("--f-number", type=float, required=True)
    p.add_argument("--pixel-pitch-m", type=float, required=True)
    p.add_argument("--shutter-proper-seconds", type=float, required=True)
    p.add_argument("--sensor-full-well-electrons", type=float, required=True)
    p.add_argument("--sensor-read-noise-electrons", type=float, default=0.0)
    p.add_argument("--sensor-dark-current-electrons-per-second", type=float, default=0.0)
    p.add_argument("--sensor-conversion-gain-electrons-per-adu-iso100", type=float, required=True)
    p.add_argument("--sensor-iso", type=float, default=100.0)
    p.add_argument("--sensor-adc-bits", type=int, default=16)
    p.add_argument("--sensor-black-level-adu", type=int, default=512)
    p.add_argument("--sensor-shot-noise", choices=["off", "on"], default="on")
    p.add_argument(
        "--sensor-realization-mode",
        choices=["expectation", "stochastic"],
        default="stochastic",
        help=(
            "expectation emits the deterministic mean without random draws; "
            "stochastic realizes the configured PRNU/DSNU/shot/read terms"
        ),
    )
    p.add_argument(
        "--etendue-model",
        choices=[ETENDUE_FINITE_CONE, ETENDUE_PARAXIAL_LEGACY],
        default=ETENDUE_FINITE_CONE,
        help=(
            "finite-cone-on-axis-v1 is the strict radiometric path; the old "
            "paraxial model is reproduction-only and forbids an absolute-flux claim"
        ),
    )
    p.add_argument("--sensor-seed", type=int, default=1729)
    p.add_argument("--sensor-prnu-sigma", type=float, default=0.0)
    p.add_argument("--sensor-dsnu-electrons", type=float, default=0.0)
    p.add_argument("--expected-electrons-out", default="")
    p.add_argument("--measured-electrons-out", default="")
    p.add_argument("--collected-charge-out", default="")
    p.add_argument(
        "--chunk-rows",
        type=int,
        default=0,
        help="spectral rows per integration block; 0 selects a <=128 MiB temporary budget",
    )
    return p.parse_args()


def _unit(dataset: h5py.Dataset) -> str:
    value = dataset.attrs.get("unit", "")
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="strict")
    return str(value).strip()


def _vector(
    file: h5py.File,
    name: str,
    n: int,
    label: str,
    expected_unit: str | None = None,
) -> np.ndarray:
    if name not in file:
        raise ValueError(f"missing required {label} dataset: {name}")
    value = np.asarray(file[name][...], dtype=np.float64)
    if value.shape != (n,):
        raise ValueError(f"{label} must have shape ({n},), got {value.shape}")
    if not np.all(np.isfinite(value)):
        raise ValueError(f"{label} contains non-finite values")
    if expected_unit is not None and _unit(file[name]) != expected_unit:
        raise ValueError(
            f"{label} unit must be exactly '{expected_unit}', got '{_unit(file[name])}'"
        )
    return value


def _inspect_calibrated_spectral_file(
    f: h5py.File, names: DatasetNames
) -> tuple[h5py.Dataset, np.ndarray, dict[str, np.ndarray], np.ndarray, dict[str, Any]]:
    if names.radiance not in f:
        raise ValueError(f"missing required spectral-radiance dataset: {names.radiance}")
    radiance_ds = f[names.radiance]
    if radiance_ds.ndim != 3:
        raise ValueError("spectral radiance must have shape [height, width, wavelength]")
    if _unit(radiance_ds) != RADIANCE_UNIT:
        raise ValueError(
            f"spectral radiance unit must be exactly '{RADIANCE_UNIT}', got '{_unit(radiance_ds)}'"
        )
    frame = radiance_ds.attrs.get("frame", "")
    if isinstance(frame, bytes):
        frame = frame.decode("utf-8", errors="strict")
    if str(frame).strip() != OBSERVER_RADIANCE_FRAME:
        raise ValueError(
            "spectral radiance frame must be exactly "
            f"'{OBSERVER_RADIANCE_FRAME}', got '{str(frame).strip()}'"
        )
    density_convention = radiance_ds.attrs.get("spectral_density", "")
    if isinstance(density_convention, bytes):
        density_convention = density_convention.decode("utf-8", errors="strict")
    if str(density_convention).strip() != SPECTRAL_DENSITY_CONVENTION:
        raise ValueError(
            "spectral density convention must be exactly "
            f"'{SPECTRAL_DENSITY_CONVENTION}', got '{str(density_convention).strip()}'"
        )
    required_radiance_attrs = {
        "radiometric_quantity": RADIOMETRIC_QUANTITY,
        "solid_angle_unit": SOLID_ANGLE_UNIT,
        "angular_sample_semantics": ANGULAR_SAMPLE_SEMANTICS,
        "coordinate_system": RADIANCE_COORDINATE_SYSTEM,
    }
    for key, expected in required_radiance_attrs.items():
        value = radiance_ds.attrs.get(key, "")
        if isinstance(value, bytes):
            value = value.decode("utf-8", errors="strict")
        if str(value).strip() != expected:
            raise ValueError(
                f"spectral radiance {key} must be exactly '{expected}', "
                f"got '{str(value).strip()}'"
            )

    absolute_allowed = f.attrs.get("absoluteFluxClaimAllowed", False)
    if isinstance(absolute_allowed, np.generic):
        absolute_allowed = absolute_allowed.item()
    if absolute_allowed is not True and absolute_allowed != 1:
        raise ValueError(
            "source HDF5 must explicitly set absoluteFluxClaimAllowed=true"
        )
    calibration_status = f.attrs.get("radianceCalibrationStatus", "")
    if isinstance(calibration_status, bytes):
        calibration_status = calibration_status.decode("utf-8", errors="strict")
    calibration_status = str(calibration_status).strip()
    if calibration_status not in CALIBRATION_STATUSES:
        raise ValueError(
            "radianceCalibrationStatus must identify an admitted analytic SI "
            "model or measured SI-traceable calibration"
        )
    calibration_provenance = f.attrs.get("radianceCalibrationProvenance", "")
    if isinstance(calibration_provenance, bytes):
        calibration_provenance = calibration_provenance.decode(
            "utf-8", errors="strict"
        )
    if not str(calibration_provenance).strip():
        raise ValueError("radianceCalibrationProvenance must be non-empty")

    n_lambda = radiance_ds.shape[2]
    if n_lambda < 2:
        raise ValueError("at least two wavelength samples are required")
    wavelength = _vector(f, names.wavelength, n_lambda, "wavelength")
    wavelength_ds = f[names.wavelength]
    if _unit(wavelength_ds) != WAVELENGTH_UNIT:
        raise ValueError(
            f"wavelength unit must be exactly '{WAVELENGTH_UNIT}', got '{_unit(wavelength_ds)}'"
        )
    if np.any(wavelength <= 0.0) or np.any(np.diff(wavelength) <= 0.0):
        raise ValueError("wavelength_m must be positive and strictly increasing")

    qes = {
        "R": _vector(f, names.qe_r, n_lambda, "red QE", DIMENSIONLESS_UNIT),
        "G": _vector(f, names.qe_g, n_lambda, "green QE", DIMENSIONLESS_UNIT),
        "B": _vector(f, names.qe_b, n_lambda, "blue QE", DIMENSIONLESS_UNIT),
    }
    for channel, qe in qes.items():
        if np.any(qe < 0.0) or np.any(qe > 1.0):
            raise ValueError(f"{channel} quantum efficiency must be in [0, 1]")
    transmission = _vector(
        f,
        names.transmission,
        n_lambda,
        "optics transmission",
        DIMENSIONLESS_UNIT,
    )
    if np.any(transmission < 0.0) or np.any(transmission > 1.0):
        raise ValueError("optics transmission must be in [0, 1]")

    source_attrs: dict[str, Any] = {}
    for key, value in f.attrs.items():
        if isinstance(value, bytes):
            value = value.decode("utf-8", errors="replace")
        if isinstance(value, np.generic):
            value = value.item()
        if isinstance(value, (str, int, float, bool)) or value is None:
            source_attrs[str(key)] = value
    return radiance_ds, wavelength, qes, transmission, source_attrs


def pixel_etendue_m2_sr(config: SensorConfig) -> float:
    """On-axis pixel etendue under the declared ideal circular pupil model."""
    config.validate()
    if config.etendue_model == ETENDUE_FINITE_CONE:
        # Integral of cos(theta) dOmega over a circular cone with
        # tan(alpha)=1/(2N): pi sin(alpha)^2 = pi/(4N^2+1).
        return (
            math.pi
            * config.pixel_pitch_m**2
            / (4.0 * config.f_number**2 + 1.0)
        )
    return math.pi * config.pixel_pitch_m**2 / (4.0 * config.f_number**2)


def load_calibrated_spectral_input(
    path: Path, names: DatasetNames
) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray], np.ndarray, dict[str, Any]]:
    """Load a small/reference fixture fully; production conversion streams."""
    with h5py.File(path, "r") as f:
        radiance_ds, wavelength, qes, transmission, source_attrs = (
            _inspect_calibrated_spectral_file(f, names)
        )
        radiance = np.asarray(radiance_ds[...], dtype=np.float64)
    if not np.all(np.isfinite(radiance)) or np.any(radiance < 0.0):
        raise ValueError("spectral radiance must be finite and non-negative")
    return radiance, wavelength, qes, transmission, source_attrs


def trapezoid_weights(x: np.ndarray) -> np.ndarray:
    if x.ndim != 1 or x.size < 2 or np.any(np.diff(x) <= 0.0):
        raise ValueError("trapezoid grid must be one-dimensional and strictly increasing")
    w = np.empty_like(x, dtype=np.float64)
    w[0] = 0.5 * (x[1] - x[0])
    w[-1] = 0.5 * (x[-1] - x[-2])
    if x.size > 2:
        w[1:-1] = 0.5 * (x[2:] - x[:-2])
    return w


def expected_channel_electrons(
    radiance: np.ndarray,
    wavelength_m: np.ndarray,
    qes: dict[str, np.ndarray],
    transmission: np.ndarray,
    config: SensorConfig,
) -> dict[str, np.ndarray]:
    config.validate()
    weights = trapezoid_weights(wavelength_m)
    etendue_m2_sr = pixel_etendue_m2_sr(config)
    common = (
        weights
        * transmission
        * wavelength_m
        / (PLANCK_J_S * LIGHT_M_S)
        * etendue_m2_sr
        * config.shutter_proper_seconds
    )
    result: dict[str, np.ndarray] = {}
    for channel, qe in qes.items():
        value = np.tensordot(radiance, common * qe, axes=([2], [0]))
        if not np.all(np.isfinite(value)) or np.any(value < -1e-10):
            raise ValueError(f"computed {channel} electron expectation is invalid")
        result[channel] = np.maximum(value, 0.0)
    return result


def rggb_from_channels(channels: dict[str, np.ndarray]) -> np.ndarray:
    shape = channels["R"].shape
    if channels["G"].shape != shape or channels["B"].shape != shape:
        raise ValueError("channel electron images have inconsistent shapes")
    raw = np.empty(shape, dtype=np.float64)
    raw[0::2, 0::2] = channels["R"][0::2, 0::2]
    raw[0::2, 1::2] = channels["G"][0::2, 1::2]
    raw[1::2, 0::2] = channels["G"][1::2, 0::2]
    raw[1::2, 1::2] = channels["B"][1::2, 1::2]
    return raw


def stream_rggb_expected_electrons(
    path: Path,
    names: DatasetNames,
    config: SensorConfig,
    chunk_rows: int = 0,
) -> tuple[
    np.ndarray,
    np.ndarray,
    dict[str, np.ndarray],
    np.ndarray,
    dict[str, Any],
    int,
    int,
    dict[str, float],
]:
    """Integrate the spectral cube without loading it all into memory."""
    config.validate()
    with h5py.File(path, "r") as f:
        radiance_ds, wavelength, qes, transmission, source_attrs = (
            _inspect_calibrated_spectral_file(f, names)
        )
        height, width, n_lambda = radiance_ds.shape
        if height <= 0 or width <= 0:
            raise ValueError("spectral radiance image dimensions must be positive")
        bytes_per_row_estimate = max(width * n_lambda * 8 * 2, 1)
        auto_chunk_rows = max(
            1, min(height, (128 * 1024 * 1024) // bytes_per_row_estimate)
        )
        resolved_chunk_rows = (
            auto_chunk_rows
            if chunk_rows <= 0
            else min(max(chunk_rows, 1), height)
        )
        peak_temporary_bytes_estimate = resolved_chunk_rows * bytes_per_row_estimate

        weights = trapezoid_weights(wavelength)
        etendue_m2_sr = pixel_etendue_m2_sr(config)
        common = (
            weights
            * transmission
            * wavelength
            / (PLANCK_J_S * LIGHT_M_S)
            * etendue_m2_sr
            * config.shutter_proper_seconds
        )
        coefficients = {channel: common * qe for channel, qe in qes.items()}
        incident_energy_coefficient = (
            weights * etendue_m2_sr * config.shutter_proper_seconds
        )
        transmitted_energy_coefficient = (
            incident_energy_coefficient * transmission
        )
        incident_photon_coefficient = (
            incident_energy_coefficient
            * wavelength
            / (PLANCK_J_S * LIGHT_M_S)
        )
        transmitted_photon_coefficient = (
            incident_photon_coefficient * transmission
        )
        expected = np.empty((height, width), dtype=np.float64)
        optical_ledger = {
            "incidentRadiantEnergyJ": 0.0,
            "transmittedRadiantEnergyJ": 0.0,
            "incidentPhotonsExpected": 0.0,
            "transmittedPhotonsExpected": 0.0,
        }

        for y0 in range(0, height, resolved_chunk_rows):
            y1 = min(y0 + resolved_chunk_rows, height)
            radiance = np.asarray(radiance_ds[y0:y1, :, :], dtype=np.float64)
            if not np.all(np.isfinite(radiance)) or np.any(radiance < 0.0):
                raise ValueError("spectral radiance must be finite and non-negative")
            optical_ledger["incidentRadiantEnergyJ"] += float(
                np.sum(
                    np.tensordot(
                        radiance, incident_energy_coefficient, axes=([2], [0])
                    ),
                    dtype=np.float64,
                )
            )
            optical_ledger["transmittedRadiantEnergyJ"] += float(
                np.sum(
                    np.tensordot(
                        radiance, transmitted_energy_coefficient, axes=([2], [0])
                    ),
                    dtype=np.float64,
                )
            )
            optical_ledger["incidentPhotonsExpected"] += float(
                np.sum(
                    np.tensordot(
                        radiance, incident_photon_coefficient, axes=([2], [0])
                    ),
                    dtype=np.float64,
                )
            )
            optical_ledger["transmittedPhotonsExpected"] += float(
                np.sum(
                    np.tensordot(
                        radiance, transmitted_photon_coefficient, axes=([2], [0])
                    ),
                    dtype=np.float64,
                )
            )
            target = expected[y0:y1, :]
            even_row = y0 & 1
            odd_row = 1 - even_row
            for channel in ("R", "G", "B"):
                value = np.tensordot(radiance, coefficients[channel], axes=([2], [0]))
                if not np.all(np.isfinite(value)) or np.any(value < -1e-10):
                    raise ValueError(f"computed {channel} electron expectation is invalid")
                value = np.maximum(value, 0.0)
                if channel == "R":
                    target[even_row::2, 0::2] = value[even_row::2, 0::2]
                elif channel == "G":
                    target[even_row::2, 1::2] = value[even_row::2, 1::2]
                    target[odd_row::2, 0::2] = value[odd_row::2, 0::2]
                else:
                    target[odd_row::2, 1::2] = value[odd_row::2, 1::2]

    return (
        expected,
        wavelength,
        qes,
        transmission,
        source_attrs,
        resolved_chunk_rows,
        peak_temporary_bytes_estimate,
        {
            **optical_ledger,
            "signalPhotoelectronsExpected": float(
                np.sum(expected, dtype=np.float64)
            ),
        },
    )


def realize_sensor_detailed(
    expected_electrons: np.ndarray, config: SensorConfig
) -> SensorRealization:
    """Realize charge collection and readout without conflating the stages.

    The ordering is signal/dark expectation (including PRNU/DSNU when a
    stochastic realization is requested), signal and dark Poisson draws,
    full-well clipping of collected charge, read noise, then electronic gain,
    black level, and ADC clipping.  Read noise is an electron-equivalent
    readout perturbation; it neither consumes full-well capacity nor has its
    negative tail clipped at zero before the black level is applied.
    """
    config.validate()
    expected = np.asarray(expected_electrons, dtype=np.float64)
    if not np.all(np.isfinite(expected)) or np.any(expected < 0.0):
        raise ValueError("expected signal electrons must be finite and non-negative")

    stochastic = config.realization_mode == "stochastic"
    rng = np.random.default_rng(config.seed)
    response = np.ones(expected.shape, dtype=np.float64)
    if stochastic and config.prnu_sigma > 0.0:
        response += rng.normal(0.0, config.prnu_sigma, size=response.shape)
        response = np.maximum(response, 0.0)
    signal_expectation = expected * response

    dark_mean = (
        config.dark_current_electrons_per_second
        * config.shutter_proper_seconds
    )
    dark_expectation = np.full(expected.shape, dark_mean, dtype=np.float64)
    if stochastic and config.dsnu_electrons_rms > 0.0:
        # DSNU is fixed-pattern variation in the dark-signal expectation, so it
        # belongs before dark shot noise and charge capacity.  A Gaussian
        # approximation is truncated only where it would imply negative dark
        # expectation.
        dark_expectation += rng.normal(
            0.0, config.dsnu_electrons_rms, size=expected.shape
        )
        dark_expectation = np.maximum(dark_expectation, 0.0)

    if stochastic and config.shot_noise:
        signal_charge = rng.poisson(signal_expectation).astype(np.float64)
        dark_charge = rng.poisson(dark_expectation).astype(np.float64)
    else:
        signal_charge = signal_expectation.copy()
        dark_charge = dark_expectation.copy()
    charge_before_full_well = signal_charge + dark_charge
    collected_charge = np.minimum(
        charge_before_full_well, config.full_well_electrons
    )

    read_noise = np.zeros(expected.shape, dtype=np.float64)
    if stochastic and config.read_noise_electrons_rms > 0.0:
        read_noise = rng.normal(
            0.0, config.read_noise_electrons_rms, size=expected.shape
        )
    measured = collected_charge + read_noise

    iso_gain = config.iso / 100.0
    max_adu = (1 << config.adc_bits) - 1
    signal_adu = (
        measured
        * iso_gain
        / config.conversion_gain_electrons_per_adu_iso100
    )
    unquantized_adu = config.black_level_adu + signal_adu
    digital = np.clip(np.rint(unquantized_adu), 0, max_adu).astype("<u2")
    clipped_charge = charge_before_full_well - collected_charge
    audit: dict[str, float | str | bool] = {
        "realizationMode": config.realization_mode,
        "randomDrawsApplied": stochastic,
        "shotNoiseDrawn": stochastic and config.shot_noise,
        "readNoiseDrawn": stochastic and config.read_noise_electrons_rms > 0.0,
        "isoGain": float(iso_gain),
        "maxADU": float(max_adu),
        "darkExpectationElectronsPerPixelNominal": float(dark_mean),
        "signalExpectationElectronsSumAfterPRNU": float(
            np.sum(signal_expectation, dtype=np.float64)
        ),
        "prnuResponseMean": float(np.mean(response)),
        "prnuResponseVariance": float(np.var(response)),
        "darkExpectationElectronsSumAfterDSNU": float(
            np.sum(dark_expectation, dtype=np.float64)
        ),
        "dsnuDarkExpectationOffsetElectronsSum": float(
            np.sum(dark_expectation - dark_mean, dtype=np.float64)
        ),
        "signalChargeElectronsSumBeforeFullWell": float(
            np.sum(signal_charge, dtype=np.float64)
        ),
        "signalShotResidualElectronsSum": float(
            np.sum(signal_charge - signal_expectation, dtype=np.float64)
        ),
        "darkChargeElectronsSumBeforeFullWell": float(
            np.sum(dark_charge, dtype=np.float64)
        ),
        "darkShotResidualElectronsSum": float(
            np.sum(dark_charge - dark_expectation, dtype=np.float64)
        ),
        "modeledSignalShotVarianceElectrons2": float(
            np.sum(signal_expectation, dtype=np.float64)
            if config.shot_noise
            else 0.0
        ),
        "modeledDarkShotVarianceElectrons2": float(
            np.sum(dark_expectation, dtype=np.float64)
            if config.shot_noise
            else 0.0
        ),
        "modeledReadNoiseVarianceElectrons2": float(
            expected.size * config.read_noise_electrons_rms**2
        ),
        "modeledPRNUVarianceElectrons2": float(
            config.prnu_sigma**2
            * np.sum(expected * expected, dtype=np.float64)
        ),
        "modeledDSNUVarianceElectrons2": float(
            expected.size * config.dsnu_electrons_rms**2
        ),
        "chargeElectronsSumBeforeFullWell": float(
            np.sum(charge_before_full_well, dtype=np.float64)
        ),
        "chargeElectronsSumAfterFullWell": float(
            np.sum(collected_charge, dtype=np.float64)
        ),
        "fullWellClippedElectronsSum": float(
            np.sum(clipped_charge, dtype=np.float64)
        ),
        "fullWellClippedFraction": float(
            np.mean(charge_before_full_well > config.full_well_electrons)
        ),
        "readNoiseElectronEquivalentSum": float(
            np.sum(read_noise, dtype=np.float64)
        ),
        "readNoiseElectronEquivalentMean": float(np.mean(read_noise)),
        "readNoiseElectronEquivalentVariance": float(np.var(read_noise)),
        "postReadElectronEquivalentSum": float(
            np.sum(measured, dtype=np.float64)
        ),
        "postReadNegativeFraction": float(np.mean(measured < 0.0)),
        "adcLowClippedFraction": float(np.mean(unquantized_adu < 0.0)),
        "adcHighClippedFraction": float(np.mean(unquantized_adu > max_adu)),
        # Compatibility key: historically this reported only high clipping.
        "adcClippedFraction": float(np.mean(unquantized_adu > max_adu)),
    }
    return SensorRealization(collected_charge, measured, digital, audit)


def realize_sensor(
    expected_electrons: np.ndarray, config: SensorConfig
) -> tuple[np.ndarray, np.ndarray, dict[str, float | str | bool]]:
    """Compatibility wrapper returning post-read electron-equivalent values."""
    result = realize_sensor_detailed(expected_electrons, config)
    return result.measured_electron_equivalent, result.digital, result.audit


def array_stats(value: np.ndarray) -> dict[str, float]:
    return {
        "min": float(np.min(value)),
        "max": float(np.max(value)),
        "mean": float(np.mean(value)),
        "variance": float(np.var(value)),
        "p50": float(np.percentile(value, 50.0)),
        "p99": float(np.percentile(value, 99.0)),
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def convert(
    input_path: Path,
    output_path: Path,
    names: DatasetNames,
    config: SensorConfig,
    expected_path: Path | None = None,
    measured_path: Path | None = None,
    chunk_rows: int = 0,
    collected_path: Path | None = None,
) -> dict[str, Any]:
    config.validate()
    (
        expected,
        wavelength,
        qes,
        transmission,
        source_attrs,
        resolved_chunk_rows,
        peak_temporary_bytes_estimate,
        optical_ledger,
    ) = stream_rggb_expected_electrons(
        input_path, names, config, chunk_rows
    )
    realization = realize_sensor_detailed(expected, config)
    collected = realization.collected_charge_electrons
    measured = realization.measured_electron_equivalent
    digital = realization.digital
    sensor_audit = realization.audit

    output_path.parent.mkdir(parents=True, exist_ok=True)
    digital.tofile(output_path)
    expected_path = expected_path or Path(str(output_path) + ".expected_e.f32")
    measured_path = measured_path or Path(str(output_path) + ".measured_e.f32")
    collected_path = collected_path or Path(
        str(output_path) + ".collected_charge_e.f32"
    )
    expected.astype("<f4").tofile(expected_path)
    collected.astype("<f4").tofile(collected_path)
    measured.astype("<f4").tofile(measured_path)

    etendue = pixel_etendue_m2_sr(config)
    max_adu = (1 << config.adc_bits) - 1
    strict_absolute_claim = config.etendue_model == ETENDUE_FINITE_CONE
    artifacts = {
        "raw": {
            "path": str(output_path),
            "bytes": output_path.stat().st_size,
            "sha256": sha256_file(output_path),
        },
        "expectedElectronsFloat32": {
            "path": str(expected_path),
            "bytes": expected_path.stat().st_size,
            "sha256": sha256_file(expected_path),
        },
        "collectedChargeElectronsFloat32": {
            "path": str(collected_path),
            "bytes": collected_path.stat().st_size,
            "sha256": sha256_file(collected_path),
        },
        "measuredElectronEquivalentFloat32": {
            "path": str(measured_path),
            "bytes": measured_path.stat().st_size,
            "sha256": sha256_file(measured_path),
        },
    }
    def ledger_leq(lhs: float, rhs: float) -> bool:
        tolerance = 64.0 * np.finfo(np.float64).eps * max(abs(rhs), 1.0)
        return bool(lhs <= rhs + tolerance)

    photon_electron_ledger: dict[str, Any] = {
        **optical_ledger,
        "darkElectronsExpectedNominal": float(
            config.dark_current_electrons_per_second
            * config.shutter_proper_seconds
            * expected.size
        ),
        "chargeElectronsCollectedAfterFullWell": sensor_audit[
            "chargeElectronsSumAfterFullWell"
        ],
        "chargeElectronsLostToFullWell": sensor_audit[
            "fullWellClippedElectronsSum"
        ],
        "readNoiseElectronEquivalentSum": sensor_audit[
            "readNoiseElectronEquivalentSum"
        ],
        "postReadElectronEquivalentSum": sensor_audit[
            "postReadElectronEquivalentSum"
        ],
        "electronToIncidentPhotonRatio": (
            optical_ledger["signalPhotoelectronsExpected"]
            / max(optical_ledger["incidentPhotonsExpected"], 1.0e-300)
        ),
        "electronToTransmittedPhotonRatio": (
            optical_ledger["signalPhotoelectronsExpected"]
            / max(optical_ledger["transmittedPhotonsExpected"], 1.0e-300)
        ),
        "ledgerInequalityRoundoffTolerance": (
            "64*binary64_epsilon*max(abs(rhs),1)"
        ),
        "identities": {
            "transmittedEnergyLEIncidentEnergy": ledger_leq(
                optical_ledger["transmittedRadiantEnergyJ"],
                optical_ledger["incidentRadiantEnergyJ"],
            ),
            "transmittedPhotonsLEIncidentPhotons": ledger_leq(
                optical_ledger["transmittedPhotonsExpected"],
                optical_ledger["incidentPhotonsExpected"],
            ),
            "photoelectronsLETransmittedPhotons": ledger_leq(
                optical_ledger["signalPhotoelectronsExpected"],
                optical_ledger["transmittedPhotonsExpected"],
            ),
        },
    }
    meta: dict[str, Any] = {
        "version": MODEL_VERSION,
        "kind": "absolute-spectral-sensor-adc-raw",
        "absoluteFluxClaimAllowed": strict_absolute_claim,
        "scientificPromotion": False,
        "commercialCameraClaimAllowed": False,
        "format": "bayer-rggb-u16",
        "dtype": "uint16-le",
        "cfaPattern": "RGGB",
        "width": int(digital.shape[1]),
        "height": int(digital.shape[0]),
        "samplesPerPixel": 1,
        "byteCount": int(output_path.stat().st_size),
        "sourceHDF5": str(input_path),
        "sourceHDF5SHA256": sha256_file(input_path),
        "sourceAttrs": source_attrs,
        "datasets": {
            "radiance": names.radiance,
            "wavelength": names.wavelength,
            "qeR": names.qe_r,
            "qeG": names.qe_g,
            "qeB": names.qe_b,
            "transmission": names.transmission,
        },
        "radianceUnit": RADIANCE_UNIT,
        "radianceFrame": OBSERVER_RADIANCE_FRAME,
        "radiometricQuantity": RADIOMETRIC_QUANTITY,
        "radianceCoordinateSystem": RADIANCE_COORDINATE_SYSTEM,
        "angularSampleSemantics": ANGULAR_SAMPLE_SEMANTICS,
        "solidAngleUnit": SOLID_ANGLE_UNIT,
        "spectralDensityConvention": SPECTRAL_DENSITY_CONVENTION,
        "upstreamRadianceCalibration": {
            "status": source_attrs.get("radianceCalibrationStatus"),
            "provenance": source_attrs.get("radianceCalibrationProvenance"),
            "converterVerifiedCalibrationValues": False,
            "converterVerifiedContractMetadata": True,
        },
        "wavelengthUnit": WAVELENGTH_UNIT,
        "wavelengthSamples": int(wavelength.size),
        "wavelengthMinM": float(wavelength[0]),
        "wavelengthMaxM": float(wavelength[-1]),
        "photoelectronEquation": (
            "p^2*pi*sin(arctan(1/(2*N_f)))^2*Delta_tau*"
            "integral(L_lambda*T*QE*lambda/(h*c) d_lambda)"
            if strict_absolute_claim
            else "pi*p^2/(4*N_f^2)*Delta_tau*integral(L_lambda*T*QE*lambda/(h*c) d_lambda)"
        ),
        "integrationRule": "trapezoidal on strictly increasing wavelength_m",
        "spectralIntegrationMode": "streamed-row-blocks",
        "spectralChunkRows": resolved_chunk_rows,
        "spectralPeakTemporaryBytesEstimate": peak_temporary_bytes_estimate,
        "observerProperShutterSeconds": config.shutter_proper_seconds,
        "fNumber": config.f_number,
        "pixelPitchM": config.pixel_pitch_m,
        "pixelAreaM2": config.pixel_pitch_m**2,
        "etendueModel": config.etendue_model,
        "opticalGeometryModel": "ideal-circular-pupil-distant-radiance-on-axis-v1",
        "acceptanceConeFrame": "axisymmetric about each pixel chief ray in the observer local rest space",
        "radianceUniformAcrossAcceptanceConeAssumption": True,
        "absoluteApertureAreaKnown": False,
        "fNumberSufficientForDeclaredIdealRadianceEtendue": True,
        "onAxisAcceptanceConeHalfAngleRadians": math.atan(
            1.0 / (2.0 * config.f_number)
        ),
        "onAxisPixelEtendueM2Sr": etendue,
        "paraxialPixelEtendueM2Sr": (
            math.pi
            * config.pixel_pitch_m**2
            / (4.0 * config.f_number**2)
        ),
        "sensor": {
            "fullWellElectrons": config.full_well_electrons,
            "readNoiseElectronsRMS": config.read_noise_electrons_rms,
            "darkCurrentElectronsPerSecond": config.dark_current_electrons_per_second,
            "conversionGainElectronsPerADUAtISO100": config.conversion_gain_electrons_per_adu_iso100,
            "iso": config.iso,
            "isoAppliedAfterPhotonCollection": True,
            "adcBits": config.adc_bits,
            "blackLevelADU": config.black_level_adu,
            "whiteLevelADU": max_adu,
            "shotNoise": "poisson" if config.shot_noise else "off",
            "realizationMode": config.realization_mode,
            "noiseOrder": (
                "signal/dark expectation->PRNU/DSNU->signal/dark Poisson->"
                "full-well charge clip->read noise->ISO/electronic gain->"
                "black level->ADC"
            ),
            "readNoiseConsumesFullWell": False,
            "readNoiseNegativeTailPreBlackLevelClipped": False,
            "seed": config.seed,
            "prnuSigma": config.prnu_sigma,
            "dsnuElectronsRMS": config.dsnu_electrons_rms,
            **sensor_audit,
        },
        "outputs": {key: value["path"] for key, value in artifacts.items()},
        "artifacts": artifacts,
        "photonElectronLedger": photon_electron_ledger,
        "expectedElectronStats": array_stats(expected),
        "collectedChargeElectronStats": array_stats(collected),
        "measuredElectronStats": array_stats(measured),
        "digitalStats": array_stats(digital.astype(np.float64)),
        "scope": {
            "onAxisOnly": True,
            "paraxialOnAxis": config.etendue_model == ETENDUE_PARAXIAL_LEGACY,
            "finiteAcceptanceCone": strict_absolute_claim,
            "radianceUniformAcrossAcceptanceConeAssumption": True,
            "fieldAngleCos4": False,
            "microlensAngularResponse": False,
            "chargeDiffusion": False,
            "demosaic": False,
            "rollingShutter": False,
            "measuredLensTransmission": False,
            "measuredSensorQE": False,
            "finiteApertureRayLaunch": False,
            "wavelengthDependentDiffraction": False,
        },
        "contract": [
            "observer-frame spectral radiance only",
            "wavelength-dependent CFA QE",
            "observer proper shutter time",
            "finite-cone on-axis pixel etendue on the strict path",
            "charge full-well clipping before read noise",
            "deterministic expectation and stochastic realization are distinct",
            "ISO applied after photoelectron collection",
            "no frame-percentile calibration",
            "no display RGB to spectrum inversion",
            "no demosaic, tone map, display gamma, bloom, or cinematic layer",
        ],
        "claimLimitations": [
            "scientificPromotion=false: this is an idealized sensor bridge, not a measured instrument calibration",
            "only the on-axis acceptance cone is modeled; field-angle cos^4 falloff is absent",
            "one chief-ray radiance sample is treated as uniform over its ideal pupil acceptance cone; finite-aperture geodesic sampling is absent",
            "microlenses, angular QE, charge diffusion/crosstalk, hot/dead pixels, rolling shutter, and correlated read noise are absent",
            "finite-aperture production ray launch, aberrations, vignetting, polarization response, and wavelength-dependent diffraction are absent",
        ],
    }
    Path(str(output_path) + ".json").write_text(
        json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8"
    )
    return meta


def main() -> None:
    args = parse_args()
    names = DatasetNames(
        radiance=args.radiance_dataset,
        wavelength=args.wavelength_dataset,
        qe_r=args.qe_r_dataset,
        qe_g=args.qe_g_dataset,
        qe_b=args.qe_b_dataset,
        transmission=args.transmission_dataset,
    )
    config = SensorConfig(
        f_number=args.f_number,
        pixel_pitch_m=args.pixel_pitch_m,
        shutter_proper_seconds=args.shutter_proper_seconds,
        full_well_electrons=args.sensor_full_well_electrons,
        read_noise_electrons_rms=args.sensor_read_noise_electrons,
        dark_current_electrons_per_second=args.sensor_dark_current_electrons_per_second,
        conversion_gain_electrons_per_adu_iso100=args.sensor_conversion_gain_electrons_per_adu_iso100,
        iso=args.sensor_iso,
        adc_bits=args.sensor_adc_bits,
        black_level_adu=args.sensor_black_level_adu,
        shot_noise=args.sensor_shot_noise == "on",
        seed=args.sensor_seed,
        prnu_sigma=args.sensor_prnu_sigma,
        dsnu_electrons_rms=args.sensor_dsnu_electrons,
        realization_mode=args.sensor_realization_mode,
        etendue_model=args.etendue_model,
    )
    output = Path(args.output_raw)
    meta = convert(
        Path(args.input_hdf5),
        output,
        names,
        config,
        Path(args.expected_electrons_out) if args.expected_electrons_out else None,
        Path(args.measured_electrons_out) if args.measured_electrons_out else None,
        args.chunk_rows,
        Path(args.collected_charge_out) if args.collected_charge_out else None,
    )
    print(f"camera_raw={output}")
    print(f"camera_raw_meta={output}.json")
    print(f"absolute_flux_claim_allowed={str(meta['absoluteFluxClaimAllowed']).lower()}")


if __name__ == "__main__":
    main()
