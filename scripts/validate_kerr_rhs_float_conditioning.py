#!/usr/bin/env python3
"""Strict binary32 conditioning gate for the production Kerr BL metric RHS.

The CPU side uses an 80-digit Decimal trigonometric/reference implementation
and an operation-ordered binary32 emulator.  The hard GPU sub-gate compiles an
isolated wrapper around the actual ``gr_math.metal`` helpers with
``-fno-fast-math`` and reads all 1,365 corpus rows back from Apple Metal.

This is a scoped inverse-metric/RHS arithmetic gate.  It deliberately records
the production finite-cone polar reflection as an unresolved blocker and never
claims broad geodesic promotion.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import argparse
import cmath
from decimal import Decimal, localcontext
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_SCRIPT = Path(__file__).resolve()
GR_MATH = ROOT / "Blackhole" / "Metal" / "gr_math.metal"
VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
DEFAULT_OUT = Path("/private/tmp/bh_kerr_rhs_float_conditioning")

F32_MIN_NORMAL = 2.0**-126
F32_MIN_SUBNORMAL = 2.0**-149
CPU_NORMAL_REL_TOL = 5.0e-6
METAL_NORMAL_REL_TOL = 1.0e-5
METAL_PRE_POLICY_NORMAL_REL_TOL = 1.0e-5
CPU_SUBNORMAL_ABS_TOL = 8.0 * F32_MIN_SUBNORMAL
# Apple Metal may flush a binary32 subnormal result to signed zero even with
# fast math disabled.  Bound that documented representation effect by one
# minimum-normal quantum; normal outputs retain the independent relative gate.
METAL_SUBNORMAL_ABS_TOL = F32_MIN_NORMAL
DELTA_REL_TOL = 2.0e-6
COMPLEX_STEP_REL_TOL = 1.0e-7

PRE_POLICY_EVIDENCE_PATH = Path(
    "/private/tmp/bh_kerr_rhs_float_conditioning_20260720_v2/"
    "kerr_rhs_float_conditioning.json"
)
PRE_POLICY_EVIDENCE_SHA256 = (
    "c24803d8656bee6dc77c1a4ab17ffc2f7c38dd141fa565f0fe1ed6dd1e913c02"
)

# Machine-readable statement of the only Metal-specific exception in this
# gate.  Metal normal results remain subject to the original 1e-5 relative
# tolerance; this policy only classifies expected binary32 subnormals.
METAL_SUBNORMAL_POLICY = {
    "specificationTitle": "Metal Shading Language Specification",
    "specificationDate": "2026-06-04",
    "officialSource": {
        "url": (
            "https://developer.apple.com/metal/"
            "Metal-Shading-Language-Specification.pdf"
        ),
        "observedPdfSha256": (
            "41538b30d2f1140a5b2a0c84ce0a9f7b67bf0c707e224cfea0bfe5a44aa26cf5"
        ),
    },
    "sections": [
        {"section": "8.1", "pdfPages": [368]},
        {"section": "8.5", "pdfPages": [375, 376]},
    ],
    "permittedBehavior": (
        "Float denormals and float results may flush to zero even when "
        "fast math is disabled."
    ),
    "fastMathDisabledStillPermitsFlushToZero": True,
    "threshold": {
        "name": "FLT_MIN_NORMAL",
        "binary32Value": F32_MIN_NORMAL,
        "comparison": "abs(decimal80 reference) < FLT_MIN_NORMAL",
        "absoluteErrorTolerance": METAL_SUBNORMAL_ABS_TOL,
    },
    "normalComparison": {
        "relativeTolerance": METAL_NORMAL_REL_TOL,
        "prePolicyRelativeTolerance": METAL_PRE_POLICY_NORMAL_REL_TOL,
        "normalToleranceUnchanged": (
            METAL_NORMAL_REL_TOL == METAL_PRE_POLICY_NORMAL_REL_TOL
        ),
    },
    "prePolicyEvidence": {
        "status": "FAIL-SCOPED",
        "artifact": str(PRE_POLICY_EVIDENCE_PATH),
        "declaredSha256": PRE_POLICY_EVIDENCE_SHA256,
        "failureMode": (
            "Apple Metal returned zero for a true subnormal dtheta_gtphi; "
            "all normal outputs remained within the unchanged relative gate."
        ),
    },
}

NAMES = (
    "gtt", "gtphi", "gphiphi", "grr", "gthetatheta",
    "dr_gtt", "dr_gtphi", "dr_gphiphi", "dr_grr", "dr_gthetatheta",
    "dtheta_gtt", "dtheta_gtphi", "dtheta_gphiphi",
    "dtheta_grr", "dtheta_gthetatheta", "delta",
)

SPINS = (-0.999, -0.9, -0.5, 0.0, 0.5, 0.9, 0.999)
THETAS = (
    1.0e-5, 3.0e-5, 1.0e-4, 1.0e-3, 1.0e-2, 0.1, 0.5,
    math.pi / 4.0, math.pi / 2.0, math.pi - 0.5,
    math.pi - 1.0e-2, math.pi - 1.0e-4, math.pi - 1.0e-5,
)
FIXED_RADII = (2.05, 2.5, 3.0, 6.0, 10.0, 100.0, 1.0e3,
               1.0e4, 1.0e5, 1.0e6, 1.0e7)

PI80 = Decimal(
    "3.141592653589793238462643383279502884197169399375105820974944592307816406286"
)


class ValidationBlocked(RuntimeError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def metal_subnormal_policy_report() -> dict[str, Any]:
    """Return policy metadata plus an integrity check of preserved v2 evidence."""
    policy = json.loads(json.dumps(METAL_SUBNORMAL_POLICY))
    evidence = policy["prePolicyEvidence"]
    present = PRE_POLICY_EVIDENCE_PATH.is_file()
    observed = sha256(PRE_POLICY_EVIDENCE_PATH) if present else None
    evidence["preservedArtifactPresent"] = present
    evidence["observedSha256"] = observed
    evidence["preservedArtifactMatchesDeclaredSha256"] = (
        observed == PRE_POLICY_EVIDENCE_SHA256
    )
    return policy


def f32(value: float) -> float:
    try:
        return struct.unpack("<f", struct.pack("<f", float(value)))[0]
    except OverflowError:
        return math.copysign(math.inf, float(value))


def fadd(x: float, y: float) -> float:
    return f32(f32(x) + f32(y))


def fsub(x: float, y: float) -> float:
    return f32(f32(x) - f32(y))


def fmul(x: float, y: float) -> float:
    return f32(f32(x) * f32(y))


def fdiv(x: float, y: float) -> float:
    return f32(f32(x) / f32(y))


def fma32(x: float, y: float, z: float) -> float:
    # A binary32 product plus add has fewer significant bits than binary64 can
    # represent exactly, so one binary64 expression followed by f32 rounding
    # emulates one correctly rounded binary32 FMA for this finite corpus.
    return f32(float(f32(x)) * float(f32(y)) + float(f32(z)))


def compensated_product_sum(x: float, y: float, u: float, v: float) -> float:
    p = fmul(x, y)
    p_error = fma32(x, y, -p)
    q = fmul(u, v)
    q_error = fma32(u, v, -q)
    total = fadd(p, q)
    q_virtual = fsub(total, p)
    sum_error = fadd(fsub(p, fsub(total, q_virtual)), fsub(q, q_virtual))
    return fadd(total, fadd(fadd(p_error, q_error), sum_error))


def corpus() -> list[tuple[float, float, float]]:
    rows: list[tuple[float, float, float]] = []
    for spin in SPINS:
        horizon = 1.0 + math.sqrt(max(0.0, 1.0 - spin * spin))
        radii = tuple(horizon * (1.0 + eps) for eps in
                      (1.0e-5, 1.0e-4, 1.0e-3, 1.0e-2)) + FIXED_RADII
        for radius in radii:
            if radius <= horizon:
                raise AssertionError("corpus radius is not outside r_+")
            for theta in THETAS:
                rows.append((f32(radius), f32(theta), f32(spin)))
    if len(rows) != 1365:
        raise AssertionError(f"conditioning corpus has {len(rows)} rows, expected 1365")
    return rows


_DECIMAL_TRIG: dict[float, tuple[Decimal, Decimal]] = {}


def decimal_sin_cos(theta: float) -> tuple[Decimal, Decimal]:
    cached = _DECIMAL_TRIG.get(theta)
    if cached is not None:
        return cached
    with localcontext() as ctx:
        ctx.prec = 86
        x = Decimal.from_float(theta)
        while x < 0:
            x += 2 * PI80
        while x > 2 * PI80:
            x -= 2 * PI80
        x2 = x * x
        sin_term = x
        sin_sum = x
        cos_term = Decimal(1)
        cos_sum = Decimal(1)
        threshold = Decimal("1e-82")
        for n in range(1, 180):
            sin_term *= -x2 / Decimal((2 * n) * (2 * n + 1))
            cos_term *= -x2 / Decimal((2 * n - 1) * (2 * n))
            sin_sum += sin_term
            cos_sum += cos_term
            if abs(sin_term) < threshold and abs(cos_term) < threshold:
                result = (+sin_sum, +cos_sum)
                _DECIMAL_TRIG[theta] = result
                return result
    raise RuntimeError("Decimal sine/cosine series did not converge")


def decimal_reference(radius: float, theta: float, spin: float) -> list[float]:
    with localcontext() as ctx:
        ctx.prec = 80
        r = Decimal.from_float(radius)
        a = Decimal.from_float(spin)
        s, c = decimal_sin_cos(theta)
        two = Decimal(2)
        a2 = a * a
        r2 = r * r
        sin2 = s * s
        cos2 = c * c
        sc = s * c
        sigma = r2 + a2 * cos2
        delta = r2 - two * r + a2
        inv_sigma = Decimal(1) / sigma
        inv_delta = Decimal(1) / delta
        common = inv_sigma * inv_delta
        inv_sin2 = Decimal(1) / sin2
        radial_log_c = r * inv_sigma + (r - 1) * inv_delta
        theta_log_c = two * a2 * sc * inv_sigma
        rsq_plus_a2 = r2 + a2
        k = two * r * rsq_plus_a2 * common
        w = two * a * r * common
        gtt = -1 - k
        gtphi = -w
        gphiphi = (delta - a2 * sin2) * common * inv_sin2
        grr = delta * inv_sigma
        gthetatheta = inv_sigma
        inv_sigma2 = inv_sigma * inv_sigma
        dr_gtt = -k * (1 / r + two * r / rsq_plus_a2 - two * radial_log_c)
        dr_gtphi = -w * (1 / r - two * radial_log_c)
        dr_gphiphi = (-two * r * inv_sigma2 * inv_sin2
                      + two * a2 * common * radial_log_c)
        radial_numerator_grr = r2 - a2 * (r * sin2 + cos2)
        dr_grr = two * radial_numerator_grr * inv_sigma2
        dr_gthetatheta = -two * r * inv_sigma2
        dtheta_gtt = -k * theta_log_c
        dtheta_gtphi = -w * theta_log_c
        phi_theta_bracket = ((sigma - a2 * sin2) * inv_sigma2
                             * inv_sin2 * inv_sin2
                             + a2 * a2 * inv_sigma * common)
        dtheta_gphiphi = -two * sc * phi_theta_bracket
        dtheta_grr = two * a2 * sc * inv_sigma * grr
        dtheta_gthetatheta = two * a2 * sc * inv_sigma2
        return [float(x) for x in (
            gtt, gtphi, gphiphi, grr, gthetatheta,
            dr_gtt, dr_gtphi, dr_gphiphi, dr_grr, dr_gthetatheta,
            dtheta_gtt, dtheta_gtphi, dtheta_gphiphi,
            dtheta_grr, dtheta_gthetatheta, delta,
        )]


def emulated_binary32(radius: float, theta: float, spin: float) -> list[float]:
    r = f32(radius)
    th = f32(theta)
    a = f32(spin)
    a2 = fmul(a, a)
    r2 = fmul(r, r)
    rsq_plus_a2 = fadd(r2, a2)
    sin_theta = f32(math.sin(th))
    cos_theta = f32(math.cos(th))
    sin2 = fmul(sin_theta, sin_theta)
    cos2 = fmul(cos_theta, cos_theta)
    sin_cos = fmul(sin_theta, cos_theta)
    sigma = fma32(a2, cos2, r2)
    delta = max(compensated_product_sum(r, fsub(r, 2.0), a, a), f32(1.0e-10))
    inv_sigma = fdiv(1.0, sigma)
    inv_delta = fdiv(1.0, delta)
    common = fmul(inv_sigma, inv_delta)
    inv_sin2 = fdiv(1.0, sin2)
    radial_log_c = fadd(fmul(r, inv_sigma), fmul(fsub(r, 1.0), inv_delta))
    theta_log_c = fmul(fmul(fmul(2.0, a2), sin_cos), inv_sigma)
    k = fmul(fmul(fmul(2.0, r), rsq_plus_a2), common)
    w = fmul(fmul(fmul(2.0, a), r), common)
    gtt = -fadd(1.0, k)
    gtphi = -w
    gphiphi = fmul(fmul(fsub(delta, fmul(a2, sin2)), common), inv_sin2)
    grr = fmul(delta, inv_sigma)
    gthetatheta = inv_sigma
    inv_sigma2 = fmul(inv_sigma, inv_sigma)
    dr_gtt = -fmul(k, fadd(fadd(fdiv(1.0, r), fdiv(fmul(2.0, r), rsq_plus_a2)),
                            -fmul(2.0, radial_log_c)))
    dr_gtphi = -fmul(w, fadd(fdiv(1.0, r), -fmul(2.0, radial_log_c)))
    dr_gphiphi = fadd(-fmul(fmul(fmul(2.0, r), inv_sigma2), inv_sin2),
                       fmul(fmul(fmul(2.0, a2), common), radial_log_c))
    a_sin = fmul(a, sin_theta)
    radial_numerator_grr = compensated_product_sum(
        r, fsub(r, fmul(a_sin, a_sin)), -a, fmul(a, cos2)
    )
    dr_grr = fmul(fmul(2.0, radial_numerator_grr), inv_sigma2)
    dr_gthetatheta = -fmul(fmul(2.0, r), inv_sigma2)
    dtheta_gtt = -fmul(k, theta_log_c)
    dtheta_gtphi = -fmul(w, theta_log_c)
    phi_theta_bracket = fadd(
        fmul(fmul(fmul(fsub(sigma, fmul(a2, sin2)), inv_sigma2), inv_sin2), inv_sin2),
        fmul(fmul(fmul(fmul(a2, a2), inv_sigma), common), 1.0),
    )
    dtheta_gphiphi = -fmul(fmul(2.0, sin_cos), phi_theta_bracket)
    dtheta_grr = fmul(fmul(fmul(fmul(2.0, a2), sin_cos), inv_sigma), grr)
    dtheta_gthetatheta = fmul(fmul(fmul(2.0, a2), sin_cos), inv_sigma2)
    return [
        gtt, gtphi, gphiphi, grr, gthetatheta,
        dr_gtt, dr_gtphi, dr_gphiphi, dr_grr, dr_gthetatheta,
        dtheta_gtt, dtheta_gtphi, dtheta_gphiphi,
        dtheta_grr, dtheta_gthetatheta, delta,
    ]


def canonical_complex_metric(r: complex, theta: complex, a: float) -> list[complex]:
    s = cmath.sin(theta)
    c = cmath.cos(theta)
    a2 = a * a
    sigma = r * r + a2 * c * c
    delta = r * r - 2.0 * r + a2
    rsq_plus_a2 = r * r + a2
    big_a = rsq_plus_a2 * rsq_plus_a2 - a2 * delta * s * s
    return [
        -big_a / (sigma * delta),
        -2.0 * a * r / (sigma * delta),
        (delta - a2 * s * s) / (sigma * delta * s * s),
        delta / sigma,
        1.0 / sigma,
    ]


def complex_step_values(radius: float, theta: float, spin: float) -> list[float]:
    h = 1.0e-20
    base = canonical_complex_metric(radius, theta, spin)
    radial = canonical_complex_metric(radius + 1j * h, theta, spin)
    polar = canonical_complex_metric(radius, theta + 1j * h, spin)
    return ([x.real for x in base]
            + [x.imag / h for x in radial]
            + [x.imag / h for x in polar])


def compare_rows(rows: list[tuple[float, float, float]],
                 actual_rows: Iterable[list[float]],
                 references: list[list[float]],
                 normal_rel_tol: float,
                 subnormal_abs_tol: float) -> dict[str, Any]:
    summaries: dict[str, dict[str, Any]] = {
        name: {"finiteCount": 0, "normalCount": 0, "maxNormalRelativeError": 0.0,
               "maxSubnormalAbsoluteError": 0.0, "maxAbsoluteError": 0.0,
               "worst": None}
        for name in NAMES
    }
    actual_list = list(actual_rows)
    if len(actual_list) != len(rows):
        raise ValueError("actual/reference corpus length mismatch")
    for row_index, ((radius, theta, spin), actual, reference) in enumerate(
        zip(rows, actual_list, references)
    ):
        if len(actual) != len(NAMES):
            raise ValueError("conditioning output row has the wrong width")
        for index, name in enumerate(NAMES):
            got = actual[index]
            expected = reference[index]
            summary = summaries[name]
            finite = math.isfinite(got)
            if finite:
                summary["finiteCount"] += 1
            absolute = abs(got - expected) if finite else math.inf
            summary["maxAbsoluteError"] = max(summary["maxAbsoluteError"], absolute)
            if abs(expected) >= F32_MIN_NORMAL:
                relative = absolute / abs(expected)
                summary["normalCount"] += 1
                score = relative
                if relative > summary["maxNormalRelativeError"]:
                    summary["maxNormalRelativeError"] = relative
            else:
                relative = None
                score = absolute / subnormal_abs_tol
                summary["maxSubnormalAbsoluteError"] = max(
                    summary["maxSubnormalAbsoluteError"], absolute
                )
            worst = summary["worst"]
            if worst is None or score > worst["score"]:
                summary["worst"] = {
                    "score": score, "row": row_index, "r": radius,
                    "theta": theta, "spin": spin, "actual": got,
                    "reference": expected, "absoluteError": absolute,
                    "relativeError": relative,
                }
    passed = True
    for name, summary in summaries.items():
        if summary["finiteCount"] != len(rows):
            passed = False
        if summary["maxNormalRelativeError"] > normal_rel_tol:
            passed = False
        if summary["maxSubnormalAbsoluteError"] > subnormal_abs_tol:
            passed = False
        if name == "delta" and summary["maxNormalRelativeError"] > DELTA_REL_TOL:
            passed = False
    return {
        "rowCount": len(rows),
        "normalRelativeTolerance": normal_rel_tol,
        "subnormalAbsoluteTolerance": subnormal_abs_tol,
        "deltaRelativeTolerance": DELTA_REL_TOL,
        "components": summaries,
        "passed": passed,
    }


METAL_WRAPPER = r'''#include <metal_stdlib>
using namespace metal;
#ifndef M_PI
#define M_PI 3.14159265358979323846f
#endif
#define BH_INCLUDE_GR_MATH 1
#include "gr_math.metal"

struct ConditioningInput { float4 values; };
struct ConditioningOutput { float4 a; float4 b; float4 c; float4 d; };

kernel void kerrConditioningReadback(
    device const ConditioningInput* inputs [[buffer(0)]],
    device ConditioningOutput* outputs [[buffer(1)]],
    uint gid [[thread_position_in_grid]]) {
    float4 x = inputs[gid].values;
    KerrInvMetricPrimitives p = kerr_inv_metric_primitives(x.x, x.y, x.z);
    KerrInvMetric g = kerr_inv_metric_from_primitives(p);
    KerrInvMetricDerivatives q = kerr_inv_metric_derivatives_from_primitives(p, g);
    ConditioningOutput out;
    out.a = float4(g.gtt, g.gtphi, g.gphiphi, g.grr);
    out.b = float4(g.gthetatheta, q.drGtt, q.drGtphi, q.drGphiphi);
    out.c = float4(q.drGrr, q.drGthetatheta, q.dthetaGtt, q.dthetaGtphi);
    out.d = float4(q.dthetaGphiphi, q.dthetaGrr,
                   q.dthetaGthetatheta, p.delta);
    outputs[gid] = out;
}
'''

SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ text: String) -> Never {
    FileHandle.standardError.write(Data((text + "\n").utf8)); exit(2)
}
guard CommandLine.arguments.count == 5 else {
    die("usage: runner METALLIB INPUT OUTPUT COUNT")
}
guard let count = Int(CommandLine.arguments[4]), count > 0 else { die("bad count") }
guard let device = MTLCreateSystemDefaultDevice() else { die("Metal unavailable") }
do {
    let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
    let constants = MTLFunctionConstantValues()
    var metric: Int32 = 1; var zero: UInt32 = 0
    constants.setConstantValue(&metric, type: .int, index: 0)
    for index in 1...5 { constants.setConstantValue(&zero, type: .uint, index: index) }
    let function = try library.makeFunction(name: "kerrConditioningReadback", constantValues: constants)
    let pipeline = try device.makeComputePipelineState(function: function)
    let input = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
    guard input.count == count * 16 else { die("input size mismatch") }
    guard let inputBuffer = device.makeBuffer(bytes: [UInt8](input), length: input.count),
          let outputBuffer = device.makeBuffer(length: count * 64, options: .storageModeShared),
          let queue = device.makeCommandQueue(), let command = queue.makeCommandBuffer(),
          let encoder = command.makeComputeCommandEncoder() else { die("Metal allocation failed") }
    memset(outputBuffer.contents(), 0, count * 64)
    encoder.setComputePipelineState(pipeline)
    encoder.setBuffer(inputBuffer, offset: 0, index: 0)
    encoder.setBuffer(outputBuffer, offset: 0, index: 1)
    encoder.dispatchThreads(MTLSize(width: count, height: 1, depth: 1),
        threadsPerThreadgroup: MTLSize(width: min(count, pipeline.maxTotalThreadsPerThreadgroup), height: 1, depth: 1))
    encoder.endEncoding(); command.commit(); command.waitUntilCompleted()
    guard command.status == .completed else { die("Metal command failed: \(String(describing: command.error))") }
    try Data(bytes: outputBuffer.contents(), count: count * 64)
        .write(to: URL(fileURLWithPath: CommandLine.arguments[3]))
} catch { die("runner failed: \(error)") }
'''


def run(command: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(command, cwd=cwd, text=True, capture_output=True)
    if completed.returncode != 0:
        raise ValidationBlocked(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def metal_readback(rows: list[tuple[float, float, float]], out_dir: Path) -> dict[str, Any]:
    if sys.platform != "darwin":
        raise ValidationBlocked("compiled Metal readback requires macOS")
    if shutil.which("xcrun") is None:
        raise ValidationBlocked("xcrun is unavailable")
    wrapper = out_dir / "kerr_conditioning_readback.metal"
    air = out_dir / "kerr_conditioning_readback.air"
    metallib = out_dir / "kerr_conditioning_readback.metallib"
    swift = out_dir / "kerr_conditioning_runner.swift"
    runner = out_dir / "kerr_conditioning_runner"
    input_path = out_dir / "kerr_conditioning_input.bin"
    output_path = out_dir / "kerr_conditioning_output.bin"
    wrapper.write_text(METAL_WRAPPER, encoding="utf-8")
    swift.write_text(SWIFT_RUNNER, encoding="utf-8")
    with input_path.open("wb") as handle:
        for radius, theta, spin in rows:
            handle.write(struct.pack("<4f", radius, theta, spin, 0.0))
    metal_command = [
        "xcrun", "-sdk", "macosx", "metal", "-c", "-fno-fast-math",
        "-I", str(GR_MATH.parent), str(wrapper), "-o", str(air),
    ]
    metallib_command = ["xcrun", "-sdk", "macosx", "metallib", str(air),
                        "-o", str(metallib)]
    swift_command = ["xcrun", "swiftc", "-O", str(swift), "-framework", "Foundation",
                     "-framework", "Metal", "-o", str(runner)]
    run(metal_command)
    run(metallib_command)
    run(swift_command)
    run([str(runner), str(metallib), str(input_path), str(output_path), str(len(rows))])
    payload = output_path.read_bytes()
    if len(payload) != len(rows) * 64:
        raise ValidationBlocked("compiled Metal readback byte count mismatch")
    values = struct.iter_unpack("<16f", payload)
    actual = [list(row) for row in values]
    return {
        "actual": actual,
        "commands": [metal_command, metallib_command, swift_command,
                     [str(runner), str(metallib), str(input_path), str(output_path), str(len(rows))]],
        "artifacts": {
            "wrapper": str(wrapper), "wrapperSha256": sha256(wrapper),
            "air": str(air), "airSha256": sha256(air),
            "metallib": str(metallib), "metallibSha256": sha256(metallib),
            "runner": str(runner), "runnerSha256": sha256(runner),
            "input": str(input_path), "inputSha256": sha256(input_path),
            "output": str(output_path), "outputSha256": sha256(output_path),
        },
        "metalVersion": run(["xcrun", "-sdk", "macosx", "metal", "--version"]).stdout.strip(),
        "swiftVersion": run(["xcrun", "swiftc", "--version"]).stdout.strip(),
        "deviceExecutionRequired": True,
        "fastMathDisabled": True,
    }


def source_contract() -> dict[str, Any]:
    gr = GR_MATH.read_text(encoding="utf-8")
    volume = read_source(VOLUME_RT)
    checks = {
        "compensatedProductSumPresent": "kerr_compensated_product_sum" in gr,
        "sharedPrimitivesPresent": "kerr_inv_metric_primitives" in gr,
        "sharedDerivativesPresent": "kerr_inv_metric_derivatives_from_primitives" in gr,
        "legacyD2Removed": "float D2" not in gr,
        "legacyDenPhi2Removed": "denPhi2" not in gr,
        "rhsConsumesSharedDerivatives": "KerrInvMetricDerivatives dg" in gr,
        "independentInverseSin2FloorRemoved": "max(sth * sth, 1e-10)" not in gr,
    }
    finite_cone_count = volume.count("float thetaMin = 1e-4;")
    pole_blocker = {
        "resolved": False,
        "finiteConeReflectionCount": finite_cone_count,
        "description": (
            "Production Kerr paths still clamp accepted states to theta=1e-4 and flip "
            "p_theta, which is a reflecting finite cone rather than a regular polar chart."
        ),
        "requiredResolution": (
            "Split axis-crossing events with the canonical theta/phi/p_theta reflection "
            "including RK stages, or move the crossing to a regular Cartesian/Kerr-Schild chart."
        ),
    }
    return {"checks": checks, "passed": all(checks.values()), "poleChartBlocker": pole_blocker}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = corpus()
    references = [decimal_reference(*row) for row in rows]
    emulated = [emulated_binary32(*row) for row in rows]
    cpu = compare_rows(
        rows, emulated, references, CPU_NORMAL_REL_TOL, CPU_SUBNORMAL_ABS_TOL
    )

    complex_max = 0.0
    complex_worst: dict[str, Any] | None = None
    for row_index, row in enumerate(rows):
        values = complex_step_values(*row)
        reference = references[row_index]
        for index, got in enumerate(values):
            expected = reference[index]
            if abs(expected) < 1.0e-30:
                continue
            relative = abs(got - expected) / abs(expected)
            if relative > complex_max:
                complex_max = relative
                complex_worst = {"row": row_index, "component": NAMES[index],
                                 "r": row[0], "theta": row[1], "spin": row[2],
                                 "actual": got, "reference": expected,
                                 "relativeError": relative}
    complex_gate = {"maxRelativeError": complex_max,
                    "tolerance": COMPLEX_STEP_REL_TOL,
                    "worst": complex_worst,
                    "passed": complex_max <= COMPLEX_STEP_REL_TOL}
    source = source_contract()

    try:
        metal = metal_readback(rows, out_dir)
        metal_comparison = compare_rows(
            rows, metal.pop("actual"), references, METAL_NORMAL_REL_TOL,
            METAL_SUBNORMAL_ABS_TOL,
        )
        metal["comparison"] = metal_comparison
        metal["passed"] = metal_comparison["passed"]
        blocked = None
    except ValidationBlocked as exc:
        metal = {"passed": False, "deviceExecutionRequired": True}
        blocked = str(exc)

    metal_subnormal_policy = metal_subnormal_policy_report()
    normal_tolerance_unchanged = metal_subnormal_policy["normalComparison"][
        "normalToleranceUnchanged"
    ]
    pre_policy_evidence_preserved = metal_subnormal_policy["prePolicyEvidence"][
        "preservedArtifactMatchesDeclaredSha256"
    ]
    scoped_passed = (source["passed"] and cpu["passed"] and complex_gate["passed"]
                     and metal["passed"] and blocked is None
                     and normal_tolerance_unchanged
                     and pre_policy_evidence_preserved)
    report = {
        "schema": "kerr_rhs_float_conditioning_v1",
        "status": "PASS-SCOPED" if scoped_passed else ("BLOCKED" if blocked else "FAIL-SCOPED"),
        "scope": (
            "Kerr BL inverse metric and analytic r/theta derivatives in binary32, "
            "including actual MTL_FAST_MATH=NO Apple Metal readback."
        ),
        "corpus": {"rowCount": len(rows), "spins": SPINS, "thetas": THETAS,
                   "fixedRadii": FIXED_RADII,
                   "nearHorizonRelativeOffsets": (1e-5, 1e-4, 1e-3, 1e-2),
                   "maxRadiusM": 1.0e7},
        "source": {"grMath": str(GR_MATH), "grMathSha256": sha256(GR_MATH),
                   "volumeRT": str(VOLUME_RT), "volumeRTSha256": sha256(VOLUME_RT),
                   "volumeRTFragmentSha256": trace_fragment_hashes(VOLUME_RT),
                   **source},
        "validatorScript": {
            "path": str(VALIDATOR_SCRIPT),
            "sha256": sha256(VALIDATOR_SCRIPT),
        },
        "metalSubnormalPolicy": metal_subnormal_policy,
        "decimal80VsBinary32Emulation": cpu,
        "decimal80VsCanonicalComplexStep": complex_gate,
        "compiledMetalReadback": metal,
        "blockedReason": blocked,
        "scopedNumericalPassed": scoped_passed,
        "scientificPromotionPassed": False,
        "remainingBlockers": [source["poleChartBlocker"]["description"]],
    }
    report_path = out_dir / "kerr_rhs_float_conditioning.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Kerr RHS float conditioning: {report['status']}")
    print(f"report: {report_path}")
    if blocked:
        print(blocked, file=sys.stderr)
        return 2
    return 0 if scoped_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
