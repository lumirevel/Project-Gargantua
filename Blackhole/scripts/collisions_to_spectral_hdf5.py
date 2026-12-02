#!/usr/bin/env python3
"""Export strict observer-frame thin-disk spectral radiance from collisions.

This path reconstructs no spectrum from RGB.  It consumes the production
surface hit's effective temperature, invariant g factor, and invariant
emitter-frame cosine ``mu_emit``.  The latter must use the versioned negative
``direct_world.w = -(1 + mu_emit)`` encoding; legacy coordinate-z limb angles
are rejected.

The result is suitable as input to ``spectral_hdf5_to_camera_raw.py`` after
explicit sensor QE/transmission curves are attached.  It is intentionally
limited to the clean analytic thin surface and fails closed for volume,
atlas/procedural, returning-radiation, and motion-blur paths.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path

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


PLANCK = 6.62607015e-34
LIGHT = 299792458.0
BOLTZMANN = 1.380649e-23
RADIANCE_UNIT = "W m-2 sr-1 m-1"
RADIOMETRIC_QUANTITY = "spectral-radiance"
RADIANCE_COORDINATE_SYSTEM = "observer-local-orthonormal-rest-frame-v1"
ANGULAR_SAMPLE_SEMANTICS = "chief-ray-specific-intensity-v1"
MU_ENCODING = "direct_world.w=-(1+mu_emit),v1"
G_FACTOR_ENCODING = "unclamped_invariant_eobs_over_eemit_v1"
MU_ROUNDOFF_ENCODING = "v_disk.w=max(mu_raw-1,0);projection<=16-float-ulp-at-unity-v1"
MU_PROJECTION_CEILING = 1.9073486328125e-6
TEMPERATURE_ENCODING = "authoritative_Teff_K_before_fcol_v1"
TEMPERATURE_MODEL = "page_thorne_teff_mdot_edd_outer_taper_v1"
IDEAL_DETECTOR_PROFILE = "ideal-unit-qe-monochrome-v1"
LIMB_A = 0.5
LIMB_B = 0.75
LIMB_LAW = "0.5+0.75*mu_emit; hemispheric-flux-normalized-v1"
COLLISION_DTYPE = np.dtype([
    ("hit", "<u4"),
    ("ct", "<f4"),
    ("temperature", "<f4"),
    ("terminal_status", "<u4"),
    ("v_disk", "<f4", (4,)),
    ("direct_world", "<f4", (4,)),
    ("noise", "<f4"),
    ("emit_r_norm", "<f4"),
    ("emit_phi", "<f4"),
    ("emit_z_norm", "<f4"),
])


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def planck_lambda(wavelength_m: np.ndarray, temperature_k: np.ndarray) -> np.ndarray:
    exponent = PLANCK * LIGHT / np.maximum(
        wavelength_m[None, None, :] * BOLTZMANN * temperature_k[..., None], 1.0e-300
    )
    exponent = np.clip(exponent, 1.0e-10, 700.0)
    numerator = 2.0 * PLANCK * LIGHT**2
    denominator = wavelength_m[None, None, :] ** 5 * np.expm1(exponent)
    return numerator / denominator


def limb_factor(mu_emit: np.ndarray | float) -> np.ndarray:
    """Production thin (FC_PHYSICS_MODE=0) law with unit hemispheric flux."""
    return LIMB_A + LIMB_B * np.asarray(mu_emit, dtype=np.float64)


def require_equal(meta: dict[str, object], key: str, expected: object) -> None:
    if meta.get(key) != expected:
        raise ValueError(f"{key} must be {expected!r}, got {meta.get(key)!r}")


def validate_clean_surface(meta: dict[str, object]) -> None:
    require_equal(meta, "collisionStride", 64)
    require_equal(meta, "spectralEncoding", "gfactor_v1")
    require_equal(meta, "gFactorEncoding", G_FACTOR_ENCODING)
    require_equal(meta, "diskPhysicsMode", "thin")
    require_equal(meta, "realismProfile", "physical")
    require_equal(meta, "diskAtlasEnabled", False)
    require_equal(meta, "diskVolumeEnabled", False)
    require_equal(meta, "diskReturningRad", 0)
    require_equal(meta, "diskPrecisionClouds", False)
    require_equal(meta, "motionBlurSamples", 1)
    require_equal(meta, "emissionAngleEncoding", MU_ENCODING)
    require_equal(meta, "emissionAngleRoundoffEncoding", MU_ROUNDOFF_ENCODING)
    require_equal(meta, "collisionTemperatureEncoding", TEMPERATURE_ENCODING)
    require_equal(meta, "collisionTemperatureModel", TEMPERATURE_MODEL)
    require_equal(meta, "thinSurfaceGeometry", "equatorial_zero_thickness_v1")
    require_equal(meta, "rayBundleSSAA", False)
    require_equal(meta, "rayBundleJacobian", False)
    require_equal(meta, "observerWorldlineEnabled", False)
    numeric_zero = (
        "diskCloudCoverage",
        "diskCloudOpticalDepth",
        "diskPrecisionTexture",
    )
    for key in numeric_zero:
        value = float(meta.get(key, math.nan))
        if not math.isfinite(value) or abs(value) > 1.0e-12:
            raise ValueError(f"{key} must be exactly disabled for strict spectral export")
    if str(meta.get("presentationMode", "")) not in {"scientific", "camera-raw"}:
        raise ValueError("strict spectral export requires scientific or camera-raw presentation")


def convert(collisions: Path, metadata: Path, output: Path,
            wavelength_m: np.ndarray,
            detector_profile: str = IDEAL_DETECTOR_PROFILE,
            chunk_rows: int = 0,
            radiance_dtype: str = "float32") -> dict[str, object]:
    if detector_profile not in {IDEAL_DETECTOR_PROFILE, "none"}:
        raise ValueError(f"unsupported detector profile: {detector_profile}")
    meta = json.loads(metadata.read_text(encoding="utf-8"))
    if not isinstance(meta, dict):
        raise ValueError("collision metadata must be a JSON object")
    validate_clean_surface(meta)
    width = int(meta.get("width", 0))
    height = int(meta.get("height", 0))
    if width <= 0 or height <= 0:
        raise ValueError("collision metadata has invalid dimensions")
    if radiance_dtype not in {"float32", "float64"}:
        raise ValueError("radiance dtype must be float32 or float64")
    records = np.memmap(collisions, dtype=COLLISION_DTYPE, mode="r")
    if records.size != width * height:
        raise ValueError(f"collision count {records.size} != {width}x{height}")
    records = records.reshape(height, width)

    f_col = float(meta.get("diskColorFactor", math.nan))
    if not math.isfinite(f_col) or f_col < 1.0:
        raise ValueError("diskColorFactor must be finite and >=1")
    dilution = f_col ** -4

    # Bound the temporary Planck cube.  planck_lambda uses several float64
    # intermediates, so budget four arrays per image row rather than only the
    # final dataset.  This keeps 4K exports comfortably below the renderer's
    # working-set budget instead of materializing a multi-gigabyte cube.
    bytes_per_row_estimate = max(width * wavelength_m.size * 8 * 4, 1)
    auto_chunk_rows = max(1, min(height, (128 * 1024 * 1024) // bytes_per_row_estimate))
    resolved_chunk_rows = auto_chunk_rows if chunk_rows <= 0 else min(max(chunk_rows, 1), height)
    peak_working_bytes_estimate = resolved_chunk_rows * bytes_per_row_estimate

    hit_count = 0
    mu_projection_count = 0
    mu_projection_max = 0.0
    terminal_counts = {1: 0, 2: 0, 3: 0}
    for y0 in range(0, height, resolved_chunk_rows):
        y1 = min(y0 + resolved_chunk_rows, height)
        block = records[y0:y1]
        hit_raw = block["hit"]
        if np.any((hit_raw != 0) & (hit_raw != 1)):
            raise ValueError("collision hit flags must be exactly 0 or 1")
        hit = block["hit"] == 1
        terminal = block["terminal_status"]
        if np.any(~np.isin(terminal, (1, 2, 3))):
            raise ValueError(
                "strict spectral export rejects unset, invalid, step-limit, and "
                "adaptive-rejection terminal states"
            )
        if np.any(hit & (terminal != 1)):
            raise ValueError("hit records must carry terminalStatus=disk-hit")
        if np.any((~hit) & (terminal == 1)):
            raise ValueError("non-hit records cannot carry terminalStatus=disk-hit")
        for status in terminal_counts:
            terminal_counts[status] += int(np.count_nonzero(terminal == status))
        hit_count += int(np.count_nonzero(hit))
        temperature_eff = block["temperature"].astype(np.float64)
        g_factor = block["v_disk"][..., 0].astype(np.float64)
        mu_correction = block["v_disk"][..., 3].astype(np.float64)
        mu_encoded = block["direct_world"][..., 3].astype(np.float64)
        if not np.all(np.isfinite(temperature_eff[hit])) or np.any(temperature_eff[hit] <= 0.0):
            raise ValueError("surface effective temperatures must be finite and positive")
        if not np.all(np.isfinite(g_factor[hit])) or np.any(g_factor[hit] <= 0.0):
            raise ValueError("surface g factors must be finite and positive")
        if (not np.all(np.isfinite(mu_correction[hit]))
                or np.any(mu_correction[hit] < 0.0)
                or np.any(mu_correction[hit] > MU_PROJECTION_CEILING)):
            raise ValueError("mu_emit roundoff projection exceeds the declared 16-ULP ceiling")
        mu_projection_count += int(np.count_nonzero(mu_correction[hit] > 0.0))
        if np.any(hit):
            mu_projection_max = max(mu_projection_max, float(np.max(mu_correction[hit])))
        if np.any(mu_encoded[hit] > -1.0) or np.any(mu_encoded[hit] < -2.0):
            raise ValueError("surface hits lack the invariant mu_emit v1 encoding")
    if hit_count == 0:
        raise ValueError("collision buffer has no thin-surface hits")

    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_name(f"{output.name}.partial-{os.getpid()}")
    partial.unlink(missing_ok=True)
    storage_dtype = np.float32 if radiance_dtype == "float32" else np.float64
    spatial_chunks = (min(resolved_chunk_rows, 16), min(width, 256))
    try:
        with h5py.File(partial, "w") as h5:
            h5.attrs["schema"] = "observer_spectral_radiance_v1"
            h5.attrs["absoluteFluxClaimAllowed"] = True
            h5.attrs["radianceCalibrationStatus"] = "analytic-si-model-v1"
            h5.attrs["radianceCalibrationProvenance"] = (
                "Page-Thorne T_eff + invariant g/mu_emit collision64 export; "
                f"collisionSHA256={sha256(collisions)};metadataSHA256={sha256(metadata)}"
            )
            h5.attrs["observerFrame"] = "local orthonormal event frame"
            h5.attrs["sourceCollisionSHA256"] = sha256(collisions)
            h5.attrs["sourceMetadataSHA256"] = sha256(metadata)
            h5.attrs["sourceMetric"] = str(meta.get("metric", ""))
            h5.attrs["sourceObserverFrame"] = str(meta.get("observerFrameResolved", ""))
            h5.attrs["emissionAngleEncoding"] = MU_ENCODING
            h5.attrs["emissionAngleRoundoffEncoding"] = MU_ROUNDOFF_ENCODING
            h5.attrs["emissionAngleRoundoffProjectionCount"] = mu_projection_count
            h5.attrs["emissionAngleRoundoffProjectionMax"] = mu_projection_max
            h5.attrs["emissionAngleRoundoffProjectionCeiling"] = MU_PROJECTION_CEILING
            h5.attrs["gFactorEncoding"] = G_FACTOR_ENCODING
            h5.attrs["collisionTemperatureEncoding"] = TEMPERATURE_ENCODING
            h5.attrs["collisionTemperatureModel"] = TEMPERATURE_MODEL
            h5.attrs["rayTerminalStatusContract"] = (
                "1=disk-hit,2=horizon-capture,3=outer-escape; unresolved states forbidden"
            )
            h5.attrs["rayTerminalDiskHitCount"] = terminal_counts[1]
            h5.attrs["rayTerminalHorizonCaptureCount"] = terminal_counts[2]
            h5.attrs["rayTerminalOuterEscapeCount"] = terminal_counts[3]
            h5.attrs["limbLaw"] = LIMB_LAW
            h5.attrs["colorCorrection"] = "T_col=f_col*T_eff, dilution=f_col^-4"
            h5.attrs["detectorResponseProfile"] = detector_profile
            h5.attrs["measuredCommercialSensorCalibration"] = False
            h5.attrs["commercialCameraClaimAllowed"] = False
            h5.attrs["radianceStorageDType"] = radiance_dtype
            h5.attrs["streamingChunkRows"] = resolved_chunk_rows
            h5.attrs["peakTemporaryBytesEstimate"] = peak_working_bytes_estimate
            radiance_ds = h5.create_dataset(
                "radiance_lambda",
                shape=(height, width, wavelength_m.size),
                dtype=storage_dtype,
                chunks=(spatial_chunks[0], spatial_chunks[1], wavelength_m.size),
                compression="gzip",
                shuffle=True,
            )
            radiance_ds.attrs["unit"] = RADIANCE_UNIT
            radiance_ds.attrs["frame"] = "observer-rest-frame"
            radiance_ds.attrs["spectral_density"] = "per-unit-wavelength"
            radiance_ds.attrs["radiometric_quantity"] = RADIOMETRIC_QUANTITY
            radiance_ds.attrs["solid_angle_unit"] = "sr"
            radiance_ds.attrs["angular_sample_semantics"] = (
                ANGULAR_SAMPLE_SEMANTICS
            )
            radiance_ds.attrs["coordinate_system"] = (
                RADIANCE_COORDINATE_SYSTEM
            )
            dataset = h5.create_dataset("wavelength_m", data=wavelength_m)
            dataset.attrs["unit"] = "m"
            hit_ds = h5.create_dataset(
                "hit_mask", shape=(height, width), dtype=np.uint8,
                chunks=spatial_chunks, compression="gzip"
            )
            g_ds = h5.create_dataset(
                "g_factor", shape=(height, width), dtype=np.float32,
                chunks=spatial_chunks, compression="gzip"
            )
            temperature_ds = h5.create_dataset(
                "temperature_effective_K", shape=(height, width), dtype=np.float32,
                chunks=spatial_chunks, compression="gzip"
            )
            mu_ds = h5.create_dataset(
                "mu_emit", shape=(height, width), dtype=np.float32,
                chunks=spatial_chunks, compression="gzip"
            )
            mu_correction_ds = h5.create_dataset(
                "mu_emit_roundoff_correction", shape=(height, width), dtype=np.float32,
                chunks=spatial_chunks, compression="gzip"
            )
            mu_correction_ds.attrs["encoding"] = MU_ROUNDOFF_ENCODING

            for y0 in range(0, height, resolved_chunk_rows):
                y1 = min(y0 + resolved_chunk_rows, height)
                block = records[y0:y1]
                hit = block["hit"] == 1
                temperature_eff = block["temperature"].astype(np.float64)
                g_factor = block["v_disk"][..., 0].astype(np.float64)
                mu_encoded = block["direct_world"][..., 3].astype(np.float64)
                mu_correction = block["v_disk"][..., 3].astype(np.float64)
                mu_emit = -mu_encoded - 1.0
                if np.any(mu_emit[hit] < 0.0) or np.any(mu_emit[hit] > 1.0):
                    raise ValueError("mu_emit outside [0,1] is invalid and must not be clipped")
                observed_color_temperature = g_factor * f_col * temperature_eff
                # Match the production clean-thin linear law.  It is recorded
                # explicitly so KERRBB/grtrans comparisons can select the same
                # angular prescription.
                limb = limb_factor(mu_emit)
                radiance = planck_lambda(wavelength_m, observed_color_temperature)
                radiance *= (dilution * limb)[..., None]
                radiance[~hit, :] = 0.0
                if not np.all(np.isfinite(radiance)) or np.any(radiance < 0.0):
                    raise ValueError("computed observer radiance is non-finite or negative")
                radiance_ds[y0:y1, :, :] = radiance.astype(storage_dtype, copy=False)
                hit_ds[y0:y1, :] = hit.astype(np.uint8)
                g_ds[y0:y1, :] = g_factor.astype(np.float32)
                temperature_ds[y0:y1, :] = temperature_eff.astype(np.float32)
                mu_ds[y0:y1, :] = mu_emit.astype(np.float32)
                mu_correction_ds[y0:y1, :] = mu_correction.astype(np.float32)

            if detector_profile == IDEAL_DETECTOR_PROFILE:
                # A unit-QE, unit-transmission detector is a fully specified
                # hypothetical photon counter, not an undocumented approximation
                # to a commercial camera.  Embedding it makes the HDF5 directly
                # consumable by spectral_hdf5_to_camera_raw.py while preserving the
                # hard distinction between absolute radiometry and measured sensor
                # colour calibration.
                unit_response = np.ones_like(wavelength_m, dtype=np.float64)
                sensor = h5.create_group("sensor")
                sensor.attrs["profile"] = IDEAL_DETECTOR_PROFILE
                sensor.attrs["measured"] = False
                sensor.attrs["interpretation"] = "hypothetical monochrome photon counter copied onto RGGB sites"
                for name in ("qe_r", "qe_g", "qe_b"):
                    response = sensor.create_dataset(name, data=unit_response)
                    response.attrs["unit"] = "1"
                optics = h5.create_group("optics")
                optics.attrs["profile"] = "ideal-unit-transmission-v1"
                optics.attrs["measured"] = False
                transmission = optics.create_dataset("transmission", data=unit_response)
                transmission.attrs["unit"] = "1"
        os.replace(partial, output)
    except Exception:
        partial.unlink(missing_ok=True)
        raise

    return {
        "schema": "observer_spectral_radiance_v1",
        "absoluteFluxClaimAllowed": True,
        "width": width,
        "height": height,
        "wavelengthSamples": int(wavelength_m.size),
        "hitCount": hit_count,
        "rayTerminalCounts": {
            "diskHit": terminal_counts[1],
            "horizonCapture": terminal_counts[2],
            "outerEscape": terminal_counts[3],
        },
        "unresolvedRayTerminalsAllowed": False,
        "gFactorEncoding": G_FACTOR_ENCODING,
        "emissionAngleEncoding": MU_ENCODING,
        "emissionAngleRoundoffEncoding": MU_ROUNDOFF_ENCODING,
        "emissionAngleRoundoffProjectionCount": mu_projection_count,
        "emissionAngleRoundoffProjectionMax": mu_projection_max,
        "emissionAngleRoundoffProjectionCeiling": MU_PROJECTION_CEILING,
        "radianceUnit": RADIANCE_UNIT,
        "radianceStorageDType": radiance_dtype,
        "streamingChunkRows": resolved_chunk_rows,
        "peakTemporaryBytesEstimate": peak_working_bytes_estimate,
        "detectorResponseProfile": detector_profile,
        "cameraRawReady": detector_profile == IDEAL_DETECTOR_PROFILE,
        "commercialCameraClaimAllowed": False,
        "output": str(output),
        "outputSHA256": sha256(output),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collisions", required=True)
    parser.add_argument("--metadata", default="")
    parser.add_argument("--output", required=True)
    parser.add_argument("--wavelength-min-nm", type=float, default=350.0)
    parser.add_argument("--wavelength-max-nm", type=float, default=1000.0)
    parser.add_argument("--wavelength-samples", type=int, default=131)
    parser.add_argument(
        "--detector-profile",
        choices=[IDEAL_DETECTOR_PROFILE, "none"],
        default=IDEAL_DETECTOR_PROFILE,
        help=(
            "embed a fully specified ideal unit-QE/unit-transmission reference detector "
            "(default), or omit detector curves for later measured calibration"
        ),
    )
    parser.add_argument(
        "--chunk-rows",
        type=int,
        default=0,
        help="streaming image rows per Planck block; 0 selects a <=128 MiB temporary budget",
    )
    parser.add_argument(
        "--radiance-dtype",
        choices=["float32", "float64"],
        default="float32",
        help="HDF5 storage precision; calculations remain float64",
    )
    args = parser.parse_args()
    if not (args.wavelength_min_nm > 0.0
            and args.wavelength_max_nm > args.wavelength_min_nm
            and 2 <= args.wavelength_samples <= 4096):
        raise SystemExit("invalid wavelength grid")
    collisions = Path(args.collisions).expanduser().resolve()
    metadata = Path(args.metadata).expanduser().resolve() if args.metadata else Path(str(collisions) + ".json")
    output = Path(args.output).expanduser().resolve()
    wavelength = np.linspace(
        args.wavelength_min_nm * 1.0e-9,
        args.wavelength_max_nm * 1.0e-9,
        args.wavelength_samples,
        dtype=np.float64,
    )
    result = convert(
        collisions,
        metadata,
        output,
        wavelength,
        args.detector_profile,
        args.chunk_rows,
        args.radiance_dtype,
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
