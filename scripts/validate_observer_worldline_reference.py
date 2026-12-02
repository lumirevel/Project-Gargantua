#!/usr/bin/env python3
"""Binary64 scalar reference for OBS-WORLDLINE-REF-1.

This is a validation-lab oracle for proper-time observer worldlines and camera
frame transport.  It deliberately does not call the Swift/Metal renderer and
does not claim external-code agreement.  The reference covers

* analytic Minkowski inertial, Rindler and uniform-circular worldlines;
* Schwarzschild static, circular-geodesic, and horizon-regular radial-freefall
  worldlines;
* Kerr-Boyer-Lindquist static, ZAMO and both signed circular-geodesic roots;
* parallel transport for geodesics and Fermi-Walker transport for accelerated
  paths, without numerical re-orthonormalization;
* exact Thomas and Schwarzschild de-Sitter-precession checks;
* observer-proper-time global/rolling shutter event schedules and quadrature;
* fail-closed domain and sampled-worldline checks.

Python ``float`` is IEEE-754 binary64 on the supported CPython runtime.  Kerr
Christoffel symbols use complex-step metric derivatives, independently of the
production Metal geodesic implementation.
"""

from __future__ import annotations

import argparse
import cmath
import datetime as dt
import json
import math
import platform
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence


DEFAULT_OUT_DIR = Path("/private/tmp/bh_observer_worldline_reference")
REPORT_NAME = "observer_worldline_reference_metrics.json"

Vector = tuple[float, float, float, float]
Matrix = tuple[tuple[float, ...], ...]
Triad = tuple[Vector, Vector, Vector]

TOLERANCES: dict[str, float] = {
    "u_normalization_abs": 2.0e-12,
    "u_dot_a_abs": 2.0e-12,
    "worldline_tangent_abs": 3.0e-8,
    "worldline_acceleration_abs": 3.0e-8,
    "geodesic_acceleration_abs": 2.0e-11,
    "accelerated_invariant_relative": 2.0e-12,
    "transport_gram_abs": 1.0e-10,
    "transport_u_orthogonality_abs": 1.0e-10,
    "transport_orientation_abs": 1.0e-10,
    "transport_refinement_final_abs": 1.0e-9,
    "transport_refinement_min_ratio": 7.0,
    "thomas_angle_abs_rad": 2.0e-9,
    "de_sitter_angle_abs_rad": 2.0e-9,
    "kerr_circular_root_scaled": 2.0e-13,
    "schwarzschild_kerr_a0_metric_abs": 2.0e-14,
    "schwarzschild_kerr_a0_connection_abs": 2.0e-13,
    "shutter_average_abs": 2.0e-7,
    "shutter_refinement_min_ratio": 3.5,
    "shutter_event_abs": 2.0e-14,
    "sampled_worldline_norm_abs": 2.0e-11,
}


class WorldlineDomainError(ValueError):
    """A requested observer state is physically or numerically invalid."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class State:
    tau: float
    x: Vector
    u: Vector
    a: Vector
    metric: Matrix
    connection: tuple[tuple[tuple[float, ...], ...], ...]


@dataclass(frozen=True)
class Worldline:
    name: str
    chart: str
    dynamics: str
    attitude: str
    state: Callable[[float], State]
    initial_triad: Triad
    interval: tuple[float, float]
    metadata: dict[str, Any]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def vadd(a: Vector, b: Vector, scale: float = 1.0) -> Vector:
    return tuple(a[i] + scale * b[i] for i in range(4))  # type: ignore[return-value]


def vscale(a: Vector, scale: float) -> Vector:
    return tuple(scale * value for value in a)  # type: ignore[return-value]


def max_vector_delta(a: Sequence[Vector], b: Sequence[Vector]) -> float:
    return max(abs(a[i][mu] - b[i][mu]) for i in range(len(a)) for mu in range(4))


def mat_vec(g: Matrix, v: Vector) -> Vector:
    return tuple(sum(g[mu][nu] * v[nu] for nu in range(4)) for mu in range(4))  # type: ignore[return-value]


def dot(g: Matrix, a: Vector, b: Vector) -> float:
    return sum(a[mu] * g[mu][nu] * b[nu] for mu in range(4) for nu in range(4))


def norm_spacelike(g: Matrix, v: Vector) -> float:
    value = dot(g, v, v)
    if value < -1.0e-13:
        raise WorldlineDomainError("non_spacelike_vector", f"expected spacelike norm, got {value}")
    return math.sqrt(max(value, 0.0))


def inverse4(matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    work = [list(row) + [1.0 if i == j else 0.0 for j in range(4)] for i, row in enumerate(matrix)]
    for column in range(4):
        pivot = max(range(column, 4), key=lambda row: abs(work[row][column]))
        if abs(work[pivot][column]) <= 1.0e-30:
            raise WorldlineDomainError("singular_metric", "metric matrix is singular")
        work[column], work[pivot] = work[pivot], work[column]
        divisor = work[column][column]
        work[column] = [value / divisor for value in work[column]]
        for row in range(4):
            if row == column:
                continue
            factor = work[row][column]
            work[row] = [work[row][j] - factor * work[column][j] for j in range(8)]
    return [row[4:] for row in work]


def determinant4(matrix: Sequence[Sequence[float]]) -> float:
    work = [list(row) for row in matrix]
    determinant = 1.0
    sign = 1.0
    for column in range(4):
        pivot = max(range(column, 4), key=lambda row: abs(work[row][column]))
        if abs(work[pivot][column]) <= 1.0e-300:
            return 0.0
        if pivot != column:
            work[column], work[pivot] = work[pivot], work[column]
            sign = -sign
        pivot_value = work[column][column]
        determinant *= pivot_value
        for row in range(column + 1, 4):
            factor = work[row][column] / pivot_value
            for j in range(column + 1, 4):
                work[row][j] -= factor * work[column][j]
    return sign * determinant


def zero_connection() -> tuple[tuple[tuple[float, ...], ...], ...]:
    return tuple(tuple(tuple(0.0 for _ in range(4)) for _ in range(4)) for _ in range(4))


MINKOWSKI: Matrix = (
    (-1.0, 0.0, 0.0, 0.0),
    (0.0, 1.0, 0.0, 0.0),
    (0.0, 0.0, 1.0, 0.0),
    (0.0, 0.0, 0.0, 1.0),
)
ZERO_CONNECTION = zero_connection()


def _schwarzschild_metric_raw(r: complex, theta: complex) -> tuple[tuple[complex, ...], ...]:
    f = 1.0 - 2.0 / r
    s = cmath.sin(theta)
    return (
        (-f, 0j, 0j, 0j),
        (0j, 1.0 / f, 0j, 0j),
        (0j, 0j, r * r, 0j),
        (0j, 0j, 0j, r * r * s * s),
    )


def _schwarzschild_ingoing_ef_metric_raw(r: complex, theta: complex) -> tuple[tuple[complex, ...], ...]:
    """Ingoing Eddington-Finkelstein metric ordered as (v,r,theta,phi)."""
    f = 1.0 - 2.0 / r
    s = cmath.sin(theta)
    return (
        (-f, 1.0 + 0j, 0j, 0j),
        (1.0 + 0j, 0j, 0j, 0j),
        (0j, 0j, r * r, 0j),
        (0j, 0j, 0j, r * r * s * s),
    )


def _kerr_metric_raw(a: float, r: complex, theta: complex) -> tuple[tuple[complex, ...], ...]:
    s = cmath.sin(theta)
    c = cmath.cos(theta)
    sigma = r * r + a * a * c * c
    delta = r * r - 2.0 * r + a * a
    big_a = (r * r + a * a) ** 2 - a * a * delta * s * s
    gtt = -(1.0 - 2.0 * r / sigma)
    gtp = -2.0 * a * r * s * s / sigma
    return (
        (gtt, 0j, 0j, gtp),
        (0j, sigma / delta, 0j, 0j),
        (0j, 0j, sigma, 0j),
        (gtp, 0j, 0j, big_a * s * s / sigma),
    )


def event_horizon_radius(a: float) -> float:
    if not math.isfinite(a) or abs(a) >= 1.0:
        raise WorldlineDomainError("invalid_spin", "Kerr spin must be finite and satisfy |a| < 1")
    return 1.0 + math.sqrt(1.0 - a * a)


def stationary_limit_radius(a: float, theta: float) -> float:
    return 1.0 + math.sqrt(1.0 - a * a * math.cos(theta) ** 2)


def metric_and_connection(
    family: str, r: float, theta: float, *, spin: float = 0.0
) -> tuple[Matrix, tuple[tuple[tuple[float, ...], ...], ...]]:
    if not all(math.isfinite(value) for value in (r, theta, spin)):
        raise WorldlineDomainError("nonfinite_coordinate", "metric coordinates and spin must be finite")
    if theta <= 0.0 or theta >= math.pi:
        raise WorldlineDomainError("bl_axis_requires_regular_chart", "unpatched BL theta must lie strictly inside (0,pi)")
    if family == "schwarzschild":
        if r <= 2.0:
            raise WorldlineDomainError("outside_schwarzschild_exterior", "Schwarzschild reference requires r > 2M")
        raw = lambda rr, th: _schwarzschild_metric_raw(rr, th)
    elif family == "schwarzschild-ingoing-ef":
        if r <= 0.0:
            raise WorldlineDomainError("schwarzschild_curvature_singularity", "ingoing EF reference requires r > 0")
        raw = lambda rr, th: _schwarzschild_ingoing_ef_metric_raw(rr, th)
    elif family == "kerr":
        if r <= event_horizon_radius(spin):
            raise WorldlineDomainError("outside_kerr_bl_exterior", "Kerr BL reference requires r > r_+")
        raw = lambda rr, th: _kerr_metric_raw(spin, rr, th)
    else:
        raise WorldlineDomainError("unknown_metric", f"unknown metric family: {family}")

    raw_real = raw(complex(r, 0.0), complex(theta, 0.0))
    g: Matrix = tuple(tuple(float(raw_real[i][j].real) for j in range(4)) for i in range(4))
    inv = inverse4(g)
    derivatives = [[[0.0 for _ in range(4)] for _ in range(4)] for _ in range(4)]
    h = 1.0e-30
    for coordinate in (1, 2):
        rr = complex(r, h if coordinate == 1 else 0.0)
        th = complex(theta, h if coordinate == 2 else 0.0)
        shifted = raw(rr, th)
        for i in range(4):
            for j in range(4):
                derivatives[coordinate][i][j] = shifted[i][j].imag / h

    gamma = [[[0.0 for _ in range(4)] for _ in range(4)] for _ in range(4)]
    for mu in range(4):
        for alpha in range(4):
            for beta in range(4):
                gamma[mu][alpha][beta] = 0.5 * sum(
                    inv[mu][nu]
                    * (
                        derivatives[alpha][nu][beta]
                        + derivatives[beta][nu][alpha]
                        - derivatives[nu][alpha][beta]
                    )
                    for nu in range(4)
                )
    frozen = tuple(tuple(tuple(gamma[mu][a][b] for b in range(4)) for a in range(4)) for mu in range(4))
    return g, frozen


def acceleration_from_connection(
    connection: tuple[tuple[tuple[float, ...], ...], ...], u: Vector
) -> Vector:
    return tuple(
        sum(connection[mu][alpha][beta] * u[alpha] * u[beta] for alpha in range(4) for beta in range(4))
        for mu in range(4)
    )  # type: ignore[return-value]


def stationary_observer_worldline(
    *,
    name: str,
    family: str,
    spin: float,
    r: float,
    theta: float,
    omega: float,
    dynamics: str,
    interval: tuple[float, float],
    metadata: dict[str, Any],
) -> Worldline:
    g, connection = metric_and_connection(family, r, theta, spin=spin)
    timelike_factor = -(g[0][0] + 2.0 * omega * g[0][3] + omega * omega * g[3][3])
    if not math.isfinite(timelike_factor) or timelike_factor <= 0.0:
        raise WorldlineDomainError("non_timelike_circular_state", "requested stationary circular direction is not timelike")
    ut = 1.0 / math.sqrt(timelike_factor)
    u: Vector = (ut, 0.0, 0.0, omega * ut)
    acceleration = acceleration_from_connection(connection, u)

    radial: Vector = (0.0, 1.0 / math.sqrt(g[1][1]), 0.0, 0.0)
    polar: Vector = (0.0, 0.0, 1.0 / math.sqrt(g[2][2]), 0.0)
    phi_seed: Vector = (0.0, 0.0, 0.0, 1.0)
    tangent = vadd(phi_seed, u, dot(g, phi_seed, u))
    tangent = vscale(tangent, 1.0 / norm_spacelike(g, tangent))
    triad: Triad = (radial, polar, tangent)

    def state(tau: float) -> State:
        if not math.isfinite(tau) or tau < interval[0] - 1.0e-12 or tau > interval[1] + 1.0e-12:
            raise WorldlineDomainError("proper_time_out_of_range", f"tau={tau} outside {interval}")
        x: Vector = (ut * tau, r, theta, omega * ut * tau)
        return State(tau, x, u, acceleration, g, connection)

    return Worldline(name, f"{family}-boyer-lindquist", dynamics, "parallel" if dynamics == "geodesic" else "fermi-walker", state, triad, interval, metadata)


def circular_geodesic_omega(family: str, r: float, *, spin: float, direction: int) -> tuple[float, float]:
    if direction not in (-1, 1):
        raise WorldlineDomainError("invalid_orbit_direction", "direction must be -1 or +1")
    g, _ = metric_and_connection(family, r, 0.5 * math.pi, spin=spin)
    h = 1.0e-30
    if family == "schwarzschild":
        shifted = _schwarzschild_metric_raw(complex(r, h), complex(0.5 * math.pi, 0.0))
    else:
        shifted = _kerr_metric_raw(spin, complex(r, h), complex(0.5 * math.pi, 0.0))
    dr_gtt = shifted[0][0].imag / h
    dr_gtp = shifted[0][3].imag / h
    dr_gpp = shifted[3][3].imag / h
    discriminant = dr_gtp * dr_gtp - dr_gpp * dr_gtt
    if discriminant <= 0.0 or dr_gpp == 0.0:
        raise WorldlineDomainError("no_circular_geodesic_root", "radial geodesic equation has no real root")
    roots = ((-dr_gtp + math.sqrt(discriminant)) / dr_gpp, (-dr_gtp - math.sqrt(discriminant)) / dr_gpp)
    candidates = [value for value in roots if math.copysign(1.0, value) == float(direction)]
    if len(candidates) != 1:
        raise WorldlineDomainError("missing_signed_circular_root", f"could not select direction {direction} from {roots}")
    omega = candidates[0]
    residual = dr_gtt + 2.0 * omega * dr_gtp + omega * omega * dr_gpp
    scale = abs(dr_gtt) + 2.0 * abs(omega * dr_gtp) + abs(omega * omega * dr_gpp)
    _ = g
    return omega, abs(residual) / max(scale, 1.0e-300)


def kerr_isco_radius(spin: float, direction: int) -> float:
    if direction not in (-1, 1):
        raise WorldlineDomainError("invalid_orbit_direction", "direction must be -1 or +1")
    event_horizon_radius(spin)
    z1 = 1.0 + (1.0 - spin * spin) ** (1.0 / 3.0) * (
        (1.0 + spin) ** (1.0 / 3.0) + (1.0 - spin) ** (1.0 / 3.0)
    )
    z2 = math.sqrt(3.0 * spin * spin + z1 * z1)
    signed_alignment = direction * (1 if spin >= 0.0 else -1)
    return 3.0 + z2 - signed_alignment * math.sqrt((3.0 - z1) * (3.0 + z1 + 2.0 * z2))


def make_static(family: str, *, spin: float, r: float, theta: float, duration: float = 12.0) -> Worldline:
    g, _ = metric_and_connection(family, r, theta, spin=spin)
    if g[0][0] >= 0.0:
        raise WorldlineDomainError("static_inside_stationary_limit", "static observer requires g_tt < 0")
    return stationary_observer_worldline(
        name=f"{family}-static-a{spin:+.2f}-r{r:g}", family=family, spin=spin, r=r, theta=theta,
        omega=0.0, dynamics="accelerated", interval=(0.0, duration),
        metadata={"observerMode": "static", "declaredAccelerated": True},
    )


def make_zamo(*, spin: float, r: float, theta: float, duration: float = 12.0) -> Worldline:
    g, _ = metric_and_connection("kerr", r, theta, spin=spin)
    omega = -g[0][3] / g[3][3]
    return stationary_observer_worldline(
        name=f"kerr-zamo-a{spin:+.2f}-r{r:g}", family="kerr", spin=spin, r=r, theta=theta,
        omega=omega, dynamics="accelerated", interval=(0.0, duration),
        metadata={"observerMode": "zamo", "declaredAccelerated": True, "omega": omega},
    )


def make_circular_geodesic(family: str, *, spin: float, r: float, direction: int) -> Worldline:
    omega, root_residual = circular_geodesic_omega(family, r, spin=spin, direction=direction)
    g, _ = metric_and_connection(family, r, 0.5 * math.pi, spin=spin)
    factor = -(g[0][0] + 2.0 * omega * g[0][3] + omega * omega * g[3][3])
    if factor <= 0.0:
        raise WorldlineDomainError("circular_geodesic_not_timelike", "circular root is null or spacelike")
    ut = 1.0 / math.sqrt(factor)
    uphi = omega * ut
    period_tau = 2.0 * math.pi / abs(uphi)
    isco = 6.0 if family == "schwarzschild" else kerr_isco_radius(spin, direction)
    stability = "stable" if r > isco + 1.0e-12 else ("marginal" if abs(r - isco) <= 1.0e-12 else "unstable")
    return stationary_observer_worldline(
        name=f"{family}-circular-a{spin:+.2f}-s{direction:+d}-r{r:g}", family=family, spin=spin,
        r=r, theta=0.5 * math.pi, omega=omega, dynamics="geodesic", interval=(0.0, period_tau),
        metadata={
            "observerMode": "circular-geodesic", "directionSignPhi": direction,
            "radiusM": r,
            "omega": omega, "uPhi": uphi, "properPeriodM": period_tau,
            "radialRootScaledResidual": root_residual, "iscoM": isco, "stability": stability,
        },
    )


def make_minkowski_inertial(beta: tuple[float, float, float], duration: float = 10.0) -> Worldline:
    beta2 = sum(value * value for value in beta)
    if not math.isfinite(beta2) or beta2 >= 1.0:
        raise WorldlineDomainError("superluminal_local_velocity", "Minkowski inertial beta must satisfy |beta| < 1")
    gamma = 1.0 / math.sqrt(1.0 - beta2)
    u: Vector = (gamma, gamma * beta[0], gamma * beta[1], gamma * beta[2])
    zero: Vector = (0.0, 0.0, 0.0, 0.0)
    # Build a rest triad by Gram-Schmidt from Cartesian seeds.
    triad_list: list[Vector] = []
    for seed in ((0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0)):
        value = vadd(seed, u, dot(MINKOWSKI, seed, u))
        for prior in triad_list:
            value = vadd(value, prior, -dot(MINKOWSKI, value, prior))
        value = vscale(value, 1.0 / norm_spacelike(MINKOWSKI, value))
        triad_list.append(value)

    def state(tau: float) -> State:
        if tau < 0.0 or tau > duration:
            raise WorldlineDomainError("proper_time_out_of_range", "inertial tau outside interval")
        return State(tau, vscale(u, tau), u, zero, MINKOWSKI, ZERO_CONNECTION)

    return Worldline("minkowski-inertial", "minkowski-cartesian", "geodesic", "parallel", state, tuple(triad_list), (0.0, duration), {"beta": beta, "gamma": gamma})


def make_rindler(proper_acceleration: float, duration: float = 4.0) -> Worldline:
    if not math.isfinite(proper_acceleration) or proper_acceleration <= 0.0:
        raise WorldlineDomainError("invalid_proper_acceleration", "Rindler acceleration must be finite and positive")
    aa = proper_acceleration

    def state(tau: float) -> State:
        if tau < 0.0 or tau > duration:
            raise WorldlineDomainError("proper_time_out_of_range", "Rindler tau outside interval")
        s = math.sinh(aa * tau)
        c = math.cosh(aa * tau)
        x: Vector = (s / aa, (c - 1.0) / aa, 0.0, 0.0)
        u: Vector = (c, s, 0.0, 0.0)
        acceleration: Vector = (aa * s, aa * c, 0.0, 0.0)
        return State(tau, x, u, acceleration, MINKOWSKI, ZERO_CONNECTION)

    triad: Triad = ((0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0))
    return Worldline("minkowski-rindler", "minkowski-cartesian", "accelerated", "fermi-walker", state, triad, (0.0, duration), {"properAcceleration": aa})


def make_minkowski_circular(speed: float, radius: float) -> Worldline:
    if not (math.isfinite(speed) and 0.0 < speed < 1.0 and math.isfinite(radius) and radius > 0.0):
        raise WorldlineDomainError("invalid_uniform_circular_parameters", "uniform circular path needs 0<v<1 and R>0")
    gamma = 1.0 / math.sqrt(1.0 - speed * speed)
    omega_lab = speed / radius
    period_tau = 2.0 * math.pi / (gamma * omega_lab)

    def state(tau: float) -> State:
        if tau < 0.0 or tau > period_tau:
            raise WorldlineDomainError("proper_time_out_of_range", "circular tau outside interval")
        phase = gamma * omega_lab * tau
        c, s = math.cos(phase), math.sin(phase)
        x: Vector = (gamma * tau, radius * c, radius * s, 0.0)
        u: Vector = (gamma, -gamma * speed * s, gamma * speed * c, 0.0)
        acceleration: Vector = (0.0, -gamma * gamma * speed * speed * c / radius, -gamma * gamma * speed * speed * s / radius, 0.0)
        return State(tau, x, u, acceleration, MINKOWSKI, ZERO_CONNECTION)

    triad: Triad = (
        (0.0, 1.0, 0.0, 0.0),
        (gamma * speed, 0.0, gamma, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    )
    return Worldline(
        "minkowski-uniform-circular", "minkowski-cartesian", "accelerated", "fermi-walker",
        state, triad, (0.0, period_tau),
        {"speed": speed, "radius": radius, "gamma": gamma, "omegaLab": omega_lab, "properPeriod": period_tau},
    )


def make_schwarzschild_radial_freefall(r_start: float = 8.0, r_end: float = 1.5) -> Worldline:
    """Unit-energy radial infall, continued through r=2M in ingoing EF."""
    if not (math.isfinite(r_start) and math.isfinite(r_end) and r_start > 2.0 and 0.0 < r_end < 2.0):
        raise WorldlineDomainError(
            "invalid_radial_freefall_domain",
            "reference freefall must start outside r=2M and end inside but above r=0",
        )
    theta = 0.5 * math.pi
    duration = (2.0 / (3.0 * math.sqrt(2.0))) * (r_start ** 1.5 - r_end ** 1.5)
    s_start = math.sqrt(2.0 / r_start)

    def v_primitive(s: float) -> float:
        return 4.0 * (math.log((1.0 + s) / s) - 1.0 / s + 0.5 / (s * s) - 1.0 / (3.0 * s ** 3))

    primitive_start = v_primitive(s_start)

    def state(tau: float) -> State:
        if tau < -1.0e-12 or tau > duration + 1.0e-12:
            raise WorldlineDomainError("proper_time_out_of_range", "radial-freefall tau outside interval")
        radial_power = r_start ** 1.5 - 1.5 * math.sqrt(2.0) * tau
        if radial_power <= 0.0:
            raise WorldlineDomainError("schwarzschild_curvature_singularity", "radial freefall reached r=0")
        r = radial_power ** (2.0 / 3.0)
        speed = math.sqrt(2.0 / r)
        advanced_time = v_primitive(speed) - primitive_start
        u: Vector = (1.0 / (1.0 + speed), -speed, 0.0, 0.0)
        x: Vector = (advanced_time, r, theta, 0.0)
        g, connection = metric_and_connection("schwarzschild-ingoing-ef", r, theta)
        zero: Vector = (0.0, 0.0, 0.0, 0.0)
        return State(tau, x, u, zero, g, connection)

    initial = state(0.0)
    radial_seed: Vector = (0.0, 1.0, 0.0, 0.0)
    radial = vadd(radial_seed, initial.u, dot(initial.metric, radial_seed, initial.u))
    radial = vscale(radial, 1.0 / norm_spacelike(initial.metric, radial))
    polar: Vector = (0.0, 0.0, 1.0 / r_start, 0.0)
    azimuthal: Vector = (0.0, 0.0, 0.0, 1.0 / r_start)
    return Worldline(
        "schwarzschild-radial-freefall-E1",
        "schwarzschild-ingoing-eddington-finkelstein",
        "geodesic",
        "parallel",
        state,
        (radial, polar, azimuthal),
        (0.0, duration),
        {
            "observerMode": "radial-freefall",
            "specificEnergy": 1.0,
            "rStartM": r_start,
            "rEndM": r_end,
            "crossesHorizon": True,
            "horizonRegularChart": True,
        },
    )


def gram_metrics(state: State, triad: Sequence[Vector]) -> tuple[float, float, float]:
    basis = (state.u, *triad)
    maximum = 0.0
    for i in range(4):
        for j in range(4):
            target = -1.0 if i == 0 and j == 0 else (1.0 if i == j else 0.0)
            maximum = max(maximum, abs(dot(state.metric, basis[i], basis[j]) - target))
    max_u_space = max(abs(dot(state.metric, state.u, axis)) for axis in triad)
    metric_determinant = determinant4(state.metric)
    if metric_determinant >= 0.0:
        raise WorldlineDomainError("invalid_metric_signature", "tetrad orientation requires det(g)<0")
    orientation = math.sqrt(-metric_determinant) * determinant4(basis)
    return maximum, max_u_space, orientation


def transport_rhs(worldline: Worldline, tau: float, triad: Sequence[Vector]) -> Triad:
    state = worldline.state(tau)
    rows: list[Vector] = []
    for axis in triad:
        connection_term = tuple(
            -sum(
                state.connection[mu][alpha][beta] * state.u[alpha] * axis[beta]
                for alpha in range(4) for beta in range(4)
            )
            for mu in range(4)
        )
        if worldline.attitude == "parallel":
            rows.append(connection_term)  # type: ignore[arg-type]
        elif worldline.attitude == "fermi-walker":
            a_dot_axis = dot(state.metric, state.a, axis)
            u_dot_axis = dot(state.metric, state.u, axis)
            rows.append(tuple(connection_term[mu] + state.u[mu] * a_dot_axis - state.a[mu] * u_dot_axis for mu in range(4)))  # type: ignore[arg-type]
        else:
            raise WorldlineDomainError("unsupported_attitude", f"unsupported transport: {worldline.attitude}")
    return tuple(rows)  # type: ignore[return-value]


def triad_add(a: Sequence[Vector], b: Sequence[Vector], scale: float) -> Triad:
    return tuple(vadd(a[i], b[i], scale) for i in range(3))  # type: ignore[return-value]


def integrate_transport(worldline: Worldline, steps: int) -> dict[str, Any]:
    if steps <= 0:
        raise WorldlineDomainError("invalid_transport_steps", "transport step count must be positive")
    start, end = worldline.interval
    h = (end - start) / steps
    triad: Triad = worldline.initial_triad
    initial_gram, initial_u_space, initial_orientation = gram_metrics(worldline.state(start), triad)
    maximum_gram = initial_gram
    maximum_u_space = initial_u_space
    maximum_orientation_drift = 0.0
    orientation_sign_preserved = initial_orientation != 0.0
    for step in range(steps):
        tau = start + step * h
        tau_half = tau + 0.5 * h
        tau_end = end if step + 1 == steps else tau + h
        k1 = transport_rhs(worldline, tau, triad)
        k2 = transport_rhs(worldline, tau_half, triad_add(triad, k1, 0.5 * h))
        k3 = transport_rhs(worldline, tau_half, triad_add(triad, k2, 0.5 * h))
        k4 = transport_rhs(worldline, tau_end, triad_add(triad, k3, h))
        triad = tuple(
            tuple(
                triad[i][mu] + h * (k1[i][mu] + 2.0 * k2[i][mu] + 2.0 * k3[i][mu] + k4[i][mu]) / 6.0
                for mu in range(4)
            )
            for i in range(3)
        )  # type: ignore[assignment]
        gram, u_space, orientation = gram_metrics(worldline.state(tau_end), triad)
        maximum_gram = max(maximum_gram, gram)
        maximum_u_space = max(maximum_u_space, u_space)
        maximum_orientation_drift = max(maximum_orientation_drift, abs(orientation - initial_orientation))
        orientation_sign_preserved = orientation_sign_preserved and orientation * initial_orientation > 0.0
    return {
        "steps": steps,
        "stepProperTimeM": h,
        "triad": triad,
        "maxGramAbs": maximum_gram,
        "maxUDotSpatialAbs": maximum_u_space,
        "initialOrientation": initial_orientation,
        "maxOrientationDriftAbs": maximum_orientation_drift,
        "orientationSignPreserved": orientation_sign_preserved,
        "reorthonormalizationApplied": False,
    }


def angle_difference(a: float, b: float) -> float:
    return math.atan2(math.sin(a - b), math.cos(a - b))


def transport_refinement(worldline: Worldline, levels: tuple[int, int, int] = (256, 512, 1024)) -> dict[str, Any]:
    runs = [integrate_transport(worldline, n) for n in levels]
    delta_coarse = max_vector_delta(runs[0]["triad"], runs[1]["triad"])
    delta_fine = max_vector_delta(runs[1]["triad"], runs[2]["triad"])
    ratio = delta_coarse / max(delta_fine, 1.0e-300)
    return {
        "levels": list(levels),
        "coarseToMediumMaxComponentDelta": delta_coarse,
        "mediumToFineMaxComponentDelta": delta_fine,
        "observedRefinementRatio": ratio,
        "runs": runs,
    }


def worldline_invariants(worldline: Worldline, samples: int = 65) -> dict[str, Any]:
    start, end = worldline.interval
    max_norm = 0.0
    max_u_dot_a = 0.0
    max_acceleration = 0.0
    min_ut = math.inf
    coordinate_times: list[float] = []
    energies: list[float] = []
    angular_momenta: list[float] = []
    for i in range(samples):
        tau = start + (end - start) * i / (samples - 1)
        state = worldline.state(tau)
        max_norm = max(max_norm, abs(dot(state.metric, state.u, state.u) + 1.0))
        max_u_dot_a = max(max_u_dot_a, abs(dot(state.metric, state.u, state.a)))
        aa = dot(state.metric, state.a, state.a)
        if aa < -1.0e-13:
            raise WorldlineDomainError("timelike_acceleration", f"a.a={aa} is negative")
        max_acceleration = max(max_acceleration, math.sqrt(max(aa, 0.0)))
        min_ut = min(min_ut, state.u[0])
        coordinate_times.append(state.x[0])
        covariant_u = mat_vec(state.metric, state.u)
        energies.append(-covariant_u[0])
        angular_momenta.append(covariant_u[3])
    monotonic_t = all(coordinate_times[i + 1] > coordinate_times[i] for i in range(samples - 1))
    max_tangent_error = 0.0
    max_acceleration_error = 0.0
    derivative_h = (end - start) * 1.0e-5
    for i in range(1, 32):
        tau = start + (end - start) * i / 32.0
        minus = worldline.state(tau - derivative_h)
        center = worldline.state(tau)
        plus = worldline.state(tau + derivative_h)
        numerical_u = tuple((plus.x[mu] - minus.x[mu]) / (2.0 * derivative_h) for mu in range(4))
        numerical_du = tuple((plus.u[mu] - minus.u[mu]) / (2.0 * derivative_h) for mu in range(4))
        covariant_du = tuple(
            numerical_du[mu]
            + sum(
                center.connection[mu][alpha][beta] * center.u[alpha] * center.u[beta]
                for alpha in range(4) for beta in range(4)
            )
            for mu in range(4)
        )
        max_tangent_error = max(max_tangent_error, max(abs(numerical_u[mu] - center.u[mu]) for mu in range(4)))
        max_acceleration_error = max(max_acceleration_error, max(abs(covariant_du[mu] - center.a[mu]) for mu in range(4)))
    energy_drift = max(abs(value - energies[0]) for value in energies)
    angular_momentum_drift = max(abs(value - angular_momenta[0]) for value in angular_momenta)
    zamo_lz_abs = max(abs(value) for value in angular_momenta) if worldline.metadata.get("observerMode") == "zamo" else None
    return {
        "name": worldline.name,
        "chart": worldline.chart,
        "dynamics": worldline.dynamics,
        "attitude": worldline.attitude,
        "properTimeInterval": list(worldline.interval),
        "sampleCount": samples,
        "maxUNormalizationAbs": max_norm,
        "maxUDotAAbs": max_u_dot_a,
        "maxProperAcceleration": max_acceleration,
        "minimumUTime": min_ut,
        "coordinateTimeStrictlyIncreasing": monotonic_t,
        "maxDxDtauMinusUAbs": max_tangent_error,
        "maxCovariantDuDtauMinusAAbs": max_acceleration_error,
        "specificEnergyMinusUtCovariant": energies[0],
        "specificAngularMomentumUPhiCovariant": angular_momenta[0],
        "maxStationarySpecificEnergyDrift": energy_drift,
        "maxStationarySpecificAngularMomentumDrift": angular_momentum_drift,
        "maxZamoCovariantAngularMomentumAbs": zamo_lz_abs,
        "metadata": worldline.metadata,
    }


def rindler_exact_check(worldline: Worldline) -> dict[str, Any]:
    aa = float(worldline.metadata["properAcceleration"])
    residual = 0.0
    invariant_error = 0.0
    for i in range(33):
        tau = worldline.interval[1] * i / 32.0
        state = worldline.state(tau)
        axis: Vector = (math.sinh(aa * tau), math.cosh(aa * tau), 0.0, 0.0)
        derivative: Vector = (aa * math.cosh(aa * tau), aa * math.sinh(aa * tau), 0.0, 0.0)
        rhs = transport_rhs(worldline, tau, (axis, (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0)))[0]
        residual = max(residual, max(abs(derivative[mu] - rhs[mu]) for mu in range(4)))
        invariant_error = max(invariant_error, abs(dot(MINKOWSKI, state.a, state.a) - aa * aa))
    return {"maxExactFermiWalkerResidualAbs": residual, "maxProperAccelerationSquaredAbsError": invariant_error}


def thomas_check(worldline: Worldline, transport: dict[str, Any]) -> dict[str, Any]:
    state = worldline.state(worldline.interval[1])
    gamma = float(worldline.metadata["gamma"])
    speed = float(worldline.metadata["speed"])
    natural_radial: Vector = (0.0, 1.0, 0.0, 0.0)
    natural_tangent: Vector = (gamma * speed, 0.0, gamma, 0.0)
    transported_radial: Vector = transport["runs"][-1]["triad"][0]
    cosine = dot(state.metric, transported_radial, natural_radial)
    sine = dot(state.metric, transported_radial, natural_tangent)
    measured = math.atan2(sine, cosine)
    expected = -2.0 * math.pi * (gamma - 1.0)
    return {
        "measuredThomasAngleRad": measured,
        "analyticThomasAngleRad": expected,
        "angleAbsErrorRad": abs(angle_difference(measured, expected)),
        "convention": "negative for counter-clockwise orbital velocity in the chosen lab x-y axes",
    }


def de_sitter_check(worldline: Worldline, transport: dict[str, Any]) -> dict[str, Any]:
    radius = float(worldline.metadata["radiusM"])
    direction = int(worldline.metadata["directionSignPhi"])
    state = worldline.state(worldline.interval[1])
    natural_radial = worldline.initial_triad[0]
    natural_tangent = worldline.initial_triad[2]
    transported_radial: Vector = transport["runs"][-1]["triad"][0]
    cosine = dot(state.metric, transported_radial, natural_radial)
    sine = dot(state.metric, transported_radial, natural_tangent)
    measured = math.atan2(sine, cosine)
    expected = direction * 2.0 * math.pi * (1.0 - math.sqrt(1.0 - 3.0 / radius))
    return {
        "measuredCoordinateLockedMinusParallelAngleRad": measured,
        "analyticDeSitterAngleRad": expected,
        "angleAbsErrorRad": abs(angle_difference(measured, expected)),
        "formula": "s*2*pi*(1-sqrt(1-3M/r))",
        "claim": "exact Schwarzschild circular-geodesic holonomy; not a Kerr Lense-Thirring split",
    }


def midpoint_events(
    worldline: Worldline,
    tau_open: float,
    tau_close: float,
    samples: int,
    *,
    row: int | None = None,
    row_delay: float = 0.0,
) -> list[dict[str, Any]]:
    if samples <= 0:
        raise WorldlineDomainError("invalid_shutter_sample_count", "shutter samples must be positive")
    if tau_close < tau_open:
        raise WorldlineDomainError("negative_shutter_duration", "tau_close must not precede tau_open")
    if row is not None and (row < 0 or not math.isfinite(row_delay) or row_delay < 0.0):
        raise WorldlineDomainError("invalid_rolling_shutter_schedule", "row and row delay must be nonnegative")
    row_offset = 0.0 if row is None else row * row_delay
    if tau_close == tau_open:
        state = worldline.state(tau_open + row_offset)
        return [{"tau": state.tau, "weightProperTime": 1.0, "coordinateTime": state.x[0], "instantaneous": True}]
    width = (tau_close - tau_open) / samples
    events = []
    for sample in range(samples):
        tau = tau_open + row_offset + (sample + 0.5) * width
        state = worldline.state(tau)
        events.append({"tau": tau, "weightProperTime": width, "coordinateTime": state.x[0], "instantaneous": False})
    return events


def weighted_average(events: Sequence[dict[str, Any]], signal: Callable[[float], float]) -> float:
    denominator = sum(float(event["weightProperTime"]) for event in events)
    if not math.isfinite(denominator) or denominator <= 0.0:
        raise WorldlineDomainError("nonpositive_shutter_weight", "shutter quadrature weight must be positive")
    return sum(signal(float(event["tau"])) * float(event["weightProperTime"]) for event in events) / denominator


def shutter_checks(worldline: Worldline) -> dict[str, Any]:
    tau_open, tau_close = 0.35, 4.35
    ut = worldline.state(tau_open).u[0]
    kappa = 0.31

    def signal(tau: float) -> float:
        coordinate_t = ut * tau
        return 2.0 + 0.3 * math.cos(kappa * coordinate_t) + 0.2 * math.sin(2.0 * kappa * coordinate_t)

    aa = kappa * ut
    bb = 2.0 * kappa * ut
    exact_integral = (
        2.0 * (tau_close - tau_open)
        + 0.3 * (math.sin(aa * tau_close) - math.sin(aa * tau_open)) / aa
        + 0.2 * (-math.cos(bb * tau_close) + math.cos(bb * tau_open)) / bb
    )
    exact_average = exact_integral / (tau_close - tau_open)
    levels = (256, 512, 1024)
    estimates = [weighted_average(midpoint_events(worldline, tau_open, tau_close, n), signal) for n in levels]
    coarse_delta = abs(estimates[0] - estimates[1])
    fine_delta = abs(estimates[1] - estimates[2])
    ratio = coarse_delta / max(fine_delta, 1.0e-300)

    tau_instant = 1.25
    instant_event = midpoint_events(worldline, tau_instant, tau_instant, 8)
    instant_value = weighted_average(instant_event, signal)

    rolling_rows = [midpoint_events(worldline, 0.25, 0.75, 4, row=row, row_delay=0.05) for row in range(3)]
    rolling_first_times = [row[0]["tau"] for row in rolling_rows]
    expected_rolling_spacing_error = max(
        abs((rolling_first_times[i + 1] - rolling_first_times[i]) - 0.05) for i in range(2)
    )

    circular = make_minkowski_circular(0.45, 3.0)
    photon_k: Vector = (1.0, 1.0, 0.0, 0.0)
    doppler_relative = 0.0
    for event in midpoint_events(circular, 0.0, min(3.0, circular.interval[1]), 25):
        tau = float(event["tau"])
        state = circular.state(tau)
        contracted = -dot(MINKOWSKI, photon_k, state.u)
        phase = circular.metadata["gamma"] * circular.metadata["omegaLab"] * tau
        analytic = circular.metadata["gamma"] * (1.0 + circular.metadata["speed"] * math.sin(phase))
        doppler_relative = max(doppler_relative, abs(contracted - analytic) / analytic)

    return {
        "shutterType": "global plus explicitly row-offset rolling schedule",
        "timeVariable": "observer proper time tau",
        "sourceTiming": "analytic fast-light scalar fixture; no production source evolution",
        "levels": list(levels),
        "midpointAverages": estimates,
        "analyticAverage": exact_average,
        "finestAverageAbsError": abs(estimates[-1] - exact_average),
        "observedRefinementRatio": ratio,
        "zeroDurationMatchesInstantaneousAbs": abs(instant_value - signal(tau_instant)),
        "zeroDurationEventCount": len(instant_event),
        "coordinateTimePerProperTime": ut,
        "rollingRowDelayProperTimeM": 0.05,
        "rollingFirstSampleTimes": rolling_first_times,
        "rollingSpacingMaxAbsError": expected_rolling_spacing_error,
        "movingObserverDopplerMaxRelative": doppler_relative,
        "sensorElectronAccumulationTested": False,
        "productionRayRetracePerSampleTested": False,
    }


def validate_sampled_worldline(
    samples: Sequence[State], norm_tolerance: float, tangent_tolerance: float = 1.0e-10
) -> None:
    if len(samples) < 2:
        raise WorldlineDomainError("insufficient_worldline_samples", "sampled worldline needs at least two states")
    for i, sample in enumerate(samples):
        if not math.isfinite(sample.tau) or any(not math.isfinite(value) for value in (*sample.x, *sample.u, *sample.a)):
            raise WorldlineDomainError("nonfinite_worldline_sample", f"sample {i} is nonfinite")
        if sample.u[0] <= 0.0:
            raise WorldlineDomainError("nonfuture_worldline_sample", f"sample {i} is not future directed")
        residual = abs(dot(sample.metric, sample.u, sample.u) + 1.0)
        if residual > norm_tolerance:
            raise WorldlineDomainError("worldline_sample_not_timelike_normalized", f"sample {i} residual {residual}")
        if i and sample.tau <= samples[i - 1].tau:
            raise WorldlineDomainError("worldline_proper_time_not_increasing", "sample tau values must strictly increase")
    # This Stage-0 sampled fixture uses piecewise-linear x with trapezoidal u.
    # A production sampled format may use a higher-order interpolant, but it
    # must publish and gate the corresponding dx/dtau interpolation residual.
    for i in range(len(samples) - 1):
        delta_tau = samples[i + 1].tau - samples[i].tau
        secant = tuple((samples[i + 1].x[mu] - samples[i].x[mu]) / delta_tau for mu in range(4))
        mean_u = tuple(0.5 * (samples[i].u[mu] + samples[i + 1].u[mu]) for mu in range(4))
        mismatch = max(abs(secant[mu] - mean_u[mu]) for mu in range(4))
        if mismatch > tangent_tolerance:
            raise WorldlineDomainError(
                "worldline_sample_tangent_mismatch",
                f"interval {i} dx/dtau mismatch {mismatch} exceeds {tangent_tolerance}",
            )


def validate_attitude_policy(worldline: Worldline, requested: str) -> None:
    if requested == "parallel" and worldline.dynamics != "geodesic":
        raise WorldlineDomainError(
            "parallel_attitude_requires_geodesic",
            "parallel is an attitude alias only when a^mu=0; accelerated paths require Fermi-Walker or declared active rotation",
        )
    if requested not in ("parallel", "fermi-walker"):
        raise WorldlineDomainError("unsupported_attitude", f"unsupported scalar-reference attitude: {requested}")


def expected_rejection(code: str, function: Callable[[], Any]) -> dict[str, Any]:
    try:
        function()
    except WorldlineDomainError as exc:
        return {"expectedCode": code, "actualCode": exc.code, "passed": exc.code == code, "message": str(exc)}
    return {"expectedCode": code, "actualCode": None, "passed": False, "message": "request was incorrectly accepted"}


def invalid_domain_checks(valid_worldline: Worldline, accelerated_worldline: Worldline) -> list[dict[str, Any]]:
    valid_samples = [valid_worldline.state(value) for value in (0.0, 0.5, 1.0)]
    bad_norm = list(valid_samples)
    sample = bad_norm[1]
    bad_norm[1] = State(sample.tau, sample.x, vscale(sample.u, 1.01), sample.a, sample.metric, sample.connection)
    nonmonotonic = [valid_samples[0], valid_samples[2], valid_samples[1]]
    position_jump = list(valid_samples)
    sample = position_jump[1]
    position_jump[1] = State(sample.tau, vadd(sample.x, (0.0, 0.01, 0.0, 0.0)), sample.u, sample.a, sample.metric, sample.connection)
    return [
        expected_rejection("invalid_spin", lambda: metric_and_connection("kerr", 5.0, 1.0, spin=1.0)),
        expected_rejection("outside_kerr_bl_exterior", lambda: metric_and_connection("kerr", 1.4, 1.0, spin=0.9)),
        expected_rejection("bl_axis_requires_regular_chart", lambda: metric_and_connection("kerr", 8.0, 0.0, spin=0.5)),
        expected_rejection("static_inside_stationary_limit", lambda: make_static("kerr", spin=0.9, r=1.8, theta=0.5 * math.pi)),
        expected_rejection("superluminal_local_velocity", lambda: make_minkowski_inertial((1.0, 0.0, 0.0))),
        expected_rejection("negative_shutter_duration", lambda: midpoint_events(valid_worldline, 1.0, 0.0, 4)),
        expected_rejection("invalid_shutter_sample_count", lambda: midpoint_events(valid_worldline, 0.0, 1.0, 0)),
        expected_rejection("worldline_sample_not_timelike_normalized", lambda: validate_sampled_worldline(bad_norm, TOLERANCES["sampled_worldline_norm_abs"])),
        expected_rejection("worldline_proper_time_not_increasing", lambda: validate_sampled_worldline(nonmonotonic, TOLERANCES["sampled_worldline_norm_abs"])),
        expected_rejection("worldline_sample_tangent_mismatch", lambda: validate_sampled_worldline(position_jump, TOLERANCES["sampled_worldline_norm_abs"])),
        expected_rejection("parallel_attitude_requires_geodesic", lambda: validate_attitude_policy(accelerated_worldline, "parallel")),
    ]


def main() -> None:
    args = parse_args()
    report_path = args.report or args.out_dir / REPORT_NAME
    report_path.parent.mkdir(parents=True, exist_ok=True)

    inertial = make_minkowski_inertial((0.35, -0.2, 0.1))
    rindler = make_rindler(0.17)
    circular_flat = make_minkowski_circular(0.6, 3.0)
    schwarzschild_static = make_static("schwarzschild", spin=0.0, r=8.0, theta=0.5 * math.pi)
    schwarzschild_orbit = make_circular_geodesic("schwarzschild", spin=0.0, r=10.0, direction=1)
    schwarzschild_freefall = make_schwarzschild_radial_freefall()

    kerr_worldlines: list[Worldline] = []
    for spin in (-0.9, 0.0, 0.9):
        kerr_worldlines.append(make_static("kerr", spin=spin, r=6.0, theta=1.1))
        kerr_worldlines.append(make_zamo(spin=spin, r=6.0, theta=1.1))
        for direction in (-1, 1):
            kerr_worldlines.append(make_circular_geodesic("kerr", spin=spin, r=12.0, direction=direction))

    all_worldlines = [
        inertial, rindler, circular_flat, schwarzschild_static,
        schwarzschild_orbit, schwarzschild_freefall, *kerr_worldlines,
    ]
    invariants = [worldline_invariants(worldline) for worldline in all_worldlines]

    transported_worldlines = [
        rindler, circular_flat, schwarzschild_static, schwarzschild_orbit,
        schwarzschild_freefall, *kerr_worldlines,
    ]
    transports = {worldline.name: transport_refinement(worldline) for worldline in transported_worldlines}
    rindler_exact = rindler_exact_check(rindler)
    thomas = thomas_check(circular_flat, transports[circular_flat.name])
    de_sitter = de_sitter_check(schwarzschild_orbit, transports[schwarzschild_orbit.name])
    shutter = shutter_checks(schwarzschild_orbit)
    invalid = invalid_domain_checks(inertial, rindler)

    metric_a0_max = 0.0
    connection_a0_max = 0.0
    for r in (2.2, 4.0, 10.0, 30.0):
        for theta in (0.2, 0.8, 0.5 * math.pi, math.pi - 0.2):
            gs, cs = metric_and_connection("schwarzschild", r, theta)
            gk, ck = metric_and_connection("kerr", r, theta, spin=0.0)
            metric_a0_max = max(metric_a0_max, max(abs(gs[i][j] - gk[i][j]) for i in range(4) for j in range(4)))
            connection_a0_max = max(
                connection_a0_max,
                max(abs(cs[mu][alpha][beta] - ck[mu][alpha][beta]) for mu in range(4) for alpha in range(4) for beta in range(4)),
            )

    max_u_norm = max(row["maxUNormalizationAbs"] for row in invariants)
    max_u_dot_a = max(row["maxUDotAAbs"] for row in invariants)
    max_tangent_error = max(row["maxDxDtauMinusUAbs"] for row in invariants)
    max_acceleration_definition_error = max(row["maxCovariantDuDtauMinusAAbs"] for row in invariants)
    geodesic_acceleration = max(row["maxProperAcceleration"] for row in invariants if row["dynamics"] == "geodesic")
    max_all_levels_gram = max(run["maxGramAbs"] for value in transports.values() for run in value["runs"])
    max_all_levels_u_space = max(run["maxUDotSpatialAbs"] for value in transports.values() for run in value["runs"])
    max_gram = max(value["runs"][-1]["maxGramAbs"] for value in transports.values())
    max_u_space = max(value["runs"][-1]["maxUDotSpatialAbs"] for value in transports.values())
    max_orientation_drift = max(value["runs"][-1]["maxOrientationDriftAbs"] for value in transports.values())
    every_orientation_sign_preserved = all(
        run["orientationSignPreserved"] for value in transports.values() for run in value["runs"]
    )
    max_transport_delta = max(value["mediumToFineMaxComponentDelta"] for value in transports.values())
    active_transport_ratios = [
        value["observedRefinementRatio"]
        for value in transports.values()
        if value["mediumToFineMaxComponentDelta"] > 1.0e-14
    ]
    min_transport_ratio = min(active_transport_ratios)
    every_transport_refines = all(
        value["mediumToFineMaxComponentDelta"] <= 1.0e-14
        or value["observedRefinementRatio"] >= TOLERANCES["transport_refinement_min_ratio"]
        for value in transports.values()
    )
    max_circular_root = max(
        float(row["metadata"].get("radialRootScaledResidual", 0.0))
        for row in invariants if row["metadata"].get("observerMode") == "circular-geodesic"
    )
    max_zamo_lz = max(
        float(row["maxZamoCovariantAngularMomentumAbs"])
        for row in invariants if row["maxZamoCovariantAngularMomentumAbs"] is not None
    )
    stationary_rows = [row for row in invariants if row["chart"].endswith("boyer-lindquist")]
    max_stationary_energy_drift = max(row["maxStationarySpecificEnergyDrift"] for row in stationary_rows)
    max_stationary_lz_drift = max(row["maxStationarySpecificAngularMomentumDrift"] for row in stationary_rows)
    max_kerr_omega_relative = 0.0
    for spin in (-0.9, 0.0, 0.9):
        for direction in (-1, 1):
            measured, _ = circular_geodesic_omega("kerr", 12.0, spin=spin, direction=direction)
            expected = direction / (12.0 ** 1.5 + direction * spin)
            max_kerr_omega_relative = max(max_kerr_omega_relative, abs(measured - expected) / abs(expected))
    static_state = schwarzschild_static.state(0.0)
    expected_static_acceleration = 1.0 / (8.0 * 8.0 * math.sqrt(1.0 - 2.0 / 8.0))
    measured_static_acceleration = math.sqrt(dot(static_state.metric, static_state.a, static_state.a))
    schwarzschild_static_acceleration_relative = abs(measured_static_acceleration - expected_static_acceleration) / expected_static_acceleration
    freefall_samples = [
        schwarzschild_freefall.state(schwarzschild_freefall.interval[1] * i / 64.0)
        for i in range(65)
    ]
    freefall_energy_error = max(
        abs(-mat_vec(state.metric, state.u)[0] - 1.0) for state in freefall_samples
    )
    freefall_min_radius = min(state.x[1] for state in freefall_samples)
    freefall_max_radius = max(state.x[1] for state in freefall_samples)

    checks = {
        "proper_time_worldlines_timelike": max_u_norm <= TOLERANCES["u_normalization_abs"],
        "acceleration_is_rest_space_vector": max_u_dot_a <= TOLERANCES["u_dot_a_abs"],
        "worldlines_are_parameterized_by_proper_time": max_tangent_error <= TOLERANCES["worldline_tangent_abs"],
        "declared_acceleration_is_covariant_du_dtau": max_acceleration_definition_error <= TOLERANCES["worldline_acceleration_abs"],
        "declared_geodesics_have_zero_covariant_acceleration": geodesic_acceleration <= TOLERANCES["geodesic_acceleration_abs"],
        "attitude_policy_matches_worldline_dynamics": all(
            (row["dynamics"] == "geodesic" and row["attitude"] == "parallel")
            or (row["dynamics"] == "accelerated" and row["attitude"] == "fermi-walker")
            for row in invariants
        ),
        "all_coordinate_times_future_and_monotonic": all(row["minimumUTime"] > 0.0 and row["coordinateTimeStrictlyIncreasing"] for row in invariants),
        "kerr_signed_circular_roots_satisfy_radial_geodesic_equation": max_circular_root <= TOLERANCES["kerr_circular_root_scaled"],
        "kerr_signed_circular_roots_match_exact_omega": max_kerr_omega_relative <= TOLERANCES["kerr_circular_root_scaled"],
        "zamo_has_zero_covariant_angular_momentum": max_zamo_lz <= TOLERANCES["u_normalization_abs"],
        "stationary_killing_integrals_do_not_drift": max(max_stationary_energy_drift, max_stationary_lz_drift) <= TOLERANCES["u_normalization_abs"],
        "schwarzschild_static_acceleration_matches_exact": schwarzschild_static_acceleration_relative <= TOLERANCES["accelerated_invariant_relative"],
        "schwarzschild_radial_freefall_crosses_horizon_regularly": freefall_max_radius > 2.0 and freefall_min_radius < 2.0,
        "schwarzschild_radial_freefall_conserves_unit_energy": freefall_energy_error <= TOLERANCES["u_normalization_abs"],
        "schwarzschild_equals_kerr_a0_metric": metric_a0_max <= TOLERANCES["schwarzschild_kerr_a0_metric_abs"],
        "schwarzschild_equals_kerr_a0_connection": connection_a0_max <= TOLERANCES["schwarzschild_kerr_a0_connection_abs"],
        "transport_preserves_metric_gram_without_reorthonormalization": max_gram <= TOLERANCES["transport_gram_abs"],
        "transport_preserves_u_orthogonality": max_u_space <= TOLERANCES["transport_u_orthogonality_abs"],
        "transport_preserves_tetrad_orientation": max_orientation_drift <= TOLERANCES["transport_orientation_abs"] and every_orientation_sign_preserved,
        "transport_rk4_refines": max_transport_delta <= TOLERANCES["transport_refinement_final_abs"] and every_transport_refines,
        "rindler_exact_fermi_walker": rindler_exact["maxExactFermiWalkerResidualAbs"] <= TOLERANCES["u_normalization_abs"],
        "rindler_proper_acceleration_invariant": rindler_exact["maxProperAccelerationSquaredAbsError"] <= TOLERANCES["accelerated_invariant_relative"],
        "thomas_precession_exact": thomas["angleAbsErrorRad"] <= TOLERANCES["thomas_angle_abs_rad"],
        "schwarzschild_de_sitter_precession_exact": de_sitter["angleAbsErrorRad"] <= TOLERANCES["de_sitter_angle_abs_rad"],
        "proper_time_shutter_quadrature_refines": shutter["finestAverageAbsError"] <= TOLERANCES["shutter_average_abs"] and shutter["observedRefinementRatio"] >= TOLERANCES["shutter_refinement_min_ratio"],
        "zero_duration_shutter_is_instantaneous": shutter["zeroDurationMatchesInstantaneousAbs"] <= TOLERANCES["shutter_event_abs"],
        "rolling_shutter_row_schedule_uses_proper_time": shutter["rollingSpacingMaxAbsError"] <= TOLERANCES["shutter_event_abs"],
        "moving_observer_frequency_is_recomputed_per_event": shutter["movingObserverDopplerMaxRelative"] <= TOLERANCES["shutter_event_abs"],
        "invalid_domains_fail_closed": all(row["passed"] for row in invalid),
    }

    report = {
        "schemaVersion": "observer_worldline_reference_v1",
        "ticket": "OBS-WORLDLINE-REF-1",
        "generatedAtUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "passed": all(checks.values()),
        "referenceClass": "internal-binary64-scalar-reference",
        "runtime": {"python": platform.python_version(), "implementation": platform.python_implementation()},
        "conventions": {
            "units": "G=c=M_BH=1; shutter tau is observer proper time",
            "signature": "(-,+,+,+)",
            "coordinates": ["t", "r", "theta", "phi"],
            "kerrChart": "Boyer-Lindquist exterior only",
            "freefallCoordinates": ["v_ingoing", "r", "theta", "phi"],
            "futureDirection": "u^t > 0",
            "attitude": "parallel for geodesics; Fermi-Walker for accelerated observers",
            "coordinateLockedVsInertial": "reported as a relative holonomy, never applied as screen rotation",
        },
        "tolerances": TOLERANCES,
        "checks": checks,
        "metrics": {
            "maxUNormalizationAbs": max_u_norm,
            "maxUDotAAbs": max_u_dot_a,
            "maxDxDtauMinusUAbs": max_tangent_error,
            "maxCovariantDuDtauMinusAAbs": max_acceleration_definition_error,
            "maxDeclaredGeodesicProperAcceleration": geodesic_acceleration,
            "maxSignedCircularRootScaledResidual": max_circular_root,
            "maxKerrCircularExactOmegaRelative": max_kerr_omega_relative,
            "maxZamoCovariantAngularMomentumAbs": max_zamo_lz,
            "maxStationarySpecificEnergyDrift": max_stationary_energy_drift,
            "maxStationarySpecificAngularMomentumDrift": max_stationary_lz_drift,
            "schwarzschildStaticAccelerationRelativeError": schwarzschild_static_acceleration_relative,
            "schwarzschildFreefallUnitEnergyMaxAbsError": freefall_energy_error,
            "schwarzschildFreefallRadiusRangeM": [freefall_min_radius, freefall_max_radius],
            "maxSchwarzschildVsKerrA0MetricAbs": metric_a0_max,
            "maxSchwarzschildVsKerrA0ConnectionAbs": connection_a0_max,
            "maxTransportGramAbs": max_gram,
            "maxTransportUDotSpatialAbs": max_u_space,
            "maxTransportOrientationDriftAbs": max_orientation_drift,
            "maxTransportAllLevelsGramAbs": max_all_levels_gram,
            "maxTransportAllLevelsUDotSpatialAbs": max_all_levels_u_space,
            "maxTransportMediumToFineComponentDelta": max_transport_delta,
            "minTransportRefinementRatio": min_transport_ratio,
        },
        "worldlines": invariants,
        "transport": transports,
        "analyticTransport": {"rindler": rindler_exact, "thomas": thomas, "schwarzschildDeSitter": de_sitter},
        "shutter": shutter,
        "invalidDomainCases": invalid,
        "lenseThirringClaim": {
            "tested": False,
            "reason": "Kerr parallel transport and signed prograde/retrograde convergence are tested, but no gauge-dependent weak-field split is promoted as an exact standalone Lense-Thirring measurement.",
            "requiredNext": "Compare the same transported Kerr worldline against two pinned external implementations before naming a Lense-Thirring observable.",
        },
        "claimBoundary": {
            "scalarWorldlineEquationsTested": True,
            "productionSwiftMetalExecuted": False,
            "productionWorldlineBufferExercisedByThisScalarValidator": False,
            "productionWorldlineValidator": "scripts/validate_production_observer_worldline.py",
            "productionRayRetraceExercisedByThisScalarValidator": False,
            "slowLightSourceTimingTested": False,
            "externalCodeExecuted": False,
            "obsWorldlinePromotionAllowed": False,
            "forbiddenClaimFromThisScalarReport": "production moving-camera, shutter-motion, Kerr Lense-Thirring, or external-code agreement",
        },
    }
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    if not args.quiet:
        print(json.dumps({"passed": report["passed"], "checks": checks, "metrics": report["metrics"]}, indent=2, sort_keys=True))
        print(f"report={report_path}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
