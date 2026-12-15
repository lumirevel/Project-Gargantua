#!/usr/bin/env python3
"""F3: renderer ln(I_f / I_1.25) per pixel and channel vs an independent recolor of the debug collisions
(B_lambda(g f T)/f^4, CIE fit, sRGB matrix).  Scale-free: the ratio cancels exposure and matrix gains."""
import sys, json
import numpy as np
D = sys.argv[1]; W, H = 1920, 1080
dt = np.dtype([('hit','<u4'),('ct','<f4'),('T','<f4'),('st','<u4'),('v','<f4',4),('d','<f4',4),('noise','<f4'),('r','<f4'),('phi','<f4'),('z','<f4')])
c = np.fromfile(D + '/dbg.collisions.bin', dt); m = (c['hit'] == 1) & (c['st'] == 1)
g = c['v'][m, 0].astype(float); T = c['T'][m].astype(float); mu = np.clip(-c['d'][m, 3].astype(float) - 1.0, 0, 1)
def g_(x, a, b1, b2): return np.exp(-0.5 * ((x - a) / np.where(x < a, b1, b2)) ** 2)
lam = np.linspace(380, 780, 48); lm = lam * 1e-9
xb = 1.056 * g_(lam, 599.8, 37.9, 31.0) + 0.362 * g_(lam, 442.0, 16.0, 26.7) - 0.065 * g_(lam, 501.1, 20.4, 26.2)
yb = 0.821 * g_(lam, 568.8, 46.9, 40.5) + 0.286 * g_(lam, 530.9, 16.3, 31.1)
zb = 1.217 * g_(lam, 437.0, 11.8, 36.0) + 0.681 * g_(lam, 459.0, 26.0, 13.8)
M = np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]])
hP, cc, kB = 6.62607015e-34, 2.99792458e8, 1.380649e-23
def rgb(f):
    Bl = 2 * hP * cc ** 2 / lm ** 5 / np.expm1(np.minimum(hP * cc / (lm * kB * (g * f * T)[:, None]), 700)) / f ** 4
    return np.stack([(Bl * xb).sum(1), (Bl * yb).sum(1), (Bl * zb).sum(1)], 1) @ M.T
ref = rgb(1.25); out = {'hits': int(m.sum())}
U = {f: np.fromfile(f'{D}/u_{f}.f32', np.float32).reshape(H, W, 4)[..., :3].reshape(-1, 3)[m].astype(float) for f in ('1.25', '1.1', '1.0')}
for f in ('1.1', '1.0'):
    pr = rgb(float(f)); ok = (U[f].min(1) > 0) & (U['1.25'].min(1) > 0) & (pr.min(1) > 0) & (ref.min(1) > 0)
    d = np.log(U[f][ok] / U['1.25'][ok]) - np.log(pr[ok] / ref[ok])
    meas = np.log(U[f][ok] / U['1.25'][ok])
    out[f] = {'pixels': int(ok.sum()), 'medianMeasuredLnRatio': np.median(meas, 0).tolist(),
              'absDevP50': np.median(np.abs(d), 0).tolist(), 'absDevP99': np.quantile(np.abs(d), 0.99, 0).tolist(), 'absDevMax': np.abs(d).max(0).tolist(),
              'absDevMaxBright': [float(np.abs(d[:, k])[U[f][ok][:, k] >= 1e-3 * np.median(U[f][ok][:, k])].max()) for k in range(3)],
              'fracAbove0p01': (np.abs(d) > 0.01).mean(0).tolist(), 'fracAbove0p05': (np.abs(d) > 0.05).mean(0).tolist(),
              'worstBlueTobs': float((g * float(f) * T)[ok][np.argmax(np.abs(d[:, 2]))]), 'worstBlueRel': float(U[f][ok][np.argmax(np.abs(d[:, 2])), 2] / np.median(U[f][ok][:, 2]))}
json.dump(out, open(D + '/f3.json', 'w'), indent=1); print(json.dumps(out, indent=1))
