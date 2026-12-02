#!/usr/bin/env python3
"""Validate neutral GRMHD HDF5 defaults and source-fidelity provenance."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"
PRIMITIVE_VALIDATOR = ROOT / "scripts" / "validate_grmhd_primitive_vectors.py"


def _load_primitive_validator() -> Any:
    spec = importlib.util.spec_from_file_location(
        "validate_grmhd_primitive_vectors", PRIMITIVE_VALIDATOR
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"failed to import {PRIMITIVE_VALIDATOR}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _option(args: list[str], name: str) -> str:
    try:
        index = args.index(name)
    except ValueError as exc:
        raise RuntimeError(f"missing preprocess option: {name}") from exc
    if index + 1 >= len(args):
        raise RuntimeError(f"missing value after preprocess option: {name}")
    return args[index + 1]


def _emit_preprocess_command(
    out_dir: Path,
    fixture: Path,
    source_model: str,
    presentation: str,
    extra: list[str] | None = None,
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    command_file = out_dir / f"{source_model}_{presentation}.cmd"
    command_file.unlink(missing_ok=True)
    env = os.environ.copy()
    env.update(
        {
            "BH_PRINT_GRMHD_PREPROCESS_CMD": str(command_file),
            "BH_CACHE_ROOT": str(out_dir / "cache"),
            "BH_PYTHON": sys.executable,
        }
    )
    cmd = [
        "bash",
        str(PIPELINE),
        "--source-model",
        source_model,
        "--presentation",
        presentation,
        "--disk-hdf5",
        str(fixture),
    ]
    if extra:
        cmd.extend(extra)
    proc = subprocess.run(
        cmd,
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    args = command_file.read_text(encoding="utf-8").splitlines() if command_file.exists() else []
    return proc, args


def _neutral_command(args: list[str]) -> bool:
    return (
        _option(args, "--source-fidelity-policy") == "source-faithful"
        and float(_option(args, "--phi-contrast")) == 1.0
        and float(_option(args, "--phi-residual-smooth")) == 0.0
        and float(_option(args, "--rz-residual-smooth")) == 0.0
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="/private/tmp/bh_grmhd_source_fidelity")
    args = parser.parse_args()
    out_dir = Path(args.out_dir).expanduser().resolve()
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    checks: dict[str, bool] = {}
    details: dict[str, Any] = {}
    syntax = subprocess.run(
        ["bash", "-n", str(PIPELINE)], cwd=ROOT, text=True, capture_output=True, check=False
    )
    checks["pipeline_shell_syntax"] = syntax.returncode == 0

    # The command-print hook exits before opening the file; an empty fixture is
    # enough to exercise the real CLI/default/cache-key command construction.
    empty_fixture = out_dir / "command_fixture.h5"
    empty_fixture.touch()
    command_cases = [
        ("grmhd-temperature-flow-diagnostic", "scientific"),
        ("grmhd-temperature-flow-diagnostic", "cinema"),
        ("grmhd-hot-flow-diagnostic", "scientific"),
    ]
    for source_model, presentation in command_cases:
        proc, command = _emit_preprocess_command(
            out_dir, empty_fixture, source_model, presentation
        )
        key = f"{source_model}_{presentation}".replace("-", "_")
        checks[f"{key}_command_emitted"] = proc.returncode == 0 and bool(command)
        checks[f"{key}_neutral_bridge"] = bool(command) and _neutral_command(command)
        details[key] = {
            "returnCode": proc.returncode,
            "policy": _option(command, "--source-fidelity-policy") if command else "",
            "phiContrast": _option(command, "--phi-contrast") if command else "",
            "phiResidualSmooth": _option(command, "--phi-residual-smooth") if command else "",
            "rzResidualSmooth": _option(command, "--rz-residual-smooth") if command else "",
            "stderr": proc.stderr,
        }

    candidate_proc, candidate_command = _emit_preprocess_command(
        out_dir, empty_fixture, "grmhd-visible-disk-skin-candidate", "cinema"
    )
    checks["phenomenological_candidate_is_separate_filtered_policy"] = (
        candidate_proc.returncode == 0
        and _option(candidate_command, "--source-fidelity-policy")
        == "diagnostic-filtered-surrogate"
        and float(_option(candidate_command, "--phi-contrast")) == 1.8
        and float(_option(candidate_command, "--phi-residual-smooth")) == 0.45
        and float(_option(candidate_command, "--rz-residual-smooth")) == 0.18
    )

    reject_proc, reject_command = _emit_preprocess_command(
        out_dir,
        empty_fixture,
        "grmhd-temperature-flow-diagnostic",
        "scientific",
        ["--disk-grmhd-phi-contrast", "1.2"],
    )
    checks["public_diagnostic_rejects_source_altering_override"] = (
        reject_proc.returncode == 2
        and not reject_command
        and "requires a source-faithful HDF5 bridge" in reject_proc.stderr
    )
    details["rejectedOverride"] = {
        "returnCode": reject_proc.returncode,
        "stderr": reject_proc.stderr,
    }

    pipeline_text = PIPELINE.read_text(encoding="utf-8")
    checks["builder_only_filter_not_injected_into_swift_defaults"] = (
        "append_swift_default --disk-grmhd-phi-contrast" not in pipeline_text
    )

    primitive = _load_primitive_validator()
    primitive_fixture = out_dir / "synthetic_fmks.h5"
    primitive._write_fixture(primitive_fixture)
    neutral_meta = primitive._run_builder(
        primitive_fixture,
        out_dir / "neutral_builder",
        ["--primitive-vector-mode", "exact", "--source-fidelity-policy", "source-faithful"],
    )
    neutral_fidelity = neutral_meta["sourceFidelity"]
    checks["builder_metadata_source_faithful"] = (
        neutral_fidelity["requestedPolicy"] == "source-faithful"
        and neutral_fidelity["resolvedPolicy"] == "source-faithful"
        and neutral_fidelity["sourceFieldsFaithful"] is True
        and neutral_fidelity["postprocessModified"] is False
        and neutral_meta["primitiveVectorTransform"]["storedVectorSourceFaithful"] is True
    )
    filtered_meta = primitive._run_builder(
        primitive_fixture,
        out_dir / "filtered_builder",
        [
            "--primitive-vector-mode",
            "exact",
            "--source-fidelity-policy",
            "diagnostic-filtered-surrogate",
            "--phi-contrast",
            "1.4",
        ],
    )
    filtered_fidelity = filtered_meta["sourceFidelity"]
    checks["builder_metadata_discloses_filtered_surrogate"] = (
        filtered_fidelity["resolvedPolicy"] == "diagnostic-filtered-surrogate"
        and filtered_fidelity["sourceFieldsFaithful"] is False
        and filtered_fidelity["postprocessModified"] is True
        and filtered_meta["primitiveVectorTransform"]["storedVectorSourceFaithful"] is False
    )
    prebuilt_env = os.environ.copy()
    prebuilt_env["BH_PYTHON"] = sys.executable
    prebuilt_reject = subprocess.run(
        [
            "bash",
            str(PIPELINE),
            "--no-build",
            "--source-model",
            "grmhd-temperature-flow-diagnostic",
            "--presentation",
            "scientific",
            "--disk-vol0",
            str(out_dir / "filtered_builder" / "vol0.bin"),
            "--disk-vol1",
            str(out_dir / "filtered_builder" / "vol1.bin"),
            "--disk-meta",
            str(out_dir / "filtered_builder" / "meta.json"),
            "--image-out",
            str(out_dir / "must_not_render.png"),
        ],
        cwd=ROOT,
        env=prebuilt_env,
        text=True,
        capture_output=True,
        check=False,
    )
    checks["prebuilt_filtered_volume_rejected_by_public_diagnostic"] = (
        prebuilt_reject.returncode != 0
        and "metadata does not satisfy the source-faithful" in prebuilt_reject.stderr
        and not (out_dir / "must_not_render.png").exists()
    )
    details["prebuiltFilteredReject"] = {
        "returnCode": prebuilt_reject.returncode,
        "stderr": prebuilt_reject.stderr,
    }
    try:
        primitive._run_builder(
            primitive_fixture,
            out_dir / "builder_reject",
            [
                "--source-fidelity-policy",
                "source-faithful",
                "--phi-residual-smooth",
                "0.2",
            ],
        )
        builder_rejected = False
    except RuntimeError as exc:
        builder_rejected = "source-faithful preprocessing requires" in str(exc)
    checks["builder_rejects_non_neutral_source_faithful_policy"] = builder_rejected
    details["neutralMetadata"] = neutral_fidelity
    details["filteredMetadata"] = filtered_fidelity

    passed = all(checks.values())
    report = {
        "status": "PASS" if passed else "FAIL",
        "scope": (
            "GRMHD HDF5 bridge defaults/provenance only; this does not validate physical units, "
            "electron closure, Metal GRRT, or snapshot convergence"
        ),
        "checks": checks,
        "details": details,
    }
    report_path = out_dir / "grmhd_source_fidelity_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"GRMHD source fidelity: {report['status']}")
    for name, ok in checks.items():
        print(f"  {'PASS' if ok else 'FAIL'} {name}")
    print(f"evidence: {report_path}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
