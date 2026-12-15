#!/usr/bin/env python3
"""Snapshot the binary argv run_pipeline.sh builds for each source model.

Uses the BH_PRINT_CMD hook (prints the translated command, renders
nothing). Two snapshots from two checkouts must be identical when a
pipeline refactor claims to change no render.

  pipeline_argv_snapshot.py --repo ROOT --out snapshot.json
  pipeline_argv_snapshot.py --compare a.json b.json
  pipeline_argv_snapshot.py --repo ROOT --check tests/baseline/pipeline_argv_v1.json

Needs a current renderer build in BH_DERIVED_DATA_PATH (run_pipeline.sh
--no-build refuses a stale product pair).
"""
import argparse, json, os, re, subprocess, sys, tempfile
from pathlib import Path

SOURCE_MODELS = [
    "canonical-visible-disk-v1", "slim-disk-visible-v1", "volumetric-visible-disk-v1",
    "cinematic-physical-disk-v1", "physics-constrained-cinematic-disk-v1",
    "grmhd-surrogate-disk-v1", "mri-shearing-box-disk-v1", "thin-disk-visible-reference",
    "mri-eddy-thin-disk-v1", "mri-eddy-volume-v1", "static-transfer-reference-v1",
    "grmhd-hot-flow-diagnostic", "grmhd-plasma-fluctuation-candidate",
    "grmhd-visible-disk-skin-candidate", "thin-luminous-layer-candidate",
    "grmhd-temperature-flow-diagnostic",
]
# thin-visible, plausible-disk-v1, experience, dngr-thin, dngr-flow,
# grmhd-eye-flow and grmhd-photosphere-atlas were retired (retirement_v1.md).
EXPERIMENTAL_REGIMES = ["grmhd-photosphere", "dngr-volume"]
VARIANTS = {
    "default": [],
    "hq": ["--quality", "hq"],
    "override": ["--fcol", "1.0", "--look", "agx", "--disk-turbulence", "0.5"],
}


def normalize(arg: str) -> str:
    # mktemp names differ on every run
    arg = re.sub(r"/tmp/blackhole_discard\.\w+", "<DISCARD>", arg)
    # physics-artifact cache keys hash the helper script's absolute path and
    # mtime, so they differ per checkout for byte-identical artifacts
    arg = re.sub(r"(physics-artifacts-v1/[a-z_]+?_)[0-9a-f]{64}", r"\1<KEY>", arg)
    return arg.replace(str(Path.home()), "<HOME>")


def run(repo: Path, args: list[str], tmp: Path) -> dict:
    out = tmp / "cmd.txt"
    out.unlink(missing_ok=True)
    env = dict(os.environ, BH_PRINT_CMD=str(out))
    # The pipeline's helper scripts need numpy (dngr-volume prepares a cached
    # photosphere artifact). Without a pinned interpreter the outcome depended
    # on whether that cache already existed, which made the gate flaky.
    env.setdefault("BH_PYTHON", sys.executable)
    cmd = [str(repo / "Blackhole/run_pipeline.sh"), "--no-build", "--width", "64", "--height", "64",
           "--output", str(tmp / "o.png"), *args]
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=repo)
    argv = out.read_text().splitlines() if out.exists() else None
    if argv:
        argv = [normalize(a.replace(str(tmp), "<TMP>").replace(str(repo), "<REPO>")) for a in argv[1:]]
    tail = (p.stderr.strip().splitlines() or [""])[-1][:200]
    return {"rc": p.returncode, "argv": argv, "stderr_tail": tail.replace(str(repo), "<REPO>")}


def snapshot(repo: Path) -> dict:
    res = {}
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        for m in SOURCE_MODELS:
            for v, extra in VARIANTS.items():
                res[f"source-model {m} [{v}]"] = run(repo, ["--source-model", m, *extra], tmp)
        for r in EXPERIMENTAL_REGIMES:
            for v, extra in VARIANTS.items():
                res[f"science-regime {r} [{v}]"] = run(repo, ["--science-regime", r, "--experimental", *extra], tmp)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo")
    ap.add_argument("--out")
    ap.add_argument("--compare", nargs=2)
    ap.add_argument("--check", help="baseline snapshot; exit 1 on any difference")
    a = ap.parse_args()
    if a.compare:
        x, y = (json.loads(normalize(open(f).read())) for f in a.compare)
        diff = [k for k in sorted(set(x) | set(y)) if x.get(k) != y.get(k)]
        for k in diff:
            print("DIFF", k)
            print("  a:", x.get(k)); print("  b:", y.get(k))
        print(f"{len(x)} cases, {len(diff)} differ")
        sys.exit(1 if diff else 0)
    s = snapshot(Path(a.repo).resolve())
    if a.check:
        base = json.loads(normalize(open(a.check).read()))
        cur = json.loads(normalize(json.dumps(s)))
        diff = [k for k in sorted(set(base) | set(cur)) if base.get(k) != cur.get(k)]
        for k in diff:
            print("DIFF", k)
        print(f"{len(cur)} cases, {len(diff)} differ from {a.check}")
        print("PIPELINE ARGV:", "FAIL" if diff else "PASS")
        sys.exit(1 if diff else 0)
    json.dump(s, open(a.out, "w"), indent=1)
    ok = sum(1 for v in s.values() if v["argv"])
    print(f"{len(s)} cases, {ok} with argv")


if __name__ == "__main__":
    main()
