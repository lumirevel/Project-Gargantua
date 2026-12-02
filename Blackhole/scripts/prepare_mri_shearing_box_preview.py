#!/usr/bin/env python3
"""Prepare a small real Athena++ MRI shearing-box snapshot for GUI preview.

This runs Athena++'s official stratified zero-net-flux `strat` problem for a
small number of orbits and converts its final VTK primitive dump to the renderer's named HDF5
bridge contract. The intentionally small grid is a bootstrap/preview dataset,
not paper-grade MRI evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable


ATHENA_COMMIT = "ed4d1e3e3a3beb53ab9757dcc4b964dfbbad621a"
SNAPSHOT_SCHEMA_VERSION = 2
SNAPSHOT_MODEL = "athena-stratified-shearing-box-mri-v1"
LEGACY_BOOTSTRAP_SCIENTIFIC_LABEL = (
    "preview/bootstrap; Maxwell-stress morphology proxy; not radiative photosphere"
)
LEGACY_ACTIVITY_LABEL = "positive Maxwell-stress morphology proxy max(-Bx*By,0)"
AXISYMMETRIC_ACTIVITY_LABEL = (
    "positive Maxwell-stress axisymmetric moment diagnostic max(-Bx*By,0)"
)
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
REQUIRED_COORDINATES = ("x", "y", "z")
REQUIRED_FIELDS = ("rho", "vx", "vy", "vz", "Bx", "By", "Bz")
REQUIRED_ATTRIBUTES = (
    "snapshot_schema_version",
    "snapshot_model",
    "code",
    "code_repository",
    "code_commit",
    "problem",
    "orbits_evolved",
    "scale_height_code",
    "cells_per_H_radial",
    "cells_per_H_azimuthal",
    "cells_per_H_vertical",
    "scientific_status",
    "scientific_label",
    "source_vtk",
    "arbitrary_noise_injected",
    "simulation_initial_perturbation",
    "equation_of_state",
    "radiation_enabled",
    "energy_equation_enabled",
    "opacity_code_unit",
    "tau_surface_interpretation",
    "explicit_dissipation_output",
    "render_activity_if_no_dissipation",
)


def _scalar(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if hasattr(value, "item"):
        return value.item()
    return value


def _dataset_is_finite(dataset: Any, np: Any) -> bool:
    if dataset.chunks is not None:
        return all(np.all(np.isfinite(dataset[chunk])) for chunk in dataset.iter_chunks())
    return bool(np.all(np.isfinite(dataset[...])))


def validate_snapshot_hdf5(path: Path) -> dict[str, Any]:
    """Validate the prepared Athena bridge schema without accepting partial HDF5."""
    import h5py
    import numpy as np

    path = path.expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"missing MRI snapshot: {path}")
    with h5py.File(path, "r") as h5:
        missing_datasets = [name for name in (*REQUIRED_COORDINATES, *REQUIRED_FIELDS) if name not in h5]
        missing_attrs = [name for name in REQUIRED_ATTRIBUTES if name not in h5.attrs]
        if missing_datasets or missing_attrs:
            raise ValueError(
                f"{path}: incomplete MRI HDF5; missing datasets={missing_datasets}, attrs={missing_attrs}"
            )
        if int(_scalar(h5.attrs["snapshot_schema_version"])) != SNAPSHOT_SCHEMA_VERSION:
            raise ValueError(f"{path}: wrong snapshot schema version")
        if str(_scalar(h5.attrs["snapshot_model"])) != SNAPSHOT_MODEL:
            raise ValueError(f"{path}: wrong snapshot model")
        if str(_scalar(h5.attrs["code"])) != "Athena++":
            raise ValueError(f"{path}: solver provenance is not Athena++")
        if str(_scalar(h5.attrs["code_commit"])) != ATHENA_COMMIT:
            raise ValueError(f"{path}: Athena++ commit is not the pinned revision")
        if bool(_scalar(h5.attrs["arbitrary_noise_injected"])):
            raise ValueError(f"{path}: arbitrary-noise injection is forbidden")
        try:
            initial_perturbation = json.loads(
                str(_scalar(h5.attrs["simulation_initial_perturbation"]))
            )
        except (TypeError, ValueError, json.JSONDecodeError) as error:
            raise ValueError(f"{path}: invalid simulation-initial-perturbation provenance") from error
        if initial_perturbation != SIMULATION_INITIAL_PERTURBATION:
            raise ValueError(f"{path}: unexpected Athena strat initial-perturbation contract")
        if str(_scalar(h5.attrs["scientific_label"])) != BOOTSTRAP_SCIENTIFIC_LABEL:
            raise ValueError(f"{path}: bootstrap scientific label is missing or overstated")
        if str(_scalar(h5.attrs["equation_of_state"])) != "isothermal":
            raise ValueError(f"{path}: bootstrap must disclose the isothermal equation of state")
        if bool(_scalar(h5.attrs["radiation_enabled"])) or bool(_scalar(h5.attrs["energy_equation_enabled"])):
            raise ValueError(f"{path}: bootstrap radiation/energy-equation provenance is inconsistent")
        if float(_scalar(h5.attrs["opacity_code_unit"])) != 1.0:
            raise ValueError(f"{path}: bootstrap tau proxy must disclose opacity=1 code-unit")
        if str(_scalar(h5.attrs["tau_surface_interpretation"])) != "code-unit tau~1 proxy; not radiative photosphere":
            raise ValueError(f"{path}: tau~1 proxy interpretation is missing")
        if bool(_scalar(h5.attrs["explicit_dissipation_output"])):
            raise ValueError(f"{path}: bootstrap does not contain explicit dissipation")
        if str(_scalar(h5.attrs["render_activity_if_no_dissipation"])) != AXISYMMETRIC_ACTIVITY_LABEL:
            raise ValueError(f"{path}: Maxwell-stress axisymmetric-diagnostic provenance is missing")
        coordinate_sizes: list[int] = []
        for name in REQUIRED_COORDINATES:
            dataset = h5[name]
            if dataset.ndim != 1 or dataset.size < 2 or not _dataset_is_finite(dataset, np):
                raise ValueError(f"{path}: coordinate {name} must be finite 1D data")
            values = np.asarray(dataset, dtype=np.float64)
            if not np.all(np.diff(values) > 0.0):
                raise ValueError(f"{path}: coordinate {name} must be strictly increasing")
            coordinate_sizes.append(int(dataset.size))
        expected_shape = tuple(coordinate_sizes)
        for name in REQUIRED_FIELDS:
            dataset = h5[name]
            if tuple(int(value) for value in dataset.shape) != expected_shape:
                raise ValueError(f"{path}: {name} shape {dataset.shape} != {expected_shape}")
            if not _dataset_is_finite(dataset, np):
                raise ValueError(f"{path}: {name} contains non-finite values")
        if float(np.min(h5["rho"][...])) <= 0.0:
            raise ValueError(f"{path}: density must remain positive")
        orbit = float(_scalar(h5.attrs["orbits_evolved"]))
        cells_per_h = tuple(
            float(_scalar(h5.attrs[name]))
            for name in (
                "cells_per_H_radial",
                "cells_per_H_azimuthal",
                "cells_per_H_vertical",
            )
        )
        if not np.isfinite(orbit) or orbit <= 0.0:
            raise ValueError(f"{path}: snapshot must be evolved beyond t=0")
        if not all(np.isfinite(value) and value > 0.0 for value in cells_per_h):
            raise ValueError(f"{path}: directional cells/H metadata is invalid")
        return {
            "path": str(path),
            "shape": list(expected_shape),
            "orbitsEvolved": orbit,
            "cellsPerH": list(cells_per_h),
            "scientificLabel": BOOTSTRAP_SCIENTIFIC_LABEL,
            "simulationInitialPerturbation": initial_perturbation,
        }


def atomic_write_snapshot(path: Path, writer: Callable[[Any], None]) -> None:
    import h5py

    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    os.close(descriptor)
    temporary = Path(name)
    try:
        with h5py.File(temporary, "w") as h5:
            writer(h5)
            h5.flush()
        with temporary.open("rb") as handle:
            os.fsync(handle.fileno())
        validate_snapshot_hdf5(temporary)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def upgrade_legacy_claim_metadata(path: Path) -> bool:
    """Atomically migrate labels only; never alter evolved fields or solver data."""
    import h5py

    path = path.expanduser().resolve()
    if not path.is_file():
        return False
    with h5py.File(path, "r") as h5:
        label = str(_scalar(h5.attrs.get("scientific_label", "")))
        activity = str(_scalar(h5.attrs.get("render_activity_if_no_dissipation", "")))
    if label == BOOTSTRAP_SCIENTIFIC_LABEL and activity == AXISYMMETRIC_ACTIVITY_LABEL:
        return False
    if label != LEGACY_BOOTSTRAP_SCIENTIFIC_LABEL or activity != LEGACY_ACTIVITY_LABEL:
        return False
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".claim-v3.tmp", dir=path.parent)
    os.close(descriptor)
    temporary = Path(name)
    try:
        shutil.copy2(path, temporary)
        with h5py.File(temporary, "r+") as h5:
            h5.attrs["scientific_label"] = BOOTSTRAP_SCIENTIFIC_LABEL
            h5.attrs["render_activity_if_no_dissipation"] = AXISYMMETRIC_ACTIVITY_LABEL
            h5.flush()
        with temporary.open("rb") as handle:
            os.fsync(handle.fileno())
        validate_snapshot_hdf5(temporary)
        os.replace(temporary, path)
        return True
    finally:
        temporary.unlink(missing_ok=True)


def validated_snapshot_series(directory: Path, *, minimum: int = 5) -> list[Path]:
    snapshots = sorted(path for path in directory.glob("shearing_box_snapshot_*.h5") if path.is_file())
    if len(snapshots) < minimum:
        raise ValueError(f"{directory}: requires at least {minimum} evolved snapshots")
    rows = [validate_snapshot_hdf5(path) for path in snapshots]
    orbits = [float(row["orbitsEvolved"]) for row in rows]
    if any(right <= left for left, right in zip(orbits, orbits[1:])):
        raise ValueError(f"{directory}: evolved snapshot times are not strictly increasing")
    return snapshots


def ensure_atlas_stack(output: Path, snapshots: list[Path], python: str) -> Path:
    script_dir = Path(__file__).resolve().parent
    sys.path.insert(0, str(script_dir))
    from build_shearing_box_atlas_stack import validate_stack_manifest
    from build_shearing_box_atlas import sha256_path

    manifest = output.parent / "atlas_stack/manifest.json"
    try:
        decoded = validate_stack_manifest(manifest, minimum_frames=5)
        expected_hashes = [sha256_path(path) for path in snapshots]
        manifest_hashes = [str(frame.get("sourceSHA256", "")) for frame in decoded["frames"]]
        if manifest_hashes != expected_hashes:
            raise ValueError("atlas stack is bound to a different snapshot series")
        return manifest
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"info: rebuilding incomplete MRI atlas stack: {error}", file=sys.stderr)
    stack_command = [
        python,
        str(script_dir / "build_shearing_box_atlas_stack.py"),
        "--output-dir",
        str(manifest.parent),
        "--width",
        "512",
        "--height",
        "256",
    ]
    for snapshot in snapshots:
        stack_command.extend(["--input", str(snapshot)])
    run(stack_command, Path(__file__).resolve().parents[2])
    validate_stack_manifest(manifest, minimum_frames=5)
    return manifest


def run_completion_guards(output: Path, snapshots: list[Path], manifest: Path) -> None:
    script_dir = Path(__file__).resolve().parent
    sys.path.insert(0, str(script_dir))
    from build_shearing_box_atlas_stack import atomic_write_json, validate_stack_manifest

    primary = validate_snapshot_hdf5(output)
    digest = hashlib.sha256(str(manifest).encode("utf-8")).hexdigest()[:16]
    morphology_report = Path(f"/private/tmp/bh_mri_prepare_morphology_{digest}.json")
    morphology = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve().parents[2] / "scripts/validate_mri_bootstrap_morphology.py"),
            "--manifest",
            str(manifest),
            "--out",
            str(morphology_report),
            "--require-data",
        ],
        cwd=Path(__file__).resolve().parents[2],
    )
    preview_failures: list[str] = []
    minimum_cells_per_h = min(float(value) for value in primary["cellsPerH"])
    if len(snapshots) < 5:
        preview_failures.append("fewer than five evolved snapshots")
    if morphology.returncode != 0:
        preview_failures.append(f"morphology artifact guard failed; see {morphology_report}")
    resolution_ready = minimum_cells_per_h >= 32.0
    duration_ready = float(primary["orbitsEvolved"]) >= 20.0
    # Resolution and duration alone are not a convergence proof.  They remain
    # explicit promotion diagnostics while a trustworthy, artifact-free
    # low-cost bootstrap stays renderable in the GUI.
    scientific_promotion = False
    status = {
        "previewReady": not preview_failures,
        "scientificPromotion": scientific_promotion,
        "morphologyArtifactGuardPassed": morphology.returncode == 0,
        "minimum32CellsPerH": resolution_ready,
        "minimum20Orbits": duration_ready,
        "independentResolutionConvergenceSupplied": False,
        "arbitraryNoiseInjected": False,
        "simulationInitialPerturbation": SIMULATION_INITIAL_PERTURBATION,
        "scientificLabel": BOOTSTRAP_SCIENTIFIC_LABEL,
        "sourceActivity": "positive Maxwell-stress axisymmetric moment diagnostic max(-Bx*By,0)",
        "mappingContract": "axisymmetric-local-moments-v1",
        "globalMorphologyProvided": False,
        "temperatureIsTeff": False,
        "radiativePhotosphere": False,
    }
    manifest_data = validate_stack_manifest(manifest, minimum_frames=5)
    manifest_data["preparationStatus"] = status
    atomic_write_json(manifest, manifest_data)
    validate_stack_manifest(manifest, minimum_frames=5)
    report = {
        "passed": not preview_failures,
        "previewReady": not preview_failures,
        "scientificPromotion": scientific_promotion,
        "snapshot": str(output),
        "manifest": str(manifest),
        "minimumCellsPerH": minimum_cells_per_h,
        "orbitsEvolved": primary["orbitsEvolved"],
        "evolvedSnapshots": len(snapshots),
        "morphologyReport": str(morphology_report),
        "arbitraryNoiseInjected": False,
        "simulationInitialPerturbation": SIMULATION_INITIAL_PERTURBATION,
        "scientificLabel": BOOTSTRAP_SCIENTIFIC_LABEL,
        "radiativePhotosphere": False,
        "mappingContract": "axisymmetric-local-moments-v1",
        "globalMorphologyProvided": False,
        "temperatureIsTeff": False,
        "failures": preview_failures,
    }
    report_path = Path(f"/private/tmp/bh_mri_prepare_completion_{digest}.json")
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if preview_failures:
        for failure in preview_failures:
            print(f"error: {failure}", file=sys.stderr)
        raise SystemExit(
            "MRI artifacts were generated but preparation did not pass the completion guards; "
            f"they remain bootstrap-only. report={report_path}"
        )
    if not resolution_ready or not duration_ready:
        print(
            "warning: MRI preview is render-ready but scientificPromotion=false "
            f"(minCells/H={minimum_cells_per_h:.3g}, orbits={primary['orbitsEvolved']:.3g}); "
            f"report={report_path}",
            file=sys.stderr,
        )


def ensure_python_dependencies() -> None:
    try:
        import h5py  # noqa: F401
        import numpy  # noqa: F401
        return
    except (ImportError, ModuleNotFoundError):
        pass
    candidates = [
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
    ]
    for candidate in candidates:
        if not candidate or Path(candidate).resolve() == Path(sys.executable).resolve():
            continue
        probe = subprocess.run([candidate, "-c", "import h5py, numpy"], capture_output=True)
        if probe.returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise SystemExit("h5py and numpy are required to prepare the MRI preview dataset")


def run(command: list[str], cwd: Path) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=cwd, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="data/mri/shearing_box_snapshot.h5")
    parser.add_argument("--work-dir", default="/private/tmp/blackhole_athena_mri_preview")
    parser.add_argument("--orbits", type=float, default=12.0)
    parser.add_argument("--nx1", type=int, default=12, help="radial cells (preview; use >=32 for convergence work)")
    parser.add_argument("--nx2", type=int, default=24, help="azimuthal cells")
    parser.add_argument("--nx3", type=int, default=36, help="vertical cells")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    ensure_python_dependencies()
    import h5py
    import numpy as np

    output = Path(args.output).expanduser().resolve()
    snapshots_dir = output.parent / "snapshots"
    if output.exists() and not args.force:
        try:
            migrated = upgrade_legacy_claim_metadata(output)
            for snapshot in snapshots_dir.glob("shearing_box_snapshot_*.h5"):
                migrated = upgrade_legacy_claim_metadata(snapshot) or migrated
            if migrated:
                print("info: migrated MRI bootstrap claim metadata to axisymmetric-local-moments-v1", file=sys.stderr)
            validate_snapshot_hdf5(output)
            snapshot_paths = validated_snapshot_series(snapshots_dir, minimum=5)
            manifest = ensure_atlas_stack(output, snapshot_paths, sys.executable)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            print(f"info: existing MRI preparation is incomplete and will be rebuilt: {error}", file=sys.stderr)
        else:
            run_completion_guards(output, snapshot_paths, manifest)
            print(f"MRI preparation already valid: {output}")
            return
    work = Path(args.work_dir).expanduser().resolve()
    source = work / "athena"
    run_dir = work / "run"
    work.mkdir(parents=True, exist_ok=True)
    if not (source / ".git").exists():
        run(["git", "clone", "--depth", "1", "https://github.com/PrincetonUniversity/athena.git", str(source)], work)
    if subprocess.run(
        ["git", "cat-file", "-e", f"{ATHENA_COMMIT}^{{commit}}"], cwd=source, capture_output=True
    ).returncode != 0:
        run(["git", "fetch", "--depth", "1", "origin", ATHENA_COMMIT], source)
    run(["git", "checkout", "--detach", ATHENA_COMMIT], source)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=source, text=True).strip()
    omp_headers = [
        Path("/opt/homebrew/opt/libomp/include/omp.h"),
        Path("/usr/local/opt/libomp/include/omp.h"),
    ]
    omp_header = next((path for path in omp_headers if path.is_file()), None)
    if omp_header is not None:
        library = omp_header.parent.parent / "lib/libomp.dylib"
        archs = subprocess.run(["lipo", "-archs", str(library)], capture_output=True, text=True)
        # The selected Python can itself run under Rosetta, so `uname -m` may
        # report x86_64 even though Athena's clang emits arm64. Match libomp to
        # the compiler target that will actually link the solver.
        target = subprocess.run(["clang++", "-dumpmachine"], capture_output=True, text=True).stdout.strip()
        machine = target.split("-", 1)[0]
        if archs.returncode != 0 or machine not in archs.stdout.split():
            omp_header = None
    use_openmp = omp_header is not None
    configure = [sys.executable, "configure.py", "--prob=strat", "-b"]
    if use_openmp:
        configure.append("-omp")
        omp_prefix = omp_header.parent.parent
        configure += ["--include", str(omp_prefix / "include"), "--lib_path", str(omp_prefix / "lib")]
    configure += ["--eos=isothermal", "--cxx=clang++-apple"]
    run(configure, source)
    # Athena's Makefile does not always invalidate objects after configure flags
    # change. Clean explicitly so a previously cached serial build cannot be
    # mistaken for the OpenMP preview binary.
    run(["make", "clean"], source)
    run(["make", "-j", str(max(1, min(os.cpu_count() or 1, 8)))], source)
    shutil.rmtree(run_dir, ignore_errors=True)
    run_dir.mkdir(parents=True)
    orbital_period = 2.0 * np.pi / 0.001
    effective_orbits = max(args.orbits, 1.0)
    tlim = effective_orbits * orbital_period
    # Always produce several *evolved* frames, even for the minimum one-orbit
    # bootstrap.  The Athena VTK series includes t=0, whose zero Maxwell stress
    # is an initial condition rather than an MRI activity frame and must never
    # be smuggled into the renderer as turbulence.
    snapshot_dt = min(orbital_period, tlim / 5.0)
    snapshot_cadence_orbits = snapshot_dt / orbital_period
    if use_openmp:
        os.environ.setdefault("OMP_NUM_THREADS", str(max(1, min(os.cpu_count() or 1, 8))))
    run([
        str(source / "bin/athena"), "-i", str(source / "inputs/mhd/athinput.strat"), "-d", str(run_dir),
        "output1/dt=1e99", f"output2/dt={orbital_period}", "output3/file_type=vtk", f"output3/dt={snapshot_dt}",
        f"time/tlim={tlim}", "time/ncycle_out=2000",
        f"mesh/nx1={max(args.nx1, 8)}", f"mesh/nx2={max(args.nx2, 16)}", f"mesh/nx3={max(args.nx3, 24)}",
        f"meshblock/nx1={max(args.nx1, 8)}", f"meshblock/nx2={max(args.nx2, 16)}", f"meshblock/nx3={max(args.nx3, 24)}",
    ], source)
    vtk_files = sorted(run_dir.glob("Strat.block0.out3.*.vtk"))
    if not vtk_files:
        raise SystemExit("Athena++ did not produce the expected VTK snapshot")
    sys.path.insert(0, str(source / "vis/python"))
    import athena_read  # type: ignore

    def write_snapshot(vtk: Path, target: Path, orbit: float) -> None:
        xedge, yedge, zedge, fields = athena_read.vtk(str(vtk))
        velocity = np.asarray(fields["vel"])
        magnetic = np.asarray(fields["Bcc"])

        def xyz(field: np.ndarray) -> np.ndarray:
            return np.transpose(np.asarray(field), (2, 1, 0))

        # Athena's strat fixture uses H=1 in these code coordinates.  Record
        # the actual directional sampling instead of a prose-only resolution
        # label: the long y/z domains can have many cells while still having
        # only a few cells per scale height.  Scientific promotion gates must
        # consume these numeric values and may not infer fidelity from the
        # total cell count.
        scale_height_code = 1.0
        spans = (
            float(xedge[-1] - xedge[0]),
            float(yedge[-1] - yedge[0]),
            float(zedge[-1] - zedge[0]),
        )
        shape_xyz = tuple(int(value) for value in xyz(fields["rho"]).shape)
        cells_per_h = tuple(
            shape_xyz[index] * scale_height_code / max(spans[index], 1.0e-30)
            for index in range(3)
        )

        def populate(h5: Any) -> None:
            h5.create_dataset("x", data=0.5 * (xedge[:-1] + xedge[1:]))
            h5.create_dataset("y", data=0.5 * (yedge[:-1] + yedge[1:]))
            h5.create_dataset("z", data=0.5 * (zedge[:-1] + zedge[1:]))
            h5.create_dataset("rho", data=xyz(fields["rho"]), compression="gzip")
            for index, name in enumerate(("vx", "vy", "vz")):
                h5.create_dataset(name, data=xyz(velocity[..., index]), compression="gzip")
            for index, name in enumerate(("Bx", "By", "Bz")):
                h5.create_dataset(name, data=xyz(magnetic[..., index]), compression="gzip")
            h5.attrs["snapshot_schema_version"] = SNAPSHOT_SCHEMA_VERSION
            h5.attrs["snapshot_model"] = SNAPSHOT_MODEL
            h5.attrs["code"] = "Athena++"
            h5.attrs["code_repository"] = "https://github.com/PrincetonUniversity/athena"
            h5.attrs["code_commit"] = commit
            h5.attrs["problem"] = "stratified 3D shearing sheet (strat.cpp)"
            h5.attrs["reference"] = "Stone, Hawley, Gammie & Balbus 1996; Hawley & Balbus 1992"
            h5.attrs["field_topology"] = "zero-net vertical flux"
            h5.attrs["beta"] = 100.0
            h5.attrs["orbits_evolved"] = orbit
            h5.attrs["resolution"] = f"{max(args.nx1, 8)}x{max(args.nx2, 16)}x{max(args.nx3, 24)}"
            h5.attrs["scale_height_code"] = scale_height_code
            h5.attrs["domain_extent_H"] = spans
            h5.attrs["cells_per_H_radial"] = cells_per_h[0]
            h5.attrs["cells_per_H_azimuthal"] = cells_per_h[1]
            h5.attrs["cells_per_H_vertical"] = cells_per_h[2]
            h5.attrs["cells_per_H"] = "under-resolved preview bootstrap; use numeric directional attributes"
            h5.attrs["snapshot_cadence_orbits"] = snapshot_cadence_orbits
            h5.attrs["equation_of_state"] = "isothermal"
            h5.attrs["radiation_enabled"] = False
            h5.attrs["energy_equation_enabled"] = False
            h5.attrs["opacity_code_unit"] = 1.0
            h5.attrs["tau_surface_interpretation"] = "code-unit tau~1 proxy; not radiative photosphere"
            h5.attrs["explicit_dissipation_output"] = False
            h5.attrs["render_activity_if_no_dissipation"] = AXISYMMETRIC_ACTIVITY_LABEL
            h5.attrs["scientific_status"] = "real MHD solve; preview/bootstrap only, not paper-grade validation data"
            h5.attrs["scientific_label"] = BOOTSTRAP_SCIENTIFIC_LABEL
            h5.attrs["source_vtk"] = vtk.name
            h5.attrs["simulation_initial_perturbation"] = json.dumps(
                SIMULATION_INITIAL_PERTURBATION,
                sort_keys=True,
                separators=(",", ":"),
            )
            h5.attrs["arbitrary_noise_injected"] = False

        atomic_write_snapshot(target, populate)

    snapshots_dir.mkdir(parents=True, exist_ok=True)
    evolved_vtks = vtk_files[1:]
    if len(evolved_vtks) < 5:
        raise SystemExit("Athena++ produced fewer than five evolved MRI snapshots")
    selected_vtks = evolved_vtks[-5:]
    snapshot_paths: list[Path] = []
    for index, vtk in enumerate(selected_vtks):
        vtk_index = len(vtk_files) - len(selected_vtks) + index
        orbit = float(vtk_index) * snapshot_cadence_orbits
        target = snapshots_dir / f"shearing_box_snapshot_{index:04d}.h5"
        write_snapshot(vtk, target, orbit)
        snapshot_paths.append(target)
    write_snapshot(vtk_files[-1], output, effective_orbits)
    snapshot_paths = validated_snapshot_series(snapshots_dir, minimum=5)
    manifest = ensure_atlas_stack(output, snapshot_paths, sys.executable)
    run_completion_guards(output, snapshot_paths, manifest)
    print(f"Prepared real Athena++ MRI preview snapshot: {output}")
    print(f"Prepared temporal MRI atlas stack: {manifest}")
    print(f"Scientific status: {BOOTSTRAP_SCIENTIFIC_LABEL}; scientificPromotion=false")


if __name__ == "__main__":
    main()
