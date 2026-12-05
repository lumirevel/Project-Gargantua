# HERO-1: one scene, finished on both sides (contract v1)

Status: ACCEPTED as the working target (2026-12-05).  Branch
`exp/hero1-scene`.

## Why

The project goal (`00_project_goal.md`) is paper-grade physics with
film-grade images.  Until now work spread over many regimes (KS volume,
mri-eddy v1/v2, GRMHD, super-Eddington scattering, CUDA) and no bundle in
`15_paper_grade_end_to_end_acceptance.md` is admitted; most evidence is
`PASS-SCOPED / FAIL-PROMOTION`.  HERO-1 fixes one finish line: one exact
scene, admitted as a paper-grade bundle in its science layer and finished
as a film frame in its film layer, with nothing in the film layer able to
change the science layer.

Everything outside HERO-1 is frozen until it is done: Kerr/KS cutover,
mri-eddy volume, GRMHD, super-Eddington, CUDA, slow light, moving observers.

## Two layers

```text
layer 1  science frame   NT thin annulus, no fluctuation        -> admission (document 15)
layer 2  film frame      layer 1 + mean-preserving fluctuation  -> declared, checked against layer 1
         + interpreter   exposure, tone, glare, stars, grade    -> presentation only
```

Layer 1 is the implemented `analytic-thin-schwarzschild-static-v1` profile,
the only admission candidate in document 15 and the one with the closest
external evidence (v10: Gyoto + SIM5 at 192x128, zero topology mismatch,
max relative g error 1.25e-5, integrated spectrum 6.21e-5, no fitted
normalization).

Layer 2 is `mri-eddy-thin-disk-v1` (`mri_eddy_thin_disk_v1.md`): the same
NT `T_eff(r)` record times a log-normal flux factor
`F = exp(sigma delta - sigma^2 v / 2)`, `<F> = 1` at every radius, so the
radial flux profile and the luminosity stay NT on average.  The fluctuation
shape (spectrum, lifetime, m <= 3 attenuation, sigma) is a declared
modelling choice, not a simulation result.

Why two layers: a pure NT disk is axisymmetric and smooth by definition; on
the HERO-1 camera it renders as a featureless glow, and neither a lensed
starfield nor camera glare changes that (baseline renders, 2026-12-05).  The
fluctuation layer is what makes the frame read as a film image, and it is
the smallest physics addition that can be checked against layer 1.

## The scene

| item | value | note |
| --- | --- | --- |
| metric | Schwarzschild, a = 0 | admission candidate |
| source (layer 1) | NT thin annulus, r_in = 6 M, r_out = 2 rcp = 300 M (`--rcp 150`), outer 20 % smoothstep taper, f_col = 1, eta = 1 - sqrt(8/9), no returning radiation | the contract's source with a larger r_out; the HERO-1 case manifest binds it |
| limb law | `bolometric-linear-v1`, L(mu) = 0.5 + 0.75 mu, in **both** layers | `run_pipeline.sh` defaults mri-eddy sources to `grey-eddington-mono-v1`; the film route must pass `--thin-limb-law bolometric-linear-v1` explicitly (gate H-L1) |
| fluctuation (layer 2) | sigma = 0.8 (`--disk-turbulence`), `--disk-time` fixed per frame | declared |
| mass, mdot | 1e10 Msun (`--bh-mass 1.98847e40`, **kg**), 0.1 Eddington | chosen by the user 2026-12-05 from 1e8 / 1e10 / 1e11 Msun frames.  Visible colour comes only from T_eff (Newtonian-NT estimate with the taper): 2.7e4 K at the peak, 6.7e3 K at r = 93 M (the foreground under the camera), 3.4e3 K where the taper starts (241 M), then to 0.  So the inner disk is blue-white and the outer disk visibly cooler.  1e10 Msun is within the range of the largest measured black holes.  Geometry is mass-invariant (identical terminal ledgers at every mass) |
| observer | static, `--camX 60 --camZ 5` (r_s units): r = 120.4 M, inclination 85.2 deg | low over the disk; the lensed far side arches over the shadow |
| screen | pinhole, fov 30 deg, roll 0 (science) / roll -8 deg (film, declared camera attitude) | science 640x360; film 1920x1080 |
| background | science: off; film: lensed starfield (interpreter-side choice, see H-F4) | |

The existing frozen corpus (10 Msun, r = 100 M, i = 45 deg, fov 90) stays
the first admission case; HERO-1 adds a second case manifest with the
layer-1 values above.  The claim covers exactly these two configurations.

## Checks already run (2026-12-05, product `e48c939`, 640x360)

- Baseline renders: 0 invalid, step-limit or unresolved terminals on every
  HERO-1 frame (pure NT, + starfield, + glare, + fluctuation).
- Layer 2 at sigma = 0 against layer 1 (raw linear32 HDR, fixed exposure,
  212 088 disk pixels, identical terminal maps):
  - same limb law (`bolometric-linear-v1` on both): max relative difference
    7.7e-7, float rounding of the `ClassicLite`/`Classic` kernel pair;
  - pipeline defaults (grey-Eddington on the mri-eddy route only): p99
    relative difference 0.95.  The "film" route was silently on a different
    limb law.  Hence H-L1.

Renders are outside the repository: `/private/tmp/bh_ks/hero/`.

## Layer 1 finish line (admission)

All items are required by document 15; none may be relaxed after a result
is seen.

| id | gate | state |
| --- | --- | --- |
| H-P1 | Gyoto/SIM5 stack rebuilt from the pinned revisions (`nt_finite_observer_gyoto_sim5_contract_v1.json`); `--prepare-only` passes | PASS 2026-12-05 (`PASS-PREPARATION-NO-PROMOTION`, report sha256 `400ed506...`).  Downloads approved by the user and checked against published hashes: Gyoto `cedb8e5e` (git-archive and the four pinned source-file hashes exact), Xerces-C 3.3.0 (Apache sha256), Eigen 3.4.0 (tag commit `3147391d`), Boost 1.85.0 (archive sha256).  Toolchain kept outside `/private/tmp` in `~/bh_toolchain/` (the default `/private/tmp` paths are symlinks to it).  Gyoto built library-only as before: core library + KerrBL object; the full stdplug build still stops at `StochasticThinDisk.C` (`std::cyl_bessel_j`, Apple Clang) and FITS plug-ins (CFITSIO absent).  A promotable run still needs the content-addressed toolchain bundle required by the contract |
| H-P2 | frozen corpus case re-run on the current product within the contract caps | PASS-SCOPED 2026-12-05 on product `6f6c11a4` (exp/hero1-scene `9473f27` sources; report sha256 `ecef01f9...`, 868 s): terminal and hit-mask mismatches 0, hit radius 1.35e-3 M (cap 3e-3), g 1.25e-5 relative (cap 5e-4), mu_emit 1.25e-5 (cap 5e-4), 61 significant bins max 3.3e-4 (cap 5e-3), integrated photon / energy flux 4.8e-5 / 6.2e-5 (cap 2e-3); all four ladders and the source-current revalidation passed.  Promotion still blocked as documented by the validator (renderer spectral shader not compared = H-P4, no signed corpus digest, Gyoto not rebuilt inside the run, signed workflow not adopted).  Re-run after the trace modularization (`c21c6ca`, manifest `6306b83a`, identical `default.metallib` `e3c7e5e4`): PASS-SCOPED with every metric bit-identical (report `d14f9c48...`).  Re-runs on the H-P3 renderer fixes, no false gate: compensated product `54e6fc86` PASS-SCOPED (report `52233cc4...`): hit radius 4.6e-4 M fine / 5.8e-5 M fixture (was 1.35e-3 / 4.4e-4), g 1.2e-5, spectrum unchanged; exact-launch product `bbd4f979` PASS-SCOPED (report `73496d1d...`): hit radius 5.0e-5 M fine / 2.4e-5 M fixture, g 1.2e-6, mu 1.3e-6, 61-bin max 3.3e-4, integrated 4.8e-5 / 6.2e-5 |
| H-P3 | HERO-1 case manifest (mass, r_out, camera, screen, energy bins) bound and run with both convergence ladders | PASS-SCOPED-CASE-NO-PROMOTION 2026-12-05 on v4, unchanged manifest and frozen thresholds (report `7275f4b0...`, product bin `bbd4f979` / metallib `e39bfacd` / manifest `612fb971`, exp/hero1-schw-compensated `cc42ea1`): 256x144 hit radius 1.76e-3 M (cap 3e-3), g 4.2e-5, mu 4.8e-6, terminal and hit masks exact; 32x18 fixture radius 4.2e-4 M; spectrum 2.0e-4 per bin, 4.7e-5 / 6.2e-5 integrated photon / energy flux; every ladder, GL4/GL8, the 512x288 validity guard, the capture certificate and the source-current revalidation passed.  Promotion stays blocked for the documented corpus reasons.  Path to the pass (renderer fixes only, two physics commits): (1) `1940cef` Kahan-compensated (u, r, phi, pr) accumulation on the Schwarzschild surface ray; v4 re-run (report `10771213...`, product `54e6fc86`): FAIL on the radius gate only, 0.0116 M with 6 of 33926 hits over the cap (was 1418), all second-order (two-crossing) images adjacent to captured pixels; Gyoto at half step gives the same radii, and a 1e-7 perturbation of the Gyoto launch direction moves them by 0.011 M, so the residual was the renderer's binary32 launch, not integration (renderer radii were h-independent across 0.16..0.02).  (2) `cc42ea1` exact orbital-plane launch for a static observer aimed at the hole: launch (-d, rho)/N and plane normal cross(e_r, sx planeX + sy planeY) from screen coordinates instead of projecting near-radial unit vectors (cancellation of ~1e-7 rad in the launch angle and ~1e-6 in the plane tilt).  An operator error is recorded, not scored: one re-run omitted `--case-manifest` and ran the v1 manifest (report `d64dcaef...`, FAIL at its first rung).  History:   Case manifest predeclared (`docs/realism/hero1_case_manifest_v1.json`, `6dfe8b6`) and run through `scripts/benchmark_hero1_case_gyoto_sim5.py`, which imports the frozen benchmark unchanged, passes its frozen self-test and external smokes, then rebinds only the case globals (contract thresholds unchanged; the metadata mass gate, hard-coded to 10 Msun, is recomputed at the same 2e-7 relative tolerance).  v1: FAIL (report `8daf4205...`) on the frozen Gyoto event-null gate (2e-6) at its first rung, h = 0.04: 4 captured rays near r = 2.1 M reached 4.9e-5; no comparison metric was computed.  v2 (`hero1_case_manifest_v2.json`, `5f0188b`, amendment recorded in the file): integrator ladder 0.02/0.01/0.005 so the production step h = 0.01 is the scored medium rung, renderer maxSteps cap 400000; justified by a Gyoto-only null probe (7.8e-7 at 0.02, 2.9e-8 at 0.01). v2: FAIL (report `aaa1d9f1...`): renderer failed closed, 6 step-limit rays at h = 0.005, no metric computed.  v3 (`6ed82e7`, maxSteps cap 4e6): not run as a comparison; a renderer-only preflight showed the same rays still step-limited and 1136 of 147456 guard rays step-limited at h = 0.01 (the adaptive Schwarzschild integrator stalls below h ~0.01 in this geometry; renderer risk).  v4 (`hero1_case_manifest_v4.json`, `65c3f4e`): renderer ladder anchored at the production step (0.16/0.08/0.04, pixel runs at h = 0.04, maxSteps 12000 as in the science render), Gyoto keeps 0.02/0.01/0.005.  Result: FAIL (report `45ce7367...`, product `6f6c11a4`) on one frozen gate only, `hit_radius_max_abs_m` (0.003 M): 0.0269 M on the 256x144 rung (1418 of 33926 hits above the cap, relative <= 3.3e-4, all at grazing emission mu 0.01-0.2, r 25-300 M) and 0.0117 M on the 32x18 fixture.  Every other gate passed: terminal and hit masks exact, g max 8.6e-5 (cap 5e-4), mu max 6.1e-5 (cap 5e-4), spectrum 6.2e-5 integrated / 2.0e-4 per bin, both ladders, GL4/GL8, 512x288 validity guard, capture certificate.  Diagnosis (renderer-only, no threshold touched): Gyoto hit radii agree across its step ladder to 4e-10 M, while the renderer's move by up to 0.014 M between h rungs and get worse as h shrinks (px 113: 242.2655, 242.2615, 242.2516 vs Gyoto 242.2604); `--kerr-tol` 1e-5/3e-6/1e-6 gives byte-identical radii.  This is float32 round-off accumulating in the Schwarzschild DP45 state (r, phi) over thousands of accepted steps, amplified by dr/dphi at grazing incidence, not truncation error.  The frozen 0.003 M cap stays (never relaxed after a result); the fix is a renderer change (compensated state accumulation), after which v4 is re-run unchanged on the new product, H-P2 is re-run, and H-P4 / H-P5 (which require a passed H-P3 report) follow |
| H-P4 | renderer spectral output compared, not only collision primitives (`productionRendererSpectrumCompared = true`) | validator `scripts/validate_renderer_visible_spectrum_v1.py` (thresholds fixed before the first run, `7eb4363`; `f8b31d4` reads primitives from the benchmark collision64 because `--hdr-out` selects the lite32 film route, which writes none; ray identity = exact HDR disk mask == hit mask).  It scores the raw HDR the compose shader writes: (A) vs binary64 on the renderer's own primitives, cap 1e-4 per pixel / 1e-5 band flux; (B) vs binary64 on Gyoto g, mu, radius and SIM5 T_eff, cap 2e-3 band flux; (C) 5 nm 380-750 nm band sum vs 0.5 nm 380-780 nm, cap 2e-3.  Frozen corpus (H-P2b report, product `6f6c11a4`): PASS (report `7e1db0bb...`): 192x128 A 4.2e-6 / 8.7e-7, B 1.5e-5, C 2.4e-4 (Y channel); 0 pixels clipped by the sRGB clamp; B per-pixel luminance p99 1.1e-4, max 1.4e-2 (one pixel, unscored).  HERO-1 case (H-P3 v4 report `7275f4b0...`, product `bbd4f979`): PASS (report `158c9388...`): 32x18 A 1.0e-6 / 2.9e-7, B 4.1e-5, C 1.8e-4; 256x144 A 1.2e-6 / 2.7e-7, B 4.2e-5, C 1.8e-4; same rays (HDR disk mask == hit mask) on both |
| H-P5 | mutation controls (sign error, stale product, wrong unit, omitted event, observer-dependent source, altered comparator) rejected, extended to H-P4 | `scripts/validate_nt_mutation_controls_v1.py` (`a6cfd61`, plus a wrong-unit harness fix after that control crashed, which is not a result).  Frozen corpus pixel_fine: PASS, 17/17 rejected with the unmutated baseline passing (report `4269d92d...`): stale binary / metallib / manifest hash (product gate raises); --bh-mass in grams (metadata mass gate, spectrum, H-P4 A and B); parity mirror, g -> 1/g, non-rotating disk (direct gate); omitted event in collision or HDR (hit mask / disk mask); T_eff (1 + 0.01 mu) and g-boosted T_eff (spectrum, H-P4); SIM5 T_eff x 1.002, Gyoto g x (1 + 1e-3), CIE table shifted 2 nm (spectrum / direct / H-P4); renderer grey-Eddington limb law, f_col 1.7, 25 nm spectral step (H-P4 A 1.7e-1 / 8.0e-1 / 1.6e-2).  Not every family is caught by every lane: H-P4 B passes the mirror (the integrated flux is mirror-symmetric) and sits at its cap for SIM5 x 1.002 (B 1.998e-3): at 10 Msun the visible band is Rayleigh-Jeans, so band flux is linear in T and B resolves T errors >= 0.2 %. HERO-1 case: PASS, 17/17 rejected with the baseline passing (report `b19fefc3...`, pixel_fine of H-P3 report `7275f4b0...`, product `bbd4f979`), run through `scripts/validate_hero1_mutation_controls_v1.py`, which loads the frozen H-P5 script unchanged and rebinds only the case globals from the v4 manifest (its collision-spectrum lane reads the benchmark scene globals; without the rebind it would score the 10 Msun corpus scene).  Every rejection is on a physical gate: grams mass (metadata mass, A/B 1.0), mirror and non-rotating disk (direct gate), observer-dependent source (A 1.7e-2), SIM5 x 1.002 (B 5.3e-3), CIE shift (A 1.7e-2), grey limb law / f_col 1.7 / 25 nm step (A 0.65 / 7.1 / 1.6e-2) |
| H-P6 | post-render attestation: raw outputs re-hashed, device/function-constant identity, exhaustive terminal ledger, `unresolved = 0` | partial |
| H-P7 | energy ledger for the annulus: emitted = escaped + captured (+ returned = 0 declared) | not started |

## Layer 2 finish line (declared fluctuation)

| id | gate | state |
| --- | --- | --- |
| H-L1 | the film route resolves the same physics configuration as layer 1 (every render-metadata key except the fluctuation and trace-kernel execution keys), limb law `bolometric-linear-v1` on both | PASS 2026-12-05 (`scripts/validate_hero1_layers_v1.py`).  The render metadata now records `thinLimbLaw` (it was not recorded before).  Control: the film route with the pipeline-default limb law is rejected on `thinLimbLaw` |
| H-L2 | sigma = 0 on the film route reproduces the layer-1 raw radiance: identical terminal maps, max relative difference <= 1e-5 on disk pixels | PASS 2026-12-05 at 1e10 Msun: 7.92e-7 over all disk pixels at 640x360, terminal maps identical; the control fails it (first run, unintentionally at 1e11 Msun: 7.67e-7).  Re-run on exp/hero1-scene `057bede` (H-P3 renderer fixes): PASS, 7.64e-7, terminal maps identical, control detected (`thinLimbLaw`) |
| H-L3 | mean preservation on the HERO-1 frame: azimuthal mean of F per radius = 1 within its sampling error, and the bolometric source luminance of layer 2 equals layer 1 | PASS 2026-12-05 (`scripts/validate_hero1_mean_preservation_v1.py`, thresholds fixed in `7d97fac`; report `659e5cb8...`, 640x360, product `6f6c11a4`).  L3a: ring mean of F at the frame epoch within 4 sampling errors at all 48 log rings 6-300 M (max |z| 1.65), 64-epoch ensemble mean within 4 SE/8 (max |z| 2.26).  L3b: NT-weighted source luminance L2/L1 = 0.9873 at the frame epoch, sampling error 0.0103 per epoch (z = -1.23); ensemble mean 0.9986 (z = -1.08).  So this frame's layer 2 is 1.3 % dimmer bolometrically than layer 1, a sampling fluctuation, and the H-L4 ledger states it.  L3c: the renderer's layer-2 HDR equals the binary64 visible radiance with T -> T F^(1/4) from each pixel's collision record: p99 4.4e-5, max 1.4e-4 over 211 356 pixels.  The first run (`7d97fac`) failed L3c because the validator omitted the shader's epoch offset (t = 2 sqrt 2 diskFlowTime + ct/M); fixed in `e2781d0` after inverting the renderer's F per pixel (ln F agreement 7.7e-6).  Re-run on exp/hero1-scene `057bede`: PASS (report `98df3fc9...`), L3a 48/48 rings (max |z| 1.65, ensemble 2.26), L3b 0.9873 / ensemble 0.9986, identical to the pre-fix run |
| H-L4 | ledger: render metadata names layer 2 as a declared, non-admitted fluctuation over the admitted backbone, with sigma, disk time and the model version | PASS 2026-12-05 (`1fe81c6`, on exp/hero1-scene as `328fd58`): the mri-eddy film route writes `thinSourceLayerLedger` (`thin-source-layer-ledger-v1`): layer 2, backbone `novikov-thorne-thin-annulus` (admission candidate), `fluctuationAdmitted: false`, model `mri-eddy-thin-disk-v1` physics v1, sigma 0.8, disk time 40, the field epoch, the flux factor, limb law and the mean-preservation statement (ensemble mean, not frame by frame).  Present in the final film raw (`e73d2e3b...`) |

## Film finish line (interpreter only)

| id | gate | state |
| --- | --- | --- |
| H-F1 | raw HDR radiance of the film frame is byte-identical before and after every interpreter change (hash recorded per change) | PASS 2026-12-05 (`scripts/compose_hero1_film_v1.py`, sha256 before = after for every compose) |
| H-F2 | named observer model: the declared ideal camera (exposure, ISO, shutter, aperture, sensor response) or the eye model; no fitted gain hidden in the raw layer | recorded: `camera-rendered`, look `hdr`, camera `cinematic` / `full-frame`, ISO 100, 1/60 s, f/4, auto exposure on the p99.5 luminance of the raw HDR with -0.5 EV; the final and no-glare stages resolve the same exposure |
| H-F3 | diagnostics for the chosen look: raw radiance, tone-mapped-no-bloom, bloom/glare-only, exposure histogram | produced by the same script (raw log-luminance, tone-mapped-no-glare, glare-only, histogram, contact sheet, `film_record.json`).  The warm outer tint of the early baseline is resolved: `--bh-mass` takes kg, the frame was 1e11 Msun and its outer disk was 2-4e3 K in the raw HDR, not a look effect |
| H-F4 | look choices (tone curve, glare, starfield, white balance or grade) are declared presentation choices in the render metadata and never feed back into layers 1 or 2 | chosen by the user 2026-12-05: look `hdr`, EV -0.5 (auto exposure on the raw-HDR p99.5), light glare (flare 0.08, PSF sigma 0.8 px, diffraction 0.2), background stars only (density 2.0, strength 1.0, nebula 0).  Recorded in `film_record.json` with every compose argument; raw HDR `8d9667a4...` unchanged.  The compose's own metadata (`exposure_debug.json`) now also carries the glare (flare, PSF sigma in raw pixels, diffraction) and background values (`94b3ae0`, on exp/hero1-scene as `fdee989`); before that it carried only camera and exposure.  At this exposure a real sky would record black; the visible stars are a declared presentation layer |
| H-F5 | 1920x1080 film frame approved by the user | APPROVED by the user 2026-12-05 at uniform 4x4 SSAA: `final.png` `d3708821...` (`tone_mapped_no_glare.png` `952fd045...`) from raw `7267047a...` (7680x4320, `--ssaa 4`, traced by product exp/trace-gpu-scheduling `a33650d`, i.e. the H-P3 renderer plus the trace in-flight back-off only; a second trace was byte-identical), composed by `compose_hero1_film_v1.py` at product exp/ssaa-linear-integral `2ced9e6` with `--ssaa 4 --ssaa-integrate linear` (doc 18: ssaa samples averaged as irradiance; camera diffraction and flare glow in output pixels at any `--ssaa`), the look of the catalog-starfield approval below otherwise unchanged (resolved exposure EV -26.59); film record `/private/tmp/bh_ks/ss4/film4/film_record.json`.  Against the catalog-starfield approval: the doc 18 v1.1 optics fix alone moves the 2x2 frame by > 2 LSB on 6.85 % of pixels (shadow glare 23.4 -> 29.5); the 4x4 frame then differs from that 2x2 frame by > 2 LSB on 0.20 %; the photon ring is less dotted, not continuous.  The physics ledger (H-P, H-L rows) was measured on the 2x2 raw `e73d2e3b...`; the 4x4 raw traces the same scene at finer sub-pixel positions with the same physics source.  Previously APPROVED by the user 2026-12-05 on the catalog starfield: `final.png` `5ef35c13...` (`tone_mapped_no_glare.png` `22fa8cd6...`) from raw `e73d2e3b...`, composed by `compose_hero1_film_v1.py` at product exp/sky-catalog-hipparcos `21e8559` with `--fov 30`, `--sky-catalog` sky-star-catalog-v1 `d3e203bb...` (Hipparcos, gain 20 default, `--bg-star-strength 1.0`), the H-F4 look otherwise unchanged (resolved exposure EV -26.59); film record `/private/tmp/bh_ks/cat1/film/film_record.json`.  Why it was re-approved (compose camera defect found 2026-12-05 after the earlier approval): every HERO-1 compose so far ran without `--fov`, so the compose camera was the default 58 deg while the raw was traced at 30 deg; the compose pixel angle was 1.93x too large, which made the lensed starfield and band glow (58/30)^2 = 3.74x too bright and mis-scaled the glare angle. Fixed in `21e8559` (compose refuses a --fov that differs from the raw sidecar; the film script passes the raw's fov). Re-composing the approved look at fov 30 changes 1.96 % of pixels, 0.049 % by more than 2 LSB (max 79, star pixels). The catalog starfield (`cda54b6`, Hipparcos) is available as `--sky-catalog`; whether the film uses it, and its gain, is the user's look decision. Previously APPROVED by the user 2026-12-05 (re-approval after the sky fix): the earlier approved compose below drew the lensed sky without magnification (defect note after this table); the same raw re-composed with the fixed starfield (`0b654ed`, look unchanged) is `final.png` `c1ad076c...`.  Previously APPROVED by the user 2026-12-05: `final.png` `8a9ac0d3...` from raw `e73d2e3b...` (3840x2160, `--ssaa 2`, product exp/hero1-scene `057bede`, i.e. after the H-P3 renderer fixes), composed with the H-F4 look unchanged (resolved exposure EV -26.59, identical to the pre-fix candidate).  Against the pre-fix ssaa-2 raw (`2198f29e...`, metallib `e3c7e5e4`): disk flux ratio 1.00000000, disk-pixel relative difference median 1.1e-5 / p99 1.4e-3 (the eddy field is sampled at the slightly moved hit points), 20 of 8.29e6 terminal labels changed at disk edges; shadow 0/255 without glare.  `--ssaa 4` is not used: 1024-pixel tiles hung the GPU and 512-pixel tiles failed closed on one invalid ray (risk below) |

Sky magnification defect found after approval (fixed, `0b654ed`, interpreter): the starfield
was point-sampled, one escape direction per pixel, a star drawn at full brightness whenever its
centre fell there.  Positions were lensed (`f7205da`), magnification and image density were not.
In the gap between the disk and the shadow the measured magnification is 4e-4 (p1 7.8e-7, p99
1.7e-3), so that band looked like an unlensed starfield of full-brightness dots.  Deferred-sky
pixels now take the lens Jacobian from their neighbours' escape directions; each star image keeps
the screen PSF and carries mu times its flux, and where the footprint spans more than three sky
cells per axis the starfield's mean surface brightness (conserved by lensing) is used.  The band
becomes a uniform faint glow (9/255 in the no-glare stage under the `hdr` look, which lifts very
low radiance), the outer sky star gains its magnification 1.45.  Star cells are thinned by
sin(theta) so the star density per steradian is uniform; without it the averaged band showed a
smear where it images the sky pole.  Background-off compose byte-identical; disk pixels unchanged.

Shadow defect found on the way (fixed, `3b571e0`): compose wrote rays
that ended in a horizon capture as deferred sky, so the starfield and nebula
were painted inside the black-hole shadow.  Captures are now black (resolved
background sentinel `w = -2`).  G7: background-off routes byte-identical;
with stars the raw HDR changes on exactly the capture pixels, and without
glare the shadow is 0/255.  The film record re-checks this on every compose
(shadow max <= 1/255 in the no-glare stage).  With glare on, the shadow is
lifted to a mean of ~29/255 by veiling glare from the disk; that is a
declared presentation effect.

Sky lensing defect found on the way (fixed, `f7205da`, physics): escaped
rays kept their launch direction, so the starfield and nebula were painted
along the unlensed pinhole direction.  On the film frame the stored sky
directions spanned exactly the pinhole cone (2.45-17.08 deg) where the
Schwarzschild deflection is 7 to more than 180 deg.  Escaped Schwarzschild
rays now carry the direction at infinity (the azimuth still swept beyond
the finite escape sphere is added exactly).  Check against the analytic
deflection: p99 error 1e-3 deg (0.02 px); disk pixels and terminal maps
byte-identical.

Reading the film frame: the dark band between the bright far-side disk image
and the thin inner ring is lensed sky seen through the gap inside r_in
(raw terminal `w = -3`).  It maps a large, strongly deflected patch of sky,
so with the starfield on it is dense with small lensed stars; with the
background off it is black.  The curved boundary in
the upper left is the disk/sky terminal transition, i.e. the outer edge of
the disk (r_out = 300 M), not a defect.  At one sample per pixel the thin
inner ring (higher-order disk image) aliases into a dotted line; that is a
sampling limit of the raw HDR, to be handled by supersampling the film
render, not by the look.

Colour note: a physically correct thin disk is blue-white in the visible in
its hot inner part; warmer film colours are a declared presentation choice
(H-F4), never a temperature change.

## Order

Decided 2026-12-05: H-P6 and H-P7 (attestation, energy ledger) are deferred
until the result is shown to others; they do not change whether the result
is right.

1. H-L1, H-L2: done.
2. H-F1 ... H-F3: film frame on the interpreter side (the visible progress).
3. H-P1 (user approves downloads), H-P2.
4. H-P3, H-P4, H-P5, H-L3.
5. H-F4, H-F5, H-L4: final frame and its ledger, user approval.
6. Deferred: H-P6, H-P7.

Modularization (decided 2026-12-05): originally planned right after H-P4;
moved forward because the trace split (`refactor/metal-trace-modules`,
`c57b2d1`) preprocesses to the identical kernel source.  It enters before
H-P3 with G7 byte identity and an H-P2 re-run on the new product.  Still
open afterwards: route defaults from `run_pipeline.sh` into Swift, and an
explicit miss-record format.

## Risks

- At 1e10 Msun the outer NT annulus is probably self-gravitating (Toomre
  Q < 1) well inside r_out = 300 M; NT ignores self-gravity.  The claim is
  the NT model as declared, not a statement that such a disk is stable.
  To be quantified before the final frame is labelled.

- H-P4 may expose differences between the production spectral shader and
  the binary64 radiometry (band integration, float precision across the low
  T_eff of the outer taper); fixing them is physics work and must pass G7 on
  all other routes.
- The 2026-07 `MTLCompilerService` error 141 blocked runtime evidence then;
  today's renders ran, but the host-stability requirement of document 15
  (recorded success and failure launches) still applies.
- The 1e10 Msun case changes only T_eff; SIM5's flux at that mass and the
  Wien-tail precision must be checked explicitly, not inferred from the
  10 Msun pass.
- A starfield in the film frame is lensed by the same geodesics (since
  `f7205da` for Schwarzschild, `10079a0` for Kerr) but is not part of any
  admitted claim; it stays an interpreter-side declared layer until a
  background-source contract exists.  Kerr misses continue past the finite
  escape sphere as Schwarzschild geodesics with the Kerr impact parameter
  plus the leading frame-dragging rotation; omitted spin terms are
  O(a^2 M^2/r_e^2), ~4e-4 rad at the default r_e = 49.5 M (measured
  r_e -> 396 M change: <= 1.7e-4 rad).
- The starfield and nebula brightness are set at compose and are not
  calibrated against the disk radiance; they stay a declared look layer.
- Catalog starfield (`--sky-catalog`, sky-star-catalog-v1): the galactic
  frame is placed on the world axes (z = north galactic pole), a declared
  choice; Hipparcos is complete only to V ~ 8-9, so the faint-star
  background is missing; stars beyond 3 PSF sigma of a pixel are cut (1.1 %
  of the peak); footprints larger than one cube-map cell use the cellSum
  surface brightness (expectation, conserved under lensing), not individual
  stars.  CPU reference: 120,940 sky output pixels of the HERO raw within
  0.5 LSB; full-sky Monte Carlo flux 0.99 / 0.999 / 0.99 of analytic for the
  exact, expectation and transition paths.
- Any compose of an existing raw must use the traced camera; the guard
  only fires when the raw has a sidecar with `fov`.
- H-P3 renderer fixes cover the Schwarzschild surface ray only.  The
  Schwarzschild volume ray and the ray-bundle path keep the uncompensated
  step, and observers other than a static one aimed at the hole (ZAMO,
  boosted, worldline samples) keep the generic launch projection.  Neither
  is used by HERO-1; both remain binary32-limited near the critical curve.
- The adaptive Schwarzschild integrator stalls below h ~0.01 in this
  geometry (H-P3 v2/v3 step-limited rays), so the HERO-1 ladders are
  anchored at the production step h = 0.04.
- `--ssaa 4` at 3840x2160 x 2: 1024-pixel tiles hung the GPU; 512-pixel
  tiles failed closed on one invalid ray.  Resolved 2026-12-05: the macOS
  GPU watchdog discarded command buffers while two were in flight; the
  trace now backs off to one in flight after a discard (`a33650d`) and the
  final frame uses `--ssaa 4`.
- The ssaa downsample averaged in display space after tone mapping, and the
  diffraction core was not scaled by the ssaa factor.  The final frame uses
  `--ssaa-integrate linear` and the output-pixel optics of doc 18 v1.1; the
  default `display` integrate remains for older products.
- 4x4 still under-resolves the eddy streaks and the photon ring on a small
  tail (doc 18: half-split p99.9 0.086).
- H-L3: this frame epoch's layer 2 is 1.3 % dimmer bolometrically than
  layer 1 (z = -1.23, within sampling error); the ensemble mean preserves
  the luminance, a single frame does not.
