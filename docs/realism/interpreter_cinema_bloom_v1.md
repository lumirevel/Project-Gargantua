# Interpreter: cinema camera bloom V1 and the `hdr-rich-bloom` look

Status: implemented on `feat/cinema-bloom` (interpreter only). Look chosen by
the user (Aesthetic Director role, doc 06) from rendered candidates:
candidate **C1**.

## What changed

1. **Camera bloom** (`--camera-bloom <0..1>`, `--camera-bloom-radius <px>`).
   Energy-conserving wide scatter of the exposed image, a stand-in for lens /
   sensor veiling glare:

   `out = mix(img, K * img, s)`

   `K` is four octaves of the existing full-frame lens pyramid (`pyrLin`,
   capped linear source) starting at the core radius `r0` (output pixels ×
   SSAA factor), per-octave weights 1, 0.6, 0.36, 0.216, normalised. Each
   octave is read with a cubic B-spline (four bilinear taps): plain bilinear
   reads of the coarse levels left a visible staircase in the halo.
   Applied in `comp_sample_linear_psf_full` after aperture diffraction and
   before the cinematic flare. Default strength 0 (off).
2. **ABI**: `ComposeParams` gains `cameraBloomStrength` (offset 404) and
   `cameraBloomRadiusPx` (offset 408). Size 404 → 412; stride stays 416 (the
   two floats use existing tail padding); alignment 16. Offsets added to the
   startup layout check.
3. **Routes**: both full-frame linear compose routes (GPU full compose and
   the linear32 HDR intermediate) set the fields. Analysis compose forces
   strength 0. Tiled routes without the pyramid print a warning and ignore
   the flag.
4. **Look `hdr-rich-bloom`**: the hdr-rich tone curve (look ID 5) with the
   C1 camera defaults. Explicit flags still override each one.

   | Setting | C1 default |
   |---|---|
   | `--camera-bloom` | 0.22 |
   | `--camera-bloom-radius` | 32 |
   | `--camera-flare` | 0.20 |
   | `--camera-read-noise` | 0 |
   | `--camera-shot-noise` | 0 |
   | `--exposure-ev` | −0.15 |

   `hdr`, `hdr-rich` and `hdrrich` are unchanged.
5. Pipeline: `--camera-bloom` / `--camera-bloom-radius` pass through
   `run_pipeline.sh`, are listed in its help, and are part of the renderer
   product-pair config fingerprint and the camera-interpretation-off check.

## Why

The user chose the cinema `hdr-rich` presentation. Tuning the existing
controls (exposure ±0.8 EV, flare ×3, PSF ×3, diffraction) moved the frame
mean by at most 15 % and gave no visible halo: the existing camera effects
are deliberately small. A wide, smooth scatter was missing.

The disk colour stays blue-white. That is a physics statement, not a look:
the profile-7 disk spans T ≈ 1.7–3.8 × 10⁴ K, where a blackbody sits near
the blue-white end of the visible locus; colour correction is ~1 there
(`mri_profile7_color_factor_v1.md`). The bloom is achromatic (it mixes the
image with a blur of itself), so it does not change hue.

## Validation

Scene: MRI profile 7, V2 mosaic-time library, `--fcol 1.0`, Kerr a = 0.9,
3840×2160 → 1920×1080 (SSAA 2), disk time 37.

| Check | Result |
|---|---|
| `--look hdr-rich`, no bloom, vs pre-branch binary (`def352f`) | PNG and linear buffer byte-identical (checked before and after the look alias) |
| 11 bloom candidates (B1–B5, C1–C6) | `--hdr-out` linear buffer byte-identical to the no-bloom render |
| B3 halo, 6× brightness boost | staircase with bilinear reads; smooth after the cubic read |
| `--look hdr-rich-bloom` with no camera flags vs C1 (explicit flags) | PNG byte-identical |
| `--presentation-mode scientific --look linear` vs pre-branch binary | PNG byte-identical |

C1 frame statistics (8-bit, 1920×1080): mean 42.7, pixels with a channel
≥ 254: 0.08 % (A0 no bloom: 33.0 / 0.11 %).

## Risks

- The kernel is a presentation model, not a measured lens PSF. Its octave
  weights are chosen, not fitted; do not quote it as a camera calibration.
- `mix` dims sources by (1 − s) and moves that light into the halo; the
  exposure solve runs before bloom, so a strong bloom slightly lowers peak
  brightness. At s = 0.22 the frame mean rises 29 % (halo on black sky).
- Only the full-frame linear routes apply bloom. Tiled compose routes ignore
  it with a warning.
- Bloom is off (strength 0) unless `--camera-bloom` or the
  `hdr-rich-bloom` look sets it. When set, it applies wherever
  `comp_sample_linear_psf_full` runs past its early return (camera profile
  ≠ 0 and PSF σ > 0), which includes the eye presentation; the scientific
  presentation and analysis compose never apply it.
