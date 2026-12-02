#!/usr/bin/env python3
"""Execute production profile-5/6 source state in a standalone Metal probe.

The probe includes the repository's current ``integral.metal`` and calls
``comp_thin_spectral_emission`` directly.  It holds the emission event fixed
while sweeping camera-only PackedParams, ``CollisionInfo.ct``, the ray-direction
azimuth at the physical phi=0 seam, and the record redshift.  Transferred RGB is
allowed (and required) to change with redshift; emitted/source diagnostic state
must not.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = ["baseline", "path_ct", "camera", "phi0_ray", "g_low", "g_high"]
PROFILES = [5, 6]
VECTORS_PER_SCENARIO = 8


METAL_SOURCE = r'''
#define BH_INTRINSIC_SOURCE_VALIDATION 1
#include "integral.metal"

static inline void intrinsic_probe_write(device float4* out,
                                         uint base,
                                         ThinSpectralEmission e,
                                         const CollisionInfo rec)
{
    float3 lumW = float3(0.2126, 0.7152, 0.0722);
    float bodyLum = dot(max(e.bodyRgb, float3(0.0)), lumW);
    float skinLum = dot(max(e.skinRgb, float3(0.0)), lumW);
    float coronaLum = dot(max(e.coronaRgb, float3(0.0)), lumW);
    out[base + 0u] = float4(e.g, e.tEmit, e.tObserved, comp_emit_phi(rec));
    out[base + 1u] = float4(e.atlasActivity, e.densityProxy,
                            e.emissivityProxy, e.opacityProxy);
    out[base + 2u] = float4(e.tauProxy, e.transferSaturation,
                            e.spiralProxy, e.clumpProxy);
    out[base + 3u] = float4(e.hotCrescentProxy, e.bodyRatio,
                            e.skinRatio, e.coronaRatio);
    out[base + 4u] = float4(bodyLum, skinLum, coronaLum,
                            bodyLum + skinLum + coronaLum);
    out[base + 5u] = float4(e.sourceFBody, e.sourceFSkin,
                            e.sourceFCorona, e.sourceBodyHeat);
    out[base + 6u] = float4(e.sourceScale, e.sourceSkinEmitTemp,
                            e.sourceSkinNormalization, e.sourceSkinDissipationLift);
    out[base + 7u] = float4(e.sourceCoronaEmitTemp,
                            e.sourceCoronaNormalization, 0.0, 0.0);
}

kernel void intrinsic_source_state_probe(constant Params& pA [[buffer(0)]],
                                         constant Params& pB [[buffer(1)]],
                                         constant ComposeParams& c5 [[buffer(2)]],
                                         constant ComposeParams& c6 [[buffer(3)]],
                                         device float4* out [[buffer(4)]])
{
    constexpr uint scenarioCount = 6u;
    constexpr uint vectorsPerScenario = 8u;
    for (uint profileIndex = 0u; profileIndex < 2u; ++profileIndex) {
        for (uint scenario = 0u; scenario < scenarioCount; ++scenario) {
            CollisionInfo rec;
            rec.hit = 1u;
            rec.ct = (scenario == 1u) ? 1.0e6 : 0.0;
            rec.T = 18000.0;
            rec.terminalStatus = RayTerminalStatusDiskHit;
            float g = (scenario == 4u) ? 0.70 : ((scenario == 5u) ? 1.40 : 1.0);
            rec.v_disk = float4(g, 0.0, 0.0, 1.0);
            rec.direct_world = (scenario == 3u)
                ? float4(0.0, 1.0, 1.0, -1.5)
                : float4(1.0, 0.0, 1.0, -1.5);
            rec.noise = 0.58;
            rec.emit_r_norm = disk_inner_radius_m(pA) / max(pA.rs, 1e-6) + 1.85;
            rec.emit_phi = 0.0;
            rec.emit_z_norm = 0.0;

            ThinSpectralEmission e;
            if (profileIndex == 0u) {
                e = (scenario == 2u)
                    ? comp_thin_spectral_emission(rec, pB, c5)
                    : comp_thin_spectral_emission(rec, pA, c5);
            } else {
                e = (scenario == 2u)
                    ? comp_thin_spectral_emission(rec, pB, c6)
                    : comp_thin_spectral_emission(rec, pA, c6);
            }
            uint base = (profileIndex * scenarioCount + scenario) * vectorsPerScenario;
            intrinsic_probe_write(out, base, e, rec);
        }
    }
}
'''


SWIFT_RUNNER = r'''
import Foundation
import Metal

func read(_ path: String) throws -> Data {
    try Data(contentsOf: URL(fileURLWithPath: path))
}

@main
struct ProbeRunner {
    static func main() throws {
        guard CommandLine.arguments.count == 6 else {
            fputs("usage: runner library paramsA paramsB compose5 compose6\n", stderr)
            exit(2)
        }
        guard let device = MTLCreateSystemDefaultDevice(),
              let queue = device.makeCommandQueue() else {
            throw NSError(domain: "IntrinsicSourceProbe", code: 1,
                          userInfo: [NSLocalizedDescriptionKey: "Metal device unavailable"])
        }
        let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
        let constants = MTLFunctionConstantValues()
        var metric: Int32 = 1
        var physics: UInt32 = 0
        var visible: UInt32 = 0
        var traceDebugOff: UInt32 = 1
        var grmhdWeight: UInt32 = 0
        var visibleEmission: UInt32 = 0
        constants.setConstantValue(&metric, type: .int, index: 0)
        constants.setConstantValue(&physics, type: .uint, index: 1)
        constants.setConstantValue(&visible, type: .uint, index: 2)
        constants.setConstantValue(&traceDebugOff, type: .uint, index: 3)
        constants.setConstantValue(&grmhdWeight, type: .uint, index: 4)
        constants.setConstantValue(&visibleEmission, type: .uint, index: 5)
        guard let function = try? library.makeFunction(
            name: "intrinsic_source_state_probe",
            constantValues: constants
        ) else {
            throw NSError(domain: "IntrinsicSourceProbe", code: 2,
                          userInfo: [NSLocalizedDescriptionKey: "probe function unavailable"])
        }
        let pipeline = try device.makeComputePipelineState(function: function)
        let inputs = try (2...5).map { try read(CommandLine.arguments[$0]) }
        let inputBuffers = inputs.map {
            device.makeBuffer(bytes: [UInt8]($0), length: $0.count, options: .storageModeShared)!
        }
        let floatCount = 2 * 6 * 8 * 4
        guard let output = device.makeBuffer(
            length: floatCount * MemoryLayout<Float>.stride,
            options: .storageModeShared
        ), let commandBuffer = queue.makeCommandBuffer(),
           let encoder = commandBuffer.makeComputeCommandEncoder() else {
            throw NSError(domain: "IntrinsicSourceProbe", code: 3,
                          userInfo: [NSLocalizedDescriptionKey: "Metal allocation failed"])
        }
        encoder.setComputePipelineState(pipeline)
        for (index, buffer) in inputBuffers.enumerated() {
            encoder.setBuffer(buffer, offset: 0, index: index)
        }
        encoder.setBuffer(output, offset: 0, index: 4)
        encoder.dispatchThreads(MTLSize(width: 1, height: 1, depth: 1),
                                threadsPerThreadgroup: MTLSize(width: 1, height: 1, depth: 1))
        encoder.endEncoding()
        commandBuffer.commit()
        commandBuffer.waitUntilCompleted()
        if let error = commandBuffer.error { throw error }
        let pointer = output.contents().bindMemory(to: Float.self, capacity: floatCount)
        let values = Array(UnsafeBufferPointer(start: pointer, count: floatCount))
        let payload: [String: Any] = ["values": values]
        let data = try JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted])
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
    }
}
'''


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command: list[str], *, cwd: Path, log: Path) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(command, cwd=cwd, text=True, capture_output=True)
    log.write_text(
        "$ " + " ".join(command) + "\n\nSTDOUT\n" + completed.stdout
        + "\nSTDERR\n" + completed.stderr,
        encoding="utf-8",
    )
    if completed.returncode != 0:
        raise RuntimeError(f"command failed ({completed.returncode}): {' '.join(command)}")
    return completed


def compose_params(profile: int) -> bytes:
    data = bytearray(368)
    struct.pack_into("<f", data, 56, 5.0)  # spectralStep [nm]
    struct.pack_into("<I", data, 72, 1)  # authoritative record g
    struct.pack_into("<I", data, 76, 1)  # compensated spectral integration
    struct.pack_into("<I", data, 148, profile)
    return bytes(data)


def prepare_params(binary: Path, out_dir: Path) -> tuple[Path, Path, list[str]]:
    image = out_dir / "params_seed.png"
    params_a = out_dir / "params_a.bin"
    command = [
        str(binary), "--width", "8", "--height", "6", "--preset", "fast",
        "--metric", "kerr", "--spin", "0.6",
        "--camX", "10", "--camY", "0", "--camZ", "3",
        "--fov", "45", "--roll", "0", "--observer-frame", "zamo",
        "--disk-physics", "thin", "--teff-model", "nt", "--rcp", "12",
        "--presentation-mode", "scientific", "--look", "linear",
        "--background", "off", "--output", str(image),
        # This frame only serializes PackedParams, but it must still satisfy
        # the ordinary fail-closed terminal contract.  A bounded 12 r_s source
        # domain keeps the fixture relevant to the sampled emission radius;
        # 3200 steps then resolves every primary ray without a debug exemption.
        "--dump-packed-params", str(params_a), "--maxSteps", "3200", "--h", "0.05",
    ]
    run(command, cwd=out_dir, log=out_dir / "params_seed.log")
    if params_a.stat().st_size != 768:
        raise RuntimeError(f"PackedParams size is {params_a.stat().st_size}, expected 768")
    payload = bytearray(params_a.read_bytes())
    # Force the visible-reference profile choke used by source profiles 5/6.
    struct.pack_into("<I", payload, 444, 3)  # visibleTeffModel
    struct.pack_into("<f", payload, 288, 1.25)  # diskColorFactor
    struct.pack_into("<4f", payload, 624, 1.0, 1.0, 1.0, 17.0)
    struct.pack_into("<4f", payload, 640, 1.0, 0.20, 4.0, 0.30)
    struct.pack_into("<4f", payload, 656, 0.20, 0.0, 0.0, 0.0)
    params_a.write_bytes(payload)
    params_b = out_dir / "params_b_camera_only.bin"
    camera_variant = bytearray(payload)
    struct.pack_into("<3f", camera_variant, 32, 240.0, -120.0, 75.0)
    struct.pack_into("<f", camera_variant, 96, 8192.0)
    params_b.write_bytes(camera_variant)
    return params_a, params_b, command


def unpack_values(values: list[float]) -> dict[str, dict[str, list[list[float]]]]:
    result: dict[str, dict[str, list[list[float]]]] = {}
    cursor = 0
    for profile in PROFILES:
        profile_rows: dict[str, list[list[float]]] = {}
        for scenario in SCENARIOS:
            vectors: list[list[float]] = []
            for _ in range(VECTORS_PER_SCENARIO):
                vectors.append(values[cursor : cursor + 4])
                cursor += 4
            profile_rows[scenario] = vectors
        result[str(profile)] = profile_rows
    return result


def max_delta(a: list[list[float]], b: list[list[float]]) -> float:
    return max(abs(x - y) for va, vb in zip(a, b) for x, y in zip(va, vb))


def source_state_vector(row: list[list[float]]) -> list[float]:
    # Exclude g, T_observed, observer-band branch ratios, and transferred RGB.
    return [row[0][1], row[0][3], *row[1], *row[2], row[3][0], *row[5], *row[6], *row[7]]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    binary = args.binary.resolve()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not binary.is_file():
        raise SystemExit(f"missing renderer binary: {binary}")

    params_a, params_b, params_command = prepare_params(binary, out_dir)
    compose5 = out_dir / "compose_profile5.bin"
    compose6 = out_dir / "compose_profile6.bin"
    compose5.write_bytes(compose_params(5))
    compose6.write_bytes(compose_params(6))

    metal_source = out_dir / "intrinsic_source_state_probe.metal"
    air = out_dir / "intrinsic_source_state_probe.air"
    metallib = out_dir / "intrinsic_source_state_probe.metallib"
    metal_source.write_text(METAL_SOURCE, encoding="utf-8")
    metal_compile = [
        "xcrun", "-sdk", "macosx", "metal", "-std=metal3.1", "-fno-fast-math",
        "-I", str(ROOT / "Blackhole"), "-c", str(metal_source), "-o", str(air),
    ]
    run(metal_compile, cwd=out_dir, log=out_dir / "metal_compile.log")
    metallib_command = ["xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(metallib)]
    run(metallib_command, cwd=out_dir, log=out_dir / "metallib.log")

    runner_source = out_dir / "intrinsic_source_state_probe.swift"
    runner_binary = out_dir / "intrinsic_source_state_probe_runner"
    runner_source.write_text(SWIFT_RUNNER, encoding="utf-8")
    swift_compile = [
        "xcrun", "swiftc", "-O", "-parse-as-library",
        "-framework", "Foundation", "-framework", "Metal",
        str(runner_source), "-o", str(runner_binary),
    ]
    run(swift_compile, cwd=out_dir, log=out_dir / "swift_compile.log")
    runner_command = [
        str(runner_binary), str(metallib), str(params_a), str(params_b),
        str(compose5), str(compose6),
    ]
    completed = run(runner_command, cwd=out_dir, log=out_dir / "probe_run.log")
    payload = json.loads(completed.stdout)
    values = [float(value) for value in payload["values"]]
    expected_count = len(PROFILES) * len(SCENARIOS) * VECTORS_PER_SCENARIO * 4
    if len(values) != expected_count:
        raise RuntimeError(f"probe returned {len(values)} floats, expected {expected_count}")
    rows = unpack_values(values)

    # Runtime negative control: compile the same probe against a private include
    # tree where the real fSkin RHS is made redshift-dependent. The repository
    # remains untouched. A working source-state gate must reject this metallib.
    mutated_include = out_dir / "mutated_include"
    shutil.rmtree(mutated_include, ignore_errors=True)
    mutated_include.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "Blackhole/integral.metal", mutated_include / "integral.metal")
    shutil.copytree(ROOT / "Blackhole/Metal", mutated_include / "Metal")
    mutated_helpers = mutated_include / "Metal/Compose/helpers.metalh"
    mutated_text = mutated_helpers.read_text(encoding="utf-8")
    mutation_anchor = "float fSkin = radialGate"
    if mutation_anchor not in mutated_text:
        raise RuntimeError("runtime negative-control mutation anchor is missing")
    mutated_helpers.write_text(
        mutated_text.replace(mutation_anchor, "float fSkin = e.g * radialGate", 1),
        encoding="utf-8",
    )
    mutated_air = out_dir / "intrinsic_source_state_probe_mutated.air"
    mutated_metallib = out_dir / "intrinsic_source_state_probe_mutated.metallib"
    mutated_metal_compile = [
        "xcrun", "-sdk", "macosx", "metal", "-std=metal3.1", "-fno-fast-math",
        "-I", str(mutated_include), "-c", str(metal_source), "-o", str(mutated_air),
    ]
    run(mutated_metal_compile, cwd=out_dir, log=out_dir / "metal_compile_mutated.log")
    mutated_metallib_command = [
        "xcrun", "-sdk", "macosx", "metallib", str(mutated_air),
        "-o", str(mutated_metallib),
    ]
    run(mutated_metallib_command, cwd=out_dir, log=out_dir / "metallib_mutated.log")
    mutated_runner_command = [
        str(runner_binary), str(mutated_metallib), str(params_a), str(params_b),
        str(compose5), str(compose6),
    ]
    mutated_completed = run(
        mutated_runner_command,
        cwd=out_dir,
        log=out_dir / "probe_run_mutated.log",
    )
    mutated_values = [float(value) for value in json.loads(mutated_completed.stdout)["values"]]
    mutated_rows = unpack_values(mutated_values)

    checks: dict[str, bool] = {}
    metrics: dict[str, Any] = {}
    tolerance = 2.0e-5
    for profile in PROFILES:
        key = str(profile)
        baseline = rows[key]["baseline"]
        for scenario in ("path_ct", "camera", "phi0_ray"):
            delta = max_delta(baseline, rows[key][scenario])
            metrics[f"profile{profile}_{scenario}_fullStateMaxDelta"] = delta
            checks[f"profile{profile}_{scenario}_invariant"] = delta <= tolerance

        baseline_source = source_state_vector(baseline)
        for scenario in ("g_low", "g_high"):
            candidate = source_state_vector(rows[key][scenario])
            delta = max(abs(a - b) for a, b in zip(baseline_source, candidate))
            metrics[f"profile{profile}_{scenario}_sourceStateMaxDelta"] = delta
            checks[f"profile{profile}_{scenario}_sourceStateInvariant"] = delta <= tolerance

        low_lum = rows[key]["g_low"][4][3]
        high_lum = rows[key]["g_high"][4][3]
        metrics[f"profile{profile}_gLowTotalVisible"] = low_lum
        metrics[f"profile{profile}_gHighTotalVisible"] = high_lum
        checks[f"profile{profile}_redshiftTransferActive"] = (
            math.isfinite(low_lum) and math.isfinite(high_lum)
            and low_lum > 0.0 and high_lum > 0.0
            and abs(high_lum - low_lum) > tolerance * max(high_lum, low_lum, 1.0e-30)
        )
        checks[f"profile{profile}_phiZeroAuthoritative"] = all(
            abs(rows[key][scenario][0][3]) <= tolerance
            for scenario in ("baseline", "phi0_ray")
        )
        checks[f"profile{profile}_finite"] = all(
            math.isfinite(value)
            for scenario in SCENARIOS
            for vector in rows[key][scenario]
            for value in vector
        )

    negative_control_deltas: dict[str, float] = {}
    for profile in PROFILES:
        key = str(profile)
        baseline_source = source_state_vector(mutated_rows[key]["baseline"])
        for scenario in ("g_low", "g_high"):
            candidate = source_state_vector(mutated_rows[key][scenario])
            negative_control_deltas[f"profile{profile}_{scenario}"] = max(
                abs(a - b) for a, b in zip(baseline_source, candidate)
            )
    checks["runtimeNegativeControlDetected"] = all(
        delta > tolerance for delta in negative_control_deltas.values()
    )
    metrics["runtimeNegativeControlSourceStateDeltas"] = negative_control_deltas

    failures = [name for name, passed in checks.items() if not passed]
    report = {
        "schema": "intrinsic_source_metal_probe_v1",
        "status": "PASS-SCOPED" if not failures else "FAIL-RUN",
        "passed": not failures,
        "scientificPromotionPassed": False,
        "scope": (
            "production Metal profile-5/6 exported source diagnostics and actual pre-transfer "
            "ledger invariance under rec.ct, camera-only PackedParams, phi=0 ray direction, "
            "and record-g sweeps"
        ),
        "checks": checks,
        "metrics": metrics,
        "failures": failures,
        "rows": rows,
        "commands": {
            "params": params_command,
            "metalCompile": metal_compile,
            "metallib": metallib_command,
            "swiftCompile": swift_compile,
            "run": runner_command,
            "mutatedMetalCompile": mutated_metal_compile,
            "mutatedMetallib": mutated_metallib_command,
            "mutatedRun": mutated_runner_command,
        },
        "artifacts": {
            "rendererBinary": {"path": str(binary), "sha256": sha256(binary)},
            "rendererMetallib": {
                "path": str(binary.parent / "default.metallib"),
                "sha256": sha256(binary.parent / "default.metallib"),
            },
            "helpers": {
                "path": str(ROOT / "Blackhole/Metal/Compose/helpers.metalh"),
                "sha256": sha256(ROOT / "Blackhole/Metal/Compose/helpers.metalh"),
            },
            "probeSource": {"path": str(metal_source), "sha256": sha256(metal_source)},
            "probeMetallib": {"path": str(metallib), "sha256": sha256(metallib)},
            "mutatedHelpers": {"path": str(mutated_helpers), "sha256": sha256(mutated_helpers)},
            "mutatedProbeMetallib": {
                "path": str(mutated_metallib),
                "sha256": sha256(mutated_metallib),
            },
            "probeRunner": {"path": str(runner_binary), "sha256": sha256(runner_binary)},
            "paramsA": {"path": str(params_a), "sha256": sha256(params_a)},
            "paramsB": {"path": str(params_b), "sha256": sha256(params_b)},
        },
        "limitations": [
            "Profiles 5/6 remain visible-band phenomenological surrogates, not bolometric disk solutions.",
            "The probe validates source-state separation and final redshift activity; it is not an external radiative-transfer benchmark.",
            "Observer-band RGB and reported display branch ratios are expected to change with g and are excluded from source-state equality.",
            "The runtime negative control is compiled from a private copied include tree and never edits repository source.",
        ],
    }
    report_path = out_dir / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
