#!/usr/bin/env python3
"""Evaluate local-realization-mosaic-v1 image gates V1.1 (M7a', M7b', M7c, M8', M9')."""
import json, sys
import numpy as np
O = sys.argv[1]
LUM = np.array([0.2126, 0.7152, 0.0722])
def load(n, s):
    a = np.fromfile(f'{O}/{n}.f32', np.float32).reshape(1080 * s, 1920 * s, 4)[..., :3].astype(np.float64) @ LUM
    return a.reshape(1080, s, 1920, s).mean(axis=(1, 3)) if s > 1 else a
F1, F2, F4, U1, U4 = load('F1', 1), load('F2', 2), load('F4', 4), load('U1', 1), load('U4', 4)
fl = F4.max() * 1e-2
m = (F4 > fl) & (U4 > fl) & (F1 > 0) & (F2 > 0) & (U1 > 0)
for _ in range(3):
    m = m & np.roll(m, 1, 0) & np.roll(m, -1, 0) & np.roll(m, 1, 1) & np.roll(m, -1, 1)
lr = np.log(np.maximum(F4, fl * 1e-3))
E = m & (np.hypot(np.gradient(lr, axis=0), np.gradient(lr, axis=1)) >= 0.5)
NE = m & ~E
def st(a, b, k):
    d = np.log(a[k] / b[k]); return float(d.std()), float(d.mean())
res = {'interiorPx': int(m.sum()), 'edgeFraction': float(E.sum() / m.sum())}
res['M7a'] = st(F1, F4, NE); res['M7b'] = st(F4, U4, m); res['M7c'] = st(F2, F4, m)
res['M8'] = (st(F1, F4, NE)[0], st(U1, U4, NE)[0])
ok = {'edgeFraction': res['edgeFraction'] <= 0.03,
      'M7a': res['M7a'][0] <= 0.045 and abs(res['M7a'][1]) <= 0.01,
      'M7b': res['M7b'][0] <= 0.015 and abs(res['M7b'][1]) <= 0.01,
      'M7c': res['M7c'][0] <= 0.045 and abs(res['M7c'][1]) <= 0.01,
      'M8': res['M8'][0] <= 0.75 * res['M8'][1]}
# M9'
dt = np.dtype([('hit','<u4'),('ct','<f4'),('T','<f4'),('term','<u4'),('v','<f4',4),('d','<f4',4),
               ('noise','<f4'),('r','<f4'),('phi','<f4'),('z','<f4')])
c = np.fromfile(f'{O}/M9.collisions.bin', dt).reshape(1080, 1920)
h = (c['hit'] == 1) & (F1 > 0)
g = c['v'][..., 0][h].astype(float); I = F1[h]; T = c['T'][h].astype(float); dw = c['d'][h].astype(float)
enc = dw[:, 3]
mu = np.where((enc <= -1) & (enc >= -2.0001), np.clip(-enc - 1, 0, 1), np.abs(dw[:, 2]) / np.linalg.norm(dw[:, :3], axis=1))
lam = np.arange(380, 750.001, 1.0); L = lam * 1e-9
def lobe(x, mm, s1, s2): return np.exp(-0.5 * ((x - mm) / np.where(x < mm, s1, s2)) ** 2)
ybar = 0.821 * lobe(lam, 568.8, 46.9, 40.5) + 0.286 * lobe(lam, 530.9, 16.3, 31.1)
def Y(t):
    out = np.empty(t.size)
    for i in range(0, t.size, 200000):
        tt = t[i:i + 200000, None]
        out[i:i + 200000] = (ybar / L ** 5 / np.expm1(np.minimum(0.014388 / (L * tt), 700))).sum(1)
    return out
fc = 1.25; limb = 0.5 + 0.75 * mu
P = Y(fc * T * g) / fc ** 4 * limb; P0 = Y(fc * T) / fc ** 4 * limb
lg = np.log(g)
def slope(y): return float(np.polyfit(lg, y - y.mean(), 1)[0])
spred = slope(np.log(P / P0)); sD = slope(np.log(I / P)); s0 = slope(np.log(I / P0))
rmsD = float(np.log(I / P).std())
res['M9'] = {'hits': int(h.sum()), 'sPred': spred, 'slopeWithDoppler': sD, 'rmsWithDoppler': rmsD, 'slopeNoDoppler': s0}
ok['M9'] = abs(sD) <= 0.05 * spred and rmsD <= 0.03 and s0 >= 0.8 * spred
res['pass'] = ok
print(json.dumps(res, indent=1))
json.dump(res, open(f'{O}/gates_v11.json', 'w'), indent=1)
