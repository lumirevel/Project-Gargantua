# Kerr Coordinate And Canonical-Covector Bridge V1

## Claim boundary

KS-GEO-3 defines and validates a chart bridge. It does **not** switch the
production renderer, camera launcher, `PackedParams`, geodesic dispatch, or
radiative-transfer dispatch to Cartesian Kerr--Schild coordinates. The Metal
kernel is compiled only when `BH_ENABLE_KS_COORDINATE_BRIDGE_PROBE=1` is set.
All positive results are therefore `PASS-SCOPED`; `scientificPromotionPassed`
and `productionCutoverProven` remain false.

## Units, signature, and charts

The bridge uses `G=c=1`, metric signature `(-,+,+,+)`, mass `M>0`, and signed
Kerr length parameter `a` with `|a|<=M` for the horizon-regular charts. The BL
bridge is non-extremal and exterior-only: `|a|<M` and `r>r_+`.

The coordinate order and stored canonical covector order are:

```text
BL:                    X=(t_BL,r,theta,phi_BL), p=(p_t,p_r,p_theta,p_phi)
spherical ingoing KS:  X=(T,r,theta,phi_KS),   p=(p_T,p_r,p_theta,p_phi)
Cartesian ingoing KS:  X=(T,x,y,z),            p=(p_T,p_x,p_y,p_z)
```

`p_mu` is a one-form. Its sign and affine scale are retained. In particular,
the bridge does not make `p_T` positive, divide by `p_T`, project onto the null
shell, or reconstruct a momentum component from Carter data.

## BL to spherical ingoing Kerr--Schild

For

```text
r_+/- = M +/- sqrt(M^2-a^2)
Delta  = (r-r_+)(r-r_-),
```

the differential map is

```text
dT      = dt_BL   + (2 M r/Delta) dr
dphi_KS = dphi_BL + (a/Delta) dr.
```

The validation implementation chooses the following integration constants:

```text
F(r) = M [ln((r-r_+)/M)+ln((r-r_-)/M)]
     + M^2/sqrt(M^2-a^2) ln[(r-r_+)/(r-r_-)]

G(r) = a/[2 sqrt(M^2-a^2)] ln[(r-r_+)/(r-r_-)]

T=t_BL+F(r),  phi_KS=phi_BL+G(r).
```

Thus `F'=2Mr/Delta`, `G'=a/Delta`, and `G(infinity)=0`. The additive constant
of `T` has no physical effect but is frozen above for deterministic
roundtrips. The logarithmic ratio is evaluated through a cancellation-safe
`atanh(sqrt(M^2-a^2)/(r-M))` form.

One-form invariance gives

```text
p_T        = p_t
p_r^KS     = p_r^BL - (2 M r/Delta) p_t - (a/Delta) p_phi
p_theta^KS = p_theta^BL
p_phi^KS   = p_phi^BL.
```

For `M=1`, this is exactly the convention already used by
`rt_covariant_local_state_v1`; its stored backward-ray covector `q=-k` is not
re-signed by the bridge.

## Spherical to Cartesian ingoing Kerr--Schild

The spatial embedding is

```text
x = sin(theta) [r cos(phi_KS) - a sin(phi_KS)]
y = sin(theta) [r sin(phi_KS) + a cos(phi_KS)]
z = r cos(theta).
```

This choice yields the Cartesian Kerr--Schild null one-form used by
`kerr_ks_cartesian_metric`:

```text
l_mu = (1,
        (r x+a y)/(r^2+a^2),
        (r y-a x)/(r^2+a^2),
        z/r).
```

The tangent columns are

```text
J_r     = (sin(theta)cos(phi), sin(theta)sin(phi), cos(theta))
J_theta = (cos(theta)[r cos(phi)-a sin(phi)],
           cos(theta)[r sin(phi)+a cos(phi)], -r sin(theta))
J_phi   = (-y,x,0).
```

The inverse dual gradients are evaluated analytically. Canonical covectors
use `p_cart = p_r grad(r)+p_theta grad(theta)+p_phi grad(phi)`, while coordinate
differentials use `dx_cart=J_r dr+J_theta dtheta+J_phi dphi`. The inverse
therefore preserves both

```text
p_mu dx^mu
p_phi = x p_y - y p_x.
```

The inverse angles are

```text
theta = atan2(sqrt((x^2+y^2)/(r^2+a^2)), z/r)
phi_KS = atan2(r y-a x, r x+a y).
```

The inverse admits only an eight-binary32-epsilon roundoff envelope around
`|z/r|=1`; it passes the unmodified value to `atan2`. There is no polar clamp
or axis projection.

## Fail-closed domains and BL conditioning

The exact spherical axis, the Kerr ring/disk `r=0` branch, nonfinite values,
noncanonical `theta` outside `0<theta<pi`, the BL horizon/interior, and
extremal BL conversion fail closed. Spherical/Cartesian KS conversion remains
horizon regular away from the ring and exact spherical-coordinate axis.

Binary32 BL conversion also has a scale-invariant conditioning admission. For
each transformed sum, the implementation computes

```text
kappa = sum(abs(input terms))/abs(result).
```

An identically zero expression has `kappa=1`; a zero result formed from
nonzero terms has infinite condition and fails. There is deliberately no unit
floor, because canonical covectors have arbitrary affine scale. The admitted
envelope is

```text
8 FLT_EPSILON max(kappa_p_r, kappa_dT, kappa_dphi, kappa_shift) <= 2^-10,

kappa_shift = (|r|+|r_+|)/|r-r_+|.
```

The factor eight is a frozen heuristic screening model, not a certified
forward-error bound. Adversarial points only a few float32 ULPs above `r_+`
test the independent shift-input term even when `p_T=p_phi=dr=0`, so covector
cancellation cannot trigger the rejection by itself. Status 8 identifies this BL-conditioning rejection separately from a chart
domain error. The spherical-to-BL inverse applies the same gate before
returning a BL state, so RT readback cannot silently emit a BL representation
that the forward bridge cannot recover within this binary32 information
budget. No rejected state is repaired.

## Validation evidence

The independent binary64 gate covers signed spins through `a/M=+/-0.998`,
both null branches, arbitrary non-null covectors and differentials with
negative/zero/positive `p_T`, near-axis and near-horizon samples, one-form and
Hamiltonian invariance, singular rejection, five-point finite differences of
`F'`, `G'`, and the Cartesian embedding Jacobian.

The binary64 gate also records the cancellation condition of the exterior
BL radial one-form map,

```text
kappa_BL = (|p_r^BL|+|F' p_t|+|G' p_phi|)/|p_r^KS|.
```

For null residuals evaluated after that singular exterior chart conversion,
the per-row forward-error allowance is
`max(uniform_limit, epsilon_binary64*kappa_BL)`. Direct spherical-KS rows keep
the uniform limit. This distinction is required because an `a/M=0.998` point
only `2e-7 M` outside the horizon has `kappa_BL` of order `4e9`; its apparent
binary64 cancellation differs between native arm64 and x86_64 even though the
coordinate, covector, one-form, and Hamiltonian-spread gates remain satisfied.
Both interpreters are now executed as portability witnesses, and the report
records the applied limit and its utilization instead of treating one
architecture's favorable cancellation as physics evidence.

The native-arm64 Apple Metal gate uses a fixed 128-byte input and 320-byte
output ABI. It separately covers representable BL exterior states and direct
horizon-regular spherical-KS states. It reports BL clearance in float32 ULPs
and the scale-invariant condition estimate, rejects near-horizon BL stress
states with status 8, checks deterministic readback and finite diagnostics,
and rejects compiled BL-covector and Cartesian-`a`-sign mutants plus a tampered
readback. Header, flag, reserved-lane, NaN, infinity, theta, axis, BL-domain,
and conditioning negative controls are fail-closed.

The strengthened direct-KS set places `r` at the nearest binary32 value to the
analytic `r_+` evaluated from the exact binary32 `a,M` ABI. The report records
both the source-radius error in horizon ULPs and the Cartesian inverse's
recovered-radius error. At exact extremality `a=+/-M`, both `a` and `r_+=M` are
exactly representable; horizon and exterior direct spherical/Cartesian KS
fixtures are required for both signs. These are chart-transform fixtures, not
claims that a production event detector has crossed the horizon.

Four null-covector families additionally sweep the exact power-of-two affine
scales `2^-8,1,2^8`: near-axis, nearest-horizon, representable BL exterior,
and negative-extremal horizon. The gate verifies the actual Metal readback,
not fixture labels: transformed and roundtrip covectors must scale as `c`,
one-form contractions as `c`, and all three `2H` lanes as `c^2`. Null residuals
are divided by the common unfloored sum of absolute Hamiltonian terms. This
avoids the old `max(|expected|,1)` comparison hiding errors at small affine
scale. Exact-zero covector lanes receive a separate absolute error normalized
by the global homogeneous field scale.

Metal acceptance now uses declared binary32 operation and conditioning
budgets rather than broad observed-maximum caps:

```text
coordinate, shift, identity, geometry base: 64 epsilon_float
P and dX: max(64 epsilon_float, epsilon_float kappa_fixture)
2H: error/common sumAbsTerms <= 256 epsilon_float
one-form contraction: homogeneous error <= 1024 epsilon_float
reported diagnostic residual: 128 epsilon_float
                            + 2 epsilon_float kappa_fixture
affine homogeneity: 32 epsilon_float
affine normalized null: 256 epsilon_float.
```

Here `kappa_fixture` is the larger of polar `1/|sin(theta)|` and the admitted
BL conditioning estimate. The operation counts are declared portable margins,
not fitted multiples of one observed maximum. The additive residual rule keeps
the 128-epsilon reduction allowance and applies a factor-two first-order chart
propagation safety factor independently, rather than letting one replace the
other. The report records every observed/cap utilization and the reciprocal
minimum headroom factor; the current M1 Pro evidence retains approximately a
factor-two minimum headroom without using that observation to define the cap.
The report preserves the raw
Hamiltonian absolute discrepancy as a diagnostic—for example a `c=256` null
state can have an order-unity raw binary32 cancellation residual—while gating
the physically meaningful term-scaled residual. Evidence currently comes
from safe-precise Apple M1 Pro binary32 only; a cross-GPU portability claim
requires execution on additional GPU families.

Accordingly, the binary32 BL bridge admits only a measured well-conditioned
exterior subset, not every mathematically exterior BL point. Current report locations are:

```text
/private/tmp/bh_kerr_ks_coordinate_bridge_reference/kerr_ks_coordinate_bridge_reference.json
/private/tmp/bh_kerr_ks_coordinate_bridge_reference_x86/kerr_ks_coordinate_bridge_reference.json
/private/tmp/bh_kerr_ks_coordinate_bridge_metal/validation.json
```

Their current SHA-256 values are respectively
`135f8182accae4ea687e213b042ac395835627d4f094e01af582a813b4f718a5`,
`fc1b0cf5f2ad7e31bb10bcca8dd21581306f1c0c35403f99be5bdcbe43a20e51`,
and `5ea28849b1c3fe0dd0bbd10a7a5a06e2664df4b92b428d060bd247b552743873`.

These reports do not attest a production trajectory, camera launch, RT sample
readback, external GRRT comparison, or renderer image.
