#!/usr/bin/env python3
"""Validate MRI source auto-discovery and persistent atlas reuse.

The HDF5 input comes from the explicit synthetic I/O fixture validator and is
not scientific MRI evidence. This gate covers launcher/pipeline plumbing only.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_mri_source_autoprepare")
FIXTURE = Path("/private/tmp/bh_shearing_box_atlas/fixture.h5")


def run_pipeline(
    command_file: Path,
    cache: Path,
    derived_data: Path,
    *,
    no_build: bool,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["BH_MRI_SHEARING_BOX_HDF5"] = str(FIXTURE)
    env["BH_CACHE_ROOT"] = str(cache)
    env["BH_PRINT_CMD"] = str(command_file)
    env["BH_DERIVED_DATA_PATH"] = str(derived_data)
    env["BH_BUILD_CONFIGURATION"] = "Release"
    command = [
        str(ROOT / "Blackhole/run_pipeline.sh"),
        "--source-model", "mri-shearing-box-disk-v1",
        "--quality", "preview",
        "--width", "64", "--height", "36",
        "--disk-atlas-width", "96", "--disk-atlas-height", "48",
        "--output", "/private/tmp/mri_autoprepare_probe.png",
    ]
    if no_build:
        command.insert(-2, "--no-build")
    return subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--derived-data",
        default=str(OUT / "derived_data"),
        help="Xcode DerivedData containing (or receiving) the Release product pair",
    )
    parser.add_argument(
        "--no-build",
        action="store_true",
        help="reuse an existing, current Release renderer product pair",
    )
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    subprocess.run(["python3", str(ROOT / "scripts/validate_shearing_box_atlas.py")], cwd=ROOT, check=True)
    cache = OUT / "cache"
    derived_data = Path(args.derived_data).expanduser().resolve()
    shutil.rmtree(cache, ignore_errors=True)
    if not args.no_build:
        shutil.rmtree(derived_data, ignore_errors=True)
    first_cmd, second_cmd = OUT / "first.cmd", OUT / "second.cmd"
    first_cmd.unlink(missing_ok=True)
    second_cmd.unlink(missing_ok=True)
    # Mirror a clean GUI start: the first preparation is allowed to build the
    # exact adjacent renderer product triplet. The second request must then use
    # both the current product pair and the content-addressed MRI atlas cache
    # without rebuilding either one.
    first = run_pipeline(first_cmd, cache, derived_data, no_build=args.no_build)
    second = run_pipeline(second_cmd, cache, derived_data, no_build=True)
    combined_first = first.stdout + first.stderr
    combined_second = second.stdout + second.stderr
    (OUT / "first.log").write_text(combined_first, encoding="utf-8")
    (OUT / "second.log").write_text(combined_second, encoding="utf-8")
    failures: list[str] = []
    if first.returncode != 0:
        failures.append(f"first auto-prepare failed: {combined_first[-800:]}")
    if second.returncode != 0:
        failures.append(f"second cached prepare failed: {combined_second[-800:]}")
    if "snapshot auto-selected" not in combined_first:
        failures.append("pipeline did not auto-select BH_MRI_SHEARING_BOX_HDF5")
    if "cache            miss" not in combined_first:
        failures.append("first preparation was not reported as a cache miss")
    if "cache            hit" not in combined_second:
        failures.append("second preparation did not reuse the atlas cache")
    first_built_product_pair = "status           completed" in combined_first
    first_reused_product_pair = "status           skipped (--no-build)" in combined_first
    if args.no_build:
        if not first_reused_product_pair:
            failures.append("first preparation did not reuse the requested renderer product pair")
    elif not first_built_product_pair:
        failures.append("clean first preparation did not build a renderer product pair")
    if "status           skipped (--no-build)" not in combined_second:
        failures.append("second preparation did not reuse the current renderer product pair")
    atlases = sorted(cache.glob("mri_shearing_box_*.bin"))
    if len(atlases) != 1 or not Path(str(atlases[0]) + ".json").exists():
        failures.append(f"expected exactly one cached atlas plus metadata, got {atlases}")
    command_text = second_cmd.read_text(encoding="utf-8") if second_cmd.exists() else ""
    if not atlases or str(atlases[0]) not in command_text:
        failures.append("translated renderer command does not use the cached MRI atlas")
    serve_ready = False
    serve_frame = False
    command_lines = [line for line in command_text.splitlines() if line]
    if len(command_lines) >= 2:
        executable = Path(command_lines[0])
        if not executable.is_file():
            failures.append(f"warm MRI preview renderer product is missing: {executable}")
        elif not os.access(executable, os.X_OK):
            failures.append(f"warm MRI preview renderer product is not executable: {executable}")
        else:
            try:
                served = subprocess.run(
                    [command_lines[0], *command_lines[1:], "--serve"],
                    input="quit\n", text=True, capture_output=True, timeout=60,
                )
                serve_ready = "SERVE_READY" in served.stdout
                serve_frame = "SERVE_FRAME 0" in served.stdout
                if served.returncode != 0 or not serve_ready or not serve_frame:
                    failures.append(f"warm MRI preview serve smoke failed: {(served.stdout + served.stderr)[-800:]}")
            except subprocess.TimeoutExpired:
                failures.append("warm MRI preview serve smoke timed out")
            except OSError as exc:
                failures.append(f"warm MRI preview serve smoke could not start: {exc}")
    else:
        failures.append("translated renderer command was not available for warm preview smoke")
    report = {
        "passed": not failures,
        "fixture_is_scientific_data": False,
        "failures": failures,
        "first_cache_miss": "cache            miss" in combined_first,
        "second_cache_hit": "cache            hit" in combined_second,
        "first_run_built_renderer_product_pair": first_built_product_pair,
        "first_run_reused_renderer_product_pair": first_reused_product_pair,
        "second_run_reused_renderer_product_pair": "status           skipped (--no-build)" in combined_second,
        "derived_data": str(derived_data),
        "cached_atlas": str(atlases[0]) if atlases else None,
        "warm_serve_ready": serve_ready,
        "warm_serve_frame": serve_frame,
    }
    report_path = OUT / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
