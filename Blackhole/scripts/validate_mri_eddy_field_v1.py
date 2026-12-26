#!/usr/bin/env python3
"""Statistical contract check for mri-eddy-thin-disk-v1 (realism profile 8).

This is a float64 NumPy port of comp_mri_eddy_flux_factor_v1 in
Metal/Compose/helpers.metalh.  It checks the properties the source model
declares, independently of the renderer:

  1. mean flux preservation      <F> = 1 over phase/time ensembles
  2. temporal continuity         no jumps at generation boundaries
  3. azimuthal seam              F(phi = -pi) == F(phi = +pi)
  4. stationarity                variance does not drift with epoch
  5. bounded winding             no thin radial stripes after many orbits
                                 (radial ln F gradient stays bounded)

Keep the constants in sync with the shader.  Exit status is non-zero on
failure.
"""
import argparse
import sys

import numpy as np

M32 = np.uint64(0xFFFFFFFF)


def _h_ratio(rM, rInM, a):
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from kerr_scale_height_ratio_v1 import ratio
    f = np.vectorize(lambda r: ratio(float(r), a, rInM)[2] if r > rInM * (1 + 1e-7) else 0.0)
    return f(rM)


def hash01(x, y, salt):
    x = np.asarray(x, dtype=np.int64).astype(np.uint64) & M32
    y = np.asarray(y, dtype=np.int64).astype(np.uint64) & M32
    s = np.asarray(salt, dtype=np.int64).astype(np.uint64) & M32
    h = ((x * np.uint64(0x9E3779B1)) & M32) \
        ^ ((((y + np.uint64(0x7F4A7C15)) & M32) * np.uint64(0x85EBCA77)) & M32) \
        ^ ((((s + np.uint64(0x165667B1)) & M32) * np.uint64(0xC2B2AE3D)) & M32)
    h ^= h >> np.uint64(15)
    h = (h * np.uint64(0x2C1B3C6D)) & M32
    h ^= h >> np.uint64(12)
    h = (h * np.uint64(0x297A2D39)) & M32
    h ^= h >> np.uint64(15)
    return (h & np.uint64(0xFFFFFF)).astype(np.float64) / 16777216.0


def flux_factor(rM, phi, tM, a=0.92, sigma=0.8, rInM=2.18, mdot=0.1, eta=0.0572,
                physics="v1", life_orbits=None, k_phi_scale=None, m_outer=4.0,
                detail=None, fine_life=0.5, fine_k_phi=0.5, z_over_r=0.0):
    """Vectorized port; returns (F, delta_normalized, damped_variance).

    physics "v1" mirrors the default shader field; "v2" the calibrated field
    of --mri-eddy-physics v2 (lifetime 2 orbits, k_phi scale 0.2,
    relativistic H, H/r floor 0.005).  life_orbits / k_phi_scale override
    the version's value (measurement scans only).  detail (--disk-cloud-detail,
    scale heights) adds the 40 fine modes at height z_over_r and two return
    values, the unit-variance density and small-heating fields."""
    v2 = physics == "v2"
    if life_orbits is None:
        life_orbits = 2.0 if v2 else 0.5
    if k_phi_scale is None:
        k_phi_scale = 0.2 if v2 else 1.0
    rM = np.asarray(rM, dtype=np.float64)
    phi = np.asarray(phi, dtype=np.float64)
    tM = np.asarray(tM, dtype=np.float64)
    rM, phi, tM = np.broadcast_arrays(rM, phi, tM)
    mode_count, band_width, k_lo = 24, 0.6, 2.0
    lnr = np.log(rM)
    omega = 1.0 / (rM ** 1.5 + a)
    shear = 1.5 * rM ** 1.5 * omega ** 2
    hM = 1.5 * (max(mdot, 0.0) / max(eta, 0.03)) * np.maximum(1.0 - np.sqrt(rInM / rM), 0.0)
    if v2:
        # relativistic H ratio (disk_mri_eddy_h_ratio_v2), unclamped
        hM = hM * _h_ratio(rM, rInM, a)
    h_over_r = np.clip(hM / rM, 0.005 if v2 else 0.02, 0.3)
    k_cut = np.clip(np.pi / h_over_r, 8.0, 80.0)
    fine = bool(detail)
    if fine:
        k_cut = np.clip(np.pi / h_over_r, 8.0, 8192.0)
        k_cut_d = np.clip(2.0 * np.pi / (detail * h_over_r), 8.0, 8192.0)
        dens, var_dens = np.zeros_like(rM), np.zeros_like(rM)
        heat, var_heat = np.zeros_like(rM), np.zeros_like(rM)
        b0_min = int(np.floor(np.log(rM.min()) / band_width))
        bands = np.arange(b0_min, int(np.floor(np.log(rM.max()) / band_width)) + 2)
        r_b = np.maximum(np.exp(bands * band_width), 1.02 * rInM)
        h_b = 1.5 * (max(mdot, 0.0) / max(eta, 0.03)) * (1.0 - np.sqrt(rInM / r_b)) / r_b
        if v2:
            h_b = h_b * _h_ratio(r_b, rInM, a)
        spans = np.clip(np.log(5.2 * np.pi / (detail * np.clip(h_b, 0.005, 0.3)) / 128.0), np.log(2.0), np.log(64.0))
    log_span = np.log(128.0 / k_lo)
    u = lnr / band_width
    b0 = np.floor(u)
    bt = u - b0
    delta = np.zeros_like(rM)
    var_d = np.zeros_like(rM)
    var_r = np.zeros_like(rM)
    k_phi_base = k_phi_scale
    for bi in range(2):
        band_f = b0 + bi
        band_w = np.cos(0.5 * np.pi * bt) if bi == 0 else np.sin(0.5 * np.pi * bt)
        band_i = band_f.astype(np.int64)
        r_band = np.exp(band_f * band_width)
        omega_band = 1.0 / (np.maximum(r_band, 1.0) ** 1.5 + a)
        tau = life_orbits * 2.0 * np.pi / omega_band
        offset = hash01(band_i, 0x51, 0x7B)
        for layer in range(2):
            k_phi_scale = k_phi_base
            s = tM / tau + offset + 0.5 * layer
            gen_f = np.floor(s)
            f = s - gen_f
            env = np.sin(np.pi * f) * band_w
            age = f * tau
            gen = gen_f.astype(np.int64)
            key = ((band_i.astype(np.uint64) & M32) * np.uint64(2654435761)
                   + np.uint64(layer * 0x632BE5AB)) & M32
            key = key.astype(np.int64)
            for n in range(mode_count + (40 if fine else 0)):
                if n == mode_count:      # fine modes: their own, shorter clock
                    tau_f = fine_life * 2.0 * np.pi / omega_band
                    s = tM / tau_f + offset + 0.5 * layer
                    gen_f = np.floor(s)
                    env = np.sin(np.pi * (s - gen_f)) * band_w
                    age = (s - gen_f) * tau_f
                    gen = gen_f.astype(np.int64)
                    k_phi_scale = fine_k_phi
                hk = hash01(gen, key, n * 4)
                ha = hash01(gen, key, n * 4 + 1)
                hp = hash01(gen, key, n * 4 + 2)
                span = None if n < mode_count else spans[band_i - b0_min]
                k = k_lo * np.exp(hk * log_span) if n < mode_count else 128.0 * np.exp(hk * span)
                ang = 2.0 * np.pi * ha
                kr = k * np.cos(ang)
                k_phi = k_phi_scale if v2 else 1.0
                m_x = (k_phi * k if v2 else k) * np.sin(ang) + 0.5
                m = np.floor(m_x)
                # fine: a wave within 1/32 of a rounding tie fades to nothing there
                tie = np.minimum(32.0 * np.minimum(m_x - m, 1.0 - (m_x - m)), 1.0) if n >= mode_count else 1.0
                m = np.where(np.abs(m) < 1.0, np.where(np.sin(ang) >= 0.0, 1.0, -1.0), m)
                # fine: same power per octave as the 24 modes over 6 octaves
                roll = k * k / (k * k + k_lo * k_lo) if n < mode_count else np.sqrt(span * 4.0 / np.log(2.0) / 40.0)
                w = k ** (-1.0 / 3.0) * roll * tie * (m * m / (m * m + m_outer ** 2))
                kr_eff = kr + m * age * shear
                damp = np.exp(-0.5 * (kr_eff ** 2 + m * m) / k_cut ** 2)
                amp = env * w
                phase = 2.0 * np.pi * hp + kr * lnr + m * (phi - omega * age)
                delta += amp * damp * np.sin(phase)
                var_d += 0.5 * amp * amp * damp * damp
                var_r += 0.5 * amp * amp
                if fine:
                    ad = amp * np.exp(-0.5 * (kr_eff ** 2 + m * m) / k_cut_d ** 2)
                    pz = np.hypot(kr, m) * (2.0 * hash01(gen, key, n * 4 + 3) - 1.0) * 4.0 * z_over_r
                    dens += ad * np.sin(phase + pz)
                    var_dens += 0.5 * ad * ad
                    ah = ad - amp * damp
                    heat += ah * np.sin(phase + 0.25 * pz)
                    var_heat += 0.5 * ah * ah
    dn = delta / np.sqrt(var_r)
    vn = var_d / var_r
    lnF = np.clip(sigma * dn - 0.5 * sigma * sigma * vn, -6.0, 6.0)
    if fine:
        return np.exp(lnF), dn, vn, dens / np.sqrt(var_dens), heat / np.sqrt(np.maximum(var_heat, 1e-12))
    return np.exp(lnF), dn, vn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sigma", type=float, default=0.8)
    ap.add_argument("--physics", choices=("v1", "v2"), default="v1")
    args = ap.parse_args()
    rng = np.random.default_rng(7)
    failures = []

    # 1. mean flux over a large (r, phi, t) ensemble, per radius band.
    for r in (4.0, 8.0, 15.0, 30.0):
        n = 6000
        F, _, _ = flux_factor(np.full(n, r), rng.uniform(-np.pi, np.pi, n),
                              rng.uniform(-5000, 5000, n), sigma=args.sigma, physics=args.physics)
        mean = F.mean()
        sem = F.std() / np.sqrt(n)
        ok = abs(mean - 1.0) < max(4.0 * sem, 0.01)
        print(f"[mean-flux] r={r:5.1f}M <F>={mean:.4f} +- {sem:.4f} rms(lnF)={np.log(F).std():.3f} {'ok' if ok else 'FAIL'}")
        if not ok:
            failures.append(f"mean flux r={r}")

    # 2. temporal continuity: dt = 0.05 M, worst step over many generations.
    for r in (4.0, 10.0, 25.0):
        t = np.arange(-3000.0, 3000.0, 0.05)
        F, _, _ = flux_factor(np.full(t.shape, r), np.full(t.shape, 0.7), t, sigma=args.sigma, physics=args.physics)
        step = np.abs(np.diff(np.log(F))).max()
        omega = 1.0 / (r ** 1.5 + 0.92)
        # A wave advected at Omega with m <= ~k_cut moves its phase by at
        # most m*Omega*dt; sigma * that bounds a continuous change.
        bound = args.sigma * 80.0 * omega * 0.05 * 3.0 + 1e-3
        ok = step < bound
        print(f"[continuity] r={r:5.1f}M max|dlnF|/0.05M={step:.4f} bound={bound:.4f} {'ok' if ok else 'FAIL'}")
        if not ok:
            failures.append(f"continuity r={r}")

    # 2b. radial continuity: no seams in r (e.g. from r-dependent mode sets).
    worst = 0.0
    for t0 in (0.0, 777.0, 1.0e4):
        r0 = np.exp(np.linspace(np.log(2.3), np.log(60.0), 20000))
        F0, _, _ = flux_factor(r0, np.full(r0.shape, 0.3), np.full(r0.shape, t0), sigma=args.sigma, physics=args.physics)
        F1, _, _ = flux_factor(r0 * (1.0 + 1e-6), np.full(r0.shape, 0.3), np.full(r0.shape, t0), sigma=args.sigma, physics=args.physics)
        worst = max(worst, float(np.abs(np.log(F1) - np.log(F0)).max()))
    ok = worst < 2e-3
    print(f"[radial-continuity] max|dlnF| for dln r=1e-6: {worst:.2e} {'ok' if ok else 'FAIL'}")
    if not ok:
        failures.append("radial continuity")

    # 3. azimuthal seam.
    r = rng.uniform(3.0, 40.0, 2000)
    t = rng.uniform(-4000, 4000, 2000)
    Fa, _, _ = flux_factor(r, np.full(r.shape, -np.pi), t, sigma=args.sigma, physics=args.physics)
    Fb, _, _ = flux_factor(r, np.full(r.shape, np.pi), t, sigma=args.sigma, physics=args.physics)
    seam = np.abs(np.log(Fa) - np.log(Fb)).max()
    ok = seam < 1e-6
    print(f"[seam] max|lnF(-pi)-lnF(+pi)|={seam:.2e} {'ok' if ok else 'FAIL'}")
    if not ok:
        failures.append("seam")

    # 4. stationarity and 5. bounded winding: compare an early and a late
    #    epoch (~100 inner orbits apart).
    rr = np.exp(np.linspace(np.log(3.0), np.log(40.0), 4000))
    stats = []
    for t0 in (0.0, 1.0e4):
        grads, sds = [], []
        for ph in np.linspace(-np.pi, np.pi, 12, endpoint=False):
            F, _, _ = flux_factor(rr, np.full(rr.shape, ph), np.full(rr.shape, t0), sigma=args.sigma, physics=args.physics)
            lnF = np.log(F)
            grads.append(np.abs(np.diff(lnF) / np.diff(np.log(rr))).max())
            sds.append(lnF.std())
        stats.append((float(np.mean(sds)), float(np.max(grads))))
    sd0, g0 = stats[0]
    sd1, g1 = stats[1]
    ok_stat = abs(sd1 - sd0) < 0.25 * sd0
    ok_wind = g1 < 1.5 * g0 + 1.0
    print(f"[stationarity] rms(lnF) t=0:{sd0:.3f} t=1e4M:{sd1:.3f} {'ok' if ok_stat else 'FAIL'}")
    print(f"[winding] max|dlnF/dlnr| t=0:{g0:.1f} t=1e4M:{g1:.1f} {'ok' if ok_wind else 'FAIL'}")
    if not ok_stat:
        failures.append("stationarity")
    if not ok_wind:
        failures.append("winding")

    if failures:
        print("FAIL:", ", ".join(failures))
        return 1
    print("PASS mri-eddy-thin-disk-v1 field contract")
    return 0


if __name__ == "__main__":
    sys.exit(main())
