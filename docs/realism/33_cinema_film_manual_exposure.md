# 33. Manual exposure for `cinema-film`

Status: contract v1 below passed on all ten gates (2026-12-25), on
`interp/sensor-iso`, merged into `wip/2026-07-snapshot`. Interpreter only; no physics, no packed ABI
change.

## What it does

`--look cinema-film --exposure-mode photographic` sets the exposure from camera
settings instead of the light meter of doc 32:

| Option | Range | Default |
|---|---|---|
| `--camera-f-number` | 2...22 | 2 |
| `--camera-shutter` | seconds or a fraction | 1/60 |
| `--camera-iso` | 100...25600 | 400 |
| `--camera-nd` | 0...40 stops | 0 |

    E = 683.002 * L_e * 0.65 * t / N^2 * ISO * 0.18 / 10 * 2^(EV - ND)

`L_e` is the CIE Y of the traced radiance in W m^-2 sr^-1. 0.65 is the lens
factor q of ISO 2720, which already holds pi/4. An 18 % grey lands on 0.18 at
H = 10 / ISO lux seconds (ISO 12232).

In every exposure mode of this look:

- The f-number sets the lens: glare, ghosts, aberration, diffraction.
- The ISO sets the sensor. It clips 40x above white at ISO 800, in proportion
  to ISO, so its full well stays at a fixed amount of light. A higher ISO at the
  same light brightens the picture; at the same brightness it has more noise.

The log prints the settings that match the meter, or in manual mode the
distance from it.

ISO 400 is the default in every exposure mode, chosen by eye from the 10 s
thick-disk video at ISO 400 and 800: grain is just visible in dark areas. The
sensor then clips at 20x exposure white, just above the 16x where the film
curve ends, so the clip itself does not show at ISO 400 (table below). Below
about ISO 320 the sensor clips first and highlights lose detail. Doc 32 was
validated at its original default of 120x white, which is `--camera-iso 2400`;
pass that to repeat it.

## Checks (one 1080p frame of the thick-disk video, composed from saved HDR)

- `--camera-iso 2400`: identical to doc 32 at the same fixed exposure (max
  difference 0).
- Default: identical to the chosen ISO 400 frame (max difference 0), and to an
  explicit `--camera-iso 400` in metered and manual mode.
- Twice the shutter time with one stop more ND: identical image.
- ISO x2 with one stop more ND: mean level 85.78 against 85.69, more noise.
- ISO x2 alone: the log reports +1.00 stop.
- The exposure in the log equals the formula computed apart from the renderer.
- Source units: luminance is 0.89 to 0.96 of a blackbody of the same colour,
  from 3500 K to 12 700 K, so the scene is in absolute units.
- Out-of-range values, and `--camera-nd` without this mode, are refused.

That frame needs ND 27.3 at f/2, 1/48 s, ISO 400 (28.3 at ISO 800).

## Limits

- Electrons follow from full well and clipping point; the electron count per
  lux second of a real camera was not calibrated separately.
- The sensor clip is part of the noise step: with `--lens-noise off` the ISO
  has no effect on a metered or fixed exposure.
- ND is neutral, and the shutter adds no motion blur by itself
  (`--motion-blur-samples`).
- Noise is independent per output pixel and channel; no demosaic correlation.
- The older photographic mode of the other looks multiplies q = 0.65 by pi/4
  again (0.35 stop darker) and is unchanged here.
- Not scored: sweeps, preview server, 4K, HDR10 output with this mode.

## Characterization for the contract (not scored)

Frames V2 and V3 of doc 32, composed from their HDR files with the binary of
`eb70d67`, `--dither 0`, against independent Python optics, meter, exposure
formula, sensor (numpy Poisson and normal draws) and film curve.

Noise off:

| Frame | Lens, exposure | mean code diff | p99 | max |
|---|---|---|---|---|
| V3 | f/2, metered | 0.0084 | 0 | 1 |
| V3 | f/8, metered | 0.0170 | 1 | 1 |
| V2 | f/2, metered | 0.0058 | 0 | 1 |
| V2 | f/22, metered | 0.0083 | 0 | 1 |
| V2 | f/2, 1/48 s, ISO 400, ND 27.3 | 0.0059 | 0 | 1 |

Grain, as code difference from the noise-free image in 7 to 10 brightness bins
per frame, ISO 100, 400, 3200 and 25600:

- Standard deviation, renderer over Python: 0.992 to 1.005. Two Python draws
  against each other: 0.992 to 1.005.
- Mean shift, renderer minus Python: at most 0.07 code at ISO 100 to 3200 and
  0.14 at ISO 25600, where two Python draws differ by up to 0.23.
- Standard deviation at code 40 to 80, V3: 1.1 (ISO 100), 2.4 (400), 12.0
  (3200), 46 (25600).
- Two source times 0.0476 apart, ISO 400, pixels below code 150: correlation
  0.021 to 0.024 (common rounding and the fixed response pattern).

Clip alone, against no clip: ISO 400 changes 0.11 % (V3) and 0 % (V2) of the
pixels, by at most 2 codes; ISO 100 changes 4 to 5 %, by up to 13.

Exposure against the formula: within 7e-8. `--camera-iso 2400` equals the
parent's image byte for byte, metered and fixed; so does the older photographic
mode of `sensor-filmic`.

## Contract v1 (fixed 2026-12-25, Lumi, before its run)

Binary: this branch at the commit that fixes the contract. Parent: `d2e0999`,
whose renderer sources equal `wip/2026-07-snapshot` at `ae2b00c`.

Two volume frames not rendered so far, 0.1 Eddington:

- **V4**: camera 65, 18; fov 34; roll 3; t 900; spin 0.8; 4e10 solar masses;
  2560x1440 at SSAA 2.
- **V5**: camera 40, 10; fov 44; roll 0; t 1500; spin 0.3; 1e10 solar masses;
  1920x1080 at SSAA 1.

The thin MRI trace of doc 32 (t = 61 and 62, 640x360 output) serves for routes
and sweeps only. "Manual" is `--exposure-mode photographic`, f/2, 1/48 s, ISO
400, with the ND that the metered run of the same frame prints. Noise is on
unless stated. No other render of this project runs at the same time.

- **M1 existing pictures unchanged.** Parent against this binary, three renders
  each: at least two of three agree byte for byte within each binary and the
  agreed images are identical. `hdr-rich-bloom`, `hdr-rich`, `sensor-filmic`,
  scientific `linear` and eye presentation on V5; `hdr-rich-mist` on V4;
  `sensor-filmic` in photographic mode on V5; `hdr-rich-bloom` on the MRI trace
  by both routes; `cinema-film` metered and with fixed exposure on V4, the new
  binary with `--camera-iso 2400`. HDR output of the MRI trace is identical.
- **M2 default.** `cinema-film` without `--camera-iso` equals the same command
  with `--camera-iso 400`, byte for byte: metered, fixed and manual, on V4.
- **M3 optics.** Noise off, `--dither 0`, against the Python reference: V4 at
  f/2 and f/8 metered, V5 at f/2 and f/22 metered, V5 manual. Mean <= 0.15 code,
  p99 <= 1, max <= 4 (thresholds of docs 31 and 32).
- **M4 exposure.** Four settings, one of them with `--exposure-ev`: the
  resolved exposure equals the formula within 1e-6. Twice the shutter time with
  one stop more ND: byte-identical image. The ND printed by the meter, used in
  manual mode, gives the metered exposure within 0.006 stop, on V4 and V5.
- **M5 grain.** V4 and V5, metered, `--dither 0`, at ISO 100, 400, 3200 and
  25600, against the Python sensor. Bins of the noise-free code with edges 0,
  4, 10, 20, 40, 80, 120, 160, 200, 235, 250, 256; bins with 20 000 or more
  channel values count, and each frame needs at least four. In every such bin
  the standard deviation is within 3 % and the mean within
  0.1 + 4 sd sqrt(2 / n) code. At ISO 400, two source times 0.0476 apart over
  the same HDR file: correlation at most 0.05 in each channel below code 150.
- **M6 routes.** V4 metered and V5 manual, traced directly against composed
  from their own HDR files; MRI manual by full-GPU and file route: at most
  1 code.
- **M7 repeat and sweep.** Manual: the same command twice is byte-identical;
  each frame of a two-frame MRI sweep equals its still.
- **M8 refusal.** Non-zero exit and no image for f/1.4, f/32, ISO 50, ISO
  51200, ND 41, ND -1, `--camera-nd` without manual exposure, and
  `--camera-nd` with `hdr-rich-mist`.
- **M9 16-bit and cost.** Manual: the 16-bit image rounded to 8 bits is within
  1 code of the 8-bit image. 1080p camera stage: first frame <= 4 s, second
  sweep frame <= 0.5 s.
- **M10 front ends.** `run_pipeline.sh` with the manual options: exit 0, the
  meter line is shown, the exposure equals the formula within 1e-6. The options
  the launcher builds for Auto, Fixed and Manual at its start values are
  accepted on V5 and give the image of the same options typed by hand.

A render with a cancelled or retried GPU tile is rerun, at most three tries.
Thresholds do not change after a result; a miss needs a new contract version.

Not covered even if it passes: the preview server, 4K, PQ / HDR10 output,
`--adaptive-ssaa`, sky catalogs, long sweeps, the look of the launcher on
screen, and the calibration of electrons per lux second against a real camera.
The reference checks the implementation; ISO 400 stays a look choice.

## Result v1 (2026-12-25): PASS

Binary built at `ceff31c`. 122 renders in sequence on this Mac, no retried
render and no cancelled GPU tile. Scripts were hashed before the run and
unchanged when scored.

| Gate | Result |
|---|---|
| M1 existing pictures | 11 cases, all three renders of each binary agree and parent = new; MRI HDR output identical |
| M2 default ISO | identical metered, fixed and manual |
| M3 optics | mean 0.0057 to 0.0167 code, p99 <= 1, max 1 |
| M4 exposure | formula within 5.1e-8; time x2 with ND +1 identical; printed ND within 0.0019 stop of the meter |
| M5 grain | V4 9 bins, V5 8 bins at each ISO: standard deviation within 0.75 %, mean at most 0.46 of its limit; time correlation at most 0.026 |
| M6 routes | max 0 for V4, V5 and MRI |
| M7 repeat, sweep | identical |
| M8 refusal | 8 of 8 exit 3, no image |
| M9 16-bit, cost | max 1 code; first 1080p frame 1.3 s, later sweep frames 0.22 and 0.23 s |
| M10 front ends | `run_pipeline.sh` exit 0, exposure within 3.9e-8; launcher Auto, Fixed and Manual equal the typed options |

A rehearsal with a small frame tested the scripts before the run. There the
time correlation of M5 was 0.18 to 0.26, because coarse 8-bit steps are shared
by both images at that size; the measure and its limit were left as written.
The sweep timing of M9 is scored on every later frame, not only the second.

Remaining risks: the list under "Not covered" above. The grain test covers
independent noise per pixel and channel, which is the model, not a measured
camera.
