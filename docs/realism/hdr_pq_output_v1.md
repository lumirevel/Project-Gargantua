# HDR PQ Output V1

Status: validated (formal run 2026-12-18, section 6: all gates pass).
Gates (section 5) fixed on 2026-12-18 before the formal
run. Look approved by the user on 2026-12-18 from the 5 s W13 hero HDR10
clip (reference white 203 cd/m^2, peak 1000 cd/m^2, knee 0.5, scene-linear
shoulder).

Scope: interpreter only (display encoding). No change to transport,
radiance, exposure solve, tone curve, look, bloom/flare/PSF, or the 8-bit
SDR image.

## 1. Problem

The renderer's only display encoding is SDR: exposed scene luminance goes
through the look's tone curve into [0, 1] and gamma 2.2. Highlights above
the curve's shoulder are compressed toward SDR white, so on an HDR display
the disk's brightest regions (inner disk, Doppler-boosted side) show less
contrast than the scene has.

## 2. Model

`--hdr-output pq` (with `--image-bit-depth 16` or `--video-out`) encodes
the 16-bit output as HDR10: Rec.2020 primaries, SMPTE ST 2084 (PQ), RGB
code values in [0, 1].

Per output pixel, in `composeBHLinear`:

1. The SDR pixel is computed exactly as before, including SSAA averaging
   and the display-side camera step (vignette, sensor noise). Call it `c`
   (gamma-2.2 encoded) and `L_sdr = c^2.2` (display-linear, SDR white = 1).
2. For each subsample the scene luminance `x` (exposed, after the camera
   scene response) gives a gain `G(x) >= 1`; the pixel gain is the
   display-linear-weighted mean over its subsamples, per channel.
3. `L_hdr = L_sdr * G`, in units of the reference white.
4. `nits = L_hdr * ref_white`, converted Rec.709 -> Rec.2020 (linear) and
   PQ-encoded.

Gain: let `T(x)` be the look's tone curve (`comp_tonemap_luma`), `y_k` the
knee (fraction of SDR white), `x_k` the scene luminance with `T(x_k) = y_k`
(bisection), `beta_k` the log-log slope of `T` at `x_k`, and
`P = peak / ref_white`.

- `x <= x_k`: `G = 1` (HDR picture = SDR picture at ref_white).
- `x > x_k`, `u = ln(x / x_k)`:
  `ln y_lin = ln y_k + u - (1 - beta_k) tau (1 - exp(-u / tau))`, `tau = 0.5`
  (log-log slope eases from `beta_k` to 1: scene-linear contrast),
  `y = y_lin / (1 + (y_lin / P)^4)^(1/4)` (soft clip to the peak),
  `G = max(y / T(x), 1)`.

Chromaticity is the SDR pixel's (look, highlight desaturation, camera colour
pipeline unchanged); only luminance is extended.

Parameters: `--hdr-ref-white` (203, BT.2408 diffuse white), `--hdr-peak`
(1000), `--hdr-knee` (0.5).

## 3. Outputs

- PNG: 16-bit RGB with a `cICP` chunk (9, 16, 0, 1).
- Video (`--video-out`): libx265 Main 10 4:2:0, BT.2020 non-constant matrix,
  limited range, tags bt2020 / smpte2084, HDR10 SEI with mastering display
  (Rec.2020 primaries, D65, max = peak, min 0.0001 cd/m^2) and MaxCLL =
  peak, MaxFALL = 0.4 peak.
- The 8-bit image buffer stays the SDR picture.

## 4. Characterization (2026-12-18, before the gates)

W13 hero (`scenes/w13_hero_1080p.json`, 3840 x 2160, `--downsample 1`),
SDR 16-bit vs HDR 16-bit, luminance in cd/m^2 (SDR white = 203):

- Pixels with SDR luminance in (0.005, 0.4) white: HDR/SDR ratio p1 0.99984,
  median 1.00000, p99 1.00015 (16-bit quantization: SDR code step at 0.005
  white is 3.7e-4 relative, PQ step near 1 cd/m^2 about 2e-4).
- Pixels above 0.5 white: ratio p0.1 0.9999, median 1.16, max 3.8.
- HDR max 672 cd/m^2, p99.9 526; SDR max about 176. 3.5 % of pixels exceed
  203 cd/m^2.
- Chromaticity (CIE xy) difference for pixels above 0.1 white: median 1e-5,
  p99 2e-5.

Two defects found and fixed during characterization: the first shoulder
copied the SDR curve's compression (HDR max 214 cd/m^2), and the vignette
was applied in display-linear instead of encoded terms (+14 % at the
corners). The final design multiplies the finished SDR pixel by the gain.

## 5. Gates (fixed before the formal run)

Automated by `validation/hdr/run_hdr_gates.py` (gate `hdr-pq-v1`): W13 hero,
`--downsample 1`, three renders of the same frame: 8-bit, `--image-bit-depth
16`, `--image-bit-depth 16 --hdr-output pq`.

- H0a: the 16-bit SDR image rounded to 8 bits (`floor(v / 257 + 0.5)`)
  equals the 8-bit image exactly.
- H0b (needs `BH_REF_BIN`, else SKIP): the 8-bit image equals the reference
  renderer's byte for byte.
- H1: the HDR PNG is 16-bit RGB with `cICP` = (9, 16, 0, 1).
- H2: pixels with SDR luminance in (0.005, 0.4) white: HDR/SDR luminance
  ratio p1 >= 0.999 and p99 <= 1.001.
- H3: pixels with SDR luminance > 0.5 white: HDR/SDR ratio p0.1 >= 0.999.
- H4: HDR max luminance <= peak (1000 cd/m^2) and >= 1.5 x the SDR max.
- H5: pixels with SDR luminance > 0.1 white: CIE xy difference p99 <= 0.001.

Formal run, in addition:

- H6: flags off, the 4K SSAA 2 W13 hero sweep frames are byte-identical to
  wip `94cf486`.
- H7: a `--video-out --hdr-output pq` sweep: ffprobe reports yuv420p10le,
  bt2020nc / smpte2084 / bt2020, mastering-display and content-light-level
  side data, and every frame.
- Gates compose-param-ownership, hero-golden-quick, exposure-invariance
  PASS.

A failure is reported as a failure; thresholds are not changed after a
result.

## 6. Formal run result (2026-12-18): all gates pass

Renderer: `interp/hdr-pq` at `844e400` (+ contract `eca46cd`); reference
for H0b and H6: wip `94cf486`.

| Gate | Result | Measured |
|---|---|---|
| H0a | PASS | 16-bit SDR rounded to 8 bits: max abs difference 0 |
| H0b | PASS | 8-bit image byte-identical to the reference |
| H1 | PASS | 16-bit RGB, cICP (9, 16, 0, 1) |
| H2 | PASS | 1 852 080 px: p1 0.99984, median 1.00000, p99 1.00015 |
| H3 | PASS | 840 222 px: p0.1 0.99994, median 1.16 |
| H4 | PASS | HDR max 672 cd/m^2 (<= 1000), SDR max 176 (3.8x); 3.5 % of pixels above 203 |
| H5 | PASS | xy difference median 9e-6, p99 2.2e-5 |
| H6 | PASS | 4K SSAA 2 sweep frames f000, f001 byte-identical to wip |
| H7 | PASS | 12 frames, yuv420p10le, bt2020nc / smpte2084 / bt2020, mastering display (max 1000 cd/m^2) and content light level (MaxCLL 1000) side data |

Also PASS: compose-param-ownership (+ self-test), scene-files-expand,
pipeline-argv, mri-time-v2/v1-formal, mri-fcol-v1-formal,
hero-golden-quick, sky-absolute-v1, exposure-invariance.

Remaining risks: the SDR encoding stays gamma 2.2 tagged BT.709; the HDR
grade depends on the display's PQ tracking above its own peak (displays
below 1000 cd/m^2 tone-map the top of the range).

Correction (2026-12-18, after the merge): an earlier version of this
paragraph said bloom is carried at SDR scale. It is not. Bloom, PSF wing,
diffraction and cinematic flare are added to the scene-linear sample in
`comp_sample_linear_psf_full` before `comp_hdr_scene_luma`, so the HDR gain
sees them like any other light: a glow pixel above the knee is extended, a
glow pixel below it equals SDR, and glow keeps its scene-linear ratio to
its source. The cinematic flare bright pass (threshold 0.9, cap 1.2-2.0
exposed) is SDR-tuned, but on the W13 hero the brightest exposed
luminance is about 1, so it does not limit the HDR range there.
