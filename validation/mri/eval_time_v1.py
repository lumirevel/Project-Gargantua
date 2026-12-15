#!/usr/bin/env python3
"""Gate decisions for contract mri_local_realization_mosaic_time_v1 (formal run directory O)."""
import sys, json, math
import numpy as np
WT, O = sys.argv[1], sys.argv[2]
sys.path.insert(0, WT + '/Blackhole/scripts')
import build_mri_mosaic_time_library as B
L = B.Library.from_texture(np.fromfile(O + '/lib.bin', np.float32).reshape(-1, 4096, 4))
res, ok = {}, {}
# ---- C1
dt = np.dtype([('hit','<u4'),('ct','<f4'),('T','<f4'),('st','<u4'),('v','<f4',4),('d','<f4',4),('noise','<f4'),('r','<f4'),('phi','<f4'),('z','<f4')])
a = np.fromfile(O + '/C1_t50.collisions.bin', dt); b = np.fromfile(O + '/C1_t0.collisions.bin', dt)
rg = json.load(open(O + '/C1_t0.collisions.bin.json'))['observerRgMeters']
m = (a['hit'] == 1) & (a['st'] == 1) & (b['hit'] == 1) & (b['st'] == 1)
same = all(np.array_equal(a[k][m], b[k][m]) for k in ('r', 'phi', 'ct'))
r = a['r'][m].astype(float); ph = a['phi'][m].astype(float); ct = a['ct'][m].astype(float)
def ref(flow, sign=1.0):
    return np.clip(B.reference_ln_f(L, r, ph, 2 * math.sqrt(2) * flow + sign * ct / rg) / 4, -1.5, 1.5)
r0, r50 = ref(0), ref(50)
d = np.log(a['T'][m].astype(float) / b['T'][m]) - (r50 - r0)
dflip = np.log(a['T'][m].astype(float) / b['T'][m]) - (ref(50, -1) - ref(0, -1))
resid = np.log(b['T'][m].astype(float)) - r0
worst = 0.0; nchk = 0
for lo in np.arange(1.30, 8.5, 0.005):
    s = (r >= lo) & (r < lo + 0.005)
    if s.sum() >= 3:
        p = np.polyfit(r[s], resid[s], 1); worst = max(worst, float(np.abs(resid[s] - np.polyval(p, r[s])).max())); nchk += int(s.sum())
res['C1'] = {'hits': int(m.sum()), 'geometryIdentical': same, 'ratioMaxAbs': float(np.abs(d).max()), 'ratioRms': float(np.sqrt((d * d).mean())),
             'absoluteMaxResidual': worst, 'absoluteHits': nchk, 'flippedSignRms': float(np.sqrt((dflip * dflip).mean())),
             'ctMax': float(ct.max())}
ok['C1'] = same and res['C1']['ratioMaxAbs'] <= 1e-3 and worst <= 1e-3 and res['C1']['flippedSignRms'] >= 0.05 and ct.max() < 0
# ---- C2, C3
c2 = [l.split() for l in open(O + '/c2.txt')]
res['C2'] = {f'frame{k}': int(rc) == 0 for _, k, rc in c2}; ok['C2'] = len(c2) == 3 and all(res['C2'].values())
c3a = open(O + '/c3a.txt').read().split(); c3b = open(O + '/c3b.txt').read().split()
res['C3'] = {'F1_identical': c3a[1] == '0', 'M6_identical': c3b[1] == '0'}; ok['C3'] = all(res['C3'].values())
# ---- C4
c4 = {}
for l in open(O + '/c4.txt'):
    p = l.split(' ', 2); c4[p[0]] = {'rc': int(p[1]), 'msg': p[2].strip() if len(p) > 2 else ''}
res['C4'] = c4
ok['C4'] = c4['ok']['rc'] == 0 and all(v['rc'] != 0 for k, v in c4.items() if k != 'ok') and len(c4) == 10
# ---- D, S
s = json.load(open(O + '/stats.json'))
res['D1'] = s['wrapSign']; ok['D1'] = s['wrapSign']['corrConvention'][1] >= 0.9 and s['wrapSign']['corrOpposite'][1] <= 0.2
res['D2'] = s['lnMIndependentMaxAbs']; ok['D2'] = s['lnMIndependentMaxAbs'] <= 5e-3
emu = s['emulation']
res['S1'] = [o['lnMeanF'] for o in s['onePoint']]; ok['S1'] = all(abs(x) <= 0.005 for x in res['S1'])
res['S2'] = [o['sdLnF'] / emu['sdLnF'] - 1 for o in s['onePoint']]; ok['S2'] = all(abs(x) <= 0.03 for x in res['S2'])
dev = [abs(x['mosaic'] - x['emulation']) for a_ in s['comovingACF'] for x in a_['rows']]
res['S3'] = {'maxAbsDiff': max(dev), 'n': len(dev)}; ok['S3'] = len(dev) == 18 and max(dev) <= 0.03
g = s['guards']; res['S4'] = g
ok['S4'] = len(g['slices']) == 2 and all(not x['failures'] for x in g['slices']) and len(g['controlFailures']) >= 1
cl = [max(o['clampFraction'], o['teffClampFraction']) for o in s['onePoint']]
res['S5'] = max(cl); ok['S5'] = max(cl) <= 1e-5
# ---- I
im = json.load(open(O + '/img.json'))
res['I1'] = im['edgeFraction']; ok['I1'] = im['edgeFraction'] <= 0.03
res['I2'] = im['U2vsU4_all']; ok['I2'] = im['U2vsU4_all'][0] <= 0.045 and abs(im['U2vsU4_all'][1]) <= 0.01
res['I3'] = im['M9']; ok['I3'] = im['pass']['M9']
res['reported'] = {'U1vsU4_all': im['U1vsU4_all'], 'U1vsU4_NE': im['U1vsU4_NE'], 'ringMeanLnF': s['ringMeanLnF'],
                   'emulationACF': emu['acf'], 'comovingACF': s['comovingACF'], 'onePoint': s['onePoint']}
res['pass'] = ok; res['allPass'] = all(ok.values())
ok = {k: bool(v) for k, v in ok.items()}; res['pass'] = ok; res['allPass'] = all(ok.values())
json.dump(res, open(O + '/gates.json', 'w'), indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o))
print(json.dumps({k: v for k, v in res.items() if k != 'reported'}, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))
