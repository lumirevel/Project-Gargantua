#!/usr/bin/env python3
"""GRMHD-VEC-1 validation for pinned HARM primitive vector conversion."""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Tuple

import h5py
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
BUILDER_PATH = ROOT / "Blackhole" / "scripts" / "build_grmhd_volumes.py"
DEFAULT_PRIMARY_ROOT = Path("/private/tmp/grmhd-vec-primary")


def _load_builder() -> Any:
    spec = importlib.util.spec_from_file_location("build_grmhd_volumes", BUILDER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"failed to import {BUILDER_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_fixture(
    path: Path,
    *,
    chart: str = "FMKS",
    version: str = "KHARMA synthetic GRMHD-VEC-1",
    zero_velocity: bool = False,
) -> None:
    n1, n2, n3 = 5, 7, 8
    dx1 = (math.log(10.0) - math.log(2.0)) / (n1 - 1)
    startx1 = math.log(2.0) - 0.5 * dx1
    dx2 = 1.0 / n2
    dx3 = 2.0 * np.pi / n3
    x1 = startx1 + (np.arange(n1) + 0.5) * dx1
    x2 = (np.arange(n2) + 0.5) * dx2
    phi = (np.arange(n3) + 0.5) * dx3
    rr, xx, pp = np.meshgrid(np.exp(x1), x2, phi, indexing="ij")
    prims = np.zeros((n1, n2, n3, 8), dtype=np.float64)
    prims[..., 0] = 1.0 + 0.05 * np.cos(pp)
    prims[..., 1] = 0.12 + 0.01 * np.sin(pp)
    if not zero_velocity:
        prims[..., 2] = 0.025 * np.sin(pp)
        prims[..., 3] = 0.004 * np.cos(2.0 * np.pi * xx)
        prims[..., 4] = 0.018 / np.sqrt(rr) + 0.003 * np.cos(pp)
    prims[..., 5] = 0.015 * np.cos(pp)
    prims[..., 6] = 0.008 * np.sin(2.0 * np.pi * xx)
    prims[..., 7] = 0.022 + 0.004 * np.sin(pp)

    with h5py.File(path, "w") as h5:
        h5.create_dataset("prims", data=prims)
        header = h5.create_group("header")
        header.create_dataset(
            "prim_names",
            data=np.asarray([b"RHO", b"UU", b"U1", b"U2", b"U3", b"B1", b"B2", b"B3"], dtype="S20"),
        )
        header.create_dataset("version", data=np.bytes_(version))
        header.create_dataset("coordinates", data=np.bytes_(chart))
        header.create_dataset("metric", data=np.bytes_(chart))
        header.create_dataset("transform", data=np.bytes_(chart))
        header.create_dataset("a", data=0.7)
        header.create_dataset("startx1", data=startx1)
        header.create_dataset("startx2", data=0.0)
        header.create_dataset("startx3", data=0.0)
        header.create_dataset("dx1", data=dx1)
        header.create_dataset("dx2", data=dx2)
        header.create_dataset("dx3", data=dx3)
        header.create_dataset("hslope", data=0.3)
        header.create_dataset("mks_smooth", data=0.65)
        header.create_dataset("poly_alpha", data=14.0)
        header.create_dataset("poly_xt", data=0.82)
        geom = header.create_group("geom")
        geom.create_dataset("startx1", data=startx1)
        geom.create_dataset("startx2", data=0.0)
        geom.create_dataset("startx3", data=0.0)
        geom.create_dataset("dx1", data=dx1)
        geom.create_dataset("dx2", data=dx2)
        geom.create_dataset("dx3", data=dx3)
        chart_group = geom.create_group(chart.lower())
        chart_group.create_dataset("a", data=0.7)
        chart_group.create_dataset("hslope", data=0.3)
        if chart == "FMKS":
            chart_group.create_dataset("mks_smooth", data=0.65)
            chart_group.create_dataset("poly_alpha", data=14.0)
            chart_group.create_dataset("poly_xt", data=0.82)


def _load_fixture_state(builder: Any, path: Path) -> Tuple[Dict[str, Any], Dict[str, np.ndarray]]:
    with h5py.File(path, "r") as h5:
        ds_map = builder._collect_datasets(h5)
        contract = builder._resolve_source_contract(h5, True, None, "", "auto", None)
        source = builder._inject_primitive_dump(h5, ds_map, contract)
        prims = np.asarray(ds_map["prims"], dtype=np.float64)
        n1, n2, _, _ = prims.shape
        startx1 = float(h5["header/startx1"][()])
        startx2 = float(h5["header/startx2"][()])
        dx1 = float(h5["header/dx1"][()])
        dx2 = float(h5["header/dx2"][()])
        x1 = startx1 + (np.arange(n1) + 0.5) * dx1
        x2 = startx2 + (np.arange(n2) + 0.5) * dx2
        geometry = builder._native_to_ks_geometry(
            h5, source["coordinates"], x1[:, None], x2[None, :], float(source["spin"])
        )
        utilde = prims[..., 2:5]
        b_primitive = prims[..., 5:8]
        native_vectors = builder._harm_native_primitive_four_vectors(
            geometry["nativeCov"], geometry["nativeCon"], utilde, b_primitive
        )
        velocity, magnetic, stats = builder._harm_primitive_vectors_to_renderer(
            h5,
            source["coordinates"],
            float(source["spin"]),
            prims[..., 2],
            prims[..., 3],
            prims[..., 4],
            prims[..., 5],
            prims[..., 6],
            prims[..., 7],
        )
    return {
        "source": source,
        "contract": contract,
        "x1": x1,
        "x2": x2,
        "prims": prims,
        "velocity": velocity,
        "magnetic": magnetic,
        "stats": stats,
    }, {**geometry, **native_vectors}


def _extract_pyharm_reference_functions(variables_path: Path) -> Dict[str, Any]:
    """Execute only the three pinned, dependency-free pyharm formula functions."""
    tree = ast.parse(variables_path.read_text(encoding="utf-8"), filename=str(variables_path))
    wanted = {"lorentz_calc", "ucon_calc", "bcon_calc"}
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in wanted]
    if {node.name for node in nodes} != wanted:
        raise RuntimeError("pinned pyharm primitive functions were not found")
    module = ast.Module(body=nodes, type_ignores=[])
    ast.fix_missing_locations(module)
    namespace: Dict[str, Any] = {"np": np}
    exec(compile(module, str(variables_path), "exec"), namespace)
    return {name: namespace[name] for name in wanted}


def _compare_with_pinned_pyharm(
    state: Dict[str, Any],
    vectors: Dict[str, np.ndarray],
    pyharm_root: Path,
) -> Dict[str, float]:
    funcs = _extract_pyharm_reference_functions(pyharm_root / "pyharm" / "variables.py")

    class FakeDump(dict):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.cache: Dict[str, Any] = {}

    prims = state["prims"]
    native_cov = vectors["nativeCov"]
    native_con = vectors["nativeCon"]
    native_cov_first = np.moveaxis(native_cov, (-2, -1), (0, 1))
    native_con_first = np.moveaxis(native_con, (-2, -1), (0, 1))
    dump = FakeDump(
        U1=prims[..., 2],
        U2=prims[..., 3],
        U3=prims[..., 4],
        uvec=np.moveaxis(prims[..., 2:5], -1, 0),
        B=np.moveaxis(prims[..., 5:8], -1, 0),
        gcov=native_cov_first[..., None],
        gcon=native_con_first[..., None],
        lapse=vectors["alpha"][..., None],
    )
    dump["Gamma"] = funcs["lorentz_calc"](dump)
    dump["ucon"] = funcs["ucon_calc"](dump)
    dump["ucov"] = np.einsum("mnrt,mrtp->nrtp", native_cov_first, dump["ucon"], optimize=True)
    dump["bcon"] = funcs["bcon_calc"](dump)
    ours_ucon = np.moveaxis(vectors["ucon"], -1, 0)
    ours_bcon = np.moveaxis(vectors["bcon"], -1, 0)
    return {
        "gammaMaxAbs": float(np.max(np.abs(dump["Gamma"] - vectors["gamma"]))),
        "uconMaxAbs": float(np.max(np.abs(dump["ucon"] - ours_ucon))),
        "bconMaxAbs": float(np.max(np.abs(dump["bcon"] - ours_bcon))),
    }


def _verify_primary_checkouts(primary_root: Path, pins: Dict[str, Any]) -> Dict[str, Any]:
    result: Dict[str, Any] = {"available": primary_root.is_dir(), "repositories": {}}
    if not primary_root.is_dir():
        return result
    for name in ("pyharm", "iharm3d", "kharma"):
        repo = primary_root / name
        proc = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            text=True,
            capture_output=True,
            check=False,
        )
        commit = proc.stdout.strip() if proc.returncode == 0 else ""
        result["repositories"][name] = {
            "expected": pins[name]["commit"],
            "actual": commit,
            "matched": commit == pins[name]["commit"],
        }
    result["allMatched"] = all(v["matched"] for v in result["repositories"].values())
    return result


def _run_builder(source: Path, out_dir: Path, extra: list[str] | None = None) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        str(BUILDER_PATH),
        "--input",
        str(source),
        "--vol0",
        str(out_dir / "vol0.bin"),
        "--vol1",
        str(out_dir / "vol1.bin"),
        "--meta",
        str(out_dir / "meta.json"),
        "--nr",
        "7",
        "--nphi",
        "8",
        "--nz",
        "5",
        "--r-min",
        "1.0",
        "--r-max",
        "4.0",
        "--z-max",
        "1.0",
    ]
    if extra:
        cmd.extend(extra)
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"builder failed\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}")
    return json.loads((out_dir / "meta.json").read_text(encoding="utf-8"))


def _residual_value(residuals: Dict[str, Any], source_grid: str, target_grid: str) -> float:
    """Accept the source-grid GRMHD-VEC-1 and native target-closure ledgers."""
    value = residuals.get(target_grid, residuals.get(source_grid, float("inf")))
    return float(value)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="/private/tmp/bh_grmhd_primitive_vector_validation")
    parser.add_argument("--primary-source-root", default=str(DEFAULT_PRIMARY_ROOT))
    parser.add_argument("--require-primary-source", action="store_true")
    parser.add_argument(
        "--real-snapshot",
        default=str(ROOT / "data" / "grmhd" / "SANE_a0_torus.out0.05010.h5"),
    )
    parser.add_argument("--skip-real", action="store_true")
    args = parser.parse_args()
    out_dir = Path(args.out_dir).expanduser().resolve()
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    builder = _load_builder()
    checks: Dict[str, bool] = {}
    details: Dict[str, Any] = {}

    fixture = out_dir / "synthetic_fmks.h5"
    _write_fixture(fixture)
    state, vectors = _load_fixture_state(builder, fixture)
    residuals = state["stats"]["residuals"]
    tolerances = state["stats"]["tolerances"]
    checks["synthetic_four_vector_invariants"] = all(
        np.isfinite(residuals[key]) and residuals[key] <= tolerances[key] for key in residuals
    )
    details["syntheticResiduals"] = residuals

    # Independent finite differences of the native->KS coordinate map.
    eps = 1.0e-6
    x1_grid, x2_grid = np.broadcast_arrays(state["x1"][:, None], state["x2"][None, :])
    with h5py.File(fixture, "r") as h5:
        theta_p1 = builder._native_theta_and_derivatives(h5, "FMKS", x1_grid + eps, x2_grid)[0]
        theta_m1 = builder._native_theta_and_derivatives(h5, "FMKS", x1_grid - eps, x2_grid)[0]
        theta_p2 = builder._native_theta_and_derivatives(h5, "FMKS", x1_grid, x2_grid + eps)[0]
        theta_m2 = builder._native_theta_and_derivatives(h5, "FMKS", x1_grid, x2_grid - eps)[0]
    jac = vectors["jacobian"]
    jacobian_fd_error = max(
        float(np.max(np.abs(jac[..., 1, 1] - np.exp(x1_grid)))),
        float(np.max(np.abs(jac[..., 2, 1] - (theta_p1 - theta_m1) / (2.0 * eps)))),
        float(np.max(np.abs(jac[..., 2, 2] - (theta_p2 - theta_m2) / (2.0 * eps)))),
    )
    checks["fmks_jacobian_finite_difference"] = jacobian_fd_error < 2.0e-8
    details["fmksJacobianMaxAbsError"] = jacobian_fd_error

    # Pullback metric must preserve arbitrary four-vector norms.
    rng = np.random.default_rng(20260712)
    native_test = rng.normal(size=(*x1_grid.shape, 4))
    ks_test = np.einsum("rtma,rta->rtm", jac, native_test, optimize=True)
    norm_native = np.einsum(
        "rta,rtab,rtb->rt", native_test, vectors["nativeCov"], native_test, optimize=True
    )
    norm_ks = np.einsum("rtm,rtmn,rtn->rt", ks_test, vectors["ksCov"], ks_test, optimize=True)
    metric_pullback_error = float(np.max(np.abs(norm_native - norm_ks)))
    checks["native_ks_metric_pullback"] = metric_pullback_error < 2.0e-10
    details["metricPullbackMaxAbsError"] = metric_pullback_error

    # Normal-observer rest primitive must map to zero local three-velocity.
    rest_fixture = out_dir / "synthetic_rest.h5"
    _write_fixture(rest_fixture, zero_velocity=True)
    rest_state, _ = _load_fixture_state(builder, rest_fixture)
    rest_speed = np.sqrt(sum(component * component for component in rest_state["velocity"]))
    rest_speed_max = float(np.max(np.abs(rest_speed)))
    checks["utilde_zero_is_normal_observer_rest"] = rest_speed_max < 2.0e-13
    details["restSpeedMax"] = rest_speed_max

    primary_root = Path(args.primary_source_root).expanduser().resolve()
    checkout = _verify_primary_checkouts(primary_root, builder.PRIMITIVE_VECTOR_REFERENCE_PINS)
    details["primarySourceCheckout"] = checkout
    checks["primary_source_pins_declared"] = all(
        len(v.get("commit", "")) == 40 for v in builder.PRIMITIVE_VECTOR_REFERENCE_PINS.values()
    )
    if checkout.get("available"):
        checks["primary_source_checkout_commits_match"] = bool(checkout.get("allMatched"))
        pyharm_comparison = _compare_with_pinned_pyharm(
            state, vectors, primary_root / "pyharm"
        )
        checks["pinned_pyharm_primitive_equations_match"] = max(pyharm_comparison.values()) < 2.0e-13
        details["pyharmComparison"] = pyharm_comparison
    elif args.require_primary_source:
        checks["primary_source_checkout_commits_match"] = False

    meta = _run_builder(fixture, out_dir / "roundtrip", ["--primitive-vector-mode", "exact"])
    checks["hdf5_roundtrip_exact_contract"] = (
        meta["primitiveVectorTransform"]["resolved"] == "exact-harm-utilde-ct-b"
        and meta["primitiveVectorTransform"]["scientificPreprocess"] is True
        and meta["primitiveVectorTransform"]["storedVectorSourceFaithful"] is True
        and meta["sourceFidelity"]["sourceFieldsFaithful"] is True
        and meta["sourceFidelity"]["postprocessModified"] is False
        and meta["velocity"]["primitiveVectorTransformScientific"] is True
        and meta["mapping"]["primitiveVectorStatus"].startswith("exact and source-faithful")
    )
    details["roundtripContract"] = meta["primitiveVectorTransform"]
    filtered_meta = _run_builder(
        fixture,
        out_dir / "filtered_vectors",
        ["--primitive-vector-mode", "exact", "--phi-contrast", "1.4"],
    )
    checks["post_transform_filter_is_disclosed_as_diagnostic"] = (
        filtered_meta["primitiveVectorTransform"]["scientificPreprocess"] is True
        and filtered_meta["primitiveVectorTransform"]["postprocessModified"] is True
        and filtered_meta["primitiveVectorTransform"]["storedVectorSourceFaithful"] is False
        and filtered_meta["sourceFidelity"]["sourceFieldsFaithful"] is False
        and filtered_meta["sourceFidelity"]["resolvedPolicy"] == "diagnostic-filtered-surrogate"
        and bool(filtered_meta["primitiveVectorTransform"]["warnings"])
    )

    unknown_source = dict(state["source"])
    unknown_source["codeVersion"] = "unidentified primitive producer"
    resolved, warnings = builder._primitive_vector_mode(unknown_source, "auto")
    checks["unknown_primitive_convention_falls_back_to_diagnostic"] = (
        resolved == "diagnostic" and bool(warnings)
    )
    try:
        builder._primitive_vector_mode(unknown_source, "exact")
        exact_rejected = False
    except ValueError:
        exact_rejected = True
    checks["unknown_primitive_convention_rejected_in_exact_mode"] = exact_rejected
    unknown_fixture = out_dir / "synthetic_unknown_producer.h5"
    _write_fixture(unknown_fixture, version="unidentified primitive producer")
    unknown_meta = _run_builder(unknown_fixture, out_dir / "unknown_auto")
    checks["unknown_hdf5_auto_path_remains_diagnostic"] = (
        unknown_meta["primitiveVectorTransform"]["resolved"] == "diagnostic"
        and unknown_meta["primitiveVectorTransform"]["scientificPreprocess"] is False
        and bool(unknown_meta["primitiveVectorTransform"]["warnings"])
    )
    try:
        _run_builder(
            unknown_fixture,
            out_dir / "unknown_exact_reject",
            ["--primitive-vector-mode", "exact"],
        )
        unknown_exact_hdf5_rejected = False
    except RuntimeError:
        unknown_exact_hdf5_rejected = True
    checks["unknown_hdf5_exact_path_rejected"] = unknown_exact_hdf5_rejected

    mks_fixture = out_dir / "synthetic_mks.h5"
    _write_fixture(mks_fixture, chart="MKS")
    mks_meta = _run_builder(mks_fixture, out_dir / "mks_roundtrip", ["--primitive-vector-mode", "exact"])
    checks["mks_exact_vector_path"] = (
        mks_meta["primitiveVectorTransform"]["resolved"] == "exact-harm-utilde-ct-b"
        and _residual_value(
            mks_meta["primitiveVectorTransform"]["details"]["residuals"],
            "uNormMaxAbs",
            "uNormKSMaxAbs",
        ) < 2.0e-9
    )

    real_path = Path(args.real_snapshot).expanduser().resolve()
    if not args.skip_real and real_path.is_file():
        real_meta = _run_builder(
            real_path,
            out_dir / "real_snapshot",
            [
                "--primitive-vector-mode", "exact",
                # The a=0 BL chart is open only for r/r_s>1; equality is the
                # Schwarzschild horizon and must remain a hard rejection.
                # Stay far enough outside the coordinate singularity for a
                # binary64 KS->BL norm audit to avoid cancellation-dominated
                # residuals; the dedicated horizon test covers fail-closed
                # admission at r/r_s=1.
                "--r-min", "1.1",
                "--r-max", "20.0",
                "--z-max", "4.0",
            ],
        )
        real_residuals = real_meta["primitiveVectorTransform"]["details"]["residuals"]
        checks["real_snapshot_vector_invariants"] = (
            real_meta["primitiveVectorTransform"]["scientificPreprocess"] is True
            and _residual_value(real_residuals, "uNormMaxAbs", "uNormKSMaxAbs") < 2.0e-9
            and _residual_value(real_residuals, "uDotBMaxAbs", "uDotBKSMaxAbs") < 2.0e-8
            and _residual_value(
                real_residuals,
                "bNormFrameMaxAbs",
                "bNormComovingKSMaxAbs",
            ) < 2.0e-8
        )
        details["realSnapshot"] = {
            "path": str(real_path),
            "residuals": real_residuals,
            "gamma": real_meta["primitiveVectorTransform"]["details"]["gamma"],
            "speed": real_meta["primitiveVectorTransform"]["details"]["speed"],
            "bComovingMagnitude": real_meta["primitiveVectorTransform"]["details"]["bComovingMagnitude"],
        }

    passed = all(checks.values())
    metrics = {
        "passed": passed,
        "checks": checks,
        "details": details,
        "referencePins": builder.PRIMITIVE_VECTOR_REFERENCE_PINS,
        "scientificBoundary": (
            "Preprocessing vectors are covariantly defined. The current Metal renderer still uses an "
            "approximate local Doppler/pitch-angle transfer and is not promoted by this gate."
        ),
    }
    metrics_path = out_dir / "grmhd_primitive_vector_validation_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2, sort_keys=True))
    print(f"metrics: {metrics_path}")
    print("GRMHD primitive vector validation:", "PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
