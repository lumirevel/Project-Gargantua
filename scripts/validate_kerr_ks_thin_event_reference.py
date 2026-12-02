#!/usr/bin/env python3
"""Exact reference for Cartesian-KS horizon/escape/razor-thin events.

This validation-only oracle extends the frozen radial Hermite v1 contract
without changing it.  All declared exact-rational fixture values remain exact
Fractions.  It enumerates every simple z(s)=0 root of a cubic Hermite position
interpolant, proves annulus support with the oblate fixed-r polynomial over the
complete root bracket, and orders disk/horizon/escape candidates only by
disjoint affine intervals.

The script is not a production renderer and does not model continuum-geodesic
error or Metal roundoff.  The companion actual-Metal validator supplies the
binary32 outward-enclosure and direct fractional-DP5 evidence.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Iterable, Sequence

import validate_kerr_ks_hermite_earliest_event as radial


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
CONTRACT = ROOT / "docs" / "realism" / "kerr_ks_thin_event_certificate_v1.md"
RADIAL_CONTRACT = (
    ROOT / "docs" / "realism" / "kerr_ks_hermite_event_contract_v1.md"
)
RADIAL_VALIDATOR = ROOT / "scripts" / "validate_kerr_ks_hermite_earliest_event.py"
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ks_thin_event_reference")

RADIAL_CONTRACT_SHA256 = (
    "65b531b0115971cf7c860c6ab6ddf54dd5ef7cc1fdb2465bcc9f099a406d847d"
)
RADIAL_VALIDATOR_SHA256 = (
    "839b0ba5b6859fb8bb0e26120e4663034260e61fa371c156b853b6af276025f7"
)

TARGET_DEPTH = 42
MAX_DEPTH = 48
TARGET_WIDTH = Fraction(1, 1 << TARGET_DEPTH)

NONE = "none"
EVENT = "event"
AMBIGUOUS = "ambiguous"
INVALID = "invalid"
HORIZON = "horizon"
ESCAPE = "escape"
DISK = "disk"


class ValidationError(RuntimeError):
    pass


Polynomial = tuple[Fraction, ...]
VectorPolynomial = tuple[Polynomial, Polynomial, Polynomial]


@dataclass(frozen=True)
class ThinFixture:
    identifier: str
    position0: tuple[Fraction, Fraction, Fraction]
    position1: tuple[Fraction, Fraction, Fraction]
    derivative0: tuple[Fraction, Fraction, Fraction]
    derivative1: tuple[Fraction, Fraction, Fraction]
    spin: Fraction
    horizon_radius: Fraction
    escape_radius: Fraction
    disk_inner: Fraction
    disk_outer: Fraction
    enable_horizon: bool
    enable_escape: bool
    enable_disk: bool
    expected_status: str
    expected_kind: str | None
    expected_disk_roots: int | None = None


@dataclass(frozen=True)
class RootBracket:
    lo: Fraction
    hi: Fraction
    numerator: int
    depth: int
    point: bool = False


@dataclass
class RootStats:
    visited: int = 0
    subdivided: int = 0
    maximum_depth: int = 0
    maximum_variation: int = 0
    endpoint_roots: int = 0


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


def trim(poly: Sequence[Fraction]) -> Polynomial:
    values = list(poly)
    while len(values) > 1 and values[-1] == 0:
        values.pop()
    return tuple(values)


def pad(poly: Polynomial, degree: int) -> Polynomial:
    if len(poly) > degree + 1:
        raise ValidationError(f"polynomial degree exceeds {degree}")
    return tuple(poly) + (Fraction(0),) * (degree + 1 - len(poly))


def poly_eval(poly: Polynomial, value: Fraction) -> Fraction:
    result = Fraction(0)
    for coefficient in reversed(poly):
        result = result * value + coefficient
    return result


def poly_derivative(poly: Polynomial) -> Polynomial:
    if len(poly) <= 1:
        return (Fraction(0),)
    return trim(tuple(
        index * poly[index] for index in range(1, len(poly))
    ))


def poly_neg(poly: Polynomial) -> Polynomial:
    return tuple(-value for value in poly)


def power_to_bernstein(poly: Polynomial, degree: int) -> Polynomial:
    power = pad(poly, degree)
    values: list[Fraction] = []
    for j in range(degree + 1):
        value = Fraction(0)
        for k in range(j + 1):
            value += (
                Fraction(math.comb(j, k), math.comb(degree, k)) * power[k]
            )
        values.append(value)
    return tuple(values)


def split_bernstein(coefficients: Polynomial) -> tuple[Polynomial, Polynomial]:
    levels = [list(coefficients)]
    while len(levels[-1]) > 1:
        previous = levels[-1]
        levels.append([
            (previous[index] + previous[index + 1]) / 2
            for index in range(len(previous) - 1)
        ])
    return (
        tuple(level[0] for level in levels),
        tuple(level[-1] for level in reversed(levels)),
    )


def sign(value: Fraction) -> int:
    return 1 if value > 0 else -1 if value < 0 else 0


def variations(values: Iterable[Fraction]) -> int:
    signs = [sign(value) for value in values if value != 0]
    return sum(
        signs[index] != signs[index - 1]
        for index in range(1, len(signs))
    )


def orientation_ok(kind: str, left: Fraction, right: Fraction) -> bool:
    if kind == HORIZON:
        return left < 0 < right
    if kind == ESCAPE:
        return left > 0 > right
    if kind == DISK:
        return left * right < 0
    raise ValidationError(f"unknown event kind: {kind}")


def derivative_ok(kind: str, derivative: Fraction) -> bool:
    if kind == HORIZON:
        return derivative > 0
    if kind == ESCAPE:
        return derivative < 0
    if kind == DISK:
        return derivative != 0
    raise ValidationError(f"unknown event kind: {kind}")


def isolate_all_roots(
    polynomial: Polynomial,
    degree: int,
    kind: str,
    *,
    target_width: Fraction = TARGET_WIDTH,
    max_depth: int = MAX_DEPTH,
    node_budget: int = 16384,
    stop_after_first: bool = False,
) -> dict[str, Any]:
    """Enumerate all certifiable simple roots under half-open ownership."""

    coefficients = power_to_bernstein(polynomial, degree)
    stats = RootStats()
    roots: list[RootBracket] = []
    ambiguous_reason: str | None = None

    if all(value == 0 for value in coefficients):
        return {
            "status": AMBIGUOUS,
            "reason": "identically-zero-polynomial",
            "roots": roots,
            "stats": stats,
        }

    stack: list[tuple[Polynomial, int, int]] = [(coefficients, 0, 0)]
    while stack:
        node, numerator, depth = stack.pop()
        stats.visited += 1
        stats.maximum_depth = max(stats.maximum_depth, depth)
        if stats.visited > node_budget:
            ambiguous_reason = "node-budget-exhausted"
            break

        if all(value == 0 for value in node):
            ambiguous_reason = "subinterval-identically-zero"
            break

        count = variations(node)
        stats.maximum_variation = max(stats.maximum_variation, count)
        right = node[-1]
        if count == 0 and right != 0:
            continue

        if count == 0 and right == 0:
            local_derivative = degree * (node[-1] - node[-2])
            if local_derivative == 0 or not derivative_ok(
                kind, local_derivative
            ):
                ambiguous_reason = "endpoint-tangent-or-wrong-orientation"
                break
            stats.endpoint_roots += 1
            point_numerator = numerator + 1
            point = Fraction(point_numerator, 1 << depth)
            roots.append(RootBracket(
                point, point, point_numerator, depth, True
            ))
            if stop_after_first:
                break
            continue

        lo = Fraction(numerator, 1 << depth)
        hi = Fraction(numerator + 1, 1 << depth)
        if (
            count == 1
            and hi - lo <= target_width
            and node[0] != 0
            and right != 0
        ):
            if not orientation_ok(kind, node[0], right):
                ambiguous_reason = "single-root-wrong-orientation"
                break
            roots.append(RootBracket(lo, hi, numerator, depth))
            if stop_after_first:
                break
            continue

        if depth >= max_depth:
            ambiguous_reason = "subdivision-budget-exhausted"
            break

        stats.subdivided += 1
        left, right_coefficients = split_bernstein(node)
        # LIFO: push right first so the proof visits affine-left first.
        stack.append((right_coefficients, numerator * 2 + 1, depth + 1))
        stack.append((left, numerator * 2, depth + 1))

    roots.sort(key=lambda root: (root.lo, root.hi))
    return {
        "status": AMBIGUOUS if ambiguous_reason else (
            EVENT if roots else NONE
        ),
        "reason": ambiguous_reason or (
            "all-simple-roots-certified" if roots else "root-free"
        ),
        "roots": roots,
        "stats": stats,
    }


def affine_compose(
    polynomial: Polynomial, lo: Fraction, hi: Fraction
) -> Polynomial:
    """Return p(lo + (hi-lo)t) in the power basis."""

    width = hi - lo
    result = [Fraction(0)] * len(polynomial)
    for k, coefficient in enumerate(polynomial):
        for j in range(k + 1):
            result[j] += (
                coefficient
                * math.comb(k, j)
                * lo ** (k - j)
                * width ** j
            )
    return trim(tuple(result))


def strict_sign_over_bracket(
    polynomial: Polynomial, bracket: RootBracket, wanted: int
) -> bool:
    if bracket.lo == bracket.hi:
        return sign(poly_eval(polynomial, bracket.lo)) == wanted
    restricted = affine_compose(polynomial, bracket.lo, bracket.hi)
    coefficients = power_to_bernstein(restricted, 6)
    return all(sign(value) == wanted for value in coefficients)


def classify_disk_support(
    inner_polynomial: Polynomial,
    outer_polynomial: Polynomial,
    bracket: RootBracket,
) -> str:
    inside = (
        strict_sign_over_bracket(inner_polynomial, bracket, -1)
        and strict_sign_over_bracket(outer_polynomial, bracket, 1)
    )
    if inside:
        return "inside"
    inside_inner_hole = strict_sign_over_bracket(
        inner_polynomial, bracket, 1
    )
    outside_outer_edge = strict_sign_over_bracket(
        outer_polynomial, bracket, -1
    )
    if inside_inner_hole or outside_outer_edge:
        return "outside"
    return AMBIGUOUS


def poly_divrem(a: Polynomial, b: Polynomial) -> tuple[Polynomial, Polynomial]:
    dividend = list(trim(a))
    divisor = trim(b)
    if all(value == 0 for value in divisor):
        raise ValidationError("division by zero polynomial")
    if len(dividend) < len(divisor):
        return (Fraction(0),), tuple(dividend)
    quotient = [Fraction(0)] * (len(dividend) - len(divisor) + 1)
    while len(dividend) >= len(divisor) and any(dividend):
        offset = len(dividend) - len(divisor)
        factor = dividend[-1] / divisor[-1]
        quotient[offset] = factor
        for index, value in enumerate(divisor):
            dividend[offset + index] -= factor * value
        while len(dividend) > 1 and dividend[-1] == 0:
            dividend.pop()
    return trim(tuple(quotient)), trim(tuple(dividend))


def sturm_sequence(poly: Polynomial) -> list[Polynomial]:
    sequence = [trim(poly), poly_derivative(poly)]
    if all(value == 0 for value in sequence[1]):
        return sequence[:1]
    while True:
        _, remainder = poly_divrem(sequence[-2], sequence[-1])
        if all(value == 0 for value in remainder):
            break
        sequence.append(poly_neg(remainder))
    return sequence


def sturm_variations(sequence: Sequence[Polynomial], value: Fraction) -> int:
    values = [poly_eval(poly, value) for poly in sequence]
    return variations(values)


def sturm_open_root_count(poly: Polynomial) -> int:
    sequence = sturm_sequence(poly)
    if poly_eval(poly, Fraction(0)) == 0 or poly_eval(poly, Fraction(1)) == 0:
        raise ValidationError("Sturm open count requires non-root endpoints")
    return sturm_variations(sequence, Fraction(0)) - sturm_variations(
        sequence, Fraction(1)
    )


def segment_polynomials(fixture: ThinFixture) -> VectorPolynomial:
    return tuple(
        radial.hermite_polynomial(
            fixture.position0[axis],
            fixture.position1[axis],
            fixture.derivative0[axis],
            fixture.derivative1[axis],
        )
        for axis in range(3)
    )  # type: ignore[return-value]


def point_support(
    inner_polynomial: Polynomial,
    outer_polynomial: Polynomial,
    fraction: Fraction,
) -> str:
    inner = poly_eval(inner_polynomial, fraction)
    outer = poly_eval(outer_polynomial, fraction)
    if inner < 0 and outer > 0:
        return "inside"
    if inner > 0 or outer < 0:
        return "outside"
    return AMBIGUOUS


def certify_fixture(fixture: ThinFixture) -> dict[str, Any]:
    position = segment_polynomials(fixture)
    horizon_poly = radial.fixed_r_polynomial(
        position, fixture.spin, fixture.horizon_radius
    )
    escape_poly = radial.fixed_r_polynomial(
        position, fixture.spin, fixture.escape_radius
    )
    inner_poly = radial.fixed_r_polynomial(
        position, fixture.spin, fixture.disk_inner
    )
    outer_poly = radial.fixed_r_polynomial(
        position, fixture.spin, fixture.disk_outer
    )
    z_poly = position[2]

    if fixture.enable_horizon:
        initial = poly_eval(horizon_poly, Fraction(0))
        if initial >= 0:
            return {
                "status": INVALID,
                "kind": None,
                "reason": "initial-horizon-domain",
                "candidates": [],
                "diskRootCount": 0,
            }
    if fixture.enable_escape:
        initial = poly_eval(escape_poly, Fraction(0))
        if initial <= 0:
            return {
                "status": INVALID,
                "kind": None,
                "reason": "initial-escape-domain",
                "candidates": [],
                "diskRootCount": 0,
            }
    if fixture.enable_disk and poly_eval(z_poly, Fraction(0)) == 0:
        support = point_support(inner_poly, outer_poly, Fraction(0))
        if support != "outside":
            return {
                "status": INVALID,
                "kind": None,
                "reason": "initial-disk-surface",
                "candidates": [],
                "diskRootCount": 0,
            }

    candidates: list[tuple[str, RootBracket]] = []
    proof_rows: dict[str, Any] = {}
    if fixture.enable_horizon:
        proof = isolate_all_roots(
            horizon_poly, 6, HORIZON, stop_after_first=True
        )
        proof_rows[HORIZON] = proof
        if proof["status"] == AMBIGUOUS:
            return {
                "status": AMBIGUOUS,
                "kind": None,
                "reason": f"horizon:{proof['reason']}",
                "candidates": [],
                "diskRootCount": 0,
            }
        if proof["roots"]:
            candidates.append((HORIZON, proof["roots"][0]))
    if fixture.enable_escape:
        proof = isolate_all_roots(
            escape_poly, 6, ESCAPE, stop_after_first=True
        )
        proof_rows[ESCAPE] = proof
        if proof["status"] == AMBIGUOUS:
            return {
                "status": AMBIGUOUS,
                "kind": None,
                "reason": f"escape:{proof['reason']}",
                "candidates": [],
                "diskRootCount": 0,
            }
        if proof["roots"]:
            candidates.append((ESCAPE, proof["roots"][0]))

    disk_root_count = 0
    disk_support_rows: list[dict[str, Any]] = []
    if fixture.enable_disk:
        proof = isolate_all_roots(z_poly, 3, DISK)
        proof_rows[DISK] = proof
        if proof["status"] == AMBIGUOUS:
            return {
                "status": AMBIGUOUS,
                "kind": None,
                "reason": f"disk:{proof['reason']}",
                "candidates": [],
                "diskRootCount": len(proof["roots"]),
            }
        disk_root_count = len(proof["roots"])
        for bracket in proof["roots"]:
            support = classify_disk_support(
                inner_poly, outer_poly, bracket
            )
            disk_support_rows.append({
                "bracket": bracket,
                "support": support,
            })
            if support == AMBIGUOUS:
                return {
                    "status": AMBIGUOUS,
                    "kind": None,
                    "reason": "disk-support-overlap",
                    "candidates": [],
                    "diskRootCount": disk_root_count,
                }
            if support == "inside":
                candidates.append((DISK, bracket))

    if not candidates:
        return {
            "status": NONE,
            "kind": None,
            "reason": "all-enabled-surfaces-root-free-or-off-support",
            "candidates": [],
            "diskRootCount": disk_root_count,
            "proofs": proof_rows,
            "diskSupport": disk_support_rows,
        }

    candidates.sort(key=lambda row: (row[1].lo, row[1].hi, row[0]))
    selected_kind, selected = candidates[0]
    if any(selected.hi >= other.lo for _, other in candidates[1:]):
        return {
            "status": AMBIGUOUS,
            "kind": None,
            "reason": "candidate-interval-overlap",
            "candidates": candidates,
            "diskRootCount": disk_root_count,
            "proofs": proof_rows,
            "diskSupport": disk_support_rows,
        }
    return {
        "status": EVENT,
        "kind": selected_kind,
        "reason": "strictly-earliest-disjoint-candidate",
        "selected": selected,
        "candidates": candidates,
        "diskRootCount": disk_root_count,
        "proofs": proof_rows,
        "diskSupport": disk_support_rows,
    }


def q(value: int | float | Fraction) -> Fraction:
    return radial.q(value)


def polynomial_fixture(
    identifier: str,
    x: Sequence[int | float | Fraction],
    y: Sequence[int | float | Fraction],
    z: Sequence[int | float | Fraction],
    *,
    spin: int | float | Fraction,
    horizon: int | float | Fraction,
    escape: int | float | Fraction,
    disk_inner: int | float | Fraction,
    disk_outer: int | float | Fraction,
    expected_status: str,
    expected_kind: str | None,
    enable_horizon: bool = True,
    enable_escape: bool = True,
    enable_disk: bool = True,
    expected_disk_roots: int | None = None,
) -> ThinFixture:
    polynomials = tuple(trim(tuple(q(value) for value in values))
                        for values in (x, y, z))
    if any(len(poly) > 4 for poly in polynomials):
        raise ValidationError("fixture position must be cubic")
    p0 = tuple(poly_eval(poly, Fraction(0)) for poly in polynomials)
    p1 = tuple(poly_eval(poly, Fraction(1)) for poly in polynomials)
    d0 = tuple(
        poly_eval(poly_derivative(poly), Fraction(0))
        for poly in polynomials
    )
    d1 = tuple(
        poly_eval(poly_derivative(poly), Fraction(1))
        for poly in polynomials
    )
    return ThinFixture(
        identifier=identifier,
        position0=p0, position1=p1,
        derivative0=d0, derivative1=d1,
        spin=q(spin), horizon_radius=q(horizon), escape_radius=q(escape),
        disk_inner=q(disk_inner), disk_outer=q(disk_outer),
        enable_horizon=enable_horizon,
        enable_escape=enable_escape,
        enable_disk=enable_disk,
        expected_status=expected_status,
        expected_kind=expected_kind,
        expected_disk_roots=expected_disk_roots,
    )


def multiply_linear_roots(roots: Sequence[Fraction]) -> Polynomial:
    poly: Polynomial = (Fraction(1),)
    for root in roots:
        poly = radial.poly_mul(poly, (-root, Fraction(1)))
    return poly


def make_fixtures() -> list[ThinFixture]:
    triple = multiply_linear_roots((
        Fraction(1, 5), Fraction(1, 2), Fraction(4, 5)
    ))
    two_roots = multiply_linear_roots((Fraction(1, 5), Fraction(3, 5)))
    tangent = multiply_linear_roots((Fraction(1, 2), Fraction(1, 2)))
    close_roots = multiply_linear_roots((
        Fraction(1, 2), Fraction(1, 2) + Fraction(1, 1 << 30)
    ))
    return [
        polynomial_fixture(
            "disk_three_roots", (5,), (0,), triple,
            spin=Fraction(1, 2), horizon=1, escape=9,
            disk_inner=4, disk_outer=6,
            expected_status=EVENT, expected_kind=DISK,
            expected_disk_roots=3,
        ),
        polynomial_fixture(
            "first_disk_root_off_support", (1, 6), (0,), two_roots,
            spin=0, horizon=Fraction(1, 2), escape=10,
            disk_inner=4, disk_outer=5,
            expected_status=EVENT, expected_kind=DISK,
            expected_disk_roots=2,
        ),
        polynomial_fixture(
            "disk_before_horizon", (3, -3), (0,), (-Fraction(1, 2), 1),
            spin=0, horizon=1, escape=10,
            disk_inner=Fraction(7, 5), disk_outer=Fraction(8, 5),
            expected_status=EVENT, expected_kind=DISK,
            expected_disk_roots=1,
        ),
        polynomial_fixture(
            "horizon_before_disk", (3, -3), (0,), (-Fraction(4, 5), 1),
            spin=0, horizon=1, escape=10,
            disk_inner=Fraction(1, 2), disk_outer=Fraction(7, 10),
            expected_status=EVENT, expected_kind=HORIZON,
            expected_disk_roots=1,
        ),
        polynomial_fixture(
            "escape_before_disk", (2, 8), (0,), (-Fraction(9, 10), 1),
            spin=0, horizon=1, escape=8,
            disk_inner=9, disk_outer=Fraction(19, 2),
            expected_status=EVENT, expected_kind=ESCAPE,
            expected_disk_roots=1,
        ),
        polynomial_fixture(
            "signed_oblate_positive", (2,), (0,), (-Fraction(2, 5), 1),
            spin=Fraction(499, 500), horizon=Fraction(1, 2), escape=8,
            disk_inner=Fraction(8, 5), disk_outer=Fraction(19, 10),
            expected_status=EVENT, expected_kind=DISK,
            expected_disk_roots=1,
        ),
        polynomial_fixture(
            "signed_oblate_negative", (2,), (0,), (-Fraction(2, 5), 1),
            spin=-Fraction(499, 500), horizon=Fraction(1, 2), escape=8,
            disk_inner=Fraction(8, 5), disk_outer=Fraction(19, 10),
            expected_status=EVENT, expected_kind=DISK,
            expected_disk_roots=1,
        ),
        polynomial_fixture(
            "disk_root_outside_annulus", (5,), (0,), (-Fraction(1, 2), 1),
            spin=0, horizon=1, escape=9,
            disk_inner=2, disk_outer=3,
            expected_status=NONE, expected_kind=None,
            expected_disk_roots=1,
        ),
        polynomial_fixture(
            "disk_support_boundary_overlap", (2,), (0,),
            (-Fraction(1, 2), 1),
            spin=0, horizon=1, escape=9,
            disk_inner=2, disk_outer=3,
            expected_status=AMBIGUOUS, expected_kind=None,
            expected_disk_roots=1,
        ),
        polynomial_fixture(
            "disk_outer_boundary_overlap", (3,), (0,),
            (-Fraction(1, 2), 1),
            spin=0, horizon=1, escape=9,
            disk_inner=2, disk_outer=3,
            expected_status=AMBIGUOUS, expected_kind=None,
            expected_disk_roots=1,
        ),
        polynomial_fixture(
            "disk_tangent", (2,), (0,), tangent,
            spin=0, horizon=1, escape=9,
            disk_inner=1, disk_outer=3,
            expected_status=AMBIGUOUS, expected_kind=None,
        ),
        polynomial_fixture(
            "initial_disk_surface", (2,), (0,), (0, 1),
            spin=0, horizon=1, escape=9,
            disk_inner=1, disk_outer=3,
            expected_status=INVALID, expected_kind=None,
        ),
        polynomial_fixture(
            "initial_disk_surface_proven_outside", (5,), (0,), (0, 1),
            spin=0, horizon=1, escape=9,
            disk_inner=2, disk_outer=3,
            expected_status=NONE, expected_kind=None,
            expected_disk_roots=0,
        ),
        polynomial_fixture(
            "identically_disk_plane", (2,), (0,), (0,),
            spin=0, horizon=1, escape=9,
            disk_inner=1, disk_outer=3,
            expected_status=INVALID, expected_kind=None,
        ),
        polynomial_fixture(
            "initial_horizon_surface", (1, 1), (0,), (0,),
            spin=0, horizon=1, escape=9,
            disk_inner=2, disk_outer=3,
            expected_status=INVALID, expected_kind=None,
            enable_disk=False,
        ),
        polynomial_fixture(
            "overlapping_disk_horizon", (2, -2), (0,),
            (-Fraction(1, 2), 1),
            spin=0, horizon=1, escape=9,
            disk_inner=Fraction(9, 10), disk_outer=Fraction(11, 10),
            expected_status=AMBIGUOUS, expected_kind=None,
            expected_disk_roots=1,
        ),
        polynomial_fixture(
            "right_endpoint_disk", (2,), (0,), (-1, 1),
            spin=0, horizon=1, escape=9,
            disk_inner=1, disk_outer=3,
            expected_status=EVENT, expected_kind=DISK,
            expected_disk_roots=1,
        ),
        polynomial_fixture(
            "close_simple_disk_roots", (2,), (0,), close_roots,
            spin=0, horizon=1, escape=9,
            disk_inner=1, disk_outer=3,
            expected_status=EVENT, expected_kind=DISK,
            expected_disk_roots=2,
        ),
    ]


def bracket_payload(bracket: RootBracket) -> dict[str, Any]:
    return {
        "lo": [str(bracket.lo.numerator), str(bracket.lo.denominator)],
        "hi": [str(bracket.hi.numerator), str(bracket.hi.denominator)],
        "numerator": str(bracket.numerator),
        "depth": bracket.depth,
        "point": bracket.point,
        "width": float(bracket.hi - bracket.lo),
    }


def serialize_result(result: dict[str, Any]) -> dict[str, Any]:
    payload = {
        key: value for key, value in result.items()
        if key not in ("proofs", "diskSupport", "selected", "candidates")
    }
    if "selected" in result:
        payload["selected"] = bracket_payload(result["selected"])
    payload["candidates"] = [
        {"kind": kind, "bracket": bracket_payload(bracket)}
        for kind, bracket in result.get("candidates", [])
    ]
    payload["diskSupport"] = [
        {
            "support": row["support"],
            "bracket": bracket_payload(row["bracket"]),
        }
        for row in result.get("diskSupport", [])
    ]
    payload["proofs"] = {
        kind: {
            "status": proof["status"],
            "reason": proof["reason"],
            "roots": [bracket_payload(root) for root in proof["roots"]],
            "stats": vars(proof["stats"]),
        }
        for kind, proof in result.get("proofs", {}).items()
    }
    return payload


def evaluate_fixtures() -> tuple[list[dict[str, Any]], bool]:
    rows: list[dict[str, Any]] = []
    passed = True
    for fixture in make_fixtures():
        result = certify_fixture(fixture)
        row_passed = (
            result["status"] == fixture.expected_status
            and result.get("kind") == fixture.expected_kind
            and (
                fixture.expected_disk_roots is None
                or result.get("diskRootCount") == fixture.expected_disk_roots
            )
        )
        passed &= row_passed
        rows.append({
            "id": fixture.identifier,
            "expectedStatus": fixture.expected_status,
            "expectedKind": fixture.expected_kind,
            "expectedDiskRoots": fixture.expected_disk_roots,
            "passed": row_passed,
            "result": serialize_result(result),
        })
    return rows, passed


def evaluate_sturm_audit() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for fixture in make_fixtures():
        position = segment_polynomials(fixture)
        z_poly = position[2]
        if poly_eval(z_poly, Fraction(0)) == 0 or poly_eval(
            z_poly, Fraction(1)
        ) == 0:
            continue
        count = sturm_open_root_count(z_poly)
        proof = isolate_all_roots(z_poly, 3, DISK)
        if proof["status"] == AMBIGUOUS:
            expected_match = (
                fixture.identifier == "disk_tangent" and count == 1
            )
        else:
            expected_match = count == len(proof["roots"])
        rows.append({
            "id": fixture.identifier,
            "sturmDistinctOpenRoots": count,
            "certifiedSimpleRoots": len(proof["roots"]),
            "certificateStatus": proof["status"],
            "passed": expected_match,
        })
    return {"rows": rows, "passed": all(row["passed"] for row in rows)}


def bernstein_eval(coefficients: Polynomial, value: Fraction) -> Fraction:
    degree = len(coefficients) - 1
    return sum(
        coefficient
        * math.comb(degree, index)
        * value ** index
        * (1 - value) ** (degree - index)
        for index, coefficient in enumerate(coefficients)
    )


def evaluate_power_bernstein_identity() -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    # Eight distinct exact-rational points exceed the degree-six identity
    # requirement; equality at these points proves equality of the two
    # degree-at-most-six representations.
    samples = tuple(Fraction(index, 7) for index in range(8))
    for fixture in make_fixtures():
        position = segment_polynomials(fixture)
        polynomials = [
            ("z-degree3", position[2], 3),
            (
                "horizon-degree6",
                radial.fixed_r_polynomial(
                    position, fixture.spin, fixture.horizon_radius
                ),
                6,
            ),
        ]
        for label, polynomial, degree in polynomials:
            coefficients = power_to_bernstein(polynomial, degree)
            exact = all(
                poly_eval(polynomial, sample)
                == bernstein_eval(coefficients, sample)
                for sample in samples
            )
            rows.append({
                "id": fixture.identifier,
                "polynomial": label,
                "degree": degree,
                "passed": exact,
            })
    return {"rows": rows, "passed": all(row["passed"] for row in rows)}


def evaluate_isolation_nesting() -> dict[str, Any]:
    fixture = make_fixtures()[0]
    polynomial = segment_polynomials(fixture)[2]
    levels: list[dict[str, Any]] = []
    previous: RootBracket | None = None
    passed = True
    for depth in (18, 30, 42):
        proof = isolate_all_roots(
            polynomial, 3, DISK,
            target_width=Fraction(1, 1 << depth),
            max_depth=48,
        )
        root = proof["roots"][0] if proof["roots"] else None
        nested = (
            proof["status"] == EVENT
            and root is not None
            and root.hi - root.lo <= Fraction(1, 1 << depth)
            and (
                previous is None
                or (previous.lo <= root.lo and root.hi <= previous.hi)
            )
        )
        passed &= nested
        levels.append({
            "depth": depth,
            "status": proof["status"],
            "root": None if root is None else bracket_payload(root),
            "nested": nested,
        })
        previous = root
    return {"levels": levels, "passed": passed}


def evaluate_counterexamples() -> dict[str, Any]:
    predecessor_rows = radial.evaluate_counterexamples()
    required_ids = {
        "bounded-uniform-scan-misses-hidden-double-crossing",
        "fixed-horizon-priority-violates-affine-order",
        "euclidean-sphere-drops-kerr-oblate-term",
        "linear-chord-erases-hermite-hidden-crossing",
        "zero-sign-change-tangent-treated-as-root-free",
    }
    observed = {row["id"] for row in predecessor_rows if row["rejected"]}
    nonfinite_rejected = False
    try:
        radial.q(float("nan"))
    except (ValueError, radial.ValidationError):
        nonfinite_rejected = True
    return {
        "rows": predecessor_rows,
        "requiredIDs": sorted(required_ids),
        "nonfiniteRejected": nonfinite_rejected,
        "passed": required_ids <= observed and nonfinite_rejected,
    }


def evaluate_budget_fail_closed() -> dict[str, Any]:
    fixture = make_fixtures()[0]
    z_poly = segment_polynomials(fixture)[2]
    proof = isolate_all_roots(
        z_poly, 3, DISK, target_width=TARGET_WIDTH,
        max_depth=48, node_budget=4,
    )
    return {
        "status": proof["status"],
        "reason": proof["reason"],
        "passed": proof["status"] == AMBIGUOUS,
    }


def execute_predecessor(out_dir: Path) -> dict[str, Any]:
    predecessor_out = out_dir / "radial_predecessor"
    environment = dict(os.environ)
    environment.setdefault(
        "PYTHONPYCACHEPREFIX", "/private/tmp/bh_pycache_ks4a0_predecessor"
    )
    command = [
        sys.executable, "-B", str(RADIAL_VALIDATOR),
        "--out-dir", str(predecessor_out),
    ]
    completed = subprocess.run(
        command, cwd=ROOT, env=environment,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        check=False,
    )
    report_path = predecessor_out / "validation.json"
    report: dict[str, Any] = {}
    if report_path.is_file():
        report = json.loads(report_path.read_text(encoding="utf-8"))
    return {
        "command": command,
        "returnCode": completed.returncode,
        "stdout": completed.stdout,
        "report": str(report_path),
        "reportSHA256": (
            sha256_file(report_path) if report_path.is_file() else None
        ),
        "reportedStatus": report.get("scope", {}).get("status"),
        "reportedPassed": report.get("passed"),
        "passed": (
            completed.returncode == 0
            and report.get("passed") is True
            and report.get("scope", {}).get("status") == "PASS-SCOPED"
        ),
    }


def evaluate_predecessor_binding() -> dict[str, Any]:
    actual_contract = sha256_file(RADIAL_CONTRACT)
    actual_validator = sha256_file(RADIAL_VALIDATOR)
    return {
        "contractExpectedSHA256": RADIAL_CONTRACT_SHA256,
        "contractActualSHA256": actual_contract,
        "validatorExpectedSHA256": RADIAL_VALIDATOR_SHA256,
        "validatorActualSHA256": actual_validator,
        "passed": (
            actual_contract == RADIAL_CONTRACT_SHA256
            and actual_validator == RADIAL_VALIDATOR_SHA256
        ),
    }


def main() -> int:
    arguments = parse_args()
    out_dir = arguments.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not CONTRACT.is_file():
        raise ValidationError(f"missing contract: {CONTRACT}")
    if not RADIAL_CONTRACT.is_file() or not RADIAL_VALIDATOR.is_file():
        raise ValidationError("missing frozen radial predecessor")

    predecessor = evaluate_predecessor_binding()
    predecessor_execution = execute_predecessor(out_dir)
    fixture_rows, fixtures_passed = evaluate_fixtures()
    sturm = evaluate_sturm_audit()
    identity = evaluate_power_bernstein_identity()
    nesting = evaluate_isolation_nesting()
    counterexamples = evaluate_counterexamples()
    budget = evaluate_budget_fail_closed()
    checks = {
        "predecessorHashesFrozen": predecessor["passed"],
        "predecessorExecutedAndPassed": predecessor_execution["passed"],
        "thinEventFixtures": fixtures_passed,
        "independentSturmRootCounts": sturm["passed"],
        "powerBernsteinIdentityExact": identity["passed"],
        "isolationDepths18_30_42Nest": nesting["passed"],
        "declaredCounterexamplesRejected": counterexamples["passed"],
        "budgetExhaustionFailsClosed": budget["passed"],
        "allThreeDiskRootsEnumerated": any(
            row["id"] == "disk_three_roots"
            and row["result"]["diskRootCount"] == 3
            and row["passed"]
            for row in fixture_rows
        ),
        "signedOblateFixtures": all(
            row["passed"] for row in fixture_rows
            if row["id"].startswith("signed_oblate_")
        ),
        "supportBoundaryAmbiguous": any(
            row["id"] == "disk_support_boundary_overlap"
            and row["result"]["status"] == AMBIGUOUS
            and row["passed"]
            for row in fixture_rows
        ),
        "candidateOverlapAmbiguous": any(
            row["id"] == "overlapping_disk_horizon"
            and row["result"]["status"] == AMBIGUOUS
            and row["passed"]
            for row in fixture_rows
        ),
    }
    passed = all(checks.values())
    report: dict[str, Any] = {
        "schema": "kerrKSThinEventReferenceV1",
        "passed": passed,
        "scope": {
            "status": "PASS-SCOPED" if passed else "FAIL",
            "exactObject": (
                "exact-rational roots of the declared exact-rational "
                "cubic-Hermite "
                "position interpolant and exact oblate-annulus support"
            ),
            "binary32MetalEnclosure": False,
            "directFractionalDP5Commit": False,
            "continuumGeodesicCertified": False,
            "productionDispatch": False,
            "scientificPromotion": False,
        },
        "contract": {
            "ownership": "(0,1]",
            "targetDyadicDepth": TARGET_DEPTH,
            "maximumDepth": MAX_DEPTH,
            "candidateOrdering": "strictly-disjoint affine intervals only",
            "allDiskRootsEnumerated": True,
            "terminalRootPolicy": (
                "left-first first-root certificate; later roots are outside "
                "earliest terminal-event classification"
            ),
            "diskSupport": (
                "F_rInner<0 and F_rOuter>0 over complete root bracket"
            ),
        },
        "checks": checks,
        "fixtures": fixture_rows,
        "sturmAudit": sturm,
        "powerBernsteinIdentity": identity,
        "isolationNesting": nesting,
        "counterexamples": counterexamples,
        "budgetControl": budget,
        "predecessor": predecessor,
        "predecessorExecution": predecessor_execution,
        "provenance": {
            "script": str(SCRIPT),
            "scriptSHA256": sha256_file(SCRIPT),
            "contract": str(CONTRACT),
            "contractSHA256": sha256_file(CONTRACT),
            "radialContract": str(RADIAL_CONTRACT),
            "radialContractSHA256": sha256_file(RADIAL_CONTRACT),
            "radialValidator": str(RADIAL_VALIDATOR),
            "radialValidatorSHA256": sha256_file(RADIAL_VALIDATOR),
            "python": sys.version,
        },
        "limitations": [
            "This oracle treats the declared exact-rational fixture values as exact; it is not the binary32 outward-rounded Metal implementation.",
            "The certificate applies to one declared cubic-Hermite position interpolant, not the unknown continuum geodesic.",
            "No momentum state, DP5 local error, Hamiltonian drift, radiative transfer, production dispatch, or cross-device interval behaviour is established here.",
        ],
    }
    report["contentSHA256"] = canonical_sha256({
        key: value for key, value in report.items()
        if key != "contentSHA256"
    })
    output = out_dir / "validation.json"
    atomic_json(output, report)
    print(json.dumps({
        "passed": passed,
        "report": str(output),
        "reportSHA256": sha256_file(output),
        "checksPassed": sum(checks.values()),
        "checksTotal": len(checks),
        "fixtureCount": len(fixture_rows),
    }, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
