#!/usr/bin/env python3
"""Validate certified MRI T_eff playback through the production warm renderer.

This is a radiative-bridge/runtime contract test, not a validation of MRI
physics.  It deliberately supplies only axisymmetric one-point T_eff changes:
no local shearing-box phase, Fourier mode, spiral, or global morphology is
mapped into the disk.  The positive fixture must produce a schema-v3,
source/hash/builder-bound atlas stack and phase-dependent raw linear radiance.
An otherwise identical fixture missing one certification declaration must be
rejected before the GUI or pipeline can approve a beauty re-render.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

try:
    import h5py
    import numpy as np
except (ImportError, ModuleNotFoundError):
    candidates = (
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
    )
    for candidate in candidates:
        if not candidate or Path(candidate).resolve() == Path(sys.executable).resolve():
            continue
        probe = subprocess.run(
            [candidate, "-c", "import h5py, numpy"],
            capture_output=True,
        )
        if probe.returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
MRI_SCRIPTS = ROOT / "Blackhole/scripts"
sys.path.insert(0, str(MRI_SCRIPTS))

from build_shearing_box_atlas_stack import validate_stack_manifest  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
from mri_identity_fixture import attach_external_mri_identity  # noqa: E402
from swift_toolchain import swift_compile_prefix  # noqa: E402


PREPARE = MRI_SCRIPTS / "prepare_external_mri_atlas_stack.py"
PIPELINE = ROOT / "Blackhole/run_pipeline.sh"
SOURCE_MODEL = "mri-shearing-box-disk-v1"
SOURCE_PROFILE = "mri-shearing-box-data-v1"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--derived-data",
        default=os.environ.get(
            "BH_DERIVED_DATA_PATH",
            "/private/tmp/BlackholeMRI_RadiativeTeff_DD",
        ),
    )
    parser.add_argument(
        "--out-dir",
        default="/private/tmp/bh_mri_radiative_teff_playback",
    )
    parser.add_argument("--width", type=int, default=96)
    parser.add_argument("--height", type=int, default=54)
    parser.add_argument("--atlas-width", type=int, default=48)
    parser.add_argument("--atlas-height", type=int, default=24)
    parser.add_argument(
        "--no-build",
        action="store_true",
        help="reuse an existing safe/precise Release renderer",
    )
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def json_tail(text: str) -> dict[str, Any]:
    """Decode the final pretty-printed JSON object after builder log lines."""
    starts = [index for index, char in enumerate(text) if char == "{"]
    for start in reversed(starts):
        try:
            value = json.loads(text[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return {}


def write_snapshot(
    path: Path,
    *,
    orbit: float,
    teff_kelvin: float,
    series: str,
    stress_scale: float,
    certify_teff: bool,
) -> None:
    """Write a spatially phase-free external shearing-box fixture."""
    nx, ny, nz = 8, 10, 7
    z = np.linspace(-2.0, 2.0, nz, dtype=np.float64)
    vertical = np.exp(-0.5 * z * z)
    shape = (nx, ny, nz)
    bx = np.broadcast_to(0.18 * vertical, shape).copy()
    by = np.broadcast_to(-stress_scale * vertical, shape).copy()
    rho = np.broadcast_to(vertical, shape).copy()
    temperature = np.full(shape, teff_kelvin, dtype=np.float64)
    with h5py.File(path, "w") as h5:
        h5.create_dataset("z", data=z)
        h5.create_dataset("Bx", data=bx)
        h5.create_dataset("By", data=by)
        h5.create_dataset("rho", data=rho)
        h5.create_dataset("temperature", data=temperature)
        h5.attrs["mri_series_id"] = series
        h5.attrs["orbits_evolved"] = orbit
        h5.attrs["radiative_photosphere"] = True
        if certify_teff:
            h5.attrs["temperature_is_teff"] = True
        h5.attrs["temperature_units"] = "K"
        h5.attrs["radiation_enabled"] = True
        h5.attrs["energy_equation_enabled"] = True
        h5.attrs["fixture_contract"] = (
            "axisymmetric one-point T_eff runtime gate; not MRI-physics evidence"
        )
        attach_external_mri_identity(
            h5,
            run_id=f"{series}-run",
            series_id=series,
            snapshot_id=f"{series}-orbit-{orbit:.6f}",
            orbit=orbit,
            grid_shape_xyz=(nx, ny, nz),
            domain_extents_xyz={
                "x": (-0.5, 0.5),
                "y": (-1.0, 1.0),
                "z": (-2.0, 2.0),
            },
            temperature_dataset="temperature" if certify_teff else None,
            temperature_units="K" if certify_teff else None,
        )


def source_is_axisymmetric(path: Path) -> bool:
    with h5py.File(path, "r") as h5:
        for name in ("Bx", "By", "rho", "temperature"):
            values = np.asarray(h5[name], dtype=np.float64)
            if not np.all(values == values[0, 0, :][None, None, :]):
                return False
    return True


def prepare_stack(
    selected: Path,
    cache_root: Path,
    atlas_width: int,
    atlas_height: int,
) -> tuple[subprocess.CompletedProcess[str], dict[str, Any]]:
    result = subprocess.run(
        [
            sys.executable,
            str(PREPARE),
            "--selected",
            str(selected),
            "--cache-root",
            str(cache_root),
            "--width",
            str(atlas_width),
            "--height",
            str(atlas_height),
            "--minimum-frames",
            "2",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    return result, json_tail(result.stdout if result.returncode == 0 else result.stderr)


def swift_descriptor_probe(
    out_dir: Path,
    cache_root: Path,
    positive_source: Path,
    negative_source: Path,
) -> tuple[int, dict[str, Any], str]:
    harness = out_dir / "MRIPlaybackDescriptorHarness.swift"
    harness.write_text(
        r'''
import Foundation

@main
struct MRIPlaybackDescriptorHarness {
    static func main() throws {
        let positive = ProjectPaths.preparedMRIAtlasStack(sourceDataPath: CommandLine.arguments[1])
        let negative = ProjectPaths.preparedMRIAtlasStack(sourceDataPath: CommandLine.arguments[2])
        let payload: [String: Any] = [
            "positiveAccepted": positive != nil,
            "positiveRendersTemporalRadiance": positive?.rendersTemporalRadiance == true,
            "positiveRadiativePhotosphere": positive?.radiativePhotosphere == true,
            "positiveTemperatureIsTeff": positive?.temperatureIsTeff == true,
            "positiveFrameCount": positive?.frames.count ?? 0,
            "negativeRejected": negative == nil,
            "negativeRendersTemporalRadiance": negative?.rendersTemporalRadiance == true,
        ]
        let data = try JSONSerialization.data(
            withJSONObject: payload,
            options: [.prettyPrinted, .sortedKeys]
        )
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
    }
}
''',
        encoding="utf-8",
    )
    binary = out_dir / "mri_descriptor_probe"
    swift_prefix, swift_env = swift_compile_prefix()
    compile_result = subprocess.run(
        [
            *swift_prefix,
            str(ROOT / "tools/GargantuaLauncher/LauncherModels.swift"),
            str(harness),
            "-o",
            str(binary),
        ],
        cwd=ROOT,
        env=swift_env,
        text=True,
        capture_output=True,
    )
    if compile_result.returncode != 0:
        return compile_result.returncode, {}, compile_result.stderr
    environment = os.environ.copy()
    environment["BH_PROJECT_ROOT"] = str(ROOT)
    environment["BH_CACHE_ROOT"] = str(cache_root)
    run = subprocess.run(
        [str(binary), str(positive_source), str(negative_source)],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
    )
    try:
        payload = json.loads(run.stdout)
    except json.JSONDecodeError:
        payload = {}
    diagnostic = (compile_result.stderr + run.stderr)[-4000:]
    return run.returncode, payload, diagnostic


def radiative_spatial_x_rejection_mutant(
    manifest_path: Path,
    cache_root: Path,
) -> Path:
    """Create a hash-consistent mutant that violates frame-local x constancy."""
    target = cache_root / "mri_atlas_stacks/radiative_spatial_x_rejection_mutant"
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(manifest_path.parent, target)
    control_manifest_path = target / "manifest.json"
    manifest = json.loads(control_manifest_path.read_text(encoding="utf-8"))
    for entry in manifest["frames"]:
        atlas = target / str(entry["path"])
        sidecar = target / str(entry["sidecarPath"])
        values = np.fromfile(atlas, dtype="<f4").reshape(-1, 4)
        # Change x only and rebind every hash. The values remain inside the
        # former certified range, so rejection specifically proves that a
        # spatial x pattern cannot enter through a hash-valid radiative atlas.
        values[:, 0] = np.linspace(0.70, 1.60, values.shape[0], dtype=np.float32)
        values.astype("<f4", copy=False).tofile(atlas)
        atlas_hash = sha256(atlas)
        metadata = json.loads(sidecar.read_text(encoding="utf-8"))
        metadata["atlasSHA256"] = atlas_hash
        metadata["validationFixture"] = {
            "kind": "radiative-spatial-x-rejection-mutant",
            "builderOutput": False,
            "scientificEvidence": False,
            "modifiedChannel": "temperature_multiplier",
        }
        metadata["mapping"]["temperatureSpatialMapping"] = (
            "forbidden synthetic spatial-x rejection mutant; not builder output"
        )
        sidecar.write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        entry["atlasSHA256"] = atlas_hash
        entry["metadataSHA256"] = sha256(sidecar)
    manifest["validationFixture"] = {
        "kind": "radiative-spatial-x-rejection-mutant",
        "builderOutput": False,
        "scientificEvidence": False,
    }
    control_manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.utime(target, None)
    return control_manifest_path


def read_linear32(path: Path, width: int, height: int) -> np.ndarray:
    values = np.fromfile(path, dtype="<f4")
    expected = width * height * 4
    if values.size != expected:
        raise ValueError(f"{path}: expected {expected} float32 values, got {values.size}")
    image = values.reshape(height, width, 4)[..., :3].astype(np.float64)
    if not np.all(np.isfinite(image)):
        raise ValueError(f"{path}: raw-linear frame contains non-finite values")
    return image


def nrmse(reference: np.ndarray, candidate: np.ndarray) -> float:
    scale = max(float(np.sqrt(np.mean(reference * reference))), 1.0e-20)
    return float(np.sqrt(np.mean((candidate - reference) ** 2))) / scale


def terminal_status(path: Path) -> tuple[dict[str, int], dict[str, Any]]:
    """Read the direct-linear renderer's authoritative terminal ledger.

    Warm playback uses the lite32/direct-linear kernel and does not promise a
    legacy collision-record artifact.  Its complete primary-ray ledger is
    written beside the raw-linear frame.
    """
    metadata_path = Path(str(path) + ".json")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    names = (
        "unset",
        "diskHit",
        "horizonCapture",
        "outerEscape",
        "invalidState",
        "stepLimit",
        "adaptiveRejectLimit",
    )
    raw_counts = metadata.get("rayTerminalCounts")
    if not isinstance(raw_counts, dict):
        raise ValueError("raw-linear metadata is missing rayTerminalCounts")
    counts = {name: int(raw_counts.get(name, 0)) for name in names}
    known = set(names)
    counts["unknown"] = sum(
        int(value) for name, value in raw_counts.items() if name not in known
    )
    counts["total"] = sum(counts[name] for name in names) + counts["unknown"]
    counts["accepted"] = (
        counts["diskHit"] + counts["horizonCapture"] + counts["outerEscape"]
    )
    return counts, metadata


class ServeClient:
    def __init__(self, argv: list[str], environment: dict[str, str]) -> None:
        self.process = subprocess.Popen(
            [*argv, "--serve"],
            cwd=ROOT,
            env=environment,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        if self.process.stdin is None or self.process.stdout is None:
            raise RuntimeError("failed to create warm-renderer pipes")
        self.lines: queue.Queue[str | None] = queue.Queue()
        self.tail: list[str] = []
        self.reader = threading.Thread(target=self._read_lines, daemon=True)
        self.reader.start()

    def _read_lines(self) -> None:
        assert self.process.stdout is not None
        for line in self.process.stdout:
            self.lines.put(line)
        self.lines.put(None)

    def _line(self, timeout: float) -> str:
        try:
            value = self.lines.get(timeout=timeout)
        except queue.Empty as error:
            raise TimeoutError(f"warm renderer timed out; tail={self.tail[-12:]}") from error
        if value is None:
            raise RuntimeError(
                f"warm renderer exited {self.process.poll()}; tail={self.tail[-12:]}"
            )
        value = value.strip()
        if value:
            self.tail.append(value)
            self.tail = self.tail[-100:]
        return value

    def wait_prefix(self, prefix: str, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0.0:
                raise TimeoutError(f"did not receive {prefix!r}; tail={self.tail[-12:]}")
            value = self._line(remaining)
            if value.startswith("SERVE_ERROR"):
                raise RuntimeError(value)
            if value.startswith(prefix):
                return value

    def request(self, command: str, seq: int, timeout: float = 45.0) -> tuple[float, str]:
        assert self.process.stdin is not None
        start = time.perf_counter()
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()
        signal = self.wait_prefix(f"SERVE_FRAME {seq}", timeout)
        return time.perf_counter() - start, signal

    def close(self) -> None:
        try:
            if self.process.poll() is None:
                assert self.process.stdin is not None
                self.process.stdin.write("quit\n")
                self.process.stdin.flush()
                self.process.wait(timeout=5)
        except (BrokenPipeError, subprocess.TimeoutExpired):
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()


def has_pair(argv: list[str], flag: str, value: str) -> bool:
    return any(
        argv[index:index + 2] == [flag, value]
        for index in range(len(argv) - 1)
    )


def atlas_stack_evidence(manifest_path: Path) -> dict[str, Any]:
    manifest = validate_stack_manifest(manifest_path, minimum_frames=2)
    spatially_constant = True
    mappings_fail_closed = True
    source_hashes_bound = True
    multipliers: list[float] = []
    frame_rows: list[dict[str, Any]] = []
    for entry in manifest["frames"]:
        atlas = manifest_path.parent / str(entry["path"])
        sidecar = Path(str(atlas) + ".json")
        metadata = json.loads(sidecar.read_text(encoding="utf-8"))
        values = np.fromfile(atlas, dtype="<f4").reshape(
            int(metadata["height"]), int(metadata["width"]), 4
        )
        first = values[0, 0]
        spatially_constant &= bool(np.all(values == first[None, None, :]))
        mapping = metadata.get("mapping", {})
        mappings_fail_closed &= (
            mapping.get("contract") == "axisymmetric-local-moments-v1"
            and mapping.get("globalAzimuthalMorphologyApplied") is False
            and mapping.get("globalFourierPhaseSurrogateApplied") is False
            and mapping.get("globalShearWindingApplied") is False
            and mapping.get("globalPhaseIsMeasured") is False
            and "no local-box spatial phase is mapped"
            in str(mapping.get("correlationExtentPolicy", ""))
        )
        source = Path(str(metadata.get("source", ""))).expanduser()
        source_hashes_bound &= (
            source.is_file()
            and sha256(source) == entry.get("sourceSHA256")
            and metadata.get("sourceSHA256") == entry.get("sourceSHA256")
        )
        multipliers.append(float(first[0]))
        frame_rows.append(
            {
                "atlas": str(atlas),
                "source": str(source),
                "time": float(entry["time"]),
                "orbit": float(entry["orbit"]),
                "temperatureMultiplier": float(first[0]),
                "activity": float(first[1]),
                "vrPerturbation": float(first[2]),
                "vphiScale": float(first[3]),
                "atlasSHA256": sha256(atlas),
            }
        )
    interpretation = manifest.get("sourceInterpretation", {})
    return {
        "manifest": str(manifest_path),
        "schemaVersion": manifest.get("schemaVersion"),
        "scientificPromotion": manifest.get("scientificPromotion"),
        "radiativePhotosphere": interpretation.get("radiativePhotosphere"),
        "temperatureIsTeff": interpretation.get("temperatureIsTeff"),
        "globalMorphologyProvided": interpretation.get("globalMorphologyProvided"),
        "spatiallyConstantAtlases": spatially_constant,
        "mappingsFailClosed": mappings_fail_closed,
        "sourceHashesBound": source_hashes_bound,
        "temperatureMultipliers": multipliers,
        "temperatureMultipliersStrictlyIncrease": all(
            right > left for left, right in zip(multipliers, multipliers[1:])
        ),
        "frames": frame_rows,
    }


def renderer_pipeline_command(
    args: argparse.Namespace,
    manifest_path: Path,
    first_frame: Path,
    output: Path,
    raw_linear: Path,
    collisions: Path,
) -> list[str]:
    command = [
        str(PIPELINE),
        "--source-model",
        SOURCE_MODEL,
        "--disk-atlas",
        str(first_frame),
        "--disk-atlas-stack",
        str(manifest_path),
        "--disk-time",
        "0.0",
        "--quality",
        "preview",
        "--width",
        str(args.width),
        "--height",
        str(args.height),
        "--ssaa",
        "1",
        "--maxSteps",
        "1600",
        "--h",
        "0.02",
        "--metric",
        "kerr",
        "--spin",
        "0.6",
        "--camX",
        "0",
        "--camY",
        "-18.0",
        "--camZ",
        "5.54",
        "--fov",
        "58",
        "--roll",
        "0",
        "--presentation",
        "eye",
        "--camera-model",
        "eye",
        "--realism-profile",
        SOURCE_PROFILE,
        "--look",
        "realistic",
        "--eye-photometric",
        "auto",
        "--scientific-master-out",
        str(raw_linear),
        "--collisions-out",
        str(collisions),
        "--output",
        str(output),
    ]
    if args.no_build:
        command.append("--no-build")
    return command


def run_warm_renderer(
    args: argparse.Namespace,
    out_dir: Path,
    cache_root: Path,
    manifest_path: Path,
    first_frame: Path,
) -> dict[str, Any]:
    output = out_dir / "radiative_teff_playback.ppm"
    raw_linear = out_dir / "radiative_teff_playback.linear32f32"
    collisions = out_dir / "radiative_teff_playback_collisions.bin"
    command_file = out_dir / "radiative_teff_renderer.cmd"
    command_file.unlink(missing_ok=True)
    command = renderer_pipeline_command(
        args,
        manifest_path,
        first_frame,
        output,
        raw_linear,
        collisions,
    )
    environment = os.environ.copy()
    environment["BH_DERIVED_DATA_PATH"] = str(Path(args.derived_data).expanduser().resolve())
    environment["BH_BUILD_CONFIGURATION"] = "Release"
    environment.pop("BH_ALLOW_PREVIEW_FAST_MATH", None)
    environment["BH_CACHE_ROOT"] = str(cache_root)
    environment["BH_PRINT_CMD"] = str(command_file)
    environment["BH_ETA_RELAY"] = "none"
    prepared = subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
    )
    argv = (
        [line for line in command_file.read_text(encoding="utf-8").splitlines() if line]
        if command_file.is_file()
        else []
    )
    expected_binary = (
        Path(args.derived_data).expanduser().resolve()
        / "Build/Products/Release/Blackhole"
    )
    command_contract = (
        prepared.returncode == 0
        and len(argv) >= 2
        and Path(argv[0]).resolve() == expected_binary
        and has_pair(argv, "--realism-profile", SOURCE_PROFILE)
        and has_pair(argv, "--disk-atlas-stack", str(manifest_path))
        and has_pair(argv, "--disk-atlas", str(first_frame))
        # run_pipeline.sh translates the public scientific-master request to
        # the renderer's canonical raw-linear ABI flag.  Validate the command
        # that is actually executed, rather than the wrapper-only spelling.
        and has_pair(argv, "--hdr-out", str(raw_linear))
    )
    if not command_contract:
        return {
            "prepared": False,
            "preparationExit": prepared.returncode,
            "preparationTail": (prepared.stdout + prepared.stderr)[-5000:],
            "command": argv,
            "commandContract": False,
            "binary": str(expected_binary),
            "frames": [],
        }

    frames: list[dict[str, Any]] = []
    images: list[np.ndarray] = []
    client: ServeClient | None = None
    try:
        client = ServeClient(argv, environment)
        ready_signal = client.wait_prefix("SERVE_READY", 90.0)
        initial_signal = client.wait_prefix("SERVE_FRAME 0", 90.0)
        for seq, phase in enumerate((0.0, 0.5, 1.0), start=1):
            latency, signal = client.request(f"time {phase:.6f} {seq}", seq)
            image = read_linear32(raw_linear, args.width, args.height).copy()
            ledger, metadata = terminal_status(raw_linear)
            artifact = out_dir / f"radiative_teff_phase_{phase:.1f}.linear32f32"
            shutil.copyfile(raw_linear, artifact)
            shutil.copyfile(
                Path(str(raw_linear) + ".json"),
                Path(str(artifact) + ".json"),
            )
            images.append(image)
            frames.append(
                {
                    "phase": phase,
                    "latencySeconds": latency,
                    "signal": signal,
                    "rawLinear": str(artifact),
                    "rawLinearSHA256": sha256(artifact),
                    "integratedPositiveRadiance": float(np.sum(np.maximum(image, 0.0))),
                    "minimumChannel": float(np.min(image)),
                    "maximumChannel": float(np.max(image)),
                    "terminalLedger": ledger,
                    "terminalMetadata": {
                        "rayTerminalExpectedRays": metadata.get(
                            "rayTerminalExpectedRays"
                        ),
                        "rayTerminalLedgerComplete": metadata.get(
                            "rayTerminalLedgerComplete"
                        ),
                        "rayTerminalConsistencyFailures": metadata.get(
                            "rayTerminalConsistencyFailures"
                        ),
                        "rayTerminalDiagnosticExemption": metadata.get(
                            "rayTerminalDiagnosticExemption"
                        ),
                        "rayTerminalAccountingScope": metadata.get(
                            "rayTerminalAccountingScope"
                        ),
                    },
                    "metalMathMode": metadata.get("metalMathMode"),
                    "realismProfile": metadata.get("realismProfile"),
                    "intrinsicSourceContract": metadata.get("intrinsicSourceContract"),
                    "proceduralDiskTurbulenceEnabled": metadata.get(
                        "proceduralDiskTurbulenceEnabled"
                    ),
                    "proceduralPCDEnabled": metadata.get("proceduralPCDEnabled"),
                    "phenomenologicalAtlasHotSkinEnabled": metadata.get(
                        "phenomenologicalAtlasHotSkinEnabled"
                    ),
                }
            )
    except (OSError, RuntimeError, TimeoutError, ValueError) as error:
        return {
            "prepared": True,
            "preparationExit": prepared.returncode,
            "preparationTail": (prepared.stdout + prepared.stderr)[-5000:],
            "command": argv,
            "commandContract": command_contract,
            "binary": str(expected_binary),
            "binarySHA256": sha256(expected_binary) if expected_binary.is_file() else None,
            "runtimeError": str(error),
            "rendererTail": client.tail[-30:] if client is not None else [],
            "frames": frames,
        }
    finally:
        if client is not None:
            client.close()

    raw_hashes = [str(frame["rawLinearSHA256"]) for frame in frames]
    integrated = [float(frame["integratedPositiveRadiance"]) for frame in frames]
    physical_ledgers = all(
        int(frame["terminalLedger"]["accepted"])
        == int(frame["terminalLedger"]["total"])
        and int(frame["terminalLedger"]["total"])
        == int(frame["terminalMetadata"]["rayTerminalExpectedRays"])
        and frame["terminalMetadata"]["rayTerminalLedgerComplete"] is True
        and int(frame["terminalMetadata"]["rayTerminalConsistencyFailures"]) == 0
        and frame["terminalMetadata"]["rayTerminalDiagnosticExemption"] == "none"
        and all(
            int(frame["terminalLedger"][name]) == 0
            for name in (
                "unset",
                "invalidState",
                "stepLimit",
                "adaptiveRejectLimit",
                "unknown",
            )
        )
        for frame in frames
    )
    source_contract = all(
        frame["metalMathMode"] == "safe-precise"
        and frame["realismProfile"] == SOURCE_PROFILE
        and frame["intrinsicSourceContract"] == "mri-data-only-v1"
        and frame["proceduralDiskTurbulenceEnabled"] is False
        and frame["proceduralPCDEnabled"] is False
        and frame["phenomenologicalAtlasHotSkinEnabled"] is False
        for frame in frames
    )
    radiance_monotonic = (
        len(integrated) == 3
        and integrated[1] > integrated[0]
        and integrated[2] > integrated[1]
    )
    endpoint_nrmse = nrmse(images[0], images[-1]) if len(images) == 3 else 0.0
    return {
        "prepared": True,
        "preparationExit": prepared.returncode,
        "preparationTail": (prepared.stdout + prepared.stderr)[-5000:],
        "command": argv,
        "commandContract": command_contract,
        "binary": str(expected_binary),
        "binarySHA256": sha256(expected_binary) if expected_binary.is_file() else None,
        "serveReadySignal": ready_signal,
        "initialFrameSignal": initial_signal,
        "frames": frames,
        "distinctRawLinearFrameCount": len(set(raw_hashes)),
        "integratedPositiveRadiance": integrated,
        "radianceStrictlyIncreasesWithTeff": radiance_monotonic,
        "endpointRawLinearNRMSE": endpoint_nrmse,
        "rawLinearChangesWithPhase": len(set(raw_hashes)) == 3 and endpoint_nrmse > 1.0e-6,
        "terminalLedgersPhysicalOnly": physical_ledgers,
        "sourceContractFailClosed": source_contract,
    }


def negative_pipeline_probe(
    args: argparse.Namespace,
    out_dir: Path,
    cache_root: Path,
    selected: Path,
) -> dict[str, Any]:
    command_file = out_dir / "negative_renderer.cmd"
    output = out_dir / "negative_should_not_render.ppm"
    command_file.unlink(missing_ok=True)
    output.unlink(missing_ok=True)
    environment = os.environ.copy()
    environment["BH_DERIVED_DATA_PATH"] = str(Path(args.derived_data).expanduser().resolve())
    environment["BH_BUILD_CONFIGURATION"] = "Release"
    environment.pop("BH_ALLOW_PREVIEW_FAST_MATH", None)
    environment["BH_CACHE_ROOT"] = str(cache_root)
    environment["BH_PRINT_CMD"] = str(command_file)
    result = subprocess.run(
        [
            str(PIPELINE),
            "--source-model",
            SOURCE_MODEL,
            "--disk-hdf5",
            str(selected),
            "--quality",
            "preview",
            "--width",
            str(args.width),
            "--height",
            str(args.height),
            "--output",
            str(output),
            "--no-build",
        ],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
    )
    diagnostic = result.stdout + result.stderr
    command_emitted = command_file.is_file() and bool(
        command_file.read_text(encoding="utf-8").strip()
    )
    certification_diagnostic = (
        "radiative" in diagnostic.lower()
        and ("t_eff" in diagnostic.lower() or "teff" in diagnostic.lower())
    )
    return {
        "exit": result.returncode,
        "rejected": result.returncode != 0,
        "certificationDiagnosticPresent": certification_diagnostic,
        "rendererCommandEmitted": command_emitted,
        "beautyOutputCreated": output.is_file(),
        "diagnosticTail": diagnostic[-5000:],
    }


def main() -> None:
    args = parse_args()
    if min(args.width, args.height, args.atlas_width, args.atlas_height) <= 0:
        raise SystemExit("render and atlas dimensions must be positive")

    out_dir = Path(args.out_dir).expanduser().resolve()
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    cache_root = out_dir / "cache"
    positive_dir = out_dir / "positive_hdf5"
    negative_dir = out_dir / "negative_hdf5"
    missing_identity_dir = out_dir / "missing_identity_hdf5"
    positive_dir.mkdir()
    negative_dir.mkdir()
    missing_identity_dir.mkdir()

    positive_sources: list[Path] = []
    negative_sources: list[Path] = []
    teff_values = (4.5e6, 6.0e6, 7.5e6)
    for index, (orbit, teff) in enumerate(zip((10.0, 11.0, 12.0), teff_values)):
        positive = positive_dir / f"radiative_{index:02d}.h5"
        negative = negative_dir / f"missing_teff_cert_{index:02d}.h5"
        write_snapshot(
            positive,
            orbit=orbit,
            teff_kelvin=teff,
            series="radiative-teff-positive-v1",
            stress_scale=0.72 + 0.03 * index,
            certify_teff=True,
        )
        write_snapshot(
            negative,
            orbit=orbit,
            teff_kelvin=teff,
            series="radiative-teff-missing-cert-v1",
            stress_scale=0.72 + 0.03 * index,
            certify_teff=False,
        )
        positive_sources.append(positive)
        negative_sources.append(negative)

    missing_identity = missing_identity_dir / "missing_identity.h5"
    shutil.copyfile(positive_sources[1], missing_identity)
    with h5py.File(missing_identity, "r+") as h5:
        del h5.attrs["mri_scientific_identity_v1"]

    all_sources = positive_sources + negative_sources + [missing_identity]
    source_hashes_before = {str(path): sha256(path) for path in all_sources}
    fixtures_axisymmetric = all(source_is_axisymmetric(path) for path in all_sources)

    positive_result, positive_prepare = prepare_stack(
        positive_sources[1], cache_root, args.atlas_width, args.atlas_height
    )
    negative_result, negative_prepare = prepare_stack(
        negative_sources[1], cache_root, args.atlas_width, args.atlas_height
    )
    missing_identity_result, missing_identity_prepare = prepare_stack(
        missing_identity,
        cache_root,
        args.atlas_width,
        args.atlas_height,
    )

    manifest_path = Path(str(positive_prepare.get("manifest", "")))
    stack_evidence: dict[str, Any] = {}
    stack_error = ""
    if positive_result.returncode == 0 and manifest_path.is_file():
        try:
            stack_evidence = atlas_stack_evidence(manifest_path)
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
            stack_error = str(error)

    descriptor_rc, descriptor, descriptor_diagnostic = swift_descriptor_probe(
        out_dir,
        cache_root,
        positive_sources[1],
        negative_sources[1],
    )
    spatial_mutant_path: Path | None = None
    spatial_mutant_python_rejected = False
    spatial_mutant_descriptor_rc = -1
    spatial_mutant_descriptor: dict[str, Any] = {}
    spatial_mutant_diagnostic = ""
    if stack_evidence:
        try:
            spatial_mutant_cache = out_dir / "spatial_x_mutant_cache"
            shutil.rmtree(spatial_mutant_cache, ignore_errors=True)
            spatial_mutant_path = radiative_spatial_x_rejection_mutant(
                manifest_path,
                spatial_mutant_cache,
            )
            try:
                validate_stack_manifest(spatial_mutant_path, minimum_frames=2)
            except ValueError:
                spatial_mutant_python_rejected = True
            (
                spatial_mutant_descriptor_rc,
                spatial_mutant_descriptor,
                spatial_mutant_diagnostic,
            ) = (
                swift_descriptor_probe(
                    out_dir,
                    spatial_mutant_cache,
                    positive_sources[1],
                    negative_sources[1],
                )
            )
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
            spatial_mutant_diagnostic = str(error)

    runtime: dict[str, Any] = {}
    if stack_evidence:
        first_frame = Path(str(stack_evidence["frames"][0]["atlas"]))
        runtime = run_warm_renderer(
            args,
            out_dir,
            cache_root,
            manifest_path,
            first_frame,
        )

    negative_pipeline = negative_pipeline_probe(
        args,
        out_dir,
        cache_root,
        negative_sources[1],
    )
    source_hashes_after = {str(path): sha256(path) for path in all_sources}

    checks = {
        "fixturesAreAxisymmetricOnePointFields": fixtures_axisymmetric,
        "atLeastTwoCertifiedExternalSnapshots": len(positive_sources) >= 2,
        "positivePreparationSucceeded": positive_result.returncode == 0,
        "positiveStackSchemaV3": stack_evidence.get("schemaVersion") == 3,
        "positiveStackHashBindingsValid": stack_evidence.get("sourceHashesBound") is True,
        "positiveStackCertificationValid": (
            stack_evidence.get("radiativePhotosphere") is True
            and stack_evidence.get("temperatureIsTeff") is True
        ),
        "positiveStackCannotSelfPromote": stack_evidence.get("scientificPromotion") is False,
        "positiveStackProvidesNoGlobalMorphology": (
            stack_evidence.get("globalMorphologyProvided") is False
            and stack_evidence.get("spatiallyConstantAtlases") is True
            and stack_evidence.get("mappingsFailClosed") is True
        ),
        "positiveTeffMultipliersEvolve": (
            stack_evidence.get("temperatureMultipliersStrictlyIncrease") is True
        ),
        "launcherAcceptsOnlyCertifiedTemporalRadiance": (
            descriptor_rc == 0
            and descriptor.get("positiveAccepted") is True
            and descriptor.get("positiveRendersTemporalRadiance") is True
            and descriptor.get("negativeRejected") is True
            and descriptor.get("negativeRendersTemporalRadiance") is False
        ),
        "allLoadersRejectHashValidRadiativeSpatialXMutant": (
            spatial_mutant_path is not None
            and spatial_mutant_python_rejected
            and spatial_mutant_descriptor_rc == 0
            and spatial_mutant_descriptor.get("positiveAccepted") is False
            and spatial_mutant_descriptor.get("positiveRendersTemporalRadiance") is False
            and spatial_mutant_descriptor.get("negativeRejected") is True
        ),
        "productionWarmCommandUsesMRIDataOnlyProfile": runtime.get("commandContract") is True,
        "rawLinearChangesWithCertifiedTeffPhase": runtime.get("rawLinearChangesWithPhase") is True,
        "rawRadianceIncreasesWithTeff": runtime.get("radianceStrictlyIncreasesWithTeff") is True,
        "terminalLedgerContainsOnlyPhysicalStates": runtime.get("terminalLedgersPhysicalOnly") is True,
        "runtimeDisablesProceduralMorphology": runtime.get("sourceContractFailClosed") is True,
        "missingCertificationPreparationRejected": (
            negative_result.returncode != 0
            and negative_prepare.get("status") == "invalid"
        ),
        "missingScientificIdentityRejected": (
            missing_identity_result.returncode != 0
            and missing_identity_prepare.get("status") == "invalid"
        ),
        "missingCertificationPipelineRejectedBeforeBeauty": (
            negative_pipeline.get("rejected") is True
            and negative_pipeline.get("certificationDiagnosticPresent") is True
            and negative_pipeline.get("rendererCommandEmitted") is False
            and negative_pipeline.get("beautyOutputCreated") is False
        ),
        "sourceHDF5FilesRemainReadOnly": source_hashes_before == source_hashes_after,
    }
    failures = [name for name, passed in checks.items() if not passed]
    report = {
        "passed": not failures,
        "artifactAndRuntimeGuardOnly": True,
        "isMRIPhysicsValidation": False,
        "scientificPromotionAllowed": False,
        "claim": (
            "certified external radiative T_eff changes axisymmetric source radiance "
            "through production warm playback; no global MRI morphology is inferred"
        ),
        "checks": checks,
        "failures": failures,
        "fixtureTeffKelvin": list(teff_values),
        "positiveSources": [str(path) for path in positive_sources],
        "negativeSources": [str(path) for path in negative_sources],
        "positivePreparation": {
            "exit": positive_result.returncode,
            "report": positive_prepare,
            "stdoutTail": positive_result.stdout[-3000:],
            "stderrTail": positive_result.stderr[-3000:],
        },
        "negativePreparation": {
            "exit": negative_result.returncode,
            "report": negative_prepare,
            "stdoutTail": negative_result.stdout[-3000:],
            "stderrTail": negative_result.stderr[-3000:],
        },
        "missingIdentityPreparation": {
            "source": str(missing_identity),
            "exit": missing_identity_result.returncode,
            "report": missing_identity_prepare,
            "stdoutTail": missing_identity_result.stdout[-3000:],
            "stderrTail": missing_identity_result.stderr[-3000:],
        },
        "stackEvidence": stack_evidence,
        "stackValidationError": stack_error,
        "launcherDescriptorProbe": descriptor,
        "launcherDescriptorProbeExit": descriptor_rc,
        "launcherDescriptorProbeDiagnostic": descriptor_diagnostic,
        "radiativeSpatialXRejectionMutant": {
            "manifest": str(spatial_mutant_path) if spatial_mutant_path else None,
            "builderOutput": False,
            "scientificEvidence": False,
            "pythonLoaderRejected": spatial_mutant_python_rejected,
            "launcherDescriptor": spatial_mutant_descriptor,
            "launcherDescriptorExit": spatial_mutant_descriptor_rc,
            "diagnostic": spatial_mutant_diagnostic,
        },
        "productionWarmRuntime": runtime,
        "negativePipelineProbe": negative_pipeline,
    }
    report_path = out_dir / "validation.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "passed": report["passed"],
                "failures": failures,
                "stackEvidence": stack_evidence,
                "launcherDescriptorProbe": descriptor,
                "runtimeSummary": {
                    key: runtime.get(key)
                    for key in (
                        "commandContract",
                        "distinctRawLinearFrameCount",
                        "integratedPositiveRadiance",
                        "endpointRawLinearNRMSE",
                        "terminalLedgersPhysicalOnly",
                    )
                },
                "negativePipelineProbe": negative_pipeline,
            },
            indent=2,
            sort_keys=True,
        )
    )
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
