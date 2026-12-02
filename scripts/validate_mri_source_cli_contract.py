#!/usr/bin/env python3
"""Adversarially validate MRI profile-7 CLI admission before renderer startup."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PIPELINE = ROOT / "Blackhole/run_pipeline.sh"


CASES: list[dict[str, Any]] = [
    {
        "name": "defaults_are_canonicalized",
        "args": [],
        "returncode": 0,
        "pairs": {
            "--realism-profile": "mri-shearing-box-data-v1",
            "--disk-model": "atlas",
            "--teff-model": "grmhd-hybrid",
        },
    },
    {
        "name": "science_regime_only_is_canonicalized",
        "base_args": [
            "--science-regime", "mri-shearing-box",
        ],
        "args": [],
        "returncode": 0,
        "pairs": {
            "--realism-profile": "mri-shearing-box-data-v1",
            "--disk-model": "atlas",
            "--teff-model": "grmhd-hybrid",
        },
    },
    {
        "name": "profile_only_is_canonicalized",
        "base_args": [
            "--realism-profile", "mri-data-only",
        ],
        "args": [],
        "returncode": 0,
        "pairs": {
            "--realism-profile": "mri-shearing-box-data-v1",
            "--disk-model": "atlas",
            "--teff-model": "grmhd-hybrid",
        },
    },
    {
        "name": "equivalent_explicit_values_are_allowed",
        "args": [
            "--realism-profile", "mri-data-only",
            "--disk-model", "ATLAS",
            "--teff-model", "state-driven",
            "--disk-atlas-density-blend", "1",
            "--disk-atlas-temp-scale", "1.0e0",
            "--disk-atlas-vr-scale", "-0",
            "--disk-atlas-vphi-scale", "1.000",
            "--disk-turbulence", "0",
            "--disk-precision-texture", "0.0",
            "--disk-precision-clouds", "off",
            "--disk-cloud-coverage", "0e0",
            "--pcd-spiral-amp", "0",
            "--disk-mode", "thin",
            "--visible-mode", "off",
        ],
        "returncode": 0,
        "pairs": {
            "--realism-profile": "mri-shearing-box-data-v1",
            "--disk-model": "atlas",
            "--teff-model": "grmhd-hybrid",
            "--disk-turbulence": "0.0",
            "--disk-precision-clouds": "0",
            "--pcd-spiral-amp": "0.0",
            "--visible-mode": "off",
        },
    },
    {
        "name": "profile6_is_rejected",
        "args": ["--realism-profile", "physics-constrained-cinematic-disk-v1"],
    },
    {
        "name": "flow_model_is_rejected",
        "args": ["--disk-model", "flow"],
    },
    {
        "name": "parametric_teff_is_rejected",
        "args": ["--teff-model", "parametric"],
    },
    {
        "name": "procedural_turbulence_is_rejected",
        "args": ["--disk-turbulence", "2.4"],
    },
    {
        "name": "procedural_texture_is_rejected",
        "args": ["--disk-precision-texture", "1"],
    },
    {
        "name": "procedural_cloud_is_rejected",
        "args": ["--disk-cloud-coverage", "0.2"],
    },
    {
        "name": "pcd_spiral_is_rejected",
        "args": ["--pcd-spiral-amp", "0.42"],
    },
    {
        "name": "pcd_structure_control_is_rejected",
        "args": ["--pcd-seed", "1729"],
    },
    {
        "name": "direct_hdf5_flow_is_rejected",
        "args": ["--disk-hdf5-flow"],
    },
    {
        "name": "precision_disk_mode_is_rejected",
        "args": ["--disk-mode", "precision"],
    },
    {
        "name": "volume_source_is_rejected",
        "args": ["--disk-volume", "/private/tmp/forbidden-mri-volume.bin"],
    },
    {
        "name": "visible_volume_branch_is_rejected",
        "args": ["--visible-mode", "on"],
    },
    {
        "name": "precision_cloud_switch_is_rejected",
        "args": ["--disk-precision-clouds", "on"],
    },
    {
        "name": "conflicting_science_regime_is_rejected",
        "args": ["--science-regime", "physics-constrained-cinematic-disk-v1"],
        "stderr": "conflicts with the MRI source/profile",
    },
    {
        "name": "profile_only_conflicting_source_is_rejected",
        "base_args": [
            "--source-model", "canonical-visible-disk-v1",
            "--realism-profile", "mri-shearing-box-data-v1",
        ],
        "args": [],
        "stderr": "conflicts with the MRI profile/regime",
    },
    {
        "name": "science_only_conflicting_source_is_rejected",
        "base_args": [
            "--source-model", "canonical-visible-disk-v1",
            "--science-regime", "mri-shearing-box-disk-v1",
        ],
        "args": [],
        "stderr": "conflicts with the MRI profile/regime",
    },
    {
        "name": "conflicting_duplicate_is_rejected",
        "args": [
            "--realism-profile", "mri-shearing-box-data-v1",
            "--realism-profile", "physics-constrained-cinematic-disk-v1",
        ],
    },
]


def values(argv: list[str], key: str) -> list[str]:
    return [
        argv[index + 1]
        for index in range(len(argv) - 1)
        if argv[index] == key
    ]


def main() -> None:
    rows: list[dict[str, Any]] = []
    failures: list[str] = []
    pipeline_source = PIPELINE.read_text(encoding="utf-8")
    final_gate_marker = "# Final source-admission gate:"
    static_final_gate = (
        pipeline_source.count("validate_mri_source_contract") >= 4
        and final_gate_marker in pipeline_source
        and pipeline_source.find(final_gate_marker)
        < pipeline_source.find('log_section "Pipeline"')
    )
    if not static_final_gate:
        failures.append(
            "run_pipeline is missing a final MRI source-admission gate after "
            "all SWIFT_ARGS rewrites and before renderer planning"
        )
    with tempfile.TemporaryDirectory(prefix="bh_mri_cli_contract_") as temporary:
        for case in CASES:
            command_file = Path(temporary) / f"{case['name']}.argv"
            environment = os.environ.copy()
            environment.update({
                "BH_TEST_VALIDATE_MRI_SOURCE_CONTRACT": "1",
                "BH_TEST_MRI_SOURCE_CONTRACT_OUT": str(command_file),
            })
            command = [
                "bash",
                str(PIPELINE),
                *case.get("base_args", [
                    "--source-model", "mri-shearing-box-disk-v1",
                ]),
                *case["args"],
            ]
            completed = subprocess.run(
                command,
                cwd=ROOT,
                env=environment,
                text=True,
                capture_output=True,
            )
            expected_returncode = int(case.get("returncode", 2))
            emitted = (
                command_file.read_text(encoding="utf-8").splitlines()
                if command_file.is_file()
                else []
            )
            passed = completed.returncode == expected_returncode
            if expected_returncode == 0:
                for key, expected in case.get("pairs", {}).items():
                    passed = passed and values(emitted, key) == [expected]
            else:
                expected_stderr = case.get(
                    "stderr",
                    "mri-shearing-box-disk-v1 source contract rejects",
                )
                passed = passed and expected_stderr in completed.stderr
            rows.append({
                "name": case["name"],
                "returncode": completed.returncode,
                "expectedReturncode": expected_returncode,
                "emittedArguments": emitted,
                "stderr": completed.stderr.strip(),
                "passed": passed,
            })
            if not passed:
                failures.append(
                    f"{case['name']}: returncode={completed.returncode}, "
                    f"expected={expected_returncode}, stderr={completed.stderr.strip()!r}"
                )

        # The early BH_TEST hook above proves canonical argument identity. These
        # full wrapper invocations prove that all three public entry points
        # actually reach the schema-v3 artifact gate instead of accepting a raw
        # float4 payload with a painted spatial phase.
        arbitrary_atlas = Path(temporary) / "arbitrary_spiral_atlas.bin"
        arbitrary_atlas.write_bytes(b"\0" * (64 * 64 * 4 * 4))
        for name, entrance in (
            (
                "source_model_raw_atlas_is_rejected",
                ["--source-model", "mri-shearing-box-disk-v1"],
            ),
            (
                "science_regime_raw_atlas_is_rejected",
                ["--science-regime", "mri-shearing-box-disk-v1"],
            ),
            (
                "profile_only_raw_atlas_is_rejected",
                ["--realism-profile", "mri-shearing-box-data-v1"],
            ),
        ):
            completed = subprocess.run(
                [
                    "bash", str(PIPELINE),
                    *entrance,
                    "--disk-model", "atlas",
                    "--disk-atlas", str(arbitrary_atlas),
                    "--disk-atlas-width", "64",
                    "--disk-atlas-height", "64",
                    "--no-build",
                    "--output", str(Path(temporary) / f"{name}.ppm"),
                ],
                cwd=ROOT,
                text=True,
                capture_output=True,
            )
            passed = (
                completed.returncode == 2
                and "MRI atlas metadata missing" in completed.stderr
            )
            rows.append({
                "name": name,
                "returncode": completed.returncode,
                "expectedReturncode": 2,
                "emittedArguments": [],
                "stderr": completed.stderr.strip(),
                "passed": passed,
            })
            if not passed:
                failures.append(
                    f"{name}: arbitrary atlas escaped the schema-v3 gate; "
                    f"returncode={completed.returncode}, "
                    f"stderr={completed.stderr.strip()!r}"
                )

    report = {
        "schemaVersion": 1,
        "verdict": "pass" if not failures else "fail",
        "contract": (
            "mri-shearing-box-disk-v1 admits only profile-7 atlas source "
            "controls and fails closed on procedural structure"
        ),
        "finalPostRewriteAdmissionGate": static_final_gate,
        "failures": failures,
        "cases": rows,
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
