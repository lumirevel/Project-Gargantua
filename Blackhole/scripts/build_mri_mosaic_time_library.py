#!/usr/bin/env python3
"""Build a local-realization-mosaic-time library (MRI atlas mode 4).

Two marginal conventions share one layout and one synthesis:
  v2 (--marginal anamorphosis, default): each source map is replaced by its normal
      scores g = Phi^-1(rank); the window blend z = sum w g is ~N(0,1) and the renderer
      returns ln F = Q(z) from one quantile table, Q(z) = Qsrc(Phi((z - mu)/sigma)) with
      Qsrc the pooled source quantile function of ln F (each map normalised to E[F] = 1)
      and (mu, sigma) the blend moments measured on a deterministic probe.  The one-point
      distribution of the source, not only its variance, is reproduced, and E[F] = 1.
  v1 (--marginal ln): the blend acts on ln F itself and is expectation-normalised
      with the lnM table below.

Design: docs/realism/mri_time_evolving_mosaic_v1_design.md

The renderer synthesises ln F(r, phi, t) per disk hit at its emission time
from this library; nothing is pre-composed.  One float4 texture carries:

  row 0           header (float4 texels H0..H7, see HEADER below)
  radial table    nR texels, rNorm uniform in [rNormMin, rNormMax]: (s(r), 0, 0, 0)
  inverse table   nS texels, s uniform in [0, sMax]: (rNorm(s), dphiTile(s), 0, 0)
  quantile table  v2 only: nQ texels, z uniform in [-zMax, zMax]: (Q(z), 0, 0, 0)
  lnM table       v1 only: nSeq x (nSnap-1) x nF x nW texels: ln E[exp(w v) | seq, n0, f], the
                  expectation over tile position of an interpolated tile value between
                  snapshots n0 and n0+1 at fraction f (conditioning on the snapshot pair
                  makes E[F] = 1 hold for any placement start time)
  wrap table      nSeq x nSnap texels: (frac(q Lx t_n / Ly), 0, 0, 0), the shearing-periodic
                  azimuthal offset of each snapshot: F(x + Lx, y) = F(x, y + q Lx t_n)
  library         nSeq x nSnap snapshot blocks of tileNX x tileNY texels: (exp(l), 0, 0, 1),
                  l = zero-mean ln(F/<F>) of one flux map (v1) or its normal scores (v2)

Synthesis (mirrored exactly by `reference_ln_f` below and the Metal helper
disk_mri_mosaic_time_ln_f):
  - s(r): Kerr relativistic-local-box stretched radial tile coordinate (V1.4);
  - bands of half overlap in s; band centre radius r_c, tile period dphi, BL
    angular velocity Omega_c and box-time rate beta_c = Omega_f / u^t at r_c;
  - epochs of life T (box time) with half overlap in tau = beta_c t;
  - each placement draws a random radial content shift; content beyond the box
    edge is read through the shearing-periodic boundary (statistical homogeneity
    in x), so placements do not share the box's zonal (y-mean) flux profile;
  - Lagrangian windows: aligned at birth t_b, afterwards each row moves with its
    own Omega(r); tile content is read at its Lagrangian label (box shear q_b removed);
  - shear-compensated, variance-normalised interpolation between snapshots;
  - per-placement random numbers from a 32-bit integer hash;
  - v1: ln F = sum w_i v_i - sum ln M(w_i | seq_i, n0_i, f_i), so E[F] = 1 at every point and time;
    v2: ln F = Q(sum w_i v_i) (instantaneous ring means fluctuate, as in a real disk).
Header texels used by v2 only: H4.x = zMax, H7 = (rowWrap, 1, rowQuantile, nQ); v1 writes zeros.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

CONTRACT_V1 = "local-realization-mosaic-time-v1"
CONTRACT_V2 = "local-realization-mosaic-time-v2"
Z_MAX = 6.0
N_QUANTILE = 4096
MODEL = "mri-shearing-box-disk-v1"
TEX_W = 4096
KERR_PATH = Path(__file__).resolve().parent / "kerr_local_box_params.py"
TWO_PI = 2.0 * math.pi


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _kerr():
    sys.path.insert(0, str(KERR_PATH.parent))
    import kerr_local_box_params as K  # noqa: E402
    return K


# ---------------------------------------------------------------- hashing
def _lowbias32(x):
    x = np.asarray(x, dtype=np.uint64) & np.uint64(0xFFFFFFFF)
    x ^= x >> np.uint64(16)
    x = (x * np.uint64(0x7FEB352D)) & np.uint64(0xFFFFFFFF)
    x ^= x >> np.uint64(15)
    x = (x * np.uint64(0x846CA68B)) & np.uint64(0xFFFFFFFF)
    x ^= x >> np.uint64(16)
    return x


def _u32(k):
    return np.asarray(k, dtype=np.int64).astype(np.uint64) & np.uint64(0xFFFFFFFF)


def hash01(a, b, c, d):
    """Uniform [0,1) with 24-bit resolution; identical to mosaic_time_hash01 in Metal."""
    h = _lowbias32(_u32(d) + np.uint64(0x9E3779B9))
    h = _lowbias32(_u32(c) ^ h)
    h = _lowbias32(_u32(b) ^ h)
    h = _lowbias32(_u32(a) ^ h)
    return (h >> np.uint64(8)).astype(np.float64) * (1.0 / 16777216.0)


# ---------------------------------------------------------------- normal scores
def norm_ppf(p):
    """Inverse standard normal CDF (Acklam's rational approximation, |error| < 1.2e-9)."""
    a = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155327110e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00)
    p = np.asarray(p, dtype=np.float64)
    x = np.empty_like(p)
    lo, hi = p < 0.02425, p > 1 - 0.02425
    mid = ~(lo | hi)
    def tail(q):
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    x[lo] = tail(np.sqrt(-2 * np.log(p[lo])))
    x[hi] = -tail(np.sqrt(-2 * np.log(1 - p[hi])))
    q = p[mid] - 0.5
    r = q * q
    x[mid] = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
             (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    return x


def norm_cdf(z):
    return 0.5 * (1.0 + np.vectorize(math.erf)(np.asarray(z, dtype=np.float64) / math.sqrt(2.0)))


def normal_scores(v):
    """Phi^-1 of the mid-rank of every value of one map (ties share their mid rank)."""
    flat = v.ravel()
    order = np.argsort(flat, kind="stable")
    n = flat.size
    srt = flat[order]
    starts = np.r_[0, np.flatnonzero(np.diff(srt)) + 1]
    ends = np.r_[starts[1:], n]
    ranks = np.empty(n)
    ranks[order] = np.repeat((starts + ends - 1) / 2.0, ends - starts)
    return norm_ppf((ranks + 0.5) / n).reshape(v.shape)


# ---------------------------------------------------------------- library
class Library:
    """In-memory view of the texture layout (float64 for the reference)."""

    def __init__(self, header: dict, radial_s, inv_r, inv_dphi, lnm, snaps, wrap, quantile=None):
        self.h = header
        self.radial_s = radial_s
        self.inv_r = inv_r
        self.inv_dphi = inv_dphi
        self.lnm = lnm              # [nSeq, nSnap-1, nF, nW]
        self.snaps = snaps          # [nSeq, nSnap, tileNY, tileNX] linear F
        self.wrap = wrap            # [nSeq, nSnap] frac(q Lx t_n / Ly)
        self.quantile = quantile    # v2: [nQ] Q(z), z uniform in [-zMax, zMax]; v1: None

    @staticmethod
    def from_texture(tex: np.ndarray) -> "Library":
        H = tex[0, :8].astype(np.float64)
        h = {
            "nSeq": int(H[0, 1]), "nSnap": int(H[0, 2]), "tileNY": int(H[0, 3]),
            "tileNX": int(H[1, 0]), "dtSnap": H[1, 1], "qBox": H[1, 2], "rho1": H[1, 3],
            "life": H[2, 0], "spin": H[2, 1], "hOverR": H[2, 2], "rIscoM": H[2, 3],
            "nR": int(H[3, 0]), "rNormMin": H[3, 1], "rNormMax": H[3, 2], "nS": int(H[3, 3]),
            "zMax": H[4, 0], "sMax": H[4, 1], "nW": int(H[4, 2]), "nF": int(H[4, 3]),
            "rowRadial": int(H[5, 0]), "rowInverse": int(H[5, 1]), "rowLnM": int(H[5, 2]), "rowLib": int(H[5, 3]),
            "boxLx": H[6, 0], "boxLy": H[6, 1], "blocksPerRow": int(H[6, 2]),
            "rowWrap": int(H[7, 0]), "marginal": int(H[7, 1]), "rowQuantile": int(H[7, 2]), "nQ": int(H[7, 3]),
        }
        def lin(row, n):
            flat = tex[row:row + (n + TEX_W - 1) // TEX_W].reshape(-1, 4)
            return flat[:n].astype(np.float64)
        rad = lin(h["rowRadial"], h["nR"])
        inv = lin(h["rowInverse"], h["nS"])
        lnm = quantile = None
        if h["marginal"] == 0:
            lnm = lin(h["rowLnM"], h["nSeq"] * (h["nSnap"] - 1) * h["nW"] * h["nF"])[:, 0].reshape(
                h["nSeq"], h["nSnap"] - 1, h["nF"], h["nW"])
        else:
            quantile = lin(h["rowQuantile"], h["nQ"])[:, 0]
        nx, ny, bpr = h["tileNX"], h["tileNY"], h["blocksPerRow"]
        snaps = np.empty((h["nSeq"], h["nSnap"], ny, nx))
        for g in range(h["nSeq"] * h["nSnap"]):
            bx, by = g % bpr, g // bpr
            y0 = h["rowLib"] + by * ny
            snaps[g // h["nSnap"], g % h["nSnap"]] = tex[y0:y0 + ny, bx * nx:(bx + 1) * nx, 0]
        wrap = lin(h["rowWrap"], h["nSeq"] * h["nSnap"])[:, 0].reshape(h["nSeq"], h["nSnap"])
        return Library(h, rad[:, 0], inv[:, 0], inv[:, 1], lnm, snaps, wrap, quantile)


def _interp_table(table, u):
    """Linear interpolation, u in [0, 1] mapped onto table indices (clamped)."""
    n = table.shape[0]
    x = np.clip(u, 0.0, 1.0) * (n - 1)
    i0 = np.minimum(np.floor(x).astype(int), n - 2)
    f = x - i0
    return table[i0] * (1 - f) + table[i0 + 1] * f


def _ut(r, a):
    return (r ** 1.5 + a) / np.sqrt(r ** 3 - 3 * r ** 2 + 2 * a * r ** 1.5)


def sheared_ln_bilinear(snaps, wrap, ny, nx, seq, snap, fy, fx):
    """ln of the bilinear F sample at tile fraction (fy, fx), fx in [0, 2): columns
    beyond the box edge are read through F(x + Lx, y) = F(x, y + wrap * Ly)."""
    x = fx * nx - 0.5
    x0 = np.floor(x).astype(int)
    tx = x - x0
    def column(i):
        k = np.floor_divide(i, nx)                       # -1, 0 or 1 box periods
        y = (fy + k * wrap[seq, snap]) * ny - 0.5
        y0 = np.floor(y).astype(int)
        ty = y - y0
        ic = i - k * nx
        return ((1 - ty) * snaps[seq, snap, np.mod(y0, ny), ic]
                + ty * snaps[seq, snap, np.mod(y0 + 1, ny), ic])
    return np.log((1 - tx) * column(x0) + tx * column(x0 + 1))


def _ln_bilinear(L: Library, seq, snap, fy, fx):
    return sheared_ln_bilinear(L.snaps, L.wrap, L.h["tileNY"], L.h["tileNX"], seq, snap, fy, fx)


def _lnm(L: Library, w, f, seq, n0):
    nW, nF = L.h["nW"], L.h["nF"]
    xw = np.clip(w, 0, 1) * (nW - 1)
    xf = np.clip(f, 0, 1) * (nF - 1)
    iw = np.minimum(np.floor(xw).astype(int), nW - 2)
    jf = np.minimum(np.floor(xf).astype(int), nF - 2)
    a, b = xw - iw, xf - jf
    T = L.lnm
    return ((1 - a) * (1 - b) * T[seq, n0, jf, iw] + a * (1 - b) * T[seq, n0, jf, iw + 1]
            + (1 - a) * b * T[seq, n0, jf + 1, iw] + a * b * T[seq, n0, jf + 1, iw + 1])


def reference_blend(L: Library, r_norm, phi, t):
    """Window blend (sum w v, sum lnM) at (rNorm, phi, BL time t in M); lnM sum is 0 for v2."""
    h = L.h
    r_norm = np.asarray(r_norm, dtype=np.float64)
    phi = np.asarray(phi, dtype=np.float64)
    t = np.broadcast_to(np.asarray(t, dtype=np.float64), r_norm.shape)
    a = h["spin"]; T = h["life"]; dt = h["dtSnap"]; q = h["qBox"]; rho1 = h["rho1"]
    Lx, Ly = h["boxLx"], h["boxLy"]
    usable = (h["nSnap"] - 1) * dt - T
    s = _interp_table(L.radial_s, (r_norm - h["rNormMin"]) / (h["rNormMax"] - h["rNormMin"]))
    om_row = 1.0 / (np.maximum(2 * r_norm, h["rIscoM"]) ** 1.5 + a)
    acc = np.zeros_like(r_norm)
    lnn = np.zeros_like(r_norm)
    for db in (0, -1):
        n = np.floor(2 * s).astype(np.int64) + db
        su = s - 0.5 * n
        sc = np.clip((0.5 * n + 0.5) / h["sMax"], 0, 1)
        rc = _interp_table(L.inv_r, sc)
        dphi_tile = _interp_table(L.inv_dphi, sc)
        nphi = np.maximum(np.round(TWO_PI / dphi_tile), 1.0)
        dphi = TWO_PI / nphi
        rcm = np.maximum(2 * rc, h["rIscoM"])
        om_c = 1.0 / (rcm ** 1.5 + a)
        beta = rcm ** -1.5 / _ut(rcm, a)
        ws = np.sin(math.pi * su)
        tau = beta * t
        for de in (0, -1):
            e = np.floor(tau / (0.5 * T)).astype(np.int64) + de
            st = (tau - e * 0.5 * T) / T
            wt = np.sin(math.pi * st)
            tb = e * 0.5 * T / beta
            row_off = hash01(n, e, -1, 1) * dphi
            ang = phi - om_c * tb - om_row * (t - tb) - row_off
            pp = np.mod(ang, TWO_PI) / dphi
            for dk in (0, -1):
                k = np.floor(2 * pp).astype(np.int64) + dk
                sp = pp - 0.5 * k
                kk = np.mod(k, (2 * nphi).astype(np.int64))
                wp = np.sin(math.pi * sp)
                seq = np.minimum(np.floor(hash01(n, e, kk, 4) * h["nSeq"]).astype(int), h["nSeq"] - 1)
                shift = hash01(n, e, kk, 2)
                start = hash01(n, e, kk, 3) * usable
                xshift = hash01(n, e, kk, 5)
                tau_rel = st * T
                fxc = su + xshift                                # content column fraction in [0, 2)
                x = (fxc - 0.5) * Lx
                ybox = sp + shift - q * x * tau_rel / Ly
                idx = (start + tau_rel) / dt
                n0 = np.clip(np.floor(idx).astype(int), 0, h["nSnap"] - 2)
                f = np.clip(idx - n0, 0.0, 1.0)
                va = _ln_bilinear(L, seq, n0, np.mod(ybox + q * x * f * dt / Ly, 1.0), fxc)
                vb = _ln_bilinear(L, seq, n0 + 1, np.mod(ybox - q * x * (1 - f) * dt / Ly, 1.0), fxc)
                v = ((1 - f) * va + f * vb) / np.sqrt((1 - f) ** 2 + f ** 2 + 2 * f * (1 - f) * rho1)
                w = ws * wt * wp
                acc += w * v
                if h["marginal"] == 0:
                    lnn += _lnm(L, w, f, seq, n0)
    return acc, lnn


def reference_ln_f(L: Library, r_norm, phi, t):
    """ln F at (rNorm, phi, BL time t in M). Vectorised; mirrors disk_mri_mosaic_time_ln_f."""
    acc, lnn = reference_blend(L, r_norm, phi, t)
    if L.h["marginal"] == 0:
        return np.clip(acc - lnn, -6.0, 6.0)
    zmax = L.h["zMax"]
    return np.clip(_interp_table(L.quantile, (acc + zmax) / (2.0 * zmax)), -6.0, 6.0)


# ---------------------------------------------------------------- build
def load_sequences(specs, flux_floor=math.exp(-6.0)):
    seqs, sources, geom = [], [], None
    for spec in specs:
        d, omin, omax = spec.rsplit(":", 2)
        omin, omax = float(omin), float(omax)
        files = sorted(glob.glob(os.path.join(d, "flux", "flux.*.npz"))) or sorted(glob.glob(os.path.join(d, "*.npz")))
        seq, ts = [], []
        for p in files:
            z = np.load(p)
            orbit = float(z["t"]) / TWO_PI
            F = np.asarray(z["F"], dtype=np.float64)
            if not (omin <= orbit < omax) or not np.all(np.isfinite(F)) or F.mean() <= 0:
                continue
            l = np.log(np.maximum(F / F.mean(), flux_floor))
            seq.append(l - l.mean())
            ts.append(float(z["t"]))
            sources.append({"path": str(Path(p).resolve()), "sha256": sha256_file(Path(p)), "orbit": orbit})
            g = (tuple(np.asarray(z["origin"]).tolist()), tuple(np.asarray(z["spacing"]).tolist()), F.shape)
            if geom is None:
                geom = g
            elif g != geom:
                raise SystemExit(f"error: snapshot geometry differs in {p}")
        if len(seq) < 2:
            raise SystemExit(f"error: sequence {spec} has fewer than 2 snapshots")
        dts = np.diff(ts)
        seqs.append((np.array(seq), float(dts.mean()), float(dts.std()), np.array(ts)))
    n = min(len(s[0]) for s in seqs)
    dt = float(np.mean([s[1] for s in seqs]))
    # Output times jitter by up to one CFL step (~1 % of the cadence here).
    if any(abs(s[1] - dt) > 1e-2 * dt or s[2] > 2e-2 * dt for s in seqs):
        raise SystemExit("error: sequences need one common, uniform snapshot cadence")
    origin, spacing, shape = geom
    times = np.array([s[3][:n] for s in seqs])
    return np.array([s[0][:n] for s in seqs]), dt, origin, spacing, shape, sources, times


def shear_corr(seqs, dt, q, lx, ly):
    ny, nx = seqs.shape[2:]
    ky = np.fft.fftfreq(ny, d=ly / ny) * TWO_PI
    x = (np.arange(nx) + 0.5) / nx * lx - lx / 2
    ph = np.exp(1j * ky[:, None] * q * x[None, :] * dt)
    c = []
    for s in seqs:
        for k in range(len(s) - 1):
            a = np.real(np.fft.ifft(np.fft.fft(s[k], axis=0) * ph, axis=0))
            b = s[k + 1]
            c.append((a * b).mean() / np.sqrt((a * a).mean() * (b * b).mean()))
    return float(np.mean(c))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seq", nargs="+", required=True, help="DIR:ORBIT_MIN:ORBIT_MAX, one uniform-cadence sequence each")
    ap.add_argument("--source-provenance", required=True)
    ap.add_argument("--box-q", type=float, required=True, help="shear parameter q of the source boxes")
    ap.add_argument("--kerr-spin", type=float, required=True)
    ap.add_argument("--h-over-r", type=float, required=True)
    ap.add_argument("--tile-lx-h", type=float, default=2.0)
    ap.add_argument("--tile-ly-h", type=float, default=4.0)
    ap.add_argument("--rmin", type=float, required=True, help="inner radius in r_s")
    ap.add_argument("--rmax", type=float, required=True, help="outer radius in r_s")
    ap.add_argument("--life-orbits", type=float, required=True, help="placement life T in box orbits")
    ap.add_argument("--table-rows", type=int, default=4096)
    ap.add_argument("--lnm-grid", type=int, default=2,
                    help="quadrature points per texel and axis for the lnM table")
    ap.add_argument("--flux-floor", type=float, default=math.exp(-6.0),
                    help="floor on F/<F> before the log (default e^-6, the renderer's lnF clamp: cells with "
                         "zero cooling flux render at the lower T_eff clamp either way)")
    ap.add_argument("--marginal", choices=("anamorphosis", "ln"), default="anamorphosis",
                    help="anamorphosis: v2, per-map normal scores + source quantile table (default); "
                         "ln: v1, ln F blend with the lnM expectation table")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    v2 = a.marginal == "anamorphosis"
    contract = CONTRACT_V2 if v2 else CONTRACT_V1
    K = _kerr()

    seqs, dt, origin, spacing, shape, sources, times = load_sequences(a.seq, a.flux_floor)
    n_seq, n_snap, ny, nx = seqs.shape
    lx, ly = nx * spacing[0], ny * spacing[1]
    life = a.life_orbits * TWO_PI
    if life > (n_snap - 1) * dt:
        print(f"error: life {life:.3f} exceeds sequence span {(n_snap - 1) * dt:.3f}", file=sys.stderr)
        return 2
    if v2:
        # target: pooled source ln F with every map normalised to E[F] = 1
        l_e = seqs - np.log(np.exp(seqs).mean(axis=(2, 3), keepdims=True))
        q_src = np.sort(l_e.ravel())
        seqs = np.stack([np.stack([normal_scores(m) for m in sq]) for sq in seqs])
    rho1 = shear_corr(seqs, dt, a.box_q, lx, ly)
    wrap = np.mod(a.box_q * lx * times / ly, 1.0)
    Fsn = np.exp(seqs)

    # radial tables (V1.4 Kerr mapping)
    nR = nS = a.table_rows
    r = np.linspace(a.rmin, a.rmax, nR)
    fu, fp, _ = K.tile_scale_factors(2.0 * r, a.kerr_spin)
    du_tile = a.tile_lx_h * a.h_over_r * fu
    u = np.log(r)
    s = np.concatenate([[0.0], np.cumsum(0.5 * (1 / du_tile[1:] + 1 / du_tile[:-1]) * np.diff(u))])
    dphi_tile = a.tile_ly_h * a.h_over_r * fp
    s_grid = np.linspace(0.0, s[-1], nS)
    inv_r = np.interp(s_grid, s, r)
    inv_dphi = np.interp(s_grid, s, dphi_tile)

    # lnM(w | seq, n0, f): deterministic midpoint quadrature over tile position.
    # fy is uniform; the content column fx = su + xshift has the triangular
    # density of a sum of two uniforms on [0, 2).
    nW, nF = (0, 0) if v2 else (33, 9)
    gy, gx = a.lnm_grid * ny, 2 * a.lnm_grid * nx
    qy = (np.arange(gy) + 0.5) / gy
    qx = 2.0 * (np.arange(gx) + 0.5) / gx
    fy = np.repeat(qy, gx)
    fx = np.tile(qx, gy)
    wq = 1.0 - np.abs(fx - 1.0)
    wq /= wq.sum()
    xx = (fx - 0.5) * lx
    ws = np.linspace(0, 1, nW)
    lnm = np.empty((n_seq, n_snap - 1, nF, nW))
    for sqi in range(0 if v2 else n_seq):
        sq = np.full(fy.size, sqi)
        for n0 in range(n_snap - 1):
            for j, f in enumerate(np.linspace(0, 1, nF)):
                va = sheared_ln_bilinear(Fsn, wrap, ny, nx, sq, np.full(fy.size, n0),
                                         np.mod(fy + a.box_q * xx * f * dt / ly, 1.0), fx)
                vb = sheared_ln_bilinear(Fsn, wrap, ny, nx, sq, np.full(fy.size, n0 + 1),
                                         np.mod(fy - a.box_q * xx * (1 - f) * dt / ly, 1.0), fx)
                v = ((1 - f) * va + f * vb) / math.sqrt((1 - f) ** 2 + f ** 2 + 2 * f * (1 - f) * rho1)
                lnm[sqi, n0, j] = np.log(np.exp(np.outer(ws, v)) @ wq)

    # texture layout
    bpr = TEX_W // nx
    lib_rows = ((n_seq * n_snap + bpr - 1) // bpr) * ny
    rows_for = lambda n: (n + TEX_W - 1) // TEX_W
    row_radial = 1
    row_inverse = row_radial + rows_for(nR)
    row_lnm = 0 if v2 else row_inverse + rows_for(nS)
    row_q = row_inverse + rows_for(nS) if v2 else 0
    n_q = N_QUANTILE if v2 else 0
    row_wrap = (row_q + rows_for(n_q)) if v2 else (row_lnm + rows_for(lnm.size))
    row_lib = row_wrap + rows_for(n_seq * n_snap)
    tex_h = row_lib + lib_rows
    tex = np.zeros((tex_h, TEX_W, 4), np.float32)
    r_isco_m = K.r_isco(a.kerr_spin)
    header = [
        (4.0, n_seq, n_snap, ny), (nx, dt, a.box_q, rho1), (life, a.kerr_spin, a.h_over_r, r_isco_m),
        (nR, a.rmin, a.rmax, nS), (Z_MAX if v2 else 0.0, s[-1], nW, nF), (row_radial, row_inverse, row_lnm, row_lib),
        (lx, ly, bpr, 0.0), (row_wrap, 1.0 if v2 else 0.0, row_q, n_q),
    ]
    tex[0, :8] = np.array(header, np.float32)

    def put(row, vals):
        flat = tex[row:row + rows_for(len(vals))].reshape(-1, 4)
        flat[:len(vals)] = vals

    put(row_radial, np.stack([s, 0 * s, 0 * s, 0 * s], 1))
    put(row_inverse, np.stack([inv_r, inv_dphi, 0 * inv_r, 0 * inv_r], 1))
    if not v2:
        lv = lnm.reshape(-1)
        put(row_lnm, np.stack([lv, 0 * lv, 0 * lv, 0 * lv], 1))
    wv = wrap.reshape(-1)
    put(row_wrap, np.stack([wv, 0 * wv, 0 * wv, 0 * wv], 1))
    for g in range(n_seq * n_snap):
        bx, by = g % bpr, g // bpr
        y0 = row_lib + by * ny
        tex[y0:y0 + ny, bx * nx:(bx + 1) * nx, 0] = np.exp(seqs[g // n_snap, g % n_snap])
        tex[y0:y0 + ny, bx * nx:(bx + 1) * nx, 3] = 1.0

    # self-check: the float32 texture round-trips through the reader
    L = Library.from_texture(tex)
    assert L.h["nSnap"] == n_snap and L.h["rowLib"] == row_lib and L.h["blocksPerRow"] == bpr
    calib = {}
    if v2:
        # blend moments on a deterministic probe, then Q(z) = Qsrc(Phi((z - mu) / sigma))
        crng = np.random.default_rng(11)
        cr = crng.uniform(max(a.rmin, K.r_isco(a.kerr_spin) / 2), a.rmax, 400000)
        acc, _ = reference_blend(L, cr, crng.uniform(0, TWO_PI, cr.size), crng.uniform(0, 5000.0, cr.size))
        mu, sigma = float(acc.mean()), float(acc.std())
        z = np.linspace(-Z_MAX, Z_MAX, n_q)
        pz = norm_cdf((z - mu) / sigma)
        qv = np.interp(pz * (q_src.size - 1), np.arange(q_src.size), q_src)
        put(row_q, np.stack([qv, 0 * qv, 0 * qv, 0 * qv], 1))
        L = Library.from_texture(tex)
        calib = {"blendMean": mu, "blendSd": sigma, "calibrationPoints": int(cr.size),
                 "sourceLnFQuantiles": {str(k): float(np.quantile(q_src, k)) for k in (1e-4, 1e-3, 0.01, 0.5, 0.99, 0.999)}}
    probe_rng = np.random.default_rng(7)
    pr = probe_rng.uniform(max(a.rmin, K.r_isco(a.kerr_spin) / 2), min(a.rmax, 8.0), 20000)
    pphi = probe_rng.uniform(0, TWO_PI, pr.size)
    pt = probe_rng.uniform(0, 2000.0, pr.size)
    lnf = reference_ln_f(L, pr, pphi, pt)
    stats = {"probeMeanF": float(np.exp(lnf).mean()), "probeSdLnF": float(lnf.std()),
             "probeClampFraction": float(np.mean(np.abs(lnf) >= 6.0)), **calib}

    out = Path(a.out)
    tex.tofile(out)
    sidecar = {
        "contract": contract,
        "schemaVersion": 1,
        "model": MODEL,
        "width": TEX_W,
        "height": tex_h,
        "format": "float4",
        "layout": ("header/radial/inverse/quantile/wrap/library" if v2 else "header/radial/inverse/lnM/library")
                  + " (see build_mri_mosaic_time_library.py)",
        "rNormMin": a.rmin,
        "rNormMax": a.rmax,
        "atlasSHA256": sha256_file(out),
        "scientificPromotion": False,
        "arbitraryNoiseInjected": False,
        "scientificLabel": "time-evolving local-realization mosaic of high-cadence shearing-box cooling-flux "
                           "sequences; one-point, local two-point and temporal statistics of the boxes, "
                           "not a global disk simulation",
        "mapping": {
            "contract": contract,
            "kerrSpin": a.kerr_spin,
            "hOverR": a.h_over_r,
            "tileLxH": a.tile_lx_h,
            "tileLyH": a.tile_ly_h,
            "tileScale": "kerr-relativistic-local-box-v1",
            "boxQ": a.box_q,
            "lifeBoxTime": life,
            "snapshotDtBoxTime": dt,
            "adjacentShearCompensatedCorrelation": rho1,
            "normalization": ("anamorphosis: ln F = Q(sum w g), g = per-map normal scores, "
                              "Q(z) = Qsrc(Phi((z - mu) / sigma)), Qsrc = pooled source ln F quantiles at E[F] = 1"
                              if v2 else "expectation: ln F = sum w v - sum ln M(w | seq, n0, f)"),
            "marginal": a.marginal,
            "windows": "sin, half overlap in s, phi (Lagrangian) and tau",
            "radialContentShift": "random per placement, through the shearing-periodic boundary",
            "sequences": n_seq,
            "snapshotsPerSequence": n_snap,
            "kerrParamsSHA256": sha256_file(KERR_PATH),
        },
        "statistics": stats,
        "sourceProvenance": json.loads(Path(a.source_provenance).read_text()),
        "sources": sources,
        "builder": {
            "name": "build_mri_mosaic_time_library.py",
            "scriptSHA256": sha256_file(Path(__file__).resolve()),
            "config": {k: v for k, v in vars(a).items() if k != "out"},
        },
    }
    Path(str(out) + ".json").write_text(json.dumps(sidecar, indent=1) + "\n")
    print(json.dumps({"width": TEX_W, "height": tex_h, "sequences": n_seq, "snapshots": n_snap,
                      "rho1": rho1, **stats}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
