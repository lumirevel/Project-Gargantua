# Covariant Unpolarized Transfer Reference v1

Ticket: `RT-COV-REF-1`

Status: executable standalone reference; not production transfer promotion.

## Scope

This contract fixes the scalar, unpolarized radiative-transfer equation that a
future production `RT-COV-1` implementation must use. It validates equations,
units, frames, path orientation, constant-coefficient limits, redshift
transformations, and segment refinement without changing or executing the
Swift/Metal renderer.

The executable gate is:

```bash
python3 scripts/validate_covariant_transfer_reference.py \
  --out-dir /private/tmp/bh_covariant_transfer_reference
```

It writes a metrics JSON, provenance manifest, compiled C harness, and scoped
report under the selected temporary output directory.

## Invariant equation

Metric signature is `(-,+,+,+)`. The physical photon is future directed and
has locally measured frequency

```text
nu = -k_mu u^mu > 0.
```

For per-unit-frequency Stokes `I`, define

```text
Ibar = I_nu / nu^3
Jbar = j_nu / nu^2
Abar = nu alpha_nu.
```

The accepted scalar transfer equation is

```text
d Ibar / d lambda = Jbar - Abar Ibar.
```

`lambda` increases from source to observer along the physical future-directed
photon. The renderer traces the past-directed tangent `q=-k` from observer to
source. Production may therefore either visit stored segments in reverse, or
use the algebraically equivalent observer-to-source front-to-back form

```text
E_i = g_i^3 j_i Delta ell_i Phi_1(Delta tau_i)
I_obs <- I_obs + T_foreground E_i
T_foreground <- T_foreground exp(-Delta tau_i),
```

with the far-boundary intensity added only after all foreground segments.
Applying the ordinary source-to-observer recurrence directly in near-to-far
visit order is forbidden because it lets far material attenuate near emission.
In either implementation, the physical `Delta lambda` along `k` is strictly
positive. A negative increment is not a harmless sign convention in this gate;
it is rejected.
The frozen machine-readable path value is
`future-directed-source-to-observer`.

For a constant segment,

```text
Delta tau = Abar Delta lambda
Ibar_out = Ibar_in exp(-Delta tau)
         + (Jbar/Abar) [1-exp(-Delta tau)].
```

The implementation must evaluate the `Abar -> 0` limit without division or
cancellation:

```text
Ibar_out = Ibar_in + Jbar Delta lambda.
```

At high optical depth the result tends to the invariant source function
`Jbar/Abar` without overflow, NaN, or a presentation-space clamp.

## Frozen units and frames

The strict reference fixture accepts only the following cgs/frequency-domain
schema:

| Quantity | Required unit or frame |
| --- | --- |
| `nu` | `Hz` |
| `I_nu` | `erg s^-1 cm^-2 sr^-1 Hz^-1` |
| `j_nu` | `erg s^-1 cm^-3 sr^-1 Hz^-1` |
| `alpha_nu` | `cm^-1` |
| `Delta lambda` | `cm Hz^-1` |
| coefficients | local fluid-comoving orthonormal frame |
| boundary intensity | source rest frame |
| output intensity | observer rest frame |
| spectral density | per unit frequency |

The affine unit follows dimensionally from the chosen normalization:
`(I_nu/nu^3)/(j_nu/nu^2) = cm Hz^-1`. A later production implementation may
use geometrized units, but it must expose an explicit conversion that preserves
the same dimensionless optical-depth increment.

Missing or changed units, coordinate-basis coefficients, reversed path
orientation, a per-wavelength array without a Jacobian conversion, nonfinite
values, negative increments, and RGB/presentation fields are hard errors.
Negative absorptivity/maser transport is outside this first contract and is
also rejected rather than silently clamped.

## Redshift transformation

For `g=nu_obs/nu_emit`, the same invariant quantities imply

```text
nu_obs       = g nu_emit
j_nu,obs     = g^2 j_nu,emit
alpha_nu,obs = alpha_nu,emit / g
I_nu,obs     = g^3 I_nu,emit.
```

Therefore `j_nu/nu^2`, `nu alpha_nu`, and `I_nu/nu^3` are unchanged by the
frame transformation when each coefficient is evaluated at its corresponding
local frequency. A second Doppler or redshift brightness multiplier is
forbidden.

## External IPOLE sub-gate

The validator uses the already pinned IPOLE source archive:

```text
repository: https://github.com/AFD-Illinois/ipole
commit: 7f7a482cf91125aeeeb9c431485bba680e8941d7
archive SHA-256: ad91d68f7fdbf5be89d393f2c8db964e43f3b0849bdd2b166be94ddacf9e6527
```

It reads `src/ipolarray.c`, extracts the exact unmodified
`approximate_solve` function, requires function SHA-256
`f45804d722947bc49a9751a2490fbd487bb02abe2b056de276c5f72072955100`,
compiles that function in an isolated C99 harness with fast-math disabled, and
executes the same constant-coefficient slab matrix.

This is genuine execution of a pinned external IPOLE scalar solver function,
but it is deliberately narrow. It is not a build or execution of the full
IPOLE application, its geodesics, polarized tensor transport, analytic image
suite, or an iharm/GRMHD snapshot. The manifest records both the positive
execution claim and these negative scope claims.
This is not execution of the full IPOLE application.

## Gates

`RT-COV-REF-1` passes only when all of the following hold:

- vacuum, pure-emission, `alpha -> 0`, moderate-depth, and high-depth slabs
  match their analytic endpoints;
- `j_nu/nu^2`, `nu alpha_nu`, and `I_nu/nu^3` remain invariant over a redshift
  grid;
- a smooth varying-coefficient slab shows second-order midpoint segment
  convergence and constant-segment subdivision obeys the semigroup law;
- the strict schema rejects every unit, frame, orientation, nonfinite, and
  RGB/presentation adversarial fixture;
- the compiled pinned IPOLE scalar step matches the analytic matrix and
  accumulates positive optical depth.

## Promotion boundary and remaining work

Passing this gate does not complete `RT-0` or `RT-1`.

- A validation-only Metal kernel now consumes this segment contract under
  `RT-COV-1a`, but it has no production dispatch. The active GRMHD volume route
  still uses non-covariant/Euclidean approximations and the old visit-order
  recurrence in parts of its path.
- No production per-ray invariant coefficient, optical-depth, or refinement
  history is compared here.
- The full IPOLE and grtrans analytic suites have not been executed on a shared
  geodesic/coefficient corpus.
- No physically scaled iharm snapshot has been run through both IPOLE and this
  renderer.
- Polarized Stokes transport, basis parallel transport, and Faraday terms are
  outside this gate.

Accordingly the result is `PASS-SCOPED` for the analytic Stokes-I scalar step
only. `RT-0` promotion and all of `RT-1` remain blocked.
