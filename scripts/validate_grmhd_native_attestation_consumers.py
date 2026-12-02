#!/usr/bin/env python3
"""Verify that both format-2 host consumers enforce the Metal probe V2 contract.

This is a focused source/metadata gate.  It does not compile Metal or render an
image; the actual-GPU validator owns those claims.  This gate prevents the
wrapper and Swift runtime from drifting back to the removed V1 single-direction
check or accepting a partial V2 attestation.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"
SWIFT = ROOT / "Blackhole" / "Sources" / "Params" / "ParamsBuilderGRMHDUnits.swift"
DEFAULT_OUT = Path("/private/tmp/bh_grmhd_native_attestation_consumers.json")

PROBE_KERNEL = "grmhdNativeRuntimeProbeV2"
PROBE_VERSION = 2
PROBE_INPUT_STRIDE = 16
PROBE_OUTPUT_STRIDE = 208
LEGACY_CHECK = "nativeDirectContractionAndPitchMatchBinary64Oracle"
RAW_PRIMITIVES = ("RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3")
TRANSPORT_DIRECTIONS = ("Radial", "Tangential", "Polar", "NearB")
MUTATIONS = (
    "axis_transpose",
    "channel_swap",
    "omit_x3_half_cell",
    "reverse_phi_shift",
    "theta_over_pi",
)

REQUIRED_ORACLE_CHECKS = {
    "actualMetalReadbackHeadersValid",
    "actualMetalReadbackFinite",
    "diagnosticProbeV2StrideMatches",
    *(f"rawInterpolatedPrimitive{name}MatchesBinary64Oracle" for name in RAW_PRIMITIVES),
    "rhoMatchesBinary64Oracle",
    "thetaeMatchesBinary64Oracle",
    "betaMatchesBinary64Oracle",
    "bMatchesBinary64Oracle",
    "bSquaredMatchesBinary64Oracle",
    "nativeCoordinateMappingMatches",
    "uKSMatchesBinary64Oracle",
    "bKSMatchesBinary64Oracle",
    "binary64TransportDirectionsAreNull",
    *(f"nativeTransport{name}MatchesBinary64Oracle" for name in TRANSPORT_DIRECTIONS),
    "metalClosureInvariantsWithinTolerance",
    "oracleMutationDetected_close_vectors_before_interpolation",
    "oracleMutationDetected_close_thetae_before_interpolation",
}


class ValidationError(RuntimeError):
    pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meta", type=Path, help="optional freshly attested format-2 sidecar")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    return parser.parse_args()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def string_literals(block: str) -> set[str]:
    return set(re.findall(r'"([^"\\]*(?:\\.[^"\\]*)*)"', block))


def extract_consumer_checks(text: str, pattern: str, label: str) -> set[str]:
    match = re.search(pattern, text, flags=re.DOTALL)
    require(match is not None, f"could not locate {label} oracle-check block")
    return string_literals(match.group(1))


def metadata_policy_accepts(meta: dict[str, Any], report: dict[str, Any]) -> bool:
    attestation = meta.get("runtimeMetalValidationV1", {})
    probe = report.get("diagnosticProbeABI", {})
    checks = report.get("checks", {})
    if not (
        attestation.get("diagnosticProbeKernel") == PROBE_KERNEL
        and attestation.get("diagnosticProbeVersion") == PROBE_VERSION
        and attestation.get("diagnosticProbeOutputStrideBytes") == PROBE_OUTPUT_STRIDE
        and attestation.get("directRawEightPrimitiveReadbackPassed") is True
        and attestation.get("multidirectionTransportReadbackPassed") is True
        and probe.get("kernel") == attestation.get("diagnosticProbeKernel")
        and probe.get("version") == attestation.get("diagnosticProbeVersion")
        and probe.get("outputStrideBytes")
        == attestation.get("diagnosticProbeOutputStrideBytes")
        and probe.get("inputStrideBytes") == PROBE_INPUT_STRIDE
        and probe.get("productionPackedParamsChanged") is False
    ):
        return False
    if not all(checks.get(name) is True for name in REQUIRED_ORACLE_CHECKS):
        return False
    if not all(value is True for value in checks.values()):
        return False
    return all(
        checks.get(f"metalMutationDetected_{name}") is True
        and report.get("metalMutationWitnesses", {}).get(name, {}).get("detected") is True
        for name in MUTATIONS
    )


def validate_sources() -> dict[str, bool]:
    pipeline = PIPELINE.read_text(encoding="utf-8")
    swift = SWIFT.read_text(encoding="utf-8")
    pipeline_checks = extract_consumer_checks(
        pipeline,
        r"required_oracle_checks\s*=\s*\{(.*?)\n\s*\}",
        "run_pipeline",
    )
    swift_checks = extract_consumer_checks(
        swift,
        r"let oracleChecks\s*=\s*\[(.*?)\n\s*\]",
        "Swift",
    )
    attestation_fields = {
        "diagnosticProbeKernel": "String",
        "diagnosticProbeVersion": "Int",
        "diagnosticProbeOutputStrideBytes": "Int",
        "directRawEightPrimitiveReadbackPassed": "Bool",
        "multidirectionTransportReadbackPassed": "Bool",
    }
    attestation_block = re.search(
        r"struct NativeMetalAttestation: Decodable\s*\{(.*?)\n\s*\}",
        swift,
        flags=re.DOTALL,
    )
    require(attestation_block is not None, "Swift attestation structure is missing")
    for field, type_name in attestation_fields.items():
        require(
            re.search(rf"\blet\s+{field}:\s*{type_name}\s*$", attestation_block.group(1), re.MULTILINE)
            is not None,
            f"Swift attestation field is absent or optional: {field}",
        )
    required_markers = {
        "pipelineProbeKernel": 'attestation.get("diagnosticProbeKernel") == "grmhdNativeRuntimeProbeV2"' in pipeline,
        "pipelineProbeVersion": 'attestation.get("diagnosticProbeVersion") == 2' in pipeline,
        "pipelineProbeStride": 'attestation.get("diagnosticProbeOutputStrideBytes") == 208' in pipeline,
        "pipelineRawPrimitiveAttestation": 'attestation.get("directRawEightPrimitiveReadbackPassed") is True' in pipeline,
        "pipelineMultidirectionAttestation": 'attestation.get("multidirectionTransportReadbackPassed") is True' in pipeline,
        "pipelineAllChecksFailClosed": "all(value is True for value in checks.values())" in pipeline,
        "swiftProbeKernel": 'attestation.diagnosticProbeKernel == "grmhdNativeRuntimeProbeV2"' in swift,
        "swiftProbeVersion": "attestation.diagnosticProbeVersion == 2" in swift,
        "swiftProbeStride": "attestation.diagnosticProbeOutputStrideBytes == 208" in swift,
        "swiftRawPrimitiveAttestation": "attestation.directRawEightPrimitiveReadbackPassed" in swift,
        "swiftMultidirectionAttestation": "attestation.multidirectionTransportReadbackPassed" in swift,
        "swiftReportABIBinding": "report.diagnosticProbeABI.kernel == attestation.diagnosticProbeKernel" in swift,
        "swiftAllChecksFailClosed": "report.checks.values.allSatisfy({ $0 })" in swift,
    }
    require(all(required_markers.values()), "one or more V2 fail-closed source markers are missing")
    require(pipeline_checks == REQUIRED_ORACLE_CHECKS, "run_pipeline V2 check set differs from the contract")
    require(swift_checks == REQUIRED_ORACLE_CHECKS, "Swift V2 check set differs from the contract")
    require(LEGACY_CHECK not in pipeline and LEGACY_CHECK not in swift, "a V1 fallback remains in a consumer")
    return {
        **required_markers,
        "pipelineV2CheckSetExact": True,
        "swiftV2CheckSetExact": True,
        "legacyV1FallbackAbsent": True,
        "swiftAttestationFieldsRequired": True,
    }


def validate_metadata(meta_path: Path) -> dict[str, bool]:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    report_path = Path(meta["runtimeMetalValidationV1"]["reportPath"]).resolve()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    require(metadata_policy_accepts(meta, report), "fresh V2 metadata/report pair was rejected")

    mutation_results: dict[str, bool] = {}
    invalid_attestation_values = {
        "diagnosticProbeKernel": "grmhdNativeRuntimeProbeV1",
        "diagnosticProbeVersion": 1,
        "diagnosticProbeOutputStrideBytes": 64,
        "directRawEightPrimitiveReadbackPassed": False,
        "multidirectionTransportReadbackPassed": False,
    }
    for field, invalid_value in invalid_attestation_values.items():
        candidate = copy.deepcopy(meta)
        candidate["runtimeMetalValidationV1"].pop(field, None)
        mutation_results[f"rejectMissingAttestation_{field}"] = not metadata_policy_accepts(candidate, report)
        candidate = copy.deepcopy(meta)
        candidate["runtimeMetalValidationV1"][field] = invalid_value
        mutation_results[f"rejectInvalidAttestation_{field}"] = not metadata_policy_accepts(candidate, report)
    for name in sorted(REQUIRED_ORACLE_CHECKS):
        candidate = copy.deepcopy(report)
        candidate["checks"].pop(name, None)
        mutation_results[f"rejectMissingCheck_{name}"] = not metadata_policy_accepts(meta, candidate)
        candidate = copy.deepcopy(report)
        candidate["checks"][name] = False
        mutation_results[f"rejectFalseCheck_{name}"] = not metadata_policy_accepts(meta, candidate)
    candidate = copy.deepcopy(report)
    for direction in TRANSPORT_DIRECTIONS:
        candidate["checks"].pop(
            f"nativeTransport{direction}MatchesBinary64Oracle", None
        )
    candidate["checks"][LEGACY_CHECK] = True
    mutation_results["rejectLegacyV1Fallback"] = not metadata_policy_accepts(meta, candidate)
    require(all(mutation_results.values()), "a V2 metadata mutation was accepted")
    return {"freshV2PairAccepted": True, **mutation_results}


def main() -> None:
    args = parse_args()
    checks = validate_sources()
    if args.meta is not None:
        checks.update(validate_metadata(args.meta.resolve()))
    report = {
        "schema": "grmhdNativeAttestationConsumerAlignmentV1",
        "status": "PASS",
        "passed": True,
        "scope": "format-2 V2 host-consumer alignment; no Metal compile or image render",
        "legacyV1FallbackAllowed": False,
        "requiredProbeABI": {
            "kernel": PROBE_KERNEL,
            "version": PROBE_VERSION,
            "inputStrideBytes": PROBE_INPUT_STRIDE,
            "outputStrideBytes": PROBE_OUTPUT_STRIDE,
        },
        "requiredOracleChecks": sorted(REQUIRED_ORACLE_CHECKS),
        "checks": checks,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={args.output}")


if __name__ == "__main__":
    main()
