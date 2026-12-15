#!/usr/bin/env python3
"""v2 extra characterization: D2' (scores + quantile table independent recomputation) and
S2b (one-point marginal vs source; v1 control).  usage: char_v2_extra.py WT LIB_V2 LIB_V1CONTROL OUT"""
import sys, json, math
import numpy as np
WT, LIB, LIBC, OUT = sys.argv[1:5]
sys.path.insert(0, WT + "/Blackhole/scripts"); import build_mri_mosaic_time_library as B
side = json.load(open(LIB + ".json")); floor = side["builder"]["config"]["flux_floor"]
L = B.Library.from_texture(np.fromfile(LIB, np.float32).reshape(-1, 4096, 4)); h = L.h
# --- independent source read (sidecar order), not the builder's loader
maps = []
for s in side["sources"]:
    F = np.asarray(np.load(s["path"])["F"], np.float64); maps.append(F / F.mean())
maps = np.array(maps).reshape(h["nSeq"], h["nSnap"], h["tileNY"], h["tileNX"])
l = np.log(np.maximum(maps, floor)); l -= l.mean(axis=(2, 3), keepdims=True)
lE = l - np.log(np.exp(l).mean(axis=(2, 3), keepdims=True))
res = {}
# D2a: stored values are the per-map normal scores (independent ranking: argsort twice, ties averaged by np.unique)
worst = 0.0
for i in range(h["nSeq"]):
    for j in range(h["nSnap"]):
        v = l[i, j].ravel(); u, inv, cnt = np.unique(v, return_inverse=True, return_counts=True)
        mid = np.cumsum(cnt) - (cnt + 1) / 2.0
        g = B.norm_ppf((mid[inv] + 0.5) / v.size).reshape(l[i, j].shape)
        worst = max(worst, float(np.abs(np.log(L.snaps[i, j]) - g).max()))
res["D2aScoresMaxAbs"] = worst
# D2b: quantile table vs independent calibration (seed 999) and independent Qsrc
rng = np.random.default_rng(999); n = 400000
r = rng.uniform(max(h["rNormMin"], h["rIscoM"] / 2), h["rNormMax"], n)
acc, _ = B.reference_blend(L, r, rng.uniform(0, 2 * math.pi, n), rng.uniform(0, 5000.0, n))
mu, sd = float(acc.mean()), float(acc.std()); stats = side["statistics"]
z = np.linspace(-h["zMax"], h["zMax"], h["nQ"]); qs = np.sort(lE.ravel())
# D2b: table from the independent Q_src with the builder's (mu, sigma), erfc-based Phi
p = np.array([0.5 * math.erfc(-((zz - stats["blendMean"]) / stats["blendSd"]) / math.sqrt(2.0)) for zz in z])
q_ind = np.interp(p * (qs.size - 1), np.arange(qs.size), qs)
res["D2b"] = {"tableMaxAbs": float(np.abs(L.quantile - q_ind).max())}
# D2c: calibration from the independent probe
res["D2c"] = {"builderMu": stats["blendMean"], "builderSd": stats["blendSd"], "independentMu": mu, "independentSd": sd,
              "absDeltaMu": abs(mu - stats["blendMean"]), "sdRatioMinus1": abs(sd / stats["blendSd"] - 1.0)}
# S2b: one-point marginal (T_eff factor quantiles, skew) vs source, per radius bin; v1 control on the same maps
QQ = [1e-3, 0.01, 0.5, 0.99, 0.999]
teff = lambda x: np.clip(np.exp(x / 4), math.exp(-1.5), math.exp(1.5))
src = lE.ravel(); res["source"] = {"teffQ": np.quantile(teff(src), QQ).tolist(), "skew": float((((src - src.mean()) / src.std()) ** 3).mean()),
                                   "floorFraction": float((maps < floor).mean())}
def marg(LL, seed=5):
    rng = np.random.default_rng(seed); out = []
    for lo, hi in [(LL.h["rIscoM"] / 2 * 1.05, 1.5), (1.5, 2.5), (2.5, 4.0), (4.0, 8.0), (8.0, 20.0)]:
        N = 400000; x = B.reference_ln_f(LL, rng.uniform(lo, hi, N), rng.uniform(0, 2 * math.pi, N), rng.uniform(0, 5000, N))
        tq = np.quantile(teff(x), QQ)
        out.append({"r": [lo, hi], "teffQ": tq.tolist(), "dQ": (tq - np.array(res["source"]["teffQ"])).tolist(),
                    "skew": float((((x - x.mean()) / x.std()) ** 3).mean()), "clamp": float((np.abs(x) >= 6).mean())})
    return out
res["S2b_v2"] = marg(L)
res["S2b_v1control"] = marg(B.Library.from_texture(np.fromfile(LIBC, np.float32).reshape(-1, 4096, 4)))
json.dump(res, open(OUT, "w"), indent=1)
print(json.dumps({k: v for k, v in res.items() if not k.startswith("S2b")}, indent=1))
for k in ("S2b_v2", "S2b_v1control"):
    print(k); [print("  r", [round(x, 2) for x in b["r"]], "dQ", [round(x, 4) for x in b["dQ"]], "skew %.3f clamp %.2g" % (b["skew"], b["clamp"])) for b in res[k]]
print("source", res["source"])
