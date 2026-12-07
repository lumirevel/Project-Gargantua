#!/usr/bin/env python3
"""Validate the profiles 2--4 thin-surface intrinsic event contract.

The production fast-light procedural source must be a function only of the
refined emission event (r, phi, z), source parameters, and P.diskFlowTime.
Observer direction, world-segment entry/probe geometry, and CollisionInfo.ct
must not alter its local source lanes. The admitted observer slow-light route
remains separate and must retain its signed event-time calculation.

The validator combines fail-closed static checks, compile-shaped mutations,
and an executed Metal probe. The probe compares binary32 output bytes as well
as numeric values for profiles 2, 3, and 4.
"""
from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "volume": ROOT / "Blackhole/Metal/volume_rt.metal",
    "spectrum": ROOT / "Blackhole/Metal/spectrum_visible.metal",
    "compose": ROOT / "Blackhole/Metal/Compose/helpers.metalh",
    "kernels": ROOT / "Blackhole/Metal/Compose/kernels.metalh",
}
PROFILES = (2, 3, 4)
SCENARIOS = (
    "baseline",
    "observer_direction",
    "world_segment",
    "ct_positive",
    "ct_negative",
    "transfer_lanes",
)
VECTORS_PER_SCENARIO = 4


METAL_SOURCE = r'''
#define BH_THIN_SURFACE_SOURCE_EVENT_PROBE 1
#include "integral.metal"

static inline void thin_source_probe_one(
    constant Params& P,
    constant ComposeParams& C,
    texture2d<float, access::sample> diskAtlasTex,
    uint profileIndex,
    uint scenario,
    device float4* out)
{
    CollisionInfo rec;
    rec.hit = 1u;
    rec.ct = 0.0;
    rec.T = 18000.0;
    rec.terminalStatus = RayTerminalStatusDiskHit;
    rec.v_disk = float4(1.0, 0.0, 0.0, 1.0);
    rec.direct_world = float4(1.0, 0.0, 1.0, -1.5);
    rec.noise = 0.0;

    float rs = max(P.rs, 1.0e-6);
    float rEvent = disk_inner_radius_m(P) + 1.85 * rs;
    float phiEvent = 0.37;
    float zEvent = 0.013 * rs;
    float3 eventPos = float3(
        rEvent * cos(phiEvent),
        rEvent * sin(phiEvent),
        zEvent
    );
    rec.emit_r_norm = rEvent / rs;
    rec.emit_phi = phiEvent;
    rec.emit_z_norm = zEvent / rs;

    // These are deliberately mutated but are not accepted by the production
    // fast-light source interface.
    float3 world0 = float3(-7.0 * rs, 3.0 * rs, 2.0 * rs);
    float3 world1 = float3(6.0 * rs, -4.0 * rs, -1.0 * rs);
    if (scenario == 1u) {
        rec.direct_world = float4(-0.31, 0.91, -0.27, -1.5);
    } else if (scenario == 2u) {
        world0 = float3(80.0 * rs, -120.0 * rs, 45.0 * rs);
        world1 = float3(-60.0 * rs, 95.0 * rs, -37.0 * rs);
    } else if (scenario == 3u) {
        rec.ct = 8.0e6;
    } else if (scenario == 4u) {
        rec.ct = -8.0e6;
    } else if (scenario == 5u) {
        rec.v_disk = float4(0.61, 23.0 * rs, -0.73, 1.0);
    }
    (void)world0;
    (void)world1;

    disk_set_fast_light_procedural_source_at_event(
        rec,
        eventPos,
        P,
        diskAtlasTex
    );
    float cloudRaw = comp_cloud_raw(rec, P, C);
    ThinHybridRealismConfig cfg = comp_thin_hybrid_config(P, C);
    float rNorm = comp_emit_radius_norm(rec, P);
    float phi = comp_emit_phi(rec);
    float rInNorm = max(disk_inner_radius_m(P) / rs, 1.0001);
    ThinDiskStructureSample micro = comp_thin_disk_structure(
        rNorm,
        rInNorm,
        phi,
        comp_cloud_norm_from_raw(clamp(cloudRaw, 0.0, 1.0), C),
        P,
        cfg
    );
    float fCol = max(P.diskColorFactor, 1.24);
    float sourceColorTemperature = max(rec.T * fCol * micro.tempShift, 1.0);
    float emissivity = comp_thin_nt_emissivity_norm(rNorm, P)
                     * comp_thin_outer_flux_taper(rNorm, P);

    // Explicit zero is a valid FC0 source sample. Mutating transfer lanes must
    // not activate the legacy v_disk-derived synthetic-noise fallback.
    CollisionInfo zeroRec = rec;
    zeroRec.noise = 0.0;
    float zeroCloudRaw = comp_cloud_raw(zeroRec, P, C);

    uint base = (profileIndex * 6u + scenario) * 4u;
    out[base + 0u] = float4(
        rec.emit_r_norm,
        rec.emit_phi,
        rec.emit_z_norm,
        rec.noise
    );
    out[base + 1u] = float4(
        cloudRaw,
        micro.perturb,
        micro.density,
        micro.tempShift
    );
    out[base + 2u] = float4(
        micro.opacity,
        micro.filament,
        micro.radialTau,
        emissivity
    );
    out[base + 3u] = float4(
        sourceColorTemperature,
        P.diskFlowTime,
        zeroCloudRaw,
        0.0
    );
}

kernel void thin_surface_source_event_probe(
    constant Params& P [[buffer(0)]],
    constant ComposeParams& C2 [[buffer(1)]],
    constant ComposeParams& C3 [[buffer(2)]],
    constant ComposeParams& C4 [[buffer(3)]],
    device float4* out [[buffer(4)]],
    texture2d<float, access::sample> diskAtlasTex [[texture(0)]])
{
    for (uint scenario = 0u; scenario < 6u; ++scenario) {
        thin_source_probe_one(P, C2, diskAtlasTex, 0u, scenario, out);
        thin_source_probe_one(P, C3, diskAtlasTex, 1u, scenario, out);
        thin_source_probe_one(P, C4, diskAtlasTex, 2u, scenario, out);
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
struct ThinSourceProbeRunner {
    static func main() throws {
        guard CommandLine.arguments.count == 6 else {
            fputs("usage: runner metallib params compose2 compose3 compose4\n", stderr)
            exit(2)
        }
        guard let device = MTLCreateSystemDefaultDevice(),
              let queue = device.makeCommandQueue() else {
            throw NSError(
                domain: "ThinSourceProbe",
                code: 1,
                userInfo: [NSLocalizedDescriptionKey: "Metal device unavailable"]
            )
        }
        let library = try device.makeLibrary(
            URL: URL(fileURLWithPath: CommandLine.arguments[1])
        )
        let constants = MTLFunctionConstantValues()
        var metric: Int32 = 1
        var physics: UInt32 = 0
        var visible: UInt32 = 0
        var traceDebugOff: UInt32 = 1
        var grmhdWeight: UInt32 = 0
        var visibleEmission: UInt32 = 0
        var covariantRT: UInt32 = 0
        constants.setConstantValue(&metric, type: .int, index: 0)
        constants.setConstantValue(&physics, type: .uint, index: 1)
        constants.setConstantValue(&visible, type: .uint, index: 2)
        constants.setConstantValue(&traceDebugOff, type: .uint, index: 3)
        constants.setConstantValue(&grmhdWeight, type: .uint, index: 4)
        constants.setConstantValue(&visibleEmission, type: .uint, index: 5)
        constants.setConstantValue(&covariantRT, type: .uint, index: 6)
        let function = try library.makeFunction(
            name: "thin_surface_source_event_probe",
            constantValues: constants
        )
        let pipeline = try device.makeComputePipelineState(function: function)
        let inputs = try (2...5).map { try read(CommandLine.arguments[$0]) }
        let inputBuffers = inputs.map {
            device.makeBuffer(
                bytes: [UInt8]($0),
                length: $0.count,
                options: .storageModeShared
            )!
        }

        let descriptor = MTLTextureDescriptor.texture2DDescriptor(
            pixelFormat: .rgba32Float,
            width: 1,
            height: 1,
            mipmapped: false
        )
        descriptor.usage = [.shaderRead]
        guard let texture = device.makeTexture(descriptor: descriptor) else {
            throw NSError(
                domain: "ThinSourceProbe",
                code: 2,
                userInfo: [NSLocalizedDescriptionKey: "texture allocation failed"]
            )
        }
        var texel: [Float] = [1.0, 0.0, 0.0, 1.0]
        texture.replace(
            region: MTLRegionMake2D(0, 0, 1, 1),
            mipmapLevel: 0,
            withBytes: &texel,
            bytesPerRow: 4 * MemoryLayout<Float>.stride
        )

        let floatCount = 3 * 6 * 4 * 4
        guard let output = device.makeBuffer(
            length: floatCount * MemoryLayout<Float>.stride,
            options: .storageModeShared
        ), let commandBuffer = queue.makeCommandBuffer(),
           let encoder = commandBuffer.makeComputeCommandEncoder() else {
            throw NSError(
                domain: "ThinSourceProbe",
                code: 3,
                userInfo: [NSLocalizedDescriptionKey: "Metal allocation failed"]
            )
        }
        encoder.setComputePipelineState(pipeline)
        for (index, buffer) in inputBuffers.enumerated() {
            encoder.setBuffer(buffer, offset: 0, index: index)
        }
        encoder.setBuffer(output, offset: 0, index: 4)
        encoder.setTexture(texture, index: 0)
        encoder.dispatchThreads(
            MTLSize(width: 1, height: 1, depth: 1),
            threadsPerThreadgroup: MTLSize(width: 1, height: 1, depth: 1)
        )
        encoder.endEncoding()
        commandBuffer.commit()
        commandBuffer.waitUntilCompleted()
        if let error = commandBuffer.error { throw error }

        let raw = Data(bytes: output.contents(), count: output.length)
        let payload: [String: Any] = [
            "rawBase64": raw.base64EncodedString(),
            "byteCount": raw.count,
        ]
        let data = try JSONSerialization.data(
            withJSONObject: payload,
            options: [.prettyPrinted, .sortedKeys]
        )
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
    }
}
'''


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def function_text(source: str, signature: str) -> str:
    cursor = 0
    while True:
        start = source.find(signature, cursor)
        if start < 0:
            raise ValueError(f"missing function definition: {signature}")
        brace = source.find("{", start)
        semicolon = source.find(";", start)
        if brace >= 0 and (semicolon < 0 or brace < semicolon):
            break
        cursor = max(start + len(signature), semicolon + 1)
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise ValueError(f"unterminated function: {signature}")


def without_comments(source: str) -> str:
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(line.split("//", 1)[0] for line in source.splitlines())


def evaluate_static(texts: dict[str, str]) -> tuple[list[str], dict[str, bool]]:
    failures: list[str] = []
    checks: dict[str, bool] = {}
    try:
        fast_source = without_comments(
            function_text(
                texts["volume"],
                "static inline void disk_set_fast_light_procedural_source_at_event",
            )
        )
        # Both surface routes store their hit through one shared function;
        # each route passes only its own coordinate time (ctLen).
        shared_store = without_comments(
            function_text(
                texts["volume"],
                "static inline void trace_store_surface_hit",
            )
        )
        schwarzschild = kerr = shared_store
        cloud_raw = without_comments(
            function_text(texts["spectrum"], "static inline float comp_cloud_raw")
        )
        structure = without_comments(
            function_text(
                texts["compose"],
                "static inline ThinDiskStructureSample comp_thin_disk_structure",
            )
        )
        emit_phi = without_comments(
            function_text(texts["compose"], "static inline float comp_emit_phi(")
        )
        precision_gate = without_comments(
            function_text(
                texts["compose"],
                "static inline bool comp_precision_cloud_euclidean_los_surrogate_enabled",
            )
        )
        precision_los = without_comments(
            function_text(
                texts["compose"],
                "static inline float3 comp_apply_precision_cloud_to_rgb",
            )
        )
        slow_light = without_comments(
            function_text(
                texts["kernels"],
                "static inline bool observer_slow_light_emission_time_m",
            )
        )
    except ValueError as error:
        return [str(error)], {"static_structure_parseable": False}

    forbidden_fast_tokens = (
        "info.ct",
        "direct_world",
        "world0",
        "world1",
        "worldPos",
        "segment_enter_disk",
        "disk_sample_probe_pos",
        "ctLen",
    )
    checks["fast_source_has_no_observer_segment_or_ct_input"] = not any(
        token in fast_source for token in forbidden_fast_tokens
    )
    cloud_calls = re.findall(
        r"disk_cloud_noise\s*\([^;]+?\)",
        fast_source,
        flags=re.DOTALL,
    )
    checks["fast_source_uses_fixed_snapshot_time"] = (
        len(cloud_calls) == 2
        and all(re.search(r",\s*0\.0\s*,\s*P\s*\)$", call) for call in cloud_calls)
    )
    checks["fast_source_does_not_replace_event_coordinate_lanes"] = (
        "info.emit_r_norm" not in fast_source
        and "info.emit_phi" not in fast_source
        and "info.emit_z_norm" not in fast_source
    )

    for label, trace in (("schwarzschild", schwarzschild), ("kerr", kerr)):
        checks[f"{label}_trace_has_no_world_segment_parameter"] = (
            "world0" not in trace and "worldPos" not in trace
        )
        calls = re.findall(
            r"disk_set_fast_light_procedural_source_at_event\s*\("
            r"\s*info\s*,\s*hitState\.hitPos\s*,\s*P\s*,\s*diskAtlasTex\s*\)",
            trace,
            flags=re.DOTALL,
        )
        checks[f"{label}_source_uses_refined_event"] = len(calls) == 2
        checks[f"{label}_authoritative_event_lanes"] = all(
            token in trace
            for token in (
                "info.emit_r_norm = hitState.dxy / max(P.rs, 1e-6);",
                "info.emit_phi = hitState.phiHit;",
                "info.emit_z_norm = hitState.hitPos.z / max(P.rs, 1e-6);",
            )
        )
        checks[f"{label}_profile7_atlas_event_preserved"] = (
            "disk_mri_atlas_surface_source" in trace
            and "hitState.dxy" in trace
            and "hitState.phiHit" in trace
        )

    checks["both_routes_store_through_shared_function"] = (
        "trace_store_surface_hit(\n        info, hitState, P.c * hitState.pHit.x," in texts["volume"]
        and "trace_store_surface_hit(\n        info, hitState, hitState.hitState.t * massLen," in texts["volume"]
    )

    checks["fc0_zero_noise_does_not_use_transfer_lanes"] = bool(
        re.search(
            r"if\s*\(\s*FC_PHYSICS_MODE\s*!=\s*0u\s*&&\s*abs\s*\(\s*n\s*\)",
            cloud_raw,
        )
    )
    checks["profiles_2_4_structure_has_no_observer_or_path_input"] = not any(
        token in structure
        for token in (
            "CollisionInfo",
            "rec.",
            "direct_world",
            "camPos",
            "observer",
            "camera",
            "ctLen",
            "segment",
        )
    )
    checks["fc0_phi_never_falls_back_to_observer_ray"] = (
        "FC_PHYSICS_MODE == 0u" in emit_phi
        and "direct_world" not in emit_phi[
            emit_phi.find("FC_PHYSICS_MODE == 0u") :
            emit_phi.find("return comp_emit_phi_legacy_record")
        ]
    )
    checks["precision_cloud_los_is_explicit_surrogate_only"] = (
        "FC_PHYSICS_MODE == 1u || FC_PHYSICS_MODE == 2u" in precision_gate
        and bool(re.search(r"C\.analysisMode\s*==\s*2u", precision_gate))
        and "C.analysisMode != 0u" not in precision_gate
    )
    checks["precision_cloud_los_fails_closed_at_entry"] = (
        precision_los.find(
            "if (!comp_precision_cloud_euclidean_los_surrogate_enabled(C))"
        )
        < precision_los.find("float coverage")
        and "return rgb;" in precision_los
    )
    checks["slow_light_uses_separate_signed_event_time"] = (
        "deltaTRayM = rec.ct / massLength;" in slow_light
        and "deltaTRayM < 0.0" in slow_light
        and "abs(rec.ct)" not in slow_light
    )
    checks["removed_segment_probe_helper"] = (
        "disk_sample_probe_pos" not in texts["volume"]
    )

    for label, passed in checks.items():
        if not passed:
            failures.append(f"static contract failed: {label}")
    return failures, checks


def static_negative_controls(texts: dict[str, str]) -> list[dict[str, Any]]:
    controls: list[dict[str, Any]] = []
    mutations = (
        (
            "ray_direction_offset_reintroduced",
            "volume",
            "info,\n                hitState.hitPos,\n                P,",
            "info,\n                hitState.hitPos + normalize(info.direct_world.xyz) * (0.35 * P.he),\n                P,",
            "schwarzschild_source_uses_refined_event",
        ),
        (
            "ct_reintroduced_into_fast_source",
            "volume",
            "disk_cloud_noise(sampleR, phiPos, sampleZ, 0.0, P)",
            "disk_cloud_noise(sampleR, phiPos, sampleZ, info.ct, P)",
            "fast_source_has_no_observer_segment_or_ct_input",
        ),
        (
            "zero_noise_transfer_fallback_reintroduced",
            "spectrum",
            "if (FC_PHYSICS_MODE != 0u && abs(n) < 1e-6",
            "if (abs(n) < 1e-6",
            "fc0_zero_noise_does_not_use_transfer_lanes",
        ),
        (
            "precision_los_opened_to_non_surrogate_modes",
            "compose",
            "C.analysisMode == 2u;",
            "C.analysisMode != 1u;",
            "precision_cloud_los_is_explicit_surrogate_only",
        ),
        (
            "slow_light_sign_destroyed",
            "kernels",
            "deltaTRayM = rec.ct / massLength;",
            "deltaTRayM = abs(rec.ct) / massLength;",
            "slow_light_uses_separate_signed_event_time",
        ),
    )
    for name, target, old, new, expected_check in mutations:
        mutated = dict(texts)
        if old not in mutated[target]:
            controls.append(
                {"name": name, "detected": False, "reason": "mutation anchor missing"}
            )
            continue
        mutated[target] = mutated[target].replace(old, new, 1)
        failures, checks = evaluate_static(mutated)
        controls.append(
            {
                "name": name,
                "detected": not checks.get(expected_check, True),
                "expectedFailedCheck": expected_check,
                "failures": failures,
            }
        )
    return controls


def run(
    command: list[str],
    *,
    cwd: Path,
    log: Path,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(command, cwd=cwd, text=True, capture_output=True)
    log.write_text(
        "$ "
        + " ".join(command)
        + "\n\nSTDOUT\n"
        + completed.stdout
        + "\nSTDERR\n"
        + completed.stderr,
        encoding="utf-8",
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(command)}"
        )
    return completed


def compose_params(profile: int) -> bytes:
    data = bytearray(368)
    struct.pack_into("<f", data, 52, 1.0)  # innerEdgeMult
    struct.pack_into("<f", data, 56, 5.0)  # spectralStep [nm]
    struct.pack_into("<f", data, 60, 0.0)  # cloudQ10
    struct.pack_into("<f", data, 64, 1.0)  # cloudInvSpan
    struct.pack_into("<I", data, 72, 0)  # allow zero-noise fallback detector
    struct.pack_into("<I", data, 76, 1)  # precisionMode
    struct.pack_into("<I", data, 80, 0)  # ordinary profile compose
    struct.pack_into("<I", data, 140, 0)  # diskNoiseModel=streamline
    struct.pack_into("<I", data, 148, profile)
    return bytes(data)


def prepare_params(binary: Path, out_dir: Path) -> tuple[Path, list[str]]:
    image = out_dir / "params_seed.png"
    params = out_dir / "params.bin"
    command = [
        str(binary),
        "--width",
        "8",
        "--height",
        "6",
        "--preset",
        "fast",
        "--metric",
        "kerr",
        "--spin",
        "0.6",
        "--camX",
        "10",
        "--camY",
        "0",
        "--camZ",
        "3",
        "--fov",
        "45",
        "--disk-physics",
        "thin",
        "--disk-model",
        "flow",
        "--disk-flow-time",
        "1.375",
        "--diskH",
        "0.05",
        "--rcp",
        "12",
        "--presentation-mode",
        "scientific",
        "--look",
        "linear",
        "--background",
        "off",
        "--maxSteps",
        "3200",
        "--h",
        "0.05",
        "--dump-packed-params",
        str(params),
        "--output",
        str(image),
    ]
    # --dump-packed-params is completed before the renderer creates its Metal
    # pipeline. A stale/prebuilt host may therefore still provide the ABI seed
    # in an environment where its adjacent metallib cannot start. Accept only
    # the exact 768-byte dump; never treat the subsequent render as a test.
    completed = subprocess.run(
        command,
        cwd=out_dir,
        text=True,
        capture_output=True,
    )
    (out_dir / "params_seed.log").write_text(
        "$ "
        + " ".join(command)
        + "\n\nSTDOUT\n"
        + completed.stdout
        + "\nSTDERR\n"
        + completed.stderr,
        encoding="utf-8",
    )
    if not params.is_file():
        raise RuntimeError(
            "renderer did not emit the requested PackedParams seed "
            f"(exit {completed.returncode})"
        )
    if params.stat().st_size != 768:
        raise RuntimeError(
            f"PackedParams size is {params.stat().st_size}, expected 768"
        )
    return params, command


def compile_probe(
    include_root: Path,
    out_dir: Path,
    label: str,
    metal_source: Path,
) -> tuple[Path, dict[str, Any]]:
    air = out_dir / f"{label}.air"
    metallib = out_dir / f"{label}.metallib"
    compile_command = [
        "xcrun",
        "-sdk",
        "macosx",
        "metal",
        "-std=metal3.1",
        "-fno-fast-math",
        "-ffp-contract=off",
        "-I",
        str(include_root),
        "-c",
        str(metal_source),
        "-o",
        str(air),
    ]
    run(
        compile_command,
        cwd=out_dir,
        log=out_dir / f"{label}_metal_compile.log",
    )
    link_command = [
        "xcrun",
        "-sdk",
        "macosx",
        "metallib",
        str(air),
        "-o",
        str(metallib),
    ]
    run(
        link_command,
        cwd=out_dir,
        log=out_dir / f"{label}_metallib.log",
    )
    return metallib, {
        "compileCommand": compile_command,
        "air": str(air),
        "airSha256": sha256(air),
        "linkCommand": link_command,
        "metallib": str(metallib),
        "metallibSha256": sha256(metallib),
    }


def run_probe(
    runner: Path,
    metallib: Path,
    params: Path,
    compose_paths: list[Path],
    out_dir: Path,
    label: str,
) -> bytes:
    command = [
        str(runner),
        str(metallib),
        str(params),
        *(str(path) for path in compose_paths),
    ]
    completed = run(command, cwd=out_dir, log=out_dir / f"{label}_run.log")
    payload = json.loads(completed.stdout)
    raw = base64.b64decode(payload["rawBase64"], validate=True)
    expected = len(PROFILES) * len(SCENARIOS) * VECTORS_PER_SCENARIO * 16
    if len(raw) != expected or int(payload["byteCount"]) != expected:
        raise RuntimeError(
            f"probe returned {len(raw)} bytes, expected {expected}"
        )
    return raw


def unpack_rows(raw: bytes) -> dict[str, dict[str, dict[str, Any]]]:
    row_bytes = VECTORS_PER_SCENARIO * 16
    result: dict[str, dict[str, dict[str, Any]]] = {}
    cursor = 0
    for profile in PROFILES:
        scenarios: dict[str, dict[str, Any]] = {}
        for scenario in SCENARIOS:
            payload = raw[cursor : cursor + row_bytes]
            cursor += row_bytes
            values = list(
                struct.unpack(
                    "<" + "f" * (VECTORS_PER_SCENARIO * 4),
                    payload,
                )
            )
            scenarios[scenario] = {
                "bytesHex": payload.hex(),
                "values": values,
            }
        result[str(profile)] = scenarios
    return result


def runtime_metrics(
    rows: dict[str, dict[str, dict[str, Any]]],
) -> tuple[list[str], dict[str, Any]]:
    failures: list[str] = []
    metrics: dict[str, Any] = {}
    for profile in PROFILES:
        profile_rows = rows[str(profile)]
        baseline = profile_rows["baseline"]
        for scenario in SCENARIOS[1:]:
            candidate = profile_rows[scenario]
            byte_identical = candidate["bytesHex"] == baseline["bytesHex"]
            delta = max(
                abs(float(a) - float(b))
                for a, b in zip(baseline["values"], candidate["values"])
            )
            label = f"profile{profile}_{scenario}"
            metrics[label] = {
                "byteIdentical": byte_identical,
                "maxNumericDelta": delta,
            }
            if not byte_identical or delta != 0.0:
                failures.append(f"{label}: local source lanes changed")
    return failures, metrics


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    binary = args.binary.expanduser().resolve()
    out_dir = args.out_dir.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not binary.is_file():
        raise SystemExit(f"missing renderer binary: {binary}")

    texts = {
        name: read_source(path) for name, path in SOURCES.items()
    }
    static_failures, static_checks = evaluate_static(texts)
    negative_controls = static_negative_controls(texts)
    negative_failures = [
        f"static negative control was not detected: {row['name']}"
        for row in negative_controls
        if not row["detected"]
    ]

    params, params_command = prepare_params(binary, out_dir)
    compose_paths: list[Path] = []
    for profile in PROFILES:
        path = out_dir / f"compose_profile{profile}.bin"
        path.write_bytes(compose_params(profile))
        compose_paths.append(path)

    metal_source = out_dir / "thin_surface_source_event_probe.metal"
    metal_source.write_text(METAL_SOURCE, encoding="utf-8")
    metallib, build = compile_probe(
        ROOT / "Blackhole",
        out_dir,
        "thin_surface_source_event_probe",
        metal_source,
    )

    runner_source = out_dir / "thin_surface_source_event_probe.swift"
    runner_binary = out_dir / "thin_surface_source_event_probe_runner"
    runner_source.write_text(SWIFT_RUNNER, encoding="utf-8")
    swift_command = [
        "xcrun",
        "swiftc",
        "-O",
        "-parse-as-library",
        "-framework",
        "Foundation",
        "-framework",
        "Metal",
        str(runner_source),
        "-o",
        str(runner_binary),
    ]
    run(swift_command, cwd=out_dir, log=out_dir / "swift_compile.log")
    raw = run_probe(
        runner_binary,
        metallib,
        params,
        compose_paths,
        out_dir,
        "production",
    )
    rows = unpack_rows(raw)
    runtime_failures, runtime = runtime_metrics(rows)

    # Executed negative control: remove the FC0 zero-noise guard in a private
    # include tree. The transfer-lane scenario must then change the zero-cloud
    # source lane, proving that the byte/numeric detector is live.
    mutated_include = out_dir / "mutated_include"
    if mutated_include.exists():
        shutil.rmtree(mutated_include)
    mutated_include.mkdir(parents=True)
    shutil.copy2(
        ROOT / "Blackhole/integral.metal",
        mutated_include / "integral.metal",
    )
    shutil.copytree(ROOT / "Blackhole/Metal", mutated_include / "Metal")
    mutated_spectrum = mutated_include / "Metal/spectrum_visible.metal"
    mutation_anchor = "if (FC_PHYSICS_MODE != 0u && abs(n) < 1e-6"
    mutated_text = mutated_spectrum.read_text(encoding="utf-8")
    if mutation_anchor not in mutated_text:
        raise RuntimeError("runtime mutation anchor is missing")
    mutated_spectrum.write_text(
        mutated_text.replace(
            mutation_anchor,
            "if (abs(n) < 1e-6",
            1,
        ),
        encoding="utf-8",
    )
    mutated_metallib, mutated_build = compile_probe(
        mutated_include,
        out_dir,
        "thin_surface_source_event_probe_mutated",
        metal_source,
    )
    mutated_raw = run_probe(
        runner_binary,
        mutated_metallib,
        params,
        compose_paths,
        out_dir,
        "mutated",
    )
    mutated_rows = unpack_rows(mutated_raw)
    mutated_runtime_failures, _ = runtime_metrics(mutated_rows)
    runtime_negative_detected = any(
        "transfer_lanes" in failure for failure in mutated_runtime_failures
    )
    if not runtime_negative_detected:
        runtime_failures.append(
            "executed zero-noise transfer-lane negative control was not detected"
        )

    failures = (
        static_failures
        + negative_failures
        + runtime_failures
    )
    report = {
        "schema": "thin_surface_source_event_invariance_v1",
        "passed": not failures,
        "status": "PASS" if not failures else "FAIL",
        "contract": {
            "profiles": list(PROFILES),
            "fastLight": (
                "local procedural source uses only refined (r,phi,z), "
                "P.diskFlowTime, and source parameters"
            ),
            "slowLight": (
                "signed rec.ct is consumed only by the separate admitted "
                "observer event-time mapping"
            ),
            "precisionCloud": (
                "compose-time Euclidean LOS resampling is explicit "
                "analysisMode=2 surrogate only"
            ),
        },
        "staticChecks": static_checks,
        "staticNegativeControls": negative_controls,
        "runtime": runtime,
        "runtimeRows": rows,
        "runtimeNegativeControlDetected": runtime_negative_detected,
        "failures": failures,
        "build": build,
        "mutatedBuild": mutated_build,
        "paramsCommand": params_command,
        "binary": {
            "path": str(binary),
            "sha256": sha256(binary),
        },
        "sources": {
            name: {"path": str(path), "sha256": sha256(path),
                   **({"fragmentSha256": trace_fragment_hashes(path)}
                      if path.name == "volume_rt.metal" else {})}
            for name, path in SOURCES.items()
        },
        "artifacts": {
            "params": str(params),
            "runner": str(runner_binary),
            "runnerSha256": sha256(runner_binary),
        },
        "abiChanged": False,
        "scientificPromotion": False,
        "limitations": [
            "Profiles 2--4 remain phenomenological source models.",
            "The admitted slow-light production route currently applies only "
            "its separately validated signed-time fixture, not time-evolving "
            "procedural profiles 2--4.",
            "The explicit precision-cloud LOS marcher remains a Euclidean "
            "visual surrogate and is not a covariant transfer solver.",
        ],
    }
    report_path = out_dir / "thin_surface_source_event_invariance.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "profiles": list(PROFILES),
                "scenarios": list(SCENARIOS),
                "staticChecks": (
                    f"{sum(static_checks.values())}/{len(static_checks)}"
                ),
                "staticNegativeControls": (
                    f"{sum(bool(row['detected']) for row in negative_controls)}"
                    f"/{len(negative_controls)}"
                ),
                "runtimeByteIdentical": all(
                    metric["byteIdentical"]
                    for metric in runtime.values()
                ),
                "runtimeNegativeControlDetected": runtime_negative_detected,
                "report": str(report_path),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
