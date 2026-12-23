# Cinema film look v1 (interpreter): wide-latitude sensor, camera meter, film curve

Status: **contract v2 PASSED 2026-12-23 (section 8)** after contract v1 failed
2026-12-22 (D3; section 6). Merged into `wip/2026-07-snapshot` 2026-12-23. Look chosen by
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

## 6. Result v1 (2026-12-22, binary of `50d4f75`): FAIL

72 renders, none with a cancelled or retried tile.

| Gate | Result |
|---|---|
| D1 | pass: 7 of 7 images identical, 3 of 3 renders each, no odd one; HDR identical; mist image equals doc 31 |
| D2 | pass: mean 0.0084 / 0.0065 (film V1 / V2), 0.0050 / 0.0063 (mist); p99 0, max 1 |
| D3 | **FAIL**: MRI routes max 0; V1 traced against V1 from HDR max 65, 3 % of pixels |
| D4 | pass: repeat identical, both sweep frames equal their stills, noise differs between times |
| D5 | pass: 1.27 s first frame, 0.20 to 0.22 s for later 1080p sweep frames |
| D6 | pass, 12 of 12 refused (exit 3); see below |
| D7 | pass, max 1 |
| D8 | pass: EV ratio exact, fixed exposure within 1.2e-8 |

**D3 cause.** The meter read the frame after the route's own exposure solve.
Both routes solve slightly different values, the meter's 0.05 % bins then fall
elsewhere, and the final exposures differed by 6e-5. In the dark sky that
changes single electron counts; the count sampler then uses another number of
random draws and the rest of the row gets other noise. The picture without
noise was right (D2). Fixed in `3713579`: with auto exposure the camera reads
plain radiance and exposes it itself. On two small unscored frames the old
binary gave max 39 and 41 between the routes, the new one 0; against the
prototype the new one has mean 0.0013 and 0.0048, max 1.

The first version of the fix was wrong: the input kernel limits values to 1e6,
which cut plain radiance and gave every scene the same exposure, while both
routes agreed. D3 alone would have passed it; D2 would not. The limit now
applies after exposure.

**D6 note.** `--camera-photon-noise` was refused by an older check (it needs
photographic exposure) before the look's own check ran.

## 7. Contract v2 (fixed 2026-12-23, Lumi, before its run)

All gates and thresholds of section 5 unchanged, all renders repeated with the
binary of the branch after `wip/2026-07-snapshot` (doc 30) was merged into it
(`d2e0999`), the state that would land. The parent binary of D1 stays
`8408d53`. Changes:

- New volume frame V3, not rendered so far: camera 55, 8; fov 38; roll -4;
  t 1100; spin 0.7; 4e10 solar masses, 0.1 Eddington; 2560x1440 at SSAA 2. It
  replaces V1 in D2 and D3. V2 stays, traced again.
- D3 also compares V2 traced with V2 from HDR.
- D6 photon noise is requested together with photographic exposure.

## 8. Result v2 (2026-12-23, binary of `d2e0999`): PASS

73 renders on an otherwise idle GPU, 03:30 to 03:38, none with a cancelled or
retried tile, no rerun. V3 was first rendered in this run.

| Gate | Result |
|---|---|
| D1 | pass: 7 of 7 images identical to the parent, 3 of 3 renders each; HDR identical; mist image equals doc 31 |
| D2 | pass: mean 0.0084 / 0.0058 (film V3 / V2), 0.0052 / 0.0063 (mist); p99 0, max 1 |
| D3 | pass: MRI routes max 0; V3 and V2 traced against composed from HDR max 0 |
| D4 | pass: repeat identical, both sweep frames equal their stills, 99 % of dark pixels differ between times |
| D5 | pass: 1.25 s first frame, 0.20 s for later 1080p sweep frames |
| D6 | pass: 12 of 12 refused; photon noise now by the look's own check |
| D7 | pass, max 1 |
| D8 | pass: EV ratio exact, fixed exposure within 1.2e-8 |

`hdr-rich-mist` passes the same gates D1 (doc 31 image) and D2, which replace
the failed contract of doc 31. Its routes (D3), noise repeat and sweep (D4)
were scored on `cinema-film` only; both looks share that code, but the mist
look keeps the route's own exposure solve.

Scripts and records: ~/bh_toolchain/val32 (`formal2.py`, `score2.py`,
`ref32v2.py`, `formal2.jsonl`, `score2.txt`, `d2v2_*.txt`).

Remaining risks:

- The reference checks the implementation, not the realism: lens recipe, mist
  strength, meter target and film curve are look choices.
- The meter works per frame. In a video whose lit area changes, exposure
  follows it; use `--exposure` for a fixed value. Only a two-to-three-frame
  sweep at a static camera was scored.
- PQ / HDR10 output, `--adaptive-ssaa` and sky catalogs were not scored with
  this look.
- Output is 1920x1080 at most here; 4K cost was not measured.
