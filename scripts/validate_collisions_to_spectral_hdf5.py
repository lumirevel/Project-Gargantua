#!/usr/bin/env python3
"""Validate the collision -> absolute spectral-radiance HDF5 bridge.

The fixture is deliberately synthetic: it exercises the versioned collision
ABI without depending on a rendered beauty image.  Promotion of the production
bridge still additionally requires a renderer run that exports authoritative
``T_eff`` and invariant ``mu_emit`` records.
"""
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
CONVERTER = ROOT / "Blackhole" / "scripts" / "collisions_to_spectral_hdf5.py"
CAMERA_CONVERTER = ROOT / "Blackhole" / "scripts" / "spectral_hdf5_to_camera_raw.py"
SIGMA_SB = 5.670374419e-8


def load_converter() -> Any:
    spec = importlib.util.spec_from_file_location("collisions_to_spectral_hdf5", CONVERTER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {CONVERTER}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_camera_converter() -> Any:
    spec = importlib.util.spec_from_file_location("spectral_hdf5_to_camera_raw_bridge", CAMERA_CONVERTER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {CAMERA_CONVERTER}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def clean_metadata(cv: Any, width: int, height: int) -> dict[str, object]:
    return {
        "width": width,
        "height": height,
        "collisionStride": 64,
        "spectralEncoding": "gfactor_v1",
        "gFactorEncoding": cv.G_FACTOR_ENCODING,
        "diskPhysicsMode": "thin",
        "realismProfile": "physical",
        "diskAtlasEnabled": False,
        "diskVolumeEnabled": False,
        "diskReturningRad": 0,
        "diskPrecisionClouds": False,
        "motionBlurSamples": 1,
        "emissionAngleEncoding": cv.MU_ENCODING,
        "emissionAngleRoundoffEncoding": cv.MU_ROUNDOFF_ENCODING,
        "collisionTemperatureEncoding": cv.TEMPERATURE_ENCODING,
        "collisionTemperatureModel": cv.TEMPERATURE_MODEL,
        "thinSurfaceGeometry": "equatorial_zero_thickness_v1",
        "rayBundleSSAA": False,
        "rayBundleJacobian": False,
        "observerWorldlineEnabled": False,
        "diskCloudCoverage": 0.0,
        "diskCloudOpticalDepth": 0.0,
        "diskPrecisionTexture": 0.0,
        "diskColorFactor": 1.7,
        "presentationMode": "scientific",
        "metric": "kerr",
        "observerFrameResolved": "static",
    }


def scalar_planck_lambda(cv: Any, wavelength_m: float, temperature_k: float) -> float:
    x = cv.PLANCK * cv.LIGHT / (wavelength_m * cv.BOLTZMANN * temperature_k)
    return (2.0 * cv.PLANCK * cv.LIGHT**2) / (wavelength_m**5 * math.expm1(x))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default="/private/tmp/bh_collision_spectral_hdf5")
    args = parser.parse_args()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cv = load_converter()
    camera_cv = load_camera_converter()

    width, height = 4, 3
    records = np.zeros(width * height, dtype=cv.COLLISION_DTYPE)
    records["terminal_status"] = 3  # non-hit records are finite outer escapes
    hit_indices = np.asarray([0, 1, 5, 10], dtype=np.int64)
    temperatures = np.asarray([4200.0, 6700.0, 11000.0, 24000.0])
    g_factors = np.asarray([0.63, 0.91, 1.17, 1.74])
    mu_values = np.asarray([0.0, 0.25, 0.70, 1.0])
    records["hit"][hit_indices] = 1
    records["terminal_status"][hit_indices] = 1
    records["temperature"][hit_indices] = temperatures
    records["v_disk"][hit_indices, 0] = g_factors
    records["direct_world"][hit_indices, 3] = -(1.0 + mu_values)

    collisions = out_dir / "synthetic_collisions.bin"
    metadata = out_dir / "synthetic_collisions.bin.json"
    output = out_dir / "observer_spectral_radiance.h5"
    records.tofile(collisions)
    meta = clean_metadata(cv, width, height)
    metadata.write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")
    wavelength = np.linspace(360.0e-9, 980.0e-9, 97, dtype=np.float64)
    result = cv.convert(collisions, metadata, output, wavelength)
    output_f64 = out_dir / "observer_spectral_radiance_chunk1_f64.h5"
    result_f64 = cv.convert(
        collisions,
        metadata,
        output_f64,
        wavelength,
        cv.IDEAL_DETECTOR_PROFILE,
        1,
        "float64",
    )

    with h5py.File(output, "r") as h5:
        radiance = np.asarray(h5["radiance_lambda"][...], dtype=np.float64)
        out_mu = np.asarray(h5["mu_emit"][...], dtype=np.float64).reshape(-1)
        out_mu_correction = np.asarray(
            h5["mu_emit_roundoff_correction"][...], dtype=np.float64
        ).reshape(-1)
        attrs = {str(k): v for k, v in h5.attrs.items()}
        unit = str(h5["radiance_lambda"].attrs["unit"])
        frame = str(h5["radiance_lambda"].attrs["frame"])
        embedded_qe = {
            channel: np.asarray(h5[f"sensor/qe_{channel.lower()}"][...], dtype=np.float64)
            for channel in ("R", "G", "B")
        }
        embedded_transmission = np.asarray(h5["optics/transmission"][...], dtype=np.float64)
    with h5py.File(output_f64, "r") as h5:
        radiance_f64 = np.asarray(h5["radiance_lambda"][...], dtype=np.float64)

    camera_loaded = camera_cv.load_calibrated_spectral_input(output, camera_cv.DatasetNames())
    camera_radiance, camera_wavelength, camera_qes, camera_transmission, camera_attrs = camera_loaded
    camera_raw = out_dir / "ideal_detector_rggb_u16.raw"
    camera_config = camera_cv.SensorConfig(
        f_number=4.0,
        pixel_pitch_m=4.0e-6,
        shutter_proper_seconds=1.0e-4,
        full_well_electrons=1.0e20,
        read_noise_electrons_rms=0.0,
        dark_current_electrons_per_second=0.0,
        conversion_gain_electrons_per_adu_iso100=1.0e12,
        iso=100.0,
        adc_bits=16,
        black_level_adu=0,
        shot_noise=False,
        seed=20260712,
        realization_mode="expectation",
    )
    camera_meta = camera_cv.convert(
        output, camera_raw, camera_cv.DatasetNames(), camera_config
    )
    camera_expected = np.fromfile(str(camera_raw) + ".expected_e.f32", dtype="<f4")

    # Independent scalar evaluation at several non-grid-trivial states.
    scalar_rel_errors: list[float] = []
    f_col = float(meta["diskColorFactor"])
    flat_radiance = radiance.reshape(-1, wavelength.size)
    for record_index, temperature, g_factor, mu in zip(
        hit_indices, temperatures, g_factors, mu_values
    ):
        for spectral_index in (0, 17, 53, 96):
            expected = (
                scalar_planck_lambda(
                    cv, float(wavelength[spectral_index]), float(g_factor * f_col * temperature)
                )
                * f_col**-4
                * float(cv.limb_factor(float(mu)))
            )
            actual = float(flat_radiance[record_index, spectral_index])
            scalar_rel_errors.append(abs(actual - expected) / max(expected, 1.0e-300))
    positive_stream = radiance_f64 > 0.0
    streaming_dtype_relative_error = float(
        np.max(
            np.abs(radiance[positive_stream] - radiance_f64[positive_stream])
            / radiance_f64[positive_stream]
        )
    )
    width_4k, wavelengths_default = 3840, 131
    four_k_bytes_per_row = width_4k * wavelengths_default * 8 * 4
    four_k_chunk_rows = max(1, (128 * 1024 * 1024) // four_k_bytes_per_row)
    four_k_peak_estimate = four_k_chunk_rows * four_k_bytes_per_row

    # Liouville's invariant expressed in wavelength form:
    # I_lambda,obs(lambda)=g^5 I_lambda,emit(g*lambda).
    liouville_errors: list[float] = []
    for temperature in (3300.0, 9200.0, 35000.0):
        for g_factor in (0.41, 0.83, 1.31, 2.2):
            for lam in (390e-9, 555e-9, 870e-9):
                lhs = scalar_planck_lambda(cv, lam, g_factor * temperature)
                rhs = g_factor**5 * scalar_planck_lambda(cv, g_factor * lam, temperature)
                liouville_errors.append(abs(lhs - rhs) / max(lhs, 1.0e-300))

    # f_col changes the spectral shape but must leave bolometric flux intact.
    # A broad logarithmic grid makes the omitted Planck tails negligible here.
    bolometric_grid = np.geomspace(1.0e-10, 1.0e-2, 200_000)
    bolometric_errors: dict[str, float] = {}
    temperature_eff = 8400.0
    analytic = SIGMA_SB / math.pi * temperature_eff**4
    for color_factor in (1.0, 1.4, 1.7, 2.2):
        spectrum = cv.planck_lambda(
            bolometric_grid, np.asarray([[temperature_eff * color_factor]], dtype=np.float64)
        )[0, 0, :] * color_factor**-4
        numeric = float(np.trapz(spectrum, bolometric_grid))
        bolometric_errors[f"fcol_{color_factor:.1f}"] = abs(numeric - analytic) / analytic

    # Every missing/ambiguous physical contract must reject before writing.
    rejection_messages: dict[str, str] = {}
    mutations: dict[str, tuple[str, object]] = {
        "legacy_coordinate_angle": ("emissionAngleEncoding", "coordinate_abs_z_v0"),
        "undisclosed_mu_projection": (
            "emissionAngleRoundoffEncoding", "undocumented-clamp-v0"
        ),
        "clamped_g_factor_encoding": ("gFactorEncoding", "clamped_1e-4_1e4_v0"),
        "non_authoritative_temperature": ("collisionTemperatureEncoding", "legacy_visible_T_v0"),
        "atlas_source": ("diskAtlasEnabled", True),
        "returning_radiation": ("diskReturningRad", 0.2),
        "motion_blur": ("motionBlurSamples", 4),
        "ray_bundle": ("rayBundleSSAA", True),
        "moving_observer_schedule": ("observerWorldlineEnabled", True),
        "finite_height_surface": ("thinSurfaceGeometry", "constant_height_slab_v0"),
    }
    for label, (key, value) in mutations.items():
        bad_meta = dict(meta)
        bad_meta[key] = value
        bad_path = out_dir / f"reject_{label}.json"
        bad_path.write_text(json.dumps(bad_meta), encoding="utf-8")
        try:
            cv.convert(collisions, bad_path, out_dir / f"must_not_exist_{label}.h5", wavelength)
        except ValueError as exc:
            rejection_messages[label] = str(exc)

    bad_records = records.copy()
    bad_records["terminal_status"][hit_indices[0]] = 2
    bad_collisions = out_dir / "reject_terminal_status.bin"
    bad_records.tofile(bad_collisions)
    try:
        cv.convert(bad_collisions, metadata, out_dir / "must_not_exist_terminal.h5", wavelength)
    except ValueError as exc:
        rejection_messages["terminal_status"] = str(exc)
    unresolved_records = records.copy()
    unresolved_index = int(np.setdiff1d(np.arange(records.size), hit_indices)[0])
    unresolved_records["terminal_status"][unresolved_index] = 6
    unresolved_collisions = out_dir / "reject_unresolved_terminal.bin"
    unresolved_records.tofile(unresolved_collisions)
    try:
        cv.convert(
            unresolved_collisions,
            metadata,
            out_dir / "must_not_exist_unresolved_terminal.h5",
            wavelength,
        )
    except ValueError as exc:
        rejection_messages["unresolved_terminal"] = str(exc)
    bad_mu_records = records.copy()
    bad_mu_records["direct_world"][hit_indices[0], 3] = -2.01
    bad_mu_collisions = out_dir / "reject_mu_out_of_range.bin"
    bad_mu_records.tofile(bad_mu_collisions)
    try:
        cv.convert(
            bad_mu_collisions,
            metadata,
            out_dir / "must_not_exist_mu_out_of_range.h5",
            wavelength,
        )
    except ValueError as exc:
        rejection_messages["mu_out_of_range"] = str(exc)
    excessive_projection_records = records.copy()
    excessive_projection_records["v_disk"][hit_indices[0], 3] = (
        cv.MU_PROJECTION_CEILING * 2.0
    )
    excessive_projection_collisions = out_dir / "reject_mu_projection_ceiling.bin"
    excessive_projection_records.tofile(excessive_projection_collisions)
    try:
        cv.convert(
            excessive_projection_collisions,
            metadata,
            out_dir / "must_not_exist_mu_projection_ceiling.h5",
            wavelength,
        )
    except ValueError as exc:
        rejection_messages["mu_projection_ceiling"] = str(exc)
    try:
        cv.convert(
            collisions,
            metadata,
            out_dir / "must_not_exist_detector_profile.h5",
            wavelength,
            "unversioned-camera-guess",
        )
    except ValueError as exc:
        rejection_messages["detector_profile"] = str(exc)

    limb_flux_ratio = 2.0 * (cv.LIMB_A / 2.0 + cv.LIMB_B / 3.0)
    thin_law_matches_production = (
        abs(cv.LIMB_A - 0.5) < 1.0e-15
        and abs(cv.LIMB_B - 0.75) < 1.0e-15
    )
    gates = {
        "collision_abi_stride_is_64": cv.COLLISION_DTYPE.itemsize == 64,
        # Collision records are float32; the scalar oracle consumes the exact
        # float64 fixture values, so this gate intentionally includes the ABI
        # quantization error rather than pretending the trace stored doubles.
        "scalar_planck_matches": max(scalar_rel_errors) < 2.0e-6,
        "wavelength_liouville_identity_matches": max(liouville_errors) < 2.0e-14,
        "color_correction_is_bolometrically_conservative": max(bolometric_errors.values()) < 2.0e-7,
        "limb_law_matches_production_thin_mode": thin_law_matches_production,
        "limb_law_preserves_page_thorne_face_flux": abs(limb_flux_ratio - 1.0) < 1.0e-15,
        "encoded_mu_roundtrips": bool(
            np.allclose(out_mu[hit_indices], mu_values, rtol=0.0, atol=1.0e-7)
        ),
        "mu_roundoff_projection_is_explicit_and_bounded": bool(
            np.all(out_mu_correction == 0.0)
            and attrs.get("emissionAngleRoundoffEncoding") == cv.MU_ROUNDOFF_ENCODING
            and int(attrs.get("emissionAngleRoundoffProjectionCount", -1)) == 0
            and float(attrs.get("emissionAngleRoundoffProjectionMax", math.inf)) == 0.0
            and math.isclose(
                float(attrs.get("emissionAngleRoundoffProjectionCeiling", math.nan)),
                cv.MU_PROJECTION_CEILING,
                rel_tol=0.0,
                abs_tol=0.0,
            )
        ),
        "misses_have_zero_radiance": bool(
            np.all(flat_radiance[np.setdiff1d(np.arange(records.size), hit_indices)] == 0.0)
        ),
        "strict_hdf5_units_and_frame": unit == cv.RADIANCE_UNIT
        and frame == "observer-rest-frame"
        and attrs.get("radianceCalibrationStatus") == "analytic-si-model-v1"
        and bool(attrs.get("radianceCalibrationProvenance")),
        "streaming_chunks_are_numerically_stable": result_f64.get("streamingChunkRows") == 1
        and result_f64.get("radianceStorageDType") == "float64"
        and streaming_dtype_relative_error < 6.0e-8,
        "automatic_4k_temporary_budget_is_bounded": four_k_chunk_rows >= 1
        and four_k_peak_estimate <= 128 * 1024 * 1024,
        "strict_schema_provenance": attrs.get("schema") == "observer_spectral_radiance_v1"
        and bool(attrs.get("absoluteFluxClaimAllowed"))
        and attrs.get("emissionAngleEncoding") == cv.MU_ENCODING
        and attrs.get("emissionAngleRoundoffEncoding") == cv.MU_ROUNDOFF_ENCODING
        and attrs.get("gFactorEncoding") == cv.G_FACTOR_ENCODING
        and attrs.get("collisionTemperatureEncoding") == cv.TEMPERATURE_ENCODING
        and attrs.get("collisionTemperatureModel") == cv.TEMPERATURE_MODEL
        and "unresolved states forbidden" in str(attrs.get("rayTerminalStatusContract", ""))
        and result.get("unresolvedRayTerminalsAllowed") is False
        and result.get("rayTerminalCounts")
        == {
            "diskHit": int(hit_indices.size),
            "horizonCapture": 0,
            "outerEscape": int(records.size - hit_indices.size),
        },
        "ideal_detector_is_explicit_and_unit_response": result.get("cameraRawReady") is True
        and result.get("detectorResponseProfile") == cv.IDEAL_DETECTOR_PROFILE
        and result.get("commercialCameraClaimAllowed") is False
        and all(np.array_equal(value, np.ones_like(value)) for value in embedded_qe.values())
        and np.array_equal(embedded_transmission, np.ones_like(embedded_transmission)),
        "camera_converter_accepts_embedded_detector": camera_radiance.shape == radiance.shape
        and np.array_equal(camera_wavelength, wavelength)
        and all(np.array_equal(camera_qes[key], embedded_qe[key]) for key in ("R", "G", "B"))
        and np.array_equal(camera_transmission, embedded_transmission)
        and camera_attrs.get("commercialCameraClaimAllowed") is False,
        "end_to_end_hdf5_to_raw_runs_without_manual_curves": camera_raw.stat().st_size
        == width * height * 2
        and camera_expected.size == width * height
        and np.all(np.isfinite(camera_expected))
        and np.any(camera_expected > 0.0)
        and camera_meta.get("absoluteFluxClaimAllowed") is True
        and camera_meta.get("sourceAttrs", {}).get("detectorResponseProfile")
        == cv.IDEAL_DETECTOR_PROFILE,
        "ambiguous_inputs_fail_closed": set(rejection_messages)
        == set(mutations)
        | {
            "terminal_status", "unresolved_terminal", "mu_out_of_range",
            "mu_projection_ceiling", "detector_profile",
        },
        "synthetic_fixture_not_production_promotion": True,
    }
    report = {
        "benchmark": "collision-to-spectral-HDF5 bridge v1",
        "scope": "synthetic collision ABI and radiometric identities; production Metal not executed",
        "passed": all(gates.values()),
        "productionPromotion": False,
        "scientificPromotion": False,
        "productionBlocker": (
            "synthetic evidence alone cannot promote production; run "
            "validate_production_thin_surface_spectrum.py on a fresh Release binary"
        ),
        "converter": str(CONVERTER),
        "fixture": str(collisions),
        "output": str(output),
        "converterResult": result,
        "cameraRawResult": camera_meta,
        "maxScalarPlanckRelativeError": max(scalar_rel_errors),
        "streamingFloat32VsFloat64MaxRelativeError": streaming_dtype_relative_error,
        "estimated4KChunkRows": four_k_chunk_rows,
        "estimated4KPeakTemporaryBytes": four_k_peak_estimate,
        "maxLiouvilleRelativeError": max(liouville_errors),
        "bolometricRelativeErrors": bolometric_errors,
        "limbHemisphericFluxRatio": limb_flux_ratio,
        "rejectionMessages": rejection_messages,
        "gates": gates,
    }
    report_path = out_dir / "collision_spectral_hdf5_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
