# Native HDF5 Runtime Sampling Contract V1

This contract freezes the reference semantics for the strict format-2 renderer
path that queries HARM/KHARMA primitives in their native FMKS grid at every
radiative-transfer sample. It is an activation contract for that narrow path,
not promotion of the whole renderer. `scientificPromotion` remains false.

## Claim boundary

There are two different statements that must never be merged:

1. Legacy format 1 stores derived `beta`, fluid-frame `b`, and `Theta_e` on a
   cylindrical output grid. Its off-node samples are not native primitive
   interpolation, so its runtime exactness claim remains false.
2. Strict format 2 stores only the native float32 HARM primitives in C order:
   `(RHO,UU,U1,U2)` and `(U3,B1,B2,B3)`, exposed to Metal as
   `width=x3,height=x2,depth=x1`. Metal fetches eight source texels and applies
   one explicit float trilinear weight set before any nonlinear closure.
   The sidecar records `memoryOrder=[x1,x2,x3,channel]`, native shape and Metal
   extent explicitly, and asserts that no logarithm, floor, clamp, smoothing,
   crop, or resampling transform was applied.

Format 2 may set `runtimePrimitiveFirstOrderingProven=true` and
`runtimeNumericAgreementWithinDeclaredBinary32Tolerance=true` only after a
per-product actual Apple-GPU readback agrees with the binary64 oracle within
the fixed contract envelope, all mandatory mutations are detected, and the
report SHA plus byte-exact 128-byte native-grid payload SHA are bound into the
sidecar. It must simultaneously record `runtimeMathematicalExactness=false`:
the binary32 closure has measured nonzero error. The builder alone writes the
two positive claims as false; absent or stale attestation fails closed.
Activation also requires the attested renderer-source aggregate to equal the
source aggregate in the safe-precise executable-adjacent executable/metallib
pair manifest.
An explicit `BH_METALLIB_PATH`, a bundle fallback, a stale product pair, or a
preview-fast-math binary is rejected for format 2.

## Coordinates and units

The source is a uniform single-level KHARMA/iharm FMKS grid over spherical
ingoing Kerr--Schild coordinates, with signature `(-,+,+,+)` and geometric
units `G=c=M_BH=1`. Native cell centers are

```text
x1_i = startx1 + (i + 1/2) dx1
x2_j = startx2 + (j + 1/2) dx2
x3_k = startx3 + (k + 1/2) dx3.
```

For a spherical query `(r_M, theta, phi)`, the native coordinates are

```text
x1 = ln(r_M)
x2 = the unique monotonic inverse of theta_FMKS(x1, x2)
x3 = phi_KS                                      (KS query)
x3 = phi_BL + G_a(r_M)                           (BL query)
```

with periodic `x3` and

```text
G_a(r) = a/(r_+ - r_-) ln[(r-r_+)/(r-r_-)]
       = -a/sqrt(1-a^2) atanh[sqrt(1-a^2)/(r-1)],
G_a(infinity) = 0.
```

The signed shift must be preserved: `G_-a(r)=-G_a(r)`. Only `x3` is periodic.
The oracle rejects extrapolation in `x1` or `x2`; a floor, nearest-cell repair,
or silent polar/radial clamp is forbidden. The `+1/2` source-cell origin in
`x3` is part of the coordinate contract, not an optional sampling convention.

The renderer's cylindrical volume coordinates are in Schwarzschild-radius
units. Therefore a query `(R/r_s,z/r_s,phi_BL)` maps to

```text
r_M = sqrt(R^2+z^2) / rToRs,  with rToRs=1/2 for M -> r_s,
theta = atan2(R,z).
```

## Primitive interpolation and closure

The reference applies one set of binary64 trilinear weights to the ordered primitive
vector

```text
(RHO, UU, U1, U2, U3, B1, B2, B3).
```

`U1..U3` are HARM `utilde^i` in the native coordinate basis. `B1..B3` are the
constrained-transport primitives `B^i=*F^{it}` in that same basis. After
interpolation, and only then, the oracle evaluates

```text
Gamma = sqrt(1 + gamma_ij utilde^i utilde^j)
alpha = 1/sqrt(-g^00)
u^t = Gamma/alpha
u^i = utilde^i - Gamma alpha g^0i

b^t = B^i u_i
b^i = (B^i + b^t u^i)/u^t.
```

The native vectors are transformed with the exact FMKS-to-spherical-KS
Jacobian. The reference verifies `u_mu u^mu=-1`, `u_mu b^mu=0`, and invariance
of `b_mu b^mu` under the spherical-KS-to-Boyer--Lindquist vector-basis map.
The stored comparison frame is the spherical-KS normal-observer orthonormal
cylindrical triad for `beta`, plus the rotation-free fluid-frame spatial
magnetic vector whose Euclidean norm is `sqrt(b_mu b^mu)`.

Production redshift, emitted frequency, comoving path length, and pitch angle
use those authoritative post-closure four-vectors directly:

```text
q_fluid = q_mu u^mu
g = q_obs/q_fluid
cos(pitch) = |q_mu b^mu| / (q_fluid sqrt(b_mu b^mu)).
```

The cylindrical beta/b reconstruction remains a redundant consistency
witness only. Diagnostic probe V2 reads back the exact two float4 values
consumed by the closure, therefore directly exposing all eight interpolated
primitives in the order above. Each channel is compared with the binary64
common-weight interpolation using the fixed scaled error
`abs(Metal-reference)/max(abs(reference),1) <= 5e-6`; this is a measured
binary32 envelope, not a bitwise-identity claim.

The same probe reads back `uKS`, `bKS`, and direct contraction/pitch results
for four deterministic future-directed null directions: radial (`n+e_R`),
tangential (`n+e_phi`), polar (`n+e_theta`), and a fluid-rest direction within
`asin(1/4)` of the comoving magnetic four-vector. The near-B direction uses a
deterministic Gram--Schmidt transverse vector orthogonal to both `u` and `b`.
All four tuples `(q.u,g,sin(pitch),sqrt(b.b))` are compared independently with
the binary64 oracle. These four directions test qualitatively different local
contractions; they do not claim exhaustive production-ray phase-space
coverage.

The EHT R-beta electron closure is also applied after interpolation:

```text
p_gas = (gamma_fluid-1) UU
p_mag = b_mu b^mu / 2
beta = p_gas/p_mag
x = (beta/beta_critical)^2
R = (R_low + R_high x)/(1+x)
Theta_e = (m_p/m_e) (gamma_e-1)(gamma_i-1)
          / [(gamma_i-1)+(gamma_e-1)R] * UU/RHO.
```

The binary64 evaluation uses a scaled pressure form to preserve the exact
`beta=0` and `beta=infinity` limits without overflow. Floors, ceilings,
superluminal clamps, and nonfinite repairs are forbidden.

Production Metal preserves that order in binary32. It deliberately avoids the
texture unit's linear filter: an M1 Pro probe exposed roughly `1e-4` primitive
error from its fractional weights, while explicit eight-texel interpolation
reduced the analytic-fixture density relative error to `1.6e-7`, beta absolute
error to `2.8e-7`, and magnetic-vector absolute error to `1.2e-6`.

The JSON freezes one binary32 envelope for all admitted corpora, with no
fixture-specific branch: each raw primitive channel has error scaled by
`max(|ref|,1)` at most `5e-6`, scalar relative error is `3e-5`, `b^2` relative
error is `1e-4`, authoritative four-vector component error scaled by
`max(|ref|,1)` is `3e-5`, and every direction's direct contraction/pitch
absolute error is `5e-5`. In the final 192-query V2 run, the pinned Illinois
dump's largest raw-primitive scaled error was `9.85e-7`; radial, tangential,
polar, and near-B transport maxima were `3.334e-5`, `1.594e-5`, `1.978e-5`,
and `3.800e-6`. The analytic negative-spin fixture's corresponding values
were `2.18e-7`, `2.294e-6`, `8.039e-6`, `1.931e-6`, and `2.414e-5`.
These are binary32 closure/readback bounds, not claimed physical-model
uncertainties.

## Legacy derived-texture comparison

The validator reads a SHA-bound builder product when one is available. It
checks the target nodes against the binary64 primitive-first oracle, then
samples interior points with the same coordinate convention as Metal:

```text
x_R = [(R-R_min)/(R_max-R_min)]^rWarp * (N_R-1)
x_phi = fract(phi_BL/2pi) * N_phi
x_z = [(z+z_max)/(2z_max)] * (N_z-1).
```

`phi` repeats; `R` and `z` clamp. The comparison performs binary64 filtering
of the exact stored float32 texels, which isolates representation and closure-
order error from GPU floating-point filter rounding. It reports componentwise
maximum error, global normalized L2, and median/p95/max vector-relative error
for `beta` and `b`, plus `RHO` and `Theta_e` diagnostics.

The off-node difference is evidence that the two representations do not
commute. It is not assigned a cosmetic tolerance and is not hidden by tone
mapping. This remains a noncommutativity witness for format 1. It cannot attest
format 2; format 2 requires direct production-helper GPU readback.

Every number is scoped to the exact target-grid resolution, coordinate domain,
and deterministic probe corpus written beside it. In particular, the 7x8x5
cache is a coarse noncommutativity witness and must not be quoted as a normal
runtime or production-image error estimate. The validator also builds a
48x64x48 product from the same HDF5 input, current builder SHA, physical
closure, and declared cylindrical domain. Both grids are evaluated at the same
physical `R-phi_BL-z` probe points, so their ratio measures resolution
dependence on that common corpus. The two results are not a three-level
refinement ladder, do not establish an observed convergence order, and are not
weighted by the ray/sample distribution of a rendered image.

## Required adversarial tests

The validator must detect all of the following:

- omission of the native `x3` half-cell origin;
- reversal of the signed KS/BL azimuth shift;
- replacement of the radius-dependent FMKS theta inverse by `theta/pi`;
- reconstruction of `u^mu` and `b^mu` at native corners before interpolation;
- evaluation of `Theta_e` at native corners before interpolation.

It also verifies BL/KS query equivalence, `2pi` periodicity, signed-spin shift
antisymmetry, and exact native source-cell recovery.

## Provenance and result status

The preferred fixture is Illinois Simulation Data Products v3 SANE
`a=+0.5`, dump `torus.out0.05000.h5`, SHA-256
`80c258fbdae757409179b5dfcdb216ad33b9fc6d50866f441b36f08e950dc7ba`.
A present fixture with a different hash is rejected. If neither the pinned
source nor a matching cache exists, the validator may create a deterministic
analytic FMKS HDF5 fixture only under its `/private/tmp` output directory; the
report must then state `publicSnapshotUsed=false`.

The format-2 builder binds the exact source HDF5 path, byte count and SHA-256;
the `prims` dataset path, float32 dtype, shape and primitive names; both native
volume streams; the builder; and this contract. It reads and audits bounded
`x1` slabs, writes temporary products, verifies size and SHA-256, atomically
replaces the volume files, and publishes metadata last.

The actual-Metal report additionally binds source/volume hashes, the exact
128-byte native-grid payload, diagnostic probe V2's 208-byte output stride,
production Metal sources, the binary64 oracle, the validator, and the
byte-exact renderer product-pair source ledger. The diagnostic ABI is separate
from `PackedParams` and does not change the production host/GPU ABI. Host
activation re-hashes all of them, then RenderSetup compares the attested
source count/aggregate with the exact adjacent pair whose immutable metallib
bytes are loaded. The report must use
at least 96 off-node exterior-domain queries, directly compare all eight raw
interpolated primitive channels and all four transport directions, and detect
FMKS inverse, signed KS/BL shift, texel origin, axis order, channel order,
vector closure order, and electron closure order mutations.
For a public-data run, both the coarse producer report and the freshly built
48x64x48 product must name the repository builder SHA observed during
validation; a stale but otherwise valid cache is rejected.
Its strongest allowed status is
`PASS-SCOPED-NATIVE-HDF5-RUNTIME-SAMPLING-ORACLE / FAIL-PROMOTION`.

Run:

```bash
python3 scripts/validate_grmhd_native_runtime_sampling.py \
  --out-dir /private/tmp/bh_native_hdf5_runtime_sampling_oracle

python3 scripts/validate_grmhd_native_runtime_metal.py \
  --source /path/to/torus.out0.05000.h5 \
  --meta /path/to/native-meta.json --source-kind public \
  --out-dir /path/to/native-metal-gate --queries 192 --attest-meta
```

An environment without NumPy and h5py must install or select those validation
dependencies; it must not silently downgrade to a metadata-only pass.

## Remaining blockers

- Legacy format 1 remains a derived-field/cylindrical surrogate and cannot use
  the format-2 exactness claim.
- Format 2 is one frozen fast-light snapshot. A pre-blended or repaired HDF5
  product is not source-faithful and is rejected by strict native admission.
- Slow-light source-time mapping and temporal interpolation are absent.
- There is no common full-image/spectrum/flux equality against IPOLE and
  Blacklight for this runtime representation.
- Polarization, Faraday terms, a nonzero incident boundary, and absolute
  observer calibration remain out of scope.
