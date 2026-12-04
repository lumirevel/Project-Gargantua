#!/usr/bin/env python3
"""Execute the opt-in V1/V3 signed/zero-q_t Kerr launch GPU probe.

This is a launch-local Phase-2 gate.  It compares the exact production
observer-normalized canonical constructor and Hamiltonian RHS against the
Stage-0 binary64 algebra at one regular Kerr ergoregion event.  It does not
promote the host all-sky domain, terminal classification, long trajectories,
transfer, or any external benchmark.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
from typing import Any

sys.dont_write_bytecode = True


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_kerr_signed_launch_phase2")
DEFAULT_DERIVED = Path("/private/tmp/BlackholeDD_kerr_signed_launch_phase2")
STAGE0_SCRIPT = ROOT / "scripts/validate_signed_kerr_ray_constants_reference.py"
KERNEL = "traceKerrSignedLaunchV1V3"
MACRO = "BH_ENABLE_KERR_REFERENCE_KERNEL"
INPUT_VERSION = 1
INPUT_SIZE = 160
OUTPUT_VERSION = 3
OUTPUT_SIZE = 192
INPUT = struct.Struct("<8I32f")
OUTPUT = struct.Struct("<4I44f")
PHASE1_FROZEN_SHA256 = "08331204bc6f3e8de1a03db5cbfff244d4269e22d8bc7fb449c12337257dc8ac"
REFERENCE_V2_FROZEN_SHA256 = "254ab3640af6f11ca713b338a549914c21ec83a286aa0d86c16ef34e8118bb46"
FLOAT32_EPSILON = 2.0 ** -23


TOLERANCES = {
    "stage0PackedGPUScaled": 1.0e-5,
    "binary64PackedOracleScaled": 1.0e-5,
    "initialNullScaled": 1.0e-5,
    "radialIdentityScaled": 1.0e-5,
    "observerNormalizationAbs": 1.0e-5,
    "zamoRatioAbs": 2.0e-6,
    "affineNormalizedScaled": 1.0e-5,
    "affineRawLinearScaled": 1.0e-5,
    "mutationMinimumViolation": 1.0e-4,
    "zeroCancellationULPFactor": 16.0,
}


RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 5 else {
    die("usage: runner METALLIB INPUT OUTPUT COUNT")
}
guard let count = Int(CommandLine.arguments[4]), count > 0 else {
    die("invalid count")
}
guard let device = MTLCreateSystemDefaultDevice() else { die("Metal unavailable") }
do {
    let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
    let values = MTLFunctionConstantValues()
    var metric: Int32 = 1
    var physics: UInt32 = 0
    var visible: UInt32 = 0
    var debugOff: UInt32 = 0
    var weight: UInt32 = 0
    var emission: UInt32 = 0
    values.setConstantValue(&metric, type: .int, index: 0)
    values.setConstantValue(&physics, type: .uint, index: 1)
    values.setConstantValue(&visible, type: .uint, index: 2)
    values.setConstantValue(&debugOff, type: .uint, index: 3)
    values.setConstantValue(&weight, type: .uint, index: 4)
    values.setConstantValue(&emission, type: .uint, index: 5)
    let function = try library.makeFunction(
        name: "traceKerrSignedLaunchV1V3", constantValues: values
    )
    let pipeline = try device.makeComputePipelineState(function: function)
    let input = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
    guard input.count == count * 160 else { die("input size mismatch") }
    guard let inputBuffer = device.makeBuffer(bytes: [UInt8](input), length: input.count),
          let outputBuffer = device.makeBuffer(length: count * 192, options: .storageModeShared),
          let queue = device.makeCommandQueue(),
          let command = queue.makeCommandBuffer(),
          let encoder = command.makeComputeCommandEncoder() else {
        die("Metal allocation failed")
    }
    memset(outputBuffer.contents(), 0, count * 192)
    encoder.setComputePipelineState(pipeline)
    encoder.setBuffer(inputBuffer, offset: 0, index: 0)
    encoder.setBuffer(outputBuffer, offset: 0, index: 1)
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
    try Data(bytes: outputBuffer.contents(), count: count * 192).write(
        to: URL(fileURLWithPath: CommandLine.arguments[3])
    )
    print("device=\(device.name)")
    print("inputStride=160 outputStride=192 rows=\(count)")
} catch {
    die("runner failed: \(error)")
}
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--derived-root", type=Path, default=DEFAULT_DERIVED)
    parser.add_argument("--no-build", action="store_true")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def run(command: list[str], *, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    xcode_developer = Path("/Applications/Xcode.app/Contents/Developer")
    if xcode_developer.is_dir():
        environment["DEVELOPER_DIR"] = str(xcode_developer)
    completed = subprocess.run(
        command, cwd=cwd, env=environment, text=True, capture_output=True
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"{completed.stdout}\n{completed.stderr}"
        )
    return completed


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def f32_bits(value: float) -> int:
    return struct.unpack("<I", struct.pack("<f", f32(value)))[0]


def f32_from_bits(bits: int) -> float:
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def scaled_error(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise ValueError("scaled_error shape mismatch")
    return max(
        abs(a - b) / max(1.0, abs(a), abs(b))
        for a, b in zip(left, right)
    ) if left else 0.0


def import_stage0() -> Any:
    spec = importlib.util.spec_from_file_location("signed_kerr_stage0", STAGE0_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot import Stage-0 reference")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def run_stage0(out_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    stage_dir = out_dir / "stage0"
    completed = run([sys.executable, str(STAGE0_SCRIPT), "--out-dir", str(stage_dir)])
    stdout_path = out_dir / "stage0_stdout.json"
    stdout_path.write_text(completed.stdout, encoding="utf-8")
    report_path = stage_dir / "reference.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    evidence = {
        "status": report.get("status"),
        "report": str(report_path),
        "reportSha256": sha256(report_path),
        "stdout": str(stdout_path),
        "stdoutSha256": sha256(stdout_path),
        "script": str(STAGE0_SCRIPT),
        "scriptSha256": sha256(STAGE0_SCRIPT),
    }
    return report, evidence


def build(derived: Path, out_dir: Path, no_build: bool) -> tuple[Path, Path, dict[str, Any]]:
    private_tmp = Path("/private/tmp").resolve()
    if not derived.resolve().is_relative_to(private_tmp):
        raise RuntimeError("derived root must remain under /private/tmp")
    binary = derived / "Build/Products/Release/Blackhole"
    metallib = derived / "Build/Products/Release/default.metallib"
    command = [
        "xcodebuild", "-project", "Blackhole.xcodeproj", "-scheme", "Blackhole",
        "-configuration", "Release", "-derivedDataPath", str(derived), "clean", "build",
        "CODE_SIGNING_ALLOWED=NO", "MTL_FAST_MATH=NO",
        f"MTL_PREPROCESSOR_DEFINITIONS=$(inherited) {MACRO}=1",
    ]
    log = out_dir / "xcodebuild.log"
    if not no_build:
        completed = run(command)
        log.write_text(completed.stdout + completed.stderr, encoding="utf-8")
    elif not log.exists():
        log.write_text("--no-build: reused caller-supplied derived products\n", encoding="utf-8")
    if not binary.is_file() or not metallib.is_file():
        raise RuntimeError("opt-in Release products missing")
    abi = run([str(binary), "--validate-packed-abi"])
    return binary, metallib, {
        "built": not no_build,
        "command": command,
        "log": str(log),
        "logSha256": sha256(log),
        "binary": str(binary),
        "binarySha256": sha256(binary),
        "metallib": str(metallib),
        "metallibSha256": sha256(metallib),
        "packedAbiPassed": abi.returncode == 0,
        "packedAbiStdout": abi.stdout.strip(),
        "safePreciseMetal": (
            no_build or (
                "MTL_FAST_MATH = NO" in log.read_text(encoding="utf-8", errors="replace")
                and f"-D{MACRO}\\=1" in log.read_text(encoding="utf-8", errors="replace")
                and "-fmetal-math-mode\\=safe" in log.read_text(encoding="utf-8", errors="replace")
            )
        ),
    }


def source_contract() -> tuple[dict[str, bool], dict[str, Any]]:
    gr_path = ROOT / "Blackhole/Metal/gr_math.metal"
    volume_path = ROOT / "Blackhole/Metal/volume_rt.metal"
    gr = gr_path.read_text(encoding="utf-8")
    volume = read_source(volume_path)
    helper_start = gr.index("kerr_init_observer_normalized_canonical(")
    helper_end = gr.index("static inline bool kerr_init_backward_hamiltonian", helper_start)
    helper = gr[helper_start:helper_end]
    kernel_start = volume.index("constant uint KerrSignedLaunchInputV1Version")
    kernel_end = volume.index("// Phase-1 adapter equivalence hook", kernel_start)
    kernel = volume[kernel_start:kernel_end]
    phase1_start = volume.index("constant uint KerrRayConstantsPhase1InputV1Version")
    v2_start = volume.index("constant uint KerrReferenceRayInputV2Version")
    v2_end = volume.index("\n#endif", v2_start)
    phase1 = volume[phase1_start:v2_start]
    reference_v2 = volume[v2_start:v2_end]
    swift_dispatch = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in (ROOT / "Blackhole/Sources").rglob("*.swift")
    )
    ratio_pattern = re.compile(
        r"(?:qPhi|q_phi|rayConstants\.qPhi)\s*/\s*(?:qT|q_t|rayConstants\.qT)"
    )
    checks = {
        "sharedHelperAlwaysInlineInternal": (
            "static inline __attribute__((always_inline)) bool\n"
            "kerr_init_observer_normalized_canonical" in gr
        ),
        "productionCallsSharedHelper": (
            gr.count("kerr_init_observer_normalized_canonical(") == 2
            and "q, a, r0, theta0, phi0, O, state, rayConstants" in gr
        ),
        "observerFrequencyChartExplicit": (
            "return {qT, qPhi, 1.0, qObsOverZamo};" in gr
            and "float invObserverEnergy = 1.0 / qDotObserver;" in helper
        ),
        "signedKernelCallsProductionHelperAndRHS": all(
            token in kernel for token in (
                "kerr_init_observer_normalized_canonical(",
                "kerr_rhs_hamiltonian(state, a, rayConstants",
                "trace_kerr_carter_q(state, a, rayConstants)",
                "trace_kerr_radial_potential(",
            )
        ),
        "noQPhiOverQTChartInHelperOrProbe": ratio_pattern.search(helper + kernel) is None,
        "versionedV1V3PackedSchema": all(
            token in kernel for token in (
                "KerrSignedLaunchInputV1Version = 1u",
                "KerrSignedLaunchInputV1ByteSize = 160u",
                "KerrSignedLaunchOutputV3Version = 3u",
                "KerrSignedLaunchOutputV3ByteSize = 192u",
            )
        ) and INPUT.size == INPUT_SIZE and OUTPUT.size == OUTPUT_SIZE,
        "probeIsOptInAndHasNoHostDispatch": (
            f"#if defined({MACRO})" in volume
            and volume.count(KERNEL) == 1
            and KERNEL not in swift_dispatch
        ),
        "phase1V1Frozen": text_sha256(phase1) == PHASE1_FROZEN_SHA256,
        "kerrReferenceV2Frozen": text_sha256(reference_v2) == REFERENCE_V2_FROZEN_SHA256,
        "failClosedHeaderInitialization": (
            "input.header.z, 0u" in kernel
            and "value.header.w = outputFinite ? 1u : 0u;" in kernel
        ),
        "validationEscapeReadsProductionStatus": (
            "Validation-only terminal classifier control" in kernel
            and "trace_kerr_outer_boundary_status(" in kernel
            and "float(signedBoundaryStatus)" in kernel
        ),
    }
    hashes = {
        "grMathSha256": sha256(gr_path),
        "volumeRTSha256": sha256(volume_path),
        "volumeRTFragmentSha256": trace_fragment_hashes(volume_path),
        "sharedHelperSliceSha256": text_sha256(helper),
        "signedKernelSliceSha256": text_sha256(kernel),
        "phase1FrozenSliceSha256": text_sha256(phase1),
        "referenceV2FrozenSliceSha256": text_sha256(reference_v2),
    }
    return checks, hashes


def make_observer(stage0: Any) -> dict[str, Any]:
    a = f32(0.99)
    r = f32(1.5)
    theta = f32(0.5 * math.pi)
    tetrad = stage0.zamo_tetrad(a, r, theta)
    floats = [
        f32(0.0), r, theta, f32(0.0),
        *[f32(x) for x in tetrad["u"]],
        *[f32(x) for x in tetrad["eR"]],
        *[f32(x) for x in tetrad["eTheta"]],
        *[f32(x) for x in tetrad["ePhi"]],
        f32(1.0), a, f32(1.0), f32(1.0),
        f32(0.0), f32(tetrad["gramMaxAbsError"]), f32(0.0), f32(1.0),
    ]
    if len(floats) != 28:
        raise AssertionError("ObserverStateV1 float payload mismatch")
    return {
        "header": (1, 128, 2, (1 << 0) | (1 << 1) | (1 << 5)),
        "floats": floats,
        "a": a,
        "r": r,
        "theta": theta,
        "tetrad": tetrad,
    }


def build_rows(stage0_report: dict[str, Any], observer: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    def add(
        name: str,
        local: tuple[float, float, float],
        scale: float,
        *,
        kind: str = "valid",
        family: str | None = None,
        sweep_offset: int | None = None,
        outer_header: tuple[int, int, int] | None = None,
        observer_header: tuple[int, int, int, int] | None = None,
        observer_floats: list[float] | None = None,
    ) -> None:
        row_id = len(rows) + 1000
        version, size, flags = outer_header or (INPUT_VERSION, INPUT_SIZE, 1)
        rows.append({
            "id": row_id,
            "name": name,
            "kind": kind,
            "family": family,
            "sweepOffset": sweep_offset,
            "scale": f32(scale),
            "local": tuple(f32(x) for x in local),
            "outerHeader": (version, size, row_id, flags),
            "observerHeader": observer_header or observer["header"],
            "observerFloats": list(observer_floats or observer["floats"]),
        })

    core_names = (
        "positive_qt", "exact_zero_qt", "negative_qt",
        "pure_plus_phi_counterexample",
    )
    directions: dict[str, tuple[float, float, float]] = {}
    for name in core_names:
        direction = stage0_report["rays"][name]["construction"]["localDirection"]
        directions[name] = (
            direction["nR"], direction["nTheta"], direction["nPhi"]
        )
        for scale in (0.125, 1.0, 3.5, 1024.0):
            add(
                f"core:{name}:scale={scale:g}", directions[name], scale,
                family=f"core:{name}",
            )

    center_phi = f32(directions["exact_zero_qt"][2])
    center_bits = f32_bits(center_phi)
    n_theta = f32(directions["exact_zero_qt"][1])
    for offset in range(-256, 257):
        n_phi = f32_from_bits(center_bits + offset)
        n_r = f32(math.sqrt(max(0.0, 1.0 - n_theta * n_theta - n_phi * n_phi)))
        for scale in (0.125, 1.0, 3.5, 1024.0):
            add(
                f"zero-sweep:{offset:+d}:scale={scale:g}",
                (n_r, n_theta, n_phi), scale,
                family=f"zero-sweep:{offset:+d}", sweep_offset=offset,
            )

    valid_local = directions["positive_qt"]
    add("fail:outer-version", valid_local, 1.0, kind="fail",
        outer_header=(2, INPUT_SIZE, 1))
    add("fail:outer-size", valid_local, 1.0, kind="fail",
        outer_header=(INPUT_VERSION, INPUT_SIZE + 16, 1))
    add("fail:outer-flags", valid_local, 1.0, kind="fail",
        outer_header=(INPUT_VERSION, INPUT_SIZE, 3))
    bad_observer_version = (2, 128, 2, observer["header"][3])
    add("fail:observer-version", valid_local, 1.0, kind="fail",
        observer_header=bad_observer_version)
    bad_observer_flags = (1, 128, 2, 1 << 0)
    add("fail:observer-flags", valid_local, 1.0, kind="fail",
        observer_header=bad_observer_flags)
    axis_flags = observer["header"][3] | (1 << 3)
    add("fail:axis-bypass", valid_local, 1.0, kind="fail",
        observer_header=(1, 128, 2, axis_flags))
    add("fail:zero-local", (0.0, 0.0, 0.0), 1.0, kind="fail")
    add("fail:negative-scale", valid_local, -1.0, kind="fail")
    add("fail:nan-scale", valid_local, float("nan"), kind="fail")
    add("fail:nan-local", (float("nan"), 0.0, 1.0), 1.0, kind="fail")
    bad_spin = list(observer["floats"])
    bad_spin[21] = 1.0  # scales.y in the 28-float observer payload
    add("fail:extremal-spin", valid_local, 1.0, kind="fail",
        observer_floats=bad_spin)
    return rows


def pack_rows(rows: list[dict[str, Any]], path: Path) -> None:
    payload = bytearray()
    for row in rows:
        payload.extend(INPUT.pack(
            *row["outerHeader"], *row["observerHeader"],
            *row["observerFloats"], *row["local"], row["scale"],
        ))
    path.write_bytes(payload)


def parse_outputs(rows: list[dict[str, Any]], path: Path) -> list[dict[str, Any]]:
    payload = path.read_bytes()
    if len(payload) != len(rows) * OUTPUT_SIZE:
        raise RuntimeError("GPU output byte size mismatch")
    result: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        unpacked = OUTPUT.unpack_from(payload, index * OUTPUT_SIZE)
        values = list(unpacked[4:])
        result.append({
            "row": row,
            "header": list(unpacked[:4]),
            "values": values,
            "constants": values[0:4],
            "initialState0": values[4:8],
            "initialState1": values[8:12],
            "rhs0": values[12:16],
            "rhs1": values[16:20],
            "rawCanonical": values[20:24],
            "rawQ": values[24:28],
            "invariants": values[28:32],
            "mutations": values[32:36],
            "escapeControl": values[36:40],
            "controls": values[40:44],
        })
    return result


def packed_binary64_oracle(stage0: Any, observer: dict[str, Any], row: dict[str, Any]) -> dict[str, list[float]]:
    values = row["observerFloats"]
    event = tuple(values[0:4])
    u = tuple(values[4:8])
    e_right = tuple(values[8:12])
    e_up = tuple(values[12:16])
    e_back = tuple(values[16:20])
    a = values[21]
    local = row["local"]
    norm = math.sqrt(sum(x * x for x in local))
    n = tuple(x / norm for x in local)
    q_unit = tuple(
        -u[i] + n[0] * e_right[i] + n[1] * e_up[i] + n[2] * e_back[i]
        for i in range(4)
    )
    q = tuple(row["scale"] * x for x in q_unit)
    metric = stage0.cov_metric(a, event[1], event[2])
    covector = stage0.covector_from_vector(metric, q)
    q_dot_observer = sum(covector[i] * u[i] for i in range(4))
    normalized = tuple(x / q_dot_observer for x in covector)
    state = stage0.CanonicalState(
        t=0.0, r=event[1], theta=event[2], phi=event[3],
        pr=normalized[1], ptheta=normalized[2],
        qt=normalized[0], qphi=normalized[3],
    )
    tetrad = stage0.zamo_tetrad(a, event[1], event[2])
    q_dot_zamo = (covector[0] + tetrad["omega"] * covector[3]) / tetrad["alpha"]
    derivative = stage0.rhs(a, state)
    hamiltonian = stage0.hamiltonian_terms(a, state)
    q_carter = stage0.carter_q(a, state)
    radial = stage0.radial_potential_residual(a, state, q_carter)
    return {
        "constants": [state.qt, state.qphi, 1.0, q_dot_observer / q_dot_zamo],
        "initialState0": [state.t, state.r, state.theta, state.phi],
        "initialState1": [state.pr, state.ptheta, q_carter, hamiltonian["twiceH"]],
        "rhs0": [derivative.t, derivative.r, derivative.theta, derivative.phi],
        "rhs1": [derivative.pr, derivative.ptheta,
                 hamiltonian["twiceH"], hamiltonian["scaledAbs"]],
        "invariants": [hamiltonian["scaledAbs"], radial["scaledAbs"]],
    }


def stage0_vector(stage0_report: dict[str, Any], name: str) -> list[float]:
    ray = stage0_report["rays"][name]
    state = ray["canonicalInitialState"]
    diagnostic = ray["initialDiagnostics"]
    return [
        state["qt"], state["qphi"], state["pr"], state["ptheta"],
        diagnostic["carterQ"], diagnostic["hamiltonian"]["twiceH"],
    ]


def gpu_stage0_vector(output: dict[str, Any]) -> list[float]:
    return [
        output["constants"][0], output["constants"][1],
        output["initialState1"][0], output["initialState1"][1],
        output["initialState1"][2], output["initialState1"][3],
    ]


def evaluate(
    rows: list[dict[str, Any]],
    outputs: list[dict[str, Any]],
    stage0: Any,
    stage0_report: dict[str, Any],
    observer: dict[str, Any],
) -> tuple[dict[str, bool], dict[str, Any]]:
    by_name = {output["row"]["name"]: output for output in outputs}
    valid = [output for output in outputs if output["row"]["kind"] == "valid"]
    failed = [output for output in outputs if output["row"]["kind"] == "fail"]
    schema_headers = all(
        output["header"][:3] == [OUTPUT_VERSION, OUTPUT_SIZE, output["row"]["id"]]
        for output in outputs
    )
    valid_headers = all(output["header"][3] == 1 for output in valid)
    fail_closed = all(
        output["header"][3] == 0
        and all(value == 0.0 for value in output["values"])
        for output in failed
    )

    sweep_one = [
        output for output in valid
        if output["row"]["sweepOffset"] is not None and output["row"]["scale"] == 1.0
    ]
    closest = min(sweep_one, key=lambda output: abs(output["constants"][0]))
    positive_epsilon = min(
        (output for output in sweep_one if output["constants"][0] > 0.0),
        key=lambda output: output["constants"][0],
    )
    negative_epsilon = max(
        (output for output in sweep_one if output["constants"][0] < 0.0),
        key=lambda output: output["constants"][0],
    )
    metric = stage0.cov_metric(observer["a"], observer["r"], observer["theta"])
    q = closest["rawQ"]
    raw_energy = abs(closest["rawCanonical"][2])
    cancellation_condition = (
        abs(metric.gtt * q[0]) + abs(metric.gtphi * q[3])
    ) / max(raw_energy, 1.0e-30)
    zero_bound = (
        TOLERANCES["zeroCancellationULPFactor"] * FLOAT32_EPSILON
        * max(cancellation_condition, 1.0)
    )
    min_abs_qt = abs(closest["constants"][0])
    zero_exact = closest["constants"][0] == 0.0
    epsilon_bound = 2.0 * zero_bound

    core_outputs: dict[str, dict[str, Any]] = {}
    for name in (
        "positive_qt", "exact_zero_qt", "negative_qt",
        "pure_plus_phi_counterexample",
    ):
        core_outputs[name] = by_name[f"core:{name}:scale=1"]

    oracle_rows = {
        "positive_qt": core_outputs["positive_qt"],
        "closest_binary32_zero": closest,
        "negative_qt": core_outputs["negative_qt"],
        "pure_plus_phi_counterexample": core_outputs["pure_plus_phi_counterexample"],
    }
    oracle_errors: dict[str, float] = {}
    for name, output in oracle_rows.items():
        oracle = packed_binary64_oracle(stage0, observer, output["row"])
        gpu_vector = (
            output["constants"] + output["initialState0"] +
            output["initialState1"] + output["rhs0"] + output["rhs1"]
        )
        oracle_vector = (
            oracle["constants"] + oracle["initialState0"] +
            oracle["initialState1"] + oracle["rhs0"] + oracle["rhs1"]
        )
        oracle_errors[name] = scaled_error(gpu_vector, oracle_vector)

    stage0_errors: dict[str, float] = {}
    for name in ("positive_qt", "negative_qt", "pure_plus_phi_counterexample"):
        stage0_errors[name] = scaled_error(
            gpu_stage0_vector(core_outputs[name]), stage0_vector(stage0_report, name)
        )

    selected_offset = closest["row"]["sweepOffset"]
    affine_families = {
        "positive_qt": "core:positive_qt",
        "negative_qt": "core:negative_qt",
        "closest_binary32_zero": f"zero-sweep:{selected_offset:+d}",
    }
    affine_normalized: dict[str, float] = {}
    affine_raw: dict[str, float] = {}
    for name, family in affine_families.items():
        family_outputs = sorted(
            (output for output in valid if output["row"]["family"] == family),
            key=lambda output: output["row"]["scale"],
        )
        base = next(output for output in family_outputs if output["row"]["scale"] == 1.0)
        base_normalized = (
            base["values"][0:20] + base["values"][28:40]
        )
        normalized_errors: list[float] = []
        raw_errors: list[float] = []
        for output in family_outputs:
            normalized = output["values"][0:20] + output["values"][28:40]
            normalized_errors.append(scaled_error(normalized, base_normalized))
            scale = output["row"]["scale"]
            expected_raw = [value * scale for value in base["values"][20:28]]
            raw_errors.append(scaled_error(output["values"][20:28], expected_raw))
        affine_normalized[name] = max(normalized_errors)
        affine_raw[name] = max(raw_errors)

    max_invariants = {
        "scaledNull": max(output["invariants"][0] for output in valid),
        "radialIdentity": max(output["invariants"][1] for output in valid),
        "observerNormalization": max(output["invariants"][2] for output in valid),
        "zamoRatio": max(output["invariants"][3] for output in valid),
    }
    negative = core_outputs["negative_qt"]
    positive = core_outputs["positive_qt"]
    abs_mutation_violation = max(negative["mutations"][0:2])
    unit_mutation_violation = max(positive["mutations"][2:4])
    nonpositive_sweep = [
        output for output in sweep_one if output["constants"][0] <= 0.0
    ]
    nonpositive_escape_rejected = all(
        output["escapeControl"][0] == 1.0
        and output["escapeControl"][1] == 4.0
        and output["escapeControl"][2] == 0.0
        for output in nonpositive_sweep
    )

    checks = {
        "outputSchemaHeadersExact": schema_headers,
        "allValidRowsAccepted": valid_headers,
        "allMalformedRowsFailClosedWithZeroPayload": fail_closed,
        "positiveAndNegativeQTLaunchesPresent": (
            positive["constants"][0] > 0.0 and negative["constants"][0] < 0.0
        ),
        "exactOrRepresentableBinary32ZeroNeighborhood": min_abs_qt <= zero_bound,
        "binary32EpsilonBracketStraddlesZero": (
            positive_epsilon["constants"][0] <= epsilon_bound
            and abs(negative_epsilon["constants"][0]) <= epsilon_bound
        ),
        "packedBinary64OracleAgreement": (
            max(oracle_errors.values()) <= TOLERANCES["binary64PackedOracleScaled"]
        ),
        "stage0NamedRayAgreementWithinBinary32": (
            max(stage0_errors.values()) <= TOLERANCES["stage0PackedGPUScaled"]
        ),
        "productionInitialNullBounded": (
            max_invariants["scaledNull"] <= TOLERANCES["initialNullScaled"]
        ),
        "carterRadialIdentityBounded": (
            max_invariants["radialIdentity"] <= TOLERANCES["radialIdentityScaled"]
        ),
        "observerNormalizationIsUnit": (
            max_invariants["observerNormalization"]
            <= TOLERANCES["observerNormalizationAbs"]
        ),
        "zamoEnergyRatioConsistent": (
            max_invariants["zamoRatio"] <= TOLERANCES["zamoRatioAbs"]
        ),
        "positiveAffineRescalingLeavesNormalizedLaunchInvariant": (
            max(affine_normalized.values()) <= TOLERANCES["affineNormalizedScaled"]
        ),
        "rawLaunchScalesLinearlyWithPositiveAffineGauge": (
            max(affine_raw.values()) <= TOLERANCES["affineRawLinearScaled"]
        ),
        "absQTMutationDetected": (
            abs_mutation_violation >= TOLERANCES["mutationMinimumViolation"]
        ),
        "unitQTMutationDetected": (
            unit_mutation_violation >= TOLERANCES["mutationMinimumViolation"]
        ),
        "nonpositiveQTOuterEscapeMutationClassified": (
            bool(nonpositive_sweep)
            and nonpositive_escape_rejected
            and negative["escapeControl"] == [1.0, 4.0, 0.0, 1.0]
            and positive["escapeControl"] == [1.0, 3.0, 1.0, 1.0]
        ),
    }
    metrics = {
        "rowCount": len(rows),
        "validRowCount": len(valid),
        "failClosedRowCount": len(failed),
        "zeroSearch": {
            "classification": (
                "exact-binary32-zero" if zero_exact
                else "closest-finite-binary32-zero-neighborhood"
            ),
            "selectedOffsetULP": selected_offset,
            "selectedQT": closest["constants"][0],
            "minimumAbsQT": min_abs_qt,
            "cancellationCondition": cancellation_condition,
            "binary32CancellationBound": zero_bound,
            "positiveEpsilon": {
                "offsetULP": positive_epsilon["row"]["sweepOffset"],
                "qT": positive_epsilon["constants"][0],
            },
            "negativeEpsilon": {
                "offsetULP": negative_epsilon["row"]["sweepOffset"],
                "qT": negative_epsilon["constants"][0],
            },
            "note": (
                "Metal binary32 may not contain an exact arithmetic zero for the packed "
                "tetrad because its lowered q_t is a cancellation of rounded products. "
                "The gate therefore requires exact zero or the closest finite ULP-neighborhood "
                "within a condition-scaled IEEE-754 error bound."
            ),
        },
        "oracleMaxScaledErrors": oracle_errors,
        "stage0NamedRayScaledErrors": stage0_errors,
        "affineNormalizedMaxScaledErrors": affine_normalized,
        "affineRawLinearMaxScaledErrors": affine_raw,
        "invariantMaxima": max_invariants,
        "mutationViolations": {
            "absQT": abs_mutation_violation,
            "unitQT": unit_mutation_violation,
        },
        "nonpositiveSweepCount": len(nonpositive_sweep),
    }
    return checks, metrics


def main() -> int:
    args = parse_args()
    private_tmp = Path("/private/tmp").resolve()
    if not args.out_dir.resolve().is_relative_to(private_tmp):
        raise RuntimeError("output directory must remain under /private/tmp")
    if args.out_dir.exists():
        shutil.rmtree(args.out_dir)
    args.out_dir.mkdir(parents=True)

    stage0_report, stage0_evidence = run_stage0(args.out_dir)
    stage0 = import_stage0()
    observer = make_observer(stage0)
    rows = build_rows(stage0_report, observer)
    input_path = args.out_dir / "signed_launch_input_v1.bin"
    output_path = args.out_dir / "signed_launch_output_v3.bin"
    pack_rows(rows, input_path)

    binary, metallib, build_evidence = build(
        args.derived_root, args.out_dir, args.no_build
    )
    runner_source = args.out_dir / "phase2_runner.swift"
    runner_binary = args.out_dir / "phase2_runner"
    runner_source.write_text(RUNNER, encoding="utf-8")
    compile_runner = run([
        "xcrun", "swiftc", str(runner_source), "-O", "-framework", "Metal",
        "-o", str(runner_binary),
    ])
    runner_compile_log = args.out_dir / "runner_compile.log"
    runner_compile_log.write_text(
        compile_runner.stdout + compile_runner.stderr, encoding="utf-8"
    )
    executed = run([
        str(runner_binary), str(metallib), str(input_path), str(output_path),
        str(len(rows)),
    ])
    runner_stdout = args.out_dir / "runner_stdout.txt"
    runner_stdout.write_text(executed.stdout + executed.stderr, encoding="utf-8")
    outputs = parse_outputs(rows, output_path)

    source_checks, source_hashes = source_contract()
    gpu_checks, metrics = evaluate(rows, outputs, stage0, stage0_report, observer)
    checks = {
        "stage0OraclePassed": stage0_report.get("status") == "PASS-STAGE0",
        "packedAbiValidationPassed": bool(build_evidence["packedAbiPassed"]),
        "safePreciseOptInMetalBuild": bool(build_evidence["safePreciseMetal"]),
        **{f"source:{key}": value for key, value in source_checks.items()},
        **{f"gpu:{key}": value for key, value in gpu_checks.items()},
    }
    failed = sorted(key for key, value in checks.items() if not value)
    status = "PASS-PHASE2-GPU-PROBE" if not failed else "FAIL-PHASE2-GPU-PROBE"
    report = {
        "schemaVersion": "bh.kerr_signed_launch_phase2.v1",
        "status": status,
        "checks": checks,
        "failedChecks": failed,
        "scope": {
            "level": "internal production-constructor GPU launch probe",
            "proved": [
                "one finite packed ZAMO observer event is regular and inside the Kerr ergoregion",
                "the production q/(q.u_obs) constructor and canonical RHS accept positive, zero-neighborhood, and negative q_t",
                "initial null, Carter/radial, observer-energy, ZAMO-ratio, mutation, fail-closed, and affine-rescaling gates",
            ],
            "notProved": [
                "host all-sky guard removal or broad camera-domain promotion",
                "production outer-escape or terminal-status correctness",
                "long-trajectory convergence through signed/zero-q_t rays",
                "radiative transfer, GRMHD ergoregion support, returning radiation, or external-code agreement",
            ],
            "externalPromotion": False,
            "rendererDispatchChanged": False,
        },
        "abi": {
            "kernel": KERNEL,
            "macro": MACRO,
            "input": {"name": "KerrSignedLaunchInputV1", "version": 1, "bytes": INPUT_SIZE},
            "output": {"name": "KerrSignedLaunchOutputV3", "version": 3, "bytes": OUTPUT_SIZE},
        },
        "event": {
            "aOverM": observer["a"],
            "rOverM": observer["r"],
            "theta": observer["theta"],
            "horizonRadiusM": 1.0 + math.sqrt(1.0 - observer["a"] ** 2),
            "stationaryLimitRadiusM": 2.0,
            "regularExteriorErgoregion": (
                1.0 + math.sqrt(1.0 - observer["a"] ** 2)
                < observer["r"] < 2.0
            ),
        },
        "tolerances": TOLERANCES,
        "metrics": metrics,
        "stage0": stage0_evidence,
        "build": build_evidence,
        "sourceHashes": source_hashes,
        "artifacts": {
            "input": str(input_path),
            "inputSha256": sha256(input_path),
            "output": str(output_path),
            "outputSha256": sha256(output_path),
            "runnerSource": str(runner_source),
            "runnerSourceSha256": sha256(runner_source),
            "runnerBinary": str(runner_binary),
            "runnerBinarySha256": sha256(runner_binary),
            "runnerCompileLog": str(runner_compile_log),
            "runnerCompileLogSha256": sha256(runner_compile_log),
            "runnerStdout": str(runner_stdout),
            "runnerStdoutSha256": sha256(runner_stdout),
        },
        "environment": {
            "platform": platform.platform(),
            "python": sys.version,
            "runner": runner_stdout.read_text(encoding="utf-8").strip().splitlines(),
        },
    }
    report_path = args.out_dir / "report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    summary = {
        "status": status,
        "failedChecks": failed,
        "report": str(report_path),
        "reportSha256": sha256(report_path),
        "inputSha256": sha256(input_path),
        "outputSha256": sha256(output_path),
        "metallibSha256": sha256(metallib),
        "rowCount": len(rows),
        "zeroSearch": metrics["zeroSearch"],
        "invariantMaxima": metrics["invariantMaxima"],
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
