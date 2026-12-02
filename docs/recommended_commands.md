# Recommended Commands

Curated commands for the current observer/presentation chain. All run from the
repo root. Add `--quality hq --width 1920
--height 1080` for finals; previews below render in seconds.

Source models (the word `scientific` selects a linear audit presentation; it
does not promote a surrogate into a reference model):

- `canonical-visible-disk-v1` - non-bolometric, physics-informed visible
  surrogate over an analytic thin-disk backbone. Use
  `thin-disk-visible-reference` for the clean analytic reference.
- `slim-disk-visible-v1` - **parametric slim-inspired** visible surrogate.
  Its prescribed flattened temperature profile and finite thickness are not a
  solved slim-disk energy, vertical-structure, or inflow solution.
- `volumetric-visible-disk-v1` - **analytic LTE-gray surrogate**. It performs
  finite-step transfer through a prescribed participating medium whose
  in-model photosphere can emerge near `tau ~ 1`; it is not evolved MRI,
  hydrostatic vertical structure, or slow-light source evolution. Its
  cloud/structure controls are phenomenological. Best viewed tilted with
  `--camX 19 --camZ 11`.

## Paper-grade certification status

There is currently no recommended paper-grade render command. The tracked
promotion ledger is `BLOCKED`, and `--science-certification paper-grade`
deliberately fails before building or writing outputs. Continue to use
`--presentation scientific` only as a labeled, uncertified linear audit.

Check the closed authority boundary with:

```bash
python3 scripts/validate_scientific_promotion_ledger.py --default
python3 scripts/validate_paper_grade_admission.py
```

The runtime candidate-digest route is non-rendering and always
`CANDIDATE-UNADMITTED`; a candidate digest is preparation metadata, not a
scientific claim or signature.

## Eye (인간 눈 - 차광 필터 뒤에서 적응된 맨눈)

```bash
# Canonical-surrogate eye-presentation study. The ND value is a renderer
# adaptation parameter, not viewing-safety guidance or an observational claim.
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 \
  --presentation eye --quality hq --width 1920 --height 1080

# Zoomed: resolves the turbulent fluid striations (structure scale ~ H).
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 \
  --presentation eye --quality hq --width 1920 --height 1080 --fov 25

# Mesopic experience: deep filter, Purkinje desaturation begins.
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 \
  --presentation eye --quality hq --width 1920 --height 1080 --eye-nd 9.5

# The parametric slim-inspired surrogate to the adapted eye.
./Blackhole/run_pipeline.sh --source-model slim-disk-visible-v1 \
  --presentation eye --quality hq --width 1920 --height 1080

# The analytic LTE-gray volume surrogate, tilted. Cloud coverage changes a
# phenomenological participating-medium field, not an evolved MRI atmosphere.
./Blackhole/run_pipeline.sh --source-model volumetric-visible-disk-v1 \
  --presentation eye --quality hq --width 1920 --height 1080 \
  --camX 19 --camZ 11 --disk-cloud-coverage 0.65
```

Eye knobs: `--eye-nd <density>` (log10 attenuation; auto if unset),
`--eye-adaptation <cd/m2>`, `--eye-target-luminance` (default 8000),
`--eye-white-multiple` (default 8), `--eye-photometric off` for the legacy
auto-exposed eye.

## Camera interpreter (노출, 센서 응답, 회절)

The canonical source is non-bolometric and has no promoted absolute
photometric calibration. The following aperture/shutter/ISO and ND-equivalent
settings are therefore controlled camera-response studies, not predictions of
a real observation or required filter strength.

```bash
# Preset-relative base-ISO camera-response and diffraction study.
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 \
  --presentation cinema --quality hq --width 1920 --height 1080 \
  --exposure-mode photographic \
  --camera-f-number 16 --camera-shutter 1/8000 --camera-iso 100 \
  --exposure-ev -11.3

# Preset-relative high-ISO noise-response study.
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 \
  --presentation cinema --quality hq --width 1920 --height 1080 \
  --exposure-mode photographic \
  --camera-f-number 16 --camera-shutter 1/512000 --camera-iso 6400 \
  --exposure-ev -11.3

# Motion-blur integration over the prescribed source-flow evolution.
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 \
  --presentation cinema --quality hq --width 1920 --height 1080 \
  --exposure-mode photographic \
  --camera-f-number 22 --camera-shutter 30 --camera-iso 100 \
  --exposure-ev -22 --motion-blur-samples 24

# Overexposed sun-style shot: clipped disk, strong diffraction streaks.
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 \
  --presentation cinema --quality hq --width 1920 --height 1080 \
  --exposure-mode photographic \
  --camera-f-number 8 --camera-shutter 1/1000 --camera-iso 200 \
  --exposure-ev -10.3 --camera-aperture-blades 7 --camera-diffraction 0.05

# The parametric slim-inspired surrogate on a full-frame profile.
./Blackhole/run_pipeline.sh --source-model slim-disk-visible-v1 \
  --presentation cinema --quality hq --width 1920 --height 1080 \
  --exposure-mode photographic --camera-profile full-frame \
  --camera-f-number 11 --camera-shutter 1/8000 --camera-iso 100 \
  --exposure-ev -14.5
```

Camera knobs: `--camera-f-number --camera-shutter --camera-iso` (exposure-
triangle response; absolute photon counts require an independently calibrated
source and sensor throughput), `--camera-photon-noise auto|on|off`,
`--camera-diffraction <x>` (iris spikes), `--camera-aperture-blades <n>`,
`--motion-blur-samples <n>` (+ `--camera-shutter` drives the window),
`--camera-profile {scientific|cinema-digital|full-frame}` or
`--camera-profile-json docs/camera_profiles/imx455_full_frame_astro_like.json`.

## Scientific presentation audit (source remains separately classified)

```bash
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 \
  --presentation scientific --look linear --quality hq

# Kerr a = 0.9 metric-based numerical ray/redshift path.
./Blackhole/run_pipeline.sh --source-model canonical-visible-disk-v1 \
  --presentation scientific --metric kerr --spin 0.9 --quality hq
```
