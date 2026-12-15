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
