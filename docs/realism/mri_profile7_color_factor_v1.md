# MRI Data Route (Profile 7) Colour Correction — Contract V1

Status: **contract. The gates below were approved by the user on 2026-12-15,
before the formal run, without change to the draft.**
Physics branch `feat/mri-mosaic-atlas`. Roles follow `06_ai_role_protocol.md`.

## Problem

The thin-disk compose path builds the colour temperature as
T_col = f_col · T_eff. Each emitted spectrum is a diluted blackbody,
B(g · T_col) / f_col⁴.

`Compose/helpers.metalh` raised f_col to at least 1.24 for every realism
profile ≥ 2 except 8, at two sites. The floor came in with commit
`841db28` ("Refine eye presentation defaults", 2026-04), a presentation
change, but it sits in the physical source evaluation.

On profile 7 (`mri-shearing-box-data-v1`, the MRI data route) the effect is
that `--fcol` below 1.24 is silently replaced by 1.24.

- The pipeline default for `mri-shearing-box-disk-v1` was `--fcol 1.25`. That
  value is above the floor, so it was honored.
- A request for f_col = 1 had no effect. Renders at `--fcol 1.0` and
  `--fcol 1.25` were byte-identical (checked 2026-12-15).

## Physics

**The colour correction is near 1 at these temperatures.** f_col measures how
much electron scattering in the disk atmosphere hardens the spectrum. In the
standard prescription for disks of this temperature (Done et al. 2012,
MNRAS 420, 1848; used by `optxagnf`):

| T | f_col |
|---|---|
| < 3 × 10⁴ K | 1 |
| 3 × 10⁴ – 10⁵ K | (T / 3 × 10⁴ K)^0.82 |
| > 10⁵ K | (72 keV / kT)^{1/9} |

**The profile-7 defaults sit in the f_col ≈ 1 range.** The defaults are
T0 = 18 000 K, r0 = 4.8 r_s and p = 0.72, rendered with the V2 time mosaic
at a = 0.9.

| Disk-hit T_eff | Value |
|---|---|
| median | 17 000 K |
| 99th percentile | 31 800 K |
| maximum | 38 300 K |

So f_col = 1 is the consistent choice there, and 1.25 is not.

**Effect of f_col = 1 against 1.25.**

- Raw visible intensity rises about 1.6×. Auto-exposure absorbs this.
- The chromaticity shifts slightly away from blue: the blue share is 0.518 at
  f_col = 1.25 and 0.503 at f_col = 1.
- The bolometric flux is unchanged, since ∫ B(f T)/f⁴ = σT⁴/π.

## Change

1. **Shader.** At both floor sites in `Compose/helpers.metalh`, profile 7 is
   excluded from the 1.24 floor. It uses max(`--fcol`, 1). Every other
   profile keeps its existing expression.
2. **Pipeline.** The `mri-shearing-box-disk-v1` default becomes `--fcol 1.0`.
   An explicit `--fcol` still overrides it.

Not changed:

- the Params ABI and the packed layout;
- the CPU legacy compose;
- the limb law and the other f_col sites, which already use max(f, 1);
- the mosaic contract harnesses. They pass `--fcol 1.25` explicitly, so their
  renders are unchanged (gate F2).

## Acceptance gates (fixed before the formal run)

**Harness.** `~/bh_toolchain/mri_tools/fcol/char_fcol.sh` and `eval_f3.py`.

- **OLD** is the renderer built from `81f946c`, the commit before the change.
  Its pipeline renders run with the pre-change sources temporarily restored in
  the tree.
- **NEW** is the renderer built from the change commit.

| Gate | Requirement |
|---|---|
| F1 other profiles | OLD and NEW give byte-identical PNGs at 320 × 180 for: <br>• pipeline source models `canonical-visible-disk-v1`, `physics-constrained-cinematic-disk-v1`, `grmhd-surrogate-disk-v1`, `cinematic-physical-disk-v1`, `volumetric-visible-disk-v1`, `slim-disk-visible-v1`, `mri-eddy-thin-disk-v1`, `thin-disk-visible-reference` <br>• direct renders with `--realism-profile` observational, cinematic and physical-flow at `--fcol 1.0` |
| F2 profile 7 at f_col ≥ 1.24 | With the V2 mosaic library, 960 × 540, `--disk-time 37`, the linear float buffers of OLD and NEW are byte-identical at `--fcol 1.25` and at `--fcol 1.3`. |
| F3 profile 7 at f_col < 1.24 | NEW renders at 1920 × 1080, SSAA 1, `--fcol` 1.25, 1.1 and 1.0. Per pixel and channel, the measured ln(I_f / I_1.25) is compared with an independent recolor of the debug collisions (B_λ(g f T_eff)/f⁴, analytic CIE fit, sRGB matrix). <br>(a) p99 \|Δ\| ≤ 0.01 in each channel. <br>(b) max \|Δ\| ≤ 0.02 over pixels whose channel value is ≥ 10⁻³ of that channel's median. <br>(c) Discrimination: the median measured ln(I_1.0 / I_1.25) in the green channel is ≥ 0.3. It would be 0 with the floor in place. |
| F4 default route | Through the pipeline (`mri-shearing-box-disk-v1`, 320 × 180): <br>• NEW default is byte-identical to NEW with explicit `--fcol 1.0`; <br>• OLD default is byte-identical to the stored M6 baseline; <br>• NEW default differs from OLD default. |
| F5 scope | Against `81f946c`, the change diff touches only the two shader expressions (with a comment) and the one pipeline default line (with a comment). |

## Development values (unscored, 2026-12-15)

| Gate | Value |
|---|---|
| F1 | all 11 byte-identical |
| F2 | 1.25 and 1.3 byte-identical |
| F3 (a), p99 for R, G, B | f = 1.1: 0.0013, 0.0015, 0.0005 <br>f = 1.0: 0.0023, 0.0027, 0.0010 |
| F3 (b), max for R, G, B | f = 1.1: 0.0017, 0.0021, 0.0005 <br>f = 1.0: 0.0028, 0.0034, 0.0007 |
| F3 (c) | green median 0.416 (red 0.460, blue 0.339) |
| F4 | as required |

**Note on F3 (b).** Without the brightness cut, the blue maximum reaches 3.0.
That pixel has T_obs ≈ 1 900 K, and its blue value is 10⁻⁸ of the channel
median, so the deviation is float32 noise on an invisible value. This is why
F3 (b) restricts the maximum to non-negligible pixels.

**Independence.** All gate quantities were measured during development, and
the thresholds were set after seeing them: F3 (a) and (b) at about 3–4× the
observed values. F1, F2, F4 and F5 are exact identities.

## Limits

- **A constant f_col.** About 1 % of disk hits have T_eff > 3 × 10⁴ K. There
  the Done et al. f_col would be up to 1.22, so their colour temperature is
  under-corrected.
- **No local temperature dependence.** A per-hit f_col(T) is not implemented.
  The prototype (`~/bh_toolchain/mri_tools/proto_atm/recolor.py`) showed it
  differs little from f_col = 1 at these defaults.
- **Other profiles** keep the 1.24 floor. Whether it is justified there is not
  examined here.
- **Users who raise `--teff-T0`** well above the default should set `--fcol`
  to match. The renderer does not choose it.
