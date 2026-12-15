# Architecture Inventory V0 (Phase 0 of the simplification plan)

Status: read-only measurement, 2026-12-15. No renderer behaviour changed.
Base: `docs/architecture-inventory` = `feat/cinema-bloom` (7d2d6b1) merged
with `feat/mri-mosaic-atlas` (f030f22).

Goal of the plan this inventory feeds: one scene file in, a physics stage
that emits a versioned radiance frame, an interpreter stage that only reads
that frame, one canonical execution route, source models as small plug-ins,
and gates as code in the repo. Every refactor step must keep a fixed scene
set byte-identical (or within the existing golden thresholds) before the next
step starts. Physics changes are not mixed into the refactor.

This document records what exists and how it is used, and proposes keep /
merge / retire candidates. Nothing is retired by this document; each cut is a
separate, reviewed step.

## 1. Size

| Area | Size |
|---|---|
| Swift renderer (`Blackhole/Sources`) | 32,659 lines in 58 files |
| Metal (`Blackhole/Metal`) | 36,711 lines in 70 files; 59 kernels, 29 of them compose kernels |
| `Blackhole/run_pipeline.sh` | 8,370 lines of bash, 67 functions, 15 embedded Python blocks |
| `scripts/` | 203 files, 146,048 lines (148 `validate_*`, 28 `benchmark_*`) |
| `Blackhole/scripts/` | 49 files, 24,518 lines |
| `tools/` (GargantuaLauncher, cuda_probe) | 12 files, 6,781 lines |
| Out-of-repo harness (`~/bh_toolchain/mri_tools`) | 44 files, 2,543 lines (all MRI V1/V2, W13/W17 gates) |
| `docs/realism` | 126 files |
| Golden regression set (`tests/baseline`) | 9 cases (3 core + 6 extended), last updated 2026-12-04 |

The validation scripts are twice the size of the renderer itself.

## 2. CLI flags

Measured with `scripts/inventory_cli_flags.py` (added with this document).

| Measure | Count |
|---|---|
| Flags parsed by the renderer | 266 |
| Flags `run_pipeline.sh` knows (incl. its own) | 507 |
| Renderer flags the pipeline injects as route defaults (`append_swift_default`) | 74, at 284 call sites |
| Renderer flags used by the current MRI/hero harness | 42 |
| Renderer flags named in any realism doc | 131 |
| Renderer flags referenced nowhere outside the parser (any branch, any doc) | 5 |
| Renderer flags only the pipeline passes (no harness, script or doc) | 36 |

Where flags are parsed: `ParamsBuilder.swift` 124, `RendererProductPair.swift`
98 (a second, hand-kept argument list plus fingerprint), `ParamsBuilderVisual`
44, `ParamsBuilderVisible` 39, five more files with 9–17 each.

Adding one interpreter flag (camera bloom, 006cc0f) touched six places:
`ResolvedRenderConfig`, `ParamsBuilder`, `PackedParams` + Metal struct,
two compose phases, `RendererProductPair` (arg list, fingerprint, camera-off
check), and the `run_pipeline.sh` passthrough and help.

Referenced nowhere, also checked on `feat/gui-cli-option-parity`,
`exp/cuda-video-s1`, `preview-performance-v2` and
`origin/codex/gui-workflow-controls` (retire candidates):
`--compose-in-memory --gpu-compose --ks-observer-worldline-
--ks-observer-worldline-readback --print-science-admission-schema
--skip-collision-dump`. Most are aliases of routes that are now automatic;
`--ks-observer-worldline-` is a prefix match, not a flag.

Five more appear only in `RENDER_TAGS.md` and `docs/architecture.md`
(outside `docs/realism`): `--compose-gpu --gpu-full-compose
--regression-case --regression-out --regression-run`. They are documented,
so they stay until those documents change.

Pipeline-only (36): mostly cool-disk dust/gas opacity knobs
(`--disk-cool-*`, 8 flags), observer shutter / rolling-row timing,
ray-bundle tuning, and legacy cloud/flow knobs. These are reachable only
through a `--source-model` route default, so they are part of a model's
definition, not user options.

Most-injected route defaults: `--realism-profile` (19 routes),
`--disk-model` 17, `--teff-model` 17, `--disk-precision-texture` 14,
`--background` 13, `--disk-cloud-coverage` 13, `--disk-turbulence` 13,
`--fcol` 12.

## 3. Models, profiles, looks

### Realism profiles (renderer `--realism-profile`, IDs 0–8)

| ID | Name | Realism docs naming it | Note |
|---|---|---|---|
| 0 | legacy (default) | — | default when unset |
| 1 | physical / scientific | 1 | scientific admission path |
| 2 | observational | 0 | used by legacy-thin-disk-preset-default (corrected, retirement_v1.md) |
| 3 | cinematic | 0 | used by legacy-bh-finish-grmhd cinema (corrected) |
| 4 | physical-flow | 1 | used by grmhd-temperature-flow (corrected) |
| 5 | canonical-visible-disk-v1 | 20 | early visible-disk contract |
| 6 | physics-constrained-cinematic-disk-v1 | 11 | |
| 7 | mri-shearing-box-data-v1 | 2 (+ all W13/W17 docs via harness) | current hero path |
| 8 | mri-eddy-thin-disk-v1 | 13 | MRI V1 |

### Source models (`run_pipeline.sh --source-model`)

13 named models. By realism docs naming them: canonical-visible-disk-v1 20,
mri-eddy-thin-disk-v1 13, physics-constrained-cinematic-disk-v1 11,
mri-eddy-volume-v1 8, cinematic-physical-disk-v1 5,
grmhd-temperature-flow-diagnostic 5, mri-shearing-box-disk-v1 5,
grmhd-surrogate-disk-v1 3, grmhd-visible-disk-skin-candidate 3 (last doc
2026-06), grmhd-hot-flow-diagnostic 2, static-transfer-reference-v1 2,
slim-disk-visible-v1 1, volumetric-visible-disk-v1 1.

Effective temperature models: 5 (parametric, thin, Novikov–Thorne,
grmhd-hybrid, slim). The hero path uses grmhd-hybrid with an explicit
parametric profile (`--teff-r0 4.8 --teff-p 0.72`).

### Looks (`--look`, IDs 0–8)

| ID | Names | Docs naming it |
|---|---|---|
| 0 | default | — |
| 1 | interstellar | 0 |
| 2 | eht | 0 |
| 3 | agx, filmic | 0 |
| 4 | none, linear | 2 |
| 5 | hdr, hdr-rich, hdr-rich-bloom | 1 (current hero) |
| 6 | realistic, natural, observational | 0 |
| 7 | structure, detail, log-detail, grmhd-detail | 1 |
| 8 | sensor, sensor-filmic, camera-filmic, display-filmic | 4 |

Looks are taste, not physics: the user reviewed all of them on 2026-12-15.
Proposal is to move them from Swift `case` lists to a preset data file, not to
delete them.

## 4. Execution routes

`RenderResourcePolicy.tracePathSummary` names seven trace routes, chosen
automatically from frame size, working-set cap and flags:

1. `hdr32 direct full-frame (collision buffer elided)`
2. `lite32 full-frame collision + gpu linear compose`
3. `lite32 tile trace + hdr32 file intermediate`
4. `lite32 tiled trace`
5. `collision64 full-frame`
6. `collision64 tile trace + hdr32 file intermediate`
7. `collision64 tile trace + collision file`

Route flags read by the decision: `--trace-hdr-direct`,
`--linear32-intermediate`, `--hdr-intermediate`, `--gpu-full-compose`,
`--compose-in-memory`, `--discard-collisions`, `--tile-size`,
`--trace-linear-hdr`, `--compose-linear32-in`. 141 route conditionals
(`collisionLite32Enabled`, `directLinearEnabled`,
`effectiveUseLinear32Intermediate`, `effectiveUseInMemoryCollisions`) across
12 Swift files.

Compose kernels exist per route: `composeBH`, `composeBHLinear`,
`composeBHLinearTile`, `composeLinearRGB{,Lite,Tile,TileLite}`, histogram
kernels in Lite / Linear / Tile variants, scientific and MRI-PreviewEye
variants.

Route usage seen in the MRI work logs (`~/bh_toolchain/mri_work`):
collision64 full-frame 49, lite32 tile + hdr32 file 50, hdr32 direct 21.

## 5. Hidden couplings found in this project's recent work

Each of these cost a debugging round. They are the main argument for the
plan, more than line counts.

| Symptom | Cause | Class |
|---|---|---|
| `--fcol 1.0` ignored | pipeline route default injected first; shader floor 1.24 hidden in compose | route default + physics in interpreter |
| 4K disk-time sweep failed (exit 152) | resource policy silently switched to the 32-byte collision record above 512 MiB; fixed in 7d2d6b1 | size-dependent route switch |
| eye mode ignored `--look` | eye presentation overrides look without a warning | silent override |
| same flags, different route (CUDA port) | `run_pipeline.sh` appends defaults per `--source-model`; binary alone renders another route | route default |
| warm `--serve` preview tore / hung | tile-first legacy disk path at non-launch resolution | size-dependent route switch |
| bloom needed in two compose phases | full-GPU and HDR-intermediate compose duplicate parameter setup | route duplication |

## 6. Validation and scripts

- 148 `validate_*` scripts in `scripts/`; 140 of the 252 repo scripts are
  named in a realism doc, 112 are not.
- Largest validators: thermal synchrotron RT 3,734 lines, Kerr–KS Hermite
  event 3,203, covariant GRMHD production 2,868.
- The current MRI V2 / W13 / W17 gates live outside the repo
  (`~/bh_toolchain/mri_tools`, 2,543 lines). They are reproducible only on
  this machine.
- Gate thresholds live in prose in the contract docs; no machine-readable
  registry says which script and threshold a contract uses.
- The golden set (9 cases) has no case for realism profile 7 (current hero),
  profile 8, `hdr-rich-bloom`, the 4K path, or `--disk-time-sweep`. It cannot
  yet guard the refactor of the path the project actually ships.

## 7. GUI

The app launcher is `tools/GargantuaLauncher`. The GUI option work
(`feat/gui-cli-option-parity`, 3 commits not in this branch, last 2026-12-06)
has its own option manifest (`docs/realism/gui_option_manifest_v1.json`).
A scene file would replace that manifest as the single option surface.

## 8. Proposed keep / merge / retire candidates

Proposals only. Each needs a user decision and its own step with parity
evidence.

| Item | Proposal | Why |
|---|---|---|
| Realism profiles 7, 8, 1 | keep | current hero, MRI V1, scientific admission |
| Profiles 5, 6 | keep for now, review | many contracts cite them |
| Profiles 2, 3, 4 | keep until their legacy paths are decided | corrected 2026-12-16: each is still set by a pipeline path (retirement_v1.md) |
| Source models | keep thin-disk reference (NT), MRI data (profile 7), GRMHD volume, static-transfer reference; review the 9 others | four families cover every validated result |
| Looks | move to a preset file; keep all | taste, reviewed by the user |
| Trace routes | canonical = collision64 full-frame, tiled when memory requires, same record; lite32 and hdr32-direct kept only behind a parity gate | size-dependent silent switches caused two of six failures |
| 5 unreferenced flags | 3 no-op flags retired; `--ks-observer-worldline-readback` and `--print-science-admission-schema` kept | corrected 2026-12-16: the worldline readback has a contract and validator (retirement_v1.md) |
| 36 pipeline-only flags | move into source-model preset files | they define models, not user options |
| `RendererProductPair` arg list | generate from one flag table | 98 hand-kept duplicates |
| `run_pipeline.sh` route defaults | move to named preset files the renderer reads | 284 hidden injection sites |
| Validators | add a contract → script → threshold registry; archive scripts of retired contracts | 112 unnamed scripts |
| MRI gates in `~/bh_toolchain` | move into `validation/` in the repo (data stays outside) | not reproducible elsewhere |

## 9. Before any refactor step

1. Extend the golden set with the shipped path: W13 2.5° hero still at
   1080p (profile 7, `hdr-rich-bloom`), the same scene's linear `--hdr-out`
   buffer, a two-frame `--disk-time-sweep`, an MRI V1 (profile 8) frame, and
   one 4K frame. Thresholds: byte-identical linear buffers, the existing
   `max_abs_diff 2` for PNGs.
2. Record the route each golden case takes, so a refactor that changes the
   route is visible even when pixels match.

## Validation of this document

Counts come from `scripts/inventory_cli_flags.py`, `grep` over
`Blackhole/Sources`, `Blackhole/Metal`, `docs/realism`, and the MRI work logs.
Doc counts are lexical matches; a doc that names a model to reject it still
counts. Route usage counts come from logs on one machine.

## Risks

- Lexical counts under-count use through indirect names (route aliases,
  GUI-generated commands) and over-count rejected mentions.
- Branches not merged here (GUI parity, CUDA, preview performance) may use
  flags this inventory calls unreferenced; check them before retiring.
