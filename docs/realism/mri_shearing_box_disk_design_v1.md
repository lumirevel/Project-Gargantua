# MRI Shearing-Box Disk — Design V1

Date: 2026-07-11

Last updated: 2026-07-26

Branch: `disk-physics-improvement`

Status: **Phase A and preview-scale Phase C software paths implemented;
scientific promotion pending.** The local Athena++ bootstrap is under-resolved;
a converged external snapshot series and spectrum/PDF/render comparison remain
required for scientific promotion.

Implementation surfaces:

- `Blackhole/scripts/build_shearing_box_atlas.py`: strict HDF5-to-atlas bridge.
- `--source-model mri-shearing-box-disk-v1`: opt-in thin-disk source wiring.
- `scripts/validate_shearing_box_atlas.py`: synthetic-I/O contract fixture. The
  fixture validates the bridge only and is not scientific MHD evidence.

The source refuses missing data. Atlas schema v3 binds the complete source
HDF5, atlas bytes, and sidecar with SHA-256 and also records the complete
builder configuration. CLI and GUI loaders verify those hashes, dimensions,
channels, sidecar, active builder hash, and the
`axisymmetric-local-moments-v1` mapping contract before any texture upload. A
partial, stale, modified, procedural, unrelated, or legacy spatially mapped
atlas is therefore not silently reported as MRI input.

## Automatic source preparation and preview

The launcher keeps source-data paths per source model, so selecting MRI no
longer reuses the GRMHD torus path. It displays readiness before starting a
render and does not launch a silent failing preview when no compatible source
exists.

Changing the selected source now invalidates image provenance before any MRI
preparation begins: the launcher advances the preview generation, shuts down
the old warm server, removes the old PPM, and clears the displayed image and
its source ID while retaining diagnostics. A late frame from the previous
source is rejected by both generation and source-ID checks. Consequently an
MRI preparation or render error can no longer leave an older procedural
spiral visible as if it were MRI output.

When no explicit path is passed, the pipeline searches in this order:

1. `BH_MRI_SHEARING_BOX_HDF5`
2. `data/mri/shearing_box_snapshot.{h5,hdf5,athdf}` and other compatible files
   under `data/mri`
3. `BH_MRI_SHEARING_BOX_ATLAS`
4. prepared MRI atlases under `data/mri` or `BH_CACHE_ROOT`

An HDF5 input is converted once to a content/configuration-keyed atlas under
`BH_CACHE_ROOT` (macOS default
`~/Library/Caches/Blackhole/physics-artifacts-v1`; non-macOS fallback
`${TMPDIR:-/tmp}/blackhole_cache`). Subsequent preview relaunches reuse that
atlas, including spin or viewport changes which previously repeated the HDF5
bridge. The cache key includes the full source and bridge-script
SHA-256, atlas dimensions/radial mapping, and explicit dataset keys. A same-size
file whose contents change while its timestamp is restored receives a new key.
Cache locks record PID and creation time, recover dead/stale or ownerless
creation-window locks, time out rather than waiting forever, and are removed if
the builder fails. The atlas binary and JSON sidecar are treated as one logical
artifact: invalid-pair recheck, deletion, rebuild, and final validation all run
under the same lock. A competing process cannot delete a newly published binary
while its matching sidecar is between atomic renames.

For an external source, the bridge accepts activity only through the
identity-declared local magnetic components and derives exactly the
data-backed Maxwell-stress proxy `max(-B_x B_y, 0)`. A supplied dataset merely
named `activity`, `stress`, or `dissipation` is not an admissible substitute.
The bootstrap importer is a separate trusted, explicitly non-scientific path.
Neither path creates missing turbulence or substitutes an unrelated GRMHD
snapshot.

## External HDF5 scientific identity and immutable admission

An arbitrary readable HDF5 file is not an MRI source. Every external snapshot
must provide exactly one `blackhole-mri-scientific-identity-v1` document:

- embedded as the HDF5 attribute `mri_scientific_identity_v1`; or
- adjacent as `<snapshot>.mri-identity.json`, whose wrapper binds the exact
  snapshot bytes with SHA-256.

Both forms at once, neither form, a symlinked sidecar, or a sidecar whose source
hash differs are rejected. The canonical `runIdentity` records `runID`,
`seriesID`, configuration SHA-256, unit system, code/version/commit, MHD and
energy/radiation equations, local co-rotating geometry, axis order, grid shape,
domain extents, shear/orbital parameters, boundary conditions, initial model
and seed, and the exact `B_x`/`B_y` dataset paths, components, basis, units, and
sign conventions. `frameIdentity` separately records a unique `snapshotID`,
`orbitsEvolved`, simulation time, and units. The HDF5 `orbits_evolved`
attribute, declared axis order/grid shape, and finite equal-shaped magnetic
payloads must agree with that document.

V1 does not accept free-form magnetic orientation text: `B_x` must declare
`right-handed +x`, `B_y` must declare `right-handed +y`, and both components
must use the same unit string. A different sign convention or component-unit
pair needs an explicit future coordinate/unit bridge, not a permissive label.

Dataset names, `problem_id`, or a generic schema marker are never used to infer
scientific identity. A radiative source requires additional explicit identity
for effective temperature at a declared photosphere, including its dataset,
units, photosphere definition, opacity model, and thermodynamic closure; its
HDF5 radiative flags and units must agree. Otherwise the atlas temperature
lane remains exactly one.

A temporal stack must retain one canonical run-identity hash and `seriesID`,
while every frame has a unique snapshot identity and strictly increasing
orbit. Mixed-run siblings are ignored/rejected rather than concatenated.

Admission also protects against a writer changing a snapshot during
preparation. The bridge records device/inode/size/mtime/ctime, computes the
source SHA-256, copies the source into a private immutable temporary snapshot,
opens only that copy with HDF5, then rechecks the original stamp and SHA-256
before publishing. Atlas and sidecar publication is atomic and
content-addressed. The GUI keeps only the resulting validated single atlas or
atlas stack in its render binding; raw MRI HDF5 is never emitted in renderer
arguments. A source replacement, symlink retarget, stale async completion, or
final pre-render SHA mismatch invalidates readiness and fails closed.

The GUI's retained admission now covers more than the HDF5 identity. It stores
the resolved path, SHA-256, and device/inode/size/mtime/ctime stamp for the
admitted first atlas and optional stack manifest, plus every stack
frame/sidecar. It also binds the active atlas builder, stack builder, and
scientific-identity validator by path/SHA/stamp. A low-cost stamp monitor makes
Render/Play not-ready, clears old frame evidence, and shuts down the warm
renderer if any member changes; deterministic preparation is then scheduled
again. Final render performs a full SHA-256 recheck of the same set. The warm
preview setup token includes the admitted fingerprint, so an exact-path
replacement cannot reuse a process configured for old atlas bytes. Focused
negative controls regenerate fresh fixtures under `/private/tmp` and replace
the manifest or atlas at the same path, mutate each active builder/validator,
and replace a dependent sidecar while leaving the source HDF5 unchanged. This
P1 gate does not rewrite or bless archived generated binaries under
`data/mri`.

The user-facing flow remains one selection: choose the HDF5 file. Identity
validation, compatible-series discovery, single-atlas fallback, cache
selection, and GUI binding happen automatically off the main thread. Invalid
data remains visible as a preparation error instead of becoming a procedural
or stale image.

Focused contract gates are:

```bash
python3 scripts/validate_mri_scientific_identity.py
python3 scripts/validate_mri_planner_admission.py
python3 scripts/validate_gui_mri_external_hdf5.py
```

If no source exists, the GUI offers **Prepare Athena++ Preview Dataset**. This
clones the official Princeton Athena++ repository, builds its `strat` problem,
runs a zero-net-vertical-flux stratified shearing box for twelve orbits, and writes
`data/mri/shearing_box_snapshot.h5` with code commit and simulation parameters
embedded as HDF5 attributes. The bootstrap grid is deliberately small
(`12 x 24 x 36`) so setup completes on a workstation. It is a real MHD solve
and enables the interactive renderer, but is explicitly labeled under-resolved
preview data and must not be used for paper-grade morphology or statistics. Its
fixed label is **`preview/bootstrap; Maxwell-stress axisymmetric statistics
only; no radiative Teff or global MRI morphology`**, and
`scientificPromotion=false` is fail-closed in the manifest and GUI loader.

The official `athinput.strat` seed is stochastic in form but deterministic in
this run: `amp=0.025`, `ipert=1`, with `iseed=-1-meshblock_gid`. HDF5, every
atlas sidecar, and the stack manifest record this as
`simulationInitialPerturbation`. This is the simulation's MRI seed, not a
renderer-added swirl/noise texture. `arbitraryNoiseInjected=false` refers only
to the atlas/renderer bridge and must not be read as “the MHD initial condition
contains no random perturbation.”

The same operation is available without the GUI:

```bash
python3 Blackhole/scripts/prepare_mri_shearing_box_preview.py
```

The preparation excludes the `t=0` initial condition, retains the final five
evolved outputs, writes every HDF5/atlas/sidecar through private temporary files
plus atomic replacement, maps each through the same bridge, and writes the
hash-bound schema-v3 `data/mri/atlas_stack/manifest.json` atomically. Existing
HDF5 is schema/shape/attribute/finite-value checked; a missing or incomplete
stack is rebuilt from the retained snapshots without rerunning Athena++. The renderer
keeps those atlas frames in memory. Warm-preview `time` commands interpolate
the shared Metal texture without re-reading HDF5 or rebuilding pipelines; the
GUI exposes the same path as a phase slider and Play/Pause control. For the
non-radiative bootstrap, playback updates the measured axisymmetric activity
time-series diagnostic but does not animate brightness morphology; the analytic
NT body and atlas temperature multiplier remain unchanged at exactly one.
Playback uses the preview fast-trace profile and coalesces stale requests. The launcher
adds the scoped preview base envelope `maxSteps=1600, h=0.02` (the current warm
fast derivative is `800, 0.04`); these controls are bounded separately from
scientific CLI and HQ defaults. A strict fast/full terminal-ledger gate is
authoritative; an envelope is not
declared render-safe merely because its beauty frames look plausible. The
non-radiative bootstrap updates its finite activity diagnostic at 30 Hz without
submitting a brightness re-render. For a separately certified radiative stack,
the phase producer runs at 30 Hz while the renderer coalesces stale requests;
the displayed radiance cadence remains bounded by measured render throughput.
Pause and manual slider settling restore a full-integrator frame at the selected
phase. Athena clone/build/run output is captured through an unbounded temporary log
file rather than a bounded `Pipe`; a >2.4 MB regression prevents child/parent
deadlock when preparation emits extensive compiler logs.

The temporal stack is bound only to the bundled bootstrap snapshot. If the
user chooses a different HDF5 file, the launcher uses that file and does not
silently substitute the bundled stack. A custom single snapshot is rendered as
a static cached atlas until a matching time-series manifest is prepared.
Unexpected warm-renderer exits now retain a bounded stderr/stdout diagnostic
tail in the GUI instead of leaving the preview indefinitely at `Warming up`.
The launcher marks a stack ready only when every frame exists at the declared
dimensions, schema/hash bindings and active builder hashes verify, and every
sidecar rejects global Fourier phase reconstruction, analytic global shear
winding, and any local-box spatial phase. For bootstrap/non-radiative data,
`x=1`, `y` is spatially constant, `z=0`, and `w=1`. A separately certified
external radiative-photosphere source may vary only `x` over the declared
`[0.65, 1.80]` T_eff multiplier range; `y` remains axisymmetric and `z/w`
remain fixed. `PreviewReady` and `ScientificPromotion` are separate:
the bundled bootstrap is render-ready but explicitly reports
`ScientificPromotion=false`. An older swirl-generating cached stack is
therefore not silently accepted as current MRI preview data.

The project now has two explicit math contracts. `Debug` and `Release` compile
Metal with `MTL_FAST_MATH=NO` and emit `metalMathMode=safe-precise`.
`PreviewRelease` compiles with Metal fast math and emits
`metalMathMode=fast-preview-non-scientific`; `run_pipeline.sh` accepts it only
with an explicit acknowledgement for MRI `--quality preview`. Non-MRI, HQ, and
final renders are rejected. At 144x80, the current V5 measurements are
0.220807 s median, 0.266944 s p95, or 4.52884 fps for Release
`safe-precise`, and 0.0826605 s median, 0.0857990 s p95, or 12.0977 fps for
PreviewRelease `fast-preview-non-scientific`, while the stack remains resident
in memory. The corresponding report SHA-256 values are
`8c93c9c177022428e9c4bb6196edebe0c6729ee71815501fff82d9953e3de883`
and
`3656ac2d31d8774282afb06973c244b9ac5e50bc8fe7f2b65629347b1ed0e113`.
Neither playback report permits scientific promotion. In particular, there is
no current basis for claiming scientific-mode real-time rendering.

At the actual 240x134 GUI pose, the same V5 Release product measures
0.516159 s median and 0.524062 s p95, or 1.93739 fps; report SHA-256 is
`ae9ef92631852fe03c11bff7c0b853080bf32bdd7601f612d0a0966046729244`.
This is an explicit performance failure, not a physics or terminal-ledger
failure. The non-radiative bootstrap Play path therefore updates only its
measured diagnostic at 30 Hz and intentionally keeps radiance static. A
certified radiative stack may request coalesced renders, but the GUI must not
describe their producer cadence as displayed scientific frame rate.

The direct launcher build now resolves both `swiftc` and the macOS SDK through
the active Xcode toolchain. This avoids a CommandLineTools/Xcode SDK mismatch
that previously produced a launcher compile error even though the Xcode target
itself built successfully. The combined direct-build, Xcode-build, planner,
and MRI auto-preparation gate passes 20/20 at
`/private/tmp/bh_run_gui_launcher_validation_v2/validation.json`, SHA-256
`eed6acf6569d9874aded60476a30701bf5a2a114afb1ef1882bb5bb6affd102a`.

The GUI-equivalent production playback gate is:

```bash
python3 scripts/validate_mri_playback_runtime.py \
  --configuration PreviewRelease \
  --derived-data /tmp/BlackholeDD_preview_fast \
  --no-build
```

It executes the real warm renderer on the bundled stack, records fast
and settled frame latency and image hashes, and rechecks every frame sidecar for
`globalFourierPhaseSurrogateApplied=false`,
`globalShearWindingApplied=false`, `globalAzimuthalMorphologyApplied=false`, and
`mapping.contract=axisymmetric-local-moments-v1`. It
is a runtime/artifact gate, not evidence for converged MRI physics.

## Morphology audit: apparent vortices

The first preview looked like a coherent vortex/spiral, but a source-versus-
atlas audit showed that this was not a defensible global MRI prediction. The
input tau~1 Maxwell stress contained a few local channel/patch structures. The
old bridge repeated the same small box exactly over the full disk and added
`q log(r)` to its azimuthal phase, converting local structure into perfectly
coherent diagonal bands. Relativistic projection made those bands read as a
large vortex.

The production bridge now makes the more conservative choice: it does not map
the local two-dimensional phase at all. A local shearing box cannot determine
where a structure belongs in global azimuth or radius, and any tiling,
decorrelated mosaic, Fourier synthesis, or analytic winding would manufacture
that missing information. `axisymmetric-local-moments-v1` therefore writes:

- x = 1 for the non-radiative bootstrap, leaving the analytic NT body exactly
  unchanged;
- y = the stack-normalized, source-measured axisymmetric mean of positive
  Maxwell stress, retained only as a one-point statistical diagnostic;
- z = 0 and w = 1, because the local velocity phase is not a global flow field;
- `globalAzimuthalMorphologyApplied=false`,
  `globalFourierPhaseSurrogateApplied=false`, and
  `globalShearWindingApplied=false` in every sidecar.

Only an external HDF5 source that explicitly declares a radiative photosphere,
declares that its temperature is effective temperature, supplies a positive
temperature surface, and supplies explicit temperature units may drive the
frame-wide x-channel temperature level. That level may change between frames,
but every x texel inside one `axisymmetric-local-moments-v1` frame must be
bit-identical. Spatial T_eff structure requires a separate, physically justified
global mapping contract; this local-box bridge rejects it. A dataset merely
named `temperature`, Maxwell stress, or activity cannot be reinterpreted as
T_eff.

The compose path is also isolated as `mri-shearing-box-data-v1`. It does not
invoke `comp_thin_spectral_heating_field`, PCD spirals, procedural filaments, or
camera-dependent source terms. Earlier revisions incorrectly reused the
canonical visible-disk profile and therefore did add a second procedural field
on top of the MRI atlas. A later audit found a second double-counting path: an
atlas temperature channel was treated as the profile-7 source `T_eff`, while a generic
thin-visible atlas branch added the same atlas activity again as a hot skin.
Profile 7 now bypasses that phenomenological skin; profiles 5/6 are unchanged.
Runtime metadata explicitly records all profile-7 procedural turbulence,
precision-texture, cloud, PCD, and additive-atlas-skin contribution flags as
false.

The GUI now preserves that source-owned profile for eye, rendered-camera, and
cinematic observer intents. Those choices may change only the downstream
interpreter. They may not replace the intrinsic MRI profile with `physical`,
`observational`, or `cinematic`; the GUI command-matrix validator hard-gates
this separation.

The atlas and face-on render validators hard-gate high-order periodicity as well
as low-mode and long-range-correlation diagnostics. Their calibrated negative
control is a regularly repeated local box; the positive control is finite-H
broadband structure. The archived spatially mapped atlas fails at dominant
m=25, and its actual face-on render fails at dominant m=21. The current
bootstrap atlas has exactly zero spatial deviation in its visible source
channels, and its 512-square face-on render passes the artifact guard: global
m=1..4 power `0.009071`, annular p95 `0.034249`, distant radial correlation
`0.163089`, and maximum coherent distant low-mode power `0.003147`. Evidence
report SHA-256 is
`a9973f3181a226b02c4d59230c12c8019c803214f44b477ea164812a4d8a4f4f`.
These are unsupported-renderer-pattern guards only; they do not validate a
physical MRI morphology or spectrum.

The exact 240x134 GUI-pose V5 render is separately bound to safe-precise
metallib `f131e699...` and pair manifest `a99bac42...`. Its 32,160-ray ledger
is complete: 17,447 disk hits, 1,578 captures, 13,135 outer escapes, and zero
invalid, step-limit, adaptive-reject-limit, unset, or consistency-failure
records. The PNG SHA-256 is
`921c6cec93f6352c6e7b1f2df99e91d9b54fc94a06991d8d98ad787456d57c05`;
metadata is
`/private/tmp/bh_v5_mri_exact_gui_240x134/collisions.bin.json`, SHA-256
`89dcc2df07695aa9e964d6a4b49cc9798ee8a58698a2cb5565022fb43b92effb`.
This proves renderer routing and terminal accounting only. The bootstrap still
contains no defensible spatial MRI brightness field.

The cached bootstrap remains `12x24x36` through orbit 12 and is under-resolved.
It provides a measured mean-stress time series for software and diagnostic
playback, not disk morphology. A paper-grade global morphology claim requires a
global GRMHD/GRRMHD calculation with adequate convergence and a radiative
photosphere model; a local-box image cannot supply that claim.

The directional resolution is more informative than the nominal
`12x24x36` total. In the Athena++ `1H x 8H x 12H` domain the bundled snapshot
has approximately `12, 3, 3 cells/H` in radial, azimuthal, and vertical
directions. It is therefore far below the project's declared `32 cells/H`
minimum in two directions. `scripts/validate_mri_scientific_promotion.py`
measures this from the HDF5 coordinates and keeps three claims separate:
software-path readiness, converged local MRI statistics, and a radiative
photospheric brightness source. The current bootstrap passes only the first.
It also lacks a resolution sweep, <=0.1-orbit cadence, an explicit dissipation
field, an optical-depth field, and radiation/energy physics. Positive Maxwell
stress is an honest structural proxy, not a calibrated emissivity.

More precisely, the bootstrap is isothermal, has the radiation and energy
equations disabled, uses opacity `1` in code units to choose a tau~1 proxy, and
sets activity to `max(-Bx*By,0)`. That field is neither measured dissipation nor
physical `T_eff`; the selected surface is not a calibrated radiative
photosphere.

```bash
python3 scripts/validate_mri_scientific_promotion.py
```

This audit can never promote a local box to a global-disk calculation; global
radial coupling, curvature, and disk-wide phases are absent by construction.

Static Phase A usage:

```bash
python3 Blackhole/scripts/build_shearing_box_atlas.py \
  --input /path/to/real_shearing_box_snapshot.h5 \
  --output /private/tmp/mri_shearing_box_atlas.bin

./Blackhole/run_pipeline.sh \
  --source-model mri-shearing-box-disk-v1 \
  --disk-atlas /private/tmp/mri_shearing_box_atlas.bin \
  --presentation scientific \
  --output /private/tmp/mri_shearing_box_scientific.png
```

For an identity-bearing external snapshot, the pipeline may accept
`--disk-hdf5 <snapshot.h5>` as a preparation input. The identity document,
rather than default dataset-name guesses, declares the exact local `B_x` and
`B_y` paths. The pipeline builds and validates a content-addressed atlas before
launch; the renderer itself never receives the raw HDF5 path.

## Motivation

The recommended thin disk's surface structure is a deterministic sum of ~96
sinusoidal modes plus Gaussian packets (`comp_thin_spectral_heating_field` /
`comp_thin_mri_shearing_field`). Even with a correct spectrum it reads as
synthetic: fixed phases produce a visible interference pattern, every frame is
the same field rigidly advected by shear, and the emergent intermittency of
real turbulence is absent. The goal is to drive the disk skin from a **genuine
MHD simulation** of MRI turbulence instead of closed-form functions, so the
statistics (power spectrum, shear anisotropy, log-normal intermittency, orbital
decorrelation) emerge from physics.

Active approach: **offline local shearing-box MHD simulation → axisymmetric
one-point moment diagnostic**. A local box is a real local MHD solve, but it is
not a global spatial boundary condition. Global brightness morphology is left
undefined instead of being filled with a renderer-generated phase.

## What already exists (injection points — reuse, do not rebuild)

- **Atlas format** (`loadDiskAtlas`, Resources.swift): raw
  `width × height × float4` row-major, indexed (r, φ), with a schema-v3
  `<atlas>.json` sidecar containing dimensions/radial mapping, full
  source/atlas SHA-256, builder SHA/configuration, and mapping guards. Channels consumed
  by `disk_sample_atlas` (volume_rt.metal): **x = certified axisymmetric T_eff
  multiplier** (bootstrap: exactly 1), **y = axisymmetric activity diagnostic**,
  z = 0, w = 1. The v3 bootstrap contract rejects spatial variation; certified
  external radiative T_eff may vary x only in `[0.65,1.80]`.
- **Blend knob**: in profile 7, `--disk-atlas-density-blend=0` is neutral and
  positive values sample only the validated atlas. It never mixes a procedural
  bridge/probe/cloud-noise field into this source.
  `--disk-atlas-r-min/-r-max/-r-warp` set the radial mapping.
- **HDF5→atlas bridge**: `--disk-hdf5 <snap.h5> [--disk-hdf5-out atlas.bin]`
  is a preprocessing interface. For MRI, it admits only the explicit
  scientific-identity contract and converts the immutable source copy into the
  axisymmetric atlas. Only `--disk-atlas`/`--disk-atlas-stack` reaches the
  renderer.
- **PLUTO hook**: `--disk-pluto` + `resolve_pluto_hdf5` (run_pipeline.sh) route
  a PLUTO snapshot through the same bridge. PLUTO emits HDF5 natively, so the
  existing path can carry shearing-box output with a dedicated builder.

So the work is: (1) produce the simulation, (2) write a box→atlas builder in the
established style, (3) add a source model that loads it and blends over the NT
temperature backbone, (4) document/label per the physics contract.

## The simulation (offline, one-time per parameter set)

- **Code**: PLUTO (already hooked) or Athena++, isothermal or ideal-MHD,
  **stratified shearing box** (vertical gravity → a real photosphere + a
  buoyancy-driven magnetic corona, which is exactly the emitting skin).
- **Setup**: co-rotating Cartesian patch (x=radial, y=azimuthal, z=vertical) at
  a reference radius r0; Keplerian shear v_y = −(3/2)Ω x; shear-periodic in x,
  periodic in y, outflow in z. Seed a weak net-flux or zero-net-flux field;
  evolve through MRI growth into saturated turbulence (~tens of orbits).
- **Resolution**: ≥ ~32 cells per scale height H to resolve the MRI channel and
  the turbulent cascade to a few tenths of H (the photospheric smoothing scale
  the renderer already assumes).
- **Output**: at minimum, a time series (cadence ~0.05–0.1 orbital period,
  spanning ≳1 orbit) of identity-declared local `B_x` and `B_y`. The current
  bridge derives `max(-B_x B_y,0)` only as a one-point structural diagnostic;
  it is not dissipation or surface brightness. A source may drive temperature
  only when a radiation calculation separately certifies effective
  temperature at a declared photosphere with units and closure provenance.

## The box→atlas bridge (new python, `build_shearing_box_atlas.py`)

Mirrors the existing HDF5 bridges. Steps:

1. **Read** an immutable copy of each identity-bearing HDF5 snapshot; load the
   exact declared `B_x`/`B_y`, validate shape/axis/sign provenance, and derive
   `max(-B_x B_y,0)`. Read T_eff only under the explicit radiative-source
   contract.
2. **Reduce, do not spatially map**: measure positive-stress mean, variance,
   quantiles, and positive fraction. Preserve those values and the stack-wide
   normalization in sidecars and the manifest. Do not tile, warp, wind,
   Fourier-synthesize, or copy local velocity phase across the disk.
3. **Temperature fail-closed**: use x=1 unless an external source explicitly
   certifies radiative photospheric T_eff and units. Activity never drives x.
4. **Write** an axisymmetric `atlas.bin` (float4: x = certified T_eff multiplier
   or 1, y = normalized mean-stress diagnostic, z=0, w=1) plus sidecar. A stack
   records diagnostic evolution; it does not invent morphological evolution.

## Renderer integration (small, mostly wiring)

- New source model **`mri-shearing-box-disk-v1`** (run_pipeline expansion +
  GUI manifest): thin disk, NT/grmhd-hybrid temperature backbone (unchanged),
  `--disk-model atlas` with the shearing-box atlas, `--disk-atlas-density-blend`
  high. Missing data is a visible not-ready state, never a procedural fallback.
- The isolated MRI profile disables the generic hot-skin/activity branch. The
  non-radiative bootstrap y channel remains diagnostic metadata and does not
  become visible emissivity. Only certified T_eff in x may alter the NT body.
- Time animation is implemented as a **linear-clamped** atlas stack keyed to
  normalized source time. Each frame records its actual HDF5
  `orbits_evolved`; displayed time is `(t-t_first)/(t_last-t_first)` in `[0,1]`.
  Adjacent measured frames are linearly interpolated, values outside the range
  clamp to the first/last snapshot, and the last frame never interpolates back
  to the physically unrelated first frame. Play stops at 1; pressing Play again
  explicitly restarts at 0. The warm preview updates the shared texture without
  rebuilding Metal pipelines. This is visualization interpolation, not an MHD
  time integrator.

## Physics contract / labeling (mandatory)

- Document the simulation provenance: code + version, box size in H, resolution
  per H, field topology (net-flux/zero-net-flux), β, orbits evolved, snapshot
  cadence. This becomes the source model's contract block.
- Label honestly: **"local shearing-box MRI one-point statistics measured beside
  an analytic thin-disk render; no global morphology or radiative T_eff,"** NOT
  "a global MHD disk" or a spatial MRI brightness prediction.
- Model level: ~L2.5 — genuine MHD turbulence input, not a self-consistent
  global disk (that is Tier 3).

## Phasing & verification

- **Phase A (bridge + static atlas)**: run one stratified box; build the atlas;
  wire `mri-shearing-box-disk-v1`; render and compare to the procedural skin.
  Because the supported mapping deliberately discards local spatial phase,
  verify preserved one-point stress moments, absence of unsupported global
  modes, content/hash fail-closure, and the certified T_eff radiance response.
  A render-to-box spatial spectrum/PDF equality claim is invalid for this
  axisymmetric one-point mapping. Also require unchanged unrelated-source
  guardrails and green raw-purity/presentation gates.
- **Phase B (radial fidelity)**: 2–3 boxes at representative radii, interpolated;
  verify the inner-vs-outer structure scale tracks H(r).
- **Phase C (animation)**: preview-scale snapshot stack + warm texture
  interpolation is implemented. Scientific completion still requires a
  converged snapshot cadence and an orbital-autocorrelation benchmark.

## Risks / honest limits

- Local box ≠ global disk: it supplies no defensible grand-scale phase, radial
  transport coupling, or curvature. The implementation removes only
  renderer-generated global modes unsupported by the local box; genuine global
  GRMHD disks may contain physical large-scale dynamo or coherent modes.
- Single-radius mapping is an approximation; mitigated by H(r)/F_NT(r) scaling
  and optional multi-radius boxes.
- Requires an offline MHD toolchain (PLUTO/Athena++ + h5py); the sim is a
  one-time cost per parameter set, cached as atlas data in-repo like the GRMHD
  dumps.
- Not Tier 3 (global rad-MHD); this is deliberately the tractable step that
  replaces the synthetic math with genuine MHD statistics.

## Not doing (explicitly out of scope for this design)

- Solving global disk MHD in-renderer.
- Changing the physics core, transfer, exposure, or camera paths.
- Touching the default/legacy disks — this is a new, opt-in source model.
