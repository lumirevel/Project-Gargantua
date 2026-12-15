# Gates in the repo V1 (architecture stage E)

Status: implemented on `refactor/route-consolidation`. No renderer change.
Archiving validators of retired contracts is a user decision (section 5).

## 1. What changed

- `validation/gates.json`: machine-readable registry, contract -> gate
  command -> threshold, with a tier per gate.
- `validation/run_gates.py`: runs gates by tier or id, skips (never passes)
  a gate whose environment, paths or records are missing, and writes an
  optional JSON report.
- `validation/mri/`: the 29 MRI gate tools that existed only in
  `~/bh_toolchain/mri_tools` (every tool a realism contract names, plus
  their local imports). `import_manifest.json` records each source file's
  sha256. Data and formal-run records stay outside the repo.
- `validation/exposure_invariance.sh`, `validation/scene_expand.sh`: the
  stage-D runtime gate and a scene-file gate.
- `tests/baseline/pipeline_argv_v1.json`: the stage-C argv baseline
  (home directory normalized to `<HOME>`); `pipeline_argv_snapshot.py
  --check` compares against it.

Tiers:

| Tier | Needs | Gates |
|---|---|---|
| static | Python only | compose-param-ownership, its self-test |
| build | a current Release build | scene-files-expand, pipeline-argv |
| formal-data | recorded formal runs under `~/bh_toolchain/mri_work` | mri-time-v2-formal, mri-time-v1-formal, mri-fcol-v1-formal |
| gpu | renderer + MRI library | hero-golden-quick, hero-golden, exposure-invariance |

A formal-data gate re-evaluates a recorded run. The runner builds a fresh
directory of symlinks to the record without the gate's output files, so
an evaluator writes its `gates.json` beside the links, never into the
record.

## 2. Path rewrites in `validation/mri/`

16 of 29 files were rewritten, by rule, nothing else:

- `sys.path` entries for `~/bh_toolchain/mri_tools` -> the file's own
  directory; for an old worktree's `Blackhole/scripts` -> this repo's.
- shell `WT=<old worktree>` -> `WT="${WT:-$BH_REPO}"`, with `BH_REPO`
  the git top level of the script; `$HOME/bh_toolchain/mri_tools` ->
  `$BH_MRI_TOOLS` (= `validation/mri`).
- data inputs become overridable: `BH_MRI_SNAPSHOT_H5`,
  `BH_ATHENAK_FLUX_DIR`, `BH_BIN` (defaults keep the old locations under
  `$HOME`).

The formal shell drivers now run against the checkout they live in, not
the worktree they were written for. Re-running one is a new formal run,
not a replay.

## 3. Validation

Evaluator parity, original tool vs repo copy, same recorded data, fresh
symlink mirrors:

| Evaluator | Record | Old vs new | New vs recorded result |
|---|---|---|---|
| `eval_time_v2.py` | formal_time_v2 | identical | identical |
| `fcol/eval_fcol.py` | formal_fcol_v1 | identical | identical |
| `fcol/eval_f3.py` | fcol_char/p7 | identical | identical |

All shell files pass `bash -n`; all Python files compile. No file in
`validation/` names the home directory, an old worktree or `mri_tools`.

Runner results (2026-12-16):

```
PASS compose-param-ownership
PASS compose-param-ownership-selftest
PASS mri-time-v2-formal
PASS mri-time-v1-formal
PASS mri-fcol-v1-formal
PASS scene-files-expand
PASS pipeline-argv          (89 s)
```

GPU tier: exposure-invariance PASS (stage D); hero-golden-quick PASS
(243 s) against the baseline re-captured on this branch (section 4).

## 4. Hero golden on this branch

The committed hero baseline was captured before stage B (lite32 record).
Verified with the post-B binary: 4 cases byte-identical; the 3 linear32
cases changed route `lite32 tile trace` -> `collision64 tile trace`,
linear hash changed, PNG max_abs_diff 1 (<= 2). That is the stage-B delta
predicted in `route_consolidation_v1.md`. The baseline is re-captured on
this branch with the post-B binary into `~/bh_toolchain/golden_hero_route`
(the pre-B golden copy stays in `~/bh_toolchain/golden_hero`). In the
re-captured report only those 3 cases change (route, linear and PNG
hashes); the other 4 keep their hashes.

## 5. Not done (decisions and follow-ups)

- The 148 existing `scripts/validate_*` validators are not yet in the
  registry. Registering them needs, per contract, the script, its runtime
  and its pass line; archiving validators of retired contracts needs the
  retirement decisions listed in `model_presets_v1.md` section 5.
- Uncited tools in `~/bh_toolchain/mri_tools` (prototypes, one-off
  drivers) were not imported.
- The formal-data gates depend on records that exist only on this
  machine; elsewhere they SKIP.

## 6. Risks

- A gate SKIPs when its inputs are missing; a report with skips is not a
  full pass. The runner prints the count.
- `validation/mri` copies can drift from `~/bh_toolchain/mri_tools` if the
  toolchain copies are edited later; the repo copy is now the one to edit.
