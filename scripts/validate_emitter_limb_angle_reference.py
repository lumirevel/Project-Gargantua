#!/usr/bin/env python3
"""Validate invariant emitter-frame limb angles for thin-disk transfer.

The emission angle is

    mu_emit = |k_mu n^mu| / (-k_mu u_emit^mu),

not the z component of a coordinate-space ray direction.  This binary64
reference freezes the Schwarzschild local-frame and Kerr canonical formulas
that production surface hits must export before limb darkening is promotable.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

try:
    import numpy as np
except (ImportError, ModuleNotFoundError):
    for candidate in (
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
    ):
        if not candidate or Path(candidate).resolve() == Path(sys.executable).resolve():
            continue
        if subprocess.run([candidate, "-c", "import numpy"], capture_output=True).returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


def schwarzschild_case(r: float, n: np.ndarray, beta_r: float, beta_phi: float) -> dict[str, float]:
    w = 1.0 - 2.0 / r
    gamma = 1.0 / math.sqrt(1.0 - beta_r**2 - beta_phi**2)
    k = np.asarray([
        1.0 / math.sqrt(w),
        math.sqrt(w) * n[0],
        n[1] / r,
        n[2] / r,
    ])
    metric = np.diag([-w, 1.0 / w, r * r, r * r])
    u = np.asarray([
        gamma / math.sqrt(w),
        gamma * beta_r * math.sqrt(w),
        0.0,
        gamma * beta_phi / r,
    ])
    normal = np.asarray([0.0, 0.0, 1.0 / r, 0.0])
    k_cov = metric @ k
    invariant = abs(float(k_cov @ normal)) / -float(k_cov @ u)
    closed = abs(float(n[1])) / (gamma * (1.0 - beta_r * n[0] - beta_phi * n[2]))
    # Existing legacy approximation: normalize the Euclidean coordinate-space
    # tangent and take its global z component at the equatorial crossing.
    coordinate = abs(float(n[1])) / math.sqrt(w * n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
    return {"invariant": invariant, "closed": closed, "coordinateApprox": coordinate}


def kerr_covariant_metric(r: float, a: float) -> np.ndarray:
    delta = r * r - 2.0 * r + a * a
    return np.asarray([
        [-(1.0 - 2.0 / r), 0.0, 0.0, -2.0 * a / r],
        [0.0, r * r / delta, 0.0, 0.0],
        [0.0, 0.0, r * r, 0.0],
        [-2.0 * a / r, 0.0, 0.0, r * r + a * a + 2.0 * a * a / r],
    ])


def kerr_inverse_metric(r: float, a: float) -> np.ndarray:
    return np.linalg.inv(kerr_covariant_metric(r, a))


def kerr_case(r: float, a: float, omega: float, drdt: float, lz: float, pr: float) -> dict[str, float] | None:
    cov = kerr_covariant_metric(r, a)
    inv = np.linalg.inv(cov)
    u_den = -(cov[0, 0] + 2.0 * omega * cov[0, 3] + omega * omega * cov[3, 3]
              + cov[1, 1] * drdt * drdt)
    if u_den <= 0.0:
        return None
    u_time = 1.0 / math.sqrt(u_den)
    u = u_time * np.asarray([1.0, drdt, 0.0, omega])
    # Solve the null Hamiltonian for positive |p_theta| with k_t=-1.
    base_cov = np.asarray([-1.0, pr, 0.0, lz])
    base_h2 = float(base_cov @ inv @ base_cov)
    ptheta2 = -base_h2 / inv[2, 2]
    if ptheta2 <= 1.0e-12:
        return None
    ptheta = math.sqrt(ptheta2)
    k_cov = np.asarray([-1.0, pr, ptheta, lz])
    k = inv @ k_cov
    normal = np.asarray([0.0, 0.0, 1.0 / r, 0.0])
    e_emit = -float(k_cov @ u)
    if e_emit <= 0.0:
        return None
    invariant = abs(float(k_cov @ normal)) / e_emit
    closed = abs(ptheta) / (r * (u_time * (1.0 - omega * lz - drdt * pr)))
    null_residual = float(k_cov @ k)
    return {
        "invariant": invariant,
        "closed": closed,
        "nullResidual": null_residual,
        "uNormResidual": float(u @ cov @ u) + 1.0,
    }


def schwarzschild_covariant_metric_general(r: float, theta: float) -> np.ndarray:
    w = 1.0 - 2.0 / r
    return np.diag([-w, 1.0 / w, r * r, r * r * math.sin(theta) ** 2])


def kerr_covariant_metric_general(r: float, theta: float, a: float) -> np.ndarray:
    sin2 = math.sin(theta) ** 2
    sigma = r * r + a * a * math.cos(theta) ** 2
    delta = r * r - 2.0 * r + a * a
    big_a = (r * r + a * a) ** 2 - a * a * delta * sin2
    cov = np.zeros((4, 4), dtype=np.float64)
    cov[0, 0] = -(1.0 - 2.0 * r / sigma)
    cov[0, 3] = cov[3, 0] = -2.0 * a * r * sin2 / sigma
    cov[1, 1] = sigma / delta
    cov[2, 2] = sigma
    cov[3, 3] = big_a * sin2 / sigma
    return cov


def projected_surface_angle(
    cov: np.ndarray,
    k_cov: np.ndarray,
    u: np.ndarray,
    surface_cov: np.ndarray,
) -> dict[str, float] | None:
    """Compare a full rest-space projection with its reduced scalar form.

    A stationary coordinate surface need not be orthogonal to an inflowing
    emitter.  Its covector f_mu is therefore projected with

        S_mu = f_mu + (u^nu f_nu) u_mu,

    before normalization.  This is the formula production uses for a sloped
    finite-height disk surface; the equatorial f_theta-only expression is its
    circular thin limit.
    """
    inv = np.linalg.inv(cov)
    u_cov = cov @ u
    u_norm = float(u @ u_cov)
    e_emit = -float(k_cov @ u)
    if not e_emit > 0.0:
        return None
    u_dot_f = float(u @ surface_cov)
    projected_cov = surface_cov + u_dot_f * u_cov
    projected_norm2 = float(projected_cov @ inv @ projected_cov)
    if not projected_norm2 > 0.0:
        return None
    k = inv @ k_cov
    invariant = abs(float(k @ projected_cov)) / (math.sqrt(projected_norm2) * e_emit)

    f_norm2 = float(surface_cov @ inv @ surface_cov)
    k_dot_f = float(k @ surface_cov)
    reduced = abs(k_dot_f - u_dot_f * e_emit) / (
        math.sqrt(f_norm2 + u_dot_f * u_dot_f) * e_emit
    )
    return {
        "invariant": invariant,
        "closed": reduced,
        "uNormResidual": u_norm + 1.0,
        "nullResidual": float(k_cov @ k),
    }


def general_surface_case(
    metric: str,
    r: float,
    theta: float,
    a: float,
    omega: float,
    drdt: float,
    lz: float,
    pr: float,
    surface_r: float,
    surface_theta: float,
) -> dict[str, float] | None:
    cov = (
        schwarzschild_covariant_metric_general(r, theta)
        if metric == "schwarzschild"
        else kerr_covariant_metric_general(r, theta, a)
    )
    inv = np.linalg.inv(cov)
    u_den = -(
        cov[0, 0]
        + 2.0 * omega * cov[0, 3]
        + omega * omega * cov[3, 3]
        + cov[1, 1] * drdt * drdt
    )
    if u_den <= 0.0:
        return None
    u_time = 1.0 / math.sqrt(u_den)
    u = u_time * np.asarray([1.0, drdt, 0.0, omega])
    base_cov = np.asarray([-1.0, pr, 0.0, lz])
    ptheta2 = -float(base_cov @ inv @ base_cov) / inv[2, 2]
    if ptheta2 <= 1.0e-12:
        return None
    k_cov = np.asarray([-1.0, pr, math.sqrt(ptheta2), lz])
    surface_cov = np.asarray([0.0, surface_r, surface_theta, 0.0])
    return projected_surface_angle(cov, k_cov, u, surface_cov)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="/private/tmp/bh_emitter_limb_angle_reference.json")
    args = parser.parse_args()
    rng = np.random.default_rng(20260712)

    schwarz_rows: list[dict[str, float]] = []
    for _ in range(2000):
        r = float(rng.uniform(6.05, 40.0))
        n = rng.normal(size=3)
        n /= np.linalg.norm(n)
        beta = rng.uniform(-0.45, 0.45, size=2)
        if float(beta @ beta) >= 0.85:
            continue
        schwarz_rows.append(schwarzschild_case(r, n, float(beta[0]), float(beta[1])))

    kerr_rows: list[dict[str, float]] = []
    for _ in range(20000):
        a = float(rng.uniform(-0.95, 0.95))
        r = float(rng.uniform(4.0, 35.0))
        omega = 1.0 / (r**1.5 + a)
        drdt = float(rng.uniform(-0.08, 0.02))
        lz = float(rng.uniform(-0.85 * r, 0.85 * r))
        pr = float(rng.uniform(-2.0, 2.0))
        row = kerr_case(r, a, omega, drdt, lz, pr)
        if row is not None and 0.0 <= row["invariant"] <= 1.0 + 1.0e-12:
            kerr_rows.append(row)
        if len(kerr_rows) >= 2000:
            break

    if len(schwarz_rows) < 1000 or len(kerr_rows) < 1000:
        raise RuntimeError("failed to generate enough physical photon/emitter cases")

    projected_rows: dict[str, list[dict[str, float]]] = {
        "schwarzschild": [],
        "kerr": [],
    }
    for metric in projected_rows:
        for _ in range(40000):
            a = 0.0 if metric == "schwarzschild" else float(rng.uniform(-0.92, 0.92))
            r = float(rng.uniform(5.5, 45.0))
            theta = float(rng.uniform(0.32, math.pi - 0.32))
            omega = float(rng.uniform(-0.35, 0.35)) / max(r ** 1.5, 1.0)
            drdt = float(rng.uniform(-0.08, 0.025))
            lz = float(rng.uniform(-0.7, 0.7) * r * math.sin(theta))
            pr = float(rng.uniform(-2.0, 2.0))
            # Nonzero radial and polar components represent a finite-height or
            # radially sloped axisymmetric photosphere.
            surface_r = float(rng.uniform(-1.0, 1.0))
            surface_theta = float(rng.uniform(-1.5, 1.5) * r)
            if abs(surface_r) + abs(surface_theta) < 1.0e-5:
                continue
            row = general_surface_case(
                metric,
                r,
                theta,
                a,
                omega,
                drdt,
                lz,
                pr,
                surface_r,
                surface_theta,
            )
            if row is not None and 0.0 <= row["invariant"] <= 1.0 + 1.0e-11:
                projected_rows[metric].append(row)
            if len(projected_rows[metric]) >= 2000:
                break
        if len(projected_rows[metric]) < 1000:
            raise RuntimeError(f"failed to generate enough {metric} projected-surface cases")

    schwarz_error = max(abs(row["invariant"] - row["closed"]) for row in schwarz_rows)
    kerr_error = max(abs(row["invariant"] - row["closed"]) for row in kerr_rows)
    kerr_null = max(abs(row["nullResidual"]) for row in kerr_rows)
    kerr_unorm = max(abs(row["uNormResidual"]) for row in kerr_rows)
    coordinate_errors = np.asarray([
        abs(row["coordinateApprox"] - row["invariant"]) for row in schwarz_rows
    ])
    projected_errors = {
        metric: max(abs(row["invariant"] - row["closed"]) for row in rows)
        for metric, rows in projected_rows.items()
    }
    projected_null = max(
        abs(row["nullResidual"])
        for rows in projected_rows.values()
        for row in rows
    )
    projected_unorm = max(
        abs(row["uNormResidual"])
        for rows in projected_rows.values()
        for row in rows
    )
    gates = {
        "schwarzschildClosedFormMatchesInvariant": bool(schwarz_error < 2.0e-14),
        "kerrCanonicalClosedFormMatchesInvariant": bool(kerr_error < 2.0e-13),
        "generatedKerrPhotonsAreNull": bool(kerr_null < 2.0e-12),
        "generatedKerrEmittersAreTimelike": bool(kerr_unorm < 2.0e-13),
        "finiteHeightSurfaceProjectionMatchesInvariant": bool(
            max(projected_errors.values()) < 5.0e-13
        ),
        "projectedSurfaceFixturesAreNullAndTimelike": bool(
            projected_null < 5.0e-12 and projected_unorm < 5.0e-13
        ),
        "coordinateDirectionApproximationIsDemonstrablyDifferent": bool(
            float(np.quantile(coordinate_errors, 0.95)) > 1.0e-2
        ),
    }
    report = {
        "passed": all(gates.values()),
        "scope": "binary64 analytic emitter-frame limb-angle reference; production Metal not executed",
        "formula": "mu=abs(k_mu n^mu)/(-k_mu u_emit^mu)",
        "gates": gates,
        "metrics": {
            "schwarzschildCases": len(schwarz_rows),
            "kerrCases": len(kerr_rows),
            "schwarzschildMaxClosedError": schwarz_error,
            "kerrMaxClosedError": kerr_error,
            "kerrMaxNullResidual": kerr_null,
            "kerrMaxUNormResidual": kerr_unorm,
            "projectedSurfaceCases": {
                metric: len(rows) for metric, rows in projected_rows.items()
            },
            "projectedSurfaceMaxClosedError": projected_errors,
            "projectedSurfaceMaxNullResidual": projected_null,
            "projectedSurfaceMaxUNormResidual": projected_unorm,
            "legacyCoordinateMuErrorMedian": float(np.median(coordinate_errors)),
            "legacyCoordinateMuErrorP95": float(np.quantile(coordinate_errors, 0.95)),
            "legacyCoordinateMuErrorMax": float(np.max(coordinate_errors)),
        },
        "productionPromotionPassed": False,
    }
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={out}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
