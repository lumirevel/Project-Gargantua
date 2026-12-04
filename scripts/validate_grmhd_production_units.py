#!/usr/bin/env python3
"""GRMHD-UNITS-2 production Swift/Metal scale-bridge validation."""

from __future__ import annotations

from metal_trace_source import read_source

import argparse
import hashlib
import importlib.util
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PRIMITIVE_VALIDATOR = ROOT / "scripts" / "validate_grmhd_primitive_vectors.py"
VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
GRMHD_METAL = ROOT / "Blackhole" / "Metal" / "VolumeTransport" / "grmhd.metal"
GR_MATH = ROOT / "Blackhole" / "Metal" / "gr_math.metal"
TRACE_TILE = ROOT / "Blackhole" / "Sources" / "Render" / "Trace" / "RenderTraceTile.swift"
ABI_SWIFT = ROOT / "Blackhole" / "Sources" / "Core" / "ABI" / "PackedParams.swift"
RENDERER_SWIFT = ROOT / "Blackhole" / "Sources" / "Render" / "Support" / "Renderer.swift"
PARAMS_BUILDER = ROOT / "Blackhole" / "Sources" / "Params" / "ParamsBuilder.swift"
RUN_PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"

COLLISION64 = struct.Struct("<IffI4f4f4f")
TERMINAL_NAMES = (
    "unset",
    "diskHit",
    "horizonCapture",
    "outerEscape",
    "invalidState",
    "stepLimit",
    "adaptiveRejectLimit",
)
GRMHD_ERGOREGION_POLICY_MESSAGE = (
    "Kerr geodesics support this ergoregion observer, but the current GRMHD "
    "volumetric transfer is not a covariant signed-q_t photon-fluid law; "
    "move the observer outside the stationary-limit surface or use a "
    "validated thin/thick surface source"
)
FIXTURE_SOURCE_SPIN = 0.7


METAL_BASIS_PROBE_RUNNER = r'''import Foundation
import Metal

struct UnitsV1 {
    var header: SIMD4<UInt32>
    var scales0: SIMD4<Float>
    var scales1: SIMD4<Float>
    var inputs: SIMD4<Float>
    var provenanceHash0: SIMD4<UInt32>
    var provenanceHash1: SIMD4<UInt32>
}

struct ReadbackV1 {
    var header: SIMD4<UInt32>
    var scales0: SIMD4<Float>
    var scales1: SIMD4<Float>
    var inputs: SIMD4<Float>
    var provenanceHash0: SIMD4<UInt32>
    var provenanceHash1: SIMD4<UInt32>
    var consumedScales: SIMD4<Float>
}

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 2 else { die("usage: runner default.metallib") }
guard MemoryLayout<UnitsV1>.stride == 96, MemoryLayout<ReadbackV1>.stride == 112,
      let device = MTLCreateSystemDefaultDevice(), let queue = device.makeCommandQueue() else {
    die("Metal unavailable or probe ABI mismatch")
}

do {
    let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
    guard let function = library.makeFunction(name: "readGRMHDPhysicalUnitsV1") else {
        die("readGRMHDPhysicalUnitsV1 unavailable")
    }
    let pipeline = try device.makeComputePipelineState(function: function)
    let required: UInt32 = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 5) | (1 << 6)
    func make(_ basis: UInt32) -> UnitsV1 {
        let direct = basis == (1 << 9) || basis == (1 << 10)
        return UnitsV1(
            header: SIMD4<UInt32>(1, 96, required | basis, 1),
            scales0: SIMD4<Float>(2, 3, 4, 5),
            scales1: SIMD4<Float>(6, 7, direct ? 0 : 8, direct ? 0 : 9),
            inputs: SIMD4<Float>(1, direct ? 0 : 2, direct ? 0 : 0.1, 1),
            provenanceHash0: SIMD4<UInt32>(1, 0, 0, 0),
            provenanceHash1: .zero
        )
    }
    func dispatch(_ original: UnitsV1) throws -> ReadbackV1 {
        var input = original
        guard let inputBuffer = device.makeBuffer(
            bytes: &input, length: MemoryLayout<UnitsV1>.stride, options: .storageModeShared
        ), let output = device.makeBuffer(
            length: MemoryLayout<ReadbackV1>.stride, options: .storageModeShared
        ), let command = queue.makeCommandBuffer(),
           let encoder = command.makeComputeCommandEncoder() else {
            die("Metal probe allocation failed")
        }
        memset(output.contents(), 0, output.length)
        encoder.setComputePipelineState(pipeline)
        encoder.setBuffer(inputBuffer, offset: 0, index: 0)
        encoder.setBuffer(output, offset: 0, index: 1)
        encoder.dispatchThreads(
            MTLSize(width: 1, height: 1, depth: 1),
            threadsPerThreadgroup: MTLSize(width: 1, height: 1, depth: 1)
        )
        encoder.endEncoding()
        command.commit()
        command.waitUntilCompleted()
        guard command.status == .completed else {
            die("Metal probe command failed: \(String(describing: command.error))")
        }
        return output.contents().load(as: ReadbackV1.self)
    }

    var cases: [String: UnitsV1] = [
        "valid_mdot": make(1 << 8),
        "valid_rho0": make(1 << 9),
        "valid_m_unit": make(1 << 10),
    ]
    var badMdot = make(1 << 8)
    badMdot.scales1.z = 0
    cases["tampered_mdot_missing_mdot"] = badMdot
    var badRho0 = make(1 << 9)
    badRho0.inputs.y = 0.02
    cases["tampered_rho0_nonzero_mdot_code"] = badRho0
    var badMUnit = make(1 << 10)
    badMUnit.header.z |= (1 << 9)
    cases["tampered_m_unit_multiple_basis_bits"] = badMUnit

    var diagnostic = make(1 << 8)
    diagnostic.header = SIMD4<UInt32>(1, 96, (1 << 0) | (1 << 5), 0)
    diagnostic.scales1 = SIMD4<Float>(1, 1, 1, 1)
    diagnostic.inputs = SIMD4<Float>(1, 1, 1, 0.7)
    diagnostic.provenanceHash0 = .zero
    cases["valid_uncalibrated_diagnostic"] = diagnostic

    var result: [String: Any] = [:]
    for name in cases.keys.sorted() {
        let value = try dispatch(cases[name]!)
        result[name] = [
            "flags": value.header.z,
            "consumedScales": [
                value.consumedScales.x, value.consumedScales.y,
                value.consumedScales.z, value.consumedScales.w,
            ],
        ]
    }
    let data = try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data("\n".utf8))
} catch {
    die("Metal basis probe failed: \(error)")
}
'''


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"failed to import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(
    command: list[str],
    *,
    timeout: float = 180.0,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=timeout,
        env=env,
    )


def _close(actual: float, expected: float, rel: float = 4.0e-6) -> bool:
    return (
        math.isfinite(actual)
        and math.isfinite(expected)
        and math.isclose(actual, expected, rel_tol=rel, abs_tol=0.0)
    )


def _vector_close(actual: Any, expected: list[float], rel: float = 4.0e-6) -> bool:
    return (
        isinstance(actual, list)
        and len(actual) == len(expected)
        and all(_close(float(a), float(b), rel=rel) if b != 0.0 else float(a) == 0.0
                for a, b in zip(actual, expected))
    )


def _build_binary(derived_data: Path) -> Path:
    proc = _run(
        [
            "xcodebuild",
            "-project",
            "Blackhole.xcodeproj",
            "-scheme",
            "Blackhole",
            "-configuration",
            "Release",
            "-derivedDataPath",
            str(derived_data),
            "CODE_SIGNING_ALLOWED=NO",
            "build",
        ],
        timeout=900.0,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Release build failed\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}")
    binary = derived_data / "Build" / "Products" / "Release" / "Blackhole"
    if not binary.is_file():
        raise RuntimeError(f"Release binary missing: {binary}")
    return binary


def _builder_extra(mass_kg: float, mdot_kg_s: float) -> list[str]:
    return [
        "--primitive-vector-mode",
        "exact",
        "--source-fidelity-policy",
        "source-faithful",
        "--physical-units",
        "calibrated",
        "--black-hole-mass-kg",
        f"{mass_kg:.17g}",
        "--target-mdot-kg-s",
        f"{mdot_kg_s:.17g}",
        "--eddington-efficiency",
        "0.1",
        "--mdot-code",
        "0.02",
        "--mdot-code-provenance",
        "GRMHD-UNITS-2 fixture: time-averaged inward horizon mass flux",
        "--composition",
        "fully-ionized-h-he",
        "--hydrogen-mass-fraction",
        "1.0",
        "--electron-model",
        "eht-r-beta-v1",
        "--electron-r-low",
        "1",
        "--electron-r-high",
        "20",
        "--adiabatic-gamma",
        "1.3333333333333333",
    ]


def _builder_direct_extra(mass_kg: float, option: str, value: float) -> list[str]:
    return [
        "--primitive-vector-mode",
        "exact",
        "--source-fidelity-policy",
        "source-faithful",
        "--physical-units",
        "calibrated",
        "--black-hole-mass-kg",
        f"{mass_kg:.17g}",
        option,
        f"{value:.17g}",
        "--composition",
        "fully-ionized-h-he",
        "--hydrogen-mass-fraction",
        "1.0",
        "--electron-model",
        "eht-r-beta-v1",
        "--electron-r-low",
        "1",
        "--electron-r-high",
        "20",
        "--adiabatic-gamma",
        "1.3333333333333333",
    ]


def _render_readback(
    binary: Path,
    case_dir: Path,
    mass_kg: float,
    readback_path: Path,
    *,
    metadata_path: Path | None = None,
    extra_args: list[str] | None = None,
) -> tuple[subprocess.CompletedProcess[str], float]:
    metadata_path = metadata_path or case_dir / "meta.json"
    output = readback_path.with_suffix(".collisions.bin")
    environment = dict(os.environ)
    environment.pop("BH_METALLIB_PATH", None)
    environment["BH_TRACE_PIPELINES"] = "1"
    started = time.perf_counter()
    command = [
            str(binary),
            "--width",
            "8",
            "--height",
            "8",
            "--preset",
            "fast",
            "--disk-mode",
            "grmhd",
            "--grmhd-covariant-transfer",
            "off",
            "--disk-vol0",
            str(case_dir / "vol0.bin"),
            "--disk-vol1",
            str(case_dir / "vol1.bin"),
            "--disk-meta",
            str(metadata_path),
            "--disk-volume-r",
            "7",
            "--disk-volume-phi",
            "8",
            "--disk-volume-z",
            "5",
            "--bh-mass",
            f"{mass_kg:.17g}",
            "--metric",
            "kerr",
            "--spin",
            f"{FIXTURE_SOURCE_SPIN:.17g}",
            "--maxSteps",
            "1",
            "--debug",
            "--output",
            str(output),
            "--grmhd-units-readback",
            str(readback_path),
        ]
    command.extend(extra_args or [])
    proc = _run(
        command,
        timeout=30.0,
        env=environment,
    )
    return proc, time.perf_counter() - started


def _render_grmhd_policy_case(
    binary: Path,
    case_dir: Path,
    mass_kg: float,
    output_path: Path,
    camera_rs: tuple[float, float, float],
) -> tuple[subprocess.CompletedProcess[str], float, list[str]]:
    environment = dict(os.environ)
    environment.pop("BH_METALLIB_PATH", None)
    command = [
        str(binary),
        "--width", "8",
        "--height", "8",
        "--preset", "fast",
        "--disk-mode", "grmhd",
        "--grmhd-covariant-transfer", "off",
        "--disk-vol0", str(case_dir / "vol0.bin"),
        "--disk-vol1", str(case_dir / "vol1.bin"),
        "--disk-meta", str(case_dir / "meta.json"),
        "--disk-volume-r", "7",
        "--disk-volume-phi", "8",
        "--disk-volume-z", "5",
        "--bh-mass", f"{mass_kg:.17g}",
        "--metric", "kerr",
        "--spin", f"{FIXTURE_SOURCE_SPIN:.17g}",
        "--camX", f"{camera_rs[0]:.17g}",
        "--camY", f"{camera_rs[1]:.17g}",
        "--camZ", f"{camera_rs[2]:.17g}",
        "--fov", "58",
        "--observer-frame", "zamo",
        "--presentation-mode", "scientific",
        "--look", "linear",
        "--debug",
        "--output", str(output_path),
        "--maxSteps", "6400",
        "--h", "0.01",
    ]
    started = time.perf_counter()
    proc = _run(command, timeout=60.0, env=environment)
    return proc, time.perf_counter() - started, command


def _camera_event_bl(camera_rs: tuple[float, float, float]) -> tuple[float, float, float]:
    # Renderer camera factors are in r_s=2M.  Return BL (r/M, theta, phi).
    x, y, z = (2.0 * value for value in camera_rs)
    r = math.sqrt(x * x + y * y + z * z)
    return r, math.acos(max(-1.0, min(1.0, z / r))), math.atan2(y, x)


def _kerr_gtt(r: float, theta: float, spin: float) -> float:
    sigma = r * r + spin * spin * math.cos(theta) ** 2
    return -(1.0 - 2.0 * r / sigma)


def _collision64_summary(path: Path, expected_records: int) -> dict[str, Any]:
    payload = path.read_bytes() if path.is_file() else b""
    byte_count_ok = len(payload) == expected_records * COLLISION64.size
    rows = list(COLLISION64.iter_unpack(payload)) if byte_count_ok else []
    counts = {name: 0 for name in TERMINAL_NAMES}
    unknown_status_count = 0
    finite = True
    hit_flags_valid = True
    hit_count = 0
    for row in rows:
        hit = int(row[0])
        status = int(row[3])
        hit_flags_valid = hit_flags_valid and hit in (0, 1)
        hit_count += int(hit != 0)
        if 0 <= status < len(TERMINAL_NAMES):
            counts[TERMINAL_NAMES[status]] += 1
        else:
            unknown_status_count += 1
        floats = (float(row[1]), float(row[2]), *(float(value) for value in row[4:]))
        finite = finite and all(math.isfinite(value) for value in floats)
    return {
        "bytes": len(payload),
        "stride": COLLISION64.size,
        "recordCount": len(rows),
        "byteCountValid": byte_count_ok,
        "allFloatFieldsFinite": finite and byte_count_ok,
        "hitFlagsValid": hit_flags_valid and byte_count_ok,
        "radiativeContributionHitCount": hit_count,
        "terminalCounts": counts,
        "unknownTerminalCount": unknown_status_count,
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _has_terminal_ledger_message(text: str) -> bool:
    lowered = text.lower()
    return "ray terminal ledger" in lowered or "terminal-ledger" in lowered


def _run_metal_basis_probe(metallib: Path, out_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    source = out_dir / "grmhd_units_basis_probe.swift"
    executable = out_dir / "grmhd_units_basis_probe"
    source.write_text(METAL_BASIS_PROBE_RUNNER, encoding="utf-8")
    sdk_proc = _run(["xcrun", "--sdk", "macosx", "--show-sdk-path"], timeout=30.0)
    sdk_path = sdk_proc.stdout.strip()
    compile_proc = _run(
        [
            "xcrun", "swiftc", "-sdk", sdk_path, str(source), "-O", "-framework", "Foundation",
            "-framework", "Metal", "-o", str(executable),
        ],
        timeout=120.0,
    ) if sdk_proc.returncode == 0 and sdk_path else sdk_proc
    run_proc = _run([str(executable), str(metallib)], timeout=30.0) if compile_proc.returncode == 0 else None
    payload: dict[str, Any] = {}
    if run_proc is not None and run_proc.returncode == 0:
        try:
            payload = json.loads(run_proc.stdout)
        except json.JSONDecodeError:
            payload = {}
    evidence = {
        "compileReturnCode": compile_proc.returncode,
        "sdkPath": sdk_path,
        "sdkDiscoveryStderr": sdk_proc.stderr,
        "compileStdout": compile_proc.stdout,
        "compileStderr": compile_proc.stderr,
        "runReturnCode": run_proc.returncode if run_proc is not None else None,
        "runStdout": run_proc.stdout if run_proc is not None else "",
        "runStderr": run_proc.stderr if run_proc is not None else "",
    }
    return payload, evidence


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="/private/tmp/bh_grmhd_production_units")
    parser.add_argument("--derived-data", default="/private/tmp/BlackholeDD_grmhd_production_units")
    parser.add_argument("--binary", default="")
    parser.add_argument("--no-build", action="store_true")
    args = parser.parse_args()
    out_dir = Path(args.out_dir).expanduser().resolve()
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.binary:
        binary = Path(args.binary).expanduser().resolve()
    elif args.no_build:
        binary = Path(args.derived_data).expanduser().resolve() / "Build" / "Products" / "Release" / "Blackhole"
    else:
        binary = _build_binary(Path(args.derived_data).expanduser().resolve())
    if not binary.is_file():
        raise SystemExit(f"missing binary: {binary}")
    metallib = binary.with_name("default.metallib")
    if not metallib.is_file():
        raise SystemExit(f"missing sibling Metal library: {metallib}")
    binary_sha256 = _sha256(binary)
    metallib_sha256 = _sha256(metallib)

    primitive = _load(PRIMITIVE_VALIDATOR, "grmhd_units2_primitive")
    fixture = out_dir / "synthetic_fmks.h5"
    primitive._write_fixture(fixture)
    cases = {
        "base": (1.0e38, 1.0e20),
        "mass10": (1.0e39, 1.0e20),
        "mdot100": (1.0e38, 1.0e22),
    }
    details: dict[str, Any] = {
        "binary": str(binary),
        "product": {
            "binary": str(binary),
            "binarySHA256": binary_sha256,
            "metallib": str(metallib),
            "metallibSHA256": metallib_sha256,
        },
        "cases": {},
    }
    checks: dict[str, bool] = {}
    readbacks: dict[str, dict[str, Any]] = {}
    readback_isolation: dict[str, bool] = {}
    metal_basis_probe, metal_basis_evidence = _run_metal_basis_probe(metallib, out_dir)
    physical_consumed = [4.0, 5.0, 6.0, 2.0]
    checks["metal_accepts_exactly_one_valid_normalization_basis"] = all(
        _vector_close(
            metal_basis_probe.get(name, {}).get("consumedScales"),
            physical_consumed,
        )
        for name in ("valid_mdot", "valid_rho0", "valid_m_unit")
    )
    checks["metal_basis_tampers_fail_closed_without_legacy_fallback"] = all(
        _vector_close(
            metal_basis_probe.get(name, {}).get("consumedScales"),
            [0.0, 0.0, 0.0, 0.0],
        )
        for name in (
            "tampered_mdot_missing_mdot",
            "tampered_rho0_nonzero_mdot_code",
            "tampered_m_unit_multiple_basis_bits",
        )
    )
    checks["metal_uncalibrated_diagnostic_fallback_is_preserved"] = _vector_close(
        metal_basis_probe.get("valid_uncalibrated_diagnostic", {}).get("consumedScales"),
        [1.0e8, 1.0, 1.0, 0.5],
    )
    details["metalNormalizationBasisProbe"] = {
        "results": metal_basis_probe,
        "execution": metal_basis_evidence,
    }

    for name, (mass_kg, mdot_kg_s) in cases.items():
        case_dir = out_dir / name
        meta = primitive._run_builder(fixture, case_dir, _builder_extra(mass_kg, mdot_kg_s))
        readback_path = case_dir / "metal_readback.json"
        proc, elapsed = _render_readback(binary, case_dir, mass_kg, readback_path)
        report = json.loads(readback_path.read_text(encoding="utf-8")) if readback_path.is_file() else {}
        readbacks[name] = report
        collision_output = readback_path.with_suffix(".collisions.bin")
        collision_metadata = Path(str(collision_output) + ".json")
        pipeline_trace = [
            line for line in proc.stderr.splitlines()
            if line.startswith("pipeline-")
        ]
        product_stable = (
            _sha256(binary) == binary_sha256
            and _sha256(metallib) == metallib_sha256
        )
        isolated = (
            elapsed < 30.0
            and "pipeline-policy scientificLinear=true" in proc.stderr
            and "pipeline-start composeBHScientificLinear" in proc.stderr
            and "pipeline-start composeBH\n" not in proc.stderr
            and f"sha256={metallib_sha256}" in proc.stdout
            and not _has_terminal_ledger_message(proc.stderr)
            and not collision_output.exists()
            and not collision_metadata.exists()
            and product_stable
        )
        readback_isolation[name] = isolated
        metadata_bytes = (case_dir / "meta.json").read_bytes()
        expected_hash = hashlib.sha256(metadata_bytes).hexdigest()
        units = meta["physicalUnitsV1"]
        derived = units["derived"]
        scales = report.get("scales", {})
        consumed = report.get("metalConsumedUnitInputs", {})
        case_ok = (
            proc.returncode == 0
            and report.get("status") == "PASS"
            and report.get("schema") == "grmhdPhysicalUnitsMetalReadbackV1"
            and report.get("traceBinding") == "GRMHDPhysicalUnitsV1/96-byte/buffer5"
            and report.get("calibrated") is True
            and report.get("normalizationBasis") == "mdot-derived"
            and report.get("normalizationBasisFlag") == (1 << 8)
            and report.get("normalizationBasisMask") == ((1 << 8) | (1 << 9) | (1 << 10))
            and report.get("unavailableQuantityEncoding") == "exact-binary32-zero-v1"
            and report.get("sampledPrimitiveFieldRepresentationExact") is False
            and units.get("rendererNormalizationBasisFlag") == (1 << 8)
            and units.get("inputs", {}).get("normalizationBasis") == "mdot-derived"
            and report.get("absoluteFluxClaimAllowed") is False
            and report.get("covariantTransferRequested") == "off"
            and report.get("covariantTransferEnabled") is False
            and report.get("covariantTransferStatus") == "explicit-off"
            and report.get("metalFunctionConstantCovariantGRMHDRT") == 0
            and report.get("metadataSHA256") == expected_hash
            and _close(scales.get("rgM", math.nan), derived["gravitationalRadiusM"])
            and _close(scales.get("tgS", math.nan), derived["gravitationalTimeS"])
            and _close(scales.get("rho0GPerCm3", math.nan), derived["densityScaleGPerCm3"])
            and _close(scales.get("b0Gauss", math.nan), derived["magneticScaleGauss"])
            and _close(scales.get("ne0PerCm3", math.nan), derived["electronNumberScalePerCm3"])
            and _close(scales.get("mdotGPerS", math.nan), derived["physicalMdotGPerS"])
            and _close(scales.get("mdotEddRatio", math.nan), derived["physicalMdotEddRatio"])
            and _close(scales.get("mdotCode", math.nan), units["inputs"]["mdotCode"])
            and _close(scales.get("eta", math.nan), units["inputs"]["radiativeEfficiencyEta"])
            and _close(consumed.get("rhoCode1ToGPerCm3", math.nan), scales.get("rho0GPerCm3", math.nan))
            and _close(consumed.get("bCode1ToGaussAvailable", math.nan), scales.get("b0Gauss", math.nan))
            and _close(consumed.get("neCode1ToPerCm3Available", math.nan), scales.get("ne0PerCm3", math.nan))
            and _close(consumed.get("coordinateLength1RgToM", math.nan), scales.get("rgM", math.nan))
        )
        checks[f"{name}_strict_metadata_reaches_metal_buffer5"] = case_ok
        details["cases"][name] = {
            "massKg": mass_kg,
            "mdotKgPerS": mdot_kg_s,
            "returnCode": proc.returncode,
            "elapsedSeconds": elapsed,
            "stderr": proc.stderr,
            "pipelineTrace": pipeline_trace,
            "readbackOnlyIsolation": {
                "genericComposeCompiled": "pipeline-start composeBH\n" in proc.stderr,
                "siblingMetallibDigestReported": f"sha256={metallib_sha256}" in proc.stdout,
                "collisionOutputExists": collision_output.exists(),
                "collisionMetadataExists": collision_metadata.exists(),
                "terminalLedgerMessagePresent": _has_terminal_ledger_message(proc.stderr),
                "productPairStableAfterProcess": product_stable,
                "driverCacheState": "uncontrolled-fresh-process",
            },
            "metadataPhysicalUnits": units,
            "readback": report,
        }

    checks["readback_only_gpu_probe_isolated_and_bounded"] = all(readback_isolation.values())

    direct_mass_kg = 1.0e38
    direct_rho0 = 2.5e-18
    rg_cm = 6.67430e-8 * (direct_mass_kg * 1.0e3) / (2.99792458e10**2)
    direct_mass_unit = direct_rho0 * rg_cm**3
    direct_cases = {
        "direct_rho0": ("--rho0-g-cm3", direct_rho0, "direct-density-scale"),
        "direct_mass_unit": ("--m-unit-g", direct_mass_unit, "direct-mass-unit"),
    }
    direct_dirs: dict[str, Path] = {}
    direct_null_fields = (
        "eddingtonMdotGPerS",
        "physicalMdotGPerS",
        "physicalMdotKgPerS",
        "physicalMdotEddRatio",
    )
    for name, (option, value, target_kind) in direct_cases.items():
        case_dir = out_dir / name
        direct_dirs[name] = case_dir
        meta = primitive._run_builder(
            fixture,
            case_dir,
            _builder_direct_extra(direct_mass_kg, option, value),
        )
        readback_path = case_dir / "metal_readback.json"
        proc, elapsed = _render_readback(binary, case_dir, direct_mass_kg, readback_path)
        report = json.loads(readback_path.read_text(encoding="utf-8")) if readback_path.is_file() else {}
        collision_output = readback_path.with_suffix(".collisions.bin")
        collision_metadata = Path(str(collision_output) + ".json")
        product_stable = _sha256(binary) == binary_sha256 and _sha256(metallib) == metallib_sha256
        direct_isolated = (
            elapsed < 30.0
            and "pipeline-policy scientificLinear=true" in proc.stderr
            and "pipeline-start composeBHScientificLinear" in proc.stderr
            and "pipeline-start composeBH\n" not in proc.stderr
            and f"sha256={metallib_sha256}" in proc.stdout
            and not _has_terminal_ledger_message(proc.stderr)
            and not collision_output.exists()
            and not collision_metadata.exists()
            and product_stable
        )
        units = meta["physicalUnitsV1"]
        inputs = units["inputs"]
        derived = units["derived"]
        scales = report.get("scales", {})
        consumed = report.get("metalConsumedUnitInputs", {})
        expected_hash = hashlib.sha256((case_dir / "meta.json").read_bytes()).hexdigest()
        checks[f"{name}_strict_direct_scale_reaches_metal_buffer5"] = (
            proc.returncode == 0
            and report.get("status") == "PASS"
            and report.get("calibrated") is True
            and report.get("normalizationBasis") == target_kind
            and report.get("normalizationBasisFlag")
            == ((1 << 9) if target_kind == "direct-density-scale" else (1 << 10))
            and report.get("normalizationBasisMask") == ((1 << 8) | (1 << 9) | (1 << 10))
            and report.get("unavailableQuantityEncoding") == "exact-binary32-zero-v1"
            and report.get("sampledPrimitiveFieldRepresentationExact") is False
            and report.get("metadataSHA256") == expected_hash
            and inputs.get("targetKind") == target_kind
            and inputs.get("normalizationBasis") == target_kind
            and units.get("rendererNormalizationBasisFlag")
            == ((1 << 9) if target_kind == "direct-density-scale" else (1 << 10))
            and inputs.get("targetMdotKgPerS") is None
            and inputs.get("targetMdotEdd") is None
            and inputs.get("radiativeEfficiencyEta") is None
            and inputs.get("mdotCode") is None
            and not str(inputs.get("mdotCodeProvenance", "")).strip()
            and all(derived.get(key) is None for key in direct_null_fields)
            and units.get("absoluteMdotClaimAllowed") is False
            and units.get("absoluteFluxClaimAllowed") is False
            and units.get("scientificPromotionAllowed") is False
            and _close(derived["densityScaleGPerCm3"], direct_rho0)
            and _close(derived["massUnitG"], direct_mass_unit)
            and _close(scales.get("rho0GPerCm3", math.nan), direct_rho0)
            and _close(scales.get("b0Gauss", math.nan), derived["magneticScaleGauss"])
            and _close(scales.get("ne0PerCm3", math.nan), derived["electronNumberScalePerCm3"])
            and scales.get("mdotGPerS") == 0.0
            and scales.get("mdotEddRatio") == 0.0
            and scales.get("mdotCode") == 0.0
            and scales.get("eta") == 0.0
            and _close(consumed.get("rhoCode1ToGPerCm3", math.nan), direct_rho0)
            and _close(consumed.get("coordinateLength1RgToM", math.nan), derived["gravitationalRadiusM"])
        )
        details["cases"][name] = {
            "massKg": direct_mass_kg,
            "normalizationOption": option,
            "normalizationValue": value,
            "returnCode": proc.returncode,
            "elapsedSeconds": elapsed,
            "stderr": proc.stderr,
            "metadataPhysicalUnits": units,
            "readback": report,
            "readbackOnlyIsolation": {
                "genericComposeCompiled": "pipeline-start composeBH\n" in proc.stderr,
                "siblingMetallibDigestReported": f"sha256={metallib_sha256}" in proc.stdout,
                "collisionOutputExists": collision_output.exists(),
                "collisionMetadataExists": collision_metadata.exists(),
                "terminalLedgerMessagePresent": _has_terminal_ledger_message(proc.stderr),
                "productPairStableAfterProcess": product_stable,
                "isolated": direct_isolated,
            },
        }

    basis_metadata_tampers = (
        ("mdot", out_dir / "base", cases["base"][0], 1 << 9),
        ("rho0", direct_dirs["direct_rho0"], direct_mass_kg, 1 << 8),
        ("m_unit", direct_dirs["direct_mass_unit"], direct_mass_kg, (1 << 9) | (1 << 10)),
    )
    for label, case_dir, mass_kg, tampered_flag in basis_metadata_tampers:
        metadata = json.loads((case_dir / "meta.json").read_text(encoding="utf-8"))
        metadata["physicalUnitsV1"]["rendererNormalizationBasisFlag"] = tampered_flag
        meta_path = out_dir / f"tampered_{label}_normalization_basis_flag.json"
        meta_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        readback_path = out_dir / f"must_not_write_{label}_basis_readback.json"
        proc, _ = _render_readback(
            binary, case_dir, mass_kg, readback_path, metadata_path=meta_path
        )
        checks[f"tampered_{label}_normalization_basis_metadata_fails_closed"] = (
            proc.returncode != 0
            and "normalization-basis flag disagrees with targetKind" in proc.stderr
            and not readback_path.exists()
        )
        details[f"tampered_{label}_normalization_basis"] = {
            "declaredFlag": tampered_flag,
            "returnCode": proc.returncode,
            "stderr": proc.stderr,
            "metadata": str(meta_path),
        }

    direct_base_dir = direct_dirs["direct_rho0"]
    direct_original_meta = json.loads((direct_base_dir / "meta.json").read_text(encoding="utf-8"))
    direct_tamper_cases: dict[str, tuple[dict[str, Any], str]] = {}
    direct_rho_tamper = json.loads(json.dumps(direct_original_meta))
    direct_rho_tamper["physicalUnitsV1"]["derived"]["densityScaleGPerCm3"] *= 2.0
    direct_tamper_cases["rho0_equation"] = (direct_rho_tamper, "independent host recomputation")
    direct_mdot_tamper = json.loads(json.dumps(direct_original_meta))
    direct_mdot_tamper["physicalUnitsV1"]["inputs"]["targetMdotKgPerS"] = 1.0e20
    direct_tamper_cases["mixed_mdot"] = (direct_mdot_tamper, "mixed or claimed Mdot state")
    direct_claim_tamper = json.loads(json.dumps(direct_original_meta))
    direct_claim_tamper["physicalUnitsV1"]["absoluteMdotClaimAllowed"] = True
    direct_tamper_cases["absolute_mdot_claim"] = (direct_claim_tamper, "mixed or claimed Mdot state")
    direct_promotion_tamper = json.loads(json.dumps(direct_original_meta))
    direct_promotion_tamper["physicalUnitsV1"]["scientificPromotionAllowed"] = True
    direct_tamper_cases["scientific_promotion"] = (direct_promotion_tamper, "mixed or claimed Mdot state")
    direct_derived_mdot_tamper = json.loads(json.dumps(direct_original_meta))
    direct_derived_mdot_tamper["physicalUnitsV1"]["derived"]["physicalMdotGPerS"] = 1.0
    direct_tamper_cases["derived_mdot"] = (direct_derived_mdot_tamper, "mixed or claimed Mdot state")
    for name, (metadata, expected_error) in direct_tamper_cases.items():
        meta_path = out_dir / f"tampered_direct_{name}.json"
        meta_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        readback_path = out_dir / f"must_not_write_direct_{name}.json"
        proc, _ = _render_readback(
            binary,
            direct_base_dir,
            direct_mass_kg,
            readback_path,
            metadata_path=meta_path,
        )
        checks[f"tampered_direct_{name}_fails_closed"] = (
            proc.returncode != 0
            and expected_error in proc.stderr
            and not readback_path.exists()
        )
        details[f"tampered_direct_{name}"] = {
            "returnCode": proc.returncode,
            "stderr": proc.stderr,
            "metadata": str(meta_path),
        }

    base_dir = out_dir / "base"
    inside_camera = (0.9, 0.0, 0.04)
    inside_r, inside_theta, inside_phi = _camera_event_bl(inside_camera)
    inside_gtt = _kerr_gtt(inside_r, inside_theta, FIXTURE_SOURCE_SPIN)
    horizon_r = 1.0 + math.sqrt(1.0 - FIXTURE_SOURCE_SPIN**2)
    inside_output = out_dir / "must_not_write_inside_stationary_limit.bin"
    inside_policy, inside_policy_elapsed, inside_command = _render_grmhd_policy_case(
        binary,
        base_dir,
        cases["base"][0],
        inside_output,
        inside_camera,
    )
    inside_artifacts = sorted(
        str(path) for path in out_dir.glob("must_not_write_inside_stationary_limit*")
    )
    expected_policy_stderr = f"error: {GRMHD_ERGOREGION_POLICY_MESSAGE}\n"
    checks["kerr_ergoregion_grmhd_fails_closed_before_output"] = (
        inside_r > horizon_r
        and inside_gtt >= 0.0
        and inside_policy.returncode == 2
        and inside_policy.stderr == expected_policy_stderr
        and inside_policy.stdout == ""
        and not inside_artifacts
    )

    outside_camera = (10.0, 0.0, 3.0)
    outside_r, outside_theta, outside_phi = _camera_event_bl(outside_camera)
    outside_gtt = _kerr_gtt(outside_r, outside_theta, FIXTURE_SOURCE_SPIN)
    outside_output = out_dir / "outside_stationary_limit_smoke.bin"
    outside_policy, outside_policy_elapsed, outside_command = _render_grmhd_policy_case(
        binary,
        base_dir,
        cases["base"][0],
        outside_output,
        outside_camera,
    )
    outside_metadata_path = Path(str(outside_output) + ".json")
    outside_metadata = (
        json.loads(outside_metadata_path.read_text(encoding="utf-8"))
        if outside_metadata_path.is_file()
        else {}
    )
    outside_collision = _collision64_summary(outside_output, 8 * 8)
    outside_metadata_counts = {
        name: int(outside_metadata.get("rayTerminalCounts", {}).get(name, -1))
        for name in TERMINAL_NAMES
    }
    outside_failure_count = sum(
        outside_metadata_counts[name]
        for name in ("unset", "invalidState", "stepLimit", "adaptiveRejectLimit")
    )
    outside_accepted_count = sum(
        outside_metadata_counts[name]
        for name in ("diskHit", "horizonCapture", "outerEscape")
    )
    outside_event = outside_metadata.get("observerEventBL", [])
    outside_event_error = (
        max(
            abs(float(actual) - expected)
            for actual, expected in zip(
                outside_event,
                (0.0, outside_r, outside_theta, outside_phi),
            )
        )
        if len(outside_event) == 4
        else math.inf
    )
    checks["outside_stationary_limit_grmhd_has_complete_finite_terminal_ledger"] = (
        outside_gtt < 0.0
        and outside_policy.returncode == 0
        and outside_metadata_path.is_file()
        and outside_collision["byteCountValid"]
        and outside_collision["allFloatFieldsFinite"]
        and outside_collision["hitFlagsValid"]
        and outside_collision["radiativeContributionHitCount"] > 0
        and outside_collision["unknownTerminalCount"] == 0
        and outside_collision["terminalCounts"] == outside_metadata_counts
        and outside_event_error <= 5.0e-6
        and outside_metadata.get("metric") == "kerr"
        and outside_metadata.get("diskModel") == "grmhd_scalar_rt_v1"
        and outside_metadata.get("observerFrameResolved") == "zamo"
        and outside_metadata.get("rayTerminalExpectedRays") == 64
        and outside_metadata.get("rayTerminalConsistencyFailures") == 0
        and outside_metadata.get("rayTerminalLedgerComplete") is True
        and outside_metadata.get("rayTerminalDiagnosticExemption") == "none"
        and outside_metadata.get("rayTerminalAccountingScope")
            == "collision64-host-scan-one-primary-ray-per-pixel-v1"
        and sum(outside_metadata_counts.values()) == 64
        and outside_accepted_count == 64
        and outside_failure_count == 0
    )

    params_builder_source = PARAMS_BUILDER.read_text(encoding="utf-8")
    guard_start_token = (
        "if diskVolumeGRMHDEnabled && !grmhdCovariantTransfer.enabled &&"
    )
    guard_start = params_builder_source.find(guard_start_token)
    guard_end = params_builder_source.find(
        "if observerWorldlineResolution != nil {", max(guard_start, 0)
    )
    guard_block = (
        params_builder_source[guard_start:guard_end]
        if guard_start >= 0 and guard_end > guard_start
        else ""
    )
    pipeline_source = RUN_PIPELINE.read_text(encoding="utf-8")
    mri_start = pipeline_source.find(
        "mri-shearing-box-disk-v1|mri-shearing-box-disk|mri-shearing-box)"
    )
    mri_end = pipeline_source.find(";;", max(mri_start, 0))
    mri_block = (
        pipeline_source[mri_start:mri_end]
        if mri_start >= 0 and mri_end > mri_start
        else ""
    )
    checks["ergoregion_guard_excludes_mri_shearing_box_thin_atlas_route"] = (
        params_builder_source.count(guard_start_token) == 1
        and "diskVolumeGRMHDEnabled" in guard_block
        and "diskAtlasEnabled" not in guard_block
        and "mri" not in guard_block.lower()
        and "not a covariant signed-q_t photon-fluid law" in guard_block
        and 'set_default_disk_mode "thin"' in mri_block
        and 'append_swift_default --disk-model "atlas"' in mri_block
        and 'append_swift_default --realism-profile "mri-shearing-box-data-v1"'
            in mri_block
    )
    details["kerrErgoregionGRMHDPolicy"] = {
        "scope": (
            "mode-3 volumetric GRMHD only; MRI shearing-box remains the "
            "separate thin+atlas route"
        ),
        "expectedMessage": GRMHD_ERGOREGION_POLICY_MESSAGE,
        "insideStationaryLimit": {
            "command": inside_command,
            "cameraRs": inside_camera,
            "eventBL": [0.0, inside_r, inside_theta, inside_phi],
            "horizonRadiusM": horizon_r,
            "gTT": inside_gtt,
            "returnCode": inside_policy.returncode,
            "elapsedSeconds": inside_policy_elapsed,
            "stdout": inside_policy.stdout,
            "stderr": inside_policy.stderr,
            "createdArtifacts": inside_artifacts,
        },
        "outsideStationaryLimit": {
            "command": outside_command,
            "cameraRs": outside_camera,
            "expectedEventBL": [0.0, outside_r, outside_theta, outside_phi],
            "eventBLError": outside_event_error,
            "gTT": outside_gtt,
            "returnCode": outside_policy.returncode,
            "elapsedSeconds": outside_policy_elapsed,
            "stdout": outside_policy.stdout,
            "stderr": outside_policy.stderr,
            "collision": outside_collision,
            "metadataTerminalCounts": outside_metadata_counts,
            "metadata": str(outside_metadata_path),
        },
        "mriShearingBoxNonScope": {
            "sourceModel": "mri-shearing-box-disk-v1",
            "diskMode": "thin",
            "diskModel": "atlas",
            "realismProfile": "mri-shearing-box-data-v1",
            "guardPredicate": guard_start_token,
        },
    }

    compose_readback_path = out_dir / "compose_route_readback.json"
    nonexistent_hdr = out_dir / "must_not_be_opened.linear32f32"
    compose_route, compose_route_elapsed = _render_readback(
        binary,
        base_dir,
        cases["base"][0],
        compose_readback_path,
        extra_args=["--compose-hdr-in", str(nonexistent_hdr)],
    )
    compose_collision = compose_readback_path.with_suffix(".collisions.bin")
    checks["compose_hdr_route_exits_after_readback_before_compose"] = (
        compose_route.returncode == 0
        and compose_route_elapsed < 30.0
        and compose_readback_path.is_file()
        and not nonexistent_hdr.exists()
        and not compose_collision.exists()
        and not Path(str(compose_collision) + ".json").exists()
        and "compose-only hdr input=" not in compose_route.stdout
        and not _has_terminal_ledger_message(compose_route.stderr)
        and "pipeline-policy scientificLinear=true" in compose_route.stderr
        and "pipeline-start composeBH\n" not in compose_route.stderr
    )
    details["composeHDRReadbackRoute"] = {
        "returnCode": compose_route.returncode,
        "elapsedSeconds": compose_route_elapsed,
        "stdout": compose_route.stdout,
        "stderr": compose_route.stderr,
        "readbackExists": compose_readback_path.exists(),
        "composeInputExists": nonexistent_hdr.exists(),
        "renderOutputExists": compose_collision.exists(),
    }

    serve_readback_path = out_dir / "must_not_write_serve_readback.json"
    serve_route, serve_route_elapsed = _render_readback(
        binary,
        base_dir,
        cases["base"][0],
        serve_readback_path,
        extra_args=["--serve"],
    )
    checks["serve_route_rejects_one_shot_readback_before_gpu_setup"] = (
        serve_route.returncode == 2
        and serve_route_elapsed < 30.0
        and "--serve cannot be combined with --grmhd-units-readback" in serve_route.stderr
        and not serve_readback_path.exists()
        and "metal library policy=" not in serve_route.stdout
        and "pipeline-start" not in serve_route.stderr
    )
    details["serveReadbackRoute"] = {
        "returnCode": serve_route.returncode,
        "elapsedSeconds": serve_route_elapsed,
        "stdout": serve_route.stdout,
        "stderr": serve_route.stderr,
        "readbackExists": serve_readback_path.exists(),
    }

    renderer_source = RENDERER_SWIFT.read_text(encoding="utf-8")
    checks["readback_route_contract_is_explicit_in_renderer"] = (
        renderer_source.count("if !config.grmhdUnitsReadbackPath.isEmpty { return }") == 2
        and "guard config.grmhdUnitsReadbackPath.isEmpty else" in renderer_source
        and "--serve cannot be combined with --grmhd-units-readback" in renderer_source
    )

    b = readbacks["base"]["metalConsumedUnitInputs"]
    m = readbacks["mass10"]["metalConsumedUnitInputs"]
    d = readbacks["mdot100"]["metalConsumedUnitInputs"]
    checks["metal_mass10_scaling"] = all(
        (
            _close(m["coordinateLength1RgToM"] / b["coordinateLength1RgToM"], 10.0),
            _close(m["rhoCode1ToGPerCm3"] / b["rhoCode1ToGPerCm3"], 0.01),
            _close(m["bCode1ToGaussAvailable"] / b["bCode1ToGaussAvailable"], 0.1),
            _close(m["neCode1ToPerCm3Available"] / b["neCode1ToPerCm3Available"], 0.01),
        )
    )
    checks["metal_mdot100_scaling"] = all(
        (
            _close(d["coordinateLength1RgToM"] / b["coordinateLength1RgToM"], 1.0),
            _close(d["rhoCode1ToGPerCm3"] / b["rhoCode1ToGPerCm3"], 100.0),
            _close(d["bCode1ToGaussAvailable"] / b["bCode1ToGaussAvailable"], 10.0),
            _close(d["neCode1ToPerCm3Available"] / b["neCode1ToPerCm3Available"], 100.0),
        )
    )

    original_meta = json.loads((base_dir / "meta.json").read_text(encoding="utf-8"))
    # Stable report keys include tampered_volume_hash_fails_closed and
    # tampered_absolute_flux_claim_fails_closed (constructed below).
    tamper_cases: dict[str, tuple[dict[str, Any], float, str]] = {}
    hash_tamper = json.loads(json.dumps(original_meta))
    hash_tamper["volumeProvenanceV1"]["vol0SHA256"] = "00" * 32
    tamper_cases["volume_hash"] = (hash_tamper, cases["base"][0], "SHA-256 verification failed")
    absolute_tamper = json.loads(json.dumps(original_meta))
    absolute_tamper["physicalUnitsV1"]["absoluteFluxClaimAllowed"] = True
    tamper_cases["absolute_flux_claim"] = (
        absolute_tamper,
        cases["base"][0],
        "illegally enables absoluteFluxClaimAllowed",
    )
    for name, (metadata, mass_kg, expected_error) in tamper_cases.items():
        meta_path = out_dir / f"tampered_{name}.json"
        meta_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        readback_path = out_dir / f"must_not_write_{name}.json"
        proc, elapsed = _render_readback(
            binary, base_dir, mass_kg, readback_path, metadata_path=meta_path
        )
        checks[f"tampered_{name}_fails_closed"] = (
            proc.returncode != 0 and expected_error in proc.stderr and not readback_path.exists()
        )
        details[f"tampered_{name}"] = {
            "returnCode": proc.returncode,
            "elapsedSeconds": elapsed,
            "stderr": proc.stderr,
        }

    # Exercise the compiled Swift validator, not only the Python builder.
    # The exact closure is deliberately duplicated at the top level and in
    # physicalUnitsV1; a one-sided R/gamma/provenance mutation must therefore
    # fail closed even though the volume payload hashes remain unchanged.
    exact_error = "strict X=1 eht-r-beta-v1 closure contract"
    exact_tamper_cases: dict[str, dict[str, Any]] = {}

    closure_schema = json.loads(json.dumps(original_meta))
    closure_schema["physicalUnitsV1"]["inputs"]["electronClosure"]["schema"] = "untrusted"
    exact_tamper_cases["closure_schema"] = closure_schema

    closure_formula = json.loads(json.dumps(original_meta))
    closure_formula["physicalUnitsV1"]["inputs"]["electronClosure"]["exactFormula"] += "; tampered"
    exact_tamper_cases["closure_formula"] = closure_formula

    closure_r_mismatch = json.loads(json.dumps(original_meta))
    closure_r_mismatch["physicalUnitsV1"]["inputs"]["electronClosure"]["rHigh"] = 21.0
    exact_tamper_cases["closure_r_mismatch"] = closure_r_mismatch

    closure_gamma_mismatch = json.loads(json.dumps(original_meta))
    closure_gamma_mismatch["physicalUnitsV1"]["inputs"]["electronClosure"]["gammaFluid"] = 1.4
    exact_tamper_cases["closure_gamma_mismatch"] = closure_gamma_mismatch

    top_level_gamma_mismatch = json.loads(json.dumps(original_meta))
    top_level_gamma_mismatch["thetaePrescription"]["gammaFluid"] = 1.4
    exact_tamper_cases["top_level_gamma_mismatch"] = top_level_gamma_mismatch

    fixed_gamma = json.loads(json.dumps(original_meta))
    fixed_gamma["physicalUnitsV1"]["inputs"]["electronClosure"]["gammaElectron"] = 1.4
    exact_tamper_cases["fixed_gamma_constant"] = fixed_gamma

    reference_hash = json.loads(json.dumps(original_meta))
    reference_hash["physicalUnitsV1"]["inputs"]["electronClosure"]["referencePins"]["ipole"]["fileSHA256"] = "00" * 32
    exact_tamper_cases["reference_source_hash"] = reference_hash

    legacy_u_to_thetae = json.loads(json.dumps(original_meta))
    legacy_u_to_thetae["physicalUnitsV1"]["inputs"]["electronClosure"]["uToThetae"] = 1.0
    exact_tamper_cases["legacy_u_to_thetae"] = legacy_u_to_thetae

    nonfaithful_source = json.loads(json.dumps(original_meta))
    nonfaithful_source["sourceFidelity"]["sourceFieldsFaithful"] = False
    exact_tamper_cases["nonfaithful_source"] = nonfaithful_source

    floor_applied = json.loads(json.dumps(original_meta))
    floor_applied["ehtRBetaResamplingValidationV1"]["thetaeFloorApplied"] = True
    exact_tamper_cases["resampling_floor"] = floor_applied

    source_spin = json.loads(json.dumps(original_meta))
    source_spin["sourceFormat"]["spin"] = FIXTURE_SOURCE_SPIN + 0.01
    exact_tamper_cases["source_spin_mismatch"] = source_spin

    composition = json.loads(json.dumps(original_meta))
    composition["physicalUnitsV1"]["inputs"]["hydrogenMassFraction"] = 0.7
    exact_tamper_cases["composition_not_x1"] = composition

    for name, metadata in exact_tamper_cases.items():
        meta_path = out_dir / f"tampered_exact_{name}.json"
        meta_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        readback_path = out_dir / f"must_not_write_exact_{name}.json"
        proc, elapsed = _render_readback(
            binary,
            base_dir,
            cases["base"][0],
            readback_path,
            metadata_path=meta_path,
        )
        checks[f"tampered_exact_{name}_fails_closed"] = (
            proc.returncode != 0
            and exact_error in proc.stderr
            and not readback_path.exists()
        )
        details[f"tampered_exact_{name}"] = {
            "returnCode": proc.returncode,
            "elapsedSeconds": elapsed,
            "stderr": proc.stderr,
            "metadata": str(meta_path),
        }

    mass_mismatch_path = out_dir / "must_not_write_mass_mismatch.json"
    mass_mismatch, mass_mismatch_elapsed = _render_readback(
        binary, base_dir, 1.01 * cases["base"][0], mass_mismatch_path
    )
    checks["metadata_renderer_mass_mismatch_fails_closed"] = (
        mass_mismatch.returncode != 0
        and "does not match the authoritative renderer --bh-mass" in mass_mismatch.stderr
        and not mass_mismatch_path.exists()
    )
    details["massMismatch"] = {
        "returnCode": mass_mismatch.returncode,
        "elapsedSeconds": mass_mismatch_elapsed,
        "stderr": mass_mismatch.stderr,
    }

    abi = _run([str(binary), "--validate-packed-abi"])
    checks["aligned_swift_abi_gate"] = (
        abi.returncode == 0
        and "PackedParams ABI validation passed" in abi.stdout
        and "expectedGRMHDUnitsSize = 96" in ABI_SWIFT.read_text(encoding="utf-8")
        and "expectedGRMHDReadbackSize = 112" in ABI_SWIFT.read_text(encoding="utf-8")
    )

    volume_rt = read_source(VOLUME_RT)
    grmhd_metal = GRMHD_METAL.read_text(encoding="utf-8")
    gr_math = GR_MATH.read_text(encoding="utf-8")
    trace_tile = TRACE_TILE.read_text(encoding="utf-8")
    checks["production_trace_binding_and_calibrated_path_are_explicit"] = all(
        (
            "constant GRMHDPhysicalUnitsV1& U [[buffer(5)]]" in volume_rt,
            "constant GRMHDPhysicalUnitsV1& U [[buffer(5)]]" in (ROOT / "Blackhole" / "Metal" / "Compose" / "kernels.metalh").read_text(encoding="utf-8"),
            "index: 5" in trace_tile,
            "MemoryLayout<GRMHDPhysicalUnitsV1>.stride" in trace_tile,
            "grmhd_density_cgs_from_code(rhoCode, U)" in grmhd_metal,
            "dsCoordinateRg" in volume_rt,
            "dsGRMHDPhysicalM" in volume_rt,
            "grmhd_segment_length_m" in volume_rt,
            "grmhd_physical_units_calibrated" in gr_math,
            "GRMHDUnitsNormalizationBasisMask" in gr_math,
            "GRMHDUnitsFlagNormalizationDirectRho0" in gr_math,
            "U.scales1.z == 0.0" in gr_math,
            "invalidClaim ? float4(0.0)" in volume_rt,
            "GRMHDPhysicalUnitsNormalizationBasis.scalarContractValid" in
                (ROOT / "Blackhole" / "Sources" / "Render" / "Core" / "RenderSetup.swift").read_text(encoding="utf-8"),
        )
    )
    checks["legacy_fallback_and_remaining_surrogate_blockers_are_explicit"] = all(
        (
            "? U.scales0.z : 1.0e8" in gr_math,
            ": 0.5;" in grmhd_metal,
            "float rhoRef = 1.0e-9" in grmhd_metal,
            "float bRef = 1.0e-6" in grmhd_metal,
            "float thetaRef = 1.0e-3" in grmhd_metal,
            "float jNorm" in grmhd_metal,
            all(report.get("absoluteFluxClaimAllowed") is False for report in readbacks.values()),
        )
    )
    checks["product_pair_immutable_during_validator"] = (
        all(
            case["readbackOnlyIsolation"]["productPairStableAfterProcess"]
            for case in details["cases"].values()
        )
        and _sha256(binary) == binary_sha256
        and _sha256(metallib) == metallib_sha256
    )

    passed = all(checks.values())
    report = {
        "status": "PASS" if passed else "FAIL",
        "scope": (
            "legacy-transfer production GRMHDPhysicalUnitsV1 buffer-5 density/composition/segment-length "
            "scale bridge for Mdot-derived, direct rho0, and direct M_unit normalization with explicit "
            "--grmhd-covariant-transfer off; "
            "Kerr stationary-limit fail-closed policy for mode-3 volumetric GRMHD; "
            "outside-stationary-limit finite terminal-ledger smoke; not covariant "
            "emissivity/absorption/Faraday, not a physical electron distribution, and not absolute flux"
        ),
        "nonScope": [
            (
                "mri-shearing-box-disk-v1 remains a separate thin+atlas local-statistics "
                "route and is intentionally not subject to the volumetric-GRMHD guard"
            ),
            "the outside-observer smoke does not promote the current GRMHD transfer to covariant GRRT",
            "direct rho0/M_unit normalization makes no physical Mdot or absolute-flux claim",
            "RT-COV-1b FC6 production rendering is validated by validate_rt_covariant_grmhd_production.py",
        ],
        "checks": checks,
        "details": details,
    }
    report_path = out_dir / "grmhd_production_units_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"GRMHD production units: {report['status']}")
    for name, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'} {name}")
    print(f"evidence: {report_path}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
