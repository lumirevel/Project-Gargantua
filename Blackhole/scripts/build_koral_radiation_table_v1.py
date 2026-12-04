#!/usr/bin/env python3
"""Convert a KORAL time/azimuth-averaged dump (Lancova et al. 2026, Zenodo
10.5281/zenodo.21167643, simavg_XX.dat) into the axisymmetric radiation
table read by the KS volume route (--disk-radiation-table).

Input layout and units: see inspect_koral_simavg_v1.py (columns verified by
u.u = -1, u T u = rho + u + b^2/2 and u R u = Ehat).  Schwarzschild, BL.

Output <out> (little-endian float32 RGBA, row-major, width = n_r):
  rows [0, n_theta)          A = (ln rho [g cm^-3], ln T_gas [K],
                                  ln Ehat [erg cm^-3], 1)
  rows [n_theta, 2 n_theta)  B = (u^r, u^theta, u^phi, 0), BL, units of M
  n_r nodes uniform in ln r over the source radii (the KORAL grid is
  already uniform in ln r); n_theta nodes uniform in theta over [0, pi]
  (source theta is non-uniform: 0.0027 rad at the midplane, 0.063 at the
  poles; outside the source range the nearest row is used).
Quantities are interpolated linearly in theta on ln rho, ln T, ln Ehat
and on u^i.  u^t is not stored: the renderer renormalises u^t from the
spatial components (time-averaged u does not satisfy u.u = -1 exactly).
<out>.json records the grid, units, the source hash and the declared
choices.  The renderer appends one header row; the file has none.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

G, C, MSUN, MP, KB = 6.674e-8, 2.998e10, 1.989e33, 1.6726e-24, 1.3807e-16
GAMMA_GAS = 5.0 / 3.0
MU_GAS = 1.0   # checked on S15: T_gas = T_rad in the thick midplane, T_c = 2.2e7 K (paper 2.27e7)


def md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--mass-msun", type=float, default=10.0)
    ap.add_argument("--spin", type=float, default=0.0)
    ap.add_argument("--n-theta", type=int, default=1024)
    ap.add_argument("--r-reliable", type=float, default=10.0,
                    help="inflow-equilibrium radius stated by the paper (r_g); recorded only")
    ap.add_argument("--model", default="S15")
    a = ap.parse_args()

    d = np.genfromtxt(a.src)
    d = d[d[:, 0] >= 0]
    ni, nj = int(d[:, 0].max()) + 1, int(d[:, 1].max()) + 1
    d = d[np.lexsort((d[:, 1], d[:, 0]))].reshape(ni, nj, -1)
    r = d[:, 0, 3]
    th = d[0, :, 4]
    if not (np.allclose(d[:, :, 3], r[:, None]) and np.allclose(d[:, :, 4], th[None, :])):
        raise SystemExit("source grid is not a tensor product in (r, theta)")
    dlnr = np.diff(np.log(r))
    if not np.allclose(dlnr, dlnr.mean(), rtol=2e-3):
        raise SystemExit("source radii are not uniform in ln r")

    rg = G * a.mass_msun * MSUN / C ** 2
    rho_u = C ** 2 / (G * rg ** 2)
    e_u = rho_u * C ** 2
    rho = d[:, :, 6] * rho_u
    uint = d[:, :, 7] * e_u
    ehat = d[:, :, 33] * e_u
    ucon = d[:, :, 8:12]
    with np.errstate(divide="ignore", invalid="ignore"):
        tgas = (GAMMA_GAS - 1) * uint * MU_GAS * MP / (rho * KB)
        good = (np.isfinite(rho) & (rho > 0) & np.isfinite(tgas) & (tgas > 0) &
                np.isfinite(ehat) & (ehat > 0) & np.all(np.isfinite(ucon), axis=2))
    # Cells inside the horizon (S15: r < 1.97 r_g, 4 rows) carry zeros/NaN;
    # keep the radial rows from the first fully valid one outward.
    row_ok = good.all(axis=1)
    first = int(np.argmax(row_ok))
    if not row_ok[first:].all():
        raise SystemExit("invalid cells outside the innermost rows")
    r, rho, tgas, ehat, ucon = r[first:], rho[first:], tgas[first:], ehat[first:], ucon[first:]
    ni = len(r)
    fields = [np.log(rho), np.log(tgas), np.log(ehat), ucon[:, :, 1], ucon[:, :, 2], ucon[:, :, 3]]
    for k, f in enumerate(fields):
        if not np.all(np.isfinite(f)):
            raise SystemExit(f"non-finite source field {k}")

    nth = a.n_theta
    th_out = (np.arange(nth) + 0.5) * math.pi / nth
    out = np.zeros((2 * nth, ni, 4), dtype=np.float32)
    for i in range(ni):
        interp = [np.interp(th_out, th, f[i]) for f in fields]
        out[:nth, i, 0] = interp[0]
        out[:nth, i, 1] = interp[1]
        out[:nth, i, 2] = interp[2]
        out[:nth, i, 3] = 1.0
        out[nth:, i, 0] = interp[3]
        out[nth:, i, 1] = interp[4]
        out[nth:, i, 2] = interp[5]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    out.astype("<f4").tofile(a.out)

    meta = {
        "format": "koral-rtheta-radiation-table-v1",
        "nR": ni, "nTheta": nth,
        "lnRMin": float(math.log(r[0])), "lnRMax": float(math.log(r[-1])),
        "thetaNodes": "(j + 0.5) pi / nTheta",
        "massMsun": a.mass_msun, "rgCm": rg, "spin": a.spin,
        "rReliable": a.r_reliable,
        "droppedInnerRows": first,
        "kappaEs": 0.34,
        "units": {"rho": "ln g cm^-3", "Tgas": "ln K", "Ehat": "ln erg cm^-3 (fluid frame)",
                  "u": "BL contravariant, M = 1"},
        "declared": {
            "muGas": MU_GAS, "gammaGas": GAMMA_GAS,
            "averaging": "time and azimuth averages; averages of products differ from products of averages",
            "thetaResampling": "linear in theta onto uniform nodes; nearest row beyond the source range",
        },
        "source": {"path": str(a.src), "md5": md5(a.src), "model": a.model,
                   "doi": "10.5281/zenodo.21167643",
                   "paper": "Lancova et al. 2026, MNRAS, arXiv:2603.17922"},
        "bytes": int(out.nbytes),
        "sha256": hashlib.sha256(out.astype("<f4").tobytes()).hexdigest(),
    }
    Path(str(a.out) + ".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps({k: meta[k] for k in ("nR", "nTheta", "lnRMin", "lnRMax", "rgCm", "bytes")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
