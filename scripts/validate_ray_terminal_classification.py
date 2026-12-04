#!/usr/bin/env python3
"""Validate production ray-terminal classification and boundary convergence.

Two renderer diagnostics are consumed as float32, never inferred from an
8-bit beauty image:

* ``ray-terminal``: RGB is the stable integer class and alpha is 2.
* ``ray-terminal-diagnostics``: for non-hit records, RGB is
  ``(r_final/r_escape, accepted_steps, accumulated_Delta-lambda/M)`` and
  alpha is the exact terminal class from the same trace.

Stable terminal IDs are 0 unset (failure), 1 refined surface hit, 2 horizon
capture, 3 finite outer escape, 4 invalid numerical state, 5 accepted-step
budget exhaustion, and 6 adaptive-rejection guard exhaustion.  The suite
reports critical/separatrix budget pixels; it does not relabel them or force
them to resolve by loosening an accuracy threshold.

For volume transfer, ``hit`` is an orthogonal radiative-contribution flag:
successful volume samples retain terminal status 2 or 3.  Status 1 is reserved
for a geometrical surface event.  Partial volume radiance at status 0/4/5/6 is
rejected rather than committed as a plausible pixel.
"""

from __future__ import annotations

from metal_trace_source import read_source

import argparse
import json
import math
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
RUN_PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"
STATUS_NAMES = {
    0: "unset",
    1: "disk-hit",
    2: "horizon-capture",
    3: "outer-escape",
    4: "invalid-state",
    5: "step-limit",
    6: "adaptive-reject-limit",
}
PHYSICAL_TERMINALS = {1, 2, 3, 4}
BUDGET_TERMINALS = {5, 6}


@dataclass(frozen=True)
class Fixture:
    name: str
    source: str
    metric: str
    spin: float
    extra: tuple[str, ...] = ()
    max_steps: int = 1600
    h_m: float = 0.01
    kerr_substeps: int = 4

    @property
    def target_steps(self) -> int:
        if self.metric == "kerr" and abs(self.spin) > 0.0:
            return min(self.max_steps * self.kerr_substeps, 40000)
        return self.max_steps


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--width", type=int, default=48)
    p.add_argument("--height", type=int, default=27)
    p.add_argument("--quality", choices=("preview", "hq"), default="preview")
    p.add_argument("--out-dir", default="/private/tmp/bh_ray_terminal_classification")
    p.add_argument("--derived-data", default="")
    p.add_argument("--baseline-report", default="")
    p.add_argument("--baseline-derived-data", default="")
    p.add_argument("--skip-baseline-render", action="store_true")
    p.add_argument("--skip-convergence", action="store_true")
    p.add_argument("--skip-g-convergence", action="store_true")
    p.add_argument("--no-build", action="store_true")
    return p.parse_args()


def run(cmd: list[str], env: dict[str, str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=str(ROOT), env=env, check=True)


def render_case(
    args: argparse.Namespace,
    out_dir: Path,
    env: dict[str, str],
    fixture: Fixture,
    debug: str,
    no_build: bool,
    persist_collisions: bool = False,
) -> tuple[Path, Path, Path | None, dict[str, list[str]]]:
    case_dir = out_dir / fixture.name
    case_dir.mkdir(parents=True, exist_ok=True)
    stem = debug.replace("-", "_")
    linear = case_dir / f"{stem}.linear32f32"
    png = case_dir / f"{stem}.png"
    collisions = case_dir / f"{stem}.collisions.bin"
    common = [
        "bash",
        str(RUN_PIPELINE),
        "--source-model",
        fixture.source,
        "--quality",
        args.quality,
        "--presentation",
        "scientific",
        "--look",
        "linear",
        "--kerr-chart", "bl",  # BL-integrator contract; KS is the render default
        "--metric",
        fixture.metric,
        "--spin",
        str(fixture.spin),
        "--width",
        str(args.width),
        "--height",
        str(args.height),
        "--realism-debug",
        debug,
    ]
    common += list(fixture.extra)
    # Keep every convergence fixture self-describing.  Production scientific
    # defaults may increase as the validated affine envelope improves; this
    # validator must still exercise the exact budget recorded by Fixture.
    if "--max-steps" not in common and "--maxSteps" not in common:
        common += ["--max-steps", str(fixture.max_steps)]
    if "--h" not in common:
        common += ["--h", str(fixture.h_m)]
    cmd = common + [
        "--linear32-intermediate",
        "--linear32-out",
        str(linear),
        "--output",
        str(png),
    ]
    if no_build:
        cmd.append("--no-build")
    run(cmd, env)
    commands = {"linear32Diagnostics": cmd}
    collision_result: Path | None = None
    if persist_collisions:
        collision_png = case_dir / f"{stem}.collision_pass.png"
        collision_cmd = common + [
            "--output", str(collision_png),
            "--collisions-out", str(collisions),
            "--no-build",
        ]
        run(collision_cmd, env)
        commands["collisionEvidence"] = collision_cmd
        collision_result = collisions
    (case_dir / f"{stem}_command.json").write_text(
        json.dumps(commands, indent=2), encoding="utf-8"
    )
    return linear, png, collision_result, commands


def read_collision_orthogonality(path: Path, width: int, height: int) -> dict[str, Any]:
    metadata = json.loads(Path(str(path) + ".json").read_text(encoding="utf-8"))
    stride = int(metadata["collisionStride"])
    payload = path.read_bytes()
    if stride != 64 or len(payload) != width * height * stride:
        raise ValueError(f"{path}: expected {width * height} CollisionInfo/64 records")
    hits = np.empty(width * height, dtype=np.uint32)
    statuses = np.empty(width * height, dtype=np.uint32)
    for index in range(width * height):
        hits[index] = int.from_bytes(payload[index * stride:index * stride + 4], "little")
        statuses[index] = int.from_bytes(payload[index * stride + 12:index * stride + 16], "little")
    failure = np.isin(statuses, (0, 4, 5, 6))
    volume_boundary = np.isin(statuses, (2, 3))
    return {
        "path": str(path),
        "metadataPath": str(path) + ".json",
        "metadataMetalMathMode": metadata.get("metalMathMode"),
        "hitCount": int(np.count_nonzero(hits)),
        "surfaceStatusHitCount": int(np.count_nonzero((hits != 0) & (statuses == 1))),
        "radialBoundaryHitCount": int(np.count_nonzero((hits != 0) & volume_boundary)),
        "failureStatusHitCount": int(np.count_nonzero((hits != 0) & failure)),
        "statusCounts": {
            STATUS_NAMES[index]: int(np.count_nonzero(statuses == index))
            for index in range(7)
        },
    }


def sidecar_math_mode(path: Path) -> str | None:
    metadata = json.loads(Path(str(path) + ".json").read_text(encoding="utf-8"))
    return metadata.get("metalMathMode")


def read_linear(path: Path, width: int, height: int) -> np.ndarray:
    data = np.fromfile(path, dtype="<f4")
    expected = width * height * 4
    if data.size != expected:
        raise ValueError(f"{path} has {data.size} floats; expected {expected}")
    return data.reshape(height, width, 4)


def status_stats(statuses: np.ndarray) -> dict[str, Any]:
    values, counts = np.unique(statuses, return_counts=True)
    total = int(statuses.size)
    count_map = {STATUS_NAMES.get(int(v), f"unknown-{int(v)}"): int(c) for v, c in zip(values, counts)}
    fractions = {name: count / total for name, count in count_map.items()}
    budget_count = int(np.sum(np.isin(statuses, tuple(BUDGET_TERMINALS))))
    physical_count = int(np.sum(np.isin(statuses, tuple(PHYSICAL_TERMINALS))))
    return {
        "classified_fraction": float(np.mean((statuses >= 1) & (statuses <= 6))),
        "unset_count": int(np.sum(statuses == 0)),
        "unknown_count": int(np.sum((statuses < 0) | (statuses > 6))),
        "counts": count_map,
        "fractions": fractions,
        "status_ids": sorted(int(v) for v in values),
        "physical_terminal_fraction": physical_count / total,
        "accepted_step_budget_fraction": float(np.mean(statuses == 5)),
        "adaptive_rejection_guard_fraction": float(np.mean(statuses == 6)),
        "budget_limited_fraction": budget_count / total,
    }


def read_terminal(path: Path, width: int, height: int) -> tuple[dict[str, Any], np.ndarray]:
    image = read_linear(path, width, height)
    rgb = image[..., :3]
    raw = rgb[..., 0]
    rounded = np.rint(raw)
    statuses = rounded.astype(np.int64)
    stats = status_stats(statuses)
    stats.update(
        {
            "finite_fraction": float(np.mean(np.isfinite(image))),
            "alpha_values": [float(v) for v in np.unique(image[..., 3])],
            "channel_spread_max": float(
                max(np.max(np.abs(rgb[..., 0] - rgb[..., 1])), np.max(np.abs(rgb[..., 0] - rgb[..., 2])))
            ),
            "integer_error_max": float(np.max(np.abs(raw - rounded))),
        }
    )
    return stats, statuses


def quantiles(values: np.ndarray) -> dict[str, float | None]:
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        return {"min": None, "p05": None, "median": None, "p95": None, "max": None, "mean": None}
    return {
        "min": float(np.min(finite)),
        "p05": float(np.percentile(finite, 5)),
        "median": float(np.median(finite)),
        "p95": float(np.percentile(finite, 95)),
        "max": float(np.max(finite)),
        "mean": float(np.mean(finite)),
    }


def telemetry_for_status(
    image: np.ndarray,
    statuses: np.ndarray,
    status_id: int,
    fixture: Fixture,
) -> dict[str, Any]:
    mask = statuses == status_id
    count = int(np.sum(mask))
    # A successful volumetric ray can retain hit=1 while its orthogonal radial
    # terminal is capture/escape. CollisionInfo then intentionally owns the
    # RGB payload for the source sample, and trace_record_terminal_diagnostics
    # does not overwrite it. The linear terminal alpha remains authoritative,
    # but without the parallel CollisionInfo hit mask these RGB values must not
    # be misreported as convergence telemetry.
    if fixture.source == "volumetric-visible-disk-v1" and status_id in (2, 3):
        empty = np.asarray([], dtype=np.float32)
        return {
            "count": count,
            "diagnostic_count": 0,
            "excluded_source_payload_count": count,
            "payload_scope": "unavailable-for-volume-hit-capable-physical-terminal",
            "r_final_over_r_escape": quantiles(empty),
            "accepted_steps": quantiles(empty),
            "affine_span_m": quantiles(empty),
            "mean_h_m": quantiles(empty),
            "mean_h_over_requested_h": quantiles(empty),
            "affine_span_over_nominal_budget": quantiles(empty),
            "samples": [],
        }
    r_ratio = image[..., 0][mask]
    accepted = image[..., 1][mask]
    affine = image[..., 2][mask]
    mean_h = np.divide(affine, accepted, out=np.zeros_like(affine), where=accepted > 0.0)
    nominal_span = fixture.target_steps * fixture.h_m
    rows: list[dict[str, Any]] = []
    for y, x in np.argwhere(mask)[:12]:
        a = float(image[y, x, 1])
        span = float(image[y, x, 2])
        rows.append(
            {
                "x": int(x),
                "y": int(y),
                "r_final_over_r_escape": float(image[y, x, 0]),
                "accepted_steps": a,
                "affine_span_m": span,
                "mean_h_m": span / a if a > 0.0 else 0.0,
            }
        )
    return {
        "count": count,
        "diagnostic_count": count,
        "excluded_source_payload_count": 0,
        "payload_scope": "non-hit-terminal-diagnostic",
        "r_final_over_r_escape": quantiles(r_ratio),
        "accepted_steps": quantiles(accepted),
        "affine_span_m": quantiles(affine),
        "mean_h_m": quantiles(mean_h),
        "mean_h_over_requested_h": quantiles(mean_h / max(fixture.h_m, 1e-30)),
        "affine_span_over_nominal_budget": quantiles(affine / max(nominal_span, 1e-30)),
        "samples": rows,
    }


def read_diagnostics(
    path: Path,
    width: int,
    height: int,
    fixture: Fixture,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    image = read_linear(path, width, height)
    raw_status = image[..., 3]
    rounded = np.rint(raw_status)
    statuses = rounded.astype(np.int64)
    stats = status_stats(statuses)
    stats.update(
        {
            "finite_fraction": float(np.mean(np.isfinite(image))),
            "status_integer_error_max": float(np.max(np.abs(raw_status - rounded))),
            "target_accepted_steps": fixture.target_steps,
            "requested_h_m": fixture.h_m,
            "nominal_affine_budget_m": fixture.target_steps * fixture.h_m,
            "telemetry": {
                STATUS_NAMES[s]: telemetry_for_status(image, statuses, s, fixture)
                for s in (2, 3, 4, 5, 6)
            },
        }
    )
    return stats, statuses, image


def has_ids(stats: dict[str, Any], expected: set[int]) -> bool:
    return expected.issubset(set(stats["status_ids"]))


def terminal_map_comparison(a: np.ndarray, b: np.ndarray) -> dict[str, Any]:
    physical_a = np.isin(a, tuple(PHYSICAL_TERMINALS))
    preserved = (a == b)[physical_a]
    hit_a = a == 1
    hit_b = b == 1
    union = hit_a | hit_b
    return {
        "class_agreement_fraction": float(np.mean(a == b)),
        "base_physical_terminal_class_preserved_fraction": float(np.mean(preserved)) if preserved.size else 1.0,
        "hit_mask_iou": float(np.sum(hit_a & hit_b) / max(int(np.sum(union)), 1)),
        "newly_resolved_pixel_count": int(np.sum(np.isin(a, tuple(BUDGET_TERMINALS)) & np.isin(b, tuple(PHYSICAL_TERMINALS)))),
        "regressed_to_budget_pixel_count": int(np.sum(np.isin(a, tuple(PHYSICAL_TERMINALS)) & np.isin(b, tuple(BUDGET_TERMINALS)))),
    }


def raw_g_stats(image: np.ndarray) -> dict[str, Any]:
    hit = image[..., 3] > 1.0
    g = image[..., 0][hit]
    finite = g[np.isfinite(g)]
    return {
        "hit_count": int(np.sum(hit)),
        "hit_fraction": float(np.mean(hit)),
        "finite_fraction_on_hits": float(finite.size / max(g.size, 1)),
        "g": quantiles(finite),
    }


def raw_g_comparison(a: np.ndarray, b: np.ndarray) -> dict[str, Any]:
    hit_a = a[..., 3] > 1.0
    hit_b = b[..., 3] > 1.0
    common = hit_a & hit_b
    d = a[..., 0][common] - b[..., 0][common]
    return {
        "common_hit_count": int(np.sum(common)),
        "new_hit_count_at_4x": int(np.sum((~hit_a) & hit_b)),
        "lost_hit_count_at_4x": int(np.sum(hit_a & (~hit_b))),
        "common_hit_g_rmse": float(np.sqrt(np.mean(d * d))) if d.size else None,
        "common_hit_g_max_abs": float(np.max(np.abs(d))) if d.size else None,
    }


def fixture_with_budget(base: Fixture, suffix: str, max_steps: int, h_m: float | None = None) -> Fixture:
    h_value = base.h_m if h_m is None else h_m
    extra = list(base.extra)
    extra += ["--max-steps", str(max_steps), "--h", str(h_value)]
    return Fixture(
        name=f"{base.name}_{suffix}",
        source=base.source,
        metric=base.metric,
        spin=base.spin,
        extra=tuple(extra),
        max_steps=max_steps,
        h_m=h_value,
        kerr_substeps=base.kerr_substeps,
    )


def load_baseline_report(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if "cases" not in payload:
        raise ValueError(f"baseline report has no cases: {path}")
    return payload


def baseline_deltas(baseline: dict[str, Any], candidate: dict[str, dict[str, Any]]) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    for name in ("schwarzschild_surface", "kerr_surface", "schwarzschild_volume", "kerr_volume"):
        if name not in baseline.get("cases", {}) or name not in candidate:
            continue
        before = baseline["cases"][name].get("stats", baseline["cases"][name])
        after = candidate[name]["stats"]
        before_step = float(before.get("fractions", {}).get("step-limit", 0.0))
        before_guard = float(before.get("fractions", {}).get("adaptive-reject-limit", 0.0))
        rows[name] = {
            "before_counts": before.get("counts", {}),
            "after_counts": after.get("counts", {}),
            "before_step_limit_fraction": before_step,
            "before_adaptive_reject_fraction": before_guard,
            "after_step_limit_fraction": after["accepted_step_budget_fraction"],
            "after_adaptive_reject_fraction": after["adaptive_rejection_guard_fraction"],
            "combined_budget_fraction_delta_after_minus_before": (
                after["budget_limited_fraction"] - before_step - before_guard
            ),
            "outer_escape_fraction_delta_after_minus_before": (
                float(after.get("fractions", {}).get("outer-escape", 0.0))
                - float(before.get("fractions", {}).get("outer-escape", 0.0))
            ),
        }
    return rows


def source_contract_gates() -> dict[str, bool]:
    swift_abi = (ROOT / "Blackhole" / "Sources" / "Core" / "ABI" / "PackedParams.swift").read_text(encoding="utf-8")
    metal_abi = (ROOT / "Blackhole" / "Metal" / "gr_math.metal").read_text(encoding="utf-8")
    trace = read_source(ROOT / "Blackhole" / "Metal" / "volume_rt.metal")
    bundle = (ROOT / "Blackhole" / "Metal" / "Bundle" / "ray_bundle.metal").read_text(encoding="utf-8")
    volume_commit = (
        ROOT / "Blackhole" / "Metal" / "VolumeTransport" / "commit.metal"
    ).read_text(encoding="utf-8")
    compose = (ROOT / "Blackhole" / "Metal" / "Compose" / "helpers.metalh").read_text(encoding="utf-8")
    cli = (ROOT / "Blackhole" / "Sources" / "Params" / "ParamsBuilderVisual.swift").read_text(encoding="utf-8")
    return {
        "stable_swift_abi_values_and_stride": all(
            token in swift_abi
            for token in (
                "var terminalStatus: UInt32",
                "case unset = 0",
                "case diskHit = 1",
                "case horizonCapture = 2",
                "case outerEscape = 3",
                "case invalidState = 4",
                "case stepLimit = 5",
                "case adaptiveRejectLimit = 6",
                "MemoryLayout<CollisionInfo>.stride == 64",
            )
        ),
        "stable_metal_abi_values": all(
            token in metal_abi
            for token in (
                "RayTerminalStatusUnset          = 0u",
                "RayTerminalStatusDiskHit        = 1u",
                "RayTerminalStatusHorizonCapture = 2u",
                "RayTerminalStatusOuterEscape    = 3u",
                "RayTerminalStatusInvalidState   = 4u",
                "RayTerminalStatusStepLimit      = 5u",
                "RayTerminalStatusAdaptiveRejectLimit = 6u",
            )
        ),
        "finite_camera_safe_escape_radius": all(
            token in trace
            for token in (
                "trace_outer_escape_radius_m",
                "observerRadius + observerMargin",
                "trace_schwarzschild_outer_escape",
                "schwarzschild_rhs_hamiltonian(state, backwardQPhiOverE",
                "rhs.r > 0.0",
                "trace_kerr_outer_boundary_status",
                "state.r * massLen >= escapeRadius",
                "qRadial > 0.0",
                "rayConstants.qT > 0.0",
                "return RayTerminalStatusInvalidState",
            )
        ),
        # Cylindrical radius is valid for disk-hit support, so a global `dxy >`
        # ban falsely rejects the legitimate annulus tests.  Only forbid using
        # that projected radius against the outer escape surface.
        "no_projected_cylindrical_escape_test": (
            re.search(r"dxy\s*(?:>=|>)\s*escape", trace + bundle, re.IGNORECASE) is None
            and re.search(
                r"length\s*\(\s*float2\([^;]+(?:>=|>)\s*escape",
                trace + bundle,
                re.IGNORECASE,
            )
            is None
        ),
        "surface_volume_and_bundle_share_escape_helpers": (
            trace.count("trace_schwarzschild_outer_escape(") >= 3
            and trace.count("trace_kerr_outer_boundary_status(") >= 4
            and "trace_schwarzschild_outer_escape" in bundle
            and "trace_kerr_outer_boundary_status" in bundle
        ),
        "schwarzschild_uses_horizon_regular_canonical_event_bracket": all(
            token in trace
            for token in (
                "trace_schwarzschild_refine_horizon_event",
                "schwarzschild_dp45_trial(stateStart, mid",
                "eventState.r <= horizonRadiusM",
                "return RayTerminalStatusInvalidState",
                "return RayTerminalStatusAdaptiveRejectLimit",
            )
        ) and "trace_schwarzschild_last_finite_capture" not in trace,
        "kerr_adaptive_controller_never_accepts_over_tolerance_min_step": (
            "if (errNorm <= tolerance)" in trace
            and "if (hStep <= hMin * 1.01)" in trace
            and "return RayTerminalStatusAdaptiveRejectLimit;" in trace
            and re.search(r"errNorm\s*<=\s*tol\s*\|\|\s*hStep", trace + bundle) is None
        ),
        "accepted_budget_and_rejection_guard_are_separate": (
            trace.count("accepted < targetSteps && guard >= targetSteps * 12") >= 3
            and trace.count("while (accepted < targetSteps && guard < targetSteps * 12") >= 4
        ),
        "kerr_capture_requires_declared_excision_and_no_turn_certificate": all(
            token in trace
            for token in (
                "trace_kerr_certified_capture_excision",
                "trace_kerr_horizon_boundary_status",
                "trialHorizonStatus == RayTerminalStatusInvalidState",
                "horizonPaddingEpsilon = max(P.eps",
                "potentialHi > derivativeBound * interval + roundoffMargin",
                "BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE",
            )
        ) and "trace_kerr_last_finite_capture" not in trace,
        "surface_thick_volume_reference_and_bundle_use_same_capture_certificate": (
            trace.count("trace_kerr_certified_capture_excision(") >= 5
            and "trace_kerr_certified_capture_excision(" in bundle
            and trace.count("trace_kerr_horizon_boundary_status(") >= 4
            and "trace_kerr_horizon_boundary_status(" in bundle
        ),
        "ray_bundle_uses_shared_strict_kerr_controller": (
            "trace_kerr_adaptive_step(" in bundle
            and "errNorm <= tol || hStep <= hMin" not in bundle
        ),
        "volume_commit_requires_physical_radial_terminal": (
            trace.count("bool physicalTerminal =") >= 2
            and trace.count("physicalTerminal && trace_commit_volume_hit(") >= 2
        ),
        "volume_hit_does_not_overwrite_radial_terminal_status": (
            "info.terminalStatus = RayTerminalStatusDiskHit" not in volume_commit
        ),
        "diagnostics_preserve_abi_and_expose_same_trace_status": all(
            token in trace + compose + cli
            for token in (
                "trace_record_terminal_diagnostics",
                "ray-terminal-diagnostics",
                "comp_ray_terminal_analysis_alpha",
                "realismDebugID = 74",
            )
        ),
        "compact_reader_accepts_status_6": "float(RayTerminalStatusAdaptiveRejectLimit)" in trace,
        "status_6_has_distinct_debug_palette": "if (status == RayTerminalStatusAdaptiveRejectLimit)" in compose,
        "ray_terminal_cli_id_73": "realismDebugID = 73" in cli and "ray-terminal" in cli,
        "miss_records_not_reinitialized": "if (!hit || out.hit == 0u)" not in trace,
    }


def main() -> None:
    args = parse_args()
    if args.width < 20 or args.height < 12:
        raise SystemExit("controlled terminal fixtures require at least 20x12 pixels")
    # HQ writes diagnostics and collisions at its 2x SSAA trace resolution;
    # only the final PNG is downsampled to the requested output dimensions.
    trace_scale = 2 if args.quality == "hq" else 1
    trace_width = args.width * trace_scale
    trace_height = args.height * trace_scale

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    if args.derived_data:
        env["BH_DERIVED_DATA_PATH"] = args.derived_data
    else:
        env.setdefault("BH_DERIVED_DATA_PATH", str(out_dir / "DerivedData"))
    env["BH_ETA_HISTORY"] = str(out_dir / "eta_history.json")

    pole = ("--camX", "0", "--camY", "0", "--camZ", "18", "--fov", "40", "--roll", "0")
    core = [
        Fixture(
            "schwarzschild_surface",
            "static-transfer-reference-v1",
            "schwarzschild",
            0.0,
            ("--max-steps", "8000", "--h", "0.04"),
            max_steps=8000,
            h_m=0.04,
        ),
        Fixture("kerr_surface", "thin-disk-visible-reference", "kerr", 0.5),
        Fixture("kerr_surface_retrograde", "thin-disk-visible-reference", "kerr", -0.5),
        Fixture("kerr_surface_pole", "thin-disk-visible-reference", "kerr", 0.6, pole),
        Fixture("schwarzschild_volume", "volumetric-visible-disk-v1", "schwarzschild", 0.0, h_m=0.04),
        # The prograde volume ray needs up to 9,398 accepted steps on the
        # controlled 20x12 fixture before reaching the declared outer radial
        # terminal.  Kerr applies kerrSubsteps=4, so max_steps=3,200 declares
        # a 12,800-step envelope with margin.  A separate 1,600-step negative
        # control below proves that status 5 is still preserved when this
        # envelope is deliberately shortened.
        Fixture(
            "kerr_volume", "volumetric-visible-disk-v1", "kerr", 0.5,
            max_steps=3200,
        ),
        Fixture("kerr_volume_retrograde", "volumetric-visible-disk-v1", "kerr", -0.5),
        Fixture("kerr_volume_pole", "volumetric-visible-disk-v1", "kerr", 0.6, pole),
    ]

    rendered: dict[str, dict[str, Any]] = {}
    arrays: dict[str, np.ndarray] = {}
    images: dict[str, np.ndarray] = {}
    first = True
    for fixture in core:
        linear, png, collisions, command = render_case(
            args,
            out_dir / "core",
            env,
            fixture,
            "ray-terminal-diagnostics",
            args.no_build or not first,
            persist_collisions=True,
        )
        first = False
        stats, statuses, image = read_diagnostics(
            linear, trace_width, trace_height, fixture
        )
        arrays[fixture.name] = statuses
        images[fixture.name] = image
        rendered[fixture.name] = {
            "fixture": fixture.__dict__,
            "linear32": str(linear),
            "png": str(png),
            "collisions": str(collisions),
            "command": command,
            "stats": stats,
            "collision": read_collision_orthogonality(
                collisions, trace_width, trace_height
            ),
        }

    forced = Fixture(
        "forced_step_limit",
        "static-transfer-reference-v1",
        "schwarzschild",
        0.0,
        ("--max-steps", "1", "--h", "0.04"),
        max_steps=1,
        h_m=0.04,
    )
    linear, png, collisions, command = render_case(
        args, out_dir / "core", env, forced, "ray-terminal", True,
        persist_collisions=True,
    )
    forced_stats, forced_status = read_terminal(
        linear, trace_width, trace_height
    )
    rendered[forced.name] = {
        "fixture": forced.__dict__,
        "linear32": str(linear),
        "png": str(png),
        "collisions": str(collisions),
        "command": command,
        "stats": forced_stats,
        "collision": read_collision_orthogonality(
            collisions, trace_width, trace_height
        ),
    }
    arrays[forced.name] = forced_status

    # Force both volume routes to terminate on accepted-step budget before a
    # radial boundary.  Any nonzero hit would mean partial transfer escaped
    # into the image despite an unresolved geodesic.
    forced_volume_fixtures = [
        Fixture(
            "forced_schwarzschild_volume_step_limit",
            "volumetric-visible-disk-v1",
            "schwarzschild",
            0.0,
            ("--max-steps", "1", "--h", "0.04"),
            max_steps=1,
            h_m=0.04,
        ),
        Fixture(
            "forced_kerr_volume_step_limit",
            "volumetric-visible-disk-v1",
            "kerr",
            0.5,
            ("--max-steps", "1", "--h", "0.01"),
            max_steps=1,
            h_m=0.01,
        ),
    ]
    for fixture in forced_volume_fixtures:
        linear, png, collisions, command = render_case(
            args, out_dir / "core", env, fixture, "ray-terminal", True,
            persist_collisions=True,
        )
        stats, statuses = read_terminal(linear, trace_width, trace_height)
        arrays[fixture.name] = statuses
        rendered[fixture.name] = {
            "fixture": fixture.__dict__,
            "linear32": str(linear),
            "png": str(png),
            "collisions": str(collisions),
            "command": command,
            "stats": stats,
            "collision": read_collision_orthogonality(
                collisions, trace_width, trace_height
            ),
        }

    # Budget-envelope negative control for the prograde Kerr volume route.
    # This is intentionally the predecessor 1,600 public-step fixture
    # (6,400 accepted Kerr steps).  It must expose status 5 without committing
    # partial volume radiance, while the promoted 3,200-step core fixture must
    # resolve every one of those same rays to capture or escape.
    kerr_volume_low_budget = Fixture(
        "kerr_volume_budget_1x_negative",
        "volumetric-visible-disk-v1",
        "kerr",
        0.5,
        max_steps=1600,
    )
    low_linear, low_png, low_collisions, low_command = render_case(
        args,
        out_dir / "budget_envelope",
        env,
        kerr_volume_low_budget,
        "ray-terminal-diagnostics",
        True,
        persist_collisions=True,
    )
    if low_collisions is None:
        raise RuntimeError("prograde Kerr volume budget control did not persist collisions")
    low_stats, low_statuses, _ = read_diagnostics(
        low_linear, trace_width, trace_height, kerr_volume_low_budget
    )
    low_collision_stats = read_collision_orthogonality(
        low_collisions, trace_width, trace_height
    )
    high_statuses = arrays["kerr_volume"]
    budget_comparison = terminal_map_comparison(low_statuses, high_statuses)
    low_budget_mask = np.isin(low_statuses, tuple(BUDGET_TERMINALS))
    high_physical_mask = np.isin(high_statuses, (2, 3))
    kerr_volume_budget_proof = {
        "interpretation": (
            "The 1x predecessor is an intentional accepted-step-budget negative "
            "control. The 2x core envelope must resolve every predecessor status-5 "
            "pixel to the declared horizon-capture or outer-escape terminal."
        ),
        "lowBudget": {
            "fixture": kerr_volume_low_budget.__dict__,
            "linear32": str(low_linear),
            "png": str(low_png),
            "collisions": str(low_collisions),
            "command": low_command,
            "stats": low_stats,
            "collision": low_collision_stats,
        },
        "promotedCoreBudget": {
            "fixture": rendered["kerr_volume"]["fixture"],
            "stats": rendered["kerr_volume"]["stats"],
            "collision": rendered["kerr_volume"]["collision"],
        },
        "comparison": budget_comparison,
        "previousBudgetPixelCount": int(np.count_nonzero(low_budget_mask)),
        "previousBudgetPixelsResolvedToPhysicalCount": int(
            np.count_nonzero(low_budget_mask & high_physical_mask)
        ),
    }

    convergence: dict[str, Any] = {}
    convergence_gates: dict[str, bool] = {}
    if not args.skip_convergence:
        routes = [
            next(f for f in core if f.name == "kerr_surface"),
            next(f for f in core if f.name == "kerr_volume_retrograde"),
        ]
        for base in routes:
            series_fixtures = [
                base,
                fixture_with_budget(base, "budget_2x", base.max_steps * 2),
                fixture_with_budget(base, "budget_4x", base.max_steps * 4),
            ]
            rows: dict[str, Any] = {"budget_1x": rendered[base.name]}
            status_series = [arrays[base.name]]
            stats_series = [rendered[base.name]["stats"]]
            for label, fixture in zip(("budget_2x", "budget_4x"), series_fixtures[1:]):
                linear, png, collisions, command = render_case(
                    args, out_dir / "convergence" / base.name, env, fixture,
                    "ray-terminal-diagnostics", True
                )
                stats, statuses, _ = read_diagnostics(
                    linear, trace_width, trace_height, fixture
                )
                rows[label] = {
                    "fixture": fixture.__dict__,
                    "linear32": str(linear),
                    "png": str(png),
                    "command": command,
                    "stats": stats,
                }
                status_series.append(statuses)
                stats_series.append(stats)

            refined = fixture_with_budget(base, "step_half_equal_span", base.max_steps * 2, base.h_m * 0.5)
            linear, png, collisions, command = render_case(
                args,
                out_dir / "convergence" / base.name,
                env,
                refined,
                "ray-terminal-diagnostics",
                True,
            )
            refined_stats, refined_status, _ = read_diagnostics(
                linear, trace_width, trace_height, refined
            )
            rows["step_half_equal_nominal_span"] = {
                "fixture": refined.__dict__,
                "linear32": str(linear),
                "png": str(png),
                "command": command,
                "stats": refined_stats,
            }
            comparisons = {
                "budget_1x_to_2x": terminal_map_comparison(status_series[0], status_series[1]),
                "budget_2x_to_4x": terminal_map_comparison(status_series[1], status_series[2]),
                "step_half_equal_nominal_span_vs_1x": terminal_map_comparison(status_series[0], refined_status),
            }
            budget_fractions = [float(s["budget_limited_fraction"]) for s in stats_series]
            route_gate_prefix = f"{base.name}_"
            convergence_gates[route_gate_prefix + "budget_fraction_nonincreasing_1x_2x_4x"] = (
                budget_fractions[1] <= budget_fractions[0] + 1.0 / (trace_width * trace_height)
                and budget_fractions[2] <= budget_fractions[1] + 1.0 / (trace_width * trace_height)
            )
            convergence_gates[route_gate_prefix + "base_physical_events_preserved_at_2x"] = (
                comparisons["budget_1x_to_2x"]["base_physical_terminal_class_preserved_fraction"] >= 0.995
            )
            convergence_gates[route_gate_prefix + "all_budget_runs_finite_and_classified"] = all(
                math.isclose(s["finite_fraction"], 1.0)
                and math.isclose(s["classified_fraction"], 1.0)
                for s in stats_series + [refined_stats]
            )
            for label, stats in zip(("1x", "2x", "4x"), stats_series):
                step_telemetry = stats["telemetry"]["step-limit"]
                accepted = step_telemetry["accepted_steps"]
                target = float(stats["target_accepted_steps"])
                exact = step_telemetry["count"] == 0 or (
                    accepted["min"] is not None
                    and abs(float(accepted["min"]) - target) <= 0.5
                    and abs(float(accepted["max"]) - target) <= 0.5
                )
                convergence_gates[route_gate_prefix + f"status5_means_full_accepted_budget_{label}"] = exact
            convergence[base.name] = {
                "cases": rows,
                "comparisons": comparisons,
                "budget_limited_fraction_1x_2x_4x": budget_fractions,
                "interpretation": (
                    "status 5 records a fully consumed accepted-step budget; status 6 alone records rejection-guard exhaustion. "
                    "The affine-span/nominal-budget and mean-h/requested-h telemetry quantifies adaptive step shrinkage."
                ),
            }

    g_convergence: dict[str, Any] = {"skipped": True}
    g_gate = True
    if not args.skip_g_convergence:
        base = next(f for f in core if f.name == "kerr_surface")
        # raw-g is not a terminal diagnostic and therefore correctly fails
        # closed if any ray remains status 5.  Start this value-convergence
        # comparison at the separately proven 3,200 public-step envelope;
        # retain the predeclared 1x-to-4x ratio and 1e-5 g tolerance.
        g_base_steps = max(base.max_steps * 2, 3200)
        g_cases: dict[str, Any] = {}
        g_arrays: dict[str, np.ndarray] = {}
        for label, fixture in (
            (
                "budget_1x",
                fixture_with_budget(base, "raw_g_budget_1x", g_base_steps),
            ),
            (
                "budget_4x",
                fixture_with_budget(base, "raw_g_budget_4x", g_base_steps * 4),
            ),
        ):
            linear, png, collisions, command = render_case(
                args, out_dir / "g_convergence", env, fixture, "raw-g", True
            )
            image = read_linear(linear, trace_width, trace_height)
            g_arrays[label] = image
            g_cases[label] = {
                "fixture": fixture.__dict__,
                "linear32": str(linear),
                "png": str(png),
                "command": command,
                "stats": raw_g_stats(image),
            }
        comparison = raw_g_comparison(g_arrays["budget_1x"], g_arrays["budget_4x"])
        g_gate = (
            comparison["common_hit_count"] > 0
            and comparison["lost_hit_count_at_4x"] == 0
            and comparison["common_hit_g_max_abs"] is not None
            and float(comparison["common_hit_g_max_abs"]) <= 1e-5
        )
        g_convergence = {
            "skipped": False,
            "budgetEnvelope": {
                "publicMaxSteps1x": g_base_steps,
                "publicMaxSteps4x": g_base_steps * 4,
                "reason": "raw-g fails closed on unresolved terminal status",
            },
            "cases": g_cases,
            "comparison": comparison,
        }

    baseline_payload: dict[str, Any] | None = None
    baseline_source = ""
    if args.baseline_report:
        baseline_source = str(Path(args.baseline_report))
        baseline_payload = load_baseline_report(Path(args.baseline_report))
    elif args.baseline_derived_data and not args.skip_baseline_render:
        baseline_env = env.copy()
        baseline_env["BH_DERIVED_DATA_PATH"] = args.baseline_derived_data
        baseline_env["BH_ETA_HISTORY"] = str(out_dir / "baseline_eta_history.json")
        baseline_cases: dict[str, Any] = {}
        for fixture in [f for f in core if f.name in {"schwarzschild_surface", "kerr_surface", "schwarzschild_volume", "kerr_volume"}]:
            linear, png, collisions, command = render_case(
                args, out_dir / "baseline", baseline_env, fixture, "ray-terminal", True
            )
            stats, _ = read_terminal(linear, trace_width, trace_height)
            baseline_cases[fixture.name] = {
                "linear32": str(linear),
                "png": str(png),
                "command": command,
                "stats": stats,
            }
        baseline_source = args.baseline_derived_data
        baseline_payload = {"cases": baseline_cases}

    comparisons_before_after = baseline_deltas(baseline_payload, rendered) if baseline_payload else {}

    core_stats = {name: row["stats"] for name, row in rendered.items()}
    core_collisions = {name: row["collision"] for name, row in rendered.items()}
    source_gates = source_contract_gates()
    runtime_gates = {
        "all_float_outputs_finite": all(math.isclose(s["finite_fraction"], 1.0) for s in core_stats.values()),
        "all_pixels_have_known_nonzero_terminal_class": all(
            math.isclose(s["classified_fraction"], 1.0) for s in core_stats.values()
        ),
        "diagnostic_status_alpha_is_integer": all(
            row["stats"].get("status_integer_error_max", 0.0) <= 1e-6
            for name, row in rendered.items()
            if name != "forced_step_limit"
        ),
        "raw_terminal_is_integer_monochrome": (
            forced_stats["integer_error_max"] <= 1e-6
            and forced_stats["channel_spread_max"] <= 1e-6
            and forced_stats["alpha_values"] == [2.0]
        ),
        "forced_budget_exhaustion_is_status_5": forced_stats["status_ids"] == [5],
        "schwarzschild_surface_exposes_hit_capture_escape": has_ids(core_stats["schwarzschild_surface"], {1, 2, 3}),
        "prograde_kerr_surface_exposes_hit_escape": has_ids(core_stats["kerr_surface"], {1, 3}),
        "schwarzschild_volume_retains_capture_escape_terminals": (
            set(core_stats["schwarzschild_volume"]["status_ids"]) == {2, 3}
            and core_collisions["schwarzschild_volume"]["radialBoundaryHitCount"] > 0
            and core_collisions["schwarzschild_volume"]["surfaceStatusHitCount"] == 0
        ),
        "prograde_kerr_volume_retains_capture_escape_terminals": (
            set(core_stats["kerr_volume"]["status_ids"]) == {2, 3}
            and core_collisions["kerr_volume"]["radialBoundaryHitCount"] > 0
            and core_collisions["kerr_volume"]["surfaceStatusHitCount"] == 0
        ),
        "prograde_kerr_volume_low_budget_negative_control_exposes_status_5": (
            5 in low_stats["status_ids"]
            and low_stats["telemetry"]["step-limit"]["count"] > 0
            and low_stats["telemetry"]["adaptive-reject-limit"]["count"] == 0
            and math.isclose(low_stats["finite_fraction"], 1.0)
            and math.isclose(low_stats["classified_fraction"], 1.0)
            and low_collision_stats["failureStatusHitCount"] == 0
            and low_collision_stats["metadataMetalMathMode"] == "safe-precise"
            and sidecar_math_mode(low_linear) == "safe-precise"
        ),
        "prograde_kerr_volume_2x_budget_resolves_every_1x_budget_pixel": (
            int(np.count_nonzero(low_budget_mask)) > 0
            and np.all(high_physical_mask[low_budget_mask])
            and budget_comparison["regressed_to_budget_pixel_count"] == 0
            and math.isclose(
                budget_comparison["base_physical_terminal_class_preserved_fraction"],
                1.0,
            )
        ),
        "no_failure_terminal_commits_partial_volume_hit": all(
            row["failureStatusHitCount"] == 0 for row in core_collisions.values()
        ),
        "all_collision_sidecars_declare_safe_precise_math": all(
            row["metadataMetalMathMode"] == "safe-precise"
            for row in core_collisions.values()
        ),
        "all_hdr_sidecars_declare_safe_precise_math": all(
            sidecar_math_mode(Path(row["linear32"])) == "safe-precise"
            for row in rendered.values()
        ),
        "forced_volume_budget_failures_are_status_5_with_zero_hits": all(
            core_stats[name]["status_ids"] == [5]
            and core_collisions[name]["hitCount"] == 0
            for name in (
                "forced_schwarzschild_volume_step_limit",
                "forced_kerr_volume_step_limit",
            )
        ),
        "signed_spin_surface_and_volume_classified": all(
            math.isclose(core_stats[name]["classified_fraction"], 1.0)
            for name in ("kerr_surface_retrograde", "kerr_volume_retrograde")
        ),
        "exact_pole_surface_and_volume_classified": all(
            math.isclose(core_stats[name]["classified_fraction"], 1.0)
            for name in ("kerr_surface_pole", "kerr_volume_pole")
        ),
        "raw_g_common_hits_stable_from_1x_to_4x": g_gate,
    }
    gates = {**source_gates, **runtime_gates, **convergence_gates}

    report: dict[str, Any] = {
        "phase": "GEO-TERM-2 finite radial terminal events and convergence",
        "passed": all(gates.values()),
        "gates": gates,
        "status_abi": STATUS_NAMES,
        "core_cases": rendered,
        "prograde_kerr_volume_budget_envelope": kerr_volume_budget_proof,
        "convergence": convergence,
        "raw_g_convergence": g_convergence,
        "before_after": {
            "source": baseline_source,
            "comparisons": comparisons_before_after,
        },
        "limitations": [
            "Outer escape is a declared camera-safe finite spherical/BL radial surface with outward past-directed radial motion, not mathematical past null infinity.",
            "Status 5 is accepted-step budget exhaustion. Status 6 is exclusively adaptive rejection-attempt guard exhaustion; neither is silently reclassified as escape.",
            "Critical and separatrix rays are reported as budget limited when appropriate. This validator never loosens the Kerr tolerance or forces those pixels to resolve.",
            "Step-halving agreement is reported rather than used as a universal per-pixel equality gate because terminal classes can move at subpixel critical boundaries.",
            "For volumetric transport, CollisionInfo.hit is an orthogonal radiative-contribution flag while terminalStatus remains horizon capture or outer escape. Status 1 is reserved for a refined geometrical surface hit.",
            "Capture/escape RGB convergence telemetry is intentionally unavailable for hit-capable volume fixtures because those CollisionInfo fields retain source payload; terminal alpha and the separately persisted collision hit/status ledger remain authoritative.",
            "The Kerr excision certificate proves terminal capture only. It does not promote unintegrated source or transfer content between the declared conditioning surface and the mathematical horizon.",
        ],
    }
    report_path = out_dir / "ray_terminal_classification_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    summary = {
        "passed": report["passed"],
        "report": str(report_path),
        "core_distributions": {name: row["stats"]["counts"] for name, row in rendered.items()},
        "failed_gates": [name for name, passed in gates.items() if not passed],
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
