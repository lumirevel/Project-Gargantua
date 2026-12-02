#!/usr/bin/env python3
"""Adversarial executable gate for scientific/camera-raw presentation purity.

The test feeds one deterministic linear HDR/depth buffer through the real Metal
compose path. Neutral spellings of each audit mode must be pixel-identical, and
every explicitly cinematic/sensor camera control must be rejected before an
output image is produced. The labeled scientific ``structure`` diagnostic and
dedicated ``--sensor-*`` camera-RAW sidecar controls are intentionally outside
this compose-layer gate.
"""

from __future__ import annotations

import argparse
import array
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
RUN_PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default="/private/tmp/bh_scientific_camera_effect_rejection")
    parser.add_argument("--width", type=int, default=48)
    parser.add_argument("--height", type=int, default=28)
    parser.add_argument("--no-build", action="store_true")
    return parser.parse_args()


def write_hdr(path: Path, width: int, height: int) -> None:
    values = array.array("f")
    for y in range(height):
        v = (y + 0.5) / height
        for x in range(width):
            u = (x + 0.5) / width
            dx = u - 0.52
            dy = (v - 0.48) * 1.7
            radius = math.sqrt(dx * dx + dy * dy)
            ring = math.exp(-((radius - 0.28) ** 2) / 0.0016)
            crescent = ring * (0.30 + 1.35 * max(1.0 - u, 0.0))
            hot = math.exp(-(((u - 0.26) ** 2) / 0.002 + ((v - 0.55) ** 2) / 0.004))
            background = 0.015 + 0.02 * u + 0.01 * (1.0 - v)
            depth = 4.4 + 3.5 * radius + 0.8 * v
            values.extend(
                (
                    background + 2.0 * crescent + 6.0 * hot,
                    background + 2.4 * crescent + 5.0 * hot,
                    background + 3.3 * crescent + 3.0 * hot,
                    depth,
                )
            )
    if sys.byteorder != "little":
        values.byteswap()
    path.write_bytes(values.tobytes())


def neutral_args(mode: str) -> list[str]:
    return [
        "--presentation", mode,
        "--look", "linear",
        "--exposure-mode", "fixed",
        "--exposure-ev", "0",
        "--background", "off",
        "--dither", "0",
        "--camera-model", "legacy",
        "--camera-profile", "ideal",
        "--camera-psf-sigma", "0",
        "--camera-read-noise", "0",
        "--camera-shot-noise", "0",
        "--camera-flare", "0",
        "--camera-dof-strength", "0",
        "--camera-diffraction", "0",
        "--camera-photon-noise", "off",
    ]


def replace_pair(args: list[str], flag: str, value: str) -> list[str]:
    result = list(args)
    if flag in result:
        index = result.index(flag)
        result[index + 1] = value
    else:
        result.extend((flag, value))
    return result


def image_rmse(a_path: Path, b_path: Path) -> float:
    a = Image.open(a_path).convert("RGB").tobytes()
    b = Image.open(b_path).convert("RGB").tobytes()
    if len(a) != len(b):
        return math.inf
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)) / max(len(a), 1)) / 255.0


def main() -> None:
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    hdr_path = out_dir / "adversarial_input.linear32f32"
    profile_path = out_dir / "nonideal_camera_profile.json"
    write_hdr(hdr_path, args.width, args.height)
    profile_path.write_text(
        json.dumps(
            {
                "name": "adversarial-nonideal",
                "sceneMatrix": [[1.08, 0.0, 0.0], [0.0, 0.96, 0.0], [0.0, 0.0, 0.88]],
                "displayMatrix": [[1.04, 0.01, 0.0], [0.0, 1.0, 0.0], [0.0, 0.02, 0.94]],
                "psfSigmaPixels": 0.9,
                "flareStrength": 0.4,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env.setdefault("BH_DERIVED_DATA_PATH", str(out_dir / "DerivedData"))
    env.setdefault("BH_ETA_HISTORY", str(out_dir / "eta_history.json"))
    common = [
        "bash", str(RUN_PIPELINE),
        "--compose-hdr-in", str(hdr_path),
        "--width", str(args.width),
        "--height", str(args.height),
    ]

    rows: list[dict[str, Any]] = []
    failures: list[str] = []
    built = args.no_build

    def execute(name: str, extra: list[str], expected_code: int, expected_error: str = "") -> Path:
        nonlocal built
        output = out_dir / f"{name}.png"
        output.unlink(missing_ok=True)
        command = common + extra + ["--output", str(output)]
        if built:
            command.append("--no-build")
        completed = subprocess.run(command, cwd=str(ROOT), env=env, text=True, capture_output=True)
        built = True
        passed = completed.returncode == expected_code
        if expected_error:
            passed = passed and expected_error in completed.stderr
        if expected_code != 0:
            passed = passed and not output.exists()
        row = {
            "name": name,
            "command": command,
            "returncode": completed.returncode,
            "expected_returncode": expected_code,
            "expected_error": expected_error,
            "output_exists": output.exists(),
            "stderr_tail": completed.stderr.strip().splitlines()[-12:],
            "passed": passed,
        }
        rows.append(row)
        if not passed:
            failures.append(
                f"{name}: expected code={expected_code}, error={expected_error!r}, "
                f"no_output={expected_code != 0}; got code={completed.returncode}, output={output.exists()}"
            )
        return output

    # Two equivalent neutral spellings per audit mode must remain identical.
    science_min = execute(
        "scientific_neutral_minimal",
        [
            "--presentation", "scientific", "--look", "linear",
            "--exposure-mode", "fixed", "--exposure-ev", "0", "--background", "off",
        ],
        0,
    )
    science_full = execute("scientific_neutral_explicit", neutral_args("scientific"), 0)
    execute(
        "scientific_labeled_structure_diagnostic",
        replace_pair(neutral_args("scientific"), "--look", "structure"),
        0,
    )
    raw_min = execute("camera_raw_neutral_minimal", ["--presentation", "camera-raw"], 0)
    raw_full = execute("camera_raw_neutral_explicit", neutral_args("camera-raw"), 0)

    comparisons: dict[str, float] = {}
    if science_min.exists() and science_full.exists():
        comparisons["scientific_neutral_rmse"] = image_rmse(science_min, science_full)
    else:
        comparisons["scientific_neutral_rmse"] = math.inf
    if raw_min.exists() and raw_full.exists():
        comparisons["camera_raw_neutral_rmse"] = image_rmse(raw_min, raw_full)
    else:
        comparisons["camera_raw_neutral_rmse"] = math.inf
    for label, rmse in comparisons.items():
        if rmse != 0.0:
            failures.append(f"{label}: expected exact pixel identity, got {rmse}")

    adversarial = [
        ("look", "--look", "sensor-filmic"),
        ("camera_model", "--camera-model", "cinematic"),
        ("camera_profile", "--camera-profile", "cinema-digital"),
        ("camera_profile_json", "--camera-profile-json", str(profile_path)),
        ("psf", "--camera-psf-sigma", "0.9"),
        ("read_noise", "--camera-read-noise", "0.02"),
        ("shot_noise", "--camera-shot-noise", "0.05"),
        ("flare", "--camera-flare", "0.7"),
        ("depth_of_field", "--camera-dof-strength", "1.2"),
        ("diffraction", "--camera-diffraction", "0.08"),
        ("photon_noise", "--camera-photon-noise", "on"),
        ("dither", "--dither", "0.75"),
    ]
    for mode, prefix in (("scientific", "scientific"), ("camera-raw", "camera_raw")):
        for label, flag, value in adversarial:
            expected = f"{mode} forbids --camera-photon-noise" if label == "photon_noise" else mode
            execute(
                f"{prefix}_rejects_{label}",
                replace_pair(neutral_args(mode), flag, value),
                3,
                expected,
            )

    report = {
        "phase": "OBS-MODE-01 adversarial scientific/camera-raw presentation purity",
        "passed": not failures,
        "failures": failures,
        "input": str(hdr_path),
        "comparisons": comparisons,
        "rows": rows,
        "contract": [
            "scientific accepts linear output plus the explicitly labeled structure diagnostic; camera-raw accepts only linear output",
            "non-neutral camera model/profile, PSF, display noise, flare, DoF, diffraction, photon noise, dither, or cinematic/sensor look is rejected",
            "dedicated camera-RAW sensor sidecar --sensor-* controls remain a separate device-record path",
        ],
    }
    report_path = out_dir / "scientific_camera_effect_rejection_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "rows"}, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
