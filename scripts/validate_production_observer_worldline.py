#!/usr/bin/env python3
"""Exercise the production Metal OBS-WORLDLINE-1 shutter path.

This validator is deliberately scoped.  It proves proper-time schedule upload,
global/rolling event mapping, per-event primary retrace, terminal accounting,
raw-radiance quadrature refinement, and fail-closed runtime policy for the
currently admitted frozen thin-surface source.  It does not promote slow light,
high-spin wide-field Kerr, horizon-crossing freefall, or external-code
worldline/transport agreement.
"""

from __future__ import annotations

from metal_trace_source import read_source

import argparse
import array
import hashlib
import json
import math
import os
import platform
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_production_observer_worldline")
TERMINAL_FAILURES = ("unset", "invalidState", "stepLimit", "adaptiveRejectLimit")
sys.path.insert(0, str(ROOT / "scripts"))
import validate_observer_worldline_reference as worldline_oracle  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--derived-data", type=Path, default=Path("/private/tmp/BlackholeDD_observer_worldline"))
    parser.add_argument("--binary", type=Path, default=None)
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument("--skip-scalar-reference", action="store_true")
    return parser.parse_args()


def run(
    command: list[str],
    *,
    log: Path,
    expect_success: bool | None = True,
    timeout: float = 240.0,
    environment: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(command), flush=True)
    completed = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        check=False,
        env=environment,
    )
    log.write_text(completed.stdout, encoding="utf-8")
    if expect_success is True and completed.returncode != 0:
        raise RuntimeError(f"command failed ({completed.returncode}); see {log}\n{completed.stdout[-2000:]}")
    if expect_success is False and completed.returncode == 0:
        raise RuntimeError(f"command unexpectedly succeeded; see {log}")
    return completed


def build_binary(args: argparse.Namespace) -> Path:
    binary = args.binary or args.derived_data / "Build/Products/Release/Blackhole"
    if not args.no_build:
        run(
            [
                "xcodebuild", "-project", "Blackhole.xcodeproj", "-scheme", "Blackhole",
                "-configuration", "Release", "-derivedDataPath", str(args.derived_data),
                "CODE_SIGNING_ALLOWED=NO", "build",
            ],
            log=args.out_dir / "build.log",
            timeout=600.0,
        )
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise FileNotFoundError(f"Release renderer missing: {binary}")
    run([str(binary), "--validate-packed-abi"], log=args.out_dir / "abi.log")
    return binary


def output_meta(image: Path) -> Path:
    return Path(str(image.with_suffix("")) + ".collisions.bin.json")


def base_command(
    binary: Path,
    image: Path,
    *,
    width: int,
    height: int,
    metric: str = "schwarzschild",
    spin: float = 0.0,
    cam_x: float = 12.0,
    fov: float = 45.0,
    samples: int = 1,
    tau_open_s: float = 0.0,
    shutter_s: float = 0.0,
    shutter: str = "global",
    row_delay_s: float = 0.0,
    max_steps: int = 3200,
    h_m: float | None = None,
    kerr_tol: float = 1.0e-5,
) -> list[str]:
    command = [
        str(binary),
        "--width", str(width), "--height", str(height),
        "--metric", metric, "--spin", f"{spin:.17g}",
        "--camX", f"{cam_x:.17g}", "--camY", "0", "--camZ", "0",
        "--fov", f"{fov:.17g}", "--roll", "0",
        "--observer-worldline", "circular-prograde",
        "--observer-start-proper-seconds", f"{tau_open_s:.17g}",
        "--observer-shutter", shutter,
        "--observer-shutter-proper-seconds", f"{shutter_s:.17g}",
        "--observer-shutter-samples", str(samples),
        "--observer-transport-step-m", "0.05",
        "--presentation-mode", "scientific", "--look", "linear",
        "--realism-profile", "physical", "--background", "off",
        "--disk-mode", "thin", "--output", str(image),
        "--maxSteps", str(max_steps), "--h", f"{h_m if h_m is not None else (0.01 if metric == 'kerr' else 0.04):.17g}",
        "--kerr-tol", f"{kerr_tol:.17g}",
    ]
    if shutter == "rolling":
        command += ["--observer-row-delay-proper-seconds", f"{row_delay_s:.17g}"]
    return command


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_failed_closed_terminal_ledger(output: str) -> dict[str, int]:
    match = re.search(
        r"expected=(\d+), terminalTotal=(\d+), accepted=(\d+), "
        r"(?:raysPerPixel=\d+, )?"
        r"failures=\[([^\]]*)\]",
        output,
    )
    if match is None:
        raise RuntimeError("fail-closed renderer output has no strict terminal ledger")
    pairs = re.findall(r'"([A-Za-z]+)":\s*(\d+)', match.group(4))
    failures = {name: int(value) for name, value in pairs}
    required = {
        "unset", "invalid", "stepLimit", "adaptiveReject",
        "scheduleInvalidPixels",
    }
    if len(pairs) != len(required) or set(failures) != required:
        raise RuntimeError(
            f"fail-closed renderer output has malformed failure keys: {pairs!r}"
        )
    return {
        "expected": int(match.group(1)),
        "terminalTotal": int(match.group(2)),
        "acceptedPhysical": int(match.group(3)),
        "unset": failures["unset"],
        "invalidState": failures["invalid"],
        "stepLimit": failures["stepLimit"],
        "adaptiveRejectLimit": failures["adaptiveReject"],
        "scheduleInvalid": failures["scheduleInvalidPixels"],
    }


def terminal_ledger_ok(meta: dict[str, Any], width: int, height: int, samples: int) -> bool:
    ledger = meta.get("observerWorldlineTerminalCounts", {})
    expected = width * height * samples
    accepted = sum(int(ledger.get(name, 0)) for name in ("diskHit", "horizonCapture", "outerEscape"))
    return (
        meta.get("observerWorldlineTerminalLedgerComplete") is True
        and accepted == expected
        and all(int(ledger.get(name, -1)) == 0 for name in TERMINAL_FAILURES)
    )


def read_float4(path: Path, expected_pixels: int) -> list[tuple[float, float, float, float]]:
    values = array.array("f")
    with path.open("rb") as handle:
        values.fromfile(handle, expected_pixels * 4)
    if sys.byteorder != "little":
        values.byteswap()
    if len(values) != expected_pixels * 4:
        raise ValueError(f"{path}: expected {expected_pixels * 16} bytes")
    result = [tuple(values[index:index + 4]) for index in range(0, len(values), 4)]
    if not all(math.isfinite(value) for pixel in result for value in pixel):
        raise ValueError(f"{path}: non-finite raw radiance")
    if not all(pixel[3] in (-2.0, 2.0) for pixel in result):
        raise ValueError(f"{path}: unexpected raw-radiance sentinel")
    return result


def rgb_rmse(a: Iterable[tuple[float, float, float, float]], b: Iterable[tuple[float, float, float, float]]) -> float:
    total = 0.0
    count = 0
    for left, right in zip(a, b):
        for lane in range(3):
            delta = float(left[lane]) - float(right[lane])
            total += delta * delta
            count += 1
    return math.sqrt(total / max(count, 1))


def rgb_rms(values: Iterable[tuple[float, float, float, float]]) -> float:
    total = 0.0
    count = 0
    for pixel in values:
        for lane in range(3):
            total += float(pixel[lane]) ** 2
            count += 1
    return math.sqrt(total / max(count, 1))


def compare_schedule_with_oracle(readback: dict[str, Any]) -> dict[str, Any]:
    """Compare every canonical production event with the independent oracle."""
    events = readback.get("events", [])
    if not isinstance(events, list) or not events:
        raise ValueError("worldline readback has no event records")
    # base_command camX=12 in Schwarzschild-radius units => r=24M.
    worldline = worldline_oracle.make_circular_geodesic(
        "schwarzschild", spin=0.0, r=24.0, direction=1
    )
    triad = worldline.initial_triad
    tau = 0.0
    expected_triads: dict[int, Any] = {}
    order = sorted(range(len(events)), key=lambda index: (float(events[index]["timing"][0]), index))
    for index in order:
        target = float(events[index]["timing"][0])
        while tau < target:
            h = min(0.025, target - tau)
            if h <= max(1.0e-14, 1.0e-14 * max(target, 1.0)):
                break
            k1 = worldline_oracle.transport_rhs(worldline, tau, triad)
            k2 = worldline_oracle.transport_rhs(
                worldline, tau + 0.5 * h,
                worldline_oracle.triad_add(triad, k1, 0.5 * h),
            )
            k3 = worldline_oracle.transport_rhs(
                worldline, tau + 0.5 * h,
                worldline_oracle.triad_add(triad, k2, 0.5 * h),
            )
            k4 = worldline_oracle.transport_rhs(
                worldline, tau + h,
                worldline_oracle.triad_add(triad, k3, h),
            )
            triad = tuple(
                tuple(
                    triad[axis][mu]
                    + h * (k1[axis][mu] + 2.0 * k2[axis][mu]
                           + 2.0 * k3[axis][mu] + k4[axis][mu]) / 6.0
                    for mu in range(4)
                )
                for axis in range(3)
            )
            tau += h
        expected_triads[index] = triad

    maxima = {"eventBL": 0.0, "velocityBL": 0.0, "accelerationBL": 0.0, "tetradBL": 0.0}
    for index, event in enumerate(events):
        event_tau = float(event["timing"][0])
        state = worldline.state(event_tau)
        maxima["eventBL"] = max(
            maxima["eventBL"],
            max(abs(float(a) - float(b)) for a, b in zip(event["eventBL"], state.x)),
        )
        maxima["velocityBL"] = max(
            maxima["velocityBL"],
            max(abs(float(a) - float(b)) for a, b in zip(event["velocityBL"], state.u)),
        )
        maxima["accelerationBL"] = max(
            maxima["accelerationBL"],
            max(abs(float(a) - float(b)) for a, b in zip(event["accelerationBL"], state.a)),
        )
        oracle_triad = expected_triads[index]
        # Oracle basis=(radial,+polar,tangent); production=(right,-polar,back).
        mapped = (oracle_triad[2], tuple(-value for value in oracle_triad[1]), oracle_triad[0])
        for key, expected in zip(("rightBL", "upBL", "backBL"), mapped):
            maxima["tetradBL"] = max(
                maxima["tetradBL"],
                max(abs(float(a) - float(b)) for a, b in zip(event[key], expected)),
            )
    tolerances = {
        "eventBL": 3.0e-5,
        "velocityBL": 3.0e-5,
        "accelerationBL": 2.0e-9,
        "tetradBL": 3.0e-5,
    }
    return {
        "oracle": "validate_observer_worldline_reference.py independent complex-step metric/connection",
        "case": "Schwarzschild circular-prograde r=24M, rolling proper-time schedule",
        "eventCount": len(events),
        "maximumAbsoluteComponentError": maxima,
        "tolerances": tolerances,
        "passed": all(maxima[key] <= tolerances[key] for key in maxima),
    }


def main() -> int:
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    binary = build_binary(args)

    scalar_report: dict[str, Any] | None = None
    if not args.skip_scalar_reference:
        scalar_dir = args.out_dir / "scalar_reference"
        scalar = run(
            [sys.executable, str(ROOT / "scripts/validate_observer_worldline_reference.py"),
             "--out-dir", str(scalar_dir)],
            log=args.out_dir / "scalar_reference.log",
        )
        del scalar
        scalar_report = load_json(scalar_dir / "observer_worldline_reference_metrics.json")

    # Nonzero tau with a zero-duration shutter must consume one real schedule
    # event, including its zero proper-time weight and unit normalized weight.
    instant_image = args.out_dir / "instant_tau.png"
    instant_readback = args.out_dir / "instant_tau_readback.json"
    instant_command = base_command(
        binary, instant_image, width=32, height=18, samples=8,
        tau_open_s=0.05, shutter_s=0.0,
    ) + ["--observer-worldline-readback", str(instant_readback)]
    run(instant_command, log=args.out_dir / "instant_tau.log")
    instant_meta = load_json(output_meta(instant_image))
    instant_gpu = load_json(instant_readback)

    rolling_image = args.out_dir / "rolling_n4.png"
    rolling_readback = args.out_dir / "rolling_n4_readback.json"
    rolling_command = base_command(
        binary, rolling_image, width=32, height=18, samples=4,
        tau_open_s=0.02, shutter_s=0.05, shutter="rolling", row_delay_s=0.001,
    ) + ["--observer-worldline-readback", str(rolling_readback)]
    run(rolling_command, log=args.out_dir / "rolling_n4.log")
    rolling_meta = load_json(output_meta(rolling_image))
    rolling_gpu = load_json(rolling_readback)
    production_oracle_comparison = compare_schedule_with_oracle(rolling_gpu)

    convergence: dict[int, list[tuple[float, float, float, float]]] = {}
    convergence_meta: dict[int, dict[str, Any]] = {}
    for samples in (4, 8, 16):
        image = args.out_dir / f"global_n{samples}.png"
        raw = args.out_dir / f"global_n{samples}.linear-f32x4"
        command = base_command(
            binary, image, width=32, height=18, samples=samples,
            tau_open_s=0.05, shutter_s=0.02,
        ) + ["--observer-worldline-radiance-out", str(raw)]
        run(command, log=args.out_dir / f"global_n{samples}.log")
        convergence[samples] = read_float4(raw, 32 * 18)
        convergence_meta[samples] = load_json(output_meta(image))
    error_4_8 = rgb_rmse(convergence[4], convergence[8])
    error_8_16 = rgb_rmse(convergence[8], convergence[16])
    refinement_ratio = error_4_8 / max(error_8_16, 1.0e-300)
    finest_nrmse = error_8_16 / max(rgb_rms(convergence[16]), 1.0e-300)

    # Vary the procedural flow phase while holding the physical worldline,
    # disk solution, and camera fixed.  The strict FC0 body source must be byte
    # identical because flow noise and rec.ct are downstream-ineligible inputs.
    source_phase_hashes: dict[str, str] = {}
    source_phase_meta: dict[str, dict[str, Any]] = {}
    for label, flow_time in (("phase0", 0.0), ("phase123", 123.456)):
        image = args.out_dir / f"strict_source_{label}.png"
        raw = args.out_dir / f"strict_source_{label}.linear-f32x4"
        command = base_command(
            # Use an even height so this observer/source-invariance fixture
            # does not also contain the measure-zero equatorial ray that is
            # exactly coplanar with a zero-thickness emitting surface.  That
            # singular geometry is exercised, and required to fail closed,
            # by the dedicated fixture below.
            binary, image, width=16, height=10, samples=1,
            tau_open_s=0.02, shutter_s=0.01,
        ) + [
            "--disk-model", "flow", "--disk-time", f"{flow_time:.17g}",
            "--observer-worldline-radiance-out", str(raw),
        ]
        run(command, log=args.out_dir / f"strict_source_{label}.log")
        read_float4(raw, 16 * 10)
        source_phase_hashes[label] = hashlib.sha256(raw.read_bytes()).hexdigest()
        source_phase_meta[label] = load_json(output_meta(image))

    signed_kerr: dict[str, Any] = {}
    for spin in (-0.5, 0.5):
        label = "minus" if spin < 0 else "plus"
        image = args.out_dir / f"kerr_{label}_0p5.png"
        command = base_command(
            binary, image, width=16, height=10, metric="kerr", spin=spin,
            cam_x=20.0, fov=20.0, samples=1, shutter_s=0.01,
        )
        run(command, log=args.out_dir / f"kerr_{label}_0p5.log")
        meta = load_json(output_meta(image))
        signed_kerr[str(spin)] = {
            "terminalLedger": meta["observerWorldlineTerminalCounts"],
            "complete": terminal_ledger_ok(meta, 16, 10, 1),
        }

    # A ray lying exactly in the zero-thickness equatorial emitter overlaps a
    # continuum of the source surface.  Without a finite-thickness or one-sided
    # limb prescription there is no unique earliest point event to integrate.
    # It must therefore remain invalid instead of being promoted to a disk hit.
    coplanar_image = args.out_dir / "coplanar_razor_thin_reject.png"
    coplanar_failure = run(
        base_command(binary, coplanar_image, width=16, height=9, samples=1),
        log=args.out_dir / "coplanar_razor_thin_reject.log",
        expect_success=False,
    )
    coplanar_ledger = parse_failed_closed_terminal_ledger(coplanar_failure.stdout)

    fail_image = args.out_dir / "forced_step_limit.png"
    fail_command = base_command(
        binary, fail_image, width=16, height=9, samples=1, max_steps=1,
    )
    forced_failure = run(
        fail_command, log=args.out_dir / "forced_step_limit.log", expect_success=False
    )

    warm_command = base_command(
        binary, args.out_dir / "warm_reject.png", width=16, height=9, samples=1,
        max_steps=100,
    ) + ["--serve"]
    warm_failure = run(
        warm_command, log=args.out_dir / "warm_reject.log", expect_success=False
    )

    profile_command = base_command(
        binary, args.out_dir / "profile_reject.png", width=16, height=9, samples=1,
        max_steps=100,
    )
    profile_index = profile_command.index("physical")
    profile_command[profile_index] = "canonical-visible-disk-v1"
    profile_failure = run(
        profile_command, log=args.out_dir / "profile_reject.log", expect_success=False
    )

    # Record the low-cost preview settings first.  They are not silently
    # promoted if they produce adaptive-reject terminals.
    high_spin_preview_image = args.out_dir / "kerr_high_spin_preview.png"
    high_spin_preview_command = base_command(
        binary, high_spin_preview_image,
        width=32, height=18, metric="kerr", spin=0.9,
        cam_x=12.0, fov=45.0, samples=4, tau_open_s=0.02,
        shutter_s=0.05, max_steps=3200, h_m=0.01, kerr_tol=1.0e-5,
    )
    high_spin_preview = run(
        high_spin_preview_command, log=args.out_dir / "kerr_high_spin_preview.log",
        expect_success=None,
    )
    high_spin_preview_passed = high_spin_preview.returncode == 0 and terminal_ledger_ok(
        load_json(output_meta(high_spin_preview_image)), 32, 18, 4
    )

    # Recheck the exact same worldline with the prescribed settings.  The
    # Kerr tolerance is fixed at 1e-4 and the integration step is halved.
    high_spin_runs: dict[str, Any] = {}
    high_spin_radiance: dict[str, list[tuple[float, float, float, float]]] = {}
    for label, h_m in (("h0p02", 0.02), ("h0p01", 0.01)):
        image = args.out_dir / f"kerr_high_spin_{label}.png"
        raw = args.out_dir / f"kerr_high_spin_{label}.linear-f32x4"
        command = base_command(
            binary, image, width=32, height=18, metric="kerr", spin=0.9,
            cam_x=12.0, fov=45.0, samples=4, tau_open_s=0.02,
            shutter_s=0.05, max_steps=6400, h_m=h_m, kerr_tol=1.0e-4,
        ) + ["--observer-worldline-radiance-out", str(raw)]
        completed = run(command, log=args.out_dir / f"kerr_high_spin_{label}.log")
        meta = load_json(output_meta(image))
        high_spin_radiance[label] = read_float4(raw, 32 * 18)
        high_spin_runs[label] = {
            "returnCode": completed.returncode,
            "hM": h_m,
            "maxSteps": 6400,
            "kerrTolerance": 1.0e-4,
            "terminalLedger": meta.get("observerWorldlineTerminalCounts"),
            "complete": terminal_ledger_ok(meta, 32, 18, 4),
        }
    high_spin_h_rmse = rgb_rmse(high_spin_radiance["h0p02"], high_spin_radiance["h0p01"])
    high_spin_h_nrmse = high_spin_h_rmse / max(rgb_rms(high_spin_radiance["h0p01"]), 1.0e-300)
    high_spin_converged_pair_passed = (
        all(item["complete"] for item in high_spin_runs.values())
        and high_spin_runs["h0p02"]["terminalLedger"] == high_spin_runs["h0p01"]["terminalLedger"]
        and math.isfinite(high_spin_h_nrmse)
        and high_spin_h_nrmse <= 0.03
    )

    # Benchmark overrides are untrusted host input.  This adversarial shape
    # must be rejected before fixed 256-lane Metal scratch can be indexed.
    unsafe_tg_environment = dict(os.environ)
    unsafe_tg_environment.update({"BH_TRACE_TG_WIDTH": "32", "BH_TRACE_TG_HEIGHT": "9"})
    unsafe_tg = run(
        base_command(binary, args.out_dir / "unsafe_threadgroup.png", width=16, height=9),
        log=args.out_dir / "unsafe_threadgroup.log",
        expect_success=False,
        environment=unsafe_tg_environment,
    )

    disk_model_source = (ROOT / "Blackhole/Metal/disk_models.metal").read_text(encoding="utf-8")
    volume_source = read_source(ROOT / "Blackhole/Metal/volume_rt.metal")
    compose_source = (ROOT / "Blackhole/Metal/Compose/helpers.metalh").read_text(encoding="utf-8")

    checks = {
        "scalar_reference_passes": args.skip_scalar_reference or (
            scalar_report is not None
            and scalar_report.get("passed") is True
            and all(bool(value) for value in scalar_report.get("checks", {}).values())
        ),
        "instantaneous_nonzero_tau_uses_one_event":
            instant_meta.get("observerShutterSamplesPerRow") == 1
            and instant_gpu.get("allEventDigestsCompared") == 1
            and instant_gpu.get("firstTiming", [None, None, None, None])[2:] == [0, 1],
        "instantaneous_terminal_ledger_complete": terminal_ledger_ok(instant_meta, 32, 18, 1),
        "rolling_schedule_all_events_gpu_digest_checked":
            rolling_gpu.get("status") == "PASS"
            and rolling_gpu.get("allEventDigestsCompared") == 72
            and len(str(rolling_gpu.get("scheduleSHA256", ""))) == 64,
        "rolling_proper_time_acquisition_end_is_explicit": math.isclose(
            float(rolling_meta.get("observerAcquisitionEndSeconds", -1.0)), 0.087,
            rel_tol=0.0, abs_tol=2.0e-15,
        ),
        "rolling_terminal_ledger_complete": terminal_ledger_ok(rolling_meta, 32, 18, 4),
        "production_schedule_x_u_a_tetrad_matches_independent_oracle":
            production_oracle_comparison["passed"] is True,
        "transport_step_halving_is_recorded":
            float(rolling_meta.get("observerWorldlineTransportRefinementMax", math.inf)) <= 2.0e-6
            and int(rolling_meta.get("observerWorldlineTransportSteps", 0)) > 0
            and int(rolling_meta.get("observerWorldlineTransportValidationSteps", 0)) > 0,
        "raw_radiance_quadrature_refines_n4_n8_n16":
            error_8_16 < error_4_8 and refinement_ratio >= 1.2 and finest_nrmse <= 0.06,
        "all_convergence_ledgers_complete": all(
            terminal_ledger_ok(convergence_meta[n], 32, 18, n) for n in (4, 8, 16)
        ),
        "strict_source_is_invariant_to_procedural_flow_phase":
            source_phase_hashes["phase0"] == source_phase_hashes["phase123"]
            and all(terminal_ledger_ok(meta, 16, 10, 1) for meta in source_phase_meta.values())
            and all(meta.get("observerSourceFrozenAcrossShutter") is True
                    for meta in source_phase_meta.values()),
        "strict_source_choke_precedes_rec_ct_and_cloud_noise":
            "Strict FC0 choke point" in compose_source
            and "return strictThin.bodyRgb;" in compose_source,
        "strict_g_is_unclamped_and_metadata_declares_invariant_ratio":
            disk_model_source.count("gOut = eObs / eEmit;") >= 2
            and "gOut = clamp(eObs / eEmit" not in disk_model_source
            and "gFactor = clamp(gFactor" not in volume_source
            and all(meta.get("gFactorEncoding") == "unclamped_invariant_eobs_over_eemit_v1"
                    for meta in source_phase_meta.values()),
        "strict_mu_roundoff_projection_is_bounded_recorded_and_larger_errors_reject":
            volume_source.count("constexpr float muProjectionCeiling = 1.9073486328125e-6") == 2
            and "rawMu > 1.0 + muProjectionCeiling" in volume_source
            and "raw > 1.0 + muProjectionCeiling" in volume_source
            and volume_source.count("info.v_disk.w = muRoundoffCorrection;") == 2
            and all(
                meta.get("emissionAngleRoundoffEncoding")
                == "v_disk.w=max(mu_raw-1,0);projection<=16-float-ulp-at-unity-v1"
                for meta in source_phase_meta.values()
            ),
        "signed_kerr_far_view_scoped_cases_pass": all(item["complete"] for item in signed_kerr.values()),
        "exact_coplanar_razor_thin_scanline_fails_closed":
            coplanar_failure.returncode != 0
            and "failed closed" in coplanar_failure.stdout
            and int(coplanar_ledger.get("expected", -1)) == 144
            and int(coplanar_ledger.get("terminalTotal", -1)) == 144
            and int(coplanar_ledger.get("invalidState", -1)) == 16
            and int(coplanar_ledger.get("acceptedPhysical", -1)) == 128
            and all(int(coplanar_ledger.get(name, -1)) == 0 for name in
                    ("unset", "stepLimit", "adaptiveRejectLimit", "scheduleInvalid")),
        "forced_step_limit_fails_closed":
            forced_failure.returncode != 0 and "stepLimit" in forced_failure.stdout
            and "failed closed" in forced_failure.stdout,
        "warm_serve_stale_schedule_is_rejected":
            warm_failure.returncode == 2 and "--serve is not supported" in warm_failure.stdout,
        "observer_dependent_source_profile_is_rejected":
            profile_failure.returncode == 2 and "frozen, observer-independent source" in profile_failure.stdout,
        "high_spin_preview_rejection_is_not_hidden":
            high_spin_preview_passed or (
                high_spin_preview.returncode != 0
                and "adaptiveReject" in high_spin_preview.stdout
                and "failed closed" in high_spin_preview.stdout
            ),
        "high_spin_prescribed_h_and_h_over_2_pass_without_failures":
            high_spin_converged_pair_passed,
        "unsafe_trace_threadgroup_override_fails_closed_before_dispatch":
            unsafe_tg.returncode == 2
            and "unsafe trace threadgroup 32x9" in unsafe_tg.stdout
            and "fixedScratchTotal=256" in unsafe_tg.stdout,
    }
    passed = all(checks.values())
    report = {
        "schema": "production_observer_worldline_validation_v1",
        "status": "PASS-SCOPED" if passed else "FAIL",
        "binary": str(binary),
        "platform": {"python": platform.python_version(), "machine": platform.machine()},
        "checks": checks,
        "instantaneous": {
            "terminalLedger": instant_meta.get("observerWorldlineTerminalCounts"),
            "scheduleSHA256": instant_gpu.get("scheduleSHA256"),
        },
        "rolling": {
            "eventCount": rolling_meta.get("observerWorldlineEventCount"),
            "scheduleBytes": rolling_meta.get("observerWorldlineScheduleBytes"),
            "acquisitionEndSeconds": rolling_meta.get("observerAcquisitionEndSeconds"),
            "terminalLedger": rolling_meta.get("observerWorldlineTerminalCounts"),
            "scheduleSHA256": rolling_gpu.get("scheduleSHA256"),
        },
        "productionScheduleIndependentOracle": production_oracle_comparison,
        "rawRadianceQuadrature": {
            "samples": [4, 8, 16],
            "rmse4to8": error_4_8,
            "rmse8to16": error_8_16,
            "refinementRatio": refinement_ratio,
            "finestNormalizedRMSE": finest_nrmse,
            "allowedFinestNormalizedRMSE": 0.06,
            "note": "Sharp zero-thickness disk/horizon/escape boundaries limit global image quadrature order; this gate proves refinement, not second-order smooth-image convergence.",
        },
        "signedKerrFarView": signed_kerr,
        "highSpinWideField": {
            "worldlineAndView": {
                "spin": 0.9,
                "fovDegrees": 45.0,
                "size": [32, 18],
                "shutterSamples": 4,
                "tauOpenSeconds": 0.02,
                "shutterSeconds": 0.05,
            },
            "preview": {
                "maxSteps": 3200,
                "hM": 0.01,
                "kerrTolerance": 1.0e-5,
                "returnCode": high_spin_preview.returncode,
                "complete": high_spin_preview_passed,
            },
            "prescribedConvergenceRuns": high_spin_runs,
            "hVsHOver2RGBRMSE": high_spin_h_rmse,
            "hVsHOver2NormalizedRMSE": high_spin_h_nrmse,
            "allowedNormalizedRMSE": 0.03,
            "classification": "scoped-converged-config-pass" if high_spin_converged_pair_passed else "physical-blocker",
        },
        "threadgroupSafety": {
            "requestedOverride": [32, 9],
            "requestedThreads": 288,
            "fixedScratchLaneLimit": 256,
            "returnCode": unsafe_tg.returncode,
        },
        "strictSourceInvariance": {
            "imageSize": [16, 10],
            "diskModel": "flow",
            "diskFlowTimes": [0.0, 123.456],
            "rawRadianceSHA256": source_phase_hashes,
            "byteIdentical": source_phase_hashes["phase0"] == source_phase_hashes["phase123"],
            "gFactorEncoding": "unclamped_invariant_eobs_over_eemit_v1",
            "emissionAngleRoundoffEncoding": (
                "v_disk.w=max(mu_raw-1,0);projection<=16-float-ulp-at-unity-v1"
            ),
            "sourceFrozenAcrossShutter": all(
                meta.get("observerSourceFrozenAcrossShutter") is True
                for meta in source_phase_meta.values()
            ),
        },
        "coplanarRazorThinPolicy": {
            "imageSize": [16, 9],
            "observerAndDiskPlane": "equatorial",
            "singularScanline": {"y": 4, "pixelCount": 16},
            "returnCode": coplanar_failure.returncode,
            "terminalLedger": coplanar_ledger,
            "policy": (
                "fail closed: an exactly coplanar ray overlaps a continuum of the "
                "zero-thickness emitter and is not a unique point intersection"
            ),
            "requiredFuturePrescriptionForPromotion": (
                "finite-thickness radiative transfer or an explicitly validated "
                "one-sided limb/coplanar limit"
            ),
        },
        "knownBlockers": {
            "highSpinWideFieldKerrPhysicalBlocker": None if high_spin_converged_pair_passed else
                "a=0.9, FOV=45 deg prescribed h/h2 pair did not pass the scoped convergence gate",
            "highSpinDefaultPreviewConfigurationRejected": not high_spin_preview_passed,
            "externalTransportedWorldlineFamiliesCompared": 0,
            "requiredExternalFamilies": 2,
            "slowLightValidatedByThisFastLightScript": False,
            "slowLightSeparateValidationRequired": True,
            "horizonRegularProductionFreefall": False,
            "finiteThicknessOrCoplanarLimbTransfer": False,
            "conferenceObserverWorldlinePromotionAllowed": False,
        },
        "promotion": {
            "productionSchwarzschildGlobalRollingScopedAllowed": passed,
            "signedKerrFarViewScopedAllowed": passed,
            "highSpinWideFieldKerrScopedConvergedConfigurationAllowed": high_spin_converged_pair_passed,
            "highSpinWideFieldKerrDefaultPreviewAllowed": high_spin_preview_passed,
            "fullObserverWorldlineScientificPromotionAllowed": False,
        },
    }
    report_path = args.out_dir / "production_observer_worldline_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
