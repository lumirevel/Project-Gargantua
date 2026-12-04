#!/usr/bin/env python3
"""Compile and execute the opt-in KerrRayConstants Phase-1 equivalence hook.

This gate proves only adapter equivalence to the legacy E-infinity-normalized
binary32 RHS.  It does not admit signed/zero q_t rays or promote the broad Kerr
camera domain; those are Phase-2 changes.
"""

from __future__ import annotations

from metal_trace_source import read_source

import argparse
import hashlib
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


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ray_constants_phase1")
DEFAULT_DERIVED = Path("/private/tmp/BlackholeDD_kerr_ray_constants_phase1")
KERNEL = "traceKerrRayConstantsPhase1AdapterV1"
MACRO = "BH_ENABLE_KERR_REFERENCE_KERNEL"
ROW = struct.Struct("<4I12f")


RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 5 else {
    die("usage: runner METALLIB INPUT OUTPUT COUNT")
}
guard let count = Int(CommandLine.arguments[4]), count > 0 else { die("invalid count") }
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
        name: "traceKerrRayConstantsPhase1AdapterV1", constantValues: values
    )
    let pipeline = try device.makeComputePipelineState(function: function)
    let input = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
    guard input.count == count * 64 else { die("input size mismatch") }
    guard let inputBuffer = device.makeBuffer(bytes: [UInt8](input), length: input.count),
          let outputBuffer = device.makeBuffer(length: count * 64, options: .storageModeShared),
          let queue = device.makeCommandQueue(),
          let command = queue.makeCommandBuffer(),
          let encoder = command.makeComputeCommandEncoder() else { die("Metal allocation failed") }
    memset(outputBuffer.contents(), 0, count * 64)
    encoder.setComputePipelineState(pipeline)
    encoder.setBuffer(inputBuffer, offset: 0, index: 0)
    encoder.setBuffer(outputBuffer, offset: 0, index: 1)
    encoder.dispatchThreads(
        MTLSize(width: count, height: 1, depth: 1),
        threadsPerThreadgroup: MTLSize(
            width: min(count, pipeline.maxTotalThreadsPerThreadgroup), height: 1, depth: 1
        )
    )
    encoder.endEncoding()
    command.commit()
    command.waitUntilCompleted()
    guard command.status == .completed else {
        die("Metal command failed: \(String(describing: command.error))")
    }
    try Data(bytes: outputBuffer.contents(), count: count * 64).write(
        to: URL(fileURLWithPath: CommandLine.arguments[3])
    )
} catch {
    die("runner failed: \(error)")
}
'''


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(command: list[str], *, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    xcode_developer = Path("/Applications/Xcode.app/Contents/Developer")
    if xcode_developer.is_dir():
        # Keep xcodebuild, xcrun, SDK and swiftc on one matched toolchain even
        # when the host's global xcode-select still points at CommandLineTools.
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


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--derived-root", type=Path, default=DEFAULT_DERIVED)
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument("--baseline-product-dir", type=Path)
    parser.add_argument("--candidate-product-dir", type=Path)
    return parser.parse_args()


def source_contract() -> dict[str, bool]:
    gr = (ROOT / "Blackhole/Metal/gr_math.metal").read_text(encoding="utf-8")
    volume = read_source(ROOT / "Blackhole/Metal/volume_rt.metal")
    bundle = (ROOT / "Blackhole/Metal/Bundle/ray_bundle.metal").read_text(encoding="utf-8")
    disk = (ROOT / "Blackhole/Metal/disk_models.metal").read_text(encoding="utf-8")
    grmhd = (ROOT / "Blackhole/Metal/VolumeTransport/grmhd.metal").read_text(encoding="utf-8")
    legacy = (ROOT / "Blackhole/Metal/VolumeTransport/legacy.metal").read_text(encoding="utf-8")
    production = "\n".join((gr, volume, bundle, disk, grmhd, legacy))

    def signature_threads_constants(source: str, function: str) -> bool:
        return re.search(
            rf"\b{re.escape(function)}\s*\([^)]*\bKerrRayConstants\s+rayConstants\b",
            source,
            re.DOTALL,
        ) is not None

    call_chain = (
        (gr, "kerr_rhs_hamiltonian"),
        (gr, "kerr_dp45_trial"),
        (volume, "trace_refine_kerr_thin_root"),
        (volume, "trace_refine_kerr_surface_hit_state"),
        (volume, "trace_kerr_adaptive_step"),
        (volume, "trace_kerr_scaled_null_residual"),
        (volume, "trace_kerr_carter_q"),
        (volume, "trace_kerr_radial_potential"),
        (volume, "trace_kerr_certified_capture_excision"),
        (volume, "trace_commit_kerr_surface_hit_impl"),
        (volume, "volume_integrate_segment"),
        (disk, "disk_kerr_flow_gfactor"),
        (bundle, "ray_bundle_kerr_variational_rhs"),
        (bundle, "ray_bundle_kerr_variational_step"),
        (grmhd, "disk_grmhd_approx_gfactor"),
        (grmhd, "disk_visible_kerr_ku_gfactor"),
        (legacy, "volume_integrate_thick_sample"),
    )
    return {
        "internalStructHasFourExplicitFields": all(
            token in gr for token in ("float qT;", "float qPhi;", "float qObs;", "float qObsOverZamo;")
        ),
        "phase1AdapterFreezesLegacyNormalization": (
            "return {1.0, -photonLzOverE, observerEnergyOverE, observerEnergyRatio};" in gr
        ),
        "rhsConsumesConstants": "KerrRayConstants rayConstants" in gr and
            "float q_t = rayConstants.qT;" in gr and "float q_phi = rayConstants.qPhi;" in gr,
        "launchNullCheckConsumesExplicitConstants": all(
            token in gr for token in (
                "inv.gtt * rayConstants.qT * rayConstants.qT",
                "2.0 * inv.gtphi * rayConstants.qT * rayConstants.qPhi",
                "inv.gphiphi * rayConstants.qPhi * rayConstants.qPhi",
            )
        ),
        "rootInvariantCaptureConsumeConstants": all(
            token in volume for token in (
                "trace_refine_kerr_thin_root(",
                "trace_kerr_scaled_null_residual(",
                "trace_kerr_carter_q(",
                "trace_kerr_certified_capture_excision(",
                "KerrRayConstants rayConstants",
            )
        ),
        "bundleVariesQTAndQPhiExplicitly": all(
            token in bundle for token in (
                "max(abs(dConstants.qT), abs(dConstants.qPhi))",
                "constantsPlus.qT", "constantsPlus.qPhi",
                "constantsMinus.qT", "constantsMinus.qPhi",
                "observer contractions are deliberately excluded from the Jacobi RHS",
            )
        ) and all(token not in bundle for token in (
            "constantsPlus.qObs +=", "constantsPlus.qObsOverZamo +=",
            "constantsMinus.qObs -=", "constantsMinus.qObsOverZamo -=",
        )),
        "transferConsumesConstants": "KerrRayConstants rayConstants" in disk and
            "float eObs = rayConstants.qObs;" in disk and
            "rayConstants.qT + omega * rayConstants.qPhi" in disk,
        "legacyLzProjectionIsExplicitlyScoped": (
            "kerr_phase1_legacy_photon_lz_over_e" in gr and
            "static inline float kerr_photon_lz_over_e" not in gr and
            gr.count("kerr_phase1_legacy_photon_lz_over_e(") == 1 and
            # Phase 2 removes the projection from production launch,
            # observer diagnostics, and terminal telemetry. The two retained
            # calls are the mathematically valid qT==1 exact-operation Carter
            # branch and the frozen KerrReferenceRayV2 output schema.
            volume.count("kerr_phase1_legacy_photon_lz_over_e(") == 2 and
            all("kerr_phase1_legacy_photon_lz_over_e(" not in source
                for source in (bundle, disk, grmhd, legacy))
        ),
        "grmhdApproximationExposesConstantsDependency": (
            "static inline float disk_grmhd_approx_gfactor" in grmhd and
            "KerrRayConstants rayConstants" in grmhd and
            "doppler * rayConstants.qObsOverZamo" in grmhd
        ),
        "productionCallChainThreadsConstants": all(
            signature_threads_constants(source, function)
            for source, function in call_chain
        ) and volume.count("trace_kerr_adaptive_step(") >= 4
          and volume.count("trace_kerr_certified_capture_excision(") >= 4
          and volume.count("disk_kerr_flow_gfactor(") >= 2,
        "scalarImplicitNegativeControls": all(token not in production for token in (
            "float LzConst",
            "thread float& photonLzOverE",
            "kerr_rhs_hamiltonian(sPlus, a, Lz",
            "kerr_rhs_hamiltonian(sMinus, a, Lz",
            "constantsPlus.qObs +=",
            "constantsPlus.qObsOverZamo +=",
            "constantsMinus.qObs -=",
            "constantsMinus.qObsOverZamo -=",
        )),
        "optInKernelPresent": KERNEL in volume and MACRO in volume,
    }


def build(derived: Path, out_dir: Path) -> tuple[Path, Path, dict[str, object]]:
    if not derived.resolve().is_relative_to(Path("/private/tmp")):
        raise RuntimeError("derived root must remain under /private/tmp")
    command = [
        "xcodebuild", "-project", "Blackhole.xcodeproj", "-scheme", "Blackhole",
        "-configuration", "Release", "-derivedDataPath", str(derived), "clean", "build",
        "CODE_SIGNING_ALLOWED=NO", "MTL_FAST_MATH=NO",
        f"MTL_PREPROCESSOR_DEFINITIONS=$(inherited) {MACRO}=1",
    ]
    completed = run(command)
    log = out_dir / "xcodebuild.log"
    log.write_text(completed.stdout + completed.stderr, encoding="utf-8")
    binary = derived / "Build/Products/Release/Blackhole"
    metallib = derived / "Build/Products/Release/default.metallib"
    if not binary.is_file() or not metallib.is_file():
        raise RuntimeError("opt-in Release products missing")
    abi = run([str(binary), "--validate-packed-abi"])
    return binary, metallib, {
        "command": command,
        "log": str(log),
        "logSha256": sha256(log),
        "binarySha256": sha256(binary),
        "metallibSha256": sha256(metallib),
        "packedAbiPassed": abi.returncode == 0,
        "packedAbiStdout": abi.stdout.strip(),
    }


def make_rows() -> list[tuple[float, ...]]:
    rows: list[tuple[float, ...]] = []
    spins = (-0.9, -0.3, 0.0, 0.7, 0.998)
    states = (
        (4.0, 0.23, -0.8, 0.17, 1.0, 0.8),
        (6.5, 0.7, 0.0, -0.4, 1.7, 0.5),
        (12.0, 1.1, 2.4, 0.03, 0.4, 1.2),
        (30.0, 1.55, -1.0, -0.01, 3.2, 0.2),
        (80.0, 2.7, 0.2, 0.001, 0.9, 1.0),
    )
    for spin in spins:
        for radius, theta, lz, pr, obs, ratio in states:
            rows.append((lz, obs, ratio, spin, 0.0, radius, theta, 0.37, pr, -0.11, 0.0, 0.0))
    return rows


def run_bundle_equivalence_fixture(
    baseline_product_dir: Path,
    candidate_product_dir: Path,
    out_dir: Path,
) -> dict[str, object]:
    products = {
        "baseline": baseline_product_dir.resolve(),
        "candidate": candidate_product_dir.resolve(),
    }
    rows: dict[str, object] = {}
    for label, product_dir in products.items():
        binary = product_dir / "Blackhole"
        metallib = product_dir / "default.metallib"
        if not binary.is_file() or not metallib.is_file():
            raise RuntimeError(f"{label} production product is incomplete: {product_dir}")
        case_dir = out_dir / label
        case_dir.mkdir(parents=True, exist_ok=True)
        image = case_dir / "image.ppm"
        command = [
            str(binary),
            "--width", "8", "--height", "6", "--preset", "fast",
            "--kerr-chart", "bl",  # BL-integrator contract; KS is the render default
            "--metric", "kerr", "--spin", "0.5",
            "--camX", "10", "--camY", "0", "--camZ", "3", "--fov", "45",
            "--disk-mode", "thin", "--disk-model", "flow",
            "--disk-physics-mode", "thin",
            "--visible-mode", "on", "--visible-policy", "physical",
            "--teff-model", "grmhd-hybrid", "--ray-bundle", "jacobian",
            "--presentation-mode", "scientific", "--look", "linear",
            "--realism-profile", "physical", "--background", "off",
            "--maxSteps", "6400", "--h", "0.01", "--kerr-tol", "0.0001",
            "--output", str(image), "--debug",
            "--collisions-out", str(case_dir / "requested.collisions.bin"),
        ]
        completed = run(command)
        log = case_dir / "render.log"
        log.write_text(completed.stdout + completed.stderr, encoding="utf-8")
        collisions = case_dir / "image.collisions.bin"
        if not image.is_file() or not collisions.is_file():
            raise RuntimeError(f"{label} bundle fixture outputs missing")
        active_token = "rayBundle=(requested=true,active=true,jacobian=true"
        legacy_observer_token = "observer=(requested=legacy,"
        rows[label] = {
            "productDir": str(product_dir),
            "binarySha256": sha256(binary),
            "metallibSha256": sha256(metallib),
            "command": command,
            "rayBundleJacobianActive": active_token in log.read_text(encoding="utf-8"),
            "legacyDefaultObserverRequested": legacy_observer_token in log.read_text(encoding="utf-8"),
            "image": str(image),
            "imageSha256": sha256(image),
            "collisions": str(collisions),
            "collisionsSha256": sha256(collisions),
            "log": str(log),
            "logSha256": sha256(log),
        }

    baseline = rows["baseline"]
    candidate = rows["candidate"]
    image_exact = Path(str(baseline["image"])).read_bytes() == Path(str(candidate["image"])).read_bytes()
    collision_exact = (
        Path(str(baseline["collisions"])).read_bytes() ==
        Path(str(candidate["collisions"])).read_bytes()
    )
    control_dir = out_dir / "candidate_jacobian_off"
    control_dir.mkdir(parents=True, exist_ok=True)
    control_image = control_dir / "image.ppm"
    control_command = list(candidate["command"])
    control_command[control_command.index("--ray-bundle") + 1] = "on"
    control_command[control_command.index("--output") + 1] = str(control_image)
    control_command[control_command.index("--collisions-out") + 1] = str(
        control_dir / "requested.collisions.bin"
    )
    control_completed = run(control_command)
    control_log = control_dir / "render.log"
    control_log.write_text(
        control_completed.stdout + control_completed.stderr, encoding="utf-8"
    )
    control_collisions = control_dir / "image.collisions.bin"
    if not control_image.is_file() or not control_collisions.is_file():
        raise RuntimeError("candidate jacobian-off control outputs missing")
    jacobian_changes_image = (
        Path(str(candidate["image"])).read_bytes() != control_image.read_bytes()
    )
    jacobian_changes_collision = (
        Path(str(candidate["collisions"])).read_bytes() != control_collisions.read_bytes()
    )
    control = {
        "command": control_command,
        "rayBundleActiveJacobianOff": (
            "rayBundle=(requested=true,active=true,jacobian=false" in
            control_log.read_text(encoding="utf-8")
        ),
        "image": str(control_image),
        "imageSha256": sha256(control_image),
        "collisions": str(control_collisions),
        "collisionsSha256": sha256(control_collisions),
        "log": str(control_log),
        "logSha256": sha256(control_log),
        "jacobianChangesImage": jacobian_changes_image,
        "jacobianChangesCollision": jacobian_changes_collision,
    }
    passed = (
        bool(baseline["rayBundleJacobianActive"]) and
        bool(candidate["rayBundleJacobianActive"]) and
        bool(baseline["legacyDefaultObserverRequested"]) and
        bool(candidate["legacyDefaultObserverRequested"]) and
        bool(control["rayBundleActiveJacobianOff"]) and
        (jacobian_changes_image or jacobian_changes_collision) and
        image_exact and collision_exact
    )
    return {
        "status": "PASS" if passed else "FAIL",
        "passed": passed,
        "scope": "8x6 Kerr a=0.5 legacy-default observer thin visible reference; active center+four+jacobian bundle",
        "imageByteExact": image_exact,
        "collisionByteExact": collision_exact,
        "products": rows,
        "jacobianOffControl": control,
    }


def main() -> int:
    args = parse_args()
    out_dir = args.out_dir.resolve()
    derived = args.derived_root.resolve()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    contract = source_contract()
    if not all(contract.values()):
        raise RuntimeError(f"source contract failed: {contract}")

    binary = derived / "Build/Products/Release/Blackhole"
    metallib = derived / "Build/Products/Release/default.metallib"
    if args.no_build:
        if not binary.is_file() or not metallib.is_file():
            raise RuntimeError("--no-build products missing")
        abi = run([str(binary), "--validate-packed-abi"])
        build_info: dict[str, object] = {
            "command": None,
            "binarySha256": sha256(binary),
            "metallibSha256": sha256(metallib),
            "packedAbiPassed": abi.returncode == 0,
            "packedAbiStdout": abi.stdout.strip(),
        }
    else:
        binary, metallib, build_info = build(derived, out_dir)

    rows = make_rows()
    input_path = out_dir / "inputs.bin"
    output_path = out_dir / "outputs.bin"
    payload = bytearray()
    for index, row in enumerate(rows):
        payload += ROW.pack(1, 64, index, 1, *row)
    input_path.write_bytes(payload)

    runner_source = out_dir / "runner.swift"
    runner_binary = out_dir / "runner"
    runner_source.write_text(RUNNER, encoding="utf-8")
    sdk_path = run(["xcrun", "--sdk", "macosx", "--show-sdk-path"]).stdout.strip()
    swift_target = f"{platform.machine()}-apple-macosx26.0"
    run(["xcrun", "swiftc", "-sdk", sdk_path, "-target", swift_target,
         str(runner_source), "-framework", "Foundation", "-framework", "Metal",
         "-o", str(runner_binary)])
    run([str(runner_binary), str(metallib), str(input_path), str(output_path), str(len(rows))])
    raw = output_path.read_bytes()
    if len(raw) != len(rows) * ROW.size:
        raise RuntimeError("output size mismatch")

    checks: list[dict[str, object]] = []
    max_delta = 0.0
    for index, row in enumerate(rows):
        values = ROW.unpack_from(raw, index * ROW.size)
        header = values[:4]
        constants = values[4:8]
        deltas = values[8:]
        expected_constants = struct.pack("<4f", 1.0, -row[0], row[1], row[2])
        actual_constants = raw[index * ROW.size + 16:index * ROW.size + 32]
        row_max = max(abs(float(value)) for value in deltas)
        max_delta = max(max_delta, row_max)
        passed = header == (1, 64, index, 1) and actual_constants == expected_constants and row_max == 0.0
        checks.append({
            "id": index,
            "passed": passed,
            "header": header,
            "constants": constants,
            "maxRhsDelta": row_max,
        })

    if (args.baseline_product_dir is None) != (args.candidate_product_dir is None):
        raise RuntimeError("bundle equivalence requires both product-directory arguments")
    bundle_equivalence = None
    if args.baseline_product_dir is not None and args.candidate_product_dir is not None:
        bundle_equivalence = run_bundle_equivalence_fixture(
            args.baseline_product_dir,
            args.candidate_product_dir,
            out_dir / "ray_bundle_active_equivalence",
        )

    passed = all(item["passed"] for item in checks) and (
        bundle_equivalence is None or bool(bundle_equivalence["passed"])
    )
    report = {
        "schema": "kerr_ray_constants_phase1_validation_v1",
        "status": "PASS" if passed else "FAIL",
        "scope": "frozen Phase-1 E-infinity-normalized compatibility probe; does not evaluate the production signed/zero-qT launch",
        "sourceContract": contract,
        "rowCount": len(rows),
        "exactConstantRows": sum(1 for item in checks if item["passed"]),
        "maximumBinary32RhsDelta": max_delta,
        "rayBundleActiveEquivalence": bundle_equivalence,
        "optInKernel": KERNEL,
        "build": build_info,
        "artifacts": {
            "inputs": str(input_path), "inputsSha256": sha256(input_path),
            "outputs": str(output_path), "outputsSha256": sha256(output_path),
            "runnerSha256": sha256(runner_binary),
        },
        "checks": checks,
        "scopeLimits": [
            "the opt-in V1 probe intentionally fixes q_t=1 and q_r/q_theta in the historical E_infinity gauge",
            "byte-exact Phase-1 equivalence is a compatibility gate, not evidence for the current production launch gauge",
            "signed/zero q_t production launch and direct q.u coverage belong to the separate Phase-2 validator",
            "GRMHD approximate g-factor remains a Schwarzschild-style diagnostic proxy, not covariant signed-q_t transfer",
            "the frozen KerrReferenceRayV2 external schema retains its legacy Lz/E projection and must not be used for q_t=0",
        ],
    }
    report_path = out_dir / "validation.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{report['status']}: {len(rows)} rows, max RHS delta={max_delta:.9g}")
    print(report_path)
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(2)
