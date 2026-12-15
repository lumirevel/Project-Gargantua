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
