#!/usr/bin/env python3
"""Characterize mosaic-time statistics on a library with any number of sequences
(unscored; gate design input).  With one sequence it reproduces char_mode4.py.

usage: char_mode4_ms.py WORKTREE LIBRARY OUT_JSON [--guards]
"""
import sys, json, math, glob, time
import numpy as np
WT, LIB, OUT = sys.argv[1:4]
DO_GUARDS = "--guards" in sys.argv
sys.path.insert(0, WT + "/Blackhole/scripts")
import build_mri_mosaic_time_library as B
tex = np.fromfile(LIB, np.float32).reshape(-1, 4096, 4)
L = B.Library.from_texture(tex)
h = L.h; side = json.load(open(LIB + ".json"))
res = {}
TWO_PI = 2 * math.pi
a = h["spin"]; q = h["qBox"]; Lx, Ly = h["boxLx"], h["boxLy"]; dt = h["dtSnap"]; T = h["life"]
r_isco_rs = h["rIscoM"] / 2

# --- A. shearing-periodic wrap sign on every snapshot
nSeq = h["nSeq"]; ny, nx = L.snaps.shape[2:]
cm, cp = [], []
for s_ in range(nSeq):
    l = np.log(L.snaps[s_])
    for n in range(l.shape[0]):
        k = int(round(L.wrap[s_, n] * ny))
        a_, b_ = l[n][:, -1], l[n][:, 0]
        cm.append(np.corrcoef(a_, np.roll(b_, -k))[0, 1]); cp.append(np.corrcoef(a_, np.roll(b_, k))[0, 1])
# column x_max + dx continues column 0 read at y + wrap: F(x+Lx, y) = F(x, y + wrap Ly)
# i.e. col_last(y) ~ col0 shifted by the wrap of one cell less; report both signs
res["wrapSign"] = {"corrConvention": [float(min(cm)), float(np.median(cm))], "corrOpposite": [float(min(cp)), float(np.median(cp))]}

# --- B. lnM table vs independent Monte Carlo (random positions, other seed) and finer quadrature
rng = np.random.default_rng(999); M = 400_000
F = L.snaps; nS = h["nSnap"]; rho1 = h["rho1"]
worst = 0.0
V2 = h.get("marginal", 0) == 1
for s_, n0 in [] if V2 else [(s_, n0) for s_ in range(nSeq) for n0 in (0, 12, 24, 36, nS - 2)]:
    fy = rng.uniform(size=M); fx = rng.uniform(size=M) + rng.uniform(size=M); xx = (fx - 0.5) * Lx
    sq = np.full(M, s_); nn = np.full(M, n0)
    for j, f in enumerate(np.linspace(0, 1, h["nF"])):
        va = B.sheared_ln_bilinear(F, L.wrap, ny, nx, sq, nn, np.mod(fy + q * xx * f * dt / Ly, 1), fx)
        vb = B.sheared_ln_bilinear(F, L.wrap, ny, nx, sq, nn + 1, np.mod(fy - q * xx * (1 - f) * dt / Ly, 1), fx)
        v = ((1 - f) * va + f * vb) / math.sqrt((1 - f) ** 2 + f ** 2 + 2 * f * (1 - f) * rho1)
        for i, w in enumerate(np.linspace(0, 1, h["nW"])):
            worst = max(worst, abs(math.log(np.mean(np.exp(w * v))) - L.lnm[s_, n0, j, i]))
res["lnMIndependentMaxAbs"] = None if V2 else worst
sdq = np.log(F).std(axis=(2, 3))
res["perSnapshotSdLnF"] = [float(sdq.min()), float(sdq.max())]
res["perSequenceMeanSdLnF"] = [float(x) for x in sdq.mean(axis=1)]

# --- emulation of the temporal window structure (independent placements per epoch, no hash,
# no spatial windows): the expected one-point and temporal statistics of the synthesis
usable = (nS - 1) * dt - T
def emulate(lags_k, N=300_000, seed=11):
    g = np.random.default_rng(seed)
    P = {e: dict(start=g.uniform(0, usable, N), shift=g.uniform(size=N),
                 fxc=g.uniform(size=N) + g.uniform(size=N)) for e in range(-1, 8)}
    if nSeq > 1:  # the shader's hash key 4: one sequence per placement, uniform
        for e in P: P[e]["seq"] = np.minimum((g.uniform(size=N) * nSeq).astype(int), nSeq - 1)
    sp = g.uniform(size=N)
    def contrib(e, tr):
        p = P[e]; x = (p["fxc"] - 0.5) * Lx; ybox = sp + p["shift"] - q * x * tr / Ly; idx = (p["start"] + tr) / dt
        n0 = np.clip(np.floor(idx).astype(int), 0, nS - 2); f = np.clip(idx - n0, 0, 1); z = p.get("seq", np.zeros(N, int))
        va = B._ln_bilinear(L, z, n0, np.mod(ybox + q * x * f * dt / Ly, 1), p["fxc"])
        vb = B._ln_bilinear(L, z, n0 + 1, np.mod(ybox - q * x * (1 - f) * dt / Ly, 1), p["fxc"])
        return ((1 - f) * va + f * vb) / np.sqrt((1 - f) ** 2 + f ** 2 + 2 * f * (1 - f) * rho1), f, n0, z
    def field(tau):
        out = np.zeros(N); E = np.floor(tau / (T / 2)).astype(int)
        for de in (0, -1):
            e = E + de; st = (tau - e * T / 2) / T; w = np.sin(np.pi * st)
            for ee in np.unique(e):
                m = e == ee; v, f, n0, z = contrib(int(ee), st * T)
                out[m] += w[m] * v[m] - (0.0 if V2 else B._lnm(L, w[m], f[m], z[m], n0[m]))
        if V2:
            zm = h["zMax"]; out = np.clip(B._interp_table(L.quantile, (out + zm) / (2 * zm)), -6.0, 6.0)
        return out
    tau0 = g.uniform(0, T / 2, N) + T / 2
    A = field(tau0); out = {"sdLnF": float(A.std()), "lnMeanF": float(np.log(np.exp(A).mean())), "acf": {}}
    for k in lags_k:
        Bv = field(tau0 + k * dt); a_ = A - A.mean(); b_ = Bv - Bv.mean()
        out["acf"][k] = float((a_ * b_).mean() / math.sqrt((a_ * a_).mean() * (b_ * b_).mean()))
    return out
LAGS = (1, 2, 3, 5, 8, 12)
emu = emulate(LAGS)
res["emulation"] = {"sdLnF": emu["sdLnF"], "lnMeanF": emu["lnMeanF"], "acf": {str(k): v for k, v in emu["acf"].items()}}

# --- C. one-point statistics by radius over (phi, t)
rng = np.random.default_rng(5)
bins = [(r_isco_rs * 1.05, 1.5), (1.5, 2.5), (2.5, 4.0), (4.0, 8.0), (8.0, 20.0)]
one = []
for lo, hi in bins:
    N = 400_000
    r = rng.uniform(lo, hi, N); ph = rng.uniform(0, TWO_PI, N); t = rng.uniform(0, 5000, N)
    lf = B.reference_ln_f(L, r, ph, t)
    Fm = np.exp(lf)
    one.append({"r": [lo, hi], "lnMeanF": float(np.log(Fm.mean())), "seLnMeanF": float(Fm.std() / Fm.mean() / math.sqrt(N)),
                "sdLnF": float(lf.std()), "skewLnF": float((((lf - lf.mean()) / lf.std()) ** 3).mean()),
                "teffQ": [float(v) for v in np.quantile(np.clip(np.exp(lf / 4), math.exp(-1.5), math.exp(1.5)), [1e-4, 1e-3, 0.01, 0.5, 0.99, 0.999])],
                "clampFraction": float(np.mean(np.abs(lf) >= 6)), "teffClampFraction": float(np.mean(np.abs(lf) / 4 >= 1.5))})
res["onePoint"] = one

# --- D. comoving temporal ACF vs the emulation; SE from 8 groups of origins
acf = []
for r0 in (1.5, 3.0, 6.0):
    rM = 2 * r0; om = 1 / (rM ** 1.5 + a); beta = rM ** -1.5 / B._ut(rM, a)
    ph0 = np.linspace(0, TWO_PI, 2048, endpoint=False) + 0.37
    # origins 3 lives apart plus a golden-ratio fraction of a life, so the
    # epoch-window phase is sampled uniformly at every radius
    ii = np.arange(0, 160); t0s = (3 * ii + np.mod(ii * 0.6180339887, 1.0)) * (T / beta)
    rows = []
    base = {t0: B.reference_ln_f(L, np.full(ph0.size, r0), ph0 + om * t0, t0) for t0 in t0s}
    for k in LAGS:
        lagBL = k * dt / beta
        lag = {t0: B.reference_ln_f(L, np.full(ph0.size, r0), ph0 + om * (t0 + lagBL), t0 + lagBL) for t0 in t0s}
        def corr(ts):
            A_ = np.concatenate([base[t] for t in ts]); B_ = np.concatenate([lag[t] for t in ts])
            A_ = A_ - A_.mean(); B_ = B_ - B_.mean()
            return float((A_ * B_).mean() / math.sqrt((A_ * A_).mean() * (B_ * B_).mean()))
        groups = [corr(t0s[g::8]) for g in range(8)]
        rows.append({"lagOrbits": k * dt / TWO_PI, "mosaic": corr(t0s), "se": float(np.std(groups, ddof=1) / math.sqrt(8)),
                     "emulation": emu["acf"][k]})
    acf.append({"rRs": r0, "rows": rows})
res["comovingACF"] = acf

# --- F. ring-mean ln F over time (reported)
rr = np.array([1.5, 3.0, 6.0]); phs = np.linspace(0, TWO_PI, 8192, endpoint=False)
ring = {}
for r0 in rr:
    vals = [math.log(np.exp(B.reference_ln_f(L, np.full(phs.size, r0), phs, t)).mean()) for t in np.arange(0, 3000, 25.0)]
    ring[str(r0)] = {"mean": float(np.mean(vals)), "sdOverTime": float(np.std(vals))}
res["ringMeanLnF"] = ring

# --- E. periodicity guards on time slices + negative control
if DO_GUARDS:
    sys.path.insert(0, WT + "/scripts"); import mri_morphology_metrics as MM
    import kerr_local_box_params as K
    H, W = 1536, 4096
    r = np.linspace(0.5, 30.0, H); phi = np.arange(W) / (W - 1) * TWO_PI
    hr = side["mapping"]["hOverR"]
    fu, fp, _ = K.tile_scale_factors(2 * r, a)
    du = 2.0 * hr * fu; u = np.log(r)
    s_rows = np.concatenate([[0.0], np.cumsum(0.5 * (1 / du[1:] + 1 / du[:-1]) * np.diff(u))])
    dphi_rows = 4.0 * hr * fp
    gm = {"r0": float(np.sqrt(0.5 * 30)), "hOverR": hr, "hPower": 0.0, "lxH": 2.0, "lyH": 4.0,
          "tileCoordinateRows": s_rows.tolist(), "predictedBoxModeRows": (2 * np.pi / dphi_rows).tolist()}
    def slice_(t):
        out = np.empty((H, W))
        for i0 in range(0, H, 64):
            rr_ = np.repeat(r[i0:i0 + 64, None], W, 1); pp = np.broadcast_to(phi, rr_.shape)
            out[i0:i0 + 64] = B.reference_ln_f(L, rr_.ravel(), pp.ravel(), t).reshape(rr_.shape)
        return out
    g = []
    for t in (0.0, 1234.5):
        t1 = time.time(); f = slice_(t)
        m = MM.high_order_periodicity_metrics(f, r, gm); fail = MM.high_order_failures(m, "mosaic-time")
        g.append({"t": t, "failures": fail, "seconds": time.time() - t1})
    real_hash = B.hash01
    B.hash01 = lambda *k: np.zeros(np.broadcast(*[np.asarray(x) for x in k]).shape)
    f = slice_(0.0); B.hash01 = real_hash
    m = MM.high_order_periodicity_metrics(f, r, gm); cf = MM.high_order_failures(m, "control")
    res["guards"] = {"slices": g, "controlFailures": cf}
json.dump(res, open(OUT, "w"), indent=1)
print(json.dumps(res, indent=1))
