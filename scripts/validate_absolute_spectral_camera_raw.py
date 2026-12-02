#!/usr/bin/env python3
"""Validate the strict HDF5 spectral-radiance to photoelectron RAW path."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    import h5py
    import numpy as np
except (ImportError, ModuleNotFoundError):
    for candidate in (
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
    ):
        if not candidate or Path(candidate).resolve() == Path(sys.executable).resolve():
            continue
        if subprocess.run([candidate, "-c", "import h5py,numpy"], capture_output=True).returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
CONVERTER = ROOT / "Blackhole" / "scripts" / "spectral_hdf5_to_camera_raw.py"


def load_converter() -> Any:
    spec = importlib.util.spec_from_file_location("spectral_hdf5_to_camera_raw", CONVERTER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {CONVERTER}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir", default="/private/tmp/bh_absolute_spectral_camera_raw")
    return p.parse_args()


def write_fixture(
    path: Path,
    wavelength: np.ndarray,
    radiance: np.ndarray,
    qe_r: np.ndarray,
    qe_g: np.ndarray,
    qe_b: np.ndarray,
    transmission: np.ndarray,
    *,
    radiance_unit: str = "W m-2 sr-1 m-1",
    wavelength_unit: str = "m",
    absolute_flux_claim: bool = True,
    calibration_status: str = "analytic-si-model-v1",
    calibration_provenance: str = "analytic constant-spectrum SI fixture v2",
    coordinate_system: str = "observer-local-orthonormal-rest-frame-v1",
) -> None:
    with h5py.File(path, "w") as f:
        f.attrs["provenance"] = "analytic constant-spectrum validation fixture"
        f.attrs["observerFrame"] = "local orthonormal event frame"
        f.attrs["absoluteFluxClaimAllowed"] = absolute_flux_claim
        f.attrs["radianceCalibrationStatus"] = calibration_status
        f.attrs["radianceCalibrationProvenance"] = calibration_provenance
        ds = f.create_dataset("radiance_lambda", data=radiance)
        ds.attrs["unit"] = radiance_unit
        ds.attrs["frame"] = "observer-rest-frame"
        ds.attrs["spectral_density"] = "per-unit-wavelength"
        ds.attrs["radiometric_quantity"] = "spectral-radiance"
        ds.attrs["solid_angle_unit"] = "sr"
        ds.attrs["angular_sample_semantics"] = "chief-ray-specific-intensity-v1"
        ds.attrs["coordinate_system"] = coordinate_system
        ds = f.create_dataset("wavelength_m", data=wavelength)
        ds.attrs["unit"] = wavelength_unit
        sensor = f.create_group("sensor")
        for name, value in (("qe_r", qe_r), ("qe_g", qe_g), ("qe_b", qe_b)):
            ds = sensor.create_dataset(name, data=value)
            ds.attrs["unit"] = "1"
        optics = f.create_group("optics")
        ds = optics.create_dataset("transmission", data=transmission)
        ds.attrs["unit"] = "1"


def main() -> None:
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cv = load_converter()

    height, width, n_lambda = 128, 128, 65
    wavelength = np.linspace(400e-9, 700e-9, n_lambda, dtype=np.float64)
    f_number = 2.8
    pixel_pitch = 4.5e-6
    shutter = 0.01
    transmission_value = 0.8
    target_qe1_electrons = 2400.0
    etendue = math.pi * pixel_pitch**2 / (4.0 * f_number**2 + 1.0)
    photon_integral = 0.5 * (wavelength[-1] ** 2 - wavelength[0] ** 2) / (
        cv.PLANCK_J_S * cv.LIGHT_M_S
    )
    constant_radiance = target_qe1_electrons / (
        etendue * shutter * transmission_value * photon_integral
    )
    radiance = np.full(
        (height, width, n_lambda), constant_radiance, dtype=np.float64
    )
    qe_values = {"R": 0.6, "G": 0.4, "B": 0.2}
    qes = {key: np.full(n_lambda, value) for key, value in qe_values.items()}
    transmission = np.full(n_lambda, transmission_value)

    fixture = out_dir / "constant_spectral_radiance.h5"
    raw_path = out_dir / "absolute_bayer_rggb_u16.raw"
    write_fixture(
        fixture,
        wavelength,
        radiance,
        qes["R"],
        qes["G"],
        qes["B"],
        transmission,
    )
    base = cv.SensorConfig(
        f_number=f_number,
        pixel_pitch_m=pixel_pitch,
        shutter_proper_seconds=shutter,
        full_well_electrons=100000.0,
        read_noise_electrons_rms=0.0,
        dark_current_electrons_per_second=0.0,
        conversion_gain_electrons_per_adu_iso100=1.0,
        iso=100.0,
        adc_bits=16,
        black_level_adu=128,
        shot_noise=False,
        seed=20260712,
        realization_mode="expectation",
    )
    meta = cv.convert(fixture, raw_path, cv.DatasetNames(), base)
    raw_chunked_path = out_dir / "absolute_bayer_rggb_u16_chunk7.raw"
    meta_chunked = cv.convert(
        fixture,
        raw_chunked_path,
        cv.DatasetNames(),
        base,
        None,
        None,
        7,
    )
    expected = np.fromfile(str(raw_path) + ".expected_e.f32", dtype="<f4").reshape(
        height, width
    )
    measured = np.fromfile(str(raw_path) + ".measured_e.f32", dtype="<f4").reshape(
        height, width
    )
    digital = np.fromfile(raw_path, dtype="<u2").reshape(height, width)
    expected_chunked = np.fromfile(
        str(raw_chunked_path) + ".expected_e.f32", dtype="<f4"
    ).reshape(height, width)
    digital_chunked = np.fromfile(raw_chunked_path, dtype="<u2").reshape(
        height, width
    )

    analytic_by_channel = {
        channel: target_qe1_electrons * qe for channel, qe in qe_values.items()
    }
    masks = {
        "R": (slice(0, None, 2), slice(0, None, 2)),
        "G0": (slice(0, None, 2), slice(1, None, 2)),
        "G1": (slice(1, None, 2), slice(0, None, 2)),
        "B": (slice(1, None, 2), slice(1, None, 2)),
    }
    channel_means = {
        "R": float(np.mean(expected[masks["R"]])),
        "G0": float(np.mean(expected[masks["G0"]])),
        "G1": float(np.mean(expected[masks["G1"]])),
        "B": float(np.mean(expected[masks["B"]])),
    }
    analytic_errors = {
        "R": abs(channel_means["R"] - analytic_by_channel["R"])
        / analytic_by_channel["R"],
        "G0": abs(channel_means["G0"] - analytic_by_channel["G"])
        / analytic_by_channel["G"],
        "G1": abs(channel_means["G1"] - analytic_by_channel["G"])
        / analytic_by_channel["G"],
        "B": abs(channel_means["B"] - analytic_by_channel["B"])
        / analytic_by_channel["B"],
    }

    loaded = cv.load_calibrated_spectral_input(fixture, cv.DatasetNames())
    loaded_radiance, loaded_wavelength, loaded_qes, loaded_transmission, _ = loaded

    def channel_mean(config: Any, channel: str = "G") -> float:
        values = cv.expected_channel_electrons(
            loaded_radiance,
            loaded_wavelength,
            loaded_qes,
            loaded_transmission,
            config,
        )
        return float(np.mean(values[channel]))

    shutter2 = cv.SensorConfig(**{**base.__dict__, "shutter_proper_seconds": 2.0 * shutter})
    fnumber2 = cv.SensorConfig(**{**base.__dict__, "f_number": 2.0 * f_number})
    pitch2 = cv.SensorConfig(**{**base.__dict__, "pixel_pitch_m": 2.0 * pixel_pitch})
    base_mean = channel_mean(base)
    scaling = {
        "shutter2_ratio": channel_mean(shutter2) / base_mean,
        "fnumber2_ratio": channel_mean(fnumber2) / base_mean,
        "pitch2_ratio": channel_mean(pitch2) / base_mean,
    }
    finite_cone_fnumber2_expected = (
        4.0 * f_number**2 + 1.0
    ) / (16.0 * f_number**2 + 1.0)
    legacy_config = cv.SensorConfig(
        **{**base.__dict__, "etendue_model": cv.ETENDUE_PARAXIAL_LEGACY}
    )
    legacy_etendue_ratio = channel_mean(legacy_config) / base_mean
    legacy_etendue_ratio_expected = (
        4.0 * f_number**2 + 1.0
    ) / (4.0 * f_number**2)
    legacy_raw = out_dir / "legacy_paraxial_reproduction.raw"
    legacy_meta = cv.convert(
        fixture, legacy_raw, cv.DatasetNames(), legacy_config
    )

    iso200 = cv.SensorConfig(**{**base.__dict__, "iso": 200.0})
    measured100, digital100, _ = cv.realize_sensor(expected, base)
    measured200, digital200, _ = cv.realize_sensor(expected, iso200)
    signal100 = digital100.astype(np.float64) - base.black_level_adu
    signal200 = digital200.astype(np.float64) - iso200.black_level_adu
    active_iso = signal100 > 0.0
    iso_signal_ratio = float(np.mean(signal200[active_iso] / signal100[active_iso]))
    iso_electron_max_abs = float(np.max(np.abs(measured200 - measured100)))

    poisson_expected = np.full((512, 512), 400.0, dtype=np.float64)
    poisson_config = cv.SensorConfig(
        **{
            **base.__dict__,
            "full_well_electrons": 1.0e9,
            "black_level_adu": 0,
            "shot_noise": True,
            "seed": 424242,
            "realization_mode": "stochastic",
        }
    )
    poisson_measured, _, _ = cv.realize_sensor(poisson_expected, poisson_config)
    poisson_mean_rel = abs(float(np.mean(poisson_measured)) - 400.0) / 400.0
    poisson_variance_rel = abs(float(np.var(poisson_measured)) - 400.0) / 400.0

    # Mutation witness for the old ordering: if read noise is added before a
    # [0, full-well] clip, a black frame acquires a positive bias and loses its
    # negative tail.  Correct post-capacity read noise remains zero-mean and is
    # encoded around black level.
    black_expected = np.zeros((1024, 1024), dtype=np.float64)
    read_config = cv.SensorConfig(
        **{
            **base.__dict__,
            "full_well_electrons": 100.0,
            "read_noise_electrons_rms": 5.0,
            "shot_noise": False,
            "realization_mode": "stochastic",
            "seed": 551122,
        }
    )
    read_result = cv.realize_sensor_detailed(black_expected, read_config)
    read_mean = float(np.mean(read_result.measured_electron_equivalent))
    read_negative_fraction = float(
        np.mean(read_result.measured_electron_equivalent < 0.0)
    )
    old_preclip_read_mutant = np.clip(
        np.random.default_rng(read_config.seed).normal(
            0.0, read_config.read_noise_electrons_rms, size=black_expected.shape
        ),
        0.0,
        read_config.full_well_electrons,
    )
    old_preclip_read_mean = float(np.mean(old_preclip_read_mutant))

    saturated_expected = np.full((512, 512), 120.0, dtype=np.float64)
    saturated_result = cv.realize_sensor_detailed(saturated_expected, read_config)
    saturation_charge_exact = bool(
        np.all(saturated_result.collected_charge_electrons == 100.0)
    )
    post_read_over_full_well_fraction = float(
        np.mean(saturated_result.measured_electron_equivalent > 100.0)
    )
    post_read_under_full_well_fraction = float(
        np.mean(saturated_result.measured_electron_equivalent < 100.0)
    )

    expectation_a = cv.SensorConfig(
        **{
            **base.__dict__,
            "shot_noise": True,
            "read_noise_electrons_rms": 12.0,
            "prnu_sigma": 0.2,
            "dsnu_electrons_rms": 3.0,
            "dark_current_electrons_per_second": 70.0,
            "realization_mode": "expectation",
            "seed": 1,
        }
    )
    expectation_b = cv.SensorConfig(**{**expectation_a.__dict__, "seed": 999999})
    expectation_result_a = cv.realize_sensor_detailed(expected, expectation_a)
    expectation_result_b = cv.realize_sensor_detailed(expected, expectation_b)
    expectation_seed_exact = bool(
        np.array_equal(
            expectation_result_a.measured_electron_equivalent,
            expectation_result_b.measured_electron_equivalent,
        )
        and np.array_equal(expectation_result_a.digital, expectation_result_b.digital)
    )

    malformed = out_dir / "invalid_missing_radiance_unit.h5"
    write_fixture(
        malformed,
        wavelength,
        radiance[:2, :2, :],
        qes["R"],
        qes["G"],
        qes["B"],
        transmission,
        radiance_unit="",
    )
    strict_reject_message = ""
    try:
        cv.load_calibrated_spectral_input(malformed, cv.DatasetNames())
    except ValueError as exc:
        strict_reject_message = str(exc)

    uncalibrated = out_dir / "invalid_uncalibrated_absolute_source.h5"
    write_fixture(
        uncalibrated,
        wavelength,
        radiance[:2, :2, :],
        qes["R"],
        qes["G"],
        qes["B"],
        transmission,
        absolute_flux_claim=False,
    )
    uncalibrated_reject_message = ""
    try:
        cv.load_calibrated_spectral_input(uncalibrated, cv.DatasetNames())
    except ValueError as exc:
        uncalibrated_reject_message = str(exc)

    wrong_coordinates = out_dir / "invalid_radiance_coordinates.h5"
    write_fixture(
        wrong_coordinates,
        wavelength,
        radiance[:2, :2, :],
        qes["R"],
        qes["G"],
        qes["B"],
        transmission,
        coordinate_system="unspecified",
    )
    coordinate_reject_message = ""
    try:
        cv.load_calibrated_spectral_input(wrong_coordinates, cv.DatasetNames())
    except ValueError as exc:
        coordinate_reject_message = str(exc)

    artifacts = meta.get("artifacts", {})
    artifact_hashes_valid = bool(artifacts) and all(
        Path(str(row.get("path", ""))).is_file()
        and int(row.get("bytes", -1))
        == Path(str(row.get("path", ""))).stat().st_size
        and row.get("sha256")
        == cv.sha256_file(Path(str(row.get("path", ""))))
        for row in artifacts.values()
    )
    ledger = meta.get("photonElectronLedger", {})

    expected_digital = np.rint(expected + base.black_level_adu).astype(np.uint16)
    gates = {
        "metadata_allows_absolute_claim_only_on_strict_path": meta.get(
            "absoluteFluxClaimAllowed"
        )
        is True
        and meta.get("scientificPromotion") is False
        and legacy_meta.get("absoluteFluxClaimAllowed") is False,
        "metadata_uses_observer_proper_shutter": math.isclose(
            float(meta.get("observerProperShutterSeconds", 0.0)), shutter
        ),
        "metadata_forbids_percentile_calibration": "no frame-percentile calibration"
        in meta.get("contract", []),
        "analytic_integral_matches": max(analytic_errors.values()) < 2.0e-6,
        "rggb_channel_mapping_matches": math.isclose(
            channel_means["G0"], channel_means["G1"], rel_tol=0.0, abs_tol=1.0e-7
        )
        and channel_means["R"] > channel_means["G0"] > channel_means["B"],
        "deterministic_measured_equals_expected": bool(
            np.allclose(measured, expected, rtol=0.0, atol=2.0e-4)
        ),
        "deterministic_adc_matches_explicit_gain": bool(
            np.array_equal(digital, expected_digital)
        ),
        "shutter_scales_linearly": abs(scaling["shutter2_ratio"] - 2.0) < 1.0e-12,
        "finite_cone_f_number_scaling": abs(
            scaling["fnumber2_ratio"] - finite_cone_fnumber2_expected
        )
        < 1.0e-12,
        "finite_cone_differs_from_legacy_paraxial": abs(
            legacy_etendue_ratio - legacy_etendue_ratio_expected
        )
        < 1.0e-12
        and legacy_etendue_ratio > 1.0,
        "pixel_pitch_scales_as_area": abs(scaling["pitch2_ratio"] - 4.0) < 1.0e-12,
        "iso_does_not_change_electrons": iso_electron_max_abs == 0.0,
        "iso_applies_post_collection_gain": abs(iso_signal_ratio - 2.0) < 2.0e-3,
        "poisson_mean_matches_expectation": poisson_mean_rel < 0.01,
        "poisson_variance_matches_expectation": poisson_variance_rel < 0.02,
        "read_noise_is_post_full_well_and_unbiased": abs(read_mean) < 0.03
        and 0.495 < read_negative_fraction < 0.505
        and old_preclip_read_mean > 1.9,
        "read_noise_does_not_consume_charge_capacity": saturation_charge_exact
        and post_read_over_full_well_fraction > 0.49
        and post_read_under_full_well_fraction > 0.49,
        "expectation_mode_is_seed_independent_and_draw_free": expectation_seed_exact
        and expectation_result_a.audit.get("randomDrawsApplied") is False
        and expectation_result_b.audit.get("randomDrawsApplied") is False,
        "missing_unit_hard_rejected": "unit must be exactly" in strict_reject_message,
        "uncalibrated_source_hard_rejected": "absoluteFluxClaimAllowed=true"
        in uncalibrated_reject_message,
        "ambiguous_coordinate_system_hard_rejected": "coordinate_system"
        in coordinate_reject_message,
        "audit_artifacts_are_hash_bound": artifact_hashes_valid,
        "energy_photon_electron_ledger_closes": all(
            ledger.get("identities", {}).values()
        )
        and math.isclose(
            float(ledger.get("signalPhotoelectronsExpected", math.nan)),
            float(np.sum(expected, dtype=np.float64)),
            rel_tol=2.0e-15,
            abs_tol=0.0,
        )
        and math.isclose(
            float(ledger.get("transmittedRadiantEnergyJ", math.nan))
            / float(ledger.get("incidentRadiantEnergyJ", math.nan)),
            transmission_value,
            rel_tol=2.0e-14,
            abs_tol=0.0,
        )
        and math.isclose(
            float(ledger.get("transmittedPhotonsExpected", math.nan))
            / float(ledger.get("incidentPhotonsExpected", math.nan)),
            transmission_value,
            rel_tol=2.0e-14,
            abs_tol=0.0,
        ),
        "streamed_chunking_is_byte_stable": meta.get("spectralIntegrationMode")
        == "streamed-row-blocks"
        and meta_chunked.get("spectralChunkRows") == 7
        and np.array_equal(expected_chunked, expected)
        and np.array_equal(digital_chunked, digital),
        "streaming_temporary_budget_is_bounded": int(
            meta.get("spectralPeakTemporaryBytesEstimate", 1 << 62)
        )
        <= 128 * 1024 * 1024,
        "output_sizes_match": raw_path.stat().st_size == height * width * 2
        and Path(str(raw_path) + ".expected_e.f32").stat().st_size
        == height * width * 4
        and Path(str(raw_path) + ".measured_e.f32").stat().st_size
        == height * width * 4
        and Path(str(raw_path) + ".collected_charge_e.f32").stat().st_size
        == height * width * 4,
    }
    report = {
        "benchmark": "absolute HDF5 spectral camera RAW",
        "passed": all(gates.values()),
        "scientificPromotion": False,
        "absoluteFluxClaimScope": (
            "admitted SI chief-ray radiance through an ideal circular-pupil "
            "distant-radiance on-axis sensor model"
        ),
        "externalReferenceScope": {
            "pbrtV4SensorRadiometryUsed": False,
            "reason": (
                "the pinned project pbrt probe validates camera rays and "
                "importance/PDF geometry, not common scene-to-film spectral "
                "irradiance or measured sensor electronics"
            ),
            "independentReferenceUsed": (
                "binary64 analytic finite-cone radiometry, h-nu conversion, "
                "Poisson statistics, and ordering mutations"
            ),
        },
        "converter": str(CONVERTER),
        "fixture": str(fixture),
        "outputs": {
            "raw": str(raw_path),
            "metadata": str(raw_path) + ".json",
            "expectedElectrons": str(raw_path) + ".expected_e.f32",
            "collectedChargeElectrons": str(raw_path)
            + ".collected_charge_e.f32",
            "measuredElectrons": str(raw_path) + ".measured_e.f32",
        },
        "gates": gates,
        "analytic": {
            "constantRadianceW_m2_sr_m": constant_radiance,
            "targetElectronsAtQE1": target_qe1_electrons,
            "channelMeans": channel_means,
            "channelExpected": analytic_by_channel,
            "relativeErrors": analytic_errors,
        },
        "scaling": scaling,
        "finiteCone": {
            "etendueM2Sr": etendue,
            "fNumber2ExpectedRatio": finite_cone_fnumber2_expected,
            "legacyParaxialToFiniteConeRatio": legacy_etendue_ratio,
            "legacyParaxialToFiniteConeExpectedRatio": legacy_etendue_ratio_expected,
        },
        "iso": {
            "electronMaxAbsDifference": iso_electron_max_abs,
            "digitalSignalRatioISO200To100": iso_signal_ratio,
        },
        "poisson": {
            "expectedMeanVariance": 400.0,
            "sampleMean": float(np.mean(poisson_measured)),
            "sampleVariance": float(np.var(poisson_measured)),
            "meanRelativeError": poisson_mean_rel,
            "varianceRelativeError": poisson_variance_rel,
        },
        "readNoiseOrdering": {
            "correctPostCapacityMeanElectrons": read_mean,
            "correctPostCapacityNegativeFraction": read_negative_fraction,
            "oldPreCapacityClipMutantMeanElectrons": old_preclip_read_mean,
            "saturatedCollectedChargeExactlyFullWell": saturation_charge_exact,
            "postReadOverFullWellFraction": post_read_over_full_well_fraction,
            "postReadUnderFullWellFraction": post_read_under_full_well_fraction,
        },
        "expectationMode": {
            "seedIndependentByteExact": expectation_seed_exact,
            "randomDrawsApplied": expectation_result_a.audit.get(
                "randomDrawsApplied"
            ),
        },
        "strictRejectMessages": {
            "missingRadianceUnit": strict_reject_message,
            "uncalibratedSource": uncalibrated_reject_message,
            "coordinateSystem": coordinate_reject_message,
        },
        "photonElectronLedger": ledger,
        "artifacts": artifacts,
        "streaming": {
            "automaticChunkRows": meta.get("spectralChunkRows"),
            "explicitChunkRows": meta_chunked.get("spectralChunkRows"),
            "peakTemporaryBytesEstimate": meta.get(
                "spectralPeakTemporaryBytesEstimate"
            ),
        },
        "scope": [
            "validates calibrated spectral input through CFA electrons and ADC",
            "does not validate a measured commercial sensor",
            "finite circular acceptance cone is exact only on axis",
            "field-angle vignetting/cos^4, finite-aperture ray launch, diffraction, microlenses, charge diffusion, correlated read noise, and rolling shutter remain out of scope",
            "scientificPromotion=false even when an absolute SI photon ledger is admitted",
        ],
    }
    report_path = out_dir / "absolute_spectral_camera_raw_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
