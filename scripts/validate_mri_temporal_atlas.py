#!/usr/bin/env python3
"""Validate MRI atlas decorrelation, interpolation, and warm time commands."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

try:
    import h5py
    import numpy as np
except (ImportError, ModuleNotFoundError):
    candidate = str(Path.home() / "opt/anaconda3/bin/python3")
    if Path(candidate).exists() and Path(candidate).resolve() != Path(sys.executable).resolve():
        os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_mri_temporal_atlas")
sys.path.insert(0, str(ROOT / "scripts"))
from mri_identity_fixture import (  # noqa: E402
    FIXTURE_INITIAL_MODEL,
    attach_external_mri_identity,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-build", action="store_true", help="reuse the configured Release binary")
    parser.add_argument("--derived-data", default=os.environ.get("BH_DERIVED_DATA_PATH", "/private/tmp/BlackholeMRIStackEngineDD"))
    parser.add_argument("--configuration", choices=("Release", "PreviewRelease"), default=os.environ.get("BH_BUILD_CONFIGURATION", "Release"))
    return parser.parse_args()


def snapshot(path: Path, phase: float, orbit: float) -> None:
    nx, ny, nz = 13, 19, 9
    x = np.linspace(-2, 2, nx, endpoint=False)
    y = np.linspace(-4, 4, ny, endpoint=False)
    z = np.linspace(-2, 2, nz)
    xx, yy, zz = np.meshgrid(x, y, z, indexing="ij")
    bx = (0.2 + 0.08 * np.sin(1.7 * xx - 0.6 * yy + phase)) * np.exp(-0.15 * zz**2)
    by = -(0.7 + 0.15 * np.cos(0.8 * xx + 1.1 * yy - 0.7 * phase)) * bx
    with h5py.File(path, "w") as h5:
        h5.create_dataset("z", data=z)
        h5.create_dataset("Bx", data=bx)
        h5.create_dataset("By", data=by)
        h5.create_dataset("rho", data=np.exp(-0.5 * zz**2))
        h5.attrs["fixture_only"] = "temporal plumbing, not MHD evidence"
        attach_external_mri_identity(
            h5,
            run_id="temporal-atlas-contract-fixture",
            series_id="temporal-atlas-contract-fixture",
            snapshot_id=f"temporal-fixture-orbit-{orbit:.6f}",
            orbit=orbit,
            grid_shape_xyz=(nx, ny, nz),
            domain_extents_xyz={
                "x": (-2.0, 2.0),
                "y": (-4.0, 4.0),
                "z": (-2.0, 2.0),
            },
        )


def main() -> None:
    args = parse_args()
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    inputs = []
    fixture_orbits = (8.0, 9.5, 12.0)
    for index, (phase, orbit) in enumerate(zip((0.0, 0.9, 1.8), fixture_orbits)):
        path = OUT / f"snapshot_{index}.h5"
        snapshot(path, phase, orbit)
        inputs.extend(["--input", str(path)])
    missing_identity = OUT / "snapshot_missing_identity.h5"
    shutil.copy2(OUT / "snapshot_0.h5", missing_identity)
    with h5py.File(missing_identity, "r+") as h5:
        del h5.attrs["mri_scientific_identity_v1"]
    missing_identity_result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "Blackhole/scripts/build_shearing_box_atlas.py"),
            "--input",
            str(missing_identity),
            "--output",
            str(OUT / "missing_identity.bin"),
            "--width",
            "16",
            "--height",
            "8",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    stack_dir = OUT / "stack"
    subprocess.run([
        sys.executable, str(ROOT / "Blackhole/scripts/build_shearing_box_atlas_stack.py"),
        "--output-dir", str(stack_dir), "--width", "96", "--height", "48", *inputs,
    ], cwd=ROOT, check=True)
    manifest = json.loads((stack_dir / "manifest.json").read_text())
    times = [float(frame["time"]) for frame in manifest["frames"]]
    clamped_time_grid = times == [0.0, 0.375, 1.0]
    arrays = []
    mapping_ok = True
    phase_surrogate_disclosed = True
    no_global_fourier_surrogate = True
    finite_correlation_policy = True
    external_provenance_preserved = (
        manifest.get("sourceClass") == "external-shearing-box"
        and manifest.get("scientificPromotion") is False
        and str(manifest.get("scientificLabel", "")).startswith("external data-backed shearing-box;")
        and manifest.get("simulationInitialPerturbation", {}).get("type")
        == FIXTURE_INITIAL_MODEL
        and manifest.get("scientificIdentity", {}).get("runID")
        == "temporal-atlas-contract-fixture"
        and manifest.get("scientificIdentity", {}).get("seriesID")
        == "temporal-atlas-contract-fixture"
    )
    for frame in manifest["frames"]:
        path = stack_dir / frame["path"]
        arrays.append(np.fromfile(path, np.float32).reshape(48, 96, 4))
        meta = json.loads(Path(str(path) + ".json").read_text())
        external_provenance_preserved &= (
            meta.get("sourceClass") == "external-shearing-box"
            and meta.get("scientificPromotion") is False
            and str(meta.get("scientificLabel", "")).startswith("external data-backed shearing-box;")
            and meta.get("simulationInitialPerturbation", {}).get("type")
            == FIXTURE_INITIAL_MODEL
            and meta.get("scientificIdentity", {}).get("runID")
            == "temporal-atlas-contract-fixture"
            and meta.get("scientificIdentity", {}).get("seriesID")
            == "temporal-atlas-contract-fixture"
        )
        mapping_ok &= meta.get("mapping", {}).get("globalShearWindingApplied") is False
        mapping_ok &= meta.get("mapping", {}).get("contract") == "axisymmetric-local-moments-v1"
        mapping_ok &= meta.get("mapping", {}).get("globalAzimuthalMorphologyApplied") is False
        phase_surrogate_disclosed &= meta.get("mapping", {}).get("globalPhaseIsMeasured") is False
        no_global_fourier_surrogate &= meta.get("mapping", {}).get("globalFourierPhaseSurrogateApplied") is False
        finite_correlation_policy &= "no local-box spatial phase is mapped" in str(
            meta.get("mapping", {}).get("correlationExtentPolicy", "")
        )
    activity_levels = [float(array[0, 0, 1]) for array in arrays]
    maximum_spatial_deviations = [
        float(np.max(np.abs(array - array[0, 0][None, None, :]))) for array in arrays
    ]
    failures = []
    if not mapping_ok:
        failures.append("atlas metadata does not reject renderer-imposed global shear winding")
    if not phase_surrogate_disclosed:
        failures.append("atlas metadata does not disclose the unmeasured global phase surrogate")
    if not no_global_fourier_surrogate:
        failures.append("atlas uses a global Fourier phase reconstruction that can create disk-scale arms")
    if not finite_correlation_policy:
        failures.append("atlas does not record the zero-global-phase policy")
    if not external_provenance_preserved:
        failures.append("external temporal fixture was falsely relabeled as the Athena bootstrap")
    if missing_identity_result.returncode == 0:
        failures.append("external temporal fixture without explicit MRI identity was accepted")
    if max(maximum_spatial_deviations, default=float("inf")) != 0.0:
        failures.append(f"axisymmetric moment atlases contain a spatial phase: {maximum_spatial_deviations}")
    if max(activity_levels, default=0.0) - min(activity_levels, default=0.0) <= 1.0e-7:
        failures.append(f"measured mean-stress diagnostic did not evolve: {activity_levels}")
    if any(float(array[0, 0, 0]) != 1.0 for array in arrays):
        failures.append("non-radiative temporal fixture changed the analytic NT temperature")
    if manifest.get("mappingContract") != "axisymmetric-local-moments-v1":
        failures.append("manifest lost the axisymmetric-local-moments-v1 contract")
    if manifest.get("interpolation") != "linear-clamped" or not clamped_time_grid:
        failures.append(f"clamped frame times must derive from actual source orbits: {times}")

    derived = args.derived_data
    binary = Path(derived) / "Build/Products" / args.configuration / "Blackhole"
    warm_ready = warm_frames = False
    first_good_later_forged_rejected = False
    builder_mismatch_rejected = False
    frame_hash_mismatch_rejected = False
    command_file = OUT / "serve.cmd"
    env = os.environ.copy()
    env["BH_DERIVED_DATA_PATH"] = derived
    env["BH_BUILD_CONFIGURATION"] = args.configuration
    if args.configuration == "PreviewRelease":
        env["BH_ALLOW_PREVIEW_FAST_MATH"] = "1"
    else:
        env.pop("BH_ALLOW_PREVIEW_FAST_MATH", None)
    env["BH_PRINT_CMD"] = str(command_file)
    first_frame = stack_dir / str(manifest["frames"][0]["path"])
    prepare_command = [
        str(ROOT / "Blackhole/run_pipeline.sh"), "--source-model", "mri-shearing-box-disk-v1",
        "--disk-atlas", str(first_frame),
        "--disk-atlas-stack", str(stack_dir / "manifest.json"),
        "--quality", "preview", "--width", "64", "--height", "36",
        "--output", str(OUT / "serve.ppm"),
    ]
    if args.no_build:
        prepare_command.append("--no-build")
    prepared = subprocess.run(
        prepare_command, cwd=ROOT, env=env, text=True, capture_output=True,
    )
    if prepared.returncode != 0:
        failures.append(
            "warm renderer command preparation/build failed: "
            + (prepared.stderr.strip() or prepared.stdout.strip() or f"exit {prepared.returncode}")
        )
    elif not binary.exists():
        failures.append(f"Release binary missing after warm temporal preparation: {binary}")
    elif command_file.exists():
        argv = [line for line in command_file.read_text().splitlines() if line]
        if "mri-shearing-box-data-v1" not in argv or "canonical-visible-disk-v1" in argv:
            failures.append("MRI command did not isolate the data-only compose profile")
        served = subprocess.run(
            [argv[0], *argv[1:], "--serve"],
            input="time 0.25 1 fast\ntime 0.99 2 fast\ntime 1.00 3 fast\ntime 1.25 4\nquit\n",
            text=True, capture_output=True, timeout=60,
        )
        warm_ready = "SERVE_READY" in served.stdout
        warm_frames = all(f"SERVE_FRAME {index}" in served.stdout for index in (0, 1, 2, 3, 4))
        if not warm_ready or not warm_frames:
            failures.append(
                "warm renderer did not interpolate and render temporal atlas commands: "
                + (served.stderr.strip() or served.stdout.strip() or f"exit {served.returncode}")
            )

        def loader_rejects_stack(fixture: Path) -> bool:
            fixture_manifest_path = fixture / "manifest.json"
            fixture_manifest = json.loads(fixture_manifest_path.read_text(encoding="utf-8"))
            fixture_first = fixture / fixture_manifest["frames"][0]["path"]
            candidate = list(argv)
            candidate[candidate.index("--disk-atlas") + 1] = str(fixture_first)
            candidate[candidate.index("--disk-atlas-stack") + 1] = str(fixture_manifest_path)
            result = subprocess.run(candidate, cwd=ROOT, text=True, capture_output=True, timeout=30)
            return result.returncode != 0

        forged = OUT / "stack_later_forged"
        shutil.copytree(stack_dir, forged)
        forged_manifest_path = forged / "manifest.json"
        forged_manifest = json.loads(forged_manifest_path.read_text(encoding="utf-8"))
        forged_entry = forged_manifest["frames"][1]
        forged_atlas = forged / forged_entry["path"]
        forged_sidecar = forged / forged_entry["sidecarPath"]
        forged_payload = bytearray(forged_atlas.read_bytes())
        # Frame zero stays pristine. Add a temperature pattern to a later
        # non-radiative frame and rebind every declared hash so this exercises
        # the direct Swift payload contract rather than a trivial SHA failure.
        struct.pack_into("<f", forged_payload, 16, 1.125)
        forged_atlas.write_bytes(forged_payload)
        forged_atlas_hash = hashlib.sha256(forged_payload).hexdigest()
        forged_metadata = json.loads(forged_sidecar.read_text(encoding="utf-8"))
        forged_metadata["atlasSHA256"] = forged_atlas_hash
        forged_sidecar.write_text(
            json.dumps(forged_metadata, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        forged_entry["atlasSHA256"] = forged_atlas_hash
        forged_entry["metadataSHA256"] = hashlib.sha256(forged_sidecar.read_bytes()).hexdigest()
        forged_manifest_path.write_text(
            json.dumps(forged_manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        first_good_later_forged_rejected = loader_rejects_stack(forged)

        stale_builder = OUT / "stack_builder_mismatch"
        shutil.copytree(stack_dir, stale_builder)
        stale_manifest_path = stale_builder / "manifest.json"
        stale_manifest = json.loads(stale_manifest_path.read_text(encoding="utf-8"))
        stale_manifest["builder"]["scriptSHA256"] = "0" * 64
        stale_manifest_path.write_text(
            json.dumps(stale_manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        builder_mismatch_rejected = loader_rejects_stack(stale_builder)

        hash_mismatch = OUT / "stack_later_hash_mismatch"
        shutil.copytree(stack_dir, hash_mismatch)
        hash_manifest = json.loads((hash_mismatch / "manifest.json").read_text(encoding="utf-8"))
        hash_atlas = hash_mismatch / hash_manifest["frames"][1]["path"]
        hash_payload = bytearray(hash_atlas.read_bytes())
        hash_payload[0] ^= 0x01
        hash_atlas.write_bytes(hash_payload)
        frame_hash_mismatch_rejected = loader_rejects_stack(hash_mismatch)
    else:
        failures.append(f"warm renderer command file missing: {command_file}")
    if not first_good_later_forged_rejected:
        failures.append("direct loader accepted a rehashed spatial pattern in a later non-radiative frame")
    if not builder_mismatch_rejected:
        failures.append("direct loader accepted a stack builder SHA mismatch")
    if not frame_hash_mismatch_rejected:
        failures.append("direct loader accepted a later-frame SHA mismatch")
    report = {
        "passed": not failures,
        "fixture_is_scientific_data": False,
        "failures": failures,
        "axisymmetricActivityLevels": activity_levels,
        "maximumSpatialDeviations": maximum_spatial_deviations,
        "globalShearWindingRejected": mapping_ok,
        "globalPhaseSurrogateDisclosed": phase_surrogate_disclosed,
        "globalFourierPhaseSurrogateRejected": no_global_fourier_surrogate,
        "zeroGlobalPhasePolicy": finite_correlation_policy,
        "externalProvenancePreserved": external_provenance_preserved,
        "missingIdentityRejected": missing_identity_result.returncode != 0,
        "clampedTimeGrid": clamped_time_grid,
        "sourceOrbits": list(fixture_orbits),
        "warmServeReady": warm_ready,
        "warmServeFrames": warm_frames,
        "firstGoodLaterForgedFrameRejected": first_good_later_forged_rejected,
        "actualBuilderMismatchRejected": builder_mismatch_rejected,
        "laterFrameHashMismatchRejected": frame_hash_mismatch_rejected,
    }
    path = OUT / "validation.json"
    path.write_text(json.dumps(report, indent=2, sort_keys=True))
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
