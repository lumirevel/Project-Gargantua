#!/usr/bin/env python3
"""Compare circular timelike worldlines and parallel transport with Gyoto.

This is the trajectory-level continuation of ``benchmark_observer_gyoto.py``.
It compiles a small C++ harness against the same pinned, pristine Gyoto build
and uses only public Gyoto APIs:

* ``Metric::KerrBL::circularVelocity`` for the initial four-velocity;
* ``Worldline::setInitialCondition`` and ``Worldline::xFill(..., proper=true)``;
* ``Worldline::get_tau`` and ``Worldline::getCoord(size_t, state_t&)``;
* ``Worldline::parallelTransport`` for two spacelike basis vectors.

The corpus contains a Schwarzschild circular geodesic at r=24M and stable
signed-Kerr circular geodesics.  Three nested fixed-step Gyoto runs are
sampled on the same proper-time grid and compared with the independent
binary64, complex-step-connection oracle in
``validate_observer_worldline_reference.py``.  Gyoto exposes two transported
basis vectors; the third is reconstructed with the metric volume form and is
labelled as such.  An optional production Metal schedule readback can be
compared at the identical Schwarzschild proper-time events.

This benchmark is deliberately scoped.  It does not test accelerated
Fermi--Walker cameras, horizon-regular free fall, slow light, or a second
external worldline implementation, and it never promotes those domains.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import shlex
import subprocess
import sys
from dataclasses import dataclass
from itertools import permutations
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
EVENT_BENCHMARK = ROOT / "scripts" / "benchmark_observer_gyoto.py"
WORLDLINE_REFERENCE = ROOT / "scripts" / "validate_observer_worldline_reference.py"
DEFAULT_OUT = Path("/private/tmp/bh_observer_worldline_gyoto")

GYOTO_STEPS = (16, 32, 64)
ORACLE_STEPS = (8192, 16384)
SAMPLE_COUNT = 17
PRODUCTION_STEPS = (16, 32, 64)

TOLERANCES = {
    "proper_time_grid_abs_M": 5.0e-10,
    "position_scaled_abs": 3.0e-10,
    "phi_wrapped_abs_rad": 3.0e-10,
    "four_velocity_scaled_abs": 3.0e-10,
    "attitude_scaled_abs": 2.0e-12,
    "timelike_normalization_abs": 1.0e-12,
    "transport_gram_abs": 1.0e-12,
    "oracle_transport_refinement_abs": 3.0e-13,
    "schwarzschild_de_sitter_angle_abs_rad": 1.0e-10,
    "production_float_position_abs": 1.0e-6,
    "production_float_velocity_abs": 1.0e-6,
    "production_float_attitude_abs": 1.0e-6,
    "refinement_roundoff_plateau": 1.0e-11,
}


@dataclass(frozen=True)
class OrbitCase:
    name: str
    family: str
    spin: float
    radius_m: float
    direction: int


CASES = (
    OrbitCase("schwarzschild_r24_splus", "schwarzschild", 0.0, 24.0, +1),
    OrbitCase("kerr_ap0p7_r12_splus", "kerr", +0.7, 12.0, +1),
    OrbitCase("kerr_ap0p7_r12_sminus", "kerr", +0.7, 12.0, -1),
    OrbitCase("kerr_am0p7_r12_splus", "kerr", -0.7, 12.0, +1),
    OrbitCase("kerr_am0p7_r12_sminus", "kerr", -0.7, 12.0, -1),
)


HARNESS_SOURCE = r'''
#include <GyotoKerrBL.h>
#include <GyotoSmartPointer.h>
#include <GyotoWorldline.h>

#include <cmath>
#include <iomanip>
#include <iostream>
#include <string>
#include <vector>

class MassiveWorldline final : public Gyoto::Worldline {
 public:
  double getMass() const override { return 1.0; }
};

int main() {
  std::ios::sync_with_stdio(false);
  std::cin.tie(nullptr);
  std::cout << std::scientific << std::setprecision(17);

  std::string case_id;
  double spin, radius, duration;
  int direction;
  std::size_t steps, samples;
  while (std::cin >> case_id >> spin >> radius >> direction
                  >> duration >> steps >> samples) {
    if (!(std::isfinite(spin) && std::isfinite(radius) &&
          std::isfinite(duration)) || std::abs(spin) >= 1.0 ||
        radius <= 0.0 || duration <= 0.0 ||
        (direction != -1 && direction != 1) || steps == 0 ||
        samples < 2 || steps % (samples - 1) != 0) {
      return 31;
    }

    Gyoto::SmartPointer<Gyoto::Metric::KerrBL> metric(
        new Gyoto::Metric::KerrBL());
    metric->spin(spin);
    double position[4] = {0.0, radius, 0.5 * M_PI, 0.0};
    double velocity[4] = {0.0, 0.0, 0.0, 0.0};
    metric->circularVelocity(position, velocity,
                             static_cast<double>(direction));
    double metric_cov[4][4];
    metric->gmunu(metric_cov, position);
    if (!(metric_cov[1][1] > 0.0 && metric_cov[2][2] > 0.0)) return 32;

    // The independent oracle orders its initial rest triad as
    // (radial, polar, positive-coordinate-azimuth tangent).  Gyoto stores
    // two transported vectors, so transport radial and polar directly.
    double radial[4] = {0.0, 1.0 / std::sqrt(metric_cov[1][1]), 0.0, 0.0};
    double polar[4] = {0.0, 0.0, 1.0 / std::sqrt(metric_cov[2][2]), 0.0};
    double initial[8];
    for (int mu = 0; mu < 4; ++mu) {
      initial[mu] = position[mu];
      initial[mu + 4] = velocity[mu];
    }

    MassiveWorldline line;
    line.integrator("runge_kutta_fehlberg78");
    line.integ31(false);
    line.adaptive(false);
    line.checkBasis(false);  // no hidden Gram--Schmidt correction
    line.parallelTransport(true);
    line.delta(duration / static_cast<double>(steps));
    line.maxiter(steps + 16);
    line.normTol(1.0e-12);
    line.setInitialCondition(metric, initial, +1, radial, polar);
    line.xFill(duration, true);

    std::size_t const stride = steps / (samples - 1);
    std::size_t const initial_index = line.getI0();
    std::size_t const minimum_index = line.getImin();
    if (line.getImax() < initial_index + steps) return 33;
    std::vector<double> proper_times(line.get_nelements());
    line.get_tau(proper_times.data());

    for (std::size_t sample = 0; sample < samples; ++sample) {
      std::size_t const index = initial_index + sample * stride;
      Gyoto::state_t state(16);
      line.getCoord(index, state);
      double const tau = proper_times[index - minimum_index];
      std::cout << case_id << ' ' << spin << ' ' << radius << ' '
                << direction << ' ' << duration << ' ' << steps << ' '
                << samples << ' ' << sample << ' ' << tau;
      for (double value : state) std::cout << ' ' << value;
      std::cout << '\n';
    }
  }
  return 0;
}
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--gyoto-root", type=Path, default=Path("/private/tmp/gyoto-cedb8e5e77f2"))
    parser.add_argument("--gyoto-build", type=Path, default=Path("/private/tmp/gyoto-build-reference"))
    parser.add_argument("--gyoto-prefix", type=Path, default=Path("/private/tmp/gyoto-install-reference"))
    parser.add_argument("--xerces-prefix", type=Path, default=Path("/private/tmp/xerces-install-gyoto"))
    parser.add_argument("--eigen-root", type=Path, default=Path("/private/tmp/eigen-3.4.0-gyoto"))
    parser.add_argument("--boost-root", type=Path, default=Path("/private/tmp/boost_1_85_0"))
    parser.add_argument("--clangxx", default="/usr/bin/clang++")
    parser.add_argument(
        "--production-readback",
        type=Path,
        help="optional observerWorldlineMetalReadbackV1 JSON for the r=24M Schwarzschild case",
    )
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def load_module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def compile_harness(args: argparse.Namespace, base: Any) -> tuple[Path, list[str], Path, Path, Path]:
    source = args.out_dir / "gyoto_observer_worldline_harness.cpp"
    source.write_text(HARNESS_SOURCE, encoding="utf-8")
    binary = args.out_dir / "gyoto_observer_worldline_harness"
    core = base.find_core_library(args.gyoto_build, args.gyoto_prefix)
    kerr_object = args.gyoto_build / "lib" / ".libs" / "libgyoto_stdplug_la-KerrBL.o"
    if not kerr_object.exists():
        raise RuntimeError(f"Gyoto KerrBL object missing: {kerr_object}")
    command = [
        args.clangxx,
        "-std=c++17",
        "-O2",
        "-DGYOTO_NO_DEPRECATED",
        "-D_THREAD_SAFE",
        "-pthread",
        f"-I{args.gyoto_root / 'include'}",
        f"-I{args.gyoto_build / 'include'}",
        f"-I{args.eigen_root}",
        f"-I{args.boost_root}",
        f"-I{args.xerces_prefix / 'include'}",
        str(source),
        str(kerr_object),
        str(core),
        f"-L{args.xerces_prefix / 'lib'}",
        "-lxerces-c",
        f"-Wl,-rpath,{args.gyoto_prefix / 'lib'}",
        f"-Wl,-rpath,{args.xerces_prefix / 'lib'}",
        "-ldl",
        "-o",
        str(binary),
    ]
    completed = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError(
            "Gyoto worldline harness compile failed\ncommand: "
            + shlex.join(command)
            + "\nstdout:\n"
            + completed.stdout[-4000:]
            + "\nstderr:\n"
            + completed.stderr[-4000:]
        )
    return binary, command, core, kerr_object, source


def make_worldline(reference: Any, case: OrbitCase) -> Any:
    return reference.make_circular_geodesic(
        case.family,
        spin=case.spin,
        r=case.radius_m,
        direction=case.direction,
    )


def serialize_run(run_id: str, case: OrbitCase, duration: float, steps: int, samples: int) -> str:
    return (
        f"{run_id} {case.spin:.17g} {case.radius_m:.17g} {case.direction:d} "
        f"{duration:.17g} {steps:d} {samples:d}"
    )


def parse_harness_output(output: str) -> dict[str, list[dict[str, Any]]]:
    parsed: dict[str, list[dict[str, Any]]] = {}
    for line_number, line in enumerate(output.splitlines(), 1):
        tokens = line.split()
        if not tokens:
            continue
        if len(tokens) != 25:
            raise RuntimeError(
                f"Gyoto worldline harness line {line_number}: expected 25 tokens, got {len(tokens)}"
            )
        run_id = tokens[0]
        values = [float(value) for value in tokens[1:]]
        row = {
            "spin": values[0],
            "radiusM": values[1],
            "direction": int(values[2]),
            "durationM": values[3],
            "steps": int(values[4]),
            "sampleCount": int(values[5]),
            "sampleIndex": int(values[6]),
            "properTimeM": values[7],
            "x": values[8:12],
            "u": values[12:16],
            "radialTransported": values[16:20],
            "polarTransported": values[20:24],
        }
        parsed.setdefault(run_id, []).append(row)
    for run_id, rows in parsed.items():
        rows.sort(key=lambda value: value["sampleIndex"])
        expected = int(rows[0]["sampleCount"])
        if len(rows) != expected or [row["sampleIndex"] for row in rows] != list(range(expected)):
            raise RuntimeError(f"{run_id}: incomplete or non-contiguous sample rows")
    return parsed


def determinant4(matrix: Sequence[Sequence[float]]) -> float:
    work = [list(row) for row in matrix]
    result = 1.0
    sign = 1.0
    for column in range(4):
        pivot = max(range(column, 4), key=lambda row: abs(work[row][column]))
        if abs(work[pivot][column]) <= 1.0e-300:
            return 0.0
        if pivot != column:
            work[pivot], work[column] = work[column], work[pivot]
            sign = -sign
        value = work[column][column]
        result *= value
        for row in range(column + 1, 4):
            factor = work[row][column] / value
            for index in range(column + 1, 4):
                work[row][index] -= factor * work[column][index]
    return sign * result


def levi_civita(indices: Sequence[int]) -> int:
    if len(set(indices)) != 4:
        return 0
    inversions = sum(indices[i] > indices[j] for i in range(4) for j in range(i + 1, 4))
    return -1 if inversions % 2 else 1


def covariant(metric: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    return [sum(metric[mu][nu] * vector[nu] for nu in range(4)) for mu in range(4)]


def dot(metric: Sequence[Sequence[float]], left: Sequence[float], right: Sequence[float]) -> float:
    return sum(left[mu] * metric[mu][nu] * right[nu] for mu in range(4) for nu in range(4))


def hodge_third_axis(
    metric: Sequence[Sequence[float]],
    u: Sequence[float],
    first: Sequence[float],
    second: Sequence[float],
) -> list[float]:
    determinant = determinant4(metric)
    if determinant >= 0.0:
        raise RuntimeError(f"metric determinant is not negative: {determinant}")
    ucov = covariant(metric, u)
    first_cov = covariant(metric, first)
    second_cov = covariant(metric, second)
    scale = 1.0 / math.sqrt(-determinant)
    result = []
    for mu in range(4):
        value = 0.0
        for nu, rho, sigma in permutations([index for index in range(4) if index != mu], 3):
            value += levi_civita((mu, nu, rho, sigma)) * ucov[nu] * first_cov[rho] * second_cov[sigma]
        result.append(scale * value)
    return result


def mat_vec(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> tuple[float, float, float, float]:
    return tuple(sum(matrix[mu][nu] * vector[nu] for nu in range(4)) for mu in range(4))  # type: ignore[return-value]


def vector_add(
    left: Sequence[float], right: Sequence[float], scale: float
) -> tuple[float, float, float, float]:
    return tuple(left[mu] + scale * right[mu] for mu in range(4))  # type: ignore[return-value]


def oracle_transport_samples(reference: Any, worldline: Any, steps: int) -> list[list[list[float]]]:
    if steps % (SAMPLE_COUNT - 1):
        raise ValueError("oracle steps must divide the common sample grid")
    state = worldline.state(0.0)
    connection = state.connection
    u = state.u
    operator = tuple(
        tuple(
            -sum(connection[mu][alpha][beta] * u[alpha] for alpha in range(4))
            for beta in range(4)
        )
        for mu in range(4)
    )
    axes: list[tuple[float, float, float, float]] = [
        tuple(worldline.initial_triad[0]),
        tuple(worldline.initial_triad[1]),
        tuple(worldline.initial_triad[2]),
    ]
    duration = worldline.interval[1]
    h = duration / steps
    stride = steps // (SAMPLE_COUNT - 1)
    samples: list[list[list[float]]] = [[list(axis) for axis in axes]]
    for step in range(steps):
        updated = []
        for axis in axes:
            k1 = mat_vec(operator, axis)
            k2 = mat_vec(operator, vector_add(axis, k1, 0.5 * h))
            k3 = mat_vec(operator, vector_add(axis, k2, 0.5 * h))
            k4 = mat_vec(operator, vector_add(axis, k3, h))
            updated.append(
                tuple(
                    axis[mu] + h * (k1[mu] + 2.0 * k2[mu] + 2.0 * k3[mu] + k4[mu]) / 6.0
                    for mu in range(4)
                )
            )
        axes = updated
        if (step + 1) % stride == 0:
            samples.append([list(axis) for axis in axes])
    if len(samples) != SAMPLE_COUNT:
        raise RuntimeError("oracle transport common-grid sample count mismatch")
    return samples


def scaled_error(actual: Sequence[float], expected: Sequence[float]) -> float:
    return max(
        abs(actual[index] - expected[index]) / max(1.0, abs(expected[index]))
        for index in range(len(actual))
    )


def wrapped_angle_error(actual: float, expected: float) -> float:
    return abs(math.atan2(math.sin(actual - expected), math.cos(actual - expected)))


def trajectory_component_delta(
    left: dict[str, Any], right: dict[str, Any], key: str, component: int
) -> float:
    if key == "x" and component == 3:
        return wrapped_angle_error(left[key][component], right[key][component])
    return abs(left[key][component] - right[key][component])


def flatten(vectors: Iterable[Sequence[float]]) -> list[float]:
    return [value for vector in vectors for value in vector]


def compare_main_case(reference: Any, case: OrbitCase, runs: list[list[dict[str, Any]]]) -> dict[str, Any]:
    worldline = make_worldline(reference, case)
    duration = worldline.interval[1]
    oracle_levels = [oracle_transport_samples(reference, worldline, steps) for steps in ORACLE_STEPS]
    oracle_refinement = max(
        abs(oracle_levels[0][sample][axis][mu] - oracle_levels[1][sample][axis][mu])
        for sample in range(SAMPLE_COUNT)
        for axis in range(3)
        for mu in range(4)
    )
    oracle_axes = oracle_levels[-1]
    level_reports: list[dict[str, Any]] = []
    for rows in runs:
        maxima = {
            "properTimeGridAbsM": 0.0,
            "positionScaledAbs": 0.0,
            "phiWrappedAbsRad": 0.0,
            "fourVelocityScaledAbs": 0.0,
            "attitudeScaledAbs": 0.0,
            "timelikeNormalizationAbs": 0.0,
            "transportGramAbs": 0.0,
        }
        for sample, row in enumerate(rows):
            tau = duration * sample / (SAMPLE_COUNT - 1)
            exact = worldline.state(tau)
            maxima["properTimeGridAbsM"] = max(
                maxima["properTimeGridAbsM"], abs(row["properTimeM"] - tau)
            )
            maxima["positionScaledAbs"] = max(
                maxima["positionScaledAbs"],
                scaled_error(row["x"][:3], exact.x[:3]),
            )
            maxima["phiWrappedAbsRad"] = max(
                maxima["phiWrappedAbsRad"], wrapped_angle_error(row["x"][3], exact.x[3])
            )
            maxima["fourVelocityScaledAbs"] = max(
                maxima["fourVelocityScaledAbs"], scaled_error(row["u"], exact.u)
            )
            external_axes = [row["radialTransported"], row["polarTransported"]]
            third = hodge_third_axis(exact.metric, row["u"], *external_axes)
            maxima["attitudeScaledAbs"] = max(
                maxima["attitudeScaledAbs"],
                scaled_error(flatten([*external_axes, third]), flatten(oracle_axes[sample])),
            )
            tetrad = [row["u"], *external_axes, third]
            maxima["timelikeNormalizationAbs"] = max(
                maxima["timelikeNormalizationAbs"], abs(dot(exact.metric, row["u"], row["u"]) + 1.0)
            )
            for i in range(4):
                for j in range(4):
                    target = -1.0 if i == j == 0 else (1.0 if i == j else 0.0)
                    maxima["transportGramAbs"] = max(
                        maxima["transportGramAbs"],
                        abs(dot(exact.metric, tetrad[i], tetrad[j]) - target),
                    )
        level_reports.append(
            {
                "steps": rows[0]["steps"],
                "stepProperTimeM": duration / rows[0]["steps"],
                "sampleCount": len(rows),
                "maxima": maxima,
            }
        )

    finest = level_reports[-1]["maxima"]
    error_envelope = [
        max(level["maxima"]["positionScaledAbs"], level["maxima"]["fourVelocityScaledAbs"], level["maxima"]["attitudeScaledAbs"])
        for level in level_reports
    ]
    coarse_delta = max(
        trajectory_component_delta(runs[0][sample], runs[1][sample], key, mu)
        for sample in range(SAMPLE_COUNT)
        for key in ("x", "u", "radialTransported", "polarTransported")
        for mu in range(4)
    )
    fine_delta = max(
        trajectory_component_delta(runs[1][sample], runs[2][sample], key, mu)
        for sample in range(SAMPLE_COUNT)
        for key in ("x", "u", "radialTransported", "polarTransported")
        for mu in range(4)
    )
    plateau = max(error_envelope) <= TOLERANCES["refinement_roundoff_plateau"]
    refines_or_plateaus = plateau or fine_delta <= coarse_delta * 0.9
    observed_ratio = coarse_delta / max(fine_delta, 1.0e-300)
    observed_order = math.log2(observed_ratio) if observed_ratio > 0.0 else math.inf

    de_sitter: dict[str, Any] | None = None
    if case.family == "schwarzschild":
        final = runs[-1][-1]
        exact_final = worldline.state(duration)
        radial = final["radialTransported"]
        natural_radial = worldline.initial_triad[0]
        natural_tangent = worldline.initial_triad[2]
        measured = math.atan2(
            dot(exact_final.metric, radial, natural_tangent),
            dot(exact_final.metric, radial, natural_radial),
        )
        expected = case.direction * 2.0 * math.pi * (1.0 - math.sqrt(1.0 - 3.0 / case.radius_m))
        de_sitter = {
            "measuredCoordinateLockedMinusParallelAngleRad": measured,
            "analyticAngleRad": expected,
            "wrappedAbsErrorRad": wrapped_angle_error(measured, expected),
            "formula": "s*2*pi*(1-sqrt(1-3M/r))",
        }

    gates = {
        "proper_time_grid": finest["properTimeGridAbsM"] <= TOLERANCES["proper_time_grid_abs_M"],
        "position": finest["positionScaledAbs"] <= TOLERANCES["position_scaled_abs"],
        "wrapped_phi": finest["phiWrappedAbsRad"] <= TOLERANCES["phi_wrapped_abs_rad"],
        "four_velocity": finest["fourVelocityScaledAbs"] <= TOLERANCES["four_velocity_scaled_abs"],
        "parallel_transport": finest["attitudeScaledAbs"] <= TOLERANCES["attitude_scaled_abs"],
        "timelike_normalization": finest["timelikeNormalizationAbs"] <= TOLERANCES["timelike_normalization_abs"],
        "transport_gram": finest["transportGramAbs"] <= TOLERANCES["transport_gram_abs"],
        "oracle_transport_refinement": oracle_refinement <= TOLERANCES["oracle_transport_refinement_abs"],
        "gyoto_refines_or_is_below_roundoff_plateau": refines_or_plateaus,
    }
    if de_sitter is not None:
        gates["analytic_schwarzschild_de_sitter_angle"] = (
            de_sitter["wrappedAbsErrorRad"] <= TOLERANCES["schwarzschild_de_sitter_angle_abs_rad"]
        )
    return {
        "name": case.name,
        "metricFamily": case.family,
        "spin": case.spin,
        "radiusM": case.radius_m,
        "directionSignPhi": case.direction,
        "stability": worldline.metadata["stability"],
        "iscoM": worldline.metadata["iscoM"],
        "properPeriodM": duration,
        "coordinateOmegaMInverse": worldline.metadata["omega"],
        "initialFourVelocity": list(worldline.state(0.0).u),
        "commonProperTimeGridM": [duration * i / (SAMPLE_COUNT - 1) for i in range(SAMPLE_COUNT)],
        "gyotoRefinement": {
            "steps": list(GYOTO_STEPS),
            "coarseToMediumMaxComponentDelta": coarse_delta,
            "mediumToFineMaxComponentDelta": fine_delta,
            "observedComponentRefinementRatio": observed_ratio,
            "observedComponentRefinementOrder": observed_order,
            "errorEnvelopeByLevel": error_envelope,
            "roundoffPlateauAcceptedBelow": TOLERANCES["refinement_roundoff_plateau"],
        },
        "oracleTransportRefinement": {
            "steps": list(ORACLE_STEPS),
            "coarseToFineMaxComponentDelta": oracle_refinement,
            "estimatedFineTruncationAbsAssumingRK4Order4": oracle_refinement / 15.0,
        },
        "levels": level_reports,
        "schwarzschildDeSitter": de_sitter,
        "gates": gates,
        "passed": all(gates.values()),
    }


def load_production_events(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    report = json.loads(path.read_text(encoding="utf-8"))
    if report.get("schema") != "observerWorldlineMetalReadbackV1":
        raise ValueError(f"{path}: unsupported production readback schema")
    events = report.get("events")
    if not isinstance(events, list) or not events:
        raise ValueError(f"{path}: no production worldline events")
    for index, event in enumerate(events):
        required = ("timing", "eventBL", "velocityBL", "rightBL", "upBL", "backBL")
        if any(key not in event for key in required):
            raise ValueError(f"{path}: event {index} misses required fields")
        values = flatten(event[key] for key in required)
        if not all(math.isfinite(float(value)) for value in values):
            raise ValueError(f"{path}: event {index} contains non-finite values")
        if abs(float(event["eventBL"][1]) - 24.0) > 1.0e-4:
            raise ValueError(f"{path}: event {index} is not the declared r=24M fixture")
    return report, events


def compare_production(
    reference: Any,
    path: Path,
    events: list[dict[str, Any]],
    parsed: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    case = CASES[0]
    worldline = make_worldline(reference, case)
    maxima = {
        "positionAbs": 0.0,
        "velocityAbs": 0.0,
        "attitudeAbs": 0.0,
        "gyotoMediumToFineMaxComponentDelta": 0.0,
    }
    rows: list[dict[str, Any]] = []
    for event_index, event in enumerate(events):
        levels = [parsed[f"prod_e{event_index:03d}_l{level}"][-1] for level in range(len(PRODUCTION_STEPS))]
        finest = levels[-1]
        exact = worldline.state(float(event["timing"][0]))
        third = hodge_third_axis(
            exact.metric,
            finest["u"],
            finest["radialTransported"],
            finest["polarTransported"],
        )
        mapped = {
            "rightBL": third,
            "upBL": [-value for value in finest["polarTransported"]],
            "backBL": finest["radialTransported"],
        }
        position_error = max(
            abs(float(event["eventBL"][mu]) - finest["x"][mu])
            if mu != 3
            else wrapped_angle_error(float(event["eventBL"][mu]), finest["x"][mu])
            for mu in range(4)
        )
        velocity_error = max(
            abs(float(event["velocityBL"][mu]) - finest["u"][mu]) for mu in range(4)
        )
        attitude_error = max(
            abs(float(event[key][mu]) - mapped[key][mu])
            for key in ("rightBL", "upBL", "backBL")
            for mu in range(4)
        )
        refinement = max(
            trajectory_component_delta(levels[-2], levels[-1], key, mu)
            for key in ("x", "u", "radialTransported", "polarTransported")
            for mu in range(4)
        )
        maxima["positionAbs"] = max(maxima["positionAbs"], position_error)
        maxima["velocityAbs"] = max(maxima["velocityAbs"], velocity_error)
        maxima["attitudeAbs"] = max(maxima["attitudeAbs"], attitude_error)
        maxima["gyotoMediumToFineMaxComponentDelta"] = max(
            maxima["gyotoMediumToFineMaxComponentDelta"], refinement
        )
        rows.append(
            {
                "eventIndex": event_index,
                "properTimeM": float(event["timing"][0]),
                "positionAbs": position_error,
                "velocityAbs": velocity_error,
                "attitudeAbs": attitude_error,
            }
        )
    gates = {
        "production_position_matches_gyoto": maxima["positionAbs"] <= TOLERANCES["production_float_position_abs"],
        "production_velocity_matches_gyoto": maxima["velocityAbs"] <= TOLERANCES["production_float_velocity_abs"],
        "production_attitude_matches_gyoto": maxima["attitudeAbs"] <= TOLERANCES["production_float_attitude_abs"],
        "gyoto_event_refinement_below_attitude_tolerance": maxima["gyotoMediumToFineMaxComponentDelta"] <= TOLERANCES["production_float_attitude_abs"],
    }
    return {
        "readback": str(path.resolve()),
        "readbackSha256": sha256_file(path),
        "schema": "observerWorldlineMetalReadbackV1",
        "case": "Schwarzschild circular prograde r=24M",
        "eventCount": len(events),
        "properTimeGridSource": "event[i].timing[0] in Delta-tau/M",
        "gyotoStepsPerEvent": list(PRODUCTION_STEPS),
        "basisMapping": {
            "productionBack": "Gyoto transported radial",
            "productionUp": "minus Gyoto transported polar",
            "productionRight": "metric-volume-form reconstruction from u, radial, polar",
        },
        "maxima": maxima,
        "gates": gates,
        "passed": all(gates.values()),
        "events": rows,
    }


def write_markdown(report: dict[str, Any], path: Path) -> None:
    status = "PASS-SCOPED" if report["passed"] else "FAIL"
    lines = [
        "# OBS-1 Gyoto timelike-worldline benchmark",
        "",
        f"Status: **{status}**",
        "",
        f"Pinned Gyoto commit: `{report['manifest']['gyoto']['commit']}`",
        "",
        "The public Gyoto `Worldline` API integrated proper-time circular timelike geodesics and two parallel-transported camera axes. The third axis was reconstructed from the metric volume form. This closes one external transported-worldline family only; scientific OBS-1 promotion remains false.",
        "",
        "| case | finest x | finest u | finest attitude | pass |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for case in report["cases"]:
        maxima = case["levels"][-1]["maxima"]
        lines.append(
            f"| {case['name']} | {maxima['positionScaledAbs']:.3e} | "
            f"{maxima['fourVelocityScaledAbs']:.3e} | {maxima['attitudeScaledAbs']:.3e} | "
            f"{'PASS' if case['passed'] else 'FAIL'} |"
        )
    production = report.get("productionComparison")
    if production:
        lines.extend(
            [
                "",
                f"Optional production comparison: {'PASS' if production['passed'] else 'FAIL'} over {production['eventCount']} identical proper-time events; maximum x/u/attitude errors are {production['maxima']['positionAbs']:.3e}/{production['maxima']['velocityAbs']:.3e}/{production['maxima']['attitudeAbs']:.3e}.",
            ]
        )
    lines.extend(
        [
            "",
            "Not covered: accelerated Fermi--Walker motion, horizon-regular free fall, slow light, a second independent external worldline family, or full renderer/image equality.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    base = load_module(EVENT_BENCHMARK, "observer_gyoto_event_benchmark")
    reference = load_module(WORLDLINE_REFERENCE, "observer_worldline_reference_for_gyoto")

    binary, compile_command, core, kerr_object, source = compile_harness(args, base)
    input_lines: list[str] = []
    run_map: dict[str, tuple[OrbitCase, int]] = {}
    for case in CASES:
        worldline = make_worldline(reference, case)
        duration = float(worldline.interval[1])
        for level, steps in enumerate(GYOTO_STEPS):
            run_id = f"main_{case.name}_l{level}"
            input_lines.append(serialize_run(run_id, case, duration, steps, SAMPLE_COUNT))
            run_map[run_id] = (case, level)

    production_report: dict[str, Any] | None = None
    production_events: list[dict[str, Any]] = []
    if args.production_readback is not None:
        production_report, production_events = load_production_events(args.production_readback)
        for event_index, event in enumerate(production_events):
            duration = float(event["timing"][0])
            if duration <= 0.0:
                raise ValueError("production comparison requires strictly positive proper-time events")
            for level, steps in enumerate(PRODUCTION_STEPS):
                run_id = f"prod_e{event_index:03d}_l{level}"
                input_lines.append(serialize_run(run_id, CASES[0], duration, steps, 2))

    corpus_text = "\n".join(input_lines) + "\n"
    corpus_path = args.out_dir / "observer_worldline_corpus.txt"
    corpus_path.write_text(corpus_text, encoding="utf-8")
    completed = subprocess.run(
        [str(binary)], cwd=ROOT, input=corpus_text, text=True, capture_output=True, check=False
    )
    (args.out_dir / "gyoto_worldline_harness_stdout.txt").write_text(completed.stdout, encoding="utf-8")
    (args.out_dir / "gyoto_worldline_harness_stderr.txt").write_text(completed.stderr, encoding="utf-8")
    if completed.returncode != 0:
        raise RuntimeError(
            f"Gyoto worldline harness returned {completed.returncode}\n"
            f"stdout tail:\n{completed.stdout[-4000:]}\n"
            f"stderr tail:\n{completed.stderr[-4000:]}"
        )
    parsed = parse_harness_output(completed.stdout)

    cases = []
    for case in CASES:
        levels = [parsed[f"main_{case.name}_l{level}"] for level in range(len(GYOTO_STEPS))]
        cases.append(compare_main_case(reference, case, levels))

    production_comparison = None
    if args.production_readback is not None:
        production_comparison = compare_production(
            reference, args.production_readback, production_events, parsed
        )

    manifest = base.reproducibility_manifest(
        args, binary, compile_command, core, kerr_object, corpus_path
    )
    manifest["project"].update(
        {
            "trajectoryBenchmarkScript": str(Path(__file__).resolve()),
            "trajectoryBenchmarkScriptSha256": sha256_file(Path(__file__).resolve()),
            "eventBenchmarkReuseScript": str(EVENT_BENCHMARK),
            "eventBenchmarkReuseScriptSha256": sha256_file(EVENT_BENCHMARK),
            "worldlineReferenceScript": str(WORLDLINE_REFERENCE),
            "worldlineReferenceScriptSha256": sha256_file(WORLDLINE_REFERENCE),
        }
    )
    manifest["harness"].update(
        {
            "source": str(source),
            "sourceSha256": sha256_file(source),
            "integrator": "runge_kutta_fehlberg78 fixed-step 4D proper-time",
            "adaptive": False,
            "checkBasis": False,
            "normTolerance": 1.0e-12,
            "parallelTransport": True,
            "publicApiCalls": [
                "Metric::KerrBL::circularVelocity",
                "Worldline::setInitialCondition",
                "Worldline::xFill(tlim, proper=true)",
                "Worldline::get_tau",
                "Worldline::getCoord(size_t,state_t&)",
                "Worldline::parallelTransport",
            ],
        }
    )
    if args.production_readback is not None:
        manifest["project"]["productionReadback"] = str(args.production_readback.resolve())
        manifest["project"]["productionReadbackSha256"] = sha256_file(args.production_readback)

    passed = all(case["passed"] for case in cases) and (
        production_comparison is None or production_comparison["passed"]
    )
    report = {
        "schema": "gargantua.observer-worldline-gyoto-benchmark.v1",
        "generatedUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PASS-SCOPED" if passed else "FAIL",
        "claimBoundary": {
            "externalGyotoCodeExecuted": True,
            "gyotoPublicWorldlineApiExecuted": True,
            "gyotoTrackedSourceModified": False,
            "gyotoLibraryOnlyBuild": True,
            "gyotoCliExecuted": False,
            "compilerQualification": "Apple Clang library-only build; pinned Gyoto INSTALL.Gyoto.md discourages Clang/LLVM",
            "timelikeTrajectoriesIntegrated": True,
            "properTimeGridCompared": True,
            "worldlineInterpolationUsed": False,
            "parallelTransportCompared": True,
            "directGyotoTransportedAxes": 2,
            "thirdAxisReconstructedWithMetricVolumeForm": True,
            "productionSwiftMetalReadbackCompared": production_comparison is not None,
            "externalTransportedWorldlineFamiliesCompared": 1,
            "externalTransportedWorldlineFamiliesTarget": 2,
            "acceleratedFermiWalkerCompared": False,
            "horizonRegularFreefallCompared": False,
            "slowLightCompared": False,
            "scientificPromotionPassed": False,
            "allowedClaim": "scoped agreement with pinned Gyoto for stable circular Schwarzschild/signed-Kerr timelike x^mu,u^mu and parallel-transported camera attitude on a common proper-time grid",
            "forbiddenClaim": "broad OBS-1 promotion, arbitrary moving-camera equality, accelerated Fermi-Walker equality, horizon crossing, slow-light equality, or two-external-family agreement",
        },
        "conventions": {
            "units": "G=c=M=1; proper time reported as Delta-tau/M",
            "signature": "(-,+,+,+)",
            "coordinates": ["t/M", "r/M", "theta", "phi"],
            "chart": "Kerr Boyer-Lindquist; Schwarzschild is exact a=0",
            "orbitDirection": "+1/-1 is the sign of dphi/dt in the shared BL chart",
            "phiComparison": "wrapped with atan2(sin Delta-phi, cos Delta-phi)",
            "initialTriad": ["radial", "polar", "positive-coordinate-azimuth tangent"],
            "gyotoTransportedAxes": ["radial", "polar"],
            "thirdAxis": "contravariant metric-volume-form Hodge dual of u, radial, polar",
            "productionBasisMapping": ["right=tangent", "up=-polar", "back=radial"],
        },
        "refinement": {
            "gyotoFixedStepsPerProperOrbit": list(GYOTO_STEPS),
            "gyotoIntegrator": "runge_kutta_fehlberg78",
            "gyotoAdaptive": False,
            "gyotoHiddenReorthonormalization": False,
            "commonSamplesPerOrbit": SAMPLE_COUNT,
            "independentOracleRK4StepsPerOrbit": list(ORACLE_STEPS),
        },
        "tolerances": TOLERANCES,
        "cases": cases,
        "productionComparison": production_comparison,
        "passed": passed,
        "manifest": manifest,
    }
    report_path = args.out_dir / "observer_worldline_gyoto_benchmark.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path = args.out_dir / "OBS1_GYOTO_WORLDLINE_REPORT.md"
    write_markdown(report, markdown_path)

    if not args.quiet:
        print(f"[{'PASS-SCOPED' if passed else 'FAIL'}] Gyoto timelike worldline benchmark: {report_path}")
        for case in cases:
            maxima = case["levels"][-1]["maxima"]
            print(
                f"  {case['name']}: x={maxima['positionScaledAbs']:.3e} "
                f"u={maxima['fourVelocityScaledAbs']:.3e} "
                f"attitude={maxima['attitudeScaledAbs']:.3e}"
            )
        if production_comparison is not None:
            maxima = production_comparison["maxima"]
            print(
                f"  production {production_comparison['eventCount']} events: "
                f"x={maxima['positionAbs']:.3e} u={maxima['velocityAbs']:.3e} "
                f"attitude={maxima['attitudeAbs']:.3e}"
            )
        print("  scope: 1/2 external transported-worldline families; scientific OBS-1 promotion remains false")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
