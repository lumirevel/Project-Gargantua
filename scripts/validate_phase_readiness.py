#!/usr/bin/env python3
"""Fast readiness checks for Phase 0-6 and the GUI prototype surface."""

from __future__ import annotations

from metal_trace_source import read_source

import subprocess
from pathlib import Path

from gargantua_gui_contract import launcher_sources_text


ROOT = Path(__file__).resolve().parents[1]


FILES = {
    "phase0": [
        "docs/realism/06_ai_role_protocol.md",
        "docs/realism/12_contract_implementation_roadmap.md",
        "docs/realism/13_phase0_to_phase6_execution_state.md",
        "scripts/validate_realism_contract_docs.py",
        "scripts/validate_phase_completion_audit.py",
    ],
    "phase1": [
        "docs/realism/08_observation_pipeline_contract.md",
        "docs/realism/09_render_modes.md",
        "scripts/validate_render_mode_contract.py",
        "scripts/validate_run_pipeline_look_policy.py",
    ],
    "phase2": [
        "docs/realism/07_physics_contract.md",
        "docs/realism/14_external_benchmark_promotion_matrix.md",
        "Blackhole/Metal/gr_math.metal",
        "Blackhole/Metal/volume_rt.metal",
        "scripts/validate_geodesic_scalar_baseline.py",
        "scripts/validate_production_metric_observer_limit.py",
        "scripts/validate_black_hole_mass_scaling.py",
        "scripts/validate_ray_terminal_classification.py",
        "scripts/validate_kerr_capture_excision.py",
        "scripts/validate_horizon_retry_convergence.py",
        "scripts/validate_backward_ray_sign_convention.py",
        "scripts/benchmark_external_metric_tetrad.py",
        "scripts/benchmark_geodesic_trajectory_sim5.py",
        "scripts/benchmark_grtrans_external_probe.py",
        "scripts/benchmark_production_grtrans_ray_equality.py",
        "scripts/diagnose_geo0_null_conditioning.py",
    ],
    "phase3": [
        "docs/realism/07_physics_contract.md",
        "docs/realism/covariant_unpolarized_transfer_reference_v1.md",
        "Blackhole/Metal/spectrum_visible.metal",
        "Blackhole/Sources/Params/ParamsBuilderVisual.swift",
        "scripts/validate_covariant_transfer_reference.py",
        "scripts/validate_transfer_scalar_baseline.py",
        "scripts/validate_transfer_gfactor_maps.py",
        "scripts/validate_transfer_static_renderer_fixture.py",
        "scripts/validate_transfer_raw_g_debug.py",
        "scripts/validate_invalid_redshift_rejection.py",
    ],
    "phase4": [
        "docs/source_models.md",
        "docs/realism/mri_shearing_box_disk_design_v1.md",
        "docs/realism/returning_radiation_v1.md",
        "Blackhole/run_pipeline.sh",
        "Blackhole/scripts/build_shearing_box_atlas.py",
        "scripts/validate_source_model_registry.py",
        "scripts/validate_grmhd_coordinate_mapping.py",
        "scripts/validate_grmhd_primitive_vectors.py",
        "scripts/validate_grmhd_source_fidelity.py",
        "scripts/validate_grmhd_physical_units.py",
        "scripts/validate_grmhd_production_units.py",
        "scripts/benchmark_nt_flux_sim5.py",
        "scripts/benchmark_nt_luminosity_sim5.py",
        "scripts/prepare_pinned_xspec_reference.py",
        "scripts/benchmark_nt_observer_spectrum.py",
        "scripts/benchmark_grtrans_external_probe.py",
        "scripts/validate_returning_radiation_orbit.py",
        "scripts/audit_returning_radiation_transfer.py",
        "scripts/validate_returning_radiation_multibounce.py",
        "scripts/benchmark_returning_radiation_convergence.py",
        "scripts/benchmark_returning_radiation_cunningham.py",
        "scripts/benchmark_returning_radiation_kerrbb.py",
        "scripts/benchmark_returning_radiation_sim5.py",
        "scripts/validate_returning_radiation_render.py",
        "scripts/validate_shearing_box_atlas.py",
        "scripts/validate_mri_temporal_atlas.py",
        "scripts/validate_mri_bootstrap_morphology.py",
        "scripts/validate_mri_render_morphology.py",
        "scripts/validate_mri_artifact_reliability.py",
        "scripts/validate_mri_source_autoprepare.py",
        "scripts/validate_mri_playback_runtime.py",
        "scripts/validate_mri_scientific_promotion.py",
    ],
    "phase5": [
        "docs/realism/08_observation_pipeline_contract.md",
        "docs/realism/observer_worldline_contract_v1.md",
        "docs/realism/spectral_hdf5_camera_bridge_v1.md",
        "scripts/render_interpreter_stage_diagnostics.py",
        "scripts/validate_observer_cinematic_contract.py",
        "scripts/validate_camera_raw_sidecar.py",
        "scripts/validate_scientific_raw_purity.py",
        "scripts/validate_scientific_camera_effect_rejection.py",
        "scripts/validate_observer_scalar_reference.py",
        "scripts/validate_observer_worldline_reference.py",
        "scripts/validate_production_observer_tetrad.py",
        "scripts/validate_production_observer_worldline.py",
        "scripts/benchmark_observer_gyoto.py",
        "scripts/benchmark_observer_worldline_gyoto.py",
        "scripts/benchmark_camera_pbrt.py",
        "scripts/pbrt_camera_probe.cpp",
        "scripts/pbrt_camera_probe_cmake_inject.cmake",
        "scripts/validate_camera_diffraction_energy.py",
        "scripts/validate_camera_photon_budget_reference.py",
        "Blackhole/scripts/spectral_hdf5_to_camera_raw.py",
        "Blackhole/scripts/collisions_to_spectral_hdf5.py",
        "scripts/validate_absolute_spectral_camera_raw.py",
        "scripts/validate_collisions_to_spectral_hdf5.py",
        "scripts/validate_production_thin_surface_spectrum.py",
    ],
    "phase6": [
        "docs/realism/09_render_modes.md",
        "Blackhole/Sources/Params/ParamsBuilderVisual.swift",
        "scripts/validate_observer_cinematic_contract.py",
        "scripts/validate_cinematic_pixel_invariance.py",
        "scripts/validate_blackhole_presentation_invariance.py",
        "scripts/validate_presentation_source_matrix.py",
        "scripts/validate_grmhd_presentation_fixture.py",
    ],
    "gui": [
        "docs/realism/gui_option_surface_v1.md",
        "docs/realism/gui_option_manifest_v1.json",
        "tools/GargantuaLauncher/GargantuaLauncher.swift",
        "tools/GargantuaLauncher/LauncherModels.swift",
        "tools/GargantuaLauncher/RenderCommandPlanner.swift",
        "tools/GargantuaLauncher/run_gui.sh",
        "scripts/gargantua_gui_contract.py",
        "scripts/validate_gui_option_manifest.py",
        "scripts/validate_gui_command_matrix.py",
    ],
}

TOKENS = {
    "docs/realism/13_phase0_to_phase6_execution_state.md": [
        "Phase 0",
        "Phase 1",
        "Phase 2",
        "Phase 3",
        "Phase 4",
        "Phase 5",
        "Phase 6",
        "GUI Position",
    ],
    "docs/realism/09_render_modes.md": [
        "scientific",
        "human-eye",
        "camera-raw",
        "camera-rendered",
        "cinematic",
        "legacy",
    ],
    "docs/realism/07_physics_contract.md": [
        "k_mu k^mu",
        "g = nu_obs / nu_emit",
        "I_nu / nu^3",
    ],
    "scripts/validate_geodesic_scalar_baseline.py": [
        "Phase 2",
        "Kerr null",
        "Carter Q",
        "Schwarzschild-vs-Kerr",
    ],
    "scripts/validate_production_metric_observer_limit.py": [
        "production Metal renderer",
        "Kerr a=0",
        "two-sided a->0",
        "axial symmetry",
    ],
    "scripts/validate_black_hole_mass_scaling.py": [
        "authoritative black-hole mass",
        "scale-free static geodesic",
        "dimensionless_raw_g_is_scale_invariant",
    ],
    "scripts/validate_ray_terminal_classification.py": [
        "production ray-terminal classification",
        "horizon-capture",
        "outer-escape",
        "invalid-state",
        "step-limit",
    ],
    "scripts/validate_backward_ray_sign_convention.py": [
        "q^(a)=(-1,n_LOS)",
        "k=-q",
        "kerr_rhs_uses_q_t_plus_one",
        "analytic_matches_sim5_coordinate_k",
    ],
    "scripts/benchmark_geodesic_trajectory_sim5.py": [
        "SIM5_COMMIT",
        "binary64 equation/algorithm mirror",
        "checkpointCoordinateConvergenceMonotonic",
        "scientificPromotionPassed",
        "not a Metal float/GPU endpoint comparison",
    ],
    "scripts/benchmark_grtrans_external_probe.py": [
        "GRTRANS_COMMIT",
        "externalGrtransExecutableExecuted",
        "thinDiskIs256Pixels",
        "singleRayCanonicalHashExact",
        "commonObserverScreenEventV1",
        "productionMetalRayCompared",
        "projectRendererEquality",
        "scientificPromotionPassed",
    ],
    "scripts/validate_grmhd_coordinate_mapping.py": [
        "r_sph=sqrt(R^2+z^2)",
        "KHARMA synthetic coordinate fixture",
        "primitive_vector_contract_is_explicit",
        "primitive_vector_diagnostic_fallback_preserved",
    ],
    "scripts/validate_grmhd_primitive_vectors.py": [
        "pinned_pyharm_primitive_equations_match",
        "real_snapshot_vector_invariants",
        "unknown_hdf5_exact_path_rejected",
        "Preprocessing vectors are covariantly defined",
    ],
    "scripts/validate_grmhd_source_fidelity.py": [
        "source-faithful",
        "public_diagnostic_rejects_source_altering_override",
        "builder_metadata_discloses_filtered_surrogate",
        "this does not validate physical units",
    ],
    "scripts/validate_grmhd_physical_units.py": [
        "rho0_scales_as_physical_mdot_over_mass_squared",
        "b0_scales_as_sqrt_physical_mdot_over_mass",
        "real_snapshot_auto_metadata_is_safe_un_calibrated",
        "production_scale_bridge_and_diagnostic_fallback_are_distinct",
        "absoluteFluxClaimAllowed",
    ],
    "scripts/validate_grmhd_production_units.py": [
        "metal_mass10_scaling",
        "metal_mdot100_scaling",
        "tampered_volume_hash_fails_closed",
        "GRMHDPhysicalUnitsV1/96-byte/buffer5",
        "absoluteFluxClaimAllowed",
    ],
    "scripts/benchmark_nt_flux_sim5.py": [
        "NT-REF-1b",
        "disk_nt_flux",
        "intendedExactIscoQuadraticApproach",
        "floatRelativeErrorLe1e5Above1e6Peak",
    ],
    "scripts/benchmark_nt_luminosity_sim5.py": [
        "integrated_production_float_matches_sim5",
        "production_exact_isco_matches_one_minus_eisco",
        "tail_corrected_sim5_matches_its_shifted_boundary_efficiency",
        "The test does not yet prove the renderer's body/skin/corona spectral branches",
    ],
    "scripts/validate_returning_radiation_multibounce.py": [
        "syntheticOneThroughFourRecurrencePassed",
        "ledgerInvariantAndControlVolumePassed",
        "radiusResolvedDiffersFromGlobalClosurePassed",
        "experimental/default-off; this is not a new Cunningham/KERRBB promotion claim.",
    ],
    "Blackhole/scripts/build_shearing_box_atlas.py": [
        "axisymmetric-local-moments-v1",
        "globalAzimuthalMorphologyApplied",
        "globalFourierPhaseSurrogateApplied",
        "no local-box spatial phase is mapped",
    ],
    "scripts/validate_shearing_box_atlas.py": [
        "lowAzimuthalModeFractionM1To4",
        "distantRadialAbsCorrelationP95",
        "morphology_guard_is_mri_validation",
    ],
    "scripts/validate_mri_temporal_atlas.py": [
        "globalFourierPhaseSurrogateRejected",
        "zeroGlobalPhasePolicy",
        "axisymmetricActivityLevels",
        "warmServeFrames",
    ],
    "scripts/validate_mri_bootstrap_morphology.py": [
        "artifactGuardOnly",
        "isMRIPhysicsValidation",
        "frozenRegularTilingNegativeControlRejected",
        "finiteHBroadbandPositiveControlPassed",
        "bootstrapTemperatureExactlyUnity",
    ],
    "scripts/validate_mri_playback_runtime.py": [
        "globalFourierPhaseSurrogateRejected",
        "globalShearWindingRejected",
        "zeroGlobalPhasePolicy",
        "playbackUpdatesDiagnosticsNotMorphology",
        "sustainedFastFPSFromP50",
        "scientificPromotionAllowed",
    ],
    "scripts/validate_mri_scientific_promotion.py": [
        "softwarePathReady",
        "localMRIStatisticsPromotionPassed",
        "radiativeBrightnessSourcePromotionPassed",
        "globalDiskPromotionPassed",
        "A local shearing box contains no measured disk-wide phase relation",
    ],
    "scripts/validate_observer_scalar_reference.py": [
        "four_velocity_normalization",
        "backward_q_equals_minus_k",
        "aberration_direction",
        "fermi_walker",
        "thomas_precession",
        "internal binary64 analytic Stage-0 reference only",
    ],
    "scripts/validate_observer_worldline_reference.py": [
        "OBS-WORLDLINE-REF-1",
        "worldlines_are_parameterized_by_proper_time",
        "thomas_precession_exact",
        "schwarzschild_de_sitter_precession_exact",
        "proper_time_shutter_quadrature_refines",
        "productionSwiftMetalExecuted",
        "obsWorldlinePromotionAllowed",
    ],
    "scripts/validate_production_observer_tetrad.py": [
        "production Swift/Metal renderer",
        "ObserverStateV1",
        "q^(a)=(-1,n_LOS)",
        "single-observation-event/tetrad validator",
        "observer domains must terminate",
    ],
    "scripts/validate_production_observer_worldline.py": [
        "production_observer_worldline_validation_v1",
        "allEventDigestsCompared",
        "observerWorldlineTerminalCounts",
        "raw_radiance_quadrature_refines_n4_n8_n16",
        "unsafe_trace_threadgroup_override_fails_closed_before_dispatch",
        "fullObserverWorldlineScientificPromotionAllowed",
    ],
    "scripts/benchmark_observer_gyoto.py": [
        "GYOTO_COMMIT",
        "Metric::KerrBL",
        "externalGyotoCodeExecuted",
        "integratedGeodesicCompared",
        "libraryOnlyBuild",
        "fullBuildBlocker",
    ],
    "scripts/validate_camera_diffraction_energy.py": [
        "constant_field_invariant",
        "coloured_impulse_energy_conserved",
        "former_additive_operator_detected",
        "normalized aperture diffraction",
    ],
    "scripts/validate_camera_photon_budget_reference.py": [
        "finite_cone_etendue_rejects_paraxial_mutant",
        "iso_does_not_change_collected_electrons",
        "poisson_mean_matches_variance",
        "read_noise_ordering_mutation_is_detected",
    ],
    "Blackhole/scripts/spectral_hdf5_to_camera_raw.py": [
        "absolute_spectral_camera_raw_v2",
        "observer-rest-frame",
        "W m-2 sr-1 m-1",
        "charge full-well clipping before read noise",
        "ISO applied after photoelectron collection",
        "no frame-percentile calibration",
    ],
    "Blackhole/scripts/collisions_to_spectral_hdf5.py": [
        "authoritative_Teff_K_before_fcol_v1",
        "direct_world.w=-(1+mu_emit),v1",
        "page_thorne_teff_mdot_edd_outer_taper_v1",
        "ideal-unit-qe-monochrome-v1",
        "commercialCameraClaimAllowed",
        "strict spectral export rejects unset, invalid, step-limit",
    ],
    "scripts/validate_absolute_spectral_camera_raw.py": [
        "analytic_integral_matches",
        "iso_does_not_change_electrons",
        "poisson_variance_matches_expectation",
        "read_noise_is_post_full_well_and_unbiased",
        "energy_photon_electron_ledger_closes",
    ],
    "scripts/validate_collisions_to_spectral_hdf5.py": [
        "wavelength_liouville_identity_matches",
        "color_correction_is_bolometrically_conservative",
        "streaming_chunks_are_numerically_stable",
        "end_to_end_hdf5_to_raw_runs_without_manual_curves",
        "productionPromotion",
    ],
    "scripts/validate_production_thin_surface_spectrum.py": [
        "PROD-THIN-SPECTRAL-1",
        "signed_spin_metadata_is_preserved",
        "equatorial_coordinate_residual_is_bounded",
        "productionThinSpectralBridgePromotion",
        "fullScientificRendererPromotion",
    ],
    "docs/realism/spectral_hdf5_camera_bridge_v1.md": [
        "Spectral HDF5 Camera Bridge V1",
        "PASS-SCOPED-PRODUCTION",
        "renderer promotion remains false",
        "observer-rest-frame",
        "commercialCameraClaimAllowed=false",
    ],
    "scripts/validate_invalid_redshift_rejection.py": [
        "invalid k.u rejects the sample",
        "must not alter drdt/omega",
    ],
    "docs/realism/covariant_unpolarized_transfer_reference_v1.md": [
        "RT-COV-REF-1",
        "d Ibar / d lambda = Jbar - Abar Ibar",
        "future-directed-source-to-observer",
        "full IPOLE application",
        "`RT-0` promotion and all of `RT-1` remain blocked",
    ],
    "scripts/validate_covariant_transfer_reference.py": [
        "d(I_nu/nu^3)/d lambda",
        "future-directed-source-to-observer",
        "j_nu_obs = g^2 j_nu_emit",
        "fullIpoleExecutableBuiltOrExecuted",
        "rt0PromotionAllowed",
        "rgbOrPresentationConsumed",
    ],
    "scripts/validate_phase_completion_audit.py": [
        "Phase 0-6 + GUI completion audit",
        "completion_status",
        "reference RGGB u16 sensor/ADC outputs",
        "3x3 image-plane near-critical grid",
        "same-tetrad renderer fixture",
        "returning_radiation_multibounce_internal_scoped",
        "covariant_unpolarized_transfer_reference_scoped",
        "observer_worldline_stage0_reference",
    ],
    "scripts/validate_transfer_scalar_baseline.py": [
        "Phase 3",
        "g = nu_obs / nu_emit",
        "I_nu / nu^3",
        "doppler",
    ],
    "scripts/validate_transfer_gfactor_maps.py": [
        "Phase 3",
        "renderer-produced g-factor",
        "--realism-debug g",
        "--realism-debug beaming",
        "low-Doppler",
    ],
    "scripts/validate_transfer_static_renderer_fixture.py": [
        "Phase 3",
        "static-transfer-reference-v1",
        "no-flow transfer check",
        "not the final same-tetrad static-emitter/static-observer",
    ],
    "scripts/validate_transfer_raw_g_debug.py": [
        "Phase 3",
        "--realism-debug raw-g",
        "float diagnostics",
        "not a same-tetrad flat-space proof",
    ],
    "scripts/validate_transfer_same_tetrad_renderer_fixture.py": [
        "Phase 3",
        "--realism-debug",
        "same-tetrad-g",
        "u_emit == u_obs",
    ],
    "scripts/validate_observer_cinematic_contract.py": [
        "Phase 5/6",
        "RAW-like",
        "cinematic off-switch",
        "pixel-level invariance",
    ],
    "scripts/validate_camera_raw_sidecar.py": [
        "Phase 5",
        "camera-raw linear32 sidecar",
        "ideal Bayer",
        "--camera-raw-out",
        "--hdr-intermediate",
        "--hdr-out",
        "bayer-rggb-u16",
        "sensorShotNoise",
        "adcBits",
    ],
    "scripts/validate_scientific_raw_purity.py": [
        "Phase 1/5/6",
        "scientific and camera-raw purity audit",
        "presentation-effect leakage",
        "reference RGGB u16 sensor/ADC sidecar",
    ],
    "scripts/validate_scientific_camera_effect_rejection.py": [
        "adversarial scientific/camera-raw presentation purity",
        "non-neutral camera model/profile",
        "dedicated camera-RAW sensor sidecar",
    ],
    "docs/realism/observer_worldline_contract_v1.md": [
        "Observer Tetrad And Worldline Contract v1",
        "Fermi-Walker",
        "proper time",
        "terminal states",
    ],
    "docs/realism/14_external_benchmark_promotion_matrix.md": [
        "External Benchmark Promotion Matrix",
        "PASS-SCOPED",
        "FAIL-PROMOTION",
        "SIM5",
        "benchmark_grtrans_external_probe.py",
        "production Metal equality remains false",
    ],
    "docs/realism/returning_radiation_v1.md": [
        "validate_returning_radiation_multibounce.py",
        "Defaults are",
        "plunging-gas domain",
        "independent external",
        "common-observer energy ledger",
    ],
    "scripts/validate_cinematic_pixel_invariance.py": [
        "Phase 5/6",
        "camera-raw",
        "compose-hdr-in",
        "pixel-level presentation isolation",
    ],
    "scripts/validate_blackhole_presentation_invariance.py": [
        "Phase 5/6",
        "black-hole source",
        "camera-raw",
        "presentation isolation",
    ],
    "scripts/validate_presentation_source_matrix.py": [
        "Phase 6",
        "source-model presentation isolation matrix",
        "cinematic-physical-disk-v1",
        "physics-constrained-cinematic-disk-v1",
    ],
    "scripts/validate_grmhd_presentation_fixture.py": [
        "Phase 6",
        "GRMHD data-backed presentation fixture suite",
        "grmhd-temperature-flow-diagnostic",
        "--disk-hdf5",
        "--suite",
        "suite_min_count",
    ],
    "scripts/validate_run_pipeline_look_policy.py": [
        "Phase 1/5/6",
        "camera-raw defaults to linear",
        "camera-raw rejects non-linear user --look values",
        "cinema may keep source-model filmic defaults",
    ],
    "docs/source_models.md": [
        "canonical-visible-disk-v1",
        "thin-disk-visible-reference",
        "Source Model Contract Matrix",
        "Forbidden hacks",
    ],
    "scripts/validate_source_model_registry.py": [
        "Source Model Contract Matrix",
        "SOURCE_TEMPLATE_FIELDS",
        "Forbidden hacks",
    ],
    "docs/realism/gui_option_surface_v1.md": [
        "Accretion Source",
        "Observer",
        "Camera Rendered",
        "Cinematic Grade",
        "RAW-like",
        "manifest-backed",
    ],
    "docs/realism/gui_option_manifest_v1.json": [
        "schemaVersion",
        "sourceModels",
        "renderIntents",
        "requiresDiskHDF5",
        "defaultDiskHDF5",
        "legacy-perlin",
    ],
    "tools/GargantuaLauncher/*.swift": [
        "gui_option_manifest_v1.json",
        "JSONDecoder",
        "manifestSearchPaths",
        "isCameraAdjustmentEnabled",
        "selectedSourceRequiresDiskHDF5",
        "--disk-hdf5",
        "rawBufferPath",
        "sensorRawBufferPath",
    ],
    "scripts/gargantua_gui_contract.py": [
        "COMMAND_MATRIX_MODES",
        "RAW_LIKE_ARGS",
        "command_for",
        "launcher_sources_text",
    ],
    "scripts/validate_gui_command_matrix.py": [
        "raw-like",
        "camera-rendered",
        "cinematic",
        "RAW-like audit commands must explicitly disable camera effects",
        "requiresDiskHDF5",
        "--hdr-out",
        "--camera-raw-out",
    ],
    "scripts/validate_gui_primary_target.py": [
        "GUI primary target",
        "GargantuaLauncher",
        "com.apple.product-type.application",
        "no_renderer_files_in_gui_target",
    ],
}


def read(rel: str) -> str:
    if rel == "tools/GargantuaLauncher/*.swift":
        return launcher_sources_text()
    return read_source(ROOT / rel)


def run_help(topic: str) -> str:
    cmd = ["bash", "Blackhole/run_pipeline.sh", "--help", topic]
    return subprocess.run(cmd, cwd=str(ROOT), check=True, text=True, capture_output=True).stdout


def main() -> None:
    failures: list[str] = []

    for phase, files in FILES.items():
        for rel in files:
            if not (ROOT / rel).exists():
                failures.append(f"{phase}: missing {rel}")

    for rel, tokens in TOKENS.items():
        text = read(rel) if rel == "tools/GargantuaLauncher/*.swift" or (ROOT / rel).exists() else ""
        for token in tokens:
            if token not in text:
                failures.append(f"{rel}: missing {token!r}")

    try:
        source_help = run_help("source-models")
        camera_help = run_help("camera")
        legacy_help = run_help("legacy")
    except subprocess.CalledProcessError as exc:
        failures.append(f"help command failed: {exc}")
        source_help = camera_help = legacy_help = ""

    for token in [
        "canonical-visible-disk-v1",
        "physics-constrained-cinematic-disk-v1",
        "grmhd-temperature-flow-diagnostic",
    ]:
        if token not in source_help:
            failures.append(f"source-model help missing {token}")

    for token in [
        "--presentation",
        "--look",
        "--camera-profile",
        "--camera-flare",
        "--camera-dof-strength",
    ]:
        if token not in camera_help:
            failures.append(f"camera help missing {token}")

    for token in ["perlin", "perlin-classic", "perlin-ec7"]:
        if token not in legacy_help:
            failures.append(f"legacy help missing {token}")

    if failures:
        print("\n".join(failures))
        raise SystemExit(1)

    print("phase readiness validation passed")


if __name__ == "__main__":
    main()
