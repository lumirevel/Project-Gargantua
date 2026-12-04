// Auto-split from integral.metal (Phase 2 refactor).
#if defined(BH_INCLUDE_VOLUME_RT) && (BH_INCLUDE_VOLUME_RT)
#ifndef BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE
#define BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE 32.0
#endif

struct VolumeAccum {
    float I;
    // Observer-to-source strict scalar transport keeps the foreground
    // transmission explicitly.  Legacy paths never read this member.
    float strictForegroundTransmission;
    float3 IVisNu; // observed-frame I_nu at CIE-fit anchors {650nm, 520nm, 425nm}
    float3 QVisNu;
    float3 UVisNu;
    float3 VVisNu;
    float w;
    // Scale-free fourth-temperature moment.  temp4Scaled stores
    // sum(weight * (T/tempScaleK)^4), with tempScaleK tracking the largest
    // contributing temperature.  This is thread-local and avoids overflowing
    // binary32 for physical electron temperatures near 1e10 K.
    float temp4Scaled;
    float tempScaleK;
    float g;
    float r;
    float vr;
    float noise;
    float x;
    float y;
    float z;
    float ox;
    float oy;
    float oz;
    float tau;
    float maxRho;
    float maxB2;
    float maxJ;
    float maxI;
    float maxAlpha;
    float maxSource;
    float maxEpsAbs;
    float maxABase;
    float maxACool;
    float maxJThermal;
    float maxJThermalBody;
    float maxJThin;
    float maxJThermalCloud;
    float maxJThermalCorona;
    float intJThermal;
    float intJThermalBody;
    float intJThin;
    float intJThermalCloud;
    float intJThermalCorona;
    float intJThermalWeighted;
    float intAlphaThermalPre;
    float intAlphaThermalPost;
    float intIThermal;
    float intIThermalBody;
    float intIThin;
    float intIThermalCloud;
    float intIThermalCorona;
    float maxThinWeight;
    float maxCoronaWeight;
    float maxSourceThermal;
    float maxSourceThin;
    float tauOneSource;
    float maxThetae;
    float maxSigmaProxy;
    float maxBetaInvProxy;
    float maxSpeed;
    float maxGamma;
    float tauOneRNorm;
    float tauOnePathRs;
    float pathRs;
    float maxFlowResidual;
    float emissHeight;
    float emissLayer;
    float emissWeight;
    float emissBodyLayerGate;
    float maxBodyProxy;
    // RT-COV-1b local-domain ledgers.  These are thread-local diagnostics,
    // not part of PackedParams or CollisionInfo64.
    float coefficientDomainExcludedPathRs;
    float magnetizationExcludedPathRs;
    float coefficientUnderflowTailPathRs;
    // Number and largest relative correction of Kerr RT quadrature nodes
    // reconstructed from the exact separated invariants after both ordinary
    // dense candidates failed the unchanged null gate.  Thread-local only:
    // no PackedParams, texture, or CollisionInfo ABI change.
    float maxInvariantSeparatedCorrection;
    float3 tauVis;
    uint  tauSurfaceMask;
    uint  samples;
    uint  invalidSamples;
    uint  coefficientDomainExcludedSamples;
    uint  magnetizationExcludedSamples;
    uint  coefficientUnderflowTailSamples;
    uint  invariantSeparatedDenseSamples;
    uint  surfaceHit;
    uint  visibleSpectrumMode; // 0=three CIE-fit I_nu anchors, 1=9-band CIE quadrature packed to XYZ
};

static inline void volume_accum_init(thread VolumeAccum& A) {
    A.I = 0.0;
    A.strictForegroundTransmission = 1.0;
    A.IVisNu = float3(0.0);
    A.QVisNu = float3(0.0);
    A.UVisNu = float3(0.0);
    A.VVisNu = float3(0.0);
    A.w = 0.0;
    A.temp4Scaled = 0.0;
    A.tempScaleK = 0.0;
    A.g = 0.0;
    A.r = 0.0;
    A.vr = 0.0;
    A.noise = 0.0;
    A.x = 0.0;
    A.y = 0.0;
    A.z = 0.0;
    A.ox = 0.0;
    A.oy = 0.0;
    A.oz = 0.0;
    A.tau = 0.0;
    A.maxRho = 0.0;
    A.maxB2 = 0.0;
    A.maxJ = 0.0;
    A.maxI = 0.0;
    A.maxAlpha = 0.0;
    A.maxSource = 0.0;
    A.maxEpsAbs = 0.0;
    A.maxABase = 0.0;
    A.maxACool = 0.0;
    A.maxJThermal = 0.0;
    A.maxJThermalBody = 0.0;
    A.maxJThin = 0.0;
    A.maxJThermalCloud = 0.0;
    A.maxJThermalCorona = 0.0;
    A.intJThermal = 0.0;
    A.intJThermalBody = 0.0;
    A.intJThin = 0.0;
    A.intJThermalCloud = 0.0;
    A.intJThermalCorona = 0.0;
    A.intJThermalWeighted = 0.0;
    A.intAlphaThermalPre = 0.0;
    A.intAlphaThermalPost = 0.0;
    A.intIThermal = 0.0;
    A.intIThermalBody = 0.0;
    A.intIThin = 0.0;
    A.intIThermalCloud = 0.0;
    A.intIThermalCorona = 0.0;
    A.maxThinWeight = 0.0;
    A.maxCoronaWeight = 0.0;
    A.maxSourceThermal = 0.0;
    A.maxSourceThin = 0.0;
    A.tauOneSource = 0.0;
    A.maxThetae = 0.0;
    A.maxSigmaProxy = 0.0;
    A.maxBetaInvProxy = 0.0;
    A.maxSpeed = 0.0;
    A.maxGamma = 1.0;
    A.tauOneRNorm = 0.0;
    A.tauOnePathRs = 0.0;
    A.pathRs = 0.0;
    A.maxFlowResidual = 0.0;
    A.emissHeight = 0.0;
    A.emissLayer = 0.0;
    A.emissWeight = 0.0;
    A.emissBodyLayerGate = 0.0;
    A.maxBodyProxy = 0.0;
    A.coefficientDomainExcludedPathRs = 0.0;
    A.magnetizationExcludedPathRs = 0.0;
    A.coefficientUnderflowTailPathRs = 0.0;
    A.maxInvariantSeparatedCorrection = 0.0;
    A.tauVis = float3(0.0);
    A.tauSurfaceMask = 0u;
    A.samples = 0u;
    A.invalidSamples = 0u;
    A.coefficientDomainExcludedSamples = 0u;
    A.magnetizationExcludedSamples = 0u;
    A.coefficientUnderflowTailSamples = 0u;
    A.invariantSeparatedDenseSamples = 0u;
    A.surfaceHit = 0u;
    A.visibleSpectrumMode = 0u;
}

static inline void volume_accum_note_transfer(thread VolumeAccum& A,
                                              float jObs,
                                              float aObs,
                                              float tauBefore,
                                              float dTau,
                                              float r,
                                              float ds,
                                              constant Params& P)
{
    float source = 0.0;
    if (aObs > 1e-30 && isfinite(jObs) && isfinite(aObs)) {
        source = max(jObs / max(aObs, 1e-30), 0.0);
        A.maxSource = max(A.maxSource, source);
    }
    if (A.tauOneRNorm <= 0.0 && tauBefore < 1.0 && tauBefore + dTau >= 1.0) {
        float f = clamp((1.0 - tauBefore) / max(dTau, 1e-12), 0.0, 1.0);
        A.tauOneRNorm = r / max(P.rs, 1e-6);
        A.tauOnePathRs = A.pathRs + f * ds / max(P.rs, 1e-6);
        A.tauOneSource = source;
    }
}

static inline void volume_cie_xyz_bar(float lam, thread float& x_bar, thread float& y_bar, thread float& z_bar) {
    float3 bar = bh_cie1931_xyz_bar(lam);
    x_bar = bar.x;
    y_bar = bar.y;
    z_bar = bar.z;
}

static inline float volume_visible_band_lambda_nm(uint k) {
    return 380.0 + (float(k) + 0.5) * (400.0 / 9.0);
}

static inline float volume_visible_band_get(thread const VolumeAccum& A, uint k) {
    if (k < 3u) return A.IVisNu[k];
    if (k < 6u) return A.QVisNu[k - 3u];
    return A.UVisNu[k - 6u];
}

static inline void volume_visible_band_set(thread VolumeAccum& A, uint k, float value) {
    if (k < 3u) {
        A.IVisNu[k] = value;
    } else if (k < 6u) {
        A.QVisNu[k - 3u] = value;
    } else {
        A.UVisNu[k - 6u] = value;
    }
}

static inline float3 volume_visible_bands_to_xyz(thread const VolumeAccum& A,
                                                 constant Params& P)
{
    float3 xyz = float3(0.0);
    const float dLamM = (400.0 / 9.0) * 1e-9;
    for (uint k = 0u; k < 9u; ++k) {
        float lamNm = volume_visible_band_lambda_nm(k);
        float lamM = lamNm * 1e-9;
        float iNu = max(volume_visible_band_get(A, k), 0.0);
        float iLam = iNu * P.c / max(lamM * lamM, 1e-30);
        float xBar, yBar, zBar;
        volume_cie_xyz_bar(lamNm, xBar, yBar, zBar);
        xyz += iLam * float3(xBar, yBar, zBar) * dLamM;
    }
    return max(xyz, float3(0.0));
}

static inline float volume_planck_nu(float nuHz, float tempK, constant Params& P) {
    const float H = 6.62607015e-34;
    float x = (H * nuHz) / max(P.k * tempK, 1e-30);
    x = clamp(x, 1e-8, 700.0);
    if (x > 80.0) return 0.0;
    float denom = max(precise::exp(x) - 1.0, 1e-20);
    return (2.0 * H * nuHz * nuHz * nuHz / max(P.c * P.c, 1e-30)) / denom;
}

static inline float3 volume_blackbody_observed_xyz(float tempK,
                                                   float g,
                                                   constant Params& P)
{
    // Current precision-volume bridge uses grey opacity. Under that assumption
    // the wavelength-dependent source function can be integrated directly in XYZ:
    // I_nu,obs = g^3 B_nu(nu_obs / g, T). This avoids storing a full per-band
    // volume state while preserving spectral color better than three RGB anchors.
    float3 xyz = float3(0.0);
    const uint bandCount = 12u;
    const float lamMinNm = 380.0;
    const float lamMaxNm = 750.0;
    const float dLamNm = (lamMaxNm - lamMinNm) / float(bandCount);
    const float dLamM = dLamNm * 1e-9;
    float gSafe = clamp(g, 1e-6, 1e6);
    float g3 = gSafe * gSafe * gSafe;
    for (uint k = 0u; k < bandCount; ++k) {
        float lamNm = lamMinNm + (float(k) + 0.5) * dLamNm;
        float lamM = lamNm * 1e-9;
        float nuObs = P.c / max(lamM, 1e-30);
        float nuEm = max(nuObs / gSafe, 1e3);
        float iNuObs = g3 * volume_planck_nu(nuEm, max(tempK, 1.0), P);
        float iLamObs = iNuObs * P.c / max(lamM * lamM, 1e-30);
        float xBar, yBar, zBar;
        volume_cie_xyz_bar(lamNm, xBar, yBar, zBar);
        xyz += iLamObs * float3(xBar, yBar, zBar) * dLamM;
    }
    return max(xyz, float3(0.0));
}

static inline void volume_accum_add_sample(thread VolumeAccum& A,
                                           float weight,
                                           float tempKelvin,
                                           float g,
                                           float r,
                                           float vr,
                                           float noise,
                                           float3 pos,
                                           float3 obs)
{
    if (!(weight > 0.0)) return;
    A.w += weight;
    // The strict single-frequency scalar lane derives an observer brightness
    // temperature from its final I_nu in the commit step and never consumes
    // this electron-temperature moment.  Legacy paths retain their historical
    // intensity-weighted fourth-power mean, but accumulate it relative to a
    // running temperature scale so a finite ~1e10 K sample cannot overflow.
    if (FC_COVARIANT_GRMHD_RT == 0u) {
        float temperatureK = max(tempKelvin, 1.0);
        if (A.tempScaleK > 0.0) {
            if (temperatureK > A.tempScaleK) {
                float oldToNew = A.tempScaleK / temperatureK;
                float oldToNew2 = oldToNew * oldToNew;
                A.temp4Scaled = A.temp4Scaled * oldToNew2 * oldToNew2 + weight;
                A.tempScaleK = temperatureK;
            } else {
                float relativeT = temperatureK / A.tempScaleK;
                float relativeT2 = relativeT * relativeT;
                A.temp4Scaled += weight * relativeT2 * relativeT2;
            }
        } else {
            A.tempScaleK = temperatureK;
            A.temp4Scaled = weight;
        }
    }
    A.g += weight * g;
    A.r += weight * r;
    A.vr += weight * vr;
    A.noise += weight * noise;
    A.x += weight * pos.x;
    A.y += weight * pos.y;
    A.z += weight * pos.z;
    A.ox += weight * obs.x;
    A.oy += weight * obs.y;
    A.oz += weight * obs.z;
    A.samples += 1u;
}

// Shared RT-COV-1a/1b local transfer algebra.  Keeping the validation probe
// and the opt-in production lane on these exact helpers prevents a validated
// test-only formula from drifting away from the renderer implementation.
enum RTCovariantProbeStatus : uint {
    RTCovariantProbeStatusValid = 0u,
    RTCovariantProbeStatusInvalidHeader = 1u,
    RTCovariantProbeStatusInvalidGeometry = 2u,
    RTCovariantProbeStatusInvalidCanonicalRay = 3u,
    RTCovariantProbeStatusInvalidVelocity = 4u,
    RTCovariantProbeStatusInvalidFluidFrame = 5u,
    RTCovariantProbeStatusInvalidFrequency = 6u,
    RTCovariantProbeStatusInvalidCoefficients = 7u,
    RTCovariantProbeStatusNonFiniteOutput = 8u,
};

// ABI-preserving first-failure telemetry for the production RT-COV-1b
// segment integrator.  These values are written only into direct_world.x of
// an invalid terminal ray, where no physical background sample can be
// committed.  They never alter terminal classification or acceptance gates.
enum RTCovariantSegmentFailureV1 : uint {
    RTCovariantSegmentFailureNone = 0u,
    RTCovariantSegmentFailureInput = 1u,
    RTCovariantSegmentFailureEndpointRHS = 2u,
    RTCovariantSegmentFailureDenseState = 3u,
    RTCovariantSegmentFailureDenseGeometry = 4u,
    RTCovariantSegmentFailureTexture = 5u,
    RTCovariantSegmentFailurePrimitive = 6u,
    // A source-independent preflight found that a dense interpolation node
    // left the canonical null surface even though the accepted endpoints did
    // not.  The strict production tracer may refine and retry this segment;
    // it must never relax the null tolerance or project the momentum.
    RTCovariantSegmentFailureDenseCanonical = 7u,
    // Local-state failures use 100 + RTCovariantProbeStatus.
    RTCovariantSegmentFailurePitch = 8u,
    RTCovariantSegmentFailurePath = 9u,
    RTCovariantSegmentFailureCoefficient = 10u,
    RTCovariantSegmentFailureCoefficientUnits = 11u,
    RTCovariantSegmentFailureScalarStep = 12u,
    RTCovariantSegmentFailureForeground = 13u,
    RTCovariantSegmentFailureOpticalDepth = 14u,
    RTCovariantSegmentFailureObserverTransfer = 15u,
    RTCovariantSegmentFailureAccumDiagnostic = 16u,
    RTCovariantSegmentFailureIntensityIncrement = 17u,
    // The shared L0 Kerr integrator exhausted hMin with an accepted-endpoint
    // null residual outside its externally benchmarked binary32 safety
    // envelope.  This is deliberately distinct from the tighter RT sample
    // contract above.
    RTCovariantSegmentFailureEndpointCanonical = 18u,
};

enum RTCovariantDenseMethodV1 : uint {
    RTCovariantDenseMethodHermite = 0u,
    RTCovariantDenseMethodFractionalDP5 = 1u,
    RTCovariantDenseMethodCarterSeparated = 2u,
};

// A runtime marker written by the shared selector itself.  Validation reads
// this value back from Metal; the host report must not infer helper execution
// from source text or hard-code it to true.
constant uint RTCovariantDenseSelectorExecutionMarkerV1 = 0x44534C31u; // DSL1

struct RTCovariantDenseCandidateDiagnosticsV1 {
    float directEmbeddedError;
    float directRawNull;
    float separatedCorrection;
    float qInvariantRelativeDrift;
    float radialPotentialRelativeDrift;
    float invariantRelativeAllowance;
    float correctionRelativeAllowance;
    float turningSignRelativeFloor;
};

static inline RTCovariantDenseCandidateDiagnosticsV1
rt_covariant_dense_candidate_diagnostics_init_v1() {
    RTCovariantDenseCandidateDiagnosticsV1 value;
    value.directEmbeddedError = 0.0;
    value.directRawNull = 0.0;
    value.separatedCorrection = 0.0;
    value.qInvariantRelativeDrift = 0.0;
    value.radialPotentialRelativeDrift = 0.0;
    value.invariantRelativeAllowance = 0.0;
    value.correctionRelativeAllowance = 0.0;
    value.turningSignRelativeFloor = 0.0;
    return value;
}

struct RTCovariantKSMetricV1 {
    float gtt;
    float gtr;
    float gtphi;
    float grr;
    float grphi;
    float gthetatheta;
    float gphiphi;
    float sigma;
    float delta;
    float f;
};

struct RTCovariantLocalStateV1 {
    uint status;
    float4 qCovKS;
    float4 uConKS;
    float qFluid;
    float g;
    float nuEmit;
    float uNormResidual;
    float scaledQNull;
    float scaledQNullBL;
    float scaledQNullKS;
    float beta2;
    float lapse;
    float frameResidual;
    float normalResidual;
    float normalSpatialResidual;
    float3 betaSpherical;
    float gammaFluid;
    float4 normal;
    float4 eR;
    float4 eTheta;
    float4 ePhi;
    RTCovariantKSMetricV1 metric;
};

struct RTCovariantScalarStepV1 {
    float dAffineMeters;
    float dLComMeters;
    float dTau;
    float transmission;
    float emittedObserver;
};

static inline RTCovariantKSMetricV1 rt_covariant_ks_metric_v1(float r,
                                                               float theta,
                                                               float a) {
    float s = sin(theta);
    float c = cos(theta);
    float s2 = s * s;
    float sigma = fma(a * a, c * c, r * r);
    float f = 2.0 * r / sigma;
    RTCovariantKSMetricV1 g;
    g.gtt = -1.0 + f;
    g.gtr = f;
    g.gtphi = -a * f * s2;
    g.grr = 1.0 + f;
    g.grphi = -a * s2 * (1.0 + f);
    g.gthetatheta = sigma;
    g.gphiphi = s2 * (sigma + a * a * s2 * (1.0 + f));
    g.sigma = sigma;
    // Match the compensated BL inverse-metric primitive so the null check and
    // BL->KS covector transform agree on Delta in binary32.
    g.delta = kerr_compensated_product_sum(r, r - 2.0, a, a);
    g.f = f;
    return g;
}

static inline float rt_covariant_ks_dot_v1(RTCovariantKSMetricV1 g,
                                            float4 x,
                                            float4 y) {
    return g.gtt * x.x * y.x
         + g.gtr * (x.x * y.y + x.y * y.x)
         + g.gtphi * (x.x * y.w + x.w * y.x)
         + g.grr * x.y * y.y
         + g.grphi * (x.y * y.w + x.w * y.y)
         + g.gthetatheta * x.z * y.z
         + g.gphiphi * x.w * y.w;
}

// Evaluate both coordinate representations before applying either admission
// threshold.  This helper is diagnostic-preserving: callers still reject when
// either scaled contraction exceeds the unchanged nullTolerance, but a BL
// failure no longer leaves the KS field at its zero initializer and thereby
// masquerades as a successful KS contraction in the failure ledger.
static inline bool rt_covariant_null_residuals_v1(
    float r,
    float theta,
    float a,
    float4 qBL,
    RTCovariantKSMetricV1 ks,
    thread float4& qKS,
    thread float& scaledQNullBL,
    thread float& scaledQNullKS)
{
    qKS = float4(0.0);
    scaledQNullBL = INFINITY;
    scaledQNullKS = INFINITY;

    KerrInvMetric invBL = kerr_inv_metric(r, theta, a);
    float qTermT = invBL.gtt * qBL.x * qBL.x;
    float qTermTPhi = 2.0 * invBL.gtphi * qBL.x * qBL.w;
    float qTermR = invBL.grr * qBL.y * qBL.y;
    float qTermTheta = invBL.gthetatheta * qBL.z * qBL.z;
    float qTermPhi = invBL.gphiphi * qBL.w * qBL.w;
    float qNull = qTermT + qTermTPhi + qTermR + qTermTheta + qTermPhi;
    // Normalize a cancellation residual by the actual metric-contraction
    // terms, not by coordinate covector components whose relative units and
    // magnitudes change strongly between BL r/theta/phi directions.
    float qScale = max(abs(qTermT) + abs(qTermTPhi) + abs(qTermR) +
                       abs(qTermTheta) + abs(qTermPhi), 1.0);
    scaledQNullBL = abs(qNull) / qScale;

    qKS = float4(
        qBL.x,
        qBL.y - (2.0 * r / ks.delta) * qBL.x
                  - (a / ks.delta) * qBL.w,
        qBL.z,
        qBL.w
    );
    float sinTheta = sin(theta);
    float qKSTermT = -(1.0 + ks.f) * qKS.x * qKS.x;
    float qKSTermTR = 2.0 * ks.f * qKS.x * qKS.y;
    float qKSTermR = (ks.delta / ks.sigma) * qKS.y * qKS.y;
    float qKSTermRPhi = 2.0 * (a / ks.sigma) * qKS.y * qKS.w;
    float qKSTermTheta = (1.0 / ks.sigma) * qKS.z * qKS.z;
    float qKSTermPhi =
        (1.0 / (ks.sigma * sinTheta * sinTheta)) * qKS.w * qKS.w;
    float qNullKS = qKSTermT + qKSTermTR + qKSTermR + qKSTermRPhi +
                    qKSTermTheta + qKSTermPhi;
    float qKSScale = max(abs(qKSTermT) + abs(qKSTermTR) + abs(qKSTermR) +
                         abs(qKSTermRPhi) + abs(qKSTermTheta) +
                         abs(qKSTermPhi), 1.0);
    scaledQNullKS = abs(qNullKS) / qKSScale;
    return all(isfinite(qKS)) && isfinite(scaledQNullBL) &&
           isfinite(scaledQNullKS);
}

static inline float rt_covariant_one_minus_exp_v1(float tau) {
    if (tau < 1.0e-3) {
        float t2 = tau * tau;
        return tau * (1.0 - 0.5 * tau + t2 / 6.0
                     - t2 * tau / 24.0 + t2 * t2 / 120.0);
    }
    return 1.0 - precise::exp(-tau);
}

static inline bool rt_covariant_local_state_v1(
    float r,
    float theta,
    float a,
    float4 qBL,
    float3 betaCyl,
    float qObs,
    float nuObs,
    float nullTolerance,
    thread RTCovariantLocalStateV1& out)
{
    out.status = RTCovariantProbeStatusInvalidGeometry;
    out.qCovKS = float4(0.0);
    out.uConKS = float4(0.0);
    out.qFluid = 0.0;
    out.g = 0.0;
    out.nuEmit = 0.0;
    out.uNormResidual = 0.0;
    out.scaledQNull = 0.0;
    out.scaledQNullBL = 0.0;
    out.scaledQNullKS = 0.0;
    out.beta2 = 0.0;
    out.lapse = 0.0;
    out.frameResidual = 0.0;
    out.normalResidual = 0.0;
    out.normalSpatialResidual = 0.0;
    out.betaSpherical = float3(0.0);
    out.gammaFluid = 0.0;
    out.normal = float4(0.0);
    out.eR = float4(0.0);
    out.eTheta = float4(0.0);
    out.ePhi = float4(0.0);

    float horizon = 1.0 + sqrt(max(0.0, 1.0 - a * a));
    if (!isfinite(r) || !isfinite(theta) || !isfinite(a) ||
        !all(isfinite(qBL)) || !all(isfinite(betaCyl)) ||
        !(r > horizon) || !(theta > 1.0e-5 && theta < M_PI - 1.0e-5) ||
        !(abs(a) < 1.0) || !(qObs > 0.0) || !isfinite(qObs)) {
        return false;
    }

    RTCovariantKSMetricV1 ks = rt_covariant_ks_metric_v1(r, theta, a);
    out.metric = ks;
    if (!(ks.sigma > 0.0) || !(ks.delta > 0.0) || !isfinite(ks.f)) {
        return false;
    }

    KerrInvMetric invBL = kerr_inv_metric(r, theta, a);
    float qTermT = invBL.gtt * qBL.x * qBL.x;
    float qTermTPhi = 2.0 * invBL.gtphi * qBL.x * qBL.w;
    float qTermR = invBL.grr * qBL.y * qBL.y;
    float qTermTheta = invBL.gthetatheta * qBL.z * qBL.z;
    float qTermPhi = invBL.gphiphi * qBL.w * qBL.w;
    float qNull = qTermT + qTermTPhi + qTermR + qTermTheta + qTermPhi;
    // Normalize a cancellation residual by the actual metric-contraction
    // terms, not by coordinate covector components whose relative units and
    // magnitudes change strongly between BL r/theta/phi directions.
    float qScale = max(abs(qTermT) + abs(qTermTPhi) + abs(qTermR) +
                       abs(qTermTheta) + abs(qTermPhi), 1.0);
    float scaledQNull = abs(qNull) / qScale;
    out.scaledQNull = scaledQNull;
    out.scaledQNullBL = scaledQNull;
    if (!(nullTolerance > 0.0 && nullTolerance <= 1.0e-3) ||
        !isfinite(scaledQNull) || scaledQNull > nullTolerance) {
        out.status = RTCovariantProbeStatusInvalidCanonicalRay;
        return false;
    }

    float4 qKS = float4(
        qBL.x,
        qBL.y - (2.0 * r / ks.delta) * qBL.x
                  - (a / ks.delta) * qBL.w,
        qBL.z,
        qBL.w
    );
    out.qCovKS = qKS;
    float sinTheta = sin(theta);
    float qKSTermT = -(1.0 + ks.f) * qKS.x * qKS.x;
    float qKSTermTR = 2.0 * ks.f * qKS.x * qKS.y;
    float qKSTermR = (ks.delta / ks.sigma) * qKS.y * qKS.y;
    float qKSTermRPhi = 2.0 * (a / ks.sigma) * qKS.y * qKS.w;
    float qKSTermTheta = (1.0 / ks.sigma) * qKS.z * qKS.z;
    float qKSTermPhi =
        (1.0 / (ks.sigma * sinTheta * sinTheta)) * qKS.w * qKS.w;
    float qNullKS = qKSTermT + qKSTermTR + qKSTermR + qKSTermRPhi +
                    qKSTermTheta + qKSTermPhi;
    float qKSScale = max(abs(qKSTermT) + abs(qKSTermTR) + abs(qKSTermR) +
                         abs(qKSTermRPhi) + abs(qKSTermTheta) +
                         abs(qKSTermPhi), 1.0);
    float scaledQNullKS = abs(qNullKS) / qKSScale;
    out.scaledQNullKS = scaledQNullKS;
    out.scaledQNull = max(scaledQNull, scaledQNullKS);
    if (!isfinite(scaledQNullKS) || out.scaledQNull > nullTolerance) {
        out.status = RTCovariantProbeStatusInvalidCanonicalRay;
        return false;
    }

    float c = cos(theta);
    float3 beta = float3(
        sinTheta * betaCyl.x + c * betaCyl.z,
        c * betaCyl.x - sinTheta * betaCyl.z,
        betaCyl.y
    );
    float beta2 = dot(beta, beta);
#if defined(BH_RT_COVARIANT_MUTATE_CLAMP_BETA) && (BH_RT_COVARIANT_MUTATE_CLAMP_BETA)
    if (isfinite(beta2) && beta2 >= 1.0) {
        beta *= sqrt(0.998001 / max(beta2, 1.0e-30));
        beta2 = dot(beta, beta);
    }
#endif
    out.beta2 = beta2;
    out.betaSpherical = beta;
    if (!isfinite(beta2) || beta2 < 0.0 || beta2 >= 1.0) {
        out.status = RTCovariantProbeStatusInvalidVelocity;
        return false;
    }

    float lapse = rsqrt(1.0 + ks.f);
    out.lapse = lapse;
    float4 normal = float4(1.0 / lapse, -lapse * ks.f, 0.0, 0.0);
    float phiNorm2 = ks.gphiphi - ks.grphi * ks.grphi / ks.grr;
    if (!(ks.grr > 0.0) || !(ks.gthetatheta > 0.0) ||
        !(phiNorm2 > 0.0)) {
        out.status = RTCovariantProbeStatusInvalidFluidFrame;
        return false;
    }
    float4 eR = float4(0.0, rsqrt(ks.grr), 0.0, 0.0);
    float4 eTheta = float4(0.0, 0.0, rsqrt(ks.gthetatheta), 0.0);
    float phiNorm = sqrt(phiNorm2);
    float4 ePhi = float4(
        0.0, -(ks.grphi / ks.grr) / phiNorm, 0.0, 1.0 / phiNorm
    );
    float gammaFluid = rsqrt(1.0 - beta2);
    out.gammaFluid = gammaFluid;
    out.normal = normal;
    out.eR = eR;
    out.eTheta = eTheta;
    out.ePhi = ePhi;
    float4 uKS = gammaFluid * (
        normal + beta.x * eR + beta.y * eTheta + beta.z * ePhi
    );
    out.uConKS = uKS;
    out.uNormResidual = abs(rt_covariant_ks_dot_v1(ks, uKS, uKS) + 1.0);
    out.normalResidual = abs(rt_covariant_ks_dot_v1(ks, normal, normal) + 1.0);
    out.normalSpatialResidual = max(
        abs(rt_covariant_ks_dot_v1(ks, normal, eR)),
        max(abs(rt_covariant_ks_dot_v1(ks, normal, eTheta)),
            abs(rt_covariant_ks_dot_v1(ks, normal, ePhi)))
    );
    float4 axes[3] = {eR, eTheta, ePhi};
    for (uint i = 0u; i < 3u; ++i) {
        for (uint j = 0u; j < 3u; ++j) {
            float expected = i == j ? 1.0 : 0.0;
            out.frameResidual = max(out.frameResidual, abs(
                rt_covariant_ks_dot_v1(ks, axes[i], axes[j]) - expected
            ));
        }
    }
    if (!all(isfinite(uKS)) || !(uKS.x > 0.0) ||
        out.uNormResidual > 2.0e-5 || out.normalResidual > 2.0e-5 ||
        out.frameResidual > 2.0e-5 || out.normalSpatialResidual > 2.0e-5) {
        out.status = RTCovariantProbeStatusInvalidFluidFrame;
        return false;
    }

    out.qFluid = dot(qKS, uKS);
    out.g = qObs / out.qFluid;
#if defined(BH_RT_COVARIANT_MUTATE_G_ONE) && (BH_RT_COVARIANT_MUTATE_G_ONE)
    out.g = 1.0;
#endif
    out.nuEmit = nuObs * out.qFluid / qObs;
    if (!(out.qFluid > 0.0) || !(out.g > 0.0) || !(nuObs > 0.0) ||
        !(out.nuEmit > 0.0) || !isfinite(out.qFluid) ||
        !isfinite(out.g) || !isfinite(out.nuEmit)) {
        out.status = RTCovariantProbeStatusInvalidFrequency;
        return false;
    }
    out.status = RTCovariantProbeStatusValid;
    return true;
}

// The HDF5 exact-vector contract stores b in the fluid-comoving,
// rotation-free boost of the normal-observer orthonormal cylindrical triad.
// Boost the photon covector into that same rest basis before evaluating the
// synchrotron pitch angle.  The past/future sign of q=-k cancels under |cos|.
static inline bool rt_covariant_comoving_pitch_v1(
    thread const RTCovariantLocalStateV1& local,
    float theta,
    float3 bCyl,
    thread float& sinPitch,
    thread float& bCodeMagnitude)
{
    sinPitch = 0.0;
    bCodeMagnitude = 0.0;
    if (local.status != RTCovariantProbeStatusValid ||
        !all(isfinite(bCyl)) || !isfinite(theta)) return false;
    float s = sin(theta);
    float c = cos(theta);
    float3 bSpherical = float3(
        s * bCyl.x + c * bCyl.z,
        c * bCyl.x - s * bCyl.z,
        bCyl.y
    );
    bCodeMagnitude = length(bSpherical);
    if (!isfinite(bCodeMagnitude) || bCodeMagnitude < 0.0) return false;
    if (bCodeMagnitude == 0.0) {
        sinPitch = 0.0;
        return true;
    }

    float qNormal = dot(local.qCovKS, local.normal);
    float3 qSpatialNormal = float3(
        dot(local.qCovKS, local.eR),
        dot(local.qCovKS, local.eTheta),
        dot(local.qCovKS, local.ePhi)
    );
    float betaDotQ = dot(local.betaSpherical, qSpatialNormal);
    // gamma^2/(gamma+1) == (gamma-1)/beta^2, but the former remains stable
    // when beta is small and matches the HDF5 preprocessing boost exactly.
    float boostLongitudinal =
        (local.gammaFluid * local.gammaFluid /
         (local.gammaFluid + 1.0)) * betaDotQ;
    float3 qSpatialFluid = qSpatialNormal
        + (boostLongitudinal + local.gammaFluid * qNormal)
            * local.betaSpherical;
    float qSpatialMagnitude = length(qSpatialFluid);
    float nullFrameResidual = abs(qSpatialMagnitude - local.qFluid) /
        max(local.qFluid, 1.0e-30);
    if (!all(isfinite(qSpatialFluid)) || !(qSpatialMagnitude > 0.0) ||
        !isfinite(nullFrameResidual) || nullFrameResidual > 2.0e-3) {
        return false;
    }
    float cosPitch = abs(dot(qSpatialFluid, bSpherical)) /
        max(qSpatialMagnitude * bCodeMagnitude, 1.0e-30);
    if (!isfinite(cosPitch) || cosPitch > 1.0 + 2.0e-4) return false;
    cosPitch = min(cosPitch, 1.0);
    sinPitch = sqrt(max(1.0 - cosPitch * cosPitch, 0.0));
    return isfinite(sinPitch);
}

constant uint GRMHDNativeSampleValid = 0u;
constant uint GRMHDNativeSampleOutsideSupport = 1u;
constant uint GRMHDNativeSampleInvalid = 2u;

struct GRMHDNativeClosedSampleV1 {
    uint status;
    float rhoCode;
    float thetae;
    // Exact binary32 outputs of the one common explicit trilinear primitive
    // interpolation consumed by every closure below.  Compile them only into
    // the diagnostic probe so production register pressure and ABI are inert.
#if defined(BH_ENABLE_GRMHD_NATIVE_RUNTIME_PROBE) && (BH_ENABLE_GRMHD_NATIVE_RUNTIME_PROBE)
    float4 primitive0;
    float4 primitive1;
#endif
    // Authoritative HARM four-vectors after interpolation in primitive
    // space and closure in the native FMKS chart, transformed to spherical
    // Kerr-Schild.  The renderer must contract the photon with these vectors
    // directly; betaCyl/bCyl below are diagnostics, not a second closure.
    float4 uKS;
    float4 bKS;
    float3 betaCyl;
    float3 bCyl;
    float bSquared;
    float uNormResidual;
    float uDotBResidual;
    float bFrameResidual;
    float2 nativeX12;
};

static inline float rt_native_fmks_theta_v1(
    float x1,
    float x2,
    constant GRMHDNativeGridV1& N,
    thread float& theta1,
    thread float& theta2)
{
    float hslope = N.fmks.x;
    float smooth = N.fmks.y;
    float alpha = N.fmks.z;
    float xt = N.fmks.w;
    float y = fma(2.0, x2, -1.0);
    float thG = M_PI * x2 + 0.5 * (1.0 - hslope) * sin(2.0 * M_PI * x2);
    float dThG = M_PI + (1.0 - hslope) * M_PI * cos(2.0 * M_PI * x2);
    // Host admission requires even integer alpha. abs() therefore preserves
    // the exact real-valued polynomial and avoids implementation-defined
    // negative-base generic pow behavior.
    float yPower = precise::pow(abs(y / xt), alpha);
    float thJ = N.constants.w * y * (1.0 + yPower / (alpha + 1.0))
              + 0.5 * M_PI;
    float dThJ = 2.0 * N.constants.w * (1.0 + yPower);
    float blend = precise::exp(smooth * (N.gridStart.x - x1));
    theta1 = -smooth * blend * (thJ - thG);
    theta2 = dThG + blend * (dThJ - dThG);
    return thG + blend * (thJ - thG);
}

static inline uint rt_native_fmks_inverse_x2_v1(
    float x1,
    float theta,
    constant GRMHDNativeGridV1& N,
    thread float& x2,
    thread float& theta1,
    thread float& theta2)
{
    float lo = N.support.z;
    float hi = N.support.w;
    float lo1 = 0.0, lo2 = 0.0, hi1 = 0.0, hi2 = 0.0;
    float thetaLo = rt_native_fmks_theta_v1(x1, lo, N, lo1, lo2);
    float thetaHi = rt_native_fmks_theta_v1(x1, hi, N, hi1, hi2);
    if (!isfinite(thetaLo) || !isfinite(thetaHi) ||
        !(lo2 > 0.0) || !(hi2 > 0.0)) return GRMHDNativeSampleInvalid;
    if (theta < thetaLo || theta > thetaHi) {
        return GRMHDNativeSampleOutsideSupport;
    }
#if defined(BH_GRMHD_NATIVE_MUTATE_THETA_OVER_PI) && (BH_GRMHD_NATIVE_MUTATE_THETA_OVER_PI)
    x2 = theta / M_PI;
#else
    // Deterministic fixed-iteration monotonic inverse.  No polar clamp or
    // extrapolation is allowed; the endpoint checks above own that policy.
    for (uint iteration = 0u; iteration < 28u; ++iteration) {
        float mid = 0.5 * (lo + hi);
        float d1 = 0.0, d2 = 0.0;
        float value = rt_native_fmks_theta_v1(x1, mid, N, d1, d2);
        if (!isfinite(value) || !(d2 > 0.0)) return GRMHDNativeSampleInvalid;
        if (value < theta) lo = mid; else hi = mid;
    }
    x2 = 0.5 * (lo + hi);
#endif
    float thetaRecovered = rt_native_fmks_theta_v1(
        x1, x2, N, theta1, theta2
    );
    if (!isfinite(thetaRecovered) || !isfinite(theta1) ||
        !isfinite(theta2) || !(theta2 > 0.0) ||
        x2 < N.support.z || x2 > N.support.w) {
        return GRMHDNativeSampleInvalid;
    }
    return GRMHDNativeSampleValid;
}

static inline float rt_native_bl_to_ks_phi_shift_v1(float r, float a) {
    float s2 = 1.0 - a * a;
    if (!(r > 1.0) || !(s2 > 0.0)) return NAN;
    float root = sqrt(s2);
    float denominator = r - 1.0;
    if (root < 1.0e-4) return -a / denominator;
    float x = root / denominator;
    if (!(abs(x) < 1.0)) return NAN;
    float atanhX = 0.5 * precise::log((1.0 + x) / (1.0 - x));
    return -(a / root) * atanhX;
}

static inline float4 rt_covariant_ks_lower_v1(
    RTCovariantKSMetricV1 g,
    float4 vector)
{
    return float4(
        g.gtt * vector.x + g.gtr * vector.y + g.gtphi * vector.w,
        g.gtr * vector.x + g.grr * vector.y + g.grphi * vector.w,
        g.gthetatheta * vector.z,
        g.gtphi * vector.x + g.grphi * vector.y + g.gphiphi * vector.w
    );
}

// Scientific format-2 sampling must not inherit the implementation-defined
// fractional precision of a texture unit's linear filter.  Fetch the eight
// source texels with nearest filtering and apply one explicit binary32 set of
// trilinear weights to both primitive float4 products.  This also makes the
// primitive-first ordering auditable: no derived field is interpolated and
// vol0/vol1 cannot drift onto different coordinates or weights.
static inline void rt_native_primitive_trilinear_v1(
    float3 uvw,
    uint3 dimensions,
    texture3d<float, access::sample> diskVol0Tex,
    texture3d<float, access::sample> diskVol1Tex,
    thread float4& p0,
    thread float4& p1)
{
    float3 dims = float3(dimensions);
    float3 texel = uvw * dims - 0.5;
    float3 base = floor(texel);
    float3 fraction = texel - base;
    constexpr sampler nativeNearest(coord::normalized,
                                    s_address::repeat,
                                    t_address::clamp_to_edge,
                                    r_address::clamp_to_edge,
                                    filter::nearest);
    p0 = float4(0.0);
    p1 = float4(0.0);
    for (uint dz = 0u; dz < 2u; ++dz) {
        float wz = dz == 0u ? 1.0 - fraction.z : fraction.z;
        for (uint dy = 0u; dy < 2u; ++dy) {
            float wy = dy == 0u ? 1.0 - fraction.y : fraction.y;
            for (uint dx = 0u; dx < 2u; ++dx) {
                float wx = dx == 0u ? 1.0 - fraction.x : fraction.x;
                float weight = wx * wy * wz;
                float3 coordinate = (
                    base + float3(float(dx), float(dy), float(dz)) + 0.5
                ) / dims;
                p0 += weight * diskVol0Tex.sample(nativeNearest, coordinate);
                p1 += weight * diskVol1Tex.sample(nativeNearest, coordinate);
            }
        }
    }
}

static inline uint rt_covariant_native_harm_sample_v1(
    float r,
    float theta,
    float phiBL,
    constant GRMHDNativeGridV1& N,
    texture3d<float, access::sample> diskVol0Tex,
    texture3d<float, access::sample> diskVol1Tex,
    thread GRMHDNativeClosedSampleV1& out)
{
    out.status = GRMHDNativeSampleInvalid;
    out.rhoCode = 0.0;
    out.thetae = 0.0;
#if defined(BH_ENABLE_GRMHD_NATIVE_RUNTIME_PROBE) && (BH_ENABLE_GRMHD_NATIVE_RUNTIME_PROBE)
    out.primitive0 = float4(0.0);
    out.primitive1 = float4(0.0);
#endif
    out.uKS = float4(0.0);
    out.bKS = float4(0.0);
    out.betaCyl = float3(0.0);
    out.bCyl = float3(0.0);
    out.bSquared = 0.0;
    out.uNormResidual = 0.0;
    out.uDotBResidual = 0.0;
    out.bFrameResidual = 0.0;
    out.nativeX12 = float2(0.0);
    if (!all(isfinite(float3(r, theta, phiBL))) || !(r > 0.0) ||
        !(theta > 0.0 && theta < M_PI)) return GRMHDNativeSampleInvalid;

    float x1 = precise::log(r);
    if (!isfinite(x1)) return GRMHDNativeSampleInvalid;
    if (x1 < N.support.x || x1 > N.support.y) {
        out.status = GRMHDNativeSampleOutsideSupport;
        return out.status;
    }
    float x2 = 0.0, theta1 = 0.0, theta2 = 0.0;
    uint inverseStatus = rt_native_fmks_inverse_x2_v1(
        x1, theta, N, x2, theta1, theta2
    );
    if (inverseStatus != GRMHDNativeSampleValid) {
        out.status = inverseStatus;
        return inverseStatus;
    }
    out.nativeX12 = float2(x1, x2);

    float phiShift = rt_native_bl_to_ks_phi_shift_v1(r, N.gridStart.w);
#if defined(BH_GRMHD_NATIVE_MUTATE_REVERSE_PHI_SHIFT) && (BH_GRMHD_NATIVE_MUTATE_REVERSE_PHI_SHIFT)
    phiShift = -phiShift;
#endif
    if (!isfinite(phiShift)) return GRMHDNativeSampleInvalid;
    float x3 = phiBL + phiShift;
    float3 uvw = float3(
        (x3 - N.gridStart.z) / (float(N.layout.z) * N.gridStep.z),
        (x2 - N.gridStart.y) / (float(N.layout.y) * N.gridStep.y),
        (x1 - N.gridStart.x) / (float(N.layout.x) * N.gridStep.x)
    );
#if defined(BH_GRMHD_NATIVE_MUTATE_OMIT_X3_HALF_CELL) && (BH_GRMHD_NATIVE_MUTATE_OMIT_X3_HALF_CELL)
    uvw.x += 0.5 / float(N.layout.z);
#endif
#if defined(BH_GRMHD_NATIVE_MUTATE_AXIS_TRANSPOSE) && (BH_GRMHD_NATIVE_MUTATE_AXIS_TRANSPOSE)
    uvw = uvw.zyx;
#endif
    if (!all(isfinite(uvw))) return GRMHDNativeSampleInvalid;
    float4 p0 = float4(0.0), p1 = float4(0.0);
    rt_native_primitive_trilinear_v1(
        uvw, uint3(N.layout.z, N.layout.y, N.layout.x),
        diskVol0Tex, diskVol1Tex, p0, p1
    );
#if defined(BH_GRMHD_NATIVE_MUTATE_CHANNEL_SWAP) && (BH_GRMHD_NATIVE_MUTATE_CHANNEL_SWAP)
    float swapped = p0.w;
    p0.w = p1.x;
    p1.x = swapped;
#endif
    if (!all(isfinite(p0)) || !all(isfinite(p1))) {
        return GRMHDNativeSampleInvalid;
    }
#if defined(BH_ENABLE_GRMHD_NATIVE_RUNTIME_PROBE) && (BH_ENABLE_GRMHD_NATIVE_RUNTIME_PROBE)
    out.primitive0 = p0;
    out.primitive1 = p1;
#endif
    float rho = p0.x;
    float uu = p0.y;
    float3 utilde = float3(p0.z, p0.w, p1.x);
    float3 primitiveB = p1.yzw;
    if (!(rho > 0.0) || !(uu > 0.0) ||
        !all(isfinite(utilde)) || !all(isfinite(primitiveB))) {
        return GRMHDNativeSampleInvalid;
    }

    RTCovariantKSMetricV1 g = rt_covariant_ks_metric_v1(
        r, theta, N.gridStart.w
    );
    float g11 = r * r * g.grr + theta1 * theta1 * g.gthetatheta;
    float g12 = theta1 * theta2 * g.gthetatheta;
    float g13 = r * g.grphi;
    float g22 = theta2 * theta2 * g.gthetatheta;
    float g33 = g.gphiphi;
    float qsq = g11 * utilde.x * utilde.x
               + 2.0 * g12 * utilde.x * utilde.y
               + 2.0 * g13 * utilde.x * utilde.z
               + g22 * utilde.y * utilde.y
               + g33 * utilde.z * utilde.z;
    float lapse = rsqrt(1.0 + g.f);
    if (!isfinite(qsq) || qsq < 0.0 || !isfinite(lapse) || !(lapse > 0.0)) {
        return GRMHDNativeSampleInvalid;
    }
    float gamma = sqrt(1.0 + qsq);
    // Analytic native inverse g^{0i} from the exact FMKS<-spherical-KS
    // Jacobian.  No matrix inversion or Euclidean velocity proxy is used.
    float3 g0iNative = float3(
        g.f / r,
        -g.f * theta1 / (r * theta2),
        0.0
    );
    float4 uNative;
    uNative.x = gamma / lapse;
    uNative.yzw = utilde - gamma * lapse * g0iNative;
    float3 uNativeCovSpatial = float3(
        r * g.gtr * uNative.x + g11 * uNative.y +
            g12 * uNative.z + g13 * uNative.w,
        g12 * uNative.y + g22 * uNative.z,
        g.gtphi * uNative.x + g13 * uNative.y + g33 * uNative.w
    );
    float4 bNative;
    bNative.x = dot(primitiveB, uNativeCovSpatial);
    bNative.yzw = (primitiveB + bNative.x * uNative.yzw) / uNative.x;
    if (!all(isfinite(uNative)) || !(uNative.x > 0.0) ||
        !all(isfinite(bNative))) return GRMHDNativeSampleInvalid;

    float4 uKS = float4(
        uNative.x,
        r * uNative.y,
        theta1 * uNative.y + theta2 * uNative.z,
        uNative.w
    );
    float4 bKS = float4(
        bNative.x,
        r * bNative.y,
        theta1 * bNative.y + theta2 * bNative.z,
        bNative.w
    );
    float4 uCovKS = rt_covariant_ks_lower_v1(g, uKS);
    float4 bCovKS = rt_covariant_ks_lower_v1(g, bKS);
    float uNorm = dot(uCovKS, uKS);
    float uDotB = dot(uCovKS, bKS);
    float bSquared = dot(bCovKS, bKS);
    if (!isfinite(uNorm) || !isfinite(uDotB) || !isfinite(bSquared) ||
        bSquared < 0.0) return GRMHDNativeSampleInvalid;

    float phiNorm2 = g.gphiphi - g.grphi * g.grphi / g.grr;
    if (!(g.grr > 0.0) || !(g.gthetatheta > 0.0) || !(phiNorm2 > 0.0)) {
        return GRMHDNativeSampleInvalid;
    }
    float4 eR = float4(0.0, rsqrt(g.grr), 0.0, 0.0);
    float4 eTheta = float4(0.0, 0.0, rsqrt(g.gthetatheta), 0.0);
    float phiNorm = sqrt(phiNorm2);
    float4 ePhi = float4(
        0.0, -(g.grphi / g.grr) / phiNorm, 0.0, 1.0 / phiNorm
    );
    float3 uHat = float3(
        dot(uCovKS, eR), dot(uCovKS, eTheta), dot(uCovKS, ePhi)
    );
    float3 beta = uHat / gamma;
    float beta2 = dot(beta, beta);
    if (!all(isfinite(beta)) || !isfinite(beta2) || beta2 < 0.0 || beta2 >= 1.0) {
        return GRMHDNativeSampleInvalid;
    }
    float3 bEuler = float3(
        dot(bCovKS, eR), dot(bCovKS, eTheta), dot(bCovKS, ePhi)
    );
    float bTimeHat = lapse * bKS.x;
    float boostCoefficient = gamma * gamma / (gamma + 1.0) * dot(beta, bEuler)
                           - gamma * bTimeHat;
    float3 bComoving = bEuler + boostCoefficient * beta;
    float bFrameSquared = dot(bComoving, bComoving);
    float s = sin(theta);
    float c = cos(theta);
    out.betaCyl = float3(
        s * beta.x + c * beta.y,
        beta.z,
        c * beta.x - s * beta.y
    );
    out.bCyl = float3(
        s * bComoving.x + c * bComoving.y,
        bComoving.z,
        c * bComoving.x - s * bComoving.y
    );
    out.uNormResidual = abs(uNorm + 1.0);
    out.uDotBResidual = abs(uDotB);
    out.bFrameResidual = abs(bFrameSquared - bSquared) /
        max(max(abs(bFrameSquared), abs(bSquared)), 1.0);
    if (!all(isfinite(out.betaCyl)) || !all(isfinite(out.bCyl)) ||
        !isfinite(out.uNormResidual) || !isfinite(out.uDotBResidual) ||
        !isfinite(out.bFrameResidual) || out.uNormResidual > 3.0e-4 ||
        out.uDotBResidual > 3.0e-4 || out.bFrameResidual > 3.0e-4) {
        return GRMHDNativeSampleInvalid;
    }

    float pGas = (N.closure.x - 1.0) * uu;
    float pMagScaled = N.closure.w * 0.5 * bSquared;
    float pressureScale = max(pGas, pMagScaled);
    if (!(pGas >= 0.0) || !(pMagScaled >= 0.0) ||
        !(pressureScale > 0.0) || !isfinite(pressureScale)) {
        return GRMHDNativeSampleInvalid;
    }
    float p = pGas / pressureScale;
    float b = pMagScaled / pressureScale;
    float denominator = p * p + b * b;
    float weight = (p * p) / denominator;
    float ratio = mix(N.closure.y, N.closure.z, weight);
    float ge = N.constants.x - 1.0;
    float gi = N.constants.y - 1.0;
    float thetae = N.constants.z * ge * gi /
        (gi + ge * ratio) * (uu / rho);
    if (!(thetae > 0.0) || !isfinite(thetae)) {
        return GRMHDNativeSampleInvalid;
    }
    out.rhoCode = rho;
    out.thetae = thetae;
    out.uKS = uKS;
    out.bKS = bKS;
    out.bSquared = bSquared;
    out.status = GRMHDNativeSampleValid;
    return out.status;
}

// Bind a valid canonical photon to the exact post-interpolation HARM fluid
// four-vector.  rt_covariant_local_state_v1 still owns the BL->KS covector,
// metric, null, and tetrad checks, but its beta reconstruction is only a
// redundant consistency witness for format 2.  Redshift, emitted frequency,
// and comoving path length are all recomputed from q_mu u^mu here.
static inline bool rt_covariant_bind_native_four_velocity_v1(
    thread RTCovariantLocalStateV1& local,
    thread const GRMHDNativeClosedSampleV1& nativeSample,
    float qObs,
    float nuObs)
{
    if (local.status != RTCovariantProbeStatusValid ||
        nativeSample.status != GRMHDNativeSampleValid ||
        !all(isfinite(nativeSample.uKS)) || !(nativeSample.uKS.x > 0.0) ||
        !(qObs > 0.0) || !(nuObs > 0.0) ||
        !isfinite(qObs) || !isfinite(nuObs)) return false;

    float4 uDifference = abs(local.uConKS - nativeSample.uKS);
    float4 uScale = max(
        max(abs(local.uConKS), abs(nativeSample.uKS)),
        float4(1.0)
    );
    float uRoundTripResidual = max(
        max(uDifference.x / uScale.x, uDifference.y / uScale.y),
        max(uDifference.z / uScale.z, uDifference.w / uScale.w)
    );
    float uNormResidual = abs(
        rt_covariant_ks_dot_v1(
            local.metric, nativeSample.uKS, nativeSample.uKS
        ) + 1.0
    );
    if (!isfinite(uRoundTripResidual) || uRoundTripResidual > 5.0e-5 ||
        !isfinite(uNormResidual) || uNormResidual > 3.0e-4) return false;

    float qFluid = dot(local.qCovKS, nativeSample.uKS);
    float g = qObs / qFluid;
    float nuEmit = nuObs * qFluid / qObs;
    if (!(qFluid > 0.0) || !(g > 0.0) || !(nuEmit > 0.0) ||
        !isfinite(qFluid) || !isfinite(g) || !isfinite(nuEmit)) {
        return false;
    }
    local.uConKS = nativeSample.uKS;
    local.uNormResidual = uNormResidual;
    local.qFluid = qFluid;
    local.g = g;
    local.nuEmit = nuEmit;
    return true;
}

// Invariant comoving pitch angle for the native HARM representation.  Since
// b.u=0 and q is null, |q_mu b^mu|/(q_mu u^mu sqrt(b_mu b^mu)) is exactly the
// cosine in the fluid rest frame.  This avoids re-boosting bCyl and therefore
// keeps coefficients and sigma on the same authoritative magnetic field.
static inline bool rt_covariant_native_invariant_pitch_v1(
    thread const RTCovariantLocalStateV1& local,
    thread const GRMHDNativeClosedSampleV1& nativeSample,
    thread float& sinPitch,
    thread float& bCodeMagnitude)
{
    sinPitch = 0.0;
    bCodeMagnitude = 0.0;
    if (local.status != RTCovariantProbeStatusValid ||
        nativeSample.status != GRMHDNativeSampleValid ||
        !all(isfinite(nativeSample.bKS)) ||
        !(nativeSample.bSquared >= 0.0) ||
        !isfinite(nativeSample.bSquared) || !(local.qFluid > 0.0)) {
        return false;
    }
    bCodeMagnitude = sqrt(nativeSample.bSquared);
    if (!isfinite(bCodeMagnitude)) return false;
    if (bCodeMagnitude == 0.0) return true;

    float cosPitch = abs(dot(local.qCovKS, nativeSample.bKS)) /
        (local.qFluid * bCodeMagnitude);
    if (!isfinite(cosPitch) || cosPitch > 1.0 + 2.0e-4) return false;
    // Only the explicitly admitted binary32 roundoff interval is projected
    // back onto the mathematical domain.
    cosPitch = min(cosPitch, 1.0);
    sinPitch = sqrt(max(1.0 - cosPitch * cosPitch, 0.0));
    return isfinite(sinPitch);
}

static inline bool rt_covariant_scalar_step_v1(
    float jCom,
    float aCom,
    float g,
    float qFluid,
    float dAffineMeters,
    thread RTCovariantScalarStepV1& out)
{
    out.dAffineMeters = dAffineMeters;
    out.dLComMeters = 0.0;
    out.dTau = 0.0;
    out.transmission = 0.0;
    out.emittedObserver = 0.0;
    if (!isfinite(jCom) || !isfinite(aCom) || !isfinite(g) ||
        !isfinite(qFluid) || !isfinite(dAffineMeters) ||
        !(jCom >= 0.0) || !(aCom >= 0.0) || !(g > 0.0) ||
        !(qFluid > 0.0) || !(dAffineMeters > 0.0)) {
        return false;
    }
    float dLCom = qFluid * dAffineMeters;
#if defined(BH_RT_COVARIANT_MUTATE_EUCLIDEAN_PATH) && (BH_RT_COVARIANT_MUTATE_EUCLIDEAN_PATH)
    dLCom = dAffineMeters;
#endif
    if (!(dLCom > 0.0) || !isfinite(dLCom)) return false;
    float dTau = aCom * dLCom;
    if (!(dTau >= 0.0) || !isfinite(dTau) ||
        (aCom > 0.0 && !(dTau > 0.0))) return false;

    float oneMinusTransmission = rt_covariant_one_minus_exp_v1(dTau);
    float phi1 = dTau > 0.0 ? oneMinusTransmission / dTau : 1.0;
    float emittedDirect = jCom * dLCom * phi1;
    float emittedSource = aCom > 0.0
        ? (jCom / aCom) * oneMinusTransmission
        : emittedDirect;
    float emittedComoving =
        dTau >= 1.0e-3 && isfinite(emittedSource)
        ? emittedSource
        : emittedDirect;
    if (!isfinite(emittedComoving) && isfinite(emittedSource)) {
        emittedComoving = emittedSource;
    }
    float g3 = g * g * g;
    float emittedObserver = g3 * emittedComoving;
    float transmission = dTau < 80.0 ? precise::exp(-dTau) : 0.0;
    if (!isfinite(oneMinusTransmission) || !(oneMinusTransmission >= 0.0) ||
        !isfinite(emittedObserver) || !(emittedObserver >= 0.0) ||
        !isfinite(transmission) || !(transmission >= 0.0) ||
        (jCom > 0.0 && !(emittedObserver > 0.0))) {
        return false;
    }
    out.dLComMeters = dLCom;
    out.dTau = dTau;
    out.transmission = transmission;
    out.emittedObserver = emittedObserver;
    return true;
}

static inline bool rt_covariant_accumulate_foreground_v1(
    RTCovariantScalarStepV1 step,
    thread float& intensityObserver,
    thread float& foregroundTransmission)
{
    if (!isfinite(intensityObserver) || !(intensityObserver >= 0.0) ||
        !isfinite(foregroundTransmission) ||
        !(foregroundTransmission >= 0.0 && foregroundTransmission <= 1.0)) {
        return false;
    }
#if defined(BH_RT_COVARIANT_MUTATE_REVERSE_ORDER) && (BH_RT_COVARIANT_MUTATE_REVERSE_ORDER)
    intensityObserver = intensityObserver * step.transmission
                      + step.emittedObserver;
#else
    intensityObserver += foregroundTransmission * step.emittedObserver;
#endif
    foregroundTransmission *= step.transmission;
    return isfinite(intensityObserver) && intensityObserver >= 0.0 &&
           isfinite(foregroundTransmission) && foregroundTransmission >= 0.0 &&
           foregroundTransmission <= 1.0;
}

#define BH_INCLUDE_VOLUME_TRANSPORT_LEGACY 1
#include "VolumeTransport/legacy.metal"
#undef BH_INCLUDE_VOLUME_TRANSPORT_LEGACY

#define BH_INCLUDE_VOLUME_TRANSPORT_GRMHD 1
#include "VolumeTransport/grmhd.metal"
#undef BH_INCLUDE_VOLUME_TRANSPORT_GRMHD

static inline void disk_set_fast_light_procedural_source_at_event(
    thread CollisionInfo& info,
    float3 emissionEventPos,
    constant Params& P,
    texture2d<float, access::sample> diskAtlasTex);
static inline void volume_integrate_segment(float3 p0,
                                            float3 p1,
                                            float3 obsDir,
                                            float diskInner,
                                            constant Params& P,
                                            constant GRMHDPhysicalUnitsV1& U,
                                            texture3d<float, access::sample> diskVol0Tex,
                                            texture3d<float, access::sample> diskVol1Tex,
                                            thread VolumeAccum& A,
                                            float4 rayV0,
                                            float4 rayV1,
                                            KerrRayConstants rayConstants,
                                            float pr0,
                                            float pr1,
                                            float ctSeg0,
                                            float ctSeg1);
static inline bool volume_integrate_kerr_covariant_segment_v1(
    thread const KerrState& state0,
    thread const KerrState& state1,
    float a,
    KerrRayConstants rayConstants,
    float carterQ,
    float affineSegmentMeters,
    float3 obsDir,
    constant Params& P,
    constant GRMHDPhysicalUnitsV1& U,
    constant GRMHDNativeGridV1& N,
    texture3d<float, access::sample> diskVol0Tex,
    texture3d<float, access::sample> diskVol1Tex,
    thread VolumeAccum& A,
    thread uint& failureReason,
    thread float4& failureDetails);
static inline bool disk_volume_mode_enabled_fc(constant Params& P);
static inline void trace_store_observer_ray_diagnostic(thread CollisionInfo& info,
                                                       float3 dirWorld,
                                                       float observerEnergy,
                                                       float observerEnergyRatio,
                                                       float angularConstant,
                                                       float qPr,
                                                       float qPtheta,
                                                       float qT,
                                                       float schemaVersion,
                                                       constant Params& P,
                                                       ObserverStateV1 O);
static inline bool trace_commit_volume_hit(thread const VolumeAccum& volumeA,
                                           bool volumeMode,
                                           float diskInner,
                                           float3 volumeObsDir,
                                           float ctLen,
                                           float impactRs,
                                           constant Params& P,
                                           thread CollisionInfo& info);
static inline bool trace_kerr_surface_ray(constant Params& P,
                                          ObserverStateV1 O,
                                          float3 dir,
                                          texture2d<float, access::sample> diskAtlasTex,
                                          thread CollisionInfo& info);
static inline bool trace_kerr_volume_ray(constant Params& P,
                                         ObserverStateV1 O,
                                         constant GRMHDPhysicalUnitsV1& U,
                                         constant GRMHDNativeGridV1& N,
                                         float3 dir,
                                         texture3d<float, access::sample> diskVol0Tex,
                                         texture3d<float, access::sample> diskVol1Tex,
                                         thread CollisionInfo& info);

struct SurfaceHitSegment {
    bool entered;
    float tEnter;
    int segment;
};

struct SchwarzschildSurfaceHitState {
    bool valid;
    bool rootAttempted;
    bool rootUnresolved;
    float4 pHit;
    float4 vHit;
    float3 hitPos;
    float3 segStart;
    float3 segEnd;
    float dxy;
    float phiHit;
};

struct KerrSurfaceHitState {
    bool valid;
    bool rootAttempted;
    bool rootUnresolved;
    KerrState hitState;
    float3 hitPos;
    float3 segStart;
    float3 segEnd;
    float dxy;
    float r_M;
    float phiHit;
};

static inline float trace_kerr_scaled_null_residual(
    thread const KerrState& state,
    float a,
    KerrRayConstants rayConstants);
static inline float trace_kerr_geodesic_scaled_null_cap_v1();
static inline bool trace_kerr_state_finite(thread const KerrState& state);
static inline float trace_kerr_carter_q(
    thread const KerrState& state,
    float a,
    KerrRayConstants rayConstants);
static inline float trace_kerr_radial_potential(
    float r,
    float a,
    KerrRayConstants rayConstants,
    float carterQ);

static inline bool trace_surface_root_sign_change(float left, float right) {
    return isfinite(left) && isfinite(right) &&
           (left == 0.0 || right == 0.0 || signbit(left) != signbit(right));
}

static inline bool trace_surface_root_strict_sign_change(float left, float right) {
    return isfinite(left) && isfinite(right) && left != 0.0 && right != 0.0 &&
           signbit(left) != signbit(right);
}

// Endpoint ownership is provenance, not root acceptance.  Only an exactly
// representable zero owns the half-open segment endpoint.  A separate launch-
// geometry check is responsible for identifying a ray that is truly coplanar
// with the zero-thickness source; no numerical residual band may turn a
// shallow but non-coplanar launch into endpoint ownership.
static inline bool trace_surface_owns_endpoint(float value) {
    return isfinite(value) && value == 0.0;
}

// A ray launched exactly in the equatorial plane is not a point event for a
// zero-thickness equatorial source: if it reaches the emitting annulus it
// overlaps the surface over an interval.  Preserve that geometry provenance
// before observer-tetrad and ray-plane arithmetic introduce roundoff.  This is
// deliberately separate from root residuals and applies only to the exact
// binary32 geometry declared by the launch.  Until an interval/finite-thickness
// limb prescription exists, the conservative scientific result is invalid.
static inline bool trace_razor_thin_launch_is_exactly_coplanar(
    constant Params& P,
    ObserverStateV1 O,
    float3 untransformedDirection)
{
    return FC_PHYSICS_MODE == 0u &&
           !disk_volume_mode_enabled_fc(P) &&
           isfinite(P.camPos.z) && all(isfinite(untransformedDirection)) &&
           isfinite(O.eventBL.z) && isfinite(O.uBL.z) &&
           P.camPos.z == 0.0 && untransformedDirection.z == 0.0 &&
           O.eventBL.z == 0.5 * M_PI && O.uBL.z == 0.0;
}

static inline float trace_surface_hermite_value(float f0,
                                                float f1,
                                                float m0,
                                                float m1,
                                                float x) {
    float x2 = x * x;
    float x3 = x2 * x;
    return (2.0 * x3 - 3.0 * x2 + 1.0) * f0
         + (x3 - 2.0 * x2 + x) * m0
         + (-2.0 * x3 + 3.0 * x2) * f1
         + (x3 - x2) * m1;
}

// Range of the scalar cubic Hermite interpolant, used only to identify a
// possible tangent or double crossing before any expensive geodesic trial.
// The physical bracket is always made from evaluated raw DP states below.
static inline bool trace_surface_hermite_root_possible(float f0,
                                                       float f1,
                                                       float m0,
                                                       float m1,
                                                       thread bool& hasInteriorCritical) {
    hasInteriorCritical = false;
    float lo = min(f0, f1);
    float hi = max(f0, f1);
    float a = 2.0 * f0 + m0 - 2.0 * f1 + m1;
    float b = -3.0 * f0 - 2.0 * m0 + 3.0 * f1 - m1;
    float c = m0;
    float qa = 3.0 * a;
    float qb = 2.0 * b;
    float scale = max(max(abs(qa), abs(qb)), max(abs(c), 1.0));
    if (abs(qa) <= 1.0e-7 * scale) {
        if (abs(qb) > 1.0e-7 * scale) {
            float x = -c / qb;
            if (x > 0.0 && x < 1.0 && isfinite(x)) {
                hasInteriorCritical = true;
                float fx = trace_surface_hermite_value(f0, f1, m0, m1, x);
                lo = min(lo, fx);
                hi = max(hi, fx);
            }
        }
    } else {
        float discriminant = qb * qb - 4.0 * qa * c;
        if (isfinite(discriminant) && discriminant >= 0.0) {
            float rootDiscriminant = sqrt(discriminant);
            float invDenom = 0.5 / qa;
            float x0 = (-qb - rootDiscriminant) * invDenom;
            float x1 = (-qb + rootDiscriminant) * invDenom;
            if (x0 > 0.0 && x0 < 1.0 && isfinite(x0)) {
                hasInteriorCritical = true;
                float fx = trace_surface_hermite_value(f0, f1, m0, m1, x0);
                lo = min(lo, fx);
                hi = max(hi, fx);
            }
            if (x1 > 0.0 && x1 < 1.0 && isfinite(x1) &&
                abs(x1 - x0) > 1.0e-6) {
                hasInteriorCritical = true;
                float fx = trace_surface_hermite_value(f0, f1, m0, m1, x1);
                lo = min(lo, fx);
                hi = max(hi, fx);
            }
        }
    }
    return isfinite(lo) && isfinite(hi) && lo <= 0.0 && hi >= 0.0;
}

// Final event evaluation after the enclosure has already been contracted.
// For opposite-signed finite endpoints the secant root lies in the bracket;
// the midpoint fallback covers a nearly singular denominator and float
// roundoff without weakening the enclosure.
static inline float trace_surface_final_chord(float sLeft,
                                              float sRight,
                                              float fLeft,
                                              float fRight) {
    float midpoint = sLeft + 0.5 * (sRight - sLeft);
    float denominator = fRight - fLeft;
    if (!isfinite(denominator) || abs(denominator) <= 1.0e-30) return midpoint;
    float chordFraction = -fLeft / denominator;
    float chord = sLeft + chordFraction * (sRight - sLeft);
    return isfinite(chord) && chord > sLeft && chord < sRight
        ? chord : midpoint;
}

static inline float trace_schwarzschild_thin_root_value(
    thread const SchwarzschildState& state,
    float3 rayPlaneX,
    float3 rayPlaneY) {
    return cos(state.phi) * rayPlaneX.z + sin(state.phi) * rayPlaneY.z;
}

static inline float trace_schwarzschild_thin_root_derivative(
    thread const SchwarzschildState& state,
    float backwardQPhiOverE,
    float3 rayPlaneX,
    float3 rayPlaneY) {
    float angularBasis = -sin(state.phi) * rayPlaneX.z
                       + cos(state.phi) * rayPlaneY.z;
    return backwardQPhiOverE * angularBasis /
           max(state.r * state.r, 1.0e-12);
}

static inline float trace_kerr_thin_root_value(thread const KerrState& state) {
    return state.theta - 0.5 * M_PI;
}

static inline float trace_kerr_thin_root_derivative(thread const KerrState& state,
                                                    float a) {
    float cosine = cos(state.theta);
    float sigma = state.r * state.r + a * a * cosine * cosine;
    return state.ptheta / max(sigma, 1.0e-12);
}

static inline bool trace_radial_rates_have_one_strict_sign(float left,
                                                           float middle,
                                                           float right) {
    if (!(isfinite(left) && isfinite(middle) && isfinite(right))) return false;
    float scale = max(max(abs(left), abs(middle)), max(abs(right), 1.0));
    float floorValue = 1.0e-7 * scale;
    if (abs(left) <= floorValue || abs(middle) <= floorValue ||
        abs(right) <= floorValue) return false;
    return signbit(left) == signbit(middle) &&
           signbit(middle) == signbit(right);
}

// Annulus support can only be inferred from event-bracket radii when r is
// monotone over that bracket.  Evaluating the canonical Hamiltonian rates at
// both enclosure endpoints and the returned event rejects radial turning and
// near-spherical ambiguity instead of assuming three radius samples bound an
// unseen excursion.
static inline bool trace_schwarzschild_radial_enclosure_monotone(
    thread const SchwarzschildState& left,
    thread const SchwarzschildState& middle,
    thread const SchwarzschildState& right,
    float backwardQPhiOverE) {
    SchwarzschildDeriv dl, dm, dr;
    float nl = 0.0, nm = 0.0, nr = 0.0;
    if (!schwarzschild_rhs_hamiltonian(left, backwardQPhiOverE, dl, nl) ||
        !schwarzschild_rhs_hamiltonian(middle, backwardQPhiOverE, dm, nm) ||
        !schwarzschild_rhs_hamiltonian(right, backwardQPhiOverE, dr, nr)) {
        return false;
    }
    return trace_radial_rates_have_one_strict_sign(dl.r, dm.r, dr.r);
}

static inline bool trace_kerr_radial_enclosure_monotone(
    thread const KerrState& left,
    thread const KerrState& middle,
    thread const KerrState& right,
    float a,
    KerrRayConstants rayConstants) {
    KerrDeriv dl, dm, dr;
    float nl = 0.0, nm = 0.0, nr = 0.0;
    kerr_rhs_hamiltonian(left, a, rayConstants, dl, nl);
    kerr_rhs_hamiltonian(middle, a, rayConstants, dm, nm);
    kerr_rhs_hamiltonian(right, a, rayConstants, dr, nr);
    if (!(isfinite(nl) && isfinite(nm) && isfinite(nr))) return false;
    return trace_radial_rates_have_one_strict_sign(dl.r, dm.r, dr.r);
}

// Resolve an equatorial crossing as a definite non-emitting event only when
// the complete accepted parent segment is conservatively confined to one side
// of the source annulus.  This is deliberately separate from accepting a disk
// event state: a near-horizon Boyer-Lindquist trajectory can accumulate more
// null-conditioning error than the source-event certificate permits, but it
// need not solve theta=pi/2 to high precision when a conserved-potential
// enclosure proves that no point on the segment can reach emitting support.
//
// The three-state rate gate rejects sampled radial turns.  The Kerr radial
// potential then proves R(r)>0 across the entire endpoint interval, so q^r
// cannot change sign between the samples.  A support-clearance envelope keeps
// brackets that touch either annulus boundary on the normal fail-closed retry
// path instead of turning a boundary ambiguity into a miss.
static inline bool trace_kerr_thin_crossing_outside_emission_support(
    thread const KerrState& left,
    thread const KerrState& middle,
    thread const KerrState& right,
    float a,
    KerrRayConstants rayConstants,
    float massLen,
    float diskEmitMin,
    float diskEmitMax,
    float hUsed,
    float tolerance)
{
    if (!(massLen > 0.0) || !(hUsed > 0.0) ||
        !trace_kerr_state_finite(left) ||
        !trace_kerr_state_finite(middle) ||
        !trace_kerr_state_finite(right) ||
        !kerr_ray_constants_finite(rayConstants)) return false;

    // Retain the same accepted-step jump envelope as the production adaptive
    // controller.  The midpoint must also remain inside that parent envelope.
    float rScale = max(left.r, 1.0);
    float rMin = min(left.r, min(middle.r, right.r));
    float rMax = max(left.r, max(middle.r, right.r));
    float thetaMin = min(left.theta, min(middle.theta, right.theta));
    float thetaMax = max(left.theta, max(middle.theta, right.theta));
    float phiMin = min(left.phi, min(middle.phi, right.phi));
    float phiMax = max(left.phi, max(middle.phi, right.phi));
    if (rMax - rMin > 0.20 * rScale ||
        thetaMax - thetaMin > 0.12 ||
        phiMax - phiMin > 0.8) return false;

    float horizon = 1.0 + sqrt(max(0.0, 1.0 - a * a));
    if (!(rMin > horizon)) return false;
    float radialSpan = rMax - rMin;
    float emitMinM = diskEmitMin / massLen;
    float emitMaxM = diskEmitMax / massLen;
    if (!(emitMinM > horizon) || !(emitMaxM > emitMinM)) return false;
    float supportScale = max(max(abs(emitMinM), abs(emitMaxM)), 1.0);
    float supportClearance = max(8.0 * radialSpan,
        128.0 * 1.1920928955078125e-7 * supportScale);
    bool clearlyOutsideSupport =
        rMax + supportClearance < emitMinM ||
        rMin - supportClearance > emitMaxM;
    if (!clearlyOutsideSupport) return false;

    if (!trace_kerr_radial_enclosure_monotone(
            left, middle, right, a, rayConstants)) return false;

    // Carter Q is conserved analytically.  Use all three independently
    // reconstructed values, reject excessive drift, and inflate the largest
    // value before forming K so the lower bound on R is conservative outside
    // the horizon (Delta > 0).
    float qLeft = trace_kerr_carter_q(left, a, rayConstants);
    float qMiddle = trace_kerr_carter_q(middle, a, rayConstants);
    float qRight = trace_kerr_carter_q(right, a, rayConstants);
    if (!(isfinite(qLeft) && isfinite(qMiddle) && isfinite(qRight))) return false;
    float qMin = min(qLeft, min(qMiddle, qRight));
    float qMax = max(qLeft, max(qMiddle, qRight));
    float qScale = max(max(abs(qMin), abs(qMax)), 1.0);
    float qAllowance = max(32.0 * max(tolerance, 1.0e-6) * qScale,
                           128.0 * 1.1920928955078125e-7 * qScale);
    if (qMax - qMin > qAllowance) return false;
    float separationAngular = rayConstants.qPhi + a * rayConstants.qT;
    float separationK = qMax + qAllowance +
        separationAngular * separationAngular;
    if (!(isfinite(separationK) && separationK >= 0.0)) return false;

    float deltaMin = rMin * rMin - 2.0 * rMin + a * a;
    float deltaMax = rMax * rMax - 2.0 * rMax + a * a;
    if (!(deltaMin > 0.0) || !(deltaMax > 0.0)) return false;
    float radialAMin = (rMin * rMin + a * a) * rayConstants.qT +
                       a * rayConstants.qPhi;
    float radialAMax = (rMax * rMax + a * a) * rayConstants.qT +
                       a * rayConstants.qPhi;
    float potentialMin = radialAMin * radialAMin - deltaMin * separationK;
    float potentialMax = radialAMax * radialAMax - deltaMax * separationK;
    float maxAbsA = max(abs(radialAMin), abs(radialAMax));
    float maxAbsRMinusOne = max(abs(rMin - 1.0), abs(rMax - 1.0));
    float derivativeBound = 4.0 * rMax * abs(rayConstants.qT) * maxAbsA +
        2.0 * maxAbsRMinusOne * separationK;
    float potentialScale = max(max(
        radialAMin * radialAMin + abs(deltaMin * separationK),
        radialAMax * radialAMax + abs(deltaMax * separationK)), 1.0);
    float roundoffMargin = 128.0 * 1.1920928955078125e-7 * potentialScale;
    float potentialAnchor = max(potentialMin, potentialMax);
    if (!(isfinite(potentialAnchor) && isfinite(derivativeBound)) ||
        potentialAnchor <= derivativeBound * radialSpan + roundoffMargin) {
        return false;
    }

    return true;
}

// Crossing predicate for the geodesic-level bisection: inside the disk
// volume, or past the midplane for thin crossings whose endpoints both stay
// outside the volume box. The midplane branch requires the trial point to be
// radially within emission bounds, mirroring segment_enter_disk's validation
// of the chord z-crossing, so the bracket cannot latch onto an equatorial
// crossing far outside (or inside) the disk annulus.
static inline bool trace_refine_crossed(float3 wT,
                                        float zA,
                                        float diskEmitMin,
                                        constant Params& P)
{
    if (FC_PHYSICS_MODE == 0u) {
        if (!(wT.z * zA <= 0.0)) return false;
        float dxyT = length(wT.xy);
        return (dxyT > diskEmitMin && dxyT < P.re);
    }
    if (inside_disk_volume(wT, P)) return true;
    if (!(wT.z * zA < 0.0)) return false;
    float dxyT = length(float2(wT.x, wT.y));
    return (dxyT > diskEmitMin && dxyT < P.re);
}

static inline SurfaceHitSegment trace_find_surface_hit_segment(float3 world0,
                                                               float3 worldMid,
                                                               float3 worldPos,
                                                               constant Params& P)
{
    float tEnter = 0.0;
    if (segment_enter_disk(world0, worldMid, P, tEnter)) {
        return SurfaceHitSegment{true, tEnter, 0};
    }
    if (segment_enter_disk(worldMid, worldPos, P, tEnter)) {
        return SurfaceHitSegment{true, tEnter, 1};
    }
    if (segment_enter_disk(world0, worldPos, P, tEnter)) {
        return SurfaceHitSegment{true, tEnter, 2};
    }
    return SurfaceHitSegment{false, 0.0, -1};
}

// Thin Schwarzschild event solve. Every probe is integrated from statePrev;
// no midpoint is ever promoted to a new integration origin. Five midpoint
// contractions first leave at most 1/32 of the accepted parent step; the sixth
// and final DP45 evaluation uses the secant proposal inside that enclosure and
// becomes the only authoritative returned event (six evaluations maximum).
static __attribute__((noinline)) SchwarzschildSurfaceHitState trace_refine_schwarzschild_thin_root(
    float3 world0,
    float3 worldPos,
    float3 newX,
    float3 newY,
    thread const SchwarzschildState& statePrev,
    thread const SchwarzschildState& state,
    float hUsed,
    float backwardQPhiOverE,
    float affineScale,
    float diskEmitMin,
    constant Params& P) {
    SchwarzschildSurfaceHitState result;
    result.valid = false;
    result.rootAttempted = false;
    result.rootUnresolved = false;
    result.pHit = float4(0.0);
    result.vHit = float4(0.0);
    result.hitPos = float3(0.0);
    result.segStart = world0;
    result.segEnd = worldPos;
    result.dxy = 0.0;
    result.phiHit = 0.0;

    if (!(hUsed > 0.0) ||
        !schwarzschild_hamiltonian_state_finite(statePrev) ||
        !schwarzschild_hamiltonian_state_finite(state)) return result;
    float fLeft = trace_schwarzschild_thin_root_value(statePrev, newX, newY);
    float fRight = trace_schwarzschild_thin_root_value(state, newX, newY);
    float dLeft = trace_schwarzschild_thin_root_derivative(
        statePrev, backwardQPhiOverE, newX, newY
    );
    float dRight = trace_schwarzschild_thin_root_derivative(
        state, backwardQPhiOverE, newX, newY
    );
    if (!(isfinite(fLeft) && isfinite(fRight))) return result;
    bool leftEndpointSurface = trace_surface_owns_endpoint(fLeft);
    bool rightEndpointSurface = trace_surface_owns_endpoint(fRight);
    bool signedBracket = trace_surface_root_strict_sign_change(fLeft, fRight);
    if (!(isfinite(dLeft) && isfinite(dRight))) {
        if (signedBracket || leftEndpointSurface || rightEndpointSurface) {
            result.rootAttempted = true;
            result.rootUnresolved = true;
        }
        return result;
    }
    bool hermiteCritical = false;
    bool hermiteMayReachRoot = trace_surface_hermite_root_possible(
        fLeft, fRight, hUsed * dLeft, hUsed * dRight, hermiteCritical
    );
    if (!signedBracket && !leftEndpointSurface && !rightEndpointSurface &&
        !hermiteMayReachRoot) return result;
    result.rootAttempted = true;

    // Event ownership is half-open in affine parameter: (0, hUsed].  A root
    // at the left endpoint belongs to the preceding segment.  If that launch
    // point lies on the emitting annulus, however, the zero-thickness source
    // boundary is undefined and must remain fail-closed instead of becoming
    // an epsilon self-hit after repeated h/2 retries.
    if (leftEndpointSurface) {
        float leftRadius = statePrev.r * (0.5 * P.rs);
        bool leftOnEmittingAnnulus = isfinite(leftRadius) &&
            leftRadius > diskEmitMin && leftRadius < P.re;
        bool departsTowardRightSide =
            (fRight > 0.0 && dLeft > 0.0) ||
            (fRight < 0.0 && dLeft < 0.0);
        if (leftOnEmittingAnnulus || rightEndpointSurface || hermiteCritical ||
            !departsTowardRightSide) {
            result.rootUnresolved = true;
        }
        return result;
    }
    bool ownsRightEndpoint = rightEndpointSurface;
    bool initialBracket = signedBracket || ownsRightEndpoint;

    float derivativeScale = max(max(abs(dLeft), abs(dRight)),
                                max(abs(fLeft) + abs(fRight), 1.0e-8) / hUsed);
    bool endpointDerivativeAmbiguous =
        abs(dLeft) <= 1.0e-7 * derivativeScale ||
        abs(dRight) <= 1.0e-7 * derivativeScale ||
        signbit(dLeft) != signbit(dRight);
    if (initialBracket && (hermiteCritical || endpointDerivativeAmbiguous)) {
        result.rootUnresolved = true;
        return result;
    }

    float sLeft = 0.0;
    float sRight = hUsed;
    SchwarzschildState leftState = statePrev;
    SchwarzschildState rightState = state;
    SchwarzschildState rootState = statePrev;
    float rootResidual = 1.0e30;
    float rootError = 1.0e30;
    float rootNull = 1.0e30;
    float rootS = -1.0;
    bool rootEvaluated = false;
    bool haveBracket = initialBracket;
    float tolerance = max(P.kerrTol, 1.0e-6);
    float nullTolerance = max(8.0 * tolerance, 5.0e-5);

    #pragma clang loop unroll(disable)
    for (int rootIteration = 0; rootIteration < 6; ++rootIteration) {
        bool ownedEndpointProposal = ownsRightEndpoint && rootIteration == 0;
        float sCandidate = ownedEndpointProposal
            ? sRight
            : ((rootIteration == 5 && haveBracket)
                ? trace_surface_final_chord(sLeft, sRight, fLeft, fRight)
                : sLeft + 0.5 * (sRight - sLeft));
        bool candidateInOwnedInterval = isfinite(sCandidate) &&
            sCandidate > sLeft &&
            (ownedEndpointProposal ? sCandidate <= sRight : sCandidate < sRight);
        if (!candidateInOwnedInterval) {
            result.rootUnresolved = true;
            break;
        }
        SchwarzschildState candidate = statePrev;
        float candidateError = 0.0;
        float candidateNull = 0.0;
        bool candidateFinite = schwarzschild_dp45_trial(
            statePrev, sCandidate, backwardQPhiOverE,
            candidate, candidateError, candidateNull
        );
        if (!candidateFinite || !isfinite(candidateError) ||
            !isfinite(candidateNull) || candidateError > tolerance ||
            abs(candidateNull) > nullTolerance) {
            result.rootUnresolved = true;
            break;
        }
        float fCandidate = trace_schwarzschild_thin_root_value(
            candidate, newX, newY
        );
        float dCandidate = trace_schwarzschild_thin_root_derivative(
            candidate, backwardQPhiOverE, newX, newY
        );
        if (!(isfinite(fCandidate) && isfinite(dCandidate)) ||
            abs(dCandidate) <= 1.0e-7 * derivativeScale) {
            result.rootUnresolved = true;
            break;
        }
        if (ownedEndpointProposal) {
            rootState = candidate;
            rootResidual = abs(fCandidate);
            rootError = candidateError;
            rootNull = abs(candidateNull);
            rootS = sCandidate;
            rootEvaluated = true;
            if (rootResidual > 4.0e-6) {
                result.rootUnresolved = true;
                break;
            }
            sLeft = sCandidate;
            sRight = sCandidate;
            leftState = candidate;
            rightState = candidate;
            // This records event ownership, not a state projection: the raw
            // DP state above retains its measured residual for certification.
            fLeft = 0.0;
            fRight = 0.0;
            dLeft = dCandidate;
            dRight = dCandidate;
            break;
        }
        if (rootIteration == 5) {
            rootState = candidate;
            rootResidual = abs(fCandidate);
            rootError = candidateError;
            rootNull = abs(candidateNull);
            rootS = sCandidate;
            rootEvaluated = true;
        }
        if (!haveBracket) {
            bool leftCross = trace_surface_root_strict_sign_change(
                fLeft, fCandidate
            );
            bool rightCross = trace_surface_root_strict_sign_change(
                fCandidate, fRight
            );
            // Same-signed endpoints with both half-steps crossing indicate two
            // roots; an exact/tangent midpoint is likewise not orientable.
            result.rootUnresolved = leftCross || rightCross ||
                                    abs(fCandidate) <= 4.0e-6;
            break;
        }

        if (fCandidate == 0.0) {
            sLeft = sCandidate;
            sRight = sCandidate;
            leftState = candidate;
            rightState = candidate;
            fLeft = 0.0;
            fRight = 0.0;
            dLeft = dCandidate;
            dRight = dCandidate;
            rootState = candidate;
            rootResidual = 0.0;
            rootError = candidateError;
            rootNull = abs(candidateNull);
            rootS = sCandidate;
            rootEvaluated = true;
            break;
        }
        bool leftCross = trace_surface_root_sign_change(fLeft, fCandidate);
        bool rightCross = trace_surface_root_sign_change(fCandidate, fRight);
        if (leftCross == rightCross) {
            result.rootUnresolved = true;
            break;
        }
        if (leftCross) {
            sRight = sCandidate;
            rightState = candidate;
            fRight = fCandidate;
            dRight = dCandidate;
        } else {
            sLeft = sCandidate;
            leftState = candidate;
            fLeft = fCandidate;
            dLeft = dCandidate;
        }
        if (signbit(dLeft) != signbit(dRight)) {
            result.rootUnresolved = true;
            break;
        }
    }

    bool enclosureCertified = !result.rootUnresolved && haveBracket &&
        trace_surface_root_sign_change(fLeft, fRight) &&
        (sRight - sLeft) / hUsed <= (1.0 / 32.0);
    if (!enclosureCertified) {
        result.rootUnresolved = true;
        return result;
    }

    bool rootInsideFinalBracket = rootEvaluated && isfinite(rootS) &&
        rootS >= sLeft && rootS <= sRight;
    bool certified = rootInsideFinalBracket &&
        rootResidual <= 4.0e-6 && rootError <= tolerance &&
        rootNull <= nullTolerance;
    if (!certified) {
        result.rootUnresolved = true;
        return result;
    }

    float massLen = 0.5 * P.rs;
    if (!trace_schwarzschild_radial_enclosure_monotone(
            leftState, rootState, rightState, backwardQPhiOverE)) {
        result.rootUnresolved = true;
        return result;
    }
    float leftRadius = leftState.r * massLen;
    float rightRadius = rightState.r * massLen;
    float rootRadius = rootState.r * massLen;
    int leftSupport = !isfinite(leftRadius) ? 2
        : ((leftRadius <= diskEmitMin) ? -1 : ((leftRadius >= P.re) ? 1 : 0));
    int rightSupport = !isfinite(rightRadius) ? 2
        : ((rightRadius <= diskEmitMin) ? -1 : ((rightRadius >= P.re) ? 1 : 0));
    int rootSupport = !isfinite(rootRadius) ? 2
        : ((rootRadius <= diskEmitMin) ? -1 : ((rootRadius >= P.re) ? 1 : 0));
    if (leftSupport == rightSupport && rightSupport == rootSupport &&
        (rootSupport == -1 || rootSupport == 1)) {
        // The complete certified enclosure lies on one side of the emitting
        // annulus.  This is a resolved equatorial crossing, but not a disk hit.
        return result;
    }
    if (leftSupport != 0 || rightSupport != 0 || rootSupport != 0) {
        // The root enclosure straddles an emitting-support boundary.  Do not
        // turn one interior probe into a false hit or false miss.
        result.rootUnresolved = true;
        return result;
    }

    result.pHit = schwarzschild_hamiltonian_position_si(rootState, P);
    float convertedNull = 0.0;
    if (!schwarzschild_hamiltonian_backward_q_si(
            rootState, backwardQPhiOverE, affineScale, P,
            result.vHit, convertedNull) || abs(convertedNull) > nullTolerance) {
        result.rootUnresolved = true;
        return result;
    }
    result.hitPos = schwarzschild_hamiltonian_world_pos(rootState, newX, newY, P);
    result.dxy = rootRadius;
    result.phiHit = atan2(result.hitPos.y, result.hitPos.x);
    result.valid = true;
    return result;
}

static __attribute__((noinline)) KerrSurfaceHitState trace_refine_kerr_thin_root(
    float3 world0,
    float3 worldPos,
    thread const KerrState& statePrev,
    thread const KerrState& state,
    float hUsed,
    float a,
    KerrRayConstants rayConstants,
    float massLen,
    float diskEmitMin,
    float parentTolerance,
    constant Params& P) {
    KerrSurfaceHitState result;
    result.valid = false;
    result.rootAttempted = false;
    result.rootUnresolved = false;
    result.hitState = state;
    result.hitPos = float3(0.0);
    result.segStart = world0;
    result.segEnd = worldPos;
    result.dxy = 0.0;
    result.r_M = 0.0;
    result.phiHit = 0.0;

    bool endpointsFinite = isfinite(statePrev.t) && isfinite(statePrev.r) &&
        isfinite(statePrev.theta) && isfinite(statePrev.phi) &&
        isfinite(statePrev.pr) && isfinite(statePrev.ptheta) &&
        isfinite(state.t) && isfinite(state.r) && isfinite(state.theta) &&
        isfinite(state.phi) && isfinite(state.pr) && isfinite(state.ptheta);
    if (!(hUsed > 0.0) || !endpointsFinite) return result;
    float fLeft = trace_kerr_thin_root_value(statePrev);
    float fRight = trace_kerr_thin_root_value(state);
    float dLeft = trace_kerr_thin_root_derivative(statePrev, a);
    float dRight = trace_kerr_thin_root_derivative(state, a);
    if (!(isfinite(fLeft) && isfinite(fRight))) return result;
    bool leftEndpointSurface = trace_surface_owns_endpoint(fLeft);
    bool rightEndpointSurface = trace_surface_owns_endpoint(fRight);
    bool signedBracket = trace_surface_root_strict_sign_change(fLeft, fRight);
    if (!(isfinite(dLeft) && isfinite(dRight))) {
        if (signedBracket || leftEndpointSurface || rightEndpointSurface) {
            result.rootAttempted = true;
            result.rootUnresolved = true;
        }
        return result;
    }
    bool hermiteCritical = false;
    bool hermiteMayReachRoot = trace_surface_hermite_root_possible(
        fLeft, fRight, hUsed * dLeft, hUsed * dRight, hermiteCritical
    );
    if (!signedBracket && !leftEndpointSurface && !rightEndpointSurface &&
        !hermiteMayReachRoot) return result;
    result.rootAttempted = true;

    float tolerance = max(parentTolerance, 1.0e-6);
    float endpointRMin = min(statePrev.r, state.r);
    float endpointRMax = max(statePrev.r, state.r);
    float endpointSpan = endpointRMax - endpointRMin;
    float emitMinM = diskEmitMin / massLen;
    float emitMaxM = P.re / massLen;
    float supportScale = max(max(abs(emitMinM), abs(emitMaxM)), 1.0);
    float endpointClearance = max(8.0 * endpointSpan,
        128.0 * 1.1920928955078125e-7 * supportScale);
    bool endpointsClearlyOutside =
        endpointRMax + endpointClearance < emitMinM ||
        endpointRMin - endpointClearance > emitMaxM;
    if (endpointsClearlyOutside) {
        KerrState supportMid = statePrev;
        float supportMidError = 0.0;
        float supportMidRawNull = 0.0;
        kerr_dp45_trial(statePrev, 0.5 * hUsed, a, rayConstants,
                        supportMid, supportMidError, supportMidRawNull);
        float supportMidScaledNull = trace_kerr_scaled_null_residual(
            supportMid, a, rayConstants
        );
        if (isfinite(supportMidError) && supportMidError <= tolerance &&
            isfinite(supportMidRawNull) && isfinite(supportMidScaledNull) &&
            trace_kerr_thin_crossing_outside_emission_support(
                statePrev, supportMid, state, a, rayConstants, massLen,
                diskEmitMin, P.re, hUsed, tolerance)) {
            // A physical equatorial crossing occurred, but the certified
            // radial enclosure never intersects the emitting annulus.  This
            // includes an exact left endpoint outside support: event ownership
            // is irrelevant when the complete parent segment is source-free.
            return result;
        }
    }

    // Half-open event ownership (0, hUsed] prevents an exact left endpoint
    // from being rediscovered as an epsilon self-hit on the next segment.
    // An observer/segment start exactly on the emitting annulus is an
    // undefined zero-thickness boundary and therefore remains fail-closed.
    if (leftEndpointSurface) {
        float leftRadius = statePrev.r * massLen;
        bool leftOnEmittingAnnulus = isfinite(leftRadius) &&
            leftRadius > diskEmitMin && leftRadius < P.re;
        bool departsTowardRightSide =
            (fRight > 0.0 && dLeft > 0.0) ||
            (fRight < 0.0 && dLeft < 0.0);
        if (leftOnEmittingAnnulus || rightEndpointSurface || hermiteCritical ||
            !departsTowardRightSide) {
            result.rootUnresolved = true;
        }
        return result;
    }
    bool ownsRightEndpoint = rightEndpointSurface;
    bool initialBracket = signedBracket || ownsRightEndpoint;

    float derivativeScale = max(max(abs(dLeft), abs(dRight)),
                                max(abs(fLeft) + abs(fRight), 1.0e-8) / hUsed);
    bool endpointDerivativeAmbiguous =
        abs(dLeft) <= 1.0e-7 * derivativeScale ||
        abs(dRight) <= 1.0e-7 * derivativeScale ||
        signbit(dLeft) != signbit(dRight);
    if (initialBracket && (hermiteCritical || endpointDerivativeAmbiguous)) {
        result.rootUnresolved = true;
        return result;
    }

    float sLeft = 0.0;
    float sRight = hUsed;
    KerrState leftState = statePrev;
    KerrState rightState = state;
    KerrState rootState = statePrev;
    float rootResidual = 1.0e30;
    float rootError = 1.0e30;
    float rootNull = 1.0e30;
    float rootS = -1.0;
    bool rootEvaluated = false;
    bool haveBracket = initialBracket;
    float nullTolerance = max(8.0 * tolerance, 5.0e-5);

    #pragma clang loop unroll(disable)
    for (int rootIteration = 0; rootIteration < 6; ++rootIteration) {
        bool ownedEndpointProposal = ownsRightEndpoint && rootIteration == 0;
        float sCandidate = ownedEndpointProposal
            ? sRight
            : ((rootIteration == 5 && haveBracket)
                ? trace_surface_final_chord(sLeft, sRight, fLeft, fRight)
                : sLeft + 0.5 * (sRight - sLeft));
        bool candidateInOwnedInterval = isfinite(sCandidate) &&
            sCandidate > sLeft &&
            (ownedEndpointProposal ? sCandidate <= sRight : sCandidate < sRight);
        if (!candidateInOwnedInterval) {
            result.rootUnresolved = true;
            break;
        }
        KerrState candidate = statePrev;
        float candidateError = 0.0;
        float candidateRawNull = 0.0;
        kerr_dp45_trial(statePrev, sCandidate, a, rayConstants,
                        candidate, candidateError, candidateRawNull);
        float candidateNull = trace_kerr_scaled_null_residual(candidate, a, rayConstants);
        bool candidateFinite = isfinite(candidate.t) && isfinite(candidate.r) &&
            isfinite(candidate.theta) && isfinite(candidate.phi) &&
            isfinite(candidate.pr) && isfinite(candidate.ptheta);
        if (!candidateFinite || !isfinite(candidateError) ||
            !isfinite(candidateNull) || candidateError > tolerance ||
            candidateNull > nullTolerance) {
            result.rootUnresolved = true;
            break;
        }
        float fCandidate = trace_kerr_thin_root_value(candidate);
        float dCandidate = trace_kerr_thin_root_derivative(candidate, a);
        if (!(isfinite(fCandidate) && isfinite(dCandidate)) ||
            abs(dCandidate) <= 1.0e-7 * derivativeScale) {
            result.rootUnresolved = true;
            break;
        }
        if (ownedEndpointProposal) {
            rootState = candidate;
            rootResidual = abs(fCandidate);
            rootError = candidateError;
            rootNull = candidateNull;
            rootS = sCandidate;
            rootEvaluated = true;
            if (rootResidual > 4.0e-6) {
                result.rootUnresolved = true;
                break;
            }
            sLeft = sCandidate;
            sRight = sCandidate;
            leftState = candidate;
            rightState = candidate;
            fLeft = 0.0;
            fRight = 0.0;
            dLeft = dCandidate;
            dRight = dCandidate;
            break;
        }
        if (rootIteration == 5) {
            rootState = candidate;
            rootResidual = abs(fCandidate);
            rootError = candidateError;
            rootNull = candidateNull;
            rootS = sCandidate;
            rootEvaluated = true;
        }
        if (!haveBracket) {
            bool leftCross = trace_surface_root_strict_sign_change(
                fLeft, fCandidate
            );
            bool rightCross = trace_surface_root_strict_sign_change(
                fCandidate, fRight
            );
            result.rootUnresolved = leftCross || rightCross ||
                                    abs(fCandidate) <= 4.0e-6;
            break;
        }

        if (fCandidate == 0.0) {
            sLeft = sCandidate;
            sRight = sCandidate;
            leftState = candidate;
            rightState = candidate;
            fLeft = 0.0;
            fRight = 0.0;
            dLeft = dCandidate;
            dRight = dCandidate;
            rootState = candidate;
            rootResidual = 0.0;
            rootError = candidateError;
            rootNull = candidateNull;
            rootS = sCandidate;
            rootEvaluated = true;
            break;
        }
        bool leftCross = trace_surface_root_sign_change(fLeft, fCandidate);
        bool rightCross = trace_surface_root_sign_change(fCandidate, fRight);
        if (leftCross == rightCross) {
            result.rootUnresolved = true;
            break;
        }
        if (leftCross) {
            sRight = sCandidate;
            rightState = candidate;
            fRight = fCandidate;
            dRight = dCandidate;
        } else {
            sLeft = sCandidate;
            leftState = candidate;
            fLeft = fCandidate;
            dLeft = dCandidate;
        }
        if (signbit(dLeft) != signbit(dRight)) {
            result.rootUnresolved = true;
            break;
        }
    }

    bool enclosureCertified = !result.rootUnresolved && haveBracket &&
        trace_surface_root_sign_change(fLeft, fRight) &&
        (sRight - sLeft) / hUsed <= (1.0 / 32.0);
    if (!enclosureCertified) {
        result.rootUnresolved = true;
        return result;
    }

    bool rootInsideFinalBracket = rootEvaluated && isfinite(rootS) &&
        rootS >= sLeft && rootS <= sRight;
    bool certified = rootInsideFinalBracket &&
        rootResidual <= 4.0e-6 && rootError <= tolerance &&
        rootNull <= nullTolerance;
    if (!certified) {
        result.rootUnresolved = true;
        return result;
    }

    if (!trace_kerr_radial_enclosure_monotone(
        leftState, rootState, rightState, a, rayConstants)) {
        result.rootUnresolved = true;
        return result;
    }
    float leftRadius = leftState.r * massLen;
    float rightRadius = rightState.r * massLen;
    float rootRadius = rootState.r * massLen;
    int leftSupport = !isfinite(leftRadius) ? 2
        : ((leftRadius <= diskEmitMin) ? -1 : ((leftRadius >= P.re) ? 1 : 0));
    int rightSupport = !isfinite(rightRadius) ? 2
        : ((rightRadius <= diskEmitMin) ? -1 : ((rightRadius >= P.re) ? 1 : 0));
    int rootSupport = !isfinite(rootRadius) ? 2
        : ((rootRadius <= diskEmitMin) ? -1 : ((rootRadius >= P.re) ? 1 : 0));
    if (leftSupport == rightSupport && rightSupport == rootSupport &&
        (rootSupport == -1 || rootSupport == 1)) {
        return result;
    }
    if (leftSupport != 0 || rightSupport != 0 || rootSupport != 0) {
        result.rootUnresolved = true;
        return result;
    }

    result.hitState = rootState;
    result.hitState.phi = fmod(result.hitState.phi, 2.0 * M_PI);
    if (result.hitState.phi < 0.0) result.hitState.phi += 2.0 * M_PI;
    result.r_M = rootState.r;
    result.dxy = rootRadius;
    result.hitPos = conv(result.dxy, rootState.theta, result.hitState.phi);
    if (!isfinite(result.r_M)) {
        result.rootUnresolved = true;
        return result;
    }
    result.phiHit = atan2(result.hitPos.y, result.hitPos.x);
    result.valid = true;
    return result;
}

static __attribute__((noinline)) SchwarzschildSurfaceHitState trace_refine_schwarzschild_surface_hit_state(float3 world0,
                                                                                         float3 worldPos,
                                                                                         float3 newX,
                                                                                         float3 newY,
                                                                                         thread const SchwarzschildState& statePrev,
                                                                                         thread const SchwarzschildState& state,
                                                                                         float hUsed,
                                                                                         float backwardQPhiOverE,
                                                                                         float affineScale,
                                                                                         float diskEmitMin,
    constant Params& P)
{
    if (FC_PHYSICS_MODE == 0u) {
        return trace_refine_schwarzschild_thin_root(
            world0, worldPos, newX, newY, statePrev, state, hUsed,
            backwardQPhiOverE, affineScale, diskEmitMin, P
        );
    }
    SchwarzschildSurfaceHitState result;
    result.valid = false;
    result.rootAttempted = false;
    result.rootUnresolved = false;
    result.pHit = schwarzschild_hamiltonian_position_si(state, P);
    float initialNull = 0.0;
    if (!schwarzschild_hamiltonian_backward_q_si(state, backwardQPhiOverE,
                                                 affineScale, P, result.vHit,
                                                 initialNull)) {
        result.vHit = float4(0.0);
    }
    result.hitPos = float3(0.0);
    result.segStart = world0;
    result.segEnd = worldPos;
    result.dxy = 0.0;
    result.phiHit = 0.0;

    SchwarzschildState stateMid = statePrev;
    float midErr = 0.0;
    float midNull = 0.0;
    if (!schwarzschild_dp45_trial(statePrev, 0.5 * hUsed,
                                  backwardQPhiOverE, stateMid,
                                  midErr, midNull)) return result;
    float3 worldMid = schwarzschild_hamiltonian_world_pos(stateMid, newX, newY, P);
    SurfaceHitSegment hitSeg = trace_find_surface_hit_segment(world0, worldMid, worldPos, P);
    if (!hitSeg.entered) return result;

    // Start of the bracketing sub-segment and its geodesic parameter length.
    SchwarzschildState stateA = statePrev;
    float3 worldA = world0;
    float segLen = hUsed;
    if (hitSeg.segment == 0) {
        segLen = 0.5 * hUsed;
        result.segEnd = worldMid;
    } else if (hitSeg.segment == 1) {
        stateA = stateMid;
        worldA = worldMid;
        segLen = 0.5 * hUsed;
        result.segStart = worldMid;
    }

    // Bracketed bisection on the geodesic integration parameter. The chord
    // solve in segment_enter_disk locates the crossing on the straight segment
    // between integrated endpoints; here the bracket is tightened against true
    // integrated states so the hit no longer inherits the chord's curvature
    // error. "Crossed" means inside the disk volume, or past the midplane for
    // thin crossings whose endpoints both stay outside the volume box.
    float zA = worldA.z;
    float sLo = 0.0;
    float sHi = segLen * clamp(hitSeg.tEnter, 0.0, 1.0);
    if (sHi > 0.0) {
        SchwarzschildState stateT = stateA;
        float trialErr = 0.0;
        float trialNull = 0.0;
        bool trialOK = schwarzschild_dp45_trial(stateA, sHi,
                                                backwardQPhiOverE, stateT,
                                                trialErr, trialNull);
        float3 wT = trialOK
            ? schwarzschild_hamiltonian_world_pos(stateT, newX, newY, P)
            : worldA;
        // Chord estimate can undershoot the geodesic crossing; fall back to
        // the full sub-segment bracket when it has not crossed yet.
        if (!trialOK || !trace_refine_crossed(wT, zA, diskEmitMin, P)) sHi = segLen;
    } else {
        sHi = segLen;
    }
    for (int rootIteration = 0; rootIteration < 10; ++rootIteration) {
        float sMid = 0.5 * (sLo + sHi);
        if (!(sMid > 0.0)) break;
        SchwarzschildState stateT = stateA;
        float trialErr = 0.0;
        float trialNull = 0.0;
        bool trialOK = schwarzschild_dp45_trial(stateA, sMid,
                                                backwardQPhiOverE, stateT,
                                                trialErr, trialNull);
        if (!trialOK) break;
        float3 wT = schwarzschild_hamiltonian_world_pos(stateT, newX, newY, P);
        if (trace_refine_crossed(wT, zA, diskEmitMin, P)) {
            sHi = sMid;
        } else {
            sLo = sMid;
        }
    }
    SchwarzschildState hitState = stateA;
    float hitErr = 0.0;
    float hitNull = 0.0;
    if (!schwarzschild_dp45_trial(stateA, sHi, backwardQPhiOverE,
                                  hitState, hitErr, hitNull)) return result;
    result.pHit = schwarzschild_hamiltonian_position_si(hitState, P);
    if (!schwarzschild_hamiltonian_backward_q_si(hitState, backwardQPhiOverE,
                                                 affineScale, P, result.vHit,
                                                 hitNull)) return result;

    result.hitPos = schwarzschild_hamiltonian_world_pos(hitState, newX, newY, P);
    result.dxy = length(float2(result.hitPos.x, result.hitPos.y));
    if (!(result.dxy > diskEmitMin && result.dxy < P.re)) return result;

    result.phiHit = atan2(result.hitPos.y, result.hitPos.x);
    result.valid = true;
    return result;
}

static __attribute__((noinline)) KerrSurfaceHitState trace_refine_kerr_surface_hit_state(float3 world0,
                                                                      float3 worldPos,
                                                                      thread const KerrState& prevState,
                                                                      thread const KerrState& state,
                                                                      float hUsed,
                                                                      float a,
                                                                      KerrRayConstants rayConstants,
                                                                      float massLen,
                                                                      float diskEmitMin,
                                                                      float parentTolerance,
                                                                      constant Params& P)
{
    if (FC_PHYSICS_MODE == 0u) {
        return trace_refine_kerr_thin_root(
            world0, worldPos, prevState, state, hUsed, a, rayConstants, massLen,
            diskEmitMin, parentTolerance, P
        );
    }
    KerrSurfaceHitState result;
    result.valid = false;
    result.rootAttempted = false;
    result.rootUnresolved = false;
    result.hitState = state;
    result.hitPos = float3(0.0);
    result.segStart = world0;
    result.segEnd = worldPos;
    result.dxy = 0.0;
    result.r_M = 0.0;
    result.phiHit = 0.0;

    KerrState midState;
    float midErr = 0.0;
    float midNull = 0.0;
    float3 midWorld = worldPos;
    kerr_dp45_trial(prevState, 0.5 * hUsed, a, rayConstants, midState, midErr, midNull);
    if (isfinite(midState.r) && isfinite(midState.theta) && isfinite(midState.phi)) {
        midState.theta = clamp(midState.theta, 1e-4, M_PI - 1e-4);
        midState.phi = fmod(midState.phi, 2.0 * M_PI);
        if (midState.phi < 0.0) midState.phi += 2.0 * M_PI;
        midWorld = conv(max(midState.r, 0.0) * massLen, midState.theta, midState.phi);
    }
    SurfaceHitSegment hitSeg = trace_find_surface_hit_segment(world0, midWorld, worldPos, P);
    if (!hitSeg.entered) return result;

    // Start of the bracketing sub-segment and its geodesic parameter length.
    KerrState stateA = prevState;
    float3 worldA = world0;
    float segLen = hUsed;
    if (hitSeg.segment == 0) {
        segLen = 0.5 * hUsed;
        result.segEnd = midWorld;
    } else if (hitSeg.segment == 1) {
        stateA = midState;
        worldA = midWorld;
        segLen = 0.5 * hUsed;
        result.segStart = midWorld;
    }

    // Bracketed bisection on the geodesic integration parameter against true
    // integrated states (see the Schwarzschild variant for the rationale).
    float zA = worldA.z;
    float sLo = 0.0;
    float sHi = segLen * clamp(hitSeg.tEnter, 0.0, 1.0);
    {
        float trialErr = 0.0;
        float trialNull = 0.0;
        if (sHi > 0.0) {
            KerrState stT = stateA;
            kerr_dp45_trial(stateA, sHi, a, rayConstants, stT, trialErr, trialNull);
            float3 wT = conv(max(stT.r, 0.0) * massLen,
                             clamp(stT.theta, 1e-4, M_PI - 1e-4),
                             stT.phi);
            if (!trace_refine_crossed(wT, zA, diskEmitMin, P) || !isfinite(stT.r)) sHi = segLen;
        } else {
            sHi = segLen;
        }
        for (int rootIteration = 0; rootIteration < 10; ++rootIteration) {
            float sMid = 0.5 * (sLo + sHi);
            if (!(sMid > 0.0)) break;
            KerrState stT = stateA;
            kerr_dp45_trial(stateA, sMid, a, rayConstants, stT, trialErr, trialNull);
            if (!isfinite(stT.r) || !isfinite(stT.theta) || !isfinite(stT.phi)) break;
            float3 wT = conv(max(stT.r, 0.0) * massLen,
                             clamp(stT.theta, 1e-4, M_PI - 1e-4),
                             stT.phi);
            if (trace_refine_crossed(wT, zA, diskEmitMin, P)) {
                sHi = sMid;
            } else {
                sLo = sMid;
            }
        }
        float hitErr = 0.0;
        float hitNull = 0.0;
        result.hitState = stateA;
        kerr_dp45_trial(stateA, sHi, a, rayConstants, result.hitState, hitErr, hitNull);
    }

    result.hitState.theta = clamp(result.hitState.theta, 1e-4, M_PI - 1e-4);
    result.hitState.phi = fmod(result.hitState.phi, 2.0 * M_PI);
    if (result.hitState.phi < 0.0) result.hitState.phi += 2.0 * M_PI;
    result.hitPos = conv(max(result.hitState.r, 0.0) * massLen, result.hitState.theta, result.hitState.phi);
    result.dxy = length(float2(result.hitPos.x, result.hitPos.y));
    result.r_M = result.dxy / max(massLen, 1e-12);
    float rEmitMinM = diskEmitMin / max(massLen, 1e-12);
    if (!(result.r_M > rEmitMinM && result.dxy < P.re)) return result;

    result.phiHit = atan2(result.hitPos.y, result.hitPos.x);
    result.valid = true;
    return result;
}

static inline void trace_store_schwarzschild_surface_hit(thread CollisionInfo& info,
                                                         thread const SchwarzschildSurfaceHitState& hitState,
                                                         float g_factor,
                                                         float vrRatio,
                                                         float T,
                                                         float3 obsDir,
                                                         constant Params& P,
                                                         texture2d<float, access::sample> diskAtlasTex)
{
    float ctLen = P.c * hitState.pHit.x;
    info.hit = 1;
    info.terminalStatus = RayTerminalStatusDiskHit;
    info.ct  = ctLen;
    info.T   = T;
    info.v_disk = float4(g_factor, hitState.dxy, vrRatio, 0.0);
    info.direct_world = float4(obsDir, 0.0);
    // The refined equatorial event is the sole source coordinate. These lanes
    // are written before either the data-backed or procedural source branch so
    // neither a ray-direction probe nor a segment-entry approximation can
    // replace them.
    info.emit_r_norm = hitState.dxy / max(P.rs, 1e-6);
    info.emit_phi = hitState.phiHit;
    info.emit_z_norm = hitState.hitPos.z / max(P.rs, 1e-6);
    if (FC_PHYSICS_MODE == 0u) {
        bool atlasVisibleReference = (P.visibleTeffModel == 3u || P.visibleTeffModel == 4u)
                                  && P.diskAtlasMode != 0u;
        // A zero-thickness thin surface has one authoritative emission event:
        // the refined geodesic/equatorial crossing. Procedural source sampling
        // may use an offset probe for its noise value, but that probe must never
        // replace the physical emission coordinates exported in CollisionInfo.
        if (atlasVisibleReference) {
            // This branch owns every source lane written by the procedural
            // event sampler below. Do not evaluate the procedural
            // streamline/cloud bridge only to overwrite it immediately with the
            // data-backed atlas sample. Besides avoiding wasted GPU work, this
            // keeps the profile-7 trace graph free of an irrelevant procedural
            // source evaluation while preserving identical stored values.
            info.noise = 0.0;
            if (P.diskAtlasDensityBlend > 1e-6) {
                float2 atlasSource = disk_mri_atlas_surface_source(
                    hitState.dxy,
                    hitState.phiHit,
                    P,
                    diskAtlasTex
                );
                info.noise = atlasSource.y;
                // The atlas temperature channel is a positive hot-skin activity
                // proxy in thin-visible-reference mode. It is not allowed to lower
                // the analytic body photosphere; compose uses it only for additive
                // skin temperature/activity.
                info.T = T * atlasSource.x;
            }
        } else {
            disk_set_fast_light_procedural_source_at_event(
                info,
                hitState.hitPos,
                P,
                diskAtlasTex
            );
            if (P.diskAtlasMode != 0u) {
                info.noise = clamp(disk_sample_atlas(hitState.dxy, hitState.phiHit, P, diskAtlasTex).y, 0.0, 1.0);
            }
        }
        return;
    }
    disk_set_fast_light_procedural_source_at_event(
        info,
        hitState.hitPos,
        P,
        diskAtlasTex
    );
    if (P.diskAtlasMode != 0u) {
        // For GRMHD-derived surface atlases, preserve the source/column
        // structure at the actual geodesic hit. The probe position is useful for
        // procedural volume clouds, but it can over-smooth a thin photosphere
        // atlas and hide the data-driven flow structure.
        info.noise = clamp(disk_sample_atlas(hitState.dxy, hitState.phiHit, P, diskAtlasTex).y, 0.0, 1.0);
    }
}

static inline void trace_store_kerr_surface_hit(thread CollisionInfo& info,
                                                thread const KerrSurfaceHitState& hitState,
                                                float massLen,
                                                float g_factor,
                                                float vrRatio,
                                                float T,
                                                float3 obsDir,
                                                constant Params& P,
                                                texture2d<float, access::sample> diskAtlasTex)
{
    float ctLen = hitState.hitState.t * massLen;
    info.hit = 1;
    info.terminalStatus = RayTerminalStatusDiskHit;
    info.ct  = ctLen;
    info.T   = T;
    info.v_disk = float4(g_factor, hitState.dxy, vrRatio, 0.0);
    info.direct_world = float4(obsDir, 0.0);
    // As in the Schwarzschild route, the refined Kerr event owns the source
    // coordinate lanes before any optional source sampler runs.
    info.emit_r_norm = hitState.dxy / max(P.rs, 1e-6);
    info.emit_phi = hitState.phiHit;
    info.emit_z_norm = hitState.hitPos.z / max(P.rs, 1e-6);
    if (FC_PHYSICS_MODE == 0u) {
        bool atlasVisibleReference = (P.visibleTeffModel == 3u || P.visibleTeffModel == 4u)
                                  && P.diskAtlasMode != 0u;
        // Keep the physical event coordinates tied to the refined Kerr
        // equatorial crossing even when a legacy procedural probe supplies the
        // optional source-noise lane.
        if (atlasVisibleReference) {
            // See the Schwarzschild path above: every procedural bridge output
            // is overwritten in this data-backed source branch, so evaluating
            // it cannot affect the authoritative Kerr hit record.
            info.noise = 0.0;
            if (P.diskAtlasDensityBlend > 1e-6) {
                float2 atlasSource = disk_mri_atlas_surface_source(
                    hitState.dxy,
                    hitState.phiHit,
                    P,
                    diskAtlasTex
                );
                info.noise = atlasSource.y;
                // The atlas temperature channel is a positive hot-skin activity
                // proxy in thin-visible-reference mode. It is not allowed to lower
                // the analytic body photosphere; compose uses it only for additive
                // skin temperature/activity.
                info.T = T * atlasSource.x;
            }
        } else {
            disk_set_fast_light_procedural_source_at_event(
                info,
                hitState.hitPos,
                P,
                diskAtlasTex
            );
            if (P.diskAtlasMode != 0u) {
                info.noise = clamp(disk_sample_atlas(hitState.dxy, hitState.phiHit, P, diskAtlasTex).y, 0.0, 1.0);
            }
        }
        return;
    }
    disk_set_fast_light_procedural_source_at_event(
        info,
        hitState.hitPos,
        P,
        diskAtlasTex
    );
    if (P.diskAtlasMode != 0u) {
        // For GRMHD-derived surface atlases, preserve the source/column
        // structure at the actual geodesic hit. The probe position is useful for
        // procedural volume clouds, but it can over-smooth a thin photosphere
        // atlas and hide the data-driven flow structure.
        info.noise = clamp(disk_sample_atlas(hitState.dxy, hitState.phiHit, P, diskAtlasTex).y, 0.0, 1.0);
    }
}

struct SchwarzschildSurfacePrepared {
    float vrRatio;
    float vphiScale;
    float tempScale;
    float3 obsDir;
};

struct KerrSurfacePrepared {
    float vrRatio;
    float vphiScale;
    float tempScale;
    float3 obsDir;
};

// Schwarzschild surface transfer in the global disk frame.  The reduced
// Hamiltonian evolves each ray in its own great-circle plane: vHit.w is the
// angular velocity in that ray plane, not the global Boyer--Lindquist phi
// velocity of the disk.  Contracting it directly with an equatorial circular
// emitter mistakes polar/vertical photon motion for disk-azimuthal momentum
// (most visibly for a face-on observer).
//
// Reconstruct the physical future photon's spatial components in the local
// static orthonormal frame, rotate them back to the world disk frame, and only
// then contract with the emitter velocity.  In the analytic thin route the
// refined event is equatorial, so the same reconstruction also gives
//
//     mu_emit = |k.n| / (-k.u_emit).
//
// Return false rather than substituting a coordinate-space camera ray or g=1.
static inline bool trace_schwarzschild_thin_transfer_factors(
    thread const SchwarzschildSurfaceHitState& hitState,
    float3 newX,
    float3 newY,
    float betaRCoord,
    float betaPhiCoord,
    float observerEnergyScale,
    constant Params& P,
    thread float& gFactor,
    thread float& muEmit,
    thread float& muRoundoffCorrection)
{
    float rMetric = max(hitState.pHit.y, 1.0001 * P.rs);
    float w = clamp(1.0 - P.rs / rMetric, 1e-8, 1.0);
    float br = clamp(betaRCoord, -0.9999, 0.9999);
    float bp = clamp(betaPhiCoord, -0.9999, 0.9999);
    float b2 = br * br + bp * bp;
    if (!(b2 < 1.0) || !isfinite(b2)) return false;
    float gamma = 1.0 / sqrt(max(1.0 - b2, 1e-12));

    float phiPlane = hitState.pHit.w;
    float3 eRPlane = cos(phiPlane) * newX + sin(phiPlane) * newY;
    float3 ePhiPlane = -sin(phiPlane) * newX + cos(phiPlane) * newY;

    // Dimensionless components normalized by the same affine scale.  q=-k,
    // so both spatial terms change sign when reconstructing the physical
    // future-directed photon.  The local null relation is
    // |k^(hat i)| = k^(hat t).
    float invC = 1.0 / max(P.c, 1.0e-12);
    float kStaticEnergy = -sqrt(w) * hitState.vHit.x;
    float qHatR = hitState.vHit.y * invC / sqrt(w);
    float qHatPlanePhi = rMetric * hitState.vHit.w * invC;
    float3 kStaticSpatial = -(qHatR * eRPlane + qHatPlanePhi * ePhiPlane);
    float spatialMagnitude = length(kStaticSpatial);
    float nullRelative = abs(spatialMagnitude - kStaticEnergy)
                       / max(max(spatialMagnitude, kStaticEnergy), 1.0e-8);
    if (!(kStaticEnergy > 1.0e-8) || !isfinite(nullRelative) ||
        nullRelative > 3.0e-3 || !all(isfinite(kStaticSpatial))) return false;

    float invDxy = 1.0 / max(hitState.dxy, 1.0e-12);
    float3 diskER = float3(hitState.hitPos.x * invDxy,
                           hitState.hitPos.y * invDxy,
                           0.0);
    float3 diskEPhi = float3(-diskER.y, diskER.x, 0.0);
    float3 emitterBeta = br * diskER + bp * diskEPhi;
    float emitterEnergy = gamma * (
        kStaticEnergy - dot(emitterBeta, kStaticSpatial)
    );
    if (!(emitterEnergy > 1.0e-8) || !isfinite(emitterEnergy) ||
        !(observerEnergyScale > 0.0) || !isfinite(observerEnergyScale)) return false;

    gFactor = observerEnergyScale / emitterEnergy;
    float rawMu = abs(kStaticSpatial.z) / emitterEnergy;
    constexpr float muProjectionCeiling = 1.9073486328125e-6; // 16 float ULP at unity
    if (!isfinite(gFactor) || !(gFactor > 0.0) ||
        !isfinite(rawMu) || rawMu < 0.0 || rawMu > 1.0 + muProjectionCeiling) return false;
    // Preserve the invariant energy ratio exactly as evaluated.  A valid
    // positive finite g is scientific data; clipping it would silently change
    // both the collision/HDF5 record and the observer-frame spectrum.
    // A grazing ray can exceed one by a few binary32 ULP even when the
    // binary64 invariant is just below one.  Project only that declared
    // roundoff band and export the exact correction in CollisionInfo.v_disk.w;
    // larger violations remain terminal-invalid and can never become a pretty
    // pixel through an undocumented clamp.
    muRoundoffCorrection = max(rawMu - 1.0, 0.0);
    muEmit = min(rawMu, 1.0);
    return true;
}

static inline bool trace_kerr_thin_mu_emit(
    thread const KerrSurfaceHitState& hitState,
    float a,
    float omega,
    float drdt,
    KerrRayConstants rayConstants,
    thread float& muEmit,
    thread float& muRoundoffCorrection)
{
    KerrCovMetric cov = kerr_cov_metric(
        max(hitState.hitState.r, 1.0001), hitState.hitState.theta, a
    );
    float uDen = -(cov.gtt
                 + 2.0 * omega * cov.gtphi
                 + omega * omega * cov.gphiphi
                 + cov.grr * drdt * drdt);
    if (!(uDen > 1e-12) || !isfinite(uDen)) return false;
    float uTime = 1.0 / sqrt(uDen);
    float eEmitOverE = uTime * (
        rayConstants.qT + omega * rayConstants.qPhi +
        drdt * hitState.hitState.pr
    );
    if (!(eEmitOverE > 1e-8) || !isfinite(eEmitOverE)) return false;
    float raw = abs(hitState.hitState.ptheta)
              / (sqrt(max(cov.gthetatheta, 1e-12)) * eEmitOverE);
    constexpr float muProjectionCeiling = 1.9073486328125e-6; // 16 float ULP at unity
    if (!isfinite(raw) || raw < 0.0 || raw > 1.0 + muProjectionCeiling) return false;
    muRoundoffCorrection = max(raw - 1.0, 0.0);
    muEmit = min(raw, 1.0);
    return true;
}

static inline bool trace_commit_schwarzschild_surface_hit_impl(constant Params& P,
                                                               float3 world0,
                                                               float3 worldPos,
                                                               float3 dir,
                                                               float3 newX,
                                                               float3 newY,
                                                               thread const SchwarzschildState& statePrev,
                                                               thread const SchwarzschildState& state,
                                                               float hUsed,
                                                               float backwardQPhiOverE,
                                                               float affineScale,
                                                               float diskInner,
                                                               float diskEmitMin,
                                                               float rObs,
                                                               float observerEnergyScale,
                                                               texture2d<float, access::sample> diskAtlasTex,
                                                               bool allowAtlasOverrides,
                                                               bool allowPlunge,
                                                               thread bool& surfaceRootUnresolved,
                                                               thread CollisionInfo& info);

static inline bool trace_commit_kerr_surface_hit_impl(constant Params& P,
                                                      float3 world0,
                                                      float3 worldPos,
                                                      float3 dir,
                                                      thread const KerrState& prevState,
                                                      thread const KerrState& state,
                                                      float hUsed,
                                                      float a,
                                                      KerrRayConstants rayConstants,
                                                      float massLen,
                                                      float diskInner,
                                                      float diskInnerM,
                                                      float diskEmitMin,
                                                      texture2d<float, access::sample> diskAtlasTex,
                                                      bool allowAtlasOverrides,
                                                      bool allowPlunge,
                                                      thread bool& surfaceRootUnresolved,
                                                      thread CollisionInfo& info);

static inline SchwarzschildSurfacePrepared trace_prepare_schwarzschild_surface(thread const SchwarzschildSurfaceHitState& hitState,
                                                                               float3 dir,
                                                                               constant Params& P,
                                                                               texture2d<float, access::sample> diskAtlasTex,
                                                                               bool allowAtlasOverrides)
{
    float4 atlas = disk_sample_atlas(hitState.dxy, hitState.phiHit, P, diskAtlasTex);
    float vrRatio = 0.0;
    float rRs = hitState.dxy / max(P.rs, 1e-6);
    float vphiScale = disk_orbital_boost_at_r(rRs, P);
    float tempScale = 1.0;
    bool useAtlasKinematics = allowAtlasOverrides && !(FC_PHYSICS_MODE == 0u && (P.visibleTeffModel == 3u || P.visibleTeffModel == 4u));
    if (useAtlasKinematics) {
        vrRatio = clamp(atlas.z * P.diskAtlasVrScale, -1.0, 1.0);
        vphiScale = clamp(atlas.w * P.diskAtlasVphiScale, 0.0, 4.0);
        tempScale = clamp(atlas.x * P.diskAtlasTempScale, 0.05, 20.0);
    }

    float3 segDir = hitState.segEnd - hitState.segStart;
    float segLen2 = dot(segDir, segDir);
    float3 obsDir = -((segLen2 > 1e-20) ? normalize(segDir) : normalize(dir));
    return { vrRatio, vphiScale, tempScale, obsDir };
}

static inline KerrSurfacePrepared trace_prepare_kerr_surface(thread const KerrSurfaceHitState& hitState,
                                                             float3 dir,
                                                             constant Params& P,
                                                             texture2d<float, access::sample> diskAtlasTex,
                                                             bool allowAtlasOverrides)
{
    float4 atlas = disk_sample_atlas(hitState.dxy, hitState.phiHit, P, diskAtlasTex);
    float vrRatio = 0.0;
    float rRs = hitState.dxy / max(P.rs, 1e-6);
    float vphiScale = disk_orbital_boost_at_r(rRs, P);
    float tempScale = 1.0;
    bool useAtlasKinematics = allowAtlasOverrides && !(FC_PHYSICS_MODE == 0u && (P.visibleTeffModel == 3u || P.visibleTeffModel == 4u));
    if (useAtlasKinematics) {
        vrRatio = clamp(atlas.z * P.diskAtlasVrScale, -1.0, 1.0);
        vphiScale = clamp(atlas.w * P.diskAtlasVphiScale, 0.0, 4.0);
        tempScale = clamp(atlas.x * P.diskAtlasTempScale, 0.05, 20.0);
    }

    float3 segDir = hitState.segEnd - hitState.segStart;
    float segLen2 = dot(segDir, segDir);
    float3 obsDir = -((segLen2 > 1e-20) ? normalize(segDir) : normalize(dir));
    return { vrRatio, vphiScale, tempScale, obsDir };
}


static inline bool trace_commit_schwarzschild_surface_hit_legacy_thin(constant Params& P,
                                                                      float3 world0,
                                                                      float3 worldPos,
                                                                      float3 dir,
                                                                      float3 newX,
                                                                      float3 newY,
                                                                      thread const SchwarzschildState& statePrev,
                                                                      thread const SchwarzschildState& state,
                                                                      float hUsed,
                                                                      float backwardQPhiOverE,
                                                                      float affineScale,
                                                                      float diskInner,
                                                                      float diskEmitMin,
                                                                      float rObs,
                                                                      float observerEnergyScale,
                                                                      texture2d<float, access::sample> diskAtlasTex,
                                                                      thread bool& surfaceRootUnresolved,
                                                                      thread CollisionInfo& info)
{
    return trace_commit_schwarzschild_surface_hit_impl(P, world0, worldPos, dir, newX, newY,
                                                       statePrev, state, hUsed, backwardQPhiOverE, affineScale,
                                                       diskInner, diskEmitMin, rObs, observerEnergyScale,
                                                       diskAtlasTex,
                                                       (FC_PHYSICS_MODE != 2u) && (FC_PHYSICS_MODE != 0u || P.diskAtlasMode != 0u),
                                                       FC_PHYSICS_MODE != 0u,
                                                       surfaceRootUnresolved,
                                                       info);
}

static inline bool trace_commit_schwarzschild_surface_hit_thick(constant Params& P,
                                                                float3 world0,
                                                                float3 worldPos,
                                                                float3 dir,
                                                                float3 newX,
                                                                float3 newY,
                                                                thread const SchwarzschildState& statePrev,
                                                                thread const SchwarzschildState& state,
                                                                float hUsed,
                                                                float backwardQPhiOverE,
                                                                float affineScale,
                                                                float diskInner,
                                                                float diskEmitMin,
                                                                float rObs,
                                                                float observerEnergyScale,
                                                                texture2d<float, access::sample> diskAtlasTex,
                                                                thread bool& surfaceRootUnresolved,
                                                                thread CollisionInfo& info)
{
    return trace_commit_schwarzschild_surface_hit_impl(P, world0, worldPos, dir, newX, newY,
                                                       statePrev, state, hUsed, backwardQPhiOverE, affineScale,
                                                       diskInner, diskEmitMin, rObs, observerEnergyScale,
                                                       diskAtlasTex, true, true,
                                                       surfaceRootUnresolved, info);
}

static inline bool trace_commit_schwarzschild_surface_hit_impl(constant Params& P,
                                                               float3 world0,
                                                               float3 worldPos,
                                                               float3 dir,
                                                               float3 newX,
                                                               float3 newY,
                                                               thread const SchwarzschildState& statePrev,
                                                               thread const SchwarzschildState& state,
                                                               float hUsed,
                                                               float backwardQPhiOverE,
                                                               float affineScale,
                                                               float diskInner,
                                                               float diskEmitMin,
                                                               float rObs,
                                                               float observerEnergyScale,
                                                               texture2d<float, access::sample> diskAtlasTex,
                                                               bool allowAtlasOverrides,
                                                               bool allowPlunge,
                                                               thread bool& surfaceRootUnresolved,
                                                               thread CollisionInfo& info)
{
    surfaceRootUnresolved = false;
    SchwarzschildSurfaceHitState hitState = trace_refine_schwarzschild_surface_hit_state(world0, worldPos,
                                                                                          newX, newY,
                                                                                          statePrev, state, hUsed,
                                                                                          backwardQPhiOverE, affineScale,
                                                                                          diskEmitMin, P);
    if (!hitState.valid) {
        if (FC_PHYSICS_MODE == 0u && hitState.rootAttempted &&
            hitState.rootUnresolved) {
            surfaceRootUnresolved = true;
        }
        return false;
    }

    float absV = sqrt(P.G * P.M / hitState.dxy);
    float invDxy = 1.0 / max(hitState.dxy, 1e-6);
    float3 er = float3(hitState.hitPos.x * invDxy, hitState.hitPos.y * invDxy, 0.0);
    float3 ephi = float3(hitState.hitPos.y * invDxy, -hitState.hitPos.x * invDxy, 0.0);
    SchwarzschildSurfacePrepared prepared = trace_prepare_schwarzschild_surface(
        hitState, dir, P, diskAtlasTex, allowAtlasOverrides
    );
    float vrRatio = prepared.vrRatio;
    float vphiScale = prepared.vphiScale;
    float tempScale = prepared.tempScale;
    float massLen = 0.5 * P.rs;
    float rM = hitState.dxy / max(massLen, 1e-12);
    // Radial velocities keep the legacy sqrt(M/r) reference scale: vrRatio is
    // an atlas/flow-supplied fraction of that scale, so its meaning must not
    // change. The azimuthal speed is physical, not a convention: the local
    // static-observer speed of a circular Schwarzschild orbit is
    // v = sqrt(M / (r - 2M)) (0.5c at the ISCO), not the coordinate value
    // sqrt(M/r). The g-factor contraction below consumes local orthonormal
    // velocities, so using the coordinate value under-beams the disk by ~5%
    // in g at the ISCO and more at smaller emission radii.
    float betaRef = sqrt(max(1.0 / max(rM, 1e-6), 1e-8));
    float betaRefPhi = min(sqrt(max(1.0 / max(rM - 2.0, 1e-2), 1e-8)), 0.999);
    float betaRCoord = vrRatio * betaRef;
    float betaPhiCoord = -vphiScale * betaRefPhi;
    float3 v_disk = absV * (vrRatio * er + vphiScale * ephi);
    if (allowPlunge && hitState.dxy < diskInner * (1.0 - 1e-4)) {
        float rMsM = diskInner / max(massLen, 1e-12);
        float betaR = 0.0;
        float betaPhi = 0.0;
        if (disk_schwarzschild_plunge_local_beta(rM, rMsM, betaR, betaPhi)) {
            v_disk = P.c * (betaR * er + betaPhi * ephi);
            betaRCoord = betaR;
            betaPhiCoord = betaPhi;
            float vrRef = sqrt(max(1.0 / max(rM, 1e-6), 1e-8));
            vrRatio = clamp(betaR / max(vrRef, 1e-6), -1.0, 1.0);
        }
    }
    float vMag = length(v_disk);
    float vCap = 0.999 * P.c;
    if (vMag > vCap && vMag > 1e-9) v_disk *= (vCap / vMag);

    float g_factor = 1.0;
    float muEmit = 0.0;
    float muRoundoffCorrection = 0.0;
    if (FC_PHYSICS_MODE == 0u) {
        if (!trace_schwarzschild_thin_transfer_factors(
                hitState, newX, newY, betaRCoord, betaPhiCoord,
                observerEnergyScale, P, g_factor, muEmit, muRoundoffCorrection
            )) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            return false;
        }
    } else {
        float4 backwardQDerivHit = hitState.vHit;
        if (!disk_schwarzschild_direct_gfactor(hitState.dxy,
                                               rObs,
                                               backwardQDerivHit,
                                               betaRCoord,
                                               betaPhiCoord,
                                               observerEnergyScale,
                                               P,
                                               g_factor)) {
            // A non-finite or non-future-directed contraction is an invalid
            // physical sample. Never turn it into a visually plausible g=1 hit.
            return false;
        }
    }

    float T = (FC_PHYSICS_MODE == 0u)
        ? disk_thin_surface_teff(hitState.dxy, P)
        : disk_effective_temperature(hitState.dxy, diskInner, P);
    T *= tempScale;
    if (FC_PHYSICS_MODE == 0u && (!(T > 0.0) || !isfinite(T))) {
        // A strict thin-surface hit lies in the open emitting annulus.  Its
        // Page--Thorne flux is therefore positive in exact arithmetic.  A
        // zero/non-finite temperature here means the source evaluation left
        // its admitted numerical domain (including NT-correction underflow);
        // expose that as a failed ray instead of a plausible black pixel.
        info.terminalStatus = RayTerminalStatusInvalidState;
        return false;
    }
    if (FC_PHYSICS_MODE == 2u) {
        // Physical atmospheric temperature profile replacing Perlin texture.
        // Eddington T(τ) with MRI magnetic surface heating at τ ~ 0.3–1
        // (see disk_eddington_atmosphere_temp in disk_models.metal).
        float hNorm_hit  = abs(hitState.hitPos.z) / max(P.he, 1e-6);
        float tauMid_hit = max(P.diskCloudOpticalDepth * max(P.diskVolumeTauScale, 1.0), 0.5);
        T = disk_eddington_atmosphere_temp(hNorm_hit, tauMid_hit, T);
        // MRI turbulent heating: use diskPrecisionTexture (precision-mode texture parameter)
        float mriAmp_s = max(P.diskPrecisionTexture, P.diskTurbulence);
        float lightTravel_s = -abs(P.c * hitState.pHit.x) / (1.4142135624 * max(P.rs, 1e-6));
        T *= disk_mri_heating_factor_amp(hitState.dxy, hitState.phiHit, hitState.hitPos.z, mriAmp_s, lightTravel_s, P);
    }

    trace_store_schwarzschild_surface_hit(
        info, hitState, g_factor, vrRatio, T, prepared.obsDir, P, diskAtlasTex
    );
    if (FC_PHYSICS_MODE == 0u) {
        info.direct_world.w = -(1.0 + muEmit);
        info.v_disk.w = muRoundoffCorrection;
    }
    return true;
}

static inline bool trace_commit_schwarzschild_surface_hit(constant Params& P,
                                                          float3 world0,
                                                          float3 worldPos,
                                                          float3 dir,
                                                          float3 newX,
                                                          float3 newY,
                                                          thread const SchwarzschildState& statePrev,
                                                          thread const SchwarzschildState& state,
                                                          float hUsed,
                                                          float backwardQPhiOverE,
                                                          float affineScale,
                                                          float diskInner,
                                                          float diskEmitMin,
                                                          float rObs,
                                                          float observerEnergyScale,
                                                          texture2d<float, access::sample> diskAtlasTex,
                                                          thread bool& surfaceRootUnresolved,
                                                          thread CollisionInfo& info)
{
    if (FC_PHYSICS_MODE == 1u) {
        return trace_commit_schwarzschild_surface_hit_thick(P, world0, worldPos, dir, newX, newY,
                                                            statePrev, state, hUsed, backwardQPhiOverE, affineScale,
                                                            diskInner, diskEmitMin, rObs, observerEnergyScale,
                                                            diskAtlasTex, surfaceRootUnresolved, info);
    }
    return trace_commit_schwarzschild_surface_hit_legacy_thin(P, world0, worldPos, dir, newX, newY,
                                                              statePrev, state, hUsed, backwardQPhiOverE, affineScale,
                                                              diskInner, diskEmitMin, rObs, observerEnergyScale,
                                                              diskAtlasTex, surfaceRootUnresolved, info);
}

static inline bool trace_commit_kerr_surface_hit_legacy_thin(constant Params& P,
                                                             float3 world0,
                                                             float3 worldPos,
                                                             float3 dir,
                                                             thread const KerrState& prevState,
                                                             thread const KerrState& state,
                                                             float hUsed,
                                                             float a,
                                                             KerrRayConstants rayConstants,
                                                             float massLen,
                                                             float diskInner,
                                                             float diskInnerM,
                                                             float diskEmitMin,
                                                             texture2d<float, access::sample> diskAtlasTex,
                                                             thread bool& surfaceRootUnresolved,
                                                             thread CollisionInfo& info)
{
    return trace_commit_kerr_surface_hit_impl(P, world0, worldPos, dir, prevState, state, hUsed, a, rayConstants,
                                              massLen, diskInner, diskInnerM, diskEmitMin, diskAtlasTex,
                                              (FC_PHYSICS_MODE != 2u) && (FC_PHYSICS_MODE != 0u || P.diskAtlasMode != 0u),
                                              FC_PHYSICS_MODE != 0u,
                                              surfaceRootUnresolved, info);
}

static inline bool trace_commit_kerr_surface_hit_thick(constant Params& P,
                                                       float3 world0,
                                                       float3 worldPos,
                                                       float3 dir,
                                                       thread const KerrState& prevState,
                                                       thread const KerrState& state,
                                                       float hUsed,
                                                       float a,
                                                       KerrRayConstants rayConstants,
                                                       float massLen,
                                                       float diskInner,
                                                       float diskInnerM,
                                                       float diskEmitMin,
                                                       texture2d<float, access::sample> diskAtlasTex,
                                                       thread bool& surfaceRootUnresolved,
                                                       thread CollisionInfo& info)
{
    return trace_commit_kerr_surface_hit_impl(P, world0, worldPos, dir, prevState, state, hUsed, a, rayConstants,
                                              massLen, diskInner, diskInnerM, diskEmitMin, diskAtlasTex,
                                              true, true, surfaceRootUnresolved, info);
}

// Shared tail of every refined Kerr razor-thin event: fluid kinematics,
// redshift, Page--Thorne source temperature, limb angle and record store.
// The Boyer--Lindquist surface tracer and the Cartesian Kerr--Schild tracer
// (kerrChartMode == 1) both commit through this one function, so the two
// charts cannot drift apart in their emission physics.
static inline bool trace_commit_kerr_refined_surface_hit(constant Params& P,
                                                         thread const KerrSurfaceHitState& hitState,
                                                         float3 dir,
                                                         float a,
                                                         KerrRayConstants rayConstants,
                                                         float massLen,
                                                         float diskInner,
                                                         float diskInnerM,
                                                         texture2d<float, access::sample> diskAtlasTex,
                                                         bool allowAtlasOverrides,
                                                         bool allowPlunge,
                                                         thread CollisionInfo& info)
{
    KerrSurfacePrepared prepared = trace_prepare_kerr_surface(
        hitState, dir, P, diskAtlasTex, allowAtlasOverrides
    );
    float vrRatio = prepared.vrRatio;
    float vphiScale = prepared.vphiScale;
    float tempScale = prepared.tempScale;
    float omegaK = 1.0 / max(pow_1p5(hitState.r_M) + a, 1e-8);
    float omega = omegaK * vphiScale;
    float drdt = vrRatio * sqrt(1.0 / max(hitState.r_M, 1.0));
    if (allowPlunge && hitState.r_M < diskInnerM * (1.0 - 1e-4)) {
        float plungeOmega = omega;
        float plungeDrdt = drdt;
        float plungeVrRatio = vrRatio;
        if (disk_kerr_plunge_kinematics(hitState.r_M, diskInnerM, a, plungeOmega, plungeDrdt, plungeVrRatio)) {
            omega = plungeOmega;
            drdt = plungeDrdt;
            vrRatio = plungeVrRatio;
        }
    }
    float backwardQPrOverE = hitState.hitState.pr;
    float g_factor = 1.0;
    if (!disk_kerr_flow_gfactor(hitState.r_M, a, omega, drdt, rayConstants, backwardQPrOverE, P, g_factor)) {
        // Invalid k.u is a rejected physical sample, not permission to replace
        // the fluid state with a circular emitter or g=1.
        if (FC_PHYSICS_MODE == 0u) info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 21.0; // commit stage: k.u_emit
        return false;
    }

    float T = (FC_PHYSICS_MODE == 0u)
        ? disk_thin_surface_teff(hitState.dxy, P)
        : disk_effective_temperature(hitState.dxy, diskInner, P);
    T *= tempScale;
    if (FC_PHYSICS_MODE == 0u && (!(T > 0.0) || !isfinite(T))) {
        // Match the Schwarzschild strict-source contract above: an invalid NT
        // source sample is a terminal-ledger failure, never a dark disk hit.
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 22.0; // commit stage: source temperature
        return false;
    }
    if (FC_PHYSICS_MODE == 2u) {
        float hNorm_hit  = abs(hitState.hitPos.z) / max(P.he, 1e-6);
        float tauMid_hit = max(P.diskCloudOpticalDepth * max(P.diskVolumeTauScale, 1.0), 0.5);
        T = disk_eddington_atmosphere_temp(hNorm_hit, tauMid_hit, T);
        float mriAmp_k = max(P.diskPrecisionTexture, P.diskTurbulence);
        float massLen_k = 0.5 * max(P.rs, 1e-6);
        float lightTravel_k = -abs(hitState.hitState.t * massLen_k) / (1.4142135624 * max(P.rs, 1e-6));
        T *= disk_mri_heating_factor_amp(hitState.dxy, hitState.phiHit, hitState.hitPos.z, mriAmp_k, lightTravel_k, P);
    }

    float muEmit = 0.0;
    float muRoundoffCorrection = 0.0;
    if (FC_PHYSICS_MODE == 0u &&
        !trace_kerr_thin_mu_emit(
            hitState, a, omega, drdt, rayConstants, muEmit, muRoundoffCorrection
        )) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 23.0; // commit stage: emission angle mu
        return false;
    }
    trace_store_kerr_surface_hit(
        info, hitState, massLen, g_factor, vrRatio, T, prepared.obsDir, P, diskAtlasTex
    );
    if (FC_PHYSICS_MODE == 0u) {
        info.direct_world.w = -(1.0 + muEmit);
        info.v_disk.w = muRoundoffCorrection;
    }
    return true;
}

static inline bool trace_commit_kerr_surface_hit_impl(constant Params& P,
                                                      float3 world0,
                                                      float3 worldPos,
                                                      float3 dir,
                                                      thread const KerrState& prevState,
                                                      thread const KerrState& state,
                                                      float hUsed,
                                                      float a,
                                                      KerrRayConstants rayConstants,
                                                      float massLen,
                                                      float diskInner,
                                                      float diskInnerM,
                                                      float diskEmitMin,
                                                      texture2d<float, access::sample> diskAtlasTex,
                                                      bool allowAtlasOverrides,
                                                      bool allowPlunge,
                                                      thread bool& surfaceRootUnresolved,
                                                      thread CollisionInfo& info)
{
    surfaceRootUnresolved = false;
    KerrSurfaceHitState hitState = trace_refine_kerr_surface_hit_state(world0, worldPos,
                                                                       prevState, state, hUsed,
                                                                       a, rayConstants, massLen, diskEmitMin,
                                                                       P.kerrTol, P);
    if (!hitState.valid) {
        if (FC_PHYSICS_MODE == 0u && hitState.rootAttempted &&
            hitState.rootUnresolved) {
            surfaceRootUnresolved = true;
        }
        return false;
    }

    return trace_commit_kerr_refined_surface_hit(P, hitState, dir, a, rayConstants,
                                                 massLen, diskInner, diskInnerM,
                                                 diskAtlasTex, allowAtlasOverrides,
                                                 allowPlunge, info);
}

static inline bool trace_commit_kerr_surface_hit(constant Params& P,
                                                 float3 world0,
                                                 float3 worldPos,
                                                 float3 dir,
                                                 thread const KerrState& prevState,
                                                 thread const KerrState& state,
                                                 float hUsed,
                                                 float a,
                                                 KerrRayConstants rayConstants,
                                                 float massLen,
                                                 float diskInner,
                                                 float diskInnerM,
                                                 float diskEmitMin,
                                                 texture2d<float, access::sample> diskAtlasTex,
                                                 thread bool& surfaceRootUnresolved,
                                                 thread CollisionInfo& info)
{
    if (FC_PHYSICS_MODE == 1u) {
        return trace_commit_kerr_surface_hit_thick(P, world0, worldPos, dir, prevState, state, hUsed, a, rayConstants,
                                                   massLen, diskInner, diskInnerM, diskEmitMin, diskAtlasTex,
                                                   surfaceRootUnresolved, info);
    }
    return trace_commit_kerr_surface_hit_legacy_thin(P, world0, worldPos, dir, prevState, state, hUsed, a, rayConstants,
                                                     massLen, diskInner, diskInnerM, diskEmitMin, diskAtlasTex,
                                                     surfaceRootUnresolved, info);
}

static inline bool trace_kerr_state_finite(thread const KerrState& state) {
    return isfinite(state.t) && isfinite(state.r) &&
           isfinite(state.theta) && isfinite(state.phi) &&
           isfinite(state.pr) && isfinite(state.ptheta);
}

// One accepted/rejected Kerr DP5(4) trial shared by the production thin
// surface tracer and the opt-in external-reference corpus kernel below.  The
// return value uses RayTerminalStatusDiskHit only as an accepted-step sentinel;
// no disk event has been committed at that point.  Keeping this controller in
// one helper prevents a validation-only mirror from drifting away from the
// production adaptive-step policy.
static inline uint trace_kerr_adaptive_step(thread const KerrState& state,
                                            float a,
                                            KerrRayConstants rayConstants,
                                            float hMin,
                                            float hMaxLocal,
                                            float tolerance,
                                            thread float& hStep,
                                            thread KerrState& trial,
                                            thread float& hUsed,
                                            thread float& errNorm,
                                            thread float& nullResidual) {
    hStep = clamp(hStep, hMin, hMaxLocal);
    hUsed = hStep;
    kerr_dp45_trial(state, hStep, a, rayConstants,
                    trial, errNorm, nullResidual);

    if (!(isfinite(errNorm) && isfinite(nullResidual) &&
          trace_kerr_state_finite(trial))) {
        if (hStep > hMin * 1.01) {
            hStep = max(hMin, hStep * 0.25);
            return RayTerminalStatusUnset;
        }
        return RayTerminalStatusInvalidState;
    }

    // Keep a source-independent L0 invariant ceiling on every production
    // Kerr endpoint.  This cap is the predeclared binary32 BL safety envelope
    // exercised by the signed SIM5 trajectory benchmark; it is intentionally
    // separate from the tighter local RT quadrature contract.
    float scaledNullResidual = trace_kerr_scaled_null_residual(
        trial, a, rayConstants
    );
    if (!isfinite(scaledNullResidual) ||
        scaledNullResidual > trace_kerr_geodesic_scaled_null_cap_v1()) {
        if (hStep > hMin * 1.01) {
            hStep = max(hMin, hStep * 0.25);
            return RayTerminalStatusUnset;
        }
        return RayTerminalStatusInvalidState;
    }

    float drJump = abs(trial.r - state.r);
    float dThetaJump = abs(trial.theta - state.theta);
    float dPhiJump = abs(trial.phi - state.phi);
    float rScale = max(state.r, 1.0);
    bool jumpBad = (drJump > 0.20 * rScale) ||
                   (dThetaJump > 0.12) ||
                   (dPhiJump > 0.8);
    if (jumpBad) errNorm = max(errNorm, tolerance * 32.0);

    if (errNorm <= tolerance) {
        float ratio = max(errNorm / tolerance, 1e-8);
        float grow = clamp(0.9 * pow(ratio, -0.2), 0.25, 2.5);
        hStep = clamp(hStep * grow, hMin, hMaxLocal);
        if (abs(nullResidual) > 1e-6) {
            hStep = max(hMin, hStep * 0.5);
        }
        return RayTerminalStatusDiskHit;
    }
    if (hStep <= hMin * 1.01) {
        return RayTerminalStatusAdaptiveRejectLimit;
    }

    float ratio = max(errNorm / tolerance, 1e-8);
    float shrink = clamp(0.9 * pow(ratio, -0.25), 0.1, 0.5);
    hStep = max(hMin, hStep * shrink);
    return RayTerminalStatusUnset;
}

static inline uint trace_schwarzschild_adaptive_step(thread const SchwarzschildState& state,
                                                      float backwardQPhiOverE,
                                                      float hMin,
                                                      float hMaxLocal,
                                                      float tolerance,
                                                      thread float& hStep,
                                                      thread SchwarzschildState& trial,
                                                      thread float& hUsed,
                                                      thread float& errNorm,
                                                      thread float& normalizedNullResidual) {
    hStep = clamp(hStep, hMin, hMaxLocal);
    hUsed = hStep;
    bool finiteTrial = schwarzschild_dp45_trial(
        state, hStep, backwardQPhiOverE,
        trial, errNorm, normalizedNullResidual
    );
    if (!finiteTrial) {
        if (hStep > hMin * 1.01) {
            hStep = max(hMin, hStep * 0.25);
            return RayTerminalStatusUnset;
        }
        return RayTerminalStatusInvalidState;
    }

    float rScale = max(state.r, 1.0);
    bool jumpBad = abs(trial.r - state.r) > 0.20 * rScale ||
                   abs(trial.phi - state.phi) > 0.8;
    float nullTolerance = max(8.0 * tolerance, 5.0e-5);
    if (jumpBad || abs(normalizedNullResidual) > nullTolerance) {
        errNorm = max(errNorm, tolerance * 32.0);
    }

    if (errNorm <= tolerance) {
        float ratio = max(errNorm / tolerance, 1.0e-8);
        float grow = clamp(0.9 * pow(ratio, -0.2), 0.25, 2.5);
        hStep = clamp(hStep * grow, hMin, hMaxLocal);
        return RayTerminalStatusDiskHit; // accepted-step sentinel, not a terminal write
    }
    if (hStep <= hMin * 1.01) {
        return RayTerminalStatusAdaptiveRejectLimit;
    }

    float ratio = max(errNorm / tolerance, 1.0e-8);
    float shrink = clamp(0.9 * pow(ratio, -0.25), 0.1, 0.5);
    hStep = max(hMin, hStep * shrink);
    return RayTerminalStatusUnset;
}

static inline bool trace_schwarzschild_refine_horizon_event(thread const SchwarzschildState& stateStart,
                                                             thread const SchwarzschildState& crossedTrial,
                                                             float hUsed,
                                                             float backwardQPhiOverE,
                                                             float horizonRadiusM,
                                                             thread SchwarzschildState& eventState,
                                                             thread float& eventH,
                                                             thread float& eventNullResidual) {
    if (!(stateStart.r > horizonRadiusM) || !(crossedTrial.r <= horizonRadiusM) ||
        !(hUsed > 0.0)) return false;
    float lo = 0.0;
    float hi = hUsed;
    eventState = crossedTrial;
    for (int i = 0; i < 12; ++i) {
        float mid = 0.5 * (lo + hi);
        SchwarzschildState probe = stateStart;
        float probeErr = 0.0;
        float probeNull = 0.0;
        if (!schwarzschild_dp45_trial(stateStart, mid, backwardQPhiOverE,
                                      probe, probeErr, probeNull)) {
            // The regular-chart event solve must never turn an unevaluated
            // midpoint into the captured side of the bracket. Fail closed so
            // the caller records an invalid event instead of fabricating a
            // horizon crossing with a mismatched state/affine endpoint.
            return false;
        }
        if (probe.r <= horizonRadiusM) {
            hi = mid;
            eventState = probe;
            eventNullResidual = probeNull;
        } else {
            lo = mid;
        }
    }
    eventH = hi;
    return schwarzschild_hamiltonian_state_finite(eventState) &&
           eventState.r <= horizonRadiusM * (1.0 + 2.0e-6);
}

// The production escape event is a finite spherical/BL radial surface, not a
// projected cylindrical disk radius. Keep it safely outside both the source
// domain and the observer so a camera can never begin already escaped.
static inline float trace_outer_escape_radius_for_observer_m(constant Params& P,
                                                              float observerRadius) {
    // The multiplier is capped at re + max(2 rs, re/2): a wide disk (rcp 150 rs,
    // re = 300 M) otherwise put the surface at 900 M, where the float32
    // interval certificate could not resolve the crossing and grazing escape
    // rays failed closed (Q=11).  Escape only has to enclose the source and
    // the observer; for re <= ~20 M the observer margin dominates and the
    // radius is unchanged.
    float sourceOuter = max(P.re, P.rs);
    float configured = min(max(P.kerrEscapeMult, 1.0) * sourceOuter,
                           sourceOuter + max(2.0 * P.rs, 0.5 * sourceOuter));
    float observerMargin = max(2.0 * P.rs, 0.125 * observerRadius);
    return max(configured, observerRadius + observerMargin);
}

static inline float trace_outer_escape_radius_m(constant Params& P) {
    return trace_outer_escape_radius_for_observer_m(P, length(P.camPos));
}

static inline bool trace_schwarzschild_outer_escape(thread const SchwarzschildState& state,
                                                     float backwardQPhiOverE,
                                                     float massLen,
                                                     float escapeRadius) {
    // q^r>0 means the backward ray is moving outward toward the declared
    // finite boundary. A ray beyond the surface while returning inward is not
    // an escape and must remain eligible for another encounter.
    if (!schwarzschild_hamiltonian_state_finite(state)) return false;
    SchwarzschildDeriv rhs;
    float nullResidual = 0.0;
    if (!schwarzschild_rhs_hamiltonian(state, backwardQPhiOverE, rhs,
                                       nullResidual)) return false;
    return state.r * massLen >= escapeRadius && isfinite(rhs.r) && rhs.r > 0.0;
}

// Azimuth still swept by an outgoing Schwarzschild null geodesic between
// u_e = M/r_e (the finite escape sphere) and infinity:
//     Delta phi = int_0^{u_e} du / sqrt(1/b^2 - u^2 (1 - 2u)),   b = |L/E| / M.
// Evaluated with 8-point Gauss-Legendre on a smooth integrand:
//  - b^2 >= 27: u = u_t sin(theta), u_t the outer turning point
//    (u_t^2 (1 - 2 u_t) = 1/b^2); the square-root singularity cancels and the
//    integrand is sqrt(1+s) / sqrt(1 + s - 2 u_t (1 + s + s^2)), s = sin(theta);
//  - b^2 < 27: no turning point, 1/b^2 - u^2 (1 - 2u) >= 1/b^2 - 1/27 > 0.
// Flat-space limit: asin(b u_e).
static inline float trace_schwarzschild_remaining_azimuth_v1(float uE, float b) {
    if (!(uE > 0.0) || !(b > 0.0) || !isfinite(uE) || !isfinite(b)) return 0.0;
    const float gx[4] = {0.1834346425, 0.5255324099, 0.7966664774, 0.9602898565};
    const float gw[4] = {0.3626837834, 0.3137066459, 0.2223810345, 0.1012285363};
    float invB2 = 1.0 / (b * b);
    float sum = 0.0;
    if (b * b < 27.0) {
        float halfSpan = 0.5 * uE;
        for (uint i = 0u; i < 4u; ++i) {
            for (int sgn = -1; sgn <= 1; sgn += 2) {
                float u = halfSpan * (1.0 + float(sgn) * gx[i]);
                float F = invB2 - u * u * (1.0 - 2.0 * u);
                sum += gw[i] / sqrt(max(F, 1.0e-30));
            }
        }
        return halfSpan * sum;
    }
    // Outer turning point: Newton on g(u) = u^2 - 2u^3 - 1/b^2 from the
    // flat-space root 1/b.  g is increasing on (0, 1/3) and g(1/b) = -2/b^3,
    // so u_t > 1/b; the clamp keeps the iterate on the outer branch.
    float ut = 1.0 / b;
    for (uint k = 0u; k < 8u; ++k) {
        float g = ut * ut * (1.0 - 2.0 * ut) - invB2;
        float dg = 2.0 * ut - 6.0 * ut * ut;
        if (!(dg > 1.0e-12)) break;
        ut -= g / dg;
    }
    ut = clamp(ut, 1.0 / b, 1.0 / 3.0);
    float thetaE = asin(clamp(uE / ut, 0.0, 1.0));
    float halfSpan = 0.5 * thetaE;
    for (uint i = 0u; i < 4u; ++i) {
        for (int sgn = -1; sgn <= 1; sgn += 2) {
            float s = sin(halfSpan * (1.0 + float(sgn) * gx[i]));
            float den = (1.0 + s) - 2.0 * ut * (1.0 + s + s * s);
            sum += gw[i] * sqrt((1.0 + s) / max(den, 1.0e-30));
        }
    }
    return halfSpan * sum;
}

// Sky direction of a Schwarzschild ray that reached the outer escape sphere.
// At infinity an outgoing null geodesic travels radially at the asymptotic
// azimuth phi_inf = phi_e + sgn(L) Delta phi, so the background is looked up
// along that direction, not along the launch direction.  Returned in the
// CollisionInfo miss convention: the negated backward travel direction
// (exactly -launch direction when M -> 0).
static inline float3 trace_schwarzschild_escape_sky_dir_v1(
    thread const SchwarzschildState& state,
    float backwardQPhiOverE,
    float3 rayPlaneX,
    float3 rayPlaneY)
{
    float dphi = trace_schwarzschild_remaining_azimuth_v1(
        1.0 / max(state.r, 1.0e-6), abs(backwardQPhiOverE));
    float phiInf = state.phi + ((backwardQPhiOverE >= 0.0) ? dphi : -dphi);
    return -(cos(phiInf) * rayPlaneX + sin(phiInf) * rayPlaneY);
}

// Sky direction of a Kerr ray that reached the outer escape sphere, from its
// Boyer-Lindquist state (M = 1) and the conserved q_t, q_phi of the backward
// tangent q = -k.  Same miss convention as
// trace_schwarzschild_escape_sky_dir_v1: the negated backward travel
// direction at infinity.  World axes are the BL spherical axes (z = spin axis,
// phi = atan2(y, x)), as for the camera event.
//
// Beyond r_e the ray continues as the Schwarzschild geodesic with the same
// osculating plane and impact parameter, plus the leading frame-dragging term:
//  - plane: e_r(theta, phi) and t ~ p_theta e_theta + (q_phi / sin theta)
//    e_phi, the local orbital angular momentum direction (r q^theta ->
//    p_theta / r, r sin(theta) q^phi -> q_phi / (r sin theta));
//  - b^2 = (p_theta^2 + q_phi^2 / sin^2 theta) / q_t^2
//        = (Q + q_phi^2 + a^2 q_t^2 cos^2 theta) / q_t^2,
//    the celestial-plane radius alpha^2 + beta^2 that a distant observer at
//    inclination theta assigns to the ray (exact at a = 0);
//  - phi_inf - phi_e = Delta phi_Schw(u_e, b) in that plane, then a rotation
//    about the spin axis by the frame-dragging part of d phi / d lambda_Mino,
//    -2 a r q_t / Delta, integrated along the outgoing line:
//        -2 a int_0^{u_e} u du / sqrt(1 - b^2 u^2)
//      = -2 a u_e^2 / (1 + sqrt(1 - b^2 u_e^2)),   |.| <= 2 |a| M^2 / r_e^2.
// Omitted spin terms are O(a^2 M^2 / r_e^2) (oblate BL coordinates; theta_e
// versus theta_inf in the a^2 cos^2 theta part of b) and O(a M^3 / r_e^3).
// The escape sphere encloses the observer with a 12.5% margin: for the default
// observer (r_obs = 44 M, r_e = 49.5 M) that bound is ~4e-4 rad, and moving
// r_e out to 396 M changed GEO-KS sky directions by <= 1.7e-4 rad (a = 0.92).
static inline float3 trace_kerr_escape_sky_dir_v1(thread const KerrState& state,
                                                  float a,
                                                  KerrRayConstants rayConstants)
{
    float cosTheta = 0.0;
    float sinTheta = sincos(state.theta, cosTheta);
    float cosPhi = 0.0;
    float sinPhi = sincos(state.phi, cosPhi);
    float3 eR = float3(sinTheta * cosPhi, sinTheta * sinPhi, cosTheta);
    float3 eTheta = float3(cosTheta * cosPhi, cosTheta * sinPhi, -sinTheta);
    float3 ePhi = float3(-sinPhi, cosPhi, 0.0);
    float sinSafe = copysign(max(abs(sinTheta), 1.0e-6), sinTheta);
    float3 tangential = state.ptheta * eTheta +
                        (rayConstants.qPhi / sinSafe) * ePhi;
    float angular = length(tangential);
    float qT = rayConstants.qT;
    float uE = 1.0 / max(state.r, 1.0e-6);
    if (!(qT > 0.0) || !isfinite(angular) || !(angular > 0.0)) return -eR;
    float b = angular / qT;
    float dphi = trace_schwarzschild_remaining_azimuth_v1(uE, b);
    float3 planar = cos(dphi) * eR + sin(dphi) * (tangential / angular);
    float bu = b * uE;
    float dragPhi = -2.0 * a * uE * uE /
                    (1.0 + sqrt(max(1.0 - bu * bu, 0.0)));
    float cosDrag = 0.0;
    float sinDrag = sincos(dragPhi, cosDrag);
    float3 dirInf = float3(cosDrag * planar.x - sinDrag * planar.y,
                           sinDrag * planar.x + cosDrag * planar.y,
                           planar.z);
    return -dirInf;
}

// Kerr misses: on OuterEscape without a contribution, direct_world.xyz takes
// the asymptotic sky direction; direct_world.w (q_t telemetry) is untouched.
// A volume contribution committed afterwards overwrites the whole record.
static inline void trace_store_kerr_escape_sky_dir_v1(thread CollisionInfo& info,
                                                      thread const KerrState& state,
                                                      float a,
                                                      KerrRayConstants rayConstants)
{
    if (info.terminalStatus != RayTerminalStatusOuterEscape ||
        info.hit != 0u) return;
    info.direct_world.xyz = trace_kerr_escape_sky_dir_v1(state, a, rayConstants);
}

// The camera step is intentionally small through the strong-field/source
// region, but keeping that same absolute cap all the way to a distant finite
// escape sphere can exhaust the accepted-step budget on an otherwise smooth
// outgoing ray.  Increase only the *trial ceiling* after a conserved-potential
// certificate proves that the complete remaining interval is source-free and
// cannot contain a Schwarzschild radial turn.  DP45 local-error, jump and null
// acceptance gates remain unchanged; this helper never declares an escape.
//
// For an E-normalized Schwarzschild null ray,
//
//   (dr/dlambda)^2 = R(r) = 1 - (1 - 2/r) ell^2/r^2,
//   dR/dr = 2 ell^2 (r - 3)/r^4.
//
// Thus R is non-decreasing over [r,r_escape] when r>3M.  A strictly outward
// canonical rate and a positive, roundoff-cleared R(r) certify no turn before
// the existing outer-boundary event.  Requiring spherical r above P.re is
// conservative for the finite thin disk: every point there is outside its
// complete cylindrical emitting support.  The 2%-of-r ceiling remains ten
// times below the controller's 20% accepted-step radial jump guard.
static inline float trace_schwarzschild_certified_source_free_hmax(
    thread const SchwarzschildState& state,
    float backwardQPhiOverE,
    float massLen,
    float diskEmitMax,
    float escapeRadius,
    float baseHMax,
    float tolerance)
{
    if (!schwarzschild_hamiltonian_state_finite(state) ||
        !(massLen > 0.0) || !(diskEmitMax > 0.0) ||
        !(escapeRadius > diskEmitMax) || !(baseHMax > 0.0)) {
        return baseHMax;
    }

    float sourceMaxM = diskEmitMax / massLen;
    float escapeM = escapeRadius / massLen;
    float r = state.r;
    float coordinateScale = max(max(abs(sourceMaxM), abs(escapeM)), 1.0);
    float boundaryClearance = 128.0 * 1.1920928955078125e-7 * coordinateScale;
    if (!(r > max(3.0, sourceMaxM) + boundaryClearance) ||
        !(r < escapeM)) return baseHMax;

    SchwarzschildDeriv rhs;
    float nullResidual = 0.0;
    if (!schwarzschild_rhs_hamiltonian(
            state, backwardQPhiOverE, rhs, nullResidual)) return baseHMax;
    float w = 1.0 - 2.0 / r;
    float rateScale = max(1.0, 1.0 + abs(w * state.pr));
    float rateMargin = 128.0 * 1.1920928955078125e-7 * rateScale;
    if (!(rhs.r > rateMargin)) return baseHMax;

    float ell2 = backwardQPhiOverE * backwardQPhiOverE;
    float angularTerm = w * ell2 / (r * r);
    float radialPotential = 1.0 - angularTerm;
    float potentialScale = max(1.0, 1.0 + abs(angularTerm));
    float roundoffMargin = 128.0 * 1.1920928955078125e-7 * potentialScale;
    float consistencyAllowance = max(
        16.0 * max(tolerance, 1.0e-6) * potentialScale,
        roundoffMargin
    );
    bool conservedPotentialConsistent =
        isfinite(radialPotential) && isfinite(rhs.r) &&
        radialPotential > roundoffMargin &&
        abs(rhs.r * rhs.r - radialPotential) <= consistencyAllowance &&
        abs(nullResidual) <= max(8.0 * max(tolerance, 1.0e-6), 5.0e-5);
    if (!conservedPotentialConsistent) return baseHMax;

    float remainingToBoundary = escapeM - r;
    float weakFieldCeiling = 0.02 * r;
    float noOvershootCeiling = max(remainingToBoundary, baseHMax);
    return max(baseHMax, min(weakFieldCeiling, noOvershootCeiling));
}

// Raise only the Kerr DP5(4) *trial ceiling* outside the complete spherical
// enclosure of a finite volume source.  The certificate uses the exact
// separated radial polynomial associated with the launch Carter constant,
//
//   R(r) = [q_t (r^2+a^2) + a q_phi]^2 - Delta K,
//   K = Q + (q_phi+a q_t)^2.
//
// R'''(r)=24 r q_t^2 is positive for r>0.  Therefore positive R, R', and
// R'' at the source-enclosure radius prove that R is positive and increasing
// over the complete source-to-escape interval: an inward or outward ray with
// nonzero q^r cannot turn there.  We additionally verify the evolved radial
// rate and Carter value against the conserved polynomials before enlarging
// the ceiling.  This changes neither DP acceptance/null gates nor terminal
// surfaces.  A conservative analytic |dr/dlambda| bound prevents an enlarged
// step from jumping across the source enclosure or escape boundary.
static inline float trace_kerr_certified_source_free_hmax(
    thread const KerrState& state,
    float a,
    KerrRayConstants rayConstants,
    float carterQ,
    float massLen,
    float sourceEnclosureRadius,
    float escapeRadius,
    float baseHMax,
    float tolerance)
{
    if (!trace_kerr_state_finite(state) ||
        !kerr_ray_constants_finite(rayConstants) ||
        !isfinite(carterQ) || !(carterQ >= 0.0) ||
        !(rayConstants.qT > 0.0) || !(massLen > 0.0) ||
        !(sourceEnclosureRadius > 0.0) ||
        !(escapeRadius > sourceEnclosureRadius) || !(baseHMax > 0.0)) {
        return baseHMax;
    }

    float sourceM = sourceEnclosureRadius / massLen;
    float escapeM = escapeRadius / massLen;
    float r = state.r;
    float coordinateScale = max(max(sourceM, escapeM), 1.0);
    float boundaryClearance =
        256.0 * 1.1920928955078125e-7 * coordinateScale;
    if (!(sourceM > 1.0 + sqrt(max(0.0, 1.0 - a * a))) ||
        !(r > sourceM + boundaryClearance) || !(r < escapeM)) {
        return baseHMax;
    }

    float separationK = carterQ +
        (rayConstants.qPhi + a * rayConstants.qT) *
        (rayConstants.qPhi + a * rayConstants.qT);
    if (!(separationK >= 0.0) || !isfinite(separationK)) return baseHMax;

    float sourceA = (sourceM * sourceM + a * a) * rayConstants.qT +
                    a * rayConstants.qPhi;
    float sourceDelta = sourceM * sourceM - 2.0 * sourceM + a * a;
    float sourceR = sourceA * sourceA - sourceDelta * separationK;
    float sourceRPrime = 4.0 * sourceM * rayConstants.qT * sourceA -
                         2.0 * (sourceM - 1.0) * separationK;
    float sourceRSecond =
        12.0 * sourceM * sourceM * rayConstants.qT * rayConstants.qT +
        4.0 * rayConstants.qT *
            (rayConstants.qT * a * a + a * rayConstants.qPhi) -
        2.0 * separationK;
    float rScale = max(sourceA * sourceA +
                       abs(sourceDelta * separationK), 1.0);
    float rPrimeScale = max(
        abs(4.0 * sourceM * rayConstants.qT * sourceA) +
        abs(2.0 * (sourceM - 1.0) * separationK), 1.0
    );
    float rSecondScale = max(
        abs(12.0 * sourceM * sourceM * rayConstants.qT * rayConstants.qT) +
        abs(4.0 * rayConstants.qT *
            (rayConstants.qT * a * a + a * rayConstants.qPhi)) +
        abs(2.0 * separationK), 1.0
    );
    float rMargin = 256.0 * 1.1920928955078125e-7 * rScale;
    float rPrimeMargin = 256.0 * 1.1920928955078125e-7 * rPrimeScale;
    float rSecondMargin = 256.0 * 1.1920928955078125e-7 * rSecondScale;
    if (!all(isfinite(float3(sourceR, sourceRPrime, sourceRSecond))) ||
        !(sourceR > rMargin) || !(sourceRPrime > rPrimeMargin) ||
        !(sourceRSecond > rSecondMargin)) return baseHMax;

    KerrInvMetric inv = kerr_inv_metric(r, state.theta, a);
    float qRadial = inv.grr * state.pr;
    float sigma = r * r + a * a * cos(state.theta) * cos(state.theta);
    float radialPotential = trace_kerr_radial_potential(
        r, a, rayConstants, carterQ
    );
    float radialIdentityLeft = sigma * sigma * qRadial * qRadial;
    float radialIdentityScale = max(
        abs(radialPotential) + abs(radialIdentityLeft), 1.0
    );
    float invariantAllowance = max(
        32.0 * max(tolerance, 1.0e-6) * radialIdentityScale,
        256.0 * 1.1920928955078125e-7 * radialIdentityScale
    );
    float carterNow = trace_kerr_carter_q(state, a, rayConstants);
    float carterScale = max(abs(carterQ) + abs(carterNow), 1.0);
    float carterAllowance = max(
        32.0 * max(tolerance, 1.0e-6) * carterScale,
        256.0 * 1.1920928955078125e-7 * carterScale
    );
    if (!isfinite(qRadial) || qRadial == 0.0 ||
        !isfinite(radialPotential) || !(radialPotential > rMargin) ||
        abs(radialIdentityLeft - radialPotential) > invariantAllowance ||
        !isfinite(carterNow) || abs(carterNow - carterQ) > carterAllowance) {
        return baseHMax;
    }

    float sourceM2 = sourceM * sourceM;
    float rateBound =
        abs(rayConstants.qT) * (1.0 + a * a / sourceM2) +
        abs(a * rayConstants.qPhi) / sourceM2 +
        sqrt(separationK) * (sourceM + abs(a)) / sourceM2;
    rateBound *= 1.0 + 256.0 * 1.1920928955078125e-7;
    if (!(rateBound > 0.0) || !isfinite(rateBound) ||
        abs(qRadial) > rateBound) return baseHMax;

    float affineClearance = qRadial < 0.0
        ? (r - sourceM) / rateBound
        : (escapeM - r) / rateBound;
    float noBoundaryCrossCeiling = 0.5 * affineClearance;
    float weakFieldCeiling = 0.02 * r;
    if (!(noBoundaryCrossCeiling > baseHMax) ||
        !isfinite(noBoundaryCrossCeiling)) return baseHMax;
    return max(baseHMax, min(weakFieldCeiling, noBoundaryCrossCeiling));
}

static inline bool trace_kerr_outer_boundary_outward(
    thread const KerrState& state,
    float a,
    float massLen,
    float escapeRadius)
{
    if (!trace_kerr_state_finite(state)) return false;
    KerrInvMetric inv = kerr_inv_metric(state.r, state.theta, a);
    float qRadial = inv.grr * state.pr;
    return state.r * massLen >= escapeRadius && isfinite(qRadial) && qRadial > 0.0;
}

// A nontrivial future-directed null ray reaching the asymptotically flat
// exterior must have E_infinity=-k_t=q_t>0.  Observer-frequency
// normalization keeps q_t signed, so a synthetic/numerically corrupted
// q_t<=0 state crossing the finite outer boundary is an invariant failure,
// never a physical escape.  This check deliberately does not use abs(q_t) or
// form Lz/E_infinity.
static inline uint trace_kerr_outer_boundary_status(
    thread const KerrState& state,
    float a,
    KerrRayConstants rayConstants,
    float massLen,
    float escapeRadius)
{
    if (!trace_kerr_outer_boundary_outward(
            state, a, massLen, escapeRadius)) return RayTerminalStatusUnset;
    if (!kerr_ray_constants_finite(rayConstants) ||
        !(rayConstants.qT > 0.0)) return RayTerminalStatusInvalidState;
    return RayTerminalStatusOuterEscape;
}

// CollisionInfo already has a stable 64-byte ABI.  For non-hit terminal rays,
// retain convergence telemetry in fields that otherwise only describe an
// emission sample.  `ray-terminal-diagnostics` exposes these values verbatim:
//   R = final spherical/BL radius / escape radius
//   G = accepted integration steps
//   B = accumulated affine span in Delta-lambda/M
// Hit records keep their normal emission-coordinate meaning.
static inline void trace_record_terminal_diagnostics(thread CollisionInfo& info,
                                                     float radiusMeters,
                                                     float escapeRadius,
                                                     int acceptedSteps,
                                                     float affineSpanM) {
    if (info.hit != 0u) return;
    info.emit_r_norm = (isfinite(radiusMeters) && isfinite(escapeRadius) && escapeRadius > 0.0)
        ? max(radiusMeters, 0.0) / escapeRadius
        : 0.0;
    info.emit_phi = float(max(acceptedSteps, 0));
    info.emit_z_norm = isfinite(affineSpanM) ? max(affineSpanM, 0.0) : 0.0;
}

// ABI-preserving Kerr convergence telemetry for rays without an emission
// sample.  These fields are otherwise undefined for a miss; direct_world.xyz
// is not written here: escaped Kerr rays get the asymptotic sky direction from
// trace_store_kerr_escape_sky_dir_v1, every other miss keeps the negated launch
// direction.
// CollisionInfo encodes, for non-hit Kerr surface rays only:
//   ct                 = final BL r/M
//   T                  = final BL theta
//   v_disk             = {last attempted h/M, last embedded error,
//                         maximum scaled |2H|, rejected trial count}
//   direct_world.w     = conserved q_t/(q.u_obs)
//   noise              = conserved Q/(q.u_obs)^2
// Existing emit_r_norm/emit_phi/emit_z_norm retain
// {r/escape-radius, accepted steps, affine span/M}.
static inline void trace_record_kerr_terminal_diagnostics(
    thread CollisionInfo& info,
    thread const KerrState& state,
    float radiusMeters,
    float escapeRadius,
    int acceptedSteps,
    int rejectedSteps,
    float affineSpanM,
    float lastAttemptedH,
    float lastEmbeddedError,
    float maxScaledNullResidual,
    KerrRayConstants rayConstants,
    float carterQ)
{
    trace_record_terminal_diagnostics(
        info, radiusMeters, escapeRadius, acceptedSteps, affineSpanM
    );
    if (info.hit != 0u) return;
    info.ct = isfinite(state.r) ? state.r : 0.0;
    info.T = isfinite(state.theta) ? state.theta : 0.0;
    info.v_disk = float4(
        isfinite(lastAttemptedH) ? max(lastAttemptedH, 0.0) : 0.0,
        isfinite(lastEmbeddedError) ? max(lastEmbeddedError, 0.0) : 0.0,
        isfinite(maxScaledNullResidual) ? max(maxScaledNullResidual, 0.0) : 0.0,
        float(max(rejectedSteps, 0))
    );
    // Kerr terminal invariant schema v2 is observer-frequency normalized:
    // direct_world.w=q_t/(q.u_obs), noise=Q/(q.u_obs)^2. The schema version
    // lives in RenderMeta; emit_phi retains the accepted-step count written by
    // trace_record_terminal_diagnostics. Never reconstruct Lz/E, which is
    // singular when q_t=0.
    info.direct_world.w = isfinite(rayConstants.qT) ? rayConstants.qT : 0.0;
    info.noise = isfinite(carterQ) ? carterQ : 0.0;
}

static inline float trace_kerr_scaled_null_residual(
    thread const KerrState& state,
    float a,
    KerrRayConstants rayConstants)
{
    if (!trace_kerr_state_finite(state)) return 1.0e30;
    KerrInvMetric inv = kerr_inv_metric(state.r, state.theta, a);
    float termT = inv.gtt * rayConstants.qT * rayConstants.qT;
    float termTPhi = 2.0 * inv.gtphi * rayConstants.qT * rayConstants.qPhi;
    float termPhi = inv.gphiphi * rayConstants.qPhi * rayConstants.qPhi;
    float termR = inv.grr * state.pr * state.pr;
    float termTheta = inv.gthetatheta * state.ptheta * state.ptheta;
    float raw = termT + termTPhi + termPhi + termR + termTheta;
    float scale = max(abs(termT) + abs(termTPhi) + abs(termPhi) +
                      abs(termR) + abs(termTheta), 1.0);
    return isfinite(raw) && isfinite(scale) ? abs(raw) / scale : 1.0e30;
}

// Null-constraint projection for accepted binary32 Boyer-Lindquist states.
// The ray constants (p_t, p_phi) are exact; p_r and p_theta are integrated and
// drift off H = 0 when a ray needs thousands of small steps near the polar
// axis (and the coordinate-only axis clamp moves theta without adjusting the
// momenta).  Once drifted, no smaller step can bring a trial back under the
// production cap and the ray ends as InvalidState.  Two Newton steps along
// grad_p H restore H = 0 with the minimal-norm change to (p_r, p_theta);
// positions and (p_t, p_phi) are untouched.  (Rebuilding p_theta from the
// launch Carter constant instead was tried and rejected: sqrt(Theta) pins
// p_theta to zero at the polar turning point and the ray stalls.)  Applied
// only inside the polar-axis neighbourhood (sin(theta) < 0.1); every other ray
// is bit-identical to the unprojected integrator.  The trigger (2e-5) sits
// below the thin-root event null tolerance floor (5e-5), so a ray leaving the
// axis region carries a residual the disk-crossing certifier accepts; a
// trigger at 0.25*cap let rays exit with ~4e-4 and fail certification at the
// equatorial crossing.
static inline void trace_kerr_project_null_if_drifting(
    thread KerrState& state,
    float a,
    KerrRayConstants rayConstants)
{
    if (!(abs(sin(state.theta)) < 0.1)) return;
    if (!(trace_kerr_scaled_null_residual(state, a, rayConstants) > 2.0e-5)) return;
    for (int iter = 0; iter < 2; ++iter) {
        KerrInvMetric inv = kerr_inv_metric(state.r, state.theta, a);
        float h = inv.gtt * rayConstants.qT * rayConstants.qT
                + 2.0 * inv.gtphi * rayConstants.qT * rayConstants.qPhi
                + inv.gphiphi * rayConstants.qPhi * rayConstants.qPhi
                + inv.grr * state.pr * state.pr
                + inv.gthetatheta * state.ptheta * state.ptheta;
        float dR = 2.0 * inv.grr * state.pr;
        float dTh = 2.0 * inv.gthetatheta * state.ptheta;
        float g2 = dR * dR + dTh * dTh;
        if (!(g2 > 1.0e-30) || !isfinite(h) || !isfinite(g2)) return;
        float step = h / g2;
        state.pr -= step * dR;
        state.ptheta -= step * dTh;
    }
}

// Near-axis flyby rescue for the binary32 Boyer-Lindquist chart.
// A ray grazing the polar axis at polar distance delta has dphi/dlambda ~
// L_z / sin^2(theta); within ~1e-4 rad of a pole binary32 cannot resolve
// theta (ulp(pi) ~ 2.4e-7 against delta ~ 1e-4) and DP5 can exhaust hMin on
// roundoff alone.  When a step is rejected at hMin inside the axis band, apply
// the same pole-passage map as the axis clamp: stay at the same polar distance,
// move to the opposite meridian (phi + pi) and point p_theta away from the
// pole.  Every point within delta of the axis lies within delta*r of it, so
// the spatial error of the map is bounded by 2*delta*r (<= 6e-4 r for the
// 3e-4 band, i.e. <= 4e-3 M at r = 6 M, far below a pixel at production
// fields of view).  A ray is rescued at most four times; after that it fails
// closed with AdaptiveRejectLimit exactly as before.  Rays that never exhaust
// hMin near the axis are untouched.
static inline bool trace_kerr_axis_flyby_rescue(
    thread KerrState& state,
    float a,
    KerrRayConstants rayConstants,
    thread int& rescues)
{
    const float kAxisRescueBand = 3.0e-4;
    if (rescues >= 4) return false;
    if (state.theta < kAxisRescueBand) {
        state.ptheta = abs(state.ptheta);
    } else if (state.theta > M_PI - kAxisRescueBand) {
        state.ptheta = -abs(state.ptheta);
    } else {
        return false;
    }
    state.phi += M_PI;
    state.phi = fmod(state.phi, 2.0 * M_PI);
    if (state.phi < 0.0) state.phi += 2.0 * M_PI;
    rescues += 1;
    trace_kerr_project_null_if_drifting(state, a, rayConstants);
    return true;
}

static inline float trace_kerr_carter_q(thread const KerrState& state,
                                        float a,
                                        KerrRayConstants rayConstants) {
    float theta = clamp(state.theta, 1.0e-5, M_PI - 1.0e-5);
    float sinTheta = sin(theta);
    float cosTheta = cos(theta);
    float sin2 = max(sinTheta * sinTheta, 1.0e-10);
    if (rayConstants.qT == 1.0) {
        // Phase-1 exact-output adapter: retain the frozen operation shape as
        // well as the mathematical value. This keeps terminal Q telemetry
        // byte-identical while Phase 2 remains able to use the general form.
        float photonLzOverE = kerr_phase1_legacy_photon_lz_over_e(rayConstants);
        return state.ptheta * state.ptheta + cosTheta * cosTheta *
            (photonLzOverE * photonLzOverE / sin2 - a * a);
    }
    return state.ptheta * state.ptheta + cosTheta * cosTheta *
        (rayConstants.qPhi * rayConstants.qPhi / sin2 -
         a * a * rayConstants.qT * rayConstants.qT);
}

static inline float trace_kerr_radial_potential(float r,
                                                float a,
                                                KerrRayConstants rayConstants,
                                                float carterQ) {
    float delta = r * r - 2.0 * r + a * a;
    float radialA = (r * r + a * a) * rayConstants.qT +
                    a * rayConstants.qPhi;
    float separationK = carterQ +
        (rayConstants.qPhi + a * rayConstants.qT) *
        (rayConstants.qPhi + a * rayConstants.qT);
    return radialA * radialA - delta * separationK;
}

// Certify that an inward ray already inside the declared BL-conditioning
// surface cannot encounter a radial turning point before r_+.  The radial
// potential is a conserved-quantity equation, independent of the stiff BL
// t/phi components.  A conservative derivative bound proves R(r)>0 over the
// complete interval [r_+, r_now]; failure to prove it leaves the ray unresolved
// and never converts an integrator failure into a plausible capture.
static inline bool trace_kerr_certified_capture_excision(
    thread const KerrState& state,
    float a,
    KerrRayConstants rayConstants,
    float carterQ,
    float horizonGeom,
    float excisionEpsilonMultiple,
    constant Params& P)
{
    if (!trace_kerr_state_finite(state) || !kerr_ray_constants_finite(rayConstants) ||
        !isfinite(carterQ) ||
        !(excisionEpsilonMultiple >= 1.0)) return false;
    // P.eps is the renderer's declared horizon-padding epsilon.  FLT_EPSILON
    // is only a representability floor here; it is not the policy scale used
    // by the excision surface or the radial-potential proof margin below.
    float horizonPaddingEpsilon = max(P.eps, 1.1920928955078125e-7);
    float excisionRadius = horizonGeom *
        (1.0 + excisionEpsilonMultiple * horizonPaddingEpsilon);
    if (!(state.r > horizonGeom) || state.r > excisionRadius) return false;

    KerrInvMetric inv = kerr_inv_metric(state.r, state.theta, a);
    float qRadial = inv.grr * state.pr;
    if (!(isfinite(qRadial) && qRadial < 0.0)) return false;

    float separationK = carterQ +
        (rayConstants.qPhi + a * rayConstants.qT) *
        (rayConstants.qPhi + a * rayConstants.qT);
    if (!(isfinite(separationK) && separationK >= 0.0)) return false;
    float rHi = state.r;
    float radialAHi = (rHi * rHi + a * a) * rayConstants.qT +
                      a * rayConstants.qPhi;
    float radialALo = (horizonGeom * horizonGeom + a * a) * rayConstants.qT +
                      a * rayConstants.qPhi;
    float maxAbsA = max(abs(radialAHi), abs(radialALo));
    float maxAbsRMinusOne = max(abs(rHi - 1.0),
                                abs(horizonGeom - 1.0));
    float derivativeBound = 4.0 * rHi * abs(rayConstants.qT) * maxAbsA +
        2.0 * maxAbsRMinusOne * separationK;
    float interval = rHi - horizonGeom;
    float potentialHi = trace_kerr_radial_potential(
        rHi, a, rayConstants, carterQ
    );
    float potentialScale = max(radialAHi * radialAHi +
        abs((rHi * rHi - 2.0 * rHi + a * a) * separationK), 1.0);
    float roundoffMargin = 64.0 * 1.1920928955078125e-7 * potentialScale;
    return isfinite(potentialHi) && isfinite(derivativeBound) &&
           potentialHi > derivativeBound * interval + roundoffMargin;
}

// Crossing the renderer's stretched-horizon surface is not itself evidence
// of capture.  Preserve the declared radial-potential no-turn certificate on
// the post-step path as well as at the top of the integration loop.  An
// uncertified crossing fails closed instead of being painted as a plausible
// captured ray.
static inline uint trace_kerr_horizon_boundary_status(
    thread const KerrState& state,
    float a,
    KerrRayConstants rayConstants,
    float carterQ,
    float horizonGeom,
    constant Params& P)
{
    if (!(isfinite(state.r) &&
          state.r <= horizonGeom * (1.0 + P.eps))) {
        return RayTerminalStatusUnset;
    }
    return trace_kerr_certified_capture_excision(
        state, a, rayConstants, carterQ, horizonGeom,
        BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE, P
    ) ? RayTerminalStatusHorizonCapture : RayTerminalStatusInvalidState;
}

static inline void trace_store_schwarzschild_invariant_diagnostic(thread CollisionInfo& info,
                                                                  bool enabled,
                                                                  float maxNormalizedNullResidual,
                                                                  float backwardQPhiOverE) {
    if (!enabled) return;
    // Focused ABI-safe debug payload: RGB={max |2H|/term-scale, E, L/E} and
    // alpha=terminal status. E is exactly one by the documented canonical
    // normalization; physical photon L/E=-q_phi/E because q=-k.
    info.emit_r_norm = max(maxNormalizedNullResidual, 0.0);
    info.emit_phi = 1.0;
    info.emit_z_norm = -backwardQPhiOverE;
}

static inline bool trace_schwarzschild_surface_ray(constant Params& P,
                                                   float3 dir,
                                                   float3 newX,
                                                   float3 newY,
                                                   float3 newZ,
                                                   float r0,
                                                   float observerEnergyScale,
                                                   bool invariantDiagnostic,
                                                   texture2d<float, access::sample> diskAtlasTex,
                                                   thread CollisionInfo& info)
{
    float3 local = float3(dot(newX, dir), dot(newY, dir), dot(newZ, dir));
    SchwarzschildState state;
    float backwardQPhiOverE = 0.0;
    float affineScale = 0.0;
    float initialNull = 0.0;
    if (!schwarzschild_init_backward_hamiltonian(
            r0, local, P, state, backwardQPhiOverE, affineScale, initialNull)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        trace_store_schwarzschild_invariant_diagnostic(info, invariantDiagnostic,
                                                       abs(initialNull), backwardQPhiOverE);
        return false;
    }
    // The first accepted step is a physical parent segment too.  Start at the
    // actual launch event so a near-camera disk crossing cannot be skipped.
    bool hasPrev = true;
    float3 world0 = schwarzschild_hamiltonian_world_pos(state, newX, newY, P);
    float massLen = 0.5 * P.rs;
    float horizonRadiusM = 2.0 * (1.0 + P.eps);
    float escapeRadius = trace_outer_escape_radius_for_observer_m(P, r0);
    float diskInner = disk_inner_radius_m(P);
    float diskEmitMin = disk_emit_min_radius_m(P);
    float rObs = max(r0, 1.0001 * P.rs);
    info.terminalStatus = RayTerminalStatusStepLimit;

    float hStep = max(P.h, 1.0e-6);
    float hMin = max(min(P.h * 0.00125, 6.25e-6), 1.0e-8);
    float hMax = max(P.h * 2.0, hMin);
    float tolerance = max(P.kerrTol, 1.0e-6);
    int accepted = 0;
    int guard = 0;
    float affineSpanM = 0.0;
    float maxNullResidual = abs(initialNull);

    while (accepted < P.maxSteps && guard < P.maxSteps * 12) {
        guard += 1;
        float distH = max(state.r - horizonRadiusM, 0.0);
        float nearH = clamp(distH / 0.8, 0.0, 1.0);
        float certifiedHMax = trace_schwarzschild_certified_source_free_hmax(
            state, backwardQPhiOverE, massLen, P.re, escapeRadius,
            hMax, tolerance
        );
        float hMaxLocal = max(
            hMin, certifiedHMax * mix(0.08, 1.0, nearH * nearH)
        );
        SchwarzschildState trial = state;
        float hUsed = hStep;
        float errNorm = 0.0;
        float nullResidual = 0.0;
        uint stepResult = trace_schwarzschild_adaptive_step(
            state, backwardQPhiOverE,
            hMin, hMaxLocal, tolerance,
            hStep, trial, hUsed, errNorm, nullResidual
        );
        if (stepResult == RayTerminalStatusUnset) continue;
        if (stepResult != RayTerminalStatusDiskHit) {
            info.terminalStatus = stepResult;
            break;
        }

        SchwarzschildState statePrev = state;
        float parentHUsed = hUsed;
        bool crossedHorizon = trial.r <= horizonRadiusM;
        if (crossedHorizon) {
            SchwarzschildState eventState = trial;
            float eventH = hUsed;
            float eventNull = nullResidual;
            if (!trace_schwarzschild_refine_horizon_event(
                    statePrev, trial, hUsed, backwardQPhiOverE,
                    horizonRadiusM, eventState, eventH, eventNull)) {
                info.terminalStatus = RayTerminalStatusInvalidState;
                break;
            }
            trial = eventState;
            hUsed = eventH;
            nullResidual = eventNull;
        }
        float acceptedMaxNull = max(maxNullResidual, abs(nullResidual));
        float3 worldPos = schwarzschild_hamiltonian_world_pos(trial, newX, newY, P);
        if (hasPrev) {
            bool surfaceRootUnresolved = false;
            if (trace_commit_schwarzschild_surface_hit(
                    P, world0, worldPos, dir, newX, newY,
                    statePrev, trial, hUsed, backwardQPhiOverE, affineScale,
                    diskInner, diskEmitMin, rObs, observerEnergyScale,
                    diskAtlasTex, surfaceRootUnresolved, info)) {
                accepted += 1;
                affineSpanM += hUsed;
                trace_store_schwarzschild_invariant_diagnostic(
                    info, invariantDiagnostic, acceptedMaxNull, backwardQPhiOverE
                );
                return true;
            }
            if (surfaceRootUnresolved) {
                if (parentHUsed > hMin * 1.01) {
                    hStep = max(hMin, 0.5 * parentHUsed);
                    info.terminalStatus = RayTerminalStatusStepLimit;
                    continue;
                }
                info.terminalStatus = RayTerminalStatusInvalidState;
            }
            if (info.terminalStatus == RayTerminalStatusInvalidState) {
                trace_store_schwarzschild_invariant_diagnostic(
                    info, invariantDiagnostic, maxNullResidual, backwardQPhiOverE
                );
                return false;
            }
        }
        state = trial;
        accepted += 1;
        affineSpanM += hUsed;
        maxNullResidual = acceptedMaxNull;
        hasPrev = true;
        world0 = worldPos;

        if (crossedHorizon) {
            info.terminalStatus = RayTerminalStatusHorizonCapture;
            break;
        }
        if (!schwarzschild_hamiltonian_state_finite(state)) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            break;
        }
        if (trace_schwarzschild_outer_escape(
                state, backwardQPhiOverE, massLen, escapeRadius)) {
            info.terminalStatus = RayTerminalStatusOuterEscape;
            break;
        }
    }
    if (info.terminalStatus == RayTerminalStatusStepLimit &&
        accepted < P.maxSteps && guard >= P.maxSteps * 12) {
        info.terminalStatus = RayTerminalStatusAdaptiveRejectLimit;
    }
    if (info.terminalStatus == RayTerminalStatusOuterEscape && info.hit == 0u) {
        info.direct_world.xyz = trace_schwarzschild_escape_sky_dir_v1(
            state, backwardQPhiOverE, newX, newY);
    }
    trace_record_terminal_diagnostics(info, state.r * massLen,
                                      escapeRadius, accepted, affineSpanM);
    trace_store_schwarzschild_invariant_diagnostic(
        info, invariantDiagnostic, maxNullResidual, backwardQPhiOverE
    );
    return false;
}

static inline void trace_update_volume_obs_dir(float3 world0,
                                               float3 worldPos,
                                               thread float3& volumeObsDir,
                                               thread CollisionInfo& info)
{
    float3 segDir = worldPos - world0;
    float segLen2 = dot(segDir, segDir);
    if (segLen2 > 1e-20) {
        volumeObsDir = -normalize(segDir);
        info.direct_world = float4(volumeObsDir, 0.0);
    }
}

static inline bool trace_schwarzschild_volume_ray(constant Params& P,
                                                  constant GRMHDPhysicalUnitsV1& U,
                                                  float3 dir,
                                                  float3 newX,
                                                  float3 newY,
                                                  float3 newZ,
                                                  float r0,
                                                  float observerEnergyScale,
                                                  bool invariantDiagnostic,
                                                  texture3d<float, access::sample> diskVol0Tex,
                                                  texture3d<float, access::sample> diskVol1Tex,
                                                  thread CollisionInfo& info)
{
    float3 local = float3(dot(newX, dir), dot(newY, dir), dot(newZ, dir));
    SchwarzschildState state;
    float backwardQPhiOverE = 0.0;
    float affineScale = 0.0;
    float initialNull = 0.0;
    if (!schwarzschild_init_backward_hamiltonian(
            r0, local, P, state, backwardQPhiOverE, affineScale, initialNull)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        trace_store_schwarzschild_invariant_diagnostic(info, invariantDiagnostic,
                                                       abs(initialNull), backwardQPhiOverE);
        return false;
    }
    bool hasPrev = false;
    float3 world0 = float3(0.0);
    float massLen = 0.5 * P.rs;
    float horizonRadiusM = 2.0 * (1.0 + P.eps);
    float escapeRadius = trace_outer_escape_radius_for_observer_m(P, r0);
    float diskInner = disk_inner_radius_m(P);
    VolumeAccum volumeA;
    volume_accum_init(volumeA);
    float3 volumeObsDir = -normalize(dir);
    info.terminalStatus = RayTerminalStatusStepLimit;

    float hStep = max(P.h, 1.0e-6);
    float hMin = max(min(P.h * 0.00125, 6.25e-6), 1.0e-8);
    float hMax = max(P.h * 2.0, hMin);
    float tolerance = max(P.kerrTol, 1.0e-6);
    int accepted = 0;
    int guard = 0;
    float affineSpanM = 0.0;
    float maxNullResidual = abs(initialNull);

    while (accepted < P.maxSteps && guard < P.maxSteps * 12) {
        guard += 1;
        float distH = max(state.r - horizonRadiusM, 0.0);
        float nearH = clamp(distH / 0.8, 0.0, 1.0);
        float hMaxLocal = max(hMin, hMax * mix(0.08, 1.0, nearH * nearH));
        SchwarzschildState trial = state;
        float hUsed = hStep;
        float errNorm = 0.0;
        float nullResidual = 0.0;
        uint stepResult = trace_schwarzschild_adaptive_step(
            state, backwardQPhiOverE,
            hMin, hMaxLocal, tolerance,
            hStep, trial, hUsed, errNorm, nullResidual
        );
        if (stepResult == RayTerminalStatusUnset) continue;
        if (stepResult != RayTerminalStatusDiskHit) {
            info.terminalStatus = stepResult;
            break;
        }

        SchwarzschildState statePrev = state;
        bool crossedHorizon = trial.r <= horizonRadiusM;
        if (crossedHorizon) {
            SchwarzschildState eventState = trial;
            float eventH = hUsed;
            float eventNull = nullResidual;
            if (!trace_schwarzschild_refine_horizon_event(
                    statePrev, trial, hUsed, backwardQPhiOverE,
                    horizonRadiusM, eventState, eventH, eventNull)) {
                info.terminalStatus = RayTerminalStatusInvalidState;
                break;
            }
            trial = eventState;
            hUsed = eventH;
            nullResidual = eventNull;
        }
        state = trial;
        accepted += 1;
        affineSpanM += hUsed;
        maxNullResidual = max(maxNullResidual, abs(nullResidual));
        float3 worldPos = schwarzschild_hamiltonian_world_pos(state, newX, newY, P);

        if (hasPrev) {
            float4 qPrev;
            float4 qNow;
            float qPrevNull = 0.0;
            float qNowNull = 0.0;
            if (!schwarzschild_hamiltonian_backward_q_si(
                    statePrev, backwardQPhiOverE, affineScale, P, qPrev, qPrevNull) ||
                !schwarzschild_hamiltonian_backward_q_si(
                    state, backwardQPhiOverE, affineScale, P, qNow, qNowNull)) {
                info.terminalStatus = RayTerminalStatusInvalidState;
                break;
            }
            trace_update_volume_obs_dir(world0, worldPos, volumeObsDir, info);
            KerrRayConstants transferConstants = kerr_ray_constants_phase1_adapter(
                0.0, observerEnergyScale, observerEnergyScale
            );
            volume_integrate_segment(world0, worldPos, volumeObsDir, diskInner, P, U, diskVol0Tex, diskVol1Tex, volumeA,
                                     qPrev, qNow, transferConstants, 0.0, 0.0,
                                     schwarzschild_hamiltonian_bl_time_m(statePrev) * massLen,
                                     schwarzschild_hamiltonian_bl_time_m(state) * massLen);
        }

        hasPrev = true;
        world0 = worldPos;

        if (crossedHorizon) {
            info.terminalStatus = RayTerminalStatusHorizonCapture;
            break;
        }
        if (!schwarzschild_hamiltonian_state_finite(state)) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            break;
        }
        if (trace_schwarzschild_outer_escape(
                state, backwardQPhiOverE, massLen, escapeRadius)) {
            info.terminalStatus = RayTerminalStatusOuterEscape;
            break;
        }
    }

    if (info.terminalStatus == RayTerminalStatusStepLimit &&
        accepted < P.maxSteps && guard >= P.maxSteps * 12) {
        info.terminalStatus = RayTerminalStatusAdaptiveRejectLimit;
    }
    trace_record_terminal_diagnostics(info, state.r * massLen,
                                      escapeRadius, accepted, affineSpanM);
    float impactRs = length(cross(P.camPos, dir)) / max(P.rs, 1e-6);
    // Partial invariant transfer is not a valid image sample when geodesic
    // integration itself failed. Commit accumulated volume radiance only
    // after a physical capture/escape terminal; unresolved/invalid/budget
    // terminals retain their failure status for the host ledger.
    bool physicalTerminal =
        info.terminalStatus == RayTerminalStatusHorizonCapture ||
        info.terminalStatus == RayTerminalStatusOuterEscape;
    bool hit = physicalTerminal && trace_commit_volume_hit(
        volumeA, true, diskInner, volumeObsDir,
        schwarzschild_hamiltonian_bl_time_m(state) * massLen,
        impactRs, P, info
    );
    if (!hit && info.terminalStatus == RayTerminalStatusOuterEscape) {
        info.direct_world.xyz = trace_schwarzschild_escape_sky_dir_v1(
            state, backwardQPhiOverE, newX, newY);
    }
    trace_store_schwarzschild_invariant_diagnostic(
        info, invariantDiagnostic, maxNullResidual, backwardQPhiOverE
    );
    return hit;
}

static inline bool trace_schwarzschild_ray(constant Params& P,
                                           constant GRMHDPhysicalUnitsV1& U,
                                           float3 dir,
                                           float3 newX,
                                           float3 newY,
                                           float3 newZ,
                                           float r0,
                                           float observerEnergyScale,
                                           bool invariantDiagnostic,
                                           texture2d<float, access::sample> diskAtlasTex,
                                           texture3d<float, access::sample> diskVol0Tex,
                                           texture3d<float, access::sample> diskVol1Tex,
                                           thread CollisionInfo& info)
{
    if (disk_volume_mode_enabled_fc(P)) {
        return trace_schwarzschild_volume_ray(P, U, dir, newX, newY, newZ, r0,
                                              observerEnergyScale, invariantDiagnostic,
                                              diskVol0Tex, diskVol1Tex, info);
    }
    return trace_schwarzschild_surface_ray(P, dir, newX, newY, newZ, r0,
                                           observerEnergyScale, invariantDiagnostic,
                                           diskAtlasTex, info);
}

static inline bool trace_kerr_ray(constant Params& P,
                                  ObserverStateV1 O,
                                  constant GRMHDPhysicalUnitsV1& U,
                                  constant GRMHDNativeGridV1& N,
                                  float3 dir,
                                  texture2d<float, access::sample> diskAtlasTex,
                                  texture3d<float, access::sample> diskVol0Tex,
                                  texture3d<float, access::sample> diskVol1Tex,
                                  thread CollisionInfo& info)
{
    if ((O.header.w & ObserverFlagRayDiagnostic) != 0u) {
        KerrState initial;
        KerrRayConstants rayConstants;
        float horizon = 0.0;
        float a = clamp(P.spin, -0.999, 0.999);
        if (!kerr_init_backward_hamiltonian(P.camPos, dir, a, P, O, initial,
                                            rayConstants, horizon)) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            return false;
        }
        trace_store_observer_ray_diagnostic(info, dir, rayConstants.qObs,
                                            rayConstants.qObsOverZamo,
                                            rayConstants.qPhi,
                                            initial.pr, initial.ptheta,
                                            rayConstants.qT, 2.0, P, O);
        return false;
    }
    if (disk_volume_mode_enabled_fc(P)) {
        return trace_kerr_volume_ray(P, O, U, N, dir, diskVol0Tex, diskVol1Tex, info);
    }
    return trace_kerr_surface_ray(P, O, dir, diskAtlasTex, info);
}

static inline bool trace_kerr_surface_legacy_thin_ray(constant Params& P,
                                                      ObserverStateV1 O,
                                                      float3 dir,
                                                      texture2d<float, access::sample> diskAtlasTex,
                                                      thread CollisionInfo& info)
{
    float massLen = 0.5 * P.rs;
    float a = clamp(P.spin, -0.999, 0.999);
    float escapeRadius = trace_outer_escape_radius_for_observer_m(
        P, O.eventBL.y * (0.5 * P.rs));
    float diskInner = disk_inner_radius_m(P);
    float diskInnerM = diskInner / max(massLen, 1e-12);
    float diskEmitMin = disk_emit_min_radius_m(P);
    KerrState state;
    KerrRayConstants rayConstants;
    float horizonGeom = 0.0;
    if (!kerr_init_backward_hamiltonian(P.camPos, dir, a, P, O, state,
                                        rayConstants, horizonGeom)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        return false;
    }
    info.terminalStatus = RayTerminalStatusStepLimit;
    float carterQ = trace_kerr_carter_q(state, a, rayConstants);
    if (!isfinite(carterQ)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        return false;
    }

    float hStep = max(P.h, 1e-6);
    // The signed-spin pole/horizon convergence envelope resolves at
    // h_min <= 6.25e-6 M; retain proportional refinement for smaller public
    // steps. Larger minima
    // turn Boyer-Lindquist coordinate stiffness into an artificial
    // adaptive-reject terminal before the stretched horizon.
    float hMin = max(min(P.h * 0.00125, 6.25e-6), 1e-8);
    float hMax = max(P.h * 2.0, hMin);
    float tol = max(P.kerrTol, 1e-6);
    int stepMul = max(P.kerrSubsteps, 1);
    int targetSteps = min(P.maxSteps * stepMul, 40000);
    int accepted = 0;
    int rejected = 0;
    int guard = 0;
    float affineSpanM = 0.0;
    float lastAttemptedH = hStep;
    float lastEmbeddedError = 0.0;
    float maxScaledNullResidual = trace_kerr_scaled_null_residual(state, a, rayConstants);
    // Preserve the raw launch chart for the first accepted segment; pole
    // reflection and azimuth wrapping remain post-event coordinate handling.
    bool hasPrev = true;
    float3 world0 = conv(max(state.r, 0.0) * massLen,
                         state.theta, state.phi);

    int axisRescues = 0;
    while (accepted < targetSteps && guard < targetSteps * 12) {
        // BL inverse-metric cancellation becomes ill-conditioned before the
        // mathematical horizon in binary32. Stop only at a fixed,
        // predeclared 32-epsilon surface and only after the conserved radial
        // potential proves that no turning point exists down to r_+. The
        // 8/16/32-epsilon validation ladder audits this numerical boundary;
        // 32 epsilon_h is the production binary32 conditioning surface.
        if (trace_kerr_certified_capture_excision(
                state, a, rayConstants, carterQ, horizonGeom,
                BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE, P)) {
            info.terminalStatus = RayTerminalStatusHorizonCapture;
            break;
        }
        guard += 1;
        float distH = max(state.r - horizonGeom, 0.0);
        float nearH = clamp(distH / 0.8, 0.0, 1.0);
        float hMaxLocal = max(hMin, hMax * mix(0.08, 1.0, nearH * nearH));
        KerrState trial = state;
        float hUsed = hStep;
        float errNorm = 0.0;
        float nullResidual = 0.0;
        uint stepResult = trace_kerr_adaptive_step(
            state, a, rayConstants, hMin, hMaxLocal, tol,
            hStep, trial, hUsed, errNorm, nullResidual
        );
        lastAttemptedH = hUsed;
        lastEmbeddedError = errNorm;
        if (trace_kerr_state_finite(trial)) {
            maxScaledNullResidual = max(
                maxScaledNullResidual,
                trace_kerr_scaled_null_residual(trial, a, rayConstants)
            );
        }
        if (stepResult == RayTerminalStatusUnset) {
            rejected += 1;
            continue;
        }
        if (stepResult == RayTerminalStatusAdaptiveRejectLimit &&
            trace_kerr_axis_flyby_rescue(state, a, rayConstants, axisRescues)) {
            rejected += 1;
            hStep = 16.0 * hMin;
            continue;
        }
        if (stepResult != RayTerminalStatusDiskHit) {
            if (stepResult == RayTerminalStatusAdaptiveRejectLimit) rejected += 1;
            // A failed trial outside the certified excision surface remains a
            // failed trial. Never turn tolerance failure into capture.
            info.terminalStatus = stepResult;
            break;
        }

        uint trialHorizonStatus = trace_kerr_horizon_boundary_status(
            trial, a, rayConstants, carterQ, horizonGeom, P
        );
        if (trialHorizonStatus == RayTerminalStatusInvalidState) {
            // Do not accept a step that jumps across the certified BL
            // excision surface. Retry from the unchanged parent state until
            // the no-turn certificate is evaluated on a representable
            // exterior event; exhaustion at hMin remains explicitly invalid.
            if (hUsed > hMin * 1.01) {
                rejected += 1;
                hStep = max(hMin, 0.5 * hUsed);
                info.terminalStatus = RayTerminalStatusStepLimit;
                continue;
            }
            info.terminalStatus = RayTerminalStatusInvalidState;
            break;
        }

        {
            KerrState prevState = state;

            // The thin event is solved from the two raw accepted states before
            // the coordinate-only pole reflection or phi wrapping below.
            float rawRadiusMeters = max(trial.r, 0.0) * massLen;
            float3 rawWorldPos = conv(rawRadiusMeters, trial.theta, trial.phi);
            if (hasPrev) {
                bool surfaceRootUnresolved = false;
                if (trace_commit_kerr_surface_hit_legacy_thin(P,
                                                  world0,
                                                  rawWorldPos,
                                                  dir,
                                                  prevState,
                                                  trial,
                                                  hUsed,
                                                  a,
                                                  rayConstants,
                                                  massLen,
                                                  diskInner,
                                                  diskInnerM,
                                                  diskEmitMin,
                                                  diskAtlasTex,
                                                  surfaceRootUnresolved,
                                                  info)) {
                    accepted += 1;
                    affineSpanM += hUsed;
                    return true;
                }
                if (surfaceRootUnresolved) {
                    if (hUsed > hMin * 1.01) {
                        rejected += 1;
                        hStep = max(hMin, 0.5 * hUsed);
                        info.terminalStatus = RayTerminalStatusStepLimit;
                        continue;
                    }
                    info.terminalStatus = RayTerminalStatusInvalidState;
                }
                if (info.terminalStatus == RayTerminalStatusInvalidState) {
                    // Preserve the fail-closed terminal status, but leave via
                    // the common epilogue so convergence/invariant telemetry
                    // identifies an unresolved event instead of emitting an
                    // all-zero diagnostic record.
                    break;
                }
            }

            accepted += 1;
            affineSpanM += hUsed;
            maxScaledNullResidual = max(
                maxScaledNullResidual,
                trace_kerr_scaled_null_residual(trial, a, rayConstants)
            );
            state = trial;

            float thetaMin = 1e-4;
            // A ray that reaches the axis clamp passes over the pole: its
            // remaining azimuthal swing (dphi/dlambda ~ L_z / sin^2 theta) is
            // ~pi inside the clamp cap, so continue on the opposite meridian
            // instead of mirror-reflecting back along the incoming one.
            if (state.theta < thetaMin) {
                state.theta = thetaMin;
                state.ptheta = abs(state.ptheta);
                state.phi += M_PI;
            } else if (state.theta > M_PI - thetaMin) {
                state.theta = M_PI - thetaMin;
                state.ptheta = -abs(state.ptheta);
                state.phi += M_PI;
            }
            trace_kerr_project_null_if_drifting(state, a, rayConstants);

            state.phi = fmod(state.phi, 2.0 * M_PI);
            if (state.phi < 0.0) state.phi += 2.0 * M_PI;

            float radiusMeters = max(state.r, 0.0) * massLen;
            float3 worldPos = conv(radiusMeters, state.theta, state.phi);

            hasPrev = true;
            world0 = worldPos;

            uint horizonStatus = trace_kerr_horizon_boundary_status(
                state, a, rayConstants, carterQ, horizonGeom, P
            );
            if (horizonStatus != RayTerminalStatusUnset) {
                info.terminalStatus = horizonStatus;
                break;
            }
            if (!trace_kerr_state_finite(state)) {
                info.terminalStatus = RayTerminalStatusInvalidState;
                break;
            }
            uint outerStatus = trace_kerr_outer_boundary_status(
                state, a, rayConstants, massLen, escapeRadius
            );
            if (outerStatus != RayTerminalStatusUnset) {
                info.terminalStatus = outerStatus;
                break;
            }
        }
    }

    if (info.terminalStatus == RayTerminalStatusStepLimit &&
        accepted < targetSteps && guard >= targetSteps * 12) {
        info.terminalStatus = RayTerminalStatusAdaptiveRejectLimit;
    }
    trace_record_kerr_terminal_diagnostics(
        info, state, state.r * massLen, escapeRadius,
        accepted, rejected, affineSpanM, lastAttemptedH,
        lastEmbeddedError, maxScaledNullResidual, rayConstants, carterQ
    );
    trace_store_kerr_escape_sky_dir_v1(info, state, a, rayConstants);
    return false;
}

static inline bool trace_kerr_surface_thick_ray(constant Params& P,
                                                ObserverStateV1 O,
                                                float3 dir,
                                                texture2d<float, access::sample> diskAtlasTex,
                                                thread CollisionInfo& info)
{
    float massLen = 0.5 * P.rs;
    float a = clamp(P.spin, -0.999, 0.999);
    float escapeRadius = trace_outer_escape_radius_for_observer_m(
        P, O.eventBL.y * (0.5 * P.rs));
    float diskInner = disk_inner_radius_m(P);
    float diskInnerM = diskInner / max(massLen, 1e-12);
    float diskEmitMin = disk_emit_min_radius_m(P);
    KerrState state;
    KerrRayConstants rayConstants;
    float horizonGeom = 0.0;
    if (!kerr_init_backward_hamiltonian(P.camPos, dir, a, P, O, state,
                                        rayConstants, horizonGeom)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        return false;
    }
    info.terminalStatus = RayTerminalStatusStepLimit;
    float carterQ = trace_kerr_carter_q(state, a, rayConstants);
    if (!isfinite(carterQ)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        return false;
    }

    float hStep = max(P.h, 1e-6);
    float hMin = max(min(P.h * 0.00125, 6.25e-6), 1e-8);
    float hMax = max(P.h * 2.0, hMin);
    float tol = max(P.kerrTol, 1e-6);
    int stepMul = max(P.kerrSubsteps, 1);
    int targetSteps = min(P.maxSteps * stepMul, 40000);
    int accepted = 0;
    int rejected = 0;
    int guard = 0;
    float affineSpanM = 0.0;
    float lastAttemptedH = hStep;
    float lastEmbeddedError = 0.0;
    float maxScaledNullResidual = trace_kerr_scaled_null_residual(state, a, rayConstants);
    bool hasPrev = false;
    float3 world0 = float3(0.0);

    int axisRescues = 0;
    while (accepted < targetSteps && guard < targetSteps * 12) {
        if (trace_kerr_certified_capture_excision(
                state, a, rayConstants, carterQ, horizonGeom,
                BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE, P)) {
            info.terminalStatus = RayTerminalStatusHorizonCapture;
            break;
        }
        guard += 1;
        float distH = max(state.r - horizonGeom, 0.0);
        float nearH = clamp(distH / 0.8, 0.0, 1.0);
        float hMaxLocal = max(hMin, hMax * mix(0.08, 1.0, nearH * nearH));
        KerrState trial = state;
        float hUsed = hStep;
        float errNorm = 0.0;
        float nullResidual = 0.0;
        uint stepResult = trace_kerr_adaptive_step(
            state, a, rayConstants, hMin, hMaxLocal, tol,
            hStep, trial, hUsed, errNorm, nullResidual
        );
        lastAttemptedH = hUsed;
        lastEmbeddedError = errNorm;
        if (trace_kerr_state_finite(trial)) {
            maxScaledNullResidual = max(
                maxScaledNullResidual,
                trace_kerr_scaled_null_residual(trial, a, rayConstants)
            );
        }
        if (stepResult == RayTerminalStatusUnset) {
            rejected += 1;
            continue;
        }
        if (stepResult == RayTerminalStatusAdaptiveRejectLimit &&
            trace_kerr_axis_flyby_rescue(state, a, rayConstants, axisRescues)) {
            rejected += 1;
            hStep = 16.0 * hMin;
            continue;
        }
        if (stepResult != RayTerminalStatusDiskHit) {
            if (stepResult == RayTerminalStatusAdaptiveRejectLimit) rejected += 1;
            info.terminalStatus = stepResult;
            break;
        }

        uint trialHorizonStatus = trace_kerr_horizon_boundary_status(
            trial, a, rayConstants, carterQ, horizonGeom, P
        );
        if (trialHorizonStatus == RayTerminalStatusInvalidState) {
            if (hUsed > hMin * 1.01) {
                rejected += 1;
                hStep = max(hMin, 0.5 * hUsed);
                info.terminalStatus = RayTerminalStatusStepLimit;
                continue;
            }
            info.terminalStatus = RayTerminalStatusInvalidState;
            break;
        }

        {
            KerrState prevState = state;
            state = trial;
            accepted += 1;
            affineSpanM += hUsed;
            maxScaledNullResidual = max(
                maxScaledNullResidual,
                trace_kerr_scaled_null_residual(state, a, rayConstants)
            );

            float thetaMin = 1e-4;
            // A ray that reaches the axis clamp passes over the pole: its
            // remaining azimuthal swing (dphi/dlambda ~ L_z / sin^2 theta) is
            // ~pi inside the clamp cap, so continue on the opposite meridian
            // instead of mirror-reflecting back along the incoming one.
            if (state.theta < thetaMin) {
                state.theta = thetaMin;
                state.ptheta = abs(state.ptheta);
                state.phi += M_PI;
            } else if (state.theta > M_PI - thetaMin) {
                state.theta = M_PI - thetaMin;
                state.ptheta = -abs(state.ptheta);
                state.phi += M_PI;
            }
            trace_kerr_project_null_if_drifting(state, a, rayConstants);
            state.phi = fmod(state.phi, 2.0 * M_PI);
            if (state.phi < 0.0) state.phi += 2.0 * M_PI;

            float radiusMeters = max(state.r, 0.0) * massLen;
            float3 worldPos = conv(radiusMeters, state.theta, state.phi);
            if (hasPrev) {
                bool surfaceRootUnresolved = false;
                if (trace_commit_kerr_surface_hit_thick(P,
                                                        world0,
                                                        worldPos,
                                                        dir,
                                                        prevState,
                                                        state,
                                                        hUsed,
                                                        a,
                                                        rayConstants,
                                                        massLen,
                                                        diskInner,
                                                        diskInnerM,
                                                        diskEmitMin,
                                                        diskAtlasTex,
                                                        surfaceRootUnresolved,
                                                        info)) {
                    return true;
                }
            }

            hasPrev = true;
            world0 = worldPos;
            uint horizonStatus = trace_kerr_horizon_boundary_status(
                state, a, rayConstants, carterQ, horizonGeom, P
            );
            if (horizonStatus != RayTerminalStatusUnset) {
                info.terminalStatus = horizonStatus;
                break;
            }
            if (!trace_kerr_state_finite(state)) {
                info.terminalStatus = RayTerminalStatusInvalidState;
                break;
            }
            uint outerStatus = trace_kerr_outer_boundary_status(
                state, a, rayConstants, massLen, escapeRadius
            );
            if (outerStatus != RayTerminalStatusUnset) {
                info.terminalStatus = outerStatus;
                break;
            }
        }
    }

    if (info.terminalStatus == RayTerminalStatusStepLimit &&
        accepted < targetSteps && guard >= targetSteps * 12) {
        info.terminalStatus = RayTerminalStatusAdaptiveRejectLimit;
    }
    trace_record_kerr_terminal_diagnostics(
        info, state, state.r * massLen, escapeRadius,
        accepted, rejected, affineSpanM, lastAttemptedH,
        lastEmbeddedError, maxScaledNullResidual, rayConstants, carterQ
    );
    trace_store_kerr_escape_sky_dir_v1(info, state, a, rayConstants);
    return false;
}

static inline bool trace_kerr_ks_thin_surface_ray_v1(constant Params& P,
                                                     ObserverStateV1 O,
                                                     float3 dir,
                                                     texture2d<float, access::sample> diskAtlasTex,
                                                     thread CollisionInfo& info);

static inline bool trace_kerr_surface_ray(constant Params& P,
                                          ObserverStateV1 O,
                                          float3 dir,
                                          texture2d<float, access::sample> diskAtlasTex,
                                          thread CollisionInfo& info)
{
    if (P.kerrChartMode == 1u) {
        // The Kerr-Schild chart currently owns only the razor-thin surface
        // source.  Any other source must fail closed instead of silently
        // falling back to Boyer-Lindquist.
        if (FC_PHYSICS_MODE != 0u) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            return false;
        }
        return trace_kerr_ks_thin_surface_ray_v1(P, O, dir, diskAtlasTex, info);
    }
    if (FC_PHYSICS_MODE == 1u) {
        return trace_kerr_surface_thick_ray(P, O, dir, diskAtlasTex, info);
    }
    return trace_kerr_surface_legacy_thin_ray(P, O, dir, diskAtlasTex, info);
}

static inline bool rt_covariant_grmhd_config_valid_v1(
    constant Params& P,
    constant GRMHDPhysicalUnitsV1& U,
    constant GRMHDNativeGridV1& N)
{
    if (FC_COVARIANT_GRMHD_RT == 0u) return true;
    bool volumeShapeValid =
        P.diskVolumeR0 > 0u && P.diskVolumePhi0 > 0u && P.diskVolumeZ0 > 0u &&
        P.diskVolumeR1 == P.diskVolumeR0 &&
        P.diskVolumePhi1 == P.diskVolumePhi0 &&
        P.diskVolumeZ1 == P.diskVolumeZ0;
    float rgMeters = 0.5 * P.rs;
    float unitRg = U.scales0.x;
    float rgRelativeMismatch = abs(rgMeters - unitRg) /
        max(max(abs(rgMeters), abs(unitRg)), 1.0e-30);
    bool invariantLedgerContract =
        (P.diskGrmhdDebugView == 68u ||
         P.diskGrmhdDebugView == 69u) &&
        FC_TRACE_DEBUG_OFF != 0u;
    bool debugContractValid =
        (P.diskGrmhdDebugView == 0u && FC_TRACE_DEBUG_OFF != 0u) ||
        invariantLedgerContract ||
        ((P.diskGrmhdDebugView == 66u ||
          P.diskGrmhdDebugView == 67u) && FC_TRACE_DEBUG_OFF == 0u);
    bool derivedRepresentation =
        P.diskVolumeFormat == 1u && grmhd_exact_primitive_vectors(U) &&
        (U.header.z & GRMHDUnitsFlagRuntimeNativePrimitives) == 0u;
    bool nativeShapeValid =
        P.diskVolumeR0 == N.layout.z &&
        P.diskVolumePhi0 == N.layout.y &&
        P.diskVolumeZ0 == N.layout.x;
    bool nativeRepresentation =
        P.diskVolumeFormat == 2u && nativeShapeValid &&
        grmhd_runtime_native_primitives(U, N);
    return FC_PHYSICS_MODE == 3u && FC_VISIBLE_MODE == 0u &&
           debugContractValid &&
           FC_METRIC != 0 && P.spin != 0.0 && abs(P.spin) <= 0.999 &&
           P.diskPolarizedRT == 0u &&
           P.diskVolumeMode != 0u &&
           volumeShapeValid && (derivedRepresentation || nativeRepresentation) &&
           P.diskGrmhdDensityScale == 1.0 &&
           P.diskGrmhdBScale == 1.0 &&
           P.diskGrmhdEmissionScale == 1.0 &&
           P.diskGrmhdAbsorptionScale == 1.0 &&
           P.diskGrmhdVelScale == 1.0 &&
           P.grmhdTransportAlphaScale == 1.0 &&
           P.rayBundleSSAA == 0u && P.rayBundleJacobian == 0u &&
           isfinite(P.diskNuObsHz) && P.diskNuObsHz > 0.0 &&
           isfinite(P.rs) && P.rs > 0.0 &&
           isfinite(P.diskVolumeRNormMin) &&
           isfinite(P.diskVolumeRNormMax) &&
           isfinite(P.diskVolumeZNormMax) &&
           P.diskVolumeRNormMin >= 0.0 &&
           P.diskVolumeRNormMax > P.diskVolumeRNormMin &&
           P.diskVolumeZNormMax > 0.0 &&
           isfinite(rgRelativeMismatch) && rgRelativeMismatch <= 2.0e-4;
}

static inline bool rt_covariant_kerr_hermite_state_v1(
    thread const KerrState& state0,
    thread const KerrState& state1,
    thread const KerrDeriv& deriv0,
    thread const KerrDeriv& deriv1,
    float hGeom,
    float f,
    thread KerrState& out)
{
    if (!(hGeom > 0.0) || !(f > 0.0 && f < 1.0) ||
        !isfinite(hGeom) || !isfinite(f)) return false;
#if defined(BH_RT_COVARIANT_DENSE_MUTATE_LINEAR) && (BH_RT_COVARIANT_DENSE_MUTATE_LINEAR)
    out.t = mix(state0.t, state1.t, f);
    out.r = mix(state0.r, state1.r, f);
    out.theta = mix(state0.theta, state1.theta, f);
    out.phi = mix(state0.phi, state1.phi, f);
    out.pr = mix(state0.pr, state1.pr, f);
    out.ptheta = mix(state0.ptheta, state1.ptheta, f);
#else
    float f2 = f * f;
    float f3 = f2 * f;
    float h00 = 2.0 * f3 - 3.0 * f2 + 1.0;
    float h10 = f3 - 2.0 * f2 + f;
    float h01 = -2.0 * f3 + 3.0 * f2;
    float h11 = f3 - f2;
#define BH_RT_COV_HERMITE_COMPONENT(NAME) \
    out.NAME = h00 * state0.NAME + h10 * hGeom * deriv0.NAME + \
               h01 * state1.NAME + h11 * hGeom * deriv1.NAME
    BH_RT_COV_HERMITE_COMPONENT(t);
    BH_RT_COV_HERMITE_COMPONENT(r);
    BH_RT_COV_HERMITE_COMPONENT(theta);
    BH_RT_COV_HERMITE_COMPONENT(phi);
    BH_RT_COV_HERMITE_COMPONENT(pr);
    BH_RT_COV_HERMITE_COMPONENT(ptheta);
#undef BH_RT_COV_HERMITE_COMPONENT
#endif
    return trace_kerr_state_finite(out);
}

// Kerr's Hamilton-Jacobi separation supplies an invariant dense momentum
// representation when binary32 Boyer-Lindquist p_r loses enough relative
// precision near the horizon that both ordinary dense candidates leave the
// null shell.  The selector may use it only after the unchanged Hermite and
// fractional-DP5 gates fail, and only within the independent Q/R/correction/
// branch-sign bounds below.  This is not an L0 trajectory repair: accepted
// geodesic endpoints and integration state remain untouched.
static inline float
rt_covariant_kerr_dense_invariant_relative_allowance_v1(
    float embeddedTolerance)
{
    return max(32.0 * embeddedTolerance,
               128.0 * 1.1920928955078125e-7);
}

static inline float
rt_covariant_kerr_dense_correction_relative_allowance_v1(
    float embeddedTolerance)
{
    return max(32.0 * embeddedTolerance,
               128.0 * 1.1920928955078125e-7);
}

static inline float
rt_covariant_kerr_dense_turning_sign_relative_floor_v1(
    float embeddedTolerance)
{
    return max(8.0 * embeddedTolerance,
               128.0 * 1.1920928955078125e-7);
}

// Reconstruct the two non-cyclic canonical momenta from the Hamilton-Jacobi
// separated potentials at a known dense position.  Before reconstruction,
// both Carter-Q drift and the radial-potential identity of the direct DP5
// state must agree with the launch invariant.  A branch is refused near a
// turning point unless the direct state supplies an unambiguous sign.
static inline bool rt_covariant_kerr_carter_separated_state_v1(
    thread const KerrState& reference,
    float a,
    KerrRayConstants rayConstants,
    float carterQ,
    float embeddedTolerance,
    thread KerrState& out,
    thread RTCovariantDenseCandidateDiagnosticsV1& diagnostics)
{
    diagnostics.separatedCorrection = 0.0;
#if defined(BH_RT_COVARIANT_DENSE_MUTATE_DISABLE_CARTER) && (BH_RT_COVARIANT_DENSE_MUTATE_DISABLE_CARTER)
    return false;
#endif
    if (!trace_kerr_state_finite(reference) ||
        !kerr_ray_constants_finite(rayConstants) || !isfinite(carterQ) ||
        !(embeddedTolerance > 0.0) || !isfinite(embeddedTolerance)) {
        return false;
    }
    float r = reference.r;
    float theta = reference.theta;
    float sinTheta = sin(theta);
    float cosTheta = cos(theta);
    float sin2 = sinTheta * sinTheta;
    float cos2 = cosTheta * cosTheta;
    float delta = kerr_compensated_product_sum(r, r - 2.0, a, a);
    if (!(delta > 0.0) || !(sin2 > 1.0e-10) ||
        !isfinite(delta) || !isfinite(sin2) || !isfinite(cos2)) {
        return false;
    }

    diagnostics.invariantRelativeAllowance =
        rt_covariant_kerr_dense_invariant_relative_allowance_v1(
            embeddedTolerance);
    diagnostics.correctionRelativeAllowance =
        rt_covariant_kerr_dense_correction_relative_allowance_v1(
            embeddedTolerance);
    diagnostics.turningSignRelativeFloor =
        rt_covariant_kerr_dense_turning_sign_relative_floor_v1(
            embeddedTolerance);

    float referenceQ = trace_kerr_carter_q(reference, a, rayConstants);
    float qScale = max(abs(referenceQ) + abs(carterQ), 1.0);
    diagnostics.qInvariantRelativeDrift =
        abs(referenceQ - carterQ) / qScale;
    if (!isfinite(referenceQ) ||
        !isfinite(diagnostics.qInvariantRelativeDrift) ||
        diagnostics.qInvariantRelativeDrift >
            diagnostics.invariantRelativeAllowance) {
        return false;
    }

    float qT2 = rayConstants.qT * rayConstants.qT;
    float qPhi2 = rayConstants.qPhi * rayConstants.qPhi;
    float polarBracket = qPhi2 / sin2 - a * a * qT2;
    float reconstructionQ = carterQ;
#if defined(BH_RT_COVARIANT_DENSE_MUTATE_CARTER_Q) && (BH_RT_COVARIANT_DENSE_MUTATE_CARTER_Q)
    reconstructionQ = carterQ +
        4.0 * diagnostics.invariantRelativeAllowance * qScale;
#endif
    float polarPotentialDirect = fma(
        -cos2, polarBracket, reconstructionQ
    );
    // Around a polar turning point, Q and cos^2(theta)*bracket nearly cancel.
    // Re-express the same potential through the already admitted direct
    // invariant,
    //
    //   Theta(Q) = p_theta,direct^2 + (Q - Q_direct),
    //
    // so the final subtraction is between the small invariant correction and
    // p_theta^2 rather than two O(Q) terms.  The independently evaluated
    // direct form must agree inside the same conservative roundoff envelope.
    float polarPotential = fma(
        reference.ptheta, reference.ptheta,
        reconstructionQ - referenceQ
    );
    float polarScale = max(
        abs(reconstructionQ) + abs(cos2 * polarBracket), 1.0
    );
    float polarMargin = 128.0 * 1.1920928955078125e-7 * polarScale;
    if (!isfinite(polarPotentialDirect) || !isfinite(polarPotential) ||
        abs(polarPotential - polarPotentialDirect) > polarMargin ||
        polarPotential < -polarMargin) {
        return false;
    }

    float radialA = fma(
        r * r + a * a, rayConstants.qT,
        a * rayConstants.qPhi
    );
    float separationReference = carterQ +
        (rayConstants.qPhi + a * rayConstants.qT) *
        (rayConstants.qPhi + a * rayConstants.qT);
    float radialPotentialReference = kerr_compensated_product_sum(
        radialA, radialA, -delta, separationReference
    );
    float radialState = delta * reference.pr;
    float radialIdentityState = radialState * radialState;
    float radialIdentityScale = max(
        abs(radialPotentialReference) + abs(radialIdentityState), 1.0
    );
    diagnostics.radialPotentialRelativeDrift =
        abs(radialIdentityState - radialPotentialReference) /
        radialIdentityScale;
    if (!isfinite(radialPotentialReference) ||
        !isfinite(radialIdentityState) ||
        !isfinite(diagnostics.radialPotentialRelativeDrift) ||
        diagnostics.radialPotentialRelativeDrift >
            diagnostics.invariantRelativeAllowance) {
        return false;
    }

    float separation = reconstructionQ +
        (rayConstants.qPhi + a * rayConstants.qT) *
        (rayConstants.qPhi + a * rayConstants.qT);
    // The separated radial potential is another near-horizon difference of
    // products.  Use the same error-free product transforms as Kerr Delta so
    // the Carter reconstruction is not judged against a value rounded after
    // the O(A_r^2) terms have already cancelled.
    float radialPotential = kerr_compensated_product_sum(
        radialA, radialA, -delta, separation
    );
    float radialScale = max(
        abs(radialA * radialA) + abs(delta * separation), 1.0
    );
    float radialMargin = 128.0 * 1.1920928955078125e-7 * radialScale;
    if (!isfinite(radialPotential) || radialPotential < -radialMargin) {
        return false;
    }

    float pThetaAbs = sqrt(max(polarPotential, 0.0));
    float pRAbs = sqrt(max(radialPotential, 0.0)) / delta;
    float pThetaScale = max(max(abs(reference.ptheta), pThetaAbs), 1.0);
    float pRScale = max(max(abs(reference.pr), pRAbs), 1.0);
    float pThetaSignFloor =
        diagnostics.turningSignRelativeFloor * pThetaScale;
    float pRSignFloor = diagnostics.turningSignRelativeFloor * pRScale;
    if ((abs(reference.ptheta) <= pThetaSignFloor &&
         polarPotential > polarMargin) ||
        (abs(reference.pr) <= pRSignFloor &&
         radialPotential > radialMargin)) {
        // A nonzero separated momentum with no reliable direct sign is a
        // turning-point ambiguity, not permission to invent a branch.
        return false;
    }
    float reconstructedPTheta = signbit(reference.ptheta)
        ? -pThetaAbs : pThetaAbs;
    float reconstructedPR = signbit(reference.pr) ? -pRAbs : pRAbs;
    // Near p_theta=0 a component-relative denominator is singular and the
    // previous unit floor made the admitted correction depend on an arbitrary
    // coordinate number.  Normalize by the Carter/polar natural momentum
    // scale instead; the unchanged dimensionless allowance still bounds the
    // correction against the full angular invariant.
    float pThetaInvariantScale = sqrt(max(polarScale, 1.0));
    float pThetaCorrection = abs(reconstructedPTheta - reference.ptheta) /
        max(
            max(abs(reconstructedPTheta), abs(reference.ptheta)),
            pThetaInvariantScale
        );
    float pRCorrection = abs(reconstructedPR - reference.pr) /
        max(max(abs(reconstructedPR), abs(reference.pr)), 1.0);
    diagnostics.separatedCorrection = max(pThetaCorrection, pRCorrection);
    if (!isfinite(diagnostics.separatedCorrection) ||
        diagnostics.separatedCorrection >
            diagnostics.correctionRelativeAllowance) {
        return false;
    }
    out = reference;
    out.pr = reconstructedPR;
    out.ptheta = reconstructedPTheta;
    if (!trace_kerr_state_finite(out)) return false;

    float reconstructedQ = trace_kerr_carter_q(out, a, rayConstants);
    float reconstructedQScale = max(abs(reconstructedQ) + abs(carterQ), 1.0);
    diagnostics.qInvariantRelativeDrift = max(
        diagnostics.qInvariantRelativeDrift,
        abs(reconstructedQ - carterQ) / reconstructedQScale
    );
    if (!isfinite(reconstructedQ) ||
        diagnostics.qInvariantRelativeDrift >
            diagnostics.invariantRelativeAllowance) {
        return false;
    }
    return true;
}

// Construct one source-independent dense candidate.  Fractional DP5 is not a
// second geodesic: it evaluates the same production DP5(4) step directly from
// the accepted parent state at f*h.  Its embedded error must satisfy the same
// controller tolerance as the parent step before the unchanged BL/KS local-
// null gate is allowed to judge it.  CarterSeparated begins from that same
// direct trial and then applies the separately gated invariant representation.
static inline bool rt_covariant_kerr_dense_candidate_v1(
    thread const KerrState& state0,
    thread const KerrState& state1,
    thread const KerrDeriv& deriv0,
    thread const KerrDeriv& deriv1,
    float hGeom,
    float f,
    float a,
    KerrRayConstants rayConstants,
    float carterQ,
    uint method,
    float embeddedTolerance,
    thread KerrState& out,
    thread RTCovariantDenseCandidateDiagnosticsV1& diagnostics)
{
    diagnostics = rt_covariant_dense_candidate_diagnostics_init_v1();
    if (method == RTCovariantDenseMethodHermite) {
        return rt_covariant_kerr_hermite_state_v1(
            state0, state1, deriv0, deriv1, hGeom, f, out
        );
    }
    if (method != RTCovariantDenseMethodFractionalDP5 &&
        method != RTCovariantDenseMethodCarterSeparated) return false;
    float directH = f * hGeom;
    if (!(directH > 0.0) || !isfinite(directH) ||
        !(embeddedTolerance > 0.0) || !isfinite(embeddedTolerance)) {
        return false;
    }
    kerr_dp45_trial(
        state0, directH, a, rayConstants,
        out, diagnostics.directEmbeddedError, diagnostics.directRawNull
    );
#if defined(BH_RT_COVARIANT_DENSE_MUTATE_DIRECT_ERROR) && (BH_RT_COVARIANT_DENSE_MUTATE_DIRECT_ERROR)
    diagnostics.directEmbeddedError = max(
        diagnostics.directEmbeddedError, 2.0 * embeddedTolerance
    );
#endif
    bool directValid = trace_kerr_state_finite(out) &&
        isfinite(diagnostics.directEmbeddedError) &&
        diagnostics.directEmbeddedError <= embeddedTolerance &&
        isfinite(diagnostics.directRawNull);
    if (!directValid) return false;
    if (method == RTCovariantDenseMethodFractionalDP5) return true;
    KerrState reconstructed;
    if (!rt_covariant_kerr_carter_separated_state_v1(
            out, a, rayConstants, carterQ, embeddedTolerance,
            reconstructed, diagnostics)) {
        return false;
    }
    out = reconstructed;
    return true;
}

// Source-independent strict dense-node selector shared verbatim by production
// and the validation probe.  It tries interpolation, then an independently
// executed fractional DP5(4) trial.  Only when both fail the unchanged local
// null gate may it request the invariant-separated representation, which must
// independently pass embedded-error, Q, radial-potential, correction,
// turning-sign, and the same BL/KS local-null gates.  It never consults
// HDF5/source textures and never changes accepted endpoint state.
static inline bool rt_covariant_kerr_select_dense_state_v1(
    thread const KerrState& state0,
    thread const KerrState& state1,
    thread const KerrDeriv& deriv0,
    thread const KerrDeriv& deriv1,
    float hGeom,
    float f,
    float a,
    KerrRayConstants rayConstants,
    float carterQ,
    float embeddedTolerance,
    float nullTolerance,
    float nuObsHz,
    thread KerrState& selected,
    thread uint& selectedMethod,
    thread uint& failureReason,
    thread float4& failureDetails,
    thread RTCovariantDenseCandidateDiagnosticsV1& diagnostics,
    thread uint& executionMarker)
{
    selectedMethod = RTCovariantDenseMethodHermite;
    failureReason = RTCovariantSegmentFailureNone;
    failureDetails = float4(0.0);
    diagnostics = rt_covariant_dense_candidate_diagnostics_init_v1();
    executionMarker = RTCovariantDenseSelectorExecutionMarkerV1;

    if (!rt_covariant_kerr_dense_candidate_v1(
            state0, state1, deriv0, deriv1, hGeom, f, a,
            rayConstants, carterQ, RTCovariantDenseMethodHermite,
            embeddedTolerance, selected, diagnostics)) {
        failureReason = RTCovariantSegmentFailureDenseState;
        return false;
    }

    float4 qBL = float4(
        rayConstants.qT, selected.pr, selected.ptheta, rayConstants.qPhi
    );
    RTCovariantLocalStateV1 local;
    bool valid = rt_covariant_local_state_v1(
        selected.r, selected.theta, a, qBL, float3(0.0),
        rayConstants.qObs, nuObsHz, nullTolerance, local
    );
    if (!valid && local.status == RTCovariantProbeStatusInvalidCanonicalRay) {
        if (!rt_covariant_kerr_dense_candidate_v1(
                state0, state1, deriv0, deriv1, hGeom, f, a,
                rayConstants, carterQ,
                RTCovariantDenseMethodFractionalDP5,
                embeddedTolerance, selected, diagnostics)) {
            failureReason = RTCovariantSegmentFailureDenseCanonical;
            failureDetails = float4(
                f, local.scaledQNullBL, local.scaledQNullKS,
                trace_kerr_scaled_null_residual(state1, a, rayConstants)
            );
            return false;
        }
        selectedMethod = RTCovariantDenseMethodFractionalDP5;
        qBL = float4(
            rayConstants.qT, selected.pr, selected.ptheta,
            rayConstants.qPhi
        );
        valid = rt_covariant_local_state_v1(
            selected.r, selected.theta, a, qBL, float3(0.0),
            rayConstants.qObs, nuObsHz, nullTolerance, local
        );
    }
    if (!valid && local.status == RTCovariantProbeStatusInvalidCanonicalRay) {
        if (rt_covariant_kerr_dense_candidate_v1(
                state0, state1, deriv0, deriv1, hGeom, f, a,
                rayConstants, carterQ,
                RTCovariantDenseMethodCarterSeparated,
                embeddedTolerance, selected, diagnostics)) {
            selectedMethod = RTCovariantDenseMethodCarterSeparated;
            qBL = float4(
                rayConstants.qT, selected.pr, selected.ptheta,
                rayConstants.qPhi
            );
            valid = rt_covariant_local_state_v1(
                selected.r, selected.theta, a, qBL, float3(0.0),
                rayConstants.qObs, nuObsHz, nullTolerance, local
            );
        }
    }
    if (valid) return true;

    if (local.status == RTCovariantProbeStatusInvalidCanonicalRay) {
        failureReason = RTCovariantSegmentFailureDenseCanonical;
    } else if (local.status == RTCovariantProbeStatusInvalidGeometry) {
        failureReason = RTCovariantSegmentFailureDenseGeometry;
    } else {
        failureReason = 100u + local.status;
    }
    failureDetails = float4(
        f, local.scaledQNullBL, local.scaledQNullKS,
        trace_kerr_scaled_null_residual(state1, a, rayConstants)
    );
    return false;
}

static inline float rt_covariant_kerr_null_tolerance_v1(
    constant Params& P)
{
    return min(max(8.0 * P.kerrTol, 2.0e-5), 1.0e-3);
}

// L0 geodesic safety envelope, not an RT quadrature tolerance.  The signed
// production trajectory comparison against pinned SIM5 declares this
// binary32 Boyer-Lindquist cap before execution.  RT nodes remain subject to
// the separate, normally much tighter tolerance above.
static inline float trace_kerr_geodesic_scaled_null_cap_v1() {
    return 1.5e-3;
}

static inline bool volume_integrate_kerr_covariant_segment_v1(
    thread const KerrState& state0,
    thread const KerrState& state1,
    float a,
    KerrRayConstants rayConstants,
    float carterQ,
    float affineSegmentMeters,
    float3 obsDir,
    constant Params& P,
    constant GRMHDPhysicalUnitsV1& U,
    constant GRMHDNativeGridV1& N,
    texture3d<float, access::sample> diskVol0Tex,
    texture3d<float, access::sample> diskVol1Tex,
    thread VolumeAccum& A,
    thread uint& failureReason,
    thread float4& failureDetails)
{
    failureReason = RTCovariantSegmentFailureNone;
    // {fractional affine f, local BL null, local KS null, endpoint null}.
    failureDetails = float4(0.0);
    if (!rt_covariant_grmhd_config_valid_v1(P, U, N) ||
        !trace_kerr_state_finite(state0) ||
        !trace_kerr_state_finite(state1) ||
        !kerr_ray_constants_finite(rayConstants) ||
        !isfinite(carterQ) ||
        !(rayConstants.qObs > 0.0) || !isfinite(affineSegmentMeters) ||
        !(affineSegmentMeters > 0.0)) {
        failureReason = RTCovariantSegmentFailureInput;
        return false;
    }

    float rgMeters = 0.5 * P.rs;
    // The caller supplies affineSegmentMeters=hUsed*r_g for this exact pair
    // of accepted raw KerrState endpoints, so this recovers the integrator's
    // affine hUsed rather than a Euclidean endpoint distance.
    float hGeom = affineSegmentMeters / rgMeters;
    KerrDeriv deriv0;
    KerrDeriv deriv1;
    float endpointNull0 = 0.0;
    float endpointNull1 = 0.0;
    kerr_rhs_hamiltonian(state0, a, rayConstants, deriv0, endpointNull0);
    kerr_rhs_hamiltonian(state1, a, rayConstants, deriv1, endpointNull1);
    if (!(hGeom > 0.0) || !isfinite(hGeom) ||
        !isfinite(endpointNull0) || !isfinite(endpointNull1) ||
        !all(isfinite(float4(deriv0.t, deriv0.r, deriv0.theta, deriv0.phi))) ||
        !all(isfinite(float2(deriv0.pr, deriv0.ptheta))) ||
        !all(isfinite(float4(deriv1.t, deriv1.r, deriv1.theta, deriv1.phi))) ||
        !all(isfinite(float2(deriv1.pr, deriv1.ptheta)))) {
        failureReason = RTCovariantSegmentFailureEndpointRHS;
        return false;
    }
    float targetAffineMeters = max(0.005 * rgMeters, 1.0e-12);
    int n = clamp((int)ceil(affineSegmentMeters / targetAffineMeters), 1, 24);
    float dAffineMeters = affineSegmentMeters / float(n);
    if (!(dAffineMeters > 0.0) || !isfinite(dAffineMeters)) {
        failureReason = RTCovariantSegmentFailureInput;
        return false;
    }
    float rNormMin = P.diskVolumeRNormMin;
    float rNormMax = P.diskVolumeRNormMax;
    float zNormMax = P.diskVolumeZNormMax;
    float nullTolerance = rt_covariant_kerr_null_tolerance_v1(P);
    float denseErrorTolerance = max(P.kerrTol, 1.0e-6);
    if (!(nullTolerance > 0.0) || !isfinite(nullTolerance)) {
        failureReason = RTCovariantSegmentFailureInput;
        return false;
    }
    float3 obs = dot(obsDir, obsDir) > 1.0e-20
        ? normalize(obsDir) : float3(0.0, 0.0, 1.0);

    // Validate every dense canonical node before consulting texture support
    // or mutating the radiative accumulator.  This keeps geodesic refinement
    // independent of which HDF5 snapshot is mounted and makes a failed
    // preflight transactionally retryable by the caller.  A zero-velocity
    // normal observer is sufficient here: this pass owns geometry, the BL/KS
    // null contractions, and the local frame only.  Source four-velocity and
    // coefficients remain in the integration pass below.
    uint directDenseMask = 0u;
    uint invariantSeparatedDenseMask = 0u;
    uint invariantSeparatedDenseCount = 0u;
    float maxInvariantSeparatedCorrection = 0.0;
    for (int i = 0; i < 24; ++i) {
        if (i >= n) break;
        float f = (float(i) + 0.5) / float(n);
        KerrState sampleState;
        uint selectedMethod = RTCovariantDenseMethodHermite;
        uint selectionFailure = RTCovariantSegmentFailureNone;
        float4 selectionDetails = float4(0.0);
        RTCovariantDenseCandidateDiagnosticsV1 selectionDiagnostics;
        uint selectorMarker = 0u;
        if (!rt_covariant_kerr_select_dense_state_v1(
                state0, state1, deriv0, deriv1, hGeom, f, a,
                rayConstants, carterQ, denseErrorTolerance,
                nullTolerance, P.diskNuObsHz, sampleState,
                selectedMethod, selectionFailure, selectionDetails,
                selectionDiagnostics, selectorMarker)) {
            failureReason = selectionFailure;
            failureDetails = selectionDetails;
            return false;
        }
        if (selectorMarker != RTCovariantDenseSelectorExecutionMarkerV1) {
            failureReason = RTCovariantSegmentFailureDenseState;
            return false;
        }
        if (selectedMethod == RTCovariantDenseMethodCarterSeparated) {
            invariantSeparatedDenseMask |= (1u << uint(i));
            invariantSeparatedDenseCount += 1u;
            maxInvariantSeparatedCorrection = max(
                maxInvariantSeparatedCorrection,
                selectionDiagnostics.separatedCorrection
            );
        } else if (selectedMethod ==
                   RTCovariantDenseMethodFractionalDP5) {
            directDenseMask |= (1u << uint(i));
        }
    }
    A.invariantSeparatedDenseSamples += invariantSeparatedDenseCount;
    A.maxInvariantSeparatedCorrection = max(
        A.maxInvariantSeparatedCorrection,
        maxInvariantSeparatedCorrection
    );

    for (int i = 0; i < 24; ++i) {
        if (i >= n) break;
        float f = (float(i) + 0.5) / float(n);
        // Endpoint-RHS cubic Hermite dense output follows the accepted affine
        // geodesic instead of the off-shell straight chord between canonical
        // endpoint states.  Spherical BL r/theta drive the metric;
        // cylindrical R/z below remain texture coordinates only.  Raw,
        // unwrapped endpoint phi enters before post-step coordinate wrapping.
        KerrState sampleState;
        RTCovariantDenseCandidateDiagnosticsV1 candidateDiagnostics;
        uint denseBit = 1u << uint(i);
        uint denseMethod =
            (invariantSeparatedDenseMask & denseBit) != 0u
                ? RTCovariantDenseMethodCarterSeparated
                : ((directDenseMask & denseBit) != 0u
                    ? RTCovariantDenseMethodFractionalDP5
                    : RTCovariantDenseMethodHermite);
        if (!rt_covariant_kerr_dense_candidate_v1(
                state0, state1, deriv0, deriv1, hGeom, f, a,
                rayConstants, carterQ, denseMethod,
                denseErrorTolerance, sampleState, candidateDiagnostics)) {
            failureReason = RTCovariantSegmentFailureDenseState;
            return false;
        }
        float rM = sampleState.r;
        float theta = sampleState.theta;
        float phi = sampleState.phi;
        float pr = sampleState.pr;
        float ptheta = sampleState.ptheta;
        if (!isfinite(rM) || !isfinite(theta) || !isfinite(phi) ||
            !isfinite(pr) || !isfinite(ptheta)) {
            failureReason = RTCovariantSegmentFailureDenseState;
            return false;
        }
        float horizon = 1.0 + sqrt(max(0.0, 1.0 - a * a));
        if (!(rM > horizon) ||
            !(theta > 1.0e-5 && theta < M_PI - 1.0e-5)) {
            failureReason = RTCovariantSegmentFailureDenseGeometry;
            return false;
        }

        float sinTheta = sin(theta);
        float cosTheta = cos(theta);
        float sphericalRadiusMeters = rM * rgMeters;
        float cylindricalRadiusMeters = sphericalRadiusMeters * sinTheta;
        float zMeters = sphericalRadiusMeters * cosTheta;
        float rNorm = cylindricalRadiusMeters / P.rs;
        float zNorm = zMeters / P.rs;
        bool nativeRuntime = P.diskVolumeFormat == 2u;
        if (!nativeRuntime && !(rNorm >= rNormMin && rNorm <= rNormMax &&
              abs(zNorm) <= zNormMax)) {
            continue;
        }

        float rhoCode = 0.0;
        float thetae = 0.0;
        float3 betaCyl = float3(0.0);
        float3 bCyl = float3(0.0);
        float nativeBSquared = 0.0;
        GRMHDNativeClosedSampleV1 nativeSample;
        nativeSample.status = GRMHDNativeSampleInvalid;
        if (nativeRuntime) {
            uint nativeStatus = rt_covariant_native_harm_sample_v1(
                rM, theta, phi, N, diskVol0Tex, diskVol1Tex, nativeSample
            );
            if (nativeStatus == GRMHDNativeSampleOutsideSupport) continue;
            if (nativeStatus != GRMHDNativeSampleValid) {
                failureReason = RTCovariantSegmentFailurePrimitive;
                failureDetails = float4(
                    f, nativeSample.uNormResidual,
                    nativeSample.uDotBResidual, nativeSample.bFrameResidual
                );
                return false;
            }
            rhoCode = nativeSample.rhoCode;
            thetae = nativeSample.thetae;
            betaCyl = nativeSample.betaCyl;
            bCyl = nativeSample.bCyl;
            nativeBSquared = nativeSample.bSquared;
        } else {
            float4 vol0 = disk_sample_vol0(rNorm, phi, zNorm, P, diskVol0Tex);
            float4 vol1 = disk_sample_vol1(rNorm, phi, zNorm, P, diskVol1Tex);
            if (!all(isfinite(vol0)) || !all(isfinite(vol1))) {
                failureReason = RTCovariantSegmentFailureTexture;
                return false;
            }
            rhoCode = precise::exp(vol0.x);
            thetae = precise::exp(vol0.y);
            betaCyl = float3(vol0.z, vol0.w, vol1.x);
            bCyl = vol1.yzw;
            if (!(rhoCode > 0.0) || !(thetae > 0.0) ||
                !isfinite(rhoCode) || !isfinite(thetae)) {
                failureReason = RTCovariantSegmentFailurePrimitive;
                return false;
            }
        }
        float4 qBL = float4(rayConstants.qT, pr, ptheta,
                            rayConstants.qPhi);
        RTCovariantLocalStateV1 local;
        if (!rt_covariant_local_state_v1(
                rM, theta, a, qBL, betaCyl, rayConstants.qObs,
                P.diskNuObsHz, nullTolerance, local)) {
            failureReason = 100u + local.status;
            failureDetails = float4(
                f, local.scaledQNullBL, local.scaledQNullKS,
                trace_kerr_scaled_null_residual(state1, a, rayConstants)
            );
            return false;
        }
        if (nativeRuntime && !rt_covariant_bind_native_four_velocity_v1(
                local, nativeSample, rayConstants.qObs,
                P.diskNuObsHz)) {
            failureReason = RTCovariantSegmentFailurePrimitive;
            failureDetails = float4(
                f, nativeSample.uNormResidual,
                nativeSample.uDotBResidual, nativeSample.bFrameResidual
            );
            return false;
        }

        float sinPitch = 0.0;
        float bCodeMagnitude = 0.0;
        bool pitchValid = nativeRuntime
            ? rt_covariant_native_invariant_pitch_v1(
                local, nativeSample, sinPitch, bCodeMagnitude
            )
            : rt_covariant_comoving_pitch_v1(
                local, theta, bCyl, sinPitch, bCodeMagnitude
            );
        if (!pitchValid) {
            failureReason = RTCovariantSegmentFailurePitch;
            return false;
        }

        // Classify every valid local sample before evaluating radiation.  The
        // common evolved-snapshot comparator uses the standard magnetization
        // source cut sigma=b_mu b^mu/rho<=1.  The stored magnetic vector is
        // fluid-comoving, so its Euclidean orthonormal magnitude is b_mu b^mu
        // in code units.  Magnetization exclusion takes precedence over the
        // Dexter coefficient-domain exclusion, keeping the two ledgers
        // disjoint.  Neither cut changes rho, B, or Theta_e.
        float bCodeSquared = nativeRuntime
            ? nativeBSquared : bCodeMagnitude * bCodeMagnitude;
        float sigma = bCodeSquared / rhoCode;
        float dLComMeters = local.qFluid * dAffineMeters;
        float samplePathRs = dLComMeters / P.rs;
        if (!(bCodeSquared >= 0.0) || !isfinite(bCodeSquared) ||
            !(sigma >= 0.0) || !isfinite(sigma) ||
            !(dLComMeters > 0.0) || !isfinite(dLComMeters) ||
            !(samplePathRs > 0.0) || !isfinite(samplePathRs)) {
            failureReason = RTCovariantSegmentFailurePath;
            return false;
        }
        float accumulatedPathRs = A.pathRs + samplePathRs;
        if (!(accumulatedPathRs >= A.pathRs) ||
            !isfinite(accumulatedPathRs)) {
            failureReason = RTCovariantSegmentFailurePath;
            return false;
        }
        A.pathRs = accumulatedPathRs;
        A.maxSigmaProxy = max(A.maxSigmaProxy, sigma);
        if (sigma > RTCovariantGRMHDSigmaMaximumInclusiveV1) {
            A.magnetizationExcludedSamples += 1u;
            A.magnetizationExcludedPathRs += samplePathRs;
            if (!isfinite(A.magnetizationExcludedPathRs)) {
                failureReason = RTCovariantSegmentFailurePath;
                return false;
            }
            continue;
        }

        float neCm3 = rhoCode * U.scales1.x;
        float bGauss = bCodeMagnitude * U.scales0.w;
        if (!(neCm3 > 0.0) || !(bGauss >= 0.0) ||
            !isfinite(neCm3) || !isfinite(bGauss)) {
            failureReason = RTCovariantSegmentFailureCoefficient;
            return false;
        }
        float jCgsPerCm = 0.0;
        float alphaCgsPerCm = 0.0;
        uint coefficientFailureStage = 0u;
        uint coefficientStatus =
            disk_grmhd_thermal_synchrotron_dexter_i_cgs_v1(
                neCm3, bGauss, thetae, sinPitch, local.nuEmit,
                jCgsPerCm, alphaCgsPerCm, coefficientFailureStage);
        if (coefficientStatus ==
                RTCovariantThermalCoefficientDomainExcludedV1) {
            A.coefficientDomainExcludedSamples += 1u;
            A.coefficientDomainExcludedPathRs += samplePathRs;
            if (!isfinite(A.coefficientDomainExcludedPathRs)) {
                failureReason = RTCovariantSegmentFailurePath;
                return false;
            }
            continue;
        }
        if (coefficientStatus != RTCovariantThermalCoefficientEvaluatedV1) {
            failureReason = 200u + coefficientFailureStage;
            return false;
        }
        if (coefficientFailureStage >= 100u &&
            coefficientFailureStage <= 103u) {
            A.coefficientUnderflowTailSamples += 1u;
            A.coefficientUnderflowTailPathRs += samplePathRs;
            if (!isfinite(A.coefficientUnderflowTailPathRs)) {
                failureReason = RTCovariantSegmentFailurePath;
                return false;
            }
        }

        // The shared scalar step consumes meters.  Convert cgs per-centimeter
        // coefficients once here; A.I remains cgs I_nu at the observer.
        float jPerMeter = 100.0 * jCgsPerCm;
        float alphaPerMeter = 100.0 * alphaCgsPerCm;
        if (!isfinite(jPerMeter) || !isfinite(alphaPerMeter) ||
            !(jPerMeter >= 0.0) || !(alphaPerMeter >= 0.0) ||
            (jCgsPerCm > 0.0 && !(jPerMeter > 0.0)) ||
            (alphaCgsPerCm > 0.0 && !(alphaPerMeter > 0.0))) {
            failureReason = RTCovariantSegmentFailureCoefficientUnits;
            return false;
        }

        RTCovariantScalarStepV1 step;
        if (!rt_covariant_scalar_step_v1(
                jPerMeter, alphaPerMeter, local.g, local.qFluid,
                dAffineMeters, step)) {
            failureReason = RTCovariantSegmentFailureScalarStep;
            return false;
        }
        float intensityBefore = A.I;
        float tauBefore = A.tau;
        if (!rt_covariant_accumulate_foreground_v1(
                step, A.I, A.strictForegroundTransmission)) {
            failureReason = RTCovariantSegmentFailureForeground;
            return false;
        }
        float tauAfter = tauBefore + step.dTau;
        if (!isfinite(tauAfter) || tauAfter < tauBefore) {
            failureReason = RTCovariantSegmentFailureOpticalDepth;
            return false;
        }
        A.tau = tauAfter;

        float g2 = local.g * local.g;
        float jObsPerMeter = jPerMeter * g2;
        float alphaObsPerMeter = alphaPerMeter / local.g;
        float dLObsMeters = rayConstants.qObs * dAffineMeters;
        if (!isfinite(jObsPerMeter) || !isfinite(alphaObsPerMeter) ||
            !(jObsPerMeter >= 0.0) || !(alphaObsPerMeter >= 0.0) ||
            !(dLObsMeters > 0.0) || !isfinite(dLObsMeters)) {
            failureReason = RTCovariantSegmentFailureObserverTransfer;
            return false;
        }
        volume_accum_note_transfer(A, jObsPerMeter, alphaObsPerMeter,
                                   tauBefore, step.dTau,
                                   sphericalRadiusMeters,
                                   dLObsMeters, P);
        A.maxJ = max(A.maxJ, jObsPerMeter);
        A.maxAlpha = max(A.maxAlpha, alphaObsPerMeter);
        A.maxI = max(A.maxI, A.I);
        A.maxRho = max(A.maxRho, rhoCode);
        A.maxB2 = max(A.maxB2, bCodeMagnitude * bCodeMagnitude);
        A.maxThetae = max(A.maxThetae, thetae);
        A.maxSpeed = max(A.maxSpeed, sqrt(local.beta2));
        A.maxGamma = max(A.maxGamma, local.gammaFluid);
        float dI = A.I - intensityBefore;
        if (!isfinite(dI) || dI < 0.0) {
            failureReason = RTCovariantSegmentFailureIntensityIncrement;
            return false;
        }
        if (dI > 0.0) {
            float3 pos = conv(sphericalRadiusMeters, theta, phi);
            volume_accum_add_sample(
                A, dI, disk_grmhd_thetae_kelvin(thetae), local.g,
                sphericalRadiusMeters, betaCyl.x, 0.0, pos, obs
            );
        }
    }
    return true;
}

static inline bool trace_kerr_volume_ray(constant Params& P,
                                         ObserverStateV1 O,
                                         constant GRMHDPhysicalUnitsV1& U,
                                         constant GRMHDNativeGridV1& N,
                                         float3 dir,
                                         texture3d<float, access::sample> diskVol0Tex,
                                         texture3d<float, access::sample> diskVol1Tex,
                                         thread CollisionInfo& info)
{
    bool strictCovariant = FC_COVARIANT_GRMHD_RT != 0u;
    if (strictCovariant && !rt_covariant_grmhd_config_valid_v1(P, U, N)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        return false;
    }
    float massLen = 0.5 * P.rs;
    float a = clamp(P.spin, -0.999, 0.999);
    float escapeRadius = trace_outer_escape_radius_for_observer_m(
        P, O.eventBL.y * (0.5 * P.rs));
    float diskInner = disk_inner_radius_m(P);
    VolumeAccum volumeA;
    volume_accum_init(volumeA);
    float3 volumeObsDir = -normalize(dir);
    KerrState state;
    KerrRayConstants rayConstants;
    float horizonGeom = 0.0;
    if (!kerr_init_backward_hamiltonian(P.camPos, dir, a, P, O, state,
                                        rayConstants, horizonGeom)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        return false;
    }
    info.terminalStatus = RayTerminalStatusStepLimit;
    float carterQ = trace_kerr_carter_q(state, a, rayConstants);
    if (!isfinite(carterQ)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        return false;
    }

    float hStep = max(P.h, 1e-6);
    float hMin = max(min(P.h * 0.00125, 6.25e-6), 1e-8);
    float hMax = max(P.h * 2.0, hMin);
    float tol = max(P.kerrTol, 1e-6);
    int stepMul = max(P.kerrSubsteps, 1);
    int targetSteps = min(P.maxSteps * stepMul, 40000);
    int accepted = 0;
    int rejected = 0;
    int guard = 0;
    float affineSpanM = 0.0;
    float lastAttemptedH = hStep;
    float lastEmbeddedError = 0.0;
    float maxScaledNullResidual = trace_kerr_scaled_null_residual(state, a, rayConstants);
    // RT-COV-1b includes the launch-to-first-accepted-state interval.  The
    // macro-off legacy path intentionally keeps its historical omission.
    bool hasPrev = strictCovariant;
    float3 world0 = strictCovariant
        ? conv(max(state.r, 0.0) * massLen, state.theta, state.phi)
        : float3(0.0);
    float sourceEnclosureRadius = P.rs * length(float2(
        P.diskVolumeRNormMax, P.diskVolumeZNormMax
    ));
    uint firstVolumeFailureReason = RTCovariantSegmentFailureNone;
    float4 firstVolumeFailureDetails = float4(0.0);
#if defined(BH_ENABLE_RT_COVARIANT_FAILURE_WITNESS_V1) && (BH_ENABLE_RT_COVARIANT_FAILURE_WITNESS_V1)
    // Validation-only witness page.  It is compiled out of ordinary products
    // and never alters stepping, admission, or the radiative accumulator.
    KerrState firstVolumeFailureState0 = state;
    KerrState firstVolumeFailureState1 = state;
    float firstVolumeFailureHGeom = 0.0;
    bool firstVolumeFailureWitnessValid = false;
#endif

    int axisRescues = 0;
    while (accepted < targetSteps && guard < targetSteps * 12) {
        if (trace_kerr_certified_capture_excision(
                state, a, rayConstants, carterQ, horizonGeom,
                BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE, P)) {
            info.terminalStatus = RayTerminalStatusHorizonCapture;
            break;
        }
        guard += 1;
        float distH = max(state.r - horizonGeom, 0.0);
        float nearH = clamp(distH / 0.8, 0.0, 1.0);
#if defined(BH_KERR_SOURCE_FREE_HMAX_MUTATE_BASE_ONLY) && (BH_KERR_SOURCE_FREE_HMAX_MUTATE_BASE_ONLY)
        float certifiedHMax = hMax;
#else
        float certifiedHMax = trace_kerr_certified_source_free_hmax(
            state, a, rayConstants, carterQ, massLen,
            sourceEnclosureRadius, escapeRadius, hMax, tol
        );
#endif
        float hMaxLocal = max(
            hMin, certifiedHMax * mix(0.08, 1.0, nearH * nearH)
        );
        KerrState trial = state;
        float hUsed = hStep;
        float errNorm = 0.0;
        float nullResidual = 0.0;
        uint stepResult = trace_kerr_adaptive_step(
            state, a, rayConstants, hMin, hMaxLocal, tol,
            hStep, trial, hUsed, errNorm, nullResidual
        );
        lastAttemptedH = hUsed;
        lastEmbeddedError = errNorm;
        if (trace_kerr_state_finite(trial)) {
            maxScaledNullResidual = max(
                maxScaledNullResidual,
                trace_kerr_scaled_null_residual(trial, a, rayConstants)
            );
        }
        if (stepResult == RayTerminalStatusUnset) {
            rejected += 1;
            continue;
        }
        if (stepResult == RayTerminalStatusAdaptiveRejectLimit &&
            trace_kerr_axis_flyby_rescue(state, a, rayConstants, axisRescues)) {
            rejected += 1;
            hStep = 16.0 * hMin;
            continue;
        }
        if (stepResult != RayTerminalStatusDiskHit) {
            if (stepResult == RayTerminalStatusAdaptiveRejectLimit) rejected += 1;
            if (strictCovariant &&
                stepResult == RayTerminalStatusInvalidState &&
                trace_kerr_state_finite(trial)) {
                float rejectedEndpointNull = trace_kerr_scaled_null_residual(
                    trial, a, rayConstants
                );
                float geodesicNullCap =
                    trace_kerr_geodesic_scaled_null_cap_v1();
                if (isfinite(rejectedEndpointNull) &&
                    rejectedEndpointNull > geodesicNullCap) {
                    firstVolumeFailureReason =
                        RTCovariantSegmentFailureEndpointCanonical;
                    firstVolumeFailureDetails = float4(
                        1.0, trace_kerr_scaled_null_residual(
                            state, a, rayConstants),
                        rejectedEndpointNull, geodesicNullCap
                    );
                }
            }
            info.terminalStatus = stepResult;
            break;
        }

        uint trialHorizonStatus = trace_kerr_horizon_boundary_status(
            trial, a, rayConstants, carterQ, horizonGeom, P
        );
        if (trialHorizonStatus == RayTerminalStatusInvalidState) {
            if (hUsed > hMin * 1.01) {
                rejected += 1;
                hStep = max(hMin, 0.5 * hUsed);
                info.terminalStatus = RayTerminalStatusStepLimit;
                continue;
            }
            info.terminalStatus = RayTerminalStatusInvalidState;
            break;
        }

        // A strict radiative segment may only refine an interpolation defect
        // when both endpoints satisfy the shared L0 geodesic safety envelope.
        // The actual RT nodes retain their separate, tighter BL+KS tolerance
        // inside volume_integrate_kerr_covariant_segment_v1.
        float endpointNull0 = trace_kerr_scaled_null_residual(
            state, a, rayConstants
        );
        float endpointNull1 = trace_kerr_scaled_null_residual(
            trial, a, rayConstants
        );
        float geodesicEndpointNullCap =
            trace_kerr_geodesic_scaled_null_cap_v1();
        if (strictCovariant &&
            (!isfinite(endpointNull0) || !isfinite(endpointNull1) ||
             endpointNull0 > geodesicEndpointNullCap ||
             endpointNull1 > geodesicEndpointNullCap)) {
            if (hUsed > hMin * 1.01) {
                rejected += 1;
                hStep = max(hMin, 0.5 * hUsed);
                info.terminalStatus = RayTerminalStatusStepLimit;
                continue;
            }
            firstVolumeFailureReason =
                RTCovariantSegmentFailureEndpointCanonical;
            firstVolumeFailureDetails = float4(
                endpointNull1 >= endpointNull0 ? 1.0 : 0.0,
                endpointNull0, endpointNull1, geodesicEndpointNullCap
            );
            info.terminalStatus = RayTerminalStatusInvalidState;
            break;
        }

        {
            KerrState prevState = state;
            float rawRadiusMeters = max(trial.r, 0.0) * massLen;
            float3 rawWorldPos = conv(rawRadiusMeters, trial.theta, trial.phi);
            if (strictCovariant) {
                // Stage direction/CollisionInfo changes until the complete
                // source-independent dense preflight and radiative segment
                // succeed.  DenseCanonical is emitted before VolumeAccum is
                // touched, so this one failure class is transactionally safe
                // to retry without copying the large accumulator.
                float3 candidateObsDir = volumeObsDir;
                CollisionInfo candidateInfo = info;
                trace_update_volume_obs_dir(
                    world0, rawWorldPos, candidateObsDir, candidateInfo
                );
                uint volumeFailureReason = RTCovariantSegmentFailureNone;
                float4 volumeFailureDetails = float4(0.0);
                if (!volume_integrate_kerr_covariant_segment_v1(
                        prevState, trial, a, rayConstants, carterQ,
                        hUsed * massLen, candidateObsDir, P, U, N,
                        diskVol0Tex, diskVol1Tex, volumeA,
                        volumeFailureReason, volumeFailureDetails)) {
                    if (volumeFailureReason ==
                            RTCovariantSegmentFailureDenseCanonical &&
                        hUsed > hMin * 1.01) {
                        rejected += 1;
                        hStep = max(hMin, 0.5 * hUsed);
                        info.terminalStatus = RayTerminalStatusStepLimit;
                        continue;
                    }
                    firstVolumeFailureReason = volumeFailureReason;
                    firstVolumeFailureDetails = volumeFailureDetails;
#if defined(BH_ENABLE_RT_COVARIANT_FAILURE_WITNESS_V1) && (BH_ENABLE_RT_COVARIANT_FAILURE_WITNESS_V1)
                    if (volumeFailureReason ==
                            RTCovariantSegmentFailureDenseCanonical) {
                        firstVolumeFailureState0 = prevState;
                        firstVolumeFailureState1 = trial;
                        firstVolumeFailureHGeom = hUsed;
                        firstVolumeFailureWitnessValid = true;
                    }
#endif
                    info.terminalStatus = RayTerminalStatusInvalidState;
                    break;
                }
                volumeObsDir = candidateObsDir;
                info = candidateInfo;
            }

            state = trial;
            accepted += 1;
            affineSpanM += hUsed;
            maxScaledNullResidual = max(
                maxScaledNullResidual,
                trace_kerr_scaled_null_residual(state, a, rayConstants)
            );

            float thetaMin = 1e-4;
            // A ray that reaches the axis clamp passes over the pole: its
            // remaining azimuthal swing (dphi/dlambda ~ L_z / sin^2 theta) is
            // ~pi inside the clamp cap, so continue on the opposite meridian
            // instead of mirror-reflecting back along the incoming one.
            if (state.theta < thetaMin) {
                state.theta = thetaMin;
                state.ptheta = abs(state.ptheta);
                state.phi += M_PI;
            } else if (state.theta > M_PI - thetaMin) {
                state.theta = M_PI - thetaMin;
                state.ptheta = -abs(state.ptheta);
                state.phi += M_PI;
            }
            trace_kerr_project_null_if_drifting(state, a, rayConstants);

            state.phi = fmod(state.phi, 2.0 * M_PI);
            if (state.phi < 0.0) state.phi += 2.0 * M_PI;

            float radiusMeters = max(state.r, 0.0) * massLen;
            float3 worldPos = conv(radiusMeters, state.theta, state.phi);

            if (!strictCovariant && hasPrev) {
                trace_update_volume_obs_dir(world0, worldPos, volumeObsDir, info);
                volume_integrate_segment(world0, worldPos, volumeObsDir, diskInner, P, U, diskVol0Tex, diskVol1Tex, volumeA,
                                         float4(0.0), float4(0.0), rayConstants, prevState.pr, state.pr,
                                         prevState.t * massLen, state.t * massLen);
            }

            hasPrev = true;
            world0 = strictCovariant ? rawWorldPos : worldPos;

            uint horizonStatus = trace_kerr_horizon_boundary_status(
                state, a, rayConstants, carterQ, horizonGeom, P
            );
            if (horizonStatus != RayTerminalStatusUnset) {
                info.terminalStatus = horizonStatus;
                break;
            }
            if (!trace_kerr_state_finite(state)) {
                info.terminalStatus = RayTerminalStatusInvalidState;
                break;
            }
            uint outerStatus = trace_kerr_outer_boundary_status(
                state, a, rayConstants, massLen, escapeRadius
            );
            if (outerStatus != RayTerminalStatusUnset) {
                info.terminalStatus = outerStatus;
                break;
            }
        }
    }

    if (info.terminalStatus == RayTerminalStatusStepLimit &&
        accepted < targetSteps && guard >= targetSteps * 12) {
        info.terminalStatus = RayTerminalStatusAdaptiveRejectLimit;
    }
    trace_record_kerr_terminal_diagnostics(
        info, state, state.r * massLen, escapeRadius,
        accepted, rejected, affineSpanM, lastAttemptedH,
        lastEmbeddedError, maxScaledNullResidual, rayConstants, carterQ
    );
    trace_store_kerr_escape_sky_dir_v1(info, state, a, rayConstants);
    if (info.terminalStatus == RayTerminalStatusInvalidState &&
        firstVolumeFailureReason != RTCovariantSegmentFailureNone) {
        // Invalid rays are never composed as physical background samples.
        // Keep CollisionInfo64 stable while preserving the first failing
        // dense-state witness: direct.xyz={reason+f/2, BL null, KS null}; the
        // otherwise redundant normalized final radius carries endpoint null
        // because ct already records final BL r/M.
        info.direct_world.x = float(firstVolumeFailureReason) +
                              0.5 * clamp(firstVolumeFailureDetails.x, 0.0, 1.0);
#if defined(BH_ENABLE_RT_COVARIANT_FAILURE_WITNESS_V1) && (BH_ENABLE_RT_COVARIANT_FAILURE_WITNESS_V1)
        if (firstVolumeFailureReason ==
                RTCovariantSegmentFailureDenseCanonical &&
            firstVolumeFailureWitnessValid) {
            // CollisionInfo64 validation encoding, reason-7 only:
            //   ct,T,v_disk.xy       = state0 {r,theta,pr,ptheta}
            //   v_disk.zw,direct.yz  = state1 {r,theta,pr,ptheta}
            //   direct.w,noise       = conserved {q_t,q_phi}
            //   emit_r,emit_phi,z    = {hGeom,f,Carter Q}
            // direct.x retains reason+f/2, so the invalid terminal remains
            // self-identifying.  t/phi are cyclic and are not needed to
            // replay the local canonical contraction.
            info.ct = firstVolumeFailureState0.r;
            info.T = firstVolumeFailureState0.theta;
            info.v_disk = float4(
                firstVolumeFailureState0.pr,
                firstVolumeFailureState0.ptheta,
                firstVolumeFailureState1.r,
                firstVolumeFailureState1.theta
            );
            info.direct_world.y = firstVolumeFailureState1.pr;
            info.direct_world.z = firstVolumeFailureState1.ptheta;
            info.direct_world.w = rayConstants.qT;
            info.noise = rayConstants.qPhi;
            info.emit_r_norm = firstVolumeFailureHGeom;
            info.emit_phi = clamp(firstVolumeFailureDetails.x, 0.0, 1.0);
            info.emit_z_norm = carterQ;
        } else {
            info.direct_world.y = firstVolumeFailureDetails.y;
            info.direct_world.z = firstVolumeFailureDetails.z;
            info.emit_r_norm = firstVolumeFailureDetails.w;
        }
#else
        info.direct_world.y = firstVolumeFailureDetails.y;
        info.direct_world.z = firstVolumeFailureDetails.z;
        info.emit_r_norm = firstVolumeFailureDetails.w;
#endif
    }
    float impactRs = length(cross(P.camPos, dir)) / max(P.rs, 1e-6);
    bool physicalTerminal =
        info.terminalStatus == RayTerminalStatusHorizonCapture ||
        info.terminalStatus == RayTerminalStatusOuterEscape;
    return physicalTerminal && trace_commit_volume_hit(
        volumeA, true, diskInner, volumeObsDir,
        state.t * massLen, impactRs, P, info
    );
}

static inline bool disk_volume_mode_enabled_fc(constant Params& P) {
    if (P.diskVolumeMode == 0u) return false;
    if (FC_PHYSICS_MODE == 3u) return true;
    if (FC_PHYSICS_MODE == 2u) return true;
    if (FC_PHYSICS_MODE == 1u) {
        float tauCtrl = max(P.diskCloudOpticalDepth, 0.0) * max(P.diskVolumeTauScale, 0.0);
        return (tauCtrl > 1e-8);
    }
    return false;
}

static inline float volume_radial_edge_gate(float rNorm,
                                            float rNormMin,
                                            float rNormMax)
{
    float span = max(rNormMax - rNormMin, 1e-6);
    float innerWidth = max(0.50, 0.025 * span);
    float outerWidth = max(3.00, 0.14 * span);
    float inner = smoothstep(rNormMin, rNormMin + innerWidth, rNorm);
    float outer = 1.0 - smoothstep(rNormMax - outerWidth, rNormMax, rNorm);
    return clamp(inner * outer, 0.0, 1.0);
}

static inline void volume_integrate_segment(float3 p0,
                                            float3 p1,
                                            float3 obsDir,
                                            float diskInner,
                                            constant Params& P,
                                            constant GRMHDPhysicalUnitsV1& U,
                                            texture3d<float, access::sample> diskVol0Tex,
                                            texture3d<float, access::sample> diskVol1Tex,
                                            thread VolumeAccum& A,
                                            float4 rayV0,
                                            float4 rayV1,
                                            KerrRayConstants rayConstants,
                                            float pr0,
                                            float pr1,
                                            float ctSeg0,
                                            float ctSeg1)
{
    if (!disk_volume_mode_enabled_fc(P)) return;
    // A payload that claims calibration but violates the versioned basis
    // contract must never fall through to legacy code-unit scales.
    if (grmhd_physical_units_calibration_claimed(U) &&
        !grmhd_physical_units_calibrated(U)) return;
    // Optional photosphere shortcut for visible mode.
    // Keep it disabled by default so GRMHD uses volumetric RT integration.
    bool visibleSurfaceMode = (FC_PHYSICS_MODE == 3u &&
                               visible_mode_enabled_fc() &&
                               P.visiblePhotosphereRhoThreshold > 0.0);
    if (visibleSurfaceMode && A.surfaceHit != 0u) return;
    float3 seg = p1 - p0;
    float segLen = length(seg);
    if (!(segLen > 1e-9)) return;
    if (!(A.tau < 48.0)) return;

    float targetStep = max(0.18 * P.rs, 1e-6);
    int nMax = 6;
    bool thinImportedVolume = ((FC_PHYSICS_MODE == 3u) ||
                               (FC_PHYSICS_MODE == 2u &&
                                P.diskVolumeFormat == 0u &&
                                P.diskVolumeMode != 0u));
    if (thinImportedVolume) {
        // Thin GRMHD volumes are easy to miss with coarse segment sampling.
        // Tie step size to vertical extent so visible-surface / scalar-RT both remain stable.
        // The precision dngr-volume bridge uses the same finite photospheric
        // geometry, so it needs the same sampling density to preserve structure.
        float zScale = max(P.diskVolumeZNormMax * P.rs, 0.01 * P.rs);
        float thinStep = max(0.12 * zScale, 0.005 * P.rs);
        targetStep = min(targetStep, thinStep);
        nMax = 24;
    }
    int n = clamp((int)ceil(segLen / targetStep), 1, nMax);
    float ds = segLen / float(max(n, 1));
    float dsCoordinateRg = ds / max(0.5 * P.rs, 1e-20);
    float dsGRMHDPhysicalM = grmhd_segment_length_m(dsCoordinateRg, ds, U);
    float3 obs = (dot(obsDir, obsDir) > 1e-20) ? normalize(obsDir) : float3(0.0, 0.0, 1.0);
    float tauScaleLegacy = volume_legacy_tau_scale(P);
    float rhoThreshold = max(P.visiblePhotosphereRhoThreshold, 0.0);
    bool havePrevVisibleSample = false;
    float prevRho = 0.0;
    float prevT = 0.0;
    float3 prevPos = float3(0.0);
    bool havePrevVolumeSample = false;
    float prevRhoVolume = 0.0;
    float prevThetaeVolume = 0.0;
    float prevBVolume = 0.0;

    for (int i = 0; i < 24; ++i) {
        if (i >= n) break;
        float t = (float(i) + 0.5) / float(max(n, 1));
        float3 pos = p0 + seg * t;
        float r = length(pos.xy);
        if (!(r > P.rs * 1.0001 && r < P.re * 1.25)) continue;

        float phi = atan2(pos.y, pos.x);
        float rNorm = r / max(P.rs, 1e-6);
        float zNorm = pos.z / max(P.rs, 1e-6);
        float rNormMin = max(P.diskVolumeRNormMin, 0.2);
        float rNormMax = max(P.diskVolumeRNormMax, rNormMin + 1e-6);
        float zNormMax = max(P.diskVolumeZNormMax, 1e-6);
        if (!(rNorm >= rNormMin && rNorm <= rNormMax && abs(zNorm) <= zNormMax)) {
            continue;
        }
        float verticalEdgeGate = volume_vertical_edge_gate(zNorm, zNormMax);
        if (!(verticalEdgeGate > 1e-5)) continue;
        // Finite imported volumes are cropped for memory/performance. Fade the
        // transport coefficients at the crop boundary so the selected rMax does
        // not appear as a hard geometric sheet in the final image. This does not
        // change the sampled GRMHD state; it only apodizes the rendering domain.
        float radialEdgeGate = volume_radial_edge_gate(rNorm, rNormMin, rNormMax);
        if (!(radialEdgeGate > 1e-5)) continue;

        if (FC_PHYSICS_MODE == 1u) {
            if (volume_integrate_thick_sample(
                pos, obs, r, phi, t, diskInner, verticalEdgeGate * radialEdgeGate, ds, tauScaleLegacy,
                P, rayV0, rayV1, rayConstants, pr0, pr1, A
            )) break;
            continue;
        }

        // Choke-point #3: explicit mode-3 GRMHD emissivity routing.
        if (FC_PHYSICS_MODE == 3u && P.diskVolumeFormat == 1u) {
            float4 vol0 = disk_sample_vol0(rNorm, phi, zNorm, P, diskVol0Tex);
            float4 vol1 = disk_sample_vol1(rNorm, phi, zNorm, P, diskVol1Tex);

            float rho = exp(clamp(vol0.x, -40.0, 40.0));
            float thetae = exp(clamp(vol0.y, -30.0, 20.0));
            float vR = vol0.z;
            float vPhi = vol0.w;
            float vZ = vol1.x;
            float3 bVec = float3(vol1.y, vol1.z, vol1.w);

            disk_grmhd_accum_diagnostics(rho, thetae, bVec, vR, vPhi, vZ, P, A);

            if (visibleSurfaceMode) {
                if (volume_commit_grmhd_visible_surface_hit(
                    pos, obs, r, phi, zNorm, t, rNormMin, rNormMax, rhoThreshold, rho, vR,
                    rayConstants, pr0, pr1,
                    P, diskVol0Tex, diskVol1Tex,
                    A, havePrevVisibleSample, prevRho, prevT, prevPos
                )) return;
            }

            if (!(rho > 1e-24) || !(thetae > 1e-5)) continue;
            A.pathRs += ds / max(P.rs, 1e-6);
            float texLocal = 0.5;
            float texStrength = clamp(P.diskPrecisionTexture, 0.0, 1.0);
            if (texStrength > 1e-5 && havePrevVolumeSample) {
                float bNow = max(length(bVec), 1e-30);
                float logRhoStep = log(clamp(rho / max(prevRhoVolume, 1e-30), 1e-4, 1e4));
                float logThetaeStep = log(clamp(thetae / max(prevThetaeVolume, 1e-30), 1e-4, 1e4));
                float logBStep = log(clamp(bNow / max(prevBVolume, 1e-30), 1e-4, 1e4));
                float texArg = 0.60 * logRhoStep + 0.28 * logThetaeStep + 0.12 * logBStep;
                texLocal = 0.5 + 0.5 * tanh(texArg);
            }
            // Data-driven unresolved contrast: optically thick thermal RT tends to wash out
            // density structure because j/alpha -> B_nu(T). Use only local GRMHD field
            // gradients, not random/image-space noise, and keep the correction bounded.
            float flowContrast = 1.0;
            if (texStrength > 1e-5) {
                flowContrast = clamp(exp(texStrength * 0.20 * (2.0 * texLocal - 1.0)), 0.84, 1.22);
            }
            float dataFlowMod = 1.0;
            float dataFlowResidualLog = 0.0;
            float dataFlowResidualAmp = 0.0;
            if (texStrength > 1e-5 && P.visibleTeffModel == 3u && FC_VISIBLE_EMISSION_MODE == 0u) {
                // Preserve actual GRMHD azimuthal structure in the thermal visible
                // branch. Use fixed-(r,z) phi residuals rather than r/z high-pass
                // terms: r/z differencing turns smooth axisymmetric stratification
                // into screen-visible rings, while phi residuals represent genuine
                // non-axisymmetric flow structure when the snapshot contains it.
                float dPhi = max(6.28318530718 / max(float(P.diskVolumePhi), 1.0), 0.012);
                float4 vol0PP = disk_sample_vol0(rNorm, phi + dPhi, zNorm, P, diskVol0Tex);
                float4 vol0PM = disk_sample_vol0(rNorm, phi - dPhi, zNorm, P, diskVol0Tex);
                float4 vol1PP = disk_sample_vol1(rNorm, phi + dPhi, zNorm, P, diskVol1Tex);
                float4 vol1PM = disk_sample_vol1(rNorm, phi - dPhi, zNorm, P, diskVol1Tex);
                float4 vol0Opp = disk_sample_vol0(rNorm, phi + 3.14159265359, zNorm, P, diskVol0Tex);
                float4 vol1Opp = disk_sample_vol1(rNorm, phi + 3.14159265359, zNorm, P, diskVol1Tex);
                float logRhoLocalMean = 0.5 * (vol0PP.x + vol0PM.x);
                float logThetaLocalMean = 0.5 * (vol0PP.y + vol0PM.y);
                float logRhoResidual = vol0.x - logRhoLocalMean;
                float logThetaResidual = vol0.y - logThetaLocalMean;
                float logB = log(max(length(bVec), 1e-30));
                float logBPP = log(max(length(float3(vol1PP.y, vol1PP.z, vol1PP.w)), 1e-30));
                float logBPM = log(max(length(float3(vol1PM.y, vol1PM.z, vol1PM.w)), 1e-30));
                float logBLocalMean = 0.5 * (logBPP + logBPM);
                float logBResidual = logB - logBLocalMean;
                float logBOpp = log(max(length(float3(vol1Opp.y, vol1Opp.z, vol1Opp.w)), 1e-30));
                float logRhoAz = vol0.x - vol0Opp.x;
                float logThetaAz = vol0.y - vol0Opp.y;
                float logBAz = logB - logBOpp;
                float localResidual = 0.46 * logRhoResidual + 0.18 * logThetaResidual + 0.36 * logBResidual;
                float azResidual = 0.42 * logRhoAz + 0.18 * logThetaAz + 0.40 * logBAz;
                float residual = clamp(0.86 * localResidual + 0.14 * azResidual, -2.0, 2.0);
	                dataFlowResidualLog = residual;
	                dataFlowResidualAmp = abs(residual);
	                dataFlowMod = clamp(exp(texStrength * 1.05 * residual), 0.28, 3.40);
            }
	            A.maxFlowResidual = max(A.maxFlowResidual, dataFlowResidualAmp);
            float g = disk_grmhd_approx_gfactor(r, phi, obs, vR, vPhi, vZ,
                                                rayConstants, P);
            if (!(g > 0.0) || !isfinite(g)) {
                // Invalid transfer state is rejected. A unit redshift fallback
                // would silently turn broken GRMHD kinematics into bright data.
                continue;
            }

            // Visible GRMHD: integrate three CIE-fit wavelength anchors directly in the
            // RT loop instead of post-colorizing a single I_nu channel. The anchors are
            // optimized for blackbody chromaticity reconstruction with spectrum_visible.metal's
            // CIE approximation; exposure absorbs the small luminance scale error.
            bool useVisibleMultispectral = (visible_mode_enabled_fc() && !visibleSurfaceMode);
            float dI = 0.0;
            if (useVisibleMultispectral) {
                const float3 lamNm = float3(650.0, 520.0, 425.0);
                bool expressiveVisible = ((P.visiblePad0 & 1u) != 0u);
                float3 iPrevNu = A.IVisNu;
                float3 qPrevNu = A.QVisNu;
                float3 uPrevNu = A.UVisNu;
                float3 vPrevNu = A.VVisNu;
                float maxJObs = 0.0;
                bool polarized = (P.diskPolarizedRT != 0u);
                bool tauSurfaceVisible = (!expressiveVisible &&
                                          !polarized &&
                                          FC_VISIBLE_EMISSION_MODE == 0u &&
                                          P.visibleThermalTransferMode == 1u &&
                                          P.visiblePhotosphereRhoThreshold <= 0.0);
                // Use direct visible-band quadrature for all non-expressive GRMHD
                // visible models. The old synchrotron path used only three
                // anchors, which was adequate for scalar diagnostics but muted
                // physically meaningful spectral curvature.
                bool cieQuadratureVisible = (!tauSurfaceVisible &&
                                             !expressiveVisible &&
                                             !polarized &&
                                             P.visiblePhotosphereRhoThreshold <= 0.0);
                if (cieQuadratureVisible) {
                    A.visibleSpectrumMode = 1u;
                }

                float invR = 1.0 / max(r, 1e-8);
                float3 eR = float3(pos.x * invR, pos.y * invR, 0.0);
                float3 ePhi = float3(-eR.y, eR.x, 0.0);
                float3 eZ = float3(0.0, 0.0, 1.0);
                float3 bCart = bVec.x * eR + bVec.y * ePhi + bVec.z * eZ;
                float bMag = max(length(bCart), 1e-20);
                float bPar = dot(bCart, obs);
                float3 bProj = bCart - bPar * obs;
                float bProjMag = max(length(bProj), 1e-20);

                float3 refAxis = (abs(obs.z) < 0.95) ? float3(0.0, 0.0, 1.0) : float3(1.0, 0.0, 0.0);
                float3 skyE1 = normalize(cross(obs, refAxis));
                float3 skyE2 = normalize(cross(obs, skyE1));
                float psi = 0.0;
                if (bProjMag > 1e-18) {
                    psi = atan2(dot(bProj, skyE2), dot(bProj, skyE1));
                }
                float sinPitch = sqrt(max(1.0 - (bPar / bMag) * (bPar / bMag), 0.0));
                float aniso = mix(1.0, 0.25 + 0.75 * sinPitch, polarized ? 1.0 : 0.0);
                float p0 = clamp(P.diskPolarizationFrac, 0.0, 0.9) * sinPitch;
                float cos2psi = cos(2.0 * psi);
                float sin2psi = sin(2.0 * psi);
                float nuObsRef = max(P.diskNuObsHz, 1e6);
                float nuComovRef = max(nuObsRef / max(g, 1e-8), 1e3);
                float jComRef = 0.0;
                float aComRef = 0.0;
                float thermalThinWeight = disk_grmhd_visible_photosphere_weight(r, zNorm, P);
                float thermalEmissionWeight = disk_grmhd_weight_power(thermalThinWeight, P.thinWeightPowerEmission);
                float thermalAbsorptionWeight = disk_grmhd_weight_power(thermalThinWeight, P.thinWeightPowerAbsorption);
                float coronaLayerWeight = disk_grmhd_weight_power(
                    disk_grmhd_visible_corona_weight(r, zNorm, P),
                    P.coronaWeightPower
                ) * disk_grmhd_visible_corona_radial_weight(r, P);
                thermalEmissionWeight *= radialEdgeGate;
                thermalAbsorptionWeight *= radialEdgeGate;
                coronaLayerWeight *= radialEdgeGate;
                float visibleAlpha = clamp(P.visibleEmissionAlpha, 0.0, 4.0);
                float dIRef = 0.0;
                if (expressiveVisible) {
                    // Expressive visible mode:
                    // derive RGB-band I_nu from a physically-traced reference I_nu at nu_obs,
                    // then map to visible via a spectral slope instead of forcing synthetic hits.
                    disk_grmhd_synch_coeffs(rho, thetae, bVec, nuComovRef, P, jComRef, aComRef);
                    float aCoolRef = max(P.diskGrmhdAbsorptionScale, 0.0)
                                   * disk_cool_absorber_alpha(rho, thetae, bVec, nuComovRef, P, U);
                    jComRef *= radialEdgeGate;
                    aComRef = (aComRef + aCoolRef) * radialEdgeGate;

                    float jObsRef = (jComRef * g * g) * aniso;
                    float aObsRef = aComRef / max(g, 1e-8);
                    float iPrevRef = A.I;
                    if (aObsRef > 1e-12) {
                        float dTauRef = min(aObsRef * dsGRMHDPhysicalM, 40.0);
                        float tauBeforeRef = A.tau;
                        volume_accum_note_transfer(A, jObsRef, aObsRef, tauBeforeRef, dTauRef, r, dsGRMHDPhysicalM, P);
                        float transRef = exp(-dTauRef);
                        float srcRef = jObsRef / max(aObsRef, 1e-30);
                        A.I = iPrevRef * transRef + srcRef * (1.0 - transRef);
                        A.tau += dTauRef;
                    } else {
                        volume_accum_note_transfer(A, jObsRef, aObsRef, 0.0, 0.0, r, dsGRMHDPhysicalM, P);
                        A.I = iPrevRef + jObsRef * dsGRMHDPhysicalM;
                    }
                    dIRef = max(A.I - iPrevRef, 0.0);
                    maxJObs = max(maxJObs, jObsRef);
                }

                uint spectralBandCount = cieQuadratureVisible ? 9u : 3u;
                float dYVis = 0.0;
#pragma clang loop unroll(disable)
                for (uint k = 0u; k < spectralBandCount; ++k) {
                    if (tauSurfaceVisible && ((A.tauSurfaceMask & (1u << k)) != 0u)) {
                        continue;
                    }
                    float lamNmK = cieQuadratureVisible ? volume_visible_band_lambda_nm(k) : lamNm[k];
                    float lamMK = lamNmK * 1e-9;
                    float nuObs = P.c / max(lamMK, 1e-30);
                    float jCom = 0.0;
                    float aCom = 0.0;
                    float jThermalEff = 0.0;
                    float jThermalBodyEff = 0.0;
                    float jThinEff = 0.0;
                    float jThermalCloudEff = 0.0;
                    float jThermalCoronaEff = 0.0;
                    float jThermalSmoothEff = 0.0;
                    float smoothBodyLayerGate = 1.0;
                    float bodyProxy = 0.0;
                    float nuComov = max(nuObs / max(g, 1e-8), 1e3);
                    if (expressiveVisible) {
                        float ratio = max(nuObs / max(nuObsRef, 1e6), 1e-8);
                        jCom = jComRef * pow(ratio, -visibleAlpha);
                        aCom = aComRef;
                        jThinEff = jCom;
                    } else {
                        GrmhdRtComponents comps = disk_visible_rt_components(
                            r, rho, thetae, bVec, vR, vPhi, vZ,
                            nuComov, P, U
                        );
                        jCom = comps.jTotal;
                        aCom = comps.aTotal;
                        jThermalEff = comps.jThermal;
                        jThinEff = comps.jThin;
                        A.maxEpsAbs = max(A.maxEpsAbs, comps.epsAbs);
                        A.maxABase = max(A.maxABase, comps.aBase);
                        A.maxACool = max(A.maxACool, comps.aCool);
                        A.maxJThermal = max(A.maxJThermal, comps.jThermal);
                        A.maxJThin = max(A.maxJThin, comps.jThin);
                        A.maxThinWeight = max(A.maxThinWeight, thermalThinWeight);
                        A.maxCoronaWeight = max(A.maxCoronaWeight, coronaLayerWeight);
                        if (k == 0u) {
                            A.intJThermal += max(comps.jThermal, 0.0) * dsGRMHDPhysicalM;
                            A.intJThin += max(comps.jThin, 0.0) * dsGRMHDPhysicalM;
                            A.intAlphaThermalPre += max(comps.aBase + comps.aCool, 0.0) * dsGRMHDPhysicalM;
                        }
                        A.maxSourceThermal = max(A.maxSourceThermal, comps.sourceThermal);
                        A.maxSourceThin = max(A.maxSourceThin, comps.sourceThin);
                        if (FC_VISIBLE_EMISSION_MODE == 2u) {
                            // Hybrid GRMHD visible transport:
                            // keep the optically thick thermal photosphere, but
                            // do not let its smooth j/alpha source function erase
                            // the magnetized optically thin branch. visibleSynchScale
                            // is already the explicit calibration knob for that
                            // non-thermal diagnostic tail, so use it only to shift
                            // branch weights, not to paint image-space texture.
                            float tailMix = smoothstep(8.0, 80.0, max(P.visibleSynchScale, 0.0));
                            float thermalWeight = mix(1.0, 0.58, tailMix);
                            float thinWeight = mix(1.0, 2.65, tailMix);
                            float thermalOpacityWeight = mix(1.0, 0.70, tailMix);
                            float opacityContrast = mix(1.0, flowContrast, 0.35);
                            jThermalEff = comps.jThermal * thermalEmissionWeight * thermalWeight;
                            jThinEff = comps.jThin * flowContrast * thinWeight * coronaLayerWeight;
                            jCom = jThermalEff + jThinEff;
                            float aBaseEff = comps.aBase * thermalAbsorptionWeight * opacityContrast * thermalOpacityWeight;
                            float aCoolEff = comps.aCool * thermalAbsorptionWeight;
                            aCom = aBaseEff
                                 + aCoolEff
                                 + comps.aThin * coronaLayerWeight;
                            if (k == 0u) {
                                A.intJThermalWeighted += max(jThermalEff, 0.0) * dsGRMHDPhysicalM;
                                A.intAlphaThermalPost += max(aBaseEff + aCoolEff, 0.0) * dsGRMHDPhysicalM;
                            }
	                        } else {
	                            if (FC_VISIBLE_EMISSION_MODE == 0u) {
	                                float cloudOpacityMod = disk_grmhd_thermal_cloud_opacity_mod(rho, thetae, bVec, P);
	                                float cloudSourceMod = 1.0;
	                                float thermalFillingMod = 1.0;
	                                float emissionFilamentMod = 1.0;
	                                float flowTextureStrength = texStrength;
	                                float radialThermalWeight = disk_grmhd_visible_thermal_radial_weight(r, P) * radialEdgeGate;
	                                GrmhdDiagnosticState residualState = disk_grmhd_diagnostic_state(rho, thetae, bVec, vR, vPhi, vZ, P);
	                                float residualRNorm = max(r / max(P.rs, 1e-6), 1.0);
		                                float residualThetaRef = disk_grmhd_thetae_reference(P);
	                                float residualThetaRatio = clamp(max(thetae, 1e-12) / residualThetaRef, 1.0e-4, 1.0e4);
	                                float3 residualBEff = bVec * max(P.diskGrmhdBScale, 0.0);
	                                float residualPressure = max(residualState.rhoEff * max(thetae, 1e-12), 1e-30);
	                                float residualB2 = max(residualState.b2Eff, 0.0);
	                                float residualStressRaw = max(-residualBEff.x * residualBEff.y, 0.0)
	                                                        + 0.22 * abs(residualBEff.x * residualBEff.y);
	                                float residualStressRatio = clamp(
	                                    residualStressRaw / max(residualPressure + 0.08 * residualB2, 1e-30),
	                                    1.0e-7,
	                                    1.0e7
	                                );
	                                float residualHotGate = smoothstep(0.22, 4.8, residualThetaRatio);
	                                float residualStressGate = smoothstep(1.0e-5, 0.48, residualStressRatio);
	                                float residualMagGate = smoothstep(2.0e-5, 0.55, clamp(residualState.betaInvProxy, 0.0, 1.0e8));
	                                float residualDynamicGate = clamp(0.50 + 0.50 * max(residualStressGate, residualMagGate), 0.0, 1.0);
	                                float residualRadialGate = 1.0 / (1.0 + pow(max(residualRNorm / 58.0, 0.0), 1.55));
	                                // Suppress high-pass residuals in locally thermalized slabs. The residual still
	                                // drives hot/stressed optically-thin thermal cloud emission, but coarse dense cells
	                                // no longer stamp ring-like boundaries into every lensed image order.
	                                float residualTauRaw = max(comps.aBase * thermalAbsorptionWeight * radialThermalWeight * dsGRMHDPhysicalM * 0.010, 0.0);
	                                float residualThermalizedDamp = rsqrt(1.0 + 0.35 * min(residualTauRaw, 12.0));
	                                float residualRtGate = clamp(
	                                    (0.45 + 0.55 * residualHotGate)
	                                    * residualDynamicGate
	                                    * residualRadialGate
	                                    * residualThermalizedDamp,
	                                    0.38,
	                                    1.0
	                                );
	                                float gatedDataFlowMod = mix(1.0, dataFlowMod, residualRtGate);
	                                if (flowTextureStrength > 1e-5) {
	                                    // Data-space subgrid closure: use only the
		                                    // local fixed-(r,z) azimuthal GRMHD residual computed above.
	                                    // Positive residuals are compressed/hotter
	                                    // cells; negative residuals are underdense
	                                    // gaps. No periodic or image-space texture is
	                                    // introduced here.
	                                    float localFieldGate = 0.35 + 0.65 * smoothstep(0.0, 0.9, abs(bVec.x) + abs(bVec.y));
	                                    float residualAmp = smoothstep(0.035, 0.90, dataFlowResidualAmp);
	                                    float residual = clamp(dataFlowResidualLog, -1.05, 2.5);
	                                    float sourceResidual = flowTextureStrength * residualRtGate * localFieldGate * residualAmp * residual;
		                                    cloudOpacityMod *= clamp(exp(0.08 * sourceResidual), 0.86, 1.30);
		                                    emissionFilamentMod = clamp(exp(0.48 * sourceResidual), 0.66, 2.55);
		                                    // Compression/reconnection-like heating proxy.
		                                    // This changes the local thermal source
		                                    // function, so structure can survive even when
		                                    // the volume is locally optically thick.
			                                    cloudSourceMod = clamp(exp(0.48 * sourceResidual), 0.62, 2.35);
				                                    thermalFillingMod = clamp(exp(0.48 * sourceResidual), 0.60, 2.75);
			                                }
		                                cloudSourceMod *= clamp(pow(gatedDataFlowMod, 0.72), 0.34, 3.05);
		                                thermalFillingMod *= clamp(pow(gatedDataFlowMod, 0.82), 0.28, 3.20);
		                                emissionFilamentMod *= clamp(pow(gatedDataFlowMod, 0.52), 0.46, 2.45);
	                                float emissiveOpacityMod = mix(1.0, cloudOpacityMod, 0.62);
	                                float absorptionOpacityMod = mix(1.0, cloudOpacityMod, 0.16);
	                                float aBaseEmit = comps.aBase
	                                     * thermalAbsorptionWeight
	                                     * emissiveOpacityMod
	                                     * radialThermalWeight;
	                                float aBaseEff = comps.aBase
                                     * thermalAbsorptionWeight
                                     * absorptionOpacityMod
                                     * radialThermalWeight;
                                float aCoolEff = comps.aCool
                                     * thermalAbsorptionWeight
                                     * radialThermalWeight;
                                // Temperature-flow mode: thermal density changes
                                // should change optical depth and local emissive
                                // weight, not create a separate cold occluder.
                                // Keep j/alpha tied to the same source function
                                // so hot, thick GRMHD gas emits rather than
                                // blacking out the image.
                                float flowOpacity = mix(1.0, flowContrast, 0.18);
                                // Visible thermal-flow mode treats the public
                                // GRMHD dump as a hot emitting volume, not a
                                // calibrated LTE photosphere. Only a small
                                // fraction of the code-unit thermal coefficient
                                // is allowed to extinguish the ray; emission
                                // remains tied to local rho/theta_e/B heating
                                // below. This is an escape-probability closure
                                // for unresolved clumpy gas, preventing the
                                // foreground disk plane from becoming a cold
                                // black slab when cool absorption is disabled.
                                float rawThermalAlpha = (aBaseEff + aCoolEff) * flowOpacity;
                                float thermalEscape = 0.010;
                                aCom = rawThermalAlpha * thermalEscape;
                                float sourceThermal = comps.sourceThermal * cloudSourceMod;
                                float jThermalBaseRef = max(P.diskGrmhdEmissionScale, 0.0)
                                     * aBaseEmit
                                     * sourceThermal
                                     * thermalEmissionWeight
                                     * mix(1.0, flowContrast, 0.45);
                                float jThermalContinuum = jThermalBaseRef
                                     * thermalFillingMod
                                     * emissionFilamentMod;
                                float jCloudThin = disk_grmhd_thermal_thin_cloud_emissivity(
                                    r, zNorm, rho, thetae, bVec, sourceThermal, jThermalBaseRef,
                                    gatedDataFlowMod, dataFlowResidualAmp, P
                                );
                                float cloudPatternMod = 1.0;
	                                if (flowTextureStrength > 1e-5) {
	                                    // High-pass GRMHD residual/stress modulation for the
	                                    // optically-thin thermal cloud term. The smooth
	                                    // continuum stays broad, while this branch carries
	                                    // unresolved flow inhomogeneity into RT radiance.
		                                    cloudPatternMod = clamp(pow(max(gatedDataFlowMod, 1e-6), 1.72)
			                                                          * pow(max(emissionFilamentMod, 1e-6), 2.95)
			                                                          * pow(max(thermalFillingMod, 1e-6), 1.35),
			                                                          0.018, 8.40);
		                                }
                                jThermalCloudEff = max(jCloudThin * cloudPatternMod, 0.0);
                                bool plasmaBodySkinMode = (FC_GRMHD_WEIGHT_MODE == 4u);
                                bool positivePlasmaMode = (FC_GRMHD_WEIGHT_MODE == 5u);
	                                bool hotSkinMode = (FC_GRMHD_WEIGHT_MODE >= 6u && FC_GRMHD_WEIGHT_MODE <= 9u);
	                                bool hotSkinCoronaMode = (FC_GRMHD_WEIGHT_MODE == 9u);
	                                bool hybridVisibleDiskMode = (FC_GRMHD_WEIGHT_MODE >= 10u && FC_GRMHD_WEIGHT_MODE <= 13u);
	                                bool hybridVisibleCoronaMode = (FC_GRMHD_WEIGHT_MODE == 13u);
	                                bool referenceSkinMode = (FC_GRMHD_WEIGHT_MODE == 14u || FC_GRMHD_WEIGHT_MODE == 15u);
	                                bool referenceSkinCoronaMode = (FC_GRMHD_WEIGHT_MODE == 15u);
	                                bool analyticBodySkinMode = hybridVisibleDiskMode || referenceSkinMode;
	                                if (analyticBodySkinMode) {
                                    // The hybrid body is a visible photosphere
                                    // experiment, not a full thick RIAF occluder.
                                    // Keep GRMHD absorption as a weak screen so it
                                    // can attenuate skin/corona without blackening
                                    // the analytic luminous disk body.
                                    aCom *= 0.45;
                                }
                                // Reduce only the smooth continuum fraction. The
                                // cloud branch still uses the same local thermal
                                // source spectrum, but carries GRMHD pressure/stress
                                // contrast as emissivity before RT.
		                                // Keep the smooth LTE-like continuum as a
		                                // radiance floor only. Evolved GRMHD flow
		                                // morphology should enter through the
		                                // residual/stress-selected cloud branch,
		                                // not through image-space compositing.
		                                //
		                                // The smooth branch is therefore weighted by
		                                // bounded local state gates rather than a
		                                // single global floor. This keeps the
		                                // continuum strongest in dense, thermalized,
		                                // low-residual, weakly magnetized disk slabs,
		                                // while allowing structured thermal-cloud
		                                // emission to dominate in turbulent or coronal
		                                // regions.
		                                float thermalContinuumBaseWeight = mix(0.008, 0.0008, clamp(P.diskPrecisionTexture, 0.0, 1.0));
		                                float residualActivity = clamp((residualRtGate - 0.38) / 0.62, 0.0, 1.0);
		                                float lowResidualGate = 1.0 - smoothstep(0.18, 0.82, residualActivity);
		                                float thermalizedGate = smoothstep(0.12, 0.92, clamp(comps.epsAbs, 0.0, 1.0));
		                                float lowMagGate = 1.0 - smoothstep(2.0e-5, 0.24, clamp(residualState.betaInvProxy, 0.0, 1.0e8));
		                                float diskLikeGate = smoothstep(0.08, 0.55, radialThermalWeight);
		                                float smoothStateWeight = clamp(
		                                    0.05
		                                    + 0.95
		                                    * pow(max(thermalizedGate, 1.0e-4), 0.90)
		                                    * pow(max(lowResidualGate, 1.0e-4), 0.85)
		                                    * pow(max(lowMagGate, 1.0e-4), 0.75)
		                                    * pow(max(diskLikeGate, 1.0e-4), 0.60),
		                                    0.05,
		                                    1.0
		                                );
                                float rRs = r / max(P.rs, 1e-6);
                                float bodyHOverR = clamp(
                                    mix(0.16, 0.070, thermalizedGate) * mix(1.0, 0.90, residualMagGate),
                                    0.050,
                                    0.18
                                );
                                float bodyLayerCoord = abs(zNorm) / max(rRs * bodyHOverR, 1.0e-4);
                                float midplaneBodyGate = exp(-0.5 * bodyLayerCoord * bodyLayerCoord);
                                float bodyTauProxy = max(rawThermalAlpha * dsGRMHDPhysicalM * 0.12, residualTauRaw * 8.0);
                                float opticalBodyGate = sqrt(max(1.0 - exp(-18.0 * max(bodyTauProxy, 0.0)), 0.0));
                                float denseBodyGate = sqrt(max(thermalizedGate * diskLikeGate, 0.0));
                                float calmBodyGate = 0.40 + 0.60 * lowResidualGate;
                                bodyProxy = clamp(
                                    0.03
                                    + 0.97
                                    * pow(max(thermalizedGate, 1.0e-4), 0.90)
                                    * pow(max(diskLikeGate, 1.0e-4), 0.70)
                                    * pow(max(midplaneBodyGate, 1.0e-4), 0.85)
                                    * (0.25 + 0.75 * opticalBodyGate)
                                    * calmBodyGate,
                                    0.03,
                                    1.0
                                );
                                smoothBodyLayerGate = bodyProxy;
                                float hybridBodyUnit = 0.0;
                                float hybridSkinUnit = 0.0;
                                float hybridBodyGate = 0.0;
                                float hybridSkinGate = 0.0;
                                float hybridCoronaGate = 0.0;
                                if (analyticBodySkinMode) {
                                    // Analytic visible disk body modes:
                                    // the broad photospheric body is an analytic
                                    // thin-disk-like source, while the GRMHD dump
                                    // supplies only local hot-skin/corona structure.
                                    // The local opacity coefficient is used as a
                                    // path-length calibration anchor, not as the
                                    // primary morphology of the luminous body.
                                    float hybridRIn = max((P.visibleRIn > 0.0) ? P.visibleRIn : disk_inner_radius_m(P),
                                                          P.rs * 1.0001);
                                    float hybridX = max(r / max(hybridRIn, 1.0e-6), 1.0001);
                                    float hybridP = clamp(P.visibleTeffP, 0.55, 0.85);
                                    if (FC_GRMHD_WEIGHT_MODE == 11u) {
                                        hybridP = 0.60;
                                    } else if (FC_GRMHD_WEIGHT_MODE == 12u || FC_GRMHD_WEIGHT_MODE == 13u) {
                                        hybridP = 0.72;
                                    } else if (referenceSkinMode) {
                                        hybridP = clamp(P.visibleTeffP, 0.58, 0.82);
                                    }
                                    float hybridR0 = max(P.visibleTeffR0, hybridRIn * 1.35);
                                    float hybridBoundary = pow(clamp(1.0 - rsqrt(hybridX), 0.0, 1.0), 0.20);
                                    float hybridParamT = max(P.visibleTeffT0, 100.0)
                                                       * pow(max(r / max(hybridR0, 1.0e-6), 1.0e-6), -hybridP)
                                                       * (0.42 + 0.58 * hybridBoundary);
                                    float hybridNtT = disk_visible_teff(r, P);
                                    float hybridBodyT = max(hybridParamT, hybridNtT);
                                    if (referenceSkinMode) {
                                        // Let MRI/GRMHD heating perturb the optically
                                        // thick photospheric source itself. Without
                                        // this, the body is nearly an axisymmetric
                                        // Planck slab and only the thin skin carries
                                        // turbulent structure.
                                        float bodyResidualAmp = smoothstep(0.025, 0.82, dataFlowResidualAmp);
                                        float bodyPositiveResidual = smoothstep(0.01, 0.90, max(dataFlowResidualLog, 0.0) * bodyResidualAmp);
                                        float bodyNegativeResidual = smoothstep(0.01, 0.85, max(-dataFlowResidualLog, 0.0) * bodyResidualAmp);
                                        float bodyStressHeat = max(residualStressGate, residualMagGate);
                                        // Amplitudes chosen so the clamped exp() range spans [0.88, 1.20]:
                                        //   exp(+0.182) ≈ 1.20  (hot MRI/stress cells)
                                        //   exp(-0.128) ≈ 0.88  (cool residual cells)
                                        float bodyTempLogPerturb = 0.182 * bodyPositiveResidual * (0.45 + 0.55 * bodyStressHeat)
                                                                 - 0.128 * bodyNegativeResidual * (1.0 - 0.35 * bodyStressHeat);
                                        hybridBodyT *= clamp(exp(bodyTempLogPerturb), 0.88, 1.20);
                                    }
                                    float hybridBodySource = volume_planck_nu(nuComov, hybridBodyT, P);
                                    float hybridSkinTempBoost = 1.18 + 0.62 * residualHotGate + 0.18 * residualMagGate;
                                    if (referenceSkinMode) {
                                        // The reference visible skin is a heated
                                        // photospheric transition layer. Keep its
                                        // color correction in the scattering-disk
                                        // range instead of letting a hot residual
                                        // jump directly to a blue, optically-thin
                                        // color branch.
                                        float skinHeat = smoothstep(0.0, 1.0, residualHotGate);
                                        float skinMag = smoothstep(0.0, 1.0, residualMagGate);
                                        hybridSkinTempBoost = 1.08 + 0.32 * skinHeat + 0.10 * skinMag;
                                    }
                                    float hybridSkinT = hybridBodyT * hybridSkinTempBoost;
                                    float hybridSkinSource = volume_planck_nu(nuComov, hybridSkinT, P);
                                    // Visible-reference body should not render
                                    // the cool outer photosphere as a gray slab,
                                    // but 3000-6000 K photospheric gas still has
                                    // real optical/red output. Keep Planck's
                                    // spectral falloff as the primary limiter and
                                    // use only a gentle support gate here.
                                    float hybridVisibleTempGate = referenceSkinMode
                                        ? smoothstep(3000.0, 6500.0, hybridBodyT)
                                        : 1.0;
                                    float hybridBodyVisibleSupport = referenceSkinMode
                                        ? mix(0.18, 1.0, hybridVisibleTempGate)
                                        : 1.0;
                                    float hybridSkinVisibleSupport = referenceSkinMode
                                        ? mix(0.52, 1.0, hybridVisibleTempGate)
                                        : 1.0;

                                    float hybridEdgeGate = smoothstep(1.02, 1.24, hybridX);
                                    float hybridOuterGate = 1.0 / (1.0 + pow(max(rRs / 72.0, 0.0), 2.15));
                                    float hybridHOverR = referenceSkinMode
                                        ? mix(0.038, 0.070, smoothstep(6.0, 52.0, rRs))
                                        : mix(0.026, 0.052, smoothstep(7.0, 58.0, rRs));
                                    float hybridLayerCoord = abs(zNorm) / max(rRs * hybridHOverR, 1.0e-4);
                                    float hybridMidplane = exp(-0.5 * hybridLayerCoord * hybridLayerCoord);
                                    float hybridBodyVertical = hybridMidplane;
                                    if (referenceSkinMode) {
                                        // The visible reference body is an
                                        // optically thick photosphere, not a
                                        // volume-filling gray midplane slab.
                                        float bodyPhotosphereShell = exp(-0.5 * pow((hybridLayerCoord - 0.85) / 0.55, 2.0));
                                        hybridBodyVertical = clamp(0.18 * hybridMidplane + 0.82 * bodyPhotosphereShell, 0.0, 1.0);
                                    }
                                    float hybridBodySupport = hybridEdgeGate * hybridOuterGate * hybridBodyVertical * hybridBodyVisibleSupport;
                                    float hybridOpacityAnchor = max(comps.aBase * thermalAbsorptionWeight * radialThermalWeight, 1.0e-30);
                                    hybridBodyGate = clamp(hybridBodySupport, 0.0, 1.0);
                                    bodyProxy = hybridBodyGate;
                                    smoothBodyLayerGate = hybridBodyGate;
                                    hybridBodyUnit = max(P.diskGrmhdEmissionScale, 0.0)
                                                   * hybridOpacityAnchor
                                                   * hybridBodySource
                                                   * thermalEmissionWeight;

                                    float hybridResidualAmp = smoothstep(0.025, 0.82, dataFlowResidualAmp);
                                    float hybridPositiveResidual = smoothstep(0.015, 0.92, max(dataFlowResidualLog, 0.0) * hybridResidualAmp);
                                    float hybridSkinLayer = smoothstep(0.35, 1.25, hybridLayerCoord)
                                                          * (1.0 - smoothstep(4.2, 7.4, hybridLayerCoord));
                                    if (referenceSkinMode) {
                                        // A positive emitting transition layer around
                                        // the photosphere. This is deliberately not
                                        // a dark residual multiplier on the body.
                                        float skinShell = exp(-0.5 * pow((hybridLayerCoord - 1.25) / 0.92, 2.0));
                                        hybridSkinLayer = clamp(0.12 + 0.88 * skinShell, 0.12, 1.0);
                                    } else {
                                        hybridSkinLayer = clamp(0.16 + 0.84 * hybridSkinLayer, 0.16, 1.0);
                                    }
                                    float hybridInnerGate = 1.0 / (1.0 + pow(max(rRs / 46.0, 0.0), 1.65));
                                    float hybridRhoProxy = clamp(sqrt(max(thermalizedGate * diskLikeGate, 0.0)), 0.0, 1.0);
                                    float hybridBProxy = clamp(0.12 + 0.88 * residualMagGate, 0.0, 1.0);
                                    float hybridThetaProxy = clamp(0.10 + 0.90 * residualHotGate, 0.0, 1.0);
                                    float hybridHeating = referenceSkinMode
                                        ? clamp(
                                            0.16
                                            + 0.26 * hybridPositiveResidual
                                            + 0.34 * residualStressGate
                                            + 0.34 * residualMagGate
                                            + 0.30 * residualHotGate,
                                            0.0,
                                            1.34
                                        )
                                        : clamp(
                                            0.16
                                            + 0.48 * hybridPositiveResidual
                                            + 0.30 * residualStressGate
                                            + 0.28 * residualMagGate
                                            + 0.18 * residualHotGate,
                                            0.0,
                                            1.36
                                        );
                                    float hybridBExp = (FC_GRMHD_WEIGHT_MODE == 12u || FC_GRMHD_WEIGHT_MODE == 13u) ? 1.70 : 1.36;
                                    float hybridThetaExp = (FC_GRMHD_WEIGHT_MODE == 12u || FC_GRMHD_WEIGHT_MODE == 13u) ? 2.30 : 1.92;
                                    if (referenceSkinMode) {
                                        hybridBExp = 1.62;
                                        hybridThetaExp = 2.18;
                                    }
                                    hybridSkinGate = clamp(
                                        pow(max(hybridRhoProxy, 1.0e-4), 0.55)
                                        * pow(max(hybridBProxy, 1.0e-4), hybridBExp)
                                        * pow(max(hybridThetaProxy, 1.0e-4), hybridThetaExp)
                                        * hybridHeating
                                        * hybridSkinLayer
                                        * hybridInnerGate,
                                        0.0,
                                        1.0
                                    ) * hybridSkinVisibleSupport;
                                    float hybridSkinOpacityAnchor = max(comps.aBase * thermalAbsorptionWeight * radialThermalWeight, 1.0e-30);
                                    hybridSkinUnit = max(P.diskGrmhdEmissionScale, 0.0)
                                                   * hybridSkinOpacityAnchor
                                                   * hybridSkinSource
                                                   * thermalEmissionWeight;
                                    float hybridCoronaLayer = smoothstep(0.75, 2.0, hybridLayerCoord);
                                    float hybridCoronaInner = 1.0 / (1.0 + pow(max(rRs / 20.0, 0.0), 2.5));
                                    hybridCoronaGate = clamp(
                                        pow(max(residualMagGate, 1.0e-4), 0.92)
                                        * pow(max(residualHotGate, 1.0e-4), 0.82)
                                        * (0.20 + 0.80 * hybridPositiveResidual)
                                        * hybridCoronaLayer
                                        * hybridCoronaInner
                                        * coronaLayerWeight,
                                        0.0,
                                        1.0
                                    );
	                                    if (referenceSkinMode) {
	                                        hybridCoronaGate = clamp(
	                                            pow(max(residualMagGate, 1.0e-4), 0.95)
                                            * pow(max(residualHotGate, 1.0e-4), 0.85)
                                            * (0.16 + 0.84 * hybridPositiveResidual)
                                            * hybridCoronaLayer
                                            * hybridCoronaInner
                                            * coronaLayerWeight,
                                            0.0,
	                                            1.0
	                                        );
	                                    }
                                    if (referenceSkinMode) {
                                        // Keep the weak transfer screen tied to the
                                        // same photospheric layer that emits. A
                                        // broad midplane absorption slab saturates
                                        // tau almost uniformly and averages away
                                        // the structured source before diagnostics
                                        // can inspect it.
                                        float referenceOpacityLayer = clamp(
                                            max(hybridBodyGate, 0.45 * hybridSkinLayer * hybridInnerGate),
                                            0.0,
                                            1.0
                                        );
                                        aCom *= clamp(0.32 + 0.68 * referenceOpacityLayer, 0.32, 1.0);
                                    }
	                                }
	                                float smoothBodyFloorWeight = 0.08 * bodyProxy * denseBodyGate;
                                float thermalContinuumLocalWeight = 1.0;
                                switch (FC_GRMHD_WEIGHT_MODE) {
                                    case 1u:
                                        thermalContinuumLocalWeight = smoothStateWeight;
                                        break;
                                    case 2u:
                                        thermalContinuumLocalWeight = 0.0;
                                        break;
                                    case 3u:
                                        thermalContinuumLocalWeight = smoothBodyFloorWeight + 0.12 * smoothStateWeight * bodyProxy;
                                        break;
                                    case 4u:
                                        // Plasma-body mode keeps the old LTE-like
                                        // continuum only as a very weak disk-body
                                        // support term. Most broad luminosity comes
                                        // from the explicit photospheric body branch
                                        // below, so this cannot become a global
                                        // white wash.
                                        thermalContinuumLocalWeight = 0.22 * smoothBodyFloorWeight + 0.022 * smoothStateWeight * bodyProxy;
                                        break;
                                    case 5u:
                                        // Positive-emissive mode keeps the old
                                        // continuum even weaker: broad brightness
                                        // should come from body photons and
                                        // positive hot-skin emission, not from a
                                        // material-like smooth wash.
                                        thermalContinuumLocalWeight = 0.15 * smoothBodyFloorWeight + 0.015 * smoothStateWeight * bodyProxy;
                                        break;
                                    case 6u:
                                    case 7u:
                                    case 8u:
	                                    case 9u:
	                                        // Hot-skin modes use an independent
	                                        // optically-thin emissivity proxy for
	                                        // filament structure. Keep the historical
	                                        // smooth branch as weak body support only.
	                                        thermalContinuumLocalWeight = 0.16 * smoothBodyFloorWeight + 0.016 * smoothStateWeight * bodyProxy;
	                                        break;
		                                    case 10u:
		                                    case 11u:
		                                    case 12u:
		                                    case 13u:
		                                    case 14u:
		                                    case 15u:
		                                        // Hybrid visible disk mode replaces the
		                                        // historical smooth GRMHD continuum with
		                                        // an explicit analytic photospheric body.
	                                        thermalContinuumLocalWeight = 0.0;
	                                        break;
	                                    default:
	                                        thermalContinuumLocalWeight = 1.0;
	                                        break;
	                                }
                                float smoothContinuumScale = (FC_GRMHD_WEIGHT_MODE >= 2u)
                                    ? 1.0
                                    : max(P.grmhdSmoothEmissionScale, 0.0);
                                jThermalSmoothEff = jThermalContinuum * thermalContinuumBaseWeight * thermalContinuumLocalWeight;
                                jThermalSmoothEff *= smoothContinuumScale;
		                                float skinScale = (FC_GRMHD_WEIGHT_MODE == 2u || FC_GRMHD_WEIGHT_MODE == 3u || plasmaBodySkinMode || positivePlasmaMode || hotSkinMode || analyticBodySkinMode)
	                                    ? 1.12
	                                    : 1.0;
		                                if (plasmaBodySkinMode || positivePlasmaMode || hotSkinMode || analyticBodySkinMode) {
                                    // Structured skin is an emitting hot/shear layer,
                                    // not an albedo texture. These bounded factors
                                    // are all local GRMHD-state proxies: hot electron
                                    // support, magnetic/dynamic residual support, and
                                    // vertical transition-layer support.
                                    float skinLayerGate = clamp(0.58 + 0.42 * smoothstep(0.18, 1.25, bodyLayerCoord), 0.58, 1.0);
                                    float skinHotSupport = 0.58 + 0.42 * residualHotGate;
                                    float skinStressSupport = 0.62 + 0.38 * max(residualMagGate, residualDynamicGate);
                                    float skinEmissionSupport = clamp(skinLayerGate * skinHotSupport * skinStressSupport, 0.44, 1.28);
                                    float skinPatternSoftener = clamp(
                                        pow(max(gatedDataFlowMod, 1.0e-6), 1.50)
                                        * pow(max(emissionFilamentMod, 1.0e-6), 2.58)
                                        * pow(max(thermalFillingMod, 1.0e-6), 1.12),
                                        0.035,
                                        7.20
                                    );
	                                    if (analyticBodySkinMode) {
	                                        // GRMHD-driven hot skin in hybrid visible
	                                        // disk mode. This is an independent
	                                        // optically-thin emissivity term, not a
	                                        // texture multiplier on the analytic
	                                        // photospheric body.
	                                        float hybridFilamentBoost = referenceSkinMode
	                                            ? clamp(
	                                                0.86
	                                                + 0.52 * smoothstep(0.04, 0.92, max(dataFlowResidualLog, 0.0) * smoothstep(0.025, 0.82, dataFlowResidualAmp))
	                                                + 0.52 * max(residualStressGate, residualMagGate)
	                                                + 0.22 * residualHotGate,
	                                                0.84,
	                                                1.85
	                                            )
	                                            : clamp(
	                                                0.92
	                                                + 1.18 * smoothstep(0.04, 0.92, max(dataFlowResidualLog, 0.0) * smoothstep(0.025, 0.82, dataFlowResidualAmp))
	                                                + 0.44 * max(residualStressGate, residualMagGate),
	                                                0.88,
	                                                2.25
	                                            );
	                                        float hybridSkinCoeff = referenceSkinMode ? 0.072 : ((FC_GRMHD_WEIGHT_MODE == 12u || FC_GRMHD_WEIGHT_MODE == 13u) ? 0.052 : 0.040);
	                                        jThermalCloudEff = max(hybridSkinUnit * hybridSkinCoeff * hybridSkinGate * hybridFilamentBoost, 0.0);
	                                    } else if (hotSkinMode) {
	                                        // Independent optically-thin hot-skin
	                                        // emissivity proxy:
	                                        // j_skin_hot ∝ rho^a B^b thetae^c heating layer.
                                        // This branch is additive and weakly
                                        // absorbed by the common transfer only;
                                        // it does not modulate or subtract from
                                        // the photospheric body.
                                        float residualAmp = smoothstep(0.035, 0.90, dataFlowResidualAmp);
                                        float positiveResidual = smoothstep(0.02, 0.92, max(dataFlowResidualLog, 0.0) * residualAmp);
                                        float skinLayer = smoothstep(0.16, 0.82, bodyLayerCoord)
                                                        * (1.0 - smoothstep(3.20, 5.80, bodyLayerCoord));
                                        skinLayer = clamp(0.20 + 0.80 * skinLayer, 0.20, 1.0);
                                        float innerSkinGate = 1.0 / (1.0 + pow(max(rRs / 48.0, 0.0), 1.55));
                                        float rhoProxy = clamp(sqrt(max(thermalizedGate * diskLikeGate, 0.0)), 0.0, 1.0);
                                        float bProxy = clamp(0.18 + 0.82 * residualMagGate, 0.0, 1.0);
                                        float thetaProxy = clamp(0.16 + 0.84 * residualHotGate, 0.0, 1.0);
                                        float heatingProxy = clamp(
                                            0.20
                                            + 0.40 * positiveResidual
                                            + 0.28 * residualStressGate
                                            + 0.22 * residualMagGate
                                            + 0.16 * residualHotGate,
                                            0.0,
                                            1.24
                                        );
                                        float aExp = 0.58;
                                        float bExp = 1.35;
                                        float cExp = 2.05;
                                        if (FC_GRMHD_WEIGHT_MODE == 7u) {
                                            bExp = 1.85;
                                            cExp = 1.75;
                                        } else if (FC_GRMHD_WEIGHT_MODE == 8u) {
                                            bExp = 1.18;
                                            cExp = 2.85;
                                        } else if (FC_GRMHD_WEIGHT_MODE == 9u) {
                                            bExp = 1.42;
                                            cExp = 2.10;
                                        }
                                        float hotSkinProxy = clamp(
                                            pow(max(rhoProxy, 1.0e-4), aExp)
                                            * pow(max(bProxy, 1.0e-4), bExp)
                                            * pow(max(thetaProxy, 1.0e-4), cExp)
                                            * heatingProxy
                                            * skinLayer
                                            * innerSkinGate,
                                            0.0,
                                            0.95
                                        );
                                        float hotFilamentBoost = clamp(
                                            1.0
                                            + 1.25 * positiveResidual
                                            + 0.42 * max(residualStressGate, residualMagGate),
                                            0.90,
                                            2.20
                                        );
                                        jThermalCloudEff = max(
                                            jThermalBaseRef
                                            * 0.0042
                                            * hotSkinProxy
                                            * hotFilamentBoost,
                                            0.0
                                        );
                                    } else if (positivePlasmaMode) {
                                        // Positive-only skin: underdense/negative
                                        // residuals should not carve dark grooves
                                        // into the body. They simply fail to add
                                        // skin light. Compression, magnetic stress,
                                        // and hot-electron support add photons.
                                        float residualAmp = smoothstep(0.035, 0.90, dataFlowResidualAmp);
                                        float positiveResidual = smoothstep(0.02, 0.88, max(dataFlowResidualLog, 0.0) * residualAmp);
                                        float positiveStress = max(max(residualMagGate, residualDynamicGate), residualHotGate);
                                        float positiveSkinGate = clamp(
                                            (0.35 + 0.65 * positiveResidual)
                                            * (0.55 + 0.45 * positiveStress)
                                            * skinLayerGate,
                                            0.22,
                                            1.24
                                        );
                                        float positivePattern = clamp(1.0 + 0.45 * max(skinPatternSoftener - 1.0, 0.0), 1.0, 3.20);
                                        float positiveFilamentBoost = clamp(
                                            1.0
                                            + 1.65 * positiveResidual * positiveStress
                                            + 0.38 * max(residualHotGate, residualMagGate),
                                            0.85,
                                            2.85
                                        );
                                        float positiveSkinSource = comps.sourceThermal * max(1.0, cloudSourceMod);
                                        float positiveJCloudThin = disk_grmhd_thermal_thin_cloud_emissivity(
                                            r, zNorm, rho, thetae, bVec, positiveSkinSource, jThermalBaseRef,
                                            max(gatedDataFlowMod, 1.0), dataFlowResidualAmp, P
                                        );
                                        float positiveHotFilament = jThermalBaseRef
                                            * 0.0048
                                            * positiveResidual
                                            * positiveStress
                                            * skinLayerGate
                                            * (0.65 + 0.35 * residualHotGate);
                                        jThermalCloudEff = max(
                                            positiveJCloudThin * positiveSkinGate * positivePattern * positiveFilamentBoost
                                            + positiveHotFilament,
                                            0.0
                                        );
                                    } else {
                                        jThermalCloudEff = max(jCloudThin * skinPatternSoftener * skinEmissionSupport, 0.0);
                                    }
                                }
	                                float nuRefVisible = P.c / max(550.0e-9, 1e-30);
	                                float branchNuRatio = clamp(nuObs / max(nuRefVisible, 1e6), 0.35, 2.10);
	                                float bodySpectralTilt = positivePlasmaMode ? pow(branchNuRatio, -0.04) : 1.0;
	                                float skinTiltExp = 0.20 + 0.16 * residualHotGate + ((hotSkinMode || analyticBodySkinMode) ? 0.10 : 0.0);
	                                float coronaTiltExp = (hotSkinMode || analyticBodySkinMode) ? 0.58 : 0.44;
	                                if (referenceSkinMode) {
	                                    // Let the thermal Planck source set most of
	                                    // the color. A strong extra blue tilt makes
	                                    // the inner skin look like a hard color mask.
	                                    skinTiltExp = 0.08 + 0.10 * residualHotGate;
	                                    coronaTiltExp = referenceSkinCoronaMode ? 0.24 : 0.0;
	                                }
	                                float skinSpectralTilt = (positivePlasmaMode || hotSkinMode || analyticBodySkinMode) ? pow(branchNuRatio, skinTiltExp) : 1.0;
	                                float coronaSpectralTilt = (positivePlasmaMode || hotSkinMode || analyticBodySkinMode) ? pow(branchNuRatio, coronaTiltExp) : 1.0;
	                                jThermalCloudEff *= skinScale * max(P.grmhdCloudEmissionScale, 0.0) * skinSpectralTilt;
	                                if (FC_GRMHD_WEIGHT_MODE == 2u || FC_GRMHD_WEIGHT_MODE == 3u || plasmaBodySkinMode || positivePlasmaMode || hotSkinMode || analyticBodySkinMode) {
                                    float bodyScaleArg = max(P.grmhdSmoothEmissionScale, 0.0);
                                    float bodyRadianceScale = hotSkinMode ? 0.0124 : (positivePlasmaMode ? 0.0128 : (plasmaBodySkinMode ? 0.0127 : ((FC_GRMHD_WEIGHT_MODE == 3u) ? 0.012 : 0.010)));
                                    float bodyStateSupport = (FC_GRMHD_WEIGHT_MODE == 3u)
                                        ? (0.68 + 0.20 * smoothStateWeight)
                                        : ((plasmaBodySkinMode || positivePlasmaMode || hotSkinMode) ? (0.70 + 0.20 * smoothStateWeight) : 1.0);
                                    float skinCompetition = clamp(
                                        smoothstep(0.95, 2.20, gatedDataFlowMod)
                                        * (0.30 + 0.70 * residualDynamicGate)
                                        * (0.25 + 0.75 * residualMagGate),
                                        0.0,
                                        1.0
                                    );
                                    float bodyGap = clamp(1.0 - 0.72 * skinCompetition, 0.18, 1.0);
                                    if (plasmaBodySkinMode) {
                                        bodyGap = clamp(1.0 - 0.58 * skinCompetition, 0.30, 1.0);
                                    }
                                    if (positivePlasmaMode) {
                                        // Skin is additive emission in this mode;
                                        // keep the photospheric body from being
                                        // carved away where skin activity is high.
                                        bodyGap = clamp(1.0 - 0.10 * skinCompetition, 0.88, 1.0);
                                    }
	                                    if (hotSkinMode) {
	                                        // The hot skin is an independent emitter,
	                                        // not a displacement map on the body.
	                                        bodyGap = clamp(1.0 - 0.08 * skinCompetition, 0.90, 1.0);
	                                    }
		                                    if (analyticBodySkinMode) {
	                                        // The analytic body is not carved by GRMHD
	                                        // residuals; skin adds photons above it.
	                                        bodyGap = 1.0;
	                                    }
                                    float bodyOpticalSupport = sqrt(max(opticalBodyGate * (0.55 + 0.45 * thermalizedGate), 0.0));
                                    float bodyThermalStructure = 1.0;
                                    if (plasmaBodySkinMode) {
                                        bodyThermalStructure = clamp(
                                            pow(max(gatedDataFlowMod, 1.0e-6), 0.18)
                                            * pow(max(cloudSourceMod, 1.0e-6), 0.16)
                                            * pow(max(thermalFillingMod, 1.0e-6), 0.13)
                                            * (0.86 + 0.14 * residualHotGate),
                                            0.72,
                                            1.42
                                        );
                                    }
                                    if (positivePlasmaMode) {
                                        bodyThermalStructure = clamp(
                                            pow(max(gatedDataFlowMod, 1.0), 0.08)
                                            * pow(max(cloudSourceMod, 1.0), 0.08)
                                            * (0.94 + 0.06 * residualHotGate),
                                            0.92,
                                            1.24
                                        );
                                    }
	                                    if (hotSkinMode) {
	                                        bodyThermalStructure = clamp(
	                                            pow(max(gatedDataFlowMod, 1.0), 0.045)
	                                            * (0.97 + 0.03 * residualHotGate),
	                                            0.94,
	                                            1.16
	                                        );
	                                    }
	                                    if (analyticBodySkinMode) {
	                                        bodyThermalStructure = 1.0;
	                                    }
	                                    float bodyBaseRef = jThermalBaseRef;
	                                    if (positivePlasmaMode || hotSkinMode) {
                                        // Body color/intensity should be a deep
                                        // local photospheric source, not a dimmed
                                        // negative-residual texture. Use the
                                        // uncarved thermal source and only allow
                                        // positive flow contrast to raise it.
                                        bodyBaseRef = max(P.diskGrmhdEmissionScale, 0.0)
                                            * aBaseEmit
                                            * comps.sourceThermal
	                                            * thermalEmissionWeight
	                                            * mix(1.0, max(flowContrast, 1.0), hotSkinMode ? 0.12 : 0.25);
	                                    }
		                                    if (analyticBodySkinMode) {
		                                        float hybridBodyCoeff = referenceSkinMode ? 0.215
		                                                              : ((FC_GRMHD_WEIGHT_MODE == 11u) ? 0.205
		                                                              : ((FC_GRMHD_WEIGHT_MODE == 12u || FC_GRMHD_WEIGHT_MODE == 13u) ? 0.175 : 0.190));
	                                        jThermalBodyEff = max(
	                                            hybridBodyUnit
	                                            * hybridBodyCoeff
	                                            * hybridBodyGate
	                                            * bodyScaleArg,
	                                            0.0
	                                        );
	                                    } else {
	                                        jThermalBodyEff = bodyBaseRef
	                                            * bodyRadianceScale
	                                            * bodyProxy
	                                            * bodyGap
	                                            * bodyOpticalSupport
	                                            * bodyStateSupport
	                                            * bodyThermalStructure
	                                            * bodySpectralTilt
	                                            * bodyScaleArg;
	                                    }
                                    float coronaHotGate = smoothstep(0.30, 5.5, residualThetaRatio);
                                    float coronaOffMidplaneGate = smoothstep(0.45, 1.30, bodyLayerCoord);
                                    float coronaGate = clamp(
                                        pow(max(residualMagGate, 1.0e-4), 0.80)
                                        * pow(max(coronaHotGate, 1.0e-4), 0.70)
                                        * (0.12 + 0.88 * coronaOffMidplaneGate)
                                        * coronaLayerWeight,
                                        0.0,
                                        1.0
                                    );
                                    if (positivePlasmaMode || hotSkinMode) {
                                        float innerCoronaGate = 1.0 / (1.0 + pow(max(rRs / 18.0, 0.0), 2.40));
                                        float coronaThinSupport = clamp(0.18 + 0.82 * (1.0 - bodyProxy), 0.08, 1.0);
                                        float coronaSourceBoost = clamp(max(residualHotGate, residualMagGate), 0.0, 1.0);
                                        coronaGate = clamp(coronaGate * innerCoronaGate * coronaThinSupport * coronaSourceBoost, 0.0, 1.0);
                                    }
		                                    if (analyticBodySkinMode) {
		                                        float hybridCoronaCoeff = referenceSkinMode ? (referenceSkinCoronaMode ? 0.0032 : 0.0)
		                                                                                  : (hybridVisibleCoronaMode ? 0.0060 : 0.0);
	                                        jThermalCoronaEff = max(
	                                            hybridSkinUnit
	                                            * hybridCoronaCoeff
	                                            * hybridCoronaGate
	                                            * max(P.grmhdCloudEmissionScale, 0.0)
	                                            * coronaSpectralTilt,
	                                            0.0
	                                        );
	                                    } else {
	                                        jThermalCoronaEff = comps.jThin * coronaGate * (hotSkinMode ? (hotSkinCoronaMode ? 0.10 : 0.0) : (positivePlasmaMode ? 0.08 : (plasmaBodySkinMode ? 0.20 : 0.28))) * coronaSpectralTilt;
	                                    }
                                    if (positivePlasmaMode) {
                                        float coronaThermalAccent = jThermalBaseRef
                                            * 0.00022
                                            * coronaGate
                                            * (0.35 + 0.65 * max(residualHotGate, residualMagGate))
                                            * max(P.grmhdCloudEmissionScale, 0.0)
                                            * coronaSpectralTilt;
                                        jThermalCoronaEff += max(coronaThermalAccent, 0.0);
                                    }
                                    if (hotSkinCoronaMode) {
                                        float coronaThermalAccent = jThermalBaseRef
                                            * 0.00018
                                            * coronaGate
                                            * (0.25 + 0.75 * max(residualHotGate, residualMagGate))
                                            * max(P.grmhdCloudEmissionScale, 0.0)
                                            * coronaSpectralTilt;
                                        jThermalCoronaEff += max(coronaThermalAccent, 0.0);
                                    }
                                    jCom = jThermalBodyEff + jThermalCloudEff + jThermalCoronaEff + jThermalSmoothEff;
                                    jThermalEff = jThermalBodyEff + jThermalCloudEff;
                                    jThinEff = jThermalCoronaEff;
                                } else {
                                    jThermalBodyEff = 0.0;
                                    jThermalCoronaEff = 0.0;
                                    jCom = jThermalSmoothEff + jThermalCloudEff;
                                    jThermalEff = jCom;
                                    jThinEff = 0.0;
                                }
                                if (P.grmhdBranchIsolationMode == 1u) {
                                    jCom = jThermalSmoothEff;
                                    jThermalEff = jThermalSmoothEff;
                                    jThinEff = 0.0;
                                    jThermalBodyEff = 0.0;
                                    jThermalCloudEff = 0.0;
                                    jThermalCoronaEff = 0.0;
                                } else if (P.grmhdBranchIsolationMode == 2u) {
                                    jCom = jThermalCloudEff;
                                    jThermalEff = jThermalCloudEff;
                                    jThinEff = 0.0;
                                    jThermalSmoothEff = 0.0;
                                    jThermalBodyEff = 0.0;
                                    jThermalCoronaEff = 0.0;
                                } else if (P.grmhdBranchIsolationMode == 3u) {
                                    jCom = jThermalBodyEff;
                                    jThermalEff = jThermalBodyEff;
                                    jThinEff = 0.0;
                                    jThermalSmoothEff = 0.0;
                                    jThermalCloudEff = 0.0;
                                    jThermalCoronaEff = 0.0;
                                } else if (P.grmhdBranchIsolationMode == 4u) {
                                    jCom = jThermalCloudEff;
                                    jThermalEff = jThermalCloudEff;
                                    jThinEff = 0.0;
                                    jThermalSmoothEff = 0.0;
                                    jThermalBodyEff = 0.0;
                                    jThermalCoronaEff = 0.0;
                                } else if (P.grmhdBranchIsolationMode == 5u) {
                                    jCom = jThermalCoronaEff;
                                    jThermalEff = 0.0;
                                    jThinEff = jThermalCoronaEff;
                                    jThermalSmoothEff = 0.0;
                                    jThermalBodyEff = 0.0;
                                    jThermalCloudEff = 0.0;
                                }
                                A.maxBodyProxy = max(A.maxBodyProxy, bodyProxy);
                                A.maxJThermalBody = max(A.maxJThermalBody, jThermalBodyEff);
                                A.maxJThermalCloud = max(A.maxJThermalCloud, jThermalCloudEff);
                                A.maxJThermalCorona = max(A.maxJThermalCorona, jThermalCoronaEff);
                                if (k == 0u) {
                                    A.intJThermalBody += jThermalBodyEff * dsGRMHDPhysicalM;
                                    A.intJThermalCloud += jThermalCloudEff * dsGRMHDPhysicalM;
                                    A.intJThermalCorona += jThermalCoronaEff * dsGRMHDPhysicalM;
                                    A.intJThermalWeighted += max(jThermalEff, 0.0) * dsGRMHDPhysicalM;
                                    A.intAlphaThermalPost += max(aCom, 0.0) * dsGRMHDPhysicalM;
                                }
                            } else {
                                jCom = comps.jTotal * flowContrast * coronaLayerWeight;
                                aCom = comps.aTotal * mix(1.0, flowContrast, 0.35) * coronaLayerWeight;
                                jThermalEff = 0.0;
                                jThinEff = jCom;
                            }
                        }
                    }

                    aCom *= max(P.grmhdTransportAlphaScale, 0.0);

                    float jObs = (jCom * g * g) * aniso;
                    float aObs = aCom / max(g, 1e-8);
                    float iPrev = cieQuadratureVisible ? volume_visible_band_get(A, k) : A.IVisNu[k];
                    float qPrev = cieQuadratureVisible ? 0.0 : A.QVisNu[k];
                    float uPrev = cieQuadratureVisible ? 0.0 : A.UVisNu[k];
                    float vPrev = cieQuadratureVisible ? 0.0 : A.VVisNu[k];
                    if (!(isfinite(jObs) && isfinite(aObs) && isfinite(iPrev))) {
                        A.invalidSamples += 1u;
                        continue;
                    }
                    maxJObs = max(maxJObs, jObs);
                    A.maxAlpha = max(A.maxAlpha, max(aObs, 0.0));
                    volume_accum_note_transfer(A, jObs, aObs, 0.0, 0.0, r, dsGRMHDPhysicalM, P);
                    float jQ = polarized ? (p0 * jObs * cos2psi) : 0.0;
                    float jU = polarized ? (p0 * jObs * sin2psi) : 0.0;
                    float jV = 0.0;
                    float iNext = iPrev;
                    float qNext = qPrev;
                    float uNext = uPrev;
                    float vNext = vPrev;
                    if (aObs > 1e-12) {
                        float dTau = min(aObs * dsGRMHDPhysicalM, 40.0);
                        float srcI = jObs / max(aObs, 1e-30);
                        float srcQ = jQ / max(aObs, 1e-30);
                        float srcU = jU / max(aObs, 1e-30);
                        float srcV = jV / max(aObs, 1e-30);
                        if (tauSurfaceVisible) {
                            float tauBefore = A.tauVis[k];
                            volume_accum_note_transfer(A, jObs, aObs, tauBefore, dTau, r, dsGRMHDPhysicalM, P);
                            if (tauBefore < 1.0 && tauBefore + dTau >= 1.0) {
                                // Eddington-Barbier-style surface approximation:
                                // once a wavelength reaches tau~=1, use the local
                                // source function as the emergent photospheric I_nu.
                                iNext = max(srcI, 0.0);
                                qNext = srcQ;
                                uNext = srcU;
                                vNext = srcV;
                                A.tauSurfaceMask |= (1u << k);
                                A.tauVis[k] = max(tauBefore + dTau, 1.0);
                            } else {
                                float trans = exp(-dTau);
                                iNext = iPrev * trans + srcI * (1.0 - trans);
                                qNext = qPrev * trans + srcQ * (1.0 - trans);
                                uNext = uPrev * trans + srcU * (1.0 - trans);
                                vNext = vPrev * trans + srcV * (1.0 - trans);
                                A.tauVis[k] += dTau;
                            }
                        } else if (cieQuadratureVisible) {
                            float trans = exp(-dTau);
                            iNext = iPrev * trans + srcI * (1.0 - trans);
                            qNext = qPrev * trans + srcQ * (1.0 - trans);
                            uNext = uPrev * trans + srcU * (1.0 - trans);
                            vNext = vPrev * trans + srcV * (1.0 - trans);
                            if (k == 4u) {
                                float tauBeforeY = A.tauVis.y;
                                volume_accum_note_transfer(A, jObs, aObs, tauBeforeY, dTau, r, dsGRMHDPhysicalM, P);
                                A.tauVis.y += dTau;
                            }
                            A.tau = max(A.tau, A.tauVis.y);
                        } else {
                            float trans = exp(-dTau);
                            iNext = iPrev * trans + srcI * (1.0 - trans);
                            qNext = qPrev * trans + srcQ * (1.0 - trans);
                            uNext = uPrev * trans + srcU * (1.0 - trans);
                            vNext = vPrev * trans + srcV * (1.0 - trans);
                            if (k == 1u) {
                                float tauBeforeG = A.tauVis[k];
                                volume_accum_note_transfer(A, jObs, aObs, tauBeforeG, dTau, r, dsGRMHDPhysicalM, P);
                            }
                            A.tauVis[k] += dTau;
                        }
                    } else {
                        iNext = iPrev + jObs * dsGRMHDPhysicalM;
                        qNext = qPrev + jQ * dsGRMHDPhysicalM;
                        uNext = uPrev + jU * dsGRMHDPhysicalM;
                        vNext = vPrev + jV * dsGRMHDPhysicalM;
                    }

	                    if (cieQuadratureVisible) {
	                        volume_visible_band_set(A, k, iNext);
	                        float xBar, yBar, zBar;
	                        volume_cie_xyz_bar(lamNmK, xBar, yBar, zBar);
	                        float dINu = max(iNext - iPrev, 0.0);
	                        if (k == 4u) {
	                            float denomBranch = max(jThermalBodyEff + jThermalCloudEff + jThermalCoronaEff + jThermalSmoothEff, 1e-30);
	                            A.intIThermal += dINu * clamp((jThermalBodyEff + jThermalCloudEff + jThermalSmoothEff) / denomBranch, 0.0, 1.0);
	                            A.intIThermalBody += dINu * clamp(jThermalBodyEff / denomBranch, 0.0, 1.0);
	                            A.intIThin += dINu * clamp(jThinEff / denomBranch, 0.0, 1.0);
	                            A.intIThermalCloud += dINu * clamp(jThermalCloudEff / denomBranch, 0.0, 1.0);
	                            A.intIThermalCorona += dINu * clamp(jThermalCoronaEff / denomBranch, 0.0, 1.0);
                                float rRs = r / max(P.rs, 1e-6);
                                float layer = abs(zNorm) / max(rRs, 1e-4);
                                A.emissHeight += dINu * abs(zNorm);
                                A.emissLayer += dINu * layer;
                                A.emissWeight += dINu;
                                A.emissBodyLayerGate += dINu * bodyProxy;
		                        }
	                        float dILam = dINu * P.c / max(lamMK * lamMK, 1e-30);
	                        dYVis += dILam * yBar * ((400.0 / 9.0) * 1e-9);
	                    } else {
                        A.IVisNu[k] = iNext;
                        A.QVisNu[k] = qNext;
                        A.UVisNu[k] = uNext;
                        A.VVisNu[k] = vNext;
	                        if (k == 1u) {
	                            float dINu = max(iNext - iPrev, 0.0);
	                            float denomBranch = max(jThermalBodyEff + jThermalCloudEff + jThermalCoronaEff + jThermalSmoothEff, 1e-30);
	                            A.intIThermal += dINu * clamp((jThermalBodyEff + jThermalCloudEff + jThermalSmoothEff) / denomBranch, 0.0, 1.0);
	                            A.intIThermalBody += dINu * clamp(jThermalBodyEff / denomBranch, 0.0, 1.0);
	                            A.intIThin += dINu * clamp(jThinEff / denomBranch, 0.0, 1.0);
	                            A.intIThermalCloud += dINu * clamp(jThermalCloudEff / denomBranch, 0.0, 1.0);
	                            A.intIThermalCorona += dINu * clamp(jThermalCoronaEff / denomBranch, 0.0, 1.0);
                                float rRs = r / max(P.rs, 1e-6);
                                float layer = abs(zNorm) / max(rRs, 1e-4);
                                A.emissHeight += dINu * abs(zNorm);
                                A.emissLayer += dINu * layer;
                                A.emissWeight += dINu;
                                A.emissBodyLayerGate += dINu * bodyProxy;
		                        }
	                    }

                    if (polarized && !cieQuadratureVisible) {
                        float nuSafe = max(nuComov, 1e6);
                        float rhoV = P.diskFaradayRotScale * rho * bPar / (nuSafe * nuSafe);
                        float chi = clamp(rhoV * dsGRMHDPhysicalM, -0.6, 0.6);
                        float cr = cos(2.0 * chi);
                        float sr = sin(2.0 * chi);
                        float qNow = A.QVisNu[k];
                        float uNow = A.UVisNu[k];
                        A.QVisNu[k] = qNow * cr - uNow * sr;
                        A.UVisNu[k] = qNow * sr + uNow * cr;

                        float rhoQ = P.diskFaradayConvScale * rho * bProjMag / max(nuSafe * nuSafe * nuSafe, 1e12);
                        float eta = clamp(rhoQ * dsGRMHDPhysicalM, -0.5, 0.5);
                        float cc = cos(2.0 * eta);
                        float sc = sin(2.0 * eta);
                        float uMix = A.UVisNu[k];
                        float vMix = A.VVisNu[k];
                        A.UVisNu[k] = uMix * cc - vMix * sc;
                        A.VVisNu[k] = uMix * sc + vMix * cc;
                    }
                }
                if (cieQuadratureVisible) {
                    dI = dYVis;
                    A.I += max(dYVis, 0.0);
                }
                A.maxJ = max(A.maxJ, maxJObs);
                if (!cieQuadratureVisible) {
                    float3 dINuVis = max(A.IVisNu - iPrevNu, float3(0.0));
                    float dIVis = dot(dINuVis, float3(0.13344, 0.85742, 0.00914));
                    dI = expressiveVisible ? dIRef : dIVis;
                }
                if (!cieQuadratureVisible && volume_finalize_grmhd_visible_sample(
                        expressiveVisible, polarized, rho, thetae, bVec, g, r, vR,
                        pos, obs, P,
                        iPrevNu, qPrevNu, uPrevNu, vPrevNu, A, dI)) {
                    break;
                }
            } else {
                volume_integrate_grmhd_scalar_sample(rho, thetae, bVec, g, r, dsGRMHDPhysicalM, P, A, dI);
            }

            if (volume_finalize_grmhd_sample_tail(
                    rho, thetae, length(bVec), g, r, vR,
                    texLocal, texStrength, pos, obs, A,
                    prevRhoVolume, prevThetaeVolume, prevBVolume, havePrevVolumeSample, dI)) {
                break;
            }
            continue;
        }

        float4 vol = disk_sample_volume_legacy(rNorm, phi, zNorm, P, diskVol0Tex);
        float tempScale = clamp(vol.x, 0.02, 40.0);
        float density = pow(clamp(vol.y, 0.0, 1.0), 0.65);
        float vrRatio = clamp(vol.z, -1.0, 1.0);
        float vphiScale = clamp(vol.w, 0.0, 4.0);
        // Analytic spectral volume (diskVolumeMode == 2): the medium IS the
        // physical model - smooth Gaussian-vertical, power-law-radial gas on
        // circular geodesic orbits with a small alpha-disk inward drift - not
        // a sampled texture. Brightness structure enters through the MRI
        // heating field in the local temperature, as radiation-pressure
        // dominated disks carry photospheric contrast in T rather than in
        // surface density.
        bool analyticSpectralVolume = (FC_PHYSICS_MODE == 2u && P.diskVolumeMode == 2u);
        if (analyticSpectralVolume) {
            float rInNormLoc = max(diskInner / max(P.rs, 1e-6), 1.0001);
            density = pow(max(rNorm / rInNormLoc, 1.0), -1.1);
            vrRatio = -0.012; // alpha-disk drift scale; the exact
                              // conserved-quantity plunge takes over inside
                              // the ISCO in the g-factor block below.
            vphiScale = 1.0;
            tempScale = 1.0;
        }
        if (!(density > 1e-5)) continue;

        float transportGate = verticalEdgeGate * radialEdgeGate;
        float coverage = clamp(P.diskCloudCoverage, 0.0, 1.0);
        float porosity = clamp(P.diskCloudPorosity, 0.0, 1.0);
        // In physical-flow volume mode, the imported/procedural volume is the
        // transport state. Avoid adding a second layer of random cloud/perlin
        // modulation that would turn disk-space fluid structure into a texture.
        bool dataDrivenVolume = (FC_PHYSICS_MODE == 2u && P.diskVolumeFormat == 0u && P.diskVolumeMode != 0u && !analyticSpectralVolume);
        float cloudSharp = clamp(density, 0.0, 1.0);
        float clumpGate = cloudSharp;
        float densityEff = density * transportGate;
        if (!dataDrivenVolume && !analyticSpectralVolume) {
            float cloudFlow = disk_cloud_noise(r, phi, pos.z, P.c * P.diskFlowTime + 0.12 * r, P);
            float cloudPerlin = 0.5 + 0.5 * disk_perlin_texture_noise(r, phi + 0.19 * P.diskFlowTime, pos.z, P);
            float cloudLocal = clamp(0.58 * cloudFlow + 0.42 * cloudPerlin, 0.0, 1.0);
            cloudSharp = pow(cloudLocal, mix(2.0, 1.15, coverage));
            clumpGate = smoothstep(max(0.0, 1.0 - coverage), 1.0, cloudSharp);
            float sparseGate = smoothstep(0.68 - 0.30 * coverage,
                                          0.96 - 0.18 * coverage,
                                          cloudSharp);
            float voidGate = porosity * (1.0 - clumpGate);
            densityEff = density
                       * mix(0.30, 1.08, clumpGate * clumpGate)
                       * mix(0.22, 1.0, sparseGate * sparseGate * sparseGate)
                       * (1.0 - 0.40 * voidGate)
                       * transportGate;
        }
        float innerX = clamp((r - diskInner) / max(0.45 * diskInner, 1e-6), 0.0, 1.0);
        float innerGate = smoothstep(0.0, 1.0, innerX);
        densityEff *= (0.25 + 0.75 * innerGate);
        if (!dataDrivenVolume && !analyticSpectralVolume) {
            float voidNoise = fbm(float3(rNorm * 4.6, phi * 10.8, zNorm * 6.2 + 0.45 * P.diskFlowTime));
            float coherentVoid = smoothstep(0.46, 0.83, voidNoise);
            densityEff *= mix(1.0, coherentVoid, 0.30 * porosity);
            float spiral = 0.5 + 0.5 * sin(12.0 * phi + 5.0 * log(max(rNorm, 1.0)));
            float filament = smoothstep(0.56, 0.92, spiral);
            densityEff *= mix(1.0, 0.52 + 0.48 * filament, 0.18);
            densityEff = max(densityEff, 0.06 * density);
        }
        if (!(densityEff > 1e-5)) continue;

        float g = 1.0;
        if (metric_uses_schwarzschild_chart(P)) {
            float massLen = 0.5 * P.rs;
            float rM = r / max(massLen, 1e-12);
            // Radial velocities keep the sqrt(M/r) reference scale (vrRatio is
            // a fraction of it); the azimuthal speed is physical: the local
            // static-observer speed of a circular orbit is sqrt(M/(r-2M)),
            // matching the surface-path kinematics fix.
            float betaRef = sqrt(max(1.0 / max(rM, 1e-6), 1e-8));
            float betaRefPhi = min(sqrt(max(1.0 / max(rM - 2.0, 1e-2), 1e-8)), 0.999);
            float betaRCoord = vrRatio * betaRef;
            float betaPhiCoord = -vphiScale * betaRefPhi;
            if (FC_PHYSICS_MODE != 0u && r < diskInner * (1.0 - 1e-4)) {
                float rMsM = diskInner / max(massLen, 1e-12);
                float betaR = 0.0;
                float betaPhi = 0.0;
                if (disk_schwarzschild_plunge_local_beta(rM, rMsM, betaR, betaPhi)) {
                    betaRCoord = betaR;
                    betaPhiCoord = betaPhi;
                }
            }
            float4 backwardQDeriv = mix(rayV0, rayV1, t);
            float rObs = max(length(P.camPos), 1.0001 * P.rs);
            if (!disk_schwarzschild_direct_gfactor(r,
                                                   rObs,
                                                   backwardQDeriv,
                                                   betaRCoord,
                                                   betaPhiCoord,
                                                   rayConstants.qObs,
                                                   P,
                                                   g)) {
                continue;
            }
        } else {
            float massLen = 0.5 * P.rs;
            float rM = r / max(massLen, 1e-12);
            float a = clamp(P.spin, -0.999, 0.999);
            float diskInnerM = diskInner / max(massLen, 1e-12);

            float omegaK = 1.0 / max(pow_1p5(rM) + a, 1e-8);
            float omega = omegaK * vphiScale;
            float drdt = vrRatio * sqrt(1.0 / max(rM, 1.0));
            if (FC_PHYSICS_MODE != 0u && rM < diskInnerM * (1.0 - 1e-4)) {
                float plungeOmega = omega;
                float plungeDrdt = drdt;
                float plungeVrRatio = vrRatio;
                if (disk_kerr_plunge_kinematics(rM, diskInnerM, a, plungeOmega, plungeDrdt, plungeVrRatio)) {
                    omega = plungeOmega;
                    drdt = plungeDrdt;
                }
            }

            float backwardQPrOverE = mix(pr0, pr1, t);
            if (!disk_kerr_flow_gfactor(rM, a, omega, drdt, rayConstants,
                                        backwardQPrOverE, P, g)) {
                continue;
            }
        }
        if (!isfinite(g)) continue;

        float TBackbone = dataDrivenVolume ? disk_visible_teff(r, P)
                                           : disk_effective_temperature(r, diskInner, P);
        float T = TBackbone * tempScale;
        float mriAmp_v = max(P.diskPrecisionTexture, P.diskTurbulence);
        float lightTravel_v = -abs(mix(ctSeg0, ctSeg1, t)) / (1.4142135624 * max(P.rs, 1e-6));
        // Hydrostatic radiation-zone scale height: the geometric thickness of
        // a luminous disk is not a free knob, it is set by the amount of
        // matter flowing through - H = (3/2) (L/L_Edd) r_g (1 - sqrt(r_in/r))
        // (Shakura-Sunyaev zone a), so --mdot-edd controls temperature and
        // thickness coherently. The disk rises from zero height at the inner
        // edge to its asymptotic H. Spectral-volume opacity, Eddington
        // atmosphere, and MRI heating all share this hLocal; non-spectral
        // precision volume keeps its legacy constant slab height.
        float hLocal = max(P.he, 1e-6);
        if (analyticSpectralVolume) {
            float hMax = 0.75 * max(P.diskMdotEdd, 0.02) * max(P.rs, 1e-6);
            float fBound = max(1.0 - sqrt(max(diskInner, 1.0001 * P.rs) / max(r, 1.0002 * P.rs)), 0.06);
            hLocal = clamp(hMax * fBound, 0.015 * max(P.rs, 1e-6), 0.6 * max(P.rs, 1e-6));
        }
        if (FC_PHYSICS_MODE == 2u && !dataDrivenVolume) {
            // Eddington vertical atmosphere + MRI turbulent heating fluctuation.
            // Together these replace the Perlin noise texture: the Eddington profile
            // sets T(τ) from the disk photosphere inward, while MRI heating adds
            // α-disk-scaled spatial fluctuations with correlation length ~ H.
            float hNorm_vol  = abs(pos.z) / max(hLocal, 1e-6);
            float tauMid_vol = max(P.diskCloudOpticalDepth * max(P.diskVolumeTauScale, 1.0), 0.5);
            if (analyticSpectralVolume) {
                // The spectral volume calibrates its own gray opacity from the
                // tau scale; keep the interior T(tau) profile consistent with
                // an optically thick midplane even when the legacy cloud-tau
                // control is zeroed by the precision-cloud gate.
                tauMid_vol = max(tauMid_vol, 0.35 * max(P.diskVolumeTauScale, 1.0));
            }
            T = disk_eddington_atmosphere_temp(hNorm_vol, tauMid_vol, T);
            // Slow light per sample: each fluid parcel is seen as it was when
            // its light left (segment-interpolated coordinate time).
            T *= disk_mri_heating_factor_amp_h(r, phi, pos.z, mriAmp_v, lightTravel_v, hLocal, P);
        }

        if (analyticSpectralVolume) {
            // LTE gray radiative transfer through the analytic medium:
            // the source function is B(T_local) with absorption from the same
            // gray opacity, integrated front-to-back so the photosphere
            // emerges where tau crosses ~1 instead of being imposed as a
            // surface. Every sample carries its own exact-metric g-factor,
            // its own Eddington/MRI temperature, and its own slow-light
            // emission time, so the fluid kinematics (orbital shear, plunge,
            // turbulent advection) act per parcel along the ray.
            A.visibleSpectrumMode = 1u;
            A.pathRs += ds / max(P.rs, 1e-6);
            float H_sigma = max(hLocal, 1e-6);
            float zOverH = pos.z / H_sigma;
            float gaussVertical = exp(-0.5 * zOverH * zOverH);
            float dTau = min(tauScaleLegacy * densityEff * gaussVertical * ds, 4.0);

            // Clumpy magnetically supported atmosphere (--disk-cloud-coverage).
            // Radiation-MHD inner disks are strongly density-inhomogeneous,
            // but below the photosphere (tau >> 1) that clumpiness is hidden -
            // the visible face of an optically thick disk carries sheared
            // filaments, not cloud blobs. What genuinely looks cloud-like is
            // the optically thin atmosphere above ~1.5 H, where magnetic
            // buoyancy lifts the strong-dissipation filaments into patchy
            // clumps (magnetically supported atmospheres, Blaes+ 2007;
            // photon-bubble / compressible-MRI inhomogeneity, Turner+ 2003,
            // Jiang+ 2013). The clumps share the disk's shear advection and
            // slow-light time, occult the photosphere from in front, and glow
            // at the limb - real transfer behavior, not texture. Coverage 0
            // keeps the smooth photosphere-only disk.
            float clumpiness = clamp(P.diskCloudCoverage, 0.0, 1.0);
            if (clumpiness > 1e-3) {
                float zH = abs(zOverH);
                float atmGate = smoothstep(1.10, 1.70, zH) * (1.0 - smoothstep(2.4, 3.8, zH));
                if (atmGate > 1e-3) {
                    // Seed the clumps from the midplane dissipation filaments
                    // below this column (the heating field's own vertical
                    // envelope has already decayed at these heights).
                    float clumpSeed = disk_mri_heating_factor_amp(r, phi, 0.0, max(mriAmp_v, 0.55), lightTravel_v, P);
                    float onset = mix(1.42, 1.06, clumpiness);
                    float clumpField = smoothstep(onset, onset + 0.55, clumpSeed);
                    if (clumpField > 1e-4) {
                        // Buoyant magnetic loops have finite vertical extent:
                        // modulate each column's clump top with a second,
                        // decorrelated sample of the dissipation field so the
                        // atmosphere breaks into discrete cloud bodies rather
                        // than uniform vertical pillars.
                        float heightSeed = disk_mri_heating_factor_amp(r, phi + 2.399, 0.0, max(mriAmp_v, 0.55), lightTravel_v, P);
                        float zTop = mix(1.7, 3.4, clamp((heightSeed - 0.42) * 0.505, 0.0, 1.0));
                        float heightGate = 1.0 - smoothstep(zTop - 0.45, zTop + 0.25, zH);
                        float dTauAtm = tauScaleLegacy
                                      * (3.0 * clumpiness * atmGate * clumpField * heightGate * density)
                                      * ds;
                        dTau = min(dTau + dTauAtm, 4.0);
                    }
                }
            }
            float transBefore = exp(-A.tau);
            float emitW = transBefore * (1.0 - exp(-dTau));
            if (emitW > 1e-9) {
                float3 srcXYZ = volume_blackbody_observed_xyz(T, g, P);
                A.IVisNu = max(A.IVisNu + srcXYZ * emitW, float3(0.0));
                float dY = max(srcXYZ.y, 0.0) * emitW;
                if (dY > 0.0) {
                    volume_accum_add_sample(A, dY, T, g, r, vrRatio, cloudSharp, pos, obs);
                }
                A.maxSource = max(A.maxSource, max(srcXYZ.y, 0.0));
                A.maxSourceThermal = max(A.maxSourceThermal, max(srcXYZ.y, 0.0));
            }
            A.tau += dTau;
            A.tauVis = float3(A.tau);
            A.maxRho = max(A.maxRho, densityEff);
            A.maxThetae = max(A.maxThetae, T);
            A.maxI = max(A.maxI, max(A.IVisNu.y, 0.0));
            A.I = max(A.IVisNu.y, 0.0);
            if (!(A.tau < 24.0)) break;
            continue;
        }

        if (dataDrivenVolume) {
            // Direct visible photosphere-volume RT.  This surrogate volume is
            // not an LTE opacity table, so keep visible self-absorption weaker
            // than thermal emission. Dense flow structures should contribute
            // light through the volume instead of collapsing to one smooth tau~1
            // surface. Replace this split with physical j_nu/alpha_nu when an
            // evolved fluid opacity model is available.
            A.visibleSpectrumMode = 1u;
            A.pathRs += ds / max(P.rs, 1e-6);
            float aComGrey = tauScaleLegacy * densityEff * 0.22;
            // Keep emission tied to the participating photospheric gas rather
            // than only the hottest/densest clumps. The surrogate visible model
            // is closer to a thermal photosphere continuum than pure optically
            // thin free-free emission, so use sub-quadratic density/temperature
            // sensitivity and let the volume field carry coherent flow contrast.
            float jDensity = pow(max(densityEff, 0.0), 1.18);
            float tempEmission = pow(clamp(T / max(TBackbone, 1.0), 0.12, 8.0), 1.45);
            float jComGrey = tauScaleLegacy * jDensity * tempEmission * 2.40;
            float dTauGrey = min((aComGrey / max(g, 1e-8)) * ds, 4.0);
            float dEmitGrey = min((jComGrey / max(g, 1e-8)) * ds, 4.0);
            float transGrey = exp(-dTauGrey);
            float emitWeight = 1.0 - exp(-dEmitGrey);
            float3 sourceXYZ = volume_blackbody_observed_xyz(T, g, P);
            float jGreyY = max(sourceXYZ.y * max(jComGrey, 0.0), 0.0);
            float tauBefore = A.tau;
            float3 xyzPrev = A.IVisNu;
            float3 xyzNext = xyzPrev * transGrey + sourceXYZ * emitWeight;
            if (!(isfinite(xyzNext.x) && isfinite(xyzNext.y) && isfinite(xyzNext.z))) {
                A.invalidSamples += 1u;
                continue;
            }
            A.IVisNu = max(xyzNext, float3(0.0)); // In precision direct-volume mode this stores linear XYZ.
            float3 dXYZ = max(sourceXYZ * emitWeight, float3(0.0));
            A.tau += dTauGrey;
            A.tauVis = float3(A.tau);
            volume_accum_note_transfer(A, jGreyY, max(aComGrey, 0.0), tauBefore, dTauGrey, r, ds, P);
            A.maxRho = max(A.maxRho, densityEff);
            A.maxThetae = max(A.maxThetae, T);
            A.maxEpsAbs = 1.0;
            A.maxABase = max(A.maxABase, max(aComGrey, 0.0));
            A.maxACool = 0.0;
            A.maxSource = max(A.maxSource, max(sourceXYZ.y, 0.0));
            A.maxSourceThermal = max(A.maxSourceThermal, max(sourceXYZ.y, 0.0));
            A.maxJThermal = max(A.maxJThermal, jGreyY);
            A.intJThermal += jGreyY * ds;
            A.intJThermalWeighted += jGreyY * densityEff * ds;
            A.intAlphaThermalPre += max(aComGrey, 0.0) * ds;
            A.intAlphaThermalPost += dTauGrey;
            A.maxThinWeight = max(A.maxThinWeight, clamp(densityEff, 0.0, 1.0));
            A.maxAlpha = max(A.maxAlpha, max(aComGrey, 0.0));
            A.maxJ = max(A.maxJ, jGreyY);
            A.maxI = max(A.maxI, max(A.IVisNu.y, 0.0));
            A.intIThermal = max(A.intIThermal, max(A.IVisNu.y, 0.0));
            if (dXYZ.y > 0.0) {
                volume_accum_add_sample(A, dXYZ.y, T, g, r, vrRatio, cloudSharp, pos, obs);
            }
            A.I = max(A.IVisNu.y, 0.0);
            if (!(A.tau < 24.0)) break;
            continue;
        }

        // Physical vertical opacity: Gaussian density ρ(z) ∝ exp(-z²/2H²).
        // This gives an optically thick midplane and optically thin corona,
        // replacing the top-hat from verticalEdgeGate that was used previously.
        float H_sigma   = max(P.he, 1e-6);
        float zOverH_sq = (pos.z / H_sigma) * (pos.z / H_sigma);
        float gaussVertical = exp(-0.5 * zOverH_sq);

        float emiss = densityEff
                    * mix(0.95, 2.10, clumpGate)
                    * pow(max(T / 6000.0, 1e-4), 2.4)
                    * 1.35;
        float dTau = min(tauScaleLegacy * densityEff * gaussVertical * ds, 2.4);
        float trans = exp(-A.tau);
        float contrib = trans * emiss * ds;
        if (contrib > 0.0) {
            volume_accum_add_sample(A, contrib, T, g, r, vrRatio, cloudSharp, pos, obs);
            A.I += contrib;
        }
        A.tau += dTau;
        if (!(A.tau < 24.0)) break;
    }
}

static inline void init_collision_info(thread CollisionInfo& info) {
    info.hit = 0;
    info.ct  = 0.0;
    info.T   = 0.0;
    info.terminalStatus = RayTerminalStatusUnset;
    info.v_disk = float4(0);
    info.direct_world = float4(0);
    info.noise = 0.0;
    info.emit_r_norm = 0.0;
    info.emit_phi = 0.0;
    info.emit_z_norm = 0.0;
}

// KS-GEO-PROD-CAND-1: source-free renderer candidate.
//
// This is the first Cartesian Kerr--Schild integrator reachable from the normal
// per-pixel dispatch graph.  Camera rays evolve toward the physical past, so
// the candidate uses the outgoing-KS chart, which is regular at the past
// horizon.  We represent it with the audited ingoing Cartesian primitives
// after the exact coordinate relabeling T'=-U and a'=-a:
//
//   U=t_BL-F(r), phi_out=phi_BL-G(r),
//   T'=-U, x+iy=(r-ia) exp(i phi_out).
//
// Its host admission policy permits only scientific ray-terminal maps.  It
// intentionally cannot commit a disk/source event or radiance, so selecting it
// cannot make a plausible beauty image hide an incomplete source-transfer
// cutover.  The established BL renderer remains the default.
//
// The exterior ObserverStateV1 adapter is temporary and explicit: the packed
// BL event/tetrad is transformed once per ray into Cartesian KS.  Integration
// thereafter evolves only the unprojected canonical (X^mu,P_mu) state.  No
// Delta inverse, Carter momentum reconstruction, q_T sign forcing, null-shell
// projection, or horizon excision occurs in the trajectory.
struct KSPrimaryCandidateObserverV1 {
    float4 event;
    float4 u;
    float4 right;
    float4 up;
    float4 back;
};

static inline float4 ks_primary_candidate_lower_v1(
    KerrKSCartMetric metric,
    float4 vector)
{
    return float4(dot(metric.cov0, vector), dot(metric.cov1, vector),
                  dot(metric.cov2, vector), dot(metric.cov3, vector));
}

static inline float ks_primary_candidate_metric_dot_v1(
    KerrKSCartMetric metric,
    float4 left,
    float4 right)
{
    return dot(left, ks_primary_candidate_lower_v1(metric, right));
}

static inline bool ks_primary_candidate_transform_bl_vector_v1(
    float4 eventBL,
    KerrKSBLShift shift,
    KerrKSSpatialChart chart,
    float4 vectorBL,
    float horizonRadius,
    thread float4& vectorKS)
{
    if (!all(isfinite(eventBL)) || !all(isfinite(vectorBL)) ||
        !isfinite(horizonRadius)) {
        return false;
    }
    float timeTerm = shift.timeRadialDerivative * vectorBL.y;
    float phiTerm = shift.phiRadialDerivative * vectorBL.y;
    float timeResult = -vectorBL.x + timeTerm;
    float phiResult = vectorBL.w - phiTerm;
    float timeNumerator = abs(vectorBL.x) + abs(timeTerm);
    float phiNumerator = abs(vectorBL.w) + abs(phiTerm);
    float timeCondition = timeNumerator == 0.0
        ? 1.0
        : (timeResult == 0.0
            ? INFINITY : timeNumerator / abs(timeResult));
    float phiCondition = phiNumerator == 0.0
        ? 1.0
        : (phiResult == 0.0
            ? INFINITY : phiNumerator / abs(phiResult));
    float horizonClearance = eventBL.y - horizonRadius;
    float horizonCondition = horizonClearance == 0.0
        ? INFINITY
        : (abs(eventBL.y) + abs(horizonRadius)) /
            abs(horizonClearance);
    float conditionNumber = max(
        max(timeCondition, phiCondition), horizonCondition
    );
    float estimatedRelativeRoundoff =
        8.0 * KerrKSBLBridgeFloatEpsilon * conditionNumber;
    if (!isfinite(conditionNumber) ||
        !isfinite(estimatedRelativeRoundoff) ||
        estimatedRelativeRoundoff >
            KerrKSBLBridgeMaxEstimatedRelativeRoundoff) {
        return false;
    }
    float4 spherical = float4(
        timeResult,
        vectorBL.y,
        vectorBL.z,
        phiResult
    );
    float3 spatial =
        spherical.y * chart.dCartesianDr +
        spherical.z * chart.dCartesianDTheta +
        spherical.w * chart.dCartesianDPhi;
    vectorKS = float4(spherical.x, spatial);
    return all(isfinite(vectorKS));
}

static inline bool ks_primary_candidate_observer_from_bl_v1(
    ObserverStateV1 O,
    float a,
    float mass,
    thread KSPrimaryCandidateObserverV1& out,
    thread KerrKSCartMetric& metric)
{
    if (!observer_state_v1_valid(O) ||
        (O.header.w & ObserverFlagExactAxisLimit) != 0u ||
        !(mass > 0.0) || !isfinite(a) || abs(a) >= mass ||
        abs(O.scales.y - a / mass) >
            64.0 * FLT_EPSILON * max(1.0, abs(a / mass))) {
        return false;
    }

    KerrKSBLShift shift;
    if (!kerr_ks_bl_shift(O.eventBL.y, a, mass, shift)) return false;
    float integrationSpin = -a;
    float horizonRadius = mass + sqrt(
        kerr_compensated_product_sum(mass, mass, -a, a)
    );
    float sphericalPhi = O.eventBL.w - shift.phiShift;
    KerrKSSpatialChart chart;
    if (!kerr_ks_spherical_spatial_chart(
            O.eventBL.y, O.eventBL.z, sphericalPhi,
            integrationSpin, mass, chart)) {
        return false;
    }

    float sinPhi = sin(sphericalPhi);
    float cosPhi = cos(sphericalPhi);
    float3 xyz = float3(
        chart.sinTheta *
            fma(O.eventBL.y, cosPhi, -integrationSpin * sinPhi),
        chart.sinTheta *
            fma(O.eventBL.y, sinPhi,  integrationSpin * cosPhi),
        O.eventBL.y * chart.cosTheta
    );
    out.event = float4(-O.eventBL.x + shift.timeShift, xyz);

    if (!ks_primary_candidate_transform_bl_vector_v1(
            O.eventBL, shift, chart, O.uBL, horizonRadius, out.u) ||
        !ks_primary_candidate_transform_bl_vector_v1(
            O.eventBL, shift, chart, O.eRightBL, horizonRadius,
            out.right) ||
        !ks_primary_candidate_transform_bl_vector_v1(
            O.eventBL, shift, chart, O.eUpBL, horizonRadius, out.up) ||
        !ks_primary_candidate_transform_bl_vector_v1(
            O.eventBL, shift, chart, O.eBackBL, horizonRadius,
            out.back)) {
        return false;
    }

    KerrKSCartGeometry geometry;
    if (!kerr_ks_cartesian_geometry(
            out.event.yzw, integrationSpin, mass, geometry)) {
        return false;
    }
    metric = kerr_ks_cartesian_metric(geometry);
    if (!kerr_ks_cartesian_metric_finite(metric)) return false;

    float4 basis[4] = {out.u, out.right, out.up, out.back};
    const float diagonal[4] = {-1.0, 1.0, 1.0, 1.0};
    float gramMaximum = 0.0;
    for (uint row = 0u; row < 4u; ++row) {
        for (uint column = 0u; column < 4u; ++column) {
            float expected = row == column ? diagonal[row] : 0.0;
            gramMaximum = max(
                gramMaximum,
                abs(ks_primary_candidate_metric_dot_v1(
                    metric, basis[row], basis[column]) - expected)
            );
        }
    }
    float metricDeterminant = determinant(float4x4(
        metric.cov0, metric.cov1, metric.cov2, metric.cov3
    ));
    float tetradDeterminant = determinant(float4x4(
        out.u, out.right, out.up, out.back
    ));
    float handedness = metricDeterminant < 0.0
        ? sqrt(-metricDeterminant) * tetradDeterminant
        : NAN;
    float rootOnePlusF = sqrt(1.0 + geometry.f);
    float4 sliceNormal = float4(
        rootOnePlusF,
        -geometry.f * geometry.n / rootOnePlusF
    );
    float futureOrientation = ks_primary_candidate_metric_dot_v1(
        metric, out.u, sliceNormal
    );
    constexpr float tetradTolerance = 5.0e-4;
    // T' reverses the coordinate time orientation and the coordinate
    // four-volume orientation.  A physical future-directed tetrad therefore
    // has positive contraction with the audited +T' slice normal and
    // determinant handedness -1 in these relabeled coordinates.
    return all(isfinite(out.event)) &&
           all(isfinite(out.u)) && all(isfinite(out.right)) &&
           all(isfinite(out.up)) && all(isfinite(out.back)) &&
           isfinite(metricDeterminant) && isfinite(handedness) &&
           isfinite(futureOrientation) && futureOrientation > 0.0 &&
           gramMaximum <= tetradTolerance &&
           abs(handedness + 1.0) <= tetradTolerance;
}

static inline void ks_primary_candidate_empty_event_v1(
    KerrKSCartState parent,
    thread KerrKSCartEventCandidate& out)
{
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
    out.state = parent;
}

constant uint KSPrimaryEventCertNoneV1 = 1u;
constant uint KSPrimaryEventCertEventV1 = 2u;
constant uint KSPrimaryEventCertAmbiguousV1 = 3u;
constant uint KSPrimaryEventKindHorizonV1 = 1u;
constant uint KSPrimaryEventKindEscapeV1 = 2u;
constant uint KSPrimaryEventCertificatePathNoneV1 = 0u;
constant uint KSPrimaryEventCertificatePathFastRootFreeV1 = 1u;
constant uint KSPrimaryEventCertificatePathMonotoneV1 = 2u;

struct KSPrimaryIntervalV1 {
    float lo;
    float hi;
};

struct KSPrimaryHermiteComponentV1 {
    KSPrimaryIntervalV1 c0;
    KSPrimaryIntervalV1 c1;
    KSPrimaryIntervalV1 c2;
    KSPrimaryIntervalV1 c3;
    KSPrimaryIntervalV1 d0;
    KSPrimaryIntervalV1 d1;
    KSPrimaryIntervalV1 d2;
    KSPrimaryIntervalV1 positionHull;
    KSPrimaryIntervalV1 derivativeHull;
    KSPrimaryIntervalV1 secondDerivativeHull;
};

struct KSPrimarySurfaceCertificateV1 {
    uint status;
    ulong loNumerator;
    ulong hiNumerator;
    uint depth;
    uint valid;
};

struct KSPrimaryEventCertificateV1 {
    uint status;
    uint eventKind;
    ulong loNumerator;
    ulong hiNumerator;
    uint depth;
    uint valid;
};

static inline float ks_primary_interval_down_v1(float value) {
    if (!isfinite(value)) return NAN;
    float result = nextafter(value, -FLT_MAX);
    result = nextafter(result, -FLT_MAX);
    return result;
}

static inline float ks_primary_interval_up_v1(float value) {
    if (!isfinite(value)) return NAN;
    float result = nextafter(value, FLT_MAX);
    result = nextafter(result, FLT_MAX);
    return result;
}

static inline bool ks_primary_interval_finite_v1(
    KSPrimaryIntervalV1 value) {
    return isfinite(value.lo) && isfinite(value.hi) &&
           value.lo <= value.hi;
}

static inline KSPrimaryIntervalV1 ks_primary_interval_exact_v1(
    float value) {
    KSPrimaryIntervalV1 result;
    result.lo = value;
    result.hi = value;
    return result;
}

static inline bool ks_primary_interval_add_v1(
    KSPrimaryIntervalV1 a,
    KSPrimaryIntervalV1 b,
    thread KSPrimaryIntervalV1& out) {
    if (!ks_primary_interval_finite_v1(a) ||
        !ks_primary_interval_finite_v1(b)) return false;
    out.lo = ks_primary_interval_down_v1(a.lo + b.lo);
    out.hi = ks_primary_interval_up_v1(a.hi + b.hi);
    return ks_primary_interval_finite_v1(out);
}

static inline bool ks_primary_interval_sub_v1(
    KSPrimaryIntervalV1 a,
    KSPrimaryIntervalV1 b,
    thread KSPrimaryIntervalV1& out) {
    if (!ks_primary_interval_finite_v1(a) ||
        !ks_primary_interval_finite_v1(b)) return false;
    out.lo = ks_primary_interval_down_v1(a.lo - b.hi);
    out.hi = ks_primary_interval_up_v1(a.hi - b.lo);
    return ks_primary_interval_finite_v1(out);
}

static inline bool ks_primary_interval_mul_v1(
    KSPrimaryIntervalV1 a,
    KSPrimaryIntervalV1 b,
    thread KSPrimaryIntervalV1& out) {
    if (!ks_primary_interval_finite_v1(a) ||
        !ks_primary_interval_finite_v1(b)) return false;
    float p0 = a.lo * b.lo;
    float p1 = a.lo * b.hi;
    float p2 = a.hi * b.lo;
    float p3 = a.hi * b.hi;
    if (!isfinite(p0) || !isfinite(p1) ||
        !isfinite(p2) || !isfinite(p3)) return false;
    out.lo = ks_primary_interval_down_v1(
        min(min(p0, p1), min(p2, p3))
    );
    out.hi = ks_primary_interval_up_v1(
        max(max(p0, p1), max(p2, p3))
    );
    return ks_primary_interval_finite_v1(out);
}

static inline bool ks_primary_interval_square_v1(
    KSPrimaryIntervalV1 value,
    thread KSPrimaryIntervalV1& out) {
    if (!ks_primary_interval_finite_v1(value)) return false;
    if (value.lo <= 0.0 && value.hi >= 0.0) {
        float endpointMaximum =
            max(value.lo * value.lo, value.hi * value.hi);
        if (!isfinite(endpointMaximum)) return false;
        out.lo = 0.0;
        out.hi = ks_primary_interval_up_v1(endpointMaximum);
        return ks_primary_interval_finite_v1(out);
    }
    return ks_primary_interval_mul_v1(value, value, out);
}

static inline KSPrimaryIntervalV1 ks_primary_interval_hull4_v1(
    KSPrimaryIntervalV1 a,
    KSPrimaryIntervalV1 b,
    KSPrimaryIntervalV1 c,
    KSPrimaryIntervalV1 d) {
    KSPrimaryIntervalV1 result;
    result.lo = min(min(a.lo, b.lo), min(c.lo, d.lo));
    result.hi = max(max(a.hi, b.hi), max(c.hi, d.hi));
    return result;
}

static inline bool ks_primary_interval_strict_positive_v1(
    KSPrimaryIntervalV1 value) {
    return ks_primary_interval_finite_v1(value) && value.lo > 0.0;
}

static inline bool ks_primary_interval_strict_negative_v1(
    KSPrimaryIntervalV1 value) {
    return ks_primary_interval_finite_v1(value) && value.hi < 0.0;
}

static inline bool ks_primary_hermite_component_v1(
    float value0,
    float value1,
    float derivative0,
    float derivative1,
    thread KSPrimaryHermiteComponentV1& out) {
    if (!isfinite(value0) || !isfinite(value1) ||
        !isfinite(derivative0) || !isfinite(derivative1)) {
        return false;
    }
    out.c0 = ks_primary_interval_exact_v1(value0);
    out.c3 = ks_primary_interval_exact_v1(value1);
    float oneThird = 1.0 / 3.0;
    KSPrimaryIntervalV1 third;
    third.lo = ks_primary_interval_down_v1(oneThird);
    third.hi = ks_primary_interval_up_v1(oneThird);
    KSPrimaryIntervalV1 derivative0Third;
    KSPrimaryIntervalV1 derivative1Third;
    if (!ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(derivative0),
            third, derivative0Third) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(derivative1),
            third, derivative1Third) ||
        !ks_primary_interval_add_v1(
            out.c0, derivative0Third, out.c1) ||
        !ks_primary_interval_sub_v1(
            out.c3, derivative1Third, out.c2)) {
        return false;
    }
    out.positionHull = ks_primary_interval_hull4_v1(
        out.c0, out.c1, out.c2, out.c3
    );
    KSPrimaryIntervalV1 middleDifference;
    KSPrimaryIntervalV1 middleDerivative;
    if (!ks_primary_interval_sub_v1(
            out.c2, out.c1, middleDifference) ||
        !ks_primary_interval_mul_v1(
            middleDifference,
            ks_primary_interval_exact_v1(3.0),
            middleDerivative)) {
        return false;
    }
    out.d0 = ks_primary_interval_exact_v1(derivative0);
    out.d1 = middleDerivative;
    out.d2 = ks_primary_interval_exact_v1(derivative1);
    out.derivativeHull.lo =
        min(out.d0.lo, min(out.d1.lo, out.d2.lo));
    out.derivativeHull.hi =
        max(out.d0.hi, max(out.d1.hi, out.d2.hi));
    KSPrimaryIntervalV1 second0Difference;
    KSPrimaryIntervalV1 second1Difference;
    KSPrimaryIntervalV1 second0;
    KSPrimaryIntervalV1 second1;
    if (!ks_primary_interval_sub_v1(
            out.d1, out.d0, second0Difference) ||
        !ks_primary_interval_sub_v1(
            out.d2, out.d1, second1Difference) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(2.0),
            second0Difference, second0) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(2.0),
            second1Difference, second1)) {
        return false;
    }
    out.secondDerivativeHull.lo = min(second0.lo, second1.lo);
    out.secondDerivativeHull.hi = max(second0.hi, second1.hi);
    return ks_primary_interval_finite_v1(out.positionHull) &&
           ks_primary_interval_finite_v1(out.derivativeHull) &&
           ks_primary_interval_finite_v1(out.secondDerivativeHull);
}

static inline bool ks_primary_interval_lerp_v1(
    KSPrimaryIntervalV1 a,
    KSPrimaryIntervalV1 b,
    KSPrimaryIntervalV1 fraction,
    thread KSPrimaryIntervalV1& out) {
    KSPrimaryIntervalV1 oneMinus;
    KSPrimaryIntervalV1 first;
    KSPrimaryIntervalV1 second;
    if (!ks_primary_interval_sub_v1(
            ks_primary_interval_exact_v1(1.0),
            fraction, oneMinus) ||
        !ks_primary_interval_mul_v1(oneMinus, a, first) ||
        !ks_primary_interval_mul_v1(fraction, b, second) ||
        !ks_primary_interval_add_v1(first, second, out)) {
        return false;
    }
    return true;
}

static inline bool ks_primary_hermite_evaluate_v1(
    KSPrimaryHermiteComponentV1 component,
    float fractionValue,
    thread KSPrimaryIntervalV1& out) {
    if (!isfinite(fractionValue) ||
        fractionValue < 0.0 || fractionValue > 1.0) return false;
    KSPrimaryIntervalV1 fraction =
        ks_primary_interval_exact_v1(fractionValue);
    KSPrimaryIntervalV1 level10;
    KSPrimaryIntervalV1 level11;
    KSPrimaryIntervalV1 level12;
    KSPrimaryIntervalV1 level20;
    KSPrimaryIntervalV1 level21;
    return ks_primary_interval_lerp_v1(
               component.c0, component.c1, fraction, level10) &&
           ks_primary_interval_lerp_v1(
               component.c1, component.c2, fraction, level11) &&
           ks_primary_interval_lerp_v1(
               component.c2, component.c3, fraction, level12) &&
           ks_primary_interval_lerp_v1(
               level10, level11, fraction, level20) &&
           ks_primary_interval_lerp_v1(
               level11, level12, fraction, level21) &&
           ks_primary_interval_lerp_v1(
               level20, level21, fraction, out);
}

static inline bool ks_primary_hermite_derivative_evaluate_v1(
    KSPrimaryHermiteComponentV1 component,
    float fractionValue,
    thread KSPrimaryIntervalV1& out) {
    if (!isfinite(fractionValue) ||
        fractionValue < 0.0 || fractionValue > 1.0) return false;
    KSPrimaryIntervalV1 fraction =
        ks_primary_interval_exact_v1(fractionValue);
    KSPrimaryIntervalV1 level0;
    KSPrimaryIntervalV1 level1;
    return ks_primary_interval_lerp_v1(
               component.d0, component.d1, fraction, level0) &&
           ks_primary_interval_lerp_v1(
               component.d1, component.d2, fraction, level1) &&
           ks_primary_interval_lerp_v1(
               level0, level1, fraction, out);
}

static inline bool ks_primary_surface_value_v1(
    KSPrimaryIntervalV1 x,
    KSPrimaryIntervalV1 y,
    KSPrimaryIntervalV1 z,
    float spin,
    float surfaceRadius,
    thread KSPrimaryIntervalV1& out) {
    KSPrimaryIntervalV1 x2;
    KSPrimaryIntervalV1 y2;
    KSPrimaryIntervalV1 z2;
    KSPrimaryIntervalV1 rho2;
    KSPrimaryIntervalV1 temporary;
    KSPrimaryIntervalV1 spin2;
    KSPrimaryIntervalV1 radius2;
    KSPrimaryIntervalV1 radial;
    KSPrimaryIntervalV1 first;
    KSPrimaryIntervalV1 second;
    if (!ks_primary_interval_square_v1(x, x2) ||
        !ks_primary_interval_square_v1(y, y2) ||
        !ks_primary_interval_square_v1(z, z2) ||
        !ks_primary_interval_add_v1(x2, y2, temporary) ||
        !ks_primary_interval_add_v1(temporary, z2, rho2) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(spin),
            ks_primary_interval_exact_v1(spin), spin2) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(surfaceRadius),
            ks_primary_interval_exact_v1(surfaceRadius), radius2) ||
        !ks_primary_interval_add_v1(radius2, spin2, temporary) ||
        !ks_primary_interval_sub_v1(temporary, rho2, radial) ||
        !ks_primary_interval_mul_v1(radius2, radial, first) ||
        !ks_primary_interval_mul_v1(spin2, z2, second) ||
        !ks_primary_interval_sub_v1(first, second, out)) {
        return false;
    }
    return true;
}

static inline bool ks_primary_surface_derivative_from_values_v1(
    KSPrimaryIntervalV1 x,
    KSPrimaryIntervalV1 y,
    KSPrimaryIntervalV1 z,
    KSPrimaryIntervalV1 dx,
    KSPrimaryIntervalV1 dy,
    KSPrimaryIntervalV1 dz,
    float spin,
    float surfaceRadius,
    thread KSPrimaryIntervalV1& out) {
    KSPrimaryIntervalV1 xdx;
    KSPrimaryIntervalV1 ydy;
    KSPrimaryIntervalV1 zdz;
    KSPrimaryIntervalV1 dotPositionDerivative;
    KSPrimaryIntervalV1 temporary;
    KSPrimaryIntervalV1 radius2;
    KSPrimaryIntervalV1 spin2;
    KSPrimaryIntervalV1 radialTerm;
    KSPrimaryIntervalV1 spinTerm;
    if (!ks_primary_interval_mul_v1(
            x, dx, xdx) ||
        !ks_primary_interval_mul_v1(
            y, dy, ydy) ||
        !ks_primary_interval_mul_v1(
            z, dz, zdz) ||
        !ks_primary_interval_add_v1(xdx, ydy, temporary) ||
        !ks_primary_interval_add_v1(
            temporary, zdz, dotPositionDerivative) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(surfaceRadius),
            ks_primary_interval_exact_v1(surfaceRadius), radius2) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(spin),
            ks_primary_interval_exact_v1(spin), spin2) ||
        !ks_primary_interval_mul_v1(
            radius2, dotPositionDerivative, radialTerm) ||
        !ks_primary_interval_mul_v1(spin2, zdz, spinTerm) ||
        !ks_primary_interval_add_v1(
            radialTerm, spinTerm, temporary) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(-2.0),
            temporary, out)) {
        return false;
    }
    return true;
}

static inline bool ks_primary_surface_second_derivative_v1(
    KSPrimaryHermiteComponentV1 x,
    KSPrimaryHermiteComponentV1 y,
    KSPrimaryHermiteComponentV1 z,
    float spin,
    float surfaceRadius,
    thread KSPrimaryIntervalV1& out) {
    KSPrimaryIntervalV1 dx2;
    KSPrimaryIntervalV1 dy2;
    KSPrimaryIntervalV1 dz2;
    KSPrimaryIntervalV1 xddx;
    KSPrimaryIntervalV1 yddy;
    KSPrimaryIntervalV1 zddz;
    KSPrimaryIntervalV1 velocitySquared;
    KSPrimaryIntervalV1 positionSecond;
    KSPrimaryIntervalV1 temporary;
    KSPrimaryIntervalV1 radius2;
    KSPrimaryIntervalV1 spin2;
    KSPrimaryIntervalV1 radialTerm;
    KSPrimaryIntervalV1 spinTerm;
    KSPrimaryIntervalV1 zTerm;
    if (!ks_primary_interval_square_v1(x.derivativeHull, dx2) ||
        !ks_primary_interval_square_v1(y.derivativeHull, dy2) ||
        !ks_primary_interval_square_v1(z.derivativeHull, dz2) ||
        !ks_primary_interval_add_v1(dx2, dy2, temporary) ||
        !ks_primary_interval_add_v1(
            temporary, dz2, velocitySquared) ||
        !ks_primary_interval_mul_v1(
            x.positionHull, x.secondDerivativeHull, xddx) ||
        !ks_primary_interval_mul_v1(
            y.positionHull, y.secondDerivativeHull, yddy) ||
        !ks_primary_interval_mul_v1(
            z.positionHull, z.secondDerivativeHull, zddz) ||
        !ks_primary_interval_add_v1(xddx, yddy, temporary) ||
        !ks_primary_interval_add_v1(
            temporary, zddz, positionSecond) ||
        !ks_primary_interval_add_v1(
            velocitySquared, positionSecond, temporary) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(surfaceRadius),
            ks_primary_interval_exact_v1(surfaceRadius), radius2) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(spin),
            ks_primary_interval_exact_v1(spin), spin2) ||
        !ks_primary_interval_mul_v1(
            radius2, temporary, radialTerm) ||
        !ks_primary_interval_add_v1(dz2, zddz, zTerm) ||
        !ks_primary_interval_mul_v1(spin2, zTerm, spinTerm) ||
        !ks_primary_interval_add_v1(
            radialTerm, spinTerm, temporary) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(-2.0),
            temporary, out)) {
        return false;
    }
    return true;
}

static inline bool ks_primary_surface_derivative_v1(
    KSPrimaryHermiteComponentV1 x,
    KSPrimaryHermiteComponentV1 y,
    KSPrimaryHermiteComponentV1 z,
    float spin,
    float surfaceRadius,
    thread KSPrimaryIntervalV1& out) {
    KSPrimaryIntervalV1 xMid;
    KSPrimaryIntervalV1 yMid;
    KSPrimaryIntervalV1 zMid;
    KSPrimaryIntervalV1 dxMid;
    KSPrimaryIntervalV1 dyMid;
    KSPrimaryIntervalV1 dzMid;
    KSPrimaryIntervalV1 derivativeMid;
    KSPrimaryIntervalV1 secondDerivative;
    if (!ks_primary_hermite_evaluate_v1(x, 0.5, xMid) ||
        !ks_primary_hermite_evaluate_v1(y, 0.5, yMid) ||
        !ks_primary_hermite_evaluate_v1(z, 0.5, zMid) ||
        !ks_primary_hermite_derivative_evaluate_v1(x, 0.5, dxMid) ||
        !ks_primary_hermite_derivative_evaluate_v1(y, 0.5, dyMid) ||
        !ks_primary_hermite_derivative_evaluate_v1(z, 0.5, dzMid) ||
        !ks_primary_surface_derivative_from_values_v1(
            xMid, yMid, zMid, dxMid, dyMid, dzMid,
            spin, surfaceRadius, derivativeMid) ||
        !ks_primary_surface_second_derivative_v1(
            x, y, z, spin, surfaceRadius, secondDerivative)) {
        return false;
    }
    float secondMaximum =
        max(abs(secondDerivative.lo), abs(secondDerivative.hi));
    if (!isfinite(secondMaximum)) return false;
    KSPrimaryIntervalV1 variation;
    variation.lo = ks_primary_interval_down_v1(-0.5 * secondMaximum);
    variation.hi = ks_primary_interval_up_v1(0.5 * secondMaximum);
    return ks_primary_interval_add_v1(derivativeMid, variation, out);
}

static inline void ks_primary_surface_certificate_init_v1(
    thread KSPrimarySurfaceCertificateV1& out) {
    out.status = KSPrimaryEventCertAmbiguousV1;
    out.loNumerator = 0ul;
    out.hiNumerator = 0ul;
    out.depth = 0u;
    out.valid = 0u;
}

static inline bool ks_primary_certify_one_surface_v1(
    KSPrimaryHermiteComponentV1 x,
    KSPrimaryHermiteComponentV1 y,
    KSPrimaryHermiteComponentV1 z,
    float spin,
    float surfaceRadius,
    uint eventKind,
    uint targetDepth,
    thread KSPrimarySurfaceCertificateV1& out) {
    ks_primary_surface_certificate_init_v1(out);
    if ((eventKind != KSPrimaryEventKindHorizonV1 &&
         eventKind != KSPrimaryEventKindEscapeV1) ||
        targetDepth == 0u || targetDepth > 23u) {
        return false;
    }
    KSPrimaryIntervalV1 hullValue;
    if (!ks_primary_surface_value_v1(
            x.positionHull, y.positionHull, z.positionHull,
            spin, surfaceRadius, hullValue)) return false;
    bool outsideHull =
        eventKind == KSPrimaryEventKindHorizonV1
        ? ks_primary_interval_strict_negative_v1(hullValue)
        : ks_primary_interval_strict_positive_v1(hullValue);
    if (outsideHull) {
        out.status = KSPrimaryEventCertNoneV1;
        return true;
    }

    KSPrimaryIntervalV1 startValue;
    KSPrimaryIntervalV1 endValue;
    if (!ks_primary_surface_value_v1(
            x.c0, y.c0, z.c0, spin, surfaceRadius, startValue) ||
        !ks_primary_surface_value_v1(
            x.c3, y.c3, z.c3, spin, surfaceRadius, endValue)) {
        return false;
    }
    bool startOutside =
        eventKind == KSPrimaryEventKindHorizonV1
        ? ks_primary_interval_strict_negative_v1(startValue)
        : ks_primary_interval_strict_positive_v1(startValue);
    if (!startOutside) {
        out.depth = 1u;
        return true;
    }

    KSPrimaryIntervalV1 derivative;
    if (!ks_primary_surface_derivative_v1(
            x, y, z, spin, surfaceRadius, derivative)) return false;
    // Keep the production-lightweight path inside the same compiled
    // mutation surface as the general certificate.  This branch exists only
    // so the negative-control suite can prove that derivative orientation is
    // actually load bearing; normal builds retain the strict interval test.
#if defined(BH_KS_CERT_EVENT_MUTATE_SKIP_DERIVATIVE_ORIENTATION) && \
    (BH_KS_CERT_EVENT_MUTATE_SKIP_DERIVATIVE_ORIENTATION)
    bool monotone = true;
#else
    bool monotone =
        eventKind == KSPrimaryEventKindHorizonV1
        ? ks_primary_interval_strict_positive_v1(derivative)
        : ks_primary_interval_strict_negative_v1(derivative);
#endif
    if (!monotone) {
        out.depth = 2u;
        return true;
    }
    bool endOutside =
        eventKind == KSPrimaryEventKindHorizonV1
        ? ks_primary_interval_strict_negative_v1(endValue)
        : ks_primary_interval_strict_positive_v1(endValue);
    if (endOutside) {
        out.status = KSPrimaryEventCertNoneV1;
        return true;
    }
    bool endAcross =
        eventKind == KSPrimaryEventKindHorizonV1
        ? ks_primary_interval_strict_positive_v1(endValue)
        : ks_primary_interval_strict_negative_v1(endValue);
    if (!endAcross) {
        out.depth = 3u;
        return true;
    }

    ulong numerator = 0ul;
    uint depth = 0u;
    for (; depth < targetDepth; ++depth) {
        ulong middleNumerator = numerator * 2ul + 1ul;
        uint middleDepth = depth + 1u;
        float fraction =
            float(middleNumerator) * exp2(-float(middleDepth));
        KSPrimaryIntervalV1 middleX;
        KSPrimaryIntervalV1 middleY;
        KSPrimaryIntervalV1 middleZ;
        KSPrimaryIntervalV1 middleValue;
        if (!ks_primary_hermite_evaluate_v1(
                x, fraction, middleX) ||
            !ks_primary_hermite_evaluate_v1(
                y, fraction, middleY) ||
            !ks_primary_hermite_evaluate_v1(
                z, fraction, middleZ) ||
            !ks_primary_surface_value_v1(
                middleX, middleY, middleZ,
                spin, surfaceRadius, middleValue)) {
            return false;
        }
        bool middleOutside =
            eventKind == KSPrimaryEventKindHorizonV1
            ? ks_primary_interval_strict_negative_v1(middleValue)
            : ks_primary_interval_strict_positive_v1(middleValue);
        bool middleAcross =
            eventKind == KSPrimaryEventKindHorizonV1
            ? ks_primary_interval_strict_positive_v1(middleValue)
            : ks_primary_interval_strict_negative_v1(middleValue);
        if (middleOutside) {
            numerator = numerator * 2ul + 1ul;
        } else if (middleAcross) {
            numerator = numerator * 2ul;
        } else {
            // Strict global monotonicity plus oppositely oriented endpoint
            // signs already proves exactly one represented-Hermite root in
            // the current dyadic cell.  If outward interval arithmetic cannot
            // classify the midpoint, retain that coarser certified cell
            // instead of discarding the proof.  The fresh fractional-DP5
            // commit below independently refines and orients the physical
            // trial path before any terminal is accepted.
            out.status = KSPrimaryEventCertEventV1;
            out.loNumerator = numerator;
            out.hiNumerator = numerator + 1ul;
            out.depth = depth;
            out.valid = 1u;
            return true;
        }
    }
    out.status = KSPrimaryEventCertEventV1;
    out.loNumerator = numerator;
    out.hiNumerator = numerator + 1ul;
    out.depth = targetDepth;
    out.valid = 1u;
    return true;
}

static inline bool ks_primary_surface_bracket_before_v1(
    KSPrimarySurfaceCertificateV1 first,
    KSPrimarySurfaceCertificateV1 second) {
    uint depth = max(first.depth, second.depth);
    ulong firstHi = first.hiNumerator << (depth - first.depth);
    ulong secondLo = second.loNumerator << (depth - second.depth);
    return firstHi < secondLo;
}

static inline bool ks_primary_certify_events_v1(
    float3 position0,
    float3 position1,
    float3 derivative0,
    float3 derivative1,
    float spin,
    float horizonRadius,
    float escapeRadius,
    uint targetDepth,
    thread KSPrimaryEventCertificateV1& out,
    thread uint& certificatePath) {
    out.status = KSPrimaryEventCertAmbiguousV1;
    out.eventKind = 0u;
    out.loNumerator = 0ul;
    out.hiNumerator = 0ul;
    out.depth = 0u;
    out.valid = 0u;
    certificatePath = KSPrimaryEventCertificatePathNoneV1;
    if (!all(isfinite(position0)) || !all(isfinite(position1)) ||
        !all(isfinite(derivative0)) || !all(isfinite(derivative1)) ||
        !isfinite(spin) || !(horizonRadius > 0.0) ||
        !(escapeRadius > horizonRadius) ||
        !isfinite(horizonRadius) || !isfinite(escapeRadius)) {
        return false;
    }
    KSPrimaryHermiteComponentV1 x;
    KSPrimaryHermiteComponentV1 y;
    KSPrimaryHermiteComponentV1 z;
    if (!ks_primary_hermite_component_v1(
            position0.x, position1.x,
            derivative0.x, derivative1.x, x) ||
        !ks_primary_hermite_component_v1(
            position0.y, position1.y,
            derivative0.y, derivative1.y, y) ||
        !ks_primary_hermite_component_v1(
            position0.z, position1.z,
            derivative0.z, derivative1.z, z)) {
        return false;
    }

    // The control-hull Euclidean radius inequalities are sufficient for both
    // Kerr terminal surfaces and avoid any surface polynomial work far away.
    KSPrimaryIntervalV1 x2;
    KSPrimaryIntervalV1 y2;
    KSPrimaryIntervalV1 z2;
    KSPrimaryIntervalV1 rho2;
    KSPrimaryIntervalV1 temporary;
    KSPrimaryIntervalV1 spin2;
    KSPrimaryIntervalV1 horizon2;
    KSPrimaryIntervalV1 escape2;
    KSPrimaryIntervalV1 horizonLimit;
    KSPrimaryIntervalV1 horizonMargin;
    KSPrimaryIntervalV1 escapeMargin;
    if (!ks_primary_interval_square_v1(x.positionHull, x2) ||
        !ks_primary_interval_square_v1(y.positionHull, y2) ||
        !ks_primary_interval_square_v1(z.positionHull, z2) ||
        !ks_primary_interval_add_v1(x2, y2, temporary) ||
        !ks_primary_interval_add_v1(temporary, z2, rho2) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(spin),
            ks_primary_interval_exact_v1(spin), spin2) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(horizonRadius),
            ks_primary_interval_exact_v1(horizonRadius), horizon2) ||
        !ks_primary_interval_mul_v1(
            ks_primary_interval_exact_v1(escapeRadius),
            ks_primary_interval_exact_v1(escapeRadius), escape2) ||
        !ks_primary_interval_add_v1(
            horizon2, spin2, horizonLimit) ||
        !ks_primary_interval_sub_v1(
            rho2, horizonLimit, horizonMargin) ||
        !ks_primary_interval_sub_v1(
            escape2, rho2, escapeMargin)) {
        return false;
    }
    if (ks_primary_interval_strict_positive_v1(horizonMargin) &&
        ks_primary_interval_strict_positive_v1(escapeMargin)) {
        out.status = KSPrimaryEventCertNoneV1;
        certificatePath = KSPrimaryEventCertificatePathFastRootFreeV1;
        return true;
    }

    certificatePath = KSPrimaryEventCertificatePathMonotoneV1;
    KSPrimarySurfaceCertificateV1 horizon;
    KSPrimarySurfaceCertificateV1 escape;
    if (!ks_primary_certify_one_surface_v1(
            x, y, z, spin, horizonRadius,
            KSPrimaryEventKindHorizonV1, targetDepth, horizon) ||
        !ks_primary_certify_one_surface_v1(
            x, y, z, spin, escapeRadius,
            KSPrimaryEventKindEscapeV1, targetDepth, escape)) {
        return false;
    }
    if (horizon.status == KSPrimaryEventCertAmbiguousV1 ||
        escape.status == KSPrimaryEventCertAmbiguousV1) {
        return true;
    }
    bool horizonEvent =
        horizon.status == KSPrimaryEventCertEventV1 &&
        horizon.valid != 0u;
    bool escapeEvent =
        escape.status == KSPrimaryEventCertEventV1 &&
        escape.valid != 0u;
    if (!horizonEvent && !escapeEvent) {
        out.status = KSPrimaryEventCertNoneV1;
        return true;
    }
    KSPrimarySurfaceCertificateV1 selected;
    uint selectedKind = 0u;
    if (horizonEvent && escapeEvent) {
        if (ks_primary_surface_bracket_before_v1(horizon, escape)) {
            selected = horizon;
            selectedKind = KSPrimaryEventKindHorizonV1;
        } else if (ks_primary_surface_bracket_before_v1(
                       escape, horizon)) {
            selected = escape;
            selectedKind = KSPrimaryEventKindEscapeV1;
        } else {
            return true;
        }
    } else if (horizonEvent) {
        selected = horizon;
        selectedKind = KSPrimaryEventKindHorizonV1;
    } else {
        selected = escape;
        selectedKind = KSPrimaryEventKindEscapeV1;
    }
    out.status = KSPrimaryEventCertEventV1;
    out.eventKind = selectedKind;
    out.loNumerator = selected.loNumerator;
    out.hiNumerator = selected.hiNumerator;
    out.depth = selected.depth;
    out.valid = 1u;
    return true;
}

static inline bool ks_primary_dyadic_float_enclosure_v1(
    KSPrimaryEventCertificateV1 certificate,
    thread float& lo,
    thread float& hi) {
    if (certificate.valid == 0u ||
        certificate.loNumerator >= certificate.hiNumerator ||
        certificate.depth > 23u) {
        return false;
    }
    // targetDepth <= 23 keeps both dyadic numerators exactly representable in
    // binary32.  Expand the converted endpoints outward by two ULPs so the
    // direct-DP5 commit cannot narrow the certified rational bracket through
    // a conversion-rounding accident.  Keep this helper local to the
    // lightweight production path: importing the probe-only general
    // certificate ABI here would enlarge every renderer translation unit.
    float scale = exp2(-float(certificate.depth));
    float rawLo = float(certificate.loNumerator) * scale;
    float rawHi = float(certificate.hiNumerator) * scale;
    if (!isfinite(rawLo) || !isfinite(rawHi)) return false;
    lo = max(0.0, nextafter(nextafter(rawLo, -FLT_MAX), -FLT_MAX));
    hi = min(1.0, nextafter(nextafter(rawHi, FLT_MAX), FLT_MAX));
    return isfinite(lo) && isfinite(hi) && lo < hi;
}

static inline bool ks_primary_candidate_direct_certified_event_v1(
    KerrKSCartState parent,
    float parentStep,
    float integrationSpin,
    float mass,
    KSPrimaryEventCertificateV1 certificate,
    float horizonRadius,
    float escapeRadius,
    float eventRadiusTolerance,
    float absoluteTolerance,
    float relativeTolerance,
    float hamiltonianCap,
    float initialPT,
    float initialPPhi,
    float momentumScale,
    float killingCap,
    float initialKillingTensor,
    float killingTensorScale,
    float killingTensorCap,
    thread KerrKSCartEventCandidate& out)
{
    ks_primary_candidate_empty_event_v1(parent, out);
    if (certificate.status != KSPrimaryEventCertEventV1 ||
        certificate.valid == 0u ||
        (certificate.eventKind != KSPrimaryEventKindHorizonV1 &&
         certificate.eventKind != KSPrimaryEventKindEscapeV1)) {
        return false;
    }
    float lower = 0.0;
    float upper = 0.0;
    if (!ks_primary_dyadic_float_enclosure_v1(
            certificate, lower, upper)) {
        return false;
    }

    KerrKSCartState lowerState;
    KerrKSCartState upperState;
    float lowerError = 0.0;
    float upperError = 0.0;
    float lowerH = 0.0;
    float upperH = 0.0;
    float lowerPT = 0.0;
    float upperPT = 0.0;
    float lowerPPhi = 0.0;
    float upperPPhi = 0.0;
    float lowerK = 0.0;
    float upperK = 0.0;
    if (!kerr_ks_cartesian_direct_fractional_dp5(
            parent, parentStep, lower, integrationSpin, mass,
            absoluteTolerance, absoluteTolerance, relativeTolerance,
            hamiltonianCap, initialPT, initialPPhi, momentumScale,
            killingCap, initialKillingTensor, killingTensorScale,
            killingTensorCap, lowerState, lowerError, lowerH,
            lowerPT, lowerPPhi, lowerK) ||
        !kerr_ks_cartesian_direct_fractional_dp5(
            parent, parentStep, upper, integrationSpin, mass,
            absoluteTolerance, absoluteTolerance, relativeTolerance,
            hamiltonianCap, initialPT, initialPPhi, momentumScale,
            killingCap, initialKillingTensor, killingTensorScale,
            killingTensorCap, upperState, upperError, upperH,
            upperPT, upperPPhi, upperK)) {
        return false;
    }
    out.evaluations = 2u;
    out.maxTrialError = max(lowerError, upperError);
    out.maxNormalizedHamiltonian = max(lowerH, upperH);
    out.maxNormalizedPTDrift = max(lowerPT, upperPT);
    out.maxNormalizedPPhiDrift = max(lowerPPhi, upperPPhi);
    out.maxNormalizedKillingTensorDrift = max(lowerK, upperK);

    float surfaceRadius =
        certificate.eventKind == KSPrimaryEventKindHorizonV1
        ? horizonRadius : escapeRadius;
    float lowerResidual = 0.0;
    float upperResidual = 0.0;
    float lowerRadius = 0.0;
    float upperRadius = 0.0;
    if (!kerr_ks_cartesian_radius_residual(
            lowerState, integrationSpin, surfaceRadius,
            lowerResidual, lowerRadius) ||
        !kerr_ks_cartesian_radius_residual(
            upperState, integrationSpin, surfaceRadius,
            upperResidual, upperRadius)) {
        return false;
    }
    bool oriented =
        certificate.eventKind == KSPrimaryEventKindHorizonV1
        ? (lowerResidual > 0.0 && upperResidual <= 0.0)
        : (lowerResidual < 0.0 && upperResidual >= 0.0);
    if (!oriented) return false;

    constexpr uint directRefinementBudget = 32u;
    for (uint iteration = 0u;
         iteration < directRefinementBudget; ++iteration) {
        float middle = 0.5 * (lower + upper);
        if (!(middle > lower && middle < upper)) break;
        KerrKSCartState middleState;
        float middleError = 0.0;
        float middleH = 0.0;
        float middlePT = 0.0;
        float middlePPhi = 0.0;
        float middleK = 0.0;
        if (!kerr_ks_cartesian_direct_fractional_dp5(
                parent, parentStep, middle, integrationSpin, mass,
                absoluteTolerance, absoluteTolerance, relativeTolerance,
                hamiltonianCap, initialPT, initialPPhi, momentumScale,
                killingCap, initialKillingTensor, killingTensorScale,
                killingTensorCap, middleState, middleError, middleH,
                middlePT, middlePPhi, middleK)) {
            return false;
        }
        out.evaluations += 1u;
        out.rootIterations += 1u;
        out.maxTrialError = max(out.maxTrialError, middleError);
        out.maxNormalizedHamiltonian =
            max(out.maxNormalizedHamiltonian, middleH);
        out.maxNormalizedPTDrift =
            max(out.maxNormalizedPTDrift, middlePT);
        out.maxNormalizedPPhiDrift =
            max(out.maxNormalizedPPhiDrift, middlePPhi);
        out.maxNormalizedKillingTensorDrift =
            max(out.maxNormalizedKillingTensorDrift, middleK);
        float middleResidual = 0.0;
        float middleRadius = 0.0;
        if (!kerr_ks_cartesian_radius_residual(
                middleState, integrationSpin, surfaceRadius,
                middleResidual, middleRadius)) {
            return false;
        }
        bool leftOwns =
            certificate.eventKind == KSPrimaryEventKindHorizonV1
            ? (lowerResidual > 0.0 && middleResidual <= 0.0)
            : (lowerResidual < 0.0 && middleResidual >= 0.0);
        bool rightOwns =
            certificate.eventKind == KSPrimaryEventKindHorizonV1
            ? (middleResidual > 0.0 && upperResidual <= 0.0)
            : (middleResidual < 0.0 && upperResidual >= 0.0);
        if (leftOwns) {
            upper = middle;
            upperState = middleState;
            upperResidual = middleResidual;
            upperError = middleError;
        } else if (rightOwns) {
            lower = middle;
            lowerState = middleState;
            lowerResidual = middleResidual;
            lowerError = middleError;
        } else {
            return false;
        }
    }

    bool useLower = abs(lowerResidual) <= abs(upperResidual);
    float selectedFraction = useLower ? lower : upper;
    KerrKSCartState selectedState =
        useLower ? lowerState : upperState;
    float selectedResidual =
        useLower ? lowerResidual : upperResidual;
    float selectedError = useLower ? lowerError : upperError;
    if (abs(selectedResidual) > eventRadiusTolerance) return false;

    KerrKSCartState freshState;
    float freshError = 0.0;
    float freshH = 0.0;
    float freshPT = 0.0;
    float freshPPhi = 0.0;
    float freshK = 0.0;
    if (!kerr_ks_cartesian_direct_fractional_dp5(
            parent, parentStep, selectedFraction,
            integrationSpin, mass,
            absoluteTolerance, absoluteTolerance, relativeTolerance,
            hamiltonianCap, initialPT, initialPPhi, momentumScale,
            killingCap, initialKillingTensor, killingTensorScale,
            killingTensorCap, freshState, freshError, freshH,
            freshPT, freshPPhi, freshK) ||
        !all(as_type<uint4>(freshState.X) ==
             as_type<uint4>(selectedState.X)) ||
        !all(as_type<uint4>(freshState.P) ==
             as_type<uint4>(selectedState.P)) ||
        as_type<uint>(freshError) != as_type<uint>(selectedError)) {
        return false;
    }
    out.evaluations += 1u;
    out.maxTrialError = max(out.maxTrialError, freshError);
    out.maxNormalizedHamiltonian =
        max(out.maxNormalizedHamiltonian, freshH);
    out.maxNormalizedPTDrift =
        max(out.maxNormalizedPTDrift, freshPT);
    out.maxNormalizedPPhiDrift =
        max(out.maxNormalizedPPhiDrift, freshPPhi);
    out.maxNormalizedKillingTensorDrift =
        max(out.maxNormalizedKillingTensorDrift, freshK);
    out.found = 1u;
    out.fraction = selectedFraction;
    out.residual = selectedResidual;
    out.bracketLeft = lower;
    out.bracketRight = upper;
    out.state = freshState;
    return true;
}

static inline bool trace_ks_cartesian_primary_candidate_v1(
    constant Params& P,
    ObserverStateV1 O,
    float x,
    float y,
    thread CollisionInfo& info)
{
    init_collision_info(info);
    float jx = P.motionBlurParams.z;
    float jy = P.motionBlurParams.w;
    float3 dir = normalize(
        (x + jx) * P.planeX + (y + jy) * P.planeY - P.d * P.z
    );
    if (!all(isfinite(dir))) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 1.0;
        return false;
    }
    info.direct_world = float4(-dir, 0.0);

    const float mass = 1.0;
    float a = P.spin;
    float integrationSpin = -a;
    KSPrimaryCandidateObserverV1 observer;
    KerrKSCartMetric observerMetric;
    if (!ks_primary_candidate_observer_from_bl_v1(
            O, a, mass, observer, observerMetric)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 2.0;
        return false;
    }

    float3 nLocal = normalize(float3(
        dot(dir, P.planeX), dot(dir, P.planeY), dot(dir, P.z)
    ));
    if (!all(isfinite(nLocal))) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 3.0;
        return false;
    }
    float4 q = -observer.u +
        nLocal.x * observer.right +
        nLocal.y * observer.up +
        nLocal.z * observer.back;
    float4 p = ks_primary_candidate_lower_v1(observerMetric, q);
    float qObserver = dot(p, observer.u);
    float qNull = dot(p, q);
    float launchScale = max(dot(abs(p), abs(q)), FLT_MIN);
    constexpr float launchTolerance = 2.0e-4;
    if (!all(isfinite(q)) || !all(isfinite(p)) ||
        !(qObserver > 0.0) ||
        abs(qObserver - 1.0) >
            launchTolerance * max(abs(qObserver), 1.0) ||
        abs(qNull) > launchTolerance * launchScale) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 4.0;
        return false;
    }

    KerrKSCartState state = kerr_ks_cart_state(observer.event, p);
    // KSPrimaryCandidateTerminalV2 binds the exact binary32 canonical launch
    // state actually consumed by the integrator.  The external comparator
    // must not reconstruct these eight components from camera metadata.
    info.v_disk = state.X;
    info.direct_world = state.P;
    KerrKSCartGeometry initialGeometry;
    if (!kerr_ks_cartesian_geometry(
            state.X.yzw, integrationSpin, mass, initialGeometry)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 5.0;
        return false;
    }
    float initialTwoH =
        kerr_ks_cartesian_two_hamiltonian(state, initialGeometry);
    float initialScale =
        kerr_ks_cartesian_hamiltonian_scale(state, initialGeometry);
    float initialPT = state.P.x;
    float initialPPhi = kerr_ks_cartesian_p_phi(state);
    float initialKillingTensor = 0.0;
    float killingTensorScale = 0.0;
    if (!kerr_ks_cartesian_killing_tensor_k_v1(
            state, integrationSpin, mass, initialKillingTensor,
            killingTensorScale)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 6.0;
        return false;
    }
    float momentumScale = max(
        max(length(state.P), abs(initialPPhi)), FLT_MIN
    );
    float relativeTolerance = max(P.kerrTol, 1.0e-6);
    float absoluteTolerance = max(
        1.0e-7, 0.1 * relativeTolerance
    );
    float hamiltonianCap = min(
        2.0e-3, max(2.0e-4, 16.0 * relativeTolerance)
    );
    float killingCap = hamiltonianCap;
    float killingTensorCap = hamiltonianCap;
    if (!(initialScale > 0.0) || !isfinite(initialTwoH) ||
        abs(initialTwoH) / initialScale > hamiltonianCap) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 6.0;
        return false;
    }

    float horizonRadicand = kerr_compensated_product_sum(
        mass, mass, -a, a
    );
    float massLengthMeters = 0.5 * P.rs;
    float escapeRadius = trace_outer_escape_radius_for_observer_m(
        P, O.eventBL.y * massLengthMeters
    ) / max(massLengthMeters, 1.0e-12);
    float horizonRadius = mass + sqrt(horizonRadicand);
    constexpr float eventRadiusTolerance = 2.0e-5;
    if (!(horizonRadicand > 0.0) ||
        !(initialGeometry.r > horizonRadius + eventRadiusTolerance) ||
        !(escapeRadius > initialGeometry.r + eventRadiusTolerance) ||
        !isfinite(escapeRadius)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 7.0;
        return false;
    }

    float h = max(P.h, 1.0e-6);
    // Near-extremal event brackets can require another decade below the
    // legacy 1e-3 initial-step floor.  Reducing h_min resolves the declared
    // invariant/event contract instead of relaxing either cap.
    float hMin = max(min(P.h * 0.0001, 1.0e-5), 1.0e-7);
    float hMax = max(P.h * 8.0, hMin);
    int stepMultiplier = max(P.kerrSubsteps, 1);
    int targetSteps = min(P.maxSteps * stepMultiplier, 40000);
    int accepted = 0;
    int rejected = 0;
    int attempts = 0;
    int attemptBudget = max(targetSteps * 12, 1);
    float affine = 0.0;
    float lastAttemptedH = h;
    float maxEmbeddedError = 0.0;
    float maxNormalizedHamiltonian = abs(initialTwoH) / initialScale;
    float maxNormalizedPTDrift = 0.0;
    float maxNormalizedPPhiDrift = 0.0;
    float maxNormalizedKillingTensorDrift = 0.0;
    info.terminalStatus = RayTerminalStatusStepLimit;

    while (accepted < targetSteps && attempts < attemptBudget) {
        attempts += 1;
        KerrKSCartDP5Trial trial;
        bool trialValid = kerr_ks_cartesian_dp5_trial(
            state, h, integrationSpin, mass,
            absoluteTolerance, absoluteTolerance,
            relativeTolerance, trial
        );
        KerrKSCartAdaptiveDecision decision;
        if (!kerr_ks_cartesian_adaptive_decision(
                trialValid, trialValid ? trial.errorNorm : 0.0,
                h, hMin, hMax, decision)) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            info.noise = 8.0;
            break;
        }
        lastAttemptedH = h;
        if (decision.accepted == 0u) {
            rejected += 1;
            float previousH = h;
            h = decision.nextStep;
            if (abs(previousH) <= hMin * 1.0001 &&
                abs(h) <= hMin * 1.0001) {
                info.terminalStatus =
                    RayTerminalStatusAdaptiveRejectLimit;
                info.noise = 8.0;
                break;
            }
            continue;
        }

        KerrKSCartState parent = state;
        float parentStep = h;

        KerrKSCartGeometry trialGeometry;
        if (!kerr_ks_cartesian_geometry(
                trial.state5.X.yzw, integrationSpin, mass,
                trialGeometry)) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            info.noise = 9.0;
            break;
        }
        float trialTwoH =
            kerr_ks_cartesian_two_hamiltonian(trial.state5, trialGeometry);
        float trialScale =
            kerr_ks_cartesian_hamiltonian_scale(trial.state5, trialGeometry);
        float normalizedHamiltonian = abs(trialTwoH) / trialScale;
        float normalizedPTDrift =
            abs(trial.state5.P.x - initialPT) / momentumScale;
        float normalizedPPhiDrift =
            abs(kerr_ks_cartesian_p_phi(trial.state5) - initialPPhi) /
            momentumScale;
        float trialKillingTensor = 0.0;
        float trialKillingTensorScale = 0.0;
        bool trialKillingTensorValid =
            kerr_ks_cartesian_killing_tensor_k_v1(
                trial.state5, integrationSpin, mass,
                trialKillingTensor, trialKillingTensorScale
            );
        float normalizedKillingTensorDrift =
            trialKillingTensorValid
            ? abs(trialKillingTensor - initialKillingTensor) /
                killingTensorScale
            : 3.402823466e38;
        if (!(trialScale > 0.0) || !isfinite(normalizedHamiltonian) ||
            !isfinite(normalizedPTDrift) ||
            !isfinite(normalizedPPhiDrift) ||
            !isfinite(normalizedKillingTensorDrift)) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            // Candidate-only failure payload.  The generic host terminal
            // sampler already decodes these lanes as
            // {stage,H/(scale),p_phi drift}; p_T is identically conserved by
            // the stationary Cartesian-KS Hamiltonian RHS and remains covered
            // by the branch condition above.  The generic terminal recorder
            // owns emit_r_norm, so keep the nontrivial drift in direct_world.z.
            // Preserving the exact
            // failed values avoids weakening a conservation gate merely to
            // make the terminal map complete.
            info.noise = 10.0;
            break;
        }
        if (normalizedHamiltonian > hamiltonianCap ||
            normalizedPTDrift > killingCap ||
            normalizedPPhiDrift > killingCap ||
            normalizedKillingTensorDrift > killingTensorCap) {
            // A state that violates a conserved quantity is not an accepted
            // step.  Retry the unchanged parent at a smaller affine step;
            // never project H, p_T, or p_phi back to their launch values.
            rejected += 1;
            float previousH = h;
            h = copysign(max(0.5 * abs(h), hMin), h);
            if (abs(previousH) <= hMin * 1.0001 &&
                abs(h) <= hMin * 1.0001) {
                info.terminalStatus =
                    RayTerminalStatusAdaptiveRejectLimit;
                info.noise = 10.0;
                break;
            }
            continue;
        }

        // The bounded scan used by the first candidate could miss an even
        // number of crossings inside one scan cell.  Every accepted segment
        // now first receives an interval certificate over its represented
        // binary32 cubic-Hermite position interpolant.  This is deliberately
        // not described as a proof for the unknown continuum geodesic.
        KerrKSCartRHS parentRHS;
        KerrKSCartRHS endpointRHS;
        KSPrimaryEventCertificateV1 eventCertificate;
        uint eventCertificatePath =
            KSPrimaryEventCertificatePathNoneV1;
        constexpr uint eventCertificateTargetDepth = 20u;
        bool endpointRHSValid =
            kerr_ks_cartesian_dp5_stage_rhs(
                parent, integrationSpin, mass, parentRHS) &&
            kerr_ks_cartesian_dp5_stage_rhs(
                trial.state5, integrationSpin, mass, endpointRHS);
        float3 hermiteDerivative0 = endpointRHSValid
            ? parentStep * parentRHS.dX.yzw : float3(0.0);
        float3 hermiteDerivative1 = endpointRHSValid
            ? parentStep * endpointRHS.dX.yzw : float3(0.0);
        bool eventCertificateCallValid =
            endpointRHSValid &&
            ks_primary_certify_events_v1(
                parent.X.yzw, trial.state5.X.yzw,
                hermiteDerivative0, hermiteDerivative1,
                integrationSpin, horizonRadius, escapeRadius,
                eventCertificateTargetDepth, eventCertificate,
                eventCertificatePath
            );
        bool eventCertificateResolved =
            eventCertificateCallValid &&
            (eventCertificate.status == KSPrimaryEventCertNoneV1 ||
             (eventCertificate.status == KSPrimaryEventCertEventV1 &&
              eventCertificate.valid != 0u &&
              (eventCertificate.eventKind ==
                   KSPrimaryEventKindHorizonV1 ||
               eventCertificate.eventKind ==
                   KSPrimaryEventKindEscapeV1)));

        KerrKSCartEventCandidate horizonCandidate;
        KerrKSCartEventCandidate escapeCandidate;
        ks_primary_candidate_empty_event_v1(parent, horizonCandidate);
        ks_primary_candidate_empty_event_v1(parent, escapeCandidate);
        bool directEventResolved = true;
        if (eventCertificateResolved &&
            eventCertificate.status == KSPrimaryEventCertEventV1) {
            KerrKSCartEventCandidate selectedCertificateCandidate;
            directEventResolved =
                ks_primary_candidate_direct_certified_event_v1(
                    parent, parentStep, integrationSpin, mass,
                    eventCertificate, horizonRadius, escapeRadius,
                    eventRadiusTolerance, absoluteTolerance,
                    relativeTolerance, hamiltonianCap,
                    initialPT, initialPPhi, momentumScale,
                    killingCap, initialKillingTensor,
                    killingTensorScale, killingTensorCap,
                    selectedCertificateCandidate
                );
            if (directEventResolved &&
                eventCertificate.eventKind ==
                    KSPrimaryEventKindHorizonV1) {
                horizonCandidate = selectedCertificateCandidate;
            } else if (directEventResolved &&
                       eventCertificate.eventKind ==
                           KSPrimaryEventKindEscapeV1) {
                escapeCandidate = selectedCertificateCandidate;
            } else {
                directEventResolved = false;
            }
        }
        if (!eventCertificateResolved || !directEventResolved) {
            // Ambiguous interval arithmetic or a direct bracket evaluation
            // that violates the embedded-error/invariant contracts leaves the
            // segment unresolved.  Retry the untouched parent at half step
            // and fail closed at h_min.
            rejected += 1;
            float previousH = h;
            h = copysign(max(0.5 * abs(h), hMin), h);
            if (abs(previousH) <= hMin * 1.0001 &&
                abs(h) <= hMin * 1.0001) {
                info.terminalStatus =
                    RayTerminalStatusAdaptiveRejectLimit;
                // Preserve the fail-closed split in the terminal diagnostic:
                // 11 = the represented Hermite segment was not certified;
                // 17 = it was certified, but fresh fractional DP5 did not
                // reproduce an oriented terminal bracket under the declared
                // error and invariant caps.
                info.noise =
                    eventCertificateResolved ? 17.0 : 11.0;
                break;
            }
            continue;
        }

        // Only an embedded-error, invariant, and event-evaluation accepted
        // segment contributes to committed-step telemetry.
        accepted += 1;
        maxEmbeddedError = max(
            maxEmbeddedError,
            max(trial.errorNorm,
                max(horizonCandidate.maxTrialError,
                    escapeCandidate.maxTrialError))
        );
        maxNormalizedHamiltonian = max(
            maxNormalizedHamiltonian,
            max(normalizedHamiltonian,
                max(horizonCandidate.maxNormalizedHamiltonian,
                    escapeCandidate.maxNormalizedHamiltonian))
        );
        maxNormalizedPTDrift = max(
            maxNormalizedPTDrift,
            max(normalizedPTDrift,
                max(horizonCandidate.maxNormalizedPTDrift,
                    escapeCandidate.maxNormalizedPTDrift))
        );
        maxNormalizedPPhiDrift = max(
            maxNormalizedPPhiDrift,
            max(normalizedPPhiDrift,
                max(horizonCandidate.maxNormalizedPPhiDrift,
                    escapeCandidate.maxNormalizedPPhiDrift))
        );
        maxNormalizedKillingTensorDrift = max(
            maxNormalizedKillingTensorDrift,
            max(normalizedKillingTensorDrift,
                max(
                    horizonCandidate.maxNormalizedKillingTensorDrift,
                    escapeCandidate.maxNormalizedKillingTensorDrift
                ))
        );

        bool hasHorizon = horizonCandidate.found != 0u;
        bool hasEscape = escapeCandidate.found != 0u;
        if (hasHorizon || hasEscape) {
            KerrKSCartEventCandidate selected;
            uint terminal = RayTerminalStatusUnset;
            if (hasHorizon && hasEscape) {
                if (horizonCandidate.fraction <
                    escapeCandidate.fraction) {
                    selected = horizonCandidate;
                    terminal = RayTerminalStatusHorizonCapture;
                } else if (escapeCandidate.fraction <
                           horizonCandidate.fraction) {
                    selected = escapeCandidate;
                    terminal = RayTerminalStatusOuterEscape;
                } else {
                    info.terminalStatus = RayTerminalStatusInvalidState;
                    info.noise = 12.0;
                    break;
                }
            } else if (hasHorizon) {
                selected = horizonCandidate;
                terminal = RayTerminalStatusHorizonCapture;
            } else {
                selected = escapeCandidate;
                terminal = RayTerminalStatusOuterEscape;
            }
            state = selected.state;
            affine += parentStep * selected.fraction;
            if (terminal == RayTerminalStatusOuterEscape &&
                !(state.P.x < 0.0)) {
                info.terminalStatus = RayTerminalStatusInvalidState;
                info.noise = 13.0;
            } else {
                info.terminalStatus = terminal;
            }
            h = decision.nextStep;
            break;
        }

        state = trial.state5;
        affine += parentStep;
        h = decision.nextStep;
    }

    if (info.terminalStatus == RayTerminalStatusStepLimit &&
        attempts >= attemptBudget && accepted < targetSteps) {
        info.terminalStatus = RayTerminalStatusAdaptiveRejectLimit;
        info.noise = 15.0;
    } else if (info.terminalStatus == RayTerminalStatusStepLimit) {
        info.noise = 16.0;
    }

    KerrKSCartGeometry finalGeometry;
    float finalRadius = 0.0;
    if (kerr_ks_cartesian_geometry(
            state.X.yzw, integrationSpin, mass, finalGeometry)) {
        finalRadius = finalGeometry.r;
    } else if (info.terminalStatus != RayTerminalStatusInvalidState) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 14.0;
    }
    info.ct = max(finalRadius, 0.0);
    info.T = max(maxNormalizedHamiltonian, 0.0);
    info.emit_r_norm = max(maxNormalizedKillingTensorDrift, 0.0);
    info.emit_phi = max(maxEmbeddedError, 0.0);
    info.emit_z_norm = max(affine, 0.0);
    if (info.terminalStatus == RayTerminalStatusHorizonCapture ||
        info.terminalStatus == RayTerminalStatusOuterEscape) {
        info.noise = max(maxNormalizedPPhiDrift, maxNormalizedPTDrift);
    }
    return false;
}

// ---------------------------------------------------------------------------
// GEO-KS production razor-thin surface (Params.kerrChartMode == 1).
//
// Primary rays are integrated in the horizon-regular outgoing Cartesian
// Kerr--Schild chart of the validated source-free candidate above: the same
// observer launch, unprojected DP5(4) controller, H / p_T / p_phi / Killing-
// tensor caps and horizon/escape event certificate.  The chart has no
// coordinate singularity on the polar axis, so the Boyer--Lindquist pole
// failures (theta clamp, flyby rescue) do not arise.
//
// The razor-thin disk is the KS plane z = 0, on which the Kerr radius is
// r^2 = x^2 + y^2 - a^2.  Every simple root of the represented cubic-Hermite
// z(s) in (0,1] is enumerated over its monotone pieces, then confirmed and
// refined only with fresh fractional DP5 states from the untouched parent
// (never by interpolation).  A piece whose surrogate and direct signs
// disagree, or a direct state that violates a conservation cap, leaves the
// segment unresolved: the parent is retried at half step and the ray fails
// closed at h_min.  Off-support crossings pass through.  As for the candidate,
// this certifies the represented step, not the continuum geodesic.
//
// At the event the state is mapped to Boyer--Lindquist, which is regular on
// the equatorial plane, and committed through
// trace_commit_kerr_refined_surface_hit, the same function the BL tracer
// uses.  The conserved constants map as q_t = -p_T' (T' = -t + T_s(r)) and
// q_phi = x p_y - y p_x, both normalized by q.u_obs = 1 at launch.
//
// Scope: FC_PHYSICS_MODE == 0 only (the dispatcher fails closed otherwise).
// Kerr a = 0 is routed through the Schwarzschild planar tracer upstream.
// ---------------------------------------------------------------------------

struct KerrKSInvariantGateV1 {
    float absoluteTolerance;
    float relativeTolerance;
    float hamiltonianCap;
    float initialPT;
    float initialPPhi;
    float momentumScale;
    float killingCap;
    float initialKillingTensor;
    float killingTensorScale;
    float killingTensorCap;
};

struct KerrKSPlaneRootsV1 {
    uint count;
    float3 s;
    float3 lo;
    float3 hi;
};

struct KerrKSPlaneEventV1 {
    uint found;
    float fraction;
    KerrKSCartState state;
    float maxTrialError;
    float maxNormalizedHamiltonian;
    float maxNormalizedPTDrift;
    float maxNormalizedPPhiDrift;
    float maxNormalizedKillingTensorDrift;
};

// Inverse of the launch map T' = -t + T_s(r), phi' = phi - Phi_s(r) used by
// ks_primary_candidate_observer_from_bl_v1.  Returns absolute BL t.
static inline bool trace_kerr_ks_bl_state_v1(KerrKSCartState state,
                                             float a,
                                             float integrationSpin,
                                             float mass,
                                             thread KerrState& bl)
{
    KerrKSChartDifferential zeroDifferential;
    zeroDifferential.dX = float4(0.0);
    KerrKSSphericalState spherical;
    KerrKSChartDifferential sphericalDifferential;
    KerrKSSpatialChart chart;
    if (!kerr_ks_cartesian_to_spherical(
            state, zeroDifferential, integrationSpin, mass,
            spherical, sphericalDifferential, chart)) {
        return false;
    }
    KerrKSBLShift shift;
    if (!kerr_ks_bl_shift(spherical.X.y, a, mass, shift)) return false;
    bl.t = shift.timeShift - spherical.X.x;
    bl.r = spherical.X.y;
    bl.theta = spherical.X.z;
    bl.phi = spherical.X.w + shift.phiShift;
    // p_r(BL) = p_r' + T_s'(r) p_T' - Phi_s'(r) p_phi'; p_theta is unchanged.
    bl.pr = spherical.P.y
          + shift.timeRadialDerivative * spherical.P.x
          - shift.phiRadialDerivative * spherical.P.w;
    bl.ptheta = spherical.P.z;
    return trace_kerr_state_finite(bl);
}

static inline float trace_kerr_ks_hermite_value_v1(float4 c, float s) {
    return fma(fma(fma(c.w, s, c.z), s, c.y), s, c.x);
}

// Simple roots in (0,1] of the represented cubic Hermite
// z(s) = h00 z0 + h10 m0 + h01 z1 + h11 m1, ascending, each with the monotone
// piece that brackets it.  A root at s = 0 belongs to the previous segment; a
// zero critical value is a tangency (grazing ray), not a crossing.
static inline KerrKSPlaneRootsV1 trace_kerr_ks_plane_roots_v1(float z0,
                                                              float z1,
                                                              float m0,
                                                              float m1)
{
    KerrKSPlaneRootsV1 out;
    out.count = 0u;
    out.s = float3(0.0);
    out.lo = float3(0.0);
    out.hi = float3(0.0);
    float4 c = float4(
        z0,
        m0,
        -3.0 * z0 - 2.0 * m0 + 3.0 * z1 - m1,
        2.0 * z0 + m0 - 2.0 * z1 + m1
    );
    if (!all(isfinite(c))) return out;

    float4 splits = float4(0.0, 1.0, 1.0, 1.0);
    uint splitCount = 1u;
    float qa = 3.0 * c.w;
    float qb = 2.0 * c.z;
    float qc = c.y;
    float2 critical = float2(2.0);
    uint criticalCount = 0u;
    float coefficientScale = abs(qa) + abs(qb) + abs(qc);
    if (abs(qa) > 1.0e-7 * coefficientScale) {
        float discriminant = qb * qb - 4.0 * qa * qc;
        if (discriminant > 0.0) {
            float q = -0.5 * (qb + copysign(sqrt(discriminant), qb));
            float r1 = q / qa;
            float r2 = (q != 0.0) ? qc / q : r1;
            critical = float2(min(r1, r2), max(r1, r2));
            criticalCount = 2u;
        } else if (discriminant == 0.0) {
            critical.x = -qb / (2.0 * qa);
            criticalCount = 1u;
        }
    } else if (qb != 0.0) {
        critical.x = -qc / qb;
        criticalCount = 1u;
    }
    for (uint i = 0u; i < criticalCount; ++i) {
        float s = critical[i];
        if (isfinite(s) && s > splits[splitCount - 1u] && s < 1.0) {
            splits[splitCount] = s;
            splitCount += 1u;
        }
    }
    splits[splitCount] = 1.0;
    splitCount += 1u;

    for (uint i = 0u; i + 1u < splitCount && out.count < 3u; ++i) {
        float lo = splits[i];
        float hi = splits[i + 1u];
        float flo = trace_kerr_ks_hermite_value_v1(c, lo);
        float fhi = trace_kerr_ks_hermite_value_v1(c, hi);
        if (flo == 0.0 || !isfinite(flo) || !isfinite(fhi)) continue;
        if (fhi != 0.0 && ((flo < 0.0) == (fhi < 0.0))) continue;
        float left = lo;
        float right = hi;
        float fLeft = flo;
        for (uint it = 0u; it < 40u; ++it) {
            float mid = 0.5 * (left + right);
            float fMid = trace_kerr_ks_hermite_value_v1(c, mid);
            if (fMid == 0.0) {
                left = mid;
                right = mid;
                break;
            }
            if ((fMid < 0.0) == (fLeft < 0.0)) {
                left = mid;
                fLeft = fMid;
            } else {
                right = mid;
            }
        }
        out.s[out.count] = 0.5 * (left + right);
        out.lo[out.count] = lo;
        out.hi[out.count] = hi;
        out.count += 1u;
    }
    return out;
}

// ---------------------------------------------------------------------------
// KS-VOL-1 (docs/realism/kerr_ks_volume_clouds_v1.md): certified entry/exit
// events of the mri-eddy-volume-v1 slab along one cubic Hermite segment.
//
// The emitting volume is V = { G < 0 } with
//   G(x) = max(|z| - zMaxInH H(r), rLo - r, r - rHi),
//   H(r) = r clamp(hScale max(1 - sqrt(rInH / r), 0) / r, hFloor, hCap),
// r the Kerr radius of the KS Cartesian point (same H as
// disk_mri_eddy_field_v1 when hScale = 1.5 mdot / eta).  G is Lipschitz in x:
//   |grad r|^2 = (r^4 + a^2 r^2) / (r^4 + a^2 z^2) <= 1 + a^2 / r^2,
//   |dH/dr| <= max(hCap, 0.5 hScale / rInH)   (H is a min/max of hFloor r,
//   hScale (1 - sqrt(rInH/r)) and hCap r).
// Along the surrogate x(s), |dG/ds| <= L follows from exact bounds of the
// quadratic dx/ds and of dH/dr over the interval's certified radius range
// (kerr_ks_slab_local_lipschitz_v1).  An interval [lo,hi] whose ends share a side is
// certified event-free by kerr_ks_slab_exclude_v1 (per-piece Lipschitz test
// with eps the declared binary32 evaluation bound of each piece).  Intervals are bisected (left
// first, so events come out ascending) down to 2^-KerrKSSlabMaxDepthV1.  A
// side change at that width is an event (refined by bisection); an
// unresolved same-side interval sets GRAZING and bounds the depth of any
// entry/exit pair it could hide by grazingMargin.  An interval whose only
// possible hidden pair is through |z| = z_max and shallower than
// KerrKSSlabGrazeDepthInHV1 H stops early the same way (rims never do).  The certificate is with
// respect to the Hermite surrogate; callers verify brackets with direct DP5
// states, as the thin route does.  Overflow, budget and invalid flags are
// fail-closed: the caller halves the step or terminates the ray.
struct KerrKSSlabShapeV1 {
    float a;
    float rLo;      // inner support radius (M)
    float rHi;      // outer support radius (M)
    float rInH;     // radius entering H(r) (M), > 0
    float hScale;   // 1.5 mdot / eta (M)
    float hFloor;   // H/r floor
    float hCap;     // H/r cap
    float zMaxInH;  // slab half-thickness in units of H
    float rFloor;   // lower bound on r along any traced segment (M), > 0
};

constant uint KerrKSSlabEventCapacityV1 = 8u;
constant uint KerrKSSlabMaxDepthV1 = 14u;
constant uint KerrKSSlabEvalBudgetV1 = 1024u;
constant uint KerrKSSlabRefineStepsV1 = 12u;
// Unresolved |z|-surface excursions shallower than this (units of H at the
// interval's lowest r; H is nondecreasing in r) are declared, not refined.
constant float KerrKSSlabGrazeDepthInHV1 = 0.01;
constant uint KerrKSSlabFlagStartInsideV1 = 1u << 0;
constant uint KerrKSSlabFlagEndInsideV1 = 1u << 1;
constant uint KerrKSSlabFlagGrazingV1 = 1u << 2;
constant uint KerrKSSlabFlagOverflowV1 = 1u << 3;
constant uint KerrKSSlabFlagBudgetV1 = 1u << 4;
constant uint KerrKSSlabFlagInvalidV1 = 1u << 5;

struct KerrKSSlabEventsV1 {
    uint count;
    uint flags;
    uint evaluations;
    uint entering;          // bit i: event i enters V (G goes + -> -)
    float s[8];
    float lipschitz;        // L actually used
    float grazingMargin;    // max hidden-excursion depth over GRAZING intervals (M)
    float g0;
    float g1;
};

static inline float kerr_ks_slab_scale_height_v1(float r, KerrKSSlabShapeV1 shape) {
    float hM = shape.hScale * max(1.0 - sqrt(shape.rInH / r), 0.0);
    return clamp(hM / r, shape.hFloor, shape.hCap) * r;
}

static inline bool kerr_ks_slab_point_v1(float4 cx, float4 cy, float4 cz,
                                         float s,
                                         KerrKSSlabShapeV1 shape,
                                         thread float& r,
                                         thread float& absZ) {
    float3 xyz = float3(trace_kerr_ks_hermite_value_v1(cx, s),
                        trace_kerr_ks_hermite_value_v1(cy, s),
                        trace_kerr_ks_hermite_value_v1(cz, s));
    float r2 = 0.0;
    float disc = 0.0;
    if (!kerr_ks_cartesian_radius(xyz, shape.a, r, r2, disc)) return false;
    // Every Lipschitz bound below assumes r >= rFloor along the segment;
    // an evaluated point under the floor (ring/horizon side) fails closed.
    if (!(r >= shape.rFloor)) return false;
    absZ = abs(xyz.z);
    return true;
}

// Pieces of G: (|z| - z_max(r), rLo - r, r - rHi).  G = max of the three.
static inline float3 kerr_ks_slab_pieces_v1(float r, float absZ,
                                            KerrKSSlabShapeV1 shape) {
    float zMax = shape.zMaxInH * kerr_ks_slab_scale_height_v1(r, shape);
    return float3(absZ - zMax, shape.rLo - r, r - shape.rHi);
}

static inline float kerr_ks_slab_max3_v1(float3 p) {
    return max(p.x, max(p.y, p.z));
}

// max over s in [lo,hi] of |d/ds (c.x + c.y s + c.z s^2 + c.w s^3)|.
static inline float kerr_ks_slab_derivative_bound_v1(float4 c, float lo, float hi) {
    float q0 = c.y;
    float q1 = 2.0 * c.z;
    float q2 = 3.0 * c.w;
    float m = max(abs(fma(fma(q2, lo, q1), lo, q0)),
                  abs(fma(fma(q2, hi, q1), hi, q0)));
    if (q2 != 0.0) {
        float sv = -q1 / (2.0 * q2);
        if (sv > lo && sv < hi) m = max(m, abs(fma(fma(q2, sv, q1), sv, q0)));
    }
    return m;
}

// Lipschitz bounds (.x for |z| - z_max, .y for both rim pieces) on [lo,hi]
// given r at both ends.  Every s in [lo,hi] lies within (hi-lo)/2 of an end,
// so r(s) is in [r1, r2] below.  On that range q = hM/r <=
// hScale max(1 - sqrt(rInH/r2), 0) / r1 =: qUp, and
//   dH/dr <= hFloor                                  if qUp <= hFloor,
//   dH/dr <= max(hFloor, hM'(max(r1, rInH)), hCap if qUp > hCap)  otherwise,
// with hM'(r) = 0.5 hScale sqrt(rInH) r^-1.5 decreasing in r.
// |dr/ds| uses the tighter of lr |X'| and the component form
//   dr/dx = x r^3 / D, dr/dy = y r^3 / D, dr/dz = z r (r^2 + a^2) / D,
//   D = r^4 + a^2 z^2 >= r^4,
// with |x|,|y|,|z| bounded on [lo,hi] by end values + (hi-lo)/2 |X'_i|.
// rMin returns r1, the certified lower bound of r on [lo,hi].
static inline float2 kerr_ks_slab_local_lipschitz_v1(float4 cx, float4 cy, float4 cz,
                                                     float lo, float hi,
                                                     float rl, float rh,
                                                     KerrKSSlabShapeV1 shape,
                                                     thread float& rMin) {
    float bx = kerr_ks_slab_derivative_bound_v1(cx, lo, hi);
    float by = kerr_ks_slab_derivative_bound_v1(cy, lo, hi);
    float bz = kerr_ks_slab_derivative_bound_v1(cz, lo, hi);
    float dX = sqrt(bx * bx + by * by + bz * bz);
    float lrRoot = sqrt(1.0 + (shape.a * shape.a) / (shape.rFloor * shape.rFloor));
    float hw = 0.5 * (hi - lo);
    float reach = hw * lrRoot * dX;
    float r1 = max(min(rl, rh) - reach, shape.rFloor);
    float r2 = max(max(rl, rh) + reach, r1);
    rMin = r1;
    float3 pLo = float3(trace_kerr_ks_hermite_value_v1(cx, lo),
                        trace_kerr_ks_hermite_value_v1(cy, lo),
                        trace_kerr_ks_hermite_value_v1(cz, lo));
    float3 pHi = float3(trace_kerr_ks_hermite_value_v1(cx, hi),
                        trace_kerr_ks_hermite_value_v1(cy, hi),
                        trace_kerr_ks_hermite_value_v1(cz, hi));
    float3 xm = max(abs(pLo), abs(pHi)) + hw * float3(bx, by, bz);
    float r1sq = r1 * r1;
    float r2sq = r2 * r2;
    float radial = r2 * (r2sq * (xm.x * bx + xm.y * by)
                         + (r2sq + shape.a * shape.a) * xm.z * bz) / (r1sq * r1sq);
    float lr = sqrt(1.0 + (shape.a * shape.a) / (r1 * r1));
    float drds = min(lr * dX, radial);
    float qUp = shape.hScale * max(1.0 - sqrt(shape.rInH / r2), 0.0) / r1;
    float lh = shape.hFloor;
    if (qUp > shape.hFloor) {
        float rq = max(r1, shape.rInH);
        lh = max(lh, 0.5 * shape.hScale * sqrt(shape.rInH) / (rq * sqrt(rq)));
        if (qUp > shape.hCap) lh = max(lh, shape.hCap);
    }
    float2 lip = float2(bz + shape.zMaxInH * lh * drds, drds);
#if defined(BH_KS_SLAB_EVENT_PROBE_MUTATE_LIPSCHITZ) && \
    (BH_KS_SLAB_EVENT_PROBE_MUTATE_LIPSCHITZ)
    return lip * 0.05;   // validation-only mutation: unsound bound
#else
    return lip * 1.001;  // covers rounding of the bound itself
#endif
}

// Same-side interval test.  Outside at both ends: certified if any piece is
// positive at both ends with |g(lo)| + |g(hi)| > L w + 2 eps.  Inside at both
// ends (all pieces negative): certified if every piece passes that test.
// Otherwise returns false and slack = 2 x the deepest excursion the interval
// could hide (G level).
static inline bool kerr_ks_slab_exclude_v1(float3 pl, float3 ph, bool inside,
                                           float2 lip, float width, float eps,
                                           thread float& slack) {
    float3 li = float3(lip.x, lip.y, lip.y) * width + 2.0 * eps;
    float3 si = li - (abs(pl) + abs(ph));
    if (inside) {
        slack = max(si.x, max(si.y, si.z));
        return slack < 0.0;
    }
    slack = max(lip.x, lip.y) * width + 2.0 * eps
          - (kerr_ks_slab_max3_v1(pl) + kerr_ks_slab_max3_v1(ph));
    for (uint i = 0u; i < 3u; ++i) {
        if (pl[i] > 0.0 && ph[i] > 0.0) {
            if (si[i] < 0.0) return true;
            slack = min(slack, si[i]);
        }
    }
    return slack < 0.0;
}

static inline float4 kerr_ks_slab_hermite_coefficients_v1(float x0, float x1,
                                                          float m0, float m1) {
    return float4(x0, m0,
                  -3.0 * x0 - 2.0 * m0 + 3.0 * x1 - m1,
                  2.0 * x0 + m0 - 2.0 * x1 + m1);
}

static inline KerrKSSlabEventsV1 kerr_ks_slab_events_v1(float4 cx,
                                                        float4 cy,
                                                        float4 cz,
                                                        KerrKSSlabShapeV1 shape) {
    KerrKSSlabEventsV1 out;
    out.count = 0u;
    out.flags = 0u;
    out.evaluations = 0u;
    out.entering = 0u;
    for (uint i = 0u; i < KerrKSSlabEventCapacityV1; ++i) out.s[i] = -1.0;
    out.lipschitz = 0.0;
    out.grazingMargin = 0.0;
    out.g0 = 0.0;
    out.g1 = 0.0;
    if (!all(isfinite(cx)) || !all(isfinite(cy)) || !all(isfinite(cz)) ||
        !(shape.rInH > 0.0) || !(shape.rFloor > 0.0) ||
        !(shape.hFloor > 0.0) || !(shape.hCap >= shape.hFloor) ||
        !(shape.hScale >= 0.0) || !(shape.zMaxInH > 0.0) ||
        !(shape.rHi > shape.rLo) || !isfinite(shape.a) || !isfinite(shape.rHi)) {
        out.flags |= KerrKSSlabFlagInvalidV1;
        return out;
    }
    // Declared binary32 evaluation bound of each piece (radius solve, H, |z|).
    float eps = 1.0e-5 * max(1.0, shape.rHi);

    float r0 = 0.0, z0 = 0.0, r1 = 0.0, z1 = 0.0;
    if (!kerr_ks_slab_point_v1(cx, cy, cz, 0.0, shape, r0, z0) ||
        !kerr_ks_slab_point_v1(cx, cy, cz, 1.0, shape, r1, z1)) {
        out.flags |= KerrKSSlabFlagInvalidV1;
        return out;
    }
    out.evaluations = 2u;
    out.g0 = kerr_ks_slab_max3_v1(kerr_ks_slab_pieces_v1(r0, z0, shape));
    out.g1 = kerr_ks_slab_max3_v1(kerr_ks_slab_pieces_v1(r1, z1, shape));
    float rootRMin = 0.0;
    float2 rootLip = kerr_ks_slab_local_lipschitz_v1(cx, cy, cz, 0.0, 1.0,
                                                     r0, r1, shape, rootRMin);
    out.lipschitz = max(rootLip.x, rootLip.y);
    if (!isfinite(out.lipschitz) || !isfinite(out.g0) || !isfinite(out.g1)) {
        out.flags |= KerrKSSlabFlagInvalidV1;
        return out;
    }
    if (out.g0 < 0.0) out.flags |= KerrKSSlabFlagStartInsideV1;
    if (out.g1 < 0.0) out.flags |= KerrKSSlabFlagEndInsideV1;

    float stLo[KerrKSSlabMaxDepthV1 + 2u];
    float stHi[KerrKSSlabMaxDepthV1 + 2u];
    float stRl[KerrKSSlabMaxDepthV1 + 2u];
    float stRh[KerrKSSlabMaxDepthV1 + 2u];
    float stZl[KerrKSSlabMaxDepthV1 + 2u];
    float stZh[KerrKSSlabMaxDepthV1 + 2u];
    uint stD[KerrKSSlabMaxDepthV1 + 2u];
    stLo[0] = 0.0; stHi[0] = 1.0; stRl[0] = r0; stRh[0] = r1;
    stZl[0] = z0; stZh[0] = z1; stD[0] = 0u;
    uint top = 1u;
    while (top > 0u) {
        top -= 1u;
        float lo = stLo[top];
        float hi = stHi[top];
        float rl = stRl[top];
        float rh = stRh[top];
        float zl = stZl[top];
        float zh = stZh[top];
        uint depth = stD[top];
        float3 pl = kerr_ks_slab_pieces_v1(rl, zl, shape);
        float3 ph = kerr_ks_slab_pieces_v1(rh, zh, shape);
        bool inLo = kerr_ks_slab_max3_v1(pl) < 0.0;
        bool inHi = kerr_ks_slab_max3_v1(ph) < 0.0;
        if (inLo == inHi) {
            // Both bounds hold on [lo,hi]; the root one also caps the local one.
            float rMin = rootRMin;
            float2 lip = rootLip;
            if (depth > 0u) {
                float localRMin = 0.0;
                lip = min(rootLip, kerr_ks_slab_local_lipschitz_v1(
                      cx, cy, cz, lo, hi, rl, rh, shape, localRMin));
                rMin = max(rootRMin, localRMin);
            }
            float slack = 0.0;
            if (kerr_ks_slab_exclude_v1(pl, ph, inLo, lip, hi - lo, eps, slack)) {
                continue;                              // certified event-free
            }
            // Declared grazing-depth stop, |z| piece only.  If the rim pieces
            // cannot change side here (inside: both certified negative;
            // outside: |z| - z_max positive at both ends), any hidden
            // entry/exit pair stays within depthZ of |z| = z_max.  Below
            // KerrKSSlabGrazeDepthInHV1 H, that sliver's density is at the
            // level of the declared 4H truncation, so it is not resolved.
            float3 si = float3(lip.x, lip.y, lip.y) * (hi - lo) + 2.0 * eps
                      - (abs(pl) + abs(ph));
            bool zOnly = inLo ? (si.y < 0.0 && si.z < 0.0)
                              : (pl.x > 0.0 && ph.x > 0.0);
            float depthZ = 0.5 * si.x;
            if (zOnly && depthZ <= KerrKSSlabGrazeDepthInHV1 *
                    kerr_ks_slab_scale_height_v1(rMin, shape)) {
                out.flags |= KerrKSSlabFlagGrazingV1;
                out.grazingMargin = max(out.grazingMargin, depthZ);
                continue;
            }
            // Declared evaluation-resolution stop, any piece.  Once the
            // interval's Lipschitz span is below the binary32 evaluation
            // bound eps, exclusion can only fail because a piece sits within
            // ~3 eps of zero at an end; subdividing cannot certify it (a ray
            // running along the rim r = rHi would exhaust the budget at
            // every step size).  Any hidden entry/exit pair then lies within
            // 3 eps of a boundary and is not resolved; the march samples
            // true states, so the only effect is an eps-thin sliver.
            if (max(lip.x, lip.y) * (hi - lo) <= eps) {
                out.flags |= KerrKSSlabFlagGrazingV1;
                out.grazingMargin = max(out.grazingMargin, 3.0 * eps);
                continue;
            }
            if (depth >= KerrKSSlabMaxDepthV1) {
                out.flags |= KerrKSSlabFlagGrazingV1;
                out.grazingMargin = max(out.grazingMargin, 0.5 * slack);
                continue;
            }
        } else if (depth >= KerrKSSlabMaxDepthV1) {
            if (out.count >= KerrKSSlabEventCapacityV1) {
                out.flags |= KerrKSSlabFlagOverflowV1;
                break;
            }
            float left = lo;
            float right = hi;
            for (uint it = 0u; it < KerrKSSlabRefineStepsV1; ++it) {
                float mid = 0.5 * (left + right);
                float rm = 0.0, zm = 0.0;
                if (!kerr_ks_slab_point_v1(cx, cy, cz, mid, shape, rm, zm)) {
                    out.flags |= KerrKSSlabFlagInvalidV1;
                    return out;
                }
                out.evaluations += 1u;
                bool inMid = kerr_ks_slab_max3_v1(
                    kerr_ks_slab_pieces_v1(rm, zm, shape)) < 0.0;
                if (inMid == inLo) left = mid; else right = mid;
            }
            out.s[out.count] = 0.5 * (left + right);
            if (inHi) out.entering |= 1u << out.count;
            out.count += 1u;
            continue;
        }
        if (out.evaluations >= KerrKSSlabEvalBudgetV1) {
            out.flags |= KerrKSSlabFlagBudgetV1;
            break;
        }
        float mid = 0.5 * (lo + hi);
        float rm = 0.0, zm = 0.0;
        if (!kerr_ks_slab_point_v1(cx, cy, cz, mid, shape, rm, zm)) {
            out.flags |= KerrKSSlabFlagInvalidV1;
            return out;
        }
        out.evaluations += 1u;
        // Right child below left child: the left half is examined first.
        stLo[top] = mid; stHi[top] = hi; stRl[top] = rm; stRh[top] = rh;
        stZl[top] = zm; stZh[top] = zh; stD[top] = depth + 1u;
        top += 1u;
        stLo[top] = lo; stHi[top] = mid; stRl[top] = rl; stRh[top] = rm;
        stZl[top] = zl; stZh[top] = zm; stD[top] = depth + 1u;
        top += 1u;
    }
    return out;
}

// ---------------------------------------------------------------------------
// KS-VOL-2 local sample (docs/realism/kerr_ks_volume_clouds_v1.md).
//
// Local physics of the mri-eddy volume layer at one KS Cartesian point.  The
// caller evaluates the shared dissipation field disk_mri_eddy_field_v1 at
// (r, phi_BL, retarded t) and T_NT(r) (disk_thin_surface_teff) exactly as the
// thin route does at its hit, and passes them in.  The sample therefore needs
// no PackedParams and a probe can compare it with binary64.  Lengths in M.
//
//   u = |z| / H(r),  k(u) = sqrt(2/pi) exp(-u^2/2),  gN = dn / sqrt(vn)
//   C(u)  = smoothstep(z_p - 0.35, z_p + 0.35, gN - (u/kappa_c)^2)   clumps
//         = 1   (porosity or sigma <= 1e-4, or field undefined: smooth)
//   alpha = tau0 w C(u) k(u) / H               fluid-frame, grey, 1/M
//   tau_z = tau0 w int_u^{zMaxInH} C k du'     column top down to |z|;
//                                              plane-parallel (declared)
//   T^4   = (3/4) T_eff^4 (tau_z + 2/3),  T_eff = T_NT F^(1/4)
//   F     = comp_mri_eddy_flux_factor_v1 of the same (dn, vn) (twin below)
// Kinematics: prograde equatorial circular orbit of the same Kerr r,
// Omega = 1/(r^1.5 + a), normalised at the point's own (r, theta).  BL
// u^mu = u^t (1, 0, 0, Omega); since u^r = 0 the spherical KS components are
// the same (u^T = u^t + (2Mr/Delta) u^r, u^phi_KS = u^phi + (a/Delta) u^r).
//   (u^t)^-2 = 1 - Omega^2 rho^2 - f (1 - a Omega rho^2 / (r^2 + a^2))^2,
//   rho^2 = x^2 + y^2 = (r^2 + a^2) sin^2 theta,  f = 2 r^3 / (r^4 + a^2 z^2)
// (= -(g_tt + 2 Omega g_tphi + Omega^2 g_phiphi) in BL).  With the ray's
// conserved BL covector, qFluid = u^t (qT + Omega qPhi) and g = qObs/qFluid,
// as disk_kerr_flow_gfactor.  Both are invariant under q -> c q (gate G3).
// w (columnNorm) keeps the annulus-mean column of the clumpy layer equal to
// the smooth one under gN ~ N(0,1).  It depends only on (p, kappa_c): a
// per-frame host constant, 1 for the smooth layer.
struct KerrKSVolumeMediumV1 {
    KerrKSSlabShapeV1 slab;  // physical spin a, support, H(r), zMaxInH, rFloor
    float tau0;              // vertical tau of the smooth layer to the midplane
    float columnNorm;        // w
    float porosity;          // clamp(--disk-cloud-porosity, 0, 0.95)
    float aspect;            // kappa_c (> 0)
    float sigmaTurb;         // clamp(diskTurbulence, 0, 1.5)
    // EXPERIMENTAL (exp/mri-eddy-calibrated-v2).  physV2 bits: 1 relativistic
    // H (field.hRatio), 2 alpha-disk column tau(r), 4 colour-corrected
    // (diluted) blackbody.  0 = v1 behaviour (validation probes).
    uint physV2;
    float hEnvelope;         // slab support = zMaxInH * H_N; physical u <= zMaxInH / hEnvelope
    float reliefSigma;       // surface-layer sigma of ln rho (--disk-cloud-relief); 0 = off
    // EXPERIMENTAL (exp/super-eddington-scattering): radiation-table medium
    // (mriEddyPhysicsVersion 3, --disk-radiation-table).  0 = off.  The
    // table header row of the disk atlas texture fills the rest.
    uint tableMode;
    uint tableNR;
    uint tableNTheta;
    uint tableScattering;    // 0 full S = (1-eps) J + eps B, 1 no scattering, 2 scattering as absorption
    float tableLnRMin;
    float tableLnRMax;
    float tableRgCm;         // r_g of the table's mass, cm
    float tableKappaEs;      // cm^2 / g
};

struct KerrKSVolumeFieldV1 {
    float dn;      // disk_mri_eddy_field_v1 at (r, phi_BL, retarded t)
    float vn;
    uint valid;    // 0: field undefined there (smooth, F = 1)
    float tNT;     // T_NT(r) in K (disk_thin_surface_teff)
    float hRatio;  // H / H_N (disk_mri_eddy_h_ratio_v2); 1 when physV2 & 1 is off
};

constant uint KerrKSVolumeSampleInsideV1 = 0u;
constant uint KerrKSVolumeSampleOutsideV1 = 1u;   // off the slab: vacuum
constant uint KerrKSVolumeSampleInvalidV1 = 2u;   // fail-closed

struct KerrKSVolumeSampleV1 {
    uint status;
    float r;
    float sin2Theta;
    float H;
    float clump;        // C
    float densityRel;   // rho / rho_midplane,smooth = w C exp(-u^2/2)
    float alpha;        // 1/M, fluid frame
    float tauZ;
    float fluxFactor;   // F
    float tEff;         // K
    float temperature;  // K
    float omega;
    float uT;           // u^t = u^T(KS); u^phi = omega u^t
    float qFluid;
    float g;
    float fcol;         // colour correction of the local source (1 = blackbody)
};

// EXPERIMENTAL: viscosity parameter of the alpha-disk column (physV2 & 2).
constant float kKerrKSVolumeAlphaViscV2 = 0.1;

// Colour-temperature correction (Done et al. 2012, MNRAS 420, 1848, eqs. 1-2,
// applied per annulus on the local T_eff as in optxagnf):
//   T > 1e5 K:        f = (72 keV / kT)^(1/9)   (Davis et al. 2006 A13)
//   3e4 K < T < 1e5:  f = (T / 3e4 K)^0.82       (the paper states it for T_max)
//   below:            f = 1.
// The source is the diluted blackbody f^-4 B_nu(f T), which keeps the
// bolometric intensity.
static inline float kerr_ks_volume_fcol_v2(float tEff) {
    if (!(tEff > 3.0e4) || !isfinite(tEff)) return 1.0;
    if (tEff < 1.0e5) return pow(tEff / 3.0e4, 0.82);
    float tKeV = tEff / 1.16045e7;
    return pow(72.0 / tKeV, 1.0 / 9.0);
}

struct KerrKSVolumeStepV1 {
    float dTau;
    float weight;         // T_fg (1 - e^-dTau): multiplies S_inv
    float transmittance;  // T_fg e^-dTau
};

constant float kKerrKSVolumeGaussNorm = 0.7978845608;   // sqrt(2/pi)
constant float kKerrKSVolumeGLX[3] = {0.2386191861, 0.6612093865, 0.9324695142};
constant float kKerrKSVolumeGLW[3] = {0.4679139346, 0.3607615730, 0.1713244924};

// erfc, Numerical Recipes erfcc: fractional error < 1.2e-7 for all x, so
// Gaussian tails near |z| = 4H keep their relative accuracy.
static inline float kerr_ks_volume_erfc_v1(float x) {
    float z = abs(x);
    float t = 1.0 / (1.0 + 0.5 * z);
    float p = -z * z - 1.26551223 + t * (1.00002368 + t * (0.37409196 +
              t * (0.09678418 + t * (-0.18628806 + t * (0.27886807 +
              t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 +
              t * 0.17087277))))))));
    float r = t * exp(p);
    return (x >= 0.0) ? r : 2.0 - r;
}

// int_lo^hi k(u) du for 0 <= lo <= hi.
static inline float kerr_ks_volume_column_v1(float lo, float hi) {
    return kerr_ks_volume_erfc_v1(lo * 0.7071067812)
         - kerr_ks_volume_erfc_v1(hi * 0.7071067812);
}

static inline float kerr_ks_volume_clump_v1(float gN, float zp, float u,
                                            float aspect) {
    float q = u / aspect;
#if defined(BH_KS_VOL_SAMPLE_PROBE_MUTATE_LENS) && \
    (BH_KS_VOL_SAMPLE_PROBE_MUTATE_LENS)
    q = 0.0;   // validation-only mutation: clumps without vertical extent
#endif
    return smoothstep(zp - kDiskGapRampHalfWidth, zp + kDiskGapRampHalfWidth,
                      gN - q * q);
}

// int_u^uMax C k du' for one column.  C = 1 below uIn, 0 above uOut, and a
// smooth ramp between, integrated with 6-point Gauss-Legendre.
static inline float kerr_ks_volume_clump_column_v1(float gN, float zp,
                                                   float aspect, float u,
                                                   float uMax) {
    float e0 = zp - kDiskGapRampHalfWidth;
    float e1 = zp + kDiskGapRampHalfWidth;
    if (!(gN > e0) || !(u < uMax)) return 0.0;
    float uOut = aspect * sqrt(gN - e0);
    float uIn = (gN > e1) ? aspect * sqrt(gN - e1) : 0.0;
    float sum = 0.0;
    float fullHi = min(uIn, uMax);
    if (u < fullHi) sum += kerr_ks_volume_column_v1(u, fullHi);
    float lo = max(u, uIn);
    float hi = min(uOut, uMax);
    if (hi > lo) {
        float c = 0.5 * (lo + hi);
        float h = 0.5 * (hi - lo);
        float acc = 0.0;
        for (uint i = 0u; i < 3u; ++i) {
            float du = h * kKerrKSVolumeGLX[i];
            float um = c - du;
            float up = c + du;
            acc += kKerrKSVolumeGLW[i] * (
                kerr_ks_volume_clump_v1(gN, zp, um, aspect) * exp(-0.5 * um * um) +
                kerr_ks_volume_clump_v1(gN, zp, up, aspect) * exp(-0.5 * up * up));
        }
        sum += kKerrKSVolumeGaussNorm * h * acc;
    }
    return sum;
}

// EXPERIMENTAL (exp/mri-eddy-calibrated-v2): surface relief without holes.
// The density is a mean-preserving log-normal in the MRI field value gN,
// rho = rho_0(u) exp(s(u) gN - s(u)^2 / 2), with s = 0 below 1 H, ramping
// (smoothstep) to reliefSigma at 2 H and constant above: radiation-MHD
// shearing boxes show density fluctuating by about a factor of ten above and
// below the mean in the layers outside ~2H (Blaes, Hirose & Krolik 2007,
// Sec. 5), with no holes through the disk.  The tau ~ 1 surface then rises
// over dense columns and sinks over rarefied ones.
static inline float kerr_ks_volume_relief_s_v2(float u, float sigma) {
    return sigma * smoothstep(1.0, 2.0, u);
}
static inline float kerr_ks_volume_relief_f_v2(float gN, float u, float sigma) {
    float sg = kerr_ks_volume_relief_s_v2(u, sigma);
    return exp(sg * gN - 0.5 * sg * sg);
}
// int_u^uMax f(u') k(u') du': analytic below 1 H and above 2 H (f constant),
// 6-point Gauss-Legendre on the ramp.
static inline float kerr_ks_volume_relief_column_v2(float gN, float sigma,
                                                    float u, float uMax) {
    if (!(u < uMax)) return 0.0;
    float sum = 0.0;
    float a1 = min(max(u, 1.0), uMax);
    float a2 = min(max(u, 2.0), uMax);
    if (u < a1) sum += kerr_ks_volume_column_v1(u, a1);
    if (a2 > a1) {
        float c = 0.5 * (a1 + a2);
        float h = 0.5 * (a2 - a1);
        float acc = 0.0;
        for (uint i = 0u; i < 3u; ++i) {
            float du = h * kKerrKSVolumeGLX[i];
            float um = c - du;
            float up = c + du;
            acc += kKerrKSVolumeGLW[i] * (
                kerr_ks_volume_relief_f_v2(gN, um, sigma) * exp(-0.5 * um * um) +
                kerr_ks_volume_relief_f_v2(gN, up, sigma) * exp(-0.5 * up * up));
        }
        sum += kKerrKSVolumeGaussNorm * h * acc;
    }
    if (uMax > a2) {
        float fTop = exp(sigma * gN - 0.5 * sigma * sigma);
        sum += fTop * kerr_ks_volume_column_v1(a2, uMax);
    }
    return sum;
}

// Twin of comp_mri_eddy_flux_factor_v1 (Compose/helpers.metalh) for an
// already evaluated field.  The two must stay identical; KS-VOL-4 makes the
// compose helper call this one (under the G7 byte-identity check).
static inline float kerr_ks_volume_flux_factor_v1(float dn, float vn,
                                                  bool valid, float sigma,
                                                  float porosity) {
    if (!(sigma > 1e-4) || !valid) return 1.0;
    float lnF = clamp(sigma * dn - 0.5 * sigma * sigma * vn, -6.0, 6.0);
    float factor = exp(lnF);
    if (porosity > 1e-4) {
        float z = disk_std_normal_quantile(porosity);
        float covered = 1.0 - disk_std_normal_cdf(z - sigma * sqrt(vn));
        factor /= max(covered, 0.05);
    }
    return factor;
}

// Prograde circular orbit at the point's own (r, theta); see the block
// comment above.  rho2 = x^2 + y^2, zz = KS z.
static inline bool kerr_ks_volume_kinematics_v1(float r, float r2, float rho2,
                                                float zz, float a,
                                                KerrRayConstants ray,
                                                thread float& omega,
                                                thread float& uT,
                                                thread float& qFluid) {
    float rr2a2 = r2 + a * a;
    omega = 1.0 / (r * sqrt(r) + a);
    float f = 2.0 * r * r2 / (r2 * r2 + a * a * zz * zz);
    float lu = 1.0 - a * omega * rho2 / rr2a2;
    float D = 1.0 - omega * omega * rho2 - f * lu * lu;
    if (!(D > 0.0) || !isfinite(D) || !isfinite(omega)) return false;
    uT = 1.0 / sqrt(D);
    qFluid = uT * (ray.qT + omega * ray.qPhi);
    return true;
}

static inline KerrKSVolumeSampleV1 kerr_ks_volume_sample_v1(
    float3 xyz,
    KerrKSVolumeMediumV1 medium,
    KerrKSVolumeFieldV1 field,
    KerrRayConstants ray)
{
    KerrKSVolumeSampleV1 s;
    s.status = KerrKSVolumeSampleInvalidV1;
    s.r = 0.0; s.sin2Theta = 0.0; s.H = 0.0; s.clump = 0.0;
    s.densityRel = 0.0; s.alpha = 0.0; s.tauZ = 0.0; s.fluxFactor = 0.0;
    s.tEff = 0.0; s.temperature = 0.0; s.omega = 0.0; s.uT = 0.0;
    s.qFluid = 0.0; s.g = 0.0; s.fcol = 1.0;
    KerrKSSlabShapeV1 shape = medium.slab;
    float a = shape.a;
    if (!all(isfinite(xyz)) || !(abs(a) < 1.0) ||
        !(medium.tau0 >= 0.0) || !isfinite(medium.tau0) ||
        !(medium.columnNorm > 0.0) || !isfinite(medium.columnNorm) ||
        !(medium.aspect > 0.0) || !isfinite(medium.aspect) ||
        !(medium.porosity >= 0.0 && medium.porosity <= 0.95) ||
        !(medium.sigmaTurb >= 0.0 && medium.sigmaTurb <= 1.5) ||
        !(shape.zMaxInH > 0.0) || !(shape.rFloor > 0.0) ||
        !(shape.hFloor > 0.0) || !(shape.hCap >= shape.hFloor) ||
        !(shape.rInH > 0.0) || !(shape.hScale >= 0.0) ||
        !kerr_ray_constants_finite(ray) || !(ray.qObs > 0.0) ||
        !(field.tNT >= 0.0) || !isfinite(field.tNT) ||
        !(medium.hEnvelope >= 1.0) || !isfinite(medium.hEnvelope) ||
        !(medium.reliefSigma >= 0.0 && medium.reliefSigma <= 2.0) ||
        !(field.hRatio >= 0.0) || !isfinite(field.hRatio)) {
        return s;
    }
    float r = 0.0, r2 = 0.0, disc = 0.0;
    if (!kerr_ks_cartesian_radius(xyz, a, r, r2, disc) ||
        !(r >= shape.rFloor)) {
        return s;
    }
    float rr2a2 = r2 + a * a;
    float rho2 = xyz.x * xyz.x + xyz.y * xyz.y;
    float zz = xyz.z;
#if defined(BH_KS_VOL_SAMPLE_PROBE_MUTATE_EQUATORIAL) && \
    (BH_KS_VOL_SAMPLE_PROBE_MUTATE_EQUATORIAL)
    rho2 = rr2a2;   // validation-only mutation: equatorial u^t off the plane
    zz = 0.0;
#endif
    s.r = r;
    s.sin2Theta = rho2 / rr2a2;
    float H = kerr_ks_slab_scale_height_v1(r, shape);
    float qN = shape.hScale * max(1.0 - sqrt(shape.rInH / r), 0.0) / r;
    if ((medium.physV2 & 1u) != 0u) {
        // Physical H = r clamp(q_N R, floor, cap), R unclamped.  The medium
        // builder sized hEnvelope to max_r H/H_N for this spin; a sample
        // outside that support is not silently cut but fails closed.
        float hPhys = r * clamp(qN * field.hRatio, shape.hFloor, shape.hCap);
        if (!(hPhys <= medium.hEnvelope * H * (1.0 + 1.0e-5))) return s;
        H = hPhys;
    }
    s.H = H;
    if (!(H > 0.0) || !isfinite(H)) return s;
    float absZ = abs(xyz.z);
    if (!(kerr_ks_slab_max3_v1(kerr_ks_slab_pieces_v1(r, absZ, shape)) < 0.0)) {
        s.status = KerrKSVolumeSampleOutsideV1;
        return s;
    }

    // Density, opacity and the vertical column above the point.
    float u = absZ / H;
    float uMax = shape.zMaxInH / medium.hEnvelope;
    if (!(u < uMax)) {
        s.status = KerrKSVolumeSampleOutsideV1;
        return s;
    }
    bool clumpy = medium.porosity > 1e-4 && medium.sigmaTurb > 1e-4 &&
                  field.valid != 0u;
    if (field.valid != 0u && medium.sigmaTurb > 1e-4 &&
        (!isfinite(field.dn) || !(field.vn > 0.0) || !isfinite(field.vn))) {
        return s;
    }
    float clump = 1.0;
    float column = 0.0;
    if (clumpy) {
        float gN = field.dn / sqrt(field.vn);
        float zp = disk_std_normal_quantile(medium.porosity);
        clump = kerr_ks_volume_clump_v1(gN, zp, u, medium.aspect);
        column = kerr_ks_volume_clump_column_v1(gN, zp, medium.aspect, u, uMax);
    } else if (medium.reliefSigma > 1e-4 && field.valid != 0u &&
               field.vn > 0.0 && isfinite(field.vn) && isfinite(field.dn)) {
        float gN = field.dn / sqrt(field.vn);
        clump = kerr_ks_volume_relief_f_v2(gN, u, medium.reliefSigma);
        column = kerr_ks_volume_relief_column_v2(gN, medium.reliefSigma, u, uMax);
    } else {
        column = kerr_ks_volume_column_v1(u, uMax);
    }
    float tw = medium.tau0 * medium.columnNorm;
    if ((medium.physV2 & 2u) != 0u) {
        // Electron-scattering column of a radiation-dominated alpha-disk,
        // tau = kappa_es Sigma / 2 with Sigma = Mdot f_eff / (3 pi alpha
        // omega_z H^2), f_eff = (1 - sqrt(r_in/r)) F_PT/F_N.  In units of M:
        //   tau = (4/9) hScale f_N R omega_z r^3 / (alpha H^2),
        // hScale = 1.5 mdot/eta, R = field.hRatio.  --disk-cloud-optical-depth
        // multiplies it (1 = alpha 0.1).  Valid only where radiation pressure
        // dominates (see docs/realism/mri_eddy_literature_comparison_v1.md).
        float x15 = pow(r, 1.5);
        float vert = max(1.0 - 4.0 * a / x15 + 3.0 * a * a / (r * r), 0.0);
        float omZ = sqrt(vert) / (x15 + a);
        float fN = max(1.0 - sqrt(shape.rInH / r), 0.0);
        float tauPhys = (4.0 / 9.0) * shape.hScale * fN * field.hRatio * omZ * (r * r * r)
                      / (kKerrKSVolumeAlphaViscV2 * H * H);
        tw *= max(tauPhys, 0.0);
    }
    float gauss = exp(-0.5 * u * u);
    s.clump = clump;
    s.densityRel = medium.columnNorm * clump * gauss;
    s.alpha = tw * clump * kKerrKSVolumeGaussNorm * gauss / H;
    s.tauZ = tw * max(column, 0.0);

    // Eddington grey atmosphere on the column.
    float F = kerr_ks_volume_flux_factor_v1(field.dn, field.vn,
                                            field.valid != 0u,
                                            medium.sigmaTurb, medium.porosity);
    s.fluxFactor = F;
    s.tEff = field.tNT * sqrt(sqrt(F));
    s.temperature = s.tEff * sqrt(sqrt(0.75 * (s.tauZ + 2.0 / 3.0)));
    if ((medium.physV2 & 4u) != 0u) s.fcol = kerr_ks_volume_fcol_v2(s.tEff);

    // Circular-orbit kinematics and the invariant frequency ratio.
    float omega = 0.0, uT = 0.0, qFluid = 0.0;
    if (!kerr_ks_volume_kinematics_v1(r, r2, rho2, zz, a, ray,
                                      omega, uT, qFluid)) {
        return s;
    }
    float g = ray.qObs / qFluid;
    s.omega = omega;
    s.uT = uT;
    s.qFluid = qFluid;
    s.g = g;
    if (!(qFluid > 0.0) || !isfinite(qFluid) || !(g > 0.0) || !isfinite(g) ||
        !isfinite(s.alpha) || !isfinite(s.tauZ) || !isfinite(s.temperature)) {
        return s;
    }
    s.status = KerrKSVolumeSampleInsideV1;
    return s;
}

// expm1 without the 1-ulp/x cancellation of exp(x) - 1 (Kahan:
// (u - 1) x / log u with u = exp(x) rounded); for |x| <= 30.
static inline float kerr_ks_volume_expm1_v1(float x) {
    float u = exp(x);
    if (u == 1.0) return x;
    float um1 = u - 1.0;
    return um1 * x / log(u);
}

// One backward (near-to-far) transfer step:  dTau = alpha qFluid dLambda,
// Delta I_inv = T_fg (1 - e^-dTau) S_inv,  T_fg <- T_fg e^-dTau.  A vacuum
// step (alpha = 0) returns weight 0 and T_fg unchanged bit for bit (G4).
static inline KerrKSVolumeStepV1 kerr_ks_volume_step_v1(float alpha,
                                                        float qFluid,
                                                        float dLambda,
                                                        float tFg) {
    KerrKSVolumeStepV1 st;
    float d = alpha * (qFluid * dLambda);
    st.dTau = d;
    float absorbed = (d <= 20.0) ? -kerr_ks_volume_expm1_v1(-d)
                                 : 1.0 - exp(-d);
    st.weight = tFg * absorbed;
    st.transmittance = tFg * exp(-d);
    return st;
}

// S_inv = B_nu(nu_emit, T) / nu_emit^3 in units of 2h/c^2, nu_emit = nu_obs/g.
// It depends on x = h nu_obs / (k g T) only (I_nu/nu^3 is invariant).
static inline float kerr_ks_volume_source_inv_v1(float nuObsHz, float g,
                                                 float T) {
    float x = 4.799243073e-11 * nuObsHz / (g * T);   // h/k in K s
    if (!(x > 0.0) || !isfinite(x)) return 0.0;
    if (x > 30.0) return exp(-x);   // 1/(e^x - 1) = e^-x to < 1e-13
    return 1.0 / kerr_ks_volume_expm1_v1(x);
}

static inline bool trace_kerr_ks_direct_state_v1(KerrKSCartState parent,
                                                 float parentStep,
                                                 float fraction,
                                                 float integrationSpin,
                                                 float mass,
                                                 KerrKSInvariantGateV1 gate,
                                                 thread KerrKSCartState& out,
                                                 thread KerrKSPlaneEventV1& telemetry)
{
    float trialError = 0.0;
    float normalizedHamiltonian = 0.0;
    float normalizedPT = 0.0;
    float normalizedPPhi = 0.0;
    float normalizedKillingTensor = 0.0;
    if (!kerr_ks_cartesian_direct_fractional_dp5(
            parent, parentStep, fraction, integrationSpin, mass,
            gate.absoluteTolerance, gate.absoluteTolerance,
            gate.relativeTolerance, gate.hamiltonianCap,
            gate.initialPT, gate.initialPPhi, gate.momentumScale,
            gate.killingCap, gate.initialKillingTensor,
            gate.killingTensorScale, gate.killingTensorCap,
            out, trialError, normalizedHamiltonian, normalizedPT,
            normalizedPPhi, normalizedKillingTensor)) {
        return false;
    }
    telemetry.maxTrialError = max(telemetry.maxTrialError, trialError);
    telemetry.maxNormalizedHamiltonian =
        max(telemetry.maxNormalizedHamiltonian, normalizedHamiltonian);
    telemetry.maxNormalizedPTDrift =
        max(telemetry.maxNormalizedPTDrift, normalizedPT);
    telemetry.maxNormalizedPPhiDrift =
        max(telemetry.maxNormalizedPPhiDrift, normalizedPPhi);
    telemetry.maxNormalizedKillingTensorDrift =
        max(telemetry.maxNormalizedKillingTensorDrift, normalizedKillingTensor);
    return true;
}

// ---------------------------------------------------------------------------
// KS-VOL-3 transfer march (docs/realism/kerr_ks_volume_clouds_v1.md).
//
// Per accepted DP5 step, kerr_ks_slab_events_v1 enumerates the slab
// intervals of the step's Hermite surrogate over [0, maxFraction] (the
// terminal event, if any, clips the segment, so no evaluation goes far
// inside the horizon).  Each inside interval is marched with midpoint
// sub-steps
//   ds = min(remaining, 0.25 / (alpha_max qFluid |h|), (H/4) / |dX/ds|),
//   alpha_max = tau0 w sqrt(2/pi) / H   (C <= 1, |z| >= 0),
// each sample taken at a fresh fractional DP5 state, never an interpolated
// one.  A sample outside the true slab (surrogate error, rim) is vacuum.
// Backward foreground-transmittance transfer in observed XYZ:
//   XYZ += T_fg (1 - e^-dTau) XYZ[B_lambda(g T)],   T_fg <- T_fg e^-dTau,
// since g^3 B_nu(nu/g, T) = B_nu(nu, g T).  T_fg < 1e-4 ends the ray as
// absorbed (recorded as DiskHit, the ray's medium terminal).
struct KerrKSVolumeAccumV1 {
    float3 xyz;          // observed CIE XYZ radiance, SI (W m^-2 sr^-1)
    float tFg;           // foreground transmittance
    float tau;           // total optical depth along the ray
    float sumW;          // sum of emission weights T_fg (1 - e^-dTau)
    float sumWG;         // sum w g
    float sumWT;         // sum w T
    float sumWR;         // sum w r_BL (M): source-location diagnostic
    uint crossings;      // slab intervals marched
    uint samples;
    // Radiation-table medium only: per-band foreground transmittance of the
    // 37 bands of kerr_ks_volume_blackbody_xyz_v1 (tFg = the largest).
    float tBand[37];
};

constant float KerrKSVolumeTauTargetV1 = 0.25;
constant float KerrKSVolumeAbsorbedV1 = 1.0e-4;
constant uint KerrKSVolumeStepSampleCapV1 = 512u;
constant uint KerrKSVolumeRaySampleCapV1 = 16384u;

// Observed blackbody XYZ, SI radiance integrated over 380-750 nm (the same
// units and CMF table as comp_visible_blackbody_rgb_from_observed_temp).
// 37 midpoint bands of 10 nm.
static inline float3 kerr_ks_volume_blackbody_xyz_v1(float tObs) {
    const float C1 = 1.1910429e-16;   // 2 h c^2
    const float C2 = 1.4387769e-2;    // h c / k
    const float dLamNm = 10.0;
    float3 xyz = float3(0.0);
    if (!(tObs > 1.0) || !isfinite(tObs)) return xyz;
    for (uint k = 0u; k < 37u; ++k) {
        float lamNm = 385.0 + dLamNm * float(k);
        float lamM = lamNm * 1.0e-9;
        float x = C2 / (lamM * tObs);
        if (x > 80.0) continue;
        float l2 = lamM * lamM;
        float bLam = C1 / (l2 * l2 * lamM * kerr_ks_volume_expm1_v1(x));
        xyz += bLam * bh_cie1931_xyz_bar(lamNm);
    }
    return xyz * (dLamNm * 1.0e-9);
}

// Sub-step control of the volume march.  The trial length is capped by a
// quarter scale height of coordinate path (skipped when hS <= 0) and by the
// remaining interval, and floored.  The optical-depth limit is adaptive on
// the sampled dTau (kerr_ks_volume_control_v1): an a-priori bound from the
// midplane density would crawl through clump gaps and the thin Gaussian
// tail of an optically thick layer.
static inline float kerr_ks_volume_substep_v1(float remaining, float dsTry,
                                              float hS, float speed,
                                              float floorDs) {
    float ds = min(remaining, dsTry);
    if (hS > 0.0) {
        ds = min(ds, 0.25 * hS / max(speed, 1e-30));
    }
    ds = max(ds, floorDs);
    return min(ds, remaining);
}

// After a midpoint sample of optical depth dTau over ds: returns true when
// the sub-step must be retried shorter (dTau > 2 KerrKSVolumeTauTargetV1 and
// ds above the floor) and sets the next trial length either way.  Accepted
// sub-steps carry dTau <= 0.5 (midpoint rule; G2 checks the accuracy).
static inline bool kerr_ks_volume_control_v1(float dTau, float ds,
                                             float floorDs,
                                             thread float& dsTry) {
    float target = KerrKSVolumeTauTargetV1;
    if (dTau > 2.0 * target && ds > floorDs) {
        dsTry = ds * max(0.1, 0.8 * target / dTau);
        return true;
    }
    dsTry = (dTau > 0.0) ? ds * clamp(target / dTau, 0.25, 2.0) : 2.0 * ds;
    return false;
}

// One emitting sample: backward transfer into the accumulator.  Returns true
// when the foreground transmittance drops below KerrKSVolumeAbsorbedV1.
static inline bool kerr_ks_volume_accumulate_v1(
    thread KerrKSVolumeAccumV1& acc, float alpha, float qFluid,
    float dLambda, float g, float temperature, float fcol, float rBL)
{
    KerrKSVolumeStepV1 tr = kerr_ks_volume_step_v1(alpha, qFluid, dLambda,
                                                   acc.tFg);
#if defined(BH_KS_VOL_MUTATE_TFG_AFTER) && (BH_KS_VOL_MUTATE_TFG_AFTER)
    tr.weight = tr.transmittance * (tr.weight / max(acc.tFg, 1e-30));
#endif
    float fc = max(fcol, 1.0);
    float dilution = 1.0 / (fc * fc * fc * fc);
    acc.xyz += tr.weight * dilution * kerr_ks_volume_blackbody_xyz_v1(g * fc * temperature);
    acc.sumW += tr.weight;
    acc.sumWG += tr.weight * g;
    acc.sumWT += tr.weight * temperature;
    acc.sumWR += tr.weight * rBL;
    acc.tau += tr.dTau;
    acc.tFg = tr.transmittance;
    return acc.tFg < KerrKSVolumeAbsorbedV1;
}

// ---------------------------------------------------------------------------
// EXPERIMENTAL (exp/super-eddington-scattering): radiation-table medium,
// route A of docs/realism/super_eddington_scattering_design_v1.md.
//
// An axisymmetric (r, theta) table of a radiative GRMHD simulation (KORAL
// S15, Lancova et al. 2026; scripts/build_koral_radiation_table_v1.py) in
// the disk atlas texture (the atlas source itself is off on this route):
//   rows [0, nTheta)          (ln rho [g cm^-3], ln T_gas [K],
//                              ln Ehat [erg cm^-3, fluid frame], valid)
//   rows [nTheta, 2 nTheta)   (u^r, u^theta, u^phi, 0), BL, M = 1
//   row 2 nTheta (host)       texel 0 (ln r_min, ln r_max, r_g [cm], mode)
//                             texel 1 (nTheta, kappa_es [cm^2/g], 1, 0)
// Nodes: ln r uniform over nR texels, theta_j = (j + 1/2) pi / nTheta.
// u^t is renormalised from the spatial components in Schwarzschild BL (the
// table is a = 0; the KS route traces a small nonzero spin, an O(a) error).
//
// Fluid-frame coefficients at nu' = nu_obs / g, per band:
//   alpha_es = kappa_es rho (coherent isotropic Thomson scattering),
//   alpha_ff = 3.692e8 g_ff T^-1/2 n^2 nu'^-3 (1 - e^{-h nu'/kT}) cgs, H
//              plasma n_e = n_i = rho / m_p, g_ff = max(1, sqrt(3)/pi
//              ln(2.246 kT / h nu')) (small-angle Gaunt factor, h nu << kT,
//              T >~ 3e5 K),
//   S = (alpha_ff B(T_gas) + alpha_es J) / (alpha_ff + alpha_es),
//   J_nu = B_nu(T_rad), T_rad = (Ehat / a)^(1/4): the simulation's grey
//   fluid-frame radiation energy density with a thermal spectral shape
//   (declared).
// Mode 1 drops scattering (alpha = alpha_ff, S = B(T_gas)); mode 2 treats it
// as absorption (alpha = alpha_ff + alpha_es, S = B(T_gas)): diagnostics.
// Observed: g^3 B_nu(nu/g, T) = B_nu(nu, g T); dtau = alpha qFluid dLambda,
// alpha per M.  37 bands of 10 nm as kerr_ks_volume_blackbody_xyz_v1, each
// with its own foreground transmittance.
// ---------------------------------------------------------------------------

constant float kKerrKSTableLnARadV1 = -32.515137;   // ln(7.5657e-15 erg cm^-3 K^-4)

struct KerrKSVolumeTableSampleV1 {
    uint status;
    float rho;      // g cm^-3
    float tGas;     // K
    float tRad;     // K
    float qFluid;
    float g;
};

static inline bool kerr_ks_volume_table_header_v1(
    texture2d<float, access::sample> tex, float horizonRadius,
    thread KerrKSVolumeMediumV1& m)
{
    uint w = tex.get_width();
    uint h = tex.get_height();
    if (w < 2u || h < 3u || ((h - 1u) & 1u) != 0u) return false;
    float4 h0 = tex.read(uint2(0u, h - 1u));
    float4 h1 = tex.read(uint2(1u, h - 1u));
    uint nTheta = (h - 1u) / 2u;
    if (!all(isfinite(h0)) || !all(isfinite(h1)) ||
        !(abs(h1.z - 1.0) < 1.0e-6) || uint(h1.x + 0.5) != nTheta ||
        !(h0.y > h0.x) || !(h0.z > 0.0) || !(h1.y > 0.0) ||
        !(h0.w >= 0.0 && h0.w <= 2.0)) {
        return false;
    }
    m.tableMode = 1u;
    m.tableNR = w;
    m.tableNTheta = nTheta;
    m.tableScattering = uint(h0.w + 0.5);
    m.tableLnRMin = h0.x;
    m.tableLnRMax = h0.y;
    m.tableRgCm = h0.z;
    m.tableKappaEs = h1.y;
    // Support: the table radii from 1.25 r_h (BL u^t is singular at the
    // horizon), as a spherical shell: |z| <= zMaxInH H with H = r.
    m.slab.rLo = max(exp(h0.x), 1.25 * horizonRadius);
    m.slab.rHi = exp(h0.y);
    m.slab.rInH = 1.0;
    m.slab.hScale = 0.0;
    m.slab.hFloor = 1.0;
    m.slab.hCap = 1.0;
    m.slab.zMaxInH = 1.0e3;
    m.physV2 = 0u;
    m.hEnvelope = 1.0;
    m.reliefSigma = 0.0;
    m.porosity = 0.0;
    m.sigmaTurb = 0.0;
    m.tau0 = 1.0;
    m.columnNorm = 1.0;
    return m.slab.rHi > m.slab.rLo;
}

static inline KerrKSVolumeTableSampleV1 kerr_ks_volume_table_sample_v1(
    KerrState bl, KerrKSVolumeMediumV1 m, KerrRayConstants ray,
    texture2d<float, access::sample> tex)
{
    KerrKSVolumeTableSampleV1 s;
    s.status = KerrKSVolumeSampleInvalidV1;
    s.rho = 0.0; s.tGas = 0.0; s.tRad = 0.0; s.qFluid = 0.0; s.g = 0.0;
    float r = bl.r;
    if (!isfinite(r) || !isfinite(bl.theta) || !isfinite(bl.pr) ||
        !isfinite(bl.ptheta)) {
        return s;
    }
    if (!(r >= m.slab.rLo && r <= m.slab.rHi)) {
        s.status = KerrKSVolumeSampleOutsideV1;
        return s;
    }
    float th = clamp(bl.theta, 0.0, M_PI_F);
    float nT = float(m.tableNTheta);
    float x = (log(r) - m.tableLnRMin) / (m.tableLnRMax - m.tableLnRMin)
            * float(m.tableNR - 1u) + 0.5;
    float yA = clamp(th / M_PI_F * nT, 0.5, nT - 0.5);
    constexpr sampler smp(coord::pixel, filter::linear, address::clamp_to_edge);
    float4 A = tex.sample(smp, float2(x, yA));
    float4 B = tex.sample(smp, float2(x, yA + nT));
    if (!all(isfinite(A)) || !all(isfinite(B)) || !(A.w > 0.999)) return s;
    float f = 1.0 - 2.0 / r;
    if (!(f > 0.0)) return s;
    float sn = sin(th);
    float spatial = B.x * B.x / f + r * r * (B.y * B.y + sn * sn * B.z * B.z);
    float ut = sqrt((1.0 + spatial) / f);
    float qFluid = ray.qT * ut + bl.pr * B.x + bl.ptheta * B.y + ray.qPhi * B.z;
    float g = ray.qObs / qFluid;
    if (!(qFluid > 0.0) || !isfinite(qFluid) || !(g > 0.0) || !isfinite(g)) {
        return s;
    }
    s.rho = exp(A.x);
    s.tGas = exp(A.y);
    s.tRad = exp(0.25 * (A.z - kKerrKSTableLnARadV1));
    if (!(s.rho >= 0.0) || !isfinite(s.rho) || !(s.tGas > 0.0) ||
        !isfinite(s.tGas) || !(s.tRad > 0.0) || !isfinite(s.tRad)) {
        return s;
    }
    s.qFluid = qFluid;
    s.g = g;
    s.status = KerrKSVolumeSampleInsideV1;
    return s;
}

// alpha_ff in cm^-1 at the fluid-frame frequency nuF (Hz).
static inline float kerr_ks_volume_table_alpha_ff_v1(float rho, float tGas,
                                                     float nuF) {
    float x = 4.799243073e-11 * nuF / tGas;   // h nu / k T
    if (!(x > 0.0) || !isfinite(x) || !(rho > 0.0)) return 0.0;
    float stim = (x < 30.0) ? -kerr_ks_volume_expm1_v1(-x) : 1.0;
    float gaunt = max(1.0, 0.5513289 * log(2.2458 / x));
    float n15 = (rho / 1.6726e-24) / (nuF * sqrt(nuF));   // n nu^-3/2
    return 3.692e8 * gaunt * stim * n15 * n15 / sqrt(tGas);
}

// B_lambda (SI, W m^-3 sr^-1).
static inline float kerr_ks_volume_planck_lambda_v1(float lamM, float t) {
    if (!(t > 1.0) || !isfinite(t)) return 0.0;
    float x = 1.4387769e-2 / (lamM * t);
    if (x > 80.0) return 0.0;
    float l2 = lamM * lamM;
    return 1.1910429e-16 / (l2 * l2 * lamM * kerr_ks_volume_expm1_v1(x));
}

// Largest extinction over the bands (the reddest band: alpha_ff falls with
// nu), per M; the sub-step control uses it.
static inline float kerr_ks_volume_table_alpha_max_v1(
    KerrKSVolumeTableSampleV1 smp, KerrKSVolumeMediumV1 m)
{
    float nuRed = 2.99792458e8 / (745.0e-9 * smp.g);
    float aff = kerr_ks_volume_table_alpha_ff_v1(smp.rho, smp.tGas, nuRed);
    float aes = (m.tableScattering == 1u) ? 0.0 : m.tableKappaEs * smp.rho;
    return (aff + aes) * m.tableRgCm;
}

// One table sample over the affine length dLambda: per-band backward
// transfer into acc.xyz.  Returns true when every band's transmittance is
// below KerrKSVolumeAbsorbedV1.  Diagnostics (sumW, tau, T) use the 555 nm
// band.
static inline bool kerr_ks_volume_table_accumulate_v1(
    thread KerrKSVolumeAccumV1& acc, KerrKSVolumeTableSampleV1 smp,
    KerrKSVolumeMediumV1 m, float dLambda, float rBL)
{
    float alphaEs = m.tableKappaEs * smp.rho * m.tableRgCm;   // per M
    float pathScale = smp.qFluid * dLambda;
    float gTGas = smp.g * smp.tGas;
    float gTRad = smp.g * smp.tRad;
    float tMax = 0.0;
    float wRef = 0.0;
    float tauRef = 0.0;
    float3 dxyz = float3(0.0);
    for (uint k = 0u; k < 37u; ++k) {
        float lamNm = 385.0 + 10.0 * float(k);
        float lamM = lamNm * 1.0e-9;
        float nuF = 2.99792458e8 / (lamM * smp.g);
        float aff = kerr_ks_volume_table_alpha_ff_v1(smp.rho, smp.tGas, nuF)
                  * m.tableRgCm;
        float bGas = kerr_ks_volume_planck_lambda_v1(lamM, gTGas);
        float alpha = aff;
        float src = bGas;
        if (m.tableScattering == 0u) {
            alpha = aff + alphaEs;
            src = (alpha > 0.0)
                ? (aff * bGas + alphaEs * kerr_ks_volume_planck_lambda_v1(lamM, gTRad)) / alpha
                : 0.0;
        } else if (m.tableScattering == 2u) {
            alpha = aff + alphaEs;
        }
        float d = alpha * pathScale;
        float absorbed = (d <= 20.0) ? -kerr_ks_volume_expm1_v1(-d)
                                     : 1.0 - exp(-d);
        float tk = acc.tBand[k];
        float w = tk * absorbed;
        dxyz += (w * src) * bh_cie1931_xyz_bar(lamNm);
        tk *= exp(-d);
        acc.tBand[k] = tk;
        tMax = max(tMax, tk);
        if (k == 17u) {
            wRef = w;
            tauRef = d;
        }
    }
    acc.xyz += dxyz * 10.0e-9;
    acc.sumW += wRef;
    acc.sumWG += wRef * smp.g;
    acc.sumWT += wRef * smp.tGas;
    acc.sumWR += wRef * rBL;
    acc.tau += tauRef;
    acc.tFg = tMax;
    return tMax < KerrKSVolumeAbsorbedV1;
}

static inline KerrKSVolumeMediumV1 kerr_ks_volume_medium_from_params_v1(
    constant Params& P, float rEmitMinM, float rOuterM, float diskInnerM,
    float horizonRadius)
{
    KerrKSVolumeMediumV1 m;
    m.slab.a = P.spin;
    m.slab.rLo = rEmitMinM;
    m.slab.rHi = rOuterM;
    m.slab.rInH = max(diskInnerM, 1.0);
    float eta = max(P.diskRadiativeEfficiency, 0.03);
    m.slab.hScale = 1.5 * max(P.diskMdotEdd, 0.0) / eta;
    // v2 (--mri-eddy-physics v2) only: an alpha-disk at mdot 0.1, 1e8 Msun
    // stays radiation-dominated to 300 M with H/r = 0.0085 there, so the
    // 0.02 floor made the outer slab 1.4-2.4x too thick.  v1 keeps 0.02.
    bool v2 = P.mriEddyPhysicsVersion == 2u;
    m.slab.hFloor = v2 ? 0.005 : 0.02;
    m.slab.hCap = 0.3;
    m.physV2 = v2 ? 7u : 0u;
    m.hEnvelope = 1.0;
    if (v2) {
        // The support covers 4 physical H.  hEnvelope is the largest
        // H_phys / H_N = clamp(q_N R) / clamp(q_N) over the emitting radii
        // for this spin (no clamp on R = H/H_N: a = 0.92 needs 1.54,
        // a = 0.998 ~38, scripts/kerr_scale_height_ratio_v1.py), sampled on
        // 128 log-spaced radii with a 5 % margin.  The sample fails closed
        // if a point between the nodes still exceeds it.
        float rA = m.slab.rInH * (1.0 + 1.0e-3);
        float rB = max(m.slab.rHi, rA * 1.01);
        float lr = log(rB / rA);
        for (uint i = 0u; i < 128u; ++i) {
            float rr = rA * exp(lr * float(i) / 127.0);
            float qN = m.slab.hScale * max(1.0 - sqrt(m.slab.rInH / rr), 0.0) / rr;
            float hN = clamp(qN, m.slab.hFloor, m.slab.hCap);
            float R = disk_mri_eddy_h_ratio_v2(rr, m.slab.rInH, m.slab.a);
            float need = clamp(qN * R, m.slab.hFloor, m.slab.hCap) / hN;
            if (isfinite(need)) m.hEnvelope = max(m.hEnvelope, 1.05 * need);
        }
    }
    m.slab.zMaxInH = v2 ? 4.0 * m.hEnvelope : 4.0;
    m.slab.rFloor = 0.5 * horizonRadius;
    // The host packs tau0 * w into pcdSourceC.w (the disk policy keeps
    // diskCloudOpticalDepth at 0 on this route); the sample uses only the
    // product tau0 * columnNorm.
    m.tau0 = 1.0;
    m.columnNorm = P.pcdSourceC.w;
    m.porosity = clamp(P.diskCloudPorosity, 0.0, 0.95);
    m.aspect = P.pcdSourceC.z;
    m.sigmaTurb = clamp(P.diskTurbulence, 0.0, 1.5);
    // pcdSourceC.x is the profile-5/6 hot crescent elsewhere; the host packs
    // --disk-cloud-relief there on this route (profile 8 never reads it).
    m.reliefSigma = (!v2 || m.porosity > 1e-4) ? 0.0 : clamp(P.pcdSourceC.x, 0.0, 2.0);
    // Radiation-table medium (mriEddyPhysicsVersion 3): filled from the
    // texture header by kerr_ks_volume_table_header_v1.
    m.tableMode = 0u;
    m.tableNR = 0u;
    m.tableNTheta = 0u;
    m.tableScattering = 0u;
    m.tableLnRMin = 0.0;
    m.tableLnRMax = 0.0;
    m.tableRgCm = 0.0;
    m.tableKappaEs = 0.0;
    return m;
}

// Returns false when the step must be retried at half size (event
// enumeration not certified, sub-step cap, a DP5 sub-state failed).  Sets
// invalid for a physics failure that no step size can fix (fail closed).
static inline bool trace_kerr_ks_volume_march_v1(
    KerrKSCartState parent,
    KerrKSCartState endpoint,
    float parentStep,
    float3 d0,
    float3 d1,
    float maxFraction,
    float integrationSpin,
    float mass,
    KerrKSInvariantGateV1 gate,
    KerrKSVolumeMediumV1 medium,
    KerrRayConstants ray,
    constant Params& P,
    float a,
    float observerT,
    float massLen,
    thread KerrKSVolumeAccumV1& acc,
    thread KerrKSPlaneEventV1& telemetry,
    thread bool& absorbed,
    thread float& absorbedFraction,
    thread bool& invalid,
    thread uint& retryReason,
    texture2d<float, access::sample> tableTex)
{
    absorbed = false;
    invalid = false;
    retryReason = 0u;
    absorbedFraction = -1.0;
    float m = clamp(maxFraction, 0.0, 1.0);
    if (!(m > 0.0)) return true;
    // Hermite surrogate of the step, reparametrised to t in [0,1] over
    // s = m t.
    float4 cx = kerr_ks_slab_hermite_coefficients_v1(
        parent.X.y, endpoint.X.y, d0.x, d1.x);
    float4 cy = kerr_ks_slab_hermite_coefficients_v1(
        parent.X.z, endpoint.X.z, d0.y, d1.y);
    float4 cz = kerr_ks_slab_hermite_coefficients_v1(
        parent.X.w, endpoint.X.w, d0.z, d1.z);
    float4 sc = float4(1.0, m, m * m, m * m * m);
    KerrKSSlabEventsV1 ev = kerr_ks_slab_events_v1(cx * sc, cy * sc, cz * sc,
                                                   medium.slab);
    if ((ev.flags & (KerrKSSlabFlagOverflowV1 | KerrKSSlabFlagBudgetV1 |
                     KerrKSSlabFlagInvalidV1)) != 0u) {
        retryReason = 1u;   // slab events not certified on this segment
        return false;
    }
    bool inside = (ev.flags & KerrKSSlabFlagStartInsideV1) != 0u;
    if (ev.count == 0u && !inside) return true;

    float absH = abs(parentStep);
    bool field = medium.sigmaTurb > 1e-4;
    float tPrev = 0.0;
    for (uint e = 0u; e <= ev.count; ++e) {
        float tNext = (e < ev.count) ? ev.s[e] : 1.0;
        if (inside && tNext > tPrev) {
            acc.crossings += 1u;
            float s = m * tPrev;
            float sEnd = m * tNext;
            uint stepSamples = 0u;
            float dsTry = sEnd - s;
            float floorDs = 1.0e-7 * max(m, 1e-3);
            while (s < sEnd) {
                if (stepSamples >= KerrKSVolumeStepSampleCapV1) {
                    retryReason = 2u;   // per-step sub-sample cap
                    return false;
                }
                if (acc.samples >= KerrKSVolumeRaySampleCapV1) {
                    invalid = true;
                    return true;
                }
                // Sub-step size from the surrogate at s (cheap; no field).
                float3 xs = float3(trace_kerr_ks_hermite_value_v1(cx, s),
                                   trace_kerr_ks_hermite_value_v1(cy, s),
                                   trace_kerr_ks_hermite_value_v1(cz, s));
                float3 vs = float3(
                    fma(fma(3.0 * cx.w, s, 2.0 * cx.z), s, cx.y),
                    fma(fma(3.0 * cy.w, s, 2.0 * cy.z), s, cy.y),
                    fma(fma(3.0 * cz.w, s, 2.0 * cz.z), s, cz.y));
                float rS = 0.0, r2S = 0.0, discS = 0.0;
                float hS = 0.0;
                if (medium.tableMode != 0u) {
                    // Table medium: at most half a radial table cell per
                    // sub-step (hS = 2 cells, ds <= hS / 4).
                    if (kerr_ks_cartesian_radius(xs, medium.slab.a, rS, r2S, discS)) {
                        hS = 2.0 * rS * (medium.tableLnRMax - medium.tableLnRMin)
                           / float(max(medium.tableNR, 2u) - 1u);
                    }
                } else if (kerr_ks_cartesian_radius(xs, medium.slab.a, rS, r2S, discS) &&
                    rS >= medium.slab.rFloor) {
                    hS = kerr_ks_slab_scale_height_v1(rS, medium.slab);
                    if ((medium.physV2 & 1u) != 0u) {
                        // Resolve the physical layer, which can be thinner
                        // than H_N (PT flux, rim).
                        float qS = medium.slab.hScale
                                 * max(1.0 - sqrt(medium.slab.rInH / rS), 0.0) / rS;
                        float ratioS = max(disk_mri_eddy_h_ratio_v2(
                            rS, medium.slab.rInH, medium.slab.a), 0.0);
                        hS = min(hS, rS * clamp(qS * ratioS, medium.slab.hFloor,
                                                 medium.slab.hCap));
                    }
                }
                float ds = kerr_ks_volume_substep_v1(
                    sEnd - s, dsTry, hS, length(vs), floorDs);
                float sMid = s + 0.5 * ds;
                KerrKSCartState st;
                if (!trace_kerr_ks_direct_state_v1(
                        parent, parentStep, sMid, integrationSpin, mass, gate,
                        st, telemetry)) {
                    retryReason = 3u;   // fractional DP5 sub-state failed
                    return false;
                }
                KerrState bl;
                if (!trace_kerr_ks_bl_state_v1(st, a, integrationSpin, mass, bl)) {
                    invalid = true;
                    return true;
                }
                if (medium.tableMode != 0u) {
                    KerrKSVolumeTableSampleV1 ts =
                        kerr_ks_volume_table_sample_v1(bl, medium, ray, tableTex);
                    acc.samples += 1u;
                    stepSamples += 1u;
                    if (ts.status == KerrKSVolumeSampleInvalidV1) {
                        invalid = true;
                        return true;
                    }
                    bool tsInside = ts.status == KerrKSVolumeSampleInsideV1;
                    float dTauT = tsInside
                        ? kerr_ks_volume_table_alpha_max_v1(ts, medium)
                            * (ts.qFluid * (absH * ds))
                        : 0.0;
                    if (kerr_ks_volume_control_v1(dTauT, ds, floorDs, dsTry)) {
                        continue;   // retry this sub-step shorter
                    }
                    if (tsInside &&
                        kerr_ks_volume_table_accumulate_v1(acc, ts, medium,
                                                           absH * ds, bl.r)) {
                        absorbed = true;
                        absorbedFraction = sMid;
                        return true;
                    }
                    s += ds;
                    continue;
                }
                KerrKSVolumeFieldV1 fld;
                fld.dn = 0.0;
                fld.vn = 1.0;
                fld.valid = 0u;
                fld.tNT = disk_thin_surface_teff(bl.r * massLen, P);
                fld.hRatio = ((medium.physV2 & 1u) != 0u)
                    ? disk_mri_eddy_h_ratio_v2(bl.r, medium.slab.rInH, medium.slab.a)
                    : 1.0;
                if (field) {
                    float phiBL = fmod(bl.phi, 2.0 * M_PI);
                    if (phiBL < 0.0) phiBL += 2.0 * M_PI;
                    float dn = 0.0, vn = 1.0;
                    if (disk_mri_eddy_field_v1(bl.r, phiBL, bl.t - observerT,
                                               P, dn, vn)) {
                        fld.dn = dn;
                        fld.vn = vn;
                        fld.valid = 1u;
                    }
                }
                KerrKSVolumeSampleV1 smp =
                    kerr_ks_volume_sample_v1(st.X.yzw, medium, fld, ray);
                acc.samples += 1u;
                stepSamples += 1u;
                if (smp.status == KerrKSVolumeSampleInvalidV1) {
                    invalid = true;
                    return true;
                }
                float dTauS = (smp.status == KerrKSVolumeSampleInsideV1)
                    ? smp.alpha * (smp.qFluid * (absH * ds)) : 0.0;
                if (kerr_ks_volume_control_v1(dTauS, ds, floorDs, dsTry)) {
                    continue;   // retry this sub-step shorter
                }
                if (smp.status == KerrKSVolumeSampleInsideV1 && smp.alpha > 0.0) {
                    if (kerr_ks_volume_accumulate_v1(acc, smp.alpha, smp.qFluid,
                                                     absH * ds, smp.g,
                                                     smp.temperature, smp.fcol,
                                                     bl.r)) {
                        absorbed = true;
                        absorbedFraction = sMid;
                        return true;
                    }
                }
                s += ds;
            }
        }
        inside = !inside;
        tPrev = tNext;
    }
    return true;
}

// Writes the direct-linear volume record: emit_{r,phi,z} = observed linear
// XYZ, noise = -100 (sentinel, as the GRMHD visible route), T = emission-
// weighted temperature (K), v_disk = {emission-weighted g, residual T_fg,
// total tau, slab crossings}.  The caller sets terminalStatus.
static inline void trace_kerr_ks_volume_commit_v1(
    thread CollisionInfo& info, KerrKSVolumeAccumV1 acc, float3 dir,
    float qT)
{
    info.hit = 1u;
    info.emit_r_norm = max(acc.xyz.x, 0.0);
    info.emit_phi = max(acc.xyz.y, 0.0);
    info.emit_z_norm = max(acc.xyz.z, 0.0);
    info.noise = -100.0;
    float w = max(acc.sumW, 1e-30);
    info.T = (acc.sumW > 0.0) ? acc.sumWT / w : 0.0;
    info.v_disk = float4((acc.sumW > 0.0) ? acc.sumWG / w : 0.0,
                         acc.tFg, acc.tau, float(acc.crossings));
    info.direct_world = float4(dir, qT);
    // ct = emission-weighted BL radius (M), a source-location diagnostic;
    // the direct-linear compose branch never reads rec.ct.
    info.ct = (acc.sumW > 0.0) ? acc.sumWR / w : 0.0;
}

// First in-support crossing of the plane z = 0 with fraction <= maxFraction.
// Returns false only when the segment is unresolved (caller retries at half
// step).  On success, event.found says whether a disk event exists.
static inline bool trace_kerr_ks_disk_event_v1(KerrKSCartState parent,
                                               KerrKSCartState endpoint,
                                               float parentStep,
                                               float3 hermiteDerivative0,
                                               float3 hermiteDerivative1,
                                               float maxFraction,
                                               float integrationSpin,
                                               float mass,
                                               KerrKSInvariantGateV1 gate,
                                               float rEmitMinM,
                                               float rOuterM,
                                               thread KerrKSPlaneEventV1& event,
                                               constant Params& P,
                                               float blSpin,
                                               float observerT,
                                               uint raySeed)
{
    event.found = 0u;
    event.fraction = -1.0;
    event.state = parent;
    KerrKSPlaneRootsV1 roots = trace_kerr_ks_plane_roots_v1(
        parent.X.w, endpoint.X.w, hermiteDerivative0.z, hermiteDerivative1.z
    );
    for (uint i = 0u; i < roots.count; ++i) {
        if (roots.s[i] > maxFraction) break;
        float lo = roots.lo[i];
        float hi = roots.hi[i];
        KerrKSCartState leftState = parent;
        KerrKSCartState rightState = endpoint;
        if (lo > 0.0 && !trace_kerr_ks_direct_state_v1(
                parent, parentStep, lo, integrationSpin, mass, gate,
                leftState, event)) {
            return false;
        }
        if (hi < 1.0 && !trace_kerr_ks_direct_state_v1(
                parent, parentStep, hi, integrationSpin, mass, gate,
                rightState, event)) {
            return false;
        }
        float fLeft = leftState.X.w;
        float fRight = rightState.X.w;
        if (!isfinite(fLeft) || !isfinite(fRight) || fLeft == 0.0 ||
            (fRight != 0.0 && ((fLeft < 0.0) == (fRight < 0.0)))) {
            // The represented surrogate and the direct DP5 states disagree.
            return false;
        }
        float left = lo;
        float right = hi;
        float fLeftScaled = fLeft;
        float fRightScaled = fRight;
        KerrKSCartState root = rightState;
        float rootFraction = hi;
        bool converged = (fRight == 0.0);
        int lastSide = 0;
        for (uint it = 0u; it < 48u && !converged; ++it) {
            float denominator = fLeftScaled - fRightScaled;
            float trialFraction = (denominator != 0.0)
                ? (fLeftScaled * right - fRightScaled * left) / denominator
                : 0.5 * (left + right);
            if (!(trialFraction > left && trialFraction < right)) {
                trialFraction = 0.5 * (left + right);
            }
            KerrKSCartState middle;
            if (!trace_kerr_ks_direct_state_v1(
                    parent, parentStep, trialFraction, integrationSpin, mass,
                    gate, middle, event)) {
                return false;
            }
            float fMiddle = middle.X.w;
            if (!isfinite(fMiddle)) return false;
            root = middle;
            rootFraction = trialFraction;
            float zScale = max(1.0, length(middle.X.yzw));
            if (abs(fMiddle) <= 2.0e-6 * zScale ||
                (right - left) <= 1.0e-6) {
                converged = true;
                break;
            }
            // Illinois modification keeps regula falsi from stalling.
            if ((fMiddle < 0.0) == (fLeft < 0.0)) {
                left = trialFraction;
                fLeftScaled = fMiddle;
                if (lastSide == -1) fRightScaled *= 0.5;
                lastSide = -1;
            } else {
                right = trialFraction;
                fRightScaled = fMiddle;
                if (lastSide == 1) fLeftScaled *= 0.5;
                lastSide = 1;
            }
        }
        if (!converged) return false;
        KerrKSCartGeometry rootGeometry;
        if (!kerr_ks_cartesian_geometry(
                root.X.yzw, integrationSpin, mass, rootGeometry)) {
            return false;
        }
        float rootRadius = rootGeometry.r;
        if (!isfinite(rootRadius)) return false;
        if (!(rootRadius > rEmitMinM && rootRadius < rOuterM)) {
            continue;   // off-support plane crossing: the ray passes through
        }
        if (P.diskCloudPorosity > 1e-4 && P.diskTurbulence > 1e-4) {
            // Fragmented disk (--disk-cloud-porosity, mri-eddy): evaluate the
            // dissipation field at exactly the (r, phi_BL, retarded t) the
            // compose stage will use for this hit, and let gaps pass the ray
            // on to the next crossing (far side, lower lensed image).
            KerrState blRoot;
            if (!trace_kerr_ks_bl_state_v1(
                    root, blSpin, integrationSpin, mass, blRoot)) {
                return false;
            }
            float phiBL = fmod(blRoot.phi, 2.0 * M_PI);
            if (phiBL < 0.0) phiBL += 2.0 * M_PI;
            float dn, vn;
            if (disk_mri_eddy_field_v1(blRoot.r, phiBL, blRoot.t - observerT,
                                       P, dn, vn)) {
                float opacity = disk_mri_eddy_clump_opacity_v1(
                    dn / sqrt(vn), clamp(P.diskCloudPorosity, 0.0, 0.95));
                // Per-ray, per-crossing draw: keyed on the ray and a coarse
                // (r, phi) cell so a retried step reproduces the decision.
                float u = disk_mri_eddy_hash01(
                    raySeed, uint(blRoot.r * 8.0), uint(phiBL * 64.0) + 0x9A7Eu);
                if (u >= opacity) continue;   // gap: optically thin gas
            }
        }
        event.found = 1u;
        event.fraction = rootFraction;
        event.state = root;
        return true;
    }
    return true;
}

static inline bool trace_kerr_ks_thin_surface_ray_v1(constant Params& P,
                                                     ObserverStateV1 O,
                                                     float3 dir,
                                                     texture2d<float, access::sample> diskAtlasTex,
                                                     thread CollisionInfo& info)
{
    const float mass = 1.0;
    float a = P.spin;
    float integrationSpin = -a;
    float massLen = 0.5 * P.rs;
    float diskInner = disk_inner_radius_m(P);
    uint raySeed = as_type<uint>(dir.x) * 73856093u
                 ^ as_type<uint>(dir.y) * 19349663u
                 ^ as_type<uint>(dir.z) * 83492791u;
    float diskInnerM = diskInner / max(massLen, 1e-12);
    float rEmitMinM = disk_emit_min_radius_m(P) / max(massLen, 1e-12);
    float rOuterM = P.re / max(massLen, 1e-12);

    KSPrimaryCandidateObserverV1 observer;
    KerrKSCartMetric observerMetric;
    if (!ks_primary_candidate_observer_from_bl_v1(
            O, a, mass, observer, observerMetric)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 2.0;
        return false;
    }
    float3 nLocal = normalize(float3(
        dot(dir, P.planeX), dot(dir, P.planeY), dot(dir, P.z)
    ));
    if (!all(isfinite(nLocal))) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 3.0;
        return false;
    }
    float4 q = -observer.u +
        nLocal.x * observer.right +
        nLocal.y * observer.up +
        nLocal.z * observer.back;
    float4 p = ks_primary_candidate_lower_v1(observerMetric, q);
    float qObserver = dot(p, observer.u);
    float qNull = dot(p, q);
    float launchScale = max(dot(abs(p), abs(q)), FLT_MIN);
    constexpr float launchTolerance = 2.0e-4;
    if (!all(isfinite(q)) || !all(isfinite(p)) ||
        !(qObserver > 0.0) ||
        abs(qObserver - 1.0) >
            launchTolerance * max(abs(qObserver), 1.0) ||
        abs(qNull) > launchTolerance * launchScale) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 4.0;
        return false;
    }

    KerrKSCartState state = kerr_ks_cart_state(observer.event, p);
    KerrKSCartGeometry initialGeometry;
    if (!kerr_ks_cartesian_geometry(
            state.X.yzw, integrationSpin, mass, initialGeometry)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 5.0;
        return false;
    }
    float initialTwoH =
        kerr_ks_cartesian_two_hamiltonian(state, initialGeometry);
    float initialScale =
        kerr_ks_cartesian_hamiltonian_scale(state, initialGeometry);
    KerrKSInvariantGateV1 gate;
    gate.initialPT = state.P.x;
    gate.initialPPhi = kerr_ks_cartesian_p_phi(state);
    if (!kerr_ks_cartesian_killing_tensor_k_v1(
            state, integrationSpin, mass, gate.initialKillingTensor,
            gate.killingTensorScale)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 6.0;
        return false;
    }
    gate.momentumScale = max(
        max(length(state.P), abs(gate.initialPPhi)), FLT_MIN
    );
    // The unprojected KS integrator is run at the candidate's validated
    // 1e-6 relative tolerance regardless of --kerr-tol: the 2e-4 conservation
    // caps are fail-closed gates, and at 1e-5 the accumulated |2H| drift of
    // long photon-sphere orbits reaches them.
    gate.relativeTolerance = 1.0e-6;
    gate.absoluteTolerance = max(1.0e-7, 0.1 * gate.relativeTolerance);
    gate.hamiltonianCap = min(
        2.0e-3, max(2.0e-4, 16.0 * gate.relativeTolerance)
    );
    gate.killingCap = gate.hamiltonianCap;
    gate.killingTensorCap = gate.hamiltonianCap;
    if (!(initialScale > 0.0) || !isfinite(initialTwoH) ||
        abs(initialTwoH) / initialScale > gate.hamiltonianCap) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 6.0;
        return false;
    }
    // DP5(4) is not symplectic: each accepted step may move |2H|, p_phi and
    // the Killing tensor by up to about its local error tolerance, so the
    // drift of an error-controlled ray grows linearly with path length.  The
    // candidate's fixed 2e-4 caps are kept for paths up to 100 steps and then
    // grow as 2 * tol * N_accepted, never beyond 2e-3 (normalized null
    // violation; at most ~0.1% in g, below 8-bit display quantization).  A
    // drift not explained by the controlled local error still fails closed.
    // Fixed caps made long photon-ring paths at a >= 0.99 fail by
    // construction, and projecting H only moved the drift into p_phi / K.
    const float baseConservationCap = gate.hamiltonianCap;
    // Conserved BL constants of the backward tangent, q.u_obs = 1.
    KerrRayConstants rayConstants = {
        -gate.initialPT, gate.initialPPhi, 1.0, 1.0
    };

    float horizonRadicand = kerr_compensated_product_sum(
        mass, mass, -a, a
    );
    float escapeRadiusMeters = trace_outer_escape_radius_for_observer_m(
        P, O.eventBL.y * massLen
    );
    float escapeRadius = escapeRadiusMeters / max(massLen, 1.0e-12);
    float horizonRadius = mass + sqrt(horizonRadicand);
    constexpr float eventRadiusTolerance = 2.0e-5;
    if (!(horizonRadicand > 0.0) ||
        !(initialGeometry.r > horizonRadius + eventRadiusTolerance) ||
        !(escapeRadius > initialGeometry.r + eventRadiusTolerance) ||
        !isfinite(escapeRadius)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 7.0;
        return false;
    }

    // KS-VOL-3: mri-eddy-volume-v1 replaces the z = 0 crossing by a
    // transfer march through the |z| <= 4H slab (pcdSourceC.z = kappa_c > 0
    // selects it; 0 keeps the thin route bit-identical).
    bool volumeMode = P.pcdSourceC.z > 0.0;
    KerrKSVolumeMediumV1 volMedium = kerr_ks_volume_medium_from_params_v1(
        P, rEmitMinM, rOuterM, diskInnerM, horizonRadius);
    KerrKSVolumeAccumV1 volAcc;
    volAcc.xyz = float3(0.0);
    volAcc.tFg = 1.0;
    volAcc.tau = 0.0;
    volAcc.sumW = 0.0;
    volAcc.sumWG = 0.0;
    volAcc.sumWT = 0.0;
    volAcc.sumWR = 0.0;
    volAcc.crossings = 0u;
    volAcc.samples = 0u;
    for (uint k = 0u; k < 37u; ++k) volAcc.tBand[k] = 1.0;
    // EXPERIMENTAL radiation-table medium (--disk-radiation-table): the
    // header row of the atlas texture replaces the slab; a missing or
    // malformed header fails closed (noise 30).
    if (volumeMode && P.mriEddyPhysicsVersion == 3u &&
        !kerr_ks_volume_table_header_v1(diskAtlasTex, horizonRadius, volMedium)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 30.0;
        return false;
    }

    float h = max(P.h, 1.0e-6);
    float hMin = max(min(P.h * 0.0001, 1.0e-5), 1.0e-7);
    float hMax = max(P.h * 8.0, hMin);
    // Far-field step cap.  A fixed affine cap (8 h) makes the step count grow
    // linearly with camera distance: a camera at ~444 M ran escaping rays into
    // the step limit and took ~65x longer per ray than one at 44 M.  Beyond
    // kKSFarFieldRadiusM the cap grows with r; DP5 error control, the
    // conservation caps and the certified surface/event root search still
    // govern every step.
    constexpr float kKSFarFieldRadiusM = 64.0;
    constexpr float kKSFarFieldStepFraction = 0.02;
    float currentR = initialGeometry.r;
    int stepMultiplier = max(P.kerrSubsteps, 1);
    int targetSteps = min(P.maxSteps * stepMultiplier, 40000);
    int accepted = 0;
    int rejected = 0;
    int attempts = 0;
    int attemptBudget = max(targetSteps * 12, 1);
    float affine = 0.0;
    float lastAttemptedH = h;
    float maxEmbeddedError = 0.0;
    float maxNormalizedHamiltonian = abs(initialTwoH) / initialScale;
    bool allowAtlasOverrides =
        (FC_PHYSICS_MODE != 2u) &&
        (FC_PHYSICS_MODE != 0u || P.diskAtlasMode != 0u);
    bool allowPlunge = FC_PHYSICS_MODE != 0u;
    info.terminalStatus = RayTerminalStatusStepLimit;

    while (accepted < targetSteps && attempts < attemptBudget) {
        attempts += 1;
        float pathCap = min(2.0e-3, max(
            baseConservationCap,
            2.0 * gate.relativeTolerance * float(accepted)));
        gate.hamiltonianCap = pathCap;
        gate.killingCap = pathCap;
        gate.killingTensorCap = pathCap;
        KerrKSCartDP5Trial trial;
        bool trialValid = kerr_ks_cartesian_dp5_trial(
            state, h, integrationSpin, mass,
            gate.absoluteTolerance, gate.absoluteTolerance,
            gate.relativeTolerance, trial
        );
        float hMaxLocal = (currentR > kKSFarFieldRadiusM)
            ? max(hMax, kKSFarFieldStepFraction * currentR) : hMax;
        KerrKSCartAdaptiveDecision decision;
        if (!kerr_ks_cartesian_adaptive_decision(
                trialValid, trialValid ? trial.errorNorm : 0.0,
                h, hMin, hMaxLocal, decision)) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            info.noise = 8.0;
            break;
        }
        lastAttemptedH = h;
        if (decision.accepted == 0u) {
            rejected += 1;
            float previousH = h;
            h = decision.nextStep;
            if (abs(previousH) <= hMin * 1.0001 &&
                abs(h) <= hMin * 1.0001) {
                info.terminalStatus = RayTerminalStatusAdaptiveRejectLimit;
                info.noise = 8.0;
                break;
            }
            continue;
        }

        KerrKSCartState parent = state;
        float parentStep = h;

        KerrKSCartGeometry trialGeometry;
        if (!kerr_ks_cartesian_geometry(
                trial.state5.X.yzw, integrationSpin, mass, trialGeometry)) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            info.noise = 9.0;
            break;
        }
        float trialTwoH =
            kerr_ks_cartesian_two_hamiltonian(trial.state5, trialGeometry);
        float trialScale =
            kerr_ks_cartesian_hamiltonian_scale(trial.state5, trialGeometry);
        float normalizedHamiltonian = abs(trialTwoH) / trialScale;
        float normalizedPTDrift =
            abs(trial.state5.P.x - gate.initialPT) / gate.momentumScale;
        float normalizedPPhiDrift =
            abs(kerr_ks_cartesian_p_phi(trial.state5) - gate.initialPPhi) /
            gate.momentumScale;
        float trialKillingTensor = 0.0;
        float trialKillingTensorScale = 0.0;
        bool trialKillingTensorValid =
            kerr_ks_cartesian_killing_tensor_k_v1(
                trial.state5, integrationSpin, mass,
                trialKillingTensor, trialKillingTensorScale
            );
        float normalizedKillingTensorDrift = trialKillingTensorValid
            ? abs(trialKillingTensor - gate.initialKillingTensor) /
                gate.killingTensorScale
            : 3.402823466e38;
        if (!(trialScale > 0.0) || !isfinite(normalizedHamiltonian) ||
            !isfinite(normalizedPTDrift) ||
            !isfinite(normalizedPPhiDrift) ||
            !isfinite(normalizedKillingTensorDrift)) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            info.noise = 10.0;
            break;
        }
        if (normalizedHamiltonian > gate.hamiltonianCap ||
            normalizedPTDrift > gate.killingCap ||
            normalizedPPhiDrift > gate.killingCap ||
            normalizedKillingTensorDrift > gate.killingTensorCap) {
            rejected += 1;
            float previousH = h;
            h = copysign(max(0.5 * abs(h), hMin), h);
            if (abs(previousH) <= hMin * 1.0001 &&
                abs(h) <= hMin * 1.0001) {
                info.terminalStatus = RayTerminalStatusAdaptiveRejectLimit;
                info.noise = 10.0;
                break;
            }
            continue;
        }

        KerrKSCartRHS parentRHS;
        KerrKSCartRHS endpointRHS;
        KSPrimaryEventCertificateV1 eventCertificate;
        uint eventCertificatePath = KSPrimaryEventCertificatePathNoneV1;
        constexpr uint eventCertificateTargetDepth = 20u;
        bool endpointRHSValid =
            kerr_ks_cartesian_dp5_stage_rhs(
                parent, integrationSpin, mass, parentRHS) &&
            kerr_ks_cartesian_dp5_stage_rhs(
                trial.state5, integrationSpin, mass, endpointRHS);
        float3 hermiteDerivative0 = endpointRHSValid
            ? parentStep * parentRHS.dX.yzw : float3(0.0);
        float3 hermiteDerivative1 = endpointRHSValid
            ? parentStep * endpointRHS.dX.yzw : float3(0.0);
        bool eventCertificateCallValid =
            endpointRHSValid &&
            ks_primary_certify_events_v1(
                parent.X.yzw, trial.state5.X.yzw,
                hermiteDerivative0, hermiteDerivative1,
                integrationSpin, horizonRadius, escapeRadius,
                eventCertificateTargetDepth, eventCertificate,
                eventCertificatePath
            );
        bool eventCertificateResolved =
            eventCertificateCallValid &&
            (eventCertificate.status == KSPrimaryEventCertNoneV1 ||
             (eventCertificate.status == KSPrimaryEventCertEventV1 &&
              eventCertificate.valid != 0u &&
              (eventCertificate.eventKind == KSPrimaryEventKindHorizonV1 ||
               eventCertificate.eventKind == KSPrimaryEventKindEscapeV1)));

        KerrKSCartEventCandidate terminalCandidate;
        ks_primary_candidate_empty_event_v1(parent, terminalCandidate);
        uint terminalKind = 0u;
        bool directEventResolved = true;
        if (eventCertificateResolved &&
            eventCertificate.status == KSPrimaryEventCertEventV1) {
            directEventResolved =
                ks_primary_candidate_direct_certified_event_v1(
                    parent, parentStep, integrationSpin, mass,
                    eventCertificate, horizonRadius, escapeRadius,
                    eventRadiusTolerance, gate.absoluteTolerance,
                    gate.relativeTolerance, gate.hamiltonianCap,
                    gate.initialPT, gate.initialPPhi, gate.momentumScale,
                    gate.killingCap, gate.initialKillingTensor,
                    gate.killingTensorScale, gate.killingTensorCap,
                    terminalCandidate
                );
            terminalKind = eventCertificate.eventKind;
        }

        KerrKSPlaneEventV1 diskEvent;
        diskEvent.found = 0u;
        diskEvent.fraction = -1.0;
        diskEvent.state = parent;
        diskEvent.maxTrialError = 0.0;
        diskEvent.maxNormalizedHamiltonian = 0.0;
        diskEvent.maxNormalizedPTDrift = 0.0;
        diskEvent.maxNormalizedPPhiDrift = 0.0;
        diskEvent.maxNormalizedKillingTensorDrift = 0.0;
        bool diskResolved = true;
        KerrKSVolumeAccumV1 volStep = volAcc;
        bool volAbsorbed = false;
        bool volInvalid = false;
        float volAbsorbedFraction = -1.0;
        uint volRetryReason = 0u;
        if (eventCertificateResolved && directEventResolved) {
            float maxFraction = (terminalCandidate.found != 0u)
                ? terminalCandidate.fraction : 1.0;
            if (volumeMode) {
                diskResolved = trace_kerr_ks_volume_march_v1(
                    parent, trial.state5, parentStep,
                    hermiteDerivative0, hermiteDerivative1, maxFraction,
                    integrationSpin, mass, gate, volMedium, rayConstants,
                    P, a, O.eventBL.x, massLen, volStep, diskEvent,
                    volAbsorbed, volAbsorbedFraction, volInvalid,
                    volRetryReason, diskAtlasTex
                );
            } else {
                diskResolved = trace_kerr_ks_disk_event_v1(
                    parent, trial.state5, parentStep,
                    hermiteDerivative0, hermiteDerivative1, maxFraction,
                    integrationSpin, mass, gate, rEmitMinM, rOuterM, diskEvent,
                    P, a, O.eventBL.x, raySeed
                );
            }
        }
        if (!eventCertificateResolved || !directEventResolved ||
            !diskResolved) {
            // Escape band.  Near the escape sphere the binary32 interval
            // certificate can stay ambiguous for every step size: the ray
            // creeps up to ~1e-4 M below R and fails closed (Q=11; seen for
            // near-equatorial rays with rcp 150, R = 450 M).  A future-directed
            // ray that is outgoing, beyond every source (r > r_out) and within
            // the band below R cannot meet anything before R, so it escapes
            // from the parent state.  The bending left over the band is
            // O(M band / R^2), far below one pixel.
            float escapeBand = max(1.0e-5 * escapeRadius,
                                   64.0 * eventRadiusTolerance);
            if (!eventCertificateResolved && endpointRHSValid &&
                currentR > rOuterM &&
                escapeRadius - currentR <= escapeBand &&
                dot(parent.X.yzw, parentRHS.dX.yzw) > 0.0 &&
                parent.P.x < 0.0) {
                state = parent;
                info.terminalStatus = RayTerminalStatusOuterEscape;
                break;
            }
            rejected += 1;
            float previousH = h;
            h = copysign(max(0.5 * abs(h), hMin), h);
            if (abs(previousH) <= hMin * 1.0001 &&
                abs(h) <= hMin * 1.0001) {
                info.terminalStatus = RayTerminalStatusAdaptiveRejectLimit;
                // 11 = Hermite segment not certified; 17 = direct terminal
                // bracket failed; 18 = disk-plane root unresolved.
                info.noise = !eventCertificateResolved ? 11.0
                    : (!directEventResolved ? 17.0 : 18.0);
                // Volume march retry: 32 = slab events not certified,
                // 33 = per-step sub-sample cap, 34 = DP5 sub-state failed.
                if (volumeMode && info.noise == 18.0 && volRetryReason != 0u) {
                    info.noise = 31.0 + float(volRetryReason);
                }
                break;
            }
            continue;
        }

        accepted += 1;
        maxEmbeddedError = max(maxEmbeddedError, max(
            trial.errorNorm,
            max(terminalCandidate.maxTrialError, diskEvent.maxTrialError)));
        maxNormalizedHamiltonian = max(maxNormalizedHamiltonian, max(
            normalizedHamiltonian,
            max(terminalCandidate.maxNormalizedHamiltonian,
                diskEvent.maxNormalizedHamiltonian)));

        if (volumeMode) {
            volAcc = volStep;
            if (volInvalid) {
                // 31 = volume sample/BL map failed or the per-ray sample cap.
                info.terminalStatus = RayTerminalStatusInvalidState;
                info.noise = 31.0;
                break;
            }
            if (volAbsorbed) {
                affine += parentStep * volAbsorbedFraction;
                trace_kerr_ks_volume_commit_v1(info, volAcc, dir,
                                               rayConstants.qT);
                info.terminalStatus = RayTerminalStatusDiskHit;
                return true;
            }
        }

        if (diskEvent.found != 0u) {
            KerrState blHit;
            if (!trace_kerr_ks_bl_state_v1(
                    diskEvent.state, a, integrationSpin, mass, blHit)) {
                info.terminalStatus = RayTerminalStatusInvalidState;
                info.noise = 19.0;
                break;
            }
            KerrSurfaceHitState hitState;
            hitState.valid = true;
            hitState.rootAttempted = true;
            hitState.rootUnresolved = false;
            hitState.hitState = blHit;
            hitState.hitState.t = blHit.t - O.eventBL.x;
            hitState.hitState.phi = fmod(blHit.phi, 2.0 * M_PI);
            if (hitState.hitState.phi < 0.0) {
                hitState.hitState.phi += 2.0 * M_PI;
            }
            hitState.r_M = blHit.r;
            hitState.dxy = blHit.r * massLen;
            hitState.hitPos = conv(
                hitState.dxy, blHit.theta, hitState.hitState.phi
            );
            KerrState blParent;
            hitState.segEnd = hitState.hitPos;
            hitState.segStart = trace_kerr_ks_bl_state_v1(
                    parent, a, integrationSpin, mass, blParent)
                ? conv(blParent.r * massLen, blParent.theta, blParent.phi)
                : hitState.hitPos - dir;
            hitState.phiHit = atan2(hitState.hitPos.y, hitState.hitPos.x);
            affine += parentStep * diskEvent.fraction;
            if (trace_commit_kerr_refined_surface_hit(
                    P, hitState, dir, a, rayConstants, massLen,
                    diskInner, diskInnerM, diskAtlasTex,
                    allowAtlasOverrides, allowPlunge, info)) {
                return true;
            }
            if (info.terminalStatus != RayTerminalStatusInvalidState) {
                info.terminalStatus = RayTerminalStatusInvalidState;
            }
            // 21/22/23 = commit stage (k.u, temperature, mu); 20 = other.
            if (!(info.noise >= 21.0)) info.noise = 20.0;
            break;
        }

        if (terminalCandidate.found != 0u) {
            state = terminalCandidate.state;
            affine += parentStep * terminalCandidate.fraction;
            if (terminalKind == KSPrimaryEventKindHorizonV1) {
                info.terminalStatus = RayTerminalStatusHorizonCapture;
            } else if (terminalKind == KSPrimaryEventKindEscapeV1 &&
                       state.P.x < 0.0) {
                info.terminalStatus = RayTerminalStatusOuterEscape;
            } else {
                info.terminalStatus = RayTerminalStatusInvalidState;
                info.noise = 13.0;
            }
            h = decision.nextStep;
            break;
        }

        state = trial.state5;
        currentR = trialGeometry.r;
        affine += parentStep;
        h = decision.nextStep;
    }

    if (info.terminalStatus == RayTerminalStatusStepLimit &&
        attempts >= attemptBudget && accepted < targetSteps) {
        info.terminalStatus = RayTerminalStatusAdaptiveRejectLimit;
        info.noise = 15.0;
    }

    // Miss telemetry in the legacy Kerr terminal layout (BL r, theta,
    // {last h, max embedded error, max normalized |2H|, rejected},
    // q_t, Carter Q).  An escaped miss stores the asymptotic sky direction
    // below; every other miss keeps the launch direction in direct_world.xyz.
    KerrKSCartGeometry finalGeometry;
    float finalRadius = 0.0;
    float finalTheta = 0.0;
    if (kerr_ks_cartesian_geometry(
            state.X.yzw, integrationSpin, mass, finalGeometry)) {
        finalRadius = finalGeometry.r;
        finalTheta = acos(clamp(state.X.w / max(finalRadius, 1.0e-12),
                                -1.0, 1.0));
    } else if (info.terminalStatus != RayTerminalStatusInvalidState) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        info.noise = 14.0;
    }
    bool failed = info.terminalStatus != RayTerminalStatusHorizonCapture &&
                  info.terminalStatus != RayTerminalStatusOuterEscape;
    trace_record_terminal_diagnostics(
        info, finalRadius * massLen, escapeRadiusMeters, accepted, affine
    );
    info.ct = max(finalRadius, 0.0);
    info.T = finalTheta;
    info.v_disk = float4(
        abs(lastAttemptedH), maxEmbeddedError, maxNormalizedHamiltonian,
        float(max(rejected, 0))
    );
    info.direct_world.w = rayConstants.qT;
    if (!failed) {
        float lMinusAE = rayConstants.qPhi + a * rayConstants.qT;
        info.noise = gate.initialKillingTensor - lMinusAE * lMinusAE;
    }
    if (volumeMode && !failed && (volAcc.sumW > 0.0 || volAcc.tFg < 1.0)) {
        // Gas in front of a horizon/escape terminal: direct-linear volume
        // radiance; the background behind it is not composited (v1).
        trace_kerr_ks_volume_commit_v1(info, volAcc, dir, rayConstants.qT);
        return true;
    }
    if (info.terminalStatus == RayTerminalStatusOuterEscape) {
        // The KS azimuth differs from BL by Phi_s(r) = O(a/r); BL is the
        // camera's chart and Phi_s -> 0 at infinity.
        KerrState escapeBL;
        if (trace_kerr_ks_bl_state_v1(state, a, integrationSpin, mass,
                                      escapeBL)) {
            trace_store_kerr_escape_sky_dir_v1(info, escapeBL, a, rayConstants);
        }
    }
    return false;
}

// Opt-in raw collision record for the OBS-TETRAD-1 production validator.
// This bypasses source tracing only when ObserverFlagRayDiagnostic is set.
// Schema v1 (Schwarzschild compatibility): ct=observer normalization,
// T=observer/default energy ratio, v_disk={legacy angular constant,q_r,
// q_theta,1}. Schema v2 (Kerr): ct=q.u_obs/(q.u_obs)=1,
// T=(q.u_obs)/(q.u_ZAMO), v_disk={q_phi,q_r,q_theta,2}, and
// direct_world.w=q_t. direct_world.xyz is the backward coordinate-world
// direction, noise/emit_r/emit_phi=n_LOS^(right,up,back), emit_z=observer
// mode. It is diagnostic state, not an emission hit.
static inline void trace_store_observer_ray_diagnostic(thread CollisionInfo& info,
                                                       float3 dirWorld,
                                                       float observerEnergy,
                                                       float observerEnergyRatio,
                                                       float angularConstant,
                                                       float qPr,
                                                       float qPtheta,
                                                       float qT,
                                                       float schemaVersion,
                                                       constant Params& P,
                                                       ObserverStateV1 O) {
    float3 nLocal = normalize(float3(dot(dirWorld, P.planeX),
                                     dot(dirWorld, P.planeY),
                                     dot(dirWorld, P.z)));
    info.hit = 0u;
    info.terminalStatus = RayTerminalStatusUnset;
    info.ct = observerEnergy;
    info.T = observerEnergyRatio;
    info.v_disk = float4(angularConstant, qPr, qPtheta, schemaVersion);
    info.direct_world = float4(dirWorld, qT);
    info.noise = nLocal.x;
    info.emit_r_norm = nLocal.y;
    info.emit_phi = nLocal.z;
    info.emit_z_norm = float(O.header.z);
}

static inline float2 oct_encode_unit(float3 n) {
    float3 v = n / max(abs(n.x) + abs(n.y) + abs(n.z), 1e-12);
    float2 e = v.xy;
    if (v.z < 0.0) {
        float2 s = float2((e.x >= 0.0) ? 1.0 : -1.0,
                          (e.y >= 0.0) ? 1.0 : -1.0);
        e = (1.0 - abs(float2(e.y, e.x))) * s;
    }
    return e;
}

static inline float3 oct_decode_unit(float2 e) {
    float3 v = float3(e.x, e.y, 1.0 - abs(e.x) - abs(e.y));
    if (v.z < 0.0) {
        float2 s = float2((v.x >= 0.0) ? 1.0 : -1.0,
                          (v.y >= 0.0) ? 1.0 : -1.0);
        v.xy = (1.0 - abs(float2(v.y, v.x))) * s;
    }
    float len2 = dot(v, v);
    return (len2 > 1e-20) ? normalize(v) : float3(0.0, 0.0, 1.0);
}

static inline CollisionLite32 pack_collision_lite32(const CollisionInfo rec) {
    CollisionLite32 out;
    float3 dir = rec.direct_world.xyz;
    float len2 = dot(dir, dir);
    if (!(len2 > 1e-20)) dir = float3(0.0, 0.0, 1.0);
    else dir = normalize(dir);
    float2 dirOct = oct_encode_unit(dir);
    out.vDiskXYZ_T = float4(rec.v_disk.x, rec.v_disk.y, rec.v_disk.z, rec.T);
    float hitOrTerminal = -float(max(rec.terminalStatus, RayTerminalStatusUnset));
    if (rec.hit != 0u) {
        // Positive 10..11 carries the versioned thin-surface mu_emit while
        // preserving 1 as the legacy hit marker. Negative integers remain
        // terminal classes, so the compact ABI stays unambiguous.
        bool hasMuEmit = rec.direct_world.w <= -1.0 && rec.direct_world.w >= -2.0001;
        float muEmit = clamp(-rec.direct_world.w - 1.0, 0.0, 1.0);
        hitOrTerminal = hasMuEmit ? (10.0 + muEmit) : 1.0;
    }
    out.noise_dirOct_hit = float4(rec.noise, dirOct.x, dirOct.y, hitOrTerminal);
    return out;
}

static inline CollisionInfo unpack_collision_lite32(const CollisionLite32 recLite) {
    CollisionInfo rec;
    rec.hit = (recLite.noise_dirOct_hit.w > 0.5) ? 1u : 0u;
    rec.ct = 0.0;
    rec.T = max(recLite.vDiskXYZ_T.w, 0.0);
    rec.terminalStatus = (rec.hit != 0u)
        ? RayTerminalStatusDiskHit
        : uint(clamp(round(-recLite.noise_dirOct_hit.w),
                     float(RayTerminalStatusUnset),
                     float(RayTerminalStatusAdaptiveRejectLimit)));
    rec.v_disk = float4(recLite.vDiskXYZ_T.xyz, 0.0);
    float hitEncoding = recLite.noise_dirOct_hit.w;
    float directW = (hitEncoding >= 9.5)
        ? -(1.0 + clamp(hitEncoding - 10.0, 0.0, 1.0))
        : 0.0;
    rec.direct_world = float4(oct_decode_unit(recLite.noise_dirOct_hit.yz), directW);
    rec.noise = recLite.noise_dirOct_hit.x;
    rec.emit_r_norm = 0.0;
    rec.emit_phi = 0.0;
    rec.emit_z_norm = 0.0;
    return rec;
}

static inline void disk_set_fast_light_procedural_source_at_event(
    thread CollisionInfo& info,
    float3 emissionEventPos,
    constant Params& P,
    texture2d<float, access::sample> diskAtlasTex)
{
    // Fast-light source contract: evaluate the local procedural field at the
    // refined emission event and at the single snapshot P.diskFlowTime. The
    // signed rec.ct lane remains available only to the separately admitted
    // observer slow-light mapping; raw path length and world-segment geometry
    // are not source inputs here.
    float sampleR = length(float2(emissionEventPos.x, emissionEventPos.y));
    float phiPos = atan2(emissionEventPos.y, emissionEventPos.x);
    float sampleZ = emissionEventPos.z;
    float baseNoise = 0.0;
    if (P.diskNoiseModel == 1u) {
        // Perlin mode: wide local smoothing and gentle contrast to keep a soft,
        // cloud-like streak texture rather than hard ring banding.
        float n0 = disk_perlin_texture_noise(sampleR, phiPos, sampleZ, P);
        float dPhi = 0.030;
        float dR = max(0.020 * P.rs, 1e-6);
        float nPhiF = disk_perlin_texture_noise(sampleR, phiPos + dPhi, sampleZ, P);
        float nPhiB = disk_perlin_texture_noise(sampleR, phiPos - dPhi, sampleZ, P);
        float nRF = disk_perlin_texture_noise(sampleR + dR, phiPos, sampleZ, P);
        float nRB = disk_perlin_texture_noise(max(sampleR - dR, 1.0001 * P.rs), phiPos, sampleZ, P);
        float smooth = 0.36 * n0 + 0.22 * nPhiF + 0.22 * nPhiB + 0.10 * nRF + 0.10 * nRB;
        float flowSoft = 2.0 * disk_cloud_noise(sampleR, phiPos, sampleZ, 0.0, P) - 1.0;
        smooth = mix(smooth, flowSoft, 0.22);
        float centered = smooth / (1.0 + 0.75 * abs(smooth));
        float soft = 0.5 + 0.5 * centered;
        baseNoise = clamp(0.5 + (soft - 0.5) * 0.64, 0.0, 1.0);
    } else if (P.diskNoiseModel == 2u) {
        baseNoise = clamp(disk_perlin_texture_noise(sampleR, phiPos, sampleZ, P), 0.0, 1.0);
    } else if (P.diskNoiseModel == 3u) {
        baseNoise = disk_classic_stripe_noise(sampleR, phiPos, sampleZ, P);
    } else if (P.diskNoiseModel == 5u) {
        baseNoise = clamp(disk_feb24_raw_perlin_texture_noise(sampleR, phiPos, sampleZ, P), -1.0, 1.0);
    } else {
        baseNoise = disk_cloud_noise(sampleR, phiPos, sampleZ, 0.0, P);
    }
    float atlasDensity = clamp(disk_sample_atlas(sampleR, phiPos, P, diskAtlasTex).y, 0.0, 1.0);
    float densityBlend = (P.diskAtlasMode != 0u) ? clamp(P.diskAtlasDensityBlend, 0.0, 1.0) : 0.0;
    if (FC_PHYSICS_MODE == 1u) {
        float rH = disk_horizon_radius_m(P);
        float rIn = disk_inner_radius_m(P);
        float x = clamp((sampleR - rH) / max(rIn - rH, 1e-6), 0.0, 1.0);
        float xSoft = smoothstep(0.0, 1.0, x);
        float plungeKeep = smoothstep(0.20, 0.95, xSoft);
        // Reduce high-contrast texture inside plunging region to avoid stitched center look.
        baseNoise = mix(0.12, baseNoise, plungeKeep);
        densityBlend *= plungeKeep;
    }
    info.noise = mix(baseNoise, atlasDensity, densityBlend);
}

static inline bool grmhd_visible_mode_enabled() {
    return (FC_PHYSICS_MODE == 3u && visible_mode_enabled_fc());
}

static inline bool grmhd_raw_debug_enabled(constant Params& P) {
    return (FC_PHYSICS_MODE == 3u &&
            FC_TRACE_DEBUG_OFF == 0u &&
            (P.diskGrmhdDebugView >= 1u && P.diskGrmhdDebugView <= 4u));
}

static inline bool grmhd_state_debug_enabled(constant Params& P) {
    bool physicsSupportsDebug = (FC_PHYSICS_MODE == 3u) ||
                                (FC_PHYSICS_MODE == 2u && P.diskVolumeMode != 0u);
    bool invariantLedger =
        FC_COVARIANT_GRMHD_RT != 0u &&
        FC_TRACE_DEBUG_OFF != 0u &&
        (P.diskGrmhdDebugView == 68u ||
         P.diskGrmhdDebugView == 69u);
    bool genericStateDebug =
        FC_TRACE_DEBUG_OFF == 0u &&
            ((P.diskGrmhdDebugView >= 10u && P.diskGrmhdDebugView <= 19u) ||
             P.diskGrmhdDebugView == 20u ||
             (P.diskGrmhdDebugView >= 23u && P.diskGrmhdDebugView <= 54u) ||
             (P.diskGrmhdDebugView >= 56u && P.diskGrmhdDebugView <= 59u) ||
             P.diskGrmhdDebugView == 66u ||
             P.diskGrmhdDebugView == 67u);
    return physicsSupportsDebug && (invariantLedger || genericStateDebug);
}

static inline bool grmhd_pol_debug_enabled(constant Params& P) {
    return (FC_PHYSICS_MODE == 3u &&
            FC_TRACE_DEBUG_OFF == 0u &&
            P.diskGrmhdDebugView == 9u);
}

#define BH_INCLUDE_VOLUME_TRANSPORT_COMMIT 1
#include "VolumeTransport/commit.metal"
#undef BH_INCLUDE_VOLUME_TRANSPORT_COMMIT

static inline bool trace_commit_volume_hit(thread const VolumeAccum& volumeA,
                                           bool volumeMode,
                                           float diskInner,
                                           float3 volumeObsDir,
                                           float ctLen,
                                           float impactRs,
                                           constant Params& P,
                                           thread CollisionInfo& info)
{
    PreparedVolumeHit prepared = trace_prepare_volume_hit(volumeA, volumeMode, diskInner, volumeObsDir, P);
    if (!prepared.valid) {
        // A strict covariant ray that transported positive invariant intensity
        // must not silently disappear if the final physical brightness-
        // temperature inversion rejects it.  Preserve the legacy FC0 miss
        // behavior, but make this an explicit scientific-lane failure.
        if (FC_COVARIANT_GRMHD_RT != 0u && volumeA.I > 0.0) {
            info.terminalStatus = RayTerminalStatusInvalidState;
        }
        return false;
    }
    info.ct  = ctLen;
    trace_store_volume_hit(volumeA, prepared, P, info);
    if (P.rayBundleJacobian == 0u &&
        (grmhd_visible_mode_enabled() ||
         (FC_PHYSICS_MODE == 2u && P.diskVolumeMode != 0u))) {
        // Original camera-ray impact parameter. Compose uses this only for
        // diagnostics and observer-side presentation; scientific/debug output
        // is not attenuated by it.
        info.direct_world.w = max(impactRs, 0.0);
    }
    return true;
}

// noinline: kernels call this up to 5x (renderBHLinearGlobal's 4-subray
// thin-reference bundle plus the single-ray branch, kept when
// FC_TRACE_DEBUG_OFF=1). Inlining every copy made that specialization take
// ~335 s in the Metal backend compile; a call compiles it once (~49 s).
static __attribute__((noinline)) bool trace_single_ray(constant Params& P,
                                    ObserverStateV1 O,
                                    constant GRMHDPhysicalUnitsV1& U,
                                    constant GRMHDNativeGridV1& N,
                                    float x,
                                    float y,
                                    texture2d<float, access::sample> diskAtlasTex,
                                    texture3d<float, access::sample> diskVol0Tex,
                                    texture3d<float, access::sample> diskVol1Tex,
                                    thread CollisionInfo& info)
{
    // Sub-pixel-jitter TAA: motionBlurParams.zw carry a per-pass camera jitter
    // in pixel units. They default to (0,0) (set in ParamsBuilderPacking), so an
    // unjittered render is byte-for-byte identical and every pixel-invariance /
    // raw-purity gate stays green. When temporal AA is active the host varies the
    // jitter across passes (Halton 2,3) and averages linear radiance, which is an
    // observation-pipeline sampling choice only -- the per-ray geodesic physics,
    // hit logic, and transfer are untouched.
    float jx = P.motionBlurParams.z;
    float jy = P.motionBlurParams.w;
    // n_LOS points from the observer into the scene. Metric initializers turn
    // this screen direction into the past-directed integration tangent q=-k.
    float3 dir = normalize((x + jx) * P.planeX + (y + jy) * P.planeY - P.d * P.z);

    init_collision_info(info);
    if (!observer_state_v1_valid(O)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        return false;
    }
    if (FC_COVARIANT_GRMHD_RT != 0u &&
        !rt_covariant_grmhd_config_valid_v1(P, U, N)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        return false;
    }
    if (trace_razor_thin_launch_is_exactly_coplanar(P, O, dir)) {
        info.terminalStatus = RayTerminalStatusInvalidState;
        return false;
    }
    info.direct_world = float4(-normalize(dir), 0.0);

    // Kerr with exactly a=0 is Schwarzschild.  Use the regular spherical ray
    // chart for this exact limit instead of forcing Boyer-Lindquist evolution
    // through its polar coordinate singularity.  Non-zero spins, however
    // small, remain on the Kerr Hamiltonian path and are covered separately by
    // the a->0 convergence gate.
    if (metric_uses_schwarzschild_chart(P)) {
        float3 physicalBackwardDir = dir;
        float observerEnergyScale = 0.0;
        if (!observer_init_schwarzschild_backward(dir, P, O, physicalBackwardDir, observerEnergyScale)) {
            info.terminalStatus = RayTerminalStatusInvalidState;
            return false;
        }
        info.direct_world = float4(-physicalBackwardDir, 0.0);
        if ((O.header.w & ObserverFlagRayDiagnostic) != 0u) {
            trace_store_observer_ray_diagnostic(info, physicalBackwardDir,
                                                observerEnergyScale, observerEnergyScale,
                                                0.0, 0.0, 0.0,
                                                0.0, 1.0, P, O);
            return false;
        }
        float3 newX = normalize(P.camPos);
        float3 planeNormal = cross(newX, physicalBackwardDir);
        if (dot(planeNormal, planeNormal) < 1.0e-12) {
            planeNormal = cross(newX, P.planeX);
        }
        float3 newZ = normalize(planeNormal);
        float3 newY = cross(newZ, newX);
        float r0 = length(P.camPos);
        bool invariantDiagnostic =
            (O.header.w & ObserverFlagSchwarzschildInvariantDiagnostic) != 0u;
        return trace_schwarzschild_ray(P, U, physicalBackwardDir, newX, newY, newZ, r0,
                                       observerEnergyScale, invariantDiagnostic,
                                       diskAtlasTex, diskVol0Tex, diskVol1Tex, info);
    }

    return trace_kerr_ray(P, O, U, N, dir, diskAtlasTex, diskVol0Tex, diskVol1Tex, info);
}

#define BH_INCLUDE_VISIBLE_TRANSPORT_BRIDGE 1
#include "Visible/bridge.metal"
#undef BH_INCLUDE_VISIBLE_TRANSPORT_BRIDGE

#define BH_INCLUDE_VOLUME_RT_BUNDLE 1
#include "Bundle/ray_bundle.metal"
#undef BH_INCLUDE_VOLUME_RT_BUNDLE

struct TraceTerminalLedgerLocal {
    uint counts[7];
    uint consistencyFailures;
};

static inline void trace_terminal_ledger_init_local(
    thread TraceTerminalLedgerLocal& ledger)
{
    for (uint status = 0u; status < 7u; ++status) ledger.counts[status] = 0u;
    ledger.consistencyFailures = 0u;
}

static inline void trace_terminal_ledger_record_local(
    bool traced,
    thread const CollisionInfo& rec,
    thread TraceTerminalLedgerLocal& ledger)
{
    uint status = rec.terminalStatus;
    if (status > RayTerminalStatusAdaptiveRejectLimit) {
        status = RayTerminalStatusInvalidState;
        ledger.consistencyFailures += 1u;
    }
    ledger.counts[status] += 1u;

    bool hasContribution = rec.hit != 0u;
    bool consistent = traced == hasContribution;
    if (status == RayTerminalStatusDiskHit) {
        consistent = consistent && traced && hasContribution;
    } else if (status == RayTerminalStatusHorizonCapture ||
               status == RayTerminalStatusOuterEscape) {
        // A volume contribution may survive at a physical radial boundary.
    } else {
        consistent = consistent && !traced && !hasContribution;
    }
    if (!consistent) ledger.consistencyFailures += 1u;
}

static inline void trace_terminal_ledger_flush_global(
    thread const TraceTerminalLedgerLocal& ledger,
    device atomic_uint* counters)
{
    for (uint status = 0u; status < 7u; ++status) {
        if (ledger.counts[status] > 0u) {
            atomic_fetch_add_explicit(&(counters[1u + status]),
                                      ledger.counts[status],
                                      memory_order_relaxed);
        }
    }
    if (ledger.consistencyFailures > 0u) {
        atomic_fetch_add_explicit(&(counters[8]),
                                  ledger.consistencyFailures,
                                  memory_order_relaxed);
    }
}

static inline void renderBH_core_simple(constant Params& P,
                                        ObserverStateV1 O,
                                        constant GRMHDPhysicalUnitsV1& U,
                                        constant GRMHDNativeGridV1& N,
                                        device CollisionInfo* outInfo,
                                        texture2d<float, access::sample> diskAtlasTex,
                                        texture3d<float, access::sample> diskVol0Tex,
                                        texture3d<float, access::sample> diskVol1Tex,
                                        uint2 gid,
                                        uint outIndex)
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint idx = outIndex;

    uint gx = gid.x + P.offsetX;
    uint gy = gid.y + P.offsetY;
    float x = (float(gx) + 0.5) - float(P.fullWidth)  * 0.5;
    float y = (float(gy) + 0.5) - float(P.fullHeight) * 0.5;

    CollisionInfo out;
    trace_single_ray(P, O, U, N, x, y, diskAtlasTex, diskVol0Tex, diskVol1Tex, out);
    outInfo[idx] = out;
}

static inline void renderBH_core_bundle(constant Params& P,
                                        ObserverStateV1 O,
                                        constant GRMHDPhysicalUnitsV1& U,
                                        constant GRMHDNativeGridV1& N,
                                        device CollisionInfo* outInfo,
                                        texture2d<float, access::sample> diskAtlasTex,
                                        texture3d<float, access::sample> diskVol0Tex,
                                        texture3d<float, access::sample> diskVol1Tex,
                                        uint2 gid,
                                        uint outIndex,
                                        thread TraceTerminalLedgerLocal& terminalLedger)
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint idx = outIndex;

    uint gx = gid.x + P.offsetX;
    uint gy = gid.y + P.offsetY;
    float baseX = (float(gx) + 0.5) - float(P.fullWidth)  * 0.5;
    float baseY = (float(gy) + 0.5) - float(P.fullHeight) * 0.5;

    const float2 ssaaJitter[4] = {
        float2(-0.25, -0.25),
        float2( 0.25, -0.25),
        float2(-0.25,  0.25),
        float2( 0.25,  0.25)
    };
    const uint sampleCount = 4u;
    const float sampleW = 1.0 / 4.0;
    const float diffOffset = 0.25;

    bool haveHit = false;
    bool thinReferenceBundle = (FC_PHYSICS_MODE == 0u &&
                                (P.visibleTeffModel == 3u || P.visibleTeffModel == 4u) &&
                                FC_TRACE_DEBUG_OFF != 0u);
    bool bundleLinearAnchors = thinReferenceBundle ||
                               (FC_PHYSICS_MODE == 3u &&
                                FC_VISIBLE_MODE != 0u &&
                                P.visiblePhotosphereRhoThreshold <= 0.0 &&
                                FC_TRACE_DEBUG_OFF != 0u);
    bool bundleVisibleSpectrum = (FC_PHYSICS_MODE == 3u &&
                                  FC_VISIBLE_MODE != 0u &&
                                  FC_TRACE_DEBUG_OFF != 0u);
    float sumTemp4 = 0.0;
    float sumI = 0.0;
    float sumMuEmit = 0.0;
    float sumMuWeight = 0.0;
    float sumHitWeight = 0.0;
    float hitCoverage = 0.0;
    float sumEmitR = 0.0;
    float sumEmitPhi = 0.0;
    float sumEmitPhiCos = 0.0;
    float sumEmitPhiSin = 0.0;
    float sumEmitZ = 0.0;
    float3 sumVisibleXYZ = float3(0.0);
    bool haveVisibleXYZ = false;
    CollisionInfo firstHitInfo;
    init_collision_info(firstHitInfo);
    bool haveFirstHitInfo = false;
    CollisionInfo sampleInfos[4];
    uint sampleHits[4] = {0u, 0u, 0u, 0u};
    for (uint s = 0u; s < sampleCount; ++s) {
        init_collision_info(sampleInfos[s]);
    }

    CollisionInfo centerInfo;
    init_collision_info(centerInfo);
    bool centerTraced = trace_single_ray(
        P, O, U, N, baseX, baseY,
        diskAtlasTex, diskVol0Tex, diskVol1Tex, centerInfo);
    trace_terminal_ledger_record_local(centerTraced, centerInfo, terminalLedger);
    bool centerHit = centerTraced && (centerInfo.hit != 0u);
    CollisionInfo diffXInfo;
    CollisionInfo diffYInfo;
    init_collision_info(diffXInfo);
    init_collision_info(diffYInfo);
    bool diffXHit = false;
    bool diffYHit = false;
    if (P.rayBundleJacobian != 0u) {
        bool diffXTraced = trace_single_ray(
            P, O, U, N, baseX + 0.5, baseY,
            diskAtlasTex, diskVol0Tex, diskVol1Tex, diffXInfo);
        bool diffYTraced = trace_single_ray(
            P, O, U, N, baseX, baseY + 0.5,
            diskAtlasTex, diskVol0Tex, diskVol1Tex, diffYInfo);
        trace_terminal_ledger_record_local(diffXTraced, diffXInfo, terminalLedger);
        trace_terminal_ledger_record_local(diffYTraced, diffYInfo, terminalLedger);
        diffXHit = diffXTraced && (diffXInfo.hit != 0u);
        diffYHit = diffYTraced && (diffYInfo.hit != 0u);
    }

    for (uint s = 0u; s < sampleCount; ++s) {
        float2 j = ssaaJitter[s];
        float x = baseX + j.x;
        float y = baseY + j.y;

        CollisionInfo subInfo;
        init_collision_info(subInfo);
        bool hit = trace_single_ray(P, O, U, N, x, y, diskAtlasTex, diskVol0Tex, diskVol1Tex, subInfo);
        trace_terminal_ledger_record_local(hit, subInfo, terminalLedger);
        if (!hit || subInfo.hit == 0u) continue;
        sampleInfos[s] = subInfo;
        sampleHits[s] = 1u;
    }

    float bundleJacW = 1.0;
    bool haveBundleJacW = false;
    if (P.rayBundleJacobian != 0u) {
        if (centerHit && diffXHit && diffYHit) {
            haveBundleJacW = ray_bundle_compute_center_diff_weight(P, centerInfo, diffXInfo, diffYInfo, 0.5, bundleJacW);
        }
        if (!haveBundleJacW) {
            haveBundleJacW = ray_bundle_compute_emitpos_bundle_weight(P, sampleInfos, sampleHits, bundleJacW);
        }
    }

    for (uint s = 0u; s < sampleCount; ++s) {
        if (sampleHits[s] == 0u) continue;
        float2 j = ssaaJitter[s];
        float x = baseX + j.x;
        float y = baseY + j.y;
        CollisionInfo subInfo = sampleInfos[s];
        if (!haveFirstHitInfo) {
            firstHitInfo = subInfo;
            haveFirstHitInfo = true;
        }

        float jacW = 1.0;
        if (P.rayBundleJacobian != 0u) {
            jacW = haveBundleJacW
                ? bundleJacW
                : ray_bundle_compute_jacobian_weight(P, O, x, y, diffOffset, subInfo);
        }

        float tSafe = clamp(subInfo.T, 0.0, 1e9);
        float t2 = tSafe * tSafe;
        float t4Raw = t2 * t2;
        float scalarIRaw = max(subInfo.v_disk.w, 0.0);
        if (!haveHit) {
            haveHit = true;
        }

        float weightedW = jacW * sampleW;
        sumHitWeight += weightedW;
        hitCoverage += sampleW;
        sumTemp4 += t4Raw * weightedW;
        sumI += scalarIRaw * weightedW;
        if (thinReferenceBundle &&
            subInfo.direct_world.w <= -1.0 && subInfo.direct_world.w >= -2.0001) {
            sumMuEmit += clamp(-subInfo.direct_world.w - 1.0, 0.0, 1.0) * weightedW;
            sumMuWeight += weightedW;
        }
        if (bundleLinearAnchors) {
            sumEmitR += max(subInfo.emit_r_norm, 0.0) * weightedW;
            if (thinReferenceBundle) {
                sumEmitPhiCos += cos(subInfo.emit_phi) * weightedW;
                sumEmitPhiSin += sin(subInfo.emit_phi) * weightedW;
            } else {
                sumEmitPhi += max(subInfo.emit_phi, 0.0) * weightedW;
            }
            sumEmitZ += max(subInfo.emit_z_norm, 0.0) * weightedW;
        }
        if (bundleVisibleSpectrum) {
            bool xyzOk = false;
            float3 xyz = ray_bundle_visible_xyz_from_collision(subInfo, P, xyzOk);
            if (xyzOk) {
                sumVisibleXYZ += xyz * weightedW;
                haveVisibleXYZ = true;
            }
        }
    }

    if (!haveHit && centerHit) {
        haveHit = true;
        firstHitInfo = centerInfo;
        haveFirstHitInfo = true;

        float tSafe = clamp(centerInfo.T, 0.0, 1e9);
        float t2 = tSafe * tSafe;
        sumTemp4 = t2 * t2;
        sumI = max(centerInfo.v_disk.w, 0.0);
        if (thinReferenceBundle &&
            centerInfo.direct_world.w <= -1.0 && centerInfo.direct_world.w >= -2.0001) {
            sumMuEmit = clamp(-centerInfo.direct_world.w - 1.0, 0.0, 1.0);
            sumMuWeight = 1.0;
        }
        sumHitWeight = 1.0;
        hitCoverage = 1.0;
        if (bundleLinearAnchors) {
            sumEmitR = max(centerInfo.emit_r_norm, 0.0);
            if (thinReferenceBundle) {
                sumEmitPhiCos = cos(centerInfo.emit_phi);
                sumEmitPhiSin = sin(centerInfo.emit_phi);
            } else {
                sumEmitPhi = max(centerInfo.emit_phi, 0.0);
            }
            sumEmitZ = max(centerInfo.emit_z_norm, 0.0);
        }
        if (bundleVisibleSpectrum) {
            bool xyzOk = false;
            float3 xyz = ray_bundle_visible_xyz_from_collision(centerInfo, P, xyzOk);
            if (xyzOk) {
                sumVisibleXYZ = xyz;
                haveVisibleXYZ = true;
            }
        }
    }

    CollisionInfo out;
    init_collision_info(out);
    if (!haveHit) {
        // Preserve the center ray's physical terminal class. The previous
        // reinitialization collapsed capture/escape/invalid/step-limit to unset.
        out = centerInfo;
        outInfo[idx] = out;
        return;
    }

    out = (centerHit ? centerInfo : firstHitInfo);
    if (!centerHit && haveFirstHitInfo) {
        out = firstHitInfo;
    }
    out.hit = 1u;
    if (sumTemp4 > 0.0 && isfinite(sumTemp4)) {
        out.T = pow(sumTemp4, 0.25);
    }
    out.v_disk.w = max(sumI, 0.0);
    if (bundleVisibleSpectrum && haveVisibleXYZ) {
        out.emit_r_norm = max(sumVisibleXYZ.x, 0.0);
        out.emit_phi = max(sumVisibleXYZ.y, 0.0);
        out.emit_z_norm = max(sumVisibleXYZ.z, 0.0);
        out.noise = -100.0; // Sentinel: visible XYZ pre-averaged in render stage.
    } else if (thinReferenceBundle && bundleLinearAnchors && sumHitWeight > 0.0) {
        // Thin visible reference may use the four traced sub-pixel hits as a
        // source-footprint sample, but only when they agree on one coherent disk
        // patch. Around caustics or partial disk silhouettes the source points
        // can be unrelated; keep the center/first-hit coordinate there and use
        // the bundle only as a coverage factor.
        float invW = 1.0 / max(sumHitWeight, 1e-6);
        float phiCoherence = length(float2(sumEmitPhiCos, sumEmitPhiSin)) * invW;
        bool coherentThinPatch = (hitCoverage > 0.999) && (phiCoherence > 0.965);
        if (coherentThinPatch) {
            out.emit_r_norm = max(sumEmitR * invW, 0.0);
            out.emit_phi = atan2(sumEmitPhiSin, sumEmitPhiCos);
            out.emit_z_norm = max(sumEmitZ * invW, 0.0);
        }
        out.v_disk.w = clamp(hitCoverage, 0.0, 1.0);
    } else if (bundleLinearAnchors) {
        out.emit_r_norm = max(sumEmitR, 0.0);
        out.emit_phi = max(sumEmitPhi, 0.0);
        out.emit_z_norm = max(sumEmitZ, 0.0);
    }
    if (thinReferenceBundle && sumMuWeight > 0.0) {
        float muEmit = clamp(sumMuEmit / sumMuWeight, 0.0, 1.0);
        out.direct_world.w = -(1.0 + muEmit);
    } else if (P.rayBundleJacobian != 0u) {
        // Preserve the computed bundle Jacobian weight for collision-debug inspection.
        // Thin-surface bundles reserve w for the physical mu_emit encoding.
        out.direct_world.w = bundleJacW;
    }

    outInfo[idx] = out;
}

static inline bool renderBH_use_bundle(constant Params& P) {
    return (P.rayBundleSSAA != 0u &&
            ((FC_PHYSICS_MODE == 3u && FC_VISIBLE_MODE != 0u) ||
             (FC_PHYSICS_MODE == 0u && (P.visibleTeffModel == 3u || P.visibleTeffModel == 4u))) &&
            FC_TRACE_DEBUG_OFF != 0u);
}

kernel void renderBH(constant Params& P [[buffer(0)]],
                     device CollisionInfo* outInfo [[buffer(1)]],
                     constant ObserverStateV1& O [[buffer(4)]],
                     constant GRMHDPhysicalUnitsV1& U [[buffer(5)]],
                     constant GRMHDNativeGridV1& N [[buffer(8)]],
                     texture2d<float, access::sample> diskAtlasTex [[texture(0)]],
                     texture3d<float, access::sample> diskVol0Tex [[texture(1)]],
                     texture3d<float, access::sample> diskVol1Tex [[texture(2)]],
                     uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint idx = gid.y * P.width + gid.x;
    if (renderBH_use_bundle(P)) {
        TraceTerminalLedgerLocal terminalLedger;
        trace_terminal_ledger_init_local(terminalLedger);
        renderBH_core_bundle(P, O, U, N, outInfo, diskAtlasTex, diskVol0Tex,
                             diskVol1Tex, gid, idx, terminalLedger);
    } else {
        renderBH_core_simple(P, O, U, N, outInfo, diskAtlasTex, diskVol0Tex, diskVol1Tex, gid, idx);
    }
}

kernel void renderBHGlobal(constant Params& P [[buffer(0)]],
                           device CollisionInfo* outInfo [[buffer(1)]],
                           constant ObserverStateV1& O [[buffer(4)]],
                           constant GRMHDPhysicalUnitsV1& U [[buffer(5)]],
                           constant GRMHDNativeGridV1& N [[buffer(8)]],
                           texture2d<float, access::sample> diskAtlasTex [[texture(0)]],
                           texture3d<float, access::sample> diskVol0Tex [[texture(1)]],
                           texture3d<float, access::sample> diskVol1Tex [[texture(2)]],
                           uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint gx = gid.x + P.offsetX;
    uint gy = gid.y + P.offsetY;
    if (gx >= P.fullWidth || gy >= P.fullHeight) return;
    uint gidx = gy * P.fullWidth + gx;
    if (renderBH_use_bundle(P)) {
        TraceTerminalLedgerLocal terminalLedger;
        trace_terminal_ledger_init_local(terminalLedger);
        renderBH_core_bundle(P, O, U, N, outInfo, diskAtlasTex, diskVol0Tex,
                             diskVol1Tex, gid, gidx, terminalLedger);
    } else {
        renderBH_core_simple(P, O, U, N, outInfo, diskAtlasTex, diskVol0Tex, diskVol1Tex, gid, gidx);
    }
}

kernel void renderBHClassic(constant Params& P [[buffer(0)]],
                            device CollisionInfo* outInfo [[buffer(1)]],
                            constant ObserverStateV1& O [[buffer(4)]],
                            constant GRMHDPhysicalUnitsV1& U [[buffer(5)]],
                            constant GRMHDNativeGridV1& N [[buffer(8)]],
                            texture2d<float, access::sample> diskAtlasTex [[texture(0)]],
                            texture3d<float, access::sample> diskVol0Tex [[texture(1)]],
                            texture3d<float, access::sample> diskVol1Tex [[texture(2)]],
                            uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint idx = gid.y * P.width + gid.x;
    renderBH_core_simple(P, O, U, N, outInfo, diskAtlasTex, diskVol0Tex, diskVol1Tex, gid, idx);
}

kernel void renderBHClassicLite(constant Params& P [[buffer(0)]],
                                device CollisionLite32* outInfo [[buffer(1)]],
                                constant ObserverStateV1& O [[buffer(4)]],
                                constant GRMHDPhysicalUnitsV1& U [[buffer(5)]],
                                constant GRMHDNativeGridV1& N [[buffer(8)]],
                                texture2d<float, access::sample> diskAtlasTex [[texture(0)]],
                                texture3d<float, access::sample> diskVol0Tex [[texture(1)]],
                                texture3d<float, access::sample> diskVol1Tex [[texture(2)]],
                                uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint gx = gid.x + P.offsetX;
    uint gy = gid.y + P.offsetY;
    float x = (float(gx) + 0.5) - float(P.fullWidth)  * 0.5;
    float y = (float(gy) + 0.5) - float(P.fullHeight) * 0.5;

    CollisionInfo out;
    trace_single_ray(P, O, U, N, x, y, diskAtlasTex, diskVol0Tex, diskVol1Tex, out);
    uint idx = gid.y * P.width + gid.x;
    outInfo[idx] = pack_collision_lite32(out);
}

kernel void renderBHClassicLiteGlobal(constant Params& P [[buffer(0)]],
                                      device CollisionLite32* outInfo [[buffer(1)]],
                                      constant ObserverStateV1& O [[buffer(4)]],
                                      constant GRMHDPhysicalUnitsV1& U [[buffer(5)]],
                                      constant GRMHDNativeGridV1& N [[buffer(8)]],
                                      texture2d<float, access::sample> diskAtlasTex [[texture(0)]],
                                      texture3d<float, access::sample> diskVol0Tex [[texture(1)]],
                                      texture3d<float, access::sample> diskVol1Tex [[texture(2)]],
                                      uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint gx = gid.x + P.offsetX;
    uint gy = gid.y + P.offsetY;
    if (gx >= P.fullWidth || gy >= P.fullHeight) return;
    float x = (float(gx) + 0.5) - float(P.fullWidth)  * 0.5;
    float y = (float(gy) + 0.5) - float(P.fullHeight) * 0.5;

    CollisionInfo out;
    trace_single_ray(P, O, U, N, x, y, diskAtlasTex, diskVol0Tex, diskVol1Tex, out);
    uint gidx = gy * P.fullWidth + gx;
    outInfo[gidx] = pack_collision_lite32(out);
}

kernel void renderBHClassicGlobal(constant Params& P [[buffer(0)]],
                                  device CollisionInfo* outInfo [[buffer(1)]],
                                  constant ObserverStateV1& O [[buffer(4)]],
                                  constant GRMHDPhysicalUnitsV1& U [[buffer(5)]],
                                  constant GRMHDNativeGridV1& N [[buffer(8)]],
                                  texture2d<float, access::sample> diskAtlasTex [[texture(0)]],
                                  texture3d<float, access::sample> diskVol0Tex [[texture(1)]],
                                  texture3d<float, access::sample> diskVol1Tex [[texture(2)]],
                                  uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint gx = gid.x + P.offsetX;
    uint gy = gid.y + P.offsetY;
    if (gx >= P.fullWidth || gy >= P.fullHeight) return;
    uint gidx = gy * P.fullWidth + gx;
    renderBH_core_simple(P, O, U, N, outInfo, diskAtlasTex, diskVol0Tex, diskVol1Tex, gid, gidx);
}

kernel void renderBHKSCartesianPrimaryCandidate(
    constant Params& P [[buffer(0)]],
    device CollisionInfo* outInfo [[buffer(1)]],
    constant ObserverStateV1& O [[buffer(4)]],
    uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint gx = gid.x + P.offsetX;
    uint gy = gid.y + P.offsetY;
    float x = (float(gx) + 0.5) - float(P.fullWidth) * 0.5;
    float y = (float(gy) + 0.5) - float(P.fullHeight) * 0.5;
    CollisionInfo out;
    trace_ks_cartesian_primary_candidate_v1(
        P, O, x, y, out
    );
    outInfo[gid.y * P.width + gid.x] = out;
}

kernel void renderBHKSCartesianPrimaryCandidateGlobal(
    constant Params& P [[buffer(0)]],
    device CollisionInfo* outInfo [[buffer(1)]],
    constant ObserverStateV1& O [[buffer(4)]],
    uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint gx = gid.x + P.offsetX;
    uint gy = gid.y + P.offsetY;
    if (gx >= P.fullWidth || gy >= P.fullHeight) return;
    float x = (float(gx) + 0.5) - float(P.fullWidth) * 0.5;
    float y = (float(gy) + 0.5) - float(P.fullHeight) * 0.5;
    CollisionInfo out;
    trace_ks_cartesian_primary_candidate_v1(
        P, O, x, y, out
    );
    outInfo[gy * P.fullWidth + gx] = out;
}

kernel void renderBHKSCartesianPrimaryCandidateLite(
    constant Params& P [[buffer(0)]],
    device CollisionLite32* outInfo [[buffer(1)]],
    constant ObserverStateV1& O [[buffer(4)]],
    uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint gx = gid.x + P.offsetX;
    uint gy = gid.y + P.offsetY;
    float x = (float(gx) + 0.5) - float(P.fullWidth) * 0.5;
    float y = (float(gy) + 0.5) - float(P.fullHeight) * 0.5;
    CollisionInfo out;
    trace_ks_cartesian_primary_candidate_v1(
        P, O, x, y, out
    );
    outInfo[gid.y * P.width + gid.x] = pack_collision_lite32(out);
}

kernel void renderBHKSCartesianPrimaryCandidateLiteGlobal(
    constant Params& P [[buffer(0)]],
    device CollisionLite32* outInfo [[buffer(1)]],
    constant ObserverStateV1& O [[buffer(4)]],
    uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint gx = gid.x + P.offsetX;
    uint gy = gid.y + P.offsetY;
    if (gx >= P.fullWidth || gy >= P.fullHeight) return;
    float x = (float(gx) + 0.5) - float(P.fullWidth) * 0.5;
    float y = (float(gy) + 0.5) - float(P.fullHeight) * 0.5;
    CollisionInfo out;
    trace_ks_cartesian_primary_candidate_v1(
        P, O, x, y, out
    );
    outInfo[gy * P.fullWidth + gx] = pack_collision_lite32(out);
}

kernel void renderBHBundle(constant Params& P [[buffer(0)]],
                           device CollisionInfo* outInfo [[buffer(1)]],
                           device atomic_uint* terminalCounters [[buffer(3)]],
                           constant ObserverStateV1& O [[buffer(4)]],
                           constant GRMHDPhysicalUnitsV1& U [[buffer(5)]],
                           constant GRMHDNativeGridV1& N [[buffer(8)]],
                           texture2d<float, access::sample> diskAtlasTex [[texture(0)]],
                           texture3d<float, access::sample> diskVol0Tex [[texture(1)]],
                           texture3d<float, access::sample> diskVol1Tex [[texture(2)]],
                           uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint idx = gid.y * P.width + gid.x;
    TraceTerminalLedgerLocal terminalLedger;
    trace_terminal_ledger_init_local(terminalLedger);
    renderBH_core_bundle(P, O, U, N, outInfo, diskAtlasTex, diskVol0Tex,
                         diskVol1Tex, gid, idx, terminalLedger);
    trace_terminal_ledger_flush_global(terminalLedger, terminalCounters);
}

kernel void renderBHBundleGlobal(constant Params& P [[buffer(0)]],
                                 device CollisionInfo* outInfo [[buffer(1)]],
                                 device atomic_uint* terminalCounters [[buffer(3)]],
                                 constant ObserverStateV1& O [[buffer(4)]],
                                 constant GRMHDPhysicalUnitsV1& U [[buffer(5)]],
                                 constant GRMHDNativeGridV1& N [[buffer(8)]],
                                 texture2d<float, access::sample> diskAtlasTex [[texture(0)]],
                                 texture3d<float, access::sample> diskVol0Tex [[texture(1)]],
                                 texture3d<float, access::sample> diskVol1Tex [[texture(2)]],
                                 uint2 gid [[thread_position_in_grid]])
{
    if (gid.x >= P.width || gid.y >= P.height) return;
    uint gx = gid.x + P.offsetX;
    uint gy = gid.y + P.offsetY;
    if (gx >= P.fullWidth || gy >= P.fullHeight) return;
    uint gidx = gy * P.fullWidth + gx;
    TraceTerminalLedgerLocal terminalLedger;
    trace_terminal_ledger_init_local(terminalLedger);
    renderBH_core_bundle(P, O, U, N, outInfo, diskAtlasTex, diskVol0Tex,
                         diskVol1Tex, gid, gidx, terminalLedger);
    trace_terminal_ledger_flush_global(terminalLedger, terminalCounters);
}

#if defined(BH_ENABLE_KS_TRAJECTORY_PROBE) && \
    (BH_ENABLE_KS_TRAJECTORY_PROBE)
// KS-GEO-2 validation-only adaptive trajectory/event readback.  This probe is
// deliberately absent from every renderer dispatch table.  It integrates the
// Cartesian KS canonical state without null projection or Carter momentum
// reconstruction and exposes enough ledger state for an independent host
// oracle to audit accept/reject and terminal ordering.
constant uint KerrKSTrajectoryProbeMarkerV1 = 0x4b535452u; // "KSTR"
constant uint KerrKSTrajectoryProbeVersionV1 = 1u;
constant uint KerrKSTrajectoryProbeInputBytesV1 = 128u;
constant uint KerrKSTrajectoryProbeOutputBytesV1 = 320u;
constant uint KerrKSTrajectoryProbeFullMaskV1 = 0xffu;
constant uint KerrKSTrajectoryInputFlagValid = 1u << 0;
constant uint KerrKSTrajectoryInputFlagHorizonEvent = 1u << 1;
constant uint KerrKSTrajectoryInputFlagEscapeEvent = 1u << 2;
constant uint KerrKSTrajectoryInputFlagsKnown =
    KerrKSTrajectoryInputFlagValid |
    KerrKSTrajectoryInputFlagHorizonEvent |
    KerrKSTrajectoryInputFlagEscapeEvent;
constant uint KerrKSTrajectoryEventNone = 0u;
constant uint KerrKSTrajectoryEventHorizon = 1u;
constant uint KerrKSTrajectoryEventEscape = 2u;

struct KerrKSCartesianTrajectoryInputV1 {
    uint4 header;       // version, 128, row id (=gid), flags
    float4 X0;          // T,x,y,z
    float4 P0;          // covariant p_T,p_x,p_y,p_z
    float4 spacetime;   // a, M, escape radius, maximum affine parameter
    float4 adaptive;    // h0, hMin, hMax, relative tolerance
    float4 tolerances;  // absolute X/P, event radius, fractional null cap
    uint4 budgets;      // max attempts, max accepted, root iters, scan intervals
    float4 reserved;    // exact zero in V1
}; // 128 bytes

struct KerrKSCartesianTrajectoryOutputV1 {
    uint4 header;       // marker, version, row id, validation mask
    float4 finalX;
    float4 finalP;
    float4 parentStartX;
    float4 parentStartP;
    float4 parentTrialX;
    float4 parentTrialP;
    uint4 counts;       // attempted, accepted, rejected, root evaluations
    uint4 eventInfo;    // kind, candidate mask, selected root iters, terminal
    uint4 ordering;     // root-integrated, classified, committed, priority used
    float4 affine;      // final, parent start, parent h, selected fraction
    float4 drifts;      // normalized 2H, |dp_T|, |dp_phi|, max accepted error
    float4 surfaces;    // r_+, r_escape, final r, selected event residual
    float4 candidateFractions; // horizon, escape, selected, parent error
    float4 candidateResiduals; // horizon, escape, selected, event tolerance
    float4 initialInvariants;  // 2H, p_T, p_phi, Hamiltonian scale
    float4 finalInvariants;
    float4 eventInvariants;
    float4 stepStats;   // min accepted, max accepted, last accepted, next h
    float4 reserved;
}; // 320 bytes

static inline KerrKSCartesianTrajectoryOutputV1
kerr_ks_trajectory_probe_zero(uint rowID) {
    KerrKSCartesianTrajectoryOutputV1 value;
    value.header = uint4(KerrKSTrajectoryProbeMarkerV1,
                         KerrKSTrajectoryProbeVersionV1, rowID, 0u);
    value.finalX = float4(0.0);
    value.finalP = float4(0.0);
    value.parentStartX = float4(0.0);
    value.parentStartP = float4(0.0);
    value.parentTrialX = float4(0.0);
    value.parentTrialP = float4(0.0);
    value.counts = uint4(0u);
    value.eventInfo = uint4(0u);
    value.ordering = uint4(0u);
    value.affine = float4(0.0, 0.0, 0.0, -1.0);
    value.drifts = float4(0.0);
    value.surfaces = float4(0.0);
    value.candidateFractions = float4(-1.0, -1.0, -1.0, 0.0);
    value.candidateResiduals = float4(0.0);
    value.initialInvariants = float4(0.0);
    value.finalInvariants = float4(0.0);
    value.eventInvariants = float4(0.0);
    value.stepStats = float4(0.0);
    value.reserved = float4(0.0);
    return value;
}

static inline bool kerr_ks_trajectory_probe_invariants(
    KerrKSCartState state,
    float a,
    float mass,
    thread float4& invariants,
    thread float& radius) {
    KerrKSCartGeometry geometry;
    if (!kerr_ks_cartesian_geometry(state.X.yzw, a, mass, geometry)) {
        return false;
    }
    float twoH = kerr_ks_cartesian_two_hamiltonian(state, geometry);
    float pPhi = kerr_ks_cartesian_p_phi(state);
    float scale = kerr_ks_cartesian_hamiltonian_scale(state, geometry);
    invariants = float4(twoH, state.P.x, pPhi, scale);
    radius = geometry.r;
    return all(isfinite(invariants)) && isfinite(radius) && radius > 0.0;
}

static inline void kerr_ks_trajectory_probe_update_drifts(
    float4 initialInvariants,
    float4 currentInvariants,
    thread float& maxNormalizedTwoHDrift,
    thread float& maxPTDrift,
    thread float& maxPPhiDrift) {
    float scale = max(initialInvariants.w, currentInvariants.w);
    float normalizedH = abs(currentInvariants.x - initialInvariants.x) / scale;
    maxNormalizedTwoHDrift = max(maxNormalizedTwoHDrift, normalizedH);
    maxPTDrift = max(maxPTDrift,
                     abs(currentInvariants.y - initialInvariants.y));
    maxPPhiDrift = max(maxPPhiDrift,
                       abs(currentInvariants.z - initialInvariants.z));
}

kernel void kerrKSCartesianTrajectoryProbeV1(
    device const KerrKSCartesianTrajectoryInputV1* inputs [[buffer(0)]],
    device KerrKSCartesianTrajectoryOutputV1* outputs [[buffer(1)]],
    constant uint& rowCount [[buffer(2)]],
    uint gid [[thread_position_in_grid]]) {
    if (gid >= rowCount) return;
    KerrKSCartesianTrajectoryInputV1 input = inputs[gid];
    KerrKSCartesianTrajectoryOutputV1 value =
        kerr_ks_trajectory_probe_zero(gid);

    uint flags = input.header.w;
    bool horizonEnabled =
        (flags & KerrKSTrajectoryInputFlagHorizonEvent) != 0u;
    bool escapeEnabled =
        (flags & KerrKSTrajectoryInputFlagEscapeEvent) != 0u;
    float a = input.spacetime.x;
    float mass = input.spacetime.y;
    float escapeRadius = input.spacetime.z;
    float maximumAffine = input.spacetime.w;
    float h = input.adaptive.x;
    float hMin = input.adaptive.y;
    float hMax = input.adaptive.z;
    float relativeTolerance = input.adaptive.w;
    float absoluteToleranceX = input.tolerances.x;
    float absoluteToleranceP = input.tolerances.y;
    float eventRadiusTolerance = input.tolerances.z;
    float fractionalNullCap = input.tolerances.w;
    uint maxAttempts = input.budgets.x;
    uint maxAccepted = input.budgets.y;
    uint rootIterationBudget = input.budgets.z;
    uint scanIntervals = input.budgets.w;

    float horizonRadicand = kerr_compensated_product_sum(
        mass, mass, -a, a
    );
    bool inputValid = input.header.x == KerrKSTrajectoryProbeVersionV1 &&
                      input.header.y == KerrKSTrajectoryProbeInputBytesV1 &&
                      input.header.z == gid &&
                      (flags & KerrKSTrajectoryInputFlagValid) != 0u &&
                      (flags & ~KerrKSTrajectoryInputFlagsKnown) == 0u &&
                      all(isfinite(input.X0)) && all(isfinite(input.P0)) &&
                      all(isfinite(input.spacetime)) &&
                      all(isfinite(input.adaptive)) &&
                      all(isfinite(input.tolerances)) &&
                      all(isfinite(input.reserved)) &&
                      all(input.reserved == float4(0.0)) &&
                      mass > 0.0 && abs(a) <= mass &&
                      horizonRadicand >= 0.0 && isfinite(horizonRadicand) &&
                      maximumAffine > 0.0 && h > 0.0 && hMin > 0.0 &&
                      hMax >= hMin && h >= hMin && h <= hMax &&
                      relativeTolerance > 0.0 &&
                      absoluteToleranceX > 0.0 &&
                      absoluteToleranceP > 0.0 &&
                      eventRadiusTolerance > 0.0 &&
                      fractionalNullCap > 0.0 &&
                      maxAttempts > 0u && maxAttempts <= 8192u &&
                      maxAccepted > 0u && maxAccepted <= 4096u &&
                      rootIterationBudget >= 4u &&
                      rootIterationBudget <= 48u &&
                      scanIntervals >= 2u && scanIntervals <= 64u;
    float horizonRadius = 0.0;
    if (inputValid) {
        horizonRadius = mass + sqrt(horizonRadicand);
        inputValid = isfinite(horizonRadius) && horizonRadius > 0.0 &&
                     (!escapeEnabled || escapeRadius > horizonRadius) &&
                     (escapeEnabled || escapeRadius >= 0.0);
    }
    if (!inputValid) {
        outputs[gid] = value;
        return;
    }
    value.header.w |= 1u << 0;

    KerrKSCartState state = kerr_ks_cart_state(input.X0, input.P0);
    float4 initialInvariants;
    float initialRadius = 0.0;
    if (!kerr_ks_trajectory_probe_invariants(state, a, mass,
                                             initialInvariants,
                                             initialRadius)) {
        outputs[gid] = value;
        return;
    }
    float initialNormalizedHamiltonian =
        abs(initialInvariants.x) / initialInvariants.w;
    bool initialDomainValid =
        isfinite(initialNormalizedHamiltonian) &&
        initialNormalizedHamiltonian <= fractionalNullCap &&
        (!horizonEnabled ||
         initialRadius > horizonRadius + eventRadiusTolerance) &&
        (!escapeEnabled ||
         initialRadius < escapeRadius - eventRadiusTolerance);
    if (!initialDomainValid) {
        outputs[gid] = value;
        return;
    }
    value.header.w |= 1u << 1;
    value.initialInvariants = initialInvariants;
    float initialKillingTensor = 0.0;
    float killingTensorScale = 0.0;
    if (!kerr_ks_cartesian_killing_tensor_k_v1(
            state, a, mass, initialKillingTensor,
            killingTensorScale)) {
        outputs[gid] = value;
        return;
    }

    uint attempted = 0u;
    uint accepted = 0u;
    uint rejected = 0u;
    uint rootEvaluations = 0u;
    bool integrationComplete = false;
    bool eventEvaluationValid = true;
    bool terminal = false;
    uint eventKind = KerrKSTrajectoryEventNone;
    uint candidateMask = 0u;
    uint selectedRootIterations = 0u;
    uint orderingSequence = 0u;
    uint rootIntegratedSequence = 0u;
    uint classificationSequence = 0u;
    uint commitSequence = 0u;
    uint fixedPriorityUsed = 0u;
    float affine = 0.0;
    float parentStartAffine = 0.0;
    float parentAcceptedStep = 0.0;
    float selectedFraction = -1.0;
    float selectedResidual = 0.0;
    float horizonCandidateFraction = -1.0;
    float escapeCandidateFraction = -1.0;
    float horizonCandidateResidual = 0.0;
    float escapeCandidateResidual = 0.0;
    float parentTrialError = 0.0;
    float maxNormalizedTwoHDrift = 0.0;
    float maxPTDrift = 0.0;
    float maxPPhiDrift = 0.0;
    float maxAcceptedError = 0.0;
    float maxFractionalError = 0.0;
    float maxFractionalNormalizedHamiltonian =
        initialNormalizedHamiltonian;
    float minAcceptedStep = 3.402823466e38;
    float maxAcceptedStep = 0.0;
    float lastAcceptedStep = 0.0;
    KerrKSCartState parentStartState = state;
    KerrKSCartState parentTrialState = state;
    float4 eventInvariants = float4(0.0);

    while (attempted < maxAttempts && accepted < maxAccepted) {
        float remaining = maximumAffine - affine;
        if (!(remaining > 0.0)) {
            integrationComplete = true;
            break;
        }
        float trialStep = min(h, remaining);
        if (!(trialStep > 0.0) || !isfinite(trialStep)) break;

        KerrKSCartDP5Trial trial;
        bool trialValid = kerr_ks_cartesian_dp5_trial(
            state, trialStep, a, mass, absoluteToleranceX,
            absoluteToleranceP, relativeTolerance, trial
        );
        KerrKSCartAdaptiveDecision decision;
        if (!kerr_ks_cartesian_adaptive_decision(
                trialValid, trialValid ? trial.errorNorm : 0.0,
                trialStep, hMin, hMax, decision)) break;
        attempted += 1u;
        if (decision.accepted == 0u) {
            rejected += 1u;
            h = decision.nextStep;
            // Never force a failing h_min trial through the error gate.
            if (abs(trialStep) <= hMin && abs(h) <= hMin) break;
            continue;
        }

        accepted += 1u;
        parentStartState = state;
        parentTrialState = trial.state5;
        parentStartAffine = affine;
        parentAcceptedStep = trialStep;
        parentTrialError = trial.errorNorm;
        minAcceptedStep = min(minAcceptedStep, trialStep);
        maxAcceptedStep = max(maxAcceptedStep, trialStep);
        lastAcceptedStep = trialStep;
        maxAcceptedError = max(maxAcceptedError, trial.errorNorm);

        float4 parentTrialInvariants;
        float parentTrialRadius = 0.0;
        if (!kerr_ks_trajectory_probe_invariants(
                parentTrialState, a, mass, parentTrialInvariants,
                parentTrialRadius) ||
            abs(parentTrialInvariants.x) / parentTrialInvariants.w >
                fractionalNullCap) {
            eventEvaluationValid = false;
            break;
        }

        KerrKSCartEventCandidate horizonCandidate;
        horizonCandidate.found = 0u;
        horizonCandidate.evaluations = 0u;
        horizonCandidate.maxTrialError = 0.0;
        horizonCandidate.maxNormalizedHamiltonian = 0.0;
        KerrKSCartEventCandidate escapeCandidate;
        escapeCandidate.found = 0u;
        escapeCandidate.evaluations = 0u;
        escapeCandidate.maxTrialError = 0.0;
        escapeCandidate.maxNormalizedHamiltonian = 0.0;
        if (horizonEnabled) {
            eventEvaluationValid = kerr_ks_cartesian_first_radial_event(
                parentStartState, trialStep, a, mass, horizonRadius,
                -1, eventRadiusTolerance, scanIntervals, rootIterationBudget,
                absoluteToleranceX, absoluteToleranceP, relativeTolerance,
                fractionalNullCap, initialInvariants.y,
                initialInvariants.z, 1.0, 3.402823466e38,
                initialKillingTensor, killingTensorScale,
                3.402823466e38,
                horizonCandidate
            );
            rootEvaluations += horizonCandidate.evaluations;
            maxFractionalError = max(maxFractionalError,
                                     horizonCandidate.maxTrialError);
            maxFractionalNormalizedHamiltonian = max(
                maxFractionalNormalizedHamiltonian,
                horizonCandidate.maxNormalizedHamiltonian
            );
            maxPTDrift = max(
                maxPTDrift, horizonCandidate.maxNormalizedPTDrift
            );
            maxPPhiDrift = max(
                maxPPhiDrift, horizonCandidate.maxNormalizedPPhiDrift
            );
            if (!eventEvaluationValid) break;
        }
        if (escapeEnabled) {
            eventEvaluationValid = kerr_ks_cartesian_first_radial_event(
                parentStartState, trialStep, a, mass, escapeRadius,
                1, eventRadiusTolerance, scanIntervals, rootIterationBudget,
                absoluteToleranceX, absoluteToleranceP, relativeTolerance,
                fractionalNullCap, initialInvariants.y,
                initialInvariants.z, 1.0, 3.402823466e38,
                initialKillingTensor, killingTensorScale,
                3.402823466e38,
                escapeCandidate
            );
            rootEvaluations += escapeCandidate.evaluations;
            maxFractionalError = max(maxFractionalError,
                                     escapeCandidate.maxTrialError);
            maxFractionalNormalizedHamiltonian = max(
                maxFractionalNormalizedHamiltonian,
                escapeCandidate.maxNormalizedHamiltonian
            );
            maxPTDrift = max(
                maxPTDrift, escapeCandidate.maxNormalizedPTDrift
            );
            maxPPhiDrift = max(
                maxPPhiDrift, escapeCandidate.maxNormalizedPPhiDrift
            );
            if (!eventEvaluationValid) break;
        }

        if (horizonCandidate.found != 0u) {
            candidateMask |= 1u;
            horizonCandidateFraction = horizonCandidate.fraction;
            horizonCandidateResidual = horizonCandidate.residual;
        }
        if (escapeCandidate.found != 0u) {
            candidateMask |= 2u;
            escapeCandidateFraction = escapeCandidate.fraction;
            escapeCandidateResidual = escapeCandidate.residual;
        }

        bool hasCandidate = candidateMask != 0u;
        if (hasCandidate) {
            KerrKSCartEventCandidate selectedCandidate;
            uint selectedKind = KerrKSTrajectoryEventNone;
            if (candidateMask == 1u) {
                selectedCandidate = horizonCandidate;
                selectedKind = KerrKSTrajectoryEventHorizon;
            } else if (candidateMask == 2u) {
                selectedCandidate = escapeCandidate;
                selectedKind = KerrKSTrajectoryEventEscape;
            } else {
#if defined(BH_KS_TRAJECTORY_PROBE_MUTATE_EVENT_PRIORITY) && \
    (BH_KS_TRAJECTORY_PROBE_MUTATE_EVENT_PRIORITY)
                selectedCandidate = horizonCandidate;
                selectedKind = KerrKSTrajectoryEventHorizon;
                fixedPriorityUsed = 1u;
#else
                // There is no horizon-first/escape-first branch.  Only the
                // smaller affine fraction is admissible; an exact tie between
                // distinct nested surfaces fails closed.
                if (horizonCandidate.fraction < escapeCandidate.fraction) {
                    selectedCandidate = horizonCandidate;
                    selectedKind = KerrKSTrajectoryEventHorizon;
                } else if (escapeCandidate.fraction <
                           horizonCandidate.fraction) {
                    selectedCandidate = escapeCandidate;
                    selectedKind = KerrKSTrajectoryEventEscape;
                } else {
                    eventEvaluationValid = false;
                    break;
                }
#endif
            }

            KerrKSCartState eventState = selectedCandidate.state;
#if defined(BH_KS_TRAJECTORY_PROBE_MUTATE_EVENT_ROOT_SHORTCUT) && \
    (BH_KS_TRAJECTORY_PROBE_MUTATE_EVENT_ROOT_SHORTCUT)
            // Compiled negative control: replace the required direct
            // fractional DP5 root state with endpoint interpolation.
            eventState.X = mix(parentStartState.X, parentTrialState.X,
                               selectedCandidate.fraction);
            eventState.P = mix(parentStartState.P, parentTrialState.P,
                               selectedCandidate.fraction);
#endif
            selectedFraction = selectedCandidate.fraction;
            selectedRootIterations = selectedCandidate.rootIterations;
            float selectedSurface =
                selectedKind == KerrKSTrajectoryEventHorizon
                    ? horizonRadius : escapeRadius;
            float eventRadius = 0.0;
            if (!kerr_ks_cartesian_radius_residual(
                    eventState, a, selectedSurface, selectedResidual,
                    eventRadius)) {
                eventEvaluationValid = false;
                break;
            }

            // Ordering contract: the terminal state and affine coordinate are
            // committed to the root first.  Classification is impossible
            // until that integration step has succeeded.
            state = eventState;
            affine = parentStartAffine + trialStep * selectedFraction;
            rootIntegratedSequence = ++orderingSequence;
            float eventInvariantRadius = 0.0;
            if (!kerr_ks_trajectory_probe_invariants(
                    state, a, mass, eventInvariants,
                    eventInvariantRadius) ||
                abs(eventInvariants.x) / eventInvariants.w >
                    fractionalNullCap) {
                eventEvaluationValid = false;
                break;
            }
            eventKind = selectedKind;
            classificationSequence = ++orderingSequence;
            terminal = true;
            commitSequence = ++orderingSequence;
            integrationComplete = true;
            kerr_ks_trajectory_probe_update_drifts(
                initialInvariants, eventInvariants,
                maxNormalizedTwoHDrift, maxPTDrift, maxPPhiDrift
            );
            h = decision.nextStep;
            break;
        }

        state = trial.state5;
        affine = (trialStep == remaining)
            ? maximumAffine : affine + trialStep;
        float4 acceptedInvariants;
        float acceptedRadius = 0.0;
        if (!kerr_ks_trajectory_probe_invariants(
                state, a, mass, acceptedInvariants, acceptedRadius)) {
            eventEvaluationValid = false;
            break;
        }
        if (abs(acceptedInvariants.x) / acceptedInvariants.w >
            fractionalNullCap) {
            eventEvaluationValid = false;
            break;
        }
        kerr_ks_trajectory_probe_update_drifts(
            initialInvariants, acceptedInvariants,
            maxNormalizedTwoHDrift, maxPTDrift, maxPPhiDrift
        );
        h = decision.nextStep;
        if (affine >= maximumAffine) {
            integrationComplete = true;
            break;
        }
    }

    value.finalX = state.X;
    value.finalP = state.P;
    value.parentStartX = parentStartState.X;
    value.parentStartP = parentStartState.P;
    value.parentTrialX = parentTrialState.X;
    value.parentTrialP = parentTrialState.P;
    value.counts = uint4(attempted, accepted, rejected, rootEvaluations);
    value.eventInfo = uint4(eventKind, candidateMask,
                            selectedRootIterations, terminal ? 1u : 0u);
    value.ordering = uint4(rootIntegratedSequence, classificationSequence,
                           commitSequence, fixedPriorityUsed);
    value.affine = float4(affine, parentStartAffine, parentAcceptedStep,
                          selectedFraction);
    value.drifts = float4(maxNormalizedTwoHDrift, maxPTDrift,
                          maxPPhiDrift, maxAcceptedError);
    value.candidateFractions = float4(
        horizonCandidateFraction, escapeCandidateFraction,
        selectedFraction, parentTrialError
    );
    value.candidateResiduals = float4(
        horizonCandidateResidual, escapeCandidateResidual,
        selectedResidual, eventRadiusTolerance
    );
    value.eventInvariants = eventInvariants;
    value.stepStats = float4(accepted > 0u ? minAcceptedStep : 0.0,
                             maxAcceptedStep, lastAcceptedStep, h);
    value.reserved = float4(fractionalNullCap, maxFractionalError,
                            maxFractionalNormalizedHamiltonian,
                            initialNormalizedHamiltonian);

    float4 finalInvariants;
    float finalRadius = 0.0;
    bool finalInvariantValid = kerr_ks_trajectory_probe_invariants(
        state, a, mass, finalInvariants, finalRadius
    );
    value.finalInvariants = finalInvariantValid
        ? finalInvariants : float4(0.0);
    value.surfaces = float4(horizonRadius, escapeRadius,
                            finalRadius, selectedResidual);

    if (integrationComplete) value.header.w |= 1u << 2;
    bool ledgerValid = attempted == accepted + rejected &&
                       attempted <= maxAttempts && accepted <= maxAccepted;
    if (ledgerValid) value.header.w |= 1u << 3;
    if (finalInvariantValid && all(isfinite(value.initialInvariants)) &&
        all(isfinite(value.finalInvariants)) &&
        all(isfinite(value.drifts))) value.header.w |= 1u << 4;
    if (eventEvaluationValid) value.header.w |= 1u << 5;
    bool orderingValid = !terminal ||
        (rootIntegratedSequence == 1u && classificationSequence == 2u &&
         commitSequence == 3u && selectedFraction >= 0.0 &&
         selectedFraction <= 1.0);
    if (orderingValid) value.header.w |= 1u << 6;
    bool outputFinite = all(isfinite(value.finalX)) &&
                        all(isfinite(value.finalP)) &&
                        all(isfinite(value.parentStartX)) &&
                        all(isfinite(value.parentStartP)) &&
                        all(isfinite(value.parentTrialX)) &&
                        all(isfinite(value.parentTrialP)) &&
                        all(isfinite(value.affine)) &&
                        all(isfinite(value.drifts)) &&
                        all(isfinite(value.surfaces)) &&
                        all(isfinite(value.candidateFractions)) &&
                        all(isfinite(value.candidateResiduals)) &&
                        all(isfinite(value.initialInvariants)) &&
                        all(isfinite(value.finalInvariants)) &&
                        all(isfinite(value.eventInvariants)) &&
                        all(isfinite(value.stepStats)) &&
                        all(isfinite(value.reserved));
    if (outputFinite) value.header.w |= 1u << 7;
    outputs[gid] = value;
}
#endif

#if defined(BH_ENABLE_KS_CERTIFIED_EVENT_PROBE) && \
    (BH_ENABLE_KS_CERTIFIED_EVENT_PROBE)
// KS-GEO-4A0 validation-only binary32 interval/event readback.  This ABI is
// deliberately isolated from PackedParams, ObserverStateV1, CollisionInfo,
// and every renderer dispatch function.
constant uint KerrKSCertifiedEventProbeMarkerV1 = 0x4b534345u; // "KSCE"
constant uint KerrKSCertifiedEventProbeVersionV1 = 1u;
constant uint KerrKSCertifiedEventProbeInputBytesV1 = 192u;
constant uint KerrKSCertifiedEventProbeOutputBytesV1 = 368u;
constant uint KerrKSCertifiedEventInputFlagValidV1 = 1u << 0;
constant uint KerrKSCertifiedEventInputFlagExplicitHermiteV1 = 1u << 1;
constant uint KerrKSCertifiedEventInputFlagHorizonV1 = 1u << 2;
constant uint KerrKSCertifiedEventInputFlagEscapeV1 = 1u << 3;
constant uint KerrKSCertifiedEventInputFlagDiskV1 = 1u << 4;
constant uint KerrKSCertifiedEventInputFlagDirectCommitV1 = 1u << 5;
constant uint KerrKSCertifiedEventInputFlagFractionErrorProbeV1 = 1u << 6;
constant uint KerrKSCertifiedEventInputFlagFractionHProbeV1 = 1u << 7;
constant uint KerrKSCertifiedEventInputFlagKillingProbeV1 = 1u << 8;
// Validation-only selector for the exact fast-proof/constant-storage radial
// certificate pair used by the default-off production candidate. It does not
// change the 192/368-byte probe ABI and is valid only for horizon+escape.
constant uint KerrKSCertifiedEventInputFlagProductionRadialV1 = 1u << 9;
constant uint KerrKSCertifiedEventInputGateProbeMaskV1 =
    KerrKSCertifiedEventInputFlagFractionErrorProbeV1 |
    KerrKSCertifiedEventInputFlagFractionHProbeV1 |
    KerrKSCertifiedEventInputFlagKillingProbeV1;
constant uint KerrKSCertifiedEventInputKnownFlagsV1 = 0x3ffu;
constant uint KerrKSIntervalPropertyMarkerV1 = 0x4b534950u; // "KSIP"
constant uint KerrKSIntervalPropertyVersionV1 = 1u;
constant uint KerrKSIntervalPropertyInputBytesV1 = 128u;
constant uint KerrKSIntervalPropertyOutputBytesV1 = 64u;

struct KerrKSCertifiedEventInputV1 {
    uint4 header;       // version, 192, row id (=gid), flags
    float4 X0;          // explicit: T,x,y,z; physical: canonical X0
    float4 P0;          // explicit: exact zero; physical: canonical P0
    float4 X1;          // explicit Hermite endpoint; ignored by physical row
    float4 dX0;         // explicit dX/ds; ignored by physical row
    float4 dX1;         // explicit dX/ds; ignored by physical row
    float4 spacetime;   // a, M, horizon radius, escape radius
    float4 disk;        // inner radius, outer radius, reserved, reserved
    float4 adaptive;    // parent h, absolute X/P tolerance, relative tolerance
    float4 tolerances;  // homogeneous H cap, Killing tol, event residual, zero
    uint4 budgets;      // target/max depth, nodes, stack+direct iterations
    float4 reserved;    // exact zero
}; // 192 bytes

struct KerrKSCertifiedEventOutputV1 {
    uint4 header;       // marker, version, row id, validation mask
    uint4 resultInfo;   // status, event kind, candidate mask, reason mask
    uint4 proofCounts;  // visited, max depth, uncertain nodes, disk root count
    uint4 depths;       // horizon, escape, selected, float-collapse flag
    uint4 horizonNumerators;
    uint4 escapeNumerators;
    uint4 selectedNumerators;
    uint4 disk0Numerators;
    uint4 disk1Numerators;
    uint4 disk2Numerators;
    float4 horizonBracket; // dyadic float lo, hi, width, depth (-1 invalid)
    float4 escapeBracket;
    float4 selectedBracket;
    float4 disk0Bracket;
    float4 disk1Bracket;
    float4 disk2Bracket;
    float4 floatEnclosure; // outward lo, hi, ULP span, selected fraction
    float4 eventX;
    float4 eventP;
    float4 errors;      // parent, max fractional, max H, event residual
    float4 killing;     // max pT drift, max pPhi drift, dyadic width, eval count
    float4 initial;     // initial H, pT, pPhi, parent h
    float4 reserved;
}; // 368 bytes

struct KerrKSIntervalPropertyInputV1 {
    uint4 header;       // version, 128, row id (=gid), operation
    float4 xHermite;    // value0, value1, derivative0, derivative1
    float4 yHermite;
    float4 zHermite;
    float4 parameters;  // spin, radius, point operand a, point operand b
    uint4 selectors;    // coefficient, depth, numerator low, numerator high
    uint4 ratio;        // numerator, denominator, reserved, reserved
    float4 reserved;    // exact zero
}; // 128 bytes

struct KerrKSIntervalPropertyOutputV1 {
    uint4 header;       // marker, version, row id, status/evidence mask
    float4 bounds;      // lo.hi, lo.lo, hi.hi, hi.lo
    float4 diagnostics; // raw hi, raw lo, lo total, hi total
    uint4 metadata;     // operation, coefficient, depth, reserved
}; // 64 bytes

static inline KerrKSCertHermiteScalarV1
kerr_ks_interval_property_hermite_v1(float4 values) {
    KerrKSCertHermiteScalarV1 result;
    result.value0 = values.x;
    result.value1 = values.y;
    result.derivative0 = values.z;
    result.derivative1 = values.w;
    result.valid = 1u;
    return result;
}

kernel void kerrKSIntervalPropertyProbeV1(
    device const KerrKSIntervalPropertyInputV1* inputs [[buffer(0)]],
    device KerrKSIntervalPropertyOutputV1* outputs [[buffer(1)]],
    constant uint& rowCount [[buffer(2)]],
    uint gid [[thread_position_in_grid]]) {
    if (gid >= rowCount) return;
    KerrKSIntervalPropertyInputV1 input = inputs[gid];
    KerrKSIntervalPropertyOutputV1 value;
    value.header = uint4(
        KerrKSIntervalPropertyMarkerV1,
        KerrKSIntervalPropertyVersionV1, gid, 0u
    );
    value.bounds = float4(0.0);
    value.diagnostics = float4(0.0);
    value.metadata = uint4(
        input.header.w, input.selectors.x, input.selectors.y, 0u
    );
    bool inputValid =
        input.header.x == KerrKSIntervalPropertyVersionV1 &&
        input.header.y == KerrKSIntervalPropertyInputBytesV1 &&
        input.header.z == gid && input.header.w <= 9u &&
        all(input.ratio.zw == uint2(0u)) &&
        all(input.reserved == float4(0.0));
    if (!inputValid) {
        outputs[gid] = value;
        return;
    }

    uint operation = input.header.w;
    uint coefficient = input.selectors.x;
    uint depth = input.selectors.y;
    ulong numerator = ulong(input.selectors.z) |
                      (ulong(input.selectors.w) << 32u);
    KerrKSCertIntervalV1 result =
        kerr_ks_cert_exact_interval_v1(0.0);
    float2 raw = float2(0.0);
    bool rawAvailable = false;
    bool provenExactZero = false;
    bool provenLinear = false;
    bool success = false;
    if (operation == 0u) {
        success = kerr_ks_cert_interval_add_v1(
            kerr_ks_cert_exact_interval_v1(input.parameters.z),
            kerr_ks_cert_exact_interval_v1(input.parameters.w), result
        );
    } else if (operation == 1u) {
        success = kerr_ks_cert_interval_mul_v1(
            kerr_ks_cert_exact_interval_v1(input.parameters.z),
            kerr_ks_cert_exact_interval_v1(input.parameters.w), result
        );
    } else if (operation == 2u) {
        success = kerr_ks_cert_interval_ratio_v1(
            input.ratio.x, input.ratio.y, result
        );
    } else if (operation == 3u) {
        KerrKSCertPolynomialV1 power;
        success = coefficient <= 3u &&
            kerr_ks_cert_hermite_power_v1(
                input.xHermite.x, input.xHermite.y,
                input.xHermite.z, input.xHermite.w, power);
        if (success) result = power.coefficient[coefficient];
    } else if (operation == 4u || operation == 5u) {
        KerrKSCertPolynomialV1 power;
        KerrKSCertNodeV1 root;
        success = coefficient <= 3u &&
            kerr_ks_cert_hermite_power_v1(
                input.xHermite.x, input.xHermite.y,
                input.xHermite.z, input.xHermite.w, power) &&
            kerr_ks_cert_power_to_bernstein_v1(power, 3u, root);
        if (success && operation == 5u) {
            KerrKSCertNodeV1 cell;
            success = depth <= KerrKSCertMaximumDepthV1 &&
                numerator < (1ul << depth) &&
                kerr_ks_cert_restrict_cell_v1(
                    root, numerator, depth, cell);
            if (success) root = cell;
        }
        if (success) result = root.coefficient[coefficient];
    } else if (operation == 6u || operation == 7u) {
        KerrKSCertPolynomialV1 position[3];
        success = coefficient <= (operation == 6u ? 6u : 5u);
        const float4 hermite[3] = {
            input.xHermite, input.yHermite, input.zHermite
        };
        for (uint axis = 0u; axis < 3u && success; ++axis) {
            success = kerr_ks_cert_hermite_power_v1(
                hermite[axis].x, hermite[axis].y,
                hermite[axis].z, hermite[axis].w,
                position[axis]);
        }
        KerrKSCertPolynomialV1 fixedPower;
        if (success) {
            success = kerr_ks_cert_fixed_radius_power_v1(
                position, input.parameters.x, input.parameters.y,
                false, fixedPower);
        }
        if (success && operation == 7u) {
            KerrKSCertPolynomialV1 derivativePower;
            success = kerr_ks_cert_power_derivative_v1(
                fixedPower, derivativePower);
            if (success) fixedPower = derivativePower;
        }
        if (success) result = fixedPower.coefficient[coefficient];
    } else if (operation == 8u) {
        KerrKSCertHermiteScalarV1 hermite =
            kerr_ks_interval_property_hermite_v1(input.xHermite);
        rawAvailable = kerr_ks_cert_hermite_dyadic_value_v1(
            hermite, numerator, depth, raw
        );
        success = kerr_ks_cert_hermite_dyadic_interval_evidence_v1(
            hermite, numerator, depth, provenLinear, result
        );
        if (success) {
            success = kerr_ks_cert_hermite_exact_dyadic_zero_v1(
                hermite, numerator, depth, provenExactZero
            );
        }
    } else if (operation == 9u) {
        KerrKSCertFixedSurfaceV1 surface;
        surface.position0 = float3(
            input.xHermite.x, input.yHermite.x, input.zHermite.x
        );
        surface.position1 = float3(
            input.xHermite.y, input.yHermite.y, input.zHermite.y
        );
        surface.derivative0 = float3(
            input.xHermite.z, input.yHermite.z, input.zHermite.z
        );
        surface.derivative1 = float3(
            input.xHermite.w, input.yHermite.w, input.zHermite.w
        );
        surface.spin = input.parameters.x;
        surface.radius = input.parameters.y;
        surface.valid = 1u;
        rawAvailable = kerr_ks_cert_fixed_surface_dyadic_value_v1(
            surface, numerator, depth, raw
        );
        success = kerr_ks_cert_fixed_surface_dyadic_interval_v1(
            surface, numerator, depth, result
        );
        if (success) {
            success = kerr_ks_cert_fixed_surface_exact_dyadic_zero_v1(
                surface, numerator, depth, provenExactZero
            );
        }
    }
    if (success && kerr_ks_cert_interval_finite_v1(result)) {
        value.header.w |= 1u;
        if (rawAvailable && provenExactZero) {
            value.header.w |= 1u << 1;
        }
        if (kerr_ks_cert_interval_exact_zero_v1(result)) {
            value.header.w |= 1u << 2;
        }
        value.header.w |= 1u << 3;
        if (provenLinear) {
            value.header.w |= 1u << 4;
        }
        value.bounds = float4(
            result.lo.x, result.lo.y, result.hi.x, result.hi.y
        );
        value.diagnostics = float4(
            raw.x, raw.y,
            result.lo.x + result.lo.y,
            result.hi.x + result.hi.y
        );
    }
    outputs[gid] = value;
}

static inline uint4 kerr_ks_certified_event_pack_bracket_v1(
    KerrKSCertBracketV1 bracket) {
    return uint4(
        uint(bracket.loNumerator & 0xfffffffful),
        uint(bracket.loNumerator >> 32u),
        uint(bracket.hiNumerator & 0xfffffffful),
        uint(bracket.hiNumerator >> 32u)
    );
}

static inline float4 kerr_ks_certified_event_float_bracket_v1(
    KerrKSCertBracketV1 bracket) {
    if (bracket.valid == 0u ||
        bracket.depth > KerrKSCertMaximumDepthV1) {
        return float4(-1.0, -1.0, 0.0, -1.0);
    }
    float scale = exp2(-float(bracket.depth));
    float lo = float(bracket.loNumerator) * scale;
    float hi = float(bracket.hiNumerator) * scale;
    return float4(lo, hi, float(bracket.hiNumerator -
                                bracket.loNumerator) * scale,
                  float(bracket.depth));
}

static inline KerrKSCertifiedEventOutputV1
kerr_ks_certified_event_output_zero_v1(uint rowID) {
    KerrKSCertifiedEventOutputV1 value;
    value.header = uint4(KerrKSCertifiedEventProbeMarkerV1,
                         KerrKSCertifiedEventProbeVersionV1,
                         rowID, 0u);
    value.resultInfo = uint4(KerrKSCertStatusInvalidV1, 0u, 0u, 0u);
    value.proofCounts = uint4(0u);
    value.depths = uint4(0u);
    value.horizonNumerators = uint4(0u);
    value.escapeNumerators = uint4(0u);
    value.selectedNumerators = uint4(0u);
    value.disk0Numerators = uint4(0u);
    value.disk1Numerators = uint4(0u);
    value.disk2Numerators = uint4(0u);
    value.horizonBracket = float4(-1.0, -1.0, 0.0, -1.0);
    value.escapeBracket = float4(-1.0, -1.0, 0.0, -1.0);
    value.selectedBracket = float4(-1.0, -1.0, 0.0, -1.0);
    value.disk0Bracket = float4(-1.0, -1.0, 0.0, -1.0);
    value.disk1Bracket = float4(-1.0, -1.0, 0.0, -1.0);
    value.disk2Bracket = float4(-1.0, -1.0, 0.0, -1.0);
    value.floatEnclosure = float4(-1.0, -1.0, 0.0, -1.0);
    value.eventX = float4(0.0);
    value.eventP = float4(0.0);
    value.errors = float4(0.0);
    value.killing = float4(0.0);
    value.initial = float4(0.0);
    value.reserved = float4(0.0);
    return value;
}

static inline bool kerr_ks_certified_event_residual_v1(
    KerrKSCartState state,
    uint eventKind,
    float spin,
    float surfaceRadius,
    thread float& residual) {
    if (eventKind == KerrKSCertEventDiskV1) {
        residual = state.X.w;
        return isfinite(residual);
    }
    float radius = 0.0;
    float radiusSquared = 0.0;
    float discriminant = 0.0;
    if (!kerr_ks_cartesian_radius(
            state.X.yzw, spin, radius,
            radiusSquared, discriminant)) return false;
    residual = radius - surfaceRadius;
    return isfinite(residual);
}

static inline bool kerr_ks_certified_event_direct_orientation_v1(
    uint eventKind,
    float left,
    float right) {
    if (eventKind == KerrKSCertEventHorizonV1) {
        return left > 0.0 && right < 0.0;
    }
    if (eventKind == KerrKSCertEventEscapeV1) {
        return left < 0.0 && right > 0.0;
    }
    return eventKind == KerrKSCertEventDiskV1 &&
           ((left < 0.0 && right > 0.0) ||
            (left > 0.0 && right < 0.0));
}

static inline KerrKSCertBracketV1
ks_primary_probe_general_bracket_v1(
    KSPrimaryEventCertificateV1 certificate) {
    KerrKSCertBracketV1 bracket =
        kerr_ks_cert_empty_bracket_v1();
    if (certificate.valid != 0u &&
        certificate.loNumerator < certificate.hiNumerator &&
        certificate.depth <= 23u) {
        bracket.loNumerator = certificate.loNumerator;
        bracket.hiNumerator = certificate.hiNumerator;
        bracket.depth = certificate.depth;
        bracket.valid = 1u;
    }
    return bracket;
}

// Preserve the established 368-byte research-probe ABI while executing the
// exact lightweight certificate used by the default-off renderer candidate.
// The general depth-42/48 certificate remains available to non-production
// probe rows only; it is not pulled into the normal render translation unit.
static inline bool ks_primary_probe_certify_radial_events_v1(
    float3 position0,
    float3 position1,
    float3 derivative0,
    float3 derivative1,
    float spin,
    float horizonRadius,
    float escapeRadius,
    thread KerrKSCertThinResultV1& out,
    thread KSPrimaryEventCertificateV1& productionCertificate,
    thread uint& certificatePath) {
    kerr_ks_cert_thin_result_init_v1(out);
    constexpr uint productionTargetDepth = 20u;
    if (!ks_primary_certify_events_v1(
            position0, position1, derivative0, derivative1,
            spin, horizonRadius, escapeRadius,
            productionTargetDepth, productionCertificate,
            certificatePath)) {
        return false;
    }

    out.status = productionCertificate.status;
    out.eventKind = productionCertificate.eventKind;
    out.visited = 1u;
    out.maximumDepth =
        certificatePath == KSPrimaryEventCertificatePathMonotoneV1
        ? productionTargetDepth : 0u;
    out.uncertainNodes =
        productionCertificate.status == KSPrimaryEventCertAmbiguousV1
        ? 1u : 0u;
    out.reasonMask =
        certificatePath == KSPrimaryEventCertificatePathFastRootFreeV1
        ? (1u << 28)
        : certificatePath == KSPrimaryEventCertificatePathMonotoneV1
            ? (1u << 29) : 0u;
    if (productionCertificate.status == KSPrimaryEventCertAmbiguousV1) {
        // Existing probe contract: bit 7 denotes an unresolved monotonicity
        // or interval-sign proof. It does not turn ambiguity into a miss.
        out.reasonMask |= 1u << 7;
    }
    if (productionCertificate.status == KSPrimaryEventCertEventV1 &&
        productionCertificate.valid != 0u) {
        KerrKSCertBracketV1 bracket =
            ks_primary_probe_general_bracket_v1(
                productionCertificate
            );
        if (bracket.valid == 0u) return false;
        out.selected = bracket;
        if (productionCertificate.eventKind ==
            KSPrimaryEventKindHorizonV1) {
            out.horizon = bracket;
            out.candidateMask = 1u;
        } else if (productionCertificate.eventKind ==
                   KSPrimaryEventKindEscapeV1) {
            out.escape = bracket;
            out.candidateMask = 2u;
        } else {
            return false;
        }
    }

    uint horizonStatus = 0u;
    uint escapeStatus = 0u;
    uint horizonReason = 0u;
    uint escapeReason = 0u;
    KSPrimaryHermiteComponentV1 x;
    KSPrimaryHermiteComponentV1 y;
    KSPrimaryHermiteComponentV1 z;
    if (ks_primary_hermite_component_v1(
            position0.x, position1.x,
            derivative0.x, derivative1.x, x) &&
        ks_primary_hermite_component_v1(
            position0.y, position1.y,
            derivative0.y, derivative1.y, y) &&
        ks_primary_hermite_component_v1(
            position0.z, position1.z,
            derivative0.z, derivative1.z, z)) {
        KSPrimarySurfaceCertificateV1 horizon;
        KSPrimarySurfaceCertificateV1 escape;
        if (ks_primary_certify_one_surface_v1(
                x, y, z, spin, horizonRadius,
                KSPrimaryEventKindHorizonV1,
                productionTargetDepth, horizon)) {
            horizonStatus = horizon.status;
            horizonReason = horizon.depth;
        }
        if (ks_primary_certify_one_surface_v1(
                x, y, z, spin, escapeRadius,
                KSPrimaryEventKindEscapeV1,
                productionTargetDepth, escape)) {
            escapeStatus = escape.status;
            escapeReason = escape.depth;
        }
    }
    out.terminalDebug = float4(
        float(certificatePath),
        float(productionCertificate.status),
        float(100u * horizonStatus + horizonReason),
        float(100u * escapeStatus + escapeReason)
    );
    return true;
}

kernel void kerrKSCertifiedThinEventProbeV1(
    device const KerrKSCertifiedEventInputV1* inputs [[buffer(0)]],
    device KerrKSCertifiedEventOutputV1* outputs [[buffer(1)]],
    constant uint& rowCount [[buffer(2)]],
    uint gid [[thread_position_in_grid]]) {
    if (gid >= rowCount) return;
    KerrKSCertifiedEventInputV1 input = inputs[gid];
    KerrKSCertifiedEventOutputV1 value =
        kerr_ks_certified_event_output_zero_v1(gid);
    uint flags = input.header.w;
    bool explicitHermite =
        (flags & KerrKSCertifiedEventInputFlagExplicitHermiteV1) != 0u;
    bool directCommit =
        (flags & KerrKSCertifiedEventInputFlagDirectCommitV1) != 0u;
    bool productionRadial =
        (flags &
         KerrKSCertifiedEventInputFlagProductionRadialV1) != 0u;
    uint gateProbeMask =
        flags & KerrKSCertifiedEventInputGateProbeMaskV1;
    bool gateProbe =
        gateProbeMask ==
            KerrKSCertifiedEventInputFlagFractionErrorProbeV1 ||
        gateProbeMask ==
            KerrKSCertifiedEventInputFlagFractionHProbeV1 ||
        gateProbeMask ==
            KerrKSCertifiedEventInputFlagKillingProbeV1;
    uint enabledMask =
        ((flags & KerrKSCertifiedEventInputFlagHorizonV1) != 0u ? 1u : 0u) |
        ((flags & KerrKSCertifiedEventInputFlagEscapeV1) != 0u ? 2u : 0u) |
        ((flags & KerrKSCertifiedEventInputFlagDiskV1) != 0u ? 4u : 0u);
    float spin = input.spacetime.x;
    float mass = input.spacetime.y;
    float parentStep = input.adaptive.x;
    float absoluteToleranceX = input.adaptive.y;
    float absoluteToleranceP = input.adaptive.z;
    float relativeTolerance = input.adaptive.w;
    float normalizedHamiltonianCap = input.tolerances.x;
    float killingTolerance = input.tolerances.y;
    float eventResidualTolerance = input.tolerances.z;
    uint targetDepth = input.budgets.x;
    uint maximumDepth = input.budgets.y;
    uint nodeBudget = input.budgets.z;
    uint directIterations = input.budgets.w;

    bool productionRadialConfigurationValid =
        !productionRadial ||
        (enabledMask == 3u &&
         (!directCommit ||
          (!explicitHermite &&
           absoluteToleranceX == absoluteToleranceP &&
           directIterations == 32u)));
    bool probeModeValid =
        (gateProbe && enabledMask == 0u && !productionRadial &&
         !explicitHermite && !directCommit) ||
        (gateProbeMask == 0u && enabledMask != 0u &&
         productionRadialConfigurationValid);
    bool inputValid =
        input.header.x == KerrKSCertifiedEventProbeVersionV1 &&
        input.header.y == KerrKSCertifiedEventProbeInputBytesV1 &&
        input.header.z == gid &&
        (flags & KerrKSCertifiedEventInputFlagValidV1) != 0u &&
        (flags & ~KerrKSCertifiedEventInputKnownFlagsV1) == 0u &&
        probeModeValid &&
        !(explicitHermite && directCommit) &&
        all(isfinite(input.X0)) && all(isfinite(input.P0)) &&
        all(isfinite(input.X1)) && all(isfinite(input.dX0)) &&
        all(isfinite(input.dX1)) && all(isfinite(input.spacetime)) &&
        all(isfinite(input.disk)) && all(isfinite(input.adaptive)) &&
        all(isfinite(input.tolerances)) &&
        all(isfinite(input.reserved)) &&
        all(input.reserved == float4(0.0)) &&
        mass > 0.0 && abs(spin) <= mass &&
        parentStep > 0.0 && absoluteToleranceX > 0.0 &&
        absoluteToleranceP > 0.0 && relativeTolerance > 0.0 &&
        normalizedHamiltonianCap > 0.0 && killingTolerance > 0.0 &&
        eventResidualTolerance > 0.0 &&
        targetDepth > 0u && targetDepth <= maximumDepth &&
        maximumDepth <= KerrKSCertMaximumDepthV1 &&
        nodeBudget > 0u && nodeBudget <= 65536u &&
        directIterations > 0u && directIterations <= 48u;
    if (!inputValid) {
        outputs[gid] = value;
        return;
    }
    value.header.w |= 1u << 0;

    KerrKSCartState parentStart =
        kerr_ks_cart_state(input.X0, input.P0);
    if (gateProbe) {
        float probeInitialH = 0.0;
        float probeInitialPT = 0.0;
        float probeInitialPPhi = 0.0;
        bool invariantValid = kerr_ks_cartesian_invariants_v2(
            parentStart, spin, mass, probeInitialH,
            probeInitialPT, probeInitialPPhi
        );
        KerrKSCartState probeState;
        float probeError = 0.0;
        float probeH = 0.0;
        float probePTDrift = 0.0;
        float probePPhiDrift = 0.0;
        bool targetAccepted = false;
        bool shadowAccepted = false;
        uint intendedReason = 0u;
        if (invariantValid &&
            gateProbeMask ==
                KerrKSCertifiedEventInputFlagFractionErrorProbeV1) {
            intendedReason = 1u << 16;
            targetAccepted =
                kerr_ks_cartesian_direct_fractional_dp5_v2(
                    parentStart, parentStep, 1.0, spin, mass,
                    absoluteToleranceX, absoluteToleranceP,
                    relativeTolerance, normalizedHamiltonianCap,
                    killingTolerance, probeInitialPT, probeInitialPPhi,
                    probeState, probeError, probeH,
                    probePTDrift, probePPhiDrift
                );
            shadowAccepted =
                kerr_ks_cartesian_direct_fractional_dp5_v2(
                    parentStart, parentStep, 1.0, spin, mass,
                    max(absoluteToleranceX, 2.0e-6),
                    max(absoluteToleranceP, 2.0e-6),
                    max(relativeTolerance, 2.0e-5),
                    normalizedHamiltonianCap, killingTolerance,
                    probeInitialPT, probeInitialPPhi,
                    probeState, probeError, probeH,
                    probePTDrift, probePPhiDrift
                );
        } else if (invariantValid &&
                   gateProbeMask ==
                       KerrKSCertifiedEventInputFlagFractionHProbeV1) {
            intendedReason = 1u << 17;
            targetAccepted =
                kerr_ks_cartesian_direct_fractional_dp5_v2(
                    parentStart, parentStep, 0.0, spin, mass,
                    absoluteToleranceX, absoluteToleranceP,
                    relativeTolerance, normalizedHamiltonianCap,
                    killingTolerance, probeInitialPT, probeInitialPPhi,
                    probeState, probeError, probeH,
                    probePTDrift, probePPhiDrift
                );
            shadowAccepted =
                kerr_ks_cartesian_direct_fractional_dp5_v2(
                    parentStart, parentStep, 0.0, spin, mass,
                    absoluteToleranceX, absoluteToleranceP,
                    relativeTolerance,
                    max(normalizedHamiltonianCap, 1.0),
                    killingTolerance, probeInitialPT, probeInitialPPhi,
                    probeState, probeError, probeH,
                    probePTDrift, probePPhiDrift
                );
        } else if (invariantValid &&
                   gateProbeMask ==
                       KerrKSCertifiedEventInputFlagKillingProbeV1) {
            intendedReason = 1u << 18;
            targetAccepted =
                kerr_ks_cartesian_direct_fractional_dp5_v2(
                    parentStart, parentStep, 0.0, spin, mass,
                    absoluteToleranceX, absoluteToleranceP,
                    relativeTolerance, normalizedHamiltonianCap,
                    killingTolerance,
                    probeInitialPT + input.X1.x, probeInitialPPhi,
                    probeState, probeError, probeH,
                    probePTDrift, probePPhiDrift
                );
            shadowAccepted =
                kerr_ks_cartesian_direct_fractional_dp5_v2(
                    parentStart, parentStep, 0.0, spin, mass,
                    absoluteToleranceX, absoluteToleranceP,
                    relativeTolerance, normalizedHamiltonianCap,
                    killingTolerance, probeInitialPT, probeInitialPPhi,
                    probeState, probeError, probeH,
                    probePTDrift, probePPhiDrift
                );
        }
        bool intendedRejected =
            invariantValid && !targetAccepted && shadowAccepted;
        value.resultInfo.x = intendedRejected
            ? KerrKSCertStatusInvalidV1
            : (targetAccepted && shadowAccepted
                ? KerrKSCertStatusNoneV1
                : KerrKSCertStatusAmbiguousV1);
        value.resultInfo.w = intendedRejected
            ? intendedReason
            : (shadowAccepted ? (1u << 24) : (1u << 25));
        value.initial = float4(
            probeInitialH, probeInitialPT, probeInitialPPhi, parentStep
        );
        if (all(isfinite(value.initial))) value.header.w |= 1u << 6;
        value.header.w |= 1u << 7;
        outputs[gid] = value;
        return;
    }
    KerrKSCartState parentEnd = parentStart;
    float3 position0 = input.X0.yzw;
    float3 position1 = input.X1.yzw;
    float3 derivative0 = input.dX0.yzw;
    float3 derivative1 = input.dX1.yzw;
    float parentError = 0.0;
    float initialH = 0.0;
    float initialPT = 0.0;
    float initialPPhi = 0.0;
    float parentH = 0.0;
    float parentPT = 0.0;
    float parentPPhi = 0.0;
    float parentPTDrift = 0.0;
    float parentPPhiDrift = 0.0;
    bool directEndpointEvidence = false;
    bool freshDirectCommitEvidence = false;

    if (explicitHermite) {
        if (!all(input.P0 == float4(0.0))) {
            outputs[gid] = value;
            return;
        }
        value.header.w |= 1u << 1;
    } else {
        KerrKSCartDP5Trial trial;
        if (!kerr_ks_cartesian_dp5_trial(
                parentStart, parentStep, spin, mass,
                absoluteToleranceX, absoluteToleranceP,
                relativeTolerance, trial)) {
            outputs[gid] = value;
            return;
        }
#if !defined(BH_KS_CERT_EVENT_MUTATE_PARENT_ERROR_BYPASS) || \
    !(BH_KS_CERT_EVENT_MUTATE_PARENT_ERROR_BYPASS)
        if (trial.errorNorm > 1.0) {
            value.resultInfo.w |= 1u << 20;
            outputs[gid] = value;
            return;
        }
#endif
        parentError = trial.errorNorm;
        parentEnd = trial.state5;
        if (!kerr_ks_cartesian_invariants_v2(
                parentStart, spin, mass,
                initialH, initialPT, initialPPhi) ||
            !kerr_ks_cartesian_invariants_v2(
                parentEnd, spin, mass,
                parentH, parentPT, parentPPhi)) {
            outputs[gid] = value;
            return;
        }
#if !defined(BH_KS_CERT_EVENT_MUTATE_PARENT_H_BYPASS) || \
    !(BH_KS_CERT_EVENT_MUTATE_PARENT_H_BYPASS)
        if (initialH > normalizedHamiltonianCap ||
            parentH > normalizedHamiltonianCap) {
            value.resultInfo.w |= 1u << 21;
            outputs[gid] = value;
            return;
        }
#endif
        float momentumScale = max(max(abs(initialPT), abs(initialPPhi)),
                                  length(parentStart.P));
        float driftCap =
            killingTolerance * max(momentumScale, FLT_MIN);
        parentPTDrift = abs(parentPT - initialPT);
        parentPPhiDrift = abs(parentPPhi - initialPPhi);
        if (parentPTDrift > driftCap || parentPPhiDrift > driftCap) {
            outputs[gid] = value;
            return;
        }
        if (directCommit) {
            KerrKSCartState endpoint0State;
            KerrKSCartState endpoint1State;
            float endpoint0Error = 0.0;
            float endpoint1Error = 0.0;
            float endpoint0H = 0.0;
            float endpoint1H = 0.0;
            float endpoint0PTDrift = 0.0;
            float endpoint1PTDrift = 0.0;
            float endpoint0PPhiDrift = 0.0;
            float endpoint1PPhiDrift = 0.0;
            if (!kerr_ks_cartesian_direct_fractional_dp5_v2(
                    parentStart, parentStep, 0.0, spin, mass,
                    absoluteToleranceX, absoluteToleranceP,
                    relativeTolerance, normalizedHamiltonianCap,
                    killingTolerance, initialPT, initialPPhi,
                    endpoint0State, endpoint0Error, endpoint0H,
                    endpoint0PTDrift, endpoint0PPhiDrift) ||
                !kerr_ks_cartesian_direct_fractional_dp5_v2(
                    parentStart, parentStep, 1.0, spin, mass,
                    absoluteToleranceX, absoluteToleranceP,
                    relativeTolerance, normalizedHamiltonianCap,
                    killingTolerance, initialPT, initialPPhi,
                    endpoint1State, endpoint1Error, endpoint1H,
                    endpoint1PTDrift, endpoint1PPhiDrift)) {
                outputs[gid] = value;
                return;
            }
            bool endpoint0Bitwise =
                all(as_type<uint4>(endpoint0State.X) ==
                    as_type<uint4>(parentStart.X)) &&
                all(as_type<uint4>(endpoint0State.P) ==
                    as_type<uint4>(parentStart.P)) &&
                as_type<uint>(endpoint0Error) == as_type<uint>(0.0);
            bool endpoint1Bitwise =
                all(as_type<uint4>(endpoint1State.X) ==
                    as_type<uint4>(trial.state5.X)) &&
                all(as_type<uint4>(endpoint1State.P) ==
                    as_type<uint4>(trial.state5.P)) &&
                as_type<uint>(endpoint1Error) ==
                    as_type<uint>(trial.errorNorm);
            bool endpointInvariantCaps =
                endpoint0H <= normalizedHamiltonianCap &&
                endpoint1H <= normalizedHamiltonianCap &&
                endpoint0PTDrift <= driftCap &&
                endpoint1PTDrift <= driftCap &&
                endpoint0PPhiDrift <= driftCap &&
                endpoint1PPhiDrift <= driftCap;
            if (!endpoint0Bitwise || !endpoint1Bitwise ||
                !endpointInvariantCaps) {
                outputs[gid] = value;
                return;
            }
            directEndpointEvidence = true;
        }
        KerrKSCartRHS rhs0;
        KerrKSCartRHS rhs1;
        if (!kerr_ks_cartesian_dp5_stage_rhs(
                parentStart, spin, mass, rhs0) ||
            !kerr_ks_cartesian_dp5_stage_rhs(
                parentEnd, spin, mass, rhs1)) {
            outputs[gid] = value;
            return;
        }
        position0 = parentStart.X.yzw;
        position1 = parentEnd.X.yzw;
        derivative0 = parentStep * rhs0.dX.yzw;
        derivative1 = parentStep * rhs1.dX.yzw;
        value.header.w |= 1u << 1;
    }

    KerrKSCertThinResultV1 certificate;
    KSPrimaryEventCertificateV1 productionCertificate;
    bool certificateCallValid = false;
    if (productionRadial) {
        uint productionCertificatePath =
            KSPrimaryEventCertificatePathNoneV1;
        certificateCallValid =
            ks_primary_probe_certify_radial_events_v1(
                position0, position1, derivative0, derivative1,
                spin, input.spacetime.z, input.spacetime.w,
                certificate, productionCertificate,
                productionCertificatePath
            );
    } else {
        certificateCallValid =
            kerr_ks_cartesian_certify_thin_events_v1(
                position0, position1, derivative0, derivative1,
                spin, input.spacetime.z, input.spacetime.w,
                input.disk.x, input.disk.y, enabledMask,
                targetDepth, maximumDepth, nodeBudget,
                directIterations, certificate
            );
    }
    if (!certificateCallValid) {
        outputs[gid] = value;
        return;
    }
    value.header.w |= 1u << 2;
    value.resultInfo = uint4(
        certificate.status, certificate.eventKind,
        certificate.candidateMask, certificate.reasonMask
    );
    value.proofCounts = uint4(
        certificate.visited, certificate.maximumDepth,
        certificate.uncertainNodes, certificate.diskRootCount
    );
    value.depths = uint4(
        certificate.horizon.depth, certificate.escape.depth,
        certificate.selected.depth, 0u
    );
    value.horizonNumerators =
        kerr_ks_certified_event_pack_bracket_v1(certificate.horizon);
    value.escapeNumerators =
        kerr_ks_certified_event_pack_bracket_v1(certificate.escape);
    value.selectedNumerators =
        kerr_ks_certified_event_pack_bracket_v1(certificate.selected);
    value.disk0Numerators =
        kerr_ks_certified_event_pack_bracket_v1(certificate.disk[0]);
    value.disk1Numerators =
        kerr_ks_certified_event_pack_bracket_v1(certificate.disk[1]);
    value.disk2Numerators =
        kerr_ks_certified_event_pack_bracket_v1(certificate.disk[2]);
    value.horizonBracket =
        kerr_ks_certified_event_float_bracket_v1(certificate.horizon);
    value.escapeBracket =
        kerr_ks_certified_event_float_bracket_v1(certificate.escape);
    value.selectedBracket =
        kerr_ks_certified_event_float_bracket_v1(certificate.selected);
    value.disk0Bracket =
        kerr_ks_certified_event_float_bracket_v1(certificate.disk[0]);
    value.disk1Bracket =
        kerr_ks_certified_event_float_bracket_v1(certificate.disk[1]);
    value.disk2Bracket =
        kerr_ks_certified_event_float_bracket_v1(certificate.disk[2]);
    value.errors.x = parentError;
    value.errors.z = max(initialH, parentH);
    value.killing.x = parentPTDrift;
    value.killing.y = parentPPhiDrift;
    value.killing.z = certificate.selected.valid != 0u
        ? exp2(-float(certificate.selected.depth)) : 0.0;
    value.initial = float4(initialH, initialPT, initialPPhi, parentStep);
    value.reserved = certificate.terminalDebug;
    if (certificate.status == KerrKSCertStatusNoneV1 ||
        certificate.status == KerrKSCertStatusEventV1) {
        value.header.w |= 1u << 3;
    }
    if (certificate.status == KerrKSCertStatusEventV1) {
        value.header.w |= 1u << 4;
    }

    if (certificate.status == KerrKSCertStatusEventV1 && directCommit) {
        if (productionRadial) {
            float initialKillingTensor = 0.0;
            float killingTensorScale = 0.0;
            float momentumScale = max(
                max(length(parentStart.P), abs(initialPPhi)), FLT_MIN
            );
            KerrKSCartEventCandidate candidate;
            bool productionCommitValid =
                kerr_ks_cartesian_killing_tensor_k_v1(
                    parentStart, spin, mass,
                    initialKillingTensor, killingTensorScale
                ) &&
                ks_primary_candidate_direct_certified_event_v1(
                    parentStart, parentStep, spin, mass,
                    productionCertificate,
                    input.spacetime.z, input.spacetime.w,
                    eventResidualTolerance, absoluteToleranceX,
                    relativeTolerance, normalizedHamiltonianCap,
                    initialPT, initialPPhi, momentumScale,
                    normalizedHamiltonianCap,
                    initialKillingTensor, killingTensorScale,
                    normalizedHamiltonianCap, candidate
                );
            if (!productionCommitValid || candidate.found == 0u) {
                value.resultInfo.x = KerrKSCertStatusAmbiguousV1;
                value.resultInfo.w |= 1u << 26;
                outputs[gid] = value;
                return;
            }
            float fractionLo = 0.0;
            float fractionHi = 0.0;
            uint collapsed = 0u;
            if (!kerr_ks_cert_dyadic_float_enclosure_v1(
                    certificate.selected, fractionLo, fractionHi,
                    collapsed)) {
                value.resultInfo.x = KerrKSCertStatusAmbiguousV1;
                value.resultInfo.w |= 1u << 7;
                outputs[gid] = value;
                return;
            }
            value.depths.w = collapsed;
            value.floatEnclosure = float4(
                fractionLo, fractionHi,
                candidate.bracketRight - candidate.bracketLeft,
                candidate.fraction
            );
            value.eventX = candidate.state.X;
            value.eventP = candidate.state.P;
            value.errors = float4(
                parentError, candidate.maxTrialError,
                max(max(initialH, parentH),
                    candidate.maxNormalizedHamiltonian),
                candidate.residual
            );
            value.killing = float4(
                max(parentPTDrift / momentumScale,
                    candidate.maxNormalizedPTDrift),
                max(parentPPhiDrift / momentumScale,
                    candidate.maxNormalizedPPhiDrift),
                exp2(-float(certificate.selected.depth)),
                float(candidate.evaluations)
            );
            // Probe-only production-helper evidence. The production
            // CollisionInfo64 ABI remains unchanged.
            value.reserved.x =
                candidate.maxNormalizedKillingTensorDrift;
            directEndpointEvidence = true;
            freshDirectCommitEvidence = true;
            value.header.w |= 1u << 5;
        } else {
        float fractionLo = 0.0;
        float fractionHi = 0.0;
        uint collapsed = 0u;
        if (!kerr_ks_cert_dyadic_float_enclosure_v1(
                certificate.selected, fractionLo, fractionHi,
                collapsed)) {
            value.resultInfo.x = KerrKSCertStatusAmbiguousV1;
            value.resultInfo.w |= 1u << 7;
            outputs[gid] = value;
            return;
        }
        value.depths.w = collapsed;
        float lower = fractionLo;
        float upper = fractionHi;
        KerrKSCartState lowerState;
        KerrKSCartState upperState;
        float lowerError = 0.0;
        float upperError = 0.0;
        float lowerH = 0.0;
        float upperH = 0.0;
        float lowerPTDrift = 0.0;
        float upperPTDrift = 0.0;
        float lowerPPhiDrift = 0.0;
        float upperPPhiDrift = 0.0;
        if (!kerr_ks_cartesian_direct_fractional_dp5_v2(
                parentStart, parentStep, lower, spin, mass,
                absoluteToleranceX, absoluteToleranceP, relativeTolerance,
                normalizedHamiltonianCap, killingTolerance,
                initialPT, initialPPhi, lowerState, lowerError, lowerH,
                lowerPTDrift, lowerPPhiDrift) ||
            !kerr_ks_cartesian_direct_fractional_dp5_v2(
                parentStart, parentStep, upper, spin, mass,
                absoluteToleranceX, absoluteToleranceP, relativeTolerance,
                normalizedHamiltonianCap, killingTolerance,
                initialPT, initialPPhi, upperState, upperError, upperH,
                upperPTDrift, upperPPhiDrift)) {
            value.resultInfo.x = KerrKSCertStatusAmbiguousV1;
            value.resultInfo.w |= 1u << 8;
            outputs[gid] = value;
            return;
        }
        uint eventKind = certificate.eventKind;
        float surfaceRadius = eventKind == KerrKSCertEventHorizonV1
            ? input.spacetime.z : input.spacetime.w;
        float lowerResidual = 0.0;
        float upperResidual = 0.0;
        if (!kerr_ks_certified_event_residual_v1(
                lowerState, eventKind, spin,
                surfaceRadius, lowerResidual) ||
            !kerr_ks_certified_event_residual_v1(
                upperState, eventKind, spin,
                surfaceRadius, upperResidual) ||
            !kerr_ks_certified_event_direct_orientation_v1(
                eventKind, lowerResidual, upperResidual)) {
            value.resultInfo.x = KerrKSCertStatusAmbiguousV1;
            value.resultInfo.w |= 1u << 9;
            outputs[gid] = value;
            return;
        }
        uint evaluations = 2u;
        float maxFractionalError = max(lowerError, upperError);
        float maxFractionalH = max(lowerH, upperH);
        float maxPTDrift = max(lowerPTDrift, upperPTDrift);
        float maxPPhiDrift = max(lowerPPhiDrift, upperPPhiDrift);
        for (uint iteration = 0u; iteration < directIterations; ++iteration) {
            float middle = 0.5 * (lower + upper);
            if (!(middle > lower && middle < upper)) break;
            KerrKSCartState middleState;
            float middleError = 0.0;
            float middleH = 0.0;
            float middlePTDrift = 0.0;
            float middlePPhiDrift = 0.0;
            if (!kerr_ks_cartesian_direct_fractional_dp5_v2(
                    parentStart, parentStep, middle, spin, mass,
                    absoluteToleranceX, absoluteToleranceP,
                    relativeTolerance, normalizedHamiltonianCap,
                    killingTolerance, initialPT, initialPPhi,
                    middleState, middleError, middleH,
                    middlePTDrift, middlePPhiDrift)) {
                value.resultInfo.x = KerrKSCertStatusAmbiguousV1;
                value.resultInfo.w |= 1u << 10;
                outputs[gid] = value;
                return;
            }
            evaluations += 1u;
            maxFractionalError = max(maxFractionalError, middleError);
            maxFractionalH = max(maxFractionalH, middleH);
            maxPTDrift = max(maxPTDrift, middlePTDrift);
            maxPPhiDrift = max(maxPPhiDrift, middlePPhiDrift);
            float middleResidual = 0.0;
            if (!kerr_ks_certified_event_residual_v1(
                    middleState, eventKind, spin,
                    surfaceRadius, middleResidual)) {
                value.resultInfo.x = KerrKSCertStatusAmbiguousV1;
                value.resultInfo.w |= 1u << 11;
                outputs[gid] = value;
                return;
            }
            bool leftOwns = eventKind == KerrKSCertEventHorizonV1
                ? (lowerResidual > 0.0 && middleResidual < 0.0)
                : eventKind == KerrKSCertEventEscapeV1
                    ? (lowerResidual < 0.0 && middleResidual > 0.0)
                    : ((lowerResidual < 0.0 && middleResidual > 0.0) ||
                       (lowerResidual > 0.0 && middleResidual < 0.0));
            if (leftOwns) {
                upper = middle;
                upperState = middleState;
                upperResidual = middleResidual;
                upperError = middleError;
                upperH = middleH;
                upperPTDrift = middlePTDrift;
                upperPPhiDrift = middlePPhiDrift;
            } else {
                lower = middle;
                lowerState = middleState;
                lowerResidual = middleResidual;
                lowerError = middleError;
                lowerH = middleH;
                lowerPTDrift = middlePTDrift;
                lowerPPhiDrift = middlePPhiDrift;
            }
        }
        bool selectedLower =
            abs(lowerResidual) <= abs(upperResidual);
        KerrKSCartState selectedState =
            selectedLower ? lowerState : upperState;
        float selectedFraction = selectedLower ? lower : upper;
        float selectedResidual =
            selectedLower ? lowerResidual : upperResidual;
        float selectedDirectError =
            selectedLower ? lowerError : upperError;
#if defined(BH_KS_CERT_EVENT_MUTATE_INTERPOLATED_COMMIT) && \
    (BH_KS_CERT_EVENT_MUTATE_INTERPOLATED_COMMIT)
        selectedState.X = mix(parentStart.X, parentEnd.X, selectedFraction);
        selectedState.P = mix(parentStart.P, parentEnd.P, selectedFraction);
        if (!kerr_ks_certified_event_residual_v1(
                selectedState, eventKind, spin,
                surfaceRadius, selectedResidual)) {
            value.resultInfo.x = KerrKSCertStatusAmbiguousV1;
            outputs[gid] = value;
            return;
        }
#endif
        KerrKSCartState recomputedDirectState;
        float recomputedDirectError = 0.0;
        float recomputedDirectH = 0.0;
        float recomputedDirectPTDrift = 0.0;
        float recomputedDirectPPhiDrift = 0.0;
        if (!kerr_ks_cartesian_direct_fractional_dp5_v2(
                parentStart, parentStep, selectedFraction, spin, mass,
                absoluteToleranceX, absoluteToleranceP,
                relativeTolerance, normalizedHamiltonianCap,
                killingTolerance, initialPT, initialPPhi,
                recomputedDirectState, recomputedDirectError,
                recomputedDirectH, recomputedDirectPTDrift,
                recomputedDirectPPhiDrift)) {
            value.resultInfo.x = KerrKSCertStatusAmbiguousV1;
            value.resultInfo.w |= 1u << 14;
            outputs[gid] = value;
            return;
        }
        evaluations += 1u;
        maxFractionalError = max(
            maxFractionalError, recomputedDirectError
        );
        maxFractionalH = max(maxFractionalH, recomputedDirectH);
        maxPTDrift = max(maxPTDrift, recomputedDirectPTDrift);
        maxPPhiDrift = max(
            maxPPhiDrift, recomputedDirectPPhiDrift
        );
        freshDirectCommitEvidence =
            all(as_type<uint4>(selectedState.X) ==
                as_type<uint4>(recomputedDirectState.X)) &&
            all(as_type<uint4>(selectedState.P) ==
                as_type<uint4>(recomputedDirectState.P)) &&
            as_type<uint>(selectedDirectError) ==
                as_type<uint>(recomputedDirectError);
#if !defined(BH_KS_CERT_EVENT_MUTATE_RESIDUAL_BYPASS) || \
    !(BH_KS_CERT_EVENT_MUTATE_RESIDUAL_BYPASS)
        if (abs(selectedResidual) > eventResidualTolerance) {
            value.resultInfo.x = KerrKSCertStatusAmbiguousV1;
            value.resultInfo.w |= 1u << 12;
            outputs[gid] = value;
            return;
        }
#endif
        if (eventKind == KerrKSCertEventDiskV1) {
            float eventRadius = 0.0;
            float radiusSquared = 0.0;
            float discriminant = 0.0;
            if (!kerr_ks_cartesian_radius(
                    selectedState.X.yzw, spin, eventRadius,
                    radiusSquared, discriminant) ||
                !(eventRadius > input.disk.x &&
                  eventRadius < input.disk.y)) {
                value.resultInfo.x = KerrKSCertStatusAmbiguousV1;
                value.resultInfo.w |= 1u << 13;
                outputs[gid] = value;
                return;
            }
        }
        float floatUlpSpan = upper - lower;
        value.floatEnclosure =
            float4(fractionLo, fractionHi, floatUlpSpan, selectedFraction);
        value.eventX = selectedState.X;
        value.eventP = selectedState.P;
        value.errors = float4(
            parentError, maxFractionalError,
            max(max(initialH, parentH), maxFractionalH),
            selectedResidual
        );
        value.killing = float4(
            max(parentPTDrift, maxPTDrift),
            max(parentPPhiDrift, maxPPhiDrift),
            exp2(-float(certificate.selected.depth)),
            float(evaluations)
        );
        value.header.w |= 1u << 5;
        }
    } else if (!directCommit) {
        value.header.w |= 1u << 5;
    }

    bool outputFinite =
        all(isfinite(value.horizonBracket)) &&
        all(isfinite(value.escapeBracket)) &&
        all(isfinite(value.selectedBracket)) &&
        all(isfinite(value.disk0Bracket)) &&
        all(isfinite(value.disk1Bracket)) &&
        all(isfinite(value.disk2Bracket)) &&
        all(isfinite(value.floatEnclosure)) &&
        all(isfinite(value.eventX)) && all(isfinite(value.eventP)) &&
        all(isfinite(value.errors)) && all(isfinite(value.killing)) &&
        all(isfinite(value.initial)) && all(isfinite(value.reserved));
    if (outputFinite) value.header.w |= 1u << 6;
    // This bit is evidence that the validation-only ABI remained isolated.
    value.header.w |= 1u << 7;
    if (directEndpointEvidence) value.header.w |= 1u << 8;
    if (freshDirectCommitEvidence) value.header.w |= 1u << 9;
    outputs[gid] = value;
}
#endif

#if defined(BH_ENABLE_KS_CARTESIAN_PRIMITIVE_PROBE) && \
    (BH_ENABLE_KS_CARTESIAN_PRIMITIVE_PROBE)
// KS-GEO-1 validation-only readback ABI.  This kernel has no renderer dispatch
// path and does not select the production geodesic integrator.  Both structs
// are fixed-stride float4/uint4 records so an independent host harness can
// inspect actual Apple-GPU arithmetic without importing PackedParams,
// ObserverStateV1, or CollisionInfo.
constant uint KerrKSCartProbeMarkerV1 = 0x4b534b53u; // "KSKS"
constant uint KerrKSCartProbeVersionV1 = 1u;
constant uint KerrKSCartProbeFiniteMaskV1 = 0x7fu;

struct KerrKSCartesianProbeInputV1 {
    float4 X;          // T,x,y,z
    float4 P;          // covariant p_T,p_x,p_y,p_z (sign is not changed)
    float4 parameters; // a (Kerr length), M, reserved=0, reserved=0
    float4 reserved;   // exact zero in V1
}; // 64 bytes

struct KerrKSCartesianProbeOutputV1 {
    uint4 header; // marker, version, gid, finite/domain bit mask
    float4 cov0;
    float4 cov1;
    float4 cov2;
    float4 cov3;
    float4 inv0;
    float4 inv1;
    float4 inv2;
    float4 inv3;
    float4 product0; // g_{mu alpha} g^{alpha nu}, row-major
    float4 product1;
    float4 product2;
    float4 product3;
    float4 rhsX;     // d(T,x,y,z)/dlambda
    float4 rhsP;     // d(p_T,p_x,p_y,p_z)/dlambda
    float4 diagnostics; // 2H, r, f, l^mu p_mu
}; // 256 bytes

static inline float4 kerr_ks_probe_metric_product_row(
    float4 covRow,
    KerrKSCartMetric metric) {
    return float4(dot(covRow, float4(metric.inv0.x, metric.inv1.x,
                                     metric.inv2.x, metric.inv3.x)),
                  dot(covRow, float4(metric.inv0.y, metric.inv1.y,
                                     metric.inv2.y, metric.inv3.y)),
                  dot(covRow, float4(metric.inv0.z, metric.inv1.z,
                                     metric.inv2.z, metric.inv3.z)),
                  dot(covRow, float4(metric.inv0.w, metric.inv1.w,
                                     metric.inv2.w, metric.inv3.w)));
}

kernel void kerrKSCartesianPrimitiveProbeV1(
    device const KerrKSCartesianProbeInputV1* inputs [[buffer(0)]],
    device KerrKSCartesianProbeOutputV1* outputs [[buffer(1)]],
    constant uint& rowCount [[buffer(2)]],
    uint gid [[thread_position_in_grid]]) {
    if (gid >= rowCount) return;

    KerrKSCartesianProbeOutputV1 value;
    value.header = uint4(KerrKSCartProbeMarkerV1,
                         KerrKSCartProbeVersionV1, gid, 0u);
    value.cov0 = float4(0.0);
    value.cov1 = float4(0.0);
    value.cov2 = float4(0.0);
    value.cov3 = float4(0.0);
    value.inv0 = float4(0.0);
    value.inv1 = float4(0.0);
    value.inv2 = float4(0.0);
    value.inv3 = float4(0.0);
    value.product0 = float4(0.0);
    value.product1 = float4(0.0);
    value.product2 = float4(0.0);
    value.product3 = float4(0.0);
    value.rhsX = float4(0.0);
    value.rhsP = float4(0.0);
    value.diagnostics = float4(0.0);

    KerrKSCartesianProbeInputV1 input = inputs[gid];
    bool inputValid = all(isfinite(input.X)) && all(isfinite(input.P)) &&
                      all(isfinite(input.parameters)) &&
                      all(isfinite(input.reserved)) &&
                      input.parameters.y > 0.0 &&
                      abs(input.parameters.x) <= input.parameters.y &&
                      all(input.parameters.zw == float2(0.0)) &&
                      all(input.reserved == float4(0.0));
    if (!inputValid) {
        outputs[gid] = value;
        return;
    }
    value.header.w |= 1u << 0;

    KerrKSCartState state = kerr_ks_cart_state(input.X, input.P);
    KerrKSCartGeometry geometry;
    if (!kerr_ks_cartesian_geometry(input.X.yzw,
                                    input.parameters.x,
                                    input.parameters.y,
                                    geometry)) {
        outputs[gid] = value;
        return;
    }
    value.header.w |= 1u << 1;

    KerrKSCartMetric metric = kerr_ks_cartesian_metric(geometry);
    bool covFinite = all(isfinite(metric.cov0)) &&
                     all(isfinite(metric.cov1)) &&
                     all(isfinite(metric.cov2)) &&
                     all(isfinite(metric.cov3));
    bool invFinite = all(isfinite(metric.inv0)) &&
                     all(isfinite(metric.inv1)) &&
                     all(isfinite(metric.inv2)) &&
                     all(isfinite(metric.inv3));
    if (!covFinite || !invFinite ||
        !kerr_ks_cartesian_metric_finite(metric)) {
        outputs[gid] = value;
        return;
    }
    value.header.w |= 1u << 2;
    value.header.w |= 1u << 3;

    value.cov0 = metric.cov0;
    value.cov1 = metric.cov1;
    value.cov2 = metric.cov2;
    value.cov3 = metric.cov3;
    value.inv0 = metric.inv0;
    value.inv1 = metric.inv1;
    value.inv2 = metric.inv2;
    value.inv3 = metric.inv3;
    value.product0 = kerr_ks_probe_metric_product_row(metric.cov0, metric);
    value.product1 = kerr_ks_probe_metric_product_row(metric.cov1, metric);
    value.product2 = kerr_ks_probe_metric_product_row(metric.cov2, metric);
    value.product3 = kerr_ks_probe_metric_product_row(metric.cov3, metric);
    bool productFinite = all(isfinite(value.product0)) &&
                         all(isfinite(value.product1)) &&
                         all(isfinite(value.product2)) &&
                         all(isfinite(value.product3));
    if (!productFinite) {
        outputs[gid] = value;
        return;
    }
    value.header.w |= 1u << 4;

    KerrKSCartRHS rhs;
    if (!kerr_ks_cartesian_rhs(state, geometry, rhs) ||
        !isfinite(rhs.twoH) || !isfinite(rhs.lDotP)) {
        outputs[gid] = value;
        return;
    }
    value.header.w |= 1u << 5;
    value.rhsX = rhs.dX;
    value.rhsP = rhs.dP;
#if defined(BH_KS_METAL_PROBE_MUTATE_RHS) && \
    (BH_KS_METAL_PROBE_MUTATE_RHS)
    // Validation negative control only: p_x is lane 1 because rhsP retains
    // canonical (p_T,p_x,p_y,p_z) order.
    value.rhsP.y += 0.125;
#endif
    value.diagnostics = float4(rhs.twoH, geometry.r,
                               geometry.f, rhs.lDotP);
    if (!all(isfinite(value.rhsX)) || !all(isfinite(value.rhsP)) ||
        !all(isfinite(value.diagnostics))) {
        outputs[gid] = value;
        return;
    }
    value.header.w |= 1u << 6;
    outputs[gid] = value;
}
#endif

#if defined(BH_ENABLE_KERR_REFERENCE_KERNEL) && (BH_ENABLE_KERR_REFERENCE_KERNEL)
// GEO-2 external-reference hook. This opt-in validation kernel has separate
// versioned buffers and is never dispatched by the renderer. Pinned geokerr
// supplies a finite-radius canonical checkpoint; the hook validates (without
// projection or repair) q_t/E=+1, q_phi/E=-Lz/E, q_r/E and q_theta/E, then
// calls the exact production Kerr DP5(4), adaptive-step, and thin-surface
// crossing helpers. Infinity-to-checkpoint propagation is deliberately not a
// production-Metal claim because binary32 Boyer-Lindquist derivatives are not
// conditioned for the geokerr r~10^7 M screen.

// Phase-2 signed-launch hook. This V1/V3 ABI is opt-in, has no renderer
// dispatch path, and deliberately starts at one finite observer event inside
// the ergoregion. It calls the production observer-frequency normalization
// and canonical Hamiltonian RHS without ever constructing an Lz/E chart.
constant uint KerrSignedLaunchInputV1Version = 1u;
constant uint KerrSignedLaunchInputV1ByteSize = 160u;
constant uint KerrSignedLaunchOutputV3Version = 3u;
constant uint KerrSignedLaunchOutputV3ByteSize = 192u;
constant uint KerrSignedLaunchInputFlagValid = 1u << 0;

struct KerrSignedLaunchInputV1 {
    uint4 header;            // version, byte size, deterministic row id, flags
    ObserverStateV1 observer;// frozen 128-byte packed physical observer
    float4 localAndScale;    // n_right, n_up, n_back, positive affine scale
};

struct KerrSignedLaunchOutputV3 {
    uint4 header;          // version, byte size, row id, valid=1 or fail-closed=0
    float4 constants;      // q_t, q_phi, q.u_obs, (q.u_obs)/(q.u_ZAMO)
    float4 initialState0;  // t, r, theta, phi
    float4 initialState1;  // p_r, p_theta, Carter Q, raw 2H from production RHS
    float4 rhs0;           // dt, dr, dtheta, dphi
    float4 rhs1;           // dp_r, dp_theta, raw 2H, scaled |2H|
    float4 rawCanonical;   // raw q_t, raw q_phi, raw q.u_obs, raw q.u_ZAMO
    float4 rawQ;           // affine-scaled contravariant launch q^mu
    float4 invariants;     // scaled |2H|, radial identity, |q.u_obs-1|, ZAMO ratio
    float4 mutations;      // abs(q_t): null/local errors; q_t=1: null/local errors
    float4 escapeControl;  // radial-only, production status, q_t>0, abs(q_t) mutant
    float4 controls;       // input scale, local norm, raw q.q, scaled raw |q.q|
};

kernel void traceKerrSignedLaunchV1V3(
    device const KerrSignedLaunchInputV1* inputs [[buffer(0)]],
    device KerrSignedLaunchOutputV3* outputs [[buffer(1)]],
    uint gid [[thread_position_in_grid]])
{
    KerrSignedLaunchInputV1 input = inputs[gid];
    KerrSignedLaunchOutputV3 value;
    value.header = uint4(KerrSignedLaunchOutputV3Version,
                         KerrSignedLaunchOutputV3ByteSize,
                         input.header.z, 0u);
    value.constants = float4(0.0);
    value.initialState0 = float4(0.0);
    value.initialState1 = float4(0.0);
    value.rhs0 = float4(0.0);
    value.rhs1 = float4(0.0);
    value.rawCanonical = float4(0.0);
    value.rawQ = float4(0.0);
    value.invariants = float4(0.0);
    value.mutations = float4(0.0);
    value.escapeControl = float4(0.0);
    value.controls = float4(0.0);

    ObserverStateV1 O = input.observer;
    float3 local = input.localAndScale.xyz;
    float positiveScale = input.localAndScale.w;
    float localNorm = length(local);
    if (input.header.x != KerrSignedLaunchInputV1Version ||
        input.header.y != KerrSignedLaunchInputV1ByteSize ||
        input.header.w != KerrSignedLaunchInputFlagValid ||
        !observer_state_v1_valid(O) ||
        (O.header.w & ObserverFlagExactAxisLimit) != 0u ||
        !all(isfinite(input.localAndScale)) ||
        !(localNorm > 1.0e-8) || !(positiveScale > 0.0) ||
        abs(O.scales.y) >= 1.0 || !(O.eventBL.y > 1.0)) {
        outputs[gid] = value;
        return;
    }

    float3 nLocal = normalize(local);
    float4 qUnit = -O.uBL + nLocal.x * O.eRightBL +
                   nLocal.y * O.eUpBL + nLocal.z * O.eBackBL;
    float4 q = positiveScale * qUnit;
    float a = O.scales.y;
    float r0 = O.eventBL.y;
    float theta0 = O.eventBL.z;
    float phi0 = O.eventBL.w;
    KerrCovMetric cov = kerr_cov_metric(r0, theta0, a);
    float rawQT = cov.gtt * q.x + cov.gtphi * q.w;
    float rawQPhi = cov.gtphi * q.x + cov.gphiphi * q.w;
    float rawQDotObserver = observer_bl_dot(cov, q, O.uBL);
    float rawNull = observer_bl_dot(cov, q, q);
    float alphaZamo = sqrt(max((cov.sigma * cov.delta) / max(cov.A, 1e-12), 1e-12));
    float omegaZamo = (2.0 * a * r0) / max(cov.A, 1e-12);
    float rawQDotZamo = (rawQT + omegaZamo * rawQPhi) / alphaZamo;

    KerrState state;
    KerrRayConstants rayConstants;
    if (!kerr_init_observer_normalized_canonical(
            q, a, r0, theta0, phi0, O, state, rayConstants)) {
        outputs[gid] = value;
        return;
    }

    KerrDeriv derivative;
    float rawRHSNull = 0.0;
    kerr_rhs_hamiltonian(state, a, rayConstants, derivative, rawRHSNull);
    float scaledNull = trace_kerr_scaled_null_residual(state, a, rayConstants);
    float carterQ = trace_kerr_carter_q(state, a, rayConstants);
    float radialPotential = trace_kerr_radial_potential(
        state.r, a, rayConstants, carterQ
    );
    float deltaPr = cov.delta * state.pr;
    float radialLHS = deltaPr * deltaPr;
    float radialScale = max(max(abs(radialLHS), abs(radialPotential)), 1.0);
    float radialResidual = abs(radialLHS - radialPotential) / radialScale;
    float normalizedQDotObserver = rayConstants.qT * O.uBL.x +
        state.pr * O.uBL.y + state.ptheta * O.uBL.z +
        rayConstants.qPhi * O.uBL.w;
    float normalizedQDotZamo =
        (rayConstants.qT + omegaZamo * rayConstants.qPhi) / alphaZamo;

    KerrRayConstants absoluteQT = rayConstants;
    absoluteQT.qT = abs(absoluteQT.qT);
    float absQTNull = trace_kerr_scaled_null_residual(state, a, absoluteQT);
    float absQTObserver = absoluteQT.qT * O.uBL.x +
        state.pr * O.uBL.y + state.ptheta * O.uBL.z +
        absoluteQT.qPhi * O.uBL.w;
    KerrRayConstants unitQT = rayConstants;
    unitQT.qT = 1.0;
    float unitQTNull = trace_kerr_scaled_null_residual(state, a, unitQT);
    float unitQTObserver = unitQT.qT * O.uBL.x +
        state.pr * O.uBL.y + state.ptheta * O.uBL.z +
        unitQT.qPhi * O.uBL.w;

    // Validation-only terminal classifier control. The first field reproduces
    // the radial finite-boundary predicate on a synthetic outward state. The
    // second records the actual production status, which must distinguish
    // positive-energy escape from a nonpositive-q_t invariant failure.
    KerrState outerState = state;
    outerState.r = 64.0;
    outerState.pr = abs(state.pr) + 1.0;
    bool radialOnlyEscape = trace_kerr_outer_boundary_outward(
        outerState, a, 1.0, 32.0
    );
    bool positiveInfinityEnergy = rayConstants.qT > 0.0;
    uint signedBoundaryStatus = trace_kerr_outer_boundary_status(
        outerState, a, rayConstants, 1.0, 32.0
    );
    bool absoluteQTMutantEscape = radialOnlyEscape && abs(rayConstants.qT) > 0.0;

    float rawNullScale = max(rawQDotObserver * rawQDotObserver, 1.0e-30);
    value.constants = float4(rayConstants.qT, rayConstants.qPhi,
                             rayConstants.qObs, rayConstants.qObsOverZamo);
    value.initialState0 = float4(state.t, state.r, state.theta, state.phi);
    value.initialState1 = float4(state.pr, state.ptheta, carterQ, rawRHSNull);
    value.rhs0 = float4(derivative.t, derivative.r,
                        derivative.theta, derivative.phi);
    value.rhs1 = float4(derivative.pr, derivative.ptheta,
                        rawRHSNull, scaledNull);
    value.rawCanonical = float4(rawQT, rawQPhi,
                                rawQDotObserver, rawQDotZamo);
    value.rawQ = q;
    value.invariants = float4(
        scaledNull,
        radialResidual,
        abs(normalizedQDotObserver - 1.0),
        abs(rayConstants.qObsOverZamo * normalizedQDotZamo - 1.0)
    );
    value.mutations = float4(
        absQTNull, abs(absQTObserver - 1.0),
        unitQTNull, abs(unitQTObserver - 1.0)
    );
    value.escapeControl = float4(
        radialOnlyEscape ? 1.0 : 0.0,
        float(signedBoundaryStatus),
        positiveInfinityEnergy ? 1.0 : 0.0,
        absoluteQTMutantEscape ? 1.0 : 0.0
    );
    value.controls = float4(
        positiveScale, localNorm, rawNull, abs(rawNull) / rawNullScale
    );
    bool outputFinite = kerr_ray_constants_finite(rayConstants) &&
        trace_kerr_state_finite(state) &&
        all(isfinite(value.initialState1)) && all(isfinite(value.rhs0)) &&
        all(isfinite(value.rhs1)) && all(isfinite(value.rawCanonical)) &&
        all(isfinite(value.rawQ)) && all(isfinite(value.invariants)) &&
        all(isfinite(value.mutations)) && all(isfinite(value.controls));
    value.header.w = outputFinite ? 1u : 0u;
    outputs[gid] = value;
}

// Phase-1 adapter equivalence hook. It is compiled only with the same explicit
// reference macro as the external corpus and has no production dispatch path.
// The frozen scalar RHS below is the pre-refactor q_t=1, q_phi=-Lz/E algebra;
// the output records exact binary32 deltas against KerrRayConstants.
constant uint KerrRayConstantsPhase1InputV1Version = 1u;
constant uint KerrRayConstantsPhase1InputV1ByteSize = 64u;
constant uint KerrRayConstantsPhase1OutputV1Version = 1u;
constant uint KerrRayConstantsPhase1OutputV1ByteSize = 64u;

struct KerrRayConstantsPhase1InputV1 {
    uint4 header;       // version, byte size, deterministic row id, valid=1
    float4 legacy;      // Lz/E, qObs/E, qObs/qObs_ZAMO, a/M
    float4 state0;      // t, r, theta, phi
    float4 state1;      // q_r/E, q_theta/E, reserved=0, reserved=0
};

struct KerrRayConstantsPhase1OutputV1 {
    uint4 header;       // version, byte size, row id, valid=1
    float4 constants;   // qT, qPhi, qObs, qObsOverZamo
    float4 rhsDelta0;   // dt, dr, dtheta, dphi: adapter minus scalar legacy
    float4 rhsDelta1;   // dq_r, dq_theta, null residual, max absolute delta
};

static inline void kerr_phase1_frozen_scalar_rhs(
    KerrState s,
    float a,
    float photonLzOverE,
    thread KerrDeriv& dy,
    thread float& nullResidual)
{
    KerrInvMetricPrimitives p = kerr_inv_metric_primitives(s.r, s.theta, a);
    KerrInvMetric g = kerr_inv_metric_from_primitives(p);
    KerrInvMetricDerivatives dg =
        kerr_inv_metric_derivatives_from_primitives(p, g);
    float qT = 1.0;
    float qPhi = -photonLzOverE;
    float pr2 = s.pr * s.pr;
    float ptheta2 = s.ptheta * s.ptheta;
    dy.t = g.gtt * qT + g.gtphi * qPhi;
    dy.phi = g.gtphi * qT + g.gphiphi * qPhi;
    dy.r = g.grr * s.pr;
    dy.theta = g.gthetatheta * s.ptheta;
    dy.pr = -0.5 * (
        dg.drGtt * qT * qT +
        2.0 * dg.drGtphi * qT * qPhi +
        dg.drGphiphi * qPhi * qPhi +
        dg.drGrr * pr2 + dg.drGthetatheta * ptheta2
    );
    dy.ptheta = -0.5 * (
        dg.dthetaGtt * qT * qT +
        2.0 * dg.dthetaGtphi * qT * qPhi +
        dg.dthetaGphiphi * qPhi * qPhi +
        dg.dthetaGrr * pr2 + dg.dthetaGthetatheta * ptheta2
    );
    nullResidual = g.gtt * qT * qT +
        2.0 * g.gtphi * qT * qPhi +
        g.gphiphi * qPhi * qPhi +
        g.grr * pr2 + g.gthetatheta * ptheta2;
}

kernel void traceKerrRayConstantsPhase1AdapterV1(
    device const KerrRayConstantsPhase1InputV1* inputs [[buffer(0)]],
    device KerrRayConstantsPhase1OutputV1* outputs [[buffer(1)]],
    uint gid [[thread_position_in_grid]])
{
    KerrRayConstantsPhase1InputV1 input = inputs[gid];
    KerrRayConstantsPhase1OutputV1 value;
    value.header = uint4(KerrRayConstantsPhase1OutputV1Version,
                         KerrRayConstantsPhase1OutputV1ByteSize,
                         input.header.z, 0u);
    value.constants = float4(0.0);
    value.rhsDelta0 = float4(0.0);
    value.rhsDelta1 = float4(0.0);
    if (input.header.x != KerrRayConstantsPhase1InputV1Version ||
        input.header.y != KerrRayConstantsPhase1InputV1ByteSize ||
        input.header.w != 1u || input.state1.z != 0.0 ||
        input.state1.w != 0.0 || !all(isfinite(input.legacy)) ||
        !all(isfinite(input.state0)) || !all(isfinite(input.state1)) ||
        abs(input.legacy.w) >= 1.0 || !(input.state0.y > 1.0)) {
        outputs[gid] = value;
        return;
    }

    KerrState state;
    state.t = input.state0.x;
    state.r = input.state0.y;
    state.theta = input.state0.z;
    state.phi = input.state0.w;
    state.pr = input.state1.x;
    state.ptheta = input.state1.y;
    KerrRayConstants rayConstants = kerr_ray_constants_phase1_adapter(
        input.legacy.x, input.legacy.y, input.legacy.z
    );
    KerrDeriv adapted;
    KerrDeriv frozen;
    float adaptedNull = 0.0;
    float frozenNull = 0.0;
    kerr_rhs_hamiltonian(state, input.legacy.w, rayConstants,
                         adapted, adaptedNull);
    kerr_phase1_frozen_scalar_rhs(state, input.legacy.w, input.legacy.x,
                                  frozen, frozenNull);
    value.constants = float4(rayConstants.qT, rayConstants.qPhi,
                             rayConstants.qObs, rayConstants.qObsOverZamo);
    value.rhsDelta0 = float4(adapted.t - frozen.t,
                             adapted.r - frozen.r,
                             adapted.theta - frozen.theta,
                             adapted.phi - frozen.phi);
    float2 momentumDelta = float2(adapted.pr - frozen.pr,
                                  adapted.ptheta - frozen.ptheta);
    float nullDelta = adaptedNull - frozenNull;
    float maxDelta = max(max(max(abs(value.rhsDelta0.x), abs(value.rhsDelta0.y)),
                             max(abs(value.rhsDelta0.z), abs(value.rhsDelta0.w))),
                         max(max(abs(momentumDelta.x), abs(momentumDelta.y)),
                             abs(nullDelta)));
    value.rhsDelta1 = float4(momentumDelta, nullDelta, maxDelta);
    value.header.w = kerr_ray_constants_finite(rayConstants) &&
                     isfinite(maxDelta) ? 1u : 0u;
    outputs[gid] = value;
}

constant uint KerrReferenceRayInputV2Version = 2u;
constant uint KerrReferenceRayInputV2ByteSize = 96u;
constant uint KerrReferenceRayOutputV2Version = 2u;
constant uint KerrReferenceRayOutputV2ByteSize = 176u;
constant uint KerrReferenceRayInputFlagValid = 1u << 0;

struct KerrReferenceRayInputV2 {
    uint4 header;       // version, byte size, deterministic ray id, flags
    float4 initialBL;   // t/M, r/M, theta, wrapped phi
    float4 constants;   // a/M, Lz/E, Q/E^2, target theta
    float4 canonical;   // q_r/E, q_theta/E, reserved=0, reserved=0
    float4 controls;    // initial h/M, tolerance, escape r/M, max affine/M
    uint4 limits;       // max accepted steps, remaining fields reserved=0
};

struct KerrReferenceRayOutputV2 {
    uint4 header;       // version, byte size, ray id, RayTerminalStatus*
    float4 constants;   // E, Lz/E, Q/E^2, screen theta-mu mismatch
    float4 initialState0; // t, r, theta, wrapped phi
    float4 initialState1; // p_r/E, p_theta/E, Q/E^2, raw 2H/E^2
    float4 invariantDiagnostics; // initial/max scaled |2H|, max |dQ|, max embedded error
    float4 eventBL;     // t (not equality), r, theta, wrapped phi
    float4 eventFutureK; // future-directed k^mu/E
    float4 eventCanonical; // q_r/E, q_theta/E, Q/E^2, event scaled |2H|
    uint4 counts;       // accepted, rejected, trial guard, crossing ordinal
    float4 integration; // affine span/M, last h/M, h_min/M, h_max/M
    float4 terminalState; // r, theta, wrapped phi, q_r/E
};

static inline bool kerr_reference_init_checkpoint(thread const KerrReferenceRayInputV2& input,
                                                   thread KerrState& state,
                                                   thread KerrRayConstants& rayConstants,
                                                   thread float& checkpointQ,
                                                   thread float& rawNull,
                                                   thread float& scaledNull,
                                                   thread float& qMismatch) {
    float a = input.constants.x;
    state.t = input.initialBL.x;
    state.r = input.initialBL.y;
    state.theta = input.initialBL.z;
    state.phi = input.initialBL.w;
    state.pr = input.canonical.x;
    state.ptheta = input.canonical.y;
    rayConstants = kerr_ray_constants_phase1_adapter(input.constants.y, 1.0, 1.0);
    checkpointQ = input.constants.z;
    if (!(state.r > 1.0) || abs(a) >= 1.0 ||
        abs(input.constants.w - 0.5 * M_PI) > 2.0e-6 ||
        !all(isfinite(input.initialBL)) ||
        !all(isfinite(input.constants)) ||
        !all(isfinite(input.canonical)) ||
        input.canonical.z != 0.0 || input.canonical.w != 0.0) return false;

    KerrDeriv initialDerivative;
    kerr_rhs_hamiltonian(state, a, rayConstants,
                         initialDerivative, rawNull);
    scaledNull = trace_kerr_scaled_null_residual(state, a, rayConstants);
    float recomputedQ = trace_kerr_carter_q(state, a, rayConstants);
    qMismatch = abs(recomputedQ - checkpointQ);
    return trace_kerr_state_finite(state) &&
           all(isfinite(float4(initialDerivative.t, initialDerivative.r,
                               initialDerivative.theta, initialDerivative.phi))) &&
           isfinite(initialDerivative.pr) && isfinite(initialDerivative.ptheta) &&
           isfinite(rawNull) && isfinite(scaledNull) && isfinite(recomputedQ) &&
           scaledNull <= 5.0e-5 && qMismatch <= 5.0e-4;
}

kernel void traceKerrReferenceCorpusV2(
    constant Params& P [[buffer(0)]],
    device const KerrReferenceRayInputV2* inputs [[buffer(1)]],
    device KerrReferenceRayOutputV2* outputs [[buffer(2)]],
    uint gid [[thread_position_in_grid]])
{
    KerrReferenceRayInputV2 input = inputs[gid];
    KerrReferenceRayOutputV2 value;
    value.header = uint4(KerrReferenceRayOutputV2Version,
                         KerrReferenceRayOutputV2ByteSize,
                         input.header.z, RayTerminalStatusInvalidState);
    value.constants = float4(0.0);
    value.initialState0 = float4(0.0);
    value.initialState1 = float4(0.0);
    value.invariantDiagnostics = float4(0.0);
    value.eventBL = float4(0.0);
    value.eventFutureK = float4(0.0);
    value.eventCanonical = float4(0.0);
    value.counts = uint4(0u);
    value.integration = float4(0.0);
    value.terminalState = float4(0.0);

    if (input.header.x != KerrReferenceRayInputV2Version ||
        input.header.y != KerrReferenceRayInputV2ByteSize ||
        (input.header.w & KerrReferenceRayInputFlagValid) == 0u ||
        input.limits.x == 0u || input.limits.y != 0u ||
        input.limits.z != 0u || input.limits.w != 0u) {
        outputs[gid] = value;
        return;
    }

    KerrState state;
    KerrRayConstants rayConstants;
    float checkpointQ = 0.0;
    float initialRawNull = 0.0;
    float initialScaledNull = 0.0;
    float qMismatch = 0.0;
    if (!kerr_reference_init_checkpoint(input, state, rayConstants,
                                        checkpointQ, initialRawNull,
                                        initialScaledNull, qMismatch) ||
        abs(P.spin - input.constants.x) > 2e-6 || FC_METRIC == 0 ||
        FC_PHYSICS_MODE != 0u) {
        outputs[gid] = value;
        return;
    }

    state.phi = fmod(state.phi, 2.0 * M_PI);
    if (state.phi < 0.0) state.phi += 2.0 * M_PI;
    float initialQ = trace_kerr_carter_q(state, input.constants.x,
                                         rayConstants);
    float photonLzOverE = kerr_phase1_legacy_photon_lz_over_e(rayConstants);
    value.constants = float4(1.0, photonLzOverE, checkpointQ, qMismatch);
    value.initialState0 = float4(state.t, state.r, state.theta, state.phi);
    value.initialState1 = float4(state.pr, state.ptheta, initialQ, initialRawNull);

    float a = input.constants.x;
    float massLen = 0.5 * P.rs;
    float horizon = 1.0 + sqrt(max(0.0, 1.0 - a * a));
    float hStep = max(input.controls.x, 1e-6);
    float hMin = max(min(input.controls.x * 0.00125, 6.25e-6), 1e-8);
    float hMax = max(input.controls.x * 2.0, hMin);
    float tolerance = max(input.controls.y, 1e-6);
    float escapeRadiusM = max(input.controls.z, input.initialBL.y);
    float maxAffineM = max(input.controls.w, 1.0);
    int targetSteps = min(int(input.limits.x), 40000);
    int accepted = 0;
    int rejected = 0;
    int guard = 0;
    float affineSpanM = 0.0;
    float maxScaledNull = initialScaledNull;
    float maxQDrift = abs(initialQ - checkpointQ);
    float maxEmbeddedError = 0.0;
    float3 world0 = conv(state.r * massLen, state.theta, state.phi);
    uint terminal = RayTerminalStatusStepLimit;

    while (accepted < targetSteps && guard < targetSteps * 12 &&
           affineSpanM < maxAffineM) {
        if (trace_kerr_certified_capture_excision(
                state, a, rayConstants, initialQ, horizon,
                BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE, P)) {
            terminal = RayTerminalStatusHorizonCapture;
            break;
        }
        guard += 1;
        float distH = max(state.r - horizon, 0.0);
        float nearH = clamp(distH / 0.8, 0.0, 1.0);
        float hMaxLocal = max(hMin, hMax * mix(0.08, 1.0, nearH * nearH));
        KerrState trial = state;
        float hUsed = hStep;
        float errNorm = 0.0;
        float rawNull = 0.0;
        uint stepResult = trace_kerr_adaptive_step(
            state, a, rayConstants, hMin, hMaxLocal, tolerance,
            hStep, trial, hUsed, errNorm, rawNull
        );
        if (isfinite(errNorm)) maxEmbeddedError = max(maxEmbeddedError, errNorm);
        if (stepResult == RayTerminalStatusUnset) {
            rejected += 1;
            continue;
        }
        if (stepResult != RayTerminalStatusDiskHit) {
            if (stepResult == RayTerminalStatusAdaptiveRejectLimit) rejected += 1;
            terminal = stepResult;
            break;
        }

        KerrState previous = state;
        float3 rawWorldPos = conv(trial.r * massLen, trial.theta, trial.phi);
        KerrSurfaceHitState hit = trace_refine_kerr_surface_hit_state(
            world0, rawWorldPos, previous, trial, hUsed, a, rayConstants,
            massLen, disk_emit_min_radius_m(P), tolerance, P
        );
        if (hit.valid) {
            accepted += 1;
            affineSpanM += hUsed;
            state = hit.hitState;
            terminal = RayTerminalStatusDiskHit;
            KerrDeriv qDerivative;
            float eventRawNull = 0.0;
            kerr_rhs_hamiltonian(state, a, rayConstants,
                                 qDerivative, eventRawNull);
            float eventScaledNull = trace_kerr_scaled_null_residual(
                state, a, rayConstants
            );
            float eventQ = trace_kerr_carter_q(state, a, rayConstants);
            maxScaledNull = max(maxScaledNull, eventScaledNull);
            maxQDrift = max(maxQDrift, abs(eventQ - checkpointQ));
            value.eventBL = float4(state.t, state.r, state.theta, state.phi);
            value.eventFutureK = -float4(qDerivative.t, qDerivative.r,
                                         qDerivative.theta, qDerivative.phi);
            value.eventCanonical = float4(state.pr, state.ptheta,
                                           eventQ, eventScaledNull);
            break;
        }
        if (hit.rootAttempted && hit.rootUnresolved) {
            if (hUsed > hMin * 1.01) {
                rejected += 1;
                hStep = max(hMin, 0.5 * hUsed);
                continue;
            }
            terminal = RayTerminalStatusInvalidState;
            break;
        }

        accepted += 1;
        affineSpanM += hUsed;
        state = trial;
        if (state.theta < 1e-4) {
            state.theta = 1e-4;
            state.ptheta = abs(state.ptheta);
        } else if (state.theta > M_PI - 1e-4) {
            state.theta = M_PI - 1e-4;
            state.ptheta = -abs(state.ptheta);
        }
        state.phi = fmod(state.phi, 2.0 * M_PI);
        if (state.phi < 0.0) state.phi += 2.0 * M_PI;

        float scaledNull = trace_kerr_scaled_null_residual(
            state, a, rayConstants
        );
        float currentQ = trace_kerr_carter_q(state, a, rayConstants);
        maxScaledNull = max(maxScaledNull, scaledNull);
        maxQDrift = max(maxQDrift, abs(currentQ - checkpointQ));
        float3 worldPos = conv(state.r * massLen, state.theta, state.phi);

        world0 = worldPos;
        if (state.r <= horizon * (1.0 + P.eps)) {
            terminal = RayTerminalStatusHorizonCapture;
            break;
        }
        KerrInvMetric currentInv = kerr_inv_metric(state.r, state.theta, a);
        float qRadial = currentInv.grr * state.pr;
        if (state.r >= escapeRadiusM && qRadial > 0.0) {
            terminal = RayTerminalStatusOuterEscape;
            break;
        }
    }

    if (terminal == RayTerminalStatusStepLimit && accepted < targetSteps &&
        guard >= targetSteps * 12) {
        terminal = RayTerminalStatusAdaptiveRejectLimit;
    }
    value.header.w = terminal;
    value.invariantDiagnostics = float4(initialScaledNull, maxScaledNull,
                                        maxQDrift, maxEmbeddedError);
    value.counts = uint4(uint(max(accepted, 0)), uint(max(rejected, 0)),
                         uint(max(guard, 0)),
                         terminal == RayTerminalStatusDiskHit ? 1u : 0u);
    value.integration = float4(affineSpanM, hStep, hMin, hMax);
    value.terminalState = float4(state.r, state.theta, state.phi, state.pr);
    outputs[gid] = value;
}
#endif

// Opt-in production readback for GRMHD-UNITS validation.  It consumes the
// exact ABI used by trace buffer 5 and reports both the payload and the scales
// reached by Metal helpers for unit code density/B/ne and one r_g segment.
struct GRMHDPhysicalUnitsReadbackV1 {
    uint4 header;
    float4 scales0;
    float4 scales1;
    float4 inputs;
    uint4 provenanceHash0;
    uint4 provenanceHash1;
    float4 consumedScales; // rho_cgs, B_gauss, ne_cm^-3, length_m for unit inputs
};

kernel void readGRMHDPhysicalUnitsV1(
    constant GRMHDPhysicalUnitsV1& U [[buffer(0)]],
    device GRMHDPhysicalUnitsReadbackV1* output [[buffer(1)]],
    uint gid [[thread_position_in_grid]])
{
    if (gid != 0u) return;
    GRMHDPhysicalUnitsReadbackV1 value;
    value.header = U.header;
    value.scales0 = U.scales0;
    value.scales1 = U.scales1;
    value.inputs = U.inputs;
    value.provenanceHash0 = U.provenanceHash0;
    value.provenanceHash1 = U.provenanceHash1;
    bool calibrated = grmhd_physical_units_calibrated(U);
    bool invalidClaim = grmhd_physical_units_calibration_claimed(U) && !calibrated;
    value.consumedScales = invalidClaim ? float4(0.0) : float4(
        grmhd_density_cgs_from_code(1.0, U),
        calibrated ? U.scales0.w : 1.0,
        calibrated ? U.scales1.x : 1.0,
        grmhd_segment_length_m(1.0, 0.5, U)
    );
    output[0] = value;
}

#if defined(BH_ENABLE_RT_COVARIANT_TRANSFER_PROBE) && (BH_ENABLE_RT_COVARIANT_TRANSFER_PROBE)
// RT-COV-1a validation-only scalar transfer segment.  This kernel has no
// production dispatch path and adds no field to Params, CollisionInfo, or the
// texture/buffer ABI.  It freezes the exact geometry/frequency/path/order
// algebra used by the RT-COV-1b opt-in production lane.  The probe itself
// remains validation-only and shares the production q/frame/slab helpers.
constant uint RTCovariantProbeInputV1Version = 1u;
constant uint RTCovariantProbeInputV1ByteSize = 144u;
constant uint RTCovariantProbeOutputV1Version = 1u;
constant uint RTCovariantProbeOutputV1ByteSize = 208u;
constant uint RTCovariantProbeInputFlagValid = 1u << 0;

struct RTCovariantProbeInputV1 {
    uint4 header;       // version, byte size, deterministic row id, valid flag
    float4 geometry;    // r/M, theta, a/M, q.u_observer (>0)
    float4 qCovBL;      // past-directed covariant (q_t,q_r,q_theta,q_phi)
    float4 betaAndNu;   // beta_normal_(R,phi,z), nu_observer [Hz]
    // delta-state-affine [m], slab count, far-boundary I_com, null tolerance.
    // The affine value transforms inversely when q_mu is rescaled; it is not a
    // Euclidean or observer proper length.  The far boundary is evaluated in
    // the same local comoving frame and at the same nu_emit as these slabs.
    float4 controls;
    // Observer-to-source (near-to-far) order: j_com [I/m], alpha_com [1/m],
    // strictly-positive interval fraction, reserved zero.
    float4 slabs[4];
};

struct RTCovariantProbeOutputV1 {
    uint4 header;       // version, byte size, row id, valid=1/fail-closed=0
    uint4 status;       // reason, processed slabs, declared count, reserved
    float4 qCovKS;      // q_t,q_r,q_theta,q_phi in spherical ingoing KS
    float4 uConKS;      // reconstructed future fluid four-velocity
    float4 frequency;   // qObs, qFluid, g, nuEmit
    float4 invariants;  // |u.u+1|, scaled |q.q|, beta^2, affine fraction sum
    // total dL_obs [m], dL_com [m], dTau, Delta-lambda [cm Hz^-1].
    float4 path;
    float4 transfer;    // foreground emission, T, with far boundary, order mutant
    float4 segmentEmission;
    float4 segmentTau;
    float4 segmentTransmission;
    float4 metric;      // lapse, Sigma, Delta, 2r/Sigma
    float4 frame;       // triad Gram residual, |n.n+1|, max |n.e_i|, qFluid/qObs
};

static inline void rt_covariant_probe_fail_v1(
    thread RTCovariantProbeOutputV1& value,
    uint reason,
    uint processed,
    uint declared) {
    value.header.w = 0u;
    value.status = uint4(reason, processed, declared, 0u);
}

kernel void rtCovariantScalarTransferProbeV1(
    device const RTCovariantProbeInputV1* inputs [[buffer(0)]],
    device RTCovariantProbeOutputV1* outputs [[buffer(1)]],
    uint gid [[thread_position_in_grid]]) {
    RTCovariantProbeInputV1 input = inputs[gid];
    RTCovariantProbeOutputV1 value;
    value.header = uint4(RTCovariantProbeOutputV1Version,
                         RTCovariantProbeOutputV1ByteSize,
                         input.header.z, 0u);
    value.status = uint4(RTCovariantProbeStatusInvalidHeader, 0u, 0u, 0u);
    value.qCovKS = float4(0.0);
    value.uConKS = float4(0.0);
    value.frequency = float4(0.0);
    value.invariants = float4(0.0);
    value.path = float4(0.0);
    value.transfer = float4(0.0);
    value.segmentEmission = float4(0.0);
    value.segmentTau = float4(0.0);
    value.segmentTransmission = float4(0.0);
    value.metric = float4(0.0);
    value.frame = float4(0.0);

    if (input.header.x != RTCovariantProbeInputV1Version ||
        input.header.y != RTCovariantProbeInputV1ByteSize ||
        input.header.w != RTCovariantProbeInputFlagValid ||
        !all(isfinite(input.geometry)) || !all(isfinite(input.qCovBL)) ||
        !all(isfinite(input.betaAndNu)) || !all(isfinite(input.controls))) {
        outputs[gid] = value;
        return;
    }

    float r = input.geometry.x;
    float theta = input.geometry.y;
    float a = input.geometry.z;
    float qObs = input.geometry.w;
    float nuObs = input.betaAndNu.w;
    RTCovariantLocalStateV1 local;
    bool localValid = rt_covariant_local_state_v1(
        r, theta, a, input.qCovBL, input.betaAndNu.xyz, qObs, nuObs,
        input.controls.w, local
    );
    value.qCovKS = local.qCovKS;
    value.uConKS = local.uConKS;
    value.invariants = float4(local.uNormResidual, local.scaledQNull,
                              local.beta2, 0.0);
    if (localValid) {
        value.metric = float4(local.lapse, local.metric.sigma,
                              local.metric.delta, local.metric.f);
        value.frame = float4(local.frameResidual, local.normalResidual,
                             local.normalSpatialResidual,
                             local.qFluid / qObs);
    }
    if (!localValid) {
        rt_covariant_probe_fail_v1(value, local.status, 0u, 0u);
        outputs[gid] = value;
        return;
    }
    RTCovariantKSMetricV1 ks = local.metric;
    float qFluid = local.qFluid;
    float g = local.g;
    float nuEmit = local.nuEmit;
    float uNormResidual = local.uNormResidual;
    float scaledQNullCombined = local.scaledQNull;
    float beta2 = local.beta2;
    float lapse = local.lapse;
    float frameResidual = local.frameResidual;
    float normalResidual = local.normalResidual;
    float normalSpatialResidual = local.normalSpatialResidual;

    float affineMeters = input.controls.x;
    float slabCountFloat = input.controls.y;
    float farBoundaryIComoving = input.controls.z;
    // Validate the real encoding before conversion.  Out-of-range
    // float-to-uint conversion is not a portable fail-closed operation.
    if (!(affineMeters > 0.0) ||
        !(slabCountFloat >= 1.0 && slabCountFloat <= 4.0) ||
        slabCountFloat != floor(slabCountFloat) ||
        !(farBoundaryIComoving >= 0.0) ||
        !isfinite(farBoundaryIComoving)) {
        rt_covariant_probe_fail_v1(value, RTCovariantProbeStatusInvalidCoefficients,
                                   0u, 0u);
        outputs[gid] = value;
        return;
    }
    uint slabCount = uint(slabCountFloat);

    float foregroundEmission = 0.0;
    float foregroundTransmission = 1.0;
    float legacyNearToFar = 0.0;
    float totalTau = 0.0;
    float totalFraction = 0.0;
    float totalLCom = 0.0;
    float4 segmentEmission = float4(0.0);
    float4 segmentTau = float4(0.0);
    float4 segmentTransmission = float4(0.0);
    float g3 = g * g * g;
    for (uint i = 0u; i < slabCount; ++i) {
        float4 slab = input.slabs[i];
        if (!all(isfinite(slab)) || !(slab.x >= 0.0) ||
            !(slab.y >= 0.0) || !(slab.z > 0.0) || slab.w != 0.0) {
            rt_covariant_probe_fail_v1(
                value, RTCovariantProbeStatusInvalidCoefficients, i, slabCount
            );
            outputs[gid] = value;
            return;
        }
        float dAffine = affineMeters * slab.z;
        RTCovariantScalarStepV1 step;
        if (!rt_covariant_scalar_step_v1(
                slab.x, slab.y, g, qFluid, dAffine, step)) {
            rt_covariant_probe_fail_v1(
                value, RTCovariantProbeStatusNonFiniteOutput, i, slabCount
            );
            outputs[gid] = value;
            return;
        }
        float dLCom = step.dLComMeters;
        float dTau = step.dTau;
        float emitted = step.emittedObserver;
        float transmission = step.transmission;
        segmentEmission[i] = emitted;
        segmentTau[i] = dTau;
        segmentTransmission[i] = transmission;
        if (!rt_covariant_accumulate_foreground_v1(
                step, foregroundEmission, foregroundTransmission)) {
            rt_covariant_probe_fail_v1(
                value, RTCovariantProbeStatusNonFiniteOutput, i, slabCount
            );
            outputs[gid] = value;
            return;
        }
        legacyNearToFar = legacyNearToFar * transmission + emitted;
        totalTau += dTau;
        totalFraction += slab.z;
        totalLCom += dLCom;
    }

    if (!isfinite(totalFraction) || abs(totalFraction - 1.0) > 2.0e-5) {
        rt_covariant_probe_fail_v1(
            value, RTCovariantProbeStatusInvalidCoefficients,
            slabCount, slabCount
        );
        outputs[gid] = value;
        return;
    }

    float totalLObs = qObs * affineMeters * totalFraction;
    float deltaLambdaCmPerHz = 100.0 * totalLObs / nuObs;
    float farBoundaryIObserver = g3 * farBoundaryIComoving;
    if (!(totalLObs > 0.0) || !(deltaLambdaCmPerHz > 0.0) ||
        !isfinite(totalLObs) || !isfinite(deltaLambdaCmPerHz) ||
        !isfinite(farBoundaryIObserver) ||
        (farBoundaryIComoving > 0.0 && !(farBoundaryIObserver > 0.0))) {
        rt_covariant_probe_fail_v1(
            value, RTCovariantProbeStatusNonFiniteOutput,
            slabCount, slabCount
        );
        outputs[gid] = value;
        return;
    }
    float withBoundary = foregroundEmission
        + foregroundTransmission * farBoundaryIObserver;
    value.status = uint4(RTCovariantProbeStatusValid, slabCount,
                         slabCount, 0u);
    value.frequency = float4(qObs, qFluid, g, nuEmit);
    value.invariants = float4(uNormResidual, scaledQNullCombined, beta2,
                              totalFraction);
    value.path = float4(totalLObs, totalLCom, totalTau,
                        deltaLambdaCmPerHz);
    value.transfer = float4(foregroundEmission, foregroundTransmission,
                            withBoundary, legacyNearToFar);
    value.segmentEmission = segmentEmission;
    value.segmentTau = segmentTau;
    value.segmentTransmission = segmentTransmission;
    value.metric = float4(lapse, ks.sigma, ks.delta, ks.f);
    value.frame = float4(frameResidual, normalResidual,
                         normalSpatialResidual, qFluid / qObs);
    bool finiteOutput = all(isfinite(value.qCovKS)) && all(isfinite(value.uConKS)) &&
        all(isfinite(value.frequency)) && all(isfinite(value.invariants)) &&
        all(isfinite(value.path)) && all(isfinite(value.transfer)) &&
        all(isfinite(value.segmentEmission)) && all(isfinite(value.segmentTau)) &&
        all(isfinite(value.segmentTransmission)) && all(isfinite(value.metric)) &&
        all(isfinite(value.frame));
    if (!finiteOutput) {
        rt_covariant_probe_fail_v1(value, RTCovariantProbeStatusNonFiniteOutput,
                                   slabCount, slabCount);
    } else {
        value.header.w = 1u;
    }
    outputs[gid] = value;
}

// Direct readback of the exact physical coefficient helper consumed by the
// strict production lane.  It is validation-only and does not touch the app
// texture/buffer ABI.
constant uint RTCovariantThermalSynchProbeInputV1Version = 1u;
constant uint RTCovariantThermalSynchProbeInputV1ByteSize = 48u;
constant uint RTCovariantThermalSynchProbeOutputV1Version = 1u;
constant uint RTCovariantThermalSynchProbeOutputV1ByteSize = 32u;

struct RTCovariantThermalSynchProbeInputV1 {
    uint4 header;       // version, byte size, deterministic row id, valid=1
    float4 plasma;      // ne [cm^-3], B [G], Thetae, sin(pitch)
    float4 spectral;    // nu_emit [Hz], reserved zeros
};

struct RTCovariantThermalSynchProbeOutputV1 {
    // status: 0=invalid/unresolved, 1=evaluated (including exact-zero
    // boundary), 2=coefficient-domain-excluded with exact j=alpha=0.
    uint4 header;       // version, byte size, row id, status
    float4 coefficients; // j_cgs, alpha_cgs, source function, reserved zero
};

kernel void rtCovariantThermalSynchrotronProbeV1(
    device const RTCovariantThermalSynchProbeInputV1* inputs [[buffer(0)]],
    device RTCovariantThermalSynchProbeOutputV1* outputs [[buffer(1)]],
    uint gid [[thread_position_in_grid]])
{
    RTCovariantThermalSynchProbeInputV1 input = inputs[gid];
    RTCovariantThermalSynchProbeOutputV1 value;
    value.header = uint4(RTCovariantThermalSynchProbeOutputV1Version,
                         RTCovariantThermalSynchProbeOutputV1ByteSize,
                         input.header.z, 0u);
    value.coefficients = float4(0.0);
    if (input.header.x != RTCovariantThermalSynchProbeInputV1Version ||
        input.header.y != RTCovariantThermalSynchProbeInputV1ByteSize ||
        input.header.w != 1u || !all(isfinite(input.plasma)) ||
        !all(isfinite(input.spectral)) ||
        any(input.spectral.yzw != float3(0.0))) {
        outputs[gid] = value;
        return;
    }
    float jNu = 0.0;
    float alphaNu = 0.0;
    uint coefficientStatus =
        disk_grmhd_thermal_synchrotron_dexter_i_cgs_v1(
            input.plasma.x, input.plasma.y, input.plasma.z,
            input.plasma.w, input.spectral.x, jNu, alphaNu);
    if (coefficientStatus ==
            RTCovariantThermalCoefficientDomainExcludedV1) {
        value.header.w = RTCovariantThermalCoefficientDomainExcludedV1;
        outputs[gid] = value;
        return;
    }
    if (coefficientStatus != RTCovariantThermalCoefficientEvaluatedV1) {
        outputs[gid] = value;
        return;
    }
    float source = alphaNu > 0.0 ? jNu / alphaNu : 0.0;
    if (!isfinite(source) || source < 0.0) {
        outputs[gid] = value;
        return;
    }
    value.coefficients = float4(jNu, alphaNu, source, 0.0);
    value.header.w = 1u;
    outputs[gid] = value;
}
#endif

#if defined(BH_ENABLE_RT_COVARIANT_DENSE_OUTPUT_PROBE) && (BH_ENABLE_RT_COVARIANT_DENSE_OUTPUT_PROBE)
// Validation-only RT-COV-1b dense-output ABI.  The kernel generates the
// accepted DP5 endpoint itself, calls the exact production Hermite helper,
// and compares that state with a direct fractional DP5 integration.  It has
// no application buffer or pipeline ABI exposure.
constant uint RTCovariantDenseProbeInputV1Version = 1u;
constant uint RTCovariantDenseProbeInputV1ByteSize = 96u;
constant uint RTCovariantDenseProbeOutputV1Version = 1u;
constant uint RTCovariantDenseProbeOutputV1ByteSize = 224u;

struct RTCovariantDenseProbeInputV1 {
    uint4 header;       // version, byte size, deterministic row id, valid=1
    float4 position0;   // t0, r0, theta0, raw/unwrapped phi0
    float4 momentum0;   // pr0, ptheta0, spin a, accepted hGeom
    float4 ray;         // qT, qPhi, qObs, nuObs [Hz]
    float4 beta;        // beta_R, beta_phi, beta_z, null tolerance
    float4 sample;      // fractional affine f, reserved zeros
};

struct RTCovariantDenseProbeOutputV1 {
    uint4 header;       // version, byte size, row id, valid=1/failure=0
    uint4 status;       // reason, Hermite local, direct local, linear local
    float4 endpoint;    // full-step error, raw endpoint null, hGeom, f
    float4 hermiteX;    // t, r, theta, raw/unwrapped phi
    float4 hermitePNull;// pr, ptheta, BL null residual, KS null residual
    float4 directX;
    float4 directPNull;
    float4 linearX;
    float4 linearPNull;
    float4 hermiteLocal;// qFluid, g, nuEmit, beta^2
    float4 directLocal;
    float4 linearLocal;
    float4 stateError;  // |dr|, |dtheta|, wrapped |dphi|, |dpr|
    float4 localError;  // |dptheta|, |dqFluid|, |dg|, relative |dnuEmit|
};

static inline float rt_covariant_wrapped_angle_error_v1(float a,
                                                         float b) {
    return abs(atan2(sin(a - b), cos(a - b)));
}

static inline KerrState rt_covariant_linear_state_v1(
    thread const KerrState& state0,
    thread const KerrState& state1,
    float f)
{
    KerrState out;
    out.t = mix(state0.t, state1.t, f);
    out.r = mix(state0.r, state1.r, f);
    out.theta = mix(state0.theta, state1.theta, f);
    out.phi = mix(state0.phi, state1.phi, f);
    out.pr = mix(state0.pr, state1.pr, f);
    out.ptheta = mix(state0.ptheta, state1.ptheta, f);
    return out;
}

kernel void rtCovariantKerrDenseOutputProbeV1(
    device const RTCovariantDenseProbeInputV1* inputs [[buffer(0)]],
    device RTCovariantDenseProbeOutputV1* outputs [[buffer(1)]],
    uint gid [[thread_position_in_grid]])
{
    RTCovariantDenseProbeInputV1 input = inputs[gid];
    RTCovariantDenseProbeOutputV1 value;
    value.header = uint4(RTCovariantDenseProbeOutputV1Version,
                         RTCovariantDenseProbeOutputV1ByteSize,
                         input.header.z, 0u);
    value.status = uint4(1u, 0u, 0u, 0u);
    value.endpoint = float4(0.0);
    value.hermiteX = float4(0.0);
    value.hermitePNull = float4(0.0);
    value.directX = float4(0.0);
    value.directPNull = float4(0.0);
    value.linearX = float4(0.0);
    value.linearPNull = float4(0.0);
    value.hermiteLocal = float4(0.0);
    value.directLocal = float4(0.0);
    value.linearLocal = float4(0.0);
    value.stateError = float4(0.0);
    value.localError = float4(0.0);

    if (input.header.x != RTCovariantDenseProbeInputV1Version ||
        input.header.y != RTCovariantDenseProbeInputV1ByteSize ||
        input.header.w != 1u || !all(isfinite(input.position0)) ||
        !all(isfinite(input.momentum0)) || !all(isfinite(input.ray)) ||
        !all(isfinite(input.beta)) || !all(isfinite(input.sample)) ||
        any(input.sample.yzw != float3(0.0))) {
        outputs[gid] = value;
        return;
    }

    KerrState state0 = {
        input.position0.x, input.position0.y, input.position0.z,
        input.position0.w, input.momentum0.x, input.momentum0.y
    };
    float a = input.momentum0.z;
    float hGeom = input.momentum0.w;
    float f = input.sample.x;
    KerrRayConstants rayConstants = {
        input.ray.x, input.ray.y, input.ray.z, 1.0
    };
    if (!trace_kerr_state_finite(state0) || !(abs(a) < 1.0) ||
        !(hGeom > 0.0) || !(f > 0.0 && f < 1.0) ||
        !(rayConstants.qObs > 0.0) || !(input.ray.w > 0.0) ||
        !(input.beta.w > 0.0 && input.beta.w <= 1.0e-3)) {
        value.status.x = 2u;
        outputs[gid] = value;
        return;
    }

    KerrState state1;
    float endpointError = 0.0;
    float endpointRawNull = 0.0;
    kerr_dp45_trial(state0, hGeom, a, rayConstants, state1,
                    endpointError, endpointRawNull);
    KerrState direct;
    float directError = 0.0;
    float directRawNull = 0.0;
    kerr_dp45_trial(state0, f * hGeom, a, rayConstants, direct,
                    directError, directRawNull);
    KerrDeriv deriv0;
    KerrDeriv deriv1;
    float endpointRawNull0 = 0.0;
    float endpointRawNull1 = 0.0;
    kerr_rhs_hamiltonian(state0, a, rayConstants, deriv0, endpointRawNull0);
    kerr_rhs_hamiltonian(state1, a, rayConstants, deriv1, endpointRawNull1);
    KerrState hermite;
    bool denseValid = rt_covariant_kerr_hermite_state_v1(
        state0, state1, deriv0, deriv1, hGeom, f, hermite
    );
    KerrState linear = rt_covariant_linear_state_v1(state0, state1, f);
    if (!denseValid || !trace_kerr_state_finite(state1) ||
        !trace_kerr_state_finite(direct) || !trace_kerr_state_finite(linear) ||
        !isfinite(endpointError) || !isfinite(endpointRawNull) ||
        !isfinite(directError) || !isfinite(directRawNull) ||
        !isfinite(endpointRawNull0) || !isfinite(endpointRawNull1)) {
        value.status.x = 3u;
        outputs[gid] = value;
        return;
    }

    float3 betaCyl = input.beta.xyz;
    float4 qHermite = float4(rayConstants.qT, hermite.pr,
                             hermite.ptheta, rayConstants.qPhi);
    float4 qDirect = float4(rayConstants.qT, direct.pr,
                            direct.ptheta, rayConstants.qPhi);
    float4 qLinear = float4(rayConstants.qT, linear.pr,
                            linear.ptheta, rayConstants.qPhi);
    RTCovariantLocalStateV1 hLocal;
    RTCovariantLocalStateV1 dLocal;
    RTCovariantLocalStateV1 lLocal;
    bool hValid = rt_covariant_local_state_v1(
        hermite.r, hermite.theta, a, qHermite, betaCyl,
        rayConstants.qObs, input.ray.w, input.beta.w, hLocal
    );
    bool dValid = rt_covariant_local_state_v1(
        direct.r, direct.theta, a, qDirect, betaCyl,
        rayConstants.qObs, input.ray.w, input.beta.w, dLocal
    );
    bool lValid = rt_covariant_local_state_v1(
        linear.r, linear.theta, a, qLinear, betaCyl,
        rayConstants.qObs, input.ray.w, input.beta.w, lLocal
    );
    value.status = uint4(0u, hLocal.status, dLocal.status, lLocal.status);
    value.endpoint = float4(endpointError, endpointRawNull, hGeom, f);
    value.hermiteX = float4(hermite.t, hermite.r, hermite.theta,
                            hermite.phi);
    value.hermitePNull = float4(hermite.pr, hermite.ptheta,
                                hLocal.scaledQNullBL,
                                hLocal.scaledQNullKS);
    value.directX = float4(direct.t, direct.r, direct.theta, direct.phi);
    value.directPNull = float4(direct.pr, direct.ptheta,
                               dLocal.scaledQNullBL,
                               dLocal.scaledQNullKS);
    value.linearX = float4(linear.t, linear.r, linear.theta, linear.phi);
    value.linearPNull = float4(linear.pr, linear.ptheta,
                               lLocal.scaledQNullBL,
                               lLocal.scaledQNullKS);
    if (hValid) {
        value.hermiteLocal = float4(hLocal.qFluid, hLocal.g,
                                    hLocal.nuEmit, hLocal.beta2);
    }
    if (dValid) {
        value.directLocal = float4(dLocal.qFluid, dLocal.g,
                                   dLocal.nuEmit, dLocal.beta2);
    }
    if (lValid) {
        value.linearLocal = float4(lLocal.qFluid, lLocal.g,
                                   lLocal.nuEmit, lLocal.beta2);
    }
    value.stateError = float4(
        abs(hermite.r - direct.r),
        abs(hermite.theta - direct.theta),
        rt_covariant_wrapped_angle_error_v1(hermite.phi, direct.phi),
        abs(hermite.pr - direct.pr)
    );
    value.localError = float4(
        abs(hermite.ptheta - direct.ptheta),
        hValid && dValid ? abs(hLocal.qFluid - dLocal.qFluid) : INFINITY,
        hValid && dValid ? abs(hLocal.g - dLocal.g) : INFINITY,
        hValid && dValid
            ? abs(hLocal.nuEmit - dLocal.nuEmit) /
                max(abs(dLocal.nuEmit), 1.0e-30)
            : INFINITY
    );
    bool finite = all(isfinite(value.endpoint)) &&
        all(isfinite(value.hermiteX)) && all(isfinite(value.hermitePNull)) &&
        all(isfinite(value.directX)) && all(isfinite(value.directPNull)) &&
        all(isfinite(value.linearX)) && all(isfinite(value.linearPNull)) &&
        all(isfinite(value.hermiteLocal)) && all(isfinite(value.directLocal)) &&
        all(isfinite(value.linearLocal)) && all(isfinite(value.stateError)) &&
        all(isfinite(value.localError));
    if (!hValid || !dValid || !finite) {
        value.status.x = 4u;
        outputs[gid] = value;
        return;
    }
    value.header.w = 1u;
    outputs[gid] = value;
}

// Validation-only ABI for the exact strict production selector.  The input
// layout is V1-compatible: sample.y carries the embedded tolerance and
// sample.zw optionally carry {launch Carter Q, exact-launch-Q marker=1}.
// Captured production witnesses must use the marker; ordinary synthetic rows
// retain the historical local-state fallback.  No PackedParams, CollisionInfo,
// application buffer, or production pipeline ABI is changed.
constant uint RTCovariantDenseSelectorProbeOutputV1Version = 1u;
constant uint RTCovariantDenseSelectorProbeOutputV1ByteSize = 144u;

struct RTCovariantDenseSelectorProbeOutputV1 {
    uint4 header;       // version, byte size, row id, input accepted
    uint4 selection;    // failure, method, helper marker, selector valid
    uint4 replay;       // replay valid, selected local, replay local, bit equal
    float4 endpoint;    // full error, raw null, hGeom, f
    float4 methodNull;  // Hermite BL/KS, direct BL/KS
    float4 selectedPNull; // pr, ptheta, BL null, KS null
    float4 replayPNull;
    float4 diagnostics0; // direct error/raw null, correction, invariant allowance
    float4 diagnostics1; // Q drift, R drift, correction allowance, sign floor
};

static inline bool rt_covariant_kerr_state_bit_equal_v1(
    thread const KerrState& a,
    thread const KerrState& b)
{
    return as_type<uint>(a.t) == as_type<uint>(b.t) &&
           as_type<uint>(a.r) == as_type<uint>(b.r) &&
           as_type<uint>(a.theta) == as_type<uint>(b.theta) &&
           as_type<uint>(a.phi) == as_type<uint>(b.phi) &&
           as_type<uint>(a.pr) == as_type<uint>(b.pr) &&
           as_type<uint>(a.ptheta) == as_type<uint>(b.ptheta);
}

kernel void rtCovariantKerrDenseSelectorProbeV1(
    device const RTCovariantDenseProbeInputV1* inputs [[buffer(0)]],
    device RTCovariantDenseSelectorProbeOutputV1* outputs [[buffer(1)]],
    uint gid [[thread_position_in_grid]])
{
    RTCovariantDenseProbeInputV1 input = inputs[gid];
    RTCovariantDenseSelectorProbeOutputV1 value;
    value.header = uint4(
        RTCovariantDenseSelectorProbeOutputV1Version,
        RTCovariantDenseSelectorProbeOutputV1ByteSize,
        input.header.z, 0u
    );
    value.selection = uint4(
        RTCovariantSegmentFailureInput,
        RTCovariantDenseMethodHermite, 0u, 0u
    );
    value.replay = uint4(0u);
    value.endpoint = float4(0.0);
    value.methodNull = float4(INFINITY);
    value.selectedPNull = float4(INFINITY);
    value.replayPNull = float4(INFINITY);
    value.diagnostics0 = float4(0.0);
    value.diagnostics1 = float4(0.0);

    float embeddedTolerance = input.sample.y;
    if (input.header.x != RTCovariantDenseProbeInputV1Version ||
        input.header.y != RTCovariantDenseProbeInputV1ByteSize ||
        input.header.w != 1u || !all(isfinite(input.position0)) ||
        !all(isfinite(input.momentum0)) || !all(isfinite(input.ray)) ||
        !all(isfinite(input.beta)) || !all(isfinite(input.sample)) ||
        !((input.sample.w == 0.0 && input.sample.z == 0.0) ||
          (input.sample.w == 1.0 && isfinite(input.sample.z))) ||
        !(embeddedTolerance > 0.0) ||
        !isfinite(embeddedTolerance)) {
        outputs[gid] = value;
        return;
    }

    KerrState state0 = {
        input.position0.x, input.position0.y, input.position0.z,
        input.position0.w, input.momentum0.x, input.momentum0.y
    };
    float a = input.momentum0.z;
    float hGeom = input.momentum0.w;
    float f = input.sample.x;
    KerrRayConstants rayConstants = {
        input.ray.x, input.ray.y, input.ray.z, 1.0
    };
    if (!trace_kerr_state_finite(state0) || !(abs(a) < 1.0) ||
        !(hGeom > 0.0) || !(f > 0.0 && f < 1.0) ||
        !(rayConstants.qObs > 0.0) || !(input.ray.w > 0.0) ||
        !(input.beta.w > 0.0 && input.beta.w <= 1.0e-3)) {
        outputs[gid] = value;
        return;
    }
    value.header.w = 1u;

    KerrState state1;
    float endpointError = 0.0;
    float endpointRawNull = 0.0;
    kerr_dp45_trial(
        state0, hGeom, a, rayConstants,
        state1, endpointError, endpointRawNull
    );
    KerrDeriv deriv0;
    KerrDeriv deriv1;
    float endpointRawNull0 = 0.0;
    float endpointRawNull1 = 0.0;
    kerr_rhs_hamiltonian(
        state0, a, rayConstants, deriv0, endpointRawNull0
    );
    kerr_rhs_hamiltonian(
        state1, a, rayConstants, deriv1, endpointRawNull1
    );
    if (!trace_kerr_state_finite(state1) ||
        !isfinite(endpointError) || !isfinite(endpointRawNull) ||
        !isfinite(endpointRawNull0) || !isfinite(endpointRawNull1)) {
        value.selection.x = RTCovariantSegmentFailureEndpointRHS;
        outputs[gid] = value;
        return;
    }

    float launchQ = input.sample.w == 1.0
        ? input.sample.z
        : trace_kerr_carter_q(state0, a, rayConstants);
    KerrState selected;
    uint selectedMethod = RTCovariantDenseMethodHermite;
    uint selectionFailure = RTCovariantSegmentFailureNone;
    float4 selectionDetails = float4(0.0);
    RTCovariantDenseCandidateDiagnosticsV1 diagnostics;
    uint executionMarker = 0u;
    bool selectionValid = rt_covariant_kerr_select_dense_state_v1(
        state0, state1, deriv0, deriv1, hGeom, f, a,
        rayConstants, launchQ, embeddedTolerance, input.beta.w,
        input.ray.w, selected, selectedMethod, selectionFailure,
        selectionDetails, diagnostics, executionMarker
    );
    value.selection = uint4(
        selectionFailure, selectedMethod, executionMarker,
        selectionValid ? 1u : 0u
    );
    value.endpoint = float4(endpointError, endpointRawNull, hGeom, f);
    value.diagnostics0 = float4(
        diagnostics.directEmbeddedError, diagnostics.directRawNull,
        diagnostics.separatedCorrection,
        diagnostics.invariantRelativeAllowance
    );
    value.diagnostics1 = float4(
        diagnostics.qInvariantRelativeDrift,
        diagnostics.radialPotentialRelativeDrift,
        diagnostics.correctionRelativeAllowance,
        diagnostics.turningSignRelativeFloor
    );

    KerrState hermite;
    KerrState direct;
    RTCovariantDenseCandidateDiagnosticsV1 methodDiagnostics;
    bool hermiteStateValid = rt_covariant_kerr_dense_candidate_v1(
        state0, state1, deriv0, deriv1, hGeom, f, a,
        rayConstants, launchQ, RTCovariantDenseMethodHermite,
        embeddedTolerance, hermite, methodDiagnostics
    );
    RTCovariantLocalStateV1 hermiteLocal;
    bool hermiteLocalValid = false;
    if (hermiteStateValid) {
        float4 qHermite = float4(
            rayConstants.qT, hermite.pr, hermite.ptheta,
            rayConstants.qPhi
        );
        hermiteLocalValid = rt_covariant_local_state_v1(
            hermite.r, hermite.theta, a, qHermite, float3(0.0),
            rayConstants.qObs, input.ray.w, input.beta.w, hermiteLocal
        );
        RTCovariantKSMetricV1 hermiteMetric =
            rt_covariant_ks_metric_v1(hermite.r, hermite.theta, a);
        float4 hermiteQKS;
        float hermiteNullBL = INFINITY;
        float hermiteNullKS = INFINITY;
        bool hermiteNullFinite = rt_covariant_null_residuals_v1(
            hermite.r, hermite.theta, a, qHermite, hermiteMetric,
            hermiteQKS, hermiteNullBL, hermiteNullKS
        );
        value.methodNull.xy = hermiteNullFinite
            ? float2(hermiteNullBL, hermiteNullKS)
            : float2(INFINITY);
    }
    bool directStateValid = rt_covariant_kerr_dense_candidate_v1(
        state0, state1, deriv0, deriv1, hGeom, f, a,
        rayConstants, launchQ, RTCovariantDenseMethodFractionalDP5,
        embeddedTolerance, direct, methodDiagnostics
    );
    RTCovariantLocalStateV1 directLocal;
    bool directLocalValid = false;
    if (directStateValid) {
        float4 qDirect = float4(
            rayConstants.qT, direct.pr, direct.ptheta, rayConstants.qPhi
        );
        directLocalValid = rt_covariant_local_state_v1(
            direct.r, direct.theta, a, qDirect, float3(0.0),
            rayConstants.qObs, input.ray.w, input.beta.w, directLocal
        );
        RTCovariantKSMetricV1 directMetric =
            rt_covariant_ks_metric_v1(direct.r, direct.theta, a);
        float4 directQKS;
        float directNullBL = INFINITY;
        float directNullKS = INFINITY;
        bool directNullFinite = rt_covariant_null_residuals_v1(
            direct.r, direct.theta, a, qDirect, directMetric,
            directQKS, directNullBL, directNullKS
        );
        value.methodNull.zw = directNullFinite
            ? float2(directNullBL, directNullKS)
            : float2(INFINITY);
    }

#if defined(BH_ENABLE_RT_COVARIANT_DENSE_CARTER_DIAGNOSTIC) && \
    (BH_ENABLE_RT_COVARIANT_DENSE_CARTER_DIAGNOSTIC)
    // Validation-only replay for an unresolved strict selector row.  The
    // production selector above has already attempted the same method under
    // its normal gates; this block only exposes the candidate diagnostics and
    // can neither change selection nor make an invalid row committable.
    if (!selectionValid) {
        KerrState carterState;
        RTCovariantDenseCandidateDiagnosticsV1 carterDiagnostics;
        bool carterStateValid = rt_covariant_kerr_dense_candidate_v1(
            state0, state1, deriv0, deriv1, hGeom, f, a,
            rayConstants, launchQ, RTCovariantDenseMethodCarterSeparated,
            embeddedTolerance, carterState, carterDiagnostics
        );
        bool carterLocalValid = false;
        RTCovariantLocalStateV1 carterLocal;
        float carterNullBL = INFINITY;
        float carterNullKS = INFINITY;
        if (carterStateValid) {
            float4 qCarter = float4(
                rayConstants.qT, carterState.pr, carterState.ptheta,
                rayConstants.qPhi
            );
            carterLocalValid = rt_covariant_local_state_v1(
                carterState.r, carterState.theta, a, qCarter,
                float3(0.0), rayConstants.qObs, input.ray.w,
                input.beta.w, carterLocal
            );
            RTCovariantKSMetricV1 carterMetric =
                rt_covariant_ks_metric_v1(
                    carterState.r, carterState.theta, a
                );
            float4 carterQKS;
            bool carterNullFinite = rt_covariant_null_residuals_v1(
                carterState.r, carterState.theta, a, qCarter,
                carterMetric, carterQKS, carterNullBL, carterNullKS
            );
            if (!carterNullFinite) {
                carterNullBL = INFINITY;
                carterNullKS = INFINITY;
            }
            value.selectedPNull = float4(
                carterState.pr, carterState.ptheta,
                carterNullBL, carterNullKS
            );
        }
        value.replay = uint4(
            carterStateValid ? 1u : 0u,
            carterLocalValid ? carterLocal.status : 0xffffffffu,
            RTCovariantDenseMethodCarterSeparated,
            carterLocalValid ? 1u : 0u
        );
        value.diagnostics0 = float4(
            carterDiagnostics.directEmbeddedError,
            carterDiagnostics.directRawNull,
            carterDiagnostics.separatedCorrection,
            carterDiagnostics.invariantRelativeAllowance
        );
        value.diagnostics1 = float4(
            carterDiagnostics.qInvariantRelativeDrift,
            carterDiagnostics.radialPotentialRelativeDrift,
            carterDiagnostics.correctionRelativeAllowance,
            carterDiagnostics.turningSignRelativeFloor
        );
    }
#endif

    if (!selectionValid) {
        outputs[gid] = value;
        return;
    }
    float4 qSelected = float4(
        rayConstants.qT, selected.pr, selected.ptheta, rayConstants.qPhi
    );
    RTCovariantLocalStateV1 selectedLocal;
    bool selectedLocalValid = rt_covariant_local_state_v1(
        selected.r, selected.theta, a, qSelected, float3(0.0),
        rayConstants.qObs, input.ray.w, input.beta.w, selectedLocal
    );
    value.selectedPNull = float4(
        selected.pr, selected.ptheta,
        selectedLocal.scaledQNullBL, selectedLocal.scaledQNullKS
    );

    KerrState replayState;
    RTCovariantDenseCandidateDiagnosticsV1 replayDiagnostics;
    bool replayCandidateValid = rt_covariant_kerr_dense_candidate_v1(
        state0, state1, deriv0, deriv1, hGeom, f, a,
        rayConstants, launchQ, selectedMethod, embeddedTolerance,
        replayState, replayDiagnostics
    );
    RTCovariantLocalStateV1 replayLocal;
    bool replayLocalValid = false;
    if (replayCandidateValid) {
        float4 qReplay = float4(
            rayConstants.qT, replayState.pr, replayState.ptheta,
            rayConstants.qPhi
        );
        replayLocalValid = rt_covariant_local_state_v1(
            replayState.r, replayState.theta, a, qReplay, float3(0.0),
            rayConstants.qObs, input.ray.w, input.beta.w,
            replayLocal
        );
        value.replayPNull = float4(
            replayState.pr, replayState.ptheta,
            replayLocal.scaledQNullBL, replayLocal.scaledQNullKS
        );
    }
    bool bitEqual = replayCandidateValid &&
        rt_covariant_kerr_state_bit_equal_v1(selected, replayState);
    value.replay = uint4(
        replayCandidateValid ? 1u : 0u,
        selectedLocal.status,
        replayCandidateValid ? replayLocal.status : 0xffffffffu,
        bitEqual ? 1u : 0u
    );
    if (!selectedLocalValid || !replayLocalValid ||
        !hermiteStateValid || !directStateValid) {
        // Telemetry flags above retain which branch failed.  Selection itself
        // remains the authoritative strict result.
    }
    outputs[gid] = value;
}
#endif

#if defined(BH_ENABLE_GRMHD_NATIVE_RUNTIME_PROBE) && (BH_ENABLE_GRMHD_NATIVE_RUNTIME_PROBE)
struct GRMHDNativeRuntimeProbeInputV1 {
    float4 query; // {r_M, theta, phi_BL, reserved}
};

struct GRMHDNativeRuntimeProbeOutputV2 {
    uint4 header;    // {version=2, status, query index, valid marker}
    float4 scalars;  // {rho, Theta_e, x1, x2}
    float4 beta;     // {beta_R, beta_phi, beta_z, b_mu b^mu}
    float4 b;        // {b_R, b_phi, b_z, reserved}
    float4 residual; // {|u.u+1|, |u.b|, b-frame relative, reserved}
    float4 uKS;      // authoritative post-closure spherical-KS u^mu
    float4 bKS;      // authoritative post-closure spherical-KS b^mu
    float4 primitive0; // interpolated {RHO, UU, U1, U2}
    float4 primitive1; // interpolated {U3, B1, B2, B3}
    // Each transport tuple is {q.u, g, invariant sin(pitch), sqrt(b.b)}.
    // Directions are future-directed in the local KS frame; q=-k.
    float4 transportRadial;
    float4 transportTangential;
    float4 transportPolar;
    float4 transportNearB;
};

static inline bool grmhd_native_runtime_probe_transport_v2(
    float r,
    float theta,
    float a,
    RTCovariantKSMetricV1 metric,
    float4 futureNullKS,
    thread const GRMHDNativeClosedSampleV1& sample,
    thread float4& transport)
{
    transport = float4(0.0);
    float4 qKS = -rt_covariant_ks_lower_v1(metric, futureNullKS);
    float4 qBL = float4(
        qKS.x,
        qKS.y + (2.0 * r / metric.delta) * qKS.x
              + (a / metric.delta) * qKS.w,
        qKS.z,
        qKS.w
    );
    RTCovariantLocalStateV1 local;
    bool localValid = rt_covariant_local_state_v1(
        r, theta, a, qBL, sample.betaCyl,
        1.0, 1.0, 3.0e-4, local
    );
    bool bindingValid = localValid &&
        rt_covariant_bind_native_four_velocity_v1(
            local, sample, 1.0, 1.0
        );
    float sinPitch = 0.0;
    float bMagnitude = 0.0;
    bool pitchValid = bindingValid &&
        rt_covariant_native_invariant_pitch_v1(
            local, sample, sinPitch, bMagnitude
        );
    if (!pitchValid) return false;
    transport = float4(local.qFluid, local.g, sinPitch, bMagnitude);
    return all(isfinite(transport));
}

static inline float4 grmhd_native_runtime_probe_rest_perpendicular_v2(
    RTCovariantKSMetricV1 metric,
    float4 candidate,
    float4 uKS,
    float4 bHat,
    thread float& normSquared)
{
    // Project a deterministic Eulerian spatial candidate into the fluid rest
    // space, then remove its component parallel to the comoving magnetic
    // direction.  The result is orthogonal to both u and b.
    float4 perpendicular = candidate
        + rt_covariant_ks_dot_v1(metric, candidate, uKS) * uKS;
    perpendicular -= rt_covariant_ks_dot_v1(
        metric, perpendicular, bHat
    ) * bHat;
    normSquared = rt_covariant_ks_dot_v1(
        metric, perpendicular, perpendicular
    );
    return perpendicular;
}

kernel void grmhdNativeRuntimeProbeV2(
    constant GRMHDNativeGridV1& N [[buffer(0)]],
    device const GRMHDNativeRuntimeProbeInputV1* inputs [[buffer(1)]],
    device GRMHDNativeRuntimeProbeOutputV2* outputs [[buffer(2)]],
    texture3d<float, access::sample> diskVol0Tex [[texture(0)]],
    texture3d<float, access::sample> diskVol1Tex [[texture(1)]],
    uint gid [[thread_position_in_grid]])
{
    GRMHDNativeRuntimeProbeOutputV2 value;
    value.header = uint4(2u, GRMHDNativeSampleInvalid, gid, 0u);
    value.scalars = float4(0.0);
    value.beta = float4(0.0);
    value.b = float4(0.0);
    value.residual = float4(0.0);
    value.uKS = float4(0.0);
    value.bKS = float4(0.0);
    value.primitive0 = float4(0.0);
    value.primitive1 = float4(0.0);
    value.transportRadial = float4(0.0);
    value.transportTangential = float4(0.0);
    value.transportPolar = float4(0.0);
    value.transportNearB = float4(0.0);
    GRMHDNativeClosedSampleV1 sample;
    uint status = rt_covariant_native_harm_sample_v1(
        inputs[gid].query.x,
        inputs[gid].query.y,
        inputs[gid].query.z,
        N,
        diskVol0Tex,
        diskVol1Tex,
        sample
    );
    value.header.y = status;
    if (status == GRMHDNativeSampleValid) {
        float r = inputs[gid].query.x;
        float theta = inputs[gid].query.y;
        RTCovariantKSMetricV1 metric = rt_covariant_ks_metric_v1(
            r, theta, N.gridStart.w
        );
        float lapse = rsqrt(1.0 + metric.f);
        float4 normal = float4(
            1.0 / lapse, -lapse * metric.f, 0.0, 0.0
        );
        float4 eR = float4(0.0, rsqrt(metric.grr), 0.0, 0.0);
        float4 eTheta = float4(
            0.0, 0.0, rsqrt(metric.gthetatheta), 0.0
        );
        float phiNorm2 = metric.gphiphi
            - metric.grphi * metric.grphi / metric.grr;
        if (!(phiNorm2 > 0.0) || !(sample.bSquared > 0.0)) {
            value.header.y = GRMHDNativeSampleInvalid;
            outputs[gid] = value;
            return;
        }
        float phiNorm = sqrt(phiNorm2);
        float4 ePhi = float4(
            0.0,
            -(metric.grphi / metric.grr) / phiNorm,
            0.0,
            1.0 / phiNorm
        );

        float bMagnitude = sqrt(sample.bSquared);
        float4 bHat = sample.bKS / bMagnitude;
        float normR = 0.0, normTheta = 0.0, normPhi = 0.0;
        float4 perpendicularR =
            grmhd_native_runtime_probe_rest_perpendicular_v2(
                metric, eR, sample.uKS, bHat, normR
            );
        float4 perpendicularTheta =
            grmhd_native_runtime_probe_rest_perpendicular_v2(
                metric, eTheta, sample.uKS, bHat, normTheta
            );
        float4 perpendicularPhi =
            grmhd_native_runtime_probe_rest_perpendicular_v2(
                metric, ePhi, sample.uKS, bHat, normPhi
            );
        float perpendicularNorm = normR;
        float4 perpendicular = perpendicularR;
        if (normTheta > perpendicularNorm) {
            perpendicularNorm = normTheta;
            perpendicular = perpendicularTheta;
        }
        if (normPhi > perpendicularNorm) {
            perpendicularNorm = normPhi;
            perpendicular = perpendicularPhi;
        }
        if (!(perpendicularNorm > 1.0e-8) ||
            !isfinite(perpendicularNorm)) {
            value.header.y = GRMHDNativeSampleInvalid;
            outputs[gid] = value;
            return;
        }
        perpendicular *= rsqrt(perpendicularNorm);
        // sin(angle)=1/4 remains a deliberately near-aligned stress case,
        // while avoiding the 1/sin(angle) condition-number blow-up of an
        // almost exactly parallel binary32 pitch reconstruction.
        constexpr float nearBSin = 0.25;
        float nearBCos = sqrt(1.0 - nearBSin * nearBSin);
        float4 nearBDirection = nearBCos * bHat
            + nearBSin * perpendicular;
        float4 nearBNull = sample.uKS + nearBDirection;

        bool radialValid = grmhd_native_runtime_probe_transport_v2(
            r, theta, N.gridStart.w, metric, normal + eR,
            sample, value.transportRadial
        );
        bool tangentialValid = grmhd_native_runtime_probe_transport_v2(
            r, theta, N.gridStart.w, metric, normal + ePhi,
            sample, value.transportTangential
        );
        bool polarValid = grmhd_native_runtime_probe_transport_v2(
            r, theta, N.gridStart.w, metric, normal + eTheta,
            sample, value.transportPolar
        );
        bool nearBValid = grmhd_native_runtime_probe_transport_v2(
            r, theta, N.gridStart.w, metric, nearBNull,
            sample, value.transportNearB
        );
        if (!radialValid || !tangentialValid || !polarValid || !nearBValid) {
            value.header.y = GRMHDNativeSampleInvalid;
            outputs[gid] = value;
            return;
        }
        value.header.w = 1u;
        value.scalars = float4(
            sample.rhoCode, sample.thetae,
            sample.nativeX12.x, sample.nativeX12.y
        );
        value.beta = float4(sample.betaCyl, sample.bSquared);
        value.b = float4(sample.bCyl, 0.0);
        value.residual = float4(
            sample.uNormResidual,
            sample.uDotBResidual,
            sample.bFrameResidual,
            0.0
        );
        value.uKS = sample.uKS;
        value.bKS = sample.bKS;
        value.primitive0 = sample.primitive0;
        value.primitive1 = sample.primitive1;
    }
    outputs[gid] = value;
}
#endif

#if defined(BH_ENABLE_KS_COORDINATE_BRIDGE_PROBE) && \
    (BH_ENABLE_KS_COORDINATE_BRIDGE_PROBE)
// Validation-only fixed ABI for KS-GEO-3.  This kernel is absent unless the
// opt-in macro is supplied and is not referenced by production dispatch.
constant uint KerrKSCoordinateBridgeMarkerV1 = 0x4b534342u; // "KSCB"
constant uint KerrKSCoordinateBridgeVersionV1 = 1u;
constant uint KerrKSCoordinateBridgeSourceBLV1 = 1u << 0;

enum KerrKSCoordinateBridgeStatusV1 : uint {
    KerrKSCoordinateBridgeValidV1 = 0u,
    KerrKSCoordinateBridgeInvalidHeaderV1 = 1u,
    KerrKSCoordinateBridgeInvalidInputV1 = 2u,
    KerrKSCoordinateBridgeInvalidBLToSphericalV1 = 3u,
    KerrKSCoordinateBridgeInvalidSphericalToCartesianV1 = 4u,
    KerrKSCoordinateBridgeInvalidCartesianToSphericalV1 = 5u,
    KerrKSCoordinateBridgeInvalidSphericalToBLV1 = 6u,
    KerrKSCoordinateBridgeInvalidInvariantV1 = 7u,
    KerrKSCoordinateBridgeInvalidBLConditioningV1 = 8u,
};

struct KerrKSCoordinateBridgeInputV1 {
    uint4 header;       // marker, version, row index, flags
    float4 sourceX;     // BL or spherical ingoing KS according to flags
    float4 sourceP;     // canonical covector in that source chart
    float4 sourceDX;    // contravariant coordinate differential
    float4 parameters;  // a, M, validation tolerance, reserved
    float4 reserved0;
    float4 reserved1;
    float4 reserved2;
};

// Exactly 320 bytes: two uint4 records followed by eighteen float4 records.
struct KerrKSCoordinateBridgeOutputV1 {
    uint4 header;       // marker, version, row index, input flags
    uint4 status;       // status, completed-stage mask, source chart, finite
    float4 sourceX;
    float4 sourceP;
    float4 sourceDX;
    float4 sphericalX;
    float4 sphericalP;
    float4 sphericalDX;
    float4 cartesianX;
    float4 cartesianP;
    float4 cartesianDX;
    float4 roundtripX;
    float4 roundtripP;
    float4 roundtripDX;
    float4 shifts;       // F, G, F', G'
    float4 hamiltonians; // source 2H, spherical 2H, Cartesian 2H, source term scale
    float4 contractions; // source p.dx, spherical p.dx, Cartesian p.dx, spread
    float4 identities;   // source pT, Cartesian pT, source pPhi, x py-y px
    float4 geometry;     // recovered r, f=2Mr/Sigma, theta, rho^2
    float4 residuals;    // X roundtrip, P roundtrip, dX roundtrip, 2H spread
};

static inline KerrKSCoordinateBridgeOutputV1
kerr_ks_coordinate_bridge_empty_v1(uint gid) {
    KerrKSCoordinateBridgeOutputV1 out;
    out.header = uint4(KerrKSCoordinateBridgeMarkerV1,
                       KerrKSCoordinateBridgeVersionV1, gid, 0u);
    out.status = uint4(KerrKSCoordinateBridgeInvalidHeaderV1, 0u, 0u, 0u);
    out.sourceX = float4(0.0);
    out.sourceP = float4(0.0);
    out.sourceDX = float4(0.0);
    out.sphericalX = float4(0.0);
    out.sphericalP = float4(0.0);
    out.sphericalDX = float4(0.0);
    out.cartesianX = float4(0.0);
    out.cartesianP = float4(0.0);
    out.cartesianDX = float4(0.0);
    out.roundtripX = float4(0.0);
    out.roundtripP = float4(0.0);
    out.roundtripDX = float4(0.0);
    out.shifts = float4(0.0);
    out.hamiltonians = float4(0.0);
    out.contractions = float4(0.0);
    out.identities = float4(0.0);
    out.geometry = float4(0.0);
    out.residuals = float4(0.0);
    return out;
}

static inline float kerr_ks_coordinate_bridge_angle_delta_v1(float x,
                                                               float y) {
    return atan2(sin(x - y), cos(x - y));
}

static inline float kerr_ks_coordinate_bridge_scaled_max_v1(float4 x,
                                                             float4 y,
                                                             bool angleW) {
    float4 difference = abs(x - y);
    if (angleW) difference.w = abs(
        kerr_ks_coordinate_bridge_angle_delta_v1(x.w, y.w)
    );
    float4 scale = max(max(abs(x), abs(y)), float4(1.0));
    return max(max(difference.x / scale.x, difference.y / scale.y),
               max(difference.z / scale.z, difference.w / scale.w));
}

static inline bool kerr_ks_coordinate_bridge_spherical_two_h_v1(
    KerrKSSphericalState state,
    float a,
    float mass,
    thread float& twoH,
    thread float& termScale) {
    float r = state.X.y;
    float theta = state.X.z;
    float s = sin(theta);
    float c = cos(theta);
    float sigma = fma(a * a, c * c, r * r);
    float delta = fma(r, r - 2.0 * mass, a * a);
    if (!(r > 0.0) || !(sigma > 0.0) || !(s != 0.0) ||
        !isfinite(delta) || !kerr_ks_finite_state(state)) return false;
    float f = 2.0 * mass * r / sigma;
    float pT = state.P.x, pR = state.P.y;
    float pTheta = state.P.z, pPhi = state.P.w;
    float terms[6] = {
        -(1.0 + f) * pT * pT,
        2.0 * f * pT * pR,
        (delta / sigma) * pR * pR,
        2.0 * (a / sigma) * pR * pPhi,
        (1.0 / sigma) * pTheta * pTheta,
        (1.0 / (sigma * s * s)) * pPhi * pPhi,
    };
    twoH = 0.0;
    termScale = 0.0;
    for (uint i = 0u; i < 6u; ++i) {
        if (!isfinite(terms[i])) return false;
        twoH += terms[i];
        termScale += abs(terms[i]);
    }
    termScale = max(termScale, 1.0);
    return isfinite(twoH) && isfinite(termScale);
}

static inline bool kerr_ks_coordinate_bridge_bl_two_h_v1(
    KerrKSSphericalState state,
    float a,
    float mass,
    thread float& twoH,
    thread float& termScale) {
    KerrKSBLShift shift;
    if (!kerr_ks_bl_shift(state.X.y, a, mass, shift) ||
        !kerr_ks_finite_state(state)) return false;
    float r = state.X.y;
    float theta = state.X.z;
    float s = sin(theta), c = cos(theta);
    if (!(s != 0.0) || !isfinite(s) || !isfinite(c)) return false;
    float sigma = fma(a * a, c * c, r * r);
    float root = sqrt(kerr_compensated_product_sum(mass, mass, -a, a));
    float delta = (r - (mass + root)) * (r - (mass - root));
    float radialAzimuthScale = r * r + a * a;
    float A = radialAzimuthScale * radialAzimuthScale -
              a * a * delta * s * s;
    if (!(sigma > 0.0) || !(delta > 0.0) || !isfinite(A)) return false;
    float denominator = sigma * delta;
    float pT = state.P.x, pR = state.P.y;
    float pTheta = state.P.z, pPhi = state.P.w;
    float terms[5] = {
        (-A / denominator) * pT * pT,
        2.0 * (-2.0 * mass * a * r / denominator) * pT * pPhi,
        (delta / sigma) * pR * pR,
        (1.0 / sigma) * pTheta * pTheta,
        ((delta - a * a * s * s) /
         (denominator * s * s)) * pPhi * pPhi,
    };
    twoH = 0.0;
    termScale = 0.0;
    for (uint i = 0u; i < 5u; ++i) {
        if (!isfinite(terms[i])) return false;
        twoH += terms[i];
        termScale += abs(terms[i]);
    }
    termScale = max(termScale, 1.0);
    return isfinite(twoH) && isfinite(termScale);
}

kernel void kerrKSCoordinateBridgeProbeV1(
    device const KerrKSCoordinateBridgeInputV1* inputs [[buffer(0)]],
    device KerrKSCoordinateBridgeOutputV1* outputs [[buffer(1)]],
    constant uint& count [[buffer(2)]],
    uint gid [[thread_position_in_grid]]) {
    if (gid >= count) return;
    KerrKSCoordinateBridgeOutputV1 out =
        kerr_ks_coordinate_bridge_empty_v1(gid);
    KerrKSCoordinateBridgeInputV1 input = inputs[gid];
    out.header.w = input.header.w;
    if (input.header.x != KerrKSCoordinateBridgeMarkerV1 ||
        input.header.y != KerrKSCoordinateBridgeVersionV1 ||
        input.header.z != gid ||
        (input.header.w & ~KerrKSCoordinateBridgeSourceBLV1) != 0u) {
        outputs[gid] = out;
        return;
    }

    float a = input.parameters.x;
    float mass = input.parameters.y;
    float tolerance = input.parameters.z;
    bool sourceBL =
        (input.header.w & KerrKSCoordinateBridgeSourceBLV1) != 0u;
    out.status = uint4(KerrKSCoordinateBridgeInvalidInputV1, 0u,
                       sourceBL ? 1u : 0u, 0u);
    if (!(mass > 0.0) || !isfinite(mass) || !isfinite(a) ||
        abs(a) > mass || !(tolerance > 0.0 && tolerance <= 0.125) ||
        !isfinite(tolerance) || !all(isfinite(input.sourceX)) ||
        !all(isfinite(input.sourceP)) || !all(isfinite(input.sourceDX)) ||
        input.parameters.w != 0.0 || !all(isfinite(input.parameters)) ||
        any(input.reserved0 != float4(0.0)) ||
        any(input.reserved1 != float4(0.0)) ||
        any(input.reserved2 != float4(0.0)) ||
        !all(isfinite(input.reserved0)) || !all(isfinite(input.reserved1)) ||
        !all(isfinite(input.reserved2))) {
        outputs[gid] = out;
        return;
    }

    KerrKSSphericalState source;
    source.X = input.sourceX;
    source.P = input.sourceP;
    KerrKSChartDifferential sourceDifferential;
    sourceDifferential.dX = input.sourceDX;
    out.sourceX = source.X;
    out.sourceP = source.P;
    out.sourceDX = sourceDifferential.dX;

    KerrKSSphericalState spherical = source;
    KerrKSChartDifferential sphericalDifferential = sourceDifferential;
    KerrKSBLShift shift;
    shift.timeShift = 0.0;
    shift.phiShift = 0.0;
    shift.timeRadialDerivative = 0.0;
    shift.phiRadialDerivative = 0.0;
    if (sourceBL) {
        if (!kerr_ks_bl_shift(source.X.y, a, mass, shift)) {
            out.status.x = KerrKSCoordinateBridgeInvalidBLToSphericalV1;
            outputs[gid] = out;
            return;
        }
        float blConditionNumber = 0.0;
        float blEstimatedRoundoff = 0.0;
        if (!kerr_ks_bl_bridge_conditioning(
                source, sourceDifferential, shift, a, mass, blConditionNumber,
                blEstimatedRoundoff)) {
            out.status.x = KerrKSCoordinateBridgeInvalidBLConditioningV1;
            outputs[gid] = out;
            return;
        }
        if (!kerr_ks_bl_to_spherical(
                source, sourceDifferential, a, mass, spherical,
                sphericalDifferential, shift)) {
            out.status.x = KerrKSCoordinateBridgeInvalidBLToSphericalV1;
            outputs[gid] = out;
            return;
        }
    }
    out.status.y |= 1u << 0;
    out.sphericalX = spherical.X;
    out.sphericalP = spherical.P;
    out.sphericalDX = sphericalDifferential.dX;
    out.shifts = float4(shift.timeShift, shift.phiShift,
                        shift.timeRadialDerivative,
                        shift.phiRadialDerivative);

    KerrKSCartState cartesian;
    KerrKSChartDifferential cartesianDifferential;
    KerrKSSpatialChart forwardChart;
    if (!kerr_ks_spherical_to_cartesian(
            spherical, sphericalDifferential, a, mass, cartesian,
            cartesianDifferential, forwardChart)) {
        out.status.x = KerrKSCoordinateBridgeInvalidSphericalToCartesianV1;
        outputs[gid] = out;
        return;
    }
    out.status.y |= 1u << 1;
    out.cartesianX = cartesian.X;
    out.cartesianP = cartesian.P;
    out.cartesianDX = cartesianDifferential.dX;

    KerrKSSphericalState roundSpherical;
    KerrKSChartDifferential roundSphericalDifferential;
    KerrKSSpatialChart reverseChart;
    if (!kerr_ks_cartesian_to_spherical(
            cartesian, cartesianDifferential, a, mass, roundSpherical,
            roundSphericalDifferential, reverseChart)) {
        out.status.x = KerrKSCoordinateBridgeInvalidCartesianToSphericalV1;
        outputs[gid] = out;
        return;
    }
    out.status.y |= 1u << 2;

    KerrKSSphericalState roundtrip = roundSpherical;
    KerrKSChartDifferential roundtripDifferential =
        roundSphericalDifferential;
    if (sourceBL) {
        KerrKSBLShift inverseShift;
        if (!kerr_ks_spherical_to_bl(
                roundSpherical, roundSphericalDifferential, a, mass,
                roundtrip, roundtripDifferential, inverseShift)) {
            out.status.x = KerrKSCoordinateBridgeInvalidSphericalToBLV1;
            outputs[gid] = out;
            return;
        }
    }
    out.status.y |= 1u << 3;
    out.roundtripX = roundtrip.X;
    out.roundtripP = roundtrip.P;
    out.roundtripDX = roundtripDifferential.dX;

    KerrKSCartGeometry cartGeometry;
    if (!kerr_ks_cartesian_geometry(cartesian.X.yzw, a, mass,
                                    cartGeometry)) {
        out.status.x = KerrKSCoordinateBridgeInvalidInvariantV1;
        outputs[gid] = out;
        return;
    }
    float sourceTwoH = 0.0, sourceScale = 0.0;
    bool sourceHValid = sourceBL
        ? kerr_ks_coordinate_bridge_bl_two_h_v1(
            source, a, mass, sourceTwoH, sourceScale)
        : kerr_ks_coordinate_bridge_spherical_two_h_v1(
            source, a, mass, sourceTwoH, sourceScale);
    float sphericalTwoH = 0.0, sphericalScale = 0.0;
    bool sphericalHValid = kerr_ks_coordinate_bridge_spherical_two_h_v1(
        spherical, a, mass, sphericalTwoH, sphericalScale
    );
    float cartesianTwoH = kerr_ks_cartesian_two_hamiltonian(
        cartesian, cartGeometry
    );
    if (!sourceHValid || !sphericalHValid || !isfinite(cartesianTwoH)) {
        out.status.x = KerrKSCoordinateBridgeInvalidInvariantV1;
        outputs[gid] = out;
        return;
    }

    float sourceContraction = dot(source.P, sourceDifferential.dX);
    float sphericalContraction = dot(spherical.P,
                                     sphericalDifferential.dX);
    float cartesianContraction = dot(cartesian.P,
                                     cartesianDifferential.dX);
    float contractionScale = max(
        max(abs(sourceContraction), abs(sphericalContraction)),
        max(abs(cartesianContraction), 1.0)
    );
    float contractionSpread = max(
        abs(sourceContraction - sphericalContraction),
        abs(sourceContraction - cartesianContraction)
    ) / contractionScale;
    float pPhiCartesian = fma(cartesian.X.y, cartesian.P.z,
                              -cartesian.X.z * cartesian.P.y);
    float pIdentityScale = max(max(abs(source.P.x), abs(source.P.w)), 1.0);
    float identityResidual = max(abs(source.P.x - cartesian.P.x),
                                 abs(source.P.w - pPhiCartesian)) /
                             pIdentityScale;
    float xResidual = kerr_ks_coordinate_bridge_scaled_max_v1(
        source.X, roundtrip.X, true
    );
    float pResidual = kerr_ks_coordinate_bridge_scaled_max_v1(
        source.P, roundtrip.P, false
    );
    float dxResidual = kerr_ks_coordinate_bridge_scaled_max_v1(
        sourceDifferential.dX, roundtripDifferential.dX, false
    );
    float hamiltonianScale = max(
        max(sourceScale, sphericalScale),
        max(abs(cartesianTwoH), 1.0)
    );
    float hamiltonianSpread = max(
        abs(sourceTwoH - sphericalTwoH),
        abs(sphericalTwoH - cartesianTwoH)
    ) / hamiltonianScale;
    out.hamiltonians = float4(sourceTwoH, sphericalTwoH,
                              cartesianTwoH, sourceScale);
    out.contractions = float4(sourceContraction, sphericalContraction,
                              cartesianContraction, contractionSpread);
    out.identities = float4(source.P.x, cartesian.P.x,
                            source.P.w, pPhiCartesian);
    out.geometry = float4(cartGeometry.r, cartGeometry.f,
                          roundSpherical.X.z, forwardChart.rhoSquared);
    out.residuals = float4(xResidual, pResidual, dxResidual,
                           hamiltonianSpread);
    bool finite = all(isfinite(out.hamiltonians)) &&
                  all(isfinite(out.contractions)) &&
                  all(isfinite(out.identities)) &&
                  all(isfinite(out.geometry)) &&
                  all(isfinite(out.residuals));
    out.status.w = finite ? 1u : 0u;
    if (!finite || contractionSpread > tolerance ||
        identityResidual > tolerance || xResidual > tolerance ||
        pResidual > tolerance || dxResidual > tolerance ||
        hamiltonianSpread > tolerance) {
        out.status.x = KerrKSCoordinateBridgeInvalidInvariantV1;
        outputs[gid] = out;
        return;
    }
    out.status = uint4(KerrKSCoordinateBridgeValidV1, out.status.y,
                       sourceBL ? 1u : 0u, 1u);
    outputs[gid] = out;
}
#endif

#if defined(BH_ENABLE_KS_NATIVE_RT_PROBE) && (BH_ENABLE_KS_NATIVE_RT_PROBE)
// KS-RT-1 validation-only bridge.  The active Boyer-Lindquist sampler and
// local-state functions above remain byte-for-byte unchanged.  This block
// consumes the spherical ingoing-KS state produced by KS-GEO-3 directly:
// x3 is phi_KS and qCovKS is already the canonical KS covector.  No BL shift,
// Delta^-1 covector map, Carter reconstruction, null projection, momentum-sign
// repair, source clamp, or production dispatch is permitted on the normal path.
constant uint KSNativeRTProbeMarkerV1 = 0x4b535254u; // "KSRT"
constant uint KSNativeRTProbeVersionV1 = 1u;
constant uint KSNativeRTProbeInputBytesV1 = 96u;
constant uint KSNativeRTProbeOutputBytesV1 = 320u;
constant uint KSNativeRTProbeInputFlagValidV1 = 1u << 0;
constant uint KSNativeRTProbeInputFlagPhiWindingV1 = 1u << 1;
constant uint KSNativeRTProbeInputKnownFlagsV1 =
    KSNativeRTProbeInputFlagValidV1 |
    KSNativeRTProbeInputFlagPhiWindingV1;

enum KSNativeRTProbeStatusV1 : uint {
    KSNativeRTProbeValidV1 = 0u,
    KSNativeRTProbeInvalidHeaderV1 = 1u,
    KSNativeRTProbeInvalidContractV1 = 2u,
    KSNativeRTProbeInvalidCartesianStateV1 = 3u,
    KSNativeRTProbeInvalidCoordinateBridgeV1 = 4u,
    KSNativeRTProbeOutsideSupportV1 = 5u,
    KSNativeRTProbeInvalidNativeSampleV1 = 6u,
    KSNativeRTProbeInvalidKSRayV1 = 7u,
    KSNativeRTProbeInvalidFluidStateV1 = 8u,
    KSNativeRTProbeInvalidPhysicalUnitsV1 = 9u,
    KSNativeRTProbeCoefficientDomainExcludedV1 = 10u,
    KSNativeRTProbeCoefficientInvalidV1 = 11u,
    KSNativeRTProbeTransferInvalidV1 = 12u,
    KSNativeRTProbeSigmaExcludedV1 = 13u,
    KSNativeRTProbeNonFiniteOutputV1 = 14u,
};

struct KSNativeRTDirectSampleV1 {
    uint status;
    float4 primitive0;
    float4 primitive1;
    float3 nativeX123;
    float3 uvw;
    GRMHDNativeClosedSampleV1 closed;
};

struct KSNativeRTLocalStateV1 {
    uint status;
    RTCovariantKSMetricV1 metric;
    float4 qCovKS;
    float4 uConKS;
    float4 bConKS;
    float qTwoH;
    float qScale;
    float scaledQNull;
    float uNormResidual;
    float uDotBResidual;
    float bSquared;
    float bSquaredRelativeResidual;
    float qFluid;
    float g;
    float nuEmit;
    float sinPitch;
};

struct KSNativeRTProbeInputV1 {
    uint4 header;       // {marker, version, byteSize, flags}
    uint4 identifiers;  // {rowID, reserved=0, reserved=0, reserved=0}
    float4 XCartKS;     // {T,x,y,z}, M=1 Cartesian ingoing KS
    float4 qCovCartKS;  // past-directed canonical q_mu in the same chart
    // {q.u_observer, nu_observer [Hz], Delta-lambda [M], null tolerance}
    float4 controls;
    // Validation modifier: x is an exact integer number of 2pi source-azimuth
    // windings only when the dedicated flag is set; yzw remain exact zero.
    float4 reserved;
};

struct KSNativeRTProbeOutputV1 {
    uint4 header;         // {marker, version, byteSize, rowID}
    uint4 status;         // {overall, native, local, coefficient}
    uint4 stages;         // {completed stage mask, input flags, 0, 0}
    // {valid classification, outside support, coefficient-domain excluded,
    //  sigma-source excluded}; valid classification is distinct from emission.
    uint4 classification;
    float4 sphericalX;
    float4 qCovKS;
    float4 native;        // {x1,x2,x3,normalized texture u_x3}
    float4 primitive0;
    float4 primitive1;
    float4 uKS;
    float4 bKS;
    float4 invariants0;   // {2H_cart,2H_KS,|u.u+1|,|u.b|/sqrt(b.b)}
    float4 invariants1;   // {b.b,b agreement,sin pitch,p_phi}
    float4 frequency;     // {qObs,qFluid,g,nuEmit}
    float4 units;         // {ne cm^-3,B gauss,sigma,Delta-lambda meters}
    float4 coefficients;  // {j/cm,alpha/cm,j/m,alpha/m}
    float4 transfer;      // {Delta-l_com m,Delta-tau,T,emitted I_obs}
    float4 source;        // {rho,Theta_e,stored b.b,q affine scale}
    float4 chart;         // {scaled 2H cart,scaled 2H KS,one-form,p_phi residual}
    float4 reserved;
};

static inline KSNativeRTDirectSampleV1
ks_native_rt_direct_sample_init_v1() {
    KSNativeRTDirectSampleV1 out;
    out.status = GRMHDNativeSampleInvalid;
    out.primitive0 = float4(0.0);
    out.primitive1 = float4(0.0);
    out.nativeX123 = float3(0.0);
    out.uvw = float3(0.0);
    out.closed.status = GRMHDNativeSampleInvalid;
    out.closed.rhoCode = 0.0;
    out.closed.thetae = 0.0;
    out.closed.uKS = float4(0.0);
    out.closed.bKS = float4(0.0);
    out.closed.betaCyl = float3(0.0);
    out.closed.bCyl = float3(0.0);
    out.closed.bSquared = 0.0;
    out.closed.uNormResidual = 0.0;
    out.closed.uDotBResidual = 0.0;
    out.closed.bFrameResidual = 0.0;
    out.closed.nativeX12 = float2(0.0);
    return out;
}

// Direct spherical-KS format-2 sampler.  This is intentionally separate from
// rt_covariant_native_harm_sample_v1 so the frozen BL regression path is not
// refactored while KS-RT-1 remains validation-only.
static inline uint rt_covariant_native_harm_sample_phi_ks_v1(
    float r,
    float theta,
    float phiKS,
    constant GRMHDNativeGridV1& N,
    texture3d<float, access::sample> diskVol0Tex,
    texture3d<float, access::sample> diskVol1Tex,
    thread KSNativeRTDirectSampleV1& out)
{
    out = ks_native_rt_direct_sample_init_v1();
    if (!all(isfinite(float3(r, theta, phiKS))) || !(r > 0.0) ||
        !(theta > 0.0 && theta < M_PI)) return GRMHDNativeSampleInvalid;

    float x1 = precise::log(r);
    if (!isfinite(x1)) return GRMHDNativeSampleInvalid;
    if (x1 < N.support.x || x1 > N.support.y) {
        out.status = GRMHDNativeSampleOutsideSupport;
        out.closed.status = out.status;
        return out.status;
    }
    float x2 = 0.0, theta1 = 0.0, theta2 = 0.0;
    uint inverseStatus = rt_native_fmks_inverse_x2_v1(
        x1, theta, N, x2, theta1, theta2
    );
    if (inverseStatus != GRMHDNativeSampleValid) {
        out.status = inverseStatus;
        out.closed.status = inverseStatus;
        return inverseStatus;
    }

    // x3 is already the native spherical ingoing-KS azimuth.  Periodicity is
    // owned by the x3 texture address mode; no BL gauge function is evaluated.
    float x3 = phiKS;
#if defined(BH_KS_NATIVE_RT_MUTATE_PHI_AS_BL) && \
    (BH_KS_NATIVE_RT_MUTATE_PHI_AS_BL)
    // Compiled negative control: incorrectly treat phi_KS as phi_BL.
    float forbiddenShift = rt_native_bl_to_ks_phi_shift_v1(r, N.gridStart.w);
    x3 += forbiddenShift;
#endif
    float3 uvw = float3(
        (x3 - N.gridStart.z) / (float(N.layout.z) * N.gridStep.z),
        (x2 - N.gridStart.y) / (float(N.layout.y) * N.gridStep.y),
        (x1 - N.gridStart.x) / (float(N.layout.x) * N.gridStep.x)
    );
    if (!all(isfinite(uvw))) return GRMHDNativeSampleInvalid;
    out.nativeX123 = float3(x1, x2, x3);
    out.uvw = uvw;
    out.closed.nativeX12 = float2(x1, x2);

    float4 p0 = float4(0.0), p1 = float4(0.0);
    rt_native_primitive_trilinear_v1(
        uvw, uint3(N.layout.z, N.layout.y, N.layout.x),
        diskVol0Tex, diskVol1Tex, p0, p1
    );
    if (!all(isfinite(p0)) || !all(isfinite(p1))) {
        return GRMHDNativeSampleInvalid;
    }
    out.primitive0 = p0;
    out.primitive1 = p1;

    float rho = p0.x;
    float uu = p0.y;
    float3 utilde = float3(p0.z, p0.w, p1.x);
    float3 primitiveB = p1.yzw;
    if (!(rho > 0.0) || !(uu > 0.0) ||
        !all(isfinite(utilde)) || !all(isfinite(primitiveB))) {
        return GRMHDNativeSampleInvalid;
    }

    RTCovariantKSMetricV1 g = rt_covariant_ks_metric_v1(
        r, theta, N.gridStart.w
    );
    float g11 = r * r * g.grr + theta1 * theta1 * g.gthetatheta;
    float g12 = theta1 * theta2 * g.gthetatheta;
    float g13 = r * g.grphi;
    float g22 = theta2 * theta2 * g.gthetatheta;
    float g33 = g.gphiphi;
    float qsq = g11 * utilde.x * utilde.x
               + 2.0 * g12 * utilde.x * utilde.y
               + 2.0 * g13 * utilde.x * utilde.z
               + g22 * utilde.y * utilde.y
               + g33 * utilde.z * utilde.z;
    float lapse = rsqrt(1.0 + g.f);
    if (!isfinite(qsq) || qsq < 0.0 || !isfinite(lapse) || !(lapse > 0.0)) {
        return GRMHDNativeSampleInvalid;
    }
    float gamma = sqrt(1.0 + qsq);
    float3 g0iNative = float3(
        g.f / r,
        -g.f * theta1 / (r * theta2),
        0.0
    );
    float4 uNative;
    uNative.x = gamma / lapse;
    uNative.yzw = utilde - gamma * lapse * g0iNative;
    float3 uNativeCovSpatial = float3(
        r * g.gtr * uNative.x + g11 * uNative.y +
            g12 * uNative.z + g13 * uNative.w,
        g12 * uNative.y + g22 * uNative.z,
        g.gtphi * uNative.x + g13 * uNative.y + g33 * uNative.w
    );
    float4 bNative;
    bNative.x = dot(primitiveB, uNativeCovSpatial);
    bNative.yzw = (primitiveB + bNative.x * uNative.yzw) / uNative.x;
    if (!all(isfinite(uNative)) || !(uNative.x > 0.0) ||
        !all(isfinite(bNative))) return GRMHDNativeSampleInvalid;

    float4 uKS = float4(
        uNative.x,
        r * uNative.y,
        theta1 * uNative.y + theta2 * uNative.z,
        uNative.w
    );
    float4 bKS = float4(
        bNative.x,
        r * bNative.y,
        theta1 * bNative.y + theta2 * bNative.z,
        bNative.w
    );
    float4 uCovKS = rt_covariant_ks_lower_v1(g, uKS);
    float4 bCovKS = rt_covariant_ks_lower_v1(g, bKS);
    float uNorm = dot(uCovKS, uKS);
    if (!isfinite(uNorm) || !all(isfinite(bCovKS))) {
        return GRMHDNativeSampleInvalid;
    }

    float phiNorm2 = g.gphiphi - g.grphi * g.grphi / g.grr;
    if (!(g.grr > 0.0) || !(g.gthetatheta > 0.0) || !(phiNorm2 > 0.0)) {
        return GRMHDNativeSampleInvalid;
    }
    float4 eR = float4(0.0, rsqrt(g.grr), 0.0, 0.0);
    float4 eTheta = float4(0.0, 0.0, rsqrt(g.gthetatheta), 0.0);
    float phiNorm = sqrt(phiNorm2);
    float4 ePhi = float4(
        0.0, -(g.grphi / g.grr) / phiNorm, 0.0, 1.0 / phiNorm
    );
    float3 uHat = float3(
        dot(uCovKS, eR), dot(uCovKS, eTheta), dot(uCovKS, ePhi)
    );
    float3 beta = uHat / gamma;
    float beta2 = dot(beta, beta);
    if (!all(isfinite(beta)) || !isfinite(beta2) || beta2 < 0.0 || beta2 >= 1.0) {
        return GRMHDNativeSampleInvalid;
    }
    float3 bEuler = float3(
        dot(bCovKS, eR), dot(bCovKS, eTheta), dot(bCovKS, ePhi)
    );
    float bTimeHat = lapse * bKS.x;
    float boostCoefficient = gamma * gamma / (gamma + 1.0) * dot(beta, bEuler)
                           - gamma * bTimeHat;
    float3 bComoving = bEuler + boostCoefficient * beta;
    if (!all(isfinite(bComoving))) return GRMHDNativeSampleInvalid;
    float s = sin(theta);
    float c = cos(theta);
    out.closed.betaCyl = float3(
        s * beta.x + c * beta.y,
        beta.z,
        c * beta.x - s * beta.y
    );
    out.closed.bCyl = float3(
        s * bComoving.x + c * bComoving.y,
        bComoving.z,
        c * bComoving.x - s * bComoving.y
    );
    out.closed.uNormResidual = abs(uNorm + 1.0);
    // Normalize the four-vector and the independently reconstructed fluid-
    // frame vector by one shared component scale before either quadratic
    // contraction.  The residuals then remain homogeneous even when the raw
    // b^2 values approach the binary32 normal/subnormal boundary.
    float bComponentScale = max(
        max(max(abs(bKS.x), abs(bKS.y)), max(abs(bKS.z), abs(bKS.w))),
        max(max(abs(bComoving.x), abs(bComoving.y)), abs(bComoving.z))
    );
    if (!isfinite(bComponentScale)) return GRMHDNativeSampleInvalid;
    float bSquared = 0.0;
    if (bComponentScale == 0.0) {
        out.closed.uDotBResidual = 0.0;
        out.closed.bFrameResidual = 0.0;
    } else {
        float4 bKSUnit = bKS / bComponentScale;
        float4 bCovKSUnit = rt_covariant_ks_lower_v1(g, bKSUnit);
        float3 bComovingUnit = bComoving / bComponentScale;
        float uDotBUnit = dot(uCovKS, bKSUnit);
        float bSquaredUnit = dot(bCovKSUnit, bKSUnit);
        float bFrameSquaredUnit = dot(bComovingUnit, bComovingUnit);
        float bScaleSquared = bComponentScale * bComponentScale;
        bSquared = bScaleSquared * bSquaredUnit;
        if (!all(isfinite(bCovKSUnit)) || !isfinite(uDotBUnit) ||
            !isfinite(bSquaredUnit) || !isfinite(bFrameSquaredUnit) ||
            !isfinite(bSquared) || !(bSquaredUnit > 0.0) ||
            !(bFrameSquaredUnit >= 0.0) || !(bSquared > 0.0)) {
            return GRMHDNativeSampleInvalid;
        }
        out.closed.uDotBResidual =
            abs(uDotBUnit) / sqrt(bSquaredUnit);
        out.closed.bFrameResidual =
            abs(bFrameSquaredUnit - bSquaredUnit) /
            max(abs(bFrameSquaredUnit), abs(bSquaredUnit));
    }
    if (!all(isfinite(out.closed.betaCyl)) ||
        !all(isfinite(out.closed.bCyl)) ||
        !isfinite(out.closed.uNormResidual) ||
        !isfinite(out.closed.uDotBResidual) ||
        !isfinite(out.closed.bFrameResidual) ||
        out.closed.uNormResidual > 3.0e-4 ||
        out.closed.uDotBResidual > 3.0e-4 ||
        out.closed.bFrameResidual > 3.0e-4) {
        return GRMHDNativeSampleInvalid;
    }

    float pGas = (N.closure.x - 1.0) * uu;
    float pMagScaled = N.closure.w * 0.5 * bSquared;
    float pressureScale = max(pGas, pMagScaled);
    if (!(pGas >= 0.0) || !(pMagScaled >= 0.0) ||
        !(pressureScale > 0.0) || !isfinite(pressureScale)) {
        return GRMHDNativeSampleInvalid;
    }
    float p = pGas / pressureScale;
    float b = pMagScaled / pressureScale;
    float denominator = p * p + b * b;
    float weight = (p * p) / denominator;
    float ratio = mix(N.closure.y, N.closure.z, weight);
    float ge = N.constants.x - 1.0;
    float gi = N.constants.y - 1.0;
    float thetae = N.constants.z * ge * gi /
        (gi + ge * ratio) * (uu / rho);
    if (!(thetae > 0.0) || !isfinite(thetae)) {
        return GRMHDNativeSampleInvalid;
    }
    out.closed.rhoCode = rho;
    out.closed.thetae = thetae;
    out.closed.uKS = uKS;
    out.closed.bKS = bKS;
    out.closed.bSquared = bSquared;
    out.closed.status = GRMHDNativeSampleValid;
    out.status = GRMHDNativeSampleValid;
    return out.status;
}

static inline KSNativeRTLocalStateV1
ks_native_rt_local_state_init_v1() {
    KSNativeRTLocalStateV1 out;
    out.status = KSNativeRTProbeInvalidKSRayV1;
    out.qCovKS = float4(0.0);
    out.uConKS = float4(0.0);
    out.bConKS = float4(0.0);
    out.qTwoH = 0.0;
    out.qScale = 0.0;
    out.scaledQNull = 0.0;
    out.uNormResidual = 0.0;
    out.uDotBResidual = 0.0;
    out.bSquared = 0.0;
    out.bSquaredRelativeResidual = 0.0;
    out.qFluid = 0.0;
    out.g = 0.0;
    out.nuEmit = 0.0;
    out.sinPitch = 0.0;
    return out;
}

// Bind a canonical spherical-KS backward ray directly to the authoritative
// post-interpolation HARM four-vectors.  The null normalization is homogeneous
// under q_mu -> c q_mu: no fixed one-unit floor appears in its denominator.
static inline bool rt_covariant_local_state_q_ks_native_v1(
    float r,
    float theta,
    float a,
    float4 qCovKS,
    thread const KSNativeRTDirectSampleV1& sample,
    float qObs,
    float nuObs,
    float nullTolerance,
    thread KSNativeRTLocalStateV1& out)
{
    out = ks_native_rt_local_state_init_v1();
    out.qCovKS = qCovKS;
    if (!all(isfinite(float3(r, theta, a))) || !all(isfinite(qCovKS)) ||
        !(r > 0.0) || !(theta > 0.0 && theta < M_PI) ||
        !(abs(a) < 1.0) || !(qObs > 0.0) || !(nuObs > 0.0) ||
        !isfinite(qObs) || !isfinite(nuObs) ||
        !(nullTolerance > 0.0 && nullTolerance <= 1.0e-3) ||
        sample.status != GRMHDNativeSampleValid ||
        sample.closed.status != GRMHDNativeSampleValid) {
        return false;
    }

    RTCovariantKSMetricV1 metric = rt_covariant_ks_metric_v1(r, theta, a);
    out.metric = metric;
    float sinTheta = sin(theta);
    if (!(metric.sigma > 0.0) || !(sinTheta > 0.0) ||
        !all(isfinite(float4(metric.sigma, metric.delta, metric.f,
                             sinTheta)))) return false;

    float termT = -(1.0 + metric.f) * qCovKS.x * qCovKS.x;
    float termTR = 2.0 * metric.f * qCovKS.x * qCovKS.y;
    float termR = (metric.delta / metric.sigma) * qCovKS.y * qCovKS.y;
    float termRPhi = 2.0 * (a / metric.sigma) * qCovKS.y * qCovKS.w;
    float termTheta = (1.0 / metric.sigma) * qCovKS.z * qCovKS.z;
    float termPhi = (1.0 / (metric.sigma * sinTheta * sinTheta)) *
                    qCovKS.w * qCovKS.w;
    float twoH = termT + termTR + termR + termRPhi + termTheta + termPhi;
    float qScale = abs(termT) + abs(termTR) + abs(termR) + abs(termRPhi) +
                   abs(termTheta) + abs(termPhi);
    float scaledQNull = abs(twoH) / qScale;
    out.qTwoH = twoH;
    out.qScale = qScale;
    out.scaledQNull = scaledQNull;
    if (!(qScale > 0.0) || !isfinite(qScale) || !isfinite(scaledQNull) ||
        scaledQNull > nullTolerance) return false;

    float4 uKS = sample.closed.uKS;
    float4 bKS = sample.closed.bKS;
    if (!all(isfinite(uKS)) || !all(isfinite(bKS)) || !(uKS.x > 0.0)) {
        out.status = KSNativeRTProbeInvalidFluidStateV1;
        return false;
    }
    float uNormResidual = abs(rt_covariant_ks_dot_v1(metric, uKS, uKS) + 1.0);
    float uDotB = rt_covariant_ks_dot_v1(metric, uKS, bKS);
    float bSquared = rt_covariant_ks_dot_v1(metric, bKS, bKS);
    float bScale = max(max(abs(bSquared), abs(sample.closed.bSquared)),
                       1.1754943508222875e-38);
    float bAgreement = abs(bSquared - sample.closed.bSquared) / bScale;
    out.uConKS = uKS;
    out.bConKS = bKS;
    out.uNormResidual = uNormResidual;
    float bMagnitude = sqrt(max(bSquared, 0.0));
    float uDotBResidual = bSquared == 0.0
        ? (uDotB == 0.0 ? 0.0 : INFINITY)
        : abs(uDotB) /
            max(bMagnitude, 1.1754943508222875e-38);
    out.uDotBResidual = uDotBResidual;
    out.bSquared = bSquared;
    out.bSquaredRelativeResidual = bAgreement;
    if (!isfinite(uNormResidual) || !isfinite(uDotBResidual) ||
        !isfinite(bSquared) || !isfinite(bAgreement) || bSquared < 0.0 ||
        uNormResidual > 3.0e-4 || uDotBResidual > 3.0e-4 ||
        bAgreement > 3.0e-4) {
        out.status = KSNativeRTProbeInvalidFluidStateV1;
        return false;
    }

    float qFluid = dot(qCovKS, uKS);
#if defined(BH_KS_NATIVE_RT_MUTATE_EUCLIDEAN_QFLUID) && \
    (BH_KS_NATIVE_RT_MUTATE_EUCLIDEAN_QFLUID)
    qFluid = dot(qCovKS.yzw, uKS.yzw);
#endif
    float g = qObs / qFluid;
    float nuEmit = nuObs * qFluid / qObs;
    if (!(qFluid > 0.0) || !(g > 0.0) || !(nuEmit > 0.0) ||
        !isfinite(qFluid) || !isfinite(g) || !isfinite(nuEmit)) {
        out.status = KSNativeRTProbeInvalidFluidStateV1;
        return false;
    }
    float sinPitch = 0.0;
    if (bSquared > 0.0) {
        float cosPitch = abs(dot(qCovKS, bKS)) /
            (qFluid * sqrt(bSquared));
        if (!isfinite(cosPitch) || cosPitch > 1.0 + 2.0e-4) {
            out.status = KSNativeRTProbeInvalidFluidStateV1;
            return false;
        }
        cosPitch = min(cosPitch, 1.0);
        sinPitch = sqrt(max(1.0 - cosPitch * cosPitch, 0.0));
    }
    if (!isfinite(sinPitch)) {
        out.status = KSNativeRTProbeInvalidFluidStateV1;
        return false;
    }
    out.qFluid = qFluid;
    out.g = g;
    out.nuEmit = nuEmit;
    out.sinPitch = sinPitch;
    out.status = KSNativeRTProbeValidV1;
    return true;
}

static inline KSNativeRTProbeOutputV1
ks_native_rt_probe_output_init_v1(uint rowID) {
    KSNativeRTProbeOutputV1 out;
    out.header = uint4(KSNativeRTProbeMarkerV1, KSNativeRTProbeVersionV1,
                       KSNativeRTProbeOutputBytesV1, rowID);
    out.status = uint4(KSNativeRTProbeInvalidHeaderV1,
                       GRMHDNativeSampleInvalid,
                       KSNativeRTProbeInvalidKSRayV1,
                       RTCovariantThermalCoefficientInvalidV1);
    out.stages = uint4(0u);
    out.classification = uint4(0u);
    out.sphericalX = float4(0.0);
    out.qCovKS = float4(0.0);
    out.native = float4(0.0);
    out.primitive0 = float4(0.0);
    out.primitive1 = float4(0.0);
    out.uKS = float4(0.0);
    out.bKS = float4(0.0);
    out.invariants0 = float4(0.0);
    out.invariants1 = float4(0.0);
    out.frequency = float4(0.0);
    out.units = float4(0.0);
    out.coefficients = float4(0.0);
    out.transfer = float4(0.0);
    out.source = float4(0.0);
    out.chart = float4(0.0);
    out.reserved = float4(0.0);
    return out;
}

static inline float ks_native_rt_cartesian_scaled_null_v1(
    KerrKSCartState state,
    KerrKSCartGeometry geometry,
    thread float& twoH,
    thread float& scale) {
    float3 p = state.P.yzw;
    float lDotP = -state.P.x + dot(geometry.n, p);
    float termT = -state.P.x * state.P.x;
    float termSpatial = dot(p, p);
    float termKS = -geometry.f * lDotP * lDotP;
    twoH = termT + termSpatial + termKS;
    scale = abs(termT) + abs(termSpatial) + abs(termKS);
    return abs(twoH) / scale;
}

kernel void kerrKSNativeRTProbeV1(
    constant GRMHDPhysicalUnitsV1& U [[buffer(0)]],
    constant GRMHDNativeGridV1& N [[buffer(1)]],
    device const KSNativeRTProbeInputV1* inputs [[buffer(2)]],
    device KSNativeRTProbeOutputV1* outputs [[buffer(3)]],
    constant uint& inputCount [[buffer(4)]],
    texture3d<float, access::sample> diskVol0Tex [[texture(0)]],
    texture3d<float, access::sample> diskVol1Tex [[texture(1)]],
    uint gid [[thread_position_in_grid]])
{
    if (gid >= inputCount) return;
    KSNativeRTProbeInputV1 input = inputs[gid];
    KSNativeRTProbeOutputV1 out =
        ks_native_rt_probe_output_init_v1(input.identifiers.x);
    uint flags = input.header.w;
    out.stages.y = flags;
    if (input.header.x != KSNativeRTProbeMarkerV1 ||
        input.header.y != KSNativeRTProbeVersionV1 ||
        input.header.z != KSNativeRTProbeInputBytesV1 ||
        (flags & KSNativeRTProbeInputFlagValidV1) == 0u ||
        (flags & ~KSNativeRTProbeInputKnownFlagsV1) != 0u ||
        any(input.identifiers.yzw != uint3(0u)) ||
        !all(input.reserved.yzw == float3(0.0)) ||
        !all(isfinite(input.XCartKS)) ||
        !all(isfinite(input.qCovCartKS)) ||
        !all(isfinite(input.controls))) {
        outputs[gid] = out;
        return;
    }
    bool phiWindingEnabled =
        (flags & KSNativeRTProbeInputFlagPhiWindingV1) != 0u;
    float phiWinding = input.reserved.x;
    if ((!phiWindingEnabled && phiWinding != 0.0) ||
        (phiWindingEnabled &&
         (!(phiWinding >= -2.0 && phiWinding <= 2.0) ||
          phiWinding != floor(phiWinding)))) {
        outputs[gid] = out;
        return;
    }
    if (!grmhd_runtime_native_primitives(U, N) ||
        !(abs(N.gridStart.w) < 1.0) ||
        !(input.controls.x > 0.0) || !(input.controls.y > 0.0) ||
        !(input.controls.z > 0.0) ||
        !(input.controls.w > 0.0 && input.controls.w <= 1.0e-3)) {
        out.status.x = KSNativeRTProbeInvalidContractV1;
        outputs[gid] = out;
        return;
    }

    KerrKSCartState cartesian = kerr_ks_cart_state(
        input.XCartKS, input.qCovCartKS
    );
    KerrKSCartGeometry cartGeometry;
    KerrKSCartRHS cartRHS;
    if (!kerr_ks_cartesian_geometry(
            cartesian.X.yzw, N.gridStart.w, 1.0, cartGeometry) ||
        !kerr_ks_cartesian_rhs(cartesian, cartGeometry, cartRHS)) {
        out.status.x = KSNativeRTProbeInvalidCartesianStateV1;
        outputs[gid] = out;
        return;
    }
    float cartTwoH = 0.0, cartScale = 0.0;
    float cartScaledNull = ks_native_rt_cartesian_scaled_null_v1(
        cartesian, cartGeometry, cartTwoH, cartScale
    );
    bool cartNullAdmitted = cartScaledNull <= input.controls.w;
#if defined(BH_KS_NATIVE_RT_MUTATE_SKIP_CART_NULL_GATE) && \
    (BH_KS_NATIVE_RT_MUTATE_SKIP_CART_NULL_GATE)
    cartNullAdmitted = true;
#endif
    if (!(cartScale > 0.0) || !isfinite(cartScaledNull) ||
        !cartNullAdmitted) {
        out.status.x = !isfinite(cartScaledNull) || !(cartScale > 0.0)
            ? KSNativeRTProbeInvalidCartesianStateV1
            : KSNativeRTProbeInvalidKSRayV1;
        outputs[gid] = out;
        return;
    }
    out.stages.x |= 1u << 0;

    KerrKSChartDifferential differentialCartesian;
    differentialCartesian.dX = cartRHS.dX;
    KerrKSSphericalState spherical;
    KerrKSChartDifferential differentialSpherical;
    KerrKSSpatialChart spatialChart;
    if (!kerr_ks_cartesian_to_spherical(
            cartesian, differentialCartesian, N.gridStart.w, 1.0,
            spherical, differentialSpherical, spatialChart)) {
        out.status.x = KSNativeRTProbeInvalidCoordinateBridgeV1;
        outputs[gid] = out;
        return;
    }
    float4 qKS = spherical.P;
#if defined(BH_KS_NATIVE_RT_MUTATE_CART_Q_AS_SPHERICAL) && \
    (BH_KS_NATIVE_RT_MUTATE_CART_Q_AS_SPHERICAL)
    qKS = cartesian.P;
#endif
#if defined(BH_KS_NATIVE_RT_MUTATE_ABS_QT) && \
    (BH_KS_NATIVE_RT_MUTATE_ABS_QT)
    qKS.x = abs(qKS.x);
#endif
    out.sphericalX = spherical.X;
    out.qCovKS = qKS;
    out.stages.x |= 1u << 1;

    KSNativeRTDirectSampleV1 sample;
    float samplePhiKS = spherical.X.w + 2.0 * M_PI * phiWinding;
    uint nativeStatus = rt_covariant_native_harm_sample_phi_ks_v1(
        spherical.X.y, spherical.X.z, samplePhiKS, N,
        diskVol0Tex, diskVol1Tex, sample
    );
    out.status.y = nativeStatus;
    out.native = float4(sample.nativeX123, sample.uvw.x);
    out.primitive0 = sample.primitive0;
    out.primitive1 = sample.primitive1;
    if (nativeStatus == GRMHDNativeSampleOutsideSupport) {
        out.status.x = KSNativeRTProbeOutsideSupportV1;
        out.classification = uint4(1u, 1u, 0u, 0u);
        outputs[gid] = out;
        return;
    }
    if (nativeStatus != GRMHDNativeSampleValid) {
        out.status.x = KSNativeRTProbeInvalidNativeSampleV1;
        outputs[gid] = out;
        return;
    }
    out.stages.x |= 1u << 2;

#if defined(BH_KS_NATIVE_RT_MUTATE_SOURCE_QOBS) && \
    (BH_KS_NATIVE_RT_MUTATE_SOURCE_QOBS)
    sample.closed.rhoCode *= input.controls.x;
    sample.primitive0.x *= input.controls.x;
#endif
    KSNativeRTLocalStateV1 local;
    bool localValid = rt_covariant_local_state_q_ks_native_v1(
        spherical.X.y, spherical.X.z, N.gridStart.w, qKS, sample,
        input.controls.x, input.controls.y, input.controls.w, local
    );
    out.status.z = local.status;
    out.uKS = sample.closed.uKS;
    out.bKS = sample.closed.bKS;
    out.invariants0 = float4(
        cartTwoH, local.qTwoH, local.uNormResidual, local.uDotBResidual
    );
    float pPhiCartesian = fma(cartesian.X.y, cartesian.P.z,
                              -cartesian.X.z * cartesian.P.y);
    out.invariants1 = float4(
        local.bSquared, local.bSquaredRelativeResidual,
        local.sinPitch, qKS.w
    );
    out.frequency = float4(
        input.controls.x, local.qFluid, local.g, local.nuEmit
    );
    out.source = float4(
        sample.closed.rhoCode, sample.closed.thetae,
        sample.closed.bSquared, local.qScale
    );
    float cartContraction = dot(cartesian.P, differentialCartesian.dX);
    float sphericalContraction = dot(qKS, differentialSpherical.dX);
    float cartContractionTermScale =
        abs(cartesian.P.x * differentialCartesian.dX.x) +
        abs(cartesian.P.y * differentialCartesian.dX.y) +
        abs(cartesian.P.z * differentialCartesian.dX.z) +
        abs(cartesian.P.w * differentialCartesian.dX.w);
    float sphericalContractionTermScale =
        abs(qKS.x * differentialSpherical.dX.x) +
        abs(qKS.y * differentialSpherical.dX.y) +
        abs(qKS.z * differentialSpherical.dX.z) +
        abs(qKS.w * differentialSpherical.dX.w);
    float contractionScale = max(
        max(cartContractionTermScale, sphericalContractionTermScale),
        1.1754943508222875e-38
    );
    float contractionResidual =
        abs(cartContraction - sphericalContraction) / contractionScale;
    float pPhiScale = max(max(abs(pPhiCartesian), abs(qKS.w)),
                          1.1754943508222875e-38);
    float pPhiResidual = abs(pPhiCartesian - qKS.w) / pPhiScale;
    out.chart = float4(
        cartScaledNull, local.scaledQNull,
        contractionResidual, pPhiResidual
    );
    if (!localValid) {
        out.status.x = local.status == KSNativeRTProbeInvalidFluidStateV1
            ? KSNativeRTProbeInvalidFluidStateV1
            : KSNativeRTProbeInvalidKSRayV1;
        outputs[gid] = out;
        return;
    }
    out.stages.x |= 1u << 3;

    float rhoCode = sample.closed.rhoCode;
    float bSquared = local.bSquared;
    float sigma = bSquared / rhoCode;
    float neCm3 = rhoCode * U.scales1.x;
    float bGauss = sqrt(bSquared) * U.scales0.w;
    float dAffineMeters = input.controls.z * U.scales0.x;
    out.units = float4(neCm3, bGauss, sigma, dAffineMeters);
    if (!(rhoCode > 0.0) || !(bSquared >= 0.0) || !(sigma >= 0.0) ||
        !(neCm3 > 0.0) || !(bGauss >= 0.0) || !(dAffineMeters > 0.0) ||
        !all(isfinite(out.units))) {
        out.status.x = KSNativeRTProbeInvalidPhysicalUnitsV1;
        outputs[gid] = out;
        return;
    }
    out.stages.x |= 1u << 4;
    if (sigma > RTCovariantGRMHDSigmaMaximumInclusiveV1) {
        out.status.x = KSNativeRTProbeSigmaExcludedV1;
        out.classification = uint4(1u, 0u, 0u, 1u);
        outputs[gid] = out;
        return;
    }

    float jCgsPerCm = 0.0;
    float alphaCgsPerCm = 0.0;
    uint coefficientFailureStage = 0u;
    uint coefficientStatus =
        disk_grmhd_thermal_synchrotron_dexter_i_cgs_v1(
            neCm3, bGauss, sample.closed.thetae, local.sinPitch,
            local.nuEmit, jCgsPerCm, alphaCgsPerCm,
            coefficientFailureStage
        );
    out.status.w = coefficientStatus;
    if (coefficientStatus == RTCovariantThermalCoefficientDomainExcludedV1) {
        out.status.x = KSNativeRTProbeCoefficientDomainExcludedV1;
        out.classification = uint4(1u, 0u, 1u, 0u);
        outputs[gid] = out;
        return;
    }
    if (coefficientStatus != RTCovariantThermalCoefficientEvaluatedV1) {
        out.status.x = KSNativeRTProbeCoefficientInvalidV1;
        out.stages.z = coefficientFailureStage;
        outputs[gid] = out;
        return;
    }
    float jPerMeter = 100.0 * jCgsPerCm;
    float alphaPerMeter = 100.0 * alphaCgsPerCm;
    out.coefficients = float4(
        jCgsPerCm, alphaCgsPerCm, jPerMeter, alphaPerMeter
    );
    if (!all(isfinite(out.coefficients)) ||
        !(jCgsPerCm >= 0.0) || !(alphaCgsPerCm >= 0.0) ||
        !(jPerMeter >= 0.0) || !(alphaPerMeter >= 0.0)) {
        out.status.x = KSNativeRTProbeCoefficientInvalidV1;
        outputs[gid] = out;
        return;
    }
    out.stages.x |= 1u << 5;

    RTCovariantScalarStepV1 step;
    if (!rt_covariant_scalar_step_v1(
            jPerMeter, alphaPerMeter, local.g, local.qFluid,
            dAffineMeters, step)) {
        out.status.x = KSNativeRTProbeTransferInvalidV1;
        outputs[gid] = out;
        return;
    }
    out.transfer = float4(
        step.dLComMeters, step.dTau,
        step.transmission, step.emittedObserver
    );
    out.stages.x |= 1u << 6;

    bool finite = all(isfinite(out.sphericalX)) &&
                  all(isfinite(out.qCovKS)) && all(isfinite(out.native)) &&
                  all(isfinite(out.primitive0)) &&
                  all(isfinite(out.primitive1)) &&
                  all(isfinite(out.uKS)) && all(isfinite(out.bKS)) &&
                  all(isfinite(out.invariants0)) &&
                  all(isfinite(out.invariants1)) &&
                  all(isfinite(out.frequency)) &&
                  all(isfinite(out.units)) &&
                  all(isfinite(out.coefficients)) &&
                  all(isfinite(out.transfer)) &&
                  all(isfinite(out.source)) && all(isfinite(out.chart)) &&
                  all(out.reserved == float4(0.0));
    if (!finite) {
        out.status.x = KSNativeRTProbeNonFiniteOutputV1;
        outputs[gid] = out;
        return;
    }
    out.status.x = KSNativeRTProbeValidV1;
    out.classification = uint4(1u, 0u, 0u, 0u);
    outputs[gid] = out;
}
#endif

#if defined(BH_ENABLE_KS_OBSERVER_LAUNCH_PROBE) && \
    (BH_ENABLE_KS_OBSERVER_LAUNCH_PROBE)
// KS-OBS-1b validation-only observer/tetrad-consumer and canonical launch
// probe.  This fixed ABI is deliberately isolated from PackedParams,
// ObserverStateV1, and every renderer dispatch.  It validates a supplied
// Cartesian ingoing-KS event and tetrad, then performs the pinhole launch
// exactly once.  It does not construct or transport a camera worldline,
// integrate a ray, model an aperture, project onto the null shell, reconstruct
// a Carter constant, or repair/sign-force p_T.
constant uint KerrKSObserverLaunchProbeVersionV1 = 1u;
constant uint KerrKSObserverLaunchProbeInputBytesV1 = 256u;
constant uint KerrKSObserverLaunchProbeOutputBytesV1 = 320u;
constant uint KerrKSObserverStateVersionV2 = 2u;
constant uint KerrKSObserverStateBytesV2 = 128u;
constant float KerrKSObserverLaunchToleranceMaximumV1 = 1.0e-4;

enum KerrKSObserverLaunchProbeStatusV1 : uint {
    KerrKSObserverLaunchProbeValidV1 = 0u,
    KerrKSObserverLaunchProbeInvalidHeaderV1 = 1u,
    KerrKSObserverLaunchProbeInvalidObserverHeaderV1 = 2u,
    KerrKSObserverLaunchProbeInvalidInputV1 = 3u,
    KerrKSObserverLaunchProbeInvalidGeometryV1 = 4u,
    KerrKSObserverLaunchProbeInvalidTetradV1 = 5u,
    KerrKSObserverLaunchProbeInvalidDirectionV1 = 6u,
    KerrKSObserverLaunchProbeInvalidLaunchV1 = 7u,
    KerrKSObserverLaunchProbeInvalidInvariantV1 = 8u,
    KerrKSObserverLaunchProbeNonFiniteOutputV1 = 9u,
};

struct KerrKSObserverStateV2 {
    uint4 header;       // version=2, bytes=128, flags=0, reserved=0
    float4 eventKS;     // contravariant (T,x,y,z)
    float4 uKS;         // future unit timelike observer
    float4 rightKS;     // metric-unit camera right
    float4 upKS;        // metric-unit camera up
    float4 backKS;      // metric-unit camera back
    float4 scales;      // massSolar, a/M, r_g, t_g
    float4 diagnostics; // properTime, supplied u residual, Gram residual, handedness
};

struct KerrKSObserverLaunchProbeInputV1 {
    uint4 header; // version=1, bytes=256, rowID=gid, flags=0
    KerrKSObserverStateV2 observer;
    float4 pinhole;    // xi, eta, focalPixels, omegaObserver
    float4 spacetime;  // a, M, expectedEventT, reserved=0
    float4 tolerances; // Gram, normalized-null, qObs, eventT
    float4 expected;   // pT sign (-1,0,+1), pPhi, reserved=0, reserved=0
    float4 reserved0;
    float4 reserved1;
    float4 reserved2;
};

struct KerrKSObserverLaunchProbeOutputV1 {
    uint4 header; // version=1, bytes=320, rowID=gid, status
    float4 eventKS;
    float4 qKS;
    float4 pKS;
    float4 nLocal;        // nx,ny,nz,|n|
    float4 observerChecks;// uNorm, Gram max, handedness, qObs
    float4 rayChecks;     // q.p, 2H, pPhi, pT
    float4 metric0;
    float4 metric1;
    float4 metric2;
    float4 metric3;
    float4 inverse0;
    float4 inverse1;
    float4 inverse2;
    float4 inverse3;
    float4 directionChecks; // reconstructed right/up/back, raise/lower max
    uint4 contractFlags;    // ABI markers only; not scientific evidence
    float4 reserved0;
    float4 reserved1;
    float4 reserved2;
};

static inline KerrKSObserverLaunchProbeOutputV1
kerr_ks_observer_launch_empty_v1(uint gid) {
    KerrKSObserverLaunchProbeOutputV1 out;
    out.header = uint4(KerrKSObserverLaunchProbeVersionV1,
                       KerrKSObserverLaunchProbeOutputBytesV1,
                       gid, KerrKSObserverLaunchProbeInvalidHeaderV1);
    out.eventKS = float4(0.0);
    out.qKS = float4(0.0);
    out.pKS = float4(0.0);
    out.nLocal = float4(0.0);
    out.observerChecks = float4(0.0);
    out.rayChecks = float4(0.0);
    out.metric0 = float4(0.0);
    out.metric1 = float4(0.0);
    out.metric2 = float4(0.0);
    out.metric3 = float4(0.0);
    out.inverse0 = float4(0.0);
    out.inverse1 = float4(0.0);
    out.inverse2 = float4(0.0);
    out.inverse3 = float4(0.0);
    out.directionChecks = float4(0.0);
    out.contractFlags = uint4(0u);
    out.reserved0 = float4(0.0);
    out.reserved1 = float4(0.0);
    out.reserved2 = float4(0.0);
    return out;
}

static inline float4 kerr_ks_observer_lower_v1(KerrKSCartMetric metric,
                                                float4 vector) {
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_INVERSE_LOWER) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_INVERSE_LOWER)
    return float4(dot(metric.inv0, vector), dot(metric.inv1, vector),
                  dot(metric.inv2, vector), dot(metric.inv3, vector));
#else
    return float4(dot(metric.cov0, vector), dot(metric.cov1, vector),
                  dot(metric.cov2, vector), dot(metric.cov3, vector));
#endif
}

static inline float4 kerr_ks_observer_raise_v1(KerrKSCartMetric metric,
                                                float4 covector) {
    return float4(dot(metric.inv0, covector), dot(metric.inv1, covector),
                  dot(metric.inv2, covector), dot(metric.inv3, covector));
}

static inline float kerr_ks_observer_metric_dot_v1(
    KerrKSCartMetric metric,
    float4 first,
    float4 second) {
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_EUCLIDEAN_TETRAD) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_EUCLIDEAN_TETRAD)
    return dot(first, second);
#else
    return dot(first, kerr_ks_observer_lower_v1(metric, second));
#endif
}

static inline float kerr_ks_observer_sum_abs_products_v1(float4 a,
                                                          float4 b) {
    return dot(abs(a), abs(b));
}

kernel void kerrKSObserverLaunchProbeV1(
    device const KerrKSObserverLaunchProbeInputV1* inputs [[buffer(0)]],
    device KerrKSObserverLaunchProbeOutputV1* outputs [[buffer(1)]],
    constant uint& count [[buffer(2)]],
    uint gid [[thread_position_in_grid]]) {
    if (gid >= count) return;
    KerrKSObserverLaunchProbeOutputV1 out =
        kerr_ks_observer_launch_empty_v1(gid);
    KerrKSObserverLaunchProbeInputV1 input = inputs[gid];

    if (input.header.x != KerrKSObserverLaunchProbeVersionV1 ||
        input.header.y != KerrKSObserverLaunchProbeInputBytesV1 ||
        input.header.z != gid || input.header.w != 0u) {
        outputs[gid] = out;
        return;
    }
    out.header.w = KerrKSObserverLaunchProbeInvalidObserverHeaderV1;
    if (input.observer.header.x != KerrKSObserverStateVersionV2 ||
        input.observer.header.y != KerrKSObserverStateBytesV2 ||
        input.observer.header.z != 0u || input.observer.header.w != 0u) {
        outputs[gid] = out;
        return;
    }

    float4 allTolerances = input.tolerances;
    bool tolerancesValid = all(isfinite(allTolerances)) &&
        all(allTolerances > float4(0.0)) &&
        all(allTolerances <=
            float4(KerrKSObserverLaunchToleranceMaximumV1));
    float a = input.spacetime.x;
    float mass = input.spacetime.y;
    float expectedT = input.spacetime.z;
    float expectedSpinRatio = a / mass;
    float spinRatioScale = max(abs(expectedSpinRatio), 1.0);
    float spinRatioResidual = abs(input.observer.scales.y -
                                  expectedSpinRatio) / spinRatioScale;
    bool inputFinite = all(isfinite(input.observer.eventKS)) &&
        all(isfinite(input.observer.uKS)) &&
        all(isfinite(input.observer.rightKS)) &&
        all(isfinite(input.observer.upKS)) &&
        all(isfinite(input.observer.backKS)) &&
        all(isfinite(input.observer.scales)) &&
        all(isfinite(input.observer.diagnostics)) &&
        all(isfinite(input.pinhole)) && all(isfinite(input.spacetime)) &&
        all(isfinite(input.reserved0)) &&
        all(isfinite(input.reserved1)) && all(isfinite(input.reserved2));
    bool reservedZero = input.spacetime.w == 0.0 &&
        all(input.reserved0 == float4(0.0)) &&
        all(input.reserved1 == float4(0.0)) &&
        all(input.reserved2 == float4(0.0));
    bool scalesValid = input.observer.scales.x > 0.0 &&
        input.observer.scales.z > 0.0 && input.observer.scales.w > 0.0 &&
        spinRatioResidual <= 64.0 * 1.1920928955078125e-7;
    bool diagnosticsValid = input.observer.diagnostics.y >= 0.0 &&
        input.observer.diagnostics.z >= 0.0 &&
        input.observer.diagnostics.y <= allTolerances.x &&
        input.observer.diagnostics.z <= allTolerances.x &&
        abs(input.observer.diagnostics.w - 1.0) <= allTolerances.x;
    out.header.w = KerrKSObserverLaunchProbeInvalidInputV1;
    if (!inputFinite || !reservedZero || !tolerancesValid ||
        !(mass > 0.0) || abs(a) > mass || !scalesValid ||
        !diagnosticsValid ||
        !(input.pinhole.z > 0.0) || !(input.pinhole.w > 0.0)) {
        outputs[gid] = out;
        return;
    }

    out.header.w = KerrKSObserverLaunchProbeInvalidGeometryV1;
    KerrKSCartGeometry geometry;
    float geometryA = a;
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_ABSOLUTE_SPIN) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_ABSOLUTE_SPIN)
    geometryA = abs(a);
#endif
    if (!kerr_ks_cartesian_geometry(input.observer.eventKS.yzw,
                                    geometryA, mass, geometry)) {
        outputs[gid] = out;
        return;
    }
    KerrKSCartMetric metric = kerr_ks_cartesian_metric(geometry);
    if (!kerr_ks_cartesian_metric_finite(metric)) {
        outputs[gid] = out;
        return;
    }
    out.metric0 = metric.cov0;
    out.metric1 = metric.cov1;
    out.metric2 = metric.cov2;
    out.metric3 = metric.cov3;
    out.inverse0 = metric.inv0;
    out.inverse1 = metric.inv1;
    out.inverse2 = metric.inv2;
    out.inverse3 = metric.inv3;

    float4 basis[4] = {input.observer.uKS, input.observer.rightKS,
                       input.observer.upKS, input.observer.backKS};
    float expectedDiagonal[4] = {-1.0, 1.0, 1.0, 1.0};
    float gramMaximum = 0.0;
    for (uint row = 0u; row < 4u; ++row) {
        for (uint column = 0u; column < 4u; ++column) {
            float target = row == column ? expectedDiagonal[row] : 0.0;
            gramMaximum = max(
                gramMaximum,
                abs(kerr_ks_observer_metric_dot_v1(
                    metric, basis[row], basis[column]) - target)
            );
        }
    }
    float uNorm = kerr_ks_observer_metric_dot_v1(
        metric, input.observer.uKS, input.observer.uKS
    );
    float metricDeterminant = determinant(float4x4(
        metric.cov0, metric.cov1, metric.cov2, metric.cov3
    ));
    float tetradDeterminant = determinant(float4x4(
        input.observer.uKS, input.observer.rightKS,
        input.observer.upKS, input.observer.backKS
    ));
    float handedness = metricDeterminant < 0.0
        ? sqrt(-metricDeterminant) * tetradDeterminant
        : NAN;
    float rootOnePlusF = sqrt(1.0 + geometry.f);
    float4 sliceNormal = float4(
        rootOnePlusF,
        -geometry.f * geometry.n / rootOnePlusF
    );
    float timeOrientation = kerr_ks_observer_metric_dot_v1(
        metric, input.observer.uKS, sliceNormal
    );
    out.observerChecks = float4(uNorm, gramMaximum, handedness, 0.0);
    out.header.w = KerrKSObserverLaunchProbeInvalidTetradV1;
    if (!isfinite(metricDeterminant) || !isfinite(handedness) ||
        !isfinite(timeOrientation) || !(timeOrientation < 0.0) ||
        abs(uNorm + 1.0) > allTolerances.x ||
        gramMaximum > allTolerances.x ||
        abs(handedness - 1.0) > allTolerances.x) {
        outputs[gid] = out;
        return;
    }

    out.header.w = KerrKSObserverLaunchProbeInvalidDirectionV1;
    float3 rawDirection = float3(input.pinhole.x,
                                 input.pinhole.y,
                                 -input.pinhole.z);
    float rawNorm = length(rawDirection);
    if (!(rawNorm > 0.0) || !isfinite(rawNorm)) {
        outputs[gid] = out;
        return;
    }
    float3 nLocal = rawDirection / rawNorm;
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_REVERSE_DIRECTION) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_REVERSE_DIRECTION)
    nLocal = -nLocal;
#endif
    float nNorm = length(nLocal);
    out.nLocal = float4(nLocal, nNorm);
    if (!all(isfinite(nLocal)) || !isfinite(nNorm) ||
        abs(nNorm - 1.0) > allTolerances.x) {
        outputs[gid] = out;
        return;
    }

    float4 spatial = nLocal.x * input.observer.rightKS +
                     nLocal.y * input.observer.upKS +
                     nLocal.z * input.observer.backKS;
    float launchOmega = input.pinhole.w;
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_FORCE_UNIT_OMEGA) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_FORCE_UNIT_OMEGA)
    launchOmega = 1.0;
#endif
    float4 launchU = input.observer.uKS;
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_IGNORE_OBSERVER_MOTION) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_IGNORE_OBSERVER_MOTION)
    launchU = sliceNormal;
#endif
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_FUTURE_RAY) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_FUTURE_RAY)
    float4 qKS = launchOmega * (launchU + spatial);
#else
    float4 qKS = launchOmega * (-launchU + spatial);
#endif
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_POSTLAUNCH_RESCALE) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_POSTLAUNCH_RESCALE)
    qKS.yzw *= 1.001;
#endif
    float4 pKS = kerr_ks_observer_lower_v1(metric, qKS);
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_ABS_PT) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_ABS_PT)
    pKS.x = abs(pKS.x);
#endif
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_POSITIVE_PT_FLOOR) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_POSITIVE_PT_FLOOR)
    pKS.x = max(pKS.x, 1.0e-4 * launchOmega);
#endif
    float4 raised = kerr_ks_observer_raise_v1(metric, pKS);
    float qObserver = dot(pKS, input.observer.uKS);
    float qNull = dot(pKS, qKS);
    float twoH = dot(pKS, raised);
    float pPhi = fma(input.observer.eventKS.y, pKS.z,
                     -input.observer.eventKS.z * pKS.y);
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_PPHI_PLUS) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_PPHI_PLUS)
    pPhi = fma(input.observer.eventKS.y, pKS.z,
               input.observer.eventKS.z * pKS.y);
#endif
    float3 reconstructed = float3(
        kerr_ks_observer_metric_dot_v1(metric, qKS,
                                       input.observer.rightKS),
        kerr_ks_observer_metric_dot_v1(metric, qKS,
                                       input.observer.upKS),
        kerr_ks_observer_metric_dot_v1(metric, qKS,
                                       input.observer.backKS)
    ) / input.pinhole.w;
    float raiseLowerMaximum = max(
        max(abs(raised.x - qKS.x), abs(raised.y - qKS.y)),
        max(abs(raised.z - qKS.z), abs(raised.w - qKS.w))
    );
    out.header.w = KerrKSObserverLaunchProbeInvalidLaunchV1;
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_EVENT_T_ZERO) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_EVENT_T_ZERO)
    out.eventKS = float4(0.0, input.observer.eventKS.yzw);
#else
    out.eventKS = input.observer.eventKS;
#endif
    out.qKS = qKS;
    out.pKS = pKS;
    out.observerChecks.w = qObserver;
    out.rayChecks = float4(qNull, twoH, pPhi, pKS.x);
    out.directionChecks = float4(reconstructed, raiseLowerMaximum);
    out.contractFlags = uint4(
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_POSTLAUNCH_RESCALE) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_POSTLAUNCH_RESCALE)
        0u,
#else
        1u,
#endif
#if (defined(BH_KS_OBSERVER_LAUNCH_MUTATE_ABS_PT) && \
     (BH_KS_OBSERVER_LAUNCH_MUTATE_ABS_PT)) || \
    (defined(BH_KS_OBSERVER_LAUNCH_MUTATE_POSITIVE_PT_FLOOR) && \
     (BH_KS_OBSERVER_LAUNCH_MUTATE_POSITIVE_PT_FLOOR))
        0u,
#else
        1u,
#endif
        1u,
#if defined(BH_KS_OBSERVER_LAUNCH_MUTATE_EVENT_T_ZERO) && \
    (BH_KS_OBSERVER_LAUNCH_MUTATE_EVENT_T_ZERO)
        0u
#else
        1u
#endif
    );

    float qNullScale = max(
        kerr_ks_observer_sum_abs_products_v1(pKS, qKS),
        max(input.pinhole.w * input.pinhole.w,
            1.1754943508222875e-38)
    );
    float hScale = max(
        kerr_ks_observer_sum_abs_products_v1(pKS, raised),
        max(input.pinhole.w * input.pinhole.w,
            1.1754943508222875e-38)
    );
    float qObserverScale = max(max(abs(qObserver), abs(input.pinhole.w)),
                               1.1754943508222875e-38);
    float pPhiTermScale = fma(abs(input.observer.eventKS.y), abs(pKS.z),
                              abs(input.observer.eventKS.z) * abs(pKS.y));
    float pPhiScale = max(max(pPhiTermScale, abs(input.expected.y)),
                          1.1754943508222875e-38);
    float eventTScale = max(abs(expectedT), 1.0);
    float directionResidual = max(
        max(abs(reconstructed.x - nLocal.x),
            abs(reconstructed.y - nLocal.y)),
        abs(reconstructed.z - nLocal.z)
    );
    float pTTermScale = max(dot(abs(metric.cov0), abs(qKS)),
                            max(input.pinhole.w,
                                1.1754943508222875e-38));
    bool expectedFinite = all(isfinite(input.expected));
    bool expectedReservedZero = input.expected.z == 0.0 &&
                                input.expected.w == 0.0;
    bool expectedSignValid = input.expected.x == -1.0 ||
        input.expected.x == 0.0 || input.expected.x == 1.0;
    bool pTSignMatches = input.expected.x < 0.0
        ? pKS.x < -allTolerances.y * pTTermScale
        : (input.expected.x > 0.0
            ? pKS.x > allTolerances.y * pTTermScale
            : abs(pKS.x) <= allTolerances.y * pTTermScale);
    bool invariantsPass = expectedFinite && expectedReservedZero &&
        expectedSignValid && qObserver > 0.0 &&
        abs(qObserver - input.pinhole.w) <=
            allTolerances.z * qObserverScale &&
        abs(qNull) <= allTolerances.y * qNullScale &&
        abs(twoH) <= allTolerances.y * hScale &&
        raiseLowerMaximum <= allTolerances.x *
            max(max(length(qKS), length(raised)),
                1.1754943508222875e-38) &&
        directionResidual <= allTolerances.x && pTSignMatches &&
        abs(pPhi - input.expected.y) <= allTolerances.x * pPhiScale &&
        abs(out.eventKS.x - expectedT) <= allTolerances.w * eventTScale;
    out.header.w = KerrKSObserverLaunchProbeInvalidInvariantV1;
    if (!invariantsPass) {
        outputs[gid] = out;
        return;
    }

    bool outputFinite = all(isfinite(out.eventKS)) &&
        all(isfinite(out.qKS)) && all(isfinite(out.pKS)) &&
        all(isfinite(out.nLocal)) && all(isfinite(out.observerChecks)) &&
        all(isfinite(out.rayChecks)) && all(isfinite(out.metric0)) &&
        all(isfinite(out.metric1)) && all(isfinite(out.metric2)) &&
        all(isfinite(out.metric3)) && all(isfinite(out.inverse0)) &&
        all(isfinite(out.inverse1)) && all(isfinite(out.inverse2)) &&
        all(isfinite(out.inverse3)) &&
        all(isfinite(out.directionChecks)) &&
        all(out.reserved0 == float4(0.0)) &&
        all(out.reserved1 == float4(0.0)) &&
        all(out.reserved2 == float4(0.0));
    out.header.w = outputFinite ? KerrKSObserverLaunchProbeValidV1
                                : KerrKSObserverLaunchProbeNonFiniteOutputV1;
    outputs[gid] = out;
}
#endif

#if defined(BH_ENABLE_KS_SLAB_EVENT_PROBE) && \
    (BH_ENABLE_KS_SLAB_EVENT_PROBE)
// KS-VOL-1 validation-only readback of kerr_ks_slab_events_v1.  The ABI is
// isolated from PackedParams and every renderer dispatch function.
struct KerrKSSlabEventProbeInputV1 {
    uint4 header;    // row id, flags (bit 0 valid), 0, 0
    float4 X0;       // xyz at s = 0, w unused
    float4 X1;       // xyz at s = 1
    float4 M0;       // dX/ds at s = 0
    float4 M1;       // dX/ds at s = 1
    float4 shapeA;   // a, rLo, rHi, rInH
    float4 shapeB;   // hScale, hFloor, hCap, zMaxInH
    float4 shapeC;   // rFloor, 0, 0, 0
};

struct KerrKSSlabEventProbeOutputV1 {
    uint4 header;    // marker "KSSE", count, flags, evaluations
    uint4 misc;      // entering mask, row id, 0, 0
    float4 s0;
    float4 s1;
    float4 diag;     // lipschitz, grazingMargin, g0, g1
};

kernel void kerrKSSlabEventProbeV1(
    device const KerrKSSlabEventProbeInputV1* inputs [[buffer(0)]],
    device KerrKSSlabEventProbeOutputV1* outputs [[buffer(1)]],
    constant uint& rowCount [[buffer(2)]],
    uint gid [[thread_position_in_grid]]) {
    if (gid >= rowCount) return;
    KerrKSSlabEventProbeInputV1 input = inputs[gid];
    KerrKSSlabShapeV1 shape;
    shape.a = input.shapeA.x;
    shape.rLo = input.shapeA.y;
    shape.rHi = input.shapeA.z;
    shape.rInH = input.shapeA.w;
    shape.hScale = input.shapeB.x;
    shape.hFloor = input.shapeB.y;
    shape.hCap = input.shapeB.z;
    shape.zMaxInH = input.shapeB.w;
    shape.rFloor = input.shapeC.x;
    float4 cx = kerr_ks_slab_hermite_coefficients_v1(
        input.X0.x, input.X1.x, input.M0.x, input.M1.x);
    float4 cy = kerr_ks_slab_hermite_coefficients_v1(
        input.X0.y, input.X1.y, input.M0.y, input.M1.y);
    float4 cz = kerr_ks_slab_hermite_coefficients_v1(
        input.X0.z, input.X1.z, input.M0.z, input.M1.z);
    KerrKSSlabEventsV1 ev = kerr_ks_slab_events_v1(cx, cy, cz, shape);
    if ((input.header.y & 1u) == 0u) ev.flags |= KerrKSSlabFlagInvalidV1;
    KerrKSSlabEventProbeOutputV1 value;
    value.header = uint4(0x4b535345u, ev.count, ev.flags, ev.evaluations);
    value.misc = uint4(ev.entering, input.header.x, 0u, 0u);
    value.s0 = float4(ev.s[0], ev.s[1], ev.s[2], ev.s[3]);
    value.s1 = float4(ev.s[4], ev.s[5], ev.s[6], ev.s[7]);
    value.diag = float4(ev.lipschitz, ev.grazingMargin, ev.g0, ev.g1);
    outputs[gid] = value;
}
#endif

#if defined(BH_ENABLE_KS_VOL_SAMPLE_PROBE) && \
    (BH_ENABLE_KS_VOL_SAMPLE_PROBE)
// KS-VOL-2 validation-only readback of kerr_ks_volume_sample_v1, the step
// and the invariant source.  Isolated from PackedParams and every renderer
// dispatch function.
struct KerrKSVolumeSampleProbeInputV1 {
    uint4 header;    // row id, bit 0 field valid, 0, 0
    float4 xyz;      // KS Cartesian x, y, z; w = dLambda
    float4 shapeA;   // a, rLo, rHi, rInH
    float4 shapeB;   // hScale, hFloor, hCap, zMaxInH
    float4 shapeC;   // rFloor, tau0, columnNorm, porosity
    float4 shapeD;   // aspect, sigmaTurb, 0, 0
    float4 field;    // dn, vn, tNT, tFg
    float4 ray;      // qT, qPhi, qObs, nuObs (Hz)
};

struct KerrKSVolumeSampleProbeOutputV1 {
    uint4 header;    // marker "KSVS", status, row id, 0
    float4 o0;       // r, sin2Theta, H, clump
    float4 o1;       // densityRel, alpha, tauZ, fluxFactor
    float4 o2;       // tEff, temperature, omega, uT
    float4 o3;       // qFluid, g, dTau, weight
    float4 o4;       // transmittance, sourceInv, 0, 0
};

kernel void kerrKSVolumeSampleProbeV1(
    device const KerrKSVolumeSampleProbeInputV1* inputs [[buffer(0)]],
    device KerrKSVolumeSampleProbeOutputV1* outputs [[buffer(1)]],
    constant uint& rowCount [[buffer(2)]],
    uint gid [[thread_position_in_grid]]) {
    if (gid >= rowCount) return;
    KerrKSVolumeSampleProbeInputV1 input = inputs[gid];
    KerrKSVolumeMediumV1 medium;
    medium.slab.a = input.shapeA.x;
    medium.slab.rLo = input.shapeA.y;
    medium.slab.rHi = input.shapeA.z;
    medium.slab.rInH = input.shapeA.w;
    medium.slab.hScale = input.shapeB.x;
    medium.slab.hFloor = input.shapeB.y;
    medium.slab.hCap = input.shapeB.z;
    medium.slab.zMaxInH = input.shapeB.w;
    medium.slab.rFloor = input.shapeC.x;
    medium.tau0 = input.shapeC.y;
    medium.columnNorm = input.shapeC.z;
    medium.porosity = input.shapeC.w;
    medium.aspect = input.shapeD.x;
    medium.sigmaTurb = input.shapeD.y;
    medium.physV2 = 0u;          // probes check the v1 sample
    medium.hEnvelope = 1.0;
    medium.reliefSigma = 0.0;
    medium.tableMode = 0u;
    medium.tableNR = 0u;
    medium.tableNTheta = 0u;
    medium.tableScattering = 0u;
    medium.tableLnRMin = 0.0;
    medium.tableLnRMax = 0.0;
    medium.tableRgCm = 0.0;
    medium.tableKappaEs = 0.0;
    KerrKSVolumeFieldV1 field;
    field.dn = input.field.x;
    field.vn = input.field.y;
    field.valid = input.header.y & 1u;
    field.tNT = input.field.z;
    field.hRatio = 1.0;
    KerrRayConstants ray = {input.ray.x, input.ray.y, input.ray.z, 1.0};
    KerrKSVolumeSampleV1 s = kerr_ks_volume_sample_v1(
        input.xyz.xyz, medium, field, ray);
    KerrKSVolumeStepV1 st = kerr_ks_volume_step_v1(
        s.alpha, s.qFluid, input.xyz.w, input.field.w);
    float sInv = (s.status == KerrKSVolumeSampleInsideV1)
        ? kerr_ks_volume_source_inv_v1(input.ray.w, s.g, s.temperature) : 0.0;
    KerrKSVolumeSampleProbeOutputV1 o;
    o.header = uint4(0x4b535653u, s.status, input.header.x, 0u);
    o.o0 = float4(s.r, s.sin2Theta, s.H, s.clump);
    o.o1 = float4(s.densityRel, s.alpha, s.tauZ, s.fluxFactor);
    o.o2 = float4(s.tEff, s.temperature, s.omega, s.uT);
    o.o3 = float4(s.qFluid, s.g, st.dTau, st.weight);
    o.o4 = float4(st.transmittance, sInv, 0.0, 0.0);
    outputs[gid] = o;
}
#endif

#endif

#if defined(BH_ENABLE_KS_VOL_SLAB_TRANSFER_PROBE) && \
    (BH_ENABLE_KS_VOL_SLAB_TRANSFER_PROBE)
// KS-VOL-3 G2 validation-only probe: a static isothermal plane-parallel slab
// in flat space (Gaussian density, |z| <= 4H) crossed by a straight ray at
// mu = cos(inclination), marched with the production sub-step rule
// (kerr_ks_volume_substep_v1) and accumulation (kerr_ks_volume_accumulate_v1).
// Exact answer: I = B (1 - exp(-tau_perp erf(2 sqrt 2) / mu)), up to the
// T_fg < 1e-4 cut-off.  Isolated from PackedParams and every renderer path.
struct KerrKSVolumeSlabTransferProbeInputV1 {
    uint4 header;    // row id, 0, 0, 0
    float4 slab;     // tauPerp (total vertical), mu, T (K), H
};

struct KerrKSVolumeSlabTransferProbeOutputV1 {
    uint4 header;    // marker "KSVT", row id, samples, absorbed
    float4 xyz;      // accumulated observed XYZ, w = tFg
    float4 bxyz;     // blackbody XYZ(T), w = total tau along the ray
};

kernel void kerrKSVolumeSlabTransferProbeV1(
    device const KerrKSVolumeSlabTransferProbeInputV1* inputs [[buffer(0)]],
    device KerrKSVolumeSlabTransferProbeOutputV1* outputs [[buffer(1)]],
    constant uint& rowCount [[buffer(2)]],
    uint gid [[thread_position_in_grid]]) {
    if (gid >= rowCount) return;
    KerrKSVolumeSlabTransferProbeInputV1 input = inputs[gid];
    float tauPerp = input.slab.x;
    float mu = input.slab.y;
    float T = input.slab.z;
    float H = input.slab.w;
    float tw = 0.5 * tauPerp;                 // midplane-to-infinity column
    float aMax = tw * kKerrKSVolumeGaussNorm / H;
    KerrKSVolumeAccumV1 acc;
    acc.xyz = float3(0.0);
    acc.tFg = 1.0;
    acc.tau = 0.0;
    acc.sumW = 0.0;
    acc.sumWG = 0.0;
    acc.sumWT = 0.0;
    acc.sumWR = 0.0;
    acc.crossings = 1u;
    acc.samples = 0u;
    // Path parameter s (unit speed along the ray): z = 4H - mu s.
    float sEnd = 8.0 * H / mu;
    float s = 0.0;
    uint absorbed = 0u;
    float dsTry = sEnd;
    float floorDs = 1.0e-7 * sEnd;
    while (s < sEnd && acc.samples < 1000000u) {
        float ds = kerr_ks_volume_substep_v1(sEnd - s, dsTry, H, 1.0, floorDs);
        float sMid = s + 0.5 * ds;
        float u = (4.0 * H - mu * sMid) / H;
        float alpha = aMax * exp(-0.5 * u * u);
        acc.samples += 1u;
        if (kerr_ks_volume_control_v1(alpha * ds, ds, floorDs, dsTry)) {
            continue;
        }
        if (kerr_ks_volume_accumulate_v1(acc, alpha, 1.0, ds, 1.0, T, 1.0, 0.0)) {
            absorbed = 1u;
            break;
        }
        s += ds;
    }
    KerrKSVolumeSlabTransferProbeOutputV1 o;
    o.header = uint4(0x4B535654u, input.header.x, acc.samples, absorbed);
    o.xyz = float4(acc.xyz, acc.tFg);
    o.bxyz = float4(kerr_ks_volume_blackbody_xyz_v1(T), acc.tau);
    outputs[gid] = o;
}
#endif
