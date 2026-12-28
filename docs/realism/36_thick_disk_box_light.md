# 36. Surface light of a radiation box on the thick disk (`--disk-box-light`)

Status: **contract v2 passed, all ten gates** (2026-12-28; D5 was a known
result, D4 used a box already seen in v1). v1 failed on D2, since fixed.
Merged into `wip/2026-07-snapshot` on 2026-12-28, opt-in, off by default. Physics only; no look,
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

Scope: the first, second (value 1) and fourth options. The two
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

## Contract v1 (fixed 2026-12-28, Lumi, before its run)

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

Settings of the scored run, chosen before it and never used until then:

- D1: the four scenes at 1280x720; "each at 0" also covers `--disk-ring-waves`
  and `--disk-detail-filter`, which this branch adds.
- D2: spin 0.3, 0.6, 0.95; 0.15, 0.05, 0.08 Eddington; time 1300, 3100, 4400;
  with the large waves and the outer strength.
- D3: heights 9, 30, 90 deg; the hero view at disk time 3300.
- D4: `s16b`, orbits 5 to 8.5, cells of 0.198 H, against the pattern at 12 and
  18 M without large waves and outer strength, which that box cannot hold.
- D5: scored already, see below.
- D7: from disk time 3300, light averaged to the final pixels as in doc 35.
- D9: ten refusals.

A frame whose lost GPU tiles were computed again counts. No limit changes after
a result; a miss needs a new contract version. Order: D2, D3, D4; the renders
start only if they pass. Every gate ran through on unscored settings first.

Hashes: `field36.py` 4cfd3ad395ff8147, `render36.py` b51b872f965a2a87, `shape_reh.py`
66fc720de1d7377c, light file f4fef491a6cd7d9e, renderer dd299d77d913266d.

Not covered even if it passes: the two assumptions, the shape of the pattern far
from 10 M, other masses, rates and viscosities for the boxes, adaptive SSAA, the
preview server, long videos, and whether the picture looks right.

The D4 rehearsal: blending overlapping patches keeps about 0.6 of the boxes'
skewness (expected -0.23, -0.08, -0.13 at 12, 22, 90 deg; drawn -0.17, -0.06,
-0.12), so the dark tails are there but weaker. The sign can only be judged from
many places and times: 32 small pictures gave the wrong sign by chance. D4 now
states its sample size. The axis ratio at 12 deg is
close to its lower limit against `s8long`.

The taller box was measured on 2026-12-28, after the D5 limit above was written
but before this contract was in force. The option was not changed. D5 is
therefore a known result (0.82 and 1.09), not a blind test, and must be
reported as such.

## Result of v1 (2026-12-28): not passed, stopped after the first three gates

| Gate | Result |
|---|---|
| D2 | **FAIL**: rms 0.0021, 0.0042, **0.0077** (limit 0.005); p99 0.0085, 0.0154, 0.0096 |
| D3 | mean of F within 0.46 % of 1; the light of the hero view was not run |
| D4 | sd 1.04, 0.98, 0.93 of the box; axis ratio 0.82, 0.94, 0.88; skewness drawn -0.17, -0.05, -0.11, box -0.30, -0.15, -0.14 |
| D1, D6 to D10 | not run |

Cause of D2: the GPU read distance and thickness from tables of 2048 nodes, too
few close to the hole. Rings then turned at a slightly wrong speed, and the
error grew with time: up to 7 patches after 12000 M inside 6 M at spin 0.95, 0.6
patches at spin 0.6. With the GPU's own tables in the port the error was 0.0012.

Fix: 32768 nodes. The port's own integration is finer too (160001 nodes, was
20001). On the same three settings, now known: rms 0.00003, 0.0004, 0.0005. At
spin 0.98, 0.07 Eddington, time 5000: rms 0.0015, p99 0.0046. The hero view
changes by at most 0.01 % in total light and 0.1 % of the pixels by over 1 %.

## Contract v2 (fixed 2026-12-28, Lumi, before its run)

No limit changes. Every gate runs on the fixed build.

- **D2** in three new settings: spin 0.4, 0.75, 0.97; 0.12, 0.06, 0.10
  Eddington; time 2200, 3700, 4900.
- **D3** at 7, 11, 18, 70 M and 10, 35, 90 deg.
- **D4** again against `s16b`. It was seen in v1; nothing was chosen from it, but
  it is no longer a blind test and no unseen box is left.
- **D7** and the hero light of D3 from disk time 3600.
- **D1, D5, D6, D8, D9, D10** as in v1.

All gates ran through on unscored settings with this build. Hashes: `field36.py`
2cf27ad3f189762b, `render36.py` 4337a8f098f1089d, renderer 10c8eb1327a55c80; the others as in v1.

## Result of v2 (2026-12-28): all ten gates pass

| Gate | Result |
|---|---|
| D1 | byte-identical in all four scenes, options off and at 0 |
| D2 | rms 0.00004, 0.0010, 0.0019; p99 0.0002, 0.0003, 0.0069; worst single point 0.12 |
| D3 | mean of F within 0.42 % of 1; hero view 0.94 % darker than the smooth layer |
| D4 | sd 1.01, 0.96, 0.94 of the box at 12, 22, 90 deg; axis ratio 0.78, 0.89, 0.90; skewness drawn -0.17, -0.05, -0.11, box -0.30, -0.15, -0.14 |
| D5 | known before: 0.82 (12 deg) and 1.09 (90 deg) of the value used |
| D6 | no failed ray, complete ledger, no non-finite value |
| D7 | second difference 0.24 of the change; above 0.1 in 0.13 % |
| D8 | 1.09 times the smooth layer (399 s against 366 s) |
| D9 | ten refusals; the file hash, the three options and both assumptions are in the metadata |
| D10 | byte-identical by four routes |

macOS threw away two tiles in two renders; they were computed again.

What remains uncertain:

- D4 and D5 are weaker than blind tests, as said above.
- Seen at 12 deg the outer strength may be about a fifth too strong.
- The dark patches are weaker than in the boxes, because patches are blended.
- One disk (4e10 solar masses, 0.1 Eddington) and local boxes not in
  equilibrium; the shape of the pattern at 80 M is that of 10 M.
- Merged with it, off by default and **not validated**: `--disk-ring-waves` (an
  assumption), `--disk-box-large-waves 2` (assumed waves, no simulation) and
  `--disk-detail-filter` (a numerical prototype).

After the run only two metadata texts of the option changed, from "prototype,
not validated" to a pointer to this contract.
