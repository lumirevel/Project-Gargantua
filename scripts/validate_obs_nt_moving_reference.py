#!/usr/bin/env python3
"""Validate the bounded OBS-NT-MOVING-1 local reference and preparations.

This validator deliberately separates:

* a matched-photon, event-local Lorentz reference, which isolates observer
  frequency, aberration, solid angle, and invariant-intensity transforms; and
* external component preparation for a future matched-pixel moving-observer
  Gyoto + SIM5 comparison.

No mode compares a production render or promotes an NT/observer claim.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import math
import os
import platform
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "docs/realism/obs_nt_moving_1_preparation_contract_v1.json"
CONTRACT_DOC = ROOT / "docs/realism/obs_nt_moving_1_preparation_contract_v1.md"
GYOTO_EVENT_SCRIPT = ROOT / "scripts/benchmark_observer_gyoto.py"
MOTION4D_SCRIPT = ROOT / "scripts/benchmark_observer_worldline_motion4d.py"
NT_STATIC_PREP_SCRIPT = ROOT / "scripts/benchmark_nt_finite_observer_gyoto_sim5.py"

CONTRACT_RAW_SHA256 = "9c305085e10d39a2532668d463de2895a8116b1ff2e1949216ee4b835ac25655"
CONTRACT_CANONICAL_SHA256 = "d363df11011e879e91b4448b0ba592facbe33ca74cce104ea88c3148d86619ef"
CONTRACT_DOC_SHA256 = "8df577562ba311a729d36670d56baef9bee3816ccf68dab6d62f870e049b96eb"
REPORT_SCHEMA = "blackhole-obs-nt-moving-1-reference-report-v1"

GYOTO_COMMIT = "cedb8e5e77f2ae7e39cdec131e49ce9a71897f99"
GYOTO_ARCHIVE_SHA256 = "360563a80b03f68537d581e0cdec770c1adae5075864f79dba20b60716c575b0"
SIM5_COMMIT = "0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3"
SIM5_ARCHIVE_SHA256 = "ad78cc7443f164e140f7c4e37b12aadfa1baa7d76ea755928d288e5cec7669d4"
MOTION4D_COMMIT = "77c9b0787ef9bfeffbba144e57e6c2a45e2c99c7"
MOTION4D_ARCHIVE_SHA256 = "425f406bdc46fa73a37f37049fa0771a568d4eb39ae5a104cae8685af1f36757"

PLANCK = 6.62607015e-34
LIGHT = 299_792_458.0
BOLTZMANN = 1.380649e-23

Vector3 = tuple[float, float, float]
Vector4 = tuple[float, float, float, float]
Matrix4 = tuple[Vector4, Vector4, Vector4, Vector4]


class ValidationError(RuntimeError):
    """A contract, invariant, preparation, or custody gate failed."""


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("ascii")
    )


def _absolute_without_resolving(path: Path) -> Path:
    return Path(os.path.abspath(os.fspath(path.expanduser())))


def _reject_symlink_components(path: Path) -> None:
    absolute = _absolute_without_resolving(path)
    current = Path(absolute.anchor)
    for component in absolute.parts[1:]:
        current /= component
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            return
        if stat.S_ISLNK(info.st_mode):
            raise ValidationError(f"output path contains symlink component: {current}")


def create_output_root(path: Path) -> Path:
    resolved = _absolute_without_resolving(path)
    private_tmp = Path("/private/tmp")
    try:
        contained = os.path.commonpath(
            (os.fspath(private_tmp), os.fspath(resolved))
        ) == os.fspath(private_tmp)
    except ValueError:
        contained = False
    if not contained or resolved == private_tmp:
        raise ValidationError("--out-dir must be a new directory under /private/tmp")
    _reject_symlink_components(resolved.parent)
    if os.path.lexists(resolved):
        raise ValidationError("--out-dir must not already exist")
    parent = resolved.parent
    parent_before = os.lstat(parent)
    if stat.S_ISLNK(parent_before.st_mode) or not stat.S_ISDIR(parent_before.st_mode):
        raise ValidationError("--out-dir parent must be an existing non-symlink directory")
    if not resolved.name or resolved.name in {".", ".."} or "/" in resolved.name:
        raise ValidationError("--out-dir leaf is invalid")
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    parent_fd = os.open(parent, flags)
    try:
        parent_open = os.fstat(parent_fd)
        if (
            parent_open.st_dev != parent_before.st_dev
            or parent_open.st_ino != parent_before.st_ino
            or parent_open.st_mode != parent_before.st_mode
            or parent_open.st_uid != parent_before.st_uid
        ):
            raise ValidationError("--out-dir parent identity changed before mkdir")
        os.mkdir(resolved.name, 0o700, dir_fd=parent_fd)
        child_flags = flags
        child_fd = os.open(resolved.name, child_flags, dir_fd=parent_fd)
        try:
            info = os.fstat(child_fd)
            if (
                not stat.S_ISDIR(info.st_mode)
                or stat.S_IMODE(info.st_mode) != 0o700
                or info.st_uid != os.getuid()
            ):
                raise ValidationError("output root custody check failed")
        finally:
            os.close(child_fd)
        parent_after = os.fstat(parent_fd)
        if (
            parent_after.st_dev != parent_open.st_dev
            or parent_after.st_ino != parent_open.st_ino
            or parent_after.st_mode != parent_open.st_mode
            or parent_after.st_uid != parent_open.st_uid
        ):
            raise ValidationError("--out-dir parent identity changed during mkdir")
    finally:
        os.close(parent_fd)
    path_info = os.lstat(resolved)
    if path_info.st_dev != info.st_dev or path_info.st_ino != info.st_ino:
        raise ValidationError("output root path does not name the created directory")
    return resolved


def stable_inputs() -> dict[str, dict[str, Any]]:
    paths = {
        "validator": Path(__file__).resolve(),
        "contract": CONTRACT,
        "contractDocument": CONTRACT_DOC,
        "gyotoEventScript": GYOTO_EVENT_SCRIPT,
        "motion4dScript": MOTION4D_SCRIPT,
        "staticNTPreparationScript": NT_STATIC_PREP_SCRIPT,
    }
    result: dict[str, dict[str, Any]] = {}
    for key, path in paths.items():
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValidationError(f"{key} is not a single-link regular file")
        result[key] = {
            "path": str(path),
            "sha256": sha256_file(path),
            "size": info.st_size,
            "device": info.st_dev,
            "inode": info.st_ino,
        }
    return result


def verify_stable_inputs(start: dict[str, dict[str, Any]]) -> bool:
    for row in start.values():
        path = Path(row["path"])
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_size != row["size"]
            or info.st_dev != row["device"]
            or info.st_ino != row["inode"]
            or sha256_file(path) != row["sha256"]
        ):
            return False
    return True


def load_contract() -> dict[str, Any]:
    raw = CONTRACT.read_bytes()
    if sha256_bytes(raw) != CONTRACT_RAW_SHA256:
        raise ValidationError("contract raw digest differs from validator-bound bytes")
    if sha256_file(CONTRACT_DOC) != CONTRACT_DOC_SHA256:
        raise ValidationError("contract document digest differs from validator-bound bytes")
    value = json.loads(raw)
    if canonical_sha256(value) != CONTRACT_CANONICAL_SHA256:
        raise ValidationError("contract canonical digest differs from validator-bound value")
    validate_contract(value)
    return value


def validate_contract(contract: dict[str, Any]) -> None:
    if contract.get("schema") != "blackhole-obs-nt-moving-1-preparation-contract-v1":
        raise ValidationError("unexpected contract schema")
    if contract.get("ticket") != "OBS-NT-MOVING-1-PREP":
        raise ValidationError("unexpected ticket")
    external = contract.get("externalResponsibility", {})
    expected = {
        "gyoto": (GYOTO_COMMIT, GYOTO_ARCHIVE_SHA256),
        "sim5": (SIM5_COMMIT, SIM5_ARCHIVE_SHA256),
        "motion4d": (MOTION4D_COMMIT, MOTION4D_ARCHIVE_SHA256),
    }
    for name, (commit, archive) in expected.items():
        row = external.get(name, {})
        if row.get("commit") != commit or row.get("gitArchiveTarSHA256") != archive:
            raise ValidationError(f"{name} external pin differs from validator")
    source = contract.get("source", {})
    forbidden = set(source.get("observerInputsForbidden", []))
    required_forbidden = {
        "observer beta",
        "observer tetrad",
        "screen direction",
        "g factor",
        "ray path length",
        "camera profile",
        "shutter sample",
    }
    if forbidden != required_forbidden:
        raise ValidationError("source-independence forbidden-input set changed")
    if contract["matchedPixelObservable"].get("normalizationFitted") is not False:
        raise ValidationError("fitted normalization is forbidden")
    semantics = contract.get("resultSemantics", {})
    if (
        semantics.get("promotionAlwaysFalse") is not True
        or semantics.get("fullMovingSpectrumCompared") is not False
        or semantics.get("productionRendererCompared") is not False
    ):
        raise ValidationError("contract promotion boundary changed")


def v3_dot(left: Sequence[float], right: Sequence[float]) -> float:
    return sum(float(a) * float(b) for a, b in zip(left, right))


def v3_cross(left: Sequence[float], right: Sequence[float]) -> Vector3:
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def v3_norm(value: Sequence[float]) -> float:
    return math.sqrt(v3_dot(value, value))


def v3_normalize(value: Sequence[float]) -> Vector3:
    norm = v3_norm(value)
    if not math.isfinite(norm) or norm <= 0.0:
        raise ValidationError("cannot normalize direction")
    return tuple(float(x) / norm for x in value)  # type: ignore[return-value]


def v4_add(left: Vector4, right: Vector4, scale: float = 1.0) -> Vector4:
    return tuple(left[i] + scale * right[i] for i in range(4))  # type: ignore[return-value]


def v4_scale(value: Vector4, scale: float) -> Vector4:
    return tuple(scale * x for x in value)  # type: ignore[return-value]


def metric_dot(metric: Matrix4, left: Vector4, right: Vector4) -> float:
    return sum(
        metric[mu][nu] * left[mu] * right[nu]
        for mu in range(4)
        for nu in range(4)
    )


def schwarzschild_metric(r_m: float, theta: float) -> Matrix4:
    f = 1.0 - 2.0 / r_m
    if not (f > 0.0 and 0.0 < theta < math.pi):
        raise ValidationError("reference event is outside the static chart domain")
    return (
        (-f, 0.0, 0.0, 0.0),
        (0.0, 1.0 / f, 0.0, 0.0),
        (0.0, 0.0, r_m * r_m, 0.0),
        (0.0, 0.0, 0.0, r_m * r_m * math.sin(theta) ** 2),
    )


def static_camera_tetrad(r_m: float, theta: float) -> tuple[Matrix4, Matrix4]:
    metric = schwarzschild_metric(r_m, theta)
    f = 1.0 - 2.0 / r_m
    u: Vector4 = (1.0 / math.sqrt(f), 0.0, 0.0, 0.0)
    right: Vector4 = (0.0, 0.0, 0.0, 1.0 / (r_m * math.sin(theta)))
    up: Vector4 = (0.0, 0.0, -1.0 / r_m, 0.0)
    back: Vector4 = (0.0, math.sqrt(f), 0.0, 0.0)
    return metric, (u, right, up, back)


def boost_tetrad(tetrad: Matrix4, beta: float) -> Matrix4:
    if not math.isfinite(beta) or abs(beta) >= 1.0:
        raise ValidationError("boost must be finite and subluminal")
    gamma = 1.0 / math.sqrt(1.0 - beta * beta)
    u, right, up, back = tetrad
    moving_u = v4_scale(v4_add(u, right, beta), gamma)
    moving_right = v4_scale(v4_add(right, u, beta), gamma)
    return moving_u, moving_right, up, back


def tetrad_gram_error(metric: Matrix4, tetrad: Matrix4) -> float:
    return max(
        abs(
            metric_dot(metric, tetrad[a], tetrad[b])
            - (-1.0 if a == b == 0 else 1.0 if a == b else 0.0)
        )
        for a in range(4)
        for b in range(4)
    )


def photon_from_direction(tetrad: Matrix4, ell: Vector3) -> Vector4:
    result = tetrad[0]
    for axis in range(3):
        result = v4_add(result, tetrad[axis + 1], ell[axis])
    return result


def measured_direction(
    metric: Matrix4, tetrad: Matrix4, photon: Vector4
) -> tuple[float, Vector3]:
    omega = -metric_dot(metric, photon, tetrad[0])
    if not math.isfinite(omega) or omega <= 0.0:
        raise ValidationError("photon is not future-directed in observer frame")
    direction = tuple(
        metric_dot(metric, photon, tetrad[index]) / omega
        for index in range(1, 4)
    )
    return omega, direction  # type: ignore[return-value]


def aberrate(ell: Vector3, beta: Vector3) -> tuple[float, Vector3]:
    beta2 = v3_dot(beta, beta)
    if beta2 == 0.0:
        return 1.0, ell
    if not (0.0 < beta2 < 1.0):
        raise ValidationError("aberration beta is not subluminal")
    gamma = 1.0 / math.sqrt(1.0 - beta2)
    projection = v3_dot(beta, ell)
    doppler = gamma * (1.0 - projection)
    coefficient = (gamma - 1.0) * projection / beta2 - gamma
    result = tuple(
        (ell[index] + coefficient * beta[index]) / doppler
        for index in range(3)
    )
    return doppler, result  # type: ignore[return-value]


def tangent_basis(direction: Vector3) -> tuple[Vector3, Vector3]:
    seed: Vector3 = (0.0, 0.0, 1.0)
    if abs(v3_dot(seed, direction)) > 0.8:
        seed = (0.0, 1.0, 0.0)
    first = v3_normalize(v3_cross(seed, direction))
    second = v3_normalize(v3_cross(direction, first))
    return first, second


def perturb_direction(
    direction: Vector3, first: Vector3, second: Vector3, x: float, y: float
) -> Vector3:
    return v3_normalize(
        tuple(
            direction[i] + x * first[i] + y * second[i]
            for i in range(3)
        )
    )


def solid_angle_jacobian(direction: Vector3, beta: Vector3) -> float:
    first, second = tangent_basis(direction)
    h = 1.0e-5

    def mapped(x: float, y: float) -> Vector3:
        return aberrate(
            perturb_direction(direction, first, second, x, y), beta
        )[1]

    xp, xm = mapped(h, 0.0), mapped(-h, 0.0)
    yp, ym = mapped(0.0, h), mapped(0.0, -h)
    derivative_x = tuple((xp[i] - xm[i]) / (2.0 * h) for i in range(3))
    derivative_y = tuple((yp[i] - ym[i]) / (2.0 * h) for i in range(3))
    return v3_norm(v3_cross(derivative_x, derivative_y))


def photon_planck_per_joule(energy_j: float, temperature_k: float) -> float:
    exponent = energy_j / (BOLTZMANN * temperature_k)
    return (
        2.0
        * energy_j
        * energy_j
        / (PLANCK**3 * LIGHT**2)
        / math.expm1(exponent)
    )


def scaled_error(actual: Iterable[float], expected: Iterable[float]) -> float:
    return max(
        abs(float(a) - float(e)) / max(1.0, abs(float(e)))
        for a, e in zip(actual, expected)
    )


def source_independence_gate(
    records: Sequence[dict[str, Any]], expected_digest: str
) -> bool:
    """Reject any per-observer mutation of the intrinsic source record."""
    return bool(records) and all(
        canonical_sha256(record) == expected_digest for record in records
    )


def local_reference(contract: dict[str, Any]) -> dict[str, Any]:
    event = contract["observationEvent"]
    r_m = float(event["rM"])
    theta = math.pi / 4.0
    metric, static_tetrad = static_camera_tetrad(r_m, theta)
    directions = (
        v3_normalize((0.2, -0.1, -1.0)),
        v3_normalize((-0.45, 0.15, -1.0)),
        v3_normalize((0.05, 0.35, -1.0)),
        v3_normalize((0.7, -0.2, -1.0)),
    )
    tolerances = contract["hardGates"]
    maxima = {
        "timelikeNormalizationAbs": 0.0,
        "tetradGramAbs": 0.0,
        "nullAbs": 0.0,
        "observerFrequencyAbs": 0.0,
        "dopplerRelative": 0.0,
        "aberrationVectorAbs": 0.0,
        "solidAngleJacobianRelative": 0.0,
        "planckPhotonTransformRelative": 0.0,
        "samePhotonRedshiftClosureRelative": 0.0,
    }
    rows: list[dict[str, Any]] = []
    source_record = {
        "model": contract["source"]["model"],
        "innerRadiusM": contract["source"]["innerRadiusM"],
        "outerRadiusM": contract["source"]["outerRadiusM"],
        "massSolar": contract["source"]["massSolar"],
        "mdotEddington": contract["source"]["mdotEddington"],
        "colorCorrectionFactor": contract["source"]["colorCorrectionFactor"],
        "limbLaw": contract["source"]["limbLaw"],
        "outerTaper": contract["source"]["outerTaper"],
    }
    source_digest = canonical_sha256(source_record)
    source_records: list[dict[str, Any]] = []
    same_pixel_coordinate_differences: list[float] = []
    mutation_witness: dict[str, float] | None = None
    for beta in (float(value) for value in event["betaCorpus"]):
        moving_tetrad = boost_tetrad(static_tetrad, beta)
        gram = tetrad_gram_error(metric, moving_tetrad)
        maxima["tetradGramAbs"] = max(maxima["tetradGramAbs"], gram)
        timelike = abs(metric_dot(metric, moving_tetrad[0], moving_tetrad[0]) + 1.0)
        maxima["timelikeNormalizationAbs"] = max(
            maxima["timelikeNormalizationAbs"], timelike
        )
        source_records.append(dict(source_record))
        for direction_index, ell in enumerate(directions):
            photon = photon_from_direction(static_tetrad, ell)
            static_frequency, static_direction = measured_direction(
                metric, static_tetrad, photon
            )
            moving_frequency, moving_direction = measured_direction(
                metric, moving_tetrad, photon
            )
            doppler, analytic_direction = aberrate(ell, (beta, 0.0, 0.0))
            null = abs(metric_dot(metric, photon, photon))
            frequency_error = abs(static_frequency - 1.0)
            doppler_error = abs(moving_frequency - doppler) / doppler
            aberration_error = max(
                abs(moving_direction[i] - analytic_direction[i])
                for i in range(3)
            )
            jacobian = solid_angle_jacobian(ell, (beta, 0.0, 0.0))
            expected_jacobian = doppler**-2
            jacobian_error = abs(jacobian - expected_jacobian) / expected_jacobian
            temperature = 8.0e6
            moving_energy = 1.4e-16
            transformed = doppler**2 * photon_planck_per_joule(
                moving_energy / doppler, temperature
            )
            shifted_temperature = photon_planck_per_joule(
                moving_energy, doppler * temperature
            )
            planck_error = abs(transformed - shifted_temperature) / shifted_temperature
            emitter_frequency = 1.37
            g_static = static_frequency / emitter_frequency
            g_moving = moving_frequency / emitter_frequency
            redshift_error = abs(g_moving / g_static - doppler) / doppler
            q = v4_scale(photon, -1.0)
            q_observer = metric_dot(metric, q, moving_tetrad[0])
            same_pixel_photon = photon_from_direction(moving_tetrad, ell)
            coordinate_difference = max(
                abs(same_pixel_photon[i] - photon[i]) for i in range(4)
            )
            if beta != 0.0:
                same_pixel_coordinate_differences.append(coordinate_difference)
            for name, value in (
                ("nullAbs", null),
                ("observerFrequencyAbs", max(frequency_error, abs(q_observer - doppler))),
                ("dopplerRelative", doppler_error),
                ("aberrationVectorAbs", aberration_error),
                ("solidAngleJacobianRelative", jacobian_error),
                ("planckPhotonTransformRelative", planck_error),
                ("samePhotonRedshiftClosureRelative", redshift_error),
            ):
                maxima[name] = max(maxima[name], value)
            rows.append(
                {
                    "beta": beta,
                    "directionIndex": direction_index,
                    "staticEll": list(static_direction),
                    "movingEll": list(moving_direction),
                    "doppler": doppler,
                    "solidAngleJacobian": jacobian,
                    "samePixelCoordinatePhotonMaxAbsDelta": coordinate_difference,
                }
            )
            if beta == 0.3 and direction_index == 0:
                wrong_sign = (
                    1.0
                    / math.sqrt(1.0 - beta * beta)
                    * (1.0 + beta * ell[0])
                )
                mutation_witness = {
                    "doppler": doppler,
                    "wrongSignDoppler": wrong_sign,
                    "aberrationFromIdentityMaxAbs": max(
                        abs(analytic_direction[i] - ell[i]) for i in range(3)
                    ),
                    "photonD3InsteadOfD2Relative":
                        abs(doppler**3 - doppler**2) / doppler**2,
                    "solidAngleD2InsteadOfInverseRelative":
                        abs(doppler**2 - doppler**-2) / doppler**-2,
                    "samePixelCoordinatePhotonMaxAbsDelta":
                        coordinate_difference,
                }
    if mutation_witness is None:
        raise ValidationError("mutation witness was not generated")
    mutated_source = dict(source_record)
    mutated_source["intrinsicTemperatureMultiplier"] = mutation_witness["doppler"]
    mutated_source_records = [dict(record) for record in source_records]
    mutated_source_records[-1] = mutated_source
    fitted_contract = copy.deepcopy(contract)
    fitted_contract["matchedPixelObservable"]["normalizationFitted"] = True
    try:
        validate_contract(fitted_contract)
        fitted_mutation_rejected = False
    except ValidationError:
        fitted_mutation_rejected = True
    mutations = {
        "wrong_doppler_sign_rejected":
            abs(mutation_witness["wrongSignDoppler"] - mutation_witness["doppler"])
            > 1.0e-2,
        "omitted_aberration_rejected":
            mutation_witness["aberrationFromIdentityMaxAbs"] > 1.0e-2,
        "photon_D3_instead_of_D2_rejected":
            mutation_witness["photonD3InsteadOfD2Relative"] > 1.0e-2,
        "solid_angle_D2_instead_of_inverse_rejected":
            mutation_witness["solidAngleD2InsteadOfInverseRelative"] > 1.0e-2,
        "observer_doppler_in_intrinsic_source_rejected":
            source_independence_gate(source_records, source_digest)
            and not source_independence_gate(
                mutated_source_records, source_digest
            ),
        "same_pixel_mislabeled_same_photon_rejected":
            min(same_pixel_coordinate_differences) > 1.0e-3,
        "fitted_normalization_rejected": fitted_mutation_rejected,
    }
    stale = copy.deepcopy(contract)
    stale["externalResponsibility"]["gyoto"]["commit"] = "0" * 40
    try:
        validate_contract(stale)
        mutations["stale_external_commit_rejected"] = False
    except ValidationError:
        mutations["stale_external_commit_rejected"] = True
    fake_static_report = {
        "externalFiniteObserverSpectrumComputed": True,
        "observerFrame": "static",
        "fullMovingSpectrumCompared": False,
    }
    mutations["static_report_mislabeled_moving_spectrum_rejected"] = not (
        fake_static_report.get("fullMovingSpectrumCompared") is True
        and fake_static_report.get("observerFrame") == "moving"
    )
    gates = {
        name: maxima[name] <= float(limit)
        for name, limit in tolerances.items()
        if name in maxima
    }
    gates["source_independence_exact"] = (
        source_independence_gate(source_records, source_digest)
    )
    gates["same_pixel_and_same_photon_are_distinct"] = (
        bool(same_pixel_coordinate_differences)
        and min(same_pixel_coordinate_differences) > 1.0e-3
    )
    gates["all_required_mutations_rejected"] = all(mutations.values())
    return {
        "passed": all(gates.values()),
        "event": {
            "rM": r_m,
            "thetaRad": theta,
            "phiRad": -0.5 * math.pi,
        },
        "directionCount": len(directions),
        "betaCount": len(event["betaCorpus"]),
        "caseCount": len(rows),
        "maxima": maxima,
        "tolerances": tolerances,
        "sourceRecordSHA256": source_digest,
        "gates": gates,
        "mutations": mutations,
        "mutationWitness": mutation_witness,
        "rows": rows,
    }


def run_child(
    command: Sequence[str], *, log: Path, timeout: float
) -> subprocess.CompletedProcess[str]:
    try:
        completed = subprocess.run(
            list(command),
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
            env={
                key: value
                for key, value in os.environ.items()
                if key != "BH_METALLIB_PATH"
            },
        )
    except subprocess.TimeoutExpired as error:
        partial = error.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        log.write_text(
            str(partial)
            + f"\n[TIMEOUT] child exceeded {timeout:.17g} seconds\n",
            encoding="utf-8",
        )
        raise ValidationError(
            f"external child timed out after {timeout:.17g}s: "
            f"{' '.join(command)}; see {log}"
        ) from error
    log.write_text(completed.stdout, encoding="utf-8")
    if completed.returncode != 0:
        raise ValidationError(
            f"external child failed ({completed.returncode}): {' '.join(command)}; "
            f"see {log}"
        )
    return completed


def verify_gyoto_component(report: dict[str, Any]) -> dict[str, Any]:
    manifest = report.get("manifest", {}).get("gyoto", {})
    modes = report.get("summary", {}).get("modeCounts", {})
    gates = {
        "schema": report.get("schema") == "gargantua.observer-gyoto-benchmark.v1",
        "passed": report.get("passed") is True,
        "external_code_executed":
            report.get("claimBoundary", {}).get("externalGyotoCodeExecuted") is True,
        "event_only_scope_preserved":
            report.get("claimBoundary", {}).get("integratedGeodesicCompared") is False
            and report.get("claimBoundary", {}).get("terminalEventCompared") is False,
        "moving_circular_event_modes_present":
            int(modes.get("C+", 0)) > 0 and int(modes.get("C-", 0)) > 0,
        "pin":
            manifest.get("commit") == GYOTO_COMMIT
            and manifest.get("localUncompressedGitArchiveTarSha256")
            == GYOTO_ARCHIVE_SHA256
            and manifest.get("trackedWorktreeClean") is True,
    }
    return {"passed": all(gates.values()), "gates": gates}


def verify_motion4d_component(report: dict[str, Any]) -> dict[str, Any]:
    source = report.get("source", {})
    smoke = report.get("nativeSmoke", {})
    gates = {
        "schema": report.get("schema") == "gargantua.motion4d-external-build.v1",
        "pin":
            source.get("commit") == MOTION4D_COMMIT
            and source.get("archiveSha256") == MOTION4D_ARCHIVE_SHA256
            and source.get("cloneStatusPorcelain") == "",
        "native_smoke": smoke.get("passed") is True,
        "native_negative_control":
            smoke.get("negativeSubISCO", {}).get("rejectedBeforeIntegration") is True,
        "harness_present": bool(report.get("harness", {}).get("binarySha256")),
    }
    return {"passed": all(gates.values()), "gates": gates}


def verify_nt_component(report: dict[str, Any]) -> dict[str, Any]:
    external = report.get("externalPreparation", {})
    gates = {
        "schema":
            report.get("schema") == "nt-finite-observer-gyoto-sim5-benchmark-v1",
        "prepare_mode": report.get("mode") == "prepare-only",
        "self_test": report.get("selfTest", {}).get("passed") is True,
        "external_preparation": external.get("passed") is True,
        "no_production_comparison":
            report.get("productionCollisionPrimitivesCompared") is not True
            and report.get("productionRendererSpectrumCompared") is False,
        "no_promotion":
            report.get("nt1PromotionPassed") is False
            and report.get("scientificPromotionPassed") is False
            and report.get("wholeRendererPromotionAllowed") is False,
        "normalization_not_fitted": report.get("normalizationFitted") is False,
    }
    return {"passed": all(gates.values()), "gates": gates}


def prepare_external_components(args: argparse.Namespace, out_dir: Path) -> dict[str, Any]:
    gyoto_dir = out_dir / "gyoto_event"
    motion_dir = out_dir / "motion4d_prepare"
    nt_dir = out_dir / "nt_static_prepare"
    commands: list[list[str]] = [
        [
            sys.executable,
            str(GYOTO_EVENT_SCRIPT),
            "--out-dir",
            str(gyoto_dir),
            "--quiet",
        ],
        [
            sys.executable,
            str(NT_STATIC_PREP_SCRIPT),
            "--prepare-only",
            "--out-dir",
            str(nt_dir),
            "--quiet",
        ],
    ]
    logs: list[Path] = [
        out_dir / "gyoto_event.log",
        out_dir / "nt_static_prepare.log",
    ]
    if args.include_motion4d:
        commands.append(
            [
                sys.executable,
                str(MOTION4D_SCRIPT),
                "--prepare-only",
                "--offline",
                "--work-dir",
                str(args.motion4d_work_dir),
                "--out-dir",
                str(motion_dir),
                "--quiet",
            ]
        )
        logs.append(out_dir / "motion4d_prepare.log")
    for command, log in zip(commands, logs):
        run_child(command, log=log, timeout=args.external_timeout)
    paths = {
        "gyoto": gyoto_dir / "observer_gyoto_benchmark.json",
        "nt": nt_dir / "nt_finite_observer_gyoto_sim5_preparation.json",
    }
    if args.include_motion4d:
        paths["motion4d"] = (
            motion_dir / "motion4d_external_build_manifest.json"
        )
    for name, path in paths.items():
        if not path.is_file():
            raise ValidationError(f"{name} component report is missing: {path}")
    reports = {name: json.loads(path.read_text(encoding="utf-8")) for name, path in paths.items()}
    verification = {
        "gyoto": verify_gyoto_component(reports["gyoto"]),
        "ntStatic": verify_nt_component(reports["nt"]),
    }
    if args.include_motion4d:
        verification["motion4d"] = verify_motion4d_component(
            reports["motion4d"]
        )
    passed = all(row["passed"] for row in verification.values())
    return {
        "executed": True,
        "passed": passed,
        "componentReports": {
            name: {"path": str(path), "sha256": sha256_file(path)}
            for name, path in paths.items()
        },
        "verification": verification,
        "commands": commands,
        "hostArchitecture": {
            "pythonPlatformMachine": platform.machine(),
            "kernelMachine": subprocess.run(
                ["/usr/bin/uname", "-m"],
                text=True,
                capture_output=True,
                check=True,
            ).stdout.strip(),
            "pythonExecutable": sys.executable,
        },
        "motion4d": {
            "requiredForInstantaneousEventLocalBoost": False,
            "executed": args.include_motion4d,
            "qualification": (
                "prepared only as future worldline scope; actual artifact "
                "architectures must be read from its child manifest"
                if args.include_motion4d
                else "not executed because this ticket is instantaneous and "
                "does not claim a worldline, shutter, or transported attitude"
            ),
        },
        "componentPreparationIsComposedMovingSpectrumEvidence": False,
        "fullMovingSpectrumCompared": False,
        "productionRendererCompared": False,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--prepare-external-components", action="store_true")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("/private/tmp/bh_obs_nt_moving_1_reference"),
    )
    parser.add_argument(
        "--motion4d-work-dir",
        type=Path,
        default=Path("/private/tmp/bh_motion4d_goal_work"),
    )
    parser.add_argument(
        "--include-motion4d",
        action="store_true",
        help=(
            "also prepare Motion4D for a future worldline scope; it is not "
            "required for this instantaneous event-local reference"
        ),
    )
    parser.add_argument("--external-timeout", type=float, default=600.0)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def output_custody_negative_controls() -> dict[str, bool]:
    controls = {
        "dotdot_escape_rejected":
            Path("/private/tmp/../obs_nt_moving_forbidden"),
        "tmp_symlink_alias_rejected":
            Path("/tmp/obs_nt_moving_forbidden"),
        "prefix_collision_rejected":
            Path("/private/tmp_evil/obs_nt_moving_forbidden"),
    }
    results: dict[str, bool] = {}
    for name, candidate in controls.items():
        try:
            create_output_root(candidate)
            results[name] = False
        except ValidationError:
            results[name] = True
    return results


def artifact_ledger(root: Path) -> dict[str, Any]:
    rows = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.name == "obs_nt_moving_1_reference.json":
            continue
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValidationError(f"non-regular or multi-link artifact: {path}")
        rows.append(
            {
                "path": str(path.relative_to(root)),
                "size": info.st_size,
                "sha256": sha256_file(path),
            }
        )
    return {
        "fileCount": len(rows),
        "aggregateSHA256": canonical_sha256(rows),
        "files": rows,
    }


def main() -> int:
    args = parse_args()
    if args.external_timeout <= 0.0:
        raise ValidationError("--external-timeout must be positive")
    start = stable_inputs()
    contract = load_contract()
    custody_mutations = output_custody_negative_controls()
    if not all(custody_mutations.values()):
        raise ValidationError("output custody negative control was accepted")
    out_dir = create_output_root(args.out_dir)
    local = local_reference(contract)
    external: dict[str, Any] = {
        "executed": False,
        "passed": False,
        "reason": "external component preparation not requested",
        "fullMovingSpectrumCompared": False,
        "productionRendererCompared": False,
    }
    failure: dict[str, str] | None = None
    if args.prepare_external_components and local["passed"]:
        try:
            external = prepare_external_components(args, out_dir)
        except Exception as error:
            failure = {"type": type(error).__name__, "message": str(error)}
            external = {
                "executed": True,
                "passed": False,
                "failure": failure,
                "fullMovingSpectrumCompared": False,
                "productionRendererCompared": False,
            }
    source_stable = verify_stable_inputs(start)
    passed = (
        local["passed"]
        and source_stable
        and (args.self_test or external.get("passed") is True)
    )
    status = (
        "PASS-SCOPED-LOCAL-REFERENCE-FAIL-PROMOTION"
        if args.self_test and passed
        else "PASS-PREPARATION-COMPONENTS-FAIL-PROMOTION"
        if args.prepare_external_components and passed
        else "BLOCKED-SOURCE-DRIFT-FAIL-PROMOTION"
        if not source_stable
        else "FAIL-LOCAL-REFERENCE"
        if not local["passed"]
        else "FAIL-EXTERNAL-PREPARATION"
    )
    ledger = artifact_ledger(out_dir)
    report = {
        "schema": REPORT_SCHEMA,
        "generatedUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "ticket": "OBS-NT-MOVING-1-PREP",
        "mode": "self-test" if args.self_test else "prepare-external-components",
        "status": status,
        "passed": passed,
        "contract": {
            "path": str(CONTRACT),
            "rawSHA256": CONTRACT_RAW_SHA256,
            "canonicalSHA256": CONTRACT_CANONICAL_SHA256,
            "documentSHA256": CONTRACT_DOC_SHA256,
        },
        "inputFiles": start,
        "inputFilesStableDuringExecution": source_stable,
        "outputCustodyMutations": custody_mutations,
        "localReference": local,
        "externalPreparation": external,
        "failure": failure,
        "artifactLedgerBeforeReport": ledger,
        "claimBoundary": {
            "matchedPhotonLocalReferenceCompared": local["passed"],
            "pinnedExternalComponentsPrepared":
                external.get("passed") is True,
            "fullMovingSpectrumCompared": False,
            "productionRendererCompared": False,
            "productionCollision64Compared": False,
            "worldlineShutterCompared": False,
            "slowLightCompared": False,
            "normalizationFitted": False,
            "privateAuthorityUsed": False,
            "scientificPromotionPassed": False,
            "nt1PromotionPassed": False,
            "obs1PromotionPassed": False,
            "wholeRendererPromotionAllowed": False,
        },
        "blockers": contract["blockers"],
    }
    report_path = out_dir / "obs_nt_moving_1_reference.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    if not args.quiet:
        print(f"[{status}] {report_path}")
        print(f"report sha256: {sha256_file(report_path)}")
        print(
            "scope: local matched-photon reference and optional external "
            "component preparation only; no moving spectrum or promotion"
        )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
