#!/usr/bin/env python3
"""Gates H0-H5 of docs/realism/hdr_pq_output_v1.md (section 5).

Renders the W13 hero frame three times (8-bit, 16-bit SDR, 16-bit HDR PQ)
and compares them. Environment: BH_BIN, BH_MRI_V2_LIBRARY. Optional
BH_REF_BIN (a renderer before the HDR change) for H0b; without it H0b is
skipped. OUT defaults to a new directory under ~/bh_toolchain/hdr_gates.

Thresholds are frozen in the contract; this script only applies them.
"""
from __future__ import annotations

import datetime
import json
import os
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
SCENE = "scenes/w13_hero_1080p.json"
REF_WHITE, PEAK = 203.0, 1000.0

# Frozen thresholds (contract section 5).
H2_BAND = (0.005, 0.4)
H2_P1_MIN, H2_P99_MAX = 0.999, 1.001
H3_ABOVE, H3_P01_MIN = 0.5, 0.999
H4_MIN_GAIN_OVER_SDR_MAX = 1.5
H5_ABOVE, H5_XY_P99_MAX = 0.1, 0.001

LUMA = np.array([0.2126, 0.7152, 0.0722])
M709_TO_2020 = np.array([[0.6274040, 0.3292820, 0.0433136],
                         [0.0690970, 0.9195400, 0.0113612],
                         [0.0163916, 0.0880132, 0.8955950]])


def render(binp: str, out: Path, name: str, extra: list[str]) -> Path:
    png = out / f"{name}.png"
    cmd = [binp, "--scene", SCENE, "--downsample", "1", "--tile-size", "64", *extra,
           "--output", str(out / f"{name}.bin"), "--image-out", str(png)]
    with open(out / f"{name}.log", "w") as log:
        rc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=REPO,
                            env=dict(os.environ, BH_PROJECT_ROOT=str(REPO))).returncode
    (out / f"{name}.bin").unlink(missing_ok=True)
    if rc != 0 or not png.exists():
        raise SystemExit(f"render {name} failed (rc={rc}); see {out / (name + '.log')}")
    return png


def read_png(path: Path) -> tuple[np.ndarray, int, list[int] | None]:
    """Return (rgb as float in [0, 1], bit depth, cICP bytes or None)."""
    d = path.read_bytes()
    i, idat, cicp, w, h, bd, ct = 8, b"", None, 0, 0, 0, 0
    while i < len(d):
        n = struct.unpack(">I", d[i:i + 4])[0]
        t, c = d[i + 4:i + 8], d[i + 8:i + 8 + n]
        i += 12 + n
        if t == b"IHDR":
            w, h, bd, ct = struct.unpack(">IIBB", c[:10])
        elif t == b"cICP":
            cicp = list(c)
        elif t == b"IDAT":
            idat += c
    if ct != 2:
        raise SystemExit(f"{path}: expected RGB PNG, colour type {ct}")
    bpp = 3 * bd // 8
    raw = np.frombuffer(zlib.decompress(idat), dtype=np.uint8).reshape(h, 1 + w * bpp)
    if np.any(raw[:, 0] != 0):
        raise SystemExit(f"{path}: only filter-0 rows are supported by this checker")
    px = raw[:, 1:].copy()
    if bd == 16:
        a = px.view(">u2").reshape(h, w, 3).astype(np.float64) / 65535.0
    else:
        a = px.reshape(h, w, 3).astype(np.float64) / 255.0
    return a, bd, cicp


def pq_to_rec709_nits(v: np.ndarray) -> np.ndarray:
    m1, m2, c1, c2, c3 = 0.1593017578125, 78.84375, 0.8359375, 18.8515625, 18.6875
    e = np.power(v, 1.0 / m2)
    y2020 = np.power(np.maximum(e - c1, 0.0) / (c2 - c3 * e), 1.0 / m1) * 10000.0
    return y2020 @ np.linalg.inv(M709_TO_2020).T


def xy(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    X = rgb @ np.array([0.4124, 0.3576, 0.1805])
    Y = rgb @ LUMA
    Z = rgb @ np.array([0.0193, 0.1192, 0.9505])
    s = X + Y + Z + 1e-12
    return X / s, Y / s


def main() -> int:
    for k in ("BH_BIN", "BH_MRI_V2_LIBRARY"):
        if not os.environ.get(k):
            print(f"HDR GATES: SKIP ({k} not set)")
            return 0
    out = Path(os.environ.get("OUT") or Path.home() / "bh_toolchain" / "hdr_gates" /
               datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)
    binp = os.environ["BH_BIN"]

    p8 = render(binp, out, "sdr8", [])
    p16 = render(binp, out, "sdr16", ["--image-bit-depth", "16"])
    phdr = render(binp, out, "hdr16", ["--image-bit-depth", "16", "--hdr-output", "pq"])

    g: dict[str, dict] = {}
    a8, _, _ = read_png(p8)
    a16, _, _ = read_png(p16)
    q8 = np.floor(a16 * 65535.0 / 257.0 + 0.5)
    g["H0a-16bit-reduces-to-8bit"] = {"result": "PASS" if np.array_equal(q8, np.round(a8 * 255.0)) else "FAIL",
                                       "max_abs": float(np.abs(q8 - np.round(a8 * 255.0)).max())}
    ref = os.environ.get("BH_REF_BIN")
    if ref:
        pr = render(ref, out, "ref8", [])
        same = pr.read_bytes() == p8.read_bytes()
        g["H0b-8bit-unchanged"] = {"result": "PASS" if same else "FAIL"}
    else:
        g["H0b-8bit-unchanged"] = {"result": "SKIP", "reason": "BH_REF_BIN not set"}

    ah, bd, cicp = read_png(phdr)
    g["H1-container"] = {"result": "PASS" if (bd == 16 and cicp == [9, 16, 0, 1]) else "FAIL",
                         "bit_depth": bd, "cicp": cicp}

    sdr_nits = np.power(a16, 2.2) * REF_WHITE
    hdr_nits = pq_to_rec709_nits(ah)
    ls, lh = sdr_nits @ LUMA, hdr_nits @ LUMA

    band = (ls > H2_BAND[0] * REF_WHITE) & (ls < H2_BAND[1] * REF_WHITE)
    r = lh[band] / ls[band]
    p1, p99 = np.percentile(r, [1, 99])
    g["H2-below-knee-equals-sdr"] = {"result": "PASS" if (p1 >= H2_P1_MIN and p99 <= H2_P99_MAX) else "FAIL",
                                      "p1": float(p1), "median": float(np.median(r)), "p99": float(p99),
                                      "pixels": int(band.sum())}

    above = ls > H3_ABOVE * REF_WHITE
    ra = lh[above] / ls[above]
    p01 = float(np.percentile(ra, 0.1))
    g["H3-no-darkening"] = {"result": "PASS" if p01 >= H3_P01_MIN else "FAIL", "p0.1": p01,
                            "median": float(np.median(ra)), "pixels": int(above.sum())}

    hmax, smax = float(lh.max()), float(ls.max())
    ok4 = hmax <= PEAK * (1 + 1e-3) and hmax >= H4_MIN_GAIN_OVER_SDR_MAX * smax
    g["H4-highlight-extension"] = {"result": "PASS" if ok4 else "FAIL", "hdr_max_nits": hmax,
                                   "sdr_max_nits": smax, "frac_over_ref_white": float((lh > REF_WHITE).mean())}

    k = ls > H5_ABOVE * REF_WHITE
    hx, hy = xy(hdr_nits[k])
    sx, sy = xy(sdr_nits[k])
    d = np.hypot(hx - sx, hy - sy)
    p99xy = float(np.percentile(d, 99))
    g["H5-chromaticity"] = {"result": "PASS" if p99xy <= H5_XY_P99_MAX else "FAIL",
                            "median": float(np.median(d)), "p99": p99xy}

    all_pass = all(v["result"] in ("PASS", "SKIP") for v in g.values())
    report = {"schema": "hdr-gates-v1", "contract": "docs/realism/hdr_pq_output_v1.md",
              "bin": binp, "out": str(out), "allPass": all_pass, "gates": g}
    (out / "hdr_gates.json").write_text(json.dumps(report, indent=1))
    for name, v in g.items():
        print(name, json.dumps(v))
    print(f"HDR GATES: {'PASS' if all_pass else 'FAIL'} {out}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
