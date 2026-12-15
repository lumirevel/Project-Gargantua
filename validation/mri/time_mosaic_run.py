#!/usr/bin/env python3
"""Stats + animation for time_mosaic_proto (a=0.9, inner disk)."""
import sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import time_mosaic_proto as T
LIFE = 4.0
print('snapshots', T.NSNAP, 'dt_box', round(T.DT_SNAP, 4), 'rho1(adjacent, shear-comp)', round(T.RHO1, 3))
print('u^t check a=0.9 r=r_isco:', T.ut(T.K.r_isco(0.9)))
OUT = sys.argv[1]
# 1) full-ring statistics over time (coarse)
g = T.Grid(np.linspace(1.17, 3.0, 64)); phi = np.linspace(0, 2 * np.pi, 1536, endpoint=False)
ts = np.arange(0, 120, 2.0)
sd, rm = [], []
t0 = time.time()
for t in ts:
    f = T.field(g, phi, t, LIFE)
    rm.append(np.log(np.exp(f).mean(axis=1)))           # ln ring mean F before normalisation
    l = f - np.log(np.exp(f).mean(axis=1, keepdims=True))
    sd.append(l.std(axis=1))
sd, rm = np.array(sd), np.array(rm)
print(f'ring stats {time.time()-t0:.0f}s: sd lnF over time mean {sd.mean():.3f}, temporal sd of per-row sd {sd.std(axis=0).mean():.3f}')
print(f'ln ring-mean before normalisation: mean {rm.mean():.3f}, sd over time {rm.std(axis=0).mean():.4f}, max |dev| {np.abs(rm-rm.mean(axis=0)).max():.3f}')
# 2) comoving temporal ACF at r = 1.5 r_s
r0 = 1.5; g1 = T.Grid(np.array([r0 - 0.01, r0, r0 + 0.01])); rM = 2 * r0
om = 1 / (rM ** 1.5 + 0.9); beta = rM ** -1.5 / T.ut(rM)
ph0 = np.linspace(0, 2 * np.pi, 4096, endpoint=False)
tt = np.arange(0, 60, 0.25)
vals = np.array([T.field(g1, ph0 + om * t, t, LIFE)[1] for t in tt])
vals = vals - vals.mean(axis=0)
print('comoving ACF at r=1.5 r_s, lag in local box orbits:')
for lag_box_orb in (0.02, 0.04, 0.1, 0.16, 0.24, 0.36, 0.5):
    L = int(round(lag_box_orb * 2 * np.pi / beta / 0.25))
    if L < 1 or L >= len(tt): continue
    a, b = vals[:-L], vals[L:]
    print(f'  {L*0.25*beta/(2*np.pi):.3f}  {(a*b).mean()/np.sqrt((a*a).mean()*(b*b).mean()):.3f}')
# 3) animation patch: r 1.17-2.6 r_s, phi 0-120 deg, inertial frame
gp = T.Grid(np.linspace(1.17, 2.6, 300)); php = np.linspace(0, 2 * np.pi / 3, 900)
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
import subprocess, os
os.makedirs(OUT + '_frames', exist_ok=True)
for i, t in enumerate(np.arange(0, 72, 0.6)):
    f = T.field(gp, php, t, LIFE); f -= f.mean(axis=1, keepdims=True)
    plt.imsave(f'{OUT}_frames/f{i:04d}.png', f[::-1], cmap='inferno', vmin=-1.6, vmax=1.6)
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '24', '-i', f'{OUT}_frames/f%04d.png',
                '-vf', 'scale=900:600:flags=neighbor', '-pix_fmt', 'yuv420p', OUT + '.mp4'], check=True)
print('animation', OUT + '.mp4')
