#!/usr/bin/env python3
"""Validate public/topic CLI help boundaries for run_pipeline.sh."""

from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUN_PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-pipeline", default=str(RUN_PIPELINE))
    p.add_argument("--binary", type=Path, default=None,
                   help="optional built renderer for a direct --help execution smoke")
    p.add_argument("--require-direct-binary-help", action="store_true")
    return p.parse_args()


def run_help(run_pipeline: str, *topic: str) -> str:
    cmd = ["bash", run_pipeline, "--help", *topic]
    return subprocess.run(cmd, cwd=str(ROOT), check=True, text=True, capture_output=True).stdout


def assert_contains(label: str, text: str, tokens: list[str]) -> list[str]:
    return [f"{label}: missing {tok}" for tok in tokens if tok not in text]


def assert_not_contains(label: str, text: str, tokens: list[str]) -> list[str]:
    return [f"{label}: should not expose {tok}" for tok in tokens if tok in text]


def main() -> None:
    args = parse_args()
    public = run_help(args.run_pipeline)
    source = run_help(args.run_pipeline, "source-models")
    camera = run_help(args.run_pipeline, "camera")
    grmhd = run_help(args.run_pipeline, "grmhd")
    legacy = run_help(args.run_pipeline, "legacy")
    advanced = run_help(args.run_pipeline, "advanced")

    failures: list[str] = []
    failures += assert_contains("public help", public, [
        "--source-model",
        "--quality",
        "--width",
        "--height",
        "--output",
        "--presentation",
        "--look",
        "--exposure-mode",
        "--camera-f-number",
        "--camera-shutter",
        "--camera-iso",
        "--disk-grmhd-debug",
        "--help legacy",
    ])
    failures += assert_not_contains("public help", public, [
        "--disk-model perlin",
        "--disk-source",
        "--science-regime",
        "perlin-classic",
        "perlin-ec7",
        "dngr-volume",
        "--disk-precision-texture",
        "--disk-volume-hdf5",
    ])
    failures += assert_contains("source-models help", source, [
        "canonical-visible-disk-v1",
        "slim-disk-visible-v1",
        "Parametric slim-inspired surrogate",
        "volumetric-visible-disk-v1",
        "Analytic LTE-gray participating-medium surrogate",
        "cinematic-physical-disk-v1",
        "physics-constrained-cinematic-disk-v1",
        "grmhd-surrogate-disk-v1",
        "mri-shearing-box-disk-v1",
        "thin-disk-visible-reference",
        "static-transfer-reference-v1",
        "grmhd-hot-flow-diagnostic",
        "grmhd-temperature-flow-diagnostic",
        "--disk-model is a low-level",
    ])
    failures += assert_contains("camera help", camera, [
        "--presentation",
        "--look",
        "--exposure-mode",
        "--camera-f-number",
        "--camera-shutter",
        "--camera-iso",
        "--camera-focus-depth",
        "tone_mapped_no_bloom",
    ])
    failures += assert_contains("grmhd help", grmhd, [
        "--disk-mode grmhd",
        "--disk-grmhd-debug optical_depth",
        "--disk-grmhd-debug transfer-saturation",
        "--disk-grmhd-debug emissivity-pre-transfer",
        "--disk-grmhd-debug radiance-post-transfer",
        "--visible-emission-model",
    ])
    failures += assert_contains("legacy help", legacy, [
        "--disk-model flow",
        "--disk-model perlin",
        "--disk-model perlin-classic",
        "--disk-model perlin-ec7",
        "--disk-model noise",
        "--science-regime",
        "dngr-volume",
        "perlin-f552",
        "perlin-legacy",
    ])
    failures += assert_contains("advanced help", advanced, [
        "--disk-precision-texture",
        "--disk-atlas-stack",
        "--disk-volume-hdf5",
        "puffed-thin phenomenological",
        "analysis-oriented composite surrogate",
        "--compose-hdr-in",
        "--collisions-out",
        "--observer-start-proper-seconds <proper seconds>",
        "--observer-shutter-proper-seconds <proper seconds>",
        "--observer-row-delay-proper-seconds <proper seconds>",
        "--observer-worldline-omega <1/M>",
        "--observer-transport-step-m <Delta-tau/M>",
        "--observer-source-timing <fast-light|slow-light>",
        "t_g=GM/c^3",
        "Only --observer-transport-step-m is in Delta-tau/M",
        "remains PASS-SCOPED",
        "warm --serve fail closed",
    ])

    if args.require_direct_binary_help and args.binary is None:
        failures.append("direct binary help: --binary is required")
    if args.binary is not None:
        if not args.binary.is_file() or not os.access(args.binary, os.X_OK):
            failures.append(f"direct binary help: not executable: {args.binary}")
        else:
            direct = subprocess.run(
                [str(args.binary), "--help"], cwd=str(ROOT), check=True,
                text=True, capture_output=True,
            ).stdout
            failures += assert_contains("direct binary help", direct, [
                "--observer-worldline",
                "--observer-start-proper-seconds <proper seconds>",
                "--observer-shutter-proper-seconds <proper seconds>",
                "--observer-row-delay-proper-seconds <proper seconds>",
                "--observer-worldline-omega <1/M>",
                "--observer-transport-step-m <Delta-tau/M>",
                "t_g=GM/c^3",
                "Slow light is admitted only for the stationary Page-Thorne",
                "Worldline v1 rejects --serve.",
            ])

    # Parser acceptance smoke: these commands should stop after help or ABI
    # validation, not render images.
    parser_smoke = [
        ["bash", args.run_pipeline, "--help", "legacy"],
        ["bash", args.run_pipeline, "--help", "source-models"],
        ["bash", args.run_pipeline, "--help", "camera"],
        ["bash", args.run_pipeline, "--help", "grmhd"],
    ]
    for cmd in parser_smoke:
        subprocess.run(cmd, cwd=str(ROOT), check=True, stdout=subprocess.DEVNULL)

    if failures:
        print("\n".join(failures))
        raise SystemExit(1)
    print("cli surface validation passed")


if __name__ == "__main__":
    main()
