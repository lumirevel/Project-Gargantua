# Cartesian Kerr--Schild Thin-Event Certificate v1

Status: the full horizon/escape/razor-thin-disk `KS-GEO-4A0` contract remains
validation-only.  The current source also contains a narrower, default-off
renderer-integrated horizon/escape subset.  Neither scope permits scientific
promotion.

## Bound predecessor

This contract extends, but does not alter, the radial-only exact-reference
contract:

- `docs/realism/kerr_ks_hermite_event_contract_v1.md`
- frozen SHA-256:
  `65b531b0115971cf7c860c6ab6ddf54dd5ef7cc1fdb2465bcc9f099a406d847d`
- bound validator:
  `scripts/validate_kerr_ks_hermite_earliest_event.py`
- frozen validator SHA-256:
  `839b0ba5b6859fb8bb0e26120e4663034260e61fa371c156b853b6af276025f7`

The predecessor continues to certify exact-rational fixed-radius roots of its
declared rational corpus.  This v1 exact reference likewise reasons over the
exact rational values declared by its fixtures.  The actual-Metal corpus is a
separate question: its oracle is formed from the exact rational values of the
binary32 bit patterns that are actually uploaded.  No binary64 computation is
accepted as evidence for a binary32 Metal enclosure.  This v1 adds that
binary32 enclosure and a razor-thin disk event.  A report must bind both
predecessor hashes and fail if either changes.

## Scope

One already accepted, unprojected Cartesian ingoing Kerr--Schild DP5(4)
parent step is considered.  The declared position interpolant is

\[
X_i(s)=h_{00}(s)X_{i,0}+h_{10}(s)m_{i,0}
      +h_{01}(s)X_{i,1}+h_{11}(s)m_{i,1},\qquad s\in[0,1],
\]

with \(m_i=h\,dX_i/d\lambda\).  The exact inputs to the Metal certificate are
the represented binary32 endpoint and tangent values.  The certificate is for
this cubic position interpolant, not for the unknown continuum geodesic.

The candidate surfaces are:

1. the declared horizon/excision radius;
2. the declared outer escape radius;
3. every simple root of the equatorial plane polynomial \(z(s)=0\) whose
   complete certified root bracket lies strictly inside the emitting annulus.

For a fixed Kerr radius \(R\),

\[
F_R=R^4+a^2R^2-R^2(x^2+y^2+z^2)-a^2z^2.
\]

Substitution of the cubic position interpolant has degree at most six.
The disk polynomial has degree at most three.  Cylindrical radius
\(\sqrt{x^2+y^2}\), spherical radius, a linear chord, and raw Cartesian-KS
azimuth are forbidden substitutes for the invariant Kerr radius and chart
bridge.

## Current renderer-integrated radial subset

The opt-in `cartesian-ks-candidate` primary-ray path now calls the same
certificate core for terminal radial events.  The normal renderer default
remains the legacy integrator.  This integration is intentionally narrower
than the full contract:

- only the horizon and outer-escape surfaces are enabled;
- it is a source-free terminal-map candidate and does not certify a disk,
  finite-thickness, or volume-source event;
- a fast outward-binary32 Bernstein sign proof first attempts to establish
  that the complete represented cubic-Hermite segment is root-free;
- every unresolved segment falls through to a constant-storage global
  strict-monotonicity proof that follows at most one dyadic child, targets
  depth 42, and may refine through the hard maximum depth 48;
- tangent, repeated, non-monotone, unresolved, or invalid cases remain
  ambiguous rather than being converted into a miss;
- a selected bracket is committed only by a fresh K-aware fractional DP5
  evaluation from the untouched parent, with embedded-error, homogeneous
  Hamiltonian, \(p_T\), \(p_\phi\), Killing-tensor, orientation, and
  event-radius gates;
- ambiguity retries the untouched parent at half step and fails closed at the
  minimum step.

The fast and monotone branches certify only the represented binary32
cubic-Hermite position surrogate.  No bound currently encloses the difference
between that surrogate and the continuum geodesic over the parent step.
Direct fractional DP5 is called after a surrogate event has been found; it
does not independently prove that a surrogate `none` result is also
root-free for the continuum trajectory.

## Binary32 interval arithmetic

The actual Apple-Metal probe must compile with `-fno-fast-math` and without
function-constant specialization.  The certificate assumes round-to-nearest
binary32, fused multiply-add, and the general `TwoSum` error-free transform;
`QuickTwoSum`'s magnitude precondition is not assumed.  A leading product that
underflows is rejected.  Subordinate low-limb terms that an Apple GPU may
flush are covered separately from ordinary rounding.

Every non-exact add, subtract, multiply, divide, power-to-Bernstein
conversion, and de Casteljau operation is widened outwards.  Each low endpoint
and high endpoint receives four directed low-limb ULP steps.  Independently,
those steps reserve eight `FLT_MIN` quanta for the bounded subordinate terms
that may be erased by FTZ.  The eight-quanta reserve is not counted as part of
the four-ULP rounding reserve.  If either outward endpoint cannot be
represented, the operation fails closed.

The depth-at-most-48 dyadic fraction is constructed exactly as two binary32
limbs: the numerator is split into at most 24-bit pieces and scaled only by
powers of two before a general `TwoSum`.  Direct Hermite evaluation uses the
equivalent cubic Bezier controls and interval de Casteljau.  A linear shortcut
is permitted only after checked signed-integer alignment proves both
`d0 == d1` and `d0 == value1 - value0` from the input binary32 bit patterns.
The actual-device report must contain one nontrivial depth-42 interior witness
that records that the shortcut branch was taken, plus a one-ULP derivative
near-miss that records that it was not taken while retaining exact-Fraction
containment.

At a fixed surface, direct endpoint evaluation uses the factorized gap form

\[
F_R=R^2\left[(R^2+a^2)-(x^2+y^2+z^2)\right]-a^2z^2
\]

to avoid first forming two nearly equal quartic-scale terms.  This algebraic
choice does not relax interval containment or the oblate Kerr surface.

Exact represented zero is tracked separately from an interval that merely
overlaps zero.  Exact-zero provenance is limited to binary32 endpoints, a
checked dyadic midpoint Hermite identity, and the explicitly proven
axis-aligned Schwarzschild fixed-surface controls.  A rounded float-float
result of `(0,0)` is diagnostic data, never exact-zero provenance.
For a Hermite root proven exactly at the midpoint, the derivative identity

\[
4H'(1/2)=-6v_0+6v_1-d_0-d_1
\]

is checked by the same aligned signed-integer arithmetic.  A proven zero
derivative makes the root ambiguous immediately; this is a proof of a
non-simple root, not a target-depth shortcut.

NaN, infinity, overflow, an unrepresentable outward neighbour, an uncertain
zero sign, unsupported subnormal/FTZ dependence, stack exhaustion, or
node-budget exhaustion cannot establish a miss or a physical event.  They
return `ambiguous` or `invalid`.  Boundary fixtures may therefore fail closed;
normal-domain fixtures may not.

Dyadic interval ownership is exact in integer space.  A node is represented by
an unsigned numerator and depth, and owns

\[
(n/2^d,(n+1)/2^d].
\]

Subdivision is left first.  The target certificate depth is 42, the hard
maximum is 48, and the implementation must use a bounded iterative traversal.
The maximum depth is below the 64-bit numerator limit.

## Root and endpoint rules

Bernstein sign variation is applied to outward-enclosed coefficients:

- zero variation with a strictly nonzero right endpoint proves the open
  interval root-free;
- a right endpoint that is exactly zero is accepted only when the local
  Bernstein derivative interval is strictly nonzero and has the required
  orientation;
- one variation is narrowed to the target dyadic depth and accepted only when
  the two endpoint intervals have strict required signs;
- more than one variation, an uncertain sign, or an unresolved endpoint is
  subdivided while a bounded refinement remains available;
- tangent, repeated, or identically-zero roots remain ambiguous.

Depth 42 is the target acceptance width, not a forced termination depth.  An
unresolved node may refine through the hard maximum depth 48; a newly strict
sign, variation, or derivative proof may then be accepted.  A node still
unresolved at depth 48, or at a stack/node budget boundary, is ambiguous.

The global segment owns `(0,1]`.  An initial point on an enabled horizon or
escape surface is invalid.  An initial point on `z=0` is invalid when its
radius is inside, or cannot be proven outside, the emitting annulus.

Horizon orientation is \(F_{R_+}<0\) to \(F_{R_+}>0\).  Escape orientation is
\(F_{R_{\rm esc}}>0\) to \(F_{R_{\rm esc}}<0\).  A disk crossing may have
either orientation, but its derivative must be nonzero.

All disk roots, at most three, must be enumerated.  For each disk bracket,
the same dyadic restriction of the two oblate radial polynomials must prove

\[
F_{r_{\rm in}}<0,\qquad F_{r_{\rm out}}>0
\]

throughout the bracket.  A root may be discarded only when the complete
bracket is proven strictly inside the inner hole or strictly outside the outer
edge.  Any support-boundary overlap is ambiguous.

Horizon and escape are terminal surfaces, so their left-first proof stops
after the first certified root; later roots cannot alter the earliest
terminal event.  Disk roots are different: an early off-support plane crossing
does not terminate the ray, so every disk root must be enumerated.

## Earliest-event ordering

Horizon, escape, and every supported disk bracket are constructed
independently.  One event is selected only when its right dyadic endpoint is
strictly earlier than every other candidate's left endpoint.  Overlap or an
unresolved earlier interval is ambiguous.  No fixed event-kind priority is
permitted.

## Direct fractional DP5 commitment

The rational dyadic certificate and the binary32 committed state are distinct
objects.  A width-\(2^{-42}\) bracket is not a claim of binary32 event-position
precision.

The selected dyadic bracket is converted to an outward binary32 fraction
enclosure.  The report must record:

- dyadic numerator, depth, and rational width;
- the outward float endpoints and their ULP span;
- whether the two raw endpoint conversions collapsed to the same float;
- direct fractional-DP5 error and surface residual.

If a finite outward float enclosure cannot be formed, or direct fractional
DP5 cannot demonstrate the required orientation inside it, the result is
ambiguous.  The committed state must be a fresh fractional DP5(4) result from
the parent start.  Hermite/chord state interpolation is forbidden.

Both the parent and every fractional trial require embedded error
`errorNorm <= 1`, bounded Killing drift, and the affine-homogeneous null gate

\[
\epsilon_H =
\frac{|2H|}
 {p_T^2+p_x^2+p_y^2+p_z^2+
  |f(-p_T+n_i p_i)^2|}
\le \epsilon_{H,\max}.
\]

The denominator must be finite and strictly positive.  Unlike the older
validation helper, it has no `max(1, ...)` floor and therefore remains
homogeneous under positive affine momentum rescaling.  No null-shell
projection, Carter reconstruction, momentum sign repair, or BL fallback is
allowed.

The physical actual-Metal rows must also call the validation-only direct
fractional DP5 routine at both endpoint fractions.  At `s=0`, the state must be
bitwise identical to the parent start and the embedded error must be positive
zero.  At `s=1`, the state and embedded error must be bitwise identical to the
independently computed accepted parent `state5` and error.  Both endpoint
calls must independently satisfy the homogeneous Hamiltonian and Killing
drift caps.  A dedicated output evidence bit is a hard host-side requirement
for every physical row; Hermite endpoint tests alone do not cover these DP5
branches.  A second evidence bit compares the finally committed state
and embedded error bit-for-bit with a second fresh direct-DP5 evaluation at
the selected fraction after the final commit choice; an interpolated chord
state cannot satisfy the direct-commit witness merely by remaining inside a
loose residual tolerance.

Gate-removal mutations require pure negative controls rather than incidental
readback changes.  Parent error and parent homogeneous-null controls clear the
direct-commit flag so a later fractional gate cannot mask the parent gate
under test.  Three parent-independent validation-only rows call the same
direct fractional helper used by commitment:

- an intentionally over-toleranced-error trial, paired with a loose-tolerance
  shadow call, isolates the fractional embedded-error gate; its control-only
  step is large enough that the DP5(5)-DP5(4) difference is not a binary32
  state-collapse accident while the loose shadow remains accepted;
- an off-null `s=0` state, paired with a loose-null-cap shadow call, isolates
  the fractional homogeneous-Hamiltonian gate;
- a perturbed reference Killing invariant, paired with the correct invariant
  shadow call, isolates the fractional Killing-drift gate.

Each normal target call must reject while its shadow call succeeds.  The sole
corresponding compiled bypass mutation must change that named row's expected
status/reason.  A separate direct-commit row uses a residual tolerance below
the well-resolved nonzero residual to isolate the residual gate.  These probe
flags and reason bits exist only in the 192-byte validation input ABI; no
production buffer or renderer dispatch consumes them.

## Required corpus and mutations

The combined exact and actual-Metal reports must cover:

- a crossing pair hidden between bounded uniform samples;
- all three roots of a cubic disk polynomial;
- exact right-endpoint ownership;
- initial-on-surface rejection;
- tangent, repeated, and identically-zero controls;
- signed spins through `+/-0.998`;
- horizon/escape/disk competition and overlapping candidate brackets;
- disk inner/outer support and support-boundary overlap;
- FTZ/subnormal, nonfinite, maximum-depth, stack, and node-budget failures;
- physical DP5 parent/fractional trials with local-error, homogeneous-null,
  `p_T`, and `p_phi` checks;
- direct fractional DP5 `s=0` and `s=1` branch evidence with bitwise endpoint
  equality;
- at least 10,000 deterministic actual-Metal exact-Fraction interval-property
  rows, including normal-floor, cancellation, `FLT_MAX`, FTZ, and overflow
  strata;
- deterministic repeated GPU readback, with at least eight event repeats and
  two complete property-corpus readbacks.

The exact report owns predecessor execution/hash binding, degree-3/6
power-to-Bernstein identities, the independent Sturm root-count audit, dyadic
nesting, hidden-crossing/order counterexamples, and exact tangent/boundary
controls.  The actual-Metal report owns binary32 widening, FTZ/nonfinite
behaviour, direct fractional DP5, compiled mutations, and repeated GPU bytes.
A feature above need not be duplicated synthetically in both reports, but the
Metal normal corpus must include well-conditioned horizon, escape, disk, and
signed-oblate successes instead of returning `ambiguous` for every row.

Compiled mutations must demonstrate sensitivity to interval widening, oblate
radius, disk support radius, traversal order, fixed event priority, sign
variation, endpoint derivative/orientation, tangent handling, direct-state
commitment, parent and fractional error/null gates, Killing drift, and event
residual.  All fifteen declared mutation builds are required; generic output
change without the mutation's named rejected witness is insufficient.
Each mutation report therefore binds one canonical event/property row ID, the
intended assertion or rejection reason, the observed failure, and byte change
for that exact row.  The no-outward-widen witness is the exact ratio `1/3`;
without outward widening, the finite two-limb point cannot contain that exact
nonterminating binary Fraction.

The event repeats are dispatched by one runner process through one reused
pipeline, and the two property readbacks likewise reuse one property pipeline.
The runner reports library load, function lookup, pipeline creation, and each
dispatch duration separately.  This batching is validation infrastructure; it
does not change any depth, budget, stack, or interval threshold.
The scoped gate requires each pipeline creation to complete within 120 seconds
and each individual batched dispatch within 10 seconds on the recorded
machine.  Exceeding a practicality bound is an honest validation failure, not
a reason to lower depth or proof budgets.

The property corpus is a deterministic actual-device gate, not a universal
proof of Apple GPU arithmetic.  A pass applies only to the recorded device,
compiler, source hashes, uploaded bytes, and bounded corpus.  Cross-device
claims require independent evidence.

## Current evidence state

The source-current CPU exact-rational thin-event report passes 12/12 checks
over 18 fixtures at
`/private/tmp/bh_ks_event_exact_integrated_20260728/validation.json`
(SHA-256
`a6c10986a4dd647207429b99c5777cf5543840c57c806d9e1b8d4522993a58cd`).
It validates the declared exact fixture polynomials, not Metal binary32
execution or a continuum geodesic.  The refreshed 62-fixture Cartesian-KS
binary64 metric/RHS/trajectory reference is independently still
`PASS-SCOPED / FAIL-PROMOTION` at
`/private/tmp/bh_ks_cartesian_reference_after_cert_20260728/kerr_ks_cartesian_reference.json`
(SHA-256
`a41debd07dde9adf76af88b1050ef41b68707067fe7ed2b89fefee039623d626`).

The source-current Metal code compiles in safe-precise mode with the event
probe both enabled and disabled.  That is a compiler check, not actual-device
execution.  The current host cannot initialize the Metal runtime pipeline
because `MTLCompilerService` lookup returns error 141, so neither the new
production-radial probe nor live renderer reachability has a source-current
Apple-GPU pass.  The renderer currently emits no per-ray certificate-branch
sidecar proving how often the fast, monotone, ambiguous, retry, and
minimum-step paths were reached.

The earlier V2 Blacklight primary-candidate comparison
(`/private/tmp/bh_kerr_ks_primary_candidate_blacklight_v2_20260728b/kerr_ks_primary_blacklight_report.json`,
SHA-256
`58cee9fe59fa1b62911354808bab88a401a5784b58359527bc3a4bcf28d5a7ac`)
and V2 106-row Apple-GPU trajectory report
(`/private/tmp/bh_kerr_ks_trajectory_metal_v2_20260728_escalated/validation.json`,
SHA-256
`43acf93afd6b911217e0890c7404cb78af41ae21bff1847b61a745a4765d0280`)
are useful `PASS-SCOPED / FAIL-PROMOTION` predecessor evidence.  Both predate
this certificate integration and therefore do not validate the new
fast/monotone/K-aware renderer call chain.

## Claim boundary

A passing report may state only:

> On the tested Apple-GPU safe-precise binary32 corpus, the implementation
> conservatively encloses and orders horizon, escape, and razor-thin disk
> roots of the declared cubic-Hermite position interpolant, and commits tested
> physical events with a separately audited direct fractional DP5 state.

That statement applies only to the full validation corpus.  The integrated
renderer subset may be described only as a default-off, source-free
horizon/escape implementation whose current source compiles.  It may not use
the full thin-disk validation corpus to claim production disk-event support,
and it may not claim source-current actual-device execution, live renderer
reachability, exact continuum-geodesic events, finite-thickness or
volume-source completeness, radiative transfer, cross-device interval
behaviour, or scientific renderer promotion.
