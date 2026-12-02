#!/usr/bin/env python3
"""Audit whether an MRI shearing-box dataset supports scientific source claims.

The local-box renderer is useful before this gate passes, but only as a
data-backed structural visualization on an analytic disk.  This audit keeps
three claims separate:

* software plumbing (HDF5 -> atlas -> renderer),
* converged local MRI statistics, and
* a radiative photospheric brightness source.

A local shearing box can never by itself promote a global-disk claim.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def ensure_dependencies() -> None:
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
        if subprocess.run(
            [candidate, "-c", "import h5py,numpy"], capture_output=True
        ).returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise SystemExit("h5py and numpy are required")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", default="data/mri/shearing_box_snapshot.h5")
    parser.add_argument("--snapshot-dir", default="data/mri/snapshots")
    parser.add_argument("--atlas-manifest", default="data/mri/atlas_stack/manifest.json")
    parser.add_argument("--out", default="/private/tmp/bh_mri_scientific_promotion.json")
    parser.add_argument("--require-promotion", action="store_true")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def scalar(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if hasattr(value, "item"):
        try:
            return value.item()
        except ValueError:
            return [scalar(item) for item in value]
    if hasattr(value, "tolist"):
        return value.tolist()
    return value


def coordinate_cells_per_h(h5: Any, axis: str, n: int, scale_height: float) -> float:
    values = h5[axis][...]
    if values.ndim != 1 or values.size != n or n < 2:
        return math.nan
    spacing = float(abs(values[-1] - values[0]) / (n - 1))
    return scale_height / spacing if spacing > 0.0 else math.nan


def inspect_snapshot(path: Path) -> dict[str, Any]:
    import h5py
    import numpy as np

    with h5py.File(path, "r") as h5:
        attrs = {str(key): scalar(value) for key, value in h5.attrs.items()}
        datasets = sorted(str(key) for key in h5.keys())
        shape = None
        for key in ("rho", "density"):
            if key in h5:
                shape = tuple(int(value) for value in h5[key].shape)
                break
        if shape is None or len(shape) != 3:
            raise ValueError(f"{path}: a 3D rho/density dataset is required")
        scale_height = float(attrs.get("scale_height_code", 1.0))
        cph = []
        attr_names = (
            "cells_per_H_radial",
            "cells_per_H_azimuthal",
            "cells_per_H_vertical",
        )
        for index, (axis, attr_name) in enumerate(zip(("x", "y", "z"), attr_names)):
            value = attrs.get(attr_name)
            if value is None:
                value = coordinate_cells_per_h(h5, axis, shape[index], scale_height)
            cph.append(float(value))

        dissipation_names = {
            "dissipation_tau1",
            "dissipation",
            "heating",
            "qplus",
            "Qplus",
        }
        tau_names = {"optical_depth", "tau", "tau_es"}
        explicit_dissipation = any(name in h5 for name in dissipation_names)
        explicit_tau = any(name in h5 for name in tau_names)
        stress_mean = math.nan
        if "Bx" in h5 and "By" in h5:
            stress = np.maximum(-np.asarray(h5["Bx"], dtype=np.float64)
                                * np.asarray(h5["By"], dtype=np.float64), 0.0)
            stress_mean = float(np.mean(stress))
    return {
        "path": str(path),
        "sha256": sha256(path),
        "attrs": attrs,
        "datasets": datasets,
        "shape": list(shape),
        "cellsPerH": {"radial": cph[0], "azimuthal": cph[1], "vertical": cph[2]},
        "minCellsPerH": min(cph),
        "explicitDissipation": explicit_dissipation,
        "explicitOpticalDepth": explicit_tau,
        "positiveMaxwellStressMean": stress_mean,
    }


def main() -> None:
    ensure_dependencies()
    args = parse_args()
    root = Path(__file__).resolve().parents[1]

    def resolve(value: str) -> Path:
        path = Path(value).expanduser()
        return path if path.is_absolute() else (root / path).resolve()

    snapshot_path = resolve(args.snapshot)
    snapshot_dir = resolve(args.snapshot_dir)
    manifest_path = resolve(args.atlas_manifest)
    if not snapshot_path.is_file():
        raise SystemExit(f"missing MRI snapshot: {snapshot_path}")

    primary = inspect_snapshot(snapshot_path)
    series_paths = sorted(
        path for path in snapshot_dir.glob("*.h5") if path.is_file()
    ) if snapshot_dir.is_dir() else []
    series = [inspect_snapshot(path) for path in series_paths]
    orbits = sorted(
        float(row["attrs"]["orbits_evolved"])
        for row in series
        if "orbits_evolved" in row["attrs"]
    )
    cadences = [right - left for left, right in zip(orbits, orbits[1:])]
    span = (orbits[-1] - orbits[0]) if len(orbits) >= 2 else 0.0
    max_cadence = max(cadences) if cadences else math.inf

    atlas_ok = False
    atlas_frames = 0
    atlas_reason = "manifest missing"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        frames = manifest.get("frames", [])
        atlas_frames = len(frames) if isinstance(frames, list) else 0
        atlas_ok = (
            manifest.get("model") == "mri-shearing-box-disk-v1"
            and atlas_frames > 0
            and all(
                (manifest_path.parent / str(frame.get("path", ""))).is_file()
                for frame in frames
            )
        )
        atlas_reason = "ready" if atlas_ok else "invalid model or missing frame"

    attrs = primary["attrs"]
    real_solver = (
        attrs.get("code") == "Athena++"
        and bool(str(attrs.get("code_commit", "")))
        and str(attrs.get("code_repository", "")).startswith("https://")
    )
    min_cph = float(primary["minCellsPerH"])
    resolution_ok = math.isfinite(min_cph) and min_cph >= 32.0
    saturated_duration_ok = float(attrs.get("orbits_evolved", 0.0)) >= 20.0
    cadence_ok = len(series) >= 11 and span >= 1.0 and max_cadence <= 0.1 + 1.0e-9
    explicit_dissipation = bool(primary["explicitDissipation"])
    explicit_tau = bool(primary["explicitOpticalDepth"])
    energy_or_radiation = bool(attrs.get("energy_equation_enabled", False)) or bool(
        attrs.get("radiation_enabled", False)
    )
    # A single resolution cannot establish convergence even if it is fine.
    resolution_sweep_supplied = False

    local_gates = {
        "realSolverAndPinnedRevision": real_solver,
        "directionalResolutionAtLeast32CellsPerH": resolution_ok,
        "evolvedAtLeast20Orbits": saturated_duration_ok,
        "atLeast11SamplesOverOneOrbitAtCadence0p1OrBetter": cadence_ok,
        "independentResolutionSweepSupplied": resolution_sweep_supplied,
    }
    radiative_gates = {
        **local_gates,
        "explicitDissipationRatherThanMaxwellStressProxy": explicit_dissipation,
        "explicitOpticalDepthSurface": explicit_tau,
        "energyOrRadiationPhysicsEnabled": energy_or_radiation,
    }
    local_promoted = all(local_gates.values())
    radiative_promoted = all(radiative_gates.values())
    report = {
        "auditExecuted": True,
        "softwarePathReady": atlas_ok,
        "localMRIStatisticsPromotionPassed": local_promoted,
        "radiativeBrightnessSourcePromotionPassed": radiative_promoted,
        "globalDiskPromotionPassed": False,
        "claimBoundaries": {
            "allowedNow": "data-backed local-box structural visualization on an analytic disk",
            "forbidden": [
                "global GRMHD disk",
                "converged MRI morphology" if not local_promoted else "unbenchmarked global morphology",
                "physical photospheric emissivity" if not radiative_promoted else "unbenchmarked global emissivity",
            ],
        },
        "primarySnapshot": primary,
        "timeSeries": {
            "paths": [row["path"] for row in series],
            "orbitSamples": orbits,
            "spanOrbits": span,
            "maxCadenceOrbits": max_cadence if math.isfinite(max_cadence) else None,
        },
        "atlas": {
            "manifest": str(manifest_path),
            "frames": atlas_frames,
            "status": atlas_reason,
        },
        "localMRIGates": local_gates,
        "radiativeSourceGates": radiative_gates,
        "notes": [
            "The 32 cells/H threshold is this project's declared minimum gate, not a universal convergence proof.",
            "Passing it still requires an actual multi-resolution statistical convergence study.",
            "A local shearing box contains no measured disk-wide phase relation or global radial dynamics.",
        ],
    }
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({
        "auditExecuted": True,
        "softwarePathReady": atlas_ok,
        "localMRIStatisticsPromotionPassed": local_promoted,
        "radiativeBrightnessSourcePromotionPassed": radiative_promoted,
        "globalDiskPromotionPassed": False,
        "minCellsPerH": min_cph,
        "seriesSamples": len(series),
        "seriesSpanOrbits": span,
    }, indent=2, sort_keys=True))
    print(f"report={out}")
    if args.require_promotion and not radiative_promoted:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
