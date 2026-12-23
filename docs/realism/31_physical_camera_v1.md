# Physical camera v1 (interpreter): lens and sensor in linear light

Status: **contract v1 FAILED 2026-12-22 (C1, C2; section 6).** Merged with doc 32.
Retested under the contract of doc 32: v2 passed 2026-12-23.
Contract v1 was fixed 2026-12-22 before the formal run. Look chosen
by the user (Aesthetic Director role, doc 06) from CPU prototypes: classic
single-coated lens with a 10 % diffusion (mist) filter. Opt-in; no existing
look changes.

Parent: `8408d53` (wip). Branch: `interp/physical-camera`.

## 1. Why

The cinema look `hdr-rich-bloom` moves 22 % of the light into a hand-made
halo, adds a hand-made diffraction envelope, and applies vignette and noise
to display values after the tone curve. Its noise pattern has no frame index,
so it stands still in a video. Those are not what a lens and a sensor do.

A lens traced from a real prescription scatters well under 1 % at the
approved exposure (disk p99 luminance 0.93 of white), so it shows almost no
glow. The glow the user wants is what cinematographers get from a diffusion
filter in front of the lens. The model therefore contains both, separately.

## 2. What changes

New look `--look hdr-rich-mist`: tone curve and colour pipeline of `hdr-rich`
(look ID 5), exposure default -0.15 EV as in `hdr-rich-bloom`, behind a
physical camera. All steps act on exposed scene-linear RGB at output size:

1. **Input** (`composeCameraExpose`): mean of the raw samples of one output
   pixel, times the solved exposure. Always a linear integral.
2. **Point spread function**, one convolution per channel, unit energy:
   on-axis aberration spot of a double-Gauss 50 mm lens at f/2 (traced, best
   rms focus) with a 0.36 px sensor-stack blur, convolved with
   `(1 - m) [(1 - d - s) A + d D + s S] + m M`.
   A: Fraunhofer pattern of a 7-blade straight aperture, blade edges spread
   by +-6 degrees, five wavelengths per channel. D: dust, incoherent
   Fraunhofer discs, log-normal, 60 um median. S: ABg surface scatter.
   M: diffusion filter, discs of 25 um median.
3. **Ghosts**: 55 two-reflection paths of the same lens, paraxial image
   scale and blur, Fresnel reflectance with a quarter-wave MgF2 coating at
   550 nm (cemented faces uncoated, sensor 3 %). Computed at quarter size.
   Total weight 0.23 / 0.15 / 0.59 % (r, g, b): the coating leaks blue.
4. **Barrel veil** 0.4 % of the frame mean.
5. **cos^4** falloff.
6. **Sensor**: photon noise, read noise and fixed response non-uniformity in
   electrons, clipped at full well. Photon and read noise are seeded by the
   frame's source time; the fixed pattern does not move.
7. The unchanged `composeBHLinear` then shades this frame at SSAA 1 with its
   own PSF, bloom, flare, diffraction, depth of field, vignette and noise at
   zero.

Lens and sensor run on the CPU (Accelerate, `PhysicalCameraLens.swift`,
Foundation + Accelerate only), so they can be checked without a GPU. Kernels
are cached per output size and field of view.

Options: `--lens-mist <0..0.5>` (default 0.10), `--lens-noise on|off`. The
effects the camera replaces are refused, not ignored, when given a non-zero
value. Scientific, camera-raw and eye presentation refuse the look.

No change to `ComposeParams`, `PackedParams`, any buffer layout, the traced
radiance, or any physics file. The new kernel is compiled only for this look.

## 3. Declared, not measured

Dust 0.3 %, surface scatter 0.3 %, veil 0.4 %, mist particle size, blade
spread, full well 33 000 e-, read noise 4.5 e-, response spread 0.5 %, and
full well at 4x exposure white are declared values. The clean-lens
half-bright test lands at 8.4 to 8.9 stops; Talvala et al. (2007) report
about 9 for a Canon 20D. The channel bands are Gaussians, not measured sensor
curves. Aberration is on-axis only, so real corner softness is missing. Light
from outside the frame does not reach the lens. Do not quote this as the
calibration of a named camera.

## 4. Characterization (not scored)

CPU module against an independent Python prototype (other language, other
transform, ghosts at half size, Monte Carlo kernel), noise off, 1920x1080:

| Frame | mean code diff | p99 | max |
|---|---|---|---|
| MRI hero (`look_c1`) | 0.020 | 1 | 1 |
| volume S1 | 0.004 | 0 | 1 |

Noise on flat fields (12 frames): mean within 0.02 %, sigma within 0.05 % of
the photon + read prediction, fixed pattern 0.32 % (predicted 0.318 %).
Cost: 1.1 s set-up, 0.16 s per 1080p frame; 3.0 s and 0.68 s at 4K.

## 5. Contract v1

Scored frames were not used above: volume H1 and F1 (`--compose-hdr-in`,
3840x2160 to 1920x1080) and a small MRI trace. All on the merged-build
binary of this branch; "parent" is the `8408d53` binary.

- **C1 existing looks unchanged.** PNG byte-identical to the parent for
  `hdr-rich-bloom`, `hdr-rich`, `sensor-filmic`, scientific `linear` and the
  eye presentation on H1; and for `hdr-rich-bloom` on the small trace through
  the full-GPU route and the file route. `--hdr-out` of the small trace is
  byte-identical between `hdr-rich-bloom` and `hdr-rich-mist`.
- **C2 reference.** H1 and F1, noise off, against the Python prototype:
  mean <= 0.15 code, p99 <= 1, max <= 4 (8-bit).
- **C3 routes.** Small trace, noise on: full-GPU and file route differ by at
  most 1 code.
- **C4 noise.** Same command twice: byte-identical. Two source times: noise
  differs. A sweep frame equals the same frame rendered alone, byte for byte.
- **C5 cost.** H1 at 1080p: set-up plus first frame <= 4 s; later frames of a
  sweep <= 0.5 s for the camera stage.
- **C6 refusal.** Non-zero exit for: each replaced effect at a non-zero
  value, scientific and eye presentation, `--lens-mist 0.6`, `--lens-mist`
  without the look.
- **C7 16-bit.** The 16-bit image, rounded to 8 bits, is within 1 code of the
  8-bit image.

Any run with a cancelled or retried GPU tile is rerun, at most three tries.
Thresholds do not change after a result; a miss needs a new contract version.

## 6. Result v1 (2026-12-22): FAIL

| Gate | Result |
|---|---|
| C1 | **FAIL**: 6 of 7 image pairs and both HDR checks byte-identical; `hdr-rich` on H1 differs |
| C2 | **FAIL**: H1 mean 0.291, F1 mean 0.281 code (limit 0.15); p99 1, max 1 |
| C3 | pass, max 0 code |
| C4 | pass: repeat identical, both sweep frames equal their stills, noise differs between times |
| C5 | pass: 1.25 s set-up plus frame at 1080p; later sweep frames 0.02 s at 640x360 (1080p sweep not timed on the GPU route) |
| C6 | pass, 11 of 11 refused (exit 3) |
| C7 | pass, max 1 code |

No render had a cancelled or retried tile. The volume images were rendered
twice: the first pass wrote them to a wrong path (script error: a second
`--image-out` is ignored) and was not scored.

Diagnosis, after the fact and not a pass:

- **C1.** The odd image is the *parent's*: 2243 pixels in rows 584 to 591,
  max 3 codes. Three repeats of each binary, all six, equal the new binary's
  image. The existing compose route is therefore not strictly repeatable; it
  happened once, while another render used the GPU. Cause not found. The gate
  has to compare repeats.
- **C2.** The renderer dithers its 8-bit output; the reference does not.
  The unrounded difference has mean 0.018 code and range +-0.82. The gate has
  to use `--dither 0`.
- **Weak scenes.** `--compose-hdr-in` solves the exposure on a histogram that
  ends at 1e8, below the median radiance of H1 and F1 (1.9e9), so both were
  strongly overexposed and tested little of the tone range. This is an
  existing defect of that input route only; traced renders use 1e12.

A contract v2 must fix these gates and use frames that were not scored here.
