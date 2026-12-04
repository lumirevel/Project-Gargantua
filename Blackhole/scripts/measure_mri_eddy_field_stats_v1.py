#!/usr/bin/env python3
"""Measure the statistics of disk_mri_eddy_field_v1 in the units the MRI
literature uses (scale height H, orbits, dex), for
docs/realism/mri_eddy_literature_comparison_v1.md.

Uses the float64 port in validate_mri_eddy_field_v1.py (keep it in sync with
the shader).  Measured per radius:

  rms ln F        flux-factor log amplitude; rms ln T_eff = rms ln F / 4
  lambda_phi      1/e azimuthal correlation arc length (full circle, periodic)
  lambda_r        1/e radial correlation length (along ln r)
  tau_c           1/e correlation time following the local Kerr orbit
  tilt            major-axis angle from the azimuthal direction, from the
                  1/e region of a 2D autocorrelation on a local patch
                  (window-limited; indicative only)

Usage: measure_mri_eddy_field_stats_v1.py [--mdot M] [--sigma S]
--mdot 5.4e-7 is the 8000 K peak (mri_eddy_volume_v1 video); 0.1 the
validator's quasar default.
"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_mri_eddy_field_v1 import flux_factor  # noqa: E402

A, RIN, ETA = 0.92, 2.18, 0.0572
FIELD = {}  # extra flux_factor keywords (physics, life_orbits, k_phi_scale, m_outer)


def h_over_r(r, mdot):
    h = 1.5 * (mdot / ETA) * max(1.0 - np.sqrt(RIN / r), 0.0)
    return float(np.clip(h / r, 0.02, 0.3))


def lnf(r, phi, t, sigma, mdot):
    F, _, _ = flux_factor(r, phi, t, a=A, sigma=sigma, rInM=RIN, mdot=mdot, eta=ETA, **FIELD)
    return np.log(F)


def first_below(c, x):
    k = int(np.argmax(c < np.exp(-1.0)))
    if k == 0:
        return float("nan")
    # linear interpolation between k-1 and k
    c0, c1 = c[k - 1], c[k]
    return float(x[k - 1] + (x[k] - x[k - 1]) * (c0 - np.exp(-1.0)) / (c0 - c1))


def azimuthal_length(r0, sigma, mdot, epochs, n=2048):
    phi = np.linspace(-np.pi, np.pi, n, endpoint=False)
    acc = np.zeros(n)
    for t in epochs:
        f = lnf(np.full(n, r0), phi, np.full(n, t), sigma, mdot)
        f = f - f.mean()
        F = np.fft.fft(f)
        acc += np.fft.ifft(F * np.conj(F)).real
    c = acc / acc[0]
    return first_below(c[: n // 2], phi[: n // 2] - phi[0]) * r0


def radial_length(r0, sigma, mdot, epochs, n=1024, half=1.5):
    dl = np.linspace(-half, half, n)
    r = r0 * np.exp(dl)
    rng = np.random.default_rng(11)
    acc = None
    for t in epochs:
        for ph in rng.uniform(-np.pi, np.pi, 8):
            f = lnf(r, np.full(n, ph), np.full(n, t), sigma, mdot)
            f = f - f.mean()
            F = np.fft.fft(f, 2 * n)
            c = np.fft.ifft(F * np.conj(F)).real[:n] / (n - np.arange(n))
            acc = c if acc is None else acc + c
    c = acc / acc[0]
    return first_below(c, dl - dl[0]) * r0


def corr_time(r0, sigma, mdot, n_t=400, n_pts=64):
    om = 1.0 / (r0 ** 1.5 + A)
    period = 2 * np.pi / om
    t = np.linspace(0.0, 3.0 * period, n_t)
    rng = np.random.default_rng(3)
    phi0 = rng.uniform(-np.pi, np.pi, n_pts)
    t0 = rng.uniform(0, 1e4, n_pts)
    T = t0[:, None] + t[None, :]
    PHI = phi0[:, None] + om * t[None, :]
    f = lnf(np.full(T.shape, r0), PHI, T, sigma, mdot)
    f = f - f.mean()
    c = np.array([(f[:, : n_t - k] * f[:, k:]).mean() for k in range(n_t)])
    return first_below(c / c[0], t) / period


def tilt_deg(r0, sigma, mdot, epochs, half=0.6, n=256):
    L = half * r0
    x = np.linspace(-L, L, n)
    X, Y = np.meshgrid(x, x, indexing="ij")
    out = []
    for t in epochs:
        f = lnf(r0 * np.exp(X / r0), Y / r0, np.full(X.shape, t), sigma, mdot)
        f = f - f.mean()
        F = np.fft.fft2(f, s=(2 * n, 2 * n))
        c = np.fft.fftshift(np.fft.ifft2(F * np.conj(F)).real)
        c /= c[n, n]
        i, j = np.indices(c.shape)
        w = (c > np.exp(-1.0)).astype(float)
        dx_, dy_ = (i - n), (j - n)
        cov = np.array([[(w * dx_ * dx_).sum(), (w * dx_ * dy_).sum()],
                        [(w * dx_ * dy_).sum(), (w * dy_ * dy_).sum()]])
        ev, evec = np.linalg.eigh(cov)
        vx, vy = evec[:, 1]
        th = np.degrees(np.arctan2(vx, vy))
        th = (th + 90.0) % 180.0 - 90.0
        out.append(th)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mdot", type=float, default=5.4e-7)
    ap.add_argument("--sigma", type=float, default=0.8)
    ap.add_argument("--physics", choices=("v1", "v2"), default="v1")
    ap.add_argument("--life-orbits", type=float)
    ap.add_argument("--k-phi-scale", type=float)
    ap.add_argument("--m-outer", type=float)
    args = ap.parse_args()
    FIELD["physics"] = args.physics
    for k in ("life_orbits", "k_phi_scale", "m_outer"):
        if getattr(args, k) is not None:
            FIELD[k] = getattr(args, k)
    epochs = (0.0, 1234.0, 5678.0, 9999.0)
    print(f"mdot={args.mdot:g} sigma={args.sigma} a={A} field={FIELD}")
    for r0 in (6.0, 10.0, 20.0):
        hr = h_over_r(r0, args.mdot)
        H = hr * r0
        rng = np.random.default_rng(5)
        n = 20000
        s = lnf(np.full(n, r0), rng.uniform(-np.pi, np.pi, n),
                rng.uniform(0, 1e4, n), args.sigma, args.mdot).std()
        lp = azimuthal_length(r0, args.sigma, args.mdot, epochs)
        lr = radial_length(r0, args.sigma, args.mdot, epochs)
        tc = corr_time(r0, args.sigma, args.mdot)
        th = tilt_deg(r0, args.sigma, args.mdot, epochs)
        print(f"r={r0:4.0f}M H/r={hr:.3f} | rms lnF={s:.3f} rms lnT={s / 4:.3f} "
              f"({s / 4 / np.log(10):.3f} dex) | lambda_phi={lp / H:.1f}H ({lp / r0:.2f}r) "
              f"lambda_r={lr / H:.1f}H ({lr / r0:.2f}r) ratio={lp / lr:.1f} | "
              f"tau_c={tc:.2f} orbits | tilt {np.mean(th):+.0f} deg "
              f"(epochs {', '.join(f'{v:+.0f}' for v in th)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
