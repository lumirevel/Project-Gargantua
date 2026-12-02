#!/usr/bin/env python3
"""Exercise the GUI-equivalent MRI Play protocol on the bundled atlas stack.

This is a runtime/artifact guard, not MRI-physics validation.  It launches the
production Release renderer in warm-serve mode, updates the shared atlas texture
with the same ``time <phase> <seq> fast`` messages used by the GUI, records frame
latency, and proves that measured axisymmetric diagnostics update without
inventing a time-varying global morphology or changing the bootstrap NT body.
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

try:
    import h5py
    import numpy as np
except (ImportError, ModuleNotFoundError):
    candidate = Path.home() / "opt/anaconda3/bin/python3"
    if candidate.is_file() and candidate.resolve() != Path(sys.executable).resolve():
        os.execv(str(candidate), [str(candidate), __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
BOOTSTRAP_SCIENTIFIC_LABEL = (
    "preview/bootstrap; Maxwell-stress axisymmetric statistics only; "
    "no radiative Teff or global MRI morphology"
)
SIMULATION_INITIAL_PERTURBATION = {
    "type": "official-strat-random-density-velocity",
    "amp": 0.025,
    "ipert": 1,
    "seedRule": "-1-meshblock_gid",
    "deterministic": True,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--derived-data", default=os.environ.get("BH_DERIVED_DATA_PATH", "/tmp/BlackholeDD_rebuild"))
    parser.add_argument(
        "--configuration",
        choices=("Release", "PreviewRelease"),
        default=os.environ.get("BH_BUILD_CONFIGURATION", "Release"),
        help="Release is safe/precise; PreviewRelease is acknowledged MRI-only fast math",
    )
    parser.add_argument("--out-dir", default="/private/tmp/bh_mri_playback_runtime")
    parser.add_argument("--width", type=int, default=144)
    parser.add_argument("--height", type=int, default=80)
    parser.add_argument(
        "--play-width",
        type=int,
        default=None,
        help="optional lower warm-render size used during Play before restoring width",
    )
    parser.add_argument("--play-height", type=int, default=None)
    parser.add_argument("--max-fast-p95-seconds", type=float, default=0.20)
    parser.add_argument("--no-build", action="store_true")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def percentile(values: list[float], q: float) -> float:
    if not values:
        return math.inf
    ordered = sorted(values)
    return ordered[min(max(math.ceil(q * len(ordered)) - 1, 0), len(ordered) - 1)]


def read_p6(path: Path) -> np.ndarray:
    data = path.read_bytes()
    index = 0

    def token() -> bytes:
        nonlocal index
        while index < len(data) and data[index] in b" \t\r\n":
            index += 1
        start = index
        while index < len(data) and data[index] not in b" \t\r\n":
            index += 1
        return data[start:index]

    if token() != b"P6":
        raise ValueError(f"{path}: expected P6 PPM")
    width, height, maximum = int(token()), int(token()), int(token())
    while index < len(data) and data[index] in b" \t\r\n":
        index += 1
    if maximum != 255:
        raise ValueError(f"{path}: expected 8-bit PPM")
    pixels = np.frombuffer(data, dtype=np.uint8, offset=index)
    if pixels.size != width * height * 3:
        raise ValueError(f"{path}: wrong PPM payload")
    return pixels.reshape(height, width, 3).astype(np.float64) / 255.0


def nrmse(reference: np.ndarray, candidate: np.ndarray) -> float:
    scale = max(float(np.sqrt(np.mean(reference * reference))), 1.0e-12)
    return float(np.sqrt(np.mean((candidate - reference) ** 2))) / scale


def terminal_status(path: Path) -> tuple[np.ndarray, dict[str, int], dict[str, object]]:
    metadata_path = Path(str(path) + ".json")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    stride = int(metadata["collisionStride"])
    payload = np.fromfile(path, dtype=np.uint8)
    if stride < 16 or payload.size % stride != 0:
        raise ValueError("collision payload has an invalid stride/byte count")
    records = payload.reshape(-1, stride)
    status = records[:, 12:16].copy().view("<u4").reshape(-1)
    names = (
        "unset", "diskHit", "horizonCapture", "outerEscape",
        "invalidState", "stepLimit", "adaptiveRejectLimit",
    )
    counts = {name: int(np.count_nonzero(status == index)) for index, name in enumerate(names)}
    counts["unknown"] = int(np.count_nonzero(status > 6))
    counts["total"] = int(status.size)
    counts["accepted"] = counts["diskHit"] + counts["horizonCapture"] + counts["outerEscape"]
    return status, counts, metadata


def read_linear32(path: Path, width: int, height: int) -> np.ndarray:
    values = np.fromfile(path, dtype="<f4")
    if values.size != width * height * 4:
        raise ValueError(f"{path}: expected {width * height * 4} float32 values, got {values.size}")
    image = values.reshape(height, width, 4)[..., :3].astype(np.float64)
    if not np.all(np.isfinite(image)):
        raise ValueError(f"{path}: raw-linear image contains non-finite values")
    return image


def has_pair(argv: list[str], flag: str, value: str) -> bool:
    return any(argv[index:index + 2] == [flag, value] for index in range(len(argv) - 1))


def replacing_pair(argv: list[str], flag: str, value: str) -> list[str]:
    result = list(argv)
    try:
        index = result.index(flag)
    except ValueError as exc:
        raise ValueError(f"translated renderer command is missing {flag}") from exc
    if index + 1 >= len(result):
        raise ValueError(f"translated renderer command has no value for {flag}")
    result[index + 1] = value
    return result


def preserve_frame(source: Path, out_dir: Path, stem: str) -> tuple[Path, Path]:
    ppm = out_dir / f"{stem}.ppm"
    png = out_dir / f"{stem}.png"
    shutil.copyfile(source, ppm)
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "Blackhole/scripts/ppm_to_png.py"),
            "--input", str(ppm),
            "--output", str(png),
        ],
        cwd=ROOT,
        check=True,
    )
    return ppm, png


class ServeClient:
    def __init__(self, argv: list[str]) -> None:
        self.process = subprocess.Popen(
            [*argv, "--serve"],
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        if (
            self.process.stdin is None
            or self.process.stdout is None
            or self.process.stderr is None
        ):
            raise RuntimeError("failed to create warm-renderer pipes")
        self.lines: queue.Queue[str | None] = queue.Queue()
        self.reader = threading.Thread(target=self._read_lines, daemon=True)
        self.stderr_reader = threading.Thread(target=self._read_stderr, daemon=True)
        self.stderr_tail: list[str] = []
        self.reader.start()
        self.stderr_reader.start()
        self.tail: list[str] = []

    def _read_lines(self) -> None:
        assert self.process.stdout is not None
        for value in self.process.stdout:
            self.lines.put(value)
        self.lines.put(None)

    def _read_stderr(self) -> None:
        assert self.process.stderr is not None
        for value in self.process.stderr:
            value = value.strip()
            if value:
                self.stderr_tail.append(value)
                self.stderr_tail = self.stderr_tail[-80:]

    def line(self, timeout: float) -> str:
        try:
            value = self.lines.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError(f"warm renderer timed out; tail={self.tail[-12:]}")
        if value is None:
            raise RuntimeError(
                f"warm renderer exited {self.process.poll()}; tail={self.tail[-12:]}"
            )
        value = value.strip()
        if value:
            self.tail.append(value)
            self.tail = self.tail[-80:]
        return value

    def wait_prefix(self, prefix: str, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"did not receive {prefix!r}; tail={self.tail[-12:]}")
            value = self.line(remaining)
            if value.startswith("SERVE_ERROR"):
                raise RuntimeError(value)
            if value.startswith(prefix):
                return value

    def request(self, command: str, seq: int, timeout: float = 10.0) -> tuple[float, str]:
        start = time.perf_counter()
        self.process.stdin.write(command + "\n")
        self.process.stdin.flush()
        signal = self.wait_prefix(f"SERVE_FRAME {seq}", timeout)
        return time.perf_counter() - start, signal

    def close(self) -> None:
        try:
            if self.process.poll() is None:
                self.process.stdin.write("quit\n")
                self.process.stdin.flush()
                self.process.wait(timeout=5)
        except (BrokenPipeError, subprocess.TimeoutExpired):
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.reader.join(timeout=1.0)
        self.stderr_reader.join(timeout=1.0)


def main() -> None:
    args = parse_args()
    if args.width < 64 or args.height < 36:
        raise SystemExit("playback runtime gate requires at least 64x36")
    play_width = args.play_width if args.play_width is not None else args.width
    play_height = args.play_height if args.play_height is not None else args.height
    if play_width < 64 or play_height < 36:
        raise SystemExit("Play resolution must be at least 64x36")
    if (args.play_width is None) != (args.play_height is None):
        raise SystemExit("--play-width and --play-height must be supplied together")
    if not math.isfinite(args.max_fast_p95_seconds) or args.max_fast_p95_seconds <= 0:
        raise SystemExit("--max-fast-p95-seconds must be finite and positive")

    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    output = out_dir / "mri_playback.ppm"
    collisions = out_dir / "mri_playback_collisions.bin"
    command_file = out_dir / "renderer.cmd"
    manifest = ROOT / "data/mri/atlas_stack/manifest.json"
    first_frame: Path | None = None
    failures: list[str] = []
    provenance_rows: list[dict[str, object]] = []
    no_global_fourier = True
    no_global_shear = True
    finite_correlation_policy = True
    atlas_stack_schema_version: int | None = None
    source_orbits: list[float] = []
    normalized_times: list[float] = []
    source_hash_bindings_valid = True
    axisymmetric_activity_levels: list[float] = []
    temperature_levels: list[float] = []

    if not manifest.is_file():
        failures.append("bundled MRI atlas stack is missing")
    else:
        stack_json = json.loads(manifest.read_text(encoding="utf-8"))
        atlas_stack_schema_version = stack_json.get("schemaVersion")
        if atlas_stack_schema_version != 3:
            failures.append(
                f"bundled MRI atlas stack schema is {atlas_stack_schema_version!r}, expected 3"
            )
        if stack_json.get("scientificPromotion") is not False:
            failures.append("bootstrap atlas stack incorrectly permits scientific promotion")
        if stack_json.get("scientificLabel") != BOOTSTRAP_SCIENTIFIC_LABEL:
            failures.append("bootstrap atlas stack scientific label is missing or overstated")
        if stack_json.get("simulationInitialPerturbation") != SIMULATION_INITIAL_PERTURBATION:
            failures.append("bootstrap atlas stack initial-perturbation provenance is missing")
        if stack_json.get("interpolation") != "linear-clamped":
            failures.append("MRI atlas stack must use non-wrapping linear-clamped interpolation")
        if stack_json.get("sourceClass") != "bootstrap-athena-strat":
            failures.append("bundled atlas stack source class is not the pinned Athena bootstrap")
        entries = stack_json.get("frames", [])
        if entries:
            first_frame = manifest.parent / str(entries[0].get("path", ""))
        if first_frame is None or not first_frame.is_file():
            failures.append("bundled MRI atlas stack first frame is missing")
        for entry in stack_json.get("frames", []):
            frame_path = manifest.parent / str(entry.get("path", ""))
            metadata_path = Path(str(frame_path) + ".json")
            if not frame_path.is_file() or not metadata_path.is_file():
                failures.append(f"stack frame or provenance missing: {frame_path}")
                continue
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            atlas_values = np.fromfile(frame_path, dtype="<f4").reshape(
                int(metadata["height"]), int(metadata["width"]), 4
            )
            first_value = atlas_values[0, 0]
            if np.any(atlas_values != first_value[None, None, :]):
                failures.append(f"stack frame maps a forbidden spatial phase: {frame_path.name}")
            axisymmetric_activity_levels.append(float(first_value[1]))
            temperature_levels.append(float(first_value[0]))
            try:
                frame_time = float(entry["time"])
                frame_orbit = float(entry["orbit"])
            except (KeyError, TypeError, ValueError):
                failures.append(f"stack frame normalized/orbit time is invalid: {frame_path.name}")
                continue
            normalized_times.append(frame_time)
            source_orbits.append(frame_orbit)
            source_path = Path(str(metadata.get("source", ""))).expanduser()
            if not source_path.is_file() or sha256(source_path) != entry.get("sourceSHA256"):
                source_hash_bindings_valid = False
                failures.append(f"stack frame source HDF5 hash binding failed: {frame_path.name}")
            else:
                with h5py.File(source_path, "r") as h5:
                    hdf5_orbit = float(h5.attrs.get("orbits_evolved", float("nan")))
                if not math.isfinite(hdf5_orbit) or abs(hdf5_orbit - frame_orbit) > 1.0e-12:
                    source_hash_bindings_valid = False
                    failures.append(f"stack frame orbit differs from source HDF5: {frame_path.name}")
            if metadata.get("scientificLabel") != BOOTSTRAP_SCIENTIFIC_LABEL:
                failures.append(f"stack frame scientific label differs: {frame_path.name}")
            if metadata.get("simulationInitialPerturbation") != SIMULATION_INITIAL_PERTURBATION:
                failures.append(f"stack frame initial-perturbation provenance differs: {frame_path.name}")
            mapping = metadata.get("mapping", {})
            if mapping.get("contract") != "axisymmetric-local-moments-v1":
                failures.append(f"stack frame uses a stale mapping contract: {frame_path.name}")
            if mapping.get("globalAzimuthalMorphologyApplied") is not False:
                failures.append(f"stack frame maps global morphology: {frame_path.name}")
            frame_no_fourier = mapping.get("globalFourierPhaseSurrogateApplied") is False
            frame_no_shear = mapping.get("globalShearWindingApplied") is False
            frame_finite_policy = "no local-box spatial phase is mapped" in str(
                mapping.get("correlationExtentPolicy", "")
            )
            no_global_fourier &= frame_no_fourier
            no_global_shear &= frame_no_shear
            finite_correlation_policy &= frame_finite_policy
            provenance_rows.append({
                "frame": frame_path.name,
                "sourceSHA256Prefix": mapping.get("sourceSHA256Prefix"),
                "globalFourierPhaseSurrogateApplied": mapping.get("globalFourierPhaseSurrogateApplied"),
                "globalShearWindingApplied": mapping.get("globalShearWindingApplied"),
                "correlationExtentPolicy": mapping.get("correlationExtentPolicy"),
                "mappingContract": mapping.get("contract"),
                "axisymmetricActivityLevel": float(first_value[1]),
                "temperatureMultiplier": float(first_value[0]),
            })
        if not no_global_fourier:
            failures.append("bundled atlas stack contains a disk-wide Fourier phase surrogate")
        if not no_global_shear:
            failures.append("bundled atlas stack contains renderer-imposed global shear winding")
        if not finite_correlation_policy:
            failures.append("bundled atlas stack lacks the zero-global-phase provenance")
        if max(axisymmetric_activity_levels, default=0.0) - min(axisymmetric_activity_levels, default=0.0) <= 1.0e-7:
            failures.append("measured axisymmetric mean-stress diagnostic does not evolve")
        if any(value != 1.0 for value in temperature_levels):
            failures.append("bootstrap without radiative T_eff changed the analytic NT body")
        if source_orbits:
            orbit_span = source_orbits[-1] - source_orbits[0]
            expected_times = [
                (orbit - source_orbits[0]) / orbit_span for orbit in source_orbits
            ] if orbit_span > 0.0 else []
            if (
                not expected_times
                or len(expected_times) != len(normalized_times)
                or any(abs(left - right) > 1.0e-12 for left, right in zip(expected_times, normalized_times))
                or abs(normalized_times[0]) > 1.0e-12
                or abs(normalized_times[-1] - 1.0) > 1.0e-12
            ):
                failures.append("manifest times are not normalized from actual source HDF5 orbit times")

    pipeline_command = [
        str(ROOT / "Blackhole/run_pipeline.sh"),
        "--source-model", "mri-shearing-box-disk-v1",
        "--disk-atlas", str(first_frame),
        "--disk-atlas-stack", str(manifest),
        "--quality", "preview",
        "--width", str(args.width), "--height", str(args.height),
        "--ssaa", "1",
        # Match the launcher-only bounded MRI preview envelope. The warm fast
        # derivative is 800 / 0.04; both modes must pass the terminal ledger.
        "--maxSteps", "1600", "--h", "0.02",
        "--metric", "kerr", "--spin", "0.6",
        "--camX", "0", "--camY", "-18.0", "--camZ", "5.54",
        "--fov", "58", "--roll", "0",
        "--presentation", "eye", "--camera-model", "eye",
        "--realism-profile", "mri-shearing-box-data-v1",
        "--look", "realistic", "--eye-photometric", "auto",
        "--collisions-out", str(collisions),
        "--output", str(output),
    ]
    if args.no_build:
        pipeline_command.append("--no-build")
    env = os.environ.copy()
    env["BH_DERIVED_DATA_PATH"] = str(Path(args.derived_data).expanduser().resolve())
    env["BH_BUILD_CONFIGURATION"] = args.configuration
    if args.configuration == "PreviewRelease":
        env["BH_ALLOW_PREVIEW_FAST_MATH"] = "1"
    else:
        env.pop("BH_ALLOW_PREVIEW_FAST_MATH", None)
    env["BH_PRINT_CMD"] = str(command_file)
    env["BH_ETA_RELAY"] = "none"
    prepared = subprocess.run(
        pipeline_command,
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
    )
    if prepared.returncode != 0:
        failures.append("pipeline preparation failed: " + (prepared.stderr + prepared.stdout)[-1600:])

    argv = [line for line in command_file.read_text(encoding="utf-8").splitlines() if line] if command_file.is_file() else []
    if len(argv) < 2:
        failures.append("translated renderer command is missing")
    expected_binary = (
        Path(args.derived_data).expanduser().resolve()
        / "Build/Products"
        / args.configuration
        / "Blackhole"
    )
    if argv and Path(argv[0]).resolve() != expected_binary:
        failures.append(
            f"translated renderer binary {argv[0]!r} does not match {expected_binary}"
        )
    if argv and not has_pair(argv, "--realism-profile", "mri-shearing-box-data-v1"):
        failures.append("GUI-equivalent command lost the MRI data-only source profile")
    if argv and not has_pair(argv, "--disk-atlas-stack", str(manifest)):
        failures.append("GUI-equivalent command lost the temporal atlas manifest")
    for forbidden in ("canonical-visible-disk-v1", "physical", "observational", "cinematic"):
        if argv and has_pair(argv, "--realism-profile", forbidden):
            failures.append(f"observer intent replaced MRI source with {forbidden!r}")

    frame_rows: list[dict[str, object]] = []
    fast_latencies: list[float] = []
    image_hashes: list[str] = []
    fast_time_image_hashes: list[str] = []
    endpoint_0p99: np.ndarray | None = None
    endpoint_1p0: np.ndarray | None = None
    endpoint_clamped: np.ndarray | None = None
    endpoint_hash_1p0: str | None = None
    endpoint_hash_clamped: str | None = None
    client: ServeClient | None = None
    comparison_fast_status: np.ndarray | None = None
    comparison_full_status: np.ndarray | None = None
    comparison_fast_ledger: dict[str, int] = {}
    comparison_full_ledger: dict[str, int] = {}
    comparison_fast_image: np.ndarray | None = None
    comparison_full_image: np.ndarray | None = None
    comparison_fast_metadata: dict[str, object] = {}
    comparison_full_metadata: dict[str, object] = {}
    renderer_stdout_tail: list[str] = []
    renderer_stderr_tail: list[str] = []
    renderer_exit_code: int | None = None
    renderer_ready_seconds = math.inf
    if not failures and first_frame is not None:
        try:
            client = ServeClient(argv)
            ready_start = time.perf_counter()
            client.wait_prefix("SERVE_READY", 60.0)
            renderer_ready_seconds = time.perf_counter() - ready_start
            initial_start = time.perf_counter()
            initial_signal = client.wait_prefix("SERVE_FRAME 0", 30.0)
            initial_latency = time.perf_counter() - initial_start
            if not output.is_file():
                raise RuntimeError("initial warm frame produced no PPM")
            initial_hash = sha256(output)
            image_hashes.append(initial_hash)
            frame_rows.append({
                "phase": 0.0,
                "mode": "initial-full",
                "latencySeconds": initial_latency,
                "signal": initial_signal,
                "imageSHA256": initial_hash,
            })

            if (play_width, play_height) != (args.width, args.height):
                resize_latency, resize_signal = client.request(
                    f"0 -18.0 5.54 58 0 {play_width} {play_height} 900 fast",
                    900,
                    timeout=30.0,
                )
                resized = read_p6(output)
                if resized.shape[:2] != (play_height, play_width):
                    raise RuntimeError(
                        f"Play resize produced {resized.shape[1]}x{resized.shape[0]}, "
                        f"expected {play_width}x{play_height}"
                    )
                frame_rows.append({
                    "phase": 0.0,
                    "mode": "gui-play-fast-resolution",
                    "latencySeconds": resize_latency,
                    "signal": resize_signal,
                    "resolution": [play_width, play_height],
                    "imageSHA256": sha256(output),
                })

            for seq, phase in enumerate((0.13, 0.27, 0.41, 0.59, 0.73, 0.89, 0.99), start=1):
                latency, signal = client.request(f"time {phase:.6f} {seq} fast", seq)
                fast_latencies.append(latency)
                digest = sha256(output)
                image_hashes.append(digest)
                fast_time_image_hashes.append(digest)
                frame_rows.append({
                    "phase": phase,
                    "mode": "fast",
                    "latencySeconds": latency,
                    "signal": signal,
                    "imageSHA256": digest,
                })
                if seq == 1:
                    preserve_frame(output, out_dir, "mri_playback_fast_phase_0p13")
                if abs(phase - 0.99) <= 1.0e-12:
                    endpoint_0p99 = read_p6(output).copy()

            comparison_latency, comparison_signal = client.request("time 0.333000 98 fast", 98)
            comparison_fast_image = read_p6(output).copy()
            (
                comparison_fast_status,
                comparison_fast_ledger,
                comparison_fast_metadata,
            ) = terminal_status(collisions)
            frame_rows.append({
                "phase": 0.333,
                "mode": "fast-comparison",
                "latencySeconds": comparison_latency,
                "signal": comparison_signal,
                "imageSHA256": sha256(output),
            })

            settled_seq = 99
            settled_latency, settled_signal = client.request("time 0.333000 99", settled_seq, timeout=20.0)
            comparison_full_image = read_p6(output).copy()
            (
                comparison_full_status,
                comparison_full_ledger,
                comparison_full_metadata,
            ) = terminal_status(collisions)
            settled_hash = sha256(output)
            preserve_frame(output, out_dir, "mri_playback_settled_phase_0p333")
            image_hashes.append(settled_hash)
            frame_rows.append({
                "phase": 0.333,
                "mode": "settled-full",
                "latencySeconds": settled_latency,
                "signal": settled_signal,
                "imageSHA256": settled_hash,
            })

            endpoint_latency, endpoint_signal = client.request("time 1.000000 100 fast", 100)
            endpoint_1p0 = read_p6(output).copy()
            endpoint_hash_1p0 = sha256(output)
            frame_rows.append({
                "phase": 1.0,
                "mode": "fast-endpoint",
                "latencySeconds": endpoint_latency,
                "signal": endpoint_signal,
                "imageSHA256": endpoint_hash_1p0,
            })
            clamped_latency, clamped_signal = client.request("time 1.250000 101 fast", 101)
            endpoint_clamped = read_p6(output).copy()
            endpoint_hash_clamped = sha256(output)
            frame_rows.append({
                "phase": 1.25,
                "mode": "fast-clamped-above-endpoint",
                "latencySeconds": clamped_latency,
                "signal": clamped_signal,
                "imageSHA256": endpoint_hash_clamped,
            })
            if (play_width, play_height) != (args.width, args.height):
                restore_latency, restore_signal = client.request(
                    f"0 -18.0 5.54 58 0 {args.width} {args.height} 102",
                    102,
                    timeout=30.0,
                )
                restored = read_p6(output)
                if restored.shape[:2] != (args.height, args.width):
                    raise RuntimeError(
                        f"settled restore produced {restored.shape[1]}x{restored.shape[0]}, "
                        f"expected {args.width}x{args.height}"
                    )
                frame_rows.append({
                    "phase": 1.25,
                    "mode": "gui-pause-settled-resolution-restore",
                    "latencySeconds": restore_latency,
                    "signal": restore_signal,
                    "resolution": [args.width, args.height],
                    "imageSHA256": sha256(output),
                })
        except (OSError, RuntimeError, TimeoutError) as exc:
            failures.append(str(exc))
        finally:
            if client is not None:
                client.close()
                renderer_stdout_tail = list(client.tail)
                renderer_stderr_tail = list(client.stderr_tail)
                renderer_exit_code = client.process.poll()
                if renderer_exit_code != 0:
                    failures.append(
                        f"warm renderer exited {renderer_exit_code}; "
                        f"stderr tail={renderer_stderr_tail[-12:]}"
                    )

    raw_linear_fast: np.ndarray | None = None
    raw_linear_full: np.ndarray | None = None
    raw_linear_path = out_dir / "mri_playback_raw.linear32f32"
    raw_command_file = out_dir / "renderer_raw_linear.cmd"
    raw_pipeline_command: list[str] = []
    # The raw comparison audits source/transfer radiance, not the eye
    # interpreter. Reusing the explicit eye presentation here unnecessarily
    # specializes the very large generic composeBHLinear kernel (over 60 s on
    # a cold Apple-Silicon Metal cache) even though the compared artifact is
    # the pre-interpreter HDR32 master. Select the small, fail-closed scientific
    # presentation for this second process while preserving every source,
    # geodesic, atlas, and integration argument.
    raw_interpreter_pairs = {
        "--collisions-out",
        "--presentation",
        "--camera-model",
        "--look",
        "--eye-photometric",
    }
    skip_next = False
    for value in pipeline_command:
        if skip_next:
            skip_next = False
            continue
        if value in raw_interpreter_pairs:
            skip_next = True
            continue
        raw_pipeline_command.append(value)
    raw_pipeline_command.extend([
        "--presentation", "scientific",
        "--look", "linear",
        "--scientific-master-out", str(raw_linear_path),
    ])
    raw_env = env.copy()
    raw_env["BH_PRINT_CMD"] = str(raw_command_file)
    raw_prepared = subprocess.run(
        raw_pipeline_command,
        cwd=ROOT,
        env=raw_env,
        text=True,
        capture_output=True,
    )
    if raw_prepared.returncode != 0:
        failures.append(
            "raw-linear pipeline preparation failed: "
            + (raw_prepared.stderr + raw_prepared.stdout)[-1200:]
        )
    raw_argv = (
        [line for line in raw_command_file.read_text(encoding="utf-8").splitlines() if line]
        if raw_command_file.is_file() else []
    )
    raw_client: ServeClient | None = None
    raw_renderer_stdout_tail: list[str] = []
    raw_renderer_stderr_tail: list[str] = []
    raw_renderer_exit_code: int | None = None
    raw_renderer_ready_seconds = math.inf
    if not failures and raw_argv:
        try:
            raw_client = ServeClient(raw_argv)
            raw_ready_start = time.perf_counter()
            raw_client.wait_prefix("SERVE_READY", 60.0)
            raw_renderer_ready_seconds = time.perf_counter() - raw_ready_start
            raw_client.wait_prefix("SERVE_FRAME 0", 30.0)
            if (play_width, play_height) != (args.width, args.height):
                raw_client.request(
                    f"0 -18.0 5.54 58 0 {play_width} {play_height} 199 fast",
                    199,
                    timeout=30.0,
                )
            raw_client.request("time 0.333000 200 fast", 200, timeout=20.0)
            raw_linear_fast = read_linear32(raw_linear_path, play_width, play_height).copy()
            shutil.copyfile(raw_linear_path, out_dir / "mri_playback_raw_fast_phase_0p333.linear32f32")
            raw_client.request("time 0.333000 201", 201, timeout=30.0)
            raw_linear_full = read_linear32(raw_linear_path, play_width, play_height).copy()
            shutil.copyfile(raw_linear_path, out_dir / "mri_playback_raw_settled_phase_0p333.linear32f32")
        except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
            failures.append(f"raw-linear warm comparison failed: {exc}")
        finally:
            if raw_client is not None:
                raw_client.close()
                raw_renderer_stdout_tail = list(raw_client.tail)
                raw_renderer_stderr_tail = list(raw_client.stderr_tail)
                raw_renderer_exit_code = raw_client.process.poll()
                if raw_renderer_exit_code != 0:
                    failures.append(
                        f"raw-linear warm renderer exited {raw_renderer_exit_code}; "
                        f"stderr tail={raw_renderer_stderr_tail[-12:]}"
                    )
    elif not raw_argv:
        failures.append("translated raw-linear renderer command is missing")

    activity_client: ServeClient | None = None
    activity_renderer_stdout_tail: list[str] = []
    activity_renderer_stderr_tail: list[str] = []
    activity_renderer_exit_code: int | None = None
    activity_ready_seconds = math.inf
    activity_update_seconds = math.inf
    activity_metrics: dict[str, object] = {}
    activity_phase0_path = out_dir / "mri_activity_phase_0.ppm"
    activity_target_path = out_dir / "mri_activity_target.ppm"
    if (
        not failures
        and argv
        and len(axisymmetric_activity_levels) == len(normalized_times)
        and axisymmetric_activity_levels
    ):
        target_index = max(
            range(len(axisymmetric_activity_levels)),
            key=lambda index: abs(
                axisymmetric_activity_levels[index]
                - axisymmetric_activity_levels[0]
            ),
        )
        target_phase = normalized_times[target_index]
        activity_output = out_dir / "mri_activity.ppm"
        activity_collisions = out_dir / "mri_activity_collisions.bin"
        try:
            activity_argv = replacing_pair(
                argv, "--output", str(activity_collisions)
            )
            activity_argv = replacing_pair(
                activity_argv, "--image-out", str(activity_output)
            )
            activity_argv.extend(["--realism-debug", "activity"])
            activity_client = ServeClient(activity_argv)
            ready_start = time.perf_counter()
            activity_client.wait_prefix("SERVE_READY", 30.0)
            activity_ready_seconds = time.perf_counter() - ready_start
            activity_client.wait_prefix("SERVE_FRAME 0", 30.0)
            phase0 = read_p6(activity_output).copy()
            shutil.copyfile(activity_output, activity_phase0_path)
            preserve_frame(
                activity_output, out_dir, "mri_activity_phase_0"
            )
            activity_update_seconds, _ = activity_client.request(
                f"time {target_phase:.12f} 301 fast",
                301,
                timeout=30.0,
            )
            target = read_p6(activity_output).copy()
            shutil.copyfile(activity_output, activity_target_path)
            preserve_frame(
                activity_output, out_dir, "mri_activity_target"
            )

            mask0 = np.max(phase0, axis=-1) > 0.0
            mask_target = np.max(target, axis=-1) > 0.0
            expected0 = axisymmetric_activity_levels[0]
            expected_target = axisymmetric_activity_levels[target_index]
            median0 = (
                float(np.median(phase0[mask0, 0]))
                if np.any(mask0) else 0.0
            )
            median_target = (
                float(np.median(target[mask_target, 0]))
                if np.any(mask_target) else 0.0
            )
            channel_spread0 = float(
                np.max(np.ptp(phase0, axis=-1))
            )
            channel_spread_target = float(
                np.max(np.ptp(target, axis=-1))
            )
            support_equal = bool(np.array_equal(mask0, mask_target))
            images_distinct = bool(not np.array_equal(phase0, target))
            quantized_tolerance = 1.5 / 255.0
            activity_metrics = {
                "targetFrameIndex": target_index,
                "targetPhase": target_phase,
                "expectedPhase0": expected0,
                "expectedTarget": expected_target,
                "medianPhase0": median0,
                "medianTarget": median_target,
                "phase0AbsoluteError": abs(median0 - expected0),
                "targetAbsoluteError": abs(
                    median_target - expected_target
                ),
                "phase0NonzeroPixels": int(np.sum(mask0)),
                "targetNonzeroPixels": int(np.sum(mask_target)),
                "sameSupport": support_equal,
                "distinctImages": images_distinct,
                "phase0MaximumChannelSpread": channel_spread0,
                "targetMaximumChannelSpread": channel_spread_target,
                "quantizedTolerance": quantized_tolerance,
                "updateLatencySeconds": activity_update_seconds,
            }
            if not np.any(mask0) or not np.any(mask_target):
                failures.append(
                    "MRI activity diagnostic rendered an empty/black disk"
                )
            if not support_equal:
                failures.append(
                    "MRI activity playback changed spatial support"
                )
            if channel_spread0 > quantized_tolerance or (
                channel_spread_target > quantized_tolerance
            ):
                failures.append(
                    "MRI activity diagnostic is not grayscale"
                )
            if abs(median0 - expected0) > quantized_tolerance:
                failures.append(
                    "MRI activity phase-0 pixels differ from the atlas lane"
                )
            if (
                abs(median_target - expected_target)
                > quantized_tolerance
            ):
                failures.append(
                    "MRI activity target pixels differ from the atlas lane"
                )
            if (
                abs(expected_target - expected0)
                > 2.0 * quantized_tolerance
                and not images_distinct
            ):
                failures.append(
                    "MRI activity diagnostic did not update between frames"
                )
            if activity_update_seconds > args.max_fast_p95_seconds:
                failures.append(
                    "MRI activity diagnostic update "
                    f"{activity_update_seconds:.6f}s exceeds "
                    f"{args.max_fast_p95_seconds:.6f}s"
                )
        except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
            failures.append(f"MRI activity render failed: {exc}")
        finally:
            if activity_client is not None:
                activity_client.close()
                activity_renderer_stdout_tail = list(
                    activity_client.tail
                )
                activity_renderer_stderr_tail = list(
                    activity_client.stderr_tail
                )
                activity_renderer_exit_code = (
                    activity_client.process.poll()
                )
                if activity_renderer_exit_code != 0:
                    failures.append(
                        "MRI activity renderer exited "
                        f"{activity_renderer_exit_code}; stderr tail="
                        f"{activity_renderer_stderr_tail[-12:]}"
                    )
    elif not failures:
        failures.append(
            "MRI activity render lacks aligned atlas levels/times"
        )

    fast_p50 = percentile(fast_latencies, 0.50)
    fast_p95 = percentile(fast_latencies, 0.95)
    if fast_p95 > args.max_fast_p95_seconds:
        failures.append(
            f"fast playback p95 {fast_p95:.6f}s exceeds {args.max_fast_p95_seconds:.6f}s"
        )
    if len(fast_time_image_hashes) >= 2 and len(set(fast_time_image_hashes)) != 1:
        failures.append(
            "bootstrap diagnostic playback changed rendered morphology despite temperatureMultiplier=1"
        )
    endpoint_continuity_nrmse = (
        nrmse(endpoint_1p0, endpoint_0p99)
        if endpoint_0p99 is not None and endpoint_1p0 is not None
        else math.inf
    )
    endpoint_clamp_nrmse = (
        nrmse(endpoint_1p0, endpoint_clamped)
        if endpoint_1p0 is not None and endpoint_clamped is not None
        else math.inf
    )
    if endpoint_continuity_nrmse > 0.20:
        failures.append(
            f"clamped temporal endpoint is discontinuous: NRMSE={endpoint_continuity_nrmse:.6f}"
        )
    if endpoint_hash_1p0 != endpoint_hash_clamped or endpoint_clamp_nrmse > 1.0e-12:
        failures.append("time > 1 wrapped or changed instead of clamping to the final snapshot")
    terminal_failure_names = ("unset", "invalidState", "stepLimit", "adaptiveRejectLimit", "unknown")
    for mode, ledger in (("fast", comparison_fast_ledger), ("settled", comparison_full_ledger)):
        if not ledger:
            failures.append(f"{mode} comparison terminal ledger is missing")
            continue
        if any(ledger.get(name, -1) != 0 for name in terminal_failure_names):
            failures.append(f"{mode} comparison contains failed ray terminals: {ledger}")
        if ledger.get("accepted") != ledger.get("total"):
            failures.append(f"{mode} disk/capture/escape ledger is incomplete: {ledger}")
    terminal_map_agreement = (
        float(np.mean(comparison_fast_status == comparison_full_status))
        if comparison_fast_status is not None
        and comparison_full_status is not None
        and comparison_fast_status.shape == comparison_full_status.shape
        else 0.0
    )
    if terminal_map_agreement < 0.995:
        failures.append(
            f"fast/full terminal maps disagree excessively: {terminal_map_agreement:.6f}"
        )
    display_fast_full_nrmse = (
        nrmse(comparison_full_image, comparison_fast_image)
        if comparison_fast_image is not None and comparison_full_image is not None
        else math.inf
    )
    if display_fast_full_nrmse > 0.08:
        failures.append(
            f"fast/full rendered-frame NRMSE {display_fast_full_nrmse:.6f} exceeds preview tolerance"
        )
    raw_linear_fast_full_nrmse = (
        nrmse(raw_linear_full, raw_linear_fast)
        if raw_linear_fast is not None and raw_linear_full is not None
        else math.inf
    )
    if raw_linear_fast_full_nrmse > 0.02:
        failures.append(
            f"fast/full raw-linear NRMSE {raw_linear_fast_full_nrmse:.6f} exceeds preview tolerance"
        )

    binary = expected_binary
    metallib = binary.parent / "default.metallib"
    expected_math_mode = (
        "fast-preview-non-scientific"
        if args.configuration == "PreviewRelease"
        else "safe-precise"
    )
    collision_metadata_declares_math_mode = (
        comparison_fast_metadata.get("metalMathMode") == expected_math_mode
        and comparison_full_metadata.get("metalMathMode") == expected_math_mode
    )
    if not collision_metadata_declares_math_mode:
        failures.append(
            f"fast/settled collision metadata does not declare {expected_math_mode!r}"
        )
    report = {
        "passed": not failures,
        "artifactGuardOnly": True,
        "isMRIPhysicsValidation": False,
        "scientificPromotionAllowed": False,
        "scientificLabel": BOOTSTRAP_SCIENTIFIC_LABEL,
        "simulationInitialPerturbation": SIMULATION_INITIAL_PERTURBATION,
        "failures": failures,
        "resolution": [args.width, args.height],
        "playResolution": [play_width, play_height],
        "guiPlayResolutionReductionExercised": (play_width, play_height) != (args.width, args.height),
        "frameCount": len(frame_rows),
        "distinctImageCount": len(set(image_hashes)),
        "distinctFastTimeImageCount": len(set(fast_time_image_hashes)),
        "axisymmetricActivityLevels": axisymmetric_activity_levels,
        "bootstrapTemperatureMultipliers": temperature_levels,
        "playbackUpdatesDiagnosticsNotMorphology": (
            len(axisymmetric_activity_levels) >= 2
            and max(axisymmetric_activity_levels) - min(axisymmetric_activity_levels) > 1.0e-7
            and len(set(fast_time_image_hashes)) == 1
        ),
        "fastLatencySeconds": {
            "p50": fast_p50,
            "p95": fast_p95,
            "max": max(fast_latencies) if fast_latencies else math.inf,
        },
        "sustainedFastFPSFromP50": 1.0 / fast_p50 if fast_p50 > 0 and math.isfinite(fast_p50) else 0.0,
        "thresholds": {"fastP95MaxSeconds": args.max_fast_p95_seconds},
        "temporalEndpoint": {
            "phase0p99To1p0NRMSE": endpoint_continuity_nrmse,
            "maxPreviewNRMSE": 0.20,
            "phase1p0To1p25ClampNRMSE": endpoint_clamp_nrmse,
            "phase1p0SHA256": endpoint_hash_1p0,
            "phase1p25SHA256": endpoint_hash_clamped,
            "noPeriodicWrap": endpoint_hash_1p0 == endpoint_hash_clamped,
        },
        "sourceOrbits": source_orbits,
        "normalizedFrameTimes": normalized_times,
        "sourceHDF5HashBindingsValid": source_hash_bindings_valid,
        "fastVsSettledAtPhase0p333": {
            "fastTerminalLedger": comparison_fast_ledger,
            "settledTerminalLedger": comparison_full_ledger,
            "fastMetalMathMode": comparison_fast_metadata.get("metalMathMode"),
            "settledMetalMathMode": comparison_full_metadata.get("metalMathMode"),
            "terminalMapAgreement": terminal_map_agreement,
            "terminalMapAgreementMin": 0.995,
            "displayEncodedNRMSE": display_fast_full_nrmse,
            "displayEncodedNRMSEMax": 0.08,
            "rawLinearNRMSE": raw_linear_fast_full_nrmse,
            "rawLinearNRMSEMax": 0.02,
            "rawLinearGateStatus": "preview-only scientific-master comparison passed" if raw_linear_fast_full_nrmse <= 0.02 else "failed",
            "rawLinearFastArtifact": str(out_dir / "mri_playback_raw_fast_phase_0p333.linear32f32"),
            "rawLinearSettledArtifact": str(out_dir / "mri_playback_raw_settled_phase_0p333.linear32f32"),
            "scientificPromotionAllowed": False,
        },
        "frames": frame_rows,
        "atlasProvenance": provenance_rows,
        "globalFourierPhaseSurrogateRejected": no_global_fourier,
        "globalShearWindingRejected": no_global_shear,
        "zeroGlobalPhasePolicy": finite_correlation_policy,
        "fastFrameEvidence": str(out_dir / "mri_playback_fast_phase_0p13.ppm"),
        "fastFramePreview": str(out_dir / "mri_playback_fast_phase_0p13.png"),
        "settledFrameEvidence": str(out_dir / "mri_playback_settled_phase_0p333.ppm"),
        "settledFramePreview": str(out_dir / "mri_playback_settled_phase_0p333.png"),
        "sourceProfile": "mri-shearing-box-data-v1",
        "manifest": str(manifest),
        "atlasStackSchemaVersion": atlas_stack_schema_version,
        "schemaV3AxisymmetricAtlasLoaded": atlas_stack_schema_version == 3 and len(frame_rows) > 0,
        "binary": str(binary),
        "binarySHA256": sha256(binary) if binary.is_file() else None,
        "metallib": str(metallib),
        "metallibSHA256": sha256(metallib) if metallib.is_file() else None,
        "buildConfiguration": args.configuration,
        "metalMathMode": expected_math_mode,
        "collisionMetadataDeclaresMetalMathMode": collision_metadata_declares_math_mode,
        "rendererProcess": {
            "exitCode": renderer_exit_code,
            "readyLatencySeconds": renderer_ready_seconds,
            "readyDeadlineSeconds": 60.0,
            "stdoutTail": renderer_stdout_tail,
            "stderrTail": renderer_stderr_tail,
        },
        "rawLinearRendererProcess": {
            "exitCode": raw_renderer_exit_code,
            "readyLatencySeconds": raw_renderer_ready_seconds,
            "readyDeadlineSeconds": 60.0,
            "stdoutTail": raw_renderer_stdout_tail,
            "stderrTail": raw_renderer_stderr_tail,
        },
        "activityDiagnostic": activity_metrics,
        "activityRendererProcess": {
            "exitCode": activity_renderer_exit_code,
            "readyLatencySeconds": activity_ready_seconds,
            "readyDeadlineSeconds": 30.0,
            "updateLatencySeconds": activity_update_seconds,
            "stdoutTail": activity_renderer_stdout_tail,
            "stderrTail": activity_renderer_stderr_tail,
        },
        "artifactSizesBytes": {
            "fastPPM": (out_dir / "mri_playback_fast_phase_0p13.ppm").stat().st_size
            if (out_dir / "mri_playback_fast_phase_0p13.ppm").is_file() else 0,
            "settledPPM": (out_dir / "mri_playback_settled_phase_0p333.ppm").stat().st_size
            if (out_dir / "mri_playback_settled_phase_0p333.ppm").is_file() else 0,
            "collisions": collisions.stat().st_size if collisions.is_file() else 0,
            "rawLinearFast": (out_dir / "mri_playback_raw_fast_phase_0p333.linear32f32").stat().st_size
            if (out_dir / "mri_playback_raw_fast_phase_0p333.linear32f32").is_file() else 0,
            "rawLinearSettled": (out_dir / "mri_playback_raw_settled_phase_0p333.linear32f32").stat().st_size
            if (out_dir / "mri_playback_raw_settled_phase_0p333.linear32f32").is_file() else 0,
            "activityPhase0PPM": activity_phase0_path.stat().st_size
            if activity_phase0_path.is_file() else 0,
            "activityTargetPPM": activity_target_path.stat().st_size
            if activity_target_path.is_file() else 0,
        },
        "claim": "production warm playback updates measured axisymmetric diagnostics only; bootstrap has no radiative T_eff or global morphology",
    }
    report_path = out_dir / "mri_playback_runtime_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({key: report[key] for key in (
        "passed", "failures", "resolution", "frameCount", "distinctImageCount",
        "fastLatencySeconds", "sustainedFastFPSFromP50", "scientificPromotionAllowed",
    )}, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
