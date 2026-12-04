#!/usr/bin/env python3
"""Relativistic correction R(r) to the mri-eddy-volume-v1 scale height.

Radiation-pressure-dominated slab: H = kappa F / (c omega_z^2), with F the
local flux and omega_z the vertical epicyclic frequency.  The shader's
Newtonian H_N = 1.5 (mdot/eta) (1 - sqrt(r_in/r)) M uses the Newtonian flux
and Omega_N^2 = r^-3.  So H = H_N * R with

  R = (F_PT / F_N) * K_z,
  K_z = Omega_N^2 / omega_z^2 = r^-3 (r^1.5 + a)^2 / (1 - 4 a r^-1.5 + 3 a^2 r^-2)

(prograde Kerr circular orbit, BL r in M; omega_z^2 = Omega^2 (1 - 4a r^-1.5
+ 3a^2 r^-2), Omega = 1/(r^1.5 + a)).  F_PT / F_N is the Page-Thorne
correction (disk_nt_flux_correction in disk_models.metal; closed form below).

Prints R(r) for a few spins and max R over the admitted spin range, which
sets the slab envelope factor in volume_rt.metal.
"""
import math
import sys


def isco(a):
    z1 = 1 + (1 - a * a) ** (1 / 3) * ((1 + a) ** (1 / 3) + (1 - a) ** (1 / 3))
    z2 = math.sqrt(3 * a * a + z1 * z1)
    return 3 + z2 - math.copysign(math.sqrt((3 - z1) * (3 + z1 + 2 * z2)), a)


def pt_flux(r, r0, a):
    x, x0 = math.sqrt(r), math.sqrt(r0)
    t = math.acos(a)
    x1 = 2 * math.cos((t - math.pi) / 3)
    x2 = 2 * math.cos((t + math.pi) / 3)
    x3 = -2 * math.cos(t / 3)
    q = x - x0 - 1.5 * a * math.log(x / x0)
    for xi, xj, xk in ((x1, x2, x3), (x2, x1, x3), (x3, x1, x2)):
        q -= 3 * (xi - a) ** 2 / (xi * (xi - xj) * (xi - xk)) * math.log((x - xi) / (x0 - xi))
    return 1.5 * q / (4 * math.pi * r * x * x * (x ** 3 - 3 * x + 2 * a))


def ratio(r, a, r0=None):
    r0 = isco(a) if r0 is None else r0
    fn = 3 / (8 * math.pi) * r ** -3 * (1 - math.sqrt(r0 / r))
    rel = pt_flux(r, r0, a) / fn
    kz = r ** -3 * (r ** 1.5 + a) ** 2 / (1 - 4 * a * r ** -1.5 + 3 * a * a / (r * r))
    return rel, kz, rel * kz


def main():
    for a in (0.0, 0.5, 0.92, 0.998):
        r0 = isco(a)
        row = []
        for r in (r0 * 1.01, r0 * 1.2, 3, 4, 6, 10, 20, 60, 300):
            if r <= r0:
                continue
            rel, kz, R = ratio(r, a)
            row.append(f"r={r:6.2f}: PT/N={rel:.3f} Kz={kz:.3f} R={R:.3f}")
        print(f"a={a} r_isco={r0:.4f}")
        print("   " + "\n   ".join(row))
    worst = (0.0, None)
    for i in range(0, 1999):
        a = -0.999 + i * 0.001
        r0 = isco(a)
        for k in range(1, 400):
            r = r0 * (1 + 1e-4 * (1.03 ** k))
            if r > 2000:
                break
            R = ratio(r, a, r0)[2]
            if R > worst[0]:
                worst = (R, (a, r))
    print(f"max R over a in [-0.999, 0.999], r in (r_isco, 2000]: {worst[0]:.4f} at a={worst[1][0]:.3f}, r={worst[1][1]:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
