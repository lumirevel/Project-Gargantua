# Thin Visible Bolometric Branch Ledger Stage 0

Status: executable equation reference; production profiles 5/6 remain
`FAIL-PROMOTION` for absolute-energy claims.

## Scope

This contract defines the energy bookkeeping that a future physical
body/skin/corona implementation must satisfy. It does not choose a skin or
corona heating model, electron distribution, spectral index, or dissipation
fraction. Those quantities must come from a separately reviewed accretion and
radiation model rather than from a renderer tuning pass.

The machine-readable companion is
`docs/realism/bolometric_branch_ledger_policy_v1.json`. The executable oracle
is:

```bash
python3 scripts/validate_bolometric_branch_ledger_reference.py
```

It writes
`/private/tmp/bh_bolometric_branch_ledger_stage0/bolometric_branch_ledger_reference.json`.

## Frame, Surface, And Units

All ledger terms are defined in the disk-comoving orthonormal frame for one
disk face, per unit comoving proper surface area and emitter proper time:

```text
F_acc, F_body, F_skin, F_corona, F_advected  [W m^-2]
phi_lambda                                    [m^-1]
F_lambda,i = F_i phi_lambda,i                 [W m^-2 m^-1]
phi_nu                                        [Hz^-1]
F_nu,i = F_i phi_nu,i                         [W m^-2 Hz^-1]
```

`F_acc` and `F_advected` are the one-face shares of the local generated and
retained power. This convention matches a one-face NT/Page--Thorne surface
flux; it does not count both disk faces implicitly. `F_advected` is energy
retained by the flow, not an emitted spectral branch. Observer redshift,
lensing, camera response, and display transforms occur after this local
emitted-frame ledger.

## Required Equations

For every source cell:

```text
F_acc = F_body + F_skin + F_corona + F_advected
F_rad = (1 - f_advected) F_acc
F_i = beta_i F_rad,  i in {body, skin, corona}
beta_body + beta_skin + beta_corona = 1
integral_0^infinity phi_lambda,i d lambda = 1
integral_0^infinity F_lambda,i d lambda = F_i
```

The canonical density in this contract is `F_lambda`. A frequency-space
implementation must include the spectral-coordinate Jacobian, not merely
rename the array:

```text
nu = c / lambda
F_nu,i = F_lambda,i lambda^2 / c
phi_nu,i = phi_lambda,i lambda^2 / c
integral_0^infinity F_nu,i d nu = F_i.
```

The emitted spectral flux must be connected to comoving specific intensity by
a flux-normalized angular law:

```text
F_lambda,i = 2 pi integral_0^1 I_lambda,i(mu) mu d mu.
```

For the existing linear limb law `L(mu)=0.5+0.75 mu`,
`2 integral_0^1 mu L(mu)dmu=1`; consequently
`I_lambda,i=(F_lambda,i/pi)L(mu)` closes exactly.

The scattering-atmosphere branch currently uses
`L_s(mu)=(3/7)(1+2 mu)` and obeys the same normalization. These are outward
hemisphere laws for one face. For a symmetric annulus whose upper and lower
faces each have proper area `dA_proper`, the emitted spectral power is

```text
dL_lambda,i = 2 F_lambda,i dA_proper.
```

The leading factor two counts disk faces; the `2 pi` in the angular integral
instead integrates azimuth over one outward hemisphere. They must not be
identified or applied twice.

The body reference may use the standard color-corrected thermal spectrum

```text
F_lambda,body = pi f_col^-4 B_lambda(f_col T_eff),
```

whose full wavelength integral is `sigma_SB T_eff^4`. This property does not
define the skin or corona spectra.

## What Production Profiles 5/6 Currently Do

Both active thin-spectral and hybrid profile paths normalize hot branches to
an emitted-frame 380--750 nm CIE/linear-RGB luminance proxy. This is valuable
for observer independence, but it is not a bolometric ledger. The current
paths then apply additional positive factors such as `bodyHeat`,
`sourceScale`, `skinDissipationLift`, and `localDissipationLift`; the atlas path
can also add skin radiance outside the normalized three-branch fractions.
Neither path carries `F_advected` or a source-owned `F_acc` through those
branches.

Therefore `fBody+fSkin+fCorona=1` currently means only that three heuristic
weights were normalized before other gains. It must not be cited as
`F_body+F_skin+F_corona=F_acc`.

The public profile mapping remains:

| Source | Internal profile | Absolute bolometric claim | Scientific promotion |
| --- | ---: | --- | --- |
| `canonical-visible-disk-v1` | 5 | forbidden | false |
| `cinematic-physical-disk-v1` | 6 | forbidden | false |
| `physics-constrained-cinematic-disk-v1` | 6 | forbidden | false |

These sources may still be rendered with the `scientific` presentation only as
explicitly labeled surrogate radiance diagnostics. The clean source reference
for current scientific work is `thin-disk-visible-reference`.

## Stage-0 Validation Meaning

The executable validator uses prescribed test-only normalized Planck shapes to
exercise the generic ledger over several fluxes, advected fractions,
temperatures, and branch splits. The test temperatures are numerical fixtures,
not proposed skin/corona physics. It also checks wavelength- and
frequency-domain normalization with the required Jacobian, color-correction
conservation, both production limb laws, symmetric two-face power, invalid-ledger
rejection, source-code signatures of the current visible proxy and extra gains,
CLI/GUI disclosure, and the machine policy flags.

A passing validator means:

- the Stage-0 equations and SI-unit reference close numerically;
- the current non-bolometric implementation is detected;
- an accidental absolute-energy/scientific promotion claim in the tracked
  policy, registry, GUI summary, CLI help, or this contract fails closed.

It does **not** mean profiles 5/6 conserve physical accretion power.
The JSON is a promotion-audit policy, not a runtime authorization system or a
self-authenticating image format. The executable still permits the
`scientific` presentation for an explicitly labeled surrogate, so a reviewer
must retain the source metadata and this validator report with any result.

## Remaining Promotion Blockers

- Select a physical skin/corona dissipation and spectral model with declared
  plasma assumptions, rather than fitting the visible image.
- Connect `F_acc` to the same Page--Thorne/NT or replacement disk solution used
  by the production source and carry a physical `F_advected` where applicable.
- Export per-cell and annulus-integrated production ledgers in SI units.
- Normalize every production branch over the full emitted spectrum and verify
  the flux-to-intensity angular closure on GPU output.
- Add radial/spectral resolution convergence and an independent spectrum or
  energy-budget comparison.
