#!/usr/bin/env python3
"""Diagnose the two retained GEO-0 Gyoto null-residual failures.

This is a conditioning diagnostic, not a replacement promotion gate.  It
re-executes pinned Gyoto's compiled public KerrBL API at the two failing polar
angles and at the frozen radial offsets ``r-r_+ = 0.5, 0.25, 0.125 M``.  For
each returned binary64 metric/tetrad/ray state it records:

* every nonzero Boyer--Lindquist coordinate contraction term;
* cancellation condition number and a conservative IEEE-754 summation bound;
* Gyoto's raw ``ScalarProd`` and native-C++ ``long double`` recontraction;
* a software-extended Decimal recontraction of the exact returned doubles;
* tetrad Gram and tetrad-frame null residuals.

On Apple arm64, ``long double`` has the same 53-bit mantissa as ``double``;
that fact is recorded rather than pretending it is an independent extended
precision result.  The Decimal result supplies the actual extended-precision
recontraction.  The original ``|k.k|/E^2 <= 1e-12`` status is copied unchanged
and this diagnostic can never turn a failed row into a pass.
"""

from __future__ import annotations

import argparse
import datetime as dt
import decimal
import hashlib
import importlib.util
import json
import math
import platform
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence


ROOT = Path(__file__).resolve().parents[1]
BASE_SCRIPT = ROOT / "scripts" / "benchmark_external_metric_tetrad.py"
DEFAULT_OUT = Path("/private/tmp/bh_geo0_external_metric_tetrad_conditioning")
DEFAULT_BASE_REPORT = Path(
    "/private/tmp/bh_geo0_external_metric_tetrad_final/geo0_external_metric_tetrad_metrics.json"
)
OFFSETS_M = (0.5, 0.25, 0.125)
FAILURE_THETAS = (0.3, math.pi - 0.3)
SPIN = 0.998
RAY_DIRECTION = (0.04993512647599832, 0.009987025295199663, -0.9987025295199663)
RAW_NULL_CAP = 1.0e-12
DECIMAL_PRECISION = 100
IEEE_DOUBLE_EPSILON = 2.0**-52
CONTRACTION_ROUNDING_OPERATIONS = 16


HARNESS = r'''
#include <GyotoKerrBL.h>
#include <cfloat>
#include <cmath>
#include <iomanip>
#include <iostream>

static void mapped_tetrad(Gyoto::Metric::KerrBL &metric, const double pos[4],
                          double u[4], double e[4][4]) {
  double s1[4],s2[4],s3[4]; metric.observerTetrad(pos,u,s1,s2,s3);
  for (int mu=0;mu<4;mu++) {
    e[0][mu]=u[mu]; e[1][mu]=-s3[mu];
    e[2][mu]=-s2[mu]; e[3][mu]=-s1[mu];
  }
}

int main() {
  std::ios::sync_with_stdio(false); std::cin.tie(nullptr);
  std::cout<<std::scientific<<std::setprecision(17);
  int index; double a,r,offset,theta,nr,nth,nphi;
  while (std::cin>>index>>a>>r>>offset>>theta>>nr>>nth>>nphi) {
    Gyoto::Metric::KerrBL metric; metric.spin(a);
    theta=std::acos(std::cos(theta));
    double pos[4]={0,r,theta,0},g[4][4],u[4],e[4][4],k[4],kc[4]={0};
    metric.gmunu(g,pos); metric.zamoVelocity(pos,u); mapped_tetrad(metric,pos,u,e);
    for (int mu=0;mu<4;mu++)
      k[mu]=e[0][mu]+nr*e[1][mu]+nth*e[2][mu]+nphi*e[3][mu];
    for (int mu=0;mu<4;mu++) for (int nu=0;nu<4;nu++) kc[mu]+=g[mu][nu]*k[nu];
    long double ld=0.0L;
    for (int mu=0;mu<4;mu++) for (int nu=0;nu<4;nu++)
      ld+=(long double)g[mu][nu]*(long double)k[mu]*(long double)k[nu];
    double E=-kc[0],L=kc[3];
    std::cout<<"R "<<index<<' '<<a<<' '<<r<<' '<<offset<<' '<<theta
             <<' '<<nr<<' '<<nth<<' '<<nphi;
    for (auto &row:g) for(double value:row) std::cout<<' '<<value;
    for(double value:u) std::cout<<' '<<value;
    for (auto &row:e) for(double value:row) std::cout<<' '<<value;
    for(double value:k) std::cout<<' '<<value;
    std::cout<<' '<<metric.ScalarProd(pos,k,k)<<' '<<E<<' '<<L
             <<' '<<std::setprecision(21)<<ld<<' '<<LDBL_MANT_DIG<<' '<<sizeof(long double)<<'\n';
    std::cout<<std::setprecision(17);
  }
  return 0;
}
'''


def load_base() -> Any:
    spec = importlib.util.spec_from_file_location("geo0_external_base", BASE_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {BASE_SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def parse_args() -> argparse.Namespace:
    base = load_base()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--base-report", type=Path, default=DEFAULT_BASE_REPORT)
    parser.add_argument("--gyoto-root", type=Path, default=base.DEFAULT_GYOTO_ROOT)
    parser.add_argument("--gyoto-build", type=Path, default=base.DEFAULT_GYOTO_BUILD)
    parser.add_argument("--gyoto-prefix", type=Path, default=base.DEFAULT_GYOTO_PREFIX)
    parser.add_argument("--xerces-prefix", type=Path, default=base.DEFAULT_XERCES_PREFIX)
    parser.add_argument("--eigen-root", type=Path, default=base.DEFAULT_EIGEN_ROOT)
    parser.add_argument("--boost-root", type=Path, default=base.DEFAULT_BOOST_ROOT)
    parser.add_argument("--clangxx", default="/usr/bin/clang++")
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def run(
    command: Sequence[str], *, cwd: Path | None = None,
    input_text: str | None = None, check: bool = True,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        list(command), cwd=str(cwd or ROOT), input=input_text,
        text=True, capture_output=True, check=False,
    )
    if check and completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {shlex.join(command)}\n"
            f"stdout:\n{completed.stdout[-4000:]}\nstderr:\n{completed.stderr[-4000:]}"
        )
    return completed


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def d(value: float) -> decimal.Decimal:
    return decimal.Decimal.from_float(value)


def matrix4(values: Sequence[float]) -> list[list[float]]:
    return [list(values[index:index + 4]) for index in range(0, 16, 4)]


def take(values: Sequence[float], cursor: int, count: int) -> tuple[list[float], int]:
    return list(values[cursor:cursor + count]), cursor + count


def parse_output(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), 1):
        tokens = line.split()
        if not tokens:
            continue
        if tokens[0] != "R":
            raise RuntimeError(f"line {line_number}: unexpected prefix")
        index = int(tokens[1])
        values = [float(value) for value in tokens[2:]]
        if len(values) != 53:
            raise RuntimeError(f"line {line_number}: expected 53 values, got {len(values)}")
        cursor = 0
        prefix, cursor = take(values, cursor, 7)
        metric, cursor = take(values, cursor, 16)
        u, cursor = take(values, cursor, 4)
        tetrad, cursor = take(values, cursor, 16)
        k, cursor = take(values, cursor, 4)
        tail, cursor = take(values, cursor, 6)
        rows.append({
            "index": index, "spin": prefix[0], "rM": prefix[1],
            "offsetM": prefix[2], "thetaRad": prefix[3],
            "direction": prefix[4:7], "metric": matrix4(metric), "u": u,
            "tetrad": matrix4(tetrad), "k": k, "gyotoScalarProd": tail[0],
            "energy": tail[1], "angularMomentum": tail[2],
            "nativeLongDoubleScalarProd": tail[3],
            "nativeLongDoubleMantissaBits": int(tail[4]),
            "nativeLongDoubleSizeBytes": int(tail[5]),
        })
    rows.sort(key=lambda row: row["index"])
    if [row["index"] for row in rows] != list(range(len(rows))):
        raise RuntimeError("conditioning rows are incomplete")
    return rows


def decimal_dot(
    metric: Sequence[Sequence[float]], left: Sequence[float], right: Sequence[float]
) -> decimal.Decimal:
    return sum(
        (d(left[mu]) * d(metric[mu][nu]) * d(right[nu])
         for mu in range(4) for nu in range(4)),
        decimal.Decimal(0),
    )


def decimal_coordinate_terms(row: dict[str, Any]) -> dict[str, decimal.Decimal]:
    g, k = row["metric"], row["k"]
    return {
        "gtt_kt2": d(g[0][0]) * d(k[0]) * d(k[0]),
        "two_gtphi_kt_kphi": decimal.Decimal(2) * d(g[0][3]) * d(k[0]) * d(k[3]),
        "grr_kr2": d(g[1][1]) * d(k[1]) * d(k[1]),
        "gtheta_kTheta2": d(g[2][2]) * d(k[2]) * d(k[2]),
        "gphi_kPhi2": d(g[3][3]) * d(k[3]) * d(k[3]),
    }


def double_naive_coordinate_sum(row: dict[str, Any]) -> float:
    g, k = row["metric"], row["k"]
    result = 0.0
    for mu in range(4):
        for nu in range(4):
            result += g[mu][nu] * k[mu] * k[nu]
    return result


def analyze_row(row: dict[str, Any]) -> dict[str, Any]:
    terms = decimal_coordinate_terms(row)
    exact_coordinate = sum(terms.values(), decimal.Decimal(0))
    term_abs_sum = sum((abs(value) for value in terms.values()), decimal.Decimal(0))
    condition = term_abs_sum / abs(exact_coordinate) if exact_coordinate else decimal.Decimal("Infinity")
    energy2 = d(row["energy"]) ** 2
    gamma = (
        decimal.Decimal(CONTRACTION_ROUNDING_OPERATIONS) * d(IEEE_DOUBLE_EPSILON)
        / (decimal.Decimal(1) - decimal.Decimal(CONTRACTION_ROUNDING_OPERATIONS) * d(IEEE_DOUBLE_EPSILON))
    )
    roundoff_bound = gamma * term_abs_sum

    gram: list[list[decimal.Decimal]] = []
    gram_error = decimal.Decimal(0)
    for a in range(4):
        gram_row: list[decimal.Decimal] = []
        for b in range(4):
            value = decimal_dot(row["metric"], row["tetrad"][a], row["tetrad"][b])
            expected = decimal.Decimal(-1 if a == b == 0 else (1 if a == b else 0))
            gram_error = max(gram_error, abs(value - expected))
            gram_row.append(value)
        gram.append(gram_row)
    coefficients = [1.0, *row["direction"]]
    tetrad_null = sum(
        (d(coefficients[a]) * gram[a][b] * d(coefficients[b])
         for a in range(4) for b in range(4)),
        decimal.Decimal(0),
    )
    ideal_local_null = (
        -decimal.Decimal(1)
        + sum((d(value) * d(value) for value in row["direction"]), decimal.Decimal(0))
    )
    raw = d(row["gyotoScalarProd"])
    native_long_double = d(row["nativeLongDoubleScalarProd"])
    exact_scaled = abs(exact_coordinate) / energy2
    raw_scaled = abs(raw) / energy2
    tetrad_scaled = abs(tetrad_null) / energy2
    ideal_local_scaled = abs(ideal_local_null) / energy2
    envelope_scaled = (abs(exact_coordinate) + roundoff_bound) / energy2
    raw_condition_scaled = abs(raw) / term_abs_sum
    decimal_condition_scaled = abs(exact_coordinate) / term_abs_sum
    cancellation_only = exact_scaled <= d(RAW_NULL_CAP) and raw_scaled > d(RAW_NULL_CAP)
    returned_state_exceeds = exact_scaled > d(RAW_NULL_CAP)
    return {
        **{key: value for key, value in row.items() if key not in {"metric", "u", "tetrad", "k"}},
        "returnedState": {"metric": row["metric"], "u": row["u"], "tetrad": row["tetrad"], "k": row["k"]},
        "coordinateContraction": {
            "terms": {name: float(value) for name, value in terms.items()},
            "termAbsoluteSum": float(term_abs_sum),
            "naiveBinary64Loop": double_naive_coordinate_sum(row),
            "pythonFsumOfFiveTerms": math.fsum(float(value) for value in terms.values()),
            "gyotoScalarProd": row["gyotoScalarProd"],
            "nativeLongDoubleScalarProd": row["nativeLongDoubleScalarProd"],
            "decimalExactReturnedDoubleSum": float(exact_coordinate),
            "cancellationConditionNumber": float(condition),
            "gamma16AbsoluteRoundoffBound": float(roundoff_bound),
            "gamma16": float(gamma),
            "rawConditionScaledAbs": float(raw_condition_scaled),
            "decimalReturnedStateConditionScaledAbs": float(decimal_condition_scaled),
            "rawMinusDecimalExact": float(raw - exact_coordinate),
        },
        "tetradFrame": {
            "gram": [[float(value) for value in values] for values in gram],
            "maxGramError": float(gram_error),
            "nullFromReturnedGramAndLocalCoefficients": float(tetrad_null),
            "idealLocalNullFromReturnedDirection": float(ideal_local_null),
            "coordinateMinusTetradNull": float(exact_coordinate - tetrad_null),
        },
        "scaledByEnergySquared": {
            "rawGyoto": float(raw_scaled),
            "nativeLongDouble": float(abs(native_long_double) / energy2),
            "decimalExactReturnedState": float(exact_scaled),
            "tetradFrame": float(tetrad_scaled),
            "idealLocalDirection": float(ideal_local_scaled),
            "gamma16EnvelopeIncludingReturnedState": float(envelope_scaled),
        },
        "classification": {
            "originalRawGateCap": RAW_NULL_CAP,
            "originalRawGatePassed": raw_scaled <= d(RAW_NULL_CAP),
            "decimalReturnedStateExceedsRawCap": returned_state_exceeds,
            "rawFailureAttributableOnlyToCoordinateSummation": cancellation_only,
            "rawWithinConservativeCoordinateEnvelope": abs(raw - exact_coordinate) <= roundoff_bound,
            "rawAbsoluteWithinGamma16ZeroEnvelope": abs(raw) <= roundoff_bound,
            "rawConditionScaledWithinGamma16": raw_condition_scaled <= gamma,
            "nativeLongDoubleActuallyExtended": row["nativeLongDoubleMantissaBits"] > 53,
            "dominantAttribution": (
                "coordinate-summation-only"
                if cancellation_only
                else (
                    "returned-binary64-tetrad-and-direction-state-amplified-by-small-E"
                    if returned_state_exceeds and tetrad_scaled > d(RAW_NULL_CAP)
                    else "below-raw-cap-or-mixed-roundoff"
                )
            ),
        },
    }


def corpus_text() -> str:
    horizon = 1.0 + math.sqrt(1.0 - SPIN * SPIN)
    lines: list[str] = []
    index = 0
    for offset in OFFSETS_M:
        for theta in FAILURE_THETAS:
            lines.append(
                f"{index} {SPIN:.17g} {horizon + offset:.17g} {offset:.17g} {theta:.17g} "
                f"{RAY_DIRECTION[0]:.17g} {RAY_DIRECTION[1]:.17g} {RAY_DIRECTION[2]:.17g}"
            )
            index += 1
    return "\n".join(lines) + "\n"


def validate_base_report(path: Path) -> dict[str, Any]:
    report = json.loads(path.read_text(encoding="utf-8"))
    failed = [row for row in report["results"]["event"] if not row["passed"]]
    identities = [(row["spin"], row["r"], row["theta"], row["rayIndex"]) for row in failed]
    expected_radius = 1.0 + math.sqrt(1.0 - SPIN * SPIN) + 0.25
    expected = [(SPIN, expected_radius, FAILURE_THETAS[0], 2), (SPIN, expected_radius, FAILURE_THETAS[1], 2)]
    if len(identities) != 2 or any(
        abs(actual[0] - target[0]) > 0.0
        or abs(actual[1] - target[1]) > 1e-15
        or abs(actual[2] - target[2]) > 1e-15
        or actual[3] != target[3]
        for actual, target in zip(identities, expected)
    ):
        raise RuntimeError(f"base report no longer contains exactly the two frozen failures: {identities}")
    return {
        "path": str(path), "sha256": sha256_file(path), "schema": report.get("schema"),
        "passed": report.get("passed"), "status": report.get("status"),
        "rawCap": report["hardCaps"]["nullAbsOverEnergySquared"],
        "failedEventRows": identities,
    }


def main() -> int:
    decimal.getcontext().prec = DECIMAL_PRECISION
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    base = load_base()
    base_evidence = validate_base_report(args.base_report)
    reference = base.verify_checkout(args.gyoto_root, base.GYOTO_COMMIT, base.GYOTO_URL)

    source = args.out_dir / "gyoto_geo0_conditioning_harness.cpp"
    binary = args.out_dir / "gyoto_geo0_conditioning_harness"
    source.write_text(HARNESS, encoding="utf-8")
    core = base.find_gyoto_core(args.gyoto_build, args.gyoto_prefix)
    kerr_object = args.gyoto_build / "lib" / ".libs" / "libgyoto_stdplug_la-KerrBL.o"
    command = [
        args.clangxx, "-std=c++17", "-O3", "-fno-fast-math", "-ffp-contract=off",
        "-DGYOTO_NO_DEPRECATED", "-D_THREAD_SAFE", "-pthread",
        f"-I{args.gyoto_root / 'include'}", f"-I{args.gyoto_build / 'include'}",
        f"-I{args.eigen_root}", f"-I{args.boost_root}", f"-I{args.xerces_prefix / 'include'}",
        str(source), str(kerr_object), str(core), f"-L{args.xerces_prefix / 'lib'}", "-lxerces-c",
        f"-Wl,-rpath,{args.gyoto_prefix / 'lib'}", f"-Wl,-rpath,{args.xerces_prefix / 'lib'}",
        "-ldl", "-o", str(binary),
    ]
    run(command)
    corpus = corpus_text()
    corpus_path = args.out_dir / "geo0_conditioning_corpus.txt"
    corpus_path.write_text(corpus, encoding="utf-8")
    completed = run([str(binary)], input_text=corpus)
    raw_path = args.out_dir / "gyoto_geo0_conditioning_stdout.txt"
    raw_path.write_text(completed.stdout, encoding="utf-8")
    rows = [analyze_row(row) for row in parse_output(completed.stdout)]

    original_offset_rows = [row for row in rows if row["offsetM"] == 0.25]
    original_status_unchanged = (
        len(original_offset_rows) == 2
        and all(not row["classification"]["originalRawGatePassed"] for row in original_offset_rows)
    )
    report = {
        "schema": "bh.geo0_null_conditioning_metrics.v1",
        "generatedUtc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "diagnosticPassed": True,
        "originalGeo0StatusChanged": False,
        "originalGeo0Status": base_evidence["status"],
        "originalRawFailurePreserved": original_status_unchanged,
        "claimBoundary": {
            "canChangeGeo0Promotion": False,
            "rawNullCapUnchanged": RAW_NULL_CAP,
            "allowedClaim": "conditioning attribution for the two retained high-spin Gyoto rows and their radial offset probes",
            "forbiddenClaim": "replacement of the raw null gate, exclusion of either failed row, or GEO-0 promotion",
        },
        "conventions": {
            "units": "G=c=M=1", "chart": "Boyer-Lindquist (t,r,theta,phi)",
            "metricSignature": "(-,+,+,+)", "scale": "E=-k_t at infinity",
            "coordinateConditionNumber": "sum(abs(nonzero g_mn k^m k^n))/abs(extended-precision sum)",
            "roundoffEnvelope": "gamma_16 * sum(abs(terms)); gamma_n=n*eps/(1-n*eps), eps=2^-52",
            "decimalRecontraction": "Decimal.from_float for every Gyoto-returned binary64 value at 100 decimal digits",
        },
        "grid": {
            "spin": SPIN, "offsetsM": list(OFFSETS_M), "thetaRad": list(FAILURE_THETAS),
            "rayDirection": list(RAY_DIRECTION), "excludedSamples": [],
        },
        "platformPrecision": {
            "platform": platform.platform(), "machine": platform.machine(),
            "nativeLongDoubleMantissaBits": sorted({row["nativeLongDoubleMantissaBits"] for row in rows}),
            "nativeLongDoubleSizeBytes": sorted({row["nativeLongDoubleSizeBytes"] for row in rows}),
            "nativeLongDoubleIsExtended": any(row["classification"]["nativeLongDoubleActuallyExtended"] for row in rows),
        },
        "baseEvidence": base_evidence,
        "summary": {
            "rowCount": len(rows),
            "rawGateFailuresByOffset": {
                str(offset): sum(
                    not row["classification"]["originalRawGatePassed"]
                    for row in rows if row["offsetM"] == offset
                ) for offset in OFFSETS_M
            },
            "maxRawScaledByOffset": {
                str(offset): max(
                    row["scaledByEnergySquared"]["rawGyoto"]
                    for row in rows if row["offsetM"] == offset
                ) for offset in OFFSETS_M
            },
            "maxDecimalReturnedStateScaledByOffset": {
                str(offset): max(
                    row["scaledByEnergySquared"]["decimalExactReturnedState"]
                    for row in rows if row["offsetM"] == offset
                ) for offset in OFFSETS_M
            },
            "maxTetradFrameScaledByOffset": {
                str(offset): max(
                    row["scaledByEnergySquared"]["tetradFrame"]
                    for row in rows if row["offsetM"] == offset
                ) for offset in OFFSETS_M
            },
            "maxCancellationConditionNumberByOffset": {
                str(offset): max(
                    row["coordinateContraction"]["cancellationConditionNumber"]
                    for row in rows if row["offsetM"] == offset
                ) for offset in OFFSETS_M
            },
            "allRawWithinConservativeCoordinateEnvelope": all(
                row["classification"]["rawWithinConservativeCoordinateEnvelope"] for row in rows
            ),
            "allRawConditionScaledWithinGamma16": all(
                row["classification"]["rawConditionScaledWithinGamma16"] for row in rows
            ),
            "maxRawConditionScaledAbs": max(
                row["coordinateContraction"]["rawConditionScaledAbs"] for row in rows
            ),
            "gamma16": rows[0]["coordinateContraction"]["gamma16"],
            "minimumAbsoluteEnergyByOffset": {
                str(offset): min(abs(row["energy"]) for row in rows if row["offsetM"] == offset)
                for offset in OFFSETS_M
            },
            "energySignsByOffset": {
                str(offset): sorted({-1 if row["energy"] < 0 else (1 if row["energy"] > 0 else 0)
                                     for row in rows if row["offsetM"] == offset})
                for offset in OFFSETS_M
            },
            "originalRowsCancellationOnlyCount": sum(
                row["classification"]["rawFailureAttributableOnlyToCoordinateSummation"]
                for row in original_offset_rows
            ),
            "originalRowsReturnedStateExceedsCount": sum(
                row["classification"]["decimalReturnedStateExceedsRawCap"]
                for row in original_offset_rows
            ),
            "originalRowsDominantAttribution": sorted({
                row["classification"]["dominantAttribution"] for row in original_offset_rows
            }),
        },
        "rows": rows,
    }
    report_path = args.out_dir / "geo0_null_conditioning_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest = {
        "schema": "bh.geo0_null_conditioning_manifest.v1",
        "generatedUtc": report["generatedUtc"], "project": base.project_manifest(),
        "reference": reference,
        "gyotoCommit": base.GYOTO_COMMIT,
        "gyotoStoredSourceArchiveSha256": base.GYOTO_STORED_ARCHIVE_SHA256,
        "compileCommand": command,
        "floatingPointFlags": ["-fno-fast-math", "-ffp-contract=off"],
        "compiler": base.command_text([args.clangxx, "--version"]),
        "artifacts": {
            str(source): sha256_file(source), str(binary): sha256_file(binary),
            str(core): sha256_file(core), str(kerr_object): sha256_file(kerr_object),
            str(corpus_path): sha256_file(corpus_path), str(raw_path): sha256_file(raw_path),
            str(report_path): sha256_file(report_path),
        },
        "script": str(Path(__file__).resolve()),
        "scriptSha256": sha256_file(Path(__file__).resolve()),
        "baseScriptSha256": sha256_file(BASE_SCRIPT),
        "exclusionLedger": [],
    }
    manifest_path = args.out_dir / "geo0_null_conditioning_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    if not args.quiet:
        print(f"[PASS-DIAGNOSTIC / GEO-0 STILL {base_evidence['status']}] {report_path}")
        print(f"  raw failures by offset: {report['summary']['rawGateFailuresByOffset']}")
        print(f"  original rows cancellation-only: {report['summary']['originalRowsCancellationOnlyCount']}/2")
        print(f"  original rows returned-state-over-cap: {report['summary']['originalRowsReturnedStateExceedsCount']}/2")
        print(f"  native long double extended: {report['platformPrecision']['nativeLongDoubleIsExtended']}")
    if not original_status_unchanged:
        raise SystemExit("conditioning diagnostic did not preserve both original raw failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
