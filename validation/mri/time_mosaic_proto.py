#!/usr/bin/env python3
"""Prototype: time-evolving local-realization mosaic (Kerr, prograde).

Field ln F(r, phi, t) at BL coordinate time t is a sum of sin-windowed tile
placements in (s, phi, tau):
  - s: Kerr stretched radial tile coordinate (V1.4 mapping), bands of half overlap;
  - phi: per band nphi tiles, half overlap, rotating rigidly with the BL angular
    velocity Omega(r_c) of the band centre;
  - tau: local box time tau = beta(r_c) t, beta = Omega_f / u^t (box time per BL time);
    placements live T box-time units with sin windows, half overlap.
Inside a placement the content is a high-cadence snapshot sequence:
  - between snapshots: shear-compensated interpolation (box q_b), variance-normalised
    with the measured adjacent-snapshot correlation rho1;
  - over the lifetime: extra shear warp (q_K - q_b) so the visible shear is Kerr q_K.
Per-placement random numbers come from an integer hash (GPU-portable).
"""
import os
import glob, sys, time
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Blackhole", "scripts"))
import kerr_local_box_params as K

A = 0.9
H_OVER_R, LX_H, LY_H = 0.05, 2.0, 4.0
SEQ = os.environ.get("BH_ATHENAK_FLUX_DIR", os.path.expanduser("~/bh_toolchain/athenak/mac_rel/runs/hc_q1.9_s1/flux")).rstrip("/") + "/"
Q_B = 1.9


def load_seq():
    fs = sorted(glob.glob(SEQ + "flux.*.npz"))
    Z = [np.load(f) for f in fs]
    t = np.array([float(z["t"]) for z in Z])
    L = []
    for z in Z:
        F = z["F"].astype(float)
        l = np.log(np.maximum(F / F.mean(), 1e-4))
        L.append(l - l.mean())
    sp, og = Z[0]["spacing"], Z[0]["origin"]
    ny, nx = L[0].shape
    return np.array(L), float(np.diff(t).mean()), 2 * -og[0], ny * sp[1]


SEQL, DT_SNAP, BOX_LX, BOX_LY = load_seq()
NSNAP, NY, NX = SEQL.shape


def adjacent_corr():
    ky = np.fft.fftfreq(NY, d=BOX_LY / NY) * 2 * np.pi
    x = (np.arange(NX) + 0.5) / NX * BOX_LX - BOX_LX / 2
    c = []
    for k in range(NSNAP - 1):
        a = np.real(np.fft.ifft(np.fft.fft(SEQL[k], axis=0) * np.exp(1j * ky[:, None] * Q_B * x[None, :] * DT_SNAP), axis=0))
        b = SEQL[k + 1]
        c.append((a * b).mean() / np.sqrt((a * a).mean() * (b * b).mean()))
    return float(np.mean(c))


RHO1 = adjacent_corr()


def hash01(*keys):
    """Deterministic uniform [0,1) from integer keys (splitmix64 chain)."""
    h = np.uint64(0x9E3779B97F4A7C15)
    with np.errstate(over="ignore"):
        for k in keys:
            h = h ^ (np.asarray(k).astype(np.int64).astype(np.uint64) + np.uint64(0x9E3779B97F4A7C15))
            h = (h ^ (h >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
            h = (h ^ (h >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
            h = h ^ (h >> np.uint64(31))
    return (h >> np.uint64(11)).astype(np.float64) / float(1 << 53)


def ut(r):
    return (r ** 1.5 + A) / np.sqrt(r ** 3 - 3 * r ** 2 + 2 * A * r ** 1.5)  # prograde circular u^t


class Grid:
    def __init__(self, r_rs):
        self.r_rs = r_rs
        fu, fp, _ = K.tile_scale_factors(2 * r_rs, A)
        du_tile = LX_H * H_OVER_R * fu
        u = np.log(r_rs)
        ds = 0.5 * (1 / du_tile[1:] + 1 / du_tile[:-1]) * np.diff(u)
        self.s = np.concatenate([[0.0], np.cumsum(ds)])
        self.dphi_tile = LY_H * H_OVER_R * fp

    def band(self, n):
        """Band n covers s in [n/2, n/2+1); properties at its centre."""
        sc = n * 0.5 + 0.5
        rc = np.interp(sc, self.s, self.r_rs)
        rM = np.maximum(2 * rc, K.r_isco(A))
        dphi_c = np.interp(sc, self.s, self.dphi_tile)
        nphi = np.maximum(np.round(2 * np.pi / dphi_c), 1)
        _, _, qk = K.tile_scale_factors(rM, A)
        omega = 1 / (rM ** 1.5 + A)
        beta = rM ** -1.5 / ut(rM)          # box time per BL time (Omega_f = 1 in box units)
        return 2 * np.pi / nphi, omega, beta, qk


def sample(l, fy, fx):
    y = fy * NY - 0.5
    x = fx * NX - 0.5
    y0 = np.floor(y).astype(int); x0 = np.floor(x).astype(int)
    ty, tx = y - y0, x - x0
    def at(j, i):
        return l[np.mod(j, NY), np.clip(i, 0, NX - 1)]
    return ((1 - ty) * (1 - tx) * at(y0, x0) + (1 - ty) * tx * at(y0, x0 + 1)
            + ty * (1 - tx) * at(y0 + 1, x0) + ty * tx * at(y0 + 1, x0 + 1))


def tile_value(seq_idx_f, fy, su, tau_rel):
    """Sequence content at Lagrangian label fy (box shear q_b removed), interpolated between snapshots."""
    x = (su - 0.5) * BOX_LX
    fy = fy - Q_B * x * tau_rel / BOX_LY
    n0 = np.clip(np.floor(seq_idx_f).astype(int), 0, NSNAP - 2)
    f = np.clip(seq_idx_f - n0, 0.0, 1.0)
    out = np.empty_like(fy)
    for n in np.unique(n0):
        m = n0 == n
        a = sample(SEQL[n], np.mod(fy[m] + Q_B * x[m] * f[m] * DT_SNAP / BOX_LY, 1.0), su[m])
        b = sample(SEQL[n + 1], np.mod(fy[m] - Q_B * x[m] * (1 - f[m]) * DT_SNAP / BOX_LY, 1.0), su[m])
        ff = f[m]
        norm = np.sqrt((1 - ff) ** 2 + ff ** 2 + 2 * ff * (1 - ff) * RHO1)
        out[m] = ((1 - ff) * a + ff * b) / norm
    return out


def field(grid, phi, t, life):
    """ln F (before ring normalisation) on grid rows x phi at BL time t (units M)."""
    S, P = np.meshgrid(grid.s, phi, indexing="ij")
    rM = np.maximum(2 * grid.r_rs, K.r_isco(A))
    OM = np.broadcast_to((1 / (rM ** 1.5 + A))[:, None], S.shape)   # BL Omega of each row (Lagrangian windows)
    out = np.zeros_like(S)
    usable = (NSNAP - 1) * DT_SNAP - life
    assert usable >= 0
    for db in (0, -1):
        n = np.floor(2 * S).astype(int) + db
        su = S - n * 0.5
        dphi, omega, beta, qk = grid.band(n)
        tau = beta * t
        for de in (0, -1):
            e = np.floor(tau / (life / 2)).astype(int) + de
            st = (tau - e * life / 2) / life
            ok = (su >= 0) & (su < 1) & (st >= 0) & (st < 1)
            row_off = hash01(n, e, 1) * dphi
            tb = e * (life / 2) / beta                                     # BL birth time of the epoch
            pp = np.mod(P - omega * tb - OM * (t - tb) - row_off, 2 * np.pi) / dphi   # Lagrangian placement frame
            for dk in (0, -1):
                k = np.floor(2 * pp).astype(int) + dk
                sp = pp - k * 0.5
                kk = np.mod(k, np.round(2 * 2 * np.pi / dphi).astype(int))
                m = ok & (sp >= 0) & (sp < 1)
                if not m.any():
                    continue
                shift = hash01(n[m], e[m], kk[m], 2)
                start = hash01(n[m], e[m], kk[m], 3) * usable
                tau_rel = st[m] * life
                v = tile_value((start + tau_rel) / DT_SNAP, np.mod(sp[m] + shift, 1.0), su[m], tau_rel)
                out[m] += np.sin(np.pi * su[m]) * np.sin(np.pi * sp[m]) * np.sin(np.pi * st[m]) * v
    return out
