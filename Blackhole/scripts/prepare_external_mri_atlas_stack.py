#!/usr/bin/env python3
"""Discover and prepare a hash-bound temporal atlas for one selected external HDF5."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

try:
    import h5py
except (ImportError, ModuleNotFoundError):
    candidate = Path.home() / "opt/anaconda3/bin/python3"
    if candidate.exists() and candidate.resolve() != Path(sys.executable).resolve():
        os.execv(str(candidate), [str(candidate), __file__, *sys.argv[1:]])
    raise

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from build_shearing_box_atlas import (  # noqa: E402
    immutable_source_copy,
    sha256_path,
    source_file_stamp,
    validate_atlas_artifact,
    verify_source_unchanged,
)
from build_shearing_box_atlas_stack import validate_stack_manifest  # noqa: E402
from mri_scientific_identity import load_external_identity  # noqa: E402

EXTENSIONS = {".h5", ".hdf5", ".athdf"}


def default_cache_root() -> str:
    explicit = os.environ.get("BH_CACHE_ROOT")
    if explicit:
        return explicit
    if sys.platform == "darwin":
        return str(Path.home() / "Library/Caches/Blackhole/physics-artifacts-v1")
    return str(Path(os.environ.get("TMPDIR", "/tmp")) / "blackhole_cache")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selected", required=True)
    parser.add_argument(
        "--cache-root",
        default=default_cache_root(),
    )
    parser.add_argument("--width", type=int, default=256)
    parser.add_argument("--height", type=int, default=128)
    parser.add_argument("--minimum-frames", type=int, default=2)
    return parser.parse_args()


def scalar(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if hasattr(value, "item"):
        try:
            return value.item()
        except ValueError:
            pass
    return value


def strict_bool(value: Any) -> bool:
    value = scalar(value)
    return value is True or (isinstance(value, int) and not isinstance(value, bool) and value == 1)


def snapshot_contract(path: Path) -> dict[str, Any]:
    directory, snapshot, stamp, source_sha256 = immutable_source_copy(path)
    try:
        with h5py.File(snapshot, "r") as h5:
            if str(scalar(h5.attrs.get("snapshot_model", ""))) == "athena-stratified-shearing-box-mri-v1":
                raise ValueError("bundled Athena bootstrap is not an external HDF5 source")
            identity = load_external_identity(
                path,
                h5,
                source_sha256=source_sha256,
            )
            radiative = strict_bool(h5.attrs.get("radiative_photosphere", False))
            teff = strict_bool(h5.attrs.get("temperature_is_teff", False))
            units = str(scalar(h5.attrs.get("temperature_units", ""))).strip()
        verify_source_unchanged(
            path,
            expected_stamp=stamp,
            expected_sha256=source_sha256,
        )
    finally:
        directory.cleanup()
    return {
        "orbit": float(identity["orbitsEvolved"]),
        "series": str(identity["seriesID"]),
        "runIdentitySHA256": str(identity["runIdentitySHA256"]),
        "identitySHA256": str(identity["identitySHA256"]),
        "snapshotID": str(identity["snapshotID"]),
        "certification": [radiative, teff, units if radiative or teff else ""],
    }


def compatible(selected: dict[str, Any], candidate: dict[str, Any]) -> bool:
    return (
        selected["series"] == candidate["series"]
        and selected["runIdentitySHA256"] == candidate["runIdentitySHA256"]
        and selected["certification"] == candidate["certification"]
    )


def prepare_single_snapshot(
    selected: Path,
    cache_root: Path,
    width: int,
    height: int,
) -> tuple[Path, dict[str, Any], bool]:
    """Publish a content-addressed single-frame atlas, never a raw-HDF5 admission."""
    atlas_builder = SCRIPT_DIR / "build_shearing_box_atlas.py"
    stamp = source_file_stamp(selected)
    source_hash = sha256_path(selected)
    contract = snapshot_contract(selected)
    identity = {
        "contract": "external-mri-single-atlas-cache-v1",
        "source": str(selected),
        "sourceSHA256": source_hash,
        "identitySHA256": contract["identitySHA256"],
        "runIdentitySHA256": contract["runIdentitySHA256"],
        "atlasBuilderSHA256": sha256_path(atlas_builder),
        "identityValidatorSHA256": sha256_path(
            SCRIPT_DIR / "mri_scientific_identity.py"
        ),
        "width": width,
        "height": height,
        "mappingContract": "axisymmetric-local-moments-v1",
    }
    cache_key = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    singles_root = cache_root / "mri_single_atlases"
    singles_root.mkdir(parents=True, exist_ok=True)
    target = singles_root / cache_key
    atlas = target / "atlas.bin"
    lock_path = singles_root / f".{cache_key}.lock"
    with lock_path.open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        cache_hit = False
        try:
            metadata = validate_atlas_artifact(
                atlas,
                expected_source_path=selected,
            )
            cache_hit = True
        except (OSError, ValueError, KeyError, json.JSONDecodeError):
            temporary = Path(
                tempfile.mkdtemp(prefix=f".{cache_key}.", dir=singles_root)
            )
            try:
                temporary_atlas = temporary / "atlas.bin"
                result = subprocess.run(
                    [
                        sys.executable,
                        str(atlas_builder),
                        "--input", str(selected),
                        "--output", str(temporary_atlas),
                        "--width", str(width),
                        "--height", str(height),
                    ],
                    text=True,
                    capture_output=True,
                )
                if result.returncode != 0:
                    detail = "\n".join(
                        line
                        for line in (result.stdout + result.stderr).splitlines()[-8:]
                        if line.strip()
                    )
                    raise ValueError(
                        "selected HDF5 failed MRI semantic preflight"
                        + (f": {detail}" if detail else "")
                    )
                validate_atlas_artifact(
                    temporary_atlas,
                    expected_source_path=selected,
                )
                verify_source_unchanged(
                    selected,
                    expected_stamp=stamp,
                    expected_sha256=source_hash,
                )
                displaced: Path | None = None
                if target.exists():
                    displaced = singles_root / f".obsolete-{cache_key}-{os.getpid()}"
                    os.replace(target, displaced)
                os.replace(temporary, target)
                if displaced is not None:
                    shutil.rmtree(displaced, ignore_errors=True)
            finally:
                if temporary.exists():
                    shutil.rmtree(temporary)
            metadata = validate_atlas_artifact(
                atlas,
                expected_source_path=selected,
            )
    verify_source_unchanged(
        selected,
        expected_stamp=stamp,
        expected_sha256=source_hash,
    )
    if metadata.get("sourceClass") != "external-shearing-box":
        raise ValueError("selected HDF5 is not an external shearing-box source")
    return atlas, metadata, cache_hit


def discover(selected: Path, minimum_frames: int) -> list[tuple[float, Path]]:
    selected_contract = snapshot_contract(selected)
    matches: list[tuple[float, Path]] = []
    rejected: list[str] = []
    for path in sorted(selected.parent.iterdir(), key=lambda item: item.name):
        if not path.is_file() or path.suffix.lower() not in EXTENSIONS:
            continue
        try:
            contract = snapshot_contract(path.resolve())
        except (OSError, ValueError) as error:
            rejected.append(f"{path.name}: {error}")
            continue
        if compatible(selected_contract, contract):
            matches.append((float(contract["orbit"]), path.resolve()))
    matches.sort(key=lambda item: (item[0], str(item[1])))
    if selected not in {path for _, path in matches}:
        raise ValueError("selected HDF5 was not retained by deterministic series discovery")
    if len(matches) < minimum_frames:
        detail = "; ".join(rejected[-3:])
        suffix = f" Rejected siblings: {detail}" if detail else ""
        raise ValueError(
            f"temporal MRI playback needs at least {minimum_frames} compatible snapshots "
            f"beside the selected series; found {len(matches)}.{suffix}"
        )
    orbits = [orbit for orbit, _ in matches]
    if any(not right > left for left, right in zip(orbits, orbits[1:])):
        raise ValueError("compatible snapshots have duplicate or non-increasing orbits_evolved")
    return matches


def verify_selected_binding(manifest_path: Path, selected: Path) -> dict[str, Any]:
    manifest = validate_stack_manifest(manifest_path, minimum_frames=2)
    selected_hash = sha256_path(selected)
    bound = False
    for frame in manifest["frames"]:
        sidecar = manifest_path.parent / frame["sidecarPath"]
        metadata = json.loads(sidecar.read_text(encoding="utf-8"))
        source = Path(str(metadata.get("source", ""))).expanduser().resolve()
        if source == selected:
            if frame.get("sourceSHA256") != selected_hash or metadata.get("sourceSHA256") != selected_hash:
                raise ValueError("selected source path is present but its SHA-256 binding differs")
            bound = True
    if not bound:
        raise ValueError("atlas stack is not bound to the selected HDF5 path")
    return manifest


def main() -> None:
    args = parse_args()
    selected = Path(args.selected).expanduser().resolve()
    if selected.suffix.lower() not in EXTENSIONS or not selected.is_file():
        raise SystemExit(f"selected source is not a readable .h5/.hdf5/.athdf file: {selected}")
    if args.width <= 0 or args.height <= 0 or args.minimum_frames < 2:
        raise SystemExit("width/height must be positive and minimum-frames must be at least 2")
    selected_stamp = source_file_stamp(selected)
    selected_sha256 = sha256_path(selected)
    cache_root = Path(args.cache_root).expanduser().resolve()
    try:
        single_atlas, single_metadata, single_cache_hit = prepare_single_snapshot(
            selected,
            cache_root,
            args.width,
            args.height,
        )
        verify_source_unchanged(
            selected,
            expected_stamp=selected_stamp,
            expected_sha256=selected_sha256,
        )
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(json.dumps({
            "status": "invalid",
            "selectedSource": str(selected),
            "error": str(error),
        }, sort_keys=True), file=sys.stderr)
        raise SystemExit(1)

    try:
        snapshots = discover(selected, args.minimum_frames)
        snapshot_identities = [snapshot_contract(path) for _, path in snapshots]
        stack_builder = SCRIPT_DIR / "build_shearing_box_atlas_stack.py"
        atlas_builder = SCRIPT_DIR / "build_shearing_box_atlas.py"
        identity = {
            "contract": "external-mri-atlas-cache-v1",
            "sources": [
                {
                    "path": str(path),
                    "orbit": orbit,
                    "sha256": sha256_path(path),
                    "identitySHA256": source_identity["identitySHA256"],
                    "snapshotID": source_identity["snapshotID"],
                }
                for (orbit, path), source_identity in zip(
                    snapshots,
                    snapshot_identities,
                )
            ],
            "seriesID": snapshot_identities[0]["series"],
            "runIdentitySHA256": snapshot_identities[0]["runIdentitySHA256"],
            "stackBuilderSHA256": sha256_path(stack_builder),
            "atlasBuilderSHA256": sha256_path(atlas_builder),
            "width": args.width,
            "height": args.height,
            "mappingContract": "axisymmetric-local-moments-v1",
        }
        cache_key = hashlib.sha256(
            json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        stacks_root = cache_root / "mri_atlas_stacks"
        stacks_root.mkdir(parents=True, exist_ok=True)
        target = stacks_root / cache_key
        manifest_path = target / "manifest.json"
        lock_path = stacks_root / f".{cache_key}.lock"
        with lock_path.open("a+b") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            cache_hit = False
            try:
                manifest = verify_selected_binding(manifest_path, selected)
                cache_hit = True
            except (OSError, ValueError, KeyError, json.JSONDecodeError):
                temporary = Path(tempfile.mkdtemp(prefix=f".{cache_key}.", dir=stacks_root))
                try:
                    command = [
                        sys.executable,
                        str(stack_builder),
                        "--output-dir", str(temporary),
                        "--width", str(args.width),
                        "--height", str(args.height),
                    ]
                    for _, source in snapshots:
                        command.extend(["--input", str(source)])
                    subprocess.run(command, check=True)
                    verify_selected_binding(temporary / "manifest.json", selected)
                    if target.exists():
                        shutil.rmtree(target)
                    os.replace(temporary, target)
                finally:
                    if temporary.exists():
                        shutil.rmtree(temporary)
                manifest = verify_selected_binding(manifest_path, selected)
        interpretation = manifest["sourceInterpretation"]
        verify_source_unchanged(
            selected,
            expected_stamp=selected_stamp,
            expected_sha256=selected_sha256,
        )
        report = {
            "status": "valid-stack",
            "cacheHit": cache_hit,
            "cacheKey": cache_key,
            "selectedSource": str(selected),
            "selectedSourceSHA256": selected_sha256,
            "singleAtlas": str(single_atlas),
            "singleAtlasCacheHit": single_cache_hit,
            "seriesID": manifest["scientificIdentity"]["seriesID"],
            "runIdentitySHA256": manifest["scientificIdentity"][
                "runIdentitySHA256"
            ],
            "sourceCount": len(snapshots),
            "sourceOrbits": [orbit for orbit, _ in snapshots],
            "manifest": str(manifest_path),
            "radiativePhotosphere": interpretation.get("radiativePhotosphere") is True,
            "temperatureIsTeff": interpretation.get("temperatureIsTeff") is True,
        }
        print(json.dumps(report, indent=2, sort_keys=True))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        interpretation = single_metadata.get("sourceInterpretation", {})
        identity_record = single_metadata.get("scientificIdentity", {})
        verify_source_unchanged(
            selected,
            expected_stamp=selected_stamp,
            expected_sha256=selected_sha256,
        )
        print(json.dumps({
            "status": "valid-single",
            "selectedSource": str(selected),
            "selectedSourceSHA256": selected_sha256,
            "singleAtlas": str(single_atlas),
            "singleAtlasCacheHit": single_cache_hit,
            "seriesID": identity_record.get("seriesID"),
            "runIdentitySHA256": identity_record.get("runIdentitySHA256"),
            "radiativePhotosphere": interpretation.get("radiativePhotosphere") is True,
            "temperatureIsTeff": interpretation.get("temperatureIsTeff") is True,
            "temperatureUnits": interpretation.get("temperatureUnits"),
            "stackError": str(error),
        }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
