#!/usr/bin/env python3
"""Check the ordered trace module inventory and optional pre-refactor parity."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from metal_trace_source import read_source, trace_fragments

ROOT = Path(__file__).resolve().parents[1]
METAL = ROOT / "Blackhole/Metal"
WRAPPER = METAL / "volume_rt.metal"
MANIFEST = ROOT / "scripts/renderer_product_pair_inputs.xcfilelist"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-ref", help="Reference with the same monolithic shader")
    args = parser.parse_args()

    ordered = trace_fragments(WRAPPER)
    actual = {
        path
        for directory in ("Trace", "Validation")
        for path in (METAL / directory).rglob("*.metalh")
    }
    if len(set(ordered)) != len(ordered) or set(ordered) != actual:
        raise SystemExit("Trace files must appear exactly once in volume_rt.metal")
    if any(not path.is_file() or path.is_symlink() for path in ordered):
        raise SystemExit("Trace fragments must be regular files")
    if any(trace_fragments(path) for path in ordered):
        raise SystemExit("Trace fragments must be included directly by volume_rt.metal")

    entries = MANIFEST.read_text(encoding="utf-8").splitlines()
    expected = {f"$(SRCROOT)/{path.relative_to(ROOT)}" for path in ordered}
    if entries != sorted(set(entries)) or not expected.issubset(entries):
        raise SystemExit("Renderer product-pair source list must include every trace fragment")

    if args.baseline_ref:
        old = subprocess.check_output(
            ["git", "show", f"{args.baseline_ref}:Blackhole/Metal/volume_rt.metal"],
            cwd=ROOT,
        )
        if read_source(WRAPPER).encode("utf-8") != old:
            raise SystemExit("Expanded trace differs from monolithic reference")
        print(f"Exact source reconstruction matches {args.baseline_ref}")

    print(f"Trace module inventory passed ({len(ordered)} files)")


if __name__ == "__main__":
    main()
