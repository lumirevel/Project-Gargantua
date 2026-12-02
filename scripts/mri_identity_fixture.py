"""Synthetic MRI scientific-identity helpers for contract validators only.

Nothing produced here is simulation evidence. The helpers make fixture
provenance explicit so tests exercise the same fail-closed external-HDF5
admission contract as production without pretending synthetic arrays are MRI.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
MRI_SCRIPTS = ROOT / "Blackhole/scripts"
sys.path.insert(0, str(MRI_SCRIPTS))

from mri_scientific_identity import canonical_json, make_identity_document  # noqa: E402


FIXTURE_INITIAL_MODEL = "synthetic-contract-fixture-not-scientific"


def _configuration_sha256(value: dict[str, Any]) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def attach_external_mri_identity(
    h5: Any,
    *,
    run_id: str,
    series_id: str,
    snapshot_id: str,
    orbit: float,
    grid_shape_xyz: tuple[int, int, int],
    domain_extents_xyz: dict[str, tuple[float, float]],
    bx_path: str = "Bx",
    by_path: str = "By",
    axis_order: str = "xyz",
    perturbation_seed: int | str = 1729,
    temperature_dataset: str | None = None,
    temperature_units: str | None = None,
    photosphere_definition: str = "synthetic fixture photosphere; not physical evidence",
) -> dict[str, Any]:
    """Embed one canonical identity in an already-open synthetic HDF5 file."""
    radiative = temperature_dataset is not None
    if radiative != (temperature_units is not None):
        raise ValueError("fixture radiative identity requires both dataset and units")
    descriptor = {
        "fixture": "not-scientific-data",
        "runID": run_id,
        "seriesID": series_id,
        "gridShape": list(grid_shape_xyz),
        "axisOrder": axis_order,
        "bxPath": bx_path,
        "byPath": by_path,
        "radiative": radiative,
        "temperatureDataset": temperature_dataset,
        "temperatureUnits": temperature_units,
    }
    run_identity: dict[str, Any] = {
        "runID": run_id,
        "seriesID": series_id,
        "configurationSHA256": _configuration_sha256(descriptor),
        "unitSystem": "synthetic-fixture-code-units-not-scientific",
        "code": {
            "name": "blackhole-contract-fixture",
            "version": "1",
            "commit": "synthetic-fixture-not-a-simulation",
        },
        "equations": {
            "mhdModel": "ideal-mhd",
            "equationOfState": "synthetic fixture arrays",
            "energyEquationEnabled": radiative,
            "radiationEnabled": radiative,
        },
        "geometry": {
            "frame": "local-cartesian-corotating",
            "axisOrder": axis_order,
            "shearParameterQ": 1.5,
            "orbitalFrequency": 1.0,
            "orbitalFrequencyUnits": "fixture Omega",
            "boundaryConditions": {
                "x": "shearing-periodic",
                "y": "periodic",
                "z": "outflow",
            },
            "gridShape": list(grid_shape_xyz),
            "domainExtents": {
                axis: [float(limits[0]), float(limits[1])]
                for axis, limits in domain_extents_xyz.items()
            },
        },
        "initialConditions": {
            "model": FIXTURE_INITIAL_MODEL,
            "perturbationSeed": perturbation_seed,
        },
        "datasets": {
            "bx": {
                "path": bx_path,
                "component": "radial/x",
                "basis": "local-cartesian-corotating",
                "units": "synthetic shared magnetic code unit",
                "signConvention": "right-handed +x",
            },
            "by": {
                "path": by_path,
                "component": "azimuthal/y",
                "basis": "local-cartesian-corotating",
                "units": "synthetic shared magnetic code unit",
                "signConvention": "right-handed +y",
            },
        },
    }
    if radiative:
        run_identity["radiativeSource"] = {
            "temperatureDataset": temperature_dataset,
            "temperatureUnits": temperature_units,
            "meaning": "effective-temperature-at-declared-photosphere",
            "photosphereDefinition": photosphere_definition,
            "opacityModel": "synthetic fixture opacity; not calibrated",
            "thermodynamicClosure": "synthetic fixture closure; not physical evidence",
        }
    identity = make_identity_document(
        run_identity=run_identity,
        snapshot_id=snapshot_id,
        orbits_evolved=orbit,
        simulation_time=orbit * 6.283185307179586,
        time_units="fixture Omega^-1",
    )
    h5.attrs["orbits_evolved"] = orbit
    h5.attrs["mri_scientific_identity_v1"] = canonical_json(identity)
    h5.attrs["fixture_scientific_status"] = (
        "synthetic identity/admission fixture; not MRI or convergence evidence"
    )
    return identity
