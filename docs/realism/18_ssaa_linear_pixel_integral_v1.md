# SSAA linear pixel integral v1 (interpreter)

Status: contract written 2026-12-05, before any result.  Result: L1-L3 PASS (see Result v1).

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

## Known limits

- The diffraction core is still not scaled by the ssaa factor (doc 16).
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
  command buffers while the display is busy.  The uniform 4 x 4 HERO-1 frame
  therefore waits on a trace-scheduling fix (time-sliced dispatch), which is
  a separate change.
