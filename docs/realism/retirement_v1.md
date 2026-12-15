# Retirement V1 (first cut)

Status: done on `refactor/retire-legacy-regimes`, 2026-12-16, by user
decision ("은퇴는 너가 말한대로": legacy experimental regimes and the no-op
flags first). Last commit that still has everything: `70f3df7`. Check out
that commit to reproduce an old render of a retired regime.

## 1. Retired

`run_pipeline.sh --science-regime` (all were already `--experimental`
only, none in the GUI):

| Regime (aliases) | What it was | Replacement |
|---|---|---|
| `thin-visible` (visible-thin, thin-science, scientific-thin) | old thin-disk scientific mode | `thin-disk-visible-reference` |
| `plausible-disk-v1` (+ `-hq`, plausible-disk, thin-plausible-disk) | old name of the canonical visible disk with slightly different values | `canonical-visible-disk-v1` |
| `experience` (thin-experience, human, human-visible, eye-visible, eye) | thin disk in eye presentation | `thin-disk-visible-reference --presentation eye` |
| `dngr-thin` (interstellar-thin, interstellar-physics, gargantua-thin) | DNGR-style thin preset | none |
| `dngr-flow` (interstellar-flow, experience-flow, thin-photosphere-flow, photosphere-flow) | DNGR-style flow preset | none |
| `grmhd-eye-flow` (hot-flow-eye, grmhd-human-flow, human-grmhd-flow) | GRMHD hot flow, synchrotron, eye view | `grmhd-hot-flow` + eye presentation |
| `grmhd-photosphere-atlas` (grmhd-atlas, grmhd-thin-photosphere, grmhd-thin-eye) | GRMHD photosphere atlas view | none |

Their 7 preset files in `scenes/presets/source-models/` are deleted.

Renderer flags: `--compose-in-memory`, `--gpu-compose`,
`--skip-collision-dump`. They had been no-ops that only printed a
deprecation warning. The renderer ignores unknown flags, so an old
command line that still passes them now runs without that warning.

## 2. Kept after checking consumers

| Candidate | Why kept |
|---|---|
| `dngr-volume` | its alias `legacy-thin-disk-preset-default` is a public preset in the GUI (GargantuaLauncher, `gui_option_manifest_v1.json`) |
| `grmhd-photosphere` | `science_regime_diagnostics.py` uses it for the GRMHD photosphere opacity sweep (over-occlusion check on real dumps) |
| `--ks-observer-worldline-readback` | live diagnostic with its own contract (`kerr_ks_timelike_worldline_contract_v1.md`) and validator; the inventory's "unreferenced" was wrong |
| `--print-science-admission-schema` | small introspection flag |
| realism profiles 2, 3, 4 | still used: 2 by `legacy-thin-disk-preset-default` (rendered presentation), 3 by `legacy-bh-finish-grmhd` in cinema, 4 by `grmhd-temperature-flow` |

## 3. Consumers updated

- `science_regime_diagnostics.py`: the thin renders `thin_visible.png`
  and `experience.png` become one `thin_reference.png`
  (`thin-disk-visible-reference`); doc updated.
- `pipeline_argv_snapshot.py` and `tests/baseline/pipeline_argv_v1.json`:
  21 retired cases removed (75 -> 54).
- `run_pipeline.sh`: error list, help text, the GRMHD source-fidelity
  case list, and the grmhd-photosphere warning (it recommended
  thin-visible/experience).

Older prose docs (`docs/disk_physics_modes.md`, `docs/source_models.md`,
`docs/presentation_modes.md`, `docs/real_grmhd_data.md`) still mention the
retired names as history; this file is the record of their removal.

## 4. Validation

- `pipeline-argv`: the binary argv of all 54 remaining cases is identical
  to the pre-retirement snapshot; the only change is the edited
  grmhd-photosphere warning text (3 cases, stderr only).
- A retired regime now fails with the regime list error
  (`--science-regime dngr-thin --experimental`).
- static, build and formal-data gate tiers: PASS.
- hero-golden-quick with the retirement build: PASS (the binary change is a flag list and an error message).

## 5. Next candidates (not done)

Public source models outside the four core families
(`model_presets_v1.md` section 5): step 1 would move them behind
`--experimental` without changing any output.
