#!/usr/bin/env python3
"""Independent binary64 oracle for Cartesian ingoing Kerr--Schild rays.

This validator deliberately shares no project geodesic, metric, Metal, or
Carter-separation implementation.  It starts from the rank-one Cartesian
Kerr--Schild definition with signature ``(-,+,+,+)`` and derives the
Hamiltonian right-hand side directly.  An independent 80-digit Decimal
Hamiltonian plus a seven-point finite difference checks that derivative.

The scope is intentionally narrow: this is a deterministic CPU reference for
KS-GEO-1.  It does not execute production Metal, compare an external GR code,
validate radiative transfer, or promote the renderer.  In particular, no
state is projected back to the null shell and no Carter momentum is
reconstructed during any integration.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from decimal import Decimal, localcontext
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence


DEFAULT_OUT_DIR = Path("/private/tmp/bh_kerr_ks_cartesian_reference")
SCRIPT = Path(__file__).resolve()
MASS = 1.0
SPINS = (0.0, -0.5, 0.5, -0.9, 0.9, -0.998, 0.998)

# Promotion-gate thresholds are declared before any fixture is evaluated.
# They are not inferred or relaxed from the observed run.
THRESHOLDS: dict[str, float] = {
    "implicitRadiusRelative": 3.0e-14,
    "flatNullDirectionAbs": 3.0e-14,
    "metricInverseMaxAbs": 8.0e-14,
    "inverseSymmetryMaxAbs": 0.0,
    "initialNullScaledAbs": 8.0e-14,
    "analyticVsDecimalFDScaledAbs": 3.0e-10,
    "killingPtScaledDrift": 5.0e-14,
    "killingPphiScaledDrift": 2.0e-11,
    "integratedNullScaledDrift": 3.0e-10,
    "dp5MinimumObservedOrder": 4.25,
    "dp5FinePairScaledDifference": 2.0e-8,
    "horizonInitialOutsideMinimum": 1.0e-3,
    "horizonBracketLambdaWidth": 2.0e-12,
    "horizonRootRadiusAbs": 2.0e-11,
    "horizonRootNullScaledAbs": 3.0e-10,
}


Vector4 = tuple[float, float, float, float]
State8 = tuple[float, float, float, float, float, float, float, float]
Matrix4 = tuple[Vector4, Vector4, Vector4, Vector4]


@dataclass(frozen=True)
class Geometry:
    r2: float
    r: float
    factor: float
    l_cov: Vector4
    l_con: Vector4
    grad_r2: tuple[float, float, float]
    grad_factor: tuple[float, float, float]
    grad_n: tuple[tuple[float, float, float], ...]
    metric: Matrix4
    inverse: Matrix4


@dataclass(frozen=True)
class Fixture:
    identifier: str
    spin: float
    region: str
    pt_class: str
    state: State8


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fsum(values: Iterable[float]) -> float:
    return math.fsum(values)


def dot3(a: Sequence[float], b: Sequence[float]) -> float:
    return fsum(a[i] * b[i] for i in range(3))


def norm3(a: Sequence[float]) -> float:
    return math.sqrt(dot3(a, a))


def scale3(scale: float, a: Sequence[float]) -> tuple[float, float, float]:
    return (scale * a[0], scale * a[1], scale * a[2])


def add3(
    a: Sequence[float], b: Sequence[float]
) -> tuple[float, float, float]:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def normalize3(a: Sequence[float]) -> tuple[float, float, float]:
    magnitude = norm3(a)
    if not math.isfinite(magnitude) or magnitude <= 0.0:
        raise ValueError("cannot normalize degenerate vector")
    return scale3(1.0 / magnitude, a)


def cross3(
    a: Sequence[float], b: Sequence[float]
) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def cancellation_safe_r2(x: float, y: float, z: float, a: float) -> float:
    """Return the positive oblate-spheroidal root without b+sqrt loss."""

    rho2 = fsum((x * x, y * y, z * z))
    b = rho2 - a * a
    discriminant = math.hypot(b, 2.0 * a * z)
    if b >= 0.0:
        return 0.5 * (b + discriminant)
    numerator = 2.0 * a * a * z * z
    denominator = discriminant - b
    if numerator == 0.0:
        return 0.0
    return numerator / denominator


def ks_geometry(x: float, y: float, z: float, a: float) -> Geometry:
    """Metric and analytic spatial derivatives for ingoing Cartesian KS."""

    s = cancellation_safe_r2(x, y, z, a)
    if not math.isfinite(s) or s <= 0.0:
        raise ValueError("KS oracle excludes the ring/disk branch r^2 <= 0")
    r = math.sqrt(s)
    rho2 = fsum((x * x, y * y, z * z))
    b = rho2 - a * a
    discriminant = math.hypot(b, 2.0 * a * z)
    if discriminant <= 0.0:
        raise ValueError("degenerate implicit-radius derivative")

    grad_s = (
        2.0 * x * s / discriminant,
        2.0 * y * s / discriminant,
        2.0 * z * (s + a * a) / discriminant,
    )
    grad_r = tuple(component / (2.0 * r) for component in grad_s)

    denominator_xy = s + a * a
    nx_numerator = r * x + a * y
    ny_numerator = r * y - a * x
    n = (
        nx_numerator / denominator_xy,
        ny_numerator / denominator_xy,
        z / r,
    )

    grad_n_rows: list[tuple[float, float, float]] = []
    for axis in range(3):
        dx = 1.0 if axis == 0 else 0.0
        dy = 1.0 if axis == 1 else 0.0
        dz = 1.0 if axis == 2 else 0.0
        d_nx_numerator = grad_r[axis] * x + r * dx + a * dy
        d_ny_numerator = grad_r[axis] * y + r * dy - a * dx
        d_nx = (
            d_nx_numerator * denominator_xy
            - nx_numerator * grad_s[axis]
        ) / (denominator_xy * denominator_xy)
        d_ny = (
            d_ny_numerator * denominator_xy
            - ny_numerator * grad_s[axis]
        ) / (denominator_xy * denominator_xy)
        d_nz = dz / r - z * grad_r[axis] / s
        grad_n_rows.append((d_nx, d_ny, d_nz))

    denominator_h = s * s + a * a * z * z
    factor = 2.0 * MASS * r * s / denominator_h
    grad_factor: list[float] = []
    for axis in range(3):
        dz = 1.0 if axis == 2 else 0.0
        d_denominator_h = 2.0 * s * grad_s[axis] + 2.0 * a * a * z * dz
        derivative = factor * (
            3.0 * grad_r[axis] / r
            - d_denominator_h / denominator_h
        )
        grad_factor.append(derivative)

    l_cov: Vector4 = (1.0, n[0], n[1], n[2])
    l_con: Vector4 = (-1.0, n[0], n[1], n[2])
    eta = (-1.0, 1.0, 1.0, 1.0)
    metric_values = [[0.0 for _ in range(4)] for _ in range(4)]
    inverse_values = [[0.0 for _ in range(4)] for _ in range(4)]
    for mu in range(4):
        for nu in range(mu, 4):
            flat = eta[mu] if mu == nu else 0.0
            metric_component = flat + factor * l_cov[mu] * l_cov[nu]
            inverse_component = flat - factor * l_con[mu] * l_con[nu]
            # A symmetric tensor has one stored value per unordered index
            # pair.  Mirroring that value also makes the symmetry gate a
            # bit-exact storage check rather than a tolerance-based excuse for
            # different floating-point multiplication order.
            metric_values[mu][nu] = metric_component
            metric_values[nu][mu] = metric_component
            inverse_values[mu][nu] = inverse_component
            inverse_values[nu][mu] = inverse_component
    metric_rows = [tuple(row) for row in metric_values]
    inverse_rows = [tuple(row) for row in inverse_values]

    return Geometry(
        r2=s,
        r=r,
        factor=factor,
        l_cov=l_cov,
        l_con=l_con,
        grad_r2=grad_s,
        grad_factor=tuple(grad_factor),  # type: ignore[arg-type]
        grad_n=tuple(grad_n_rows),
        metric=tuple(metric_rows),  # type: ignore[arg-type]
        inverse=tuple(inverse_rows),  # type: ignore[arg-type]
    )


def matvec(matrix: Matrix4, vector: Vector4) -> Vector4:
    return tuple(
        fsum(matrix[row][column] * vector[column] for column in range(4))
        for row in range(4)
    )  # type: ignore[return-value]


def two_hamiltonian(state: State8, a: float) -> float:
    geometry = ks_geometry(state[1], state[2], state[3], a)
    p = state[4:8]
    q = fsum(geometry.l_con[index] * p[index] for index in range(4))
    flat = fsum((-(p[0] * p[0]), p[1] * p[1], p[2] * p[2], p[3] * p[3]))
    return flat - geometry.factor * q * q


def hamiltonian_rhs(state: State8, a: float) -> State8:
    geometry = ks_geometry(state[1], state[2], state[3], a)
    p: Vector4 = state[4:8]
    q = fsum(geometry.l_con[index] * p[index] for index in range(4))
    velocity = matvec(geometry.inverse, p)
    dp_spatial: list[float] = []
    for axis in range(3):
        dq = dot3(geometry.grad_n[axis], p[1:4])
        dp_spatial.append(
            0.5 * geometry.grad_factor[axis] * q * q
            + geometry.factor * q * dq
        )
    return (
        velocity[0],
        velocity[1],
        velocity[2],
        velocity[3],
        0.0,
        dp_spatial[0],
        dp_spatial[1],
        dp_spatial[2],
    )


def decimal_hamiltonian(values: Sequence[Decimal], a: Decimal) -> Decimal:
    """Independent high-precision Hamiltonian evaluation for FD checks."""

    _, x, y, z, pt, px, py, pz = values
    rho2 = x * x + y * y + z * z
    b = rho2 - a * a
    discriminant = (b * b + Decimal(4) * a * a * z * z).sqrt()
    if b >= 0:
        s = (b + discriminant) / Decimal(2)
    else:
        numerator = Decimal(2) * a * a * z * z
        s = numerator / (discriminant - b) if numerator != 0 else Decimal(0)
    r = s.sqrt()
    denominator_xy = s + a * a
    nx = (r * x + a * y) / denominator_xy
    ny = (r * y - a * x) / denominator_xy
    nz = z / r
    factor = Decimal(2) * r * s / (s * s + a * a * z * z)
    q = -pt + nx * px + ny * py + nz * pz
    return (
        -pt * pt + px * px + py * py + pz * pz - factor * q * q
    ) / Decimal(2)


def decimal_fd_rhs(state: State8, a_float: float) -> State8:
    """Seven-point O(h^6) finite difference of the Decimal Hamiltonian."""

    with localcontext() as context:
        context.prec = 80
        values = [Decimal.from_float(component) for component in state]
        a = Decimal.from_float(a_float)
        derivatives: list[Decimal] = []
        coefficients = {
            -3: Decimal(-1),
            -2: Decimal(9),
            -1: Decimal(-45),
            1: Decimal(45),
            2: Decimal(-9),
            3: Decimal(1),
        }
        # The formula above is ordered from negative to positive offsets and
        # returns +f'.  Decimal arithmetic prevents the near-null Hamiltonian
        # cancellation from weakening the derivative reference.
        for index, base in enumerate(values):
            scale = max(Decimal(1), abs(base))
            h = Decimal("0.0002") * scale
            numerator = Decimal(0)
            for offset, coefficient in coefficients.items():
                perturbed = list(values)
                perturbed[index] = base + Decimal(offset) * h
                numerator += coefficient * decimal_hamiltonian(perturbed, a)
            derivatives.append(numerator / (Decimal(60) * h))
        return (
            float(derivatives[4]),
            float(derivatives[5]),
            float(derivatives[6]),
            float(derivatives[7]),
            -float(derivatives[0]),
            -float(derivatives[1]),
            -float(derivatives[2]),
            -float(derivatives[3]),
        )


def spheroidal_to_cartesian(
    r: float, theta: float, phi: float, a: float
) -> tuple[float, float, float]:
    sin_theta = math.sin(theta)
    return (
        (r * math.cos(phi) - a * math.sin(phi)) * sin_theta,
        (r * math.sin(phi) + a * math.cos(phi)) * sin_theta,
        r * math.cos(theta),
    )


def perpendicular_unit(n: Sequence[float], variant: int) -> tuple[float, float, float]:
    seeds = ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    seed = seeds[variant % len(seeds)]
    candidate = cross3(n, seed)
    if norm3(candidate) < 0.2:
        candidate = cross3(n, seeds[(variant + 1) % len(seeds)])
    return normalize3(candidate)


def analytic_null_pt(
    factor: float, n: Sequence[float], spatial_p: Sequence[float], branch: int
) -> float:
    """Solve H=0 analytically for p_T; this is fixture construction only."""

    spatial_norm2 = dot3(spatial_p, spatial_p)
    c = dot3(n, spatial_p)
    discriminant = spatial_norm2 * (1.0 + factor) - factor * c * c
    if discriminant < 0.0:
        raise ValueError("invalid analytic null fixture discriminant")
    return (factor * c + branch * math.sqrt(discriminant)) / (1.0 + factor)


def make_fixtures() -> list[Fixture]:
    fixtures: list[Fixture] = []
    region_specs = (
        ("equator", lambda rp: max(3.2, rp + 0.65), math.pi / 2.0),
        ("near-axis", lambda rp: max(3.8, rp + 0.8), 1.0e-7),
        ("exterior", lambda rp: max(9.0, rp + 7.0), 0.83),
        ("near-horizon", lambda rp: rp * (1.0 + 2.0e-5), 1.17),
    )
    for spin_index, a in enumerate(SPINS):
        r_plus = 1.0 + math.sqrt(1.0 - a * a)
        for region_index, (region, radius_fn, theta) in enumerate(region_specs):
            radius = radius_fn(r_plus)
            phi = 0.31 + 0.17 * region_index + 0.07 * spin_index
            x, y, z = spheroidal_to_cartesian(radius, theta, phi, a)
            geometry = ks_geometry(x, y, z, a)
            n = geometry.l_cov[1:4]
            spatial = perpendicular_unit(n, spin_index + region_index)
            for branch, pt_class in ((1, "positive"), (-1, "negative")):
                pt = analytic_null_pt(geometry.factor, n, spatial, branch)
                if pt_class == "positive" and not pt > 0.0:
                    raise AssertionError("positive analytic p_T root changed sign")
                if pt_class == "negative" and not pt < 0.0:
                    raise AssertionError("negative analytic p_T root changed sign")
                fixtures.append(
                    Fixture(
                        identifier=f"a{a:+.3f}-{region}-pt-{pt_class}",
                        spin=a,
                        region=region,
                        pt_class=pt_class,
                        state=(0.0, x, y, z, pt, *spatial),
                    )
                )

        # A nonzero p_T=0 null covector exists outside the horizon only inside
        # the stationary limit.  Schwarzschild has no such exterior region.
        if a != 0.0:
            radius = 0.5 * (r_plus + 2.0)
            x, y, z = spheroidal_to_cartesian(
                radius, math.pi / 2.0, 0.73 + 0.03 * spin_index, a
            )
            geometry = ks_geometry(x, y, z, a)
            if geometry.factor <= 1.0:
                raise AssertionError("zero-energy fixture is not in the ergoregion")
            n = geometry.l_cov[1:4]
            tangent = perpendicular_unit(n, spin_index)
            cosine = 1.0 / math.sqrt(geometry.factor)
            spatial = add3(
                scale3(cosine, n),
                scale3(math.sqrt(1.0 - cosine * cosine), tangent),
            )
            fixtures.append(
                Fixture(
                    identifier=f"a{a:+.3f}-ergoregion-pt-zero",
                    spin=a,
                    region="ergoregion",
                    pt_class="zero",
                    state=(0.0, x, y, z, 0.0, *spatial),
                )
            )
    return fixtures


def add_state(a: State8, b: State8, scale: float = 1.0) -> State8:
    return tuple(a[i] + scale * b[i] for i in range(8))  # type: ignore[return-value]


def weighted_state(
    base: State8, h: float, terms: Sequence[tuple[float, State8]]
) -> State8:
    return tuple(
        base[index] + h * fsum(weight * term[index] for weight, term in terms)
        for index in range(8)
    )  # type: ignore[return-value]


def dp5_step(state: State8, h: float, a: float) -> State8:
    """One fixed Dormand--Prince fifth-order step (no shell correction)."""

    rhs: Callable[[State8], State8] = lambda value: hamiltonian_rhs(value, a)
    k1 = rhs(state)
    k2 = rhs(weighted_state(state, h, ((1.0 / 5.0, k1),)))
    k3 = rhs(weighted_state(state, h, ((3.0 / 40.0, k1), (9.0 / 40.0, k2))))
    k4 = rhs(
        weighted_state(
            state,
            h,
            ((44.0 / 45.0, k1), (-56.0 / 15.0, k2), (32.0 / 9.0, k3)),
        )
    )
    k5 = rhs(
        weighted_state(
            state,
            h,
            (
                (19372.0 / 6561.0, k1),
                (-25360.0 / 2187.0, k2),
                (64448.0 / 6561.0, k3),
                (-212.0 / 729.0, k4),
            ),
        )
    )
    k6 = rhs(
        weighted_state(
            state,
            h,
            (
                (9017.0 / 3168.0, k1),
                (-355.0 / 33.0, k2),
                (46732.0 / 5247.0, k3),
                (49.0 / 176.0, k4),
                (-5103.0 / 18656.0, k5),
            ),
        )
    )
    return weighted_state(
        state,
        h,
        (
            (35.0 / 384.0, k1),
            (500.0 / 1113.0, k3),
            (125.0 / 192.0, k4),
            (-2187.0 / 6784.0, k5),
            (11.0 / 84.0, k6),
        ),
    )


def integrate_fixed(state: State8, span: float, steps: int, a: float) -> State8:
    result = state
    h = span / steps
    for _ in range(steps):
        result = dp5_step(result, h, a)
    return result


def scaled_state_difference(a: State8, b: State8) -> float:
    return max(abs(a[i] - b[i]) / (1.0 + abs(b[i])) for i in range(8))


def scaled_hamiltonian(state: State8, a: float) -> float:
    p_scale = max(1.0, fsum(component * component for component in state[4:8]))
    return abs(two_hamiltonian(state, a)) / p_scale


def p_phi(state: State8) -> float:
    return state[1] * state[6] - state[2] * state[5]


def implicit_radius_residual(x: float, y: float, z: float, a: float) -> float:
    s = cancellation_safe_r2(x, y, z, a)
    rho2 = fsum((x * x, y * y, z * z))
    residual = s * s - (rho2 - a * a) * s - a * a * z * z
    scale = max(1.0, s * s, abs((rho2 - a * a) * s), a * a * z * z)
    return abs(residual) / scale


def matrix_contract_error(metric: Matrix4, inverse: Matrix4) -> float:
    maximum = 0.0
    for mu in range(4):
        for nu in range(4):
            product = fsum(metric[mu][alpha] * inverse[alpha][nu] for alpha in range(4))
            target = 1.0 if mu == nu else 0.0
            maximum = max(maximum, abs(product - target))
    return maximum


def symmetry_error(matrix: Matrix4) -> float:
    return max(abs(matrix[i][j] - matrix[j][i]) for i in range(4) for j in range(4))


def rhs_scaled_difference(a: State8, b: State8) -> float:
    return max(abs(a[i] - b[i]) / (1.0 + abs(b[i])) for i in range(8))


def evaluate_fixture(fixture: Fixture) -> dict[str, Any]:
    state = fixture.state
    geometry = ks_geometry(state[1], state[2], state[3], fixture.spin)
    analytic = hamiltonian_rhs(state, fixture.spin)
    finite_difference = decimal_fd_rhs(state, fixture.spin)
    evolved = integrate_fixed(state, 0.24, 32, fixture.spin)
    pt_drift = abs(evolved[4] - state[4]) / (1.0 + abs(state[4]))
    initial_pphi = p_phi(state)
    pphi_drift = abs(p_phi(evolved) - initial_pphi) / (1.0 + abs(initial_pphi))
    initial_null = scaled_hamiltonian(state, fixture.spin)
    final_null = scaled_hamiltonian(evolved, fixture.spin)
    return {
        "id": fixture.identifier,
        "spin": fixture.spin,
        "region": fixture.region,
        "pTClass": fixture.pt_class,
        "pT": state[4],
        "radius": geometry.r,
        "factor2HKS": geometry.factor,
        "implicitRadiusRelativeResidual": implicit_radius_residual(
            state[1], state[2], state[3], fixture.spin
        ),
        "flatNullDirectionAbs": abs(
            -geometry.l_cov[0] * geometry.l_cov[0]
            + dot3(geometry.l_cov[1:4], geometry.l_cov[1:4])
        ),
        "metricInverseMaxAbs": matrix_contract_error(geometry.metric, geometry.inverse),
        "inverseSymmetryMaxAbs": symmetry_error(geometry.inverse),
        "initialNullScaledAbs": initial_null,
        "analyticVsDecimalFDScaledAbs": rhs_scaled_difference(
            analytic, finite_difference
        ),
        "killingPtScaledDrift": pt_drift,
        "killingPphiScaledDrift": pphi_drift,
        "integratedNullScaledDrift": abs(final_null - initial_null),
    }


def evaluate_dp5_convergence(fixtures: Sequence[Fixture]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    # One exterior, future-directed (negative p_T) ray per signed spin keeps
    # this convergence family away from both the horizon event and ring.
    for spin in SPINS:
        fixture = next(
            row
            for row in fixtures
            if row.spin == spin and row.region == "exterior" and row.pt_class == "negative"
        )
        coarse = integrate_fixed(fixture.state, 1.6, 4, spin)
        half = integrate_fixed(fixture.state, 1.6, 8, spin)
        quarter = integrate_fixed(fixture.state, 1.6, 16, spin)
        coarse_half = scaled_state_difference(coarse, half)
        half_quarter = scaled_state_difference(half, quarter)
        if coarse_half <= 0.0 or half_quarter <= 0.0:
            order = math.inf
        else:
            order = math.log(coarse_half / half_quarter, 2.0)
        rows.append(
            {
                "id": fixture.identifier,
                "spin": spin,
                "span": 1.6,
                "stepCounts": [4, 8, 16],
                "hVsH2ScaledDifference": coarse_half,
                "h2VsH4ScaledDifference": half_quarter,
                "observedOrder": order,
                "fineNullScaledAbs": scaled_hamiltonian(quarter, spin),
            }
        )
    return rows


def horizon_event_fixture(a: float) -> State8:
    r_plus = 1.0 + math.sqrt(1.0 - a * a)
    radius = r_plus + 0.333
    x, y, z = spheroidal_to_cartesian(radius, math.pi / 2.0, 0.43, a)
    geometry = ks_geometry(x, y, z, a)
    n = geometry.l_cov[1:4]
    tangent = perpendicular_unit(n, 2)
    spatial = normalize3(add3(scale3(-1.0, n), scale3(0.08, tangent)))
    # Use a slightly non-principal future-directed ingoing ray so the event
    # path exercises the analytic force and DP5 stages.  p_T is the exact
    # analytic null root at launch, not a post-step projection.
    pt = analytic_null_pt(geometry.factor, n, spatial, -1)
    return (0.0, x, y, z, pt, spatial[0], spatial[1], spatial[2])


def locate_horizon_event(a: float) -> dict[str, Any]:
    r_plus = 1.0 + math.sqrt(1.0 - a * a)
    state = horizon_event_fixture(a)
    initial_state = state
    initial_value = ks_geometry(state[1], state[2], state[3], a).r - r_plus
    step = 0.071
    lam = 0.0
    bracket: tuple[float, State8, float, State8] | None = None
    for _ in range(80):
        next_state = dp5_step(state, step, a)
        next_value = ks_geometry(next_state[1], next_state[2], next_state[3], a).r - r_plus
        if initial_value > 0.0 and next_value <= 0.0:
            bracket = (lam, state, lam + step, next_state)
            break
        state = next_state
        initial_value = next_value
        lam += step
    if bracket is None:
        return {
            "spin": a,
            "bracketFound": False,
            "initialOutside": ks_geometry(
                initial_state[1], initial_state[2], initial_state[3], a
            ).r - r_plus,
        }

    lambda_lo, state_lo, lambda_hi, state_hi = bracket
    fixed_state_lo = state_lo
    fixed_lambda_lo = lambda_lo
    f_lo = ks_geometry(state_lo[1], state_lo[2], state_lo[3], a).r - r_plus
    f_hi = ks_geometry(state_hi[1], state_hi[2], state_hi[3], a).r - r_plus
    initial_bracket = {
        "lambdaLo": lambda_lo,
        "lambdaHi": lambda_hi,
        "fLo": f_lo,
        "fHi": f_hi,
    }
    # Reintegrate from the fixed left endpoint for every bisection query.
    # This roots the numerical trajectory's actual r-r+ event function; it is
    # not a linear interpolation of radius and does not alter momentum.
    for _ in range(80):
        if lambda_hi - lambda_lo <= THRESHOLDS["horizonBracketLambdaWidth"]:
            break
        lambda_mid = 0.5 * (lambda_lo + lambda_hi)
        state_mid = dp5_step(fixed_state_lo, lambda_mid - fixed_lambda_lo, a)
        f_mid = ks_geometry(state_mid[1], state_mid[2], state_mid[3], a).r - r_plus
        if f_mid > 0.0:
            lambda_lo, state_lo, f_lo = lambda_mid, state_mid, f_mid
        else:
            lambda_hi, state_hi, f_hi = lambda_mid, state_mid, f_mid

    lambda_root = 0.5 * (lambda_lo + lambda_hi)
    root_state = dp5_step(fixed_state_lo, lambda_root - fixed_lambda_lo, a)
    root_radius_residual = abs(
        ks_geometry(root_state[1], root_state[2], root_state[3], a).r - r_plus
    )
    return {
        "spin": a,
        "bracketFound": True,
        "initialOutside": ks_geometry(
            initial_state[1], initial_state[2], initial_state[3], a
        ).r - r_plus,
        "initialNullScaledAbs": scaled_hamiltonian(initial_state, a),
        "initialBracket": initial_bracket,
        "rootLambda": lambda_root,
        "finalBracketLambdaWidth": lambda_hi - lambda_lo,
        "finalBracketFLo": f_lo,
        "finalBracketFHi": f_hi,
        "rootRadiusAbs": root_radius_residual,
        "rootNullScaledAbs": scaled_hamiltonian(root_state, a),
        "rootPtScaledDrift": abs(root_state[4] - initial_state[4])
        / (1.0 + abs(initial_state[4])),
        "rootPphiScaledDrift": abs(p_phi(root_state) - p_phi(initial_state))
        / (1.0 + abs(p_phi(initial_state))),
    }


def maximum(rows: Sequence[dict[str, Any]], key: str) -> float:
    return max(float(row[key]) for row in rows)


def minimum(rows: Sequence[dict[str, Any]], key: str) -> float:
    return min(float(row[key]) for row in rows)


def build_report() -> dict[str, Any]:
    fixtures = make_fixtures()
    fixture_rows = [evaluate_fixture(fixture) for fixture in fixtures]
    convergence_rows = evaluate_dp5_convergence(fixtures)
    event_rows = [locate_horizon_event(spin) for spin in SPINS]

    p_t_classes = sorted({fixture.pt_class for fixture in fixtures})
    regions = sorted({fixture.region for fixture in fixtures})
    observed_spins = sorted({fixture.spin for fixture in fixtures})
    summary = {
        "fixtureCount": len(fixture_rows),
        "spins": observed_spins,
        "regions": regions,
        "pTClasses": p_t_classes,
        "maxImplicitRadiusRelativeResidual": maximum(
            fixture_rows, "implicitRadiusRelativeResidual"
        ),
        "maxFlatNullDirectionAbs": maximum(fixture_rows, "flatNullDirectionAbs"),
        "maxMetricInverseMaxAbs": maximum(fixture_rows, "metricInverseMaxAbs"),
        "maxInverseSymmetryMaxAbs": maximum(
            fixture_rows, "inverseSymmetryMaxAbs"
        ),
        "maxInitialNullScaledAbs": maximum(fixture_rows, "initialNullScaledAbs"),
        "maxAnalyticVsDecimalFDScaledAbs": maximum(
            fixture_rows, "analyticVsDecimalFDScaledAbs"
        ),
        "maxKillingPtScaledDrift": maximum(fixture_rows, "killingPtScaledDrift"),
        "maxKillingPphiScaledDrift": maximum(
            fixture_rows, "killingPphiScaledDrift"
        ),
        "maxIntegratedNullScaledDrift": maximum(
            fixture_rows, "integratedNullScaledDrift"
        ),
        "minimumDP5ObservedOrder": minimum(convergence_rows, "observedOrder"),
        "maxDP5FinePairScaledDifference": maximum(
            convergence_rows, "h2VsH4ScaledDifference"
        ),
        "horizonEventsFound": sum(bool(row.get("bracketFound")) for row in event_rows),
        "maxHorizonFinalBracketLambdaWidth": maximum(
            [row for row in event_rows if row.get("bracketFound")],
            "finalBracketLambdaWidth",
        ),
        "maxHorizonRootRadiusAbs": maximum(
            [row for row in event_rows if row.get("bracketFound")],
            "rootRadiusAbs",
        ),
        "maxHorizonRootNullScaledAbs": maximum(
            [row for row in event_rows if row.get("bracketFound")],
            "rootNullScaledAbs",
        ),
        "maxHorizonRootPtScaledDrift": maximum(
            [row for row in event_rows if row.get("bracketFound")],
            "rootPtScaledDrift",
        ),
        "maxHorizonRootPphiScaledDrift": maximum(
            [row for row in event_rows if row.get("bracketFound")],
            "rootPphiScaledDrift",
        ),
    }

    checks = {
        "signedSpinCorpusComplete": observed_spins == sorted(SPINS),
        "requiredRegionsComplete": all(
            region in regions for region in ("equator", "near-axis", "exterior", "near-horizon")
        ),
        "signedAndZeroPtCorpusComplete": p_t_classes == ["negative", "positive", "zero"],
        "schwarzschildZeroPtCorrectlyAbsentOutsideHorizon": not any(
            fixture.spin == 0.0 and fixture.pt_class == "zero" for fixture in fixtures
        ),
        "implicitRadiusWithinThreshold": summary["maxImplicitRadiusRelativeResidual"]
        <= THRESHOLDS["implicitRadiusRelative"],
        "flatNullDirectionWithinThreshold": summary["maxFlatNullDirectionAbs"]
        <= THRESHOLDS["flatNullDirectionAbs"],
        "metricInverseWithinThreshold": summary["maxMetricInverseMaxAbs"]
        <= THRESHOLDS["metricInverseMaxAbs"],
        "inverseSymmetryWithinThreshold": summary["maxInverseSymmetryMaxAbs"]
        <= THRESHOLDS["inverseSymmetryMaxAbs"],
        "initialNullWithinThreshold": summary["maxInitialNullScaledAbs"]
        <= THRESHOLDS["initialNullScaledAbs"],
        "analyticRhsMatchesIndependentDecimalFD": summary[
            "maxAnalyticVsDecimalFDScaledAbs"
        ]
        <= THRESHOLDS["analyticVsDecimalFDScaledAbs"],
        "killingPtConserved": summary["maxKillingPtScaledDrift"]
        <= THRESHOLDS["killingPtScaledDrift"],
        "killingPphiConserved": summary["maxKillingPphiScaledDrift"]
        <= THRESHOLDS["killingPphiScaledDrift"],
        "integratedNullDriftWithinThreshold": summary[
            "maxIntegratedNullScaledDrift"
        ]
        <= THRESHOLDS["integratedNullScaledDrift"],
        "dp5OrderWithinThreshold": summary["minimumDP5ObservedOrder"]
        >= THRESHOLDS["dp5MinimumObservedOrder"],
        "dp5FineDifferenceWithinThreshold": summary[
            "maxDP5FinePairScaledDifference"
        ]
        <= THRESHOLDS["dp5FinePairScaledDifference"],
        "allSignedSpinHorizonEventsBracketed": summary["horizonEventsFound"]
        == len(SPINS),
        "horizonBracketsHaveOppositeSigns": all(
            row.get("bracketFound")
            and row["initialBracket"]["fLo"] > 0.0
            and row["initialBracket"]["fHi"] <= 0.0
            and row["finalBracketFLo"] >= 0.0
            and row["finalBracketFHi"] <= 0.0
            for row in event_rows
        ),
        "horizonInitialStatesOutside": all(
            row["initialOutside"] >= THRESHOLDS["horizonInitialOutsideMinimum"]
            for row in event_rows
        ),
        "horizonBracketWidthWithinThreshold": summary[
            "maxHorizonFinalBracketLambdaWidth"
        ]
        <= THRESHOLDS["horizonBracketLambdaWidth"],
        "horizonRootRadiusWithinThreshold": summary["maxHorizonRootRadiusAbs"]
        <= THRESHOLDS["horizonRootRadiusAbs"],
        "horizonRootNullWithinThreshold": summary[
            "maxHorizonRootNullScaledAbs"
        ]
        <= THRESHOLDS["horizonRootNullScaledAbs"],
        "horizonKillingPtConserved": summary["maxHorizonRootPtScaledDrift"]
        <= THRESHOLDS["killingPtScaledDrift"],
        "horizonKillingPphiConserved": summary["maxHorizonRootPphiScaledDrift"]
        <= THRESHOLDS["killingPphiScaledDrift"],
        "noNullShellProjection": True,
        "noCarterMomentumReconstruction": True,
    }
    passed = all(checks.values())
    return {
        "schema": "bh-kerr-ks-cartesian-reference-v1",
        "status": "PASS-SCOPED" if passed else "FAIL-SCOPED",
        "passed": passed,
        "scientificPromotion": "FAIL-PROMOTION",
        "scope": {
            "validated": (
                "Independent binary64 Cartesian ingoing Kerr-Schild metric, "
                "inverse, analytic Hamiltonian RHS, fixed-step DP5 convergence, "
                "Killing constants, and numerical future-horizon event roots."
            ),
            "notValidated": (
                "Production Swift/Metal, binary32 conditioning, adaptive-step "
                "policy, ray terminal ledgers, radiative transfer, external GR "
                "codes, images, or broad scientific promotion."
            ),
            "signature": "(-,+,+,+)",
            "massUnits": "G=c=M=1",
            "chart": "Cartesian ingoing Kerr-Schild",
            "nullShellProjectionUsed": False,
            "carterMomentumReconstructionUsed": False,
            "thresholdsPredeclared": True,
        },
        "thresholds": THRESHOLDS,
        "checks": checks,
        "summary": summary,
        "fixtures": fixture_rows,
        "dp5Convergence": convergence_rows,
        "horizonEvents": event_rows,
        "provenance": {
            "validator": SCRIPT.name,
            "validatorSha256": sha256(SCRIPT),
            "projectGeodesicCodeImported": False,
            "externalDependencies": [],
            "deterministic": True,
        },
    }


def main() -> int:
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.out_dir / "kerr_ks_cartesian_reference.json"
    hash_path = args.out_dir / "kerr_ks_cartesian_reference.sha256"
    report = build_report()
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    report_hash = sha256(report_path)
    hash_path.write_text(
        f"{report_hash}  {report_path.name}\n", encoding="utf-8"
    )
    print(json.dumps({
        "status": report["status"],
        "scientificPromotion": report["scientificPromotion"],
        "report": str(report_path),
        "sha256": report_hash,
        "failedChecks": [key for key, value in report["checks"].items() if not value],
        "summary": report["summary"],
    }, indent=2, sort_keys=True, allow_nan=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
