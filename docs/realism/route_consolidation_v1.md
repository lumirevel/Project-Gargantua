# Route Consolidation V1 (step B of the simplification plan)

Status: implemented on `refactor/route-consolidation`. Plan:
`docs/realism/architecture_inventory_v0.md` section 8. The user approved
retiring the 32-byte lite collision record on 2026-12-15.

## What changed

1. Requirement-driven route choice. A `--disk-time-sweep` re-composes
   every frame from cached collision records, so it now makes the
   direct-linear route unsafe (`RenderResourcePolicy.directLinearTraceSafe`,
   reason "disk-time sweep re-composes from collision records"). Auto
   selection keeps the records; `--trace-hdr-direct off` is no longer
   needed for sweeps and was removed from `scenes/w13_hero_video_4k.json`.
2. The 32-byte `CollisionLite32` record is gone. Every route keeps the
   64-byte `CollisionInfo` record. Removed: the Swift and Metal structs and
   ABI check, the pack/unpack helpers (`collision_lite.metalh`,
   `compose_only.metal`), four lite trace kernels, three lite compose
   kernels, the lite pipelines, the host lite unpack, the `metalLiteTraceKernelName`
   metadata field, and the 16-file `collisionLite32Enabled` threading.
   Net change: about 530 lines removed.
3. A full-frame in-memory frame whose records would exceed 92% of the GPU
   working set now stops with the route to use (`--linear32-intermediate`,
   tiled trace + HDR file, same record) instead of switching record format
   silently. On this Mac (10.9 GiB working set) the full-frame route holds
   up to about 16K internal pixels (15360x8640 needs 10.1 GiB).

Trace routes before: seven, three of them lite. After: four.

| Route | Record |
|---|---|
| hdr32 direct full-frame | none (radiance written by the trace) |
| collision64 full-frame | 64 B in memory |
| collision64 tile trace + hdr32 file intermediate | 64 B per tile |
| collision64 tile trace + collision file | 64 B per tile |

## Why

- The lite record dropped `ct`, `emit_r`, `emit_phi`, `emit_z` and packed
  the direction octahedrally. On the W13 hero frame the hdr32 linear buffer
  from the lite route differed from the 64-byte route by up to 41% relative
  in some pixels (960x540 probe). Profile 8 and sweeps already had to be
  excluded from it by hand.
- The size-dependent switch to lite broke the 4K disk-time sweep
  (exit 152, fixed by hand in 7d2d6b1). With one record format that class
  of failure is gone.
- The lite kernels were compiled on every cold start (`composeLinearRGBLite`
  and `composeLinearRGBTileLite` unconditionally, the lite trace kernel
  whenever all trace kernels compile).

## Validation

Route probe: W13 hero scene at 960x540 output (1920x1080 internal), each
route forced by flags, `scenes/w13_hero_1080p.json` with overrides.

Before (lite available):

| Pair | Result |
|---|---|
| hdr32 direct vs collision64 full-frame (cinema) | byte-identical PNG |
| sweep frame vs collision64 full-frame | byte-identical PNG |
| lite32 tile + HDR file vs collision64 full-frame (cinema) | max 1/255 on 0.0012% of pixels |
| hdr32 direct vs collision64 full-frame (scientific) | max 1/255 on 0.0023% of pixels |
| lite32 tile + HDR file vs collision64 full-frame (scientific) | max 1/255 on 0.0004% of pixels |
| linear buffer, cinema vs scientific | byte-identical |

After (lite retired):

| Pair | Result |
|---|---|
| auto, collision64 full-frame, hdr32 direct: before vs after | byte-identical PNG |
| collision64 tile + HDR file vs collision64 full-frame (cinema) | byte-identical PNG |
| collision64 tile + HDR file vs collision64 full-frame (scientific) | byte-identical PNG |
| linear buffer, cinema vs scientific | byte-identical |
| 1080p-output sweep without `--trace-hdr-direct off` | runs, picks collision64 full-frame |

Validators updated for the removed names and re-run:

- `validate_scientific_output_transaction.py`: PASS-SCOPED.
- `validate_scientific_dual_artifact_provenance.py`: PASS-SCOPED.
  In both, the mutation that used to remove the paper-grade lite guard now
  shrinks the collision storage size (`count * 32`) and must be rejected;
  it is.
- `validate_kerr_ks_primary_candidate_render.py`,
  `validate_returning_radiation_render.py`: no longer expect
  `metalLiteTraceKernelName`. Not re-run (GPU heavy).
- `validate_single_event_terminal_ledger.py`: the tiled TAA case now
  expects the collision64 tile + HDR file route, stride 64, kernel
  `renderBHClassic`. Not re-run (GPU heavy).

Hero golden set (`tests/baseline/hero_manifest.json`): RESULT_PENDING.
Cases on the old lite route (`*_linear32`) are expected to change by at
most 1/255 in PNG and in their linear hash and route line; the others must
stay byte-identical.

## Risks

- Frames above about 16K internal on this Mac now need
  `--linear32-intermediate` explicitly; before, they used the lite record
  silently.
- The tiled collision64 + HDR-file route writes 64-byte records per tile
  instead of 32; tile memory doubles (64x64 tiles: 256 KiB per slot).
- Three GPU-heavy validators were edited but not re-run.
- Renders made before this change on a lite route (for example the 4K W13
  still from 2026-12-15) differ from a re-render by at most 1/255 in PNG and
  more in the linear buffer.
