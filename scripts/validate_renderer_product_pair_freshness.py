#!/usr/bin/env python3
"""Execute the GUI and shell cached-renderer product-pair freshness contracts."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = Path(__file__).resolve()
LAUNCHER = ROOT / "tools" / "GargantuaLauncher" / "LauncherExecution.swift"
PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"
APP_MAIN = ROOT / "Blackhole" / "Sources" / "App" / "AppMain.swift"
PAIR_HELPER = ROOT / "Blackhole" / "Sources" / "App" / "RendererProductPair.swift"
CLI = ROOT / "Blackhole" / "Sources" / "App" / "CLI.swift"
RENDER_OUTPUTS = ROOT / "Blackhole" / "Sources" / "Render" / "Core" / "RenderOutputs.swift"
RENDER_SETUP = ROOT / "Blackhole" / "Sources" / "Render" / "Core" / "RenderSetup.swift"
PROJECT = ROOT / "Blackhole.xcodeproj" / "project.pbxproj"
PAIR_BUILD_SCRIPT = ROOT / "scripts" / "write_renderer_product_pair_manifest.sh"
PAIR_INPUTS = ROOT / "scripts" / "renderer_product_pair_inputs.xcfilelist"
FREEZE_SCRIPT = ROOT / "scripts" / "freeze_renderer_product.py"
OUT = Path("/private/tmp/bh_renderer_product_pair_freshness")
REPORT = OUT / "renderer_product_pair_freshness.json"

PRODUCT_PAIR_BASE = {
    "schema": "blackhole-renderer-product-pair-v1",
    "metalLibraryFileName": "default.metallib",
    "metalLibraryLoadPolicy": "executable-adjacent-v1",
    "productPairPolicy": "adjacent-sha256-manifest-v1",
    "atlasStackProtocol": "schema-v3-linear-clamped-axisymmetric-local-moments-v1",
    "serveTimeProtocol": "time-phase-seq-fast-v1",
    "sourceSelection": "renderer-product-pair-xcfilelist-v1",
}
PAIR_MANIFEST_NAME = "renderer_product_pair_v1.json"
FIXTURE_METALLIB = b"metallib-fixture"


def product_pair_manifest(
    executable_bytes: bytes,
    metallib_bytes: bytes,
    source_file_count: int,
    source_aggregate_sha256: str,
    *,
    math_mode: str = "safe-precise",
) -> dict[str, Any]:
    manifest = dict(PRODUCT_PAIR_BASE)
    manifest.update(
        {
            "executableFileName": "Blackhole",
            "executableSHA256": hashlib.sha256(executable_bytes).hexdigest(),
            "metalLibrarySHA256": hashlib.sha256(metallib_bytes).hexdigest(),
            "metalMathMode": math_mode,
            "sourceFileCount": source_file_count,
            "sourceAggregateSHA256": source_aggregate_sha256,
        }
    )
    return manifest


def build_contract_for_manifest(
    manifest: dict[str, Any],
    manifest_bytes: bytes,
) -> dict[str, Any]:
    contract = {
        "schema": "blackhole-renderer-build-contract-v3",
        "packedABIValidated": True,
        "productPairManifestSchema": manifest["schema"],
        "productPairManifestFileName": PAIR_MANIFEST_NAME,
        "productPairManifestSHA256": hashlib.sha256(manifest_bytes).hexdigest(),
        "executableFileName": manifest["executableFileName"],
        "executableSHA256": manifest["executableSHA256"],
        "productPairPolicy": manifest["productPairPolicy"],
        "metalLibraryFileName": manifest["metalLibraryFileName"],
        "metalLibrarySHA256": manifest["metalLibrarySHA256"],
        "metalLibraryLoadPolicy": manifest["metalLibraryLoadPolicy"],
        "metalMathMode": manifest["metalMathMode"],
        "atlasStackProtocol": manifest["atlasStackProtocol"],
        "serveTimeProtocol": manifest["serveTimeProtocol"],
        "sourceSelection": manifest["sourceSelection"],
        "sourceFileCount": manifest["sourceFileCount"],
        "sourceAggregateSHA256": manifest["sourceAggregateSHA256"],
    }
    return contract


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--renderer",
        type=Path,
        default=Path(os.environ["BH_RENDERER_BINARY"])
        if os.environ.get("BH_RENDERER_BINARY")
        else None,
        help="also require this real renderer product pair to be current (env: BH_RENDERER_BINARY)",
    )
    parser.add_argument(
        "--renderer-math-mode",
        choices=("safe-precise", "fast-preview-non-scientific"),
        default=os.environ.get("BH_RENDERER_MATH_MODE", "safe-precise"),
        help="exact build-contract math mode expected from --renderer",
    )
    parser.add_argument(
        "--release-renderer",
        type=Path,
        default=Path(os.environ["BH_RELEASE_RENDERER_BINARY"])
        if os.environ.get("BH_RELEASE_RENDERER_BINARY")
        else None,
        help="also require this Release product pair to advertise safe-precise",
    )
    parser.add_argument(
        "--preview-renderer",
        type=Path,
        default=Path(os.environ["BH_PREVIEW_RENDERER_BINARY"])
        if os.environ.get("BH_PREVIEW_RENDERER_BINARY")
        else None,
        help="also require this PreviewRelease pair to advertise fast-preview-non-scientific",
    )
    return parser.parse_args()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def actual_renderer_source_paths(repository: Path) -> list[str]:
    paths = {
        "Blackhole.xcodeproj/project.pbxproj",
        "scripts/renderer_product_pair_inputs.xcfilelist",
        "scripts/write_renderer_product_pair_manifest.sh",
    }
    paths.update(
        path.relative_to(repository).as_posix()
        for path in (repository / "Blackhole").rglob("*")
        if path.is_file() and path.suffix.lower() in {".swift", ".metal", ".metalh"}
    )
    return sorted(paths)


def write_fixture_input_file_list(repository: Path) -> None:
    file_list = repository / "scripts/renderer_product_pair_inputs.xcfilelist"
    file_list.parent.mkdir(parents=True, exist_ok=True)
    # Include the list itself in the authoritative ledger.
    paths = actual_renderer_source_paths(repository)
    contents = "".join(f"$(SRCROOT)/{relative}\n" for relative in paths)
    if file_list.is_file() and file_list.read_text(encoding="utf-8") == contents:
        return
    file_list.write_text(contents, encoding="utf-8")


def source_aggregate(repository: Path) -> tuple[int, str]:
    file_list = repository / "scripts/renderer_product_pair_inputs.xcfilelist"
    entries = file_list.read_text(encoding="utf-8").splitlines()
    if not entries or any(not entry for entry in entries):
        raise ValueError("renderer xcfilelist contains an empty entry")
    if entries != sorted(entries) or len(entries) != len(set(entries)):
        raise ValueError("renderer xcfilelist must be unique and bytewise sorted")
    prefix = "$(SRCROOT)/"
    relative_paths = [
        entry[len(prefix):] for entry in entries if entry.startswith(prefix)
    ]
    if len(relative_paths) != len(entries):
        raise ValueError("renderer xcfilelist entry is outside SRCROOT")
    if relative_paths != actual_renderer_source_paths(repository):
        raise ValueError("renderer xcfilelist does not exactly match actual sources")
    rows = [(relative, repository / relative) for relative in relative_paths]
    if any(path.is_symlink() or not path.is_file() for _, path in rows):
        raise ValueError("renderer xcfilelist input is missing or non-regular")
    aggregate = hashlib.sha256()
    for relative, path in rows:
        aggregate.update(relative.encode("utf-8"))
        aggregate.update(b"\0")
        aggregate.update(sha256(path).encode("ascii"))
        aggregate.update(b"\0")
        aggregate.update(str(path.stat().st_size).encode("ascii"))
        aggregate.update(b"\n")
    return len(rows), aggregate.hexdigest()


def live_renderer_input_state() -> dict[str, tuple[str, int, int]]:
    state: dict[str, tuple[str, int, int]] = {}
    for relative in actual_renderer_source_paths(ROOT):
        path = ROOT / relative
        stat = path.stat()
        state[relative] = (sha256(path), stat.st_size, stat.st_mtime_ns)
    return state


def run(command: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, text=True, capture_output=True, check=check)


def extract_swift_freshness_function(source: str) -> str:
    start_marker = "    private static func binaryIsCurrent("
    end_marker = "\n    // MARK: - Interactive preview"
    start = source.index(start_marker)
    end = source.index(end_marker, start)
    function = source[start:end].rstrip()
    return function.replace(
        "    private static func binaryIsCurrent(",
        "    static func binaryIsCurrent(",
        1,
    )


def compile_swift_harness(source: str) -> Path:
    function = extract_swift_freshness_function(source)
    harness_source = OUT / "RendererFreshnessHarness.swift"
    harness_binary = OUT / "renderer_freshness_harness"
    harness_source.write_text(
        """import CryptoKit
import Darwin
import Foundation

enum ProjectPaths {
    static var repositoryRoot: URL {
        URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
    }
}

struct RendererFreshnessHarness {
"""
        + function
        + """
}

guard CommandLine.arguments.count == 4 else {
    fatalError("usage: harness <repository-root> <binary> <math-mode>")
}
let current = RendererFreshnessHarness.binaryIsCurrent(
    path: CommandLine.arguments[2],
    requiredMathMode: CommandLine.arguments[3]
)
print(current ? "true" : "false")
""",
        encoding="utf-8",
    )
    sdk_query = run(["xcrun", "--sdk", "macosx", "--show-sdk-path"])
    sdk_path = sdk_query.stdout.strip()
    if sdk_query.returncode != 0 or not sdk_path:
        raise RuntimeError(
            "could not resolve the active Xcode macOS SDK:\n"
            + sdk_query.stdout
            + sdk_query.stderr
        )
    # Explicitly bind swiftc to the same active-Xcode SDK.  On hosts with a
    # newer CommandLineTools package, bare `xcrun swiftc` can otherwise select
    # /Library/Developer/CommandLineTools/SDKs/MacOSX.sdk and fail before the
    # freshness contract runs because that SDK was built by a different Swift
    # compiler version.
    completed = run([
        "xcrun", "--sdk", "macosx", "swiftc", "-sdk", sdk_path,
        str(harness_source), "-o", str(harness_binary),
    ])
    if completed.returncode != 0:
        raise RuntimeError(
            "Swift freshness harness did not compile:\n"
            + completed.stdout
            + completed.stderr
        )
    return harness_binary


def set_mtime(path: Path, stamp: int) -> None:
    os.utime(path, (stamp, stamp))


def make_swift_fixture(
    name: str,
    *,
    times: dict[str, int] | None = None,
    metallib_state: str = "valid",
    metallib_bytes: bytes = FIXTURE_METALLIB,
    math_mode: str = "safe-precise",
    manifest_state: str = "valid",
    manifest_overrides: dict[str, Any] | None = None,
    query_contract_overrides: dict[str, Any] | None = None,
    process_behavior: str = "contract",
    mutate_source_after_manifest: str | None = None,
) -> tuple[Path, Path]:
    base = OUT / "swift-fixtures" / name
    repository = base / "repository"
    product = base / "product"
    project = repository / "Blackhole.xcodeproj" / "project.pbxproj"
    sources = {
        "swift": repository / "Blackhole" / "Sources" / "Probe.swift",
        "metal": repository / "Blackhole" / "Metal" / "Probe.metal",
        "metalh": repository / "Blackhole" / "Metal" / "Probe.metalh",
        "integral": repository / "Blackhole" / "integral.metal",
        "compose": repository / "Blackhole" / "compose_only.metal",
        "main": repository / "Blackhole" / "main.swift",
    }
    pair_script = repository / "scripts" / "write_renderer_product_pair_manifest.sh"
    binary = product / "Blackhole"
    metallib = product / "default.metallib"
    manifest_path = product / PAIR_MANIFEST_NAME
    query_contract_path = product / "query_contract.json"
    for path in [project, pair_script, *sources.values(), binary]:
        path.parent.mkdir(parents=True, exist_ok=True)
    project.write_text("// fixture project\n", encoding="utf-8")
    pair_script.write_text("#!/bin/sh\n# fixture pair builder\n", encoding="utf-8")
    for key, path in sources.items():
        path.write_text(f"// fixture {key}\n", encoding="utf-8")
    if process_behavior == "contract":
        binary.write_text(
            "#!/bin/sh\n"
            "[ \"${1-}\" = \"--print-build-contract\" ] || exit 64\n"
            "self=$(/bin/realpath \"$0\")\n"
            "here=$(CDPATH= cd -- \"$(dirname -- \"$self\")\" && pwd)\n"
            "/bin/cat \"$here/query_contract.json\"\n",
            encoding="utf-8",
        )
    elif process_behavior == "inherited-stdout":
        binary.write_text(
            "#!/bin/sh\n"
            "[ \"${1-}\" = \"--print-build-contract\" ] || exit 64\n"
            "self=$(/bin/realpath \"$0\")\n"
            "here=$(CDPATH= cd -- \"$(dirname -- \"$self\")\" && pwd)\n"
            "/bin/sleep 2 &\n"
            "/bin/cat \"$here/query_contract.json\"\n",
            encoding="utf-8",
        )
    elif process_behavior == "nonzero":
        binary.write_text("#!/bin/sh\nexit 7\n", encoding="utf-8")
    elif process_behavior == "timeout":
        binary.write_text("#!/bin/sh\nexec /bin/sleep 5\n", encoding="utf-8")
    elif process_behavior == "ignore-term-timeout":
        binary.write_text(
            "#!/bin/sh\n"
            "trap '' TERM\n"
            "printf '%s\\n' \"$$\" > \"$0.pid\"\n"
            "while :; do :; done\n",
            encoding="utf-8",
        )
    elif process_behavior == "malformed":
        binary.write_text("#!/bin/sh\nprintf '%s\\n' '{not-json}'\n", encoding="utf-8")
    else:
        raise ValueError(f"unknown process behavior: {process_behavior}")
    binary.chmod(0o755)
    if metallib_state == "valid":
        metallib.write_bytes(metallib_bytes)
    elif metallib_state == "empty":
        metallib.write_bytes(b"")
    elif metallib_state == "directory":
        metallib.mkdir()
    elif metallib_state != "missing":
        raise ValueError(f"unknown metallib state: {metallib_state}")

    write_fixture_input_file_list(repository)
    source_count, source_hash = source_aggregate(repository)
    manifest = product_pair_manifest(
        binary.read_bytes(),
        metallib_bytes,
        source_count,
        source_hash,
        math_mode=math_mode,
    )
    if manifest_overrides:
        manifest.update(manifest_overrides)
    manifest_bytes = (
        json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
        + b"\n"
    )
    if manifest_state == "valid":
        manifest_path.write_bytes(manifest_bytes)
    elif manifest_state == "empty":
        manifest_path.write_bytes(b"")
    elif manifest_state == "malformed":
        manifest_path.write_bytes(b"{not-json}\n")
    elif manifest_state == "directory":
        manifest_path.mkdir()
    elif manifest_state != "missing":
        raise ValueError(f"unknown manifest state: {manifest_state}")

    query_contract = build_contract_for_manifest(manifest, manifest_bytes)
    if query_contract_overrides:
        query_contract.update(query_contract_overrides)
    query_contract_path.write_text(
        json.dumps(query_contract, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    if mutate_source_after_manifest:
        sources[mutate_source_after_manifest].write_text(
            f"// mutated fixture {mutate_source_after_manifest}\n",
            encoding="utf-8",
        )

    epoch = int(time.time()) - 20_000
    stamps = {
        "project": epoch + 100,
        "swift": epoch + 200,
        "metal": epoch + 220,
        "metalh": epoch + 230,
        "integral": epoch + 240,
        "compose": epoch + 250,
        "main": epoch + 260,
        "pair_script": epoch + 270,
        "binary": epoch + 500,
        "metallib": epoch + 600,
        "manifest": epoch + 650,
    }
    if times:
        stamps.update(times)
    set_mtime(project, stamps["project"])
    for key, path in sources.items():
        set_mtime(path, stamps[key])
    set_mtime(pair_script, stamps["pair_script"])
    set_mtime(binary, stamps["binary"])
    if metallib.exists():
        set_mtime(metallib, stamps["metallib"])
    if manifest_path.exists():
        set_mtime(manifest_path, stamps["manifest"])
    return repository, binary


def execute_swift_case(
    checks: list[dict[str, Any]],
    harness: Path,
    name: str,
    expected: bool,
    required_math_mode: str = "safe-precise",
    maximum_elapsed_seconds: float | None = None,
    require_process_cleanup: bool = False,
    symlink_argument: bool = False,
    **fixture_options: Any,
) -> None:
    repository, binary = make_swift_fixture(name, **fixture_options)
    launch_binary = binary
    if symlink_argument:
        launch_binary = binary.parent.parent / "symlink-alias" / "Blackhole"
        launch_binary.parent.mkdir(parents=True, exist_ok=True)
        launch_binary.symlink_to(binary)
    started = time.monotonic()
    completed = run([str(harness), str(repository), str(launch_binary), required_math_mode])
    elapsed = time.monotonic() - started
    observed_text = completed.stdout.strip()
    observed = completed.returncode == 0 and observed_text == "true"
    duration_passed = maximum_elapsed_seconds is None or elapsed <= maximum_elapsed_seconds
    cleanup_pid: int | None = None
    cleanup_passed = True
    if require_process_cleanup:
        pid_path = Path(str(binary) + ".pid")
        if pid_path.is_file():
            cleanup_pid = int(pid_path.read_text(encoding="utf-8").strip())
            deadline = time.monotonic() + 0.25
            while True:
                try:
                    os.kill(cleanup_pid, 0)
                    alive = True
                except ProcessLookupError:
                    alive = False
                if not alive or time.monotonic() >= deadline:
                    cleanup_passed = not alive
                    break
                time.sleep(0.01)
        else:
            cleanup_passed = False
    checks.append(
        {
            "name": name,
            "surface": "LauncherExecution.binaryIsCurrent",
            "expected": expected,
            "observed": observed,
            "stdout": observed_text,
            "stderr": completed.stderr.strip(),
            "elapsedSeconds": elapsed,
            "maximumElapsedSeconds": maximum_elapsed_seconds,
            "cleanupPID": cleanup_pid,
            "processCleanupPassed": cleanup_passed,
            "passed": completed.returncode == 0
            and observed == expected
            and duration_passed
            and cleanup_passed,
        }
    )
def execute_actual_renderer_case(
    checks: list[dict[str, Any]],
    harness: Path,
    renderer: Path,
    required_math_mode: str,
    label: str,
) -> dict[str, Any]:
    started = time.monotonic()
    query = run([str(renderer), "--print-build-contract"])
    query_elapsed = time.monotonic() - started
    try:
        contract = json.loads(query.stdout)
    except json.JSONDecodeError:
        contract = None
    metallib = renderer.parent / "default.metallib"
    pair_manifest = renderer.parent / PAIR_MANIFEST_NAME
    manifest_bytes = pair_manifest.read_bytes()
    manifest = json.loads(manifest_bytes)
    expected_contract = build_contract_for_manifest(manifest, manifest_bytes)
    isolated_binary = OUT / "host-only-query" / label / "Blackhole"
    isolated_binary.parent.mkdir(parents=True, exist_ok=True)
    if renderer.is_file():
        shutil.copy2(renderer, isolated_binary)
    isolated_started = time.monotonic()
    isolated_query = run([str(isolated_binary), "--print-build-contract"])
    isolated_elapsed = time.monotonic() - isolated_started
    try:
        isolated_contract = json.loads(isolated_query.stdout)
    except json.JSONDecodeError:
        isolated_contract = None

    triplet_dir = OUT / "self-contained-triplet" / label
    triplet_dir.mkdir(parents=True, exist_ok=True)
    triplet_binary = triplet_dir / "Blackhole"
    shutil.copy2(renderer, triplet_binary)
    shutil.copy2(metallib, triplet_dir / "default.metallib")
    shutil.copy2(pair_manifest, triplet_dir / PAIR_MANIFEST_NAME)
    triplet_query = run([str(triplet_binary), "--print-build-contract"])
    try:
        triplet_contract = json.loads(triplet_query.stdout)
    except json.JSONDecodeError:
        triplet_contract = None

    swapped_dir = OUT / "actual-swapped-metallib" / label
    swapped_dir.mkdir(parents=True, exist_ok=True)
    swapped_binary = swapped_dir / "Blackhole"
    shutil.copy2(renderer, swapped_binary)
    shutil.copy2(pair_manifest, swapped_dir / PAIR_MANIFEST_NAME)
    (swapped_dir / "default.metallib").write_bytes(
        b"different-nonempty-metallib-content"
    )
    swapped_query = run([str(swapped_binary), "--print-build-contract"])
    swapped_freshness = run(
        [str(harness), str(ROOT), str(swapped_binary), required_math_mode]
    )

    no_manifest_dir = OUT / "actual-missing-manifest" / label
    no_manifest_dir.mkdir(parents=True, exist_ok=True)
    no_manifest_binary = no_manifest_dir / "Blackhole"
    shutil.copy2(renderer, no_manifest_binary)
    shutil.copy2(metallib, no_manifest_dir / "default.metallib")
    no_manifest_query = run([str(no_manifest_binary), "--print-build-contract"])
    symlink_binary = OUT / "actual-symlink" / label / "Blackhole"
    symlink_binary.parent.mkdir(parents=True, exist_ok=True)
    symlink_binary.symlink_to(renderer)
    symlink_query = run([str(symlink_binary), "--print-build-contract"])
    try:
        symlink_contract = json.loads(symlink_query.stdout)
    except json.JSONDecodeError:
        symlink_contract = None
    symlink_freshness = run(
        [str(harness), str(ROOT), str(symlink_binary), required_math_mode]
    )
    freshness_started = time.monotonic()
    harness_run = run([str(harness), str(ROOT), str(renderer), required_math_mode])
    freshness_elapsed = time.monotonic() - freshness_started
    passed = (
        query.returncode == 0
        and contract == expected_contract
        and isolated_query.returncode != 0
        and isolated_contract is None
        and not (isolated_binary.parent / "default.metallib").exists()
        and triplet_query.returncode == 0
        and triplet_contract == expected_contract
        and swapped_query.returncode != 0
        and swapped_freshness.returncode == 0
        and swapped_freshness.stdout.strip() == "false"
        and no_manifest_query.returncode != 0
        and symlink_query.returncode == 0
        and symlink_contract == expected_contract
        and symlink_freshness.returncode == 0
        and symlink_freshness.stdout.strip() == "true"
        and harness_run.returncode == 0
        and harness_run.stdout.strip() == "true"
    )
    checks.append(
        {
            "name": f"actual_{label}_renderer_product_pair_is_current",
            "surface": "renderer --print-build-contract + LauncherExecution.binaryIsCurrent",
            "renderer": str(renderer),
            "requiredMathMode": required_math_mode,
            "expected": expected_contract,
            "observed": contract,
            "queryExitCode": query.returncode,
            "queryElapsedSeconds": query_elapsed,
            "queryStderr": query.stderr.strip(),
            "isolatedQueryWithoutMetallibRejected": {
                "binary": str(isolated_binary),
                "siblingMetallibExists": (isolated_binary.parent / "default.metallib").exists(),
                "exitCode": isolated_query.returncode,
                "elapsedSeconds": isolated_elapsed,
                "contract": isolated_contract,
                "stderr": isolated_query.stderr.strip(),
            },
            "selfContainedTripletAccepted": {
                "exitCode": triplet_query.returncode,
                "stderr": triplet_query.stderr.strip(),
            },
            "differentNonemptyMetallibRejected": {
                "exitCode": swapped_query.returncode,
                "stderr": swapped_query.stderr.strip(),
                "freshness": swapped_freshness.stdout.strip(),
            },
            "missingPairManifestRejected": {
                "exitCode": no_manifest_query.returncode,
                "stderr": no_manifest_query.stderr.strip(),
            },
            "canonicalSymlinkAccepted": {
                "queryExitCode": symlink_query.returncode,
                "queryStderr": symlink_query.stderr.strip(),
                "freshness": symlink_freshness.stdout.strip(),
            },
            "freshnessStdout": harness_run.stdout.strip(),
            "freshnessStderr": harness_run.stderr.strip(),
            "freshnessElapsedSeconds": freshness_elapsed,
            "passed": passed,
        }
    )
    return {
        "label": label,
        "requested": True,
        "path": str(renderer),
        "binarySHA256": sha256(renderer) if renderer.is_file() else None,
        "metallibPath": str(metallib),
        "metallibSHA256": sha256(metallib) if metallib.is_file() else None,
        "pairManifestPath": str(pair_manifest),
        "pairManifestSHA256": sha256(pair_manifest) if pair_manifest.is_file() else None,
        "contract": contract,
        "queryElapsedSeconds": query_elapsed,
        "isolatedQueryElapsedSeconds": isolated_elapsed,
        "freshnessElapsedSeconds": freshness_elapsed,
    }


def execute_actual_cross_swap_cases(
    checks: list[dict[str, Any]],
    harness: Path,
    release_renderer: Path,
    preview_renderer: Path,
) -> None:
    cases = (
        (
            "actual_release_host_release_manifest_preview_metallib_rejected",
            release_renderer,
            release_renderer.parent / PAIR_MANIFEST_NAME,
            preview_renderer.parent / "default.metallib",
            "safe-precise",
        ),
        (
            "actual_release_host_preview_manifest_preview_metallib_rejected",
            release_renderer,
            preview_renderer.parent / PAIR_MANIFEST_NAME,
            preview_renderer.parent / "default.metallib",
            "safe-precise",
        ),
        (
            "actual_preview_host_preview_manifest_release_metallib_rejected",
            preview_renderer,
            preview_renderer.parent / PAIR_MANIFEST_NAME,
            release_renderer.parent / "default.metallib",
            "fast-preview-non-scientific",
        ),
        (
            "actual_preview_host_release_manifest_release_metallib_rejected",
            preview_renderer,
            release_renderer.parent / PAIR_MANIFEST_NAME,
            release_renderer.parent / "default.metallib",
            "fast-preview-non-scientific",
        ),
    )
    for name, binary_source, manifest_source, metallib_source, math_mode in cases:
        destination = OUT / "actual-cross-swaps" / name
        destination.mkdir(parents=True, exist_ok=True)
        binary = destination / "Blackhole"
        shutil.copy2(binary_source, binary)
        shutil.copy2(manifest_source, destination / PAIR_MANIFEST_NAME)
        shutil.copy2(metallib_source, destination / "default.metallib")
        query = run([str(binary), "--print-build-contract"])
        freshness = run([str(harness), str(ROOT), str(binary), math_mode])
        passed = (
            query.returncode != 0
            and freshness.returncode == 0
            and freshness.stdout.strip() == "false"
        )
        checks.append(
            {
                "name": name,
                "surface": "actual compiled renderer query + Launcher freshness",
                "expected": "query nonzero and freshness false",
                "observed": {
                    "queryExitCode": query.returncode,
                    "queryStderr": query.stderr.strip(),
                    "freshness": freshness.stdout.strip(),
                    "freshnessStderr": freshness.stderr.strip(),
                },
                "passed": passed,
            }
        )


def extract_shell_resolver(source: str) -> str:
    start = source.index("canonical_renderer_path() {")
    end = source.index('\ncase "$ETA_RELAY"', start)
    return source[start:end].rstrip()


def write_shell_harness(source: str) -> Path:
    harness = OUT / "resolve_no_build_product_pair.sh"
    harness.write_text(
        """#!/bin/bash
set -euo pipefail
DERIVED_DATA_PATH="$1"
ROOT_DIR="$2"
CONFIGURATION="$3"
BIN_PATH="$4"
HOME="$5"
PYTHON_BIN="${BH_PYTHON:-python3}"
export HOME

"""
        + extract_shell_resolver(source)
        + """

resolve_no_build_binary_path
""",
        encoding="utf-8",
    )
    harness.chmod(0o755)
    return harness


def ensure_fixture_repository(repository: Path) -> None:
    files = {
        repository / "Blackhole.xcodeproj/project.pbxproj": "// shell fixture project\n",
        repository / "Blackhole/main.swift": "// shell fixture main\n",
        repository / "scripts/write_renderer_product_pair_manifest.sh": "#!/bin/sh\n# shell fixture pair builder\n",
    }
    for path, contents in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(contents, encoding="utf-8")
    write_fixture_input_file_list(repository)


def make_product(
    binary: Path,
    repository: Path,
    *,
    metallib_state: str = "valid",
    manifest_state: str = "valid",
    mtime: int | None = None,
    prepare_fixture_repository: bool = True,
) -> None:
    # Most callers own a disposable fixture repository and need it populated.
    # The full run_pipeline integration case deliberately binds a fixture
    # product to the real, read-only repository source ledger.  Rewriting that
    # ledger (even with identical bytes) changes its mtime and makes every
    # already-built renderer correctly appear stale.  Never mutate the live
    # repository merely to validate freshness.
    if prepare_fixture_repository:
        ensure_fixture_repository(repository)
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_text(
        "#!/bin/sh\n"
        "if [ \"${1-}\" = \"--print-build-contract\" ]; then\n"
        "  self=$(/bin/realpath \"$0\")\n"
        "  here=$(CDPATH= cd -- \"$(dirname -- \"$self\")\" && pwd)\n"
        "  exec /bin/cat \"$here/query_contract.json\"\n"
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    binary.chmod(0o755)
    if mtime is None:
        mtime = int(time.time()) + 1_000
    set_mtime(binary, mtime)
    metallib = binary.parent / "default.metallib"
    if metallib_state == "valid":
        metallib.write_bytes(b"metallib-fixture")
    elif metallib_state == "empty":
        metallib.write_bytes(b"")
    elif metallib_state != "missing":
        raise ValueError(f"unknown metallib state: {metallib_state}")
    source_count, source_hash = source_aggregate(repository)
    manifest = product_pair_manifest(
        binary.read_bytes(),
        FIXTURE_METALLIB,
        source_count,
        source_hash,
    )
    manifest_bytes = (
        json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
        + b"\n"
    )
    manifest_path = binary.parent / PAIR_MANIFEST_NAME
    if manifest_state == "valid":
        manifest_path.write_bytes(manifest_bytes)
    elif manifest_state == "empty":
        manifest_path.write_bytes(b"")
    elif manifest_state != "missing":
        raise ValueError(f"unknown manifest state: {manifest_state}")
    (binary.parent / "query_contract.json").write_text(
        json.dumps(
            build_contract_for_manifest(manifest, manifest_bytes),
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n",
        encoding="utf-8",
    )


def execute_shell_case(
    checks: list[dict[str, Any]],
    harness: Path,
    name: str,
    setup: Any,
    expected_path: Path | None,
) -> None:
    base = OUT / "shell-fixtures" / name
    derived = base / "derived"
    repository = base / "repository"
    home = base / "home"
    setup(derived, repository, home)
    completed = run(
        [
            str(harness),
            str(derived),
            str(repository),
            "Release",
            str(base / "unused-bin-path"),
            str(home),
        ]
    )
    observed = completed.stdout.strip()
    if expected_path is None:
        passed = completed.returncode != 0 and not observed
        expected = "resolver failure"
    else:
        passed = completed.returncode == 0 and observed == str(expected_path)
        expected = str(expected_path)
    checks.append(
        {
            "name": name,
            "surface": "run_pipeline.resolve_no_build_binary_path",
            "expected": expected,
            "observed": observed or f"exit {completed.returncode}",
            "stderr": completed.stderr.strip(),
            "passed": passed,
        }
    )


def main() -> None:
    args = parse_args()
    live_input_state_before = live_renderer_input_state()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    launcher_source = LAUNCHER.read_text(encoding="utf-8")
    pipeline_source = PIPELINE.read_text(encoding="utf-8")
    checks: list[dict[str, Any]] = []
    actual_renderers: list[dict[str, Any]] = []

    app_main_source = APP_MAIN.read_text(encoding="utf-8")
    query_start = app_main_source.index('if arguments.contains("--print-build-contract")')
    query_end = app_main_source.index("\n        if arguments.contains(\"--help\")", query_start)
    params_builder_start = app_main_source.index("let logical = CLI.parse", query_end)
    query_block = app_main_source[query_start:query_end]
    pair_helper_source = PAIR_HELPER.read_text(encoding="utf-8")
    checks.append(
        {
            "name": "build_contract_query_precedes_params_builder_and_metal",
            "surface": "AppMain.run",
            "expected": "packed ABI + adjacent metallib SHA validation and return before ParamsBuilder/Metal/Renderer",
            "observed": {
                "queryBeforeParamsBuilder": query_start < params_builder_start,
                "validatesPackedABI": "validatePackedParamsABIOrThrow()" in query_block,
                "returnsBeforeParamsBuilder": "return" in query_block,
                "rendererCallAbsent": "Renderer." not in query_block,
                "metalAPICallAbsent": "MTLCreateSystemDefaultDevice" not in query_block
                and "RenderSetup." not in query_block,
                "verifiesExactAdjacentTriplet": "RendererProductPairVerifier.verifyAdjacent" in query_block,
                "helperHashesExecutableAndMetallib": "manifest.executableSHA256 == executableSHA256" in pair_helper_source
                and "manifest.metalLibrarySHA256 == metalLibrarySHA256" in pair_helper_source,
            },
            "passed": query_start < params_builder_start
            and "validatePackedParamsABIOrThrow()" in query_block
            and "return" in query_block
            and "Renderer." not in query_block
            and "MTLCreateSystemDefaultDevice" not in query_block
            and "RenderSetup." not in query_block
            and "RendererProductPairVerifier.verifyAdjacent" in query_block
            and "manifest.executableSHA256 == executableSHA256" in pair_helper_source
            and "manifest.metalLibrarySHA256 == metalLibrarySHA256" in pair_helper_source,
        }
    )
    checks.append(
        {
            "name": "gui_render_clears_external_metallib_override",
            "surface": "LauncherExecution.processEnvironment",
            "expected": "GUI render uses the executable-adjacent metallib accepted by freshness",
            "observed": 'environment.removeValue(forKey: "BH_METALLIB_PATH")'
            in launcher_source,
            "passed": 'environment.removeValue(forKey: "BH_METALLIB_PATH")'
            in launcher_source,
        }
    )
    checks.append(
        {
            "name": "pipeline_clears_external_metallib_override_after_triplet_gate",
            "surface": "Blackhole/run_pipeline.sh",
            "expected": "accepted adjacent triplet cannot be replaced by inherited BH_METALLIB_PATH",
            "observed": "unset BH_METALLIB_PATH" in pipeline_source,
            "passed": "unset BH_METALLIB_PATH" in pipeline_source,
        }
    )
    run_render_start = launcher_source.index("    func runRender()")
    run_render_end = launcher_source.index("\n    func stopRender()", run_render_start)
    run_render_block = launcher_source[run_render_start:run_render_end]
    checks.append(
        {
            "name": "final_render_applies_freshness_once_at_click_time",
            "surface": "LauncherExecution.runRender",
            "expected": {
                "requestedTrueCurrentTrue": True,
                "requestedTrueCurrentFalse": False,
                "requestedFalseCurrentTrue": False,
            },
            "observed": {
                "effectiveHelperTruthTable": {
                    "requestedTrueCurrentTrue": True and True,
                    "requestedTrueCurrentFalse": True and False,
                    "requestedFalseCurrentTrue": False and True,
                },
                "runRenderCallsFreshness": "Self.blackholeBinaryIsCurrent" in run_render_block,
                "plannerConsumesFinalNoBuild": "commandInputs(noBuild: finalNoBuild)" in run_render_block,
                "commandPreviewDoesNotHash": "Self.blackholeBinaryIsCurrent" not in launcher_source[
                    launcher_source.index("    var commandPlan:"):run_render_start
                ],
            },
            "passed": "Self.effectiveFinalNoBuild" in run_render_block
            and "Self.blackholeBinaryIsCurrent" in run_render_block
            and "commandInputs(noBuild: finalNoBuild)" in run_render_block
            and "requested && rendererCurrent" in launcher_source,
        }
    )
    project_source = PROJECT.read_text(encoding="utf-8")
    pair_script_source = PAIR_BUILD_SCRIPT.read_text(encoding="utf-8")
    renderer_configuration_ids = (
        "C0152EB12F47E42B00DEB017",  # Debug
        "C0152EB22F47E42B00DEB017",  # Release
        "C0152EB42F47E42B00DEB017",  # PreviewRelease
    )
    renderer_configuration_blocks: dict[str, str] = {}
    for identifier in renderer_configuration_ids:
        start = project_source.index(f"\t\t{identifier} /*")
        end = project_source.index("\n\t\t};", start)
        renderer_configuration_blocks[identifier] = project_source[start:end]
    target_signing_disabled = all(
        block.count("CODE_SIGNING_ALLOWED = NO;") == 1
        for block in renderer_configuration_blocks.values()
    )
    checks.append(
        {
            "name": "blackhole_target_disables_post_manifest_codesign",
            "surface": "Blackhole target Debug/Release/PreviewRelease build settings",
            "expected": (
                "target CodeSign is disabled in every renderer configuration; "
                "the manifest binds the final linker-produced executable bytes"
            ),
            "observed": {
                identifier: "CODE_SIGNING_ALLOWED = NO;" in block
                for identifier, block in renderer_configuration_blocks.items()
            },
            "passed": target_signing_disabled
            and "explicit CODE_SIGNING_ALLOWED=YES override" in pair_script_source
            and "runtime verifier will reject it closed" in pair_script_source,
        }
    )
    input_file_list = ROOT / "scripts/renderer_product_pair_inputs.xcfilelist"
    listed_inputs = [
        line[len("$(SRCROOT)/"):]
        for line in input_file_list.read_text(encoding="utf-8").splitlines()
        if line.startswith("$(SRCROOT)/")
    ]
    actual_inputs = actual_renderer_source_paths(ROOT)
    checks.append(
        {
            "name": "xcode_final_phase_binds_actual_math_mode_and_source_aggregate",
            "surface": "Blackhole target product-pair build phase",
            "expected": "post-link/metallib declared inputs, actual Metal/Swift mode cross-check, same-directory atomic manifest",
            "observed": {
                "phasePresent": "Bind Renderer Product Pair" in project_source,
                "binaryInput": "$(TARGET_BUILD_DIR)/$(EXECUTABLE_PATH)" in project_source,
                "metallibInput": "$(TARGET_BUILD_DIR)/default.metallib" in project_source,
                "inputFileListRegistered": "$(SRCROOT)/scripts/renderer_product_pair_inputs.xcfilelist" in project_source,
                "inputFileListExact": listed_inputs == actual_inputs,
                "sourceFileCount": len(listed_inputs),
                "actualMetalMode": "MTL_FAST_MATH" in pair_script_source,
                "compiledSwiftMode": "SWIFT_ACTIVE_COMPILATION_CONDITIONS" in pair_script_source,
                "sameDirectoryTemporary": 'temporary_path="${product_dir}/.${manifest_name}.$$"' in pair_script_source,
            },
            "passed": all(
                token in project_source
                for token in (
                    "Bind Renderer Product Pair",
                    "$(TARGET_BUILD_DIR)/$(EXECUTABLE_PATH)",
                    "$(TARGET_BUILD_DIR)/default.metallib",
                    "$(SRCROOT)/scripts/renderer_product_pair_inputs.xcfilelist",
                )
            )
            and listed_inputs == actual_inputs
            and "MTL_FAST_MATH" in pair_script_source
            and "SWIFT_ACTIVE_COMPILATION_CONDITIONS" in pair_script_source
            and 'temporary_path="${product_dir}/.${manifest_name}.$$"' in pair_script_source,
        }
    )

    for mutation in ("missing_entry", "duplicate_entry", "new_nested_source"):
        repository = OUT / "xcfilelist-negative" / mutation / "repository"
        ensure_fixture_repository(repository)
        file_list = repository / "scripts/renderer_product_pair_inputs.xcfilelist"
        entries = file_list.read_text(encoding="utf-8").splitlines()
        if mutation == "missing_entry":
            file_list.write_text("\n".join(entries[:-1]) + "\n", encoding="utf-8")
        elif mutation == "duplicate_entry":
            file_list.write_text(
                "\n".join(sorted(entries + [entries[-1]])) + "\n",
                encoding="utf-8",
            )
        else:
            added = repository / "Blackhole/Sources/Nested/NewRendererInput.swift"
            added.parent.mkdir(parents=True, exist_ok=True)
            added.write_text("// intentionally omitted from fixture xcfilelist\n", encoding="utf-8")
        try:
            source_aggregate(repository)
            rejected = False
        except (OSError, ValueError):
            rejected = True
        checks.append(
            {
                "name": f"xcfilelist_{mutation}_rejected",
                "surface": "validator source_aggregate authoritative file-list parser",
                "expected": "rejected",
                "observed": "rejected" if rejected else "accepted",
                "passed": rejected,
            }
        )

    try:
        swift_harness = compile_swift_harness(launcher_source)
        epoch = int(time.time()) - 20_000
        execute_swift_case(
            checks,
            swift_harness,
            "fresh_split_product_pair",
            True,
            maximum_elapsed_seconds=1.75,
        )
        execute_swift_case(
            checks,
            swift_harness,
            "launcher_canonicalizes_symlink_before_sibling_validation",
            True,
            symlink_argument=True,
            maximum_elapsed_seconds=1.75,
        )
        execute_swift_case(
            checks,
            swift_harness,
            "fresh_preview_product_pair",
            True,
            required_math_mode="fast-preview-non-scientific",
            math_mode="fast-preview-non-scientific",
        )
        execute_swift_case(
            checks,
            swift_harness,
            "missing_metallib_rejected",
            False,
            metallib_state="missing",
        )
        execute_swift_case(
            checks,
            swift_harness,
            "empty_metallib_rejected",
            False,
            metallib_state="empty",
        )
        execute_swift_case(
            checks,
            swift_harness,
            "nonregular_metallib_rejected",
            False,
            metallib_state="directory",
        )
        execute_swift_case(
            checks, swift_harness, "missing_pair_manifest_rejected", False,
            manifest_state="missing",
        )
        execute_swift_case(
            checks, swift_harness, "empty_pair_manifest_rejected", False,
            manifest_state="empty",
        )
        execute_swift_case(
            checks, swift_harness, "malformed_pair_manifest_rejected", False,
            manifest_state="malformed",
        )
        execute_swift_case(
            checks, swift_harness, "nonregular_pair_manifest_rejected", False,
            manifest_state="directory",
        )
        execute_swift_case(
            checks,
            swift_harness,
            "newer_swift_rejects_binary",
            False,
            times={"swift": epoch + 700},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "newer_nested_metal_rejects_metallib",
            False,
            times={"metal": epoch + 700},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "newer_metal_header_rejects_metallib",
            False,
            times={"metalh": epoch + 700},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "newer_top_level_integral_rejects_metallib",
            False,
            times={"integral": epoch + 700},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "newer_top_level_compose_rejects_metallib",
            False,
            times={"compose": epoch + 700},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "newer_root_main_swift_rejects_binary",
            False,
            times={"main": epoch + 700},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "content_changed_with_old_mtime_rejected_by_source_aggregate",
            False,
            mutate_source_after_manifest="main",
        )
        execute_swift_case(
            checks,
            swift_harness,
            "metal_may_postdate_binary_when_metallib_is_newer",
            True,
            times={"binary": epoch + 400, "metal": epoch + 550, "metallib": epoch + 700},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "swift_may_postdate_metallib_when_binary_is_newer",
            True,
            times={"metallib": epoch + 400, "swift": epoch + 550, "binary": epoch + 700},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "project_must_predate_earlier_artifact",
            False,
            times={"metallib": epoch + 400, "project": epoch + 500, "binary": epoch + 700},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "wrong_math_mode_rejected",
            False,
            manifest_overrides={"metalMathMode": "fast-preview-non-scientific"},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "wrong_build_contract_schema_rejected",
            False,
            query_contract_overrides={"schema": "blackhole-renderer-build-contract-v1"},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "wrong_atlas_stack_protocol_rejected",
            False,
            manifest_overrides={"atlasStackProtocol": "schema-v2"},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "wrong_serve_time_protocol_rejected",
            False,
            manifest_overrides={"serveTimeProtocol": "camera-only-v0"},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "wrong_metallib_hash_rejected",
            False,
            manifest_overrides={"metalLibrarySHA256": "00" * 32},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "swapped_metallib_content_rejected",
            False,
            metallib_bytes=b"swapped-metallib-fixture",
            manifest_overrides={
                "metalLibrarySHA256": hashlib.sha256(FIXTURE_METALLIB).hexdigest()
            },
        )
        execute_swift_case(
            checks,
            swift_harness,
            "wrong_metallib_load_policy_rejected",
            False,
            manifest_overrides={"metalLibraryLoadPolicy": "main-bundle-resource-v1"},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "wrong_metallib_file_name_rejected",
            False,
            manifest_overrides={"metalLibraryFileName": "other.metallib"},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "wrong_product_pair_policy_rejected",
            False,
            manifest_overrides={"productPairPolicy": "unbound-v0"},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "unvalidated_packed_abi_rejected",
            False,
            query_contract_overrides={"packedABIValidated": False},
        )
        execute_swift_case(
            checks,
            swift_harness,
            "nonzero_contract_query_rejected",
            False,
            process_behavior="nonzero",
        )
        execute_swift_case(
            checks,
            swift_harness,
            "malformed_contract_query_rejected",
            False,
            process_behavior="malformed",
        )
        execute_swift_case(
            checks,
            swift_harness,
            "background_grandchild_inheriting_stdout_does_not_block",
            True,
            process_behavior="inherited-stdout",
            maximum_elapsed_seconds=1.25,
        )
        execute_swift_case(
            checks,
            swift_harness,
            "timed_out_contract_query_rejected_within_bound",
            False,
            process_behavior="timeout",
            maximum_elapsed_seconds=1.5,
        )
        execute_swift_case(
            checks,
            swift_harness,
            "sigterm_ignoring_query_is_sigkilled_and_reaped",
            False,
            process_behavior="ignore-term-timeout",
            maximum_elapsed_seconds=1.75,
            require_process_cleanup=True,
        )

        if args.renderer is not None:
            actual_renderers.append(execute_actual_renderer_case(
                checks,
                swift_harness,
                args.renderer.resolve(),
                args.renderer_math_mode,
                "explicit",
            ))
        if args.release_renderer is not None:
            actual_renderers.append(execute_actual_renderer_case(
                checks,
                swift_harness,
                args.release_renderer.resolve(),
                "safe-precise",
                "release",
            ))
        if args.preview_renderer is not None:
            actual_renderers.append(execute_actual_renderer_case(
                checks,
                swift_harness,
                args.preview_renderer.resolve(),
                "fast-preview-non-scientific",
                "preview",
            ))
        if args.release_renderer is not None and args.preview_renderer is not None:
            execute_actual_cross_swap_cases(
                checks,
                swift_harness,
                args.release_renderer.resolve(),
                args.preview_renderer.resolve(),
            )

        shell_harness = write_shell_harness(pipeline_source)

        def pipeline_file_list_mutation(
            mutation: str,
        ) -> Any:
            def setup(derived: Path, repository: Path, home: Path) -> None:
                del home
                make_product(derived / "Build/Products/Release/Blackhole", repository)
                file_list = repository / "scripts/renderer_product_pair_inputs.xcfilelist"
                entries = file_list.read_text(encoding="utf-8").splitlines()
                if mutation == "missing_entry":
                    file_list.write_text("\n".join(entries[:-1]) + "\n", encoding="utf-8")
                elif mutation == "duplicate_entry":
                    file_list.write_text(
                        "\n".join(sorted(entries + [entries[-1]])) + "\n",
                        encoding="utf-8",
                    )
                else:
                    added = repository / "Blackhole/Sources/Nested/NewRendererInput.swift"
                    added.parent.mkdir(parents=True, exist_ok=True)
                    added.write_text("// omitted new source\n", encoding="utf-8")
            return setup

        for mutation in ("missing_entry", "duplicate_entry", "new_nested_source"):
            execute_shell_case(
                checks,
                shell_harness,
                f"pipeline_xcfilelist_{mutation}_rejected",
                pipeline_file_list_mutation(mutation),
                None,
            )

        def source_touched_after_product(
            derived: Path, repository: Path, home: Path
        ) -> None:
            del home
            make_product(derived / "Build/Products/Release/Blackhole", repository)
            set_mtime(
                repository / "Blackhole/main.swift",
                int(time.time()) + 10_000,
            )

        execute_shell_case(
            checks,
            shell_harness,
            "pipeline_rejects_source_newer_than_bound_artifacts",
            source_touched_after_product,
            None,
        )

        def primary_incomplete_repo_complete(derived: Path, repository: Path, home: Path) -> None:
            del home
            make_product(
                derived / "Build/Products/Release/Blackhole",
                repository,
                metallib_state="missing",
            )
            make_product(repository / ".DerivedData/Build/Products/Release/Blackhole", repository)

        execute_shell_case(
            checks,
            shell_harness,
            "shell_skips_primary_without_metallib",
            primary_incomplete_repo_complete,
            OUT
            / "shell-fixtures/shell_skips_primary_without_metallib/repository/.DerivedData/Build/Products/Release/Blackhole",
        )

        def primary_complete_wins(derived: Path, repository: Path, home: Path) -> None:
            del home
            make_product(derived / "Build/Products/Release/Blackhole", repository)
            make_product(repository / ".DerivedData/Build/Products/Release/Blackhole", repository)

        execute_shell_case(
            checks,
            shell_harness,
            "shell_prefers_complete_primary_pair",
            primary_complete_wins,
            OUT
            / "shell-fixtures/shell_prefers_complete_primary_pair/derived/Build/Products/Release/Blackhole",
        )

        def empty_primary_repo_complete(derived: Path, repository: Path, home: Path) -> None:
            del home
            make_product(
                derived / "Build/Products/Release/Blackhole",
                repository,
                metallib_state="empty",
            )
            make_product(repository / ".DerivedData/Build/Products/Release/Blackhole", repository)

        execute_shell_case(
            checks,
            shell_harness,
            "shell_skips_empty_primary_metallib",
            empty_primary_repo_complete,
            OUT
            / "shell-fixtures/shell_skips_empty_primary_metallib/repository/.DerivedData/Build/Products/Release/Blackhole",
        )

        def missing_manifest_primary_repo_complete(derived: Path, repository: Path, home: Path) -> None:
            del home
            make_product(
                derived / "Build/Products/Release/Blackhole",
                repository,
                manifest_state="missing",
            )
            make_product(repository / ".DerivedData/Build/Products/Release/Blackhole", repository)

        execute_shell_case(
            checks,
            shell_harness,
            "shell_skips_primary_without_pair_manifest",
            missing_manifest_primary_repo_complete,
            OUT
            / "shell-fixtures/shell_skips_primary_without_pair_manifest/repository/.DerivedData/Build/Products/Release/Blackhole",
        )

        def canonical_symlink_triplet(derived: Path, repository: Path, home: Path) -> None:
            del home
            actual = repository / "actual-product/Blackhole"
            make_product(actual, repository)
            link = derived / "Build/Products/Release/Blackhole"
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(actual)

        execute_shell_case(
            checks,
            shell_harness,
            "shell_canonicalizes_symlink_before_sibling_validation",
            canonical_symlink_triplet,
            OUT
            / "shell-fixtures/shell_canonicalizes_symlink_before_sibling_validation/repository/actual-product/Blackhole",
        )

        def swapped_nonempty_metallib(derived: Path, repository: Path, home: Path) -> None:
            del home
            binary = derived / "Build/Products/Release/Blackhole"
            make_product(binary, repository)
            (binary.parent / "default.metallib").write_bytes(b"swapped-nonempty-metallib")

        execute_shell_case(
            checks,
            shell_harness,
            "shell_rejects_different_nonempty_metallib",
            swapped_nonempty_metallib,
            None,
        )

        def no_complete_pair(derived: Path, repository: Path, home: Path) -> None:
            del home
            make_product(
                derived / "Build/Products/Release/Blackhole",
                repository,
                metallib_state="missing",
            )
            make_product(
                repository / ".DerivedData/Build/Products/Release/Blackhole",
                repository,
                metallib_state="empty",
            )

        execute_shell_case(
            checks,
            shell_harness,
            "shell_fails_without_complete_pair",
            no_complete_pair,
            None,
        )

        shell_epoch = int(time.time()) + 1_000

        def newest_complete_home_pair(derived: Path, repository: Path, home: Path) -> None:
            del derived
            make_product(
                home
                / "Library/Developer/Xcode/DerivedData/Blackhole-older/Build/Products/Release/Blackhole",
                repository,
                mtime=shell_epoch + 100,
            )
            make_product(
                home
                / "Library/Developer/Xcode/DerivedData/Blackhole-newer/Build/Products/Release/Blackhole",
                repository,
                mtime=shell_epoch + 200,
            )

        execute_shell_case(
            checks,
            shell_harness,
            "shell_selects_newest_complete_home_pair",
            newest_complete_home_pair,
            OUT
            / "shell-fixtures/shell_selects_newest_complete_home_pair/home/Library/Developer/Xcode/DerivedData/Blackhole-newer/Build/Products/Release/Blackhole",
        )

        def newest_incomplete_home_is_ignored(derived: Path, repository: Path, home: Path) -> None:
            del derived
            make_product(
                home
                / "Library/Developer/Xcode/DerivedData/Blackhole-complete/Build/Products/Release/Blackhole",
                repository,
                mtime=shell_epoch + 100,
            )
            make_product(
                home
                / "Library/Developer/Xcode/DerivedData/Blackhole-incomplete/Build/Products/Release/Blackhole",
                repository,
                metallib_state="missing",
                mtime=shell_epoch + 300,
            )

        execute_shell_case(
            checks,
            shell_harness,
            "shell_ignores_newest_incomplete_home_candidate",
            newest_incomplete_home_is_ignored,
            OUT
            / "shell-fixtures/shell_ignores_newest_incomplete_home_candidate/home/Library/Developer/Xcode/DerivedData/Blackhole-complete/Build/Products/Release/Blackhole",
        )

        # Exercise the complete run_pipeline integration up to its documented
        # BH_PRINT_CMD early exit. The fixture binary is never executed.
        integration = OUT / "pipeline-integration"
        integration_binary = (
            integration / "derived/Build/Products/Release/Blackhole"
        )
        make_product(
            integration_binary,
            ROOT,
            prepare_fixture_repository=False,
        )
        command_file = integration / "translated-command.txt"
        environment = os.environ.copy()
        environment.update(
            {
                "BH_DERIVED_DATA_PATH": str(integration / "derived"),
                "BH_PRINT_CMD": str(command_file),
                "HOME": str(integration / "home"),
            }
        )
        completed = subprocess.run(
            [
                str(PIPELINE),
                "--no-build",
                "--quality",
                "preview",
                "--width",
                "16",
                "--height",
                "16",
                "--output",
                str(integration / "not-rendered.png"),
            ],
            cwd=ROOT,
            env=environment,
            text=True,
            capture_output=True,
        )
        translated = (
            command_file.read_text(encoding="utf-8").splitlines()
            if command_file.is_file()
            else []
        )
        checks.append(
            {
                "name": "full_pipeline_no_build_uses_complete_primary_pair",
                "surface": "Blackhole/run_pipeline.sh",
                "expected": str(integration_binary),
                "observed": translated[0] if translated else f"exit {completed.returncode}",
                "stderr": completed.stderr.strip(),
                "passed": completed.returncode == 0
                and bool(translated)
                and translated[0] == str(integration_binary),
            }
        )
    except Exception as exc:  # Keep a durable report for setup/compiler failures.
        checks.append(
            {
                "name": "validator_execution",
                "surface": "validator",
                "expected": "successful harness execution",
                "observed": repr(exc),
                "passed": False,
            }
        )

    live_input_state_after = live_renderer_input_state()
    changed_live_inputs = sorted(
        relative
        for relative in set(live_input_state_before) | set(live_input_state_after)
        if live_input_state_before.get(relative) != live_input_state_after.get(relative)
    )
    checks.append(
        {
            "name": "validator_preserves_live_renderer_inputs_exactly",
            "surface": "validator process boundary",
            "expected": "all authoritative renderer input paths, SHA-256, sizes, and mtimes unchanged",
            "observed": {"changedInputs": changed_live_inputs},
            "passed": not changed_live_inputs,
        }
    )

    failures = [check["name"] for check in checks if not check["passed"]]
    report = {
        "passed": not failures,
        "claim": (
            "Cached GUI and --no-build launches accept only the exact adjacent "
            "Blackhole executable + default.metallib + renderer_product_pair_v1.json "
            "triplet produced by one build. Independent checks bind all three SHA-256 "
            "digests, the authoritative sorted xcfilelist source count and aggregate, "
            "the bounded host-only build-contract query, packed ABI validation, load "
            "and pair policies, actual Metal/Swift math-mode agreement, and exact "
            "atlas/serve protocols. The renderer target disables Xcode's post-manifest "
            "CodeSign task so the manifest binds final linker-produced executable bytes; "
            "a signing override that mutates them is rejected closed. Missing, stale, "
            "content-swapped, cross-configuration, "
            "source-set-divergent, symlink-inconsistent, and hanging-query controls are "
            "rejected before a cached render is launched."
        ),
        "sourceHashes": {
            str(VALIDATOR.relative_to(ROOT)): sha256(VALIDATOR),
            str(LAUNCHER.relative_to(ROOT)): sha256(LAUNCHER),
            str(PIPELINE.relative_to(ROOT)): sha256(PIPELINE),
            str(APP_MAIN.relative_to(ROOT)): sha256(APP_MAIN),
            str(PAIR_HELPER.relative_to(ROOT)): sha256(PAIR_HELPER),
            str(CLI.relative_to(ROOT)): sha256(CLI),
            str(RENDER_OUTPUTS.relative_to(ROOT)): sha256(RENDER_OUTPUTS),
            str(RENDER_SETUP.relative_to(ROOT)): sha256(RENDER_SETUP),
            str(PROJECT.relative_to(ROOT)): sha256(PROJECT),
            str(PAIR_BUILD_SCRIPT.relative_to(ROOT)): sha256(PAIR_BUILD_SCRIPT),
            str(PAIR_INPUTS.relative_to(ROOT)): sha256(PAIR_INPUTS),
            str(FREEZE_SCRIPT.relative_to(ROOT)): sha256(FREEZE_SCRIPT),
        },
        "actualRenderers": actual_renderers,
        "checks": checks,
        "failures": failures,
    }
    REPORT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "checks"}, indent=2, sort_keys=True))
    print(f"report={REPORT}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
