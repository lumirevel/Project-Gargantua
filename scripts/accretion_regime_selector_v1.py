#!/usr/bin/env python3
"""Accretion regime selector v1 (contract: docs/realism/25_accretion_regime_selector_v1.md).

Physical accretion conditions -> regime + derived source flags, or a refusal.
stdlib only.  Called by Blackhole/run_pipeline.sh for `--accretion auto|classify`;
also usable directly:

  accretion_regime_selector_v1.py --mode classify --mass-kg 1.989e38 --mdot 0.08 \
      --spin 0.8 --metric kerr --feeding nucleus

Pipeline names: --accretion-mdot, --accretion-mdot-msun-yr, --accretion-alpha,
--accretion-feeding, --accretion-override (run_pipeline.sh maps them to the
options above; --mdot itself is an existing renderer flag).

In `auto` mode the emitted renderer flags are printed on stdout, one token per
line, and the sidecar is written to --sidecar.  Every refusal exits 2 with
`error: accretion: <reason>` on stderr.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

SCHEMA = "accretion_regime_selector_v1"
G = 6.674e-8
C = 2.998e10
MSUN = 1.989e33
YR = 3.156e7
KAPPA_ES = 0.4  # cm^2/g == the renderer's kappaEs 0.04 m^2/kg

ADAF_CRIT_COEF = 0.2   # Yuan & Narayan 2014 eq. 26: (0.1-0.3) alpha^2 Mdot_Edd
LHAF_CRIT_COEF = 0.07  # Yuan & Narayan 2014 eq. 27: (0.06-0.08) alpha Mdot_Edd
THIN_MAX_L = 0.3       # McClintock et al. 2006: (H/R)_max <~ 0.1
SLIM_MAX_L = 1.0       # convention (Lasota 2016 Sec. 4)
BOUNDARY_FACTOR = 3.0

# Only routes whose outer-radius behaviour was measured (contract 25).
THIN_ROUTES = ("thin-disk-visible-reference", "mri-eddy-thin-disk-v1")
DEFAULT_THIN_ROUTE = "thin-disk-visible-reference"
# Flags (and their renderer aliases) the selector derives, or that change the
# thin route's physics under auto; any of them in the command exits 2.
CONFLICT_FLAGS = ("--disk-mdot-edd", "--mdot-edd", "--rcp", "--disk-radiative-efficiency", "--eta",
                  "--disk-peak-temperature", "--disk-physics", "--disk-physics-mode", "--science-regime")
# The renderer reads the first occurrence of a flag; the pre-pass and the
# selector would read the last.  Duplicates of these are refused.
NO_DUPLICATE_FLAGS = ("--bh-mass", "--spin", "--metric", "--kerr-chart", "--source-model", "--output",
                      "--disk-mode", "--teff-model")
OUTPUT_ALIASES = ("--image-out", "--png-out", "--py-output")
SPIN_MAX = 0.999  # the renderer clamps |a| to 0.999
OVERRIDABLE = ("rcp",)
# Measured route limit (contract 25, prototype findings): the Kerr-Schild thin
# surface traced rcp 10000 r_s with 0 failed rays at a grazing camera and
# failed closed at 20000.  Larger radii are refused, never silently cut.
R_OUT_MAX_KS_RS = 10000.0


class Refusal(Exception):
    pass


def r_isco_m(a):
    z1 = 1 + (1 - a * a) ** (1 / 3) * ((1 + a) ** (1 / 3) + (1 - a) ** (1 / 3))
    z2 = math.sqrt(3 * a * a + z1 * z1)
    return 3 + z2 - math.copysign(math.sqrt((3 - z1) * (3 + z1 + 2 * z2)), a)


def eta_nt(a):
    return 1 - math.sqrt(1 - 2 / (3 * r_isco_m(a)))


def l_edd(m_msun):
    return 4 * math.pi * G * m_msun * MSUN * C / KAPPA_ES


def classify(mdot, a, alpha):
    eta = eta_nt(a)
    l_thin = mdot * eta / 0.1
    adaf = ADAF_CRIT_COEF * alpha ** 2
    lhaf = LHAF_CRIT_COEF * alpha
    if mdot < adaf:
        reg = "hot-adaf"
    elif mdot < lhaf:
        reg = "hot-lhaf"
    elif l_thin <= THIN_MAX_L:
        reg = "thin"
    elif l_thin <= SLIM_MAX_L:
        reg = "slim"
    else:
        reg = "super-eddington"
    edges = [("adaf|lhaf", mdot / adaf), ("hot|thin", mdot / lhaf),
             ("thin|slim", l_thin / THIN_MAX_L), ("slim|super", l_thin / SLIM_MAX_L)]
    boundary = [n for n, x in edges if 1 / BOUNDARY_FACTOR <= x <= BOUNDARY_FACTOR]
    thresholds = {"mdotCritADAF": adaf, "mdotCritLHAF": lhaf,
                  "thinMaxLOverLEdd": THIN_MAX_L, "slimMaxLOverLEdd": SLIM_MAX_L,
                  "boundaryFactor": BOUNDARY_FACTOR}
    return reg, boundary, eta, l_thin, thresholds


def h_over_r_rad(r_rs, mdot, r_in_rs):
    f = max(1 - math.sqrt(r_in_rs / r_rs), 0)
    return 0.75 * (mdot / 0.1) * f / r_rs


def teff_peak(m, mdot_gs, r_in_rs):
    rs = 2 * G * m * MSUN / C ** 2
    r = 49 / 36 * r_in_rs * rs
    t4 = 3 * G * m * MSUN * mdot_gs / (8 * math.pi * 5.6704e-5 * r ** 3) * (1 - math.sqrt(r_in_rs * rs / r))
    return t4 ** 0.25


def r_out(m, mdot, alpha, a, feeding):
    rs = 2 * G * m * MSUN / C ** 2
    kind = feeding["kind"]
    if kind == "explicit":
        return feeding["r_out_rs"], "rout-explicit"
    if kind == "wind":
        raise Refusal("wind-fed binary: the disk size is set by circularisation of the captured wind, "
                      "not the Roche lobe; give --accretion-feeding rout:<r_s>")
    if kind == "binary":
        q = m / feeding["donor_msun"]
        p = feeding["p_orb_days"] * 86400
        sep = (G * (m + feeding["donor_msun"]) * MSUN * p * p / (4 * math.pi ** 2)) ** (1 / 3)
        rl = sep * 0.49 * q ** (2 / 3) / (0.6 * q ** (2 / 3) + math.log(1 + q ** (1 / 3)))
        return 0.9 * rl / rs, "rl-eggleton-83-x0.9"
    l_ratio = mdot * eta_nt(a) / 0.1
    return 0.5 * 2150 * (m / 1e9) ** (-2 / 9) * l_ratio ** (4 / 9) * alpha ** (2 / 9), "rsg-laor-netzer-89"


def parse_feeding(text):
    if text is None:
        raise Refusal("--accretion-feeding is required (nucleus | binary:<P_orb_days>,<M_donor_msun> | wind | rout:<r_s>)")
    t = text.strip().lower()
    if t == "nucleus":
        return {"kind": "nucleus"}
    if t == "wind":
        return {"kind": "wind"}
    if t.startswith("binary:"):
        try:
            p, md = (float(x) for x in t[7:].split(","))
        except ValueError:
            raise Refusal(f"--accretion-feeding {text}: expected binary:<P_orb_days>,<M_donor_msun>")
        if not (math.isfinite(p) and p > 0 and math.isfinite(md) and md > 0):
            raise Refusal(f"--accretion-feeding {text}: period and donor mass must be finite and > 0")
        return {"kind": "binary", "p_orb_days": p, "donor_msun": md}
    if t.startswith("rout:"):
        try:
            r = float(t[5:])
        except ValueError:
            raise Refusal(f"--accretion-feeding {text}: expected rout:<r_s>")
        if not (math.isfinite(r) and r > 0):
            raise Refusal(f"--accretion-feeding {text}: r_out must be finite and > 0")
        return {"kind": "explicit", "r_out_rs": r}
    raise Refusal(f"--accretion-feeding {text}: use nucleus, binary:<P_orb_days>,<M_donor_msun>, wind or rout:<r_s>")


def finite_pos(name, x):
    if x is None or not math.isfinite(x) or x <= 0:
        raise Refusal(f"{name} must be finite and > 0 (got {x})")
    return x


def evaluate(mass_kg, mdot=None, mdot_msun_yr=None, spin=0.0, metric="kerr", alpha=0.1,
             feeding_text=None, overrides=None, strict=True):
    """Pure evaluation: returns the record (no I/O).  Raises Refusal."""
    finite_pos("--bh-mass", mass_kg)
    m = mass_kg * 1000.0 / MSUN
    if (mdot is None) == (mdot_msun_yr is None):
        raise Refusal("give exactly one of --accretion-mdot and --accretion-mdot-msun-yr")
    if metric not in ("kerr", "schwarzschild"):
        raise Refusal(f"--metric {metric}: the selector needs an explicit --metric kerr or schwarzschild")
    a = 0.0 if metric == "schwarzschild" else spin
    if a is None or not math.isfinite(a) or abs(a) > SPIN_MAX:
        raise Refusal(f"--spin must satisfy |a| <= {SPIN_MAX} (the renderer clamps beyond it; got {a})")
    if alpha is None or not math.isfinite(alpha) or not (0.01 <= alpha <= 1):
        raise Refusal(f"--accretion-alpha must lie in [0.01, 1] (got {alpha})")
    mdot_edd_gs = l_edd(m) / (0.1 * C * C)
    if mdot is None:
        finite_pos("--accretion-mdot-msun-yr", mdot_msun_yr)
        mdot = mdot_msun_yr * MSUN / YR / mdot_edd_gs
    finite_pos("--accretion-mdot", mdot)
    feeding = parse_feeding(feeding_text)
    reg, boundary, eta, l_thin, thresholds = classify(mdot, a, alpha)
    r_in_rs = r_isco_m(a) / 2
    rec = {
        "schema": SCHEMA,
        "inputs": {"massKg": mass_kg, "massMsun": m, "mdot": mdot, "mdotMsunPerYr": mdot_msun_yr,
                   "spin": a, "metric": metric, "alpha": alpha, "feeding": feeding_text},
        "conventions": {"mdot": "Mdot / Mdot_Edd, Mdot_Edd = 10 L_Edd / c^2",
                        "LEdd": "4 pi G M c / kappa_es", "kappaEsCm2PerG": KAPPA_ES,
                        "lOverLEdd": "mdot eta(a) / 0.1 = Mdot / Mdot_Edd(eta)",
                        "lengthUnit": "r_s = 2GM/c^2"},
        "regime": reg, "boundary": boundary, "thresholds": thresholds,
        "derived": {"rIscoRs": {"value": r_in_rs, "rule": "kerr-isco-bpt72"},
                    "eta": {"value": eta, "rule": "nt-eta"},
                    "lOverLEdd": {"value": l_thin, "rule": "l-from-mdot"},
                    "mdotGPerS": {"value": mdot * mdot_edd_gs, "rule": "mdot-edd-10-ledd"}},
        "emittedFlags": [], "departures": [],
    }
    if reg != "thin":
        return rec
    try:
        ro, rule = r_out(m, mdot, alpha, a, feeding)
    except Refusal as e:
        if strict:
            raise
        rec["derived"]["rOutRs"] = {"value": None, "rule": "wind-no-rout", "note": str(e)}
        return rec
    if not ro > 1.5 * r_in_rs:
        raise Refusal(f"r_out {ro:.6g} r_s must exceed 1.5 r_isco = {1.5 * r_in_rs:.6g} r_s")
    rec["derived"]["rOutRs"] = {"value": ro, "rule": rule}
    grid = [r_in_rs * 1.0001 * (ro / (r_in_rs * 1.0001)) ** (i / 199) for i in range(200)]
    rec["derived"]["maxHOverRRad"] = {"value": max(h_over_r_rad(r, mdot, r_in_rs) for r in grid),
                                      "rule": "hrad-ss73"}
    rec["derived"]["tPeakK"] = {"value": teff_peak(m, mdot * mdot_edd_gs, r_in_rs), "rule": "ss73-tpeak"}
    rcp = ro
    if strict:
        if metric != "kerr" or float(a) == 0.0:
            raise Refusal("render needs --metric kerr with spin != 0 (the Kerr-Schild thin route); the "
                          "Schwarzschild route fails closed beyond a few hundred r_s at grazing cameras "
                          "(contract 25); use --accretion classify for a = 0")
    for k, v in (overrides or {}).items():
        if k not in OVERRIDABLE:
            raise Refusal(f"--accretion-override {k}: only {', '.join(OVERRIDABLE)} may be overridden in v1")
        if not v > 1.5 * r_in_rs:
            raise Refusal(f"--accretion-override rcp={v:g} must exceed 1.5 r_isco = {1.5 * r_in_rs:.6g} r_s")
        rec["departures"].append({"field": k, "derived": ro, "used": v})
        rcp = v
    if strict and rcp > R_OUT_MAX_KS_RS:
        raise Refusal(f"r_out {rcp:.6g} r_s exceeds the Kerr-Schild thin route limit {R_OUT_MAX_KS_RS:g} r_s "
                      f"(beyond it the route failed closed with step-limit rays); give --accretion-override rcp=<= "
                      f"{R_OUT_MAX_KS_RS:g} to render a truncated disk as a recorded departure")
    rec["derived"]["rcpUsedRs"] = {"value": rcp, "rule": "departure" if rcp != ro else rule}
    rec["emittedFlags"] = ["--disk-mdot-edd", repr(l_thin), "--disk-radiative-efficiency", repr(eta),
                           "--rcp", repr(rcp)]
    return rec


def flag_value(args, name):
    vals = [args[i + 1] for i, a in enumerate(args[:-1]) if a == name]
    return vals[0] if vals else None


def number(name, text):
    if text is None:
        return None
    try:
        return float(text)
    except ValueError:
        raise Refusal(f"{name} {text!r} is not a number")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--mode", choices=("auto", "classify"), required=True)
    ap.add_argument("--mass-kg")
    ap.add_argument("--mdot")
    ap.add_argument("--mdot-msun-yr")
    ap.add_argument("--spin", default="0.0")
    ap.add_argument("--metric")
    ap.add_argument("--alpha", default="0.1")
    ap.add_argument("--feeding")
    ap.add_argument("--override", action="append", default=[])
    ap.add_argument("--sidecar")
    ap.add_argument("render_args", nargs=argparse.REMAINDER,
                    help="after --: the remaining pipeline arguments, scanned for conflicts")
    ns = ap.parse_args(argv)
    rest = ns.render_args[1:] if ns.render_args[:1] == ["--"] else ns.render_args
    try:
        for f in NO_DUPLICATE_FLAGS:
            if rest.count(f) > 1:
                raise Refusal(f"{f} given more than once (the renderer reads the first, the selector would "
                              f"not know which one renders)")
        mass_kg = number("--bh-mass", ns.mass_kg)
        mdot = number("--accretion-mdot", ns.mdot)
        mdot_yr = number("--accretion-mdot-msun-yr", ns.mdot_msun_yr)
        spin = number("--spin", ns.spin)
        alpha = number("--accretion-alpha", ns.alpha)
        if mass_kg is None:
            raise Refusal("--bh-mass <kg> is required with --accretion")
        overrides = {}
        for o in ns.override:
            k, sep, v = o.partition("=")
            if not sep:
                raise Refusal(f"--accretion-override {o}: expected name=value")
            try:
                overrides[k.strip()] = float(v)
            except ValueError:
                raise Refusal(f"--accretion-override {o}: value must be a number")
            if not (math.isfinite(overrides[k.strip()]) and overrides[k.strip()] > 0):
                raise Refusal(f"--accretion-override {o}: value must be finite and > 0")
        if ns.metric is None:
            raise Refusal("--metric kerr|schwarzschild is required with --accretion (route defaults may differ)")
        rec = evaluate(mass_kg, mdot, mdot_yr, spin, ns.metric.lower(), alpha,
                       ns.feeding, overrides, strict=(ns.mode == "auto"))
        if ns.mode == "classify":
            print(json.dumps(rec, indent=1, sort_keys=True))
            return 0
        reasons = {
            "hot-adaf": "hot accretion flow (ADAF): needs a GRMHD snapshot route, not admitted by selector v1",
            "hot-lhaf": "luminous hot accretion flow (LHAF): needs a GRMHD snapshot route, not admitted by selector v1",
            "slim": "slim disk: no admitted slim model (parametric_slim_inspired_v1 is not admitted)",
            "super-eddington": "super-Eddington flow: needs the scattering route A flags, not admitted by selector v1",
        }
        if rec["regime"] != "thin":
            raise Refusal(f"regime {rec['regime']} (mdot {rec['inputs']['mdot']:.4g}, "
                          f"boundary {','.join(rec['boundary']) or '-'}): {reasons[rec['regime']]}")
        for f in CONFLICT_FLAGS:
            if f in rest:
                raise Refusal(f"{f} conflicts with --accretion auto (the selector derives it)")
        for f in OUTPUT_ALIASES:
            if f in rest:
                raise Refusal(f"{f}: give the image path as --output with --accretion auto")
        if flag_value(rest, "--output") is None:
            raise Refusal("--output <path> is required with --accretion auto (the sidecar sits next to it)")
        tm = flag_value(rest, "--teff-model")
        if tm is not None and tm.lower() != "nt":
            raise Refusal(f"--teff-model {tm} conflicts with the thin regime (Novikov-Thorne, nt)")
        kc = flag_value(rest, "--kerr-chart")
        if kc is None:
            rec["emittedFlags"] = ["--kerr-chart", "ks"] + rec["emittedFlags"]
        elif kc.lower() != "ks":
            raise Refusal(f"--kerr-chart {kc}: v1 renders on the Kerr-Schild chart only (the BL chart failed "
                          f"closed in every contract-25 probe)")
        dm = flag_value(rest, "--disk-mode")
        if dm is not None and dm.lower() != "thin":
            raise Refusal(f"--disk-mode {dm} conflicts with the thin regime")
        sm = flag_value(rest, "--source-model")
        if sm is None:
            rec["emittedFlags"] = ["--source-model", DEFAULT_THIN_ROUTE] + rec["emittedFlags"]
            rec["sourceModel"] = DEFAULT_THIN_ROUTE
        elif sm in THIN_ROUTES:
            rec["sourceModel"] = sm
        else:
            raise Refusal(f"--source-model {sm} is not a thin route ({', '.join(THIN_ROUTES)})")
        rec["selectorSHA256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        out = flag_value(rest, "--output")
        rec["renderOutput"] = out
        if ns.sidecar:
            side = Path(ns.sidecar)
            if not side.parent.is_dir():
                raise Refusal(f"sidecar directory {side.parent} does not exist")
            side.write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
        if rec["boundary"]:
            print(f"warn: accretion: regime thin at boundary {','.join(rec['boundary'])}", file=sys.stderr)
        for t in rec["emittedFlags"]:
            print(t)
        return 0
    except Refusal as e:
        print(f"error: accretion: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
