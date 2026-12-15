# MRI Mosaic-Time: Two-Seed Library Characterization (unscored)

Status: characterization only. Nothing here is a gate decision. It is input to a
later contract for a multi-sequence mode-4 library.

The library under test was built at code `84ac57c` with the unchanged builder.

## Library

- **Sources.** REL32 GPU run of 2026-12-15, high-cadence restarts
  `hc32_q1.9_s1_o18` and `hc32_q1.9_s2_o18`.
  - q = 1.9, 32/H.
  - Flux maps every 0.02 orbit over orbits 18.02–19.98.
  - Maps at orbit ≥ 19.99 are dropped. Seed 2 has a near-duplicate endpoint
    pair 2e-5 orbit apart.
- **Shape.** 2 sequences × 99 maps.
  - Shear-compensated lag-1 correlation ρ₁ = 0.659. The V1 library (Mac, seed
    1, orbits 19–20) has 0.747.
  - Life T = 0.75 orbit, as in V1.
- **Restart check.** Each high-cadence map at a production output time
  matches the production map with correlation 1.000. This holds on the GPU
  and on the Mac.

## Pipeline numbers vs the V1 thresholds

These are for comparison only. The V1 contract binds the V1 library.

| Item | Two-seed | V1 formal | V1 threshold |
|---|---|---|---|
| C1 ratio max \|Δ\| | 1.5e-4 | 1.3e-4 | 1e-3 |
| C1 absolute residual | 1.0e-4 | 9.5e-5 | 1e-3 |
| C1 flipped-sign rms | 0.246 | 0.262 | ≥ 0.05 |
| D1 wrap convention, median (min) | 0.963 (0.767) | 0.961 (0.867) | median ≥ 0.9 |
| D2 ln M independent | 1.1e-3 | 1.6e-3 | 5e-3 |
| S1 max \|ln E[F]\| | 0.0020 (SE 0.0007) | 0.0011 | 0.005 |
| S2 sd / emulation − 1 | +0.1 % to +0.2 % | +0.2 % to +0.3 % | 3 % |
| S3 max \|ACF − emulation\| | 0.018 | 0.009 | 0.03 |
| S4 guards on 2 slices; control | pass; fails 1 (0.153) | pass; fails 1 (0.118) | — |
| S5 clamp fraction | 0 | 0 | 1e-5 |
| I1 edge fraction | 1.4 % | 1.2 % | 3 % |
| I2 rms ln(U₂/U₄), mean | 0.0215, −0.0011 | 0.0235, −0.0012 | 0.045, 0.01 |
| I3 M9′ slope, rms | −0.0004, 0.0098 | −0.0003, 0.0092 | V1.1 |

The S3 deviation is largest at r = 3 r_s, where the lags 0.04–0.10 orbit lie
0.011–0.018 below the emulation. For a production contract, that gate needs
its standard error characterized before it is set.

## Finding: the temporal statistics are set by source sampling

Shear-compensated box autocorrelation of ln F, with no window:

| Window | sd ln F | 0.02 | 0.04 | 0.06 | 0.10 | 0.16 | 0.24 orbit |
|---|---|---|---|---|---|---|---|
| Mac s1, orbits 19–20 (V1) | 0.535 | 0.747 | 0.528 | 0.465 | 0.402 | 0.274 | 0.159 |
| GPU s1, 18–19 | 0.435 | 0.636 | 0.292 | 0.185 | 0.113 | 0.044 | 0.046 |
| GPU s1, 19–20 | 0.535 | 0.598 | 0.253 | 0.164 | 0.158 | 0.108 | 0.034 |
| GPU s2, 18–19 | 0.371 | 0.701 | 0.376 | 0.242 | 0.170 | 0.072 | −0.031 |
| GPU s2, 19–20 | 0.444 | 0.695 | 0.387 | 0.351 | 0.307 | 0.271 | 0.195 |
| GPU q = 1.96 s1, 18–20 | 0.371 | 0.716 | 0.440 | 0.255 | 0.057 | −0.024 | −0.060 |
| GPU q = 1.8 s2, 18–19.9 | 0.503 | 0.685 | 0.411 | 0.350 | 0.292 | 0.211 | 0.142 |

- The correlation at 0.10 orbit ranges from 0.11 to 0.40 across 1-orbit windows
  of the same q.
- The V1 source window is the slowest-decorrelating of the five q = 1.9
  windows.
- The Mac and GPU production runs of seed 1 are independent realizations. The
  map-to-map correlation stays within ±0.3 over the run, with the largest
  value of 0.45 at orbit 19.0.

The synthesis reproduces its source's statistics: S3 against the emulation
holds for both libraries. So the mosaic's temporal behaviour is only as
representative as the set of source windows.

Two consequences:

- **V1 decorrelates too slowly.** One 1-orbit window gives temporal
  statistics with an O(1) sampling error. The V1 mosaic therefore
  decorrelates more slowly than the q = 1.9 ensemble.
- **Two seeds narrow the ring mean.** The sd over time of the ring-mean ln F
  falls from 0.044–0.052 (V1) to 0.024–0.033, because each ring averages
  placements drawn from both sequences.

A production library needs enough source windows for the window-to-window
spread of the ACF to average down. The candidates are longer high-cadence
spans per seed and more seeds.

## Six-orbit extension (orbits 18–24)

The HC20 GPU run continued both seeds from their orbit-20 restarts to orbit 24
at the same cadence. It used the same binary on a new H100 NVL pod. Mass change
over orbits 20–24 was −0.10 % (s1) and −0.06 % (s2).

- **Joining.** Each seed's orbit 18–20 and 20–24 maps are joined into one
  300-map sequence, orbits 18.02–24.00.
  - The cadence is 0.0200 orbit with 0.5 % spread.
  - At the join, the lag-1 correlation between the orbit-20 map and the
    orbit-20.02 map is 0.60 (s1) and 0.68 (s2). Lag-1 pairs inside the
    sequences fall in the same range.
- **Library.** 2 sequences × 300 maps, `mosaic_time_2s6o_kerr09.bin`,
  ρ₁ = 0.660.

### Box ACF over twelve 1-orbit windows

| Lag (orbit) | 0.02 | 0.04 | 0.06 | 0.10 | 0.16 | 0.24 |
|---|---|---|---|---|---|---|
| Mean of 12 windows | 0.660 | 0.328 | 0.232 | 0.172 | 0.107 | 0.031 |
| Window-to-window sd | 0.058 | 0.084 | 0.080 | 0.074 | 0.063 | 0.069 |
| sd of the mean | 0.017 | 0.024 | 0.023 | 0.021 | 0.018 | 0.020 |
| s1, all 6 orbits | 0.629 | 0.291 | 0.207 | 0.177 | 0.111 | 0.027 |
| s2, all 6 orbits | 0.691 | 0.363 | 0.249 | 0.177 | 0.106 | 0.029 |
| V1 source window | 0.747 | 0.528 | 0.465 | 0.402 | 0.274 | 0.159 |

- The two seeds agree over six orbits. Both have 0.177 at 0.10 orbit.
- The V1 source window lies about 3 window-sd above the ensemble mean at lags
  0.06–0.24 orbit.
- The q = 1.9, 32/H flux pattern loses most of its correlation within
  0.04–0.06 orbit. A weak tail remains to about 0.16 orbit.

### Pipeline numbers (six-orbit library, unscored)

| Item | Six-orbit | Two-orbit | V1 threshold |
|---|---|---|---|
| C1 ratio / absolute | 2.4e-4 / 2.1e-4 | 1.5e-4 / 1.0e-4 | 1e-3 |
| C1 flipped-sign rms | 0.264 | 0.246 | ≥ 0.05 |
| D1 wrap median (min) | 0.963 (0.520) | 0.963 (0.767) | median ≥ 0.9 |
| D2 ln M | 1.0e-3 | 1.1e-3 | 5e-3 |
| S1 max \|ln E[F]\| | 0.0029 ± 0.0008 (8–20 r_s) | 0.0020 | 0.005 |
| S2 sd / emulation − 1 | −0.15 % to +0.36 % | +0.1 % to +0.2 % | 3 % |
| S3 max \|ACF − emulation\| | 0.014 | 0.018 | 0.03 |
| S4 guards; control | pass; fails 1 | pass; fails 1 | — |
| S5 clamp fraction | up to 1.0e-5 (1.5–2.5 r_s) | 0 | 1e-5 |
| I1 edges | 2.0 % | 1.4 % | 3 % |
| I2 rms, mean | 0.0223, −0.0012 | 0.0215, −0.0011 | 0.045, 0.01 |
| I3 M9′ slope, rms | −0.0004, 0.0093 | −0.0004, 0.0098 | V1.1 |

Ring-mean ln F sd over time: 0.030, 0.036 and 0.035 at 1.5, 3 and 6 r_s.

### Open issue: dark voids in the source maps

Between orbits 21.6 and 23.6, a few seed-1 maps hold cells with near-zero
cooling flux.

- At orbit 22.12, 0.8 % of the cells are exactly zero.
- The builder floors F/⟨F⟩ at 1e-4 before taking the log.
- These maps raise the per-snapshot sd ln F to 1.0–1.35; the median over all
  maps is 0.54.
- They also cause the first non-zero clamp fraction (up to 1e-5), which is the
  V1 S5 threshold.

The voids are a property of the source, not a renderer defect. The flux comes
from the one-sided cooling function, so cells at or below the target
temperature emit nothing.

The low wrap-correlation minimum (0.52) is not one of these maps. It is a
single seed-1 map at orbit 23.72 with ordinary sd ln F 0.47. The next-lowest
value is 0.77, and the median is unchanged at 0.963. The edge-column
correlation of one map is a noisy statistic, which is why D1 gates the median.

How the log transform treats zero flux is a convention: the floor value, or a
transform that admits zeros. A production contract must fix that convention
before its gates are set. The S5 threshold and the S1 standard error at large
radius also need recharacterizing on this library.

## Zero-flux floor study (unscored prototype)

**Setup**

- The six-orbit library was rebuilt with three floors on F/⟨F⟩ before the log.
  The rebuilds used a prototype copy of the builder whose only change is the
  floor constant (`~/bh_toolchain/mri_tools/proto_floor/`).
  - 1e-4: the current builder. This rebuild is byte-identical to the
    repo-built library.
  - e⁻⁶ = 2.48e-3: the renderer's lnF clamp. Values below it already render at
    the lower T_eff clamp.
  - 1e-2.
- Source cells were pooled over all 600 maps. Each map was normalized to
  E[F] = 1, as the synthesis is.
- The synthesis was sampled with the Python reference at 2 × 10⁶ points
  (r 1.3–8 r_s, all φ, t 0–5000 M).

**Source cells**

- 1.2e-5 are exactly zero.
- 3.3e-5 lie below e⁻⁶.
- 1.0e-4 lie below 1e-2.

| Floor | Source skew ln F | Synthesis skew ln F | Synthesis P(ln F < −3) | Synthesis P(ln F < −4.5) | Synthesis clamp fraction | Synthesis T_eff factor, 1e-4 quantile |
|---|---|---|---|---|---|---|
| 1e-4 | −1.29 | −0.66 | 3.1e-4 | 3.2e-5 | 7.5e-6 | 0.398 |
| e⁻⁶ | −1.22 | −0.64 | 2.9e-4 | 1.6e-5 | 0 | 0.415 |
| 1e-2 | −1.18 | −0.63 | 2.5e-4 | 3.5e-6 | 0 | 0.427 |

The source has P(ln F < −3) = 8.9e-4 and P(ln F < −4.5) = 1.2e-4 for every
floor.

**Source T_eff factor**

The T_eff factor is clamp(F^{1/4}, e^±1.5).

- The quantiles are the same for the floors 1e-4 and e⁻⁶, by construction:
  - 1e-4: 0.314
  - 1e-3: 0.480
  - 0.01: 0.645
  - 0.5: 0.989
  - 0.99: 1.224
  - 0.999: 1.289
- The 1e-2 floor changes the 1e-4 quantile, from 0.314 to 0.316.

**Findings**

1. **The floor e⁻⁶ is observable-neutral.**
   - Each source map renders identically under it and under the current
     floor.
   - It removes the clamp events.
   - It changes the synthesis only beyond its 1e-4 quantile.
   - The 1e-2 floor alters the source observable and the dark tail further.
   - Recommended convention: floor F/⟨F⟩ at e⁻⁶, matching the renderer clamp.
2. **Separate issue: the synthesis halves the one-point skew. This holds for
   every floor.**
   - Skew ln F is −0.65 in the synthesis and −1.2 to −1.3 in the source.
   - The dark tail is under-represented. P(ln F < −3) is 3e-4 against 9e-4.
   - The bright tail is over-represented. The T_eff factor's 0.99 quantile is
     1.258 against 1.224, and its 0.999 quantile is 1.352 against 1.289.
   - The mean T_eff factor agrees: 0.977 against 0.979.
   - Cause: each point sums placements from half-overlapping windows in
     radius, azimuth and epoch, and it interpolates between snapshots.
     The weights keep the variance (their squares sum to one), but they scale
     the third moment by Σw³ < 1.
   - The V1 gates test only sd (S2). Restoring the marginal needs a design
     change, for example a quantile (anamorphosis) map from the synthesized
     Gaussian-like value to the source distribution.

## Marginal restoration by Gaussian anamorphosis (unscored prototype)

The builder now floors F/⟨F⟩ at e⁻⁶ (`--flux-floor`, commit `9e52b1f`). That
library is the baseline here. The prototype lives in
`~/bh_toolchain/mri_tools/proto_gauss/`; it wraps the repo builder and changes
nothing in the repo.

### Method

1. **Normal scores.** Each source value v is replaced by its normal score
   Φ⁻¹(rank). Ties share their mid rank. The synthesis then blends Gaussian
   values with its unchanged windows and interpolation.
2. **Standardization.** The blended value z is standardized with its sampled
   mean and sd. That mean is about −0.49, the ΣlnM term the prototype still
   subtracts.
3. **Back-transform.** z is mapped back through the pooled source quantile
   function: ln F = Q(Φ(z)). Q is built from all 600 maps, each normalized to
   E[F] = 1, and tabulated at 4097 points on z ∈ [−6, 6].

Two ways to compute the normal scores were tried:

- **Pooled:** one ranking over all maps.
- **Per map:** each map is ranked on its own.

### One-point results

Sampled at 6 × 10⁵ points, r 1.3–8 r_s.

| | sd ln F | skew | excess kurtosis | P(ln F < −3) | P(ln F < −2) | T_eff q 1e-4 | q 1e-3 | q 0.01 | q 0.99 | q 0.999 | mean T_eff |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Source | 0.523 | −1.22 | 4.08 | 9.0e-4 | 5.9e-3 | 0.314 | 0.480 | 0.645 | 1.224 | 1.289 | 0.979 |
| Baseline (ln blend) | 0.524 | −0.64 | 1.36 | 3.0e-4 | 3.2e-3 | 0.420 | 0.541 | 0.672 | 1.258 | 1.351 | 0.977 |
| Anamorphosis, pooled scores | 0.550 | −1.75 | 7.87 | 2.0e-3 | 9.0e-3 | 0.223 | 0.407 | 0.616 | 1.211 | 1.267 | 0.979 |
| **Anamorphosis, per-map scores** | **0.520** | **−1.13** | **3.32** | **7.0e-4** | **5.4e-3** | **0.342** | **0.494** | **0.649** | **1.2245** | **1.290** | **0.979** |

**Pooled scores overshoot.**

- The maps differ in contrast: per-map sd ln F has a coefficient of variation
  of 0.31.
- Pooled scores keep that spread, so the blend is slightly skewed (−0.20).
- The steep lower tail of Q amplifies that skew.

**Per-map scores give a blend that is Gaussian to sampling accuracy** (skew
0.01, excess kurtosis −0.03).

- The back-transformed field matches the source sd, P(ln F < −2), and the
  T_eff factor from its 0.01 to its 0.999 quantile.
- The deepest tail is still slightly short:
  - P(ln F < −3) is 7e-4 against 9e-4.
  - The T_eff factor's 1e-4 quantile is 0.342 against 0.314.

### Checks (per-map scores)

- **Expectation.** ln E[F] per radius bin is +0.0005, +0.0009, +0.0013 and
  −0.0007, each within about 1 SE. E[F] = 1 follows from Q, because every map
  is normalized to E[F] = 1, so the ln M table is not needed for the mean.
- **Temporal.** Comoving ACF at 3 r_s, lags 0.02–0.24 orbit:

  | | 0.02 | 0.04 | 0.06 | 0.10 | 0.16 | 0.24 |
  |---|---|---|---|---|---|---|
  | Anamorphosis | 0.734 | 0.399 | 0.260 | 0.178 | 0.099 | 0.023 |
  | Baseline | 0.739 | 0.381 | 0.235 | 0.176 | 0.096 | 0.028 |

- **Local contrast.** The sd of ln F over 0.1 rad arcs at 3 r_s has the same
  mean, 0.383. Its spread across arcs and times is larger: coefficient of
  variation 0.48 against 0.44 for the baseline.
- **Morphology.** All periodicity guards pass on slices t = 0 and 1234.5 M.
  The hash-zero control fails 2 guards.

### Design implications for the shader

- **Data.** The library stores per-map normal scores in place of ln F.
- **Synthesis.**
  - The synthesis keeps its windows, interpolation and ρ₁ normalization.
  - It drops the ln M subtraction. Σ w v is then ≈ N(0, 1).
  - It looks up ln F = Q(Φ(z)) in one 1-D table: a single texture row of
    4096 texels in place of the 2 × 299 × 9 × 33 ln M block.
- **Interpretation.** The per-map scores trade per-map contrast for marginal
  fidelity.
  - Every source map then contributes the pooled distribution.
  - A void episode in one map still shapes the field's morphology. Its depth,
    however, is set by the pooled Q, not by that map.
- **To characterize before a contract:**
  - The blend sd. It is 0.994 here, measured on the prototype that still
    subtracts ln M.
  - The deep-tail shortfall.
  - The GPU table resolution.

## v2 implementation (`local-realization-mosaic-time-v2`, unscored)

Code: builder `9294c37` and shader/loader `cb67574`. Library
`~/bh_toolchain/mri_work/v2/lib_v2.bin`: two seeds × 300 maps, the e⁻⁶ floor,
and per-map normal scores.

**Calibration.** The blend has mean 0.0136 and sd 0.9932, measured at 4 × 10⁵
deterministic probe points. Its builder probe gives E[F] = 1.0015 (SE ≈ 0.004).
The v2 build takes 4 s, because no ln M table is built; the v1 build takes
about 100 s.

### Regression

The v1 path is unchanged:

- **Texture.** The formal V1 library, rebuilt with `--marginal ln --flux-floor 1e-4`,
  is byte-identical to the formal V1 texture.
- **C1 renders.** Its C1 renders at disk-time 0 and 50 have byte-identical
  collision buffers and PNGs.
- **Profile 7.** The default profile-7 probe (M6) is byte-identical to the
  `cbbe5a0` baseline.

### v2 numbers

The V1 thresholds are listed for orientation only.

| Item | v2 | V1 threshold |
|---|---|---|
| C1 GPU/Python ratio, absolute | 2.6e-4, 2.4e-4 | 1e-3 |
| C1 flipped-sign rms | 0.256 | ≥ 0.05 |
| D1 wrap median | 0.962 | ≥ 0.9 |
| S1 max \|ln E[F]\| | 0.0017 ± 0.0007 | 0.005 |
| S2 sd / emulation − 1 | +0.2 % to +1.0 % | 3 % |
| S3 max \|ACF − emulation\| | 0.0074 | 0.03 |
| S4 guards; control | pass on both slices; fails 2 | — |
| I1 edges | 2.1 % | 3 % |
| I2 rms, mean | 0.0237, −0.0012 | 0.045, 0.01 |
| I3 M9′ slope, rms | −0.0005, 0.0095 | V1.1 |

### One-point distribution

These are per radius bin. The T_eff factor is clamp(F^{1/4}, e^±1.5).

| | skew ln F | T_eff q 1e-4 | 1e-3 | 0.01 | 0.5 | 0.99 | 0.999 |
|---|---|---|---|---|---|---|---|
| Source | −1.22 | 0.314 | 0.480 | 0.645 | 0.989 | 1.224 | 1.289 |
| v2, five bins (range) | −1.11 to −1.16 | 0.338–0.357 | 0.490–0.497 | 0.645–0.649 | 0.988–0.989 | 1.224–1.226 | 1.286–1.289 |
| v1 ln blend (same maps) | −0.64 | 0.420 | 0.541 | 0.672 | 0.980 | 1.258 | 1.351 |

### Clamp fraction

The v2 clamp fraction is 1.3e-5 to 2.8e-5. These samples are the source's
floor mass: 3.3e-5 of the source cells lie below e⁻⁶. In the source map, those
cells render at the same lower T_eff clamp. They are not a synthesis overflow.

A v2 contract therefore needs a range gate that compares the clamp fraction
with the source floor fraction. The V1 S5 bound of 1e-5 does not apply to v2.
