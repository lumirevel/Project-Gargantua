#!/usr/bin/env python3
"""Accretion regime selector, P0 prototype (stdlib only; design: docs/realism/accretion_regime_selector_design_v1.md).

Inputs are physical: M [Msun], accretion rate (mdot = Mdot / Mdot_Edd with
Mdot_Edd = L_Edd / (0.1 c^2), or Mdot in Msun/yr), spin a*, viscosity alpha,
feeding (binary: P_orb + donor mass; agn: self-gravity radius; or explicit).
Outputs: regime + boundary flag, derived disk parameters, renderer route.
Thresholds and the self-gravity formula are literature values still to be
characterised (P1); nothing here is a contract.
"""
import math, sys, json

G = 6.674e-8; C = 2.998e10; MSUN = 1.989e33; SIGMA = 5.6704e-5; YR = 3.156e7
KAPPA_ES = 0.4  # cm^2/g, same as the renderer's kappaEs 0.04 m^2/kg

def r_isco_m(a):
    z1 = 1 + (1 - a*a)**(1/3) * ((1 + a)**(1/3) + (1 - a)**(1/3))
    z2 = math.sqrt(3*a*a + z1*z1)
    return 3 + z2 - math.copysign(math.sqrt((3 - z1)*(3 + z1 + 2*z2)), a)

def eta_nt(a):
    return 1 - math.sqrt(1 - 2/(3*r_isco_m(a)))

def l_edd(m):  # erg/s
    return 4*math.pi*G*m*MSUN*C/KAPPA_ES

def classify(m, mdot, a, alpha):
    """mdot in units of L_Edd/(0.1 c^2).  Returns (regime, boundary, notes)."""
    eta = eta_nt(a)
    l_ratio_thin = mdot * eta / 0.1          # L/L_Edd if the flow were a thin disk
    mdot_crit = alpha**2                       # Narayan & Yi 1995 order of magnitude (P1: verify, Esin+1997 ~1.3 alpha^2)
    notes = []
    bounds = [("riaf", 0.0, mdot_crit), ("thin", mdot_crit, None), ("slim", None, 10.0), ("super-eddington", 10.0, math.inf)]
    if mdot < mdot_crit:
        reg = "riaf"
    elif l_ratio_thin <= 0.3:                  # McClintock+2006 continuum-fitting thin-disk bound
        reg = "thin"
    elif mdot <= 10.0:
        reg = "slim"
    else:
        reg = "super-eddington"
    # boundary zone: within a factor 3 of a threshold (state transitions, hysteresis)
    edges = [("riaf|thin", mdot / mdot_crit), ("thin|slim", l_ratio_thin / 0.3), ("slim|super", mdot / 10.0)]
    boundary = [n for n, x in edges if 1/3 <= x <= 3]
    return reg, boundary, eta, l_ratio_thin, mdot_crit

def h_over_r_rad(r_rs, mdot, eta, r_in_rs):
    # H_rad = 3 kappa Mdot /(8 pi c) * (1 - sqrt(r_in/r));  Mdot = mdot L_Edd/(0.1 c^2)
    # => H_rad / r_s = (3/4) (mdot/0.1) * 0.5 ... written out below in r_s units
    # H = (3/2)(Mdot c^2/L_Edd) GM/c^2 f = (3/4)(mdot/0.1) r_s f
    f = max(1 - math.sqrt(r_in_rs / r_rs), 0)
    return 0.75 * (mdot / 0.1) * f / r_rs

def h_over_r_gas(r_rs, m, mdot_gs, alpha, r_in_rs):
    # Frank, King & Raine (2002) eq. 5.49 (gas pressure, Kramers opacity)
    r_cm = r_rs * 2*G*m*MSUN/C**2
    f = max(1 - math.sqrt(r_in_rs / r_rs), 1e-6)**0.25
    return 1.7e-2 * alpha**-0.1 * (mdot_gs/1e16)**0.15 * m**-0.375 * (r_cm/1e10)**0.125 * f**0.6

def teff_peak(m, mdot_gs, r_in_rs):
    rs = 2*G*m*MSUN/C**2
    r = 49/36 * r_in_rs * rs
    t4 = 3*G*m*MSUN*mdot_gs/(8*math.pi*SIGMA*r**3) * (1 - math.sqrt(r_in_rs*rs/r))
    return t4**0.25

def r_out(m, mdot, alpha, a, feeding, regime):
    rs = 2*G*m*MSUN/C**2
    if feeding.get("kind") == "explicit":
        return feeding["r_out_rs"], "explicit"
    if regime == "riaf":
        # A hot flow has no thin-disk edge; it extends to roughly the Bondi radius.
        # The GRMHD route renders its own data domain, so no r_out is derived.
        return float("nan"), "n/a (RIAF: data domain / Bondi radius)"
    if feeding.get("kind") == "binary":
        q = m / feeding["donor_msun"]
        p = feeding["p_orb_days"] * 86400
        sep = (G*(m + feeding["donor_msun"])*MSUN*p*p/(4*math.pi**2))**(1/3)
        rl = sep * 0.49*q**(2/3)/(0.6*q**(2/3) + math.log(1 + q**(1/3)))   # Eggleton 1983
        return 0.8*rl/rs, "0.8 R_L (tidal truncation, Paczynski 1977; Eggleton R_L)"
    if feeding.get("kind") == "agn":
        l_ratio = max(mdot * eta_nt(a)/0.1, 1e-6)
        rsg = 2150 * (m/1e9)**(-2/9) * l_ratio**(4/9) * alpha**(2/9)   # Laor & Netzer 1989 (P1: verify)
        return rsg, "self-gravity radius (Laor & Netzer 1989, to verify)"
    return feeding["r_out_rs"], "explicit"

def run(name, m, mdot=None, mdot_msun_yr=None, a=0.0, alpha=0.1, feeding=None):
    le = l_edd(m)
    mdot_edd_gs = le / (0.1*C*C)
    if mdot is None:
        mdot = mdot_msun_yr*MSUN/YR / mdot_edd_gs
    mdot_gs = mdot * mdot_edd_gs
    reg, boundary, eta, lthin, mcrit = classify(m, mdot, a, alpha)
    r_in_rs = r_isco_m(a)/2
    ro, ro_src = r_out(m, mdot, alpha, a, feeding or {"kind": "agn"}, reg)
    if reg == "riaf":
        return dict(name=name, M=m, mdot=mdot, L_over_LEdd_if_thin=lthin, mdot_crit=mcrit, regime=reg,
                    boundary=boundary, a=a, eta=eta, r_isco_rs=r_in_rs, r_out_rs=ro, r_out_source=ro_src,
                    max_HoverR_rad=float("nan"), HoverR_gas_at_rout=float("nan"), Teff_peak_K=float("nan"))
    rs_grid = [r_in_rs*1.0001*(ro/(r_in_rs*1.0001))**(i/199) for i in range(200)]
    hr_rad = max(h_over_r_rad(r, mdot, eta, r_in_rs) for r in rs_grid)
    hr_gas_out = h_over_r_gas(ro, m, mdot_gs, alpha, r_in_rs)
    out = dict(name=name, M=m, mdot=mdot, L_over_LEdd_if_thin=lthin, mdot_crit=mcrit, regime=reg,
               boundary=boundary, a=a, eta=eta, r_isco_rs=r_in_rs, r_out_rs=ro, r_out_source=ro_src,
               max_HoverR_rad=hr_rad, HoverR_gas_at_rout=hr_gas_out, Teff_peak_K=teff_peak(m, mdot_gs, r_in_rs))
    return out

CASES = [
    ("Sgr A*", 4.3e6, None, 1e-8, 0.5, 0.1, {"kind": "agn"}),
    ("M87*", 6.5e9, None, 1e-3, 0.9, 0.1, {"kind": "agn"}),
    ("Cyg X-1 (soft ~0.02 L_Edd)", 21.0, 0.02*0.1/eta_nt(0.95), None, 0.95, 0.1, {"kind": "binary", "p_orb_days": 5.6, "donor_msun": 40.0}),
    ("LMC X-3 (thin, ~0.1 L_Edd)", 7.0, 0.1*0.1/eta_nt(0.25), None, 0.25, 0.1, {"kind": "binary", "p_orb_days": 1.7, "donor_msun": 3.6}),
    ("quasar 1e8, L=0.1 L_Edd", 1e8, 0.1*0.1/eta_nt(0.8), None, 0.8, 0.1, {"kind": "agn"}),
    ("NLS1 1e6, mdot 5", 1e6, 5.0, None, 0.5, 0.1, {"kind": "agn"}),
    ("ULX 10, mdot 100", 10.0, 100.0, None, 0.0, 0.1, {"kind": "binary", "p_orb_days": 2.5, "donor_msun": 15.0}),
    ("current T3/W3: 1e8, L=0.001 L_Edd", 1e8, 0.001*0.1/eta_nt(0.8), None, 0.8, 0.1, {"kind": "explicit", "r_out_rs": 20.0}),
]

if __name__ == "__main__":
    rows = [run(*c) for c in CASES]
    if "--json" in sys.argv:
        print(json.dumps(rows, indent=1)); sys.exit()
    for o in rows:
        print(f"{o['name']:<36} mdot={o['mdot']:9.3g} L/LEdd(thin)={o['L_over_LEdd_if_thin']:8.3g} -> {o['regime']:<15} "
              f"bnd={','.join(o['boundary']) or '-':<10} eta={o['eta']:.3f} r_in={o['r_isco_rs']:.2f} "
              f"r_out={o['r_out_rs']:9.3g} rs  H/r_rad,max={o['max_HoverR_rad']:7.3g} H/r_gas(r_out)={o['HoverR_gas_at_rout']:7.3g} "
              f"Tpeak={o['Teff_peak_K']:9.3g} K")
