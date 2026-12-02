# OBS-NT-MOVING-1 preparation/reference contract v1

Status: executable local reference and pinned external-component preparation;
fail closed for scientific promotion.

## Why this ticket is separate

A moving observer changes two different things:

1. the frequency and direction assigned to one already-existing photon;
2. the coordinate photon launched by a fixed camera pixel.

Those are not the same comparison. Holding the physical photon fixed isolates
observer Doppler and aberration. Holding the local pixel fixed launches a
different coordinate ray, so its disk hit, redshift, and terminal class may
change. Treating both as a single “brightness boost” would mix observer physics
into the source.

This ticket therefore prepares two observables and does not promote either one
to a production moving-observer spectrum.

## Conventions

The reference uses \(G=c=M=1\), signature \((-+++)\), Schwarzschild
Boyer--Lindquist coordinates ordered \((t,r,\theta,\phi)\), a future-directed
photon \(k^\mu\), and a backward-tracing tangent \(q^\mu=-k^\mu\).

At the event \(r=100M,\theta=\pi/4,\phi=-\pi/2\), the reference observer is
static. The moving observer is an event-local Lorentz boost with
\(\beta\in\{-0.3,0,+0.3\}\) along the static tetrad's image-right
\(+e_\phi\) axis. This is an instantaneous reference, not a claim about a
complete orbit, shutter, or transported attitude.

## Observable A: same physical photon

Let \(\ell\) be the future photon's spatial propagation direction measured in
the static tetrad, and let the moving observer have local velocity \(\beta\).
For the same coordinate photon at the same event,

\[
D = \frac{\omega'}{\omega}
  = \frac{-k_\mu u'^\mu}{-k_\mu u^\mu}
  = \gamma(1-\boldsymbol{\beta}\cdot\boldsymbol{\ell}),
\]

\[
\boldsymbol{\ell}' =
\frac{\boldsymbol{\ell}+
[(\gamma-1)(\boldsymbol{\beta}\cdot\boldsymbol{\ell})/\beta^2-\gamma]
\boldsymbol{\beta}}{D},
\qquad
d\Omega'=D^{-2}d\Omega.
\]

The spectral transformations are

\[
I'_{E'}(E')=D^3 I_E(E'/D),\qquad
N'_{E'}(E')=D^2 N_E(E'/D).
\]

Equivalently, \(I_E/E^3\) and \(N_E/E^2\) are invariant, with
\(N_E=I_E/E\). The first equation is the energy-specific form of
\(I_\nu/\nu^3\); the second follows after dividing by photon energy. The
bolometric energy intensity scales as \(D^4\). If the emitter event and
physical photon are held fixed, the emitter contraction is unchanged and
\(g'/g=D\).

The solid-angle statement has a directed frame meaning:

```text
static-frame photon direction ell
  --aberration-->
moving-frame photon direction ell'

dOmega_moving / dOmega_static = D^-2.
```

The validator does not merely substitute this formula. It parameterizes the
unit sphere in the static frame, aberrates four neighboring directions, and
uses the central-difference tangent-area Jacobian in the moving frame.

This observable is a local invariant check. It is not a pixel-by-pixel image
comparison and it does not require a source temperature change.

## Observable B: same moving-camera pixel

For the same local pixel-center direction \(n_{\rm LOS}\) in two observer
tetrads,

\[
k^{(a)}=(1,-n_{\rm LOS}^{(i)})
\]

where \(n_{\rm LOS}\) points from the observer into the scene; the arriving
future photon is \(k^{(a)}=(1,-n_{\rm LOS})\), and the backward integrator uses
\(q=-k\). This maps to different coordinate photons. A valid external
comparison must trace each moving-observer ray and compare:

- terminal class and complete terminal ledger;
- hit radius, unclamped \(g=(-k\cdot u_{\rm obs})/(-k\cdot u_{\rm emit})\),
  and \(\mu_{\rm emit}\);
- initial/terminal null residual and \(E,L_z\) drift;
- an absolute spectrum integrated with exact solid angles in the moving
  observer's own rest-frame screen.

The ray pairing is therefore event/tetrad aware: each moving-frame pixel ray is
compared with the Gyoto ray launched from that same supplied event and tetrad.
The static ray with the same integer pixel index is not the same physical
photon and may not be used as its invariant comparator.

No image registration, fitted gain, peak normalization, or post-hoc
\(D^{-2}\) distance factor is allowed.

## External responsibility split

- Pinned Gyoto owns the metric, supplied observer-frame audit, null trajectory,
  earliest event, hit radius, \(g\), and \(\mu_{\rm emit}\).
- Pinned SIM5 owns only the one-face Page--Thorne comoving flux evaluated at
  every individual Gyoto hit radius. It does not receive observer velocity,
  tetrad, redshift, screen direction, or pixel area.
- Pinned Motion4D is required only when the claim is widened from an
  instantaneous event-local boost to a worldline/shutter event. It then owns
  the independent worldline and transported attitude, not the photon
  trajectory or source flux.

The existing Gyoto observer-event self-test, Motion4D native preparation, and
static NT Gyoto/SIM5 preparation are valid component checks. Passing all three
does **not** compose them into moving-spectrum evidence.

## Source independence

The intrinsic source is the zero-thickness, zero-torque Page--Thorne disk on
\(6M<r<80M\), with the declared taper and limb law. Its comoving flux,
temperature, density, emissivity, and branch fractions may not consume
observer beta, tetrad, screen direction, \(g\), path length, camera profile, or
shutter sample. Doppler affects the observer contraction and invariant
transfer only.

## Result semantics

`validate_obs_nt_moving_reference.py --self-test` may return
`PASS-SCOPED-LOCAL-REFERENCE-FAIL-PROMOTION`. This proves the deterministic
binary64 event-local boost, aberration, solid-angle, and Planck photon-law
fixtures plus their mutations.

`--verify-external-components` may return
`PASS-PREPARATION-COMPONENTS-FAIL-PROMOTION` after validating pinned component
reports. It still records:

```text
fullMovingSpectrumCompared = false
productionRendererCompared = false
scientificPromotionPassed = false
```

A future full comparison needs a source-current Release product, collision64
moving-observer integrator and image-resolution ladders, a Gyoto harness
started from the identical supplied event/tetrad, individual SIM5 evaluations
at all external hit radii, absolute no-fit spectra, exhaustive terminal and
invariant ledgers, and mutation controls. No private key or authority is part
of this ticket.
