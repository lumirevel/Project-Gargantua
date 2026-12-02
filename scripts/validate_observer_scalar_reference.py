#!/usr/bin/env python3
"""Stage-0 double-precision observer/tetrad/worldline analytic reference.

This validator implements the scalar reference cases required by
``docs/realism/observer_worldline_contract_v1.md`` without touching the
production Swift/Metal renderer or its ABI.  It covers:

* Kerr Boyer-Lindquist static, ZAMO, and signed circular-equatorial observers;
* metric-orthonormal, right-handed camera tetrads, including a regular local
  axis-limit patch for the coordinate-singular exact poles;
* future-photon ``k`` versus backward-integration tangent ``q=-k``;
* special-relativistic frequency shift and aberration from a Lorentz tetrad;
* analytic Minkowski inertial, uniformly accelerated, and circular
  Fermi-Walker/Thomas-precession cases; and
* explicit rejection of static observers in the ergoregion, circular
  non-timelike states, and an unpatched exact Boyer-Lindquist axis.

Python ``float`` is IEEE-754 binary64 on the supported CPython runtime.  This
is an internal analytic reference, not a production-Metal integration test and
not an external Gyoto/grtrans/Blacklight comparison.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import platform
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence


DEFAULT_OUT_DIR = Path("/private/tmp/bh_observer_scalar_reference")
REPORT_NAME = "observer_scalar_reference_metrics.json"

SPINS = (-0.99, -0.9, 0.0, 0.9, 0.99)
FRAME_RADII = (2.5, 4.0, 10.0, 30.0)
ORBIT_RADII = (6.5, 10.0, 30.0)
NEAR_AXIS_THETAS = (
    1.0e-8,
    1.0e-5,
    0.3,
    0.5 * math.pi,
    math.pi - 0.3,
    math.pi - 1.0e-5,
    math.pi - 1.0e-8,
)
EXACT_AXIS_THETAS = (0.0, math.pi)

TOLERANCES: dict[str, float] = {
    # Contract double-reference ceilings are 1e-11 for u/tetrad and 1e-12
    # for initialized normalized null residual.  Keep the same or tighter
    # gates here, except for analytic aberration's stated 1e-10-rad ceiling.
    "four_velocity_normalization_abs": 1.0e-11,
    "tetrad_gram_max_abs": 1.0e-11,
    "tetrad_orientation_abs": 1.0e-11,
    "initialized_null_normalized_abs": 1.0e-12,
    "local_frequency_relative": 1.0e-12,
    "zamo_energy_relative": 1.0e-12,
    "circular_radial_geodesic_scaled": 2.0e-13,
    "circular_root_abs": 2.0e-14,
    "aberration_angle_rad": 1.0e-10,
    "lorentz_tetrad_gram_max_abs": 1.0e-12,
    "backward_sign_max_abs": 0.0,
    "fermi_walker_residual_max_abs": 2.0e-12,
    "thomas_rate_relative": 2.0e-12,
    "axis_limit_scalar_relative": 2.0e-10,
}


class ObserverDomainError(ValueError):
    """Expected physical or coordinate-domain rejection."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class KerrMetric:
    a: float
    r: float
    theta: float
    sigma: float
    delta: float
    big_a: float
    g: tuple[tuple[float, ...], ...]

    @property
    def gtt(self) -> float:
        return self.g[0][0]

    @property
    def gtphi(self) -> float:
        return self.g[0][3]

    @property
    def grr(self) -> float:
        return self.g[1][1]

    @property
    def gthth(self) -> float:
        return self.g[2][2]

    @property
    def gphiphi(self) -> float:
        return self.g[3][3]

    @property
    def alpha(self) -> float:
        return math.sqrt(self.sigma * self.delta / self.big_a)

    @property
    def omega(self) -> float:
        return 2.0 * self.a * self.r / self.big_a


@dataclass(frozen=True)
class Observer:
    mode: str
    u: tuple[float, float, float, float]
    omega_coordinate: float
    metadata: dict[str, Any]


Vector = tuple[float, float, float, float]
Spatial = tuple[float, float, float]
Matrix = tuple[tuple[float, ...], ...]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--report",
        type=Path,
        help="Optional exact report path; defaults to OUT_DIR/observer_scalar_reference_metrics.json.",
    )
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def event_horizon_radius(a: float) -> float:
    return 1.0 + math.sqrt(1.0 - a * a)


def stationary_limit_radius(a: float, theta: float) -> float:
    return 1.0 + math.sqrt(1.0 - a * a * math.cos(theta) ** 2)


def kerr_bl_metric(a: float, r: float, theta: float, *, allow_axis: bool = False) -> KerrMetric:
    if not (-1.0 < a < 1.0):
        raise ObserverDomainError("invalid_spin", "dimensionless Kerr spin must satisfy |a| < 1")
    if not (math.isfinite(r) and math.isfinite(theta)):
        raise ObserverDomainError("nonfinite_coordinate", "Kerr coordinates must be finite")
    if r <= event_horizon_radius(a):
        raise ObserverDomainError("outside_bl_exterior_domain", "Boyer-Lindquist exterior requires r > r_+")
    if theta < 0.0 or theta > math.pi:
        raise ObserverDomainError("invalid_theta", "theta must lie in [0, pi]")
    s = math.sin(theta)
    # ``sin(pi)`` is about 1.22e-16 in binary64, so detect the coordinate
    # axis with an explicit machine-scale threshold rather than equality.
    if not allow_axis and abs(s) <= 8.0 * sys.float_info.epsilon:
        raise ObserverDomainError(
            "bl_axis_coordinate_singularity",
            "exact Kerr BL axis needs an explicit regular local patch",
        )
    c = math.cos(theta)
    sigma = r * r + a * a * c * c
    delta = r * r - 2.0 * r + a * a
    big_a = (r * r + a * a) ** 2 - a * a * delta * s * s
    gtt = -(1.0 - 2.0 * r / sigma)
    gtphi = -2.0 * a * r * s * s / sigma
    grr = sigma / delta
    gthth = sigma
    gphiphi = big_a * s * s / sigma
    g = (
        (gtt, 0.0, 0.0, gtphi),
        (0.0, grr, 0.0, 0.0),
        (0.0, 0.0, gthth, 0.0),
        (gtphi, 0.0, 0.0, gphiphi),
    )
    return KerrMetric(a, r, theta, sigma, delta, big_a, g)


def dot(g: Matrix, x: Sequence[float], y: Sequence[float]) -> float:
    return math.fsum(g[i][j] * x[i] * y[j] for i in range(4) for j in range(4))


def scale(v: Sequence[float], s: float) -> Vector:
    return tuple(s * x for x in v)  # type: ignore[return-value]


def add(*vectors: Sequence[float]) -> Vector:
    return tuple(math.fsum(v[i] for v in vectors) for i in range(4))  # type: ignore[return-value]


def max_abs(v: Iterable[float]) -> float:
    return max((abs(x) for x in v), default=0.0)


def relative_error(actual: float, expected: float, floor: float = 1.0e-300) -> float:
    return abs(actual - expected) / max(abs(expected), floor)


def determinant(matrix: Sequence[Sequence[float]]) -> float:
    work = [list(row) for row in matrix]
    n = len(work)
    sign = 1.0
    det = 1.0
    for col in range(n):
        pivot = max(range(col, n), key=lambda row: abs(work[row][col]))
        if work[pivot][col] == 0.0:
            return 0.0
        if pivot != col:
            work[col], work[pivot] = work[pivot], work[col]
            sign = -sign
        pivot_value = work[col][col]
        det *= pivot_value
        for row in range(col + 1, n):
            factor = work[row][col] / pivot_value
            for j in range(col + 1, n):
                work[row][j] -= factor * work[col][j]
    return sign * det


def static_observer(metric: KerrMetric) -> Observer:
    if not metric.gtt < 0.0:
        raise ObserverDomainError(
            "static_observer_not_timelike",
            "static Kerr observer is invalid on or inside the stationary limit",
        )
    ut = 1.0 / math.sqrt(-metric.gtt)
    return Observer("static", (ut, 0.0, 0.0, 0.0), 0.0, {})


def zamo_observer(metric: KerrMetric) -> Observer:
    if not (metric.delta > 0.0 and metric.big_a > 0.0):
        raise ObserverDomainError("invalid_zamo_slice", "ZAMO needs a regular exterior BL slice")
    alpha = metric.alpha
    omega = metric.omega
    if not (math.isfinite(alpha) and alpha > 0.0):
        raise ObserverDomainError("invalid_zamo_lapse", "ZAMO lapse must be finite and positive")
    return Observer(
        "zamo",
        (1.0 / alpha, 0.0, 0.0, omega / alpha),
        omega,
        {"alpha": alpha, "frameDraggingOmega": omega},
    )


def coordinate_orientation(a: float, orbit: str) -> int:
    if orbit not in {"prograde", "retrograde"}:
        raise ValueError(f"unknown orbit label: {orbit}")
    if a == 0.0:
        return 1 if orbit == "prograde" else -1
    aligned = 1 if a > 0.0 else -1
    return aligned if orbit == "prograde" else -aligned


def circular_omega(a: float, r: float, orbit: str) -> float:
    sign = coordinate_orientation(a, orbit)
    denominator = r ** 1.5 + sign * a
    if not denominator > 0.0:
        raise ObserverDomainError("circular_root_unavailable", "circular geodesic root is unavailable")
    return sign / denominator


def isco_radius(a: float, orbit: str) -> float:
    sign = coordinate_orientation(a, orbit)
    z1 = 1.0 + (1.0 - a * a) ** (1.0 / 3.0) * (
        (1.0 + a) ** (1.0 / 3.0) + (1.0 - a) ** (1.0 / 3.0)
    )
    z2 = math.sqrt(3.0 * a * a + z1 * z1)
    align = 1.0 if a == 0.0 or sign * a > 0.0 else -1.0
    return 3.0 + z2 - align * math.sqrt((3.0 - z1) * (3.0 + z1 + 2.0 * z2))


def circular_observer(a: float, r: float, orbit: str) -> tuple[KerrMetric, Observer]:
    metric = kerr_bl_metric(a, r, 0.5 * math.pi)
    omega = circular_omega(a, r, orbit)
    norm_denominator = -(
        metric.gtt + 2.0 * omega * metric.gtphi + omega * omega * metric.gphiphi
    )
    if not (math.isfinite(norm_denominator) and norm_denominator > 0.0):
        raise ObserverDomainError(
            "circular_state_not_timelike",
            "requested circular geodesic root is null or spacelike at this radius",
        )
    ut = 1.0 / math.sqrt(norm_denominator)
    u = (ut, 0.0, 0.0, omega * ut)
    u_cov_t = metric.gtt * u[0] + metric.gtphi * u[3]
    u_cov_phi = metric.gtphi * u[0] + metric.gphiphi * u[3]
    risco = isco_radius(a, orbit)
    if math.isclose(r, risco, rel_tol=0.0, abs_tol=2.0e-12):
        stability = "marginal"
    else:
        stability = "stable" if r > risco else "unstable"
    observer = Observer(
        f"circular-{orbit}",
        u,
        omega,
        {
            "orbit": orbit,
            "coordinateOrientation": coordinate_orientation(a, orbit),
            "iscoRadiusM": risco,
            "stability": stability,
            "specificEnergy": -u_cov_t,
            "specificAngularMomentum": u_cov_phi,
        },
    )
    return metric, observer


def camera_tetrad(metric: KerrMetric, observer: Observer) -> tuple[Vector, Vector, Vector, Vector]:
    if abs(math.sin(metric.theta)) <= 8.0 * sys.float_info.epsilon or metric.gphiphi == 0.0:
        raise ObserverDomainError(
            "bl_axis_coordinate_singularity",
            "use the explicit orientation-preserving axis-limit patch at the exact pole",
        )
    u = observer.u
    radial: Vector = (0.0, 1.0 / math.sqrt(metric.grr), 0.0, 0.0)
    north: Vector = (0.0, 0.0, -1.0 / math.sqrt(metric.gthth), 0.0)
    phi_seed: Vector = (0.0, 0.0, 0.0, 1.0)
    phi_projection = add(phi_seed, scale(u, dot(metric.g, phi_seed, u)))
    phi_norm2 = dot(metric.g, phi_projection, phi_projection)
    if not (math.isfinite(phi_norm2) and phi_norm2 > 0.0):
        raise ObserverDomainError("degenerate_camera_seed", "azimuthal camera seed is degenerate")
    right = scale(phi_projection, 1.0 / math.sqrt(phi_norm2))
    # Axis order: right=e_phi, up=-e_theta, back=+e_r.  In the oriented
    # spatial basis (e_r,e_theta,e_phi), right x up = back.
    return (u, right, north, radial)


def gram_matrix(g: Matrix, tetrad: Sequence[Sequence[float]]) -> list[list[float]]:
    return [[dot(g, tetrad[a], tetrad[b]) for b in range(4)] for a in range(4)]


def gram_error(gram: Sequence[Sequence[float]]) -> float:
    eta = (-1.0, 1.0, 1.0, 1.0)
    return max(
        abs(gram[a][b] - (eta[a] if a == b else 0.0))
        for a in range(4)
        for b in range(4)
    )


def tetrad_orientation(metric: Matrix, tetrad: Sequence[Sequence[float]]) -> float:
    # Tetrad vectors are columns of the coordinate-component matrix.
    columns_as_rows = [[tetrad[col][row] for col in range(4)] for row in range(4)]
    metric_det = determinant(metric)
    if not metric_det < 0.0:
        raise ObserverDomainError("degenerate_metric", "metric determinant must be negative")
    return determinant(columns_as_rows) * math.sqrt(-metric_det)


def normalize3(v: Sequence[float]) -> Spatial:
    norm = math.sqrt(math.fsum(x * x for x in v))
    if not norm > 0.0:
        raise ValueError("zero spatial direction")
    return tuple(x / norm for x in v)  # type: ignore[return-value]


def tetrad_to_coordinate(tetrad: Sequence[Sequence[float]], local: Sequence[float]) -> Vector:
    return tuple(
        math.fsum(tetrad[a][mu] * local[a] for a in range(4)) for mu in range(4)
    )  # type: ignore[return-value]


def covariant(metric: Matrix, vector: Sequence[float]) -> Vector:
    return tuple(math.fsum(metric[mu][nu] * vector[nu] for nu in range(4)) for mu in range(4))  # type: ignore[return-value]


def ray_checks(metric: KerrMetric, observer: Observer, tetrad: Sequence[Sequence[float]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for xi, eta, focal in ((0.0, 0.0, 1.0), (0.2, -0.1, 1.0), (-0.7, 0.4, 1.3)):
        n_los = normalize3((xi, eta, -focal))
        k_local = (1.0, -n_los[0], -n_los[1], -n_los[2])
        q_local = (-1.0, n_los[0], n_los[1], n_los[2])
        k = tetrad_to_coordinate(tetrad, k_local)
        q = tetrad_to_coordinate(tetrad, q_local)
        minus_k_dot_u = -dot(metric.g, k, observer.u)
        q_dot_u = dot(metric.g, q, observer.u)
        null_scale = max(minus_k_dot_u * minus_k_dot_u, 1.0e-300)
        sign_error = max_abs(q[mu] + k[mu] for mu in range(4))
        zamo_error: float | None = None
        if observer.mode == "zamo":
            k_cov = covariant(metric.g, k)
            energy_inf = -k_cov[0]
            lz = k_cov[3]
            expected_local = (energy_inf - metric.omega * lz) / metric.alpha
            zamo_error = relative_error(minus_k_dot_u, expected_local)
        rows.append(
            {
                "imageSample": {"xi": xi, "eta": eta, "focalLength": focal},
                "nLOS": list(n_los),
                "kLocal": list(k_local),
                "qLocal": list(q_local),
                "k": list(k),
                "q": list(q),
                "minusKDotU": minus_k_dot_u,
                "qDotU": q_dot_u,
                "kNullNormalized": abs(dot(metric.g, k, k)) / null_scale,
                "qNullNormalized": abs(dot(metric.g, q, q)) / null_scale,
                "qEqualsMinusKMaxAbs": sign_error,
                "frequencyRelativeError": relative_error(minus_k_dot_u, 1.0),
                "zamoEnergyRelativeError": zamo_error,
            }
        )
    return rows


def frame_case(a: float, r: float, theta: float, mode: str) -> dict[str, Any]:
    metric = kerr_bl_metric(a, r, theta)
    observer = static_observer(metric) if mode == "static" else zamo_observer(metric)
    tetrad = camera_tetrad(metric, observer)
    gram = gram_matrix(metric.g, tetrad)
    orientation = tetrad_orientation(metric.g, tetrad)
    rays = ray_checks(metric, observer, tetrad)
    return {
        "spin": a,
        "rM": r,
        "thetaRad": theta,
        "observerMode": mode,
        "u": list(observer.u),
        "uNormalizationAbs": abs(dot(metric.g, observer.u, observer.u) + 1.0),
        "futureDirected": observer.u[0] > 0.0,
        "tetrad": [list(axis) for axis in tetrad],
        "gram": gram,
        "gramMaxAbsError": gram_error(gram),
        "orientation": orientation,
        "orientationAbsError": abs(orientation - 1.0),
        "rays": rays,
    }


def circular_radial_equation(a: float, r: float, omega: float) -> tuple[float, float]:
    # Exact equatorial radial derivatives of Kerr BL g_tt, g_tphi, g_phiphi.
    d_gtt = -2.0 / (r * r)
    d_gtphi = 2.0 * a / (r * r)
    d_gphiphi = 2.0 * r - 2.0 * a * a / (r * r)
    terms = (d_gtt, 2.0 * omega * d_gtphi, omega * omega * d_gphiphi)
    residual = math.fsum(terms)
    scale_value = max(math.fsum(abs(term) for term in terms), 1.0e-300)
    return residual, abs(residual) / scale_value


def circular_quadratic_roots(a: float, r: float) -> tuple[float, float]:
    d_gtt = -2.0 / (r * r)
    d_gtphi = 2.0 * a / (r * r)
    d_gphiphi = 2.0 * r - 2.0 * a * a / (r * r)
    discriminant = (2.0 * d_gtphi) ** 2 - 4.0 * d_gphiphi * d_gtt
    root_minus = (-2.0 * d_gtphi - math.sqrt(discriminant)) / (2.0 * d_gphiphi)
    root_plus = (-2.0 * d_gtphi + math.sqrt(discriminant)) / (2.0 * d_gphiphi)
    return (root_minus, root_plus)


def circular_case(a: float, r: float, orbit: str) -> dict[str, Any]:
    metric, observer = circular_observer(a, r, orbit)
    tetrad = camera_tetrad(metric, observer)
    gram = gram_matrix(metric.g, tetrad)
    orientation = tetrad_orientation(metric.g, tetrad)
    radial_residual, scaled_residual = circular_radial_equation(a, r, observer.omega_coordinate)
    roots = circular_quadratic_roots(a, r)
    root_error = min(abs(observer.omega_coordinate - root) for root in roots)
    signed_label_ok = (
        (a == 0.0 and math.copysign(1.0, observer.omega_coordinate) == (1.0 if orbit == "prograde" else -1.0))
        or (a != 0.0 and ((a * observer.omega_coordinate > 0.0) == (orbit == "prograde")))
    )
    return {
        "spin": a,
        "rM": r,
        "thetaRad": 0.5 * math.pi,
        "orbit": orbit,
        "omega": observer.omega_coordinate,
        "quadraticRoots": list(roots),
        "quadraticRootAbsError": root_error,
        "signedLabelCorrect": signed_label_ok,
        "radialGeodesicResidual": radial_residual,
        "radialGeodesicScaledResidual": scaled_residual,
        "u": list(observer.u),
        "uNormalizationAbs": abs(dot(metric.g, observer.u, observer.u) + 1.0),
        "metadata": observer.metadata,
        "gramMaxAbsError": gram_error(gram),
        "orientation": orientation,
        "orientationAbsError": abs(orientation - 1.0),
        "rays": ray_checks(metric, observer, tetrad),
    }


def axis_patch_metric(a: float, r: float) -> tuple[Matrix, float, float]:
    # At theta=0 or pi, x=theta*cos(phi), y=theta*sin(phi) (with an
    # orientation-preserving south-pole sign choice) gives the regular local
    # BL-axis limit diag(g_tt,g_rr,Sigma,Sigma).  g_tphi is O(theta^2).
    metric = kerr_bl_metric(a, r, 0.0, allow_axis=True)
    sigma_axis = r * r + a * a
    g_axis: Matrix = (
        (metric.gtt, 0.0, 0.0, 0.0),
        (0.0, metric.grr, 0.0, 0.0),
        (0.0, 0.0, sigma_axis, 0.0),
        (0.0, 0.0, 0.0, sigma_axis),
    )
    return g_axis, sigma_axis, math.sqrt(metric.delta / sigma_axis)


def axis_patch_case(a: float, r: float, pole: str, mode: str) -> dict[str, Any]:
    g_axis, sigma_axis, lapse_axis = axis_patch_metric(a, r)
    # Static and ZAMO coincide physically at the axis because the azimuthal
    # coordinate vector vanishes there; retain the requested label.
    u: Vector = (1.0 / lapse_axis, 0.0, 0.0, 0.0)
    tetrad: tuple[Vector, Vector, Vector, Vector] = (
        u,
        (0.0, 0.0, 0.0, 1.0 / math.sqrt(sigma_axis)),       # right = +y
        (0.0, 0.0, -1.0 / math.sqrt(sigma_axis), 0.0),      # up = -x
        (0.0, 1.0 / math.sqrt(g_axis[1][1]), 0.0, 0.0),     # back = +r
    )
    gram = gram_matrix(g_axis, tetrad)
    orientation = tetrad_orientation(g_axis, tetrad)
    theta_near = 1.0e-7 if pole == "north" else math.pi - 1.0e-7
    near = kerr_bl_metric(a, r, theta_near)
    near_observer = static_observer(near) if mode == "static" else zamo_observer(near)
    near_lapse = 1.0 / near_observer.u[0]
    angular_coefficient = near.gphiphi / (math.sin(theta_near) ** 2)
    scalar_limit_error = max(
        relative_error(near_lapse, lapse_axis),
        relative_error(near.gthth, sigma_axis),
        relative_error(angular_coefficient, sigma_axis),
    )
    # Reuse the ray convention in the regular patch with an Observer-shaped
    # local state; this does not claim BL coordinate components at theta=0.
    patch_observer = Observer(f"axis-patch-{mode}", u, 0.0, {})
    patch_metric = KerrMetric(a, r, 0.0, sigma_axis, r * r - 2.0 * r + a * a, sigma_axis ** 2, g_axis)
    rays = ray_checks(patch_metric, patch_observer, tetrad)
    return {
        "spin": a,
        "rM": r,
        "pole": pole,
        "requestedObserverMode": mode,
        "chart": "kerr-bl-axis-limit-local-cartesian",
        "coordinateOrder": ["t", "r", "x_axis", "y_axis"],
        "unpatchedBLComponentsAvailable": False,
        "u": list(u),
        "uNormalizationAbs": abs(dot(g_axis, u, u) + 1.0),
        "gram": gram,
        "gramMaxAbsError": gram_error(gram),
        "orientation": orientation,
        "orientationAbsError": abs(orientation - 1.0),
        "nearAxisScalarLimitRelativeError": scalar_limit_error,
        "rays": rays,
    }


def minkowski_dot(x: Sequence[float], y: Sequence[float]) -> float:
    return -x[0] * y[0] + math.fsum(x[i] * y[i] for i in range(1, 4))


def cross3(a: Sequence[float], b: Sequence[float]) -> Spatial:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def aberration_angle(a: Sequence[float], b: Sequence[float]) -> float:
    cross = cross3(a, b)
    return math.atan2(math.sqrt(math.fsum(x * x for x in cross)), math.fsum(a[i] * b[i] for i in range(3)))


def lorentz_observer_tetrad(beta: Spatial) -> tuple[Vector, Vector, Vector, Vector]:
    beta2 = math.fsum(x * x for x in beta)
    if not beta2 < 1.0:
        raise ObserverDomainError("superluminal_boost", "local Lorentz speed must satisfy beta^2 < 1")
    gamma = 1.0 / math.sqrt(1.0 - beta2)
    u: Vector = (gamma, gamma * beta[0], gamma * beta[1], gamma * beta[2])
    axes: list[Vector] = [u]
    for i in range(3):
        if beta2 == 0.0:
            spatial = [1.0 if i == j else 0.0 for j in range(3)]
            axes.append((0.0, spatial[0], spatial[1], spatial[2]))
            continue
        spatial = [
            (1.0 if i == j else 0.0) + (gamma - 1.0) * beta[i] * beta[j] / beta2
            for j in range(3)
        ]
        axes.append((gamma * beta[i], spatial[0], spatial[1], spatial[2]))
    return tuple(axes)  # type: ignore[return-value]


def analytic_aberration(beta: Spatial, ell: Spatial) -> tuple[float, Spatial]:
    beta2 = math.fsum(x * x for x in beta)
    if beta2 == 0.0:
        return 1.0, ell
    gamma = 1.0 / math.sqrt(1.0 - beta2)
    beta_dot_ell = math.fsum(beta[i] * ell[i] for i in range(3))
    doppler = gamma * (1.0 - beta_dot_ell)
    coefficient = (gamma - 1.0) * beta_dot_ell / beta2 - gamma
    shifted = tuple((ell[i] + coefficient * beta[i]) / doppler for i in range(3))
    return doppler, shifted  # type: ignore[return-value]


def lorentz_case(beta: Spatial, ell: Spatial) -> dict[str, Any]:
    ell = normalize3(ell)
    tetrad = lorentz_observer_tetrad(beta)
    k: Vector = (1.0, ell[0], ell[1], ell[2])
    measured = -minkowski_dot(k, tetrad[0])
    spatial_local = tuple(minkowski_dot(k, tetrad[i]) for i in range(1, 4))
    ell_local = tuple(x / measured for x in spatial_local)
    expected_frequency, expected_direction = analytic_aberration(beta, ell)
    gram = [[minkowski_dot(tetrad[a], tetrad[b]) for b in range(4)] for a in range(4)]
    return {
        "beta": list(beta),
        "betaMagnitude": math.sqrt(math.fsum(x * x for x in beta)),
        "ell": list(ell),
        "measuredFrequency": measured,
        "analyticDoppler": expected_frequency,
        "frequencyRelativeError": relative_error(measured, expected_frequency),
        "aberratedDirection": list(ell_local),
        "analyticAberratedDirection": list(expected_direction),
        "aberrationAngleErrorRad": aberration_angle(ell_local, expected_direction),
        "photonNullAbs": abs(minkowski_dot(k, k)),
        "observerNormalizationAbs": abs(minkowski_dot(tetrad[0], tetrad[0]) + 1.0),
        "tetradGramMaxAbsError": gram_error(gram),
    }


def fw_rhs(u: Vector, acceleration: Vector, axis: Vector) -> Vector:
    return add(scale(u, minkowski_dot(acceleration, axis)), scale(acceleration, -minkowski_dot(u, axis)))


def inertial_fw_cases() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for beta in ((0.0, 0.0, 0.0), (0.6, 0.0, 0.0), (0.2, -0.3, 0.4)):
        tetrad = lorentz_observer_tetrad(beta)
        acceleration: Vector = (0.0, 0.0, 0.0, 0.0)
        residual = 0.0
        for axis in tetrad[1:]:
            residual = max(residual, max_abs(fw_rhs(tetrad[0], acceleration, axis)))
        rows.append({"beta": list(beta), "fermiWalkerResidualMaxAbs": residual})
    return rows


def uniform_acceleration_fw_cases() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for proper_acceleration in (0.2, 1.0, 3.0):
        for tau in (-0.7, 0.0, 0.9):
            rapidity = proper_acceleration * tau
            c = math.cosh(rapidity)
            s = math.sinh(rapidity)
            u: Vector = (c, s, 0.0, 0.0)
            acceleration: Vector = (proper_acceleration * s, proper_acceleration * c, 0.0, 0.0)
            e1: Vector = (s, c, 0.0, 0.0)
            e2: Vector = (0.0, 0.0, 1.0, 0.0)
            e3: Vector = (0.0, 0.0, 0.0, 1.0)
            derivatives: tuple[Vector, Vector, Vector] = (
                (proper_acceleration * c, proper_acceleration * s, 0.0, 0.0),
                (0.0, 0.0, 0.0, 0.0),
                (0.0, 0.0, 0.0, 0.0),
            )
            residual = max(
                max_abs(derivatives[i][mu] - fw_rhs(u, acceleration, axis)[mu] for mu in range(4))
                for i, axis in enumerate((e1, e2, e3))
            )
            gram = [[minkowski_dot(a, b) for b in (u, e1, e2, e3)] for a in (u, e1, e2, e3)]
            rows.append(
                {
                    "properAcceleration": proper_acceleration,
                    "tau": tau,
                    "uNormalizationAbs": abs(minkowski_dot(u, u) + 1.0),
                    "uDotAccelerationAbs": abs(minkowski_dot(u, acceleration)),
                    "tetradGramMaxAbsError": gram_error(gram),
                    "fermiWalkerResidualMaxAbs": residual,
                    "transverseAxesConstant": derivatives[1] == derivatives[2] == (0.0, 0.0, 0.0, 0.0),
                }
            )
    return rows


def circular_fw_case(beta: float, omega_lab: float, phase_fraction: float) -> dict[str, Any]:
    gamma = 1.0 / math.sqrt(1.0 - beta * beta)
    period_tau = 2.0 * math.pi / (gamma * omega_lab)
    tau = phase_fraction * period_tau
    phase = gamma * omega_lab * tau
    chi = -gamma * gamma * omega_lab * tau
    phase_rate = gamma * omega_lab
    chi_rate = -gamma * gamma * omega_lab
    cp, sp = math.cos(phase), math.sin(phase)
    cc, sc = math.cos(chi), math.sin(chi)
    u: Vector = (gamma, -gamma * beta * sp, gamma * beta * cp, 0.0)
    acceleration: Vector = (0.0, -gamma * gamma * beta * omega_lab * cp, -gamma * gamma * beta * omega_lab * sp, 0.0)
    radial: Vector = (0.0, cp, sp, 0.0)
    tangent: Vector = (gamma * beta, -gamma * sp, gamma * cp, 0.0)
    zaxis: Vector = (0.0, 0.0, 0.0, 1.0)
    radial_prime: Vector = (0.0, -phase_rate * sp, phase_rate * cp, 0.0)
    tangent_prime: Vector = (0.0, -gamma * phase_rate * cp, -gamma * phase_rate * sp, 0.0)
    e1 = add(scale(radial, cc), scale(tangent, sc))
    e2 = add(scale(radial, -sc), scale(tangent, cc))
    e1_prime = add(
        scale(radial, -chi_rate * sc),
        scale(radial_prime, cc),
        scale(tangent, chi_rate * cc),
        scale(tangent_prime, sc),
    )
    e2_prime = add(
        scale(radial, -chi_rate * cc),
        scale(radial_prime, -sc),
        scale(tangent, -chi_rate * sc),
        scale(tangent_prime, cc),
    )
    residual = max(
        max_abs(e1_prime[mu] - fw_rhs(u, acceleration, e1)[mu] for mu in range(4)),
        max_abs(e2_prime[mu] - fw_rhs(u, acceleration, e2)[mu] for mu in range(4)),
        max_abs(fw_rhs(u, acceleration, zaxis)),
    )
    gram = [[minkowski_dot(a, b) for b in (u, e1, e2, zaxis)] for a in (u, e1, e2, zaxis)]
    measured_thomas_rate = (chi_rate + phase_rate) / gamma
    expected_thomas_rate = -(gamma - 1.0) * omega_lab
    full_orbit_frame_angle = -2.0 * math.pi * gamma + 2.0 * math.pi
    expected_full_orbit_angle = -2.0 * math.pi * (gamma - 1.0)
    return {
        "beta": beta,
        "gamma": gamma,
        "omegaLab": omega_lab,
        "phaseFraction": phase_fraction,
        "tau": tau,
        "uNormalizationAbs": abs(minkowski_dot(u, u) + 1.0),
        "uDotAccelerationAbs": abs(minkowski_dot(u, acceleration)),
        "tetradGramMaxAbsError": gram_error(gram),
        "fermiWalkerResidualMaxAbs": residual,
        "measuredThomasRateLab": measured_thomas_rate,
        "analyticThomasRateLab": expected_thomas_rate,
        "thomasRateRelativeError": relative_error(measured_thomas_rate, expected_thomas_rate),
        "fullOrbitFrameAngleRad": full_orbit_frame_angle,
        "analyticFullOrbitThomasAngleRad": expected_full_orbit_angle,
        "fullOrbitAngleAbsError": abs(full_orbit_frame_angle - expected_full_orbit_angle),
    }


def expected_rejections() -> dict[str, list[dict[str, Any]]]:
    static_rows: list[dict[str, Any]] = []
    for a in SPINS:
        if a == 0.0:
            continue
        theta = 0.5 * math.pi
        r = 0.5 * (event_horizon_radius(a) + stationary_limit_radius(a, theta))
        try:
            static_observer(kerr_bl_metric(a, r, theta))
        except ObserverDomainError as exc:
            static_rows.append(
                {
                    "spin": a,
                    "rM": r,
                    "thetaRad": theta,
                    "expectedCode": "static_observer_not_timelike",
                    "actualCode": exc.code,
                    "rejected": True,
                }
            )
        else:
            static_rows.append({"spin": a, "rM": r, "rejected": False, "actualCode": None})

    circular_rows: list[dict[str, Any]] = []
    for a in SPINS:
        for orbit in ("prograde", "retrograde"):
            r = event_horizon_radius(a) + 1.0e-6
            try:
                circular_observer(a, r, orbit)
            except ObserverDomainError as exc:
                circular_rows.append(
                    {
                        "spin": a,
                        "rM": r,
                        "orbit": orbit,
                        "expectedCode": "circular_state_not_timelike",
                        "actualCode": exc.code,
                        "rejected": True,
                    }
                )
            else:
                circular_rows.append({"spin": a, "rM": r, "orbit": orbit, "rejected": False, "actualCode": None})

    axis_rows: list[dict[str, Any]] = []
    for a in SPINS:
        for theta in EXACT_AXIS_THETAS:
            try:
                kerr_bl_metric(a, 10.0, theta)
            except ObserverDomainError as exc:
                axis_rows.append(
                    {
                        "spin": a,
                        "thetaRad": theta,
                        "expectedCode": "bl_axis_coordinate_singularity",
                        "actualCode": exc.code,
                        "rejected": True,
                    }
                )
            else:
                axis_rows.append({"spin": a, "thetaRad": theta, "rejected": False, "actualCode": None})
    return {"staticErgosphere": static_rows, "nonTimelikeCircular": circular_rows, "unpatchedExactBLAxis": axis_rows}


def numeric_tree_is_finite(value: Any) -> bool:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return True
    if isinstance(value, (int, float)):
        return math.isfinite(float(value))
    if isinstance(value, dict):
        return all(numeric_tree_is_finite(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return all(numeric_tree_is_finite(item) for item in value)
    return True


def collect_metrics(report: dict[str, Any]) -> dict[str, Any]:
    frame_cases = report["cases"]["kerrFrames"]
    circular_cases = report["cases"]["circularObservers"]
    axis_cases = report["cases"]["axisLimitPatches"]
    lorentz_cases = report["cases"]["lorentzAberration"]
    fw_groups = report["cases"]["fermiWalker"]

    ray_rows = [ray for case in frame_cases + circular_cases + axis_cases for ray in case["rays"]]
    fw_rows = fw_groups["inertial"] + fw_groups["uniformProperAcceleration"] + fw_groups["uniformCircularMotion"]
    rejection_groups = report["cases"]["expectedRejections"]
    rejection_rows = [row for rows in rejection_groups.values() for row in rows]
    return {
        "kerrFrameCaseCount": len(frame_cases),
        "circularObserverCaseCount": len(circular_cases),
        "axisLimitPatchCaseCount": len(axis_cases),
        "backwardRayCaseCount": len(ray_rows),
        "lorentzAberrationCaseCount": len(lorentz_cases),
        "fermiWalkerCaseCount": len(fw_rows),
        "expectedRejectionCaseCount": len(rejection_rows),
        "maxFourVelocityNormalizationAbs": max(
            [case["uNormalizationAbs"] for case in frame_cases + circular_cases + axis_cases]
            + [case.get("uNormalizationAbs", 0.0) for case in fw_rows]
        ),
        "maxTetradGramAbs": max(
            [case["gramMaxAbsError"] for case in frame_cases + circular_cases + axis_cases]
            + [case["tetradGramMaxAbsError"] for case in lorentz_cases]
            + [case.get("tetradGramMaxAbsError", 0.0) for case in fw_rows]
        ),
        "maxTetradOrientationAbs": max(case["orientationAbsError"] for case in frame_cases + circular_cases + axis_cases),
        "maxInitializedNullNormalizedAbs": max(max(ray["kNullNormalized"], ray["qNullNormalized"]) for ray in ray_rows),
        "maxBackwardSignAbs": max(ray["qEqualsMinusKMaxAbs"] for ray in ray_rows),
        "maxLocalFrequencyRelative": max(ray["frequencyRelativeError"] for ray in ray_rows),
        "maxZamoEnergyRelative": max(
            ray["zamoEnergyRelativeError"]
            for ray in ray_rows
            if ray["zamoEnergyRelativeError"] is not None
        ),
        "maxCircularRadialGeodesicScaled": max(case["radialGeodesicScaledResidual"] for case in circular_cases),
        "maxCircularRootAbs": max(case["quadraticRootAbsError"] for case in circular_cases),
        "allCircularSignedLabelsCorrect": all(case["signedLabelCorrect"] for case in circular_cases),
        "maxAberrationAngleRad": max(case["aberrationAngleErrorRad"] for case in lorentz_cases),
        "maxLorentzFrequencyRelative": max(case["frequencyRelativeError"] for case in lorentz_cases),
        "maxLorentzTetradGramAbs": max(case["tetradGramMaxAbsError"] for case in lorentz_cases),
        "maxFermiWalkerResidualAbs": max(case["fermiWalkerResidualMaxAbs"] for case in fw_rows),
        "maxThomasRateRelative": max(case["thomasRateRelativeError"] for case in fw_groups["uniformCircularMotion"]),
        "maxAxisLimitScalarRelative": max(case["nearAxisScalarLimitRelativeError"] for case in axis_cases),
        "allExpectedStatesRejected": all(
            row.get("rejected", False) and row.get("actualCode") == row.get("expectedCode") for row in rejection_rows
        ),
        "allFrequenciesPositive": all(ray["minusKDotU"] > 0.0 and ray["qDotU"] > 0.0 for ray in ray_rows),
        "allConstructedNumericsFinite": numeric_tree_is_finite(report["cases"]),
    }


def evaluate_gates(metrics: dict[str, Any]) -> list[dict[str, Any]]:
    specs: list[tuple[str, Any, str, float | bool]] = [
        ("four_velocity_normalization", metrics["maxFourVelocityNormalizationAbs"], "<=", TOLERANCES["four_velocity_normalization_abs"]),
        ("tetrad_gram", metrics["maxTetradGramAbs"], "<=", TOLERANCES["tetrad_gram_max_abs"]),
        ("tetrad_orientation", metrics["maxTetradOrientationAbs"], "<=", TOLERANCES["tetrad_orientation_abs"]),
        ("initialized_null", metrics["maxInitializedNullNormalizedAbs"], "<=", TOLERANCES["initialized_null_normalized_abs"]),
        ("backward_q_equals_minus_k", metrics["maxBackwardSignAbs"], "<=", TOLERANCES["backward_sign_max_abs"]),
        ("local_frequency_from_contraction", metrics["maxLocalFrequencyRelative"], "<=", TOLERANCES["local_frequency_relative"]),
        ("zamo_energy_identity", metrics["maxZamoEnergyRelative"], "<=", TOLERANCES["zamo_energy_relative"]),
        ("circular_radial_geodesic", metrics["maxCircularRadialGeodesicScaled"], "<=", TOLERANCES["circular_radial_geodesic_scaled"]),
        ("circular_analytic_root", metrics["maxCircularRootAbs"], "<=", TOLERANCES["circular_root_abs"]),
        ("circular_signed_labels", metrics["allCircularSignedLabelsCorrect"], "is", True),
        ("aberration_direction", metrics["maxAberrationAngleRad"], "<=", TOLERANCES["aberration_angle_rad"]),
        ("lorentz_frequency", metrics["maxLorentzFrequencyRelative"], "<=", TOLERANCES["local_frequency_relative"]),
        ("lorentz_tetrad", metrics["maxLorentzTetradGramAbs"], "<=", TOLERANCES["lorentz_tetrad_gram_max_abs"]),
        ("fermi_walker", metrics["maxFermiWalkerResidualAbs"], "<=", TOLERANCES["fermi_walker_residual_max_abs"]),
        ("thomas_precession", metrics["maxThomasRateRelative"], "<=", TOLERANCES["thomas_rate_relative"]),
        ("axis_limit_patch", metrics["maxAxisLimitScalarRelative"], "<=", TOLERANCES["axis_limit_scalar_relative"]),
        ("invalid_states_rejected", metrics["allExpectedStatesRejected"], "is", True),
        ("future_frequencies_positive", metrics["allFrequenciesPositive"], "is", True),
        ("constructed_states_finite", metrics["allConstructedNumericsFinite"], "is", True),
    ]
    rows = []
    for name, actual, operation, expected in specs:
        passed = actual <= expected if operation == "<=" else actual is expected
        rows.append({"name": name, "actual": actual, "operation": operation, "expected": expected, "passed": passed})
    return rows


def build_report() -> dict[str, Any]:
    frame_cases: list[dict[str, Any]] = []
    for a in SPINS:
        for r in FRAME_RADII:
            if r <= event_horizon_radius(a):
                continue
            for theta in NEAR_AXIS_THETAS:
                for mode in ("static", "zamo"):
                    frame_cases.append(frame_case(a, r, theta, mode))

    circular_cases = [
        circular_case(a, r, orbit)
        for a in SPINS
        for r in ORBIT_RADII
        for orbit in ("prograde", "retrograde")
    ]

    axis_cases = [
        axis_patch_case(a, r, pole, mode)
        for a in SPINS
        for r in (2.5, 10.0, 30.0)
        for pole in ("north", "south")
        for mode in ("static", "zamo")
    ]

    beta_cases: tuple[Spatial, ...] = (
        (0.0, 0.0, 0.0),
        (0.1, 0.0, 0.0),
        (0.7, 0.0, 0.0),
        (0.0, -0.9, 0.0),
        normalize3((0.3, -0.4, 0.2)),
    )
    # Scale the last unit direction to beta=0.99.
    beta_cases = beta_cases[:-1] + (tuple(0.99 * x for x in beta_cases[-1]),)  # type: ignore[assignment]
    direction_cases: tuple[Spatial, ...] = (
        (1.0, 0.0, 0.0),
        (-1.0, 0.0, 0.0),
        (0.0, 1.0, 0.0),
        normalize3((1.0, 2.0, -3.0)),
        normalize3((-0.2, 0.4, 0.9)),
    )
    lorentz_cases = [lorentz_case(beta, ell) for beta in beta_cases for ell in direction_cases]

    circular_fw = [
        circular_fw_case(beta, 0.7, fraction)
        for beta in (0.1, 0.5, 0.8)
        for fraction in (0.0, 0.13, 0.37, 0.9)
    ]

    report: dict[str, Any] = {
        "schema": "gargantua.observer-scalar-reference.v1",
        "generatedUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "runtime": {
            "python": sys.version,
            "implementation": platform.python_implementation(),
            "floatMantissaBits": sys.float_info.mant_dig,
            "floatRadix": sys.float_info.radix,
        },
        "claimBoundary": {
            "stage": "observer-contract-stage-0-double-reference",
            "internalAnalyticReference": True,
            "productionSwiftMetalIntegrated": False,
            "productionGpuTest": False,
            "externalReferenceCompared": False,
            "gyotoCompared": False,
            "grtransCompared": False,
            "blacklightCompared": False,
            "allowedClaim": "analytic scalar equations and conventions pass in an independent binary64 harness",
            "forbiddenClaim": "production observer/worldline implementation or external-code agreement",
        },
        "conventions": {
            "units": "G=c=M_BH=1",
            "metric": "Kerr Boyer-Lindquist",
            "metricSignature": "(-,+,+,+)",
            "coordinateOrder": ["t", "r", "theta", "phi"],
            "spin": "signed dimensionless chi=a/M",
            "circularLabels": "prograde/retrograde are relative to signed spin; at chi=0, +/- phi fixes the label",
            "cameraAxes": {"e1": "right=+azimuth", "e2": "up=-theta", "e3": "back=+radial"},
            "centralOpticalDirection": "-e3",
            "photon": "future-directed k",
            "backwardIntegrationTangent": "past-directed q=-k",
            "frequency": "nu proportional to -k.u",
            "axisPolicy": "exact BL axis is coordinate-singular; use explicit orientation-preserving local Cartesian axis-limit patch",
        },
        "tolerances": TOLERANCES,
        "grid": {
            "spins": list(SPINS),
            "frameRadiiM": list(FRAME_RADII),
            "orbitRadiiM": list(ORBIT_RADII),
            "nearAxisThetaRad": list(NEAR_AXIS_THETAS),
            "exactAxisThetaRad": list(EXACT_AXIS_THETAS),
        },
        "cases": {
            "kerrFrames": frame_cases,
            "circularObservers": circular_cases,
            "axisLimitPatches": axis_cases,
            "lorentzAberration": lorentz_cases,
            "fermiWalker": {
                "inertial": inertial_fw_cases(),
                "uniformProperAcceleration": uniform_acceleration_fw_cases(),
                "uniformCircularMotion": circular_fw,
            },
            "expectedRejections": expected_rejections(),
        },
    }
    report["metrics"] = collect_metrics(report)
    report["gates"] = evaluate_gates(report["metrics"])
    report["passed"] = all(gate["passed"] for gate in report["gates"])
    return report


def main() -> int:
    args = parse_args()
    report_path = args.report or (args.out_dir / REPORT_NAME)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report = build_report()
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if not args.quiet:
        status = "PASS" if report["passed"] else "FAIL"
        print(f"[{status}] observer scalar reference: {report_path}")
        for gate in report["gates"]:
            marker = "PASS" if gate["passed"] else "FAIL"
            print(f"  [{marker}] {gate['name']}: {gate['actual']} {gate['operation']} {gate['expected']}")
        print("  claim: internal binary64 analytic Stage-0 reference only; no production Metal or Gyoto comparison")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
