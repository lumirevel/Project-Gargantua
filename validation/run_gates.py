#!/usr/bin/env python3
"""Run the gates in validation/gates.json.

  run_gates.py --list
  run_gates.py --tier static
  run_gates.py --tier static build formal-data
  run_gates.py --gate hero-golden-quick
  run_gates.py --tier gpu --report /path/report.json

Environment: BH_BIN (renderer), BH_MRI_V2_LIBRARY (MRI atlas library),
BH_DERIVED_DATA_PATH (build dir for run_pipeline.sh --no-build). A gate
whose env or paths are missing is SKIPPED, not passed.

Placeholders in a gate's cmd: {repo}, {bin}, and {mirror:PATH}, a fresh
directory of symlinks to PATH (a recorded formal run) without the gate's
output files, so an evaluator never writes into the record.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REGISTRY = REPO / "validation" / "gates.json"
OUTPUT_NAMES = {"gates.json", "gates_v11.json", "gates_mode4_img.json"}


def mirror(src: Path, scratch: Path) -> Path:
    dst = Path(tempfile.mkdtemp(prefix="mirror_", dir=scratch))
    for root, _dirs, files in os.walk(src):
        rel = Path(root).relative_to(src)
        (dst / rel).mkdir(parents=True, exist_ok=True)
        for f in files:
            if f in OUTPUT_NAMES:
                continue
            os.symlink(Path(root) / f, dst / rel / f)
    return dst


def expand(arg: str, scratch: Path, mirrors: list) -> str:
    arg = arg.replace("{repo}", str(REPO)).replace("{bin}", os.environ.get("BH_BIN", ""))
    if arg.startswith("~/"):
        return os.path.expanduser(arg)
    m = re.fullmatch(r"\{mirror:(.+)\}", arg)
    if m:
        src = Path(os.path.expanduser(m.group(1)))
        d = mirror(src, scratch)
        mirrors.append(d)
        return str(d)
    return arg


def missing(gate: dict) -> list[str]:
    out = [f"env {e}" for e in gate.get("needs_env", []) if not os.environ.get(e)]
    out += [f"path {p}" for p in gate.get("needs_path", []) if not Path(os.path.expanduser(p)).exists()]
    for a in gate["cmd"]:
        m = re.fullmatch(r"\{mirror:(.+)\}", a)
        if m and not Path(os.path.expanduser(m.group(1))).is_dir():
            out.append(f"record {m.group(1)}")
    return out


def run_gate(gate: dict, scratch: Path) -> dict:
    need = missing(gate)
    if need:
        return {"status": "SKIP", "why": ", ".join(need)}
    mirrors: list = []
    cmd = [expand(a, scratch, mirrors) for a in gate["cmd"]]
    if cmd[0] == "python3":
        cmd[0] = sys.executable
    t0 = time.time()
    p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True,
                       env={**os.environ, "BH_REPO": str(REPO)})
    res = {"status": "PASS" if p.returncode == 0 else "FAIL", "rc": p.returncode,
           "sec": round(time.time() - t0, 1),
           "tail": (p.stdout + p.stderr).strip().splitlines()[-3:]}
    ej = gate.get("expect_json")
    if ej and res["status"] == "PASS":
        try:
            val = json.load(open(mirrors[0] / ej["file"]))[ej["key"]]
            if val is not True:
                res.update(status="FAIL", why=f"{ej['file']}:{ej['key']} = {val}")
        except Exception as e:  # missing file or key
            res.update(status="FAIL", why=f"{ej['file']}: {e}")
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tier", nargs="*", default=[])
    ap.add_argument("--gate", nargs="*", default=[])
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--report")
    a = ap.parse_args()
    gates = json.load(open(REGISTRY))["gates"]
    if a.list:
        for g in gates:
            print(f"{g['tier']:12s} {g['id']:34s} {g['contract']}")
        return
    sel = [g for g in gates if g["tier"] in a.tier or g["id"] in a.gate]
    if not sel:
        sys.exit("no gate selected; use --tier or --gate (see --list)")
    scratch = Path(tempfile.mkdtemp(prefix="bh_gates_"))
    results = {}
    for g in sel:
        r = run_gate(g, scratch)
        results[g["id"]] = {**r, "tier": g["tier"], "contract": g["contract"]}
        extra = r.get("why") or (r["tail"][-1] if r.get("tail") else "")
        print(f"{r['status']:4s} {g['id']:34s} {str(r.get('sec', '')):>7s}  {extra}", flush=True)
    if a.report:
        Path(a.report).write_text(json.dumps(results, indent=2) + "\n")
    failed = [k for k, v in results.items() if v["status"] == "FAIL"]
    skipped = [k for k, v in results.items() if v["status"] == "SKIP"]
    print(f"{len(results)} gates: {len(results) - len(failed) - len(skipped)} pass, "
          f"{len(failed)} fail, {len(skipped)} skip (scratch {scratch})")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
