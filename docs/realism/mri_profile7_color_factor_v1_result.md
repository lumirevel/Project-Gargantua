# MRI Data Route (Profile 7) Colour Correction — Contract V1 Formal Run

Contract: `mri_profile7_color_factor_v1.md`. The user approved its gates on
2026-12-15, before this run, without change to the draft.

**Result: all 5 gates pass**, after one evaluator parsing fix, described
below.

## Run

| Item | Value |
|---|---|
| Code | `feat/mri-mosaic-atlas` at `2b7829a`, clean worktree. The change commit is `c9b5aca`. |
| OLD | Renderer built from the `81f946c` sources. Pipeline renders ran with the pre-change sources temporarily restored in the tree, then the tree was restored. |
| NEW | Renderer built from `2b7829a`. |
| Harness | `~/bh_toolchain/mri_tools/fcol/char_fcol.sh` and `eval_fcol.py` |
| Outputs | `~/bh_toolchain/mri_work/formal_fcol_v1/` (with `gates.json` and `inputs.sha256`) |

## Evaluator fix after the run (openly stated)

The first evaluation reported F5 as failing. The evaluator built the file
set from `git diff --numstat` lines without stripping the newline, so it
compared `"…/helpers.metalh\n"` with `"…/helpers.metalh"`.

- The recorded data satisfied the gate. The numstat lists exactly the two
  allowed files (+5/−2 and +3/−1). Both line checks passed (removed lines
  and added code lines).
- The fix strips the newline. No threshold or requirement changed.
- F5 was re-evaluated on the same recorded outputs. Nothing was re-rendered.
- Both versions are kept: `eval_fcol.py.formal_run` with
  `gates.formal_run_parse_bug.json`, and the fixed `eval_fcol.py` with
  `gates.json`.

## Gates

| Gate | Result | Pass |
|---|---|---|
| F1 other profiles | All 11 renders are byte-identical between OLD and NEW: 8 pipeline source models and 3 direct profiles. | ✓ |
| F2 profile 7 at f_col ≥ 1.24 | `--fcol 1.25` and `--fcol 1.3` float buffers are byte-identical. | ✓ |
| F3 profile 7 at f_col < 1.24 | See the table below. | ✓ |
| F4 default route | NEW default = explicit `--fcol 1.0`. OLD default = stored M6 baseline. NEW default ≠ OLD default. | ✓ |
| F5 scope | Only `helpers.metalh` (two expressions plus comments) and `run_pipeline.sh` (one default plus comment) change. | ✓ |

F3 details, per channel (R, G, B):

| Check | f = 1.1 | f = 1.0 | Threshold |
|---|---|---|---|
| (a) p99 \|Δ\| | 0.0013, 0.0015, 0.0005 | 0.0023, 0.0027, 0.0010 | ≤ 0.01 |
| (b) max \|Δ\| on non-negligible pixels | 0.0017, 0.0021, 0.0005 | 0.0028, 0.0034, 0.0007 | ≤ 0.02 |
| (c) median green ln(I_1.0 / I_1.25) | — | 0.416 | ≥ 0.3 |

## What this establishes

- On the MRI data route, `--fcol` is now honored down to 1, and the route
  default is f_col = 1.
- The renderer's response to f_col matches an independent diluted-blackbody
  recolor within 0.4 %.
- Every other profile and every explicit f_col ≥ 1.24 renders exactly as
  before. This includes the mosaic contract harnesses, which pass
  `--fcol 1.25`.

The contract's limits apply unchanged: f_col is constant, about 1 % of hits
lie above 3 × 10⁴ K, and other profiles keep the 1.24 floor.
