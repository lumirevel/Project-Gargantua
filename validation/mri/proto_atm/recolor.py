#!/usr/bin/env python3
"""Prototype (unscored): recompute the thin-disk visible image from a debug collision buffer with
alternative colour correction f_col(T) and limb laws.  usage: recolor.py RUN_DIR OUT_DIR"""
import sys, json, math
import numpy as np
O, OUT = sys.argv[1], sys.argv[2]
W, H = 1920, 1080
dt = np.dtype([('hit','<u4'),('ct','<f4'),('T','<f4'),('st','<u4'),('v','<f4',4),('d','<f4',4),('noise','<f4'),('r','<f4'),('phi','<f4'),('z','<f4')])
c = np.fromfile(O + '/M9.collisions.bin', dt)
U = np.fromfile(O + '/U1.f32', np.float32).reshape(H, W, 4)[..., :3].reshape(-1, 3).astype(float)
m = (c['hit'] == 1) & (c['st'] == 1)
g = c['v'][m, 0].astype(float); T = c['T'][m].astype(float); mu = np.clip(-c['d'][m, 3].astype(float) - 1.0, 0, 1)
# CIE 1931 2-deg analytic fit (Wyman, Sloan & Shirley 2013)
def g_(x, a, b1, b2): return np.exp(-0.5 * ((x - a) / np.where(x < a, b1, b2)) ** 2)
def cie(l):
    xb = 1.056 * g_(l, 599.8, 37.9, 31.0) + 0.362 * g_(l, 442.0, 16.0, 26.7) - 0.065 * g_(l, 501.1, 20.4, 26.2)
    yb = 0.821 * g_(l, 568.8, 46.9, 40.5) + 0.286 * g_(l, 530.9, 16.3, 31.1)
    zb = 1.217 * g_(l, 437.0, 11.8, 36.0) + 0.681 * g_(l, 459.0, 26.0, 13.8)
    return xb, yb, zb
lam = np.linspace(380, 780, 48); xb, yb, zb = cie(lam); lm = lam * 1e-9
M = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]])
hP, cc, kB = 6.62607015e-34, 2.99792458e8, 1.380649e-23
def rgb(fcol, limb):
    Tobs = (g * fcol * T)[:, None]
    Bl = 2 * hP * cc ** 2 / lm ** 5 / np.expm1(np.minimum(hP * cc / (lm * kB * Tobs), 700))
    I = Bl / fcol[:, None] ** 4 * limb[:, None]          # I_nu,obs = g^3 I_nu,em(nu/g) = B_nu(g T_col)/f^4 exactly
    X, Y, Z = (I * xb).sum(1), (I * yb).sum(1), (I * zb).sum(1)
    return np.stack([X, Y, Z], 1) @ M.T
def fcol_done(t):   # Done et al. 2012 (optxagnf) colour-temperature correction
    return np.where(t < 3e4, 1.0, np.where(t < 1e5, (t / 3e4) ** 0.82, (72.0 / (kB * t / 1.602176634e-16)) ** (1 / 9)))
lin = 0.5 + 0.75 * mu
cs = 1.0 / (1.0 + 2.0 * 2.06 / 3.0); sca = cs * (1.0 + 2.06 * mu)          # electron-scattering (Chandrasekhar) approx, flux-normalized
V = {'A_baseline': rgb(np.full_like(T, 1.25), lin), 'B_fcolT': rgb(fcol_done(T), lin),
     'C_scatterLimb': rgb(np.full_like(T, 1.25), sca), 'D_both': rgb(fcol_done(T), sca)}
# --- validation of A against the renderer's linear buffer (up to one global scale)
u = U[m]; ok = (u.min(1) > 0) & (V['A_baseline'].min(1) > 0)
rat = V['A_baseline'][ok] / np.maximum(u[ok], 1e-300); k = np.median(rat, 0)
dev = np.abs(np.log(rat / k)); res = {'scalePerChannel': k.tolist(), 'channelScaleSpread': float(k.max() / k.min() - 1),
     'logDevP50': np.median(dev, 0).tolist(), 'logDevP99': np.quantile(dev, 0.99, 0).tolist(), 'hits': int(m.sum())}
res['T'] = {'p1': float(np.quantile(T, .01)), 'p50': float(np.median(T)), 'p99': float(np.quantile(T, .99)), 'max': float(T.max())}
res['gT_p99'] = float(np.quantile(g * T, .99)); res['fcolDone'] = {'p50': float(np.median(fcol_done(T))), 'p99': float(np.quantile(fcol_done(T), .99))}
# --- images: same exposure for all (from A's 99.5% luminance), linear -> sRGB
luma = np.array([0.2126, 0.7152, 0.0722]); kexp = 0.85 / np.quantile(V['A_baseline'] @ luma, 0.995)
from PIL import Image
def srgb(x): x = np.clip(x, 0, 1); return np.where(x <= 0.0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - 0.055)
for name, v in V.items():
    img = np.zeros((H * W, 3)); img[m] = v * kexp
    np.save(f'{OUT}/{name}.npy', v.astype(np.float32))
    Image.fromarray((srgb(img.reshape(H, W, 3)) * 255 + 0.5).astype(np.uint8)).save(f'{OUT}/{name}.png')
    L = v @ luma; LA = V['A_baseline'] @ luma
    ch = v / np.maximum(v.sum(1, keepdims=True), 1e-300); chA = V['A_baseline'] / np.maximum(V['A_baseline'].sum(1, keepdims=True), 1e-300)
    res[name] = {'meanLumRatio': float(L.sum() / LA.sum()), 'lumRatioP5_P95': np.quantile(L / LA, [0.05, 0.5, 0.95]).tolist(),
                 'meanChroma_rgb': ch.mean(0).tolist(), 'maxChromaShift': float(np.abs(ch - chA).max())}
json.dump(res, open(OUT + '/res.json', 'w'), indent=1); print(json.dumps(res, indent=1))
