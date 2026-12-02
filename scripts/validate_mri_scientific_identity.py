#!/usr/bin/env python3
"""Contract-only adversarial checks for external MRI scientific identity v1."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

try:
    import h5py
    import numpy as np
except (ImportError, ModuleNotFoundError):
    candidate = Path.home() / "opt/anaconda3/bin/python3"
    if candidate.exists() and candidate.resolve() != Path(sys.executable).resolve():
        os.execv(str(candidate), [str(candidate), __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
MRI_SCRIPTS = ROOT / "Blackhole/scripts"
sys.path.insert(0, str(MRI_SCRIPTS))

from build_shearing_box_atlas import validate_atlas_artifact  # noqa: E402
from build_shearing_box_atlas_stack import validate_stack_manifest  # noqa: E402
from mri_scientific_identity import (  # noqa: E402
    IDENTITY_ATTRIBUTE,
    IDENTITY_SIDECAR_CONTRACT,
    IDENTITY_SIDECAR_SUFFIX,
    canonical_json,
    make_identity_document,
    sha256_path,
)


ATLAS_BUILDER = MRI_SCRIPTS / "build_shearing_box_atlas.py"
STACK_BUILDER = MRI_SCRIPTS / "build_shearing_box_atlas_stack.py"
PREPARER = MRI_SCRIPTS / "prepare_external_mri_atlas_stack.py"


def run_identity(
    *,
    run_id: str = "run-a",
    series_id: str = "series-a",
    config_byte: str = "1",
    radiative: bool = False,
) -> dict[str, Any]:
    value: dict[str, Any] = {
        "runID": run_id,
        "seriesID": series_id,
        "configurationSHA256": config_byte * 64,
        "unitSystem": "declared-code-units",
        "code": {
            "name": "contract-fixture-mhd",
            "version": "1.0",
            "commit": "fixture-commit-0001",
        },
        "equations": {
            "mhdModel": "ideal-mhd",
            "equationOfState": "isothermal",
            "energyEquationEnabled": radiative,
            "radiationEnabled": radiative,
        },
        "geometry": {
            "frame": "local-cartesian-corotating",
            "axisOrder": "xyz",
            "shearParameterQ": 1.5,
            "orbitalFrequency": 1.0,
            "orbitalFrequencyUnits": "code Omega",
            "boundaryConditions": {
                "x": "shearing-periodic",
                "y": "periodic",
                "z": "outflow",
            },
            "gridShape": [8, 6, 1],
            "domainExtents": {
                "x": [-2.0, 2.0],
                "y": [-4.0, 4.0],
                "z": [-1.0, 1.0],
            },
        },
        "initialConditions": {
            "model": "stratified-seed-fixture",
            "perturbationSeed": 1729,
        },
        "datasets": {
            "bx": {
                "path": "Bx",
                "component": "radial/x",
                "basis": "local-cartesian-corotating",
                "units": "code magnetic field",
                "signConvention": "right-handed +x",
            },
            "by": {
                "path": "By",
                "component": "azimuthal/y",
                "basis": "local-cartesian-corotating",
                "units": "code magnetic field",
                "signConvention": "right-handed +y",
            },
        },
    }
    if radiative:
        value["radiativeSource"] = {
            "temperatureDataset": "teff",
            "temperatureUnits": "K",
            "meaning": "effective-temperature-at-declared-photosphere",
            "photosphereDefinition": "upper tau_R=2/3 surface",
            "opacityModel": "fixture gray Rosseland opacity",
            "thermodynamicClosure": "fixture LTE one-temperature closure",
        }
    return value


def write_snapshot(
    path: Path,
    *,
    run: dict[str, Any],
    snapshot_id: str,
    orbit: float,
    embedded: bool = True,
    include_orbit: bool = True,
    radiative: bool = False,
    include_identity: bool = True,
) -> None:
    identity = make_identity_document(
        run_identity=run,
        snapshot_id=snapshot_id,
        orbits_evolved=orbit,
        simulation_time=orbit * 6.283185307179586,
        time_units="Omega^-1",
    )
    with h5py.File(path, "w") as h5:
        x = np.linspace(0.2, 1.0, 48, dtype=np.float64).reshape(8, 6)
        h5.create_dataset("Bx", data=x)
        h5.create_dataset("By", data=-(0.5 + 0.1 * orbit) * np.flip(x, axis=1))
        if radiative:
            h5.create_dataset("teff", data=np.full((8, 6), 5000.0 + orbit))
            h5.attrs["radiative_photosphere"] = True
            h5.attrs["temperature_is_teff"] = True
            h5.attrs["temperature_units"] = "K"
        if include_orbit:
            h5.attrs["orbits_evolved"] = orbit
        if include_identity and embedded:
            h5.attrs[IDENTITY_ATTRIBUTE] = canonical_json(identity)
    if include_identity and not embedded:
        sidecar = Path(str(path.resolve()) + IDENTITY_SIDECAR_SUFFIX)
        wrapper = {
            "contract": IDENTITY_SIDECAR_CONTRACT,
            "sourceSHA256": sha256_path(path),
            "identity": identity,
        }
        sidecar.write_text(
            json.dumps(wrapper, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )


def run_command(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def last_json(text: str) -> dict[str, Any] | None:
    decoder = json.JSONDecoder()
    for index, character in enumerate(text):
        if character != "{":
            continue
        try:
            value, end = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and not text[index + end :].strip():
            return value
    return None


def main() -> None:
    rows: list[dict[str, Any]] = []
    failures: list[str] = []

    def record(name: str, passed: bool, detail: str) -> None:
        rows.append({"name": name, "passed": passed, "detail": detail})
        if not passed:
            failures.append(f"{name}: {detail}")

    with tempfile.TemporaryDirectory(prefix="bh_mri_identity_v1_", dir="/private/tmp") as raw:
        temporary = Path(raw)
        cache = temporary / "cache"

        stress_only = temporary / "stress_only.h5"
        with h5py.File(stress_only, "w") as h5:
            h5.create_dataset("stress", data=np.ones((4, 4), dtype=np.float64))
            h5.attrs["orbits_evolved"] = 1.0
        result = run_command([
            sys.executable,
            str(PREPARER),
            "--selected",
            str(stress_only),
            "--cache-root",
            str(cache),
        ])
        record(
            "stress_only_is_not_valid_single",
            result.returncode != 0
            and "requires exactly one identity" in (result.stdout + result.stderr),
            (result.stdout + result.stderr)[-1000:],
        )

        shape_mismatch = temporary / "shape_mismatch.h5"
        mismatched_run = run_identity(run_id="run-shape-mismatch")
        mismatched_run["geometry"]["gridShape"] = [7, 6, 1]
        write_snapshot(
            shape_mismatch,
            run=mismatched_run,
            snapshot_id="shape-mismatch",
            orbit=0.75,
        )
        result = run_command([
            sys.executable,
            str(ATLAS_BUILDER),
            "--input",
            str(shape_mismatch),
            "--output",
            str(temporary / "shape_mismatch.bin"),
        ])
        record(
            "identity_grid_shape_mismatch_rejected",
            result.returncode != 0
            and "gridShape/axisOrder differs" in result.stderr,
            result.stderr[-1000:],
        )

        invalid_sign_run = run_identity(run_id="run-invalid-sign")
        invalid_sign_run["datasets"]["by"]["signConvention"] = "right-handed -y"
        try:
            make_identity_document(
                run_identity=invalid_sign_run,
                snapshot_id="invalid-sign",
                orbits_evolved=0.8,
                simulation_time=5.0,
                time_units="Omega^-1",
            )
            invalid_sign_rejected = False
            invalid_sign_detail = "invalid magnetic sign convention was accepted"
        except ValueError as error:
            invalid_sign_rejected = "signConvention must be" in str(error)
            invalid_sign_detail = str(error)
        record(
            "magnetic_sign_convention_mismatch_rejected",
            invalid_sign_rejected,
            invalid_sign_detail,
        )

        mismatched_units_run = run_identity(run_id="run-mismatched-b-units")
        mismatched_units_run["datasets"]["by"]["units"] = "incompatible magnetic units"
        try:
            make_identity_document(
                run_identity=mismatched_units_run,
                snapshot_id="mismatched-b-units",
                orbits_evolved=0.9,
                simulation_time=5.5,
                time_units="Omega^-1",
            )
            mismatched_units_rejected = False
            mismatched_units_detail = "mismatched Bx/By units were accepted"
        except ValueError as error:
            mismatched_units_rejected = "Bx and By units must match" in str(error)
            mismatched_units_detail = str(error)
        record(
            "magnetic_component_unit_mismatch_rejected",
            mismatched_units_rejected,
            mismatched_units_detail,
        )

        valid_single = temporary / "valid_single.h5"
        write_snapshot(
            valid_single,
            run=run_identity(),
            snapshot_id="single-embedded",
            orbit=1.0,
        )
        result = run_command([
            sys.executable,
            str(PREPARER),
            "--selected",
            str(valid_single),
            "--cache-root",
            str(cache),
        ])
        report = last_json(result.stdout)
        record(
            "valid_embedded_single",
            result.returncode == 0
            and report is not None
            and report.get("status") == "valid-single"
            and report.get("selectedSourceSHA256") == sha256_path(valid_single)
            and isinstance(report.get("runIdentitySHA256"), str),
            (result.stdout + result.stderr)[-1200:],
        )

        concurrently_written = temporary / "concurrently_written.h5"
        write_snapshot(
            concurrently_written,
            run=run_identity(
                run_id="run-concurrent-writer",
                series_id="series-concurrent-writer",
            ),
            snapshot_id="concurrent-writer",
            orbit=1.1,
        )
        writer = subprocess.Popen(
            [
                sys.executable,
                "-c",
                (
                    "import os,sys,time\n"
                    "p=sys.argv[1]\n"
                    "while True:\n"
                    "  with open(p,'ab',buffering=0) as h:\n"
                    "    h.write(b'\\0'); os.fsync(h.fileno())\n"
                    "  time.sleep(0.001)\n"
                ),
                str(concurrently_written),
            ]
        )
        time.sleep(0.01)
        result = run_command([
            sys.executable,
            str(ATLAS_BUILDER),
            "--input",
            str(concurrently_written),
            "--output",
            str(temporary / "concurrently_written.bin"),
            "--width",
            "16",
            "--height",
            "8",
        ])
        writer.terminate()
        writer.wait(timeout=5)
        concurrent_detail = result.stdout + result.stderr
        record(
            "concurrent_writer_snapshot_rejected",
            result.returncode != 0
            and (
                "changed during atlas construction" in concurrent_detail
                or "changed while" in concurrent_detail
            ),
            concurrent_detail[-1200:],
        )

        valid_sidecar = temporary / "valid_sidecar.h5"
        write_snapshot(
            valid_sidecar,
            run=run_identity(run_id="run-sidecar", series_id="series-sidecar"),
            snapshot_id="single-sidecar",
            orbit=1.25,
            embedded=False,
        )
        result = run_command([
            sys.executable,
            str(ATLAS_BUILDER),
            "--input",
            str(valid_sidecar),
            "--output",
            str(temporary / "valid_sidecar.bin"),
            "--width",
            "16",
            "--height",
            "8",
        ])
        record(
            "valid_source_sha_bound_sidecar",
            result.returncode == 0,
            (result.stdout + result.stderr)[-1000:],
        )

        forged_sidecar = temporary / "forged_sidecar.h5"
        write_snapshot(
            forged_sidecar,
            run=run_identity(run_id="run-forged", series_id="series-forged"),
            snapshot_id="forged-sidecar",
            orbit=1.5,
            embedded=False,
        )
        forged_identity_path = Path(str(forged_sidecar.resolve()) + IDENTITY_SIDECAR_SUFFIX)
        forged_wrapper = json.loads(forged_identity_path.read_text(encoding="utf-8"))
        forged_wrapper["sourceSHA256"] = "0" * 64
        forged_identity_path.write_text(
            json.dumps(forged_wrapper, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        result = run_command([
            sys.executable,
            str(ATLAS_BUILDER),
            "--input",
            str(forged_sidecar),
            "--output",
            str(temporary / "forged_sidecar.bin"),
        ])
        record(
            "sidecar_source_sha_forgery_rejected",
            result.returncode != 0 and "sourceSHA256 binding failed" in result.stderr,
            result.stderr[-1000:],
        )

        missing_orbit = temporary / "missing_orbit.h5"
        write_snapshot(
            missing_orbit,
            run=run_identity(run_id="run-missing-orbit"),
            snapshot_id="missing-orbit",
            orbit=2.0,
            include_orbit=False,
        )
        result = run_command([
            sys.executable,
            str(ATLAS_BUILDER),
            "--input",
            str(missing_orbit),
            "--output",
            str(temporary / "missing_orbit.bin"),
        ])
        record(
            "missing_hdf5_orbit_rejected",
            result.returncode != 0 and "orbits_evolved" in result.stderr,
            result.stderr[-1000:],
        )

        incomplete_radiative = temporary / "incomplete_radiative.h5"
        write_snapshot(
            incomplete_radiative,
            run=run_identity(run_id="run-no-rad-provenance"),
            snapshot_id="incomplete-radiative",
            orbit=2.5,
            radiative=True,
        )
        result = run_command([
            sys.executable,
            str(ATLAS_BUILDER),
            "--input",
            str(incomplete_radiative),
            "--output",
            str(temporary / "incomplete_radiative.bin"),
        ])
        record(
            "radiative_missing_extra_provenance_rejected",
            result.returncode != 0 and "requires identity radiativeSource" in result.stderr,
            result.stderr[-1000:],
        )

        valid_radiative = temporary / "valid_radiative.h5"
        write_snapshot(
            valid_radiative,
            run=run_identity(run_id="run-rad", series_id="series-rad", radiative=True),
            snapshot_id="valid-radiative",
            orbit=3.0,
            radiative=True,
        )
        result = run_command([
            sys.executable,
            str(ATLAS_BUILDER),
            "--input",
            str(valid_radiative),
            "--output",
            str(temporary / "valid_radiative.bin"),
            "--width",
            "16",
            "--height",
            "8",
        ])
        radiative_metadata = (
            validate_atlas_artifact(
                temporary / "valid_radiative.bin",
                expected_source_path=valid_radiative,
            )
            if result.returncode == 0
            else {}
        )
        record(
            "radiative_extra_provenance_admitted",
            result.returncode == 0
            and radiative_metadata.get("sourceInterpretation", {}).get(
                "temperatureIsTeff"
            )
            is True,
            (result.stdout + result.stderr)[-1000:],
        )

        stack_dir = temporary / "valid_stack_sources"
        stack_dir.mkdir()
        stack_sources: list[Path] = []
        shared_run = run_identity(run_id="run-stack", series_id="series-stack")
        for index, orbit in enumerate((4.0, 5.0)):
            source = stack_dir / f"frame_{index}.h5"
            write_snapshot(
                source,
                run=shared_run,
                snapshot_id=f"stack-{index}",
                orbit=orbit,
            )
            stack_sources.append(source)
        result = run_command([
            sys.executable,
            str(PREPARER),
            "--selected",
            str(stack_sources[0]),
            "--cache-root",
            str(cache),
            "--width",
            "16",
            "--height",
            "8",
        ])
        report = last_json(result.stdout)
        manifest = (
            validate_stack_manifest(Path(report["manifest"]))
            if result.returncode == 0
            and report is not None
            and report.get("status") == "valid-stack"
            else {}
        )
        record(
            "valid_same_run_stack",
            result.returncode == 0
            and report is not None
            and report.get("status") == "valid-stack"
            and manifest.get("scientificIdentity", {}).get("seriesID")
            == "series-stack"
            and len(
                {
                    frame.get("snapshotID")
                    for frame in manifest.get("frames", [])
                }
            )
            == 2,
            (result.stdout + result.stderr)[-1200:],
        )

        mixed_dir = temporary / "mixed_run_sources"
        mixed_dir.mkdir()
        mixed_sources: list[Path] = []
        for index, run in enumerate(
            (
                run_identity(run_id="run-mixed-a", series_id="series-mixed"),
                run_identity(
                    run_id="run-mixed-b",
                    series_id="series-mixed",
                    config_byte="2",
                ),
            )
        ):
            source = mixed_dir / f"frame_{index}.h5"
            write_snapshot(
                source,
                run=run,
                snapshot_id=f"mixed-{index}",
                orbit=6.0 + index,
            )
            mixed_sources.append(source)
        result = run_command([
            sys.executable,
            str(STACK_BUILDER),
            "--input",
            str(mixed_sources[0]),
            "--input",
            str(mixed_sources[1]),
            "--output-dir",
            str(temporary / "mixed_stack"),
            "--width",
            "16",
            "--height",
            "8",
        ])
        record(
            "mixed_run_stack_rejected",
            result.returncode != 0
            and "cannot mix run or series identities" in (result.stdout + result.stderr),
            (result.stdout + result.stderr)[-1200:],
        )

        source_for_forged_atlas = temporary / "forged_atlas_source.h5"
        write_snapshot(
            source_for_forged_atlas,
            run=run_identity(run_id="run-atlas-forgery"),
            snapshot_id="atlas-forgery",
            orbit=8.0,
        )
        forged_atlas = temporary / "forged_atlas.bin"
        result = run_command([
            sys.executable,
            str(ATLAS_BUILDER),
            "--input",
            str(source_for_forged_atlas),
            "--output",
            str(forged_atlas),
            "--width",
            "16",
            "--height",
            "8",
        ])
        forged_metadata_path = Path(str(forged_atlas) + ".json")
        if result.returncode == 0:
            forged_metadata = json.loads(forged_metadata_path.read_text(encoding="utf-8"))
            forged_metadata["scientificIdentity"]["seriesID"] = "painted-series"
            forged_metadata_path.write_text(
                json.dumps(forged_metadata, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
        try:
            validate_atlas_artifact(
                forged_atlas,
                expected_source_path=source_for_forged_atlas,
            )
            forged_rejected = False
            forged_detail = "forged atlas metadata was accepted"
        except ValueError as error:
            forged_rejected = "identity summary seriesID differs" in str(error)
            forged_detail = str(error)
        record("forged_atlas_identity_rejected", forged_rejected, forged_detail)

    report = {
        "schemaVersion": 1,
        "contract": "blackhole-mri-scientific-identity-v1",
        "verdict": "pass" if not failures else "fail",
        "cases": rows,
        "failures": failures,
        "scientificPromotion": False,
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
