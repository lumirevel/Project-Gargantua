# Metal trace modules

The renderer compiles `Blackhole/integral.metal` as its trace translation
unit. It includes `Metal/volume_rt.metal`, an ordered manifest of the
trace modules. `Blackhole/compose_only.metal` builds the independent
presentation/compose entry points. Shared metric primitives, disk/source
models and the GPU ABI live in `Metal/gr_math.metal` and
`Metal/disk_models.metal`.

The December 5, 2026 split starts from `9473f27`. Expanding the new trace
and validation includes reproduces that commit's 18,606-line
`volume_rt.metal` byte for byte. The wrapper's order is therefore the
declaration/dependency order; keep it stable unless changing a
dependency intentionally. The `.metalh` fragments are included source,
not independent Xcode targets. Existing `VolumeTransport/`, `Visible/`
and `Bundle/` includes retain their guards.

## Where to look

All paths in this section are relative to `Blackhole/Metal/`.

| Directory | Files | Ownership |
| --- | ---: | --- |
| `Trace/Dispatch/` | 9 | Kernel ABI, ray selection, output encodings, terminal accounting, bundle/core dispatch |
| `Trace/Geodesics/` | 11 | Schwarzschild and BL Kerr integration, adaptive stepping, surface events and commits |
| `Trace/KerrSchild/` | 12 | Cartesian KS launch, event certification, thin/volume rays and their media |
| `Trace/Transport/` | 11 | Volume accumulation, covariant GRRT, native GRMHD sampling, legacy/general segment march |
| `Validation/` | 13 | Opt-in validation kernels and their test-only ABIs |

### Kernel entry points and shared dispatch

- `Trace/Dispatch/render_kernels.metalh` defines the 12 collision trace
  kernels. The host selects them in
  `Blackhole/Sources/Render/Core/RenderSetup.swift`.
- `Trace/Dispatch/single_ray.metalh` defines `trace_single_ray`, the
  common metric/observer dispatcher. Its noinline attribute bounds
  backend specialization cost.
- `classic_core.metalh` and `bundle_core.metalh` orchestrate their
  respective payloads. `terminal_ledger.metalh`, `collision_init.metalh`,
  `collision_lite.metalh`, `observer_diagnostic.metalh` own the
  corresponding record operations. `forward_declarations.metalh` contains
  cross-module forward declarations.
- The direct-linear and worldline kernels are in `Compose/kernels.metalh`,
  compiled from the trace translation unit. Their entry names and ABI
  are shared with the Swift execution plan.

### Geometry and surface routing

- `Trace/Geodesics/schwarzschild.metalh`: planar Schwarzschild surface,
  volume and metric setup.
- `kerr_bl_surface_dispatch.metalh`, `kerr_bl_volume.metalh`: BL Kerr
  surface/volume routing and loops. The surface dispatcher selects the
  production KS path when requested.
- `adaptive_step.metalh`, `escape_and_terminal.metalh`,
  `kerr_invariants_capture.metalh`: error control, escape/capture and
  terminal/invariant policy.
- `surface_event_geometry.metalh`, `thin_surface_refinement.metalh`,
  `thick_surface_refinement.metalh`: support, root geometry and event
  refinements. `surface_hit_commit.metalh` and
  `procedural_surface_source.metalh`: event-to-collision/source commit.
- `Trace/Transport/volume_segment.metalh` owns the existing general
  segment integrator (the 1,691-line function). Its numerical update
  order is preserved; changes inside its sampling/transfer loop require
  targeted physics regression tests.

### Production Cartesian Kerr–Schild

Start in `Trace/KerrSchild/ks_primary_ray.metalh`, not the vacuum candidate.

- `ks_observer_launch.metalh`: shared exterior-observer transform;
  `ks_certified_events.metalh`: interval/Hermite certification and
  direct event refinement.
- `ks_vacuum_candidate.metalh`: separate opt-in terminal-only
  diagnostic renderer.
- `ks_surface_geometry.metalh`, `ks_disk_event.metalh`: BL event
  conversion, disk plane roots and committed disk event.
- `ks_slab_events.metalh`: volume support and crossing certification.
- `ks_medium_sample.metalh`: local MRI/clump/relief physics and thermal
  state. `ks_radiation_table.metalh`: experimental v3 texture-driven
  radiation table.
- `ks_fractional_state.metalh`: fresh fractional DP state.
  `ks_volume_transfer.metalh`: per-step XYZ and foreground-transmission
  update. `ks_volume_march.metalh`: medium creation, substep march,
  volume commit.
- `ks_primary_ray.metalh` selects the slab march with
  `P.pcdSourceC.z > 0`. A zero value selects the thin surface event.

For a render with the existing MRI volume scene, the high-level call graph is:

```text
renderBHClassicGlobal
  -> renderBH_core_simple
  -> trace_single_ray
  -> trace_kerr_ray
  -> trace_kerr_surface_ray
  -> trace_kerr_ks_thin_surface_ray_v1
       -> ks observer/event certification (shared)
       -> trace_kerr_ks_volume_march_v1
            -> slab events + fractional state
            -> medium sample or radiation table
            -> transfer accumulation and commit
```

The host's packed parameters select the chart and medium; a kernel name
and function constants alone do not identify a physical scene.

### Covariant and general transport

In `Trace/Transport/`:

- `volume_accumulator.metalh`: general ray-integrated state and
  common spectral/accumulation helpers.
- `covariant_local_state.metalh` and `covariant_scalar_transfer.metalh`:
  local invariant state, pitch, oriented transfer and foreground update.
- `native_grmhd_sampling.metalh`: native-grid interpolation and fluid
  four-vector reconstruction.
- `covariant_config.metalh`, `covariant_dense_state.metalh`,
  `covariant_volume_segment.metalh`: admission, dense-state selection,
  and accepted-step quadrature.
- `volume_segment.metalh`: general volumetric segment integrator.
  `volume_hit_commit.metalh` and `grmhd_debug_policy.metalh` own
  final routing and diagnostics. `grmhd_units_readback.metalh` implements
  a real optional host readback kernel.
- Existing `VolumeTransport/legacy.metal`, `grmhd.metal` and
  `commit.metal` implement related model-specific helpers.

### Validation

Probe-specific input/output structs, kernels and guarded mutations live in
`Validation/`. Their original `BH_ENABLE_*` definitions remain the
compile-time admission gates. Production helper mutations stay beside
the functions they exercise. The final `ks_slab_transfer.metalh` include
retains its historical position outside the trace wrapper's primary guard.

## Targeted extraction and compilation

`tools/cuda_probe/extract_msl.py` starts with either actual build
translation unit, preprocesses its includes, then keeps the transitive
declaration/definition graph for named roots. The graph intentionally
over-approximates references through identifiers, preserving original
order and resolving shared types, constants and overloads. A scene's
runtime branches require additional specialization if a narrower
execution graph is needed.

Generate a C++/CUDA header containing the reference ray kernel:

```bash
python3 tools/cuda_probe/extract_msl.py \
  --metal-root Blackhole \
  --kernel traceKerrReferenceCorpusV2 \
  --out /tmp/kerr_ref_generated.h
```

Generate a header for just the KS volume march and its dependencies.
This is a helper export for review or backend integration; a runner
still needs to construct the required state, media and ABI.

```bash
python3 tools/cuda_probe/extract_msl.py \
  --metal-root Blackhole \
  --symbol trace_kerr_ks_volume_march_v1 \
  --out /tmp/ks_volume_generated.h
```

Generate and compile a standalone native Metal translation unit containing
the requested probe:

```bash
python3 tools/cuda_probe/extract_msl.py \
  --metal-root Blackhole --format metal \
  -D BH_ENABLE_KS_VOL_SAMPLE_PROBE=1 \
  --kernel kerrKSVolumeSampleProbeV1 \
  --out /tmp/ks_sample.metal
xcrun -sdk macosx metal -std=metal3.1 -fno-fast-math \
  -c /tmp/ks_sample.metal -o /tmp/ks_sample.air
xcrun -sdk macosx metallib /tmp/ks_sample.air -o /tmp/ks_sample.metallib
```

The default output format is `cpp`; multiple `--kernel` or `--symbol`
arguments select a combined closure. Use `--unit compose_only.metal`
for the compose-only roots. The C++ output uses `msl_shim.h` and is
included in namespace `bhm`. Set `BH_FC_0` through `BH_FC_6` to the
captured function constants for a port. The shim's current texture
functions are placeholders; real texture-backed GRMHD/radiation-table
porting requires a working sampler implementation and parity validation.
The generated headers are build artifacts.

## Validation and future edits

- To inspect an ordered selection, read the relevant fragment and its
  declarations in the wrapper. `scripts/metal_trace_source.py` provides
  `read_source(path)` for validators that historically sliced the
  monolith and `trace_source_files(path)` for physical evidence.
- When adding a fragment, register its ordered include and its actual
  path in `scripts/renderer_product_pair_inputs.xcfilelist`. This keeps
  the executable/metallib source aggregate sensitive to the new file.
- Run `python3 scripts/validate_metal_trace_modules.py` to check
  inventory and provenance coverage. For an exact source move, pass
  `--baseline-ref <old-commit>` to prove expanded source parity.
- Preserve the production kernel signatures and numerical operation
  order for organization-only changes. Run safe-precise Release and
  focused raw-HDR/terminal-output regression gates before integration.

## Refactor acceptance record (2026-12-05)

Baseline: `9473f27`; safe-precise Release build. The source split is
independent of the later HERO-1 integration work.

| Gate | Result |
| --- | --- |
| Reconstructed source | Exact equality with all 838,407 baseline bytes |
| Preprocessor | Token parity for ordinary build, individual enable flags, all enable flags, and all enable/mutation flags (18 combinations) |
| Module inventory / product-pair binding | 56 fragments present; all 131 product-pair source members bound |
| Xcode Release / PackedParams ABI | Pass |
| Schwarzschild thin, 96×54 | Raw HDR and PNG byte-identical to baseline |
| Kerr KS, MRI volume v1, spin 0.92, disk time 2, 96×54 | Raw HDR and PNG byte-identical to baseline |
| Validation probes | Coordinate bridge PASS-SCOPED, KS sample (1,086 rows) pass, KS slab transfer (216 rows) pass |
| Static validators | Phase readiness, invalid-redshift rejection, GRMHD Compton subdivision invariance, intrinsic-source observer independence and coordinate bridge reference pass |

Targeted exports also compiled as native Metal libraries. Each library
exposes exactly the requested kernel. The measured generated source
sizes were approximately 1,725 lines for the Kerr reference kernel,
540 lines for the KS sample probe and 15,647 lines for a general
classic trace. A helper-only KS volume march C++ export contains
about 2,583 lines. C++ syntax and the existing CUDA driver's packed-ABI
static assertions passed with the exported trace and compose code.
These checks use the Mac compiler; NVIDIA execution and full scientific
promotion remain separate validation gates.
