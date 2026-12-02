#!/usr/bin/env python3
"""Fail-closed NT-1 observer-spectrum benchmark against HEASARC KERRBB.

The default mode prepares the pinned KERRBB side and the independent unit
fixtures only.  It deliberately cannot report an NT-1 pass.  Production mode
requires hashes for a frozen Release executable and metallib, traces the real
64-byte collision route at three nested screen/integrator/distance/energy
levels, and compares absolute observer-frame photon spectra.

The comparison is intentionally narrow: zero inner torque, no returning
radiation, a color-corrected Page--Thorne surface, and the flux-normalized
linear limb law ``0.5 + 0.75 mu``.  KERRBB has no exposed outer-radius
parameter.  Therefore its unmatched outer tail is bounded independently and
is allowed into the score only when that upper bound fits inside a reserved
fraction of both numeric tolerances.  No fitted normalization or post-hoc
spectral correction is permitted.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

if "--xspec-worker" in sys.argv:
    # The pinned arm64 PyXspec environment intentionally contains NumPy but
    # not h5py.  The isolated worker never touches HDF5, so do not re-exec it
    # into the host (Rosetta/x86_64) analysis Python and thereby break the
    # architecture-matched _pymXspec extension.
    import numpy as np
else:
    try:
        import h5py
        import numpy as np
    except (ImportError, ModuleNotFoundError):
        for candidate in (
            os.environ.get("BH_PYTHON", ""),
            str(Path.home() / "opt/anaconda3/bin/python3"),
            "/opt/homebrew/bin/python3",
            "/usr/local/bin/python3",
        ):
            if not candidate or Path(candidate).resolve() == Path(sys.executable).resolve():
                continue
            if subprocess.run(
                [candidate, "-c", "import h5py,numpy"], capture_output=True
            ).returncode == 0:
                os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
        raise


ROOT = Path(__file__).resolve().parents[1]
RUN_PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"
SPECTRAL_CONVERTER = ROOT / "Blackhole" / "scripts" / "collisions_to_spectral_hdf5.py"
XSPEC_PREPARER = ROOT / "scripts" / "prepare_pinned_xspec_reference.py"
DEFAULT_OUT = Path("/private/tmp/bh_nt1_matched_observer_spectrum")
DEFAULT_XSPEC_PREFIX = Path(
    os.environ.get("BH_XSPEC_PREFIX", "/private/tmp/xspec-heasarc-env")
)

PLANCK = 6.62607015e-34
LIGHT = 299_792_458.0
BOLTZMANN = 1.380649e-23
GRAVITATIONAL = 6.67430e-11
SIGMA_SB = 5.670374419e-8
KAPPA_ES = 0.04
SOLAR_MASS_KG = 1.98847e30
KPC_M = 3.0856775814913673e19
KEV_J = 1.602176634e-16

MASS_SOLAR = 10.0
MASS_KG = MASS_SOLAR * SOLAR_MASS_KG
TARGET_DISTANCE_KPC = 10.0
TARGET_DISTANCE_M = TARGET_DISTANCE_KPC * KPC_M
MDOT_EDD = 0.1
RADIATIVE_EFFICIENCY_PARAMETER = 0.1
F_COL = 1.7
OUTER_RADIUS_RS = 2048.0
OUTER_RADIUS_M = 2.0 * OUTER_RADIUS_RS
TAIL_START_M = 0.8 * OUTER_RADIUS_M
ENERGY_MIN_KEV = 0.3
ENERGY_MAX_KEV = 10.0

PER_BIN_LIMIT = 0.01
INTEGRATED_LIMIT = 0.005
TAIL_PER_BIN_BUDGET = 0.002
TAIL_INTEGRATED_BUDGET = 0.001
REFERENCE_SIGNIFICANCE_FLOOR = 1.0e-6
NEAR_ZERO_ABS_PEAK_LIMIT = 1.0e-8
PRODUCTION_FLOAT_INPUT_FLOOR_REL = 5.0e-6
ORDER_DENOMINATOR_MIN_REL = 1.0e-3
TAIL_NUMERIC_MAX_M = 1.0e9
BIN_QUADRATURE_ORDERS = (2, 4)
BIN_QUADRATURE_SIGNIFICANT_REL_LIMIT = 5.0e-6
BIN_QUADRATURE_NEAR_ZERO_PEAK_LIMIT = 5.0e-10
BIN_QUADRATURE_INTEGRATED_REL_LIMIT = 1.0e-7

EXPECTED_XSPEC_HASHES = {
    "xspec": "c540f0d6be410b94dfaafd7a85734ccef036bac70563c146617dd6bc61cdf80e",
    "kerrbb.fits": "4e80001e7f1866592e267ad3a16546f0d2b34ab7d799467249015c2e14b7d799",
    "libXSFunctions.dylib": "2f2fc496718c6a629826bedb86f7f11c72cc93229843545abd61412ae34e81b6",
}

COLLISION_DTYPE = np.dtype(
    [
        ("hit", "<u4"),
        ("ct", "<f4"),
        ("temperature", "<f4"),
        ("terminal_status", "<u4"),
        ("v_disk", "<f4", (4,)),
        ("direct_world", "<f4", (4,)),
        ("noise", "<f4"),
        ("emit_r_norm", "<f4"),
        ("emit_phi", "<f4"),
        ("emit_z_norm", "<f4"),
    ]
)


@dataclass(frozen=True)
class Case:
    name: str
    spin: float
    inclination_deg: float
    metric: str
    observer_frame: str


@dataclass(frozen=True)
class Level:
    name: str
    resolution: int
    observer_radius_m: float
    h_delta_lambda_over_m: float
    kerr_tolerance: float
    max_steps: int
    energy_bins: int


@dataclass(frozen=True)
class ScreenLayer:
    name: str
    half_span_m: float
    exclude_inner_half_span_m: float


CASES = (
    Case("schwarzschild_i45", 0.0, 45.0, "schwarzschild", "static"),
    Case("kerr_a09_i45", 0.9, 45.0, "kerr", "zamo"),
)

LEVELS = (
    # The current Metal Kerr RHS forms (Sigma*Delta)^2 in binary32.  Its
    # asymptotic r^8 intermediate overflows above roughly 65536 M even though
    # the final derivative is finite.  Keep this pre-production comparison on
    # a finite-safe geometric distance ladder; a stable-algebra RHS is required
    # before extending the observer farther out.
    Level("L0", 128, 10_000.0, 100.0, 2.0e-4, 12_000, 96),
    Level("L1", 256, 20_000.0, 50.0, 5.0e-5, 16_000, 192),
    Level("L2", 512, 40_000.0, 25.0, 1.25e-5, 24_000, 384),
)

# Every level is a composite midpoint quadrature.  The narrower screen
# replaces, rather than adds to, the same angular rectangle in the wider one.
# Ratios and even resolutions make every replacement boundary a pixel edge.
LAYERS = (
    ScreenLayer("wide", 4096.0, 256.0),
    ScreenLayer("inner", 256.0, 32.0),
    ScreenLayer("core", 32.0, 0.0),
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{path.name}.partial-{os.getpid()}")
    partial.write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(partial, path)


def json_sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def command_output(command: list[str]) -> str:
    completed = subprocess.run(command, text=True, capture_output=True, cwd=str(ROOT))
    if completed.returncode != 0:
        raise RuntimeError(
            f"provenance command failed ({completed.returncode}): {command}\n"
            f"{completed.stdout}{completed.stderr}"
        )
    return completed.stdout.strip()


def worktree_provenance() -> dict[str, Any]:
    head = command_output(["git", "rev-parse", "HEAD"])
    diff = subprocess.run(
        ["git", "diff", "--binary", "HEAD"], cwd=str(ROOT), capture_output=True
    )
    if diff.returncode != 0:
        raise RuntimeError("cannot freeze the tracked worktree diff")
    untracked_raw = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"],
        cwd=str(ROOT),
        capture_output=True,
    )
    if untracked_raw.returncode != 0:
        raise RuntimeError("cannot enumerate untracked worktree files")
    untracked: list[dict[str, Any]] = []
    for raw in untracked_raw.stdout.split(b"\0"):
        if not raw:
            continue
        relative = raw.decode("utf-8", errors="strict")
        path = ROOT / relative
        if not path.is_file():
            raise RuntimeError(f"untracked provenance member is not a file: {relative}")
        untracked.append(
            {"path": relative, "bytes": path.stat().st_size, "sha256": sha256(path)}
        )
    snapshot = {
        "projectCommit": head,
        "trackedDiffSHA256": hashlib.sha256(diff.stdout).hexdigest(),
        "trackedDiffBytes": len(diff.stdout),
        "untrackedFiles": untracked,
        "untrackedManifestSHA256": json_sha256(untracked),
    }
    snapshot["snapshotSHA256"] = json_sha256(snapshot)
    return snapshot


def host_toolchain_provenance() -> dict[str, Any]:
    return {
        "machine": platform.machine(),
        "platform": platform.platform(),
        "pythonExecutable": str(Path(sys.executable).resolve()),
        "pythonVersion": platform.python_version(),
        "xcodebuildVersion": command_output(["xcodebuild", "-version"]).splitlines(),
        "swiftVersion": command_output(["xcrun", "swift", "--version"]).splitlines(),
        "metalCompilerVersion": command_output(["xcrun", "metal", "--version"]).splitlines(),
    }


def load_converter() -> Any:
    spec = importlib.util.spec_from_file_location(
        "bh_collisions_to_spectral_hdf5_nt1", SPECTRAL_CONVERTER
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot import collisions_to_spectral_hdf5.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_xspec_preparer() -> Any:
    spec = importlib.util.spec_from_file_location(
        "bh_prepare_pinned_xspec_reference_nt1", XSPEC_PREPARER
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot import prepare_pinned_xspec_reference.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def xspec_paths(prefix: Path) -> dict[str, Path]:
    headas = prefix / "heasoft"
    return {
        "python": prefix / "bin" / "python",
        "xspec": headas / "bin" / "xspec",
        "kerrbb.fits": headas / "spectral" / "modelData" / "kerrbb.fits",
        "libXSFunctions.dylib": headas / "lib" / "libXSFunctions.dylib",
        "help": headas / "spectral" / "help" / "html" / "XSmodelKerrbb.html",
    }


def xspec_environment(prefix: Path) -> dict[str, str]:
    headas = prefix / "heasoft"
    env = os.environ.copy()
    env.update(
        {
            "HEADAS": str(headas),
            "PATH": f"{headas / 'bin'}:{prefix / 'bin'}:{env.get('PATH', '')}",
            "PYTHONPATH": f"{headas / 'lib/python'}:{env.get('PYTHONPATH', '')}",
            "DYLD_LIBRARY_PATH": f"{headas / 'lib'}:{prefix / 'lib'}:{env.get('DYLD_LIBRARY_PATH', '')}",
            "LD_LIBRARY_PATH": str(headas / "lib"),
            "LHEA_HELP": str(headas / "help"),
            "PGPLOT_FONT": str(headas / "lib/grfont.dat"),
            "PGPLOT_RGB": str(headas / "lib/rgb.txt"),
            "PFILES": f"{Path.home() / 'pfiles'};{headas / 'syspfiles'}",
        }
    )
    return env


def production_mdot_kg_s(rs_m: float) -> float:
    """Exact convention used by the production thin-temperature prefactor."""
    return (
        (MDOT_EDD / RADIATIVE_EFFICIENCY_PARAMETER)
        * 2.0
        * math.pi
        * rs_m
        * LIGHT
        / KAPPA_ES
    )


def make_reference_request() -> dict[str, Any]:
    rs_m = 2.0 * GRAVITATIONAL * MASS_KG / LIGHT**2
    mdot_1e18_g_s = production_mdot_kg_s(rs_m) / 1.0e15
    return {
        "schema": "nt1_kerrbb_reference_request_v1",
        "energyRangeKeV": [ENERGY_MIN_KEV, ENERGY_MAX_KEV],
        "levels": [asdict(level) for level in LEVELS],
        "cases": [asdict(case) for case in CASES],
        "parameters": {
            "innerTorqueEta": 0.0,
            "massSolar": MASS_SOLAR,
            "mdot1e18GramPerSecond": mdot_1e18_g_s,
            "distanceKpc": TARGET_DISTANCE_KPC,
            "fCol": F_COL,
            "returningRadiationFlag": 0.0,
            "limbDarkeningFlag": 1.0,
            "normalization": 1.0,
        },
    }


def xspec_worker(request_path: Path, output_path: Path) -> int:
    from xspec import AllData, AllModels, Model, Plot, Xset

    request = json.loads(request_path.read_text(encoding="utf-8"))
    params = request["parameters"]
    Xset.chatter = 0
    Plot.device = "/null"
    Plot.xAxis = "keV"
    rows: dict[str, Any] = {}
    for case in request["cases"]:
        case_rows: dict[str, Any] = {}
        for level in request["levels"]:
            AllModels.clear()
            AllData.clear()
            AllData.dummyrsp(
                request["energyRangeKeV"][0],
                request["energyRangeKeV"][1],
                int(level["energy_bins"]),
                "log",
            )
            model = Model("kerrbb")
            # HEASARC ordering: eta, a, i, M, Mdot[1e18 g/s], D[kpc],
            # f_col, rflag, lflag, normalization.
            model.setPars(
                {
                    1: params["innerTorqueEta"],
                    2: case["spin"],
                    3: case["inclination_deg"],
                    4: params["massSolar"],
                    5: params["mdot1e18GramPerSecond"],
                    6: params["distanceKpc"],
                    7: params["fCol"],
                    8: params["returningRadiationFlag"],
                    9: params["limbDarkeningFlag"],
                    10: params["normalization"],
                }
            )
            Plot("model")
            labels = list(Plot.labels())
            energy = np.asarray(Plot.x(), dtype=np.float64)
            error = np.asarray(Plot.xErr(), dtype=np.float64)
            photon = np.asarray(Plot.model(), dtype=np.float64)
            if labels[1] != "Photons cm$^{-2}$ s$^{-1}$ keV$^{-1}$":
                raise RuntimeError(f"unexpected XSPEC model axis: {labels}")
            if not (
                energy.size == int(level["energy_bins"])
                and np.all(np.isfinite(photon))
                and np.all(photon > 0.0)
                and np.all(np.diff(energy) > 0.0)
                and np.all(error > 0.0)
            ):
                raise RuntimeError("KERRBB returned an invalid spectral grid")
            low = energy - error
            high = energy + error
            edge_scale = max(float(np.max(high)), 1.0)
            if not (
                np.all(low > 0.0)
                and np.all(high > low)
                and np.max(np.abs(low[1:] - high[:-1]))
                <= 4.0e-13 * edge_scale
                and np.max(np.abs(energy - 0.5 * (low + high)))
                <= 4.0e-15 * edge_scale
            ):
                raise RuntimeError("XSPEC response-bin edges are not contiguous midpoints")
            case_rows[level["name"]] = {
                "energyKeV": energy.tolist(),
                "energyHalfWidthKeV": error.tolist(),
                "energyLowKeV": low.tolist(),
                "energyHighKeV": high.tolist(),
                "photonFluxPerCm2SKeV": photon.tolist(),
                "photonObservable": (
                    "XSPEC additive-model photons integrated over each dummy-response "
                    "bin and divided by that bin's keV width"
                ),
                "axisLabels": labels,
                "parameters": [float(model(index).values[0]) for index in range(1, 11)],
            }
        rows[case["name"]] = case_rows
    report = {
        "schema": "nt1_kerrbb_reference_v1",
        "xspecVersion": Xset.version[1],
        "request": request,
        "cases": rows,
    }
    write_json(output_path, report)
    return 0


def run_kerrbb_reference(prefix: Path, out_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    preparer = load_xspec_preparer()
    if EXPECTED_XSPEC_HASHES != preparer.EXPECTED_HASHES:
        raise RuntimeError("benchmark and environment-preparation XSPEC pins differ")
    paths = xspec_paths(prefix)
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        raise RuntimeError(f"pinned XSPEC/KERRBB files missing: {missing}")
    actual_hashes = {name: sha256(paths[name]) for name in EXPECTED_XSPEC_HASHES}
    core_paths = preparer.xspec_core_paths(prefix)
    missing_core = [str(path) for path in core_paths.values() if not path.is_file()]
    if missing_core:
        raise RuntimeError(f"pinned PyXspec/XSPEC core files missing: {missing_core}")
    actual_core_hashes = {name: sha256(path) for name, path in core_paths.items()}
    pins_exact = (
        actual_hashes == EXPECTED_XSPEC_HASHES
        and actual_core_hashes == preparer.EXPECTED_CORE_HASHES
    )
    if not pins_exact:
        raise RuntimeError(
            "XSPEC/KERRBB pin mismatch: "
            f"artifacts={actual_hashes}, core={actual_core_hashes}"
        )
    packages = preparer.conda_package_manifest(prefix)
    package_names = {str(row["name"]) for row in packages}
    if "xspec-data" in package_names:
        raise RuntimeError("xspec-data must be absent from the KERRBB-only reference")
    request = make_reference_request()
    request_path = out_dir / "kerrbb_request.json"
    output_path = out_dir / "kerrbb_reference.json"
    write_json(request_path, request)
    command = [
        str(paths["python"]),
        str(Path(__file__).resolve()),
        "--xspec-worker",
        "--worker-request",
        str(request_path),
        "--worker-output",
        str(output_path),
    ]
    completed = subprocess.run(
        command,
        cwd=str(ROOT),
        env=xspec_environment(prefix),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    (out_dir / "kerrbb_worker.log").write_text(completed.stdout, encoding="utf-8")
    if completed.returncode != 0:
        raise RuntimeError(f"KERRBB worker failed; see {out_dir / 'kerrbb_worker.log'}")
    reference = json.loads(output_path.read_text(encoding="utf-8"))
    provenance = {
        "pinsExact": pins_exact,
        "paths": {name: str(path) for name, path in paths.items()},
        "sha256": actual_hashes,
        "expectedSHA256": EXPECTED_XSPEC_HASHES,
        "pyXspecCoreSHA256": actual_core_hashes,
        "expectedPyXspecCoreSHA256": preparer.EXPECTED_CORE_HASHES,
        "condaPackageManifest": packages,
        "condaPackageManifestSHA256": preparer.json_sha256(packages),
        "xspecDataPackageInstalled": "xspec-data" in package_names,
        "xspecDataPackageAbsenceVerified": "xspec-data" not in package_names,
        "host": preparer.host_report(core_paths),
        "requestSHA256": sha256(request_path),
        "referenceSHA256": sha256(output_path),
        "workerLogSHA256": sha256(out_dir / "kerrbb_worker.log"),
        "officialKerrbbHelpSHA256": sha256(paths["help"]),
        "workerCommand": command,
        "workerCommandSHA256": json_sha256(command),
        "preparationScript": str(XSPEC_PREPARER),
        "preparationScriptSHA256": sha256(XSPEC_PREPARER),
        "binaryPackageBuildCompilerIdentityDisclosed": False,
        "compilerRuntimePackages": [
            row for row in packages
            if row["name"] in {"libgcc", "libgfortran5", "libcxx"}
        ],
        "internalTransferGridRefinementExposed": False,
        "internalTransferErrorBoundAvailable": False,
    }
    return reference, provenance


def planck_lambda(wavelength_m: np.ndarray, temperature_k: float) -> np.ndarray:
    x = PLANCK * LIGHT / (wavelength_m * BOLTZMANN * temperature_k)
    return 2.0 * PLANCK * LIGHT**2 / (wavelength_m**5 * np.expm1(x))


def lambda_radiance_to_photon_flux(
    radiance_lambda: np.ndarray, energy_kev: np.ndarray
) -> np.ndarray:
    energy_j = energy_kev * KEV_J
    d_lambda_d_kev = PLANCK * LIGHT * KEV_J / energy_j**2
    energy_flux_per_kev = radiance_lambda * d_lambda_d_kev
    return energy_flux_per_kev / energy_j * 1.0e-4


def spectral_bin_edges(reference_row: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    energy = np.asarray(reference_row["energyKeV"], dtype=np.float64)
    half = np.asarray(reference_row["energyHalfWidthKeV"], dtype=np.float64)
    low = energy - half
    high = energy + half
    scale = max(float(np.max(high)), 1.0)
    if not (
        energy.ndim == 1
        and energy.size > 0
        and np.all(np.isfinite(low))
        and np.all(np.isfinite(high))
        and np.all(low > 0.0)
        and np.all(high > low)
        and np.max(np.abs(low[1:] - high[:-1])) <= 4.0e-13 * scale
    ):
        raise RuntimeError("KERRBB response bins are not a positive contiguous grid")
    return low, high


def photon_planck_per_kev(
    energy_kev: np.ndarray, observed_temperature_k: np.ndarray
) -> np.ndarray:
    """Observer-frame Planck photon radiance per cm^2 s sr keV."""
    energy_j = np.asarray(energy_kev, dtype=np.float64)[None, :] * KEV_J
    temperature = np.asarray(observed_temperature_k, dtype=np.float64)[:, None]
    exponent = energy_j / (BOLTZMANN * temperature)
    inverse_bose = np.empty_like(exponent)
    direct = exponent < 50.0
    inverse_bose[direct] = 1.0 / np.expm1(exponent[direct])
    exp_negative = np.exp(-exponent[~direct])
    inverse_bose[~direct] = exp_negative / (1.0 - exp_negative)
    # 2 E^2/(h^3 c^2) is photon radiance per joule and per square metre.
    # KEV_J converts J^-1 to keV^-1, and the single 1e-4 converts m^-2 to
    # cm^-2.  There is no second area or energy conversion in this observable.
    return (
        2.0
        * energy_j**2
        / (PLANCK**3 * LIGHT**2)
        * KEV_J
        * 1.0e-4
        * inverse_bose
    )


def gauss_legendre_mixture_bin_average(
    observed_temperature_k: np.ndarray,
    angular_weight_sr: np.ndarray,
    low_kev: np.ndarray,
    high_kev: np.ndarray,
    order: int,
) -> np.ndarray:
    """Integrate the positive Planck mixture over each XSPEC response bin."""
    if order not in BIN_QUADRATURE_ORDERS and order != 8:
        raise ValueError(f"undeclared spectral bin quadrature order: {order}")
    temperature = np.asarray(observed_temperature_k, dtype=np.float64).reshape(-1)
    angular_weight = np.asarray(angular_weight_sr, dtype=np.float64).reshape(-1)
    if temperature.size != angular_weight.size or temperature.size == 0:
        raise RuntimeError("spectral quadrature requires matched nonempty source samples")
    if (
        np.any(~np.isfinite(temperature))
        or np.any(temperature <= 0.0)
        or np.any(~np.isfinite(angular_weight))
        or np.any(angular_weight < 0.0)
    ):
        raise RuntimeError("invalid temperature/angular-weight mixture")
    midpoint = 0.5 * (low_kev + high_kev)
    half_width = 0.5 * (high_kev - low_kev)
    nodes, weights = np.polynomial.legendre.leggauss(order)
    result = np.zeros(midpoint.size, dtype=np.float64)
    # Bound each temporary to about 16 MiB at the 384-bin production grid.
    source_block = max(1, (16 * 1024 * 1024) // max(midpoint.size * 8, 1))
    for start in range(0, temperature.size, source_block):
        stop = min(start + source_block, temperature.size)
        t_block = temperature[start:stop]
        w_block = angular_weight[start:stop, None]
        for node, weight in zip(nodes, weights):
            energy = midpoint + node * half_width
            radiance = photon_planck_per_kev(energy, t_block)
            # Mapping [-1,1] into a bin and then dividing by the bin width
            # leaves the universal 1/2 factor below.
            result += 0.5 * weight * np.sum(radiance * w_block, axis=0)
    return result


def bin_observable_fixtures() -> dict[str, Any]:
    edges = np.geomspace(ENERGY_MIN_KEV, ENERGY_MAX_KEV, LEVELS[-1].energy_bins + 1)
    low, high = edges[:-1], edges[1:]
    center = 0.5 * (low + high)

    # XSPEC additive models are response-bin integrals divided by bin width.
    # A center sample is therefore a different observable even for a smooth
    # E^-2 law; this fixture prevents that shortcut from returning.
    # Algebraically identical to
    # ``(1 / low - 1 / high) / (high - low)``, but cancellation-free on the
    # deliberately narrow production bins.  The fixture is meant to measure
    # the quadrature, not subtraction roundoff in its analytic reference.
    exact_powerlaw_average = 1.0 / (low * high)
    center_powerlaw = center**-2.0
    center_mismatch = float(
        np.max(np.abs(center_powerlaw - exact_powerlaw_average) / exact_powerlaw_average)
    )
    nodes4, weights4 = np.polynomial.legendre.leggauss(4)
    gl4_powerlaw = np.zeros_like(center)
    for node, weight in zip(nodes4, weights4):
        gl4_powerlaw += 0.5 * weight * (center + node * 0.5 * (high - low)) ** -2.0
    gl4_powerlaw_rel = float(
        np.max(np.abs(gl4_powerlaw - exact_powerlaw_average) / exact_powerlaw_average)
    )

    planck_rows: list[dict[str, Any]] = []
    planck_gl4_gl8_peak_rel = 0.0
    for temperature in (1.0e6, 3.0e6, 1.0e7, 3.0e7, 1.0e8):
        gl4 = gauss_legendre_mixture_bin_average(
            np.asarray([temperature]), np.asarray([1.0]), low, high, 4
        )
        gl8 = gauss_legendre_mixture_bin_average(
            np.asarray([temperature]), np.asarray([1.0]), low, high, 8
        )
        peak = max(float(np.max(gl8)), np.finfo(np.float64).tiny)
        peak_rel = float(np.max(np.abs(gl4 - gl8)) / peak)
        planck_gl4_gl8_peak_rel = max(planck_gl4_gl8_peak_rel, peak_rel)
        planck_rows.append(
            {"temperatureK": temperature, "gl4Gl8MaxDifferenceOverPeak": peak_rel}
        )
    gates = {
        "center_sample_is_rejected_as_a_response_bin_average": center_mismatch > 1.0e-6,
        "gauss_legendre_4_integrates_powerlaw_bin_average": gl4_powerlaw_rel <= 2.0e-14,
        "gauss_legendre_4_planck_fixture_refines_to_order_8":
            planck_gl4_gl8_peak_rel <= 2.0e-13,
    }
    return {
        "energyBins": int(center.size),
        "centerSamplePowerlawMaxRelativeMismatch": center_mismatch,
        "gaussLegendre4PowerlawMaxRelativeError": gl4_powerlaw_rel,
        "planckRows": planck_rows,
        "gaussLegendre4To8MaxDifferenceOverPeak": planck_gl4_gl8_peak_rel,
        "productionOrders": list(BIN_QUADRATURE_ORDERS),
        "gates": gates,
        "passed": all(gates.values()),
    }


def kerr_rhs_float32_far_field_fixtures() -> dict[str, Any]:
    """Exercise the far-field binary32 intermediates used by the Metal RHS."""

    float32_max = float(np.finfo(np.float32).max)

    def probe(radius_m: float, spin: float, inclination_deg: float) -> dict[str, Any]:
        r = np.float32(radius_m)
        a = np.float32(spin)
        theta = np.float32(math.radians(inclination_deg))
        with np.errstate(over="ignore", invalid="ignore"):
            a2 = np.float32(a * a)
            r2 = np.float32(r * r)
            rsq_plus_a2 = np.float32(r2 + a2)
            sin_theta = np.float32(np.sin(theta))
            cos_theta = np.float32(np.cos(theta))
            sin2 = np.float32(sin_theta * sin_theta)
            sigma = np.float32(r2 + a2 * cos_theta * cos_theta)
            delta = np.float32(r2 - np.float32(2.0) * r + a2)
            big_a = np.float32(
                rsq_plus_a2 * rsq_plus_a2 - a2 * delta * sin2
            )
            denominator = np.float32(sigma * delta)
            denominator2 = np.float32(denominator * denominator)
            sigma2 = np.float32(sigma * sigma)
            d_sigma_dr = np.float32(np.float32(2.0) * r)
            d_delta_dr = np.float32(np.float32(2.0) * (r - np.float32(1.0)))
            d_big_a_dr = np.float32(
                np.float32(4.0) * r * rsq_plus_a2
                - np.float32(2.0) * a2 * (r - np.float32(1.0)) * sin2
            )
            d_denominator_dr = np.float32(
                d_sigma_dr * delta + sigma * d_delta_dr
            )
            den_phi = np.float32(denominator * sin2)
            den_phi2 = np.float32(den_phi * den_phi)
            quotient_products = (
                np.float32(d_big_a_dr * denominator),
                np.float32(big_a * d_denominator_dr),
                np.float32(d_delta_dr * sigma),
                np.float32(delta * d_sigma_dr),
            )
        values = {
            "r2": r2,
            "sigma": sigma,
            "delta": delta,
            "A": big_a,
            "D": denominator,
            "D2": denominator2,
            "sigma2": sigma2,
            "denPhi2": den_phi2,
            "dAdrTimesD": quotient_products[0],
            "ATimesdDdr": quotient_products[1],
            "dDeltaDrTimesSigma": quotient_products[2],
            "deltaTimesdSigmaDr": quotient_products[3],
        }
        nonfinite = [name for name, value in values.items() if not np.isfinite(value)]
        d2_exact_from_rounded_d = float(denominator) ** 2
        return {
            "observerRadiusM": radius_m,
            "spin": spin,
            "inclinationDeg": inclination_deg,
            "allTrackedIntermediatesFinite": not nonfinite,
            "nonFiniteIntermediates": nonfinite,
            "d2OverflowMargin": (
                float32_max / d2_exact_from_rounded_d
                if math.isfinite(d2_exact_from_rounded_d) and d2_exact_from_rounded_d > 0.0
                else 0.0
            ),
            "trackedIntermediates": {
                name: float(value) if np.isfinite(value) else None
                for name, value in values.items()
            },
        }

    declared = [
        probe(level.observer_radius_m, case.spin, case.inclination_deg)
        for case in CASES
        for level in LEVELS
    ]
    rejected = [probe(radius, 0.9, 45.0) for radius in (100_000.0, 200_000.0)]
    gates = {
        "declared_observer_ladder_has_finite_binary32_kerr_rhs_intermediates":
            all(row["allTrackedIntermediatesFinite"] for row in declared),
        "rejected_legacy_far_radii_expose_the_binary32_d2_overflow":
            all(
                (not row["allTrackedIntermediatesFinite"])
                and "D2" in row["nonFiniteIntermediates"]
                for row in rejected
            ),
    }
    return {
        "metalExpression": "D=Sigma*Delta; D2=D*D; asymptotically D2~r^8",
        "float32Maximum": float32_max,
        "asymptoticD2OverflowRadiusM": float32_max ** (1.0 / 8.0),
        "declaredObserverRows": declared,
        "rejectedLegacyRadiusDiagnostics": rejected,
        "minimumDeclaredD2OverflowMargin": min(
            row["d2OverflowMargin"] for row in declared
        ),
        "gates": gates,
        "passed": all(gates.values()),
    }


def pixel_solid_angle_edges(width: int, height: int, fov_deg: float) -> np.ndarray:
    d = width / (2.0 * math.tan(math.radians(fov_deg) * 0.5))
    x = (np.arange(width + 1, dtype=np.float64) - 0.5 * width) / d
    y = (np.arange(height + 1, dtype=np.float64) - 0.5 * height) / d
    xx, yy = np.meshgrid(x, y)
    primitive = np.arctan2(xx * yy, np.sqrt(1.0 + xx * xx + yy * yy))
    omega = (
        primitive[1:, 1:]
        - primitive[:-1, 1:]
        - primitive[1:, :-1]
        + primitive[:-1, :-1]
    )
    if np.any(omega <= 0.0) or not np.all(np.isfinite(omega)):
        raise RuntimeError("invalid exact pinhole pixel solid angles")
    return omega


def unit_fixtures() -> dict[str, Any]:
    bin_fixtures = bin_observable_fixtures()
    far_field_fixtures = kerr_rhs_float32_far_field_fixtures()
    # Exact rectangle formula must telescope to the closed-form full FOV.
    fixture_fov = 37.0
    fixture_w, fixture_h = 173, 91
    omega = pixel_solid_angle_edges(fixture_w, fixture_h, fixture_fov)
    tan_x = math.tan(math.radians(fixture_fov) * 0.5)
    tan_y = tan_x * fixture_h / fixture_w
    closed = 4.0 * math.atan2(tan_x * tan_y, math.sqrt(1.0 + tan_x**2 + tan_y**2))
    omega_error = abs(float(np.sum(omega)) - closed)

    # Jacobian fixture: convert B_lambda to photon B_E and compare against the
    # direct Planck formula per keV and per cm^2.
    energy = np.geomspace(0.1, 10.0, 41)
    energy_j = energy * KEV_J
    wavelength = PLANCK * LIGHT / energy_j
    temp = 8.5e6
    from_lambda = lambda_radiance_to_photon_flux(planck_lambda(wavelength, temp), energy)
    direct_per_m2 = (
        2.0
        * energy_j**2
        / (PLANCK**3 * LIGHT**2 * np.expm1(energy_j / (BOLTZMANN * temp)))
        * KEV_J
    )
    direct_per_cm2 = direct_per_m2 * 1.0e-4
    jacobian_rel = float(np.max(np.abs(from_lambda - direct_per_cm2) / direct_per_cm2))
    production_planck = photon_planck_per_kev(
        energy, np.asarray([temp], dtype=np.float64)
    )[0]
    production_planck_rel = float(
        np.max(np.abs(production_planck - from_lambda) / from_lambda)
    )

    # The declared linear limb law must integrate to exactly one Page--Thorne
    # face flux: 2 int_0^1 (0.5+0.75 mu) mu dmu = 1.
    limb_face_ratio = 2.0 * (0.5 / 2.0 + 0.75 / 3.0)
    two_face_to_one_face_ratio = 2.0

    rs_m = 2.0 * GRAVITATIONAL * MASS_KG / LIGHT**2
    mdot = production_mdot_kg_s(rs_m)
    x_rs = 20.0
    boundary = 1.0 - math.sqrt(3.0 / x_rs)
    production_seed = (
        (3.0 / 8.0)
        * (MDOT_EDD / RADIATIVE_EFFICIENCY_PARAMETER)
        * LIGHT**3
        / (KAPPA_ES * rs_m)
        * x_rs**-3.0
        * boundary
    )
    physical_seed = (
        3.0
        * GRAVITATIONAL
        * MASS_KG
        * mdot
        / (8.0 * math.pi * (x_rs * rs_m) ** 3)
        * boundary
    )
    mdot_flux_rel = abs(production_seed - physical_seed) / physical_seed

    # A uniform-radiance field exercises finite-observer flux and D^-2
    # rescaling without source physics.  Scaling to two target distances must
    # recover the analytic inverse-square ratio exactly up to binary64 sums.
    local_flux = 7.0 * float(np.sum(omega))
    r_obs = 3.0e8
    scaled_1 = local_flux * (r_obs / 2.0e20) ** 2
    scaled_2 = local_flux * (r_obs / 5.0e20) ** 2
    inverse_square_rel = abs((scaled_1 / scaled_2) - (5.0 / 2.0) ** 2) / (5.0 / 2.0) ** 2

    formal_convergence = convergence_triplet(1.04, 1.01, 1.0025, 1.0)
    nonmonotonic_convergence = convergence_triplet(1.01, 1.0025, 1.012, 1.0)
    ill_conditioned_convergence = convergence_triplet(
        1.0 + 2.0005e-6, 1.0 + 1.0e-6, 1.0, 1.0
    )
    roundoff_convergence = convergence_triplet(1.0, 1.0, 1.0, 1.0)
    cancellation_sign = np.tile(np.asarray([-1.0, 1.0, -1.0, 1.0]), 2)
    cancellation_truth = np.ones(8, dtype=np.float64)
    cancellation_q0 = cancellation_truth + 0.04 * cancellation_sign
    cancellation_q1 = cancellation_truth + 0.01 * cancellation_sign
    cancellation_q2 = cancellation_truth + 0.0025 * cancellation_sign
    cancellation_direct = convergence_triplet(
        cancellation_q0, cancellation_q1, cancellation_q2, cancellation_truth
    )
    cancellation_coarse = convergence_triplet(
        cancellation_q0.reshape(2, 4).mean(axis=1),
        cancellation_q1.reshape(2, 4).mean(axis=1),
        cancellation_q2.reshape(2, 4).mean(axis=1),
        np.ones(2, dtype=np.float64),
    )
    legacy_repeated_epsilon = np.repeat(
        np.asarray(cancellation_coarse["_epsilonArray"], dtype=np.float64), 4
    )
    direct_epsilon = np.asarray(cancellation_direct["_epsilonArray"], dtype=np.float64)
    cancellation_true_fine_error = np.abs(cancellation_q2 - cancellation_truth)
    legacy_repeat_covers_fine_error = bool(
        np.all(cancellation_true_fine_error <= legacy_repeated_epsilon)
    )
    common_grid_covers_fine_error = bool(
        np.all(
            cancellation_true_fine_error
            <= direct_epsilon
            + 64.0 * np.finfo(np.float64).eps
        )
    )

    gates = {
        "pixel_rectangle_solid_angle_is_exact": omega_error <= 2.0e-15,
        "lambda_to_photon_energy_jacobian_is_exact": jacobian_rel <= 5.0e-14,
        "production_planck_matches_independent_lambda_to_energy_conversion":
            production_planck_rel <= 5.0e-14,
        "one_face_limb_normalization_is_exact": abs(limb_face_ratio - 1.0) <= 1.0e-15,
        "two_face_source_ledger_is_not_applied_to_one_face_observer_intensity":
            abs(two_face_to_one_face_ratio - 2.0) <= 1.0e-15,
        "eddington_mdot_matches_newtonian_flux_prefactor": mdot_flux_rel <= 5.0e-15,
        "finite_observer_distance_scaling_is_inverse_square": inverse_square_rel <= 5.0e-15,
        "formal_observed_order_fixture_passes":
            formal_convergence["passed"]
            and abs(float(formal_convergence["observedOrder"]) - 2.0) <= 2.0e-14,
        "nonmonotonic_fixture_fails": not nonmonotonic_convergence["passed"],
        "ill_conditioned_denominator_fixture_fails":
            not ill_conditioned_convergence["passed"],
        "roundoff_convergence_fixture_is_classified_without_fake_order":
            roundoff_convergence["passed"]
            and roundoff_convergence["roundoffConverged"] is True
            and roundoff_convergence["observedOrder"] is None,
        "signed_cancellation_fixture_rejects_legacy_coarse_repeat":
            not legacy_repeat_covers_fine_error,
        "signed_cancellation_fixture_passes_on_common_fine_grid":
            cancellation_direct["passed"] and common_grid_covers_fine_error,
        "response_bin_observable_and_quadrature_fixtures_pass": bin_fixtures["passed"],
        "kerr_rhs_float32_far_field_fixtures_pass": far_field_fixtures["passed"],
    }
    return {
        "pixelSolidAngleAbsoluteErrorSr": omega_error,
        "lambdaPhotonJacobianMaxRelativeError": jacobian_rel,
        "productionPlanckVsIndependentLambdaConversionMaxRelativeError":
            production_planck_rel,
        "limbOneFaceFluxRatio": limb_face_ratio,
        "twoFaceToOneFaceBolometricRatio": two_face_to_one_face_ratio,
        "observerSurfaceMultiplier": 1.0,
        "mdotKgPerSecond": mdot,
        "mdot1e18GramPerSecond": mdot / 1.0e15,
        "mdotFluxPrefactorRelativeError": mdot_flux_rel,
        "distanceScalingRelativeError": inverse_square_rel,
        "convergencePolicyFixtures": {
            "formal": public_convergence_report(formal_convergence),
            "nonmonotonic": public_convergence_report(nonmonotonic_convergence),
            "illConditioned": public_convergence_report(ill_conditioned_convergence),
            "roundoff": public_convergence_report(roundoff_convergence),
            "signedCancellation": {
                "truth": cancellation_truth.tolist(),
                "q0": cancellation_q0.tolist(),
                "q1": cancellation_q1.tolist(),
                "q2": cancellation_q2.tolist(),
                "legacyCoarseConvergence":
                    public_convergence_report(cancellation_coarse),
                "legacyRepeatedEpsilon": legacy_repeated_epsilon.tolist(),
                "legacyRepeatCoversFineError": legacy_repeat_covers_fine_error,
                "commonFineGridConvergence":
                    public_convergence_report(cancellation_direct),
                "commonFineGridEpsilon": direct_epsilon.tolist(),
                "commonFineGridCoversFineError": common_grid_covers_fine_error,
            },
        },
        "responseBinObservableFixtures": bin_fixtures,
        "kerrRHSFloat32FarFieldFixtures": far_field_fixtures,
        "gates": gates,
        "passed": all(gates.values()),
    }


def convergence_triplet(
    q0: np.ndarray | float,
    q1: np.ndarray | float,
    q2: np.ndarray | float,
    physical_scale: np.ndarray | float,
) -> dict[str, Any]:
    """Apply the deterministic three-level policy from docs/realism/14.

    The Richardson denominator is evaluated as ``d01 - d12`` rather than by
    subtracting ``2**p - 1`` after a logarithm.  A denominator smaller than a
    declared fraction of ``d12`` is ill-conditioned and fails.  Differences
    already below a 64-epsilon physical floor are classified separately as
    roundoff-converged instead of manufacturing a formal order.
    """
    a = np.asarray(q0, dtype=np.float64)
    b = np.asarray(q1, dtype=np.float64)
    c = np.asarray(q2, dtype=np.float64)
    scale = np.maximum(np.asarray(physical_scale, dtype=np.float64), np.finfo(np.float64).tiny)
    a, b, c, scale = np.broadcast_arrays(a, b, c, scale)
    d01 = np.abs(a - b)
    d12 = np.abs(b - c)
    roundoff_floor = 64.0 * np.finfo(np.float64).eps * scale
    roundoff = (d01 <= roundoff_floor) & (d12 <= roundoff_floor)
    strict_decrease = d12 < d01
    denominator = d01 - d12
    denominator_well_conditioned = denominator > np.maximum(
        roundoff_floor, ORDER_DENOMINATOR_MIN_REL * d12
    )
    formal = (~roundoff) & strict_decrease & denominator_well_conditioned
    observed_order = np.full(a.shape, np.nan, dtype=np.float64)
    positive_d12 = formal & (d12 > 0.0)
    observed_order[positive_d12] = np.log2(d01[positive_d12] / d12[positive_d12])
    observed_order[formal & (d12 == 0.0)] = np.inf
    epsilon = np.full(a.shape, np.inf, dtype=np.float64)
    epsilon[roundoff] = roundoff_floor[roundoff]
    epsilon[positive_d12] = d12[positive_d12] ** 2 / denominator[positive_d12]
    epsilon[formal & (d12 == 0.0)] = 0.0
    passed = roundoff | formal

    def serial(values: np.ndarray) -> Any:
        flat = values.reshape(-1)
        encoded: list[bool | float | None | str] = []
        for value in flat:
            if np.issubdtype(values.dtype, np.bool_):
                encoded.append(bool(value))
            elif np.isnan(value):
                encoded.append(None)
            elif np.isposinf(value):
                encoded.append("+inf")
            elif np.isneginf(value):
                encoded.append("-inf")
            else:
                encoded.append(float(value))
        return encoded[0] if values.ndim == 0 else encoded

    finite_order = observed_order[np.isfinite(observed_order)]
    return {
        "differenceL0L1": serial(d01),
        "differenceL1L2": serial(d12),
        "roundoffFloor": serial(roundoff_floor),
        "strictlyDecreased": serial(strict_decrease),
        "roundoffConverged": serial(roundoff),
        "denominatorWellConditioned": serial(denominator_well_conditioned),
        "observedOrder": serial(observed_order),
        "epsilon": serial(epsilon),
        "passedMask": serial(passed),
        "failedCount": int(np.count_nonzero(~passed)),
        "roundoffConvergedCount": int(np.count_nonzero(roundoff)),
        "formalOrderCount": int(np.count_nonzero(formal)),
        "finiteObservedOrderMin": float(np.min(finite_order)) if finite_order.size else None,
        "finiteObservedOrderMedian": float(np.median(finite_order)) if finite_order.size else None,
        "passed": bool(np.all(passed)),
        "_epsilonArray": epsilon,
        "_passedArray": passed,
        "_d01Array": d01,
        "_d12Array": d12,
    }


def public_convergence_report(report: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in report.items() if not key.startswith("_")}


def tail_upper_bound(energy_kev: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
    """Conservative one-face outer-tail photon-flux density bound.

    At r >= ``TAIL_START_M`` the Page--Thorne correction is bounded by 2, the
    combined blueshift is bounded by 1.5, and the full annular area (rather
    than projected area) is enlarged by another factor of 4 for weak-field
    lensing/proper-area margin.  These intentionally loose constants are part
    of the evidence; they are never fit to KERRBB.
    """
    rg = GRAVITATIONAL * MASS_KG / LIGHT**2
    mdot = production_mdot_kg_s(2.0 * rg)
    log_r = np.linspace(math.log(TAIL_START_M), math.log(TAIL_NUMERIC_MAX_M), 40_001)
    r_m = np.exp(log_r)
    flux_coefficient = 2.0 * 3.0 * GRAVITATIONAL * MASS_KG * mdot / (
        8.0 * math.pi * rg**3
    )
    temperature_coefficient = (flux_coefficient / SIGMA_SB) ** 0.25
    energy_j_vector = np.asarray(energy_kev, dtype=np.float64) * KEV_J
    exponent_coefficient = energy_j_vector / (
        BOLTZMANN * 1.5 * F_COL * temperature_coefficient
    )
    exponent = exponent_coefficient[None, :] * r_m[:, None] ** 0.75
    log_inverse_bose = np.empty_like(exponent)
    direct = exponent < 50.0
    log_inverse_bose[direct] = -np.log(np.expm1(exponent[direct]))
    exp_negative = np.exp(-exponent[~direct])
    log_inverse_bose[~direct] = -exponent[~direct] - np.log1p(-exp_negative)
    photon_prefactor = (
        2.0
        * energy_j_vector**2
        / (PLANCK**3 * LIGHT**2)
        * KEV_J
        * F_COL**-4
        * 1.25
        * 1.0e-4
    )
    # 4x area/weak-lensing margin; full one-face annulus, no cos(i) reduction.
    area_prefactor = 4.0 * 2.0 * math.pi * rg**2 / TARGET_DISTANCE_M**2
    log_integrand_dlogr = (
        np.log(photon_prefactor)[None, :]
        + math.log(area_prefactor)
        + 2.0 * log_r[:, None]
        + log_inverse_bose
    )
    integrand_dlogr = np.exp(log_integrand_dlogr)
    delta_log_r = float(log_r[1] - log_r[0])
    # d/dln(r) ln[r^2/(exp(A r^(3/4))-1)] is negative throughout
    # this interval.  The left-rectangle sum is consequently an upper, not a
    # merely approximate, quadrature for the finite segment.
    log_derivative = 2.0 - 0.75 * exponent / (1.0 - np.exp(-exponent))
    monotone = np.all(np.diff(integrand_dlogr, axis=0) <= 0.0, axis=0)
    numeric_left_sum = np.sum(integrand_dlogr[:-1, :], axis=0) * delta_log_r
    numeric_rounding_margin_relative = 2.0e-11
    unit_roundoff = 0.5 * np.finfo(np.float64).eps
    positive_sum_gamma_n = (
        (log_r.size - 1) * unit_roundoff
        / (1.0 - (log_r.size - 1) * unit_roundoff)
    )
    numeric_upper = np.nextafter(
        numeric_left_sum * (1.0 + numeric_rounding_margin_relative), np.inf
    )

    # Analytic r >= R remainder.  With x=A r^(3/4), r dr becomes
    # (4/3) A^(-8/3) x^(5/3) dx.  For x>=x0,
    #   1/(e^x-1) <= e^-x/(1-e^-x0).
    # Integration by parts and monotonic t^(-1/3) give
    #   Gamma(8/3,x0) <= e^-x0 [x0^(5/3) + 5/3 x0^(2/3)
    #                                     + 10/9 x0^(-1/3)].
    x0 = exponent_coefficient * TAIL_NUMERIC_MAX_M**0.75
    gamma_polynomial = (
        x0 ** (5.0 / 3.0)
        + (5.0 / 3.0) * x0 ** (2.0 / 3.0)
        + (10.0 / 9.0) * x0 ** (-1.0 / 3.0)
    )
    log_gamma_upper = -x0 + np.log(gamma_polynomial)
    log_bose_geometric_factor = -np.log1p(-np.exp(-x0))
    log_remainder = (
        np.log(photon_prefactor)
        + math.log(area_prefactor)
        + math.log(4.0 / 3.0)
        - (8.0 / 3.0) * np.log(exponent_coefficient)
        + log_gamma_upper
        + log_bose_geometric_factor
    )
    representable = log_remainder >= math.log(np.nextafter(0.0, 1.0))
    remainder_float = np.zeros_like(log_remainder)
    remainder_float[representable] = np.exp(log_remainder[representable])
    nominal = numeric_upper + remainder_float
    total_upper = np.nextafter(nominal, np.inf)
    upward_margin = total_upper - numeric_upper
    margin_log = np.log(upward_margin)
    remainder_covered = log_remainder <= margin_log
    diagnostics = {
        "numericIntegrationMaxM": TAIL_NUMERIC_MAX_M,
        "numericQuadrature": "monotone-left-rectangle-upper-bound-in-log-r",
        "numericIntervalCount": int(log_r.size - 1),
        "numericFloatingRoundingMarginRelative": numeric_rounding_margin_relative,
        "positiveSumGammaNUpper": positive_sum_gamma_n,
        "minimumExponentAtTailStart": float(np.min(exponent[0, :])),
        "maximumLogIntegrandDerivative": float(np.max(log_derivative)),
        "numericIntegrandMonotoneByEnergy": monotone.tolist(),
        "numericUpperPerCm2SKeV": numeric_upper.tolist(),
        "analyticRemainderInequality": (
            "1/(exp(x)-1)<=exp(-x)/(1-exp(-x0)); "
            "Gamma(8/3,x0)<=exp(-x0)*(x0^(5/3)+(5/3)x0^(2/3)+(10/9)x0^(-1/3))"
        ),
        "analyticRemainderExponentX0": x0.tolist(),
        "analyticRemainderLog10PerCm2SKeV": (log_remainder / math.log(10.0)).tolist(),
        "analyticRemainderRepresentableBinary64": representable.tolist(),
        "analyticRemainderBinary64Value": remainder_float.tolist(),
        "upwardRoundingMargin": upward_margin.tolist(),
        "analyticRemainderCoveredByUpwardRoundedTotal": remainder_covered.tolist(),
        "gates": {
            "finite_segment_integrand_is_monotone": bool(np.all(monotone)),
            "finite_segment_log_derivative_is_negative": float(np.max(log_derivative)) < 0.0,
            "floating_rounding_margin_exceeds_positive_sum_gamma_n":
                bool(numeric_rounding_margin_relative >= 4.0 * positive_sum_gamma_n),
            "infinite_remainder_is_covered": bool(np.all(remainder_covered)),
            "legacy_exponent_cap_is_absent": True,
        },
    }
    diagnostics["passed"] = all(diagnostics["gates"].values())
    return total_upper, diagnostics


def add_tail_audit(reference: dict[str, Any]) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    all_pass = True
    for case in CASES:
        case_rows: dict[str, Any] = {}
        for level in LEVELS:
            row = reference["cases"][case.name][level.name]
            energy = np.asarray(row["energyKeV"], dtype=np.float64)
            width = 2.0 * np.asarray(row["energyHalfWidthKeV"], dtype=np.float64)
            kerrbb = np.asarray(row["photonFluxPerCm2SKeV"], dtype=np.float64)
            tail, tail_integration = tail_upper_bound(energy)
            ratio = tail / kerrbb
            ref_energy_flux = float(np.sum(kerrbb * energy * KEV_J * width))
            tail_energy_flux = float(np.sum(tail * energy * KEV_J * width))
            integrated_ratio = tail_energy_flux / ref_energy_flux
            gates = {
                "tail_integration_is_a_closed_infinite_upper_bound": tail_integration["passed"],
                "per_bin_tail_bound_fits_reserved_budget": float(np.max(ratio))
                <= TAIL_PER_BIN_BUDGET,
                "integrated_tail_bound_fits_reserved_budget": integrated_ratio
                <= TAIL_INTEGRATED_BUDGET,
            }
            case_rows[level.name] = {
                "tailStartM": TAIL_START_M,
                "boundConstants": {
                    "pageThorneFluxCorrectionUpper": 2.0,
                    "blueshiftUpper": 1.5,
                    "limbFactorUpper": 1.25,
                    "properAreaAndWeakLensingMargin": 4.0,
                },
                "photonFluxBoundPerCm2SKeV": tail.tolist(),
                "infiniteTailIntegration": tail_integration,
                "ratioToKerrbb": ratio.tolist(),
                "maxRatioToKerrbb": float(np.max(ratio)),
                "integratedEnergyFluxRatio": integrated_ratio,
                "gates": gates,
                "passed": all(gates.values()),
            }
            all_pass = all_pass and all(gates.values())
        rows[case.name] = case_rows
    return {"cases": rows, "passed": all_pass}


def reference_grid_convergence(reference: dict[str, Any]) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    passed = True
    for case in CASES:
        integrated: list[float] = []
        point_rows: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for level in LEVELS:
            row = reference["cases"][case.name][level.name]
            energy = np.asarray(row["energyKeV"], dtype=np.float64)
            width = 2.0 * np.asarray(row["energyHalfWidthKeV"], dtype=np.float64)
            flux = np.asarray(row["photonFluxPerCm2SKeV"], dtype=np.float64)
            integrated.append(float(np.sum(flux * energy * KEV_J * width)))
            point_rows[level.name] = (energy, flux)
        scalar = convergence_triplet(
            integrated[0], integrated[1], integrated[2], integrated[2]
        )
        e_fine, f_fine = point_rows["L2"]
        interpolation_diagnostics: dict[str, Any] = {}
        for level_name in ("L0", "L1"):
            energy, flux = point_rows[level_name]
            interp = np.exp(np.interp(np.log(e_fine), np.log(energy), np.log(flux)))
            overlap = (e_fine >= energy[0]) & (e_fine <= energy[-1])
            rel = np.abs(interp - f_fine) / f_fine
            interpolation_diagnostics[level_name + "_to_L2"] = {
                "maxLogInterpolationRelativeDifference": float(np.max(rel[overlap])),
                "scored": False,
                "reason": (
                    "XSPEC Plot.model densities use different log-bin centers; "
                    "the conserved band integral is the scalar convergence observable"
                ),
            }
        l1_l2_relative = abs(integrated[1] - integrated[2]) / integrated[2]
        gates = {
            "integrated_difference_decreases_monotonically": scalar["passed"],
            "integrated_l1_l2_is_below_predeclared_refinement_ceiling":
                l1_l2_relative <= 2.0e-4,
        }
        rows[case.name] = {
            "scope": "KERRBB energy-grid refinement only",
            "integratedEnergyFluxWPerCm2": integrated,
            "integratedConvergence": public_convergence_report(scalar),
            "l1L2RelativeDifference": l1_l2_relative,
            "pointDensityInterpolationDiagnostics": interpolation_diagnostics,
            "gates": gates,
            "passed": all(gates.values()),
        }
        passed = passed and all(gates.values())
    return {"cases": rows, "passed": passed}


def render_command(
    case: Case,
    level: Level,
    layer: ScreenLayer,
    case_dir: Path,
    no_build: bool,
) -> list[str]:
    radius_rs = 0.5 * level.observer_radius_m
    inc = math.radians(case.inclination_deg)
    cam_y = -radius_rs * math.sin(inc)
    cam_z = radius_rs * math.cos(inc)
    fov = math.degrees(2.0 * math.atan(layer.half_span_m / level.observer_radius_m))
    command = [
        "bash",
        str(RUN_PIPELINE),
        "--source-model",
        "thin-disk-visible-reference",
        "--quality",
        "preview",
        "--presentation",
        "scientific",
        "--look",
        "linear",
        "--realism-profile",
        "physical",
        "--disk-mode",
        "thin",
        "--disk-model",
        "flow",
        "--teff-model",
        "nt",
        "--metric",
        case.metric,
        "--spin",
        f"{case.spin:.17g}",
        "--observer-frame",
        case.observer_frame,
        "--camX",
        "0",
        "--camY",
        f"{cam_y:.17g}",
        "--camZ",
        f"{cam_z:.17g}",
        "--fov",
        f"{fov:.17g}",
        "--roll",
        "0",
        "--rcp",
        f"{OUTER_RADIUS_RS:.17g}",
        "--width",
        str(level.resolution),
        "--height",
        str(level.resolution),
        "--max-steps",
        str(level.max_steps),
        "--h",
        f"{level.h_delta_lambda_over_m:.17g}",
        "--kerr-substeps",
        "4",
        "--kerr-tol",
        f"{level.kerr_tolerance:.17g}",
        "--bh-mass",
        f"{MASS_KG:.17g}",
        "--disk-mdot-edd",
        f"{MDOT_EDD:.17g}",
        "--disk-radiative-efficiency",
        f"{RADIATIVE_EFFICIENCY_PARAMETER:.17g}",
        "--fcol",
        f"{F_COL:.17g}",
        "--disk-orbital-boost",
        "1",
        "--disk-orbital-boost-inner",
        "1",
        "--disk-orbital-boost-outer",
        "1",
        "--disk-radial-drift",
        "0",
        "--disk-radial-drift-inner",
        "0",
        "--disk-radial-drift-outer",
        "0",
        "--disk-turbulence",
        "0",
        "--disk-turbulence-inner",
        "0",
        "--disk-turbulence-outer",
        "0",
        "--disk-returning-rad",
        "0",
        "--disk-precision-texture",
        "0",
        "--disk-precision-clouds",
        "off",
        "--disk-cloud-coverage",
        "0",
        "--disk-cloud-optical-depth",
        "0",
        "--ray-bundle",
        "off",
        "--motion-blur-samples",
        "1",
        "--background",
        "off",
        "--collisions-out",
        str(case_dir / "collisions.bin"),
        "--output",
        str(case_dir / "preview.png"),
    ]
    if no_build:
        command.append("--no-build")
    return command


def run_logged(command: list[str], log_path: Path, env: dict[str, str]) -> None:
    completed = subprocess.run(
        command,
        cwd=str(ROOT),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    log_path.write_text(completed.stdout, encoding="utf-8")
    if completed.returncode != 0:
        raise RuntimeError(f"command failed ({completed.returncode}); see {log_path}")


def release_artifacts(derived_data: Path) -> tuple[Path, Path]:
    product = derived_data / "Build" / "Products" / "Release"
    return product / "Blackhole", product / "default.metallib"


def verify_release_identity(
    derived_data: Path, expected_binary: str, expected_metallib: str
) -> dict[str, Any]:
    binary, metallib = release_artifacts(derived_data)
    if not binary.is_file() or not metallib.is_file():
        raise RuntimeError("Release binary/metallib missing after build")
    actual_binary = sha256(binary)
    actual_metallib = sha256(metallib)
    if actual_binary != expected_binary or actual_metallib != expected_metallib:
        raise RuntimeError(
            "frozen Release identity mismatch; refusing stale/unreviewed production evidence"
        )
    return {
        "binary": str(binary),
        "binarySHA256": actual_binary,
        "metallib": str(metallib),
        "metallibSHA256": actual_metallib,
        "expectedBinarySHA256": expected_binary,
        "expectedMetallibSHA256": expected_metallib,
        "exact": True,
    }


def layer_partition_mask(
    level: Level, layer: ScreenLayer, fov_deg: float
) -> tuple[np.ndarray, dict[str, Any]]:
    n = level.resolution
    d = n / (2.0 * math.tan(math.radians(fov_deg) * 0.5))
    centers = (np.arange(n, dtype=np.float64) + 0.5 - 0.5 * n) / d
    b = centers * level.observer_radius_m
    bx, by = np.meshgrid(b, b)
    if layer.exclude_inner_half_span_m > 0.0:
        mask = np.maximum(np.abs(bx), np.abs(by)) >= layer.exclude_inner_half_span_m
    else:
        mask = np.ones((n, n), dtype=bool)
    pixel_width_m = 2.0 * layer.half_span_m / n
    boundary_cells = layer.exclude_inner_half_span_m / pixel_width_m
    aligned = abs(boundary_cells - round(boundary_cells)) <= 1.0e-10
    return mask, {
        "nominalPixelWidthM": pixel_width_m,
        "replacementBoundaryCells": boundary_cells,
        "replacementBoundaryIsPixelEdge": aligned,
        "includedPixelCount": int(np.count_nonzero(mask)),
    }


def convert_layer_spectrum(
    converter: Any,
    collisions: Path,
    reference_row: dict[str, Any],
    case: Case,
    level: Level,
    layer: ScreenLayer,
    hdf5_path: Path,
) -> tuple[np.ndarray, dict[str, Any]]:
    metadata_path = Path(str(collisions) + ".json")
    meta = json.loads(metadata_path.read_text(encoding="utf-8"))
    energy = np.asarray(reference_row["energyKeV"], dtype=np.float64)
    low_kev, high_kev = spectral_bin_edges(reference_row)
    # Invoke the repository's strict converter on one contract wavelength.  It
    # validates every collision/status/g/mu/Teff record while avoiding the old
    # 512^2 x 384 center-sampled cube.  The actual NT-1 observable is appended
    # below as a compact response-bin-averaged spectrum.
    contract_wavelength = np.asarray(
        [PLANCK * LIGHT / (energy[energy.size // 2] * KEV_J)], dtype=np.float64
    )
    converter_result = converter.convert(
        collisions,
        metadata_path,
        hdf5_path,
        contract_wavelength,
        "none",
        8,
        "float64",
    )
    width, height = int(meta["width"]), int(meta["height"])
    if (width, height) != (level.resolution, level.resolution):
        raise RuntimeError("production dimensions differ from frozen level")
    fov = float(meta["fov"])
    omega = pixel_solid_angle_edges(width, height, fov)
    partition, partition_report = layer_partition_mask(level, layer, fov)
    with h5py.File(hdf5_path, "r") as h5:
        attrs = {str(key): value for key, value in h5.attrs.items()}

    records = np.memmap(collisions, dtype=COLLISION_DTYPE, mode="r").reshape(height, width)
    hit = records["hit"] == 1
    included = hit & partition
    if not np.any(included):
        raise RuntimeError("nested screen layer has no included thin-surface samples")
    f_col = float(meta["diskColorFactor"])
    temperature_observed = (
        records["temperature"].astype(np.float64)
        * records["v_disk"][..., 0].astype(np.float64)
        * f_col
    )[included]
    mu_emit = (-records["direct_world"][..., 3].astype(np.float64) - 1.0)[included]
    angular_weight = (
        omega[included]
        * f_col**-4
        * (0.5 + 0.75 * mu_emit)
    )
    local_gl2 = gauss_legendre_mixture_bin_average(
        temperature_observed, angular_weight, low_kev, high_kev, 2
    )
    local_gl4 = gauss_legendre_mixture_bin_average(
        temperature_observed, angular_weight, low_kev, high_kev, 4
    )
    event_r_m = float(meta["observerEventBL"][1])
    rg_m = float(meta["observerRgMeters"])
    observer_distance_m = event_r_m * rg_m
    distance_scale = (observer_distance_m / TARGET_DISTANCE_M) ** 2
    photon_gl2 = local_gl2 * distance_scale
    photon_gl4 = local_gl4 * distance_scale
    reference_photon = np.asarray(
        reference_row["photonFluxPerCm2SKeV"], dtype=np.float64
    )
    reference_peak = float(np.max(reference_photon))
    significant = reference_photon >= REFERENCE_SIGNIFICANCE_FLOOR * reference_peak
    quadrature_delta = np.abs(photon_gl4 - photon_gl2)
    significant_rel = quadrature_delta[significant] / reference_photon[significant]
    near_zero_peak_rel = (
        quadrature_delta[~significant] / max(reference_peak, np.finfo(np.float64).tiny)
    )
    width_kev = high_kev - low_kev
    reference_energy_integral = float(
        np.sum(reference_photon * energy * KEV_J * width_kev)
    )
    quadrature_integrated_delta = float(
        np.sum(quadrature_delta * energy * KEV_J * width_kev)
    )
    quadrature_gates = {
        "gl2_gl4_significant_difference_below_declared_input_floor":
            float(np.max(significant_rel)) <= BIN_QUADRATURE_SIGNIFICANT_REL_LIMIT,
        "gl2_gl4_near_zero_difference_below_declared_peak_floor":
            (float(np.max(near_zero_peak_rel)) if near_zero_peak_rel.size else 0.0)
            <= BIN_QUADRATURE_NEAR_ZERO_PEAK_LIMIT,
        "gl2_gl4_integrated_difference_below_declared_floor":
            quadrature_integrated_delta
            / max(reference_energy_integral, np.finfo(np.float64).tiny)
            <= BIN_QUADRATURE_INTEGRATED_REL_LIMIT,
    }
    if not all(quadrature_gates.values()):
        raise RuntimeError(f"response-bin quadrature did not refine: {quadrature_gates}")

    # Preserve a compact HDF5 artifact containing the strict collision-contract
    # probe and both predeclared bin integrations.  No center-sampled spectrum is
    # used by the equality calculation.
    with h5py.File(hdf5_path, "r+") as h5:
        group = h5.create_group("nt1_response_bin_average")
        group.attrs["observable"] = (
            "photon flux integrated over each XSPEC dummy-response bin and divided by bin width"
        )
        group.attrs["productionOrder"] = 4
        group.attrs["refinementOrder"] = 2
        group.create_dataset("energy_low_kev", data=low_kev)
        group.create_dataset("energy_high_kev", data=high_kev)
        group.create_dataset("photon_flux_gl2_per_cm2_s_kev", data=photon_gl2)
        group.create_dataset("photon_flux_gl4_per_cm2_s_kev", data=photon_gl4)
        group.create_dataset("gl2_gl4_absolute_difference", data=quadrature_delta)
    converter_result["outputSHA256AfterNT1Append"] = sha256(hdf5_path)

    statuses = records["terminal_status"].reshape(-1)
    unique, counts = np.unique(statuses, return_counts=True)
    terminals = {str(int(key)): int(value) for key, value in zip(unique, counts)}
    contracts = {
        "safe_precise_release_math": meta.get("metalMathMode") == "safe-precise",
        "returning_radiation_off": float(meta.get("diskReturningRad", math.nan)) == 0.0,
        "linear_limb_law": attrs.get("limbLaw")
        == "0.5+0.75*mu_emit; hemispheric-flux-normalized-v1",
        "metric_exact": meta.get("metric") == case.metric,
        "spin_exact": abs(float(meta["spin"]) - case.spin) <= 2.0e-7,
        "observer_frame_exact": meta.get("observerFrameResolved") == case.observer_frame,
        "inclination_exact": abs(float(meta["observerEventBL"][2]) - math.radians(case.inclination_deg))
        <= 2.0e-6,
        "mass_is_10_solar": abs(float(meta["observerMassSolar"]) - MASS_SOLAR) <= 2.0e-6,
        "fcol_exact": abs(float(meta["diskColorFactor"]) - F_COL) <= 2.0e-7,
        "mdot_eta_exact": abs(float(meta["diskMdotEdd"]) - MDOT_EDD) <= 2.0e-8
        and abs(float(meta["diskRadiativeEfficiency"]) - RADIATIVE_EFFICIENCY_PARAMETER)
        <= 2.0e-8,
        "outer_radius_exact": abs(float(meta["rcp"]) - OUTER_RADIUS_RS) <= 1.0e-5,
        "zero_torque_plunge_is_off": abs(float(meta["diskPlungeFloor"])) <= 1.0e-12,
        "circular_source_motion_exact": abs(float(meta["diskOrbitalBoost"]) - 1.0) <= 1.0e-12
        and abs(float(meta["diskOrbitalBoostInner"]) - 1.0) <= 1.0e-12
        and abs(float(meta["diskOrbitalBoostOuter"]) - 1.0) <= 1.0e-12,
        "radial_and_turbulent_source_motion_off":
            max(
                abs(float(meta["diskRadialDrift"])),
                abs(float(meta["diskRadialDriftInner"])),
                abs(float(meta["diskRadialDriftOuter"])),
                abs(float(meta["diskTurbulence"])),
                abs(float(meta["diskTurbulenceInner"])),
                abs(float(meta["diskTurbulenceOuter"])),
            ) <= 1.0e-12,
        "terminal_classes_are_resolved": set(int(value) for value in unique).issubset({1, 2, 3}),
        "nested_boundary_is_exact": partition_report["replacementBoundaryIsPixelEdge"],
    }
    if not all(contracts.values()):
        raise RuntimeError(f"production layer contract failed: {contracts}")
    report = {
        "collisions": str(collisions),
        "collisionsSHA256": sha256(collisions),
        "metadataSHA256": sha256(metadata_path),
        "spectralHDF5": str(hdf5_path),
        "spectralHDF5SHA256": sha256(hdf5_path),
        "converterResult": converter_result,
        "responseBinObservable": (
            "XSPEC-compatible response-bin-averaged photon flux; center samples forbidden"
        ),
        "responseBinQuadrature": {
            "orders": list(BIN_QUADRATURE_ORDERS),
            "productionPhotonFluxGL2PerCm2SKeV": photon_gl2.tolist(),
            "productionPhotonFluxGL4PerCm2SKeV": photon_gl4.tolist(),
            "absoluteDifferencePerCm2SKeV": quadrature_delta.tolist(),
            "maxSignificantDifferenceRelativeToReference": float(np.max(significant_rel)),
            "maxNearZeroDifferenceRelativeToReferencePeak":
                float(np.max(near_zero_peak_rel)) if near_zero_peak_rel.size else 0.0,
            "integratedDifferenceRelativeToReference":
                quadrature_integrated_delta
                / max(reference_energy_integral, np.finfo(np.float64).tiny),
            "gates": quadrature_gates,
            "passed": all(quadrature_gates.values()),
        },
        "observerDistanceM": observer_distance_m,
        "targetDistanceM": TARGET_DISTANCE_M,
        "distanceScaleSquared": (observer_distance_m / TARGET_DISTANCE_M) ** 2,
        "pixelSolidAngleSumSr": float(np.sum(omega)),
        "partition": partition_report,
        "terminalCounts": terminals,
        "contracts": contracts,
    }
    return photon_gl4, report


def spectral_grid(reference_row: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    energy = np.asarray(reference_row["energyKeV"], dtype=np.float64)
    half_width = np.asarray(reference_row["energyHalfWidthKeV"], dtype=np.float64)
    return energy, 2.0 * half_width


def production_comparison(
    args: argparse.Namespace,
    reference: dict[str, Any],
    out_dir: Path,
) -> dict[str, Any]:
    if not args.expected_release_binary_sha256 or not args.expected_release_metallib_sha256:
        raise RuntimeError(
            "production mode requires --expected-release-binary-sha256 and "
            "--expected-release-metallib-sha256 from the frozen source build"
        )
    if not args.no_build:
        raise RuntimeError(
            "production mode requires --no-build so the reviewed Release identity "
            "is verified before any ray is traced"
        )
    digest_pattern = re.compile(r"^[0-9a-f]{64}$")
    if not (
        digest_pattern.fullmatch(args.expected_release_binary_sha256)
        and digest_pattern.fullmatch(args.expected_release_metallib_sha256)
    ):
        raise RuntimeError("expected Release hashes must be lowercase SHA-256 digests")
    derived_data = Path(args.derived_data).expanduser().resolve()
    if not derived_data.is_dir():
        raise RuntimeError("frozen Release DerivedData directory does not exist")
    env = os.environ.copy()
    env["BH_DERIVED_DATA_PATH"] = str(derived_data)
    env["BH_BUILD_CONFIGURATION"] = "Release"
    env["BH_ETA_HISTORY"] = str(out_dir / "eta_history.json")
    env["BH_PYTHON"] = sys.executable
    converter = load_converter()
    worktree_before = worktree_provenance()
    cases_report: dict[str, Any] = {}
    frozen_identity = verify_release_identity(
        derived_data,
        args.expected_release_binary_sha256,
        args.expected_release_metallib_sha256,
    )
    level_spectra: dict[str, dict[str, np.ndarray]] = {}
    level_quadrature_bounds: dict[str, dict[str, np.ndarray]] = {}
    for case in CASES:
        case_levels: dict[str, Any] = {}
        level_spectra[case.name] = {}
        level_quadrature_bounds[case.name] = {}
        comparison_reference_row = reference["cases"][case.name]["L2"]
        comparison_energy, comparison_width = spectral_grid(comparison_reference_row)
        for level in LEVELS:
            # Geometry, observer distance, and geodesic controls refine, but
            # every production collision field is converted on the identical
            # frozen L2 energy grid.  This prevents signed errors inside a
            # coarse spectral band from cancelling before the observed-order
            # calculation.
            reference_row = comparison_reference_row
            total = np.zeros(comparison_energy.size, dtype=np.float64)
            quadrature_bound = np.zeros(comparison_energy.size, dtype=np.float64)
            layer_reports: dict[str, Any] = {}
            for layer in LAYERS:
                layer_dir = out_dir / "production" / case.name / level.name / layer.name
                layer_dir.mkdir(parents=True, exist_ok=True)
                command = render_command(
                    case, level, layer, layer_dir, True
                )
                command_path = layer_dir / "render_command.json"
                log_path = layer_dir / "render.log"
                write_json(command_path, command)
                identity_before = verify_release_identity(
                    derived_data,
                    args.expected_release_binary_sha256,
                    args.expected_release_metallib_sha256,
                )
                run_logged(command, log_path, env)
                identity_after = verify_release_identity(
                    derived_data,
                    args.expected_release_binary_sha256,
                    args.expected_release_metallib_sha256,
                )
                spectrum, layer_report = convert_layer_spectrum(
                    converter,
                    layer_dir / "collisions.bin",
                    reference_row,
                    case,
                    level,
                    layer,
                    layer_dir / "observer_bin_averaged_photon_flux.h5",
                )
                layer_report["renderCommand"] = command
                layer_report["renderCommandSHA256"] = sha256(command_path)
                layer_report["renderLogSHA256"] = sha256(log_path)
                layer_report["releaseIdentityBefore"] = identity_before
                layer_report["releaseIdentityAfter"] = identity_after
                total += spectrum
                quadrature_bound += np.asarray(
                    layer_report["responseBinQuadrature"]["absoluteDifferencePerCm2SKeV"],
                    dtype=np.float64,
                )
                layer_reports[layer.name] = layer_report
            level_spectra[case.name][level.name] = total
            level_quadrature_bounds[case.name][level.name] = quadrature_bound
            ref = np.asarray(reference_row["photonFluxPerCm2SKeV"], dtype=np.float64)
            energy = comparison_energy
            widths = comparison_width
            rel = np.abs(total - ref) / ref
            prod_integrated = float(np.sum(total * energy * KEV_J * widths))
            ref_integrated = float(np.sum(ref * energy * KEV_J * widths))
            integrated_rel = abs(prod_integrated - ref_integrated) / ref_integrated
            case_levels[level.name] = {
                "energyKeV": energy.tolist(),
                "productionPhotonFluxPerCm2SKeV": total.tolist(),
                "kerrbbPhotonFluxPerCm2SKeV": ref.tolist(),
                "relativeError": rel.tolist(),
                "maxRelativeError": float(np.max(rel)),
                "p99RelativeError": float(np.percentile(rel, 99.0)),
                "integratedEnergyFluxRelativeError": integrated_rel,
                "productionEnergyGrid": "frozen-KERRBB-L2-384-bin-v1",
                "layers": layer_reports,
                "summedGL2GL4AbsoluteDifferenceBoundPerCm2SKeV":
                    quadrature_bound.tolist(),
                "promotionGateEvaluatedAtThisLevel": level.name == "L2",
            }
        cases_report[case.name] = case_levels

    convergence_report: dict[str, Any] = {}
    matrix_report: dict[str, Any] = {}
    convergence_pass = True
    matrix_pass = True
    for case in CASES:
        reference_rows = reference["cases"][case.name]
        row0, row1, row2 = (
            reference_rows["L0"],
            reference_rows["L1"],
            reference_rows["L2"],
        )
        q0 = level_spectra[case.name]["L0"]
        q1 = level_spectra[case.name]["L1"]
        q2 = level_spectra[case.name]["L2"]
        ref2 = np.asarray(row2["photonFluxPerCm2SKeV"], dtype=np.float64)
        ref_peak = float(np.max(ref2))
        fine_significant = ref2 >= REFERENCE_SIGNIFICANCE_FLOOR * ref_peak
        fine_scale = np.maximum(ref2, REFERENCE_SIGNIFICANCE_FLOOR * ref_peak)
        bin_convergence = convergence_triplet(q0, q1, q2, fine_scale)
        bin_pass_mask = np.asarray(bin_convergence["_passedArray"], dtype=bool)
        d12 = np.asarray(bin_convergence["_d12Array"], dtype=np.float64)
        l1_l2_relative = d12 / np.maximum(np.abs(q2), fine_scale)
        all_bin_convergence_pass = bool(np.all(bin_pass_mask))
        refinement_ceiling_pass = bool(
            np.all(l1_l2_relative[fine_significant] <= 5.0e-3)
        )

        production_integrated: list[float] = []
        reference_integrated: list[float] = []
        production_energy, production_width = spectral_grid(row2)
        for level in LEVELS:
            production_integrated.append(
                float(
                    np.sum(
                        level_spectra[case.name][level.name]
                        * production_energy
                        * KEV_J
                        * production_width
                    )
                )
            )
            energy, width = spectral_grid(reference_rows[level.name])
            reference_flux = np.asarray(
                reference_rows[level.name]["photonFluxPerCm2SKeV"], dtype=np.float64
            )
            reference_integrated.append(
                float(np.sum(reference_flux * energy * KEV_J * width))
            )
        integrated_project = convergence_triplet(
            production_integrated[0],
            production_integrated[1],
            production_integrated[2],
            reference_integrated[2],
        )
        integrated_reference = convergence_triplet(
            reference_integrated[0],
            reference_integrated[1],
            reference_integrated[2],
            reference_integrated[2],
        )
        integrated_refinement_ceiling = (
            abs(production_integrated[1] - production_integrated[2])
            / max(abs(production_integrated[2]), np.finfo(np.float64).tiny)
            <= 2.5e-3
        )
        convergence_gates = {
            "all_bins_have_monotonic_well_conditioned_or_roundoff_convergence":
                all_bin_convergence_pass,
            "scored_bins_l1_l2_difference_is_below_half_percent":
                refinement_ceiling_pass,
            "integrated_project_difference_decreases_monotonically":
                integrated_project["passed"],
            "integrated_reference_difference_decreases_monotonically":
                integrated_reference["passed"],
            "integrated_project_l1_l2_is_below_quarter_percent":
                integrated_refinement_ceiling,
        }
        convergence_report[case.name] = {
            "scope": (
                "composite simultaneous refinement of observer distance, nested image "
                "quadrature, and geodesic seed/tolerance/max-steps on one frozen "
                "L2 energy grid"
            ),
            "causalErrorSourceSeparationClaimAllowed": False,
            "reason": (
                "observer distance, image quadrature, and integrator axes change "
                "together; convergence can validate the composite observable but "
                "cannot attribute its error to one axis. The energy grid is frozen."
            ),
            "energyGrid": "identical frozen L2 384-bin grid at L0/L1/L2",
            "fineGridSignificantMask": fine_significant.tolist(),
            "fineGridL1L2RelativeDifference": l1_l2_relative.tolist(),
            "perFineBinCompositeConvergence": public_convergence_report(bin_convergence),
            "productionIntegratedEnergyFlux": production_integrated,
            "referenceIntegratedEnergyFlux": reference_integrated,
            "productionIntegratedConvergence":
                public_convergence_report(integrated_project),
            "referenceIntegratedConvergence":
                public_convergence_report(integrated_reference),
            "gates": convergence_gates,
            "passed": all(convergence_gates.values()),
        }
        convergence_pass = convergence_pass and all(convergence_gates.values())

        # Matrix-derived equality allowance on the finest output.  All three
        # production levels used these exact 384 bins, so epsilon is evaluated
        # independently in every fine bin.  No coarse-band error is repeated or
        # assumed to bound unresolved signed structure.
        project_epsilon_fine = np.asarray(
            bin_convergence["_epsilonArray"], dtype=np.float64
        )
        # KERRBB's 96/192/384 study refines only the dummy-response energy
        # discretization.  Its internal transfer table/grid is not exposed, so
        # there is no defensible reference epsilon to set to zero or insert into
        # the promotion formula.  The calculation below is intentionally a
        # project-side scoped agreement gate, never an NT-1 promotion gate.
        reference_internal_epsilon_available = False
        fine_energy, fine_width = spectral_grid(row2)
        tail_fine, tail_details = tail_upper_bound(fine_energy)
        quadrature_input_fine = level_quadrature_bounds[case.name]["L2"]
        significant = ref2 >= REFERENCE_SIGNIFICANCE_FLOOR * ref_peak
        hard_cap = np.where(
            significant,
            PER_BIN_LIMIT * ref2,
            NEAR_ZERO_ABS_PEAK_LIMIT * ref_peak,
        )
        roundoff_or_input_floor = np.maximum(
            PRODUCTION_FLOAT_INPUT_FLOOR_REL * np.maximum(ref2, 0.0),
            64.0 * np.finfo(np.float64).eps * ref_peak,
        )
        convergence_allowance = (
            3.0 * project_epsilon_fine + quadrature_input_fine + tail_fine
        )
        allowed = np.minimum(
            hard_cap, np.maximum(roundoff_or_input_floor, convergence_allowance)
        )
        delta = np.abs(q2 - ref2)
        bin_pass = delta <= allowed

        tail_integrated = float(
            np.sum(tail_fine * fine_energy * KEV_J * fine_width)
        )
        project_epsilon_integrated = float(
            np.asarray(integrated_project["_epsilonArray"])
        )
        quadrature_input_integrated = float(
            np.sum(quadrature_input_fine * fine_energy * KEV_J * fine_width)
        )
        integrated_roundoff_floor = max(
            PRODUCTION_FLOAT_INPUT_FLOOR_REL * reference_integrated[2],
            64.0 * np.finfo(np.float64).eps * reference_integrated[2],
        )
        integrated_convergence_allowance = (
            3.0 * project_epsilon_integrated
            + quadrature_input_integrated
            + tail_integrated
        )
        integrated_hard_cap = INTEGRATED_LIMIT * reference_integrated[2]
        integrated_allowed = min(
            integrated_hard_cap,
            max(integrated_roundoff_floor, integrated_convergence_allowance),
        )
        integrated_delta = abs(
            production_integrated[2] - reference_integrated[2]
        )
        matrix_gates = {
            "tail_remainder_is_closed_before_use": tail_details["passed"],
            "all_fine_bins_obey_project_side_scoped_allowance": bool(np.all(bin_pass)),
            "integrated_flux_obeys_project_side_scoped_allowance":
                integrated_delta <= integrated_allowed,
            "composite_production_convergence_passes":
                all(convergence_gates.values()),
        }
        matrix_report[case.name] = {
            "policy": (
                "scoped only: T=min(T_hard,max(T_floor,3*eps_project+"
                "eps_GL2_GL4+eps_outer_tail)); KERRBB internal-transfer epsilon is "
                "unknown, so this cannot satisfy the promotion formula"
            ),
            "referenceSignificanceFloorOfPeak": REFERENCE_SIGNIFICANCE_FLOOR,
            "productionPerBinConvergenceGrid":
                "same frozen KERRBB L2 384-bin grid at all three production levels",
            "kerrbbPerBinConvergenceClaimAllowed": False,
            "kerrbbIntegratedEnergyGridConvergenceUsedOnlyAsDiagnostic": True,
            "kerrbbInternalTransferEpsilonAvailable":
                reference_internal_epsilon_available,
            "promotionFormulaComplete": False,
            "nearZeroAbsolutePeakLimit": NEAR_ZERO_ABS_PEAK_LIMIT,
            "significantMask": significant.tolist(),
            "deltaPerCm2SKeV": delta.tolist(),
            "hardCapPerCm2SKeV": hard_cap.tolist(),
            "roundoffOrInputFloorPerCm2SKeV": roundoff_or_input_floor.tolist(),
            "projectEpsilonPerCm2SKeV": project_epsilon_fine.tolist(),
            "referenceInternalTransferEpsilonPerCm2SKeV": None,
            "responseBinQuadratureInputPerCm2SKeV": quadrature_input_fine.tolist(),
            "outerTailInputPerCm2SKeV": tail_fine.tolist(),
            "allowedPerCm2SKeV": allowed.tolist(),
            "binPassed": bin_pass.tolist(),
            "failedBinCount": int(np.count_nonzero(~bin_pass)),
            "integrated": {
                "delta": integrated_delta,
                "hardCap": integrated_hard_cap,
                "roundoffOrInputFloor": integrated_roundoff_floor,
                "projectEpsilon": project_epsilon_integrated,
                "referenceInternalTransferEpsilon": None,
                "responseBinQuadratureInput": quadrature_input_integrated,
                "outerTailInput": tail_integrated,
                "allowed": integrated_allowed,
                "passed": integrated_delta <= integrated_allowed,
            },
            "gates": matrix_gates,
            "passed": all(matrix_gates.values()),
        }
        matrix_pass = matrix_pass and all(matrix_gates.values())

    final_identity = verify_release_identity(
        derived_data,
        args.expected_release_binary_sha256,
        args.expected_release_metallib_sha256,
    )
    worktree_after = worktree_provenance()
    if worktree_after["snapshotSHA256"] != worktree_before["snapshotSHA256"]:
        raise RuntimeError("project worktree changed during the production benchmark")
    return {
        "executed": True,
        "frozenReleaseIdentity": frozen_identity,
        "finalReleaseIdentity": final_identity,
        "worktreeProvenance": worktree_before,
        "cases": cases_report,
        "productionConvergence": convergence_report,
        "productionConvergencePassed": convergence_pass,
        "matrixTolerance": matrix_report,
        "matrixTolerancePassed": matrix_pass,
        "scopedObservedSpectrumAgreementPassed": matrix_pass,
        "observerDistanceInfinityExtrapolationCertified": False,
        "observerDistanceScope": (
            "finite-safe 10000/20000/40000 M composite convergence only; the "
            "current binary32 Kerr RHS requires stable algebra before farther "
            "observer radii or an infinity-limit promotion claim"
        ),
        "finestExternalEqualityPassed": False,
        "externalPromotionPassed": False,
        "passed": matrix_pass and convergence_pass,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode", choices=("reference-only", "production"), default="reference-only"
    )
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--xspec-prefix", default=str(DEFAULT_XSPEC_PREFIX))
    parser.add_argument(
        "--derived-data", default="/private/tmp/BlackholeDD_nt1_frozen_release"
    )
    parser.add_argument("--expected-release-binary-sha256", default="")
    parser.add_argument("--expected-release-metallib-sha256", default="")
    parser.add_argument("--no-build", action="store_true")
    parser.add_argument("--xspec-worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--worker-request", default="", help=argparse.SUPPRESS)
    parser.add_argument("--worker-output", default="", help=argparse.SUPPRESS)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.xspec_worker:
        if not args.worker_request or not args.worker_output:
            raise SystemExit("XSPEC worker paths are required")
        return xspec_worker(Path(args.worker_request), Path(args.worker_output))

    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    worktree = worktree_provenance()
    host_toolchain = host_toolchain_provenance()
    reference, xspec_provenance = run_kerrbb_reference(
        Path(args.xspec_prefix).expanduser().resolve(), out_dir
    )
    fixtures = unit_fixtures()
    tail = add_tail_audit(reference)
    reference_convergence = reference_grid_convergence(reference)
    reference_ready = (
        fixtures["passed"]
        and tail["passed"]
        and reference_convergence["passed"]
        and xspec_provenance["pinsExact"]
    )

    production: dict[str, Any] = {"executed": False, "passed": False}
    if args.mode == "production":
        try:
            production = production_comparison(args, reference, out_dir)
        except Exception as exc:
            production = {
                "executed": False,
                "passed": False,
                "failureType": type(exc).__name__,
                "failure": str(exc),
            }

    # KERRBB's unexposed outer boundary and the pinned grtrans source mismatch
    # remain explicit.  The analytic KERRBB tail bound is the only allowed
    # bridge for the former; the latter is not numerically massaged.
    blockers = {
        "kerrbbOuterRadiusNotExposed": True,
        "kerrbbOuterTailBoundRequiredAndPassed": tail["passed"],
        "kerrbbInternalTransferGridRefinementExposed": False,
        "kerrbbInternalTransferErrorBoundAvailable": False,
        "kerrbbInternalPhysicalConstantValuesMachineExposed": False,
        "kerrbbReferenceLimitation": (
            "96/192/384 refines only the XSPEC dummy-response energy grid. "
            "KERRBB does not expose an internal transfer-table/grid refinement or "
            "error bound, so no zero reference epsilon is asserted."
        ),
        "grtransExactComparisonExecuted": False,
        "grtransPinnedCommit": "c76cb11fa1396516f38ba6f972c68fbb5b5ae984",
        "grtransBlocker": (
            "Pinned c76cb11 THINDISK+BBPOL hardcodes f_col=1.8 and uses a "
            "tabulated Chandrasekhar angular law; BB is isotropic; FBB has no "
            "calc_emissivity branch; its hard radial cutoff also differs from "
            "production's smooth outer taper. No correction or fit was applied."
        ),
        "kerrFarFieldStableAlgebraImplemented": False,
        "kerrFarFieldFloat32Limitation": (
            "The production Kerr RHS explicitly forms (Sigma*Delta)^2~r^8 in "
            "binary32. It overflows above approximately 65536 M; the prior "
            "100000/200000 M levels were invalid before ray tracing. This "
            "benchmark is capped at the fixture-verified 10000/20000/40000 M "
            "ladder until the RHS is algebraically rescaled."
        ),
        "observerDistanceInfinityLimitCertified": False,
    }
    scoped_pass = (
        args.mode == "production" and reference_ready and production["passed"]
    )
    report = {
        "schema": "nt1_matched_observer_spectrum_benchmark_v2",
        "benchmark": "NT-1 KERRBB matched observer spectrum",
        "status": "PASS-SCOPED / FAIL-PROMOTION" if scoped_pass else (
            "PROVISIONAL-REFERENCE-ONLY" if args.mode == "reference-only" and reference_ready
            else "FAIL-SCOPED"
        ),
        "passed": scoped_pass,
        "scopedKerrbbAgreementPassed": scoped_pass,
        "nt1Promotion": False,
        "scientificPromotionPassed": False,
        "fullScientificRendererPromotion": False,
        "mode": args.mode,
        "referencePreparationPassed": reference_ready,
        "frozenConventions": {
            "massSolar": MASS_SOLAR,
            "massKg": MASS_KG,
            "mdotEdd": MDOT_EDD,
            "radiativeEfficiencyParameter": RADIATIVE_EFFICIENCY_PARAMETER,
            "mdotConvention": "(mdotEdd/eta)*2*pi*r_s*c/kappa_es",
            "distanceKpc": TARGET_DISTANCE_KPC,
            "inclinationDeg": 45.0,
            "fCol": F_COL,
            "limbLaw": "0.5+0.75*mu; one-face hemispheric-flux-normalized",
            "innerTorqueEta": 0.0,
            "returningRadiationFlag": 0,
            "outerRadiusRs": OUTER_RADIUS_RS,
            "outerRadiusM": OUTER_RADIUS_M,
            "productionOuterRadiusMapping": "re=P.rs*rcp; rcp=2048 R_s => 4096 GM/c^2",
            "outerTaperStartsM": TAIL_START_M,
            "energyRangeKeV": [ENERGY_MIN_KEV, ENERGY_MAX_KEV],
            "perBinRelativeLimit": PER_BIN_LIMIT,
            "integratedEnergyFluxRelativeLimit": INTEGRATED_LIMIT,
            "tailPerBinReservedBudget": TAIL_PER_BIN_BUDGET,
            "tailIntegratedReservedBudget": TAIL_INTEGRATED_BUDGET,
        },
        "cases": [asdict(case) for case in CASES],
        "levels": [asdict(level) for level in LEVELS],
        "nestedScreens": [asdict(layer) for layer in LAYERS],
        "convergenceDesign": {
            "kind": "composite-simultaneous-refinement-v1",
            "axesChangedTogether": [
                "finite observer radius toward infinity within the binary32-safe 10000/20000/40000 M ladder",
                "nested image-plane midpoint quadrature",
                "geodesic h/tolerance/max-steps",
            ],
            "productionEnergyGrid":
                "frozen L2 384-bin grid shared exactly by L0/L1/L2",
            "referenceEnergyGridStudy":
                "KERRBB 96/192/384 dummy-response bins; energy discretization diagnostic only",
            "referenceInternalTransferConvergenceAvailable": False,
            "observerDistanceInfinityExtrapolationCertified": False,
            "observerDistanceScope": (
                "Composite finite-distance refinement only. It estimates project-side "
                "truncation on the declared ladder but does not certify the asymptotic "
                "infinity limit; stable Kerr RHS algebra is required first."
            ),
            "responseBinObservable": (
                "photon flux integrated over each XSPEC response bin and divided by bin width"
            ),
            "responseBinQuadrature": {
                "refinementOrder": BIN_QUADRATURE_ORDERS[0],
                "productionOrder": BIN_QUADRATURE_ORDERS[1],
                "centerSamplingAllowed": False,
                "significantRelativeRefinementLimit":
                    BIN_QUADRATURE_SIGNIFICANT_REL_LIMIT,
                "nearZeroPeakRefinementLimit": BIN_QUADRATURE_NEAR_ZERO_PEAK_LIMIT,
                "integratedRefinementLimit": BIN_QUADRATURE_INTEGRATED_REL_LIMIT,
            },
            "causalErrorSourceSeparationClaimAllowed": False,
            "policy": (
                "L1-L2 must decrease from L0-L1; observed order and Richardson "
                "epsilon require a well-conditioned denominator; roundoff cases "
                "are classified explicitly; external tolerance follows docs/realism/14"
            ),
        },
        "unitFixtures": fixtures,
        "xspecProvenance": xspec_provenance,
        "kerrbbGridConvergence": reference_convergence,
        "outerTailAudit": tail,
        "production": production,
        "blockers": blockers,
        "provenance": {
            "benchmarkScript": str(Path(__file__).resolve()),
            "benchmarkScriptSHA256": sha256(Path(__file__).resolve()),
            "runPipelineSHA256": sha256(RUN_PIPELINE),
            "spectralConverterSHA256": sha256(SPECTRAL_CONVERTER),
            "xspecPreparationScriptSHA256": sha256(XSPEC_PREPARER),
            "invocation": [
                str(Path(sys.executable).resolve()),
                str(Path(__file__).resolve()),
                *sys.argv[1:],
            ],
            "workingDirectory": str(Path.cwd().resolve()),
            "hostToolchain": host_toolchain,
            "worktree": worktree,
        },
        "claims": {
            "referenceOnlyCanPassNT1": False,
            "staleReleaseCanPass": False,
            "releaseIdentityCheckedBeforeAndAfterEveryRender":
                bool(production.get("executed", False)),
            "normalizationFitted": False,
            "sourceLawCorrectedPostHoc": False,
            "productionRendererSpectrumCompared": bool(production.get("executed", False)),
            "productionCommonL2EnergyGridRequired": True,
            "legacyCoarseEpsilonRepeatAllowed": False,
            "kerrbbPerBinConvergenceClaimAllowed": False,
            "kerrbbIntegratedEnergyGridConvergenceClaimAllowed": True,
            "kerrbbInternalTransferConvergenceClaimAllowed": False,
            "kerrbbReferenceEpsilonAssumedZero": False,
            "responseBinCenterSampleAllowed": False,
            "grtransMatchedObserverSpectrumExecuted": False,
            "kerrFarFieldStableAlgebraImplemented": False,
            "observerDistanceInfinityLimitCertified": False,
            "scientificPromotionPassed": False,
        },
    }
    report_path = out_dir / "nt1_matched_observer_spectrum_metrics.json"
    write_json(report_path, report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "passed": report["passed"],
                "referencePreparationPassed": reference_ready,
                "productionExecuted": production["executed"],
                "report": str(report_path),
            },
            indent=2,
            sort_keys=True,
        )
    )
    # Reference preparation is a successful non-promotion mode.  Production
    # mode is a hard scoped-agreement gate: any failed gate remains a nonzero
    # failure, while missing KERRBB internal convergence and grtrans keep
    # scientific promotion false even when the scoped command succeeds.
    if args.mode == "reference-only":
        return 0 if reference_ready else 1
    return 0 if scoped_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
