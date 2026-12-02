#!/usr/bin/env python3
"""Binary64 reference validator for horizon-regular KS observer launches.

This program is intentionally independent of the production Swift/Metal ABI.
It validates only the algebra needed by KS-OBS-1a: Cartesian ingoing
Kerr--Schild geometry, physically normalized observers and tetrads, and the
local-pinhole map into a canonical covector.  It neither integrates a
worldline nor a photon, executes production Metal, models a finite aperture,
or authorizes a production cutover.

Conventions are G=c=1, signature (-,+,+,+), signed |a|<=M, stored backward
ray q=-k, and local launch q^mu=-u^mu+n^i e_i^mu.  No momentum sign is forced,
no Carter quantity is used, and no post-launch projection or normalization is
performed.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence


DEFAULT_OUT_DIR = Path("/private/tmp/bh_kerr_ks_observer_launch_reference")
SCRIPT = Path(__file__).resolve()
CONTRACT = SCRIPT.parents[1] / "docs/realism/kerr_ks_observer_launch_contract_v1.md"

Vector3 = tuple[float, float, float]
Vector4 = tuple[float, float, float, float]
Matrix4 = tuple[Vector4, Vector4, Vector4, Vector4]


THRESHOLDS: dict[str, float] = {
    "metricInverseMaxAbs": 3.0e-13,
    "implicitRadiusRelative": 8.0e-14,
    "observerNormAbs": 3.0e-12,
    "tetradGramMaxAbs": 8.0e-12,
    "handednessAbs": 8.0e-12,
    "localDirectionNormAbs": 5.0e-14,
    "qObserverEnergyAbs": 8.0e-12,
    "qNullAbs": 8.0e-12,
    "hamiltonianAbs": 8.0e-12,
    "raiseLowerMaxAbs": 8.0e-12,
    "signedPtZeroAbs": 2.0e-12,
    "circularRadialStationarityAbs": 2.0e-8,
    "axisRotationPphiAbs": 2.0e-11,
    "horizonRadiusAbs": 8.0e-14,
    "horizonDeltaAbs": 2.0e-13,
}


class DomainError(ValueError):
    """A malformed/nonphysical input that must fail closed."""


@dataclass(frozen=True)
class Geometry:
    mass: float
    spin: float
    r2: float
    r: float
    factor: float
    l_cov: Vector4
    l_con: Vector4
    metric: Matrix4
    inverse: Matrix4


@dataclass(frozen=True)
class Tetrad:
    u: Vector4
    right: Vector4
    up: Vector4
    back: Vector4


@dataclass(frozen=True)
class Launch:
    event: Vector4
    n_local: Vector3
    q: Vector4
    p: Vector4
    q_observer: float
    q_null: float
    two_h: float
    p_phi: float
    p_t: float
    raise_lower_error: float


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_json_sha256(value: Any) -> str:
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def fsum(values: Iterable[float]) -> float:
    return math.fsum(values)


def finite(values: Iterable[float]) -> bool:
    return all(math.isfinite(value) for value in values)


def add4(a: Sequence[float], b: Sequence[float]) -> Vector4:
    return tuple(a[i] + b[i] for i in range(4))  # type: ignore[return-value]


def sub4(a: Sequence[float], b: Sequence[float]) -> Vector4:
    return tuple(a[i] - b[i] for i in range(4))  # type: ignore[return-value]


def scale4(s: float, a: Sequence[float]) -> Vector4:
    return tuple(s * a[i] for i in range(4))  # type: ignore[return-value]


def dot3(a: Sequence[float], b: Sequence[float]) -> float:
    return fsum(a[i] * b[i] for i in range(3))


def norm3(a: Sequence[float]) -> float:
    return math.sqrt(dot3(a, a))


def normalize3(a: Sequence[float]) -> Vector3:
    magnitude = norm3(a)
    if not math.isfinite(magnitude) or magnitude <= 0.0:
        raise DomainError("cannot normalize a degenerate local direction")
    return tuple(a[i] / magnitude for i in range(3))  # type: ignore[return-value]


def cross3(a: Sequence[float], b: Sequence[float]) -> Vector3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def mat_vec(matrix: Matrix4, vector: Sequence[float]) -> Vector4:
    return tuple(fsum(matrix[row][col] * vector[col] for col in range(4)) for row in range(4))  # type: ignore[return-value]


def bilinear(matrix: Matrix4, a: Sequence[float], b: Sequence[float]) -> float:
    return fsum(a[row] * matrix[row][col] * b[col] for row in range(4) for col in range(4))


def max_abs(values: Iterable[float]) -> float:
    return max((abs(value) for value in values), default=0.0)


def determinant4(matrix: Sequence[Sequence[float]]) -> float:
    work = [list(row) for row in matrix]
    sign = 1.0
    determinant = 1.0
    for column in range(4):
        pivot = max(range(column, 4), key=lambda row: abs(work[row][column]))
        if work[pivot][column] == 0.0:
            return 0.0
        if pivot != column:
            work[column], work[pivot] = work[pivot], work[column]
            sign = -sign
        diagonal = work[column][column]
        determinant *= diagonal
        for row in range(column + 1, 4):
            factor = work[row][column] / diagonal
            for index in range(column + 1, 4):
                work[row][index] -= factor * work[column][index]
    return sign * determinant


def cancellation_safe_r2(x: float, y: float, z: float, a: float) -> float:
    if not finite((x, y, z, a)):
        raise DomainError("KS event and spin must be finite")
    rho2 = fsum((x * x, y * y, z * z))
    b = rho2 - a * a
    discriminant = math.hypot(b, 2.0 * a * z)
    if b >= 0.0:
        return 0.5 * (b + discriminant)
    numerator = 2.0 * a * a * z * z
    if numerator == 0.0:
        return 0.0
    return numerator / (discriminant - b)


def ks_geometry(event: Sequence[float], mass: float, spin: float) -> Geometry:
    if len(event) != 4 or not finite(event):
        raise DomainError("KS event must have four finite coordinates")
    if not math.isfinite(mass) or mass <= 0.0:
        raise DomainError("Kerr mass must be finite and positive")
    if not math.isfinite(spin) or abs(spin) > mass:
        raise DomainError("horizon-regular validation requires finite |a|<=M")
    x, y, z = event[1], event[2], event[3]
    r2 = cancellation_safe_r2(x, y, z, spin)
    if not math.isfinite(r2) or r2 <= 0.0:
        raise DomainError("Kerr ring/disk r^2<=0 branch is excluded")
    r = math.sqrt(r2)
    denominator_xy = r2 + spin * spin
    n = (
        (r * x + spin * y) / denominator_xy,
        (r * y - spin * x) / denominator_xy,
        z / r,
    )
    denominator_h = r2 * r2 + spin * spin * z * z
    factor = 2.0 * mass * r * r2 / denominator_h
    l_cov: Vector4 = (1.0, n[0], n[1], n[2])
    l_con: Vector4 = (-1.0, n[0], n[1], n[2])
    eta = (-1.0, 1.0, 1.0, 1.0)
    metric = [[0.0] * 4 for _ in range(4)]
    inverse = [[0.0] * 4 for _ in range(4)]
    for mu in range(4):
        for nu in range(mu, 4):
            flat = eta[mu] if mu == nu else 0.0
            g_value = flat + factor * l_cov[mu] * l_cov[nu]
            gi_value = flat - factor * l_con[mu] * l_con[nu]
            metric[mu][nu] = metric[nu][mu] = g_value
            inverse[mu][nu] = inverse[nu][mu] = gi_value
    return Geometry(
        mass=mass,
        spin=spin,
        r2=r2,
        r=r,
        factor=factor,
        l_cov=l_cov,
        l_con=l_con,
        metric=tuple(tuple(row) for row in metric),  # type: ignore[arg-type]
        inverse=tuple(tuple(row) for row in inverse),  # type: ignore[arg-type]
    )


def spherical_ks_event(t: float, r: float, theta: float, phi: float, spin: float) -> Vector4:
    if not finite((t, r, theta, phi, spin)) or r <= 0.0 or not (0.0 <= theta <= math.pi):
        raise DomainError("invalid spherical KS fixture")
    sin_theta = math.sin(theta)
    return (
        t,
        sin_theta * (r * math.cos(phi) - spin * math.sin(phi)),
        sin_theta * (r * math.sin(phi) + spin * math.cos(phi)),
        r * math.cos(theta),
    )


def metric_identity_error(geometry: Geometry) -> float:
    return max_abs(
        fsum(geometry.metric[mu][alpha] * geometry.inverse[alpha][nu] for alpha in range(4))
        - (1.0 if mu == nu else 0.0)
        for mu in range(4)
        for nu in range(4)
    )


def implicit_radius_scaled_residual(event: Sequence[float], geometry: Geometry) -> float:
    """Check the defining oblate-radius polynomial, not a repeated root call."""

    x, y, z = event[1], event[2], event[3]
    rho2 = fsum((x * x, y * y, z * z))
    terms = (
        geometry.r2 * geometry.r2,
        -(rho2 - geometry.spin * geometry.spin) * geometry.r2,
        -geometry.spin * geometry.spin * z * z,
    )
    return abs(fsum(terms)) / max(fsum(abs(value) for value in terms), 1.0)


def normal_observer(geometry: Geometry) -> Vector4:
    alpha = 1.0 / math.sqrt(1.0 + geometry.factor)
    spatial_scale = -geometry.factor / math.sqrt(1.0 + geometry.factor)
    return (
        1.0 / alpha,
        spatial_scale * geometry.l_cov[1],
        spatial_scale * geometry.l_cov[2],
        spatial_scale * geometry.l_cov[3],
    )


def euclidean_camera_seeds(event: Sequence[float]) -> tuple[Vector4, Vector4, Vector4]:
    back3 = normalize3((event[1], event[2], event[3]))
    up_hint: Vector3 = (0.0, 0.0, 1.0)
    if abs(dot3(back3, up_hint)) > 0.9:
        up_hint = (0.0, 1.0, 0.0)
    right3 = normalize3(cross3(up_hint, back3))
    up3 = normalize3(cross3(back3, right3))
    return (
        (0.0, right3[0], right3[1], right3[2]),
        (0.0, up3[0], up3[1], up3[2]),
        (0.0, back3[0], back3[1], back3[2]),
    )


def orthonormal_camera_tetrad(geometry: Geometry, u: Vector4, event: Sequence[float]) -> Tetrad:
    u_norm = bilinear(geometry.metric, u, u)
    if not math.isfinite(u_norm) or abs(u_norm + 1.0) > THRESHOLDS["observerNormAbs"]:
        raise DomainError("observer is not future unit timelike")
    axes: list[Vector4] = []
    for seed in euclidean_camera_seeds(event):
        vector = add4(seed, scale4(bilinear(geometry.metric, seed, u), u))
        for axis in axes:
            vector = sub4(vector, scale4(bilinear(geometry.metric, vector, axis), axis))
        norm2 = bilinear(geometry.metric, vector, vector)
        if not math.isfinite(norm2) or norm2 <= 0.0:
            raise DomainError("camera seed produced a degenerate spacelike axis")
        axes.append(scale4(1.0 / math.sqrt(norm2), vector))
    tetrad = Tetrad(u=u, right=axes[0], up=axes[1], back=axes[2])
    if tetrad_handedness(geometry, tetrad) <= 0.0:
        raise DomainError("camera seed orientation is not right handed")
    return tetrad


def mixed_boost_tetrad(base: Tetrad, beta: Sequence[float]) -> Tetrad:
    if len(beta) != 3 or not finite(beta):
        raise DomainError("boost must have three finite components")
    beta2 = dot3(beta, beta)
    if beta2 >= 1.0:
        raise DomainError("local observer boost must be subluminal")
    if beta2 == 0.0:
        return base
    gamma = 1.0 / math.sqrt(1.0 - beta2)
    axes = (base.right, base.up, base.back)
    spatial = (0.0, 0.0, 0.0, 0.0)
    for component, axis in zip(beta, axes):
        spatial = add4(spatial, scale4(component, axis))
    boosted_u = scale4(gamma, add4(base.u, spatial))
    boosted_axes: list[Vector4] = []
    for index, axis in enumerate(axes):
        boosted_axes.append(
            add4(
                axis,
                add4(
                    scale4(((gamma - 1.0) / beta2) * beta[index], spatial),
                    scale4(gamma * beta[index], base.u),
                ),
            )
        )
    return Tetrad(boosted_u, boosted_axes[0], boosted_axes[1], boosted_axes[2])


def circular_omega(mass: float, spin: float, r: float, orientation: int) -> float:
    if orientation not in (-1, 1):
        raise DomainError("circular orientation must be -1 or +1")
    denominator = r ** 1.5 + orientation * spin * math.sqrt(mass)
    if not math.isfinite(denominator) or denominator == 0.0:
        raise DomainError("singular circular angular velocity")
    return orientation * math.sqrt(mass) / denominator


def circular_observer(geometry: Geometry, event: Sequence[float], orientation: int) -> tuple[Vector4, float]:
    omega = circular_omega(geometry.mass, geometry.spin, geometry.r, orientation)
    w: Vector4 = (1.0, -omega * event[2], omega * event[1], 0.0)
    minus_norm = -bilinear(geometry.metric, w, w)
    if not math.isfinite(minus_norm) or minus_norm <= 0.0:
        raise DomainError("requested circular vector is not timelike")
    return scale4(1.0 / math.sqrt(minus_norm), w), omega


def tetrad_gram_error(geometry: Geometry, tetrad: Tetrad) -> float:
    basis = (tetrad.u, tetrad.right, tetrad.up, tetrad.back)
    expected = (-1.0, 1.0, 1.0, 1.0)
    return max_abs(
        bilinear(geometry.metric, basis[i], basis[j])
        - (expected[i] if i == j else 0.0)
        for i in range(4)
        for j in range(4)
    )


def tetrad_handedness(geometry: Geometry, tetrad: Tetrad) -> float:
    columns = tuple(zip(tetrad.u, tetrad.right, tetrad.up, tetrad.back))
    metric_determinant = determinant4(geometry.metric)
    if metric_determinant >= 0.0:
        raise DomainError("Lorentz metric determinant must be negative")
    return math.sqrt(-metric_determinant) * determinant4(columns)


def pinhole_direction(
    width: int, height: int, horizontal_fov_degrees: float, pixel_x: float, pixel_y: float
) -> tuple[Vector3, dict[str, float]]:
    if width <= 0 or height <= 0:
        raise DomainError("raster dimensions must be positive")
    if not finite((horizontal_fov_degrees, pixel_x, pixel_y)) or not (0.0 < horizontal_fov_degrees < 180.0):
        raise DomainError("horizontal FOV must be finite and strictly between 0 and 180 degrees")
    focal = 0.5 * width / math.tan(0.5 * math.radians(horizontal_fov_degrees))
    xi = pixel_x + 0.5 - 0.5 * width
    eta = pixel_y + 0.5 - 0.5 * height
    direction = normalize3((xi, eta, -focal))
    return direction, {"xi": xi, "eta": eta, "focalPixels": focal}


def launch_local(
    event: Vector4,
    geometry: Geometry,
    tetrad: Tetrad,
    n_local: Sequence[float],
    omega_observer: float = 1.0,
) -> Launch:
    if len(n_local) != 3 or not finite(n_local):
        raise DomainError("local launch direction must be a finite three-vector")
    direction_norm = norm3(n_local)
    if abs(direction_norm - 1.0) > THRESHOLDS["localDirectionNormAbs"]:
        raise DomainError("local launch direction must arrive already normalized")
    if not math.isfinite(omega_observer) or omega_observer <= 0.0:
        raise DomainError("observer-frame ray energy must be finite and positive")
    spatial = (0.0, 0.0, 0.0, 0.0)
    for component, axis in zip(n_local, (tetrad.right, tetrad.up, tetrad.back)):
        spatial = add4(spatial, scale4(component, axis))
    # This is the sole launch map.  There is deliberately no normalization,
    # p_T sign operation, null projection, or Carter reconstruction afterward.
    q = scale4(omega_observer, add4(scale4(-1.0, tetrad.u), spatial))
    p = mat_vec(geometry.metric, q)
    raised = mat_vec(geometry.inverse, p)
    q_observer = fsum(p[mu] * tetrad.u[mu] for mu in range(4))
    q_null = fsum(p[mu] * q[mu] for mu in range(4))
    two_h = fsum(p[mu] * raised[mu] for mu in range(4))
    p_phi = event[1] * p[2] - event[2] * p[1]
    return Launch(
        event=event,
        n_local=tuple(n_local),  # type: ignore[arg-type]
        q=q,
        p=p,
        q_observer=q_observer,
        q_null=q_null,
        two_h=two_h,
        p_phi=p_phi,
        p_t=p[0],
        raise_lower_error=max_abs(raised[mu] - q[mu] for mu in range(4)),
    )


def circular_stationarity_residual(mass: float, spin: float, r: float, phi: float, orientation: int) -> float:
    omega = circular_omega(mass, spin, r, orientation)
    step = max(2.0e-5 * r, 2.0e-5)

    def w_norm(radius: float) -> float:
        event = spherical_ks_event(0.0, radius, math.pi / 2.0, phi, spin)
        geometry = ks_geometry(event, mass, spin)
        w: Vector4 = (1.0, -omega * event[2], omega * event[1], 0.0)
        return bilinear(geometry.metric, w, w)

    # Five-point radial derivative at fixed Omega and fixed KS theta,phi.
    derivative = (
        -w_norm(r + 2.0 * step)
        + 8.0 * w_norm(r + step)
        - 8.0 * w_norm(r - step)
        + w_norm(r - 2.0 * step)
    ) / (12.0 * step)
    return derivative


def make_observer(
    mode: str,
    geometry: Geometry,
    event: Vector4,
    beta: Sequence[float] = (0.0, 0.0, 0.0),
    orientation: int = 1,
) -> tuple[Tetrad, dict[str, Any]]:
    normal_u = normal_observer(geometry)
    normal_frame = orthonormal_camera_tetrad(geometry, normal_u, event)
    if mode == "normal":
        return normal_frame, {}
    if mode == "mixedBoost":
        tetrad = mixed_boost_tetrad(normal_frame, beta)
        return tetrad, {"betaLocal": list(beta)}
    if mode == "circular":
        u, omega = circular_observer(geometry, event, orientation)
        return orthonormal_camera_tetrad(geometry, u, event), {
            "orientation": orientation,
            "coordinateOmega": omega,
        }
    raise DomainError(f"unknown observer mode: {mode}")


def fixture_record(
    identifier: str,
    region: str,
    mode: str,
    mass: float,
    spin: float,
    event: Vector4,
    n_local: Vector3,
    beta: Sequence[float] = (0.0, 0.0, 0.0),
    orientation: int = 1,
) -> tuple[dict[str, Any], dict[str, float]]:
    geometry = ks_geometry(event, mass, spin)
    tetrad, mode_data = make_observer(mode, geometry, event, beta, orientation)
    launch = launch_local(event, geometry, tetrad, n_local)
    metrics = {
        "metricInverse": metric_identity_error(geometry),
        "implicitRadiusRelative": implicit_radius_scaled_residual(event, geometry),
        "observerNorm": abs(bilinear(geometry.metric, tetrad.u, tetrad.u) + 1.0),
        "gram": tetrad_gram_error(geometry, tetrad),
        "handedness": abs(tetrad_handedness(geometry, tetrad) - 1.0),
        "qObserverEnergy": abs(launch.q_observer - 1.0),
        "qNull": abs(launch.q_null),
        "hamiltonian": abs(launch.two_h),
        "raiseLower": launch.raise_lower_error,
        "eventT": abs(launch.event[0] - event[0]),
    }
    record: dict[str, Any] = {
        "id": identifier,
        "region": region,
        "mode": mode,
        "mass": mass,
        "spin": spin,
        "eventKS": list(event),
        "recoveredRadius": geometry.r,
        "nLocal": list(n_local),
        "uKS": list(tetrad.u),
        "rightKS": list(tetrad.right),
        "upKS": list(tetrad.up),
        "backKS": list(tetrad.back),
        "qKS": list(launch.q),
        "pKS": list(launch.p),
        "qObserver": launch.q_observer,
        "qNull": launch.q_null,
        "twoH": launch.two_h,
        "pPhi": launch.p_phi,
        "pT": launch.p_t,
        "handedness": tetrad_handedness(geometry, tetrad),
        "metrics": metrics,
        **mode_data,
    }
    return record, metrics


def p_t_signed_directions(geometry: Geometry, tetrad: Tetrad) -> dict[str, Vector3]:
    u_cov = mat_vec(geometry.metric, tetrad.u)
    b = tuple(mat_vec(geometry.metric, axis)[0] for axis in (tetrad.right, tetrad.up, tetrad.back))
    magnitude = norm3(b)
    a0 = -u_cov[0]
    if magnitude <= 0.0 or abs(a0) >= magnitude:
        raise DomainError("fixture is not inside the stationary-limit signed-p_T domain")
    b_hat = normalize3(b)
    negative = tuple(-value for value in b_hat)  # type: ignore[assignment]
    positive = b_hat
    parallel = tuple((-a0 / (magnitude * magnitude)) * value for value in b)
    seed: Vector3 = (0.0, 0.0, 1.0)
    if abs(dot3(seed, b_hat)) > 0.9:
        seed = (0.0, 1.0, 0.0)
    perpendicular = normalize3(cross3(b_hat, seed))
    perpendicular_scale = math.sqrt(max(0.0, 1.0 - dot3(parallel, parallel)))
    zero = tuple(parallel[i] + perpendicular_scale * perpendicular[i] for i in range(3))
    return {"negative": normalize3(negative), "zero": normalize3(zero), "positive": normalize3(positive)}


def build_fixtures() -> tuple[list[dict[str, Any]], dict[str, float], list[dict[str, Any]], dict[str, Any]]:
    records: list[dict[str, Any]] = []
    maxima = {
        "metricInverse": 0.0,
        "implicitRadiusRelative": 0.0,
        "observerNorm": 0.0,
        "gram": 0.0,
        "handedness": 0.0,
        "qObserverEnergy": 0.0,
        "qNull": 0.0,
        "hamiltonian": 0.0,
        "raiseLower": 0.0,
        "eventT": 0.0,
    }

    width, height, fov = 1920, 1080, 67.0
    raster_samples = (
        ("center", (width - 1.0) / 2.0, (height - 1.0) / 2.0),
        ("lowerLeft", 0.0, 0.0),
        ("upperRight", width - 1.0, height - 1.0),
    )
    pinhole_samples: list[tuple[str, Vector3, dict[str, float]]] = []
    for label, pixel_x, pixel_y in raster_samples:
        direction, details = pinhole_direction(width, height, fov, pixel_x, pixel_y)
        pinhole_samples.append((label, direction, details))

    def append(
        identifier: str,
        region: str,
        mode: str,
        spin: float,
        event: Vector4,
        direction: Vector3,
        beta: Sequence[float] = (0.0, 0.0, 0.0),
        orientation: int = 1,
    ) -> dict[str, Any]:
        record, metrics = fixture_record(identifier, region, mode, 1.0, spin, event, direction, beta, orientation)
        records.append(record)
        for key in maxima:
            maxima[key] = max(maxima[key], metrics[key])
        return record

    spins = (-1.0, -0.9, 0.0, 0.9, 1.0)
    for spin_index, spin in enumerate(spins):
        r_plus = 1.0 + math.sqrt(max(0.0, 1.0 - spin * spin))
        levels = (
            ("exterior", r_plus + 0.37),
            ("horizonExact", r_plus),
            ("interior", max(0.63 * r_plus, 0.31)),
        )
        for level_index, (region, radius) in enumerate(levels):
            for theta_index, theta in enumerate((math.pi / 2.0, 0.37)):
                event = spherical_ks_event(17.25 + spin_index + 0.1 * level_index, radius, theta, 0.41, spin)
                for ray_label, direction, details in pinhole_samples:
                    record = append(
                        f"normal_a{spin:+.1f}_{region}_theta{theta_index}_{ray_label}",
                        region,
                        "normal",
                        spin,
                        event,
                        direction,
                    )
                    record["pinhole"] = details

            # Mixed boosts cover all horizon relations, including exact a=+/-M.
            event = spherical_ks_event(31.5 + spin_index, radius, 1.07, -0.73, spin)
            append(
                f"mixed_a{spin:+.1f}_{region}",
                region,
                "mixedBoost",
                spin,
                event,
                pinhole_samples[2][1],
                beta=(0.31, -0.22, 0.17),
            )

        # Exact axes are regular Cartesian events, including extremal spins.
        for pole, z_sign in (("north", 1.0), ("south", -1.0)):
            # Construct x=y=0 exactly; sin(pi) is not exactly zero in binary64.
            event = (43.0 + spin_index, 0.0, 0.0, z_sign * r_plus)
            append(f"axis_a{spin:+.1f}_{pole}", "horizonExactAxis", "normal", spin, event, pinhole_samples[0][1])

        # Circular observers are deliberately exterior and timelike.
        circular_radius = max(8.0, r_plus + 6.0)
        for orientation in (-1, 1):
            event = spherical_ks_event(59.0 + spin_index, circular_radius, math.pi / 2.0, 0.27, spin)
            record = append(
                f"circular_a{spin:+.1f}_orientation{orientation:+d}",
                "exteriorCircular",
                "circular",
                spin,
                event,
                pinhole_samples[1][1],
                orientation=orientation,
            )
            record["radialStationarityResidual"] = circular_stationarity_residual(
                1.0, spin, circular_radius, 0.27, orientation
            )

    signed_records: list[dict[str, Any]] = []
    for spin in (-0.9, 0.9, -1.0, 1.0):
        r_plus = 1.0 + math.sqrt(max(0.0, 1.0 - spin * spin))
        # At the equator r<2M is inside the stationary limit while KS remains regular.
        radius = 0.5 * (r_plus + 2.0)
        event = spherical_ks_event(73.125 - spin, radius, math.pi / 2.0, -0.19, spin)
        geometry = ks_geometry(event, 1.0, spin)
        tetrad, _ = make_observer("normal", geometry, event)
        directions = p_t_signed_directions(geometry, tetrad)
        for sign_class, direction in directions.items():
            record = append(
                f"signedPt_a{spin:+.1f}_{sign_class}",
                "ergoregion",
                "normal",
                spin,
                event,
                direction,
            )
            expected_sign = {"negative": -1, "zero": 0, "positive": 1}[sign_class]
            observed_sign = 0 if abs(record["pT"]) <= THRESHOLDS["signedPtZeroAbs"] else (1 if record["pT"] > 0.0 else -1)
            signed_records.append(
                {
                    "id": record["id"],
                    "expectedSign": expected_sign,
                    "observedSign": observed_sign,
                    "pT": record["pT"],
                }
            )

    # Axisymmetry check: rotate an entire launch about z and retain p_phi.
    spin = -0.9
    event = spherical_ks_event(91.0, 5.7, 1.12, 0.22, spin)
    direction = normalize3((0.21, -0.36, -0.91))
    first = append("axisymmetry_phi0", "exterior", "mixedBoost", spin, event, direction, beta=(0.23, 0.11, -0.08))
    rotated_event = spherical_ks_event(91.0, 5.7, 1.12, 0.22 + 1.17, spin)
    second = append("axisymmetry_phi1", "exterior", "mixedBoost", spin, rotated_event, direction, beta=(0.23, 0.11, -0.08))
    auxiliary = {
        "circularStationarityMaxAbs": max(
            abs(record.get("radialStationarityResidual", 0.0)) for record in records
        ),
        "axisRotationPphiAbs": abs(first["pPhi"] - second["pPhi"]),
        "raster": {
            "width": width,
            "height": height,
            "horizontalFovDegrees": fov,
            "origin": "lower-left",
            "xDirection": "+right",
            "yDirection": "+up",
            "sampleLocation": "pixel center: (i+0.5,j+0.5)",
            "nLocalFormula": "normalize(xi,eta,-focalPixels)",
        },
    }
    return records, maxima, signed_records, auxiliary


def malformed_controls() -> list[dict[str, Any]]:
    good_event = spherical_ks_event(2.0, 3.0, 1.0, 0.2, 0.8)
    geometry = ks_geometry(good_event, 1.0, 0.8)
    tetrad, _ = make_observer("normal", geometry, good_event)
    tests: list[tuple[str, Callable[[], Any]]] = [
        ("massZero", lambda: ks_geometry(good_event, 0.0, 0.0)),
        ("massNegative", lambda: ks_geometry(good_event, -1.0, 0.0)),
        ("superExtremal", lambda: ks_geometry(good_event, 1.0, 1.0000001)),
        ("nonfiniteEvent", lambda: ks_geometry((0.0, math.nan, 1.0, 2.0), 1.0, 0.0)),
        ("ringBranch", lambda: ks_geometry((0.0, 0.1, 0.1, 0.0), 1.0, 0.9)),
        ("superluminalBoost", lambda: mixed_boost_tetrad(tetrad, (0.8, 0.8, 0.0))),
        ("nonfiniteBoost", lambda: mixed_boost_tetrad(tetrad, (math.inf, 0.0, 0.0))),
        ("fovZero", lambda: pinhole_direction(100, 100, 0.0, 1.0, 1.0)),
        ("fovStraightBack", lambda: pinhole_direction(100, 100, 180.0, 1.0, 1.0)),
        ("emptyRaster", lambda: pinhole_direction(0, 100, 60.0, 1.0, 1.0)),
        ("nonunitLaunch", lambda: launch_local(good_event, geometry, tetrad, (0.0, 0.0, -0.5))),
        ("nonfiniteEnergy", lambda: launch_local(good_event, geometry, tetrad, (0.0, 0.0, -1.0), math.nan)),
        ("negativeEnergyScale", lambda: launch_local(good_event, geometry, tetrad, (0.0, 0.0, -1.0), -1.0)),
    ]
    results = []
    for identifier, operation in tests:
        rejected = False
        error_type = ""
        try:
            operation()
        except (DomainError, ValueError, OverflowError, ZeroDivisionError) as error:
            rejected = True
            error_type = type(error).__name__
        results.append({"id": identifier, "rejected": rejected, "errorType": error_type})
    return results


def mutant_controls() -> list[dict[str, Any]]:
    spin = 0.9
    event = spherical_ks_event(123.75, 1.7, math.pi / 2.0, 0.31, spin)
    geometry = ks_geometry(event, 1.0, spin)
    normal_frame, _ = make_observer("normal", geometry, event)
    boosted_frame, _ = make_observer("mixedBoost", geometry, event, beta=(0.34, -0.19, 0.21))
    direction = normalize3((0.23, -0.31, -0.92))
    valid = launch_local(event, geometry, boosted_frame, direction)
    signed = p_t_signed_directions(geometry, normal_frame)
    negative = launch_local(event, geometry, normal_frame, signed["negative"])
    zero = launch_local(event, geometry, normal_frame, signed["zero"])

    spatial = add4(valid.q, boosted_frame.u)  # omega=1: q=-u+spatial
    wrong_time_q = add4(boosted_frame.u, spatial)
    wrong_time_q_dot_u = bilinear(geometry.metric, wrong_time_q, boosted_frame.u)

    wrong_lower = mat_vec(geometry.inverse, valid.q)
    wrong_lower_raised = mat_vec(geometry.inverse, wrong_lower)
    wrong_lower_error = max_abs(wrong_lower_raised[i] - valid.q[i] for i in range(4))

    abs_pt = list(negative.p)
    abs_pt[0] = abs(abs_pt[0])
    abs_pt_raised = mat_vec(geometry.inverse, abs_pt)
    abs_pt_error = max_abs(abs_pt_raised[i] - negative.q[i] for i in range(4))

    forced_pt = list(zero.p)
    forced_pt[0] = 1.0
    forced_pt_h = abs(fsum(forced_pt[i] * mat_vec(geometry.inverse, forced_pt)[i] for i in range(4)))

    opposite_spatial_q = add4(scale4(-1.0, boosted_frame.u), scale4(-1.0, spatial))
    reconstructed_opposite = tuple(
        bilinear(geometry.metric, opposite_spatial_q, axis)
        for axis in (boosted_frame.right, boosted_frame.up, boosted_frame.back)
    )
    direction_error = max_abs(reconstructed_opposite[i] - direction[i] for i in range(3))

    ignored_boost = launch_local(event, geometry, normal_frame, direction)
    boost_difference = max_abs(ignored_boost.q[i] - valid.q[i] for i in range(4))

    rescaled_q = add4(scale4(-1.0, boosted_frame.u), scale4(1.001, spatial))
    rescaled_p = mat_vec(geometry.metric, rescaled_q)
    rescaled_null = abs(fsum(rescaled_p[i] * rescaled_q[i] for i in range(4)))

    negative_spin_event = spherical_ks_event(5.0, 2.4, 1.1, -0.2, -0.9)
    signed_geometry = ks_geometry(negative_spin_event, 1.0, -0.9)
    abs_geometry = ks_geometry(negative_spin_event, 1.0, 0.9)
    abs_spin_metric_difference = max_abs(
        signed_geometry.metric[i][j] - abs_geometry.metric[i][j]
        for i in range(4)
        for j in range(4)
    )

    controls = [
        {
            "id": "futureInsteadOfBackwardRay",
            "detected": abs(wrong_time_q_dot_u + 1.0) < 1.0e-10,
            "diagnostic": wrong_time_q_dot_u,
            "expectedFailure": "q.u becomes -omega instead of +omega",
        },
        {
            "id": "inverseUsedForLowering",
            "detected": wrong_lower_error > 1.0e-3,
            "diagnostic": wrong_lower_error,
            "expectedFailure": "raising the malformed covector does not recover q",
        },
        {
            "id": "absolutePtSignForcing",
            "detected": negative.p_t < 0.0 and abs_pt_error > 1.0e-3,
            "diagnostic": abs_pt_error,
            "expectedFailure": "changing p_T changes the covector and ray",
        },
        {
            "id": "constantPositivePtForcing",
            "detected": abs(zero.p_t) < THRESHOLDS["signedPtZeroAbs"] and forced_pt_h > 1.0e-3,
            "diagnostic": forced_pt_h,
            "expectedFailure": "forced p_T leaves the null shell",
        },
        {
            "id": "eventTimeReset",
            "detected": event[0] != 0.0 and abs(event[0]) > 1.0,
            "diagnostic": abs(event[0]),
            "expectedFailure": "state T=0 does not preserve the observer event",
        },
        {
            "id": "retrogradeSpinAbsoluteValue",
            "detected": abs_spin_metric_difference > 1.0e-3,
            "diagnostic": abs_spin_metric_difference,
            "expectedFailure": "a->abs(a) changes the signed Kerr geometry",
        },
        {
            "id": "observerBoostIgnored",
            "detected": boost_difference > 1.0e-2,
            "diagnostic": boost_difference,
            "expectedFailure": "declared camera motion and aberration disappear",
        },
        {
            "id": "localDirectionReversed",
            "detected": direction_error > 1.0,
            "diagnostic": direction_error,
            "expectedFailure": "the reconstructed local sky direction disagrees with the raster",
        },
        {
            "id": "postLaunchSpatialRescale",
            "detected": rescaled_null > 1.0e-4,
            "diagnostic": rescaled_null,
            "expectedFailure": "rescaling the launched spatial part moves the ray off the null shell",
        },
    ]
    return controls


def fixed_abi_proposal() -> dict[str, Any]:
    return {
        "status": "PROPOSAL-NOT-PRODUCTION",
        "endianness": "native Apple little-endian",
        "alignmentBytes": 16,
        "observerStateV2": {
            "byteSize": 128,
            "fields": [
                {"offset": 0, "type": "uint4", "name": "header", "lanes": "version,byteSize,flags,reserved=0"},
                {"offset": 16, "type": "float4", "name": "eventKS", "lanes": "T,x,y,z"},
                {"offset": 32, "type": "float4", "name": "uKS"},
                {"offset": 48, "type": "float4", "name": "rightKS"},
                {"offset": 64, "type": "float4", "name": "upKS"},
                {"offset": 80, "type": "float4", "name": "backKS"},
                {"offset": 96, "type": "float4", "name": "scales", "lanes": "massSolar,aOverM,rG,tG"},
                {"offset": 112, "type": "float4", "name": "diagnostics", "lanes": "properTime,uNormResidual,gramResidual,handedness"},
            ],
        },
        "probeInputV1": {
            "byteSize": 256,
            "fields": [
                {"offset": 0, "type": "uint4", "name": "header", "lanes": "version=1,byteSize=256,rowID,flags"},
                {"offset": 16, "type": "ObserverStateV2", "name": "observer"},
                {"offset": 144, "type": "float4", "name": "pinhole", "lanes": "xi,eta,focalPixels,omegaObserver"},
                {"offset": 160, "type": "float4", "name": "spacetime", "lanes": "a,M,expectedEventT,reserved=0"},
                {"offset": 176, "type": "float4", "name": "tolerances", "lanes": "gram,null,qObserver,eventT"},
                {"offset": 192, "type": "float4", "name": "expected", "lanes": "pTSign,pPhi,reserved=0,reserved=0"},
                {"offset": 208, "type": "float4", "name": "reserved0", "required": "all zero"},
                {"offset": 224, "type": "float4", "name": "reserved1", "required": "all zero"},
                {"offset": 240, "type": "float4", "name": "reserved2", "required": "all zero"},
            ],
        },
        "probeOutputV1": {
            "byteSize": 320,
            "fields": [
                {"offset": 0, "type": "uint4", "name": "header", "lanes": "version=1,byteSize=320,rowID,status"},
                {"offset": 16, "type": "float4", "name": "eventKS"},
                {"offset": 32, "type": "float4", "name": "qKS"},
                {"offset": 48, "type": "float4", "name": "pKS"},
                {"offset": 64, "type": "float4", "name": "nLocal", "lanes": "nx,ny,nz,norm"},
                {"offset": 80, "type": "float4", "name": "observerChecks", "lanes": "uNorm,gramMax,handedness,qObserver"},
                {"offset": 96, "type": "float4", "name": "rayChecks", "lanes": "qNull,twoH,pPhi,pT"},
                {"offset": 112, "type": "float4", "name": "metricRow0"},
                {"offset": 128, "type": "float4", "name": "metricRow1"},
                {"offset": 144, "type": "float4", "name": "metricRow2"},
                {"offset": 160, "type": "float4", "name": "metricRow3"},
                {"offset": 176, "type": "float4", "name": "inverseRow0"},
                {"offset": 192, "type": "float4", "name": "inverseRow1"},
                {"offset": 208, "type": "float4", "name": "inverseRow2"},
                {"offset": 224, "type": "float4", "name": "inverseRow3"},
                {"offset": 240, "type": "float4", "name": "directionChecks", "lanes": "right,up,back,raiseLowerMax"},
                {"offset": 256, "type": "uint4", "name": "contractFlags", "lanes": "noProjection,noSignForce,noCarter,eventTPreserved"},
                {"offset": 272, "type": "float4", "name": "reserved0", "required": "all zero"},
                {"offset": 288, "type": "float4", "name": "reserved1", "required": "all zero"},
                {"offset": 304, "type": "float4", "name": "reserved2", "required": "all zero"},
            ],
        },
    }


def evaluate() -> dict[str, Any]:
    fixtures, maxima, signed_records, auxiliary = build_fixtures()
    malformed = malformed_controls()
    mutants = mutant_controls()
    finite_fixture_data = all(
        finite(value for value in (
            record["eventKS"]
            + record["uKS"]
            + record["rightKS"]
            + record["upKS"]
            + record["backKS"]
            + record["qKS"]
            + record["pKS"]
            + [record["qObserver"], record["qNull"], record["twoH"], record["pPhi"], record["pT"]]
        ))
        for record in fixtures
    )
    required_regions = {"exterior", "horizonExact", "interior", "horizonExactAxis", "exteriorCircular", "ergoregion"}
    observed_regions = {record["region"] for record in fixtures}
    exact_extremal_coverage = all(
        any(record["spin"] == spin and record["region"] == region for record in fixtures)
        for spin in (-1.0, 1.0)
        for region in ("exterior", "horizonExact", "interior", "horizonExactAxis")
    )
    horizon_checks: list[dict[str, Any]] = []
    horizon_relations_pass = True
    exact_horizon_radius_max = 0.0
    exact_horizon_delta_max = 0.0
    for record in fixtures:
        region = record["region"]
        if region not in ("exterior", "horizonExact", "interior", "horizonExactAxis"):
            continue
        spin = record["spin"]
        radius = record["recoveredRadius"]
        r_plus = 1.0 + math.sqrt(max(0.0, 1.0 - spin * spin))
        tolerance = THRESHOLDS["horizonRadiusAbs"] * max(1.0, r_plus)
        if region in ("horizonExact", "horizonExactAxis"):
            relation_pass = abs(radius - r_plus) <= tolerance
            delta = radius * radius - 2.0 * radius + spin * spin
            exact_horizon_radius_max = max(exact_horizon_radius_max, abs(radius - r_plus))
            exact_horizon_delta_max = max(exact_horizon_delta_max, abs(delta))
        elif region == "exterior":
            relation_pass = radius > r_plus + tolerance
            delta = radius * radius - 2.0 * radius + spin * spin
        else:
            relation_pass = radius < r_plus - tolerance
            delta = radius * radius - 2.0 * radius + spin * spin
        horizon_relations_pass = horizon_relations_pass and relation_pass
        horizon_checks.append(
            {
                "id": record["id"],
                "region": region,
                "spin": spin,
                "r": radius,
                "rPlus": r_plus,
                "delta": delta,
                "relationPassed": relation_pass,
            }
        )
    signed_pass = all(record["expectedSign"] == record["observedSign"] for record in signed_records)
    gates = {
        "finiteFixtureData": finite_fixture_data,
        "requiredHorizonCoverage": required_regions.issubset(observed_regions),
        "horizonRadiusRelation": horizon_relations_pass,
        "exactHorizonRadius": exact_horizon_radius_max <= THRESHOLDS["horizonRadiusAbs"] * 2.0,
        "exactHorizonDelta": exact_horizon_delta_max <= THRESHOLDS["horizonDeltaAbs"],
        "exactExtremalSignedCoverage": exact_extremal_coverage,
        "metricInverse": maxima["metricInverse"] <= THRESHOLDS["metricInverseMaxAbs"],
        "implicitRadius": maxima["implicitRadiusRelative"] <= THRESHOLDS["implicitRadiusRelative"],
        "observerNorm": maxima["observerNorm"] <= THRESHOLDS["observerNormAbs"],
        "tetradGram": maxima["gram"] <= THRESHOLDS["tetradGramMaxAbs"],
        "handedness": maxima["handedness"] <= THRESHOLDS["handednessAbs"],
        "qObserverEnergy": maxima["qObserverEnergy"] <= THRESHOLDS["qObserverEnergyAbs"],
        "qNull": maxima["qNull"] <= THRESHOLDS["qNullAbs"],
        "hamiltonian": maxima["hamiltonian"] <= THRESHOLDS["hamiltonianAbs"],
        "raiseLower": maxima["raiseLower"] <= THRESHOLDS["raiseLowerMaxAbs"],
        "eventTimePreserved": maxima["eventT"] == 0.0,
        "signedPtCases": signed_pass,
        "circularStationarity": auxiliary["circularStationarityMaxAbs"] <= THRESHOLDS["circularRadialStationarityAbs"],
        "axisRotationPphi": auxiliary["axisRotationPphiAbs"] <= THRESHOLDS["axisRotationPphiAbs"],
        "malformedFailClosed": all(record["rejected"] for record in malformed),
        "analyticMutantsDetected": all(record["detected"] for record in mutants),
    }
    passed = all(gates.values())
    report: dict[str, Any] = {
        "schema": "bh.kerr_ks_observer_launch_reference.v1",
        "status": "PASS-SCOPED" if passed else "FAIL",
        "passed": passed,
        "scientificPromotionPassed": False,
        "productionCutoverProven": False,
        "scope": "KS-OBS-1a binary64 CPU observer/tetrad/pinhole launch algebra only",
        "limitations": [
            "The production Swift/Metal launcher and renderer were not executed or changed.",
            "No photon or camera worldline was integrated by this validator.",
            "No finite-aperture, shutter, sensor, or radiative-transfer behavior was tested.",
            "No external GR or camera implementation was used as an oracle in this phase.",
        ],
        "notProven": [
            "production Metal equality to the binary64 reference",
            "production ABI/dispatch cutover",
            "geodesic horizon-crossing camera worldline and event localization",
            "finite-aperture relativistic camera",
            "external-code agreement",
            "scientific renderer promotion",
        ],
        "claimBoundary": {
            "binary64CpuReference": True,
            "productionMetalExecuted": False,
            "productionCutover": False,
            "scientificPromotion": False,
            "geodesicHorizonCrossingWorldline": "NOT-PROVEN",
            "finiteApertureCamera": "NOT-TESTED",
            "externalCodeAgreement": "NOT-TESTED",
            "noPostLaunchProjection": True,
            "noPostLaunchRenormalization": True,
            "noCarterReconstruction": True,
            "noMomentumSignForcing": True,
        },
        "conventions": {
            "units": "G=c=1",
            "signature": "(-,+,+,+)",
            "chart": "Cartesian ingoing Kerr-Schild (T,x,y,z)",
            "canonicalCovector": "P_mu=g_mu_nu q^nu",
            "storedRay": "backward q=-k",
            "localLaunch": "q^mu=omega[-u^mu+n_x e_right^mu+n_y e_up^mu+n_z e_back^mu]",
            "observerEnergy": "qObs=P_mu u^mu=omega>0",
            "axialKillingMomentum": "pPhi=x P_y-y P_x",
            "pT": "signed; negative, zero, and positive cases retained",
            "raster": auxiliary["raster"],
        },
        "thresholds": THRESHOLDS,
        "maxima": maxima,
        "auxiliaryMaxima": {
            "circularStationarity": auxiliary["circularStationarityMaxAbs"],
            "axisRotationPphi": auxiliary["axisRotationPphiAbs"],
            "exactHorizonRadius": exact_horizon_radius_max,
            "exactHorizonDelta": exact_horizon_delta_max,
        },
        "gates": gates,
        "coverage": {
            "fixtureCount": len(fixtures),
            "regions": sorted(observed_regions),
            "spins": sorted({record["spin"] for record in fixtures}),
            "observerModes": sorted({record["mode"] for record in fixtures}),
            "signedPtCases": signed_records,
            "horizonChecks": horizon_checks,
        },
        "malformedControls": malformed,
        "mutantControls": mutants,
        "fixtures": fixtures,
        "fixedAbiProposal": fixed_abi_proposal(),
        "provenance": {
            "script": str(SCRIPT),
            "scriptSha256": sha256(SCRIPT),
            "sourceSha256": sha256(SCRIPT),
            "contract": str(CONTRACT),
            "contractSha256": sha256(CONTRACT) if CONTRACT.exists() else None,
            "pythonFloat": "IEEE-754 binary64 on CPython",
            "deterministicSerialization": "UTF-8 JSON, sort_keys=true, separators=(',',':'), ensure_ascii=true, allow_nan=false",
            "deterministicHashExcludes": "provenance.deterministicCoreSha256",
        },
    }
    report["provenance"]["deterministicCoreSha256"] = canonical_json_sha256(report)
    return report


def main() -> int:
    args = parse_args()
    report = evaluate()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    report_path = args.out_dir / "kerr_ks_observer_launch_reference.json"
    with report_path.open("w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")
    if not args.quiet:
        print(f"{report['status']}: {report_path}")
        print(json.dumps({"gates": report["gates"], "maxima": report["maxima"], "auxiliaryMaxima": report["auxiliaryMaxima"]}, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
