#!/usr/bin/env python3
"""Adversarial checks for the fail-closed paper-grade admission boundary.

All positive cryptographic fixtures use a disposable Ed25519 key and the
validator's internal public-key override.  This suite never reads the real
Science Architect private key, never writes the real authority store, and
never represents its synthetic fixture as scientific promotion.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any, Callable

import validate_scientific_promotion_ledger as admission


ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "Blackhole/run_pipeline.sh"
VALIDATOR = ROOT / "scripts/validate_scientific_promotion_ledger.py"
SIGNER = ROOT / "scripts/sign_scientific_promotion_ledger.py"


class TestFailure(RuntimeError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise TestFailure(message)


def run(
    command: list[str],
    *,
    env: dict[str, str] | None = None,
    timeout: int = 60,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=timeout,
    )


def replace_value(arguments: list[str], key: str, value: str) -> None:
    index = arguments.index(key)
    arguments[index + 1] = value


def remove_option(arguments: list[str], key: str) -> None:
    index = arguments.index(key)
    del arguments[index : index + 2]


def base_paper_grade_arguments(temp: Path, label: str) -> list[str]:
    return [
        "--science-certification", "paper-grade",
        "--no-build",
        "--claim-profile", admission.CLAIM_PROFILE,
        "--source-model", "thin-disk-visible-reference",
        "--quality", "preview",
        "--presentation", "scientific",
        "--look", "linear",
        "--exposure-mode", "fixed",
        "--exposure-ev", "0",
        "--metric", "schwarzschild",
        "--spin", "0",
        "--h", "0.01",
        "--max-steps", "3200",
        "--kerr-substeps", "4",
        "--kerr-tol", "1e-6",
        "--kerr-escape-mult", "3",
        "--rcp", "40",
        "--camX", "0",
        "--camY", "-60",
        "--camZ", "20",
        "--fov", "45",
        "--roll", "0",
        "--observer-frame", "static",
        "--diskH", "0",
        "--disk-orbital-boost", "1",
        "--disk-orbital-boost-inner", "1",
        "--disk-orbital-boost-outer", "1",
        "--disk-radial-drift", "0",
        "--disk-radial-drift-inner", "0",
        "--disk-radial-drift-outer", "0",
        "--disk-turbulence", "0",
        "--disk-turbulence-inner", "0",
        "--disk-turbulence-outer", "0",
        "--teff-model", "nt",
        "--bh-mass", "1e35",
        "--mdot", "1.2229466699779066e19",
        "--mdot-edd", "0.1",
        "--eta", "0.057190958417936644",
        "--fcol", "1",
        "--r-in", "0",
        "--disk-plunge-floor", "0",
        "--thick-scale", "1",
        "--disk-returning-rad", "0",
        "--disk-precision-texture", "0",
        "--disk-precision-clouds", "off",
        "--disk-cloud-coverage", "0",
        "--disk-cloud-optical-depth", "0",
        "--disk-cloud-porosity", "0",
        "--disk-cloud-shadow-strength", "0",
        "--disk-rt-steps", "0",
        "--disk-scattering-albedo", "0",
        "--disk-spectral-volume", "off",
        "--visible-mode", "off",
        "--visible-policy", "physical",
        "--visible-emission-model", "blackbody",
        "--thin-photosphere", "off",
        "--corona-layer", "off",
        "--disk-polarized-rt", "off",
        "--disk-faraday-rot", "0",
        "--disk-faraday-conv", "0",
        "--grmhd-covariant-transfer", "off",
        "--ray-bundle", "off",
        "--ray-bundle-jacobian", "off",
        "--kerr-radial-scale", "1",
        "--kerr-azimuth-scale", "1",
        "--kerr-impact-scale", "1",
        "--realism-debug", "0",
        "--background", "off",
        "--dither", "0",
        "--compose-precision", "precise",
        "--camera-model", "ideal",
        "--camera-profile", "ideal",
        "--camera-psf-sigma", "0",
        "--camera-read-noise", "0",
        "--camera-shot-noise", "0",
        "--camera-flare", "0",
        "--camera-dof-strength", "0",
        "--camera-diffraction", "0",
        "--camera-photon-noise", "off",
        "--motion-blur-samples", "1",
        "--motion-blur-time-lapse", "1",
        "--taa-samples", "1",
        "--width", "64",
        "--height", "64",
        "--output", str(temp / f"{label}.png"),
        "--collisions-out", str(temp / f"{label}.collision64"),
        "--scientific-master-out", str(temp / f"{label}.hdr32"),
    ]


def assert_wrapper_rejects(
    temp: Path,
    label: str,
    mutate: Callable[[list[str]], None] | None = None,
    *,
    configuration: str = "Release",
) -> None:
    arguments = base_paper_grade_arguments(temp, label)
    if mutate is not None:
        mutate(arguments)
    environment = os.environ.copy()
    environment["BH_BUILD_CONFIGURATION"] = configuration
    result = run(["/bin/bash", str(PIPELINE), *arguments], env=environment)
    check(result.returncode == 2, f"{label}: wrapper returned {result.returncode}")
    for suffix in (".png", ".collision64", ".hdr32"):
        check(not (temp / f"{label}{suffix}").exists(), f"{label}: output exists")


def json_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    ).encode("utf-8")


def store_bytes(store: Path, collection: str, data: bytes) -> Path:
    digest = hashlib.sha256(data).hexdigest()
    suffix = ".json" if collection in {"ledgers", "signatures"} else ""
    path = store / collection / f"{digest}{suffix}"
    if path.exists():
        check(path.read_bytes() == data, f"content collision in {collection}")
    else:
        path.write_bytes(data)
        path.chmod(0o600)
    return path


def store_json(store: Path, collection: str, value: Any) -> Path:
    return store_bytes(store, collection, json_bytes(value))


def make_authority_store(temp: Path) -> Path:
    store = temp / "authority-v1"
    store.mkdir(mode=0o700)
    for name in (
        "ledgers",
        "signatures",
        "evidence",
        "validators",
        "comparators",
        "reports",
    ):
        (store / name).mkdir(mode=0o700)
    admission.validate_authority_store_layout(
        store, include_artifact_dirs=True
    )
    return store


def make_product(temp: Path) -> dict[str, Any]:
    product_dir = temp / "synthetic-product"
    product_dir.mkdir(mode=0o700)
    executable = product_dir / "Blackhole"
    executable.write_bytes(b"synthetic structural fixture; never rendered\n")
    executable.chmod(0o700)
    metallib = product_dir / "default.metallib"
    metallib.write_bytes(b"synthetic metallib structural fixture\n")
    metallib.chmod(0o600)
    executable_sha = admission.sha256_file(executable)
    metallib_sha = admission.sha256_file(metallib)
    source_count, source_sha = admission.current_source_ledger(ROOT)
    manifest_payload = {
        "schema": admission.PAIR_SCHEMA,
        "executableFileName": "Blackhole",
        "executableSHA256": executable_sha,
        "metalLibraryFileName": "default.metallib",
        "metalLibrarySHA256": metallib_sha,
        "metalLibraryLoadPolicy": "executable-adjacent-v1",
        "productPairPolicy": "adjacent-sha256-manifest-v1",
        "metalMathMode": "safe-precise",
        "sourceSelection": "renderer-product-pair-xcfilelist-v1",
        "sourceFileCount": source_count,
        "sourceAggregateSHA256": source_sha,
    }
    manifest = product_dir / "renderer_product_pair_v1.json"
    manifest.write_bytes(json_bytes(manifest_payload))
    manifest.chmod(0o600)
    return {
        "buildConfiguration": "Release",
        "manifestPath": str(manifest),
        "manifestSHA256": admission.sha256_file(manifest),
        "executablePath": str(executable),
        "executableSHA256": executable_sha,
        "metalLibraryPath": str(metallib),
        "metalLibrarySHA256": metallib_sha,
        "metalLibraryLoadPolicy": "executable-adjacent-v1",
        "productPairPolicy": "adjacent-sha256-manifest-v1",
        "metalMathMode": "safe-precise",
        "sourceSelection": "renderer-product-pair-xcfilelist-v1",
        "sourceFileCount": source_count,
        "sourceAggregateSHA256": source_sha,
    }


def bindings_for(
    product: dict[str, Any], resolved_config_sha256: str
) -> dict[str, str]:
    return {
        "manifestSHA256": product["manifestSHA256"],
        "executableSHA256": product["executableSHA256"],
        "metalLibrarySHA256": product["metalLibrarySHA256"],
        "sourceAggregateSHA256": product["sourceAggregateSHA256"],
        "resolvedConfigSHA256": resolved_config_sha256,
    }


def make_evidence(
    store: Path,
    product: dict[str, Any],
    resolved_config_sha256: str,
) -> tuple[
    list[dict[str, Any]],
    dict[str, dict[str, Any]],
    dict[str, dict[str, Any]],
]:
    rows: list[dict[str, Any]] = []
    envelopes: dict[str, dict[str, Any]] = {}
    reports: dict[str, dict[str, Any]] = {}
    comparator_path = store_bytes(
        store,
        "comparators",
        b"synthetic comparator structural fixture; no scientific result\n",
    )
    comparator_sha = comparator_path.name
    bindings = bindings_for(product, resolved_config_sha256)
    python = str(Path(sys.executable).resolve())
    for evidence_id in sorted(admission.REQUIRED_EVIDENCE_IDS):
        validator_name, validator_version = (
            admission.EVIDENCE_VALIDATOR_BY_ID[evidence_id]
        )
        validator_source = ROOT / "scripts" / validator_name
        validator_path = store_bytes(
            store, "validators", validator_source.read_bytes()
        )
        mutation_controls = [
            {"id": identifier, "status": "REJECTED"}
            for identifier in sorted(
                admission.EVIDENCE_MUTATIONS_BY_ID[evidence_id]
            )
        ]
        thresholds = {"structuralFixtureMaximum": 1.0}
        results = {"structuralFixtureMaximum": 0.0}
        report = {
            "schema": admission.EVIDENCE_REPORT_SCHEMA,
            "evidenceID": evidence_id,
            "supportedEvidenceValidatorVersion": validator_version,
            "claimProfile": admission.CLAIM_PROFILE,
            "status": "PASS-SCOPED",
            "evidencePromotionPassed": True,
            "scientificPromotionPassed": False,
            "fullRendererPromotion": False,
            "wholeRendererPromotionAllowed": False,
            "bindings": bindings,
            "gates": {
                gate: True
                for gate in sorted(
                    admission.EVIDENCE_REPORT_GATES_BY_ID[evidence_id]
                )
            },
            "thresholds": thresholds,
            "results": results,
            "mutationControls": mutation_controls,
        }
        report_path = store_json(store, "reports", report)
        envelope = {
            "schema": admission.EVIDENCE_ENVELOPE_SCHEMA,
            "evidenceID": evidence_id,
            "evidenceType": admission.EVIDENCE_TYPE_BY_ID[evidence_id],
            "supportedEvidenceValidatorVersion": validator_version,
            "claimProfile": admission.CLAIM_PROFILE,
            "status": "PASS-SCOPED",
            "scientificPromotionGranted": False,
            "validator": {
                "name": validator_name,
                "version": validator_version,
                "artifactPath": str(validator_path),
                "artifactSHA256": validator_path.name,
            },
            "command": {
                "argv": [
                    python,
                    str(validator_path),
                    "--science-evidence-report-out",
                    str(report_path),
                ],
                "cwd": str(ROOT),
                "exitCode": 0,
            },
            "bindings": bindings,
            "comparator": {
                "name": "synthetic-structural-comparator",
                "family": admission.EVIDENCE_COMPARATOR_FAMILY_BY_ID[evidence_id],
                "revision": "synthetic-not-scientific",
                "sourceURL": "https://example.invalid/structural-fixture",
                "artifactPath": str(comparator_path),
                "artifactSHA256": comparator_sha,
            },
            "acceptance": {
                "allPassed": True,
                "thresholds": thresholds,
                "results": results,
            },
            "mutationControls": mutation_controls,
            "report": {
                "path": str(report_path),
                "sha256": report_path.name,
                "schema": admission.EVIDENCE_REPORT_SCHEMA,
                "status": "PASS-SCOPED",
            },
        }
        envelope_path = store_json(store, "evidence", envelope)
        rows.append(
            {
                "id": evidence_id,
                "path": str(envelope_path),
                "sha256": envelope_path.name,
                "status": "PASS-SCOPED",
                "claimProfile": admission.CLAIM_PROFILE,
            }
        )
        envelopes[evidence_id] = envelope
        reports[evidence_id] = report
    return rows, envelopes, reports


def expect_ledger_failure(ledger: dict[str, Any], label: str) -> None:
    raw = json_bytes(ledger)
    try:
        admission.validate_ledger_structure(
            raw,
            ledger,
            require_promoted=True,
            expected_claim_profile=None,
            expected_resolved_config_sha256=None,
            expected_scoped_claim=None,
        )
    except admission.LedgerError:
        return
    raise TestFailure(f"{label}: mutated ledger was accepted")


def expect_evidence_failure(
    row: dict[str, Any],
    *,
    store: Path,
    product: dict[str, Any],
    resolved_config_sha256: str,
    label: str,
    reexecute: bool = False,
) -> None:
    try:
        admission.validate_evidence_artifacts(
            [row],
            store,
            product,
            resolved_config_sha256,
            reexecute_validators=reexecute,
        )
    except admission.LedgerError:
        return
    raise TestFailure(f"{label}: mutated evidence was accepted")


def mutated_evidence_row(
    *,
    store: Path,
    base_row: dict[str, Any],
    base_envelope: dict[str, Any],
    mutate_envelope: Callable[[dict[str, Any]], None] | None = None,
    report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    envelope = copy.deepcopy(base_envelope)
    if report is not None:
        report_path = store_json(store, "reports", report)
        envelope["report"]["path"] = str(report_path)
        envelope["report"]["sha256"] = report_path.name
        envelope["report"]["schema"] = report.get("schema")
        envelope["report"]["status"] = report.get("status")
        report_flag = envelope["command"]["argv"].index(
            "--science-evidence-report-out"
        )
        envelope["command"]["argv"][report_flag + 1] = str(report_path)
    if mutate_envelope is not None:
        mutate_envelope(envelope)
    envelope_path = store_json(store, "evidence", envelope)
    row = copy.deepcopy(base_row)
    row["path"] = str(envelope_path)
    row["sha256"] = envelope_path.name
    return row


def make_ephemeral_signature(
    temp: Path,
    store: Path,
    ledger_path: Path,
    ledger_raw: bytes,
) -> tuple[Path, str, Path]:
    private_key = temp / "ephemeral_ed25519.pem"
    generated = run(
        [
            "openssl", "genpkey",
            "-algorithm", "ED25519",
            "-out", str(private_key),
        ]
    )
    check(generated.returncode == 0, "could not create ephemeral Ed25519 key")
    private_key.chmod(0o600)
    signature_bin = temp / "ephemeral_signature.bin"
    signed = run(
        [
            "openssl", "pkeyutl",
            "-sign",
            "-inkey", str(private_key),
            "-rawin",
            "-in", str(ledger_path),
            "-out", str(signature_bin),
        ]
    )
    check(signed.returncode == 0, "could not sign ephemeral fixture")
    public_bytes = subprocess.run(
        [
            "openssl", "pkey",
            "-in", str(private_key),
            "-pubout",
            "-outform", "DER",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    ).stdout
    check(
        public_bytes.startswith(admission.ED25519_SPKI_PREFIX)
        and len(public_bytes) == len(admission.ED25519_SPKI_PREFIX) + 32,
        "unexpected ephemeral public-key encoding",
    )
    public_raw_hex = public_bytes[-32:].hex()
    signature_payload = {
        "schema": admission.SIGNATURE_SCHEMA,
        "algorithm": admission.ALGORITHM,
        "keyID": admission.KEY_ID,
        "ledgerSHA256": hashlib.sha256(ledger_raw).hexdigest(),
        "signatureBase64": base64.b64encode(
            signature_bin.read_bytes()
        ).decode("ascii"),
    }
    signature_path = store_json(store, "signatures", signature_payload)
    return signature_path, public_raw_hex, private_key


def main() -> int:
    checks: list[str] = []
    try:
        with tempfile.TemporaryDirectory(
            prefix="blackhole-paper-grade-adversarial-",
            dir="/private/tmp",
        ) as temp_raw:
            temp = Path(temp_raw)
            os.chmod(temp, 0o700)

            assert_wrapper_rejects(temp, "blocked-default")
            checks.append("tracked BLOCKED default rejects before outputs")

            wrapper_mutations: list[
                tuple[str, Callable[[list[str]], None], str]
            ] = [
                (
                    "missing-explicit-flag",
                    lambda args: remove_option(args, "--camera-profile"),
                    "Release",
                ),
                (
                    "duplicate-selector",
                    lambda args: args.append("--paper-grade"),
                    "Release",
                ),
                (
                    "surrogate-source",
                    lambda args: replace_value(
                        args, "--source-model", "parametric-cloud"
                    ),
                    "Release",
                ),
                (
                    "grmhd-source",
                    lambda args: replace_value(
                        args, "--source-model", "grmhd-temperature-flow"
                    ),
                    "Release",
                ),
                (
                    "kerr-spin",
                    lambda args: replace_value(args, "--spin", "0.9"),
                    "Release",
                ),
                (
                    "returning-radiation",
                    lambda args: replace_value(
                        args, "--disk-returning-rad", "1"
                    ),
                    "Release",
                ),
                (
                    "observer-worldline",
                    lambda args: args.extend(
                        ["--observer-worldline", "circular-equatorial"]
                    ),
                    "Release",
                ),
                (
                    "mri-atlas",
                    lambda args: args.extend(
                        ["--disk-atlas", "/private/tmp/opaque.f32"]
                    ),
                    "Release",
                ),
                (
                    "camera-effect",
                    lambda args: replace_value(
                        args, "--camera-psf-sigma", "1"
                    ),
                    "Release",
                ),
                (
                    "preview-release",
                    lambda args: None,
                    "PreviewRelease",
                ),
            ]
            for label, mutation, configuration in wrapper_mutations:
                assert_wrapper_rejects(
                    temp,
                    label,
                    mutation,
                    configuration=configuration,
                )
            checks.append("surrogate/Kerr/MRI/worldline/camera/config mutations reject")

            def equals_alias(arguments: list[str]) -> None:
                index = arguments.index("--science-certification")
                arguments[index : index + 2] = [
                    "--science-certification=paper-grade"
                ]

            assert_wrapper_rejects(temp, "equals-alias", equals_alias)
            checks.append("--option=value science alias rejects")

            dummy_ledger = temp / "dummy-ledger.json"
            dummy_signature = temp / "dummy-signature.json"
            dummy_ledger.write_text("{}\n", encoding="utf-8")
            dummy_signature.write_text("{}\n", encoding="utf-8")
            dummy_ledger.chmod(0o600)
            dummy_signature.chmod(0o600)

            def relative_authority(arguments: list[str]) -> None:
                arguments.extend(
                    [
                        "--promotion-ledger", "relative-ledger.json",
                        "--science-evidence-signature", str(dummy_signature),
                    ]
                )

            assert_wrapper_rejects(temp, "relative-authority", relative_authority)

            symlink = temp / "ledger-symlink.json"
            symlink.symlink_to(dummy_ledger)

            def symlink_authority(arguments: list[str]) -> None:
                arguments.extend(
                    [
                        "--promotion-ledger", str(symlink),
                        "--science-evidence-signature", str(dummy_signature),
                    ]
                )

            assert_wrapper_rejects(temp, "symlink-authority", symlink_authority)

            def outside_store(arguments: list[str]) -> None:
                arguments.extend(
                    [
                        "--promotion-ledger", str(dummy_ledger),
                        "--science-evidence-signature", str(dummy_signature),
                    ]
                )

            assert_wrapper_rejects(temp, "outside-authority-store", outside_store)
            checks.append("relative/symlink/outside authority paths reject")

            store = make_authority_store(temp)
            product = make_product(temp)
            admission.validate_product_artifacts(product)
            resolved = hashlib.sha256(
                b"synthetic resolved config; unadmitted"
            ).hexdigest()
            rows, envelopes, reports = make_evidence(store, product, resolved)
            admission.validate_evidence_artifacts(
                rows, store, product, resolved
            )
            checks.append("typed synthetic evidence parses structurally")

            ledger = {
                "schema": admission.LEDGER_SCHEMA,
                "status": "PROMOTED",
                "claimProfile": admission.CLAIM_PROFILE,
                "scientificPromotionPassed": True,
                "fullRendererPromotion": False,
                "wholeRendererPromotionAllowed": False,
                "allowedResolvedConfigSHA256": resolved,
                "scopedAllowedClaim": admission.SCOPED_ALLOWED_CLAIM,
                "product": product,
                "evidence": rows,
            }
            ledger_raw = json_bytes(ledger)
            admission.validate_ledger_structure(
                ledger_raw,
                ledger,
                require_promoted=True,
                expected_claim_profile=admission.CLAIM_PROFILE,
                expected_resolved_config_sha256=resolved,
                expected_scoped_claim=admission.SCOPED_ALLOWED_CLAIM,
            )
            ledger_path = store_bytes(store, "ledgers", ledger_raw)

            ledger_mutations: list[tuple[str, Callable[[dict[str, Any]], None]]] = [
                (
                    "aggregate-promotion-false",
                    lambda item: item.__setitem__(
                        "scientificPromotionPassed", False
                    ),
                ),
                (
                    "whole-renderer-true",
                    lambda item: item.__setitem__(
                        "wholeRendererPromotionAllowed", True
                    ),
                ),
                (
                    "full-renderer-true",
                    lambda item: item.__setitem__(
                        "fullRendererPromotion", True
                    ),
                ),
                (
                    "zero-config-digest",
                    lambda item: item.__setitem__(
                        "allowedResolvedConfigSHA256", admission.SHA256_ZERO
                    ),
                ),
                ("null-product", lambda item: item.__setitem__("product", None)),
                (
                    "missing-evidence",
                    lambda item: item.__setitem__(
                        "evidence", item["evidence"][:-1]
                    ),
                ),
                (
                    "scope-expansion",
                    lambda item: item.__setitem__(
                        "scopedAllowedClaim", "whole renderer"
                    ),
                ),
            ]
            for label, mutation in ledger_mutations:
                candidate = copy.deepcopy(ledger)
                mutation(candidate)
                expect_ledger_failure(candidate, label)
            checks.append("ledger status/boolean/product/config/evidence mutations reject")

            evidence_id = "NT_OBSERVER_SPECTRUM_EXTERNAL"
            base_row = next(row for row in rows if row["id"] == evidence_id)
            base_envelope = envelopes[evidence_id]
            base_report = reports[evidence_id]

            semantic_failure = copy.deepcopy(base_report)
            semantic_failure["evidencePromotionPassed"] = False
            row = mutated_evidence_row(
                store=store,
                base_row=base_row,
                base_envelope=base_envelope,
                report=semantic_failure,
            )
            expect_evidence_failure(
                row,
                store=store,
                product=product,
                resolved_config_sha256=resolved,
                label="report evidencePromotionPassed=false",
            )

            legacy_nt1 = {
                "schema": "nt1_matched_observer_spectrum_benchmark_v2",
                "status": "PASS-SCOPED / FAIL-PROMOTION",
                "passed": True,
                "nt1Promotion": False,
                "scientificPromotionPassed": False,
                "production": {"externalPromotionPassed": False},
            }
            row = mutated_evidence_row(
                store=store,
                base_row=base_row,
                base_envelope=base_envelope,
                report=legacy_nt1,
            )
            expect_evidence_failure(
                row,
                store=store,
                product=product,
                resolved_config_sha256=resolved,
                label="legacy NT1 FAIL-PROMOTION report",
            )

            def bad_validator_version(envelope: dict[str, Any]) -> None:
                envelope["supportedEvidenceValidatorVersion"] = "legacy-v0"
                envelope["validator"]["version"] = "legacy-v0"

            row = mutated_evidence_row(
                store=store,
                base_row=base_row,
                base_envelope=base_envelope,
                mutate_envelope=bad_validator_version,
            )
            expect_evidence_failure(
                row,
                store=store,
                product=product,
                resolved_config_sha256=resolved,
                label="unsupported validator version",
            )

            def bad_binding(envelope: dict[str, Any]) -> None:
                envelope["bindings"]["resolvedConfigSHA256"] = "f" * 64

            row = mutated_evidence_row(
                store=store,
                base_row=base_row,
                base_envelope=base_envelope,
                mutate_envelope=bad_binding,
            )
            expect_evidence_failure(
                row,
                store=store,
                product=product,
                resolved_config_sha256=resolved,
                label="wrong resolved-config evidence binding",
            )

            def fake_exit(envelope: dict[str, Any]) -> None:
                envelope["command"]["exitCode"] = 0

            row = mutated_evidence_row(
                store=store,
                base_row=base_row,
                base_envelope=base_envelope,
                mutate_envelope=fake_exit,
            )
            expect_evidence_failure(
                row,
                store=store,
                product=product,
                resolved_config_sha256=resolved,
                label="pre-authored PASS plus fabricated exitCode",
                reexecute=True,
            )

            opaque_path = store_bytes(store, "evidence", b"opaque-not-json")
            opaque_row = copy.deepcopy(base_row)
            opaque_row["path"] = str(opaque_path)
            opaque_row["sha256"] = opaque_path.name
            expect_evidence_failure(
                opaque_row,
                store=store,
                product=product,
                resolved_config_sha256=resolved,
                label="opaque evidence artifact",
            )
            checks.append("typed/report/version/binding/forged-exit evidence rejects")

            signature_path, public_raw_hex, private_key = (
                make_ephemeral_signature(
                    temp, store, ledger_path, ledger_raw
                )
            )
            admission.verify_signature(
                ledger_raw,
                signature_path,
                public_raw_hex=public_raw_hex,
            )
            try:
                admission.verify_signature(
                    ledger_raw + b" ",
                    signature_path,
                    public_raw_hex=public_raw_hex,
                )
            except admission.LedgerError:
                pass
            else:
                raise TestFailure("tampered exact ledger bytes verified")

            pinned_result = run(
                [
                    sys.executable,
                    str(VALIDATOR),
                    "--ledger", str(ledger_path),
                    "--signature", str(signature_path),
                    "--authority-store", str(store),
                    "--require-promoted",
                ]
            )
            check(
                pinned_result.returncode == 2
                and "signature" in pinned_result.stderr.lower(),
                "production pinned-key rejection was not signature-specific: "
                f"rc={pinned_result.returncode}, "
                f"stdout={pinned_result.stdout!r}, "
                f"stderr={pinned_result.stderr!r}",
            )
            checks.append("ephemeral crypto passes internally, pinned key rejects")

            wrong_ledger_name = store / "ledgers" / f"{'f' * 64}.json"
            wrong_ledger_name.write_bytes(ledger_raw)
            wrong_ledger_name.chmod(0o600)
            wrong_name_result = run(
                [
                    sys.executable,
                    str(VALIDATOR),
                    "--ledger", str(wrong_ledger_name),
                    "--signature", str(signature_path),
                    "--authority-store", str(store),
                    "--require-promoted",
                ]
            )
            check(
                wrong_name_result.returncode == 2
                and "content-addressed" in wrong_name_result.stderr,
                "wrong content-addressed ledger filename accepted",
            )

            no_opt_in = run(
                [
                    sys.executable,
                    str(SIGNER),
                    "--ledger", str(ledger_path),
                    "--private-key", str(private_key),
                    "--authority-store", str(store),
                ]
            )
            check(
                no_opt_in.returncode == 2
                and "refusing to sign" in no_opt_in.stderr,
                "signer did not require explicit authorization",
            )
            closed_signer = run(
                [
                    sys.executable,
                    str(SIGNER),
                    "--ledger", str(ledger_path),
                    "--private-key", str(private_key),
                    "--authority-store", str(store),
                    "--authorize-scientific-promotion-signature",
                ]
            )
            check(
                closed_signer.returncode == 2
                and "signing is CLOSED" in closed_signer.stderr,
                "real signing path was not fail-closed",
            )
            checks.append("signer opt-in and explicit CLOSED blocker pass")

            help_result = run(["/bin/bash", str(PIPELINE), "--help"])
            check(
                help_result.returncode == 0
                and "--science-certification {none|paper-grade}"
                in help_result.stdout
                and "currently BLOCKED" in help_result.stdout,
                "pipeline help omits fail-closed certification contract",
            )
            checks.append("CLI help exposes scoped CLOSED contract")

        print(
            json.dumps(
                {
                    "schema": "blackhole-paper-grade-admission-adversarial-v1",
                    "status": "PASS",
                    "scientificPromotionGranted": False,
                    "realAuthorityKeyAccessed": False,
                    "checks": checks,
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0
    except (
        TestFailure,
        admission.LedgerError,
        OSError,
        subprocess.SubprocessError,
    ) as error:
        print(
            json.dumps(
                {
                    "schema": "blackhole-paper-grade-admission-adversarial-v1",
                    "status": "FAIL",
                    "scientificPromotionGranted": False,
                    "realAuthorityKeyAccessed": False,
                    "error": str(error),
                    "checks": checks,
                },
                indent=2,
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
