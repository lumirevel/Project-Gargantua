# 35. Small eddies that change with height (`--disk-cloud-detail`, version 3)

Status: contract v1 failed on 2026-12-26 (D2), contract v2 the same day (D4);
the other nine gates of v2 passed. The vertical rate was then corrected, and **contract v3 passed
all ten gates on 2026-12-26**. Merged into `wip/2026-07-snapshot` the same day, still opt-in; Lumi decides the look. Physics only; no look, exposure or tone change. No packed ABI change.

## Why

Doc 34's small eddies had the same pattern at every height. On a raised,
curved surface seen at a low angle, one pattern then shows at many heights at
once and looks like rows of beads or a comb. Doc 34 had no gate for this: its
D4 compared horizontal slices only. In the boxes the patterns do change with
height: density waves of 1/2 to 1 H are half decorrelated after 0.11 H (gas box) and
0.14 to 0.18 H (radiation box), surface flux after 0.38 H.

## What changes, with the option on only

- Each small wave has a vertical wavenumber, uniform within +- four
  times its horizontal one at birth for the density (twice until v2) and +- once
  for the heating.
- Small heating waves: standard deviation 0.15 in ln F, mean preserved.
- Relief strength follows the vertical scattering depth above the point: sd of
  ln rho 0.90, 0.71, 0.49, 0.37, 0.36 at depth 3, 10, 30, 100, 300, instead of
  one constant with a ramp in height.
- The range of the small waves follows the scale height at each radius.
- 40 small waves per layer instead of 16.
- The limit of samples per ray is 65536 instead of 16384. It only decides when a
  ray counts as failed; no ray that finished before changes.

## What supports it, and what does not

| Item | Status |
|---|---|
| Patterns change with height | measured in a gas box and a radiation box |
| Vertical rates | **tuned** to gas box `s1` and radiation box `s16`; new runs must test them |
| Relief strength by depth | measured in one radiation box, which cools and collapses after orbit 9. Not an equilibrium |
| Small heating strength 0.15 | same box (measured 0.158) |
| Depth above a point | assumes the smooth column, not the clumpy one |
| Shape of the small heating waves | **known miss**: axis ratio 3.3 to 3.7, box 1.7. About twice too long |
| Density waves of 1 to 2 H | **known miss**: they change with height 2.8 to 3.7 times too slowly in the v3 run (no gate covers them) |
| Number of waves | numerical. 16 left parallel hatching near the camera; shape statistics do not depend on it |

## Characterization (not scored)

Height over which a pattern is half decorrelated, in H:

| Wavelength | density: gas box / model | flux, heating: radiation box / model |
|---|---|---|
| 2 to 1 H | 0.14 / 0.49 to 0.72 | 0.64 / 0.60 to 0.99 |
| 1 to 1/2 H | 0.11 / 0.23 to 0.28 | 0.38 / 0.42 to 0.44 |
| 1/2 to 1/4 H | 0.06 / 0.11 to 0.13 | 0.28 / 0.18 to 0.24 |

Model at r = 8, 20, 40 M. Horizontal density shape there: power ratio 0.36 to
0.58 (box 0.42), axis 3.0 to 3.2 (box 4.1), tilt 10 to 13 degrees (box 13.4).

GPU field against the float64 port at two unscored settings: density rms 2.1e-3
and 2.3e-3, heating rms 3.3e-3 and 5.4e-3. Means and variances within 1.4 %.

Renders of `scenes/thick_disk_1080p.json`, unscored views and moments:

| Check | Result |
|---|---|
| Option off (16-wave build) | byte-identical to the merged version, image and light |
| Sub-step halved, two views at 640x360 | mean -0.01 %, rms 1.6 and 1.5 %, p99 6.8 and 6.2 % |
| Three frames 0.0476 apart, 2 x 2 pixels averaged | second difference 0.21 of the change; above 0.1 in 0.15 % |
| same, single pixels | 0.24; 0.42 %, around the shadow |
| Failed ray terminals | 0 in all eight renders |
| Mean light, hero view | -1.0 % against off, -8.5 % against the merged version |
| Cost, 1280x720 at 1 sample | 56 s off, about 150 s merged version, 188 s new: 3.4x off |

Two renders with halved sub-step first failed on one and two rays. Raising the
samples-per-ray limit fixed both, so that limit was the cause.

Look, for Lumi to judge: the near side gains fine irregular grain without beads
or hatching. Seen whole, the difference is small, and the right side of the disk
looks more streaked and less clumpy than in the merged version.

## Contract v1 (fixed 2026-12-26, Lumi, before its run)

Parent: `12e1c2e`. Relief 1.0, L = 0.25 unless stated. No radius, view or
radiation run scored below was used above. The gas box `s2` was already scored
for doc 34, so its horizontal numbers are known; nothing here was tuned to it.
Scripts, SHA-256 (first 16 digits):
`field3.py` cfdcd6f23a470300, `probe3.metal` 223b10e89a4caf83,
`vert3.py` 4a911d34f0f3083d, `render4.py` 7762e605ba5090a8,
`shape.py` dab804ac97a344ec. All ran through on unscored settings at small size.

- **D1 off is unchanged.** Image and linear light byte-identical to the parent
  without the option and with 0, in the four scenes of doc 34 D1.
- **D2 the GPU computes this model.** 20 000 random points in three settings
  (spin 0.4, 0.6, 0.97; 0.07, 0.15, 0.04 Eddington; L = 0.4, 0.25, 0.2).
  Density field rms <= 4e-3, p99 <= 1.6e-2. Heating field rms <= 1e-2, p99 <=
  4e-2; it enters ln F times 0.15.
- **D3 means and continuity.** r = 6, 14, 28, 55 M: both variances 0.9 to 1.1,
  mean density within 3 % of 1, mean heating within 2 %. Seam at 2 pi and at a
  band edge <= 1e-6; co-moving change <= 0.02 per 1/4000 orbit.
- **D4 shape and height against boxes.** r = 12, 16, 25, 50 M. Gas box
  `rel32_q1.9_s2`, orbit 10 on; new radiation box `s16b` (new seed, 16 cells
  per H, orbits 5 to 8.5). Model over box, at every radius:
  - horizontal density below 1 H, limits of doc 34: power ratio 0.5 to 2, axis
    0.55 to 1.5, tilt within 5 degrees;
  - half-decorrelation height, 1 to 1/2 H and 1/2 to 1/4 H: density 1/3 to 3,
    heating 1/2 to 2;
  - spread of small ln F in the new box: 0.10 to 0.22 (0.15 is used).

  Control: patterns constant with height must fail the second item. Waves of 1
  to 2 H and the heating axis ratio are reported, not gated (known misses).
- **D5 step size.** Two new views (camera 75, 14, fov 32, spin 0.95; camera 45,
  20, fov 42, spin 0.6), sub-step halved: mean <= 0.2 %, rms <= 2.5 %, p99 <=
  8 %.
- **D6 healthy rays.** No failed terminal, complete ledger, no non-finite value
  in every render above and below.
- **D7 motion.** Three 1080p frames 0.0476 apart: median second difference <=
  0.3 of the median change per frame; above 0.1 in at most 0.3 % of the pixels.
- **D8 cost.** 1080p at 4 samples: at most 4 times the option off. Doc 34 had 3
  and measured 2.31; this version is about a quarter slower, so the limit is
  raised here, before any scored run.
- **D9 refusals and metadata.** The five refusals of doc 34; the metadata names
  L, lifetime, k_phi scale, vertical rate, heating strength and relief rule.
- **D10 one answer.** Typed option, scene file, all options typed and pipeline
  give byte-identical output.

A miss fails the version. A changed limit needs a new contract version, written
before its run and confirmed by Lumi. Passing does not decide the look.

## Result of v1: failed (D2)

| Setting | density rms (limit 4e-3) | p99 (1.6e-2) | heating rms (1e-2) | p99 (4e-2) |
|---|---|---|---|---|
| spin 0.4, 0.07 Edd, L 0.4 | 2.7e-3 | 1.14e-2 | 7.8e-3 | 2.83e-2 |
| spin 0.6, 0.15 Edd, L 0.25 | 2.6e-3 | 0.95e-2 | 5.1e-3 | 1.72e-2 |
| spin 0.97, 0.04 Edd, L 0.2 | **6.2e-3** | **2.06e-2** | **1.33e-2** | **4.48e-2** |

D3 passed. The render run was stopped before any gate was scored, and D4 was not
run. The rehearsal had used only easier settings.

Two causes, both in how the small waves are computed, not in the model:

- **Clock.** A 32-bit time near 5000 M is off by about 2e-4 M. For the finest
  waves near the hole that is 0.1 rad. Their age is now an exact difference of
  64-bit integers.
- **Rounding ties.** The number of waves around the disk is rounded to an
  integer. In 8 of 100 000 waves the GPU and the port picked different integers.
  A wave within 1/32 of a tie now fades to zero strength at the tie, in both.

Unscored after the fix: the failed setting gives density rms 0.9e-3 and heating
rms 2.0e-3; eight harder settings (spin 0 to 0.998, 0.02 to 0.3 Eddington, L 0.1
to 1) at most 1.4e-3 and 2.7e-3, p99 at most 5.6e-3 and 1.02e-2.

## Contract v2 (fixed 2026-12-26, Lumi, before its run)

No limit changes. The code changed, so every gate runs on the new build.

- **D2** as in v1, in three new settings: spin 0.35, 0.65, 0.96; 0.06, 0.12,
  0.045 Eddington; L = 0.3, 0.2, 0.2; new points.
- **D3** as in v1, at r = 7, 18, 33, 70 M.
- **D1 and D4 to D10** as in v1. Their data are still unseen.

New hash: `field3.py` e7d216f9dfc37c82. The other scripts are unchanged.

## Result of v2: failed (D4)

D4, model over box, half-decorrelation height (limits 1/3 to 3 and 1/2 to 2):

| r | density 1 to 1/2 H | density 1/2 to 1/4 H | heating 1 to 1/2 H | heating 1/2 to 1/4 H |
|---|---|---|---|---|
| 12 | 2.58 | 2.08 | 0.91 | 0.72 |
| 16 | **3.48** | 2.66 | 1.60 | 0.90 |
| 25 | 2.77 | 2.24 | 1.02 | 0.75 |
| 50 | **3.77** | **3.02** | 1.07 | 0.79 |

The rest of D4 passed: power ratio 0.89 to 1.01 of the box, axis 0.78 to 0.89,
tilt within 2.5 degrees, spread of small ln F 0.163, and the control fails as it
must.

Cause: the density patterns really change too slowly with height, at every
radius, not only at the two that failed. With three times as many patches, seven
radii (8 to 50 M) give 2.7 to 3.3 for waves of 1 to 1/2 H, with and without a
window. The model sat on the limit. The rehearsal had read 2.2 to 2.5 because it
averaged too few patches; between groups of patches the value moves by about
0.5. Shear explains the size of the miss: a wave's vertical wavenumber is tied
to its horizontal one at birth, and shear then shortens the horizontal waves.

| Gate | Result |
|---|---|
| D1 | byte-identical in all four scenes |
| D2 | density rms at most 1.5e-3, p99 6.7e-3; heating rms 2.8e-3, p99 1.07e-2 |
| D3 | mean density within 0.5 %, mean heating within 1.35 % |
| D4 | **failed**, above |
| D5 | mean 0.009 % and -0.002 %, rms 1.26 and 0.31 %, p99 5.0 and 1.2 % |
| D6 | no failed ray, no non-finite value |
| D7 | second difference 0.19 of the change; above 0.1 in 0.15 % |
| D8 | 2.88 times the option off (1248 s against 433 s) |
| D9 | five refusals, metadata complete |
| D10 | byte-identical by four routes |

The GPU restarted during nine renders; the lost tiles were computed again.

## Correction after v2 (unscored)

The vertical rate of the density waves goes from 2 to 4 times the horizontal
wavenumber at birth. It was chosen from 2, 3 and 4 at r = 10 and 30 M against gas
box `s1` only. The heating keeps its rate, which matched.

| Check | Rate 2 | Rate 4 | Limit |
|---|---|---|---|
| Half height over box, 1 to 1/2 H, r = 10 / 30 | 2.8 / 3.6 | 1.37 / 1.51 | 3 |
| same, 1/2 to 1/4 H | 2.2 / 2.0 | 1.05 / 1.10 | 3 |
| Sub-step halved, two views, 2 x 2 pixels averaged: rms | 0.9, 0.8 % | 1.0, 1.0 % | 2.5 % |
| same, p99 | 3.3, 3.1 % | 3.7, 3.9 % | 8 % |
| Motion, 2 x 2: second difference over change; share above 0.1 | 0.21; 0.15 % | 0.21; 0.14 % | 0.3; 0.3 % |
| GPU against port, ten settings: density / heating rms, largest | 1.4e-3 / 2.7e-3 | 1.4e-3 / 2.7e-3 | 4e-3 / 1e-2 |
| Mean light, hero view, against off | -1.0 % | -3.7 % | none |

No failed ray in the seven renders. The remaining rope pattern on the near side
is gone in the hero view.

## Contract v3 (fixed 2026-12-26, Lumi, before its run)

No limit changes. Every gate runs again on the new build.

- **D1, D6, D8, D9, D10** as in v1; the metadata must name vertical rate 4.
- **D2** in three new settings: spin 0.25, 0.8, 0.975; 0.05, 0.14, 0.035
  Eddington; L = 0.25, 0.2, 0.2; new points.
- **D3** at r = 9.5, 24, 45, 85 M.
- **D4** at r = 14, 22, 35, 60 M, with 6 times the patches and finer height
  steps, so that chance no longer decides it. The boxes are again `s2` and `s16b`.
  They were seen in v2 but not used to choose the rate; no unseen gas box is left
  (a new one takes about 7 hours).
- **D5** in two new views: camera 85, 10, fov 28, spin 0.7; camera 38, 9, fov 45,
  spin 0.85.
- **D7** at disk time 2700.

All scripts ran through on unscored settings with this build: the field and shape
checks at full size, the renders at small size. Every gate passed there.

Order: D2, D3 and D4 first, about 8 minutes; the renders start only if they pass.
Hashes: `field5.py` 8e14c2530f2a7dfd, `probe3.metal` 223b10e89a4caf83,
`vert4.py` 132a64a5fe389725, `render5.py` dab68fd16847135e, `shape.py`
dab804ac97a344ec.

## Result of v3: all ten gates pass

D4, model over box, half-decorrelation height (limits 1/3 to 3 and 1/2 to 2):

| r | density 1 to 1/2 H | density 1/2 to 1/4 H | heating 1 to 1/2 H | heating 1/2 to 1/4 H |
|---|---|---|---|---|
| 14 | 1.49 | 1.13 | 1.21 | 0.78 |
| 22 | 1.37 | 1.05 | 1.00 | 0.70 |
| 35 | 1.55 | 1.15 | 1.05 | 0.72 |
| 60 | 1.61 | 1.47 | 1.04 | 0.76 |

| Gate | Result |
|---|---|
| D1 | byte-identical in all four scenes |
| D2 | density rms at most 0.92e-3, p99 3.2e-3; heating rms 1.9e-3, p99 6.0e-3 |
| D3 | mean density within 0.4 %, mean heating within 1.1 % |
| D4 | above; power ratio 0.90 to 1.09 of the box, axis 0.80 to 0.89, tilt within 2.6 degrees, spread of small ln F 0.163, control fails as it must |
| D5 | mean -0.045 and -0.032 %, rms 1.31 and 0.68 %, p99 5.4 and 2.6 % |
| D6 | no failed ray, no non-finite value |
| D7 | second difference 0.18 of the change; above 0.1 in 0.21 % |
| D8 | 2.87 times the option off (1246 s against 435 s) |
| D9 | five refusals, metadata complete |
| D10 | byte-identical by four routes |

The GPU restarted during seven renders; the lost tiles were computed again.

What remains uncertain:

- D4 used boxes already seen in v2. The rate was not chosen from them, but this
  is weaker evidence than an unseen box.
- Waves of 1 to 2 H change with height 2.8 (r = 14) to 3.7 times (r = 35) too
  slowly. Small heating waves are about twice too long.
- Relief strength comes from one radiation box that is not in equilibrium, and
  every box is a local patch, not a global disk.
- Mean light of the 1080p hero view is 4.3 % below the option off.
