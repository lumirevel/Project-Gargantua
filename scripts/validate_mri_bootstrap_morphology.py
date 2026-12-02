#!/usr/bin/env python3
"""Fail closed on global morphology inferred from a local MRI shearing box.

This is an artifact/claim gate, not MRI-physics validation.  Schema v3 carries
only axisymmetric one-point moments.  The frozen negative and positive controls
ensure the high-order periodicity detector rejects a regular local-box lattice
without rejecting finite-H broadband structure.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import numpy as np
except (ImportError, ModuleNotFoundError):
    candidates = [
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
        shutil.which("python3") or "",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).resolve() != Path(sys.executable).resolve():
            if subprocess.run([candidate, "-c", "import numpy"], capture_output=True).returncode == 0:
                os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Blackhole/scripts"))
sys.path.insert(0, str(ROOT / "scripts"))

from build_shearing_box_atlas import (  # noqa: E402
    ATLAS_MAPPING_CONTRACT,
    BOOTSTRAP_SCIENTIFIC_LABEL,
)
from build_shearing_box_atlas_stack import validate_stack_manifest  # noqa: E402
from mri_morphology_metrics import (  # noqa: E402
    high_order_failures,
    high_order_periodicity_metrics,
    synthetic_fixture_report,
)


def radius_grid(metadata: dict[str, object]) -> np.ndarray:
    height = int(metadata["height"])
    tex_y = (np.arange(height, dtype=np.float64) + 0.5) / height
    r01 = np.power(tex_y, 1.0 / float(metadata["rNormWarp"]))
    return float(metadata["rNormMin"]) + (
        float(metadata["rNormMax"]) - float(metadata["rNormMin"])
    ) * r01


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="data/mri/atlas_stack/manifest.json")
    parser.add_argument("--out", default="/private/tmp/bh_mri_bootstrap_morphology.json")
    parser.add_argument("--require-data", action="store_true")
    args = parser.parse_args()

    manifest_path = Path(args.manifest).expanduser()
    if not manifest_path.is_absolute():
        manifest_path = ROOT / manifest_path
    manifest_path = manifest_path.resolve()
    out = Path(args.out).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if not manifest_path.is_file():
        report = {"passed": not args.require_data, "skipped": True, "reason": f"missing {manifest_path}"}
        out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2, sort_keys=True))
        raise SystemExit(1 if args.require_data else 0)

    failures: list[str] = []
    try:
        manifest = validate_stack_manifest(manifest_path, minimum_frames=5)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        failures.append(f"stack contract invalid: {error}")

    controls = synthetic_fixture_report()
    regular_rejected = controls["regularTilingNegativeControl"]["rejected"] is True
    broadband_passed = controls["finiteHBroadbandPositiveControl"]["passed"] is True
    if not regular_rejected:
        failures.append("frozen regular local-box lattice negative control was not rejected")
    if not broadband_passed:
        failures.append("frozen finite-H broadband positive control was falsely rejected")

    rows: list[dict[str, object]] = []
    activity_levels: list[float] = []
    for index, frame in enumerate(manifest.get("frames", [])):
        path = manifest_path.parent / str(frame.get("path", ""))
        sidecar = Path(str(path) + ".json")
        if not path.is_file() or not sidecar.is_file():
            failures.append(f"frame {index}: artifact pair missing")
            continue
        metadata = json.loads(sidecar.read_text(encoding="utf-8"))
        width, height = int(metadata["width"]), int(metadata["height"])
        raw = np.fromfile(path, dtype="<f4")
        if raw.size != width * height * 4:
            failures.append(f"{path.name}: wrong float count {raw.size}")
            continue
        atlas = raw.reshape(height, width, 4)
        mapping = metadata.get("mapping", {})
        if mapping.get("contract") != ATLAS_MAPPING_CONTRACT:
            failures.append(f"{path.name}: stale/non-axisymmetric mapping contract")
        if mapping.get("globalAzimuthalMorphologyApplied") is not False:
            failures.append(f"{path.name}: local-box morphology was mapped globally")
        if mapping.get("globalFourierPhaseSurrogateApplied") is not False:
            failures.append(f"{path.name}: global Fourier phase surrogate active")
        if mapping.get("globalShearWindingApplied") is not False:
            failures.append(f"{path.name}: global shear winding active")
        if not np.all(np.isfinite(atlas)):
            failures.append(f"{path.name}: non-finite atlas values")

        first = atlas[0, 0]
        spatial_deviation = np.max(np.abs(atlas - first[None, None, :]), axis=(0, 1))
        if np.any(spatial_deviation != 0.0):
            failures.append(f"{path.name}: schema-v3 atlas carries a spatial phase {spatial_deviation.tolist()}")
        if first[0] != 1.0:
            failures.append(f"{path.name}: bootstrap temperature multiplier is not exactly one")
        if first[2] != 0.0 or first[3] != 1.0:
            failures.append(f"{path.name}: local velocity phase leaked into global flow")

        interpretation = metadata.get("sourceInterpretation", {})
        if (
            interpretation.get("activityIsTeff") is not False
            or interpretation.get("temperatureIsTeff") is not False
            or interpretation.get("radiativePhotosphere") is not False
            or interpretation.get("globalMorphologyProvided") is not False
        ):
            failures.append(f"{path.name}: bootstrap source interpretation is overstated")
        stats = metadata.get("activityStatistics", {})
        measured = stats.get("measuredSurface", {}) if isinstance(stats, dict) else {}
        normalization = stats.get("normalization", {}) if isinstance(stats, dict) else {}
        normalized_mean = normalization.get("normalizedMean") if isinstance(normalization, dict) else None
        if not isinstance(normalized_mean, (int, float)) or abs(float(normalized_mean) - float(first[1])) > 2.0e-7:
            failures.append(f"{path.name}: atlas diagnostic is not bound to measured normalized mean stress")
        for key in ("mean", "variance", "standardDeviation", "coefficientOfVariation"):
            if not isinstance(measured.get(key), (int, float)) or not np.isfinite(float(measured[key])):
                failures.append(f"{path.name}: measured one-point {key} missing")

        high_metrics = high_order_periodicity_metrics(atlas[..., 1], radius_grid(metadata), mapping)
        failures.extend(high_order_failures(high_metrics, path.name))
        activity_levels.append(float(first[1]))
        rows.append({
            "frame": path.name,
            "orbit": frame.get("orbit"),
            "axisymmetricActivityLevel": float(first[1]),
            "temperatureMultiplier": float(first[0]),
            "maximumSpatialDeviationByChannel": spatial_deviation.tolist(),
            "highOrderPeriodicity": high_metrics,
            "measuredActivityMoments": measured,
        })

    if len(activity_levels) >= 2 and max(activity_levels) - min(activity_levels) <= 1.0e-7:
        failures.append("measured mean-stress playback time series is numerically constant")
    if manifest.get("mappingContract") != ATLAS_MAPPING_CONTRACT:
        failures.append("manifest does not bind the active axisymmetric mapping contract")
    if manifest.get("scientificLabel") != BOOTSTRAP_SCIENTIFIC_LABEL:
        failures.append("bootstrap scientific label is missing or stale")

    report = {
        "passed": not failures,
        "skipped": False,
        "artifactGuardOnly": True,
        "isMRIPhysicsValidation": False,
        "mappingContract": ATLAS_MAPPING_CONTRACT,
        "manifest": str(manifest_path),
        "frames": rows,
        "activityLevels": activity_levels,
        "syntheticControls": controls,
        "frozenRegularTilingNegativeControlRejected": regular_rejected,
        "finiteHBroadbandPositiveControlPassed": broadband_passed,
        "bootstrapTemperatureExactlyUnity": all(row["temperatureMultiplier"] == 1.0 for row in rows),
        "globalMorphologyClaim": False,
        "claim": "bootstrap retains measured axisymmetric one-point moments only; no local-box spatial phase is painted onto the disk",
        "failures": failures,
    }
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={out}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
