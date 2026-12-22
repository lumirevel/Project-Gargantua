# Cinema film look v1 (interpreter): wide-latitude sensor, camera meter, film curve

Status: **contract v1 fixed 2026-12-22, before any formal run.** Look chosen by
the user (Aesthetic Director role, doc 06) from the CPU prototype
`hero1_soft`: 10 % mist, 95th percentile of the lit disk at 3x white. Opt-in;
no existing look changes. This contract also replaces the failed contract v1
of doc 31 for `hdr-rich-mist`.

Parent: `8408d53` (wip). Branch: `interp/physical-camera`.

## 1. Why

`hdr-rich-mist` (doc 31) put a real lens in front of a sensor that clips at 4x
white and a curve that expects the disk below white. Scatter is a small share
of the light, so the glow appears only when the bright part of the disk is
several stops above white. Digital cinema cameras and film are exposed that
way: highlights are far above diffuse white and roll off slowly to white.

## 2. What changes

New look `--look cinema-film` (look ID 9). Lens, mist, ghosts, veil, falloff
and noise model are those of doc 31. Different are:

1. **Sensor latitude.** Full well at 120x exposure white (doc 31: 4x). Same
   33 000 electrons, so there are 30 times fewer electrons per unit of
   exposure and shadows are visibly grainier.
2. **Camera meter.** With auto exposure the camera meters its own input
   frame: the 95th percentile of the luminance of the lit pixels goes to
   3x white times 2^EV. Lit means above 1e-4 of the 99.9th percentile of all
   non-zero pixels. The histogram solve is not used, so its range (doc 31,
   section 6, weak scenes) cannot clip the result. `--exposure` and the fixed
   modes keep their value. EV default 0.
3. **Film curve.** Log2 encoding over 16.5 stops (4.0 above white), the
   published sixth-order polynomial fit of the AgX default contrast curve, AgX
   inset and outset matrices, saturation 1.15. The result is display-encoded;
   no other look, desaturation or camera colour step follows.

The 16-bit and PQ outputs use the same curve. PQ output of this look is not
validated here.

No change to `ComposeParams`, `PackedParams`, any buffer layout, the traced
radiance, or any physics file.

## 3. Declared, not measured

Everything in doc 31 section 3, plus: full well at 120x white is a chosen
latitude (6.9 stops above white, wider than the 40x taken as typical of a
digital cinema camera in the prototype), the meter target 3x, and saturation 1.15. The curve is AgX,
a designed picture-forming curve, not the measured response of a film stock.

The mild haze inside the shadow is light scattered by the mist filter, not
emission. Use `--look linear` for the shadow depth.

## 4. Characterization (not scored)

Volume scene of 4e10 solar masses, 0.1 Eddington, spin 0.9, composed from HDR
files, noise off, `--dither 0`, against the Python film curve and meter behind
the Swift lens module:

| Frame | mean code diff | p99 | max |
|---|---|---|---|
| hero1 1920x1080 | 0.0008 | 0 | 1 |
| p5 960x540 | 0.0021 | 0 | 1 |

A first comparison gave 0.27 for p5: the reference counted deferred-sky pixels
(w = -3, whose RGB is a direction, not light). The reference was wrong.

## 5. Contract v1

Frames not used above or in doc 31: volume V1 (camera 75, 12; fov 36; roll 5;
t 700; spin 0.9; 2560x1440 at SSAA 2) and V2 (camera 45, 25; fov 40; roll 0;
t 300; spin 0.5; 1920x1080 at SSAA 1), both 4e10 solar masses at 0.1 Eddington;
MRI thin-disk trace at t = 61, 640x360 output. No other render of this project
runs at the same time.

- **D1 existing looks unchanged.** `hdr-rich-bloom`, `hdr-rich`,
  `sensor-filmic`, scientific `linear`, eye presentation on V2 from HDR, and
  `hdr-rich-bloom` on the MRI trace by both routes: three renders by the
  parent binary and three by this one. At least two of three agree byte for
  byte within each binary, and the two agreed images are identical. Any odd
  render is listed. `--hdr-out` of the MRI trace is byte-identical between the
  parent and `cinema-film`. `hdr-rich-mist` on H1 equals the doc 31 image.
- **D2 reference.** `cinema-film` and `hdr-rich-mist` on V1 and V2, noise off,
  `--dither 0`, against the independent Python optics, meter and curve: mean
  <= 0.15 code, p99 <= 1, max <= 4 (thresholds of doc 31).
- **D3 routes.** `cinema-film`, noise on: MRI by full-GPU and file route, and
  V1 traced directly against V1 composed from its own HDR file: at most
  1 code.
- **D4 noise.** Same command twice byte-identical; two source times differ in
  the dark sky; each frame of a two-frame sweep equals its still.
- **D5 cost.** 1080p output: set-up plus first frame <= 4 s; second frame of a
  1080p sweep <= 0.5 s for the camera stage.
- **D6 refusal.** Non-zero exit for each replaced effect at a non-zero value,
  scientific and eye presentation, `--lens-mist 0.6`, `--lens-mist` without a
  camera look.
- **D7 16-bit.** Rounded to 8 bits, within 1 code of the 8-bit image.
- **D8 exposure.** `--exposure-ev 1` gives twice the exposure of EV 0 within
  1e-5; `--exposure X` reports X within 1e-6.

A render with a cancelled or retried GPU tile is rerun, at most three tries.
Thresholds do not change after a result; a miss needs a new contract version.
