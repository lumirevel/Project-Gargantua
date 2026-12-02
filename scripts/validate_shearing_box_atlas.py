#!/usr/bin/env python3
"""Validate the shearing-box HDF5-to-atlas I/O and labeling contract.

The generated HDF5 is a deterministic test fixture, not an MHD simulation and
not evidence for scientific morphology.  Scientific validation still requires
a provenance-bearing PLUTO/Athena++ snapshot and render diagnostics.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import numpy as np
    import h5py  # type: ignore
except (ImportError, ModuleNotFoundError):
    candidates = [
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
        shutil.which("python3") or "",
    ]
    for candidate in candidates:
        if not candidate or Path(candidate).resolve() == Path(sys.executable).resolve():
            continue
        probe = subprocess.run([candidate, "-c", "import h5py, numpy"], capture_output=True)
        if probe.returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_shearing_box_atlas")
sys.path.insert(0, str(ROOT / "scripts"))
from mri_identity_fixture import attach_external_mri_identity  # noqa: E402
from mri_morphology_metrics import synthetic_fixture_report  # noqa: E402


def morphology_guard(activity: np.ndarray) -> dict[str, float]:
    """Guard against bridge-created disk-scale modes, not validate MRI physics."""
    centered = activity - np.mean(activity, axis=1, keepdims=True)
    azimuthal_power = np.abs(np.fft.rfft(centered, axis=1)) ** 2
    total = float(np.sum(azimuthal_power[:, 1:]))
    low_m = float(np.sum(azimuthal_power[:, 1:5])) / max(total, 1.0e-30)
    lag = max(activity.shape[0] // 4, 1)
    correlations: list[float] = []
    for row in range(activity.shape[0] - lag):
        left = centered[row]
        right = centered[row + lag]
        norm = float(np.linalg.norm(left) * np.linalg.norm(right))
        if norm > 1.0e-20:
            correlations.append(abs(float(np.dot(left, right)) / norm))
    return {
        "lowAzimuthalModeFractionM1To4": low_m,
        "distantRadialLagRows": float(lag),
        "distantRadialAbsCorrelationP95": float(np.quantile(correlations, 0.95)) if correlations else 0.0,
    }


def build_fixture(path: Path) -> None:
    nx, ny, nz = 17, 23, 11
    x = np.linspace(-2.0, 2.0, nx, endpoint=False)
    y = np.linspace(-4.0, 4.0, ny, endpoint=False)
    z = np.linspace(-2.5, 2.5, nz)
    xx, yy, zz = np.meshgrid(x, y, z, indexing="ij")
    # Only an I/O fixture: bounded positive fields with a known upper tau~1
    # surface and non-axisymmetric structure exercise orientation and sampling.
    dissipation = np.exp(-0.35 * zz**2) * (1.2 + 0.35 * np.sin(2.0 * xx - 0.7 * yy) + 0.18 * np.cos(1.3 * yy))
    density = np.exp(-0.5 * zz**2) * (1.0 + 0.05 * np.cos(xx + yy))
    tau = np.exp(1.1 - zz)[None, None, :] * np.ones((nx, ny, 1))
    temperature = np.power(np.maximum(dissipation, 1.0e-8), 0.25)
    vx = 0.04 * np.sin(yy)
    vy = -1.5 * xx + 0.03 * np.cos(yy)
    bx = (0.22 + 0.03 * np.sin(1.3 * xx - 0.4 * yy)) * np.exp(-0.2 * zz**2)
    by = -(0.65 + 0.05 * np.cos(0.7 * xx + 0.9 * yy)) * bx
    with h5py.File(path, "w") as h5:
        h5.create_dataset("x", data=x)
        h5.create_dataset("y", data=y)
        h5.create_dataset("z", data=z)
        h5.create_dataset("dissipation", data=dissipation)
        h5.create_dataset("rho", data=density)
        h5.create_dataset("tau", data=tau)
        h5.create_dataset("temperature", data=temperature)
        h5.create_dataset("vx", data=vx)
        h5.create_dataset("vy", data=vy)
        h5.create_dataset("Bx", data=bx)
        h5.create_dataset("By", data=by)
        h5.attrs["fixture_only"] = "not an MHD simulation"
        h5.attrs["code"] = "contract-test"
        attach_external_mri_identity(
            h5,
            run_id="shearing-box-io-fixture",
            series_id="shearing-box-io-fixture",
            snapshot_id="general-io-fixture",
            orbit=1.0,
            grid_shape_xyz=(nx, ny, nz),
            domain_extents_xyz={
                "x": (-2.0, 2.0),
                "y": (-4.0, 4.0),
                "z": (-2.5, 2.5),
            },
        )


def build_magnetic_fixture(path: Path) -> None:
    nx, ny, nz = 13, 19, 9
    x = np.linspace(-2.0, 2.0, nx, endpoint=False)
    y = np.linspace(-4.0, 4.0, ny, endpoint=False)
    z = np.linspace(-2.0, 2.0, nz)
    xx, yy, zz = np.meshgrid(x, y, z, indexing="ij")
    bx = (0.2 + 0.08 * np.sin(1.7 * xx - 0.6 * yy)) * np.exp(-0.15 * zz**2)
    by = -(0.7 + 0.15 * np.cos(0.8 * xx + 1.1 * yy)) * bx
    rho = np.exp(-0.5 * zz**2) * np.ones_like(xx)
    with h5py.File(path, "w") as h5:
        h5.create_dataset("z", data=z)
        h5.create_dataset("Bx", data=bx)
        h5.create_dataset("By", data=by)
        h5.create_dataset("rho", data=rho)
        h5.attrs["fixture_only"] = "Maxwell-stress derivation contract"
        attach_external_mri_identity(
            h5,
            run_id="magnetic-derivation-fixture",
            series_id="magnetic-derivation-fixture",
            snapshot_id="magnetic-derivation-fixture-0",
            orbit=1.5,
            grid_shape_xyz=(nx, ny, nz),
            domain_extents_xyz={
                "x": (-2.0, 2.0),
                "y": (-4.0, 4.0),
                "z": (-2.0, 2.0),
            },
        )


def build_certified_teff_fixture(path: Path) -> None:
    build_fixture(path)
    with h5py.File(path, "r+") as h5:
        h5.attrs["radiative_photosphere"] = True
        h5.attrs["temperature_is_teff"] = True
        h5.attrs["temperature_units"] = "fixture-temperature-unit"
        attach_external_mri_identity(
            h5,
            run_id="radiative-teff-io-fixture",
            series_id="radiative-teff-io-fixture",
            snapshot_id="radiative-teff-io-fixture-0",
            orbit=2.0,
            grid_shape_xyz=tuple(int(value) for value in h5["Bx"].shape),
            domain_extents_xyz={
                "x": (-2.0, 2.0),
                "y": (-4.0, 4.0),
                "z": (-2.5, 2.5),
            },
            temperature_dataset="temperature",
            temperature_units="fixture-temperature-unit",
        )


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fixture = OUT / "fixture.h5"
    atlas_path = OUT / "atlas.bin"
    build_fixture(fixture)
    command = [
        sys.executable,
        str(ROOT / "Blackhole/scripts/build_shearing_box_atlas.py"),
        "--input", str(fixture),
        "--output", str(atlas_path),
        "--width", "96",
        "--height", "48",
        "--r-min", "1.0",
        "--r-max", "8.0",
        "--r-warp", "0.65",
    ]
    subprocess.run(command, cwd=ROOT, check=True)

    magnetic_fixture = OUT / "magnetic_fixture.h5"
    magnetic_atlas_path = OUT / "magnetic_atlas.bin"
    build_magnetic_fixture(magnetic_fixture)
    magnetic_command = [
        sys.executable,
        str(ROOT / "Blackhole/scripts/build_shearing_box_atlas.py"),
        "--input", str(magnetic_fixture),
        "--output", str(magnetic_atlas_path),
        "--width", "64",
        "--height", "32",
    ]
    subprocess.run(magnetic_command, cwd=ROOT, check=True)

    certified_fixture = OUT / "certified_teff_fixture.h5"
    certified_atlas_path = OUT / "certified_teff_atlas.bin"
    build_certified_teff_fixture(certified_fixture)
    certified_command = [
        sys.executable,
        str(ROOT / "Blackhole/scripts/build_shearing_box_atlas.py"),
        "--input", str(certified_fixture),
        "--output", str(certified_atlas_path),
        "--width", "64", "--height", "32",
        "--temperature-normalization", "0.5",
    ]
    subprocess.run(certified_command, cwd=ROOT, check=True)

    missing_units_fixture = OUT / "missing_teff_units_fixture.h5"
    missing_units_atlas = OUT / "missing_teff_units_atlas.bin"
    missing_units_atlas.unlink(missing_ok=True)
    Path(str(missing_units_atlas) + ".json").unlink(missing_ok=True)
    shutil.copy2(certified_fixture, missing_units_fixture)
    with h5py.File(missing_units_fixture, "r+") as h5:
        del h5.attrs["temperature_units"]
    missing_units_command = [
        sys.executable,
        str(ROOT / "Blackhole/scripts/build_shearing_box_atlas.py"),
        "--input", str(missing_units_fixture),
        "--output", str(missing_units_atlas),
        "--width", "64", "--height", "32",
    ]
    missing_units_result = subprocess.run(
        missing_units_command, cwd=ROOT, text=True, capture_output=True
    )

    missing_identity_fixture = OUT / "missing_identity_fixture.h5"
    missing_identity_atlas = OUT / "missing_identity_atlas.bin"
    shutil.copy2(magnetic_fixture, missing_identity_fixture)
    with h5py.File(missing_identity_fixture, "r+") as h5:
        del h5.attrs["mri_scientific_identity_v1"]
    missing_identity_result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "Blackhole/scripts/build_shearing_box_atlas.py"),
            "--input",
            str(missing_identity_fixture),
            "--output",
            str(missing_identity_atlas),
            "--width",
            "64",
            "--height",
            "32",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )

    atlas = np.fromfile(atlas_path, dtype=np.float32).reshape(48, 96, 4)
    metadata = json.loads(Path(str(atlas_path) + ".json").read_text(encoding="utf-8"))
    magnetic_atlas = np.fromfile(magnetic_atlas_path, dtype=np.float32).reshape(32, 64, 4)
    magnetic_metadata = json.loads(Path(str(magnetic_atlas_path) + ".json").read_text(encoding="utf-8"))
    certified_atlas = np.fromfile(certified_atlas_path, dtype=np.float32).reshape(32, 64, 4)
    certified_metadata = json.loads(Path(str(certified_atlas_path) + ".json").read_text(encoding="utf-8"))
    morphology = morphology_guard(atlas[..., 1])
    failures: list[str] = []
    if not np.all(np.isfinite(atlas)):
        failures.append("atlas contains non-finite values")
    if not np.array_equal(atlas[..., 0], np.ones((48, 96), dtype=np.float32)):
        failures.append("uncertified temperature dataset changed the analytic NT body")
    if not (np.min(atlas[..., 1]) >= 0.0 and np.max(atlas[..., 1]) <= 1.0):
        failures.append("activity channel is outside [0,1]")
    if float(np.std(atlas[..., 1])) != 0.0:
        failures.append("axisymmetric activity diagnostic acquired an unmeasured spatial phase")
    if not np.array_equal(atlas[..., 2], np.zeros((48, 96), dtype=np.float32)):
        failures.append("radial velocity must remain neutral unless explicitly enabled")
    if not np.array_equal(atlas[..., 3], np.ones((48, 96), dtype=np.float32)):
        failures.append("azimuthal velocity must remain neutral unless explicitly enabled")
    if metadata.get("model") != "mri-shearing-box-disk-v1":
        failures.append("metadata model label is missing")
    if "optical-depth" not in metadata.get("surfaceSelection", ""):
        failures.append("tau-surface selection was not recorded")
    if metadata.get("provenance", {}).get("fixture_only") != "not an MHD simulation":
        failures.append("input provenance was not preserved")
    if metadata.get("rNormWarp") != 0.65:
        failures.append("atlas radial mapping metadata drifted")
    if not str(magnetic_metadata.get("sourceDatasets", {}).get("activity", "")).startswith("derived:-"):
        failures.append("raw magnetic fields did not derive the -Bx*By Maxwell-stress activity proxy")
    if float(np.std(magnetic_atlas[..., 1])) != 0.0:
        failures.append("Maxwell-stress diagnostic was incorrectly mapped as global morphology")
    if np.all(certified_atlas[..., 0] == 1.0):
        failures.append("explicitly certified radiative T_eff did not drive the axisymmetric temperature channel")
    if float(np.max(certified_atlas[..., 0]) - np.min(certified_atlas[..., 0])) != 0.0:
        failures.append("certified local T_eff acquired an unmeasured global spatial phase")
    if certified_metadata.get("sourceInterpretation", {}).get("temperatureIsTeff") is not True:
        failures.append("certified radiative T_eff provenance was not preserved")
    if certified_metadata.get("sourceInterpretation", {}).get("temperatureUnits") != "fixture-temperature-unit":
        failures.append("certified radiative T_eff units were not preserved")
    if missing_units_result.returncode == 0 or missing_units_atlas.exists():
        failures.append("radiative T_eff declaration without explicit units was not rejected")
    if missing_identity_result.returncode == 0 or missing_identity_atlas.exists():
        failures.append("external fixture without explicit MRI identity was not rejected")
    mapping = metadata.get("mapping", {})
    if mapping.get("contract") != "axisymmetric-local-moments-v1":
        failures.append("active axisymmetric local-moments contract was not recorded")
    if mapping.get("globalAzimuthalMorphologyApplied") is not False:
        failures.append("local-box spatial morphology is still mapped globally")
    if mapping.get("globalFourierPhaseSurrogateApplied") is not False:
        failures.append("global Fourier phase reconstruction can turn a local channel mode into a disk-scale arm")
    if "no local-box spatial phase is mapped" not in str(mapping.get("correlationExtentPolicy", "")):
        failures.append("zero-global-phase policy was not recorded")
    controls = synthetic_fixture_report()
    if controls["regularTilingNegativeControl"]["rejected"] is not True:
        failures.append("regular tiling high-order negative control was not rejected")
    if controls["finiteHBroadbandPositiveControl"]["passed"] is not True:
        failures.append("finite-H broadband positive control was falsely rejected")

    report = {
        "passed": not failures,
        "fixture_is_scientific_data": False,
        "atlas_shape": list(atlas.shape),
        "temperature_range": [float(np.min(atlas[..., 0])), float(np.max(atlas[..., 0]))],
        "activity_range": [float(np.min(atlas[..., 1])), float(np.max(atlas[..., 1]))],
        "failures": failures,
        "command": command,
        "magnetic_command": magnetic_command,
        "magnetic_activity_source": magnetic_metadata.get("sourceDatasets", {}).get("activity"),
        "certified_teff_command": certified_command,
        "certified_teff_multiplier": float(certified_atlas[0, 0, 0]),
        "missing_teff_units_rejected": missing_units_result.returncode != 0,
        "missing_identity_rejected": missing_identity_result.returncode != 0,
        "synthetic_high_order_controls": controls,
        "morphology_artifact_guard": morphology,
        "morphology_guard_is_mri_validation": False,
    }
    report_path = OUT / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
