#!/usr/bin/env python3
"""Compare Kerr thin-surface disk hits with pinned SIM5 ray by ray (external code).

Usage: benchmark_kerr_thin_surface_sim5.py <collisions.bin> <stride> [sim5_root]

Builds scripts/fixtures/sim5_kerr_disk_harness.c against a pinned SIM5 checkout
(commit 0234bfbc..., the one benchmark_nt_flux_sim5.py clones) with the same
minimal translation unit as benchmark_geodesic_trajectory_sim5.py (CUDA defined
only around sim5raytrace.c to select its portable helper).  Each sampled pixel's
launch is rebuilt in binary64 from the render metadata; SIM5 steps forward with
a future-directed k, so the backward ray is traced as its time reverse
(Kerr a -> -a, k^t -> -k^t, same spatial path).  Rays whose own SIM5 Carter
constant drifts by more than 1e-4 (SIM5's BL integrator near the horizon) are
reported separately.
"""
import sys, json, math, struct, subprocess, importlib.util, os, pathlib, tempfile
ROOT = pathlib.Path(__file__).resolve().parents[1]
SIM5 = pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else pathlib.Path("/private/tmp/sim5-blackhole-benchmark-clean")
BUILD = pathlib.Path(tempfile.gettempdir()) / "bh_sim5_kerr_disk_harness"
BUILD.mkdir(exist_ok=True)
(BUILD / "sim5config.h").write_bytes((SIM5 / "src/sim5config.h.default").read_bytes())
(BUILD / "sim5_minimal.c").write_text("""#include "src/sim5lib.h"
#include "src/mt19937/mt19937.c"
#include "src/sim5math.c"
#include "src/sim5utils.c"
#include "src/sim5integration.c"
#include "src/sim5interpolation.c"
#include "src/sim5distributions.c"
#include "src/sim5roots.c"
#include "src/sim5elliptic.c"
#include "src/sim5polyroots.c"
#define CUDA
#include "src/sim5raytrace.c"
#undef CUDA
#include "src/sim5kerr.c"
""")
HARNESS = BUILD / "sim5_kerr_disk_harness"
inc = ["-I", str(BUILD), "-I", str(SIM5), "-I", str(SIM5 / "src")]
subprocess.run(["clang", "-O3", "-std=gnu11", "-fgnu89-inline", "-fno-fast-math", *inc, "-c",
                str(BUILD / "sim5_minimal.c"), "-o", str(BUILD / "sim5lib.o")], check=True, capture_output=True)
subprocess.run(["clang", "-O3", "-std=gnu11", "-fno-fast-math", *inc,
                str(ROOT / "scripts/fixtures/sim5_kerr_disk_harness.c"), str(BUILD / "sim5lib.o"),
                "-lm", "-o", str(HARNESS)], check=True, capture_output=True)
spec = importlib.util.spec_from_file_location(
    "mref", str(ROOT / "scripts/validate_kerr_thin_surface_mino_reference.py"))
mref = importlib.util.module_from_spec(spec); spec.loader.exec_module(mref)

coll, stride = sys.argv[1], int(sys.argv[2])
m = json.load(open(coll + ".json"))
W, H, a = int(m["width"]), int(m["height"]), float(m["spin"])
ev, uo = m["observerEventBL"], m["observerFourVelocityBL"]
er, eu, eb = m["observerTetradRightBL"], m["observerTetradUpBL"], m["observerTetradBackBL"]
d = W / (2.0 * math.tan(float(m["fov"]) * math.pi / 360.0))
r0, th0 = ev[1], ev[2]
data = open(coll, "rb").read()
recs = [mref.REC.unpack_from(data, i*mref.REC.size) for i in range(len(data)//mref.REC.size)]
rin = mref.isco(a); rout = max(r[13]*2 for r in recs if r[3] == 1); rescape = 3*r0

def raise_cov(p, r, th):
    s2 = math.sin(th)**2; sig = r*r + a*a*math.cos(th)**2; dl = r*r - 2*r + a*a
    A = (r*r + a*a)**2 - a*a*dl*s2
    gtt, gtp = -A/(sig*dl), -2*a*r/(sig*dl)
    gpp = (dl - a*a*s2)/(sig*dl*s2)
    return (gtt*p[0] + gtp*p[3], dl/sig*p[1], p[2]/sig, gtp*p[0] + gpp*p[3])

rows, meta = [], []
for gy in range(stride//2, H, stride):
    for gx in range(stride//2, W, stride):
        x = gx + 0.5 - W/2; y = gy + 0.5 - H/2
        nn = math.sqrt(x*x + y*y + d*d); n = (x/nn, y/nn, -d/nn)
        q = [-uo[i] + n[0]*er[i] + n[1]*eu[i] + n[2]*eb[i] for i in range(4)]
        qc = mref.lower(q, r0, th0, a)
        s = sum(qc[i]*uo[i] for i in range(4)); qc = [c/s for c in qc]
        # make the covector exactly null in binary64 through p_r
        E, L = -qc[0], qc[3]
        u0 = math.cos(th0); s0 = math.sin(th0)
        Q = qc[2]**2 + u0*u0*(L*L/(s0*s0) - a*a*E*E)
        R = (E*(r0*r0 + a*a) - a*L)**2 - (r0*r0 - 2*r0 + a*a)*(Q + (L - a*E)**2)
        dl0 = r0*r0 - 2*r0 + a*a
        qc[1] = math.copysign(math.sqrt(max(R, 0.0))/dl0, qc[1])
        k = raise_cov(qc, r0, th0)
        # SIM5 steps forward in affine parameter with a future-directed k.  The
        # backward ray q is traced as its time reverse: t -> -t maps Kerr(a)
        # to Kerr(-a) with the same spatial path, so pass (-a, -q^t, q^i).
        rows.append(f"{-a!r} {r0!r} {th0!r} {ev[3]!r} {-k[0]!r} {k[1]!r} {k[2]!r} {k[3]!r} {rin!r} {rout!r} {rescape!r}")
        meta.append((gx, gy, qc, Q))
out = subprocess.run([str(HARNESS)], input="\n".join(rows) + "\n",
                     capture_output=True, text=True, check=True).stdout.split("\n")
names = {1: "disk", 2: "horizon", 3: "escape"}
conf, dr, dg, dmu, carter = {}, [], [], [], []
good = {'dr': [], 'dg': [], 'dmu': [], 'agree': 0, 'n': 0}
for (gx, gy, qc, Q), line in zip(meta, out):
    kind, rhit, steps, maxerr, cerr = line.split()
    rec = recs[gy*W + gx]; got = names.get(rec[3], str(rec[3]))
    conf[kind + "/" + got] = conf.get(kind + "/" + got, 0) + 1
    carter.append(abs(float(cerr)) if cerr != "nan" else 1.0)
    clean = carter[-1] < 1e-4
    if clean:
        good['n'] += 1; good['agree'] += (kind == got)
    if kind == "disk" and got == "disk":
        rr = float(rhit); g, mu = mref.emitter(rr, a, qc[0], qc[3], Q)
        dr.append(abs(rec[13]*2 - rr)/rr); dg.append(abs(rec[4] - g)/g); dmu.append(abs((-rec[11]-1) - mu))
        if clean:
            good['dr'].append(dr[-1]); good['dg'].append(dg[-1]); good['dmu'].append(dmu[-1])
tot = sum(conf.values()); agree = sum(v for k, v in conf.items() if k.split("/")[0] == k.split("/")[1])
print(f"spin={a} rays={tot} class agreement={agree/tot:.5f} confusion={conf}")
for lbl, v in (("rel dr", dr), ("rel dg", dg), ("abs dmu", dmu), ("SIM5 Carter rel err", carter)):
    q = mref.quantiles(v)
    print(f"  {lbl:20s} n={q['n']} median={q.get('median',0):.2e} p99={q.get('p99',0):.2e} max={q.get('max',0):.2e}")

print(f"  SIM5-clean rays (own Carter rel err < 1e-4): {good['n']} of {tot}, class agreement {good['agree']/max(good['n'],1):.5f}")
for lbl in ('dr', 'dg', 'dmu'):
    q = mref.quantiles(good[lbl])
    print(f"    clean {lbl:4s} n={q['n']} median={q.get('median',0):.2e} p99={q.get('p99',0):.2e} max={q.get('max',0):.2e}")
