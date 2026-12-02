# Render Modes

Render modes are labels for output interpretation, not permission to change the
underlying physical scene.

## Canonical Modes

| Mode | Layer | Purpose | May change |
| --- | --- | --- | --- |
| `scientific` | L0-L3/L4 diagnostic display | Inspect physical radiance and diagnostics with minimal presentation. | Diagnostic scaling and false color only when labeled. |
| `human-eye` / `eye` | L5 observer | Human visual adaptation and perception of the same physical radiance. | Eye response, adaptation, glare, display mapping. |
| `camera-raw` | L5 observer/device record | Idealized sensor record before camera rendering. | Exposure, aperture/shutter/ISO, sensor response/noise, RAW metadata. |
| `camera-rendered` / `camera` | L5 observer/device interpretation | Camera-processed output from the RAW-like signal. | Demosaic, white balance, color transform, tone curve. |
| `cinematic` / `cinema` | L6 presentation | Film-grade final presentation. | Bloom, flare, film look, grading, framing. |
| `legacy` | reproduction | Reproduce old renderer behavior. | Only the documented compatibility path. |

## Mode Invariants

- `scientific` is the audit source. It must not contain hidden cinema fixes.
- `human-eye`, `camera-raw`, `camera-rendered`, and `cinematic` consume the same
  physical radiance unless a contract explicitly says otherwise.
- `camera-raw` and `camera-rendered` must remain separable. RAW is a device
  record; rendered is a color/tone interpretation.
- `cinematic` must be last.
- `legacy` must be labeled and should not become the recommended science path
  without a new source contract.

## Presentation Is Not Certification

`--presentation scientific` selects the linear audit presentation only. It
does not certify the source, geodesics, transfer, product, or renderer.
`--science-certification paper-grade` is a separate fail-closed authority
boundary. The tracked v1 authority pointer is currently `BLOCKED`, so a
paper-grade request must stop before build/render/output creation.

The only future v1 admission is the exact signed
`analytic-thin-schwarzschild-static-v1` resolved configuration and product
pair. It is scoped to the implemented finite NT annulus, including the outer
20% smoothstep flux taper and flux-normalized `0.5 + 0.75 mu` limb law. It is
never whole-renderer, Kerr, GRMHD, MRI, returning-radiation, slow-light,
worldline, camera, or cinematic promotion.

`--print-science-admission-candidate` is a non-rendering runtime inspection
route. Its digest is labeled `CANDIDATE-UNADMITTED`; it grants no claim and
cannot replace the signed ledger/signature check.

## Required Comparison Sheet

Any change that affects output appearance should include a matrix like:

```text
source model x render mode

canonical-visible-disk-v1:
  scientific, human-eye, camera-raw, camera-rendered, cinematic

reference or legacy source:
  scientific, human-eye, camera-raw, camera-rendered, cinematic
```

If a mode does not yet exist in code, the report should say so. Do not fake a
mode by reusing another mode without labeling it.

Current implementation note:

- `camera-raw` is accepted by the CLI as a first-class presentation name. It
  routes through the identity RAW audit path and can emit both a float4
  linear32 radiance/depth sidecar with `--hdr-intermediate --hdr-out` and an
  ideal pre-demosaic RGGB float32 CFA sensor record with `--camera-raw-out`.
  The same converter also supports `--camera-raw-format bayer-rggb-u16`,
  which writes a documented reference sensor/ADC RAW sidecar with QE,
  photon/read noise, ISO gain, black/white levels, and 16-bit ADC
  quantization. These are dedicated sensor RAW buffers, not proprietary camera
  RAW containers or named-camera profiles.
- If a source model has a filmic default look, `camera-raw` and `scientific`
  must still resolve to `linear`. This prevents source-model presentation
  defaults from contaminating the audit route.
- `scientific` and the compose/display portion of `camera-raw` reject an
  explicitly cinematic/sensor look, camera model/profile, custom profile, PSF,
  display-domain noise, flare, depth of field, diffraction, or photon-noise
  model. `scientific --look structure` remains available as an explicitly
  labeled diagnostic scaling, as permitted by the scientific-mode contract.
  Incompatible options are a hard error rather than a silent override, so an
  audit cannot be mislabeled while rendering camera-processed pixels.
  Dedicated `--sensor-*` options remain valid for the separate camera-RAW
  sensor sidecar.
- `camera-rendered` is accepted by the CLI as a first-class presentation name
  and routes to rendered camera interpretation. It remains separate from
  `cinema`, which is the L6 cinematic grade.

Policy validation:

```bash
python3 scripts/validate_run_pipeline_look_policy.py
python3 scripts/validate_scientific_camera_effect_rejection.py
```
