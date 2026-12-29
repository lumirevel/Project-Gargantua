# Scene File V1 (step A of the simplification plan)

Status: implemented on `refactor/scene-file`. Plan and inventory:
`docs/realism/architecture_inventory_v0.md`.

## What changed

- `Blackhole --scene FILE.json` expands one JSON scene file into the
  ordinary renderer flags before any other code reads the arguments
  (`Blackhole/main.swift`, `Blackhole/Sources/App/SceneFile.swift`). After
  expansion the scene path and the flag path run the same code, including
  scientific admission, which parses the expanded arguments.
- `--print-scene-args` prints the expanded flags and exits (no Metal, no
  render).
- With `--scene`, the renderer writes `<image>.scene.json` (or
  `<output>.scene.json`): scene and preset files with SHA-256, the contract
  the scene names, command-line overrides, and the exact argument list.
- `ParamsBuilder` read `CommandLine.arguments` directly in one place (the
  `--disk-peak-temperature` / `--disk-mdot-edd` exclusion). It now reads the
  same argument list as every other flag, so the check also sees scene keys.
  Without `--scene` the two lists are identical.
- Scene files in the repo:
  - `scenes/presets/mri-v2-surface.json`: MRI V2 data surface (realism
    profile 7), the flags of `~/bh_toolchain/mri_work/look/render_look.sh`.
  - `scenes/presets/w13-2.5deg-hero.json`: W13 disk, 2.5° camera,
    `hdr-rich-bloom`.
  - `scenes/w13_hero_1080p.json`, `scenes/w13_hero_4k.json`,
    `scenes/w13_hero_video_4k.json`: output variants.

  - `scenes/presets/ks-thick-disk.json` (added 2026-12-25): the thick disk of
    doc 32 `hero1`: 4e10 Msun, 0.1 Eddington, spin 0.9, Kerr-Schild volume
    with eddy physics v2. Needs no data file.
  - `scenes/presets/thick-disk-hero.json`: its camera and the `cinema-film`
    look. `scenes/thick_disk_1080p.json`: the 1080p still.

Renderer physics, interpreter and ABI are unchanged.

## File rules

- Top level: `scene`, `contract`, `extends`, `notes`, and the sections
  `physics`, `observer`, `interpreter`, `output`, `data`. Anything else is an
  error.
- Keys are flag names without `--`. Values are strings, numbers or booleans;
  `true` passes the bare flag, `false` omits it. Arrays and objects are
  errors.
- `${VAR}` in strings expands from the environment; an unset variable is an
  error. Data that is not in the repo (the MRI library) enters this way.
- `extends` (a path or a list) is relative to the file naming it. Cycles are
  errors.
- A key may be set once across a scene and all its presets. Presets are
  split so no value is shadowed silently; output variants are separate
  scenes over a shared preset.
- Precedence: command line, then scene, then presets. The renderer takes the
  first occurrence of a flag; the expansion puts the command line first and
  drops scene keys the command line sets.

Sections are recorded in `<image>.scene.json` but not enforced yet. Mapping
every flag to physics / observer / interpreter / output belongs to the
flag-table step (C/D), which can then reject a physics key in the
interpreter section.

## Validation

1. Expansion parity, no GPU: `--scene scenes/w13_hero_1080p.json
   --print-scene-args` gives the same 32 flag/value pairs as the hero golden
   case `w13_cinema_1080p` (`tests/baseline/hero_manifest.json`): none
   missing, none extra, none different.
2. Error paths, each rejected with a message naming the file and key:
   duplicate key across scene and preset, extends cycle, unknown section,
   unset environment variable, leading dashes, array value, `--scene` twice,
   missing file (exit 2). A command-line `--width` overrides the scene value;
   `false` omits a flag; a run without `--scene` is unchanged.
3. Render parity: RESULT_PENDING

## Risks

- Flag aliases: the renderer accepts several names for some flags
  (`--hdr-out` / `--linear32-out`, `--look` aliases). If the command line
  uses one alias and the scene the other, both are passed and the renderer's
  own alias order decides. Scenes should use the canonical name; the flag
  table step removes the ambiguity.
- `run_pipeline.sh` does not know `--scene`; scenes run the binary directly
  and so skip the pipeline's route defaults by design. A scene that relied on
  a `--source-model` route default must state those flags itself.
- `<image>.scene.json` is written before the render starts. A failed render
  leaves it beside a missing or stale image.

## Thick-disk preset (2026-12-25)

```bash
tools/GargantuaLauncher/run_scene.sh -- --scene scenes/thick_disk_1080p.json \
  --output /tmp/thick.bin --image-out /tmp/thick.png
```

- What: the 31 flags that were typed by hand for every thick-disk render are
  now a scene; the launcher composer lists the disk as "Thick MRI disk".
- Why: without a composer entry, opening such a scene in the launcher kept
  the disk selected before, so it would have rendered the thin MRI surface
  without a message. A scene whose disk the composer does not have is now
  refused with a message; a scene saved by the composer (no `extends`) finds
  its disk by its flags.
- Validation: the scene expands to the same 31 flag/value pairs as the
  hand-written command (none missing, extra or different besides the output
  size), and so does the composer's command, which adds the default aperture
  and ISO. A 640 x 360 render (4 samples per pixel) of both commands gives
  byte-identical PNG and physics metadata, without `BH_MRI_V2_LIBRARY` set.
- Risks: the look is validated (doc 32, hero1), the disk is not certified.
  At 4e10 Msun a video at real speed shows no motion; the time-lapse factor
  (`--disk-time-speed`) is a decision per video and is not in the preset.

## Thin band of light (2026-12-29)

```bash
tools/GargantuaLauncher/run_scene.sh -- --scene scenes/thick_disk_light_band_1080p.json \
  --output /tmp/band.bin --image-out /tmp/band.png
```

- What: `scenes/presets/thick-disk-box-light.json` (the thick disk with the
  validated surface light of doc 36) and `scenes/thick_disk_light_band_1080p.json`
  (camera, `cinema-film` look, 1.5 stops below the metered exposure).
- Why: the framing Lumi chose from six that differ only in camera and exposure.
- Validation: expands to the same flag/value pairs as the finished 1080p render;
  at 640 x 360 (one sample per pixel) the scene and the typed command give
  byte-identical light and PNG. The launcher keeps the added flags, because it
  carries over every flag that is neither a field nor in its disk preset.
- Risks: the data file is outside the repo, at
  `~/bh_toolchain/radbox/box_light_v1.bin`; without it the scene is refused.
  Seen from 2.5 degrees the pattern strength is that of 6 degrees.
