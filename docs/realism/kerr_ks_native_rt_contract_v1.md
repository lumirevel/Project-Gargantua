# Direct Kerr--Schild Native RT Contract V1

## Claim boundary

KS-RT-1 validates a direct local radiative-transfer bridge from a Cartesian
ingoing Kerr--Schild ray state to a native HARM/FMKS fast-light sample. It does
**not** switch the production renderer, change `PackedParams`, add a Swift
production buffer, or replace the frozen Boyer--Lindquist RT dispatch. The
Metal kernel exists only with
`BH_ENABLE_KS_NATIVE_RT_PROBE=1` and must be absent from a default metallib.

Every successful result is therefore `PASS-SCOPED`:

```text
productionCutover = false
scientificPromotion = false
polarizedTransfer = NOT-TESTED
slowLight = NOT-TESTED
imageIntegration = NOT-TESTED
publicSnapshotAgreement = NOT-TESTED
```

## Fixed conventions

The probe uses `G=c=M=1`, signature `(-,+,+,+)`, and subextremal signed spin
`|a|<1`. Its event and canonical backward-ray covector are

```text
X_cartKS = (T,x,y,z),
q_cartKS = (q_T,q_x,q_y,q_z),
q = -k,
qObs = q_mu uObs^mu > 0.
```

The existing KS-GEO-3 bridge maps this state once to

```text
X_sphericalKS = (T,r,theta,phiKS),
q_sphericalKS = (q_T,q_r,q_theta,q_phi).
```

The direct path retains the sign and affine scale of every canonical
component. It must not use a BL azimuth shift, divide a covector by `Delta`,
reconstruct Carter data, project onto the null surface, force a momentum sign,
or replace an invalid contraction with a fallback.

## Direct format-2 sample

The source texture is the fixed format-2 pair

```text
vol0 = (RHO,UU,U1,U2)
vol1 = (U3,B1,B2,B3)
```

with C-order source memory `[x1,x2,x3,channel]` exposed to Metal as
`width=x3`, `height=x2`, `depth=x1`. The native coordinates are

```text
x1 = ln(r),
theta = thetaFMKS(x1,x2),
x3 = phiKS.
```

`x2` is obtained by a fail-closed monotonic inverse on the declared
cell-center support. `x3` is periodic. All eight primitive channels use one
common explicit binary32 trilinear query; derived velocity, magnetic field,
and electron temperature are closed only after interpolation.

The authoritative fluid variables are the resulting spherical-KS HARM
four-vectors `uKS` and `bKS`. The local contractions are

```text
qFluid = q_mu uKS^mu > 0,
g = qObs/qFluid,
nuEmit = nuObs qFluid/qObs,
b2 = g_mu_nu bKS^mu bKS^nu,
cosPitch = |q_mu bKS^mu|/(qFluid sqrt(b2)).
```

The homogeneous null residual is `|2H|/sum(abs(H terms))`; no one-unit floor
is permitted. The comoving path element is

```text
dLCom = qFluid dLambdaMeters.
```

Consequently, under the exact power-of-two affine gauge

```text
q_mu -> c q_mu,
qObs -> c qObs,
dLambda -> dLambda/c,
```

`g`, `nuEmit`, pitch, `dLCom`, optical depth, and the local emitted observer
intensity must remain invariant.

## Source and classification policy

Primitive interpolation and HARM closure may depend only on the source event,
native grid, and primitive textures. Changing the ray direction, `qObs`, or
observer frequency must not change `RHO`, `UU`, the primitive vectors, `uKS`,
`bKS`, or `Theta_e`.

Classification is separate from validity. Outside native support, the
Dexter-fit domain (`Theta_e<=3` or `nu/nuCritical<=1`), and the
`sigma=b2/rho>1` source mask are distinct valid classifications. Malformed
headers, unknown flags, nonzero reserved lanes, NaN, a non-null ray, an
invalid observer control, and a sign-flipped `q` fail closed and are not
relabelled as zero emission.

The finite homogeneous Cartesian null gate is evaluated before coordinate
conversion or source-support lookup. Consequently, a combined non-null and
outside-support input is an invalid ray, never a valid outside-support
classification. Source availability must not hide a phase-space error.

## Validation-only ABI

`KSNativeRTProbeInputV1` is 96 bytes and
`KSNativeRTProbeOutputV1` is 320 bytes. Both are little-endian, 16-byte
aligned, versioned, and contain checked reserved lanes. A separate input-count
buffer guards every read and write. The output preserves stage status and the
four independent classification lanes rather than returning only a beauty
value.

The default build must not export `kerrKSNativeRTProbeV1`. An enabled build
must expose it without changing any production ABI or dispatch. Kernel-specific
AIR helper-name metadata may attest the presence of the Cartesian-to-spherical
KS bridge, direct `phiKS` sampler, and direct `qKS` local binder. It cannot
prove helper absence because the optimizer may inline static functions.
Authoritative negative evidence therefore comes from macro-expanded direct
function bodies: the normal preprocessing artifact must exclude the BL shift,
legacy BL local binder, `Delta` inverse, and Carter helpers. The compiled
`phi-as-BL` negative control must contain the forbidden shift in its
preprocessed sampler and produce a detected readback mutation.

## Frozen BL path and admission-policy difference

KS-RT-1 does not refactor the existing BL sampler or local-state function.
Their exact ticket-start function-body hashes are

```text
rt_covariant_native_harm_sample_v1:
  2a5c8e60f0c4dd84bfffc55befb389ec50ba0b4d623d0d4364b46b67876ebd67
rt_covariant_local_state_v1:
  1e6011798641d5559999373b83e7235d045bf62c0fa3d3658aebc8b83c1afddb
```

The direct validation path uses the component-normalized, scale-homogeneous
magnetic admission policy selected by `KS-RT-MAG-1`. With

```text
bScale = max(|bKS components|, |bFrame components|)
bKSUnit = bKS/bScale
bFrameUnit = bFrame/bScale
```

the admitted nonzero residuals are

```text
|u.bKSUnit|/sqrt(bKSUnit.bKSUnit)
|bFrameUnit2-bKSUnit2|/max(|bFrameUnit2|,|bKSUnit2|).
```

The exact-zero branch requires every magnetic component to be exactly zero.
The frozen BL path still uses absolute `|u.b|` and a one-unit denominator
floor for its frame residual. Thus their closure equations may agree on
ordinary states, but their admission policies are not bit-identical.
`KS-RT-MAG-1` resolves the policy choice and validates it from `2^-60` through
`2^60`; production cutover is now blocked by the separate integration and
full signed-spin, event, image, and external-code corpus, not by an undecided
magnetic policy.

## Evidence and limitations

The actual-Metal gate is
`scripts/validate_kerr_ks_native_rt_metal.py`. It automatically selects an
already-installed NumPy/HDF5 Python runtime and never installs packages. It
creates a deterministic synthetic HARM/FMKS HDF5 fixture, exposes its raw
primitive tensor as format-2 RGBA32Float textures, dispatches Apple Metal, and
compares readback with independent binary64 coordinate, interpolation, HARM
closure, Hamiltonian, `q.u`, `q.b`, pitch, unit, and scalar-step calculations.

The corpus includes an ergoregion row with negative, near-zero, and positive
`q_T`; a direct near-horizon KS row; off-node and periodic-seam samples;
`phiKS+/-2pi`; affine rescalings; observer/source-independence groups; outside,
Dexter-domain, and sigma classifications; and malformed fail-closed rows.
Deterministic repeat readback and seven deliberately over-dispatched guarded
threads are required. Seven compiled mutations cover BL azimuth, Cartesian
covector misuse, `abs(q_T)`, Euclidean `q.u`, observer-dependent source, and
Euclidean path length, plus removal of the pre-source Cartesian null gate.

The V1 numeric corpus uses only `a=+0.6`. The equations retain signed
subextremal `a`, but KS-RT-1 does not execute `a=0`, negative spin, or a signed
spin sweep. No signed-spin validation claim follows from this report.

Binary32 `phiKS+/-2pi` periodicity is bounded by the fixed primitive and
four-vector tolerances. Bitwise equality is not claimed: normal addition and
subtraction can differ by one ULP, and the validator must not snap or discard
the winding to manufacture equality.

The synthetic HDF5 is split by the validation harness; this is not evidence
for the app's production HDF5 loader or a public Illinois snapshot. The
combined gate independently checks the scalar step using read-back
coefficients, while independent Dexter coefficient equality remains owned by
the thermal-synchrotron benchmark. Exact extremality, slow light, polarized
transfer, Faraday terms, event-boundary integration, image formation, and
absolute-flux agreement remain outside this contract.

The canonical local report is written to:

```text
/private/tmp/bh_kerr_ks_native_rt_metal/validation.json
```
