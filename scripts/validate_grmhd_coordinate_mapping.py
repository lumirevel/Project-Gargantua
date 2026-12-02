#!/usr/bin/env python3
"""Synthetic HDF5 regression gate for the GRMHD coordinate/unit bridge."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

import h5py
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "Blackhole" / "scripts" / "build_grmhd_volumes.py"


def _load_builder() -> Any:
    spec = importlib.util.spec_from_file_location("build_grmhd_volumes", BUILDER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"failed to load {BUILDER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_primitive_fixture(
    path: Path,
    *,
    chart: bool = True,
    spin: float = 0.4,
    second_spin: float | None = None,
) -> None:
    n1, n2, n3 = 6, 9, 8
    log_r0 = math.log(2.0)
    log_r1 = math.log(8.0)
    dx1 = (log_r1 - log_r0) / float(n1 - 1)
    startx1 = log_r0 - 0.5 * dx1
    prims = np.zeros((n1, n2, n3, 8), dtype=np.float32)
    prims[..., 0] = 2.0  # rho: constant field exposes any artificial coordinate hole
    prims[..., 1] = 0.2
    prims[..., 5] = 0.1
    prims[..., 6] = 0.05
    prims[..., 7] = 0.2

    with h5py.File(path, "w") as h5:
        h5.create_dataset("prims", data=prims)
        header = h5.create_group("header")
        header.create_dataset(
            "prim_names",
            data=np.asarray([b"RHO", b"UU", b"U1", b"U2", b"U3", b"B1", b"B2", b"B3"], dtype="S20"),
        )
        header.create_dataset("a", data=spin)
        if chart:
            header.create_dataset("coordinates", data=np.bytes_("FMKS"))
            header.create_dataset("metric", data=np.bytes_("FMKS"))
            header.create_dataset("transform", data=np.bytes_("FMKS"))
        header.create_dataset("version", data=np.bytes_("KHARMA synthetic coordinate fixture"))
        header.create_dataset("startx1", data=startx1)
        header.create_dataset("startx2", data=0.0)
        header.create_dataset("startx3", data=0.0)
        header.create_dataset("dx1", data=dx1)
        header.create_dataset("dx2", data=1.0 / n2)
        header.create_dataset("dx3", data=2.0 * np.pi / n3)
        header.create_dataset("hslope", data=0.3)
        header.create_dataset("mks_smooth", data=0.7)
        header.create_dataset("poly_alpha", data=14.0)
        header.create_dataset("poly_xt", data=0.82)
        geom = header.create_group("geom")
        geom.create_dataset("startx1", data=startx1)
        geom.create_dataset("startx2", data=0.0)
        geom.create_dataset("startx3", data=0.0)
        geom.create_dataset("dx1", data=dx1)
        geom.create_dataset("dx2", data=1.0 / n2)
        geom.create_dataset("dx3", data=2.0 * np.pi / n3)
        fmks = geom.create_group("fmks")
        fmks.create_dataset("a", data=spin if second_spin is None else second_spin)
        fmks.create_dataset("hslope", data=0.3)
        fmks.create_dataset("mks_smooth", data=0.7)
        fmks.create_dataset("poly_alpha", data=14.0)
        fmks.create_dataset("poly_xt", data=0.82)


def _run_builder(source: Path, out: Path, extra: list[str] | None = None) -> Dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        str(BUILDER),
        "--input",
        str(source),
        "--vol0",
        str(out / "vol0.bin"),
        "--vol1",
        str(out / "vol1.bin"),
        "--meta",
        str(out / "meta.json"),
        "--nr",
        "7",
        "--nphi",
        "8",
        "--nz",
        "7",
        "--r-min",
        "1.0",
        "--r-max",
        "4.0",
        "--r-warp",
        "1.0",
        "--z-max",
        "1.5",
        "--electron-model",
        "single-temp",
    ]
    if extra:
        cmd.extend(extra)
    result = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(
            f"builder failed ({result.returncode})\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return json.loads((out / "meta.json").read_text(encoding="utf-8"))


def _expect_rejection(source: Path, out: Path, expected: str) -> bool:
    out.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        str(BUILDER),
        "--input",
        str(source),
        "--vol0",
        str(out / "vol0.bin"),
        "--vol1",
        str(out / "vol1.bin"),
        "--meta",
        str(out / "meta.json"),
        "--nr",
        "4",
        "--nphi",
        "4",
        "--nz",
        "3",
    ]
    result = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=False)
    return result.returncode != 0 and expected.lower() in (result.stdout + result.stderr).lower()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out-dir",
        default="/private/tmp/bh_grmhd_coordinate_validation",
        help="temporary fixture and metrics directory",
    )
    args = parser.parse_args()
    out_dir = Path(args.out_dir).expanduser().resolve()
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    builder = _load_builder()

    checks: Dict[str, bool] = {}
    details: Dict[str, Any] = {}

    # Analytic coordinate fixture: fields equal to r and theta must round-trip
    # under the cylindrical target transform, including z > R.
    r_src = np.asarray([1.0, 2.0, 4.0, 8.0])
    x2 = np.linspace(0.08, 0.92, 7)
    theta_map = np.empty((r_src.size, x2.size), dtype=np.float64)
    for i, radius in enumerate(r_src):
        theta_map[i] = np.pi * x2 + 0.12 * np.exp(-0.3 * radius) * np.sin(2.0 * np.pi * x2)
    r_field = np.broadcast_to(r_src[:, None, None], (4, 7, 8)).copy()
    theta_field = np.broadcast_to(theta_map[:, :, None], (4, 7, 8)).copy()
    r_dst = np.asarray([1.5, 3.0])
    z_dst = np.asarray([0.0, 1.0])
    sampled_r = builder._sample_cube_to_rphiz(r_field, r_src, theta_map, r_dst, z_dst, 8)
    sampled_theta = builder._sample_cube_to_rphiz(theta_field, r_src, theta_map, r_dst, z_dst, 8)
    expected_r = np.hypot(z_dst[:, None], r_dst[None, :])
    expected_theta = np.arctan2(r_dst[None, :], z_dst[:, None])
    r_error = float(np.max(np.abs(sampled_r.transpose(0, 2, 1) - expected_r[:, :, None])))
    theta_error = float(np.max(np.abs(sampled_theta.transpose(0, 2, 1) - expected_theta[:, :, None])))
    checks["cylindrical_R_z_to_spherical_r_theta"] = r_error < 1.0e-12 and theta_error < 1.0e-12
    details["analyticMapping"] = {"rMaxAbsError": r_error, "thetaMaxAbsError": theta_error}

    fixture = out_dir / "primitive_fmks.h5"
    _write_primitive_fixture(fixture)
    with h5py.File(fixture, "r") as h5:
        ds_map = builder._collect_datasets(h5)
        contract = builder._resolve_source_contract(h5, True, None, "", "auto", None)
        source = builder._inject_primitive_dump(h5, ds_map, contract)
        native_theta = np.asarray(ds_map["theta"])
        native_r_m = np.asarray(ds_map["r"])
        startx1 = float(h5["header/startx1"][()])
        startx2 = float(h5["header/startx2"][()])
        dx2 = float(h5["header/dx2"][()])
        hslope = float(h5["header/hslope"][()])
        mks_smooth = float(h5["header/mks_smooth"][()])
        poly_alpha = float(h5["header/poly_alpha"][()])
        poly_xt = float(h5["header/poly_xt"][()])
    row_delta = float(np.max(np.abs(native_theta[0] - native_theta[-1])))
    checks["fmks_theta_retains_radius_dependence"] = native_theta.shape == (6, 9) and row_delta > 1.0e-4
    details["fmksTheta"] = {"shape": list(native_theta.shape), "innerOuterMaxDelta": row_delta}

    # Quantify the remaining inverse-map approximation.  The forward FMKS
    # formula is exact at source cell centers; inversion in the volume bridge
    # is piecewise bilinear on the source grid, so its error is resolution
    # dependent rather than a closed-form inverse.
    poly_norm = 0.5 * np.pi / (
        1.0 + (1.0 / (poly_alpha + 1.0)) / np.power(poly_xt, poly_alpha)
    )

    def fmks_theta(x1: float, x2_value: float) -> float:
        th_g = np.pi * x2_value + ((1.0 - hslope) * 0.5) * np.sin(2.0 * np.pi * x2_value)
        y = 2.0 * x2_value - 1.0
        th_j = (
            poly_norm
            * y
            * (1.0 + np.power(y / poly_xt, poly_alpha) / (poly_alpha + 1.0))
            + 0.5 * np.pi
        )
        return float(th_g + np.exp(mks_smooth * (startx1 - x1)) * (th_j - th_g))

    native_x2 = startx2 + (np.arange(native_theta.shape[1]) + 0.5) * dx2
    x2_field = np.broadcast_to(
        native_x2[None, :, None], (native_r_m.size, native_x2.size, 8)
    ).copy()
    inverse_r = np.asarray([1.2, 1.8, 2.8])
    inverse_z = np.asarray([-0.6, 0.0, 0.8])
    sampled_x2 = builder._sample_cube_to_rphiz(
        x2_field, native_r_m * 0.5, native_theta, inverse_r, inverse_z, 8
    )[:, 0, :]
    query_r = np.hypot(inverse_z[:, None], inverse_r[None, :])
    query_theta = np.arctan2(inverse_r[None, :], inverse_z[:, None])
    exact_x2 = np.empty_like(query_r)
    for index in np.ndindex(query_r.shape):
        lo = float(native_x2[0])
        hi = float(native_x2[-1])
        x1_query = math.log(2.0 * float(query_r[index]))
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            if fmks_theta(x1_query, mid) < float(query_theta[index]):
                lo = mid
            else:
                hi = mid
        exact_x2[index] = 0.5 * (lo + hi)
    inverse_x2_error = float(np.max(np.abs(sampled_x2 - exact_x2)))
    checks["fmks_piecewise_inverse_error_bounded_on_coarse_fixture"] = inverse_x2_error < 6.0e-3
    details["fmksTheta"]["coarseN1N2"] = [int(native_r_m.size), int(native_x2.size)]
    details["fmksTheta"]["maxNativeX2InverseError"] = inverse_x2_error
    details["fmksTheta"]["inverseMethod"] = "piecewise bilinear; error decreases with source grid resolution"

    meta = _run_builder(fixture, out_dir / "default")
    checks["kharm_default_radius_M_to_rs"] = (
        abs(float(meta["rToRs"]) - 0.5) < 1.0e-15
        and meta["sourceContract"]["radius"]["convention"] == "geometric_mass_M"
        and meta["sourceContract"]["chart"]["value"] == "FMKS"
        and abs(float(meta["sourceContract"]["spin"]["value"]) - 0.4) < 1.0e-15
    )
    checks["primitive_vector_contract_is_explicit"] = (
        meta["sourceFormat"]["vectorTransformScientific"] is True
        and meta["velocity"]["primitiveVectorTransformScientific"] is True
        and meta["primitiveVectorTransform"]["resolved"] == "exact-harm-utilde-ct-b"
        and meta["primitiveVectorTransform"]["details"]["residuals"]["uNormKSMaxAbs"] < 2.0e-9
    )
    checks["mapping_provenance_recorded"] = (
        meta["mapping"]["targetCoordinateTransform"] == "r_sph=sqrt(R^2+z^2); theta=atan2(R,z)"
        and meta["mapping"]["sourceTheta"]
        == "target theta exactly inverted through theta(x1,x2) before native primitive interpolation"
        and meta["mapping"]["postInterpolationClosure"]["derivedFieldsInterpolated"] is False
    )

    vol0 = np.fromfile(out_dir / "default" / "vol0.bin", dtype=np.float32).reshape(7, 8, 7, 4)
    rho = np.exp(vol0[..., 0].astype(np.float64))
    # z=+1.5, R=1 gives r_sph~=1.803 within the [1,4] r/r_s source.
    # The former |z|<=R test incorrectly zeroed this physically valid cell.
    high_z_density = float(np.median(rho[-1, :, 0]))
    checks["roundtrip_hdf5_has_no_artificial_z_gt_R_hole"] = abs(high_z_density - 2.0) < 2.0e-5
    details["roundtrip"] = {"rhoAtR1Z1p5": high_z_density}

    override_meta = _run_builder(fixture, out_dir / "override", ["--r-to-rs", "0.25"])
    checks["cli_radius_override_honored_and_flagged"] = (
        abs(float(override_meta["rToRs"]) - 0.25) < 1.0e-15
        and bool(override_meta["sourceContract"]["warnings"])
        and override_meta["sourceContract"]["scientificMetadataComplete"] is False
    )
    diagnostic_meta = _run_builder(
        fixture,
        out_dir / "diagnostic_vectors",
        ["--primitive-vector-mode", "diagnostic"],
    )
    checks["primitive_vector_diagnostic_fallback_preserved"] = (
        diagnostic_meta["sourceFormat"]["vectorTransformScientific"] is False
        and diagnostic_meta["primitiveVectorTransform"]["resolved"] == "diagnostic"
        and all("diagnostic" in value for value in diagnostic_meta["velocity"]["componentModes"].values())
    )

    inconsistent_spin = out_dir / "inconsistent_spin.h5"
    _write_primitive_fixture(inconsistent_spin, second_spin=0.5)
    checks["inconsistent_spin_rejected"] = _expect_rejection(
        inconsistent_spin, out_dir / "reject_spin", "inconsistent source spin"
    )
    missing_chart = out_dir / "missing_chart.h5"
    _write_primitive_fixture(missing_chart, chart=False)
    checks["missing_primitive_chart_rejected"] = _expect_rejection(
        missing_chart, out_dir / "reject_chart", "requires source metadata for chart"
    )

    explicit = out_dir / "explicit_missing_metadata.h5"
    with h5py.File(explicit, "w") as h5:
        h5.create_dataset("r", data=np.asarray([1.0, 2.0]))
    with h5py.File(explicit, "r") as h5:
        explicit_contract = builder._resolve_source_contract(h5, False, None, "", "auto", None)
    checks["explicit_missing_metadata_flagged"] = (
        explicit_contract["scientificMetadataComplete"] is False
        and explicit_contract["spin"]["status"] == "missing"
        and explicit_contract["chart"]["status"] == "missing"
        and bool(explicit_contract["warnings"])
    )

    passed = all(checks.values())
    metrics = {
        "passed": passed,
        "checks": checks,
        "details": details,
        "defaultSourceContract": meta["sourceContract"],
        "defaultMapping": meta["mapping"],
        "defaultVelocity": meta["velocity"],
        "fixture": str(fixture),
    }
    metrics_path = out_dir / "grmhd_coordinate_validation_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2, sort_keys=True))
    print(f"metrics: {metrics_path}")
    print("GRMHD coordinate mapping validation:", "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
