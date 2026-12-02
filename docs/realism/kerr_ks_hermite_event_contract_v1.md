# Kerr–Schild Hermite Earliest-Event Contract v1

Status: validation-only reference contract. It is not a production-renderer
promotion.

## Purpose

An accepted Cartesian ingoing Kerr–Schild geodesic step may cross a fixed
Kerr radial surface even when the step endpoints do not bracket that crossing.
A bounded uniform scan cannot exclude two crossings hidden between adjacent
samples. This contract defines a deterministic, fail-closed certificate for
the earliest fixed-radius crossing of the *declared cubic Hermite position
interpolant* on one accepted step.

The certificate does not prove the exact continuum geodesic between the
accepted endpoints. A production claim additionally requires an integration
error enclosure, floating-point roundoff enclosure, invariant-drift gates, and
the same event policy in actual Metal execution.

## Declared interpolant

For step fraction \(s\in[0,1]\), each Cartesian position component is the
cubic Hermite polynomial

\[
x_i(s)=h_{00}(s)x_{i,0}+h_{10}(s)m_{i,0}
      +h_{01}(s)x_{i,1}+h_{11}(s)m_{i,1},
\]

where \(m_{i,0}=h\,\dot{x}_{i,0}\) and
\(m_{i,1}=h\,\dot{x}_{i,1}\). Endpoint positions and derivatives supplied as
binary64 values are converted with `Fraction.from_float`; the represented
binary64 values, rather than unknown real values before rounding, are the exact
inputs to this reference certificate.

No momentum is reconstructed from Carter data, and no null-shell projection is
allowed.

## Fixed-radius surface

For spin \(a\), Cartesian Kerr–Schild coordinates \((x,y,z)\), and declared
surface radius \(R>0\), the implicit radial surface is

\[
F_R(x,y,z)=R^4+a^2R^2-R^2(x^2+y^2+z^2)-a^2z^2.
\]

Substituting the cubic position interpolant produces a polynomial
\(P_R(s)=F_R(x(s),y(s),z(s))\) of degree at most six.

The reference uses exact rational arithmetic for:

- Hermite power coefficients;
- construction of \(P_R\);
- conversion to degree-six Bernstein coefficients;
- de Casteljau subdivision at \(s=1/2\);
- interval endpoints, sign variation, derivative tests, and candidate order.

The horizon radius and escape radius are the exact represented inputs supplied
to the certificate. The reference does not silently replace them with a
different analytic or rounded value.

## Domain and orientation

The initial point must lie strictly between the two declared radial surfaces:

- horizon candidate: \(P_{R_+}(0)<0\), meaning initially outside the horizon;
- escape candidate: \(P_{R_{\rm esc}}(0)>0\), meaning initially inside the
  escape surface.

The accepted orientations are:

- horizon: negative to positive;
- escape: positive to negative.

An initial point exactly on either surface is invalid. Segment ownership is
half-open, \(s\in(0,1]\), so a root committed as the previous segment's right
endpoint is not rediscovered as the next segment's left endpoint.

## Root certificate

On every interval, exact Bernstein sign variation is used as follows:

1. zero variation and a nonzero right endpoint certifies the interval
   root-free;
2. an exact right-endpoint zero is accepted only if the exact polynomial
   derivative is nonzero and has the required event orientation;
3. one variation is recursively narrowed until the interval width is no more
   than \(2^{-42}\), and its two nonzero endpoint values must have the required
   orientation;
4. more than one variation is subdivided left first;
5. the first non-root-free left interval owns the earliest unresolved or
   certified event.

The maximum subdivision depth is 64. Exhausting the budget is not a miss; it is
an ambiguous result.

Bernstein sign variation supplies an upper bound whose parity differs from the
number of roots by an even integer. Therefore zero variation proves no open
interval root, while one variation proves exactly one open interval root.
Endpoint roots are handled separately by the half-open ownership rule.

## Candidate ordering

Horizon and escape candidates are certified independently. The segment result
is:

- `none` only if both surfaces are certified root-free;
- the sole certified root if exactly one surface has a root;
- the earlier event only if both certified root intervals are disjoint;
- `ambiguous` if the two root intervals overlap;
- `ambiguous` or `invalid` if either candidate proof fails to close.

No fixed horizon-first or escape-first priority is permitted.

## Mandatory fail-closed cases

The reference must not return a physical event for:

- an identically zero surface polynomial;
- an initial point on a surface;
- a tangent or repeated root;
- a root with the wrong orientation;
- a root interval whose requested width is not reached;
- overlapping horizon and escape root intervals;
- nonfinite source values before exact-rational conversion;
- an input polynomial whose degree exceeds six.

Production must also fail closed when its floating-point enclosure, accepted
step error, invariant drift, or source-event ordering cannot be certified.

## Validation corpus

`scripts/validate_kerr_ks_hermite_earliest_event.py` must bind this file by
SHA-256 and must cover:

- exact power-to-Bernstein identity at rational sample points;
- a double crossing hidden between eight uniform samples;
- competing horizon/escape candidates where affine order defeats fixed event
  priority;
- signed-spin oblate-surface fixtures;
- a certified no-event path;
- exact right-endpoint ownership;
- non-dyadic and dyadic tangent/double-root, identically-on-surface,
  initial-on-surface, invalid-radius/order, and insufficient-budget fail-closed
  controls;
- nested root brackets under \(2^{-18}\), \(2^{-30}\), and \(2^{-42}\)
  isolation widths;
- signed-spin Cartesian-KS DP5/Hermite horizon events;
- counterexamples for bounded scanning, spherical-radius substitution,
  linear-chord substitution, fixed event priority, and tangent-as-no-event.

The DP5/Hermite cases are an internal equation-mirror convergence test. They
are not an external-code comparison.

## Promotion boundary

A passing v1 report may claim only:

> Exact earliest fixed-radius root certification for the declared
> exact-represented cubic Hermite Cartesian-position interpolant.

It may not claim:

- exact continuum-geodesic event certification;
- a floating-point interval proof for Metal;
- production dispatch or renderer cutover;
- disk/surface-source event certification;
- multi-step radiative-transfer event commitment;
- agreement with SIM5, Gyoto, Blacklight, grtrans, or another external code;
- scientific renderer promotion.

The next production ticket must implement a conservative binary32/64 enclosure
or a direct fractional integrator refinement in actual Metal, bind the event
certificate to accepted-step local error and null-Hamiltonian drift, add
equatorial/finite-thickness source surfaces, and compare exported production
events with at least two independent external implementations.
