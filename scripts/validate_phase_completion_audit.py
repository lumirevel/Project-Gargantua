#!/usr/bin/env python3
"""Audit Phase 0-6 and GUI completion evidence.

This script is stricter than validate_phase_readiness.py. Readiness checks that
the contract surface exists; this audit records whether the full active goal can
be considered complete. It intentionally fails while required end-state gaps
remain.
"""

from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

from gargantua_gui_contract import launcher_sources_text


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_phase_completion_audit.json")
DEFAULT_COMMAND_TIMEOUT_SECONDS = 1_800.0
MIN_COMMAND_TIMEOUT_SECONDS = 30.0
MAX_COMMAND_TIMEOUT_SECONDS = 14_400.0


def env_flag(name: str) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if raw in ("", "0", "false", "no"):
        return False
    if raw in ("1", "true", "yes"):
        return True
    raise SystemExit(f"{name} must be one of 0/1, false/true, or no/yes")


def command_timeout_seconds() -> float:
    raw = os.environ.get("BH_PHASE_AUDIT_COMMAND_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_COMMAND_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError as error:
        raise SystemExit(
            "BH_PHASE_AUDIT_COMMAND_TIMEOUT_SECONDS must be a finite number"
        ) from error
    if not (MIN_COMMAND_TIMEOUT_SECONDS <= value <= MAX_COMMAND_TIMEOUT_SECONDS):
        raise SystemExit(
            "BH_PHASE_AUDIT_COMMAND_TIMEOUT_SECONDS must be between "
            f"{MIN_COMMAND_TIMEOUT_SECONDS:g} and {MAX_COMMAND_TIMEOUT_SECONDS:g}"
        )
    return value


def output_tail(value: str | bytes | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    return value.strip().splitlines()[-20:]


def resolve_validation_python() -> str:
    """Select an interpreter that can import the numerical validation stack."""
    candidates = [
        os.environ.get("BH_PYTHON", ""),
        sys.executable,
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
        "/usr/bin/python3",
    ]
    seen: set[str] = set()
    for candidate in candidates:
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        try:
            probe = subprocess.run(
                [candidate, "-c", "import numpy, h5py"],
                cwd=str(ROOT),
                text=True,
                capture_output=True,
                timeout=15.0,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if probe.returncode == 0:
            return candidate
    raise SystemExit(
        "no Python interpreter with working numpy and h5py modules; set BH_PYTHON"
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def product_file_identity(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"path": str(path), "exists": False, "bytes": None, "sha256": None}
    return {
        "path": str(path),
        "exists": True,
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
    }


def renderer_product_paths(derived_data: Path) -> tuple[Path, Path]:
    """Resolve the sole Release product pair admitted by this full audit.

    Every ``--no-build`` child inherits ``BH_DERIVED_DATA_PATH``.  Letting a
    subset of direct-binary gates point at a frozen or manually selected pair
    would silently mix two products in one report, so the completion audit
    deliberately rejects those legacy overrides.  Frozen-product validators
    remain useful as standalone evidence; this aggregate audit is bound to one
    complete DerivedData tree.
    """
    forbidden_overrides = (
        "BH_PHASE_AUDIT_FROZEN_PRODUCT",
        "BH_PHASE_AUDIT_RENDERER_BINARY",
        "BH_PHASE_AUDIT_RENDERER_METALLIB",
    )
    enabled = [name for name in forbidden_overrides if os.environ.get(name, "").strip()]
    if enabled:
        raise SystemExit(
            "phase completion audit requires one BH_DERIVED_DATA_PATH; unset "
            + ", ".join(enabled)
        )
    product_dir = derived_data / "Build/Products/Release"
    return product_dir / "Blackhole", product_dir / "default.metallib"


def motion4d_product_args(binary: Path, metallib: Path) -> list[str]:
    """Bind Motion4D to the exact executable/metallib bytes now on disk."""
    args = [
        "--binary",
        str(binary),
        "--metallib",
        str(metallib),
    ]
    # Let the child validator report a missing product as an ordinary failed
    # command so the completion audit still writes its full blocking report.
    if binary.is_file() and metallib.is_file():
        args += [
            "--expected-binary-sha256",
            sha256(binary),
            "--expected-metallib-sha256",
            sha256(metallib),
        ]
    return args


def run(cmd: list[str]) -> dict[str, Any]:
    timeout_seconds = command_timeout_seconds()
    if env_flag("BH_PHASE_AUDIT_DRY_RUN"):
        return {
            "command": cmd,
            "returncode": None,
            "stdout_tail": [],
            "stderr_tail": [],
            "passed": False,
            "skipped": True,
            "timed_out": False,
            "timeout_seconds": timeout_seconds,
        }
    process = subprocess.Popen(
        cmd,
        cwd=str(ROOT),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
    except subprocess.TimeoutExpired:
        # Validators can spawn run_pipeline, xcodebuild, compilers, and external
        # references. Terminate the whole isolated process group so a timed-out
        # audit gate cannot leave those descendants running in the background.
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            stdout, stderr = process.communicate(timeout=5.0)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            stdout, stderr = process.communicate()
        return {
            "command": cmd,
            "returncode": 124,
            "stdout_tail": output_tail(stdout),
            "stderr_tail": output_tail(stderr),
            "passed": False,
            "skipped": False,
            "timed_out": True,
            "timeout_seconds": timeout_seconds,
        }
    return {
        "command": cmd,
        "returncode": process.returncode,
        "stdout_tail": output_tail(stdout),
        "stderr_tail": output_tail(stderr),
        "passed": process.returncode == 0,
        "skipped": False,
        "timed_out": False,
        "timeout_seconds": timeout_seconds,
    }


def text(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def has_all(haystack: str, needles: list[str]) -> bool:
    return all(needle in haystack for needle in needles)


def item(
    key: str,
    requirement: str,
    evidence: str,
    status: str,
    passed: bool,
    next_step: str = "",
) -> dict[str, Any]:
    effective_status = status if passed else "failed"
    return {
        "key": key,
        "requirement": requirement,
        "evidence": evidence,
        "status": effective_status,
        "passed": passed,
        "next_step": next_step,
    }


def main() -> None:
    dry_run = env_flag("BH_PHASE_AUDIT_DRY_RUN")
    per_command_timeout = command_timeout_seconds()
    python = resolve_validation_python()
    # Validators that invoke run_pipeline.sh spawn additional Python bridge
    # tools. Propagate the probed interpreter through that entire subprocess
    # tree instead of only using it for the top-level validator.
    os.environ["BH_PYTHON"] = python
    # The first production renderer gate below performs a real build into this
    # path. Every later --no-build gate reuses that same fresh binary, avoiding
    # the stale-.DerivedData false failures that previously invalidated the
    # completion audit.
    os.environ.setdefault("BH_DERIVED_DATA_PATH", "/private/tmp/bh_phase_completion_DerivedData")
    derived_data = Path(os.environ["BH_DERIVED_DATA_PATH"]).expanduser().resolve()
    if not derived_data.is_relative_to(Path("/private/tmp")):
        raise SystemExit("BH_DERIVED_DATA_PATH must remain under /private/tmp")
    os.environ["BH_DERIVED_DATA_PATH"] = str(derived_data)
    renderer_binary, renderer_metallib = renderer_product_paths(derived_data)
    phase1_derived_data = Path(
        os.environ.get(
            "BH_PHASE_AUDIT_KERR_PHASE1_DERIVED_DATA_PATH",
            "/private/tmp/bh_phase_completion_KerrPhase1_DerivedData",
        )
    ).expanduser().resolve()
    if not phase1_derived_data.is_relative_to(Path("/private/tmp")):
        raise SystemExit(
            "BH_PHASE_AUDIT_KERR_PHASE1_DERIVED_DATA_PATH must remain under /private/tmp"
        )
    if phase1_derived_data == derived_data:
        raise SystemExit(
            "Kerr Phase-1 opt-in build must use a different DerivedData path from "
            "the audited production Release product"
        )
    phase2_derived_data = Path(
        os.environ.get(
            "BH_PHASE_AUDIT_KERR_PHASE2_DERIVED_DATA_PATH",
            "/private/tmp/bh_phase_completion_KerrPhase2_DerivedData",
        )
    ).expanduser().resolve()
    if not phase2_derived_data.is_relative_to(Path("/private/tmp")):
        raise SystemExit(
            "BH_PHASE_AUDIT_KERR_PHASE2_DERIVED_DATA_PATH must remain under /private/tmp"
        )
    if phase2_derived_data in (derived_data, phase1_derived_data):
        raise SystemExit(
            "Kerr Phase-2 opt-in build must use a separate DerivedData path"
        )
    phase_state = text("docs/realism/13_phase0_to_phase6_execution_state.md")
    source_docs = text("docs/source_models.md")
    render_modes = text("docs/realism/09_render_modes.md")
    gui_manifest = text("docs/realism/gui_option_manifest_v1.json")
    gui_launcher = launcher_sources_text()

    commands = {
        "phase_readiness": run([python, "scripts/validate_phase_readiness.py"]),
        "contract_docs": run([python, "scripts/validate_realism_contract_docs.py"]),
        "geodesic_scalar": run([python, "scripts/validate_geodesic_scalar_baseline.py", "--fail-on-contract-gaps"]),
        "backward_ray_sign": run([python, "scripts/validate_backward_ray_sign_convention.py", "--out-dir", "/private/tmp/bh_phase_completion_backward_sign"]),
        "production_metric_observer": run([
            python,
            "scripts/validate_production_metric_observer_limit.py",
            "--width",
            "48",
            "--height",
            "27",
            "--derived-data",
            str(derived_data),
        ]),
        "production_observer_tetrad": run([
            python,
            "scripts/validate_production_observer_tetrad.py",
            "--derived-data",
            os.environ["BH_DERIVED_DATA_PATH"],
            "--binary",
            str(renderer_binary),
            "--out-dir",
            "/private/tmp/bh_phase_completion_observer_tetrad",
            "--no-build",
            "--quiet-renderer",
        ]),
        "ray_terminal": run([
            python,
            "scripts/validate_ray_terminal_classification.py",
            "--derived-data",
            str(derived_data),
            "--no-build",
        ]),
        "terminal_debug_specialization": run([
            python,
            "scripts/validate_terminal_debug_pipeline_specialization.py",
            "--binary",
            str(renderer_binary),
            "--out-dir",
            "/private/tmp/bh_phase_completion_terminal_debug_specialization",
        ]),
        "kerr_signed_launch_phase2": run([
            python,
            "scripts/validate_kerr_signed_launch_phase2.py",
            "--derived-root",
            str(phase2_derived_data),
            "--out-dir",
            "/private/tmp/bh_phase_completion_kerr_signed_launch_phase2",
        ]),
        "signed_kerr_ray_constants_stage0": run([
            python,
            "scripts/validate_signed_kerr_ray_constants_reference.py",
            "--out-dir",
            "/private/tmp/bh_phase_completion_signed_kerr_constants",
        ]),
        "kerr_ray_constants_phase1_adapter": run([
            python,
            "scripts/validate_kerr_ray_constants_phase1.py",
            "--derived-root",
            str(phase1_derived_data),
            "--out-dir",
            "/private/tmp/bh_phase_completion_kerr_constants_phase1",
            "--baseline-product-dir",
            str(derived_data / "Build/Products/Release"),
            "--candidate-product-dir",
            str(phase1_derived_data / "Build/Products/Release"),
        ]),
        "mass_scaling": run([
            python,
            "scripts/validate_black_hole_mass_scaling.py",
            "--derived-data",
            str(derived_data),
            "--no-build",
        ]),
        "invalid_redshift": run([python, "scripts/validate_invalid_redshift_rejection.py"]),
        "covariant_transfer_reference": run([
            python,
            "scripts/validate_covariant_transfer_reference.py",
            "--out-dir",
            "/private/tmp/bh_phase_completion_covariant_transfer",
            "--quiet",
        ]),
        "source_registry": run([python, "scripts/validate_source_model_registry.py"]),
        "mri_atlas": run([python, "scripts/validate_shearing_box_atlas.py"]),
        "mri_temporal": run([python, "scripts/validate_mri_temporal_atlas.py"]),
        "mri_autoprepare": run([python, "scripts/validate_mri_source_autoprepare.py"]),
        "mri_bootstrap_morphology": run([python, "scripts/validate_mri_bootstrap_morphology.py", "--require-data"]),
        "grmhd_coordinates": run([python, "scripts/validate_grmhd_coordinate_mapping.py"]),
        "grmhd_primitive_vectors": run([python, "scripts/validate_grmhd_primitive_vectors.py", "--require-primary-source"]),
        "grmhd_source_fidelity": run([python, "scripts/validate_grmhd_source_fidelity.py"]),
        "grmhd_physical_units": run([python, "scripts/validate_grmhd_physical_units.py", "--require-real"]),
        "grmhd_production_units": run([
            python,
            "scripts/validate_grmhd_production_units.py",
            "--derived-data",
            os.environ["BH_DERIVED_DATA_PATH"],
            "--binary",
            str(renderer_binary),
            "--out-dir",
            "/private/tmp/bh_phase_completion_grmhd_production_units",
            "--no-build",
        ]),
        "nt_flux_sim5": run([python, "scripts/benchmark_nt_flux_sim5.py", "--out-dir", "/private/tmp/bh_phase_completion_nt_flux"]),
        "nt_luminosity_sim5": run([python, "scripts/benchmark_nt_luminosity_sim5.py", "--out-dir", "/private/tmp/bh_phase_completion_nt_luminosity"]),
        "bolometric_branch_ledger_stage0": run([
            python,
            "scripts/validate_bolometric_branch_ledger_reference.py",
            "--out-dir",
            "/private/tmp/bh_phase_completion_bolometric_branch_ledger",
        ]),
        "returning_radiation_multibounce": run([python, "scripts/validate_returning_radiation_multibounce.py"]),
        "scientific_raw_purity": run([python, "scripts/validate_scientific_raw_purity.py"]),
        "scientific_effect_rejection": run([python, "scripts/validate_scientific_camera_effect_rejection.py", "--no-build"]),
        "observer_scalar_reference": run([python, "scripts/validate_observer_scalar_reference.py", "--out-dir", "/private/tmp/bh_phase_completion_observer_scalar"]),
        "observer_worldline_reference": run([python, "scripts/validate_observer_worldline_reference.py", "--out-dir", "/private/tmp/bh_phase_completion_observer_worldline"]),
        "production_observer_worldline": run([
            python,
            "scripts/validate_production_observer_worldline.py",
            "--derived-data",
            os.environ["BH_DERIVED_DATA_PATH"],
            "--binary",
            str(renderer_binary),
            "--out-dir",
            "/private/tmp/bh_phase_completion_production_observer_worldline",
            "--no-build",
            "--skip-scalar-reference",
        ]),
        "observer_worldline_gyoto": run([
            python,
            "scripts/benchmark_observer_worldline_gyoto.py",
            "--out-dir",
            "/private/tmp/bh_phase_completion_observer_worldline_gyoto",
            "--production-readback",
            "/private/tmp/bh_phase_completion_production_observer_worldline/rolling_n4_readback.json",
            "--quiet",
        ]),
        "observer_worldline_motion4d": run([
            python,
            "scripts/benchmark_observer_worldline_motion4d.py",
            "--out-dir",
            "/private/tmp/bh_phase_completion_observer_worldline_motion4d",
            "--quiet",
            *motion4d_product_args(renderer_binary, renderer_metallib),
        ]),
        "observer_gyoto_event_scoped": run([python, "scripts/benchmark_observer_gyoto.py", "--out-dir", "/private/tmp/bh_phase_completion_observer_gyoto"]),
        "camera_diffraction_energy": run([python, "scripts/validate_camera_diffraction_energy.py"]),
        "camera_photon_stage0": run([python, "scripts/validate_camera_photon_budget_reference.py"]),
        "camera_absolute_spectral_reference": run([
            python,
            "scripts/validate_absolute_spectral_camera_raw.py",
            "--out-dir",
            "/private/tmp/bh_phase_completion_camera_absolute_spectral",
        ]),
        "production_thin_spectral_bridge": run([
            python,
            "scripts/validate_production_thin_surface_spectrum.py",
            "--derived-data",
            os.environ["BH_DERIVED_DATA_PATH"],
            "--out-dir",
            "/private/tmp/bh_phase_completion_production_thin_spectral",
            "--no-build",
            "--quiet",
        ]),
        "camera_raw_sidecar": run([python, "scripts/validate_camera_raw_sidecar.py", "--width", "64", "--height", "36", "--no-build"]),
        "transfer_same_tetrad": run([python, "scripts/validate_transfer_same_tetrad_renderer_fixture.py", "--width", "64", "--height", "36", "--no-build"]),
        "grmhd_presentation_sample": run([
            python,
            "Blackhole/scripts/build_sample_hdf5.py",
            "--output",
            "/private/tmp/bh_phase_completion_grmhd_presentation_sample.h5",
            "--nr",
            "16",
            "--nth",
            "12",
            "--nphi",
            "24",
        ]),
        "grmhd_presentation_suite": run([
            python,
            "scripts/validate_grmhd_presentation_fixture.py",
            "--suite",
            "--require-data",
            "--suite-disk-hdf5",
            "/private/tmp/bh_phase_completion_grmhd_presentation_sample.h5",
            "--width",
            "48",
            "--height",
            "27",
            "--no-build",
        ]),
        "gui_manifest": run([python, "scripts/validate_gui_option_manifest.py"]),
        "gui_matrix": run([python, "scripts/validate_gui_command_matrix.py"]),
        "gui_primary_target": run([python, "scripts/validate_gui_primary_target.py"]),
    }

    requirements = [
        item(
            "observer_scalar_stage0_reference",
            "Static, ZAMO, signed circular, boosted, and accelerated observer equations have a strict binary64 Stage-0 reference before production integration.",
            "validate_observer_scalar_reference.py gates timelike normalization, tetrad Gram/orientation, q=-k and frequency signs, aberration, invalid-state rejection, Fermi-Walker transport, Thomas precession, and exact-axis limiting patches. It explicitly does not claim Metal or Gyoto promotion.",
            "complete",
            commands["observer_scalar_reference"]["passed"],
        ),
        item(
            "observer_worldline_stage0_reference",
            "Proper-time worldline, covariant acceleration, transported attitude, and shutter-event equations have an executable binary64 scalar gate before production integration.",
            "validate_observer_worldline_reference.py checks Minkowski/Schwarzschild/signed-Kerr paths, dx/dtau=u, a=D u/dtau, geodesic versus accelerated declarations, horizon-regular Schwarzschild radial freefall, exact Kerr circular roots, ZAMO u_phi=0, parallel/Fermi-Walker refinement without re-orthonormalization, exact Thomas and Schwarzschild de-Sitter angles, proper-time shutter convergence, and fail-closed domains. It explicitly records that Metal, slow light, external worldlines, and a standalone Lense-Thirring observable are not tested.",
            "complete",
            commands["observer_worldline_reference"]["passed"]
            and has_all(
                text("scripts/validate_observer_worldline_reference.py"),
                [
                    "worldlines_are_parameterized_by_proper_time",
                    "schwarzschild_de_sitter_precession_exact",
                    "proper_time_shutter_quadrature_refines",
                    "productionSwiftMetalExecuted",
                    "obsWorldlinePromotionAllowed",
                ],
            ),
            "Implement the same sampled worldline, transport, and shutter-event contract in production, then compare exported samples against two independent references.",
        ),
        item(
            "observer_tetrad_single_event_production",
            "Every production primary-ray route consumes one versioned, metric-normalized observer event/tetrad and contracts the actual observer energy without source or presentation compensation.",
            "validate_production_observer_tetrad.py executes the Release Swift/Metal path for legacy static/ZAMO, explicit static/ZAMO, signed circular, and custom radial/polar/azimuthal boosts. It compares all raw initialized rays to the binary64 oracle, checks ABI/layout metadata, and hard-rejects invalid domains. This is single-event OBS-TETRAD evidence only, not OBS-WORLDLINE transport.",
            "complete",
            commands["production_observer_tetrad"]["passed"],
            "Add freefall/custom-axis edge constructors and a direct production-to-external endpoint corpus before full OBS-TETRAD promotion.",
        ),
        item(
            "observer_gyoto_event_scoped",
            "OBS-0 finite Kerr-BL static/ZAMO/signed-circular observer events, mapped screen tetrads, and local null-ray constants agree with a pinned independent Gyoto implementation.",
            "benchmark_observer_gyoto.py directly links the pristine pinned Gyoto KerrBL object/public API and compares 690 event-ray cases. This is PASS-SCOPED only: the Apple-Clang library-only artifact does not exercise Gyoto trajectory integration, terminal states, CLI images, a moving worldline, or production Metal.",
            "complete",
            commands["observer_gyoto_event_scoped"]["passed"]
            and has_all(
                text("scripts/benchmark_observer_gyoto.py"),
                [
                    "externalGyotoCodeExecuted",
                    "integratedGeodesicCompared",
                    "libraryOnlyBuild",
                    "fullBuildBlocker",
                    "forbiddenClaim",
                ],
            ),
            "Repeat the event corpus with Gyoto's supported coherent compiler stack, then add independently converged trajectory/end-point and transported-worldline comparisons before OBS-1 promotion.",
        ),
        item(
            "observer_worldline_production_external_2of2_scoped",
            "The admitted fast-light thin-surface moving-camera path executes a proper-time production worldline and agrees with two pinned independent transported-worldline families over their frozen circular and accelerated-circular corpora.",
            "validate_production_observer_worldline.py runs the Release Swift/Metal sampled-worldline/shutter path and exports every rolling event. benchmark_observer_worldline_gyoto.py executes pinned Gyoto's public timelike Worldline and parallelTransport APIs for external family 1/2. benchmark_observer_worldline_motion4d.py independently executes pinned Motion4D geodesic/parallel and prescribed-worldline Fermi-Walker APIs for Schwarzschild and signed-Kerr cases, including accelerated circular schedules, as external family 2/2. The Motion4D command is hash-bound to the selected renderer executable/metallib pair. All results remain PASS-SCOPED and explicitly forbid broad OBS-1 promotion.",
            "complete",
            commands["production_observer_worldline"]["passed"]
            and commands["observer_worldline_gyoto"]["passed"]
            and commands["observer_worldline_motion4d"]["passed"]
            and has_all(
                text("scripts/validate_production_observer_worldline.py"),
                [
                    "production_observer_worldline_validation_v1",
                    "production_schedule_x_u_a_tetrad_matches_independent_oracle",
                    "fullObserverWorldlineScientificPromotionAllowed",
                ],
            )
            and has_all(
                text("scripts/benchmark_observer_worldline_gyoto.py"),
                [
                    "externalGyotoCodeExecuted",
                    "productionSwiftMetalReadbackCompared",
                    "scientificPromotionPassed",
                ],
            )
            and has_all(
                text("scripts/benchmark_observer_worldline_motion4d.py"),
                [
                    "observerWorldlineExternalFamilyOrdinal",
                    "externalTransportedWorldlineFamilyCount",
                    "broadOBS1Promotion",
                    "horizon-regular freefall",
                    "volume/GRMHD/ray-bundle timing",
                    "exact-coplanar transfer",
                ],
            ),
            "Add production horizon-regular freefall, slow light, volume/GRMHD/ray-bundle timing, and a physical exact-coplanar prescription before broad OBS-1 promotion.",
        ),
        item(
            "camera_photon_budget_stage0_reference",
            "The absolute spectral-radiance to photoelectron equation has a strict analytic/scaling/noise reference before production integration.",
            "validate_camera_photon_budget_reference.py gates wavelength integration, pixel etendue, radiance/shutter/QE/f-number/pitch scaling, Poisson mean=variance, and ISO-after-collection semantics. It explicitly does not consume the current RGB linear32 buffer or claim a production calibrated sensor.",
            "complete",
            commands["camera_photon_stage0"]["passed"],
        ),
        item(
            "camera_absolute_spectral_hdf5_reference",
            "A strict HDF5 observer-frame spectral-radiance fixture reaches wavelength-dependent RGGB expected electrons, stochastic sensor electrons, and ADC values without RGB inversion or frame-percentile calibration.",
            "validate_absolute_spectral_camera_raw.py checks the analytic wavelength integral, exact RGGB channel mapping, shutter/f-number/pixel-pitch scaling, ISO-after-collection invariance, Poisson mean/variance, output sizes, provenance, and hard rejection of missing units. This is a reference converter gate, not production tracer spectral export or measured-sensor validation.",
            "complete",
            commands["camera_absolute_spectral_reference"]["passed"],
            "Connect every production surface/volume tracer to the same unit- and frame-tagged spectral HDF5 schema, then run a measured EMVA-style sensor corpus.",
        ),
        item(
            "production_thin_spectral_hdf5_bridge",
            "The production clean Page--Thorne thin surface exports authoritative T_eff, invariant mu_emit, and g into observer-frame spectral HDF5 and an absolute ideal-sensor RAW without unresolved rays becoming black pixels.",
            "validate_production_thin_surface_spectrum.py executes Release Metal collision64 for Schwarzschild and Kerr spins +0.9/-0.9, gates equatorial hit coordinates and the operation-linked Page--Thorne temperature, rejects terminal classes outside hit/capture/escape, and runs the strict HDF5-to-ideal-RGGB converter. This is a clean thin-surface bridge only, not a KERRBB/grtrans observer-spectrum or measured-camera promotion.",
            "complete",
            commands["production_thin_spectral_bridge"]["passed"],
            "Add shared external observed spectra and extend the same unit/frame contract to returning-radiation, atmosphere, and volume/GRMHD sources before broad promotion.",
        ),
        item(
            "nt_local_flux_sim5_scoped",
            "The production Page-Thorne local one-face flux equation is numerically stable at the zero-torque edge and agrees with a pinned independent implementation over signed spin.",
            "benchmark_nt_flux_sim5.py compiles pinned SIM5 disk_nt_r_min/disk_nt_flux and compares an operation-linked binary32 mirror without peak normalization. The scoped gate covers local flux only, not GPU scalar readback, annular luminosity, or observer spectra.",
            "complete",
            commands["nt_flux_sim5"]["passed"],
        ),
        item(
            "nt_integrated_energy_sim5_scoped",
            "The two-face Page-Thorne source integrates to the zero-torque binding-energy efficiency and the production float equation agrees with pinned SIM5 without peak normalization.",
            "benchmark_nt_luminosity_sim5.py integrates compiled SIM5 local flux with the proper -u_t energy factor, checks log-radius convergence, distinguishes SIM5's intentional r_ISCO+1e-3M edge from production's exact ISCO, and gates L/(Mdot c^2). This remains a local-source PASS-SCOPED result, not an observer spectrum or body/skin/corona bolometric ledger.",
            "complete",
            commands["nt_luminosity_sim5"]["passed"],
            "Add direct Metal scalar readback, grtrans annular agreement, photon capture/returning transfer, and normalized branch spectra before full NT-0/NT-1 promotion.",
        ),
        item(
            "bolometric_branch_ledger_stage0_scoped",
            "The emitted-frame body/skin/corona/advected branch ledger has an SI binary64 equation oracle with full-spectrum, frequency-Jacobian, color-correction, angular, and symmetric two-face closure gates.",
            "validate_bolometric_branch_ledger_reference.py closes the test-only F_acc ledger and normalized F_lambda/F_nu shapes, verifies f_col^-4 dilution and flux-normalized limb laws, and rejects policy/disclosure mutations. It deliberately reports productionAssessment=FAIL-PROMOTION because profiles 5/6 still equalize visible luminance, export no production per-cell bolometric ledger, and have no physical skin/corona dissipation spectra.",
            "complete",
            commands["bolometric_branch_ledger_stage0"]["passed"]
            and has_all(
                text("scripts/validate_bolometric_branch_ledger_reference.py"),
                [
                    '"productionAssessment": "FAIL-PROMOTION"',
                    '"productionScientificPromotionPassed": False',
                    "stage0_frequency_shapes_integrate_to_one_with_jacobian",
                    "GPU or exported per-cell ledgers",
                ],
            ),
            "Add source-owned F_acc/F_advected, physical skin/corona spectra and dissipation, production per-cell and annulus SI ledgers, and an independent energy/spectrum comparison before any profile-5/6 promotion.",
        ),
        item(
            "returning_radiation_multibounce_internal_scoped",
            "Experimental returning radiation propagates reprocessed power through a radius-resolved multi-generation transfer operator with explicit directional and control-volume ledgers.",
            "validate_returning_radiation_multibounce.py compiles the Swift implementation and gates the frozen pre-change first bounce, exact synthetic one-through-four-generation recurrence, the actual generation chain, nonnegative finite arrays, directional/transfer-column/control-volume closure, proper-area reconstruction, packed four-bounce output, and coarse-to-production quadrature. This is internal scoped evidence only: the feature remains experimental and default-off, and it does not validate an independent external multi-bounce transfer, plunging-region crossings, or a full emitted/escaped/captured/returned ledger at a common observer.",
            "complete",
            commands["returning_radiation_multibounce"]["passed"]
            and has_all(
                text("scripts/validate_returning_radiation_multibounce.py"),
                [
                    "syntheticOneThroughFourRecurrencePassed",
                    "ledgerInvariantAndControlVolumePassed",
                    "radiusResolvedDiffersFromGlobalClosurePassed",
                    "experimental/default-off; this is not a new Cunningham/KERRBB promotion claim.",
                ],
            ),
            "Benchmark the same multi-generation transfer against an independent external implementation, extend it through the plunging domain, and close all emitted/escaped/captured/returned terms at one observer before promotion or enabling it by default.",
        ),
        item(
            "terminal_debug_pipeline_specialization_scoped",
            "Terminal-status diagnostics use a bounded linear scientific compose specialization, preserve exact terminal bookkeeping across GPU/file-intermediate paths, and cannot be promoted as scientific images.",
            "validate_terminal_debug_pipeline_specialization.py runs the selected Release binary in both terminal-debug pipelines, requires composeBHScientificLinear rather than generic composeBH, compares byte-identical images, and requires explicit ray-terminal-debug-only incomplete ledgers. Its PASS-SCOPED / FAIL-PROMOTION verdict is a pipeline regression gate only.",
            "complete",
            commands["terminal_debug_specialization"]["passed"]
            and has_all(
                text("scripts/validate_terminal_debug_pipeline_specialization.py"),
                [
                    "pipeline-start composeBHScientificLinear",
                    "pipeline-start composeBH\\n",
                    "ray-terminal-debug-only",
                    "PASS-SCOPED / FAIL-PROMOTION",
                ],
            ),
        ),
        item(
            "signed_kerr_ray_constants_phase2_production_scoped",
            "Production Kerr launch uses the complete-local-sky observer-frequency gauge q/(q.u_obs), preserves signed q_t/q_phi without Lz/E_infinity, and classifies nonpositive-q_t outward finite-boundary mutations as invalid rather than escape.",
            "validate_kerr_signed_launch_phase2.py compiles the opt-in V1/V3 kernel around the exact production normalization/RHS and runs 2,079 GPU rows spanning positive, negative, Float32 zero-neighborhood, affine scaling, invariant identities, and abs(q_t)/q_t=1 mutations. validate_production_observer_tetrad.py separately dispatches an exterior ergoregion ZAMO whose 7x5 screen contains both q_t signs. This is scoped production evidence; it is not a long-trajectory or external-code promotion.",
            "complete",
            commands["kerr_signed_launch_phase2"]["passed"]
            and commands["production_observer_tetrad"]["passed"]
            and has_all(
                text("scripts/validate_kerr_signed_launch_phase2.py"),
                [
                    "PASS-PHASE2-GPU-PROBE",
                    "externalPromotion",
                    "traceKerrSignedLaunchV1V3",
                    "closest-finite-binary32-zero-neighborhood",
                ],
            ),
            "Export signed/zero-q_t production trajectories at finite events and compare the same corpus with independent Gyoto plus a second external integrator before GEO promotion.",
        ),
        item(
            "signed_kerr_ray_constants_stage0_reference",
            "The algebra required for signed, zero, and positive Kerr Killing-energy rays has a strict canonical binary64 Stage-0 reference that never forms Lz/E_infinity.",
            "validate_signed_kerr_ray_constants_reference.py freezes independent q_t/q_phi, direct q.u contractions, null/Carter/radial identities, q_t=0 regularity, affine scaling, RK4 convergence, and mutation controls. PASS-STAGE0 is the independent binary64 equation oracle; production launch coverage is recorded by the separate Phase-2 GPU gate and external promotion remains absent.",
            "complete",
            commands["signed_kerr_ray_constants_stage0"]["passed"]
            and has_all(
                text("scripts/validate_signed_kerr_ray_constants_reference.py"),
                [
                    "PASS-STAGE0 is not production or external promotion",
                    "canonical Kerr Hamiltonian using independent signed q_t",
                    "q_phi remains regular across q_t=0",
                    "remove every q_t=1 and Lz/E assumption",
                ],
            ),
            "Use the completed production Phase-2 launch as the base for finite-event long-trajectory comparisons against independent external corpora.",
        ),
        item(
            "kerr_ray_constants_phase1_adapter_scoped",
            "Production Kerr math accepts one explicit four-field ray-constants object across RHS, root refinement, invariants, capture, bundles, and transfer while preserving the admitted legacy q_t=1 domain exactly.",
            "validate_kerr_ray_constants_phase1.py preserves a frozen opt-in q_t=1 compatibility slice: ABI validation and 25 Metal rows require byte-exact constants and zero binary32 RHS delta, while the active center+four+jacobian bundle fixture remains exact. This validator intentionally does not evaluate the current production observer-frequency launch or signed/zero-q_t domain.",
            "complete",
            commands["kerr_ray_constants_phase1_adapter"]["passed"]
            and has_all(
                text("scripts/validate_kerr_ray_constants_phase1.py"),
                [
                    "frozen Phase-1 E-infinity-normalized compatibility probe",
                    "maximumBinary32RhsDelta",
                    "rayBundleActiveEquivalence",
                    "imageByteExact",
                    "collisionByteExact",
                    "signed/zero q_t production launch and direct q.u coverage belong to the separate Phase-2 validator",
                    "the frozen KerrReferenceRayV2 external schema retains its legacy Lz/E projection",
                ],
            ),
            "Keep this frozen compatibility slice while new signed finite-event trajectory schemas use q_t/q_phi directly.",
        ),
        item(
            "production_geodesic_terminal_classification",
            "Every production surface/volume ray preserves a stable disk-hit, horizon-capture, outer-escape, invalid-state, or step-limit terminal class.",
            "validate_ray_terminal_classification.py executes Schwarzschild/Kerr surface and volume routes plus forced budget exhaustion through the fresh Release Metal binary; CollisionInfo remains 64 bytes and the compact 32-byte route preserves miss classes.",
            "complete",
            commands["ray_terminal"]["passed"]
            and has_all(
                text("scripts/validate_ray_terminal_classification.py"),
                ["horizon-capture", "outer-escape", "invalid-state", "step-limit", "forced_budget_exhaustion_is_status_5"],
            ),
        ),
        item(
            "phase0_governance",
            "Phase 0 governance docs and fast readiness gates exist.",
            "validate_phase_readiness.py and validate_realism_contract_docs.py pass.",
            "complete",
            commands["phase_readiness"]["passed"] and commands["contract_docs"]["passed"],
        ),
        item(
            "phase1_render_modes",
            "scientific, eye, camera-raw, camera-rendered, cinema, and legacy are explicitly separated.",
            "render mode docs and run_pipeline camera help expose first-class mode names, and camera-raw can emit an ideal RGGB float32 CFA sensor RAW sidecar.",
            "complete",
            has_all(render_modes, ["camera-raw", "camera-rendered", "cinematic", "legacy", "--camera-raw-out", "RGGB"])
            and has_all(text("scripts/validate_camera_raw_sidecar.py"), ["--camera-raw-out", "ideal Bayer", "sensor_raw_matches_linear32_rggb"]),
        ),
        item(
            "phase2_geodesic",
            "Scalar gates cover null/conserved-quantity identities and photon-sphere behavior; production-Metal gates cover Schwarzschild limits, polar observers, mass scaling, and explicit terminal classes.",
            "The scalar baseline covers Carter Q/photon-sphere cases; the pinned-SIM5 event gate fixes the backward q=-k convention; production validators execute actual Release Metal for inclined/polar a=0 identity, signed a->0 convergence, finite raw-g, axial symmetry, mass scaling, and terminal routing. Per-ray production invariant history remains a separate blocking requirement below.",
            "complete",
            has_all(
                text("scripts/validate_geodesic_scalar_baseline.py"),
                ["Carter Q", "Schwarzschild-vs-Kerr", "schwarzschild_photon_sphere_check", "3x3 image-plane near-critical grid"],
            )
            and commands["geodesic_scalar"]["passed"]
            and commands["backward_ray_sign"]["passed"]
            and commands["production_metric_observer"]["passed"]
            and commands["mass_scaling"]["passed"],
        ),
        item(
            "phase3_transfer",
            "Redshift/Doppler/invariant intensity have scalar and renderer-produced diagnostic gates.",
            "transfer scalar, g-factor map, raw-g float diagnostic, same-tetrad renderer fixture, and static-transfer renderer fixture validators cover g~=1 analytics, I_nu/nu^3, low/baseline/high Doppler maps, raw renderer g output, and a no-flow Schwarzschild render path.",
            "complete",
            has_all(text("scripts/validate_transfer_gfactor_maps.py"), ["low_doppler", "high_doppler_stronger_than_low_doppler"])
            and has_all(text("scripts/validate_transfer_scalar_baseline.py"), ["I_nu / nu^3", "static"])
            and has_all(text("scripts/validate_transfer_static_renderer_fixture.py"), ["static-transfer-reference-v1", "no-flow transfer check"])
            and has_all(text("scripts/validate_transfer_raw_g_debug.py"), ["--realism-debug raw-g", "float diagnostics"])
            and commands["transfer_same_tetrad"]["passed"]
            and commands["covariant_transfer_reference"]["passed"]
            and commands["production_metric_observer"]["passed"]
            and commands["invalid_redshift"]["passed"],
        ),
        item(
            "covariant_unpolarized_transfer_reference_scoped",
            "The exact invariant Stokes-I equation has a strict unit/frame/orientation contract, analytic slab and segment-refinement gates, and a bounded executable comparison with pinned IPOLE source.",
            "validate_covariant_transfer_reference.py checks positive future-directed source-to-observer affine increments, j_nu/nu^2 and nu alpha_nu redshift invariance, vacuum/alpha-to-zero/high-tau limits, second-order smooth-coefficient refinement, constant-segment subdivision, and hard unit/frame/RGB rejection. It verifies the pinned IPOLE archive and compiles/executes the exact unmodified approximate_solve function for a shared nine-case constant slab matrix. The manifest explicitly records that the full IPOLE executable, polarized/image/GRMHD paths, and production Swift/Metal were not executed; RT-0 and RT-1 promotion remain false.",
            "complete",
            commands["covariant_transfer_reference"]["passed"]
            and has_all(
                text("scripts/validate_covariant_transfer_reference.py"),
                [
                    "externalIpoleCodeExecuted",
                    "fullIpoleExecutableBuiltOrExecuted",
                    "future-directed-source-to-observer",
                    "rt0PromotionAllowed",
                    "rgbOrPresentationConsumed",
                ],
            ),
            "Implement the identical invariant segment contract in production Metal with per-ray coefficient/tau/refinement telemetry, then execute full IPOLE and grtrans analytic/image programs before RT-0/RT-1 promotion.",
        ),
        item(
            "phase4_source_registry",
            "Public/candidate source models are documented, labeled, and template-enforced.",
            "The Source Model Contract Matrix enforces assumptions/inputs/outputs/limitations/modes/forbidden hacks. Live MRI, GRMHD scalar-coordinate/source-fidelity gates, and physicalUnitsV1 host plus production-buffer scaling checks pass without promoting the current Metal diagnostic to global MHD/GRRT or absolute flux.",
            "complete",
            commands["source_registry"]["passed"]
            and commands["mri_atlas"]["passed"]
            and commands["mri_temporal"]["passed"]
            and commands["mri_autoprepare"]["passed"]
            and commands["mri_bootstrap_morphology"]["passed"]
            and commands["grmhd_coordinates"]["passed"]
            and commands["grmhd_primitive_vectors"]["passed"]
            and commands["grmhd_source_fidelity"]["passed"]
            and commands["grmhd_physical_units"]["passed"]
            and commands["grmhd_production_units"]["passed"]
            and has_all(source_docs, ["Source Model Contract Matrix", "Forbidden hacks", "Allowed render modes"]),
        ),
        item(
            "phase5_observer_camera",
            "Observer/camera interpreter is downstream of physical radiance, with RAW-like and rendered-camera paths separated.",
            "camera-raw sidecar validator checks linear32, ideal RGGB float32 CFA, and reference RGGB u16 sensor/ADC outputs; GUI emits --hdr-intermediate --hdr-out --camera-raw-out for RAW-like commands; scientific/RAW purity audit passes.",
            "complete",
            commands["camera_raw_sidecar"]["passed"]
            and has_all(text("scripts/validate_camera_raw_sidecar.py"), ["camera-raw linear32 sidecar", "--hdr-intermediate", "--hdr-out", "--camera-raw-out", "sensor_raw_matches_linear32_rggb", "bayer-rggb-u16", "sensorShotNoise", "adcBits"])
            and has_all(gui_launcher, ["rawBufferPath", "sensorRawBufferPath", "--hdr-out", "--camera-raw-out"])
            and commands["scientific_raw_purity"]["passed"]
            and commands["scientific_effect_rejection"]["passed"]
            and commands["camera_diffraction_energy"]["passed"],
            "Future work can add proprietary RAW containers, demosaic/rendered-camera comparison, and named camera calibration profiles.",
        ),
        item(
            "phase6_cinematic",
            "Cinematic layer is isolated from scientific and RAW-like outputs.",
            "Pixel, black-hole source, source-matrix, and static scientific/RAW purity validators pass. The HDF5 presentation suite uses one local evolved SANE/iharm snapshot plus one freshly generated analytic Fishbone--Moncrief contract fixture. This proves two distinct loading inputs and presentation isolation; it is not evidence for two evolved GRMHD snapshots or physical GRMHD calibration.",
            "complete",
            has_all(
                phase_state,
                [
                    "validate_cinematic_pixel_invariance.py",
                    "validate_blackhole_presentation_invariance.py",
                    "validate_presentation_source_matrix.py",
                    "validate_grmhd_presentation_fixture.py",
                    "validate_scientific_raw_purity.py",
                ],
            )
            and has_all(text("scripts/validate_grmhd_presentation_fixture.py"), ["--suite", "suite_min_count", "schema_hints"])
            and commands["grmhd_presentation_sample"]["passed"]
            and commands["scientific_raw_purity"]["passed"]
            and commands["scientific_effect_rejection"]["passed"]
            and commands["grmhd_presentation_suite"]["passed"],
            "Future work can add named paper-reference GRMHD calibration cases and bloom/glare-only diagnostic layers.",
        ),
        item(
            "gui_contract_aware",
            "CLI options are moved into a contract-aware hierarchical GUI.",
            "manifest, launcher, GUI command matrix, and a primary GargantuaLauncher macOS app target exist.",
            "complete",
            commands["gui_manifest"]["passed"]
            and commands["gui_matrix"]["passed"]
            and commands["gui_primary_target"]["passed"]
            and has_all(gui_manifest, ["sourceModels", "renderIntents", "requiresDiskHDF5"])
            and has_all(gui_launcher, ["NavigationSplitView", "rawBufferPath", "sensorRawBufferPath", "chooseDiskHDF5"]),
            "",
        ),
        item(
            "production_geodesic_invariant_telemetry_external",
            "Production rays record k.k, E, Lz, Q, local error, accepted/rejected-step causes, and convergence history, then reproduce a common external ray corpus.",
            "Terminal classes survive the 64-byte CollisionInfo and compact routes, and terminal debug composition is bounded and explicitly non-promotable. The backward-ray event/constants gate matches pinned SIM5; production now launches in the observer-frequency gauge and the scoped Phase-2 GPU/ergoregion gates preserve signed q_t/q_phi without Lz/E. Nonpositive-q_t outward finite-boundary states fail closed. Per-step invariant histories, horizon-regular crossing refinement beyond the current retry/certificate policy, and a shared signed SIM5/Gyoto/grtrans endpoint/image corpus are still absent; GEO-1/GEO-2 therefore remain unpromoted.",
            "in_progress",
            False,
            "Add GEO-PROD-2b per-step invariant telemetry and export a signed finite-event trajectory corpus for pinned Gyoto plus a second independent integrator, including near-horizon/excision-crossing refinement.",
        ),
        item(
            "moving_observer_worldline",
            "Camera motion is a proper-time worldline with normalized u_obs, metric-orthonormal tetrad, aberration/Doppler, and parallel/Fermi-Walker attitude transport.",
            "OBS-WORLDLINE-REF-1 passes the binary64 proper-time, acceleration, transport, Thomas/de-Sitter, shutter-convergence, and fail-closed gates. validate_production_observer_worldline.py executes the Release Swift/Metal sampled-worldline buffer, rolling/global proper-time shutter schedules, per-event primary-ray retrace, transported attitude, raw-radiance quadrature, strict-source invariance, terminal ledgers, and fail-closed policy. Pinned Gyoto and Motion4D now provide external transported-worldline families 1/2 and 2/2; Motion4D additionally compares Schwarzschild/signed-Kerr accelerated-circular Fermi-Walker schedules. This is scoped production evidence, not broad OBS-1 promotion: production horizon-regular freefall, slow light, volume/GRMHD/ray-bundle event timing, and a physical exact-coplanar transfer prescription remain absent.",
            "in_progress",
            False,
            "Add production horizon-regular freefall and a physical exact-coplanar prescription, then extend the same event-time contract to slow-light volume/GRMHD and ray-bundle routes before OBS-1 promotion.",
        ),
        item(
            "absolute_camera_photon_sensor",
            "A physical camera converts observer-frame spectral radiance to photoelectrons using aperture area, pixel solid angle, shutter proper time, wavelength-dependent throughput/QE, full well, read/dark noise, and ADC gain without scene-percentile normalization.",
            "The display-RGB float CFA and percentile-calibrated u16 paths are explicitly marked absoluteFluxClaimAllowed=false. The clean Page--Thorne thin-surface production route now reaches the strict observer-frame HDF5 and ideal unit-QE RGGB sensor with physical terminal fail-close. Volume/GRMHD/returning-radiation spectra, field-angle optics, and measured sensor datasets remain absent, so general end-to-end exposure, limiting-magnitude, SNR, and instrument-comparison claims remain blocked.",
            "in_progress",
            False,
            "Export a unit- and frame-tagged spectral-radiance HDF5 cube from every production surface/volume tracer, connect it to the strict converter without RGB inversion, then validate flat/point fields, saturation, shutter convergence, and a measured EMVA-style sensor corpus.",
        ),
        item(
            "absolute_disk_energy_and_grrt",
            "Scientific source modes have an absolute M_BH/Mdot NT baseline, bolometric annular ledger, covariant scalar GRRT, exact GRMHD coordinates/units/electron closure, and external spectra/images.",
            "NT local one-face flux and its two-face L/(Mdot c^2) source integral now pass scoped pinned-SIM5 and binding-efficiency gates. SRC-ENERGY-0 also passes an SI binary64 branch-ledger oracle for spectral-coordinate, f_col^-4, limb-law, and two-face closure, while explicitly keeping profiles 5/6 at FAIL-PROMOTION because production still uses visible-luminance equalization and exports no bolometric cell ledger. The internal radius-resolved returning-radiation recurrence and control-volume ledgers pass their scoped validator, but no independent external multi-bounce, plunging-region, or common-observer energy-ledger benchmark exists. RT-COV-REF-1 passes the analytic invariant Stokes-I segment equation and an isolated compiled pinned-IPOLE scalar-step comparison, but it does not execute production Metal, full IPOLE/grtrans, polarization, or images. Known HARM/KHARMA primitive vectors pass pinned pyharm plus invariant preprocessing gates. physicalUnitsV1 now binds exact volume hashes and an aligned production Metal buffer consumes rho0, composition, and r_g-derived segment length; its GPU readback passes mass/Mdot scaling while absoluteFluxClaimAllowed remains false. Physical electron distributions, covariant emissivity/absorption/Faraday coefficients and photon-fluid tetrad transfer, production body/skin/corona bolometric spectra and SI ledgers, full photon capture/returning promotion, observer spectra, and RT-1/2 external images remain unpromoted; returning radiation remains experimental/default-off and slim/thick remain surrogate models.",
            "in_progress",
            False,
            "Replace the remaining empirical GRMHD electron/emissivity/absorption/Faraday and photon-fluid contractions with covariant coefficients using the verified scale buffer, implement the Stage-0 bolometric contract in production plus the returning ledger and RT-COV-1, then run pinned KERRBB/grtrans/ipole/Blacklight equality fixtures.",
        ),
    ]

    # A documented/completed implementation surface is not completion evidence
    # when its executable validator fails. Previously the audit only inspected
    # the static status label, allowing failed geodesic/transfer/camera checks to
    # produce completion_status=complete. Both the declared state and live gate
    # must pass.
    blocking = [row for row in requirements if row["status"] != "complete" or not row["passed"]]
    report = {
        "phase": "Phase 0-6 + GUI completion audit",
        "passed": (not blocking) and not dry_run,
        "completion_status": (
            "dry-run-incomplete"
            if dry_run
            else ("incomplete" if blocking else "complete")
        ),
        "dry_run": dry_run,
        "per_command_timeout_seconds": per_command_timeout,
        "renderer_binding": {
            "policy": "single BH_DERIVED_DATA_PATH Release product pair",
            "derived_data": str(derived_data),
            "configuration": "Release",
            "binary": product_file_identity(renderer_binary),
            "metallib": product_file_identity(renderer_metallib),
            "legacy_direct_product_overrides_allowed": False,
            "kerr_phase1_opt_in_derived_data": str(phase1_derived_data),
            "kerr_phase1_product_is_separate": phase1_derived_data != derived_data,
            "kerr_phase2_opt_in_derived_data": str(phase2_derived_data),
            "kerr_phase2_product_is_separate": phase2_derived_data not in (derived_data, phase1_derived_data),
        },
        "requirements": requirements,
        "blocking_keys": [row["key"] for row in blocking],
        "commands": commands,
    }
    report_path = (
        OUT.with_name(f"{OUT.stem}_dry_run{OUT.suffix}") if dry_run else OUT
    )
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "commands"}, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if blocking and not dry_run:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
