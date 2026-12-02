#!/usr/bin/env python3
"""Exercise automatic external MRI HDF5 discovery, caching, and Launcher adoption."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import h5py
    import numpy as np
except (ImportError, ModuleNotFoundError):
    candidate = Path.home() / "opt/anaconda3/bin/python3"
    if candidate.exists() and candidate.resolve() != Path(sys.executable).resolve():
        os.execv(str(candidate), [str(candidate), __file__, *sys.argv[1:]])
    raise

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_gui_mri_external_hdf5")
PREPARE = ROOT / "Blackhole/scripts/prepare_external_mri_atlas_stack.py"
sys.path.insert(0, str(ROOT / "scripts"))
from swift_toolchain import swift_compile_prefix  # noqa: E402
from validate_mri_scientific_identity import (  # noqa: E402
    run_identity,
    write_snapshot as write_identity_snapshot,
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(path: Path, orbit: float, phase: float, *, radiative: bool, series: str) -> None:
    del phase
    write_identity_snapshot(
        path,
        run=run_identity(
            run_id=f"run-{series}",
            series_id=series,
            radiative=radiative,
        ),
        snapshot_id=f"{series}-{path.stem}",
        orbit=orbit,
        radiative=radiative,
    )


def prepare(selected: Path, cache: Path) -> tuple[subprocess.CompletedProcess[str], dict[str, object]]:
    result = subprocess.run(
        [
            sys.executable, str(PREPARE), "--selected", str(selected),
            "--cache-root", str(cache), "--width", "24", "--height", "12",
        ],
        cwd=ROOT, text=True, capture_output=True,
    )
    payload: dict[str, object] = {}
    if result.returncode == 0:
        start = result.stdout.rfind("\n{")
        candidate = result.stdout[start + 1:] if start >= 0 else result.stdout
        try:
            payload = json.loads(candidate)
        except json.JSONDecodeError:
            payload = {}
    return result, payload


def swift_probe(cache: Path, paths: list[Path]) -> tuple[int, dict[str, object], str]:
    harness = OUT / "Harness.swift"
    harness.write_text(
        r'''
import Foundation

@main
struct Harness {
    static func main() throws {
        let diagnostic = ProjectPaths.preparedMRIAtlasStack(sourceDataPath: CommandLine.arguments[1])
        let radiative = ProjectPaths.preparedMRIAtlasStack(sourceDataPath: CommandLine.arguments[2])
        let mismatch = ProjectPaths.preparedMRIAtlasStack(sourceDataPath: CommandLine.arguments[3])
        let payload: [String: Any] = [
            "diagnosticAccepted": diagnostic != nil,
            "diagnosticStatic": diagnostic?.rendersTemporalRadiance == false,
            "diagnosticMapping": diagnostic?.mappingContract ?? "",
            "diagnosticSourceClass": diagnostic?.sourceClass ?? "",
            "radiativeAccepted": radiative != nil,
            "radiativeTemporal": radiative?.rendersTemporalRadiance == true,
            "radiativeMapping": radiative?.mappingContract ?? "",
            "radiativeSourceClass": radiative?.sourceClass ?? "",
            "radiativeTemperatureUnits": radiative?.temperatureUnits ?? "",
            "mismatchedSelectedRejected": mismatch == nil,
        ]
        let data = try JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted, .sortedKeys])
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
    }
}
''', encoding="utf-8")
    binary = OUT / "probe"
    swift_prefix, swift_env = swift_compile_prefix()
    compile_result = subprocess.run(
        [*swift_prefix, str(ROOT / "tools/GargantuaLauncher/LauncherModels.swift"), str(harness), "-o", str(binary)],
        cwd=ROOT, env=swift_env, text=True, capture_output=True,
    )
    if compile_result.returncode:
        return compile_result.returncode, {}, compile_result.stderr
    env = os.environ.copy()
    env["BH_PROJECT_ROOT"] = str(ROOT)
    env["BH_CACHE_ROOT"] = str(cache)
    run = subprocess.run([str(binary), *map(str, paths)], cwd=ROOT, env=env, text=True, capture_output=True)
    try:
        payload = json.loads(run.stdout)
    except json.JSONDecodeError:
        payload = {}
    return run.returncode, payload, run.stderr


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    cache = OUT / "cache"
    diagnostic_dir = OUT / "diagnostic"
    radiative_dir = OUT / "radiative"
    singleton_dir = OUT / "singleton"
    for directory in (diagnostic_dir, radiative_dir, singleton_dir):
        directory.mkdir()
    diagnostic = []
    radiative = []
    for index, orbit in enumerate((2.0, 2.5, 3.5)):
        diagnostic.append(diagnostic_dir / f"diag_{index}.h5")
        radiative.append(radiative_dir / f"rad_{index}.hdf5")
        snapshot(diagnostic[-1], orbit, index * 0.4, radiative=False, series="diagnostic-A")
        snapshot(radiative[-1], orbit, index * 0.4, radiative=True, series="radiative-A")
    singleton = singleton_dir / "only.athdf"
    snapshot(singleton, 1.0, 0.0, radiative=False, series="singleton")
    invalid = singleton_dir / "missing_activity.h5"
    with h5py.File(invalid, "w") as h5:
        h5.create_dataset("temperature", data=np.ones((3, 3)))
        h5.attrs["orbits_evolved"] = 2.0
    source_hashes_before = {str(path): sha(path) for path in diagnostic + radiative}

    diag_result, diag_report = prepare(diagnostic[1], cache)
    rad_result, rad_report = prepare(radiative[0], cache)
    second_result, second_report = prepare(diagnostic[1], cache)
    probe_rc, probe, probe_stderr = swift_probe(cache, [diagnostic[1], radiative[0], singleton])

    diagnostic_manifest = Path(str(diag_report.get("manifest", "")))
    tampered_rejected = stale_builder_rejected = source_mutation_rejected = False
    repaired = False
    if diagnostic_manifest.is_file():
        manifest = json.loads(diagnostic_manifest.read_text(encoding="utf-8"))
        first_atlas = diagnostic_manifest.parent / manifest["frames"][0]["path"]
        original_atlas = first_atlas.read_bytes()
        first_atlas.write_bytes(bytes([original_atlas[0] ^ 1]) + original_atlas[1:])
        _, tampered_probe, _ = swift_probe(cache, [diagnostic[1], radiative[0], singleton])
        tampered_rejected = tampered_probe.get("diagnosticAccepted") is False
        first_atlas.write_bytes(original_atlas)

        original_manifest = diagnostic_manifest.read_text(encoding="utf-8")
        stale = json.loads(original_manifest)
        stale["builder"]["scriptSHA256"] = "0" * 64
        diagnostic_manifest.write_text(json.dumps(stale, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        _, stale_probe, _ = swift_probe(cache, [diagnostic[1], radiative[0], singleton])
        stale_builder_rejected = stale_probe.get("diagnosticAccepted") is False
        diagnostic_manifest.write_text(original_manifest, encoding="utf-8")

        original_source = diagnostic[1].read_bytes()
        diagnostic[1].write_bytes(original_source + b"source-hash-negative-control")
        _, source_probe, _ = swift_probe(cache, [diagnostic[1], radiative[0], singleton])
        source_mutation_rejected = source_probe.get("diagnosticAccepted") is False
        diagnostic[1].write_bytes(original_source)

        first_atlas.write_bytes(bytes([original_atlas[0] ^ 1]) + original_atlas[1:])
        repair_result, repair_report = prepare(diagnostic[1], cache)
        repaired = repair_result.returncode == 0 and Path(str(repair_report.get("manifest", ""))).is_file()

    singleton_result, singleton_report = prepare(singleton, cache)
    invalid_result, _ = prepare(invalid, cache)
    execution = (ROOT / "tools/GargantuaLauncher/LauncherExecution.swift").read_text(encoding="utf-8")
    launcher_view = (ROOT / "tools/GargantuaLauncher/GargantuaLauncher.swift").read_text(encoding="utf-8")
    chooser = execution.split("func chooseDiskHDF5()", 1)[1].split(
        "func prepareMRIPreviewData()", 1
    )[0]
    source_hashes_after = {str(path): sha(path) for path in diagnostic + radiative}
    checks = {
        "diagnosticPrepared": diag_result.returncode == 0,
        "diagnosticCacheHitOnSecondRun": second_result.returncode == 0 and second_report.get("cacheHit") is True,
        "radiativePrepared": rad_result.returncode == 0,
        "diagnosticFailsClosed": probe.get("diagnosticStatic") is True,
        "diagnosticMetadataClassificationPreserved": (
            probe.get("diagnosticMapping") == "axisymmetric-local-moments-v1"
            and probe.get("diagnosticSourceClass") == "external-shearing-box"
        ),
        "certifiedRadiativeEnablesTemporalRadiance": probe.get("radiativeTemporal") is True,
        "radiativeMetadataClassificationPreserved": (
            probe.get("radiativeMapping") == "axisymmetric-local-moments-v1"
            and probe.get("radiativeSourceClass") == "external-shearing-box"
            and probe.get("radiativeTemperatureUnits") == "K"
        ),
        "selectedSourcePathMismatchRejected": probe.get("mismatchedSelectedRejected") is True,
        "tamperedAtlasRejected": tampered_rejected,
        "staleBuilderRejected": stale_builder_rejected,
        "mutatedSelectedSourceRejected": source_mutation_rejected,
        "tamperedCacheDeterministicallyRepaired": repaired,
        "externalSourcesUnmodified": source_hashes_before == source_hashes_after,
        "singletonSemanticallyValidForRenderOnly": (
            singleton_result.returncode == 0
            and singleton_report.get("status") == "valid-single"
            and isinstance(singleton_report.get("stackError"), str)
        ),
        "invalidSelectedHDF5FailsSemanticPreflight": (
            invalid_result.returncode != 0
            and '"status": "invalid"' in invalid_result.stderr
            and "requires exactly one identity" in invalid_result.stderr
        ),
        "guiHasExplicitSemanticStates": all(
            token in execution
            for token in (
                ".preflighting(path:",
                ".validSingle(",
                ".validStack(",
                ".invalid(",
            )
        ),
        "guiDoesNotRenderBeforeFilePreflight": (
            "diskHDF5Path = url.path" in chooser
            and "requestPreviewRender()" not in chooser
        ),
        "guiRestrictsMRIFilePicker": (
            '["h5", "hdf5", "athdf"].compactMap' in execution
            and "UTType(filenameExtension:" in execution
        ),
        "renderAndPlayButtonsUseReadinessGate": (
            ".disabled(model.isRunning || !model.renderAdmissionReady)"
            in launcher_view
            and ".disabled(!model.sourceDataReady || model.isPreparingMRIData)"
            in launcher_view
            and "var renderAdmissionReady: Bool {" in execution
            and "sourceDataReady" in execution
            and "RenderCommandPlanner.preflightAdmissionError(" in execution
        ),
        "swiftProbeExitedCleanly": probe_rc == 0,
    }
    failures = [name for name, passed in checks.items() if not passed]
    report = {
        "passed": not failures,
        "checks": checks,
        "failures": failures,
        "diagnosticPreparation": diag_report,
        "radiativePreparation": rad_report,
        "swiftProbe": probe,
        "swiftProbeStderr": probe_stderr[-2000:],
        "singletonPreparation": singleton_report,
        "invalidPreflightTail": invalid_result.stderr[-2000:],
    }
    report_path = OUT / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
