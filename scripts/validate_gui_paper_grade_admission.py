#!/usr/bin/env python3
"""Adversarial GUI science-certification and render-intent admission matrix.

The camera presentation axis and science-certification axis are independent.
The tracked scientific-promotion ledger is BLOCKED and currently admits no
scoped claim, so a paper-grade request must produce no final or preview argv
for every source. Unknown presentation or
certification values must also fail closed instead of falling back to a
camera-rendered command.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from gargantua_gui_contract import load_manifest


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_gui_paper_grade_admission.json")
WORK = Path(
    tempfile.mkdtemp(prefix="bh_gui_paper_grade_admission_", dir="/private/tmp")
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_and_run_harness() -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    harness = WORK / "PaperGradeAdmissionHarness.swift"
    binary = WORK / "paper_grade_admission_harness"
    harness.write_text(
        r'''
import Foundation

@main
struct PaperGradeAdmissionHarness {
    static func inputs(
        source: SourceModelOption,
        intent: String,
        certification: String
    ) -> RenderCommandInputs {
        RenderCommandInputs(
            source: source,
            blackHoleMetric: .kerr,
            spin: 0.6,
            observerMode: .camera,
            renderIntentID: intent,
            quality: .preview,
            aspect: .custom,
            customWidth: 64,
            customHeight: 64,
            outputWidth: 64,
            outputHeight: 64,
            ssaa: .one,
            noBuild: false,
            rayBundleMode: .off,
            rayBundleJacobianStrength: 1.0,
            rayBundleFootprintClamp: 1.0,
            useCustomCamera: false,
            camX: 0.0,
            camY: -30.0,
            camZ: 12.0,
            fov: 32.0,
            roll: 0.0,
            exposureProgram: .manual,
            exposureEV: 0.0,
            enableColorGrade: false,
            allowExperimentalCinematicControls: false,
            enableCinematicEffects: false,
            enableDepthOfField: false,
            flareStrength: 0.0,
            diffractionStrength: 0.0,
            fNumber: 4.0,
            iso: 100.0,
            shutter: "1/60",
            focusDepth: 20.0,
            motionBlurSamples: 1,
            motionBlurTimeLapse: 0.0,
            cameraPhotonNoise: .off,
            cameraPhotonScale: 1.0,
            psfSigma: 0.0,
            readNoise: 0.0,
            shotNoise: 0.0,
            eyePhotometric: .off,
            useEyeND: false,
            eyeND: 0.0,
            useEyeAdaptation: false,
            eyeAdaptation: 0.0,
            diskHDF5Path: "",
            outputPath: "/private/tmp/paper_grade_gate.png",
            taaSamples: 1,
            scienceCertificationID: certification
        )
    }

    static func row(
        source: SourceModelOption,
        kind: String,
        intent: String,
        certification: String
    ) -> [String: Any] {
        let value = inputs(
            source: source,
            intent: intent,
            certification: certification
        )
        let plan = kind == "preview"
            ? RenderCommandPlanner.previewPlan(
                for: value,
                width: 64,
                height: 64,
                output: "/private/tmp/paper_grade_preview.ppm"
            )
            : RenderCommandPlanner.plan(for: value)
        return [
            "source": source.id,
            "kind": kind,
            "intent": intent,
            "certification": certification,
            "args": plan.arguments,
            "admissionError": plan.admissionError.map { $0 as Any } ?? NSNull(),
            "commandPreview": plan.commandPreview,
        ]
    }

    static func main() throws {
        let manifest = LauncherOptionsManifest.load()
        var paperRows: [[String: Any]] = []
        var unknownIntentRows: [[String: Any]] = []
        for source in manifest.sourceModels {
            for kind in ["final", "preview"] {
                for intent in ["raw-like", "rendered", "cinematic"] {
                    paperRows.append(row(
                        source: source,
                        kind: kind,
                        intent: intent,
                        certification: "paper-grade-scoped"
                    ))
                }
                unknownIntentRows.append(row(
                    source: source,
                    kind: kind,
                    intent: "future-camera-output",
                    certification: "off"
                ))
            }
        }

        guard let positiveSource = manifest.sourceModels.first(where: {
            $0.id == "thin-disk-visible-reference"
        }) else {
            throw NSError(
                domain: "PaperGradeAdmissionHarness",
                code: 1,
                userInfo: [NSLocalizedDescriptionKey: "missing positive source"]
            )
        }
        var positiveRows: [[String: Any]] = []
        for intent in ["raw-like", "rendered", "cinematic"] {
            for kind in ["final", "preview"] {
                positiveRows.append(row(
                    source: positiveSource,
                    kind: kind,
                    intent: intent,
                    certification: "off"
                ))
            }
        }
        let unknownCertificationRows = [
            row(
                source: positiveSource,
                kind: "final",
                intent: "rendered",
                certification: "future-certification"
            ),
            row(
                source: positiveSource,
                kind: "preview",
                intent: "rendered",
                certification: "future-certification"
            ),
        ]

        let payload: [String: Any] = [
            "paperRows": paperRows,
            "unknownIntentRows": unknownIntentRows,
            "unknownCertificationRows": unknownCertificationRows,
            "positiveRows": positiveRows,
        ]
        let data = try JSONSerialization.data(
            withJSONObject: payload,
            options: [.prettyPrinted, .sortedKeys]
        )
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
    }
}
''',
        encoding="utf-8",
    )

    compile_command = [
        "xcrun",
        "swiftc",
        str(ROOT / "tools/GargantuaLauncher/LauncherModels.swift"),
        str(ROOT / "tools/GargantuaLauncher/RenderCommandPlanner.swift"),
        str(harness),
        "-o",
        str(binary),
    ]
    compiled = subprocess.run(
        compile_command,
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=120,
    )
    diagnostics: dict[str, Any] = {
        "compileCommand": compile_command,
        "compileReturnCode": compiled.returncode,
        "compileStdoutTail": compiled.stdout[-4000:],
        "compileStderrTail": compiled.stderr[-4000:],
        "harness": str(harness),
        "harnessSHA256": sha256_file(harness),
        "launcherModelsSHA256": sha256_file(
            ROOT / "tools/GargantuaLauncher/LauncherModels.swift"
        ),
        "renderCommandPlannerSHA256": sha256_file(
            ROOT / "tools/GargantuaLauncher/RenderCommandPlanner.swift"
        ),
    }
    if compiled.returncode != 0:
        return {}, diagnostics, ["Swift admission harness failed to compile"]

    env = os.environ.copy()
    env["BH_PROJECT_ROOT"] = str(ROOT)
    run = subprocess.run(
        [str(binary)],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=60,
    )
    diagnostics.update(
        {
            "runCommand": [str(binary)],
            "runReturnCode": run.returncode,
            "runStderrTail": run.stderr[-4000:],
            "binarySHA256": sha256_file(binary),
        }
    )
    if run.returncode != 0:
        return {}, diagnostics, ["Swift admission harness failed at runtime"]
    try:
        payload = json.loads(run.stdout)
    except json.JSONDecodeError:
        return {}, diagnostics, ["Swift admission harness emitted invalid JSON"]
    return payload, diagnostics, []


def validate_rows(
    payload: dict[str, Any],
    source_ids: set[str],
) -> list[str]:
    failures: list[str] = []
    paper_rows = payload.get("paperRows", [])
    unknown_intent_rows = payload.get("unknownIntentRows", [])
    unknown_certification_rows = payload.get("unknownCertificationRows", [])
    positive_rows = payload.get("positiveRows", [])

    expected_source_kind_intent = {
        (source_id, kind, intent)
        for source_id in source_ids
        for kind in ("final", "preview")
        for intent in ("raw-like", "rendered", "cinematic")
    }
    actual_paper = {
        (
            str(row.get("source")),
            str(row.get("kind")),
            str(row.get("intent")),
        )
        for row in paper_rows
        if isinstance(row, dict)
    }
    if (
        len(paper_rows) != len(expected_source_kind_intent)
        or actual_paper != expected_source_kind_intent
    ):
        failures.append(
            f"paper matrix expected {len(expected_source_kind_intent)} "
            f"unique source×kind×intent rows, got {len(paper_rows)}"
        )

    expected_source_kind = {
        (source_id, kind)
        for source_id in source_ids
        for kind in ("final", "preview")
    }
    actual_unknown = {
        (str(row.get("source")), str(row.get("kind")))
        for row in unknown_intent_rows
        if isinstance(row, dict)
    }
    if (
        len(unknown_intent_rows) != len(expected_source_kind)
        or actual_unknown != expected_source_kind
    ):
        failures.append(
            f"unknown intent matrix expected {len(expected_source_kind)} "
            f"unique source×kind rows, got {len(unknown_intent_rows)}"
        )

    for row in paper_rows:
        source = str(row.get("source"))
        kind = str(row.get("kind"))
        intent = str(row.get("intent"))
        args = row.get("args")
        error = str(row.get("admissionError") or "")
        preview = str(row.get("commandPreview") or "")
        if args != []:
            failures.append(
                f"{source} {kind} {intent}: blocked paper-grade emitted argv"
            )
        for token in (
            "scientific-promotion ledger",
            "BLOCKED",
            "no scoped claim",
        ):
            if token not in error:
                failures.append(
                    f"{source} {kind} {intent}: missing promotion-ledger "
                    f"diagnosis {token!r}"
                )
        if kind == "preview" and (
            "PreviewRelease" not in error or "non-evidentiary" not in error
        ):
            failures.append(
                f"{source} preview {intent}: missing PreviewRelease "
                "non-evidentiary diagnosis"
            )
        if not preview.startswith("[Render admission rejected:"):
            failures.append(
                f"{source} {kind} {intent}: admission preview is not generic "
                "render rejection"
            )
        if "MRI admission rejected" in preview:
            failures.append(
                f"{source} {kind} {intent}: generic admission was mislabeled "
                "as MRI-only"
            )

    for row in unknown_intent_rows:
        source = str(row.get("source"))
        kind = str(row.get("kind"))
        args = row.get("args")
        error = str(row.get("admissionError") or "")
        preview = str(row.get("commandPreview") or "")
        if args != []:
            failures.append(f"{source} {kind}: unknown intent emitted argv")
        if "unknown camera output intent" not in error:
            failures.append(
                f"{source} {kind}: unknown intent lacks explicit rejection"
            )
        if "camera-rendered" in args or "camera-rendered" in preview:
            failures.append(
                f"{source} {kind}: unknown intent fell back to camera-rendered"
            )

    if len(unknown_certification_rows) != 2:
        failures.append("unknown certification matrix must cover final and preview")
    for row in unknown_certification_rows:
        if row.get("args") != []:
            failures.append("unknown certification emitted argv")
        if "unknown science certification" not in str(
            row.get("admissionError") or ""
        ):
            failures.append("unknown certification lacks explicit rejection")

    expected_positive = {
        (intent, kind)
        for intent in ("raw-like", "rendered", "cinematic")
        for kind in ("final", "preview")
    }
    actual_positive = {
        (str(row.get("intent")), str(row.get("kind")))
        for row in positive_rows
        if isinstance(row, dict)
    }
    if len(positive_rows) != len(expected_positive) or (
        actual_positive != expected_positive
    ):
        failures.append("certification-off positive control matrix is incomplete")
    for row in positive_rows:
        if row.get("admissionError") is not None or not row.get("args"):
            failures.append(
                "known camera intent with certification off was unexpectedly rejected: "
                f"{row.get('intent')} {row.get('kind')}"
            )

    return failures


def main() -> None:
    manifest = load_manifest()
    sources = manifest.get("sourceModels", [])
    source_ids = {
        str(source.get("id"))
        for source in sources
        if isinstance(source, dict) and source.get("id")
    }
    intent_ids = {
        str(row.get("id"))
        for row in manifest.get("renderIntents", [])
        if isinstance(row, dict)
    }
    certification_ids = {
        str(row.get("id"))
        for row in manifest.get("scienceCertifications", [])
        if isinstance(row, dict)
    }
    failures: list[str] = []
    if "paper-grade-scoped" in intent_ids:
        failures.append("paper-grade-scoped leaked into camera render intents")
    if certification_ids != {"off", "paper-grade-scoped"}:
        failures.append(
            "science certification manifest must expose exactly off and "
            "paper-grade-scoped"
        )

    payload, diagnostics, harness_failures = build_and_run_harness()
    failures.extend(harness_failures)
    if not harness_failures:
        failures.extend(validate_rows(payload, source_ids))

    report = {
        "passed": not failures,
        "sourceCount": len(source_ids),
        "paperGradeRows": len(payload.get("paperRows", [])),
        "unknownIntentRows": len(payload.get("unknownIntentRows", [])),
        "unknownCertificationRows": len(
            payload.get("unknownCertificationRows", [])
        ),
        "certificationOffPositiveRows": len(payload.get("positiveRows", [])),
        "diagnostics": diagnostics,
        "failures": failures,
        "rows": payload,
    }
    temp = OUT.with_name(f".{OUT.name}.{os.getpid()}.tmp")
    temp.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temp.replace(OUT)
    print(
        json.dumps(
            {key: value for key, value in report.items() if key != "rows"},
            indent=2,
            sort_keys=True,
        )
    )
    print(f"report={OUT}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
