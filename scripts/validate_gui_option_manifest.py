#!/usr/bin/env python3
"""Validate the GUI option manifest against CLI/docs contracts."""

from __future__ import annotations

import json
from pathlib import Path

from gargantua_gui_contract import (
    MANIFEST,
    REQUIRED_INTENTS,
    REQUIRED_SCIENCE_CERTIFICATIONS,
    REQUIRED_SOURCE_IDS,
    VALID_CERTIFICATION_ADMISSION_STATUS,
    VALID_STATUS,
    intrinsic_source_realism_profile,
    launcher_sources_text,
)

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    failures: list[str] = []
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    docs = (ROOT / "docs" / "source_models.md").read_text(encoding="utf-8")
    launcher = launcher_sources_text()
    run_pipeline = (ROOT / "Blackhole" / "run_pipeline.sh").read_text(encoding="utf-8")
    launcher_models = (
        ROOT / "tools" / "GargantuaLauncher" / "LauncherModels.swift"
    ).read_text(encoding="utf-8")

    if manifest.get("schemaVersion") != 1:
        failures.append("schemaVersion must be 1")

    sources = manifest.get("sourceModels", [])
    intents = manifest.get("renderIntents", [])
    certifications = manifest.get("scienceCertifications", [])
    source_by_id = {row.get("id"): row for row in sources}
    intent_ids = {row.get("id") for row in intents}
    certification_by_id = {row.get("id"): row for row in certifications}
    status_counts = {status: 0 for status in VALID_STATUS}

    for source_id in REQUIRED_SOURCE_IDS:
        if source_id not in source_by_id:
            failures.append(f"manifest missing source {source_id}")

    for intent_id in REQUIRED_INTENTS:
        if intent_id not in intent_ids:
            failures.append(f"manifest missing render intent {intent_id}")

    for certification_id in REQUIRED_SCIENCE_CERTIFICATIONS:
        if certification_id not in certification_by_id:
            failures.append(f"manifest missing science certification {certification_id}")
        if certification_id in intent_ids:
            failures.append(
                f"{certification_id}: science certification must not be a camera render intent"
            )

    for row in certifications:
        certification_id = row.get("id", "")
        if row.get("admissionStatus") not in VALID_CERTIFICATION_ADMISSION_STATUS:
            failures.append(
                f"{certification_id}: invalid certification admissionStatus "
                f"{row.get('admissionStatus')!r}"
            )
        if not isinstance(row.get("ledgerStatus"), str) or not row.get("ledgerStatus"):
            failures.append(f"{certification_id}: missing explicit ledgerStatus")
        if not isinstance(row.get("summary"), str) or not row.get("summary"):
            failures.append(f"{certification_id}: missing certification summary")

    certification_off = certification_by_id.get("off", {})
    if certification_off.get("admissionStatus") != "not-requested":
        failures.append("science certification off must mean not-requested")
    if certification_off.get("ledgerStatus") != "NOT_REQUESTED":
        failures.append("science certification off must not claim a ledger result")

    paper_grade = certification_by_id.get("paper-grade-scoped", {})
    paper_disclosure = " ".join(
        str(paper_grade.get(key, ""))
        for key in ("title", "summary", "blocker")
    ).lower()
    if paper_grade.get("admissionStatus") != "blocked":
        failures.append("paper-grade-scoped must currently fail closed")
    if paper_grade.get("ledgerStatus") != "BLOCKED":
        failures.append("paper-grade-scoped must expose promotion-ledger BLOCKED status")
    for token in (
        "fail-closed",
        "scientific-promotion ledger",
        "no scoped claim",
        "neither preview nor final",
        "previewrelease",
        "non-evidentiary",
    ):
        if token not in paper_disclosure:
            failures.append(
                f"paper-grade-scoped missing blocker disclosure {token!r}"
            )

    for row in sources:
        source_id = row.get("id", "")
        status = row.get("status", "")
        args = row.get("args", [])
        if status not in VALID_STATUS:
            failures.append(f"{source_id}: invalid status {status!r}")
        else:
            status_counts[status] += 1
        if not isinstance(args, list) or not args:
            failures.append(f"{source_id}: args must be a non-empty list")
        if row.get("requiresDiskHDF5"):
            default_hdf5 = row.get("defaultDiskHDF5", "")
            if not isinstance(default_hdf5, str) or not default_hdf5:
                failures.append(f"{source_id}: requiresDiskHDF5 sources must define defaultDiskHDF5")
            if status not in {"diagnostic", "production-candidate", "surrogate", "legacy"}:
                failures.append(f"{source_id}: HDF5-backed source must be diagnostic, production-candidate, surrogate, or legacy")
        if source_id.startswith("legacy-"):
            if "--disk-model" not in args and "--science-regime" not in args:
                failures.append(f"{source_id}: legacy source must use --disk-model or --science-regime")
            if status != "legacy":
                failures.append(f"{source_id}: legacy source must have legacy status")
            if "--science-regime" in args:
                idx = args.index("--science-regime")
                if idx + 1 >= len(args) or args[idx + 1] != source_id:
                    failures.append(f"{source_id}: legacy science-regime source must pass --science-regime {source_id}")
                if source_id not in run_pipeline:
                    failures.append(f"{source_id}: missing from run_pipeline.sh")
        else:
            if args[:2] != ["--source-model", source_id]:
                failures.append(f"{source_id}: public source args must start with --source-model <id>")
            if intrinsic_source_realism_profile(row) is None:
                failures.append(f"{source_id}: public source must declare intrinsicRealismProfile")
            if source_id not in docs:
                failures.append(f"{source_id}: missing from docs/source_models.md")
            if source_id not in run_pipeline:
                failures.append(f"{source_id}: missing from run_pipeline.sh")
            if status == "legacy":
                failures.append(f"{source_id}: non-legacy source cannot have legacy status")
        if status == "legacy" and intrinsic_source_realism_profile(row) is not None:
            failures.append(f"{source_id}: legacy source must not declare intrinsicRealismProfile")

    for source_id in (
        "cinematic-physical-disk-v1",
        "physics-constrained-cinematic-disk-v1",
    ):
        row = source_by_id.get(source_id, {})
        disclosure = f"{row.get('title', '')} {row.get('summary', '')}".lower()
        if row.get("status") != "surrogate":
            failures.append(f"{source_id}: profile-6 cinematic source must be labeled surrogate")
        for token in ("surrogate", "non-bolometric", "not a scientific disk solution"):
            if token not in disclosure:
                failures.append(f"{source_id}: missing honesty disclosure {token!r}")

    surrogate_disclosures = {
        "slim-disk-visible-v1": (
            "parametric slim-inspired",
            "surrogate",
            "not a solved slim-disk",
        ),
        "volumetric-visible-disk-v1": (
            "analytic lte-gray",
            "surrogate",
            "not evolved mri",
            "slow-light",
        ),
    }
    for source_id, tokens in surrogate_disclosures.items():
        row = source_by_id.get(source_id, {})
        disclosure = f"{row.get('title', '')} {row.get('summary', '')}".lower()
        if row.get("status") != "surrogate":
            failures.append(f"{source_id}: source must be labeled surrogate")
        for token in tokens:
            if token not in disclosure:
                failures.append(f"{source_id}: missing honesty disclosure {token!r}")

    raw_intent = next((row for row in intents if row.get("id") == "raw-like"), {})
    if "does not promote" not in raw_intent.get("summary", "").lower():
        failures.append("raw-like intent must state that presentation does not promote the source model")

    if status_counts["recommended"] < 1:
        failures.append("manifest must expose at least one recommended source")
    if status_counts["legacy"] < 1:
        failures.append("manifest must preserve at least one legacy reproduction source")
    if status_counts["surrogate"] < 1 and status_counts["diagnostic"] < 1:
        failures.append("manifest must expose at least one clearly labeled diagnostic/surrogate source")

    canonical = source_by_id.get("canonical-visible-disk-v1")
    if canonical:
        fallback_start = launcher_models.find("private static let fallback")
        canonical_start = launcher_models.find(
            'id: "canonical-visible-disk-v1"',
            fallback_start,
        )
        canonical_end = launcher_models.find("SourceModelOption(", canonical_start + 1)
        fallback_block = launcher_models[canonical_start:canonical_end]
        expected_status = f'status: "{canonical.get("status", "")}"'
        expected_title = f'title: "{canonical.get("title", "")}"'
        expected_summary = f'summary: "{canonical.get("summary", "")}"'
        if canonical_start < 0 or expected_status not in fallback_block:
            failures.append("fallback canonical status must match the manifest")
        if canonical_start < 0 or expected_title not in fallback_block:
            failures.append("fallback canonical title must match the manifest")
        if canonical_start < 0 or expected_summary not in fallback_block:
            failures.append("fallback canonical summary must match the manifest's surrogate disclosure")
        if "Recommended scientific visible-disk baseline" in fallback_block:
            failures.append("fallback canonical must not claim scientific-reference status")

    for token in [
        "gui_option_manifest_v1.json",
        "JSONDecoder",
        "manifestSearchPaths",
        "Section(\"Recommended\")",
        "Section(\"Diagnostics\")",
        "Section(\"Legacy\")",
        "isCameraAdjustmentEnabled",
        "Science Certification (independent)",
        "scienceCertificationID",
        "paper-grade-scoped",
        "recommended or production-candidate never confer scientific certification",
        "requiresDiskHDF5",
        "intrinsicRealismProfile",
        "--disk-hdf5",
    ]:
        if token not in launcher:
            failures.append(f"GargantuaLauncher.swift missing manifest token {token}")

    if failures:
        print("\n".join(failures))
        raise SystemExit(1)

    print("GUI option manifest validation passed")


if __name__ == "__main__":
    main()
