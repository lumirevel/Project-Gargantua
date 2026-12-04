#!/usr/bin/env python3
"""P0 for electron scattering in the volume transfer: which source-function
closure can the renderer use?

Semi-infinite plane-parallel atmosphere, coherent isotropic scattering,
destruction probability eps = kappa_abs / (kappa_abs + kappa_es), tau the
total (absorption + scattering) optical depth.  Source function
S = (1 - eps) J + eps B.

Reference ("exact"): discrete-ordinate Lambda operator (Gauss-Legendre in mu,
piecewise-linear short characteristics on a log tau grid) built as a matrix
and solved directly, (1 - (1 - eps) Lambda) S = eps B.  Check: for constant B
the exact surface value is S(0) = sqrt(eps) B.

Closures compared on the emergent intensity I(0, mu):
  eddington   J from the two-stream/Eddington diffusion equation
              (1/3) J'' = eps (J - B), J'(0) = sqrt(3) J(0) (what a grey
              diffusion / FLD prepass gives), then S = (1 - eps) J + eps B and
              the exact formal solution along the ray.
  no-scatter  scattering ignored: S = B, extinction kappa_abs only.
  as-absorb   scattering treated as absorption: S = B, extinction kappa_tot.
  eff-therm   S = B with the effective opacity sqrt(kappa_abs kappa_tot)
              (the renderer's present thermalization closure is of this kind).

B profiles: constant; grey Eddington atmosphere T^4 = 3/4 T_eff^4 (tau + 2/3)
in the Rayleigh-Jeans limit (B ~ T) and at h nu / k T_eff = 2 (Wien side).

  marshak     the same with J'(0) = 1.5 J(0) (Marshak, H(0) = J(0)/2).
  marshak+1L  one Lambda iteration on it: J = Lambda[S_marshak] (one
              formal-solution sweep), the candidate renderer prepass.

Gate: marshak+1L within 5 % of exact for mu in [0.05, 1] at every eps and
profile.  (Plain diffusion misses it: 7.1 % two-stream, 10.7 % Marshak.)
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

OUT = Path("/private/tmp/bh_scattering_p0")
EPS = (1.0, 0.3, 0.1, 0.03, 0.01, 1e-3, 1e-4)
N_MU = 24
GATE = 0.05


def grid(eps: float) -> np.ndarray:
    """Log spacing to tau = 10, then uniform steps of at most a tenth of the
    thermalization length 1 / sqrt(3 eps) (a pure log grid is too coarse at
    depth for eps <= 1e-3)."""
    length = 1.0 / math.sqrt(3.0 * eps)
    tmax = max(60.0, 20.0 * length)
    step = min(0.5, 0.1 * length)
    return np.concatenate([[0.0], np.geomspace(1e-4, 10.0, 300),
                           np.arange(10.0 + step, tmax + step, step)])


def lin_weights(d: np.ndarray):
    """Short characteristic, linear S over an interval of optical length d:
    I_near = I_far e^-d + w_near S_near + w_far S_far."""
    e = np.exp(-d)
    small = d < 1e-4
    w_far = np.where(small, d / 2 - d * d / 3, (1 - e) / np.maximum(d, 1e-300) - e)
    w_near = np.where(small, d / 2 - d * d / 6, 1 - (1 - e) / np.maximum(d, 1e-300))
    return e, w_near, w_far


def operators(tau: np.ndarray, mu: np.ndarray):
    """Return Lambda (N x N, mean intensity from S) and the emergent operator
    E (n_mu x N, I(0, mu) from S)."""
    n = len(tau)
    eye = np.eye(n)
    lam = np.zeros((n, n))
    w_mu = WMU
    emerg = np.zeros((len(mu), n))
    for k, m in enumerate(mu):
        d = np.diff(tau) / m
        e, wn, wf = lin_weights(d)
        # outgoing: from the bottom up; diffusion BC I = S + mu dS/dtau
        iout = np.zeros((n, n))
        slope = (eye[-1] - eye[-2]) / (tau[-1] - tau[-2])
        iout[-1] = eye[-1] + m * slope
        for i in range(n - 2, -1, -1):
            iout[i] = iout[i + 1] * e[i] + wn[i] * eye[i] + wf[i] * eye[i + 1]
        # incoming: from the top down, I = 0 at tau = 0
        iin = np.zeros((n, n))
        for i in range(1, n):
            iin[i] = iin[i - 1] * e[i - 1] + wn[i - 1] * eye[i] + wf[i - 1] * eye[i - 1]
        lam += 0.5 * w_mu[k] * (iout + iin)
        emerg[k] = iout[0]
    return lam, emerg


def eddington_j(tau: np.ndarray, eps: float, b: np.ndarray, bc: float) -> np.ndarray:
    """Eddington diffusion J with surface condition J'(0) = bc J(0):
    bc = sqrt(3) two-stream, bc = 1.5 Marshak (H(0) = J(0) / 2)."""
    n = len(tau)
    a = np.zeros((n, n))
    rhs = np.zeros(n)
    h1, h2 = tau[1] - tau[0], tau[2] - tau[0]
    c1 = -(h1 + h2) / (h1 * h2)
    c2 = h2 / (h1 * (h2 - h1))
    c3 = -h1 / (h2 * (h2 - h1))
    a[0, 0], a[0, 1], a[0, 2] = c1 - bc, c2, c3
    for i in range(1, n - 1):
        hm, hp = tau[i] - tau[i - 1], tau[i + 1] - tau[i]
        a[i, i - 1] = 2 / (hm * (hm + hp)) / 3
        a[i, i + 1] = 2 / (hp * (hm + hp)) / 3
        a[i, i] = -2 / (hm * hp) / 3 - eps
        rhs[i] = -eps * b[i]
    # deep: J = B + (1/3) B'' / eps ~ B for the smooth profiles used
    a[-1, -1] = 1.0
    rhs[-1] = b[-1]
    return np.linalg.solve(a, rhs)


def b_profile(name: str, tau_abs_eff: np.ndarray) -> np.ndarray:
    # temperature follows the thermalization-weighted depth of the grey
    # atmosphere; using total tau keeps the reference self-consistent
    t4 = 0.75 * (tau_abs_eff + 2.0 / 3.0)
    t = t4 ** 0.25
    if name == "constant":
        return np.ones_like(t)
    if name == "rj":
        return t
    if name == "wien2":
        x = 2.0
        return 1.0 / np.expm1(x / t) * math.expm1(x)
    raise ValueError(name)


def formal(tau_ext: np.ndarray, s: np.ndarray, mu: np.ndarray) -> np.ndarray:
    """Emergent I(0, mu) for source s on an extinction-depth grid."""
    out = []
    for m in mu:
        d = np.diff(tau_ext) / m
        e, wn, wf = lin_weights(d)
        i = s[-1] + m * (s[-1] - s[-2]) / max(tau_ext[-1] - tau_ext[-2], 1e-300)
        for k in range(len(tau_ext) - 2, -1, -1):
            i = i * e[k] + wn[k] * s[k] + wf[k] * s[k + 1]
        out.append(i)
    return np.array(out)


def main() -> int:
    global WMU
    x, w = np.polynomial.legendre.leggauss(N_MU)
    mu = 0.5 * (x + 1)
    WMU = 0.5 * w  # Gauss-Legendre weights mapped to [0, 1]
    OUT.mkdir(parents=True, exist_ok=True)
    mu_chk = mu[mu >= 0.05]
    rows = []
    worst = 0.0
    for eps in EPS:
        tau = grid(eps)
        lam, emerg = operators(tau, mu)
        # sanity: Lambda of a constant deep in the slab -> 1, surface -> 1/2
        one = lam @ np.ones(len(tau))
        for prof in ("constant", "rj", "wien2"):
            b = b_profile(prof, tau)
            s = np.linalg.solve(np.eye(len(tau)) - (1 - eps) * lam, eps * b)
            i_exact = emerg @ s
            s_ed = (1 - eps) * eddington_j(tau, eps, b, math.sqrt(3.0)) + eps * b
            i_ed = emerg @ s_ed
            s_mk = (1 - eps) * eddington_j(tau, eps, b, 1.5) + eps * b
            i_mk = emerg @ s_mk
            # one Lambda iteration on the Marshak diffusion solution: a single
            # formal-solution sweep for J (the candidate renderer prepass)
            s_mk1 = (1 - eps) * (lam @ s_mk) + eps * b
            i_mk1 = emerg @ s_mk1
            i_noscat = formal(eps * tau, b, mu)
            i_asabs = formal(tau, b, mu)
            i_eff = formal(math.sqrt(eps) * tau, b, mu)
            m = mu >= 0.05

            def err(v):
                return float(np.max(np.abs(v[m] / i_exact[m] - 1)))

            e_ed = err(i_ed)
            e_mk1 = err(i_mk1)
            worst = max(worst, e_mk1)
            rows.append({
                "eps": eps, "profile": prof,
                "S0_over_B0_exact": float(s[0] / b[0]),
                "sqrtEps": math.sqrt(eps),
                "lambdaSanitySurface": float(one[0]), "lambdaSanityDeep": float(one[len(tau) // 2]),
                "I_exact_mu1": float(i_exact[-1]), "I_exact_mu0.1": float(np.interp(0.1, mu, i_exact)),
                "maxRelErr_eddington": e_ed,
                "maxRelErr_marshak": err(i_mk),
                "maxRelErr_marshakPlusOneLambda": e_mk1,
                "maxRelErr_noScatter": err(i_noscat),
                "maxRelErr_scatterAsAbsorption": err(i_asabs),
                "maxRelErr_effThermalization": err(i_eff),
            })
            print(f"eps {eps:7.0e} {prof:8s} S0/B {s[0]/b[0]:.4f} (sqrt eps {math.sqrt(eps):.4f})  "
                  f"edd {e_ed*100:5.2f}%  marshak {err(i_mk)*100:5.2f}%  +1L {e_mk1*100:5.2f}%  noscat {err(i_noscat)*100:8.1f}%  "
                  f"asabs {err(i_asabs)*100:8.1f}%  eff {err(i_eff)*100:8.1f}%")
    report = {"rows": rows,
              "gate": f"Marshak diffusion + one Lambda iteration: max rel err <= {GATE} for mu >= 0.05",
              "worstMarshakPlusOneLambda": worst, "gatePassed": bool(worst <= GATE)}
    (OUT / "p0_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"worst marshak + 1 Lambda {worst*100:.2f}%  gate {'PASS' if worst <= GATE else 'FAIL'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
