#!/usr/bin/env python3
"""Gates F0-F6 of docs/realism/sky_catalog_fullframe_v1.md (section 5).

Renders the W13 hero frame with the catalog skies on the full-frame GPU
compose (default route, disk-time sweep, warm --serve) and compares them
with the hdr32 file-intermediate compose, the route the catalog was
validated on (docs/realism/sky_absolute_radiance_v1.md).

Environment: BH_BIN, BH_MRI_V2_LIBRARY, BH_SKY_CATALOG. Optional BH_REF_BIN
(a renderer from before this change) for F0; without it F0 is skipped.
OUT defaults to a new directory under ~/bh_toolchain/sky_fullframe_gates.

Thresholds are frozen in the contract; this script only applies them.
"""
from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
SCENE = "scenes/w13_hero_1080p.json"
W, H = 960, 540
CAM = "26 0 1.135 50.2 -18"
FIXED_EXPOSURE = "5.383024248573065e-09"   # the W13 hero video exposure
SWEEP = "37:37.1189:0.0475758"              # 3 frames at W13 real time, 30 fps

# Frozen thresholds (contract section 5): 8-bit code values.
ROUTE_MAX_DIFF = 0        # F1, F2, F3, F5: identical to the hdr32 route
SKY_STABLE_MAX_DIFF = 0   # F4: disk-free sky pixels identical across frames


def env(name: str) -> str:
    v = os.environ.get(name, "")
    if not v:
        raise SystemExit(f"{name} is not set")
    return v


def run(binp: str, out: Path, name: str, extra: list[str], stdin: str | None = None) -> Path:
    png = out / f"{name}.png"
    cmd = [binp, "--scene", SCENE, "--width", str(W), "--height", str(H), "--downsample", "1",
           *extra, "--output", str(out / f"{name}.bin"), "--image-out", str(png)]
    with open(out / f"{name}.log", "w") as log:
        rc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=REPO, input=stdin,
                            text=True, env=dict(os.environ, BH_PROJECT_ROOT=str(REPO))).returncode
    (out / f"{name}.bin").unlink(missing_ok=True)
    if rc != 0:
        raise SystemExit(f"render {name} failed (rc={rc}); see {out / (name + '.log')}")
    return png


def img(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGB")).astype(np.int32)


def maxdiff(a: Path, b: Path) -> int:
    return int(np.abs(img(a) - img(b)).max())


def route_path(log: Path) -> str:
    for line in log.read_text(errors="replace").splitlines():
        if "trace path=" in line:
            return line.split("trace path=", 1)[1].split(",")[0].strip()
    return "?"


def main() -> int:
    binp = env("BH_BIN")
    env("BH_MRI_V2_LIBRARY")
    cat = env("BH_SKY_CATALOG")
    out = Path(os.environ.get("OUT") or Path.home() / "bh_toolchain" / "sky_fullframe_gates" /
               datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)
    disp = ["--background", "stars", "--sky-catalog", cat]
    absolute = ["--background", "sky-absolute", "--sky-catalog", cat]
    l32 = ["--linear32-intermediate"]
    g: dict[str, dict] = {}

    # F0: renders without a catalog are unchanged.
    ref = os.environ.get("BH_REF_BIN", "")
    off = run(binp, out, "off", ["--background", "off"])
    if ref:
        off_ref = run(ref, out, "off_ref", ["--background", "off"])
        d = maxdiff(off, off_ref)
        g["F0-no-catalog-unchanged"] = {"result": "PASS" if d == 0 else "FAIL", "maxdiff": d,
                                        "route": route_path(out / "off.log")}
    else:
        g["F0-no-catalog-unchanged"] = {"result": "SKIP", "why": "BH_REF_BIN not set"}

    # F1 / F2: default route vs hdr32, display-gain and absolute catalog sky.
    for key, name, flags in (("F1-display-gain-route", "disp", disp),
                             ("F2-absolute-route", "abs", absolute)):
        a = run(binp, out, f"{name}_ff", flags)
        b = run(binp, out, f"{name}_l32", flags + l32)
        d = maxdiff(a, b)
        g[key] = {"result": "PASS" if d <= ROUTE_MAX_DIFF else "FAIL", "maxdiff": d,
                  "route": route_path(out / f"{name}_ff.log"),
                  "reference_route": route_path(out / f"{name}_l32.log")}

    # F6 (amendment A): the procedural starfield, no catalog.
    a = run(binp, out, "proc_ff", ["--background", "stars"])
    b = run(binp, out, "proc_l32", ["--background", "stars"] + l32)
    d = maxdiff(a, b)
    g["F6-procedural-stars-route"] = {"result": "PASS" if d <= ROUTE_MAX_DIFF else "FAIL", "maxdiff": d,
                                      "route": route_path(out / "proc_ff.log")}

    # F3 / F4: disk-time sweep (the video route) at the hero video exposure.
    fixed = ["--exposure-mode", "fixed", "--exposure", FIXED_EXPOSURE]
    sweep_dir, off_dir = out / "sweep", out / "sweep_off"
    run(binp, out, "sweep", disp + fixed + ["--trace-hdr-direct", "off", "--disk-time-sweep", SWEEP,
                                            "--disk-time-sweep-dir", str(sweep_dir)])
    run(binp, out, "sweep_off", ["--background", "off"] + fixed +
        ["--trace-hdr-direct", "off", "--disk-time-sweep", SWEEP, "--disk-time-sweep-dir", str(off_dir)])
    still = run(binp, out, "still_t0", disp + fixed + l32)
    frames = sorted(sweep_dir.glob("f*.png"))
    frames = [f for f in frames if f.suffix == ".png" and f.name.count(".") == 1]
    offs = sorted(f for f in off_dir.glob("f*.png") if f.name.count(".") == 1)
    if len(frames) < 3 or len(offs) != len(frames):
        raise SystemExit(f"sweep wrote {len(frames)} / {len(offs)} frames; see {out}")
    d3 = maxdiff(frames[0], still)
    g["F3-sweep-frame0-route"] = {"result": "PASS" if d3 <= ROUTE_MAX_DIFF else "FAIL", "maxdiff": d3,
                                  "frames": len(frames)}
    disk_free = np.all([img(f).max(-1) == 0 for f in offs], axis=0)
    a0 = img(frames[0])
    d4 = max(int(np.abs(img(f) - a0)[disk_free].max()) for f in frames)
    g["F4-sweep-sky-stable"] = {"result": "PASS" if d4 <= SKY_STABLE_MAX_DIFF else "FAIL", "maxdiff": d4,
                                "disk_free_pixels": int(disk_free.sum()),
                                "star_pixels_frame0": int((a0[disk_free].max(-1) > 20).sum())}

    # F5: the warm --serve preview draws the same frame as a one-shot render.
    serve_png = out / "serve.png"
    proc = subprocess.Popen([binp, "--scene", SCENE, *disp, "--width", str(W), "--height", str(H),
                             "--downsample", "1", "--output", str(out / "serve.bin"),
                             "--image-out", str(serve_png), "--serve"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, cwd=REPO, env=dict(os.environ, BH_PROJECT_ROOT=str(REPO)))
    lines: list[str] = []
    assert proc.stdin and proc.stdout
    proc.stdin.write(f"{CAM} {W} {H} 1\n")
    proc.stdin.flush()
    t0 = time.time()
    ok = False
    for line in proc.stdout:
        lines.append(line)
        if line.startswith("SERVE_FRAME"):
            ok = True
            break
        if line.startswith("SERVE_ERROR") or time.time() - t0 > 300:
            break
    proc.stdin.write("quit\n")
    proc.stdin.flush()
    try:
        proc.wait(timeout=60)
    except subprocess.TimeoutExpired:
        proc.kill()
    (out / "serve.log").write_text("".join(lines))
    (out / "serve.bin").unlink(missing_ok=True)
    if ok and serve_png.exists():
        d5 = maxdiff(serve_png, out / "disp_ff.png")
        g["F5-serve-preview"] = {"result": "PASS" if d5 <= ROUTE_MAX_DIFF else "FAIL", "maxdiff": d5}
    else:
        g["F5-serve-preview"] = {"result": "FAIL", "why": "no SERVE_FRAME; see serve.log"}

    all_pass = all(v["result"] in ("PASS", "SKIP") for v in g.values())
    report = {"schema": "sky-fullframe-gates-v1", "contract": "docs/realism/sky_catalog_fullframe_v1.md",
              "bin": binp, "catalog": cat, "out": str(out), "gates": g,
              "result": "PASS" if all_pass else "FAIL"}
    (out / "sky_fullframe_gates.json").write_text(json.dumps(report, indent=1))
    for name, v in g.items():
        print(name, json.dumps(v))
    print(f"SKY FULLFRAME GATES: {'PASS' if all_pass else 'FAIL'} {out}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
