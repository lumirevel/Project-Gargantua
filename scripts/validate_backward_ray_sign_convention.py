#!/usr/bin/env python3
"""Validate the camera backward-ray sign convention against analytic Kerr and SIM5.

The camera line of sight ``n_LOS`` points from observer into the scene.  This
script constructs the past-directed integration tangent

    q^(a) = (-1, n_LOS),

and the physical arriving photon ``k=-q`` in a finite-radius Kerr ZAMO tetrad.
It independently compares the resulting coordinate momentum and normalized
``lambda=L_z/E`` and Carter ``eta=Q/E^2`` with pinned SIM5.

Use ``--reference-only`` while establishing the external reference before the
production Metal implementation is changed.  The default also audits the
explicit production orientation tokens introduced by GEO-SIGN-1.
"""

from __future__ import annotations

from metal_trace_source import read_source

import argparse
import hashlib
import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_backward_ray_sign")
DEFAULT_SIM5 = Path("/private/tmp/sim5-blackhole-benchmark-clean")
SIM5_URL = "https://github.com/mbursa/sim5.git"
SIM5_COMMIT = "0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3"

SIM5_MINIMAL = r'''
#include "src/sim5lib.h"
#include "src/mt19937/mt19937.c"
#include "src/sim5math.c"
#include "src/sim5utils.c"
#include "src/sim5integration.c"
#include "src/sim5interpolation.c"
#include "src/sim5distributions.c"
#include "src/sim5roots.c"
#include "src/sim5elliptic.c"
#include "src/sim5polyroots.c"
#include "src/sim5kerr.c"
'''

SIM5_HARNESS = r'''
#include <math.h>
#include <stdio.h>
#include "src/sim5lib.h"

int main(void) {
    double a, r, theta, nr, nth, nphi;
    while (scanf("%lf %lf %lf %lf %lf %lf", &a, &r, &theta, &nr, &nth, &nphi) == 6) {
        sim5metric metric;
        sim5tetrad tetrad;
        double kLocal[4] = {1.0, -nr, nth, -nphi};
        double k[4];
        double lambda = NAN, eta = NAN;
        double kCov[4];
        double u[4];
        kerr_metric(a, r, cos(theta), &metric);
        tetrad_zamo(&metric, &tetrad);
        on2bl(kLocal, k, &tetrad);
        photon_motion_constants(a, r, cos(theta), k, &lambda, &eta);
        vector_covariant(k, kCov, &metric);
        fourvelocity_zamo(&metric, u);
        double eInf = -kCov[0];
        double eLocal = -dotprod(k, u, &metric);
        double null = dotprod(k, k, &metric);
        double etaDirect = photon_carter_const(k, &metric) / (eInf * eInf);
        printf("%.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g\n",
               k[0], k[1], k[2], k[3], lambda, eta, etaDirect, eInf, eLocal, null);
    }
    return 0;
}
'''


def run(cmd: list[str], cwd: Path | None = None, input_text: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd or ROOT),
        input=input_text,
        text=True,
        capture_output=True,
        check=True,
    )


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ensure_sim5(root: Path) -> dict[str, Any]:
    if not root.exists():
        run(["git", "clone", "--no-checkout", SIM5_URL, str(root)])
        run(["git", "checkout", "--detach", SIM5_COMMIT], root)
    if not (root / ".git").exists():
        raise RuntimeError(f"SIM5 path is not a git checkout: {root}")
    commit = run(["git", "rev-parse", "HEAD"], root).stdout.strip()
    if commit != SIM5_COMMIT:
        raise RuntimeError(f"SIM5 commit {commit} != pinned {SIM5_COMMIT}; refusing to mutate checkout")
    config = root / "src" / "sim5config.h"
    if not config.exists():
        shutil.copyfile(root / "src" / "sim5config.h.default", config)
    return {
        "root": str(root),
        "commit": commit,
        "remote": run(["git", "remote", "get-url", "origin"], root).stdout.strip(),
        "sim5kerrSha256": sha256(root / "src" / "sim5kerr.c"),
    }


def build_sim5(root: Path, out: Path) -> Path:
    minimal = out / "sim5_sign_minimal.c"
    harness = out / "sim5_sign_harness.c"
    obj = out / "sim5_sign_minimal.o"
    binary = out / "sim5_sign_harness"
    minimal.write_text(SIM5_MINIMAL, encoding="utf-8")
    harness.write_text(SIM5_HARNESS, encoding="utf-8")
    clang = shutil.which("clang")
    if clang is None:
        raise RuntimeError("clang is required for the pinned SIM5 harness")
    run(
        [
            clang,
            "-O3",
            "-std=gnu11",
            "-fgnu89-inline",
            "-I",
            str(root),
            "-I",
            str(root / "src"),
            "-c",
            str(minimal),
            "-o",
            str(obj),
        ]
    )
    run(
        [
            clang,
            "-O3",
            "-I",
            str(root),
            "-I",
            str(root / "src"),
            str(harness),
            str(obj),
            "-lm",
            "-o",
            str(binary),
        ]
    )
    return binary


def metric(a: float, r: float, theta: float) -> dict[str, float]:
    s = math.sin(theta)
    c = math.cos(theta)
    sigma = r * r + a * a * c * c
    delta = r * r - 2.0 * r + a * a
    A = (r * r + a * a) ** 2 - a * a * delta * s * s
    return {
        "gtt": -(1.0 - 2.0 * r / sigma),
        "gtphi": -2.0 * a * r * s * s / sigma,
        "grr": sigma / delta,
        "gthetatheta": sigma,
        "gphiphi": A * s * s / sigma,
        "sigma": sigma,
        "delta": delta,
        "A": A,
    }


def dot(g: dict[str, float], x: tuple[float, ...], y: tuple[float, ...]) -> float:
    return (
        g["gtt"] * x[0] * y[0]
        + g["gtphi"] * (x[0] * y[3] + x[3] * y[0])
        + g["grr"] * x[1] * y[1]
        + g["gthetatheta"] * x[2] * y[2]
        + g["gphiphi"] * x[3] * y[3]
    )


def covariant(g: dict[str, float], x: tuple[float, ...]) -> tuple[float, float, float, float]:
    return (
        g["gtt"] * x[0] + g["gtphi"] * x[3],
        g["grr"] * x[1],
        g["gthetatheta"] * x[2],
        g["gtphi"] * x[0] + g["gphiphi"] * x[3],
    )


def normalize(v: tuple[float, float, float]) -> tuple[float, float, float]:
    n = math.sqrt(sum(x * x for x in v))
    return tuple(x / n for x in v)  # type: ignore[return-value]


def analytic_row(case: tuple[float, float, float, float, float, float]) -> dict[str, Any]:
    a, r, theta, nr, nth, nphi = case
    g = metric(a, r, theta)
    alpha = math.sqrt(g["sigma"] * g["delta"] / g["A"])
    omega = 2.0 * a * r / g["A"]
    u = (1.0 / alpha, 0.0, 0.0, omega / alpha)

    # Explicit backward integration tangent q^(a)=(-1,n_LOS).
    q = (
        -1.0 / alpha,
        nr / math.sqrt(g["grr"]),
        nth / math.sqrt(g["gthetatheta"]),
        -omega / alpha + nphi / math.sqrt(g["gphiphi"]),
    )
    k = tuple(-x for x in q)
    q_cov = covariant(g, q)
    k_cov = covariant(g, k)
    e_inf = -k_cov[0]
    lam = k_cov[3] / e_inf
    ptheta_over_e = k_cov[2] / e_inf
    c = math.cos(theta)
    s = math.sin(theta)
    eta = ptheta_over_e * ptheta_over_e + c * c * (lam * lam / (s * s) - a * a)
    q_pr_over_e = q_cov[1] / e_inf
    q_ptheta_over_e = q_cov[2] / e_inf

    # The pre-GEO-SIGN-1 hybrid launch used (+1,n_LOS): future directed while
    # advancing spatially toward the source. Record why that is neither q nor
    # the physical arriving k=(+1,-n_LOS).
    legacy = (
        1.0 / alpha,
        nr / math.sqrt(g["grr"]),
        nth / math.sqrt(g["gthetatheta"]),
        omega / alpha + nphi / math.sqrt(g["gphiphi"]),
    )

    return {
        "case": {"a": a, "r": r, "theta": theta, "nLOS": [nr, nth, nphi]},
        "q": list(q),
        "k": list(k),
        "lambda": lam,
        "eta": eta,
        "qPrOverE": q_pr_over_e,
        "qPthetaOverE": q_ptheta_over_e,
        "qNull": dot(g, q, q),
        "kNull": dot(g, k, k),
        "qDotU": dot(g, q, u),
        "minusKDotU": -dot(g, k, u),
        "eInfinity": e_inf,
        "legacyMinusDotU": -dot(g, legacy, u),
        "legacyIsDesiredQ": max(abs(legacy[i] - q[i]) for i in range(4)) == 0.0,
        "legacyIsPhysicalK": max(abs(legacy[i] - k[i]) for i in range(4)) == 0.0,
    }


def cases() -> list[tuple[float, float, float, float, float, float]]:
    screen = [(-0.31, -0.22), (-0.31, 0.27), (0.0, 0.0), (0.24, -0.18), (0.33, 0.29)]
    out: list[tuple[float, float, float, float, float, float]] = []
    for a in (-0.9, -0.3, 0.0, 0.3, 0.9):
        for r in (4.0, 10.0, 18.0):
            for theta in (0.08, 0.45, 1.1, math.pi / 2.0, math.pi - 0.08):
                for xi, eta in screen:
                    nr, nth, nphi = normalize((-1.0, eta, xi))
                    out.append((a, r, theta, nr, nth, nphi))
    return out


def query_sim5(binary: Path, case_rows: Iterable[tuple[float, ...]]) -> list[dict[str, float]]:
    rows = list(case_rows)
    text = "".join(" ".join(f"{x:.17g}" for x in row) + "\n" for row in rows)
    proc = run([str(binary)], input_text=text)
    parsed: list[dict[str, float]] = []
    for line in proc.stdout.splitlines():
        v = [float(x) for x in line.split()]
        if len(v) != 10:
            raise RuntimeError(f"unexpected SIM5 row: {line!r}")
        parsed.append(
            {
                "kt": v[0], "kr": v[1], "ktheta": v[2], "kphi": v[3],
                "lambda": v[4], "eta": v[5], "etaDirect": v[6],
                "eInfinity": v[7], "eLocal": v[8], "null": v[9],
            }
        )
    if len(parsed) != len(rows):
        raise RuntimeError(f"SIM5 returned {len(parsed)} rows for {len(rows)} cases")
    return parsed


def rel_err(a: float, b: float, floor: float = 1.0e-14) -> float:
    return abs(a - b) / max(abs(a), abs(b), floor)


def inverse_metric(a: float, r: float, theta: float) -> tuple[float, float, float, float, float]:
    """Independent double-precision inverse Kerr metric in BL coordinates."""
    s = math.sin(theta)
    c = math.cos(theta)
    s2 = s * s
    sigma = r * r + a * a * c * c
    delta = r * r - 2.0 * r + a * a
    A = (r * r + a * a) ** 2 - a * a * delta * s2
    return (
        -A / (sigma * delta),
        -2.0 * a * r / (sigma * delta),
        (delta - a * a * s2) / (sigma * delta * s2),
        delta / sigma,
        1.0 / sigma,
    )


def hamiltonian_value(
    a: float,
    state: tuple[float, ...],
    p_t: float,
    p_phi: float,
) -> float:
    _, r, theta, _, p_r, p_theta = state
    gtt, gtphi, gphiphi, grr, gthetatheta = inverse_metric(a, r, theta)
    return 0.5 * (
        gtt * p_t * p_t
        + 2.0 * gtphi * p_t * p_phi
        + gphiphi * p_phi * p_phi
        + grr * p_r * p_r
        + gthetatheta * p_theta * p_theta
    )


def inverse_metric_derivative(
    a: float,
    r: float,
    theta: float,
    axis: str,
) -> tuple[float, float, float, float, float]:
    """Five-point numerical derivative, deliberately independent of Metal RHS algebra."""
    h = 2.0e-5 * max(r, 1.0) if axis == "r" else 2.0e-6

    def sample(offset: float) -> tuple[float, float, float, float, float]:
        if axis == "r":
            return inverse_metric(a, r + offset * h, theta)
        return inverse_metric(a, r, theta + offset * h)

    mm = sample(-2.0)
    m = sample(-1.0)
    p = sample(1.0)
    pp = sample(2.0)
    return tuple((mm[i] - 8.0 * m[i] + 8.0 * p[i] - pp[i]) / (12.0 * h) for i in range(5))


def hamiltonian_rhs(
    a: float,
    state: tuple[float, ...],
    p_t: float,
    p_phi: float,
) -> tuple[float, ...]:
    _, r, theta, _, p_r, p_theta = state
    g = inverse_metric(a, r, theta)
    dr_metric = inverse_metric_derivative(a, r, theta, "r")
    dtheta_metric = inverse_metric_derivative(a, r, theta, "theta")

    def contraction(dg: tuple[float, ...]) -> float:
        return (
            dg[0] * p_t * p_t
            + 2.0 * dg[1] * p_t * p_phi
            + dg[2] * p_phi * p_phi
            + dg[3] * p_r * p_r
            + dg[4] * p_theta * p_theta
        )

    return (
        g[0] * p_t + g[1] * p_phi,
        g[3] * p_r,
        g[4] * p_theta,
        g[1] * p_t + g[2] * p_phi,
        -0.5 * contraction(dr_metric),
        -0.5 * contraction(dtheta_metric),
    )


def rk4_step(
    a: float,
    state: tuple[float, ...],
    p_t: float,
    p_phi: float,
    h: float,
) -> tuple[float, ...]:
    def add(base: tuple[float, ...], deriv: tuple[float, ...], scale: float) -> tuple[float, ...]:
        return tuple(base[i] + scale * deriv[i] for i in range(6))

    k1 = hamiltonian_rhs(a, state, p_t, p_phi)
    k2 = hamiltonian_rhs(a, add(state, k1, 0.5 * h), p_t, p_phi)
    k3 = hamiltonian_rhs(a, add(state, k2, 0.5 * h), p_t, p_phi)
    k4 = hamiltonian_rhs(a, add(state, k3, h), p_t, p_phi)
    return tuple(
        state[i] + (h / 6.0) * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i])
        for i in range(6)
    )


def carter_eta(a: float, state: tuple[float, ...], photon_lambda: float) -> float:
    theta = state[2]
    p_theta = state[5]
    c = math.cos(theta)
    s = math.sin(theta)
    return p_theta * p_theta + c * c * (photon_lambda * photon_lambda / (s * s) - a * a)


def zamo_q_energy(a: float, state: tuple[float, ...], photon_lambda: float) -> float:
    """q.u_ZAMO=-k.u_ZAMO for q_t=+1 and q_phi=-lambda."""
    _, r, theta, _, _, _ = state
    g = metric(a, r, theta)
    alpha = math.sqrt(g["sigma"] * g["delta"] / g["A"])
    omega = 2.0 * a * r / g["A"]
    return (1.0 - omega * photon_lambda) / alpha


def path_sign_audit(analytic: list[dict[str, Any]]) -> tuple[dict[str, float | int], dict[str, bool]]:
    """Integrate q forward and physical k backward along the same spacetime path.

    The RK4 Hamiltonian and numerical metric derivatives are independent of
    the production Metal derivative expressions.  This catches a temporal-only
    sign flip: such a hybrid cannot satisfy this full canonical time reversal.
    """
    selected = [
        row for row in analytic
        if row["case"]["a"] in (-0.9, 0.0, 0.9)
        and row["case"]["r"] == 10.0
    ]
    steps = 80
    step = 0.005
    max_hamiltonian_abs = 0.0
    max_eta_relative_drift = 0.0
    max_time_reversal_abs = 0.0
    max_q_dt = -math.inf
    min_k_dt = math.inf
    min_q_energy = math.inf
    all_finite = True

    for row in selected:
        a = float(row["case"]["a"])
        lam = float(row["lambda"])
        q = row["q"]
        q_state = (
            0.0,
            float(row["case"]["r"]),
            float(row["case"]["theta"]),
            0.0,
            float(row["qPrOverE"]),
            float(row["qPthetaOverE"]),
        )
        # k=-q has canonical (-1,+lambda,-q_r,-q_theta). Integrating it with
        # negative affine steps must reproduce q integrated with positive ones.
        k_state = (q_state[0], q_state[1], q_state[2], q_state[3], -q_state[4], -q_state[5])
        eta0 = carter_eta(a, q_state, lam)

        for _ in range(steps + 1):
            q_rhs = hamiltonian_rhs(a, q_state, 1.0, -lam)
            k_rhs = hamiltonian_rhs(a, k_state, -1.0, lam)
            max_q_dt = max(max_q_dt, q_rhs[0])
            min_k_dt = min(min_k_dt, k_rhs[0])
            min_q_energy = min(min_q_energy, zamo_q_energy(a, q_state, lam))
            max_hamiltonian_abs = max(
                max_hamiltonian_abs,
                abs(hamiltonian_value(a, q_state, 1.0, -lam)),
                abs(hamiltonian_value(a, k_state, -1.0, lam)),
            )
            eta_now = carter_eta(a, q_state, lam)
            max_eta_relative_drift = max(max_eta_relative_drift, rel_err(eta_now, eta0, 1.0))
            for i in range(4):
                max_time_reversal_abs = max(max_time_reversal_abs, abs(q_state[i] - k_state[i]))
            max_time_reversal_abs = max(
                max_time_reversal_abs,
                abs(q_state[4] + k_state[4]),
                abs(q_state[5] + k_state[5]),
            )
            all_finite = all_finite and all(
                math.isfinite(x)
                for x in q_state + k_state + tuple(q) + q_rhs + k_rhs
            )
            q_state = rk4_step(a, q_state, 1.0, -lam, step)
            k_state = rk4_step(a, k_state, -1.0, lam, -step)

    metrics: dict[str, float | int] = {
        "pathCaseCount": len(selected),
        "pathStepsPerCase": steps,
        "pathAffineLength": steps * step,
        "maxPathHamiltonianAbs": max_hamiltonian_abs,
        "maxPathCarterEtaScaleOneRelativeDrift": max_eta_relative_drift,
        "maxQVsBackwardKTimeReversalAbs": max_time_reversal_abs,
        "maxPastDirectedQCoordinateDt": max_q_dt,
        "minFutureDirectedKCoordinateDt": min_k_dt,
        "minPathQDotZamo": min_q_energy,
    }
    gates = {
        "cpu_path_states_finite": all_finite,
        "cpu_path_q_is_past_directed": max_q_dt < 0.0,
        "cpu_path_physical_k_is_future_directed": min_k_dt > 0.0,
        "cpu_path_local_photon_energy_positive": min_q_energy > 0.0,
        "cpu_path_null_hamiltonian_bounded": max_hamiltonian_abs <= 2.0e-10,
        "cpu_path_carter_eta_bounded": max_eta_relative_drift <= 2.0e-9,
        "cpu_path_full_canonical_time_reversal": max_time_reversal_abs <= 2.0e-11,
    }
    return metrics, gates


def production_audit() -> dict[str, bool]:
    gr = (ROOT / "Blackhole" / "Metal" / "gr_math.metal").read_text(encoding="utf-8")
    disk = (ROOT / "Blackhole" / "Metal" / "disk_models.metal").read_text(encoding="utf-8")
    volume = read_source(ROOT / "Blackhole" / "Metal" / "volume_rt.metal")
    legacy = (ROOT / "Blackhole" / "Metal" / "VolumeTransport" / "legacy.metal").read_text(encoding="utf-8")
    grmhd = (ROOT / "Blackhole" / "Metal" / "VolumeTransport" / "grmhd.metal").read_text(encoding="utf-8")
    bundle = (ROOT / "Blackhole" / "Metal" / "Bundle" / "ray_bundle.metal").read_text(encoding="utf-8")
    return {
        "schwarzschild_names_past_q": "schwarzschild_init_backward_hamiltonian" in gr,
        "schwarzschild_outgoing_ef_uses_past_q_constants": all(
            token in gr for token in (
                "q_u/E = +1",
                "2H/E^2 = -2 p_r + w p_r^2 + ell_q^2/r^2",
                "dy.r = -1.0 + w * s.pr",
            )
        ),
        "kerr_initializer_names_backward_q": "kerr_init_backward_hamiltonian" in gr,
        # Phase 1 freezes q_t=+1 and q_phi=-Lz/E at the adapter boundary;
        # the production RHS itself must consume both components explicitly.
        "kerr_rhs_uses_q_t_plus_one": all(token in gr for token in (
            "return {1.0, -photonLzOverE, observerEnergyOverE, observerEnergyRatio};",
            "float q_t = rayConstants.qT;",
        )),
        "kerr_rhs_uses_q_phi_minus_lambda": all(token in gr for token in (
            "return {1.0, -photonLzOverE, observerEnergyOverE, observerEnergyRatio};",
            "float q_phi = rayConstants.qPhi;",
        )),
        "schwarzschild_transfer_names_q_input": "backwardQDeriv" in disk,
        "kerr_transfer_converts_q_pr_to_k": all(token in disk for token in (
            "rayConstants.qT + omega * rayConstants.qPhi",
            "drdt * backwardQPrOverE",
        )),
        "exact_a0_chart_predicate_is_shared": "metric_uses_schwarzschild_chart" in gr
        and volume.count("metric_uses_schwarzschild_chart(P)") >= 2
        and "metric_uses_schwarzschild_chart(P)" in legacy
        and "!metric_uses_schwarzschild_chart(P)" in grmhd,
        "surface_and_volume_use_backward_initializers": volume.count("schwarzschild_init_backward_hamiltonian") >= 2
        and volume.count("kerr_init_backward_hamiltonian") >= 3,
        "ray_bundle_uses_backward_initializers": "schwarzschild_init_backward_hamiltonian" in bundle
        and bundle.count("kerr_init_backward_hamiltonian") >= 3,
        "old_ambiguous_initializers_absent": "schwarzschild_static_observer_null_velocity" not in gr + volume + bundle
        and "kerr_init_hamiltonian" not in gr + volume + bundle,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--sim5-root", type=Path, default=DEFAULT_SIM5)
    parser.add_argument("--reference-only", action="store_true")
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    sim5 = ensure_sim5(args.sim5_root)
    binary = build_sim5(args.sim5_root, args.out_dir)
    test_cases = cases()
    analytic = [analytic_row(row) for row in test_cases]
    external = query_sim5(binary, test_cases)
    path_metrics, path_gates = path_sign_audit(analytic)

    max_coord_rel = 0.0
    max_lambda_rel = 0.0
    max_lambda_abs = 0.0
    max_eta_rel = 0.0
    max_eta_internal_rel = 0.0
    max_einf_rel = 0.0
    max_local_energy_abs = 0.0
    max_sim5_null = 0.0
    for local, ext in zip(analytic, external):
        for value, key in zip(local["k"], ("kt", "kr", "ktheta", "kphi")):
            max_coord_rel = max(max_coord_rel, rel_err(float(value), ext[key]))
        # lambda legitimately vanishes for a radially launched ZAMO ray.  A
        # pure relative error is ill-conditioned there, so use a scale-one
        # normalized error for the gate and retain the absolute error too.
        max_lambda_rel = max(max_lambda_rel, rel_err(float(local["lambda"]), ext["lambda"], 1.0))
        max_lambda_abs = max(max_lambda_abs, abs(float(local["lambda"]) - ext["lambda"]))
        max_eta_rel = max(max_eta_rel, rel_err(float(local["eta"]), ext["etaDirect"]))
        max_eta_internal_rel = max(max_eta_internal_rel, rel_err(ext["eta"], ext["etaDirect"]))
        max_einf_rel = max(max_einf_rel, rel_err(float(local["eInfinity"]), ext["eInfinity"]))
        max_local_energy_abs = max(max_local_energy_abs, abs(ext["eLocal"] - 1.0))
        max_sim5_null = max(max_sim5_null, abs(ext["null"]))

    max_analytic_null = max(max(abs(float(row["qNull"])), abs(float(row["kNull"]))) for row in analytic)
    max_q_energy_abs = max(abs(float(row["qDotU"]) - 1.0) for row in analytic)
    max_k_energy_abs = max(abs(float(row["minusKDotU"]) - 1.0) for row in analytic)
    all_einf_positive = all(float(row["eInfinity"]) > 0.0 for row in analytic)
    legacy_hybrid_detected = all(not row["legacyIsDesiredQ"] and not row["legacyIsPhysicalK"] for row in analytic)

    reference_gates = {
        "sim5_pinned_commit": sim5["commit"] == SIM5_COMMIT,
        "analytic_null": max_analytic_null <= 2.0e-13,
        "analytic_q_dot_u_positive_unit": max_q_energy_abs <= 2.0e-13,
        "analytic_minus_k_dot_u_positive_unit": max_k_energy_abs <= 2.0e-13,
        "analytic_e_infinity_positive_for_grid": all_einf_positive,
        "analytic_matches_sim5_coordinate_k": max_coord_rel <= 2.0e-12,
        "analytic_matches_sim5_lambda": max_lambda_rel <= 2.0e-11,
        "analytic_matches_sim5_carter_eta": max_eta_rel <= 2.0e-10,
        "sim5_constant_methods_agree": max_eta_internal_rel <= 2.0e-10,
        "analytic_matches_sim5_e_infinity": max_einf_rel <= 2.0e-12,
        "sim5_local_energy_positive_unit": max_local_energy_abs <= 2.0e-12,
        "sim5_null": max_sim5_null <= 2.0e-11,
        "legacy_spatial_only_flip_is_hybrid": legacy_hybrid_detected,
        **path_gates,
    }
    prod = {} if args.reference_only else production_audit()
    gates = {**reference_gates, **prod}
    report = {
        "ticket": "GEO-SIGN-1",
        "passed": all(gates.values()),
        "referenceOnly": args.reference_only,
        "gates": gates,
        "metrics": {
            "caseCount": len(test_cases),
            "maxAnalyticNullAbs": max_analytic_null,
            "maxAnalyticQDotUError": max_q_energy_abs,
            "maxAnalyticMinusKDotUError": max_k_energy_abs,
            "maxAnalyticVsSim5CoordinateRelativeError": max_coord_rel,
            "maxAnalyticVsSim5LambdaScaleOneRelativeError": max_lambda_rel,
            "maxAnalyticVsSim5LambdaAbsoluteError": max_lambda_abs,
            "maxAnalyticVsSim5CarterEtaRelativeError": max_eta_rel,
            "maxSim5EtaMethodRelativeError": max_eta_internal_rel,
            "maxAnalyticVsSim5EInfinityRelativeError": max_einf_rel,
            "maxSim5LocalEnergyAbsError": max_local_energy_abs,
            "maxSim5NullAbs": max_sim5_null,
            **path_metrics,
        },
        "convention": {
            "signature": "(-,+,+,+)",
            "screenDirection": "n_LOS points observer -> scene",
            "integratedTangent": "q^(a)=(-1,n_LOS), past directed",
            "physicalPhoton": "k=-q, future directed",
            "frequency": "omega=-k.u; equivalently q.u",
            "normalizedKerrConstants": "q_t/E=+1, q_phi/E=-Lz/E; production stores physical photon Lz/E",
        },
        "sim5": sim5,
        "sampleRows": [
            {"analytic": analytic[i], "sim5": external[i]} for i in range(min(8, len(analytic)))
        ],
        "limitations": [
            "SIM5 comparison is an observer-event momentum/constants check; the path gate is an independent double-precision CPU Hamiltonian time-reversal/invariant test, not a SIM5 or production Metal end-point comparison.",
            "The finite camera grid uses ZAMO tetrads outside the horizon; moving-observer aberration remains outside GEO-SIGN-1.",
            "Exact production per-step E/Lz/Q drift still requires dedicated invariant telemetry.",
        ],
    }
    path = args.out_dir / "backward_ray_sign_metrics.json"
    path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={path}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
