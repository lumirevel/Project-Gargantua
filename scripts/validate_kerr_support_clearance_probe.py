#!/usr/bin/env python3
"""Run an actual-Metal regression probe for Kerr thin-disk support clearance.

The probe builds a small, opt-in metallib from exact source slices containing
``trace_kerr_thin_crossing_outside_emission_support`` and its production Kerr
Hamiltonian dependencies.  It does not add a renderer dispatch path and does
not edit Metal sources.

This is a scoped implementation regression, not scientific promotion.  The
fixtures exercise the helper's algebra and fail-closed predicates in binary32;
they do not replace a long-trajectory external reference, per-step invariant
history, or a horizon-regular non-zero-spin integration.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from typing import Any


sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
GR_MATH = ROOT / "Blackhole/Metal/gr_math.metal"
VOLUME_RT = ROOT / "Blackhole/Metal/volume_rt.metal"
DEFAULT_OUT = Path("/private/tmp/bh_kerr_support_clearance_probe")
KERNEL = "kerrSupportClearanceProbeV1"
OUTPUT = struct.Struct("<4I8f")
OUTPUT_SIZE = OUTPUT.size
CASE_COUNT = 14


CASE_NAMES = [
    "a06_near_horizon_inside_isco_non_emitting_crossing",
    "negative_a06_near_horizon_inside_isco_non_emitting_crossing",
    "a06_outside_outer_emission_support",
    "a06_inner_support_boundary_bracket",
    "a06_outer_support_boundary_bracket",
    "a06_crossing_inside_emission_support",
    "a06_sampled_radial_turn",
    "a06_qr_near_zero",
    "a06_corrupted_midpoint_envelope",
    "a06_carter_drift",
    "a06_finite_null_corruption",
    "a06_radial_potential_no_turn_not_proven",
    "positive_a09_inside_isco_support_clearance",
    "a06_inner_support_clearance_ambiguity",
]


EXPECTED_HELPER = [1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 1, 0, 1, 0]
EXPECTED_CERTIFIED = [1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0]


RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 4 else {
    die("usage: runner METALLIB OUTPUT COUNT")
}
guard let count = Int(CommandLine.arguments[3]), count > 0 else {
    die("invalid count")
}
guard let device = MTLCreateSystemDefaultDevice() else { die("Metal unavailable") }
do {
    let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
    guard let function = library.makeFunction(name: "kerrSupportClearanceProbeV1") else {
        die("probe kernel missing")
    }
    let pipeline = try device.makeComputePipelineState(function: function)
    guard let output = device.makeBuffer(length: count * 48, options: .storageModeShared),
          let queue = device.makeCommandQueue(),
          let command = queue.makeCommandBuffer(),
          let encoder = command.makeComputeCommandEncoder() else {
        die("Metal allocation failed")
    }
    memset(output.contents(), 0, count * 48)
    encoder.setComputePipelineState(pipeline)
    encoder.setBuffer(output, offset: 0, index: 0)
    encoder.dispatchThreads(
        MTLSize(width: count, height: 1, depth: 1),
        threadsPerThreadgroup: MTLSize(
            width: min(count, pipeline.maxTotalThreadsPerThreadgroup),
            height: 1,
            depth: 1
        )
    )
    encoder.endEncoding()
    command.commit()
    command.waitUntilCompleted()
    guard command.status == .completed else {
        die("Metal command failed: \(String(describing: command.error))")
    }
    try Data(bytes: output.contents(), count: count * 48).write(
        to: URL(fileURLWithPath: CommandLine.arguments[2])
    )
    print("device=\(device.name)")
    print("outputStride=48 rows=\(count)")
} catch {
    die("runner failed: \(error)")
}
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--keep-build", action="store_true")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def text_sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def run(command: list[str], *, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    developer = Path("/Applications/Xcode.app/Contents/Developer")
    if developer.is_dir():
        environment["DEVELOPER_DIR"] = str(developer)
    completed = subprocess.run(
        command, cwd=cwd, env=environment, text=True, capture_output=True
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def extract_braced(source: str, marker: str) -> str:
    start = source.index(marker)
    brace = source.index("{", start)
    depth = 0
    for index in range(brace, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                end = index + 1
                while end < len(source) and source[end] in " \t":
                    end += 1
                if end < len(source) and source[end] == ";":
                    end += 1
                return source[start:end]
    raise ValueError(f"unterminated declaration: {marker}")


def production_slices() -> tuple[str, dict[str, Any]]:
    gr = GR_MATH.read_text(encoding="utf-8")
    volume = read_source(VOLUME_RT)
    declarations = [
        extract_braced(gr, "struct KerrState"),
        extract_braced(gr, "struct KerrRayConstants"),
        extract_braced(gr, "static inline float kerr_phase1_legacy_photon_lz_over_e"),
        extract_braced(gr, "static inline bool kerr_ray_constants_finite"),
        extract_braced(gr, "struct KerrDeriv"),
        extract_braced(gr, "struct KerrInvMetric"),
        extract_braced(gr, "static inline float kerr_compensated_product_sum"),
        extract_braced(gr, "struct KerrInvMetricPrimitives"),
        extract_braced(gr, "struct KerrInvMetricDerivatives"),
        extract_braced(gr, "static inline KerrInvMetricPrimitives kerr_inv_metric_primitives"),
        extract_braced(gr, "static inline KerrInvMetric kerr_inv_metric_from_primitives"),
        extract_braced(gr, "static inline KerrInvMetricDerivatives\nkerr_inv_metric_derivatives_from_primitives"),
        extract_braced(gr, "static inline KerrInvMetric kerr_inv_metric(float r"),
        extract_braced(gr, "static inline void kerr_rhs_hamiltonian"),
        extract_braced(volume, "static inline bool trace_kerr_state_finite(thread const KerrState& state) {"),
        extract_braced(volume, "static inline float trace_kerr_scaled_null_residual(\n    thread const KerrState& state,\n    float a,\n    KerrRayConstants rayConstants)\n{"),
        extract_braced(volume, "static inline float trace_kerr_carter_q(thread const KerrState& state,"),
        extract_braced(volume, "static inline bool trace_radial_rates_have_one_strict_sign"),
        extract_braced(volume, "static inline bool trace_kerr_radial_enclosure_monotone"),
        extract_braced(volume, "static inline bool trace_kerr_thin_crossing_outside_emission_support"),
    ]
    joined = "\n\n".join(declarations)
    helper_name = "trace_kerr_thin_crossing_outside_emission_support("
    helper_positions = [
        index for index in range(len(volume)) if volume.startswith(helper_name, index)
    ]
    call_site = (
        volume[max(0, helper_positions[-1] - 500):helper_positions[-1] + 500]
        if len(helper_positions) >= 2 else ""
    )
    hashes = {
        "grMathSha256": sha256(GR_MATH),
        "volumeRTSha256": sha256(VOLUME_RT),
        "volumeRTFragmentSha256": trace_fragment_hashes(VOLUME_RT),
        "exactProductionSlicesSha256": text_sha256(joined),
        "targetHelperSliceSha256": text_sha256(declarations[-1]),
        "productionCallSiteContextSha256": text_sha256(call_site),
        "radialMonotoneSliceSha256": text_sha256(declarations[-2]),
        "radialRateGateSliceSha256": text_sha256(declarations[-3]),
        "carterSliceSha256": text_sha256(declarations[-4]),
        "nullResidualSliceSha256": text_sha256(declarations[-5]),
        "kerrRHSSliceSha256": text_sha256(declarations[13]),
    }
    return joined, hashes


FIXTURE = r'''
struct ProbeOutputV1 {
    uint4 flags;      // helper, certified, expected helper, expected certified
    float4 residual; // max scaled null, Carter span, min |q^r|, radial span
    float4 params;   // a, r_min, r_max, support clearance
};

static inline KerrState fixture_state(float r, float theta, float phi,
                                      float a, KerrRayConstants c,
                                      float carterQ, float radialSign) {
    float s = sin(theta);
    float co = cos(theta);
    float polarTerm = co * co *
        (c.qPhi * c.qPhi / max(s * s, 1.0e-10) - a * a * c.qT * c.qT);
    float ptheta = sqrt(max(carterQ - polarTerm, 0.0));
    float delta = r * r - 2.0 * r + a * a;
    float radialA = (r * r + a * a) * c.qT + a * c.qPhi;
    float separation = carterQ +
        (c.qPhi + a * c.qT) * (c.qPhi + a * c.qT);
    float radialPotential = radialA * radialA - delta * separation;
    float pr = radialSign * sqrt(max(radialPotential, 0.0)) /
        max(delta, 1.0e-10);
    return {0.0, r, theta, phi, pr, ptheta};
}

kernel void kerrSupportClearanceProbeV1(
    device ProbeOutputV1* outputs [[buffer(0)]],
    uint gid [[thread_position_in_grid]]) {
    if (gid >= 14u) return;
    float a = 0.6;
    KerrRayConstants c = {1.0, -2.0, 1.0, 1.0};
    float carterQ = 1.0;
    float massLen = 1.0;
    float emitMin = 3.8290694;
    float emitMax = 20.0;
    float hUsed = 0.01;
    float tolerance = 1.0e-5;
    float r0 = 2.04, r1 = 1.98, r2 = 1.92;
    uint expectedHelper = 1u, expectedCertified = 1u;

    if (gid == 1u) {
        a = -0.6; c.qPhi = 2.0; emitMin = 7.850686;
    } else if (gid == 2u) {
        r0 = 25.10; r1 = 25.05; r2 = 25.00;
    } else if (gid == 3u) {
        r0 = 3.86; r1 = 3.82; r2 = 3.78;
        expectedHelper = 0u; expectedCertified = 0u;
    } else if (gid == 4u) {
        r0 = 20.02; r1 = 20.00; r2 = 19.98;
        expectedHelper = 0u; expectedCertified = 0u;
    } else if (gid == 5u) {
        r0 = 6.04; r1 = 6.00; r2 = 5.96;
        expectedHelper = 0u; expectedCertified = 0u;
    } else if (gid >= 6u && gid <= 11u) {
        expectedHelper = 0u; expectedCertified = 0u;
    } else if (gid == 12u) {
        a = 0.9; c.qPhi = -1.5; carterQ = 0.8;
        emitMin = 2.320883;
        r0 = 1.58; r1 = 1.56; r2 = 1.54;
    } else if (gid == 13u) {
        r0 = 3.82; r1 = 3.80; r2 = 3.78;
        expectedHelper = 0u; expectedCertified = 0u;
    }

    float thetaDelta = 0.006;
    KerrState left = fixture_state(r0, 0.5 * M_PI - thetaDelta, 0.00,
                                   a, c, carterQ, -1.0);
    KerrState middle = fixture_state(r1, 0.5 * M_PI, 0.02,
                                     a, c, carterQ, -1.0);
    KerrState right = fixture_state(r2, 0.5 * M_PI + thetaDelta, 0.04,
                                    a, c, carterQ, -1.0);

    if (gid == 6u) {
        middle.pr = -middle.pr;
    } else if (gid == 7u) {
        middle.pr = 0.0;
    } else if (gid == 8u) {
        middle.r = left.r + 1.0;
    } else if (gid == 9u) {
        middle.ptheta += 0.2;
    } else if (gid == 10u) {
        // Finite, sign-preserving corruption: the raw helper proves only the
        // conserved-potential enclosure and therefore retains its algebraic
        // answer. The explicit invariant-admission result must reject it.
        right.pr *= 1.8;
        expectedHelper = 1u;
    } else if (gid == 11u) {
        c.qPhi = -4.0;
        carterQ = 10.0;
        left = fixture_state(r0, 0.5 * M_PI - thetaDelta, 0.00,
                             a, c, carterQ, -1.0);
        middle = fixture_state(r1, 0.5 * M_PI, 0.02,
                               a, c, carterQ, -1.0);
        right = fixture_state(r2, 0.5 * M_PI + thetaDelta, 0.04,
                              a, c, carterQ, -1.0);
        // R<0 for these constants. Give the three synthetic states a common
        // nonzero radial sign so only the conserved-potential proof can veto.
        left.pr = -1.0; middle.pr = -1.0; right.pr = -1.0;
    }

    bool helper = trace_kerr_thin_crossing_outside_emission_support(
        left, middle, right, a, c, massLen, emitMin, emitMax,
        hUsed, tolerance);
    float nullLeft = trace_kerr_scaled_null_residual(left, a, c);
    float nullMiddle = trace_kerr_scaled_null_residual(middle, a, c);
    float nullRight = trace_kerr_scaled_null_residual(right, a, c);
    float maxNull = max(nullLeft, max(nullMiddle, nullRight));
    // This admission gate describes the invariant provenance required of a
    // synthetic fixture. It is intentionally reported separately from the
    // raw production helper result and is not claimed to be a renderer call.
    bool invariantAdmitted = isfinite(maxNull) && maxNull <= 5.0e-5;
    bool certified = invariantAdmitted && helper;

    float q0 = trace_kerr_carter_q(left, a, c);
    float q1 = trace_kerr_carter_q(middle, a, c);
    float q2 = trace_kerr_carter_q(right, a, c);
    float qSpan = max(q0, max(q1, q2)) - min(q0, min(q1, q2));
    KerrDeriv d0, d1, d2;
    float n0, n1, n2;
    kerr_rhs_hamiltonian(left, a, c, d0, n0);
    kerr_rhs_hamiltonian(middle, a, c, d1, n1);
    kerr_rhs_hamiltonian(right, a, c, d2, n2);
    float minAbsQR = min(abs(d0.r), min(abs(d1.r), abs(d2.r)));
    float rMin = min(left.r, min(middle.r, right.r));
    float rMax = max(left.r, max(middle.r, right.r));
    float clearance = max(8.0 * (rMax - rMin),
        128.0 * 1.1920928955078125e-7 * max(max(abs(emitMin), abs(emitMax)), 1.0));

    ProbeOutputV1 value;
    value.flags = uint4(helper ? 1u : 0u, certified ? 1u : 0u,
                        expectedHelper, expectedCertified);
    value.residual = float4(maxNull, qSpan, minAbsQR, rMax - rMin);
    value.params = float4(a, rMin, rMax, clearance);
    outputs[gid] = value;
}
'''


def generated_source(slices: str) -> str:
    return (
        "#include <metal_stdlib>\nusing namespace metal;\n"
        "#ifndef M_PI\n#define M_PI 3.14159265358979323846f\n#endif\n\n"
        + slices + "\n\n" + FIXTURE
    )


def mutate_source(source: str, mutation: str) -> str:
    if mutation == "remove_radial_rate_monotonicity":
        old = """if (!trace_kerr_radial_enclosure_monotone(
            left, middle, right, a, rayConstants)) return false;"""
        new = """if (false && !trace_kerr_radial_enclosure_monotone(
            left, middle, right, a, rayConstants)) return false;"""
    elif mutation == "remove_radial_potential_margin":
        old = "potentialAnchor <= derivativeBound * radialSpan + roundoffMargin"
        new = "false && potentialAnchor <= derivativeBound * radialSpan + roundoffMargin"
    elif mutation == "remove_support_clearance":
        old = "float supportClearance = max(8.0 * radialSpan,"
        new = "float supportClearance = 0.0 * max(8.0 * radialSpan,"
    else:
        raise ValueError(mutation)
    if source.count(old) != 1:
        raise RuntimeError(f"mutation anchor count for {mutation}: {source.count(old)}")
    return source.replace(old, new, 1)


def compile_metallib(source: str, build_dir: Path, label: str) -> dict[str, Any]:
    source_path = build_dir / f"{label}.metal"
    air_path = build_dir / f"{label}.air"
    library_path = build_dir / f"{label}.metallib"
    source_path.write_text(source, encoding="utf-8")
    metal = run([
        "xcrun", "-sdk", "macosx", "metal", "-std=metal3.1",
        "-fno-fast-math", "-c", str(source_path), "-o", str(air_path),
    ])
    link = run([
        "xcrun", "-sdk", "macosx", "metallib", str(air_path),
        "-o", str(library_path),
    ])
    return {
        "label": label,
        "source": str(source_path),
        "sourceSha256": sha256(source_path),
        "air": str(air_path),
        "airSha256": sha256(air_path),
        "metallib": str(library_path),
        "metallibSha256": sha256(library_path),
        "metalStdout": metal.stdout.strip(),
        "metalStderr": metal.stderr.strip(),
        "linkStdout": link.stdout.strip(),
        "linkStderr": link.stderr.strip(),
        "safePrecise": True,
    }


def build_runner(out_dir: Path) -> tuple[Path, dict[str, Any]]:
    source = out_dir / "runner.swift"
    binary = out_dir / "runner"
    source.write_text(RUNNER, encoding="utf-8")
    sdk = run(["xcrun", "--sdk", "macosx", "--show-sdk-path"]).stdout.strip()
    compiled = run([
        "xcrun", "swiftc", str(source), "-O", "-sdk", sdk,
        "-framework", "Metal", "-o", str(binary),
    ])
    return binary, {
        "source": str(source),
        "sourceSha256": sha256(source),
        "binary": str(binary),
        "binarySha256": sha256(binary),
        "sdk": sdk,
        "stdout": compiled.stdout.strip(),
        "stderr": compiled.stderr.strip(),
    }


def dispatch(runner: Path, metallib: Path, output: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    completed = run([str(runner), str(metallib), str(output), str(CASE_COUNT)])
    raw = output.read_bytes()
    if len(raw) != CASE_COUNT * OUTPUT_SIZE:
        raise RuntimeError(f"output byte size {len(raw)} != {CASE_COUNT * OUTPUT_SIZE}")
    rows: list[dict[str, Any]] = []
    for index in range(CASE_COUNT):
        values = OUTPUT.unpack_from(raw, index * OUTPUT_SIZE)
        flags = values[:4]
        floats = values[4:]
        rows.append({
            "id": index,
            "name": CASE_NAMES[index],
            "helper": bool(flags[0]),
            "certifiedWithFixtureInvariantAdmission": bool(flags[1]),
            "expectedHelper": bool(flags[2]),
            "expectedCertifiedWithFixtureInvariantAdmission": bool(flags[3]),
            "hostExpectedHelper": bool(EXPECTED_HELPER[index]),
            "hostExpectedCertifiedWithFixtureInvariantAdmission": bool(
                EXPECTED_CERTIFIED[index]
            ),
            "maxScaledNull": floats[0],
            "carterSpan": floats[1],
            "minimumAbsRadialRate": floats[2],
            "radialSpan": floats[3],
            "spin": floats[4],
            "rMin": floats[5],
            "rMax": floats[6],
            "supportClearance": floats[7],
        })
    return rows, {
        "output": str(output),
        "outputSha256": sha256(output),
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
    }


def main() -> int:
    args = parse_args()
    out_dir = args.out_dir.resolve()
    if not out_dir.is_relative_to(Path("/private/tmp").resolve()):
        raise RuntimeError("output directory must remain under /private/tmp")
    if out_dir.exists() and not args.keep_build:
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    build_dir = out_dir / "build"
    build_dir.mkdir(exist_ok=True)

    slices, source_hashes = production_slices()
    normal_source = generated_source(slices)
    volume_source = read_source(VOLUME_RT)
    helper_name = "trace_kerr_thin_crossing_outside_emission_support("
    source_contract = {
        "oneDefinitionOneProductionCall": volume_source.count(helper_name) == 2,
        "productionCallUsesDP45Midpoint": all(
            token in volume_source for token in (
                "kerr_dp45_trial(statePrev, 0.5 * hUsed",
                "supportMidError <= tolerance",
                "trace_kerr_thin_crossing_outside_emission_support(\n                statePrev, supportMid, state",
            )
        ),
        "helperContainsThreeIndependentProofs": all(
            token in slices for token in (
                "trace_kerr_radial_enclosure_monotone(",
                "potentialAnchor <= derivativeBound * radialSpan + roundoffMargin",
                "float supportClearance = max(8.0 * radialSpan",
            )
        ),
        "probeHasNoProductionDispatch": KERNEL not in volume_source,
    }
    normal_build = compile_metallib(normal_source, build_dir, "normal")
    runner, runner_evidence = build_runner(out_dir)
    normal_rows, normal_dispatch = dispatch(
        runner, Path(normal_build["metallib"]), out_dir / "normal.bin"
    )

    mutation_targets = {
        "remove_radial_rate_monotonicity": 6,
        "remove_radial_potential_margin": 11,
        "remove_support_clearance": 13,
    }
    mutation_results: dict[str, Any] = {}
    for mutation, target in mutation_targets.items():
        source = mutate_source(normal_source, mutation)
        build = compile_metallib(source, build_dir, mutation)
        rows, dispatch_evidence = dispatch(
            runner, Path(build["metallib"]), out_dir / f"{mutation}.bin"
        )
        mutation_results[mutation] = {
            "targetCase": CASE_NAMES[target],
            "targetCaseID": target,
            "normalHelper": normal_rows[target]["helper"],
            "mutatedHelper": rows[target]["helper"],
            "caught": (
                normal_rows[target]["helper"] is False and rows[target]["helper"] is True
            ),
            "build": build,
            "dispatch": dispatch_evidence,
            "rows": rows,
        }

    case_gates = {
        row["name"]: (
            row["expectedHelper"] == row["hostExpectedHelper"]
            and row["expectedCertifiedWithFixtureInvariantAdmission"]
            == row["hostExpectedCertifiedWithFixtureInvariantAdmission"]
            and row["helper"] == row["hostExpectedHelper"]
            and row["certifiedWithFixtureInvariantAdmission"]
            == row["hostExpectedCertifiedWithFixtureInvariantAdmission"]
        )
        for row in normal_rows
    }
    semantic_gates = {
        "reproducedA06NearHorizonNonEmittingCrossing": case_gates[CASE_NAMES[0]],
        "signedSpinCoverage": case_gates[CASE_NAMES[0]] and case_gates[CASE_NAMES[1]],
        "insideISCOClearance": case_gates[CASE_NAMES[0]] and case_gates[CASE_NAMES[12]],
        "outsideOuterSupportClearance": case_gates[CASE_NAMES[2]],
        "trueInnerBoundaryBracketNotSkipped": case_gates[CASE_NAMES[3]],
        "trueOuterBoundaryBracketNotSkipped": case_gates[CASE_NAMES[4]],
        "clearanceOnlyInnerAmbiguityNotSkipped": case_gates[CASE_NAMES[13]],
        "insideSupportNotSkipped": case_gates[CASE_NAMES[5]],
        "sampledRadialTurnNotSkipped": case_gates[CASE_NAMES[6]],
        "nearZeroRadialRateNotSkipped": case_gates[CASE_NAMES[7]],
        "corruptedMidpointRejected": case_gates[CASE_NAMES[8]],
        "carterDriftRejected": case_gates[CASE_NAMES[9]],
        "finiteNullCorruptionRejectedByFixtureAdmission": case_gates[CASE_NAMES[10]],
        "radialPotentialNoTurnFailureRejected": case_gates[CASE_NAMES[11]],
        "allDeliberateMutationsCaught": all(
            result["caught"] for result in mutation_results.values()
        ),
        "sourceContractBound": all(source_contract.values()),
        "normalMetallibDistinctFromMutations": all(
            result["build"]["metallibSha256"] != normal_build["metallibSha256"]
            for result in mutation_results.values()
        ),
    }
    failed = [name for name, passed in semantic_gates.items() if not passed]
    status = "PASS-SCOPED" if not failed else "FAIL"
    report: dict[str, Any] = {
        "schema": "blackhole.kerr-support-clearance-metal-probe.v1",
        "status": status,
        "regressionPassed": not failed,
        "scientificPromotionPassed": False,
        "promotionBlockers": [
            "synthetic finite-segment fixtures are not an external long-trajectory reference",
            "the actual production call site is source-bound but this opt-in kernel has no renderer dispatch path",
            "no per-step production invariant history is captured",
            "non-zero-spin near-horizon Boyer-Lindquist propagation is not horizon regular",
            "the finite-null fixture admission is an explicit probe precondition, not a new renderer gate",
        ],
        "failedGates": failed,
        "gates": semantic_gates,
        "caseGates": case_gates,
        "cases": normal_rows,
        "mutations": mutation_results,
        "source": source_hashes,
        "sourceContract": source_contract,
        "validatorScript": {
            "path": str(Path(__file__).resolve()),
            "sha256": sha256(Path(__file__).resolve()),
        },
        "normalBuild": normal_build,
        "normalDispatch": normal_dispatch,
        "runner": runner_evidence,
        "scope": {
            "actualMetalDispatched": True,
            "exactProductionHelperSlice": True,
            "exactProductionHamiltonianSlices": True,
            "rendererDispatchPath": False,
            "externalReference": False,
            "longTrajectory": False,
            "binary32SafePrecise": True,
        },
    }
    report_path = out_dir / "kerr_support_clearance_probe.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": status,
        "report": str(report_path),
        "reportSha256": sha256(report_path),
        "failedGates": failed,
        "metallibSha256": normal_build["metallibSha256"],
    }, indent=2, sort_keys=True))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
