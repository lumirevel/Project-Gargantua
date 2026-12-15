# Model presets V1 (architecture stage C, step 1)

Status: implemented on `refactor/route-consolidation`, argv parity proven,
no render change. Retirements are proposals only (section 5).

## 1. What changed

`run_pipeline.sh apply_science_regime_defaults` held 24 `case` branches,
one per `--science-regime` / `--source-model`. Each branch mixed two
things:

- pure data: a run of `append_swift_default --flag value` lines (route
  defaults the caller has not set);
- shell logic: `set_default_disk_mode`, `set_default_presentation_mode`,
  the `--quality hq` SSAA rule, the look default, `PIPELINE_MODE`, HDF5
  preset variables, conditional appends.

The pure data moved to `scenes/presets/source-models/<regime>.json`, one
file per branch, 20 files, 229 former shell lines. Each branch now calls

```bash
apply_preset_defaults "source-models/<regime>.json"
```

which appends each key through the unchanged `append_swift_default`, in
the file's recorded `order`, so the binary argv order is identical.

The shell logic stays in the shell for now. Four branches keep their
appends inline because they are conditional (`mri-eddy-thin-disk-v1`
nested append, `dngr-volume`, `grmhd-temperature-flow` with 13 nested
appends) or interleaved with logic.

`run_pipeline.sh`: 8370 -> 8169 lines.

The preset files use the scene-file format (`docs/realism/scene_file_v1.md`)
with sections physics / observer / interpreter plus two meta keys
`order` and `source`, so the same file is also a `--scene` preset:

```bash
Blackhole --scene scenes/presets/source-models/static-transfer-reference-v1.json --print-scene-args
```

`SceneFile.swift` accepts `order` and `source` as meta keys. Section
assignment is by flag name (`--exposure-*`, `--camera-model` ->
interpreter; `--cam`, `--fov` -> observer; rest -> physics); it is a
label, not a behavior change.

Also fixed on the way (branch `refactor/scene-file`, d3d875b, merged
here): `SceneFile.swift` was missing from
`scripts/renderer_product_pair_inputs.xcfilelist`, so `run_pipeline.sh`
rejected every scene-file build as "product triplet ... content-mismatched".

## 2. Why

The source model is the physics choice; its defaults were 600+ lines of
bash that only `run_pipeline.sh` could read. The renderer, the GUI and
the scene files could not see them, which is how the CUDA port rendered
another route with "the same flags" (pipeline-only defaults). As data
files, one definition serves the pipeline and `--scene`.

## 3. Validation

`Blackhole/scripts/pipeline_argv_snapshot.py` runs `run_pipeline.sh` with
`BH_PRINT_CMD` (prints the translated binary command, renders nothing)
for 25 regimes x 3 variants (`default`, `--quality hq`, explicit override
of `--fcol`, `--look`, `--disk-turbulence`) = 75 cases, before and after,
same build:

```
75 cases, 0 differ
```

71 cases yield an argv. The other 4 fail identically before and after:
`mri-shearing-box-disk-v1` with the override variant (profile 7 contract
rejects non-neutral atlas controls, correct), and `dngr-volume` x 3 (the
pipeline's Python lacks numpy on this machine).

All 20 presets expand through `Blackhole --scene ... --print-scene-args`.

No GPU run: the binary argv is identical, so renders are identical by
construction.

## 4. Risks

- `apply_preset_defaults` starts one Python process per regime run
  (tens of ms).
- A preset edited by hand must keep `order` in sync with its keys; the
  helper uses `order` when present.
- The remaining shell logic (disk mode, presentation default, hq SSAA,
  look default, pipeline mode) is still bash-only. Moving it needs scene
  keys for "default unless set", which the scene format does not have
  yet.

## 5. Retirement proposals (user decision, nothing removed)

Repo references per public source model (docs/realism files, then
`Blackhole/scripts` files; the one script hit for most models is
`pipeline_argv_snapshot.py` itself, so most models have no other script
consumer):

| model | docs | scripts |
|---|---|---|
| canonical-visible-disk-v1 | 21 | 1 |
| thin-disk-visible-reference | 16 | 2 |
| mri-eddy-thin-disk-v1 | 14 | 2 |
| physics-constrained-cinematic-disk-v1 | 12 | 1 |
| mri-eddy-volume-v1 | 9 | 2 |
| mri-shearing-box-disk-v1 | 6 | 4 |
| cinematic-physical-disk-v1 | 6 | 1 |
| grmhd-temperature-flow-diagnostic | 6 | 1 |
| grmhd-surrogate-disk-v1 | 4 | 1 |
| grmhd-visible-disk-skin-candidate | 4 | 1 |
| thin-luminous-layer-candidate | 4 | 1 |
| static-transfer-reference-v1 | 3 | 1 |
| grmhd-hot-flow-diagnostic | 3 | 1 |
| grmhd-plasma-fluctuation-candidate | 3 | 1 |
| slim-disk-visible-v1 | 2 | 1 |
| volumetric-visible-disk-v1 | 2 | 1 |

Candidates from the architecture inventory:

- realism profiles 2, 3, 4;
- 5 unreferenced renderer flags: `--compose-in-memory`, `--gpu-compose`,
  `--ks-observer-worldline-readback`, `--print-science-admission-schema`,
  `--skip-collision-dump`;
- legacy `--experimental` regimes: `thin-visible`, `plausible-disk-v1`,
  `experience`, `dngr-thin`, `dngr-flow`, `dngr-volume`,
  `grmhd-eye-flow`, `grmhd-photosphere`, `grmhd-photosphere-atlas`;
- public source models outside the four core families (thin-disk NT
  reference, MRI data profile 7, GRMHD volume, static-transfer
  reference).
