"""Upper-half-column beta-cooling flux maps F(x, y) from Athena++ strat_cool VTK dumps.

Lambda = max(P - rho*T0, 0) / (gamma - 1) / t_cool  (code units, per volume)
F_top(x, y) = sum_{z > 0} Lambda dz
"""
import os
import sys, glob, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import athvtk

def flux_map(path, T0=0.5, gamma=5/3, tcool=1.0):
    t, c, f = athvtk.read(path)
    z = 0.5 * (c[2][1:] + c[2][:-1]); dz = np.diff(c[2])
    lam = np.maximum(f['press'] - f['rho'] * T0, 0.0) / (gamma - 1.0) / tcool
    up = z > 0
    F = (lam[up] * dz[up, None, None]).sum(axis=0)          # (ny, nx)
    return t, c, F

if __name__ == '__main__':
    run = sys.argv[1]; out = sys.argv[2]
    paths = sorted(glob.glob(f'{run}/sb.block0.out2.*.vtk'))
    ts, maps = [], []
    for p in paths:
        t, c, F = flux_map(p)
        ts.append(t); maps.append(F)
    np.savez_compressed(out, t=np.array(ts), F=np.array(maps), x=c[0], y=c[1])
    for t, F in zip(ts, maps):
        m = F.mean()
        lnF = np.log(np.maximum(F, 1e-30) / m) if m > 0 else np.zeros_like(F)
        print(f'orbit={t/2/np.pi:5.2f} <F>={m:.3e} sd(lnF)={lnF.std():.3f} max/mean={F.max()/max(m,1e-300):.2f}')
