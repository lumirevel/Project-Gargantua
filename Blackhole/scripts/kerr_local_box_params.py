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


def tile_scale_factors(r, a):
    """Mosaic tile extents relative to the Newtonian q = 1.5 mapping.

    For a box of Lx x Ly scale heights with H = c_s / nu_z (proper) and the
    sound speed of the Newtonian convention, c_s = (H/r)_N * r^(-1/2):

      radial    du   / du_N   = sqrt(Delta) / (r nu)            (proper radial length)
      azimuthal dphi / dphi_N = r^2 / (nu gamma sqrt(A))        (Lorentz-contracted in
                                                                 the ZAMO frame)
    with nu = nu_z / Omega_f = sqrt(2q - 2), Delta = r^2 - 2r + a^2,
    A = (r^2 + a^2)^2 - a^2 Delta and gamma the fluid Lorentz factor relative to
    the ZAMO.  r is the Boyer-Lindquist radius in M (array), 0 <= a < 1.  Inside
    the ISCO there is no circular-orbit box; the factors are held at their ISCO
    values there (a texture continuation, not a plunging-region model).
    Returns (du_factor, dphi_factor, q).
    """
    import numpy as np
    if not (0.0 <= a < 1.0):
        raise ValueError("prograde spin 0 <= a < 1 required")
    r = np.maximum(np.asarray(r, dtype=np.float64), r_isco(a))
    sr = np.sqrt(r)
    den = r * r - 3 * r + 2 * a * sr
    q = 2 - (r * r - 6 * r + 8 * a * sr - 3 * a * a) / den / 2
    nu = np.sqrt(np.maximum(2 * q - 2, 1e-300))
    delta = r * r - 2 * r + a * a
    big_a = (r * r + a * a) ** 2 - a * a * delta
    v = (1 / (r ** 1.5 + a) - 2 * a * r / big_a) * big_a / (r * r * np.sqrt(delta))
    gamma = 1 / np.sqrt(1 - v * v)
    return np.sqrt(delta) / (r * nu), r * r / (nu * gamma * np.sqrt(big_a)), q


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--spin", type=float, required=True)
    ap.add_argument("--r", type=float, nargs="+", help="BL radii in M (default: ISCO multiples)")
    args = ap.parse_args()
    radii = args.r or [r_isco(args.spin) * f for f in (1.02, 1.1, 1.25, 1.5, 2, 3, 5, 8)]
    print(json.dumps([local_box(r, args.spin) for r in radii], indent=1))


if __name__ == "__main__":
    main()
