#!/usr/bin/env python3
"""Star-flux measurement for the absolute-radiance sky (backgroundMode 2).

Reads one render made with --look none --presentation-mode scientific and a
fixed exposure: the PNG (display = (Y*E)^(1/2.2), clamp 1) and the --hdr-out
linear frame (deferred-sky texels carry the traced escape direction and
w = -(3 + g), g = E_obs/E_inf). For each isolated, unclipped star blob it
compares the measured Y-weighted irradiance sum(Y) * Omega_pix with the
catalog prediction

    K * 10^(-0.4 V) * mu * Y_bb(gT) / Y_bb(T),   K = 2.54e-6 lx / 683 lm/W,

where mu is the lensing magnification measured from the direction field and
T the catalog temperature. Contract: docs/realism/sky_absolute_radiance_v1.md.

    measure_star_flux.py PNG F32 CATALOG.bin EXPOSURE FOV_DEG
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import build_sky_star_catalog_v1 as cat  # noqa: E402

K = 2.54e-6 / 683.002
_LAM_NM, _CMF = cat.load_cmf()


def bb_y(T: float) -> float:
    lam = _LAM_NM * 1e-9
    x = cat.PLANCK * cat.LIGHT / (lam * cat.BOLTZMANN * T)
    b = (2.0 * cat.PLANCK * cat.LIGHT ** 2 / lam ** 5) / np.expm1(x)
    return float(b @ _CMF[:, 1])


def load_catalog(cat_bin: str):
    blob = open(cat_bin, "rb").read()
    _, _, nstar, *_ = struct.unpack("<8sIIIIIIf", blob[:36])
    off = json.load(open(cat_bin[:-4] + ".json"))["layout"]["offsets"]
    sdf = np.frombuffer(blob, dtype="<f4", count=nstar * 4, offset=off["starDirFlux"]).reshape(nstar, 4)
    temp = np.frombuffer(blob, dtype="<f4", count=nstar * 4, offset=off["starColor"]).reshape(nstar, 4)[:, 3]
    return sdf[:, :3].astype(np.float64), sdf[:, 3].astype(np.float64), temp.astype(np.float64)


def measure(png: str, f32: str, cat_bin: str, exposure: float, fov_deg: float, catalog=None) -> dict:
    img = np.asarray(Image.open(png).convert("RGB"), dtype=np.float64) / 255.0
    H, W, _ = img.shape
    Y = (img ** 2.2 / exposure) @ np.array([0.2126, 0.7152, 0.0722])
    clipped = img.max(axis=2) >= 0.995
    raw = np.fromfile(f32, dtype="<f4")
    assert raw.size == W * H * 4, (raw.size, W, H)
    buf = raw.reshape(H, W, 4)[::-1]  # hdr-out rows are bottom-up
    sky = buf[..., 3] <= -2.5
    d = buf[..., :3].astype(np.float64)
    d /= np.maximum(np.linalg.norm(d, axis=2, keepdims=True), 1e-30)
    wv = buf[..., 3].astype(np.float64)
    gmap = np.where(wv < -3.0, -wv - 3.0, 0.0)
    gsky = gmap[sky]
    rec = gsky[gsky > 0]
    gstats = dict(sky_pixels=int(sky.sum()), recorded=float(np.mean(gsky > 0)) if gsky.size else 0.0,
                  median=float(np.median(rec)) if rec.size else 0.0,
                  min=float(rec.min()) if rec.size else 0.0, max=float(rec.max()) if rec.size else 0.0)

    pix = np.radians(fov_deg / W)
    omega = pix * pix
    sdir, sflux, stemp = catalog if catalog is not None else load_catalog(cat_bin)
    R = 3
    rows = []
    peakY = np.where(sky, Y, 0.0)
    for y, x in np.argwhere((Y > 0) & sky & ~clipped):
        if y < R + 1 or x < R + 1 or y >= H - R - 1 or x >= W - R - 1:
            continue
        if peakY[y, x] < peakY[y - 2:y + 3, x - 2:x + 3].max() or img[y, x].max() < 0.15:
            continue
        box = (slice(y - R, y + R + 1), slice(x - R, x + R + 1))
        if not sky[box].all() or clipped[box].any():
            continue
        dx = (d[y, x + 1] - d[y, x - 1]) / 2.0
        dy = (d[y + 1, x] - d[y - 1, x]) / 2.0
        omega_sky = np.linalg.norm(np.cross(dx, dy))
        mu = omega / max(omega_sky, 1e-30)
        if not (0.2 < mu < 5.0):
            continue
        cosr = sdir @ d[y, x]
        near = np.argsort(-cosr)[:6]
        sep = np.degrees(np.arccos(np.clip(cosr[near], -1, 1)))
        sky_pix_deg = np.degrees(np.sqrt(omega_sky))
        inside = sep < 4.0 * sky_pix_deg
        if not inside.any():
            continue
        g = gmap[y, x] if gmap[y, x] > 0 else 1.0
        shift = np.array([bb_y(g * t) / bb_y(t) for t in stemp[near][inside]])
        f_in = (sflux[near][inside] * shift).sum()
        f_main = sflux[near[0]] * shift[0]
        meas = Y[box].sum() * omega
        rows.append(dict(x=int(x), y=int(y), V=float(-2.5 * np.log10(sflux[near[0]])), T=float(stemp[near[0]]),
                         g=float(g), shiftY=float(shift[0]), mu=float(mu),
                         sep_px=float(sep[0] / sky_pix_deg), blend=float(1 - f_main / f_in),
                         ratio=float(meas / (K * f_in * mu)), peak=float(img[y, x].max())))
    rows.sort(key=lambda r: r["V"])
    good = [r for r in rows if r["blend"] < 0.05 and r["sep_px"] < 1.5]
    q = np.array([r["ratio"] for r in good])
    summary = dict(width=W, height=H, omega_sr=omega, blobs=len(rows), matched=len(good),
                   median=float(np.median(q)) if q.size else None,
                   p10=float(np.percentile(q, 10)) if q.size else None,
                   p90=float(np.percentile(q, 90)) if q.size else None)
    return dict(summary=summary, g=gstats, stars=good)


def main() -> None:
    png, f32, cat_bin, exposure, fov = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
    r = measure(png, f32, cat_bin, exposure, fov)
    s, g = r["summary"], r["g"]
    print(f"frame {s['width']}x{s['height']}  Omega {s['omega_sr']:.3e} sr  K {K:.4e} W/m^2")
    print(f"observer g on sky pixels: recorded {g['recorded']:.4f}  median {g['median']:.6f}  range {g['min']:.6f}..{g['max']:.6f}")
    print(f"blobs {s['blobs']}  isolated+matched {s['matched']}")
    for x in r["stars"][:15]:
        print("  V=%5.2f T=%5.0f g=%.4f shiftY=%.3f mu=%5.2f sep=%.2fpx peak=%.2f ratio=%.3f"
              % (x["V"], x["T"], x["g"], x["shiftY"], x["mu"], x["sep_px"], x["peak"], x["ratio"]))
    if s["matched"]:
        print(f"ratio median {s['median']:.3f}  p10 {s['p10']:.3f}  p90 {s['p90']:.3f}")
    json.dump(r, open(png + ".flux.json", "w"), indent=1)


if __name__ == "__main__":
    main()
