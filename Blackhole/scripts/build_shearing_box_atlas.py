#!/usr/bin/env python3
"""Reduce a shearing-box snapshot to axisymmetric local statistical moments.

The local box contains no measured phase relation between separated global-disk
locations.  Consequently this bridge is deliberately forbidden from painting
the box's two-dimensional morphology around a global disk.  It records measured
one-point moments in metadata and writes only axisymmetric diagnostic channels.
For non-radiative inputs the temperature multiplier is exactly one, preserving
the analytic Novikov--Thorne source.  A temperature channel may vary only when
the input explicitly declares a radiative photosphere and a T_eff dataset.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable

import numpy as np

try:
    import h5py  # type: ignore
except Exception:  # pragma: no cover - reported by main
    h5py = None

from mri_scientific_identity import (
    load_external_identity,
    validate_identity_record,
)


ATLAS_SCHEMA_VERSION = 3
ATLAS_MODEL = "mri-shearing-box-disk-v1"
ATLAS_MAPPING_CONTRACT = "axisymmetric-local-moments-v1"
BOOTSTRAP_SCIENTIFIC_LABEL = (
    "preview/bootstrap; Maxwell-stress axisymmetric statistics only; "
    "no radiative Teff or global MRI morphology"
)
SIMULATION_INITIAL_PERTURBATION = {
    "type": "official-strat-random-density-velocity",
    "amp": 0.025,
    "ipert": 1,
    "seedRule": "-1-meshblock_gid",
    "deterministic": True,
}
EXTERNAL_SCIENTIFIC_LABEL = (
    "external data-backed shearing-box; scientific promotion requires supplied validation"
)
UNKNOWN_INITIAL_PERTURBATION = {
    "type": "unknown/unreported",
    "amp": None,
    "ipert": None,
    "seedRule": "unknown/unreported",
    "deterministic": False,
}
ATLAS_FORMAT = "float4"
ATLAS_CHANNELS = [
    "temperature_multiplier",
    "mhd_activity",
    "vr_perturbation",
    "vphi_scale",
]
IDENTITY_VALIDATOR_PATH = Path(__file__).with_name("mri_scientific_identity.py").resolve()


def validate_atlas_payload_contract(
    atlas_path: Path,
    metadata: dict[str, Any],
) -> float:
    """Validate the source-class-dependent float4 payload and return activity.

    Non-radiative local-box moments have no right to alter the analytic NT
    temperature or paint a global phase. Under axisymmetric-local-moments-v1,
    even a certified external radiative photosphere supplies only one
    frame-wide T_eff moment; spatial T_eff requires a different mapping
    contract. Activity and velocity lanes remain axisymmetric/neutral too.
    """
    width = int(metadata["width"])
    height = int(metadata["height"])
    atlas = np.fromfile(atlas_path, dtype="<f4").reshape(height, width, 4)
    interpretation = metadata.get("sourceInterpretation", {})
    certified_radiative_teff = (
        metadata.get("sourceClass") == "external-shearing-box"
        and interpretation.get("radiativePhotosphere") is True
        and interpretation.get("temperatureIsTeff") is True
        and bool(str(interpretation.get("temperatureUnits", "")).strip())
    )
    if not np.all(np.isfinite(atlas)):
        raise ValueError(f"{atlas_path}: atlas payload contains non-finite values")
    temperature = atlas[..., 0]
    activity = atlas[..., 1]
    first_temperature_bits = temperature.reshape(-1).view("<u4")[0]
    if np.any(temperature.view("<u4") != first_temperature_bits):
        raise ValueError(f"{atlas_path}: temperature lane contains a forbidden spatial phase")
    if certified_radiative_teff:
        if np.any(temperature < 0.65) or np.any(temperature > 1.80):
            raise ValueError(f"{atlas_path}: radiative T_eff multiplier leaves [0.65,1.80]")
    elif np.any(temperature.view("<u4") != np.float32(1.0).view("<u4")):
        raise ValueError(f"{atlas_path}: non-radiative source changed analytic NT temperature")
    first_activity_bits = activity.reshape(-1).view("<u4")[0]
    if np.any(activity.view("<u4") != first_activity_bits):
        raise ValueError(f"{atlas_path}: activity lane contains a forbidden spatial phase")
    if float(activity.flat[0]) < 0.0 or float(activity.flat[0]) > 1.0:
        raise ValueError(f"{atlas_path}: activity lane leaves [0,1]")
    if np.any(atlas[..., 2].view("<u4") != np.float32(0.0).view("<u4")):
        raise ValueError(f"{atlas_path}: radial-velocity lane is not exactly neutral")
    if np.any(atlas[..., 3].view("<u4") != np.float32(1.0).view("<u4")):
        raise ValueError(f"{atlas_path}: azimuthal-velocity lane is not exactly neutral")
    return float(activity.flat[0])


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_file_stamp(path: Path) -> tuple[int, int, int, int, int]:
    """Identity/size/times used to reject a source changed during a build."""
    status = path.stat()
    if not path.is_file():
        raise ValueError(f"MRI source is not a regular file: {path}")
    return (
        int(status.st_dev),
        int(status.st_ino),
        int(status.st_size),
        int(status.st_mtime_ns),
        int(status.st_ctime_ns),
    )


def verify_source_unchanged(
    path: Path,
    *,
    expected_stamp: tuple[int, int, int, int, int],
    expected_sha256: str,
) -> None:
    if source_file_stamp(path) != expected_stamp:
        raise ValueError("MRI source identity/size/timestamps changed during atlas construction")
    if sha256_path(path) != expected_sha256:
        raise ValueError("MRI source SHA-256 changed during atlas construction")


def immutable_source_copy(
    path: Path,
) -> tuple[tempfile.TemporaryDirectory[str], Path, tuple[int, int, int, int, int], str]:
    """Make and certify a byte-copy snapshot before h5py parses the source.

    Reading the live HDF5 directly can combine epochs when a simulation is
    concurrently writing. The copy hash must equal a fresh post-copy hash of
    the unchanged original, so a write-during-copy cannot be published.
    """
    stamp = source_file_stamp(path)
    directory = tempfile.TemporaryDirectory(prefix="mri_immutable_source_")
    snapshot = Path(directory.name) / "source.h5"
    digest = hashlib.sha256()
    try:
        with path.open("rb") as source, snapshot.open("xb") as target:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
                target.write(block)
            target.flush()
            os.fsync(target.fileno())
        copied_sha256 = digest.hexdigest()
        verify_source_unchanged(
            path,
            expected_stamp=stamp,
            expected_sha256=copied_sha256,
        )
        return directory, snapshot, stamp, copied_sha256
    except Exception:
        directory.cleanup()
        raise


def _write_fsynced(path: Path, payload: bytes) -> None:
    with path.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())


def atomic_write_atlas_artifact(output_path: Path, atlas_payload: bytes, metadata: dict[str, Any]) -> None:
    """Publish the binary/sidecar pair without exposing partial file contents.

    POSIX cannot atomically rename two independent files as one transaction.
    Each member is therefore written and fsynced privately before replacement,
    while the full cross-file hashes make either possible half-published state
    fail closed in every contract-aware loader.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path = Path(str(output_path) + ".json")
    binary_fd, binary_name = tempfile.mkstemp(prefix=f".{output_path.name}.", suffix=".tmp", dir=output_path.parent)
    metadata_fd, metadata_name = tempfile.mkstemp(prefix=f".{metadata_path.name}.", suffix=".tmp", dir=output_path.parent)
    os.close(binary_fd)
    os.close(metadata_fd)
    binary_tmp = Path(binary_name)
    metadata_tmp = Path(metadata_name)
    try:
        _write_fsynced(binary_tmp, atlas_payload)
        _write_fsynced(
            metadata_tmp,
            (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        )
        os.replace(binary_tmp, output_path)
        os.replace(metadata_tmp, metadata_path)
    finally:
        binary_tmp.unlink(missing_ok=True)
        metadata_tmp.unlink(missing_ok=True)


def validate_atlas_artifact(
    atlas_path: Path,
    *,
    expected_source_path: Path | None = None,
) -> dict[str, Any]:
    """Validate the complete MRI atlas v2 contract and return its sidecar."""
    atlas_path = atlas_path.expanduser().resolve()
    metadata_path = Path(str(atlas_path) + ".json")
    if not atlas_path.is_file() or not metadata_path.is_file():
        raise ValueError(f"atlas artifact pair is incomplete: {atlas_path}")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata.get("schemaVersion") != ATLAS_SCHEMA_VERSION:
        raise ValueError(f"{metadata_path}: expected schemaVersion {ATLAS_SCHEMA_VERSION}")
    if metadata.get("model") != ATLAS_MODEL:
        raise ValueError(f"{metadata_path}: wrong MRI model")
    if metadata.get("format") != ATLAS_FORMAT or metadata.get("channels") != ATLAS_CHANNELS:
        raise ValueError(f"{metadata_path}: wrong float4 channel contract")
    width = metadata.get("width")
    height = metadata.get("height")
    if not isinstance(width, int) or isinstance(width, bool) or width <= 0:
        raise ValueError(f"{metadata_path}: invalid width")
    if not isinstance(height, int) or isinstance(height, bool) or height <= 0:
        raise ValueError(f"{metadata_path}: invalid height")
    expected_bytes = width * height * 4 * np.dtype("<f4").itemsize
    if atlas_path.stat().st_size != expected_bytes:
        raise ValueError(
            f"{atlas_path}: byte count {atlas_path.stat().st_size} != {expected_bytes}"
        )
    atlas_sha = sha256_path(atlas_path)
    if metadata.get("atlasSHA256") != atlas_sha:
        raise ValueError(f"{atlas_path}: atlas SHA-256 does not match sidecar")
    source_sha = metadata.get("sourceSHA256")
    if not isinstance(source_sha, str) or len(source_sha) != 64:
        raise ValueError(f"{metadata_path}: missing full source SHA-256")
    source_path = expected_source_path
    if source_path is None:
        source_value = metadata.get("source")
        if isinstance(source_value, str) and source_value:
            candidate = Path(source_value).expanduser()
            if candidate.is_file():
                source_path = candidate
    if source_path is not None:
        source_path = source_path.expanduser().resolve()
        if not source_path.is_file() or sha256_path(source_path) != source_sha:
            raise ValueError(f"{metadata_path}: source SHA-256 binding failed")
    mapping = metadata.get("mapping")
    if not isinstance(mapping, dict):
        raise ValueError(f"{metadata_path}: mapping contract missing")
    if mapping.get("globalFourierPhaseSurrogateApplied") is not False:
        raise ValueError(f"{metadata_path}: global Fourier phase surrogate must be disabled")
    if mapping.get("globalShearWindingApplied") is not False:
        raise ValueError(f"{metadata_path}: renderer shear winding must be disabled")
    if mapping.get("contract") != ATLAS_MAPPING_CONTRACT:
        raise ValueError(f"{metadata_path}: active axisymmetric mapping contract missing")
    if mapping.get("globalAzimuthalMorphologyApplied") is not False:
        raise ValueError(f"{metadata_path}: local-box morphology must not be mapped globally")
    if "no local-box spatial phase is mapped" not in str(mapping.get("correlationExtentPolicy", "")):
        raise ValueError(f"{metadata_path}: zero-global-phase policy missing")
    builder = metadata.get("builder")
    if not isinstance(builder, dict) or builder.get("name") != Path(__file__).name:
        raise ValueError(f"{metadata_path}: builder provenance missing")
    if builder.get("scriptSHA256") != sha256_path(Path(__file__).resolve()):
        raise ValueError(f"{metadata_path}: builder script SHA-256 missing")
    if builder.get("identityValidatorSHA256") != sha256_path(IDENTITY_VALIDATOR_PATH):
        raise ValueError(f"{metadata_path}: MRI identity validator SHA-256 differs")
    if not isinstance(builder.get("config"), dict):
        raise ValueError(f"{metadata_path}: builder configuration missing")
    if metadata.get("arbitraryNoiseInjected") is not False:
        raise ValueError(f"{metadata_path}: arbitrary-noise provenance is not fail-closed")
    source_class = metadata.get("sourceClass")
    if source_class not in {"bootstrap-athena-strat", "external-shearing-box"}:
        raise ValueError(f"{metadata_path}: MRI source class is missing")
    if metadata.get("scientificPromotion") is not False:
        raise ValueError(f"{metadata_path}: atlas bridge cannot self-promote scientific claims")
    initial = metadata.get("simulationInitialPerturbation")
    if not isinstance(initial, dict) or not isinstance(initial.get("type"), str):
        raise ValueError(f"{metadata_path}: initial-perturbation provenance object is missing")
    if source_class == "bootstrap-athena-strat":
        if initial != SIMULATION_INITIAL_PERTURBATION:
            raise ValueError(f"{metadata_path}: Athena strat initial-perturbation provenance is missing")
        if metadata.get("scientificLabel") != BOOTSTRAP_SCIENTIFIC_LABEL:
            raise ValueError(f"{metadata_path}: bootstrap scientific label is missing or overstated")
    else:
        if not str(metadata.get("scientificLabel", "")).startswith(
            "external data-backed shearing-box;"
        ):
            raise ValueError(f"{metadata_path}: external source label is missing")
        identity_record = validate_identity_record(
            metadata.get("scientificIdentity"),
            expected_source_sha256=source_sha,
        )
        if abs(
            float(identity_record["orbitsEvolved"])
            - float(metadata.get("provenance", {}).get("orbits_evolved"))
        ) > 1.0e-12:
            raise ValueError(f"{metadata_path}: identity/source orbit provenance differs")
        if source_path is not None:
            if h5py is None:
                raise ValueError(f"{metadata_path}: h5py is required for external identity")
            directory, snapshot, stamp, snapshot_sha = immutable_source_copy(
                source_path
            )
            try:
                if snapshot_sha != source_sha:
                    raise ValueError(
                        f"{metadata_path}: source SHA-256 binding failed"
                    )
                with h5py.File(snapshot, "r") as h5:
                    active_identity = load_external_identity(
                        source_path,
                        h5,
                        source_sha256=source_sha,
                    )
                verify_source_unchanged(
                    source_path,
                    expected_stamp=stamp,
                    expected_sha256=source_sha,
                )
            finally:
                directory.cleanup()
            if active_identity["identitySHA256"] != identity_record["identitySHA256"]:
                raise ValueError(f"{metadata_path}: active external identity differs")
    interpretation = metadata.get("sourceInterpretation")
    if not isinstance(interpretation, dict):
        raise ValueError(f"{metadata_path}: source interpretation is missing")
    radiative_photosphere = interpretation.get("radiativePhotosphere") is True
    temperature_is_teff = interpretation.get("temperatureIsTeff") is True
    if source_class == "bootstrap-athena-strat" and (radiative_photosphere or temperature_is_teff):
        raise ValueError(f"{metadata_path}: bootstrap cannot claim radiative T_eff")
    if radiative_photosphere != temperature_is_teff:
        raise ValueError(f"{metadata_path}: radiative photosphere and T_eff declarations disagree")
    if temperature_is_teff and not str(interpretation.get("temperatureUnits", "")).strip():
        raise ValueError(f"{metadata_path}: certified radiative T_eff requires explicit temperature units")
    if interpretation.get("activityIsTeff") is not False:
        raise ValueError(f"{metadata_path}: activity may never be reinterpreted as T_eff")
    if interpretation.get("globalMorphologyProvided") is not False:
        raise ValueError(f"{metadata_path}: local box cannot provide global morphology")
    activity_label = interpretation.get("activity")
    if source_class == "bootstrap-athena-strat" and activity_label != "positive Maxwell-stress axisymmetric moment diagnostic max(-Bx*By,0)":
        raise ValueError(f"{metadata_path}: Maxwell-stress statistical-diagnostic label is missing")
    if source_class == "external-shearing-box" and not isinstance(activity_label, str):
        raise ValueError(f"{metadata_path}: external activity provenance is missing")
    validate_atlas_payload_contract(atlas_path, metadata)
    return metadata


def collect_datasets(h5: "h5py.File") -> dict[str, "h5py.Dataset"]:
    datasets: dict[str, "h5py.Dataset"] = {}

    def visit(name: str, obj: object) -> None:
        if isinstance(obj, h5py.Dataset):
            datasets[name] = obj

    h5.visititems(visit)
    return datasets


def matches(datasets: dict[str, object], key: str) -> list[str]:
    return [name for name in datasets if name == key or name.endswith("/" + key)]


def resolve_key(
    datasets: dict[str, object], explicit: str, candidates: Iterable[str], label: str, required: bool
) -> str | None:
    if explicit:
        found = matches(datasets, explicit)
        if len(found) != 1:
            raise KeyError(f"{label} key {explicit!r} matched {found or 'nothing'}")
        return found[0]
    for candidate in candidates:
        found = matches(datasets, candidate)
        if found:
            return sorted(found, key=len)[0]
    if required:
        raise KeyError(f"could not find {label}; tried {', '.join(candidates)}")
    return None


def orient(field: np.ndarray, axis_order: str, ndim: int, label: str) -> np.ndarray:
    value = np.asarray(field, dtype=np.float64).squeeze()
    order = axis_order.lower().replace("-", "")
    if value.ndim != ndim:
        raise ValueError(f"{label} must be {ndim}D after squeeze; got {value.shape}")
    if ndim == 2 and len(order) == 3:
        order = order.replace("z", "")
    required = "xy" if ndim == 2 else "xyz"
    if len(order) != ndim or set(order) != set(required):
        raise ValueError(f"--axis-order must contain {required} exactly for {label}; got {axis_order!r}")
    return np.transpose(value, tuple(order.index(axis) for axis in required))


def validate_surface_coordinates(z: np.ndarray) -> None:
    if z.ndim != 1 or z.size == 0 or not np.all(np.isfinite(z)):
        raise ValueError("z coordinates must be a nonempty finite 1D array")
    delta = np.diff(z)
    if not (np.all(delta > 0.0) or np.all(delta < 0.0)):
        raise ValueError("z coordinates must be strictly monotonic without duplicates")


def surface_indices(
    z: np.ndarray, tau: np.ndarray | None, density: np.ndarray | None, opacity: float, tau_target: float
) -> tuple[np.ndarray, str]:
    validate_surface_coordinates(z)
    if not np.isfinite(opacity) or opacity <= 0.0 or not np.isfinite(tau_target) or tau_target <= 0.0:
        raise ValueError("opacity and tau target must be finite and positive")
    for name, field in (("optical depth", tau), ("density", density)):
        if field is not None and (
            field.ndim != 3 or field.shape[2] != z.size
            or not np.all(np.isfinite(field)) or np.any(field < 0.0)
        ):
            raise ValueError(f"{name} must be a finite nonnegative 3D field matching z")
    if tau is not None and density is not None and tau.shape != density.shape:
        raise ValueError("optical depth and density shapes differ")
    # Integrate from physical +z, independently of the file's storage order.
    # Return indices in the original order so every sampled field stays aligned.
    order = np.argsort(z)
    if tau is not None:
        indices = np.argmin(np.abs(tau[..., order] - tau_target), axis=2)
        return order[indices], "nearest supplied optical-depth surface"
    if density is not None:
        if z.size < 2:
            raise ValueError("density-based optical depth requires at least two z coordinates")
        dz = np.gradient(z[order])
        incremental = density[..., order] * dz[None, None, :] * opacity
        integrated = np.flip(np.cumsum(np.flip(incremental, axis=2), axis=2), axis=2)
        if not np.all(np.isfinite(integrated)):
            raise ValueError("integrated optical depth must be finite")
        indices = np.argmin(np.abs(integrated - tau_target), axis=2)
        return order[indices], "upper surface from integral opacity*density*dz"
    raise ValueError("surface selection requires optical depth or density")


def take_surface(field: np.ndarray, indices: np.ndarray) -> np.ndarray:
    return np.take_along_axis(field, indices[..., None], axis=2)[..., 0]


def periodic_gaussian(field: np.ndarray, sigma_x: float, sigma_y: float) -> np.ndarray:
    if sigma_x <= 0.0 and sigma_y <= 0.0:
        return field.copy()
    nx, ny = field.shape
    kx = np.fft.fftfreq(nx)[:, None]
    ky = np.fft.fftfreq(ny)[None, :]
    kernel = np.exp(-2.0 * np.pi**2 * ((sigma_x * kx) ** 2 + (sigma_y * ky) ** 2))
    return np.fft.ifft2(np.fft.fft2(field) * kernel).real


def one_point_statistics(field: np.ndarray) -> dict[str, float]:
    """Return measured one-point moments without assigning a global phase."""
    value = np.asarray(field, dtype=np.float64)
    if value.ndim != 2 or not np.all(np.isfinite(value)):
        raise ValueError("one-point statistics require a finite 2D surface")
    mean = float(np.mean(value))
    variance = float(np.var(value))
    std = float(np.sqrt(max(variance, 0.0)))
    return {
        "sampleCount": int(value.size),
        "mean": mean,
        "variance": variance,
        "standardDeviation": std,
        "coefficientOfVariation": std / max(abs(mean), 1.0e-30),
        "minimum": float(np.min(value)),
        "p05": float(np.quantile(value, 0.05)),
        "median": float(np.median(value)),
        "p95": float(np.quantile(value, 0.95)),
        "maximum": float(np.max(value)),
        "positiveFraction": float(np.mean(value > 0.0)),
    }


def bilinear_periodic(field: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    nx, ny = field.shape
    x = np.mod(u, 1.0) * nx
    y = np.mod(v, 1.0) * ny
    x0 = np.floor(x).astype(np.int64) % nx
    y0 = np.floor(y).astype(np.int64) % ny
    x1 = (x0 + 1) % nx
    y1 = (y0 + 1) % ny
    fx = x - np.floor(x)
    fy = y - np.floor(y)
    return (
        field[x0, y0] * (1.0 - fx) * (1.0 - fy)
        + field[x1, y0] * fx * (1.0 - fy)
        + field[x0, y1] * (1.0 - fx) * fy
        + field[x1, y1] * fx * fy
    )


def read_optional(datasets: dict[str, "h5py.Dataset"], key: str | None, order: str, shape: tuple[int, ...]) -> np.ndarray | None:
    if key is None:
        return None
    value = orient(np.asarray(datasets[key]), order, len(shape), key)
    if value.shape != shape:
        raise ValueError(f"{key} shape {value.shape} does not match activity shape {shape}")
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--activity-key", default="")
    parser.add_argument("--bx-key", "--br-key", dest="bx_key", default="")
    parser.add_argument("--by-key", "--bphi-key", dest="by_key", default="")
    parser.add_argument("--temperature-key", "--temp-key", dest="temperature_key", default="")
    parser.add_argument("--density-key", "--rho-key", dest="density_key", default="")
    parser.add_argument("--tau-key", default="")
    parser.add_argument("--vr-key", default="")
    parser.add_argument("--vphi-key", default="")
    parser.add_argument("--z-key", default="")
    parser.add_argument("--axis-order", default="xyz", help="array axes, e.g. xyz or zyx")
    parser.add_argument("--activity-transform", choices=["positive", "absolute"], default="positive")
    parser.add_argument("--opacity", type=float, default=1.0)
    parser.add_argument("--tau-target", type=float, default=1.0)
    parser.add_argument("--width", type=int, default=1024)
    parser.add_argument("--height", type=int, default=512)
    parser.add_argument("--r-min", type=float, default=1.0)
    parser.add_argument("--r-max", type=float, default=9.0)
    parser.add_argument("--r-warp", type=float, default=0.65)
    parser.add_argument("--r0", type=float, default=4.8)
    parser.add_argument("--r-in", type=float, default=1.0)
    parser.add_argument("--h-over-r", type=float, default=0.04)
    parser.add_argument("--h-power", type=float, default=0.125)
    parser.add_argument("--lx-h", type=float, default=4.0)
    parser.add_argument("--ly-h", type=float, default=8.0)
    parser.add_argument("--shear-q", type=float, default=1.5)
    parser.add_argument("--smooth-h", type=float, default=0.75)
    parser.add_argument("--temp-strength", type=float, default=1.0)
    parser.add_argument("--vr-scale", type=float, default=0.0)
    parser.add_argument("--vphi-scale", type=float, default=0.0)
    parser.add_argument(
        "--activity-normalization",
        type=float,
        default=0.0,
        help="positive stack-wide mean-stress normalization; zero uses this snapshot mean",
    )
    parser.add_argument(
        "--temperature-normalization",
        type=float,
        default=0.0,
        help="positive stack-wide T_eff normalization; zero uses this snapshot mean",
    )
    args = parser.parse_args()

    if h5py is None:
        raise SystemExit("h5py is required to read a shearing-box snapshot")
    if args.width <= 0 or args.height <= 0 or args.r_max <= args.r_min or args.r_warp <= 0.0:
        raise ValueError("invalid atlas dimensions or radial mapping")
    scales = (args.h_over_r, args.lx_h, args.ly_h, args.opacity, args.tau_target)
    if not all(np.isfinite(value) and value > 0.0 for value in scales):
        raise ValueError("physical scale, opacity, and tau target values must be finite and positive")

    input_path = Path(args.input).expanduser().resolve()
    output_path = Path(args.output).expanduser().resolve()
    source_snapshot_directory, source_snapshot, source_stamp, source_sha256 = (
        immutable_source_copy(input_path)
    )
    with h5py.File(source_snapshot, "r") as h5:
        snapshot_model = h5.attrs.get("snapshot_model")
        if isinstance(snapshot_model, bytes):
            snapshot_model = snapshot_model.decode("utf-8")
        source_class = (
            "bootstrap-athena-strat"
            if str(snapshot_model) == "athena-stratified-shearing-box-mri-v1"
            else "external-shearing-box"
        )
        scientific_identity: dict[str, Any] | None = None
        external_run_identity: dict[str, Any] | None = None
        if source_class == "external-shearing-box":
            scientific_identity = load_external_identity(
                input_path,
                h5,
                source_sha256=source_sha256,
            )
            external_run_identity = json.loads(
                scientific_identity["runIdentityCanonicalJSON"]
            )
            declared_axis_order = str(
                external_run_identity["geometry"]["axisOrder"]
            ).lower()
            if args.axis_order.lower().replace("-", "") != declared_axis_order:
                raise ValueError(
                    "--axis-order differs from the external MRI scientific identity"
                )

        datasets = collect_datasets(h5)
        if source_class == "external-shearing-box":
            if args.activity_key:
                raise ValueError(
                    "external MRI scientific identity forbids supplied activity/stress; "
                    "activity is derived only as max(-Bx*By,0)"
                )
            assert external_run_identity is not None
            declared_bx = str(external_run_identity["datasets"]["bx"]["path"])
            declared_by = str(external_run_identity["datasets"]["by"]["path"])
            if args.bx_key and args.bx_key.strip("/") != declared_bx:
                raise ValueError("--bx-key differs from the external MRI scientific identity")
            if args.by_key and args.by_key.strip("/") != declared_by:
                raise ValueError("--by-key differs from the external MRI scientific identity")
            activity_key = None
        else:
            declared_bx = ""
            declared_by = ""
            activity_key = resolve_key(
                datasets,
                args.activity_key,
                ("dissipation_tau1", "dissipation", "heating", "stress", "maxwell_stress"),
                "activity",
                False,
            )
        bx_key = None
        by_key = None
        if source_class == "external-shearing-box":
            assert external_run_identity is not None
            radiative_source = external_run_identity.get("radiativeSource")
            declared_temperature = (
                str(radiative_source["temperatureDataset"])
                if isinstance(radiative_source, dict)
                else ""
            )
            if args.temperature_key and args.temperature_key.strip("/") != declared_temperature:
                raise ValueError(
                    "--temperature-key differs from the external MRI scientific identity"
                )
            temperature_key = declared_temperature or None
        else:
            temperature_key = resolve_key(
                datasets,
                args.temperature_key,
                ("temperature_tau1", "temperature", "temp", "T"),
                "temperature",
                False,
            )
        density_key = resolve_key(datasets, args.density_key, ("density", "rho"), "density", False)
        tau_key = resolve_key(datasets, args.tau_key, ("optical_depth", "tau"), "optical depth", False)
        vr_key = resolve_key(datasets, args.vr_key, ("vx", "vr", "v_x"), "radial velocity", False)
        vphi_key = resolve_key(datasets, args.vphi_key, ("vy", "vphi", "v_y"), "azimuthal velocity", False)
        if activity_key is not None:
            raw_activity = np.asarray(datasets[activity_key])
            ndim = raw_activity.squeeze().ndim
            if ndim not in (2, 3):
                raise ValueError(f"activity must be a 2D surface or 3D box; got {raw_activity.shape}")
            activity = orient(raw_activity, args.axis_order, ndim, activity_key)
            activity_source = activity_key
        else:
            bx_key = resolve_key(
                datasets,
                declared_bx if source_class == "external-shearing-box" else args.bx_key,
                () if source_class == "external-shearing-box" else ("Bx", "bx", "B1", "Bcc1", "b1"),
                "radial magnetic field",
                True,
            )
            by_key = resolve_key(
                datasets,
                declared_by if source_class == "external-shearing-box" else args.by_key,
                () if source_class == "external-shearing-box" else ("By", "by", "B2", "Bcc2", "b2"),
                "azimuthal magnetic field",
                True,
            )
            raw_bx = np.asarray(datasets[bx_key])
            ndim = raw_bx.squeeze().ndim
            if ndim not in (2, 3):
                raise ValueError(f"magnetic fields must be a 2D surface or 3D box; got {raw_bx.shape}")
            bx = orient(raw_bx, args.axis_order, ndim, bx_key)
            by = orient(np.asarray(datasets[by_key]), args.axis_order, ndim, by_key)
            if bx.shape != by.shape:
                raise ValueError(f"magnetic field shapes differ: {bx.shape} versus {by.shape}")
            # MRI transports angular momentum through the Maxwell stress
            # -B_x B_y. Use its positive part as the dissipation/activity proxy;
            # this remains data-derived and avoids requiring a custom output
            # field from every shearing-box code.
            activity = np.maximum(-bx * by, 0.0)
            activity_source = f"derived:-{bx_key}*{by_key}"
        shape = activity.shape
        selection = "supplied 2D photosphere field"

        optional_order = args.axis_order
        temperature = read_optional(datasets, temperature_key, optional_order, shape)
        vr = read_optional(datasets, vr_key, optional_order, shape)
        vphi = read_optional(datasets, vphi_key, optional_order, shape)
        if ndim == 3:
            density = read_optional(datasets, density_key, optional_order, shape)
            tau = read_optional(datasets, tau_key, optional_order, shape)
            if args.z_key:
                z_key = resolve_key(datasets, args.z_key, (), "z coordinate", True)
            else:
                z_key = resolve_key(datasets, "", ("z", "x3v", "x2v"), "z coordinate", False)
            z = np.asarray(datasets[z_key], dtype=np.float64).squeeze() if z_key else np.linspace(-2.0, 2.0, shape[2])
            if z.ndim != 1 or z.size != shape[2]:
                raise ValueError(f"z coordinate must have {shape[2]} entries; got {z.shape}")
            validate_surface_coordinates(z)
            if tau is None and density is None:
                indices = np.full(shape[:2], int(np.argmin(np.abs(z - 1.0))), dtype=np.int64)
                selection = "z/H nearest +1 fallback (no tau or density supplied)"
            else:
                indices, selection = surface_indices(z, tau, density, args.opacity, args.tau_target)
            activity = take_surface(activity, indices)
            temperature = take_surface(temperature, indices) if temperature is not None else None
            vr = take_surface(vr, indices) if vr is not None else None
            vphi = take_surface(vphi, indices) if vphi is not None else None

        activity = np.abs(activity) if args.activity_transform == "absolute" else np.maximum(activity, 0.0)
        if not np.all(np.isfinite(activity)) or float(np.mean(activity)) <= 0.0:
            raise ValueError("activity surface must contain finite positive MHD dissipation/stress")
        measured_activity_statistics = one_point_statistics(activity)
        sigma_x = args.smooth_h / args.lx_h * activity.shape[0]
        sigma_y = args.smooth_h / args.ly_h * activity.shape[1]
        activity = periodic_gaussian(activity, sigma_x, sigma_y)
        filtered_activity_statistics = one_point_statistics(activity)

        provenance = {str(key): value.item() if isinstance(value, np.generic) else str(value) for key, value in h5.attrs.items()}
        if source_class == "external-shearing-box":
            assert external_run_identity is not None
            initial = external_run_identity["initialConditions"]
            simulation_initial_perturbation = {
                "type": str(initial["model"]),
                "amp": None,
                "ipert": None,
                "seedRule": str(initial["perturbationSeed"]),
                "deterministic": True,
            }
        else:
            raw_initial_perturbation = h5.attrs.get("simulation_initial_perturbation")
            if isinstance(raw_initial_perturbation, bytes):
                raw_initial_perturbation = raw_initial_perturbation.decode("utf-8")
            if raw_initial_perturbation is None:
                simulation_initial_perturbation = dict(UNKNOWN_INITIAL_PERTURBATION)
            else:
                try:
                    simulation_initial_perturbation = json.loads(str(raw_initial_perturbation))
                except (TypeError, ValueError, json.JSONDecodeError) as error:
                    raise ValueError("input HDF5 has invalid simulation_initial_perturbation JSON") from error
                if not isinstance(simulation_initial_perturbation, dict) or not isinstance(
                    simulation_initial_perturbation.get("type"), str
                ):
                    raise ValueError("input HDF5 initial-perturbation provenance must be an object with type")
        if source_class == "bootstrap-athena-strat":
            if simulation_initial_perturbation != SIMULATION_INITIAL_PERTURBATION:
                raise ValueError("bootstrap HDF5 has an unexpected Athena strat initial-perturbation contract")
            scientific_label = h5.attrs.get("scientific_label")
            if isinstance(scientific_label, bytes):
                scientific_label = scientific_label.decode("utf-8")
            if str(scientific_label) != BOOTSTRAP_SCIENTIFIC_LABEL:
                raise ValueError("bootstrap HDF5 lacks the fail-closed scientific label")
            scientific_label = BOOTSTRAP_SCIENTIFIC_LABEL
        else:
            scientific_label = EXTERNAL_SCIENTIFIC_LABEL

        # Merely finding a dataset named "temperature" does not make it an
        # effective temperature.  External certification comes only from the
        # source-bound identity and matching HDF5 declarations.
        radiative_photosphere = (
            source_class == "external-shearing-box"
            and external_run_identity is not None
            and isinstance(external_run_identity.get("radiativeSource"), dict)
        )
        temperature_units = (
            str(external_run_identity["radiativeSource"]["temperatureUnits"])
            if radiative_photosphere and external_run_identity is not None
            else ""
        )
        temperature_is_teff = radiative_photosphere and temperature is not None
        if radiative_photosphere and temperature is None:
            raise ValueError("radiative T_eff identity requires its declared temperature dataset")

        temperature_statistics: dict[str, Any]
        if temperature is not None:
            if not np.all(np.isfinite(temperature)) or float(np.min(temperature)) <= 0.0:
                raise ValueError("temperature surface must be finite and strictly positive")
            temperature_statistics = one_point_statistics(temperature)
        else:
            temperature_statistics = {"available": False}

        activity_mean = float(measured_activity_statistics["mean"])
        activity_normalization = (
            args.activity_normalization if args.activity_normalization > 0.0 else activity_mean
        )
        if not np.isfinite(activity_normalization) or activity_normalization <= 0.0:
            raise ValueError("activity normalization must be finite and positive")
        activity_level = float(np.clip(activity_mean / activity_normalization, 0.0, 1.0))
        atlas_shape = (args.height, args.width)
        activity_channel = np.full(atlas_shape, activity_level, dtype=np.float64)

        temp_level = 1.0
        temperature_normalization: float | None = None
        if temperature_is_teff:
            temperature_mean = float(temperature_statistics["mean"])
            temperature_normalization = (
                args.temperature_normalization
                if args.temperature_normalization > 0.0
                else temperature_mean
            )
            if not np.isfinite(temperature_normalization) or temperature_normalization <= 0.0:
                raise ValueError("T_eff normalization must be finite and positive")
            temp_level = float(np.clip(temperature_mean / temperature_normalization, 0.65, 1.80))
        temp_channel = np.full(atlas_shape, temp_level, dtype=np.float64)
        # A local shearing box has no global radial/azimuthal velocity phase.
        # Supplying velocity datasets therefore records provenance only; it can
        # never paint a global flow perturbation through this contract.
        vr_channel = np.zeros(atlas_shape, dtype=np.float64)
        vphi_channel = np.ones(atlas_shape, dtype=np.float64)
        activity_label = (
            "positive Maxwell-stress axisymmetric moment diagnostic max(-Bx*By,0)"
            if activity_key is None
            else f"supplied data-backed activity field {activity_source}"
        )
        if source_class == "bootstrap-athena-strat":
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
                "temperatureUnits": "not applicable",
                "globalMorphologyProvided": False,
            }
        else:
            assert external_run_identity is not None
            equations = external_run_identity["equations"]
            radiative_source = external_run_identity.get("radiativeSource")
            source_interpretation = {
                "equationOfState": equations["equationOfState"],
                "radiationEnabled": equations["radiationEnabled"],
                "energyEquationEnabled": equations["energyEquationEnabled"],
                "opacity": (
                    radiative_source["opacityModel"]
                    if isinstance(radiative_source, dict)
                    else "unknown/unreported"
                ),
                "tauSurface": (
                    radiative_source["photosphereDefinition"]
                    if isinstance(radiative_source, dict)
                    else "not applicable/non-radiative"
                ),
                "radiativePhotosphere": radiative_photosphere,
                "activity": activity_label,
                "activityIsDissipation": False,
                "activityIsTeff": False,
                "temperatureIsTeff": temperature_is_teff,
                "temperatureUnits": temperature_units if temperature_is_teff else "unverified/not used",
                "globalMorphologyProvided": False,
            }

    # Do not publish a content-addressed atlas assembled from a source that was
    # replaced or edited while h5py/numpy were reading it.
    verify_source_unchanged(
        input_path,
        expected_stamp=source_stamp,
        expected_sha256=source_sha256,
    )
    source_snapshot_directory.cleanup()
    if scientific_identity is not None:
        binding = scientific_identity.get("sourceBinding", {})
        if binding.get("mode") == "sha256-bound-sidecar":
            sidecar_path = Path(str(binding.get("sidecarPath", "")))
            if (
                not sidecar_path.is_file()
                or sha256_path(sidecar_path) != binding.get("sidecarSHA256")
            ):
                raise ValueError(
                    "MRI scientific-identity sidecar changed during atlas construction"
                )

    atlas = np.stack((temp_channel, activity_channel, vr_channel, vphi_channel), axis=-1).astype("<f4")
    atlas_payload = atlas.tobytes(order="C")
    atlas_sha256 = sha256_bytes(atlas_payload)
    builder_config = {
        key: value
        for key, value in vars(args).items()
        if key not in {"input", "output"}
    }
    builder_config["resolvedSourceDatasets"] = {
        "activity": activity_source,
        "bx": bx_key,
        "by": by_key,
        "temperature": temperature_key,
        "density": density_key,
        "tau": tau_key,
        "vr": vr_key,
        "vphi": vphi_key,
    }
    if scientific_identity is not None:
        builder_config["scientificIdentitySHA256"] = scientific_identity["identitySHA256"]
        builder_config["runIdentitySHA256"] = scientific_identity["runIdentitySHA256"]
    metadata = {
        "schemaVersion": ATLAS_SCHEMA_VERSION,
        "width": args.width,
        "height": args.height,
        "format": ATLAS_FORMAT,
        "channels": ATLAS_CHANNELS,
        "model": ATLAS_MODEL,
        "sourceClass": source_class,
        "scientificPromotion": False,
        "scientificLabel": scientific_label,
        "source": str(input_path),
        "sourceSHA256": source_sha256,
        **(
            {"scientificIdentity": scientific_identity}
            if scientific_identity is not None
            else {}
        ),
        "atlasSHA256": atlas_sha256,
        "arbitraryNoiseInjected": False,
        "simulationInitialPerturbation": simulation_initial_perturbation,
        "sourceInterpretation": source_interpretation,
        "activityStatistics": {
            "measuredSurface": measured_activity_statistics,
            "filteredSurface": filtered_activity_statistics,
            "normalization": {
                "policy": (
                    "explicit-stack-wide-mean-stress"
                    if args.activity_normalization > 0.0
                    else "single-snapshot-mean"
                ),
                "value": activity_normalization,
                "normalizedMean": activity_level,
            },
            "atlasSpatialVariance": 0.0,
        },
        "temperatureStatistics": {
            **temperature_statistics,
            "certifiedRadiativeTeff": temperature_is_teff,
            "normalization": temperature_normalization,
            "atlasTemperatureMultiplier": temp_level,
            "bootstrapTemperatureExactlyUnity": source_class == "bootstrap-athena-strat",
        },
        "sourceDatasets": {"activity": activity_source, "bx": bx_key, "by": by_key, "temperature": temperature_key, "density": density_key, "tau": tau_key, "vr": vr_key, "vphi": vphi_key},
        "surfaceSelection": selection,
        "rNormMin": args.r_min,
        "rNormMax": args.r_max,
        "rNormWarp": args.r_warp,
        "mapping": {
            "contract": ATLAS_MAPPING_CONTRACT,
            "globalAzimuthalMorphologyApplied": False,
            "globalFourierPhaseSurrogateApplied": False,
            "globalShearWindingApplied": False,
            "globalPhaseIsMeasured": False,
            "activitySpatialMapping": "constant over radius and azimuth; measured one-point mean only",
            "temperatureSpatialMapping": (
                "axisymmetric constant T_eff mean ratio"
                if temperature_is_teff
                else "exact unity; analytic NT temperature unchanged"
            ),
            "velocitySpatialMapping": "neutral; local velocity phases are not global observables",
            "correlationExtentPolicy": "none; no local-box spatial phase is mapped to the global disk",
            "sourceSHA256Prefix": source_sha256[:16],
            "smoothH": args.smooth_h,
        },
        "builder": {
            "name": Path(__file__).name,
            "scriptSHA256": sha256_path(Path(__file__).resolve()),
            "identityValidatorSHA256": sha256_path(IDENTITY_VALIDATOR_PATH),
            "config": builder_config,
        },
        "provenance": provenance,
        "limitations": [
            "local box, not a global MHD disk",
            "no global morphology, radial coupling, or distant phase is inferred",
            "single snapshot supplies only local one-point statistics",
            "isothermal bootstrap with radiation and energy equation disabled",
            "opacity=1 code-unit tau~1 is not a calibrated radiative photosphere",
            "positive Maxwell stress is an axisymmetric diagnostic, not dissipation or T_eff",
        ],
    }
    atomic_write_atlas_artifact(output_path, atlas_payload, metadata)
    validate_atlas_artifact(output_path, expected_source_path=input_path)
    print(f"saved shearing-box atlas: {output_path} ({args.width}x{args.height})")
    print(f"saved metadata: {output_path}.json")


if __name__ == "__main__":
    main()
