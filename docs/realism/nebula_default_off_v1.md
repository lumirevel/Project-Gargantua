# Procedural Nebula Default Off V1

Status: done on `interp/no-default-nebula`, 2026-12-16. User decision:
"네, 0으로 내려 줘" ("yes, set it to 0"), after seeing the lensed nebula
band in a hero frame rendered with `--background stars`.

## What changed

`--bg-nebula-strength` now defaults to 0. Previous defaults:

| Presentation / look | Old default |
|---|---|
| eye presentation | 0.18 |
| `--look realistic` | 0.22 |
| anything else | 0.30 |

The band is fbm noise with dust lanes and no physical scale. Black-hole
lensing wraps it into bright swirling rings that read as structure, and
its display-domain brightness ignores exposure
(`sky_absolute_radiance_v1.md`). It is now drawn only when
`--bg-nebula-strength` is given. This is an interpreter-only change: no
transport, disk or trace code is touched.

## Who sees a difference

Only renders whose sky is on (`--background stars`, or the binary default
for eye/cinema presentations, `--look realistic` or camera model 2) and
that do not pass `--bg-nebula-strength`.

- Hero renders, the hero golden set and the GUI are unaffected: they all
  render with `--background off`. The GUI's
  `legacy-thin-disk-preset-default` replay is also unaffected, because the
  dngr-volume route forces `--background off`.
- In `run_pipeline.sh`, the routes that leave the background to the
  binary and default to the starfield lose the band: dngr-volume when the
  user overrides `--background`, and `grmhd-temperature-flow-diagnostic`
  (eye presentation).
- `--sky-catalog` renders in display mode keep their catalog stars. Only
  the band is gone.

## Validation

- W13 hero at 1920x1080 with `--background stars` and the catalog: the
  nebula rings are gone and the stars remain. Before/after comparison
  sent to the user.
- Static gates pass. `pipeline-argv` passes; the binary argv is unchanged
  because the default lives in the renderer.
- The same branch also makes `pipeline-argv` deterministic. The snapshot
  pins `BH_PYTHON` to its own numpy-capable interpreter, because the
  dngr-volume cases used to pass or fail depending on whether a
  photosphere artifact was already in `~/Library/Caches`. The regenerated
  artifact is byte-identical, and cold-cache and warm-cache snapshots
  agree on all 75 cases. The baseline now records argv for the three
  dngr-volume cases; no other case changed.
