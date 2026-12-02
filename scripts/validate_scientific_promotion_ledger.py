#!/usr/bin/env python3
"""Validate a fail-closed, scoped scientific-promotion ledger and signature.

The signature authenticates the exact ledger bytes.  A passing ledger permits
only its named scoped claim; the v1 schema deliberately keeps both
``fullRendererPromotion`` and ``wholeRendererPromotionAllowed`` false.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import math
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
LEDGER_SCHEMA = "blackhole-scientific-promotion-ledger-v1"
SIGNATURE_SCHEMA = "blackhole-science-admission-signature-v1"
EVIDENCE_ENVELOPE_SCHEMA = "blackhole-scientific-promotion-evidence-v1"
EVIDENCE_REPORT_SCHEMA = "blackhole-scientific-promotion-evidence-report-v1"
DEFAULT_POINTER_SCHEMA = "blackhole-scientific-promotion-default-v1"
KEY_ID = "blackhole-science-architect-v1"
ALGORITHM = "Ed25519"
PUBLIC_RAW_HEX = "473e0652ef05ce7dc2570bfb1b16244707b7c17b69a1da7b70c4cd03ae8a03b5"
ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")
CLAIM_PROFILE = "analytic-thin-schwarzschild-static-v1"
SCOPED_ALLOWED_CLAIM = (
    "Scoped only to one safe-precise Release render of a Schwarzschild (chi=0) "
    "Page--Thorne/Novikov--Thorne razor-thin equatorial disk on a finite outer "
    "annulus with its implemented outer-20%-smoothstep flux taper and "
    "flux-normalized linear limb law (0.5 + 0.75 mu), a static instantaneous "
    "fast-light observer, circular source orbital scale 1, no "
    "radial/turbulent/procedural/volumetric/returning/polarized/camera/cinematic "
    "effects, and linear fixed-EV0 collision64 plus HDR32 provenance; this is "
    "not whole-renderer promotion."
)
REQUIRED_EVIDENCE_IDS = {
    "SCHWARZSCHILD_GEODESIC_REFERENCE",
    "SCHWARZSCHILD_GEODESIC_CONVERGENCE",
    "NULL_TERMINAL_LEDGER",
    "NT_FLUX_SIM5",
    "NT_LUMINOSITY_SIM5",
    "NT_OBSERVER_SPECTRUM_EXTERNAL",
    "INTRINSIC_SOURCE_OBSERVER_INDEPENDENCE",
    "SCIENTIFIC_RAW_PURITY",
    "NT_CORRECTION_DOMAIN_NO_FALLBACK",
    "FINITE_ANNULUS_LIMB_LAW_REFERENCE",
    "RELEASE_PRODUCT_REPRODUCIBILITY",
}
PAIR_SCHEMA = "blackhole-renderer-product-pair-v1"
SHA256_ZERO = "0" * 64
MAX_LEDGER_BYTES = 512 * 1024
MAX_SIGNATURE_BYTES = 16 * 1024
MAX_EVIDENCE_BYTES = 64 * 1024 * 1024
MAX_EVIDENCE_TOTAL_BYTES = 512 * 1024 * 1024
EVIDENCE_SIGNING_BLOCKER = (
    "scientific signing is CLOSED: the pinned evidence validators do not yet "
    "implement --science-evidence-report-out, exact per-evidence argv/input "
    "schemas, or a content-addressed dependency execution bundle with a sealed "
    "toolchain environment"
)

EVIDENCE_TYPE_BY_ID = {
    "SCHWARZSCHILD_GEODESIC_REFERENCE": "geodesic-external-reference-v1",
    "SCHWARZSCHILD_GEODESIC_CONVERGENCE": "geodesic-convergence-v1",
    "NULL_TERMINAL_LEDGER": "null-terminal-ledger-v1",
    "NT_FLUX_SIM5": "nt-flux-external-reference-v1",
    "NT_LUMINOSITY_SIM5": "nt-luminosity-external-reference-v1",
    "NT_OBSERVER_SPECTRUM_EXTERNAL": "observer-spectrum-external-reference-v1",
    "INTRINSIC_SOURCE_OBSERVER_INDEPENDENCE":
        "intrinsic-source-observer-independence-v1",
    "SCIENTIFIC_RAW_PURITY": "scientific-raw-purity-v1",
    "NT_CORRECTION_DOMAIN_NO_FALLBACK": "nt-correction-domain-guard-v1",
    "FINITE_ANNULUS_LIMB_LAW_REFERENCE":
        "finite-annulus-limb-law-reference-v1",
    "RELEASE_PRODUCT_REPRODUCIBILITY":
        "release-product-reproducibility-v1",
}

# These versions identify the reviewed evidence predicate, not merely a script
# filename.  A report produced by an older validator cannot be relabeled into
# promotion evidence: both this value and the exact report semantics below
# must match.
EVIDENCE_VALIDATOR_BY_ID = {
    "SCHWARZSCHILD_GEODESIC_REFERENCE": (
        "benchmark_geodesic_trajectory_sim5.py",
        "schwarzschild-geodesic-reference-evidence-v1",
    ),
    "SCHWARZSCHILD_GEODESIC_CONVERGENCE": (
        "benchmark_geodesic_trajectory_sim5.py",
        "schwarzschild-geodesic-convergence-evidence-v1",
    ),
    "NULL_TERMINAL_LEDGER": (
        "validate_single_event_terminal_ledger.py",
        "null-terminal-ledger-evidence-v1",
    ),
    "NT_FLUX_SIM5": (
        "benchmark_nt_flux_sim5.py",
        "nt-flux-sim5-evidence-v1",
    ),
    "NT_LUMINOSITY_SIM5": (
        "benchmark_nt_luminosity_sim5.py",
        "nt-luminosity-sim5-evidence-v1",
    ),
    "NT_OBSERVER_SPECTRUM_EXTERNAL": (
        "benchmark_nt_observer_spectrum.py",
        "nt-observer-spectrum-external-evidence-v1",
    ),
    "INTRINSIC_SOURCE_OBSERVER_INDEPENDENCE": (
        "validate_intrinsic_source_observer_independence.py",
        "intrinsic-source-observer-independence-evidence-v1",
    ),
    "SCIENTIFIC_RAW_PURITY": (
        "validate_scientific_raw_purity.py",
        "scientific-raw-purity-evidence-v1",
    ),
    "NT_CORRECTION_DOMAIN_NO_FALLBACK": (
        "validate_production_thin_surface_spectrum.py",
        "nt-correction-domain-no-fallback-evidence-v1",
    ),
    "FINITE_ANNULUS_LIMB_LAW_REFERENCE": (
        "validate_production_thin_surface_spectrum.py",
        "finite-annulus-limb-law-reference-evidence-v1",
    ),
    "RELEASE_PRODUCT_REPRODUCIBILITY": (
        "validate_renderer_product_pair_freshness.py",
        "release-product-reproducibility-evidence-v1",
    ),
}

EVIDENCE_REPORT_GATES_BY_ID = {
    "SCHWARZSCHILD_GEODESIC_REFERENCE": {
        "externalReferenceAgreementPassed",
        "productionTrajectoryBoundPassed",
        "terminalClassAgreementPassed",
    },
    "SCHWARZSCHILD_GEODESIC_CONVERGENCE": {
        "nullInvariantDriftBounded",
        "terminalEventConvergencePassed",
        "threeLevelConvergencePassed",
    },
    "NULL_TERMINAL_LEDGER": {
        "invalidTerminalMutationRejected",
        "singleTerminalPerRayPassed",
        "terminalEnergyLedgerClosed",
    },
    "NT_FLUX_SIM5": {
        "localFluxAgreementPassed",
        "zeroTorqueBoundaryPassed",
    },
    "NT_LUMINOSITY_SIM5": {
        "annularEnergyLedgerPassed",
        "integratedEfficiencyAgreementPassed",
    },
    "NT_OBSERVER_SPECTRUM_EXTERNAL": {
        "externalObserverSpectrumAgreementPassed",
        "finiteObserverConvergencePassed",
        "nt1PromotionPassed",
    },
    "INTRINSIC_SOURCE_OBSERVER_INDEPENDENCE": {
        "cameraProfileIndependencePassed",
        "comovingSourceInvariantPassed",
        "observerTrajectoryIndependencePassed",
    },
    "SCIENTIFIC_RAW_PURITY": {
        "cameraEffectsRejected",
        "linearRadianceProvenancePassed",
    },
    "NT_CORRECTION_DOMAIN_NO_FALLBACK": {
        "admittedRaysNeedNoClampPassed",
        "noFallbackOrTemperatureFloorPassed",
    },
    "FINITE_ANNULUS_LIMB_LAW_REFERENCE": {
        "finiteAnnulusTaperPassed",
        "limbLawNormalizationPassed",
        "productionAngularLawPassed",
    },
    "RELEASE_PRODUCT_REPRODUCIBILITY": {
        "adjacentProductPairPassed",
        "cleanRebuildReproducibilityPassed",
        "sourceAggregateBindingPassed",
    },
}

EVIDENCE_MUTATIONS_BY_ID = {
    "SCHWARZSCHILD_GEODESIC_REFERENCE": {"PERTURBED_REFERENCE_REJECTED"},
    "SCHWARZSCHILD_GEODESIC_CONVERGENCE": {"NONCONVERGENT_LEVEL_REJECTED"},
    "NULL_TERMINAL_LEDGER": {"INVALID_TERMINAL_STATUS_REJECTED"},
    "NT_FLUX_SIM5": {"PERTURBED_FLUX_REJECTED"},
    "NT_LUMINOSITY_SIM5": {"BROKEN_ENERGY_LEDGER_REJECTED"},
    "NT_OBSERVER_SPECTRUM_EXTERNAL": {"PERTURBED_SPECTRUM_REJECTED"},
    "INTRINSIC_SOURCE_OBSERVER_INDEPENDENCE": {
        "OBSERVER_DEPENDENT_SOURCE_REJECTED"
    },
    "SCIENTIFIC_RAW_PURITY": {"CAMERA_EFFECT_IN_RAW_REJECTED"},
    "NT_CORRECTION_DOMAIN_NO_FALLBACK": {"FORCED_FALLBACK_REJECTED"},
    "FINITE_ANNULUS_LIMB_LAW_REFERENCE": {"UNNORMALIZED_LIMB_LAW_REJECTED"},
    "RELEASE_PRODUCT_REPRODUCIBILITY": {"STALE_PRODUCT_PAIR_REJECTED"},
}

EVIDENCE_COMPARATOR_FAMILY_BY_ID = {
    "SCHWARZSCHILD_GEODESIC_REFERENCE": "external-code",
    "SCHWARZSCHILD_GEODESIC_CONVERGENCE": "independent-reimplementation",
    "NULL_TERMINAL_LEDGER": "independent-reimplementation",
    "NT_FLUX_SIM5": "external-code",
    "NT_LUMINOSITY_SIM5": "external-code",
    "NT_OBSERVER_SPECTRUM_EXTERNAL": "external-code",
    "INTRINSIC_SOURCE_OBSERVER_INDEPENDENCE": "independent-reimplementation",
    "SCIENTIFIC_RAW_PURITY": "independent-reimplementation",
    "NT_CORRECTION_DOMAIN_NO_FALLBACK": "independent-reimplementation",
    "FINITE_ANNULUS_LIMB_LAW_REFERENCE": "analytic-reference",
    "RELEASE_PRODUCT_REPRODUCIBILITY": "independent-reimplementation",
}

LEDGER_KEYS = {
    "schema",
    "status",
    "claimProfile",
    "scientificPromotionPassed",
    "fullRendererPromotion",
    "wholeRendererPromotionAllowed",
    "allowedResolvedConfigSHA256",
    "scopedAllowedClaim",
    "product",
    "evidence",
}
PRODUCT_KEYS = {
    "buildConfiguration",
    "manifestPath",
    "manifestSHA256",
    "executablePath",
    "executableSHA256",
    "metalLibraryPath",
    "metalLibrarySHA256",
    "metalLibraryLoadPolicy",
    "productPairPolicy",
    "metalMathMode",
    "sourceSelection",
    "sourceFileCount",
    "sourceAggregateSHA256",
}
EVIDENCE_KEYS = {"id", "path", "sha256", "status", "claimProfile"}
EVIDENCE_ENVELOPE_KEYS = {
    "schema",
    "evidenceID",
    "evidenceType",
    "supportedEvidenceValidatorVersion",
    "claimProfile",
    "status",
    "scientificPromotionGranted",
    "validator",
    "command",
    "bindings",
    "comparator",
    "acceptance",
    "mutationControls",
    "report",
}
VALIDATOR_KEYS = {"name", "version", "artifactPath", "artifactSHA256"}
COMMAND_KEYS = {"argv", "cwd", "exitCode"}
BINDING_KEYS = {
    "manifestSHA256",
    "executableSHA256",
    "metalLibrarySHA256",
    "sourceAggregateSHA256",
    "resolvedConfigSHA256",
}
COMPARATOR_KEYS = {
    "name",
    "family",
    "revision",
    "sourceURL",
    "artifactPath",
    "artifactSHA256",
}
ACCEPTANCE_KEYS = {"allPassed", "thresholds", "results"}
MUTATION_KEYS = {"id", "status"}
REPORT_REFERENCE_KEYS = {"path", "sha256", "schema", "status"}
EVIDENCE_REPORT_KEYS = {
    "schema",
    "evidenceID",
    "supportedEvidenceValidatorVersion",
    "claimProfile",
    "status",
    "evidencePromotionPassed",
    "scientificPromotionPassed",
    "fullRendererPromotion",
    "wholeRendererPromotionAllowed",
    "bindings",
    "gates",
    "thresholds",
    "results",
    "mutationControls",
}
SIGNATURE_KEYS = {
    "schema",
    "algorithm",
    "keyID",
    "ledgerSHA256",
    "signatureBase64",
}
DEFAULT_POINTER_KEYS = {
    "schema",
    "claimProfile",
    "ledgerSHA256",
    "signatureSHA256",
    "trackedFallback",
    "status",
}


class LedgerError(RuntimeError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdef" for character in value)
    )


def exact_object(value: Any, keys: set[str], label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise LedgerError(f"{label} must be an object")
    if set(value) != keys:
        missing = sorted(keys - set(value))
        extra = sorted(set(value) - keys)
        raise LedgerError(f"{label} keys mismatch; missing={missing}, extra={extra}")
    return value


def strict_json_loads(raw: bytes, *, label: str) -> Any:
    def reject_constant(value: str) -> None:
        raise LedgerError(f"{label} contains forbidden non-finite value {value}")

    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise LedgerError(f"{label} contains duplicate JSON key {key!r}")
            result[key] = value
        return result

    try:
        return json.loads(
            raw,
            parse_constant=reject_constant,
            object_pairs_hook=reject_duplicate_keys,
        )
    except UnicodeDecodeError as error:
        raise LedgerError(f"{label} is not UTF-8 JSON: {error}") from error
    except json.JSONDecodeError as error:
        raise LedgerError(f"{label} is not valid JSON: {error}") from error


def _reject_symlink_components(path: Path) -> None:
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            mode = current.lstat().st_mode
        except OSError as error:
            raise LedgerError(f"path component is unavailable: {current}: {error}") from error
        if stat.S_ISLNK(mode):
            raise LedgerError(f"symlink path component is forbidden: {current}")


def secure_regular_file(
    raw: str | Path,
    *,
    label: str,
    max_bytes: int | None = None,
) -> Path:
    path = Path(raw)
    if not path.is_absolute() or ".." in path.parts:
        raise LedgerError(f"{label} must be an absolute traversal-free path")
    _reject_symlink_components(path)
    try:
        info = path.stat()
    except OSError as error:
        raise LedgerError(f"{label} is unavailable: {path}: {error}") from error
    if not stat.S_ISREG(info.st_mode):
        raise LedgerError(f"{label} is not a regular file: {path}")
    if info.st_uid != os.getuid():
        raise LedgerError(f"{label} is not owned by the current account: {path}")
    if info.st_mode & 0o022:
        raise LedgerError(f"{label} is group/world writable: {path}")
    if max_bytes is not None and not (0 < info.st_size <= max_bytes):
        raise LedgerError(f"{label} size is outside 1..{max_bytes} bytes: {path}")
    return path


def read_json_exact(path: Path, *, label: str, max_bytes: int) -> tuple[bytes, Any]:
    path = secure_regular_file(path, label=label, max_bytes=max_bytes)
    raw = path.read_bytes()
    return raw, strict_json_loads(raw, label=label)


def default_store_root() -> Path:
    return (
        Path.home()
        / "Library"
        / "Application Support"
        / "Blackhole"
        / "ScienceCertification"
        / "v1"
    )


def validate_store_root(raw: str | Path | None) -> Path:
    root = Path(raw) if raw is not None else default_store_root()
    if not root.is_absolute() or ".." in root.parts:
        raise LedgerError("authority store must be an absolute traversal-free path")
    return root


def secure_authority_directory(path: Path, *, label: str) -> Path:
    if not path.is_absolute() or ".." in path.parts:
        raise LedgerError(f"{label} must be an absolute traversal-free path")
    _reject_symlink_components(path)
    try:
        info = path.stat()
    except OSError as error:
        raise LedgerError(f"{label} is unavailable: {path}: {error}") from error
    if not stat.S_ISDIR(info.st_mode):
        raise LedgerError(f"{label} is not a directory: {path}")
    if info.st_uid != os.getuid():
        raise LedgerError(f"{label} is not owned by the current account: {path}")
    if info.st_mode & 0o022:
        raise LedgerError(f"{label} is group/world writable: {path}")
    return path


def validate_authority_store_layout(
    authority_store: Path, *, include_artifact_dirs: bool
) -> None:
    secure_authority_directory(authority_store, label="authority store")
    child_names = ["ledgers", "signatures"]
    if include_artifact_dirs:
        child_names.extend(["evidence", "validators", "comparators", "reports"])
    for child in child_names:
        secure_authority_directory(
            authority_store / child, label=f"authority store {child} directory"
        )


def resolve_default_paths(
    authority_store: Path,
) -> tuple[Path, Path | None, str]:
    pointer_path = ROOT / "docs/realism/scientific_promotion_default_v1.json"
    _, raw_pointer = read_json_exact(
        pointer_path, label="default promotion pointer", max_bytes=16 * 1024
    )
    pointer = exact_object(
        raw_pointer, DEFAULT_POINTER_KEYS, "default promotion pointer"
    )
    if pointer["schema"] != DEFAULT_POINTER_SCHEMA:
        raise LedgerError("default promotion pointer schema mismatch")
    if pointer["claimProfile"] != CLAIM_PROFILE:
        raise LedgerError("default promotion pointer claimProfile mismatch")
    ledger_hash = pointer["ledgerSHA256"]
    if not is_sha256(ledger_hash):
        raise LedgerError("default promotion pointer ledgerSHA256 is invalid")
    if pointer["status"] not in {"BLOCKED", "PROMOTED"}:
        raise LedgerError("default promotion pointer status is invalid")
    signature_hash = pointer["signatureSHA256"]
    if signature_hash is not None and not is_sha256(signature_hash):
        raise LedgerError("default promotion pointer signatureSHA256 is invalid")
    if (pointer["status"] == "PROMOTED") != (signature_hash is not None):
        raise LedgerError(
            "default promotion pointer signature hash/status are inconsistent"
        )
    fallback_name = pointer["trackedFallback"]
    if (
        not isinstance(fallback_name, str)
        or Path(fallback_name).name != fallback_name
        or fallback_name in {"", ".", ".."}
    ):
        raise LedgerError("default promotion pointer fallback name is unsafe")

    store_ledger = authority_store / "ledgers" / f"{ledger_hash}.json"
    store_signature = (
        authority_store / "signatures" / f"{signature_hash}.json"
        if signature_hash is not None
        else None
    )
    tracked_fallback = pointer_path.parent / fallback_name
    if store_ledger.exists():
        ledger_path = secure_regular_file(
            store_ledger, label="default stored ledger", max_bytes=MAX_LEDGER_BYTES
        )
    else:
        ledger_path = secure_regular_file(
            tracked_fallback,
            label="tracked blocked ledger",
            max_bytes=MAX_LEDGER_BYTES,
        )
    if sha256_file(ledger_path) != ledger_hash:
        raise LedgerError("default promotion ledger does not match the pinned digest")
    signature_path: Path | None = None
    if store_signature is not None and store_signature.exists():
        signature_path = secure_regular_file(
            store_signature,
            label="default stored signature",
            max_bytes=MAX_SIGNATURE_BYTES,
        )
    return ledger_path, signature_path, ledger_hash


def validate_blocked_ledger(ledger: dict[str, Any]) -> None:
    if ledger["scientificPromotionPassed"] is not False:
        raise LedgerError("BLOCKED ledger scientificPromotionPassed must be false")
    if ledger["fullRendererPromotion"] is not False:
        raise LedgerError("BLOCKED ledger fullRendererPromotion must be false")
    if ledger["wholeRendererPromotionAllowed"] is not False:
        raise LedgerError("BLOCKED ledger wholeRendererPromotionAllowed must be false")
    if ledger["allowedResolvedConfigSHA256"] != SHA256_ZERO:
        raise LedgerError("BLOCKED ledger resolved-config digest must be all zero")
    if ledger["product"] is not None:
        raise LedgerError("BLOCKED ledger must not bind a product")
    if ledger["evidence"] != []:
        raise LedgerError("BLOCKED ledger must not contain promotion evidence")
    claim = ledger["scopedAllowedClaim"]
    if not isinstance(claim, str) or not claim.startswith("BLOCKED: "):
        raise LedgerError("BLOCKED ledger must carry a concrete BLOCKED summary")


def validate_product_structure(product_raw: Any) -> dict[str, Any]:
    product = exact_object(product_raw, PRODUCT_KEYS, "ledger product")
    fixed = {
        "buildConfiguration": "Release",
        "metalLibraryLoadPolicy": "executable-adjacent-v1",
        "productPairPolicy": "adjacent-sha256-manifest-v1",
        "metalMathMode": "safe-precise",
        "sourceSelection": "renderer-product-pair-xcfilelist-v1",
    }
    for key, expected in fixed.items():
        if product[key] != expected:
            raise LedgerError(f"ledger product {key} must be {expected!r}")
    for key in (
        "manifestSHA256",
        "executableSHA256",
        "metalLibrarySHA256",
        "sourceAggregateSHA256",
    ):
        if not is_sha256(product[key]):
            raise LedgerError(f"ledger product {key} is not lowercase SHA-256")
    if (
        type(product["sourceFileCount"]) is not int
        or not (1 <= product["sourceFileCount"] <= 4096)
    ):
        raise LedgerError("ledger product sourceFileCount is invalid")
    for key in ("manifestPath", "executablePath", "metalLibraryPath"):
        value = product[key]
        if not isinstance(value, str) or not value.startswith("/"):
            raise LedgerError(f"ledger product {key} must be an absolute path")
    return product


def validate_evidence_structure(
    evidence_raw: Any, claim_profile: str
) -> list[dict[str, Any]]:
    if not isinstance(evidence_raw, list) or not (1 <= len(evidence_raw) <= 64):
        raise LedgerError("PROMOTED ledger must bind 1..64 evidence artifacts")
    evidence: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    for index, row_raw in enumerate(evidence_raw):
        row = exact_object(row_raw, EVIDENCE_KEYS, f"evidence[{index}]")
        identifier = row["id"]
        if (
            not isinstance(identifier, str)
            or not (2 <= len(identifier) <= 128)
            or any(character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for character in identifier)
        ):
            raise LedgerError(f"evidence[{index}].id is invalid")
        if identifier in seen_ids:
            raise LedgerError(f"duplicate evidence id: {identifier}")
        seen_ids.add(identifier)
        if row["status"] != "PASS-SCOPED":
            raise LedgerError(f"evidence[{index}] status must be PASS-SCOPED")
        if row["claimProfile"] != claim_profile:
            raise LedgerError(f"evidence[{index}] claimProfile mismatch")
        if not is_sha256(row["sha256"]):
            raise LedgerError(f"evidence[{index}] sha256 is invalid")
        path = row["path"]
        if not isinstance(path, str) or not path.startswith("/") or path in seen_paths:
            raise LedgerError(f"evidence[{index}] path is invalid or duplicated")
        seen_paths.add(path)
        evidence.append(row)
    if seen_ids != REQUIRED_EVIDENCE_IDS:
        raise LedgerError(
            "PROMOTED ledger evidence ID set mismatch; "
            f"missing={sorted(REQUIRED_EVIDENCE_IDS - seen_ids)}, "
            f"extra={sorted(seen_ids - REQUIRED_EVIDENCE_IDS)}"
        )
    return evidence


def validate_ledger_structure(
    raw: bytes,
    parsed: Any,
    *,
    require_promoted: bool,
    expected_claim_profile: str | None,
    expected_resolved_config_sha256: str | None,
    expected_scoped_claim: str | None,
) -> tuple[dict[str, Any], dict[str, Any] | None, list[dict[str, Any]]]:
    if not raw or len(raw) > MAX_LEDGER_BYTES:
        raise LedgerError(
            f"ledger byte length is outside 1..{MAX_LEDGER_BYTES}"
        )
    ledger = exact_object(parsed, LEDGER_KEYS, "ledger")
    if ledger["schema"] != LEDGER_SCHEMA:
        raise LedgerError("ledger schema mismatch")
    if ledger["status"] not in {"BLOCKED", "PROMOTED"}:
        raise LedgerError("ledger status must be BLOCKED or PROMOTED")
    claim_profile = ledger["claimProfile"]
    if not isinstance(claim_profile, str) or claim_profile != CLAIM_PROFILE:
        raise LedgerError(f"unsupported ledger claimProfile: {claim_profile!r}")
    if expected_claim_profile is not None and claim_profile != expected_claim_profile:
        raise LedgerError("requested claim profile does not match the ledger")
    for key in (
        "scientificPromotionPassed",
        "fullRendererPromotion",
        "wholeRendererPromotionAllowed",
    ):
        if type(ledger[key]) is not bool:
            raise LedgerError(f"ledger {key} must be a JSON boolean")
    if not is_sha256(ledger["allowedResolvedConfigSHA256"]):
        raise LedgerError("ledger allowedResolvedConfigSHA256 is invalid")
    scoped_claim = ledger["scopedAllowedClaim"]
    if not isinstance(scoped_claim, str) or not (1 <= len(scoped_claim) <= 4096):
        raise LedgerError("ledger scopedAllowedClaim is invalid")

    if ledger["status"] == "BLOCKED":
        validate_blocked_ledger(ledger)
        if require_promoted:
            raise LedgerError(
                "scientific certification is CLOSED by the current ledger\n"
                f"blockers: {ledger['scopedAllowedClaim']}"
            )
        return ledger, None, []

    if ledger["scientificPromotionPassed"] is not True:
        raise LedgerError("PROMOTED ledger scientificPromotionPassed must be true")
    if ledger["allowedResolvedConfigSHA256"] == SHA256_ZERO:
        raise LedgerError("PROMOTED ledger resolved-config digest must not be zero")
    # V1 is intentionally a scoped admission.  These two false values prevent
    # a valid scoped signature from being restated as whole-renderer promotion.
    if ledger["fullRendererPromotion"] is not False:
        raise LedgerError("v1 scoped ledger fullRendererPromotion must remain false")
    if ledger["wholeRendererPromotionAllowed"] is not False:
        raise LedgerError(
            "v1 scoped ledger wholeRendererPromotionAllowed must remain false"
        )
    if expected_resolved_config_sha256 is not None:
        if not is_sha256(expected_resolved_config_sha256):
            raise LedgerError("expected resolved-config digest is invalid")
        if ledger["allowedResolvedConfigSHA256"] != expected_resolved_config_sha256:
            raise LedgerError("allowed resolved-config digest does not match")
    if ledger["scopedAllowedClaim"] != SCOPED_ALLOWED_CLAIM:
        raise LedgerError("scoped allowed claim does not match the v1 contract")
    if expected_scoped_claim is not None and scoped_claim != expected_scoped_claim:
        raise LedgerError("scoped allowed claim does not match the runtime contract")
    product = validate_product_structure(ledger["product"])
    evidence = validate_evidence_structure(ledger["evidence"], claim_profile)
    return ledger, product, evidence


def verify_signature(
    ledger_raw: bytes,
    signature_path: Path | None,
    *,
    public_raw_hex: str = PUBLIC_RAW_HEX,
) -> dict[str, Any]:
    if signature_path is None:
        raise LedgerError("PROMOTED ledger requires an Ed25519 signature")
    _, signature_raw = read_json_exact(
        signature_path,
        label="science evidence signature",
        max_bytes=MAX_SIGNATURE_BYTES,
    )
    signature = exact_object(signature_raw, SIGNATURE_KEYS, "signature")
    expected_fixed = {
        "schema": SIGNATURE_SCHEMA,
        "algorithm": ALGORITHM,
        "keyID": KEY_ID,
        "ledgerSHA256": sha256_bytes(ledger_raw),
    }
    for key, expected in expected_fixed.items():
        if signature[key] != expected:
            raise LedgerError(f"signature {key} mismatch")
    try:
        decoded = base64.b64decode(signature["signatureBase64"], validate=True)
    except (TypeError, ValueError, binascii.Error) as error:
        raise LedgerError("signatureBase64 is not strict base64") from error
    if len(decoded) != 64:
        raise LedgerError("signatureBase64 is not a 64-byte Ed25519 signature")

    with tempfile.TemporaryDirectory(prefix="blackhole-science-verify-") as temp_raw:
        temp = Path(temp_raw)
        if (
            len(public_raw_hex) != 64
            or any(character not in "0123456789abcdef" for character in public_raw_hex)
        ):
            raise LedgerError("test/public Ed25519 key encoding is invalid")
        public_der = ED25519_SPKI_PREFIX + bytes.fromhex(public_raw_hex)
        public_pem = temp / "authority_public.pem"
        signature_bin = temp / "signature.bin"
        convert = subprocess.run(
            [
                "openssl",
                "pkey",
                "-pubin",
                "-inform",
                "DER",
                "-outform",
                "PEM",
                "-out",
                str(public_pem),
            ],
            input=public_der,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=False,
            timeout=10,
        )
        if convert.returncode != 0:
            raise LedgerError("OpenSSL could not materialize the pinned public key")
        signature_bin.write_bytes(decoded)
        verified = subprocess.run(
            [
                "openssl",
                "pkeyutl",
                "-verify",
                "-pubin",
                "-inkey",
                str(public_pem),
                "-rawin",
                "-in",
                "/dev/stdin",
                "-sigfile",
                str(signature_bin),
            ],
            input=ledger_raw,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=10,
        )
    if verified.returncode != 0:
        raise LedgerError("Ed25519 signature does not authenticate exact ledger bytes")
    return signature


def validate_product_artifacts(product: dict[str, Any]) -> dict[str, Path]:
    manifest = secure_regular_file(
        product["manifestPath"], label="renderer pair manifest", max_bytes=64 * 1024
    )
    executable = secure_regular_file(
        product["executablePath"], label="renderer executable"
    )
    metallib = secure_regular_file(
        product["metalLibraryPath"], label="renderer Metal library"
    )
    if executable.name != "Blackhole" or not os.access(executable, os.X_OK):
        raise LedgerError("renderer executable must be executable and named Blackhole")
    if manifest.name != "renderer_product_pair_v1.json":
        raise LedgerError("renderer manifest filename mismatch")
    if metallib.name != "default.metallib":
        raise LedgerError("renderer Metal library filename mismatch")
    if not (manifest.parent == executable.parent == metallib.parent):
        raise LedgerError("renderer product triplet is not executable-adjacent")
    expected_hashes = {
        manifest: product["manifestSHA256"],
        executable: product["executableSHA256"],
        metallib: product["metalLibrarySHA256"],
    }
    for path, expected in expected_hashes.items():
        if sha256_file(path) != expected:
            raise LedgerError(f"renderer product hash mismatch: {path.name}")

    _, raw_pair = read_json_exact(
        manifest, label="renderer pair manifest", max_bytes=64 * 1024
    )
    if not isinstance(raw_pair, dict) or raw_pair.get("schema") != PAIR_SCHEMA:
        raise LedgerError("renderer pair manifest schema mismatch")
    expected_pair = {
        "executableFileName": executable.name,
        "executableSHA256": product["executableSHA256"],
        "metalLibraryFileName": metallib.name,
        "metalLibrarySHA256": product["metalLibrarySHA256"],
        "metalLibraryLoadPolicy": product["metalLibraryLoadPolicy"],
        "productPairPolicy": product["productPairPolicy"],
        "metalMathMode": product["metalMathMode"],
        "sourceSelection": product["sourceSelection"],
        "sourceFileCount": product["sourceFileCount"],
        "sourceAggregateSHA256": product["sourceAggregateSHA256"],
    }
    for key, expected in expected_pair.items():
        if raw_pair.get(key) != expected:
            raise LedgerError(f"renderer pair manifest {key} mismatch")
    return {
        "manifest": manifest,
        "executable": executable,
        "metallib": metallib,
    }


def current_source_ledger(root: Path) -> tuple[int, str]:
    root = root.resolve()
    file_list = secure_regular_file(
        root / "scripts/renderer_product_pair_inputs.xcfilelist",
        label="renderer source input list",
        max_bytes=1024 * 1024,
    )
    entries = file_list.read_text(encoding="utf-8").splitlines()
    if not entries or any(not entry for entry in entries):
        raise LedgerError("renderer source input list is empty or contains blanks")
    if entries != sorted(entries) or len(entries) != len(set(entries)):
        raise LedgerError("renderer source input list is not sorted and unique")
    prefix = "$(SRCROOT)/"
    aggregate = hashlib.sha256()
    for entry in entries:
        if not entry.startswith(prefix):
            raise LedgerError(f"renderer source entry is outside SRCROOT: {entry}")
        relative = entry[len(prefix) :]
        if ".." in Path(relative).parts:
            raise LedgerError(f"renderer source entry contains traversal: {relative}")
        path = secure_regular_file(root / relative, label=f"renderer source {relative}")
        if root not in path.resolve().parents:
            raise LedgerError(f"renderer source resolves outside root: {relative}")
        digest = sha256_file(path)
        aggregate.update(relative.encode("utf-8"))
        aggregate.update(b"\0")
        aggregate.update(digest.encode("ascii"))
        aggregate.update(b"\0")
        aggregate.update(str(path.stat().st_size).encode("ascii"))
        aggregate.update(b"\n")
    return len(entries), aggregate.hexdigest()


def content_addressed_artifact(
    *,
    authority_store: Path,
    collection: str,
    raw_path: Any,
    digest: Any,
    label: str,
) -> Path:
    if not is_sha256(digest):
        raise LedgerError(f"{label} digest is not lowercase SHA-256")
    if not isinstance(raw_path, str):
        raise LedgerError(f"{label} path must be a string")
    expected = authority_store / collection / digest
    if Path(raw_path) != expected:
        raise LedgerError(
            f"{label} is outside the content-addressed {collection} store"
        )
    path = secure_regular_file(
        raw_path,
        label=label,
        max_bytes=MAX_EVIDENCE_BYTES,
    )
    if sha256_file(path) != digest:
        raise LedgerError(f"{label} hash mismatch")
    return path


def validate_nonempty_mapping(value: Any, *, label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or not (1 <= len(value) <= 256):
        raise LedgerError(f"{label} must be a nonempty bounded object")
    for key, item in value.items():
        if not isinstance(key, str) or not key or len(key) > 256:
            raise LedgerError(f"{label} contains an invalid key")
        if isinstance(item, float) and not math.isfinite(item):
            raise LedgerError(f"{label}.{key} is non-finite")
    return value


def validate_bindings(
    bindings_raw: Any,
    *,
    product: dict[str, Any],
    resolved_config_sha256: str,
    label: str,
) -> dict[str, Any]:
    bindings = exact_object(bindings_raw, BINDING_KEYS, label)
    expected = {
        "manifestSHA256": product["manifestSHA256"],
        "executableSHA256": product["executableSHA256"],
        "metalLibrarySHA256": product["metalLibrarySHA256"],
        "sourceAggregateSHA256": product["sourceAggregateSHA256"],
        "resolvedConfigSHA256": resolved_config_sha256,
    }
    if bindings != expected:
        raise LedgerError(f"{label} does not bind the promoted product/config")
    return bindings


def validate_mutation_controls(
    controls_raw: Any,
    *,
    expected_ids: set[str],
    label: str,
) -> list[dict[str, Any]]:
    if not isinstance(controls_raw, list) or not (
        1 <= len(controls_raw) <= 64
    ):
        raise LedgerError(f"{label} must contain 1..64 controls")
    controls: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(controls_raw):
        row = exact_object(raw, MUTATION_KEYS, f"{label}[{index}]")
        identifier = row["id"]
        if (
            not isinstance(identifier, str)
            or not identifier
            or len(identifier) > 128
            or any(
                character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
                for character in identifier
            )
            or identifier in seen
        ):
            raise LedgerError(f"{label}[{index}] id is invalid or duplicated")
        if row["status"] != "REJECTED":
            raise LedgerError(f"{label}[{index}] status must be REJECTED")
        seen.add(identifier)
        controls.append(row)
    if seen != expected_ids:
        raise LedgerError(
            f"{label} ID set mismatch; missing={sorted(expected_ids - seen)}, "
            f"extra={sorted(seen - expected_ids)}"
        )
    return controls


def validate_validator_invocation(
    command_raw: Any,
    *,
    validator_path: Path,
    report_path: Path,
    label: str,
) -> list[str]:
    command = exact_object(command_raw, COMMAND_KEYS, label)
    argv = command["argv"]
    if not isinstance(argv, list) or not (2 <= len(argv) <= 512):
        raise LedgerError(f"{label}.argv must contain 2..512 strings")
    if any(
        not isinstance(argument, str)
        or not argument
        or len(argument) > 4096
        or "\x00" in argument
        for argument in argv
    ):
        raise LedgerError(f"{label}.argv contains an invalid argument")
    direct = argv[0] == str(validator_path)
    python = (
        Path(argv[0]).is_absolute()
        and Path(argv[0]).name
        in {
            "python",
            "python3",
            "python3.11",
            "python3.12",
            "python3.13",
            "python3.14",
        }
        and argv[1] == str(validator_path)
    )
    if not (direct or python):
        raise LedgerError(f"{label}.argv does not invoke the exact validator")
    report_flag_positions = [
        index
        for index, argument in enumerate(argv[:-1])
        if argument == "--science-evidence-report-out"
    ]
    if (
        len(report_flag_positions) != 1
        or argv[report_flag_positions[0] + 1] != str(report_path)
    ):
        raise LedgerError(
            f"{label}.argv must bind the exact report with "
            "--science-evidence-report-out"
        )
    if type(command["exitCode"]) is not int or command["exitCode"] != 0:
        raise LedgerError(f"{label}.exitCode must be integer zero")
    cwd = command["cwd"]
    if not isinstance(cwd, str):
        raise LedgerError(f"{label}.cwd must be a string")
    secure_authority_directory(Path(cwd), label=f"{label}.cwd")
    return argv


def reexecute_evidence_validator(
    *,
    argv: list[str],
    validator_path: Path,
    expected_report_path: Path,
    evidence_id: str,
) -> None:
    """Fail closed until reproducible validator execution is fully specified.

    Recorded argv/exitCode is metadata, never execution authority.  A safe
    positive implementation must stage the byte-verified validator plus every
    declared input/dependency in a content-addressed execution root, use an
    ID-specific argv schema, pin the interpreter/toolchain by digest, clear
    caller-controlled PATH/DEVELOPER_DIR/SDKROOT, create a nonexistent report
    path in a mode-0700 work directory, and compare the generated exact bytes.
    The existing validators do not meet that contract.
    """

    del argv, validator_path, expected_report_path, evidence_id
    raise LedgerError(EVIDENCE_SIGNING_BLOCKER)


def validate_evidence_report(
    *,
    report_path: Path,
    report_reference: dict[str, Any],
    evidence_id: str,
    validator_version: str,
    product: dict[str, Any],
    resolved_config_sha256: str,
    envelope_acceptance: dict[str, Any],
    envelope_mutations: list[dict[str, Any]],
) -> None:
    _, report_raw = read_json_exact(
        report_path,
        label=f"evidence {evidence_id} semantic report",
        max_bytes=MAX_EVIDENCE_BYTES,
    )
    report = exact_object(
        report_raw,
        EVIDENCE_REPORT_KEYS,
        f"evidence {evidence_id} semantic report",
    )
    fixed = {
        "schema": EVIDENCE_REPORT_SCHEMA,
        "evidenceID": evidence_id,
        "supportedEvidenceValidatorVersion": validator_version,
        "claimProfile": CLAIM_PROFILE,
        "status": "PASS-SCOPED",
        "evidencePromotionPassed": True,
        "scientificPromotionPassed": False,
        "fullRendererPromotion": False,
        "wholeRendererPromotionAllowed": False,
    }
    for key, expected in fixed.items():
        if report[key] != expected:
            # This intentionally rejects legacy reports such as
            # nt1_matched_observer_spectrum_benchmark_v2 whose own semantics
            # say PASS-SCOPED / FAIL-PROMOTION and which does not declare the
            # versioned evidencePromotionPassed predicate.
            raise LedgerError(
                f"evidence {evidence_id} report {key} does not pass the "
                "supported scoped-promotion predicate"
            )
    validate_bindings(
        report["bindings"],
        product=product,
        resolved_config_sha256=resolved_config_sha256,
        label=f"evidence {evidence_id} report bindings",
    )
    gates = report["gates"]
    expected_gates = EVIDENCE_REPORT_GATES_BY_ID[evidence_id]
    if (
        not isinstance(gates, dict)
        or set(gates) != expected_gates
        or any(type(value) is not bool or value is not True for value in gates.values())
    ):
        raise LedgerError(
            f"evidence {evidence_id} report gate set must be exactly "
            f"{sorted(expected_gates)} and all true"
        )
    thresholds = validate_nonempty_mapping(
        report["thresholds"],
        label=f"evidence {evidence_id} report thresholds",
    )
    results = validate_nonempty_mapping(
        report["results"],
        label=f"evidence {evidence_id} report results",
    )
    if (
        thresholds != envelope_acceptance["thresholds"]
        or results != envelope_acceptance["results"]
    ):
        raise LedgerError(
            f"evidence {evidence_id} report and envelope acceptance differ"
        )
    report_mutations = validate_mutation_controls(
        report["mutationControls"],
        expected_ids=EVIDENCE_MUTATIONS_BY_ID[evidence_id],
        label=f"evidence {evidence_id} report mutationControls",
    )
    if report_mutations != envelope_mutations:
        raise LedgerError(
            f"evidence {evidence_id} report and envelope mutations differ"
        )
    if report_reference["schema"] != report["schema"]:
        raise LedgerError(f"evidence {evidence_id} report schema reference mismatch")
    if report_reference["status"] != report["status"]:
        raise LedgerError(f"evidence {evidence_id} report status reference mismatch")


def validate_evidence_envelope(
    *,
    row: dict[str, Any],
    envelope_path: Path,
    authority_store: Path,
    product: dict[str, Any],
    resolved_config_sha256: str,
    reexecute_validator: bool,
) -> list[Path]:
    _, raw = read_json_exact(
        envelope_path,
        label=f"evidence {row['id']} envelope",
        max_bytes=MAX_EVIDENCE_BYTES,
    )
    envelope = exact_object(
        raw, EVIDENCE_ENVELOPE_KEYS, f"evidence {row['id']} envelope"
    )
    evidence_id = row["id"]
    expected_validator_name, expected_validator_version = (
        EVIDENCE_VALIDATOR_BY_ID[evidence_id]
    )
    fixed = {
        "schema": EVIDENCE_ENVELOPE_SCHEMA,
        "evidenceID": evidence_id,
        "evidenceType": EVIDENCE_TYPE_BY_ID[evidence_id],
        "supportedEvidenceValidatorVersion": expected_validator_version,
        "claimProfile": row["claimProfile"],
        "status": row["status"],
        "scientificPromotionGranted": False,
    }
    for key, expected in fixed.items():
        if envelope[key] != expected:
            raise LedgerError(
                f"evidence {evidence_id} envelope {key} mismatch"
            )

    validator = exact_object(
        envelope["validator"], VALIDATOR_KEYS, f"evidence {evidence_id} validator"
    )
    if (
        validator["name"] != expected_validator_name
        or validator["version"] != expected_validator_version
        or validator["version"] != envelope["supportedEvidenceValidatorVersion"]
    ):
        raise LedgerError(
            f"evidence {evidence_id} validator name/version is unsupported"
        )
    validator_path = content_addressed_artifact(
        authority_store=authority_store,
        collection="validators",
        raw_path=validator["artifactPath"],
        digest=validator["artifactSHA256"],
        label=f"evidence {evidence_id} validator artifact",
    )
    reviewed_validator = secure_regular_file(
        ROOT / "scripts" / expected_validator_name,
        label=f"reviewed validator {expected_validator_name}",
        max_bytes=MAX_EVIDENCE_BYTES,
    )
    if sha256_file(reviewed_validator) != validator["artifactSHA256"]:
        raise LedgerError(
            f"evidence {evidence_id} validator artifact is not the reviewed "
            f"repository {expected_validator_name}"
        )

    bindings = validate_bindings(
        envelope["bindings"],
        product=product,
        resolved_config_sha256=resolved_config_sha256,
        label=f"evidence {evidence_id} bindings",
    )
    comparator = exact_object(
        envelope["comparator"],
        COMPARATOR_KEYS,
        f"evidence {evidence_id} comparator",
    )
    for field in ("name", "revision"):
        if (
            not isinstance(comparator[field], str)
            or not comparator[field]
            or len(comparator[field]) > 256
        ):
            raise LedgerError(
                f"evidence {evidence_id} comparator {field} is invalid"
            )
    if comparator["family"] != EVIDENCE_COMPARATOR_FAMILY_BY_ID[evidence_id]:
        raise LedgerError(
            f"evidence {evidence_id} comparator family mismatch"
        )
    if (
        not isinstance(comparator["sourceURL"], str)
        or not comparator["sourceURL"].startswith("https://")
        or len(comparator["sourceURL"]) > 2048
    ):
        raise LedgerError(f"evidence {evidence_id} comparator sourceURL is invalid")
    comparator_path = content_addressed_artifact(
        authority_store=authority_store,
        collection="comparators",
        raw_path=comparator["artifactPath"],
        digest=comparator["artifactSHA256"],
        label=f"evidence {evidence_id} comparator artifact",
    )

    acceptance = exact_object(
        envelope["acceptance"],
        ACCEPTANCE_KEYS,
        f"evidence {evidence_id} acceptance",
    )
    if type(acceptance["allPassed"]) is not bool or acceptance["allPassed"] is not True:
        raise LedgerError(f"evidence {evidence_id} acceptance must pass")
    validate_nonempty_mapping(
        acceptance["thresholds"],
        label=f"evidence {evidence_id} acceptance thresholds",
    )
    validate_nonempty_mapping(
        acceptance["results"],
        label=f"evidence {evidence_id} acceptance results",
    )
    mutations = validate_mutation_controls(
        envelope["mutationControls"],
        expected_ids=EVIDENCE_MUTATIONS_BY_ID[evidence_id],
        label=f"evidence {evidence_id} mutationControls",
    )

    report_reference = exact_object(
        envelope["report"],
        REPORT_REFERENCE_KEYS,
        f"evidence {evidence_id} report reference",
    )
    if (
        report_reference["schema"] != EVIDENCE_REPORT_SCHEMA
        or report_reference["status"] != "PASS-SCOPED"
    ):
        raise LedgerError(
            f"evidence {evidence_id} report reference is not a supported "
            "PASS-SCOPED evidence report"
        )
    report_path = content_addressed_artifact(
        authority_store=authority_store,
        collection="reports",
        raw_path=report_reference["path"],
        digest=report_reference["sha256"],
        label=f"evidence {evidence_id} report artifact",
    )
    validator_argv = validate_validator_invocation(
        envelope["command"],
        validator_path=validator_path,
        report_path=report_path,
        label=f"evidence {evidence_id} command",
    )
    validate_evidence_report(
        report_path=report_path,
        report_reference=report_reference,
        evidence_id=evidence_id,
        validator_version=expected_validator_version,
        product=product,
        resolved_config_sha256=resolved_config_sha256,
        envelope_acceptance=acceptance,
        envelope_mutations=mutations,
    )
    if reexecute_validator:
        reexecute_evidence_validator(
            argv=validator_argv,
            validator_path=validator_path,
            expected_report_path=report_path,
            evidence_id=evidence_id,
        )
    # Returning bindings prevents a future refactor from silently validating
    # an envelope against a different product/config while still parsing it.
    if bindings["resolvedConfigSHA256"] != resolved_config_sha256:
        raise LedgerError(f"evidence {evidence_id} resolved-config binding changed")
    return [envelope_path, validator_path, comparator_path, report_path]


def validate_evidence_artifacts(
    evidence: list[dict[str, Any]],
    authority_store: Path,
    product: dict[str, Any],
    resolved_config_sha256: str,
    *,
    reexecute_validators: bool = False,
) -> list[Path]:
    paths: list[Path] = []
    all_artifacts: dict[Path, int] = {}
    for row in evidence:
        envelope_path = content_addressed_artifact(
            authority_store=authority_store,
            collection="evidence",
            raw_path=row["path"],
            digest=row["sha256"],
            label=f"evidence {row['id']} envelope",
        )
        row_paths = validate_evidence_envelope(
            row=row,
            envelope_path=envelope_path,
            authority_store=authority_store,
            product=product,
            resolved_config_sha256=resolved_config_sha256,
            reexecute_validator=reexecute_validators,
        )
        paths.append(envelope_path)
        for path in row_paths:
            all_artifacts.setdefault(path, path.stat().st_size)
    total_bytes = sum(all_artifacts.values())
    if total_bytes > MAX_EVIDENCE_TOTAL_BYTES:
        raise LedgerError(
            "promotion evidence plus validator/comparator/report artifacts "
            "exceeds the 512 MiB total limit"
        )
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--ledger")
    source.add_argument("--default", action="store_true")
    parser.add_argument("--signature")
    parser.add_argument("--claim-profile")
    parser.add_argument("--require-promoted", action="store_true")
    parser.add_argument("--verify-artifacts", action="store_true")
    parser.add_argument("--source-root")
    parser.add_argument(
        "--authority-store",
        help=(
            "test/authority validation root; the renderer wrapper intentionally "
            "uses the fixed per-user v1 store"
        ),
    )
    parser.add_argument("--expected-resolved-config-sha256")
    parser.add_argument("--expected-scoped-claim")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        authority_store = validate_store_root(args.authority_store)
        pinned_default_hash: str | None = None
        if args.default:
            ledger_path, default_signature, pinned_default_hash = resolve_default_paths(
                authority_store
            )
            if args.signature is not None:
                raise LedgerError("--default forbids a custom --signature")
            signature_path = default_signature
        else:
            ledger_path = secure_regular_file(
                args.ledger,
                label="promotion ledger",
                max_bytes=MAX_LEDGER_BYTES,
            )
            signature_path = (
                secure_regular_file(
                    args.signature,
                    label="science evidence signature",
                    max_bytes=MAX_SIGNATURE_BYTES,
                )
                if args.signature is not None
                else None
            )

        ledger_raw, ledger_json = read_json_exact(
            ledger_path,
            label="promotion ledger",
            max_bytes=MAX_LEDGER_BYTES,
        )
        ledger_digest = sha256_bytes(ledger_raw)
        # The tracked BLOCKED fallback is intentionally readable in-repository
        # so a fresh checkout can explain why certification is closed.  Every
        # PROMOTED ledger and signature, including explicitly selected ones,
        # must live under the content-addressed authority store.
        if isinstance(ledger_json, dict) and ledger_json.get("status") == "PROMOTED":
            validate_authority_store_layout(
                authority_store, include_artifact_dirs=args.verify_artifacts
            )
            expected_ledger_path = (
                authority_store / "ledgers" / f"{ledger_digest}.json"
            )
            if ledger_path != expected_ledger_path:
                raise LedgerError(
                    "PROMOTED ledger is outside the content-addressed authority store"
                )
            if signature_path is None:
                raise LedgerError("PROMOTED ledger requires a signature path")
            signature_digest = sha256_file(signature_path)
            expected_signature_path = (
                authority_store / "signatures" / f"{signature_digest}.json"
            )
            if signature_path != expected_signature_path:
                raise LedgerError(
                    "PROMOTED signature is outside the content-addressed authority store"
                )
        ledger, product, evidence = validate_ledger_structure(
            ledger_raw,
            ledger_json,
            require_promoted=args.require_promoted,
            expected_claim_profile=args.claim_profile,
            expected_resolved_config_sha256=args.expected_resolved_config_sha256,
            expected_scoped_claim=args.expected_scoped_claim,
        )
        signature: dict[str, Any] | None = None
        product_paths: dict[str, Path] = {}
        evidence_paths: list[Path] = []
        if ledger["status"] == "PROMOTED":
            signature = verify_signature(ledger_raw, signature_path)
            if args.verify_artifacts:
                assert product is not None
                product_paths = validate_product_artifacts(product)
                evidence_paths = validate_evidence_artifacts(
                    evidence,
                    authority_store,
                    product,
                    ledger["allowedResolvedConfigSHA256"],
                )
                if args.source_root is not None:
                    source_root = Path(args.source_root)
                    if not source_root.is_absolute() or ".." in source_root.parts:
                        raise LedgerError(
                            "source root must be an absolute traversal-free path"
                        )
                    source_count, source_hash = current_source_ledger(source_root)
                    if (
                        source_count != product["sourceFileCount"]
                        or source_hash != product["sourceAggregateSHA256"]
                    ):
                        raise LedgerError(
                            "current renderer source ledger does not match promoted product"
                        )

        report = {
            "schema": "blackhole-scientific-promotion-validation-v1",
            "valid": True,
            "admissible": ledger["status"] == "PROMOTED",
            "status": ledger["status"],
            "claimProfile": ledger["claimProfile"],
            "scientificPromotionPassed": ledger["scientificPromotionPassed"],
            "fullRendererPromotion": ledger["fullRendererPromotion"],
            "wholeRendererPromotionAllowed": ledger[
                "wholeRendererPromotionAllowed"
            ],
            "ledgerPath": str(ledger_path),
            "ledgerSHA256": ledger_digest,
            "signaturePath": str(signature_path) if signature_path else None,
            "keyID": signature["keyID"] if signature else None,
            "productExecutablePath": (
                str(product_paths.get("executable") or product["executablePath"])
                if product is not None
                else None
            ),
            "evidenceCount": len(evidence_paths if args.verify_artifacts else evidence),
            "defaultPinnedLedgerSHA256": pinned_default_hash,
            "scopeNote": (
                "Scoped structural admission only; never whole-renderer promotion."
                if ledger["status"] == "PROMOTED"
                else ledger["scopedAllowedClaim"]
            ),
        }
        if args.json:
            print(json.dumps(report, sort_keys=True, separators=(",", ":")))
        else:
            print(f"status={report['status']}")
            print(f"claimProfile={report['claimProfile']}")
            print(f"ledgerSHA256={report['ledgerSHA256']}")
            print(f"admissible={str(report['admissible']).lower()}")
            print(report["scopeNote"])
        return 0
    except (LedgerError, OSError, subprocess.SubprocessError) as error:
        if args.json:
            print(
                json.dumps(
                    {
                        "schema": "blackhole-scientific-promotion-validation-v1",
                        "valid": False,
                        "admissible": False,
                        "error": str(error),
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
        else:
            print(f"error: {error}", file=os.sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
