#!/usr/bin/env python3
"""Validate the RT-COV-REF-1 invariant unpolarized transfer contract.

This is a standalone reference gate.  It does not execute the production
Swift/Metal renderer and it does not consume RGB or presentation-domain data.

The physical convention is

    Ibar = I_nu / nu^3
    Jbar = j_nu / nu^2
    Abar = nu * alpha_nu
    d Ibar / d lambda = Jbar - Abar * Ibar,

with a positive affine increment from source to observer along the physical,
future-directed photon.  A renderer that traces q=-k from observer to source
must either reverse its stored segments before applying this update or use the
algebraically equivalent near-to-far foreground-transmittance recurrence.  It
must not apply the ordinary recurrence directly in near-to-far visit order.

The external-code sub-gate verifies the pinned ipole archive, extracts the
exact unmodified ``approximate_solve`` function from ``src/ipolarray.c``,
compiles it with strict floating-point flags, executes constant-coefficient
unpolarized slabs, and compares the results with the analytic solution.  It is
not a build or execution of the full ipole executable, a GRMHD image, or the
polarized transport path.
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
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_covariant_transfer_reference")
DEFAULT_IPOLE_ARCHIVE = Path(
    "/private/tmp/bh_reference_pins/"
    "ipole-7f7a482cf91125aeeeb9c431485bba680e8941d7.tar.gz"
)

IPOLE_URL = "https://github.com/AFD-Illinois/ipole"
IPOLE_COMMIT = "7f7a482cf91125aeeeb9c431485bba680e8941d7"
IPOLE_ARCHIVE_SHA256 = (
    "ad91d68f7fdbf5be89d393f2c8db964e43f3b0849bdd2b166be94ddacf9e6527"
)
IPOLE_APPROXIMATE_SOLVE_SHA256 = (
    "f45804d722947bc49a9751a2490fbd487bb02abe2b056de276c5f72072955100"
)

SCHEMA = "gargantua-covariant-unpolarized-transfer-v1"
REQUIRED_METADATA: dict[str, str] = {
    "schema": SCHEMA,
    "transferQuantity": "spectral-specific-intensity",
    "spectralDensity": "per-unit-frequency",
    "frequencyUnit": "Hz",
    "intensityUnit": "erg s^-1 cm^-2 sr^-1 Hz^-1",
    "emissivityUnit": "erg s^-1 cm^-3 sr^-1 Hz^-1",
    "absorptivityUnit": "cm^-1",
    "affineIncrementUnit": "cm Hz^-1",
    "coefficientFrame": "local-fluid-comoving-orthonormal",
    "boundaryFrame": "source-rest-frame",
    "outputFrame": "observer-rest-frame",
    "pathOrientation": "future-directed-source-to-observer",
    "metricSignature": "-+++",
    "stokesDomain": "I-only",
}
SEGMENT_KEYS = {
    "frequency_hz",
    "j_nu_cgs",
    "alpha_nu_cm_inv",
    "delta_lambda_cm_per_hz",
}
FORBIDDEN_DOMAIN_TOKENS = (
    "rgb",
    "xyz",
    "tone",
    "display",
    "demosaic",
    "camera-profile",
    "presentation",
)


class ContractError(ValueError):
    """Raised when units, frames, orientation, or scalar domains are invalid."""


class ExternalReferenceError(RuntimeError):
    """Raised when the pinned ipole executable sub-gate cannot be established."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--ipole-archive", type=Path, default=DEFAULT_IPOLE_ARCHIVE)
    parser.add_argument("--compiler", default="")
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return sha256_bytes(payload)


def finite_nonnegative(name: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractError(f"{name} must be a real scalar")
    number = float(value)
    if not math.isfinite(number) or number < 0.0:
        raise ContractError(f"{name} must be finite and nonnegative")
    return number


def finite_positive(name: str, value: Any) -> float:
    number = finite_nonnegative(name, value)
    if number <= 0.0:
        raise ContractError(f"{name} must be strictly positive")
    return number


def reject_presentation_keys(value: Any, path: str = "fixture") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            lowered = str(key).lower()
            if any(token in lowered for token in FORBIDDEN_DOMAIN_TOKENS):
                raise ContractError(
                    f"{path}.{key} is a forbidden RGB/presentation-domain field"
                )
            reject_presentation_keys(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            reject_presentation_keys(child, f"{path}[{index}]")


def validate_fixture(fixture: Mapping[str, Any]) -> dict[str, Any]:
    reject_presentation_keys(fixture)
    if set(fixture) != {"metadata", "boundary", "segments", "observerFrequencyHz"}:
        raise ContractError("fixture top-level fields do not match the frozen schema")

    metadata = fixture.get("metadata")
    if not isinstance(metadata, Mapping):
        raise ContractError("metadata must be an object")
    if set(metadata) != set(REQUIRED_METADATA):
        missing = sorted(set(REQUIRED_METADATA) - set(metadata))
        extra = sorted(set(metadata) - set(REQUIRED_METADATA))
        raise ContractError(f"metadata fields mismatch: missing={missing}, extra={extra}")
    for key, expected in REQUIRED_METADATA.items():
        if metadata.get(key) != expected:
            raise ContractError(
                f"metadata.{key} must be {expected!r}, got {metadata.get(key)!r}"
            )

    boundary = fixture.get("boundary")
    if not isinstance(boundary, Mapping) or set(boundary) != {
        "frequency_hz",
        "i_nu_cgs",
    }:
        raise ContractError("boundary fields do not match the frozen schema")
    boundary_frequency = finite_positive(
        "boundary.frequency_hz", boundary.get("frequency_hz")
    )
    boundary_intensity = finite_nonnegative(
        "boundary.i_nu_cgs", boundary.get("i_nu_cgs")
    )
    observer_frequency = finite_positive(
        "observerFrequencyHz", fixture.get("observerFrequencyHz")
    )

    segments_value = fixture.get("segments")
    if not isinstance(segments_value, list) or not segments_value:
        raise ContractError("segments must be a non-empty list")
    segments: list[dict[str, float]] = []
    for index, segment in enumerate(segments_value):
        if not isinstance(segment, Mapping) or set(segment) != SEGMENT_KEYS:
            raise ContractError(f"segment[{index}] fields do not match the frozen schema")
        segments.append(
            {
                "frequency_hz": finite_positive(
                    f"segments[{index}].frequency_hz", segment.get("frequency_hz")
                ),
                "j_nu_cgs": finite_nonnegative(
                    f"segments[{index}].j_nu_cgs", segment.get("j_nu_cgs")
                ),
                "alpha_nu_cm_inv": finite_nonnegative(
                    f"segments[{index}].alpha_nu_cm_inv",
                    segment.get("alpha_nu_cm_inv"),
                ),
                "delta_lambda_cm_per_hz": finite_positive(
                    f"segments[{index}].delta_lambda_cm_per_hz",
                    segment.get("delta_lambda_cm_per_hz"),
                ),
            }
        )

    return {
        "boundaryFrequencyHz": boundary_frequency,
        "boundaryIntensityCgs": boundary_intensity,
        "observerFrequencyHz": observer_frequency,
        "segments": segments,
    }


def exact_constant_step(
    intensity_invariant: float,
    emissivity_invariant: float,
    absorptivity_invariant: float,
    delta_lambda: float,
) -> tuple[float, float]:
    """Exact frozen-coefficient scalar update, stable at tau -> 0 and infinity."""

    for name, value in (
        ("intensity_invariant", intensity_invariant),
        ("emissivity_invariant", emissivity_invariant),
        ("absorptivity_invariant", absorptivity_invariant),
    ):
        finite_nonnegative(name, value)
    finite_positive("delta_lambda", delta_lambda)

    tau = absorptivity_invariant * delta_lambda
    if tau == 0.0:
        return intensity_invariant + emissivity_invariant * delta_lambda, 0.0
    attenuation = math.exp(-tau) if tau < 745.0 else 0.0
    source_weight_over_tau = -math.expm1(-tau) / tau
    output = (
        intensity_invariant * attenuation
        + emissivity_invariant * delta_lambda * source_weight_over_tau
    )
    return output, tau


def integrate_fixture(fixture: Mapping[str, Any]) -> dict[str, Any]:
    parsed = validate_fixture(fixture)
    nu_boundary = parsed["boundaryFrequencyHz"]
    intensity_invariant = parsed["boundaryIntensityCgs"] / nu_boundary**3
    total_tau = 0.0
    history: list[dict[str, float]] = []
    for index, segment in enumerate(parsed["segments"]):
        nu = segment["frequency_hz"]
        emissivity_invariant = segment["j_nu_cgs"] / nu**2
        absorptivity_invariant = nu * segment["alpha_nu_cm_inv"]
        intensity_invariant, delta_tau = exact_constant_step(
            intensity_invariant,
            emissivity_invariant,
            absorptivity_invariant,
            segment["delta_lambda_cm_per_hz"],
        )
        total_tau += delta_tau
        history.append(
            {
                "segment": index,
                "frequencyHz": nu,
                "emissivityInvariant": emissivity_invariant,
                "absorptivityInvariant": absorptivity_invariant,
                "deltaTau": delta_tau,
                "intensityInvariantOut": intensity_invariant,
            }
        )
    nu_observer = parsed["observerFrequencyHz"]
    return {
        "intensityInvariantOut": intensity_invariant,
        "observerIntensityCgs": intensity_invariant * nu_observer**3,
        "totalOpticalDepth": total_tau,
        "history": history,
    }


def relative_error(actual: float, expected: float, floor: float = 1.0e-300) -> float:
    return abs(actual - expected) / max(abs(expected), floor)


def analytic_slab_checks() -> dict[str, Any]:
    cases = [
        ("vacuum", 0.7, 0.0, 0.0, 3.0),
        ("pure_emission", 0.7, 1.25, 0.0, 4.0),
        ("alpha_to_zero", 0.4, 1.7, 1.0e-14, 1.0),
        ("thin", 0.4, 2.3e-6, 1.0e-6, 1.0),
        ("moderate", 0.4, 2.3, 1.0, 1.0),
        ("high_tau", 0.4, 2300.0, 1000.0, 1.0),
    ]
    rows: list[dict[str, Any]] = []
    for name, initial, emissivity, absorption, length in cases:
        actual, tau = exact_constant_step(initial, emissivity, absorption, length)
        if absorption == 0.0:
            expected = initial + emissivity * length
        elif tau >= 745.0:
            expected = emissivity / absorption
        else:
            expected = (
                initial * math.exp(-tau)
                + (emissivity / absorption) * (-math.expm1(-tau))
            )
        rows.append(
            {
                "name": name,
                "initialInvariant": initial,
                "emissivityInvariant": emissivity,
                "absorptivityInvariant": absorption,
                "deltaLambda": length,
                "opticalDepth": tau,
                "actual": actual,
                "expected": expected,
                "absoluteError": abs(actual - expected),
                "relativeError": relative_error(actual, expected),
            }
        )

    alpha_zero, _ = exact_constant_step(0.4, 1.7, 0.0, 1.0)
    alpha_near_zero, _ = exact_constant_step(0.4, 1.7, 1.0e-14, 1.0)
    high_tau = next(row for row in rows if row["name"] == "high_tau")
    passed = (
        max(row["absoluteError"] for row in rows) <= 5.0e-15
        and abs(alpha_near_zero - alpha_zero) <= 2.0e-14
        and abs(high_tau["actual"] - 2.3) <= 5.0e-15
    )
    return {
        "passed": passed,
        "cases": rows,
        "alphaToZeroAbsoluteDifference": abs(alpha_near_zero - alpha_zero),
        "maxAbsoluteError": max(row["absoluteError"] for row in rows),
    }


def redshift_invariant_checks() -> dict[str, Any]:
    nu_emit = 2.30e11
    j_emit = 4.10e-23
    alpha_emit = 3.20e-12
    intensity_emit = 7.50e-8
    rows: list[dict[str, float]] = []
    max_relative = 0.0
    for g in (0.2, 0.5, 1.0, 2.0, 5.0):
        nu_observer = g * nu_emit
        j_observer = g**2 * j_emit
        alpha_observer = alpha_emit / g
        intensity_observer = g**3 * intensity_emit
        j_emit_inv = j_emit / nu_emit**2
        j_observer_inv = j_observer / nu_observer**2
        a_emit_inv = nu_emit * alpha_emit
        a_observer_inv = nu_observer * alpha_observer
        i_emit_inv = intensity_emit / nu_emit**3
        i_observer_inv = intensity_observer / nu_observer**3
        errors = (
            relative_error(j_observer_inv, j_emit_inv),
            relative_error(a_observer_inv, a_emit_inv),
            relative_error(i_observer_inv, i_emit_inv),
        )
        max_relative = max(max_relative, *errors)
        rows.append(
            {
                "g": g,
                "nuObserverHz": nu_observer,
                "jNuObserverOverEmitter": j_observer / j_emit,
                "alphaNuObserverOverEmitter": alpha_observer / alpha_emit,
                "iNuObserverOverEmitter": intensity_observer / intensity_emit,
                "emissivityInvariantRelativeError": errors[0],
                "absorptivityInvariantRelativeError": errors[1],
                "intensityInvariantRelativeError": errors[2],
            }
        )
    return {
        "passed": max_relative <= 5.0e-15,
        "maxRelativeError": max_relative,
        "cases": rows,
        "transforms": {
            "frequency": "nu_obs = g nu_emit",
            "emissivity": "j_nu_obs = g^2 j_nu_emit",
            "absorptivity": "alpha_nu_obs = alpha_nu_emit / g",
            "intensity": "I_nu_obs = g^3 I_nu_emit",
        },
    }


def make_smooth_fixture(segment_count: int) -> tuple[dict[str, Any], float]:
    length = 2.0
    source_invariant = 1.7
    initial_invariant = 0.2
    boundary_frequency = 2.30e11
    observer_frequency = 0.63 * boundary_frequency
    segments: list[dict[str, float]] = []
    delta = length / segment_count
    for index in range(segment_count):
        x = (index + 0.5) * delta
        nu = boundary_frequency * math.exp(-0.4 * x / length)
        absorption_invariant = 0.35 + 0.25 * x + 0.18 * x * x
        emissivity_invariant = source_invariant * absorption_invariant
        segments.append(
            {
                "frequency_hz": nu,
                "j_nu_cgs": emissivity_invariant * nu**2,
                "alpha_nu_cm_inv": absorption_invariant / nu,
                "delta_lambda_cm_per_hz": delta,
            }
        )
    fixture = {
        "metadata": dict(REQUIRED_METADATA),
        "boundary": {
            "frequency_hz": boundary_frequency,
            "i_nu_cgs": initial_invariant * boundary_frequency**3,
        },
        "segments": segments,
        "observerFrequencyHz": observer_frequency,
    }
    exact_tau = 0.35 * length + 0.125 * length**2 + 0.06 * length**3
    exact_invariant = source_invariant + (
        initial_invariant - source_invariant
    ) * math.exp(-exact_tau)
    return fixture, exact_invariant


def segment_refinement_checks() -> dict[str, Any]:
    levels = (4, 8, 16, 32, 64, 128)
    rows: list[dict[str, Any]] = []
    outputs: list[float] = []
    exact = 0.0
    for count in levels:
        fixture, exact = make_smooth_fixture(count)
        result = integrate_fixture(fixture)
        actual = result["intensityInvariantOut"]
        outputs.append(actual)
        rows.append(
            {
                "segments": count,
                "intensityInvariant": actual,
                "exactIntensityInvariant": exact,
                "absoluteError": abs(actual - exact),
                "totalOpticalDepth": result["totalOpticalDepth"],
            }
        )
    orders: list[float] = []
    for index in range(2, len(outputs)):
        coarse_delta = abs(outputs[index - 2] - outputs[index - 1])
        fine_delta = abs(outputs[index - 1] - outputs[index])
        orders.append(math.log2(coarse_delta / fine_delta))

    # The exact constant-coefficient solution must also obey the semigroup law:
    # splitting one segment into equal positive subsegments cannot change it.
    semigroup_rows: list[dict[str, float]] = []
    one_step, _ = exact_constant_step(0.31, 1.21, 0.73, 1.9)
    for splits in (2, 4, 8, 16, 32):
        split_value = 0.31
        for _ in range(splits):
            split_value, _ = exact_constant_step(
                split_value, 1.21, 0.73, 1.9 / splits
            )
        semigroup_rows.append(
            {
                "subsegments": splits,
                "absoluteDifference": abs(split_value - one_step),
            }
        )

    errors = [row["absoluteError"] for row in rows]
    passed = (
        all(errors[index + 1] < errors[index] for index in range(len(errors) - 1))
        and all(1.95 <= order <= 2.05 for order in orders[-3:])
        and errors[-1] <= 2.1e-6
        and max(row["absoluteDifference"] for row in semigroup_rows) <= 3.0e-15
    )
    return {
        "passed": passed,
        "midpointCoefficientRefinement": rows,
        "observedOrders": orders,
        "constantSegmentSemigroup": semigroup_rows,
        "finestAbsoluteError": errors[-1],
    }


def rejection_checks() -> dict[str, Any]:
    valid, _ = make_smooth_fixture(4)
    mutations: list[tuple[str, Any]] = []

    missing_unit = copy.deepcopy(valid)
    del missing_unit["metadata"]["emissivityUnit"]
    mutations.append(("missing_emissivity_unit", missing_unit))

    wrong_unit = copy.deepcopy(valid)
    wrong_unit["metadata"]["affineIncrementUnit"] = "cm"
    mutations.append(("ordinary_path_length_mislabeled_as_affine", wrong_unit))

    wrong_frame = copy.deepcopy(valid)
    wrong_frame["metadata"]["coefficientFrame"] = "coordinate-basis"
    mutations.append(("coordinate_frame_coefficients", wrong_frame))

    reversed_path = copy.deepcopy(valid)
    reversed_path["metadata"]["pathOrientation"] = "observer-to-source"
    mutations.append(("reverse_path_orientation", reversed_path))

    wavelength_density = copy.deepcopy(valid)
    wavelength_density["metadata"]["spectralDensity"] = "per-unit-wavelength"
    mutations.append(("wavelength_density_without_conversion", wavelength_density))

    rgb = copy.deepcopy(valid)
    rgb["displayRGB"] = [1.0, 0.5, 0.2]
    mutations.append(("rgb_input", rgb))

    negative_step = copy.deepcopy(valid)
    negative_step["segments"][0]["delta_lambda_cm_per_hz"] = -1.0
    mutations.append(("negative_affine_increment", negative_step))

    nonfinite = copy.deepcopy(valid)
    nonfinite["segments"][0]["j_nu_cgs"] = float("nan")
    mutations.append(("nonfinite_emissivity", nonfinite))

    negative_absorption = copy.deepcopy(valid)
    negative_absorption["segments"][0]["alpha_nu_cm_inv"] = -1.0e-12
    mutations.append(("negative_absorption_outside_scope", negative_absorption))

    rows: list[dict[str, Any]] = []
    for name, fixture in mutations:
        rejected = False
        reason = ""
        try:
            integrate_fixture(fixture)
        except ContractError as exc:
            rejected = True
            reason = str(exc)
        rows.append({"name": name, "rejected": rejected, "reason": reason})
    return {"passed": all(row["rejected"] for row in rows), "cases": rows}


def extract_braced_function(source: str, signature: str) -> str:
    start = source.find(signature)
    if start < 0:
        raise ExternalReferenceError(f"ipole function signature not found: {signature}")
    brace = source.find("{", start + len(signature))
    if brace < 0:
        raise ExternalReferenceError("ipole approximate_solve opening brace not found")
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise ExternalReferenceError("ipole approximate_solve closing brace not found")


def read_pinned_ipole(archive: Path) -> dict[str, Any]:
    if not archive.is_file():
        raise ExternalReferenceError(
            f"pinned ipole archive is absent: {archive}; no source substitution allowed"
        )
    archive_hash = sha256_file(archive)
    if archive_hash != IPOLE_ARCHIVE_SHA256:
        raise ExternalReferenceError(
            f"ipole archive SHA-256 {archive_hash} != frozen {IPOLE_ARCHIVE_SHA256}"
        )
    with tarfile.open(archive, "r:gz") as bundle:
        members = [
            member
            for member in bundle.getmembers()
            if member.isfile() and member.name.endswith("/src/ipolarray.c")
        ]
        if len(members) != 1:
            raise ExternalReferenceError(
                f"expected one src/ipolarray.c in archive, found {len(members)}"
            )
        handle = bundle.extractfile(members[0])
        if handle is None:
            raise ExternalReferenceError("cannot read pinned src/ipolarray.c")
        source_bytes = handle.read()
    source = source_bytes.decode("utf-8")
    signature = "double approximate_solve(double Ii, double ji, double ki, double jf,"
    function = extract_braced_function(source, signature)
    function_hash = sha256_bytes(function.encode("utf-8"))
    if function_hash != IPOLE_APPROXIMATE_SOLVE_SHA256:
        raise ExternalReferenceError(
            "pinned ipole approximate_solve body changed: "
            f"{function_hash} != {IPOLE_APPROXIMATE_SOLVE_SHA256}"
        )
    return {
        "archivePath": str(archive),
        "archiveSha256": archive_hash,
        "member": members[0].name,
        "sourceSha256": sha256_bytes(source_bytes),
        "function": function,
        "functionSha256": function_hash,
    }


def compiler_identity(compiler: str) -> dict[str, str]:
    completed = subprocess.run(
        [compiler, "--version"], text=True, capture_output=True, check=True
    )
    return {
        "path": str(Path(compiler).resolve()),
        "version": completed.stdout.strip(),
    }


def run_ipole_scalar_subgate(
    archive: Path, out_dir: Path, requested_compiler: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    ipole = read_pinned_ipole(archive)
    compiler = requested_compiler or shutil.which("clang") or shutil.which("cc") or ""
    if not compiler:
        raise ExternalReferenceError("no C99 compiler found for pinned ipole sub-gate")
    compiler_info = compiler_identity(compiler)

    harness_source = f'''#include <math.h>
#include <stdio.h>

{ipole["function"]}

int main(void) {{
  char name[80];
  double initial, emissivity, absorption, length;
  while (scanf("%79s %lf %lf %lf %lf", name, &initial, &emissivity,
               &absorption, &length) == 5) {{
    double tau = 0.0;
    double result = approximate_solve(initial, emissivity, absorption,
                                      emissivity, absorption, length, &tau);
    printf("%s %.17g %.17g\\n", name, result, tau);
  }}
  return 0;
}}
'''
    c_path = out_dir / "ipole_unpolarized_scalar_harness.c"
    binary = out_dir / "ipole_unpolarized_scalar_harness"
    c_path.write_text(harness_source, encoding="utf-8")
    compile_command = [
        compiler,
        "-std=c99",
        "-O2",
        "-fno-fast-math",
        "-ffp-contract=off",
        str(c_path),
        "-lm",
        "-o",
        str(binary),
    ]
    compiled = subprocess.run(compile_command, text=True, capture_output=True)
    if compiled.returncode != 0:
        raise ExternalReferenceError(
            "pinned ipole scalar harness compilation failed:\n" + compiled.stderr
        )

    cases = [
        ("vacuum", 0.7, 0.0, 0.0, 3.0),
        ("pure_emission", 0.7, 1.25, 0.0, 4.0),
        ("tau_1e-12", 0.4, 2.3e-12, 1.0e-12, 1.0),
        ("tau_1e-6", 0.4, 2.3e-6, 1.0e-6, 1.0),
        ("tau_5e-4", 0.4, 2.3 * 5.0e-4, 5.0e-4, 1.0),
        ("tau_2e-3", 0.4, 2.3 * 2.0e-3, 2.0e-3, 1.0),
        ("tau_1", 0.4, 2.3, 1.0, 1.0),
        ("tau_50", 0.4, 2.3 * 50.0, 50.0, 1.0),
        ("tau_1000", 0.4, 2.3 * 1000.0, 1000.0, 1.0),
    ]
    stdin = "".join(
        f"{name} {initial:.17g} {emissivity:.17g} {absorption:.17g} {length:.17g}\n"
        for name, initial, emissivity, absorption, length in cases
    )
    executed = subprocess.run(
        [str(binary)], input=stdin, text=True, capture_output=True
    )
    if executed.returncode != 0:
        raise ExternalReferenceError(
            "compiled ipole scalar harness execution failed:\n" + executed.stderr
        )
    parsed: dict[str, tuple[float, float]] = {}
    for line in executed.stdout.splitlines():
        fields = line.split()
        if len(fields) != 3:
            raise ExternalReferenceError(f"unexpected ipole harness output: {line!r}")
        parsed[fields[0]] = (float(fields[1]), float(fields[2]))
    if set(parsed) != {case[0] for case in cases}:
        raise ExternalReferenceError("ipole harness did not return the complete case matrix")

    rows: list[dict[str, Any]] = []
    for name, initial, emissivity, absorption, length in cases:
        expected, expected_tau = exact_constant_step(
            initial, emissivity, absorption, length
        )
        actual, actual_tau = parsed[name]
        rows.append(
            {
                "name": name,
                "actual": actual,
                "analytic": expected,
                "absoluteError": abs(actual - expected),
                "relativeError": relative_error(actual, expected),
                "actualOpticalDepth": actual_tau,
                "analyticOpticalDepth": expected_tau,
                "opticalDepthAbsoluteError": abs(actual_tau - expected_tau),
            }
        )
    max_absolute = max(row["absoluteError"] for row in rows)
    max_tau_absolute = max(row["opticalDepthAbsoluteError"] for row in rows)
    result = {
        "passed": max_absolute <= 1.0e-13 and max_tau_absolute <= 2.0e-15,
        "externalIpoleCodeExecuted": True,
        "compiledUnmodifiedIpoleFunction": True,
        "fullIpoleExecutableBuiltOrExecuted": False,
        "polarizedTransportExecuted": False,
        "grmhdOrImagePathExecuted": False,
        "scope": "pinned ipole approximate_solve; constant coefficients; Stokes I only",
        "cases": rows,
        "maxAbsoluteError": max_absolute,
        "maxOpticalDepthAbsoluteError": max_tau_absolute,
    }
    provenance = {
        "referenceUrl": IPOLE_URL,
        "commit": IPOLE_COMMIT,
        "archivePath": ipole["archivePath"],
        "archiveSha256": ipole["archiveSha256"],
        "sourceMember": ipole["member"],
        "sourceSha256": ipole["sourceSha256"],
        "compiledFunction": "approximate_solve",
        "compiledFunctionSha256": ipole["functionSha256"],
        "harnessSourceSha256": sha256_file(c_path),
        "binarySha256": sha256_file(binary),
        "compiler": compiler_info,
        "compileCommand": compile_command,
        "compileReturnCode": compiled.returncode,
        "executionReturnCode": executed.returncode,
        "caseMatrixSha256": canonical_sha256(cases),
    }
    return result, provenance


def git_output(args: Sequence[str]) -> str:
    completed = subprocess.run(
        ["git", *args], cwd=str(ROOT), text=True, capture_output=True
    )
    return completed.stdout.strip() if completed.returncode == 0 else "unavailable"


def write_report(out_dir: Path, metrics: Mapping[str, Any]) -> Path:
    report = out_dir / "RT_COV_REF_1_REPORT.md"
    external = metrics["externalIpoleScalarStep"]
    refinement = metrics["segmentRefinement"]
    report.write_text(
        "\n".join(
            [
                "# RT-COV-REF-1 Report",
                "",
                f"Result: **{'PASS-SCOPED' if metrics['passed'] else 'FAIL'}**",
                "",
                "The gate validates the positive source-to-observer invariant scalar equation",
                "`d(I_nu/nu^3)/d lambda = j_nu/nu^2 - (nu alpha_nu)(I_nu/nu^3)`.",
                "",
                f"- analytic slab maximum absolute error: `{metrics['analyticSlabs']['maxAbsoluteError']:.6e}`",
                f"- redshift-invariant maximum relative error: `{metrics['redshiftTransform']['maxRelativeError']:.6e}`",
                f"- finest smooth-segment error: `{refinement['finestAbsoluteError']:.6e}`",
                f"- pinned ipole scalar-step maximum absolute error: `{external['maxAbsoluteError']:.6e}`",
                f"- hard unit/frame/orientation/RGB rejections: `{metrics['hardRejections']['passed']}`",
                "",
                "## Scope boundary",
                "",
                "The exact pinned ipole `approximate_solve` function was compiled and executed.",
                "The full ipole executable, polarized transport, GRMHD input, and image path were not built or run.",
                "No Swift/Metal production transfer path was executed. RT-0 remains unpromoted outside this",
                "constant-coefficient Stokes-I subdomain, and RT-1 remains blocked.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return report


def main() -> None:
    args = parse_args()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    analytic = analytic_slab_checks()
    redshift = redshift_invariant_checks()
    refinement = segment_refinement_checks()
    rejections = rejection_checks()
    external, external_provenance = run_ipole_scalar_subgate(
        args.ipole_archive, out_dir, args.compiler
    )

    metrics: dict[str, Any] = {
        "schemaVersion": "rt-cov-ref-1",
        "contractEquation": (
            "d(I_nu/nu^3)/d lambda = j_nu/nu^2 "
            "- (nu alpha_nu)(I_nu/nu^3)"
        ),
        "pathOrientation": "future-directed-source-to-observer",
        "backwardTraceRule": "reverse q=-k trace segments; integrate positive delta_lambda along k",
        "metricSignature": "-+++",
        "spectralDensity": "per-unit-frequency",
        "rgbOrPresentationConsumed": False,
        "productionSwiftMetalExecuted": False,
        "rt0PromotionAllowed": False,
        "rt1PromotionAllowed": False,
        "analyticSlabs": analytic,
        "redshiftTransform": redshift,
        "segmentRefinement": refinement,
        "hardRejections": rejections,
        "externalIpoleScalarStep": external,
    }
    metrics["passed"] = all(
        section["passed"]
        for section in (analytic, redshift, refinement, rejections, external)
    )

    metrics_path = out_dir / "covariant_transfer_reference_metrics.json"
    metrics_path.write_text(
        json.dumps(metrics, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    report_path = write_report(out_dir, metrics)

    script_path = Path(__file__).resolve()
    diff_bytes = subprocess.run(
        ["git", "diff", "--binary", "HEAD", "--"],
        cwd=str(ROOT),
        capture_output=True,
    ).stdout
    manifest = {
        "schemaVersion": "rt-cov-ref-1-manifest",
        "createdUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "command": [sys.executable, str(script_path), *sys.argv[1:]],
        "project": {
            "root": str(ROOT),
            "commit": git_output(["rev-parse", "HEAD"]),
            "trackedDiffSha256": sha256_bytes(diff_bytes),
            "validatorPath": str(script_path.relative_to(ROOT)),
            "validatorSha256": sha256_file(script_path),
        },
        "runtime": {
            "python": sys.version,
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "conventions": {
            **REQUIRED_METADATA,
            "equation": metrics["contractEquation"],
            "coefficientTransforms": redshift["transforms"],
            "negativeAbsorptionPolicy": "rejected outside RT-COV-REF-1 scope",
        },
        "externalIpole": external_provenance,
        "metricsPath": str(metrics_path),
        "metricsSha256": sha256_file(metrics_path),
        "reportPath": str(report_path),
        "reportSha256": sha256_file(report_path),
        "scopeClaims": {
            "externalIpoleFunctionExecuted": True,
            "fullIpoleExecutableExecuted": False,
            "productionRendererExecuted": False,
            "polarizedTransferValidated": False,
            "grmhdImageValidated": False,
            "rgbOrPresentationUsed": False,
        },
    }
    manifest_path = out_dir / "covariant_transfer_reference_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    summary = {
        "passed": metrics["passed"],
        "analyticMaxAbsoluteError": analytic["maxAbsoluteError"],
        "redshiftMaxRelativeError": redshift["maxRelativeError"],
        "refinementFinestAbsoluteError": refinement["finestAbsoluteError"],
        "ipoleMaxAbsoluteError": external["maxAbsoluteError"],
        "externalIpoleFunctionExecuted": external["externalIpoleCodeExecuted"],
        "fullIpoleExecutableBuiltOrExecuted": external[
            "fullIpoleExecutableBuiltOrExecuted"
        ],
        "metrics": str(metrics_path),
        "manifest": str(manifest_path),
        "report": str(report_path),
    }
    if not args.quiet:
        print(json.dumps(summary, indent=2, sort_keys=True))
    if not metrics["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
