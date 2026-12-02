# Cartesian Kerr--Schild Observer Launch Contract V1

## Claim boundary

KS-OBS-1a is an independent IEEE-754 binary64 CPU reference for observer,
tetrad, and zero-aperture pinhole launch algebra in Cartesian ingoing
Kerr--Schild coordinates. Its successful status is **PASS-SCOPED**.

This phase does not execute production Metal, alter `PackedParams`, switch the
renderer to Kerr--Schild coordinates, integrate a camera worldline, integrate
a photon, validate a horizon event detector, or validate a finite-aperture
camera. Therefore:

```text
scientificPromotion = false
productionCutover = false
geodesicHorizonCrossingWorldline = NOT-PROVEN
finiteApertureCamera = NOT-TESTED
externalCodeAgreement = NOT-TESTED
```

The reference implementation is
`scripts/validate_kerr_ks_observer_launch_reference.py`. It is deliberately
independent of the Swift/Metal production launcher. `KS-OBS-1b` now adds the
opt-in `kerrKSObserverLaunchProbeV1` Apple-Metal readback and compares every
raw valid-output lane against the binary64 equations after the complete input
record is rounded to its exact float32 ABI. This validates the supplied-state
launch algebra; it is not evidence that production renderer rays use this ABI.

### KS-OBS-1b actual-Metal qualification

The validation-only implementation lives behind
`BH_ENABLE_KS_OBSERVER_LAUNCH_PROBE` in `Metal/volume_rt.metal`; it is absent
from the default metallib and every production dispatch. It consumes and
validates an `ObserverStateV2`. It does **not** construct the observer,
integrate or transport its worldline/tetrad, or modify `PackedParams`,
`ObserverStateV1`, or camera presentation.

The gate contains 211 records: 172 accepted supplied states and 39
fail-closed controls. Accepted rows cover normal, mixed-boost, and circular
observers; signed extremal spin; exact Cartesian axes; float32-rounded
analytic-horizon, near-horizon, and interior events; `M!=1`; nonzero event
times; signed/numerically-zero `P_T`; and
`omegaObs={2^-4,1,3,2^8}`. Five assertion-only expected-field mutations keep
the 304-byte non-header GPU payload byte-identical to their valid base while
returning status 8. Five combined faults verify header -> observer header ->
input -> tetrad -> expected-assertion stage ordering.

The gate also verifies count over/under-dispatch sentinels, default-kernel
absence, deterministic repeat, tampered-readback rejection, preprocessed
normal-path taint, kernel-specific AIR helper metadata, and 12 compiled
mutations. Mutant rejection is counted only when a non-informational raw,
status, invariant, or oracle check fails; output contract flags are ABI
markers, not scientific evidence.

The pre-documentation qualification reports are retained at
`/private/tmp/bh_kerr_ks_observer_launch_metal/validation.json` (SHA-256
`1fc4ede85ba84d4aa828fa302fcee3d5eb5f1c6e951becb1be8ea126d78f8191`)
and `/private/tmp/bh_kerr_ks_observer_launch_metal_audit/validation.json`
(SHA-256
`ca3b3e861af5e0bd09902fe286f4716c871eabfd55b12c3b085bb9a50d654cf0`).
Those reports bind the earlier contract hash. Final post-documentation reports
at the canonical path and a separate audit path bind this updated contract in
their start/end provenance; their hashes belong in the phase evidence ledger
rather than recursively inside this hashed contract.

## Fixed conventions

The contract uses `G=c=1`, metric signature `(-,+,+,+)`, mass `M>0`, and a
signed Kerr length parameter satisfying `|a|<=M`. Coordinates and canonical
covectors are ordered as

```text
X^mu = (T,x,y,z),       P_mu = (P_T,P_x,P_y,P_z).
```

The stored ray is the backward ray `q=-k`. A future physical photon `k` thus
corresponds to a past-directed stored ray `q`. The launch scale is fixed by
the positive observer-frame quantity

```text
qObs = P_mu u^mu = omegaObs > 0.
```

Neither `P_T` nor any other component determines the stored-ray branch.
`P_T` remains signed. No absolute value, positive floor, Carter reconstruction,
null-shell projection, or post-launch normalization is permitted.

## Cartesian ingoing Kerr--Schild metric

The positive oblate radius is the cancellation-safe positive root of

```text
r^4 - (x^2+y^2+z^2-a^2) r^2 - a^2 z^2 = 0.
```

With `B=x^2+y^2+z^2-a^2` and `D=hypot(B,2az)`, evaluate

```text
r^2 = (B+D)/2                         when B>=0,
r^2 = 2(a z)^2/(D-B)                 when B<0.
```

The `r=0` ring/disk branch fails closed. Away from it,

```text
l_mu = (1,
        (r x+a y)/(r^2+a^2),
        (r y-a x)/(r^2+a^2),
        z/r),

f = 2 M r^3/(r^4+a^2 z^2),
g_mu_nu = eta_mu_nu + f l_mu l_nu,
g^mu_nu = eta^mu_nu - f l^mu l^nu,
l^mu = (-1,l_x,l_y,l_z).
```

This chart is regular at `r=r_+` and supports exact extremality `a=+/-M`.
The validator therefore includes exterior, exact-horizon, and interior
events for both signs of spin. That chart regularity does not prove a
worldline or ray has crossed the horizon correctly.

## Observer families

### Kerr--Schild slice normal

For `alpha=1/sqrt(1+f)`, the future slice normal is

```text
u^T = 1/alpha = sqrt(1+f),
u^i = -f l_i/sqrt(1+f).
```

The implementation must verify `g(u,u)=-1`; it must not repair a failed
normalization after construction.

### Mixed local boost

First construct a right-handed metric-orthonormal normal frame
`(n,e_right,e_up,e_back)`. For a declared local velocity
`beta=(beta_right,beta_up,beta_back)`, `beta^2<1`, set

```text
s = beta_i e_i,
gamma = 1/sqrt(1-beta^2),
u' = gamma(n+s),
e'_i = e_i + [(gamma-1)/beta^2] beta_i s + gamma beta_i n.
```

The zero-boost limit is the original frame. All mixed components are retained;
silently using the slice normal would erase camera aberration and is a tested
mutant.

### Circular observer

At constant Kerr--Schild `r,theta`, the axial coordinate vector is
`partial_phi=(0,-y,x,0)`. For orientation `s=+/-1`, the equatorial circular
geodesic angular velocity is

```text
Omega_s = s sqrt(M)/(r^(3/2)+s a sqrt(M)).
w = partial_T + Omega_s partial_phi,
u = w/sqrt[-g(w,w)].
```

The requested vector fails closed if it is not timelike. A five-point radial
derivative checks stationarity of `g(w,w)` at fixed `Omega_s`. Circular
fixtures are kept well outside the photon-orbit/timelike boundary; this
formula is not used to fabricate a circular observer where none exists.

## Camera tetrad and handedness

Camera seed directions define a nominal outward `back`, `right`, and `up`.
Each seed is projected into the observer rest space and metric
Gram--Schmidt orthogonalized. Acceptance requires

```text
g(u,u)=-1,
g(e_i,e_j)=delta_ij,
g(u,e_i)=0,
sqrt(-det g) det[u,e_right,e_up,e_back] = +1.
```

A failed Gram matrix or orientation is an error. It is not hidden by changing
the spin sign, flipping an axis after launch, or renormalizing the ray.

Apparent black-hole rotation caused by camera motion belongs here: it must
arise from the worldline and transported tetrad. Camera motion must never
rewrite the signed Kerr parameter or the intrinsic accretion-flow state.

## Zero-aperture pinhole launch

For horizontal field of view `fovX`, raster width `W`, height `H`, and
zero-based pixel-center sample `(i+0.5,j+0.5)`, freeze

```text
focalPixels = W/[2 tan(fovX/2)],
xi  = i+0.5-W/2,
eta = j+0.5-H/2,
nLocal = normalize(xi,eta,-focalPixels).
```

The reference raster origin is lower-left, `+x` is right, and `+y` is up.
An adapter for an upper-left UI must flip the raster coordinate before this
contract, not change the tetrad or ray after launch.

Given a unit `nLocal`, launch exactly once:

```text
q^mu = omegaObs[-u^mu
                +n_x e_right^mu
                +n_y e_up^mu
                +n_z e_back^mu],
P_mu = g_mu_nu q^nu.
```

The observer event is copied unchanged, including its nonzero `T`. Acceptance
requires

```text
P_mu u^mu = omegaObs > 0,
P_mu q^mu = 0,
g^mu_nu P_mu P_nu = 0,
raise(lower(q)) = q,
pPhi = x P_y-y P_x.
```

For binary32 validation, a null generator can have an exact contraction-term
scale of zero while leaving only roundoff in the computed residual. Therefore
the scale-homogeneous acceptance denominators are

```text
S_null = max(sum_mu |P_mu q^mu|, omegaObs^2, FLT_MIN)
S_H    = max(sum_mu |P_mu (g^munu P_nu)|, omegaObs^2, FLT_MIN)
S_pT   = max(sum_nu |g_Tnu q^nu|, omegaObs, FLT_MIN).
```

The gate bounds `|P.q|/S_null`, `|2H|/S_H`, and uses `S_pT` only to classify
the declared negative/zero/positive `P_T` assertion. These scales do not
project, normalize, choose, or repair the ray.

The launch retains negative, zero, and positive `P_T` examples inside the
stationary limit. Any `abs(P_T)`, `max(P_T,epsilon)`, branch selected from
`P_T`, or reset `T=0` is a contract violation.

## pbrt comparison boundary

The pinhole convention can later be compared to pbrt only in the flat,
zero-aperture limit: horizontal FOV, pixel-center placement, raster-axis
adapter, and the local camera direction are in scope. pbrt is not an oracle
for the Kerr metric, relativistic tetrads, aberration, canonical covectors, or
horizon behavior.

`lensRadius>0`, focus distance, pupil sampling, shutter interval, rolling
shutter, spectral sensor response, and exposure remain outside KS-OBS-1a/1b.
The current downstream image-space depth-of-field effect is not a
finite-aperture geodesic camera and cannot satisfy that later contract.

## Binary64 validation matrix

The deterministic CPU gate contains:

- normal, mixed-boost, and exterior circular observers;
- signed spins `a/M=-1,-0.9,0,+0.9,+1`;
- exterior, analytic exact-horizon, and interior events;
- exact north/south Cartesian axes and off-axis events;
- center and corner pinhole samples with nonzero event times;
- negative, zero, and positive `P_T` rays in the ergoregion;
- metric inverse, observer norm, Gram, handedness, null/Hamiltonian,
  raise/lower, `qObs`, axial rotation, and circular-stationarity checks;
- fail-closed NaN, infinity, nonpositive mass, superextremal spin, ring/disk,
  superluminal boost, invalid FOV/raster, nonunit direction, and invalid
  observer-energy controls;
- analytic mutants for the wrong time branch, inverse-metric lowering,
  `P_T` sign forcing, event-time reset, `a->abs(a)`, ignored camera boost,
  reversed raster direction, and post-launch spatial rescaling.

Thresholds are frozen in the validator before fixtures are evaluated. Output
is written outside the repository by default to
`/private/tmp/bh_kerr_ks_observer_launch_reference/`.

## Fixed validation-only ABI used by KS-OBS-1b

This section freezes the ABI executed by the opt-in Metal probe. It remains
**not a production ABI** and is not added to shared Swift/Metal structures.
All records are native little-endian, 16-byte aligned, and all reserved lanes
must be zero and checked.

### `ObserverStateV2`, 128 bytes

| Offset | Type | Name | Meaning |
|---:|---|---|---|
| 0 | `uint4` | `header` | version, byteSize, flags, reserved |
| 16 | `float4` | `eventKS` | T,x,y,z |
| 32 | `float4` | `uKS` | future unit observer |
| 48 | `float4` | `rightKS` | camera right |
| 64 | `float4` | `upKS` | camera up |
| 80 | `float4` | `backKS` | camera back |
| 96 | `float4` | `scales` | massSolar,a/M,r_g,t_g |
| 112 | `float4` | `diagnostics` | properTime,uNormResidual,gramResidual,handedness |

Header version is 2 and byte size is 128. The event and all four tetrad
vectors are contravariant Cartesian KS components. The diagnostic lanes are
read-only evidence, never inputs used to repair the state.

### `KerrKSObserverLaunchProbeInputV1`, 256 bytes

| Offset | Type | Name |
|---:|---|---|
| 0 | `uint4` | header: version=1, byteSize=256,rowID,flags |
| 16 | 128 bytes | `ObserverStateV2 observer` |
| 144 | `float4` | pinhole: xi,eta,focalPixels,omegaObs |
| 160 | `float4` | spacetime: a,M,expectedT,reserved |
| 176 | `float4` | tolerances: gram,null,qObs,eventT |
| 192 | `float4` | expected: pTSign,pPhi,reserved,reserved |
| 208 | `float4` | reserved0=0 |
| 224 | `float4` | reserved1=0 |
| 240 | `float4` | reserved2=0 |

### `KerrKSObserverLaunchProbeOutputV1`, 320 bytes

| Offset | Type | Name / lanes |
|---:|---|---|
| 0 | `uint4` | header: version=1, byteSize=320,rowID,status |
| 16 | `float4` | eventKS |
| 32 | `float4` | qKS |
| 48 | `float4` | pKS |
| 64 | `float4` | nLocal.xyz,norm |
| 80 | `float4` | uNorm,gramMax,handedness,qObs |
| 96 | `float4` | qNull,twoH,pPhi,pT |
| 112..160 | four `float4` | metric rows 0..3 |
| 176..224 | four `float4` | inverse rows 0..3 |
| 240 | `float4` | reconstructed local right,up,back,raiseLowerMax |
| 256 | `uint4` | noProjection,noSignForce,noCarter,eventTPreserved |
| 272 | `float4` | reserved0=0 |
| 288 | `float4` | reserved1=0 |
| 304 | `float4` | reserved2=0 |

The probe must fail closed on header, byte-size, version, flags, reserved
lanes, nonfinite data, nonunit/timelike/Gram violations, invalid mass/spin,
nonunit local direction, or nonpositive `omegaObs`. It must return diagnostics
from the actual binary32 Metal computation. A host-side recomputation is not
a substitute for GPU readback.

## Required next evidence

Before production cutover, the remaining tickets must supply all of the
following:

1. **Completed for validation-only KS-OBS-1b:** native Apple Metal readback
   against the packed-input binary64 oracle, compiled mutants, assertion-only
   expected-field controls, tamper rejection, count guards, and provenance.
2. A production ABI and dispatch review showing every active ray path consumes
   the KS event/tetrad and preserves event `T`.
3. Converged photon and camera-worldline integrations with invariant drift and
   horizon event localization. Until then, horizon-crossing worldlines remain
   **NOT-PROVEN**.
4. Independent external checks for worldline/tetrad transport and an explicit
   flat-limit pbrt camera-convention comparison.
5. A separate finite-aperture, shutter, sensor, and observation-pipeline
   contract if those features are promoted as physical camera behavior.
