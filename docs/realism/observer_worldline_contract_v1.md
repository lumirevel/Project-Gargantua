# Observer Tetrad And Worldline Contract v1

This document defines `OBS-TETRAD-1` and `OBS-WORLDLINE-1`. It is the contract
for a physical observer in spacetime, not for tone mapping, lens flare, camera
profiles, or other presentation effects.

The observer has two distinct roles that must not be conflated:

1. the spacetime observer defines the event, four-velocity, rest frame, ray
   launch conditions, measured frequency, aberration, and elapsed proper time;
2. the optical/sensor interpreter consumes the radiance measured in that rest
   frame and applies aperture, shutter, sensor, RAW, and display transforms.

Observer motion belongs to the physical trace/transfer boundary. It may change
which null geodesic reaches a pixel and the measured frequency. It must never
change intrinsic source emissivity, density, temperature, or turbulence.

## Ticket Scope

| Ticket | Required result | Not included |
| --- | --- | --- |
| `OBS-TETRAD-1` | A normalized observer four-velocity and right-handed orthonormal camera rest tetrad at one observation event; unambiguous ray sign; invariant frequency measurement. | Time integration of a moving observer, sensor response, cinematic effects. |
| `OBS-WORLDLINE-1` | A proper-time-parameterized observer trajectory, transported camera tetrad, physical shutter sampling, and worldline/ray diagnostics. | Solving spacecraft dynamics from engines, changing the black-hole spin to mimic camera motion, source-model animation hacks. |

Neither ticket is complete when only a beauty image looks plausible.

## Authoritative Scene Parameters And Units

Each run must have one authoritative black-hole mass `M_BH` in kilograms and
one dimensionless Kerr spin

```text
chi = J c / (G M_BH^2),          -1 < chi < 1.
```

All subsystems derive their scales from that same value:

```text
r_g = G M_BH / c^2
t_g = G M_BH / c^3
r_s = 2 r_g
a   = chi r_g.
```

Geodesics, observer position, proper time, disk radii, source evolution,
shutter duration, and any conversion of GRMHD code units must use these scales.
A source model may remain dimensionless, but it must then be labeled
scale-free and may not make absolute time, flux, temperature, or camera-exposure
claims. Supplying a second mass for a visible-temperature model is invalid for
a scientific run unless it is explicitly a different object.

The canonical reference equations use geometrized units `G = c = M_BH = 1`,
metric signature `(-,+,+,+)`, and future-directed time orientation. SI input
and output are converted only at a named boundary. Every diagnostic must record:

- `M_BH`, `chi`, `r_g`, and `t_g`;
- coordinate chart and coordinate ordering;
- whether time is `t`, `ct`, or `t/t_g`;
- covariant/contravariant momentum convention;
- metric signature and tetrad-axis convention;
- affine-parameter and ray-time orientation.

No implementation may mix a meter-valued position with an `M = 1` metric
without an explicit conversion.

## Observer State

At camera proper time `tau`, the physical observer state is

```text
O(tau) = {
  x^mu(tau),
  u^mu(tau),
  a^mu(tau),
  e_(a)^mu(tau),
  chart,
  frame mode,
  attitude/transport mode
}.
```

The defining equations in geometrized units are

```text
dx^mu / d tau = u^mu
g_mu_nu u^mu u^nu = -1
u^mu is future directed
a^mu = D u^mu / d tau
g_mu_nu u^mu a^nu = 0.
```

In dimensional notation the normalization is `u . u = -c^2`. Euclidean
normalization of coordinate components is never a substitute for metric
normalization. An invalid or non-timelike requested state must be rejected and
diagnosed; it must not be silently projected to a convenient velocity.

If a user supplies coordinate three-velocity `dx^i/dt`, the future-directed
root for `u^t` must be solved from `u . u = -1`. If no timelike root exists, the
state is invalid. If a worldline is supplied as samples, its interpolation must
preserve time ordering and timelikeness and must report interpolation error.

## Required Observer Frame Modes

Every mode must emit the same `ObserverState` interface. Unsupported domains
must fail explicitly rather than fall back to another frame.

### Static Coordinate Observer

A static observer has constant spatial coordinates:

```text
u^mu = u^t (1, 0, 0, 0)
u^t  = 1 / sqrt(-g_tt).
```

This mode exists only where `g_tt < 0`. In Kerr it is invalid inside the
stationary-limit surface. A request there must not be replaced silently by a
ZAMO. A static observer is generally accelerated and its tetrad attitude still
requires a declared transport or pointing policy.

### ZAMO / Locally Non-Rotating Observer

For a stationary 3+1 metric with lapse `alpha` and shift `beta^i`, the ZAMO is
the unit normal to the constant-time slice:

```text
u_ZAMO^mu = (1/alpha, -beta^i/alpha).
```

For Boyer-Lindquist Kerr,

```text
omega = -g_tphi / g_phiphi
alpha = 1 / sqrt(-g^tt)
u_ZAMO^mu = (1/alpha, 0, 0, omega/alpha).
```

The mode is valid only where the chosen slice and tetrad are regular. `ZAMO`
does not mean static in Kerr: it rotates relative to infinity with angular
velocity `omega`.

### Circular Equatorial Geodesic Observer

For a stationary axisymmetric metric, a circular equatorial geodesic has

```text
u^mu = u^t (1, 0, 0, Omega)
u^t = 1 / sqrt(-(g_tt + 2 Omega g_tphi + Omega^2 g_phiphi)).
```

`Omega` must satisfy the radial geodesic equation:

```text
d_r g_tt + 2 Omega d_r g_tphi + Omega^2 d_r g_phiphi = 0.
```

The prograde/retrograde root is defined relative to the sign of `chi`, not by
silently taking `abs(chi)`. The implementation must report whether the orbit is
timelike, stable, unstable, or unavailable at the requested radius. A circular
coordinate path may be offered as an accelerated custom path, but it may not be
labeled geodesic when the geodesic equation is not satisfied.

### Freely Falling Observer

A free-fall observer is a timelike geodesic:

```text
a^mu = 0
d u^mu / d tau + Gamma^mu_(alpha beta) u^alpha u^beta = 0.
```

Initial data must be specified as an event plus either conserved quantities or
a subluminal three-velocity in a named local tetrad. Phrases such as "dropped
from rest" are incomplete without the radius and the frame in which rest is
defined. Horizon-penetrating trajectories require a horizon-regular chart;
Boyer-Lindquist coordinate-time divergence must not be reported as the
observer physically stopping.

### Custom Observer

A custom observer may be analytic or sampled, geodesic or accelerated. It must
provide, or allow the code to derive:

- `x^mu(tau)` and `u^mu(tau)` in a named chart;
- the interval of valid proper time;
- acceleration `a^mu` when non-geodesic;
- an attitude policy and any commanded angular velocity;
- continuity class and interpolation/error policy for sampled input.

Custom input is validated against `u . u = -1`, future direction, coordinate
domain, and subluminal local speed at every shutter sample. Automatic
renormalization larger than the declared numeric tolerance is a hard error.

## Camera Rest Tetrad

The camera tetrad is `e_(a)^mu`, where parenthesized indices are local Lorentz
indices. In geometrized units,

```text
e_(0)^mu = u^mu
g_mu_nu e_(a)^mu e_(b)^nu = eta_(a b)
eta_(a b) = diag(-1, +1, +1, +1).
```

The spatial axes are defined as:

- `e_(1)`: image right;
- `e_(2)`: image up;
- `e_(3)`: camera backward axis;
- `-e_(3)`: central optical direction from observer into the scene.

`{e_(1), e_(2), e_(3)}` must be right handed in the camera rest space. Image
row direction, pixel center convention, field-of-view definition, and roll
sign must be recorded. A coordinate-axis cross product may provide an initial
orientation hint, but the final frame must be orthonormalized with the spacetime
metric and must be checked at poles and chart boundaries.

Gram-Schmidt construction must not conceal a degenerate seed. Degeneracy,
handedness reversal, and large re-orthonormalization corrections are diagnostic
failures. Periodic re-orthonormalization during transport is allowed only as a
controlled numerical correction whose magnitude is recorded.

## Backward-Ray Sign Convention

Let `n_LOS^(i)` be the unit spatial direction from the observer into the scene.
For a pinhole sample with image-plane coordinates `(xi, eta)` and focal length
`f`,

```text
n_LOS^(i) = normalize(xi, eta, -f).
```

The physical photon arriving at the observer is future directed and propagates
opposite to `n_LOS`. With arbitrary positive local frequency scale `omega`,

```text
k^(a) = omega (1, -n_LOS^(i))       future-directed photon
k^mu  = e_(a)^mu k^(a).
```

A backward tracer that advances its integration variable from observer toward
the source uses the past-directed tangent

```text
q^mu = -k^mu
q^(a) = omega (-1, n_LOS^(i)).
```

The code must name whether the integrated state is `k` or `q`. Before any
frequency, energy, emissivity, or absorption contraction, the physical
future-directed `k = -q` must be used. Flipping only a spatial direction while
leaving time orientation implicit is forbidden.

At ray initialization the following must hold:

```text
k . k = 0
-k . u_obs > 0
q . q = 0
q . u_obs > 0.
```

The arbitrary positive scale must be fixed with the local observer energy,

```text
q_hat_mu = q_mu / (q . u_obs),
```

not with `E_infinity = q_t`. In a Kerr ergoregion the same valid local sky
contains positive, zero, and negative `E_infinity` rays. Their signed `q_t` and
`q_phi` must remain independent conserved components. `E_infinity = 0` is a
singularity only for an `L_z/E_infinity` representation, not for the null
geodesic. Until the production Hamiltonian carries those general constants,
the host must reject any observation event whose complete local sky is outside
the declared positive-`E_infinity` numerical domain. Such rejection is an
implementation-domain failure and must not be described as an invalid ZAMO or
an unphysical photon.

Finite-aperture rays use the same convention at the aperture event. Lens
sampling must be performed in the camera rest frame before transformation to
coordinates.

## Frequency, Doppler Factor, And Aberration

For a future-directed photon wave-vector `k`, an observer measures

```text
omega_measured = -k_mu u^mu
nu_measured = omega_measured / (2 pi).
```

The emitter-to-observer redshift factor is therefore

```text
g = nu_obs / nu_emit
  = (-k_mu u_obs^mu) / (-k_mu u_emit^mu)
  = (k_mu u_obs^mu) / (k_mu u_emit^mu).
```

Both numerator and denominator must come from the same physical photon and the
actual observer/emitter states. `g = 1`, a clamped positive value, or an
asymptotic numerator may not replace an invalid contraction. Invalid energy is
a classified failure with a diagnostic counter.

For a Kerr ZAMO, the local energy provides a useful scalar check:

```text
E_ZAMO = (E - omega L_z) / alpha,
E = -k_t.
```

For static Schwarzschild observers and a photon connecting radii `r_emit` and
`r_obs`,

```text
g = sqrt((1 - 2M/r_emit) / (1 - 2M/r_obs)).
```

Observer aberration is encoded by constructing rays in the observer tetrad. It
must not be approximated with an image-space warp or source-side brightness
multiplier. As a special-relativistic reference, if a photon has propagation
direction `ell` in an inertial frame and the new observer moves with velocity
`beta`,

```text
D = gamma (1 - beta . ell)
nu' = D nu

ell' = [ell + (((gamma - 1)(beta . ell)/|beta|^2) - gamma) beta] / D.
```

The `beta -> 0` limit is evaluated analytically, not by division by zero. This
formula is a mandatory flat-spacetime benchmark. Relativistic beaming in the
rendered radiance follows from aberration, solid-angle mapping, and the
invariant `I_nu / nu^3`; it is not a second artistic crescent control.

## Tetrad Transport And Apparent Rotation

Let

```text
a^mu = D u^mu / d tau.
```

A gyroscope-fixed camera spatial axis follows Fermi-Walker transport:

```text
D e_(i)^mu / d tau
  = (u^mu a_nu - a^mu u_nu) e_(i)^nu.
```

For a geodesic observer `a^mu = 0`, this reduces to parallel transport:

```text
D e_(i)^mu / d tau = 0.
```

An actively rotating camera may add a declared antisymmetric rest-frame angular
velocity `Omega_(i j)`. Its commanded rotation must be logged separately from
Fermi-Walker transport. The supported attitude labels are:

- `fermi-walker`: gyroscope-fixed, nonrotating local frame;
- `parallel`: valid alias only for a geodesic observer;
- `coordinate-locked`: actively rotates to remain aligned with coordinate axes;
- `look-at`: actively points at a named target worldline;
- `custom-attitude`: supplied orientation/angular-rate history.

`coordinate-locked` and `look-at` are useful camera controls, but they are not
inertial attitudes. Their relative angular velocity with respect to a
Fermi-Walker frame must be available as a diagnostic.

The black-hole spin `chi` is a scene invariant. Apparent rotation caused by
camera orbital motion, Kerr frame dragging, geodetic/Lense-Thirring precession,
or active camera attitude must emerge from `x^mu`, `u^mu`, tetrad transport,
and null propagation. It must never be implemented by changing `chi`, rotating
the intrinsic disk field in screen space, or applying a post-process swirl.

### Executable apparent-attitude diagnostic

`OBS-APPARENT-ROT-1` compares the transported camera triad `E_j` with a fresh
coordinate-seed triad `C_i` at the same event and with the same four-velocity:

```text
R_ij = g_mu_nu C_i^mu E_j^nu,       axes = [right, up, back].
```

The full row-major `R` is authoritative. It must be a proper `SO(3)` matrix.
Its principal angle lies in `[0,pi]`; it is not an accumulated precession
counter. The reference triad is a declared gauge, so `R` is attitude holonomy
relative to that gauge, not a statement that the Kerr spacetime or black hole
has physically rotated.

Screen roll is the residual twist after the unique shortest rotation carrying
reference `back` to transported `back`. Near the antipodal direction that
shortest rotation is non-unique and ill-conditioned. Production therefore
exports no roll unless the chordal separation from the antipode exceeds both
`1e-8` and `32` times the event-local attitude-error estimate. A defined roll
also carries a first-order numerical-conditioning estimate. Undefined values
remain JSON `null` with a reason; they are never replaced by zero.

For an equatorial observation event, the disk `+z` normal is declared as
`-partial_theta`. Its screen position angle is

```text
atan2(n_screen . right, n_screen . up).
```

It is exported only when the screen-projection norm exceeds `32` times the
same event-local error estimate. This normal is not silently re-labelled as a
signed Kerr spin vector when `chi < 0`.

Every full-readback event records separately:

- RK4 step-halving local-tetrad error;
- binary64-to-packed-binary32 rest-space attitude error;
- their event-local maximum used for conditioning;
- the matrix and every derived angle/uncertainty/undefined reason.

Normal render metadata retains only a bounded, proper-time-ordered summary and
extrema checkpoints. Full events are validation-only, limited to 8,192 events,
and guarded by an independent 32 MiB serialized-JSON hard limit. These fields
are host-only: they do not enter `PackedParams`, the observer Metal ABI, ray
launch, source terms, radiance, or presentation.

Polarization basis transport is a separate null-geodesic parallel-transport
problem. A transported camera tetrad does not by itself validate polarized
radiative transfer.

## Physical Shutter Integration

Shutter open and close times are specified in observer proper seconds. For a
global shutter,

```text
Delta tau = tau_close - tau_open.
```

For every shutter sample, the renderer must evaluate the worldline and frame at
that sample:

```text
x_obs(tau_s), u_obs(tau_s), e_(a)(tau_s).
```

It must then initialize and trace that sample's rays. A radiance average is

```text
<I_nu> = [integral I_nu(tau) w(tau) d tau]
         / [integral w(tau) d tau].
```

The denominator must be positive. A sensor electron count instead uses the
un-normalized arrival integral together with aperture throughput, photon
energy, transmission, and quantum efficiency. The RAW/sensor layer owns that
conversion; the spacetime observer layer owns the proper-time sample events and
measured radiance.

Required rules:

- use `dt/dtau = u^t`; coordinate time is not interchangeable with proper time;
- re-evaluate observer position, velocity, tetrad, ray, and `g` per sample;
- integrate linear spectral radiance or photon counts before tone mapping;
- declare global versus rolling shutter and the row-time convention;
- declare fast-light versus slow-light source evolution;
- in slow-light mode, evaluate the source at the geodesic emission event;
- in fast-light mode, record the frozen source time and approximation;
- converge the shutter quadrature by increasing sample count;
- make `Delta tau -> 0` agree with the instantaneous camera.

Advecting only a procedural disk pattern while holding the observer fixed is a
source-time effect, not camera motion blur. Subpixel TAA is a sampling method,
not shutter integration. Neither may be labeled observer-worldline physics.

## Terminal Ray States

Every traced ray must retain a terminal state. The minimum stable enumeration
is:

```text
source_surface_hit
escaped_to_boundary
horizon_crossed
optically_terminated
max_steps_or_affine_limit
chart_or_metric_domain_failure
nonfinite_state
invariant_tolerance_failure
invalid_observer_or_tetrad
source_time_out_of_range
```

Volume emission interactions may precede the terminal state and should be
recorded separately. Passing through the equatorial plane inside the disk inner
edge is not horizon capture. `escaped`, `captured`, `invalid`, and `black/no
emission` must not collapse to one miss value.

Horizon crossing uses a chart-appropriate event test and interpolation, not a
disk-radius proxy. Escape requires a declared boundary plus outward radial
motion. Maximum-step termination is a convergence failure unless the reference
case explicitly defines it as acceptable.

For a normal production render, terminal accounting is over actual ray calls,
not output pixels: finite-aperture, supersampling, ray-bundle, shutter, and TAA
subrays are counted individually. A run succeeds only when every such ray ends
in a declared physical hit, horizon capture, escape, or separately contracted
optical termination. Unset, invalid, budget, adaptive-reject, unknown, or
schedule failures abort the complete scientific render. Compose/background
logic may visualize physical misses only after that accounting; it may not turn
an invalid trace into a plausible black pixel. A terminal diagnostic render is
the sole explicit exception and must label itself non-promotable.

## Required Diagnostics

Each validation run must write machine-readable scalar diagnostics and, where
applicable, per-pixel maps for:

- observer mode, attitude mode, chart, `tau`, `x^mu`, `u^mu`, and `a^mu`;
- `u . u + 1`, future-direction check, and local three-speed;
- the tetrad Gram matrix and handedness;
- Fermi-Walker/parallel-transport residual and re-orthonormalization correction;
- `-k . u_obs`, `-k . u_emit`, and unclamped `g`;
- initial and maximum normalized null residual;
- `E`, `L_z`, Carter `Q` where defined, and their drift;
- ray terminal-state map and state counts;
- affine length, integration steps, rejection count, and error estimate;
- shutter sample times/weights, proper-to-coordinate-time mapping, and
  convergence delta;
- camera attitude relative to the coordinate frame and to a Fermi-Walker frame;
- external-reference identity, version/commit, inputs, and convention mapping.

The recommended dimensionless null residual is

```text
R_k = |k . k| / max((-k . u_obs)^2, epsilon).
```

Diagnostics must remain available before presentation. Invalid rays must be
visible in a dedicated map rather than painted as attractive background.

## ABI And Implementation Staging

Observer support is an additive contract change and must be staged to avoid a
broad `PackedParams` regression.

### Stage 0: Reference Model, No GPU ABI Change

- implement frame/worldline equations in a double-precision reference harness;
- serialize `ObserverState` and diagnostics to JSON;
- establish analytic cases and convention tests;
- retain current rendering only as a labeled legacy-static adapter.

The current internal Stage-0 scalar harness is:

```bash
python3 scripts/validate_observer_scalar_reference.py
```

It writes
`/private/tmp/bh_observer_scalar_reference/observer_scalar_reference_metrics.json`
and checks signed-spin Kerr BL static/ZAMO/circular observers, right-handed
metric tetrads, an explicit regular exact-axis limit patch, local Lorentz
frequency/aberration, `q=-k`, and analytic flat-space Fermi-Walker/Thomas
cases. This is an independent binary64 equation reference only. It does not
exercise the Swift/Metal renderer, integrate a production worldline, or count
as the required external Gyoto/grtrans/Blacklight agreement.

`OBS-WORLDLINE-REF-1` adds a separate worldline-specific Stage-0 gate:

```bash
python3 scripts/validate_observer_worldline_reference.py
```

It writes
`/private/tmp/bh_observer_worldline_reference/observer_worldline_reference_metrics.json`.
The binary64 reference evaluates analytic Minkowski inertial, Rindler, and
uniform-circular paths; Schwarzschild static and circular-geodesic paths; a
unit-energy radial freefall continued through `r=2M` in horizon-regular
ingoing Eddington-Finkelstein coordinates; and signed-spin Kerr BL static,
ZAMO, and both circular-geodesic roots. It checks
`dx^mu/dtau=u^mu`, `u.u=-1`, `a^mu=D u^mu/dtau`, `u.a=0`, ZAMO
`u_phi=0`, the signed Kerr circular-root equation, and the exact
Schwarzschild/Kerr-`a=0` metric and connection limit. Camera axes are evolved
without numerical re-orthonormalization using parallel transport for
geodesics and Fermi-Walker transport for accelerated paths.

The transport gate includes exact Rindler Fermi-Walker motion, the flat-space
Thomas angle `-2 pi (gamma-1)`, and the Schwarzschild circular-orbit holonomy
`s 2 pi [1-sqrt(1-3M/r)]`. Kerr transport is gated by covariant acceleration,
Gram/orthogonality preservation, signed prograde/retrograde behavior, and
three-level RK4 refinement. It deliberately does not identify that combined
Kerr holonomy with a standalone, gauge-independent "Lense-Thirring angle";
that named observable requires a frozen definition and independent external
worldline comparison.

The same reference schedules global and row-offset rolling-shutter events in
observer proper time, verifies `dt/dtau=u^t`, re-evaluates an analytic moving
observer Doppler contraction at every event, checks midpoint-quadrature
convergence, and makes the zero-duration limit equal the instantaneous event.
It also rejects invalid spin/chart/static/superluminal/shutter and sampled-path
inputs without automatic repair. This remains scalar-only evidence: it does
not upload a production worldline, retrace Metal rays per shutter event,
evaluate a slow-light source, or execute an external code.

A separate scoped external event-level check is available when the pinned
Gyoto library build is present under `/private/tmp`:

```bash
python3 scripts/benchmark_observer_gyoto.py
```

It links a generated harness to the unmodified pinned Gyoto `KerrBL` object
and public metric/worldline API, then compares finite static, ZAMO, and signed
circular observer events, the explicitly mapped screen tetrad, local null
initial conditions, frequency, and `E/L_z/Q`. It is not a Gyoto trajectory,
terminal-state, transported-worldline, CLI-image, or production-Metal test.
The current macOS artifact is a library-only Apple Clang build; Gyoto's own
installation guide discourages Clang/LLVM, so this evidence remains scoped
until repeated with its supported coherent compiler/dependency stack.

### Stage 1: Versioned Single-Event Observer Buffer

- add a separate, versioned `ObserverStateV1` buffer rather than reusing disk,
  motion-blur, or presentation fields;
- include semantic fields for chart/mode/flags, normalized event, four-velocity,
  tetrad, proper time, and authoritative mass/spin identifiers;
- include `version` and `byteSize` and validate Swift/Metal size, offset,
  alignment, and round-trip serialization;
- construct all primary rays from this buffer;
- keep an explicit legacy adapter that synthesizes the old static/ZAMO state.

The exact packed layout is an implementation ticket. This contract fixes field
meaning, not byte offsets.

The scoped production Stage-1 implementation now uses a separate 128-byte,
16-byte-aligned `ObserverStateV1` at Metal buffer index 4. It carries
`{version, byteSize, mode, flags}`, one BL event, normalized future-directed
`u^mu`, the right/up/back rest-frame triad, authoritative mass/spin scales, and
normalization diagnostics. The CLI exposes `legacy`, `static`, `zamo`, signed
`circular-prograde`/`circular-retrograde`, and `custom-boost` modes. Custom
boost components are named in the local `(e_r,e_theta,e_phi)` frame and must
satisfy `|beta|<1`; invalid static, circular, boost, and chart domains are hard
errors rather than repaired rays.

The packed scale tuple is `(M_BH/M_sun, chi, r_g[m], t_g[s])`. Kilograms remain
the authoritative host/metadata input, while solar-mass normalization prevents
the binary32 GPU payload from overflowing for supermassive black holes.

The production integration gate is:

```bash
python3 scripts/validate_production_observer_tetrad.py
```

It executes the Release Swift host and actual Metal initializer, reads an
opt-in 64-byte raw ray-initialization record, and compares every pixel with the
binary64 Stage-0 equations. It also proves that the legacy adapters are
byte-identical to explicit Schwarzschild-static and Kerr-ZAMO modes. This
validator remains single-event evidence; the separate production worldline
validators below own Stage-2, scoped fast-light Stage-3, and the narrow
`OBS-SLOWLIGHT-TIME-1` evidence.

### Stage 2: Worldline And Attitude Sampling

- generate worldline/tetrad samples in double precision or with an equivalently
  validated integrator;
- upload a bounded sample buffer or evaluate an analytic worldline on GPU;
- batch shutter samples without per-sample CPU-GPU synchronization;
- record interpolation and float-packing error against the double reference.

The scoped production implementation now generates analytic static, signed
circular, exterior-Boyer-Lindquist freefall, and accelerated worldlines in
binary64 on the host. It evolves the camera triad with RK4 parallel transport
for geodesics and Fermi-Walker transport for accelerated paths, without
re-orthonormalizing away error. A second integration at half the transport step
is generated before upload; the local tetrad disagreement must remain below
`2e-6` or construction fails. The refined samples are packed into one bounded
schedule (`ObserverWorldlineHeaderV1` at Metal buffer 6 and 160-byte
`ObserverWorldlineSampleV1` records at buffer 7), with a hard 256 MiB schedule
ceiling and no render-loop CPU/GPU synchronization.

### Stage 3: Shutter And Slow-Light Integration

- trace each quadrature sample from its own observation event;
- keep source time and observer time distinct;
- accumulate linear radiance or sensor photons in the owning layer;
- preserve terminal-state and invariant diagnostics per sample or by worst case.

The fast-light subset and one narrow slow-light time-plumbing subset are
implemented. Global and row-offset rolling shutters use midpoint events in
observer proper time, and a zero-duration shutter collapses to exactly one
event. Every event reconstructs its own event, four-velocity, transported
tetrad, primary ray, redshift, and terminal class; linear observer-frame
radiance is averaged only after tracing. Production v1 admits only the
observer-independent physical FC0 analytic Page-Thorne thin surface with
background off.

`OBS-SLOWLIGHT-TIME-1` keeps the past-directed `q=-k` integration sign. For a
disk hit it defines, in authoritative `M` units,

```text
Delta t_ray/M = CollisionInfo.ct / (0.5 Params.rs)
t_emit/M      = t_obs/M + Delta t_ray/M.
```

`CollisionInfo.ct` is signed `c Delta t` and is negative for an ordinary past
emission event. Taking its absolute value is forbidden. A non-finite time
conversion makes the ray terminal-invalid; it is not replaced with fast light
or `g=1`. `--observer-source-timing fast-light|slow-light` sets exactly one
timing flag. With the stationary Page-Thorne source, the slow-light path
performs no source arithmetic and must be byte-identical to fast light.
Metadata therefore keeps `observerSourceFrozenAcrossShutter=true` in both
stationary modes.

The hidden `--observer-slow-light-periodic-fixture` is validation-only. It
multiplies the local source amplitude by the spatially uniform, non-heating
clock

```text
A(t) = 1 - epsilon/2 [1 - cos(2 pi (t-t0)/period)]
epsilon=0.08, period=32M, t0=0,       0.92 <= A <= 1.
```

It contains no radius, azimuth, shear, eddy, morphology, observer direction,
or temperature term. Only this fixture may set
`observerDynamicSourceSlowLightExercised=true` and
`observerSourceFrozenAcrossShutter=false`; it is not a physical accretion-disk
variability model and cannot support a scientific source-evolution claim.
Disk atlases/HDF5 stacks, returning radiation, volume/GRMHD sources, ray
bundles, TAA, warm serve, and presentation-driven source profiles remain
rejected or outside this route.

The CLI inputs `--observer-start-proper-seconds`,
`--observer-shutter-proper-seconds`, and
`--observer-row-delay-proper-seconds` are SI proper seconds. The host divides
them by the authoritative `t_g=GM/c^3` exactly once when constructing the
schedule. `--observer-transport-step-m` alone is a dimensionless
`Delta-tau/M` integration step; `--observer-worldline-omega` is in `1/M`.

The GPU records a complete terminal ledger for disk hit, horizon capture,
outer escape, unset, invalid state, step limit, adaptive-reject limit, and
malformed schedule. The host requires exactly `width * height * N` accepted
terminals and zero failure terminals. Optional readback digests every uploaded
event and records the full schedule SHA-256; optional raw output writes one
observer-frame `float32x4` radiance record per pixel. Warm `--serve` is rejected
because changing a camera without rebuilding and re-uploading the entire
schedule would serve stale worldline state.

An optional validation-only per-ray record is enabled by
`--observer-slow-light-readback <path>`. It is separate from `PackedParams`,
`CollisionInfo`, and all stable observer buffers. Schema
`observerSlowLightRayReadbackV1` is little-endian, 48-byte stride, and
16-byte-aligned:

```text
float4 timing = (t_obs/M, signed Delta t_ray/M, t_emit/M, fixtureGain)
float4 hit    = (r_emit/M, theta_emit, phi_emit, g)
uint4 indices = (pixelX, pixelY, shutterSample, terminalStatus).
```

Source lanes are valid only for a terminal disk hit; every non-source record
has exact-zero time/hit lanes and unit gain. The raw file is SHA-256-bound by a
versioned JSON sidecar containing the coordinate-time unit, `t_g` in seconds,
product-pair hashes, equation/sign convention, terminal counts, and extrema.
The host caps it at 256 MiB, validates every record before publication, and
removes any previous raw/sidecar pair when the render starts. A new pair is
published atomically only after the complete trace ledger and compose path
succeed, so a failed render cannot leave a stale timing artifact.

The production integration gate is:

```bash
python3 scripts/validate_production_observer_worldline.py \
  --no-build \
  --binary /private/tmp/BlackholeDD_worldline_finish/Build/Products/Release/Blackhole \
  --out-dir /private/tmp/bh_production_observer_worldline_final
```

Its scoped evidence includes global and rolling schedule upload, all-event GPU
digest equality, zero-duration behavior, fail-closed terminal injection,
warm-serve/profile rejection, signed Kerr far-view cases, and raw-radiance
`N=4/8/16` refinement. An earlier pre-choke run recorded `0.03911` finest
normalized RMSE and exposed that the nominal physical profile was still
consuming procedural flow noise and `rec.ct`; that `3.911%` result remains
documented at `/private/tmp/bh_production_observer_worldline_check` but is not
promotion evidence. The strict FC0 choke now returns comoving body radiance
before all procedural cloud/noise/path inputs. The final run changes
`diskFlowTime` from `0` to `123.456` and obtains byte-identical raw radiance,
then records a `4->8` to `8->16` error ratio of `9.5597` and finest normalized
RMSE `3.72685e-5`. Sharp disk/horizon/escape boundaries still preclude a
general smooth second-order-image claim. The validator reports `PASS-SCOPED`
while full scientific promotion remains false.

The narrow slow-light timing gate is:

```bash
python3 scripts/validate_observer_slow_light_time.py \
  --binary /private/tmp/BlackholeDD_slowlight_impl/Build/Products/Release/Blackhole
```

It writes
`/private/tmp/bh_observer_slow_light_time/observer_slow_light_time_validation.json`.
The gate requires stationary fast/slow and readback-off/on raw radiance and PNG
outputs to be byte-identical, exact terminal-ledger equality, exactly one
fast/slow flag, signed negative ray delays, `t_emit=t_obs+Delta t_ray` closure,
48-byte/16-byte record ABI, raw/sidecar SHA binding, validation-clock gain
agreement, and zero non-source byte changes. It also injects a failed trace to
prove stale readback removal and checks that fast-light fixture/readback and
slow-light returning radiation fail closed. The result is `PASS-SCOPED`; it
does not promote general slow-light radiative transfer or the full renderer.

The same gate now compares all 72 packed rolling-shutter events against the
independent complex-step binary64 oracle in
`validate_observer_worldline_reference.py`. Maximum absolute component errors
are `4.38e-8` for `x^mu`, `2.01e-8` for `u^mu`, `2.17e-19` for `a^mu`, and
`3.07e-8` for the mapped transported tetrad. GPU digests prove those same
packed events are bound to the Metal schedule; the acceleration is retained in
the audit sidecar because ray launch does not consume it directly.

The audit ledger is carried in metadata rather than inferred from the PNG.
Authoritative keys are `observerAcquisitionEndSeconds`,
`observerWorldlineTransportValidationSteps`,
`observerWorldlineTransportRefinementMax`,
`observerWorldlineTransportScheme`, `observerSourceFrozenAcrossShutter`,
`observerWorldlineTerminalCounts`,
`observerWorldlineTerminalLedgerComplete`,
`observerWorldlineWarmServeAllowed`, `observerWorldlineRawRadiancePath`, and
`observerWorldlineRawRadianceEncoding`. Strict thin metadata also declares
`gFactorEncoding=unclamped_invariant_eobs_over_eemit_v1`; positive finite `g`
is never clipped to a legacy display interval. `mu_emit` above one by no more
than 16 binary32 ULP at unity is projected to one only with its exact correction
recorded in `v_disk.w`/the spectral HDF5 ledger; a larger violation is
terminal-invalid. The readback JSON
additionally records every event's `x,u,a,tetrad`, timing and indices,
`allEventDigestsCompared`, `scheduleSHA256`, and coarse/refined transport
counts.

### Stage 4: Promotion And Legacy Retirement

- make a named observer mode mandatory in scientific runs;
- reject ambiguous combinations instead of guessing a frame;
- retain legacy camera position/roll behavior only under an explicit legacy
  label;
- remove the legacy adapter from conference/paper validation matrices.

No stage may change source emissivity or presentation settings to hide an
observer failure. Any buffer change requires ABI validation, low-resolution
smoke renders, memory accounting, and render-time comparison.

## Numerical Exit Gates

Thresholds below are promotion ceilings for the canonical validation matrix,
not permission to tune until a preferred image passes. A case may set tighter
thresholds. Any looser threshold requires a written error budget and cannot be
called conference-grade until independently reviewed.

| Quantity | Double reference target | Production GPU target |
| --- | ---: | ---: |
| `|u . u + 1|` | `<= 1e-11` | `<= 2e-5` |
| max tetrad Gram error | `<= 1e-11` | `<= 2e-5` |
| initialized `R_k` | `<= 1e-12` | `<= 2e-5` |
| max canonical-ray `R_k` | `<= 1e-9` | `<= 1e-4` |
| analytic-vs-contracted `g` relative error | `<= 1e-10` | `<= 5e-5` |
| transported-frame orthogonality error | `<= 1e-10` | `<= 5e-5` |
| flat-space aberration direction error | `<= 1e-10 rad` | `<= 1e-5 rad` |

In addition:

- canonical cases have zero invalid observer/tetrad initializations;
- all valid future-directed frequencies are positive without clamping;
- halving the worldline/ray step shows the expected convergence order and the
  final change lies inside the declared error budget;
- Kerr `chi = 0` and Schwarzschild agree for the same physical event, tetrad,
  local ray, and source within the production error budget;
- horizon, escape, and invalid classifications are stable under step halving;
- shutter results converge for `N`, `2N`, and `4N` samples;
- zero-duration shutter output matches the instantaneous result;
- scientific raw radiance is unchanged when only downstream camera/cinematic
  controls are toggled.

Image similarity alone is not an invariant gate. Scalar ray endpoints,
frequencies, constants, terminal states, and convergence must pass first.

## Analytic And External Benchmark Matrix

The minimum analytic matrix is:

| Case | Required checks |
| --- | --- |
| Minkowski static camera | orthonormal frame, straight null rays, `g = 1`, constant frame |
| Minkowski boosted camera | exact Doppler and aberration formulas over several directions and speeds |
| Minkowski accelerated camera | Fermi-Walker transport, no spurious roll, declared Thomas rotation when applicable |
| Schwarzschild static observers | analytic gravitational redshift and `g_tt` domain |
| Schwarzschild circular geodesic | `Omega`, `u . u`, conserved energy/angular momentum, geodetic precession |
| Schwarzschild radial free fall | timelike normalization, conserved energy, horizon-regular continuation |
| Kerr `chi = 0` | equality with Schwarzschild for observer, tetrad, rays, and `g` |
| Kerr ZAMO | lapse, frame-dragging angular velocity, local energy `(E - omega L_z)/alpha` |
| Kerr prograde/retrograde circular observers | signed-spin roots, normalization, domain/stability labels |
| Moving-camera shutter | proper-time scheduling and `N/2N/4N` radiance convergence |

External comparison follows `10_reference_validation_protocol.md` and must use
public, independently implemented code. Before a conference-grade claim:

1. compare the same observer events, tetrads, local screen rays, terminal
   classes, and redshift factors against at least two independent reference
   families where the feature exists;
2. use at least one of `grtrans` or `Blacklight` for unpolarized Kerr
   ray/observer comparisons;
3. use `ipole` or `grtrans` when a transported polarization screen basis is
   later claimed;
4. optionally use RAPTOR or Odyssey as an additional time-dependent/GPU
   cross-check, but not as the sole authority;
5. pin code version/commit, compiler, scene file, coordinates, units, screen
   convention, and tolerance in a reproducible manifest.

Comparison must be made in invariant or explicitly transformed quantities.
Matching PNGs with different screen, exposure, source, or coordinate
conventions is not a benchmark. At least these data must be compared:

- observer `x^mu`, `u^mu`, and tetrad Gram matrix;
- initial photon momentum transformed from the same local direction;
- `E`, `L_z`, and Carter `Q` where available;
- source/horizon/escape event and endpoint;
- `-k . u_obs`, `-k . u_emit`, and `g`;
- critical impact parameters or curve locations for vacuum cases;
- step/refinement convergence on both implementations.

A disagreement must remain visible as a failed or qualified case. Reference
outputs, generated images, and large datasets stay outside the repository; the
small manifest, scripts, hashes, and scalar reports are reviewable artifacts.

## Ticket Exit Criteria

`OBS-TETRAD-1` is complete only when:

- one authoritative `M_BH` and unit conversion feeds the observer and metric;
- static, ZAMO, circular-geodesic, freefall-initial-state, and custom-state
  constructors enforce their domains and normalize with the metric;
- the camera tetrad and backward-ray sign convention are implemented once and
  used by all scientific metric routes;
- Doppler/aberration and `g` pass analytic contraction tests;
- exact-pole and near-pole frames are finite, nondegenerate, and continuous;
- the versioned single-event ABI and diagnostic sidecar pass layout tests;
- Schwarzschild/Kerr-`chi=0` and at least one external Kerr comparison pass.

`OBS-WORLDLINE-1` is complete only when:

- `x^mu(tau)`, `u^mu(tau)`, and `a^mu(tau)` pass normalization, domain, and
  convergence gates for circular, freefall, and custom paths;
- Fermi-Walker transport and geodesic parallel transport pass analytic
  precession/flat-space tests;
- coordinate-locked/look-at rotation is separated from inertial transport;
- physical shutter sampling follows observer proper time and converges;
- fast-light/slow-light source timing is explicit;
- terminal states and invariant failures are separately observable;
- two independent external reference families pass the agreed scalar matrix;
- the render-time and memory cost is recorded and no render-loop CPU-GPU
  synchronization regression is introduced.

## Current Baseline Claim Boundary

The production renderer now carries the separate `ObserverStateV1` described
above. Its host-side constructor uses binary64 Kerr metric normalization, and
all scientific surface, volume, ray-bundle, and direct-HDR primary rays start
from the same packed single-event rest tetrad with
`q^(a)=(-1,n_LOS)`. The actual observer numerator `q.u_obs/E` is threaded into
Kerr transfer. In the Schwarzschild spherical-plane route, the same contraction
and its affine rescaling are retained so radial and polar custom boosts are not
discarded. Default behavior remains an explicit adapter: Schwarzschild uses a
static observer and nonzero-spin Kerr uses a ZAMO.

`scripts/validate_production_observer_tetrad.py` currently passes ten
production cases covering the two legacy adapters, explicit static/ZAMO,
signed circular observers, custom radial/polar/azimuthal boosts, and an
`M_BH=1e40 kg` finite-ABI scale case. The
recorded maximum binary64-to-Metal discrepancies are about `3.0e-6` for the
normalized Kerr launch constants, `3.2e-7` relative for the observer-energy
ratio, and `1.6e-7` for the packed tetrad Gram matrix. The hard-domain tests
reject an ergoregion static observer, a non-equatorial circular observer, a
superluminal boost, and boost options attached to a non-custom mode.

`GEO-SIGN-1` has since closed the narrower backward-ray orientation ambiguity
for those production routes. The integrated state is explicitly the
past-directed `q=-k`: Schwarzschild launches `q^(hat a)=(-1,n_LOS)`, while the
Kerr Hamiltonian stores `q_t/E=+1`, `q_phi/E=-lambda`, `q_r/E`, and
`q_theta/E`, with `lambda=L_z/E` belonging to the physical future-directed
photon. Redshift and transfer contractions reconstruct `k=-q` first. The same
initializer is used by thin-surface, thick/volume, and ray-bundle paths.
`scripts/validate_backward_ray_sign_convention.py` checks this convention on a
signed-spin finite-radius ZAMO grid against pinned SIM5 event momenta and with
an independent double-precision Hamiltonian path/invariant harness. This closes
the sign-convention defect only: SIM5 is not yet compared to production Metal
trajectory endpoints, and production per-step `E/L_z/Q` telemetry is still
required before the broader geodesic claim can be promoted.

The geometry and visible source now share the same `--bh-mass` value. The
Schwarzschild affine step is converted from geometrized `M` units with
`t_g = GM/c^3`; `scripts/validate_black_hole_mass_scaling.py` preserves the
same hit mask and raw redshift map from stellar to supermassive mass scales.
This closes the duplicate-mass plumbing defect, but it does not by itself
validate an absolute disk spectrum or a moving observer clock.

The legacy motion-blur/TAA controls still average an advected source pattern or
jitter a fixed screen and must not be relabeled as observer motion. In contrast,
the explicit `--observer-worldline` route now integrates a camera trajectory
and transported attitude in proper time and retraces primary rays at every
global/rolling shutter event. It is intentionally a separate direct-radiance
path, and nested legacy motion blur is rejected.

The current implementation may therefore claim, only for its admitted
physical FC0 analytic thin-surface scenes:

- the tested single-event static, ZAMO, signed-circular, and custom-local-boost
  ray initialization and invariant observer-energy contraction;
- binary64 worldline and parallel/Fermi-Walker attitude sampling with a
  built-in step-halving gate;
- fast-light proper-time global and rolling shutter retracing, complete terminal
  accounting, schedule readback, and raw observer-frame radiance output;
- signed `t_emit=t_obs+Delta t_ray` slow-light timing for primary disk hits,
  with stationary Page-Thorne fast/slow byte identity and versioned
  validation-only per-ray timing readback;
- a spatially uniform periodic validation clock that proves the retarded-time
  path without adding heating, morphology, or a physical variability claim;
- scoped far-view signed Kerr `chi=+-0.5` renders with no failure terminals.

The `chi=0.9`, 45-degree case is not a hidden physics failure. The cheap
`maxSteps=3200`, `h=0.01`, `kerrTol=1e-5` preview configuration is rejected by
the terminal ledger. Re-running the identical 32x18, four-sample worldline at
`maxSteps=6400`, `kerrTol=1e-4` with `h=0.02` and `h/2=0.01` produces zero
adaptive failures in both runs, identical terminal ledgers
(`662` disk, `608` capture, `1034` escape). The pre-choke raw-radiance NRMSE
was `0.01558`; after removing procedural path-dependent
brightness, the final raw-radiance NRMSE is `1.09563e-4`. This is a scoped
converged-configuration pass, not permission to loosen the
declared Kerr tolerance or to promote arbitrary high-spin views.

It must not yet claim:

- general slow-light source evolution, dynamic disk morphology, or
  source/observer retardation beyond the admitted uniform validation clock;
- retarded atlas/HDF5, returning-radiation multi-bounce, volumetric, or GRMHD
  radiative transfer;
- horizon-regular production freefall through `r=r_+`;
- worldline shutter support for volume, GRMHD, returning-radiation, ray-bundle,
  physical sky, or observer-dependent visible-surrogate sources;
- a standalone gauge-independent Lense-Thirring image angle;
- conference-grade observer/worldline agreement with external GRRT codes.

The required two independent transported-worldline reference families are now
present for the scoped circular corpus. Pinned Gyoto supplies geodesic
worldline plus parallel-transport family `1/2`; pinned Motion4D commit
`77c9b0787ef9bfeffbba144e57e6c2a45e2c99c7` supplies family `2/2` through its
native `GeodesicRK4::nextStepPar`, `FermiWalker::nextStepWL`, and
`FermiWalker::get_a_tau` entry points. The Motion4D comparison covers
Schwarzschild circular parallel transport, Schwarzschild accelerated-circular
Fermi-Walker transport, signed-Kerr `a=+/-0.7` circular parallel transport,
and Kerr `a=+0.7` accelerated-circular Fermi-Walker transport at identical
production proper times. Its maximum production differences are
`4.3711e-8` in event coordinates, `2.1144e-8` in four-velocity,
`1.3764e-10` in four-acceleration, and `3.1075e-8` in transported attitude;
the external tetrad Gram residual is at most `3.7748e-15`. Evidence is
`/private/tmp/bh_observer_motion4d_20260720_v1/observer_worldline_motion4d_benchmark.json`,
SHA-256
`a9966b7bc777d2fb2056b617234e09b9dc14edb231cd75cd173e35e44b840768`.

This closes only the external-family-count requirement for the named circular
and accelerated-circular schedules. Horizon-regular production freefall,
general dynamic slow-light radiative transfer,
volume/GRMHD/ray-bundle shutter semantics, and the exact-coplanar transfer
prescription remain absent. The narrow signed emission-time path above does not
close those gaps. Broad `OBS-WORLDLINE-1` scientific promotion therefore
remains false even though scoped fast-light and `OBS-SLOWLIGHT-TIME-1` paths
are executable and fail closed.
