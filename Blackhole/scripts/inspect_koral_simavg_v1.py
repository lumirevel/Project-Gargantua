#!/usr/bin/env python3
"""Read and diagnose a KORAL time/azimuth-averaged dump (Lancova et al. 2026,
Zenodo 10.5281/zenodo.21167643, simavg_XX.dat) without the authors' loader.

Layout (0-based columns), verified on simavg_15.dat by physical identities:
  0-2 i j k, 3 r [r_g], 4 theta, 6 rho, 7 u_int, 8-11 u^mu (Boyer-Lindquist:
  median u.u = -1.0006), 13 b^2, 17-32 T^mu_nu (u_mu T^mu_nu u^nu =
  rho + u + b^2/2 to 0.2 %), 33 Ehat (fluid-frame radiation energy density),
  34-49 R^mu_nu row-major (u_mu R^mu_nu u^nu = Ehat, median 0.14 %).
  This is the layout of simext2d_old.py; the authors' new loader is for
  simavg_04.dat only.  Averages of products differ from products of averages
  where the flow varies (the Ehat identity has p90 error 38 %, in the funnel).

Units: KORAL geometric units with G = c = M = 1, M = 10 Msun (paper).
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

G, C, MSUN, MP, KB, A_RAD = 6.674e-8, 2.998e10, 1.989e33, 1.6726e-24, 1.3807e-16, 7.5657e-15
H_PL = 6.626e-27
KAPPA_ES = 0.34          # cm^2/g, the paper's Thomson opacity
GAMMA_GAS = 5.0 / 3.0
MU_GAS = 1.0             # KORAL default; checked: T_gas = T_rad in the thick midplane, T_c = 2.2e7 K (paper 2.27e7)


def load(path: Path, mass_msun: float):
    d = np.genfromtxt(path)
    d = d[d[:, 0] >= 0]
    ni = int(d[:, 0].max()) + 1
    nj = int(d[:, 1].max()) + 1
    order = np.lexsort((d[:, 1], d[:, 0]))
    d = d[order].reshape(ni, nj, -1)
    rg = G * mass_msun * MSUN / C ** 2
    rho_u = C ** 2 / (G * rg ** 2)
    e_u = rho_u * C ** 2
    f = {
        "r": d[:, :, 3], "th": d[:, :, 4],
        "rho": d[:, :, 6] * rho_u,                 # g cm^-3
        "uint": d[:, :, 7] * e_u,                  # erg cm^-3
        "ucon": d[:, :, 8:12], "bsq": d[:, :, 13] * e_u,
        "Ehat": d[:, :, 33] * e_u,                 # erg cm^-3
        "Rmunu": d[:, :, 34:50].reshape(ni, nj, 4, 4) * e_u,
        "rg": rg,
    }
    f["Tgas"] = (GAMMA_GAS - 1) * f["uint"] * MU_GAS * MP / (np.maximum(f["rho"], 1e-40) * KB)
    f["Trad"] = (np.maximum(f["Ehat"], 0) / A_RAD) ** 0.25
    return f


def kappa_ff_nu(rho, t, nu):
    """Free-free absorption per gram, H plasma, Gaunt 1, with stimulated emission."""
    ne = rho / MP
    alpha = 3.7e8 * t ** -0.5 * ne * ne * nu ** -3 * (-np.expm1(-H_PL * nu / (KB * t)))
    return alpha / np.maximum(rho, 1e-40)


def tau_from_poles(f, kappa):
    """Optical depth along theta from the nearer pole at fixed r (path r dtheta)."""
    r, th, rho = f["r"], f["th"], f["rho"]
    dth = np.gradient(th, axis=1)
    dtau = kappa * rho * r * f["rg"] * dth
    top = np.cumsum(dtau, axis=1)
    bot = np.cumsum(dtau[:, ::-1], axis=1)[:, ::-1]
    return np.minimum(top, bot)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    ap.add_argument("--mass-msun", type=float, default=10.0)
    ap.add_argument("--out", type=Path, default=Path("/private/tmp/bh_koral_s15"))
    ap.add_argument("--lambda-nm", type=float, default=550.0)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    f = load(a.path, a.mass_msun)
    r, th = f["r"], f["th"]
    nu = C / (a.lambda_nm * 1e-7)
    kff = kappa_ff_nu(f["rho"], np.maximum(f["Tgas"], 1e3), nu)
    eps = kff / (kff + KAPPA_ES)
    tau_es = tau_from_poles(f, KAPPA_ES)
    tau_th = tau_from_poles(f, np.sqrt(3 * kff * (kff + KAPPA_ES)))

    eq = np.argmin(np.abs(th[0] - math.pi / 2))
    report = {"file": str(a.path), "grid": list(r.shape), "rRange": [float(r.min()), float(r.max())],
              "massMsun": a.mass_msun, "lambdaNm": a.lambda_nm, "radii": []}
    for rr in (4, 6, 10, 15, 25, 50, 100):
        i = int(np.argmin(np.abs(r[:, 0] - rr)))
        z_over_r = np.abs(1 / np.tan(th[i]))

        def surface(tau):
            inside = tau[i] >= 1
            return float(z_over_r[inside].max()) if inside.any() else 0.0

        report["radii"].append({
            "r": float(r[i, 0]),
            "rhoEq": float(f["rho"][i, eq]), "TgasEq": float(f["Tgas"][i, eq]),
            "TradEq": float(f["Trad"][i, eq]),
            "PradOverPgasEq": float(f["Ehat"][i, eq] / 3 / ((GAMMA_GAS - 1) * f["uint"][i, eq])),
            "tauEsMidplane": float(tau_es[i, eq]),
            "epsVMidplane": float(eps[i, eq]),
            "hTauEsOverR": surface(tau_es),
            "hThermVOverR": surface(tau_th),
        })
    (a.out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    x, z = r * np.sin(th), r * np.cos(th)
    panels = [("log10 rho [g/cm3]", np.log10(f["rho"])), ("log10 T_gas [K]", np.log10(f["Tgas"])),
              ("log10 T_rad [K]", np.log10(np.maximum(f["Trad"], 1))),
              (f"log10 eps (V, {a.lambda_nm:.0f} nm)", np.log10(eps))]
    for extent in (30, 300):
        fig, axs = plt.subplots(1, 4, figsize=(20, 6.2), constrained_layout=True)
        for ax, (title, v) in zip(axs, panels):
            m = ax.pcolormesh(x, z, v, shading="auto", cmap="inferno")
            ax.contour(x, z, tau_es, levels=[1], colors="cyan", linewidths=1.2)
            ax.contour(x, z, tau_th, levels=[1], colors="lime", linewidths=1.2)
            ax.add_patch(plt.Circle((0, 0), 2, color="k"))
            ax.set_xlim(0, extent); ax.set_ylim(-extent, extent); ax.set_aspect("equal")
            ax.set_title(title); ax.set_xlabel("R [r_g]")
            fig.colorbar(m, ax=ax, shrink=0.8)
        axs[0].set_ylabel("z [r_g]")
        fig.suptitle("KORAL S15 (Lancova+2026), t/phi-averaged; cyan: tau_es = 1 from the pole, "
                     "lime: V-band thermalization tau_* = 1")
        fig.savefig(a.out / f"s15_maps_{extent}rg.png", dpi=110)
        plt.close(fig)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
