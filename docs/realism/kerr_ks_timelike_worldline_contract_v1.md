# Cartesian Kerr--Schild Timelike Observer Worldline Contract V1

## Claim boundary

`KS-OBS-WL-1c-ref` is a deterministic IEEE-754 binary64 CPU reference for one
horizon-penetrating observer family:

```text
Cartesian ingoing Kerr--Schild
G = c = M = 1
signature = (-,+,+,+)
chi = a/M in {-0.998,-0.9,0,+0.9,+0.998}
E = 1
Lz = 0
Q = 0
r(tau=0) = 8 M
theta = pi/2
inward timelike branch
```

It integrates the observer and a parallel-transported right-handed tetrad
through the outer horizon and continues to `r=r_+-0.1M`. It does not
reorthonormalize the tetrad or project canonical momentum back to the
timelike shell.

The reference implementation is
`scripts/validate_kerr_ks_timelike_worldline_reference.py`.

A passing report is `PASS-SCOPED`. It establishes a reference and future
acceptance target only. In particular:

```text
scientificPromotion = false
productionCutover = false
productionHorizonCrossingObserverExists = false
productionObserverStateV2 = NOT-IMPLEMENTED
productionKSTraceDispatch = NOT-IMPLEMENTED
renderedHorizonCrossing = NOT-PROVEN
externalWorldlineAgreement = NOT-PROVEN
```

No successful CPU image, previous Metal probe, or external metric-node
comparison may change those values.

## Separation from production and observer interpretation

This phase must not modify:

- the Boyer--Lindquist `ObserverStateV1` ABI;
- the Swift observer-worldline factory;
- the default Metal ray launcher or integrator;
- source emissivity, opacity, disk structure, or radiative transfer;
- slow-light emission time;
- exposure, tone mapping, bloom, camera sensor, or display mapping.

The reference imports the independent Cartesian KS metric/Hamiltonian oracle
from `scripts/validate_kerr_ks_cartesian_reference.py`. It imports no Swift,
Metal, Boyer--Lindquist worldline helper, renderer, source, or presentation
implementation.

## Fixed chart, units, and canonical variables

Coordinates and canonical covectors are ordered

```text
X^mu = (T,x,y,z)
P_mu = (P_T,P_x,P_y,P_z)
```

`T` is Cartesian ingoing Kerr--Schild time. It is not Boyer--Lindquist `t`.
No event at or inside `r_+` may be transformed to BL coordinates as an
integration step, event test, output repair, or slow-light substitute.

The positive oblate radius is the cancellation-safe root of

```text
r^4 - (x^2+y^2+z^2-a^2) r^2 - a^2 z^2 = 0.
```

The `r=0` ring/disk branch fails closed. The metric and inverse are the
rank-one Cartesian ingoing KS pair fixed by
`kerr_ks_observer_launch_contract_v1.md`. The outer horizon is

```text
r_+ = 1 + sqrt(1-a^2).
```

This contract is deliberately subextremal. It does not expand the production
target beyond `|chi|<=0.998`.

## Timelike Hamiltonian and initial data

The observer is evolved with proper time `tau/M` using

```text
H = 1/2 g^munu P_mu P_nu = -1/2
dX^mu/dtau = partial H / partial P_mu
dP_mu/dtau = -partial H / partial X^mu.
```

Stationarity and axial symmetry give

```text
E  = -P_T = 1
Lz = x P_y - y P_x = 0.
```

At `r0=8M`, `theta=pi/2`, and `phi_KS=0`,

```text
(x,y,z) = (r0,a,0).
```

The spatial covector is constructed from the analytic oblate `dr` covector.
The quadratic timelike-shell equation is solved in binary64 and the unique
root with `dr/dtau<0` is selected. This root selection is fixture
construction only. Momentum is never re-solved during integration.

For the equatorial `E=1,Lz=Q=0` family, the separability oracle is

```text
dr/dtau = -sqrt[2 r (r^2+a^2)] / r^2,
dtau/dr = r^2 / sqrt[2 r (r^2+a^2)].
```

Independent adaptive quadrature of the second equation supplies analytic
horizon and inside-endpoint proper times. It is not driven by the integrated
Cartesian trajectory.

For `a=0`, a second exact chart bridge uses

```text
v = T+r,
u^v = u^T+u^r = 1/[1+sqrt(2/r)].
```

The exact ingoing-Eddington--Finkelstein advanced-time primitive is compared
at the initial, horizon, and inside checkpoints. This check is sensitive to
using the wrong KS time sign even when the radial trajectory remains correct.

## Future direction

Future direction is tested against the future normal to a constant-`T` KS
slice. With

```text
alpha = 1/sqrt(1+f)
n_mu = (-alpha,0,0,0),
```

every accepted state must satisfy

```text
gamma_slice = -u.n = alpha u^T > 0.
```

Neither the sign of `P_T` alone nor an absolute-value operation chooses the
time branch. Past-directed and nontimelike mutations fail closed.

## Parallel-transported camera tetrad

The initial ordered seeds at `phi_KS=0` are

```text
right : partial_phi = (0,-a,r,0)
up    : +partial_z  = (0,0,0,1)
back  : +partial_r  = (0,1,0,0).
```

They are projected into the observer rest space and metric-orthonormalized
once at `tau=0`. Their declared order must already satisfy

```text
sqrt(-det g) det[u,right,up,back] > 0.
```

The axes then obey

```text
de_A^mu/dtau = -Gamma^mu_alpha_beta u^alpha e_A^beta.
```

The observer and all three axes are integrated in the same accepted
Dormand--Prince steps. Reorthonormalization, axis flipping, tetrad repair, and
post-step normalization are forbidden. Gram and orientation drift are
diagnostics and pass/fail evidence, never feedback.

## Adaptive integration

The embedded Dormand--Prince 5(4) controller applies a componentwise

```text
atol + rtol max(|y_n|,|y_(n+1)|)
```

scale to all 20 lanes:

```text
X^mu, P_mu, right^mu, up^mu, back^mu.
```

The deterministic convergence ladder is:

| Level | `rtol` | `atol` | maximum step |
|---|---:|---:|---:|
| coarse | `4e-10` | `2e-12` | `0.04 M` |
| medium | `1e-10` | `5e-13` | `0.02 M` |
| fine | `2.5e-11` | `1.25e-13` | `0.01 M` |

Every nonfinite stage, step underflow, nonmonotonic radial step, exhausted
step/reject budget, or failure to reach the inside endpoint is fatal.

## Horizon and inside events

The event scalar is

```text
F(tau) = r[X(tau)] - r_target.
```

For the horizon, `r_target=r_+`. For the final checkpoint,
`r_target=r_+-0.1M`.

An accepted step must first supply a sign bracket

```text
F_left > 0, F_right <= 0.
```

The root is then bisected in proper time. Each midpoint is regenerated from
the fixed left state with the same unprojected fifth-order coupled step. The
final report retains both signs, bracket width, root proper time, root state,
and radius residual.

Crossing `r_+` is an observer checkpoint, not a photon capture terminal.
This CPU reference defines no photon horizon-event semantics.

## Required binary64 acceptance

The validator freezes its numerical thresholds before evaluating fixtures.
At minimum, a pass requires:

- all five signed spins and all three convergence levels execute;
- initial `|2H+1| <= 5e-14`;
- trajectory scaled `|2H+1| <= 3e-10`;
- `|Delta P_T| <= 5e-13`;
- scaled `|Delta Lz| <= 2e-10`;
- equatorial `z/P_z <= 2e-10` and `|Q| <= 2e-9`;
- separated radial-velocity error `<=2e-9`;
- every state is finite and future-directed;
- tetrad Gram and rest-space residuals `<=1e-9`;
- orientation drift `<=1e-9` and orientation stays positive;
- horizon bracket width `<=1e-12 M`;
- horizon radius residual `<=2e-10 M`;
- continuation depth at least `0.1M-2e-10M`;
- medium-to-fine horizon and endpoint time differences `<=2e-9 M`;
- medium-to-fine endpoint state and tetrad differences `<=1e-8`;
- analytic separability proper-time differences `<=2e-9 M`;
- the `a=0` exact ingoing-EF event and velocity bridge differs by
  `<=2e-10`;
- `a->-a` leaves radial proper times invariant and reverses the dragging
  azimuth;
- all declared negative controls are rejected with their expected stable
  reason code.

When differences reach the `5e-13` binary64/event-bisection floor, strict
monotonic reduction between adjacent ladder levels is not required. The
absolute convergence limits remain mandatory.

## Required fail-closed controls

The executable mutation suite covers:

1. NaN event state;
2. nonfinite spin;
3. superextremal spin;
4. the `r=0` ring/disk branch;
5. a past-directed timelike covector;
6. a nontimelike zero covector;
7. wrong specific energy;
8. nonzero axial momentum;
9. a non-equatorial state;
10. the outgoing radial root;
11. a scaled tetrad axis;
12. a left-handed tetrad;
13. wrong V2 version;
14. wrong V2 byte size;
15. nonzero V2 flags;
16. nonzero V2 reserved lane;
17. accepted-step budget exhaustion;
18. an invalid event bracket.

A rejection for an unrelated reason does not count. The stable observed code
must match the expected code.

## Independent reference families

### Analytic separability family

The radial velocity and proper-time integral above are independent of the
Cartesian Hamiltonian integration and are required in every run.

### Exact Schwarzschild ingoing-EF chart family

The `a=0` `v=T+r` event and four-velocity identities are evaluated from their
closed forms at both sides of the horizon. They independently constrain the
KS time convention and future branch.

### Pristine pinned Blacklight node family

The validator exposes:

```text
--external-blacklight off|optional|required
```

In optional or required mode it delegates archive verification, pristine
source extraction, pinned container inspection, build, symbol/call-site
attestation, and execution to the existing actual-code Blacklight adapter.
It supplies 15 timelike nodes:

```text
5 spins x {initial,horizon,inside}.
```

At each node, actual compiled Blacklight code must return radius, covariant
metric, inverse, analytic inverse derivative, and canonical Hamiltonian RHS.
The adapter contains no Kerr metric or RHS transcription.

This comparison does not use Blacklight's top-level camera integrator and
does not compare tetrad transport. Consequently, even a pass is scoped
external metric/RHS evidence, not external worldline agreement.

Missing archive, hash mismatch, unavailable Docker daemon/image, package
mismatch, missing symbol/call site, compilation failure, execution failure,
or nonfinite output produces an explicit blocker. Optional mode may retain a
CPU `PASS-SCOPED`, but `externalCodeAgreement` remains false. Required mode
cannot pass without actual external execution.

## Additive future production ABI

The following layout is an acceptance target only. This phase must not add it
to Swift or the default metallib.

### `ObserverStateV2`, 128 bytes

This exactly retains the validation-only V2 state layout:

| Offset | Type | Name | Meaning |
|---:|---|---|---|
| 0 | `uint4` | `header` | version=2, byteSize=128, flags=0, reserved=0 |
| 16 | `float4` | `eventKS` | `T,x,y,z` |
| 32 | `float4` | `uKS` | future unit observer |
| 48 | `float4` | `rightKS` | camera right |
| 64 | `float4` | `upKS` | camera up |
| 80 | `float4` | `backKS` | camera back |
| 96 | `float4` | `scales` | `massSolar,chi,r_g,t_g` |
| 112 | `float4` | `diagnostics` | `tau,|u.u+1|,Gram,handedness` |

All event and tetrad vectors are contravariant Cartesian KS components.
Diagnostics cannot repair the state.

### `ObserverWorldlineHeaderKSV2`, 64 bytes

It retains the V1 schedule header shape but has a distinct V2/chart
interpretation. Header flags and reserved lanes are zero. The declared sample
stride is 160 bytes.

### `ObserverWorldlineSampleKSV2`, 160 bytes

| Offset | Bytes | Meaning |
|---:|---:|---|
| 0 | 128 | `ObserverStateV2` |
| 128 | 16 | `tau/M,T/M,proper-time weight/M,normalized weight` |
| 144 | 16 | row, sample, parallel-transport mode, flags |

V1 must remain byte-identical. A future implementation must allocate exactly
one typed schedule, never simultaneous V1 and V2 schedules. It must use a
specialized KS pipeline rather than a per-ray chart branch.

## Requirements before any rendered crossing claim

After this reference passes, separate reviewed tickets must still provide:

1. Swift construction and binary32 packing of the declared additive V2 ABI;
2. default-metallib readback of every schedule lane and digest;
3. a production KS observer launch that consumes V2 without a BL conversion;
4. a production KS null-ray integrator;
5. inside-observer backward-ray horizon-event ownership that does not
   misclassify the observer as captured;
6. a KS-consistent slow-light time contract, or an explicit fast-light-only
   limitation;
7. at least one external horizon-penetrating worldline/transport comparison
   in addition to node-level metric/RHS agreement;
8. performance evidence showing one contiguous schedule upload, no per-event
   command buffers, no render-loop diagnostic wait, and no V1 regression.

Until all applicable items pass, conference or paper material must describe
this work as a horizon-regular reference, not a production rendered
horizon-crossing observer.
