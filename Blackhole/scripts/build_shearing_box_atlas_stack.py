#!/usr/bin/env python3
"""Build a hash-bound, time-interpolated MRI atlas stack from HDF5 snapshots."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import statistics
from pathlib import Path
from typing import Any

import h5py

from build_shearing_box_atlas import (
    ATLAS_MODEL,
    ATLAS_MAPPING_CONTRACT,
    ATLAS_SCHEMA_VERSION,
    BOOTSTRAP_SCIENTIFIC_LABEL,
    EXTERNAL_SCIENTIFIC_LABEL,
    SIMULATION_INITIAL_PERTURBATION,
    UNKNOWN_INITIAL_PERTURBATION,
    immutable_source_copy,
    sha256_path,
    validate_atlas_artifact,
    verify_source_unchanged,
)
from mri_scientific_identity import (
    IDENTITY_CONTRACT,
    validate_identity_record,
)


STACK_SCHEMA_VERSION = 3
STACK_INTERPOLATION = "linear-clamped"
IDENTITY_VALIDATOR_PATH = Path(__file__).with_name("mri_scientific_identity.py").resolve()


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def atomic_write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    os.close(descriptor)
    temporary = Path(name)
    try:
        with temporary.open("wb") as handle:
            handle.write((json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _resolved_member(manifest_path: Path, value: object, label: str) -> Path:
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError(f"{manifest_path}: {label} must be a non-empty relative path")
    candidate = (manifest_path.parent / value).resolve()
    try:
        candidate.relative_to(manifest_path.parent.resolve())
    except ValueError as error:
        raise ValueError(f"{manifest_path}: {label} escapes the stack directory") from error
    return candidate


def validate_stack_manifest(path: Path, *, minimum_frames: int = 2) -> dict[str, Any]:
    """Validate schema v3 and every manifest/sidecar/source/atlas hash binding."""
    path = path.expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"missing MRI atlas stack manifest: {path}")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("schemaVersion") != STACK_SCHEMA_VERSION:
        raise ValueError(f"{path}: expected schemaVersion {STACK_SCHEMA_VERSION}")
    if manifest.get("model") != ATLAS_MODEL:
        raise ValueError(f"{path}: wrong MRI model")
    if manifest.get("interpolation") != STACK_INTERPOLATION:
        raise ValueError(f"{path}: interpolation must be {STACK_INTERPOLATION}")
    source_class = manifest.get("sourceClass")
    if source_class not in {"bootstrap-athena-strat", "external-shearing-box"}:
        raise ValueError(f"{path}: source class is missing")
    if manifest.get("scientificPromotion") is not False:
        raise ValueError(f"{path}: bootstrap atlas stack cannot be scientifically promoted")
    initial_perturbation = manifest.get("simulationInitialPerturbation")
    if not isinstance(initial_perturbation, dict) or not isinstance(initial_perturbation.get("type"), str):
        raise ValueError(f"{path}: initial-perturbation provenance is missing")
    if source_class == "bootstrap-athena-strat":
        if manifest.get("scientificLabel") != BOOTSTRAP_SCIENTIFIC_LABEL:
            raise ValueError(f"{path}: bootstrap scientific label is missing or overstated")
        if initial_perturbation != SIMULATION_INITIAL_PERTURBATION:
            raise ValueError(f"{path}: Athena strat initial-perturbation provenance is missing")
    elif not str(manifest.get("scientificLabel", "")).startswith("external data-backed shearing-box;"):
        raise ValueError(f"{path}: external stack scientific label is missing")
    manifest_identity = manifest.get("scientificIdentity")
    if source_class == "external-shearing-box":
        if not isinstance(manifest_identity, dict):
            raise ValueError(f"{path}: external stack scientific identity is missing")
        if manifest_identity.get("contract") != IDENTITY_CONTRACT:
            raise ValueError(f"{path}: external stack identity contract differs")
        run_identity_text = manifest_identity.get("runIdentityCanonicalJSON")
        run_identity_hash = manifest_identity.get("runIdentitySHA256")
        if (
            not isinstance(run_identity_text, str)
            or not run_identity_text
            or not isinstance(run_identity_hash, str)
            or len(run_identity_hash) != 64
            or hashlib.sha256(run_identity_text.encode("utf-8")).hexdigest()
            != run_identity_hash
        ):
            raise ValueError(f"{path}: external stack canonical run identity binding failed")
        try:
            run_identity = json.loads(run_identity_text)
        except (TypeError, ValueError, json.JSONDecodeError) as error:
            raise ValueError(f"{path}: external stack run identity JSON is invalid") from error
        if (
            not isinstance(run_identity, dict)
            or run_identity.get("runID") != manifest_identity.get("runID")
            or run_identity.get("seriesID") != manifest_identity.get("seriesID")
        ):
            raise ValueError(f"{path}: external stack run/series identity summary differs")
    elif manifest_identity is not None:
        raise ValueError(f"{path}: bootstrap stack must use its separate trusted identity path")
    interpretation = manifest.get("sourceInterpretation")
    if not isinstance(interpretation, dict):
        raise ValueError(f"{path}: source interpretation is missing")
    if interpretation.get("activityIsTeff") is not False or interpretation.get("globalMorphologyProvided") is not False:
        raise ValueError(f"{path}: activity/global-morphology limitations are missing")
    radiative_photosphere = interpretation.get("radiativePhotosphere") is True
    temperature_is_teff = interpretation.get("temperatureIsTeff") is True
    if radiative_photosphere != temperature_is_teff:
        raise ValueError(f"{path}: radiative photosphere and T_eff declarations disagree")
    if temperature_is_teff and not str(interpretation.get("temperatureUnits", "")).strip():
        raise ValueError(f"{path}: certified radiative T_eff requires explicit temperature units")
    if source_class == "bootstrap-athena-strat" and (
        interpretation.get("radiativePhotosphere") is not False
        or interpretation.get("temperatureIsTeff") is not False
    ):
        raise ValueError(f"{path}: bootstrap radiative-source limitations are missing")
    if not isinstance(interpretation.get("activity"), str):
        raise ValueError(f"{path}: Maxwell-stress morphology-proxy label is missing")
    status = manifest.get("preparationStatus")
    if status is not None:
        if (
            not isinstance(status, dict)
            or status.get("scientificPromotion") is not False
            or status.get("scientificLabel") != manifest.get("scientificLabel")
            or status.get("radiativePhotosphere") is not False
            or status.get("simulationInitialPerturbation") != initial_perturbation
        ):
            raise ValueError(f"{path}: preparation status overstates the bootstrap source")
    width, height = manifest.get("width"), manifest.get("height")
    if not isinstance(width, int) or isinstance(width, bool) or width <= 0:
        raise ValueError(f"{path}: invalid width")
    if not isinstance(height, int) or isinstance(height, bool) or height <= 0:
        raise ValueError(f"{path}: invalid height")
    frames = manifest.get("frames")
    if not isinstance(frames, list) or len(frames) < minimum_frames:
        raise ValueError(f"{path}: at least {minimum_frames} frames are required")
    last_time = -1.0
    last_orbit = -float("inf")
    seen_paths: set[str] = set()
    seen_versions: set[str] = set()
    seen_snapshot_ids: set[str] = set()
    for index, frame in enumerate(frames):
        if not isinstance(frame, dict):
            raise ValueError(f"{path}: frame {index} is not an object")
        time = frame.get("time")
        if not isinstance(time, (int, float)) or isinstance(time, bool) or not (last_time < float(time) <= 1.0):
            raise ValueError(f"{path}: frame times must be finite, strictly increasing, and in [0,1]")
        if float(time) < 0.0:
            raise ValueError(f"{path}: frame times must be non-negative")
        last_time = float(time)
        orbit = frame.get("orbit")
        if (
            not isinstance(orbit, (int, float))
            or isinstance(orbit, bool)
            or not math.isfinite(float(orbit))
            or not float(orbit) > last_orbit
        ):
            raise ValueError(f"{path}: frame orbit times must be finite and strictly increasing")
        last_orbit = float(orbit)
        frame_path = _resolved_member(path, frame.get("path"), f"frame {index} path")
        sidecar_path = _resolved_member(path, frame.get("sidecarPath"), f"frame {index} sidecarPath")
        if str(frame_path) in seen_paths:
            raise ValueError(f"{path}: duplicate frame path")
        seen_paths.add(str(frame_path))
        version = frame.get("artifactVersion")
        if not isinstance(version, str) or not version.startswith("mri-atlas-v3-") or version in seen_versions:
            raise ValueError(f"{path}: frame artifact versions must be unique v3 identifiers")
        seen_versions.add(version)
        expected_sidecar = Path(str(frame_path) + ".json")
        if sidecar_path != expected_sidecar:
            raise ValueError(f"{path}: frame {index} sidecar path is not bound to its atlas")
        metadata = validate_atlas_artifact(frame_path)
        try:
            source_orbit = float(metadata.get("provenance", {}).get("orbits_evolved"))
        except (TypeError, ValueError):
            raise ValueError(f"{path}: frame {index} source orbit provenance is missing")
        if abs(source_orbit - float(orbit)) > 1.0e-12:
            raise ValueError(f"{path}: frame {index} orbit differs from source HDF5 provenance")
        if metadata.get("schemaVersion") != ATLAS_SCHEMA_VERSION:
            raise ValueError(f"{path}: frame {index} atlas schema mismatch")
        bindings = {
            "atlasSHA256": metadata.get("atlasSHA256"),
            "sourceSHA256": metadata.get("sourceSHA256"),
            "metadataSHA256": sha256_path(sidecar_path),
        }
        for key, actual in bindings.items():
            expected = frame.get(key)
            if not isinstance(expected, str) or len(expected) != 64 or expected != actual:
                raise ValueError(f"{path}: frame {index} {key} binding failed")
        if metadata.get("width") != width or metadata.get("height") != height:
            raise ValueError(f"{path}: frame {index} dimensions differ from manifest")
        if metadata.get("sourceClass") != source_class:
            raise ValueError(f"{path}: frame {index} source class differs")
        if source_class == "external-shearing-box":
            frame_identity = validate_identity_record(
                metadata.get("scientificIdentity"),
                expected_source_sha256=str(metadata.get("sourceSHA256", "")),
            )
            snapshot_id = str(frame_identity["snapshotID"])
            if snapshot_id in seen_snapshot_ids:
                raise ValueError(f"{path}: frame {index} duplicates snapshot identity")
            seen_snapshot_ids.add(snapshot_id)
            if (
                frame_identity["runIdentitySHA256"]
                != manifest_identity["runIdentitySHA256"]
                or frame_identity["runIdentityCanonicalJSON"]
                != manifest_identity["runIdentityCanonicalJSON"]
                or frame_identity["runID"] != manifest_identity["runID"]
                or frame_identity["seriesID"] != manifest_identity["seriesID"]
                or frame.get("identitySHA256") != frame_identity["identitySHA256"]
                or frame.get("runIdentitySHA256")
                != frame_identity["runIdentitySHA256"]
                or frame.get("seriesID") != frame_identity["seriesID"]
                or frame.get("snapshotID") != frame_identity["snapshotID"]
                or abs(
                    float(frame_identity["orbitsEvolved"])
                    - float(frame["orbit"])
                ) > 1.0e-12
            ):
                raise ValueError(f"{path}: frame {index} external run/frame identity differs")
        frame_interpretation = metadata.get("sourceInterpretation", {})
        if (
            frame_interpretation.get("radiativePhotosphere") is not radiative_photosphere
            or frame_interpretation.get("temperatureIsTeff") is not temperature_is_teff
            or (
                temperature_is_teff
                and str(frame_interpretation.get("temperatureUnits", "")).strip()
                != str(interpretation.get("temperatureUnits", "")).strip()
            )
        ):
            raise ValueError(f"{path}: frame {index} radiative-source provenance differs")
        if source_class == "bootstrap-athena-strat":
            if metadata.get("scientificLabel") != BOOTSTRAP_SCIENTIFIC_LABEL:
                raise ValueError(f"{path}: frame {index} scientific label differs")
            if metadata.get("simulationInitialPerturbation") != SIMULATION_INITIAL_PERTURBATION:
                raise ValueError(f"{path}: frame {index} initial-perturbation provenance differs")
        mapping = metadata.get("mapping", {})
        if mapping.get("contract") != ATLAS_MAPPING_CONTRACT:
            raise ValueError(f"{path}: frame {index} uses a stale global mapping contract")
        if mapping.get("globalAzimuthalMorphologyApplied") is not False:
            raise ValueError(f"{path}: frame {index} maps unmeasured global morphology")
        if mapping.get("globalFourierPhaseSurrogateApplied") is not False:
            raise ValueError(f"{path}: frame {index} enables a global Fourier surrogate")
        if mapping.get("globalShearWindingApplied") is not False:
            raise ValueError(f"{path}: frame {index} enables global shear winding")
    builder = manifest.get("builder")
    if not isinstance(builder, dict) or builder.get("name") != Path(__file__).name:
        raise ValueError(f"{path}: stack builder provenance missing")
    if builder.get("scriptSHA256") != sha256_path(Path(__file__).resolve()):
        raise ValueError(f"{path}: stack builder SHA-256 differs from the active builder")
    if builder.get("atlasBuilderSHA256") != sha256_path(
        Path(__file__).with_name("build_shearing_box_atlas.py").resolve()
    ):
        raise ValueError(f"{path}: atlas builder SHA-256 differs from the active builder")
    if builder.get("identityValidatorSHA256") != sha256_path(IDENTITY_VALIDATOR_PATH):
        raise ValueError(f"{path}: MRI identity validator SHA-256 differs from the active validator")
    if not isinstance(builder.get("config"), dict):
        raise ValueError(f"{path}: stack builder configuration missing")
    source_hashes = builder["config"].get("sourceSHA256")
    if source_hashes != [frame["sourceSHA256"] for frame in frames]:
        raise ValueError(f"{path}: builder source-hash configuration differs from frames")
    source_orbits = builder["config"].get("sourceOrbits")
    if source_orbits != [float(frame["orbit"]) for frame in frames]:
        raise ValueError(f"{path}: builder source-orbit configuration differs from frames")
    if source_class == "external-shearing-box":
        if (
            builder["config"].get("runIdentitySHA256")
            != manifest_identity["runIdentitySHA256"]
            or builder["config"].get("seriesID") != manifest_identity["seriesID"]
            or builder["config"].get("frameIdentitySHA256")
            != [frame.get("identitySHA256") for frame in frames]
        ):
            raise ValueError(f"{path}: builder identity configuration differs from frames")
    if float(frames[0]["time"]) != 0.0 or float(frames[-1]["time"]) != 1.0:
        raise ValueError(f"{path}: clamped stack must span normalized time 0..1")
    activity_series = manifest.get("activityTimeSeries")
    activity_normalization = manifest.get("activityNormalization")
    if not isinstance(activity_series, list) or len(activity_series) != len(frames):
        raise ValueError(f"{path}: measured activity time series is missing")
    if not isinstance(activity_normalization, dict) or activity_normalization.get("policy") != "max-of-frame-means":
        raise ValueError(f"{path}: stack-wide mean-stress normalization is missing")
    normalization_value = activity_normalization.get("value")
    if not isinstance(normalization_value, (int, float)) or not math.isfinite(float(normalization_value)) or float(normalization_value) <= 0.0:
        raise ValueError(f"{path}: activity normalization is invalid")
    for index, (row, frame) in enumerate(zip(activity_series, frames)):
        if not isinstance(row, dict) or float(row.get("orbit", float("nan"))) != float(frame["orbit"]):
            raise ValueError(f"{path}: activity time-series orbit {index} is not frame-bound")
        for key in ("mean", "variance", "standardDeviation", "coefficientOfVariation", "normalizedMean"):
            value = row.get(key)
            if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ValueError(f"{path}: activity time-series {key} is invalid")
    if source_class == "bootstrap-athena-strat":
        for index, frame in enumerate(frames):
            metadata = validate_atlas_artifact(_resolved_member(path, frame["path"], f"frame {index} path"))
            if metadata.get("sourceInterpretation", {}).get("activityIsTeff") is not False:
                raise ValueError(f"{path}: bootstrap activity is incorrectly treated as T_eff")
            if metadata.get("temperatureStatistics", {}).get("bootstrapTemperatureExactlyUnity") is not True:
                raise ValueError(f"{path}: bootstrap temperature-unity proof is missing")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", action="append", required=True, help="ordered HDF5 snapshot; repeat")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--width", type=int, default=512)
    parser.add_argument("--height", type=int, default=256)
    parser.add_argument("--r-min", type=float, default=1.0)
    parser.add_argument("--r-max", type=float, default=9.0)
    parser.add_argument("--r-warp", type=float, default=0.65)
    args = parser.parse_args()
    if len(args.input) < 2:
        raise SystemExit("atlas stack requires at least two HDF5 snapshots")
    if args.width <= 0 or args.height <= 0 or args.r_max <= args.r_min or args.r_warp <= 0.0:
        raise SystemExit("invalid atlas-stack dimensions or radial mapping")

    output = Path(args.output_dir).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    builder = Path(__file__).with_name("build_shearing_box_atlas.py").resolve()
    sources = [Path(value).expanduser().resolve() for value in args.input]
    missing = [str(source) for source in sources if not source.is_file()]
    if missing:
        raise SystemExit(f"missing MRI snapshot(s): {', '.join(missing)}")
    source_hashes: list[str] = []
    source_stamps: list[tuple[int, int, int, int, int]] = []
    source_orbits: list[float] = []
    for source in sources:
        directory, snapshot, stamp, source_hash = immutable_source_copy(source)
        try:
            with h5py.File(snapshot, "r") as h5:
                try:
                    source_orbits.append(float(h5.attrs["orbits_evolved"]))
                except (KeyError, TypeError, ValueError) as error:
                    raise SystemExit(
                        f"{source}: missing finite orbits_evolved metadata"
                    ) from error
            verify_source_unchanged(
                source,
                expected_stamp=stamp,
                expected_sha256=source_hash,
            )
        finally:
            directory.cleanup()
        source_hashes.append(source_hash)
        source_stamps.append(stamp)
    if not all(math.isfinite(value) for value in source_orbits):
        raise SystemExit("atlas stack source orbits must be finite")
    if any(right <= left for left, right in zip(source_orbits, source_orbits[1:])):
        raise SystemExit("atlas stack source orbits must be strictly increasing")
    orbit_span = source_orbits[-1] - source_orbits[0]
    if not orbit_span > 0.0:
        raise SystemExit("atlas stack requires a positive source-orbit span")
    def atlas_builder_command(
        source: Path,
        target: Path,
        *,
        activity_normalization: float = 0.0,
        temperature_normalization: float = 0.0,
    ) -> list[str]:
        command = [
            sys.executable,
            str(builder),
            "--input", str(source),
            "--output", str(target),
            "--width", str(args.width),
            "--height", str(args.height),
            "--r-min", str(args.r_min),
            "--r-max", str(args.r_max),
            "--r-warp", str(args.r_warp),
        ]
        if activity_normalization > 0.0:
            command.extend(["--activity-normalization", repr(activity_normalization)])
        if temperature_normalization > 0.0:
            command.extend(["--temperature-normalization", repr(temperature_normalization)])
        return command

    # First pass measures each source independently.  The final artifacts are
    # then rebuilt with one immutable normalization shared by the whole stack.
    # Probe artifacts live in a private temporary directory and are never
    # published as renderer inputs.
    probe_metadata: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix=".mri-moment-probe.", dir=output) as probe_dir:
        probe_root = Path(probe_dir)
        for index, source in enumerate(sources):
            probe = probe_root / f"probe_{index:04d}.bin"
            subprocess.run(atlas_builder_command(source, probe), check=True)
            probe_metadata.append(validate_atlas_artifact(probe, expected_source_path=source))
    probe_source_classes = {
        str(metadata["sourceClass"]) for metadata in probe_metadata
    }
    if len(probe_source_classes) != 1:
        raise SystemExit("atlas stack cannot mix bootstrap and external source classes")
    probe_source_class = probe_source_classes.pop()
    scientific_identity: dict[str, Any] | None = None
    frame_identity_hashes: list[str] = []
    if probe_source_class == "external-shearing-box":
        identities = [
            validate_identity_record(
                metadata.get("scientificIdentity"),
                expected_source_sha256=source_hash,
            )
            for metadata, source_hash in zip(probe_metadata, source_hashes)
        ]
        first_identity = identities[0]
        if any(
            identity["runIdentitySHA256"] != first_identity["runIdentitySHA256"]
            or identity["runIdentityCanonicalJSON"]
            != first_identity["runIdentityCanonicalJSON"]
            or identity["runID"] != first_identity["runID"]
            or identity["seriesID"] != first_identity["seriesID"]
            for identity in identities[1:]
        ):
            raise SystemExit(
                "external MRI atlas stack cannot mix run or series identities"
            )
        snapshot_ids = [str(identity["snapshotID"]) for identity in identities]
        if len(snapshot_ids) != len(set(snapshot_ids)):
            raise SystemExit("external MRI atlas stack snapshot identities must be unique")
        if any(
            abs(float(identity["orbitsEvolved"]) - orbit) > 1.0e-12
            for identity, orbit in zip(identities, source_orbits)
        ):
            raise SystemExit("external MRI frame identity orbit differs from HDF5 orbit")
        frame_identity_hashes = [
            str(identity["identitySHA256"]) for identity in identities
        ]
        scientific_identity = {
            "contract": IDENTITY_CONTRACT,
            "runIdentitySHA256": first_identity["runIdentitySHA256"],
            "runIdentityCanonicalJSON": first_identity[
                "runIdentityCanonicalJSON"
            ],
            "runID": first_identity["runID"],
            "seriesID": first_identity["seriesID"],
        }
    activity_means = [
        float(metadata["activityStatistics"]["measuredSurface"]["mean"])
        for metadata in probe_metadata
    ]
    activity_normalization = max(activity_means)
    teff_flags = [
        metadata["sourceInterpretation"].get("temperatureIsTeff") is True
        for metadata in probe_metadata
    ]
    if any(teff_flags) and not all(teff_flags):
        raise SystemExit("atlas stack cannot mix certified radiative T_eff and non-T_eff frames")
    temperature_normalization = (
        float(statistics.median(
            float(metadata["temperatureStatistics"]["mean"])
            for metadata in probe_metadata
        ))
        if all(teff_flags)
        else 0.0
    )

    config = {
        "width": args.width,
        "height": args.height,
        "rMin": args.r_min,
        "rMax": args.r_max,
        "rWarp": args.r_warp,
        "sourceSHA256": source_hashes,
        "sourceOrbits": source_orbits,
        "mappingContract": ATLAS_MAPPING_CONTRACT,
        "activityNormalization": activity_normalization,
        "temperatureNormalization": temperature_normalization if temperature_normalization > 0.0 else None,
        **(
            {
                "runIdentitySHA256": scientific_identity["runIdentitySHA256"],
                "seriesID": scientific_identity["seriesID"],
                "frameIdentitySHA256": frame_identity_hashes,
            }
            if scientific_identity is not None
            else {}
        ),
    }
    stack_version = canonical_sha256(
        {
            "schemaVersion": STACK_SCHEMA_VERSION,
            "config": config,
            "builderSHA256": sha256_path(Path(__file__).resolve()),
            "atlasBuilderSHA256": sha256_path(builder),
        }
    )
    frames: list[dict[str, Any]] = []
    frame_metadata: list[dict[str, Any]] = []
    for index, (source, source_sha) in enumerate(zip(sources, source_hashes)):
        artifact_version = f"mri-atlas-v3-{stack_version[:16]}-{index:04d}-{source_sha[:16]}"
        target = output / f"{artifact_version}.bin"
        subprocess.run(
            atlas_builder_command(
                source,
                target,
                activity_normalization=activity_normalization,
                temperature_normalization=temperature_normalization,
            ),
            check=True,
        )
        metadata = validate_atlas_artifact(target, expected_source_path=source)
        frame_metadata.append(metadata)
        sidecar = Path(str(target) + ".json")
        frame_identity = (
            validate_identity_record(
                metadata.get("scientificIdentity"),
                expected_source_sha256=source_sha,
            )
            if probe_source_class == "external-shearing-box"
            else None
        )
        frames.append(
            {
                "path": target.name,
                "sidecarPath": sidecar.name,
                "time": (source_orbits[index] - source_orbits[0]) / orbit_span,
                "orbit": source_orbits[index],
                "artifactVersion": artifact_version,
                "atlasSHA256": metadata["atlasSHA256"],
                "sourceSHA256": metadata["sourceSHA256"],
                "metadataSHA256": sha256_path(sidecar),
                **(
                    {
                        "identitySHA256": frame_identity["identitySHA256"],
                        "runIdentitySHA256": frame_identity[
                            "runIdentitySHA256"
                        ],
                        "seriesID": frame_identity["seriesID"],
                        "snapshotID": frame_identity["snapshotID"],
                    }
                    if frame_identity is not None
                    else {}
                ),
            }
        )
    source_classes = {str(metadata["sourceClass"]) for metadata in frame_metadata}
    if len(source_classes) != 1:
        raise SystemExit("atlas stack cannot mix bootstrap and external source classes")
    source_class = source_classes.pop()
    if source_class == "bootstrap-athena-strat":
        scientific_label = BOOTSTRAP_SCIENTIFIC_LABEL
        initial_perturbation = SIMULATION_INITIAL_PERTURBATION
        activity_label = "positive Maxwell-stress axisymmetric moment diagnostic max(-Bx*By,0)"
        source_interpretation = {
            "equationOfState": "isothermal",
            "radiationEnabled": False,
            "energyEquationEnabled": False,
            "opacity": "1 code-unit",
            "tauSurface": "code-unit tau~1 proxy",
            "radiativePhotosphere": False,
            "activity": activity_label,
            "activityIsDissipation": False,
            "activityIsTeff": False,
            "temperatureIsTeff": False,
            "globalMorphologyProvided": False,
        }
    else:
        scientific_label = EXTERNAL_SCIENTIFIC_LABEL
        perturbations = [metadata["simulationInitialPerturbation"] for metadata in frame_metadata]
        initial_perturbation = (
            perturbations[0]
            if all(value == perturbations[0] for value in perturbations)
            else UNKNOWN_INITIAL_PERTURBATION
        )
        activity_label = "per-frame external data-backed activity; see hash-bound sidecars"
        temperature_units: str | None = None
        if all(teff_flags):
            declared_units = [
                str(metadata["sourceInterpretation"].get("temperatureUnits", "")).strip()
                for metadata in frame_metadata
            ]
            if not declared_units[0] or any(value != declared_units[0] for value in declared_units):
                raise SystemExit(
                    "certified radiative T_eff stack requires one explicit temperature unit "
                    "shared by every frame"
                )
            temperature_units = declared_units[0]
        source_interpretation = {
            "equationOfState": "per-frame; see hash-bound sidecars",
            "radiationEnabled": "per-frame; see hash-bound sidecars",
            "energyEquationEnabled": "per-frame; see hash-bound sidecars",
            "opacity": "per-frame; see hash-bound sidecars",
            "tauSurface": "per-frame; see hash-bound sidecars",
            "radiativePhotosphere": all(
                metadata["sourceInterpretation"].get("radiativePhotosphere") is True
                for metadata in frame_metadata
            ),
            "activity": activity_label,
            "activityIsDissipation": all(
                metadata["sourceInterpretation"].get("activityIsDissipation") is True
                for metadata in frame_metadata
            ),
            "activityIsTeff": False,
            "temperatureIsTeff": all(teff_flags),
            **({"temperatureUnits": temperature_units} if temperature_units is not None else {}),
            "globalMorphologyProvided": False,
        }
    activity_time_series = []
    temperature_time_series = []
    for orbit, metadata in zip(source_orbits, frame_metadata):
        measured = metadata["activityStatistics"]["measuredSurface"]
        activity_time_series.append({
            "orbit": orbit,
            "mean": float(measured["mean"]),
            "variance": float(measured["variance"]),
            "standardDeviation": float(measured["standardDeviation"]),
            "coefficientOfVariation": float(measured["coefficientOfVariation"]),
            "normalizedMean": float(metadata["activityStatistics"]["normalization"]["normalizedMean"]),
        })
        temperature_stats = metadata["temperatureStatistics"]
        temperature_time_series.append({
            "orbit": orbit,
            "certifiedRadiativeTeff": temperature_stats.get("certifiedRadiativeTeff") is True,
            "mean": temperature_stats.get("mean"),
            "variance": temperature_stats.get("variance"),
            "atlasTemperatureMultiplier": temperature_stats.get("atlasTemperatureMultiplier"),
        })
    manifest = {
        "schemaVersion": STACK_SCHEMA_VERSION,
        "model": ATLAS_MODEL,
        "interpolation": STACK_INTERPOLATION,
        "sourceClass": source_class,
        "scientificPromotion": False,
        "scientificLabel": scientific_label,
        **(
            {"scientificIdentity": scientific_identity}
            if scientific_identity is not None
            else {}
        ),
        "simulationInitialPerturbation": initial_perturbation,
        "sourceInterpretation": source_interpretation,
        "mappingContract": ATLAS_MAPPING_CONTRACT,
        "activityNormalization": {
            "policy": "max-of-frame-means",
            "value": activity_normalization,
            "quantity": "selected-surface positive activity/stress mean in source code units",
        },
        "activityTimeSeries": activity_time_series,
        "temperatureNormalization": {
            "policy": "median-of-certified-frame-means" if temperature_normalization > 0.0 else "disabled-non-radiative",
            "value": temperature_normalization if temperature_normalization > 0.0 else None,
        },
        "temperatureTimeSeries": temperature_time_series,
        "frames": frames,
        "width": args.width,
        "height": args.height,
        "rNormMin": args.r_min,
        "rNormMax": args.r_max,
        "rNormWarp": args.r_warp,
        "stackVersionSHA256": stack_version,
        "builder": {
            "name": Path(__file__).name,
            "scriptSHA256": sha256_path(Path(__file__).resolve()),
            "atlasBuilderSHA256": sha256_path(builder),
            "identityValidatorSHA256": sha256_path(IDENTITY_VALIDATOR_PATH),
            "config": config,
        },
        "limitations": [
            "local box reduced to axisymmetric one-point moments; no global morphology",
            "linear interpolation updates diagnostics between finite MHD snapshots",
            "stack integrity is not MRI convergence evidence",
            "preview/bootstrap Maxwell stress is not dissipation or radiative T_eff",
        ],
    }
    path = output / "manifest.json"
    for source, stamp, source_hash in zip(
        sources,
        source_stamps,
        source_hashes,
    ):
        verify_source_unchanged(
            source,
            expected_stamp=stamp,
            expected_sha256=source_hash,
        )
    atomic_write_json(path, manifest)
    validate_stack_manifest(path)
    print(f"saved MRI atlas stack: {path} ({len(frames)} frames, schema v3)")


if __name__ == "__main__":
    main()
