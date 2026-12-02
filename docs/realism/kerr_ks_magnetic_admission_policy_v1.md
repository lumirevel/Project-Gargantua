# Kerr--Schild Magnetic Closure Admission Policy V1

## Ticket and claim boundary

`KS-RT-MAG-1` chooses the magnetic-closure admission rule required before the
direct Kerr--Schild radiative-transfer candidate can replace the frozen
Boyer--Lindquist path.

This ticket changes no production Metal dispatch, packed ABI, source model,
coefficient, or renderer default. Its strongest possible result is:

```text
policyDecisionResolved = true
productionDispatchChanged = false
productionCutover = false
scientificPromotion = false
```

The production cutover remains a later integration ticket. That ticket must
apply this policy to every production closure path and rerun the full
KS/GRMHD image and external-code corpus.

## Fixed conventions

The policy is applied after the HARM magnetic four-vector and its independent
fluid-frame reconstruction have been formed. The metric signature is
`(-,+,+,+)`. Define

```text
bScale = max_mu,i(|b^mu|, |bFrame^i|)
bUnit^mu = b^mu / bScale
bFrameUnit^i = bFrame^i / bScale
uDotBUnit = g_mu_nu u^mu bUnit^nu
b2Unit = g_mu_nu bUnit^mu bUnit^nu
bFrame2Unit = delta_ij bFrameUnit^i bFrameUnit^j
epsilon_B = 3e-4
```

For a finite nonzero magnetic state with `bScale>0` and `b2Unit>0`, the
admitted residuals are

```text
r_ub = |uDotBUnit| / sqrt(b2Unit)
r_frame =
  |bFrame2Unit-b2Unit| / max(|bFrame2Unit|, |b2Unit|).
```

The state is admitted only if both residuals are finite and

```text
r_ub <= epsilon_B
r_frame <= epsilon_B.
```

Negative `b2Unit`, negative `bFrame2Unit`, a nonfinite input or residual, and
a nonzero state whose physical `b2=bScale^2 b2Unit` cannot be represented
fail closed.

## Exact-zero field

The exact zero-field state is a valid physical boundary. It is identified
from the components, before division or contraction:

```text
bScale == 0
```

Because all finite magnetic components are then exactly zero, it has
`r_ub=r_frame=0` and is admitted. A component-wise nonzero vector whose
contracted squared magnitude is zero is a null/degenerate state, not the
exact-zero field, and is rejected.

The zero branch is exact; it is not a tolerance-based snap of a small field.
The normalized contractions prevent avoidable underflow, while any nonzero
state whose final physical `b2` still underflows or overflows remains outside
the admitted binary32 domain and must not be used for a physical flux claim.

## Scale homogeneity

For every finite positive scale `c` for which the nonzero inputs and
intermediate products remain representable,

```text
b^mu -> c b^mu
bFrame^i -> c bFrame^i
uDotB -> c uDotB
b2 -> c^2 b2
bFrame2 -> c^2 bFrame2.
```

Dividing the components by their common scale before contraction prevents
the subtraction `bFrame2-b2` from losing the relative mismatch near the
binary32 normal/subnormal boundary. Therefore `r_ub`, `r_frame`, and the
admission decision are invariant. The validation corpus uses exact powers of
two from `2^-60` through `2^60`; its smallest and largest nonzero physical
`b2` values must remain finite normal binary32 numbers. The gate requires:

- every orthogonal, frame-consistent state is admitted at every scale;
- the same relative nonorthogonality is rejected at every scale;
- the same relative frame mismatch is rejected at every scale;
- the exact-zero state is admitted;
- a zero-norm nonorthogonal state and a negative-`b2` state are rejected.

## Rejected legacy policy

The frozen Boyer--Lindquist sampler currently uses

```text
|uDotB|
|bFrame2-b2| / max(|bFrame2|, |b2|, 1).
```

Those expressions are not homogeneous under a magnetic-unit rescaling.
They are retained only to preserve the pre-cutover regression path and are
not the chosen scientific admission policy.

The direct KS validation helper scales components before contraction and
uses the exact component-zero branch. This contract chooses that
scale-homogeneous policy. It does not claim that the frozen BL path has been
migrated.

## Executable gate

The required validator is:

```bash
python3 -B scripts/validate_kerr_ks_magnetic_admission_policy.py \
  --out-dir /private/tmp/bh_kerr_ks_magnetic_admission_policy
```

It compiles an isolated `-fno-fast-math` Metal policy probe, executes it on an
Apple GPU, and compares every readback with an independent binary64
calculation made from the packed binary32 inputs. It also:

- checks the direct-KS and frozen-BL source expressions without editing them;
- repeats the normal dispatch and requires byte-identical readback;
- over-dispatches guarded threads;
- compiles and rejects four mutations: absolute `uDotB`, unit frame floor,
  unconditional zero-field acceptance, and omitted orthogonality;
- records commands, device identity, source/artifact paths, and SHA-256
  digests.

The canonical report is:

```text
/private/tmp/bh_kerr_ks_magnetic_admission_policy/validation.json
```

## Non-scope and remaining blockers

This policy gate is not a native-HDF5 loader, coordinate bridge, coefficient,
transfer-step, image, evolved-snapshot, or external-GRRT comparison. It does
not validate polarized transfer, Faraday terms, slow light, absolute flux, or
near-horizon image convergence. It grants no production or scientific
promotion and does not waive the remaining KS event, worldline, source, and
external-comparison gates.
