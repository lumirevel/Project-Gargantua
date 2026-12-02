#!/usr/bin/env python3
"""Replay production RT-COV-1b reason-7 failures without changing admission.

The tool compiles a validation-only Metal library from the current source.  A
compile-time witness page reuses the stable CollisionInfo64 payload only for
invalid reason-7 rays, recording the accepted parent endpoints and conserved
canonical constants.  The executable is copied from an already frozen Release
product, and an adjacent validation manifest binds that exact executable to the
instrumented safe/precise metallib.

The captured parent states are then dispatched through the same production
dense selector and through the broader dense-output probe.  A separate
binary64 implementation of the Boyer-Lindquist Hamiltonian and DP5(4) step
records conditioning diagnostics.  No tolerance, terminal classification,
momentum, source field, or radiative accumulator is modified.  This is a
diagnostic and can never promote a scientific result.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from typing import Any, Mapping, Sequence


sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
DENSE_SCRIPT = ROOT / "scripts" / "validate_rt_covariant_dense_output.py"
DEFAULT_BASE_REPORT = Path(
    "/private/tmp/"
    "bh_project_external_grrt_contract_final_v10c_20260727/"
    "project_external_grrt_promotion_report.json"
)
DEFAULT_OUT = Path("/private/tmp/bh_rt_covariant_reason7_replay")
WITNESS_MACRO = "BH_ENABLE_RT_COVARIANT_FAILURE_WITNESS_V1"
COLLISION64 = struct.Struct("<IffI4f4f4f")
INVALID_TERMINAL = 4
DENSE_CANONICAL_REASON = 7


class DiagnosticError(RuntimeError):
    """A hard provenance, execution, ABI, or replay failure."""


def load_dense_module() -> Any:
    spec = importlib.util.spec_from_file_location("bh_dense_validator", DENSE_SCRIPT)
    if spec is None or spec.loader is None:
        raise DiagnosticError(f"cannot import {DENSE_SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()


def json_safe(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        if math.isnan(value):
            return "NaN"
        return "Infinity" if value > 0.0 else "-Infinity"
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    return value


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(
            json_safe(value),
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n",
        encoding="utf-8",
    )


def round_to_ieee_binary32(value: float) -> float:
    """Return the exact binary64 spelling of the production Metal float."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


def reset_private_tmp(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    private_tmp = Path("/private/tmp").resolve()
    if private_tmp not in resolved.parents or resolved == private_tmp:
        raise DiagnosticError("output directory must be a child of /private/tmp")
    if resolved.exists():
        shutil.rmtree(resolved)
    resolved.mkdir(parents=True)
    return resolved


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-report", type=Path, default=DEFAULT_BASE_REPORT)
    parser.add_argument(
        "--base-case",
        default="",
        help=(
            "named details.strictRenderProcesses case in an RT-COV-1b "
            "production-validator report; when omitted, use the first "
            "projectProductionProbe run"
        ),
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--captured-witness-report",
        type=Path,
        help=(
            "reuse hash-bound reason-7 witnesses captured by an earlier "
            "instrumented production run; current Metal selector execution "
            "still occurs in this run"
        ),
    )
    parser.add_argument(
        "--expected-captured-witness-sha256",
        default="",
        help="required exact SHA-256 when --captured-witness-report is used",
    )
    parser.add_argument("--repeat-count", type=int, default=2)
    parser.add_argument("--timeout", type=float, default=240.0)
    parser.add_argument("--null-tolerance", type=float, default=8.0e-5)
    parser.add_argument("--embedded-tolerance", type=float, default=1.0e-5)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def option_value(command: Sequence[str], option: str) -> str:
    try:
        index = command.index(option)
    except ValueError as error:
        raise DiagnosticError(f"base command lacks {option}") from error
    if index + 1 >= len(command):
        raise DiagnosticError(f"base command has no value for {option}")
    return command[index + 1]


def replace_option(command: list[str], option: str, value: str) -> None:
    while option in command:
        index = command.index(option)
        if index + 1 >= len(command):
            raise DiagnosticError(f"malformed option in base command: {option}")
        del command[index:index + 2]
    insert_at = len(command)
    if command and command[-1] == "--debug":
        insert_at -= 1
    command[insert_at:insert_at] = [option, value]


def run_logged(
    command: Sequence[str],
    *,
    log: Path,
    timeout: float,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    developer = Path("/Applications/Xcode.app/Contents/Developer")
    if developer.is_dir():
        environment["DEVELOPER_DIR"] = str(developer)
    completed = subprocess.run(
        list(command),
        cwd=ROOT,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    log.write_text(
        "$ " + " ".join(command)
        + "\n\nSTDOUT\n" + completed.stdout
        + "\nSTDERR\n" + completed.stderr,
        encoding="utf-8",
    )
    return completed


def load_base_run(
    report_path: Path,
    base_case: str,
) -> tuple[dict[str, Any], list[str]]:
    if not report_path.is_file():
        raise DiagnosticError(f"base report is missing: {report_path}")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    command: Any = None
    if base_case:
        details = report.get("details")
        cases = (
            details.get("strictRenderProcesses")
            if isinstance(details, dict) else None
        )
        selected = cases.get(base_case) if isinstance(cases, dict) else None
        if not isinstance(selected, dict):
            raise DiagnosticError(
                f"base report has no strict render case {base_case!r}"
            )
        command = selected.get("command")
    else:
        probe = report.get("projectProductionProbe")
        runs = probe.get("runs") if isinstance(probe, dict) else None
        if not isinstance(runs, list) or not runs:
            raise DiagnosticError(
                "base report has no project production run; pass "
                "--base-case for an RT-COV-1b production-validator report"
            )
        command = runs[0].get("command")
    if not isinstance(command, list) or not all(isinstance(item, str) for item in command):
        raise DiagnosticError("base project command is malformed")
    return report, list(command)


def load_captured_witness_report(
    path: Path,
    expected_sha256: str,
) -> tuple[list[list[dict[str, Any]]], dict[str, Any]]:
    resolved = path.expanduser().resolve()
    if not expected_sha256:
        raise DiagnosticError(
            "--expected-captured-witness-sha256 is required with "
            "--captured-witness-report"
        )
    if not resolved.is_file():
        raise DiagnosticError(f"captured witness report is missing: {resolved}")
    observed_sha256 = sha256_file(resolved)
    if observed_sha256 != expected_sha256.lower():
        raise DiagnosticError(
            "captured witness report SHA-256 mismatch: "
            f"{observed_sha256} != {expected_sha256.lower()}"
        )
    report = json.loads(resolved.read_text(encoding="utf-8"))
    runs = report.get("productionWitnessRuns")
    if not isinstance(runs, list) or len(runs) < 2:
        raise DiagnosticError(
            "captured witness report lacks two production witness runs"
        )
    payloads: list[list[dict[str, Any]]] = []
    summaries: list[dict[str, Any]] = []
    for index, run in enumerate(runs):
        witnesses = run.get("witnesses") if isinstance(run, Mapping) else None
        if (
            not isinstance(witnesses, list)
            or not witnesses
            or run.get("returnCode") != 0
            or run.get("diagnosticExemptionObserved") is not True
            or run.get("collisionExists") is not True
        ):
            raise DiagnosticError(
                f"captured witness run {index} is incomplete or unsuccessful"
            )
        payloads.append(witnesses)
        summaries.append(
            {
                "command": run.get("command"),
                "returnCode": run.get("returnCode"),
                "collisionSHA256": run.get("collisionSHA256"),
                "stdoutSHA256": run.get("stdoutSHA256"),
                "stderrSHA256": run.get("stderrSHA256"),
                "diagnosticExemptionObserved": run.get(
                    "diagnosticExemptionObserved"
                ),
                "witnessCount": len(witnesses),
                "witnessPayloadSHA256": canonical_sha256(witnesses),
            }
        )
    first_sha = canonical_sha256(payloads[0])
    if any(canonical_sha256(payload) != first_sha for payload in payloads[1:]):
        raise DiagnosticError("captured witness payloads are not repeat-exact")
    return payloads, {
        "mode": "archived-hash-bound-production-witness-replay",
        "path": str(resolved),
        "sha256": observed_sha256,
        "schema": report.get("schema"),
        "statusAtCapture": report.get("status"),
        "currentRendererExecutedForWitnessCapture": False,
        "currentSelectorExecutedFromCurrentSource": True,
        "runs": summaries,
    }


def base_reason7_pixels(
    report: Mapping[str, Any],
    base_case: str,
) -> list[tuple[int, int]]:
    if base_case:
        details = report.get("details")
        cases = (
            details.get("strictRenderProcesses")
            if isinstance(details, Mapping) else None
        )
        selected = cases.get(base_case) if isinstance(cases, Mapping) else None
        stderr = selected.get("stderr") if isinstance(selected, Mapping) else None
        if not isinstance(stderr, str):
            raise DiagnosticError(
                f"strict render case {base_case!r} has no captured stderr"
            )
        matches = re.findall(
            r"\(x=(\d+),y=(\d+),status=4,reason=7(?:\.0)?(?:,|\))",
            stderr,
        )
        pixels = sorted({(int(x), int(y)) for x, y in matches})
        if not pixels:
            raise DiagnosticError(
                f"strict render case {base_case!r} has no reason-7 pixel"
            )
        return pixels

    probe = report.get("projectProductionProbe")
    runs = probe.get("runs") if isinstance(probe, Mapping) else None
    first = runs[0] if isinstance(runs, list) and runs else None
    ledger = first.get("failureLedger") if isinstance(first, Mapping) else None
    failures = (
        ledger.get("failedRaySamples")
        if isinstance(ledger, Mapping) else None
    )
    if not isinstance(failures, list):
        raise DiagnosticError(
            "base project production run has no failed-ray ledger"
        )
    return sorted(
        {
            (int(row["x"]), int(row["y"]))
            for row in failures
            if int(row["firstFailureReason"]) == DENSE_CANONICAL_REASON
        }
    )


def prepare_validation_product(
    out: Path,
    frozen_binary: Path,
    validation_metallib: Path,
) -> tuple[Path, dict[str, Any]]:
    source_manifest = frozen_binary.parent / "renderer_product_pair_v1.json"
    if not frozen_binary.is_file() or not source_manifest.is_file():
        raise DiagnosticError("frozen executable/product-pair manifest is missing")
    product = out / "validation_product"
    product.mkdir()
    binary = product / "Blackhole"
    metallib = product / "default.metallib"
    manifest = product / "renderer_product_pair_v1.json"
    shutil.copy2(frozen_binary, binary)
    shutil.copy2(validation_metallib, metallib)
    binary.chmod(binary.stat().st_mode | 0o111)
    payload = json.loads(source_manifest.read_text(encoding="utf-8"))
    payload["executableFileName"] = "Blackhole"
    payload["metalLibraryFileName"] = "default.metallib"
    payload["executableSHA256"] = sha256_file(binary)
    payload["metalLibrarySHA256"] = sha256_file(metallib)
    write_json(manifest, payload)
    return binary, {
        "classification": "validation-only executable/instrumented-metallib pair",
        "binary": str(binary),
        "binarySHA256": sha256_file(binary),
        "metallib": str(metallib),
        "metallibSHA256": sha256_file(metallib),
        "manifest": str(manifest),
        "manifestSHA256": sha256_file(manifest),
        "manifestPayload": payload,
        "frozenBinary": str(frozen_binary),
        "frozenBinarySHA256": sha256_file(frozen_binary),
        "binaryByteIdenticalToFrozen": binary.read_bytes() == frozen_binary.read_bytes(),
    }


def link_full_validation_metallib(
    dense_module: Any,
    snapshot: Path,
    out: Path,
    trace_build: Mapping[str, Any],
) -> tuple[Path, dict[str, Any]]:
    """Link the instrumented trace AIR with the normal compose translation unit."""
    build_dir = out / "metal_build"
    trace_air = build_dir / "reason7_product_trace.air"
    compose_air = build_dir / "reason7_compose.air"
    full_metallib = build_dir / "reason7_full_default.metallib"
    trace_compile_command = [
        "xcrun", "-sdk", "macosx", "metal",
        "-std=metal3.1", "-fno-fast-math",
        f"-D{WITNESS_MACRO}=1",
        "-I", str(snapshot),
        "-c", str(snapshot / "integral.metal"),
        "-o", str(trace_air),
    ]
    trace_compiled = dense_module.run(
        trace_compile_command,
        cwd=out,
        log=build_dir / "reason7_product_trace_metal.log",
    )
    compile_command = [
        "xcrun", "-sdk", "macosx", "metal",
        "-std=metal3.1", "-fno-fast-math",
        "-I", str(snapshot),
        "-c", str(snapshot / "compose_only.metal"),
        "-o", str(compose_air),
    ]
    compiled = dense_module.run(
        compile_command,
        cwd=out,
        log=build_dir / "reason7_compose_metal.log",
    )
    link_command = [
        "xcrun", "-sdk", "macosx", "metallib",
        str(trace_air),
        str(compose_air),
        "-o", str(full_metallib),
    ]
    linked = dense_module.run(
        link_command,
        cwd=out,
        log=build_dir / "reason7_full_metallib.log",
    )
    return full_metallib, {
        "safePrecise": True,
        "floatingPointContractionMatchesXcodeReleaseDefault": True,
        "traceProbeAIR": trace_build["air"],
        "traceProbeAIRSHA256": trace_build["airSha256"],
        "traceAIR": str(trace_air),
        "traceAIRSHA256": sha256_file(trace_air),
        "traceCompileCommand": trace_compile_command,
        "traceCompileReturnCode": trace_compiled.returncode,
        "composeAIR": str(compose_air),
        "composeAIRSHA256": sha256_file(compose_air),
        "metallib": str(full_metallib),
        "metallibSHA256": sha256_file(full_metallib),
        "composeCompileCommand": compile_command,
        "composeCompileReturnCode": compiled.returncode,
        "linkCommand": link_command,
        "linkReturnCode": linked.returncode,
    }


def decode_witnesses(
    collision_path: Path,
    width: int,
    height: int,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    raw = collision_path.read_bytes()
    expected = width * height * COLLISION64.size
    if len(raw) != expected:
        raise DiagnosticError(
            f"CollisionInfo64 byte count {len(raw)} != {expected}"
        )
    witnesses: list[dict[str, Any]] = []
    terminals: dict[str, int] = {}
    for index, row in enumerate(COLLISION64.iter_unpack(raw)):
        terminal = int(row[3])
        terminals[str(terminal)] = terminals.get(str(terminal), 0) + 1
        reason_raw = float(row[8])
        reason = int(math.floor(reason_raw)) if math.isfinite(reason_raw) else -1
        if terminal != INVALID_TERMINAL or reason != DENSE_CANONICAL_REASON:
            continue
        values = [
            float(row[1]), float(row[2]), float(row[4]), float(row[5]),
            float(row[6]), float(row[7]), float(row[9]), float(row[10]),
            float(row[11]), float(row[12]), float(row[13]),
            float(row[14]), float(row[15]),
        ]
        if not all(math.isfinite(value) for value in values):
            raise DiagnosticError("reason-7 witness contains a non-finite field")
        witnesses.append(
            {
                "pixel": {"x": index % width, "y": index // width},
                "reason": reason,
                "failureFractionFromReason": 2.0 * (reason_raw - reason),
                "state0": {
                    "r": values[0], "theta": values[1],
                    "pr": values[2], "ptheta": values[3],
                },
                "state1": {
                    "r": values[4], "theta": values[5],
                    "pr": values[6], "ptheta": values[7],
                },
                "qT": values[8],
                "qPhi": values[9],
                "hGeom": values[10],
                "denseFraction": values[11],
                "carterQ": values[12],
            }
        )
    return witnesses, terminals


def primitives(r_input: float, theta_input: float, a: float) -> dict[str, float]:
    r = max(r_input, 1.0e-6)
    theta = min(max(theta_input, 1.0e-5), math.pi - 1.0e-5)
    a2 = a * a
    r2 = r * r
    s = math.sin(theta)
    c = math.cos(theta)
    s2 = s * s
    c2 = c * c
    sigma = r2 + a2 * c2
    delta = max(r * (r - 2.0) + a2, 1.0e-10)
    inv_sigma = 1.0 / sigma
    inv_delta = 1.0 / delta
    inv_sigma_delta = inv_sigma * inv_delta
    return {
        "r": r, "theta": theta, "a": a, "a2": a2, "r2": r2,
        "rsa2": r2 + a2, "s": s, "c": c, "s2": s2, "c2": c2,
        "sc": s * c, "sigma": sigma, "delta": delta,
        "is": inv_sigma, "id": inv_delta, "isd": inv_sigma_delta,
        "is2": 1.0 / s2,
        "rlc": r * inv_sigma + (r - 1.0) * inv_delta,
        "tlc": 2.0 * a2 * s * c * inv_sigma,
    }


def inverse_metric_and_derivatives(
    p: Mapping[str, float],
) -> tuple[dict[str, float], dict[str, float]]:
    k = 2.0 * p["r"] * p["rsa2"] * p["isd"]
    w = 2.0 * p["a"] * p["r"] * p["isd"]
    phi_numerator = p["delta"] - p["a2"] * p["s2"]
    g = {
        "tt": -1.0 - k,
        "tp": -w,
        "pp": phi_numerator * p["isd"] * p["is2"],
        "rr": p["delta"] * p["is"],
        "th": p["is"],
    }
    inv_sigma2 = p["is"] * p["is"]
    radial_grr_numerator = (
        p["r"] * (p["r"] - (p["a"] * p["s"]) ** 2)
        - p["a2"] * p["c2"]
    )
    theta_bracket = (
        (p["sigma"] - p["a2"] * p["s2"])
        * inv_sigma2 * p["is2"] * p["is2"]
        + p["a2"] * p["a2"] * p["is"] * p["isd"]
    )
    d = {
        "rtt": -k * (
            1.0 / p["r"] + 2.0 * p["r"] / p["rsa2"]
            - 2.0 * p["rlc"]
        ),
        "rtp": -w * (1.0 / p["r"] - 2.0 * p["rlc"]),
        "rpp": (
            -2.0 * p["r"] * inv_sigma2 * p["is2"]
            + 2.0 * p["a2"] * p["isd"] * p["rlc"]
        ),
        "rrr": 2.0 * radial_grr_numerator * inv_sigma2,
        "rth": -2.0 * p["r"] * inv_sigma2,
        "ttt": -k * p["tlc"],
        "ttp": -w * p["tlc"],
        "tpp": -2.0 * p["sc"] * theta_bracket,
        "trr": 2.0 * p["a2"] * p["sc"] * p["is"] * g["rr"],
        "tth": 2.0 * p["a2"] * p["sc"] * inv_sigma2,
    }
    return g, d


def rhs64(
    state: Sequence[float],
    a: float,
    q_t: float,
    q_phi: float,
) -> tuple[float, ...]:
    p = primitives(state[1], state[2], a)
    g, d = inverse_metric_and_derivatives(p)
    pr = state[4]
    ptheta = state[5]
    pr2 = pr * pr
    ptheta2 = ptheta * ptheta
    term_r = math.fsum(
        (
            d["rtt"] * q_t * q_t,
            2.0 * d["rtp"] * q_t * q_phi,
            d["rpp"] * q_phi * q_phi,
            d["rrr"] * pr2,
            d["rth"] * ptheta2,
        )
    )
    term_theta = math.fsum(
        (
            d["ttt"] * q_t * q_t,
            2.0 * d["ttp"] * q_t * q_phi,
            d["tpp"] * q_phi * q_phi,
            d["trr"] * pr2,
            d["tth"] * ptheta2,
        )
    )
    return (
        g["tt"] * q_t + g["tp"] * q_phi,
        g["rr"] * pr,
        g["th"] * ptheta,
        g["tp"] * q_t + g["pp"] * q_phi,
        -0.5 * term_r,
        -0.5 * term_theta,
    )


def add_stage(
    state: Sequence[float],
    h: float,
    coefficients: Sequence[float],
    stages: Sequence[Sequence[float]],
) -> tuple[float, ...]:
    return tuple(
        state[index] + h * math.fsum(
            coefficient * stage[index]
            for coefficient, stage in zip(coefficients, stages)
        )
        for index in range(6)
    )


def dp54_trial64(
    state: Sequence[float],
    h: float,
    a: float,
    q_t: float,
    q_phi: float,
) -> tuple[tuple[float, ...], float]:
    k1 = rhs64(state, a, q_t, q_phi)
    s2 = add_stage(state, h, (1.0 / 5.0,), (k1,))
    k2 = rhs64(s2, a, q_t, q_phi)
    s3 = add_stage(state, h, (3.0 / 40.0, 9.0 / 40.0), (k1, k2))
    k3 = rhs64(s3, a, q_t, q_phi)
    s4 = add_stage(
        state, h, (44.0 / 45.0, -56.0 / 15.0, 32.0 / 9.0),
        (k1, k2, k3),
    )
    k4 = rhs64(s4, a, q_t, q_phi)
    s5 = add_stage(
        state, h,
        (19372.0 / 6561.0, -25360.0 / 2187.0,
         64448.0 / 6561.0, -212.0 / 729.0),
        (k1, k2, k3, k4),
    )
    k5 = rhs64(s5, a, q_t, q_phi)
    s6 = add_stage(
        state, h,
        (9017.0 / 3168.0, -355.0 / 33.0, 46732.0 / 5247.0,
         49.0 / 176.0, -5103.0 / 18656.0),
        (k1, k2, k3, k4, k5),
    )
    k6 = rhs64(s6, a, q_t, q_phi)
    y5 = add_stage(
        state, h,
        (35.0 / 384.0, 500.0 / 1113.0, 125.0 / 192.0,
         -2187.0 / 6784.0, 11.0 / 84.0),
        (k1, k3, k4, k5, k6),
    )
    k7 = rhs64(y5, a, q_t, q_phi)
    y4 = add_stage(
        state, h,
        (5179.0 / 57600.0, 7571.0 / 16695.0, 393.0 / 640.0,
         -92097.0 / 339200.0, 187.0 / 2100.0, 1.0 / 40.0),
        (k1, k3, k4, k5, k6, k7),
    )
    errors = [
        abs(y5[index] - y4[index])
        / max(1.0, abs(state[index]), abs(y5[index]))
        for index in range(6)
    ]
    return y5, max(errors)


def null_residual64(
    r: float,
    theta: float,
    pr: float,
    ptheta: float,
    a: float,
    q_t: float,
    q_phi: float,
) -> dict[str, float]:
    p = primitives(r, theta, a)
    g, _ = inverse_metric_and_derivatives(p)
    bl_terms = (
        g["tt"] * q_t * q_t,
        2.0 * g["tp"] * q_t * q_phi,
        g["rr"] * pr * pr,
        g["th"] * ptheta * ptheta,
        g["pp"] * q_phi * q_phi,
    )
    bl_raw = math.fsum(bl_terms)
    bl_scale = max(math.fsum(abs(value) for value in bl_terms), 1.0)

    q_r_ks = pr - (2.0 * p["r"] / p["delta"]) * q_t \
        - (a / p["delta"]) * q_phi
    f = 2.0 * p["r"] / p["sigma"]
    ks_terms = (
        -(1.0 + f) * q_t * q_t,
        2.0 * f * q_t * q_r_ks,
        (p["delta"] / p["sigma"]) * q_r_ks * q_r_ks,
        2.0 * (a / p["sigma"]) * q_r_ks * q_phi,
        (1.0 / p["sigma"]) * ptheta * ptheta,
        (1.0 / (p["sigma"] * p["s2"])) * q_phi * q_phi,
    )
    ks_raw = math.fsum(ks_terms)
    ks_scale = max(math.fsum(abs(value) for value in ks_terms), 1.0)
    return {
        "delta": p["delta"],
        "qRKS": q_r_ks,
        "blRaw": bl_raw,
        "blScale": bl_scale,
        "blScaled": abs(bl_raw) / bl_scale,
        "ksRaw": ks_raw,
        "ksScale": ks_scale,
        "ksScaled": abs(ks_raw) / ks_scale,
        "blCancellationCondition": (
            math.inf if bl_raw == 0.0 else bl_scale / abs(bl_raw)
        ),
        "ksCancellationCondition": (
            math.inf if ks_raw == 0.0 else ks_scale / abs(ks_raw)
        ),
    }


def carter_q64(
    theta: float,
    ptheta: float,
    a: float,
    q_t: float,
    q_phi: float,
) -> float:
    sin_theta = math.sin(theta)
    cos_theta = math.cos(theta)
    sin2 = max(sin_theta * sin_theta, 1.0e-10)
    return ptheta * ptheta + cos_theta * cos_theta * (
        q_phi * q_phi / sin2 - a * a * q_t * q_t
    )


def launch_carter_compatibility64(
    theta: float,
    ptheta: float,
    a: float,
    q_t: float,
    q_phi: float,
    launch_q: float,
) -> dict[str, float | bool]:
    local_q = carter_q64(theta, ptheta, a, q_t, q_phi)
    q_scale = max(abs(local_q) + abs(launch_q), 1.0)
    sin_theta = math.sin(theta)
    cos_theta = math.cos(theta)
    sin2 = max(sin_theta * sin_theta, 1.0e-10)
    polar_bracket = q_phi * q_phi / sin2 - a * a * q_t * q_t
    polar_potential = launch_q - cos_theta * cos_theta * polar_bracket
    polar_scale = max(
        abs(launch_q) + abs(cos_theta * cos_theta * polar_bracket), 1.0
    )
    polar_margin = 128.0 * 1.1920928955078125e-7 * polar_scale
    return {
        "localQ": local_q,
        "launchQ": launch_q,
        "relativeQDrift": abs(local_q - launch_q) / q_scale,
        "polarPotentialFromLaunchQ": polar_potential,
        "polarRoundoffMargin": polar_margin,
        "launchPolarDomainAdmissible": polar_potential >= -polar_margin,
    }


def analyze_replay(
    witnesses: Sequence[Mapping[str, Any]],
    dense_rows: Sequence[Mapping[str, Any]],
    selector_rows: Sequence[Mapping[str, Any]],
    *,
    spin: float,
    null_tolerance: float,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for witness, dense, selector in zip(witnesses, dense_rows, selector_rows):
        state0 = (
            0.0,
            float(witness["state0"]["r"]),
            float(witness["state0"]["theta"]),
            0.0,
            float(witness["state0"]["pr"]),
            float(witness["state0"]["ptheta"]),
        )
        q_t = float(witness["qT"])
        q_phi = float(witness["qPhi"])
        h = float(witness["hGeom"])
        endpoint64, endpoint_error64 = dp54_trial64(
            state0, h, spin, q_t, q_phi
        )
        captured1 = witness["state1"]
        endpoint_differences = {
            "r": abs(endpoint64[1] - float(captured1["r"])),
            "theta": abs(endpoint64[2] - float(captured1["theta"])),
            "pr": abs(endpoint64[4] - float(captured1["pr"])),
            "ptheta": abs(endpoint64[5] - float(captured1["ptheta"])),
        }
        methods: dict[str, Any] = {}
        for name, x_field, p_field, metal_pair in (
            ("hermite", "hermiteX", "hermitePNull", selector["methodNull"][0:2]),
            ("fractionalDP5", "directX", "directPNull", selector["methodNull"][2:4]),
        ):
            x = dense[x_field]
            momentum = dense[p_field]
            independent = null_residual64(
                float(x[1]), float(x[2]), float(momentum[0]),
                float(momentum[1]), spin, q_t, q_phi
            )
            methods[name] = {
                "candidate": {
                    "r": x[1], "theta": x[2],
                    "pr": momentum[0], "ptheta": momentum[1],
                },
                "metalScaledNull": {
                    "BL": float(metal_pair[0]),
                    "KS": float(metal_pair[1]),
                },
                "binary64Recontraction": independent,
                "passesUnchangedMetalTolerance": (
                    math.isfinite(float(metal_pair[0]))
                    and math.isfinite(float(metal_pair[1]))
                    and max(float(metal_pair[0]), float(metal_pair[1]))
                    <= null_tolerance
                ),
            }
        launch_q = float(witness["carterQ"])
        state0_carter = launch_carter_compatibility64(
            float(witness["state0"]["theta"]),
            float(witness["state0"]["ptheta"]),
            spin,
            q_t,
            q_phi,
            launch_q,
        )
        direct_carter = launch_carter_compatibility64(
            float(dense["directX"][2]),
            float(dense["directPNull"][1]),
            spin,
            q_t,
            q_phi,
            launch_q,
        )
        carter_momentum = selector["selectedPNull"]
        carter_momentum_finite = all(
            math.isfinite(float(value)) for value in carter_momentum
        )
        carter_independent = (
            null_residual64(
                float(dense["directX"][1]),
                float(dense["directX"][2]),
                float(carter_momentum[0]),
                float(carter_momentum[1]),
                spin,
                q_t,
                q_phi,
            )
            if carter_momentum_finite else None
        )
        production_selected = (
            int(selector["selection"][3]) == 1
            and int(selector["selection"][1]) == 2
        )
        diagnostic_candidate_valid = (
            int(selector["replay"][0]) == 1
            if not production_selected else True
        )
        diagnostic_local_valid = (
            int(selector["replay"][3]) == 1
            if not production_selected
            else int(selector["replay"][1]) == 0
        )
        rows.append(
            {
                "pixel": witness["pixel"],
                "witness": witness,
                "selector": selector,
                "denseProbeStatus": dense["status"],
                "endpointBinary64": {
                    "state": {
                        "r": endpoint64[1], "theta": endpoint64[2],
                        "pr": endpoint64[4], "ptheta": endpoint64[5],
                    },
                    "embeddedError": endpoint_error64,
                    "absoluteDifferenceFromCapturedBinary32": endpoint_differences,
                },
                "methods": methods,
                "launchInvariantCompatibility": {
                    "state0": state0_carter,
                    "fractionalDP5DenseState": direct_carter,
                },
                "carterSeparatedExactLaunchInvariant": {
                    "compiledValidationOnly": True,
                    "stateCandidateValid": diagnostic_candidate_valid,
                    "localStateValid": diagnostic_local_valid,
                    "methodID": (
                        int(selector["selection"][1])
                        if production_selected
                        else int(selector["replay"][2])
                    ),
                    "candidate": {
                        "r": dense["directX"][1],
                        "theta": dense["directX"][2],
                        "pr": carter_momentum[0],
                        "ptheta": carter_momentum[1],
                    },
                    "metalScaledNull": {
                        "BL": carter_momentum[2],
                        "KS": carter_momentum[3],
                    },
                    "binary64Recontraction": carter_independent,
                    "diagnostics": {
                        "directEmbeddedError": selector["diagnostics0"][0],
                        "directRawNull": selector["diagnostics0"][1],
                        "relativeMomentumCorrection":
                            selector["diagnostics0"][2],
                        "invariantRelativeAllowance":
                            selector["diagnostics0"][3],
                        "qInvariantRelativeDrift":
                            selector["diagnostics1"][0],
                        "radialPotentialRelativeDrift":
                            selector["diagnostics1"][1],
                        "correctionRelativeAllowance":
                            selector["diagnostics1"][2],
                        "turningSignRelativeFloor":
                            selector["diagnostics1"][3],
                    },
                    "productionSelected": production_selected,
                },
            }
        )
    return rows


def main() -> int:
    args = parse_args()
    if args.repeat_count < 2:
        raise DiagnosticError("repeat-count must be at least two")
    if not (0.0 < args.null_tolerance <= 1.0e-3):
        raise DiagnosticError("null tolerance is outside the production gate")
    if not math.isclose(args.embedded_tolerance, 1.0e-5, rel_tol=0.0, abs_tol=0.0):
        raise DiagnosticError(
            "this V1 replay is frozen to production dense tolerance 1e-5"
        )
    if bool(args.captured_witness_report) != bool(
        args.expected_captured_witness_sha256
    ):
        raise DiagnosticError(
            "--captured-witness-report and "
            "--expected-captured-witness-sha256 must be supplied together"
        )

    out = reset_private_tmp(args.out_dir)
    dense_module = load_dense_module()
    base_report, base_command = load_base_run(
        args.base_report.resolve(),
        args.base_case,
    )
    frozen_binary = Path(base_command[0]).resolve()
    width = int(option_value(base_command, "--width"))
    height = int(option_value(base_command, "--height"))
    requested_spin = float(option_value(base_command, "--spin"))
    # PackedParams.spin is Swift Float.  The independent binary64
    # recontractions must use the exact Kerr parameter consumed by Metal,
    # not the command-line Double before ABI packing; near r_+ even one
    # binary32 rounding step is strongly amplified in canonical p_r.
    spin = round_to_ieee_binary32(requested_spin)
    nu_obs = float(option_value(base_command, "--nu-obs-hz"))

    snapshot, snapshot_manifest = dense_module.snapshot_sources(out)
    compose_source = ROOT / "Blackhole" / "compose_only.metal"
    snapshot_compose = snapshot / "compose_only.metal"
    shutil.copy2(compose_source, snapshot_compose)
    snapshot_manifest["composeOnly"] = {
        "repositoryPath": str(compose_source),
        "repositorySHA256": sha256_file(compose_source),
        "snapshotPath": str(snapshot_compose),
        "snapshotSHA256": sha256_file(snapshot_compose),
        "contentMatchesRepositoryAtSnapshot": (
            snapshot_compose.read_bytes() == compose_source.read_bytes()
        ),
    }
    build = dense_module.compile_metallib(
        snapshot,
        out,
        "reason7_witness",
        macros=(
            WITNESS_MACRO,
            dense_module.DIAGNOSTIC_CARTER_MACRO,
        ),
    )
    full_metallib, full_build = link_full_validation_metallib(
        dense_module, snapshot, out, build
    )
    runner, runner_info = dense_module.build_runner(out)
    validation_binary, validation_product = prepare_validation_product(
        out, frozen_binary, full_metallib
    )

    runs: list[dict[str, Any]] = []
    witness_payloads: list[list[dict[str, Any]]] = []
    witness_capture: dict[str, Any]
    if args.captured_witness_report:
        witness_payloads, witness_capture = load_captured_witness_report(
            args.captured_witness_report,
            args.expected_captured_witness_sha256,
        )
    else:
        for repeat in range(1, args.repeat_count + 1):
            collision = out / f"reason7_witness_r{repeat}.bin"
            command = list(base_command)
            command[0] = str(validation_binary)
            replace_option(command, "--output", str(collision))
            replace_option(
                command, "--realism-debug", "ray-terminal-diagnostics"
            )
            completed = run_logged(
                command,
                log=out / f"production_witness_r{repeat}.log",
                timeout=args.timeout,
            )
            captured: list[dict[str, Any]] = []
            terminals: dict[str, int] = {}
            if collision.is_file():
                captured, terminals = decode_witnesses(
                    collision, width, height
                )
            witness_payloads.append(captured)
            runs.append(
                {
                    "command": command,
                    "returnCode": completed.returncode,
                    "stdoutSHA256": hashlib.sha256(
                        completed.stdout.encode("utf-8")
                    ).hexdigest(),
                    "stderrSHA256": hashlib.sha256(
                        completed.stderr.encode("utf-8")
                    ).hexdigest(),
                    "diagnosticExemptionObserved": (
                        "terminal-ledger diagnostic exemption="
                        "ray-terminal-debug-only" in completed.stderr
                    ),
                    "collision": str(collision),
                    "collisionExists": collision.is_file(),
                    "collisionSHA256": (
                        sha256_file(collision) if collision.is_file() else ""
                    ),
                    "terminalCountsByABIValue": terminals,
                    "witnessCount": len(captured),
                    "witnesses": captured,
                }
            )
        witness_capture = {
            "mode": "current-instrumented-production-capture",
            "currentRendererExecutedForWitnessCapture": True,
            "currentSelectorExecutedFromCurrentSource": True,
            "runs": runs,
        }

    witnesses = witness_payloads[0]
    fixtures = [
        dense_module.Fixture(
            name=f"pixel_{row['pixel']['x']}_{row['pixel']['y']}",
            r=float(row["state0"]["r"]),
            theta=float(row["state0"]["theta"]),
            spin=spin,
            q_t=float(row["qT"]),
            q_phi=float(row["qPhi"]),
            p_r=float(row["state0"]["pr"]),
            p_theta=float(row["state0"]["ptheta"]),
            phi=0.0,
            h_geom=float(row["hGeom"]),
            fraction=float(row["denseFraction"]),
            beta=(0.0, 0.0, 0.0),
            q_obs=1.0,
            nu_obs_hz=nu_obs,
            null_tolerance=args.null_tolerance,
            carter_q=float(row["carterQ"]),
        )
        for row in witnesses
    ]
    general_input = out / "replay_dense_inputs.bin"
    selector_input = out / "replay_selector_inputs.bin"
    general_input.write_bytes(
        b"".join(
            dense_module.pack_fixture(index, row)
            for index, row in enumerate(fixtures)
        )
    )
    selector_input.write_bytes(
        b"".join(
            dense_module.pack_selector_fixture(index, row)
            for index, row in enumerate(fixtures)
        )
    )
    dense_rows, dense_dispatch = dense_module.dispatch(
        runner,
        Path(build["metallib"]),
        general_input,
        out / "replay_dense_outputs.bin",
        len(fixtures),
        "reason7_dense",
        out,
    )
    selector_rows, selector_dispatch = dense_module.dispatch(
        runner,
        Path(build["metallib"]),
        selector_input,
        out / "replay_selector_outputs.bin",
        len(fixtures),
        "reason7_selector",
        out,
        kernel=dense_module.SELECTOR_KERNEL,
        output_size=dense_module.SELECTOR_OUTPUT_SIZE,
        decoder=dense_module.decode_selector_output,
    )
    replay = analyze_replay(
        witnesses,
        dense_rows,
        selector_rows,
        spin=spin,
        null_tolerance=args.null_tolerance,
    )

    base_pixels = base_reason7_pixels(base_report, args.base_case)
    witness_pixels = sorted(
        (int(row["pixel"]["x"]), int(row["pixel"]["y"]))
        for row in witnesses
    )
    source_after = dense_module.source_manifest()
    capture_runs = witness_capture["runs"]
    capture_is_archived = (
        witness_capture["mode"]
        == "archived-hash-bound-production-witness-replay"
    )
    checks = {
        "frozenExecutableByteIdentityPreserved":
            validation_product["binaryByteIdenticalToFrozen"],
        "safePreciseValidationMetallib": (
            "-fno-fast-math" in build["compileCommand"]
            and "-ffp-contract=off" in build["compileCommand"]
        ),
        "witnessMacroIsValidationOnly":
            WITNESS_MACRO in build["mutationMacros"],
        "allDiagnosticRunsSucceeded": all(
            row["returnCode"] == 0 for row in capture_runs
        ) and len(capture_runs) >= 2,
        "allDiagnosticRunsUsedExplicitTerminalExemption": all(
            row["diagnosticExemptionObserved"] for row in capture_runs
        ) and len(capture_runs) >= 2,
        "allCollisionOutputsExist": all(
            (
                bool(row.get("collisionSHA256"))
                if capture_is_archived
                else row.get("collisionExists") is True
            )
            for row in capture_runs
        ) and len(capture_runs) >= 2,
        "archivedWitnessCaptureIsHashBoundOrCurrent": (
            (
                witness_capture.get("sha256")
                == args.expected_captured_witness_sha256.lower()
            )
            if capture_is_archived
            else witness_capture["currentRendererExecutedForWitnessCapture"]
            is True
        ),
        "witnessesRepeatExactly": all(
            canonical_sha256(payload)
            == canonical_sha256(witness_payloads[0])
            for payload in witness_payloads[1:]
        ),
        "witnessPixelsMatchFrozenFailureLedger":
            witness_pixels == base_pixels and len(witnesses) > 0,
        "selectorExecutesCurrentDeclaredDecision": all(
            int(row["selection"][2])
            == dense_module.SELECTOR_EXECUTION_MARKER
            and (
                (
                    int(row["selection"][0])
                    == DENSE_CANONICAL_REASON
                    and int(row["selection"][3]) == 0
                )
                or (
                    int(row["selection"][0]) == 0
                    and int(row["selection"][1]) == 2
                    and int(row["selection"][3]) == 1
                )
            )
            for row in selector_rows
        ),
        "bothBLAndKSDiagnosticsEvaluated": all(
            all(
                math.isfinite(float(value))
                for value in row["methodNull"]
            )
            and (
                float(row["methodNull"][1]) != 0.0
                or float(row["methodNull"][3]) != 0.0
            )
            for row in selector_rows
        ),
        "exactLaunchCarterDecisionMatchesDeclaredGates": all(
            row["carterSeparatedExactLaunchInvariant"]["methodID"] == 2
            and (
                (
                    row["carterSeparatedExactLaunchInvariant"][
                        "productionSelected"
                    ]
                    and row["carterSeparatedExactLaunchInvariant"][
                        "stateCandidateValid"
                    ]
                    and row["carterSeparatedExactLaunchInvariant"][
                        "localStateValid"
                    ]
                    and float(
                        row["carterSeparatedExactLaunchInvariant"][
                            "metalScaledNull"
                        ]["BL"]
                    ) <= args.null_tolerance
                    and float(
                        row["carterSeparatedExactLaunchInvariant"][
                            "metalScaledNull"
                        ]["KS"]
                    ) <= args.null_tolerance
                )
                or (
                    not row["carterSeparatedExactLaunchInvariant"][
                        "productionSelected"
                    ]
                    and (
                        row["launchInvariantCompatibility"][
                            "fractionalDP5DenseState"
                        ]["relativeQDrift"]
                        > row["carterSeparatedExactLaunchInvariant"][
                            "diagnostics"
                        ]["invariantRelativeAllowance"]
                        or not row["launchInvariantCompatibility"][
                            "fractionalDP5DenseState"
                        ]["launchPolarDomainAdmissible"]
                        or row["carterSeparatedExactLaunchInvariant"][
                            "diagnostics"
                        ]["radialPotentialRelativeDrift"]
                        > row["carterSeparatedExactLaunchInvariant"][
                            "diagnostics"
                        ]["invariantRelativeAllowance"]
                        or row["carterSeparatedExactLaunchInvariant"][
                            "diagnostics"
                        ]["relativeMomentumCorrection"]
                        > row["carterSeparatedExactLaunchInvariant"][
                            "diagnostics"
                        ]["correctionRelativeAllowance"]
                    )
                )
            )
            for row in replay
        ),
        "binary64RecontractionsFinite": all(
            math.isfinite(
                float(method["binary64Recontraction"][coordinate])
            )
            for row in replay
            for method in row["methods"].values()
            for coordinate in ("blScaled", "ksScaled")
        ),
        "sourceSnapshotMatchedRepository":
            snapshot_manifest["contentMatchesRepositoryAtSnapshot"],
        "sourceStableThroughDiagnostic": (
            source_after["aggregateSha256"]
            == snapshot_manifest["repository"]["aggregateSha256"]
            and sha256_file(compose_source)
            == snapshot_manifest["composeOnly"]["repositorySHA256"]
            and compose_source.read_bytes() == snapshot_compose.read_bytes()
        ),
        "scientificPromotionIsFalse": True,
    }
    passed = all(checks.values())
    maxima = {
        "metalHermiteBL": max(
            float(row["methods"]["hermite"]["metalScaledNull"]["BL"])
            for row in replay
        ),
        "metalHermiteKS": max(
            float(row["methods"]["hermite"]["metalScaledNull"]["KS"])
            for row in replay
        ),
        "metalDirectBL": max(
            float(row["methods"]["fractionalDP5"]["metalScaledNull"]["BL"])
            for row in replay
        ),
        "metalDirectKS": max(
            float(row["methods"]["fractionalDP5"]["metalScaledNull"]["KS"])
            for row in replay
        ),
        "binary64HermiteBL": max(
            float(row["methods"]["hermite"]["binary64Recontraction"]["blScaled"])
            for row in replay
        ),
        "binary64HermiteKS": max(
            float(row["methods"]["hermite"]["binary64Recontraction"]["ksScaled"])
            for row in replay
        ),
        "binary64DirectBL": max(
            float(
                row["methods"]["fractionalDP5"]
                ["binary64Recontraction"]["blScaled"]
            )
            for row in replay
        ),
        "binary64DirectKS": max(
            float(
                row["methods"]["fractionalDP5"]
                ["binary64Recontraction"]["ksScaled"]
            )
            for row in replay
        ),
        "launchCarterRelativeDriftAtState0": max(
            float(
                row["launchInvariantCompatibility"]["state0"][
                    "relativeQDrift"
                ]
            )
            for row in replay
        ),
        "launchCarterRelativeDriftAtDirectDenseState": max(
            float(
                row["launchInvariantCompatibility"][
                    "fractionalDP5DenseState"
                ]["relativeQDrift"]
            )
            for row in replay
        ),
        "minimumLaunchCarterPolarPotentialAtDirectDenseState": min(
            float(
                row["launchInvariantCompatibility"][
                    "fractionalDP5DenseState"
                ]["polarPotentialFromLaunchQ"]
            )
            for row in replay
        ),
        "capturedEndpointVsBinary64Abs": {
            component: max(
                float(
                    row["endpointBinary64"]
                    ["absoluteDifferenceFromCapturedBinary32"][component]
                )
                for row in replay
            )
            for component in ("r", "theta", "pr", "ptheta")
        },
    }
    report = {
        "schema": "blackhole-rt-covariant-reason7-replay-v3",
        "generatedAtUTC": utc_now(),
        "status": (
            "PASS-SCOPED-REASON7-DIAGNOSTIC"
            if passed else "FAIL-REASON7-DIAGNOSTIC"
        ),
        "passed": passed,
        "scientificPromotion": False,
        "claim": (
            "hash-bound exact production reason-7 parent-state capture plus "
            "current-source same-selector Metal replay using the captured "
            "launch Carter invariant, plus binary64 conditioning diagnostics "
            "only"
        ),
        "forbiddenInference": (
            "this report does not authorize a tolerance relaxation, momentum "
            "projection, BL-only gate removal, KS production cutover, or "
            "scientific promotion"
        ),
        "baseReport": {
            "path": str(args.base_report.resolve()),
            "sha256": sha256_file(args.base_report.resolve()),
            "status": base_report.get("status"),
            "case": args.base_case or "projectProductionProbe.runs[0]",
            "productBinary": str(frozen_binary),
            "productBinarySHA256": sha256_file(frozen_binary),
        },
        "thresholdsUnchanged": {
            "localScaledNullMaximum": args.null_tolerance,
            "fractionalDP5EmbeddedErrorMaximum": args.embedded_tolerance,
        },
        "metricInput": {
            "requestedSpinBinary64": requested_spin,
            "productionPackedSpinBinary32PromotedToBinary64": spin,
        },
        "sourceSnapshot": snapshot_manifest,
        "metalBuild": build,
        "fullProductMetalBuild": full_build,
        "runner": runner_info,
        "validationProduct": validation_product,
        "witnessCapture": witness_capture,
        "productionWitnessRuns": (
            runs if not capture_is_archived else []
        ),
        "denseDispatch": dense_dispatch,
        "selectorDispatch": selector_dispatch,
        "checks": checks,
        "maxima": maxima,
        "replayRows": replay,
    }
    report_path = out / "rt_covariant_reason7_replay.json"
    write_json(report_path, report)
    manifest = {
        "schema": "blackhole-rt-covariant-reason7-artifact-manifest-v1",
        "report": str(report_path),
        "reportSHA256": sha256_file(report_path),
        "artifacts": [
            {
                "path": str(path),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            for path in sorted(out.rglob("*"))
            if path.is_file()
            and path != report_path
            and "validation_product" not in path.parts
        ],
    }
    write_json(out / "artifact_manifest.json", manifest)
    if not args.quiet:
        print(json.dumps(
            {
                "status": report["status"],
                "report": str(report_path),
                "reportSHA256": sha256_file(report_path),
                "witnessPixels": witness_pixels,
                "maxima": maxima,
            },
            indent=2,
            sort_keys=True,
        ))
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (DiagnosticError, OSError, ValueError, KeyError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(2)
