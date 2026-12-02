# Phase 0 To Phase 6 Execution State

Date: 2026-07-28

## Decision

Run Phase 0-6 cleanup and validation before promoting the GUI.

The GUI can exist as a thin prototype, but it must not become the main interface
until the renderer has contract-aware phase boundaries. Otherwise the GUI would
only move a confusing CLI into a confusing window.

## Current Default-Off KS Event Integration (2026-07-28)

The opt-in `cartesian-ks-candidate` primary-ray path is now source-wired to a
shared horizon/escape event certificate.  The legacy integrator remains the
normal default, the candidate remains source-free and terminal-map-only, and
`ksPrimaryCandidateScientificPromotionAllowed` remains false.

For every accepted Cartesian-KS DP5 parent step, the candidate now:

1. tries an outward-binary32 Bernstein sign proof that the complete
   represented cubic-Hermite position segment is free of both horizon and
   outer-escape roots;
2. sends every unresolved segment to a constant-storage, global
   strict-monotonicity certificate that follows at most one dyadic child,
   targets depth 42, and may refine through maximum depth 48;
3. commits a selected terminal only through a fresh K-aware fractional DP5
   evaluation from the untouched parent, with embedded-error, homogeneous
   Hamiltonian, \(p_T\), \(p_\phi\), Killing-tensor, orientation, and
   event-radius gates;
4. retries the unchanged parent at half step on ambiguity and fails closed at
   the minimum step.

This is not a continuum-geodesic event proof.  Both certificate branches
reason about the represented binary32 cubic-Hermite position surrogate, and
no independently established dense-output remainder currently encloses the
continuum trajectory.  The direct DP5 commit runs only after a surrogate
event is found and does not independently certify a surrogate no-event
decision.  Disk, finite-thickness, and volume-source events are outside this
production subset.

Current evidence must remain split:

- the exact-rational 18-fixture thin-event oracle passes 12/12 checks at
  `/private/tmp/bh_ks_event_exact_integrated_20260728/validation.json`,
  SHA-256
  `a6c10986a4dd647207429b99c5777cf5543840c57c806d9e1b8d4522993a58cd`;
- the refreshed 62-fixture binary64 Cartesian-KS reference remains
  `PASS-SCOPED / FAIL-PROMOTION` at
  `/private/tmp/bh_ks_cartesian_reference_after_cert_20260728/kerr_ks_cartesian_reference.json`,
  SHA-256
  `a41debd07dde9adf76af88b1050ef41b68707067fe7ed2b89fefee039623d626`;
- source-current safe-precise Metal compilation passes with the event probe
  enabled and disabled, but this is not an Apple-GPU execution result;
- the current host's Metal runtime still fails pipeline initialization through
  `MTLCompilerService` error 141.  Therefore the new production-radial probe,
  a live renderer trace, and per-ray fast/fallback/retry reachability remain
  unexecuted for the current source;
- the V2 Blacklight primary-candidate report (SHA-256
  `58cee9fe59fa1b62911354808bab88a401a5784b58359527bc3a4bcf28d5a7ac`)
  and V2 Apple-GPU trajectory report (SHA-256
  `43acf93afd6b911217e0890c7404cb78af41ae21bff1847b61a745a4765d0280`)
  are `PASS-SCOPED / FAIL-PROMOTION` predecessor evidence.  They predate this
  event-certificate integration and cannot be cited as a pass of the new call
  chain.

No current renderer sidecar records certificate branch counts or the parent
and committed event states.  Source integration therefore advances the
default-off candidate, but current-source actual-device reachability,
continuum certification, disk-event support, and scientific promotion remain
open.

## Latest Complete Frozen V11f Evidence (2026-07-27)

This remains the latest complete exact-product evidence anchor for the tests
named here and supersedes the V10 block below only for those rerun scopes.  It
predates the 2026-07-28 KS event-certificate integration and is therefore not
source-current evidence for that new call chain.

- Safe-precise Release executable, metallib, pair-manifest, and 71-file
  source-aggregate SHA-256 values are
  `2c6b9f763b24892e0d9cf006cb1947bc7e50fedc23a7fd8d11ca7152eb0fa2da`,
  `9c1755c6cef21fa7f1711404daad951a94ebd6288a30c05a03331728792cd86b`,
  `19f6bf372e2408d5e4825d578563d701191ca83338b9ed24fb89b2f5e8fc4db1`,
  and
  `967546cf5d839fb6c8d6ecb97fe869920576bfecff5ce1ecec0f82227167250e`.
  The frozen triplet is under
  `/private/tmp/blackhole_frozen_products_final_v11f_20260727/`.
- The repaired RT-COV-1b production ladder has 256/256 physical terminals at
  `h/M=0.04/0.02/0.01/0.005`, with exact hit/terminal topology across the
  ladder. Fine-to-finest intensity NRMSE, flux-relative difference, and
  maximum relative pixel difference are
  `1.4615257e-3`, `6.9275969e-5`, and `9.651294e-4`. Report SHA-256 is
  `050bc81c07fc97a3fe85dcad280abba297fcbe7c33dcbce5fd4f6d433767241f`.
  This is bounded stability, not a strict observed-order claim.
- The former reason-7 near-horizon failure now passes exact packed-spin
  selector replay and a pinned SIM5 momentum/constants comparison. Report
  SHA-256 values are
  `0d54efaf7c3456f7e6c08868a0e536f55a01d250614174f26ea6b9ed417caf2d`
  and
  `a44d9a98d2d7a8ef5b3e9681f88b778fb031fcb4d57088cc0655070e8a20611a`.
- Pinned grtrans/geokerr was freshly rerun on the five finite-checkpoint
  first-equatorial rays. Maximum finest event-radius and future-4-momentum
  relative errors are `2.621799e-6` and `6.321313e-6`; the exact validation
  function-table delta is three hook-on kernels and zero hook-off kernels.
  Metrics SHA-256 is
  `7ca78a540145acf7a1921a96c18778b41efa86749f0e86bdcb99d7fd7c953392`.
- The pinned IPOLE/Symphony hot-domain coefficient and actual Metal helper
  pass their scoped gate. The external grid has 162 rows and Metal has 223;
  maximum direct `j_nu` relative error over 31 common fit-evaluated rows is
  `2.553596e-6`. Report SHA-256 is
  `92a593ee37f76bcea6c9164d4f52b9eb7d4d29368103c450473a1b9b84a7e4fb`.
- The pristine Blacklight camera checkpoint now supplies the external event,
  observer, image axes, normalization factors, and all 256 pixel covectors to
  a separate Cartesian-KS Metal launch comparison. Maximum scaled
  covector/vector errors are `1.508107e-7/1.448174e-7`, and five convention
  mutations fail. Report SHA-256 is
  `486a78927df24b7391dca9e5ef80f581ee798d3e6e9d094391d84232b5b9f8ff`.

Whole-program admission remains `BLOCKED`. The default production camera and
primary/worldline integrators have not been cut over to native KS. The
evolved-snapshot project/reference native-grid, coefficient, boundary,
terminal/source-map, optical-depth, solid-angle, and Jy contracts are still
not identical, so image and flux scoring remains prohibited.

## Historical Source-Current V10 Evidence (2026-07-27)

This was the exact-product evidence anchor before V11f. It is retained for
tests not rerun on V11f and as failure-and-repair history; it must not be cited
as the current product for V11f-rerun scopes.

- The safe-precise Release product is frozen at
  `/private/tmp/blackhole_frozen_products_final_v10_20260727/457509eeef6197bb-f968af270c9eb95b-d5ef24ac3ae41d0a-d3b6437785b2238e`.
  Executable, metallib, pair-manifest, and 71-file source-aggregate SHA-256
  values are
  `457509eeef6197bb3ebf8080973ab871eb762e32d6794db89e4a0f466fd5314e`,
  `f968af270c9eb95bb89ca1de164e598e50fa8f93953191f67ad232dcab71c3ec`,
  `d5ef24ac3ae41d0a2a27a7113b332af9db52c19f1a85655df2773c4cefdd85b0`,
  and
  `d3b6437785b2238ea2b267c86ba27e26a5e0e7e296714aa676a70d950fab3c3e`.
  The matching PreviewRelease product uses the same source aggregate and
  records executable/metallib/pair-manifest SHA-256 values
  `3f1518b95a4a9ef6b4b3053d028a299493b5b0a0b7b8c95b3c50cfefb42fe83a`,
  `ff87730fb1dc80e9229937a6933685bb3f21d87cc4f41cd0de4e1c8f86ad8bb4`,
  and
  `b4216ee740aacd734ae6442135db3562757a0fbed54083611ff5eddd9c5ddfcb`.
  Product-pair freshness passes for both configurations at
  `/private/tmp/bh_renderer_product_pair_freshness/renderer_product_pair_freshness.json`,
  SHA-256
  `1a2c8a1c2b971dd4948ca0706e9d87a03d92b33539504cb39d781664e096ffdd`.
- The full Schwarzschild/static-observer finite-annulus NT comparison executes
  the frozen Release product, pinned Gyoto
  `cedb8e5e77f2ae7e39cdec131e49ce9a71897f99`, and pinned SIM5
  `0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3`. At 192x128 it has zero
  hit-mask or terminal mismatches over 15,966 common hits; maximum hit-radius,
  `g`, and emission-angle errors are `1.3509e-3 M`, `1.24895e-5` relative,
  and `1.2514e-5`. Integrated energy and photon spectra differ by
  `6.2121e-5` and `4.7784e-5`, with no fitted normalization. Both external
  and production integrator/pixel ladders and the 384x256 production
  terminal-validity guard pass. Evidence:
  `/private/tmp/bh_nt_finite_observer_gyoto_sim5_final_v10_20260727/nt_finite_observer_gyoto_sim5_benchmark.json`,
  SHA-256
  `3b730738e4cf1291e8e1d89aba6658d2a9586c0325d33ac325b370d5b2552574`.
  Status remains `PASS-SCOPED-FAIL-PROMOTION`: both compared spectra are
  reconstructed from collision primitives with one independently checked
  binary64 radiometry implementation, not from an independent execution of
  the renderer spectral shader; signed Kerr, moving observers, returning
  radiation, and volume transfer are outside this corpus.
- The signed Kerr trajectory gate compares actual Apple-Metal production
  launch/adaptive/terminal helpers with pinned SIM5 for positive, finite
  near-zero-positive, and negative `q_t`. All checkpoint and terminal classes
  agree. Maximum checkpoint radius and wrapped-phi differences are
  `5.4317e-5 M` and `1.8061e-5 rad`; maximum common-terminal affine
  difference is `1.2148e-4`. Evidence:
  `/private/tmp/bh_signed_kerr_trajectory_sim5_final_v10_20260727/signed_kerr_trajectory_sim5_metrics.json`,
  SHA-256
  `67404f5a6d609c13f080d6f92cf8474aeaba500db0fd2d6609d3e20c658dc9d6`.
  It is a bounded-stability result, not a strict convergence-order
  demonstration: every three-level delta group lies below the predeclared
  numerical floor. Exact `q_t=0` and the mathematical horizon remain outside
  SIM5's finite relative-error/Boyer--Lindquist domain.
- The horizon-regular Cartesian Kerr--Schild external comparator compiles and
  executes pristine pinned Blacklight
  `a7c721529d45a767ae51b9b965ebb93483fd1995`. Across 62 canonical nodes,
  119 trajectory checkpoints, and seven horizon events, maximum RHS,
  trajectory-state, and horizon-radius disagreements are `4.0461e-16`,
  `2.3868e-16`, and `1.4411e-13 M`. Evidence:
  `/private/tmp/bh_kerr_ks_blacklight_final_v10_20260727/kerr_ks_blacklight_report.json`,
  SHA-256
  `6a7e8d171028b54d7ae74696fc553034e132fdf3aa6f967527dc4334326e57e1`.
  This proves the independently executed metric/RHS/trajectory foundation,
  not production camera or transfer cutover.
- The public Illinois/KHARMA `a=+0.5` evolved-SANE snapshot is rerun through
  byte-attested pristine pinned IPOLE and Blacklight under the strengthened
  external comparator contract. Both programs repeat their numeric payloads
  exactly and the declared image orientation has Pearson correlation
  `0.995721`, but IPOLE-reference intensity/tau NMSE values are
  `0.091398/0.083445` and the integrated flux differs by `27.639%`.
  Coefficient, electron-density, and solver/input identities are not fitted
  away, so status correctly remains `FAIL-PROMOTION`. Evidence:
  `/private/tmp/bh_external_grrt_common_snapshot_final_v10d_20260727/external_grrt_common_snapshot_report.json`,
  report/final-manifest SHA-256
  `9aa7b062175f488b8a0d3ec2aad760098b8742188366dc32b1f738a6a6b179e1` /
  `8a37e0512997d77d49d789906440ce582c99dcb4867d597494d5a0b79a8949e6`.
  The project comparator now enforces the policy's complete sorted 37-key
  identity and 17-key mutation sets, including native-query/output-phi
  conventions and pristine Blacklight checkpoint ABI/framing/source-ledger
  evidence. The v10 product remains stable and current, all 17 mutation
  controls pass for both references, and identity failures prevent
  image/flux/tau scoring before project output. Its requested diagnostic runs
  repeat the same fail-closed result: 253/256 physical terminals and three
  reason-7 dense-canonical failures near `r=1.867M`, with no output artifact.
  Evidence:
  `/private/tmp/bh_project_external_grrt_contract_final_v10c_20260727/project_external_grrt_promotion_report.json`,
  report/final-manifest SHA-256
  `1268f372c01f4723b5fccdb1d41cb3ea0586bc4b5a943225e9a8cb309407ce40` /
  `2b2ddff3685903903453dc7e16d4ecd4e051ca97512285a9501a683138f39280`.
  This replaces older unaudited project/external identity reports; it does not
  convert fail-closed execution into radiative agreement.
- MRI profile 7 is rerun against this v10 Release product. HDF5 auto-prepare,
  immutable cache reuse, and warm-serve admission pass at
  `/private/tmp/bh_mri_source_autoprepare/validation.json`, SHA-256
  `052644ac6aa60f7fad5aa52767b01273182e98150231a7cb800324719a9e8fe4`.
  GUI-equivalent 144x80 Play completes 12 frames with `p50=0.011003 s`
  (`90.88 fps`) at
  `/private/tmp/bh_mri_playback_runtime_final_v10_20260727/mri_playback_runtime_metrics.json`,
  SHA-256
  `aa5cc2172b45e8fac8b79d4bc833d6c22f388e75477a448501cc620aa4f3b43e`.
  The 384-wide face-on renderer artifact guard reports global `m=1..4`
  power `0.008979` and maximum annular `m=1..4` power `0.031458`, passing
  without injecting a grand-design arm:
  `/private/tmp/bh_mri_render_morphology_final_v10_20260727/mri_render_morphology_metrics.json`,
  SHA-256
  `33c388ebe63236369d959cb06f951884fcfefef503e64d63125a75c78a66da57`.
  Certified one-point `T_eff` playback produces three distinct raw-radiance
  frames while the missing-certification control fails before output:
  `/private/tmp/bh_mri_radiative_teff_final_v10_20260727/validation.json`,
  SHA-256
  `c48b47b2da6a0b692407b0b457bda903d524e7dc6bc8f07a8cb4a530caf9eccd`.
  Cached composition is byte-identical to forced retrace in raw radiance and
  CollisionInfo64, with `0.009380 s` versus `0.394025 s` (`42.01x`):
  `/private/tmp/bh_mri_transport_cache_final_v10_20260727/mri_transport_cache_validation.json`,
  SHA-256
  `fe18ae0670bba5f40c8086af0ac1badb8fda28bfa4b6be4995267a3eaa5d795c`.
  These are HDF5/runtime/artifact/radiative-bridge checks, not evidence that
  the bundled axisymmetric bootstrap is a global MRI simulation.
- Whole-program scientific admission remains `BLOCKED`. Production primary
  rays and worldlines have not been cut over to the horizon-regular KS path;
  the strict public Illinois/KHARMA RT-COV run still has 11 fail-closed
  near-horizon rays; the production spectral shader lacks a same-observable
  external comparison; returning radiation lacks a publication-grade proper
  transfer/energy ledger; and measured finite-aperture lens/sensor calibration
  plus a signed content-addressed evidence workflow remain open.

## Current Frozen Slow-Light Candidate (2026-07-26)

**Admission note (2026-07-26):** the product recorded below predates the
subsequent slow-light artifact-integrity hardening.  It remains historical
evidence for the numerical observations listed here, but it is no longer the
current-source admission product.  A fresh Release product and fresh
source-bound rerun must supersede this note before these checks are cited as
current branch evidence.

This block was the evidence identity for the observer-time and MRI regressions
listed here before the hardening change. It supersedes still older candidate
identities for those historical claims only. It does not import the V8 grtrans
ray-equality result, and it does not convert any scoped pass into
whole-renderer scientific promotion.

- The exact Release `safe-precise` product is frozen at
  `/private/tmp/bh_frozen_renderer_slowlight/c70b35d24f727d6b-2de64be8d56c6754-522957145892797c-760eb04a4ce6c93b`.
  Its executable, metallib, pair-manifest, and 67-file source-ledger aggregate
  SHA-256 values are
  `c70b35d24f727d6b611a96850a29951c0f0bcc3a362f94feab9ebdb435dc4b72`,
  `2de64be8d56c6754de2d6053786f35fc53f792ba1f23451433f9762714d67106`,
  `522957145892797cf7b7ed0be7b06839221d3f95f4ad4a775f31e3cdcfffb169`,
  and
  `760eb04a4ce6c93b28c55a1ea8ede79d190124bd20d9cfcfa6aac5a340499f6a`.
  The immutable freeze-manifest SHA-256 is
  `dfc867656dc3cdc80eb05f11c114d279cef1a1536260d8be8d7aca28e35c9e7a`.
  Product-pair freshness passes at
  `/private/tmp/bh_renderer_product_pair_freshness/renderer_product_pair_freshness.json`,
  SHA-256
  `b080175f2ae3e8c3a32ded49fdc4768ccfd3d8bd58de62f98265085b98e6b114`.
- `OBS-SLOWLIGHT-TIME-1` adds a mutually exclusive opt-in `slow-light`
  source-time mode for the analytic Page--Thorne thin surface. The signed
  production relation is
  `Delta t_ray/M=CollisionInfo.ct/(0.5*rs)` and
  `t_emit/M=t_obs/M+Delta t_ray/M`; taking an absolute value is forbidden.
  The separate 48-byte diagnostic record is terminal-gated and bounded to
  256 MiB. The internal gate passes 22/22 at
  `/private/tmp/bh_observer_slow_light_time_goal_current/observer_slow_light_time_validation.json`,
  SHA-256
  `c1fb1265c809e812331655b0aac7952e83fe433cbaff08788870823acea86621`.
  Fast, stationary slow, and slow-with-readback radiance are byte-identical.
  All 24 fixture disk hits have negative delay, maximum timing closure is
  `1.6913e-6 M`, and the validation-only spatially uniform source clock is
  reproduced to `4.285e-8`.
- The pinned Gyoto slow-light comparison independently follows every
  fine-production disk hit in a frozen 24x16 Schwarzschild, Kerr `+0.7`, and
  Kerr `-0.7` corpus. It recovers 929/929 hits at all three Gyoto refinement
  levels. Production `h/h2` has zero terminal-status mismatches; the largest
  production/Gyoto errors are `5.260e-4 M` in signed light time,
  `5.279e-4 M` in emission time, `3.637e-4 M` in hit radius,
  `4.371e-8 rad` in theta, and `2.106e-5 rad` in wrapped phi. Maximum
  Gyoto `E,L` relative drift is `7.066e-14`. Evidence:
  `/private/tmp/bh_observer_slow_light_gyoto_goal_current/attempt5/observer_slow_light_gyoto_benchmark.json`,
  SHA-256
  `3532ee29161ea5c97ed8048b76089d35888d010d49112ba0187ae5cac604c216`.
  This is `PASS-SCOPED`: it validates signed emission time and the first
  admitted razor-thin disk event, not hit-mask completeness, radiance,
  spectra, returning radiation, volume/GRMHD timing, or arbitrary
  time-dependent sources.
- The same product re-passes transported observer schedules against Motion4D
  at
  `/private/tmp/bh_motion4d_slowlight_current/observer_worldline_motion4d_benchmark.json`,
  SHA-256
  `babf06c6cc50d6f5a13924ff9dc8b99939c8e56c8d463231ce445164c8ae3299`,
  and Gyoto at
  `/private/tmp/bh_observer_worldline_gyoto_slowlight_current/observer_worldline_gyoto_benchmark.json`,
  SHA-256
  `81af4e1dbd3aa398f61c961d305f6184812ef421de919497f5b0325babd166e4`.
  Across the five Motion4D production cases, maximum event, four-velocity, and
  transported-attitude component errors are
  `4.3711e-8`, `2.1144e-8`, and `3.1075e-8`. The combined apparent-rotation
  matrix gate passes all 12 checks at
  `/private/tmp/bh_observer_apparent_rotation_slowlight_current/observer_apparent_rotation_validation.json`,
  SHA-256
  `a7a65ceb96fa6508da253ebb207291489ad4ef6584ade9773e0e0206b3081d1f`.
  Horizon-regular moving observers and arbitrary accelerated worldlines remain
  outside this corpus.
- The fresh pbrt-v4 comparison is `PASS-SCOPED / FAIL-PROMOTION` at
  `/private/tmp/bh_pbrt_camera_slowlight_current/camera_pbrt_benchmark.json`,
  SHA-256
  `2c8e1c74b308253fc992ce786d337019ad06c43ed8e9ca03e9b4191dd9361937`.
  Maximum production/pbrt local-direction, differential-direction, projected
  base-ray, and differential-footprint errors are
  `1.4391e-7`, `1.8499e-7`, `2.7566e-5 px`, and `2.5328e-5 px`.
  Production finite-aperture geodesics, pbrt `RealisticCamera`, absolute
  spectral irradiance, and a measured sensor remain open. The exact-product
  scientific/camera-raw effect-rejection gate passes 29/29 with neutral RMSE
  zero and all 24 adversarial non-neutral cases failing closed:
  `/private/tmp/bh_scientific_camera_rejection_slowlight_current/scientific_camera_effect_rejection_metrics.json`,
  SHA-256
  `1592cc398fe443de57ebda29ed65e63c48b209cc736a7fff6d953845b529ebdd`.
- MRI profile 7 remains an HDF5-backed, axisymmetric transport/source-plumbing
  path, not a global MRI solution. On the exact product, cached source refresh
  and a forced full retrace have byte-identical raw radiance, source and
  non-source collision lanes, and terminal maps. The cache takes
  `0.007738 s` versus `0.398958 s` for retrace (`51.56x`):
  `/private/tmp/bh_mri_transport_cache_slowlight_release/mri_transport_cache_validation.json`,
  SHA-256
  `3168f3eb979a7058d4d6fe0a7416c34dc465e21f2c5064449056fcbbec04ad15`.
  GUI-equivalent 144x80 Release playback measures `p50=0.006767 s`, or
  `147.78 fps`, while retaining one axisymmetric image morphology:
  `/private/tmp/bh_mri_playback_runtime_slowlight_release/mri_playback_runtime_metrics.json`,
  SHA-256
  `6422a61392c140d2b52efd49dad99e18793cf1ea6ed8d8d285664e028dafdfa3`.
  The fresh face-on artifact guard measures total `m=1..4` global power
  `0.0048834` with no renderer-created spiral:
  `/private/tmp/bh_mri_render_morphology_slowlight_release/mri_render_morphology_metrics.json`,
  SHA-256
  `f309fbdbb15c1006c37f9529a2c382e033495023a738518b0b08dba57cadd19a`.
  These results solve the render/playback plumbing and artificial-swirl
  regression. They do not supply physical global MRI phase, converged
  turbulence, or calibrated GRMHD radiative transfer.
- Full renderer promotion is still false. The current pristine IPOLE/Blacklight
  common-snapshot comparison is a useful failure measurement, not a pass:
  Stokes-I correlation is `0.99572`, but I NMSE is `0.09140`, optical-depth
  NMSE is `0.08345`, and integrated-flux relative difference is `0.27639`.
  The prerequisite `GRRT-P0-01` identity gate now separately executes pristine
  Blacklight commit `a7c721529d45a767ae51b9b965ebb93483fd1995`,
  resolves its mutable image name once to the pinned content-addressed image
  ID, rebuilds the source byte-identically, and strictly parses the native
  geodesic and sampling checkpoints. The preferred report is
  `/private/tmp/bh_blacklight_checkpoint_identity_p1_tag_to_digest_20260726a/blacklight_checkpoint_identity_report.json`,
  SHA-256
  `dc6ca9dbc0be6b1fd02302269680d1ff8797bab3ab02dc18ad892c09708eb166`;
  its 28-entry final manifest has SHA-256
  `9270efc025e4ddb4b4bfa56d1d15ae9f9412daded6374b9b22e4fc25ea731178`.
  Seven framing/provenance mutations fail closed. An independent rerun also
  passes, report SHA-256
  `ad41d2978ca69972dca6c1f048365eeec5b1f1bf095b8e01fe6031b3a1d57ec3`.
  This proves only pristine external checkpoint identity; cross-code numerical
  scoring, project equality, and scientific promotion remain false.
  The next geodesic ticket is `KS-GEO-4A`: an opt-in, default-off Cartesian
  Kerr--Schild thin-surface tracer with certified earliest-event ordering,
  per-step invariants, and fail-closed interval ambiguity. Default BL FC0 must
  remain byte-frozen until that candidate passes internal and external
  corpora.

## Authoritative V8 Baseline (2026-07-21)

This block supersedes older temporary product identifiers later in this file.
Those entries remain useful historical evidence, but they must not be described
as the current frozen product.

- A launchable renderer is an adjacent triplet: `Blackhole`,
  `default.metallib`, and `renderer_product_pair_v1.json`. The manifest binds
  exact executable/metallib SHA-256 values, math mode, packed ABI protocol, and
  an exact 67-file source ledger with aggregate
  `8313e3e1a55d09cfb21d04a118dade46771ed0aae0476441a5aa08fb4df4741e`.
  The freshness fixture passes 59/59 checks (report SHA-256
  `8836d8457471c106be0a6d4d2ba27d7b27d0fadff20e7685a51598eba7267829`),
  and the independently compiled actual-triplet cross-cases pass 6/6 (report
  SHA-256
  `78a1f875a3fd37b3b4ea36ba9ee4ed7863e99cf41c4fbc32732793afde1121c9`).
- Authoritative Release `safe-precise`: executable
  `cba9380847e6390216c538e390717eec25a030554a991d09a648f1ee65582a92`,
  metallib
  `f4958274af400923b829bc828c26f6828f5ba4cebf8ef8e352905694c5c4e50b`,
  pair manifest
  `6931039150a26aa1bc5acf46935c060dd3cd47b90602fdaa314dfb68cf5bbf13`.
  Authoritative PreviewRelease `fast-preview-non-scientific`: executable
  `cd5a481cbef53513c74f2ca468ec7d648a8af29999742ec4258a30ab5c4b37f1`,
  metallib
  `8244e8178f4f2ca4b55e7cffa0af890ac82bc55cf0d8487a4da6349fee66bd9c`,
  pair manifest
  `814cfcea4f1afe3a0051d0037be76376b29eb5314e2e7d69c1a5b72054941145`.
  The target's post-link Xcode CodeSign task is disabled; the Mach-O may still
  carry the linker's ad-hoc signature, and the manifest binds those final linker
  bytes.
- Pinned grtrans/geokerr is freshly executed and compared to the exact Release
  triplet. All 31 hard gates pass; on the four predeclared rays outside the
  separatrix audit band, finest maxima are `2.621799e-6` relative in r,
  `1.029172e-6` in theta, `4.450310e-6` in wrapped phi, and `6.321313e-6`
  relative in future k. Ordinary Kerr and Schwarzschild collisions, PNGs,
  PackedParams, and physics/interpreter metadata are hook-off/on exact, while
  each different metallib and pair-manifest provenance is independently bound.
  Evidence:
  `/private/tmp/bh_grtrans_ray_equality_v8_authoritative_v3/production_grtrans_ray_equality_metrics.json`,
  SHA-256
  `f0fc4f21c19b6ff02961aacbc764176c172955480dfc6c0380f2b3b2380d133b`.
  This is `PASS-SCOPED`, not whole GEO-2 promotion: it is five rays at
  `a=0.9`, `mu=0.5`, from a finite common checkpoint to first equatorial
  crossing only.
- Motion4D supplies transported-worldline family 2/2 for the declared
  circular/accelerated-circular corpus, with maximum production
  position/velocity/acceleration/attitude errors
  `4.3711e-8/2.1144e-8/1.3764e-10/3.1075e-8`. Evidence SHA-256 is
  `8bae2dd639b9e6c07a8ba4d20a06e999c3119901acedfbafbf197a679bc6834b`.
  Broad OBS-1 remains false.
- The pbrt-v4 camera comparison is `PASS-SCOPED / FAIL-PROMOTION` on the same
  Release triplet. It verifies production pinhole launch and pbrt-only
  thin-lens references, not a production finite aperture or measured sensor.
  Evidence SHA-256 is
  `7e18603048a8881eea69e2f115809de00cea86f19726687cdac72c0d99ffd00a`.
- Exact-product regressions pass for GRMHD physical unit delivery (16/16,
  SHA-256
  `7f4a90aa51c8e0168970ea6e1f5ab921d2f7ee15821c213b4317093e0a9b4ccd`),
  clean thin-surface spectral HDF5 to ideal sensor for Schwarzschild and signed
  Kerr (SHA-256
  `4cfa39dee426a1f10b797dd5848662f380377f5e66c1806f366c7208cb48f66d`),
  production observer worldline (22/22, `PASS-SCOPED`, SHA-256
  `ff3a393c4a4403d1f0604ec9f60bf69265011907cfc64a4b6975c20c189c2488`),
  and the 48x27 Release-safe terminal/convergence corpus (SHA-256
  `8740c40f3711e28640c588d7ac316cf07936c42cb198896108ca37e070662326`).
  The terminal validator now also understands HQ's 2x SSAA diagnostic buffer;
  its 20x12-output/40x24-trace contract smoke passes with SHA-256
  `0ab423b41e665851280011a69d760a221ec4d3a4e3e34e4d236581ddfc7ef7ce`.
- MRI profile 7 contributes no procedural bridge/probe/cloud noise, PCD,
  precision texture, or additive hot skin. Bootstrap visible channels are
  axisymmetric and the 512-square morphology artifact guard passes (report
  SHA-256
  `70aa95461a44be038f725e1f66f14f30c04c438a70f8d2eb74a03a6c9cc6f060`).
  At 144x80, Release safe-precise measures 8.6509 fps; PreviewRelease measures
  26.2376 fps but is explicitly non-scientific. A certified radiative-T_eff
  HDF5 fixture proves monotonic response only; none of these proves physical
  global MRI morphology.
- Two genuinely consecutive evolved Illinois/KHARMA SANE `a=0` HDF5 dumps,
  5010 and 5011, are now separately rendered through the exact V8 Release
  triplet. Their input SHA-256 values are
  `196994c6b17e41fb573dc180a7d79aaf6dcb623d79cde5da9b73c1a2f218197c`
  and
  `579475416d23b06c187e87c9cfbbe33a81330303fbf3526bb799164e508721b8`;
  the simulation-time separation is `4.9955523673 M`. Both 128x72 HDR frames
  are finite/nonnegative and have complete 9,216/9,216 terminal ledgers with
  zero consistency failures. Their raw relative L2 difference is `0.44924`,
  active-pixel Pearson correlation is `0.82297`, and integrated code-unit RGB
  changes by `+0.7059%`. Evidence:
  `/private/tmp/bh_grmhd_v8_consecutive_render/authoritative_v8_consecutive_grmhd_report.json`,
  SHA-256
  `db8d061a2596e59645a72c98991e0d4ee274593b15049fc023b8b801cca4f618`.
  This proves two-input provenance, loading, deterministic source-dependent
  temporal response, and terminal accounting only. Both inputs remain
  `uncalibrated-code-unit-fallback`; two dumps do not establish stationarity,
  temporal convergence, calibrated emissivity, covariant GRRT, or absolute
  flux.
- The fresh full completion audit executes every declared child command
  successfully and then fails promotion intentionally on exactly four broad
  requirements: production per-ray invariant histories plus external corpus,
  broad moving-observer/slow-light coverage, an absolute spectral photon
  sensor, and absolute disk energetics/covariant GRRT. Evidence:
  `/private/tmp/bh_phase_completion_audit.json`, SHA-256
  `3ab058745f8e917b7c04713ed283de26e1c77f1bac0ca33c0830f68646e0cfe2`.
  A nonzero audit exit therefore represents those explicit scientific gaps,
  not a failed executable child gate.

For the frozen V8 product, full scientific promotion remains blocked. Its
highest-priority gaps include signed/zero-`q_t` production launch and all-sky
Kerr observer support, horizon-regular nonzero-spin coordinates, fail-closed
per-ray null/Carter invariant telemetry including hit rays, finite-aperture
production launch, worldline-to-spectral-sensor integration, and a production
bolometric/global energy ledger. Profiles 5/6, slim/thick surrogates,
returning-radiation LUTs, and GRMHD visible surrogates must remain outside the
strongest science claim. The current-source candidate below advances the
signed/zero-`q_t` constructor and observer-launch subdomain; it does not change
the immutable V8 product identity or retroactively promote V8.

## Current-Source Phase 2, Endpoint, and MRI Candidate (2026-07-21)

This section records evidence from the dirty current-source candidate after
V8. It is deliberately separate from the authoritative V8 product triplet. No
V8 executable, metallib, pair-manifest, or external grtrans result above may be
combined with this candidate as if they were one frozen product.

- The clean Release candidate used below is one internally consistent product
  triplet under
  `/private/tmp/BlackholeDD_endpoint_step_fix_v5/Build/Products/Release`:
  executable `4d54c383...`, metallib `f131e699...`, pair manifest
  `a99bac42...`, and source aggregate `acf3bd72...` over 67 declared renderer
  inputs. The independent freshness harness passes with report SHA-256
  `9ee115c4ef4208f2a36461266d2bd1683df2c56fcc3f98e6766203321a149974`.
  This freezes the internal candidate evidence only; it does not import V8's
  external grtrans result or grant scientific promotion.

- A later, separately frozen current-source candidate closes the executable
  apparent-attitude diagnostic for the declared circular and
  accelerated-circular observer corpus. Its adjacent safe-precise triplet is
  `/private/tmp/BlackholeDD_observer_rotation_dev/Build/Products/Release`:
  executable
  `12ce3bf5b73ff461b3e242905c6a48dfb5691b33c8696d0647628700511f81a5`,
  metallib
  `f131e699f310c63f0cd82f034bfc109e674a6feebe1783020b077459c665035d`,
  pair manifest
  `34f6c548c9e616a1f240a657375b39364af85f383aaa585839d62636c763041e`,
  and 67-file source aggregate
  `01cf2e3219fcc2c9a72a026e5845f605256995d84a494afbc1f34fc35add5d55`.
  `validate_observer_apparent_rotation.py` independently reconstructs every
  event-local Lorentz/attitude matrix and its conditioning estimate, checks
  signed Schwarzschild/Kerr symmetry, Thomas/de-Sitter scalar limits,
  transport step refinement, configured-roll identity, multi-event checkpoint
  selection, exact readback-on/off raw-radiance equality, ABI isolation, and
  bounded serialization. Near-antipodal shortest-swing roll is reported only
  when its chord exceeds 32 times the event-local attitude error; otherwise the
  diagnostic fails closed instead of choosing an arbitrary image-plane roll.
  Readback is limited to 8,192 events and an actual 32 MiB serialized hard
  limit. All 12 aggregate gates pass at
  `/private/tmp/bh_observer_apparent_rotation_v6_hardened/observer_apparent_rotation_validation.json`,
  SHA-256
  `7ad0cd9b5f1b9c7fe14953175afd0d6fd81516a09ba55c4b08476061ab693184`.
  The report requires, and cryptographically binds, both external families:
  Gyoto v9 report SHA-256
  `eac7fde30592415208b01654773d837ca7b3964c9b0f7543a52e22afcced82b7`
  and Motion4D v9 report SHA-256
  `838234e37992ca03c52743dbd39933503800dc3996aeaabc57ce63261f06ca65`.
  The result is `PASS-SCOPED`, not a claim that spacetime itself rotates or a
  broad OBS-1 promotion: the exported angles are reference-gauge diagnostics,
  while horizon-regular freefall, slow light, volume/ray-bundle timing, and a
  gauge-independent frame-dragging observable remain open.

- The production Kerr camera constructor now normalizes the past-directed
  launch vector with the positive observer-frame frequency,
  `q_hat_mu = q_mu / (q.u_obs)`, and retains signed `q_t` and `q_phi` directly.
  It no longer divides the canonical state by `E_infinity=q_t`, so regular
  positive-, zero-neighborhood-, and negative-`q_t` directions can share one
  chart.
- `scripts/validate_kerr_signed_launch_phase2.py` dispatches the actual shared
  production constructor and Kerr RHS through an opt-in Metal probe. Its 2,079
  rows pass the frozen Stage-0 oracle, preserve the Phase-1 25-ray output and
  RHS byte-for-byte, and cover positive affine rescaling plus both signs of
  `q_t`. Maximum binary32 residuals are `1.842351e-6` for scaled nullness,
  `1.728535e-6` for the Carter/radial identity, `1.609325e-6` for observer
  normalization, and `1.788139e-7` for the ZAMO frequency ratio. The closest
  representable cancellation neighborhood has `|q_t|=1.749959e-8`; exact
  arithmetic zero need not exist after the packed tetrad products are rounded
  to binary32. Deliberate `abs(q_t)` and `q_t=1` mutations are detected with
  violations `1.96258` and `2.20208`. Evidence:
  `/private/tmp/bh_v5_kerr_signed_launch_phase2_clean_20260721/report.json`, SHA-256
  `0843316c5735673a7725590116b029a95fb8baa47f9f83db6433de213cb777b2`.
  The report binds the current `gr_math.metal` and `volume_rt.metal` hashes
  `51e9a771...` and `6134775f...`, respectively.
  This is `PASS-PHASE2-GPU-PROBE`, not an external trajectory or image
  comparison; the report keeps `externalPromotion=false`.
- `scripts/benchmark_signed_kerr_trajectory_sim5.py` now extends that launch
  gate to a narrow external propagation corpus. It binds the V5 executable,
  adjacent default metallib, pair manifest, and 67-file source aggregate both
  before and after the run, then builds a separate safe-precise opt-in probe
  from the same current Metal translation unit. The opt-in kernel, not V5's
  default metallib, executes the production launch, DP5(4), invariant-history,
  and vacuum terminal helpers. Pinned SIM5 commit `0234bfb...`, pristine
  worktree, exact `sim5raytrace.c`/`sim5kerr.c`, and default configuration are
  hard pre/post conditions.
  The scored directions have `q_t=+0.504079`, `+0.00309847`, and `-0.220992`.
  Across 45 Metal rows and three ladders, finest checkpoint maxima are
  `Delta r=5.43e-5 M`, `Delta theta=1.77e-6`, and wrapped
  `Delta phi=1.81e-5`; common-terminal `Delta lambda` is `1.21e-4 M`.
  Every coordinate, class, invariant, history-completeness, SIM5 energy/error,
  provenance, product-pair, and four comparator-mutation gate passes. However,
  neither integrator demonstrates strict refinement convergence in any of its
  12 groups: all 12/12 per side are explicitly classified as floor-limited
  bounded stability, not convergence. Evidence:
  `/private/tmp/bh_signed_trajectory_sim5_hardened_v5_20260721c/signed_kerr_trajectory_sim5_metrics.json`,
  SHA-256
  `50aeb691ec35e89694087d8f77f68aa1d2731760bfbd81f700c3296840c35164`.
  Dirty SIM5, configuration, source-hash, and stale-product controls are 4/4
  rejected in report SHA-256
  `6f793926234f80a554648e277ceaeed848a53802299221ff1e59364566c849d3`.
  Exact `q_t=0` remains outside SIM5's relative-energy controller, and the
  production near-excision maximum scaled null is `2.24e-3`; therefore status
  is only `PASS-SCOPED-SIGNED-TRAJECTORY-BOUNDED-STABILITY-GATE` and
  `scientificPromotion=false`.
- `scripts/validate_production_observer_tetrad.py` now includes a 7x5,
  58-degree-FOV ZAMO event at `a=0.9`, `r=1.497343 M`, outside
  `r_+=1.435890 M` and inside the local stationary limit
  `r_sls=1.998190 M`. The production diagnostic preserves the binary64
  oracle's 10 negative- and 25 positive-`q_t` directions, and every observer
  ABI, tetrad, launch, compatibility, and fail-closed gate passes. Evidence:
  `/private/tmp/bh_v5_production_observer_tetrad_20260721/production_observer_tetrad_metrics.json`,
  SHA-256
  `056af3922b7ebd09490e3cc0ddcd4b565bdda3a041ae9a481e5ccff14266fee7`.
  This proves production host/Metal launch support at one finite ergoregion
  event. It does not prove long trajectories, critical curves, slow light, or
  external-code equality for that observer.
- Production Kerr outer-boundary classification now requires an outward state
  and `q_t>0` before declaring escape. An outward boundary state with
  nonfinite or nonpositive `q_t` is an invalid unresolved terminal instead of
  a false infinity escape. A trial step crossing the BL excision surface must
  satisfy the existing no-turn capture certificate; an uncertified crossing
  retries from the uncommitted parent state with half the step, then fails
  closed at the minimum step. Surface, volume, and ray-bundle paths use the
  same policy. These changes close a silent-classification path, but remain
  internal terminal logic until forced-crossing refinement and external
  long-trajectory cases are recorded.
- The old host all-sky positive-`E_infinity` admission guard has been removed
  for the signed canonical geodesic launch. In the earlier V5 evidence, the
  legacy volumetric GRMHD route remained intentionally narrower: inside the
  Kerr stationary limit it failed closed because its lapse-plus-SR
  photon-fluid transfer was not a covariant signed-`q_t` law. Observer-ray
  diagnostics remained available, and the restriction was not a geodesic
  limitation. That policy still applies whenever current function constant 6
  is off; the later RT-COV-1b candidate may pass the stationary limit only
  after all of its stricter source/unit/vector/observer gates select the
  covariant lane. The historical candidate's 19/19 production-units/policy
  gate passes against its Release product, including zero output artifacts for
  the rejected legacy case and a complete finite 8x8 exterior GRMHD ledger.
  Evidence:
  `/private/tmp/bh_v5_grmhd_production_units_signed_qt_policy/grmhd_production_units_metrics.json`,
  SHA-256 `c68c460b97d71f3d995de0dd40b15cd09ab1a3dd70a09f8fc8b0f0e73eb8aa80`.
- Terminal diagnostics now expose signed `q_t`, Carter `Q`, and accepted-step
  count for non-hit `CollisionInfo64` records. This is terminal-only evidence,
  not a per-step invariant history, and it does not yet cover every hit ray or
  compact diagnostic route. The final 48x27 surface/volume/budget/convergence
  gate has no failed checks; hit-capable volume capture/escape RGB is now
  explicitly excluded from convergence telemetry rather than misread as step
  counts. Evidence:
  `/private/tmp/bh_v5_ray_terminal_classification_20260721/ray_terminal_classification_metrics.json`,
  SHA-256 `26b431827bfd5f74f74c3e5a1b7a12507a6db6783ec960f31b22f86ea407c5c2`.
- The dedicated horizon-retry/refinement suite passes every declared internal
  regression gate on the same candidate. At equal affine span, Kerr
  `h=0.02/0.01` surface and volume terminal maps agree exactly, Schwarzschild
  `h=0.04/0.02/0.01` terminal maps agree exactly, the finest Schwarzschild
  common-hit raw-`g` delta is `1.49e-6`, and the resolved Kerr `3200/6400`
  common-hit raw-`g` values are identical. There are no invalid or adaptive-
  reject-limit terminals in the resolved runs, and the largest surface
  capture-shell guard excess is `8.73e-10`, within the declared float32
  tolerance. The lower 1,600-step prograde/retrograde and volume cases retain
  step-limit terminals by design and resolve to physical classes when the
  budget is doubled; they are not silently reclassified. Evidence:
  `/private/tmp/bh_v5_horizon_retry_convergence_20260721/horizon_retry_convergence_metrics.json`,
  SHA-256 `1e451c9519c8ec9542b76d6f9118c57cca1fc5e29f9cb9b49e1c75852e87e247`.
  This internal report deliberately records `scientificPromotionPassed=false`.
  The separate narrow SIM5 corpus now records accepted-step histories, but it
  does not demonstrate strict refinement convergence, exact-zero energy, or a
  horizon-regular chart, so the nonzero-spin BL near-horizon conditioning
  limitation remains.
- Two endpoint fixes remove finite-budget failures without relabeling them as
  capture or relaxing local error/null gates. Kerr thin-surface root recovery
  may skip a certified equatorial crossing only when the complete bracket is
  outside emitting support and finite jump, radial-sign, Carter-drift, and
  no-turn radial-potential bounds all pass. Its actual-Metal helper probe is
  `PASS-SCOPED` at
  `/private/tmp/bh_v5_kerr_support_clearance_probe/kerr_support_clearance_probe.json`,
  SHA-256
  `f479f3205763cd4cfb787e21742c827439efb43e3493bbaf134132c7872d85b8`.
  In Schwarzschild, an outward ray already beyond the disk may enlarge only
  its DP5(4) trial ceiling after proving `r>3M`, positive/nondecreasing radial
  potential through the escape sphere, state/potential agreement, and bounded
  null residual. The V5 endpoint product passes 87/87 provenance checks at
  `/private/tmp/bh_v5_endpoint_step_fix_thin_surface_20260721a/thin_surface_endpoint_provenance.json`,
  SHA-256
  `a2e29faa0e0f489b1a4bce3cbb515c550662d6eead7f6c64987270f433b571dd`.
  The focused three-level escape gate passes 79/79 with the same
  `37 hit / 9 capture / 2 escape` terminal map, no unresolved terminals,
  affine escape span about `624.08 M`, maximum normalized null residual
  `3.37e-6`, and invariant `E=1`, `L/E=-6.1930833`; evidence SHA-256 is
  `2a5cc3b4acf0b4b042764312176b3d8eed075219ed8b4d56d1d0cf64c782c363`.
- The V5 MRI source-switch path clears the old image/source provenance before
  preparation and rejects late frames from the previous source. Direct and
  Xcode launcher builds plus the real planner now pass 20/20; evidence SHA-256
  is `eed6acf6569d9874aded60476a30701bf5a2a114afb1ef1882bb5bb6affd102a`.
  The exact 240x134 GUI-pose Kerr render has a complete 32,160-ray ledger
  (`17,447 hit / 1,578 capture / 13,135 escape`, zero unresolved), and the
  512-square morphology guard passes with global `m=1..4` power `0.009071`
  and report SHA-256
  `a9973f3181a226b02c4d59230c12c8019c803214f44b477ea164812a4d8a4f4f`.
  No procedural PCD, turbulence, cloud, precision texture, or hot skin is
  active. This removes the stale/artificial-swirl failure; it does not promote
  the under-resolved axisymmetric bootstrap to global MRI physics. Release
  playback at the actual 240x134 pose is only `1.94 fps`, so scientific real
  time remains explicitly failed.
- Current-source MRI P1 hardening now requires an explicit canonical external
  HDF5 identity and exact `B_x`/`B_y` semantics, rejects mixed-run stacks and
  concurrent source mutation, and publishes content-addressed single/temporal
  atlases. The GUI binds selected path, source SHA-256, run identity, and file
  stamp, then rehashes before final render. Its production planner admits only
  `--disk-atlas` (plus `--disk-atlas-stack` for temporal playback); missing
  atlas, stale SHA, path replacement, missing run identity, or a forged
  bootstrap binding yields an empty rejected plan rather than raw
  `--disk-hdf5`. `validate_mri_scientific_identity.py` passes 14/14 and
  `validate_mri_planner_admission.py` passes all three positive and eight
  adversarial-negative cases. These are identity/admission results, not MRI
  convergence or scientific-promotion evidence.
- The GUI's retained MRI admission additionally binds path/SHA-256/file-stamp
  evidence for the admitted atlas, optional stack manifest, every dependent
  frame/sidecar, and the active atlas builder, stack builder, and identity
  validator. A changed member immediately makes readiness false; the periodic
  stamp audit clears rendered evidence, shuts down the warm renderer, and
  schedules preparation again. Final-render admission rehashes the complete
  set. Same-source same-path manifest/atlas replacement, dependent-sidecar
  replacement, all three active-script edits, and a stale planner artifact
  fingerprint are explicit negative controls. Fresh test artifacts are built
  under `/private/tmp`; archived `data/mri` binaries are not rewritten or
  promoted by this hardening.
- A separate 32x18 thick-surface runtime trace at the same ergoregion ZAMO
  event preserved 175 negative- and 401 positive-`q_t` rays; all 576 were
  classified as certified capture with no false escape or unresolved terminal.
  This is not promotion evidence: the maximum scaled null diagnostic reached
  `1.0929e-3` near the Boyer--Lindquist excision surface at `h=0.01`, and
  over-refining to `h=0.005/0.0025` made float32 roundoff accumulation worse.
  Horizon-regular nonzero-spin evolution or an equivalently conditioned
  formulation remains required before near-horizon trajectory promotion. This
  scoped trace is part of the same v3 observer report above and explicitly
  records `scientificPromotionPassed=false`.

Full promotion remains blocked on exact-zero-`q_t`, broad all-sky/all-spin
external long trajectories with strict refinement convergence, per-step
null/Carter/local-error histories for every production terminal class,
certified event bracketing, horizon-regular source-aware integration, and
common evolved-snapshot equality for the narrowly covariant RT-COV-1b
candidate. Polarized/Faraday, slow-light, moving-observer, boundary-radiance,
and absolute-flux transfer remain outside that candidate. The broad camera,
source, sensor, and energy-ledger blockers recorded for V8 also remain.

## Phase 0: Baseline And Governance

Purpose:

- freeze the authority model
- document current phase boundaries
- separate unrelated dirty work
- add fast readiness checks
- keep generated images and local data out of commits

Current state:

- AI role protocol exists in `06_ai_role_protocol.md`.
- Physics, observer, render mode, reference validation, architecture, and
  implementation roadmap docs exist.
- `validate_realism_contract_docs.py` checks the core contract document surface.
- `validate_phase_readiness.py` checks the Phase 0-6 and GUI readiness surface.
- `validate_phase_completion_audit.py` records requirement-by-requirement
  completion evidence and intentionally fails while full-scope gaps remain.
- `validate_source_model_registry.py` checks Phase 4 registry drift across docs,
  help, and CLI validation.
- `validate_renderer_product_pair_freshness.py` passes 59/59 local launch
  checks: cached GUI and `--no-build` selection require a complete adjacent
  executable/metallib/manifest triplet and reject source/artifact freshness or
  protocol mismatches. Evidence:
  `/private/tmp/bh_v5_release_preview_product_pair_freshness.json`,
  SHA-256
  `9ee115c4ef4208f2a36461266d2bd1683df2c56fcc3f98e6766203321a149974`.
- `validate_thin_surface_endpoint_provenance.py` passes 87/87 checks on the
  current 8x6 V5 Release fixture, binary/metallib SHA-256
  `4d54c38381ce50a75b3f6d1dd67501f4083a0ee5fc8b3372598cbd44ebb62393` /
  `f131e699f310c63f0cd82f034bfc109e674a6feebe1783020b077459c665035d`.
  It binds disk function-constant modes 0 and 2 to distinct implementation
  labels, records the actual trace kernel and exact loaded metallib
  path/hash/policy, proves deterministic collision/PNG output, retains
  provenance when collisions are discarded, and exercises fail-closed
  loader/observer cases. Evidence:
  `/private/tmp/bh_v5_endpoint_step_fix_thin_surface_20260721a/thin_surface_endpoint_provenance.json`,
  SHA-256
  `a2e29faa0e0f489b1a4bce3cbb515c550662d6eead7f6c64987270f433b571dd`.
  It remains artifact/routing and endpoint-convergence evidence, not an
  independent external physics benchmark.
- Existing worktree includes unrelated source changes and generated/local files;
  they must not be bundled into a single broad merge.

Phase 0 exit criteria:

- required contract docs pass validation
- phase readiness script passes
- `git diff --check` passes
- GUI work is clearly marked prototype/post-Phase-6
- next implementation tickets are explicit

Completion audit:

```bash
python3 scripts/validate_phase_completion_audit.py
```

This audit is expected to fail until the full objective is actually complete.
It now runs fresh production-Metal observer, mass-scaling, terminal-ray,
transfer, camera, HDF5, and GUI gates. Promotion remains blocked on complete
per-ray invariant histories and horizon-regular domains, absolute disk
energetics, full covariant GRRT, broad matched independent-code comparisons,
and physically converged MRI/radiative source data. Current-source camera,
endpoint, pbrt, MRI runtime, and existing external ray results are scoped
subsets, not closure of those full layers.

## Phase 1: Render Mode Separation

Goal:

- keep `scientific`, `human-eye`, `camera-raw`, `camera-rendered`,
  `cinematic`, and `legacy` conceptually separate
- expose missing modes honestly rather than relabeling one mode as another

Current state:

- CLI has `scientific`, `eye`, `camera-raw`, `camera-rendered`, and `cinema`.
- `camera-raw` is a first-class presentation name routed to an identity linear
  audit path for the display preview. It can emit a float4 linear32
  radiance/depth sidecar through `--hdr-intermediate --hdr-out` and an ideal
  pre-demosaic RGGB float32 CFA buffer through `--camera-raw-out`. The same
  converter can emit a documented reference `bayer-rggb-u16` sensor/ADC RAW
  sidecar with QE, photon/read noise, ISO gain, black/white levels, and 16-bit
  ADC quantization.
- `camera-rendered` is a first-class presentation name routed to the rendered
  camera interpretation path. It is distinct from `cinema`, which remains the
  L6 cinematic grade.
- GUI labels the neutral camera output as scientific RAW / linear audit,
  while the validator owns the reference sensor/ADC sidecar proof.
- `validate_render_mode_contract.py` now checks the first-class CLI names while
  preserving the calibrated sensor-physics gap.

Next tickets:

- RM-1: add named camera calibration profiles and proprietary-container export
  only after the reference sensor/ADC contract remains stable.
- RM-2: add mode matrix validation for same-radiance routes.
- RM-3: audit that cinematic output does not alter scientific output.

## Phase 2: Geodesic Correctness

Goal:

- prove ray paths before source/camera improvements are trusted

Current state:

- geodesic implementation exists in Metal.
- `validate_geodesic_scalar_baseline.py` now wraps the existing one-ray
  comparison tool and writes scalar evidence to
  `/private/tmp/bh_geodesic_scalar_baseline/geodesic_scalar_baseline.json`.
- Current hard smoke gates cover finite Kerr states, bounded null residual,
  positive radius, and `Lz` conservation for stable off-axis probes.
- The same validator now hard-gates the analytic Schwarzschild limit of the
  Kerr metric: Kerr `a = 0` must match the Schwarzschild BL covariant and
  inverse metric over a small `r/theta` grid.
- It also hard-gates Carter `Q` drift for stable non-stress Kerr probes,
  including the high-spin probe.
- It now hard-gates calibrated Schwarzschild-vs-Kerr `a = 0` Hamiltonian
  trajectory agreement from the same BL canonical state.
- It now hard-gates the Schwarzschild equatorial photon-sphere orbit
  (`r = 3M`, `L/E = 3*sqrt(3)`) on the Kerr `a = 0` Hamiltonian path.
- It now hard-gates a calibrated 3x3 image-plane near-critical grid around the
  centerline critical stencil with a smaller integration step.
- `--fail-on-contract-gaps` now passes for this Phase 2 validator; broader
  spin/inclination/field-of-view sweeps are future robustness work rather than
  the current completion blocker.
- `validate_production_metric_observer_limit.py` executes the actual Release
  Metal renderer. It hard-gates inclined and exact-polar Schwarzschild/Kerr
  `a=0`, finite raw `g`, two-sided nonzero-spin `a -> 0`, and axial symmetry for
  a spinning Kerr scene.
- The exact Kerr `a=0` path uses the mathematically identical regular
  Schwarzschild chart. Nonzero spin remains on the Kerr Hamiltonian path.
- The polar Kerr initializer chooses a per-ray azimuthal chart on the axis so
  transverse screen directions have the correct `Lz=0` limit instead of an
  artificial divergent `dphi`.
- `validate_black_hole_mass_scaling.py` verifies one `M_BH` drives geometry,
  source, and `t_g=GM/c^3` step conversion from `2e31` to `1e40 kg`.
- `validate_ray_terminal_classification.py` executes the production
  Schwarzschild/Kerr surface and volume routes and preserves stable disk-hit,
  horizon-capture, outer-escape, invalid-state, and step-limit classes. The
  64-byte `CollisionInfo` ABI and 32-byte compact route both retain the class;
  forced one-step surface and volume runs are entirely classified as step-limit.
  Volume `hit` is now an orthogonal radiative-contribution flag: it no longer
  overwrites capture/escape terminal status, and unresolved/invalid/budget
  terminals cannot commit partial accumulated transfer as plausible pixels.
- `validate_kerr_capture_excision.py` provides scoped production terminal
  evidence for the binary32 Boyer-Lindquist conditioning boundary. The
  production default is `32 * epsilon_h` with the packed declared
  `epsilon_h=1e-5`; the distinct radial-potential proof allowance is
  `64 * FLT_EPSILON` times its term scale. The factor-8 and factor-16 builds
  are validation-only lower brackets, while factors 16
  and 32 must have complete, exactly identical settled/fast terminal maps.
  The factor-32 choice is a binary32 BL conditioning boundary, not a physical
  horizon. Binary64 and one-ULP input envelopes independently re-evaluate
  every no-turn certificate, and pinned
  SIM5's public geodesic initializer must classify every proof ray as captured.
  Evidence is written to
  `/private/tmp/bh_kerr_capture_excision_final/kerr_capture_excision_metrics.json`.
- This is `PASS-SCOPED` evidence for terminal capture classification only, not
  near-horizon BL trajectory convergence. Null/Carter drift within the
  conditioning layer remains unpromoted. The proof also does not reconstruct
  omitted emissivity/absorptivity between the excision surface and the horizon;
  thick, plunging, and volume-source completeness requires a horizon-regular
  source-aware tracer.
- Camera rays now integrate the explicitly past-directed tangent
  `q^(a)=(-1,n_LOS)` from observer to source. Transfer reconstructs the
  physical future-directed photon `k=-q` before every frequency contraction.
  `validate_backward_ray_sign_convention.py` matches 375 finite-ZAMO event and
  constant cases against pinned SIM5 and separately checks double-precision
  Hamiltonian time reversal, null residual, and Carter drift.
- The post-V8 current-source constructor normalizes with `q.u_obs`, retains
  signed `q_t/q_phi`, and no longer requires the entire admitted sky to have
  positive `E_infinity`. The launch-local GPU probe passes 2,079 rows, and the
  production 7x5 ergoregion ZAMO diagnostic matches the binary64 sign split
  `q_t<0:10`, `q_t>0:25`. The exact report paths, hashes, numerical residuals,
  and non-promotion scope are frozen in the dedicated candidate section near
  the top of this file.
- Outer escape is now fail-closed for nonpositive `q_t`, and an uncertified
  trial step across the Kerr BL excision boundary is retried from its parent
  with a halved step instead of being accepted as capture. These are shared by
  the surface, volume, and ray-bundle routes. The narrow current-source SIM5
  corpus now covers three signed-energy directions with accepted-step
  null/Carter histories and bounded-stability classification. It does not cover
  exact zero energy, all production terminal classes, strict convergence,
  source events, or horizon-regular propagation.
- The signed launch is intentionally not extended to a false GRMHD claim. The
  default/explicit-off legacy volumetric GRMHD renderer fails closed at the
  Kerr stationary limit because it does not use one covariant signed-`q_t`
  transfer law. The later RT-COV-1b lane is a strict exception only when its
  calibrated exact-vector, scalar-transfer, zero-boundary, and instantaneous-
  observer gates all pass. The observer-ray diagnostic and scoped surface
  paths remain available independently.
- `benchmark_external_metric_tetrad.py` now executes the pinned compiled SIM5
  and Gyoto public APIs on the full signed-spin GEO-0 algebraic grid. Metric,
  inverse, horizon, circular/ZAMO tetrads, general `E/Lz/Q`, and three-level
  signed ISCO checks pass their scoped gates; the finest ISCO error is below
  `1.65e-8 M`. The overall command intentionally remains `FAIL-RUN`: two
  frozen high-spin, strongly redshifted event rays have Gyoto
  `|k.k|/E^2 = 7.87e-12` and `5.50e-12`, above the unrelaxed `1e-12` cap.
  No sample is omitted, so GEO-0 is not promoted.
- `diagnose_geo0_null_conditioning.py` keeps those rows failed and separates
  their conditioning. The platform's native `long double` is only 53-bit;
  100-digit recontraction of Gyoto's returned doubles remains above the cap,
  as does contraction through the returned tetrad Gram matrix. At radial
  offsets `0.5/0.25/0.125 M`, only `0.25 M` fails because `|E|` narrows to
  `0.00777` before changing sign, while the raw condition-scaled residual stays
  within the conservative IEEE `gamma_16` envelope. The failure is therefore
  returned binary64 direction/tetrad residual amplified by near-zero `E`, not
  merely BL term-summation order; this diagnostic does not alter promotion.
- `benchmark_production_grtrans_ray_equality.py` V8 authoritative v3 passes the
  unchanged five-ray direct precise-Release Metal versus pinned grtrans
  finite-checkpoint corpus at three frozen levels. For the four rays outside the predeclared
  separatrix band, finest maximum errors are `2.621799e-6` relative in `r`,
  `1.029172e-6` in `theta`, `4.450310e-6` in wrapped `phi`, and
  `6.321313e-6` relative in future `k`; terminal class, null/Carter drift, and
  composite refinement pass. Evidence:
  `/private/tmp/bh_grtrans_ray_equality_v8_authoritative_v3/`, metrics
  SHA-256
  `f0fc4f21c19b6ff02961aacbc764176c172955480dfc6c0380f2b3b2380d133b`;
  manifest SHA-256
  `55b14513e986dbdd04c94117f89d6f8b00dc3970f2d002ac1bf953c593c20df2`.
  The hook-off side is the authoritative Release triplet declared above; its
  exact 67-file source aggregate and pair-manifest SHA are hard-gated.
  This is `PASS-SCOPED`, not GEO-2 promotion. Infinity-to-checkpoint remains
  grtrans-only; the selected interior ray has no separatrix proof; signed spin,
  exact-polar cameras, higher-order crossings, critical curves, whole images,
  spectra, and a second external ray implementation remain untested. The
  current annulus ambiguity gate samples `dr/dlambda` at three states and is
  not an interval enclosure of the complete radial excursion.

### KS-GEO-1/2 and KS-EXT-1 horizon-regular foundation

- `KS-GEO-1` independently evaluates the Cartesian ingoing Kerr--Schild
  metric, inverse, analytic canonical Hamiltonian RHS, fixed-step DP5
  convergence, Killing constants, and future-horizon roots in binary64. Its
  62 fixtures cover spins `0, +/-0.5, +/-0.9, +/-0.998`, positive/zero/negative
  `p_t`, and equatorial, near-axis, exterior, ergoregion, and near-horizon
  states without null-shell projection or Carter momentum reconstruction.
  Maximum metric-inverse closure error is `4.9960e-16`, RHS disagreement with
  an 80-digit finite-difference oracle is `2.8323e-16`, minimum observed DP5
  order is `5.0263`, and the maximum horizon-radius residual is
  `4.0212e-13 M`. Status is `PASS-SCOPED / FAIL-PROMOTION`. Evidence:
  `/private/tmp/bh_kerr_ks_cartesian_reference_final_v10_20260727/kerr_ks_cartesian_reference.json`,
  SHA-256
  `a41debd07dde9adf76af88b1050ef41b68707067fe7ed2b89fefee039623d626`.
- `KS-GEO-2` executes the opt-in primitives on the actual Apple GPU. The
  69-row metric/inverse/RHS probe has maximum metric-inverse identity residual
  `3.6952e-7` and binary32 RHS disagreement `5.7373e-7`; evidence SHA-256 is
  `552cb9ed177be94318c41c2d3b955ae4372b47268503648871798879ecabe5aa`
  at
  `/private/tmp/bh_kerr_ks_metal_probe_final_v10_20260727/validation.json`.
  The independent
  106-row trajectory probe exercises the embedded DP5 pair, adaptive
  acceptance/rejection, and bounded-scan first-detected horizon/escape roots;
  it reports 14 horizon, seven escape, and 85 no-event rows, maximum endpoint
  scaled error
  `3.3125e-6`, and maximum event-radius residual `1.5259e-5 M`. It is
  `PASS-SCOPED / FAIL-PROMOTION`; evidence:
  `/private/tmp/bh_kerr_ks_trajectory_metal_final_v10_20260727/validation.json`,
  SHA-256
  `7be540a121f2f0948d46ee974f0feeaf50bf50ad12e9692f312d8ebca1cdf7f7`.
  The scan does not interval-certify the absence of multiple crossings inside
  one unsampled subinterval, and the binary64 comparator mirrors the DP5,
  controller, and scan algorithms while supplying an independent RHS.
- `KS-GEO-3` adds the BL--spherical-KS--Cartesian-KS coordinate and canonical
  one-form bridge without projection, sign repair, or Carter reconstruction.
  The binary64 reference now gates the singular exterior BL map with its
  measured `Delta^-1` cancellation condition rather than architecture-specific
  cancellation luck; native arm64 and x86_64 both pass. The current reference
  report is
  `/private/tmp/bh_kerr_ks_coordinate_bridge_reference_final_v10_20260727/kerr_ks_coordinate_bridge_reference.json`,
  SHA-256
  `8837d6aac818c01a0618a351ca30b198c5c6072ab3bf635c212d32d90b2a0406`.
  The refreshed actual-Metal gate is `PASS-SCOPED` at
  `/private/tmp/bh_kerr_ks_coordinate_bridge_metal_final_v10_20260727/validation.json`,
  SHA-256
  `98677dc343352b177973d6911f85e4fe30fe51988322f30e29915c88f6769610`.
- `KS-RT-1` validates the direct Cartesian-KS to spherical-KS native HARM/FMKS
  local transfer path on Apple Metal. The final corpus has 23 rows, 63 passing
  checks, seven detected compiled mutations, byte-identical frozen BL helper
  bodies, and a combined non-null/outside-support row that now fails before
  source classification. Start/end path, size, and SHA ledgers also match for
  the validator and four bound sources.
  This remains synthetic, `a=+0.6` only, fast-light, unpolarized, and one local
  step. The scale-before-contraction magnetic admission policy separately
  passes 36 rows over component powers `2^-60` through `2^60`, exact-zero,
  nonorthogonal, frame-mismatch, null/nonzero, negative-`b^2`, deterministic,
  binary64, and four compiled-mutation controls at
  `/private/tmp/bh_kerr_ks_magnetic_admission_final_v10_20260727/validation.json`,
  SHA-256
  `9778b4d3b925b854f76f1a22e598556676509d2f69a18e8ec645a81da83d0ce3`.
  The refreshed native-RT report is
  `/private/tmp/bh_kerr_ks_native_rt_metal_final_v10_20260727/validation.json`,
  SHA-256
  `6e416bf90e648f36406e0ace8e4ae462173f5b5fecb38d95e93f66f9b83fd313`.
  It still uses a synthetic `a=+0.6` volume, fast light, unpolarized transfer,
  and one local step, so production cutover remains blocked by integration
  and common-snapshot evidence rather than by the now-resolved admission rule.
- `KS-OBS-1a` supplies a binary64 horizon-regular observer/tetrad and canonical
  launch reference over 139 fixtures, signed/zero `p_T`, signed extremal spins,
  axes, and horizon/interior states. The native-arm64 repeat is byte-identical;
  the current report SHA-256 is
  `1b2a4c31a1cf07dde462f3475d3db3b0eee9b8d734dcef4678b78e0206a03fba`
  at
  `/private/tmp/bh_kerr_ks_observer_launch_reference_final_v10_20260727/kerr_ks_observer_launch_reference.json`.
  No production construction/transport of `ObserverStateV2`, horizon-crossing
  camera dispatch, slow-light source time, or finite-aperture launch is proven.
- `KS-OBS-1b` executes the supplied-state observer/tetrad validation and
  zero-aperture canonical launch on actual Apple Metal behind an opt-in macro.
  Its 211-row corpus has 172 accepted states and 39 fail-closed controls,
  including signed/zero `P_T`, `M!=1`, signed extremality, exact axes,
  float32-rounded analytic-horizon/interior states, nonzero event `T`, and
  five `omegaObs` affine groups. Five expected-field variants change only
  status while preserving the 304-byte non-header GPU payload; 12/12 compiled
  mutants fail non-informational raw/status/invariant/oracle checks. The
  current report is
  `/private/tmp/bh_kerr_ks_observer_launch_metal_final_v10_20260727/validation.json`,
  SHA-256
  `11dd6c0084ad45bd137c7e160be5e45cebab86c450fa63ae8e19d6dee5a3a01d`.
  This is `PASS-SCOPED / FAIL-PROMOTION`: `ObserverStateV2` is consumed, not
  constructed or transported, and neither production camera dispatch nor
  slow light, aperture, or sensor is proven.
- `KS-OBS-1c` executes the frozen v10 Release product's diagnostic timelike
  KS worldline/readback for spins `-0.998`, `-0.9`, `0`, `+0.9`, and
  `+0.998` at the initial state, outer horizon, and `r_+-0.1M`. All 15 Metal
  events report status zero; the binary64 host reference has maximum
  Hamiltonian and transported-frame residuals `6.17e-13` and `9.23e-13`.
  Evidence:
  `/private/tmp/bh_ks_timelike_worldline_final_v10_20260727/readback.json`,
  SHA-256
  `37514a2e96d463fd7c0350bb647c913ff253318e010ecf8de1ac09b0b0553ceb`.
  This remains diagnostic-only and does not bind the production camera or
  primary trace dispatch.
- `KS-EXT-1` compiles and executes pristine pinned Blacklight
  `a7c721529d45a767ae51b9b965ebb93483fd1995` source functions for Cartesian
  Kerr--Schild radius, metric/inverse, analytic inverse-metric derivatives,
  and the canonical Hamiltonian RHS. The adapter owns only fixed-step DP5
  orchestration, checkpoint serialization, and horizon bracketing/bisection;
  it is not Blacklight's full upstream camera integrator or executable and
  does not inherit their scientific scope. Status is
  `PASS-SCOPED / FAIL-PROMOTION`. Evidence:
  `/private/tmp/bh_kerr_ks_blacklight_final_v10_20260727/kerr_ks_blacklight_report.json`,
  SHA-256
  `6a7e8d171028b54d7ae74696fc553034e132fdf3aa6f967527dc4334326e57e1`.
- These probes establish a projection-free, horizon-regular implementation
  foundation only. They are opt-in and prove neither production dispatch nor
  renderer cutover. Fresh Release and PreviewRelease products build and pass
  their adjacent executable/metallib/manifest freshness gate; the current
  freshness report SHA-256 is
  `1a2c8a1c2b971dd4948ca0706e9d87a03d92b33539504cb39d781664e096ffdd`.
  With every KS validation macro off, the exact strict public Illinois/KHARMA
  32x18 production run still fails closed at `565/576` accepted and 11 invalid,
  with no output image. Its final log SHA-256 is
  `408f77cc3ddf14c005c4651967ce3be7ee572febb522f75eabae06bbb55dc4a4`.
  This exact non-improvement is the required guard-off regression; production
  scientific status remains `FAIL-PROMOTION`.

Next tickets:

- GEO-PROD-2b: retain the now-exposed terminal `r`, signed `q_t/q_phi`, Carter
  `Q`, attempted step, embedded error, scaled `k.k`, and accepted/rejected
  counts without forming ratios through `q_t=0`; then add full per-step
  histories and a horizon-regular nonzero-spin chart for invariant convergence
  through capture. Ratios such as `Lz/E` and `Q/E^2` are diagnostics only where
  `E_infinity` is separately proven numerically resolved.
- GEO-EXT-1: replace the three-state radial ambiguity gate with a certified
  radial-potential/interval enclosure and earliest-event ordering, then compare
  the same exported production ray corpus with pinned SIM5, Gyoto, and grtrans,
  including positive/zero/negative `q_t`, critical curves, and signed spin.
- GEO-3: extend the calibrated critical grid across spin, inclination, and
  field of view after the terminal/invariant output exists.

## Phase 3: Redshift / Doppler / Invariant Intensity

Goal:

- ensure brightness and color changes come from relativistic transfer

Current state:

- contract requires `g = nu_obs / nu_emit` and invariant `I_nu / nu^3`.
- existing code has redshift/g-factor plumbing and debug views.
- `validate_transfer_scalar_baseline.py` now validates static `g ~= 1`,
  Doppler ordering, `g^3` intensity transport, and implementation-surface
  evidence for the current Metal/Swift paths.
- `validate_transfer_gfactor_maps.py` now renders actual `--realism-debug g`
  and `--realism-debug beaming` maps for low-Doppler, controlled baseline, and
  high-Doppler cases, then gates finite maps, active diagnostic pixels, changed
  maps, stronger high-Doppler asymmetry, and high-vs-low Doppler separation.
- `static-transfer-reference-v1` is now a diagnostic source model that uses a
  Schwarzschild thin-disk scene with orbital, radial, and turbulent source
  motion disabled.
- `validate_transfer_static_renderer_fixture.py` renders the static-transfer
  source and an orbiting control, then gates finite g/beaming maps, active
  beaming diagnostic pixels, and measurable beaming/final-radiance response
  when orbital source motion is re-enabled. The current g PNG ramp is finite
  but too dark for this geometry to be the numeric gate.
- `validate_transfer_raw_g_debug.py` renders `--realism-debug raw-g` into a
  float HDR32 intermediate and reads raw renderer g-factor values directly,
  avoiding 8-bit PNG ramp ambiguity.
- `validate_transfer_same_tetrad_renderer_fixture.py` renders
  `--realism-debug same-tetrad-g` into a float HDR32 intermediate and gates the
  isolated local reference case `u_emit == u_obs`, where
  `(k_mu u_obs^mu) / (k_mu u_emit^mu) == 1`.
- The same-tetrad fixture is explicitly routing-only because it computes
  `g/g`. Physical finite-observer evidence comes from production raw-`g`
  Schwarzschild/Kerr limits, not that identity image.
- Surface transfer now rejects invalid `k.u` contractions rather than changing
  the emitter velocity or substituting `g=1`. The default/explicit-off GRMHD
  diagnostic still uses its legacy transfer, while the separately gated
  RT-COV-1b candidate below now uses one covariant photon/fluid contraction in
  its much narrower declared domain.
- `validate_covariant_transfer_reference.py` now provides the executable
  `RT-COV-REF-1` scalar contract. It hard-gates
  `d(I_nu/nu^3)/d lambda = j_nu/nu^2 - (nu alpha_nu)(I_nu/nu^3)`, positive
  future-directed source-to-observer increments, vacuum/pure-emission/
  `alpha -> 0`/high-optical-depth limits, redshift transformation of both
  invariant coefficients, and second-order segment refinement. Unit, frame,
  orientation, nonfinite, and RGB/presentation mismatches fail closed.
- The same validator verifies the pinned IPOLE archive and compiles/executes
  its exact unmodified `approximate_solve` function for the shared
  constant-coefficient Stokes-I slab matrix. This is a real external-function
  execution but not a full IPOLE build, image, polarized path, or GRMHD run.
  It is `PASS-SCOPED`; `RT-0` promotion and `RT-1` remain blocked.
- `RT-COV-1a` now connects that scalar contract to an actual safe-precise
  Metal computation without activating it in a production render. The
  validation-only `rtCovariantScalarTransferProbeV1` reconstructs a
  future-directed KS fluid four-velocity from the exact stored normal-observer
  `(beta_R,beta_phi,beta_z)` semantics, transforms the past-directed BL photon
  covector to spherical ingoing Kerr--Schild, evaluates `q.u`, `g`, `nu_emit`,
  comoving path, optical depth, and the observer-to-source foreground-
  transmittance recurrence. Its 144-byte input and 208-byte output are isolated
  from `PackedParams`, `CollisionInfo`, textures, and all production dispatch.
  The strict path rejects superluminal flow, non-null BL or post-transform KS
  rays, nonpositive/underflowed affine increments, malformed slab fractions,
  excessive tolerance, invalid coefficients, and unrepresentable outputs.
  Thirty-nine rows cover flat/SR limits, signed and exact-zero `q_t`, spins
  `+/-0.998`, large radial/polar canonical momentum, affine rescaling,
  constant-segment semigroup, second-order midpoint refinement, comoving
  boundary `g^3`, high-optical-depth overflow avoidance, and direct
  fail-closed probes for zero/negative `qObs`, zero `nuObs`, and zero/negative
  affine intervals. All four compiled
  mutants (old near-to-far recurrence, Euclidean path, `g=1`, and beta clamp)
  are detected. Maximum Metal-versus-binary64 scale-normalized error is
  `4.3511e-6`, maximum accepted `|u.u+1|` is `1.9397e-7`, and maximum accepted
  scaled KS `|q.q|` is `4.6166e-5`. A deliberately out-of-scope
  near-extremal BL-to-KS conditioning witness reaches scaled null residual
  `3.5252e-2` and is rejected rather than promoted. The current report is
  `/private/tmp/rt_cov_1b_metal_probe_final_v3/rt_covariant_metal_probe_report.json`,
  SHA-256
  `6979d5d256a6bf5a2d9ce1af8d538cde016e65a577603dfe1b93e89b69a7648a`;
  artifact manifest SHA-256 is
  `a50d1d31279205beed8bc36cae6e25a80a5d2e39394db20b4746f8b956c8b73f`.
  The compiled snapshot and repository match and remain stable throughout the
  normal and mutant runs. Validator SHA-256 is
  `87fae296ce5adbcbf74a40ca4ae79cad7d57a5f7cd6437ad9280143bdc63e7bc`.
  Status is `PASS-SCOPED-RT-COV-1A-METAL` with
  `productionRenderActivated=false` and `scientificPromotion=false`.
- `RT-COV-1b` now has a scoped hot-electron thermal-coefficient gate. It compiles and
  executes pinned IPOLE/Symphony's unmodified
  `maxwell_juettner_dexter_I` and `I_I` functions on 162 binary64 rows, with
  maximum relative errors `5.6934e-14` for `j_nu` and `5.6771e-14` for the fit
  function. The safe-precise Metal coefficient probe dispatches 191 rows:
  43 return successful status: 40 evaluate the fit and three are analytic
  exact-zero density/field/pitch boundaries where the fit is not invoked and
  no exclusion is counted. Another 133 are coefficient-domain-excluded with
  exact zero coefficients, and 15 are invalid/unresolved. The 31 fit-evaluated rows common to
  Metal and IPOLE have maximum direct `j_nu` relative error `2.5536e-6`. Metal
  versus binary64 maxima are `2.6871e-6` for `j_nu`, `2.7483e-6` for `alpha_nu`, and
  `1.3927e-7` for `j_nu/alpha_nu`; invalid-domain, binary32-underflow, and
  `nu_obs`-instead-of-`nu_emit` mutations are detected. The coefficient is
  fluid-comoving, Gaussian-cgs per frequency, evaluated at
  `nu_emit=nu_obs/g`, and is a hot-electron benchmark only for strict
  `Theta_e>3` and physical `nu_emit/nu_c>1`; the literature-domain `nu_c` omits
  the pinned implementation's `+1 Hz` numerical floor. Evidence:
  `/private/tmp/bh_rt_covariant_thermal_synchrotron_hot_domain_final/rt_covariant_thermal_synchrotron_report.json`,
  report/manifest SHA-256
  `191e97db3a1c7c59073f961dbe47a405160c4274f5999003d8a916e73d69fe97` /
  `92c6004656be9bc7dd4737b7332c913638cafbe426d485c8b8fcb83e699ef966`.
  This probe itself does not execute the production renderer.
- The independent hot-domain policy gate fixes the classification order as
  invalid, `sigma>1` magnetization exclusion, Dexter coefficient-domain
  exclusion, then fit evaluation; the analytic zero-density/field/pitch limit
  returns successful exact zero before the fit and is not charged to either
  exclusion ledger. It passes 15/15 source contracts, ten exact
  boundary rows, six targeted mutations, the unchanged CollisionInfo64 ABI,
  and a full Metal translation-unit compile. Evidence:
  `/private/tmp/bh_rt_covariant_hot_domain_policy/rt_covariant_hot_domain_policy_report.json`,
  SHA-256
  `9d825e9942d1b5a1db24156a6c2cbe0b3f08a547ebe03bdfa568be72145c0eef`.
- RT-COV-1b segment sampling now uses the shared cubic-Hermite dense state
  derived from the accepted endpoint Hamiltonian right-hand sides, rather than
  a linear coordinate chord. The actual Metal dense-output probe compares 18
  physical rows at `h/M=0.02/0.01/0.005` with direct fractional DP5(4) trials
  and rejects nine invalid rows. Maximum Hermite/direct differences are
  `9.5367e-7` in `r`, `1.1921e-7` in `theta`, `4.7684e-7` in wrapped `phi`,
  `5.7220e-6` in `p_r`, `5.9605e-8` in `p_theta`, `4.7684e-6` in `q.u`, and
  `5.6356e-7` relative in `nu_emit`. Maximum Hermite BL/KS null residuals are
  `4.8307e-7/1.3985e-7`. A compiled linear-chord mutant reaches BL residual
  `7.4640e-4`; the frozen runtime-regression witness crosses the strict
  `8e-5` limit at `8.6683e-5` while Hermite gives `4.5942e-8`. This is an
  internal dense-state equality/convergence gate, not an independent geodesic
  benchmark. Evidence:
  `/private/tmp/rt_cov_1b_dense_output_final_v3/rt_covariant_dense_output_report.json`,
  report/manifest SHA-256
  `f544c20f4112720be16ab6d655fc8991c69e8e00b67b09ffe782770a90f797f6` /
  `31db5399f4947acc51d1a525898b48d61fc647dcc1fd4acd931c73b4d85c9b8b`.
- A science audit invalidated the earlier Carter-fallback P0 claim. The old
  dense probe exercised raw Hermite/direct calculations rather than the
  production selector and hard-coded `productionHelperExecutedByProbe=true`;
  its scoped PASS and the Carter-assisted 576/576 sidecar are therefore
  superseded and must not be cited as validation evidence. In current source
  aggregate
  `e5a610bc506a528482ebb4c37464dedf86b29dbee96351a105cb11a39c5b3b63`,
  production and the runtime probe share one strict selector that permits only
  Hermite then independent fractional DP5. Carter momentum reconstruction is
  isolated from production and cannot turn an off-shell quadrature node into
  an accepted scientific sample. The runtime-marker probe passes its narrower
  selector/replay contract at
  `/private/tmp/bh_dense_strict_selector_check/rt_covariant_dense_output_report.json`,
  SHA-256
  `01814c053374388d18105cdac0240d2497ca699c7140806ae3e9e65583bf22d3`.
- On the exact public Illinois/KHARMA HDF5 snapshot
  `/private/tmp/bh_illinois_rt_cov/torus.out0.05000.h5` (SHA-256
  `80c258fbdae757409179b5dfcdb216ad33b9fc6d50866f441b36f08e950dc7ba`),
  the corrected safe-precise 32x18 strict run accepts `565/576` rays and leaves
  `11` invalid. Those rays remain fail-closed instead of receiving a projected
  Carter momentum, so the run is incomplete by design and is
  `FAIL-PROMOTION`. Near-horizon promotion remains blocked until a
  horizon-penetrating Kerr--Schild implementation and an independently matched
  convergence fixture validate the same rays and transfer.
- The strict function-constant-6 lane now executes in the production renderer
  as `runtime-gated-rt-cov-1b-candidate-v1`. Host admission requires nonzero
  Kerr, calibrated and hash-bound exact HARM/KHARMA vectors, finite positive
  unclamped `Theta_e` in every voxel, neutral source/scale controls, one
  instantaneous fast-light observer, scalar single-frequency unpolarized
  Stokes I, and zero incident boundary radiance. Explicit `on` fails before
  output when any requirement is absent; `auto` falls back with function
  constant 6 off. The production recurrence uses accepted Kerr canonical
  states, `q.u`, `g`, `nu_emit`, comoving pitch/path, the pinned thermal
  coefficient, foreground transmittance, and `g^3`; local `sigma>1` samples are
  source-excluded first, then samples outside strict `Theta_e>3` or
  `nu_emit/nu_c>1` contribute exact zero coefficients without becoming invalid.
  Separate ID66/67 ledgers export path fraction, excluded sample count,
  excluded path, and total valid sampled path. A failed sample commits no
  partial radiative hit.
- The clean Release pre-native-post-interpolation-closure baseline passes
  58/58 scoped checks. At the
  predeclared scored `h/M=0.04/0.02/0.01` levels the 16x16 render has 256/256
  physical terminals (`219` escape, `37` capture, no invalid/unset/step-limit
  terminal) and 22 positive-intensity records. The medium collision payload
  and terminal ledger repeat bitwise. Coarse-to-medium / medium-to-fine
  scalar-intensity NRMSE values are `1.42222e-3 / 1.23991e-3`, flux differences
  are `3.09383e-5 / 2.75318e-4`, and hit/terminal disagreement is zero. This
  scored range has observed monotone contraction, but no strict observed order
  is claimed.
- The production validator also retains the finer `h/M=0.005` result instead
  of hiding it. The `0.01 -> 0.005` NRMSE is `1.41348e-3`, flux difference is
  `4.66696e-4`, and maximum relative pixel difference is `1.68076e-3`; hit and
  terminal topology remain identical and all absolute gates pass. Its NRMSE is
  `3.635%` above the frozen `1.10` monotone-contraction gate, so the report
  classifies it as `fine-floor-limited-bounded-stability`, sets
  `strictObservedOrderClaimAllowed=false`, and never claims that `0.005` is a
  better answer. Maximum Planck brightness-temperature relative error across
  these renders is `1.35112e-7`. A superluminal-beta fault makes 37 rays
  invalid, including 21 with positive baseline signal, and every invalid
  terminal retains `hit=0`.
- ID66/67 each export 102 all-path-excluded debug rows with exact ledger
  algebra. Their unchanged CollisionInfo64 payload is frozen as
  `noise=excludedPathRs/totalValidSamplePathRs`,
  `emit_r_norm=excludedSampleCount`, `emit_phi=excludedPathRs`, and
  `emit_z_norm=totalValidSamplePathRs`. Evidence:
  `/private/tmp/bh_rt_covariant_grmhd_hot_domain_production_final/rt_covariant_grmhd_production_report.json`,
  SHA-256
  `df0a60cf7303cfee0f217adcd10bad788117fa0fd1865cf076deab6c04dc2554`;
  artifact/final-manifest SHA-256
  `24d0e2aa544aec2da350587d55e6e18234d827229c85a5ba82928659d45cd82e` /
  `dee24d33ff2d46a11edd558ee1c9fefce3809d9a4a42fe897b9841a7f68dd0af`.
  The clean-build log is
  `/private/tmp/bh_rt_covariant_grmhd_hot_domain_production_final/logs/xcodebuild_release.log`,
  SHA-256
  `1d2da01e40e541013f45120488186644f2f5bea1f7958afd4b36d6137b507dfe`.
  The adjacent Release executable/metallib/pair-manifest hashes are
  `37e456a44e04639f38c0de5877be529426c563c3c77389dd56acb3bb4a612abd` /
  `fcbacb24237f52d94f5016e24b73f13daa94200cc05c5ceb79dfc2f4c5ffeea2` /
  `fe4ef805009a6f47b656d3f24c0d312471764834664ee89288e4f40110555585`.
  This pre-native baseline's validated source aggregate is unchanged
  before/after at
  `9016873128130d991e84e04e6f745086ae12229c6b3cb31c58c5a8630fea5930`.
- This is production activation, not scientific promotion. The only full-render
  fixture is a synthetic, analytic, unevolved `a=0.7` KHARMA/IHARM-format
  volume. There is no common evolved nonzero-spin image against IPOLE or
  Blacklight. The coefficient is not full-snapshot paper-grade outside its
  declared hot-electron domain. Schwarzschild, moving/worldline observers, shutter
  integration, slow light, polarization/Faraday terms, a nonzero incident
  boundary, and absolute observer-spectrum/flux calibration are outside the
  claim. The report therefore records `productionRenderActivated=true`,
  `scientificPromotion=false`, `absoluteFluxClaimAllowed=false`, and
  `externalEvolvedSnapshotEquality=false`. `RT-0` and `RT-1` are not promoted.

Next tickets:

- RT-COV-1c: extend the candidate only with separately validated Schwarzschild,
  moving/worldline and slow-light timing, physical nonzero boundary transport,
  and polarized/Faraday equations; do not broaden function-constant 6 by
  silent fallback.
- RT-EXT-1: run one evolved nonzero-spin snapshot with identical physical
  scaling, electron closure, frequency, observer, and output diagnostics in
  this project, IPOLE, and Blacklight. Compare raw Stokes I, optical depth,
  source-weighted maps, masks, and integrated flux at converged image and
  integration resolutions. The current IPOLE functions and synthetic render
  are prerequisites, not a common image benchmark.

## Phase 4: Source Model Registry

Goal:

- make source models explicit, documented, and testable

Current state:

- CLI source-model registry exists.
- legacy disk models exist for reproduction.
- surrogate models need clear labels in GUI and reports.
- `docs/source_models.md` now distinguishes recommended, production-candidate,
  surrogate, diagnostic, and legacy status classes.
- `docs/source_models.md` now includes a Source Model Contract Matrix covering
  assumptions, inputs, outputs, known limitations, allowed render modes,
  validation scenes, and forbidden hacks for every public/candidate source.
- `validate_source_model_registry.py` verifies the current source-model surface
  and enforces the contract matrix template.
- The MRI bridge now uses the schema-v3 `axisymmetric-local-moments-v1`
  contract: no local-box spatial phase, tiling, Fourier reconstruction, or
  global shear winding reaches the disk. Bootstrap x remains exactly one, while
  the measured Maxwell-stress time series is retained only as an axisymmetric
  diagnostic. High-order gates reject the archived mapped atlas and render.
  These are artifact guards, not MRI convergence evidence.
- Known KHARMA/IHARM FMKS/MKS inputs now use the full native-to-Kerr-Schild
  Jacobian and pinned HARM primitive definitions to recover normalized
  `u^mu`/`b^mu`, then store normal-observer velocity and fluid-comoving magnetic
  components. Unknown producer/chart/ghost/AMR conventions reject exact mode.
- Public data-backed GRMHD diagnostics now preprocess HDF5 with neutral
  azimuthal contrast (`1`) and zero phi/r-z residual smoothing in every
  presentation mode. Non-neutral filtering is rejected on those source names;
  explicitly phenomenological/legacy routes remain separate and metadata marks
  their fields as non-source-faithful.
- `physicalUnitsV1` now records host-side `r_g`, `t_g`, resolved `rho0`,
  Gaussian `B0`, `n_e0`, exact `eht-r-beta-v1` closure provenance, and SHA-256
  bindings for the exact volume byte streams. Calibration admits exactly one
  normalization basis: target Mdot plus measured `mdot_code` and provenance,
  direct `rho0`, or direct `M_unit`. V1 fixes the composition to fully ionized
  hydrogen `X=1`, requires explicit `R_low/R_high`, forbids `uToThetae`, and
  leaves Mdot-derived fields null for either direct basis. Auto mode remains
  explicitly uncalibrated; calibrated requests hard-reject mixed/missing or
  mismatched inputs, volume hashes, paths, dimensions, and renderer mass.
- The focused exact electron-closure validator passes 16/16, including the
  public Schwarzschild Illinois snapshot sampled strictly outside its horizon.
  Its coarse volume remains finite and positive but has `84.286%` of cells at
  `Theta_e<=3`, directly demonstrating why the hot coefficient domain must be
  a local exclusion rather than a global snapshot rejection or clamp. Evidence:
  `/private/tmp/bh_eht_rbeta_focused_hot_domain_final/grmhd_eht_rbeta_closure_metrics.json`,
  SHA-256
  `b4ac5662bbf9b9a92b05b0780c5f3c4bbc5a519c381de59d953efaf582d843c0`.
- Production trace kernels consume an aligned 96-byte scale buffer at index 5.
  The calibrated path applies resolved `rho0`, the v1 `X=1` electron-number
  normalization, and the actual segment length derived through `r_g`; an
  opt-in Metal readback passes fixed-Mdot mass/Mdot sweeps plus direct `rho0`
  and `M_unit` cases. By itself this is a narrow units bridge only.
  The default/explicit-off diagnostic still uses empirical synchrotron
  references/`jNorm` and a noncovariant transfer. The later RT-COV-1b lane
  separately replaces those pieces with its pinned thermal scalar coefficient
  and common photon/fluid contraction, but only inside the strict scope
  recorded in Phase 3. Neither lane permits an absolute-flux or broad
  scientific-promotion claim.
- The final pre-native unit gates pass 26/26 host/formula/pipeline checks and
  38/38 actual Release Metal-buffer/readback/tamper checks, including direct
  `rho0` and direct `M_unit` with null Mdot-derived fields. Evidence:
  `/private/tmp/bh_grmhd_physical_units/grmhd_physical_units_metrics.json`
  (SHA-256
  `48ee7f6ea392543513000012f6c9613f0000097b29314259f468810df8b24b30`)
  and
  `/private/tmp/bh_grmhd_production_units_hot_domain_final/grmhd_production_units_metrics.json`
  (SHA-256
  `132fcae04705fd7d190328c04ac07dae7eed2fbd885a37030b030c8a62824f80`).
- `benchmark_nt_flux_sim5.py` compiles pinned SIM5 local-flux functions. The
  stabilized Metal equation mirror passes the scoped pointwise Page-Thorne
  flux gate with maximum binary32 relative error `4.975028e-6` above the flux
  threshold. `benchmark_nt_luminosity_sim5.py` also passes the scoped two-face
  `L/(Mdot c^2)` integral against SIM5 to `7.861772e-7` relative and the
  exact-ISCO binding-efficiency identity to `3.768621e-7` absolute. Current
  evidence is under `/private/tmp/bh_nt_flux_sim5_current_20260720/` and
  `/private/tmp/bh_nt_luminosity_sim5_current_20260720/`. This is not direct
  GPU scalar readback or an observer-spectrum comparison; grtrans local flux,
  KERRBB equality, and the body/skin/corona bolometric ledger remain open.
- `benchmark_returning_radiation_sim5.py` passes a scoped Swift
  `ReturningRadiation` comparison: 181/181 supported-ray classes agree, 32
  returned-ray pairs are scored, and the maximum landing-radius relative error
  is `7.807973e-6`. Eight SIM5 `GEOD_TYPE_RR_BH` rows remain explicitly
  unsupported. Evidence:
  `/private/tmp/bh_returning_current_20260720_sim5/sim5_benchmark.json`, SHA-256
  `2fbb2b29ebce3683f3c441b00431b209c9758646e65c2177ebc370db2c9a50e8`.
  This is neither production Metal nor a second-external-code comparison.
- The 50,000-direction Cunningham table run passes only its declared aggregate
  regression thresholds for the circular domain outside `r_ms`: at spins
  `0.9/0.99/0.9981`, median errors are `2.74/2.28/2.33%`, p90 errors
  `8.19/8.38/9.01%`, and maxima `9.67/12.59/12.29%`. The table remains a manual
  transcription, the thresholds are not cellwise convergence intervals, weak
  cells and plunging flow are excluded, and scientific promotion remains
  false. Evidence:
  `/private/tmp/bh_returning_radiation_cunningham/cunningham_benchmark.json`,
  SHA-256
  `286b47a38944a1b772ff07a7136cee2735b7d9b0fd2216a23eaab06663a82dc3`.
- Official XSPEC `12.15.1` KERRBB gives a scoped trend pass at spins
  `0.9/0.99/0.9981`: returning-on/off bolometric ratios are
  `1.06057/1.13486/1.20357`, with stronger high-energy hardening. KERRBB is an
  observer-transferred X-ray spectrum while the Swift quantity is local
  deposited power, so this is not pointwise spectral or transfer-kernel
  equality. Evidence:
  `/private/tmp/bh_returning_radiation_kerrbb/kerrbb_benchmark.json`, SHA-256
  `dd655c961ef983e846ad72989c79289b288ca07c41cab4a2bb284a833431bd04`.
- `validate_returning_radiation_multibounce.py` compiles the Swift
  radius-resolved transfer implementation and passes the frozen one-bounce
  regression, exact synthetic one-through-four-generation recurrence, actual
  generation-chain identity, directional/transfer-column/control-volume
  ledgers, proper-area reconstruction, packed four-bounce output, and
  coarse-to-production quadrature gates. This is internal scoped evidence:
  returning radiation remains experimental and default-off. An independent
  external multi-bounce benchmark, plunging-region treatment, and a full
  emitted/escaped/captured/returned ledger at a common observer remain
  promotion blockers.
- The current production-sampling returning-transfer audit passes its finite
  one-bounce ledger and invariant/limited-opt-in gates across spins
  `-0.9/0/0.9/0.99/0.9981`, while explicitly recording
  `externalRadiusResolvedBenchmarkExecutedByThisScript=false` and
  `scientificPromotionPassed=false`. Evidence:
  `/private/tmp/bh_returning_current_20260720_transfer_full/transfer_audit.json`,
  SHA-256
  `e315216cc141ffa9d03365295c81c853e5195719fbf372667009ca32c6f6d7c6`.
  A repeated fixed-source/camera scientific-linear render is deterministic,
  finite, depth-identical on/off, and has an integrated luminance ratio
  `1.0182234536`; evidence
  `/private/tmp/bh_returning_current_20260720_render/render_validation.json`,
  SHA-256
  `71e0a07b4fe905b5022fe57d457f68cc4772d7bcb785b9f6924d6523169fcf1f`.
  That render proves LUT integration and a nonzero effect only, not absolute
  energy conservation or common-observer spectral equality.
- The final scoped MRI preview/HDF5/GUI evidence is consolidated at
  `/private/tmp/bh_mri_preview_compose_specialization_20260720/provenance.json`,
  SHA-256
  `2a9df2e734ed18aa24052ec2d97eed95ffaf3859c0bfb27f014970ecde616833`;
  its 39/39 reference/hash self-audit has SHA-256
  `6ea28dcff6e502d65c5ab6b276a07ceece1d681130d13153a4ab03882648680e`.
  Same-input generic versus dedicated full and tile compose outputs are byte
  identical. A warm `camera-read-noise=5e-7` mismatch rejects stale
  specialization reuse with code 142. The tested 144x80, 12-frame playback has
  `p50=0.038012958 s`, `p95=0.041512083 s`, and `26.306819 fps` from p50.
  HDF5 atomic preparation, content-addressed cache repair, external-series GUI
  loading, and radiative-Teff certification gates pass.
- This remains `PASS-SCOPED`, with `scientificPromotionAllowed=false`. The
  active bootstrap contains no local-box spatial phase, global Fourier phase,
  or shear-wound spiral: every spatial channel is constant and only an
  axisymmetric Maxwell-stress diagnostic varies in time. Consequently it also
  provides no physical local MRI filament morphology. It has only five samples
  over four orbits, minimum directional resolution `12/3/3` cells per H, no
  radiation/Teff photosphere, and no independent resolution sweep. The
  canonical width-512 artifact guard passes; one fixed radial-band metric fails
  at width 256 and is retained as a resolution-sensitivity risk. Historical
  128.236/90.711-second generic PSO observations have no preserved raw logs;
  preserved fresh-process timings are driver-cache-warm and are not cited as a
  reproducible cold-cache speedup.
- Physical emissivity/absorption/Faraday GPU scalar benchmarks, the
  body/skin/corona bolometric ledger, and observer spectra also remain open.

Next tickets:

- SRC-1: split long-form source docs into per-source files once the registry
  surface stabilizes.
- SRC-2: keep GUI source status labels synchronized with the registry matrix.
- SRC-3: keep legacy and surrogate models out of recommended science defaults.

## Phase 5: Observer / Camera Interpreter

Goal:

- keep human-eye, camera RAW-like, and rendered-camera outputs downstream of
  physical radiance

Current state:

- camera/interpreter CLI options exist.
- interpreter diagnostics exist, but not all mode outputs are first-class.
- `validate_observer_cinematic_contract.py` checks the RAW-like identity audit
  command surface and verifies that analysis/debug modes zero camera
  presentation effects in the Swift parameter policy.
- `validate_camera_raw_sidecar.py` renders `camera-raw` with camera effects
  disabled and verifies that the linear32 radiance/depth sidecar, metadata,
  display PNG, and ideal pre-demosaic RGGB float32 CFA sensor RAW buffer are
  written consistently. It also converts the same linear32 buffer into a
  reference RGGB u16 sensor/ADC RAW sidecar with QE, photon/read noise, ISO
  gain, black/white levels, and 16-bit ADC quantization.
- The current u16 sidecar remains a relative reference: its default white is
  derived from the frame's active p99.9 and QE is scalar. It therefore cannot
  substantiate absolute exposure, limiting-magnitude, SNR, or named-camera
  calibration claims until spectral radiance, aperture/pixel etendue, shutter
  proper time, and wavelength-dependent throughput/QE are carried explicitly.
- `validate_scientific_raw_purity.py` statically audits the Swift parser,
  compose policy, Metal compose gates, GUI command generation, and GUI matrix
  so scientific and `camera-raw` routes keep camera profile transforms,
  PSF/noise/flare/DOF/background, dithering, and filmic look out of the
  RAW-like audit path.
- `validate_scientific_camera_effect_rejection.py` runs adversarial real-Metal
  compose cases. Scientific/camera-raw output rejects non-neutral camera
  profiles, PSF, display noise, flare, DOF, diffraction, photon-noise, dither,
  and filmic looks; neutral outputs match exactly.
- `observer_worldline_contract_v1.md` defines both the single-event observer
  boundary and the now-executable scoped production proper-time worldline,
  shutter, and Fermi-Walker/parallel-transport route.
- `validate_observer_scalar_reference.py` now provides the binary64 Stage-0
  equation oracle for static/ZAMO/signed circular/boosted observers, q=-k,
  aberration, exact-axis limits, invalid-state rejection, Fermi-Walker
  transport, and Thomas precession. Its single-event subset is now connected
  to production Metal by `validate_production_observer_tetrad.py`; the
  worldline/transport subset is separately connected by
  `validate_production_observer_worldline.py` for the frozen fast-light
  physical thin-surface domain.
- `validate_observer_worldline_reference.py` now separates the worldline subset
  into an executable `OBS-WORLDLINE-REF-1` gate. It parameterizes Minkowski,
  Schwarzschild, and signed-spin Kerr paths by observer proper time, checks
  `dx/dtau=u`, `a=D u/dtau`, timelike normalization, accelerated versus
  geodesic declarations, ZAMO `u_phi=0`, and exact Kerr circular roots. It
  continues a unit-energy Schwarzschild radial geodesic through `r=2M` in
  ingoing Eddington-Finkelstein coordinates rather than treating BL coordinate
  time divergence as physical stopping. It
  evolves triads without re-orthonormalization, passes analytic Rindler/Thomas
  and Schwarzschild de-Sitter holonomy checks, records RK4 refinement for Kerr
  parallel/Fermi-Walker transport, and converges global/rolling shutter event
  quadrature in proper time. This remains the binary64 scalar oracle; it is no
  longer the sole implementation evidence.
- `benchmark_observer_worldline_gyoto.py` now supplies the first independent
  transported-worldline family. It executes pinned Gyoto's public `Worldline`
  API for a complete Schwarzschild `r=24M` proper orbit and stable signed-Kerr
  `a=+/-0.7`, `r=12M` circular orbits. Fixed Fehlberg-7/8 levels
  `16/32/64` share 17 proper-time samples, show minimum refinement ratio
  `151.87`, and run with basis re-orthonormalization disabled. Against the
  independent complex-step-connection oracle, finest scaled `x^mu`, scaled
  `u^mu`, attitude, and Gram errors are at most
  `8.22e-15/1.08e-16/1.23e-14/6.11e-15`; the Schwarzschild de-Sitter angle
  error is `1.28e-14 rad`. The same harness compares all 72 production
  `r=24M` events at identical proper times directly with Gyoto, with maximum
  `x/u/attitude` errors `4.371e-8/2.003e-8/3.063e-8`. Gyoto exposes two
  transported spacelike axes; the third is explicitly reconstructed with the
  metric volume form. This is `PASS-SCOPED` evidence for external family
  `1/2`, not broad OBS-1 promotion. Evidence:
  `/private/tmp/bh_observer_worldline_gyoto_current_20260720_v2/observer_worldline_gyoto_benchmark.json`,
  SHA-256
  `52cc16057b83961e031755a2e78dd35fc9c7897e831eb8bd5a5f6f0361df7e97`.
  Its current Release 72-event readback is byte-identical to V5 and has
  SHA-256
  `e8818a52243b173f57fbabb3dead7eaccb58ac7ece5afd69f04592962530bcbc`.
- The production worldline route uploads one bounded buffer-6/7 schedule,
  retraces every primary ray from its own proper-time event and transported
  tetrad, accumulates linear observer-frame radiance, and fails closed unless
  the terminal ledger contains exactly `width*height*N` disk/capture/escape
  rays and zero unset/invalid/step/adaptive failures. Observer
  start/shutter/row-delay inputs are SI proper seconds converted once with
  `t_g=GM/c^3`; only the transport integrator step is specified in
  `Delta-tau/M`. Global and rolling
  schedules, all-event GPU digests, zero-duration behavior, raw `N=4/8/16`
  refinement, forced-failure rejection, profile rejection, and warm-serve
  rejection pass in the authoritative V8 Release rerun, 22/22 checks:
  `/private/tmp/bh_production_observer_worldline_v8_authoritative/production_observer_worldline_metrics.json`,
  SHA-256
  `ff3a393c4a4403d1f0604ec9f60bf69265011907cfc64a4b6975c20c189c2488`.
  The prior `3.911%` finest NRMSE exposed procedural flow/`rec.ct` leakage in
  the nominal physical path. The strict FC0 body-radiance choke makes the
  16x10 noncoplanar success fixture byte-identical across
  `diskFlowTime=0/123.456`, records `4.075955e-5` finest `N=16` NRMSE,
  preserves positive finite invariant `g` without
  clipping, and rejects `mu_emit` outside `[0,1]`. All 72 rolling events also
  match the independent binary64 oracle in `x,u,a,tetrad` with maximum
  component errors `4.371e-8/2.003e-8/2.168e-19/3.063e-8`. Far-view signed Kerr
  `+-0.5` is scoped PASS. An identical `chi=0.9`, FOV 45-degree, four-sample
  worldline passes with zero failure terminals at `maxSteps=6400`,
  `kerrTol=1e-4` for both `h=0.02` and `h/2=0.01` (final raw-radiance NRMSE
  `9.92152e-5`); the current preview case also completes rather than being
  silently repaired.
- Exact-coplanar razor-thin provenance is tested separately from every success
  fixture. A 16x9 equatorial observer/disk fixture returns code 3 with exactly
  the middle scanline's 16 pixels invalid and the other 128 terminals physical.
  This is a deliberate fail-closed ambiguity record, not a physical coplanar
  solution. The present policy conservatively invalidates every exactly
  coplanar zero-thickness ray; it does not prove that every such ray overlaps
  the emitting annulus. Finite thickness or a validated one-sided limb/
  coplanar limit remains a promotion blocker.
- Authoritative-V8 pbrt remains `PASS-SCOPED / FAIL-PROMOTION` on the same six
  observer-local pinhole fixtures and two pbrt-only thin-lens fixtures. Maximum
  production base-ray local-direction error is `1.439087e-7`, maximum
  differential-neighbor local-direction error is `1.849898e-7`, projected
  base-ray error is `2.756587e-5 px`, and differential-footprint error is
  `2.532810e-5 px`; all
  192/192 normal Release terminals are physical and the repeat collision is
  byte-identical. Evidence:
  `/private/tmp/bh_pbrt_camera_v8_authoritative/camera_pbrt_benchmark.json`,
  SHA-256
  `7e18603048a8881eea69e2f115809de00cea86f19726687cdac72c0d99ffd00a`.
  It uses production binary/metallib SHA-256
  `cba9380847e6390216c538e390717eec25a030554a991d09a648f1ee65582a92` /
  `f4958274af400923b829bc828c26f6828f5ba4cebf8ef8e352905694c5c4e50b`,
  with pair-manifest SHA-256
  `6931039150a26aa1bc5acf46935c060dd3cd47b90602fdaa314dfb68cf5bbf13`.
  Curved observer physics, production finite-aperture launch, RealisticCamera,
  absolute scene-to-film spectral irradiance, and measured sensors remain open.
- Production uses a separate 128-byte `ObserverStateV1` at Metal buffer 4.
  `legacy`, static, ZAMO, signed circular-equatorial, and custom local-boost
  modes all initialize `q^(a)=(-1,n_LOS)` through one normalized,
  right-handed rest tetrad. The observer-energy numerator reaches surface and
  volume redshift transfer, including radial/polar custom boosts. Invalid
  observer domains terminate on the host instead of being converted to a
  plausible pixel.
- The low-resolution single-event production validator passes all ten named cases against
  the binary64 oracle and proves raw byte equality of legacy Schwarzschild
  versus explicit static and legacy Kerr versus explicit ZAMO. It includes a
  `1e40 kg` SMBH case whose GPU scale tuple remains finite. This is a
  single observation event; it is complemented, not replaced, by the scoped
  production worldline gate above.
- Polygonal-aperture diffraction now uses a normalized linear PSF split,
  `(1-f) core + f spike`, rather than adding spike radiance on top of the
  source. `validate_camera_diffraction_energy.py` checks constant-field
  invariance and per-channel impulse-energy conservation in a periodic
  double-precision reference. This is a scoped energy-ledger gate, not an
  absolute measured-lens calibration or an exact pupil FFT.
- Camera sensor reference v2 replaces the paraxial aperture shortcut with the
  exact ideal on-axis circular-cone etendue
  `G_pixel = pi*p^2/(4*N^2 + 1)`. Reproduction of the legacy
  `pi*p^2/(4*N^2)` rule is explicitly non-absolute. The binary64 oracle report
  is `/private/tmp/bh_camera_photon_budget_reference.json`, SHA-256
  `f5c753d4a6ce3adcd9e997d3d3d091e127b611a818841610e77ecea68999062e`.
  The strict HDF5 admission gate requires SI spectral-radiance units
  `W m-2 sr-1 m-1`, observer-local orthonormal rest-frame coordinates,
  chief-ray/distant-radiance angular semantics, observer-proper shutter time,
  and explicit absolute-calibration status and provenance. Missing or ambiguous
  fields and percentile-calibrated inputs fail closed.
- `spectral_hdf5_to_camera_raw.py` orders the sensor ledger as signal and dark
  charge, PRNU/DSNU and Poisson collection, full-well clipping, signed read
  noise, conversion/ISO gain and black level, then ADC quantization. Expectation
  mode applies no random draws and is byte-identical across seeds. It emits and
  SHA-256 binds expected-electron, collected-charge, post-read electron-
  equivalent, and RAW artifacts, while recording incident/transmitted radiant
  energy, photons, photoelectrons, full-well loss, and read-noise ledgers. The
  v2 analytic/ordering/mutation/streaming gate passes at
  `/private/tmp/bh_absolute_spectral_camera_raw_v2_final3/absolute_spectral_camera_raw_metrics.json`,
  SHA-256
  `970402823ad018fb4867564061275d92282763e7780fe5cbbc2fb3282b3528af`;
  the strict collision-to-HDF5 bridge gate passes at
  `/private/tmp/bh_collision_spectral_hdf5_camera_v2_final3/collision_spectral_hdf5_metrics.json`,
  SHA-256
  `7624be507619e1c82dfa1b275f5c8d7c1cf64722e3a62ed571741e9e76cf15f6`.
- The clean analytic Page--Thorne thin-surface `collision64` route exports
  versioned `T_eff`, invariant `mu_emit`, and unclamped positive finite `g` into
  that strict sidecar and rejects unresolved terminals. A frozen current-source
  candidate passes Schwarzschild and signed Kerr `+0.9/-0.9` through the v2
  sensor in
  `/private/tmp/bh_production_thin_surface_spectrum_camera_v2_final/production_thin_surface_spectrum_metrics.json`,
  SHA-256
  `8e888a999ca9b3a102715d160432a11558a8ec3179ae42105dc4915e80ade6d9`.
  This remains a narrow thin-surface bridge result, separate from later dirty
  renderer sources. Every v2 report records `scientificPromotion=false` (the
  production report likewise keeps full-renderer promotion false). Field-angle
  vignetting/cos^4 response, finite-aperture geodesic launch, diffraction,
  measured lens/QE calibration, microlenses, charge diffusion, correlated or
  rolling-shutter noise, and volume/GRMHD/returning-radiation spectra remain
  outside the admitted claim.
- The authoritative V8 product triplet binds the observer-worldline, pbrt,
  GRTRANS, thin-spectrum, GRMHD-unit, terminal, and MRI artifact evidence
  listed at the top of this file. These scoped passes do not authorize full observer,
  exact-coplanar transfer, finite-aperture, or measured-instrument promotion.

Next tickets:

- OBS-TETRAD-1b: add the remaining freefall-initial-state constructor, close
  the custom exact-axis chart limitation, and compare an exported production
  ray corpus directly with the pinned external event reference.
- OBS-WORLDLINE-1b: extend the scoped frozen thin-surface fast-light production
  route to horizon-regular freefall and explicit slow-light source timing, then
  compare the same exported schedules/rays against both independent
  transported-worldline reference families. Gyoto and Motion4D now satisfy the
  declared circular/accelerated-circular family count `2/2`; neither result
  validates horizon crossing, slow light, volume/GRMHD timing, or the physical
  exact-coplanar transfer limit.
- OBS-SENSOR-1: export observer-frame spectral radiance from the production
  tracer into the strict HDF5 contract, then add measured sensor calibration
  only after the relativistic observer boundary is fixed.

## Phase 6: Cinematic Layer

Goal:

- allow bloom, flare, film look, and grading only as final presentation

Current state:

- cinema presentation and camera flare/DOF controls exist.
- phase gate requires proof that scientific and RAW-like diagnostics remain
  unchanged by cinematic effects.
- `validate_observer_cinematic_contract.py` records explicit cinematic-on and
  cinematic-off command surfaces, but does not yet prove pixel-level
  invariance.
- `validate_cinematic_pixel_invariance.py` now feeds a synthetic float4
  radiance/depth buffer through the real compose path and checks pixel-level
  presentation isolation for scientific audit, `camera-raw`, `camera-rendered`,
  and cinema outputs.
- `validate_blackhole_presentation_invariance.py` repeats the same pixel-level
  presentation isolation check on a low-resolution canonical black-hole source
  render.
- `validate_presentation_source_matrix.py` extends that source-render check
  across the recommended/candidate thin-disk source matrix:
  `canonical-visible-disk-v1`, `thin-disk-visible-reference`,
  `cinematic-physical-disk-v1`, and
  `physics-constrained-cinematic-disk-v1`.
- `validate_grmhd_presentation_fixture.py --suite --require-data` adds a
  data-backed HDF5 presentation-isolation suite. The completion audit covers
  the local evolved SANE/iharm-style snapshot at
  `data/grmhd/SANE_a0_torus.out0.05010.h5` and the
  freshly generated analytic Fishbone--Moncrief HDF5 contract fixture at
  `/private/tmp/bh_phase_completion_grmhd_presentation_sample.h5` with
  `grmhd-temperature-flow-diagnostic`. Content SHA-256 values are recorded and
  duplicate inputs reject. This validates two loading inputs and presentation
  isolation; the analytic fixture is not a second evolved GRMHD snapshot and
  does not validate physical GRMHD calibration, unit conversion, or covariant
  GRRT.
- `validate_run_pipeline_look_policy.py` checks the CLI policy that
  `camera-raw`/scientific audit routes default to `linear` even when a source
  model has a filmic default look, and that `camera-raw` rejects non-linear
  user `--look` values.
- `validate_scientific_raw_purity.py` adds a fast static guard for scientific
  and RAW-like purity before the heavier pixel-level validators run.
- `validate_scientific_camera_effect_rejection.py` additionally proves that
  explicit adversarial camera options cannot contaminate an audit label.

Next tickets:

- CIN-1: add named paper-reference GRMHD calibration cases when a stable
  benchmark corpus is selected.
- CIN-2: render bloom/glare-only diagnostics where available.
- CIN-3: keep comparing no-effect vs cinematic output while holding source
  constant as new presentation effects are added.

## GUI Position

The GUI comes after Phase 0-6 readiness because it should select valid concepts,
not expose every CLI flag.

Current prototype:

```bash
tools/GargantuaLauncher/run_gui.sh
```

Prototype status:

- primary Xcode app target exists as `GargantuaLauncher`
- acceptable as a thin command generator
- source models and camera intents are loaded from
  `docs/realism/gui_option_manifest_v1.json`
- the manifest is bundled into the app target as a resource
- data-backed diagnostic sources can declare `requiresDiskHDF5` and
  `defaultDiskHDF5`; the launcher exposes a source-data field. GRMHD diagnostics
  may include `--disk-hdf5`, while MRI uses the selected HDF5 only for
  fail-closed preparation and emits a validated `--disk-atlas` binding to the
  renderer
- `validate_gui_primary_target.py` verifies the app target, bundled manifest,
  and that renderer/Metal physics files are not compiled into the GUI target
- `validate_gui_option_manifest.py` checks manifest/docs/CLI/launcher alignment
- `validate_gui_command_matrix.py` verifies that the GRMHD diagnostic source
  includes `--disk-hdf5` across eye, RAW-like, rendered, and cinematic intents
- must remain thin and contract-aware
- must not invent missing renderer modes

Promotion requirements:

- Phase 1 mode names are stable
- Phase 4 source registry is stable
- Phase 5 camera RAW/rendered split is explicit
- Phase 6 cinematic controls have off-switch validation
- GUI command generation has tests and a manifest-backed option model

## SCI-MODE-1: fail-closed scientific admission

Status: `BLOCKED` (implemented authority boundary; no positive signing path).

- `run_pipeline.sh` separates `--presentation scientific` from
  `--science-certification paper-grade` and requires an explicit, single-use,
  Release/no-build, Schwarzschild thin-reference command surface.
- The default pointer resolves to a tracked BLOCKED ledger and stops before
  build/render/output creation.
- A future promoted ledger is limited to
  `analytic-thin-schwarzschild-static-v1`, binds one safe-precise adjacent
  executable/metallib/manifest product pair plus the exact resolved-config
  digest, keeps both whole/full-renderer promotion false, and requires exactly
  eleven typed evidence IDs.
- Evidence envelopes, validator/comparator/report artifacts, and signatures
  are content-addressed and current-user owned. Embedded reports are parsed
  with an ID-specific gate set; opaque files and the existing
  `NT_OBSERVER_SPECTRUM_EXTERNAL` report whose own result is
  `PASS-SCOPED / FAIL-PROMOTION` cannot be relabeled into promotion.
- Individual evidence reports set `evidencePromotionPassed=true` but
  `scientificPromotionPassed=false`; only the aggregate signed ledger may set
  the latter true after all eleven items pass.
- Real signing remains explicitly closed before the authority private key is
  opened. Current validators do not yet implement the standardized report
  output, exact per-ID argv/input schemas, or sealed content-addressed
  dependency/toolchain execution needed to trust actual regenerated results.
- `scripts/validate_paper_grade_admission.py` exercises BLOCKED no-output
  behavior, surrogate/Kerr/MRI/worldline/camera rejection, path and
  content-address attacks, ledger/evidence semantic mutations, forged recorded
  exit codes, and an ephemeral-key-only Ed25519 fixture. It never reads the
  real authority key and grants no promotion.
