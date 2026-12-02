#!/usr/bin/env python3
"""Regression-test fail-closed MRI HDF5/atlas/stack/cache provenance.

All generated snapshots are synthetic I/O fixtures.  Passing this validator is
software-integrity evidence only; it is not MRI, morphology, or convergence
evidence.
"""
from __future__ import annotations

import json
import os
import signal
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

try:
    import h5py
    import numpy as np
except (ImportError, ModuleNotFoundError):
    candidate = Path.home() / "opt/anaconda3/bin/python3"
    if candidate.is_file() and candidate.resolve() != Path(sys.executable).resolve():
        os.execv(str(candidate), [str(candidate), __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_mri_artifact_reliability")
SCRIPT_DIR = ROOT / "Blackhole/scripts"
sys.path.insert(0, str(SCRIPT_DIR))

from build_shearing_box_atlas_stack import validate_stack_manifest  # noqa: E402
from build_shearing_box_atlas import validate_atlas_artifact  # noqa: E402
from prepare_mri_shearing_box_preview import (  # noqa: E402
    ATHENA_COMMIT,
    AXISYMMETRIC_ACTIVITY_LABEL,
    BOOTSTRAP_SCIENTIFIC_LABEL,
    SIMULATION_INITIAL_PERTURBATION,
    SNAPSHOT_MODEL,
    SNAPSHOT_SCHEMA_VERSION,
    atomic_write_snapshot,
    ensure_atlas_stack,
    validate_snapshot_hdf5,
)

sys.path.insert(0, str(ROOT / "scripts"))
from mri_identity_fixture import (  # noqa: E402
    FIXTURE_INITIAL_MODEL,
    attach_external_mri_identity,
)


def populate_snapshot(h5: Any, index: int) -> None:
    nx, ny, nz = 8, 16, 24
    x = np.linspace(-0.5, 0.5, nx)
    y = np.linspace(-2.0, 2.0, ny)
    z = np.linspace(-4.0, 4.0, nz)
    xx, yy, zz = np.meshgrid(x, y, z, indexing="ij")
    phase = 0.37 * index
    rho = 1.0 + 0.03 * np.cos(xx + yy + phase) * np.exp(-0.1 * zz**2)
    bx = (0.2 + 0.04 * np.sin(2.1 * xx - 0.7 * yy + phase)) * np.exp(-0.1 * zz**2)
    by = -(0.8 + 0.06 * np.cos(1.3 * xx + 0.9 * yy - phase)) * bx
    zeros = np.zeros_like(rho)
    for name, values in (("x", x), ("y", y), ("z", z)):
        h5.create_dataset(name, data=values)
    for name, values in (
        ("rho", rho), ("vx", zeros), ("vy", zeros), ("vz", zeros),
        ("Bx", bx), ("By", by), ("Bz", zeros),
    ):
        h5.create_dataset(name, data=values, compression="gzip")
    h5.attrs["snapshot_schema_version"] = SNAPSHOT_SCHEMA_VERSION
    h5.attrs["snapshot_model"] = SNAPSHOT_MODEL
    h5.attrs["code"] = "Athena++"
    h5.attrs["code_repository"] = "https://github.com/PrincetonUniversity/athena"
    h5.attrs["code_commit"] = ATHENA_COMMIT
    h5.attrs["problem"] = "synthetic reliability fixture shaped like strat.cpp output"
    h5.attrs["orbits_evolved"] = float(index + 1)
    h5.attrs["scale_height_code"] = 1.0
    h5.attrs["cells_per_H_radial"] = 8.0
    h5.attrs["cells_per_H_azimuthal"] = 4.0
    h5.attrs["cells_per_H_vertical"] = 3.0
    h5.attrs["scientific_status"] = "synthetic I/O fixture; not MRI evidence"
    h5.attrs["scientific_label"] = BOOTSTRAP_SCIENTIFIC_LABEL
    h5.attrs["source_vtk"] = f"fixture_{index:04d}.vtk"
    h5.attrs["simulation_initial_perturbation"] = json.dumps(
        SIMULATION_INITIAL_PERTURBATION,
        sort_keys=True,
        separators=(",", ":"),
    )
    h5.attrs["equation_of_state"] = "isothermal"
    h5.attrs["radiation_enabled"] = False
    h5.attrs["energy_equation_enabled"] = False
    h5.attrs["opacity_code_unit"] = 1.0
    h5.attrs["tau_surface_interpretation"] = "code-unit tau~1 proxy; not radiative photosphere"
    h5.attrs["explicit_dissipation_output"] = False
    h5.attrs["render_activity_if_no_dissipation"] = AXISYMMETRIC_ACTIVITY_LABEL
    h5.attrs["arbitrary_noise_injected"] = False


def expect_failure(label: str, operation: Any, failures: list[str]) -> bool:
    try:
        operation()
    except Exception:
        return True
    failures.append(f"{label}: corrupted artifact was accepted")
    return False


def run_cache_hook(
    target: Path,
    builder: Path,
    *,
    stale: int = 3600,
    timeout: int = 3,
    owner_grace: int = 1,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update({
        "BH_TEST_RUN_CACHED_BUILD": "1",
        "BH_TEST_CACHE_TARGET": str(target),
        "BH_TEST_CACHE_BUILDER": str(builder),
        "BH_CACHE_LOCK_STALE_SECONDS": str(stale),
        "BH_CACHE_LOCK_TIMEOUT_SECONDS": str(timeout),
        "BH_CACHE_LOCK_OWNER_GRACE_SECONDS": str(owner_grace),
    })
    return subprocess.run(
        [str(ROOT / "Blackhole/run_pipeline.sh")],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
    )


def mri_pair_cache_environment(target: Path, builder: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "BH_TEST_RUN_CACHED_MRI_PAIR": "1",
        "BH_TEST_CACHE_TARGET": str(target),
        "BH_TEST_CACHE_BUILDER": str(builder),
        "BH_CACHE_LOCK_STALE_SECONDS": "3600",
        "BH_CACHE_LOCK_TIMEOUT_SECONDS": "10",
        "BH_CACHE_LOCK_OWNER_GRACE_SECONDS": "1",
    })
    return env


def wait_for_file(path: Path, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file():
            return True
        time.sleep(0.02)
    return False


def run_pipeline_cache(source: Path, cache: Path, command_file: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update({
        "BH_CACHE_ROOT": str(cache),
        "BH_PRINT_CMD": str(command_file),
        "BH_MRI_SHEARING_BOX_HDF5": str(source),
    })
    return subprocess.run(
        [
            str(ROOT / "Blackhole/run_pipeline.sh"),
            "--source-model", "mri-shearing-box-disk-v1",
            "--disk-hdf5", str(source),
            "--disk-atlas-width", "96",
            "--disk-atlas-height", "48",
            "--quality", "preview",
            "--width", "64",
            "--height", "36",
            "--no-build",
            "--output", str(OUT / "not_rendered.png"),
        ],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
    )


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    failures: list[str] = []
    gates: dict[str, bool] = {}

    snapshots_dir = OUT / "snapshots"
    snapshots_dir.mkdir()
    snapshots: list[Path] = []
    for index in range(5):
        path = snapshots_dir / f"shearing_box_snapshot_{index:04d}.h5"
        atomic_write_snapshot(path, lambda h5, index=index: populate_snapshot(h5, index))
        validate_snapshot_hdf5(path)
        snapshots.append(path)
    gates["atomic_hdf5_write_and_schema_validation"] = not list(snapshots_dir.glob(".*.tmp"))
    if not gates["atomic_hdf5_write_and_schema_validation"]:
        failures.append("atomic HDF5 writer left temporary artifacts")

    partial = OUT / "corrupted_partial.h5"
    with h5py.File(partial, "w") as h5:
        h5.create_dataset("x", data=[0.0, 1.0])
        h5.create_dataset("rho", data=np.ones((2, 2, 2)))
    gates["corrupted_partial_hdf5_rejected"] = expect_failure(
        "partial HDF5", lambda: validate_snapshot_hdf5(partial), failures
    )

    primary = OUT / "shearing_box_snapshot.h5"
    atomic_write_snapshot(primary, lambda h5: populate_snapshot(h5, 4))
    external = OUT / "external_shearing_box.h5"
    shutil.copyfile(primary, external)
    with h5py.File(external, "r+") as h5:
        for name in (
            "snapshot_model",
            "scientific_label",
            "simulation_initial_perturbation",
        ):
            del h5.attrs[name]
    missing_identity_external = OUT / "external_missing_identity.h5"
    shutil.copyfile(external, missing_identity_external)
    missing_identity_atlas = OUT / "external_missing_identity.bin"
    missing_identity_build = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_DIR / "build_shearing_box_atlas.py"),
            "--input", str(missing_identity_external),
            "--output", str(missing_identity_atlas),
            "--width", "64",
            "--height", "32",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    gates["external_hdf5_missing_identity_rejected"] = (
        missing_identity_build.returncode != 0
        and not missing_identity_atlas.exists()
    )
    if not gates["external_hdf5_missing_identity_rejected"]:
        failures.append(
            "external HDF5 without explicit MRI scientific identity was accepted: "
            + (missing_identity_build.stdout + missing_identity_build.stderr)[-1000:]
        )
    with h5py.File(external, "r+") as h5:
        attach_external_mri_identity(
            h5,
            run_id="artifact-reliability-external-fixture",
            series_id="artifact-reliability-external-fixture",
            snapshot_id="artifact-reliability-external-orbit-5",
            orbit=5.0,
            grid_shape_xyz=(8, 16, 24),
            domain_extents_xyz={
                "x": (-0.5, 0.5),
                "y": (-2.0, 2.0),
                "z": (-4.0, 4.0),
            },
        )
    external_atlas = OUT / "external_shearing_box.bin"
    external_build = subprocess.run(
        [
            sys.executable,
            str(SCRIPT_DIR / "build_shearing_box_atlas.py"),
            "--input", str(external),
            "--output", str(external_atlas),
            "--width", "64",
            "--height", "32",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    external_metadata: dict[str, Any] = {}
    if external_build.returncode == 0:
        external_metadata = validate_atlas_artifact(external_atlas, expected_source_path=external)
    gates["external_hdf5_explicit_identity_renders_without_false_bootstrap_label"] = (
        external_build.returncode == 0
        and external_metadata.get("sourceClass") == "external-shearing-box"
        and external_metadata.get("scientificPromotion") is False
        and external_metadata.get("simulationInitialPerturbation", {}).get("type")
        == FIXTURE_INITIAL_MODEL
        and external_metadata.get("scientificIdentity", {}).get("runID")
        == "artifact-reliability-external-fixture"
        and external_metadata.get("scientificIdentity", {}).get("seriesID")
        == "artifact-reliability-external-fixture"
        and str(external_metadata.get("scientificLabel", "")).startswith("external data-backed shearing-box;")
    )
    if not gates["external_hdf5_explicit_identity_renders_without_false_bootstrap_label"]:
        failures.append(
            "identity-bound external HDF5 was rejected or falsely labeled as official Athena bootstrap: "
            + (external_build.stdout + external_build.stderr)[-1000:]
        )
    manifest = OUT / "atlas_stack/manifest.json"
    if manifest.exists():
        manifest.unlink()
    rebuilt = ensure_atlas_stack(primary, snapshots, sys.executable)
    gates["missing_stack_rebuilt_from_snapshots"] = rebuilt == manifest and manifest.is_file()
    if not gates["missing_stack_rebuilt_from_snapshots"]:
        failures.append("missing atlas stack was not rebuilt")
    decoded = validate_stack_manifest(manifest, minimum_frames=5)
    first = decoded["frames"][0]
    atlas = manifest.parent / first["path"]
    sidecar = manifest.parent / first["sidecarPath"]
    atlas_original = atlas.read_bytes()
    sidecar_original = sidecar.read_bytes()
    manifest_original = manifest.read_bytes()

    altered = bytearray(atlas_original)
    altered[0] ^= 0x01
    atlas.write_bytes(altered)
    gates["tampered_atlas_rejected"] = expect_failure(
        "tampered atlas", lambda: validate_stack_manifest(manifest, minimum_frames=5), failures
    )
    atlas.write_bytes(atlas_original)

    sidecar_json = json.loads(sidecar_original)
    sidecar_json["mapping"]["globalShearWindingApplied"] = True
    sidecar.write_text(json.dumps(sidecar_json), encoding="utf-8")
    gates["tampered_sidecar_rejected"] = expect_failure(
        "tampered sidecar", lambda: validate_stack_manifest(manifest, minimum_frames=5), failures
    )
    sidecar.write_bytes(sidecar_original)

    sidecar_json = json.loads(sidecar_original)
    sidecar_json["simulationInitialPerturbation"]["amp"] = 0.5
    sidecar.write_text(json.dumps(sidecar_json), encoding="utf-8")
    gates["tampered_simulation_seed_rejected"] = expect_failure(
        "tampered simulation seed", lambda: validate_stack_manifest(manifest, minimum_frames=5), failures
    )
    sidecar.write_bytes(sidecar_original)

    manifest_json = json.loads(manifest_original)
    manifest_json["frames"][0]["atlasSHA256"] = "0" * 64
    manifest.write_text(json.dumps(manifest_json), encoding="utf-8")
    gates["tampered_manifest_hash_rejected"] = expect_failure(
        "tampered manifest hash", lambda: validate_stack_manifest(manifest, minimum_frames=5), failures
    )
    manifest.write_bytes(manifest_original)
    validate_stack_manifest(manifest, minimum_frames=5)

    manifest_json = json.loads(manifest_original)
    manifest_json["scientificPromotion"] = True
    manifest.write_text(json.dumps(manifest_json), encoding="utf-8")
    gates["bootstrap_scientific_promotion_rejected"] = expect_failure(
        "bootstrap scientific promotion", lambda: validate_stack_manifest(manifest, minimum_frames=5), failures
    )
    manifest.write_bytes(manifest_original)
    validate_stack_manifest(manifest, minimum_frames=5)

    missing_sidecar = sidecar.with_suffix(sidecar.suffix + ".saved")
    sidecar.replace(missing_sidecar)
    gates["missing_sidecar_rejected"] = expect_failure(
        "missing sidecar", lambda: validate_stack_manifest(manifest, minimum_frames=5), failures
    )
    missing_sidecar.replace(sidecar)

    # Reproduce the dangerous publication interval: process A has atomically
    # replaced the new binary but has not yet replaced its sidecar. Process B
    # must wait for the pair lock and must not delete A's binary outside it.
    pair_dir = OUT / "pair_race"
    pair_dir.mkdir()
    pair_target = pair_dir / "cached.bin"
    pair_target.write_bytes(b"corrupt-old-binary")
    Path(str(pair_target) + ".json").write_text("{}", encoding="utf-8")
    pair_builder = pair_dir / "barrier_builder.sh"
    pair_counter = pair_dir / "builder_count"
    binary_published = pair_dir / "binary_published"
    release_sidecar = pair_dir / "release_sidecar"
    pair_builder.write_text(
        "#!/bin/sh\n"
        "set -eu\n"
        "printf '1\\n' >> \"$BH_PAIR_COUNTER\"\n"
        "cp \"$BH_PAIR_TEMPLATE\" \"$1\"\n"
        "touch \"$BH_PAIR_BINARY_PUBLISHED\"\n"
        "while [ ! -f \"$BH_PAIR_RELEASE\" ]; do sleep 0.02; done\n"
        "cp \"$BH_PAIR_TEMPLATE.json\" \"$1.json\"\n",
        encoding="utf-8",
    )
    pair_builder.chmod(0o755)
    pair_env = mri_pair_cache_environment(pair_target, pair_builder)
    pair_env.update({
        "BH_PAIR_COUNTER": str(pair_counter),
        "BH_PAIR_TEMPLATE": str(atlas),
        "BH_PAIR_BINARY_PUBLISHED": str(binary_published),
        "BH_PAIR_RELEASE": str(release_sidecar),
    })
    first_pair = subprocess.Popen(
        [str(ROOT / "Blackhole/run_pipeline.sh")],
        cwd=ROOT,
        env=pair_env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    published = wait_for_file(binary_published)
    second_pair = subprocess.Popen(
        [str(ROOT / "Blackhole/run_pipeline.sh")],
        cwd=ROOT,
        env=pair_env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    time.sleep(0.15)
    release_sidecar.touch()
    first_output, _ = first_pair.communicate(timeout=10)
    second_output, _ = second_pair.communicate(timeout=10)
    try:
        validate_stack_manifest(manifest, minimum_frames=5)
        # The copied pair is validated directly as a side effect of both hooks;
        # use the shared atlas validator for a final independent read.
        validate_atlas_artifact(pair_target)
        pair_valid = True
    except (OSError, ValueError, json.JSONDecodeError):
        pair_valid = False
    pair_count = pair_counter.read_text(encoding="utf-8").splitlines() if pair_counter.is_file() else []
    pair_lock = Path(str(pair_target) + ".ready.lock")
    gates["concurrent_pair_publication_single_builder"] = (
        published
        and first_pair.returncode == 0
        and second_pair.returncode == 0
        and pair_valid
        and len(pair_count) == 1
        and not pair_lock.exists()
        and Path(str(pair_target) + ".ready").is_file()
    )
    if not gates["concurrent_pair_publication_single_builder"]:
        failures.append(
            "concurrent MRI pair publication race failed: "
            + (first_output + second_output)[-1200:]
        )

    interrupted_target = pair_dir / "interrupted.bin"
    interrupted_target.write_bytes(b"corrupt")
    Path(str(interrupted_target) + ".json").write_text("{}", encoding="utf-8")
    interrupted_started = pair_dir / "interrupted_started"
    interrupted_builder = pair_dir / "interrupted_builder.sh"
    interrupted_builder.write_text(
        "#!/bin/sh\n"
        "set -eu\n"
        "touch \"$BH_PAIR_INTERRUPTED_STARTED\"\n"
        "while :; do sleep 1; done\n",
        encoding="utf-8",
    )
    interrupted_builder.chmod(0o755)
    interrupted_env = mri_pair_cache_environment(interrupted_target, interrupted_builder)
    interrupted_env["BH_PAIR_INTERRUPTED_STARTED"] = str(interrupted_started)
    interrupted = subprocess.Popen(
        [str(ROOT / "Blackhole/run_pipeline.sh")],
        cwd=ROOT,
        env=interrupted_env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    interruption_started = wait_for_file(interrupted_started)
    if interruption_started:
        os.killpg(interrupted.pid, signal.SIGTERM)
    interrupted_output, _ = interrupted.communicate(timeout=10)
    interrupted_lock = Path(str(interrupted_target) + ".ready.lock")
    gates["interrupted_pair_build_lock_cleaned"] = (
        interruption_started
        and interrupted.returncode != 0
        and not interrupted_lock.exists()
        and not Path(str(interrupted_target) + ".ready").exists()
    )
    if not gates["interrupted_pair_build_lock_cleaned"]:
        failures.append(
            "interrupted MRI pair build left a lock/readiness sentinel: "
            + interrupted_output[-800:]
        )

    lock_dir = OUT / "locks"
    lock_dir.mkdir()
    success_builder = OUT / "success_builder.sh"
    success_builder.write_text("#!/bin/sh\nprintf ok > \"$1\"\n", encoding="utf-8")
    success_builder.chmod(0o755)
    stale_target = lock_dir / "stale.out"
    stale_lock = Path(str(stale_target) + ".lock")
    stale_lock.mkdir()
    (stale_lock / "owner").write_text(f"999999 {int(time.time()) - 7200}\n", encoding="utf-8")
    stale_result = run_cache_hook(stale_target, success_builder, stale=60)
    gates["stale_lock_recovered"] = (
        stale_result.returncode == 0 and stale_target.is_file() and not stale_lock.exists()
        and "recovering stale cache lock" in (stale_result.stdout + stale_result.stderr)
    )
    if not gates["stale_lock_recovered"]:
        failures.append(f"stale lock recovery failed: {(stale_result.stdout + stale_result.stderr)[-500:]}")

    concurrent_builder = OUT / "concurrent_recovery_builder.sh"
    concurrent_builder.write_text(
        "#!/bin/sh\n"
        "if ! mkdir \"$1.builder-entered\" 2>/dev/null; then\n"
        "  printf collision > \"$1.builder-collision\"\n"
        "fi\n"
        "sleep 0.4\n"
        "printf ok > \"$1\"\n",
        encoding="utf-8",
    )
    concurrent_builder.chmod(0o755)
    concurrent_target = lock_dir / "concurrent_stale.out"
    concurrent_lock = Path(str(concurrent_target) + ".lock")
    concurrent_recovery = Path(str(concurrent_lock) + ".recovery")
    concurrent_lock.mkdir()
    (concurrent_lock / "owner").write_text(
        f"999999 {int(time.time()) - 7200}\n", encoding="utf-8"
    )
    concurrent_env = os.environ.copy()
    concurrent_env.update({
        "BH_TEST_RUN_CACHED_BUILD": "1",
        "BH_TEST_CACHE_TARGET": str(concurrent_target),
        "BH_TEST_CACHE_BUILDER": str(concurrent_builder),
        "BH_CACHE_LOCK_STALE_SECONDS": "0",
        "BH_CACHE_LOCK_TIMEOUT_SECONDS": "5",
        "BH_CACHE_LOCK_OWNER_GRACE_SECONDS": "0",
    })
    concurrent_processes = [
        subprocess.Popen(
            [str(ROOT / "Blackhole/run_pipeline.sh")],
            cwd=ROOT,
            env=concurrent_env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        for _ in range(2)
    ]
    concurrent_results = [process.communicate(timeout=10) for process in concurrent_processes]
    gates["concurrent_stale_recovery_admits_one_builder"] = (
        all(process.returncode == 0 for process in concurrent_processes)
        and concurrent_target.is_file()
        and not Path(str(concurrent_target) + ".builder-collision").exists()
        and not concurrent_lock.exists()
        and not concurrent_recovery.exists()
    )
    if not gates["concurrent_stale_recovery_admits_one_builder"]:
        failures.append(
            "two stale-lock waiters admitted concurrent builders or leaked a recovery lock: "
            + "".join(output for output, _ in concurrent_results)[-1000:]
        )

    live_target = lock_dir / "live_old_owner.out"
    live_lock = Path(str(live_target) + ".lock")
    live_lock.mkdir()
    (live_lock / "owner").write_text(
        f"{os.getpid()} {int(time.time()) - 7200}\n", encoding="utf-8"
    )
    live_result = run_cache_hook(live_target, success_builder, stale=0, timeout=1)
    gates["live_owner_is_never_age_stolen"] = (
        live_result.returncode == 75
        and not live_target.exists()
        and live_lock.is_dir()
        and "timed out waiting for cache lock" in (live_result.stdout + live_result.stderr)
        and "recovering stale cache lock" not in (live_result.stdout + live_result.stderr)
    )
    if not gates["live_owner_is_never_age_stolen"]:
        failures.append(
            "an old but confirmed-live cache owner was age-stolen: "
            + (live_result.stdout + live_result.stderr)[-500:]
        )
    shutil.rmtree(live_lock, ignore_errors=True)

    orphan_target = lock_dir / "orphaned_before_owner.out"
    orphan_lock = Path(str(orphan_target) + ".lock")
    orphan_lock.mkdir()
    old = time.time() - 30.0
    os.utime(orphan_lock, (old, old))
    orphan_result = run_cache_hook(orphan_target, success_builder, stale=3600, owner_grace=1)
    gates["ownerless_creation_window_lock_recovered"] = (
        orphan_result.returncode == 0 and orphan_target.is_file() and not orphan_lock.exists()
        and "recovering stale cache lock" in (orphan_result.stdout + orphan_result.stderr)
    )
    if not gates["ownerless_creation_window_lock_recovered"]:
        failures.append(
            "ownerless lock from mkdir-before-owner crash was not recovered: "
            + (orphan_result.stdout + orphan_result.stderr)[-500:]
        )

    failing_builder = OUT / "failing_builder.sh"
    failing_builder.write_text("#!/bin/sh\nexit 7\n", encoding="utf-8")
    failing_builder.chmod(0o755)
    failed_target = lock_dir / "failed.out"
    failed_result = run_cache_hook(failed_target, failing_builder)
    gates["failed_build_lock_cleaned"] = (
        failed_result.returncode == 7 and not Path(str(failed_target) + ".lock").exists()
    )
    if not gates["failed_build_lock_cleaned"]:
        failures.append(f"failed builder left a cache lock: {(failed_result.stdout + failed_result.stderr)[-500:]}")

    cache = OUT / "cache"
    first_run = run_pipeline_cache(primary, cache, OUT / "cache_first.cmd")
    original_stat = primary.stat()
    with h5py.File(primary, "r+") as h5:
        h5["Bx"][0, 0, 0] = float(h5["Bx"][0, 0, 0]) * 1.01
    os.utime(primary, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
    second_run = run_pipeline_cache(primary, cache, OUT / "cache_second.cmd")
    cached = sorted(cache.glob("mri_shearing_box_*.bin"))
    def cache_bridge_completed(result: subprocess.CompletedProcess[str]) -> bool:
        text = result.stdout + result.stderr
        # This fixture intentionally uses --no-build because it audits only the
        # HDF5 bridge/cache. A renderer-product freshness failure occurs after
        # the atlas has been validated and published, and must not be confused
        # with a cache failure when no matching frozen renderer was supplied.
        return result.returncode == 0 or (
            result.returncode == 1
            and "hdf5_atlas" in text
            and "current cached renderer product triplet not found" in text
        )
    gates["cache_key_uses_content_sha256"] = (
        cache_bridge_completed(first_run)
        and cache_bridge_completed(second_run)
        and len(cached) == 2
    )
    if not gates["cache_key_uses_content_sha256"]:
        failures.append(
            "content-addressed MRI cache regression failed: "
            + (first_run.stdout + first_run.stderr + second_run.stdout + second_run.stderr)[-1000:]
        )

    report = {
        "passed": not failures and all(gates.values()),
        "fixtureIsScientificData": False,
        "artifactContract": "MRI HDF5/axisymmetric-moment atlas/stack schema-v3 reliability only",
        "gates": gates,
        "failures": failures,
        "manifest": str(manifest),
        "cachedAtlases": [str(path) for path in cached],
    }
    report_path = OUT / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
