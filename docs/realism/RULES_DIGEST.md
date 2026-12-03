# Realism rules digest (working summary)

Condensed from `docs/realism/00`–`12` and `AGENTS.md` on 2026-12-04 so a
session can follow the rules without reading ~65 kB of docs. **The original
documents are authoritative**; open the relevant one before touching its area.
Never read `13_phase0_to_phase6_execution_state.md` whole — grep it.

## Core split (00, 01, AGENTS)

- Two layers that must stay separate:
  - **Physics:** metric, geodesics, BH model, disk model, emissivity,
    absorptivity, optical depth, transfer, redshift/Doppler, raw radiance.
  - **Interpreter:** eye/camera, exposure, ISO/shutter/aperture, sensor,
    tone mapping, bloom, glare, lens flare, DOF, display mapping.
- Physics work may not fix realism with tone mapping, bloom, flare, exposure
  or grading (01, 07 "Forbidden physics shortcuts").
- Interpreter work may not change density, emissivity, opacity, geodesics,
  hit logic, redshift, optical depth or transfer (01, 02).
- Don't mix the two in one change or commit (01, AGENTS).
- Beauty images alone are never proof (00, 04 "Acceptance rule").

## Every change reports (01, AGENTS)

What changed, why, how it was validated, what risks remain. Small commits and
small diffs. Don't add runtime options without need. Don't remove working
presets without reason.

## Model levels (07)

| Level | Scope |
|---|---|
| L0 | Vacuum geodesics |
| L1 | Thin-disk reference |
| L2 | Relativistic transfer |
| L3 | GRMHD snapshot postprocess |
| L4 | Polarized GRRT |
| L5 | Observer interpreter (eye, camera RAW, camera rendered) |
| L6 | Cinematic (bloom, lens flare, film look, grading) |

L6 must never overwrite L0–L5.

## Render modes (09)

- `scientific` is the audit source. It must reject camera/PSF/flare/DOF/
  diffraction/noise options with a hard error, not a silent override.
- `camera-raw` is a device record.
- `camera-rendered` is L5: demosaic, white balance, colour transform, tone
  curve.
- `cinema` is L6 and comes last.
- `legacy` must be labelled as reproduction.
- Policy validators:
  - `scripts/validate_run_pipeline_look_policy.py`
  - `scripts/validate_scientific_camera_effect_rejection.py`

## Observer pipeline (08)

- The observer consumes physical radiance and never rewrites it.
- Same radiance must route through scientific → eye → RAW → rendered →
  cinematic.
- Cinematic output must be producible without the effects, with physics
  diagnostics inspectable.
- Observer/glare/bloom changes require:
  - a tone-mapped-no-bloom output;
  - a bloom-only or glare-only output;
  - exposure debug JSON;
  - ideally a non-black-hole HDR stress scene (`--compose-hdr-in`).
- Strict RAW/photon claims have their own unit and calibration rules; see 08
  before touching sensor code.

## Validation (04, 05, 10)

- Validate physics and interpreter outputs separately.
- Use a small scene matrix, not one beauty render: bright-disk exposure
  stress, glare stress, black-background high contrast.
- Name debug outputs `physics_*` or `interpreter_*`.
- Keep debug outputs opt-in. Don't pollute final paths or change buffer
  layouts without review.
- Project regression suite:
  `python3 Blackhole/scripts/baseline_verify.py --json-out tests/baseline/reports/verify_report.json`
  (`tests/baseline/manifest.json`; `extended_manifest.json` for broad
  changes).

## Physics specifics (07) — only when touching physics

- Kerr near-horizon capture uses the `r_excision` certificate.
- Rays are normalized by observer-frame energy; never divide by `E_inf`.
- Every terminal must be disk hit, horizon capture or escape. Anything else
  fails the run.
- Transfer conserves `I_nu/nu^3`; backward traces need foreground
  transmittance.
- `g = (k·u_obs)/(k·u_emit)`.
- Surrogate and procedural sources are labelled as such.
- MRI HDF5 needs a canonical identity; no synthetic global phase or swirl.

## Engineering (01, 11, AGENTS)

- Avoid CPU–GPU sync regressions and unbounded memory growth.
- Report memory for new buffers and render-time changes for kernel changes.
- Metal buffer/struct layout changes need alignment and ABI review
  (`PackedParams` offset tables).
- Never commit build products, renders, logs, secrets or DerivedData.
- Shared files (`PackedParams`, `gr_math.metal`, `ParamsBuilder*`,
  compose/trace orchestration) get explicit contract review on merge.

## Roles (06)

Science Architect → Implementation (narrow ticket citing a contract) →
Verification (PASS / FAIL / PARTIAL audit of the diff) → Integrator. Aesthetic
choices come last and only in presentation outputs.
