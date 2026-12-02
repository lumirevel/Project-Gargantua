#!/usr/bin/env python3
"""Stage-0 binary64 reference for signed Kerr ray constants.

This reference freezes the algebra needed to remove the production tracer's
``E_infinity`` normalization.  It constructs past-directed rays in an
equatorial Kerr ZAMO tetrad inside the ergoregion, normalizes them by the local
observer energy ``q.u_obs``, and retains the independent signed covariant
constants ``q_t`` and ``q_phi``.  In particular, the corpus crosses the regular
``q_t = E_infinity = 0`` sky direction without forming ``L_z/E_infinity``.

The result is an internal IEEE-754 binary64 Stage-0 oracle.  It does not execute
Swift or Metal, compare an external code, validate terminal rendering, or
promote the production integrator.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_DIR = Path("/private/tmp/bh_signed_kerr_ray_constants_reference")


TOLERANCES = {
    "tetradGramAbs": 3.0e-14,
    "localEnergyAbs": 3.0e-14,
    "initialNullScaledAbs": 5.0e-14,
    "initialRadialPotentialScaledAbs": 8.0e-14,
    "epsilonBracketSign": 0.0,
    "affineNormalizedConstantAbs": 2.0e-13,
    "affineInvariantScaledAbs": 3.0e-12,
    "affineRedshiftAbs": 3.0e-14,
    "affineTrajectoryStateScaledAbs": 2.0e-12,
    "trajectoryFineStateScaledAbs": 2.0e-10,
    "trajectoryMinimumObservedOrder": 3.5,
    "trajectoryNullScaledAbs": 2.0e-10,
    "trajectoryCarterScaledDrift": 2.0e-10,
    "trajectoryRadialPotentialScaledAbs": 3.0e-10,
    "mutationMinimumViolation": 1.0e-6,
    "lzOverEBracketMinimumMagnitude": 1.0e14,
}


@dataclass(frozen=True)
class CovMetric:
    gtt: float
    gtphi: float
    grr: float
    gthetatheta: float
    gphiphi: float


@dataclass(frozen=True)
class InvMetric:
    gtt: float
    gtphi: float
    grr: float
    gthetatheta: float
    gphiphi: float


@dataclass(frozen=True)
class CanonicalState:
    t: float
    r: float
    theta: float
    phi: float
    pr: float
    ptheta: float
    qt: float
    qphi: float


Vector = tuple[float, float, float, float]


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


def cov_metric(a: float, r: float, theta: float) -> CovMetric:
    sin_theta = math.sin(theta)
    cos_theta = math.cos(theta)
    sigma = r * r + a * a * cos_theta * cos_theta
    delta = r * r - 2.0 * r + a * a
    big_a = (r * r + a * a) ** 2 - a * a * delta * sin_theta * sin_theta
    return CovMetric(
        gtt=-(1.0 - 2.0 * r / sigma),
        gtphi=-2.0 * a * r * sin_theta * sin_theta / sigma,
        grr=sigma / delta,
        gthetatheta=sigma,
        gphiphi=big_a * sin_theta * sin_theta / sigma,
    )


def inverse_metric(a: float, r: float, theta: float) -> InvMetric:
    sin_theta = math.sin(theta)
    cos_theta = math.cos(theta)
    sigma = r * r + a * a * cos_theta * cos_theta
    delta = r * r - 2.0 * r + a * a
    big_a = (r * r + a * a) ** 2 - a * a * delta * sin_theta * sin_theta
    denominator = sigma * delta
    return InvMetric(
        gtt=-big_a / denominator,
        gtphi=-2.0 * a * r / denominator,
        grr=delta / sigma,
        gthetatheta=1.0 / sigma,
        gphiphi=(delta - a * a * sin_theta * sin_theta)
        / (denominator * sin_theta * sin_theta),
    )


def inverse_metric_derivatives(
    a: float, r: float, theta: float
) -> tuple[InvMetric, InvMetric]:
    """Return exact analytic partial_r and partial_theta inverse metrics."""

    sin_theta = math.sin(theta)
    cos_theta = math.cos(theta)
    sin2 = sin_theta * sin_theta
    sigma = r * r + a * a * cos_theta * cos_theta
    delta = r * r - 2.0 * r + a * a
    big_a = (r * r + a * a) ** 2 - a * a * delta * sin2

    sigma_r = 2.0 * r
    sigma_theta = -2.0 * a * a * sin_theta * cos_theta
    delta_r = 2.0 * r - 2.0
    big_a_r = 4.0 * r * (r * r + a * a) - a * a * delta_r * sin2
    big_a_theta = -2.0 * a * a * delta * sin_theta * cos_theta

    denominator = sigma * delta
    denominator_r = sigma_r * delta + sigma * delta_r
    denominator_theta = sigma_theta * delta
    phi_denominator = denominator * sin2
    phi_denominator_r = denominator_r * sin2
    phi_denominator_theta = (
        denominator_theta * sin2
        + denominator * 2.0 * sin_theta * cos_theta
    )
    gtphi_numerator = -2.0 * a * r
    gtphi_numerator_r = -2.0 * a
    gphiphi_numerator = delta - a * a * sin2
    gphiphi_numerator_r = delta_r
    gphiphi_numerator_theta = -2.0 * a * a * sin_theta * cos_theta

    def quotient_derivative(
        numerator: float,
        numerator_derivative: float,
        denominator_value: float,
        denominator_derivative: float,
    ) -> float:
        return (
            numerator_derivative * denominator_value
            - numerator * denominator_derivative
        ) / (denominator_value * denominator_value)

    partial_r = InvMetric(
        gtt=quotient_derivative(-big_a, -big_a_r, denominator, denominator_r),
        gtphi=quotient_derivative(
            gtphi_numerator, gtphi_numerator_r, denominator, denominator_r
        ),
        grr=(delta_r * sigma - delta * sigma_r) / (sigma * sigma),
        gthetatheta=-sigma_r / (sigma * sigma),
        gphiphi=quotient_derivative(
            gphiphi_numerator,
            gphiphi_numerator_r,
            phi_denominator,
            phi_denominator_r,
        ),
    )
    partial_theta = InvMetric(
        gtt=quotient_derivative(
            -big_a, -big_a_theta, denominator, denominator_theta
        ),
        gtphi=quotient_derivative(
            gtphi_numerator, 0.0, denominator, denominator_theta
        ),
        grr=-delta * sigma_theta / (sigma * sigma),
        gthetatheta=-sigma_theta / (sigma * sigma),
        gphiphi=quotient_derivative(
            gphiphi_numerator,
            gphiphi_numerator_theta,
            phi_denominator,
            phi_denominator_theta,
        ),
    )
    return partial_r, partial_theta


def metric_dot(metric: CovMetric, x: Vector, y: Vector) -> float:
    return (
        metric.gtt * x[0] * y[0]
        + metric.gtphi * (x[0] * y[3] + x[3] * y[0])
        + metric.grr * x[1] * y[1]
        + metric.gthetatheta * x[2] * y[2]
        + metric.gphiphi * x[3] * y[3]
    )


def covector_from_vector(metric: CovMetric, vector: Vector) -> Vector:
    return (
        metric.gtt * vector[0] + metric.gtphi * vector[3],
        metric.grr * vector[1],
        metric.gthetatheta * vector[2],
        metric.gtphi * vector[0] + metric.gphiphi * vector[3],
    )


def vector_add(*vectors: Vector) -> Vector:
    return tuple(sum(vector[index] for vector in vectors) for index in range(4))  # type: ignore[return-value]


def vector_scale(scale: float, vector: Vector) -> Vector:
    return tuple(scale * component for component in vector)  # type: ignore[return-value]


def zamo_tetrad(a: float, r: float, theta: float) -> dict[str, Any]:
    metric = cov_metric(a, r, theta)
    sin_theta = math.sin(theta)
    cos_theta = math.cos(theta)
    sigma = r * r + a * a * cos_theta * cos_theta
    delta = r * r - 2.0 * r + a * a
    big_a = (r * r + a * a) ** 2 - a * a * delta * sin_theta * sin_theta
    alpha = math.sqrt(sigma * delta / big_a)
    omega = 2.0 * a * r / big_a
    u: Vector = (1.0 / alpha, 0.0, 0.0, omega / alpha)
    e_r: Vector = (0.0, 1.0 / math.sqrt(metric.grr), 0.0, 0.0)
    e_theta: Vector = (0.0, 0.0, 1.0 / math.sqrt(metric.gthetatheta), 0.0)
    e_phi: Vector = (0.0, 0.0, 0.0, 1.0 / math.sqrt(metric.gphiphi))
    basis = (u, e_r, e_theta, e_phi)
    target = (-1.0, 1.0, 1.0, 1.0)
    gram = [
        [metric_dot(metric, basis[i], basis[j]) for j in range(4)]
        for i in range(4)
    ]
    gram_error = max(
        abs(gram[i][j] - (target[i] if i == j else 0.0))
        for i in range(4)
        for j in range(4)
    )
    return {
        "metric": metric,
        "alpha": alpha,
        "omega": omega,
        "u": u,
        "eR": e_r,
        "eTheta": e_theta,
        "ePhi": e_phi,
        "gram": gram,
        "gramMaxAbsError": gram_error,
    }


def make_local_ray(
    *,
    name: str,
    a: float,
    r: float,
    theta: float,
    tetrad: dict[str, Any],
    n_r: float,
    n_theta: float,
    n_phi: float,
) -> dict[str, Any]:
    sky_norm = n_r * n_r + n_theta * n_theta + n_phi * n_phi
    if abs(sky_norm - 1.0) > 5.0e-14:
        raise ValueError(f"{name}: local direction is not unit length: {sky_norm}")
    q_raw = vector_add(
        vector_scale(-1.0, tetrad["u"]),
        vector_scale(n_r, tetrad["eR"]),
        vector_scale(n_theta, tetrad["eTheta"]),
        vector_scale(n_phi, tetrad["ePhi"]),
    )
    metric: CovMetric = tetrad["metric"]
    raw_local_energy = metric_dot(metric, q_raw, tetrad["u"])
    if not math.isfinite(raw_local_energy) or raw_local_energy <= 0.0:
        raise ValueError(f"{name}: non-positive q.u_obs")
    raw_covector = covector_from_vector(metric, q_raw)
    q = vector_scale(1.0 / raw_local_energy, q_raw)
    # Lowering and positive affine normalization commute analytically.  Apply
    # the common scale to the already-lowered covector so the analytically
    # exact q_t=0 cancellation stays exactly +0.0 in binary64.
    covector = vector_scale(1.0 / raw_local_energy, raw_covector)
    local_energy = sum(covector[index] * tetrad["u"][index] for index in range(4))
    state = CanonicalState(
        t=0.0,
        r=r,
        theta=theta,
        phi=0.0,
        pr=covector[1],
        ptheta=covector[2],
        qt=covector[0],
        qphi=covector[3],
    )
    return {
        "name": name,
        "localDirection": {"nR": n_r, "nTheta": n_theta, "nPhi": n_phi},
        "rawContravariantQ": q_raw,
        "rawCovariantQ": raw_covector,
        "rawQDotObserver": raw_local_energy,
        "normalization": "q^mu / (q.u_obs)",
        "contravariantQ": q,
        "covariantQ": covector,
        "qDotObserver": local_energy,
        "state": state,
    }


def hamiltonian_terms(a: float, state: CanonicalState) -> dict[str, float]:
    inv = inverse_metric(a, state.r, state.theta)
    terms = {
        "tt": inv.gtt * state.qt * state.qt,
        "tphi": 2.0 * inv.gtphi * state.qt * state.qphi,
        "rr": inv.grr * state.pr * state.pr,
        "thetatheta": inv.gthetatheta * state.ptheta * state.ptheta,
        "phiphi": inv.gphiphi * state.qphi * state.qphi,
    }
    twice_h = sum(terms.values())
    scale = max(1.0, sum(abs(value) for value in terms.values()))
    return {**terms, "twiceH": twice_h, "scaledAbs": abs(twice_h) / scale}


def carter_q(a: float, state: CanonicalState) -> float:
    sin_theta = math.sin(state.theta)
    cos_theta = math.cos(state.theta)
    return state.ptheta * state.ptheta + cos_theta * cos_theta * (
        state.qphi * state.qphi / (sin_theta * sin_theta)
        - a * a * state.qt * state.qt
    )


def radial_potential(a: float, state: CanonicalState, q_value: float) -> float:
    delta = state.r * state.r - 2.0 * state.r + a * a
    first = (state.r * state.r + a * a) * state.qt + a * state.qphi
    return first * first - delta * (
        q_value + (state.qphi + a * state.qt) ** 2
    )


def radial_potential_residual(
    a: float, state: CanonicalState, q_value: float
) -> dict[str, float]:
    delta = state.r * state.r - 2.0 * state.r + a * a
    lhs = (delta * state.pr) ** 2
    rhs = radial_potential(a, state, q_value)
    scale = max(1.0, abs(lhs), abs(rhs))
    return {"lhsDeltaPrSquared": lhs, "R": rhs, "scaledAbs": abs(lhs - rhs) / scale}


def contract_covector(state: CanonicalState, vector: Vector) -> float:
    return (
        state.qt * vector[0]
        + state.pr * vector[1]
        + state.ptheta * vector[2]
        + state.qphi * vector[3]
    )


def boosted_emitter(tetrad: dict[str, Any], beta_phi: float) -> Vector:
    gamma = 1.0 / math.sqrt(1.0 - beta_phi * beta_phi)
    return vector_add(
        vector_scale(gamma, tetrad["u"]),
        vector_scale(gamma * beta_phi, tetrad["ePhi"]),
    )


def rhs(a: float, state: CanonicalState) -> CanonicalState:
    inv = inverse_metric(a, state.r, state.theta)
    partial_r, partial_theta = inverse_metric_derivatives(a, state.r, state.theta)

    def contracted_derivative(derivative: InvMetric) -> float:
        return (
            derivative.gtt * state.qt * state.qt
            + 2.0 * derivative.gtphi * state.qt * state.qphi
            + derivative.grr * state.pr * state.pr
            + derivative.gthetatheta * state.ptheta * state.ptheta
            + derivative.gphiphi * state.qphi * state.qphi
        )

    return CanonicalState(
        t=inv.gtt * state.qt + inv.gtphi * state.qphi,
        r=inv.grr * state.pr,
        theta=inv.gthetatheta * state.ptheta,
        phi=inv.gtphi * state.qt + inv.gphiphi * state.qphi,
        pr=-0.5 * contracted_derivative(partial_r),
        ptheta=-0.5 * contracted_derivative(partial_theta),
        qt=0.0,
        qphi=0.0,
    )


def state_add(state: CanonicalState, derivative: CanonicalState, scale: float) -> CanonicalState:
    return CanonicalState(
        t=state.t + scale * derivative.t,
        r=state.r + scale * derivative.r,
        theta=state.theta + scale * derivative.theta,
        phi=state.phi + scale * derivative.phi,
        pr=state.pr + scale * derivative.pr,
        ptheta=state.ptheta + scale * derivative.ptheta,
        qt=state.qt,
        qphi=state.qphi,
    )


def rk4_step(a: float, state: CanonicalState, step: float) -> CanonicalState:
    k1 = rhs(a, state)
    k2 = rhs(a, state_add(state, k1, 0.5 * step))
    k3 = rhs(a, state_add(state, k2, 0.5 * step))
    k4 = rhs(a, state_add(state, k3, step))
    return CanonicalState(
        t=state.t + step * (k1.t + 2.0 * k2.t + 2.0 * k3.t + k4.t) / 6.0,
        r=state.r + step * (k1.r + 2.0 * k2.r + 2.0 * k3.r + k4.r) / 6.0,
        theta=state.theta
        + step * (k1.theta + 2.0 * k2.theta + 2.0 * k3.theta + k4.theta) / 6.0,
        phi=state.phi + step * (k1.phi + 2.0 * k2.phi + 2.0 * k3.phi + k4.phi) / 6.0,
        pr=state.pr + step * (k1.pr + 2.0 * k2.pr + 2.0 * k3.pr + k4.pr) / 6.0,
        ptheta=state.ptheta
        + step * (k1.ptheta + 2.0 * k2.ptheta + 2.0 * k3.ptheta + k4.ptheta) / 6.0,
        qt=state.qt,
        qphi=state.qphi,
    )


def state_scaled_error(left: CanonicalState, right: CanonicalState) -> float:
    names = ("t", "r", "theta", "phi", "pr", "ptheta", "qt", "qphi")
    return max(
        abs(getattr(left, name) - getattr(right, name))
        / max(1.0, abs(getattr(left, name)), abs(getattr(right, name)))
        for name in names
    )


def canonical_scale(state: CanonicalState, scale: float) -> CanonicalState:
    return CanonicalState(
        t=state.t,
        r=state.r,
        theta=state.theta,
        phi=state.phi,
        pr=scale * state.pr,
        ptheta=scale * state.ptheta,
        qt=scale * state.qt,
        qphi=scale * state.qphi,
    )


def canonical_momentum_unscale(state: CanonicalState, scale: float) -> CanonicalState:
    return CanonicalState(
        t=state.t,
        r=state.r,
        theta=state.theta,
        phi=state.phi,
        pr=state.pr / scale,
        ptheta=state.ptheta / scale,
        qt=state.qt / scale,
        qphi=state.qphi / scale,
    )


def integrate(
    a: float,
    initial: CanonicalState,
    affine_length: float,
    steps: int,
    checkpoint_steps: Iterable[int] = (),
) -> tuple[CanonicalState, list[dict[str, Any]], dict[str, float]]:
    state = initial
    step = affine_length / float(steps)
    checkpoints = set(checkpoint_steps)
    q_initial = carter_q(a, initial)
    max_null = 0.0
    max_carter_drift = 0.0
    max_radial = 0.0
    events: list[dict[str, Any]] = []
    for index in range(steps + 1):
        hamiltonian = hamiltonian_terms(a, state)
        q_current = carter_q(a, state)
        radial = radial_potential_residual(a, state, q_initial)
        max_null = max(max_null, hamiltonian["scaledAbs"])
        max_carter_drift = max(
            max_carter_drift,
            abs(q_current - q_initial) / max(1.0, abs(q_initial)),
        )
        max_radial = max(max_radial, radial["scaledAbs"])
        if index in checkpoints:
            events.append(
                {
                    "eventType": "affine_checkpoint",
                    "step": index,
                    "affineParameter": index * step,
                    "state": state,
                    "twiceHamiltonian": hamiltonian["twiceH"],
                    "nullScaledAbs": hamiltonian["scaledAbs"],
                    "carterQ": q_current,
                    "radialPotentialR": radial["R"],
                    "radialPotentialScaledAbs": radial["scaledAbs"],
                }
            )
        if index < steps:
            state = rk4_step(a, state, step)
    return state, events, {
        "maxNullScaledAbs": max_null,
        "maxCarterScaledDrift": max_carter_drift,
        "maxRadialPotentialScaledAbs": max_radial,
    }


def ray_initial_diagnostics(
    a: float,
    ray: dict[str, Any],
    observer: Vector,
    emitter: Vector,
) -> dict[str, Any]:
    state: CanonicalState = ray["state"]
    hamiltonian = hamiltonian_terms(a, state)
    q_value = carter_q(a, state)
    radial = radial_potential_residual(a, state, q_value)
    q_dot_observer = contract_covector(state, observer)
    q_dot_emitter = contract_covector(state, emitter)
    redshift = q_dot_observer / q_dot_emitter
    return {
        "q_t_EInfinity": state.qt,
        "q_phi": state.qphi,
        "qDotObserverDirect": q_dot_observer,
        "qDotEmitterDirect": q_dot_emitter,
        "redshiftObserverOverEmitter": redshift,
        "hamiltonian": hamiltonian,
        "carterQ": q_value,
        "radialPotential": radial,
    }


def affine_scaling_checks(
    a: float,
    ray: dict[str, Any],
    observer: Vector,
    emitter: Vector,
) -> dict[str, Any]:
    base: CanonicalState = ray["state"]
    base_q = carter_q(a, base)
    base_r = radial_potential(a, base, base_q)
    base_redshift = contract_covector(base, observer) / contract_covector(base, emitter)
    affine_length = 0.35
    steps = 256
    base_end, _, _ = integrate(a, base, affine_length, steps)
    rows: list[dict[str, Any]] = []
    for scale in (0.125, 3.5, 1024.0):
        scaled = canonical_scale(base, scale)
        scaled_local_energy = contract_covector(scaled, observer)
        normalized = canonical_momentum_unscale(scaled, scaled_local_energy)
        normalized_error = state_scaled_error(base, normalized)
        scaled_h = hamiltonian_terms(a, scaled)
        scaled_q = carter_q(a, scaled)
        scaled_r = radial_potential(a, scaled, scaled_q)
        q_scaling_error = abs(scaled_q - scale * scale * base_q) / max(
            1.0, abs(scale * scale * base_q)
        )
        r_scaling_error = abs(scaled_r - scale * scale * base_r) / max(
            1.0, abs(scale * scale * base_r)
        )
        scaled_redshift = contract_covector(scaled, observer) / contract_covector(
            scaled, emitter
        )
        scaled_end, _, _ = integrate(
            a, scaled, affine_length / scale, steps
        )
        endpoint = canonical_momentum_unscale(scaled_end, scale)
        rows.append(
            {
                "positiveScale": scale,
                "scaledQDotObserver": scaled_local_energy,
                "normalizedConstantStateScaledAbs": normalized_error,
                "scaledHamiltonianAbs": abs(scaled_h["twiceH"]),
                "carterQuadraticScalingError": q_scaling_error,
                "radialPotentialQuadraticScalingError": r_scaling_error,
                "redshiftAbsError": abs(scaled_redshift - base_redshift),
                "affineReparameterizedTrajectoryStateScaledAbs": state_scaled_error(
                    endpoint, base_end
                ),
            }
        )
    maxima = {
        "normalizedConstantStateScaledAbs": max(
            row["normalizedConstantStateScaledAbs"] for row in rows
        ),
        "quadraticInvariantScaledAbs": max(
            max(
                row["carterQuadraticScalingError"],
                row["radialPotentialQuadraticScalingError"],
            )
            for row in rows
        ),
        "redshiftAbs": max(row["redshiftAbsError"] for row in rows),
        "trajectoryStateScaledAbs": max(
            row["affineReparameterizedTrajectoryStateScaledAbs"] for row in rows
        ),
    }
    return {"rows": rows, "maxima": maxima}


def trajectory_convergence(a: float, ray: dict[str, Any]) -> dict[str, Any]:
    initial: CanonicalState = ray["state"]
    affine_length = 0.35
    resolutions = (64, 128, 256)
    endpoints: dict[int, CanonicalState] = {}
    finest_events: list[dict[str, Any]] = []
    finest_invariants: dict[str, float] = {}
    for steps in resolutions:
        checkpoint_steps = (
            (0, steps // 4, steps // 2, 3 * steps // 4, steps)
            if steps == resolutions[-1]
            else ()
        )
        endpoint, events, invariants = integrate(
            a, initial, affine_length, steps, checkpoint_steps
        )
        endpoints[steps] = endpoint
        if steps == resolutions[-1]:
            finest_events = events
            finest_invariants = invariants
    coarse_difference = state_scaled_error(endpoints[64], endpoints[128])
    fine_difference = state_scaled_error(endpoints[128], endpoints[256])
    if fine_difference <= 4.0 * math.ulp(1.0):
        observed_order = float("inf")
    else:
        observed_order = math.log2(coarse_difference / fine_difference)
    return {
        "integrator": "fixed-step classical RK4 over the general canonical Hamiltonian",
        "affineLength": affine_length,
        "resolutions": resolutions,
        "coarseToMiddleStateScaledAbs": coarse_difference,
        "middleToFineStateScaledAbs": fine_difference,
        "observedOrder": observed_order,
        "terminalEvent": "short_segment_complete",
        "finestEndpoint": endpoints[256],
        "finestInvariantMaxima": finest_invariants,
        "finestCheckpointEvents": finest_events,
    }


def mutation_controls(
    a: float,
    rays: dict[str, dict[str, Any]],
    observer: Vector,
) -> dict[str, Any]:
    def local_energy_and_null(state: CanonicalState) -> tuple[float, float]:
        return contract_covector(state, observer), hamiltonian_terms(a, state)["scaledAbs"]

    negative: CanonicalState = rays["negative_qt"]["state"]
    abs_qt = CanonicalState(**{**negative.__dict__, "qt": abs(negative.qt)})
    abs_energy, abs_null = local_energy_and_null(abs_qt)
    abs_violation = max(abs(abs_energy - 1.0), abs_null)

    positive: CanonicalState = rays["positive_qt"]["state"]
    qt_one = CanonicalState(**{**positive.__dict__, "qt": 1.0})
    one_energy, one_null = local_energy_and_null(qt_one)
    one_violation = max(abs(one_energy - 1.0), one_null)

    exact_zero: CanonicalState = rays["exact_zero_qt"]["state"]
    zero_division_trapped = False
    try:
        _mutant_ratio = exact_zero.qphi / exact_zero.qt
    except ZeroDivisionError:
        zero_division_trapped = True

    below: CanonicalState = rays["epsilon_below_zero"]["state"]
    above: CanonicalState = rays["epsilon_above_zero"]["state"]
    below_ratio = below.qphi / below.qt
    above_ratio = above.qphi / above.qt
    bracket_minimum_magnitude = min(abs(below_ratio), abs(above_ratio))
    bracket_sign_flip = below_ratio * above_ratio < 0.0

    controls = {
        "abs_qt": {
            "description": "Mutating signed q_t to abs(q_t) must violate the local-energy/null oracle.",
            "unitLocalEnergy": abs_energy,
            "nullScaledAbs": abs_null,
            "violation": abs_violation,
            "detected": abs_violation > TOLERANCES["mutationMinimumViolation"],
        },
        "qt_equals_one": {
            "description": "Forcing q_t=1 without a common affine rescale must violate the oracle.",
            "unitLocalEnergy": one_energy,
            "nullScaledAbs": one_null,
            "violation": one_violation,
            "detected": one_violation > TOLERANCES["mutationMinimumViolation"],
        },
        "lz_over_e": {
            "description": "The forbidden q_phi/q_t representation is singular at zero and ill-conditioned across its narrow binary64 epsilon bracket.",
            "exactZeroDivisionTrapped": zero_division_trapped,
            "belowRatio": below_ratio,
            "aboveRatio": above_ratio,
            "minimumBracketMagnitude": bracket_minimum_magnitude,
            "bracketSignFlip": bracket_sign_flip,
            "detected": (
                zero_division_trapped
                and bracket_sign_flip
                and bracket_minimum_magnitude
                > TOLERANCES["lzOverEBracketMinimumMagnitude"]
            ),
        },
    }
    return {"controls": controls, "allDetected": all(row["detected"] for row in controls.values())}


def json_default(value: Any) -> Any:
    if hasattr(value, "__dataclass_fields__"):
        return value.__dict__
    if isinstance(value, tuple):
        return list(value)
    raise TypeError(f"cannot serialize {type(value)}")


def main() -> int:
    args = parse_args()
    if args.out_dir.exists():
        shutil.rmtree(args.out_dir)
    args.out_dir.mkdir(parents=True)

    a = 0.99
    r = 1.5
    theta = 0.5 * math.pi
    horizon = 1.0 + math.sqrt(1.0 - a * a)
    stationary_limit = 1.0 + math.sqrt(1.0 - a * a * math.cos(theta) ** 2)
    tetrad = zamo_tetrad(a, r, theta)
    metric: CovMetric = tetrad["metric"]
    observer: Vector = tetrad["u"]
    emitter = boosted_emitter(tetrad, beta_phi=0.37)
    emitter_norm = metric_dot(metric, emitter, emitter)

    # q_t = alpha + n_phi * e_(phi),t for q=-u+n^i e_(i).  This
    # construction evaluates to exact +0.0 in IEEE-754 binary64 here.
    e_phi_covector = covector_from_vector(metric, tetrad["ePhi"])
    zero_n_phi = -tetrad["alpha"] / e_phi_covector[0]
    zero_n_theta = 0.17

    def radial_component(n_phi: float, n_theta: float = zero_n_theta) -> float:
        return math.sqrt(1.0 - n_phi * n_phi - n_theta * n_theta)

    # One n_phi ULP is smaller than the cancellation plateau produced while
    # transforming the tetrad ray to BL coordinates.  Sixteen ULPs is the
    # smallest symmetric power-of-two bracket with robust nonzero q_t signs on
    # this binary64 reference event.
    bracket_offset = 16.0 * math.ulp(zero_n_phi)
    below_n_phi = zero_n_phi - bracket_offset
    above_n_phi = zero_n_phi + bracket_offset
    directions = {
        "positive_qt": (radial_component(-0.45), zero_n_theta, -0.45),
        "epsilon_below_zero": (
            radial_component(below_n_phi), zero_n_theta, below_n_phi
        ),
        "exact_zero_qt": (
            radial_component(zero_n_phi), zero_n_theta, zero_n_phi
        ),
        "epsilon_above_zero": (
            radial_component(above_n_phi), zero_n_theta, above_n_phi
        ),
        "negative_qt": (radial_component(0.72), zero_n_theta, 0.72),
        "pure_plus_phi_counterexample": (0.0, 0.0, 1.0),
    }
    rays = {
        name: make_local_ray(
            name=name,
            a=a,
            r=r,
            theta=theta,
            tetrad=tetrad,
            n_r=direction[0],
            n_theta=direction[1],
            n_phi=direction[2],
        )
        for name, direction in directions.items()
    }
    initial = {
        name: ray_initial_diagnostics(a, ray, observer, emitter)
        for name, ray in rays.items()
    }

    trajectory_names = (
        "positive_qt",
        "exact_zero_qt",
        "negative_qt",
        "pure_plus_phi_counterexample",
    )
    trajectories = {
        name: trajectory_convergence(a, rays[name]) for name in trajectory_names
    }
    affine = {
        name: affine_scaling_checks(a, rays[name], observer, emitter)
        for name in ("positive_qt", "exact_zero_qt", "negative_qt")
    }
    mutations = mutation_controls(a, rays, observer)

    qts = {name: initial[name]["q_t_EInfinity"] for name in directions}
    max_initial_null = max(row["hamiltonian"]["scaledAbs"] for row in initial.values())
    max_initial_radial = max(row["radialPotential"]["scaledAbs"] for row in initial.values())
    max_local_energy = max(
        abs(row["qDotObserverDirect"] - 1.0) for row in initial.values()
    )
    max_affine_normalization = max(
        row["maxima"]["normalizedConstantStateScaledAbs"] for row in affine.values()
    )
    max_affine_invariant = max(
        row["maxima"]["quadraticInvariantScaledAbs"] for row in affine.values()
    )
    max_affine_redshift = max(row["maxima"]["redshiftAbs"] for row in affine.values())
    max_affine_trajectory = max(
        row["maxima"]["trajectoryStateScaledAbs"] for row in affine.values()
    )
    max_fine_difference = max(
        row["middleToFineStateScaledAbs"] for row in trajectories.values()
    )
    min_observed_order = min(row["observedOrder"] for row in trajectories.values())
    max_trajectory_null = max(
        row["finestInvariantMaxima"]["maxNullScaledAbs"]
        for row in trajectories.values()
    )
    max_trajectory_carter = max(
        row["finestInvariantMaxima"]["maxCarterScaledDrift"]
        for row in trajectories.values()
    )
    max_trajectory_radial = max(
        row["finestInvariantMaxima"]["maxRadialPotentialScaledAbs"]
        for row in trajectories.values()
    )
    trajectory_constants_exact = all(
        row["finestEndpoint"].qt == rays[name]["state"].qt
        and row["finestEndpoint"].qphi == rays[name]["state"].qphi
        and all(
            event["state"].qt == rays[name]["state"].qt
            and event["state"].qphi == rays[name]["state"].qphi
            for event in row["finestCheckpointEvents"]
        )
        for name, row in trajectories.items()
    )

    checks = {
        "regularExteriorErgoregionEvent": horizon < r < stationary_limit,
        "zamoTetradOrthonormal": tetrad["gramMaxAbsError"] <= TOLERANCES["tetradGramAbs"],
        "emitterTimelike": abs(emitter_norm + 1.0) <= TOLERANCES["tetradGramAbs"],
        "allRaysNormalizedByLocalObserverEnergy": max_local_energy
        <= TOLERANCES["localEnergyAbs"],
        "positiveExactZeroNegativeQtPresent": (
            qts["positive_qt"] > TOLERANCES["epsilonBracketSign"]
            and qts["exact_zero_qt"] == 0.0
            and qts["negative_qt"] < -TOLERANCES["epsilonBracketSign"]
        ),
        "epsilonQtBracketStraddlesZero": (
            qts["epsilon_below_zero"] > 0.0
            and qts["epsilon_above_zero"] < 0.0
        ),
        "purePlusPhiReferenceMatches": (
            abs(qts["pure_plus_phi_counterexample"] - (-0.3945129585875784))
            <= 2.0e-14
            and abs(initial["pure_plus_phi_counterexample"]["q_phi"] - 2.13)
            <= 2.0e-14
        ),
        "generalHamiltonianInitiallyNull": max_initial_null
        <= TOLERANCES["initialNullScaledAbs"],
        "carterRadialPotentialIdentityInitially": max_initial_radial
        <= TOLERANCES["initialRadialPotentialScaledAbs"],
        "directRedshiftFinitePositive": all(
            row["qDotEmitterDirect"] > 0.0
            and math.isfinite(row["redshiftObserverOverEmitter"])
            and row["redshiftObserverOverEmitter"] > 0.0
            for row in initial.values()
        ),
        "affineLocalNormalizationInvariant": max_affine_normalization
        <= TOLERANCES["affineNormalizedConstantAbs"],
        "affineQuadraticInvariantsScale": max_affine_invariant
        <= TOLERANCES["affineInvariantScaledAbs"],
        "affineRedshiftInvariant": max_affine_redshift
        <= TOLERANCES["affineRedshiftAbs"],
        "affineTrajectoryReparameterizationInvariant": max_affine_trajectory
        <= TOLERANCES["affineTrajectoryStateScaledAbs"],
        "trajectoryFineDifferenceBounded": max_fine_difference
        <= TOLERANCES["trajectoryFineStateScaledAbs"],
        "trajectoryFourthOrderConvergence": min_observed_order
        >= TOLERANCES["trajectoryMinimumObservedOrder"],
        "trajectoryPreservesSignedQtQphiExactly": trajectory_constants_exact,
        "trajectoryNullBounded": max_trajectory_null
        <= TOLERANCES["trajectoryNullScaledAbs"],
        "trajectoryCarterBounded": max_trajectory_carter
        <= TOLERANCES["trajectoryCarterScaledDrift"],
        "trajectoryRadialPotentialBounded": max_trajectory_radial
        <= TOLERANCES["trajectoryRadialPotentialScaledAbs"],
        "allMutationControlsDetected": mutations["allDetected"],
    }
    status = "PASS-STAGE0" if all(checks.values()) else "FAIL"
    report = {
        "schemaVersion": "bh.signed_kerr_ray_constants_reference.v1",
        "status": status,
        "scope": {
            "level": "Stage-0 internal binary64 equation reference",
            "proved": (
                "A general canonical Kerr Hamiltonian using independent signed q_t and "
                "q_phi remains regular across q_t=0 for the frozen ZAMO event; its "
                "null/Carter/radial identities, direct q.u redshift, positive affine "
                "rescaling, and short RK4 convergence corpus satisfy the stated bounds."
            ),
            "notProved": (
                "No production Swift/Metal, GPU binary32, terminal classifier, radiative "
                "transfer, rendered image, or independent external implementation is "
                "executed. PASS-STAGE0 is not production or external promotion."
            ),
        },
        "conventions": {
            "signature": "(-,+,+,+)",
            "units": "G=M=c=1",
            "integratedTangent": "past-directed q=-k",
            "normalization": "q_hat=q/(q.u_obs), with q.u_obs=+1",
            "canonicalState": "(x^mu,q_r,q_theta;q_t,q_phi), never q_phi/q_t on the reference path",
            "redshift": "g=(q.u_obs)/(q.u_emit), evaluated by direct covector-vector contractions",
        },
        "parameters": {
            "aOverM": a,
            "rOverM": r,
            "theta": theta,
            "horizonRadiusM": horizon,
            "stationaryLimitRadiusM": stationary_limit,
            "emitterLocalBetaPhi": 0.37,
            "zeroEnergyBracketNPhiULPs": 16,
        },
        "tolerances": TOLERANCES,
        "checks": checks,
        "summaryMetrics": {
            "zamoTetradGramMaxAbs": tetrad["gramMaxAbsError"],
            "emitterNormalizationAbs": abs(emitter_norm + 1.0),
            "maxInitialLocalEnergyAbs": max_local_energy,
            "maxInitialNullScaledAbs": max_initial_null,
            "maxInitialRadialPotentialScaledAbs": max_initial_radial,
            "maxAffineNormalizedConstantStateScaledAbs": max_affine_normalization,
            "maxAffineQuadraticInvariantScaledAbs": max_affine_invariant,
            "maxAffineRedshiftAbs": max_affine_redshift,
            "maxAffineTrajectoryStateScaledAbs": max_affine_trajectory,
            "maxTrajectoryFineStateScaledAbs": max_fine_difference,
            "minimumTrajectoryObservedOrder": min_observed_order,
            "maxTrajectoryNullScaledAbs": max_trajectory_null,
            "maxTrajectoryCarterScaledDrift": max_trajectory_carter,
            "maxTrajectoryRadialPotentialScaledAbs": max_trajectory_radial,
        },
        "zamo": {
            "alpha": tetrad["alpha"],
            "omega": tetrad["omega"],
            "uBL": observer,
            "gram": tetrad["gram"],
        },
        "emitter": {"uBL": emitter, "normalization": emitter_norm},
        "rays": {
            name: {
                "construction": {
                    key: value for key, value in ray.items() if key != "state"
                },
                "canonicalInitialState": ray["state"],
                "initialDiagnostics": initial[name],
            }
            for name, ray in rays.items()
        },
        "affineScaling": affine,
        "trajectoryCorpus": trajectories,
        "mutationNegativeControls": mutations,
        "remainingImplementationMap": [
            "Introduce a versioned Metal-internal Kerr ray-constant state carrying signed q_t, q_phi, and q.u_obs without changing the public packed observer ABI.",
            "Generalize the production Hamiltonian RHS, invariant diagnostics, ray bundles, collisions, and all redshift contractions; remove every q_t=1 and Lz/E assumption.",
            "Keep the existing E=1 reference ABI behind an explicit adapter and prove byte compatibility only within its declared positive-E domain.",
            "Add GPU probes for this exact positive/zero/negative corpus, including narrow q_t=0 epsilon brackets and mutation controls.",
            "Re-run production null/Carter/event ledgers, signed-spin and critical-curve grids, then pinned SIM5/grtrans/Gyoto comparisons before widening the observer domain.",
        ],
        "evidence": {
            "script": str(Path(__file__).resolve()),
            "scriptSHA256": sha256(Path(__file__).resolve()),
            "output": str((args.out_dir / "reference.json").resolve()),
        },
    }
    report_path = args.out_dir / "reference.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, default=json_default) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "status": status,
                "report": str(report_path),
                "scriptSHA256": report["evidence"]["scriptSHA256"],
                "summaryMetrics": report["summaryMetrics"],
                "failedChecks": [name for name, passed in checks.items() if not passed],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if status == "PASS-STAGE0" else 1


if __name__ == "__main__":
    raise SystemExit(main())
