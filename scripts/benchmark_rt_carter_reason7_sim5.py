#!/usr/bin/env python3
"""Compare exact-launch reason-7 Carter momenta with pinned pristine SIM5.

The input is the exact report emitted by ``diagnose_rt_covariant_reason7.py``.
For every captured production failure, this benchmark gives SIM5 the same
Kerr spin, Boyer-Lindquist position, future-directed energy-normalized
constants of motion, and independently inferred radial/polar branches.
SIM5's ``photon_momentum`` then reconstructs the contravariant null momentum
in binary64.  The result is lowered with SIM5's own Kerr metric and converted
back to the renderer's past-directed canonical-covector convention.

This is deliberately a pointwise external-code comparison.  A diagnostic
report hash, pristine SIM5 commit, clean worktree, source hash, configuration
bytes, branch signs, null constraint, cyclic constants, and Carter invariant
all fail closed.  A current-selector candidate may be validated, but this does
not promote a full trajectory, transfer solution, or external image equality.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from typing import Any, Mapping, Sequence


sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
GEODESIC_BENCHMARK = ROOT / "scripts" / "benchmark_geodesic_trajectory_sim5.py"
DEFAULT_DIAGNOSTIC = Path(
    "/private/tmp/bh_rt_covariant_reason7_replay/"
    "rt_covariant_reason7_replay.json"
)
DEFAULT_SIM5 = Path("/private/tmp/sim5-blackhole-benchmark-clean")
DEFAULT_OUT = Path("/private/tmp/bh_rt_carter_reason7_sim5")

EXPECTED_SIM5_COMMIT = "0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3"
EXPECTED_SIM5_KERR_SHA256 = (
    "fd2d52fb5e6807ea68dc80ab95e70f285ade151587600a045d65dc6df63a566d"
)

# Declared before execution.  Near a polar turning point p_theta approaches
# zero, so a component-relative error is mathematically singular and
# scientifically misleading.  The polar comparison is normalized by the
# Carter/polar natural momentum scale used by the production correction gate.
TOLERANCES = {
    "gpuCanonicalPrRelative": 2.0e-6,
    "gpuCanonicalPthetaCarterScale": 5.0e-5,
    "sim5ScaledNull": 2.0e-12,
    "sim5CyclicCovectorAbsolute": 2.0e-12,
    "sim5CarterRelative": 2.0e-12,
    "minimumMutationFailureFactor": 100.0,
}


SIM5_HARNESS = r'''
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "src/sim5lib.h"

static double scaled_null(const double k[4], sim5metric *metric) {
    double cov[4];
    cov[0] = metric->g00*k[0] + metric->g03*k[3];
    cov[1] = metric->g11*k[1];
    cov[2] = metric->g22*k[2];
    cov[3] = metric->g03*k[0] + metric->g33*k[3];
    double raw = 0.0;
    double scale = 1.0;
    for (int i=0; i<4; ++i) {
        raw += cov[i]*k[i];
        scale += fabs(cov[i]*k[i]);
    }
    return fabs(raw)/scale;
}

int main(void) {
    int row;
    double a, r, theta, energy, q_phi, carter_q;
    double radial_sign, polar_sign;
    while (scanf("%d %lf %lf %lf %lf %lf %lf %lf %lf",
                 &row, &a, &r, &theta, &energy, &q_phi, &carter_q,
                 &radial_sign, &polar_sign) == 9) {
        if (!(energy > 0.0) || !(r > 0.0) ||
            !isfinite(theta) || !isfinite(q_phi) || !isfinite(carter_q)) {
            fprintf(stderr, "invalid input row %d\n", row);
            return 3;
        }
        double lambda = -q_phi/energy;
        double sim5_q = carter_q/(energy*energy);
        double k_unit[4];
        photon_momentum(a, r, cos(theta), lambda, sim5_q,
                        radial_sign, polar_sign, k_unit);
        sim5metric metric;
        kerr_metric(a, r, cos(theta), &metric);
        double k[4];
        for (int i=0; i<4; ++i) k[i] = energy*k_unit[i];

        /* Renderer q^mu is past directed, q^mu=-k^mu. */
        double q_t = -(metric.g00*k[0] + metric.g03*k[3]);
        double q_r = -metric.g11*k[1];
        double q_theta = -metric.g22*k[2];
        double q_phi_out = -(metric.g03*k[0] + metric.g33*k[3]);
        double carter_out = photon_carter_const(k, &metric);
        double null_scaled = scaled_null(k, &metric);
        printf("R %d %.17g %.17g %.17g %.17g %.17g %.17g "
               "%.17g %.17g %.17g %.17g %.17g %.17g\n",
               row, k[0], k[1], k[2], k[3],
               q_t, q_r, q_theta, q_phi_out,
               carter_out, null_scaled, lambda, sim5_q);
    }
    return 0;
}
'''


class BenchmarkError(RuntimeError):
    """A hard provenance, build, execution, or comparison failure."""


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def run(
    command: Sequence[str],
    *,
    cwd: Path,
    input_text: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    developer = Path("/Applications/Xcode.app/Contents/Developer")
    if developer.is_dir():
        environment["DEVELOPER_DIR"] = str(developer)
    completed = subprocess.run(
        list(command),
        cwd=cwd,
        env=environment,
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if check and completed.returncode != 0:
        raise BenchmarkError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def reset_private_tmp(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    private_tmp = Path("/private/tmp").resolve()
    if resolved == private_tmp or private_tmp not in resolved.parents:
        raise BenchmarkError("output directory must be a child of /private/tmp")
    if resolved.exists():
        shutil.rmtree(resolved)
    resolved.mkdir(parents=True)
    return resolved


def load_geodesic_benchmark() -> Any:
    spec = importlib.util.spec_from_file_location(
        "bh_geodesic_sim5_reference", GEODESIC_BENCHMARK
    )
    if spec is None or spec.loader is None:
        raise BenchmarkError(f"cannot import {GEODESIC_BENCHMARK}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    if module.SIM5_COMMIT != EXPECTED_SIM5_COMMIT:
        raise BenchmarkError("local geodesic benchmark pins a different SIM5 commit")
    return module


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--diagnostic-report", type=Path, default=DEFAULT_DIAGNOSTIC
    )
    parser.add_argument(
        "--expected-diagnostic-sha256", required=True,
        help="fail closed unless the input report has this exact SHA-256",
    )
    parser.add_argument("--sim5-root", type=Path, default=DEFAULT_SIM5)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def preflight_sim5(root: Path) -> dict[str, Any]:
    root = root.resolve()
    if not root.is_dir() or not (root / ".git").exists():
        raise BenchmarkError(f"SIM5 path is not a git checkout: {root}")
    commit = run(["git", "rev-parse", "HEAD"], cwd=root).stdout.strip()
    status = run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=root
    ).stdout.splitlines()
    ignored = run(
        [
            "git", "status", "--porcelain=v1", "--untracked-files=all",
            "--ignored",
        ],
        cwd=root,
    ).stdout.splitlines()
    kerr = root / "src" / "sim5kerr.c"
    config = root / "src" / "sim5config.h"
    config_default = root / "src" / "sim5config.h.default"
    if not all(path.is_file() for path in (kerr, config, config_default)):
        raise BenchmarkError("SIM5 required source/configuration file is missing")
    observed = {
        "root": str(root),
        "commit": commit,
        "worktreeStatus": status,
        "ignoredStatus": ignored,
        "sim5kerrSHA256": sha256_file(kerr),
        "configSHA256": sha256_file(config),
        "configDefaultSHA256": sha256_file(config_default),
        "configMatchesTrackedDefault": (
            config.read_bytes() == config_default.read_bytes()
        ),
        "remote": run(["git", "remote", "get-url", "origin"], cwd=root)
        .stdout.strip(),
    }
    failures: list[str] = []
    if commit != EXPECTED_SIM5_COMMIT:
        failures.append(f"commit={commit}")
    if status:
        failures.append(f"dirty-worktree={status}")
    if ignored != ["!! src/sim5config.h"]:
        failures.append(f"unexpected-ignored-paths={ignored}")
    if observed["sim5kerrSHA256"] != EXPECTED_SIM5_KERR_SHA256:
        failures.append(f"sim5kerr-sha={observed['sim5kerrSHA256']}")
    if not observed["configMatchesTrackedDefault"]:
        failures.append("sim5config.h differs from tracked default")
    if failures:
        raise BenchmarkError(
            "SIM5 exact-reference preflight failed: " + "; ".join(failures)
        )
    return observed


def load_diagnostic(path: Path, expected_sha256: str) -> dict[str, Any]:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise BenchmarkError(f"diagnostic report is missing: {resolved}")
    observed_hash = sha256_file(resolved)
    if observed_hash != expected_sha256.lower():
        raise BenchmarkError(
            f"diagnostic SHA-256 mismatch: {observed_hash} != "
            f"{expected_sha256.lower()}"
        )
    report = json.loads(resolved.read_text(encoding="utf-8"))
    if (
        report.get("schema") not in {
            "blackhole-rt-covariant-reason7-replay-v1",
            "blackhole-rt-covariant-reason7-replay-v2",
            "blackhole-rt-covariant-reason7-replay-v3",
        }
        or report.get("status") != "PASS-SCOPED-REASON7-DIAGNOSTIC"
        or report.get("passed") is not True
        or report.get("scientificPromotion") is not False
    ):
        raise BenchmarkError("input is not a passing non-promoting reason-7 report")
    rows = report.get("replayRows")
    if not isinstance(rows, list) or not rows:
        raise BenchmarkError("diagnostic report has no replay rows")
    for row in rows:
        candidate = candidate_payload(row)
        if (
            candidate.get("stateCandidateValid") is not True
            or candidate.get("localStateValid") is not True
            or candidate.get("methodID") != 2
        ):
            raise BenchmarkError(
                "diagnostic row is not a valid exact-launch Carter candidate"
            )
    return report


def candidate_payload(row: Mapping[str, Any]) -> Mapping[str, Any]:
    exact = row.get("carterSeparatedExactLaunchInvariant")
    if isinstance(exact, Mapping):
        return exact
    legacy = row.get("carterSeparatedCounterfactual")
    if isinstance(legacy, Mapping):
        return legacy
    raise BenchmarkError("diagnostic row has no Carter candidate payload")


def build_sim5(
    sim5_root: Path, out: Path, minimal_translation_unit: str
) -> tuple[Path, dict[str, Any]]:
    compiler = shutil.which("clang")
    if compiler is None:
        raise BenchmarkError("clang is required")
    minimal = out / "sim5_minimal.c"
    harness = out / "sim5_carter_reason7_harness.c"
    object_file = out / "sim5_minimal.o"
    binary = out / "sim5_carter_reason7_harness"
    minimal.write_text(minimal_translation_unit, encoding="utf-8")
    harness.write_text(SIM5_HARNESS, encoding="utf-8")
    compile_command = [
        compiler, "-O3", "-std=gnu11", "-fgnu89-inline", "-fno-fast-math",
        "-I", str(sim5_root), "-I", str(sim5_root / "src"),
        "-c", str(minimal), "-o", str(object_file),
    ]
    link_command = [
        compiler, "-O3", "-std=gnu11", "-fno-fast-math",
        "-I", str(sim5_root), "-I", str(sim5_root / "src"),
        str(harness), str(object_file), "-lm", "-o", str(binary),
    ]
    compile_result = run(compile_command, cwd=ROOT)
    link_result = run(link_command, cwd=ROOT)
    return binary, {
        "compiler": str(Path(compiler).resolve()),
        "compilerVersion": run(
            [compiler, "--version"], cwd=ROOT
        ).stdout.splitlines()[0],
        "compileCommand": compile_command,
        "compileStderr": compile_result.stderr,
        "linkCommand": link_command,
        "linkStderr": link_result.stderr,
        "minimalTranslationUnitSHA256": sha256_file(minimal),
        "harnessSHA256": sha256_file(harness),
        "binarySHA256": sha256_file(binary),
        "adapter": (
            "unchanged pinned SIM5 sources in the existing minimal translation "
            "unit; CUDA is defined only around sim5raytrace.c to select its "
            "file-scope helper"
        ),
    }


def infer_spin(report: Mapping[str, Any]) -> float:
    runs = report.get("productionWitnessRuns")
    if not isinstance(runs, list) or not runs:
        capture = report.get("witnessCapture")
        runs = capture.get("runs") if isinstance(capture, Mapping) else None
    if not isinstance(runs, list) or not runs:
        raise BenchmarkError("diagnostic report lacks witness-capture command")
    command = runs[0].get("command")
    if not isinstance(command, list) or "--spin" not in command:
        raise BenchmarkError("diagnostic command lacks --spin")
    index = command.index("--spin")
    try:
        spin = float(command[index + 1])
    except (IndexError, TypeError, ValueError) as error:
        raise BenchmarkError("diagnostic spin is malformed") from error
    if not math.isfinite(spin) or abs(spin) >= 1.0:
        raise BenchmarkError("diagnostic spin is outside subextremal Kerr")
    return spin


def round_to_ieee_binary32(value: float) -> float:
    """Return the exact binary64 spelling of the production Metal float."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


def relative_error(observed: float, expected: float) -> float:
    return abs(observed - expected) / max(abs(expected), sys.float_info.min)


def parse_sim5_output(
    text: str,
    expected_rows: int,
    *,
    require_finite: bool = True,
) -> list[dict[str, float]]:
    rows: list[dict[str, float]] = []
    for line in text.splitlines():
        fields = line.split()
        if not fields or fields[0] != "R":
            continue
        if len(fields) != 14:
            raise BenchmarkError(f"malformed SIM5 result: {line}")
        values = [float(value) for value in fields[2:]]
        if require_finite and not all(math.isfinite(value) for value in values):
            raise BenchmarkError(f"non-finite SIM5 result: {line}")
        rows.append(
            {
                "row": int(fields[1]),
                "kT": values[0],
                "kR": values[1],
                "kTheta": values[2],
                "kPhi": values[3],
                "qT": values[4],
                "qR": values[5],
                "qTheta": values[6],
                "qPhi": values[7],
                "carterQ": values[8],
                "scaledNull": values[9],
                "lambda": values[10],
                "normalizedCarterQ": values[11],
            }
        )
    if len(rows) != expected_rows or [row["row"] for row in rows] != list(
        range(expected_rows)
    ):
        raise BenchmarkError("SIM5 output row count/order mismatch")
    return rows


def make_input(
    report: Mapping[str, Any], spin: float,
    *, radial_sign_mutation: bool = False,
    polar_sign_mutation: bool = False,
    carter_normalization_mutation: bool = False,
) -> str:
    lines: list[str] = []
    for index, row in enumerate(report["replayRows"]):
        witness = row["witness"]
        candidate = candidate_payload(row)["candidate"]
        energy = float(witness["qT"])
        q_r = float(candidate["pr"])
        q_theta = float(candidate["ptheta"])
        if energy <= 0.0 or q_r == 0.0 or q_theta == 0.0:
            raise BenchmarkError("branch inference requires E>0 and nonzero momenta")
        # SIM5 returns the future vector k^mu; renderer q^mu=-k^mu.
        radial_sign = -math.copysign(1.0, q_r)
        polar_sign = -math.copysign(1.0, q_theta)
        if radial_sign_mutation:
            radial_sign *= -1.0
        if polar_sign_mutation:
            polar_sign *= -1.0
        carter_q = float(witness["carterQ"])
        if carter_normalization_mutation:
            # The harness divides this value by E^2.  Supplying Q*E^2 creates
            # the common error of treating an already normalized value as Q.
            carter_q *= energy * energy
        values = (
            index, spin, float(candidate["r"]), float(candidate["theta"]),
            energy, float(witness["qPhi"]), carter_q,
            radial_sign, polar_sign,
        )
        lines.append(" ".join(str(value) for value in values))
    return "\n".join(lines) + "\n"


def compare_rows(
    report: Mapping[str, Any],
    sim5_rows: Sequence[Mapping[str, float]],
    spin: float,
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    comparisons: list[dict[str, Any]] = []
    for source, sim5 in zip(report["replayRows"], sim5_rows):
        witness = source["witness"]
        candidate = candidate_payload(source)["candidate"]
        energy = float(witness["qT"])
        q_phi = float(witness["qPhi"])
        carter_q = float(witness["carterQ"])
        theta = float(candidate["theta"])
        sin2 = max(math.sin(theta) ** 2, sys.float_info.min)
        angular_term = math.cos(theta) ** 2 * (
            q_phi * q_phi / sin2 - spin * spin * energy * energy
        )
        ptheta_carter_scale = math.sqrt(
            max(abs(carter_q) + abs(angular_term), 1.0)
        )
        errors = {
            "canonicalPrRelative": relative_error(
                float(candidate["pr"]), float(sim5["qR"])
            ),
            "canonicalPthetaComponentRelative": relative_error(
                float(candidate["ptheta"]), float(sim5["qTheta"])
            ),
            "canonicalPthetaCarterScale": (
                abs(float(candidate["ptheta"]) - float(sim5["qTheta"]))
                / ptheta_carter_scale
            ),
            "qTAbsolute": abs(float(sim5["qT"]) - energy),
            "qPhiAbsolute": abs(float(sim5["qPhi"]) - q_phi),
            "carterRelative": relative_error(
                float(sim5["carterQ"]), carter_q
            ),
            "scaledNull": float(sim5["scaledNull"]),
        }
        comparisons.append(
            {
                "pixel": source["pixel"],
                "gpuCarterCandidate": candidate,
                "sim5PastDirectedCanonical": {
                    "qT": sim5["qT"],
                    "qR": sim5["qR"],
                    "qTheta": sim5["qTheta"],
                    "qPhi": sim5["qPhi"],
                },
                "sim5FutureContravariant": {
                    "kT": sim5["kT"],
                    "kR": sim5["kR"],
                    "kTheta": sim5["kTheta"],
                    "kPhi": sim5["kPhi"],
                },
                "constants": {
                    "energy": energy,
                    "lambda": sim5["lambda"],
                    "carterQ": carter_q,
                    "normalizedCarterQ": sim5["normalizedCarterQ"],
                    "pthetaCarterNaturalScale": ptheta_carter_scale,
                },
                "errors": errors,
            }
        )
    maxima = {
        key: max(row["errors"][key] for row in comparisons)
        for key in comparisons[0]["errors"]
    }
    return comparisons, maxima


def analyze_mutation(
    report: Mapping[str, Any], rows: Sequence[Mapping[str, float]]
) -> tuple[float | None, bool]:
    mismatch = 0.0
    finite_rows = 0
    domain_rejected = False
    for source, row in zip(report["replayRows"], rows):
        candidate = candidate_payload(source)["candidate"]
        if not all(
            math.isfinite(float(row[key]))
            for key in ("qR", "qTheta", "scaledNull")
        ):
            domain_rejected = True
            continue
        finite_rows += 1
        mismatch = max(
            mismatch,
            relative_error(float(candidate["pr"]), float(row["qR"])),
            relative_error(float(candidate["ptheta"]), float(row["qTheta"])),
        )
    return (mismatch if finite_rows else None), domain_rejected


def main() -> int:
    args = parse_args()
    out = reset_private_tmp(args.out_dir)
    diagnostic_path = args.diagnostic_report.expanduser().resolve()
    diagnostic = load_diagnostic(
        diagnostic_path, args.expected_diagnostic_sha256
    )
    requested_spin = infer_spin(diagnostic)
    # PackedParams.spin is Swift Float and the Metal ABI consumes that exact
    # IEEE-754 binary32 value.  Feeding SIM5 the CLI's binary64 parse instead
    # compares two different Kerr metrics; close to r_+ the small difference
    # in Delta is amplified in canonical p_r.  Promote the packed binary32
    # value to binary64 so both implementations receive identical input bits.
    spin = round_to_ieee_binary32(requested_spin)
    metric_input = diagnostic.get("metricInput")
    if isinstance(metric_input, Mapping):
        reported_spin = float(
            metric_input["productionPackedSpinBinary32PromotedToBinary64"]
        )
        if reported_spin != spin:
            raise BenchmarkError(
                "diagnostic packed-spin provenance disagrees with the "
                "witness command"
            )
    sim5_root = args.sim5_root.expanduser().resolve()
    sim5_preflight = preflight_sim5(sim5_root)
    geodesic_module = load_geodesic_benchmark()
    binary, build = build_sim5(
        sim5_root, out, geodesic_module.SIM5_MINIMAL_TRANSLATION_UNIT
    )

    nominal_input = make_input(diagnostic, spin)
    nominal_run = run(
        [str(binary)], cwd=ROOT, input_text=nominal_input
    )
    nominal_rows = parse_sim5_output(
        nominal_run.stdout, len(diagnostic["replayRows"])
    )
    comparisons, maxima = compare_rows(diagnostic, nominal_rows, spin)
    minimum_nominal_cap = min(
        TOLERANCES["gpuCanonicalPrRelative"],
        TOLERANCES["gpuCanonicalPthetaCarterScale"],
    )
    mutation_floor = (
        TOLERANCES["minimumMutationFailureFactor"] * minimum_nominal_cap
    )

    mutations: dict[str, Any] = {}
    for name, kwargs in (
        ("radialBranchFlip", {"radial_sign_mutation": True}),
        ("polarBranchFlip", {"polar_sign_mutation": True}),
        (
            "doubleCarterNormalization",
            {"carter_normalization_mutation": True},
        ),
    ):
        mutation_input = make_input(diagnostic, spin, **kwargs)
        mutation_run = run(
            [str(binary)], cwd=ROOT, input_text=mutation_input
        )
        mutation_rows = parse_sim5_output(
            mutation_run.stdout,
            len(diagnostic["replayRows"]),
            require_finite=False,
        )
        maximum_mismatch, domain_rejected = analyze_mutation(
            diagnostic, mutation_rows
        )
        mutations[name] = {
            "maximumFiniteCanonicalRelativeMismatch": maximum_mismatch,
            "externalDomainRejected": domain_rejected,
            "stdoutSHA256": hashlib.sha256(
                mutation_run.stdout.encode("utf-8")
            ).hexdigest(),
            "stderrSHA256": hashlib.sha256(
                mutation_run.stderr.encode("utf-8")
            ).hexdigest(),
        }
        mutations[name]["detected"] = (
            domain_rejected
            or (
                maximum_mismatch is not None
                and maximum_mismatch >= mutation_floor
            )
        )

    sim5_postflight = preflight_sim5(sim5_root)
    checks = {
        "diagnosticRemainsExact": (
            sha256_file(diagnostic_path)
            == args.expected_diagnostic_sha256.lower()
        ),
        "sim5StableThroughRun": sim5_preflight == sim5_postflight,
        "allGPUCandidatesAreExactLaunchSelectorOutputs": all(
            candidate_payload(row)["stateCandidateValid"] is True
            and candidate_payload(row)["localStateValid"] is True
            and candidate_payload(row)["methodID"] == 2
            for row in diagnostic["replayRows"]
        ),
        "canonicalPrAgrees": (
            maxima["canonicalPrRelative"]
            <= TOLERANCES["gpuCanonicalPrRelative"]
        ),
        "canonicalPthetaAgreesOnCarterScale": (
            maxima["canonicalPthetaCarterScale"]
            <= TOLERANCES["gpuCanonicalPthetaCarterScale"]
        ),
        "sim5NullConstraint": (
            maxima["scaledNull"] <= TOLERANCES["sim5ScaledNull"]
        ),
        "sim5CyclicConstants": (
            max(maxima["qTAbsolute"], maxima["qPhiAbsolute"])
            <= TOLERANCES["sim5CyclicCovectorAbsolute"]
        ),
        "sim5CarterInvariant": (
            maxima["carterRelative"] <= TOLERANCES["sim5CarterRelative"]
        ),
        "radialSignMutationDetected": (
            mutations["radialBranchFlip"]["detected"] is True
        ),
        "polarSignMutationDetected": (
            mutations["polarBranchFlip"]["detected"] is True
        ),
        "carterNormalizationMutationDetected": (
            mutations["doubleCarterNormalization"]["detected"] is True
        ),
        "scientificPromotionIsFalse": True,
    }
    passed = all(checks.values())
    report = {
        "schema": "blackhole-rt-carter-reason7-sim5-benchmark-v3",
        "generatedAtUTC": utc_now(),
        "status": (
            "PASS-SCOPED-CARTER-MOMENTUM-SIM5"
            if passed else "FAIL-CARTER-MOMENTUM-SIM5"
        ),
        "passed": passed,
        "scientificPromotion": False,
        "claim": (
            "pointwise binary32 Metal exact-launch Carter-conditioned momentum "
            "agrees with pinned pristine SIM5 photon_momentum in binary64 "
            "under radial-component and Carter-natural polar scales"
        ),
        "forbiddenInference": (
            "this pointwise comparison does not validate a full trajectory, "
            "global turning-point branch continuity, radiative transfer, "
            "absolute flux, or external image equality"
        ),
        "diagnostic": {
            "path": str(diagnostic_path),
            "sha256": sha256_file(diagnostic_path),
            "status": diagnostic["status"],
            "rowCount": len(diagnostic["replayRows"]),
            "requestedSpinBinary64": requested_spin,
            "productionPackedSpinBinary32PromotedToBinary64": spin,
        },
        "sim5Preflight": sim5_preflight,
        "sim5Postflight": sim5_postflight,
        "externalConvention": {
            "sim5InputCoordinate": "(t,r,theta,phi), with m=cos(theta)",
            "sim5Output": "future-directed contravariant k^mu with E=1",
            "lambda": "L/E=-renderer_q_phi/renderer_q_t",
            "normalizedCarter": "Q/E^2=renderer_CarterQ/renderer_q_t^2",
            "rendererConversion": "q^mu=-E*k^mu, then lower with SIM5 g_mu_nu",
            "radialBranch": "sign(k^r)=-sign(renderer q_r)",
            "polarBranch": "sign(k^theta)=-sign(renderer q_theta)",
            "sharedSpinInput": (
                "SIM5 receives the exact PackedParams.spin IEEE binary32 "
                "value promoted losslessly to binary64"
            ),
        },
        "thresholdsDeclaredBeforeRun": TOLERANCES,
        "build": build,
        "checks": checks,
        "maxima": maxima,
        "mutations": mutations,
        "rows": comparisons,
    }
    report_path = out / "rt_carter_reason7_sim5_benchmark.json"
    write_json(report_path, report)
    manifest = {
        "schema": "blackhole-rt-carter-reason7-sim5-artifacts-v1",
        "report": str(report_path),
        "reportSHA256": sha256_file(report_path),
        "artifacts": [
            {
                "path": str(path),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            for path in sorted(out.iterdir())
            if path.is_file() and path != report_path
        ],
    }
    write_json(out / "artifact_manifest.json", manifest)
    if not args.quiet:
        print(json.dumps(
            {
                "status": report["status"],
                "report": str(report_path),
                "reportSHA256": sha256_file(report_path),
                "maxima": maxima,
                "mutations": mutations,
            },
            indent=2,
            sort_keys=True,
        ))
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (BenchmarkError, json.JSONDecodeError, OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(2)
