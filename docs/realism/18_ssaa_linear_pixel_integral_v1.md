# SSAA linear pixel integral v1 (interpreter)

Status: contract written 2026-12-05, before any result.  Result: L1-L3 PASS (see Result v1).
Lens scale with `--ssaa` fixed in v1.1 (look change at `--ssaa 2`, awaiting approval).

## Why

A sensor pixel integrates the irradiance over its area and only then
responds (exposure, tone curve, display transfer).  The `--ssaa N`
downsample in `composeBHLinear` / `composeBHLinearTile` /
`composeBHLinearScientificLinear` applies the full display transform to each
of the N x N raw samples and averages the display values.  For a pixel that
straddles a bright and a dark feature that is the mean of the gamma-encoded
values, not the encoding of the mean irradiance: thin bright structures
(eddy streaks, the photon ring) come out too dim and too wide, and the
error grows with contrast.  Doc 16 declared it as a risk.  Doc 17 showed that
the eddy texture under-samples over most of the disk, so uniform
supersampling at a higher N is the remedy, and it is only correct if the N x N
samples are averaged as irradiance.

## Definition

- `--ssaa-integrate linear` (opt-in; default `display` keeps every existing
  product byte-identical).  Bit 24 of `ComposeParams.cameraFlags` carries it;
  no buffer layout change.
- Per output pixel: mean over its N x N raw samples of the scene-linear value
  after the camera optics (PSF / glare / diffraction taps, read per raw
  pixel exactly as now), then photon noise once per output pixel (the sensor
  pixel is the output pixel), then one `comp_shade_linear`, dither and sensor
  response as now.  The scientific kernel does the same with its own display
  transform.
- Exposure histogram, lens pyramid and the starfield footprint are not
  changed: they already work on raw-pixel linear values.
- Not defined for the human-eye local adaptation path (its surround is per
  raw pixel); the run refuses the combination.

## Acceptance (fixed before validation)

- L1 (no-op at N = 1): `--ssaa-integrate linear` with `--ssaa 1` composes
  byte-identically to `display`.
- L2 (definition): on the HERO-1 raw (3840 x 2160, `--ssaa 2`) composed with
  the scientific settings used for the catalog check (legacy ideal camera,
  look linear, no PSF / flare / diffraction / noise), output pixels whose
  2 x 2 raw block is all disk hit match the CPU value
  `255 * clip(mean4(rgb) * exposure)^(1/2.2)` (luminance clip, as
  `comp_scientific_linear_display`) within 0.5 LSB for >= 99.9 % of pixels
  and within 1 LSB for all.
- L3 (energy): on the same compose, the decoded linear mean of all
  disk-only output pixels below the clip matches the raw linear mean within
  0.5 % (display averaging fails this by construction where contrast is
  high; the measured `display` value is reported next to it).

Uniform 4 x 4 on HERO-1 is a look change: it is validated by L1 - L3 and
shown to the user for approval; its convergence is reported (split the 16
samples into two interleaved halves of 8, |h1 - h2| / (h1 + h2) on disk
pixels, p50 / p99 / p99.9), not scored.

A failure is reported as a failure; thresholds are not changed after a
result.

## Result v1 (2026-12-05, product 5db9e81, dd_ssl)

- L1: PASS.  HERO-1 raw composed at 3840 x 2160 `--ssaa 1` with the film
  look (camera-rendered, look hdr, PSF 1.2, flare 0.25, diffraction 0.5):
  `linear` and `display` PNGs are byte-identical.
- L2: PASS.  1,909,421 disk-only output pixels; 99.9997 % within 0.5 LSB of
  `255 * clip(mean4(rgb) * exposure)^(1/2.2)`, max 0.50000 LSB (exposure
  2.5455842e-9).  The legacy kernel matches the display-mean formula to the
  same precision, so the CPU transform is the kernel's.
- L3: PASS.  Decoded / raw linear mean below the clip: `linear` 1.000017,
  `display` 0.999775.
- Effect at 2 x 2 on HERO-1: 1.06 % of output pixels change, 0.095 % by more
  than 2 LSB.  The difference grows with N and with sub-pixel contrast.

## v1.1: camera optics in output pixels (2026-12-05)

The first 4 x 4 HERO-1 film (raw below) showed a weaker glare in the shadow
than the 2 x 2 film (shadow mean 19.45 vs 23.11 8-bit, 4.75 % of output pixels
> 2 LSB apart with only the optics differing).  The camera optics are
defined in sensor (output) pixels but two of them ran in raw pixels:

- Aperture diffraction: the core width `d0` and its 1.75 px floor were raw
  pixels, so the core was 1 / ds of a sensor pixel wide and its halo changed
  with `--ssaa`.  Both now scale with the ssaa factor.
- Cinematic flare glow: it read pyramid level 0 (2 raw px), one output pixel
  at `--ssaa 2` but half of one at `--ssaa 4`.  It now reads the level that
  is one output pixel (level 1 at `--ssaa 4`), and the pyramid allows 10
  levels (was 8) so a 7680 x 4320 raw reaches the same coarsest output-pixel
  octave.  Frames whose short side is below 2560 raw px still stop at 8 or
  fewer levels through the >= 5 texel rule.

The ghost level and the PSF wing radii were already ssaa-aware.  `--ssaa 1`
is unchanged by construction (ds = 1, same level count); `--ssaa 2` keeps the
glow and the pyramid and changes only through the diffraction scale.

Check (approved H-F5 film settings, linear integral):

| | shadow mean (8-bit) | 2x2 vs 4x4, > 2 LSB | > 8 LSB |
|---|---|---|---|
| before (diffraction only isolated) | 23.11 / 19.45 | 4.75 % | |
| after (diffraction only isolated) | 29.30 / 29.25 | 0.21 % | |
| after, full film | | 0.20 % | 0.082 % |

The 2 x 2 film changes against the approved H-F5 frame (`5ef35c13...`):
6.85 % of output pixels > 2 LSB, 1.79 % > 8 LSB, mostly the glare in the
shadow (shadow mean 23.4 -> 29.5); image mean luma 125.57 -> 126.16.  That is
a look change and goes to the user for approval before it replaces H-F5.

## 4 x 4 HERO-1 (2026-12-05)

- Raw: 7680 x 4320 `--ssaa 4`, 40 tiles, 6 min 20 s trace, completed with
  the trace in-flight back-off of `exp/trace-gpu-scheduling` (a33650d) after
  GPU recovery discards; a second run of the same command gave a
  byte-identical raw.
- Convergence (contract above, not scored): the 16 raw samples of each
  disk-only output pixel split into two interleaved halves of 8 (checker
  within the 4 x 4 block), raw record luminance, |h1 - h2| / (h1 + h2) over
  1,908,924 output pixels: p50 2.9e-5, p99 0.0021, p99.9 0.086.  The p99.9
  tail sits on the eddy streaks and the photon ring, which 4 x 4 still does
  not resolve fully.
- Film (v1.1 optics, linear integral): 0.20 % of output pixels differ from
  the v1.1 2 x 2 film by > 2 LSB.  The photon ring is visibly less dotted
  than at 2 x 2 but not continuous.

## Known limits

- The MRI preview-eye kernels keep display averaging.
- `--ssaa 4` at a 7680 x 4320 raw ran into a GPU hang with 1024-pixel tiles
  and one invalid ray with 512-pixel tiles before (doc 16); the trace for
  this change reports its terminal ledger.
- 2026-12-05: the HERO-1 `--ssaa 4` raw (7680 x 4320, product dd_hero2) did
  not complete: 1024 and 128-pixel tiles were discarded by the macOS GPU
  watchdog ("impacting interactivity") and then failed with a GPU hang
  error at a different tile each time (185, 246, 674); 256-pixel tiles near
  the hole took 1.7-2.1 s of GPU time each.  The same scene at 960 x 540
  `--ssaa 2` (one 2M-ray dispatch, 26 s) completed in the same session and
  reproduced its earlier raw byte-for-byte; a 3840 x 2160 fov-15 crop at the
  4 x 4 pixel scale failed the same way.  Not a single bad ray: the cost per
  ray grows at finer pixel scale near the hole, and the watchdog ends long
  command buffers while the display is busy.  Resolved by the trace
  in-flight back-off (see 4 x 4 HERO-1 above).
