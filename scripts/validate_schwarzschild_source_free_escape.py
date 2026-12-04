#!/usr/bin/env python3
"""Validate certified weak-field stepping without weakening ray terminals.

This scoped regression executes one already-built Release product at three
Schwarzschild step refinements.  It checks that the finite outer boundary,
terminal/hit maps, emission radii, conserved normalization, and null-residual
gate agree while the source-free no-turn certificate only enlarges DP45's
trial-step ceiling.  It is not an external geodesic benchmark or a scientific
promotion gate.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import argparse
import hashlib
import json
import math
import os
import shutil
import stat
import struct
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
TRACE_SOURCE = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
WIDTH = 8
HEIGHT = 6
PIXELS = WIDTH * HEIGHT
COLLISION_STRIDE = 64
ESCAPE_STATUS = 3
INVALID_STATUSES = {0, 4, 5, 6}
ESCAPE_PIXELS = {(2, 4), (5, 4)}
REFINEMENTS = (
    ("h004_n3200", 0.04, 3200),
    ("h002_n6400", 0.02, 6400),
    ("h001_n12800", 0.01, 12800),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--binary", type=Path)
    group.add_argument("--product-dir", type=Path)
    parser.add_argument(
        "--out-dir", type=Path,
        default=Path("/private/tmp/bh_schwarzschild_source_free_escape"),
    )
    parser.add_argument("--timeout-seconds", type=float, default=240.0)
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def regular_nonempty(path: Path) -> bool:
    try:
        return stat.S_ISREG(path.stat().st_mode) and path.stat().st_size > 0
    except OSError:
        return False


def prepare_output(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    protected = {Path("/").resolve(), Path.home().resolve(), ROOT.resolve()}
    if resolved in protected or ROOT.resolve() in resolved.parents or len(resolved.parts) < 3:
        raise ValueError(f"refusing unsafe output directory: {resolved}")
    if resolved.exists():
        if resolved.is_symlink() or not resolved.is_dir():
            raise ValueError(f"output is not a replaceable directory: {resolved}")
        shutil.rmtree(resolved)
    resolved.mkdir(parents=True)
    return resolved


def add_check(
    checks: list[dict[str, Any]], name: str, passed: bool,
    expected: Any, observed: Any,
) -> None:
    checks.append({
        "name": name,
        "passed": bool(passed),
        "expected": expected,
        "observed": observed,
    })


def source_contract(text: str) -> dict[str, bool]:
    helper_name = "trace_schwarzschild_certified_source_free_hmax"
    try:
        helper_start = text.index(f"static inline float {helper_name}")
        helper_end = text.index("static inline bool trace_kerr_outer_boundary_outward", helper_start)
        helper = text[helper_start:helper_end]
        proof_start = text.rfind("// The camera step is intentionally small", 0, helper_start)
        proof_block = text[proof_start:helper_end] if proof_start >= 0 else helper
        surface_start = text.index("static inline bool trace_schwarzschild_surface_ray")
        surface_end = text.index("static inline void trace_update_volume_obs_dir", surface_start)
        kerr_section = text[helper_end:surface_start]
        surface = text[surface_start:surface_end]
    except ValueError:
        return {"source_sections_present": False}
    return {
        "source_sections_present": True,
        "helper_definition_and_one_surface_call_only": text.count(helper_name) == 2,
        "complete_source_support_clearance": (
            "r > max(3.0, sourceMaxM) + boundaryClearance" in helper
            and "r < escapeM" in helper
        ),
        "strict_outward_canonical_rate": "rhs.r > rateMargin" in helper,
        "positive_conserved_radial_potential": (
            "radialPotential > roundoffMargin" in helper
            and "abs(rhs.r * rhs.r - radialPotential) <= consistencyAllowance" in helper
        ),
        "null_gate_not_relaxed": (
            "abs(nullResidual) <= max(8.0 * max(tolerance, 1.0e-6), 5.0e-5)" in helper
            and "if (errNorm <= tolerance)" in text
            and "if (hStep <= hMin * 1.01)" in text
        ),
        "analytic_no_turn_interval_named": (
            "dR/dr = 2 ell^2 (r - 3)/r^4" in proof_block
            and "non-decreasing over [r,r_escape]" in proof_block
        ),
        "trial_ceiling_below_jump_guard": (
            "weakFieldCeiling = 0.02 * r" in helper
            and "20% accepted-step radial jump guard" in proof_block
        ),
        "helper_cannot_write_terminal": "RayTerminalStatus" not in helper,
        "surface_uses_existing_post_step_escape": (
            f"float certifiedHMax = {helper_name}(" in surface
            and "trace_schwarzschild_outer_escape(" in surface
        ),
        "kerr_controller_not_routed_through_helper": helper_name not in kerr_section,
    }


def mutation_results(text: str) -> dict[str, bool]:
    mutations = {
        "remove_source_support_bound": (
            "r > max(3.0, sourceMaxM) + boundaryClearance",
            "r > 3.0 + boundaryClearance",
            "complete_source_support_clearance",
        ),
        "remove_strict_outward_rate": (
            "rhs.r > rateMargin", "rhs.r != 0.0", "strict_outward_canonical_rate",
        ),
        "remove_positive_potential_margin": (
            "radialPotential > roundoffMargin", "radialPotential != 0.0",
            "positive_conserved_radial_potential",
        ),
        "route_kerr_through_helper": (
            "static inline bool trace_kerr_outer_boundary_outward(\n"
            "    thread const KerrState& state,",
            "static inline bool trace_kerr_outer_boundary_outward(\n"
            "    thread const KerrState& state,\n"
            "    // trace_schwarzschild_certified_source_free_hmax",
            "kerr_controller_not_routed_through_helper",
        ),
    }
    caught: dict[str, bool] = {}
    for name, (old, new, gate) in mutations.items():
        if old not in text:
            caught[name] = False
            continue
        mutated = text.replace(old, new, 1)
        caught[name] = not source_contract(mutated).get(gate, False)
    return caught


def common_args(output: Path, h_value: float, max_steps: int) -> list[str]:
    return [
        "--width", str(WIDTH), "--height", str(HEIGHT),
        "--preset", "fast", "--metric", "schwarzschild", "--spin", "0",
        "--camX", "10", "--camY", "0", "--camZ", "3", "--rcp", "100",
        "--disk-mode", "thin", "--presentation-mode", "scientific",
        "--look", "linear", "--background", "off",
        "--trace-hdr-direct", "off", "--h", str(h_value),
        "--maxSteps", str(max_steps), "--output", str(output), "--debug",
    ]


def execute(
    binary: Path, case_dir: Path, args: list[str], timeout_seconds: float,
) -> dict[str, Any]:
    case_dir.mkdir(parents=True, exist_ok=True)
    command = [str(binary), *args]
    env = dict(os.environ)
    env.pop("BH_METALLIB_PATH", None)
    try:
        result = subprocess.run(
            command, cwd=case_dir, env=env, text=True, capture_output=True,
            timeout=timeout_seconds, check=False,
        )
        code: int | None = result.returncode
        stdout, stderr, timed_out = result.stdout, result.stderr, False
    except subprocess.TimeoutExpired as error:
        code = None
        stdout = error.stdout if isinstance(error.stdout, str) else ""
        stderr = error.stderr if isinstance(error.stderr, str) else ""
        stderr += f"\ntimeout after {timeout_seconds:g}s\n"
        timed_out = True
    (case_dir / "stdout.log").write_text(stdout, encoding="utf-8")
    (case_dir / "stderr.log").write_text(stderr, encoding="utf-8")
    return {
        "command": command, "returnCode": code, "timedOut": timed_out,
        "stdoutPath": str(case_dir / "stdout.log"),
        "stderrPath": str(case_dir / "stderr.log"),
        "stderrTail": stderr[-1600:],
    }


def parse_collision(path: Path) -> dict[str, Any]:
    payload = path.read_bytes()
    if len(payload) != PIXELS * COLLISION_STRIDE:
        raise ValueError(f"unexpected collision size: {len(payload)}")
    statuses: list[int] = []
    hit_mask: list[int] = []
    emission_radii: dict[str, float] = {}
    escapes: dict[str, dict[str, float]] = {}
    for index in range(PIXELS):
        offset = index * COLLISION_STRIDE
        hit, _, _, status = struct.unpack_from("<IffI", payload, offset)
        _, emit_r, accepted, affine = struct.unpack_from("<4f", payload, offset + 48)
        x, y = index % WIDTH, index // WIDTH
        key = f"{x},{y}"
        statuses.append(status)
        hit_mask.append(1 if hit else 0)
        if hit:
            emission_radii[key] = emit_r
        if status == ESCAPE_STATUS:
            escapes[key] = {
                "radiusOverEscape": emit_r,
                "acceptedSteps": accepted,
                "affineSpanM": affine,
            }
    return {
        "sha256": sha256(path), "statuses": statuses, "hitMask": hit_mask,
        "counts": dict(sorted(Counter(statuses).items())),
        "emissionRadiiRs": emission_radii, "escapes": escapes,
    }


def parse_invariants(path: Path) -> dict[str, Any]:
    payload = path.read_bytes()
    if len(payload) != PIXELS * 16:
        raise ValueError(f"unexpected linear32 size: {len(payload)}")
    values = struct.unpack(f"<{PIXELS * 4}f", payload)
    statuses: list[int] = []
    rows: dict[str, dict[str, float]] = {}
    for index in range(PIXELS):
        null_residual, energy, angular, status_f = values[index * 4:index * 4 + 4]
        status = int(round(status_f))
        statuses.append(status)
        x, y = index % WIDTH, index // WIDTH
        if (x, y) in ESCAPE_PIXELS:
            rows[f"{x},{y}"] = {
                "maxNormalizedNullResidual": null_residual,
                "energyNormalization": energy,
                "physicalLOverE": angular,
                "terminalStatus": status,
            }
    return {"sha256": sha256(path), "statuses": statuses, "escapeRays": rows}


def main() -> None:
    args = parse_args()
    out_dir = prepare_output(args.out_dir)
    product_dir = args.product_dir.expanduser().resolve() if args.product_dir else None
    binary = (product_dir / "Blackhole") if product_dir else args.binary.expanduser().resolve()
    metallib = binary.parent / "default.metallib"
    checks: list[dict[str, Any]] = []
    add_check(checks, "product.binary", regular_nonempty(binary), True, str(binary))
    add_check(checks, "product.metallib", regular_nonempty(metallib), True, str(metallib))

    text = read_source(TRACE_SOURCE)
    source_checks = source_contract(text)
    for name, passed in source_checks.items():
        add_check(checks, f"source.{name}", passed, True, passed)
    mutations = mutation_results(text)
    for name, caught in mutations.items():
        add_check(checks, f"mutation.{name}", caught, True, caught)

    runs: dict[str, Any] = {}
    evidence: dict[str, Any] = {}
    for label, h_value, max_steps in REFINEMENTS:
        terminal_dir = out_dir / label / "terminal"
        terminal_image = terminal_dir / "image.png"
        terminal_args = common_args(terminal_image, h_value, max_steps)
        terminal_args[terminal_args.index("--debug"):terminal_args.index("--debug")] = [
            "--realism-debug", "ray-terminal-diagnostics",
        ]
        terminal_run = execute(binary, terminal_dir, terminal_args, args.timeout_seconds)
        runs[f"{label}.terminal"] = terminal_run
        add_check(checks, f"{label}.terminal.exit", terminal_run["returnCode"] == 0, 0,
                  terminal_run["returnCode"])

        collision_path = terminal_dir / "image.collisions.bin"
        collision = parse_collision(collision_path) if regular_nonempty(collision_path) else None
        add_check(checks, f"{label}.terminal.collision", collision is not None,
                  PIXELS * COLLISION_STRIDE,
                  collision_path.stat().st_size if collision_path.exists() else None)

        invariant_dir = out_dir / label / "invariants"
        invariant_image = invariant_dir / "image.png"
        linear_path = invariant_dir / "image.linear32"
        invariant_args = common_args(invariant_image, h_value, max_steps)
        insertion = invariant_args.index("--debug")
        invariant_args[insertion:insertion] = [
            "--realism-debug", "schwarzschild-invariants",
            "--linear32-intermediate", "--linear32-out", str(linear_path),
        ]
        invariant_run = execute(binary, invariant_dir, invariant_args, args.timeout_seconds)
        runs[f"{label}.invariants"] = invariant_run
        add_check(checks, f"{label}.invariants.exit", invariant_run["returnCode"] == 0,
                  0, invariant_run["returnCode"])
        invariants = parse_invariants(linear_path) if regular_nonempty(linear_path) else None
        add_check(checks, f"{label}.invariants.linear32", invariants is not None,
                  PIXELS * 16, linear_path.stat().st_size if linear_path.exists() else None)
        evidence[label] = {
            "hM": h_value, "maxSteps": max_steps,
            "terminal": collision, "invariants": invariants,
        }

    usable = all(row["terminal"] and row["invariants"] for row in evidence.values())
    if usable:
        labels = [row[0] for row in REFINEMENTS]
        baseline = evidence[labels[0]]["terminal"]
        for label in labels:
            terminal = evidence[label]["terminal"]
            invariants = evidence[label]["invariants"]
            invalid_count = sum(terminal["counts"].get(code, 0) for code in INVALID_STATUSES)
            add_check(checks, f"{label}.no-unresolved-terminals", invalid_count == 0, 0,
                      invalid_count)
            coords = {tuple(map(int, key.split(","))) for key in terminal["escapes"]}
            add_check(checks, f"{label}.escape-pixels", coords == ESCAPE_PIXELS,
                      sorted(ESCAPE_PIXELS), sorted(coords))
            add_check(checks, f"{label}.terminal-map-refinement-invariant",
                      terminal["statuses"] == baseline["statuses"], True,
                      terminal["statuses"] == baseline["statuses"])
            add_check(checks, f"{label}.hit-map-refinement-invariant",
                      terminal["hitMask"] == baseline["hitMask"], True,
                      terminal["hitMask"] == baseline["hitMask"])
            add_check(checks, f"{label}.invariant-terminal-map-coincident",
                      invariants["statuses"] == terminal["statuses"], True,
                      invariants["statuses"] == terminal["statuses"])

            max_radius_delta = max(
                abs(value - baseline["emissionRadiiRs"][key])
                for key, value in terminal["emissionRadiiRs"].items()
            )
            add_check(checks, f"{label}.hit-radius-refinement-bound-rs",
                      max_radius_delta <= 5.0e-4, "<= 5e-4 rs", max_radius_delta)
            for key, row in terminal["escapes"].items():
                add_check(checks, f"{label}.escape-{key}.integrated-boundary-crossing",
                          1.0 <= row["radiusOverEscape"] <= 1.001,
                          "1 <= r/r_escape <= 1.001", row["radiusOverEscape"])
                add_check(checks, f"{label}.escape-{key}.within-accepted-budget",
                          0 < row["acceptedSteps"] < evidence[label]["maxSteps"],
                          f"0 < accepted < {evidence[label]['maxSteps']}", row["acceptedSteps"])
            for key, row in invariants["escapeRays"].items():
                add_check(checks, f"{label}.escape-{key}.null-bound",
                          row["maxNormalizedNullResidual"] <= 5.0e-5,
                          "<= 5e-5", row["maxNormalizedNullResidual"])
                add_check(checks, f"{label}.escape-{key}.energy-normalization",
                          abs(row["energyNormalization"] - 1.0) <= 2.0e-6,
                          "1 +/- 2e-6", row["energyNormalization"])

        for key in ("2,4", "5,4"):
            radii = [evidence[label]["terminal"]["escapes"][key]["radiusOverEscape"]
                     for label in labels]
            affine = [evidence[label]["terminal"]["escapes"][key]["affineSpanM"]
                      for label in labels]
            nulls = [evidence[label]["invariants"]["escapeRays"][key]
                     ["maxNormalizedNullResidual"] for label in labels]
            angular = [evidence[label]["invariants"]["escapeRays"][key]
                       ["physicalLOverE"] for label in labels]
            overshoot = [value - 1.0 for value in radii]
            add_check(checks, f"escape-{key}.overshoot-refines",
                      overshoot[2] <= overshoot[1] <= overshoot[0],
                      "monotone non-increasing with h/2", overshoot)
            relative_affine_spread = (max(affine) - min(affine)) / max(abs(affine[-1]), 1.0)
            add_check(checks, f"escape-{key}.affine-refinement-spread",
                      relative_affine_spread <= 2.0e-4, "<= 2e-4",
                      relative_affine_spread)
            add_check(checks, f"escape-{key}.null-bounded-all-levels",
                      max(nulls) <= 5.0e-5, "<= 5e-5", nulls)
            add_check(checks, f"escape-{key}.angular-constant-stable",
                      max(angular) - min(angular) <= 2.0e-6, "spread <= 2e-6", angular)

    failed = [check["name"] for check in checks if not check["passed"]]
    report = {
        "schema": "schwarzschild-source-free-escape-validation-v1",
        "verdict": "PASS-SCOPED" if not failed else "FAIL",
        "regressionPassed": not failed,
        "scientificPromotionPassed": False,
        "scope": (
            "Production Schwarzschild thin-surface fixture only; proves bounded, "
            "source-free no-turn step acceleration and endpoint/refinement consistency."
        ),
        "exclusions": [
            "No Kerr controller or terminal is modified or promoted.",
            "No external geodesic reference is compared.",
            "The finite escape sphere remains the production terminal surface.",
        ],
        "fixture": {
            "binary": str(binary), "binarySHA256": sha256(binary),
            "metallib": str(metallib), "metallibSHA256": sha256(metallib),
            "source": str(TRACE_SOURCE), "sourceSHA256": sha256(TRACE_SOURCE),
            "volumeRTFragmentSha256": trace_fragment_hashes(TRACE_SOURCE),
            "width": WIDTH, "height": HEIGHT,
        },
        "sourceChecks": source_checks,
        "mutationGuards": mutations,
        "runs": runs,
        "evidence": evidence,
        "checks": checks,
        "failedChecks": failed,
    }
    report_path = out_dir / "schwarzschild_source_free_escape.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                           encoding="utf-8")
    print(report["verdict"])
    print(f"checks: {len(checks) - len(failed)}/{len(checks)} passed; failed={len(failed)}")
    print(f"report: {report_path}")
    raise SystemExit(0 if not failed else 1)


if __name__ == "__main__":
    main()
