#!/usr/bin/env python3
"""Binary64 reference for a horizon-crossing timelike Kerr--Schild observer.

This gate is deliberately outside the Swift/Metal production path.  It builds
an equatorial E=1, Lz=Q=0 infaller in Cartesian ingoing Kerr--Schild
coordinates, integrates its canonical timelike Hamiltonian and a
parallel-transported camera tetrad without reorthonormalization, brackets the
outer horizon, and continues at least 0.1 M inside it.

The metric/Hamiltonian primitive is imported from the independent KS-GEO-1
binary64 oracle.  No project renderer, Boyer--Lindquist production helper,
source model, or camera presentation code is imported.

An external mode can compile and execute the hash-pinned pristine Blacklight
source through the existing actual-code adapter.  Missing archives, Docker,
images, symbols, or upstream execution are reported as blockers; they are
never replaced by a transcription or a self-comparison.
"""

from __future__ import annotations

import argparse
import copy
from dataclasses import dataclass
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
from types import ModuleType
from typing import Any, Callable, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).resolve()
BASE_REFERENCE = ROOT / "scripts" / "validate_kerr_ks_cartesian_reference.py"
BLACKLIGHT_ADAPTER = ROOT / "scripts" / "benchmark_kerr_ks_blacklight.py"
CONTRACT_MD = ROOT / "docs" / "realism" / "kerr_ks_timelike_worldline_contract_v1.md"
CONTRACT_JSON = ROOT / "docs" / "realism" / "kerr_ks_timelike_worldline_contract_v1.json"
DEFAULT_OUT_DIR = Path("/private/tmp/bh_kerr_ks_timelike_worldline_reference")
DEFAULT_BLACKLIGHT_ARCHIVE = Path("/private/tmp/bh_rt_ext_scout/blacklight.tar.gz")

MASS = 1.0
R_START = 8.0
INSIDE_DEPTH = 0.1
SPINS = (-0.998, -0.9, 0.0, 0.9, 0.998)

# The ladder changes both the local tolerance and the maximum accepted step.
# This avoids a false convergence result in which all levels are capped by the
# same step rather than controlled by independently tightened discretizations.
CONVERGENCE_LEVELS = (
    {"name": "coarse", "rtol": 4.0e-10, "atol": 2.0e-12, "maxStepM": 0.04},
    {"name": "medium", "rtol": 1.0e-10, "atol": 5.0e-13, "maxStepM": 0.02},
    {"name": "fine", "rtol": 2.5e-11, "atol": 1.25e-13, "maxStepM": 0.01},
)

# Frozen before evaluating the corpus.  The gates are intentionally wider
# than binary64 roundoff yet narrow enough to reject a chart/sign/transport
# error.  They are not fitted to the observed run.
THRESHOLDS: dict[str, float] = {
    "initialTwoHPlusOneAbs": 5.0e-14,
    "maxScaledTwoHPlusOneAbs": 3.0e-10,
    "maxPtDriftAbs": 5.0e-13,
    "maxLzScaledDrift": 2.0e-10,
    "maxEquatorialAbs": 2.0e-10,
    "maxCarterQAbs": 2.0e-9,
    "maxAnalyticRadialVelocityScaledAbs": 2.0e-9,
    "minimumFutureSliceGamma": 1.0e-6,
    "maxTetradGramAbs": 1.0e-9,
    "maxUDotSpatialAbs": 1.0e-9,
    "maxOrientationDriftAbs": 1.0e-9,
    "minimumOrientation": 1.0 - 1.0e-9,
    "horizonFinalBracketWidthM": 1.0e-12,
    "horizonRootRadiusAbsM": 2.0e-10,
    "minimumInsideDepthM": INSIDE_DEPTH - 2.0e-10,
    "convergenceHorizonTauAbsM": 2.0e-9,
    "convergenceEndpointTauAbsM": 2.0e-9,
    "convergenceEndpointStateScaledAbs": 1.0e-8,
    "convergenceEndpointTetradScaledAbs": 1.0e-8,
    "convergenceRoundoffFloor": 5.0e-13,
    "analyticHorizonTauAbsM": 2.0e-9,
    "analyticEndpointTauAbsM": 2.0e-9,
    "schwarzschildEFEventScaledAbs": 2.0e-10,
    "schwarzschildEFVelocityScaledAbs": 2.0e-10,
    "spinReflectionTauAbsM": 2.0e-9,
    "spinReflectionPhiAbs": 2.0e-8,
    "externalRadiusScaledAbs": 3.0e-13,
    "externalMetricScaledAbs": 8.0e-13,
    "externalInverseScaledAbs": 8.0e-13,
    "externalInverseDerivativeScaledAbs": 4.0e-12,
    "externalRhsScaledAbs": 4.0e-12,
}

FUTURE_ABI: dict[str, Any] = {
    "declaredOnly": True,
    "implementedInSwift": False,
    "implementedInDefaultMetal": False,
    "nativeEndian": "little",
    "alignmentBytes": 16,
    "ObserverStateV2": {
        "version": 2,
        "byteSize": 128,
        "flags": 0,
        "reserved": 0,
        "fields": [
            {"name": "header", "type": "uint4", "offset": 0, "bytes": 16},
            {"name": "eventKS", "type": "float4", "offset": 16, "bytes": 16},
            {"name": "uKS", "type": "float4", "offset": 32, "bytes": 16},
            {"name": "rightKS", "type": "float4", "offset": 48, "bytes": 16},
            {"name": "upKS", "type": "float4", "offset": 64, "bytes": 16},
            {"name": "backKS", "type": "float4", "offset": 80, "bytes": 16},
            {"name": "scales", "type": "float4", "offset": 96, "bytes": 16},
            {"name": "diagnostics", "type": "float4", "offset": 112, "bytes": 16},
        ],
    },
    "ObserverWorldlineHeaderKSV2": {
        "version": 2,
        "byteSize": 64,
        "flags": 0,
        "reserved": 0,
        "sampleByteSize": 160,
    },
    "ObserverWorldlineSampleKSV2": {
        "byteSize": 160,
        "observerOffset": 0,
        "timingOffset": 128,
        "indicesOffset": 144,
        "timingMeaning": ["tau/M", "T/M", "properTimeWeight/M", "normalizedWeight"],
    },
}


Vector4 = tuple[float, float, float, float]
Canonical8 = tuple[float, float, float, float, float, float, float, float]
Coupled20 = tuple[
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
    float,
]
Matrix4 = tuple[Vector4, Vector4, Vector4, Vector4]
Triad = tuple[Vector4, Vector4, Vector4]


class ValidationError(RuntimeError):
    """Fail-closed domain or contract rejection with a stable code."""

    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class EventRoot:
    targetRadiusM: float
    initialLoTauM: float
    initialHiTauM: float
    finalLoTauM: float
    finalHiTauM: float
    finalFLoM: float
    finalFHiM: float
    rootTauM: float
    rootState: Coupled20
    rootRadiusAbsM: float
    iterations: int


@dataclass(frozen=True)
class IntegrationResult:
    spin: float
    level: str
    rPlusM: float
    targetRadiusM: float
    initialState: Coupled20
    horizon: EventRoot
    endpoint: EventRoot
    acceptedSteps: int
    rejectedSteps: int
    minimumStepM: float
    maximumStepM: float
    maximumErrorNorm: float
    metrics: dict[str, float | bool]
    checkpoints: tuple[dict[str, Any], ...]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--external-blacklight",
        choices=("off", "optional", "required"),
        default="off",
        help="Execute the pinned pristine Blacklight node comparator.",
    )
    parser.add_argument(
        "--blacklight-archive",
        type=Path,
        default=DEFAULT_BLACKLIGHT_ARCHIVE,
    )
    parser.add_argument(
        "--blacklight-image",
        default="blacklight-probe-env:a7c721",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Repeat the complete binary64 core and require byte-identical JSON.",
    )
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def load_module(path: Path, name: str, required: Sequence[str]) -> ModuleType:
    if not path.is_file():
        raise ValidationError("missing_dependency", str(path))
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValidationError("invalid_dependency", f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    missing = [item for item in required if not hasattr(module, item)]
    if missing:
        raise ValidationError("invalid_dependency_api", f"{path}: {missing}")
    return module


def load_ks_reference() -> ModuleType:
    return load_module(
        BASE_REFERENCE,
        "bh_ks_timelike_base_reference",
        (
            "ks_geometry",
            "hamiltonian_rhs",
            "two_hamiltonian",
            "p_phi",
        ),
    )


def finite(values: Iterable[float]) -> bool:
    return all(math.isfinite(float(value)) for value in values)


def fsum(values: Iterable[float]) -> float:
    return math.fsum(values)


def matvec(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> Vector4:
    return tuple(
        fsum(matrix[row][column] * vector[column] for column in range(4))
        for row in range(4)
    )  # type: ignore[return-value]


def dot_metric(
    metric: Sequence[Sequence[float]], a: Sequence[float], b: Sequence[float]
) -> float:
    return fsum(
        metric[mu][nu] * a[mu] * b[nu]
        for mu in range(4)
        for nu in range(4)
    )


def determinant4(matrix: Sequence[Sequence[float]]) -> float:
    work = [[float(matrix[row][column]) for column in range(4)] for row in range(4)]
    sign = 1.0
    result = 1.0
    for column in range(4):
        pivot = max(range(column, 4), key=lambda row: abs(work[row][column]))
        if work[pivot][column] == 0.0:
            return 0.0
        if pivot != column:
            work[column], work[pivot] = work[pivot], work[column]
            sign = -sign
        value = work[column][column]
        result *= value
        for row in range(column + 1, 4):
            ratio = work[row][column] / value
            for inner in range(column + 1, 4):
                work[row][inner] -= ratio * work[column][inner]
    return sign * result


def scaled_difference(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b) or not finite((*a, *b)):
        raise ValidationError("invalid_comparison", "nonfinite or unequal-length vectors")
    return max(
        abs(float(a[index]) - float(b[index]))
        / max(1.0, abs(float(a[index])), abs(float(b[index])))
        for index in range(len(a))
    )


def metric_derivatives(geometry: Any) -> tuple[Matrix4, Matrix4, Matrix4, Matrix4]:
    rows: list[Matrix4] = []
    rows.append(tuple((0.0, 0.0, 0.0, 0.0) for _ in range(4)))  # type: ignore[arg-type]
    for axis in range(3):
        dl = (0.0, *geometry.grad_n[axis])
        derivative = []
        for mu in range(4):
            derivative.append(
                tuple(
                    geometry.grad_factor[axis]
                    * geometry.l_cov[mu]
                    * geometry.l_cov[nu]
                    + geometry.factor * dl[mu] * geometry.l_cov[nu]
                    + geometry.factor * geometry.l_cov[mu] * dl[nu]
                    for nu in range(4)
                )
            )
        rows.append(tuple(derivative))  # type: ignore[arg-type]
    return tuple(rows)  # type: ignore[return-value]


def christoffel(geometry: Any) -> tuple[tuple[Matrix4, Matrix4, Matrix4, Matrix4], ...]:
    derivative = metric_derivatives(geometry)
    values: list[list[list[float]]] = [
        [[0.0 for _ in range(4)] for _ in range(4)] for _ in range(4)
    ]
    for mu in range(4):
        for alpha in range(4):
            for beta in range(4):
                values[mu][alpha][beta] = 0.5 * fsum(
                    geometry.inverse[mu][nu]
                    * (
                        derivative[alpha][nu][beta]
                        + derivative[beta][nu][alpha]
                        - derivative[nu][alpha][beta]
                    )
                    for nu in range(4)
                )
    return tuple(
        tuple(tuple(row) for row in plane) for plane in values
    )  # type: ignore[return-value]


def unpack_triad(state: Sequence[float]) -> Triad:
    return (
        tuple(state[8:12]),  # type: ignore[arg-type]
        tuple(state[12:16]),  # type: ignore[arg-type]
        tuple(state[16:20]),  # type: ignore[arg-type]
    )


def coupled_rhs(ks: ModuleType, state: Coupled20, spin: float) -> Coupled20:
    canonical: Canonical8 = tuple(state[:8])  # type: ignore[assignment]
    if not finite(canonical):
        raise ValidationError("nonfinite_state", "canonical state is not finite")
    geometry = ks.ks_geometry(canonical[1], canonical[2], canonical[3], spin)
    canonical_rhs: Canonical8 = ks.hamiltonian_rhs(canonical, spin)
    connection = christoffel(geometry)
    u = canonical_rhs[:4]
    transported: list[float] = []
    for axis in unpack_triad(state):
        transported.extend(
            -fsum(
                connection[mu][alpha][beta] * u[alpha] * axis[beta]
                for alpha in range(4)
                for beta in range(4)
            )
            for mu in range(4)
        )
    result = tuple((*canonical_rhs, *transported))
    if not finite(result):
        raise ValidationError("nonfinite_rhs", "coupled Hamiltonian/transport RHS")
    return result  # type: ignore[return-value]


def weighted_state(
    base: Coupled20,
    step: float,
    terms: Sequence[tuple[float, Coupled20]],
) -> Coupled20:
    return tuple(
        base[index] + step * fsum(weight * term[index] for weight, term in terms)
        for index in range(20)
    )  # type: ignore[return-value]


def dp54_step(
    ks: ModuleType, state: Coupled20, step: float, spin: float
) -> tuple[Coupled20, Coupled20, Coupled20]:
    rhs: Callable[[Coupled20], Coupled20] = lambda value: coupled_rhs(
        ks, value, spin
    )
    k1 = rhs(state)
    k2 = rhs(weighted_state(state, step, ((1.0 / 5.0, k1),)))
    k3 = rhs(
        weighted_state(
            state,
            step,
            ((3.0 / 40.0, k1), (9.0 / 40.0, k2)),
        )
    )
    k4 = rhs(
        weighted_state(
            state,
            step,
            ((44.0 / 45.0, k1), (-56.0 / 15.0, k2), (32.0 / 9.0, k3)),
        )
    )
    k5 = rhs(
        weighted_state(
            state,
            step,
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
            step,
            (
                (9017.0 / 3168.0, k1),
                (-355.0 / 33.0, k2),
                (46732.0 / 5247.0, k3),
                (49.0 / 176.0, k4),
                (-5103.0 / 18656.0, k5),
            ),
        )
    )
    fifth = weighted_state(
        state,
        step,
        (
            (35.0 / 384.0, k1),
            (500.0 / 1113.0, k3),
            (125.0 / 192.0, k4),
            (-2187.0 / 6784.0, k5),
            (11.0 / 84.0, k6),
        ),
    )
    k7 = rhs(fifth)
    fourth = weighted_state(
        state,
        step,
        (
            (5179.0 / 57600.0, k1),
            (7571.0 / 16695.0, k3),
            (393.0 / 640.0, k4),
            (-92097.0 / 339200.0, k5),
            (187.0 / 2100.0, k6),
            (1.0 / 40.0, k7),
        ),
    )
    error = tuple(fifth[index] - fourth[index] for index in range(20))
    return fifth, fourth, error  # type: ignore[return-value]


def dp5_state(
    ks: ModuleType, state: Coupled20, step: float, spin: float
) -> Coupled20:
    return dp54_step(ks, state, step, spin)[0]


def error_norm(
    base: Coupled20,
    candidate: Coupled20,
    error: Coupled20,
    rtol: float,
    atol: float,
) -> float:
    return max(
        abs(error[index])
        / (atol + rtol * max(abs(base[index]), abs(candidate[index])))
        for index in range(20)
    )


def radial_gradient(geometry: Any) -> tuple[float, float, float]:
    return tuple(
        geometry.grad_r2[axis] / (2.0 * geometry.r) for axis in range(3)
    )  # type: ignore[return-value]


def radial_velocity(ks: ModuleType, canonical: Canonical8, spin: float) -> float:
    geometry = ks.ks_geometry(canonical[1], canonical[2], canonical[3], spin)
    velocity = ks.hamiltonian_rhs(canonical, spin)
    gradient = radial_gradient(geometry)
    return fsum(gradient[axis] * velocity[axis + 1] for axis in range(3))


def solve_timelike_state(
    ks: ModuleType,
    spin: float,
    *,
    energy: float = 1.0,
    lz: float = 0.0,
    theta: float = 0.5 * math.pi,
    inward: bool = True,
) -> Canonical8:
    if not math.isfinite(spin):
        raise ValidationError("nonfinite_spin", repr(spin))
    if abs(spin) >= 1.0:
        raise ValidationError("superextremal_spin", repr(spin))
    if not finite((energy, lz, theta)) or energy <= 0.0:
        raise ValidationError("invalid_fixture", "energy/lz/theta")

    sin_theta = math.sin(theta)
    cos_theta = math.cos(theta)
    # phi_KS=0: x+iy=(r+ia) sin(theta), z=r cos(theta).
    x = R_START * sin_theta
    y = spin * sin_theta
    z = R_START * cos_theta
    if abs(cos_theta) < 1.0e-15:
        z = 0.0
    geometry = ks.ks_geometry(x, y, z, spin)
    gradient = radial_gradient(geometry)

    # The radial covector k dr has exactly zero axial Killing momentum.
    # Add a minimal dphi component that yields the requested Lz at phi_KS=0.
    azimuthal = (0.0, lz / max(x, 1.0e-300), 0.0)

    def state_for(radial_covector: float) -> Canonical8:
        return (
            0.0,
            x,
            y,
            z,
            -energy,
            radial_covector * gradient[0] + azimuthal[0],
            radial_covector * gradient[1] + azimuthal[1],
            radial_covector * gradient[2] + azimuthal[2],
        )

    # 2H+1 is exactly quadratic in the one unknown canonical radial momentum.
    c = ks.two_hamiltonian(state_for(0.0), spin) + 1.0
    plus = ks.two_hamiltonian(state_for(1.0), spin) + 1.0
    minus = ks.two_hamiltonian(state_for(-1.0), spin) + 1.0
    aa = 0.5 * (plus + minus - 2.0 * c)
    bb = 0.5 * (plus - minus)
    discriminant = bb * bb - 4.0 * aa * c
    if not finite((aa, bb, c, discriminant)) or aa == 0.0 or discriminant < 0.0:
        raise ValidationError("no_timelike_radial_root", repr((aa, bb, c)))
    root = math.sqrt(discriminant)
    q = -0.5 * (bb + math.copysign(root, bb))
    candidates = (q / aa, c / q)
    classified = [
        (radial_velocity(ks, state_for(value), spin), state_for(value))
        for value in candidates
    ]
    selected = [state for dr, state in classified if (dr < 0.0) == inward]
    if len(selected) != 1:
        raise ValidationError("ambiguous_radial_branch", repr(classified))
    return selected[0]


def spatial_project(
    metric: Matrix4,
    u: Vector4,
    seed: Vector4,
    prior: Sequence[Vector4],
) -> Vector4:
    value = tuple(
        seed[mu] + u[mu] * dot_metric(metric, seed, u) for mu in range(4)
    )
    for axis in prior:
        coefficient = dot_metric(metric, value, axis)
        value = tuple(value[mu] - coefficient * axis[mu] for mu in range(4))
    norm2 = dot_metric(metric, value, value)
    if not math.isfinite(norm2) or norm2 <= 0.0:
        raise ValidationError("degenerate_tetrad_seed", repr(norm2))
    return tuple(component / math.sqrt(norm2) for component in value)  # type: ignore[return-value]


def initial_tetrad(ks: ModuleType, canonical: Canonical8, spin: float) -> Triad:
    geometry = ks.ks_geometry(canonical[1], canonical[2], canonical[3], spin)
    u = ks.hamiltonian_rhs(canonical, spin)[:4]
    r = geometry.r
    # At phi_KS=0 these ordered seeds are right=+phi, up=+z, back=+r.
    # Their flat-limit spatial determinant [right,up,back] is positive.
    seeds: tuple[Vector4, Vector4, Vector4] = (
        (0.0, -spin, r, 0.0),
        (0.0, 0.0, 0.0, 1.0),
        (0.0, 1.0, 0.0, 0.0),
    )
    built: list[Vector4] = []
    for seed in seeds:
        built.append(spatial_project(geometry.metric, u, seed, built))
    triad: Triad = tuple(built)  # type: ignore[assignment]
    gram = tetrad_metrics(ks, (*canonical, *triad[0], *triad[1], *triad[2]), spin)
    if gram["orientation"] <= 0.0:
        raise ValidationError(
            "left_handed_initial_seeds",
            f"orientation={gram['orientation']}",
        )
    return triad


def make_initial_state(ks: ModuleType, spin: float) -> Coupled20:
    canonical = solve_timelike_state(ks, spin)
    triad = initial_tetrad(ks, canonical, spin)
    state: Coupled20 = tuple((*canonical, *triad[0], *triad[1], *triad[2]))  # type: ignore[assignment]
    validate_initial_state(ks, state, spin)
    return state


def carter_q(ks: ModuleType, canonical: Canonical8, spin: float) -> float:
    geometry = ks.ks_geometry(canonical[1], canonical[2], canonical[3], spin)
    r = geometry.r
    cosine = canonical[3] / r
    sine2 = max(1.0 - cosine * cosine, 1.0e-300)
    sine = math.sqrt(sine2)
    cotangent = cosine / sine
    p_theta = (
        (canonical[5] * canonical[1] + canonical[6] * canonical[2])
        * cotangent
        - canonical[7] * r * sine
    )
    energy = -canonical[4]
    lz = canonical[1] * canonical[6] - canonical[2] * canonical[5]
    return p_theta * p_theta + cosine * cosine * (
        spin * spin * (1.0 - energy * energy) + lz * lz / sine2
    )


def future_slice_gamma(ks: ModuleType, canonical: Canonical8, spin: float) -> float:
    geometry = ks.ks_geometry(canonical[1], canonical[2], canonical[3], spin)
    u = ks.hamiltonian_rhs(canonical, spin)[:4]
    alpha = 1.0 / math.sqrt(1.0 + geometry.factor)
    return alpha * u[0]


def tetrad_metrics(
    ks: ModuleType, state: Coupled20, spin: float
) -> dict[str, float]:
    canonical: Canonical8 = tuple(state[:8])  # type: ignore[assignment]
    geometry = ks.ks_geometry(canonical[1], canonical[2], canonical[3], spin)
    u: Vector4 = ks.hamiltonian_rhs(canonical, spin)[:4]
    triad = unpack_triad(state)
    basis = (u, *triad)
    maximum = 0.0
    for row in range(4):
        for column in range(4):
            expected = -1.0 if row == column == 0 else (
                1.0 if row == column else 0.0
            )
            maximum = max(
                maximum,
                abs(
                    dot_metric(
                        geometry.metric,
                        basis[row],
                        basis[column],
                    )
                    - expected
                ),
            )
    u_space = max(
        abs(dot_metric(geometry.metric, u, axis)) for axis in triad
    )
    det_metric = determinant4(geometry.metric)
    if not math.isfinite(det_metric) or det_metric >= 0.0:
        raise ValidationError("invalid_metric_orientation", repr(det_metric))
    orientation = math.sqrt(-det_metric) * determinant4(basis)
    return {
        "gramMaxAbs": maximum,
        "uDotSpatialMaxAbs": u_space,
        "orientation": orientation,
    }


def canonical_metrics(
    ks: ModuleType, state: Coupled20, spin: float
) -> dict[str, float | bool]:
    canonical: Canonical8 = tuple(state[:8])  # type: ignore[assignment]
    geometry = ks.ks_geometry(canonical[1], canonical[2], canonical[3], spin)
    p_scale = max(1.0, fsum(value * value for value in canonical[4:8]))
    two_h_error = abs(ks.two_hamiltonian(canonical, spin) + 1.0) / p_scale
    lz = canonical[1] * canonical[6] - canonical[2] * canonical[5]
    q = carter_q(ks, canonical, spin)
    dr = radial_velocity(ks, canonical, spin)
    expected_dr = -math.sqrt(
        2.0 * geometry.r * (geometry.r * geometry.r + spin * spin)
    ) / (geometry.r * geometry.r)
    dr_error = abs(dr - expected_dr) / max(1.0, abs(expected_dr))
    tetrad = tetrad_metrics(ks, state, spin)
    return {
        "radiusM": geometry.r,
        "twoHPlusOneScaledAbs": two_h_error,
        "pT": canonical[4],
        "lz": lz,
        "carterQ": q,
        "equatorialZAbs": abs(canonical[3]),
        "equatorialPzAbs": abs(canonical[7]),
        "futureSliceGamma": future_slice_gamma(ks, canonical, spin),
        "radialVelocityMPerM": dr,
        "analyticRadialVelocityScaledAbs": dr_error,
        "finite": finite(state),
        **tetrad,
    }


def validate_initial_state(ks: ModuleType, state: Coupled20, spin: float) -> None:
    if not math.isfinite(spin):
        raise ValidationError("nonfinite_spin", repr(spin))
    if abs(spin) >= 1.0:
        raise ValidationError("superextremal_spin", repr(spin))
    if len(state) != 20 or not finite(state):
        raise ValidationError("nonfinite_state", "state must have 20 finite lanes")
    canonical: Canonical8 = tuple(state[:8])  # type: ignore[assignment]
    try:
        geometry = ks.ks_geometry(
            canonical[1], canonical[2], canonical[3], spin
        )
    except Exception as error:
        raise ValidationError("ring_singularity", str(error)) from error
    p_scale = max(1.0, fsum(value * value for value in canonical[4:8]))
    if abs(ks.two_hamiltonian(canonical, spin) + 1.0) / p_scale > 5.0e-12:
        raise ValidationError("nontimelike_hamiltonian", "2H must equal -1")
    if future_slice_gamma(ks, canonical, spin) <= 0.0:
        raise ValidationError("past_directed", "future slice energy is nonpositive")
    if abs(canonical[4] + 1.0) > 5.0e-12:
        raise ValidationError("wrong_specific_energy", repr(canonical[4]))
    lz = canonical[1] * canonical[6] - canonical[2] * canonical[5]
    if abs(lz) > 5.0e-12:
        raise ValidationError("wrong_axial_momentum", repr(lz))
    if (
        abs(canonical[3]) > 5.0e-12
        or abs(canonical[7]) > 5.0e-12
        or abs(carter_q(ks, canonical, spin)) > 5.0e-12
    ):
        raise ValidationError("non_equatorial_state", "z/Pz/Q must vanish")
    if radial_velocity(ks, canonical, spin) >= 0.0:
        raise ValidationError("non_infalling_branch", "dr/dtau must be negative")
    if geometry.r <= 0.0:
        raise ValidationError("ring_singularity", "r<=0")
    validate_tetrad(ks, state, spin)


def validate_tetrad(ks: ModuleType, state: Coupled20, spin: float) -> None:
    values = tetrad_metrics(ks, state, spin)
    if values["gramMaxAbs"] > 5.0e-11 or values["uDotSpatialMaxAbs"] > 5.0e-11:
        raise ValidationError("invalid_tetrad_gram", repr(values))
    if values["orientation"] <= 0.0:
        raise ValidationError("left_handed_tetrad", repr(values["orientation"]))


def radius(ks: ModuleType, state: Sequence[float], spin: float) -> float:
    return ks.ks_geometry(state[1], state[2], state[3], spin).r


def refine_radius_event(
    ks: ModuleType,
    spin: float,
    fixed_left: Coupled20,
    left_tau: float,
    right_state: Coupled20,
    right_tau: float,
    target_radius: float,
) -> EventRoot:
    f_left = radius(ks, fixed_left, spin) - target_radius
    f_right = radius(ks, right_state, spin) - target_radius
    if not (
        math.isfinite(left_tau)
        and math.isfinite(right_tau)
        and left_tau < right_tau
        and f_left > 0.0
        and f_right <= 0.0
    ):
        raise ValidationError(
            "invalid_event_bracket",
            repr((left_tau, right_tau, f_left, f_right)),
        )
    initial_lo = left_tau
    initial_hi = right_tau
    lo = left_tau
    hi = right_tau
    f_lo = f_left
    f_hi = f_right
    iterations = 0
    for iterations in range(1, 97):
        if hi - lo <= 5.0e-13:
            break
        mid = 0.5 * (lo + hi)
        middle = dp5_state(ks, fixed_left, mid - left_tau, spin)
        f_mid = radius(ks, middle, spin) - target_radius
        if not math.isfinite(f_mid):
            raise ValidationError("nonfinite_event_state", repr(f_mid))
        if f_mid > 0.0:
            lo, f_lo = mid, f_mid
        else:
            hi, f_hi = mid, f_mid
    root_tau = 0.5 * (lo + hi)
    root_state = dp5_state(ks, fixed_left, root_tau - left_tau, spin)
    residual = abs(radius(ks, root_state, spin) - target_radius)
    if not (f_lo >= 0.0 and f_hi <= 0.0):
        raise ValidationError("lost_event_bracket", repr((f_lo, f_hi)))
    return EventRoot(
        targetRadiusM=target_radius,
        initialLoTauM=initial_lo,
        initialHiTauM=initial_hi,
        finalLoTauM=lo,
        finalHiTauM=hi,
        finalFLoM=f_lo,
        finalFHiM=f_hi,
        rootTauM=root_tau,
        rootState=root_state,
        rootRadiusAbsM=residual,
        iterations=iterations,
    )


def integration_summary(
    ks: ModuleType,
    states: Sequence[Coupled20],
    initial: Coupled20,
    spin: float,
) -> dict[str, float | bool]:
    initial_pt = initial[4]
    initial_lz = initial[1] * initial[6] - initial[2] * initial[5]
    initial_orientation = tetrad_metrics(ks, initial, spin)["orientation"]
    rows = [canonical_metrics(ks, state, spin) for state in states]
    return {
        "allFinite": all(bool(row["finite"]) for row in rows),
        "radiusStrictlyDecreasing": all(
            float(rows[index + 1]["radiusM"]) < float(rows[index]["radiusM"])
            for index in range(len(rows) - 1)
        ),
        "maxScaledTwoHPlusOneAbs": max(
            float(row["twoHPlusOneScaledAbs"]) for row in rows
        ),
        "maxPtDriftAbs": max(abs(float(row["pT"]) - initial_pt) for row in rows),
        "maxLzScaledDrift": max(
            abs(float(row["lz"]) - initial_lz) / max(1.0, abs(initial_lz))
            for row in rows
        ),
        "maxEquatorialAbs": max(
            max(float(row["equatorialZAbs"]), float(row["equatorialPzAbs"]))
            for row in rows
        ),
        "maxCarterQAbs": max(abs(float(row["carterQ"])) for row in rows),
        "maxAnalyticRadialVelocityScaledAbs": max(
            float(row["analyticRadialVelocityScaledAbs"]) for row in rows
        ),
        "minimumFutureSliceGamma": min(
            float(row["futureSliceGamma"]) for row in rows
        ),
        "maxTetradGramAbs": max(float(row["gramMaxAbs"]) for row in rows),
        "maxUDotSpatialAbs": max(float(row["uDotSpatialMaxAbs"]) for row in rows),
        "minimumOrientation": min(float(row["orientation"]) for row in rows),
        "maxOrientationDriftAbs": max(
            abs(float(row["orientation"]) - initial_orientation) for row in rows
        ),
        "reorthonormalizationApplied": False,
    }


def compact_checkpoint(
    ks: ModuleType, label: str, tau: float, state: Coupled20, spin: float
) -> dict[str, Any]:
    metrics = canonical_metrics(ks, state, spin)
    return {
        "label": label,
        "tauM": tau,
        "eventKS": list(state[:4]),
        "canonicalP": list(state[4:8]),
        "tetrad": [list(axis) for axis in unpack_triad(state)],
        "metrics": metrics,
    }


def integrate_worldline(
    ks: ModuleType,
    spin: float,
    level: dict[str, float | str],
    *,
    max_accepted_steps: int = 200000,
    max_rejected_steps: int = 10000,
) -> IntegrationResult:
    initial = make_initial_state(ks, spin)
    r_plus = 1.0 + math.sqrt(1.0 - spin * spin)
    target = r_plus - INSIDE_DEPTH
    if target <= 0.0:
        raise ValidationError("invalid_inside_target", repr(target))
    rtol = float(level["rtol"])
    atol = float(level["atol"])
    max_step = float(level["maxStepM"])
    if not (
        finite((rtol, atol, max_step))
        and 0.0 < rtol < 1.0
        and 0.0 < atol < 1.0
        and 0.0 < max_step <= 0.1
    ):
        raise ValidationError("invalid_integrator_policy", repr(level))

    tau = 0.0
    state = initial
    step = min(0.01, max_step)
    accepted = 0
    rejected = 0
    minimum_step = math.inf
    maximum_step = 0.0
    maximum_error = 0.0
    horizon: EventRoot | None = None
    endpoint: EventRoot | None = None
    accepted_states: list[Coupled20] = [initial]

    while endpoint is None:
        if accepted >= max_accepted_steps:
            raise ValidationError(
                "step_budget_exhausted",
                f"accepted={accepted}, tau={tau}",
            )
        if rejected > max_rejected_steps:
            raise ValidationError(
                "reject_budget_exhausted",
                f"rejected={rejected}, tau={tau}",
            )
        if step < 1.0e-13:
            raise ValidationError("step_underflow", repr(step))
        if tau + step > 64.0:
            step = 64.0 - tau
        if step <= 0.0:
            raise ValidationError("proper_time_budget_exhausted", repr(tau))

        candidate, _, error = dp54_step(ks, state, step, spin)
        norm = error_norm(state, candidate, error, rtol, atol)
        if not math.isfinite(norm):
            raise ValidationError("nonfinite_error_estimate", repr(norm))
        maximum_error = max(maximum_error, norm)
        if norm > 1.0:
            rejected += 1
            factor = max(0.1, min(0.5, 0.9 * norm ** (-0.2)))
            step *= factor
            continue

        next_tau = tau + step
        current_radius = radius(ks, state, spin)
        next_radius = radius(ks, candidate, spin)
        if not next_radius < current_radius:
            raise ValidationError(
                "nonmonotonic_infall",
                repr((tau, current_radius, next_radius)),
            )

        accepted += 1
        minimum_step = min(minimum_step, step)
        maximum_step = max(maximum_step, step)

        if horizon is None and current_radius > r_plus >= next_radius:
            horizon = refine_radius_event(
                ks, spin, state, tau, candidate, next_tau, r_plus
            )
            accepted_states.append(horizon.rootState)
        if current_radius > target >= next_radius:
            endpoint = refine_radius_event(
                ks, spin, state, tau, candidate, next_tau, target
            )
            accepted_states.append(endpoint.rootState)
            break

        state = candidate
        tau = next_tau
        accepted_states.append(state)
        factor = 5.0 if norm == 0.0 else max(
            0.2, min(5.0, 0.9 * norm ** (-0.2))
        )
        step = min(max_step, step * factor)

    if horizon is None:
        raise ValidationError("horizon_not_crossed", f"spin={spin}")
    # Keep states in increasing radius-time order after inserting exact roots.
    accepted_states.sort(key=lambda value: radius(ks, value, spin), reverse=True)
    metrics = integration_summary(ks, accepted_states, initial, spin)
    checkpoints = (
        compact_checkpoint(ks, "initial", 0.0, initial, spin),
        compact_checkpoint(
            ks, "outer-horizon", horizon.rootTauM, horizon.rootState, spin
        ),
        compact_checkpoint(
            ks, "inside-endpoint", endpoint.rootTauM, endpoint.rootState, spin
        ),
    )
    return IntegrationResult(
        spin=spin,
        level=str(level["name"]),
        rPlusM=r_plus,
        targetRadiusM=target,
        initialState=initial,
        horizon=horizon,
        endpoint=endpoint,
        acceptedSteps=accepted,
        rejectedSteps=rejected,
        minimumStepM=minimum_step,
        maximumStepM=maximum_step,
        maximumErrorNorm=maximum_error,
        metrics=metrics,
        checkpoints=checkpoints,
    )


def adaptive_simpson(
    function: Callable[[float], float],
    lower: float,
    upper: float,
    tolerance: float = 2.0e-13,
) -> float:
    if not (math.isfinite(lower) and math.isfinite(upper) and lower < upper):
        raise ValidationError("invalid_quadrature_interval", repr((lower, upper)))

    def simpson(a: float, b: float, fa: float, fm: float, fb: float) -> float:
        return (b - a) * (fa + 4.0 * fm + fb) / 6.0

    fa = function(lower)
    fb = function(upper)
    middle = 0.5 * (lower + upper)
    fm = function(middle)
    whole = simpson(lower, upper, fa, fm, fb)

    def recurse(
        a: float,
        b: float,
        left_value: float,
        mid_value: float,
        right_value: float,
        parent: float,
        budget: float,
        depth: int,
    ) -> float:
        mid = 0.5 * (a + b)
        left_mid = 0.5 * (a + mid)
        right_mid = 0.5 * (mid + b)
        f_left_mid = function(left_mid)
        f_right_mid = function(right_mid)
        left = simpson(a, mid, left_value, f_left_mid, mid_value)
        right = simpson(mid, b, mid_value, f_right_mid, right_value)
        correction = left + right - parent
        if depth <= 0:
            raise ValidationError("quadrature_depth_exhausted", repr((a, b)))
        if abs(correction) <= 15.0 * budget:
            return left + right + correction / 15.0
        return recurse(
            a,
            mid,
            left_value,
            f_left_mid,
            mid_value,
            left,
            0.5 * budget,
            depth - 1,
        ) + recurse(
            mid,
            b,
            mid_value,
            f_right_mid,
            right_value,
            right,
            0.5 * budget,
            depth - 1,
        )

    return recurse(lower, upper, fa, fm, fb, whole, tolerance, 30)


def analytic_proper_time(spin: float, radius_end: float) -> float:
    def d_tau_d_r(radius_value: float) -> float:
        return radius_value * radius_value / math.sqrt(
            2.0
            * radius_value
            * (radius_value * radius_value + spin * spin)
        )

    return adaptive_simpson(d_tau_d_r, radius_end, R_START)


def schwarzschild_ingoing_ef_comparison(
    ks: ModuleType, state: Coupled20
) -> dict[str, float]:
    """Compare a=0 Cartesian KS against the exact ingoing-EF E=1 solution.

    For Schwarzschild, advanced time is v=T+r.  The additive constant is
    chosen so that T=0 and r=8 give v=8 at the initial event.
    """

    canonical: Canonical8 = tuple(state[:8])  # type: ignore[assignment]
    geometry = ks.ks_geometry(canonical[1], canonical[2], canonical[3], 0.0)
    radius_value = geometry.r
    speed = math.sqrt(2.0 / radius_value)
    initial_speed = math.sqrt(2.0 / R_START)

    def primitive(value: float) -> float:
        return 4.0 * (
            math.log((1.0 + value) / value)
            - 1.0 / value
            + 0.5 / (value * value)
            - 1.0 / (3.0 * value**3)
        )

    expected_v = (
        R_START + primitive(speed) - primitive(initial_speed)
    )
    observed_v = canonical[0] + radius_value
    u = ks.hamiltonian_rhs(canonical, 0.0)[:4]
    observed_u_v = u[0] + radial_velocity(ks, canonical, 0.0)
    expected_u_v = 1.0 / (1.0 + speed)
    return {
        "radiusM": radius_value,
        "observedAdvancedTime": observed_v,
        "expectedAdvancedTime": expected_v,
        "eventScaledAbs": abs(observed_v - expected_v)
        / max(1.0, abs(expected_v)),
        "observedUAdvanced": observed_u_v,
        "expectedUAdvanced": expected_u_v,
        "velocityScaledAbs": abs(observed_u_v - expected_u_v)
        / max(1.0, abs(expected_u_v)),
    }


def spheroidal_phi(ks: ModuleType, state: Sequence[float], spin: float) -> float:
    geometry = ks.ks_geometry(state[1], state[2], state[3], spin)
    return math.atan2(
        geometry.r * state[2] - spin * state[1],
        geometry.r * state[1] + spin * state[2],
    )


def event_as_dict(event: EventRoot) -> dict[str, Any]:
    return {
        "targetRadiusM": event.targetRadiusM,
        "initialBracketTauM": [event.initialLoTauM, event.initialHiTauM],
        "finalBracketTauM": [event.finalLoTauM, event.finalHiTauM],
        "finalBracketFM": [event.finalFLoM, event.finalFHiM],
        "rootTauM": event.rootTauM,
        "rootRadiusAbsM": event.rootRadiusAbsM,
        "iterations": event.iterations,
    }


def result_as_dict(result: IntegrationResult) -> dict[str, Any]:
    return {
        "spin": result.spin,
        "level": result.level,
        "rPlusM": result.rPlusM,
        "targetRadiusM": result.targetRadiusM,
        "acceptedSteps": result.acceptedSteps,
        "rejectedSteps": result.rejectedSteps,
        "minimumStepM": result.minimumStepM,
        "maximumStepM": result.maximumStepM,
        "maximumAttemptErrorNorm": result.maximumErrorNorm,
        "horizon": event_as_dict(result.horizon),
        "endpoint": event_as_dict(result.endpoint),
        "metrics": result.metrics,
        "checkpoints": list(result.checkpoints),
    }


def validate_abi_descriptor(descriptor: dict[str, Any]) -> None:
    state = descriptor.get("ObserverStateV2", {})
    header = descriptor.get("ObserverWorldlineHeaderKSV2", {})
    sample = descriptor.get("ObserverWorldlineSampleKSV2", {})
    if state.get("version") != 2:
        raise ValidationError("abi_state_version", repr(state.get("version")))
    if state.get("byteSize") != 128:
        raise ValidationError("abi_state_byte_size", repr(state.get("byteSize")))
    if state.get("flags") != 0:
        raise ValidationError("abi_state_flags", repr(state.get("flags")))
    if state.get("reserved") != 0:
        raise ValidationError("abi_state_reserved", repr(state.get("reserved")))
    fields = state.get("fields")
    expected_offsets = (0, 16, 32, 48, 64, 80, 96, 112)
    if not isinstance(fields, list) or tuple(
        field.get("offset") for field in fields
    ) != expected_offsets:
        raise ValidationError("abi_state_offsets", repr(fields))
    if header.get("version") != 2 or header.get("byteSize") != 64:
        raise ValidationError("abi_schedule_header", repr(header))
    if header.get("flags") != 0 or header.get("reserved") != 0:
        raise ValidationError("abi_schedule_reserved", repr(header))
    if header.get("sampleByteSize") != 160:
        raise ValidationError("abi_schedule_stride", repr(header))
    if (
        sample.get("byteSize") != 160
        or sample.get("observerOffset") != 0
        or sample.get("timingOffset") != 128
        or sample.get("indicesOffset") != 144
    ):
        raise ValidationError("abi_sample_layout", repr(sample))
    if not descriptor.get("declaredOnly"):
        raise ValidationError("abi_false_implementation_claim", "must be declared-only")
    if descriptor.get("implementedInSwift") or descriptor.get(
        "implementedInDefaultMetal"
    ):
        raise ValidationError("abi_false_implementation_claim", repr(descriptor))


def expected_rejection(
    identifier: str,
    expected_code: str,
    operation: Callable[[], Any],
) -> dict[str, Any]:
    try:
        operation()
    except ValidationError as error:
        return {
            "id": identifier,
            "expectedCode": expected_code,
            "observedCode": error.code,
            "rejected": error.code == expected_code,
            "detail": error.detail,
        }
    except Exception as error:
        return {
            "id": identifier,
            "expectedCode": expected_code,
            "observedCode": type(error).__name__,
            "rejected": False,
            "detail": str(error),
        }
    return {
        "id": identifier,
        "expectedCode": expected_code,
        "observedCode": "accepted",
        "rejected": False,
        "detail": "mutation was accepted",
    }


def mutation_suite(ks: ModuleType) -> list[dict[str, Any]]:
    spin = 0.9
    valid = make_initial_state(ks, spin)
    rows: list[dict[str, Any]] = []

    nonfinite = list(valid)
    nonfinite[2] = math.nan
    rows.append(
        expected_rejection(
            "nonfinite-event",
            "nonfinite_state",
            lambda: validate_initial_state(ks, tuple(nonfinite), spin),
        )
    )
    rows.append(
        expected_rejection(
            "nonfinite-spin",
            "nonfinite_spin",
            lambda: validate_initial_state(ks, valid, math.inf),
        )
    )
    rows.append(
        expected_rejection(
            "superextremal-spin",
            "superextremal_spin",
            lambda: validate_initial_state(ks, valid, 1.001),
        )
    )
    ring = list(valid)
    ring[1:4] = (0.0, 0.0, 0.0)
    rows.append(
        expected_rejection(
            "ring-disk-branch",
            "ring_singularity",
            lambda: validate_initial_state(ks, tuple(ring), spin),
        )
    )
    past = list(valid)
    past[4:8] = [-value for value in past[4:8]]
    rows.append(
        expected_rejection(
            "past-directed",
            "past_directed",
            lambda: validate_initial_state(ks, tuple(past), spin),
        )
    )
    zero_p = list(valid)
    zero_p[4:8] = (0.0, 0.0, 0.0, 0.0)
    rows.append(
        expected_rejection(
            "nontimelike-zero-covector",
            "nontimelike_hamiltonian",
            lambda: validate_initial_state(ks, tuple(zero_p), spin),
        )
    )

    wrong_energy_canonical = solve_timelike_state(ks, spin, energy=0.95)
    wrong_energy_triad = initial_tetrad(ks, wrong_energy_canonical, spin)
    wrong_energy: Coupled20 = tuple(
        (
            *wrong_energy_canonical,
            *wrong_energy_triad[0],
            *wrong_energy_triad[1],
            *wrong_energy_triad[2],
        )
    )  # type: ignore[assignment]
    rows.append(
        expected_rejection(
            "wrong-specific-energy",
            "wrong_specific_energy",
            lambda: validate_initial_state(ks, wrong_energy, spin),
        )
    )

    wrong_lz_canonical = solve_timelike_state(ks, spin, lz=0.05)
    wrong_lz_triad = initial_tetrad(ks, wrong_lz_canonical, spin)
    wrong_lz: Coupled20 = tuple(
        (
            *wrong_lz_canonical,
            *wrong_lz_triad[0],
            *wrong_lz_triad[1],
            *wrong_lz_triad[2],
        )
    )  # type: ignore[assignment]
    rows.append(
        expected_rejection(
            "wrong-axial-momentum",
            "wrong_axial_momentum",
            lambda: validate_initial_state(ks, wrong_lz, spin),
        )
    )

    off_equator_canonical = solve_timelike_state(ks, spin, theta=1.4)
    off_equator_triad = initial_tetrad(ks, off_equator_canonical, spin)
    off_equator: Coupled20 = tuple(
        (
            *off_equator_canonical,
            *off_equator_triad[0],
            *off_equator_triad[1],
            *off_equator_triad[2],
        )
    )  # type: ignore[assignment]
    rows.append(
        expected_rejection(
            "non-equatorial",
            "non_equatorial_state",
            lambda: validate_initial_state(ks, off_equator, spin),
        )
    )

    outgoing_canonical = solve_timelike_state(ks, spin, inward=False)
    outgoing_triad = initial_tetrad(ks, outgoing_canonical, spin)
    outgoing: Coupled20 = tuple(
        (
            *outgoing_canonical,
            *outgoing_triad[0],
            *outgoing_triad[1],
            *outgoing_triad[2],
        )
    )  # type: ignore[assignment]
    rows.append(
        expected_rejection(
            "outgoing-branch",
            "non_infalling_branch",
            lambda: validate_initial_state(ks, outgoing, spin),
        )
    )

    bad_gram = list(valid)
    bad_gram[8:12] = [1.01 * value for value in bad_gram[8:12]]
    rows.append(
        expected_rejection(
            "scaled-tetrad-axis",
            "invalid_tetrad_gram",
            lambda: validate_initial_state(ks, tuple(bad_gram), spin),
        )
    )
    left_handed = list(valid)
    left_handed[8:12], left_handed[12:16] = (
        left_handed[12:16],
        left_handed[8:12],
    )
    rows.append(
        expected_rejection(
            "left-handed-tetrad",
            "left_handed_tetrad",
            lambda: validate_initial_state(ks, tuple(left_handed), spin),
        )
    )

    for identifier, key, value, expected in (
        ("abi-version", ("ObserverStateV2", "version"), 3, "abi_state_version"),
        ("abi-byte-size", ("ObserverStateV2", "byteSize"), 112, "abi_state_byte_size"),
        ("abi-flags", ("ObserverStateV2", "flags"), 1, "abi_state_flags"),
        ("abi-reserved", ("ObserverStateV2", "reserved"), 7, "abi_state_reserved"),
    ):
        mutant = copy.deepcopy(FUTURE_ABI)
        mutant[key[0]][key[1]] = value
        rows.append(
            expected_rejection(
                identifier,
                expected,
                lambda mutant=mutant: validate_abi_descriptor(mutant),
            )
        )

    rows.append(
        expected_rejection(
            "step-budget",
            "step_budget_exhausted",
            lambda: integrate_worldline(
                ks,
                spin,
                CONVERGENCE_LEVELS[0],
                max_accepted_steps=1,
            ),
        )
    )
    rows.append(
        expected_rejection(
            "invalid-event-bracket",
            "invalid_event_bracket",
            lambda: refine_radius_event(
                ks,
                spin,
                valid,
                0.0,
                dp5_state(ks, valid, 0.001, spin),
                0.001,
                0.5,
            ),
        )
    )
    return rows


def max_metric(results: Sequence[IntegrationResult], key: str) -> float:
    return max(float(result.metrics[key]) for result in results)


def core_validation(ks: ModuleType) -> dict[str, Any]:
    validate_abi_descriptor(FUTURE_ABI)
    by_spin: dict[float, list[IntegrationResult]] = {}
    all_results: list[IntegrationResult] = []
    for spin in SPINS:
        levels = [
            integrate_worldline(ks, spin, level) for level in CONVERGENCE_LEVELS
        ]
        by_spin[spin] = levels
        all_results.extend(levels)

    convergence_rows: list[dict[str, Any]] = []
    analytic_rows: list[dict[str, Any]] = []
    for spin, levels in by_spin.items():
        coarse, medium, fine = levels
        state_coarse_medium = scaled_difference(
            coarse.endpoint.rootState[:8], medium.endpoint.rootState[:8]
        )
        state_medium_fine = scaled_difference(
            medium.endpoint.rootState[:8], fine.endpoint.rootState[:8]
        )
        tetrad_coarse_medium = scaled_difference(
            coarse.endpoint.rootState[8:], medium.endpoint.rootState[8:]
        )
        tetrad_medium_fine = scaled_difference(
            medium.endpoint.rootState[8:], fine.endpoint.rootState[8:]
        )
        horizon_coarse_medium = abs(
            coarse.horizon.rootTauM - medium.horizon.rootTauM
        )
        horizon_medium_fine = abs(
            medium.horizon.rootTauM - fine.horizon.rootTauM
        )
        endpoint_coarse_medium = abs(
            coarse.endpoint.rootTauM - medium.endpoint.rootTauM
        )
        endpoint_medium_fine = abs(
            medium.endpoint.rootTauM - fine.endpoint.rootTauM
        )
        convergence_rows.append(
            {
                "spin": spin,
                "horizonTauCoarseMediumAbsM": horizon_coarse_medium,
                "horizonTauMediumFineAbsM": horizon_medium_fine,
                "endpointTauCoarseMediumAbsM": endpoint_coarse_medium,
                "endpointTauMediumFineAbsM": endpoint_medium_fine,
                "endpointStateCoarseMediumScaledAbs": state_coarse_medium,
                "endpointStateMediumFineScaledAbs": state_medium_fine,
                "endpointTetradCoarseMediumScaledAbs": tetrad_coarse_medium,
                "endpointTetradMediumFineScaledAbs": tetrad_medium_fine,
                "horizonRefinementImproved": horizon_medium_fine
                <= max(
                    THRESHOLDS["convergenceRoundoffFloor"],
                    1.1 * horizon_coarse_medium,
                ),
                "endpointRefinementImproved": endpoint_medium_fine
                <= max(
                    THRESHOLDS["convergenceRoundoffFloor"],
                    1.1 * endpoint_coarse_medium,
                ),
                "stateRefinementImproved": state_medium_fine
                <= max(
                    THRESHOLDS["convergenceRoundoffFloor"],
                    1.1 * state_coarse_medium,
                ),
                "tetradRefinementImproved": tetrad_medium_fine
                <= max(
                    THRESHOLDS["convergenceRoundoffFloor"],
                    1.1 * tetrad_coarse_medium,
                ),
            }
        )
        analytic_horizon = analytic_proper_time(spin, fine.rPlusM)
        analytic_endpoint = analytic_proper_time(spin, fine.targetRadiusM)
        analytic_rows.append(
            {
                "spin": spin,
                "analyticHorizonTauM": analytic_horizon,
                "integratedHorizonTauM": fine.horizon.rootTauM,
                "horizonTauAbsM": abs(
                    fine.horizon.rootTauM - analytic_horizon
                ),
                "analyticEndpointTauM": analytic_endpoint,
                "integratedEndpointTauM": fine.endpoint.rootTauM,
                "endpointTauAbsM": abs(
                    fine.endpoint.rootTauM - analytic_endpoint
                ),
            }
        )

    reflection_rows: list[dict[str, Any]] = []
    for magnitude in (0.9, 0.998):
        negative = by_spin[-magnitude][-1]
        positive = by_spin[magnitude][-1]
        phi_negative = spheroidal_phi(
            ks, negative.endpoint.rootState, -magnitude
        )
        phi_positive = spheroidal_phi(
            ks, positive.endpoint.rootState, magnitude
        )
        reflection_rows.append(
            {
                "absSpin": magnitude,
                "horizonTauAbsM": abs(
                    negative.horizon.rootTauM - positive.horizon.rootTauM
                ),
                "endpointTauAbsM": abs(
                    negative.endpoint.rootTauM - positive.endpoint.rootTauM
                ),
                "phiNegative": phi_negative,
                "phiPositive": phi_positive,
                "phiAntisymmetryAbs": abs(phi_negative + phi_positive),
                "oppositeDraggingSigns": phi_negative * phi_positive < 0.0,
            }
        )

    schwarzschild_fine = by_spin[0.0][-1]
    schwarzschild_ef_rows = [
        {
            "label": label,
            **schwarzschild_ingoing_ef_comparison(ks, state),
        }
        for label, state in (
            ("initial", schwarzschild_fine.initialState),
            ("outer-horizon", schwarzschild_fine.horizon.rootState),
            ("inside-endpoint", schwarzschild_fine.endpoint.rootState),
        )
    ]

    mutations = mutation_suite(ks)
    fine_results = [by_spin[spin][-1] for spin in SPINS]
    metrics = {
        "spinCount": len(SPINS),
        "integrationCount": len(all_results),
        "fineAcceptedStepsTotal": sum(item.acceptedSteps for item in fine_results),
        "fineRejectedStepsTotal": sum(item.rejectedSteps for item in fine_results),
        "maxInitialTwoHPlusOneAbs": max(
            abs(ks.two_hamiltonian(tuple(item.initialState[:8]), item.spin) + 1.0)
            for item in fine_results
        ),
        "maxScaledTwoHPlusOneAbs": max_metric(
            fine_results, "maxScaledTwoHPlusOneAbs"
        ),
        "maxPtDriftAbs": max_metric(fine_results, "maxPtDriftAbs"),
        "maxLzScaledDrift": max_metric(fine_results, "maxLzScaledDrift"),
        "maxEquatorialAbs": max_metric(fine_results, "maxEquatorialAbs"),
        "maxCarterQAbs": max_metric(fine_results, "maxCarterQAbs"),
        "maxAnalyticRadialVelocityScaledAbs": max_metric(
            fine_results, "maxAnalyticRadialVelocityScaledAbs"
        ),
        "minimumFutureSliceGamma": min(
            float(item.metrics["minimumFutureSliceGamma"]) for item in fine_results
        ),
        "maxTetradGramAbs": max_metric(fine_results, "maxTetradGramAbs"),
        "maxUDotSpatialAbs": max_metric(fine_results, "maxUDotSpatialAbs"),
        "maxOrientationDriftAbs": max_metric(
            fine_results, "maxOrientationDriftAbs"
        ),
        "minimumOrientation": min(
            float(item.metrics["minimumOrientation"]) for item in fine_results
        ),
        "maxHorizonFinalBracketWidthM": max(
            item.horizon.finalHiTauM - item.horizon.finalLoTauM
            for item in fine_results
        ),
        "maxHorizonRootRadiusAbsM": max(
            item.horizon.rootRadiusAbsM for item in fine_results
        ),
        "minimumInsideDepthM": min(
            item.rPlusM - radius(ks, item.endpoint.rootState, item.spin)
            for item in fine_results
        ),
        "maxConvergenceHorizonTauAbsM": max(
            row["horizonTauMediumFineAbsM"] for row in convergence_rows
        ),
        "maxConvergenceEndpointTauAbsM": max(
            row["endpointTauMediumFineAbsM"] for row in convergence_rows
        ),
        "maxConvergenceEndpointStateScaledAbs": max(
            row["endpointStateMediumFineScaledAbs"] for row in convergence_rows
        ),
        "maxConvergenceEndpointTetradScaledAbs": max(
            row["endpointTetradMediumFineScaledAbs"] for row in convergence_rows
        ),
        "maxAnalyticHorizonTauAbsM": max(
            row["horizonTauAbsM"] for row in analytic_rows
        ),
        "maxAnalyticEndpointTauAbsM": max(
            row["endpointTauAbsM"] for row in analytic_rows
        ),
        "maxSchwarzschildEFEventScaledAbs": max(
            row["eventScaledAbs"] for row in schwarzschild_ef_rows
        ),
        "maxSchwarzschildEFVelocityScaledAbs": max(
            row["velocityScaledAbs"] for row in schwarzschild_ef_rows
        ),
        "maxSpinReflectionTauAbsM": max(
            max(row["horizonTauAbsM"], row["endpointTauAbsM"])
            for row in reflection_rows
        ),
        "maxSpinReflectionPhiAbs": max(
            row["phiAntisymmetryAbs"] for row in reflection_rows
        ),
        "negativeControlCount": len(mutations),
        "negativeControlsRejected": sum(
            1 for row in mutations if row["rejected"]
        ),
    }
    checks = {
        "allFiveSignedSpinsExecuted": metrics["spinCount"] == 5,
        "allConvergenceLevelsExecuted": metrics["integrationCount"] == 15,
        "initialHamiltonian": metrics["maxInitialTwoHPlusOneAbs"]
        <= THRESHOLDS["initialTwoHPlusOneAbs"],
        "timelikeHamiltonianConserved": metrics["maxScaledTwoHPlusOneAbs"]
        <= THRESHOLDS["maxScaledTwoHPlusOneAbs"],
        "killingPtConserved": metrics["maxPtDriftAbs"]
        <= THRESHOLDS["maxPtDriftAbs"],
        "killingLzConserved": metrics["maxLzScaledDrift"]
        <= THRESHOLDS["maxLzScaledDrift"],
        "equatorialPlanePreserved": metrics["maxEquatorialAbs"]
        <= THRESHOLDS["maxEquatorialAbs"],
        "carterQPreserved": metrics["maxCarterQAbs"]
        <= THRESHOLDS["maxCarterQAbs"],
        "separatedRadialVelocityAgreement": metrics[
            "maxAnalyticRadialVelocityScaledAbs"
        ]
        <= THRESHOLDS["maxAnalyticRadialVelocityScaledAbs"],
        "futureDirectedEverywhere": metrics["minimumFutureSliceGamma"]
        >= THRESHOLDS["minimumFutureSliceGamma"],
        "tetradGramPreserved": metrics["maxTetradGramAbs"]
        <= THRESHOLDS["maxTetradGramAbs"],
        "tetradRestSpacePreserved": metrics["maxUDotSpatialAbs"]
        <= THRESHOLDS["maxUDotSpatialAbs"],
        "tetradOrientationPreserved": metrics["maxOrientationDriftAbs"]
        <= THRESHOLDS["maxOrientationDriftAbs"]
        and metrics["minimumOrientation"] >= THRESHOLDS["minimumOrientation"],
        "noReorthonormalization": all(
            item.metrics["reorthonormalizationApplied"] is False
            for item in all_results
        ),
        "horizonBracketsConverged": metrics["maxHorizonFinalBracketWidthM"]
        <= THRESHOLDS["horizonFinalBracketWidthM"],
        "horizonRootsOnSurface": metrics["maxHorizonRootRadiusAbsM"]
        <= THRESHOLDS["horizonRootRadiusAbsM"],
        "continuedInsideHorizon": metrics["minimumInsideDepthM"]
        >= THRESHOLDS["minimumInsideDepthM"],
        "horizonTauConverged": metrics["maxConvergenceHorizonTauAbsM"]
        <= THRESHOLDS["convergenceHorizonTauAbsM"],
        "endpointTauConverged": metrics["maxConvergenceEndpointTauAbsM"]
        <= THRESHOLDS["convergenceEndpointTauAbsM"],
        "endpointStateConverged": metrics[
            "maxConvergenceEndpointStateScaledAbs"
        ]
        <= THRESHOLDS["convergenceEndpointStateScaledAbs"],
        "endpointTetradConverged": metrics[
            "maxConvergenceEndpointTetradScaledAbs"
        ]
        <= THRESHOLDS["convergenceEndpointTetradScaledAbs"],
        "refinementDirectionImproved": all(
            row["horizonRefinementImproved"]
            and row["endpointRefinementImproved"]
            and row["stateRefinementImproved"]
            and row["tetradRefinementImproved"]
            for row in convergence_rows
        ),
        "analyticHorizonTauAgreement": metrics["maxAnalyticHorizonTauAbsM"]
        <= THRESHOLDS["analyticHorizonTauAbsM"],
        "analyticEndpointTauAgreement": metrics["maxAnalyticEndpointTauAbsM"]
        <= THRESHOLDS["analyticEndpointTauAbsM"],
        "schwarzschildIngoingEFEventAgreement": metrics[
            "maxSchwarzschildEFEventScaledAbs"
        ]
        <= THRESHOLDS["schwarzschildEFEventScaledAbs"],
        "schwarzschildIngoingEFVelocityAgreement": metrics[
            "maxSchwarzschildEFVelocityScaledAbs"
        ]
        <= THRESHOLDS["schwarzschildEFVelocityScaledAbs"],
        "signedSpinRadialSymmetry": metrics["maxSpinReflectionTauAbsM"]
        <= THRESHOLDS["spinReflectionTauAbsM"],
        "signedSpinDraggingAntisymmetry": metrics["maxSpinReflectionPhiAbs"]
        <= THRESHOLDS["spinReflectionPhiAbs"]
        and all(row["oppositeDraggingSigns"] for row in reflection_rows),
        "futureAbiDescriptorValid": True,
        "futureAbiNotClaimedImplemented": FUTURE_ABI["declaredOnly"]
        and not FUTURE_ABI["implementedInSwift"]
        and not FUTURE_ABI["implementedInDefaultMetal"],
        "allFailClosedMutationsRejected": metrics["negativeControlsRejected"]
        == metrics["negativeControlCount"],
    }
    return {
        "checks": checks,
        "metrics": metrics,
        "cases": [result_as_dict(result) for result in all_results],
        "convergence": convergence_rows,
        "analyticSeparability": analytic_rows,
        "schwarzschildIngoingEF": schwarzschild_ef_rows,
        "signedSpinReflection": reflection_rows,
        "negativeControls": mutations,
        "_fineResults": fine_results,
    }


def run_blacklight_external(
    ks: ModuleType,
    fine_results: Sequence[IntegrationResult],
    out_dir: Path,
    archive: Path,
    image_name: str,
) -> dict[str, Any]:
    adapter = load_module(
        BLACKLIGHT_ADAPTER,
        "bh_timelike_blacklight_adapter",
        (
            "safe_extract",
            "verify_sources",
            "inspect_image",
            "package_inventory",
            "build_blacklight",
            "symbol_attestation",
            "execute_harness",
            "parse_output",
            "verify_nonfinite_output_tamper_rejected",
            "expected_inverse_derivative",
            "scaled_difference",
            "flatten",
        ),
    )
    work = out_dir / "blacklight_external"
    if work.exists():
        raise ValidationError(
            "external_output_exists",
            f"refusing to overwrite {work}",
        )
    work.mkdir(parents=True)
    image = adapter.inspect_image(image_name)
    inventory_path = work / "container_packages.txt"
    inventory = adapter.package_inventory(image_name, inventory_path)
    source = adapter.safe_extract(archive, work / "source")
    before = adapter.verify_sources(source)
    binary, harness, build_commands = adapter.build_blacklight(
        source, work, image_name
    )
    after = adapter.verify_sources(source)
    if before != after:
        raise ValidationError("external_source_changed", "Blacklight build mutated source")
    symbols = adapter.symbol_attestation(source, work, image_name, harness)

    nodes: list[tuple[str, float, Canonical8]] = []
    for result in fine_results:
        nodes.extend(
            (
                (f"a{result.spin:+.3f}-initial", result.spin, tuple(result.initialState[:8])),
                (
                    f"a{result.spin:+.3f}-horizon",
                    result.spin,
                    tuple(result.horizon.rootState[:8]),
                ),
                (
                    f"a{result.spin:+.3f}-inside",
                    result.spin,
                    tuple(result.endpoint.rootState[:8]),
                ),
            )
        )
    fixture = work / "timelike_nodes.tsv"
    fixture.write_text(
        "\n".join(
            "\t".join(
                ("NODE", identifier, format(spin, ".17g"))
                + tuple(format(value, ".17g") for value in state)
            )
            for identifier, spin, state in nodes
        )
        + "\n",
        encoding="utf-8",
    )
    output, run_command = adapter.execute_harness(
        source, work, image_name, harness, fixture
    )
    parsed = adapter.parse_output(output)
    tamper = adapter.verify_nonfinite_output_tamper_rejected(output, work)
    rows: list[dict[str, Any]] = []
    for identifier, spin, state in nodes:
        observed = parsed["nodes"].get(identifier)
        if observed is None:
            raise ValidationError("external_missing_node", identifier)
        geometry = ks.ks_geometry(state[1], state[2], state[3], spin)
        rows.append(
            {
                "id": identifier,
                "spin": spin,
                "radiusScaledAbs": abs(observed["radius"] - geometry.r)
                / max(1.0, abs(geometry.r)),
                "metricScaledAbs": adapter.scaled_difference(
                    observed["metric"], adapter.flatten(geometry.metric)
                ),
                "inverseScaledAbs": adapter.scaled_difference(
                    observed["inverse"], adapter.flatten(geometry.inverse)
                ),
                "inverseDerivativeScaledAbs": adapter.scaled_difference(
                    observed["derivative"],
                    adapter.expected_inverse_derivative(geometry),
                ),
                "rhsScaledAbs": adapter.scaled_difference(
                    observed["rhs"], ks.hamiltonian_rhs(state, spin)
                ),
            }
        )

    metrics = {
        "nodeCount": len(rows),
        "maxRadiusScaledAbs": max(row["radiusScaledAbs"] for row in rows),
        "maxMetricScaledAbs": max(row["metricScaledAbs"] for row in rows),
        "maxInverseScaledAbs": max(row["inverseScaledAbs"] for row in rows),
        "maxInverseDerivativeScaledAbs": max(
            row["inverseDerivativeScaledAbs"] for row in rows
        ),
        "maxRhsScaledAbs": max(row["rhsScaledAbs"] for row in rows),
    }
    checks = {
        "allTimelikeNodesExecuted": metrics["nodeCount"] == 15,
        "archivePinned": adapter.sha256(archive)
        == adapter.BLACKLIGHT_ARCHIVE_SHA256,
        "sourceMembersPinned": after == adapter.PINNED_SOURCE_HASHES,
        "imagePinned": image["id"] == adapter.BLACKLIGHT_IMAGE_ID,
        "packagesPinned": inventory == adapter.EXPECTED_PACKAGES,
        "binaryPinned": adapter.sha256(binary)
        == adapter.BLACKLIGHT_EXECUTABLE_SHA256,
        "actualSymbolsLinked": not symbols["missingSymbols"],
        "actualCallSitesAttested": not symbols["missingCallSites"],
        "nonfiniteOutputTamperRejected": tamper["rejected"],
        "radiusAgreement": metrics["maxRadiusScaledAbs"]
        <= THRESHOLDS["externalRadiusScaledAbs"],
        "metricAgreement": metrics["maxMetricScaledAbs"]
        <= THRESHOLDS["externalMetricScaledAbs"],
        "inverseAgreement": metrics["maxInverseScaledAbs"]
        <= THRESHOLDS["externalInverseScaledAbs"],
        "inverseDerivativeAgreement": metrics["maxInverseDerivativeScaledAbs"]
        <= THRESHOLDS["externalInverseDerivativeScaledAbs"],
        "rhsAgreement": metrics["maxRhsScaledAbs"]
        <= THRESHOLDS["externalRhsScaledAbs"],
        "containsNoCopiedProjectMetricOrRhs": True,
    }
    return {
        "status": "PASS-SCOPED" if all(checks.values()) else "FAIL-SCOPED",
        "passed": all(checks.values()),
        "actualBlacklightCodeExecuted": True,
        "scope": (
            "Pristine pinned Blacklight Cartesian-KS radius, covariant metric, "
            "inverse, analytic inverse derivative, and canonical RHS at 15 "
            "timelike initial/horizon/interior nodes."
        ),
        "notValidated": (
            "Blacklight top-level integrator, project production code, tetrad "
            "transport, production ABI, renderer dispatch, or images."
        ),
        "metrics": metrics,
        "checks": checks,
        "rows": rows,
        "provenance": {
            "commit": adapter.BLACKLIGHT_COMMIT,
            "archive": str(archive),
            "archiveSha256": adapter.sha256(archive),
            "sourceHashes": after,
            "image": image,
            "packageInventory": inventory,
            "binarySha256": adapter.sha256(binary),
            "harnessSha256": adapter.sha256(harness),
            "symbolAttestation": symbols,
            "buildCommands": build_commands,
            "runCommand": run_command,
            "inputSha256": sha256(fixture),
            "outputSha256": sha256(output),
            "adapterPath": str(BLACKLIGHT_ADAPTER),
            "adapterSha256": sha256(BLACKLIGHT_ADAPTER),
            "containsBlacklightMetricOrRhsTranscription": False,
        },
    }


def external_result(
    mode: str,
    operation: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    if mode == "off":
        return {
            "mode": mode,
            "status": "NOT-RUN",
            "passed": False,
            "externalCodeAgreement": False,
            "blocker": "external mode disabled",
        }
    try:
        result = operation()
        return {
            "mode": mode,
            "externalCodeAgreement": bool(result.get("passed")),
            **result,
        }
    except Exception as error:
        return {
            "mode": mode,
            "status": "BLOCKED",
            "passed": False,
            "externalCodeAgreement": False,
            "blockerType": type(error).__name__,
            "blocker": str(error),
            "syntheticFallbackUsed": False,
        }


def strip_private(core: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in core.items() if not key.startswith("_")}


def write_report(args: argparse.Namespace) -> tuple[Path, dict[str, Any]]:
    out_dir: Path = args.out_dir
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ValidationError(
            "output_directory_not_empty",
            f"refusing to mix evidence in {out_dir}",
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    ks = load_ks_reference()
    core = core_validation(ks)
    core_public = strip_private(core)
    deterministic = {
        "executed": bool(args.self_test),
        "passed": True,
        "firstSha256": sha256_text(
            json.dumps(core_public, sort_keys=True, allow_nan=False)
        ),
        "secondSha256": None,
    }
    if args.self_test:
        repeated = strip_private(core_validation(ks))
        second = sha256_text(json.dumps(repeated, sort_keys=True, allow_nan=False))
        deterministic["secondSha256"] = second
        deterministic["passed"] = second == deterministic["firstSha256"]

    external = external_result(
        args.external_blacklight,
        lambda: run_blacklight_external(
            ks,
            core["_fineResults"],
            out_dir,
            args.blacklight_archive,
            args.blacklight_image,
        ),
    )
    checks = dict(core["checks"])
    checks["deterministicSelfTest"] = (
        deterministic["passed"] if args.self_test else True
    )
    checks["externalRequiredSatisfied"] = (
        external["passed"] if args.external_blacklight == "required" else True
    )
    core_passed = all(core["checks"].values()) and deterministic["passed"]
    passed = all(checks.values())
    if not core_passed:
        status = "FAIL-SCOPED"
    elif args.external_blacklight == "required" and not external["passed"]:
        status = "BLOCKED-EXTERNAL"
    else:
        status = "PASS-SCOPED"

    report = {
        "schema": "bh-kerr-ks-timelike-worldline-reference-v1",
        "status": status,
        "passed": passed,
        "scientificPromotion": False,
        "productionCutover": False,
        "productionHorizonCrossingObserverExists": False,
        "claim": {
            "validated": (
                "Independent binary64 Cartesian ingoing Kerr-Schild timelike "
                "E=1,Lz=Q=0 equatorial observer integration, exact numerical "
                "horizon bracket/root, continuation 0.1M inside, invariant "
                "ledger, and parallel-transported right-handed tetrad without "
                "reorthonormalization."
            ),
            "notValidated": (
                "Swift/Metal production ABI, renderer dispatch, primary photon "
                "launch/integration, slow light, horizon terminal ownership, "
                "radiative transfer, source physics, camera sensor, or images."
            ),
            "chart": "Cartesian ingoing Kerr-Schild X=(T,x,y,z)",
            "units": "G=c=M=1; proper time tau/M; signature (-,+,+,+)",
            "canonicalCovector": "P=(P_T,P_x,P_y,P_z)",
            "massShell": "H=1/2 g^munu P_mu P_nu=-1/2",
        },
        "thresholds": THRESHOLDS,
        "checks": checks,
        "metrics": core["metrics"],
        "convergenceLevels": list(CONVERGENCE_LEVELS),
        "cases": core["cases"],
        "convergence": core["convergence"],
        "analyticSeparability": core["analyticSeparability"],
        "schwarzschildIngoingEF": core["schwarzschildIngoingEF"],
        "signedSpinReflection": core["signedSpinReflection"],
        "negativeControls": core["negativeControls"],
        "determinism": deterministic,
        "externalComparison": external,
        "futureProductionABI": FUTURE_ABI,
        "provenance": {
            "validator": str(SCRIPT),
            "validatorSha256": sha256(SCRIPT),
            "baseReference": str(BASE_REFERENCE),
            "baseReferenceSha256": sha256(BASE_REFERENCE),
            "contractMarkdown": str(CONTRACT_MD),
            "contractMarkdownSha256": sha256(CONTRACT_MD)
            if CONTRACT_MD.is_file()
            else None,
            "contractJson": str(CONTRACT_JSON),
            "contractJsonSha256": sha256(CONTRACT_JSON)
            if CONTRACT_JSON.is_file()
            else None,
            "python": sys.version,
            "externalMode": args.external_blacklight,
        },
    }
    report_path = out_dir / "kerr_ks_timelike_worldline_reference.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    report_hash = sha256(report_path)
    (out_dir / "kerr_ks_timelike_worldline_reference.sha256").write_text(
        f"{report_hash}  {report_path.name}\n",
        encoding="utf-8",
    )
    return report_path, report


def main() -> int:
    args = parse_args()
    try:
        report_path, report = write_report(args)
    except Exception as error:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        report_path = args.out_dir / "kerr_ks_timelike_worldline_reference.json"
        report = {
            "schema": "bh-kerr-ks-timelike-worldline-reference-v1",
            "status": "BLOCKED",
            "passed": False,
            "scientificPromotion": False,
            "productionCutover": False,
            "blockerType": type(error).__name__,
            "blocker": str(error),
            "syntheticFallbackUsed": False,
            "provenance": {
                "validator": str(SCRIPT),
                "validatorSha256": sha256(SCRIPT),
            },
        }
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        (args.out_dir / "kerr_ks_timelike_worldline_reference.sha256").write_text(
            f"{sha256(report_path)}  {report_path.name}\n",
            encoding="utf-8",
        )

    summary = {
        "status": report["status"],
        "passed": report["passed"],
        "scientificPromotion": report["scientificPromotion"],
        "productionCutover": report["productionCutover"],
        "report": str(report_path),
        "sha256": sha256(report_path),
        "failedChecks": [
            key for key, value in report.get("checks", {}).items() if not value
        ],
        "metrics": report.get("metrics"),
        "external": report.get("externalComparison"),
        "blocker": report.get("blocker"),
    }
    print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
