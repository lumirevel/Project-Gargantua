#!/usr/bin/env python3
"""Certify earliest fixed-r events on a declared Cartesian-KS Hermite segment.

This is a validation-only reference.  It converts the three cubic position
components of one accepted-step Hermite interpolant into the exact degree-six
implicit-surface polynomial

    F_R = R^4 + a^2 R^2
          - R^2 (x^2 + y^2 + z^2) - a^2 z^2

using exact rational arithmetic.  Bernstein sign variation and left-first
de Casteljau subdivision then prove that earlier subintervals are root-free.
The proof owns half-open intervals ``(left, right]``.  Tangencies, unresolved
multiple roots, insufficient subdivision, and overlapping horizon/escape
root brackets fail closed.

The result certifies the declared cubic Hermite interpolant, not the exact
continuum geodesic.  No production Metal shader or dispatch uses this file.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any, Iterable, Sequence

import validate_kerr_ks_cartesian_reference as ksref


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
CONTRACT = ROOT / "docs" / "realism" / "kerr_ks_hermite_event_contract_v1.md"
KS_REFERENCE = ROOT / "scripts" / "validate_kerr_ks_cartesian_reference.py"
TRAJECTORY_VALIDATOR = ROOT / "scripts" / "validate_kerr_ks_trajectory_metal.py"
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ks_hermite_earliest_event")

POLYNOMIAL_DEGREE = 6
DEFAULT_TARGET_WIDTH = Fraction(1, 1 << 42)
DEFAULT_MAX_DEPTH = 64
HORIZON = "horizon"
ESCAPE = "escape"

THRESHOLDS: dict[str, float] = {
    "fractionBracketWidth": float(DEFAULT_TARGET_WIDTH),
    "analyticRootAbs": 2.0 ** -42,
    "geodesicFinestPairAbs": 2.0e-8,
    "geodesicMinimumObservedOrder": 3.0,
    "minimumCounterexamplesRejected": 5.0,
}


class ValidationError(RuntimeError):
    pass


Polynomial = tuple[Fraction, ...]
Vector3Polynomial = tuple[Polynomial, Polynomial, Polynomial]


@dataclass(frozen=True)
class HermiteSegment:
    identifier: str
    category: str
    position0: tuple[Fraction, Fraction, Fraction]
    position1: tuple[Fraction, Fraction, Fraction]
    derivative0: tuple[Fraction, Fraction, Fraction]
    derivative1: tuple[Fraction, Fraction, Fraction]
    spin: Fraction
    horizon_radius: Fraction
    escape_radius: Fraction
    expected: str


@dataclass
class ProofStats:
    visited: int = 0
    zero_variation: int = 0
    one_variation: int = 0
    subdivided: int = 0
    endpoint_roots: int = 0
    max_variation: int = 0
    max_depth: int = 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    return parser.parse_args()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def q(value: int | float | Fraction) -> Fraction:
    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value)
    if not math.isfinite(value):
        raise ValidationError("nonfinite Hermite input")
    return Fraction.from_float(value)


def qvec(values: Sequence[int | float | Fraction]) -> tuple[Fraction, ...]:
    return tuple(q(value) for value in values)


def q_record(value: Fraction) -> dict[str, Any]:
    return {
        "numerator": str(value.numerator),
        "denominator": str(value.denominator),
        "binary64": float(value),
    }


def trim(poly: Sequence[Fraction]) -> Polynomial:
    values = list(poly)
    while len(values) > 1 and values[-1] == 0:
        values.pop()
    return tuple(values)


def poly_add(a: Polynomial, b: Polynomial) -> Polynomial:
    length = max(len(a), len(b))
    return trim(tuple(
        (a[index] if index < len(a) else Fraction(0))
        + (b[index] if index < len(b) else Fraction(0))
        for index in range(length)
    ))


def poly_scale(poly: Polynomial, scale: Fraction) -> Polynomial:
    return trim(tuple(scale * value for value in poly))


def poly_mul(a: Polynomial, b: Polynomial) -> Polynomial:
    values = [Fraction(0) for _ in range(len(a) + len(b) - 1)]
    for i, left in enumerate(a):
        for j, right in enumerate(b):
            values[i + j] += left * right
    return trim(tuple(values))


def poly_derivative(poly: Polynomial) -> Polynomial:
    if len(poly) <= 1:
        return (Fraction(0),)
    return trim(tuple(index * poly[index] for index in range(1, len(poly))))


def poly_eval(poly: Polynomial, value: Fraction) -> Fraction:
    result = Fraction(0)
    for coefficient in reversed(poly):
        result = result * value + coefficient
    return result


def hermite_polynomial(
    value0: Fraction, value1: Fraction,
    derivative0: Fraction, derivative1: Fraction,
) -> Polynomial:
    """Power coefficients for derivatives with respect to step fraction s."""

    return (
        value0,
        derivative0,
        -3 * value0 - 2 * derivative0 + 3 * value1 - derivative1,
        2 * value0 + derivative0 - 2 * value1 + derivative1,
    )


def segment_polynomials(segment: HermiteSegment) -> Vector3Polynomial:
    return tuple(
        hermite_polynomial(
            segment.position0[axis], segment.position1[axis],
            segment.derivative0[axis], segment.derivative1[axis],
        )
        for axis in range(3)
    )  # type: ignore[return-value]


def fixed_r_polynomial(
    position: Vector3Polynomial, spin: Fraction, radius: Fraction,
    *, spherical_mutation: bool = False,
) -> Polynomial:
    x, y, z = position
    radius2 = radius * radius
    spatial2 = poly_add(poly_add(poly_mul(x, x), poly_mul(y, y)), poly_mul(z, z))
    if spherical_mutation:
        return poly_add((radius2,), poly_scale(spatial2, -1))
    spin2 = spin * spin
    constant = radius2 * radius2 + spin2 * radius2
    result = poly_add((constant,), poly_scale(spatial2, -radius2))
    result = poly_add(result, poly_scale(poly_mul(z, z), -spin2))
    if len(result) > POLYNOMIAL_DEGREE + 1:
        raise ValidationError("fixed-r polynomial exceeded degree six")
    return result


def power_to_bernstein(poly: Polynomial, degree: int = POLYNOMIAL_DEGREE) -> Polynomial:
    if len(poly) > degree + 1:
        raise ValidationError("power polynomial degree exceeds Bernstein degree")
    padded = tuple(poly[index] if index < len(poly) else Fraction(0)
                   for index in range(degree + 1))
    return tuple(
        sum(
            padded[index] * Fraction(math.comb(k, index), math.comb(degree, index))
            for index in range(k + 1)
        )
        for k in range(degree + 1)
    )


def bernstein_to_power(coefficients: Polynomial) -> Polynomial:
    """Exact inverse for a degree-n Bernstein coefficient vector."""

    degree = len(coefficients) - 1
    if degree < 0:
        raise ValidationError("empty Bernstein coefficient vector")
    return tuple(
        math.comb(degree, index) * sum(
            (-1 if (index - k) % 2 else 1)
            * math.comb(index, k)
            * coefficients[k]
            for k in range(index + 1)
        )
        for index in range(degree + 1)
    )


def bernstein_eval(coefficients: Polynomial, value: Fraction) -> Fraction:
    work = list(coefficients)
    degree = len(work) - 1
    for level in range(degree):
        work = [
            (1 - value) * work[index] + value * work[index + 1]
            for index in range(degree - level)
        ]
    return work[0]


def split_bernstein(coefficients: Polynomial) -> tuple[Polynomial, Polynomial]:
    levels = [list(coefficients)]
    while len(levels[-1]) > 1:
        previous = levels[-1]
        levels.append([
            (previous[index] + previous[index + 1]) / 2
            for index in range(len(previous) - 1)
        ])
    left = tuple(level[0] for level in levels)
    right = tuple(level[-1] for level in reversed(levels))
    return left, right


def sign(value: Fraction) -> int:
    return 1 if value > 0 else -1 if value < 0 else 0


def sign_variations(coefficients: Iterable[Fraction]) -> int:
    signs = [sign(value) for value in coefficients if value != 0]
    return sum(signs[index] != signs[index - 1]
               for index in range(1, len(signs)))


def orientation_ok(kind: str, left: Fraction, right: Fraction) -> bool:
    if kind == HORIZON:
        return left < 0 < right
    if kind == ESCAPE:
        return left > 0 > right
    raise ValidationError(f"unknown event kind: {kind}")


def derivative_orientation_ok(kind: str, derivative: Fraction) -> bool:
    return derivative > 0 if kind == HORIZON else derivative < 0


def proof_payload(
    status: str, *, lo: Fraction | None, hi: Fraction | None,
    reason: str, stats: ProofStats,
) -> dict[str, Any]:
    return {
        "status": status,
        "reason": reason,
        "interval": None if lo is None or hi is None else {
            "lo": q_record(lo),
            "hi": q_record(hi),
            "width": q_record(hi - lo),
        },
        "proof": {
            "visitedNodes": stats.visited,
            "zeroVariationNodes": stats.zero_variation,
            "oneVariationNodes": stats.one_variation,
            "subdividedNodes": stats.subdivided,
            "endpointRoots": stats.endpoint_roots,
            "maximumVariation": stats.max_variation,
            "maximumDepth": stats.max_depth,
        },
    }


def certify_first_root(
    polynomial: Polynomial, kind: str, *,
    target_width: Fraction = DEFAULT_TARGET_WIDTH,
    max_depth: int = DEFAULT_MAX_DEPTH,
) -> dict[str, Any]:
    """Certify the first oriented root under half-open ownership ``(0,1]``."""

    if target_width <= 0 or max_depth < 1:
        raise ValidationError("invalid root-isolation budget")
    bernstein = power_to_bernstein(polynomial)
    stats = ProofStats()
    if all(value == 0 for value in bernstein):
        return proof_payload(
            "ambiguous", lo=Fraction(0), hi=Fraction(1),
            reason="identically-on-surface", stats=stats,
        )
    initial = bernstein[0]
    if initial == 0:
        return proof_payload(
            "invalid", lo=Fraction(0), hi=Fraction(0),
            reason="initial-point-on-surface", stats=stats,
        )
    expected_initial = initial < 0 if kind == HORIZON else initial > 0
    if not expected_initial:
        return proof_payload(
            "invalid", lo=Fraction(0), hi=Fraction(0),
            reason="initial-point-outside-declared-event-domain", stats=stats,
        )
    derivative = poly_derivative(polynomial)

    def visit(
        coefficients: Polynomial, lo: Fraction, hi: Fraction, depth: int,
    ) -> dict[str, Any]:
        stats.visited += 1
        stats.max_depth = max(stats.max_depth, depth)
        if all(value == 0 for value in coefficients):
            return proof_payload(
                "ambiguous", lo=lo, hi=hi,
                reason="subinterval-identically-on-surface", stats=stats,
            )
        variations = sign_variations(coefficients)
        stats.max_variation = max(stats.max_variation, variations)
        if variations == 0:
            stats.zero_variation += 1
            if coefficients[-1] != 0:
                return proof_payload(
                    "none", lo=None, hi=None,
                    reason="zero-Bernstein-sign-variation", stats=stats,
                )
            stats.endpoint_roots += 1
            derivative_at_root = poly_eval(derivative, hi)
            if derivative_at_root == 0:
                return proof_payload(
                    "ambiguous", lo=hi, hi=hi,
                    reason="endpoint-multiple-or-tangent-root", stats=stats,
                )
            if not derivative_orientation_ok(kind, derivative_at_root):
                return proof_payload(
                    "ambiguous", lo=hi, hi=hi,
                    reason="endpoint-root-has-wrong-orientation", stats=stats,
                )
            return proof_payload(
                "root", lo=hi, hi=hi,
                reason="exact-oriented-right-endpoint-root", stats=stats,
            )

        if variations == 1:
            stats.one_variation += 1
            if (hi - lo <= target_width and coefficients[0] != 0
                    and coefficients[-1] != 0):
                if not orientation_ok(kind, coefficients[0], coefficients[-1]):
                    return proof_payload(
                        "ambiguous", lo=lo, hi=hi,
                        reason="single-root-bracket-has-wrong-orientation",
                        stats=stats,
                    )
                return proof_payload(
                    "root", lo=lo, hi=hi,
                    reason="one-Bernstein-variation-oriented-bracket",
                    stats=stats,
                )

        if depth >= max_depth:
            return proof_payload(
                "ambiguous", lo=lo, hi=hi,
                reason="subdivision-budget-exhausted", stats=stats,
            )

        stats.subdivided += 1
        midpoint = (lo + hi) / 2
        left_coefficients, right_coefficients = split_bernstein(coefficients)
        left = visit(left_coefficients, lo, midpoint, depth + 1)
        if left["status"] != "none":
            return left
        return visit(right_coefficients, midpoint, hi, depth + 1)

    result = visit(bernstein, Fraction(0), Fraction(1), 0)
    result["degree"] = len(polynomial) - 1
    result["bernsteinDegree"] = POLYNOMIAL_DEGREE
    result["powerCoefficientSHA256"] = canonical_sha256([
        [str(value.numerator), str(value.denominator)] for value in polynomial
    ])
    return result


def interval_bounds(result: dict[str, Any]) -> tuple[Fraction, Fraction]:
    interval = result.get("interval")
    if result.get("status") != "root" or not isinstance(interval, dict):
        raise ValidationError("root interval requested from non-root proof")
    return (
        Fraction(int(interval["lo"]["numerator"]), int(interval["lo"]["denominator"])),
        Fraction(int(interval["hi"]["numerator"]), int(interval["hi"]["denominator"])),
    )


def certify_segment(
    segment: HermiteSegment, *,
    target_width: Fraction = DEFAULT_TARGET_WIDTH,
    max_depth: int = DEFAULT_MAX_DEPTH,
    spherical_mutation: bool = False,
) -> dict[str, Any]:
    if not (
        segment.horizon_radius > 0
        and segment.escape_radius > segment.horizon_radius
    ):
        return {
            "status": "invalid",
            "eventKind": None,
            "reason": "invalid-radial-surface-order",
            "candidates": {},
        }
    position = segment_polynomials(segment)
    horizon_polynomial = fixed_r_polynomial(
        position, segment.spin, segment.horizon_radius,
        spherical_mutation=spherical_mutation,
    )
    escape_polynomial = fixed_r_polynomial(
        position, segment.spin, segment.escape_radius,
        spherical_mutation=spherical_mutation,
    )
    horizon = certify_first_root(
        horizon_polynomial, HORIZON,
        target_width=target_width, max_depth=max_depth,
    )
    escape = certify_first_root(
        escape_polynomial, ESCAPE,
        target_width=target_width, max_depth=max_depth,
    )
    candidates = {HORIZON: horizon, ESCAPE: escape}
    if any(value["status"] in ("ambiguous", "invalid")
           for value in candidates.values()):
        status = "ambiguous" if any(
            value["status"] == "ambiguous" for value in candidates.values()
        ) else "invalid"
        return {
            "status": status,
            "eventKind": None,
            "reason": "candidate-proof-did-not-close",
            "candidates": candidates,
        }
    roots = [kind for kind, value in candidates.items()
             if value["status"] == "root"]
    if not roots:
        return {
            "status": "none", "eventKind": None,
            "reason": "both-surfaces-certified-root-free",
            "candidates": candidates,
        }
    if len(roots) == 1:
        return {
            "status": "event", "eventKind": roots[0],
            "reason": "only-certified-surface-root",
            "candidates": candidates,
        }
    horizon_interval = interval_bounds(horizon)
    escape_interval = interval_bounds(escape)
    if horizon_interval[1] < escape_interval[0]:
        selected = HORIZON
    elif escape_interval[1] < horizon_interval[0]:
        selected = ESCAPE
    else:
        return {
            "status": "ambiguous", "eventKind": None,
            "reason": "surface-root-intervals-overlap",
            "candidates": candidates,
        }
    return {
        "status": "event", "eventKind": selected,
        "reason": "disjoint-certified-affine-order",
        "candidates": candidates,
    }


def power_to_segment(
    identifier: str, category: str,
    coordinates: Sequence[Sequence[int | Fraction]], *,
    spin: int | Fraction, horizon: int | Fraction,
    escape: int | Fraction, expected: str,
) -> HermiteSegment:
    polynomials = tuple(trim(qvec(values)) for values in coordinates)
    if len(polynomials) != 3 or any(len(poly) > 4 for poly in polynomials):
        raise ValidationError("synthetic path must have three cubic coordinates")
    derivative = tuple(poly_derivative(poly) for poly in polynomials)
    zero = Fraction(0)
    one = Fraction(1)
    return HermiteSegment(
        identifier=identifier,
        category=category,
        position0=tuple(poly_eval(poly, zero) for poly in polynomials),
        position1=tuple(poly_eval(poly, one) for poly in polynomials),
        derivative0=tuple(poly_eval(poly, zero) for poly in derivative),
        derivative1=tuple(poly_eval(poly, one) for poly in derivative),
        spin=q(spin), horizon_radius=q(horizon), escape_radius=q(escape),
        expected=expected,
    )


def make_synthetic_segments() -> list[HermiteSegment]:
    hidden = poly_mul(
        (Fraction(-1, 5), 1),
        (Fraction(-23, 100), 1),
    )
    hidden_x = poly_add((Fraction(2),), poly_scale(hidden, Fraction(5)))
    return [
        power_to_segment(
            "hidden-double-horizon-between-eight-samples", "hidden-double",
            (hidden_x, (0,), (0,)), spin=0, horizon=2, escape=10,
            expected=HORIZON,
        ),
        power_to_segment(
            "escape-before-horizon-affine-order", "competing-surfaces",
            ((4, 20, -30), (0,), (0,)), spin=0, horizon=2, escape=6,
            expected=ESCAPE,
        ),
        power_to_segment(
            "oblate-offaxis-infall-positive-spin", "oblate-signed-spin",
            ((Fraction(12, 5), Fraction(-9, 5)),
             (Fraction(9, 25),),
             (Fraction(16, 5), Fraction(-12, 5))),
            spin=Fraction(3, 5), horizon=2, escape=8,
            expected=HORIZON,
        ),
        power_to_segment(
            "oblate-offaxis-infall-negative-spin", "oblate-signed-spin",
            ((Fraction(12, 5), Fraction(-9, 5)),
             (Fraction(-9, 25),),
             (Fraction(16, 5), Fraction(-12, 5))),
            spin=Fraction(-3, 5), horizon=2, escape=8,
            expected=HORIZON,
        ),
        power_to_segment(
            "curved-certified-no-event", "no-event",
            ((4, Fraction(1, 5), Fraction(-1, 20)),
             (1, Fraction(1, 10)),
             (Fraction(1, 2), Fraction(-1, 20))),
            spin=Fraction(4, 5), horizon=2, escape=10,
            expected="none",
        ),
        power_to_segment(
            "exact-right-endpoint-horizon", "half-open-endpoint",
            ((3, -1), (0,), (0,)), spin=0, horizon=2, escape=10,
            expected=HORIZON,
        ),
    ]


def make_ambiguous_segments() -> list[HermiteSegment]:
    tangent = poly_add(
        (Fraction(2),),
        poly_mul((Fraction(-1, 3), 1), (Fraction(-1, 3), 1)),
    )
    dyadic_tangent = poly_add(
        (Fraction(2),),
        poly_mul((Fraction(-1, 2), 1), (Fraction(-1, 2), 1)),
    )
    return [
        power_to_segment(
            "tangent-horizon-must-fail-closed", "ambiguity",
            (tangent, (0,), (0,)), spin=0, horizon=2, escape=10,
            expected="ambiguous",
        ),
        power_to_segment(
            "identically-on-horizon-must-fail-closed", "ambiguity",
            ((2,), (0,), (0,)), spin=0, horizon=2, escape=10,
            expected="ambiguous",
        ),
        power_to_segment(
            "dyadic-double-horizon-must-fail-closed", "ambiguity",
            (dyadic_tangent, (0,), (0,)), spin=0, horizon=2, escape=10,
            expected="ambiguous",
        ),
        power_to_segment(
            "initial-on-horizon-is-invalid", "invalid-domain",
            ((2, 1), (0,), (0,)), spin=0, horizon=2, escape=10,
            expected="invalid",
        ),
        power_to_segment(
            "negative-horizon-radius-is-invalid", "invalid-domain",
            ((3, -2), (0,), (0,)), spin=0, horizon=-2, escape=10,
            expected="invalid",
        ),
        power_to_segment(
            "reversed-radial-surfaces-are-invalid", "invalid-domain",
            ((3, -2), (0,), (0,)), spin=0, horizon=4, escape=3,
            expected="invalid",
        ),
    ]


def segment_from_geodesic_step(
    identifier: str, spin: float, state0: ksref.State8,
    state1: ksref.State8, step: float, horizon: float,
) -> HermiteSegment:
    rhs0 = ksref.hamiltonian_rhs(state0, spin)
    rhs1 = ksref.hamiltonian_rhs(state1, spin)
    return HermiteSegment(
        identifier=identifier,
        category="cartesian-ks-dp5-hermite",
        position0=qvec(state0[1:4]),  # type: ignore[arg-type]
        position1=qvec(state1[1:4]),  # type: ignore[arg-type]
        derivative0=qvec(step * rhs0[index] for index in range(1, 4)),  # type: ignore[arg-type]
        derivative1=qvec(step * rhs1[index] for index in range(1, 4)),  # type: ignore[arg-type]
        spin=q(spin), horizon_radius=q(horizon), escape_radius=q(20.0),
        expected=HORIZON,
    )


def geodesic_horizon_event(spin: float, step: float) -> dict[str, Any]:
    horizon = 1.0 + math.sqrt(max(0.0, 1.0 - spin * spin))
    state = ksref.horizon_event_fixture(spin)
    affine = 0.0
    for index in range(math.ceil(4.0 / step)):
        state1 = ksref.dp5_step(state, step, spin)
        segment = segment_from_geodesic_step(
            f"geodesic-a{spin:+.3f}-h{step:.9g}-step{index}",
            spin, state, state1, step, horizon,
        )
        proof = certify_segment(segment)
        if proof["status"] == "ambiguous" or proof["status"] == "invalid":
            raise ValidationError(
                f"geodesic Hermite event proof failed closed before event: "
                f"a={spin} h={step} index={index} status={proof['status']}"
            )
        if proof["status"] == "event":
            if proof["eventKind"] != HORIZON:
                raise ValidationError("capture fixture selected non-horizon event")
            lo, hi = interval_bounds(proof["candidates"][HORIZON])
            midpoint = (lo + hi) / 2
            position = segment_polynomials(segment)
            point = tuple(float(poly_eval(poly, midpoint)) for poly in position)
            event_radius = ksref.ks_geometry(*point, spin).r
            return {
                "spin": spin,
                "step": step,
                "parentIndex": index,
                "parentAffine": affine,
                "fractionLo": float(lo),
                "fractionHi": float(hi),
                "fractionWidth": float(hi - lo),
                "affineLo": affine + step * float(lo),
                "affineHi": affine + step * float(hi),
                "affineMid": affine + step * float(midpoint),
                "eventRadiusAbs": abs(event_radius - horizon),
                "proof": proof,
            }
        state = state1
        affine += step
    raise ValidationError(f"no certified horizon event for a={spin} h={step}")


def evaluate_synthetic() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    for segment in make_synthetic_segments():
        result = certify_segment(segment)
        passed = (
            (segment.expected == "none" and result["status"] == "none")
            or (result["status"] == "event"
                and result["eventKind"] == segment.expected)
        )
        analytic_error = 0.0
        if segment.identifier.startswith("hidden-double"):
            lo, hi = interval_bounds(result["candidates"][HORIZON])
            analytic_error = max(abs(float(lo - Fraction(1, 5))),
                                 abs(float(hi - Fraction(1, 5))))
            passed = passed and lo <= Fraction(1, 5) <= hi
        if segment.identifier.startswith("oblate-offaxis"):
            lo, hi = interval_bounds(result["candidates"][HORIZON])
            analytic_error = max(abs(float(lo - Fraction(2, 3))),
                                 abs(float(hi - Fraction(2, 3))))
            passed = passed and lo <= Fraction(2, 3) <= hi
        rows.append({
            "id": segment.identifier,
            "category": segment.category,
            "spin": float(segment.spin),
            "expected": segment.expected,
            "result": result,
            "analyticRootEnclosureAbs": analytic_error,
            "passed": passed and analytic_error <= THRESHOLDS["analyticRootAbs"],
        })

    ambiguity_rows: list[dict[str, Any]] = []
    for segment in make_ambiguous_segments():
        result = certify_segment(segment)
        expected_status = segment.expected
        ambiguity_rows.append({
            "id": segment.identifier,
            "expected": expected_status,
            "observed": result["status"],
            "result": result,
            "passed": result["status"] == expected_status,
        })
    hidden = make_synthetic_segments()[0]
    budget_result = certify_segment(
        hidden, target_width=Fraction(1, 1 << 42), max_depth=2,
    )
    ambiguity_rows.append({
        "id": "insufficient-subdivision-budget-must-fail-closed",
        "expected": "ambiguous",
        "observed": budget_result["status"],
        "result": budget_result,
        "passed": budget_result["status"] == "ambiguous",
    })
    return rows, ambiguity_rows


def evaluate_bernstein_identity(segments: Sequence[HermiteSegment]) -> dict[str, Any]:
    samples = (
        Fraction(0), Fraction(1, 11), Fraction(1, 7), Fraction(1, 3),
        Fraction(1, 2), Fraction(11, 13), Fraction(1),
    )
    comparisons = 0
    maximum_abs = Fraction(0)
    coefficient_comparisons = 0
    coefficient_maximum_abs = Fraction(0)
    for segment in segments:
        position = segment_polynomials(segment)
        for radius in (segment.horizon_radius, segment.escape_radius):
            polynomial = fixed_r_polynomial(position, segment.spin, radius)
            bernstein = power_to_bernstein(polynomial)
            reconstructed = bernstein_to_power(bernstein)
            padded = tuple(
                polynomial[index] if index < len(polynomial) else Fraction(0)
                for index in range(POLYNOMIAL_DEGREE + 1)
            )
            for expected, actual in zip(padded, reconstructed, strict=True):
                coefficient_maximum_abs = max(
                    coefficient_maximum_abs, abs(expected - actual)
                )
                coefficient_comparisons += 1
            for sample in samples:
                difference = abs(
                    poly_eval(polynomial, sample)
                    - bernstein_eval(bernstein, sample)
                )
                maximum_abs = max(maximum_abs, difference)
                comparisons += 1
    return {
        "coefficientComparisonCount": coefficient_comparisons,
        "coefficientMaximumExactRationalAbs": q_record(
            coefficient_maximum_abs
        ),
        "comparisonCount": comparisons,
        "maximumExactRationalAbs": q_record(maximum_abs),
        "passed": coefficient_maximum_abs == 0 and maximum_abs == 0,
    }


def uniform_scan_first(polynomial: Polynomial, kind: str, intervals: int) -> float | None:
    previous = poly_eval(polynomial, Fraction(0))
    for index in range(1, intervals + 1):
        fraction = Fraction(index, intervals)
        current = poly_eval(polynomial, fraction)
        if orientation_ok(kind, previous, current):
            return float(fraction)
        previous = current
    return None


def linearized_segment(segment: HermiteSegment) -> HermiteSegment:
    chord = tuple(segment.position1[axis] - segment.position0[axis]
                  for axis in range(3))
    return HermiteSegment(
        **{**segment.__dict__, "derivative0": chord, "derivative1": chord}
    )


def evaluate_counterexamples() -> list[dict[str, Any]]:
    synthetic = {segment.identifier: segment for segment in make_synthetic_segments()}
    hidden = synthetic["hidden-double-horizon-between-eight-samples"]
    hidden_poly = fixed_r_polynomial(
        segment_polynomials(hidden), hidden.spin, hidden.horizon_radius
    )
    uniform = uniform_scan_first(hidden_poly, HORIZON, 8)
    correct_hidden = certify_segment(hidden)

    competing = synthetic["escape-before-horizon-affine-order"]
    competing_result = certify_segment(competing)
    horizon_root = competing_result["candidates"][HORIZON]["status"] == "root"
    escape_root = competing_result["candidates"][ESCAPE]["status"] == "root"

    oblate = synthetic["oblate-offaxis-infall-positive-spin"]
    oblate_correct = certify_segment(oblate)
    oblate_sphere = certify_segment(oblate, spherical_mutation=True)
    correct_interval = interval_bounds(oblate_correct["candidates"][HORIZON])
    sphere_interval = interval_bounds(oblate_sphere["candidates"][HORIZON])
    sphere_disjoint = (
        correct_interval[1] < sphere_interval[0]
        or sphere_interval[1] < correct_interval[0]
    )

    linear = certify_segment(linearized_segment(hidden))
    tangent = make_ambiguous_segments()[0]
    tangent_poly = fixed_r_polynomial(
        segment_polynomials(tangent), tangent.spin, tangent.horizon_radius
    )
    tangent_scan = uniform_scan_first(tangent_poly, HORIZON, 64)

    return [
        {
            "id": "bounded-uniform-scan-misses-hidden-double-crossing",
            "counterexampleObserved": uniform,
            "referenceEvent": correct_hidden["eventKind"],
            "rejected": uniform is None and correct_hidden["eventKind"] == HORIZON,
        },
        {
            "id": "fixed-horizon-priority-violates-affine-order",
            "counterexampleEvent": HORIZON if horizon_root else None,
            "referenceEvent": competing_result["eventKind"],
            "bothCandidates": horizon_root and escape_root,
            "rejected": (horizon_root and escape_root
                         and competing_result["eventKind"] == ESCAPE),
        },
        {
            "id": "euclidean-sphere-drops-kerr-oblate-term",
            "counterexampleEvent": oblate_sphere["eventKind"],
            "referenceEvent": oblate_correct["eventKind"],
            "certifiedIntervalsDisjoint": sphere_disjoint,
            "rejected": sphere_disjoint,
        },
        {
            "id": "linear-chord-erases-hermite-hidden-crossing",
            "counterexampleStatus": linear["status"],
            "referenceEvent": correct_hidden["eventKind"],
            "rejected": linear["status"] == "none",
        },
        {
            "id": "zero-sign-change-tangent-treated-as-root-free",
            "counterexampleObserved": tangent_scan,
            "referenceStatus": certify_segment(tangent)["status"],
            "rejected": tangent_scan is None
            and certify_segment(tangent)["status"] == "ambiguous",
        },
    ]


def evaluate_isolation_convergence() -> dict[str, Any]:
    hidden = make_synthetic_segments()[0]
    widths = (Fraction(1, 1 << 18), Fraction(1, 1 << 30), Fraction(1, 1 << 42))
    rows: list[dict[str, Any]] = []
    previous: tuple[Fraction, Fraction] | None = None
    nested = True
    for target in widths:
        result = certify_segment(hidden, target_width=target)
        interval = interval_bounds(result["candidates"][HORIZON])
        if previous is not None:
            nested = nested and previous[0] <= interval[0] <= interval[1] <= previous[1]
        previous = interval
        rows.append({
            "targetWidth": float(target),
            "lo": float(interval[0]),
            "hi": float(interval[1]),
            "observedWidth": float(interval[1] - interval[0]),
            "containsAnalyticRoot": interval[0] <= Fraction(1, 5) <= interval[1],
        })
    passed = nested and all(
        row["observedWidth"] <= row["targetWidth"]
        and row["containsAnalyticRoot"] for row in rows
    )
    return {"rows": rows, "nested": nested, "passed": passed}


def evaluate_geodesic_convergence() -> dict[str, Any]:
    base_step = 0.071
    spin = 0.9
    rows = [geodesic_horizon_event(spin, base_step / (2 ** level))
            for level in range(5)]
    differences = [
        abs(rows[index]["affineMid"] - rows[index + 1]["affineMid"])
        for index in range(len(rows) - 1)
    ]
    orders = [
        math.log(differences[index] / differences[index + 1], 2.0)
        if differences[index] > 0 and differences[index + 1] > 0
        else math.inf
        for index in range(len(differences) - 1)
    ]
    finite_orders = [value for value in orders if math.isfinite(value)]
    minimum_tail_order = min(finite_orders[-2:]) if finite_orders else 0.0
    finest_pair = differences[-1]
    passed = (
        finest_pair <= THRESHOLDS["geodesicFinestPairAbs"]
        and minimum_tail_order >= THRESHOLDS["geodesicMinimumObservedOrder"]
        and all(row["fractionWidth"] <= THRESHOLDS["fractionBracketWidth"]
                for row in rows)
    )
    return {
        "spin": spin,
        "rows": rows,
        "successiveAffineMidAbs": differences,
        "observedOrders": orders,
        "minimumTailObservedOrder": minimum_tail_order,
        "finestPairAbs": finest_pair,
        "passed": passed,
    }


def evaluate_signed_spin_geodesics() -> list[dict[str, Any]]:
    return [geodesic_horizon_event(spin, 0.071) for spin in ksref.SPINS]


def main() -> int:
    arguments = parse_args()
    out_dir = arguments.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not CONTRACT.is_file():
        raise ValidationError(f"missing required contract: {CONTRACT}")

    synthetic, ambiguity = evaluate_synthetic()
    all_segments = make_synthetic_segments() + make_ambiguous_segments()
    bernstein_identity = evaluate_bernstein_identity(all_segments)
    isolation_convergence = evaluate_isolation_convergence()
    geodesic_convergence = evaluate_geodesic_convergence()
    signed_spin_geodesics = evaluate_signed_spin_geodesics()
    counterexamples = evaluate_counterexamples()
    counterexamples_rejected = sum(
        bool(row["rejected"]) for row in counterexamples
    )

    checks = {
        "powerToBernsteinIdentityExact": bernstein_identity["passed"],
        "syntheticEarliestAndNoEvent": all(row["passed"] for row in synthetic),
        "ambiguousAndInvalidFailClosed": all(row["passed"] for row in ambiguity),
        "isolationBracketsConvergeAndNest": isolation_convergence["passed"],
        "dp5HermiteEventConvergence": geodesic_convergence["passed"],
        "signedSpinGeodesicHermiteEvents": (
            len(signed_spin_geodesics) == len(ksref.SPINS)
            and all(row["eventRadiusAbs"] <= 2.0e-10
                    and row["fractionWidth"] <= THRESHOLDS["fractionBracketWidth"]
                    for row in signed_spin_geodesics)
        ),
        "counterexamplePoliciesRejected": counterexamples_rejected >= int(
            THRESHOLDS["minimumCounterexamplesRejected"]
        ),
    }
    passed = all(checks.values())

    report: dict[str, Any] = {
        "schema": "kerrKSHermiteEarliestEventValidationV1",
        "passed": passed,
        "scope": {
            "status": "PASS-SCOPED" if passed else "FAIL",
            "certifiedObject": (
                "fixed-r roots of the declared exact-binary64 cubic-Hermite "
                "Cartesian-position interpolant"
            ),
            "exactContinuumGeodesicCertified": False,
            "productionMetalImplemented": False,
            "productionCutover": False,
            "scientificPromotion": False,
            "momentumReconstructedFromCarterData": False,
            "nullProjectionUsed": False,
        },
        "contract": {
            "polynomial": (
                "R^4+a^2 R^2-R^2(x^2+y^2+z^2)-a^2 z^2"
            ),
            "maximumDegree": POLYNOMIAL_DEGREE,
            "arithmetic": "Python Fraction exact rational arithmetic",
            "rootTheorem": (
                "Bernstein sign variation with exact de Casteljau bisection"
            ),
            "ownership": "(left,right]",
            "candidateOrdering": "disjoint certified affine intervals only",
            "ambiguousPolicy": "fail-closed",
        },
        "thresholds": THRESHOLDS,
        "checks": checks,
        "metrics": {
            "syntheticCount": len(synthetic),
            "ambiguityControlCount": len(ambiguity),
            "signedSpinGeodesicCount": len(signed_spin_geodesics),
            "counterexampleCount": len(counterexamples),
            "counterexamplesRejected": counterexamples_rejected,
            "maximumSignedSpinEventRadiusAbs": max(
                row["eventRadiusAbs"] for row in signed_spin_geodesics
            ),
            "maximumSignedSpinFractionWidth": max(
                row["fractionWidth"] for row in signed_spin_geodesics
            ),
            "geodesicMinimumTailObservedOrder": (
                geodesic_convergence["minimumTailObservedOrder"]
            ),
            "geodesicFinestPairAbs": geodesic_convergence["finestPairAbs"],
        },
        "details": {
            "bernsteinIdentity": bernstein_identity,
            "synthetic": synthetic,
            "ambiguity": ambiguity,
            "isolationConvergence": isolation_convergence,
            "geodesicConvergence": geodesic_convergence,
            "signedSpinGeodesics": signed_spin_geodesics,
            "counterexamples": counterexamples,
        },
        "provenance": {
            "script": str(SCRIPT),
            "scriptSHA256": sha256_file(SCRIPT),
            "contract": str(CONTRACT),
            "contractSHA256": sha256_file(CONTRACT),
            "ksReference": str(KS_REFERENCE),
            "ksReferenceSHA256": sha256_file(KS_REFERENCE),
            "trajectoryValidator": str(TRAJECTORY_VALIDATOR),
            "trajectoryValidatorSHA256": sha256_file(TRAJECTORY_VALIDATOR),
            "python": sys.version,
        },
        "limitations": [
            "The certificate is exact for one supplied cubic Hermite position interpolant, not for the continuum geodesic between accepted endpoints.",
            "Endpoint positions and derivatives originating in binary64 are treated as their exact represented rational values; this is not a floating-point roundoff enclosure for a future Metal implementation.",
            "Momentum, null-Hamiltonian drift, source/disk intersections, radiative transfer, and multi-step production event commitment remain outside this validator.",
            "Tangencies, repeated roots, exhausted subdivision, and overlapping surface brackets intentionally fail closed instead of being classified.",
            "The signed-spin DP5 corpus is an internal equation mirror, not an external SIM5, Gyoto, Blacklight, or grtrans comparison.",
            "The five rejected alternatives are analytic policy counterexamples, not compiled source mutants.",
        ],
    }
    report["contentSHA256"] = canonical_sha256({
        key: value for key, value in report.items() if key != "contentSHA256"
    })
    output = out_dir / "validation.json"
    atomic_json(output, report)
    print(json.dumps({
        "passed": passed,
        "report": str(output),
        "reportSHA256": sha256_file(output),
        "checksPassed": sum(checks.values()),
        "checksTotal": len(checks),
        "counterexamplesRejected": counterexamples_rejected,
        "counterexamplesTotal": len(counterexamples),
    }, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
