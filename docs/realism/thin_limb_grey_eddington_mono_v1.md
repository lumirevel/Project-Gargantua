# Thin-disk visible limb law: grey-Eddington monochromatic v1

Status: implemented and validated. Default for the `mri-eddy-thin-disk-v1`
and `mri-eddy-volume-v1` source models (non-certified runs), adopted by Lumi
2026-12-04. Everything else keeps `bolometric-linear-v1`: the Swift default,
paper-grade/science-certified runs, and the reference routes
(`thin-disk-visible-reference`, KERRBB/Gyoto benchmarks), whose external
codes declare the bolometric 0.5 + 0.75 mu law. Physics ticket; no
interpreter change.

## Problem

The thin photosphere body (`Compose/helpers.metalh`, thin emitter body,
`FC_PHYSICS_MODE` 0/1) evaluates the observed visible spectrum as

    I_lambda(mu) = B_lambda(g T_col) / f_col^4 * (0.5 + 0.75 mu)

The factor 0.5 + 0.75 mu is the *bolometric* emergent intensity of a grey
Eddington atmosphere, I(mu) / I_mean-normalised. Applied per wavelength it is
wrong: a grey atmosphere with T^4(tau) = 3/4 T_eff^4 (tau + 2/3) darkens
strongly where B_lambda is Wien-like and weakly where it is Rayleigh-Jeans-like.
The KS volume route (`kerr_ks_volume_clouds_v1.md`) integrates that same
atmosphere explicitly, so its G1 thin-limit comparison needed a limb
correction (raw 0.979, corrected 1.004; amendment confirmed 2026-12-04).

## Contract

For thin-body records with `thinLimbLawMode = 1`:

    I_lambda(mu) = int_0^inf B_lambda(g f_col T(mu x)) / f_col^4 e^{-x} dx
    T(tau) = T_eff (3/4 (tau + 2/3))^{1/4}

- mu is the emitter-frame direction cosine already used by the bolometric law
  (`comp_emitter_limb_mu`). g, f_col and T_eff are the existing thin-route
  values; the profile scales homogeneously in T, so `tObserved = g f_col T_eff`
  is multiplied by s(y) = (3/4 (y + 2/3))^{1/4} at each node.
- Quadrature: 6-node Gauss-Laguerre in x. Since T^4 is linear in x and
  int B dlambda = sigma T^4 / pi, the bolometric integral reproduces
  0.5 + 0.75 mu exactly for N >= 1, so bolometric flux, the NT backbone and
  f_col dilution are unchanged.
- Colour correction: the diluted-blackbody approximation is applied at every
  depth (T_col(tau) = f_col T(tau), dilution f_col^-4). Declared: a real
  hardened atmosphere is not a scaled grey one.
- Scope: only the thin photosphere body site. Unchanged and declared: the
  profile 5/6 skin normalisation (uses the bolometric factor for a luminance
  ratio), `FC_PHYSICS_MODE` 2 ((3/7)(1 + 2 mu), separate model), GRMHD and
  the KS volume route (which carries its own transfer).
- `bolometric-linear-v1` must stay byte-identical (G7). An explicit
  `--thin-limb-law` is refused in paper-grade runs; the reference
  benchmarks are defined against the bolometric law.

## Reference (binary64)

Reference: composite 40-point Gauss-Legendre on [0, 80] in x (197 panels).
6-node Gauss-Laguerre, max |rel err| over lambda 380-750 nm, T 1e3-1e6 K,
mu 0-1: 1.0e-4 (N 4: 2.9e-3; N 8: 2.4e-5).

Monochromatic / bolometric-law ratio (lambda 550 nm):

| T_obs | mu 0.1 | mu 0.5 | mu 1.0 |
|---|---|---|---|
| 1e4 K | 1.148 | 1.012 | 0.887 |
| 1e5 K | 1.482 | 1.083 | 0.827 |

## Gates

- L1: kernel probe vs binary64 reference (lambda, T, mu grid): I_lambda rel
  err <= 5e-4 (float32; quadrature alone 1e-4).
- L2: bolometric check: sum over nodes of w_i s(mu x_i)^4 = 0.5 + 0.75 mu to
  float32 precision (exact identity).
- L3: G7 default byte-identical frames (four thin frames).
- L4: G1 rerun: volume route vs thin with the new law, raw flux ratio and
  PSNR, no post-hoc limb correction.
- L5: compose cost at 640x360 (6x the blackbody band loop on thin pixels).

## Gate results (2026-12-04)

| Gate | Result |
|---|---|
| L1 | pass, 150 rows, worst 0.20 of tolerance (1.0e-4); `--mutation bolometric` fails all 150 |
| L2 | pass, worst 0.12 of tolerance |
| L3 | G7 four thin frames byte-identical with the default law |
| L4 | thin (mono) vs KS volume, raw camera flux 1.007, PSNR 34.4 dB (bolometric law: 0.979 / 31.6 dB); no post-hoc limb correction |
| L5 | 640x360 compose 0.1-0.3 s either law (trace 19-20 s); cost negligible |

Visible-band flux is not conserved between the laws (only bolometric flux
is): at the G1 view the mono law gives 0.972x the bolometric-law raw flux.
Validator: `scripts/validate_thin_limb_grey_eddington_metal.py`.

Default scope check (160x90): mri-eddy default == explicit mono; explicit
bolometric == previous frame; thin-disk-visible-reference (KS and BL)
byte-identical. Baseline manifest cases (perlin thin, GRMHD) use the Swift
default, so their goldens are unchanged.
