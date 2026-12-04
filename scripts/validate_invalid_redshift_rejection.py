#!/usr/bin/env python3
"""Gate against repairing invalid Kerr redshift by changing the physical emitter."""
from __future__ import annotations

from metal_trace_source import read_source

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "Blackhole/Metal/disk_models.metal",
    ROOT / "Blackhole/Metal/volume_rt.metal",
    ROOT / "Blackhole/Metal/VolumeTransport/legacy.metal",
]
OUT = Path("/private/tmp/bh_invalid_redshift_rejection.json")


def main() -> None:
    failures: list[str] = []
    combined = "\n".join(read_source(path) for path in FILES)
    disk_models = FILES[0].read_text(encoding="utf-8")
    schwarzschild_direct = disk_models.split("disk_schwarzschild_direct_gfactor", 1)[1].split(
        "// Invariant Kerr redshift factor", 1
    )[0]
    forbidden = {
        "radial term dropped inside g-factor": r"eEmit\s*=\s*uTime\s*\*\s*max\(1\.0\s*-\s*omega\s*\*\s*LzConst",
        "failed g-factor retried after zeroing radial flow": r"disk_kerr_flow_gfactor[^}]{0,500}drdt\s*=\s*0\.0[^}]{0,500}disk_kerr_flow_gfactor",
        "GRMHD invalid g replaced with unity": r"if\s*\(\s*!isfinite\(g\)\s*\)\s*g\s*=\s*1\.0",
    }
    for label, pattern in forbidden.items():
        if re.search(pattern, combined, flags=re.DOTALL):
            failures.append(label)
    if "return 1.0" in schwarzschild_direct:
        failures.append("Schwarzschild invalid contraction replaced with g=1")
    required = [
        "return false;",
        "if (!isfinite(g)) continue;",
        "Invalid k.u is a rejected physical sample",
        "thread float& gOut",
        "Invalid transfer state is rejected",
    ]
    for token in required:
        if token not in combined:
            failures.append(f"missing rejection evidence: {token}")
    report = {
        "passed": not failures,
        "policy": "invalid k.u rejects the sample; it must not alter drdt/omega or substitute g=1",
        "failures": failures,
        "files": [str(path) for path in FILES],
    }
    OUT.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={OUT}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
