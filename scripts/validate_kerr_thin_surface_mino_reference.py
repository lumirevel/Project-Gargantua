#!/usr/bin/env python3
"""Independent binary64 Mino-time reference for production Kerr thin-surface rays.

Compares a rendered CollisionInfo64 dump (render with --debug) pixel by pixel
on a stride grid: terminal class, disk-hit radius, redshift g and emission
angle mu.  Python standard library only.  This is an independent formulation
written for this repository, not an external code; external source checks
live in benchmark_nt_flux_sim5.py and the Blacklight/Gyoto/SIM5 benchmarks.


Formulation (deliberately unlike the renderer): Boyer-Lindquist Carter-
separated equations in Mino time tau, integrated in second-order form

    r''  = R'(r)/2,    R(r) = (E(r^2+a^2) - aL)^2 - Delta [Q + (L - aE)^2]
    u''  = -(Q + L^2 - a^2 E^2) u - 2 a^2 E^2 u^3,   u = cos(theta)

so radial and polar turning points need no sign bookkeeping.  The launch
covector is rebuilt in binary64 from the render metadata (observer event,
4-velocity, tetrad) and the pixel geometry, normalized to q.u_obs = 1, and
the radial velocity is set from R(r_obs) so the ray is exactly null in double.
Dormand-Prince 5(4) with rtol = atol = 1e-11; equatorial crossings are
refined by re-integrating the step at bisected sizes (no interpolation).
Disk: Keplerian prograde-with-the-flow emitter, Omega = 1/(r^1.5 + a),
g = 1/(u^t (q_t + Omega q_phi)), mu = sqrt(Q)/(r E_emit).
"""
import json, os, math, struct, sys, random

REC = struct.Struct("<IffI4f4f4f")

def isco(a):
    z1 = 1 + (1 - a*a) ** (1/3) * ((1 + a) ** (1/3) + (1 - a) ** (1/3))
    z2 = math.sqrt(3*a*a + z1*z1)
    return 3 + z2 - math.copysign(1, a) * math.sqrt((3 - z1) * (3 + z1 + 2*z2))

def bl_cov(r, th, a):
    s2 = math.sin(th) ** 2; c2 = math.cos(th) ** 2
    sig = r*r + a*a*c2; dl = r*r - 2*r + a*a
    gtt = -(1 - 2*r/sig); gtp = -2*a*r*s2/sig
    gpp = (r*r + a*a + 2*a*a*r*s2/sig) * s2
    return gtt, gtp, sig/dl, sig, gpp

def lower(q, r, th, a):
    gtt, gtp, grr, gthth, gpp = bl_cov(r, th, a)
    return (gtt*q[0] + gtp*q[3], grr*q[1], gthth*q[2], gtp*q[0] + gpp*q[3])

# Dormand-Prince 5(4)
C = [0, 1/5, 3/10, 4/5, 8/9, 1, 1]
A = [[], [1/5], [3/40, 9/40], [44/45, -56/15, 32/9],
     [19372/6561, -25360/2187, 64448/6561, -212/729],
     [9017/3168, -355/33, 46732/5247, 49/176, -5103/18656],
     [35/384, 0, 500/1113, 125/192, -2187/6784, 11/84]]
B5 = [35/384, 0, 500/1113, 125/192, -2187/6784, 11/84, 0]
B4 = [5179/57600, 0, 7571/16695, 393/640, -92097/339200, 187/2100, 1/40]

def dp_step(f, y, h, tol=1e-11):
    k = []
    for i in range(7):
        yi = [y[j] + h*sum(A[i][m]*k[m][j] for m in range(i)) for j in range(4)]
        k.append(f(yi))
    y5 = [y[j] + h*sum(B5[m]*k[m][j] for m in range(7)) for j in range(4)]
    y4 = [y[j] + h*sum(B4[m]*k[m][j] for m in range(7)) for j in range(4)]
    err = max(abs(y5[j] - y4[j]) / (tol + tol*max(abs(y[j]), abs(y5[j]))) for j in range(4))
    return y5, err

def trace(qcov, r0, th0, a, rin, rout, rescape, tol=1e-11):
    qt, qr, qth, qph = qcov
    E, L = -qt, qph
    u0 = math.cos(th0); s0 = math.sin(th0)
    Q = qth*qth + u0*u0*(L*L/(s0*s0) - a*a*E*E)
    K = Q + (L - a*E) ** 2
    A2 = Q + L*L - a*a*E*E
    def Rf(r): return (E*(r*r + a*a) - a*L) ** 2 - (r*r - 2*r + a*a) * K
    def f(y):
        r, vr, u, vu = y
        dR = 4*E*r*(E*(r*r + a*a) - a*L) - (2*r - 2)*K
        return [vr, 0.5*dR, vu, -A2*u - 2*a*a*E*E*u**3]
    dl0 = r0*r0 - 2*r0 + a*a
    vr0 = dl0 * qr                      # dr/dtau = Delta p_r
    Rr0 = Rf(r0)
    vr0 = math.copysign(math.sqrt(max(Rr0, 0.0)), vr0)   # exactly null in binary64
    vu0 = -s0 * qth                     # du/dtau = -sin(theta) p_theta
    y = [r0, vr0, u0, vu0]
    rplus = 1 + math.sqrt(1 - a*a)
    h = 1e-4 / max(abs(vr0), 1.0)
    for _ in range(400000):
        y1, err = dp_step(f, y, h, tol)
        if not (err <= 1.0):
            h *= max(0.1, 0.9 * err ** -0.25) if err == err else 0.1
            continue
        if (y[2] > 0) != (y1[2] > 0) and y1[2] != 0:
            lo, hi = 0.0, h          # refine the u = 0 crossing
            for _ in range(60):
                mid = 0.5*(lo + hi)
                ym, _e = dp_step(f, y, mid)
                if (ym[2] > 0) == (y[2] > 0): lo = mid
                else: hi = mid
            yc, _e = dp_step(f, y, 0.5*(lo + hi))
            rc = yc[0]
            if rin < rc < rout:
                return "disk", rc, E, L, Q
        y = y1
        if y[0] < rplus * (1 + 1e-6):
            return "horizon", y[0], E, L, Q
        if y[0] > rescape and y[1] > 0:
            return "escape", y[0], E, L, Q
        h *= min(5.0, 0.9 * max(err, 1e-12) ** -0.2)
    return "steplimit", y[0], E, L, Q

def emitter(r, a, qt, qph, Q):
    om = 1.0 / (r ** 1.5 + a)
    gtt, gtp, gpp = -(1 - 2/r), -2*a/r, r*r + a*a + 2*a*a/r
    ut = 1.0 / math.sqrt(-(gtt + 2*om*gtp + om*om*gpp))
    eem = ut * (qt + om*qph)
    return 1.0/eem, math.sqrt(max(Q, 0.0)) / (r * eem)

GATES = {
    "terminalClassAgreementMin": 0.999,
    "relRadiusP99Max": 1.0e-4,
    "relGP99Max": 1.0e-4,
    "absMuP99Max": 1.0e-4,
    "relGMaxMax": 1.0e-3,
}

def quantiles(v):
    v = sorted(v); n = len(v)
    if not n:
        return {"n": 0}
    q = lambda p: v[min(n - 1, int(p * n))]
    return {"n": n, "median": q(0.5), "p99": q(0.99), "max": v[-1]}

def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--collisions", required=True)
    ap.add_argument("--metadata", default=None,
                    help="defaults to <collisions>.json")
    ap.add_argument("--stride", type=int, default=4)
    ap.add_argument("--out-json", default=None)
    ap.add_argument("--rtol", type=float, default=1e-11,
                    help="DP5 tolerance of the scored reference trace")
    ap.add_argument("--converge-rtol", type=float, default=None,
                    help="also trace each ray at this (looser) DP5 tolerance; rays whose "
                         "class differs, or whose disk radius differs by more than "
                         "--converge-rel, between the two traces are reported as "
                         "reference-unconverged and left out of the statistics and gates")
    ap.add_argument("--converge-rel", type=float, default=1e-4)
    ap.add_argument("--pixels", default=None,
                    help="JSON file with a list of [x, y] pixels to trace instead of the "
                         "stride grid (class-mismatch arbitration); each traced pixel is "
                         "listed in the report")
    ap.add_argument("--ref-cache", default=None,
                    help="JSON file of reference traces: rays found there are not traced "
                         "again, new ones are added.  The disk support and escape sphere "
                         "are taken from the cache when it exists, so every dump scored "
                         "with one cache is compared with the same reference")
    args = ap.parse_args()
    m = json.load(open(args.metadata or args.collisions + ".json"))
    W, H = int(m["width"]), int(m["height"])
    a = float(m["spin"])
    ev, uo = m["observerEventBL"], m["observerFourVelocityBL"]
    er, eu, eb = m["observerTetradRightBL"], m["observerTetradUpBL"], m["observerTetradBackBL"]
    d = W / (2.0 * math.tan(float(m["fov"]) * math.pi / 360.0))
    r0, th0 = ev[1], ev[2]
    data = open(args.collisions, "rb").read()
    recs = [REC.unpack_from(data, i * REC.size) for i in range(len(data) // REC.size)]
    hits_r = [rec[13] * 2.0 for rec in recs if rec[3] == 1]
    # Disk support: exact ISCO; the outer edge is taken from the render's own
    # outermost hit (P.re is not exported), so crossings beyond it pass.
    rin, rout = isco(a), (max(hits_r) if hits_r else 0.0)
    # The reference escape sphere must enclose the disk: 3 r_obs alone lies
    # inside a wide disk seen from a close camera (rcp 150: r_out = 300 M,
    # camera at 17 M gives 51 M), and the reference then escaped rays the
    # render hits on the outer disk.  Take the larger of 3 r_obs and the
    # renderer's own escape radius (trace_outer_escape_radius_for_observer_m,
    # in M with rs = 2 M); unchanged wherever 3 r_obs was already larger.
    rescape = 3.0 * r0
    if "rcp" in m:
        re_m = 2.0 * float(m["rcp"])
        mult = max(float(m.get("kerrEscapeMult", 3.0)), 1.0)
        configured = min(mult * re_m, re_m + max(4.0, 0.5 * re_m))
        rescape = max(rescape, configured, r0 + max(4.0, 0.125 * r0))
    cache = {}
    if args.ref_cache and os.path.exists(args.ref_cache):
        cache = json.load(open(args.ref_cache))
        cm = cache["meta"]
        if cm["rtol"] != args.rtol or cm["convergeRtol"] != args.converge_rtol or \
                cm["width"] != W or cm["height"] != H:
            sys.exit("ref-cache was written with other settings")
        rin, rout, rescape = cm["rin"], cm["rout"], cm["rescape"]
    else:
        cache = {"meta": {"rtol": args.rtol, "convergeRtol": args.converge_rtol,
                          "width": W, "height": H, "rin": rin, "rout": rout,
                          "rescape": rescape}, "rays": {}}
    rays = cache["rays"]
    names = {1: "disk", 2: "horizon", 3: "escape"}
    conf, dr, dg, dmu, worst = {}, [], [], [], []
    unconv, listed = [], []
    if args.pixels:
        coords = [(int(p[0]), int(p[1])) for p in json.load(open(args.pixels))]
    else:
        coords = [(gx, gy) for gy in range(args.stride // 2, H, args.stride)
                  for gx in range(args.stride // 2, W, args.stride)]
    for gx, gy in coords:
        rec = recs[gy * W + gx]
        x = gx + 0.5 - W / 2; y = gy + 0.5 - H / 2
        nn = math.sqrt(x * x + y * y + d * d)
        n = (x / nn, y / nn, -d / nn)
        q = [-uo[i] + n[0] * er[i] + n[1] * eu[i] + n[2] * eb[i] for i in range(4)]
        qc = lower(q, r0, th0, a)
        s_obs = sum(qc[i] * uo[i] for i in range(4))
        qc = [c / s_obs for c in qc]          # q.u_obs = 1 in binary64
        ck = "%d,%d" % (gx, gy)
        if ck in rays:
            kind, rr, E, L, Q, kind2, rr2 = rays[ck]
        else:
            kind, rr, E, L, Q = trace(qc, r0, th0, a, rin, rout, rescape, args.rtol)
            kind2, rr2 = None, None
            if args.converge_rtol:
                kind2, rr2, *_ = trace(qc, r0, th0, a, rin, rout, rescape, args.converge_rtol)
            rays[ck] = [kind, rr, E, L, Q, kind2, rr2]
        got = names.get(rec[3], "status%d" % rec[3])
        if args.pixels:
            listed.append({"px": [gx, gy], "ref": kind, "refR": rr,
                           "render": got, "renderR": rec[13] * 2.0})
        if args.converge_rtol:
            if kind2 != kind or (kind == "disk" and abs(rr2 - rr) > args.converge_rel * rr):
                unconv.append({"px": [gx, gy], "ref": kind, "refR": rr, "check": kind2,
                               "checkR": rr2, "render": got, "renderR": rec[13] * 2.0})
                continue
        key = kind + "/" + got
        conf[key] = conf.get(key, 0) + 1
        if kind == "disk" and got == "disk":
            g, mu = emitter(rr, a, qc[0], qc[3], Q)
            rks = rec[13] * 2.0
            dr.append(abs(rks - rr) / rr); dg.append(abs(rec[4] - g) / g)
            dmu.append(abs((-rec[11] - 1.0) - mu))
            worst.append({"px": [gx, gy], "relG": dg[-1], "rRef": rr, "rRender": rks,
                          "gRef": g, "gRender": rec[4]})
    if args.ref_cache:
        json.dump(cache, open(args.ref_cache, "w"))
    total = sum(conf.values())
    agree = sum(v for k, v in conf.items() if k.split("/")[0] == k.split("/")[1])
    stats = {"relRadius": quantiles(dr), "relG": quantiles(dg), "absMu": quantiles(dmu)}
    checks = {
        "terminalClassAgreement": total > 0 and agree / total >= GATES["terminalClassAgreementMin"],
        "relRadiusP99": stats["relRadius"].get("p99", 1.0) <= GATES["relRadiusP99Max"],
        "relGP99": stats["relG"].get("p99", 1.0) <= GATES["relGP99Max"],
        "absMuP99": stats["absMu"].get("p99", 1.0) <= GATES["absMuP99Max"],
        "relGMax": stats["relG"].get("max", 1.0) <= GATES["relGMaxMax"],
        "diskHitsCompared": len(dg) > 0,
    }
    report = {
        "schema": "kerr-thin-surface-mino-reference-v1",
        "collisions": args.collisions, "spin": a, "kerrChart": m.get("kerrChart", ""),
        "width": W, "height": H, "stride": args.stride, "raysCompared": total,
        "terminalClassAgreement": agree / total if total else 0.0,
        "confusion": conf, "statistics": stats, "gates": GATES, "checks": checks,
        "worstG": sorted(worst, key=lambda w: -w["relG"])[:5],
        "rtol": args.rtol, "convergeRtol": args.converge_rtol,
        "convergeRel": args.converge_rel, "unconvergedRays": len(unconv),
        "unconverged": unconv, "pixels": listed,
        "passed": all(checks.values()),
    }
    text = json.dumps(report, indent=2)
    if args.out_json:
        open(args.out_json, "w").write(text + "\n")
    print(text)
    sys.exit(0 if report["passed"] else 1)

if __name__ == "__main__":
    main()
