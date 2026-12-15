#!/usr/bin/env python3
"""V1.4 gate R1: independent check of kerr_local_box_params.tile_scale_factors.

Recomputes the three tile-scale ratios from the equatorial Kerr BL metric
components by finite differences, sharing no closed form with the builder:
  - prograde circular Omega from d/dr(g_tt + 2 g_tphi W + g_phiphi W^2) = 0,
  - ZAMO Lorentz factor gamma = alpha u^t,
  - vertical epicyclic frequency per proper time from the theta geodesic
    (g_thth thetadot^2 = -1 - U(theta), omega^2 = U''/(2 g_thth)).
Ratios (relativistic / Newtonian tile extent, same c_s):
  radial  = (Omega_K/nu_z) / sqrt(g_rr)
  azimuth = (Omega_K/nu_z) * r / (gamma sqrt(g_phiphi))
and nu_z/Omega_f against sqrt(2q - 2).
"""
import os
import sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Blackhole", "scripts"))
import kerr_local_box_params as K


def metric(r, a, th=np.pi / 2):
    s2, c2 = np.sin(th) ** 2, np.cos(th) ** 2
    sig = r * r + a * a * c2
    dl = r * r - 2 * r + a * a
    gtt = -(1 - 2 * r / sig)
    gtp = -2 * a * r * s2 / sig
    gpp = (r * r + a * a + 2 * a * a * r * s2 / sig) * s2
    grr = sig / dl
    gthth = sig
    return gtt, gtp, gpp, grr, gthth


def omega(r, a, h=1e-5):
    # geodesic circular orbit: d/dr (gtt + 2 gtp W + gpp W^2) = 0, prograde root
    d = [(metric(r + h, a)[i] - metric(r - h, a)[i]) / (2 * h) for i in range(3)]
    disc = d[1] ** 2 - d[0] * d[2]
    return (-d[1] + np.sqrt(disc)) / d[2]


def ut(r, a, W):
    gtt, gtp, gpp, _, _ = metric(r, a)
    return 1 / np.sqrt(-(gtt + 2 * gtp * W + gpp * W * W))


def nu_z_proper(r, a, W, h=1e-4):
    """Vertical epicyclic frequency per proper time from the theta-geodesic equation."""
    # Effective vertical restoring: for circular equatorial orbit with E, L conserved,
    # d^2 theta/dtau^2 = -(1/2 g_thth) d/dtheta[ g^{tt}E^2 - 2g^{tphi}EL + g^{phiphi}L^2 ] ...
    gtt, gtp, gpp, _, _ = metric(r, a)
    u_t = ut(r, a, W)
    E = -(gtt + gtp * W) * u_t
    L = (gtp + gpp * W) * u_t

    def V(th):
        gtt, gtp, gpp, _, _ = metric(r, a, th)
        det = gtp * gtp - gtt * gpp
        # inverse metric (t,phi block)
        git, gitp, gipp = -gpp / det, gtp / det, -gtt / det
        return git * E * E - 2 * gitp * E * L + gipp * L * L   # = -1 - g_thth (dth/dtau)^2 ... => potential

    th0 = np.pi / 2
    d2 = (V(th0 + h) - 2 * V(th0) + V(th0 - h)) / h ** 2
    return np.sqrt(d2 / (2 * metric(r, a)[4]))


worst = 0.0
rows = []
for a in (0.0, 0.5, 0.9, 0.998):
    risco = K.r_isco(a)
    for x in (1.1, 1.5, 2.0, 4.0, 8.0):
        r = x * risco
        W = omega(r, a)
        gtt, gtp, gpp, grr, _ = metric(r, a)
        u_t = ut(r, a, W)
        # ZAMO: n_mu = (-alpha,0,0,0), alpha^2 = -1/g^{tt}
        det = gtp * gtp - gtt * gpp
        alpha = np.sqrt(1 / (gpp / det))
        gam = alpha * u_t
        nu = nu_z_proper(r, a, W)
        Of = r ** -1.5                     # comoving-frame rotation used by the mapping (tau units)
        nu_rel = nu / Of
        H = 1.0 / nu                       # c_s * r^-1/2 convention cancels in the ratio below
        HN = r ** 1.5                      # Newtonian: H_N = c_s / Omega_K with Omega_K = r^-1.5
        radial = (H / HN) / np.sqrt(grr) * 1.0   # proper radial length -> BL dr; Newtonian dr = length
        azim = (H / HN) / (gam * np.sqrt(gpp)) * r   # proper azimuthal length in ZAMO frame -> dphi; Newtonian dphi = length / r
        fu, fp, q = (float(v[0]) for v in K.tile_scale_factors(np.array([r]), a))
        e = max(abs(radial / fu - 1), abs(azim / fp - 1), abs(nu_rel / np.sqrt(2 * q - 2) - 1))
        worst = max(worst, e)
        rows.append((a, x, fu, radial, fp, azim, np.sqrt(2 * q - 2), nu_rel, e))
print(" a     r/rISCO  du_f(builder) du_f(metric)  dphi_f(builder) dphi_f(metric)  nu(q) nu(metric)  relerr")
for t in rows:
    print(f"{t[0]:5.3f} {t[1]:5.1f}   {t[2]:.6f}   {t[3]:.6f}     {t[4]:.6f}     {t[5]:.6f}    {t[6]:.5f} {t[7]:.5f}  {t[8]:.1e}")
print(f"R1 max relative error {worst:.2e} -> {'PASS' if worst <= 1e-5 else 'FAIL'} (tolerance 1e-5, finite differences)")
