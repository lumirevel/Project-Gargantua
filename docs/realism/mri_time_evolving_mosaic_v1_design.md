# MRI Time-Evolving Mosaic — Design V1 (prototype; not a contract)

Status: design and Python prototype only. No renderer change. This addresses
the "No time evolution" limit of `mri_local_realization_mosaic_v1.md`.

Implemented as atlas mode 4; see `mri_local_realization_mosaic_time_v1.md`.
§4 below is superseded there: one float4 texture read with `read()`, no
mip chain, no GPU ring pre-pass (expectation normalization with a
per-snapshot ln M table instead).

## 1. What the data say

Every V1–V1.4 tile comes from a flux map saved every 0.25 orbit. Over one
0.25-orbit step the map is almost entirely replaced:

| Lag (orbits) | 0.25 | 0.5 | 1.0 |
|---|---|---|---|
| Correlation, no shear compensation | 0.085 | −0.049 | −0.025 |
| Correlation, shear-compensated | 0.141 | −0.017 | −0.040 |

Source: 64/H, q = 1.5, seed 2, orbits 8.5–20, ln F per cell. Box-averaging
up to 32 × 32 cells raises the 0.25-orbit value to at most 0.20.

The existing tiles are therefore independent in time. They cannot describe
how the disk changes between video frames.

**High-cadence measurement.**

- Run: 32/H, q = 1.9 relativistic box (`mac_rel/runs/hc_q1.9_s1`), restarted
  from the orbit-19 restart file. The flux map was written every 0.02 orbit
  up to orbit 20 (50 maps).

| Lag (orbits) | 0.02 | 0.04 | 0.06 | 0.10 | 0.16 | 0.24 | 0.36 |
|---|---|---|---|---|---|---|---|
| Correlation, no shear compensation | 0.71 | 0.46 | 0.38 | 0.32 | 0.27 | 0.21 | 0.02 |
| Correlation, shear-compensated | 0.75 | 0.53 | 0.47 | 0.40 | 0.27 | 0.16 | 0.01 |

These are ln F per cell. Smoothing over 8 × 8 cells raises the values by
0.03–0.07.

- **Two components.** About half the variance decorrelates within 0.03 orbit.
  The rest decays over about 0.35 orbit.
- **Later lags.** Correlations at lags ≥ 0.5 orbit are negative in this
  1-orbit series. That is not significant at this length.
- **Box-mean flux.** Its power spectrum peaks at 1 cycle per orbit.

## 2. Synthesis

The field ln F(r, φ, t) is a sum of tile placements, each with a sin window
in three directions:

- **s.** The V1.4 Kerr stretched radial coordinate, in bands with half overlap.
- **φ.** Each band has n_φ tiles with half overlap.
- **τ.** Local box time τ = β(r_c)·t, with β = Ω_f / u^t (box time per BL
  time). Each placement lives T and has half overlap with the next.

The three window sums are each 1, so the one-point variance is preserved, as
in V1.

**Motion (Lagrangian windows).**

- A placement is born at epoch time t_b, aligned at the band-centre angular
  velocity.
- After that each row moves with its own BL angular velocity
  Ω(r) = 1/(r^{3/2} + a). The window therefore shears with the fluid.
- The tile content is read at its Lagrangian label: the box's own shear
  q_b x τ is removed. Each feature is thus carried at the exact Ω(r).
- No linearized Kerr shear is used.

**Between snapshots.**

- Interpolation is shear-compensated: snapshot n is advected forward and
  snapshot n+1 backward by q_b x Δτ.
- The weights are linear, divided by
  √((1−f)² + f² + 2f(1−f)ρ₁). Here ρ₁ = 0.747 is the measured
  correlation of adjacent, shear-compensated snapshots, so the variance stays
  constant through the interpolation.

**Randomness.** Per-placement random numbers come from an integer hash of
(band, epoch, azimuthal index, purpose). This needs no RNG state and ports to
the GPU.

**Ring normalization.** The ring-mean flux before normalization varies with
time: sd 0.030 in ln, max deviation 0.12 at a = 0.9. Exact ring
normalization (V1 gate M3) therefore needs a per-time normalization table.

## 3. Prototype check

- Scripts: `~/bh_toolchain/mri_tools/time_mosaic_proto.py` and
  `time_mosaic_run.py`.
- Setup: a = 0.9, h/r = 0.05, r = 1.17–3.0 r_s. One high-cadence sequence is
  shared by all placements, so tile reuse is very high (prototype only).

**Stationarity.** sd ln F is 0.412. Its sd over time per row is 0.021. There
is no visible step at epoch changes.

**Comoving temporal ACF** at r = 1.5 r_s, following Ω(r). Normalization is
cross-sectional; per-point time-mean subtraction biases short series low and
was wrong in an earlier pass.

| Lag (orbits) | 0.02 | 0.04 | 0.10 | 0.16 | 0.24 |
|---|---|---|---|---|---|
| Mosaic, T = 0.64 orbit | 0.78 | 0.58 | 0.41 | 0.27 | 0.08 |
| Box × window factor, T = 0.64 | 0.74 | 0.52 | 0.36 | 0.21 | 0.08 |
| Mosaic, T = 0.95 orbit | 0.72 | 0.46 | 0.36 | 0.24 | 0.10 |
| Box × window factor, T = 0.95 | 0.75 | 0.52 | 0.38 | 0.24 | 0.12 |

The window factor is (1−d)cos(πd) + sin(πd)/π with d = lag/T. The mosaic
reproduces the measured temporal statistics, apart from the window factor.
Longer T needs longer sequences.

## 4. Renderer architecture (proposed)

**Why an atlas per frame is not enough.**

- Light-travel delays across the inner image are tens of M.
- The ISCO orbital period at a = 0.9 is about 28 M, and the measured
  decorrelation time is about 0.03–0.3 orbit.
- So the primary image and the lensed image of the same patch must show
  different intrinsic states.
- A per-frame atlas fixes one source time and can only shift φ.

**Proposed: atlas mode 4, procedural.** The shader evaluates the synthesis
of §2 per hit at its emission time t_e = t_obs − Δt_ray, using the record's
coordinate time.

- **Tile library.** F (linear) high-cadence sequences in a `texture2d_array`
  with mip chains.
  - The footprint filter becomes anisotropic sampling in tile space. This
    replaces the atlas mip chain and keeps the V1.4 area mean in F.
  - Size: about 30 KB per 128 × 64 snapshot.
- **Per-row tables.** s(r), azimuthal tile period, Ω(r) and β(r), computed on
  the CPU for the render spin. This also removes the "one atlas per spin"
  limit.
- **Ring normalization.** A GPU pre-pass computes ring means on a (row, time)
  grid covering the frame's t_e range. The shader interpolates in it.
- **Contributions.** 8 placements per hit (2 bands × 2 epochs × 2 azimuthal),
  each 2 snapshot samples: 16 filtered fetches.
- **Video path.** The `--disk-time-sweep` / cached-transport path can refresh
  mode 4 per frame without retracing.

## 5. Data needed for production

One shared 1-orbit sequence is a prototype only. Production needs a library
of high-cadence sequences:

- several seeds;
- ≥ 2 orbits each at 0.02-orbit cadence, after saturation;
- ideally per q of the relativistic boxes.

The planned GPU 32/H q-scan (`CODEX_GPU_PROMPT_REL32.md`) can provide it:
restart each run from its orbit-18 restart file with VTK every 0.02 orbit up
to orbit 20. That adds about 10 % compute.

## 6. Risks and open choices

- **Lifetime T.** It is bounded by the sequence length, and the window factor
  shortens the effective correlation. T ≥ 1 orbit needs ≥ 2-orbit sequences.
- **Long-lag oscillation.** It is unresolved: ≥ 1 cycle per orbit power in
  the box-mean flux, and negative lags in a 1-orbit series.
- **Resolution.** The high-cadence data are 32/H, while V1–V1.4 tiles are
  64/H. Small-scale decorrelation may be faster at 64/H.
- **Box dynamics.** Placements carry q_b content and move exactly with Ω(r).
  The content's intrinsic dynamics are still those of the source box q.
- **Shader cost.** 16 filtered fetches per disk hit plus the ring-table
  pre-pass. This needs profiling against the current single atlas fetch.
