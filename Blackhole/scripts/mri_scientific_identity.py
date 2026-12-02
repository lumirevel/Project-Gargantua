#!/usr/bin/env python3
"""Fail-closed identity contract for external MRI shearing-box snapshots.

An external HDF5 file is not a scientific shearing-box source merely because
it contains a dataset named ``stress`` or ``temperature``.  Admission requires
one explicit identity document, either embedded in the HDF5 attribute
``mri_scientific_identity_v1`` or stored in the adjacent
``<source>.mri-identity.json`` sidecar.  The sidecar form is bound to the exact
source bytes by SHA-256.

The immutable run identity owns code/equation/geometry/grid/dataset semantics.
The frame identity owns only snapshot-local time.  A canonical SHA-256 of the
run identity is therefore stable across a legitimate temporal stack, while
each source file and complete identity document retain their own hashes.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any


IDENTITY_CONTRACT = "blackhole-mri-scientific-identity-v1"
IDENTITY_ATTRIBUTE = "mri_scientific_identity_v1"
IDENTITY_SIDECAR_CONTRACT = "blackhole-mri-scientific-identity-sidecar-v1"
IDENTITY_SIDECAR_SUFFIX = ".mri-identity.json"


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _scalar(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="strict")
    if hasattr(value, "item"):
        try:
            return value.item()
        except ValueError:
            pass
    return value


def _nonempty(value: Any, label: str) -> str:
    value = _scalar(value)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"MRI scientific identity requires non-empty {label}")
    return value.strip()


def _sha256(value: Any, label: str) -> str:
    value = _nonempty(value, label).lower()
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"MRI scientific identity requires lowercase SHA-256 {label}")
    return value


def _finite(value: Any, label: str) -> float:
    value = _scalar(value)
    if isinstance(value, bool):
        raise ValueError(f"MRI scientific identity requires finite numeric {label}")
    try:
        result = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"MRI scientific identity requires finite numeric {label}") from error
    if not math.isfinite(result):
        raise ValueError(f"MRI scientific identity requires finite numeric {label}")
    return result


def _strict_bool(value: Any, label: str) -> bool:
    value = _scalar(value)
    if not isinstance(value, bool):
        raise ValueError(f"MRI scientific identity requires boolean {label}")
    return value


def _dataset_path(value: Any, label: str) -> str:
    path = _nonempty(value, label).strip("/")
    if not path or any(part in {"", ".", ".."} for part in path.split("/")):
        raise ValueError(f"MRI scientific identity has invalid HDF5 dataset path {label}")
    return path


def _validate_component(
    value: Any,
    *,
    label: str,
    expected_component: str,
    expected_sign_convention: str,
) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"MRI scientific identity requires object datasets.{label}")
    normalized = dict(value)
    normalized["path"] = _dataset_path(value.get("path"), f"datasets.{label}.path")
    component = _nonempty(value.get("component"), f"datasets.{label}.component")
    if component != expected_component:
        raise ValueError(
            f"MRI scientific identity datasets.{label}.component must be "
            f"{expected_component!r}"
        )
    normalized["component"] = component
    basis = _nonempty(value.get("basis"), f"datasets.{label}.basis")
    if basis != "local-cartesian-corotating":
        raise ValueError(
            f"MRI scientific identity datasets.{label}.basis must be "
            "'local-cartesian-corotating'"
        )
    normalized["basis"] = basis
    normalized["units"] = _nonempty(value.get("units"), f"datasets.{label}.units")
    sign_convention = _nonempty(
        value.get("signConvention"),
        f"datasets.{label}.signConvention",
    )
    if sign_convention != expected_sign_convention:
        raise ValueError(
            f"MRI scientific identity datasets.{label}.signConvention must be "
            f"{expected_sign_convention!r}"
        )
    normalized["signConvention"] = sign_convention
    return normalized


def validate_run_identity(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("MRI scientific identity requires object runIdentity")
    run = dict(value)
    run["runID"] = _nonempty(value.get("runID"), "runIdentity.runID")
    run["seriesID"] = _nonempty(value.get("seriesID"), "runIdentity.seriesID")
    run["configurationSHA256"] = _sha256(
        value.get("configurationSHA256"),
        "runIdentity.configurationSHA256",
    )
    run["unitSystem"] = _nonempty(value.get("unitSystem"), "runIdentity.unitSystem")

    code = value.get("code")
    if not isinstance(code, dict):
        raise ValueError("MRI scientific identity requires object runIdentity.code")
    run["code"] = {
        **code,
        "name": _nonempty(code.get("name"), "runIdentity.code.name"),
        "version": _nonempty(code.get("version"), "runIdentity.code.version"),
        "commit": _nonempty(code.get("commit"), "runIdentity.code.commit"),
    }

    equations = value.get("equations")
    if not isinstance(equations, dict):
        raise ValueError("MRI scientific identity requires object runIdentity.equations")
    mhd_model = _nonempty(equations.get("mhdModel"), "runIdentity.equations.mhdModel")
    if mhd_model not in {"ideal-mhd", "resistive-mhd"}:
        raise ValueError("MRI scientific identity mhdModel must be ideal-mhd or resistive-mhd")
    run["equations"] = {
        **equations,
        "mhdModel": mhd_model,
        "equationOfState": _nonempty(
            equations.get("equationOfState"),
            "runIdentity.equations.equationOfState",
        ),
        "energyEquationEnabled": _strict_bool(
            equations.get("energyEquationEnabled"),
            "runIdentity.equations.energyEquationEnabled",
        ),
        "radiationEnabled": _strict_bool(
            equations.get("radiationEnabled"),
            "runIdentity.equations.radiationEnabled",
        ),
    }

    geometry = value.get("geometry")
    if not isinstance(geometry, dict):
        raise ValueError("MRI scientific identity requires object runIdentity.geometry")
    frame = _nonempty(geometry.get("frame"), "runIdentity.geometry.frame")
    if frame != "local-cartesian-corotating":
        raise ValueError(
            "MRI scientific identity geometry.frame must be "
            "'local-cartesian-corotating'"
        )
    axis_order = _nonempty(geometry.get("axisOrder"), "runIdentity.geometry.axisOrder").lower()
    if len(axis_order) != 3 or set(axis_order) != set("xyz"):
        raise ValueError("MRI scientific identity geometry.axisOrder must permute xyz exactly")
    shear_q = _finite(geometry.get("shearParameterQ"), "runIdentity.geometry.shearParameterQ")
    orbital_frequency = _finite(
        geometry.get("orbitalFrequency"),
        "runIdentity.geometry.orbitalFrequency",
    )
    if shear_q <= 0.0 or orbital_frequency <= 0.0:
        raise ValueError("MRI scientific identity requires positive q and orbital frequency")
    boundaries = geometry.get("boundaryConditions")
    if not isinstance(boundaries, dict):
        raise ValueError(
            "MRI scientific identity requires object runIdentity.geometry.boundaryConditions"
        )
    normalized_boundaries = {
        "x": _nonempty(boundaries.get("x"), "runIdentity.geometry.boundaryConditions.x"),
        "y": _nonempty(boundaries.get("y"), "runIdentity.geometry.boundaryConditions.y"),
        "z": _nonempty(boundaries.get("z"), "runIdentity.geometry.boundaryConditions.z"),
    }
    if normalized_boundaries["x"] != "shearing-periodic":
        raise ValueError("MRI scientific identity requires shearing-periodic x boundary")
    if normalized_boundaries["y"] != "periodic":
        raise ValueError("MRI scientific identity requires periodic y boundary")
    grid_shape = geometry.get("gridShape")
    if (
        not isinstance(grid_shape, list)
        or len(grid_shape) != 3
        or any(
            not isinstance(entry, int) or isinstance(entry, bool) or entry <= 0
            for entry in grid_shape
        )
    ):
        raise ValueError("MRI scientific identity geometry.gridShape must be three positive integers")
    extents = geometry.get("domainExtents")
    if not isinstance(extents, dict):
        raise ValueError(
            "MRI scientific identity requires object runIdentity.geometry.domainExtents"
        )
    normalized_extents: dict[str, list[float]] = {}
    for axis in "xyz":
        limits = extents.get(axis)
        if not isinstance(limits, list) or len(limits) != 2:
            raise ValueError(
                f"MRI scientific identity domainExtents.{axis} must be [minimum,maximum]"
            )
        lower = _finite(limits[0], f"runIdentity.geometry.domainExtents.{axis}[0]")
        upper = _finite(limits[1], f"runIdentity.geometry.domainExtents.{axis}[1]")
        if not upper > lower:
            raise ValueError(
                f"MRI scientific identity domainExtents.{axis} must be strictly increasing"
            )
        normalized_extents[axis] = [lower, upper]
    run["geometry"] = {
        **geometry,
        "frame": frame,
        "axisOrder": axis_order,
        "shearParameterQ": shear_q,
        "orbitalFrequency": orbital_frequency,
        "orbitalFrequencyUnits": _nonempty(
            geometry.get("orbitalFrequencyUnits"),
            "runIdentity.geometry.orbitalFrequencyUnits",
        ),
        "boundaryConditions": normalized_boundaries,
        "gridShape": list(grid_shape),
        "domainExtents": normalized_extents,
    }

    initial = value.get("initialConditions")
    if not isinstance(initial, dict):
        raise ValueError(
            "MRI scientific identity requires object runIdentity.initialConditions"
        )
    seed = _scalar(initial.get("perturbationSeed"))
    if isinstance(seed, bool) or not isinstance(seed, (str, int)) or str(seed).strip() == "":
        raise ValueError(
            "MRI scientific identity requires explicit runIdentity.initialConditions."
            "perturbationSeed"
        )
    run["initialConditions"] = {
        **initial,
        "model": _nonempty(initial.get("model"), "runIdentity.initialConditions.model"),
        "perturbationSeed": seed,
    }

    datasets = value.get("datasets")
    if not isinstance(datasets, dict):
        raise ValueError("MRI scientific identity requires object runIdentity.datasets")
    normalized_datasets = dict(datasets)
    normalized_datasets["bx"] = _validate_component(
        datasets.get("bx"),
        label="bx",
        expected_component="radial/x",
        expected_sign_convention="right-handed +x",
    )
    normalized_datasets["by"] = _validate_component(
        datasets.get("by"),
        label="by",
        expected_component="azimuthal/y",
        expected_sign_convention="right-handed +y",
    )
    if normalized_datasets["bx"]["path"] == normalized_datasets["by"]["path"]:
        raise ValueError("MRI scientific identity Bx and By dataset paths must differ")
    if normalized_datasets["bx"]["units"] != normalized_datasets["by"]["units"]:
        raise ValueError("MRI scientific identity Bx and By units must match exactly")
    run["datasets"] = normalized_datasets

    radiative = value.get("radiativeSource")
    if radiative is not None:
        if not isinstance(radiative, dict):
            raise ValueError("MRI scientific identity runIdentity.radiativeSource must be an object")
        meaning = _nonempty(
            radiative.get("meaning"),
            "runIdentity.radiativeSource.meaning",
        )
        if meaning != "effective-temperature-at-declared-photosphere":
            raise ValueError(
                "MRI scientific identity radiativeSource.meaning must explicitly declare "
                "effective temperature at a photosphere"
            )
        run["radiativeSource"] = {
            **radiative,
            "temperatureDataset": _dataset_path(
                radiative.get("temperatureDataset"),
                "runIdentity.radiativeSource.temperatureDataset",
            ),
            "temperatureUnits": _nonempty(
                radiative.get("temperatureUnits"),
                "runIdentity.radiativeSource.temperatureUnits",
            ),
            "meaning": meaning,
            "photosphereDefinition": _nonempty(
                radiative.get("photosphereDefinition"),
                "runIdentity.radiativeSource.photosphereDefinition",
            ),
            "opacityModel": _nonempty(
                radiative.get("opacityModel"),
                "runIdentity.radiativeSource.opacityModel",
            ),
            "thermodynamicClosure": _nonempty(
                radiative.get("thermodynamicClosure"),
                "runIdentity.radiativeSource.thermodynamicClosure",
            ),
        }
    return run


def validate_identity_document(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("MRI scientific identity document must be a JSON object")
    if value.get("contract") != IDENTITY_CONTRACT:
        raise ValueError(f"MRI scientific identity contract must be {IDENTITY_CONTRACT}")
    normalized = dict(value)
    run = validate_run_identity(value.get("runIdentity"))
    expected_run_hash = canonical_sha256(run)
    declared_run_hash = _sha256(value.get("runIdentitySHA256"), "runIdentitySHA256")
    if declared_run_hash != expected_run_hash:
        raise ValueError("MRI scientific identity runIdentitySHA256 is not canonical")
    frame = value.get("frameIdentity")
    if not isinstance(frame, dict):
        raise ValueError("MRI scientific identity requires object frameIdentity")
    normalized_frame = {
        **frame,
        "snapshotID": _nonempty(frame.get("snapshotID"), "frameIdentity.snapshotID"),
        "orbitsEvolved": _finite(
            frame.get("orbitsEvolved"),
            "frameIdentity.orbitsEvolved",
        ),
        "simulationTime": _finite(
            frame.get("simulationTime"),
            "frameIdentity.simulationTime",
        ),
        "timeUnits": _nonempty(frame.get("timeUnits"), "frameIdentity.timeUnits"),
    }
    normalized["runIdentity"] = run
    normalized["runIdentitySHA256"] = expected_run_hash
    normalized["frameIdentity"] = normalized_frame
    return normalized


def _parse_json_text(value: Any, label: str) -> dict[str, Any]:
    value = _scalar(value)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must contain a non-empty JSON object")
    try:
        decoded = json.loads(value)
    except (TypeError, ValueError, json.JSONDecodeError) as error:
        raise ValueError(f"{label} contains invalid JSON") from error
    if not isinstance(decoded, dict):
        raise ValueError(f"{label} must decode to a JSON object")
    return decoded


def _strict_hdf5_true(value: Any) -> bool:
    value = _scalar(value)
    return isinstance(value, bool) and value


def _validate_hdf5_semantics(identity: dict[str, Any], h5: Any) -> None:
    frame = identity["frameIdentity"]
    try:
        hdf5_orbit = _finite(h5.attrs["orbits_evolved"], "HDF5 orbits_evolved")
    except KeyError as error:
        raise ValueError("external MRI HDF5 requires finite orbits_evolved attribute") from error
    if abs(hdf5_orbit - float(frame["orbitsEvolved"])) > 1.0e-12:
        raise ValueError("MRI identity frame orbit differs from HDF5 orbits_evolved")

    run = identity["runIdentity"]
    geometry = run["geometry"]
    if str(geometry["axisOrder"]) != str(_scalar(h5.attrs.get("axis_order", geometry["axisOrder"]))):
        raise ValueError("MRI identity axisOrder differs from HDF5 axis_order")
    datasets = run["datasets"]
    bx_path = str(datasets["bx"]["path"])
    by_path = str(datasets["by"]["path"])
    if bx_path not in h5 or by_path not in h5:
        raise ValueError("MRI identity-declared Bx/By dataset is missing")
    bx = h5[bx_path]
    by = h5[by_path]
    raw_shape = tuple(int(value) for value in bx.shape)
    if raw_shape != tuple(int(value) for value in by.shape) or len(raw_shape) not in {2, 3}:
        raise ValueError("MRI identity-declared Bx/By must have one identical 2D or 3D shape")
    grid_shape = [int(value) for value in geometry["gridShape"]]
    axis_order = str(geometry["axisOrder"])
    if len(raw_shape) == 3:
        expected_shape = tuple(grid_shape["xyz".index(axis)] for axis in axis_order)
    else:
        singleton_axes = [
            axis for axis, extent in zip("xyz", grid_shape) if extent == 1
        ]
        if len(singleton_axes) != 1:
            raise ValueError(
                "2D MRI Bx/By requires exactly one explicitly singleton grid axis"
            )
        reduced_order = axis_order.replace(singleton_axes[0], "")
        expected_shape = tuple(
            grid_shape["xyz".index(axis)] for axis in reduced_order
        )
    if raw_shape != expected_shape:
        raise ValueError(
            "MRI identity geometry.gridShape/axisOrder differs from Bx/By payload shape"
        )

    radiative_declared = _strict_hdf5_true(h5.attrs.get("radiative_photosphere", False))
    teff_declared = _strict_hdf5_true(h5.attrs.get("temperature_is_teff", False))
    if radiative_declared != teff_declared:
        raise ValueError("external MRI HDF5 radiative_photosphere/temperature_is_teff disagree")
    radiative = run.get("radiativeSource")
    if radiative_declared:
        if not isinstance(radiative, dict):
            raise ValueError("radiative external MRI HDF5 requires identity radiativeSource")
        temperature_path = str(radiative["temperatureDataset"])
        if temperature_path not in h5:
            raise ValueError("MRI identity-declared radiative T_eff dataset is missing")
        units = _nonempty(h5.attrs.get("temperature_units"), "HDF5 temperature_units")
        if units != radiative["temperatureUnits"]:
            raise ValueError("MRI identity T_eff units differ from HDF5 temperature_units")
    elif radiative is not None:
        raise ValueError(
            "MRI identity radiativeSource is present but HDF5 does not certify a radiative T_eff"
        )


def load_external_identity(
    source_path: Path,
    h5: Any,
    *,
    source_sha256: str | None = None,
) -> dict[str, Any]:
    source_path = source_path.expanduser().resolve()
    source_sha256 = source_sha256 or sha256_path(source_path)
    source_sha256 = _sha256(source_sha256, "sourceSHA256")
    attribute_present = IDENTITY_ATTRIBUTE in h5.attrs
    sidecar_path = Path(str(source_path) + IDENTITY_SIDECAR_SUFFIX)
    sidecar_present = sidecar_path.is_file()
    if attribute_present == sidecar_present:
        raise ValueError(
            "external MRI source requires exactly one identity: embedded "
            f"{IDENTITY_ATTRIBUTE} or adjacent {sidecar_path.name}"
        )

    if attribute_present:
        identity = _parse_json_text(
            h5.attrs[IDENTITY_ATTRIBUTE],
            f"HDF5 attribute {IDENTITY_ATTRIBUTE}",
        )
        binding: dict[str, Any] = {
            "mode": "embedded-hdf5-attribute",
            "sourceSHA256": source_sha256,
        }
    else:
        if sidecar_path.is_symlink():
            raise ValueError("MRI identity sidecar must be a regular non-symlink file")
        sidecar_data = sidecar_path.read_bytes()
        try:
            wrapper = json.loads(sidecar_data)
        except (TypeError, ValueError, json.JSONDecodeError) as error:
            raise ValueError(f"{sidecar_path}: invalid JSON") from error
        if not isinstance(wrapper, dict):
            raise ValueError(f"{sidecar_path}: sidecar must be a JSON object")
        if wrapper.get("contract") != IDENTITY_SIDECAR_CONTRACT:
            raise ValueError(f"{sidecar_path}: wrong MRI identity sidecar contract")
        if _sha256(wrapper.get("sourceSHA256"), "sidecar sourceSHA256") != source_sha256:
            raise ValueError(f"{sidecar_path}: sourceSHA256 binding failed")
        identity = wrapper.get("identity")
        if not isinstance(identity, dict):
            raise ValueError(f"{sidecar_path}: identity object is missing")
        binding = {
            "mode": "sha256-bound-sidecar",
            "sourceSHA256": source_sha256,
            "sidecarPath": str(sidecar_path),
            "sidecarSHA256": hashlib.sha256(sidecar_data).hexdigest(),
        }

    normalized = validate_identity_document(identity)
    _validate_hdf5_semantics(normalized, h5)
    identity_canonical = canonical_json(normalized)
    run_canonical = canonical_json(normalized["runIdentity"])
    return {
        "contract": IDENTITY_CONTRACT,
        "identitySHA256": hashlib.sha256(identity_canonical.encode("utf-8")).hexdigest(),
        "identityCanonicalJSON": identity_canonical,
        "runIdentitySHA256": normalized["runIdentitySHA256"],
        "runIdentityCanonicalJSON": run_canonical,
        "runID": normalized["runIdentity"]["runID"],
        "seriesID": normalized["runIdentity"]["seriesID"],
        "snapshotID": normalized["frameIdentity"]["snapshotID"],
        "orbitsEvolved": normalized["frameIdentity"]["orbitsEvolved"],
        "simulationTime": normalized["frameIdentity"]["simulationTime"],
        "timeUnits": normalized["frameIdentity"]["timeUnits"],
        "sourceBinding": binding,
    }


def validate_identity_record(
    value: Any,
    *,
    expected_source_sha256: str,
) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("external MRI atlas requires scientificIdentity record")
    if value.get("contract") != IDENTITY_CONTRACT:
        raise ValueError("external MRI atlas has wrong scientificIdentity contract")
    canonical_text = _nonempty(
        value.get("identityCanonicalJSON"),
        "scientificIdentity.identityCanonicalJSON",
    )
    try:
        identity = validate_identity_document(json.loads(canonical_text))
    except (TypeError, ValueError, json.JSONDecodeError) as error:
        raise ValueError("external MRI atlas has invalid canonical identity JSON") from error
    if canonical_json(identity) != canonical_text:
        raise ValueError("external MRI atlas identityCanonicalJSON is not canonical")
    identity_hash = hashlib.sha256(canonical_text.encode("utf-8")).hexdigest()
    if _sha256(value.get("identitySHA256"), "scientificIdentity.identitySHA256") != identity_hash:
        raise ValueError("external MRI atlas identity SHA-256 binding failed")
    run_text = _nonempty(
        value.get("runIdentityCanonicalJSON"),
        "scientificIdentity.runIdentityCanonicalJSON",
    )
    if run_text != canonical_json(identity["runIdentity"]):
        raise ValueError("external MRI atlas runIdentityCanonicalJSON differs from identity")
    run_hash = hashlib.sha256(run_text.encode("utf-8")).hexdigest()
    if _sha256(value.get("runIdentitySHA256"), "scientificIdentity.runIdentitySHA256") != run_hash:
        raise ValueError("external MRI atlas run identity SHA-256 binding failed")
    summaries = {
        "runID": identity["runIdentity"]["runID"],
        "seriesID": identity["runIdentity"]["seriesID"],
        "snapshotID": identity["frameIdentity"]["snapshotID"],
        "orbitsEvolved": identity["frameIdentity"]["orbitsEvolved"],
        "simulationTime": identity["frameIdentity"]["simulationTime"],
        "timeUnits": identity["frameIdentity"]["timeUnits"],
    }
    for key, expected in summaries.items():
        actual = value.get(key)
        if isinstance(expected, float):
            if isinstance(actual, bool) or not isinstance(actual, (int, float)):
                raise ValueError(f"external MRI atlas identity summary {key} is missing")
            if abs(float(actual) - expected) > 1.0e-12:
                raise ValueError(f"external MRI atlas identity summary {key} differs")
        elif actual != expected:
            raise ValueError(f"external MRI atlas identity summary {key} differs")
    binding = value.get("sourceBinding")
    if not isinstance(binding, dict):
        raise ValueError("external MRI atlas identity source binding is missing")
    if binding.get("mode") not in {"embedded-hdf5-attribute", "sha256-bound-sidecar"}:
        raise ValueError("external MRI atlas identity binding mode is invalid")
    expected_source_sha256 = _sha256(expected_source_sha256, "expected source SHA-256")
    if _sha256(binding.get("sourceSHA256"), "identity sourceSHA256") != expected_source_sha256:
        raise ValueError("external MRI atlas identity/source SHA-256 binding differs")
    if binding.get("mode") == "sha256-bound-sidecar":
        sidecar_path = Path(
            _nonempty(binding.get("sidecarPath"), "identity sidecarPath")
        ).expanduser()
        sidecar_hash = _sha256(binding.get("sidecarSHA256"), "identity sidecarSHA256")
        if not sidecar_path.is_absolute() or sidecar_path.is_symlink() or not sidecar_path.is_file():
            raise ValueError("external MRI atlas identity sidecar is unavailable or unsafe")
        if sha256_path(sidecar_path) != sidecar_hash:
            raise ValueError("external MRI atlas identity sidecar SHA-256 binding failed")
    return value


def make_identity_document(
    *,
    run_identity: dict[str, Any],
    snapshot_id: str,
    orbits_evolved: float,
    simulation_time: float,
    time_units: str,
) -> dict[str, Any]:
    """Convenience constructor for importers and deterministic test fixtures.

    This function canonicalizes and hashes caller-supplied facts.  It does not
    discover, guess, or certify any missing physical metadata.
    """
    normalized_run = validate_run_identity(run_identity)
    return validate_identity_document(
        {
            "contract": IDENTITY_CONTRACT,
            "runIdentity": normalized_run,
            "runIdentitySHA256": canonical_sha256(normalized_run),
            "frameIdentity": {
                "snapshotID": snapshot_id,
                "orbitsEvolved": orbits_evolved,
                "simulationTime": simulation_time,
                "timeUnits": time_units,
            },
        }
    )
