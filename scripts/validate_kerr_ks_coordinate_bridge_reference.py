#!/usr/bin/env python3
"""Independent binary64 reference gate for the KS-GEO-3 chart bridge.

This validator owns its equations; it does not execute or translate the Metal
implementation.  It covers Boyer--Lindquist, spherical ingoing Kerr--Schild,
and Cartesian ingoing Kerr--Schild coordinates and canonical covectors.  A
pass is deliberately scoped: production dispatch is not changed by KS-GEO-3.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import shutil
import sys
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ks_coordinate_bridge_reference")
SPINS = (-0.998, -0.9, -0.5, 0.0, 0.5, 0.9, 0.998)


class DomainError(ValueError):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def finite(values: Iterable[float]) -> bool:
    return all(math.isfinite(value) for value in values)


def dot(x: Sequence[float], y: Sequence[float]) -> float:
    return math.fsum(a * b for a, b in zip(x, y))


def angle_delta(x: float, y: float) -> float:
    return math.atan2(math.sin(x - y), math.cos(x - y))


def scaled_max(x: Sequence[float], y: Sequence[float], angle_last: bool = False) -> float:
    residuals = []
    for index, (a, b) in enumerate(zip(x, y)):
        difference = angle_delta(a, b) if angle_last and index == len(x) - 1 else a - b
        residuals.append(abs(difference) / max(abs(a), abs(b), 1.0))
    return max(residuals)


def horizon(a: float, mass: float) -> tuple[float, float, float]:
    if not (mass > 0.0 and abs(a) < mass and finite((a, mass))):
        raise DomainError("non-extremal BL bridge requires M>0 and |a|<M")
    root = math.sqrt((mass - a) * (mass + a))
    return mass + root, mass - root, root


def bl_shift(r: float, a: float, mass: float) -> tuple[float, float, float, float]:
    r_plus, r_minus, root = horizon(a, mass)
    d_plus = r - r_plus
    d_minus = r - r_minus
    if not (d_plus > 0.0 and d_minus > 0.0 and finite((r, d_plus, d_minus))):
        raise DomainError("BL bridge is exterior-only and singular at the horizon")
    delta = d_plus * d_minus
    x = root / (r - mass)
    if not (abs(x) < 1.0):
        raise DomainError("invalid exterior atanh argument")
    atanh_x = math.atanh(x)
    log_product = math.log(d_plus / mass) + math.log(d_minus / mass)
    log_ratio = -2.0 * atanh_x
    time_shift = mass * log_product + mass * mass / root * log_ratio
    phi_shift = a / (2.0 * root) * log_ratio
    time_prime = 2.0 * mass * r / delta
    phi_prime = a / delta
    values = (time_shift, phi_shift, time_prime, phi_prime)
    if not finite(values):
        raise DomainError("nonfinite BL shift")
    return values


def bl_to_spherical(
    x: Sequence[float], p: Sequence[float], dx: Sequence[float], a: float, mass: float
) -> tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...], tuple[float, ...]]:
    f, g, fp, gp = bl_shift(x[1], a, mass)
    xs = (x[0] + f, x[1], x[2], x[3] + g)
    ps = (p[0], p[1] - fp * p[0] - gp * p[3], p[2], p[3])
    dxs = (dx[0] + fp * dx[1], dx[1], dx[2], dx[3] + gp * dx[1])
    if not finite((*xs, *ps, *dxs)):
        raise DomainError("nonfinite BL to spherical result")
    return xs, ps, dxs, (f, g, fp, gp)


def spherical_to_bl(
    x: Sequence[float], p: Sequence[float], dx: Sequence[float], a: float, mass: float
) -> tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...]]:
    f, g, fp, gp = bl_shift(x[1], a, mass)
    xb = (x[0] - f, x[1], x[2], x[3] - g)
    pb = (p[0], p[1] + fp * p[0] + gp * p[3], p[2], p[3])
    dxb = (dx[0] - fp * dx[1], dx[1], dx[2], dx[3] - gp * dx[1])
    if not finite((*xb, *pb, *dxb)):
        raise DomainError("nonfinite spherical to BL result")
    return xb, pb, dxb


def spatial_chart(r: float, theta: float, phi: float, a: float, mass: float) -> dict[str, Any]:
    if not (mass > 0.0 and abs(a) <= mass and r > 0.0 and
            0.0 < theta < math.pi and finite((r, theta, phi, a, mass))):
        raise DomainError("invalid spherical KS domain")
    st, ct = math.sin(theta), math.cos(theta)
    if not st > 0.0:
        raise DomainError("spherical azimuth is undefined on the exact axis")
    sp, cp = math.sin(phi), math.cos(phi)
    r2, a2 = r * r, a * a
    scale = r2 + a2
    sigma = r2 + a2 * ct * ct
    rho2 = scale * st * st
    if not (scale > 0.0 and sigma > 0.0 and rho2 > 0.0):
        raise DomainError("singular oblate chart")
    xyz = (st * (r * cp - a * sp), st * (r * sp + a * cp), r * ct)
    jr = (st * cp, st * sp, ct)
    jt = (ct * (r * cp - a * sp), ct * (r * sp + a * cp), -r * st)
    jp = (-xyz[1], xyz[0], 0.0)
    dr = (r * xyz[0] / sigma, r * xyz[1] / sigma, scale * xyz[2] / (r * sigma))
    dt = tuple((ct * dr[i] - (1.0 if i == 2 else 0.0)) / (r * st) for i in range(3))
    dp = (-xyz[1] / rho2 + a / scale * dr[0],
          xyz[0] / rho2 + a / scale * dr[1],
          a / scale * dr[2])
    if not finite((*xyz, *jr, *jt, *jp, *dr, *dt, *dp)):
        raise DomainError("nonfinite oblate chart basis")
    return {"xyz": xyz, "jr": jr, "jt": jt, "jp": jp,
            "dr": dr, "dt": dt, "dp": dp, "sigma": sigma, "rho2": rho2}


def spherical_to_cartesian(
    x: Sequence[float], p: Sequence[float], dx: Sequence[float], a: float, mass: float
) -> tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...], dict[str, Any]]:
    chart = spatial_chart(x[1], x[2], x[3], a, mass)
    pc = tuple(p[1] * chart["dr"][i] + p[2] * chart["dt"][i] + p[3] * chart["dp"][i] for i in range(3))
    dxc = tuple(dx[1] * chart["jr"][i] + dx[2] * chart["jt"][i] + dx[3] * chart["jp"][i] for i in range(3))
    return (x[0], *chart["xyz"]), (p[0], *pc), (dx[0], *dxc), chart


def cartesian_radius(xyz: Sequence[float], a: float) -> float:
    x, y, z = xyz
    b = x * x + y * y + z * z - a * a
    d = math.hypot(b, 2.0 * a * z)
    if not d > 0.0:
        raise DomainError("Kerr ring/disk branch")
    u = 0.5 * (b + d) if b >= 0.0 else 2.0 * (a * z) ** 2 / (d - b)
    if not u > 0.0:
        raise DomainError("nonpositive oblate radius")
    return math.sqrt(u)


def cartesian_to_spherical(
    x: Sequence[float], p: Sequence[float], dx: Sequence[float], a: float, mass: float
) -> tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...], dict[str, Any]]:
    r = cartesian_radius(x[1:], a)
    rho2 = x[1] * x[1] + x[2] * x[2]
    scale = r * r + a * a
    if not rho2 > 0.0:
        raise DomainError("Cartesian point lies on spherical-coordinate axis")
    st = math.sqrt(rho2 / scale)
    ct = x[3] / r
    if not (-1.0 <= ct <= 1.0 and st > 0.0):
        raise DomainError("unrepresentable polar inverse")
    theta = math.atan2(st, ct)
    phi = math.atan2(r * x[2] - a * x[1], r * x[1] + a * x[2])
    chart = spatial_chart(r, theta, phi, a, mass)
    ps = (p[0], dot(p[1:], chart["jr"]), dot(p[1:], chart["jt"]), x[1] * p[2] - x[2] * p[1])
    dxs = (dx[0], dot(chart["dr"], dx[1:]), dot(chart["dt"], dx[1:]), dot(chart["dp"], dx[1:]))
    return (x[0], r, theta, phi), ps, dxs, chart


def two_h_spherical(x: Sequence[float], p: Sequence[float], a: float, mass: float) -> tuple[float, float]:
    r, theta = x[1], x[2]
    st, ct = math.sin(theta), math.cos(theta)
    sigma = r * r + a * a * ct * ct
    delta = r * r - 2.0 * mass * r + a * a
    f = 2.0 * mass * r / sigma
    terms = (-(1.0 + f) * p[0] ** 2, 2.0 * f * p[0] * p[1], delta / sigma * p[1] ** 2,
             2.0 * a / sigma * p[1] * p[3], p[2] ** 2 / sigma, p[3] ** 2 / (sigma * st * st))
    return math.fsum(terms), max(math.fsum(abs(v) for v in terms), 1.0)


def two_h_bl(x: Sequence[float], p: Sequence[float], a: float, mass: float) -> tuple[float, float]:
    r, theta = x[1], x[2]
    st, ct = math.sin(theta), math.cos(theta)
    sigma = r * r + a * a * ct * ct
    delta = r * r - 2.0 * mass * r + a * a
    q = r * r + a * a
    aa = q * q - a * a * delta * st * st
    terms = (-aa / (sigma * delta) * p[0] ** 2,
             -4.0 * mass * a * r / (sigma * delta) * p[0] * p[3],
             delta / sigma * p[1] ** 2, p[2] ** 2 / sigma,
             (delta - a * a * st * st) / (sigma * delta * st * st) * p[3] ** 2)
    return math.fsum(terms), max(math.fsum(abs(v) for v in terms), 1.0)


def cart_geometry(x: Sequence[float], a: float, mass: float) -> tuple[float, tuple[float, float, float]]:
    r = cartesian_radius(x[1:], a)
    xx, yy, zz = x[1:]
    scale = r * r + a * a
    n = ((r * xx + a * yy) / scale, (r * yy - a * xx) / scale, zz / r)
    sigma = r ** 4 + a * a * zz * zz
    f = 2.0 * mass * r ** 3 / sigma
    return f, n


def two_h_cart(x: Sequence[float], p: Sequence[float], a: float, mass: float) -> tuple[float, float]:
    f, n = cart_geometry(x, a, mass)
    ldotp = -p[0] + dot(n, p[1:])
    terms = (-p[0] ** 2, dot(p[1:], p[1:]), -f * ldotp * ldotp)
    return math.fsum(terms), max(math.fsum(abs(v) for v in terms), 1.0)


def p_cart_to_spherical(x: Sequence[float], p_cart: Sequence[float], a: float, mass: float) -> tuple[float, ...]:
    _, ps, _, _ = cartesian_to_spherical(x, p_cart, (0.0, 1.0, -0.25, 0.5), a, mass)
    return ps


def null_p_t(x_cart: Sequence[float], spatial: Sequence[float], a: float, mass: float, branch: int) -> float:
    f, n = cart_geometry(x_cart, a, mass)
    np = dot(n, spatial)
    aa = -(1.0 + f)
    bb = 2.0 * f * np
    cc = dot(spatial, spatial) - f * np * np
    discriminant = bb * bb - 4.0 * aa * cc
    if not discriminant >= 0.0:
        raise DomainError("no real null root")
    roots = ((-bb + math.sqrt(discriminant)) / (2.0 * aa),
             (-bb - math.sqrt(discriminant)) / (2.0 * aa))
    return roots[1 if branch > 0 else 0]


def make_source(chart_name: str, spin: float, domain: str, branch: int) -> dict[str, Any]:
    mass = 1.0
    a = spin * mass
    r_plus, _, _ = horizon(a, mass)
    r = {"exterior": 7.5, "near-axis": 4.0, "near-horizon": r_plus + 2.0e-7}[domain]
    theta = 2.0e-7 if domain == "near-axis" else (math.pi / 2 if domain == "near-horizon" else 1.1)
    phi = -2.3 + 0.17 * branch
    xs = (0.35, r, theta, phi)
    dummy_p = (0.0, 0.0, 0.0, 0.0)
    dxs = (0.37, -0.21, 0.13, 0.29)
    xc, _, _, _ = spherical_to_cartesian(xs, dummy_p, dxs, a, mass)
    spatial = (0.73, -0.41, 0.58)
    pt = null_p_t(xc, spatial, a, mass, branch)
    pc = (pt, *spatial)
    ps = p_cart_to_spherical(xc, pc, a, mass)
    if chart_name == "spherical-ks":
        return {"chart": chart_name, "spin": spin, "domain": domain, "a": a, "mass": mass,
                "x": xs, "p": ps, "dx": dxs, "null": True, "branch": branch}
    xb, pb, dxb = spherical_to_bl(xs, ps, dxs, a, mass)
    return {"chart": chart_name, "spin": spin, "domain": domain, "a": a, "mass": mass,
            "x": xb, "p": pb, "dx": dxb, "null": True, "branch": branch}


def make_arbitrary_source(chart_name: str, spin: float, p_t: float, ordinal: int) -> dict[str, Any]:
    """A non-null fixture not generated through either inverse bridge."""
    mass = 1.0
    a = spin
    r_plus, _, _ = horizon(a, mass)
    r = max(r_plus + 0.37 + 0.11 * ordinal, 3.25)
    theta = 0.41 + 0.19 * (ordinal % 3)
    x = (-0.27 + 0.13 * ordinal, r, theta, 2.61 - 0.23 * ordinal)
    p = (p_t, 0.31 - 0.07 * ordinal, -0.44 + 0.03 * ordinal,
         0.29 + 0.05 * ordinal)
    dx = (-0.19 + 0.04 * ordinal, 0.17, -0.23, 0.37 - 0.02 * ordinal)
    return {"chart": chart_name, "spin": spin, "domain": "arbitrary-non-null",
            "a": a, "mass": mass, "x": x, "p": p, "dx": dx, "null": False}


def finite_difference_shift_checks() -> dict[str, float]:
    maxima = {"timeDerivative": 0.0, "phiDerivative": 0.0}
    for spin_index, spin in enumerate(SPINS):
        a, mass = spin, 1.0
        r_plus, _, _ = horizon(a, mass)
        for r in (r_plus + 0.08, max(3.5, r_plus + 0.5), 9.0, 80.0):
            h = min(2.0e-4 * max(r, 1.0), 0.1 * (r - r_plus))
            samples = [bl_shift(r + multiple * h, a, mass) for multiple in (-2, -1, 1, 2)]
            for component, key, derivative_index in ((0, "timeDerivative", 2), (1, "phiDerivative", 3)):
                numerical = (-samples[3][component] + 8.0 * samples[2][component]
                             - 8.0 * samples[1][component] + samples[0][component]) / (12.0 * h)
                analytic = bl_shift(r, a, mass)[derivative_index]
                residual = abs(numerical - analytic) / max(abs(analytic), 1.0)
                maxima[key] = max(maxima[key], residual)
    return maxima


def finite_difference_embedding_check() -> float:
    maximum = 0.0
    for spin in SPINS:
        a, mass = spin, 1.0
        for r, theta, phi in ((3.7, 0.37, -2.1), (8.0, math.pi / 2, 0.2), (4.2, 2.0e-4, 2.7)):
            chart = spatial_chart(r, theta, phi, a, mass)
            values = [r, theta, phi]
            analytic_columns = (chart["jr"], chart["jt"], chart["jp"])
            for axis in range(3):
                h = 2.0e-5 * max(abs(values[axis]), 1.0)
                points = []
                for multiple in (-2, -1, 1, 2):
                    varied = values.copy()
                    varied[axis] += multiple * h
                    points.append(spatial_chart(*varied, a, mass)["xyz"])
                for component in range(3):
                    numerical = (-points[3][component] + 8.0 * points[2][component]
                                 - 8.0 * points[1][component] + points[0][component]) / (12.0 * h)
                    analytic = analytic_columns[axis][component]
                    maximum = max(maximum, abs(numerical - analytic) / max(abs(analytic), 1.0))
    return maximum


def evaluate(row: dict[str, Any]) -> dict[str, float]:
    source_x, source_p, source_dx = row["x"], row["p"], row["dx"]
    a, mass = row["a"], row["mass"]
    if row["chart"] == "boyer-lindquist":
        xs, ps, dxs, shift = bl_to_spherical(source_x, source_p, source_dx, a, mass)
        h_source, scale_source = two_h_bl(source_x, source_p, a, mass)
        # The BL->KS radial one-form map subtracts terms proportional to
        # Delta^-1.  Close to the horizon those terms can be many orders of
        # magnitude larger than the finite KS result.  Record that arithmetic
        # condition explicitly instead of relying on architecture-dependent
        # cancellation luck in a uniform null-residual threshold.
        bl_covector_condition = (
            abs(source_p[1]) + abs(shift[2] * source_p[0]) +
            abs(shift[3] * source_p[3])
        ) / max(abs(ps[1]), sys.float_info.min)
    else:
        xs, ps, dxs, shift = source_x, source_p, source_dx, (0.0, 0.0, 0.0, 0.0)
        h_source, scale_source = two_h_spherical(source_x, source_p, a, mass)
        bl_covector_condition = 1.0
    xc, pc, dxc, forward = spherical_to_cartesian(xs, ps, dxs, a, mass)
    xsr, psr, dxsr, reverse = cartesian_to_spherical(xc, pc, dxc, a, mass)
    if row["chart"] == "boyer-lindquist":
        xr, pr, dxr = spherical_to_bl(xsr, psr, dxsr, a, mass)
    else:
        xr, pr, dxr = xsr, psr, dxsr
    h_spherical, scale_spherical = two_h_spherical(xs, ps, a, mass)
    h_cart, scale_cart = two_h_cart(xc, pc, a, mass)
    scale_h = max(scale_source, scale_spherical, scale_cart, 1.0)
    contractions = (dot(source_p, source_dx), dot(ps, dxs), dot(pc, dxc))
    contraction_scale = max(*(abs(v) for v in contractions), 1.0)
    p_phi_cart = xc[1] * pc[2] - xc[2] * pc[1]
    duality = []
    for dual in (forward["dr"], forward["dt"], forward["dp"]):
        for tangent in (forward["jr"], forward["jt"], forward["jp"]):
            duality.append(dot(dual, tangent))
    identity = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    return {
        "coordinateRoundtrip": scaled_max(source_x, xr, True),
        "covectorRoundtrip": scaled_max(source_p, pr),
        "differentialRoundtrip": scaled_max(source_dx, dxr),
        "oneFormContraction": max(abs(value - contractions[0]) for value in contractions[1:]) / contraction_scale,
        "pTIdentity": abs(source_p[0] - pc[0]),
        "pPhiIdentity": abs(source_p[3] - p_phi_cart) / max(abs(source_p[3]), 1.0),
        "twoHamiltonianSpread": max(abs(h_source - h_spherical), abs(h_spherical - h_cart)) / scale_h,
        "scaledNullSource": abs(h_source) / scale_source,
        "scaledNullSpherical": abs(h_spherical) / scale_spherical,
        "scaledNullCartesian": abs(h_cart) / scale_cart,
        "blCovectorCancellationCondition": bl_covector_condition,
        "dualJacobianIdentity": max(abs(a0 - b0) for a0, b0 in zip(duality, identity)),
        "rtConventionPr": abs(ps[1] - (source_p[1] - shift[2] * source_p[0] - shift[3] * source_p[3])) if row["chart"] == "boyer-lindquist" else 0.0,
    }


def invalid_cases() -> dict[str, bool]:
    cases: dict[str, bool] = {}
    def rejects(label: str, fn: Any) -> None:
        try:
            fn()
        except (DomainError, ValueError, ZeroDivisionError, OverflowError):
            cases[label] = True
        else:
            cases[label] = False
    rejects("exactNorthAxis", lambda: spatial_chart(4.0, 0.0, 0.3, 0.5, 1.0))
    rejects("noncanonicalThetaPositiveBranch", lambda: spatial_chart(4.0, 2.0 * math.pi + 0.4, 0.3, 0.5, 1.0))
    rejects("noncanonicalThetaNegativeBranch", lambda: spatial_chart(4.0, -0.4, 0.3, 0.5, 1.0))
    rejects("exactSouthAxis", lambda: cartesian_to_spherical((0.0, 0.0, 0.0, -4.0), (1.0, 1.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0), 0.5, 1.0))
    r_plus, _, _ = horizon(0.5, 1.0)
    rejects("blHorizon", lambda: bl_shift(r_plus, 0.5, 1.0))
    rejects("blInterior", lambda: bl_shift(r_plus - 1.0e-6, 0.5, 1.0))
    rejects("extremalBL", lambda: bl_shift(3.0, 1.0, 1.0))
    rejects("ringBranch", lambda: cartesian_radius((1.0, 0.0, 0.0), 1.0))
    rejects("nonfinite", lambda: spatial_chart(math.nan, 1.0, 0.0, 0.5, 1.0))
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    out = args.out_dir.resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    rows: list[dict[str, Any]] = []
    for spin_index, spin in enumerate(SPINS):
        rows.append(make_source("boyer-lindquist", spin, "exterior", -1))
        rows.append(make_source("boyer-lindquist", spin, "near-horizon", 1))
        rows.append(make_source("spherical-ks", spin, "near-axis", -1))
        rows.append(make_source("spherical-ks", spin, "near-horizon", 1))
        rows.append(make_arbitrary_source("boyer-lindquist", spin, (-1.0, 0.0, 1.0)[spin_index % 3], spin_index % 4))
        rows.append(make_arbitrary_source("spherical-ks", spin, (1.0, -1.0, 0.0)[spin_index % 3], (spin_index + 1) % 4))
    metrics_by_row = [evaluate(row) for row in rows]
    null_keys = {"scaledNullSource", "scaledNullSpherical", "scaledNullCartesian"}
    maxima = {
        key: max(metric[key] for metric, fixture in zip(metrics_by_row, rows)
                 if key not in null_keys or fixture["null"])
        for key in metrics_by_row[0]
    }
    shift_fd = finite_difference_shift_checks()
    embedding_fd = finite_difference_embedding_check()
    invalid = invalid_cases()
    null_p_t_signs = {
        -1 if row["p"][0] < 0.0 else (1 if row["p"][0] > 0.0 else 0)
        for row in rows if row["null"]
    }
    pair_entries = [line.removeprefix("$(SRCROOT)/") for line in
                    (ROOT / "scripts" / "renderer_product_pair_inputs.xcfilelist").read_text(encoding="utf-8").splitlines()]
    dispatch_tokens = ("kerrKSCoordinateBridgeProbeV1", "BH_ENABLE_KS_COORDINATE_BRIDGE_PROBE")
    unexpected_dispatch_references = []
    for relative in pair_entries:
        path = ROOT / relative
        if path.suffix not in {".swift", ".metal", ".metalh"}:
            continue
        text = path.read_text(encoding="utf-8")
        if any(token in text for token in dispatch_tokens) and relative not in {
            "Blackhole/Metal/volume_rt.metal",
            "Blackhole/Metal/Validation/ks_coordinate_bridge.metalh",
        }:
            unexpected_dispatch_references.append(relative)
    project_text = (ROOT / "Blackhole.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
    production_dispatch_absent = not unexpected_dispatch_references and not any(
        token in project_text for token in dispatch_tokens
    )
    null_branches = {row["branch"] for row in rows if row["null"]}
    all_numeric_finite = all(
        math.isfinite(value) for value in (
            *maxima.values(), *shift_fd.values(), embedding_fd
        )
    )
    validator_path = Path(__file__).resolve()
    validator_sha = sha256(validator_path)
    tolerances = {
        "coordinateRoundtrip": 2.0e-9,
        "covectorRoundtrip": 5.0e-9,
        "differentialRoundtrip": 5.0e-9,
        "oneFormContraction": 5.0e-9,
        "pTIdentity": 0.0,
        "pPhiIdentity": 5.0e-10,
        "twoHamiltonianSpread": 2.0e-8,
        "scaledNullSource": 2.0e-8,
        "scaledNullSpherical": 5.0e-9,
        "scaledNullCartesian": 5.0e-9,
        "dualJacobianIdentity": 1.0e-9,
        "rtConventionPr": 0.0,
    }
    # Spherical/Cartesian KS is regular at the horizon, but a ray arriving
    # through the exterior-only BL one-form map inherits its Delta^-1
    # condition number.  Use one binary64-spacing times the measured map
    # condition as a per-row forward-error budget, with the original uniform
    # threshold retained as the floor.  Native KS fixtures still use only the
    # uniform threshold.  This makes the gate deterministic across arm64 and
    # x86_64 without weakening any well-conditioned fixture.
    conditioned_null_keys = ("scaledNullSpherical", "scaledNullCartesian")
    binary64_spacing = sys.float_info.epsilon
    null_condition_limits: dict[str, list[float]] = {key: [] for key in conditioned_null_keys}
    null_condition_utilizations: dict[str, list[float]] = {key: [] for key in conditioned_null_keys}
    for metric, fixture in zip(metrics_by_row, rows):
        if not fixture["null"]:
            continue
        condition_budget = (binary64_spacing * metric["blCovectorCancellationCondition"]
                            if fixture["chart"] == "boyer-lindquist" else 0.0)
        for key in conditioned_null_keys:
            limit = max(tolerances[key], condition_budget)
            null_condition_limits[key].append(limit)
            null_condition_utilizations[key].append(metric[key] / limit)
    numeric = {
        key: maxima[key] <= tolerance
        for key, tolerance in tolerances.items()
        if key not in conditioned_null_keys
    }
    numeric.update({
        key: max(null_condition_utilizations[key], default=math.inf) <= 1.0
        for key in conditioned_null_keys
    })
    checks = {
        **numeric,
        "allSingularAndNonfiniteCasesFailClosed": all(invalid.values()),
        "signedSpinCoverageIncludesPlusMinus0998": set(SPINS) == {-0.998, -0.9, -0.5, 0.0, 0.5, 0.9, 0.998},
        "nearAxisAndNearHorizonCovered": {row["domain"] for row in rows} >= {"near-axis", "near-horizon"},
        "bothBLAndSphericalKSInputsCovered": {row["chart"] for row in rows} == {"boyer-lindquist", "spherical-ks"},
        "bothSignedNullBranchesCovered": null_branches == {-1, 1} and {-1, 1}.issubset(null_p_t_signs),
        "arbitraryNonNullCovectorsNotGeneratedByInverseAreCovered": sum(not row["null"] for row in rows) >= 2 * len(SPINS),
        "pTCoverageIncludesNegativeZeroPositive": {-1.0, 0.0, 1.0}.issubset({row["p"][0] for row in rows}),
        "BLShiftDerivativesMatchIndependentFiniteDifferences": max(shift_fd.values()) <= 2.0e-8,
        "CartesianEmbeddingJacobianMatchesIndependentFiniteDifference": embedding_fd <= 2.0e-8,
        "productionSwiftDispatchReferencesAbsent": production_dispatch_absent,
        "allReportedNumericEvidenceFinite": all_numeric_finite,
    }
    passed = all(checks.values())
    report = {
        "schema": "kerrKSCoordinateBridgeReferenceV1",
        "status": "PASS-SCOPED" if passed else "FAIL",
        "passed": passed,
        "scientificPromotionPassed": False,
        "productionCutoverProven": False,
        "scope": "independent binary64 coordinate/canonical-covector bridge only",
        "coordinateContract": {
            "signature": "(-,+,+,+)",
            "units": "G=c=1; M and a have length units",
            "charts": ["Boyer-Lindquist (t_BL,r,theta,phi_BL)", "spherical ingoing KS (T,r,theta,phi_KS)", "Cartesian ingoing KS (T,x,y,z)"],
            "timeDifferential": "dT=dt_BL+(2 M r/Delta)dr",
            "azimuthDifferential": "dphi_KS=dphi_BL+(a/Delta)dr",
            "cartesianEmbedding": "x=sin(theta)(r cos(phi_KS)-a sin(phi_KS)); y=sin(theta)(r sin(phi_KS)+a cos(phi_KS)); z=r cos(theta)",
            "canonicalCovector": "p_r_KS=p_r_BL-(2 M r/Delta)p_t-(a/Delta)p_phi; p_T and p_phi unchanged",
        },
        "fixtureCount": len(rows),
        "spins": list(SPINS),
        "maxima": maxima,
        "nullConditioning": {
            "binary64SpacingAtOne": binary64_spacing,
            "policy": "max(uniform threshold, epsilon * measured BL radial-covector cancellation condition); native spherical-KS rows use the uniform threshold",
            "maximumBLRadialCovectorCondition": max(
                metric["blCovectorCancellationCondition"]
                for metric, fixture in zip(metrics_by_row, rows)
                if fixture["null"] and fixture["chart"] == "boyer-lindquist"
            ),
            "maximumBudgetUtilization": {
                key: max(values) for key, values in null_condition_utilizations.items()
            },
            "maximumAppliedLimit": {
                key: max(values) for key, values in null_condition_limits.items()
            },
        },
        "finiteDifferenceMaxima": {"BLShift": shift_fd, "CartesianEmbeddingJacobian": embedding_fd},
        "tolerances": tolerances,
        "invalidCases": invalid,
        "checks": checks,
        "sourceGraph": {"productionDispatchReferencesAbsent": production_dispatch_absent,
                        "unexpectedDispatchReferences": unexpected_dispatch_references},
        "validatorProvenance": {
            "path": str(validator_path),
            "sha256": validator_sha,
            "pythonExecutable": sys.executable,
            "pythonVersion": sys.version,
            "machine": platform.machine(),
        },
        "limitations": [
            "No production renderer dispatch or camera-launch path uses this bridge yet.",
            "BL conversion is exterior-only and deliberately rejects the horizon; spherical/Cartesian KS remains horizon regular away from the ring and exact axis.",
            "This gate is an internal analytic reference, not an external GRRT trajectory benchmark.",
        ],
    }
    report_path = out / "kerr_ks_coordinate_bridge_reference.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(report_path), "sha256": sha256(report_path), "status": report["status"]}, sort_keys=True))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
