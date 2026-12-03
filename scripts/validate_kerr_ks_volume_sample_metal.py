#!/usr/bin/env python3
"""KS-VOL-2: validate the volume-layer local sample against binary64.

Compiles ``Blackhole/integral.metal`` with ``BH_ENABLE_KS_VOL_SAMPLE_PROBE``
(validation-only kernel ``kerrKSVolumeSampleProbeV1``) and compares
``kerr_ks_volume_sample_v1``, ``kerr_ks_volume_step_v1`` and
``kerr_ks_volume_source_inv_v1`` row by row with an independent binary64
reference (docs/realism/kerr_ks_volume_clouds_v1.md, ticket KS-VOL-2):

* r from the KS radius quartic; u^t from the Boyer-Lindquist metric at
  theta = acos(z/r) (Metal uses the KS-Cartesian closed form);
* tau_z by composite 8-point Gauss-Legendre with the clump breakpoints
  (Metal uses erfc + 6-point GL on the ramp);
* Phi(x) for the covered fraction from math.erfc (Metal: A&S 7.1.26).  The
  porosity threshold z_p = Phi^-1(p) is part of the model definition and
  uses the same A&S 26.2.23 formula on both sides.

Gates checked here:

* sample: every output within its stated tolerance; inside/outside status
  agrees except within 1e-5 of the slab boundary; tagged invalid rows fail
  closed and no other row does.
* G3 gauge: (qT, qPhi, qObs) -> c (qT, qPhi, qObs), dLambda -> dLambda / c
  leaves g, dTau, weight and transmittance bit-identical for c = 2^k and
  within 4 ulp otherwise.
* G4 vacuum: every row with alpha == 0 has weight == 0 and transmittance
  == T_fg bit for bit.

``--mutation equatorial`` (u^t of the equator at every height) and
``--mutation lens`` (clumps without the (z / kappa_c H)^2 term) must FAIL.

Also prints the column normalisation w(p, kappa_c) for each tested medium:
KS-VOL-4 ports it to the host and checks against these numbers.
Pure Python (no NumPy).  Writes a JSON report to --out-dir.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_kerr_ks_slab_events_metal as slab  # noqa: E402

ROOT = slab.ROOT
INTEGRAL = slab.INTEGRAL
DEFAULT_OUT = Path("/private/tmp/bh_ks_volume_sample")
ENABLE_MACRO = "BH_ENABLE_KS_VOL_SAMPLE_PROBE"
MUTATIONS = {"equatorial": "BH_KS_VOL_SAMPLE_PROBE_MUTATE_EQUATORIAL",
             "lens": "BH_KS_VOL_SAMPLE_PROBE_MUTATE_LENS"}
KERNEL = "kerrKSVolumeSampleProbeV1"
IN_BYTES = 128
OUT_BYTES = 96
MARKER = 0x4B535653
INSIDE, OUTSIDE, INVALID = 0, 1, 2
RAMP = 0.35
H_OVER_K = 4.799243073e-11
f32 = slab.f32
ValidationError = slab.ValidationError

SHAPES = dict(slab.SHAPES)
# a = 0, support reaching inside the photon orbit (r = 3): no timelike
# circular orbit at r = 2.5, so the sample must fail closed there.
SHAPES["schw_photon"] = (0.0, 2.2, 12.0, 2.2, 2.0, 0.02, 0.3, 4.0, 1.2)

MEDIA = {
    # tau0, porosity, aspect kappa_c, sigmaTurb
    "smooth": (1.0, 0.0, 1.5, 0.5),
    "smooth_thick": (1.0e4, 0.0, 1.5, 0.0),
    "clumpy": (3.0, 0.25, 1.5, 0.6),
    "porous_wide": (30.0, 0.6, 3.0, 1.0),
    "flat_lens": (1.0, 0.1, 0.7, 0.3),
}

GL8_X = (0.1834346424956498, 0.5255324099163290, 0.7966664774136267,
         0.9602898564975363)
GL8_W = (0.3626837833783620, 0.3137066458778873, 0.2223810344533745,
         0.1012285362903763)


# ------------------------------------------------------------ model (f64)
def quantile_model(p):
    """disk_std_normal_quantile: A&S 26.2.23 (part of the model definition)."""
    q = min(max(p, 1e-6), 1.0 - 1e-6)
    pp = q if q < 0.5 else 1.0 - q
    t = math.sqrt(-2.0 * math.log(pp))
    x = t - (2.515517 + 0.802853 * t + 0.010328 * t * t) / (
        1.0 + 1.432788 * t + 0.189269 * t * t + 0.001308 * t ** 3)
    return -x if q < 0.5 else x


def phi_cdf(x):
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def smoothstep(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def kern(u):
    return math.sqrt(2.0 / math.pi) * math.exp(-0.5 * u * u)


def gl_integrate(fn, lo, hi, panels):
    if not hi > lo:
        return 0.0
    w = (hi - lo) / panels
    total = 0.0
    for k in range(panels):
        c = lo + (k + 0.5) * w
        h = 0.5 * w
        for x, wt in zip(GL8_X, GL8_W):
            total += wt * (fn(c - h * x) + fn(c + h * x))
        # (sum over symmetric pairs)
    return total * 0.5 * w


def clump(gn, zp, u, aspect):
    return smoothstep(zp - RAMP, zp + RAMP, gn - (u / aspect) ** 2)


def column(gn, zp, aspect, u, umax, clumpy, panels=24):
    """int_u^umax C k du' by composite GL split at the clump breakpoints."""
    if not u < umax:
        return 0.0
    if not clumpy:
        return gl_integrate(kern, u, umax, panels)
    cuts = [u, umax]
    for e in (zp - RAMP, zp + RAMP):
        if gn > e:
            b = aspect * math.sqrt(gn - e)
            if u < b < umax:
                cuts.append(b)
    cuts.sort()
    f = lambda x: clump(gn, zp, x, aspect) * kern(x)
    return sum(gl_integrate(f, cuts[i], cuts[i + 1], panels)
               for i in range(len(cuts) - 1))


def column_norm(porosity, aspect, umax=4.0):
    """w: smooth column / annulus-mean clumpy column under gN ~ N(0,1)."""
    if porosity <= 1e-4:
        return 1.0
    zp = quantile_model(porosity)
    smooth = column(0.0, zp, aspect, 0.0, umax, False)
    pdf = lambda g: math.exp(-0.5 * g * g) / math.sqrt(2.0 * math.pi)
    fn = lambda g: pdf(g) * column(g, zp, aspect, 0.0, umax, True, panels=6)
    cuts = sorted({-9.0, zp - RAMP, zp + RAMP, 9.0})
    mean = sum(gl_integrate(fn, cuts[i], cuts[i + 1], 40)
               for i in range(len(cuts) - 1))
    return smooth / mean


def flux_factor(dn, vn, valid, sigma, porosity):
    if not sigma > 1e-4 or not valid:
        return 1.0
    ln_f = min(max(sigma * dn - 0.5 * sigma * sigma * vn, -6.0), 6.0)
    factor = math.exp(ln_f)
    if porosity > 1e-4:
        z = quantile_model(porosity)
        covered = 1.0 - phi_cdf(z - sigma * math.sqrt(vn))
        factor /= max(covered, 0.05)
    return factor


def bl_ut(r, cos_t, a, omega):
    s2 = 1.0 - cos_t * cos_t
    sigma = r * r + a * a * cos_t * cos_t
    gtt = -(1.0 - 2.0 * r / sigma)
    gtp = -2.0 * a * r * s2 / sigma
    gpp = (r * r + a * a + 2.0 * a * a * r * s2 / sigma) * s2
    d = -(gtt + 2.0 * omega * gtp + omega * omega * gpp)
    scale = abs(gtt) + abs(2.0 * omega * gtp) + omega * omega * gpp
    return d, scale


def reference(row):
    """Binary64 sample + step + source for one input row (f32-rounded)."""
    sh = row["shape"]
    a, rlo, rhi = sh[0], sh[1], sh[2]
    tau0, w, por, asp, sig = row["medium"]
    x, y, z = row["xyz"]
    out = {"status": INVALID}
    if not all(math.isfinite(v) for v in (x, y, z)):
        return out
    r = slab.radius(x, y, z, a)
    if r is None or r < sh[8]:
        return out
    out["r"] = r
    out["sin2"] = (x * x + y * y) / (r * r + a * a)
    H = slab.scale_height(r, sh)
    out["H"] = H
    gval = max(abs(z) - sh[7] * H, rlo - r, r - rhi)
    out["G"] = gval
    if gval >= 0.0:
        out["status"] = OUTSIDE
        return out
    dn, vn, tnt, tfg = row["field"]
    valid = row["valid"]
    if valid and sig > 1e-4 and not (math.isfinite(dn) and vn > 0.0):
        return out
    u = abs(z) / H
    clumpy = por > 1e-4 and sig > 1e-4 and valid
    if clumpy:
        gn = dn / math.sqrt(vn)
        zp = quantile_model(por)
        c = clump(gn, zp, u, asp)
        col = column(gn, zp, asp, u, sh[7], True)
    else:
        gn = zp = 0.0
        c = 1.0
        col = column(0.0, 0.0, asp, u, sh[7], False)
    out["clumpy"] = clumpy
    out["clump"] = c
    # max |dC/dx| of smoothstep over the 2 RAMP band is 1.5 / (2 RAMP).
    out["clumpSlope"] = (1.5 / (2.0 * RAMP)) if clumpy else 0.0
    out["u"] = u
    out["xMag"] = (abs(gn) + (u / asp) ** 2 + abs(zp) + RAMP) if clumpy else 0.0
    out["q2"] = (u / asp) ** 2 if clumpy else 0.0
    out["edgeIntegrand"] = c * kern(u)
    # Relative sensitivity of H to a relative error in r: unclamped
    # H = hs (1 - sqrt(rinh/r)) has d ln H / d ln r = 0.5 s / (1 - s),
    # s = sqrt(rinh/r); clamped H = q r has 1.
    s_in = math.sqrt(sh[3] / r)
    q_h = sh[4] * max(1.0 - s_in, 0.0) / r
    out["hCond"] = (0.5 * s_in / (1.0 - s_in)) if sh[5] < q_h < sh[6] else 1.0
    out["densityRel"] = w * c * math.exp(-0.5 * u * u)
    out["alpha"] = tau0 * w * c * kern(u) / H
    out["tauZ"] = tau0 * w * col
    out["tauTopScale"] = tau0 * w * math.erfc(u / math.sqrt(2.0))
    ff = flux_factor(dn, vn, valid, sig, por)
    out["F"] = ff
    out["tEff"] = tnt * ff ** 0.25
    out["T"] = out["tEff"] * (0.75 * (out["tauZ"] + 2.0 / 3.0)) ** 0.25
    omega = 1.0 / (r ** 1.5 + a)
    out["omega"] = omega
    d, scale = bl_ut(r, z / r, a, omega)
    out["Dcond"] = scale / d if d > 0 else math.inf
    if not d > 0.0:
        return out
    ut = 1.0 / math.sqrt(d)
    qt, qphi, qobs, nu = row["ray"]
    qsum = qt + omega * qphi
    q_fluid = ut * qsum
    out["uT"] = ut
    out["qCond"] = (abs(qt) + abs(omega * qphi)) / abs(qsum) if qsum else math.inf
    if not q_fluid > 0.0:
        return out
    out["qFluid"] = q_fluid
    out["g"] = qobs / q_fluid
    if not out["g"] > 0.0:
        return out
    dtau = out["alpha"] * q_fluid * row["dLambda"]
    out["dTau"] = dtau
    out["weight"] = tfg * -math.expm1(-dtau)
    out["trans"] = tfg * math.exp(-dtau)
    xx = H_OVER_K * nu / (out["g"] * out["T"]) if out["T"] > 0 else math.inf
    out["x"] = xx
    out["sInv"] = (1.0 / math.expm1(xx)) if 0 < xx < 700 else 0.0
    out["status"] = INSIDE
    return out


# -------------------------------------------------------------- cases
def ks_point(r, cos_t, phi, a):
    s = math.sqrt(max(1.0 - cos_t * cos_t, 0.0))
    return (s * (r * math.cos(phi) - a * math.sin(phi)),
            s * (r * math.sin(phi) + a * math.cos(phi)),
            r * cos_t)


def make_cases(seed: int):
    rng = random.Random(seed)
    norms = {k: column_norm(m[1], m[2]) for k, m in MEDIA.items()}
    rows = []

    def add(name, family, skey, mkey, xyz, field, valid, ray, *,
            dtau_target=None, dlam=None, expect_invalid=False):
        sh = slab.shape_f32(SHAPES[skey])
        m = MEDIA[mkey]
        medium = tuple(f32(v) for v in (m[0], norms[mkey], m[1], m[2], m[3]))
        row = {"name": name, "family": family, "shapeKey": skey, "mediumKey": mkey,
               "shape": sh, "medium": medium,
               "xyz": tuple(f32(v) for v in xyz),
               "field": tuple(f32(v) for v in field), "valid": bool(valid),
               "ray": tuple(f32(v) for v in ray), "dLambda": f32(dlam or 1.0),
               "expectInvalid": expect_invalid}
        if dtau_target is not None:
            ref = reference(row)
            if ref["status"] == INSIDE and ref["alpha"] > 0 and ref["qFluid"] > 0:
                row["dLambda"] = f32(dtau_target / (ref["alpha"] * ref["qFluid"]))
        rows.append(row)
        return row

    for skey in ("kerr092_mixed", "schw_cap", "retro_floor"):
        sh = SHAPES[skey]
        a, rlo, rhi = sh[0], sh[1], sh[2]
        for mkey in MEDIA:
            for k in range(56):
                # radii: mostly inside, some just past each rim
                pick = rng.random()
                if pick < 0.08:
                    r = rlo * rng.uniform(0.9, 0.999)
                elif pick < 0.16:
                    r = rhi * rng.uniform(1.001, 1.1)
                else:
                    r = math.exp(rng.uniform(math.log(rlo * 1.001), math.log(rhi * 0.999)))
                H = slab.scale_height(r, slab.shape_f32(sh))
                u = rng.choice((0.0, rng.uniform(0, 1), rng.uniform(0, 4),
                                rng.uniform(3.5, 4.0), rng.uniform(4.0, 4.5)))
                zc = min(u * H / r, 0.999) * rng.choice((1.0, -1.0))
                xyz = ks_point(r, zc, rng.uniform(0, 2 * math.pi), a)
                vn = rng.uniform(0.15, 1.0)
                dn = rng.gauss(0.0, 1.0) * math.sqrt(vn) * rng.choice((1.0, 1.0, 2.0))
                valid = rng.random() > 0.1
                tnt = math.exp(rng.uniform(math.log(3e3), math.log(3e7)))
                tfg = math.exp(rng.uniform(math.log(1e-4), 0.0))
                omega = 1.0 / (r ** 1.5 + a)
                qt = rng.uniform(0.5, 2.0)
                b = rng.uniform(-15.0, 15.0)
                if qt - omega * b * qt < 0.05:
                    b = -b
                ray = (qt, -b * qt, rng.uniform(0.7, 1.3),
                       rng.choice((1e13, 5e14, 3e15)))
                add(f"{skey}/{mkey}/p{k}", "sample", skey, mkey, xyz,
                    (dn, vn, tnt, tfg), valid, ray,
                    dtau_target=10 ** rng.uniform(-6, 1.5))

    # G3 gauge rows: rescaled copies of inside rows.
    base = [i for i, rw in enumerate(rows) if reference(rw)["status"] == INSIDE]
    rng.shuffle(base)
    for bi in base[:60]:
        b = rows[bi]
        for c in (2.0, 0.25, 3.0, 1.0 / 7.0):
            qt, qp, qo, nu = b["ray"]
            rw = dict(b)
            rw["name"] = f"{b['name']}/G3c{c:g}"
            rw["family"] = "g3"
            rw["ray"] = (f32(qt * c), f32(qp * c), f32(qo * c), nu)
            rw["dLambda"] = f32(b["dLambda"] / c)
            rw["g3Base"] = bi
            rw["g3Exact"] = math.log2(c).is_integer()
            rows.append(rw)

    # Fail-closed rows.
    def bad(name, skey, xyz, field=(0.3, 0.6, 1e4, 1.0), valid=True,
            ray=(1.0, 0.0, 1.0, 5e14), mkey="clumpy"):
        add(name, "invalid", skey, mkey, xyz, field, valid, ray, expect_invalid=True)

    bad("invalid/nan", "kerr092_mixed", (math.nan, 0.0, 0.0))
    bad("invalid/ring", "kerr092_mixed", (0.92, 0.0, 0.01))
    bad("invalid/inside_photon_orbit", "schw_photon", (2.5, 0.0, 0.0))
    bad("invalid/q_fluid_negative", "kerr092_mixed", (10.0, 0.0, 0.1),
        ray=(0.1, -10.0, 1.0, 5e14))
    bad("invalid/vn_zero", "kerr092_mixed", (10.0, 0.0, 0.1),
        field=(0.3, 0.0, 1e4, 1.0))
    bad("invalid/qobs_zero", "kerr092_mixed", (10.0, 0.0, 0.1),
        ray=(1.0, 0.0, 0.0, 5e14))
    return rows, norms


def pack_inputs(rows) -> bytes:
    buf = bytearray()
    for i, rw in enumerate(rows):
        sh, md = rw["shape"], rw["medium"]
        buf += struct.pack("<4I", i, 1 if rw["valid"] else 0, 0, 0)
        buf += struct.pack("<4f", *rw["xyz"], rw["dLambda"])
        buf += struct.pack("<4f", *sh[0:4])
        buf += struct.pack("<4f", *sh[4:8])
        buf += struct.pack("<4f", sh[8], md[0], md[1], md[2])
        buf += struct.pack("<4f", md[3], md[4], 0.0, 0.0)
        buf += struct.pack("<4f", *rw["field"])
        buf += struct.pack("<4f", *rw["ray"])
    assert len(buf) == IN_BYTES * len(rows)
    return bytes(buf)


KEYS = ("r", "sin2", "H", "clump", "densityRel", "alpha", "tauZ", "F",
        "tEff", "T", "omega", "uT", "qFluid", "g", "dTau", "weight",
        "trans", "sInv")


def decode_outputs(data: bytes, count: int):
    if len(data) != OUT_BYTES * count:
        raise ValidationError("output size mismatch")
    out = []
    for i in range(count):
        o = data[i * OUT_BYTES:(i + 1) * OUT_BYTES]
        marker, status, row, _ = struct.unpack_from("<4I", o, 0)
        vals = struct.unpack_from("<20f", o, 16)
        if marker != MARKER or row != i:
            raise ValidationError(f"row {i}: bad marker/row id")
        d = dict(zip(KEYS, vals[:18]))
        d["status"] = status
        out.append(d)
    return out


# ---------------------------------------------------------- comparison
def ulp_diff(x, y):
    ix = struct.unpack("<i", struct.pack("<f", x))[0]
    iy = struct.unpack("<i", struct.pack("<f", y))[0]
    if (ix < 0) != (iy < 0):
        return abs(ix) + abs(iy)
    return abs(ix - iy)


def compare_sample(rw, got, ref, problems, worst):
    name = rw["name"]
    if rw["expectInvalid"]:
        if got["status"] != INVALID:
            problems.append(f"{name}: expected fail-closed, got status {got['status']}")
        return "invalid"
    if ref["status"] != got["status"]:
        if "G" in ref and abs(ref["G"]) <= 1e-5 * max(1.0, rw["shape"][2]):
            return "boundary"
        problems.append(f"{name}: status {got['status']} != ref {ref['status']}")
        return "status"
    if got["status"] != INSIDE:
        return "outside" if got["status"] == OUTSIDE else "invalid"

    def check(key, tol_rel, tol_abs=0.0):
        rv, gv = ref[key], got[key]
        err = abs(gv - rv)
        tol = tol_rel * abs(rv) + tol_abs
        ratio = err / tol if tol > 0 else (0.0 if err == 0 else math.inf)
        worst[key] = max(worst.get(key, 0.0), ratio)
        if not math.isfinite(gv) or ratio > 1.0:
            problems.append(f"{name}: {key} {gv:.9g} vs ref {rv:.9g} "
                            f"(err {err:.3g} > tol {tol:.3g})")

    # Tolerances are binary32 error propagation from the inputs (each rounded
    # once to f32) through the formulas, eps = 2^-24.
    tw = rw["medium"][0] * rw["medium"][1]
    w = rw["medium"][1]
    eps = 6e-8
    u = ref["u"]
    r_rel = 4 * eps                                   # radius quartic
    check("r", r_rel)
    check("sin2", 0.0, 8 * eps)
    h_rel = 4 * eps + r_rel * ref["hCond"]
    check("H", h_rel)
    u_rel = h_rel + 2 * eps                           # u = |z| / H
    gauss_rel = 3 * eps + u * u * u_rel               # exp(-u^2/2)
    clump_tol = 4 * eps + ref["clumpSlope"] * (4 * eps * ref["xMag"]
                                               + 2.0 * ref["q2"] * u_rel)
    check("clump", 0.0, clump_tol)
    gauss = math.exp(-0.5 * u * u)
    check("densityRel", gauss_rel + 2 * eps, w * clump_tol * gauss)
    a_abs = tw * clump_tol * kern(u) / ref["H"]
    a_rel0 = gauss_rel + h_rel + 4 * eps
    check("alpha", a_rel0, a_abs)
    # tau_z: erfc (1.2e-7 relative per term, both terms <= erfc(u/sqrt2)),
    # the integrand at the moving lower limit times |du|, ramp quadrature.
    tau_abs = 3e-7 * ref["tauTopScale"] + tw * ref["edgeIntegrand"] * u * u_rel
    tau_rel = 2e-6 + (2e-5 * ref["clumpSlope"])
    check("tauZ", tau_rel, tau_abs)
    f_rel = 4 * eps * (1 + 6.0) + 4e-6                # exp(lnF), A&S cdf / covered
    check("F", f_rel)
    te_rel = 0.25 * f_rel + 3 * eps
    check("tEff", te_rel)
    t_rel = te_rel + 4 * eps + 0.25 * (tau_rel * ref["tauZ"] + tau_abs) / (ref["tauZ"] + 2.0 / 3.0)
    check("T", t_rel)
    om_rel = 4 * eps + 1.5 * r_rel
    check("omega", om_rel)
    ut_rel = 4.0 * eps * max(1.0, ref["Dcond"])
    check("uT", ut_rel)
    q_rel = ut_rel + (4.0 * eps + om_rel) * ref["qCond"]
    check("qFluid", q_rel)
    check("g", q_rel + 2 * eps)
    a_rel = a_rel0 + (a_abs / ref["alpha"] if ref["alpha"] > 0 else 0.0)
    d_rel = q_rel + min(a_rel, 1.0) + 4 * eps
    check("dTau", d_rel, 1e-30)
    dt = ref["dTau"]
    w_sens = dt * math.exp(-dt) / max(-math.expm1(-dt), 1e-300) if dt > 0 else 1.0
    check("weight", d_rel * w_sens + 8 * eps, 1e-37)
    check("trans", 4 * eps + d_rel * dt, 1e-37)
    x = ref["x"]
    x_rel = q_rel + t_rel + 4 * eps
    s_sens = x * math.exp(x) / math.expm1(x) if 0 < x < 700 else max(x, 1.0)
    if ref["sInv"] > 1e-30:
        check("sInv", s_sens * x_rel + 8 * eps, 1e-37)
    return "ok"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--seed", type=int, default=20261204)
    ap.add_argument("--mutation", choices=sorted(MUTATIONS))
    ap.add_argument("--metallib", type=Path, help="reuse a built probe library")
    args = ap.parse_args()
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    rows, norms = make_cases(args.seed)
    (out / "inputs.bin").write_bytes(pack_inputs(rows))
    src = out / "vol_runner.swift"
    exe = out / "vol_runner"
    src.write_text(slab.RUNNER_SWIFT.replace("__IN__", str(IN_BYTES))
                   .replace("__OUT__", str(OUT_BYTES)).replace("__KERNEL__", KERNEL))
    slab.run(["xcrun", "swiftc", "-O", str(src), "-o", str(exe)], out / "swiftc.log")
    t_build = time.time()
    if args.metallib:
        lib = args.metallib
    else:
        label = args.mutation or "sound"
        air, lib = out / f"vol_{label}.air", out / f"vol_{label}.metallib"
        cmd = ["xcrun", "-sdk", "macosx", "metal", "-std=metal3.1", "-fno-fast-math",
               f"-D{ENABLE_MACRO}=1"]
        if args.mutation:
            cmd.append(f"-D{MUTATIONS[args.mutation]}=1")
        cmd += ["-I", str(ROOT / "Blackhole"), "-c", str(INTEGRAL), "-o", str(air)]
        slab.run(cmd, out / f"metal_{label}.log")
        slab.run(["xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(lib)],
                 out / f"metallib_{label}.log")
    t_lib = time.time()
    p = slab.run([str(exe), str(lib), str(out / "inputs.bin"), str(out / "outputs.bin"),
                  str(len(rows))], out / "dispatch.log")
    dispatch = json.loads(p.stdout.strip().splitlines()[-1])
    got_rows = decode_outputs((out / "outputs.bin").read_bytes(), len(rows))

    problems: list[str] = []
    worst: dict[str, float] = {}
    status_counts: dict[str, int] = {}
    g3 = {"rows": 0, "exactBitIdentical": 0, "maxUlp": 0}
    g4 = {"rows": 0}
    for rw, got in zip(rows, got_rows):
        ref = reference(rw)
        st = compare_sample(rw, got, ref, problems, worst)
        status_counts[st] = status_counts.get(st, 0) + 1
        # G4: vacuum steps leave the transfer state bit-identical.
        if got["status"] != INVALID and got["alpha"] == 0.0:
            g4["rows"] += 1
            tfg = rw["field"][3]
            if got["weight"] != 0.0 or got["trans"] != tfg or got["dTau"] != 0.0:
                problems.append(f"{rw['name']}: G4 vacuum step changed state "
                                f"(w {got['weight']!r}, T {got['trans']!r} vs {tfg!r})")
        # G3: gauge rescaling.
        if "g3Base" in rw:
            base = got_rows[rw["g3Base"]]
            g3["rows"] += 1
            if got["status"] != base["status"]:
                problems.append(f"{rw['name']}: G3 status changed")
                continue
            ulps = max(ulp_diff(got[k], base[k]) for k in ("g", "dTau", "weight", "trans"))
            g3["maxUlp"] = max(g3["maxUlp"], ulps)
            if rw["g3Exact"]:
                if ulps:
                    problems.append(f"{rw['name']}: G3 not bit-identical ({ulps} ulp)")
                else:
                    g3["exactBitIdentical"] += 1
            else:
                # c != 2^k: f32(c q) is itself rounded (0.5 ulp per input),
                # amplified by the qT + Omega qPhi cancellation and, in the
                # transmittance, by dTau.
                rb = reference(rows[rw["g3Base"]])
                bound = 4.0 * max(1.0, rb.get("qCond", 1.0)) * (1.0 + rb.get("dTau", 0.0))
                g3["maxUlpOverBound"] = max(g3.get("maxUlpOverBound", 0.0), ulps / bound)
                if ulps > bound:
                    problems.append(f"{rw['name']}: G3 {ulps} ulp > {bound:.1f}")

    passed = not problems
    report = {
        "ticket": "KS-VOL-2",
        "mutation": args.mutation,
        "passed": passed,
        "rows": len(rows),
        "status": status_counts,
        "worstErrorOverTolerance": {k: round(v, 4) for k, v in sorted(worst.items())},
        "G3": g3,
        "G4": g4,
        "columnNorm": {k: norms[k] for k in MEDIA},
        "problemCount": len(problems),
        "problems": problems[:80],
        "dispatch": dispatch,
        "seconds": {"runner": round(t_build - t0, 1), "metallib": round(t_lib - t_build, 1),
                    "total": round(time.time() - t0, 1)},
        "metallib": str(lib),
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ("passed", "mutation", "rows", "status",
                                             "problemCount", "G3", "G4", "seconds")}))
    for p_ in problems[:8]:
        print("  ", p_)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
