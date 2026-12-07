#!/usr/bin/env python3
"""Render a face-on MRI fixture and reject renderer-created global arms.

This is an artifact guard, not MRI-physics validation.  A face-on
Schwarzschild view removes line-of-sight orbital beaming from the test, so a
large m=1..4 residual would indicate source/bridge/renderer morphology rather
than a physical Doppler crescent.
"""
from __future__ import annotations

from metal_trace_source import read_source

import argparse
import hashlib
import json
import os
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
    ]
    for candidate in candidates:
        if not candidate or Path(candidate).resolve() == Path(sys.executable).resolve():
            continue
        if subprocess.run([candidate, "-c", "import numpy"], capture_output=True).returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "Blackhole/scripts"))

from build_shearing_box_atlas import ATLAS_MAPPING_CONTRACT  # noqa: E402
from build_shearing_box_atlas_stack import validate_stack_manifest  # noqa: E402
from mri_morphology_metrics import (  # noqa: E402
    high_order_failures,
    high_order_periodicity_metrics,
    synthetic_fixture_report,
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def artifact_record(path: Path) -> dict[str, object]:
    return {
        "path": str(path),
        "exists": path.is_file(),
        "byteCount": path.stat().st_size if path.is_file() else None,
        "sha256": sha256(path) if path.is_file() else None,
    }


def write_process_log(
    path: Path, command: list[str], completed: subprocess.CompletedProcess[str]
) -> None:
    path.write_text(
        "commandJSON=" + json.dumps(command, ensure_ascii=False) + "\n\n"
        + "STDOUT\n" + completed.stdout
        + "\nSTDERR\n" + completed.stderr,
        encoding="utf-8",
    )


def validate_profile7_metadata(
    path: Path, label: str, failures: list[str]
) -> dict[str, object]:
    if not path.is_file():
        failures.append(f"{label} renderer produced no source-contract metadata")
        return {}
    try:
        metadata = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        failures.append(f"{label} source-contract metadata is unreadable: {error}")
        return {}

    expected_zero = {
        "diskTurbulence": 0.0,
        "diskTurbulenceInner": 0.0,
        "diskTurbulenceOuter": 0.0,
        "diskPrecisionTexture": 0.0,
        "diskCloudCoverage": 0.0,
        "diskCloudOpticalDepth": 0.0,
    }
    for key, expected in expected_zero.items():
        value = metadata.get(key)
        if (
            not isinstance(value, (int, float))
            or not np.isfinite(value)
            or abs(float(value) - expected) > 1.0e-12
        ):
            failures.append(
                f"{label} profile 7 metadata has nonzero procedural source field {key}"
            )

    expected_flags = {
        "proceduralDiskTurbulenceEnabled": False,
        "proceduralPrecisionTextureEnabled": False,
        "proceduralCloudEnabled": False,
        "proceduralPCDEnabled": False,
        "phenomenologicalAtlasHotSkinEnabled": False,
    }
    for key, expected in expected_flags.items():
        if metadata.get(key) != expected:
            failures.append(f"{label} profile 7 metadata does not disable {key}")
    if metadata.get("realismProfile") != "mri-shearing-box-data-v1":
        failures.append(f"{label} metadata did not bind realism profile 7")
    if metadata.get("intrinsicSourceContract") != "mri-data-only-v1":
        failures.append(f"{label} profile 7 metadata lost the MRI data-only contract")
    return metadata


def balanced_block_after(text: str, marker: str) -> str:
    marker_index = text.index(marker)
    start = text.index("{", marker_index)
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    raise ValueError(f"unterminated source block after {marker}")


def atlas_visible_trace_bypasses_procedural_bridge() -> bool:
    source = read_source(ROOT / "Blackhole/Metal/volume_rt.metal")
    disk_models = (ROOT / "Blackhole/Metal/disk_models.metal").read_text(
        encoding="utf-8"
    )
    compose = (ROOT / "Blackhole/Metal/Compose/helpers.metalh").read_text(
        encoding="utf-8"
    )
    source_helper = balanced_block_after(
        disk_models,
        "static inline float2 disk_mri_atlas_surface_source",
    )
    source_filter = balanced_block_after(
        disk_models,
        "static inline float4 disk_sample_atlas_source_filtered",
    )
    helper_executable = "\n".join(
        line.split("//", 1)[0] for line in source_helper.splitlines()
    )
    filter_executable = "\n".join(
        line.split("//", 1)[0] for line in source_filter.splitlines()
    )
    if "disk_sample_atlas_source_filtered" not in helper_executable:
        return False
    if any(
        forbidden in helper_executable or forbidden in filter_executable
        for forbidden in (
            "disk_set_noise_and_bridge",
            "disk_sample_probe_pos",
            "disk_cloud_noise",
        )
    ):
        return False
    # The Schwarzschild and Kerr surface routes share one store function.
    for function in ("trace_store_surface_hit",):
        function_block = balanced_block_after(source, f"static inline void {function}")
        atlas_block = balanced_block_after(function_block, "if (atlasVisibleReference)")
        sampled_atlas_block = balanced_block_after(
            atlas_block,
            "if (P.diskAtlasDensityBlend > 1e-6)",
        )
        executable_lines = "\n".join(
            line.split("//", 1)[0] for line in atlas_block.splitlines()
        )
        sampled_executable_lines = "\n".join(
            line.split("//", 1)[0] for line in sampled_atlas_block.splitlines()
        )
        if "info.noise = 0.0;" not in executable_lines:
            return False
        if "disk_mri_atlas_surface_source" not in sampled_executable_lines:
            return False
        if any(
            forbidden in executable_lines
            for forbidden in (
                "disk_set_noise_and_bridge",
                "disk_sample_probe_pos",
                "disk_cloud_noise",
            )
        ):
            return False
    thin_emission = balanced_block_after(
        compose,
        "static inline ThinSpectralEmission comp_thin_spectral_emission",
    )
    profile_56_source = balanced_block_after(
        thin_emission,
        "if (thinVisibleReference && (C.realismProfile == 5u || C.realismProfile == 6u))",
    )
    # Every PCD tuple read and procedural heating-field evaluation must remain
    # lexically inside the profile-5/6 source branch.  Profile 7 may retain the
    # measured atlas activity as a diagnostic, but cannot evaluate either
    # procedural source family or the additive phenomenological atlas skin.
    for token in ("P.pcdSource", "comp_thin_spectral_heating_field"):
        if thin_emission.count(token) != profile_56_source.count(token):
            return False
    if "bool pcdMode = (C.realismProfile == 6u);" not in profile_56_source:
        return False
    if (
        "if (thinVisibleReference\n"
        "        && C.realismProfile != 7u\n"
        "        && P.diskAtlasMode != 0u"
    ) not in thin_emission:
        return False
    return True


def read_linear_rgba(path: Path, width: int, height: int) -> np.ndarray:
    values = np.fromfile(path, dtype="<f4")
    expected = width * height * 4
    if values.size != expected:
        raise ValueError(
            f"wrong linear32f32 payload: {values.size} floats, expected {expected}"
        )
    image = values.reshape(height, width, 4).astype(np.float64)
    if not np.all(np.isfinite(image)):
        raise ValueError("linear32f32 morphology source contains non-finite values")
    if np.any(image[..., :3] < 0.0):
        raise ValueError("linear32f32 morphology source contains negative radiance")
    return image


def read_p6(path: Path) -> np.ndarray:
    data = path.read_bytes()
    index = 0

    def token() -> bytes:
        nonlocal index
        while index < len(data):
            if data[index:index + 1] == b"#":
                index = data.find(b"\n", index) + 1
            elif data[index] in b" \t\r\n":
                index += 1
            else:
                break
        start = index
        while index < len(data) and data[index] not in b" \t\r\n":
            index += 1
        return data[start:index]

    if token() != b"P6":
        raise ValueError("renderer output is not a binary P6 PPM")
    width, height, maximum = int(token()), int(token()), int(token())
    while index < len(data) and data[index] in b" \t\r\n":
        index += 1
    if maximum != 255:
        raise ValueError(f"expected 8-bit PPM, got max={maximum}")
    pixels = np.frombuffer(data, dtype=np.uint8, offset=index)
    if pixels.size != width * height * 3:
        raise ValueError(f"wrong PPM payload: {pixels.size} bytes")
    return pixels.reshape(height, width, 3).astype(np.float64) / 255.0


def bilinear(image: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    x0 = np.floor(x).astype(np.int64)
    y0 = np.floor(y).astype(np.int64)
    x1 = x0 + 1
    y1 = y0 + 1
    if min(x0.min(), y0.min()) < 0 or x1.max() >= image.shape[1] or y1.max() >= image.shape[0]:
        raise ValueError("polar analysis annulus leaves the rendered frame")
    fx, fy = x - x0, y - y0
    return (
        image[y0, x0] * (1.0 - fx) * (1.0 - fy)
        + image[y0, x1] * fx * (1.0 - fy)
        + image[y1, x0] * (1.0 - fx) * fy
        + image[y1, x1] * fx * fy
    )


def polar_luminance_rows(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    luminance = rgb @ np.asarray([0.2126, 0.7152, 0.0722])
    height, width = luminance.shape
    center_x, center_y = 0.5 * (width - 1), 0.5 * (height - 1)
    # The frozen camera maps the direct disk approximately to 0.20..0.45 of
    # the frame width.  Exclude the photon ring and the tapered outer edge.
    radii = np.linspace(0.205 * width, 0.445 * width, 96)
    phi = np.linspace(0.0, 2.0 * np.pi, 2048, endpoint=False)
    rows = []
    for radius in radii:
        rows.append(bilinear(
            luminance,
            center_x + radius * np.cos(phi),
            center_y + radius * np.sin(phi),
        ))
    return np.stack(rows), radii


def annular_modes(rgb: np.ndarray) -> dict[str, float]:
    sampled, _ = polar_luminance_rows(rgb)
    total_power = 0.0
    low_power = 0.0
    per_mode_power = np.zeros(4, dtype=np.float64)
    row_fractions: list[float] = []
    low_m_fractional_rms: list[float] = []
    normalized_rows: list[np.ndarray] = []
    mode_coefficients: list[np.ndarray] = []
    for sampled_values in sampled:
        values = sampled_values.copy()
        mean_luminance = float(np.mean(values))
        values -= mean_luminance
        norm = float(np.linalg.norm(values))
        coefficients = np.fft.rfft(values)
        power = np.abs(coefficients) ** 2
        row_total = float(np.sum(power[1:]))
        row_low = float(np.sum(power[1:5]))
        if abs(mean_luminance) > 1.0e-20:
            low_m_fractional_rms.append(
                float(
                    np.sqrt(2.0 * row_low)
                    / (values.size * abs(mean_luminance))
                )
            )
        if row_total > 1.0e-20:
            row_fractions.append(row_low / row_total)
            total_power += row_total
            low_power += row_low
            per_mode_power += power[1:5]
            normalized_rows.append(values / norm)
            mode_coefficients.append(coefficients)
    if not row_fractions or total_power <= 0.0:
        return {
            "measurableAnnularStructure": False,
            "globalPowerFractionM1To4": 0.0,
            "medianAnnularPowerFractionM1To4": 0.0,
            "p95AnnularPowerFractionM1To4": 0.0,
            "maxAnnularPowerFractionM1To4": 0.0,
            "medianLowMFractionalRMS": 0.0,
            "p95LowMFractionalRMS": 0.0,
            "maxLowMFractionalRMS": 0.0,
            "distantRadialAbsCorrelationP95": 0.0,
            "distantRadialLagMinRows": 0.0,
            "distantRadialLagMaxRows": 0.0,
            "distantSameMPhaseCoherenceM1": 0.0,
            "distantSameMPhaseCoherenceM2": 0.0,
            "distantSameMPhaseCoherenceM3": 0.0,
            "distantSameMPhaseCoherenceM4": 0.0,
            "distantSameMPhaseCoherenceMaxM1To4": 0.0,
            "globalPowerFractionM1": 0.0,
            "globalPowerFractionM2": 0.0,
            "globalPowerFractionM3": 0.0,
            "globalPowerFractionM4": 0.0,
            "distantCoherentPowerFractionM1": 0.0,
            "distantCoherentPowerFractionM2": 0.0,
            "distantCoherentPowerFractionM3": 0.0,
            "distantCoherentPowerFractionM4": 0.0,
            "distantCoherentPowerFractionMaxM1To4": 0.0,
        }
    rows = np.stack(normalized_rows)
    coefficients = np.stack(mode_coefficients)
    lag_min = max(rows.shape[0] // 4, 1)
    lag_max = max(rows.shape[0] // 2, lag_min)
    distant_correlations: list[float] = []
    phase_coherence: dict[str, float] = {}
    for lag in range(lag_min, lag_max + 1):
        distant_correlations.extend(
            np.abs(np.sum(rows[:-lag] * rows[lag:], axis=1)).tolist()
        )
    for mode in range(1, 5):
        values = coefficients[:, mode]
        amplitudes = np.abs(values)
        floor = max(float(np.max(amplitudes)) * 1.0e-3, 1.0e-20)
        unit = values / np.maximum(amplitudes, floor)
        coherences: list[float] = []
        for lag in range(lag_min, lag_max + 1):
            valid = (amplitudes[:-lag] > floor) & (amplitudes[lag:] > floor)
            if int(np.count_nonzero(valid)) >= 8:
                cross_phase = unit[:-lag][valid] * np.conj(unit[lag:][valid])
                coherences.append(float(np.abs(np.mean(cross_phase))))
        phase_coherence[f"distantSameMPhaseCoherenceM{mode}"] = (
            max(coherences) if coherences else 1.0
        )
    coherence_max = max(phase_coherence.values())
    per_mode_fraction = {
        f"globalPowerFractionM{mode}": float(per_mode_power[mode - 1] / total_power)
        for mode in range(1, 5)
    }
    coherent_power = {
        f"distantCoherentPowerFractionM{mode}": (
            per_mode_fraction[f"globalPowerFractionM{mode}"]
            * phase_coherence[f"distantSameMPhaseCoherenceM{mode}"]
        )
        for mode in range(1, 5)
    }
    return {
        "measurableAnnularStructure": True,
        "globalPowerFractionM1To4": low_power / total_power,
        "medianAnnularPowerFractionM1To4": float(np.median(row_fractions)),
        "p95AnnularPowerFractionM1To4": float(np.quantile(row_fractions, 0.95)),
        "maxAnnularPowerFractionM1To4": max(row_fractions),
        "medianLowMFractionalRMS": (
            float(np.median(low_m_fractional_rms))
            if low_m_fractional_rms else 0.0
        ),
        "p95LowMFractionalRMS": (
            float(np.quantile(low_m_fractional_rms, 0.95))
            if low_m_fractional_rms else 0.0
        ),
        "maxLowMFractionalRMS": (
            max(low_m_fractional_rms) if low_m_fractional_rms else 0.0
        ),
        "distantRadialLagMinRows": float(lag_min),
        "distantRadialLagMaxRows": float(lag_max),
        "distantRadialAbsCorrelationP95": float(np.quantile(distant_correlations, 0.95)),
        **phase_coherence,
        "distantSameMPhaseCoherenceMaxM1To4": coherence_max,
        **per_mode_fraction,
        **coherent_power,
        "distantCoherentPowerFractionMaxM1To4": max(coherent_power.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--derived-data", default=os.environ.get("BH_DERIVED_DATA_PATH", "/tmp/BlackholeDD_rebuild"))
    parser.add_argument(
        "--configuration",
        choices=("Release", "PreviewRelease"),
        default=os.environ.get("BH_BUILD_CONFIGURATION", "Release"),
    )
    parser.add_argument("--out-dir", default="/private/tmp/bh_mri_render_morphology")
    parser.add_argument("--width", type=int, default=512)
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument(
        "--atlas-stack",
        default=str(ROOT / "data/mri/atlas_stack/manifest.json"),
        help="validated schema-v3 MRI atlas-stack manifest",
    )
    parser.add_argument("--legacy-atlas-control", default="")
    parser.add_argument("--legacy-image-control", default="")
    args = parser.parse_args()
    if args.width < 256:
        raise SystemExit("--width must be >=256 for the annular FFT gate")

    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    output = out_dir / "mri_faceon.ppm"
    preview = out_dir / "mri_faceon.png"
    scientific_master = out_dir / "mri_faceon.linear32f32"
    rejected_pcd_dir = out_dir / "rejected_pcd"
    rejected_pcd_dir.mkdir(parents=True, exist_ok=True)
    minimum_log = out_dir / "mri_faceon_minimum.log"
    manifest = Path(args.atlas_stack).expanduser().resolve()
    if not manifest.is_file():
        raise SystemExit(f"missing MRI atlas manifest: {manifest}")
    failures: list[str] = []
    atlas_trace_bypass = False
    try:
        atlas_trace_bypass = atlas_visible_trace_bypasses_procedural_bridge()
    except (OSError, ValueError) as error:
        failures.append(f"could not inspect the atlas-visible trace branch: {error}")
    if not atlas_trace_bypass:
        failures.append(
            "atlas-visible surface trace still evaluates the discarded procedural noise/cloud bridge"
        )
    try:
        stack = validate_stack_manifest(manifest, minimum_frames=5)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        stack = json.loads(manifest.read_text(encoding="utf-8"))
        failures.append(f"active MRI stack contract failed: {error}")
    frames = stack.get("frames", [])
    if not frames:
        raise SystemExit(f"MRI atlas manifest has no frames: {manifest}")
    atlas = manifest.parent / str(frames[0].get("path", ""))
    atlas_metadata_path = Path(str(atlas) + ".json")
    atlas_metadata = (
        json.loads(atlas_metadata_path.read_text(encoding="utf-8"))
        if atlas_metadata_path.is_file() else {}
    )
    mapping = atlas_metadata.get("mapping", {})
    synthetic_controls = synthetic_fixture_report()
    regular_control_rejected = synthetic_controls["regularTilingNegativeControl"]["rejected"] is True
    broadband_control_passed = synthetic_controls["finiteHBroadbandPositiveControl"]["passed"] is True
    if not regular_control_rejected:
        failures.append("regular box-lattice negative control was not rejected")
    if not broadband_control_passed:
        failures.append("finite-H broadband positive control was falsely rejected")
    atlas_high_metrics: dict[str, float] = {}
    if atlas.is_file() and atlas_metadata:
        raw_atlas = np.fromfile(atlas, dtype="<f4")
        atlas_width, atlas_height = int(atlas_metadata["width"]), int(atlas_metadata["height"])
        atlas_array = raw_atlas.reshape(atlas_height, atlas_width, 4)
        tex_y = (np.arange(atlas_height, dtype=np.float64) + 0.5) / atlas_height
        atlas_radii = float(atlas_metadata["rNormMin"]) + (
            float(atlas_metadata["rNormMax"]) - float(atlas_metadata["rNormMin"])
        ) * np.power(tex_y, 1.0 / float(atlas_metadata["rNormWarp"]))
        atlas_high_metrics = high_order_periodicity_metrics(atlas_array[..., 1], atlas_radii, mapping)
        failures.extend(high_order_failures(atlas_high_metrics, "active-axisymmetric-atlas"))
        if mapping.get("contract") != ATLAS_MAPPING_CONTRACT:
            failures.append("active atlas does not use axisymmetric-local-moments-v1")
        if np.any(atlas_array != atlas_array[0, 0][None, None, :]):
            failures.append("active atlas still contains a local-box spatial phase")

    legacy_atlas_control: dict[str, object] = {"requested": False}
    if args.legacy_atlas_control:
        legacy_path = Path(args.legacy_atlas_control).expanduser().resolve()
        legacy_sidecar = Path(str(legacy_path) + ".json")
        legacy_meta = json.loads(legacy_sidecar.read_text(encoding="utf-8"))
        legacy_array = np.fromfile(legacy_path, dtype="<f4").reshape(
            int(legacy_meta["height"]), int(legacy_meta["width"]), 4
        )
        legacy_y = (np.arange(int(legacy_meta["height"]), dtype=np.float64) + 0.5) / int(legacy_meta["height"])
        legacy_radii = float(legacy_meta["rNormMin"]) + (
            float(legacy_meta["rNormMax"]) - float(legacy_meta["rNormMin"])
        ) * np.power(legacy_y, 1.0 / float(legacy_meta["rNormWarp"]))
        legacy_metrics = high_order_periodicity_metrics(
            legacy_array[..., 1], legacy_radii, legacy_meta.get("mapping", {})
        )
        legacy_failures = high_order_failures(legacy_metrics, "legacy-mapped-atlas")
        legacy_atlas_control = {
            "requested": True,
            "path": str(legacy_path),
            "metrics": legacy_metrics,
            "rejected": bool(legacy_failures),
            "reasons": legacy_failures,
        }
        if not legacy_failures:
            failures.append("supplied legacy mapped atlas was not rejected by the high-order gate")
    common_command = [
        str(ROOT / "Blackhole/run_pipeline.sh"),
        "--source-model", "mri-shearing-box-disk-v1",
        "--realism-profile", "mri-shearing-box-data-v1",
        "--disk-atlas", str(atlas),
        "--disk-atlas-stack", str(manifest),
        "--presentation", "scientific",
        "--look", "linear",
        "--realism-debug", "off",
        "--quality", "preview",
        "--width", str(args.width), "--height", str(args.width),
        "--camX", "0", "--camY", "0", "--camZ", "25",
        "--fov", "45",
        # At this distant face-on event, 800 steps leaves a large fraction of
        # otherwise regular escape rays unresolved.  The terminal-ledger
        # contract forbids treating those step-limit rays as background, so
        # give the scientific morphology fixture a converged ray budget.
        "--maxSteps", "3200", "--h", "0.04",
    ]
    command = [
        *common_command,
        "--scientific-master-out", str(scientific_master),
        "--output", str(output),
    ]
    if args.no_build:
        command.append("--no-build")
    pcd_negative_specs = [
        ("density-exp", "--pcd-density-exp", "3"),
        ("emissivity-scale", "--pcd-emissivity-scale", "5"),
        ("opacity-scale", "--pcd-opacity-scale", "6"),
        ("seed", "--pcd-seed", "1048573"),
        ("structure-scale", "--pcd-structure-scale", "3"),
        ("spiral-amp", "--pcd-spiral-amp", "1"),
        ("spiral-pitch", "--pcd-spiral-pitch", "14"),
        ("clump-contrast", "--pcd-clump-contrast", "1"),
        ("hot-crescent", "--pcd-hot-crescent", "1"),
    ]
    pcd_negative_controls: list[dict[str, object]] = []
    for name, flag, value in pcd_negative_specs:
        rejected_output = rejected_pcd_dir / f"{name}.ppm"
        rejected_master = rejected_pcd_dir / f"{name}.linear32f32"
        rejected_log = rejected_pcd_dir / f"{name}.log"
        command_sentry = rejected_pcd_dir / f"{name}.renderer-command"
        pcd_negative_controls.append(
            {
                "name": name,
                "flag": flag,
                "value": value,
                "output": rejected_output,
                "master": rejected_master,
                "metadata": Path(str(rejected_master) + ".json"),
                "log": rejected_log,
                "commandSentry": command_sentry,
                "command": [
                    *common_command,
                    "--scientific-master-out", str(rejected_master),
                    "--output", str(rejected_output),
                    flag, value,
                    # Profile 7 is data-only.  Every explicit PCD source
                    # control is a negative admission case and must fail before
                    # ParamsBuilder or the renderer can run.
                    "--no-build",
                ],
            }
        )

    # Never accept evidence left by an earlier invocation.  Remove artifacts
    # from older multi-pass versions of this gate as well, then require every
    # procedural-source mutation to fail before creating a new artifact.
    stale_targets = [
        output,
        Path(str(output) + ".exposure_debug.json"),
        preview,
        scientific_master,
        Path(str(scientific_master) + ".json"),
        # Remove names emitted by the first (invalid combined HDR/collision)
        # version of this gate so a rerun directory is unambiguous.
        out_dir / "mri_faceon_collisions.bin",
        out_dir / "mri_faceon_collisions.bin.json",
        out_dir / "mri_faceon_pcd_max_collisions.bin",
        out_dir / "mri_faceon_pcd_max_collisions.bin.json",
        minimum_log,
        out_dir / "mri_render_morphology_metrics.json",
    ]
    for control in pcd_negative_controls:
        rejected_output = control["output"]
        rejected_master = control["master"]
        rejected_metadata = control["metadata"]
        rejected_log = control["log"]
        command_sentry = control["commandSentry"]
        assert isinstance(rejected_output, Path)
        assert isinstance(rejected_master, Path)
        assert isinstance(rejected_metadata, Path)
        assert isinstance(rejected_log, Path)
        assert isinstance(command_sentry, Path)
        stale_targets.extend(
            [
                rejected_output,
                Path(str(rejected_output) + ".exposure_debug.json"),
                rejected_master,
                rejected_metadata,
                rejected_log,
                command_sentry,
            ]
        )
    for stale_target in stale_targets:
        try:
            stale_target.unlink()
        except FileNotFoundError:
            pass
    env = os.environ.copy()
    env["BH_DERIVED_DATA_PATH"] = args.derived_data
    env["BH_BUILD_CONFIGURATION"] = args.configuration
    # pipeline_eta.py suppresses successful child output unless relay=always.
    # Retain the resolved configuration for the positive-path evidence and to
    # prove that rejected procedural mutations never reached ParamsBuilder.
    env["BH_ETA_RELAY"] = "always"
    env["BH_ETA_HISTORY"] = str(out_dir / "eta_history.json")
    if args.configuration == "PreviewRelease":
        env["BH_ALLOW_PREVIEW_FAST_MATH"] = "1"
    else:
        env.pop("BH_ALLOW_PREVIEW_FAST_MATH", None)
    proc = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True)
    write_process_log(minimum_log, command, proc)
    combined = proc.stdout + proc.stderr
    if proc.returncode != 0:
        failures.append(f"neutral profile-7 production render failed: {combined[-1200:]}")
    if "source_model     mri-shearing-box-disk-v1" not in combined:
        failures.append("neutral pipeline did not report the isolated MRI source model")

    pcd_negative_results: list[dict[str, object]] = []
    for control in pcd_negative_controls:
        control_command = control["command"]
        control_flag = control["flag"]
        control_output = control["output"]
        control_master = control["master"]
        control_metadata = control["metadata"]
        control_log = control["log"]
        command_sentry = control["commandSentry"]
        assert isinstance(control_command, list)
        assert isinstance(control_flag, str)
        assert isinstance(control_output, Path)
        assert isinstance(control_master, Path)
        assert isinstance(control_metadata, Path)
        assert isinstance(control_log, Path)
        assert isinstance(command_sentry, Path)
        control_env = env.copy()
        control_env["BH_PRINT_CMD"] = str(command_sentry)
        control_proc = subprocess.run(
            control_command,
            cwd=ROOT,
            env=control_env,
            text=True,
            capture_output=True,
        )
        write_process_log(control_log, control_command, control_proc)
        control_combined = control_proc.stdout + control_proc.stderr
        artifacts_absent = all(
            not path.exists()
            for path in (
                control_output,
                Path(str(control_output) + ".exposure_debug.json"),
                control_master,
                control_metadata,
                command_sentry,
            )
        )
        rejected = (
            control_proc.returncode == 2
            and control_flag in control_combined
            and "source contract rejects" in control_combined
            and "profile 7 is data-only" in control_combined
            and "== Pipeline ==" not in control_combined
            and "== Stage 1/1 - Swift ==" not in control_combined
            and "pcd=(" not in control_combined
            and artifacts_absent
        )
        if not rejected:
            failures.append(
                f"profile 7 did not reject {control_flag} before renderer "
                f"admission without artifacts: {control_combined[-1200:]}"
            )
        pcd_negative_results.append(
            {
                "name": control["name"],
                "flag": control_flag,
                "value": control["value"],
                "command": control_command,
                "exitCode": control_proc.returncode,
                "rejectedBeforeRenderer": rejected,
                "artifactsAbsent": artifacts_absent,
                "output": artifact_record(control_output),
                "scientificMaster": artifact_record(control_master),
                "metadata": artifact_record(control_metadata),
                "rendererCommandSentry": artifact_record(command_sentry),
                "log": artifact_record(control_log),
            }
        )
    metrics: dict[str, object] = {}
    render_radial_periodicity: dict[str, object] = {
        "computed": False,
        "reason": (
            "image-plane radius is not Boyer-Lindquist source radius; "
            "a source-radius diagnostic buffer is required before applying "
            "local-H radial-frequency thresholds to a lensed render"
        ),
    }
    if scientific_master.is_file():
        try:
            # Morphology is a source/transport contract.  Measure the
            # pre-interpreter linear radiance rather than the quantized PPM so
            # exposure, display mapping, and 8-bit contouring cannot create a
            # false narrow-band radial signal in an otherwise axisymmetric
            # scientific frame.
            morphology_rgb = read_linear_rgba(
                scientific_master,
                args.width,
                args.width,
            )[..., :3]
            metrics = annular_modes(morphology_rgb)
            if metrics["globalPowerFractionM1To4"] >= 0.05:
                failures.append("render contains excessive integrated m=1..4 power")
            if metrics["p95AnnularPowerFractionM1To4"] >= 0.15:
                failures.append("render contains a coherent low-m arm in too many annuli")
            if metrics["distantRadialAbsCorrelationP95"] >= 0.75:
                failures.append("distant rendered annuli have excessive radial correlation")
            # Phase is undefined when a mode has negligible amplitude.  Gate
            # the coherent *power* rather than raw unit-phase alignment so an
            # axisymmetric image cannot fail because roundoff gives m=2 a
            # formally perfect phase.
            if metrics["distantCoherentPowerFractionMaxM1To4"] >= 0.02:
                failures.append("a power-bearing low-m phase remains coherent across distant rendered annuli")
        except (ValueError, OSError) as exc:
            failures.append(str(exc))
    else:
        failures.append("renderer produced no pre-interpreter linear radiance output")

    if output.is_file():
        png = subprocess.run(
            [
                sys.executable,
                str(ROOT / "Blackhole/scripts/ppm_to_png.py"),
                "--input", str(output),
                "--output", str(preview),
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        if png.returncode != 0 or not preview.is_file():
            failures.append("failed to create face-on PNG evidence")

    # HDR-intermediate renders bind source-contract metadata to <linear32>.json.
    metadata_path = Path(str(scientific_master) + ".json")
    failure_count = len(failures)
    metadata = validate_profile7_metadata(
        metadata_path, "neutral scientific-master", failures
    )
    metadata_contract_passed = len(failures) == failure_count

    positive_artifacts = {
        "ppm": output,
        "scientificMasterLinear32F32": scientific_master,
    }
    positive_artifact_evidence = {
        label: artifact_record(path) for label, path in positive_artifacts.items()
    }
    for label, path in positive_artifacts.items():
        if not path.is_file():
            failures.append(f"neutral profile-7 render produced no {label} artifact")

    procedural_mutation_artifacts_absent = all(
        bool(result["artifactsAbsent"]) for result in pcd_negative_results
    )
    if not procedural_mutation_artifacts_absent:
        failures.append("a rejected profile-7 procedural mutation created an artifact")

    pcd_mutation_admission_gate = (
        proc.returncode == 0
        and len(pcd_negative_results) == len(pcd_negative_specs)
        and all(
            bool(result["rejectedBeforeRenderer"])
            for result in pcd_negative_results
        )
        and metadata_contract_passed
        and procedural_mutation_artifacts_absent
        and all(path.is_file() for path in positive_artifacts.values())
    )

    legacy_image_control: dict[str, object] = {"requested": False}
    if args.legacy_image_control:
        legacy_image = Path(args.legacy_image_control).expanduser().resolve()
        try:
            legacy_rows, _ = polar_luminance_rows(read_p6(legacy_image))
            legacy_image_metrics = high_order_periodicity_metrics(
                legacy_rows, np.linspace(1.05, 9.0, legacy_rows.shape[0]), mapping
            )
            legacy_image_failures = high_order_failures(legacy_image_metrics, "legacy-mapped-render")
            legacy_image_control = {
                "requested": True,
                "path": str(legacy_image),
                "metrics": legacy_image_metrics,
                "rejected": bool(legacy_image_failures),
                "reasons": legacy_image_failures,
            }
            if not legacy_image_failures:
                failures.append("supplied legacy mapped image was not rejected by the high-order gate")
        except (OSError, ValueError) as error:
            failures.append(f"legacy mapped image control unreadable: {error}")

    binary = Path(args.derived_data) / "Build/Products" / args.configuration / "Blackhole"
    report = {
        "passed": not failures,
        "artifactGuardOnly": True,
        "isMRIPhysicsValidation": False,
        "morphologyAnalysisSource": "scientific-master-linear32f32-pre-interpreter",
        "productionRendererExecuted": (
            proc.returncode == 0
            and output.is_file()
            and scientific_master.is_file()
        ),
        "acceptedProductionRenderCount": 1 if proc.returncode == 0 else 0,
        "failures": failures,
        "metrics": metrics,
        "renderRadialPeriodicityMetrics": render_radial_periodicity,
        "activeAtlasHighOrderPeriodicityMetrics": atlas_high_metrics,
        "syntheticHighOrderControls": synthetic_controls,
        "regularTilingNegativeControlRejected": regular_control_rejected,
        "finiteHBroadbandPositiveControlPassed": broadband_control_passed,
        "atlasVisibleTraceBypassesProceduralBridge": atlas_trace_bypass,
        "legacyMappedAtlasControl": legacy_atlas_control,
        "legacyMappedImageControl": legacy_image_control,
        "thresholds": {
            "globalM1To4Max": 0.05,
            "annularP95M1To4Max": 0.15,
            "distantRadialAbsCorrelationP95Max": 0.75,
            "distantCoherentPowerFractionM1To4Max": 0.02,
        },
        "command": command,
        "pcdControlMutationAdmissionGate": {
            "passed": pcd_mutation_admission_gate,
            "claimUnderTest": (
                "profile 7 admits only neutral data-driven source controls; "
                "all nine procedural PCD controls are rejected before "
                "ParamsBuilder and create no render artifacts"
            ),
            "neutralScientificMaster": {
                "command": command,
                "rendererExecuted": proc.returncode == 0,
                "metadataContractPassed": metadata_contract_passed,
                "metadata": str(metadata_path),
                "metadataArtifact": artifact_record(metadata_path),
                "log": artifact_record(minimum_log),
            },
            "negativeControls": pcd_negative_results,
            "negativeControlRendererInvocationCount": sum(
                0 if bool(result["rejectedBeforeRenderer"]) else 1
                for result in pcd_negative_results
            ),
            "allRejectedBeforeRendererPlanning": all(
                bool(result["rejectedBeforeRenderer"])
                for result in pcd_negative_results
            ),
            "positiveArtifacts": positive_artifact_evidence,
            "rejectedMutationArtifactsAbsent": procedural_mutation_artifacts_absent,
            "sourceContractEvidence": {
                key: metadata.get(key) for key in (
                    "realismProfile", "intrinsicSourceContract",
                    "proceduralDiskTurbulenceEnabled",
                    "proceduralPrecisionTextureEnabled", "proceduralCloudEnabled",
                    "proceduralPCDEnabled", "phenomenologicalAtlasHotSkinEnabled",
                )
            },
        },
        "buildConfiguration": args.configuration,
        "binary": str(binary),
        "binarySHA256": sha256(binary) if binary.is_file() else None,
        "image": str(output),
        "imageSHA256": sha256(output) if output.is_file() else None,
        "imagePreview": str(preview),
        "imagePreviewSHA256": sha256(preview) if preview.is_file() else None,
        "metadata": str(metadata_path),
        "sourceContractEvidence": {
            key: metadata.get(key) for key in (
                "realismProfile", "intrinsicSourceContract",
                "diskTurbulence", "diskTurbulenceInner", "diskTurbulenceOuter",
                "diskPrecisionTexture", "diskCloudCoverage", "diskCloudOpticalDepth",
                "proceduralDiskTurbulenceEnabled", "proceduralPrecisionTextureEnabled",
                "proceduralCloudEnabled", "proceduralPCDEnabled",
                "phenomenologicalAtlasHotSkinEnabled",
            )
        },
        "azimuthalFilamentInterpretation": "not provided by axisymmetric-local-moments-v1",
        "claim": (
            "bootstrap renderer receives no local-box spatial phase; face-on "
            "output has no gated low/high-order periodic lattice; profile 7 "
            "rejects procedural PCD source controls before rendering"
        ),
    }
    report_path = out_dir / "mri_render_morphology_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({key: report[key] for key in (
        "passed", "artifactGuardOnly", "productionRendererExecuted", "failures", "metrics"
    )}, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
