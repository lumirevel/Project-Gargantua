#!/usr/bin/env python3
"""Hero-path golden set: capture and verify (tests/baseline/hero_manifest.json).

Runs the renderer binary directly, so no run_pipeline.sh route default can
change what is rendered. Records SHA-256 of every output (PNG, linear
buffer, sweep frames) plus the trace/compose route lines, and keeps local
golden PNG copies outside the repo for pixel diffs when a hash changes.

  hero_golden.py capture --bin BIN [--golden-dir DIR] [--skip-heavy]
  hero_golden.py verify  --bin BIN [--golden-dir DIR] [--skip-heavy] [--case NAME]

The MRI V2 atlas library comes from $BH_MRI_V2_LIBRARY (or --library); its
SHA-256 must match the manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "tests/baseline/hero_manifest.json"
REPORT = ROOT / "tests/baseline/reports/hero_baseline_report.json"
DEFAULT_GOLDEN = Path.home() / "bh_toolchain/golden_hero"
ROUTE_RE = re.compile(r"^(trace path=.*|compose path=.*|memory plan=[^,]*)$", re.M)
EXPOSURE_RE = re.compile(r"exposure=([0-9.eE+-]+)")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_head() -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def run_case(binary: Path, library: Path, manifest: dict, case: dict, work: Path) -> dict:
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    name = case["name"]
    png = work / f"{name}.png"
    cmd = [str(binary), "--output", str(work / f"{name}.collisions.bin"),
           "--image-out", str(png), *manifest["common_args"],
           "--disk-atlas", str(library), *case["args"]]
    if case.get("linear_out"):
        cmd += ["--hdr-out", str(work / f"{name}.f32")]
    frames_dir = work / "frames"
    if case.get("sweep_frames"):
        cmd += ["--disk-time-sweep-dir", str(frames_dir)]
    env = dict(os.environ, BH_PROJECT_ROOT=str(ROOT))
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
    wall = time.time() - t0
    log = proc.stdout + proc.stderr
    (work / "render.log").write_text(log, encoding="utf-8")
    if proc.returncode != 0:
        tail = "\n".join(log.strip().splitlines()[-5:])
        raise RuntimeError(f"{name}: renderer exit {proc.returncode}\n{tail}")
    (work / f"{name}.collisions.bin").unlink(missing_ok=True)

    outputs: dict[str, str] = {}
    if case.get("sweep_frames"):
        frames = sorted(frames_dir.glob("f*.png"))
        if len(frames) != case["sweep_frames"]:
            raise RuntimeError(f"{name}: expected {case['sweep_frames']} sweep frames, got {len(frames)}")
        for f in frames:
            outputs[f"frames/{f.name}"] = sha256(f)
    else:
        outputs["png"] = sha256(png)
    if case.get("linear_out"):
        lin = work / f"{name}.f32"
        outputs["linear"] = sha256(lin)
    routes = ROUTE_RE.findall(log)
    exposure = EXPOSURE_RE.findall(log)
    return {"outputs": outputs, "routes": routes,
            "exposure": exposure[0] if exposure else None,
            "wall_sec": round(wall, 1)}


def png_max_abs(a: Path, b: Path) -> int | None:
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return None
    x = np.asarray(Image.open(a).convert("RGB"), dtype=np.int16)
    y = np.asarray(Image.open(b).convert("RGB"), dtype=np.int16)
    if x.shape != y.shape:
        return 255
    return int(np.abs(x - y).max())


def keep_golden_pngs(case: dict, work: Path, golden: Path) -> None:
    dst = golden / case["name"]
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    if case.get("sweep_frames"):
        shutil.copytree(work / "frames", dst / "frames",
                        ignore=shutil.ignore_patterns("*.json"))
    else:
        shutil.copy2(work / f"{case['name']}.png", dst / f"{case['name']}.png")


def selected(manifest: dict, args) -> list[dict]:
    cases = manifest["cases"]
    if args.case:
        cases = [c for c in cases if c["name"] == args.case]
        if not cases:
            sys.exit(f"no case named {args.case}")
    elif args.skip_heavy:
        cases = [c for c in cases if not c.get("heavy")]
    return cases


def check_library(manifest: dict, library: Path, capture: bool) -> str:
    if not library.is_file():
        sys.exit(f"MRI V2 library not found: {library} (set ${manifest['library']['env']})")
    digest = sha256(library)
    pinned = manifest["library"]["sha256"]
    if not capture and pinned != digest:
        sys.exit(f"library SHA-256 {digest[:16]} != pinned {pinned[:16]}; wrong data, not a renderer change")
    return digest


def capture(args, manifest: dict) -> None:
    library = Path(args.library)
    digest = check_library(manifest, library, capture=True)
    golden = Path(args.golden_dir)
    report = json.loads(REPORT.read_text()) if REPORT.exists() else {"cases": {}}
    report.update({"version": 1, "captured_at_commit": git_head(),
                   "library_sha256": digest, "binary": str(args.bin)})
    failed: list[str] = []
    for case in selected(manifest, args):
        print(f"[capture] {case['name']} ...", flush=True)
        work = Path(args.work_dir) / case["name"]
        try:
            res = run_case(Path(args.bin), library, manifest, case, work)
        except RuntimeError as err:
            print(f"[capture] {case['name']}: FAILED, not recorded\n{err}", flush=True)
            failed.append(case["name"])
            continue
        keep_golden_pngs(case, work, golden)
        report["cases"][case["name"]] = res
        print(f"[capture] {case['name']}: {res['wall_sec']} s, routes={res['routes']}", flush=True)
        shutil.rmtree(work)
    if manifest["library"]["sha256"] != digest:
        manifest["library"]["sha256"] = digest
        MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    # Committed file: keep the local home directory out of it.
    text = json.dumps(report, indent=2, sort_keys=True).replace(str(Path.home()), "~")
    REPORT.write_text(text + "\n", encoding="utf-8")
    ok = cross_checks(manifest, report["cases"])
    if failed:
        print(f"[capture] failed cases: {' '.join(failed)}")
    sys.exit(0 if ok and not failed else 1)


def cross_checks(manifest: dict, results: dict) -> bool:
    ok = True
    for case in manifest["cases"]:
        other = case.get("linear_equals")
        if other and case["name"] in results and other in results:
            same = results[case["name"]]["outputs"]["linear"] == results[other]["outputs"]["linear"]
            print(f"[cross] linear {case['name']} == {other}: {'PASS' if same else 'FAIL'}")
            ok &= same
    return ok


def verify(args, manifest: dict) -> None:
    library = Path(args.library)
    check_library(manifest, library, capture=False)
    report = json.loads(REPORT.read_text())
    golden = Path(args.golden_dir)
    all_ok = True
    results = {}
    for case in selected(manifest, args):
        name = case["name"]
        ref = report["cases"].get(name)
        if ref is None:
            print(f"[verify] {name}: no baseline captured, SKIP")
            continue
        work = Path(args.work_dir) / name
        res = run_case(Path(args.bin), library, manifest, case, work)
        results[name] = res
        lines = []
        case_ok = True
        for key, want in ref["outputs"].items():
            got = res["outputs"].get(key)
            if got == want:
                continue
            if key == "linear":
                lines.append(f"  linear: hash changed (must be byte-identical) FAIL")
                case_ok = False
                continue
            rel = f"{name}.png" if key == "png" else key
            diff = png_max_abs(golden / name / rel, work / rel)
            passed = diff is not None and diff <= 2
            lines.append(f"  {key}: hash changed, max_abs_diff={diff} {'PASS' if passed else 'FAIL'}")
            case_ok &= passed
        if route_key(res["routes"]) != route_key(ref["routes"]):
            lines.append(f"  route changed: {ref['routes']} -> {res['routes']} FAIL")
            case_ok = False
        print(f"[verify] {name}: {'PASS' if case_ok else 'FAIL'} ({res['wall_sec']} s)")
        for line in lines:
            print(line)
        all_ok &= case_ok
        if case_ok:
            shutil.rmtree(work)
    all_ok &= cross_checks(manifest, {**report["cases"], **results})
    print("HERO GOLDEN:", "PASS" if all_ok else "FAIL")
    sys.exit(0 if all_ok else 1)


def route_key(routes: list) -> list:
    # Route lines name the per-run intermediate file; the work dir is not
    # part of the route.
    return [re.sub(r"\([~/][^)]*\)", "(<work>)", r) for r in routes]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["capture", "verify"])
    ap.add_argument("--bin", required=True, help="renderer binary (Release build)")
    ap.add_argument("--library", default=os.environ.get("BH_MRI_V2_LIBRARY", ""))
    ap.add_argument("--golden-dir", default=str(DEFAULT_GOLDEN))
    ap.add_argument("--work-dir", default=str(Path.home() / "bh_toolchain/golden_hero_runs"))
    ap.add_argument("--skip-heavy", action="store_true", help="skip the two 4K cases")
    ap.add_argument("--case", default="")
    args = ap.parse_args()
    manifest = json.loads(MANIFEST.read_text())
    (capture if args.mode == "capture" else verify)(args, manifest)


if __name__ == "__main__":
    main()
