"""Mode-4 GPU vs Python reference: ln(T_a/T_b) of two flow times vs reference ln F/4 difference."""
import sys, json, math, numpy as np
sys.path.insert(0, sys.argv[1] + '/Blackhole/scripts')
import build_mri_mosaic_time_library as B
lib, ca, fa, cb, fb = sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5], float(sys.argv[6])
L = B.Library.from_texture(np.fromfile(lib, np.float32).reshape(-1, 4096, 4))
dt = np.dtype([('hit','<u4'),('ct','<f4'),('T','<f4'),('st','<u4'),('v','<f4',4),('d','<f4',4),('noise','<f4'),('r','<f4'),('phi','<f4'),('z','<f4')])
a = np.fromfile(ca, dt); b = np.fromfile(cb, dt)
rg = json.load(open(ca + '.json'))['observerRgMeters']
m = (a['hit'] == 1) & (a['st'] == 1) & (b['hit'] == 1) & (b['st'] == 1)
for k in ('r', 'phi', 'ct'):
    assert np.array_equal(a[k][m], b[k][m]), k
r = a['r'][m].astype(np.float64); ph = a['phi'][m].astype(np.float64); ct = a['ct'][m].astype(np.float64)
def ref(flow):
    lnf = B.reference_ln_f(L, r, ph, 2 * math.sqrt(2) * flow + ct / rg)
    return np.clip(lnf / 4, -1.5, 1.5)
gpu = np.log(a['T'][m].astype(np.float64) / b['T'][m])
d = gpu - (ref(fa) - ref(fb))
print(json.dumps({"hits": int(m.sum()), "tEmitM_a": [float((2*math.sqrt(2)*fa + ct/rg).min()), float((2*math.sqrt(2)*fa + ct/rg).max())],
  "maxAbsDiff": float(np.abs(d).max()), "rmsDiff": float(np.sqrt((d*d).mean())), "p999": float(np.quantile(np.abs(d), .999)),
  "sdGpuLnRatio": float(gpu.std()),
  "signFlipRms": float(np.sqrt(((gpu - (np.clip(B.reference_ln_f(L, r, ph, 2*math.sqrt(2)*fa - ct/rg)/4, -1.5, 1.5) - np.clip(B.reference_ln_f(L, r, ph, 2*math.sqrt(2)*fb - ct/rg)/4, -1.5, 1.5)))**2).mean()))}))
