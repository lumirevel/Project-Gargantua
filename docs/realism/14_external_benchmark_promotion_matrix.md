# External Benchmark Promotion Matrix

Status date: 2026-07-28 (Asia/Seoul)

This document defines the external evidence needed before any renderer path is
described as a scientific black-hole simulation. It audits the evidence found
in the current worktree and separates a passing local regression test from a
passing independent-code benchmark.

The governing rule is:

```text
No benchmark is promotable unless the observable, physical domain, reference
revision, inputs, build, convergence study, and output hashes are all frozen.
```

The references below are independent executables or primary published tables.
They are not implementation dependencies and their source is not to be copied
into the Metal renderer.

## Status vocabulary

| Status | Meaning |
| --- | --- |
| `PASS-SCOPED` | The recorded command passed, but only for the explicitly stated observable and domain. It is not whole-model validation. |
| `FAIL-PROMOTION` | A command may pass locally, but required independent evidence or physical scope is missing. |
| `FAIL-RUN` | The latest audited command/result failed. |
| `NOT-RUN` | A suitable reference is identified, but there is no result in the worktree or audited temporary evidence. |
| `BLOCKED` | The production code does not yet expose the physical state needed for a meaningful comparison. |

`/private/tmp` is ephemeral. A result found there is useful audit evidence, but
is not publication-grade provenance until its compact manifest and metrics are
copied into a versioned evidence directory or immutable artifact store.

## KS production thin surface (2026-12-03)

Kerr razor-thin surface renders now default to the outgoing Cartesian KS
chart (`--kerr-chart auto`), with a certified-by-DP5 plane event and the
shared BL emission commit; see `kerr_ks_production_thin_surface_v1.md`.
Status: `RENDER-DEFAULT / FAIL-PROMOTION`.  Evidence: a BL-vs-KS
cross-check, an independent binary64 Mino-time reference
(`validate_kerr_thin_surface_mino_reference.py`, `PASS-SCOPED` for six KS
cases including a=0.998 and near pole-on; 100% terminal-class agreement, p99
relative `g` error <= 1.2e-5), and the pinned-SIM5 NT source benchmark
(`PASS-SCOPED`).  No external geodesic comparator (Blacklight/Gyoto/SIM5) has
been run on the KS disk path yet; paper-grade admission, observer worldlines
and volume sources stay on BL.

## Current default-off KS event integration (2026-07-28)

The current source wires the opt-in `cartesian-ks-candidate` renderer to a
horizon/escape-only event certificate.  Its production sequence is a fast
outward-binary32 Bernstein root-free proof, then a constant-storage global
strict-monotonicity fallback at target depth 42 through maximum depth 48, then
a fresh K-aware fractional DP5 commit.  Ambiguity retries the untouched parent
at half step and fails closed at the minimum step.  The legacy integrator
remains the default, no disk/source event is enabled, and scientific promotion
remains false.

The current benchmark state is deliberately split:

| Scope | Current status | Evidence boundary |
| --- | --- | --- |
| Exact-rational thin-event oracle | `PASS-SCOPED / FAIL-PROMOTION` | 18 fixtures and 12/12 checks pass at `/private/tmp/bh_ks_event_exact_integrated_20260728/validation.json`, SHA-256 `a6c10986a4dd647207429b99c5777cf5543840c57c806d9e1b8d4522993a58cd`. This is an exact fixture-polynomial oracle, not binary32 Metal or a continuum geodesic. |
| Binary64 Cartesian-KS foundation | `PASS-SCOPED / FAIL-PROMOTION` | The refreshed 62-fixture metric/RHS/trajectory reference passes at `/private/tmp/bh_ks_cartesian_reference_after_cert_20260728/kerr_ks_cartesian_reference.json`, SHA-256 `a41debd07dde9adf76af88b1050ef41b68707067fe7ed2b89fefee039623d626`. It does not execute the renderer certificate call chain. |
| Source-current Metal | `NOT-RUN / FAIL-PROMOTION` | Safe-precise probe-on and probe-off source compilation passes, but the host still returns `MTLCompilerService` error 141 during runtime pipeline initialization. The production-radial probe and live candidate renderer have no source-current Apple-GPU result or branch-reachability sidecar. |
| V2 Blacklight primary candidate | `PASS-SCOPED / FAIL-PROMOTION`, predecessor only | `/private/tmp/bh_kerr_ks_primary_candidate_blacklight_v2_20260728b/kerr_ks_primary_blacklight_report.json`, SHA-256 `58cee9fe59fa1b62911354808bab88a401a5784b58359527bc3a4bcf28d5a7ac`, predates the certificate integration. It cannot validate the new fast/monotone/direct call chain. |
| V2 Apple-GPU trajectory | `PASS-SCOPED / FAIL-PROMOTION`, predecessor only | The 106-row report at `/private/tmp/bh_kerr_ks_trajectory_metal_v2_20260728_escalated/validation.json`, SHA-256 `43acf93afd6b911217e0890c7404cb78af41ae21bff1847b61a745a4765d0280`, used the earlier bounded event scan and likewise predates this integration. |

The production certificate is not a continuum enclosure.  It proves
properties of the represented binary32 cubic-Hermite position surrogate, and
there is no independent bound on the surrogate-to-continuum geodesic error.
Fresh direct DP5 is an event-state commitment check, not a no-event proof.
Consequently current-source Apple-GPU execution, live renderer reachability,
an independent Blacklight/Gyoto/SIM5 comparison of the new terminal decisions,
and continuum-geodesic certification all remain required before `GEO-KS-1`
promotion.

## Latest complete frozen V11f evidence (2026-07-27)

This block supersedes the V8/V10 product identities below only for the tests
explicitly rerun here.  It predates the 2026-07-28 KS event-certificate
integration and is not source-current evidence for that call chain.
Historical entries remain failure-and-repair records, not current-product
claims.

- The current safe-precise Release triplet is frozen under
  `/private/tmp/blackhole_frozen_products_final_v11f_20260727/`.
  Executable, metallib, pair-manifest, and 71-file source-aggregate SHA-256
  values are
  `2c6b9f763b24892e0d9cf006cb1947bc7e50fedc23a7fd8d11ca7152eb0fa2da`,
  `9c1755c6cef21fa7f1711404daad951a94ebd6288a30c05a03331728792cd86b`,
  `19f6bf372e2408d5e4825d578563d701191ca83338b9ed24fb89b2f5e8fc4db1`,
  and
  `967546cf5d839fb6c8d6ecb97fe869920576bfecff5ce1ecec0f82227167250e`.
- The strict RT-COV-1b public-snapshot candidate now completes all `256/256`
  physical terminals at `h/M=0.04/0.02/0.01/0.005`: `37` horizon and `219`
  escape, with no invalid, unset, step-limit, or adaptive-reject terminal.
  Fine-to-finest intensity NRMSE is `1.4615257e-3`, integrated-flux relative
  difference is `6.9275969e-5`, maximum relative pixel difference is
  `9.651294e-4`, and hit/terminal topology is unchanged. No strict observed
  order is claimed. Report/artifact/final-manifest SHA-256 values are
  `050bc81c07fc97a3fe85dcad280abba297fcbe7c33dcbce5fd4f6d433767241f`,
  `3d599e63884ac90eb8ec35810d0ac0a81daffa88a0afe2bb3500e5453c026102`,
  and
  `dbc13ed70d61bd2645d72134567e0486b210fb9acba1839d8d41082fd4563503`.
- The former near-horizon reason-7 failure is repaired by a
  cancellation-resistant Carter turning-point reconstruction and exact
  binary32-packed-spin replay. The archived production selector replay is
  `PASS-SCOPED-REASON7-DIAGNOSTIC`, report SHA-256
  `0d54efaf7c3456f7e6c08868a0e536f55a01d250614174f26ea6b9ed417caf2d`.
  Pinned SIM5 independently checks the reconstructed momenta and constants;
  its report is `PASS-SCOPED-CARTER-MOMENTUM-SIM5`, SHA-256
  `a44d9a98d2d7a8ef5b3e9681f88b778fb031fcb4d57088cc0655070e8a20611a`.
- `GEO-2` was freshly rerun against pinned grtrans/geokerr. The exact opt-in
  function-table delta is three validation kernels and zero production
  kernels; hook-off/on ordinary Kerr and Schwarzschild products remain exact.
  All hard gates pass. Across the five finest rays, maximum event-radius and
  future-4-momentum relative errors are `2.621799e-6` and `6.321313e-6`.
  Metrics/manifest SHA-256 values are
  `7ca78a540145acf7a1921a96c18778b41efa86749f0e86bdcb99d7fd7c953392`
  and
  `95d513b8fd1182c2314e973d0d6a06a8e647c824cd76d2aa374be6b82d49b0d3`.
- The hot-domain Dexter coefficient is now rerun from the pinned unmodified
  IPOLE/Symphony functions. The external binary64 grid has 162 rows; the Metal
  probe has 223 rows, including 75 successful evaluations, 133 exact-zero
  domain exclusions, and 15 invalid controls. The 31 common fit-evaluated
  rows have maximum direct Metal/IPOLE `j_nu` relative error
  `2.553596e-6`. Report/manifest SHA-256 values are
  `92a593ee37f76bcea6c9164d4f52b9eb7d4d29368103c450473a1b9b84a7e4fb`
  and
  `1605c80cf9036fe18a122729b35637f5d04ac12b3e6ff1609e357c333098fc2b`.
- A new full-camera launch unit consumes the pristine Blacklight checkpoint
  event, observer, image axes, observer-frequency factors, and all 256
  pixel-center covectors. The opt-in Metal Cartesian-KS launch agrees with
  maximum scaled covector/vector errors `1.508107e-7/1.448174e-7`.
  Half-pixel, reflection, affine-sign, frequency-scale, and null-axis
  mutations are all detected; the default metallib omits the kernel. This is
  `PASS-SCOPED-BLACKLIGHT-KS-CAMERA-LAUNCH`, not a production-camera or
  trajectory claim. Report/manifest SHA-256 values are
  `486a78927df24b7391dca9e5ef80f581ee798d3e6e9d094391d84232b5b9f8ff`
  and
  `72870fe233629c9371002be97ed9b893025b111e16b9fb52d46d8d72b27cbe2e`.

The common evolved-snapshot comparator still remains `FAIL-PROMOTION`.
Project/reference native FMKS sampling, electron-density/constants, complete
coefficient/domain policy, boundary orientation, terminal/source maps,
optical depth, pixel solid angle, and Jy outputs are not one identity
contract. These scoped camera and coefficient passes must not be combined
into an unscored whole-image equality claim.

## Current frozen slow-light candidate

**Admission note (2026-07-26):** slow-light artifact-integrity code changed
after this product was frozen.  The hashes below therefore identify historical
numerical evidence, not the current-source admission product.  Do not cite this
block as current branch evidence until a fresh Release build is frozen and all
listed gates are rerun against that exact triplet.

This historical observer-time evidence is bound to one exact Release
`safe-precise` product rather than mixed across builds:

- executable:
  `c70b35d24f727d6b611a96850a29951c0f0bcc3a362f94feab9ebdb435dc4b72`
- metallib:
  `2de64be8d56c6754de2d6053786f35fc53f792ba1f23451433f9762714d67106`
- pair manifest:
  `522957145892797cf7b7ed0be7b06839221d3f95f4ad4a775f31e3cdcfffb169`
- 67-file source aggregate:
  `760eb04a4ce6c93b28c55a1ea8ede79d190124bd20d9cfcfa6aac5a340499f6a`
- immutable freeze manifest:
  `dfc867656dc3cdc80eb05f11c114d279cef1a1536260d8be8d7aca28e35c9e7a`

`OBS-SLOWLIGHT-TIME-1` is `PASS-SCOPED / FAIL-PROMOTION`. The internal
signed-time/readback gate passes 22/22; report SHA-256 is
`c1fb1265c809e812331655b0aac7952e83fe433cbaff08788870823acea86621`.
The production equation is
`t_emit/M=t_obs/M+CollisionInfo.ct/(0.5*rs)`, with the signed backward-ray
delay retained. The frozen stationary fast/slow/readback renders are
byte-identical, and the validation-only periodic source clock proves that the
emission time can drive a spatially uniform dynamic source without using
observer direction, radius, azimuth, or shear as a source parameter.

The external Gyoto benchmark executes every fine-production disk hit in a
predeclared 24x16 Schwarzschild and signed-Kerr `+-0.7` raster, rather than a
post-hoc selected handful. Gyoto recovers all 929 production hits at three
step sizes with zero refinement failures. Production `h/h2` also has zero
terminal-status mismatches. Maximum production/Gyoto discrepancies are
`5.260e-4 M` in signed light time, `5.279e-4 M` in emission time,
`3.637e-4 M` in radius, `4.371e-8 rad` in theta, and `2.106e-5 rad` in
wrapped phi; maximum `E,L` relative drift is `7.066e-14`. Evidence:
`/private/tmp/bh_observer_slow_light_gyoto_goal_current/attempt5/observer_slow_light_gyoto_benchmark.json`,
SHA-256
`3532ee29161ea5c97ed8048b76089d35888d010d49112ba0187ae5cac604c216`.

The allowed claim is deliberately narrow: external agreement for signed
emission time and the first admitted Page--Thorne razor-thin disk event in
that corpus. The benchmark does not compare radiance, spectra, polarization,
hit-mask completeness, horizon terminals, returning radiation, volume/GRMHD
timing, arbitrary dynamic sources, or camera interpretation. Therefore broad
observer and full-renderer scientific promotion remain false.

The same product re-passes the two independent transported-worldline families
and the local camera comparison:

- Motion4D report SHA-256
  `babf06c6cc50d6f5a13924ff9dc8b99939c8e56c8d463231ce445164c8ae3299`;
- Gyoto worldline report SHA-256
  `81af4e1dbd3aa398f61c961d305f6184812ef421de919497f5b0325babd166e4`;
- combined apparent-rotation report SHA-256
  `a7a65ceb96fa6508da253ebb207291489ad4ef6584ade9773e0e0206b3081d1f`;
- pbrt-v4 report SHA-256
  `2c8e1c74b308253fc992ce786d337019ad06c43ed8e9ca03e9b4191dd9361937`.

The current MRI evidence is likewise scoped. Release-safe cached HDF5 source
refresh is byte-identical to a forced full retrace and `51.56x` faster (report
SHA-256
`3168f3eb979a7058d4d6fe0a7416c34dc465e21f2c5064449056fcbbec04ad15`);
144x80 GUI-equivalent playback reaches `147.78 fps` (report SHA-256
`6422a61392c140d2b52efd49dad99e18793cf1ea6ed8d8d285664e028dafdfa3`);
and the face-on artifact guard rejects renderer-created low-order spiral power
(report SHA-256
`f309fbdbb15c1006c37f9529a2c382e033495023a738518b0b08dba57cadd19a`).
The fixture remains axisymmetric and supplies no global MRI morphology, so
these are artifact, transport-cache, and runtime results rather than MRI
physics promotion.

## GRRT-P0-01 pristine Blacklight checkpoint identity

The prerequisite external-artifact gate now passes for pristine Blacklight
commit `a7c721529d45a767ae51b9b965ebb93483fd1995`. It requires a source rebuild
that is byte-identical to the frozen executable; omitting that attestation
exits nonzero. A requested Docker tag is inspected once, and the ABI probe,
rebuild, and both reference executions use only the verified
content-addressed image ID. The snapshot, archive, executable, contract,
parser, and harness identities are checked before and after execution.

The preferred actual report is
`/private/tmp/bh_blacklight_checkpoint_identity_p1_tag_to_digest_20260726a/blacklight_checkpoint_identity_report.json`,
SHA-256
`dc6ca9dbc0be6b1fd02302269680d1ff8797bab3ab02dc18ad892c09708eb166`.
Its final manifest contains 28 verified files and has SHA-256
`9270efc025e4ddb4b4bfa56d1d15ae9f9412daded6374b9b22e4fc25ea731178`.
The strict parser checks 9 geodesic/checkpoint arrays plus 4 sampling arrays,
native ABI, storage-slot consistency, and exact EOF. Truncation, trailing
bytes, opposite endian, header-dimension, geodesic/sample-slot, invalid-bool,
and source-hash mutations are all rejected. An independent full rerun report
has SHA-256
`ad41d2978ca69972dca6c1f048365eeec5b1f1bf095b8e01fe6031b3a1d57ec3`.

This is `PASS-SCOPED` only for pristine Blacklight artifact identity. It
deliberately does not execute cross-code numerical scoring and does not
establish project ray, coefficient, terminal, radiance, optical-depth, or flux
equality. Scientific promotion remains false.

## Authoritative V8 evidence baseline

This block supersedes every later use of `current-source`, V5/V10/V11, or an
older temporary product hash. Those older entries are retained only as the
failure-and-repair history; they are not the product to cite in a new claim.

- The exact Release product is the adjacent executable/metallib/pair-manifest
  triplet with SHA-256
  `cba9380847e6390216c538e390717eec25a030554a991d09a648f1ee65582a92` /
  `f4958274af400923b829bc828c26f6828f5ba4cebf8ef8e352905694c5c4e50b` /
  `6931039150a26aa1bc5acf46935c060dd3cd47b90602fdaa314dfb68cf5bbf13`.
  Its 67-file source-ledger aggregate is
  `8313e3e1a55d09cfb21d04a118dade46771ed0aae0476441a5aa08fb4df4741e`.
  Product-pair freshness passes 59/59 checks (report SHA-256
  `8836d8457471c106be0a6d4d2ba27d7b27d0fadff20e7685a51598eba7267829`),
  and six independently compiled actual-triplet cross-cases pass (report
  SHA-256
  `78a1f875a3fd37b3b4ea36ba9ee4ed7863e99cf41c4fbc32732793afde1121c9`).
- `GEO-2` is `PASS-SCOPED / FAIL-PROMOTION` for five pinned grtrans/geokerr
  rays at `a=0.9`, `mu=0.5`, from one finite common checkpoint to the first
  equatorial crossing. All 31 hard gates pass. Metrics/manifest/report SHA-256
  values are
  `f0fc4f21c19b6ff02961aacbc764176c172955480dfc6c0380f2b3b2380d133b` /
  `55b14513e986dbdd04c94117f89d6f8b00dc3970f2d002ac1bf953c593c20df2` /
  `99eea47cf6f9c2e1cae2b7232f750b7b5f3a563cbe20550baa440d2b992846fc`
  under
  `/private/tmp/bh_grtrans_ray_equality_v8_authoritative_v3/`.
- `OBS-1` has two independent transported-worldline families for the declared
  circular/accelerated-circular corpus: Gyoto `1/2`, Motion4D `2/2`. The
  authoritative Motion4D result is
  `/private/tmp/bh_motion4d_worldline_v8_authoritative_arm64/observer_worldline_motion4d_benchmark.json`,
  SHA-256
  `8bae2dd639b9e6c07a8ba4d20a06e999c3119901acedfbafbf197a679bc6834b`.
  Broad OBS-1 promotion remains false.
- The post-V8 apparent-attitude candidate binds both external families to one
  exact safe-precise production triplet and independently reconstructs every
  event-local attitude/roll diagnostic. The combined 12-gate report is
  `/private/tmp/bh_observer_apparent_rotation_v6_hardened/observer_apparent_rotation_validation.json`,
  SHA-256
  `7ad0cd9b5f1b9c7fe14953175afd0d6fd81516a09ba55c4b08476061ab693184`.
  Its required Gyoto/Motion4D report SHA-256 values are
  `eac7fde30592415208b01654773d837ca7b3964c9b0f7543a52e22afcced82b7`
  and
  `838234e37992ca03c52743dbd39933503800dc3996aeaabc57ce63261f06ca65`.
  This supersedes neither the immutable V8 identity nor the remaining broad
  OBS-1 blockers.
- `CAM-0` is `PASS-SCOPED / FAIL-PROMOTION` at
  `/private/tmp/bh_pbrt_camera_v8_authoritative/camera_pbrt_benchmark.json`,
  SHA-256
  `7e18603048a8881eea69e2f115809de00cea86f19726687cdac72c0d99ffd00a`.
  It verifies production pinhole launch and pbrt-only thin-lens references,
  not a production finite aperture, `RealisticCamera`, or measured sensor.
- MRI profile 7 is an artifact-safe visualization path, not a physical global
  MRI solution. The 512-square morphology guard has SHA-256
  `70aa95461a44be038f725e1f66f14f30c04c438a70f8d2eb74a03a6c9cc6f060`.
  At 144x80, Release safe-precise measures 8.6509 fps; PreviewRelease measures
  26.2376 fps but is explicitly non-scientific. Certified radiative-`T_eff`
  HDF5 proves only monotonic source response, not MRI morphology.
- Consecutive evolved KHARMA SANE `a=0` dumps 5010/5011 pass a separate exact
  V8 two-input render/terminal audit (17/17 aggregate checks, report SHA-256
  `db8d061a2596e59645a72c98991e0d4ee274593b15049fc023b8b801cca4f618`).
  This is source-dependent diagnostic-response evidence under an uncalibrated
  code-unit closure, not temporal convergence or a common GRRT benchmark.
- The fresh completion audit has no failed executable child commands and
  intentionally fails only the four broad promotion requirements recorded in
  its requirement table. Report SHA-256 is
  `3ab058745f8e917b7c04713ed283de26e1c77f1bac0ca33c0830f68646e0cfe2`.

## Post-V8 Phase 2, endpoint, and MRI candidate

The following evidence belongs to a dirty current-source candidate and is not
part of the authoritative V8 triplet. It must not be paired with V8's
executable, metallib, pair manifest, or grtrans results to manufacture a new
frozen-product claim.

- The clean current candidate is internally bound as executable
  `4d54c383...`, metallib `f131e699...`, pair manifest `a99bac42...`, and
  67-file source aggregate `acf3bd72...` under
  `/private/tmp/BlackholeDD_endpoint_step_fix_v5/Build/Products/Release`.
  The freshness report SHA-256 is
  `9ee115c4ef4208f2a36461266d2bd1683df2c56fcc3f98e6766203321a149974`.
  This binds internal post-V8 evidence but contributes no external family or
  promotion vote in this matrix.

- The production Kerr launch constructor now uses the observer-frequency
  chart `q_hat_mu=q_mu/(q.u_obs)` and retains signed `q_t` and `q_phi`; it does
  not divide by `E_infinity=q_t`. The opt-in actual-Metal probe exercises the
  shared production constructor and RHS over 2,079 rows. It passes initial
  scaled nullness (`1.842351e-6` maximum), Carter/radial identity
  (`1.728535e-6`), observer normalization (`1.609325e-6`), ZAMO frequency ratio
  (`1.788139e-7`), positive affine rescaling, malformed-row fail-closure, and
  deliberate `abs(q_t)`/`q_t=1` mutation gates. Its closest finite binary32
  cancellation neighborhood has `|q_t|=1.749959e-8`. Evidence:
  `/private/tmp/bh_v5_kerr_signed_launch_phase2_clean_20260721/report.json`, SHA-256
  `0843316c5735673a7725590116b029a95fb8baa47f9f83db6433de213cb777b2`.
  Its current-source hashes are `gr_math.metal=51e9a771...` and
  `volume_rt.metal=6134775f...`.
  Status is `PASS-PHASE2-GPU-PROBE`; the report explicitly keeps
  `externalPromotion=false` because this is launch-local, not a trajectory or
  independent-code comparison.
- The hardened signed-trajectory gate executes 45 current-source opt-in Metal
  rows against pinned pristine SIM5 at three refinement levels for positive,
  finite near-zero-positive, and negative `q_t`. It hard-binds the exact V5
  executable/default-metallib/manifest/source ledger before and after, while
  explicitly recording that trajectory execution uses the separately compiled
  opt-in metallib rather than V5's default metallib. Finest checkpoint maxima
  are `Delta r=5.43e-5 M`, `Delta theta=1.77e-6`, and wrapped
  `Delta phi=1.81e-5`; common-terminal `Delta lambda=1.21e-4 M`. Product,
  SIM5-source/configuration, history, invariant, energy-error, coordinate,
  class, and four comparator-mutation gates pass. All 12/12 refinement groups
  for each integrator are nevertheless classified as floor-limited bounded
  stability; strict convergence is demonstrated in 0/12, not silently passed.
  Evidence:
  `/private/tmp/bh_signed_trajectory_sim5_hardened_v5_20260721c/signed_kerr_trajectory_sim5_metrics.json`,
  SHA-256
  `50aeb691ec35e89694087d8f77f68aa1d2731760bfbd81f700c3296840c35164`.
  Four dirty/source/configuration/stale-product negative controls are rejected,
  report SHA-256
  `6f793926234f80a554648e277ceaeed848a53802299221ff1e59364566c849d3`.
  Exact zero `q_t`, horizon penetration, disk events, images, spectra, and broad
  convergence remain unproved; `scientificPromotion=false`.
- A separate production host/Metal observer diagnostic passes every gate for
  the existing observer corpus plus one 7x5, 58-degree-FOV finite Kerr ZAMO at
  `a=0.9`, `r=1.497343 M`, between the horizon and stationary limit. It
  preserves the binary64 oracle's exact 10 negative- and 25 positive-`q_t`
  direction counts without division by `q_t`. Evidence:
  `/private/tmp/bh_v5_production_observer_tetrad_20260721/production_observer_tetrad_metrics.json`,
  SHA-256
  `056af3922b7ebd09490e3cc0ddcd4b565bdda3a041ae9a481e5ccff14266fee7`.
  This is one finite observer event, not an ergoregion image, critical-curve,
  long-trajectory, slow-light, or external-code pass.
- The current source removes the host's obsolete all-sky positive-
  `E_infinity` admission rule for the signed canonical geodesic constructor.
  At the outer boundary, only an outward state with `q_t>0` can be escape;
  nonfinite or nonpositive `q_t` fails closed. At the Kerr BL excision surface,
  an uncertified trial crossing retries the uncommitted parent step at half
  size, then remains invalid at the minimum step. Surface, volume, and
  ray-bundle routes share that terminal policy. This is implementation and
  internal-regression evidence only; forced-crossing refinement and matched
  external long trajectories remain required.
- The historical/default-off volumetric GRMHD route deliberately rejects
  observers inside the Kerr stationary limit because its lapse-plus-SR
  transfer is not a covariant signed-`q_t` photon-fluid law. The observer-ray
  diagnostic and scoped surface launch may operate there. Current RT-COV-1b
  may bypass that legacy restriction only when its stricter nonzero-Kerr,
  calibrated exact-vector, scalar-transfer, zero-boundary, and instantaneous-
  observer gates select function constant 6. The historical production
  policy/units gate passes 19/19 against its Release product; evidence is
  `/private/tmp/bh_v5_grmhd_production_units_signed_qt_policy/grmhd_production_units_metrics.json`,
  SHA-256 `c68c460b97d71f3d995de0dd40b15cd09ab1a3dd70a09f8fc8b0f0e73eb8aa80`.
- A science audit supersedes the earlier Carter-assisted near-horizon P0
  result. Its validator did not execute the production selection helper and
  hard-coded `productionHelperExecutedByProbe=true`, so the former 576/576
  ledger is not admissible benchmark evidence. Current source aggregate
  `e5a610bc506a528482ebb4c37464dedf86b29dbee96351a105cb11a39c5b3b63`
  shares one runtime-marked strict selector between production and the probe:
  Hermite may fall back only to an independent fractional DP5 trial, while
  Carter momentum reconstruction is isolated from production. The corrected
  selector/replay report is
  `/private/tmp/bh_dense_strict_selector_check/rt_covariant_dense_output_report.json`,
  SHA-256
  `01814c053374388d18105cdac0240d2497ca699c7140806ae3e9e65583bf22d3`.
  On the exact public Illinois/KHARMA `a=+0.5` snapshot at
  `/private/tmp/bh_illinois_rt_cov/torus.out0.05000.h5`, the corrected
  safe-precise 32x18 strict run accepts `565/576` rays and leaves `11` invalid
  fail-closed. It is therefore `FAIL-PROMOTION`, not bounded-stability PASS;
  horizon-penetrating Kerr--Schild integration and an independently matched
  convergence fixture remain required.
- `KS-GEO-1` supplies an independent projection-free binary64 Cartesian
  ingoing Kerr--Schild reference for the metric/inverse, analytic canonical
  Hamiltonian RHS, fixed-step DP5 convergence, Killing constants, and
  future-horizon roots. Its 62 signed-spin and signed/zero-`p_t` fixtures pass
  with maximum metric-inverse closure error `4.9960e-16`, RHS disagreement
  `2.8323e-16`, minimum observed DP5 order `5.0263`, and horizon-radius
  residual `4.0212e-13 M`. It is `PASS-SCOPED / FAIL-PROMOTION`; evidence:
  `/private/tmp/bh_kerr_ks_cartesian_reference_final/kerr_ks_cartesian_reference.json`,
  SHA-256
  `a41debd07dde9adf76af88b1050ef41b68707067fe7ed2b89fefee039623d626`.
- `KS-GEO-2` executes two opt-in kernels on the actual Apple GPU. The 69-row
  primitive probe reaches maximum metric-inverse identity residual
  `3.6952e-7` and RHS disagreement `5.7373e-7`; evidence
  `/private/tmp/bh_kerr_ks_metal_probe/validation.json`, SHA-256
  `03ba5554f39d533272ce814ba96c8b8c1140012ee5bc1a1d9440c6436f6a6ab4`.
  The 106-row embedded-DP5/adaptive/bounded-scan first-detected-event probe
  records 14 horizon, seven escape, and 85 no-event rows with maximum endpoint
  scaled error
  `3.3125e-6` and event-radius residual `1.5259e-5 M`; evidence
  `/private/tmp/bh_kerr_ks_trajectory_metal_audit_scoped/validation.json`,
  SHA-256
  `1e79b971cc4fbe3c97ec1ddaeee7fa9d41739a6d3df5cb3afcc8dde1c4c51758`.
  It is not an interval-certified earliest-root proof: unsampled-subinterval
  multiple crossings are not excluded, and the binary64 comparator mirrors
  the DP5/controller/scan algorithms while providing an independent RHS.
  Both are `PASS-SCOPED / FAIL-PROMOTION` and explicitly set
  `productionCutoverProven=false`.
- `KS-GEO-3` validates the BL--spherical-KS--Cartesian-KS chart and canonical
  one-form bridge. Its independent binary64 gate records the exterior BL
  `Delta^-1` cancellation condition and passes on native arm64 and x86_64;
  report SHA-256 values are
  `135f8182accae4ea687e213b042ac395835627d4f094e01af582a813b4f718a5`
  and `fc1b0cf5f2ad7e31bb10bcca8dd21581306f1c0c35403f99be5bdcbe43a20e51`.
  The refreshed actual-Metal bridge report is
  `/private/tmp/bh_kerr_ks_coordinate_bridge_metal/validation.json`, SHA-256
  `5ea28849b1c3fe0dd0bbd10a7a5a06e2664df4b92b428d060bd247b552743873`.
  It is still validation-only and proves no production trajectory.
- `KS-RT-1` executes a direct Cartesian-KS to spherical-KS native HARM/FMKS
  local scalar-transfer bridge on Apple Metal. The stable canonical run passes
  63/63 gates over 23 rows and detects all seven compiled mutations, including
  removal of the pre-source Cartesian null gate. A combined non-null and
  outside-support input is rejected as `InvalidKSRay` before source
  classification. Canonical and independent report SHA-256 values are
  `0a0736ee27782b6faa5ee1b6c30ebd58bfa5ef566a4ddcfbbdb1485ae6fd0a79`
  and `6d9ea9cf9fe4601d8b1d77949db7d769177faef93c6c9c6da670953b213e9eea`.
  The fixture is synthetic, single-spin `a=+0.6`, fast-light, unpolarized, and
  one local step; the app HDF5 loader, public snapshot image, segment/event
  boundary, signed-spin sweep, and absolute flux are not proven. Direct-KS and
  frozen-BL magnetic admission policies also differ, so
  `productionCutover=false` and `scientificPromotion=false` remain mandatory.
- `KS-OBS-1a` is a 139-fixture binary64 observer/tetrad and canonical launch
  reference with signed/zero `p_T`, signed extremality, axes, and
  horizon/interior points. Its native-arm64 report is byte-repeatable at
  SHA-256
  `52fd3152bdb0be5699edbd3e82d0be88d382a0356b6ed054a5e780e604f27527`.
  It does not provide production Metal `ObserverStateV2`, a horizon-crossing
  camera worldline, slow light, or finite-aperture rays.
- `KS-OBS-1b` is the actual Apple-Metal validation-only counterpart. It
  consumes a fixed 128-byte `ObserverStateV2` inside a 256-byte probe input and
  returns a 320-byte readback for 211 rows (172 accepted, 39 fail-closed).
  Every accepted raw lane is checked against the binary64 equations evaluated
  after exact float32 ABI rounding. Five assertion-only expected-field rows
  preserve the 304-byte non-header payload, count guards and default-kernel
  absence pass, and all 12 compiled mutants are rejected by non-informational
  evidence. Canonical and independent post-contract reports are
  `/private/tmp/bh_kerr_ks_observer_launch_metal/validation.json` and
  `/private/tmp/bh_kerr_ks_observer_launch_metal_final_audit/validation.json`,
  with SHA-256 values
  `7012dda3b8e7e27c67cc286f5a476e13380437517243890b593e9d4c2e68f40e`
  and
  `f957f37b9ac478d8efde2fd3c67d169780068ac17ee661e7133bfa84c740d0e7`.
  This remains `PASS-SCOPED / FAIL-PROMOTION`: it validates a supplied event
  and tetrad but does not construct/transport a camera worldline, enter
  production dispatch, sample slow light, launch a finite aperture, or model
  a sensor.
- `KS-EXT-1` compiles and executes pristine pinned Blacklight
  `a7c721529d45a767ae51b9b965ebb93483fd1995` source functions for the
  Cartesian Kerr--Schild radius, metric/inverse, analytic inverse-metric
  derivatives, and canonical Hamiltonian RHS. Its adapter owns fixed-step DP5,
  checkpoint serialization, and horizon bracketing/bisection. It does not run
  the full upstream Blacklight executable or its top-level camera integrator
  on these canonical states. The result is `PASS-SCOPED / FAIL-PROMOTION`;
  evidence:
  `/private/tmp/bh_kerr_ks_blacklight_hardened_v1/kerr_ks_blacklight_report.json`,
  SHA-256
  `3204c2bb787a5972515e3be1c3c08baa019e21ea91600ed20189946a0b034ed5`.
- None of `KS-GEO-1/2/3`, `KS-RT-1`, `KS-OBS-1a/1b`, or `KS-EXT-1` is wired into
  production dispatch. Fresh Release and PreviewRelease products pass the
  exact adjacent executable/metallib/manifest freshness gate, report SHA-256
  `79b50616115a148ac5c47de977eb45cebf17ece5b9c53037009f44b8fe82a829`.
  With the validation macros absent, the public Illinois/KHARMA 32x18 strict
  product still accepts `565/576`, leaves 11 near-horizon rays invalid, and
  writes no image; log SHA-256 is
  `408f77cc3ddf14c005c4651967ce3be7ee572febb522f75eabae06bbb55dc4a4`.
  This guard-off result does not supersede the audited Carter correction;
  production cutover and scientific promotion therefore remain false.
- A production 32x18 thick-surface trace at that ergoregion event preserved
  175 negative and 401 positive `q_t` values, with 576/576 certified captures
  and no false nonpositive-`q_t` escape. Its near-excision maximum scaled-null
  diagnostic was nevertheless `1.0929e-3` at `h=0.01` and worsened under
  smaller float32 steps. It is therefore a fail-closed/runtime regression,
  not GEO-1/GEO-2 promotion evidence.
- The same candidate passes the 48x27 production surface/volume terminal,
  budget, and convergence gate with no failed checks. Volume capture/escape
  records that retain source payload are explicitly marked unavailable for
  RGB convergence telemetry. Evidence:
  `/private/tmp/bh_v5_ray_terminal_classification_20260721/ray_terminal_classification_metrics.json`,
  SHA-256 `26b431827bfd5f74f74c3e5a1b7a12507a6db6783ec960f31b22f86ea407c5c2`.
- The dedicated internal horizon-retry suite also passes all declared
  regression gates: equal-affine-span Kerr `h=0.02/0.01` and Schwarzschild
  `h=0.04/0.02/0.01` terminal maps agree exactly, resolved Kerr `3200/6400`
  common-hit raw `g` is identical, the finest Schwarzschild raw-`g` delta is
  `1.49e-6`, and no resolved ray is invalid or adaptive-reject-limited. Lower
  1,600-step cases expose their finite-budget terminals and resolve when the
  budget is doubled. Evidence:
  `/private/tmp/bh_v5_horizon_retry_convergence_20260721/horizon_retry_convergence_metrics.json`,
  SHA-256 `1e451c9519c8ec9542b76d6f9118c57cca1fc5e29f9cb9b49e1c75852e87e247`.
  This remains internal `PASS-SCOPED`; the report explicitly sets
  `scientificPromotionPassed=false` because external trajectory equality,
  per-step invariants, and a horizon-regular nonzero-spin chart are absent.
- The current endpoint product also passes two fail-closed source-free escape
  gates. The Kerr no-emission-support crossing certificate passes its
  actual-Metal positive and mutation corpus at
  `/private/tmp/bh_v5_kerr_support_clearance_probe/kerr_support_clearance_probe.json`,
  SHA-256
  `f479f3205763cd4cfb787e21742c827439efb43e3493bbaf134132c7872d85b8`.
  The Schwarzschild source-free weak-field step ceiling passes 79/79
  three-level terminal/invariant/mutation checks, report SHA-256
  `2a5cc3b4acf0b4b042764312176b3d8eed075219ed8b4d56d1d0cf64c782c363`.
  These are implementation and convergence guards, not a second external code.
- MRI selection now invalidates the prior image/source generation before
  HDF5 preparation, so an old procedural spiral cannot survive an MRI failure.
  The current exact 240x134 GUI pose has a complete 32,160-ray physical
  terminal ledger, and its PNG SHA-256 is
  `921c6cec93f6352c6e7b1f2df99e91d9b54fc94a06991d8d98ad787456d57c05`.
  The V5 512-square low/high-mode morphology guard passes with report SHA-256
  `a9973f3181a226b02c4d59230c12c8019c803214f44b477ea164812a4d8a4f4f`.
  The data bridge is deliberately axisymmetric and contributes no procedural
  turbulence or global local-box phase; it is an artifact guard, not MRI
  physics promotion. Current 240x134 Release playback is only 1.94 fps.

Accordingly, this candidate now provides a narrow externally matched
positive/near-zero-positive/negative-`q_t` propagation gate, but does not change
any matrix row to whole-model `PASS`. `GEO-1/GEO-2` still need exact-zero
energy, broader all-sky/all-spin and Gyoto corpora, strict convergence, per-step
null/Carter/local-error histories for every production terminal class,
certified event bracketing, and horizon-regular integration. RT-COV-1b now
provides a narrowly covariant production candidate. `RT-1` now has an actual
pristine external common-snapshot execution and a fail-closed project attempt,
but still lacks an identity-compatible completed project image comparison.

## Reference artifact pins

The following pins were inspected on the status date. `used` means an audited
result actually identifies that revision. `candidate` means the revision is a
frozen target for a future comparison and must not be described as executed.
GitHub-generated archives should be copied to immutable storage; the checksum
below identifies the bytes inspected on this date, not a promise that GitHub
will regenerate identical archive bytes forever.

| Reference artifact | Role | Revision/version | SHA-256 of inspected artifact | State |
| --- | --- | --- | --- | --- |
| [SIM5](https://github.com/mbursa/sim5) | Kerr geodesics, tetrads, NT disk routines | commit `0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3` | source archive `104eb6955c0fd3e1c12b41edc60ffd16b731ae8ba22cc0f9eaad02b5ed7888dd` | used by returning-ray, backward-sign/event-constant, production-equation CPU trajectory, and NT local-flux scoped benchmarks |
| [pyharm](https://github.com/AFD-Illinois/pyharm) | HARM primitive-to-four-vector equations and FMKS Jacobian reference | commit `69bb1ddeb046f7cae620d3c02dc8cc8bd02ece48` | local `git archive` `c28a8b48f568333b39688e1a2d050f0f2ce319f204e51b7b72b7a9c4836620b7` | used by the GRMHD primitive-vector preprocessing gate |
| [iharm3d](https://github.com/AFD-Illinois/iharm3d) | HARM utilde/CT magnetic primitive definitions | commit `02f6dc8428a030f34a643290f6cdfad8a2c0e1ca` | local `git archive` `23fee35688540b469ae51b9c42b573651d8c8691c773b9ca584d2dec009137d6` | used by the GRMHD primitive-vector preprocessing gate |
| [KHARMA](https://github.com/AFD-Illinois/kharma) | KHARMA primitive convention and FMKS coordinate implementation | commit `0866de81df88113cc95472c073c3dab8458e1d39` | local `git archive` `8801eb3e45a95b947bcf37ab76f160a906a94795f9ec9c30eaf2b8d91f2e3663` | used by the GRMHD primitive-vector preprocessing gate |
| [Cunningham (1976)](https://adsabs.harvard.edu/pdf/1976ApJ...208..534C) | Returning-radiation transfer tables | ApJ 208, 534, ADS PDF fetched 2026-07-12 | PDF `bfa8e458dfeeda67c07ff1822e292d924a8ac5c51aa8e1dd7be55069d99a70f8` | used through a manual table transcription |
| [HEASARC KERRBB](https://heasarc.gsfc.nasa.gov/docs/software/xspec/models/kerrbb.html) | Observer-transferred Kerr thin-disk spectrum with optional self-irradiation | XSPEC `12.15.1` | local `xspec` `c540f0d6be410b94dfaafd7a85734ccef036bac70563c146617dd6bc61cdf80e`; `kerrbb.fits` `4e80001e7f1866592e267ad3a16546f0d2b34ab7d799467249015c2e14b7d799`; `libXSFunctions.dylib` `2f2fc496718c6a629826bedb86f7f11c72cc93229843545abd61412ae34e81b6` | used by the current trend benchmark |
| [grtrans](https://github.com/jadexter/grtrans) | Independent Kerr geodesics, NT thin disk, polarized GRRT | commit `c76cb11fa1396516f38ba6f972c68fbb5b5ae984` | GitHub source archive `2ef3209905662afc90f6b3cd50840238e7f16fac8a1fb0078fdafde834f63dd8`; deterministic local `git archive` `252cb97c1a1353de24c01d281276d1f09155c3c057ffdcb26f285c6477ea8473`; executable `b088fd8cc091263fe8b20c03c29701d4319fb5c106a6e361093eb5d5a6155bc9` | used by the full-executable unpolarized `THINDISK` smoke, selected-event probe, and direct finite-checkpoint production-Metal ray comparison; the latest finite-checkpoint comparison is `PASS-SCOPED`, while scientific promotion remains false |
| [ipole](https://github.com/AFD-Illinois/ipole) | Independent covariant polarized transfer and iharm postprocessing | commit `7f7a482cf91125aeeeb9c431485bba680e8941d7` | source archive `ad91d68f7fdbf5be89d393f2c8db964e43f3b0849bdd2b166be94ddacf9e6527` | used by `RT-COV-REF-1`, by the RT-COV-1b Dexter coefficient gate, and by the fresh full-executable public evolved-SANE run; the pristine scalar lane is Leung+-effective rather than production Dexter, so the image is an external diagnostic and not coefficient or project equality |
| [Blacklight](https://github.com/c-white/blacklight) | Independent GRMHD ray tracing, diagnostics, slow-light/adaptive checks | commit `a7c721529d45a767ae51b9b965ebb93483fd1995` | source archive `d5643533025b97209b83287bd7e4ca04652f0eabea2056f2143f4396f5c7eee0`; executable `2a8637bfbee075da3540bcd6f4d012502ece761014f259f23895d99d2fd6c0bc` | the pristine full executable now runs the same public evolved-SANE snapshot as IPOLE; its repeat payload is exact, but coefficient, camera, sampled-field, terminal, and project-output identity gates fail before any project equality score |
| [Gyoto](https://github.com/gyoto/Gyoto) | Independent timelike/null orbits and ray-traced images | commit `cedb8e5e77f2ae7e39cdec131e49ce9a71897f99` | source archive `5e099dc96d58dec5960abbf653f1415adac86098bc327c027be445ac9581e543` | executed through the scoped library-only public API for both Kerr-BL observer events and circular timelike trajectories with parallel transport; CLI image runs remain untested |
| [Motion4D](https://github.com/tauzero7/Motion4D) | Independent timelike worldlines and parallel/Fermi-Walker transport | commit `77c9b0787ef9bfeffbba144e57e6c2a45e2c99c7` | source archive `425f406bdc46fa73a37f37049fa0771a568d4eb39ae5a104cae8685af1f36757`; `libm4d.dylib` `29c8e8896fa48c5b88e8ad38d65edd2bcd6da8a22332a1df1a1d9ebc765e065b` | used as transported-worldline family `2/2` for scoped Schwarzschild/signed-Kerr circular parallel transport and accelerated-circular Fermi-Walker schedules; horizon-crossing freefall and slow light remain untested |
| [pbrt-v4](https://github.com/mmp/pbrt-v4) | Flat-spacetime spectral camera/radiometry and lens-ray reference | commit `5f7a606806a4ac7b939131ded9d7a30ebd02416e` | source archive `c12c27f6a6022608f177c1769b97f0aef3b47b782faf19d8e596b358480329a7`; pristine `git archive` `af819239706e7fd03a09a0698f396b79413d1696d6d55bb04443d3ce04307545`; Apple-Silicon binary64 probe `a9e40b2201a7df34c1b31fba4a4415929cf4694bf3a4fd85b0e64eae02765b43` | used by the CAM-0 observer-local pinhole and pbrt-only paraxial thin-lens/importance scoped benchmark; pinned fetched Imath/deflate manifests are in the evidence report |
| Illinois/KHARMA SANE `a=0` HDF5 sequence | Consecutive evolved GRMHD input/provenance and renderer-response fixture | dumps 5010/5011, each 151,038,200 bytes, `Delta t=4.9955523673 M` | SHA-256 `196994c6b17e41fb573dc180a7d79aaf6dcb623d79cde5da9b73c1a2f218197c` / `579475416d23b06c187e87c9cfbbe33a81330303fbf3526bb799164e508721b8` | exact V8 two-input render/load/terminal suite passes; uncalibrated diagnostic closure only, not a shared GRRT image benchmark or temporal-convergence proof |

The public code roles above follow their primary documentation: SIM5 describes
itself as a GR ray-tracing/radiation library with Kerr and relativistic thin-disk
routines; grtrans exposes Kerr polarized transport and a `THINDISK` Page-Thorne
model; ipole implements covariant polarized transfer; Blacklight is a GRMHD
postprocessor; Gyoto computes relativistic orbits and ray-traced images; and
pyharm/iharm3d/KHARMA define the HARM primitive and FMKS conventions used by
the preprocessing validator.
The [EHT polarized-code comparison](https://arxiv.org/abs/2303.12004) supplies
shared analytic and GRMHD comparison methodology. pbrt-v4 is only a reference
for downstream flat-spacetime spectral camera optics and absolute radiometry,
not for curved-spacetime transport.

## Mandatory pin manifest

Every promoted result must record all of the following in a machine-readable
manifest next to its metrics:

- project commit; if dirty, SHA-256 of `git diff --binary` and all untracked
  source/config files;
- reference repository URL, full commit SHA, stored source-archive SHA-256,
  and submodule SHAs;
- compiler, linker, SDK, architecture, floating-point flags, and dependency
  versions;
- input HDF5/FITS/table/config checksums and the exact dataset/column mapping;
- metric, coordinate chart, unit convention, spin sign, observer tetrad and
  worldline, source four-velocity, frequency convention, and image-axis
  orientation;
- all convergence levels, random or quasi-random seeds/scrambles, raw scalar
  outputs, aligned image outputs, and their SHA-256 values;
- comparison code revision, comparison script revision, numerical tolerance,
  exit status, and the reason for every excluded sample.

A commit SHA alone is insufficient when the worktree is dirty. The worktree
audited for this document was based on project commit
`0ecbfb2ffa3fe943eacbbb4c0b8fb6b2e9501e3d` and contained uncommitted changes,
so the current temporary reports are not complete reproducibility packages.

## Convergence-derived tolerance policy

Numerical agreement is accepted only inside a demonstrated convergence regime.
For deterministic calculations, both this project and the reference must be
run at three successively refined resolutions or error tolerances. For a scalar
observable `Q`, estimate the observed order

```text
p = log2(|Q_h - Q_h/2| / |Q_h/2 - Q_h/4|)
epsilon = |Q_h/2 - Q_h/4| / (2^p - 1)
```

when the denominator is well conditioned. If the differences do not decrease,
the case is not converged and fails regardless of the apparent code-to-code
agreement. For Monte Carlo or quasi-Monte Carlo integrals, use at least three
sample counts and independent scrambles, then report a 95% interval rather than
assuming a formal order.

For a difference `Delta` between two codes, the allowed tolerance is

```text
T_allowed = min(T_hard_cap,
                max(T_roundoff_or_input_floor,
                    3 * sqrt(epsilon_project^2 + epsilon_reference^2)
                    + epsilon_input))
```

where `epsilon_input` includes table rounding, interpolation, and deliberately
matched finite-domain truncation. A hard cap never excuses missing convergence.
Near a true zero, compare an absolute value normalized by a separately declared
physical scale, not a divergent pointwise relative error.

Promotion caps are:

| Observable | Hard cap after convergence | Basis |
| --- | --- | --- |
| Double-precision metric/tetrad normalization | `1e-12` absolute for `u.u+1`, `k.k/E^2`, and inverse-metric identity away from coordinate singularities | Analytic identity; roundoff-dominated CPU reference |
| Production float metric/tetrad normalization | `5e-6` absolute, with p99 and maximum both reported | Single-precision accumulation allowance; no silent repair of invalid states |
| Ray terminal class | Exact agreement outside a predeclared separatrix uncertainty band | Capture/escape/return is categorical; boundary samples must be refined or excluded before seeing results |
| Returned-ray landing radius | `2e-5` relative or the combined convergence allowance, whichever is smaller | Existing SIM5 comparison already resolves this scale for supported rays |
| Page-Thorne local flux | `1e-5` relative where `F/F_peak >= 1e-6`; absolute `1e-10 F_peak` near the zero-torque edge | Closed analytic profile evaluated in double precision |
| Integrated thin-disk bolometric flux | `0.5%` | Must include radial quadrature convergence and identical proper-area convention |
| Observer spectrum per logarithmic bin | `1%` where the reference flux exceeds `1e-6` of its peak; `0.5%` integrated flux | Stricter than model-systematic uncertainties and large enough for converged bin integration |
| Cunningham table kernel | Table-cell interval must overlap the published value after table rounding (`+/-0.0005` for three decimals) and quadrature uncertainty; also report median/p90/max | The currently used `6/13/18%` aggregate gate is a regression threshold, not a convergence-derived publication tolerance |
| Analytic GRRT image | NMSE `<= 0.012`, plus integrated-flux difference `<= 1%` | Empirical worst-case analytic-image agreement reported by the EHT comparison, with the added flux gate |
| Shared GRMHD Stokes image | NMSE ceilings `I/Q/U/V = 0.02/0.04/0.04/0.12`, plus integrated Stokes-flux differences `<= 1/2/2/5%` | EHT comparison ceilings; actual threshold is reduced when convergence errors are smaller |
| Camera ray origin/direction | `1e-6` relative in double-precision flat-space fixtures; pixel-footprint difference `< 0.01` pixel | Analytic pinhole/thin-lens geometry |
| Linear sensor expectation | `0.1%` of full scale before stochastic noise | Deterministic radiometric/CFA mapping |
| Sensor noise statistics | measured mean and variance inside simultaneous 95% confidence intervals over at least 100 frames | Statistical quantity; single-image equality is invalid |

## Promotion matrix

| ID | Layer and exact references | Observable and supported domain | Required comparison | Current status and evidence |
| --- | --- | --- | --- | --- |
| `GEO-0` | Analytic Kerr/Schwarzschild identities; SIM5; Gyoto as second implementation | `g_mn`, inverse metric, horizon/ISCO, normalized circular/ZAMO tetrads, `k.k`, `E`, `Lz`, `Q`; signed spin; radii outside horizon plus controlled near-horizon probes | Frozen grid over spin `[-0.99, -0.9, 0, 0.9, 0.99, 0.998]`, at least three numerical refinements, exact convention mapping | `FAIL-RUN / FAIL-PROMOTION`. `scripts/benchmark_external_metric_tetrad.py` now compiles and executes both pinned pristine public APIs on 336 metric, 378 ZAMO/null-ray, 24 signed-circular, and 36 three-level signed-ISCO rows. The strict exterior metric/inverse/horizon, controlled near-horizon finite, signed-circular, and signed-ISCO gates pass; finest ISCO absolute errors are at most `1.65e-8 M`. Two predetermined `a=0.998`, `r=r_++0.25 M`, `theta=0.3/pi-0.3`, ray-2 rows fail the unrelaxed `|k.k|/E^2 <= 1e-12` gate in Gyoto at `7.87e-12/5.50e-12`. No sample was excluded and the overall command therefore fails. Evidence: `/private/tmp/bh_geo0_external_metric_tetrad_final/geo0_external_metric_tetrad_metrics.json`; manifest beside it. The conditioning follow-up at offsets `0.5/0.25/0.125 M` preserves that failure. Native `long double` is only 53-bit here; 100-digit recontraction of the returned doubles still gives `7.75e-12/5.39e-12`, and tetrad-frame contraction gives `6.47e-12/4.20e-12`. The condition-scaled raw residual remains below `gamma_16` (`2.94e-15 < 3.55e-15`), while `|E|` reaches a narrow minimum `0.00777` at `0.25 M` and changes sign before `0.125 M`. Thus summation order alone does not remove the failure: binary64 direction/tetrad state residual is amplified by near-zero `E`. Evidence: `/private/tmp/bh_geo0_external_metric_tetrad_conditioning/geo0_null_conditioning_metrics.json`. The older `validate_geodesic_scalar_baseline.py` remains internal-only. |
| `GEO-1` | SIM5 and Gyoto | Screen ray to capture/escape/equatorial-crossing classification; turning points; landing/crossing radius; affine trajectory checkpoints | Same physical initial tetrad and constants, predetermined non-separatrix ray corpus, exact class gate, convergence-derived coordinate error | `PASS-SCOPED` across four bounded subdomains: CPU returning rays versus SIM5 (`RR-0`); 375 finite-ZAMO momentum/constants cases for the explicit backward sign; the production-equation binary64 CPU mirror versus SIM5 on 24 affine checkpoints plus 24 events; and a current-source opt-in production-Metal helper corpus with positive, finite near-zero-positive, and negative `q_t`. The signed Metal/SIM5 gate binds the exact V5 product/source and pristine reference, executes 45 Metal rows, matches every scored class and cap, records accepted-step invariant histories, and rejects four comparator/provenance controls. Its report SHA-256 is `50aeb691ec35e89694087d8f77f68aa1d2731760bfbd81f700c3296840c35164`. This does not establish strict convergence: all 12/12 groups per integrator are floor-limited bounded-stability observations and 0/12 are strict demonstrations. The opt-in metallib is not V5's default metallib. Exact `q_t=0`, Gyoto null trajectories, disk crossings/turning points for the signed corpus, broad terminal classes, and horizon-regular propagation remain absent, so full promotion fails. |
| `GEO-2` | grtrans/geokerr and Gyoto | Kerr image-plane mapping, shadow critical curve, higher-order equatorial crossings, Schwarzschild `a=0` limit, exact polar camera | Common observer at infinity first, then finite observers; compare conserved quantities per pixel, critical curve, hit order, and masks at three image/integrator resolutions | `PASS-SCOPED / FAIL-PROMOTION`. Pinned grtrans propagates from its infinity screen to the predeclared first valid `standard=1,uout=10^-3` checkpoint; the authoritative V8 precise-Release Metal product then starts from that unrepaired canonical state. All 31 hard gates pass for five `a=0.9`, `mu=0.5` first-equatorial rays. On the four rays outside the predeclared separatrix audit band, finest maxima are `2.621799e-6` relative in `r`, `1.029172e-6` in `theta`, `4.450310e-6` in wrapped `phi`, and `6.321313e-6` relative in future `k`; terminal class, null/Carter drift, and composite refinement pass. Hook-off/on normal Kerr and Schwarzschild outputs and PackedParams are exact; pair-manifest provenance is independently verified. Evidence: `/private/tmp/bh_grtrans_ray_equality_v8_authoritative_v3/`; metrics/manifest/report SHA-256 `f0fc4f21c19b6ff02961aacbc764176c172955480dfc6c0380f2b3b2380d133b` / `55b14513e986dbdd04c94117f89d6f8b00dc3970f2d002ac1bf953c593c20df2` / `99eea47cf6f9c2e1cae2b7232f750b7b5f3a563cbe20550baa440d2b992846fc`. The post-V8 signed-`q_t` launch and one-event ergoregion observer reports are internal candidate evidence and do not alter this external row. Infinity-to-checkpoint production equality, a separatrix proof for the interior ray, signed-`q_t` long trajectories, Gyoto trajectories, shadow/higher-order/polar/signed-spin cases, and whole-image/spectrum equality remain absent; `scientificPromotionPassed=false`. |
| `NT-0` | [Page & Thorne (1974)](https://ui.adsabs.harvard.edu/abs/1974ApJ...191..499P/abstract), SIM5 `disk_nt_*`, grtrans `THINDISK` | Dimensionless local one-face flux `F(r) M^2/Mdot`, zero-torque boundary, proper annular luminosity, radiative efficiency | Match mass/accretion-rate convention explicitly; log-radius grid from just outside ISCO to `100 M` for the pointwise gate and to `10^5 M` for the energy tail; compare both external codes and analytic evaluation | `PASS-SCOPED` for two current-source SIM5 checks. Pointwise flux has maximum binary32 relative error `4.975028e-6` above `1e-6 F_peak` and edge error `7.747417e-13 F_peak`; evidence `/private/tmp/bh_nt_flux_sim5_current_20260720/nt_flux_sim5_benchmark.json`, SHA-256 `2d8c1c8cc5fcfb6d8a01b3e090847fab2648572904f60500d112f61a9d1c60fb`. The two-face integral matches compiled SIM5 to `7.861772e-7` relative; after the declared `3/(2r_max)` Newtonian tail, SIM5 agrees with `1-E` at its intentional `r_ISCO+10^-3 M` boundary to `1.465308e-7` absolute, while production's exact-ISCO float branch agrees with `1-E_ISCO` to `3.768621e-7` absolute; evidence `/private/tmp/bh_nt_luminosity_sim5_current_20260720/nt_luminosity_sim5_benchmark.json`, SHA-256 `455e205e36c7d6b16904688c71e85a8c1c3f16f1a340b7ee00210b7b12b98286`. The full grtrans `THINDISK` executable has a separate 16x16 one-frequency smoke, but that does not expose or compare its local flux grid. `FAIL-PROMOTION` remains because grtrans local-flux equality, direct GPU scalar readback, photon capture/returning transfer, and the body/skin/corona bolometric spectrum ledger are absent; negative-spin SIM5 rows are source-level probes because its public docs state a nonnegative domain. |
| `NT-1` | KERRBB and grtrans `THINDISK` | Observer-frame thermal spectrum without returning radiation; spins and inclinations where both codes support identical thin-disk assumptions | Freeze `M`, `Mdot`, distance, inclination, `f_col`, limb law, inner torque, energy bins and proper units; compare per-bin and integrated spectra after independent convergence | `FAIL-PROMOTION`. KERRBB was run only as `rflag=0` versus `rflag=1` trend at one inclination. The pinned grtrans executable separately produced one 16x16 image at one frequency, but no matched project/KERRBB spectrum, distance normalization, energy-bin sweep, or convergence study was run; `productionRendererSpectrumCompared=false`. KERRBB evidence: `/private/tmp/bh_returning_radiation_kerrbb/kerrbb_benchmark.json`; grtrans smoke: `/private/tmp/bh_grtrans_external_probe_final/grtrans_external_probe_metrics.json`. |
| `RR-0` | SIM5 | Returning-ray terminal class and landing radius from circular Kerr emitters | Existing corpus: spins `0.5, 0.9, 0.99`, three radii, three polar angles, seven azimuths; preserve all unsupported SIM5 cases explicitly; add refinement series and a second code before whole-geodesic promotion | `PASS-SCOPED`: 189 rays, 181 SIM5-supported, 181 class matches, 32 returned pairs, maximum relative landing-radius error `7.807973e-6`; SIM5 commit recorded. Evidence: `/private/tmp/bh_returning_current_20260720_sim5/sim5_benchmark.json`, SHA-256 `2fbb2b29ebce3683f3c441b00431b209c9758646e65c2177ebc370db2c9a50e8`. This tests Swift `ReturningRadiation`, not production Metal rays; eight `GEOD_TYPE_RR_BH` rows are retained as unsupported, the comparison has no embedded three-level convergence series, and no second external implementation is present. |
| `RR-1` | Cunningham (1976) Tables 1--3; second implementation should be SIM5 or an independently written receiver-sky integrator | Isotropic circular-emitter/circular-receiver transfer kernel `T_f(y_o,y_e)` outside `r_ms` | Machine-readable double transcription with page/crop provenance; two-person or OCR-plus-manual verification; multi-scramble/sample convergence; cellwise interval test including table rounding | Existing script reports `PASS-SCOPED`: spins `0.9/0.99/0.9981`, 16/36/49 scored cells, median errors `2.74/2.28/2.33%`, p90 `8.19/8.38/9.01%`, maxima `9.67/12.59/12.29%`. Evidence: `/private/tmp/bh_returning_radiation_cunningham/cunningham_benchmark.json`. `FAIL-PROMOTION` because the table is embedded by manual transcription and the current aggregate `6/13/18%` gate is not derived from the recorded convergence uncertainty. Plunging flow is excluded. |
| `RR-2` | KERRBB and Cunningham; grtrans as independent no-return spectral baseline | Returning-on/off observed spectral ratio and energy ledger | Match local emissivity, limb law, torque, area, observer transfer, inclination and energy bins; separately compare local deposition, escaped/captured power, and observer spectrum | KERRBB is `PASS-SCOPED` only as a trend gate: XSPEC `12.15.1`, spins `0.9/0.99/0.9981`, monotonic bolometric ratios `1.06057/1.13486/1.20357`, and stronger high-energy than low-energy hardening; evidence `/private/tmp/bh_returning_radiation_kerrbb/kerrbb_benchmark.json`, SHA-256 `dd655c961ef983e846ad72989c79289b288ca07c41cab4a2bb284a833431bd04`. The current production-sampling transfer audit passes its finite one-bounce ledger and invariant/limited-opt-in gates for spins `-0.9/0/0.9/0.99/0.9981`, but explicitly records `externalRadiusResolvedBenchmarkExecutedByThisScript=false` and `scientificPromotionPassed=false`; evidence `/private/tmp/bh_returning_current_20260720_transfer_full/transfer_audit.json`, SHA-256 `e315216cc141ffa9d03365295c81c853e5195719fbf372667009ca32c6f6d7c6`. A repeated fixed-source/camera scientific-linear render also passes only integration sanity: finite output, unchanged depth, 3,868 radiant pixels, and on/off integrated-luminance ratio `1.01822345`; evidence `/private/tmp/bh_returning_current_20260720_render/render_validation.json`, SHA-256 `71e0a07b4fe905b5022fe57d457f68cc4772d7bcb785b9f6924d6523169fcf1f`. None of these is pointwise KERRBB equality or a common-observer emitted/escaped/captured/returned energy ledger. Overall `FAIL-PROMOTION`. |
| `RT-0` | Analytic invariant transfer; grtrans and ipole constant-coefficient tests | `I_nu/nu^3`, unpolarized slab emission/absorption, high optical depth, pure Faraday rotation/conversion once Stokes is enabled | Run the same coefficient matrix and affine/path variable; compare analytic endpoint and refinement history; never use token presence as numeric evidence | `PASS-SCOPED / FAIL-PROMOTION`. `RT-COV-REF-1` gates the exact positive-orientation invariant Stokes-I equation and executes pinned IPOLE's unmodified `approximate_solve` on nine shared slabs (maximum endpoint error `4.95e-15`). The current RT-COV-1a probe dispatches a validation-only safe-precise Metal kernel on 39 Kerr/SR/unit/order/fail-closed rows, including zero/negative observer-energy and affine-interval rejection, binds a fresh IPOLE run, detects four compiled mutants, and reaches maximum Metal-versus-binary64 scaled error `4.3511e-6`; report/manifest SHA-256 are `6979d5d256a6bf5a2d9ce1af8d538cde016e65a577603dfe1b93e89b69a7648a` / `a50d1d31279205beed8bc36cae6e25a80a5d2e39394db20b4746f8b956c8b73f`. A near-extremal BL-to-KS conditioning witness is deliberately rejected. RT-COV-1b separately activates a physical scalar production candidate, but it does not add polarized/Faraday equality or a common external volume/image. The full grtrans executable has run only its surface `THINDISK`/blackbody path (`nn(3)=1`), not the shared volume slab. Overall `RT-0` promotion therefore still fails. |
| `RT-1` | Blacklight plus ipole (`-unpol`) on the same iharm snapshot | Stokes `I`, optical depth, emission-weighted radius, source mask and integrated flux for a physical GRMHD scaling | Freeze the HDF5 checksum, coordinate/primitive map, `M_BH`, density/Mdot scale, electron-temperature closure, frequency, distance, observer and synchrotron coefficients; compare raw physical outputs, not presentation RGB | `FAIL-PROMOTION / BLOCKED`. Pinned pristine IPOLE and Blacklight now both execute the public evolved Illinois/KHARMA SANE `a=+0.5` snapshot twice with exact repeated numeric payloads. Their diagnostic agreement is high in shape but not promotable: Pearson `0.9957208`, IPOLE-reference intensity NMSE `0.0913982`, optical-depth NMSE `0.0834450`, and integrated-flux relative difference `0.276390`. More importantly, the predeclared project comparator rejects numerical scoring before output because coefficient/domain, sampled primitive field, electron closure, mass/constants, camera ray, terminal-map, source-location, solid-angle, and Jy contracts are not identical. The current frozen project product then fails closed on the actual 16x16 production attempt with `232` invalid and `24` step-limit terminals, `0/256` accepted physical terminals, and no output file. Scientific promotion, external evolved-snapshot equality, and absolute-flux permission remain false. |
| `RT-2` | grtrans and ipole, using the shared cases from the [EHT code comparison](https://arxiv.org/abs/2303.12004) | Stokes `I,Q,U,V`, EVPA, parallel transport, Faraday rotation/conversion | Reproduce the published analytic case first, then the exact shared GRMHD data/config; compare per-Stokes NMSE and integrated/image metrics under the convergence policy | `BLOCKED/NOT-RUN`. Production polarized transfer is not yet mature enough for promotion, and no external Stokes evidence exists. The EHT paper reports worst-case analytic NMSE `0.012` and GRMHD NMSE `0.02/0.04/0.04/0.12`; these are outer ceilings, not evidence that this project meets them. |
| `OBS-0` | SIM5 tetrads and Gyoto | Finite static observer and ZAMO: camera screen basis, `-k.u_obs`, redshift, aberration-free orientation, Schwarzschild/Kerr `a=0` identity | Grid in signed spin, radius and inclination; compare screen ray constants and `g`; exact pole and near-pole cameras; refinement and handedness checks | `PASS-SCOPED` for two external event-level checks. Pinned SIM5 covers 375 finite-ZAMO momenta/constants cases (max coordinate relative error `1.30e-14`). Pinned Gyoto's compiled public `KerrBL` API covers 690 static/ZAMO/signed-circular event-ray cases after an explicit screen-axis mapping: max metric error `7.55e-16`, mapped tetrad error `4.50e-16`, null residual `8.41e-16`, and Carter-constant error `1.17e-15`; evidence `/private/tmp/bh_observer_gyoto/observer_gyoto_benchmark.json`. The authoritative V8 Swift/Metal single-event gate separately passes ten legacy/static/ZAMO/signed-circular/custom-boost and finite-SMBH-scale cases against the binary64 oracle, with maximum normalized launch-constant error about `3.0e-6`; evidence `/private/tmp/bh_production_observer_tetrad/production_observer_tetrad_metrics.json`. The post-V8 candidate adds one production ergoregion ZAMO event and matches its binary64 `q_t` sign split 10 negative/25 positive; its exact report is recorded in the separate candidate section above. Both production results are internal and are not a third external benchmark. This OBS-0 Gyoto result is library-only under Apple Clang, which its install guide discourages, and is event-level; the separate OBS-1 row records the timelike trajectory run. A narrow SIM5 signed-trajectory helper corpus now exists under GEO-1, but `FAIL-PROMOTION` still applies to exact-axis external support, exact-zero/broad signed-energy propagation, and the full observer event/ray corpus. |
| `OBS-1` | Analytic special-relativistic Lorentz transformation plus Gyoto and Motion4D timelike transport | Moving camera: aberration, Doppler numerator, proper time, camera attitude, parallel/Fermi-Walker transport, apparent relative rotation | Local ZAMO velocities in multiple directions and a bound geodesic observer; compare observed photon directions/frequencies and transported triad along the same worldline | `PASS-SCOPED / FAIL-PROMOTION`. Authoritative production V8 passes 22/22 scoped checks; its 72 rolling events match the binary64 oracle with maximum `x/u/a/tetrad` errors `4.371e-8/2.003e-8/2.168e-19/3.063e-8`, and `N=4/8/16` raw-radiance refinement reaches `4.075955e-5` finest NRMSE. Evidence SHA-256 is `ff3a393c4a4403d1f0604ec9f60bf69265011907cfc64a4b6975c20c189c2488`. Gyoto is external family `1/2`; authoritative Motion4D is family `2/2` for the declared circular/accelerated-circular corpus. A separately frozen post-V8 apparent-attitude candidate requires fresh Gyoto and Motion4D provenance, reconstructs all event-local matrices and uncertainty bounds, rejects ill-conditioned antipodal roll, proves readback has zero raw-radiance effect, and passes 12/12 gates; combined evidence SHA-256 is `7ad0cd9b5f1b9c7fe14953175afd0d6fd81516a09ba55c4b08476061ab693184`. Maximum Motion4D production `x/u/a/attitude` errors remain `4.3711e-8/2.1144e-8/1.3764e-10/3.1075e-8`. Broad promotion remains false because horizon-regular free fall, slow light, volume/GRMHD/ray-bundle event timing, a gauge-independent Lense-Thirring observable, and physical exact-coplanar transfer are absent. |
| `CAM-0` | pbrt-v4 for flat-space spectral camera/radiometry; analytic pinhole and thin-lens equations | Ray origin/direction, field of view, aperture sampling, focus plane, spectral irradiance and exposure under a controlled nonrelativistic scene | Feed the same absolute spectral source after GR transport; disable tone mapping and noise; compare ray statistics, focal plane and linear sensor irradiance at increasing samples per pixel | `PASS-SCOPED / FAIL-PROMOTION`. The authoritative V8 result executes pbrt-v4 `PerspectiveCamera::GenerateRay`, `GenerateRayDifferential`, `We`, and `PDF_We`. Six pinhole fixtures compare production Release Metal rays at the observer-local boundary: maxima are `1.439087e-7` for base-ray local direction, `1.849898e-7` for differential-neighbor local direction, `2.756587e-5 px` for base-ray reprojection, and `2.532810e-5 px` for differential footprint. Two pbrt-only paraxial thin-lens fixtures cover 30 rays; the normal 16x12 Release smoke has 192/192 physical terminals and byte-identical repeat output. Evidence: `/private/tmp/bh_pbrt_camera_v8_authoritative/camera_pbrt_benchmark.json`, SHA-256 `7e18603048a8881eea69e2f115809de00cea86f19726687cdac72c0d99ffd00a`. Production finite-aperture launch, pbrt `RealisticCamera`, common scene-to-film absolute spectral irradiance/exposure, and measured sensor response remain untested. |
| `CAM-1` | [EMVA 1288 / ISO 24942](https://www.emva.org/standards-technology/emva-1288/) procedure and a measured sensor calibration dataset | QE-weighted electrons, shot/read noise, black level, saturation, PRNU/DSNU and ADC statistics | Pin the standard revision, illumination spectrum, calibrated photon flux, sensor temperature/gain/exposure and raw frame corpus; compare mean-variance photon-transfer curves and confidence intervals | External `NOT-RUN`. The internal strict HDF5 spectral reference now passes the analytic electron integral, wavelength-dependent RGGB mapping, aperture/shutter/pixel-pitch scaling, ISO-after-collection, and Poisson mean/variance gates at `/private/tmp/bh_absolute_spectral_camera_raw_root_v2/absolute_spectral_camera_raw_metrics.json`. Production does not yet export that spectral cube and no measured sensor corpus has been run, so this is not EMVA/ISO validation. |

### 2026-07-20 authoritative V8 detail for OBS-1 and CAM-0

This subsection records the exact authoritative product/evidence identifiers;
their `PASS-SCOPED / FAIL-PROMOTION` status and remaining physical blockers are
unchanged.

- `OBS-1` now has the required two independent transported-worldline families
  for the named circular corpus. Gyoto is family `1/2`. Motion4D is family
  `2/2` and directly executes `GeodesicRK4::nextStepPar`,
  `FermiWalker::nextStepWL`, and `FermiWalker::get_a_tau` without a hidden
  Gram--Schmidt call. It covers Schwarzschild circular parallel transport,
  Schwarzschild accelerated-circular Fermi-Walker transport, signed-Kerr
  `a=+/-0.7` circular parallel transport, and Kerr `a=+0.7`
  accelerated-circular Fermi-Walker transport at the exact production proper
  times. Maximum production differences are `4.3711e-8` in position,
  `2.1144e-8` in four-velocity, `1.3764e-10` in four-acceleration, and
  `3.1075e-8` in transported attitude. Evidence:
  `/private/tmp/bh_motion4d_worldline_v8_authoritative_arm64/observer_worldline_motion4d_benchmark.json`,
  SHA-256
  `8bae2dd639b9e6c07a8ba4d20a06e999c3119901acedfbafbf197a679bc6834b`.
  Broad promotion still fails because production horizon-regular freefall,
  slow light, volume/GRMHD/ray-bundle shutter semantics, and the
  exact-coplanar prescription are absent.
- The current pbrt-v4 result is
  `/private/tmp/bh_pbrt_camera_v8_authoritative/camera_pbrt_benchmark.json`,
  SHA-256
  `7e18603048a8881eea69e2f115809de00cea86f19726687cdac72c0d99ffd00a`.
  The bound production binary/metallib/pair-manifest are
  `cba9380847e6390216c538e390717eec25a030554a991d09a648f1ee65582a92` /
  `f4958274af400923b829bc828c26f6828f5ba4cebf8ef8e352905694c5c4e50b` /
  `6931039150a26aa1bc5acf46935c060dd3cd47b90602fdaa314dfb68cf5bbf13`.
  Six pinhole cases remain within `1.439087e-7` local-direction error and
  `2.756587e-5 px` reprojection error; differential-neighbor local-direction
  and footprint maxima are `1.849898e-7` and `2.532810e-5 px`. All 192
  normal-render rays are physical and the repeat is byte-identical. Production finite aperture,
  `RealisticCamera`, absolute scene-to-film spectral irradiance, and measured
  sensor calibration remain outside the claim.

## Audit of current external evidence

### Blacklight analytic reference-only execution

`scripts/benchmark_blacklight_analytic_reference.py` verifies and builds
pristine Blacklight commit `a7c721529d45a767ae51b9b965ebb93483fd1995`
inside the pinned Linux/arm64 Ubuntu image already listed by digest. GCC 9.4.0,
OpenMP, Make, package versions, the source tree, every derived input, the
external executable, output NPY members, build logs, and a separate read-only
checkpoint parser are hashed. The external executable SHA-256 is
`2a8637bfbee075da3540bcd6f4d012502ece761014f259f23895d99d2fd6c0bc`.
No Blacklight source member is patched.

This is not a predeclared publication run. The official `128x128` formula input
preallocates at least `8,257,536,000` bytes for its three DP geodesic arrays,
already more than the pinned Docker VM's `8,225,783,808` bytes, and an
exploratory exact run was OOM-killed. Run 1 and run 2 are retained as
`FAIL-RUN`: they exposed `46/1024` and `1/4096` unexpected geodesics before
post-observation storage/retry capacity changes. The final harness explicitly
sets `thresholdChosenBeforeRun=false`; these capacity values cannot become a
publication tolerance.

The final run has zero unexpected or nonfinite rays. Upstream checkpoint data
shows maximum used-step/capacity pairs of `5744/7000`, `6455/7000`, and
`6602/10000` for the `16/32/64` spatial levels, and
`5210/16000`, `6455/16000`, and `9249/16000` for the fixed-screen integrator
levels. The formerly failed flat ray `1640` is retained with its exact initial
Kerr-Schild Cartesian position/momentum and `E/Lz/Q` in the metrics. The
fixed-`32x32` integrator series converges (`p=1.7708`, finest relative
integrated-intensity difference `8.30e-6`; image NRMSE decreases from
`4.13e-5` to `1.42e-5`) and all repeated NPY numeric members are byte-identical.
Whole NPZ archives differ only because the upstream writer stores ZIP
timestamps.

The overall result nevertheless remains `FAIL-RUN`: the spatial image NRMSE
decreases from `0.0872` to `0.0550`, but the integrated-intensity difference
grows from `2.70e-6` at `16->32` to `8.04e-5` at `32->64`, violating the
mandatory monotonic convergence rule. Evidence is at
`/private/tmp/bh_blacklight_analytic_reference_run3/`; metrics, manifest, and
report SHA-256 values are respectively
`f0147bfb75a24b4991238c0bbbc77f19321ae5a6d3a69858e71db3451ac50f38`,
`201f60ff7b0af49a9077acc23e8551e6ce1e23bd02ddc1687701bf59132361e6`,
and `826feaf30d5dab82d6d6fd4fe92072cdcb60899efca79063a0fc91918e480464`.
The script SHA-256 for that run is
`0932b4b7cc1f87b36f43df317cea21899192c72b85bbd4c5994d932ce7d1fd93`.
`productionRendererExecuted=false`, `productionRendererCompared=false`, and
`scientificPromotionPassed=false`; this run provides no RT-1 image equality.

### grtrans full-executable THINDISK and selected-event probe

`scripts/benchmark_grtrans_external_probe.py` checks out exact grtrans commit
`c76cb11fa1396516f38ba6f972c68fbb5b5ae984`, rejects tracked source changes,
verifies its deterministic `git archive`, and builds the complete executable
without a grtrans source patch. The build is isolated in digest-pinned
`ubuntu@sha256:8feb4d8ca5354def3d8fce243717141ce31e2c428701f6682bd2fafe15388214`
on `linux/arm64` with GNU Fortran 9.4.0, CFITSIO 3.47, and Make 4.2.1.
The executable hash is
`b088fd8cc091263fe8b20c03c29701d4319fb5c106a6e361093eb5d5a6155bc9`.

The frozen surface fixture is Kerr Boyer-Lindquist, signature `-+++`,
`G=M=c=1`, `a=0.9`, `mu=0.5`, `phi0=-0.5`, a midpoint-sampled
`[-15,15]^2 M` 16x16 screen, one frequency near `2.41e17 Hz`, and grtrans
`THINDISK` plus `BB`. All 256 intensities are finite; 251 are positive. The
raw image is repeat byte-identical with SHA-256
`1d21e43997d96d8de76a3dc92d54f8b08373bdec825570b005c48fdcce88e767`.
Pixel 89 is then executed alone and tied to the full image intensity. Its
initialized pixel plus the first 22 stable geodebug scalars are serialized as
`selected_ray_record.json`, SHA-256
`eba2bd1df39fb18fe91449a9f3db1b168036b26b3461487d1d99400f767377ff`.

The whole single-ray Fortran file is retained and hashed for provenance but is
not an equality gate: when `i1=i2=89`, grtrans does not initialize the other
255 camera-coordinate slots. Gating those bytes would test undefined memory,
not physics. The selected event freezes the asymptotic screen equations,
finite observer event, future-directed `k`, project convention `q=-k`, and
future production comparison fields. It explicitly requires constructing the
Metal debug ray from `E,Lz,Q` and radial/polar signs, exporting invariant and
step histories, and comparing terminal class, `r`, `theta`, wrapped `phi`, and
future `k`; raw affine parameter and coordinate-time origin are excluded until
their conventions are aligned.

Latest evidence is under `/private/tmp/bh_grtrans_external_probe_final/`.
The benchmark-script SHA-256 is
`f15abe2d4c7661defe105ca4871e02644783b63eebdec11acffed54ed64a78ad`;
the metrics, manifest, and report SHA-256 values are respectively
`3d1c1e2945ba92d6f59a002e4d2aee88126177bf0cacf3258a3973675e505237`,
`9f2f4177353ee58f4459d366b22b18d38538195666dd76e46ba8c67ba6effb4e`,
and `a3fd345dec081ac7bdd47d31692b8cba42a0c911fe69713456181f288ba5ca26`.
This is `PASS-SCOPED`: the external executable, 256-pixel surface fixture, and
one selected event ran. It is not a production comparison or scientific
promotion. The machine-readable claims keep
`productionMetalRayCompared=false`, `productionRendererImageCompared=false`,
`productionRendererSpectrumCompared=false`, `projectRendererEquality=false`,
and `scientificPromotionPassed=false`. Those flags describe this full-image
probe only; the separate finite-checkpoint production-Metal comparison below
has a narrower, direct equality claim. Whole-image production Metal equality remains false.

### Direct production Metal versus grtrans finite-checkpoint rays

`scripts/benchmark_production_grtrans_ray_equality.py` now dispatches the
Xcode-built precise Release metallib, not a CPU copy of the integrator. The
validation function is compile-time opt-in only: the default library does not
contain `traceKerrReferenceCorpusV2`, while the guarded library contains
exactly that one additional function. Both builds use the same source and
`MTL_FAST_MATH=NO`. A normal 8x6 Kerr render is run through both executables;
its 3,072-byte collision payload, PNG, and 768-byte packed parameters are
byte-identical. The metadata physics/interpreter fields agree; the expected
metallib path/hash difference is excluded from raw equality and both values are
independently verified against the exact loaded bytes. V2 explicitly stores
`q_t/E=+1`, `q_phi/E=-Lz/E`, `q_r/E`, and `q_theta/E`; Metal independently
recomputes nullness and Carter Q and fails before integration instead of
projecting or repairing an invalid checkpoint.

The direct far-screen attempt is retained, not superseded. At geokerr's finite
infinity truncation `r=10,125,000 M`, all 15 Metal records terminated
`InvalidState` (status 4) with zero accepted steps. In binary32 the current
Boyer-Lindquist RHS forms `D^2=(Sigma Delta)^2` and quotient products of order
`r^7`; these overflow or cancel to non-finite values independently of step
size. Evidence is
`/private/tmp/bh_production_grtrans_ray_equality_final_v2_20260720/`; metrics,
manifest, and report SHA-256 values are respectively
`1a9d2e092c844ccb0fc0401726b1123b28ee73b0e6df7e43f3eb3385653d2ec4`,
`343732a23e697af7b4dc7e761365df453a902775c6ee4ef30b90a0277ae72b05`, and
`85faf21f7ea0d99eee5a4e31c02649afaa85a6a064539bdb1bc96f6f6376024b`.

Two harness failures are also preserved as provenance rather than hidden.
Pinned grtrans declares its filenames as `character(len=20)`, so the first
absolute evidence paths were truncated and the run failed; the corrected
harness runs inside the evidence directory with short relative names. The
first ordinary-render check likewise expected a shell-wrapper
`collisions.bin`, while direct Swift execution authoritatively writes
`image.collisions.bin`; V3 gates that real path. Those corrections alter only
harness I/O, not the external source, ray equations, renderer dispatch, or
frozen physics thresholds.

V3 freezes `standard=1,uout=10^-3`, requested `nup=4096`, and the first valid
grtrans output for each of five predeclared screen rays. Infinity to checkpoint
remains grtrans-only and outside the equality claim. Its failed event-root gate
is retained at
`/private/tmp/bh_production_grtrans_ray_equality_final_v3_20260720/`: pixel 61
missed the frozen `2e-5 rad` cap with theta/wrapped-phi errors
`2.2335849e-5/2.0637716e-5`. That result was not hidden or reclassified.

Authoritative V8 reruns the unchanged five-ray finite-checkpoint corpus on the
exact product triplet declared above. It is `PASS-SCOPED`: all three frozen `h/tolerance`
levels have the correct disk-hit terminal class, and the four rays outside the
predeclared separatrix band pass endpoint, future-momentum, null/Carter-drift,
and composite-refinement gates. Finest errors over the corpus are
`2.621799e-6` relative in `r`, `1.029172e-6` in `theta`, `4.450310e-6` in
wrapped `phi`, and `6.321313e-6` relative in future `k`. The selected interior
ray is reported but is not used to promote behavior within the separatrix band.

The event solver uses five same-origin DP45 midpoint contractions followed by
one same-origin in-bracket secant evaluation, half-open event ownership
`(left,right]`, and an uncommitted parent-step retry at `h/2` when the event is
unresolved. Its annulus gate conservatively requires finite strict same-sign
Hamiltonian `dr/dlambda` at the final left endpoint, returned event, and right
endpoint. That is a three-state ambiguity rejection, not an interval proof of
the complete radial excursion. A radial-potential/interval enclosure and
certified earliest-event ordering remain required before broader promotion.

Authoritative V8 evidence is
`/private/tmp/bh_grtrans_ray_equality_v8_authoritative_v3/`; metrics,
manifest, and report SHA-256 values are respectively
`f0fc4f21c19b6ff02961aacbc764176c172955480dfc6c0380f2b3b2380d133b`,
`55b14513e986dbdd04c94117f89d6f8b00dc3970f2d002ac1bf953c593c20df2`, and
`99eea47cf6f9c2e1cae2b7232f750b7b5f3a563cbe20550baa440d2b992846fc`.
The product-pair source aggregate is
`8313e3e1a55d09cfb21d04a118dade46771ed0aae0476441a5aa08fb4df4741e`;
default and guarded metallibs are
`f4958274af400923b829bc828c26f6828f5ba4cebf8ef8e352905694c5c4e50b`
and `c815ae08a1d0c1052a678a19bcbbd9a6bcb303f1bce2bc333ecd676e3c494233`.
The script SHA-256 is
`bf58de11c96bc680688e2e384736f5affa32ddf3def968950b2365b53e011b27`.
Infinity-to-checkpoint equality, signed spin, exact-polar mapping, higher-order
crossings, critical curves, whole images, spectra, and a second external ray
implementation remain open; `scientificPromotionPassed=false`.

### IPOLE unpolarized scalar-step comparison

`scripts/validate_covariant_transfer_reference.py` verifies the frozen IPOLE
archive and source member, requires the exact `approximate_solve` function hash,
then compiles and executes that unmodified function in an isolated C99 harness.
The shared nine-case matrix covers vacuum, pure emission, `tau -> 0`, both
sides of IPOLE's small-optical-depth branch, moderate absorption, and
`tau=50/1000`. The latest scoped run has maximum endpoint absolute error
`4.95e-15` and exact optical-depth accumulation at
`/private/tmp/bh_covariant_transfer_reference/covariant_transfer_reference_metrics.json`.
Its manifest freezes the archive/function/harness/binary/compiler/case hashes
and explicitly records `fullIpoleExecutableExecuted=false` and
`productionRendererExecuted=false`.

Latest scoped artifact identities:

- validator SHA-256
  `b0479dc55b79b1aea8687f7c19277cee8baf7ecc98c3c31aa34595b7fc8dc787`;
- metrics SHA-256
  `22cee9327bc79e39c878d2d84766491aedc527d0331b922d62d674233bd0e9b4`;
- report SHA-256
  `558fbd991199e86160d8487f8f05f94bd4c40c1a04a002b1d5f8d38e09e925dd`;
- compiled IPOLE function SHA-256
  `f45804d722947bc49a9751a2490fbd487bb02abe2b056de276c5f72072955100`;
- case-matrix SHA-256
  `41cca0f46b528e79838065ee292edc38d2f3cf7c7c3d45b312358b0bd5bba02b`.

This closes only the external constant-coefficient Stokes-I scalar-step
subdomain. By itself it does not establish IPOLE geodesics, coefficient
generation, polarized tensor transport, analytic images, GRMHD images, or
equality with the production renderer. The separate coefficient and production
candidate below advances some of those internal prerequisites, but `RT-0`
remains `FAIL-PROMOTION` and `RT-1` remains blocked on an identity-compatible,
completed common evolved project image and diagnostic set.

### RT-COV-1a validation-only Metal comparison

`scripts/validate_rt_covariant_metal_probe.py` compiles the complete current
`integral.metal` translation unit with safe-precise flags and the opt-in
`BH_ENABLE_RT_COVARIANT_TRANSFER_PROBE` macro, dispatches the isolated kernel on
the actual Metal device, and compares its 39 readbacks with an independent
binary64 Kerr--Schild/frame/transfer implementation. It freshly reruns and
cryptographically binds the pinned IPOLE scalar reference above. Exact-zero
and both signs of `q_t`, spins `+/-0.998`, affine gauge invariance, cm/Hz affine
units, front-to-back order, semigroup/refinement, high optical depth, invalid
domains, and four runtime mutants all pass. The conditioned-exterior maxima are
`4.3511e-6` Metal-versus-reference scaled error, `1.9397e-7` for `|u.u+1|`,
and `4.6166e-5` for accepted scaled `|q.q|`; an out-of-scope near-extremal BL
conditioning witness reaches `3.5252e-2` and is rejected fail-closed.

Evidence:

- report
  `/private/tmp/rt_cov_1b_metal_probe_final_v3/rt_covariant_metal_probe_report.json`,
  SHA-256
  `6979d5d256a6bf5a2d9ce1af8d538cde016e65a577603dfe1b93e89b69a7648a`;
- artifact manifest SHA-256
  `a50d1d31279205beed8bc36cae6e25a80a5d2e39394db20b4746f8b956c8b73f`;
- opt-in normal metallib SHA-256
  `8747d357a0a7a75cc55e43a22768c7eedae5c8b171781cea5cc19dc89116de6e`;
- validator SHA-256
  `87fae296ce5adbcbf74a40ca4ae79cad7d57a5f7cd6437ad9280143bdc63e7bc`.

The result is `PASS-SCOPED-RT-COV-1A-METAL`. It explicitly records
`productionRenderActivated=false` and `scientificPromotion=false`: no
production ray is activated by this probe. The separately gated RT-COV-1b
production candidate below does not retroactively broaden the RT-COV-1a claim.

### RT-COV-1b thermal coefficient, dense output, and production candidate

`scripts/validate_rt_covariant_thermal_synchrotron.py` compiles and executes
the pinned IPOLE/Symphony commit's unmodified
`maxwell_juettner_dexter_I` and `I_I` functions on a 162-row binary64 grid.
Maximum relative errors are `5.6934e-14` for `j_nu` and `5.6771e-14` for the
fit function. Its actual safe-precise Metal dispatch covers 191 rows: 40 invoke
the fit, three return successful analytic exact zero for zero density, field,
or pitch without invoking the fit or entering an exclusion ledger, 133 are
coefficient-domain-excluded with exact zero coefficients, and 15 are
invalid/unresolved. Thirty-one fit-evaluated rows are common to Metal
and IPOLE. Maximum direct Metal/IPOLE `j_nu` relative error is `2.5536e-6`;
Metal/binary64 maxima are `2.6871e-6`, `2.7483e-6`, and `1.3927e-7` for
`j_nu`, `alpha_nu`, and `j_nu/alpha_nu`. Invalid input, positive-coefficient
binary32 underflow, and `nu_obs`-instead-of-`nu_emit` mutations are detected.
The declared coefficient is fluid-comoving, Gaussian-cgs per frequency,
evaluated at `nu_emit=nu_obs/g`, and restricted to strict `Theta_e>3` and
physical `nu_emit/nu_c>1`; `nu_c` excludes the pinned evaluator's `+1 Hz`
floor. Other finite-positive cells remain in the snapshot without clamps and
produce exact zero coefficients rather than invalid rays.

Coefficient evidence:

- report
  `/private/tmp/bh_rt_covariant_thermal_synchrotron_hot_domain_final/rt_covariant_thermal_synchrotron_report.json`,
  SHA-256
  `191e97db3a1c7c59073f961dbe47a405160c4274f5999003d8a916e73d69fe97`;
- manifest SHA-256
  `92c6004656be9bc7dd4737b7332c913638cafbe426d485c8b8fcb83e699ef966`.

The independent policy validator additionally passes 15/15 source contracts,
ten exact boundary rows, six targeted mutations, the unchanged CollisionInfo64
ABI, and a full Metal translation-unit compile. Its precedence is invalid,
`sigma>1` exclusion, analytic exact-zero boundary, coefficient-domain
exclusion, then fit evaluation; the analytic boundary is successful and not
counted as an exclusion. Evidence:
`/private/tmp/bh_rt_covariant_hot_domain_policy/rt_covariant_hot_domain_policy_report.json`,
SHA-256 `9d825e9942d1b5a1db24156a6c2cbe0b3f08a547ebe03bdfa568be72145c0eef`.

`scripts/validate_rt_covariant_dense_output.py` dispatches the shared Metal
cubic-Hermite segment state on 18 physical rows at
`h/M=0.02/0.01/0.005`, compares it with direct fractional production DP5(4)
trials, and rejects nine invalid rows. Maximum Hermite/direct differences are
`9.5367e-7` in `r`, `1.1921e-7` in `theta`, `4.7684e-7` in wrapped `phi`,
`5.7220e-6` in `p_r`, `5.9605e-8` in `p_theta`, `4.7684e-6` in `q.u`, and
`5.6356e-7` relative in `nu_emit`. Maximum Hermite BL/KS null residuals are
`4.8307e-7/1.3985e-7`. The compiled linear-chord mutant reaches BL residual
`7.4640e-4`; the frozen runtime witness gives `8.6683e-5`, above the strict
`8e-5` limit, while Hermite gives `4.5942e-8`. This is internal production-
helper equality, not an independent geodesic-code benchmark.

Dense-output evidence:

- report
  `/private/tmp/rt_cov_1b_dense_output_final_v3/rt_covariant_dense_output_report.json`,
  SHA-256
  `f544c20f4112720be16ab6d655fc8991c69e8e00b67b09ffe782770a90f797f6`;
- manifest SHA-256
  `31db5399f4947acc51d1a525898b48d61fc647dcc1fd4acd931c73b4d85c9b8b`.

`scripts/validate_rt_covariant_grmhd_production.py` then selects function
constant 6 and executes `runtime-gated-rt-cov-1b-candidate-v1` in a clean
Release renderer. Admission requires nonzero Kerr, calibrated hash-bound exact
HARM/KHARMA vectors, finite positive unclamped `Theta_e` in every voxel,
neutral source and scale controls, one instantaneous fast-light observer, single-frequency
unpolarized Stokes I, and zero incident boundary radiance. Explicit `on` fails
before output for an unmet gate; `auto` falls back with function constant 6
off. Local `sigma>1` samples are source-excluded before the separate Dexter
domain exclusion. ID66/67 export disjoint fraction/count/path ledgers, while
invalid samples still commit no partial radiative hit.

The clean Release pre-native-post-interpolation-closure baseline passes all 58
scoped production checks. The predeclared scored 16x16 renders at
`h/M=0.04/0.02/0.01` each have 256/256 physical terminals (`219` escape,
`37` capture, no invalid/unset/step-limit terminal) and 22 positive-intensity
records. The medium collision payload and terminal ledger repeat bitwise.
Coarse-to-medium / medium-to-fine scalar-intensity NRMSE values are
`1.42222e-3 / 1.23991e-3`, flux differences are
`3.09383e-5 / 2.75318e-4`, and hit/terminal disagreement is zero. This is an
observed monotone contraction over the scored range, not a strict observed-order
claim.

The production run also records the finer `h/M=0.005` result. Its
`0.01 -> 0.005` NRMSE/flux/max-pixel differences are
`1.41348e-3 / 4.66696e-4 / 1.68076e-3`, while hit and terminal topology remain
identical and all absolute gates pass. Because that NRMSE is `3.635%` above
the frozen `1.10` monotone gate, the report preserves it as
`fine-floor-limited-bounded-stability`, sets
`strictObservedOrderClaimAllowed=false`, and does not claim that the finest
probe is better. Maximum Planck brightness-temperature relative error is
`1.35112e-7`. A superluminal-beta fault makes 37 rays invalid, including 21
with positive baseline signal, and verifies `hit=0` for all invalid terminals.
ID66/67 each export 102 all-path-excluded rows with exact ledger algebra and
the fixed CollisionInfo64 payload `noise=excludedPathRs/totalValidSamplePathRs`,
`emit_r_norm=excludedSampleCount`, `emit_phi=excludedPathRs`, and
`emit_z_norm=totalValidSamplePathRs`.

Production evidence:

- report
  `/private/tmp/bh_rt_covariant_grmhd_hot_domain_production_final/rt_covariant_grmhd_production_report.json`,
  SHA-256
  `df0a60cf7303cfee0f217adcd10bad788117fa0fd1865cf076deab6c04dc2554`;
- artifact-manifest SHA-256
  `24d0e2aa544aec2da350587d55e6e18234d827229c85a5ba82928659d45cd82e`;
- final-manifest SHA-256
  `dee24d33ff2d46a11edd558ee1c9fefce3809d9a4a42fe897b9841a7f68dd0af`;
- clean Release log
  `/private/tmp/bh_rt_covariant_grmhd_hot_domain_production_final/logs/xcodebuild_release.log`,
  SHA-256
  `1d2da01e40e541013f45120488186644f2f5bea1f7958afd4b36d6137b507dfe`;
- executable/metallib/pair-manifest SHA-256
  `37e456a44e04639f38c0de5877be529426c563c3c77389dd56acb3bb4a612abd` /
  `fcbacb24237f52d94f5016e24b73f13daa94200cc05c5ceb79dfc2f4c5ffeea2` /
  `fe4ef805009a6f47b656d3f24c0d312471764834664ee89288e4f40110555585`;
- pre-native-baseline production source-set aggregate, identical before/after
  that run,
  `9016873128130d991e84e04e6f745086ae12229c6b3cb31c58c5a8630fea5930`.

The full-render fixture is synthetic, analytic, and unevolved at `a=0.7`.
The pristine external programs have since run one common evolved nonzero-spin
snapshot, but there is still no identity-compatible completed project image.
The Dexter fit is not claimed outside strict `Theta_e>3` and
`nu_emit/nu_c>1`; excluded cells remain valid zero-coefficient source samples.
Schwarzschild, moving/worldline observers, shutter integration,
slow light, polarization/Faraday terms, nonzero boundary illumination, and
absolute observer-spectrum/flux calibration are outside scope. The production
report therefore simultaneously records `productionRenderActivated=true`,
`scientificPromotion=false`, `absoluteFluxClaimAllowed=false`, and
`externalEvolvedSnapshotEquality=false`. Neither `RT-0` nor `RT-1` is promoted.

### Pristine external evolved snapshot and project fail-closed contract

`scripts/benchmark_external_grrt_common_snapshot.py` was freshly rerun on the
151,038,200-byte public Illinois/KHARMA SANE `a=+0.5` dump, SHA-256
`80c258fbdae757409179b5dfcdb216ad33b9fc6d50866f441b36f08e950dc7ba`.
Pristine IPOLE `7f7a482c...` and pristine Blacklight `a7c72152...` each produced
two exact numeric repeats at 230 GHz and 16x16. The result is deliberately
`FAIL-PROMOTION`: intensity correlation is `0.9957208022`, IPOLE-reference
intensity NMSE is `0.0913982144`, optical-depth NMSE is `0.0834449781`, and
integrated-flux relative difference is `0.2763896240`. Evidence is under
`/private/tmp/bh_external_grrt_common_snapshot_contract_rerun/`; report and
final-manifest SHA-256 are
`ccef26df4071070f6abe7c0ad4b248b915d273879f1694026c12c34fb30c41bb`
and
`cad2404b84c2ed536daa847bafb1410d6156b80e3d206c377c8ecc8f4d0ed20c`.

`scripts/benchmark_project_external_grrt_contract.py` applies the versioned
machine-readable policy
`docs/realism/external_grrt_comparator_contract_v1.json`. It freezes the
snapshot and code provenance, signed spin and coordinate conventions, HARM
`startx3=0`, `dx3=2pi/128`, cell centers
`x3_k=startx3+(k+1/2)dx3`, project `phi_BL_j=2pi*j/N` texture nodes, camera
tetrad/FOV/pixel rays, fast-light time, mass/density/magnetic units, composition,
electron closure and number density, frequency, coefficient formula/constants
and domain, boundary condition, terminal policy, raw intensity, optical depth,
source location, pixel solid angle, and Jy conversion before project output is
inspected. The mutation suite detects a half-cell x3 shift, an output-phi
half-node shift, the pristine IPOLE horizontal `-0.01/nx` ray offset, false
coefficient/electron-density equality, native-versus-resampled aliasing, and
false terminal/source-output availability. A patched external coefficient lane
cannot vote as independent validation.

The actual project attempt binds the frozen Release executable/metallib/pair
manifest SHA-256 values
`29c3ead5af2000913edc3e2e69518af1e0e4f21ab422c32c1f14e8a5e8163790` /
`fcbacb24237f52d94f5016e24b73f13daa94200cc05c5ceb79dfc2f4c5ffeea2` /
`022ab3473fd3f6b711c7920c25bebeb055c2407ab5c2e2849a20c64eff1ce991`
to the current 67-file source aggregate
`9e4870c8bca26ab94f684433252b6a395c9cfcff7642af6a2e86b36c482477aa`.
The 48x64x48 primitive-first fixture passes all twelve builder/metadata gates,
including native post-interpolation closure and absolute x3 origin. Both
production repeats then fail closed identically: `232` invalid and `24`
step-limit terminals, `0/256` accepted physical terminals, and no collision or
metadata output file. This is execution evidence, not an image comparison.

The final evidence is under
`/private/tmp/bh_project_external_grrt_contract_final/`. Predeclared-contract,
report, artifact-manifest, and final-manifest SHA-256 are respectively
`dbc7a869604aa9291bc42e9e00f6b5d594cf60a68e9252c250ec40b048e9b480`,
`c6fe02642639ac9f19112552b0ba3950a10c2a5d1f44d414eec6bb50e4df9fc7`,
`4b5aadd45035e6e6e16db491508299271234a2a79d4b84f8c55e92c2ac16e173`,
and
`1ea767524af4997d4ebabd7f4d49524562f7e93492b7830256a34b4c26c77ab2`.
The harness itself passes and the repository/product remain stable during the
run, but numerical scoring is correctly not authorized. `RT-1` remains
`FAIL-PROMOTION / BLOCKED`.

### SIM5 returning-ray comparison

`scripts/benchmark_returning_radiation_sim5.py` is the strongest existing
independent-code result. It compiles a SIM5 geodesic harness and the Swift
returning-radiation implementation, records the SIM5 commit, and checks
classification and returned-ray landing radius. Its current script SHA-256 is
`9e1f9a7ffa37eb33e16d4eab208385aa3554714a4d61ab8bf7275e5fc4739a80`;
the current evidence is
`/private/tmp/bh_returning_current_20260720_sim5/sim5_benchmark.json`, SHA-256
`2fbb2b29ebce3683f3c441b00431b209c9758646e65c2177ebc370db2c9a50e8`.
It reports 181/181 classifications across the SIM5-supported subset, 32
returned pairs, and maximum landing-radius relative error `7.807973e-6`.

Limitations that prevent broader promotion:

- it exercises `ReturningRadiation.swift`, not the production Metal camera-ray
  integrator;
- eight SIM5 `GEOD_TYPE_RR_BH` cases are explicitly unsupported and excluded;
- it records no three-level convergence series;
- SIM5 is the only executed external implementation.

### SIM5 production-equation trajectory comparison

`scripts/benchmark_geodesic_trajectory_sim5.py` compiles the direct
connection-based integrator from pinned SIM5 and compares it with a binary64
CPU transcription of the production Metal Kerr Hamiltonian RHS and
Dormand-Prince 4/5 controller. The frozen corpus has signed spins
`-0.9/0/+0.9`, finite-ZAMO general-inclination rays, both equatorial critical
photon-orbit branches, and predeclared `+/-0.5%` critical offsets outside a
`+/-0.1%` separatrix exclusion band. The mapping is
`q=-k`, `q_t/E=+1`, `q_phi/E=-Lz/E`, in Boyer-Lindquist coordinates with
`G=M=c=1`.

At step ceilings `0.02/0.01/0.005 M`, the latest scoped run reports:

- 24/24 affine checkpoints inside the hard caps; the 72 scored checkpoint
  coordinate rows are all monotonic under refinement (regular affine
  `10 M`, near-critical strong-field affine `17 M`);
- 12/12 regular and 12/12 near-critical terminal classes agree at all three
  levels, including the analytically predeclared capture/escape side;
- finest regular-checkpoint maxima
  `|dr|=1.0143158e-6`, `|dtheta|=2.1019662e-7`, and wrapped
  `|dphi|=1.6014346e-7`;
- finest near-critical event maxima `|d affine|=1.6648989e-4` and wrapped
  `|dphi|=7.4677490e-4`;
- zero failed cases in the scoped checkpoint/class gate.

The event coordinates are not promoted: only 47/72 event-coordinate rows are
monotonic across all three refinements. Capture is also a declared stretched
Boyer-Lindquist surface `r=r_+ + 0.05`, not a horizon-penetrating chart event.
Pinned SIM5 has a removable `0/0` in `kerr_connection` at exact `a=0`, so its
unmodified `a=1e-12` result is explicitly used as the Schwarzschild limit while
the project mirror remains exactly `a=0`. Apple Clang builds SIM5's own
file-scope `k_deriv` branch because its ordinary host branch uses a GNU nested
function; the compatibility translation-unit hash is recorded in the
manifest.

This evidence is equation-linked, not operation-linked: it does not execute
the production Metal float kernel or read back a production pixel trajectory.
It therefore closes only the CPU-equation checkpoint and event-class
subdomains. Gyoto/grtrans trajectories, production turning points, exact
Metal endpoint equality, and a regular horizon chart remain required.

Evidence paths and current hashes:

- script SHA-256
  `3160cc3cba89d476de47286c9aace5cf8e52d545e531ffdcc281c392d4ab2730`;
- manifest
  `/private/tmp/bh_geodesic_trajectory_sim5/geodesic_trajectory_sim5_manifest.json`
  (this records the dirty-worktree hashes and is regenerated on every run);
- metrics
  `/private/tmp/bh_geodesic_trajectory_sim5/geodesic_trajectory_sim5_metrics.json`,
  SHA-256 `8106777e4979d381e35f0d0d2f10911fea81ee7ded39921f010ae583affb2db9`;
- report `/private/tmp/bh_geodesic_trajectory_sim5/GEO_EXT_TRAJ_1_REPORT.md`,
  SHA-256 `9e65edfa8bc1b90b0694f6f83866c31a35dcbfe7d90b0b78f132f8cd22c3d800`.

### SIM5 Page-Thorne local-flux comparison

`scripts/benchmark_nt_flux_sim5.py` extracts and compiles the pinned SIM5
`disk_nt_r_min` and `disk_nt_flux` function bodies. It removes only SIM5's
published cgs mass/accretion-rate factor; neither curve is peak-normalized.
The renderer equation is represented by a token-hash-bound, operation-rounded
binary32 mirror because Metal has no portable scalar GPU readback in this
fixture. The current script SHA-256 is
`6860434bcb1331047d5efae4c4492681e8205547d26d6cd12d307eb2b6cdc2f2`;
the current pointwise evidence is
`/private/tmp/bh_nt_flux_sim5_current_20260720/nt_flux_sim5_benchmark.json`,
SHA-256
`2d8c1c8cc5fcfb6d8a01b3e090847fab2648572904f60500d112f61a9d1c60fb`.
The integrated-energy script SHA-256 is
`6d9d697a71e9178de4ea560966fd8ef1c2993af7687ccafab8706858b42e1f05`;
the current integrated evidence is
`/private/tmp/bh_nt_luminosity_sim5_current_20260720/nt_luminosity_sim5_benchmark.json`,
SHA-256
`455e205e36c7d6b16904688c71e85a8c1c3f16f1a340b7ee00210b7b12b98286`.

The pointwise result passes the declared local-flux tolerances, including the
zero-torque edge. `scripts/benchmark_nt_luminosity_sim5.py` then integrates the
same compiled external flux over both faces with the `-u_t` energy factor. It
separately accounts for SIM5's deliberate `r_ISCO+10^-3 M` boundary and for
production's exact ISCO, and checks the binding-energy identities without peak
normalization. This closes the scoped local-source annular-energy equation; it
does not validate direct GPU scalar evaluation, grtrans, photon capture,
returning transfer, normalized body/skin/corona spectra, or an observer
spectrum. Those remain required before full `NT-0/NT-1` promotion.

### Cunningham kernel comparison

`scripts/benchmark_returning_radiation_cunningham.py` evaluates a deterministic
receiver-sky quadrature against transcribed Tables 1--3. Its script SHA-256 is
`ba706e97fc18d0a806d419f8629c35ab5f394ebbc82f119409ce359404fbd92e`;
the current evidence SHA-256 is
`286b47a38944a1b772ff07a7136cee2735b7d9b0fd2216a23eaab06663a82dc3`.

The current run uses 50,000 deterministic low-discrepancy receiver-sky
directions and a source-y window of `0.04`. It scores 16/36/49 cells at spins
`0.9/0.99/0.9981`; median relative errors are `2.74/2.28/2.33%`, p90 errors
`8.19/8.38/9.01%`, and maxima `9.67/12.59/12.29%`. The pass is real for its
scripted aggregate thresholds, but those thresholds are not a substitute for
cellwise quadrature uncertainty. The manually transcribed table, plunging-gas
rows/columns, and weak cells are outside the scored claim. Promotion requires
a machine-readable transcription artifact tied to the pinned paper PDF and a
convergence interval for every scored cell.

### KERRBB trend comparison

`scripts/benchmark_returning_radiation_kerrbb.py` executes the official XSPEC
model and records version `12.15.1`. Its script SHA-256 is
`ab318f425da9017c8701ca683b78c62229b0a3e9661692f9f01e8ff6e97004c3`;
the current evidence SHA-256 is
`dd655c961ef983e846ad72989c79289b288ca07c41cab4a2bb284a833431bd04`.

The script correctly labels itself a trend gate. KERRBB produces an
observer-transferred X-ray spectrum while the Swift result is local deposited
power. Monotonic agreement therefore cannot validate the NT spectrum,
redshift map, absolute flux, or returning-radiation kernel.

### Returning-radiation internal audit and render integration

`scripts/audit_returning_radiation_transfer.py` passes the current
production-sampling one-bounce ledger and invariant/limited-opt-in gates for
spins `-0.9/0/0.9/0.99/0.9981`. Its own output records that no external
radius-resolved benchmark is executed by that script and keeps
`scientificPromotionPassed=false`. Evidence is
`/private/tmp/bh_returning_current_20260720_transfer_full/transfer_audit.json`,
SHA-256
`e315216cc141ffa9d03365295c81c853e5195719fbf372667009ca32c6f6d7c6`.
The orbit-normalization fixture separately passes with maximum
`|u_mu u^mu+1|=1.421085e-14`; that is an internal algebraic gate, not an
external transfer benchmark.

`scripts/validate_returning_radiation_render.py` then exercises the LUT through
a fixed-source/fixed-camera scientific-linear float4 radiance/depth render.
On/off output is finite, depth is identical, 3,868 pixels carry radiance, and
the integrated on/off luminance ratio is `1.0182234536`. A second invocation
reproduces both float buffers, both PNGs, and the validation JSON byte for byte.
The validation JSON is
`/private/tmp/bh_returning_current_20260720_render/render_validation.json`,
SHA-256
`71e0a07b4fe905b5022fe57d457f68cc4772d7bcb785b9f6924d6523169fcf1f`.
This proves only deterministic renderer integration and a nonzero LUT effect.
It does not prove absolute energy conservation, correct common-observer
transfer, KERRBB spectral equality, a plunging-flow model, or external
multi-bounce agreement.

### Production artifact and thin-endpoint provenance gates

These are local prerequisites, not independent-code physics benchmarks.
`scripts/validate_renderer_product_pair_freshness.py` passes 59/59 checks for
the cached GUI and `--no-build` launch surfaces: a launchable product requires
an adjacent nonempty executable, `default.metallib`, and
`renderer_product_pair_v1.json`; the manifest binds both product hashes, math
mode, packed ABI protocol, and the exact source ledger. Incomplete, stale,
cross-paired, or protocol-mismatched triplets reject. Evidence is
`/private/tmp/bh_v5_release_preview_product_pair_freshness.json`,
SHA-256
`9ee115c4ef4208f2a36461266d2bd1683df2c56fcc3f98e6766203321a149974`.
The six independently compiled actual-product cross-cases also pass, report
SHA-256
`78a1f875a3fd37b3b4ea36ba9ee4ed7863e99cf41c4fbc32732793afde1121c9`.

The current endpoint-specific gate
`scripts/validate_thin_surface_endpoint_provenance.py` passes 87/87 checks on
the V5 8x6 Release product (binary/metallib SHA-256
`4d54c38381ce50a75b3f6d1dd67501f4083a0ee5fc8b3372598cbd44ebb62393` /
`f131e699f310c63f0cd82f034bfc109e674a6feebe1783020b077459c665035d`).
It distinguishes function-constant mode 0
(`legacy-thin-surface-v1`) from mode 2 (`precision-thin-profile-v1`), records
the actual trace kernel and loaded metallib path/hash/policy, obtains 37 disk
hits with zero unset terminals in both modes, proves repeat and same-metallib
absolute-override collision/PNG equality, retains a physics sidecar when
collisions are discarded, and fails closed for relative metallib overrides and
an observer launched on the emitting annulus. Evidence is
`/private/tmp/bh_v5_endpoint_step_fix_thin_surface_20260721a/thin_surface_endpoint_provenance.json`,
SHA-256
`a2e29faa0e0f489b1a4bce3cbb515c550662d6eead7f6c64987270f433b571dd`.

Exact-coplanar provenance is intentionally separate from this ordinary
endpoint fixture. Production observer-worldline V5 uses an odd-height 16x9
scene to isolate the equatorial scanline and requires its 16 pixels to fail
closed while the remaining 128 terminals are physical. This documents the
current conservative behavior: every exactly coplanar zero-thickness ray is
invalidated, even though the test does not prove that every such ray has a
physical emitting-annulus overlap. Finite-thickness transfer or a validated
one-sided coplanar/limb limit is still required. Neither provenance gate
validates external trajectories, radiative transfer, source energetics, or
scientific promotion.

### MRI preview playback and HDF5/GUI evidence

The artifact-reliability contract passes 16/16 at
`/private/tmp/bh_mri_artifact_reliability/validation.json`, SHA-256
`fdc004401d74698ae6b46961ecdb6d0104a3dd2d9362fa28480b40ae591cb8e9`.
Atomic HDF5 preparation, content-addressed cache/repair, external time-series
loading, bounded GUI log capture, and explicit radiative-`T_eff`
certification gates pass. The canonical 512-square morphology artifact guard
is `/private/tmp/bh_v5_mri_render_morphology_512/mri_render_morphology_metrics.json`,
SHA-256
`a9973f3181a226b02c4d59230c12c8019c803214f44b477ea164812a4d8a4f4f`.
At 144x80, exact Release safe-precise playback reports
`p50=0.220807 s`, `p95=0.266944 s`, or `4.52884 fps` (metrics SHA-256
`8c93c9c177022428e9c4bb6196edebe0c6729ee71815501fff82d9953e3de883`).
PreviewRelease reports `p50=0.0826605 s`, `p95=0.0857990 s`, or
`12.0977 fps` (metrics SHA-256
`3656ac2d31d8774282afb06973c244b9ac5e50bc8fe7f2b65629347b1ed0e113`),
but that product is explicitly `fast-preview-non-scientific`.

This is `PASS-SCOPED`, not MRI physics promotion. Profile 7 contributes no
procedural bridge/probe/cloud noise, precision texture, PCD, or additive hot
skin. The bootstrap is spatially constant in all visible channels and injects
no local-box spatial phase, global Fourier phase, or shear-wound spiral. A
separate certified external radiative-`T_eff` stack may vary only its bounded
temperature multiplier channel; its monotonic raw-radiance response passes at
`/private/tmp/bh_mri_radiative_teff_v8_authoritative/validation.json`, SHA-256
`c7e37a80dccd42332dca4b93c4c1c4f317aca7a8fe04a4feefb3582905e510bb`.
That axisymmetric one-point fixture proves source plumbing and response only.
It contains no physical MRI filament morphology, global disk phase relation,
radiative photosphere, or converged global GRMHD dynamics. Scientific
promotion therefore remains false, and the PreviewRelease timing must not be
presented as scientific real time.

Source selection clears the old preview image and source provenance before
preparation, and generation/source-ID guards reject late frames. The direct
launcher, Xcode target, real MRI planner, and auto-preparation path pass 20/20
at `/private/tmp/bh_run_gui_launcher_validation_v2/validation.json`, SHA-256
`eed6acf6569d9874aded60476a30701bf5a2a114afb1ef1882bb5bb6affd102a`.
The 240x134 V5 safe-precise GUI-pose render has a complete 32,160-ray terminal
ledger, but warm Release playback at that resolution reaches only 1.93739 fps.
Thus the render error and stale-swirl failure are fixed while real-time
scientific radiance remains an explicit failed performance claim.

### Internal-only and currently non-promoting evidence

- The geodesic scalar baseline passed at
  `/private/tmp/bh_geodesic_scalar_baseline/geodesic_scalar_baseline.json`, but
  its reference equations are implemented inside this repository.
- Raw-`g` and same-tetrad renderer diagnostics passed at the paths listed in
  `OBS-0`; neither invokes an independent code, and the same-tetrad mode is an
  algebraic route fixture.
- The display-RGB camera RAW audit and the strict spectral HDF5 reference pass
  internally, but no measured sensor or independent optics reference was used.
  The strict result proves only the declared paraxial equation and stochastic
  implementation; it is not a production-render or EMVA/ISO calibration.
- The portable completion-audit presentation fixture passes one evolved SANE
  input plus one freshly generated analytic Fishbone--Moncrief contract input.
  It checks distinct-content hashing, schema loading, and presentation
  isolation; the analytic file is not a second evolved snapshot.
- A separate exact-V8 run uses the genuinely consecutive evolved KHARMA dumps
  5010/5011. The 64x36 presentation suite passes with report SHA-256
  `8caa7e504e2c5a06fa8288bec55a7e999ed32d814b7ef96d46c25e56145f02dc`.
  The 128x72 raw HDR/terminal audit passes all 17 aggregate checks at
  `/private/tmp/bh_grmhd_v8_consecutive_render/authoritative_v8_consecutive_grmhd_report.json`,
  SHA-256
  `db8d061a2596e59645a72c98991e0d4ee274593b15049fc023b8b801cca4f618`.
  Both frames have 9,216/9,216 physical terminals, zero consistency failures,
  and different finite HDR payloads. This is evolved-input plumbing and
  deterministic temporal-response evidence, not temporal convergence or
  calibrated physical GRRT.
- Authoritative V8 observer/camera/MRI evidence is bound by the product triplet
  and hashes at the top of this document. None of those scoped artifact and
  plumbing results promotes global MRI physics, finite-aperture optics, or a
  measured detector.

## Exact promotion cases to implement next

1. **Production Kerr ray corpus (`GEO-1/GEO-2`).** The corrected surface root
   passes the authoritative V8 finite-checkpoint corpus. The post-V8 candidate
   also removes `q_t` division at launch and passes a one-event ergoregion sign
   grid, but no external code has yet followed those rays. Next replace the
   conservative three-state radial-rate ambiguity test with a radial-potential
   or interval enclosure and certify earliest-event ordering. Add forced
   excision-crossing refinement and per-step invariant histories for every
   terminal class. Separately stabilize the far-field binary32 inverse-metric
   derivatives or use a documented asymptotic/horizon-regular chart before
   claiming infinity-screen equality. Then evaluate identical positive-,
   zero-, and negative-`q_t` rays in SIM5, Gyoto, and grtrans, adding
   Schwarzschild `a=0`, signed spin, near-critical/higher-order rays, shadow
   masks, and exact-pole cameras. The launch probe and scoped five-ray pass are
   not image-plane or scientific promotion.
2. **Page-Thorne local and observed disk (`NT-0/NT-1`).** Compare the local
   dimensionless flux simultaneously with the analytic formula, SIM5, and
   grtrans. Then compare a no-return observer spectrum with KERRBB and grtrans
   using identical `M`, `Mdot`, distance, inclination, `f_col`, limb law,
   torque and energy bins.
3. **Returning transfer (`RR-1/RR-2`).** Replace the embedded table-only audit
   with a pinned machine-readable Cunningham table artifact and converged
   cellwise intervals. Add a common-observer energy ledger before comparing a
   returning-on/off spectrum to KERRBB.
4. **Shared GRRT (`RT-1/RT-2`).** The full grtrans binary now builds and its
   surface `THINDISK` smoke runs. RT-COV-1b now also supplies a strictly gated
   production scalar lane, pinned IPOLE/Symphony thermal coefficient, dense-
   state probe, and synthetic-image convergence gate. These remain
   prerequisites, not external image equality. Pristine IPOLE and Blacklight
   have now executed one common evolved nonzero-spin snapshot, while the
   project attempt failed closed and the identity contract prohibited numeric
   scoring. Next eliminate the frozen coefficient/electron/camera/output
   mismatches, complete the project physical terminal ledger, and export raw
   Stokes-I, optical depth, source-location, terminal, solid-angle, and Jy
   diagnostics under one common contract before any RGB or camera
   interpretation.
5. **Observer worldline (`OBS-0/OBS-1`).** The scoped production schedule
   freezes four-velocity, proper time, screen tetrad and transport law and has
   passed two independent transported-worldline families (Gyoto and Motion4D)
   for circular parallel/Fermi--Walker corpora. The analytic Page--Thorne
   thin-surface path now also passes signed slow-light emission-time and
   first-disk-event comparison against Gyoto for a frozen Schwarzschild and
   signed-Kerr raster. Next add horizon-regular production freefall and the
   same event-time contract for volume/GRMHD/ray-bundle paths, then compare
   radiance and spectra rather than event coordinates alone before broad
   promotion.
6. **Downstream camera (`CAM-0/CAM-1`).** With GR radiance frozen, validate
   flat-space lens and spectral irradiance against pbrt-v4. Treat sensor
   electronics statistically using a pinned EMVA/ISO procedure and measured
   raw frame corpus. Camera tests must not feed back into source emissivity or
   spacetime transport.

## Primary sources

- M. Bursa, [SIM5 repository and documentation](https://github.com/mbursa/sim5).
- C. T. Cunningham, [Returning Radiation in Accretion Disks Around Black
  Holes](https://adsabs.harvard.edu/pdf/1976ApJ...208..534C), ApJ 208, 534
  (1976).
- D. N. Page and K. S. Thorne, [Disk-Accretion onto a Black Hole: Time-Averaged
  Structure of Accretion Disk](https://ui.adsabs.harvard.edu/abs/1974ApJ...191..499P/abstract),
  ApJ 191, 499 (1974).
- L.-X. Li et al., [KERRBB model paper](https://arxiv.org/abs/astro-ph/0411583)
  and the [official HEASARC model page](https://heasarc.gsfc.nasa.gov/docs/software/xspec/models/kerrbb.html).
- J. Dexter, [grtrans paper](https://arxiv.org/abs/1602.03184) and
  [repository](https://github.com/jadexter/grtrans).
- M. Moscibrodzka and C. F. Gammie, [ipole paper](https://arxiv.org/abs/1712.03057)
  and [repository](https://github.com/AFD-Illinois/ipole).
- C. J. White, [Blacklight paper](https://arxiv.org/abs/2203.15963) and
  [repository](https://github.com/c-white/blacklight).
- B. S. Prather et al., [Comparison of Polarized Radiative Transfer Codes used
  by the EHT Collaboration](https://arxiv.org/abs/2303.12004).
- Observatoire de Paris, [Gyoto repository](https://github.com/gyoto/Gyoto).
- T. Müller et al., [Motion4D repository](https://github.com/tauzero7/Motion4D).
- M. Pharr, W. Jakob, and G. Humphreys, [pbrt-v4](https://github.com/mmp/pbrt-v4)
  and [Physically Based Rendering](https://pbrt.org/).
- European Machine Vision Association, [EMVA 1288 / ISO 24942](https://www.emva.org/standards-technology/emva-1288/).
