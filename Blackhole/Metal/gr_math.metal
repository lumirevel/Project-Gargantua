// Auto-split from integral.metal (Phase 2 refactor).
#if defined(BH_INCLUDE_GR_MATH) && (BH_INCLUDE_GR_MATH)
constant int  FC_METRIC [[function_constant(0)]];
constant uint FC_PHYSICS_MODE [[function_constant(1)]];
constant uint FC_VISIBLE_MODE [[function_constant(2)]];
constant uint FC_TRACE_DEBUG_OFF [[function_constant(3)]];
constant uint FC_GRMHD_WEIGHT_MODE [[function_constant(4)]];
constant uint FC_VISIBLE_EMISSION_MODE [[function_constant(5)]];
constant uint FC_COVARIANT_GRMHD_RT [[function_constant(6)]];
// 0 = production trace route; 1 = experimental Binet skip-ahead for the
// Schwarzschild thin surface (host env BH_TRACE_ROUTE=binet).
constant uint FC_TRACE_ROUTE [[function_constant(7)]];

// Hot-path helper: keep algebraically equivalent x^(3/2) while avoiding generic pow().
static inline float pow_1p5(float x) {
    float xr = max(x, 0.0);
    return xr * sqrt(xr);
}

static inline bool visible_mode_enabled_fc() {
    return FC_VISIBLE_MODE != 0u;
}

struct Params {
    uint   width;
    uint   height;
    uint   fullWidth;
    uint   fullHeight;
    uint   offsetX;
    uint   offsetY;

    float3 camPos;     // p
    float3 planeX;
    float3 planeY;
    float3 z;
    float  d;          // resol/(2*tan(pi/3))

    float  rs;
    float  re;
    float  he;

    float  M;
    float  G;
    float  c;
    float  k;

    float  h;
    int    maxSteps;

    float  eps;        // horizon guard (예: 1e-5)
    int    metric;     // 0=schwarzschild, 1=kerr
    float  spin;       // a/M in [-1,1)
    int    kerrSubsteps;
    float  kerrTol;    // adaptive RK45 relative tolerance
    float  kerrEscapeMult;
    float  kerrRadialScale;  // Kerr ray-init radial calibration
    float  kerrAzimuthScale; // Kerr ray-init angular calibration
    float  kerrImpactScale;
    float  diskFlowTime;
    float  diskOrbitalBoost;
    float  diskRadialDrift;
    float  diskTurbulence;
    float  diskOrbitalBoostInner;
    float  diskOrbitalBoostOuter;
    float  diskRadialDriftInner;
    float  diskRadialDriftOuter;
    float  diskTurbulenceInner;
    float  diskTurbulenceOuter;
    float  diskFlowStep;
    float  diskFlowSteps;
    uint   diskAtlasMode;
    uint   diskAtlasWidth;
    uint   diskAtlasHeight;
    uint   diskAtlasWrapPhi;
    float  diskAtlasTempScale;
    float  diskAtlasDensityBlend;
    float  diskAtlasVrScale;
    float  diskAtlasVphiScale;
    float  diskAtlasRNormMin;
    float  diskAtlasRNormMax;
    float  diskAtlasRNormWarp;
    uint   diskNoiseModel; // 0=streamline cloud, 1=perlin soft, 2=legacy ec7, 3=legacy f552, 4=legacy periodic thin, 5=legacy feb24 raw perlin
    float  diskMdotEdd;    // mdot / mdot_edd
    float  diskRadiativeEfficiency; // thin-disk eta
    uint   diskPhysicsMode; // 0=thin, 1=thick/plasma, 2=precision-nt, 3=grmhd-scalar-rt
    float  diskPlungeFloor; // inner plunging emissivity floor (thick/precision)
    float  diskThickScale;  // thick-mode vertical half-thickness multiplier
    float  diskColorFactor; // hardening factor f_col (precision mode)
    float  diskReturningRad; // returning-radiation boost strength (precision)
    float  diskPrecisionTexture; // micro texture amplitude (precision)
    float  diskCloudCoverage; // clump covering fraction (precision clouds)
    float  diskCloudOpticalDepth; // reference LOS optical depth
    float  diskCloudPorosity; // empty-gap probability control
    float  diskCloudShadowStrength; // attenuation blend strength
    uint   diskReturnBounces; // returning-radiation bounce order (precision)
    uint   diskRTSteps; // volumetric RT march steps (0=adaptive)
    float  diskScatteringAlbedo; // scattering albedo for precision clouds
    uint   kerrChartMode; // 0=Boyer-Lindquist (legacy), 1=outgoing Cartesian Kerr-Schild thin surface
    uint   diskVolumeMode; // 0=off, 1=on
    uint   diskVolumeR;
    uint   diskVolumePhi;
    uint   diskVolumeZ;
    float  diskVolumeRNormMin;
    float  diskVolumeRNormMax;
    float  diskVolumeZNormMax;
    float  diskVolumeTauScale;
    uint   diskVolumeFormat; // 0=legacy, 1=derived GRMHD, 2=native HARM primitives
    uint   diskVolumeR0;
    uint   diskVolumePhi0;
    uint   diskVolumeZ0;
    uint   diskVolumeR1;
    uint   diskVolumePhi1;
    uint   diskVolumeZ1;
    float  diskNuObsHz;
    float  diskGrmhdDensityScale;
    float  diskGrmhdBScale;
    float  diskGrmhdEmissionScale;
    float  diskGrmhdAbsorptionScale;
    float  diskGrmhdVelScale;
    uint   diskGrmhdDebugView; // 0=off, 1..9=legacy maps, 10..19/23..25=state/transfer proxies
    uint   diskPolarizedRT; // 0=off, 1=approx Stokes transport
    float  diskPolarizationFrac; // intrinsic linear pol fraction at emission
    float  diskFaradayRotScale; // Q/U rotation scale
    float  diskFaradayConvScale; // U/V conversion scale
    uint   visibleMode; // 0=off, 1=visible-spectrum rendering
    uint   visibleSamples; // wavelength sample count for CIE integration
    uint   visibleTeffModel; // 0=parametric, 1=thin-disk, 2=NT, 3=GRMHD-hybrid
    uint   visiblePad0;
    float  visibleTeffT0;
    float  visibleTeffR0;
    float  visibleTeffP;
    float  visiblePhotosphereRhoThreshold;
    float  visibleBhMass;
    float  visibleMdot;
    float  visibleRIn;
    float  visibleKappa;
    uint   visibleEmissionModel; // 0=blackbody, 1=synchrotron-like powerlaw, 2=thermal+thin-tail hybrid
    float  visibleEmissionAlpha; // spectral slope for powerlaw model
    uint   rayBundleSSAA; // 0=off(single ray), 1=4x sub-pixel SSAA in kernel
    uint   rayBundleJacobian; // 0=off, 1=ray-differential magnification weighting
    float  rayBundleJacobianStrength; // multiplicative gain on Jacobian magnification
    float  rayBundleFootprintClamp; // symmetric clamp in log2-space around 1.0
    uint   coolAbsorptionMode; // 0=off, 1=enable cool gas/dust absorption
    float  coolDustToGas; // dust-to-gas mass ratio for cool phase
    float  coolDustKappaV; // dust opacity at 550nm [cm^2/g_dust]
    float  coolDustBeta; // opacity wavelength slope
    float  coolDustTSub; // dust sublimation temperature [K]
    float  coolDustTWidth; // sublimation transition width [K]
    float  coolGasKappa0; // cool gas opacity normalization [cm^2/g]
    float  coolGasNuSlope; // frequency slope for cool-gas opacity
    float  coolClumpStrength; // unresolved clumpiness boost strength
    float  visibleSynchScale; // code-unit scale for visible optically thin synchrotron diagnostic tail
    uint   thinPhotosphereEnabled; // 1=restrict visible thermal branch to a thin layer
    uint   thinRadialTaperEnabled; // 1=vary H/R from inner to outer value
    float  thinHOverRBase; // fallback thermal photosphere H/R
    float  thinHOverRInner; // inner-disk thermal photosphere H/R
    float  thinHOverROuter; // outer-disk thermal photosphere H/R
    float  thinWeightPowerEmission; // exponent for thermal j weighting
    float  thinWeightPowerAbsorption; // exponent for thermal alpha weighting
    uint   thinLimbLawMode;      // thin body limb law: 0 bolometric 0.5+0.75mu, 1 grey-Eddington monochromatic (was padding)
    uint   coronaLayerEnabled; // 1=limit visible thin/kappa branch to a broad corona layer
    float  coronaHOverR; // broad coronal emitting-layer H/R
    float  coronaWeightPower; // exponent for coronal j/a weighting
    uint   visibleThermalTransferMode; // 0=volume RT, 1=tau-surface photosphere approximation
    uint   grmhdBranchIsolationMode; // 0=off, 1=smooth, 2=cloud/skin, 3=body, 4=skin, 5=corona
    float  grmhdTransportAlphaScale; // scales transport alpha only; emissivity stays fixed
    float  grmhdSmoothEmissionScale; // smooth thermal continuum gain
    float  grmhdCloudEmissionScale; // structured thermal cloud gain
    uint   grmhdSmoothWeightMode; // 0=constant, 1=state, 2=body-source, 3=state+body-source, 4=plasma body+skin, 5=positive-emissive plasma, 6..9=hot-skin variants, 10..13=hybrid visible disk, 14..15=visible reference body + GRMHD skin
    float4 pcdSourceA; // x=densityExp, y=emissivityScale, z=opacityScale, w=seed
    float4 pcdSourceB; // x=structureScale, y=spiralAmp, z=spiralPitch, w=clumpContrast
    float4 pcdSourceC; // x=hotCrescent (KS volume: relief sigma), y=debugField, z=kappa_c, w=tau0*w
    // x=sample count (1=off), y=shutter span in diskFlowTime units, zw reserved.
    // Span maps physical shutter seconds through t_flow = t_phys * c / (sqrt(2) * rs),
    // matching the Keplerian phase convention used by the heating-field advection.
    float4 motionBlurParams;
    // Returning-radiation (disk self-irradiation) temperature enhancement E(r):
    // 16-sample lookup, log-r spaced over [returnRadRInM, rOut], computed on the
    // CPU by the experimental Carter-separated Kerr transfer.
    // T_tot = T_NT * E(r).
    uint   returnRadEnabled;
    float  returnRadRInM;       // LUT inner radius (meters)
    float  returnRadInvLogSpan; // 1 / ln(rOut/rIn)
    uint   mriEddyPhysicsVersion; // 1 = mri-eddy v1, 2 = calibrated v2, 3 = radiation table v1 on the KS volume (was padding)
    float4 returnRadLut0; // E samples 0..3
    float4 returnRadLut1; // E samples 4..7
    float4 returnRadLut2; // E samples 8..11
    float4 returnRadLut3; // E samples 12..15
};

// Versioned single-observation-event physical observer.  Kept in a separate
// buffer (index 4) so source/presentation Params retain their stable ABI.
// All coordinate vectors use BL order (t,r,theta,phi), G=c=M=1.
struct ObserverStateV1 {
    uint4  header;       // version, byteSize, mode, flags
    float4 eventBL;      // t/M, r/M, theta, phi
    float4 uBL;          // normalized future u^mu
    float4 eRightBL;     // right-handed rest tetrad
    float4 eUpBL;
    float4 eBackBL;
    float4 scales;       // M_BH/M_sun, chi, r_g m, t_g s
    float4 diagnostics;  // tau/M, |u.u+1|, beta^2, handedness
};

// Audited GRMHD code-unit scale bridge.  This remains separate from Params and
// arrives at trace-kernel buffer 5.  It converts density/composition and the
// coordinate segment measure only; the current empirical synchrotron jNorm,
// electron distribution, and Faraday prescriptions are not promoted by it.
struct GRMHDPhysicalUnitsV1 {
    uint4  header;          // version, byteSize, flags, provenanceKind
    float4 scales0;         // r_g m, t_g s, rho0 g cm^-3, B0 gauss
    float4 scales1;         // ne0, M/M_sun; Mdot lanes exact-zero on direct basis
    float4 inputs;          // mu_e, mdot_code, eta, X; mdot_code/eta zero if direct
    uint4  provenanceHash0; // SHA-256(metadata bytes), big-endian words 0...3
    uint4  provenanceHash1; // SHA-256(metadata bytes), big-endian words 4...7
};

// Hash-bound native FMKS grid for diskVolumeFormat=2.  This remains a
// separate 128-byte buffer at index 8 so Params and physicalUnitsV1 retain
// their stable ABIs.  Textures are C-order HARM arrays exposed as
// width=x3, height=x2, depth=x1.
struct GRMHDNativeGridV1 {
    uint4  header;      // version, byteSize, flags, provenanceKind
    uint4  layout;      // n1, n2, n3, primitiveOrderVersion
    float4 gridStart;   // startx1, startx2, startx3, sourceSpin
    float4 gridStep;    // dx1, dx2, dx3, rToRs
    float4 fmks;        // hslope, mksSmooth, polyAlpha, polyXt
    float4 closure;     // gammaFluid, Rlow, Rhigh, betaCritical
    float4 constants;   // gammaElectron, gammaIon, mp/me, polyNorm
    float4 support;     // x1 center min/max, x2 center min/max
};

constant uint GRMHDPhysicalUnitsV1Version = 1u;
constant uint GRMHDPhysicalUnitsV1ByteSize = 96u;
constant uint GRMHDUnitsFlagValid = 1u << 0;
constant uint GRMHDUnitsFlagCalibrated = 1u << 1;
constant uint GRMHDUnitsFlagVolumeSHA256Verified = 1u << 2;
constant uint GRMHDUnitsFlagMetadataPathBound = 1u << 3;
constant uint GRMHDUnitsFlagDiagnosticOnly = 1u << 5;
constant uint GRMHDUnitsFlagScaleBridgeConsumed = 1u << 6;
// Node-wise primitive closure only. Runtime samples already-derived beta/B.
constant uint GRMHDUnitsFlagExactPrimitiveVectors = 1u << 7;
constant uint GRMHDUnitsFlagNormalizationMdotDerived = 1u << 8;
constant uint GRMHDUnitsFlagNormalizationDirectRho0 = 1u << 9;
constant uint GRMHDUnitsFlagNormalizationDirectMUnit = 1u << 10;
constant uint GRMHDUnitsFlagRuntimeNativePrimitives = 1u << 11;
constant uint GRMHDUnitsNormalizationBasisMask =
    GRMHDUnitsFlagNormalizationMdotDerived |
    GRMHDUnitsFlagNormalizationDirectRho0 |
    GRMHDUnitsFlagNormalizationDirectMUnit;
constant uint GRMHDUnitsProvenanceMetadataAndVolumeSHA256 = 1u;

constant uint GRMHDNativeGridV1Version = 1u;
constant uint GRMHDNativeGridV1ByteSize = 128u;
constant uint GRMHDNativeFlagValid = 1u << 0;
constant uint GRMHDNativeFlagFMKS = 1u << 1;
constant uint GRMHDNativeFlagSphericalKS = 1u << 2;
constant uint GRMHDNativeFlagUniformSingleLevel = 1u << 3;
constant uint GRMHDNativeFlagPeriodicX3 = 1u << 4;
constant uint GRMHDNativeFlagFastLight = 1u << 5;
constant uint GRMHDNativeFlagPrimitiveFirstClosure = 1u << 6;
constant uint GRMHDNativeFlagMetadataSHA256Bound = 1u << 7;
constant uint GRMHDNativeRequiredFlags =
    GRMHDNativeFlagValid |
    GRMHDNativeFlagFMKS |
    GRMHDNativeFlagSphericalKS |
    GRMHDNativeFlagUniformSingleLevel |
    GRMHDNativeFlagPeriodicX3 |
    GRMHDNativeFlagFastLight |
    GRMHDNativeFlagPrimitiveFirstClosure |
    GRMHDNativeFlagMetadataSHA256Bound;

static inline bool grmhd_physical_units_calibration_claimed(
    constant GRMHDPhysicalUnitsV1& U)
{
    return (U.header.z & GRMHDUnitsFlagCalibrated) != 0u;
}

static inline bool grmhd_physical_units_basis_scalars_valid(
    constant GRMHDPhysicalUnitsV1& U)
{
    uint basis = U.header.z & GRMHDUnitsNormalizationBasisMask;
    bool common = all(isfinite(U.scales0)) && all(U.scales0 > float4(0.0)) &&
                  all(isfinite(U.scales1)) && U.scales1.x > 0.0 && U.scales1.y > 0.0 &&
                  all(isfinite(U.inputs)) && U.inputs.x > 0.0 &&
                  U.inputs.w >= 0.0 && U.inputs.w <= 1.0;
    if (!common) return false;
    if (basis == GRMHDUnitsFlagNormalizationMdotDerived) {
        return U.scales1.z > 0.0 && U.scales1.w > 0.0 &&
               U.inputs.y > 0.0 && U.inputs.z > 0.0 && U.inputs.z < 1.0;
    }
    if (basis == GRMHDUnitsFlagNormalizationDirectRho0 ||
        basis == GRMHDUnitsFlagNormalizationDirectMUnit) {
        // Unavailable quantities have an exact-zero representation.  Tiny
        // positive sentinels would falsely turn absence into a physical claim.
        return U.scales1.z == 0.0 && U.scales1.w == 0.0 &&
               U.inputs.y == 0.0 && U.inputs.z == 0.0;
    }
    return false; // zero, multiple, or unknown basis bits fail closed
}

static inline bool grmhd_physical_units_calibrated(constant GRMHDPhysicalUnitsV1& U) {
    const uint required = GRMHDUnitsFlagValid |
                          GRMHDUnitsFlagCalibrated |
                          GRMHDUnitsFlagVolumeSHA256Verified |
                          GRMHDUnitsFlagMetadataPathBound |
                          GRMHDUnitsFlagDiagnosticOnly |
                          GRMHDUnitsFlagScaleBridgeConsumed;
    bool hashPresent = any(U.provenanceHash0 != uint4(0u)) ||
                       any(U.provenanceHash1 != uint4(0u));
    return U.header.x == GRMHDPhysicalUnitsV1Version &&
           U.header.y == GRMHDPhysicalUnitsV1ByteSize &&
           (U.header.z & required) == required &&
           U.header.w == GRMHDUnitsProvenanceMetadataAndVolumeSHA256 &&
           grmhd_physical_units_basis_scalars_valid(U) && hashPresent;
}

static inline bool grmhd_exact_primitive_vectors(constant GRMHDPhysicalUnitsV1& U) {
    return grmhd_physical_units_calibrated(U) &&
           (U.header.z & GRMHDUnitsFlagExactPrimitiveVectors) != 0u;
}

static inline bool grmhd_runtime_native_primitives(
    constant GRMHDPhysicalUnitsV1& U,
    constant GRMHDNativeGridV1& N)
{
    bool derivedFlag =
        (U.header.z & GRMHDUnitsFlagExactPrimitiveVectors) != 0u;
    bool nativeFlag =
        (U.header.z & GRMHDUnitsFlagRuntimeNativePrimitives) != 0u;
    return grmhd_physical_units_calibrated(U) && nativeFlag && !derivedFlag &&
           N.header.x == GRMHDNativeGridV1Version &&
           N.header.y == GRMHDNativeGridV1ByteSize &&
           (N.header.z & GRMHDNativeRequiredFlags) == GRMHDNativeRequiredFlags &&
           N.header.w == GRMHDUnitsProvenanceMetadataAndVolumeSHA256 &&
           N.layout.x >= 2u && N.layout.y >= 2u && N.layout.z >= 4u &&
           N.layout.w == 1u &&
           all(isfinite(N.gridStart)) && all(isfinite(N.gridStep)) &&
           all(isfinite(N.fmks)) && all(isfinite(N.closure)) &&
           all(isfinite(N.constants)) && all(isfinite(N.support)) &&
           all(N.gridStep.xyz > float3(0.0)) && N.gridStep.w > 0.0 &&
           N.support.y > N.support.x && N.support.w > N.support.z &&
           N.fmks.x > 0.0 && N.fmks.x <= 1.0 && N.fmks.y >= 0.0 &&
           N.fmks.z >= 2.0 && N.fmks.w > 0.0 &&
           N.closure.x > 1.0 && N.closure.x <= 2.0 &&
           all(N.closure.yzw > float3(0.0)) &&
           all(N.constants.xyz > float3(0.0)) && N.constants.w > 0.0;
}

static inline float grmhd_density_cgs_from_code(float rhoCode,
                                                constant GRMHDPhysicalUnitsV1& U) {
    // The legacy multiplier is retained only for explicitly uncalibrated
    // diagnostic rendering.  A strict calibrated payload always uses rho0.
    bool calibrated = grmhd_physical_units_calibrated(U);
    if (grmhd_physical_units_calibration_claimed(U) && !calibrated) return 0.0;
    float rhoScale = calibrated ? U.scales0.z : 1.0e8;
    return max(rhoCode, 0.0) * rhoScale;
}

static inline float grmhd_segment_length_m(float coordinateLengthRg,
                                           float legacyLengthM,
                                           constant GRMHDPhysicalUnitsV1& U) {
    bool calibrated = grmhd_physical_units_calibrated(U);
    if (grmhd_physical_units_calibration_claimed(U) && !calibrated) return 0.0;
    return calibrated ? max(coordinateLengthRg, 0.0) * U.scales0.x
                      : max(legacyLengthM, 0.0);
}

constant uint ObserverStateV1Version = 1u;
constant uint ObserverStateV1ByteSize = 128u;
constant uint ObserverFlagValid = 1u << 0;
constant uint ObserverFlagBoyerLindquist = 1u << 1;
constant uint ObserverFlagLegacyDefault = 1u << 2;
constant uint ObserverFlagExactAxisLimit = 1u << 3;
constant uint ObserverFlagRayDiagnostic = 1u << 5;
constant uint ObserverFlagSchwarzschildInvariantDiagnostic = 1u << 6;
constant uint ObserverModeStatic = 1u;
constant uint ObserverModeZAMO = 2u;

static inline bool observer_state_v1_valid(ObserverStateV1 O) {
    return O.header.x == ObserverStateV1Version &&
           O.header.y == ObserverStateV1ByteSize &&
           (O.header.w & (ObserverFlagValid | ObserverFlagBoyerLindquist)) ==
               (ObserverFlagValid | ObserverFlagBoyerLindquist) &&
           all(isfinite(O.eventBL)) && all(isfinite(O.uBL)) &&
           all(isfinite(O.eRightBL)) && all(isfinite(O.eUpBL)) &&
           all(isfinite(O.eBackBL)) && all(isfinite(O.scales)) &&
           all(isfinite(O.diagnostics)) && O.scales.x > 0.0 &&
           O.scales.z > 0.0 && O.scales.w > 0.0 && O.uBL.x > 0.0;
}


struct CollisionInfo {
    uint   hit;          // 0 or 1
    float  ct;           // c * t
    float  T;            // disk temperature
    uint   terminalStatus; // RayTerminalStatus*, stable ABI values below
    float4 v_disk;       // x/y/z used, w padding
    float4 direct_world; // x/y/z used, w padding
    float  noise;        // 1단계는 0으로
    float  emit_r_norm;  // r / rs at sampled emission point
    float  emit_phi;     // atan2(y, x) in world disk plane
    float  emit_z_norm;  // z / rs at sampled emission point
};

// Stable terminal classification ABI. Do not renumber: collision files and
// float diagnostics expose these values to host-side validators.
constant uint RayTerminalStatusUnset          = 0u;
constant uint RayTerminalStatusDiskHit        = 1u;
constant uint RayTerminalStatusHorizonCapture = 2u;
constant uint RayTerminalStatusOuterEscape    = 3u;
constant uint RayTerminalStatusInvalidState   = 4u;
constant uint RayTerminalStatusStepLimit      = 5u;
constant uint RayTerminalStatusAdaptiveRejectLimit = 6u;

// Lite collision payload for linear32 path (2xfloat4 = 32 bytes).
// Keeps only fields required by non-debug/non-visible compose in legacy disk modes.
struct CollisionLite32 {
    float4 vDiskXYZ_T;      // {v_disk.x, v_disk.y, v_disk.z, T}
    // w = 1 for disk hit, otherwise -RayTerminalStatus*. This preserves
    // terminal classification through the compact payload without changing
    // its 32-byte stride.
    float4 noise_dirOct_hit; // {noise, dirOct.x, dirOct.y, hit/status}
};

static inline float3 conv(float r, float theta, float phi) {
    return float3(r * sin(theta) * cos(phi),
                  r * sin(theta) * sin(phi),
                  r * cos(theta));
}

// Exact Kerr a=0 is evolved in the regular Schwarzschild chart. Any code that
// interprets the geodesic state (not only the top-level tracer) must use this
// same predicate, because Schwarzschild carries the reduced outgoing-EF
// canonical state while non-zero-spin Kerr carries the full Boyer-Lindquist
// canonical q_r/q_theta state plus the conserved covariant q_t/q_phi pair.
static inline bool metric_uses_schwarzschild_chart(constant Params& P) {
    return FC_METRIC == 0 || (FC_METRIC != 0 && P.spin == 0.0f);
}

// Reduced first-order Schwarzschild null Hamiltonian in the unique plane
// through the black-hole centre, the observer, and one camera ray.  All
// coordinates are in geometrized M=GM/c^2 units and all canonical momenta are
// divided by the physical future photon's conserved E=-k_t=q_t.  Spherical
// symmetry makes theta=pi/2 an exact coordinate choice in this per-ray plane;
// it is therefore absent from the state rather than numerically projected.
// --h is a dimensionless affine step: h = Delta lambda / M.
//
// For the past-directed integration tangent q=-k,
//
// Use the outgoing Eddington-Finkelstein retarded coordinate
// u=t-r_* (r_*=r+2 ln(r/2-1)).  This chart is regular for the past-directed,
// inward q branch traced from the observer to a future-photon source:
//
//   q_u/E = +1,  q_phi/E = ell_q = const,
//   2H/E^2 = -2 p_r + w p_r^2 + ell_q^2/r^2 = 0,
//   w = 1 - 2/r.
//
// E and ell_q are supplied constants, not evolved variables.  Consequently
// the production path cannot silently repair invariant drift by re-solving a
// momentum component after a step.  Local error and the normalized null
// residual are diagnostics/rejection criteria only.
struct SchwarzschildState {
    float u;
    float r;
    float phi;
    float pr;
};

struct SchwarzschildDeriv {
    float u;
    float r;
    float phi;
    float pr;
};

static inline SchwarzschildState schwarzschild_state_add(SchwarzschildState s,
                                                          SchwarzschildDeriv k,
                                                          float scale) {
    SchwarzschildState out;
    out.u = s.u + scale * k.u;
    out.r = s.r + scale * k.r;
    out.phi = s.phi + scale * k.phi;
    out.pr = s.pr + scale * k.pr;
    return out;
}

static inline bool schwarzschild_hamiltonian_state_finite(thread const SchwarzschildState& s) {
    return isfinite(s.u) && isfinite(s.r) && isfinite(s.phi) && isfinite(s.pr);
}

static inline bool schwarzschild_rhs_hamiltonian(SchwarzschildState s,
                                                  float backwardQPhiOverE,
                                                  thread SchwarzschildDeriv& dy,
                                                  thread float& normalizedNullResidual) {
    if (!schwarzschild_hamiltonian_state_finite(s) || !(s.r > 1.0e-5)) {
        return false;
    }
    float r = s.r;
    float invR = 1.0 / r;
    float invR2 = invR * invR;
    float w = 1.0 - 2.0 * invR;
    if (!isfinite(w)) return false;

    float ell = backwardQPhiOverE;
    float ell2 = ell * ell;
    float pr2 = s.pr * s.pr;
    float dwDr = 2.0 * invR2;

    dy.u = -s.pr;
    dy.r = -1.0 + w * s.pr;
    dy.phi = ell * invR2;
    dy.pr = -0.5 * dwDr * pr2 + ell2 * invR2 * invR;

    float termT = -2.0 * s.pr;
    float termR = w * pr2;
    float termPhi = ell2 * invR2;
    float nullResidual = termT + termR + termPhi;
    float nullScale = max(abs(termT) + abs(termR) + abs(termPhi), 1.0);
    normalizedNullResidual = nullResidual / nullScale;
    return isfinite(normalizedNullResidual) &&
           isfinite(dy.u) && isfinite(dy.r) && isfinite(dy.phi) && isfinite(dy.pr);
}

static inline bool schwarzschild_init_backward_hamiltonian(float r0Meters,
                                                            float3 backwardRayPlaneDir,
                                                            constant Params& P,
                                                            thread SchwarzschildState& state,
                                                            thread float& backwardQPhiOverE,
                                                            thread float& affineScale,
                                                            thread float& initialNullResidual) {
    float massLen = 0.5 * P.rs;
    float r0 = r0Meters / max(massLen, 1.0e-12);
    float3 n = backwardRayPlaneDir;
    float nLen = length(n.xy);
    if (!(r0 > 2.0 * (1.0 + P.eps)) || !(nLen > 1.0e-8) ||
        !all(isfinite(n)) || abs(n.z) > 2.0e-4) return false;
    n.xy /= nLen;
    float w0 = 1.0 - 2.0 / r0;
    if (!(w0 > 1.0e-7)) return false;

    affineScale = sqrt(w0);
    backwardQPhiOverE = r0 * n.y / affineScale;
    float rStar0 = r0 + 2.0 * log(max(0.5 * r0 - 1.0, 1.0e-12));
    state.u = -rStar0;
    state.r = r0;
    state.phi = 0.0;
    // p_r^(u)=p_r^(t)+q_t/w=(n_r+1)/w.  Use the algebraically
    // equivalent form near n_r=-1 to avoid subtractive cancellation.
    float onePlusNr = (n.x < 0.0)
        ? (n.y * n.y) / max(1.0 - n.x, 1.0e-8)
        : (1.0 + n.x);
    state.pr = onePlusNr / w0;

    SchwarzschildDeriv initialDy;
    if (!schwarzschild_rhs_hamiltonian(state, backwardQPhiOverE, initialDy,
                                       initialNullResidual)) return false;
    return abs(initialNullResidual) <= 2.0e-5 && affineScale > 0.0 &&
           isfinite(backwardQPhiOverE) && isfinite(affineScale);
}

static inline float schwarzschild_hamiltonian_bl_time_m(thread const SchwarzschildState& state) {
    float rStar = state.r + 2.0 * log(max(0.5 * state.r - 1.0, 1.0e-12));
    return state.u + rStar;
}

static inline float4 schwarzschild_hamiltonian_position_si(thread const SchwarzschildState& state,
                                                            constant Params& P) {
    float massLen = 0.5 * P.rs;
    return float4(schwarzschild_hamiltonian_bl_time_m(state) * massLen / max(P.c, 1.0e-12),
                  state.r * massLen,
                  0.5 * M_PI,
                  state.phi);
}

static inline bool schwarzschild_hamiltonian_backward_q_si(thread const SchwarzschildState& state,
                                                            float backwardQPhiOverE,
                                                            float affineScale,
                                                            constant Params& P,
                                                            thread float4& qOut,
                                                            thread float& normalizedNullResidual) {
    SchwarzschildDeriv dy;
    if (!schwarzschild_rhs_hamiltonian(state, backwardQPhiOverE, dy,
                                       normalizedNullResidual)) return false;
    float massLen = 0.5 * P.rs;
    float w = 1.0 - 2.0 / max(state.r, 1.0e-6);
    if (!(abs(w) > 1.0e-8)) return false;
    float qT = -1.0 / w;
    qOut = float4(affineScale * qT,
                  affineScale * P.c * dy.r,
                  0.0,
                  affineScale * P.c * dy.phi / max(massLen, 1.0e-12));
    return all(isfinite(qOut));
}

static inline float3 schwarzschild_hamiltonian_world_pos(thread const SchwarzschildState& state,
                                                          float3 rayPlaneX,
                                                          float3 rayPlaneY,
                                                          constant Params& P) {
    float radius = state.r * (0.5 * P.rs);
    return radius * (cos(state.phi) * rayPlaneX + sin(state.phi) * rayPlaneY);
}

// Dormand-Prince 5(4) trial for the reduced Hamiltonian.  No state component
// is projected onto H=0 after the trial; the embedded error and independently
// evaluated null residual are returned to the caller for fail-closed control.
// Dormand-Prince 5(4) core.  delta5 is the full 5th-order increment
// h * sum(a7j k_j), kept unrounded by the state so a caller can accumulate it
// with compensation; y5 = s + delta5 is the plain (rounded) trial.
static inline bool schwarzschild_dp45_core(SchwarzschildState s,
                                           float h,
                                           float backwardQPhiOverE,
                                           thread SchwarzschildDeriv& delta5,
                                           thread SchwarzschildState& y5,
                                           thread float& errNorm,
                                           thread float& normalizedNullResidualOut) {
    const float a21 = 1.0 / 5.0;
    const float a31 = 3.0 / 40.0, a32 = 9.0 / 40.0;
    const float a41 = 44.0 / 45.0, a42 = -56.0 / 15.0, a43 = 32.0 / 9.0;
    const float a51 = 19372.0 / 6561.0, a52 = -25360.0 / 2187.0, a53 = 64448.0 / 6561.0, a54 = -212.0 / 729.0;
    const float a61 = 9017.0 / 3168.0, a62 = -355.0 / 33.0, a63 = 46732.0 / 5247.0, a64 = 49.0 / 176.0, a65 = -5103.0 / 18656.0;
    const float a71 = 35.0 / 384.0, a73 = 500.0 / 1113.0, a74 = 125.0 / 192.0, a75 = -2187.0 / 6784.0, a76 = 11.0 / 84.0;
    const float b1 = 5179.0 / 57600.0, b3 = 7571.0 / 16695.0, b4 = 393.0 / 640.0;
    const float b5 = -92097.0 / 339200.0, b6 = 187.0 / 2100.0, b7 = 1.0 / 40.0;

    SchwarzschildDeriv k1, k2, k3, k4, k5, k6, k7;
    float nr = 0.0;
    if (!schwarzschild_rhs_hamiltonian(s, backwardQPhiOverE, k1, nr)) return false;
    SchwarzschildState s2 = schwarzschild_state_add(s, k1, h * a21);
    if (!schwarzschild_rhs_hamiltonian(s2, backwardQPhiOverE, k2, nr)) return false;

    SchwarzschildState s3 = s;
    s3.u += h * (a31 * k1.u + a32 * k2.u);
    s3.r += h * (a31 * k1.r + a32 * k2.r);
    s3.phi += h * (a31 * k1.phi + a32 * k2.phi);
    s3.pr += h * (a31 * k1.pr + a32 * k2.pr);
    if (!schwarzschild_rhs_hamiltonian(s3, backwardQPhiOverE, k3, nr)) return false;

    SchwarzschildState s4 = s;
    s4.u += h * (a41 * k1.u + a42 * k2.u + a43 * k3.u);
    s4.r += h * (a41 * k1.r + a42 * k2.r + a43 * k3.r);
    s4.phi += h * (a41 * k1.phi + a42 * k2.phi + a43 * k3.phi);
    s4.pr += h * (a41 * k1.pr + a42 * k2.pr + a43 * k3.pr);
    if (!schwarzschild_rhs_hamiltonian(s4, backwardQPhiOverE, k4, nr)) return false;

    SchwarzschildState s5 = s;
    s5.u += h * (a51 * k1.u + a52 * k2.u + a53 * k3.u + a54 * k4.u);
    s5.r += h * (a51 * k1.r + a52 * k2.r + a53 * k3.r + a54 * k4.r);
    s5.phi += h * (a51 * k1.phi + a52 * k2.phi + a53 * k3.phi + a54 * k4.phi);
    s5.pr += h * (a51 * k1.pr + a52 * k2.pr + a53 * k3.pr + a54 * k4.pr);
    if (!schwarzschild_rhs_hamiltonian(s5, backwardQPhiOverE, k5, nr)) return false;

    SchwarzschildState s6 = s;
    s6.u += h * (a61 * k1.u + a62 * k2.u + a63 * k3.u + a64 * k4.u + a65 * k5.u);
    s6.r += h * (a61 * k1.r + a62 * k2.r + a63 * k3.r + a64 * k4.r + a65 * k5.r);
    s6.phi += h * (a61 * k1.phi + a62 * k2.phi + a63 * k3.phi + a64 * k4.phi + a65 * k5.phi);
    s6.pr += h * (a61 * k1.pr + a62 * k2.pr + a63 * k3.pr + a64 * k4.pr + a65 * k5.pr);
    if (!schwarzschild_rhs_hamiltonian(s6, backwardQPhiOverE, k6, nr)) return false;

    delta5.u = h * (a71 * k1.u + a73 * k3.u + a74 * k4.u + a75 * k5.u + a76 * k6.u);
    delta5.r = h * (a71 * k1.r + a73 * k3.r + a74 * k4.r + a75 * k5.r + a76 * k6.r);
    delta5.phi = h * (a71 * k1.phi + a73 * k3.phi + a74 * k4.phi + a75 * k5.phi + a76 * k6.phi);
    delta5.pr = h * (a71 * k1.pr + a73 * k3.pr + a74 * k4.pr + a75 * k5.pr + a76 * k6.pr);
    y5 = s;
    y5.u += delta5.u;
    y5.r += delta5.r;
    y5.phi += delta5.phi;
    y5.pr += delta5.pr;
    if (!schwarzschild_rhs_hamiltonian(y5, backwardQPhiOverE, k7,
                                       normalizedNullResidualOut)) return false;

    SchwarzschildState y4 = s;
    y4.u += h * (b1 * k1.u + b3 * k3.u + b4 * k4.u + b5 * k5.u + b6 * k6.u + b7 * k7.u);
    y4.r += h * (b1 * k1.r + b3 * k3.r + b4 * k4.r + b5 * k5.r + b6 * k6.r + b7 * k7.r);
    y4.phi += h * (b1 * k1.phi + b3 * k3.phi + b4 * k4.phi + b5 * k5.phi + b6 * k6.phi + b7 * k7.phi);
    y4.pr += h * (b1 * k1.pr + b3 * k3.pr + b4 * k4.pr + b5 * k5.pr + b6 * k6.pr + b7 * k7.pr);

    float eU = abs(y5.u - y4.u) / max(1.0, max(abs(s.u), abs(y5.u)));
    float eR = abs(y5.r - y4.r) / max(1.0, max(abs(s.r), abs(y5.r)));
    float ePhi = abs(y5.phi - y4.phi) / max(1.0, max(abs(s.phi), abs(y5.phi)));
    float ePr = abs(y5.pr - y4.pr) / max(1.0, max(abs(s.pr), abs(y5.pr)));
    errNorm = max(max(eU, eR), max(ePhi, ePr));
    return isfinite(errNorm) && schwarzschild_hamiltonian_state_finite(y5);
}

static inline bool schwarzschild_dp45_trial(SchwarzschildState s,
                                             float h,
                                             float backwardQPhiOverE,
                                             thread SchwarzschildState& outState,
                                             thread float& errNorm,
                                             thread float& normalizedNullResidualOut) {
    SchwarzschildDeriv delta5;
    SchwarzschildState y5;
    if (!schwarzschild_dp45_core(s, h, backwardQPhiOverE, delta5, y5,
                                 errNorm, normalizedNullResidualOut)) return false;
    outState = y5;
    return true;
}

// Same step with Kahan-compensated accumulation of the state.  comp is the
// low-order part lost when the previous accepted increment was added to s;
// outComp is the part lost now.  In binary32 the plain sum drops up to half
// an ulp of r per step (ulp(240) = 1.5e-5 M), and a backward ray to r ~ 300 M
// takes thousands of accepted steps, so the drift reaches 1e-2 M (H-P3 v4).
// Requires MTL_FAST_MATH = NO (Release), which keeps the compensation exact.
// comp = 0 reproduces schwarzschild_dp45_trial.
static inline bool schwarzschild_dp45_trial_compensated(SchwarzschildState s,
                                                         SchwarzschildDeriv comp,
                                                         float h,
                                                         float backwardQPhiOverE,
                                                         thread SchwarzschildState& outState,
                                                         thread SchwarzschildDeriv& outComp,
                                                         thread float& errNorm,
                                                         thread float& normalizedNullResidualOut) {
    SchwarzschildDeriv delta5;
    SchwarzschildState y5;
    if (!schwarzschild_dp45_core(s, h, backwardQPhiOverE, delta5, y5,
                                 errNorm, normalizedNullResidualOut)) return false;
    float yu = delta5.u - comp.u;
    float yr = delta5.r - comp.r;
    float yphi = delta5.phi - comp.phi;
    float ypr = delta5.pr - comp.pr;
    SchwarzschildState t;
    t.u = s.u + yu;
    t.r = s.r + yr;
    t.phi = s.phi + yphi;
    t.pr = s.pr + ypr;
    if (!schwarzschild_hamiltonian_state_finite(t)) return false;
    outComp.u = (t.u - s.u) - yu;
    outComp.r = (t.r - s.r) - yr;
    outComp.phi = (t.phi - s.phi) - yphi;
    outComp.pr = (t.pr - s.pr) - ypr;
    outState = t;
    return true;
}

struct KerrState {
    // Coordinates and canonical radial/polar momenta of the past-directed
    // backward tangent q=-k. pr and ptheta use the same affine normalization
    // as KerrRayConstants. Production uses q/(q.u_obs), while the frozen
    // Phase-1 reference adapter retains E_infinity normalization.
    float t;
    float r;
    float theta;
    float phi;
    float pr;
    float ptheta;
};

// Internal conserved covariant components for a Kerr backward ray.  The
// Phase-1 reference adapter below keeps the legacy E-infinity normalization:
//
//   q_t = +1, q_phi = -L_z/E,
//   qObs = (q.u_obs)/E, qObsOverZamo = qObs/qObs_ZAMO.
//
// Production launch uses the regular observer-frequency chart
// q_hat=q/(q.u_obs), for which qObs=1 and qT may be positive, zero, or
// negative. Keeping the four contractions together prevents downstream
// transfer helpers from reconstructing the singular Lz/E ratio.
struct KerrRayConstants {
    float qT;
    float qPhi;
    float qObs;
    float qObsOverZamo;
};

static inline KerrRayConstants kerr_ray_constants_phase1_adapter(
    float photonLzOverE,
    float observerEnergyOverE,
    float observerEnergyRatio)
{
    return {1.0, -photonLzOverE, observerEnergyOverE, observerEnergyRatio};
}

static inline KerrRayConstants kerr_ray_constants_observer_adapter(
    float qT,
    float qPhi,
    float qObsOverZamo)
{
    return {qT, qPhi, 1.0, qObsOverZamo};
}

// Phase-1 compatibility projection used by the exact-operation Carter branch
// and by legacy diagnostic/reference schemas whose public field is still named
// Lz/E. It must never enter a physical q.u contraction or geodesic RHS;
// production physics consumes qT and qPhi independently.
static inline float kerr_phase1_legacy_photon_lz_over_e(
    KerrRayConstants rayConstants) {
    return -rayConstants.qPhi;
}

static inline bool kerr_ray_constants_finite(KerrRayConstants rayConstants) {
    return isfinite(rayConstants.qT) && isfinite(rayConstants.qPhi) &&
           isfinite(rayConstants.qObs) && isfinite(rayConstants.qObsOverZamo);
}

struct KerrDeriv {
    float t;
    float r;
    float theta;
    float phi;
    float pr;
    float ptheta;
};

struct KerrInvMetric {
    float gtt;
    float gtphi;
    float gphiphi;
    float grr;
    float gthetatheta;
};

struct KerrCovMetric {
    float gtt;
    float gtphi;
    float gphiphi;
    float grr;
    float gthetatheta;
    float sigma;
    float delta;
    float A;
};

static inline KerrState kerr_state_add(KerrState s, KerrDeriv k, float scale) {
    KerrState out;
    out.t = s.t + scale * k.t;
    out.r = s.r + scale * k.r;
    out.theta = s.theta + scale * k.theta;
    out.phi = s.phi + scale * k.phi;
    out.pr = s.pr + scale * k.pr;
    out.ptheta = s.ptheta + scale * k.ptheta;
    return out;
}

// Error-free transforms used by the safe-precise Metal configuration
// (MTL_FAST_MATH=NO). Kerr Delta is a sum of two products whose O(1) terms
// nearly cancel close to r_+; evaluating r*r - 2*r + a*a term-by-term loses
// percent-level accuracy for high spin before the Hamiltonian is formed.
static inline float kerr_compensated_product_sum(float x,
                                                  float y,
                                                  float u,
                                                  float v) {
    float p = x * y;
    float pError = fma(x, y, -p);
    float q = u * v;
    float qError = fma(u, v, -q);
    float sum = p + q;
    float qVirtual = sum - p;
    float sumError = (p - (sum - qVirtual)) + (q - qVirtual);
    return sum + ((pError + qError) + sumError);
}

// Validation-first Cartesian ingoing Kerr-Schild Hamiltonian primitives.
//
// Coordinates use X=(T,x,y,z), canonical covariant momentum
// P=(p_T,p_x,p_y,p_z), signature (-,+,+,+), and G=c=1.  The Kerr parameter
// a and mass M have the same length unit as x/y/z.  With
//
//   l_mu = (1, (r*x+a*y)/(r^2+a^2),
//              (r*y-a*x)/(r^2+a^2), z/r),
//   g_mn = eta_mn + f l_m l_n,
//   f    = 2 M r^3 / (r^4+a^2 z^2),
//
// these are the horizon-penetrating ingoing Kerr-Schild coordinates used by
// KS-GEO-1.  They are deliberately not wired into the production integrator
// yet.  In particular, this layer does not choose or alter the sign of p_T,
// floor Delta (which does not occur in this chart), clamp a polar angle, or
// project a trial state back onto H=0.
struct KerrKSCartState {
    float4 X;
    float4 P;
};
typedef KerrKSCartState KerrKSCartesianState;

struct KerrKSCartGeometry {
    float r;
    float f;
    float radiusSquared;
    float radialDiscriminant;
    float3 n;
    float3 dr;
    float3 df;
    // dnD{x,y,z}.j = partial_{x,y,z} n_j.  The two equatorial
    // components below are evaluated with the literal quotient rule.
    float3 dnDx;
    float3 dnDy;
    float3 dnDz;
};

struct KerrKSCartMetric {
    float4 cov0;
    float4 cov1;
    float4 cov2;
    float4 cov3;
    float4 inv0;
    float4 inv1;
    float4 inv2;
    float4 inv3;
};

struct KerrKSCartRHS {
    float4 dX;
    float4 dP;
    float twoH;
    float lDotP;
};

static inline KerrKSCartState kerr_ks_cart_state(float4 X, float4 P) {
    KerrKSCartState state;
    state.X = X;
    state.P = P;
    return state;
}

// Error-compensated addition for the radius quartic coefficient
// B=x^2+y^2+z^2-a^2.  The stable positive-root branch below is the important
// second half of avoiding catastrophic cancellation inside the Kerr ring's
// cylindrical radius.
static inline float kerr_ks_compensated_add(float x, float y) {
    float sum = x + y;
    float virtualY = sum - x;
    float error = (x - (sum - virtualY)) + (y - virtualY);
    return sum + error;
}

static inline float kerr_ks_radius_quartic_b(float3 xyz, float a) {
    float xy2 = kerr_compensated_product_sum(xyz.x, xyz.x,
                                             xyz.y, xyz.y);
    float z2MinusA2 = kerr_compensated_product_sum(xyz.z, xyz.z,
                                                   -a, a);
    return kerr_ks_compensated_add(xy2, z2MinusA2);
}

// Solve u=r^2 from u^2-Bu-a^2 z^2=0.  For B<0 the naive
// (B+sqrt(B^2+4a^2z^2))/2 loses every useful bit; the product-of-roots form
// is used instead.  The scaled hypot evaluation also avoids needless
// overflow in the discriminant.  The r=0 ring/disk branch fails closed -- it
// is not moved by an epsilon floor.
static inline bool kerr_ks_cartesian_radius(float3 xyz,
                                             float a,
                                             thread float& r,
                                             thread float& radiusSquared,
                                             thread float& radialDiscriminant) {
    if (!all(isfinite(xyz)) || !isfinite(a)) return false;

    float B = kerr_ks_radius_quartic_b(xyz, a);
    float twoAZ = 2.0 * a * xyz.z;
    float scale = max(abs(B), abs(twoAZ));
    if (!(scale > 0.0) || !isfinite(scale)) return false;
    float scaledB = B / scale;
    float scaledAZ = twoAZ / scale;
    radialDiscriminant = scale * sqrt(scaledB * scaledB +
                                      scaledAZ * scaledAZ);
    if (!(radialDiscriminant > 0.0) || !isfinite(radialDiscriminant)) {
        return false;
    }

    if (B >= 0.0) {
        radiusSquared = 0.5 * (B + radialDiscriminant);
    } else {
        float az = a * xyz.z;
        float denominator = radialDiscriminant - B;
        if (!(denominator > 0.0) || !isfinite(denominator)) return false;
        radiusSquared = (2.0 * az * az) / denominator;
    }
    if (!(radiusSquared > 0.0) || !isfinite(radiusSquared)) return false;
    r = sqrt(radiusSquared);
    return r > 0.0 && isfinite(r);
}

static inline bool kerr_ks_cartesian_geometry(float3 xyz,
                                               float a,
                                               float mass,
                                               thread KerrKSCartGeometry& out) {
    if (!(mass > 0.0) || !isfinite(mass) || !isfinite(a) ||
        abs(a) > mass || !all(isfinite(xyz))) return false;

    float r = 0.0;
    float r2 = 0.0;
    float radialDiscriminant = 0.0;
    if (!kerr_ks_cartesian_radius(xyz, a, r, r2,
                                  radialDiscriminant)) return false;

    float a2 = a * a;
    float s = r2 + a2;
    float az = a * xyz.z;
    float denominator = r2 * r2 + az * az;
    if (!(s > 0.0) || !(denominator > 0.0) ||
        !isfinite(s) || !isfinite(denominator)) return false;

    // Analytic derivatives of the implicit oblate radius quartic.
    float3 dr = float3(r * xyz.x / radialDiscriminant,
                       r * xyz.y / radialDiscriminant,
                       xyz.z * s / (r * radialDiscriminant));
    float f = (2.0 * mass * r * r2) / denominator;

    float3 denominatorDerivative = 4.0 * r * r2 * dr;
    denominatorDerivative.z += 2.0 * a2 * xyz.z;
    float3 df = f * (3.0 * dr / r -
                     denominatorDerivative / denominator);

    float vx = r * xyz.x + a * xyz.y;
    float vy = r * xyz.y - a * xyz.x;
    float invS2 = 1.0 / (s * s);
    float3 sDerivative = 2.0 * r * dr;
    float invR2 = 1.0 / r2;

    float3 n = float3(vx / s, vy / s, xyz.z / r);
    float3 dnDx;
    dnDx.x = ((dr.x * xyz.x + r) * s - vx * sDerivative.x) * invS2;
    dnDx.y = ((dr.x * xyz.y - a) * s - vy * sDerivative.x) * invS2;
    dnDx.z = -xyz.z * dr.x * invR2;

    float3 dnDy;
    dnDy.x = ((dr.y * xyz.x + a) * s - vx * sDerivative.y) * invS2;
    dnDy.y = ((dr.y * xyz.y + r) * s - vy * sDerivative.y) * invS2;
    dnDy.z = -xyz.z * dr.y * invR2;

    float3 dnDz;
    dnDz.x = (dr.z * xyz.x * s - vx * sDerivative.z) * invS2;
    dnDz.y = (dr.z * xyz.y * s - vy * sDerivative.z) * invS2;
    dnDz.z = (r - xyz.z * dr.z) * invR2;

    bool finite = isfinite(f) && all(isfinite(n)) && all(isfinite(dr)) &&
                  all(isfinite(df)) && all(isfinite(dnDx)) &&
                  all(isfinite(dnDy)) && all(isfinite(dnDz));
    if (!finite) return false;

    out.r = r;
    out.f = f;
    out.radiusSquared = r2;
    out.radialDiscriminant = radialDiscriminant;
    out.n = n;
    out.dr = dr;
    out.df = df;
    out.dnDx = dnDx;
    out.dnDy = dnDy;
    out.dnDz = dnDz;
    return true;
}

static inline KerrKSCartMetric
kerr_ks_cartesian_metric(KerrKSCartGeometry geometry) {
    float f = geometry.f;
    float3 n = geometry.n;

    KerrKSCartMetric metric;
    // g_mn = eta_mn + f l_m l_n, l_m=(1,n).
    metric.cov0 = float4(-1.0 + f, f * n.x, f * n.y, f * n.z);
    metric.cov1 = float4(f * n.x,
                         1.0 + f * n.x * n.x,
                         f * n.x * n.y,
                         f * n.x * n.z);
    metric.cov2 = float4(f * n.y,
                         f * n.y * n.x,
                         1.0 + f * n.y * n.y,
                         f * n.y * n.z);
    metric.cov3 = float4(f * n.z,
                         f * n.z * n.x,
                         f * n.z * n.y,
                         1.0 + f * n.z * n.z);

    // g^mn = eta^mn - f l^m l^n, l^m=(-1,n).
    metric.inv0 = float4(-1.0 - f, f * n.x, f * n.y, f * n.z);
    metric.inv1 = float4(f * n.x,
                         1.0 - f * n.x * n.x,
                         -f * n.x * n.y,
                         -f * n.x * n.z);
    metric.inv2 = float4(f * n.y,
                         -f * n.y * n.x,
                         1.0 - f * n.y * n.y,
                         -f * n.y * n.z);
    metric.inv3 = float4(f * n.z,
                         -f * n.z * n.x,
                         -f * n.z * n.y,
                         1.0 - f * n.z * n.z);
    return metric;
}

static inline bool kerr_ks_cartesian_metric_finite(KerrKSCartMetric metric) {
    return all(isfinite(metric.cov0)) && all(isfinite(metric.cov1)) &&
           all(isfinite(metric.cov2)) && all(isfinite(metric.cov3)) &&
           all(isfinite(metric.inv0)) && all(isfinite(metric.inv1)) &&
           all(isfinite(metric.inv2)) && all(isfinite(metric.inv3));
}

static inline float kerr_ks_cartesian_two_hamiltonian(
    KerrKSCartState state,
    KerrKSCartGeometry geometry) {
    float3 spatialP = state.P.yzw;
    float lDotP = -state.P.x + dot(geometry.n, spatialP);
    float minkowskiP2 = -state.P.x * state.P.x + dot(spatialP, spatialP);
    return minkowskiP2 - geometry.f * lDotP * lDotP;
}

static inline bool kerr_ks_cartesian_rhs(KerrKSCartState state,
                                         KerrKSCartGeometry geometry,
                                         thread KerrKSCartRHS& out) {
    if (!all(isfinite(state.X)) || !all(isfinite(state.P))) return false;

    float3 spatialP = state.P.yzw;
    float lDotP = -state.P.x + dot(geometry.n, spatialP);
    float4 lContravariant = float4(-1.0, geometry.n);
    float4 minkowskiRaisedP = float4(-state.P.x, spatialP);
    float4 dX = minkowskiRaisedP -
                geometry.f * lContravariant * lDotP;

    // dp_i/dlambda = 1/2 f_i (l.P)^2
    //                + f (l.P) (partial_i n_j) p_j.
    float3 nDerivativeDotP = float3(dot(geometry.dnDx, spatialP),
                                    dot(geometry.dnDy, spatialP),
                                    dot(geometry.dnDz, spatialP));
    float3 dSpatialP = 0.5 * geometry.df * lDotP * lDotP +
                       geometry.f * lDotP * nDerivativeDotP;
    float4 dP = float4(0.0, dSpatialP);
    float twoH = kerr_ks_cartesian_two_hamiltonian(state, geometry);
    if (!all(isfinite(dX)) || !all(isfinite(dP)) ||
        !isfinite(twoH) || !isfinite(lDotP)) return false;

    out.dX = dX;
    out.dP = dP;
    out.twoH = twoH;
    out.lDotP = lDotP;
    return true;
}

// KS-GEO-3 validation-first chart and canonical-covector bridge.
//
// Chart definitions (signature -+++, G=c=1) are frozen as follows:
//
//   BL       = (t_BL, r, theta, phi_BL)
//   spherical ingoing KS = (T, r, theta, phi_KS)
//   Cartesian ingoing KS = (T, x, y, z)
//
// with
//
//   dT      = dt_BL   + (2 M r / Delta) dr,
//   dphi_KS = dphi_BL + (a / Delta) dr,
//   x = sin(theta) (r cos(phi_KS) - a sin(phi_KS)),
//   y = sin(theta) (r sin(phi_KS) + a cos(phi_KS)),
//   z = r cos(theta).
//
// Consequently a canonical covector obeys
//
//   p_T = p_t,
//   p_r^KS = p_r^BL - (2 M r / Delta) p_t - (a / Delta) p_phi,
//   p_phi^KS = p_phi^BL.
//
// This is the same BL->spherical-KS covector convention used by
// rt_covariant_local_state_v1.  No function below changes the sign or scale
// of p_T, projects onto H=0, reconstructs Carter data, floors Delta, or clamps
// theta.  The exact axis, the Kerr ring/disk branch, the BL horizon, and any
// non-representable intermediate fail closed.  The Cartesian inverse admits a
// |cos(theta)| excess of at most eight float epsilons as a roundoff-domain
// check, but feeds that unmodified ratio to atan2; it does not clamp or
// project theta.  These primitives are not yet connected to production
// dispatch.
struct KerrKSSphericalState {
    float4 X;
    float4 P;
};

struct KerrKSChartDifferential {
    float4 dX;
};

struct KerrKSBLShift {
    float timeShift;
    float phiShift;
    float timeRadialDerivative;
    float phiRadialDerivative;
};

struct KerrKSSpatialChart {
    float r;
    float theta;
    float phi;
    float sinTheta;
    float cosTheta;
    float rhoSquared;
    float sigma;
    float3 dCartesianDr;
    float3 dCartesianDTheta;
    float3 dCartesianDPhi;
    float3 dR;
    float3 dTheta;
    float3 dPhi;
};

// Binary32 BL->KS cancellation admission.  The factor eight is a declared
// heuristic operation-count screening factor, not a certified forward-error
// bound; the 2^-10 ceiling rejects states expected to retain fewer than about
// ten useful relative bits in this model.  A rejected state is not repaired or projected.  Direct
// spherical/Cartesian KS conversion has no Delta denominator and does not use
// this exterior-BL admission rule.
constant float KerrKSBLBridgeFloatEpsilon = 1.1920928955078125e-7;
constant float KerrKSBLBridgeMaxEstimatedRelativeRoundoff =
    9.765625e-4; // 2^-10

static inline bool kerr_ks_finite_state(KerrKSSphericalState state) {
    return all(isfinite(state.X)) && all(isfinite(state.P));
}

// atan(x) is not the needed primitive here: the BL->KS shift contains
// atanh(sqrt(M^2-a^2)/(r-M)).  The short odd series avoids losing the shift at
// large radius, where forming log((1+x)/(1-x)) rounds both terms toward one.
static inline float kerr_ks_atanh_unit_interval(float x) {
    float ax = abs(x);
    if (!(ax < 1.0) || !isfinite(x)) return NAN;
    if (ax < 0.125) {
        float x2 = x * x;
        float polynomial = 1.0 + x2 * (1.0 / 3.0 + x2 * (
            1.0 / 5.0 + x2 * (1.0 / 7.0 + x2 * (1.0 / 9.0))));
        return x * polynomial;
    }
    return 0.5 * precise::log((1.0 + x) / (1.0 - x));
}

static inline bool kerr_ks_bl_shift(float r,
                                    float a,
                                    float mass,
                                    thread KerrKSBLShift& out) {
    if (!(mass > 0.0) || !isfinite(mass) || !isfinite(a) ||
        !(abs(a) < mass) || !isfinite(r)) return false;
    float rootSquared = kerr_compensated_product_sum(mass, mass, -a, a);
    if (!(rootSquared > 0.0) || !isfinite(rootSquared)) return false;
    float root = sqrt(rootSquared);
    float rPlus = mass + root;
    float rMinus = mass - root;
    float dPlus = r - rPlus;
    float dMinus = r - rMinus;
    if (!(dPlus > 0.0) || !(dMinus > 0.0) ||
        !isfinite(dPlus) || !isfinite(dMinus)) return false;

    float delta = dPlus * dMinus;
    float x = root / (r - mass);
    float atanhX = kerr_ks_atanh_unit_interval(x);
    if (!(delta > 0.0) || !isfinite(delta) || !isfinite(atanhX)) return false;

    // log((r-r+)/M)+log((r-r-)/M) avoids forming a product that can
    // overflow or underflow before the logarithm.  logRatio=-2 atanh(x) is
    // cancellation-safe both far from and close to the hole.
    float logProduct = precise::log(dPlus / mass) +
                       precise::log(dMinus / mass);
    float logRatio = -2.0 * atanhX;
    float timeShift = mass * logProduct +
                      (mass * mass / root) * logRatio;
    float phiShift = (a / (2.0 * root)) * logRatio;
    float timeDerivative = (2.0 * mass * r) / delta;
    float phiDerivative = a / delta;
    if (!isfinite(logProduct) || !isfinite(timeShift) ||
        !isfinite(phiShift) || !isfinite(timeDerivative) ||
        !isfinite(phiDerivative)) return false;

    out.timeShift = timeShift;
    out.phiShift = phiShift;
    out.timeRadialDerivative = timeDerivative;
    out.phiRadialDerivative = phiDerivative;
    return true;
}

static inline bool kerr_ks_bl_bridge_conditioning(
    KerrKSSphericalState bl,
    KerrKSChartDifferential differentialBL,
    KerrKSBLShift shift,
    float a,
    float mass,
    thread float& conditionNumber,
    thread float& estimatedRelativeRoundoff) {
    float radialA = shift.timeRadialDerivative * bl.P.x;
    float radialB = shift.phiRadialDerivative * bl.P.w;
    float radialResult = bl.P.y - radialA - radialB;
    float timeDifferentialTerm =
        shift.timeRadialDerivative * differentialBL.dX.y;
    float timeDifferentialResult =
        differentialBL.dX.x + timeDifferentialTerm;
    float phiDifferentialTerm =
        shift.phiRadialDerivative * differentialBL.dX.y;
    float phiDifferentialResult =
        differentialBL.dX.w + phiDifferentialTerm;
    float radialNumerator = abs(bl.P.y) + abs(radialA) + abs(radialB);
    float timeNumerator =
        abs(differentialBL.dX.x) + abs(timeDifferentialTerm);
    float phiNumerator =
        abs(differentialBL.dX.w) + abs(phiDifferentialTerm);
    // These are homogeneous condition numbers.  A unit floor would make
    // admission depend on the arbitrary affine/covector scale.  An exact
    // zero result with nonzero summands is maximally ill-conditioned and must
    // fail; an identically zero expression carries condition one.
    float radialCondition = radialNumerator == 0.0
        ? 1.0
        : (radialResult == 0.0 ? INFINITY
                               : radialNumerator / abs(radialResult));
    float timeCondition = timeNumerator == 0.0
        ? 1.0
        : (timeDifferentialResult == 0.0
            ? INFINITY : timeNumerator / abs(timeDifferentialResult));
    float phiCondition = phiNumerator == 0.0
        ? 1.0
        : (phiDifferentialResult == 0.0
            ? INFINITY : phiNumerator / abs(phiDifferentialResult));
    float rootSquared = kerr_compensated_product_sum(mass, mass, -a, a);
    if (!(rootSquared > 0.0) || !isfinite(rootSquared)) return false;
    float rPlus = mass + sqrt(rootSquared);
    float horizonClearance = bl.X.y - rPlus;
    float shiftInputCondition = horizonClearance == 0.0
        ? INFINITY
        : (abs(bl.X.y) + abs(rPlus)) / abs(horizonClearance);
    conditionNumber = max(
        max(radialCondition, max(timeCondition, phiCondition)),
        shiftInputCondition
    );
    estimatedRelativeRoundoff =
        8.0 * KerrKSBLBridgeFloatEpsilon * conditionNumber;
    return isfinite(conditionNumber) && isfinite(estimatedRelativeRoundoff) &&
           estimatedRelativeRoundoff <=
               KerrKSBLBridgeMaxEstimatedRelativeRoundoff;
}

static inline bool kerr_ks_bl_to_spherical(
    KerrKSSphericalState bl,
    KerrKSChartDifferential differentialBL,
    float a,
    float mass,
    thread KerrKSSphericalState& spherical,
    thread KerrKSChartDifferential& differentialSpherical,
    thread KerrKSBLShift& shift) {
    if (!kerr_ks_finite_state(bl) ||
        !all(isfinite(differentialBL.dX)) ||
        !kerr_ks_bl_shift(bl.X.y, a, mass, shift)) return false;
    float conditionNumber = 0.0;
    float estimatedRelativeRoundoff = 0.0;
    if (!kerr_ks_bl_bridge_conditioning(
            bl, differentialBL, shift, a, mass, conditionNumber,
            estimatedRelativeRoundoff)) return false;

    spherical.X = float4(
        bl.X.x + shift.timeShift,
        bl.X.y,
        bl.X.z,
        bl.X.w + shift.phiShift
    );
    spherical.P = float4(
        bl.P.x,
        bl.P.y - shift.timeRadialDerivative * bl.P.x -
                   shift.phiRadialDerivative * bl.P.w,
        bl.P.z,
        bl.P.w
    );
    differentialSpherical.dX = float4(
        differentialBL.dX.x +
            shift.timeRadialDerivative * differentialBL.dX.y,
        differentialBL.dX.y,
        differentialBL.dX.z,
        differentialBL.dX.w +
            shift.phiRadialDerivative * differentialBL.dX.y
    );
#if defined(BH_KS_COORDINATE_BRIDGE_MUTATE_BL_COVECTOR) && \
    (BH_KS_COORDINATE_BRIDGE_MUTATE_BL_COVECTOR)
    spherical.P.y += shift.phiRadialDerivative * bl.P.w;
#endif
    return kerr_ks_finite_state(spherical) &&
           all(isfinite(differentialSpherical.dX));
}

static inline bool kerr_ks_spherical_to_bl(
    KerrKSSphericalState spherical,
    KerrKSChartDifferential differentialSpherical,
    float a,
    float mass,
    thread KerrKSSphericalState& bl,
    thread KerrKSChartDifferential& differentialBL,
    thread KerrKSBLShift& shift) {
    if (!kerr_ks_finite_state(spherical) ||
        !all(isfinite(differentialSpherical.dX)) ||
        !kerr_ks_bl_shift(spherical.X.y, a, mass, shift)) return false;

    bl.X = float4(
        spherical.X.x - shift.timeShift,
        spherical.X.y,
        spherical.X.z,
        spherical.X.w - shift.phiShift
    );
    bl.P = float4(
        spherical.P.x,
        spherical.P.y + shift.timeRadialDerivative * spherical.P.x +
                          shift.phiRadialDerivative * spherical.P.w,
        spherical.P.z,
        spherical.P.w
    );
    differentialBL.dX = float4(
        differentialSpherical.dX.x -
            shift.timeRadialDerivative * differentialSpherical.dX.y,
        differentialSpherical.dX.y,
        differentialSpherical.dX.z,
        differentialSpherical.dX.w -
            shift.phiRadialDerivative * differentialSpherical.dX.y
    );
    if (!kerr_ks_finite_state(bl) || !all(isfinite(differentialBL.dX))) {
        return false;
    }
    // Do not emit a BL state that the forward bridge cannot recover with the
    // declared binary32 information budget.  This makes RT readback fail
    // closed rather than manufacturing a plausible but lossy BL covector.
    float conditionNumber = 0.0;
    float estimatedRelativeRoundoff = 0.0;
    return kerr_ks_bl_bridge_conditioning(
        bl, differentialBL, shift, a, mass, conditionNumber,
        estimatedRelativeRoundoff
    );
}

static inline bool kerr_ks_spherical_spatial_chart(float r,
                                                    float theta,
                                                    float phi,
                                                    float a,
                                                    float mass,
                                                    thread KerrKSSpatialChart& out) {
    if (!(mass > 0.0) || !isfinite(mass) || !isfinite(a) ||
        abs(a) > mass || !(r > 0.0) || !isfinite(r) ||
        !(theta > 0.0 && theta < M_PI) || !isfinite(theta) ||
        !isfinite(phi)) return false;
    float sinTheta = sin(theta);
    float cosTheta = cos(theta);
    // The spherical azimuth is not a coordinate at either exact axis.  Do not
    // invent one by clamping sin(theta); finite near-axis points remain valid.
    if (!(sinTheta > 0.0) || !isfinite(sinTheta) ||
        !isfinite(cosTheta)) return false;

    float r2 = r * r;
    float a2 = a * a;
    float radialAzimuthScale = r2 + a2;
    float sigma = fma(a2, cosTheta * cosTheta, r2);
    float rhoSquared = radialAzimuthScale * sinTheta * sinTheta;
    if (!(r2 > 0.0) || !(radialAzimuthScale > 0.0) ||
        !(sigma > 0.0) || !(rhoSquared > 0.0) ||
        !isfinite(r2) || !isfinite(radialAzimuthScale) ||
        !isfinite(sigma) || !isfinite(rhoSquared)) return false;

    float sinPhi = sin(phi);
    float cosPhi = cos(phi);
#if defined(BH_KS_COORDINATE_BRIDGE_MUTATE_CARTESIAN_A_SIGN) && \
    (BH_KS_COORDINATE_BRIDGE_MUTATE_CARTESIAN_A_SIGN)
    a = -a;
#endif
    float x = sinTheta * fma(r, cosPhi, -a * sinPhi);
    float y = sinTheta * fma(r, sinPhi,  a * cosPhi);
    float z = r * cosTheta;
    float3 dCartesianDr = float3(sinTheta * cosPhi,
                                  sinTheta * sinPhi,
                                  cosTheta);
    float3 dCartesianDTheta = float3(
        cosTheta * fma(r, cosPhi, -a * sinPhi),
        cosTheta * fma(r, sinPhi,  a * cosPhi),
        -r * sinTheta
    );
    float3 dCartesianDPhi = float3(-y, x, 0.0);

    // Dual one-form basis.  These gradients are the analytic inverse of the
    // three tangent columns above.  They remain finite arbitrarily close to
    // (but not on) the axis for representable regular covectors.
    float3 dR = float3(r * x / sigma,
                       r * y / sigma,
                       (radialAzimuthScale * z) / (r * sigma));
    float3 dTheta = (cosTheta * dR - float3(0.0, 0.0, 1.0)) /
                    (r * sinTheta);
    float3 dPhi = float3(-y / rhoSquared, x / rhoSquared, 0.0) +
                  (a / radialAzimuthScale) * dR;
    if (!all(isfinite(float3(x, y, z))) ||
        !all(isfinite(dCartesianDr)) ||
        !all(isfinite(dCartesianDTheta)) ||
        !all(isfinite(dCartesianDPhi)) || !all(isfinite(dR)) ||
        !all(isfinite(dTheta)) || !all(isfinite(dPhi))) return false;

    out.r = r;
    out.theta = theta;
    out.phi = phi;
    out.sinTheta = sinTheta;
    out.cosTheta = cosTheta;
    out.rhoSquared = rhoSquared;
    out.sigma = sigma;
    out.dCartesianDr = dCartesianDr;
    out.dCartesianDTheta = dCartesianDTheta;
    out.dCartesianDPhi = dCartesianDPhi;
    out.dR = dR;
    out.dTheta = dTheta;
    out.dPhi = dPhi;
    return true;
}

static inline bool kerr_ks_spherical_to_cartesian(
    KerrKSSphericalState spherical,
    KerrKSChartDifferential differentialSpherical,
    float a,
    float mass,
    thread KerrKSCartState& cartesian,
    thread KerrKSChartDifferential& differentialCartesian,
    thread KerrKSSpatialChart& chart) {
    if (!kerr_ks_finite_state(spherical) ||
        !all(isfinite(differentialSpherical.dX)) ||
        !kerr_ks_spherical_spatial_chart(spherical.X.y, spherical.X.z,
                                         spherical.X.w, a, mass, chart)) {
        return false;
    }

    float3 xyz = spherical.X.y * chart.dCartesianDr;
    // dCartesianDr is n, not the oblate position when a != 0.
    float sinPhi = sin(spherical.X.w);
    float cosPhi = cos(spherical.X.w);
    xyz = float3(
        chart.sinTheta * fma(spherical.X.y, cosPhi, -a * sinPhi),
        chart.sinTheta * fma(spherical.X.y, sinPhi,  a * cosPhi),
        spherical.X.y * chart.cosTheta
    );
    float3 pCartesian = spherical.P.y * chart.dR +
                        spherical.P.z * chart.dTheta +
                        spherical.P.w * chart.dPhi;
    float3 dCartesian = differentialSpherical.dX.y * chart.dCartesianDr +
                        differentialSpherical.dX.z * chart.dCartesianDTheta +
                        differentialSpherical.dX.w * chart.dCartesianDPhi;
    cartesian.X = float4(spherical.X.x, xyz);
    cartesian.P = float4(spherical.P.x, pCartesian);
    differentialCartesian.dX = float4(differentialSpherical.dX.x,
                                       dCartesian);
    return all(isfinite(cartesian.X)) && all(isfinite(cartesian.P)) &&
           all(isfinite(differentialCartesian.dX));
}

static inline bool kerr_ks_cartesian_to_spherical(
    KerrKSCartState cartesian,
    KerrKSChartDifferential differentialCartesian,
    float a,
    float mass,
    thread KerrKSSphericalState& spherical,
    thread KerrKSChartDifferential& differentialSpherical,
    thread KerrKSSpatialChart& chart) {
    if (!all(isfinite(cartesian.X)) || !all(isfinite(cartesian.P)) ||
        !all(isfinite(differentialCartesian.dX))) return false;
    KerrKSCartGeometry geometry;
    if (!kerr_ks_cartesian_geometry(cartesian.X.yzw, a, mass, geometry)) {
        return false;
    }
    float r = geometry.r;
    float radialAzimuthScale = geometry.radiusSquared + a * a;
    float rhoSquared = fma(cartesian.X.y, cartesian.X.y,
                           cartesian.X.z * cartesian.X.z);
    if (!(radialAzimuthScale > 0.0) || !(rhoSquared > 0.0) ||
        !isfinite(radialAzimuthScale) || !isfinite(rhoSquared)) return false;
    float sinTheta = sqrt(rhoSquared / radialAzimuthScale);
    float cosTheta = cartesian.X.w / r;
    if (!(sinTheta > 0.0) || !isfinite(sinTheta) ||
        !isfinite(cosTheta) || abs(cosTheta) > 1.0 + 8.0 * FLT_EPSILON) {
        return false;
    }
    // atan2 is well-defined for the tiny admitted roundoff excess, so no polar
    // clamp or coordinate projection is necessary.
    float theta = atan2(sinTheta, cosTheta);
    float phiNumerator = fma(r, cartesian.X.z, -a * cartesian.X.y);
    float phiDenominator = fma(r, cartesian.X.y, a * cartesian.X.z);
    if ((phiNumerator == 0.0 && phiDenominator == 0.0) ||
        !isfinite(phiNumerator) || !isfinite(phiDenominator)) return false;
    float phi = atan2(phiNumerator, phiDenominator);
    if (!kerr_ks_spherical_spatial_chart(r, theta, phi, a, mass, chart)) {
        return false;
    }

    float3 spatialP = cartesian.P.yzw;
    float3 spatialDifferential = differentialCartesian.dX.yzw;
    spherical.X = float4(cartesian.X.x, r, theta, phi);
    spherical.P = float4(
        cartesian.P.x,
        dot(spatialP, chart.dCartesianDr),
        dot(spatialP, chart.dCartesianDTheta),
        fma(cartesian.X.y, cartesian.P.z,
            -cartesian.X.z * cartesian.P.y)
    );
    differentialSpherical.dX = float4(
        differentialCartesian.dX.x,
        dot(chart.dR, spatialDifferential),
        dot(chart.dTheta, spatialDifferential),
        dot(chart.dPhi, spatialDifferential)
    );
    return kerr_ks_finite_state(spherical) &&
           all(isfinite(differentialSpherical.dX));
}

// KS-GEO-2 uses the Dormand-Prince 5(4) pair as an unprojected canonical
// trial.  state5 and state4 are both returned exactly as integrated; neither
// is repaired with H=0, Carter reconstruction, a p_T sign convention, or an
// event-surface projection.
struct KerrKSCartDP5Trial {
    KerrKSCartState state5;
    KerrKSCartState state4;
    float errorNorm;
    float twoH5;
    // Stage derivatives at the start (k1) and at state5 (k7, FSAL).  They are
    // the same function of the same state as a fresh
    // kerr_ks_cartesian_dp5_stage_rhs call, so callers reuse them instead of
    // re-evaluating the right-hand side.
    KerrKSCartRHS k1;
    KerrKSCartRHS k7;
};

struct KerrKSCartAdaptiveDecision {
    uint accepted;
    float nextStep;
    float controllerFactor;
    float errorNorm;
};

static inline bool kerr_ks_cartesian_dp5_stage_rhs(
    KerrKSCartState state,
    float a,
    float mass,
    thread KerrKSCartRHS& rhs) {
    KerrKSCartGeometry geometry;
    if (!kerr_ks_cartesian_geometry(state.X.yzw, a, mass, geometry) ||
        !kerr_ks_cartesian_rhs(state, geometry, rhs)) return false;
#if defined(BH_KS_TRAJECTORY_PROBE_MUTATE_RHS) && \
    (BH_KS_TRAJECTORY_PROBE_MUTATE_RHS)
    // Compiled negative control for the validation-only trajectory probe.
    // The canonical p_x lane is y in (p_T,p_x,p_y,p_z) storage.
    rhs.dP.y += 0.03125;
#endif
    return all(isfinite(rhs.dX)) && all(isfinite(rhs.dP));
}

static inline KerrKSCartState kerr_ks_cartesian_state_add(
    KerrKSCartState state,
    KerrKSCartRHS derivative,
    float scale) {
    KerrKSCartState out;
    out.X = state.X + scale * derivative.dX;
    out.P = state.P + scale * derivative.dP;
    return out;
}

// DP5 trial with the first stage supplied by the caller: k1 must be
// kerr_ks_cartesian_dp5_stage_rhs(state) (the previous trial's k1 after a
// rejection, its k7 after an acceptance).
static inline bool kerr_ks_cartesian_dp5_trial_from_k1(
    KerrKSCartState state,
    KerrKSCartRHS k1,
    float h,
    float a,
    float mass,
    float absoluteToleranceX,
    float absoluteToleranceP,
    float relativeTolerance,
    thread KerrKSCartDP5Trial& out) {
    if (!all(isfinite(state.X)) || !all(isfinite(state.P)) ||
        !isfinite(h) || h == 0.0 || !(mass > 0.0) ||
        !isfinite(a) || abs(a) > mass ||
        !(absoluteToleranceX > 0.0) ||
        !(absoluteToleranceP > 0.0) ||
        !(relativeTolerance > 0.0) ||
        !isfinite(absoluteToleranceX) ||
        !isfinite(absoluteToleranceP) ||
        !isfinite(relativeTolerance)) return false;

    const float a21 = 1.0 / 5.0;
    const float a31 = 3.0 / 40.0;
    const float a32 = 9.0 / 40.0;
    const float a41 = 44.0 / 45.0;
    const float a42 = -56.0 / 15.0;
    const float a43 = 32.0 / 9.0;
    const float a51 = 19372.0 / 6561.0;
    const float a52 = -25360.0 / 2187.0;
    const float a53 = 64448.0 / 6561.0;
    const float a54 = -212.0 / 729.0;
    const float a61 = 9017.0 / 3168.0;
    const float a62 = -355.0 / 33.0;
    const float a63 = 46732.0 / 5247.0;
    const float a64 = 49.0 / 176.0;
    const float a65 = -5103.0 / 18656.0;
    const float a71 = 35.0 / 384.0;
    const float a73 = 500.0 / 1113.0;
    const float a74 = 125.0 / 192.0;
    const float a75 = -2187.0 / 6784.0;
    const float a76 = 11.0 / 84.0;

    const float b1 = 5179.0 / 57600.0;
    const float b3 = 7571.0 / 16695.0;
    const float b4 = 393.0 / 640.0;
    const float b5 = -92097.0 / 339200.0;
    const float b6 = 187.0 / 2100.0;
    const float b7 = 1.0 / 40.0;

    KerrKSCartRHS k2, k3, k4, k5, k6, k7;

    KerrKSCartState s2 = kerr_ks_cartesian_state_add(state, k1, h * a21);
    if (!kerr_ks_cartesian_dp5_stage_rhs(s2, a, mass, k2)) return false;

    KerrKSCartState s3 = state;
    s3.X += h * (a31 * k1.dX + a32 * k2.dX);
    s3.P += h * (a31 * k1.dP + a32 * k2.dP);
    if (!kerr_ks_cartesian_dp5_stage_rhs(s3, a, mass, k3)) return false;

    KerrKSCartState s4 = state;
    s4.X += h * (a41 * k1.dX + a42 * k2.dX + a43 * k3.dX);
    s4.P += h * (a41 * k1.dP + a42 * k2.dP + a43 * k3.dP);
    if (!kerr_ks_cartesian_dp5_stage_rhs(s4, a, mass, k4)) return false;

    KerrKSCartState s5 = state;
    s5.X += h * (a51 * k1.dX + a52 * k2.dX +
                 a53 * k3.dX + a54 * k4.dX);
    s5.P += h * (a51 * k1.dP + a52 * k2.dP +
                 a53 * k3.dP + a54 * k4.dP);
    if (!kerr_ks_cartesian_dp5_stage_rhs(s5, a, mass, k5)) return false;

    KerrKSCartState s6 = state;
    s6.X += h * (a61 * k1.dX + a62 * k2.dX +
                 a63 * k3.dX + a64 * k4.dX + a65 * k5.dX);
    s6.P += h * (a61 * k1.dP + a62 * k2.dP +
                 a63 * k3.dP + a64 * k4.dP + a65 * k5.dP);
    if (!kerr_ks_cartesian_dp5_stage_rhs(s6, a, mass, k6)) return false;

    KerrKSCartState state5 = state;
    state5.X += h * (a71 * k1.dX + a73 * k3.dX +
                     a74 * k4.dX + a75 * k5.dX + a76 * k6.dX);
    state5.P += h * (a71 * k1.dP + a73 * k3.dP +
                     a74 * k4.dP + a75 * k5.dP + a76 * k6.dP);
    if (!kerr_ks_cartesian_dp5_stage_rhs(state5, a, mass, k7)) return false;

    KerrKSCartState state4 = state;
    state4.X += h * (b1 * k1.dX + b3 * k3.dX + b4 * k4.dX +
                     b5 * k5.dX + b6 * k6.dX + b7 * k7.dX);
    state4.P += h * (b1 * k1.dP + b3 * k3.dP + b4 * k4.dP +
                     b5 * k5.dP + b6 * k6.dP + b7 * k7.dP);

    float4 scaleX = absoluteToleranceX +
                    relativeTolerance * max(abs(state.X), abs(state5.X));
    float4 scaleP = absoluteToleranceP +
                    relativeTolerance * max(abs(state.P), abs(state5.P));
    float4 errorX = abs(state5.X - state4.X) / scaleX;
    float4 errorP = abs(state5.P - state4.P) / scaleP;
    float errorNorm = max(max(max(errorX.x, errorX.y),
                              max(errorX.z, errorX.w)),
                          max(max(errorP.x, errorP.y),
                              max(errorP.z, errorP.w)));

    KerrKSCartGeometry endpointGeometry;
    if (!all(isfinite(state5.X)) || !all(isfinite(state5.P)) ||
        !all(isfinite(state4.X)) || !all(isfinite(state4.P)) ||
        !all(isfinite(errorX)) || !all(isfinite(errorP)) ||
        !isfinite(errorNorm) ||
        !kerr_ks_cartesian_geometry(state5.X.yzw, a, mass,
                                    endpointGeometry)) return false;
    float twoH5 = kerr_ks_cartesian_two_hamiltonian(state5,
                                                     endpointGeometry);
    if (!isfinite(twoH5)) return false;

    out.state5 = state5;
    out.state4 = state4;
    out.errorNorm = errorNorm;
    out.twoH5 = twoH5;
    out.k1 = k1;
    out.k7 = k7;
    return true;
}

static inline bool kerr_ks_cartesian_dp5_trial(
    KerrKSCartState state,
    float h,
    float a,
    float mass,
    float absoluteToleranceX,
    float absoluteToleranceP,
    float relativeTolerance,
    thread KerrKSCartDP5Trial& out) {
    if (!all(isfinite(state.X)) || !all(isfinite(state.P))) return false;
    KerrKSCartRHS k1;
    if (!kerr_ks_cartesian_dp5_stage_rhs(state, a, mass, k1)) return false;
    return kerr_ks_cartesian_dp5_trial_from_k1(
        state, k1, h, a, mass, absoluteToleranceX, absoluteToleranceP,
        relativeTolerance, out);
}

// Embedded-error controller only.  A trial at h_min is never forced through:
// if errorNorm>1 it remains rejected and the caller eventually fails closed
// on its attempt budget.  The h_min/h_max bounds are numerical controls, not
// changes to the physical state.
static inline bool kerr_ks_cartesian_adaptive_decision(
    bool trialValid,
    float errorNorm,
    float h,
    float hMin,
    float hMax,
    thread KerrKSCartAdaptiveDecision& out) {
    if (!isfinite(h) || h == 0.0 || !(hMin > 0.0) ||
        !(hMax >= hMin) || !isfinite(hMin) || !isfinite(hMax)) return false;

    bool accepted = trialValid && isfinite(errorNorm) && errorNorm <= 1.0;
    float factor;
    if (accepted) {
        factor = (errorNorm == 0.0)
            ? 5.0
            : clamp(0.9 * pow(errorNorm, -0.2), 0.2, 5.0);
    } else if (trialValid && isfinite(errorNorm) && errorNorm > 0.0) {
        factor = clamp(0.9 * pow(errorNorm, -0.25), 0.1, 0.5);
    } else {
        factor = 0.1;
    }

    float signH = (h < 0.0) ? -1.0 : 1.0;
    float nextMagnitude = clamp(abs(h) * factor, hMin, hMax);
    out.accepted = accepted ? 1u : 0u;
    out.nextStep = signH * nextMagnitude;
    out.controllerFactor = factor;
    out.errorNorm = trialValid && isfinite(errorNorm) ? errorNorm : 3.402823466e38;
    return isfinite(out.nextStep) && isfinite(out.controllerFactor);
}

static inline float kerr_ks_cartesian_p_phi(KerrKSCartState state) {
    // Axial Killing covector p_phi = x p_y - y p_x.  Near a horizon the
    // individual Cartesian products can be much larger than their conserved
    // difference, so a naive multiply/subtract loses the very drift signal
    // used by the fail-closed invariant gate.  This compensated two-product
    // sum changes neither the state nor the equations of motion.
    return kerr_compensated_product_sum(
        state.X.y, state.P.z, -state.X.z, state.P.y
    );
}

// Non-negative Kerr Killing-tensor separation constant
//
//   K = p_theta^2 + (p_phi/sin(theta) + a p_T sin(theta))^2
//
// evaluated directly from the unmodified Cartesian canonical state.  This is
// Q + (p_phi + a p_T)^2 and is homogeneous of degree two in the covector.
// The oblate-coordinate p_theta expression is a one-form transform; no Carter
// momentum is reconstructed and the state is never projected onto H=0.
static inline bool kerr_ks_cartesian_killing_tensor_k_v1(
    KerrKSCartState state,
    float a,
    float mass,
    thread float& value,
    thread float& homogeneousScale) {
    KerrKSCartGeometry geometry;
    if (!all(isfinite(state.X)) || !all(isfinite(state.P)) ||
        !(mass > 0.0) || !isfinite(mass) || !isfinite(a) ||
        abs(a) > mass ||
        !kerr_ks_cartesian_geometry(state.X.yzw, a, mass, geometry)) {
        return false;
    }
    float radialAzimuthScale =
        kerr_compensated_product_sum(
            geometry.r, geometry.r, a, a
        );
    float rhoSquared =
        kerr_compensated_product_sum(
            state.X.y, state.X.y, state.X.z, state.X.z
        );
    if (!(radialAzimuthScale > 0.0) || !(rhoSquared > 0.0) ||
        !isfinite(radialAzimuthScale) || !isfinite(rhoSquared)) {
        return false;
    }
    float sinThetaSquared = rhoSquared / radialAzimuthScale;
    if (!(sinThetaSquared > 0.0) ||
        sinThetaSquared > 1.0 + 16.0 * FLT_EPSILON ||
        !isfinite(sinThetaSquared)) {
        return false;
    }
    float sinTheta = sqrt(sinThetaSquared);
    float xyDotP = kerr_compensated_product_sum(
        state.X.y, state.P.y, state.X.z, state.P.z
    );
    float pTheta = fma(
        state.X.w / (geometry.r * sinTheta),
        xyDotP,
        -geometry.r * sinTheta * state.P.w
    );
    float pPhi = kerr_ks_cartesian_p_phi(state);
    float azimuthTerm =
        pPhi / sinTheta + a * state.P.x * sinTheta;
    float pThetaSquared = pTheta * pTheta;
    float azimuthSquared = azimuthTerm * azimuthTerm;
    value = pThetaSquared + azimuthSquared;

    // Do not add a unit floor: canonical covectors admit arbitrary affine
    // rescaling.  The scale uses only degree-two quantities.
    float absoluteAzimuthBound =
        abs(pPhi) / sinTheta + abs(a * state.P.x) * sinTheta;
    float covectorSquared = dot(state.P, state.P);
    homogeneousScale =
        pThetaSquared +
        absoluteAzimuthBound * absoluteAzimuthBound +
        mass * mass * covectorSquared;
    return isfinite(pTheta) && isfinite(pPhi) &&
           isfinite(azimuthTerm) && isfinite(value) &&
           value >= 0.0 && isfinite(homogeneousScale) &&
           homogeneousScale > FLT_MIN;
}

static inline float kerr_ks_cartesian_hamiltonian_scale(
    KerrKSCartState state,
    KerrKSCartGeometry geometry) {
    float3 spatialP = state.P.yzw;
    float lDotP = -state.P.x + dot(geometry.n, spatialP);
    float canonicalMagnitude = state.P.x * state.P.x +
                               dot(spatialP, spatialP);
    float interactionMagnitude = abs(geometry.f * lDotP * lDotP);
    // A unit floor breaks affine-covector rescaling.  Preserve the quadratic
    // homogeneity of H and use only the representable-positive floor needed
    // to avoid division by zero after underflow.
    return max(canonicalMagnitude + interactionMagnitude, FLT_MIN);
}

struct KerrKSCartEventCandidate {
    uint found;
    uint rootIterations;
    uint evaluations;
    uint _reserved;
    float fraction;
    float residual;
    float bracketLeft;
    float bracketRight;
    float maxTrialError;
    float maxNormalizedHamiltonian;
    float maxNormalizedPTDrift;
    float maxNormalizedPPhiDrift;
    float maxNormalizedKillingTensorDrift;
    KerrKSCartState state;
};

static inline bool kerr_ks_cartesian_radius_residual(
    KerrKSCartState state,
    float a,
    float surfaceRadius,
    thread float& residual,
    thread float& radius) {
    float radiusSquared = 0.0;
    float discriminant = 0.0;
    if (!(surfaceRadius > 0.0) || !isfinite(surfaceRadius) ||
        !kerr_ks_cartesian_radius(state.X.yzw, a, radius,
                                  radiusSquared, discriminant)) return false;
    residual = radius - surfaceRadius;
    return isfinite(residual);
}

// Re-evaluate the accepted parent step directly at h*fraction.  This is not
// interpolation of state5/state4 and is the only state constructor used by
// the event root finder.
static inline bool kerr_ks_cartesian_direct_fractional_dp5(
    KerrKSCartState parentStart,
    float parentStep,
    float fraction,
    float a,
    float mass,
    float absoluteToleranceX,
    float absoluteToleranceP,
    float relativeTolerance,
    float normalizedHamiltonianCap,
    float initialPT,
    float initialPPhi,
    float momentumScale,
    float normalizedKillingCap,
    float initialKillingTensor,
    float killingTensorScale,
    float normalizedKillingTensorCap,
    thread KerrKSCartState& stateOut,
    thread float& trialErrorOut,
    thread float& normalizedHamiltonianOut,
    thread float& normalizedPTDriftOut,
    thread float& normalizedPPhiDriftOut,
    thread float& normalizedKillingTensorDriftOut) {
    if (!isfinite(fraction) || fraction < 0.0 || fraction > 1.0 ||
        !(normalizedHamiltonianCap > 0.0) ||
        !isfinite(normalizedHamiltonianCap) ||
        !isfinite(initialPT) || !isfinite(initialPPhi) ||
        !(momentumScale > 0.0) || !isfinite(momentumScale) ||
        !(normalizedKillingCap > 0.0) ||
        !isfinite(normalizedKillingCap) ||
        !isfinite(initialKillingTensor) ||
        !(killingTensorScale > 0.0) ||
        !isfinite(killingTensorScale) ||
        !(normalizedKillingTensorCap > 0.0) ||
        !isfinite(normalizedKillingTensorCap)) return false;
    if (fraction == 0.0) {
        stateOut = parentStart;
        trialErrorOut = 0.0;
    } else {
        KerrKSCartDP5Trial trial;
        if (!kerr_ks_cartesian_dp5_trial(parentStart, parentStep * fraction,
                                         a, mass, absoluteToleranceX,
                                         absoluteToleranceP, relativeTolerance,
                                         trial) || trial.errorNorm > 1.0) {
            return false;
        }
        stateOut = trial.state5;
        trialErrorOut = trial.errorNorm;
    }
    KerrKSCartGeometry geometry;
    if (!kerr_ks_cartesian_geometry(stateOut.X.yzw, a, mass, geometry)) {
        return false;
    }
    float twoH = kerr_ks_cartesian_two_hamiltonian(stateOut, geometry);
    float hScale = kerr_ks_cartesian_hamiltonian_scale(stateOut, geometry);
    normalizedHamiltonianOut = abs(twoH) / hScale;
    normalizedPTDriftOut =
        abs(stateOut.P.x - initialPT) / momentumScale;
    normalizedPPhiDriftOut =
        abs(kerr_ks_cartesian_p_phi(stateOut) - initialPPhi) /
        momentumScale;
    float currentKillingTensor = 0.0;
    float currentKillingTensorScale = 0.0;
    if (!kerr_ks_cartesian_killing_tensor_k_v1(
            stateOut, a, mass, currentKillingTensor,
            currentKillingTensorScale)) return false;
    normalizedKillingTensorDriftOut =
        abs(currentKillingTensor - initialKillingTensor) /
        killingTensorScale;
    return isfinite(normalizedHamiltonianOut) &&
           isfinite(normalizedPTDriftOut) &&
           isfinite(normalizedPPhiDriftOut) &&
           isfinite(normalizedKillingTensorDriftOut) &&
           normalizedHamiltonianOut <= normalizedHamiltonianCap &&
           normalizedPTDriftOut <= normalizedKillingCap &&
           normalizedPPhiDriftOut <= normalizedKillingCap &&
           normalizedKillingTensorDriftOut <=
               normalizedKillingTensorCap;
}

// Locate the first bracket of one radial event surface inside an already
// accepted parent segment.  Every scan and bisection state is a direct
// fractional DP5 rerun from parentStart.  The caller invokes this independently
// for horizon and escape, then compares both affine fractions.
static inline bool kerr_ks_cartesian_first_radial_event(
    KerrKSCartState parentStart,
    float parentStep,
    float a,
    float mass,
    float surfaceRadius,
    int requiredRadialDirection,
    float eventRadiusTolerance,
    uint scanIntervals,
    uint rootIterationBudget,
    float absoluteToleranceX,
    float absoluteToleranceP,
    float relativeTolerance,
    float normalizedHamiltonianCap,
    float initialPT,
    float initialPPhi,
    float momentumScale,
    float normalizedKillingCap,
    float initialKillingTensor,
    float killingTensorScale,
    float normalizedKillingTensorCap,
    thread KerrKSCartEventCandidate& out) {
    out.found = 0u;
    out.rootIterations = 0u;
    out.evaluations = 0u;
    out._reserved = 0u;
    out.fraction = -1.0;
    out.residual = 0.0;
    out.bracketLeft = -1.0;
    out.bracketRight = -1.0;
    out.maxTrialError = 0.0;
    out.maxNormalizedHamiltonian = 0.0;
    out.maxNormalizedPTDrift = 0.0;
    out.maxNormalizedPPhiDrift = 0.0;
    out.maxNormalizedKillingTensorDrift = 0.0;
    out.state = parentStart;

    if (!(eventRadiusTolerance > 0.0) ||
        !isfinite(eventRadiusTolerance) ||
        (requiredRadialDirection != -1 && requiredRadialDirection != 1) ||
        !(normalizedHamiltonianCap > 0.0) ||
        !isfinite(normalizedHamiltonianCap) ||
        !isfinite(initialPT) || !isfinite(initialPPhi) ||
        !(momentumScale > 0.0) || !isfinite(momentumScale) ||
        !(normalizedKillingCap > 0.0) ||
        !isfinite(normalizedKillingCap) ||
        !isfinite(initialKillingTensor) ||
        !(killingTensorScale > 0.0) ||
        !isfinite(killingTensorScale) ||
        !(normalizedKillingTensorCap > 0.0) ||
        !isfinite(normalizedKillingTensorCap) ||
        scanIntervals < 2u || scanIntervals > 64u ||
        rootIterationBudget < 4u || rootIterationBudget > 48u) return false;

    float previousFraction = 0.0;
    KerrKSCartState previousState = parentStart;
    float parentError = 0.0;
    float parentNormalizedHamiltonian = 0.0;
    float parentNormalizedPTDrift = 0.0;
    float parentNormalizedPPhiDrift = 0.0;
    float parentNormalizedKillingTensorDrift = 0.0;
    if (!kerr_ks_cartesian_direct_fractional_dp5(
            parentStart, parentStep, 0.0, a, mass,
            absoluteToleranceX, absoluteToleranceP, relativeTolerance,
            normalizedHamiltonianCap, initialPT, initialPPhi,
            momentumScale, normalizedKillingCap,
            initialKillingTensor, killingTensorScale,
            normalizedKillingTensorCap, previousState, parentError,
            parentNormalizedHamiltonian, parentNormalizedPTDrift,
            parentNormalizedPPhiDrift,
            parentNormalizedKillingTensorDrift)) return false;
    out.maxNormalizedHamiltonian = parentNormalizedHamiltonian;
    out.maxNormalizedPTDrift = parentNormalizedPTDrift;
    out.maxNormalizedPPhiDrift = parentNormalizedPPhiDrift;
    out.maxNormalizedKillingTensorDrift =
        parentNormalizedKillingTensorDrift;
    float previousResidual = 0.0;
    float previousRadius = 0.0;
    if (!kerr_ks_cartesian_radius_residual(previousState, a, surfaceRadius,
                                           previousResidual,
                                           previousRadius)) return false;
    if (previousResidual == 0.0) {
        out.found = 1u;
        out.fraction = 0.0;
        out.residual = previousResidual;
        out.bracketLeft = 0.0;
        out.bracketRight = 0.0;
        out.state = previousState;
        return true;
    }

    bool bracketFound = false;
    float leftFraction = 0.0;
    float rightFraction = 0.0;
    float leftResidual = previousResidual;
    float rightResidual = previousResidual;
    KerrKSCartState rightState = previousState;

    for (uint interval = 1u; interval <= scanIntervals; ++interval) {
        float fraction = float(interval) / float(scanIntervals);
        KerrKSCartState sampleState;
        float sampleError = 0.0;
        float sampleNormalizedHamiltonian = 0.0;
        float sampleNormalizedPTDrift = 0.0;
        float sampleNormalizedPPhiDrift = 0.0;
        float sampleNormalizedKillingTensorDrift = 0.0;
        if (!kerr_ks_cartesian_direct_fractional_dp5(
                parentStart, parentStep, fraction, a, mass,
                absoluteToleranceX, absoluteToleranceP, relativeTolerance,
                normalizedHamiltonianCap, initialPT, initialPPhi,
                momentumScale, normalizedKillingCap,
                initialKillingTensor, killingTensorScale,
                normalizedKillingTensorCap, sampleState, sampleError,
                sampleNormalizedHamiltonian, sampleNormalizedPTDrift,
                sampleNormalizedPPhiDrift,
                sampleNormalizedKillingTensorDrift)) return false;
        out.evaluations += 1u;
        out.maxTrialError = max(out.maxTrialError, sampleError);
        out.maxNormalizedHamiltonian = max(out.maxNormalizedHamiltonian,
                                           sampleNormalizedHamiltonian);
        out.maxNormalizedPTDrift = max(out.maxNormalizedPTDrift,
                                       sampleNormalizedPTDrift);
        out.maxNormalizedPPhiDrift = max(out.maxNormalizedPPhiDrift,
                                         sampleNormalizedPPhiDrift);
        out.maxNormalizedKillingTensorDrift = max(
            out.maxNormalizedKillingTensorDrift,
            sampleNormalizedKillingTensorDrift
        );
        float sampleResidual = 0.0;
        float sampleRadius = 0.0;
        if (!kerr_ks_cartesian_radius_residual(sampleState, a, surfaceRadius,
                                               sampleResidual,
                                               sampleRadius)) return false;
        bool orientedCrossing = requiredRadialDirection < 0
            ? (previousResidual > 0.0 && sampleResidual <= 0.0)
            : (previousResidual < 0.0 && sampleResidual >= 0.0);
        if (orientedCrossing) {
            bracketFound = true;
            leftFraction = previousFraction;
            rightFraction = fraction;
            leftResidual = previousResidual;
            rightResidual = sampleResidual;
            rightState = sampleState;
            break;
        }
        previousFraction = fraction;
        previousState = sampleState;
        previousResidual = sampleResidual;
    }
    if (!bracketFound) return true;

    out.bracketLeft = leftFraction;
    out.bracketRight = rightFraction;
    float selectedFraction = rightFraction;
    KerrKSCartState selectedState = rightState;
    float selectedResidual = rightResidual;

    if (abs(leftResidual) <= eventRadiusTolerance) {
        selectedFraction = leftFraction;
        float selectedTrialError = 0.0;
        float selectedNormalizedHamiltonian = 0.0;
        float selectedNormalizedPTDrift = 0.0;
        float selectedNormalizedPPhiDrift = 0.0;
        float selectedNormalizedKillingTensorDrift = 0.0;
        if (!kerr_ks_cartesian_direct_fractional_dp5(
                parentStart, parentStep, selectedFraction, a, mass,
                absoluteToleranceX, absoluteToleranceP, relativeTolerance,
                normalizedHamiltonianCap, initialPT, initialPPhi,
                momentumScale, normalizedKillingCap,
                initialKillingTensor, killingTensorScale,
                normalizedKillingTensorCap, selectedState,
                selectedTrialError, selectedNormalizedHamiltonian,
                selectedNormalizedPTDrift,
                selectedNormalizedPPhiDrift,
                selectedNormalizedKillingTensorDrift)) return false;
        out.evaluations += selectedFraction == 0.0 ? 0u : 1u;
        out.maxTrialError = max(out.maxTrialError, selectedTrialError);
        out.maxNormalizedHamiltonian = max(out.maxNormalizedHamiltonian,
                                           selectedNormalizedHamiltonian);
        out.maxNormalizedPTDrift = max(out.maxNormalizedPTDrift,
                                       selectedNormalizedPTDrift);
        out.maxNormalizedPPhiDrift = max(out.maxNormalizedPPhiDrift,
                                         selectedNormalizedPPhiDrift);
        out.maxNormalizedKillingTensorDrift = max(
            out.maxNormalizedKillingTensorDrift,
            selectedNormalizedKillingTensorDrift
        );
        float selectedRadius = 0.0;
        if (!kerr_ks_cartesian_radius_residual(selectedState, a,
                                               surfaceRadius,
                                               selectedResidual,
                                               selectedRadius)) return false;
    } else if (abs(rightResidual) > eventRadiusTolerance) {
        for (uint iteration = 0u; iteration < rootIterationBudget; ++iteration) {
            float middleFraction = 0.5 * (leftFraction + rightFraction);
            KerrKSCartState middleState;
            float middleError = 0.0;
            float middleNormalizedHamiltonian = 0.0;
            float middleNormalizedPTDrift = 0.0;
            float middleNormalizedPPhiDrift = 0.0;
            float middleNormalizedKillingTensorDrift = 0.0;
            if (!kerr_ks_cartesian_direct_fractional_dp5(
                    parentStart, parentStep, middleFraction, a, mass,
                    absoluteToleranceX, absoluteToleranceP, relativeTolerance,
                    normalizedHamiltonianCap, initialPT, initialPPhi,
                    momentumScale, normalizedKillingCap,
                    initialKillingTensor, killingTensorScale,
                    normalizedKillingTensorCap, middleState,
                    middleError, middleNormalizedHamiltonian,
                    middleNormalizedPTDrift,
                    middleNormalizedPPhiDrift,
                    middleNormalizedKillingTensorDrift)) return false;
            out.evaluations += 1u;
            out.maxTrialError = max(out.maxTrialError, middleError);
            out.maxNormalizedHamiltonian = max(
                out.maxNormalizedHamiltonian, middleNormalizedHamiltonian
            );
            out.maxNormalizedPTDrift = max(
                out.maxNormalizedPTDrift, middleNormalizedPTDrift
            );
            out.maxNormalizedPPhiDrift = max(
                out.maxNormalizedPPhiDrift, middleNormalizedPPhiDrift
            );
            out.maxNormalizedKillingTensorDrift = max(
                out.maxNormalizedKillingTensorDrift,
                middleNormalizedKillingTensorDrift
            );
            out.rootIterations = iteration + 1u;
            float middleResidual = 0.0;
            float middleRadius = 0.0;
            if (!kerr_ks_cartesian_radius_residual(middleState, a,
                                                   surfaceRadius,
                                                   middleResidual,
                                                   middleRadius)) return false;
            selectedFraction = middleFraction;
            selectedState = middleState;
            selectedResidual = middleResidual;
            if (abs(middleResidual) <= eventRadiusTolerance) break;

            bool leftMiddleSignChange =
                (leftResidual < 0.0 && middleResidual > 0.0) ||
                (leftResidual > 0.0 && middleResidual < 0.0);
            if (leftMiddleSignChange) {
                rightFraction = middleFraction;
                rightResidual = middleResidual;
            } else {
                leftFraction = middleFraction;
                leftResidual = middleResidual;
            }
        }
    }

    // Required final direct rerun: classification never consumes an
    // interpolated or stale bisection state.
    float selectedTrialError = 0.0;
    float selectedNormalizedHamiltonian = 0.0;
    float selectedNormalizedPTDrift = 0.0;
    float selectedNormalizedPPhiDrift = 0.0;
    float selectedNormalizedKillingTensorDrift = 0.0;
    if (!kerr_ks_cartesian_direct_fractional_dp5(
            parentStart, parentStep, selectedFraction, a, mass,
            absoluteToleranceX, absoluteToleranceP, relativeTolerance,
            normalizedHamiltonianCap, initialPT, initialPPhi,
            momentumScale, normalizedKillingCap,
            initialKillingTensor, killingTensorScale,
            normalizedKillingTensorCap, selectedState,
            selectedTrialError, selectedNormalizedHamiltonian,
            selectedNormalizedPTDrift,
            selectedNormalizedPPhiDrift,
            selectedNormalizedKillingTensorDrift)) return false;
    out.evaluations += selectedFraction == 0.0 ? 0u : 1u;
    out.maxTrialError = max(out.maxTrialError, selectedTrialError);
    out.maxNormalizedHamiltonian = max(out.maxNormalizedHamiltonian,
                                       selectedNormalizedHamiltonian);
    out.maxNormalizedPTDrift = max(out.maxNormalizedPTDrift,
                                   selectedNormalizedPTDrift);
    out.maxNormalizedPPhiDrift = max(out.maxNormalizedPPhiDrift,
                                     selectedNormalizedPPhiDrift);
    out.maxNormalizedKillingTensorDrift = max(
        out.maxNormalizedKillingTensorDrift,
        selectedNormalizedKillingTensorDrift
    );
    float selectedRadius = 0.0;
    if (!kerr_ks_cartesian_radius_residual(selectedState, a, surfaceRadius,
                                           selectedResidual,
                                           selectedRadius)) return false;
    if (abs(selectedResidual) > eventRadiusTolerance) return false;

    out.found = 1u;
    out.fraction = selectedFraction;
    out.residual = selectedResidual;
    out.state = selectedState;
    return true;
}

#if (defined(BH_ENABLE_KS_CERTIFIED_EVENT_CORE) && \
     (BH_ENABLE_KS_CERTIFIED_EVENT_CORE)) || \
    (defined(BH_ENABLE_KS_CERTIFIED_EVENT_PROBE) && \
     (BH_ENABLE_KS_CERTIFIED_EVENT_PROBE))
// KS-GEO-4A0 earliest-event certificate core.  The dedicated probe owns its
// large diagnostic ABI; the opt-in Cartesian-KS primary candidate reuses only
// this fail-closed root certificate.  It proves roots of the declared
// binary32 cubic-Hermite position interpolant, not the unknown continuum
// geodesic.  Direct fractional DP5 remains a separate commit check.
constant uint KerrKSCertStatusInvalidV1 = 0u;
constant uint KerrKSCertStatusNoneV1 = 1u;
constant uint KerrKSCertStatusEventV1 = 2u;
constant uint KerrKSCertStatusAmbiguousV1 = 3u;
constant uint KerrKSCertEventNoneV1 = 0u;
constant uint KerrKSCertEventHorizonV1 = 1u;
constant uint KerrKSCertEventEscapeV1 = 2u;
constant uint KerrKSCertEventDiskV1 = 3u;
constant uint KerrKSCertMaximumDepthV1 = 48u;
constant uint KerrKSCertStackCapacityV1 = 64u;
constant uint KerrKSCertMaximumRootsV1 = 6u;

struct KerrKSCertIntervalV1 {
    // Each endpoint is a normalized float-float expansion (hi, lo).  The
    // represented interval is [lo.x + lo.y, hi.x + hi.y].  Binary32 alone
    // cannot resolve a 2^-42 affine bracket; the error-free transforms below
    // retain roughly 48 significant bits and widen every rounded low limb.
    float2 lo;
    float2 hi;
};

struct KerrKSCertPolynomialV1 {
    KerrKSCertIntervalV1 coefficient[7];
    uint degree;
};

struct KerrKSCertNodeV1 {
    KerrKSCertIntervalV1 coefficient[7];
    ulong numerator;
    uint depth;
    uint degree;
};

struct KerrKSCertBracketV1 {
    ulong loNumerator;
    ulong hiNumerator;
    uint depth;
    uint valid;
};

struct KerrKSCertHermiteScalarV1 {
    float value0;
    float value1;
    float derivative0;
    float derivative1;
    uint valid;
};

struct KerrKSCertFixedSurfaceV1 {
    float3 position0;
    float3 position1;
    float3 derivative0;
    float3 derivative1;
    float spin;
    float radius;
    uint valid;
};

struct KerrKSCertRootSetV1 {
    uint status;
    uint count;
    uint visited;
    uint maximumDepth;
    uint uncertainNodes;
    uint endpointRoots;
    uint _reserved0;
    uint _reserved1;
    float4 terminalDebug;
    KerrKSCertBracketV1 root[KerrKSCertMaximumRootsV1];
};

struct KerrKSCertThinResultV1 {
    uint status;
    uint eventKind;
    uint candidateMask;
    uint reasonMask;
    uint visited;
    uint maximumDepth;
    uint uncertainNodes;
    uint diskRootCount;
    float4 terminalDebug;
    KerrKSCertBracketV1 horizon;
    KerrKSCertBracketV1 escape;
    KerrKSCertBracketV1 selected;
    KerrKSCertBracketV1 disk[3];
};

static inline KerrKSCertIntervalV1
kerr_ks_cert_exact_interval_v1(float value) {
    KerrKSCertIntervalV1 result;
    result.lo = float2(value, 0.0);
    result.hi = float2(value, 0.0);
    return result;
}

static inline bool kerr_ks_cert_dd_component_v1(float value) {
    return isfinite(value) &&
           (value == 0.0 || abs(value) >= FLT_MIN);
}

static inline bool kerr_ks_cert_dd_finite_v1(float2 value) {
    return kerr_ks_cert_dd_component_v1(value.x) &&
           kerr_ks_cert_dd_component_v1(value.y);
}

static inline int kerr_ks_cert_dd_compare_v1(
    float2 first,
    float2 second) {
    if (first.x < second.x) return -1;
    if (first.x > second.x) return 1;
    if (first.y < second.y) return -1;
    if (first.y > second.y) return 1;
    return 0;
}

static inline bool kerr_ks_cert_dd_exact_zero_v1(float2 value) {
    return value.x == 0.0 && value.y == 0.0;
}

static inline bool kerr_ks_cert_flush_subnormal_v1(
    thread float& value) {
    if (!isfinite(value)) return false;
    if (value != 0.0 && abs(value) < FLT_MIN) value = 0.0;
    return true;
}

static inline bool kerr_ks_cert_two_sum_v1(
    float a,
    float b,
    thread float2& out) {
    float sum = a + b;
    if (!isfinite(sum)) return false;
    // Apple GPU FTZ can erase a subnormal sum or EFT residual.  The caller's
    // outward normal-quantum reserve accounts for each erased subordinate
    // quantity.  A leading multiplication underflow remains separately
    // forbidden by product_representable_v1.
    if ((sum == 0.0 && a != -b) ||
        (sum != 0.0 && abs(sum) < FLT_MIN)) {
        out = float2(0.0);
        return true;
    }
    float virtualB = sum - a;
    float error = (a - (sum - virtualB)) + (b - virtualB);
    if (!kerr_ks_cert_flush_subnormal_v1(virtualB) ||
        !kerr_ks_cert_flush_subnormal_v1(error) ||
        !kerr_ks_cert_dd_component_v1(sum)) return false;
    out = float2(sum, error);
    return true;
}

static inline bool kerr_ks_cert_product_representable_v1(
    float a,
    float b,
    float product) {
    if (!isfinite(product)) return false;
    if (a != 0.0 && b != 0.0 &&
        (product == 0.0 || abs(product) < FLT_MIN)) return false;
    return product == 0.0 || abs(product) >= FLT_MIN;
}

// The QD-style operation returns a normalized two-limb approximation.  The
// caller widens the low limb; no approximate endpoint is used as a proof
// before that outward step.
static inline bool kerr_ks_cert_dd_add_raw_v1(
    float2 a,
    float2 b,
    thread float2& out) {
    if (!kerr_ks_cert_dd_finite_v1(a) ||
        !kerr_ks_cert_dd_finite_v1(b)) return false;
    float2 highSum;
    float2 lowSum;
    if (!kerr_ks_cert_two_sum_v1(a.x, b.x, highSum) ||
        !kerr_ks_cert_two_sum_v1(a.y, b.y, lowSum)) return false;
    float carry = highSum.y + lowSum.x;
    if (!kerr_ks_cert_flush_subnormal_v1(carry)) return false;
    float2 first;
    if (!kerr_ks_cert_two_sum_v1(
            highSum.x, carry, first)) return false;
    float remainder = first.y + lowSum.y;
    if (!kerr_ks_cert_flush_subnormal_v1(remainder)) return false;
    return kerr_ks_cert_two_sum_v1(first.x, remainder, out);
}

static inline bool kerr_ks_cert_dd_mul_raw_v1(
    float2 a,
    float2 b,
    thread float2& out) {
    if (!kerr_ks_cert_dd_finite_v1(a) ||
        !kerr_ks_cert_dd_finite_v1(b)) return false;
    float product = a.x * b.x;
    float error = fma(a.x, b.x, -product);
    float cross0 = a.x * b.y;
    float cross1 = a.y * b.x;
    float lowProduct = a.y * b.y;
    // The leading product must be a finite normal (unless one leading limb is
    // exactly zero).  Up to four subordinate contributions can fall below
    // FLT_MIN under device FTZ: the FMA residual, two cross terms, and the
    // low-low term.  They are replaced by zero here and charged individually
    // to dd_widen's four normal-quantum outward reserve.
    if (!kerr_ks_cert_product_representable_v1(
            a.x, b.x, product) ||
        !kerr_ks_cert_dd_component_v1(product) ||
        !isfinite(error) || !isfinite(cross0) ||
        !isfinite(cross1) || !isfinite(lowProduct)) return false;
    if (error != 0.0 && abs(error) < FLT_MIN) error = 0.0;
    if (cross0 != 0.0 && abs(cross0) < FLT_MIN) cross0 = 0.0;
    if (cross1 != 0.0 && abs(cross1) < FLT_MIN) cross1 = 0.0;
    if (lowProduct != 0.0 && abs(lowProduct) < FLT_MIN) {
        lowProduct = 0.0;
    }
    if (!kerr_ks_cert_dd_component_v1(error) ||
        !kerr_ks_cert_dd_component_v1(cross0) ||
        !kerr_ks_cert_dd_component_v1(cross1) ||
        !kerr_ks_cert_dd_component_v1(lowProduct)) return false;
    float2 cross;
    if (!kerr_ks_cert_two_sum_v1(cross0, cross1, cross)) return false;
    float correction = error + cross.x;
    if (!kerr_ks_cert_flush_subnormal_v1(correction)) return false;
    float2 first;
    if (!kerr_ks_cert_two_sum_v1(
            product, correction, first)) return false;
    float remainder = first.y + cross.y;
    if (!kerr_ks_cert_flush_subnormal_v1(remainder)) return false;
    remainder += lowProduct;
    if (!kerr_ks_cert_flush_subnormal_v1(remainder)) return false;
    return kerr_ks_cert_two_sum_v1(first.x, remainder, out);
}

static inline bool kerr_ks_cert_dd_dyadic_v1(
    ulong numerator,
    uint depth,
    thread float2& out) {
    if (depth > KerrKSCertMaximumDepthV1 ||
        numerator > (1ul << depth)) return false;
    if (numerator == 0ul) {
        out = float2(0.0);
        return true;
    }
    if (numerator == (1ul << depth)) {
        out = float2(1.0, 0.0);
        return true;
    }
    uint low = uint(numerator & 0xfffffful);
    uint high = uint(numerator >> 24u);
    float highPart = ldexp(float(high), int(24u) - int(depth));
    float lowPart = ldexp(float(low), -int(depth));
    if (!kerr_ks_cert_dd_component_v1(highPart) ||
        !kerr_ks_cert_dd_component_v1(lowPart)) return false;
    return kerr_ks_cert_two_sum_v1(highPart, lowPart, out);
}

static inline bool kerr_ks_cert_dd_scale_float_raw_v1(
    float2 value,
    float scale,
    thread float2& out) {
    return kerr_ks_cert_dd_mul_raw_v1(
        value, float2(scale, 0.0), out
    );
}

static inline bool kerr_ks_cert_hermite_dyadic_value_v1(
    KerrKSCertHermiteScalarV1 hermite,
    ulong numerator,
    uint depth,
    thread float2& valueOut) {
    valueOut = float2(0.0);
    if (hermite.valid == 0u ||
        !isfinite(hermite.value0) || !isfinite(hermite.value1) ||
        !isfinite(hermite.derivative0) ||
        !isfinite(hermite.derivative1)) return false;
    const float factors2[4] = {-3.0, -2.0, 3.0, -1.0};
    const float factors3[4] = {2.0, 1.0, -2.0, 1.0};
    const float values[4] = {
        hermite.value0, hermite.derivative0,
        hermite.value1, hermite.derivative1
    };
    float2 coefficient[4] = {
        float2(hermite.value0, 0.0),
        float2(hermite.derivative0, 0.0),
        float2(0.0), float2(0.0)
    };
    for (uint index = 0u; index < 4u; ++index) {
        float2 term2;
        float2 term3;
        float2 sum2;
        float2 sum3;
        if (!kerr_ks_cert_dd_scale_float_raw_v1(
                float2(values[index], 0.0),
                factors2[index], term2) ||
            !kerr_ks_cert_dd_scale_float_raw_v1(
                float2(values[index], 0.0),
                factors3[index], term3) ||
            !kerr_ks_cert_dd_add_raw_v1(
                coefficient[2], term2, sum2) ||
            !kerr_ks_cert_dd_add_raw_v1(
                coefficient[3], term3, sum3)) return false;
        coefficient[2] = sum2;
        coefficient[3] = sum3;
    }
    float2 fraction;
    if (!kerr_ks_cert_dd_dyadic_v1(
            numerator, depth, fraction)) return false;
    float2 value = coefficient[3];
    for (int index = 2; index >= 0; --index) {
        float2 product;
        float2 sum;
        if (!kerr_ks_cert_dd_mul_raw_v1(
                value, fraction, product) ||
            !kerr_ks_cert_dd_add_raw_v1(
                product, coefficient[index], sum)) return false;
        value = sum;
    }
    valueOut = value;
    return true;
}

static inline bool kerr_ks_cert_binary32_integer_v1(
    float value,
    thread long& significand,
    thread int& exponent) {
    uint bits = as_type<uint>(value);
    uint exponentBits = (bits >> 23u) & 0xffu;
    uint fractionBits = bits & 0x7fffffu;
    if (exponentBits == 0xffu) return false;
    if (exponentBits == 0u) {
        if (fractionBits != 0u) return false;
        significand = 0l;
        exponent = 0;
        return true;
    }
    long magnitude = long(0x800000u | fractionBits);
    significand = (bits & 0x80000000u) != 0u
        ? -magnitude : magnitude;
    // binary32 normal: significand * 2^(unbiasedExponent - 23).
    exponent = int(exponentBits) - 150;
    return true;
}

static inline bool kerr_ks_cert_binary32_weighted_sum_zero_v1(
    thread const float* values,
    thread const int* weights,
    uint count) {
    if (count == 0u || count > 8u) return false;
    long significands[8];
    int exponents[8];
    int minimumExponent = 0;
    bool haveNonzero = false;
    for (uint index = 0u; index < count; ++index) {
        if (!kerr_ks_cert_binary32_integer_v1(
                values[index], significands[index],
                exponents[index])) return false;
        if (weights[index] == 0 || significands[index] == 0l) continue;
        if (!haveNonzero || exponents[index] < minimumExponent) {
            minimumExponent = exponents[index];
        }
        haveNonzero = true;
    }
    if (!haveNonzero) return true;

    long total = 0l;
    const ulong signedMaximum = 0x7ffffffffffffffful;
    for (uint index = 0u; index < count; ++index) {
        if (weights[index] == 0 || significands[index] == 0l) continue;
        int shift = exponents[index] - minimumExponent;
        if (shift < 0 || shift > 38) return false;
        long signedWeight = long(weights[index]);
        ulong significandMagnitude = ulong(
            significands[index] < 0l
                ? -significands[index] : significands[index]
        );
        ulong weightMagnitude = ulong(
            signedWeight < 0l ? -signedWeight : signedWeight
        );
        if (weightMagnitude == 0ul ||
            significandMagnitude >
                (signedMaximum >> uint(shift)) / weightMagnitude) {
            return false;
        }
        long term = significands[index] * signedWeight;
        term *= long(1ul << uint(shift));
        if ((term > 0l && total > long(signedMaximum) - term) ||
            (term < 0l && total < -long(signedMaximum) - term)) {
            return false;
        }
        total += term;
    }
    return total == 0l;
}

static inline bool kerr_ks_cert_hermite_proven_linear_v1(
    KerrKSCertHermiteScalarV1 hermite) {
    if (hermite.valid == 0u ||
        !isfinite(hermite.value0) || !isfinite(hermite.value1) ||
        !isfinite(hermite.derivative0) ||
        !isfinite(hermite.derivative1)) return false;
    const float equalDerivativeValues[2] = {
        hermite.derivative0, hermite.derivative1
    };
    const int equalDerivativeWeights[2] = {1, -1};
    const float secantValues[3] = {
        hermite.derivative0, hermite.value1, hermite.value0
    };
    const int secantWeights[3] = {1, -1, 1};
    return kerr_ks_cert_binary32_weighted_sum_zero_v1(
               equalDerivativeValues, equalDerivativeWeights, 2u
           ) &&
           kerr_ks_cert_binary32_weighted_sum_zero_v1(
               secantValues, secantWeights, 3u
           );
}

static inline bool kerr_ks_cert_hermite_exact_dyadic_zero_v1(
    KerrKSCertHermiteScalarV1 hermite,
    ulong numerator,
    uint depth,
    thread bool& exactZero) {
    exactZero = false;
    if (hermite.valid == 0u || depth > KerrKSCertMaximumDepthV1 ||
        numerator > (1ul << depth)) return false;
    if (numerator == 0ul) {
        exactZero = hermite.value0 == 0.0;
        return true;
    }
    if (numerator == (1ul << depth)) {
        exactZero = hermite.value1 == 0.0;
        return true;
    }

    // Reduce the dyadic before recognizing the sole interior point for which
    // this v1 certificate carries a compact, exact binary32 proof.  At s=1/2,
    //
    //   8 H(s) = 4 value0 + 4 value1 + derivative0 - derivative1.
    //
    // The helper below decomposes every binary32 operand into an integer
    // significand times a power of two and performs the aligned signed sum in
    // checked int64 arithmetic.  A two-limb floating result of (0,0) is never
    // used as exact-zero provenance.
    ulong reducedNumerator = numerator;
    uint reducedDepth = depth;
    while ((reducedNumerator & 1ul) == 0ul && reducedDepth > 0u) {
        reducedNumerator >>= 1u;
        reducedDepth -= 1u;
    }
    if (reducedDepth != 1u || reducedNumerator != 1ul) return true;

    const float values[4] = {
        hermite.value0, hermite.value1,
        hermite.derivative0, hermite.derivative1
    };
    const int weights[4] = {4, 4, 1, -1};
    exactZero = kerr_ks_cert_binary32_weighted_sum_zero_v1(
        values, weights, 4u
    );
    return true;
}

static inline bool
kerr_ks_cert_hermite_exact_dyadic_derivative_zero_v1(
    KerrKSCertHermiteScalarV1 hermite,
    ulong numerator,
    uint depth,
    thread bool& exactDerivativeZero) {
    exactDerivativeZero = false;
    if (hermite.valid == 0u || depth > KerrKSCertMaximumDepthV1 ||
        numerator > (1ul << depth)) return false;
    if (numerator == 0ul) {
        exactDerivativeZero = hermite.derivative0 == 0.0;
        return true;
    }
    if (numerator == (1ul << depth)) {
        exactDerivativeZero = hermite.derivative1 == 0.0;
        return true;
    }
    ulong reducedNumerator = numerator;
    uint reducedDepth = depth;
    while ((reducedNumerator & 1ul) == 0ul && reducedDepth > 0u) {
        reducedNumerator >>= 1u;
        reducedDepth -= 1u;
    }
    if (reducedDepth != 1u || reducedNumerator != 1ul) return true;

    // At s=1/2:
    //   4 H'(s) = -6 value0 + 6 value1 - derivative0 - derivative1.
    // As with value provenance, this is checked by aligned signed-integer
    // arithmetic over the uploaded binary32 bit patterns.
    const float values[4] = {
        hermite.value0, hermite.value1,
        hermite.derivative0, hermite.derivative1
    };
    const int weights[4] = {-6, 6, -1, -1};
    exactDerivativeZero =
        kerr_ks_cert_binary32_weighted_sum_zero_v1(
            values, weights, 4u
        );
    return true;
}

static inline bool kerr_ks_cert_fixed_surface_dyadic_value_v1(
    KerrKSCertFixedSurfaceV1 surface,
    ulong numerator,
    uint depth,
    thread float2& valueOut) {
    valueOut = float2(0.0);
    if (surface.valid == 0u || !all(isfinite(surface.position0)) ||
        !all(isfinite(surface.position1)) ||
        !all(isfinite(surface.derivative0)) ||
        !all(isfinite(surface.derivative1)) ||
        !isfinite(surface.spin) || !(surface.radius > 0.0) ||
        !isfinite(surface.radius)) return false;
    float2 position[3];
    for (uint axis = 0u; axis < 3u; ++axis) {
        KerrKSCertHermiteScalarV1 component;
        component.value0 = surface.position0[axis];
        component.value1 = surface.position1[axis];
        component.derivative0 = surface.derivative0[axis];
        component.derivative1 = surface.derivative1[axis];
        component.valid = 1u;
        if (!kerr_ks_cert_hermite_dyadic_value_v1(
                component, numerator, depth, position[axis])) return false;
    }
    float2 radius = float2(surface.radius, 0.0);
    float2 spin = float2(surface.spin, 0.0);
    float2 radius2;
    float2 spin2;
    float2 radius4;
    float2 spin2Radius2;
    float2 value;
    if (!kerr_ks_cert_dd_mul_raw_v1(radius, radius, radius2) ||
        !kerr_ks_cert_dd_mul_raw_v1(spin, spin, spin2) ||
        !kerr_ks_cert_dd_mul_raw_v1(radius2, radius2, radius4) ||
        !kerr_ks_cert_dd_mul_raw_v1(
            spin2, radius2, spin2Radius2) ||
        !kerr_ks_cert_dd_add_raw_v1(
            radius4, spin2Radius2, value)) return false;
#if defined(BH_KS_CERT_EVENT_MUTATE_SPHERICAL_RADIUS) && \
    (BH_KS_CERT_EVENT_MUTATE_SPHERICAL_RADIUS)
    value = radius2;
    radius2 = float2(1.0, 0.0);
    spin2 = float2(0.0);
#endif
    for (uint axis = 0u; axis < 3u; ++axis) {
        float2 square;
        float2 scaled;
        float2 next;
        if (!kerr_ks_cert_dd_mul_raw_v1(
                position[axis], position[axis], square) ||
            !kerr_ks_cert_dd_mul_raw_v1(
                radius2, square, scaled) ||
            !kerr_ks_cert_dd_add_raw_v1(
                value, -scaled, next)) return false;
        value = next;
        if (axis == 2u) {
            if (!kerr_ks_cert_dd_mul_raw_v1(
                    spin2, square, scaled) ||
                !kerr_ks_cert_dd_add_raw_v1(
                    value, -scaled, next)) return false;
            value = next;
        }
    }
    valueOut = value;
    return true;
}

static inline bool kerr_ks_cert_fixed_surface_exact_dyadic_zero_v1(
    KerrKSCertFixedSurfaceV1 surface,
    ulong numerator,
    uint depth,
    thread bool& exactZero) {
    exactZero = false;
    if (surface.valid == 0u || depth > KerrKSCertMaximumDepthV1 ||
        numerator > (1ul << depth) ||
        !(surface.radius > 0.0) || !isfinite(surface.radius)) return false;
    if (surface.spin != 0.0) return true;

    // This validation-only v1 proof deliberately recognizes only
    // axis-aligned Schwarzschild surface points.  It is sufficient for the
    // endpoint-ownership fixtures while remaining a real exact proof:
    // two coordinates are proven zero and the remaining coordinate is proven
    // exactly +/-radius from binary32 integer significands.  General oblate
    // Kerr equality is left ambiguous rather than inferred from float-float
    // cancellation.
    ulong reducedNumerator = numerator;
    uint reducedDepth = depth;
    while ((reducedNumerator & 1ul) == 0ul && reducedDepth > 0u) {
        reducedNumerator >>= 1u;
        reducedDepth -= 1u;
    }
    bool endpoint0 = numerator == 0ul;
    bool endpoint1 = numerator == (1ul << depth);
    bool midpoint = reducedDepth == 1u && reducedNumerator == 1ul;
    if (!endpoint0 && !endpoint1 && !midpoint) return true;

    const float value0[3] = {
        surface.position0.x, surface.position0.y, surface.position0.z
    };
    const float value1[3] = {
        surface.position1.x, surface.position1.y, surface.position1.z
    };
    const float derivative0[3] = {
        surface.derivative0.x,
        surface.derivative0.y,
        surface.derivative0.z
    };
    const float derivative1[3] = {
        surface.derivative1.x,
        surface.derivative1.y,
        surface.derivative1.z
    };
    bool coordinateZero[3] = {false, false, false};
    bool coordinatePositiveRadius[3] = {false, false, false};
    bool coordinateNegativeRadius[3] = {false, false, false};
    for (uint axis = 0u; axis < 3u; ++axis) {
        if (endpoint0 || endpoint1) {
            float coordinate = endpoint0 ? value0[axis] : value1[axis];
            coordinateZero[axis] = coordinate == 0.0;
            coordinatePositiveRadius[axis] =
                coordinate == surface.radius;
            coordinateNegativeRadius[axis] =
                coordinate == -surface.radius;
        } else {
            const float zeroValues[4] = {
                value0[axis], value1[axis],
                derivative0[axis], derivative1[axis]
            };
            const int zeroWeights[4] = {4, 4, 1, -1};
            coordinateZero[axis] =
                kerr_ks_cert_binary32_weighted_sum_zero_v1(
                    zeroValues, zeroWeights, 4u
                );
            const float radiusValues[5] = {
                value0[axis], value1[axis],
                derivative0[axis], derivative1[axis],
                surface.radius
            };
            const int positiveWeights[5] = {4, 4, 1, -1, -8};
            const int negativeWeights[5] = {4, 4, 1, -1, 8};
            coordinatePositiveRadius[axis] =
                kerr_ks_cert_binary32_weighted_sum_zero_v1(
                    radiusValues, positiveWeights, 5u
                );
            coordinateNegativeRadius[axis] =
                kerr_ks_cert_binary32_weighted_sum_zero_v1(
                    radiusValues, negativeWeights, 5u
                );
        }
    }
    for (uint axis = 0u; axis < 3u; ++axis) {
        uint firstOther = (axis + 1u) % 3u;
        uint secondOther = (axis + 2u) % 3u;
        if ((coordinatePositiveRadius[axis] ||
             coordinateNegativeRadius[axis]) &&
            coordinateZero[firstOther] &&
            coordinateZero[secondOther]) {
            exactZero = true;
            break;
        }
    }
    return true;
}

static inline bool kerr_ks_cert_dd_widen_v1(
    float2 value,
    bool upward,
    thread float2& out);
static inline bool kerr_ks_cert_interval_finite_v1(
    KerrKSCertIntervalV1 value);
static __attribute__((noinline)) bool
kerr_ks_cert_interval_add_v1(
    KerrKSCertIntervalV1 a,
    KerrKSCertIntervalV1 b,
    thread KerrKSCertIntervalV1& out);
static __attribute__((noinline)) bool
kerr_ks_cert_interval_sub_v1(
    KerrKSCertIntervalV1 a,
    KerrKSCertIntervalV1 b,
    thread KerrKSCertIntervalV1& out);
static __attribute__((noinline)) bool
kerr_ks_cert_interval_mul_v1(
    KerrKSCertIntervalV1 a,
    KerrKSCertIntervalV1 b,
    thread KerrKSCertIntervalV1& out);
static inline bool kerr_ks_cert_interval_ratio_v1(
    uint numerator,
    uint denominator,
    thread KerrKSCertIntervalV1& out);
static inline bool kerr_ks_cert_hermite_power_v1(
    float value0,
    float value1,
    float derivative0,
    float derivative1,
    thread KerrKSCertPolynomialV1& out);
static __attribute__((noinline)) bool
kerr_ks_cert_hermite_dyadic_interval_v1(
    KerrKSCertHermiteScalarV1 hermite,
    ulong numerator,
    uint depth,
    thread KerrKSCertIntervalV1& out);
static __attribute__((noinline)) bool
kerr_ks_cert_hermite_dyadic_interval_evidence_v1(
    KerrKSCertHermiteScalarV1 hermite,
    ulong numerator,
    uint depth,
    thread bool& usedLinear,
    thread KerrKSCertIntervalV1& out);

static __attribute__((noinline)) bool
kerr_ks_cert_fixed_surface_dyadic_interval_v1(
    KerrKSCertFixedSurfaceV1 surface,
    ulong numerator,
    uint depth,
    thread KerrKSCertIntervalV1& out) {
    if (surface.valid == 0u || !all(isfinite(surface.position0)) ||
        !all(isfinite(surface.position1)) ||
        !all(isfinite(surface.derivative0)) ||
        !all(isfinite(surface.derivative1)) ||
        !isfinite(surface.spin) || !(surface.radius > 0.0) ||
        !isfinite(surface.radius)) return false;
    KerrKSCertIntervalV1 position[3];
    for (uint axis = 0u; axis < 3u; ++axis) {
        KerrKSCertHermiteScalarV1 component;
        component.value0 = surface.position0[axis];
        component.value1 = surface.position1[axis];
        component.derivative0 = surface.derivative0[axis];
        component.derivative1 = surface.derivative1[axis];
        component.valid = 1u;
        if (!kerr_ks_cert_hermite_dyadic_interval_v1(
                component, numerator, depth, position[axis])) return false;
    }
    KerrKSCertIntervalV1 radius =
        kerr_ks_cert_exact_interval_v1(surface.radius);
    KerrKSCertIntervalV1 spin =
        kerr_ks_cert_exact_interval_v1(surface.spin);
    KerrKSCertIntervalV1 radius2;
    KerrKSCertIntervalV1 spin2;
    KerrKSCertIntervalV1 radialTerm;
    if (!kerr_ks_cert_interval_mul_v1(radius, radius, radius2) ||
        !kerr_ks_cert_interval_mul_v1(spin, spin, spin2) ||
        !kerr_ks_cert_interval_add_v1(
            radius2, spin2, radialTerm)) return false;
#if defined(BH_KS_CERT_EVENT_MUTATE_SPHERICAL_RADIUS) && \
    (BH_KS_CERT_EVENT_MUTATE_SPHERICAL_RADIUS)
    radialTerm = radius2;
    spin2 = kerr_ks_cert_exact_interval_v1(0.0);
#endif
    KerrKSCertIntervalV1 zSquare =
        kerr_ks_cert_exact_interval_v1(0.0);
    for (uint axis = 0u; axis < 3u; ++axis) {
        KerrKSCertIntervalV1 square;
        KerrKSCertIntervalV1 next;
        if (!kerr_ks_cert_interval_mul_v1(
                position[axis], position[axis], square) ||
            !kerr_ks_cert_interval_sub_v1(
                radialTerm, square, next)) return false;
        radialTerm = next;
        if (axis == 2u) zSquare = square;
    }
#if defined(BH_KS_CERT_EVENT_MUTATE_SPHERICAL_RADIUS) && \
    (BH_KS_CERT_EVENT_MUTATE_SPHERICAL_RADIUS)
    out = radialTerm;
#else
    KerrKSCertIntervalV1 value;
    KerrKSCertIntervalV1 zScaled;
    if (!kerr_ks_cert_interval_mul_v1(
            radius2, radialTerm, value) ||
        !kerr_ks_cert_interval_mul_v1(
            spin2, zSquare, zScaled) ||
        !kerr_ks_cert_interval_sub_v1(
            value, zScaled, out)) return false;
#endif
    return kerr_ks_cert_interval_finite_v1(out);
}

static __attribute__((noinline)) bool
kerr_ks_cert_hermite_dyadic_interval_evidence_v1(
    KerrKSCertHermiteScalarV1 hermite,
    ulong numerator,
    uint depth,
    thread bool& usedLinear,
    thread KerrKSCertIntervalV1& out) {
    usedLinear = false;
    if (hermite.valid == 0u || depth > KerrKSCertMaximumDepthV1 ||
        numerator > (1ul << depth) ||
        !isfinite(hermite.value0) || !isfinite(hermite.value1) ||
        !isfinite(hermite.derivative0) ||
        !isfinite(hermite.derivative1)) return false;
    if (numerator == 0ul) {
        out = kerr_ks_cert_exact_interval_v1(hermite.value0);
        return true;
    }
    if (numerator == (1ul << depth)) {
        out = kerr_ks_cert_exact_interval_v1(hermite.value1);
        return true;
    }
    float2 fractionRaw;
    KerrKSCertIntervalV1 fraction;
    if (!kerr_ks_cert_dd_dyadic_v1(
            numerator, depth, fractionRaw)) return false;
    // depth<=48 splits the numerator into two <=24-bit integers scaled only
    // by powers of two.  Both products and their TwoSum are exact normal
    // binary32 quantities, so the normalized float2 is an exact dyadic point,
    // not an approximation requiring outward widening.
    fraction.lo = fractionRaw;
    fraction.hi = fractionRaw;
    if (!kerr_ks_cert_interval_finite_v1(fraction)) return false;

    bool provenLinear = kerr_ks_cert_hermite_proven_linear_v1(hermite);
    if (provenLinear) {
        usedLinear = true;
        KerrKSCertIntervalV1 delta;
        KerrKSCertIntervalV1 product;
        if (!kerr_ks_cert_interval_sub_v1(
                kerr_ks_cert_exact_interval_v1(hermite.value1),
                kerr_ks_cert_exact_interval_v1(hermite.value0),
                delta) ||
            !kerr_ks_cert_interval_mul_v1(
                delta, fraction, product) ||
            !kerr_ks_cert_interval_add_v1(
                kerr_ks_cert_exact_interval_v1(hermite.value0),
                product, out)) return false;
        return kerr_ks_cert_interval_finite_v1(out);
    }

    // Evaluate the equivalent cubic Bezier form by de Casteljau.  This avoids
    // manufacturing cancellation-wide power coefficients before evaluating
    // a tiny terminal cell.  The controls are exact Hermite identities:
    // P0=v0, P1=v0+d0/3, P2=v1-d1/3, P3=v1.
    KerrKSCertIntervalV1 one =
        kerr_ks_cert_exact_interval_v1(1.0);
    KerrKSCertIntervalV1 oneMinus;
    KerrKSCertIntervalV1 third;
    KerrKSCertIntervalV1 derivative0Third;
    KerrKSCertIntervalV1 derivative1Third;
    if (!kerr_ks_cert_interval_sub_v1(
            one, fraction, oneMinus) ||
        !kerr_ks_cert_interval_ratio_v1(1u, 3u, third) ||
        !kerr_ks_cert_interval_mul_v1(
            kerr_ks_cert_exact_interval_v1(hermite.derivative0),
            third, derivative0Third) ||
        !kerr_ks_cert_interval_mul_v1(
            kerr_ks_cert_exact_interval_v1(hermite.derivative1),
            third, derivative1Third)) return false;
    KerrKSCertIntervalV1 level[4] = {
        kerr_ks_cert_exact_interval_v1(hermite.value0),
        kerr_ks_cert_exact_interval_v1(hermite.value0),
        kerr_ks_cert_exact_interval_v1(hermite.value1),
        kerr_ks_cert_exact_interval_v1(hermite.value1)
    };
    if (!kerr_ks_cert_interval_add_v1(
            level[1], derivative0Third, level[1]) ||
        !kerr_ks_cert_interval_sub_v1(
            level[2], derivative1Third, level[2])) return false;
    for (uint row = 1u; row <= 3u; ++row) {
        uint count = 4u - row;
        for (uint index = 0u; index < count; ++index) {
            KerrKSCertIntervalV1 leftTerm;
            KerrKSCertIntervalV1 rightTerm;
            KerrKSCertIntervalV1 sum;
            if (!kerr_ks_cert_interval_mul_v1(
                    oneMinus, level[index], leftTerm) ||
                !kerr_ks_cert_interval_mul_v1(
                    fraction, level[index + 1u], rightTerm) ||
                !kerr_ks_cert_interval_add_v1(
                    leftTerm, rightTerm, sum)) return false;
            level[index] = sum;
        }
    }
    out = level[0];
    return kerr_ks_cert_interval_finite_v1(out);
}

static __attribute__((noinline)) bool
kerr_ks_cert_hermite_dyadic_interval_v1(
    KerrKSCertHermiteScalarV1 hermite,
    ulong numerator,
    uint depth,
    thread KerrKSCertIntervalV1& out) {
    bool usedLinear = false;
    return kerr_ks_cert_hermite_dyadic_interval_evidence_v1(
        hermite, numerator, depth, usedLinear, out
    );
}

static __attribute__((noinline)) bool
kerr_ks_cert_direct_endpoint_intervals_v1(
    KerrKSCertHermiteScalarV1 hermite,
    KerrKSCertFixedSurfaceV1 fixedSurface,
    ulong numerator,
    uint depth,
    thread KerrKSCertIntervalV1& left,
    thread KerrKSCertIntervalV1& right) {
    if (hermite.valid != 0u) {
        return kerr_ks_cert_hermite_dyadic_interval_v1(
                   hermite, numerator, depth, left) &&
               kerr_ks_cert_hermite_dyadic_interval_v1(
                   hermite, numerator + 1ul, depth, right);
    }
    if (fixedSurface.valid != 0u) {
        return kerr_ks_cert_fixed_surface_dyadic_interval_v1(
                   fixedSurface, numerator, depth, left) &&
               kerr_ks_cert_fixed_surface_dyadic_interval_v1(
                   fixedSurface, numerator + 1ul, depth, right);
    }
    return false;
}

static inline bool kerr_ks_cert_dd_widen_v1(
    float2 value,
    bool upward,
    thread float2& out) {
    if (!kerr_ks_cert_dd_finite_v1(value)) return false;
    out = value;
#if defined(BH_KS_CERT_EVENT_MUTATE_NO_OUTWARD_WIDEN) && \
    (BH_KS_CERT_EVENT_MUTATE_NO_OUTWARD_WIDEN)
    return true;
#else
    // Assumptions: finite normal operands, round-to-nearest binary32, fused
    // FMA, general TwoSum EFT, and no accepted underflow of the leading
    // product.  Add has two low sums plus carry/remainder renormalization.
    // Mul has the exact FMA leading residual, two rounded cross products,
    // their TwoSum, correction/remainder renormalization, and the low-low
    // add.  Four low-limb ULPs cover those rounded low combinations.  In
    // addition, each of the four steps reserves two FLT_MIN quanta.  The
    // resulting eight-normal-quantum reserve covers the six subordinate add
    // combinations or four subordinate mul contributions that may be erased
    // by FTZ, independently of the four-ULP rounding reserve.
    // Every public interval primitive widens immediately; direct polynomial
    // endpoint evaluation is itself interval Horner, not a deferred raw DD.
    float direction = upward ? FLT_MAX : -FLT_MAX;
    float quantum = upward ? 2.0 * FLT_MIN : -2.0 * FLT_MIN;
    for (uint index = 0u; index < 4u; ++index) {
        float byULP = nextafter(out.y, direction);
        float byQuantum = out.y + quantum;
        bool ulpMoved = isfinite(byULP) &&
            (upward ? byULP > out.y : byULP < out.y);
        bool quantumMoved = isfinite(byQuantum) &&
            (upward ? byQuantum > out.y : byQuantum < out.y);
        if (!ulpMoved && !quantumMoved) return false;
        if (upward) {
            float widened = quantumMoved ? byQuantum : byULP;
            float beyondQuantum = quantumMoved
                ? nextafter(byQuantum, direction) : byQuantum;
            if (isfinite(beyondQuantum) && beyondQuantum > widened) {
                widened = beyondQuantum;
            }
            if (ulpMoved) widened = max(widened, byULP);
            out.y = widened;
        } else {
            float widened = quantumMoved ? byQuantum : byULP;
            float beyondQuantum = quantumMoved
                ? nextafter(byQuantum, direction) : byQuantum;
            if (isfinite(beyondQuantum) && beyondQuantum < widened) {
                widened = beyondQuantum;
            }
            if (ulpMoved) widened = min(widened, byULP);
            out.y = widened;
        }
    }
    float2 normalized;
    if (!kerr_ks_cert_two_sum_v1(out.x, out.y, normalized)) return false;
    out = normalized;
    return kerr_ks_cert_dd_finite_v1(out);
#endif
}

static inline bool kerr_ks_cert_interval_exact_zero_v1(
    KerrKSCertIntervalV1 value) {
    return kerr_ks_cert_dd_exact_zero_v1(value.lo) &&
           kerr_ks_cert_dd_exact_zero_v1(value.hi);
}

static inline bool kerr_ks_cert_interval_finite_v1(
    KerrKSCertIntervalV1 value) {
    return kerr_ks_cert_dd_finite_v1(value.lo) &&
           kerr_ks_cert_dd_finite_v1(value.hi) &&
           kerr_ks_cert_dd_compare_v1(value.lo, value.hi) <= 0;
}

static inline bool kerr_ks_cert_interval_strict_positive_v1(
    KerrKSCertIntervalV1 value) {
    return kerr_ks_cert_interval_finite_v1(value) &&
           kerr_ks_cert_dd_compare_v1(value.lo, float2(0.0)) > 0;
}

static inline bool kerr_ks_cert_interval_strict_negative_v1(
    KerrKSCertIntervalV1 value) {
    return kerr_ks_cert_interval_finite_v1(value) &&
           kerr_ks_cert_dd_compare_v1(value.hi, float2(0.0)) < 0;
}

static inline bool kerr_ks_cert_interval_contains_zero_v1(
    KerrKSCertIntervalV1 value) {
    return !kerr_ks_cert_interval_finite_v1(value) ||
           (kerr_ks_cert_dd_compare_v1(
                value.lo, float2(0.0)) <= 0 &&
            kerr_ks_cert_dd_compare_v1(
                value.hi, float2(0.0)) >= 0);
}

static inline bool kerr_ks_cert_interval_add_v1(
    KerrKSCertIntervalV1 a,
    KerrKSCertIntervalV1 b,
    thread KerrKSCertIntervalV1& out) {
    if (!kerr_ks_cert_interval_finite_v1(a) ||
        !kerr_ks_cert_interval_finite_v1(b)) return false;
    if (kerr_ks_cert_interval_exact_zero_v1(a)) {
        out = b;
        return true;
    }
    if (kerr_ks_cert_interval_exact_zero_v1(b)) {
        out = a;
        return true;
    }
    float2 lo;
    float2 hi;
    if (!kerr_ks_cert_dd_add_raw_v1(a.lo, b.lo, lo) ||
        !kerr_ks_cert_dd_add_raw_v1(a.hi, b.hi, hi) ||
        !kerr_ks_cert_dd_widen_v1(lo, false, out.lo) ||
        !kerr_ks_cert_dd_widen_v1(hi, true, out.hi)) return false;
    return kerr_ks_cert_interval_finite_v1(out);
}

static inline bool kerr_ks_cert_interval_negate_v1(
    KerrKSCertIntervalV1 value,
    thread KerrKSCertIntervalV1& out) {
    if (!kerr_ks_cert_interval_finite_v1(value)) return false;
    out.lo = -value.hi;
    out.hi = -value.lo;
    return kerr_ks_cert_interval_finite_v1(out);
}

static inline bool kerr_ks_cert_interval_sub_v1(
    KerrKSCertIntervalV1 a,
    KerrKSCertIntervalV1 b,
    thread KerrKSCertIntervalV1& out) {
    KerrKSCertIntervalV1 negative;
    return kerr_ks_cert_interval_negate_v1(b, negative) &&
           kerr_ks_cert_interval_add_v1(a, negative, out);
}

static inline bool kerr_ks_cert_interval_mul_v1(
    KerrKSCertIntervalV1 a,
    KerrKSCertIntervalV1 b,
    thread KerrKSCertIntervalV1& out) {
    if (!kerr_ks_cert_interval_finite_v1(a) ||
        !kerr_ks_cert_interval_finite_v1(b)) return false;
    if (kerr_ks_cert_interval_exact_zero_v1(a) ||
        kerr_ks_cert_interval_exact_zero_v1(b)) {
        out = kerr_ks_cert_exact_interval_v1(0.0);
        return true;
    }
    // A cancellation enclosure may straddle zero with normal endpoints whose
    // complete product lies below FLT_MIN.  This is not the exact-point FTZ
    // case (which remains fail-closed): zero membership supplies the sign
    // enclosure, and the eight-normal-quantum reserve dominates the complete
    // subnormal product range.
    bool aContainsZero = kerr_ks_cert_interval_contains_zero_v1(a);
    bool bContainsZero = kerr_ks_cert_interval_contains_zero_v1(b);
    float aMagnitude = max(
        abs(a.lo.x) + abs(a.lo.y),
        abs(a.hi.x) + abs(a.hi.y)
    );
    float bMagnitude = max(
        abs(b.lo.x) + abs(b.lo.y),
        abs(b.hi.x) + abs(b.hi.y)
    );
    float aMagnitudeOut = nextafter(aMagnitude, FLT_MAX);
    float bMagnitudeOut = nextafter(bMagnitude, FLT_MAX);
    if (isfinite(aMagnitudeOut) && aMagnitudeOut > aMagnitude) {
        aMagnitude = aMagnitudeOut;
    }
    if (isfinite(bMagnitudeOut) && bMagnitudeOut > bMagnitude) {
        bMagnitude = bMagnitudeOut;
    }
    bool subnormalRange = false;
    if (isfinite(aMagnitude) && isfinite(bMagnitude) &&
        aMagnitude > 0.0 && bMagnitude > 0.0) {
        float rangeProduct = aMagnitude * bMagnitude;
        subnormalRange = isfinite(rangeProduct) &&
            (rangeProduct == 0.0 || abs(rangeProduct) < FLT_MIN);
    }
    if ((aContainsZero || bContainsZero) && subnormalRange) {
        float2 zero = float2(0.0);
        return kerr_ks_cert_dd_widen_v1(zero, false, out.lo) &&
               kerr_ks_cert_dd_widen_v1(zero, true, out.hi) &&
               kerr_ks_cert_interval_finite_v1(out);
    }
    float2 product[4];
    if (!kerr_ks_cert_dd_mul_raw_v1(a.lo, b.lo, product[0]) ||
        !kerr_ks_cert_dd_mul_raw_v1(a.lo, b.hi, product[1]) ||
        !kerr_ks_cert_dd_mul_raw_v1(a.hi, b.lo, product[2]) ||
        !kerr_ks_cert_dd_mul_raw_v1(a.hi, b.hi, product[3])) return false;
    float2 lo = product[0];
    float2 hi = product[0];
    for (uint index = 1u; index < 4u; ++index) {
        if (kerr_ks_cert_dd_compare_v1(product[index], lo) < 0) {
            lo = product[index];
        }
        if (kerr_ks_cert_dd_compare_v1(product[index], hi) > 0) {
            hi = product[index];
        }
    }
    if (!kerr_ks_cert_dd_widen_v1(lo, false, out.lo) ||
        !kerr_ks_cert_dd_widen_v1(hi, true, out.hi)) return false;
    return kerr_ks_cert_interval_finite_v1(out);
}

static inline bool kerr_ks_cert_interval_ratio_v1(
    uint numerator,
    uint denominator,
    thread KerrKSCertIntervalV1& out) {
    // Integer-to-binary32 conversion is exact only through 2^24.
    if (denominator == 0u || denominator > (1u << 24u) ||
        numerator > denominator) return false;
    if (numerator == 0u) {
        out = kerr_ks_cert_exact_interval_v1(0.0);
        return true;
    }
    if (numerator == denominator) {
        out = kerr_ks_cert_exact_interval_v1(1.0);
        return true;
    }
    float denominatorFloat = float(denominator);
    float numeratorFloat = float(numerator);
    float quotient = numeratorFloat / denominatorFloat;
    float remainder = fma(
        -quotient, denominatorFloat, numeratorFloat
    );
    float correction = remainder / denominatorFloat;
    float2 value;
    if (!(quotient > 0.0) || !isfinite(quotient) ||
        !kerr_ks_cert_dd_component_v1(remainder) ||
        !kerr_ks_cert_dd_component_v1(correction) ||
        !kerr_ks_cert_two_sum_v1(
            quotient, correction, value) ||
        !kerr_ks_cert_dd_widen_v1(value, false, out.lo) ||
        !kerr_ks_cert_dd_widen_v1(value, true, out.hi)) return false;
    return kerr_ks_cert_interval_finite_v1(out);
}

static inline void kerr_ks_cert_polynomial_zero_v1(
    uint degree,
    thread KerrKSCertPolynomialV1& out) {
    out.degree = degree;
    for (uint index = 0u; index < 7u; ++index) {
        out.coefficient[index] = kerr_ks_cert_exact_interval_v1(0.0);
    }
}

static inline bool kerr_ks_cert_polynomial_add_term_v1(
    thread KerrKSCertPolynomialV1& polynomial,
    uint index,
    KerrKSCertIntervalV1 term) {
    if (index > 6u) return false;
    KerrKSCertIntervalV1 sum;
    if (!kerr_ks_cert_interval_add_v1(
            polynomial.coefficient[index], term, sum)) return false;
    polynomial.coefficient[index] = sum;
    return true;
}

static __attribute__((noinline)) bool
kerr_ks_cert_hermite_power_v1(
    float value0,
    float value1,
    float derivative0,
    float derivative1,
    thread KerrKSCertPolynomialV1& out) {
    if (!isfinite(value0) || !isfinite(value1) ||
        !isfinite(derivative0) || !isfinite(derivative1)) return false;
    kerr_ks_cert_polynomial_zero_v1(3u, out);
    out.coefficient[0] = kerr_ks_cert_exact_interval_v1(value0);
    out.coefficient[1] = kerr_ks_cert_exact_interval_v1(derivative0);
    const float factors2[4] = {-3.0, -2.0, 3.0, -1.0};
    const float factors3[4] = {2.0, 1.0, -2.0, 1.0};
    const float values[4] = {value0, derivative0, value1, derivative1};
    for (uint index = 0u; index < 4u; ++index) {
        KerrKSCertIntervalV1 term2;
        KerrKSCertIntervalV1 term3;
        if (!kerr_ks_cert_interval_mul_v1(
                kerr_ks_cert_exact_interval_v1(values[index]),
                kerr_ks_cert_exact_interval_v1(factors2[index]),
                term2) ||
            !kerr_ks_cert_interval_mul_v1(
                kerr_ks_cert_exact_interval_v1(values[index]),
                kerr_ks_cert_exact_interval_v1(factors3[index]),
                term3) ||
            !kerr_ks_cert_polynomial_add_term_v1(out, 2u, term2) ||
            !kerr_ks_cert_polynomial_add_term_v1(out, 3u, term3)) {
            return false;
        }
    }
    return true;
}

static inline uint kerr_ks_cert_binomial_v1(uint n, uint k) {
    if (k > n) return 0u;
    if (k == 0u || k == n) return 1u;
    if (n == 2u) return 2u;
    if (n == 3u) return k == 1u || k == 2u ? 3u : 1u;
    if (n == 4u) {
        const uint row[5] = {1u, 4u, 6u, 4u, 1u};
        return row[k];
    }
    if (n == 5u) {
        const uint row[6] = {1u, 5u, 10u, 10u, 5u, 1u};
        return row[k];
    }
    if (n == 6u) {
        const uint row[7] = {1u, 6u, 15u, 20u, 15u, 6u, 1u};
        return row[k];
    }
    return 0u;
}

static __attribute__((noinline)) bool
kerr_ks_cert_power_to_bernstein_v1(
    KerrKSCertPolynomialV1 power,
    uint degree,
    thread KerrKSCertNodeV1& out) {
    if (degree > 6u || power.degree > degree) return false;
    out.numerator = 0ul;
    out.depth = 0u;
    out.degree = degree;
    for (uint j = 0u; j < 7u; ++j) {
        out.coefficient[j] = kerr_ks_cert_exact_interval_v1(0.0);
    }
    for (uint j = 0u; j <= degree; ++j) {
        KerrKSCertIntervalV1 value =
            kerr_ks_cert_exact_interval_v1(0.0);
        for (uint k = 0u; k <= j; ++k) {
            KerrKSCertIntervalV1 ratio;
            KerrKSCertIntervalV1 term;
            KerrKSCertIntervalV1 sum;
            if (!kerr_ks_cert_interval_ratio_v1(
                    kerr_ks_cert_binomial_v1(j, k),
                    kerr_ks_cert_binomial_v1(degree, k), ratio) ||
                !kerr_ks_cert_interval_mul_v1(
                    power.coefficient[k], ratio, term) ||
                !kerr_ks_cert_interval_add_v1(value, term, sum)) {
                return false;
            }
            value = sum;
        }
        out.coefficient[j] = value;
    }
    return true;
}

static __attribute__((noinline)) bool
kerr_ks_cert_power_derivative_v1(
    KerrKSCertPolynomialV1 power,
    thread KerrKSCertPolynomialV1& out) {
    if (power.degree == 0u || power.degree > 6u) return false;
    kerr_ks_cert_polynomial_zero_v1(power.degree - 1u, out);
    for (uint index = 1u; index <= power.degree; ++index) {
        if (!kerr_ks_cert_interval_mul_v1(
                power.coefficient[index],
                kerr_ks_cert_exact_interval_v1(float(index)),
                out.coefficient[index - 1u])) return false;
    }
    return true;
}

static __attribute__((noinline)) bool
kerr_ks_cert_fixed_radius_power_v1(
    thread const KerrKSCertPolynomialV1* position,
    float spin,
    float radius,
    bool supportSurface,
    thread KerrKSCertPolynomialV1& out) {
    if (!(radius > 0.0) || !isfinite(radius) || !isfinite(spin)) {
        return false;
    }
#if defined(BH_KS_CERT_EVENT_MUTATE_CYLINDRICAL_DISK_RADIUS) && \
    (BH_KS_CERT_EVENT_MUTATE_CYLINDRICAL_DISK_RADIUS)
    float effectiveSpin = supportSurface ? 0.0 : spin;
#else
    float effectiveSpin = spin;
#endif
    KerrKSCertIntervalV1 a = kerr_ks_cert_exact_interval_v1(effectiveSpin);
    KerrKSCertIntervalV1 r = kerr_ks_cert_exact_interval_v1(radius);
    KerrKSCertIntervalV1 a2, r2, r4, a2r2, constantTerm;
    if (!kerr_ks_cert_interval_mul_v1(a, a, a2) ||
        !kerr_ks_cert_interval_mul_v1(r, r, r2) ||
        !kerr_ks_cert_interval_mul_v1(r2, r2, r4) ||
        !kerr_ks_cert_interval_mul_v1(a2, r2, a2r2) ||
        !kerr_ks_cert_interval_add_v1(r4, a2r2, constantTerm)) {
        return false;
    }
#if defined(BH_KS_CERT_EVENT_MUTATE_SPHERICAL_RADIUS) && \
    (BH_KS_CERT_EVENT_MUTATE_SPHERICAL_RADIUS)
    constantTerm = r2;
    r2 = kerr_ks_cert_exact_interval_v1(1.0);
    a2 = kerr_ks_cert_exact_interval_v1(0.0);
#endif
    kerr_ks_cert_polynomial_zero_v1(6u, out);
    out.coefficient[0] = constantTerm;
    for (uint axis = 0u; axis < 3u; ++axis) {
        for (uint left = 0u; left <= 3u; ++left) {
            for (uint right = 0u; right <= 3u; ++right) {
                KerrKSCertIntervalV1 product;
                KerrKSCertIntervalV1 scaled;
                KerrKSCertIntervalV1 negative;
                if (!kerr_ks_cert_interval_mul_v1(
                        position[axis].coefficient[left],
                        position[axis].coefficient[right], product) ||
                    !kerr_ks_cert_interval_mul_v1(r2, product, scaled) ||
                    !kerr_ks_cert_interval_negate_v1(scaled, negative) ||
                    !kerr_ks_cert_polynomial_add_term_v1(
                        out, left + right, negative)) {
                    return false;
                }
                if (axis == 2u) {
                    KerrKSCertIntervalV1 zScaled;
                    KerrKSCertIntervalV1 zNegative;
                    if (!kerr_ks_cert_interval_mul_v1(a2, product, zScaled) ||
                        !kerr_ks_cert_interval_negate_v1(
                            zScaled, zNegative) ||
                        !kerr_ks_cert_polynomial_add_term_v1(
                            out, left + right, zNegative)) {
                        return false;
                    }
                }
            }
        }
    }
    return true;
}

static inline void kerr_ks_cert_copy_node_v1(
    KerrKSCertNodeV1 source,
    thread KerrKSCertNodeV1& destination) {
    destination.numerator = source.numerator;
    destination.depth = source.depth;
    destination.degree = source.degree;
    for (uint index = 0u; index < 7u; ++index) {
        destination.coefficient[index] = source.coefficient[index];
    }
}

static __attribute__((noinline)) bool
kerr_ks_cert_split_node_v1(
    KerrKSCertNodeV1 source,
    thread KerrKSCertNodeV1& left,
    thread KerrKSCertNodeV1& right) {
    if (source.degree > 6u || source.depth >= KerrKSCertMaximumDepthV1) {
        return false;
    }
    KerrKSCertIntervalV1 levels[7][7];
    for (uint row = 0u; row < 7u; ++row) {
        for (uint column = 0u; column < 7u; ++column) {
            levels[row][column] = kerr_ks_cert_exact_interval_v1(0.0);
        }
    }
    for (uint index = 0u; index <= source.degree; ++index) {
        levels[0][index] = source.coefficient[index];
    }
    KerrKSCertIntervalV1 halfInterval =
        kerr_ks_cert_exact_interval_v1(0.5);
    for (uint row = 1u; row <= source.degree; ++row) {
        uint count = source.degree + 1u - row;
        for (uint column = 0u; column < count; ++column) {
            KerrKSCertIntervalV1 sum;
            if (!kerr_ks_cert_interval_add_v1(
                    levels[row - 1u][column],
                    levels[row - 1u][column + 1u], sum) ||
                !kerr_ks_cert_interval_mul_v1(
                    sum, halfInterval, levels[row][column])) {
                return false;
            }
        }
    }
    left.numerator = source.numerator * 2ul;
    right.numerator = source.numerator * 2ul + 1ul;
    left.depth = source.depth + 1u;
    right.depth = source.depth + 1u;
    left.degree = source.degree;
    right.degree = source.degree;
    for (uint index = 0u; index < 7u; ++index) {
        left.coefficient[index] = kerr_ks_cert_exact_interval_v1(0.0);
        right.coefficient[index] = kerr_ks_cert_exact_interval_v1(0.0);
    }
    for (uint index = 0u; index <= source.degree; ++index) {
        left.coefficient[index] = levels[index][0];
        right.coefficient[index] =
            levels[source.degree - index][index];
    }
    return true;
}

static __attribute__((noinline)) bool
kerr_ks_cert_restrict_cell_v1(
    KerrKSCertNodeV1 rootNode,
    ulong numerator,
    uint depth,
    thread KerrKSCertNodeV1& out) {
    if (depth > KerrKSCertMaximumDepthV1 ||
        numerator >= (1ul << depth)) return false;
    KerrKSCertNodeV1 current;
    kerr_ks_cert_copy_node_v1(rootNode, current);
    for (uint level = 0u; level < depth; ++level) {
        KerrKSCertNodeV1 left;
        KerrKSCertNodeV1 right;
        if (!kerr_ks_cert_split_node_v1(
                current, left, right)) return false;
        uint shift = depth - level - 1u;
        bool chooseRight = ((numerator >> shift) & 1ul) != 0ul;
        kerr_ks_cert_copy_node_v1(
            chooseRight ? right : left, current
        );
    }
    kerr_ks_cert_copy_node_v1(current, out);
    return true;
}

static inline bool kerr_ks_cert_derivative_node_orientation_v1(
    KerrKSCertNodeV1 derivativeNode,
    uint eventKind) {
    bool allPositive = true;
    bool allNegative = true;
    for (uint index = 0u; index <= derivativeNode.degree; ++index) {
        allPositive &= kerr_ks_cert_interval_strict_positive_v1(
            derivativeNode.coefficient[index]
        );
        allNegative &= kerr_ks_cert_interval_strict_negative_v1(
            derivativeNode.coefficient[index]
        );
    }
    if (eventKind == KerrKSCertEventHorizonV1) return allPositive;
    if (eventKind == KerrKSCertEventEscapeV1) return allNegative;
    return eventKind == KerrKSCertEventDiskV1 &&
           (allPositive || allNegative);
}

static inline bool kerr_ks_cert_node_identically_zero_v1(
    KerrKSCertNodeV1 node) {
    for (uint index = 0u; index <= node.degree; ++index) {
        if (!kerr_ks_cert_interval_exact_zero_v1(
                node.coefficient[index])) return false;
    }
    return true;
}

static inline int kerr_ks_cert_sign_variation_v1(
    KerrKSCertNodeV1 node) {
    int previous = 0;
    int count = 0;
    for (uint index = 0u; index <= node.degree; ++index) {
        KerrKSCertIntervalV1 value = node.coefficient[index];
        int current = 0;
        if (kerr_ks_cert_interval_exact_zero_v1(value)) {
            continue;
        } else if (kerr_ks_cert_interval_strict_positive_v1(value)) {
            current = 1;
        } else if (kerr_ks_cert_interval_strict_negative_v1(value)) {
            current = -1;
        } else {
            return -1;
        }
        if (previous != 0 && current != previous) count += 1;
        previous = current;
    }
#if defined(BH_KS_CERT_EVENT_MUTATE_WRONG_SIGN_VARIATION) && \
    (BH_KS_CERT_EVENT_MUTATE_WRONG_SIGN_VARIATION)
    if (count > 0) count -= 1;
#endif
    return count;
}

static inline bool kerr_ks_cert_orientation_v1(
    uint eventKind,
    KerrKSCertIntervalV1 left,
    KerrKSCertIntervalV1 right) {
    if (eventKind == KerrKSCertEventHorizonV1) {
        return kerr_ks_cert_interval_strict_negative_v1(left) &&
               kerr_ks_cert_interval_strict_positive_v1(right);
    }
    if (eventKind == KerrKSCertEventEscapeV1) {
        return kerr_ks_cert_interval_strict_positive_v1(left) &&
               kerr_ks_cert_interval_strict_negative_v1(right);
    }
    if (eventKind == KerrKSCertEventDiskV1) {
        return (kerr_ks_cert_interval_strict_negative_v1(left) &&
                kerr_ks_cert_interval_strict_positive_v1(right)) ||
               (kerr_ks_cert_interval_strict_positive_v1(left) &&
                kerr_ks_cert_interval_strict_negative_v1(right));
    }
    return false;
}

static inline bool kerr_ks_cert_derivative_orientation_v1(
    uint eventKind,
    KerrKSCertIntervalV1 derivative) {
#if defined(BH_KS_CERT_EVENT_MUTATE_SKIP_DERIVATIVE_ORIENTATION) && \
    (BH_KS_CERT_EVENT_MUTATE_SKIP_DERIVATIVE_ORIENTATION)
    return kerr_ks_cert_interval_finite_v1(derivative);
#else
    if (eventKind == KerrKSCertEventHorizonV1) {
        return kerr_ks_cert_interval_strict_positive_v1(derivative);
    }
    if (eventKind == KerrKSCertEventEscapeV1) {
        return kerr_ks_cert_interval_strict_negative_v1(derivative);
    }
    return kerr_ks_cert_interval_strict_positive_v1(derivative) ||
           kerr_ks_cert_interval_strict_negative_v1(derivative);
#endif
}

static inline bool kerr_ks_cert_node_monotone_orientation_v1(
    KerrKSCertNodeV1 node,
    uint eventKind) {
#if defined(BH_KS_CERT_EVENT_MUTATE_SKIP_DERIVATIVE_ORIENTATION) && \
    (BH_KS_CERT_EVENT_MUTATE_SKIP_DERIVATIVE_ORIENTATION)
    return node.degree > 0u &&
           eventKind >= KerrKSCertEventHorizonV1 &&
           eventKind <= KerrKSCertEventDiskV1;
#else
    bool allPositive = true;
    bool allNegative = true;
    KerrKSCertIntervalV1 degree =
        kerr_ks_cert_exact_interval_v1(float(node.degree));
    for (uint index = 0u; index < node.degree; ++index) {
        KerrKSCertIntervalV1 difference;
        KerrKSCertIntervalV1 derivative;
        if (!kerr_ks_cert_interval_sub_v1(
                node.coefficient[index + 1u],
                node.coefficient[index], difference) ||
            !kerr_ks_cert_interval_mul_v1(
                difference, degree, derivative)) return false;
        allPositive &= kerr_ks_cert_interval_strict_positive_v1(derivative);
        allNegative &= kerr_ks_cert_interval_strict_negative_v1(derivative);
    }
    if (eventKind == KerrKSCertEventHorizonV1) return allPositive;
    if (eventKind == KerrKSCertEventEscapeV1) return allNegative;
    return eventKind == KerrKSCertEventDiskV1 &&
           (allPositive || allNegative);
#endif
}

static inline KerrKSCertBracketV1
kerr_ks_cert_empty_bracket_v1() {
    KerrKSCertBracketV1 result;
    result.loNumerator = 0ul;
    result.hiNumerator = 0ul;
    result.depth = 0u;
    result.valid = 0u;
    return result;
}

static inline void kerr_ks_cert_root_set_init_v1(
    thread KerrKSCertRootSetV1& out) {
    out.status = KerrKSCertStatusInvalidV1;
    out.count = 0u;
    out.visited = 0u;
    out.maximumDepth = 0u;
    out.uncertainNodes = 0u;
    out.endpointRoots = 0u;
    out._reserved0 = 0u;
    out._reserved1 = 0u;
    out.terminalDebug = float4(0.0);
    for (uint index = 0u; index < KerrKSCertMaximumRootsV1; ++index) {
        out.root[index] = kerr_ks_cert_empty_bracket_v1();
    }
}

static inline bool kerr_ks_cert_append_root_v1(
    KerrKSCertBracketV1 bracket,
    thread KerrKSCertRootSetV1& out) {
    if (out.count >= KerrKSCertMaximumRootsV1) return false;
    out.root[out.count] = bracket;
    out.count += 1u;
    return true;
}

static __attribute__((noinline)) bool
kerr_ks_cartesian_certify_polynomial_roots_v1(
    KerrKSCertNodeV1 rootNode,
    KerrKSCertNodeV1 derivativeRootNode,
    bool derivativeRootValid,
    KerrKSCertHermiteScalarV1 exactHermite,
    KerrKSCertFixedSurfaceV1 exactFixedSurface,
    uint eventKind,
    uint targetDepth,
    uint maximumDepth,
    uint nodeBudget,
    uint stackBudget,
    bool stopAfterFirst,
    thread KerrKSCertRootSetV1& out) {
    kerr_ks_cert_root_set_init_v1(out);
    if (rootNode.degree == 0u || rootNode.degree > 6u ||
        targetDepth == 0u || targetDepth > maximumDepth ||
        maximumDepth > KerrKSCertMaximumDepthV1 ||
        nodeBudget == 0u || stackBudget == 0u ||
        stackBudget > KerrKSCertStackCapacityV1 ||
        eventKind == KerrKSCertEventNoneV1 ||
        eventKind > KerrKSCertEventDiskV1) {
        return false;
    }
    if (kerr_ks_cert_node_identically_zero_v1(rootNode)) {
        out.status = KerrKSCertStatusAmbiguousV1;
        return true;
    }

    KerrKSCertNodeV1 stack[KerrKSCertStackCapacityV1];
    uint stackCount = 1u;
    kerr_ks_cert_copy_node_v1(rootNode, stack[0]);
    bool ambiguous = false;
    while (stackCount > 0u) {
        KerrKSCertNodeV1 node = stack[--stackCount];
        out.visited += 1u;
        out.maximumDepth = max(out.maximumDepth, node.depth);
        if (out.visited > nodeBudget ||
            kerr_ks_cert_node_identically_zero_v1(node)) {
            ambiguous = true;
            break;
        }

        int variation = kerr_ks_cert_sign_variation_v1(node);
        if (variation < 0) out.uncertainNodes += 1u;
        KerrKSCertIntervalV1 leftEndpoint = node.coefficient[0];
        KerrKSCertIntervalV1 right =
            node.coefficient[node.degree];
        bool monotoneOrientation =
            kerr_ks_cert_node_monotone_orientation_v1(
                node, eventKind);
        if (!monotoneOrientation && derivativeRootValid &&
            (variation < 0 || node.depth >= targetDepth)) {
            KerrKSCertNodeV1 derivativeCell;
            if (!kerr_ks_cert_restrict_cell_v1(
                    derivativeRootNode, node.numerator,
                    node.depth, derivativeCell)) return false;
            monotoneOrientation =
                kerr_ks_cert_derivative_node_orientation_v1(
                    derivativeCell, eventKind);
        }
        bool leftExactlyZero =
            kerr_ks_cert_interval_exact_zero_v1(leftEndpoint);
        if (!leftExactlyZero && exactHermite.valid != 0u &&
            kerr_ks_cert_interval_contains_zero_v1(leftEndpoint)) {
            if (!kerr_ks_cert_hermite_exact_dyadic_zero_v1(
                    exactHermite, node.numerator,
                    node.depth, leftExactlyZero)) return false;
        }
        if (!leftExactlyZero && exactFixedSurface.valid != 0u &&
            kerr_ks_cert_interval_contains_zero_v1(leftEndpoint)) {
            if (!kerr_ks_cert_fixed_surface_exact_dyadic_zero_v1(
                    exactFixedSurface, node.numerator,
                    node.depth, leftExactlyZero)) return false;
        }
#if defined(BH_KS_CERT_EVENT_MUTATE_TANGENT_AS_MISS) && \
    (BH_KS_CERT_EVENT_MUTATE_TANGENT_AS_MISS)
        // Mutation-only negative control: a tangent owned by the affine-right
        // cell sits at that cell's open left endpoint.  Discard it here as
        // well as the closed-right tangent below so the compiled mutation
        // truly changes the canonical tangent's semantic status.
        if (leftExactlyZero && exactHermite.valid != 0u) {
            bool exactDerivativeZero = false;
            if (!kerr_ks_cert_hermite_exact_dyadic_derivative_zero_v1(
                    exactHermite, node.numerator,
                    node.depth, exactDerivativeZero)) return false;
            if (exactDerivativeZero) continue;
        }
#endif
        bool rightExactlyZero =
            kerr_ks_cert_interval_exact_zero_v1(right);
        if (!rightExactlyZero && exactHermite.valid != 0u &&
            kerr_ks_cert_interval_contains_zero_v1(right)) {
            if (!kerr_ks_cert_hermite_exact_dyadic_zero_v1(
                    exactHermite, node.numerator + 1ul,
                    node.depth, rightExactlyZero)) return false;
        }
        if (!rightExactlyZero && exactFixedSurface.valid != 0u &&
            kerr_ks_cert_interval_contains_zero_v1(right)) {
            if (!kerr_ks_cert_fixed_surface_exact_dyadic_zero_v1(
                    exactFixedSurface, node.numerator + 1ul,
                    node.depth, rightExactlyZero)) return false;
        }
#if !defined(BH_KS_CERT_EVENT_MUTATE_SKIP_DERIVATIVE_ORIENTATION) || \
    !(BH_KS_CERT_EVENT_MUTATE_SKIP_DERIVATIVE_ORIENTATION)
        if (rightExactlyZero && exactHermite.valid != 0u) {
            bool exactDerivativeZero = false;
            if (!kerr_ks_cert_hermite_exact_dyadic_derivative_zero_v1(
                    exactHermite, node.numerator + 1ul,
                    node.depth, exactDerivativeZero)) return false;
            if (exactDerivativeZero) {
#if defined(BH_KS_CERT_EVENT_MUTATE_TANGENT_AS_MISS) && \
    (BH_KS_CERT_EVENT_MUTATE_TANGENT_AS_MISS)
                continue;
#else
                ambiguous = true;
                break;
#endif
            }
        }
#endif
        // Dyadic cells own (lo,hi].  A simple root proven exactly at lo was
        // already owned by the affine-left neighbour; strict monotonicity
        // proves that the current open-left cell contains no second root.
        if (leftExactlyZero && monotoneOrientation &&
            !kerr_ks_cert_interval_contains_zero_v1(right)) {
            continue;
        }
        if (variation == 0 &&
            !kerr_ks_cert_interval_contains_zero_v1(right)) {
            continue;
        }
        if (rightExactlyZero && monotoneOrientation) {
            KerrKSCertIntervalV1 difference;
            KerrKSCertIntervalV1 derivative;
            if (!kerr_ks_cert_interval_sub_v1(
                    node.coefficient[node.degree],
                    node.coefficient[node.degree - 1u], difference) ||
                !kerr_ks_cert_interval_mul_v1(
                    difference,
                    kerr_ks_cert_exact_interval_v1(float(node.degree)),
                    derivative)) {
                return false;
            }
            if (!kerr_ks_cert_derivative_orientation_v1(
                    eventKind, derivative)) {
                ambiguous = true;
                break;
            }
            KerrKSCertBracketV1 bracket;
            bracket.loNumerator = node.numerator + 1ul;
            bracket.hiNumerator = node.numerator + 1ul;
            bracket.depth = node.depth;
            bracket.valid = 1u;
            if (!kerr_ks_cert_append_root_v1(bracket, out)) return false;
            out.endpointRoots += 1u;
            if (stopAfterFirst) break;
            continue;
        }

        KerrKSCertIntervalV1 orientationLeft = node.coefficient[0];
        KerrKSCertIntervalV1 orientationRight = right;
        if (node.depth >= targetDepth &&
            (exactHermite.valid != 0u ||
             exactFixedSurface.valid != 0u)) {
            if (!kerr_ks_cert_direct_endpoint_intervals_v1(
                    exactHermite, exactFixedSurface,
                    node.numerator, node.depth,
                    orientationLeft, orientationRight)) return false;
            out.terminalDebug = float4(
                orientationLeft.lo.x + orientationLeft.lo.y,
                orientationLeft.hi.x + orientationLeft.hi.y,
                orientationRight.lo.x + orientationRight.lo.y,
                orientationRight.hi.x + orientationRight.hi.y
            );
        }
        if (monotoneOrientation &&
            ((kerr_ks_cert_interval_strict_positive_v1(
                  orientationLeft) &&
              kerr_ks_cert_interval_strict_positive_v1(
                  orientationRight)) ||
             (kerr_ks_cert_interval_strict_negative_v1(
                  orientationLeft) &&
              kerr_ks_cert_interval_strict_negative_v1(
                  orientationRight)))) {
            continue;
        }
        bool endpointOrientation = kerr_ks_cert_orientation_v1(
            eventKind, orientationLeft, orientationRight
        );
        bool uniqueRoot = variation == 1 ||
            (variation < 0 && monotoneOrientation);
        if (uniqueRoot && node.depth >= targetDepth &&
            endpointOrientation) {
            KerrKSCertBracketV1 bracket;
            bracket.loNumerator = node.numerator;
            bracket.hiNumerator = node.numerator + 1ul;
            bracket.depth = node.depth;
            bracket.valid = 1u;
            if (!kerr_ks_cert_append_root_v1(bracket, out)) return false;
            if (stopAfterFirst) break;
            continue;
        }
        if (node.depth >= maximumDepth) {
#if defined(BH_KS_CERT_EVENT_MUTATE_TANGENT_AS_MISS) && \
    (BH_KS_CERT_EVENT_MUTATE_TANGENT_AS_MISS)
            continue;
#else
            ambiguous = true;
            break;
#endif
        }

        KerrKSCertNodeV1 left;
        KerrKSCertNodeV1 rightNode;
        if (!kerr_ks_cert_split_node_v1(node, left, rightNode)) {
            return false;
        }
        if (stackCount + 2u > stackBudget) {
            ambiguous = true;
            break;
        }
#if defined(BH_KS_CERT_EVENT_MUTATE_RIGHT_FIRST) && \
    (BH_KS_CERT_EVENT_MUTATE_RIGHT_FIRST)
        kerr_ks_cert_copy_node_v1(left, stack[stackCount++]);
        kerr_ks_cert_copy_node_v1(rightNode, stack[stackCount++]);
#else
        // LIFO: right is pushed first so affine-left is visited first.
        kerr_ks_cert_copy_node_v1(rightNode, stack[stackCount++]);
        kerr_ks_cert_copy_node_v1(left, stack[stackCount++]);
#endif
    }
    out.status = ambiguous
        ? KerrKSCertStatusAmbiguousV1
        : (out.count > 0u
            ? KerrKSCertStatusEventV1 : KerrKSCertStatusNoneV1);
    return true;
}

static inline bool kerr_ks_cert_restrict_node_v1(
    KerrKSCertNodeV1 rootNode,
    KerrKSCertBracketV1 bracket,
    thread KerrKSCertNodeV1& out) {
    if (bracket.valid == 0u || bracket.depth > KerrKSCertMaximumDepthV1) {
        return false;
    }
    // A point root at a right endpoint is enclosed by its affine-left cell.
    ulong cell = bracket.loNumerator;
    if (bracket.loNumerator == bracket.hiNumerator) {
        if (cell == 0ul) return false;
        cell -= 1ul;
    }
    KerrKSCertNodeV1 current;
    kerr_ks_cert_copy_node_v1(rootNode, current);
    for (uint level = 0u; level < bracket.depth; ++level) {
        KerrKSCertNodeV1 left;
        KerrKSCertNodeV1 right;
        if (!kerr_ks_cert_split_node_v1(current, left, right)) return false;
        uint shift = bracket.depth - level - 1u;
        bool chooseRight = ((cell >> shift) & 1ul) != 0ul;
        kerr_ks_cert_copy_node_v1(
            chooseRight ? right : left, current
        );
    }
    kerr_ks_cert_copy_node_v1(current, out);
    return true;
}

static inline bool kerr_ks_cert_node_all_sign_v1(
    KerrKSCertNodeV1 node,
    int wantedSign) {
    for (uint index = 0u; index <= node.degree; ++index) {
        if (wantedSign > 0) {
            if (!kerr_ks_cert_interval_strict_positive_v1(
                    node.coefficient[index])) return false;
        } else {
            if (!kerr_ks_cert_interval_strict_negative_v1(
                    node.coefficient[index])) return false;
        }
    }
    return true;
}

// Constant-storage radial terminal certificate used by the production
// Cartesian-KS candidate. It accepts only a globally strict monotone
// horizon/escape surface polynomial. The midpoint sign then selects exactly
// one child, so no DFS stack or speculative sibling traversal is required.
// Non-monotone or sign-indeterminate segments remain ambiguous and must be
// retried from the untouched parent at a smaller step.
static __attribute__((noinline)) bool
kerr_ks_cartesian_certify_monotone_radial_root_v1(
    KerrKSCertNodeV1 rootNode,
    KerrKSCertFixedSurfaceV1 exactSurface,
    uint eventKind,
    uint targetDepth,
    uint maximumDepth,
    thread uint& status,
    thread uint& visited,
    thread uint& maximumDepthVisited,
    thread uint& uncertainNodes,
    thread float4& terminalDebug,
    thread KerrKSCertBracketV1& bracket) {
    status = KerrKSCertStatusInvalidV1;
    visited = 0u;
    maximumDepthVisited = 0u;
    uncertainNodes = 0u;
    terminalDebug = float4(0.0);
    bracket = kerr_ks_cert_empty_bracket_v1();
    if (rootNode.degree == 0u || rootNode.degree > 6u ||
        exactSurface.valid == 0u ||
        (eventKind != KerrKSCertEventHorizonV1 &&
         eventKind != KerrKSCertEventEscapeV1) ||
        targetDepth == 0u || targetDepth > maximumDepth ||
        maximumDepth > KerrKSCertMaximumDepthV1) {
        return false;
    }
    KerrKSCertHermiteScalarV1 noExactHermite;
    noExactHermite.value0 = 0.0;
    noExactHermite.value1 = 0.0;
    noExactHermite.derivative0 = 0.0;
    noExactHermite.derivative1 = 0.0;
    noExactHermite.valid = 0u;

    int outsideSign =
        eventKind == KerrKSCertEventHorizonV1 ? -1 : 1;
    bool startOutside =
        outsideSign < 0
        ? kerr_ks_cert_interval_strict_negative_v1(
              rootNode.coefficient[0])
        : kerr_ks_cert_interval_strict_positive_v1(
              rootNode.coefficient[0]);
    if (!startOutside) {
        status = KerrKSCertStatusAmbiguousV1;
        uncertainNodes = 1u;
        return true;
    }
    if (kerr_ks_cert_node_all_sign_v1(rootNode, outsideSign)) {
        status = KerrKSCertStatusNoneV1;
        visited = 1u;
        return true;
    }
    if (!kerr_ks_cert_node_monotone_orientation_v1(
            rootNode, eventKind)) {
        status = KerrKSCertStatusAmbiguousV1;
        visited = 1u;
        uncertainNodes = 1u;
        return true;
    }

    KerrKSCertIntervalV1 globalLeft;
    KerrKSCertIntervalV1 globalRight;
    if (!kerr_ks_cert_direct_endpoint_intervals_v1(
            noExactHermite, exactSurface, 0ul, 0u,
            globalLeft, globalRight)) {
        return false;
    }
    bool endOutside =
        outsideSign < 0
        ? kerr_ks_cert_interval_strict_negative_v1(globalRight)
        : kerr_ks_cert_interval_strict_positive_v1(globalRight);
    bool endAcross =
        outsideSign < 0
        ? kerr_ks_cert_interval_strict_positive_v1(globalRight)
        : kerr_ks_cert_interval_strict_negative_v1(globalRight);
    if (endOutside) {
        status = KerrKSCertStatusNoneV1;
        visited = 1u;
        return true;
    }
    if (!endAcross) {
        bool endExactlyZero = false;
        if (!kerr_ks_cert_fixed_surface_exact_dyadic_zero_v1(
                exactSurface, 1ul, 0u, endExactlyZero)) {
            return false;
        }
        if (endExactlyZero) {
            bracket.loNumerator = 1ul;
            bracket.hiNumerator = 1ul;
            bracket.depth = 0u;
            bracket.valid = 1u;
            status = KerrKSCertStatusEventV1;
            visited = 1u;
            return true;
        }
        status = KerrKSCertStatusAmbiguousV1;
        visited = 1u;
        uncertainNodes = 1u;
        terminalDebug = float4(
            globalLeft.lo.x + globalLeft.lo.y,
            globalLeft.hi.x + globalLeft.hi.y,
            globalRight.lo.x + globalRight.lo.y,
            globalRight.hi.x + globalRight.hi.y
        );
        return true;
    }

    KerrKSCertNodeV1 current;
    kerr_ks_cert_copy_node_v1(rootNode, current);
    for (;;) {
        visited += 1u;
        maximumDepthVisited =
            max(maximumDepthVisited, current.depth);
        KerrKSCertIntervalV1 leftEndpoint;
        KerrKSCertIntervalV1 rightEndpoint;
        if (!kerr_ks_cert_direct_endpoint_intervals_v1(
                noExactHermite, exactSurface,
                current.numerator, current.depth,
                leftEndpoint, rightEndpoint)) {
            return false;
        }
        terminalDebug = float4(
            leftEndpoint.lo.x + leftEndpoint.lo.y,
            leftEndpoint.hi.x + leftEndpoint.hi.y,
            rightEndpoint.lo.x + rightEndpoint.lo.y,
            rightEndpoint.hi.x + rightEndpoint.hi.y
        );
        if (current.depth >= targetDepth &&
            kerr_ks_cert_orientation_v1(
                eventKind, leftEndpoint, rightEndpoint)) {
            bracket.loNumerator = current.numerator;
            bracket.hiNumerator = current.numerator + 1ul;
            bracket.depth = current.depth;
            bracket.valid = 1u;
            status = KerrKSCertStatusEventV1;
            return true;
        }
        if (current.depth >= maximumDepth) {
            status = KerrKSCertStatusAmbiguousV1;
            uncertainNodes += 1u;
            return true;
        }

        KerrKSCertNodeV1 left;
        KerrKSCertNodeV1 right;
        if (!kerr_ks_cert_split_node_v1(
                current, left, right)) return false;
        KerrKSCertIntervalV1 middle =
            left.coefficient[left.degree];
        bool middleOutside =
            outsideSign < 0
            ? kerr_ks_cert_interval_strict_negative_v1(middle)
            : kerr_ks_cert_interval_strict_positive_v1(middle);
        bool middleAcross =
            outsideSign < 0
            ? kerr_ks_cert_interval_strict_positive_v1(middle)
            : kerr_ks_cert_interval_strict_negative_v1(middle);
        if (!middleOutside && !middleAcross) {
            ulong middleNumerator = left.numerator + 1ul;
            bool middleExactlyZero = false;
            if (!kerr_ks_cert_fixed_surface_exact_dyadic_zero_v1(
                    exactSurface, middleNumerator, left.depth,
                    middleExactlyZero)) {
                return false;
            }
            if (middleExactlyZero) {
                bracket.loNumerator = middleNumerator;
                bracket.hiNumerator = middleNumerator;
                bracket.depth = left.depth;
                bracket.valid = 1u;
                status = KerrKSCertStatusEventV1;
                maximumDepthVisited =
                    max(maximumDepthVisited, left.depth);
                return true;
            }
            KerrKSCertIntervalV1 directMiddle;
            if (!kerr_ks_cert_fixed_surface_dyadic_interval_v1(
                    exactSurface, middleNumerator, left.depth,
                    directMiddle)) {
                return false;
            }
            middleOutside =
                outsideSign < 0
                ? kerr_ks_cert_interval_strict_negative_v1(directMiddle)
                : kerr_ks_cert_interval_strict_positive_v1(directMiddle);
            middleAcross =
                outsideSign < 0
                ? kerr_ks_cert_interval_strict_positive_v1(directMiddle)
                : kerr_ks_cert_interval_strict_negative_v1(directMiddle);
        }
        if (middleAcross) {
            kerr_ks_cert_copy_node_v1(left, current);
        } else if (middleOutside) {
            kerr_ks_cert_copy_node_v1(right, current);
        } else {
            status = KerrKSCertStatusAmbiguousV1;
            uncertainNodes += 1u;
            return true;
        }
    }
}

static inline bool kerr_ks_cert_interval_hull_v1(
    thread const KerrKSCertIntervalV1* values,
    uint count,
    thread KerrKSCertIntervalV1& out) {
    if (count == 0u || !kerr_ks_cert_interval_finite_v1(values[0])) {
        return false;
    }
    out = values[0];
    for (uint index = 1u; index < count; ++index) {
        if (!kerr_ks_cert_interval_finite_v1(values[index])) return false;
        if (kerr_ks_cert_dd_compare_v1(values[index].lo, out.lo) < 0) {
            out.lo = values[index].lo;
        }
        if (kerr_ks_cert_dd_compare_v1(values[index].hi, out.hi) > 0) {
            out.hi = values[index].hi;
        }
    }
    return kerr_ks_cert_interval_finite_v1(out);
}

static inline bool kerr_ks_cert_interval_square_v1(
    KerrKSCertIntervalV1 value,
    thread KerrKSCertIntervalV1& out) {
    if (!kerr_ks_cert_interval_finite_v1(value)) return false;
    if (!kerr_ks_cert_interval_contains_zero_v1(value)) {
        return kerr_ks_cert_interval_mul_v1(value, value, out);
    }
    KerrKSCertIntervalV1 loPoint;
    KerrKSCertIntervalV1 hiPoint;
    loPoint.lo = value.lo;
    loPoint.hi = value.lo;
    hiPoint.lo = value.hi;
    hiPoint.hi = value.hi;
    KerrKSCertIntervalV1 loSquare;
    KerrKSCertIntervalV1 hiSquare;
    if (!kerr_ks_cert_interval_mul_v1(
            loPoint, loPoint, loSquare) ||
        !kerr_ks_cert_interval_mul_v1(
            hiPoint, hiPoint, hiSquare)) {
        return false;
    }
    out.lo = float2(0.0);
    out.hi =
        kerr_ks_cert_dd_compare_v1(loSquare.hi, hiSquare.hi) >= 0
        ? loSquare.hi : hiSquare.hi;
    return kerr_ks_cert_interval_finite_v1(out);
}

// Very cheap sufficient proof before constructing either degree-six Kerr
// surface polynomial. A cubic Bezier/Hermite curve lies inside the convex
// hull of its four controls. For Cartesian KS coordinates,
//   r_KS^2 <= rho_E^2 <= r_KS^2 + a^2.
// Therefore min(rho_E^2) > R_h^2+a^2 proves the entire segment outside the
// horizon, while max(rho_E^2) < R_escape^2 proves it inside the escape
// sphere. All controls and squared bounds use outward float-float intervals.
static inline bool
kerr_ks_cartesian_certify_radial_root_free_aabb_v1(
    float3 position0,
    float3 position1,
    float3 derivative0,
    float3 derivative1,
    float spin,
    float horizonRadius,
    float escapeRadius,
    thread bool& rootFree) {
    rootFree = false;
    if (!all(isfinite(position0)) || !all(isfinite(position1)) ||
        !all(isfinite(derivative0)) || !all(isfinite(derivative1)) ||
        !isfinite(spin) || !(horizonRadius > 0.0) ||
        !(escapeRadius > horizonRadius) ||
        !isfinite(horizonRadius) || !isfinite(escapeRadius)) {
        return false;
    }
    KerrKSCertIntervalV1 third;
    if (!kerr_ks_cert_interval_ratio_v1(1u, 3u, third)) return false;
    KerrKSCertIntervalV1 rhoSquared =
        kerr_ks_cert_exact_interval_v1(0.0);
    for (uint axis = 0u; axis < 3u; ++axis) {
        KerrKSCertIntervalV1 controls[4];
        controls[0] =
            kerr_ks_cert_exact_interval_v1(position0[axis]);
        controls[3] =
            kerr_ks_cert_exact_interval_v1(position1[axis]);
        KerrKSCertIntervalV1 derivativeThird0;
        KerrKSCertIntervalV1 derivativeThird1;
        if (!kerr_ks_cert_interval_mul_v1(
                kerr_ks_cert_exact_interval_v1(derivative0[axis]),
                third, derivativeThird0) ||
            !kerr_ks_cert_interval_mul_v1(
                kerr_ks_cert_exact_interval_v1(derivative1[axis]),
                third, derivativeThird1) ||
            !kerr_ks_cert_interval_add_v1(
                controls[0], derivativeThird0, controls[1]) ||
            !kerr_ks_cert_interval_sub_v1(
                controls[3], derivativeThird1, controls[2])) {
            return false;
        }
        KerrKSCertIntervalV1 coordinateHull;
        KerrKSCertIntervalV1 coordinateSquare;
        KerrKSCertIntervalV1 nextRhoSquared;
        if (!kerr_ks_cert_interval_hull_v1(
                controls, 4u, coordinateHull) ||
            !kerr_ks_cert_interval_square_v1(
                coordinateHull, coordinateSquare) ||
            !kerr_ks_cert_interval_add_v1(
                rhoSquared, coordinateSquare, nextRhoSquared)) {
            return false;
        }
        rhoSquared = nextRhoSquared;
    }
    KerrKSCertIntervalV1 spinInterval =
        kerr_ks_cert_exact_interval_v1(spin);
    KerrKSCertIntervalV1 horizonInterval =
        kerr_ks_cert_exact_interval_v1(horizonRadius);
    KerrKSCertIntervalV1 escapeInterval =
        kerr_ks_cert_exact_interval_v1(escapeRadius);
    KerrKSCertIntervalV1 spinSquared;
    KerrKSCertIntervalV1 horizonSquared;
    KerrKSCertIntervalV1 escapeSquared;
    KerrKSCertIntervalV1 horizonEuclideanLimit;
    KerrKSCertIntervalV1 horizonMargin;
    KerrKSCertIntervalV1 escapeMargin;
    if (!kerr_ks_cert_interval_mul_v1(
            spinInterval, spinInterval, spinSquared) ||
        !kerr_ks_cert_interval_mul_v1(
            horizonInterval, horizonInterval, horizonSquared) ||
        !kerr_ks_cert_interval_mul_v1(
            escapeInterval, escapeInterval, escapeSquared) ||
        !kerr_ks_cert_interval_add_v1(
            horizonSquared, spinSquared, horizonEuclideanLimit) ||
        !kerr_ks_cert_interval_sub_v1(
            rhoSquared, horizonEuclideanLimit, horizonMargin) ||
        !kerr_ks_cert_interval_sub_v1(
            escapeSquared, rhoSquared, escapeMargin)) {
        return false;
    }
    rootFree =
        kerr_ks_cert_interval_strict_positive_v1(horizonMargin) &&
        kerr_ks_cert_interval_strict_positive_v1(escapeMargin);
    return true;
}

// Cheap, allocation-free sufficient proof for the overwhelmingly common
// source-free segment.  Bernstein convex-hull sign preservation means that
// all-negative F_R+ coefficients keep the complete Hermite segment outside
// the horizon, while all-positive F_R_escape coefficients keep it inside the
// escape surface.  Mixed/uncertain coefficients are not a miss; callers must
// fall through to the bounded subdivision certificate.
static inline bool
kerr_ks_cartesian_certify_radial_root_free_fast_v1(
    float3 position0,
    float3 position1,
    float3 derivative0,
    float3 derivative1,
    float spin,
    float horizonRadius,
    float escapeRadius,
    thread bool& rootFree) {
    rootFree = false;
    if (!all(isfinite(position0)) || !all(isfinite(position1)) ||
        !all(isfinite(derivative0)) || !all(isfinite(derivative1)) ||
        !isfinite(spin) || !(horizonRadius > 0.0) ||
        !(escapeRadius > horizonRadius) ||
        !isfinite(horizonRadius) || !isfinite(escapeRadius)) {
        return false;
    }
    KerrKSCertPolynomialV1 position[3];
    for (uint axis = 0u; axis < 3u; ++axis) {
        if (!kerr_ks_cert_hermite_power_v1(
                position0[axis], position1[axis],
                derivative0[axis], derivative1[axis],
                position[axis])) return false;
    }
    KerrKSCertPolynomialV1 horizonPower;
    KerrKSCertPolynomialV1 escapePower;
    KerrKSCertNodeV1 horizonNode;
    KerrKSCertNodeV1 escapeNode;
    if (!kerr_ks_cert_fixed_radius_power_v1(
            position, spin, horizonRadius, false, horizonPower) ||
        !kerr_ks_cert_fixed_radius_power_v1(
            position, spin, escapeRadius, false, escapePower) ||
        !kerr_ks_cert_power_to_bernstein_v1(
            horizonPower, 6u, horizonNode) ||
        !kerr_ks_cert_power_to_bernstein_v1(
            escapePower, 6u, escapeNode)) {
        return false;
    }
    rootFree =
        kerr_ks_cert_node_all_sign_v1(horizonNode, -1) &&
        kerr_ks_cert_node_all_sign_v1(escapeNode, 1);
    return true;
}

static inline bool kerr_ks_cert_point_value_v1(
    KerrKSCertNodeV1 rootNode,
    KerrKSCertBracketV1 bracket,
    thread KerrKSCertIntervalV1& out) {
    if (bracket.valid == 0u ||
        bracket.loNumerator != bracket.hiNumerator ||
        bracket.depth > KerrKSCertMaximumDepthV1) return false;
    if (bracket.depth == 0u) {
        if (bracket.loNumerator != 1ul) return false;
        out = rootNode.coefficient[rootNode.degree];
        return kerr_ks_cert_interval_finite_v1(out);
    }
    ulong leftCell = bracket.loNumerator - 1ul;
    KerrKSCertNodeV1 current;
    kerr_ks_cert_copy_node_v1(rootNode, current);
    for (uint level = 0u; level < bracket.depth; ++level) {
        KerrKSCertNodeV1 left;
        KerrKSCertNodeV1 right;
        if (!kerr_ks_cert_split_node_v1(
                current, left, right)) return false;
        uint shift = bracket.depth - level - 1u;
        bool chooseRight = ((leftCell >> shift) & 1ul) != 0ul;
        kerr_ks_cert_copy_node_v1(
            chooseRight ? right : left, current
        );
    }
    out = current.coefficient[current.degree];
    return kerr_ks_cert_interval_finite_v1(out);
}

// 1=inside emitting annulus, 0=certified outside, -1=ambiguous/invalid.
static inline int kerr_ks_cert_disk_support_v1(
    KerrKSCertNodeV1 innerRoot,
    KerrKSCertNodeV1 outerRoot,
    KerrKSCertBracketV1 bracket) {
    if (bracket.loNumerator == bracket.hiNumerator) {
        KerrKSCertIntervalV1 innerPoint;
        KerrKSCertIntervalV1 outerPoint;
        if (!kerr_ks_cert_point_value_v1(
                innerRoot, bracket, innerPoint) ||
            !kerr_ks_cert_point_value_v1(
                outerRoot, bracket, outerPoint)) return -1;
        if (kerr_ks_cert_interval_strict_negative_v1(innerPoint) &&
            kerr_ks_cert_interval_strict_positive_v1(outerPoint)) return 1;
        if (kerr_ks_cert_interval_strict_positive_v1(innerPoint) ||
            kerr_ks_cert_interval_strict_negative_v1(outerPoint)) return 0;
        return -1;
    }
    KerrKSCertNodeV1 inner;
    KerrKSCertNodeV1 outer;
    if (!kerr_ks_cert_restrict_node_v1(innerRoot, bracket, inner) ||
        !kerr_ks_cert_restrict_node_v1(outerRoot, bracket, outer)) {
        return -1;
    }
    bool inside = kerr_ks_cert_node_all_sign_v1(inner, -1) &&
                  kerr_ks_cert_node_all_sign_v1(outer, 1);
    if (inside) return 1;
    bool innerHole = kerr_ks_cert_node_all_sign_v1(inner, 1);
    bool outerExterior = kerr_ks_cert_node_all_sign_v1(outer, -1);
    if (innerHole || outerExterior) return 0;
    return -1;
}

static inline bool kerr_ks_cert_bracket_before_v1(
    KerrKSCertBracketV1 first,
    KerrKSCertBracketV1 second) {
    if (first.valid == 0u || second.valid == 0u) return false;
    uint depth = max(first.depth, second.depth);
    ulong firstHi = first.hiNumerator << (depth - first.depth);
    ulong secondLo = second.loNumerator << (depth - second.depth);
    return firstHi < secondLo;
}

static inline void kerr_ks_cert_thin_result_init_v1(
    thread KerrKSCertThinResultV1& out) {
    out.status = KerrKSCertStatusInvalidV1;
    out.eventKind = KerrKSCertEventNoneV1;
    out.candidateMask = 0u;
    out.reasonMask = 0u;
    out.visited = 0u;
    out.maximumDepth = 0u;
    out.uncertainNodes = 0u;
    out.diskRootCount = 0u;
    out.terminalDebug = float4(0.0);
    out.horizon = kerr_ks_cert_empty_bracket_v1();
    out.escape = kerr_ks_cert_empty_bracket_v1();
    out.selected = kerr_ks_cert_empty_bracket_v1();
    for (uint index = 0u; index < 3u; ++index) {
        out.disk[index] = kerr_ks_cert_empty_bracket_v1();
    }
}

static __attribute__((noinline)) bool
kerr_ks_cartesian_certify_radial_events_monotone_v1(
    float3 position0,
    float3 position1,
    float3 derivative0,
    float3 derivative1,
    float spin,
    float horizonRadius,
    float escapeRadius,
    uint targetDepth,
    uint maximumDepth,
    thread KerrKSCertThinResultV1& out) {
    kerr_ks_cert_thin_result_init_v1(out);
    if (!all(isfinite(position0)) || !all(isfinite(position1)) ||
        !all(isfinite(derivative0)) || !all(isfinite(derivative1)) ||
        !isfinite(spin) || !(horizonRadius > 0.0) ||
        !(escapeRadius > horizonRadius) ||
        !isfinite(horizonRadius) || !isfinite(escapeRadius) ||
        targetDepth == 0u || targetDepth > maximumDepth ||
        maximumDepth > KerrKSCertMaximumDepthV1) {
        return false;
    }
    KerrKSCertPolynomialV1 position[3];
    for (uint axis = 0u; axis < 3u; ++axis) {
        if (!kerr_ks_cert_hermite_power_v1(
                position0[axis], position1[axis],
                derivative0[axis], derivative1[axis],
                position[axis])) return false;
    }
    KerrKSCertPolynomialV1 horizonPower;
    KerrKSCertPolynomialV1 escapePower;
    KerrKSCertNodeV1 horizonNode;
    KerrKSCertNodeV1 escapeNode;
    if (!kerr_ks_cert_fixed_radius_power_v1(
            position, spin, horizonRadius, false, horizonPower) ||
        !kerr_ks_cert_fixed_radius_power_v1(
            position, spin, escapeRadius, false, escapePower) ||
        !kerr_ks_cert_power_to_bernstein_v1(
            horizonPower, 6u, horizonNode) ||
        !kerr_ks_cert_power_to_bernstein_v1(
            escapePower, 6u, escapeNode)) {
        return false;
    }
    KerrKSCertFixedSurfaceV1 horizonSurface;
    horizonSurface.position0 = position0;
    horizonSurface.position1 = position1;
    horizonSurface.derivative0 = derivative0;
    horizonSurface.derivative1 = derivative1;
    horizonSurface.spin = spin;
    horizonSurface.radius = horizonRadius;
    horizonSurface.valid = 1u;
    KerrKSCertFixedSurfaceV1 escapeSurface = horizonSurface;
    escapeSurface.radius = escapeRadius;

    uint horizonStatus = KerrKSCertStatusInvalidV1;
    uint escapeStatus = KerrKSCertStatusInvalidV1;
    uint horizonVisited = 0u;
    uint escapeVisited = 0u;
    uint horizonMaximumDepth = 0u;
    uint escapeMaximumDepth = 0u;
    uint horizonUncertain = 0u;
    uint escapeUncertain = 0u;
    float4 horizonDebug = float4(0.0);
    float4 escapeDebug = float4(0.0);
    if (!kerr_ks_cartesian_certify_monotone_radial_root_v1(
            horizonNode, horizonSurface,
            KerrKSCertEventHorizonV1,
            targetDepth, maximumDepth,
            horizonStatus, horizonVisited, horizonMaximumDepth,
            horizonUncertain, horizonDebug, out.horizon) ||
        !kerr_ks_cartesian_certify_monotone_radial_root_v1(
            escapeNode, escapeSurface,
            KerrKSCertEventEscapeV1,
            targetDepth, maximumDepth,
            escapeStatus, escapeVisited, escapeMaximumDepth,
            escapeUncertain, escapeDebug, out.escape)) {
        return false;
    }
    out.visited = horizonVisited + escapeVisited;
    out.maximumDepth =
        max(horizonMaximumDepth, escapeMaximumDepth);
    out.uncertainNodes = horizonUncertain + escapeUncertain;
    if (horizonStatus == KerrKSCertStatusAmbiguousV1 ||
        escapeStatus == KerrKSCertStatusAmbiguousV1) {
        out.status = KerrKSCertStatusAmbiguousV1;
        out.reasonMask |= 1u << 7;
        out.terminalDebug =
            horizonStatus == KerrKSCertStatusAmbiguousV1
            ? horizonDebug : escapeDebug;
        return true;
    }
    if (horizonStatus == KerrKSCertStatusEventV1) {
        out.candidateMask |= 1u;
    }
    if (escapeStatus == KerrKSCertStatusEventV1) {
        out.candidateMask |= 2u;
    }
    if (out.candidateMask == 0u) {
        out.status = KerrKSCertStatusNoneV1;
        return true;
    }
    if (out.candidateMask == 1u) {
        out.selected = out.horizon;
        out.eventKind = KerrKSCertEventHorizonV1;
        out.status = KerrKSCertStatusEventV1;
        return true;
    }
    if (out.candidateMask == 2u) {
        out.selected = out.escape;
        out.eventKind = KerrKSCertEventEscapeV1;
        out.status = KerrKSCertStatusEventV1;
        return true;
    }
    if (kerr_ks_cert_bracket_before_v1(
            out.horizon, out.escape)) {
        out.selected = out.horizon;
        out.eventKind = KerrKSCertEventHorizonV1;
        out.status = KerrKSCertStatusEventV1;
        return true;
    }
    if (kerr_ks_cert_bracket_before_v1(
            out.escape, out.horizon)) {
        out.selected = out.escape;
        out.eventKind = KerrKSCertEventEscapeV1;
        out.status = KerrKSCertStatusEventV1;
        return true;
    }
    out.status = KerrKSCertStatusAmbiguousV1;
    out.reasonMask |= 1u << 6;
    return true;
}

static __attribute__((noinline)) bool
kerr_ks_cartesian_certify_thin_events_v1(
    float3 position0,
    float3 position1,
    float3 derivative0,
    float3 derivative1,
    float spin,
    float horizonRadius,
    float escapeRadius,
    float diskInner,
    float diskOuter,
    uint enabledMask,
    uint targetDepth,
    uint maximumDepth,
    uint nodeBudget,
    uint stackBudget,
    thread KerrKSCertThinResultV1& out) {
    kerr_ks_cert_thin_result_init_v1(out);
    bool horizonEnabled = (enabledMask & 1u) != 0u;
    bool escapeEnabled = (enabledMask & 2u) != 0u;
    bool diskEnabled = (enabledMask & 4u) != 0u;
    if ((enabledMask & ~7u) != 0u ||
        !horizonEnabled && !escapeEnabled && !diskEnabled ||
        !all(isfinite(position0)) || !all(isfinite(position1)) ||
        !all(isfinite(derivative0)) || !all(isfinite(derivative1)) ||
        !isfinite(spin) ||
        targetDepth == 0u || targetDepth > maximumDepth ||
        maximumDepth > KerrKSCertMaximumDepthV1 ||
        nodeBudget == 0u || stackBudget == 0u ||
        stackBudget > KerrKSCertStackCapacityV1 ||
        (horizonEnabled && (!(horizonRadius > 0.0) ||
                            !isfinite(horizonRadius))) ||
        (escapeEnabled && (!(escapeRadius > 0.0) ||
                           !isfinite(escapeRadius))) ||
        (diskEnabled && (!(diskInner > 0.0) ||
                         !(diskOuter > diskInner) ||
                         !isfinite(diskInner) ||
                         !isfinite(diskOuter)))) {
        return false;
    }

    KerrKSCertPolynomialV1 position[3];
    for (uint axis = 0u; axis < 3u; ++axis) {
        if (!kerr_ks_cert_hermite_power_v1(
                position0[axis], position1[axis],
                derivative0[axis], derivative1[axis],
                position[axis])) return false;
    }

    KerrKSCertNodeV1 horizonNode;
    KerrKSCertNodeV1 escapeNode;
    KerrKSCertNodeV1 diskNode;
    KerrKSCertNodeV1 innerNode;
    KerrKSCertNodeV1 outerNode;
    if (horizonEnabled) {
        KerrKSCertPolynomialV1 power;
        if (!kerr_ks_cert_fixed_radius_power_v1(
                position, spin, horizonRadius, false, power) ||
            !kerr_ks_cert_power_to_bernstein_v1(
                power, 6u, horizonNode)) return false;
        if (!kerr_ks_cert_interval_strict_negative_v1(
                horizonNode.coefficient[0])) {
            out.reasonMask |= 1u << 0;
            return true;
        }
    }
    if (escapeEnabled) {
        KerrKSCertPolynomialV1 power;
        if (!kerr_ks_cert_fixed_radius_power_v1(
                position, spin, escapeRadius, false, power) ||
            !kerr_ks_cert_power_to_bernstein_v1(
                power, 6u, escapeNode)) return false;
        if (!kerr_ks_cert_interval_strict_positive_v1(
                escapeNode.coefficient[0])) {
            out.reasonMask |= 1u << 1;
            return true;
        }
    }
    if (diskEnabled) {
        if (!kerr_ks_cert_power_to_bernstein_v1(
                position[2], 3u, diskNode)) return false;
        // The cubic-Hermite endpoint controls are represented input values,
        // not rounded power-to-Bernstein reconstructions.  Restoring them
        // preserves exact (0,1] endpoint ownership.
        diskNode.coefficient[0] =
            kerr_ks_cert_exact_interval_v1(position0.z);
        diskNode.coefficient[3] =
            kerr_ks_cert_exact_interval_v1(position1.z);
        KerrKSCertPolynomialV1 innerPower;
        KerrKSCertPolynomialV1 outerPower;
        if (!kerr_ks_cert_fixed_radius_power_v1(
                position, spin, diskInner, true, innerPower) ||
            !kerr_ks_cert_fixed_radius_power_v1(
                position, spin, diskOuter, true, outerPower) ||
            !kerr_ks_cert_power_to_bernstein_v1(
                innerPower, 6u, innerNode) ||
            !kerr_ks_cert_power_to_bernstein_v1(
                outerPower, 6u, outerNode)) return false;
        if (kerr_ks_cert_interval_contains_zero_v1(
                diskNode.coefficient[0])) {
            bool pointOutside =
                kerr_ks_cert_interval_strict_positive_v1(
                    innerNode.coefficient[0]) ||
                kerr_ks_cert_interval_strict_negative_v1(
                    outerNode.coefficient[0]);
            if (!pointOutside) {
                out.reasonMask |= 1u << 2;
                return true;
            }
        }
    }

    KerrKSCertRootSetV1 horizonRoots;
    KerrKSCertRootSetV1 escapeRoots;
    KerrKSCertRootSetV1 diskRoots;
    kerr_ks_cert_root_set_init_v1(horizonRoots);
    kerr_ks_cert_root_set_init_v1(escapeRoots);
    kerr_ks_cert_root_set_init_v1(diskRoots);
    KerrKSCertHermiteScalarV1 noExactHermite;
    noExactHermite.value0 = 0.0;
    noExactHermite.value1 = 0.0;
    noExactHermite.derivative0 = 0.0;
    noExactHermite.derivative1 = 0.0;
    noExactHermite.valid = 0u;
    KerrKSCertFixedSurfaceV1 noExactFixedSurface;
    noExactFixedSurface.position0 = float3(0.0);
    noExactFixedSurface.position1 = float3(0.0);
    noExactFixedSurface.derivative0 = float3(0.0);
    noExactFixedSurface.derivative1 = float3(0.0);
    noExactFixedSurface.spin = 0.0;
    noExactFixedSurface.radius = 1.0;
    noExactFixedSurface.valid = 0u;
    KerrKSCertFixedSurfaceV1 horizonExactSurface =
        noExactFixedSurface;
    horizonExactSurface.position0 = position0;
    horizonExactSurface.position1 = position1;
    horizonExactSurface.derivative0 = derivative0;
    horizonExactSurface.derivative1 = derivative1;
    horizonExactSurface.spin = spin;
    horizonExactSurface.radius = horizonRadius;
    horizonExactSurface.valid = horizonEnabled ? 1u : 0u;
    KerrKSCertFixedSurfaceV1 escapeExactSurface =
        horizonExactSurface;
    escapeExactSurface.radius = escapeRadius;
    escapeExactSurface.valid = escapeEnabled ? 1u : 0u;
    KerrKSCertHermiteScalarV1 diskExactHermite;
    diskExactHermite.value0 = position0.z;
    diskExactHermite.value1 = position1.z;
    diskExactHermite.derivative0 = derivative0.z;
    diskExactHermite.derivative1 = derivative1.z;
    diskExactHermite.valid = 1u;
    KerrKSCertNodeV1 horizonDerivativeNode;
    KerrKSCertNodeV1 escapeDerivativeNode;
    KerrKSCertNodeV1 diskDerivativeNode;
    if (horizonEnabled) {
        KerrKSCertPolynomialV1 power;
        KerrKSCertPolynomialV1 derivativePower;
        if (!kerr_ks_cert_fixed_radius_power_v1(
                position, spin, horizonRadius, false, power) ||
            !kerr_ks_cert_power_derivative_v1(
                power, derivativePower) ||
            !kerr_ks_cert_power_to_bernstein_v1(
                derivativePower, 5u,
                horizonDerivativeNode)) return false;
    }
    if (escapeEnabled) {
        KerrKSCertPolynomialV1 power;
        KerrKSCertPolynomialV1 derivativePower;
        if (!kerr_ks_cert_fixed_radius_power_v1(
                position, spin, escapeRadius, false, power) ||
            !kerr_ks_cert_power_derivative_v1(
                power, derivativePower) ||
            !kerr_ks_cert_power_to_bernstein_v1(
                derivativePower, 5u,
                escapeDerivativeNode)) return false;
    }
    if (diskEnabled) {
        KerrKSCertPolynomialV1 derivativePower;
        if (!kerr_ks_cert_power_derivative_v1(
                position[2], derivativePower) ||
            !kerr_ks_cert_power_to_bernstein_v1(
                derivativePower, 2u,
                diskDerivativeNode)) return false;
    }
    if (horizonEnabled &&
        !kerr_ks_cartesian_certify_polynomial_roots_v1(
            horizonNode, horizonDerivativeNode, true,
            noExactHermite, horizonExactSurface,
            KerrKSCertEventHorizonV1,
            targetDepth, maximumDepth, nodeBudget, stackBudget,
            true, horizonRoots)) {
        return false;
    }
    if (escapeEnabled &&
        !kerr_ks_cartesian_certify_polynomial_roots_v1(
            escapeNode, escapeDerivativeNode, true,
            noExactHermite, escapeExactSurface,
            KerrKSCertEventEscapeV1,
            targetDepth, maximumDepth, nodeBudget, stackBudget,
            true, escapeRoots)) {
        return false;
    }
    if (diskEnabled &&
        !kerr_ks_cartesian_certify_polynomial_roots_v1(
            diskNode, diskDerivativeNode, true,
            diskExactHermite, noExactFixedSurface,
            KerrKSCertEventDiskV1,
            targetDepth, maximumDepth, nodeBudget, stackBudget,
            false, diskRoots)) {
        return false;
    }
    out.visited = horizonRoots.visited + escapeRoots.visited +
                  diskRoots.visited;
    out.maximumDepth = max(horizonRoots.maximumDepth,
                           max(escapeRoots.maximumDepth,
                               diskRoots.maximumDepth));
    out.uncertainNodes = horizonRoots.uncertainNodes +
                         escapeRoots.uncertainNodes +
                         diskRoots.uncertainNodes;
    out.diskRootCount = diskRoots.count;
    if ((horizonEnabled &&
         horizonRoots.status == KerrKSCertStatusAmbiguousV1) ||
        (escapeEnabled &&
         escapeRoots.status == KerrKSCertStatusAmbiguousV1) ||
        (diskEnabled &&
         diskRoots.status == KerrKSCertStatusAmbiguousV1)) {
        out.status = KerrKSCertStatusAmbiguousV1;
        out.reasonMask |= 1u << 3;
        out.terminalDebug =
            horizonRoots.status == KerrKSCertStatusAmbiguousV1
                ? horizonRoots.terminalDebug
                : escapeRoots.status == KerrKSCertStatusAmbiguousV1
                    ? escapeRoots.terminalDebug
                    : diskRoots.terminalDebug;
        return true;
    }

    KerrKSCertBracketV1 candidate[5];
    uint candidateKind[5];
    uint candidateCount = 0u;
    if (horizonEnabled && horizonRoots.count > 0u) {
        out.horizon = horizonRoots.root[0];
        candidate[candidateCount] = out.horizon;
        candidateKind[candidateCount++] = KerrKSCertEventHorizonV1;
        out.candidateMask |= 1u;
    }
    if (escapeEnabled && escapeRoots.count > 0u) {
        out.escape = escapeRoots.root[0];
        candidate[candidateCount] = out.escape;
        candidateKind[candidateCount++] = KerrKSCertEventEscapeV1;
        out.candidateMask |= 2u;
    }
    for (uint index = 0u; index < min(diskRoots.count, 3u); ++index) {
        out.disk[index] = diskRoots.root[index];
        int support = kerr_ks_cert_disk_support_v1(
            innerNode, outerNode, diskRoots.root[index]
        );
        if (support < 0) {
            out.status = KerrKSCertStatusAmbiguousV1;
            out.reasonMask |= 1u << 4;
            return true;
        }
        if (support > 0) {
            if (candidateCount >= 5u) return false;
            candidate[candidateCount] = diskRoots.root[index];
            candidateKind[candidateCount++] = KerrKSCertEventDiskV1;
            out.candidateMask |= 4u;
        }
    }
    if (diskRoots.count > 3u) {
        out.status = KerrKSCertStatusAmbiguousV1;
        out.reasonMask |= 1u << 5;
        return true;
    }
    if (candidateCount == 0u) {
        out.status = KerrKSCertStatusNoneV1;
        return true;
    }

#if defined(BH_KS_CERT_EVENT_MUTATE_FIXED_PRIORITY) && \
    (BH_KS_CERT_EVENT_MUTATE_FIXED_PRIORITY)
    uint selectedIndex = 0u;
    for (uint index = 0u; index < candidateCount; ++index) {
        if (candidateKind[index] == KerrKSCertEventHorizonV1) {
            selectedIndex = index;
            break;
        }
    }
#else
    uint selectedIndex = 0u;
    for (uint index = 1u; index < candidateCount; ++index) {
        if (kerr_ks_cert_bracket_before_v1(
                candidate[index], candidate[selectedIndex])) {
            selectedIndex = index;
        }
    }
#endif
    for (uint index = 0u; index < candidateCount; ++index) {
        if (index == selectedIndex) continue;
        if (!kerr_ks_cert_bracket_before_v1(
                candidate[selectedIndex], candidate[index])) {
            out.status = KerrKSCertStatusAmbiguousV1;
            out.reasonMask |= 1u << 6;
            return true;
        }
    }
    out.selected = candidate[selectedIndex];
    out.eventKind = candidateKind[selectedIndex];
    out.status = KerrKSCertStatusEventV1;
    return true;
}

static inline float kerr_ks_cartesian_hamiltonian_scale_v2(
    KerrKSCartState state,
    KerrKSCartGeometry geometry) {
    float3 spatialP = state.P.yzw;
    float lDotP = -state.P.x + dot(geometry.n, spatialP);
    float canonicalMagnitude = state.P.x * state.P.x +
                               dot(spatialP, spatialP);
    float interactionMagnitude = abs(geometry.f * lDotP * lDotP);
    float scale = canonicalMagnitude + interactionMagnitude;
    return isfinite(scale) && scale > 0.0 ? scale : 0.0;
}

static inline bool kerr_ks_cartesian_invariants_v2(
    KerrKSCartState state,
    float spin,
    float mass,
    thread float& normalizedHamiltonian,
    thread float& pT,
    thread float& pPhi) {
    KerrKSCartGeometry geometry;
    if (!kerr_ks_cartesian_geometry(
            state.X.yzw, spin, mass, geometry)) return false;
    float scale = kerr_ks_cartesian_hamiltonian_scale_v2(state, geometry);
    float twoH = kerr_ks_cartesian_two_hamiltonian(state, geometry);
    pT = state.P.x;
    pPhi = kerr_ks_cartesian_p_phi(state);
    if (!(scale > 0.0) || !isfinite(twoH) ||
        !isfinite(pT) || !isfinite(pPhi)) return false;
    normalizedHamiltonian = abs(twoH) / scale;
    return isfinite(normalizedHamiltonian);
}

static __attribute__((noinline)) bool
kerr_ks_cartesian_direct_fractional_dp5_v2(
    KerrKSCartState parentStart,
    float parentStep,
    float fraction,
    float spin,
    float mass,
    float absoluteToleranceX,
    float absoluteToleranceP,
    float relativeTolerance,
    float normalizedHamiltonianCap,
    float killingTolerance,
    float initialPT,
    float initialPPhi,
    thread KerrKSCartState& stateOut,
    thread float& trialErrorOut,
    thread float& normalizedHamiltonianOut,
    thread float& pTDriftOut,
    thread float& pPhiDriftOut) {
    if (!isfinite(fraction) || fraction < 0.0 || fraction > 1.0 ||
        !(normalizedHamiltonianCap > 0.0) ||
        !(killingTolerance > 0.0) ||
        !isfinite(normalizedHamiltonianCap) ||
        !isfinite(killingTolerance)) return false;
    if (fraction == 0.0) {
        stateOut = parentStart;
        trialErrorOut = 0.0;
    } else {
        KerrKSCartDP5Trial trial;
        if (!kerr_ks_cartesian_dp5_trial(
                parentStart, parentStep * fraction, spin, mass,
                absoluteToleranceX, absoluteToleranceP,
                relativeTolerance, trial)) return false;
#if !defined(BH_KS_CERT_EVENT_MUTATE_FRACTION_ERROR_BYPASS) || \
    !(BH_KS_CERT_EVENT_MUTATE_FRACTION_ERROR_BYPASS)
        if (trial.errorNorm > 1.0) return false;
#endif
        stateOut = trial.state5;
        trialErrorOut = trial.errorNorm;
    }
    float pT = 0.0;
    float pPhi = 0.0;
    if (!kerr_ks_cartesian_invariants_v2(
            stateOut, spin, mass, normalizedHamiltonianOut, pT, pPhi)) {
        return false;
    }
    pTDriftOut = abs(pT - initialPT);
    pPhiDriftOut = abs(pPhi - initialPPhi);
    float momentumScale = max(max(abs(initialPT), abs(initialPPhi)),
                              length(parentStart.P));
    float driftCap = killingTolerance * max(momentumScale, FLT_MIN);
#if !defined(BH_KS_CERT_EVENT_MUTATE_FRACTION_H_BYPASS) || \
    !(BH_KS_CERT_EVENT_MUTATE_FRACTION_H_BYPASS)
    if (normalizedHamiltonianOut > normalizedHamiltonianCap) return false;
#endif
#if !defined(BH_KS_CERT_EVENT_MUTATE_KILLING_DRIFT_BYPASS) || \
    !(BH_KS_CERT_EVENT_MUTATE_KILLING_DRIFT_BYPASS)
    if (pTDriftOut > driftCap || pPhiDriftOut > driftCap) return false;
#endif
    return all(isfinite(stateOut.X)) && all(isfinite(stateOut.P)) &&
           isfinite(trialErrorOut) && isfinite(pTDriftOut) &&
           isfinite(pPhiDriftOut);
}

static inline bool kerr_ks_cert_dyadic_float_enclosure_v1(
    KerrKSCertBracketV1 bracket,
    thread float& lo,
    thread float& hi,
    thread uint& collapsed) {
    if (bracket.valid == 0u ||
        bracket.depth > KerrKSCertMaximumDepthV1) return false;
    float scale = exp2(-float(bracket.depth));
    float rawLo = float(bracket.loNumerator) * scale;
    float rawHi = float(bracket.hiNumerator) * scale;
    if (!isfinite(rawLo) || !isfinite(rawHi)) return false;
    collapsed = as_type<uint>(rawLo) == as_type<uint>(rawHi) ? 1u : 0u;
    lo = max(0.0, nextafter(nextafter(rawLo, -FLT_MAX), -FLT_MAX));
    hi = min(1.0, nextafter(nextafter(rawHi, FLT_MAX), FLT_MAX));
    return isfinite(lo) && isfinite(hi) && lo < hi;
}

#endif

struct KerrInvMetricPrimitives {
    float r;
    float theta;
    float a;
    float a2;
    float r2;
    float rsqPlusA2;
    float sinTheta;
    float cosTheta;
    float sin2;
    float cos2;
    float sinCos;
    float sigma;
    float delta;
    float invSigma;
    float invDelta;
    float invSigmaDelta;
    float invSin2;
    float radialLogC;
    float thetaLogC;
};

struct KerrInvMetricDerivatives {
    float drGtt;
    float drGtphi;
    float drGphiphi;
    float drGrr;
    float drGthetatheta;
    float dthetaGtt;
    float dthetaGtphi;
    float dthetaGphiphi;
    float dthetaGrr;
    float dthetaGthetatheta;
};

static inline KerrInvMetricPrimitives kerr_inv_metric_primitives(float r,
                                                                  float theta,
                                                                  float a) {
    KerrInvMetricPrimitives p;
    p.r = max(r, 1.0e-6);
    p.theta = clamp(theta, 1.0e-5, M_PI - 1.0e-5);
    p.a = a;
    p.a2 = a * a;
    p.r2 = p.r * p.r;
    p.rsqPlusA2 = p.r2 + p.a2;
    p.sinTheta = sin(p.theta);
    p.cosTheta = cos(p.theta);
    // theta is already kept off the singular BL axis. A second, unrelated
    // sin^2 floor shifts the south-pole surface and breaks north/south
    // symmetry, so no independent angular floor is applied here.
    p.sin2 = p.sinTheta * p.sinTheta;
    p.cos2 = p.cosTheta * p.cosTheta;
    p.sinCos = p.sinTheta * p.cosTheta;
    p.sigma = fma(p.a2, p.cos2, p.r2);
    p.delta = max(kerr_compensated_product_sum(p.r, p.r - 2.0, a, a),
                  1.0e-10);
    p.invSigma = 1.0 / p.sigma;
    p.invDelta = 1.0 / p.delta;
    p.invSigmaDelta = p.invSigma * p.invDelta;
    p.invSin2 = 1.0 / p.sin2;
    // C=(Sigma Delta)^-1, so d_r C=-2 C radialLogC and
    // d_theta C=C thetaLogC. These logarithmic derivatives avoid the
    // overflowing (Sigma Delta)^2 quotient used by the old RHS.
    p.radialLogC = p.r * p.invSigma + (p.r - 1.0) * p.invDelta;
    p.thetaLogC = 2.0 * p.a2 * p.sinCos * p.invSigma;
    return p;
}

static inline KerrInvMetric kerr_inv_metric_from_primitives(KerrInvMetricPrimitives p) {
    float k = 2.0 * p.r * p.rsqPlusA2 * p.invSigmaDelta;
    float w = 2.0 * p.a * p.r * p.invSigmaDelta;
    float phiNumerator = p.delta - p.a2 * p.sin2;

    KerrInvMetric g;
    // A=Sigma*Delta+2*r*(r^2+a^2).
    g.gtt = -1.0 - k;
    g.gtphi = -w;
    // Equivalent to 1/(Sigma sin^2 theta)-a^2/(Sigma Delta), but the
    // single numerator is better conditioned at the stationary-limit zero.
    g.gphiphi = phiNumerator * p.invSigmaDelta * p.invSin2;
    g.grr = p.delta * p.invSigma;
    g.gthetatheta = p.invSigma;
    return g;
}

static inline KerrInvMetricDerivatives
kerr_inv_metric_derivatives_from_primitives(KerrInvMetricPrimitives p,
                                             KerrInvMetric g) {
    float k = 2.0 * p.r * p.rsqPlusA2 * p.invSigmaDelta;
    float w = 2.0 * p.a * p.r * p.invSigmaDelta;
    float invSigma2 = p.invSigma * p.invSigma;

    KerrInvMetricDerivatives d;
    d.drGtt = -k * (1.0 / p.r + 2.0 * p.r / p.rsqPlusA2
                    - 2.0 * p.radialLogC);
    d.drGtphi = -w * (1.0 / p.r - 2.0 * p.radialLogC);
    d.drGphiphi = -2.0 * p.r * invSigma2 * p.invSin2
                + 2.0 * p.a2 * p.invSigmaDelta * p.radialLogC;

    // d_r(Delta/Sigma)=2 B/Sigma^2 with
    // B=r(r-a^2 sin^2 theta)-a^2 cos^2 theta.
    float aSin = p.a * p.sinTheta;
    float radialNumeratorGrr = kerr_compensated_product_sum(
        p.r, p.r - aSin * aSin, -p.a, p.a * p.cos2
    );
    d.drGrr = 2.0 * radialNumeratorGrr * invSigma2;
    d.drGthetatheta = -2.0 * p.r * invSigma2;

    d.dthetaGtt = -k * p.thetaLogC;
    d.dthetaGtphi = -w * p.thetaLogC;
    float sigmaMinusA2Sin2 = p.sigma - p.a2 * p.sin2;
    float phiThetaBracket = sigmaMinusA2Sin2 * invSigma2
                          * p.invSin2 * p.invSin2
                          + p.a2 * p.a2 * p.invSigma * p.invSigmaDelta;
    d.dthetaGphiphi = -2.0 * p.sinCos * phiThetaBracket;
    d.dthetaGrr = 2.0 * p.a2 * p.sinCos * p.invSigma * g.grr;
    d.dthetaGthetatheta = 2.0 * p.a2 * p.sinCos * invSigma2;
    return d;
}

static inline KerrCovMetric kerr_cov_metric(float r, float theta, float a) {
    float rr = max(r, 1e-6);
    float th = clamp(theta, 1e-5, M_PI - 1e-5);
    float sth = sin(th);
    float cth = cos(th);
    float sth2 = sth * sth;
    float cth2 = cth * cth;

    float sigma = rr * rr + a * a * cth2;
    float delta = rr * rr - 2.0 * rr + a * a;
    float rsqPlusA2 = rr * rr + a * a;
    float A = rsqPlusA2 * rsqPlusA2 - a * a * delta * sth2;

    KerrCovMetric g;
    g.gtt = -(1.0 - (2.0 * rr / sigma));
    g.gtphi = -(2.0 * a * rr * sth2 / sigma);
    g.gphiphi = (A * sth2 / sigma);
    g.grr = sigma / max(delta, 1e-10);
    g.gthetatheta = sigma;
    g.sigma = sigma;
    g.delta = delta;
    g.A = A;
    return g;
}

static inline float observer_bl_dot(KerrCovMetric g, float4 x, float4 y) {
    return g.gtt * x.x * y.x
         + g.gtphi * (x.x * y.w + x.w * y.x)
         + g.grr * x.y * y.y
         + g.gthetatheta * x.z * y.z
         + g.gphiphi * x.w * y.w;
}

// Convert q^(a)=(-1,n_LOS) from the packed observer rest tetrad into the
// static-Schwarzschild normalization used by the spherical-plane integrator.
// The affine rescaling is retained in observerEnergyScale so radial/polar
// custom boosts reach the invariant transfer numerator.
static inline bool observer_init_schwarzschild_backward(const float3 dirWorld,
                                                         constant Params& P,
                                                         ObserverStateV1 O,
                                                         thread float3& backwardWorldDir,
                                                         thread float& observerEnergyScale) {
    if (!observer_state_v1_valid(O)) return false;
    if ((O.header.w & ObserverFlagExactAxisLimit) != 0u) {
        // The regular Schwarzschild pole has no preferred azimuth.  Static
        // and ZAMO coincide there, and the host rejects a custom pole boost.
        // Do not round-trip a transverse screen ray through the singular BL
        // e_phi ~ 1/sin(theta) component: that amplifies float error and
        // breaks axial symmetry even though the local geometry is regular.
        if (O.header.z != ObserverModeStatic && O.header.z != ObserverModeZAMO) return false;
        float norm = length(dirWorld);
        if (!(norm > 1.0e-8) || !all(isfinite(dirWorld))) return false;
        backwardWorldDir = dirWorld / norm;
        observerEnergyScale = 1.0;
        return true;
    }
    float3 nLocal = normalize(float3(dot(dirWorld, P.planeX),
                                     dot(dirWorld, P.planeY),
                                     dot(dirWorld, P.z)));
    float4 q = -O.uBL + nLocal.x * O.eRightBL + nLocal.y * O.eUpBL + nLocal.z * O.eBackBL;
    KerrCovMetric cov = kerr_cov_metric(O.eventBL.y, O.eventBL.z, 0.0);
    float qDotObserver = observer_bl_dot(cov, q, O.uBL);
    float qNull = observer_bl_dot(cov, q, q);
    float w = max(1.0 - 2.0 / max(O.eventBL.y, 2.0001), 1e-8);
    float qHatT = sqrt(w) * q.x;
    if (!(qHatT < -1e-8) || !(qDotObserver > 1e-8) ||
        !isfinite(qNull) || abs(qNull) > 2e-3 * max(qDotObserver * qDotObserver, 1.0)) return false;

    float theta = O.eventBL.z;
    float phi = O.eventBL.w;
    float st = sin(theta), ct = cos(theta), sp = sin(phi), cp = cos(phi);
    float3 eR = float3(st * cp, st * sp, ct);
    float3 eTheta = float3(ct * cp, ct * sp, -st);
    float3 ePhi = float3(-sp, cp, 0.0);
    float3 qSpatialStatic = float3(q.y / sqrt(w),
                                    O.eventBL.y * q.z,
                                    O.eventBL.y * max(st, 1e-5) * q.w);
    float3 world = qSpatialStatic.x * eR + qSpatialStatic.y * eTheta + qSpatialStatic.z * ePhi;
    float worldLen = length(world);
    if (!(worldLen > 1e-8) || !all(isfinite(world))) return false;
    backwardWorldDir = world / worldLen;
    observerEnergyScale = qDotObserver / (-qHatT);
    return observerEnergyScale > 0.0 && isfinite(observerEnergyScale);
}

static inline KerrInvMetric kerr_inv_metric(float r, float theta, float a) {
    KerrInvMetricPrimitives p = kerr_inv_metric_primitives(r, theta, a);
    return kerr_inv_metric_from_primitives(p);
}

static inline void kerr_rhs_hamiltonian(KerrState s,
                                        float a,
                                        KerrRayConstants rayConstants,
                                        thread KerrDeriv& dy,
                                        thread float& nullResidual)
{
    KerrInvMetricPrimitives p = kerr_inv_metric_primitives(s.r, s.theta, a);
    // The integrator evolves the backward, past-directed q=-k, normalized by
    // q.u_obs. The externally stored constants are the normalized covariant
    // components themselves. The frozen Phase-1 adapter constructs exactly
    // {q_t=+1, q_phi=-lambda}; production may carry either sign or zero q_t.
    float q_t = rayConstants.qT;
    float q_phi = rayConstants.qPhi;
    float q_r = s.pr;
    float q_theta = s.ptheta;

    KerrInvMetric g = kerr_inv_metric_from_primitives(p);
    KerrInvMetricDerivatives dg =
        kerr_inv_metric_derivatives_from_primitives(p, g);

    // 2. 위치의 도함수 계산 (x_dot = g^{mu nu} p_nu)
    dy.t = g.gtt * q_t + g.gtphi * q_phi;
    dy.phi = g.gtphi * q_t + g.gphiphi * q_phi;
    dy.r = g.grr * q_r;
    dy.theta = g.gthetatheta * q_theta;

    // 3. 구성 요소들의 해석적 편미분 (Analytical Partial Derivatives)
    // g^{tt} 편미분
    // g^{t\phi} 편미분
    // g^{\phi\phi} 편미분 (몫의 미분법 적용)
    // g^{rr} 편미분
    // g^{\theta\theta} 편미분
    // 4. 운동량의 도함수 계산 (p_dot = -0.5 * d g^{mu nu} / d x^alpha * p_mu * p_nu)
    float pr2 = q_r * q_r;
    float pth2 = q_theta * q_theta;

    float termR = dg.drGtt * q_t * q_t
                + 2.0 * dg.drGtphi * q_t * q_phi
                + dg.drGphiphi * q_phi * q_phi
                + dg.drGrr * pr2
                + dg.drGthetatheta * pth2;
                
    float termT = dg.dthetaGtt * q_t * q_t
                + 2.0 * dg.dthetaGtphi * q_t * q_phi
                + dg.dthetaGphiphi * q_phi * q_phi
                + dg.dthetaGrr * pr2
                + dg.dthetaGthetatheta * pth2;

    dy.pr = -0.5 * termR;
    dy.ptheta = -0.5 * termT;

    // 5. 빛의 보존량 검증 (Null constraint residual)
    nullResidual = g.gtt * q_t * q_t
                 + 2.0 * g.gtphi * q_t * q_phi
                 + g.gphiphi * q_phi * q_phi
                 + g.grr * pr2
                 + g.gthetatheta * pth2;
}

static inline void kerr_dp45_trial(KerrState s,
                                   float h,
                                   float a,
                                   KerrRayConstants rayConstants,
                                   thread KerrState& outState,
                                   thread float& errNorm,
                                   thread float& nullResidualOut)
{
    const float a21 = 1.0 / 5.0;
    const float a31 = 3.0 / 40.0, a32 = 9.0 / 40.0;
    const float a41 = 44.0 / 45.0, a42 = -56.0 / 15.0, a43 = 32.0 / 9.0;
    const float a51 = 19372.0 / 6561.0, a52 = -25360.0 / 2187.0, a53 = 64448.0 / 6561.0, a54 = -212.0 / 729.0;
    const float a61 = 9017.0 / 3168.0, a62 = -355.0 / 33.0, a63 = 46732.0 / 5247.0, a64 = 49.0 / 176.0, a65 = -5103.0 / 18656.0;
    const float a71 = 35.0 / 384.0, a73 = 500.0 / 1113.0, a74 = 125.0 / 192.0, a75 = -2187.0 / 6784.0, a76 = 11.0 / 84.0;

    const float b1 = 5179.0 / 57600.0, b3 = 7571.0 / 16695.0, b4 = 393.0 / 640.0;
    const float b5 = -92097.0 / 339200.0, b6 = 187.0 / 2100.0, b7 = 1.0 / 40.0;

    KerrDeriv k1, k2, k3, k4, k5, k6, k7;
    float nr1, nr2, nr3, nr4, nr5, nr6, nr7;
    kerr_rhs_hamiltonian(s, a, rayConstants, k1, nr1);

    KerrState s2 = kerr_state_add(s, k1, h * a21);
    kerr_rhs_hamiltonian(s2, a, rayConstants, k2, nr2);

    KerrState s3 = s;
    s3.t += h * (a31 * k1.t + a32 * k2.t);
    s3.r += h * (a31 * k1.r + a32 * k2.r);
    s3.theta += h * (a31 * k1.theta + a32 * k2.theta);
    s3.phi += h * (a31 * k1.phi + a32 * k2.phi);
    s3.pr += h * (a31 * k1.pr + a32 * k2.pr);
    s3.ptheta += h * (a31 * k1.ptheta + a32 * k2.ptheta);
    kerr_rhs_hamiltonian(s3, a, rayConstants, k3, nr3);

    KerrState s4 = s;
    s4.t += h * (a41 * k1.t + a42 * k2.t + a43 * k3.t);
    s4.r += h * (a41 * k1.r + a42 * k2.r + a43 * k3.r);
    s4.theta += h * (a41 * k1.theta + a42 * k2.theta + a43 * k3.theta);
    s4.phi += h * (a41 * k1.phi + a42 * k2.phi + a43 * k3.phi);
    s4.pr += h * (a41 * k1.pr + a42 * k2.pr + a43 * k3.pr);
    s4.ptheta += h * (a41 * k1.ptheta + a42 * k2.ptheta + a43 * k3.ptheta);
    kerr_rhs_hamiltonian(s4, a, rayConstants, k4, nr4);

    KerrState s5 = s;
    s5.t += h * (a51 * k1.t + a52 * k2.t + a53 * k3.t + a54 * k4.t);
    s5.r += h * (a51 * k1.r + a52 * k2.r + a53 * k3.r + a54 * k4.r);
    s5.theta += h * (a51 * k1.theta + a52 * k2.theta + a53 * k3.theta + a54 * k4.theta);
    s5.phi += h * (a51 * k1.phi + a52 * k2.phi + a53 * k3.phi + a54 * k4.phi);
    s5.pr += h * (a51 * k1.pr + a52 * k2.pr + a53 * k3.pr + a54 * k4.pr);
    s5.ptheta += h * (a51 * k1.ptheta + a52 * k2.ptheta + a53 * k3.ptheta + a54 * k4.ptheta);
    kerr_rhs_hamiltonian(s5, a, rayConstants, k5, nr5);

    KerrState s6 = s;
    s6.t += h * (a61 * k1.t + a62 * k2.t + a63 * k3.t + a64 * k4.t + a65 * k5.t);
    s6.r += h * (a61 * k1.r + a62 * k2.r + a63 * k3.r + a64 * k4.r + a65 * k5.r);
    s6.theta += h * (a61 * k1.theta + a62 * k2.theta + a63 * k3.theta + a64 * k4.theta + a65 * k5.theta);
    s6.phi += h * (a61 * k1.phi + a62 * k2.phi + a63 * k3.phi + a64 * k4.phi + a65 * k5.phi);
    s6.pr += h * (a61 * k1.pr + a62 * k2.pr + a63 * k3.pr + a64 * k4.pr + a65 * k5.pr);
    s6.ptheta += h * (a61 * k1.ptheta + a62 * k2.ptheta + a63 * k3.ptheta + a64 * k4.ptheta + a65 * k5.ptheta);
    kerr_rhs_hamiltonian(s6, a, rayConstants, k6, nr6);

    KerrState s7 = s;
    s7.t += h * (a71 * k1.t + a73 * k3.t + a74 * k4.t + a75 * k5.t + a76 * k6.t);
    s7.r += h * (a71 * k1.r + a73 * k3.r + a74 * k4.r + a75 * k5.r + a76 * k6.r);
    s7.theta += h * (a71 * k1.theta + a73 * k3.theta + a74 * k4.theta + a75 * k5.theta + a76 * k6.theta);
    s7.phi += h * (a71 * k1.phi + a73 * k3.phi + a74 * k4.phi + a75 * k5.phi + a76 * k6.phi);
    s7.pr += h * (a71 * k1.pr + a73 * k3.pr + a74 * k4.pr + a75 * k5.pr + a76 * k6.pr);
    s7.ptheta += h * (a71 * k1.ptheta + a73 * k3.ptheta + a74 * k4.ptheta + a75 * k5.ptheta + a76 * k6.ptheta);
    kerr_rhs_hamiltonian(s7, a, rayConstants, k7, nr7);

    KerrState y5 = s7;
    KerrState y4 = s;
    y4.t += h * (b1 * k1.t + b3 * k3.t + b4 * k4.t + b5 * k5.t + b6 * k6.t + b7 * k7.t);
    y4.r += h * (b1 * k1.r + b3 * k3.r + b4 * k4.r + b5 * k5.r + b6 * k6.r + b7 * k7.r);
    y4.theta += h * (b1 * k1.theta + b3 * k3.theta + b4 * k4.theta + b5 * k5.theta + b6 * k6.theta + b7 * k7.theta);
    y4.phi += h * (b1 * k1.phi + b3 * k3.phi + b4 * k4.phi + b5 * k5.phi + b6 * k6.phi + b7 * k7.phi);
    y4.pr += h * (b1 * k1.pr + b3 * k3.pr + b4 * k4.pr + b5 * k5.pr + b6 * k6.pr + b7 * k7.pr);
    y4.ptheta += h * (b1 * k1.ptheta + b3 * k3.ptheta + b4 * k4.ptheta + b5 * k5.ptheta + b6 * k6.ptheta + b7 * k7.ptheta);

    float eT = abs(y5.t - y4.t) / max(1.0, max(abs(s.t), abs(y5.t)));
    float eR = abs(y5.r - y4.r) / max(1.0, max(abs(s.r), abs(y5.r)));
    float eTheta = abs(y5.theta - y4.theta) / max(1.0, max(abs(s.theta), abs(y5.theta)));
    float ePhi = abs(y5.phi - y4.phi) / max(1.0, max(abs(s.phi), abs(y5.phi)));
    float ePr = abs(y5.pr - y4.pr) / max(1.0, max(abs(s.pr), abs(y5.pr)));
    float ePth = abs(y5.ptheta - y4.ptheta) / max(1.0, max(abs(s.ptheta), abs(y5.ptheta)));
    errNorm = max(max(max(eT, eR), max(eTheta, ePhi)), max(ePr, ePth));
    if (!isfinite(errNorm)) errNorm = 1e30;

    outState = y5;
    nullResidualOut = nr7;
}

// The production camera launch and the opt-in signed-q_t validation probe
// share this single affine-normalization boundary.  Keep the statement order
// stable: binary32 cancellation near q_t=0 is part of the Phase-2 evidence,
// and the regular chart is q/(q.u_obs), never a ratio with q_t.
static inline __attribute__((always_inline)) bool
kerr_init_observer_normalized_canonical(
    float4 q,
    float a,
    float r0,
    float theta0,
    float phi0,
    ObserverStateV1 O,
    thread KerrState& state,
    thread KerrRayConstants& rayConstants)
{
    KerrCovMetric cov = kerr_cov_metric(r0, theta0, a);
    if (!(cov.delta > 1e-8) || !all(isfinite(q))) return false;

    float q_t = cov.gtt * q.x + cov.gtphi * q.w;
    float q_phi = cov.gtphi * q.x + cov.gphiphi * q.w;
    float qDotObserver = observer_bl_dot(cov, q, O.uBL);
    float qNull = observer_bl_dot(cov, q, q);

    // q.u_obs is strictly positive for a past-directed null q and a
    // future-directed timelike observer, including directions with signed or
    // exactly zero E_infinity=q_t. It is therefore a regular affine gauge on
    // the complete local sky, unlike division by q_t in the ergoregion.
    if (!(qDotObserver > 1e-8) ||
        !isfinite(qNull) || abs(qNull) > 2e-3 * max(qDotObserver * qDotObserver, 1.0)) return false;

    state.t = 0.0;
    state.r = r0;
    state.theta = theta0;
    state.phi = phi0;
    float invObserverEnergy = 1.0 / qDotObserver;
    state.pr = (cov.grr * q.y) * invObserverEnergy;
    state.ptheta = (cov.gthetatheta * q.z) * invObserverEnergy;
    float qTObserver = q_t * invObserverEnergy;
    float qPhiObserver = q_phi * invObserverEnergy;
    float alphaZamo = sqrt(max((cov.sigma * cov.delta) / max(cov.A, 1e-12), 1e-12));
    float omegaZamo = (2.0 * a * r0) / max(cov.A, 1e-12);
    float qDotZamo = (q_t + omegaZamo * q_phi) / alphaZamo;
    if (!(qDotZamo > 1e-8) || !isfinite(qDotZamo)) return false;
    float observerEnergyRatio = qDotObserver / qDotZamo;
    rayConstants = kerr_ray_constants_observer_adapter(
        qTObserver, qPhiObserver, observerEnergyRatio
    );

    KerrInvMetric inv = kerr_inv_metric(state.r, state.theta, a);
    float rest = inv.gtt * rayConstants.qT * rayConstants.qT
               + 2.0 * inv.gtphi * rayConstants.qT * rayConstants.qPhi
               + inv.gphiphi * rayConstants.qPhi * rayConstants.qPhi
               + inv.gthetatheta * state.ptheta * state.ptheta;
    float rhs = -rest;
    if (rhs < -1e-3) return false;
    if (!isfinite(state.pr) || !isfinite(state.ptheta) ||
        !(observerEnergyRatio > 0.0) || !isfinite(observerEnergyRatio) ||
        !kerr_ray_constants_finite(rayConstants)) return false;
    return true;
}

static inline bool kerr_init_backward_hamiltonian(const float3 camPos,
                                                  const float3 dirWorld,
                                                  float a,
                                                  constant Params& P,
                                                  ObserverStateV1 O,
                                                  thread KerrState& state,
                                                  thread KerrRayConstants& rayConstants,
                                                  thread float& horizonGeom)
{
    if (!observer_state_v1_valid(O)) return false;
    float rCamMeters = length(camPos);
    if (!(rCamMeters > 1e-12)) return false;
    float r0 = O.eventBL.y;
    float theta0 = O.eventBL.z;
    float phi0 = O.eventBL.w;
    if (!(r0 > 1.0) || !isfinite(theta0) || !isfinite(phi0)) return false;

    float cosTheta0 = clamp(camPos.z / rCamMeters, -1.0, 1.0);
    float rhoCam = length(camPos.xy);
    bool cameraOnAxis = ((O.header.w & ObserverFlagExactAxisLimit) != 0u) ||
                        rhoCam <= 1.0e-8 * rCamMeters;

    float4 q;
    if (cameraOnAxis) {
        // Regular axis-limit adapter retained for the default/static/ZAMO
        // single-event modes. At the BL axis one fixed azimuth cannot encode
        // both transverse directions; choose the ray's gauge as in the exact
        // local Cartesian patch so L_z tends to zero without a 1/sin(theta)
        // singular launch.
        float transverse2 = dot(dirWorld.xy, dirWorld.xy);
        if (transverse2 > 1.0e-16) {
            float poleSign = (cosTheta0 >= 0.0) ? 1.0 : -1.0;
            phi0 = atan2(poleSign * dirWorld.y, poleSign * dirWorld.x);
        }
        float sinTheta0 = sin(theta0);
        float cosTheta0v = cos(theta0);
        float sinPhi0 = sin(phi0);
        float cosPhi0 = cos(phi0);
        float3 eR = float3(sinTheta0 * cosPhi0, sinTheta0 * sinPhi0, cosTheta0v);
        float3 eTheta = float3(cosTheta0v * cosPhi0, cosTheta0v * sinPhi0, -sinTheta0);
        float3 ePhi = float3(-sinPhi0, cosPhi0, 0.0);
        float3 n = float3(dot(dirWorld, eR), dot(dirWorld, eTheta), dot(dirWorld, ePhi));
        float nNorm = length(n);
        if (!(nNorm > 1e-8)) return false;
        n /= nNorm;
        KerrCovMetric axisCov = kerr_cov_metric(r0, theta0, a);
        float alpha = sqrt(max((axisCov.sigma * axisCov.delta) / max(axisCov.A, 1e-12), 1e-12));
        float omega = (2.0 * a * r0) / max(axisCov.A, 1e-12);
        q = float4(-1.0 / alpha,
                   n.x / sqrt(max(axisCov.grr, 1e-12)),
                   n.y / sqrt(max(axisCov.gthetatheta, 1e-12)),
                   omega * (-1.0 / alpha) + n.z / sqrt(max(axisCov.gphiphi, 1e-12)));
    } else {
        // Pixel coordinates first define q^(a)=(-1,n_LOS) in the camera rest
        // frame. The packed tetrad performs the only transformation to BL;
        // aberration is therefore physical and no image-space warp is used.
        float3 nLocal = normalize(float3(dot(dirWorld, P.planeX),
                                         dot(dirWorld, P.planeY),
                                         dot(dirWorld, P.z)));
        q = -O.uBL + nLocal.x * O.eRightBL + nLocal.y * O.eUpBL + nLocal.z * O.eBackBL;
    }

    if (!kerr_init_observer_normalized_canonical(
            q, a, r0, theta0, phi0, O, state, rayConstants)) return false;

    horizonGeom = 1.0 + sqrt(max(0.0, 1.0 - a * a));
    return true;
}

#endif
