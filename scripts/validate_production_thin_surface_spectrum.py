#!/usr/bin/env python3
"""Validate the production Metal clean-thin collision-to-sensor path.

This is a scoped L1/L2/L5 gate, not a beauty-image test.  It renders the real
64-byte ``CollisionInfo`` path for Schwarzschild and both signs of Kerr spin,
then checks the equatorial source coordinates, authoritative effective
temperature, invariant emitter angle, and physical terminal classes.  Each
production collision buffer is then passed through the strict spectral HDF5
and absolute ideal-sensor RAW converters.

The Page--Thorne comparison reuses the operation-rounded equation mirror whose
token identity is owned by ``benchmark_nt_flux_sim5.py``.  That benchmark
compiles pinned SIM5; this script links the production temperature records to
the same audited repository equation but does not claim an observed-spectrum
match to SIM5/KERRBB.
"""
from __future__ import annotations

from metal_trace_source import read_source

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass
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
        if subprocess.run(
            [candidate, "-c", "import h5py,numpy"], capture_output=True
        ).returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
RUN_PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"
SPECTRAL_CONVERTER = ROOT / "Blackhole" / "scripts" / "collisions_to_spectral_hdf5.py"
CAMERA_CONVERTER = ROOT / "Blackhole" / "scripts" / "spectral_hdf5_to_camera_raw.py"
sys.path.insert(0, str(ROOT / "scripts"))
import benchmark_nt_flux_sim5 as nt_ref  # noqa: E402


SIGMA_SB = 5.670374419e-8
KAPPA_ES_M2_KG = 0.04
LIGHT_F32 = float(np.float32(299_792_458.0))
MU_ENCODING = "direct_world.w=-(1+mu_emit),v1"
G_FACTOR_ENCODING = "unclamped_invariant_eobs_over_eemit_v1"
MU_ROUNDOFF_ENCODING = "v_disk.w=max(mu_raw-1,0);projection<=16-float-ulp-at-unity-v1"
MU_PROJECTION_CEILING = 1.9073486328125e-6
TEMPERATURE_ENCODING = "authoritative_Teff_K_before_fcol_v1"
TEMPERATURE_MODEL = "page_thorne_teff_mdot_edd_outer_taper_v1"
THIN_GEOMETRY = "equatorial_zero_thickness_v1"
COLLISION_DTYPE = np.dtype(
    [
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
    ]
)


@dataclass(frozen=True)
class Case:
    name: str
    metric: str
    spin: float
    observer_frame: str


CASES = (
    Case("schwarzschild", "schwarzschild", 0.0, "static"),
    Case("kerr_prograde", "kerr", 0.9, "zamo"),
    Case("kerr_retrograde", "kerr", -0.9, "zamo"),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, default=64)
    parser.add_argument("--height", type=int, default=36)
    parser.add_argument("--out-dir", default="/private/tmp/bh_production_thin_surface_spectrum")
    parser.add_argument("--derived-data", default="")
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument("--h", type=float, default=0.02)
    parser.add_argument("--max-steps", type=int, default=6400)
    parser.add_argument(
        "--kerr-tol",
        type=float,
        default=1.0e-4,
        help=(
            "production adaptive tolerance for this source/provenance gate; "
            "geodesic convergence remains a separate Phase-2 gate"
        ),
    )
    parser.add_argument("--wavelength-samples", type=int, default=33)
    parser.add_argument("--quiet", action="store_true", help="print only the final scoped result")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run_logged(command: list[str], log_path: Path, env: dict[str, str]) -> None:
    print("+", " ".join(command), flush=True)
    result = subprocess.run(
        command,
        cwd=str(ROOT),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    log_path.write_text(result.stdout, encoding="utf-8")
    if result.returncode != 0:
        print(result.stdout)
        raise subprocess.CalledProcessError(result.returncode, command)


def render_command(
    args: argparse.Namespace, case: Case, case_dir: Path, no_build: bool
) -> list[str]:
    command = [
        "bash",
        str(RUN_PIPELINE),
        "--source-model",
        "thin-disk-visible-reference",
        "--quality",
        "preview",
        "--presentation",
        "scientific",
        "--look",
        "linear",
        "--realism-profile",
        "physical",
        "--disk-mode",
        "thin",
        "--disk-model",
        "flow",
        "--teff-model",
        "nt",
        "--metric",
        case.metric,
        "--spin",
        f"{case.spin:.9g}",
        "--observer-frame",
        case.observer_frame,
        "--camX",
        "0",
        "--camY",
        "-18",
        "--camZ",
        "5.5",
        "--fov",
        "40",
        "--width",
        str(args.width),
        "--height",
        str(args.height),
        "--max-steps",
        str(args.max_steps),
        "--h",
        f"{args.h:.12g}",
        "--kerr-substeps",
        "4",
        "--kerr-tol",
        f"{args.kerr_tol:.12g}",
        "--disk-mdot-edd",
        "0.1",
        "--disk-radiative-efficiency",
        "0.1",
        "--fcol",
        "1.35",
        "--disk-orbital-boost",
        "1",
        "--disk-orbital-boost-inner",
        "1",
        "--disk-orbital-boost-outer",
        "1",
        "--disk-radial-drift",
        "0",
        "--disk-radial-drift-inner",
        "0",
        "--disk-radial-drift-outer",
        "0",
        "--disk-turbulence",
        "0",
        "--disk-turbulence-inner",
        "0",
        "--disk-turbulence-outer",
        "0",
        "--disk-returning-rad",
        "0",
        "--disk-precision-texture",
        "0",
        "--disk-precision-clouds",
        "off",
        "--disk-cloud-coverage",
        "0",
        "--disk-cloud-optical-depth",
        "0",
        "--ray-bundle",
        "off",
        "--motion-blur-samples",
        "1",
        "--background",
        "off",
        "--collisions-out",
        str(case_dir / "collisions.bin"),
        "--output",
        str(case_dir / "preview.png"),
    ]
    if no_build:
        command.append("--no-build")
    return command


def smoothstep01(value: float) -> float:
    t = min(max(value, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def expected_page_thorne_teff(
    radii_rs: np.ndarray, metadata: dict[str, Any]
) -> tuple[np.ndarray, float]:
    spin = float(metadata["spin"]) if metadata["metric"] == "kerr" else 0.0
    isco_m = float(nt_ref.repo_kerr_isco_float(spin))
    inner_rs = 0.5 * isco_m
    outer_rs = float(metadata["rcp"])
    rs_m = 2.0 * float(metadata["observerRgMeters"])
    mdot_edd = float(metadata["diskMdotEdd"])
    efficiency = float(metadata["diskRadiativeEfficiency"])
    prefactor = (
        (3.0 / 8.0)
        * (mdot_edd / efficiency)
        * LIGHT_F32**3
        / (KAPPA_ES_M2_KG * rs_m)
    )
    values = np.zeros(radii_rs.shape, dtype=np.float64)
    for index, radius in enumerate(radii_rs.astype(np.float64)):
        if not radius > inner_rs:
            continue
        boundary = max(1.0 - math.sqrt(inner_rs / radius), 0.0)
        flux = prefactor * radius**-3.0 * boundary
        radius_m = 2.0 * radius
        f_pt = nt_ref.repo_nt_flux_float(radius_m, isco_m, spin)
        f_newton = (
            (3.0 / (8.0 * math.pi))
            * radius_m**-3.0
            * boundary
        )
        correction = (
            f_pt / f_newton
            if f_newton > 0.0 and math.isfinite(f_pt)
            else 0.0
        )
        # Match production's fail-closed Page--Thorne policy.  An invalid or
        # out-of-contract correction produces no admitted source flux; it must
        # never fall back to the finite Newtonian seed or a clamped value.
        if not (math.isfinite(correction) and 0.0 < correction <= 8.0):
            continue
        flux *= correction
        u = min(max((radius - inner_rs) / (outer_rs - inner_rs), 0.0), 1.0)
        flux *= 1.0 - smoothstep01((u - 0.8) / 0.2)
        if flux > 0.0 and math.isfinite(flux):
            values[index] = (flux / SIGMA_SB) ** 0.25
    return values, inner_rs


def quantiles(values: np.ndarray) -> dict[str, float | None]:
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        return {"min": None, "median": None, "p95": None, "p99": None, "max": None}
    return {
        "min": float(np.min(finite)),
        "median": float(np.percentile(finite, 50.0)),
        "p95": float(np.percentile(finite, 95.0)),
        "p99": float(np.percentile(finite, 99.0)),
        "max": float(np.max(finite)),
    }


def inspect_collisions(path: Path) -> tuple[dict[str, Any], np.ndarray, dict[str, Any]]:
    metadata = json.loads(Path(str(path) + ".json").read_text(encoding="utf-8"))
    records = np.fromfile(path, dtype=COLLISION_DTYPE)
    expected_count = int(metadata["width"]) * int(metadata["height"])
    if records.size != expected_count:
        raise ValueError(f"{path}: {records.size} records, expected {expected_count}")
    hit = records["hit"] == 1
    hits = records[hit]
    if hits.size == 0:
        raise ValueError(f"{path}: no disk hits")

    statuses, counts = np.unique(records["terminal_status"], return_counts=True)
    terminal_counts = {str(int(k)): int(v) for k, v in zip(statuses, counts)}
    mu_encoded = hits["direct_world"][:, 3].astype(np.float64)
    mu_emit = -mu_encoded - 1.0
    temperature = hits["temperature"].astype(np.float64)
    g_factor = hits["v_disk"][:, 0].astype(np.float64)
    mu_correction = hits["v_disk"][:, 3].astype(np.float64)
    radii = hits["emit_r_norm"].astype(np.float64)
    z_norm = hits["emit_z_norm"].astype(np.float64)
    expected_teff, inner_rs = expected_page_thorne_teff(radii, metadata)
    rel_teff = np.abs(temperature - expected_teff) / np.maximum(expected_teff, 1.0)
    peak_expected = float(np.max(expected_teff))
    significant = (
        (expected_teff > 0.1 * peak_expected)
        & (radii > inner_rs + 0.05)
    )
    core = (
        (radii > inner_rs + 0.10)
        & (radii < inner_rs + 0.80 * (float(metadata["rcp"]) - inner_rs))
    )
    if np.count_nonzero(significant) < 32 or np.count_nonzero(core) < 32:
        raise ValueError(f"{path}: insufficient Page--Thorne comparison samples")

    meta_contract = {
        "collisionStride": metadata.get("collisionStride") == 64,
        "spectralEncoding": metadata.get("spectralEncoding") == "gfactor_v1",
        "gFactorEncoding": metadata.get("gFactorEncoding") == G_FACTOR_ENCODING,
        "temperatureEncoding": metadata.get("collisionTemperatureEncoding")
        == TEMPERATURE_ENCODING,
        "temperatureModel": metadata.get("collisionTemperatureModel") == TEMPERATURE_MODEL,
        "emissionAngleEncoding": metadata.get("emissionAngleEncoding") == MU_ENCODING,
        "emissionAngleRoundoffEncoding": metadata.get("emissionAngleRoundoffEncoding")
        == MU_ROUNDOFF_ENCODING,
        "thinSurfaceGeometry": metadata.get("thinSurfaceGeometry") == THIN_GEOMETRY,
        "cleanPhysicalRoute": metadata.get("diskPhysicsMode") == "thin"
        and metadata.get("realismProfile") == "physical"
        and metadata.get("diskAtlasEnabled") is False
        and metadata.get("diskVolumeEnabled") is False
        and float(metadata.get("diskReturningRad", math.nan)) == 0.0
        and metadata.get("diskPrecisionClouds") is False
        and int(metadata.get("motionBlurSamples", 0)) == 1
        and metadata.get("rayBundleSSAA") is False
        and metadata.get("rayBundleJacobian") is False
        and metadata.get("observerWorldlineEnabled") is False,
    }
    gates = {
        "metadata_contract_is_exact": all(meta_contract.values()),
        "hit_flags_are_binary": bool(np.all(np.isin(records["hit"], (0, 1)))),
        "only_physical_terminal_classes": set(int(v) for v in statuses).issubset({1, 2, 3}),
        "hit_terminal_consistency": bool(
            np.all(records["terminal_status"][hit] == 1)
            and np.all(records["terminal_status"][~hit] != 1)
        ),
        "hit_fraction_is_nontrivial": 0.05 < float(np.mean(hit)) < 0.98,
        "surface_fields_are_finite": bool(
            np.all(np.isfinite(temperature))
            and np.all(np.isfinite(g_factor))
            and np.all(np.isfinite(mu_emit))
            and np.all(np.isfinite(mu_correction))
            and np.all(np.isfinite(radii))
            and np.all(np.isfinite(z_norm))
        ),
        "temperature_and_g_are_positive": bool(
            np.all(temperature > 0.0) and np.all(g_factor > 0.0)
        ),
        "mu_sentinel_and_range_are_valid": bool(
            np.all(mu_encoded <= -1.0)
            and np.all(mu_encoded >= -2.0)
            and np.all(mu_emit >= 0.0)
            and np.all(mu_emit <= 1.0)
        ),
        "mu_roundoff_projection_is_explicit_and_bounded": bool(
            np.all(mu_correction >= 0.0)
            and np.all(mu_correction <= MU_PROJECTION_CEILING)
        ),
        "unclamped_g_has_no_legacy_boundary_hits": bool(
            np.count_nonzero(g_factor == 1.0e-4) == 0
            and np.count_nonzero(g_factor == 1.0e4) == 0
        ),
        # An exact equatorial source may retain only the documented numerical
        # root-refinement residual.  A legacy finite-height/probe coordinate is
        # not accepted as provenance for the stored Page--Thorne temperature.
        "equatorial_coordinate_residual_is_bounded": float(np.max(np.abs(z_norm)))
        <= 2.0e-4,
        "radii_cover_isco_to_outer_taper": float(np.min(radii)) >= inner_rs - 2.0e-3
        and float(np.min(radii)) <= inner_rs + 0.05
        and float(np.max(radii)) >= float(metadata["rcp"]) - 0.05
        and float(np.max(radii)) <= float(metadata["rcp"]) + 2.0e-3,
        "page_thorne_temperature_matches_recorded_radius": float(
            np.percentile(rel_teff[significant], 99.0)
        )
        <= 5.0e-3,
        "page_thorne_core_max_error_is_bounded": float(np.max(rel_teff[core])) <= 1.0e-2,
    }
    metrics: dict[str, Any] = {
        "path": str(path),
        "sha256": sha256(path),
        "metadataSHA256": sha256(Path(str(path) + ".json")),
        "metric": metadata["metric"],
        "spin": float(metadata["spin"]),
        "recordCount": int(records.size),
        "hitCount": int(hits.size),
        "hitFraction": float(np.mean(hit)),
        "terminalCounts": terminal_counts,
        "innerRadiusRs": inner_rs,
        "emissionRadiusRs": quantiles(radii),
        "emitZNormAbs": quantiles(np.abs(z_norm)),
        "temperatureK": quantiles(temperature),
        "gFactor": quantiles(g_factor),
        "muEmit": quantiles(mu_emit),
        "muRoundoffCorrection": quantiles(mu_correction),
        "muRoundoffProjectionCount": int(np.count_nonzero(mu_correction > 0.0)),
        "pageThorneRelativeErrorAll": quantiles(rel_teff),
        "pageThorneRelativeErrorSignificant": quantiles(rel_teff[significant]),
        "pageThorneRelativeErrorCore": quantiles(rel_teff[core]),
        "pageThorneSignificantCount": int(np.count_nonzero(significant)),
        "pageThorneCoreCount": int(np.count_nonzero(core)),
        "metadataContract": meta_contract,
        "gates": gates,
        "passed": all(gates.values()),
    }
    return metadata, records, metrics


def convert_and_inspect(
    args: argparse.Namespace,
    case_dir: Path,
    metadata: dict[str, Any],
    records: np.ndarray,
    env: dict[str, str],
) -> dict[str, Any]:
    collisions = case_dir / "collisions.bin"
    hdf5_path = case_dir / "observer_spectral_radiance.h5"
    raw_path = case_dir / "ideal_sensor_rggb_u16.raw"
    spectral_command = [
        sys.executable,
        str(SPECTRAL_CONVERTER),
        "--collisions",
        str(collisions),
        "--output",
        str(hdf5_path),
        "--wavelength-min-nm",
        "350",
        "--wavelength-max-nm",
        "1000",
        "--wavelength-samples",
        str(args.wavelength_samples),
        "--chunk-rows",
        "7",
        "--radiance-dtype",
        "float32",
    ]
    run_logged(spectral_command, case_dir / "spectral_converter.log", env)
    camera_command = [
        sys.executable,
        str(CAMERA_CONVERTER),
        "--input-hdf5",
        str(hdf5_path),
        "--output-raw",
        str(raw_path),
        "--f-number",
        "8",
        "--pixel-pitch-m",
        "5e-6",
        "--shutter-proper-seconds",
        "1e-12",
        "--sensor-full-well-electrons",
        "100000",
        "--sensor-read-noise-electrons",
        "0",
        "--sensor-dark-current-electrons-per-second",
        "0",
        "--sensor-conversion-gain-electrons-per-adu-iso100",
        "2",
        "--sensor-iso",
        "100",
        "--sensor-adc-bits",
        "16",
        "--sensor-black-level-adu",
        "512",
        "--sensor-shot-noise",
        "off",
        "--sensor-realization-mode",
        "expectation",
        "--chunk-rows",
        "5",
    ]
    run_logged(camera_command, case_dir / "camera_converter.log", env)

    hit = records["hit"].reshape(int(metadata["height"]), int(metadata["width"])) == 1
    with h5py.File(hdf5_path, "r") as h5:
        radiance = np.asarray(h5["radiance_lambda"][...], dtype=np.float64)
        h5_hit = np.asarray(h5["hit_mask"][...], dtype=np.uint8) != 0
        h5_temperature = np.asarray(h5["temperature_effective_K"][...], dtype=np.float32)
        h5_g = np.asarray(h5["g_factor"][...], dtype=np.float32)
        h5_mu = np.asarray(h5["mu_emit"][...], dtype=np.float32)
        h5_mu_correction = np.asarray(
            h5["mu_emit_roundoff_correction"][...], dtype=np.float32
        )
        attrs = {str(key): value for key, value in h5.attrs.items()}
        radiance_unit = str(h5["radiance_lambda"].attrs.get("unit", ""))
        radiance_frame = str(h5["radiance_lambda"].attrs.get("frame", ""))
    raw_meta = json.loads(Path(str(raw_path) + ".json").read_text(encoding="utf-8"))
    expected_e = np.fromfile(str(raw_path) + ".expected_e.f32", dtype="<f4").reshape(hit.shape)
    measured_e = np.fromfile(str(raw_path) + ".measured_e.f32", dtype="<f4").reshape(hit.shape)
    raw = np.fromfile(raw_path, dtype="<u2").reshape(hit.shape)
    collision_temperature = records["temperature"].reshape(hit.shape)
    collision_g = records["v_disk"][:, 0].reshape(hit.shape)
    collision_mu = (-records["direct_world"][:, 3] - 1.0).reshape(hit.shape)
    collision_mu_correction = records["v_disk"][:, 3].reshape(hit.shape)

    gates = {
        "strict_hdf5_shape_units_frame": radiance.shape
        == (int(metadata["height"]), int(metadata["width"]), args.wavelength_samples)
        and radiance_unit == "W m-2 sr-1 m-1"
        and radiance_frame == "observer-rest-frame",
        "hdf5_preserves_collision_fields": bool(
            np.array_equal(h5_hit, hit)
            and np.array_equal(h5_temperature[hit], collision_temperature[hit])
            and np.array_equal(h5_g[hit], collision_g[hit])
            and np.allclose(h5_mu[hit], collision_mu[hit], rtol=0.0, atol=1.2e-7)
            and np.array_equal(
                h5_mu_correction[hit], collision_mu_correction[hit]
            )
        ),
        "spectral_radiance_is_finite_nonnegative": bool(
            np.all(np.isfinite(radiance)) and np.all(radiance >= 0.0)
        ),
        "hits_emit_and_misses_are_zero": bool(
            np.all(np.max(radiance[hit], axis=-1) > 0.0)
            and np.all(radiance[~hit] == 0.0)
        ),
        "hdf5_provenance_is_strict": attrs.get("schema")
        == "observer_spectral_radiance_v1"
        and bool(attrs.get("absoluteFluxClaimAllowed"))
        and attrs.get("emissionAngleEncoding") == MU_ENCODING
        and attrs.get("emissionAngleRoundoffEncoding") == MU_ROUNDOFF_ENCODING
        and int(attrs.get("emissionAngleRoundoffProjectionCount", -1))
        == int(np.count_nonzero(collision_mu_correction[hit] > 0.0))
        and float(attrs.get("emissionAngleRoundoffProjectionMax", math.inf))
        <= MU_PROJECTION_CEILING
        and attrs.get("gFactorEncoding") == G_FACTOR_ENCODING
        and attrs.get("collisionTemperatureEncoding") == TEMPERATURE_ENCODING
        and attrs.get("collisionTemperatureModel") == TEMPERATURE_MODEL
        and "unresolved states forbidden" in str(attrs.get("rayTerminalStatusContract", ""))
        and attrs.get("sourceCollisionSHA256") == sha256(collisions),
        "raw_buffers_have_expected_shape": raw.size == hit.size
        and expected_e.size == hit.size
        and measured_e.size == hit.size,
        "raw_electrons_are_finite_and_source_masked": bool(
            np.all(np.isfinite(expected_e))
            and np.all(expected_e[hit] > 0.0)
            and np.all(expected_e[~hit] == 0.0)
            and np.array_equal(expected_e, measured_e)
        ),
        "raw_is_absolute_ideal_detector_not_commercial_calibration": raw_meta.get(
            "absoluteFluxClaimAllowed"
        )
        is True
        and raw_meta.get("sourceAttrs", {}).get("detectorResponseProfile")
        == "ideal-unit-qe-monochrome-v1"
        and raw_meta.get("sourceAttrs", {}).get("commercialCameraClaimAllowed") is False
        and raw_meta.get("sensor", {}).get("shotNoise") == "off"
        and raw_meta.get("sensor", {}).get("realizationMode") == "expectation"
        and float(raw_meta.get("sensor", {}).get("adcClippedFraction", math.nan)) == 0.0
        and float(raw_meta.get("sensor", {}).get("fullWellClippedFraction", math.nan)) == 0.0,
    }
    return {
        "spectralHDF5": str(hdf5_path),
        "spectralHDF5SHA256": sha256(hdf5_path),
        "cameraRaw": str(raw_path),
        "cameraRawSHA256": sha256(raw_path),
        "expectedElectronStats": raw_meta.get("expectedElectronStats", {}),
        "rawDigitalStats": raw_meta.get("digitalStats", {}),
        "sourceAttrs": raw_meta.get("sourceAttrs", {}),
        "gates": gates,
        "passed": all(gates.values()),
    }


def main() -> None:
    args = parse_args()
    if args.width <= 0 or args.height <= 0 or args.wavelength_samples < 3:
        raise SystemExit("invalid validation dimensions")
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    derived_data = (
        args.derived_data
        or env.get("BH_DERIVED_DATA_PATH", "")
        or str(out_dir / "DerivedData")
    )
    env["BH_DERIVED_DATA_PATH"] = derived_data
    env["BH_ETA_HISTORY"] = str(out_dir / "eta_history.json")
    env["BH_PYTHON"] = sys.executable

    source_identity = nt_ref.repository_source_identity()
    disk_model_source = (ROOT / "Blackhole/Metal/disk_models.metal").read_text(encoding="utf-8")
    volume_source = read_source(ROOT / "Blackhole/Metal/volume_rt.metal")
    compose_source = (ROOT / "Blackhole/Metal/Compose/helpers.metalh").read_text(encoding="utf-8")
    case_reports: dict[str, Any] = {}
    first = True
    for case in CASES:
        case_dir = out_dir / case.name
        case_dir.mkdir(parents=True, exist_ok=True)
        command = render_command(args, case, case_dir, args.no_build or not first)
        (case_dir / "render_command.json").write_text(
            json.dumps(command, indent=2), encoding="utf-8"
        )
        run_logged(command, case_dir / "render.log", env)
        metadata, records, collision_report = inspect_collisions(case_dir / "collisions.bin")
        bridge_report = convert_and_inspect(args, case_dir, metadata, records, env)
        case_reports[case.name] = {
            "renderCommand": command,
            "collision": collision_report,
            "spectralSensorBridge": bridge_report,
            "passed": collision_report["passed"] and bridge_report["passed"],
        }
        first = False

    spins = {name: row["collision"]["spin"] for name, row in case_reports.items()}
    inner_radii = {
        name: row["collision"]["innerRadiusRs"] for name, row in case_reports.items()
    }
    global_gates = {
        "collision_abi_stride_is_64": COLLISION_DTYPE.itemsize == 64,
        "page_thorne_mirror_is_token_linked": source_identity["linked"] is True,
        "signed_spin_metadata_is_preserved": spins
        == {"schwarzschild": 0.0, "kerr_prograde": 0.9, "kerr_retrograde": -0.9},
        "signed_kerr_isco_ordering_is_physical": inner_radii["kerr_prograde"]
        < inner_radii["schwarzschild"]
        < inner_radii["kerr_retrograde"],
        "strict_surface_g_is_structurally_unclamped":
            disk_model_source.count("gOut = eObs / eEmit;") >= 2
            and "gOut = clamp(eObs / eEmit" not in disk_model_source
            and "gFactor = clamp(gFactor" not in volume_source
            and "return rec.v_disk.x;" in compose_source,
        "strict_surface_mu_projection_is_declared_bounded_and_auditable":
            volume_source.count("constexpr float muProjectionCeiling = 1.9073486328125e-6") == 2
            and "rawMu > 1.0 + muProjectionCeiling" in volume_source
            and "raw > 1.0 + muProjectionCeiling" in volume_source
            and "muRoundoffCorrection = max(rawMu - 1.0, 0.0);" in volume_source
            and "muRoundoffCorrection = max(raw - 1.0, 0.0);" in volume_source
            and volume_source.count("info.v_disk.w = muRoundoffCorrection;") == 2,
        "strict_physical_body_precedes_procedural_clouds":
            "Strict FC0 choke point" in compose_source
            and "return strictThin.bodyRgb;" in compose_source,
        "page_thorne_source_has_no_newtonian_or_temperature_floor_fallback":
            "if (!(rel > 0.0)) return 0.0;" in disk_model_source
            and "if (rel > 0.0) flux *= rel;" not in disk_model_source
            and "return max(pow(t4, 0.25), 1.0)" not in disk_model_source
            and "corr > 0.0 && corr <= 8.0" in disk_model_source
            and volume_source.count(
                "FC_PHYSICS_MODE == 0u && (!(T > 0.0) || !isfinite(T))"
            ) == 2
            and volume_source.count(
                "info.terminalStatus = RayTerminalStatusInvalidState;"
            ) >= 2,
        "all_production_cases_pass": all(row["passed"] for row in case_reports.values()),
    }
    passed = all(global_gates.values())
    report: dict[str, Any] = {
        "benchmark": "PROD-THIN-SPECTRAL-1 production thin surface to ideal sensor",
        "passed": passed,
        "productionThinSpectralBridgePromotion": passed,
        "fullScientificRendererPromotion": False,
        "derivedData": derived_data,
        "renderDimensions": [args.width, args.height],
        "rendererSettings": {
            "hDeltaLambdaOverM": args.h,
            "maxSteps": args.max_steps,
            "kerrTolerance": args.kerr_tol,
            "wavelengthSamples": args.wavelength_samples,
        },
        "pageThorneReference": {
            "kind": "operation-rounded repository equation mirror linked to pinned-SIM5 benchmark",
            "sourceIdentity": source_identity,
            "independentObservedSpectrumComparison": False,
        },
        "cases": case_reports,
        "globalGates": global_gates,
        "scope": [
            "Executes the production Release Metal collision64 route for Schwarzschild and signed Kerr.",
            "Checks source-coordinate/temperature provenance rather than an 8-bit beauty image.",
            "Executes the strict observer spectral-radiance HDF5 and ideal unit-QE RGGB sensor converters.",
            "The ideal detector is a fully specified hypothetical photon counter, not a measured commercial camera.",
            "This gate does not replace geodesic convergence, KERRBB/grtrans observed spectra, returning radiation, or atmosphere/scattering benchmarks.",
        ],
    }
    report_path = out_dir / "production_thin_surface_spectrum_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    if args.quiet:
        print(
            json.dumps(
                {
                    "benchmark": report["benchmark"],
                    "passed": passed,
                    "productionThinSpectralBridgePromotion": passed,
                    "casePassed": {
                        name: row["passed"] for name, row in case_reports.items()
                    },
                    "report": str(report_path),
                },
                indent=2,
                sort_keys=True,
            )
        )
    else:
        print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
