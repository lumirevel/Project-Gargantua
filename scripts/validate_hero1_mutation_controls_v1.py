#!/usr/bin/env python3
"""H-P5 on a HERO-1 case report: the frozen mutation controls, case-bound.

`validate_nt_mutation_controls_v1.py` scores its collision-primitive
spectrum lane with `bench.radiometry_for_arrays`, which reads the frozen
benchmark's scene globals (FOV, observer distance, mass, energy edges).
On a HERO-1 case report those globals must be the case's, exactly as
`benchmark_hero1_case_gyoto_sim5.py` installs them for H-P3.  This wrapper
loads the frozen H-P5 script unchanged, rebinds only the case globals from
the case manifest on the benchmark module it imported, and runs its main().
No threshold, gate or control is changed.

Usage: same arguments as validate_nt_mutation_controls_v1.py, plus
    --case-manifest docs/realism/hero1_case_manifest_v4.json
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    argv = sys.argv[1:]
    if "--case-manifest" not in argv:
        raise SystemExit("--case-manifest is required")
    i = argv.index("--case-manifest")
    manifest_path = Path(argv[i + 1])
    del argv[i : i + 2]
    hero = load("hero1_case", ROOT / "scripts/benchmark_hero1_case_gyoto_sim5.py")
    hp5 = load("hp5_mutation", ROOT / "scripts/validate_nt_mutation_controls_v1.py")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    values = hero.case_globals(manifest, hp5.bench)
    for name in hero.CASE_GLOBAL_NAMES:
        if not hasattr(hp5.bench, name):
            raise RuntimeError(f"benchmark has no global {name}")
        setattr(hp5.bench, name, values[name])
    sys.argv = [sys.argv[0], *argv]
    return int(hp5.main())


if __name__ == "__main__":
    sys.exit(main())
