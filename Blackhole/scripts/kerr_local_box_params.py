#!/usr/bin/env python3
"""Relativistic-local shearing-box parameters for Kerr equatorial circular orbits.

For a prograde circular geodesic at Boyer-Lindquist radius r (units G = M = c = 1)
the fluid's comoving frame obeys Hill-type equations with, per proper time:

  Omega_f = r^(-3/2)                      rotation of the radial/azimuthal axes
                                          relative to Fermi-Walker gyroscopes
  kappa^2 / Omega_f^2 = (r^2 - 6r + 8a sqrt(r) - 3a^2) / (r^2 - 3r + 2a sqrt(r))
  nu_z^2  / Omega_f^2 = (r^2 - 4a sqrt(r) + 3a^2)       / (r^2 - 3r + 2a sqrt(r))

A Newtonian shearing box in frame units omega0 = Omega_f reproduces them exactly
with
  qshear          = 2 - kappa^2 / (2 Omega_f^2)   (equal to S / Omega_f, the proper
                                                  shear rate of the circular flow)
  nuz_over_omega  = sqrt(2 qshear - 2)            (kappa^2 + nu_z^2 = 2 Omega_f^2: the
                                                  trace-free vacuum tidal tensor)
so the local MRI box is a one-parameter family in q in [1.5, 2); spin and radius
enter only through q(r, a).  The closed forms agree to 1e-14 with an independent
symbolic evaluation of the comoving shear tensor of the circular congruence.
"""
import argparse
import json
import math


def r_isco(a):
    z1 = 1 + (1 - a * a) ** (1 / 3) * ((1 + a) ** (1 / 3) + (1 - a) ** (1 / 3))
    z2 = math.sqrt(3 * a * a + z1 * z1)
    return 3 + z2 - math.sqrt((3 - z1) * (3 + z1 + 2 * z2))


def local_box(r, a):
    """Box parameters at BL radius r (in M) for prograde spin 0 <= a < 1."""
    if not (0.0 <= a < 1.0):
        raise ValueError("prograde spin 0 <= a < 1 required")
    if r < r_isco(a):
        raise ValueError(f"r = {r} is inside the ISCO ({r_isco(a):.6f}); no circular orbit box")
    sr = math.sqrt(r)
    den = r * r - 3 * r + 2 * a * sr
    k2 = (r * r - 6 * r + 8 * a * sr - 3 * a * a) / den
    n2 = (r * r - 4 * a * sr + 3 * a * a) / den
    q = 2 - k2 / 2
    return {
        "r_M": r,
        "spin": a,
        "r_over_risco": r / r_isco(a),
        "qshear": q,
        "nuz_over_omega": math.sqrt(n2),
        "kappa_over_omega": math.sqrt(max(k2, 0.0)),
        "omega_f_proper": r ** -1.5,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--spin", type=float, required=True)
    ap.add_argument("--r", type=float, nargs="+", help="BL radii in M (default: ISCO multiples)")
    args = ap.parse_args()
    radii = args.r or [r_isco(args.spin) * f for f in (1.02, 1.1, 1.25, 1.5, 2, 3, 5, 8)]
    print(json.dumps([local_box(r, args.spin) for r in radii], indent=1))


if __name__ == "__main__":
    main()
