# NT finite-observer Gyoto + SIM5 spectrum contract

## Decision

`NT_OBSERVER_SPECTRUM_EXTERNAL` must not be satisfied by relabeling the current
KERRBB result. KERRBB evaluates a transferred spectrum for an asymptotic
observer, does not expose the same finite outer annulus or the renderer's
outer-20%-smoothstep flux taper, and exposes neither its internal transfer-grid
refinement nor a usable reference error bound. Those are model-boundary
differences, not tolerances to be fitted away.

The replacement comparator is the pinned two-code stack in
`nt_finite_observer_gyoto_sim5_contract_v1.json`:

- Gyoto owns the finite static observer, pinhole launch, null geodesic,
  earliest event, terminal classification, invariant redshift, and emitter
  angle.
- SIM5 owns the one-face fluid-comoving Page--Thorne flux and its physical
  cgs normalization.
- Project code supplies only the frozen scene parameters and the production
  collision result being tested. It must not supply the external ray result or
  a fitted spectral scale.

This is deliberately Schwarzschild-only. It matches the narrow
`analytic-thin-schwarzschild-static-v1` claim and does not borrow evidence from
the still-unpromoted Kerr tracer.

## Frozen observable

For each renderer pixel, the local pinhole direction is

```text
n = normalize(x + 1/2 - W/2, y + 1/2 - H/2, -d)
d = W / (2 tan(FOV_x/2)).
```

The exact rectangular solid angle is evaluated from the four screen-cell
corners using

```text
A(x,y) = atan2(x y, sqrt(1+x^2+y^2))
Delta Omega = A_11 - A_01 - A_10 + A_00.
```

Gyoto integrates the future photon `k` toward the past. The first event is the
earliest of an admissible equatorial crossing, the declared inward-capture
certificate at `r=2.1M`, and the declared finite escape sphere. The certificate
is not the event horizon and is not evidence of numerical horizon crossing.
For a Schwarzschild null ray arriving inward from outside `r=3M`, crossing
`2.1M` certifies capture because the null effective potential decreases
monotonically below the photon sphere. Equatorial crossings outside the open
annulus are nonterminal. A missing or unresolved external event fails the
comparison; it is never converted to black. Numerically coplanar
zero-thickness configurations with `abs(cos(theta_obs)) < 1e-12` are rejected
before integration.

At an admitted disk event,

```text
g = (-k.u_obs) / (-k.u_emit)
mu_emit = abs(k.n_disk) / (-k.u_emit).
```

SIM5 evaluates its pinned `disk_nt_flux` function at the same radius after its
static inner edge is set to exactly `6M`. The production `M_BH`, `mdot`, and
`eta` are converted to SIM5's documented Eddington unit through the pinned
`Mdot_Edd` constant. There is no peak or integrated-flux normalization.

The validator's binary64 observer-frame photon radiance is

```text
I_E = f_col^-4 (0.5 + 0.75 mu_emit)
      B_E(E_obs, g f_col T_eff).
```

The flux density at the finite observer is `sum(I_E Delta Omega)`. It is not
rescaled to another distance.

Both production and external spectra are derived from their collision
primitives by this same binary64 Planck/limb/solid-angle implementation.
Consequently the comparison independently tests Gyoto/SIM5 against the
production collision primitives, but it does not independently validate the
common radiometry implementation or the renderer's spectral shader. Reports
therefore use `productionCollisionDerivedSpectrumCompared`; they keep
`productionRendererSpectrumCompared=false`.

## Required convergence

A positive evidence run needs two independently varied production ladders:

1. fixed raster with three geodesic step levels;
2. fixed fine geodesic step with three raster levels.

The Gyoto side repeats both ladders, using its own fixed steps
`0.04, 0.02, 0.01 M`. Every energy bin is integrated with order-4
Gauss--Legendre quadrature and checked against order 8. The finest
production/external comparison is scored only after both step and pixel
quadrature ladders pass their predeclared caps.

The exact hard thresholds and mutation controls are machine-readable in the
JSON contract. No threshold may be relaxed after inspecting a result.

## Evidence states

`scripts/benchmark_nt_finite_observer_gyoto_sim5.py --self-test` checks the
contract mathematics and deliberately perturbed spectra. The admitted paper
profile fixes `f_col=1` and `eta=1-sqrt(8/9)`; a future case manifest must bind
the exact mass, `mdot`, observer distance, screen, and energy-bin edges from
the resolved production configuration.

`--prepare-only` verifies pristine pinned checkouts, exact git-object hashes,
compiles both external harnesses, and executes finite smoke cases. The Gyoto
smoke has nonzero angular momentum and checks the renderer-signed circular
orbit against an independent Schwarzschild contraction oracle. Separate
smokes reject the coplanar domain and verify the `2.1M` capture certificate.
It may report
`PASS-PREPARATION-NO-PROMOTION`, but it always records:

```text
productionRendererSpectrumCompared = false
productionCollisionDerivedSpectrumCompared = false
nt1PromotionPassed = false
scientificPromotionPassed = false
```

A future full comparison must additionally bind a fresh safe-precise Release
product, the exact resolved-config digest, all production ladder artifacts,
and the externally generated outputs. It must also rebuild the linked Gyoto
objects/libraries from the frozen source pin in a content-addressed toolchain
bundle; the preparation path records their hashes but does not claim such a
rebuild. The current signing workflow has not yet adopted this validator and
deliberately remains closed.

Every invocation requires a new current-user-owned mode-`0700` output root.
Each production scene is written beneath a cryptographically random,
exclusively created subdirectory; pre-existing collision or metadata files are
rejected. The validator, JSON contract, and this document are hashed from
stable start bytes and must retain the same bytes and filesystem identity at
the end. The pre-report artifact aggregate is recorded. These measures prevent
ordinary stale-result reuse and mid-run source misattribution; they are not a
substitute for the still-required content-addressed signed execution bundle.

## Scope exclusions

This contract does not validate Kerr, returning radiation, thick/slim disks,
profiles 5/6, GRMHD, polarization, slow light, moving observers, finite
aperture, camera response, or whole-renderer science. It also does not make a
commercial-instrument claim.
