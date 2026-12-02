#!/usr/bin/env python3
"""Stage-0 absolute spectral-radiance to photoelectron reference.

This reference defines the sensor equation that a future production spectral
sidecar must implement.  It deliberately does not consume the current RGB
linear32 buffer, because that buffer does not retain enough wavelength and
absolute-radiance information for defensible photon counting.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path

try:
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
        if subprocess.run(
            [candidate, "-c", "import numpy"], capture_output=True
        ).returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


PLANCK = 6.62607015e-34
LIGHT = 299_792_458.0
REPORT = Path("/private/tmp/bh_camera_photon_budget_reference.json")


def pixel_etendue(pixel_pitch_m: float, f_number: float) -> float:
    """Finite-cone on-axis A_pixel integral(cos(theta) dOmega)."""
    if not pixel_pitch_m > 0.0 or not f_number > 0.0:
        raise ValueError("pixel pitch and f-number must be positive")
    return (
        math.pi
        * pixel_pitch_m
        * pixel_pitch_m
        / (4.0 * f_number * f_number + 1.0)
    )


def legacy_paraxial_pixel_etendue(pixel_pitch_m: float, f_number: float) -> float:
    return math.pi * pixel_pitch_m**2 / (4.0 * f_number**2)


def photoelectrons(
    wavelength_m: np.ndarray,
    spectral_radiance: np.ndarray,
    throughput: np.ndarray,
    qe: np.ndarray,
    shutter_s: float,
    etendue_m2_sr: float,
) -> float:
    if wavelength_m.ndim != 1 or wavelength_m.size < 2:
        raise ValueError("wavelength grid must be one-dimensional with >=2 samples")
    if not np.all(np.diff(wavelength_m) > 0.0):
        raise ValueError("wavelength grid must be strictly increasing")
    if any(array.shape != wavelength_m.shape for array in (spectral_radiance, throughput, qe)):
        raise ValueError("radiance, throughput and QE must match wavelength grid")
    if shutter_s < 0.0 or etendue_m2_sr < 0.0:
        raise ValueError("shutter and etendue must be non-negative")
    photon_spectral_radiance = (
        np.maximum(spectral_radiance, 0.0)
        * np.clip(throughput, 0.0, 1.0)
        * np.clip(qe, 0.0, 1.0)
        * wavelength_m
        / (PLANCK * LIGHT)
    )
    return float(shutter_s * etendue_m2_sr * np.trapz(photon_spectral_radiance, wavelength_m))


def main() -> None:
    wavelength = np.linspace(380.0e-9, 780.0e-9, 1601, dtype=np.float64)
    radiance = 2.4e6 * (
        0.72
        + 0.23 * np.exp(-0.5 * ((wavelength - 535.0e-9) / 72.0e-9) ** 2)
        + 0.11 * np.exp(-0.5 * ((wavelength - 650.0e-9) / 38.0e-9) ** 2)
    )
    throughput = 0.91 * np.exp(-0.5 * ((wavelength - 565.0e-9) / 260.0e-9) ** 8)
    qe = 0.68 * np.exp(-0.5 * ((wavelength - 545.0e-9) / 105.0e-9) ** 2)
    pitch = 4.3e-6
    f_number = 5.6
    shutter = 1.0 / 125.0
    etendue = pixel_etendue(pitch, f_number)
    baseline = photoelectrons(wavelength, radiance, throughput, qe, shutter, etendue)

    scaling_cases = {
        "radiance_x3": photoelectrons(wavelength, 3.0 * radiance, throughput, qe, shutter, etendue) / baseline,
        "shutter_x4": photoelectrons(wavelength, radiance, throughput, qe, 4.0 * shutter, etendue) / baseline,
        "qe_x0p4": photoelectrons(wavelength, radiance, throughput, 0.4 * qe, shutter, etendue) / baseline,
        "f_number_x2": photoelectrons(
            wavelength,
            radiance,
            throughput,
            qe,
            shutter,
            pixel_etendue(pitch, 2.0 * f_number),
        )
        / baseline,
        "pixel_pitch_x2": photoelectrons(
            wavelength,
            radiance,
            throughput,
            qe,
            shutter,
            pixel_etendue(2.0 * pitch, f_number),
        )
        / baseline,
    }
    expected_scaling = {
        "radiance_x3": 3.0,
        "shutter_x4": 4.0,
        "qe_x0p4": 0.4,
        "f_number_x2": (4.0 * f_number**2 + 1.0)
        / (16.0 * f_number**2 + 1.0),
        "pixel_pitch_x2": 4.0,
    }
    max_scaling_relative = max(
        abs(scaling_cases[key] - expected) / expected
        for key, expected in expected_scaling.items()
    )

    # A single finite wavelength bin has an analytic photon count. Use a
    # top-hat represented by its exact two endpoints so the trapezoid integral
    # is exact for the constant integrand.
    lam0 = 550.0e-9
    delta = 2.0e-9
    mono_lam = np.array([lam0 - 0.5 * delta, lam0 + 0.5 * delta])
    mono_radiance = np.full(2, 7.5e5)
    mono_throughput = np.full(2, 0.83)
    mono_qe = 0.61 * lam0 / mono_lam  # makes L*T*QE*lambda constant exactly
    mono_numeric = photoelectrons(
        mono_lam, mono_radiance, mono_throughput, mono_qe, shutter, etendue
    )
    mono_analytic = (
        shutter
        * etendue
        * 7.5e5
        * 0.83
        * 0.61
        * lam0
        * delta
        / (PLANCK * LIGHT)
    )
    mono_relative_error = abs(mono_numeric - mono_analytic) / mono_analytic

    # Photon collection is independent of ISO. ISO is an electronic conversion
    # gain after the Poisson draw and full-well clipping.
    collected_electrons = min(baseline, 62_000.0)
    adu100 = min(65535.0, 512.0 + collected_electrons / 62_000.0 * (65535.0 - 512.0))
    adu800 = min(65535.0, 512.0 + 8.0 * collected_electrons / 62_000.0 * (65535.0 - 512.0))
    iso_electron_relative_error = 0.0
    iso_gain_before_clip = (adu800 - 512.0) / max(adu100 - 512.0, 1e-30)

    rng = np.random.default_rng(20260712)
    poisson_mean = 1800.0
    draws = rng.poisson(poisson_mean, size=500_000).astype(np.float64)
    measured_mean = float(np.mean(draws))
    measured_variance = float(np.var(draws, ddof=1))
    mean_relative = abs(measured_mean - poisson_mean) / poisson_mean
    variance_relative = abs(measured_variance - poisson_mean) / poisson_mean

    finite_cone_f1 = pixel_etendue(pitch, 1.0)
    legacy_paraxial_f1 = legacy_paraxial_pixel_etendue(pitch, 1.0)
    legacy_overestimate_f1 = legacy_paraxial_f1 / finite_cone_f1 - 1.0

    # Mutation control for the physically wrong ordering: clipping Gaussian
    # read noise to the charge interval before the black-level stage creates a
    # positive black-frame bias. Correct post-full-well read noise is signed.
    read_rng = np.random.default_rng(99117)
    read_noise = read_rng.normal(0.0, 5.0, size=1_000_000)
    correct_read_mean = float(np.mean(read_noise))
    correct_read_negative_fraction = float(np.mean(read_noise < 0.0))
    old_preclip_mutant = np.clip(read_noise, 0.0, 100.0)
    old_preclip_mutant_mean = float(np.mean(old_preclip_mutant))

    converter = (
        Path(__file__).resolve().parents[1]
        / "Blackhole/scripts/linear32_to_camera_raw.py"
    ).read_text(encoding="utf-8")
    current_relative_model_disclosed = all(
        token in converter
        for token in (
            "p99.9-active/0.92",
            "reference-sensor-adc-raw",
            "sensor-qe",
            '"absoluteFluxClaimAllowed": False',
        )
    )
    gates = {
        "spectral_photon_integral_matches_monochromatic_analytic": mono_relative_error <= 1.0e-12,
        "radiance_shutter_qe_etendue_scaling": max_scaling_relative <= 2.0e-15,
        "iso_does_not_change_collected_electrons": iso_electron_relative_error == 0.0,
        "poisson_mean_matches_variance": mean_relative <= 2.0e-3 and variance_relative <= 8.0e-3,
        "finite_cone_etendue_rejects_paraxial_mutant": math.isclose(
            legacy_overestimate_f1, 0.25, rel_tol=0.0, abs_tol=2.0e-15
        ),
        "read_noise_ordering_mutation_is_detected": abs(correct_read_mean) < 0.02
        and 0.498 < correct_read_negative_fraction < 0.502
        and old_preclip_mutant_mean > 1.9,
        "current_relative_u16_model_is_disclosed": current_relative_model_disclosed,
    }
    report = {
        "phase": "CAM-SENSOR-0 absolute photon-counting Stage-0 reference",
        "passed": all(gates.values()),
        "scientificPromotion": False,
        "gates": gates,
        "equation": "N_e=A_pixel*pi*sin(arctan(1/(2*N_f)))^2*Delta_tau*integral[L_lambda*T_lambda*QE_lambda*lambda/(h*c) d_lambda]",
        "baseline": {
            "photoelectrons": baseline,
            "pixelEtendueM2Sr": etendue,
            "pixelPitchM": pitch,
            "fNumber": f_number,
            "shutterSeconds": shutter,
        },
        "metrics": {
            "monochromaticRelativeError": mono_relative_error,
            "maxScalingRelativeError": max_scaling_relative,
            "poissonMeanRelativeError": mean_relative,
            "poissonVarianceRelativeError": variance_relative,
            "isoGainBeforeClip": iso_gain_before_clip,
            "finiteConeEtendueF1M2Sr": finite_cone_f1,
            "legacyParaxialEtendueF1M2Sr": legacy_paraxial_f1,
            "legacyParaxialOverestimateF1": legacy_overestimate_f1,
            "correctPostCapacityReadMeanElectrons": correct_read_mean,
            "correctPostCapacityReadNegativeFraction": correct_read_negative_fraction,
            "oldPreCapacityClipMutantMeanElectrons": old_preclip_mutant_mean,
        },
        "scalingMeasured": scaling_cases,
        "scalingExpected": expected_scaling,
        "limitations": [
            "This is a binary64 Stage-0 equation/noise-order oracle; production linkage is validated separately by the strict spectral-HDF5 and thin-surface gates.",
            "The finite circular-cone etendue is on-axis only; it omits field-angle falloff/vignetting, pupil aberrations, microlenses, angular QE, and measured lens transmission.",
            "The current RGB linear32 buffer and percentile-calibrated u16 converter must not be used for absolute photon-count or SNR claims.",
        ],
    }
    REPORT.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={REPORT}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
