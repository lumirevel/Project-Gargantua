# 36. Surface light of a radiation box on the thick disk (`--disk-box-light`)

Status: **DRAFT, not in force.** Nothing here has been scored. The limits marked
(proposed) need Lumi's confirmation before any scored run. Prototype on
`physics/thick-disk-box-light`, opt-in, not merged. Physics only; no look,
exposure or tone change. No packed ABI change.

## Why

The surface pattern of docs 34 and 35 is a sum of waves. Its relief strength is
an assumption, and near the camera it looks brushed: contrast 0.78 and streaks
7 times longer than wide. The light that really leaves our radiation-pressure
boxes along a slanted ray is far smoother, 0.05 to 0.06 at 12 degrees.

## What the option does

The light leaving the box (16 surfaces, 5 heights of view, 8 directions; ray
integral through the box's own density and radiation energy) is laid over the
smooth volume layer as rigid patches 3 H wide that turn with their ring and live
0.7 orbit. It replaces the wave patterns and is applied once per slab crossing.

| Option | Adds | Support |
|---|---|---|
| `--disk-box-light FILE` | pattern below 6.4 H | measured, box at 10 M, 16 cells per H |
| `--disk-box-large-waves 1` | waves of 6.4 to 25 H, sd 0.045 (12 deg) to 0.068 (above) | strength measured in a wider, coarser box still growing at orbit 9; shape borrowed |
| `--disk-box-large-waves 2` | also 22 to 90 H | **assumption** |
| `--disk-box-outer-strength 1` | 1.14 (above) to 1.91 times (6 deg) stronger at 80 M | one box at 80 M with hydrogen opacity; about 10 % statistical error; shape is still that of 10 M |
| `--disk-ring-waves A` | rings of temperature +-A, 0.5 dex wide | **assumption** from quasar light curves (arXiv 2210.07452); our one-dimensional disk with the measured turbulence makes about 0.1 %, not 10 % |

Proposed scope: the first, second (value 1) and fourth options. The two
assumptions stay outside the contract and off.

## Known limits

- One mass, accretion rate and viscosity; the boxes cool slowly, so they are not
  in equilibrium.
- At 80 M the light is steadily 19 % brighter at the joined edge of the box,
  probably a numerical fault. Strength is read from the middle half only.
- At 80 M the surface comes close to the lid (4 % of the columns reach it). A
  box with a 25 % higher lid and another seed (0.2 % reach it) gives 1.42
  instead of 1.74 at 12 deg and 1.24 instead of 1.14 from above; its joined
  edge is only 4 to 7 % brighter. The option keeps the values of the first box.
- Patches carry the brightness, not raised relief: no self-shadowing.
- No emission or absorption lines; brightness temperature at 560 nm.

## Characterization so far (not scored)

| Check | Result |
|---|---|
| All new options off or 0 | light byte-identical to the build before each step |
| Outer strength, rendered against set | 1.38, 1.53, 1.69, 1.82, 1.79 at about 25, 38, 53, 68, 85 M; set 1.32-1.38, 1.43-1.51, 1.56-1.68, 1.67-1.82, 1.74-1.91 |
| Outer strength, total light | -0.02 % |
| Large waves, near-side sd | 0.066, target 0.068 |
| Three frames 0.5 M apart, 960x540, 1 sample | second difference 0.40 of the change; 0.73 at 1 M: real motion, no popping |
| Rehearsal of D3, float64 port, 8, 20, 40, 70 M at 8, 12, 90 deg | mean of F within 0.25 % of 1, with and without the outer strength |
| Taller 80 M box against 10 M, 6/12/22/42/90 deg | 1.54, 1.42, 1.36, 1.33, 1.24 (about 10 to 15 % statistical error); ratio to the value used 0.81, 0.82, 0.90, 1.00, 1.09 |
| Rehearsal of D4 at equal cell size, `s8long`, 12/22/90 deg | sd 1.07, 1.00, 0.99 of the box; axis ratio 0.63, 0.78, 0.77 of the box |
| The same against `s16`, 12/22/90 deg | axis ratio 0.82, 0.87, 1.04 of the box |
| Skewness, 12/22/90 deg | drawn -0.17, -0.06, -0.12 over 300 000 places and times (+0.04 at 90 deg from 32 small pictures); `s8long` -0.14, -0.10, -0.29; `s16` -0.17, -0.12, -0.19; single snapshots scatter by about 0.2 |
| Rehearsal of D2, spin 0.7, rate 0.05, time 900, 20 000 points | rms of ln F 0.0013, p99 0.0033; with the GPU's own tables 0.0002 and 0.0001. Pattern only: the debug build is older than the outer strength |
| Rehearsal of D7, 1080p at 4 samples, 0.25 M apart, one triple | second difference 0.24 of the change; above 0.1 in 0.15 % of the pixels |
| Rehearsal of D8 | 397 to 409 s against 376 s for the smooth layer: 1.06 to 1.09 times |
| Total light of the hero view against the smooth layer | 0.998 |
| Cost, 1080p at 4 samples | 400 to 440 s |

## Contract v1 (proposed)

- **D1 off is unchanged.** Image and linear light byte-identical to the parent
  without the options and with each at 0, in the four scenes of doc 34 D1.
- **D2 the GPU computes this model.** Float64 port at 20 000 points in three
  unseen settings (spin, rate, time): rms of ln F <= 5e-3, p99 <= 2e-2.
- **D3 mean light.** Mean of F over a ring within 2 % of 1 at 6, 14, 28 and
  55 M; total light of the hero view within 2 % of the smooth layer.
- **D4 strength and shape against an unseen box** (`s16b`, never used for this
  option): sd of ln F at 12, 22 and 90 degrees within a factor 0.75 to 1.33;
  axis ratio within 0.6 to 1.6; skewness of the same sign, the drawn side taken
  from at least 300 000 places and times.
- **D5 outer strength against an unseen box** at 80 M (the taller one, another
  seed): ratio to the 10 M box within 25 % of the value used, at 12 and 90 deg.
- **D6 healthy rays.** No failed terminal, complete ledger, no non-finite value.
- **D7 motion.** 1080p at 4 samples, frames 0.25 M apart: median second
  difference <= 0.3 of the median change; above 0.1 in at most 0.3 % of pixels.
- **D8 cost.** 1080p at 4 samples: at most 1.5 times the smooth layer.
- **D9 refusals and metadata.** Wrong file, wrong value, missing parent option
  and mixing with the wave patterns are refused; the metadata names the file
  hash, every option, and marks assumptions as such.
- **D10 one answer.** Typed options, scene file and pipeline byte-identical.

D2, D3, D4, D7 and D8 have been rehearsed on unscored settings, since doc 35
failed first on limits that had never been rehearsed; all were inside the
proposed limits. D2 with the outer strength on still needs a new debug build. D5 must be scored on the
taller box only if its number has not been used to change the option.

The D4 rehearsal: blending overlapping patches keeps about 0.6 of the boxes'
skewness (expected -0.23, -0.08, -0.13 at 12, 22, 90 deg; drawn -0.17, -0.06,
-0.12), so the dark tails are there but weaker. The sign can only be judged from
many places and times: 32 small pictures gave the wrong sign by chance. D4 now
states its sample size. The axis ratio at 12 deg is
close to its lower limit against `s8long`.

The taller box was measured on 2026-12-28, after the D5 limit above was written
but before this contract is in force. The option was not changed. D5 is
therefore a known result (0.82 and 1.09), not a blind test, and must be
reported as such.
