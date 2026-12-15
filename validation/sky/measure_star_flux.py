#!/usr/bin/env python3
"""Prototype check for the absolute-radiance sky (backgroundMode 2).

Reads one render made with --look none --presentation-mode scientific and a
fixed exposure: the PNG (display = (Y*E)^(1/2.2), clamp 1) and the --hdr-out
linear frame (deferred-sky pixels carry the traced escape direction). For each
isolated, unclipped star blob it compares the measured Y-weighted irradiance
sum(Y) * Omega_pix with the catalog prediction K * 10^(-0.4 V) * mu, where
K = 2.54e-6 lx / 683 lm/W and mu is the lensing magnification measured from the
direction field.
"""
import json, struct, sys
import numpy as np
from PIL import Image

png, f32, cat_bin, exposure, fov_deg = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
img = np.asarray(Image.open(png).convert("RGB"), dtype=np.float64) / 255.0
H, W, _ = img.shape
lin = img ** 2.2 / exposure
Y = lin @ np.array([0.2126, 0.7152, 0.0722])
clipped = img.max(axis=2) >= 0.995
raw = np.fromfile(f32, dtype="<f4")
assert raw.size == W * H * 4, (raw.size, W, H)
buf = raw.reshape(H, W, 4)[::-1]  # hdr-out rows are bottom-up
sky = buf[..., 3] <= -2.5
d = buf[..., :3].astype(np.float64)
d /= np.maximum(np.linalg.norm(d, axis=2, keepdims=True), 1e-30)

pix = np.radians(fov_deg / W)
omega = pix * pix
K = 2.54e-6 / 683.002

blob = open(cat_bin, "rb").read()
magic, ver, nstar, nface, ncell, hdr, frame, _ = struct.unpack("<8sIIIIIIf", blob[:36])
meta = json.load(open(cat_bin[:-4] + ".json"))
off = meta["layout"]["offsets"]
sdf = np.frombuffer(blob, dtype="<f4", count=nstar * 4, offset=off["starDirFlux"]).reshape(nstar, 4).astype(np.float64)
sdir, sflux = sdf[:, :3], sdf[:, 3]

R = 3
rows = []
cand = np.argwhere((Y > 0) & sky & ~clipped)
peakY = Y.copy(); peakY[~sky] = 0
for y, x in cand:
    if y < R + 1 or x < R + 1 or y >= H - R - 1 or x >= W - R - 1:
        continue
    win = peakY[y - 2:y + 3, x - 2:x + 3]
    if peakY[y, x] < win.max() or img[y, x].max() < 0.15:
        continue
    box = (slice(y - R, y + R + 1), slice(x - R, x + R + 1))
    if not sky[box].all() or clipped[box].any():
        continue
    # direction-field Jacobian -> sky solid angle per pixel, magnification
    dx = (d[y, x + 1] - d[y, x - 1]) / 2.0
    dy = (d[y + 1, x] - d[y - 1, x]) / 2.0
    omega_sky = np.linalg.norm(np.cross(dx, dy))
    mu = omega / max(omega_sky, 1e-30)
    if not (0.2 < mu < 5.0):
        continue
    n = d[y, x]
    cosr = sdir @ n
    near = np.argsort(-cosr)[:6]
    sep = np.degrees(np.arccos(np.clip(cosr[near], -1, 1)))
    sky_pix_deg = np.degrees(np.sqrt(omega_sky))
    inside = sep < 4.0 * sky_pix_deg
    if not inside.any():
        continue
    f_in = sflux[near][inside].sum()
    f_main = sflux[near[0]]
    meas = Y[box].sum() * omega
    rows.append(dict(x=int(x), y=int(y), V=float(-2.5 * np.log10(f_main)), mu=float(mu),
                     sep_px=float(sep[0] / sky_pix_deg), blend=float(1 - f_main / f_in),
                     ratio=float(meas / (K * f_in * mu)), peak=float(img[y, x].max())))
rows.sort(key=lambda r: r["V"])
good = [r for r in rows if r["blend"] < 0.05 and r["sep_px"] < 1.5]
print(f"frame {W}x{H} fov {fov_deg} deg  pixel {np.degrees(pix)*3600:.1f} arcsec  Omega {omega:.3e} sr  K {K:.4e} W/m^2")
print(f"blobs {len(rows)}  isolated+matched {len(good)}")
for r in good[:15]:
    print("  V=%5.2f mu=%5.2f sep=%.2fpx peak=%.2f ratio=%.3f" % (r["V"], r["mu"], r["sep_px"], r["peak"], r["ratio"]))
if good:
    q = np.array([r["ratio"] for r in good])
    print(f"ratio median {np.median(q):.3f}  p10 {np.percentile(q,10):.3f}  p90 {np.percentile(q,90):.3f}")
json.dump(dict(rows=rows), open(png + ".flux.json", "w"), indent=1)
