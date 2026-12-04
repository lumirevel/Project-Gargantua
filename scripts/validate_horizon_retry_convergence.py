#!/usr/bin/env python3
"""Verify horizon retry and affine-budget changes in the production renderer.

This read-only validator consumes production ``ray-terminal-diagnostics`` and
``raw-g`` float32 outputs.  It is intentionally separate from beauty-image
validation and never edits Metal, Swift, the Xcode project, or render assets.

The matrix distinguishes four questions:

* does the Kerr non-finite-trial retry remove the old h=0.01 invalid/status-6
  population without relabeling established hits or escapes as capture;
* does the horizon-regular Schwarzschild canonical path bracket a declared
  stretched-horizon event, and do its classes/raw g converge under h refinement;
* do explicit h=0.01 1x/2x accepted budgets preserve resolved events and
  remove ordinary step-limit rays;
* do common-hit raw g values remain unchanged when only the budget doubles.

The script can pass its regression contract while still reporting
``scientificPromotionPassed=false``.  In particular, coarse capture versus
refined invalid is a convergence failure, not something that a zero-invalid
coarse map may hide.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import argparse
import hashlib
import json
import math
import os
import struct
import subprocess
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"
DEFAULT_DERIVED_DATA = Path("/private/tmp/BlackholeDD_horizon_retry")
DEFAULT_OUT = Path("/private/tmp/bh_horizon_retry_verify_1")
PRIOR_ROOT = Path("/private/tmp/bh_geo_step_diag_1")
STATUS = {
    0: "unset",
    1: "disk-hit",
    2: "horizon-capture",
    3: "outer-escape",
    4: "invalid-state",
    5: "step-limit",
    6: "adaptive-reject-limit",
}
PHYSICAL = {1, 2, 3, 4}
BUDGET = {5, 6}
PACKED_EPS = 1.0e-5
KERR_CAPTURE_EXCISION_EPS_MULTIPLE = 32.0


@dataclass(frozen=True)
class Route:
    name: str
    source: str
    metric: str
    spin: float
    base_steps: int
    extra: tuple[str, ...] = ()
    kerr_substeps: int = 4

    def target_steps(self, max_steps: int) -> int:
        return min(max_steps * self.kerr_substeps, 40000) if self.metric == "kerr" and self.spin != 0.0 else max_steps


@dataclass(frozen=True)
class Setting:
    label: str
    max_steps: int
    h: float
    tol: float = 1.0e-5


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    p.add_argument("--derived-data", type=Path, default=DEFAULT_DERIVED_DATA)
    p.add_argument("--width", type=int, default=24)
    p.add_argument("--height", type=int, default=14)
    p.add_argument("--resume", action="store_true")
    return p.parse_args()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def run_text(cmd: Sequence[str], *, cwd: Path = ROOT) -> str:
    proc = subprocess.run(list(cmd), cwd=str(cwd), text=True, capture_output=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(cmd)}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc.stdout


def quantiles(values: Iterable[float]) -> dict[str, float | None]:
    data = sorted(x for x in values if math.isfinite(x))
    if not data:
        return {key: None for key in ("min", "p05", "median", "p95", "max", "mean")}

    def percentile(p: float) -> float:
        if len(data) == 1:
            return data[0]
        pos = p * (len(data) - 1)
        lo = int(math.floor(pos))
        hi = int(math.ceil(pos))
        f = pos - lo
        return data[lo] * (1.0 - f) + data[hi] * f

    return {
        "min": data[0], "p05": percentile(0.05), "median": percentile(0.5),
        "p95": percentile(0.95), "max": data[-1], "mean": sum(data) / len(data),
    }


def read_float4(path: Path, width: int, height: int) -> list[tuple[float, float, float, float]]:
    raw = path.read_bytes()
    expected = width * height * 16
    if len(raw) != expected:
        raise RuntimeError(f"{path}: {len(raw)} bytes, expected {expected}")
    values = struct.unpack(f"<{width * height * 4}f", raw)
    return [tuple(values[i:i + 4]) for i in range(0, len(values), 4)]  # type: ignore[list-item]


def statuses_from_diagnostics(image: Sequence[tuple[float, float, float, float]]) -> list[int]:
    result: list[int] = []
    for row in image:
        status = int(round(row[3]))
        if status not in STATUS or status == 0 or abs(row[3] - status) > 1.0e-6:
            raise RuntimeError(f"invalid diagnostics terminal alpha {row[3]}")
        result.append(status)
    return result


def status_stats(
    image: Sequence[tuple[float, float, float, float]],
    statuses: Sequence[int],
    route: Route,
    setting: Setting,
    sidecar: dict[str, Any],
) -> dict[str, Any]:
    counts = Counter(statuses)
    target = route.target_steps(setting.max_steps)
    telemetry: dict[str, Any] = {}
    for status_id in (2, 3, 4, 5, 6):
        rows = [row for row, status in zip(image, statuses) if status == status_id]
        accepted = [row[1] for row in rows]
        affine = [row[2] for row in rows]
        telemetry[STATUS[status_id]] = {
            "count": len(rows),
            "rFinalOverEscape": quantiles(row[0] for row in rows),
            "acceptedSteps": quantiles(accepted),
            "affineSpanM": quantiles(affine),
            "meanStepM": quantiles(
                span / steps for span, steps in zip(affine, accepted) if steps > 0.0
            ),
            "acceptedEqualsTargetFraction": (
                sum(abs(x - target) <= 0.5 for x in accepted) / len(accepted) if accepted else None
            ),
        }
    rcp = float(sidecar["rcp"])
    escape_mult = max(float(sidecar["kerrEscapeMult"]), 1.0)
    observer_event = sidecar.get("observerEventBL")
    if not isinstance(observer_event, list) or len(observer_event) < 2:
        raise RuntimeError("terminal diagnostics sidecar lacks observerEventBL")
    observer_r_m = float(observer_event[1])
    configured_escape_m = escape_mult * max(2.0 * rcp, 2.0)
    observer_escape_m = observer_r_m + max(4.0, 0.125 * observer_r_m)
    escape_r_m = max(configured_escape_m, observer_escape_m)
    if route.metric == "kerr" and route.spin != 0.0:
        horizon_r_m = 1.0 + math.sqrt(max(1.0 - route.spin * route.spin, 0.0))
        capture_guard_r_m = horizon_r_m * (
            1.0 + KERR_CAPTURE_EXCISION_EPS_MULTIPLE * PACKED_EPS
        )
        capture_surface_kind = "certified-kerr-radial-potential-excision"
    else:
        # Schwarzschild helper receives the already stretched horizonRadius.
        horizon_r_m = 2.0 * (1.0 + PACKED_EPS)
        capture_guard_r_m = horizon_r_m
        capture_surface_kind = "refined-schwarzschild-stretched-horizon-event"
    guard_over_escape = capture_guard_r_m / escape_r_m
    # CollisionInfo64 deliberately keeps volume emission coordinates when a
    # radiative contribution exists.  In that case emit_r_norm is not terminal
    # r/r_escape even though alpha still carries the orthogonal radial status.
    # A horizon-shell claim from that payload would be false.  Surface routes
    # have no committed volume hit and retain the terminal telemetry contract.
    capture_shell_audit_eligible = "volume" not in route.name
    capture_r = (
        [row[0] for row, status in zip(image, statuses) if status == 2]
        if capture_shell_audit_eligible else []
    )
    shell_excess = [r - guard_over_escape for r in capture_r]
    outside_guard = [x for x in shell_excess if x > 2.0e-7]

    return {
        "counts": {STATUS[k]: counts.get(k, 0) for k in sorted(STATUS) if counts.get(k, 0)},
        "statusIDs": sorted(counts),
        "classifiedFraction": sum(status in STATUS and status != 0 for status in statuses) / len(statuses),
        "finiteFraction": sum(all(math.isfinite(x) for x in row) for row in image) / len(image),
        "targetAcceptedSteps": target,
        "requestedH": setting.h,
        "nominalAffineCapacity": target * setting.h,
        "budgetFraction": sum(status in BUDGET for status in statuses) / len(statuses),
        "terminalGeometryM": {
            "horizonRadius": horizon_r_m,
            "declaredCaptureSurfaceRadius": capture_guard_r_m,
            "declaredCaptureSurfaceKind": capture_surface_kind,
            "escapeRadius": escape_r_m,
            "captureSurfaceRFinalOverEscape": guard_over_escape,
        },
        "captureShellAudit": {
            "eligible": capture_shell_audit_eligible,
            "scope": (
                "terminal r/r_escape"
                if capture_shell_audit_eligible
                else "not claimed: volume hit payload retains emission coordinates"
            ),
            "captureCount": len(capture_r),
            "outsideDeclaredGuardCount": len(outside_guard),
            "maxRFinalOverEscapeExcess": max(shell_excess, default=None),
            "float32RatioTolerance": 2.0e-7,
        },
        "telemetry": telemetry,
    }


def status_comparison(a: Sequence[int], b: Sequence[int]) -> dict[str, Any]:
    if len(a) != len(b):
        raise RuntimeError("status map sizes differ")
    transitions = Counter((x, y) for x, y in zip(a, b))
    hit_a = [x == 1 for x in a]
    hit_b = [x == 1 for x in b]
    intersection = sum(x and y for x, y in zip(hit_a, hit_b))
    union = sum(x or y for x, y in zip(hit_a, hit_b))
    physical_indices = [i for i, x in enumerate(a) if x in PHYSICAL]
    return {
        "classAgreementFraction": sum(x == y for x, y in zip(a, b)) / len(a),
        "basePhysicalClassPreservedFraction": (
            sum(a[i] == b[i] for i in physical_indices) / len(physical_indices) if physical_indices else 1.0
        ),
        # Volume routes intentionally never use status 1: a radiative
        # contribution is an orthogonal CollisionInfo.hit flag while the ray
        # terminates as capture/escape. Two empty status-1 masks agree exactly.
        "hitIoU": intersection / union if union else 1.0,
        "budgetToPhysical": sum(x in BUDGET and y in PHYSICAL for x, y in zip(a, b)),
        "physicalToBudget": sum(x in PHYSICAL and y in BUDGET for x, y in zip(a, b)),
        "hitOrEscapeToCapture": sum(x in (1, 3) and y == 2 for x, y in zip(a, b)),
        "captureToHitOrEscape": sum(x == 2 and y in (1, 3) for x, y in zip(a, b)),
        "captureToInvalid": sum(x == 2 and y == 4 for x, y in zip(a, b)),
        "invalidToCapture": sum(x == 4 and y == 2 for x, y in zip(a, b)),
        "transitions": {
            f"{STATUS[x]}->{STATUS[y]}": count
            for (x, y), count in sorted(transitions.items())
        },
    }


def raw_g_stats(image: Sequence[tuple[float, float, float, float]]) -> dict[str, Any]:
    values = [row[0] for row in image if row[3] > 1.0]
    return {
        "hitCount": len(values),
        "finiteFractionOnHits": sum(math.isfinite(x) for x in values) / max(len(values), 1),
        "g": quantiles(values),
    }


def raw_g_comparison(
    a: Sequence[tuple[float, float, float, float]],
    b: Sequence[tuple[float, float, float, float]],
) -> dict[str, Any]:
    common = [i for i, (x, y) in enumerate(zip(a, b)) if x[3] > 1.0 and y[3] > 1.0]
    delta = [a[i][0] - b[i][0] for i in common]
    return {
        "commonHitCount": len(common),
        "newHits": sum(x[3] <= 1.0 and y[3] > 1.0 for x, y in zip(a, b)),
        "lostHits": sum(x[3] > 1.0 and y[3] <= 1.0 for x, y in zip(a, b)),
        "commonHitGRMSE": math.sqrt(sum(x * x for x in delta) / len(delta)) if delta else None,
        "commonHitGMaxAbs": max((abs(x) for x in delta), default=None),
    }


def render(
    args: argparse.Namespace,
    out: Path,
    route: Route,
    setting: Setting | None,
    debug: str,
    label: str,
    presentation: str = "scientific",
) -> dict[str, Any]:
    case = out / route.name / label / debug
    case.mkdir(parents=True, exist_ok=True)
    linear = case / "map.linear32f32"
    png = case / "map.png"
    log = case / "render.log"
    command_path = case / "command.json"
    cmd = [
        "bash", str(PIPELINE),
        "--source-model", route.source,
        "--quality", "preview",
        "--presentation", presentation,
        "--look", "linear",
        "--kerr-chart", "bl",  # BL-integrator contract; KS is the render default
        "--metric", route.metric,
        "--spin", str(route.spin),
        "--width", str(args.width),
        "--height", str(args.height),
        "--realism-debug", debug,
        "--linear32-intermediate",
        "--linear32-out", str(linear),
        "--output", str(png),
        "--no-build",
    ]
    if setting is not None:
        cmd += [
            "--max-steps", str(setting.max_steps), "--h", str(setting.h),
            "--kerr-tol", str(setting.tol),
        ]
    cmd += list(route.extra)
    command_path.write_text(json.dumps(cmd, indent=2) + "\n", encoding="utf-8")
    expected_size = args.width * args.height * 16
    started = time.monotonic()
    if not (args.resume and linear.is_file() and linear.stat().st_size == expected_size):
        env = os.environ.copy()
        env["BH_DERIVED_DATA_PATH"] = str(args.derived_data)
        env["BH_ETA_HISTORY"] = str(out / "eta_history.json")
        proc = subprocess.run(cmd, cwd=str(ROOT), env=env, text=True, capture_output=True, check=False)
        log.write_text(proc.stdout + proc.stderr, encoding="utf-8")
        if proc.returncode != 0:
            raise RuntimeError(f"render failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stdout}\n{proc.stderr}")
    elapsed = time.monotonic() - started
    if not linear.is_file() or linear.stat().st_size != expected_size:
        raise RuntimeError(f"missing or truncated output {linear}")
    sidecar = Path(str(linear) + ".json")
    return {
        "linear": str(linear), "png": str(png), "log": str(log),
        "command": cmd, "elapsedSeconds": elapsed,
        "linearSha256": sha256(linear),
        "sidecar": str(sidecar) if sidecar.is_file() else "",
        "sidecarPayload": json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.is_file() else {},
    }


def source_contract() -> dict[str, bool]:
    trace = read_source(ROOT / "Blackhole" / "Metal" / "volume_rt.metal")
    gr = (ROOT / "Blackhole" / "Metal" / "gr_math.metal").read_text(encoding="utf-8")
    bundle = (ROOT / "Blackhole" / "Metal" / "Bundle" / "ray_bundle.metal").read_text(encoding="utf-8")
    builder = (ROOT / "Blackhole" / "Sources" / "Params" / "ParamsBuilder.swift").read_text(encoding="utf-8")
    pipeline = (ROOT / "Blackhole" / "run_pipeline.sh").read_text(encoding="utf-8")
    packing = (ROOT / "Blackhole" / "Sources" / "Params" / "ParamsBuilderPacking.swift").read_text(encoding="utf-8")
    compose = (ROOT / "Blackhole" / "Metal" / "Compose" / "helpers.metalh").read_text(encoding="utf-8")
    return {
        "schwarzschildUsesReducedCanonicalNullHamiltonian": all(
            token in gr for token in (
                "struct SchwarzschildState",
                "schwarzschild_rhs_hamiltonian",
                "float termT = -2.0 * s.pr",
                "float termR = w * pr2",
                "float termPhi = ell2 * invR2",
                "schwarzschild_dp45_trial",
            )
        ),
        "schwarzschildProductionHasNoLegacySecondOrderRK4Call": (
            "rk4_step_h" not in gr
            and "metric_accel" not in gr
            and "schwarzschild_accel" not in gr
            and "kerr_equatorial_accel" not in gr
            and "rk4_step_h" not in trace
            and "rk4_step_h" not in bundle
            and "schwarzschild_backward_past_null_velocity" not in trace
            and "schwarzschild_backward_past_null_velocity" not in bundle
        ),
        "schwarzschildAdaptiveControllerFailsClosed": all(
            token in trace for token in (
                "trace_schwarzschild_adaptive_step",
                "RayTerminalStatusAdaptiveRejectLimit",
                "abs(normalizedNullResidual) > nullTolerance",
                "hStep = max(hMin, hStep * 0.25)",
            )
        ),
        "kerrCaptureRequiresDeclaredNoTurnExcisionCertificate": all(
            token in trace for token in (
                "trace_kerr_certified_capture_excision",
                "trace_kerr_horizon_boundary_status",
                "horizonPaddingEpsilon = max(P.eps",
                "potentialHi > derivativeBound * interval + roundoffMargin",
                "#define BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE 32.0",
            )
        ) and trace.count("trace_kerr_horizon_boundary_status(") == 7
          and trace.count("trialHorizonStatus == RayTerminalStatusInvalidState") == 3
          and "trace_kerr_horizon_boundary_status(" in bundle
          and "trialHorizonStatus == RayTerminalStatusInvalidState" in bundle
          and "trace_kerr_last_finite_capture" not in trace,
        "schwarzschildCaptureRequiresBracketedHorizonEvent": all(
            token in trace for token in (
                "trace_schwarzschild_refine_horizon_event",
                "stateStart.r > horizonRadiusM",
                "crossedTrial.r <= horizonRadiusM",
                "if (crossedHorizon)",
                "info.terminalStatus = RayTerminalStatusHorizonCapture",
            )
        ) and "trace_schwarzschild_last_finite_capture" not in trace,
        "sharedKerrNonfiniteTrialShrinksBeforeInvalid": (
            "static inline uint trace_kerr_adaptive_step" in trace
            and "if (hStep > hMin * 1.01)" in trace
            and "hStep = max(hMin, hStep * 0.25)" in trace
            and trace.count("trace_kerr_adaptive_step(") >= 5
            and "trace_kerr_adaptive_step(" in bundle
        ),
        "kerrMinimumStepMatchesDeclaredConditioningEnvelope": (
            trace.count("float hMin = max(min(P.h * 0.00125, 6.25e-6), 1e-8);") >= 3
        ),
        "highErrorAtMinimumStepIsStatus6NotAccepted": (
            "if (hStep <= hMin * 1.01)" in trace
            and "return RayTerminalStatusAdaptiveRejectLimit;" in trace
            and "if (errNorm <= tol || hStep <= hMin * 1.01)" not in trace
            and "errNorm <= tol || hStep <= hMin" not in bundle
        ),
        "diagnosticsAlphaCarriesExactTerminalStatus": (
            "C.analysisMode == 74u || C.analysisMode == 75u" in compose
            and "float(rec.terminalStatus)" in compose
        ),
        "paramsBuilderScientificRawDefaultAtLeast3200": all(
            token in builder for token in (
                "let auditPresentation",
                '"scientific", "science", "master"',
                '"camera-raw", "camera_raw", "raw", "raw-like", "rawlike"',
                "max(presetDefaults.maxSteps, 3200)",
                'intArg("--maxSteps", default: defaultMaxSteps)',
            )
        ),
        "pipelineScientificRawDefault3200": all(
            token in pipeline for token in (
                "scientific|science|master|camera-raw|camera_raw|raw|raw-like|rawlike)",
                "ETA_MAX_STEPS=3200",
            )
        ),
        "captureShellAuditUsesPackedEpsilonAndProductionFactor": (
            "eps: 1e-5" in packing
            and KERR_CAPTURE_EXCISION_EPS_MULTIPLE == 32.0
        ),
    }


def prior_path(route_name: str, label: str) -> Path | None:
    mapping = {
        ("kerr_surface_prograde", "h01_1x"): PRIOR_ROOT / "kerr_surface_prograde/budget_1x/ray-terminal/map.linear32f32",
        ("kerr_surface_prograde", "h01_2x"): PRIOR_ROOT / "kerr_surface_prograde/budget_2x/ray-terminal/map.linear32f32",
        ("kerr_surface_retrograde", "h01_1x"): PRIOR_ROOT / "kerr_surface_retrograde/budget_1x/ray-terminal/map.linear32f32",
        ("kerr_surface_retrograde", "h01_2x"): PRIOR_ROOT / "kerr_surface_retrograde/budget_2x/ray-terminal/map.linear32f32",
        ("kerr_surface_pole_a05", "h01_1x"): PRIOR_ROOT / "kerr_surface_pole/budget_1x/ray-terminal/map.linear32f32",
        ("kerr_surface_pole_a05", "h01_2x"): PRIOR_ROOT / "kerr_surface_pole/budget_2x/ray-terminal/map.linear32f32",
        ("kerr_volume_prograde", "h01_1x"): PRIOR_ROOT / "kerr_volume_prograde/budget_1x/ray-terminal/map.linear32f32",
        ("kerr_volume_prograde", "h01_2x"): PRIOR_ROOT / "kerr_volume_prograde/budget_2x/ray-terminal/map.linear32f32",
        ("schwarzschild_volume", "h01_2x"): PRIOR_ROOT / "schwarzschild_volume/schwarzschild_h_quarter_converged_budget/ray-terminal/map.linear32f32",
    }
    path = mapping.get((route_name, label))
    return path if path is not None and path.is_file() else None


def old_terminal_status(path: Path, width: int, height: int) -> list[int]:
    image = read_float4(path, width, height)
    result = [int(round(row[0])) for row in image]
    if any(status not in STATUS or status == 0 for status in result):
        raise RuntimeError(f"bad prior status map {path}")
    return result


def main() -> int:
    args = parse_args()
    if args.width != 24 or args.height != 14:
        raise SystemExit("prior-map comparison is frozen at 24x14")
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    binary = args.derived_data / "Build/Products/Release/Blackhole"
    metallib = args.derived_data / "Build/Products/Release/default.metallib"
    if not binary.is_file() or not metallib.is_file():
        raise SystemExit(f"missing frozen Release binary/metallib under {args.derived_data}")

    pole = ("--camX", "0", "--camY", "0", "--camZ", "18", "--fov", "40", "--roll", "0")
    routes = [
        Route("kerr_surface_prograde", "thin-disk-visible-reference", "kerr", 0.5, 1600),
        Route("kerr_surface_retrograde", "thin-disk-visible-reference", "kerr", -0.5, 1600),
        Route("kerr_surface_pole_a05", "thin-disk-visible-reference", "kerr", 0.5, 1600, pole),
        Route("kerr_surface_pole", "thin-disk-visible-reference", "kerr", 0.6, 1600, pole),
        Route("kerr_volume_prograde", "volumetric-visible-disk-v1", "kerr", 0.5, 1600),
        Route("kerr_volume_retrograde", "volumetric-visible-disk-v1", "kerr", -0.5, 1600),
        Route("kerr_volume_pole", "volumetric-visible-disk-v1", "kerr", 0.6, 1600, pole),
        # At h=.01, 6400 Schwarzschild steps retain the old 64 M 1x affine
        # capacity; 12800 is the corresponding 2x comparison.
        Route("schwarzschild_surface_pole", "static-transfer-reference-v1", "schwarzschild", 0.0, 6400, pole, 1),
        Route("schwarzschild_volume", "volumetric-visible-disk-v1", "schwarzschild", 0.0, 6400, (), 1),
        Route("schwarzschild_volume_pole", "volumetric-visible-disk-v1", "schwarzschild", 0.0, 6400, pole, 1),
    ]

    cases: dict[str, Any] = {}
    status_maps: dict[tuple[str, str], list[int]] = {}
    baseline: dict[str, Any] = {}
    for route in routes:
        route_rows: dict[str, Any] = {}
        settings = (
            Setting("h01_1x", route.base_steps, 0.01),
            Setting("h01_2x", route.base_steps * 2, 0.01),
            # Match the converged h01_2x nominal affine capacity.  This keeps
            # h-refinement separate from ordinary accepted-budget exhaustion.
            Setting("h02_equal_span", route.base_steps, 0.02),
        )
        if route.name == "schwarzschild_surface_pole":
            settings += (Setting("h04_equal_span", max(route.base_steps // 2, 1), 0.04),)
        for setting in settings:
            rendered = render(args, out, route, setting, "ray-terminal-diagnostics", setting.label)
            image = read_float4(Path(rendered["linear"]), args.width, args.height)
            statuses = statuses_from_diagnostics(image)
            status_maps[(route.name, setting.label)] = statuses
            rendered["stats"] = status_stats(
                image, statuses, route, setting, rendered["sidecarPayload"]
            )
            rendered["setting"] = asdict(setting)
            route_rows[setting.label] = rendered

            old = prior_path(route.name, setting.label)
            if old is not None:
                old_status = old_terminal_status(old, args.width, args.height)
                baseline[f"{route.name}/{setting.label}"] = {
                    "priorPath": str(old), "priorSha256": sha256(old),
                    "comparisonPriorToCurrent": status_comparison(old_status, statuses),
                    "priorCounts": dict(Counter(STATUS[x] for x in old_status)),
                    "currentCounts": rendered["stats"]["counts"],
                }

        route_rows["comparisons"] = {
            "h01_1xTo2x": status_comparison(
                status_maps[(route.name, "h01_1x")], status_maps[(route.name, "h01_2x")]
            ),
            "h02ToH01EqualSpan": status_comparison(
                status_maps[(route.name, "h02_equal_span")], status_maps[(route.name, "h01_2x")]
            ),
        }
        if route.name == "schwarzschild_surface_pole":
            route_rows["comparisons"]["h04ToH02EqualSpan"] = status_comparison(
                status_maps[(route.name, "h04_equal_span")], status_maps[(route.name, "h02_equal_span")]
            )
            route_rows["comparisons"]["h04ToH01EqualSpan"] = status_comparison(
                status_maps[(route.name, "h04_equal_span")], status_maps[(route.name, "h01_2x")]
            )
        cases[route.name] = route_rows

    # Common-hit g: for Kerr, hold h fixed and only double an already resolved
    # accepted-budget envelope. raw-g is a physical diagnostic and correctly
    # fails closed if the predecessor 1,600-step surface map still contains
    # status 5; terminal-budget behavior is tested separately above.
    # For the horizon-regular Schwarzschild route, compare h=.04/.02/.01 at
    # the same 128 M nominal affine capacity so step refinement cannot be
    # confused with ordinary budget exhaustion.
    raw_g: dict[str, Any] = {}
    raw_g_route_names = {
        "kerr_surface_prograde", "kerr_surface_retrograde", "kerr_surface_pole",
        "schwarzschild_surface_pole",
    }
    for route in (route for route in routes if route.name in raw_g_route_names):
        images: dict[str, list[tuple[float, float, float, float]]] = {}
        rows: dict[str, Any] = {}
        if route.name == "schwarzschild_surface_pole":
            raw_settings = (
                Setting("h04_equal_span", route.base_steps // 2, 0.04),
                Setting("h02_equal_span", route.base_steps, 0.02),
                Setting("h01_2x", route.base_steps * 2, 0.01),
            )
        else:
            resolved_base_steps = max(route.base_steps * 2, 3200)
            raw_settings = (
                Setting("h01_resolved_1x", resolved_base_steps, 0.01),
                Setting("h01_resolved_2x", resolved_base_steps * 2, 0.01),
            )
        for setting in raw_settings:
            rendered = render(args, out, route, setting, "raw-g", setting.label)
            image = read_float4(Path(rendered["linear"]), args.width, args.height)
            images[setting.label] = image
            rendered["stats"] = raw_g_stats(image)
            rows[setting.label] = rendered
        if route.name == "schwarzschild_surface_pole":
            rows["comparisons"] = {
                "h04ToH02EqualSpan": raw_g_comparison(
                    images["h04_equal_span"], images["h02_equal_span"]
                ),
                "h02ToH01EqualSpan": raw_g_comparison(
                    images["h02_equal_span"], images["h01_2x"]
                ),
                "h04ToH01EqualSpan": raw_g_comparison(
                    images["h04_equal_span"], images["h01_2x"]
                ),
            }
            rows["comparison"] = rows["comparisons"]["h04ToH01EqualSpan"]
        else:
            rows["comparison"] = raw_g_comparison(
                images["h01_resolved_1x"], images["h01_resolved_2x"]
            )
        raw_g[route.name] = rows

    # Execute both no-override audit presentations and inspect their canonical
    # linear sidecar.  This checks the run_pipeline and ParamsBuilder result,
    # while explicit h01 cases above verify that user maxSteps remains binding.
    probe_route = routes[0]
    default_probes: dict[str, Any] = {}
    for presentation in ("scientific", "camera-raw"):
        rendered = render(
            args, out / "default_probes", probe_route, None,
            "ray-terminal-diagnostics", presentation, presentation,
        )
        payload = rendered["sidecarPayload"]
        default_probes[presentation] = {
            **rendered,
            "observedMaxSteps": payload.get("maxSteps"),
            "observedPresentation": payload.get("presentationMode"),
        }

    source_gates = source_contract()
    all_rows = [
        row
        for route_rows in cases.values()
        for label, row in route_rows.items()
        if label != "comparisons"
    ]
    kerr_rows = [
        row for name, route_rows in cases.items() if name.startswith("kerr_")
        for label, row in route_rows.items() if label != "comparisons"
    ]
    surface_rows = [
        row for row in all_rows
        if row["stats"]["captureShellAudit"]["eligible"]
    ]
    capture_r_max = max(
        (
            float(row["stats"]["telemetry"]["horizon-capture"]["rFinalOverEscape"]["max"])
            for row in surface_rows
            if row["stats"]["telemetry"]["horizon-capture"]["count"] > 0
        ),
        default=0.0,
    )
    budget_comparisons = [route_rows["comparisons"]["h01_1xTo2x"] for route_rows in cases.values()]
    step_comparisons = [route_rows["comparisons"]["h02ToH01EqualSpan"] for route_rows in cases.values()]
    prior_comparisons = [row["comparisonPriorToCurrent"] for row in baseline.values()]
    raw_g_comparisons = [
        row["comparison"] for name, row in raw_g.items()
        if name != "schwarzschild_surface_pole"
    ]
    schwarz_raw_g = raw_g["schwarzschild_surface_pole"]
    schwarz_raw_g_comparisons = list(schwarz_raw_g["comparisons"].values())
    schwarz_h01_invalid = sum(
        row["h01_1x"]["stats"]["counts"].get("invalid-state", 0)
        for name, row in cases.items() if name.startswith("schwarzschild_")
    )
    schwarz_pole = cases["schwarzschild_surface_pole"]
    schwarz_pole_refinement = schwarz_pole["comparisons"]
    schwarz_refinement_nonconverged = (
        schwarz_pole_refinement["h04ToH02EqualSpan"]["captureToInvalid"] > 0
        or schwarz_pole_refinement["h04ToH01EqualSpan"]["captureToInvalid"] > 0
        or schwarz_pole_refinement["h02ToH01EqualSpan"]["captureToInvalid"] > 0
    )
    schwarz_invalid_rows = [
        row["stats"]["telemetry"]["invalid-state"]
        for name, route_rows in cases.items() if name.startswith("schwarzschild_")
        for label, row in route_rows.items()
        if label != "comparisons" and row["stats"]["telemetry"]["invalid-state"]["count"] > 0
    ]
    schwarz_invalid_r_max = max(
        (float(row["rFinalOverEscape"]["max"]) for row in schwarz_invalid_rows),
        default=0.0,
    )
    volume_step_comparisons = {
        name: route_rows["comparisons"]["h02ToH01EqualSpan"]
        for name, route_rows in cases.items() if "volume" in name
    }
    volume_step_hit_iou_min = min(
        (float(row["hitIoU"]) for row in volume_step_comparisons.values()),
        default=1.0,
    )
    prior_invalid_to_capture = sum(row["invalidToCapture"] for row in prior_comparisons)
    prior_hit_escape_to_capture = sum(row["hitOrEscapeToCapture"] for row in prior_comparisons)

    runtime_gates = {
        "allOutputsFiniteAndClassified": all(
            math.isclose(row["stats"]["finiteFraction"], 1.0)
            and math.isclose(row["stats"]["classifiedFraction"], 1.0)
            for row in all_rows
        ),
        "noStatus6Regression": all(
            row["stats"]["counts"].get("adaptive-reject-limit", 0) == 0 for row in all_rows
        ),
        "kerrH01HasNoInvalidOrStatus6": all(
            row["stats"]["counts"].get("invalid-state", 0) == 0
            and row["stats"]["counts"].get("adaptive-reject-limit", 0) == 0
            for row in kerr_rows if math.isclose(row["setting"]["h"], 0.01)
        ),
        "kerrH02HasNoInvalidOrStatus6": all(
            row["stats"]["counts"].get("invalid-state", 0) == 0
            and row["stats"]["counts"].get("adaptive-reject-limit", 0) == 0
            for row in kerr_rows if math.isclose(row["setting"]["h"], 0.02)
        ),
        "surfaceCapturesStayInsideNearHorizonDiagnosticShell": capture_r_max <= 0.06,
        "allSurfaceCapturesStayInsideDeclaredStretchedHorizonGuard": all(
            row["stats"]["captureShellAudit"]["outsideDeclaredGuardCount"] == 0
            for row in surface_rows
        ),
        "volumeHitPayloadIsNotMisclaimedAsTerminalGeometry": all(
            not row["stats"]["captureShellAudit"]["eligible"]
            and row["stats"]["captureShellAudit"]["captureCount"] == 0
            for name, route_rows in cases.items() if "volume" in name
            for label, row in route_rows.items() if label != "comparisons"
        ),
        "doublingBudgetNeverRegressesPhysicalToBudget": all(
            row["physicalToBudget"] == 0 for row in budget_comparisons
        ),
        "doublingBudgetNeverTurnsHitOrEscapeIntoCapture": all(
            row["hitOrEscapeToCapture"] == 0 for row in budget_comparisons
        ),
        "stepRefinementNeverTurnsHitOrEscapeIntoCapture": all(
            row["hitOrEscapeToCapture"] == 0 for row in step_comparisons
        ),
        "priorEstablishedHitOrEscapeNeverBecomesCapture": all(
            row["hitOrEscapeToCapture"] == 0 for row in prior_comparisons
        ),
        "rawGCommonHitsStableAt1x2x": all(
            row["commonHitCount"] > 0
            and row["lostHits"] == 0
            and row["commonHitGMaxAbs"] is not None
            and float(row["commonHitGMaxAbs"]) <= 1.0e-5
            for row in raw_g_comparisons
        ),
        "schwarzschildPoleRawGConvergesAtEqualAffineSpan": (
            all(
                row["commonHitCount"] > 0
                and row["lostHits"] == 0
                and row["newHits"] == 0
                for row in schwarz_raw_g_comparisons
            )
            and schwarz_raw_g["comparisons"]["h04ToH01EqualSpan"]["commonHitGMaxAbs"] is not None
            and float(schwarz_raw_g["comparisons"]["h04ToH01EqualSpan"]["commonHitGMaxAbs"]) <= 3.0e-5
            and schwarz_raw_g["comparisons"]["h04ToH01EqualSpan"]["commonHitGRMSE"] is not None
            and float(schwarz_raw_g["comparisons"]["h04ToH01EqualSpan"]["commonHitGRMSE"]) <= 5.0e-6
        ),
        "scientificAndCameraRawDefaultsAreAtLeast3200": all(
            isinstance(row["observedMaxSteps"], int) and row["observedMaxSteps"] >= 3200
            for row in default_probes.values()
        ),
        "explicitH01MaxStepsRemainAuthoritative": all(
            row["h01_1x"]["sidecarPayload"].get("maxSteps") == route.base_steps
            for route, row in zip(routes, cases.values())
        ),
    }
    gates = {**source_gates, **runtime_gates}
    regression_passed = all(gates.values())
    volume_step_converged = math.isclose(volume_step_hit_iou_min, 1.0)
    external_trajectory_available = False
    per_step_invariant_history_available = False
    scientific_promotion = (
        regression_passed and not schwarz_refinement_nonconverged
        and schwarz_h01_invalid == 0 and volume_step_converged
        and external_trajectory_available
        and per_step_invariant_history_available
    )

    git_commit = run_text(["git", "rev-parse", "HEAD"]).strip()
    diff = subprocess.run(
        ["git", "diff", "--binary", "HEAD", "--", "Blackhole/Metal/volume_rt.metal",
         "Blackhole/Metal/Trace", "Blackhole/Metal/Validation",
         "Blackhole/Sources/Params/ParamsBuilder.swift", "Blackhole/run_pipeline.sh"],
        cwd=str(ROOT), capture_output=True, check=True,
    ).stdout
    report: dict[str, Any] = {
        "schema": "blackhole.horizon-retry-convergence.v1",
        "regressionPassed": regression_passed,
        "scientificPromotionPassed": scientific_promotion,
        "gates": gates,
        "statusABI": STATUS,
        "resolution": [args.width, args.height],
        "cases": cases,
        "rawG": raw_g,
        "priorComparison": baseline,
        "defaultProbes": default_probes,
        "summary": {
            "captureRFinalOverEscapeMax": capture_r_max,
            "captureOutsideDeclaredGuardTotal": sum(
                row["stats"]["captureShellAudit"]["outsideDeclaredGuardCount"]
                for row in all_rows
            ),
            "captureGuardExcessMax": max(
                (
                    float(row["stats"]["captureShellAudit"]["maxRFinalOverEscapeExcess"])
                    for row in all_rows
                    if row["stats"]["captureShellAudit"]["maxRFinalOverEscapeExcess"] is not None
                ),
                default=0.0,
            ),
            "schwarzschildH01InvalidCount": schwarz_h01_invalid,
            "schwarzschildInvalidRFinalOverEscapeMax": schwarz_invalid_r_max,
            "schwarzschildPoleRefinementNonconverged": schwarz_refinement_nonconverged,
            "schwarzschildPoleCounts": {
                label: schwarz_pole[label]["stats"]["counts"]
                for label in ("h04_equal_span", "h02_equal_span", "h01_1x")
            },
            "kerrPoleA05H01Counts": cases["kerr_surface_pole_a05"]["h01_1x"]["stats"]["counts"],
            "kerrPoleA06H01Counts": cases["kerr_surface_pole"]["h01_1x"]["stats"]["counts"],
            "status6Total": sum(
                row["stats"]["counts"].get("adaptive-reject-limit", 0) for row in all_rows
            ),
            "priorInvalidToCaptureTotalAcrossMatchedMaps": prior_invalid_to_capture,
            "priorHitOrEscapeToCaptureTotalAcrossMatchedMaps": prior_hit_escape_to_capture,
            "volumeH02ToH01HitIoUMin": volume_step_hit_iou_min,
            "volumeH02ToH01Comparisons": volume_step_comparisons,
            "rawGComparisons": {name: row["comparison"] for name, row in raw_g.items()},
            "schwarzschildPoleRawGEqualSpanComparisons": schwarz_raw_g["comparisons"],
        },
        "scopeResults": {
            "kerrHorizonRetryH01H02": "PASS-SCOPED" if gates["kerrH01HasNoInvalidOrStatus6"] and gates["kerrH02HasNoInvalidOrStatus6"] else "FAIL-RUN",
            "acceptedBudget1x2x": "PASS-SCOPED" if gates["doublingBudgetNeverRegressesPhysicalToBudget"] else "FAIL-RUN",
            "commonHitRawG1x2x": "PASS-SCOPED" if gates["rawGCommonHitsStableAt1x2x"] else "FAIL-RUN",
            "schwarzschildEqualSpanRawG": "PASS-SCOPED" if gates["schwarzschildPoleRawGConvergesAtEqualAffineSpan"] else "FAIL-RUN",
            "scientificRawDefaultBudget": "PASS-SCOPED" if gates["scientificAndCameraRawDefaultsAreAtLeast3200"] else "FAIL-RUN",
            "schwarzschildHorizonTerminal": "FAIL-PROMOTION" if schwarz_refinement_nonconverged or schwarz_h01_invalid else "PASS-SCOPED",
            "volumeHitStepConvergence": "PASS-SCOPED" if volume_step_converged else "FAIL-PROMOTION",
            "externalTrajectoryAndPerStepHistory": "PASS" if (
                external_trajectory_available and per_step_invariant_history_available
            ) else "FAIL-PROMOTION",
        },
        "interpretation": {
            "kerr": (
                "The local DP45 retry/hMin path is accepted only if h=.01 Kerr invalid and status6 are zero, "
                "established hit/escape pixels are never manufactured as capture, and 1x/2x common-hit g is stable."
            ),
            "schwarzschild": (
                "The outgoing-Eddington-Finkelstein reduced canonical path now brackets a stretched-horizon event. "
                "At equal affine span its h=.04/.02/.01 pole terminal masks are identical and common-hit raw g remains bounded "
                "by the declared float32/tolerance envelope."
            ),
            "nextNarrowFix": (
                "Keep the converged terminal/event maps and publish a larger volume grid, then add per-step invariant history and an "
                "independent signed finite-event trajectory/checkpoint corpus. Nonzero-spin near-horizon promotion still requires a "
                "horizon-regular or equivalently conditioned Kerr evolution path."
            ),
        },
        "promotionBlockers": [
            "Schwarzschild pole terminal classes are nonconvergent under h=.04/.02/.01 refinement"
            if schwarz_refinement_nonconverged else "Schwarzschild invariant extrema are exported, but full per-step histories remain an offline-validation concern",
            "The horizon-regular Schwarzschild event needs an independent production-trajectory checkpoint comparison, not only terminal-map convergence",
            "The compact ABI records E/L and maximum normalized null residual rather than an unbounded invariant history",
            "Kerr volume h=.02/.01 hit masks are not identical"
            if not volume_step_converged else "Volume hit convergence requires a larger published grid",
        ],
        "provenance": {
            "projectCommit": git_commit,
            "scopedProductionDiffSha256": hashlib.sha256(diff).hexdigest(),
            "binary": str(binary), "binarySha256": sha256(binary),
            "metallib": str(metallib), "metallibSha256": sha256(metallib),
            "volumeRtSha256": sha256(ROOT / "Blackhole/Metal/volume_rt.metal"),
            "volumeRTFragmentSha256": trace_fragment_hashes(ROOT / "Blackhole/Metal/volume_rt.metal"),
            "paramsBuilderSha256": sha256(ROOT / "Blackhole/Sources/Params/ParamsBuilder.swift"),
            "runPipelineSha256": sha256(PIPELINE),
            "priorMetrics": str(PRIOR_ROOT / "geo_step_diag_1_metrics.json"),
        },
    }
    metrics_path = out / "horizon_retry_convergence_metrics.json"
    metrics_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    s = report["summary"]
    lines = [
        "# GEO-HORIZON-VERIFY-1",
        "",
        f"Regression result: **{'PASS' if regression_passed else 'FAIL'}**",
        f"Scientific promotion: **{'PASS' if scientific_promotion else 'FAIL-PROMOTION'}**",
        "",
        "## Key results",
        "",
        f"- Kerr pole a=.5 h=.01: `{s['kerrPoleA05H01Counts']}`.",
        f"- Kerr pole a=.6 h=.01: `{s['kerrPoleA06H01Counts']}`.",
        f"- Schwarzschild pole equal-span h=.04/.02/.01: `{s['schwarzschildPoleCounts']}`.",
        f"- Total status 6: `{s['status6Total']}`.",
        f"- Maximum capture `r_final/r_escape`: `{s['captureRFinalOverEscapeMax']:.8f}`.",
        f"- Capture pixels outside the declared stretched-horizon guard: `{s['captureOutsideDeclaredGuardTotal']}`; maximum shell excess: `{s['captureGuardExcessMax']:.3e}`.",
        f"- Schwarzschild h=.01 invalid count across tested surface/volume routes: `{s['schwarzschildH01InvalidCount']}`.",
        f"- Maximum Schwarzschild invalid `r_final/r_escape`: `{s['schwarzschildInvalidRFinalOverEscapeMax']:.8f}`.",
        f"- Minimum volume h=.02/.01 hit IoU: `{s['volumeH02ToH01HitIoUMin']:.8f}`.",
        f"- Prior matched invalid->capture transitions: `{s['priorInvalidToCaptureTotalAcrossMatchedMaps']}`; prior hit/escape->capture transitions: `{s['priorHitOrEscapeToCaptureTotalAcrossMatchedMaps']}`.",
        "",
        "Kerr's old pole `3 capture / 65 invalid` population now resolves as capture without status 6. "
        "The Schwarzschild result is not converged: coarse zero-invalid output changes capture pixels back to invalid as h is refined. "
        "That is a scientific blocker even though the retry adapter improves the coarse map.",
        "",
        "## Raw-g 1x/2x",
        "",
    ]
    lines.extend(f"- `{name}`: `{row}`" for name, row in s["rawGComparisons"].items())
    lines += [
        "",
        "## Required next fix",
        "",
        report["interpretation"]["nextNarrowFix"],
        "",
        "## Evidence",
        "",
        f"- Metrics: `{metrics_path}`",
        f"- Frozen binary SHA-256: `{report['provenance']['binarySha256']}`",
        f"- Frozen metallib SHA-256: `{report['provenance']['metallibSha256']}`",
    ]
    report_path = out / "GEO_HORIZON_VERIFY_1_REPORT.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({
        "regressionPassed": regression_passed,
        "scientificPromotionPassed": scientific_promotion,
        "failedGates": [name for name, passed in gates.items() if not passed],
        "metrics": str(metrics_path), "report": str(report_path),
        "summary": s,
    }, indent=2, sort_keys=True))
    return 0 if regression_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
