# MRI Local-Realization Mosaic V1 — Result (formal run 1)

Contract: `mri_local_realization_mosaic_v1.md`.
Base: `cbbe5a0`. Isolated derived data was used for every build.

## Inputs

- **Atlas.** `build_mri_mosaic_atlas.py` was run on AthenaK 64/H box 1
  (seed 1). It used A100 run orbits 8.5–10 and H100 limiter run orbits
  10–16.65.
  - 31 tiles, 4340 tile uses, seed 7.
  - h/r = 0.05, r = 1–30 r_s, 4096×1536.
- **Atlas statistics.**
  - sd(ln F) = 0.476.
  - T_eff factor range 0.425–1.539.
- **Renders.** 1920×1080, `render_mosaic_v1.sh`, with no environment
  variables: mode 3 is selected by the sidecar contract alone.
- **Prototype match.** The formal route reproduces the prototype filtered
  renders bit for bit at SSAA 1 and SSAA 4.

## Gates

| Gate | Result | Value |
|---|---|---|
| M1 guards | PASS | All 7 pass; predictedBoxModeBandFraction = 0.055 (limit 0.20) |
| M2 control | PASS | Negative control fails 4 guards (e.g. globalDominantHighModeFraction = 0.905, limit 0.08) |
| M3 ring flux | PASS | Enforced in the builder, ≤ 1e-4 on the stored float32 |
| M4 range | PASS | 0.425–1.539 inside [0.223, 4.48]; also enforced in the loader |
| M5 provenance | PASS | Rejected: byte flip, builder hash, missing source, guards.pass false, mapping contract string (all exit 3) |
| M6 regression | PASS | Default profile-7 axisymmetric route PNG is byte-identical to the `cbbe5a0` build |
| M7a SSAA1 filtered vs SSAA4 filtered | **FAIL** | Float linear buffer: rms ln = 0.0723 (limit 0.045); bias −0.0006 |
| M7b SSAA4 filtered vs SSAA4 unfiltered | PASS | rms 0.0053, bias +0.0003. Measured on 8-bit PNG at matched exposure; no float unfiltered build remains |
| M8 aliasing ratio | PASS | 0.711 (limit 0.75). Measured on 8-bit PNG at matched exposure |
| M9 Doppler monotonic | **FAIL** | Linear brightness per g decile rises to decile 8 (1.351× mean), then decile 9 is 1.271× |

## Diagnosis of the failures (not a gate change)

### M7a

- The error is concentrated in geometric edges: occlusion boundaries
  between disk images, the inner edge and the photon ring.
- These lie inside the 3-pixel-eroded "interior" mask.
- Pixels with |∇ ln I| ≥ 0.5 per pixel are 1.3 % of the mask.
  - Their rms is 0.57.
  - The remaining 98.7 % have rms 0.034.
- The footprint filter does not act on those edges; only SSAA does.
- The prototype's lower numbers came from 8-bit display-mapped PNGs. That
  mapping compresses ln contrast, so those numbers were too optimistic.

### M9

- The gate does not control for intrinsic emission. The top g decile sits
  at smaller mean radius with a different T_emit.
- In the visible band a hot blackbody is near Rayleigh–Jeans. There the
  luminance scales roughly like g, not g⁴.
- A diagnostic check compares the rendered linear luminance with
  Y_bb(g·T_emit):
  - Correlation of log I with log Y_bb(gT) is 0.990.
  - Correlation of log I with log Y_bb(T) (no Doppler) is 0.925.
- So Doppler is applied. The residual decile ratio 0.67–1.20 is not
  explained by this crude V(λ) check.

## Status

**V1 is not validated.** Thresholds are unchanged. Any gate redefinition
(an edge-excluded M7a, an intrinsic-emission-controlled M9) needs Science
Architect approval and a new formal run. It must not be applied to this
result after the fact.

---

# Formal run 2 (gates V1.1)

The V1.1 gate amendment was approved by the user and written into the
contract before this run.

## Setup

- **Atlas.** Same `mosaic64_v1.bin` as run 1.
- **Filtered renders (`F_s`).** Formal build (`dd_mosaic`).
- **Unfiltered renders (`U_s`).** A measurement-only build with the mip
  chain disabled (`dd_nomip`). Its one-line source patch was reverted after
  the build and is not part of any commit.
- **Measurement.** All image gates use the float linear buffers at
  1920×1080; SSAA references are box means.
- **Scripts.** Renders came from `~/bh_toolchain/mri_tools/formal_run2.sh`.
  Gates were evaluated by `eval_mosaic_gates_v11.py`, which writes
  `gates_v11.json`.

## Results

| Gate | Result | Value |
|---|---|---|
| Edge fraction | PASS | 1.24 % of 237,889 interior pixels (limit 3 %) |
| M7a′ SSAA1 filtered vs SSAA4, non-edge | PASS | rms 0.0339 (≤ 0.045); bias −0.0001 |
| M7b′ SSAA4 filtered vs unfiltered | PASS | rms 0.0037 (≤ 0.015); bias +0.00004 |
| M7c SSAA2 filtered vs SSAA4, edges included | PASS | rms 0.0156 (≤ 0.045); bias −0.0003 |
| M8′ aliasing, non-edge | PASS | 0.0339 vs 0.0626 unfiltered, ratio 0.54 (limit 0.75) |
| M9′ Doppler, 265,161 hits | PASS | See below |

M9′ detail:

| Quantity | Value | Requirement |
|---|---|---|
| Predicted Doppler slope `s_pred` | 2.380 | — |
| Residual slope with Doppler | −0.0001 | ≤ 0.119 |
| rms of ln(I/P) | 0.0082 | ≤ 0.03 |
| No-Doppler slope | 2.380 | ≥ 1.904 |

M1–M6 are carried over from run 1 unchanged: same atlas and same code.
The only change since run 1 is a comment-free restore of `RenderSetup.swift`.

## Status

**V1 contract with V1.1 gates: PASS.** As stated in the contract, the edge
threshold and the M9′ tolerances were set after characterizing run 1, so
run 2 confirms the pipeline. M7c was the untuned requirement and passes
with margin.

Recommended production setting: SSAA 2 with footprint filtering. SSAA 1 is
acceptable for previews; its residual error sits on geometric edges.

Open limits (unchanged):

- Single 64/H box, 31 tiles reused about 4,300 times. Seeds 2–4 are pending
  on GPU.
- Constant h/r.
- No time evolution.
- The footprint filter ignores lensing magnification.

---

# Kerr formal run (gates V1.2)

The Kerr extension and gates K1–K2 were written into the contract, with the
user's approval, before this run.

## Atlas

`mosaic64_v3.bin`:

- 187 tiles from 64/H boxes with seeds 1–4.
  - Seeds 2–4 cover orbits 8.5–20.
  - Seed 1 covers A100 orbits 8.5–10, then the H100 limiter restarts for
    10–15 and 15–20.
- Each tile is used about 28 times.
- h/r = 0.05, r = 0.5–30 r_s, 4096×1536, seed 7.
- Atlas sd(ln F) = 0.424.
- Builder gates:
  - All 7 periodicity guards pass.
  - The negative control fails 4 guards.
  - Ring flux and range gates pass.

## Renders

- Same camera and scripts as formal run 2, plus `--metric kerr --spin 0.9`.
- Script: `~/bh_toolchain/mri_tools/formal_kerr09.sh`.
- The binaries are unchanged: `dd_mosaic` (filtered) and `dd_nomip`
  (measurement only).

## Results

| Gate | Result | Value |
|---|---|---|
| Edge fraction | PASS | 0.44 % of 316,518 interior pixels |
| M7a′ | PASS | rms 0.0342 (≤ 0.045); bias −0.0008 |
| M7b′ | PASS | rms 0.0042 (≤ 0.015); bias +0.00002 |
| M7c | PASS | rms 0.0117 (≤ 0.045); bias −0.0002 |
| M8′ | PASS | 0.0342 vs 0.0584 unfiltered, ratio 0.59 |
| M9′ | PASS | See below |
| K2 coverage (a = 0.998) | PASS | Smallest hit r_BL/r_s = 0.6185, which is the ISCO 0.6185 and above rNormMin 0.5 (380,369 hits) |

M9′ detail (351,267 hits):

| Quantity | Value | Requirement |
|---|---|---|
| Predicted Doppler slope `s_pred` | 2.267 | — |
| Residual slope with Doppler | −0.0003 | ≤ 0.113 |
| rms of ln(I/P) | 0.0094 | ≤ 0.03 |
| No-Doppler slope | 2.266 | ≥ 1.813 |

## Status

**Kerr extension V1.2: PASS.** This is the first gate measurement on Kerr
frames; no tolerance was characterized on Kerr data.

For spins up to 0.998, use an atlas with rNormMin ≤ 0.5 r_s.

Remaining Kerr-specific limits:

- **Shear.** The box shear is Keplerian (q = 1.5). The relativistic shear
  near the ISCO is not represented.
- **Temperature profile.** ~~Profile 7 keeps its analytic T_eff profile, not
  Kerr Novikov–Thorne.~~ Corrected (V1.3): the record T follows the Kerr
  Page–Thorne shape for the actual spin within ±2 % over 1.4–7.8 r_s. Only
  the normalization is the T0 calibration. A physically normalized route is
  available (see contract V1.3).

# V1.4 formal run (Kerr tile scale + area texel filter, a = 0.9)

Contract V1.4 was committed (`6ca04d8`) before this run. No threshold
changed.

## Atlas

`mosaic64_v5_kerr09_area.bin` was built with `--kerr-spin 0.9 --texel-filter
area`. All other inputs are the same as v3: 187 tiles, seed 7, h/r 0.05,
r = 0.5–30 r_s, 4096×1536.

- SHA-256 (payload): `36de83be…381c`.
- 12,914 tile placements.
- sd ln F 0.414 (v3 0.424, v4 0.427).
- T_eff factor range [0.467, 1.456].
- Build time: 10 min 26 s on an M1 Pro.

## Results

| Gate | Result | Value |
|---|---|---|
| R1 mapping | PASS | max relative error 5.4e-7 (≤ 1e-5) over 4 spins × 5 radii |
| R2 texel filter | PASS | max abs ln error 2.9e-11 over 216 texels (≤ 1e-9) |
| R3 spin binding | PASS | refused at spin 0 and 0.95 (exit 3); accepted at 0.9 |
| R4 point regression | PASS | `--texel-filter point` reproduces v3 and v4 byte for byte |
| M1 guards | PASS | all 7 pass with the per-row mapping |
| M2 control | PASS | control fails 2 guards (global dominant / top-two high-mode fraction) |
| M3 ring flux | PASS | 7.2e-9 |
| M4 range | PASS | [0.467, 1.456] within [e^-1.5, e^1.5] |
| M6 regression | PASS (carried) | Same `dd_mosaic` binary as the profile-7 byte-identity check against `cbbe5a0`. Only Python tooling changed since. |
| Edge fraction | PASS | 0.81 % of 318,281 interior pixels |
| M7a′ | PASS | rms 0.0326 (≤ 0.045); bias −0.0008 |
| M7b′ | PASS | rms 0.0037 (≤ 0.015); bias +0.00001 |
| M7c | PASS | rms 0.0107 (≤ 0.045); bias −0.0003 |
| M8′ | PASS | 0.0326 vs 0.0586 unfiltered, ratio 0.56 |
| M9′ | PASS | s_pred 2.251; residual slope −0.0003 (≤ 0.113); rms 0.0091 (≤ 0.03); no-Doppler slope 2.251 (≥ 1.801) |

**Binaries.**

- Filtered renders: `dd_mosaic` (sha `3124d8ed…2cde`).
- Unfiltered measurement renders: `dd_nomip` (sha `b3d90ae6…4ef4`), the
  2026-12-12 measurement-only build used in the V1.2 run.
- Renders ran with `BH_PROJECT_ROOT` set to the feature worktree, so the
  loader checks the builder hash against the current builder.
- Script: `~/bh_toolchain/mri_tools/formal_v14.sh`.
- Gate evaluator: `eval_mosaic_gates_v11.py`, unchanged.

## Reported, not gated

Per-radius sd ln T of the a = 0.9 render (1600×900, radial median removed):

| r / r_s | v3 | v4 | v5 |
|---|---|---|---|
| 1.30–1.50 | 0.077 | 0.055 | 0.035 |
| 1.50–2.00 | 0.060 | 0.065 | 0.053 |
| 2.00–3.00 | 0.080 | 0.069 | 0.063 |
| 3.00–5.00 | 0.072 | 0.082 | 0.080 |
| 5.00–8.00 | 0.080 | 0.080 | 0.079 |

The inner disk is smoother in v5. This is the expected effect of averaging
F over a texel that covers many tile cells, rather than point-sampling it.
Beyond about 3 r_s the three atlases agree within realization noise.

## Status

**V1.4: PASS** at a = 0.9.

Remaining limits:

- **Sound-speed law.** The c_s convention is a model choice (contract V1.4).
- **Box dynamics.** The source boxes are q = 1.5. Only their geometry is
  rescaled.
- **Spin-specific atlases.** Each spin needs its own atlas.
- **Unfiltered binary.** It predates V1.3. M7b′ compares it only on the
  grmhd-hybrid route, which V1.3 left byte-identical.
