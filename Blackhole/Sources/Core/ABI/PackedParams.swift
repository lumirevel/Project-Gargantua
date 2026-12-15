import Foundation
import Metal

// Metal constant-buffer ABI mirror for kernel `Params`.
// Keep field order and scalar widths identical to integral.metal.
struct PackedParams {
    var width: UInt32
    var height: UInt32
    var fullWidth: UInt32
    var fullHeight: UInt32
    var offsetX: UInt32
    var offsetY: UInt32

    var camPos: SIMD3<Float>
    var planeX: SIMD3<Float>
    var planeY: SIMD3<Float>
    var z: SIMD3<Float>
    var d: Float

    var rs: Float
    var re: Float
    var he: Float

    var M: Float
    var G: Float
    var c: Float
    var k: Float

    var h: Float
    var maxSteps: Int32

    var eps: Float
    var metric: Int32
    var spin: Float
    var kerrSubsteps: Int32
    var kerrTol: Float
    var kerrEscapeMult: Float
    var kerrRadialScale: Float
    var kerrAzimuthScale: Float
    var kerrImpactScale: Float
    var diskFlowTime: Float
    var diskOrbitalBoost: Float
    var diskRadialDrift: Float
    var diskTurbulence: Float
    var diskOrbitalBoostInner: Float
    var diskOrbitalBoostOuter: Float
    var diskRadialDriftInner: Float
    var diskRadialDriftOuter: Float
    var diskTurbulenceInner: Float
    var diskTurbulenceOuter: Float
    var diskFlowStep: Float
    var diskFlowSteps: Float
    var diskAtlasMode: UInt32
    var diskAtlasWidth: UInt32
    var diskAtlasHeight: UInt32
    var diskAtlasWrapPhi: UInt32
    var diskAtlasTempScale: Float
    var diskAtlasDensityBlend: Float
    var diskAtlasVrScale: Float
    var diskAtlasVphiScale: Float
    var diskAtlasRNormMin: Float
    var diskAtlasRNormMax: Float
    var diskAtlasRNormWarp: Float
    var diskNoiseModel: UInt32
    var diskMdotEdd: Float
    var diskRadiativeEfficiency: Float
    var diskPhysicsMode: UInt32
    var diskPlungeFloor: Float
    var diskThickScale: Float
    var diskColorFactor: Float
    var diskReturningRad: Float
    var diskPrecisionTexture: Float
    var diskCloudCoverage: Float
    var diskCloudOpticalDepth: Float
    var diskCloudPorosity: Float
    var diskCloudShadowStrength: Float
    var diskReturnBounces: UInt32
    var diskRTSteps: UInt32
    var diskScatteringAlbedo: Float
    var kerrChartMode: UInt32 // 0=Boyer-Lindquist (legacy), 1=outgoing Cartesian Kerr-Schild thin surface
    var diskVolumeMode: UInt32
    var diskVolumeR: UInt32
    var diskVolumePhi: UInt32
    var diskVolumeZ: UInt32
    var diskVolumeRNormMin: Float
    var diskVolumeRNormMax: Float
    var diskVolumeZNormMax: Float
    var diskVolumeTauScale: Float
    var diskVolumeFormat: UInt32
    var diskVolumeR0: UInt32
    var diskVolumePhi0: UInt32
    var diskVolumeZ0: UInt32
    var diskVolumeR1: UInt32
    var diskVolumePhi1: UInt32
    var diskVolumeZ1: UInt32
    var diskNuObsHz: Float
    var diskGrmhdDensityScale: Float
    var diskGrmhdBScale: Float
    var diskGrmhdEmissionScale: Float
    var diskGrmhdAbsorptionScale: Float
    var diskGrmhdVelScale: Float
    var diskGrmhdDebugView: UInt32
    var diskPolarizedRT: UInt32
    var diskPolarizationFrac: Float
    var diskFaradayRotScale: Float
    var diskFaradayConvScale: Float
    var visibleMode: UInt32
    var visibleSamples: UInt32
    var visibleTeffModel: UInt32
    var visiblePad0: UInt32
    var visibleTeffT0: Float
    var visibleTeffR0: Float
    var visibleTeffP: Float
    var visiblePhotosphereRhoThreshold: Float
    var visibleBhMass: Float
    var visibleMdot: Float
    var visibleRIn: Float
    var visibleKappa: Float
    var visibleEmissionModel: UInt32
    var visibleEmissionAlpha: Float
    var rayBundleSSAA: UInt32
    var rayBundleJacobian: UInt32
    var rayBundleJacobianStrength: Float
    var rayBundleFootprintClamp: Float
    var coolAbsorptionMode: UInt32
    var coolDustToGas: Float
    var coolDustKappaV: Float
    var coolDustBeta: Float
    var coolDustTSub: Float
    var coolDustTWidth: Float
    var coolGasKappa0: Float
    var coolGasNuSlope: Float
    var coolClumpStrength: Float
    var visibleSynchScale: Float
    var thinPhotosphereEnabled: UInt32
    var thinRadialTaperEnabled: UInt32
    var thinHOverRBase: Float
    var thinHOverRInner: Float
    var thinHOverROuter: Float
    var thinWeightPowerEmission: Float
    var thinWeightPowerAbsorption: Float
    var thinLimbLawMode: UInt32   // 0 = bolometric-linear-v1, 1 = grey-eddington-mono-v1 (was Float padding; same size)
    var coronaLayerEnabled: UInt32
    var coronaHOverR: Float
    var coronaWeightPower: Float
    var visibleThermalTransferMode: UInt32
    var grmhdBranchIsolationMode: UInt32
    var grmhdTransportAlphaScale: Float
    var grmhdSmoothEmissionScale: Float
    var grmhdCloudEmissionScale: Float
    var grmhdSmoothWeightMode: UInt32
    // Physics-constrained cinematic disk v1 source controls.
    // A: density exponent, emissivity scale, opacity scale, deterministic seed.
    // B: structure scale, spiral amplitude, spiral pitch, clump contrast.
    // C: hot crescent strength, reserved, reserved, reserved.
    var pcdSourceA: SIMD4<Float>
    var pcdSourceB: SIMD4<Float>
    var pcdSourceC: SIMD4<Float> // x=hotCrescent (KS volume route: --disk-cloud-relief), y=profile-6 debug field selector, z=KS volume kappa_c (0=off), w=KS volume tau0 * column norm
    var motionBlurParams: SIMD4<Float> // x=samples (1=off), y=shutter span in flow-time units
    // Returning-radiation (disk self-irradiation) temperature enhancement E(r):
    // 16-sample lookup, log-r spaced over [returnRadRInM, rOut], computed on the
    // CPU experimental Kerr null-geodesic LUT (ReturningRadiation.swift), default off.
    // T_tot(r) = T_NT(r) * E(r); disabled => E == 1 everywhere.
    var returnRadEnabled: UInt32
    var returnRadRInM: Float          // LUT inner radius (meters)
    var returnRadInvLogSpan: Float    // 1 / ln(rOut/rIn)
    var mriEddyPhysicsVersion: UInt32   // 1 = mri-eddy v1 (default), 2 = calibrated v2 (was Float padding; same size)
    var returnRadLut0: SIMD4<Float>   // E samples 0..3
    var returnRadLut1: SIMD4<Float>   // E samples 4..7
    var returnRadLut2: SIMD4<Float>   // E samples 8..11
    var returnRadLut3: SIMD4<Float>   // E samples 12..15
}

/// Versioned single-event spacetime observer payload consumed by the trace
/// kernels at buffer index 4.  This is deliberately separate from
/// `PackedParams`: camera motion is physical ray-initialization state, not a
/// disk/source or presentation parameter.  Coordinate components use Kerr
/// Boyer-Lindquist order (t,r,theta,phi) in G=c=M=1 units.  The exact-axis
/// flag selects the documented regular local limit patch.
struct ObserverStateV1 {
    /// {version, byteSize, ObserverFrameMode.rawValue, flags}
    var header: SIMD4<UInt32>
    /// {t/M, r/M, theta, phi}
    var eventBL: SIMD4<Float>
    /// Future-directed normalized u^mu.
    var uBL: SIMD4<Float>
    /// Right-handed camera-rest axes: right, up, back.
    var eRightBL: SIMD4<Float>
    var eUpBL: SIMD4<Float>
    var eBackBL: SIMD4<Float>
    /// {M_BH/M_sun, chi, r_g [m], t_g [s]}. Solar-mass normalization keeps
    /// stellar through SMBH masses finite in the binary32 GPU payload.
    var scales: SIMD4<Float>
    /// {tau/M, |u.u+1|, beta^2, handedness}. Single-event custom boosts use
    /// their declared boost base. Worldline samples use the static
    /// Schwarzschild or ZAMO Kerr reference at the same event.
    var diagnostics: SIMD4<Float>
}

/// Versioned proper-time shutter schedule.  The header is bound at trace
/// buffer index 6 and the tightly packed `ObserverWorldlineSampleV1` array at
/// index 7.  Keeping the schedule outside `PackedParams` and
/// `GRMHDPhysicalUnitsV1` prevents camera motion from changing either source
/// controls or the audited buffer-5 unit bridge.
struct ObserverWorldlineHeaderV1 {
    /// {version, byteSize, flags, samplesPerRow}
    var header: SIMD4<UInt32>
    /// {totalSamples, rowCount, rowStride, sampleByteSize}
    var layout: SIMD4<UInt32>
    /// {tauOpen/M, tauClose/M, rollingRowDelay/M, shutterDuration/M}.
    /// An instantaneous event has zero duration; its normalized timing weight
    /// remains one without inventing a nonzero physical proper-time weight.
    var properTime: SIMD4<Float>
    /// {max |u.u+1|, max Gram error, max orientation drift, max packed Gram}
    var diagnostics: SIMD4<Float>
}

/// One already-integrated observation event.  The host evaluates the
/// worldline and parallel/Fermi-Walker attitude in binary64, then packs the
/// exact state used to launch this shutter sample's primary ray.
struct ObserverWorldlineSampleV1 {
    var observer: ObserverStateV1
    /// {tau/M, coordinate time/M, proper-time weight/M, normalized weight}
    var timing: SIMD4<Float>
    /// {row, sampleInRow, transportMode, flags}
    var indices: SIMD4<UInt32>
}

/// Validation-only per-ray emission-event export for OBS-SLOWLIGHT-TIME-1.
/// This is a separate buffer-9/file schema and does not resize or reinterpret
/// PackedParams, ObserverStateV1, ObserverWorldlineSampleV1, or CollisionInfo.
struct ObserverSlowLightRayRecordV1 {
    /// {t_obs/M, signed Delta t_ray/M, t_emit/M, fixture gain}.
    var timing: SIMD4<Float>
    /// {r_emit/M, theta_emit, phi_emit, g}; source hits only.
    var hit: SIMD4<Float>
    /// {pixelX, pixelY, sampleInRow, RayTerminalStatus.rawValue}
    var indices: SIMD4<UInt32>
}

/// Shared-memory mirror of the opt-in Metal schedule-consumption readback.
struct ObserverWorldlineReadbackV1 {
    var header: SIMD4<UInt32>
    var layout: SIMD4<UInt32>
    var properTime: SIMD4<Float>
    var diagnostics: SIMD4<Float>
    var firstEvent: SIMD4<Float>
    var firstVelocity: SIMD4<Float>
    var firstRight: SIMD4<Float>
    var firstUp: SIMD4<Float>
    var firstBack: SIMD4<Float>
    var firstTiming: SIMD4<Float>
    var lastEvent: SIMD4<Float>
    var lastVelocity: SIMD4<Float>
    var lastRight: SIMD4<Float>
    var lastUp: SIMD4<Float>
    var lastBack: SIMD4<Float>
    var lastTiming: SIMD4<Float>
}

/// Additive Cartesian ingoing Kerr--Schild observer ABI used only by the
/// explicit KS-OBS-WL-1c-METAL diagnostic. It is intentionally distinct from
/// `ObserverStateV1`; no production ray-launch buffer is reinterpreted.
struct ObserverStateKSV2 {
    /// {version=2, byteSize=128, flags=0, reserved=0}
    var header: SIMD4<UInt32>
    /// Contravariant Cartesian ingoing-KS {T,x,y,z}, G=c=M=1.
    var eventKS: SIMD4<Float>
    var uKS: SIMD4<Float>
    var rightKS: SIMD4<Float>
    var upKS: SIMD4<Float>
    var backKS: SIMD4<Float>
    /// {massSolar, chi=a/M, r_g, t_g}; the fixed diagnostic corpus uses unit
    /// scale lanes and never exposes these as physical calibration evidence.
    var scales: SIMD4<Float>
    /// {tau/M, |u.u+1|, Gram residual, handedness}.
    var diagnostics: SIMD4<Float>
}

/// Header for the diagnostic-only KS V2 checkpoint schedule.
struct ObserverWorldlineHeaderKSV2 {
    /// {version=2, byteSize=64, flags=0, reserved=0}
    var header: SIMD4<UInt32>
    /// {totalSamples, spinRows=5, checkpointsPerSpin=3, sampleByteSize=160}
    var layout: SIMD4<UInt32>
    /// {minimum tau/M, maximum tau/M, zero, zero}
    var properTime: SIMD4<Float>
    /// {max |u.u+1|, max Gram, max |handedness-1|, max packed Gram}
    var diagnostics: SIMD4<Float>
}

/// One fixed validation checkpoint. This ABI is uploaded only by the explicit
/// diagnostic and is never bound to a trace kernel.
struct ObserverWorldlineSampleKSV2 {
    var observer: ObserverStateKSV2
    /// {tau/M, T/M, proper-time weight=0, normalized diagnostic weight=1}
    var timing: SIMD4<Float>
    /// {spin corpus index, checkpoint index, parallel transport=1, flags=0}
    var indices: SIMD4<UInt32>
}

/// Per-event actual-Metal output. Canonical momentum is independently
/// reconstructed by lowering the packed observer velocity in the KS metric.
struct ObserverWorldlineReadbackEventKSV2 {
    /// {version=1, byteSize=192, event index, status}
    var header: SIMD4<UInt32>
    var eventKS: SIMD4<Float>
    var canonicalP: SIMD4<Float>
    var uKS: SIMD4<Float>
    var rightKS: SIMD4<Float>
    var upKS: SIMD4<Float>
    var backKS: SIMD4<Float>
    /// {r/M, 2H+1, P_T+1, L_z}
    var invariants0: SIMD4<Float>
    /// {u.u+1, Gram max, handedness, future slice gamma}
    var invariants1: SIMD4<Float>
    var timing: SIMD4<Float>
    var indices: SIMD4<UInt32>
    /// Exact-bit digest over all 160 uploaded sample bytes.
    var sampleDigest: SIMD4<UInt32>
}

enum ObserverWorldlineFlags {
    static let valid: UInt32 = 1 << 0
    static let fastLight: UInt32 = 1 << 1
    static let globalShutter: UInt32 = 1 << 2
    static let rollingShutter: UInt32 = 1 << 3
    static let instantaneous: UInt32 = 1 << 4
    static let primaryRayRetrace: UInt32 = 1 << 5
    static let noReorthonormalization: UInt32 = 1 << 6
    /// Evaluate an admitted time-dependent source at the signed null-geodesic
    /// emission event rather than at one frozen observer-independent time.
    /// Fast-light and slow-light are mutually exclusive.
    static let slowLight: UInt32 = 1 << 7
    /// Validation-only, spatially uniform source clock used to prove the
    /// signed emission-time plumbing. It is never a physical disk model.
    static let periodicTimeFixture: UInt32 = 1 << 8
    /// Bind and export one validation-only emission-event record per actual
    /// worldline shutter ray. Valid only with slow-light.
    static let slowLightReadback: UInt32 = 1 << 9
}

/// Counter layout shared by the traced-ray kernels and host without changing
/// a public payload ABI. Lane 0 remains the historical *pixel* hit count.
/// Lanes 1...7 count terminal statuses 0...6 for every actual primary/subray;
/// lane 8 counts schedule or hit/status consistency failures. Pixel hits and
/// traced rays are deliberately separate quantities (SSAA must not collapse
/// four terminal events into one pixel).
enum ObserverWorldlineCounterLayout {
    static let hitPixels = 0
    static let terminalBase = 1
    static let scheduleInvalidPixels = 8
    static let consistencyFailureRays = 8
    static let count = 9
}

enum ObserverTransportMode: UInt32 {
    case parallel = 1
    case fermiWalker = 2
}

/// Versioned physical-unit normalization for imported GRMHD volumes.  This is
/// a separate trace-kernel constant buffer (index 5); it must not enlarge or
/// reinterpret `PackedParams`.  Values are binary32 only after the host has
/// recomputed the physicalUnitsV1 equations in binary64, verified the volume
/// SHA-256 provenance, and checked that every positive scale is representable.
///
/// This payload is deliberately *not* an absolute-radiance contract.  The
/// current synchrotron normalization and electron-distribution prescription
/// remain diagnostic surrogates, so no flag grants an absolute-flux claim.
struct GRMHDPhysicalUnitsV1 {
    /// {version, byteSize, flags, provenanceKind}
    var header: SIMD4<UInt32>
    /// {r_g [m], t_g [s], rho_0 [g cm^-3], B_0 [gauss]}
    var scales0: SIMD4<Float>
    /// {n_e0 [cm^-3], M/M_sun, Mdot [g s^-1], Mdot/Mdot_Edd}.
    /// The last two lanes are exact zero for either direct normalization.
    var scales1: SIMD4<Float>
    /// {mu_e, mdot_code, eta, hydrogen mass fraction X}. mdot_code and eta
    /// are exact zero for either direct normalization.
    var inputs: SIMD4<Float>
    /// SHA-256 of the exact metadata sidecar bytes, stored as eight big-endian
    /// UInt32 words.  The sidecar in turn contains the verified vol0/vol1 hashes.
    var provenanceHash0: SIMD4<UInt32>
    var provenanceHash1: SIMD4<UInt32>
}

/// Native FMKS grid contract for `diskVolumeFormat == 2`.  This is a separate
/// trace-kernel constant buffer at index 8: the stable 768-byte `PackedParams`
/// and 96-byte physical-unit bridge must not be enlarged or reinterpreted.
/// The two uploaded textures contain the original HARM primitives in C order
/// `(x1,x2,x3,float4)`, exposed to Metal as width=x3, height=x2, depth=x1.
struct GRMHDNativeGridV1 {
    /// {version=1, byteSize=128, flags, provenanceKind}
    var header: SIMD4<UInt32>
    /// {n1, n2, n3, primitiveOrderVersion=1}
    var layout: SIMD4<UInt32>
    /// {startx1, startx2, startx3, sourceSpin}
    var gridStart: SIMD4<Float>
    /// {dx1, dx2, dx3, rToRs}
    var gridStep: SIMD4<Float>
    /// {hslope, mksSmooth, polyAlpha, polyXt}
    var fmks: SIMD4<Float>
    /// {gammaFluid, Rlow, Rhigh, betaCritical}
    var closure: SIMD4<Float>
    /// {gammaElectron, gammaIon, mp/me, polyNorm}
    var constants: SIMD4<Float>
    /// {x1CenterMin, x1CenterMax, x2CenterMin, x2CenterMax}
    var support: SIMD4<Float>
}

enum GRMHDNativeGridFlags {
    static let valid: UInt32 = 1 << 0
    static let fmks: UInt32 = 1 << 1
    static let sphericalKS: UInt32 = 1 << 2
    static let uniformSingleLevel: UInt32 = 1 << 3
    static let periodicX3: UInt32 = 1 << 4
    static let fastLight: UInt32 = 1 << 5
    static let primitiveFirstClosure: UInt32 = 1 << 6
    static let metadataSHA256Bound: UInt32 = 1 << 7
}

enum GRMHDNativeGridProvenanceKind {
    static let metadataAndVolumeSHA256: UInt32 = 1
}

extension GRMHDNativeGridV1 {
    static var invalid: GRMHDNativeGridV1 {
        GRMHDNativeGridV1(
            header: SIMD4<UInt32>(1, 128, 0, 0),
            layout: .zero,
            gridStart: .zero,
            gridStep: .zero,
            fmks: .zero,
            closure: .zero,
            constants: .zero,
            support: .zero
        )
    }
}

/// Shared-memory mirror of the opt-in Metal scale-consumption readback.
struct GRMHDPhysicalUnitsReadbackV1 {
    var header: SIMD4<UInt32>
    var scales0: SIMD4<Float>
    var scales1: SIMD4<Float>
    var inputs: SIMD4<Float>
    var provenanceHash0: SIMD4<UInt32>
    var provenanceHash1: SIMD4<UInt32>
    /// {rho_cgs(code rho=1), B_gauss(code B=1), ne_cm^-3(code ne=1), m(1 r_g)}
    var consumedScales: SIMD4<Float>
}

enum GRMHDPhysicalUnitsFlags {
    static let valid: UInt32 = 1 << 0
    static let calibrated: UInt32 = 1 << 1
    static let volumeSHA256Verified: UInt32 = 1 << 2
    static let metadataPathBound: UInt32 = 1 << 3
    static let sourceFieldsFaithful: UInt32 = 1 << 4
    static let diagnosticOnly: UInt32 = 1 << 5
    static let scaleBridgeConsumedByMetal: UInt32 = 1 << 6
    /// The sidecar proves an unmodified exact HARM utilde/CT-B closure at each
    /// stored output texel.  Metal subsequently trilinearly samples those
    /// derived beta/B texels; this bit does not claim runtime-native primitive
    /// interpolation or sampled-field identity with an external GRRT code.
    static let exactPrimitiveVectors: UInt32 = 1 << 7
    /// Exactly one normalization-basis bit is mandatory on every calibrated
    /// payload.  The bits distinguish equal-valued rho0 payloads whose physical
    /// provenance (Mdot, direct rho0, or direct M_unit) is not interchangeable.
    static let normalizationMdotDerived: UInt32 = 1 << 8
    static let normalizationDirectRho0: UInt32 = 1 << 9
    static let normalizationDirectMUnit: UInt32 = 1 << 10
    /// The uploaded textures retain native HARM primitives and Metal performs
    /// one common interpolation followed by vector/electron closure at every
    /// radiative-transfer sample.  This is mutually exclusive with bit 7,
    /// whose meaning remains derived beta/B closure at stored output texels.
    static let runtimeNativePrimitiveSampling: UInt32 = 1 << 11
}

enum GRMHDPhysicalUnitsNormalizationBasis {
    static let mask = GRMHDPhysicalUnitsFlags.normalizationMdotDerived |
        GRMHDPhysicalUnitsFlags.normalizationDirectRho0 |
        GRMHDPhysicalUnitsFlags.normalizationDirectMUnit

    static func name(for flags: UInt32) -> String? {
        switch flags & mask {
        case GRMHDPhysicalUnitsFlags.normalizationMdotDerived:
            return "mdot-derived"
        case GRMHDPhysicalUnitsFlags.normalizationDirectRho0:
            return "direct-density-scale"
        case GRMHDPhysicalUnitsFlags.normalizationDirectMUnit:
            return "direct-mass-unit"
        default:
            return nil
        }
    }

    /// Host mirror of the Metal validation contract.  Direct normalizations
    /// encode unavailable Mdot, Mdot/Mdot_Edd, mdot_code, and eta as exact
    /// binary32 zero; a tiny positive sentinel would falsely assert presence.
    static func scalarContractValid(_ payload: GRMHDPhysicalUnitsV1) -> Bool {
        let common = payload.scales0.x.isFinite && payload.scales0.x > 0 &&
            payload.scales0.y.isFinite && payload.scales0.y > 0 &&
            payload.scales0.z.isFinite && payload.scales0.z > 0 &&
            payload.scales0.w.isFinite && payload.scales0.w > 0 &&
            payload.scales1.x.isFinite && payload.scales1.x > 0 &&
            payload.scales1.y.isFinite && payload.scales1.y > 0 &&
            payload.scales1.z.isFinite && payload.scales1.w.isFinite &&
            payload.inputs.x.isFinite && payload.inputs.x > 0 &&
            payload.inputs.y.isFinite && payload.inputs.z.isFinite &&
            payload.inputs.w.isFinite && payload.inputs.w >= 0 && payload.inputs.w <= 1
        guard common else { return false }

        switch payload.header.z & mask {
        case GRMHDPhysicalUnitsFlags.normalizationMdotDerived:
            return payload.scales1.z > 0 && payload.scales1.w > 0 &&
                payload.inputs.y > 0 && payload.inputs.z > 0 && payload.inputs.z < 1
        case GRMHDPhysicalUnitsFlags.normalizationDirectRho0,
             GRMHDPhysicalUnitsFlags.normalizationDirectMUnit:
            return payload.scales1.z == 0 && payload.scales1.w == 0 &&
                payload.inputs.y == 0 && payload.inputs.z == 0
        default:
            return false
        }
    }
}

enum GRMHDPhysicalUnitsProvenanceKind {
    static let none: UInt32 = 0
    static let metadataAndVolumeSHA256: UInt32 = 1
}

extension GRMHDPhysicalUnitsV1 {
    static var diagnosticCodeUnitDefault: GRMHDPhysicalUnitsV1 {
        GRMHDPhysicalUnitsV1(
            header: SIMD4<UInt32>(
                1, 96,
                GRMHDPhysicalUnitsFlags.valid | GRMHDPhysicalUnitsFlags.diagnosticOnly,
                GRMHDPhysicalUnitsProvenanceKind.none
            ),
            // Finite positive sentinels keep the ABI self-validating.  Metal
            // ignores these scales unless the calibrated flag is also present.
            scales0: SIMD4<Float>(1, 1, 1, 1),
            scales1: SIMD4<Float>(1, 1, 1, 1),
            inputs: SIMD4<Float>(1, 1, 1, 0.7),
            provenanceHash0: .zero,
            provenanceHash1: .zero
        )
    }
}

enum ObserverFrameMode: UInt32 {
    case staticCoordinate = 1
    case zamo = 2
    case circularPrograde = 3
    case circularRetrograde = 4
    case customLocalBoost = 5
    case radialFreefall = 6
    case customCircularAccelerated = 7
}

enum ObserverStateFlags {
    static let valid: UInt32 = 1 << 0
    static let boyerLindquist: UInt32 = 1 << 1
    static let legacyDefaultAdapter: UInt32 = 1 << 2
    static let exactAxisLimitPatch: UInt32 = 1 << 3
    static let customBoostBaseZAMO: UInt32 = 1 << 4
    static let rayInitializationDiagnostic: UInt32 = 1 << 5
    static let schwarzschildInvariantDiagnostic: UInt32 = 1 << 6
}

struct CollisionInfo {
    var hit: UInt32
    var ct: Float
    var T: Float
    var terminalStatus: UInt32
    var v_disk: SIMD4<Float>
    var direct_world: SIMD4<Float>
    var noise: Float
    var emit_r_norm: Float
    var emit_phi: Float
    var emit_z_norm: Float
}

/// Stable renderer ABI values for the terminal state of one production ray.
/// Keep these raw values synchronized with `RayTerminalStatus*` in gr_math.metal.
enum RayTerminalStatus: UInt32 {
    case unset = 0
    case diskHit = 1
    case horizonCapture = 2
    case outerEscape = 3
    case invalidState = 4
    case stepLimit = 5
    case adaptiveRejectLimit = 6
}

// 2xfloat4 (32-byte) lite collision payload for linear32 path.
struct CollisionLite32 {
    var vDiskXYZ_T: SIMD4<Float>
    var noise_dirOct_hit: SIMD4<Float>
}

struct ExposureSample {
    var T: Float
    var vDisk: SIMD3<Float>
    var direct: SIMD3<Float>
    var noise: Float
}

struct ComposeParams {
    var tileWidth: UInt32
    var tileHeight: UInt32
    var downsample: UInt32
    var outTileWidth: UInt32
    var outTileHeight: UInt32
    var srcOffsetX: UInt32
    var srcOffsetY: UInt32
    var outOffsetX: UInt32
    var outOffsetY: UInt32
    var fullInputWidth: UInt32
    var fullInputHeight: UInt32
    var exposure: Float
    var dither: Float
    var innerEdgeMult: Float
    var spectralStep: Float
    var cloudQ10: Float
    var cloudInvSpan: Float
    var look: UInt32
    var spectralEncoding: UInt32
    var precisionMode: UInt32
    var analysisMode: UInt32
    var cloudBins: UInt32
    var lumBins: UInt32
    var lumLogMin: Float
    var lumLogMax: Float
    var cameraModel: UInt32
    var cameraPsfSigmaPx: Float
    var cameraReadNoise: Float
    var cameraShotNoise: Float
    var cameraFlareStrength: Float
    var backgroundMode: UInt32
    var backgroundStarDensity: Float
    var backgroundStarStrength: Float
    var backgroundNebulaStrength: Float
    var preserveHighlightColor: UInt32
    var diskNoiseModel: UInt32
    var cameraProfile: UInt32
    var realismProfile: UInt32
    var cameraFlags: UInt32
    var cameraSceneR: SIMD4<Float>
    var cameraSceneG: SIMD4<Float>
    var cameraSceneB: SIMD4<Float>
    var cameraDisplayR: SIMD4<Float>
    var cameraDisplayG: SIMD4<Float>
    var cameraDisplayB: SIMD4<Float>
    var cameraSensorParams: SIMD4<Float>
    var cameraNoiseParams: SIMD4<Float>
    var cameraColorParams: SIMD4<Float>
    var cameraGlareParams: SIMD4<Float>
    // x = adaptation luminance cd/m^2 (0 = physiological eye disabled),
    // y = absolute luminance per CIE-Y unit after exposure, z = white anchor
    // multiple of adaptation, w = reserved.
    var eyeParams: SIMD4<Float> = .zero
    // x = photoelectrons at saturation, y = read noise electrons, z = PRNU
    // fraction, w > 0.5 = physical photon noise enabled.
    var cameraPhotonParams: SIMD4<Float> = .zero
    // x = spike energy fraction, y = spike count, z = rotation radians,
    // w = core falloff scale in pixels.
    var cameraDiffractionParams: SIMD4<Float> = .zero
    // Catalog starfield (sky-star-catalog-v1). skyCatalogAddress is the GPU
    // address of the resident catalog buffer (0 = hash starfield); layout
    // x = star count, y = cells per cube face edge, z = cellSum offset,
    // w = starDirFlux offset (float4 units from the file start).
    var skyCatalogLayout: SIMD4<UInt32> = .zero
    var skyCatalogAddress: UInt64 = 0
    var skyCatalogStarColorOffset: UInt32 = 0
    var skyCatalogGain: Float = 0
    // Mirrors Params.diskPrecisionTexture for the GRMHD (FC3) visible cloud
    // texture in the compose cloud resolve.
    var diskPrecisionTexture: Float = 0
    // Camera bloom (interpreter): strength (0 = off) and core radius in
    // output pixels; read only by the full-frame compose pyramid routes.
    var cameraBloomStrength: Float = 0
    var cameraBloomRadiusPx: Float = 0
}

struct ComposeSolveParams {
    var cloudQuantileLow: Float
    var cloudQuantileHigh: Float
    var lumQuantile: Float
    var targetWhite: Float
    var pFloor: Float
    var lumMidQuantile: Float
    var targetMid: Float
    var maxExposureBoost: Float
}

struct ComposeSolveResult {
    var cloudQ10: Float
    var cloudQ90: Float
    var p50: Float
    var p995: Float
    var exposure: Float
    var pMid: Float
    var cloudSamples: UInt32
    var lumSamples: UInt32
}

func printPackedParamsLayout() {
    print("PackedParams.layout size=\(MemoryLayout<PackedParams>.size) stride=\(MemoryLayout<PackedParams>.stride) align=\(MemoryLayout<PackedParams>.alignment)")
    print("CollisionInfo.layout size=\(MemoryLayout<CollisionInfo>.size) stride=\(MemoryLayout<CollisionInfo>.stride) align=\(MemoryLayout<CollisionInfo>.alignment)")
    print("CollisionLite32.layout size=\(MemoryLayout<CollisionLite32>.size) stride=\(MemoryLayout<CollisionLite32>.stride) align=\(MemoryLayout<CollisionLite32>.alignment)")
    print("ComposeParams.layout size=\(MemoryLayout<ComposeParams>.size) stride=\(MemoryLayout<ComposeParams>.stride) align=\(MemoryLayout<ComposeParams>.alignment)")
    print("ComposeSolveParams.layout size=\(MemoryLayout<ComposeSolveParams>.size) stride=\(MemoryLayout<ComposeSolveParams>.stride) align=\(MemoryLayout<ComposeSolveParams>.alignment)")
    print("ComposeSolveResult.layout size=\(MemoryLayout<ComposeSolveResult>.size) stride=\(MemoryLayout<ComposeSolveResult>.stride) align=\(MemoryLayout<ComposeSolveResult>.alignment)")
    print("ObserverStateV1.layout size=\(MemoryLayout<ObserverStateV1>.size) stride=\(MemoryLayout<ObserverStateV1>.stride) align=\(MemoryLayout<ObserverStateV1>.alignment)")
    print("ObserverWorldlineHeaderV1.layout size=\(MemoryLayout<ObserverWorldlineHeaderV1>.size) stride=\(MemoryLayout<ObserverWorldlineHeaderV1>.stride) align=\(MemoryLayout<ObserverWorldlineHeaderV1>.alignment)")
    print("ObserverWorldlineSampleV1.layout size=\(MemoryLayout<ObserverWorldlineSampleV1>.size) stride=\(MemoryLayout<ObserverWorldlineSampleV1>.stride) align=\(MemoryLayout<ObserverWorldlineSampleV1>.alignment)")
    print("ObserverWorldlineReadbackV1.layout size=\(MemoryLayout<ObserverWorldlineReadbackV1>.size) stride=\(MemoryLayout<ObserverWorldlineReadbackV1>.stride) align=\(MemoryLayout<ObserverWorldlineReadbackV1>.alignment)")
    print("ObserverStateKSV2.layout size=\(MemoryLayout<ObserverStateKSV2>.size) stride=\(MemoryLayout<ObserverStateKSV2>.stride) align=\(MemoryLayout<ObserverStateKSV2>.alignment)")
    print("ObserverWorldlineHeaderKSV2.layout size=\(MemoryLayout<ObserverWorldlineHeaderKSV2>.size) stride=\(MemoryLayout<ObserverWorldlineHeaderKSV2>.stride) align=\(MemoryLayout<ObserverWorldlineHeaderKSV2>.alignment)")
    print("ObserverWorldlineSampleKSV2.layout size=\(MemoryLayout<ObserverWorldlineSampleKSV2>.size) stride=\(MemoryLayout<ObserverWorldlineSampleKSV2>.stride) align=\(MemoryLayout<ObserverWorldlineSampleKSV2>.alignment)")
    print("ObserverWorldlineReadbackEventKSV2.layout size=\(MemoryLayout<ObserverWorldlineReadbackEventKSV2>.size) stride=\(MemoryLayout<ObserverWorldlineReadbackEventKSV2>.stride) align=\(MemoryLayout<ObserverWorldlineReadbackEventKSV2>.alignment)")
    print("ObserverSlowLightRayRecordV1.layout size=\(MemoryLayout<ObserverSlowLightRayRecordV1>.size) stride=\(MemoryLayout<ObserverSlowLightRayRecordV1>.stride) align=\(MemoryLayout<ObserverSlowLightRayRecordV1>.alignment)")
    print("GRMHDPhysicalUnitsV1.layout size=\(MemoryLayout<GRMHDPhysicalUnitsV1>.size) stride=\(MemoryLayout<GRMHDPhysicalUnitsV1>.stride) align=\(MemoryLayout<GRMHDPhysicalUnitsV1>.alignment)")
    print("GRMHDPhysicalUnitsReadbackV1.layout size=\(MemoryLayout<GRMHDPhysicalUnitsReadbackV1>.size) stride=\(MemoryLayout<GRMHDPhysicalUnitsReadbackV1>.stride) align=\(MemoryLayout<GRMHDPhysicalUnitsReadbackV1>.alignment)")
    print("GRMHDNativeGridV1.layout size=\(MemoryLayout<GRMHDNativeGridV1>.size) stride=\(MemoryLayout<GRMHDNativeGridV1>.stride) align=\(MemoryLayout<GRMHDNativeGridV1>.alignment)")
    let offsets = packedParamsCriticalOffsets()
    for key in offsets.keys.sorted() {
        if let value = offsets[key] {
            print("PackedParams.offset \(key)=\(value)")
        }
    }
}

func dumpPackedParams(_ params: inout PackedParams, to path: String) throws {
    let url = URL(fileURLWithPath: path)
    let data = withUnsafeBytes(of: &params) { Data($0) }
    try data.write(to: url)
}

func validatePackedParamsABIOrThrow() throws {
    let expectedSize = 768
    let expectedStride = 768
    let expectedAlignment = 16
    let expectedComposeSize = 412
    let expectedComposeStride = 416
    let expectedComposeAlignment = 16
    let expectedObserverSize = 128
    let expectedObserverStride = 128
    let expectedObserverAlignment = 16
    let expectedWorldlineHeaderSize = 64
    let expectedWorldlineSampleSize = 160
    let expectedWorldlineReadbackSize = 256
    let expectedKSObserverSize = 128
    let expectedKSWorldlineHeaderSize = 64
    let expectedKSWorldlineSampleSize = 160
    let expectedKSWorldlineReadbackEventSize = 192
    let expectedSlowLightRayRecordSize = 48
    let expectedGRMHDUnitsSize = 96
    let expectedGRMHDUnitsStride = 96
    let expectedGRMHDUnitsAlignment = 16
    let expectedGRMHDReadbackSize = 112
    let expectedGRMHDReadbackStride = 112
    let expectedGRMHDReadbackAlignment = 16
    let expectedGRMHDNativeGridSize = 128
    let expectedGRMHDNativeGridStride = 128
    let expectedGRMHDNativeGridAlignment = 16
    let expectedOffsets: [String: Int] = [
        "camPos": 32,
        "rs": 100,
        "metric": 140,
        "diskPhysicsMode": 276,
        "diskPrecisionTexture": 296,
        "diskVolumeMode": 332,
        "visibleMode": 436,
        "visibleEmissionModel": 484,
        "coolAbsorptionMode": 508,
        "visibleSynchScale": 544,
        "thinPhotosphereEnabled": 548,
        "coronaLayerEnabled": 580,
        "visibleThermalTransferMode": 592,
        "grmhdBranchIsolationMode": 596,
        "grmhdSmoothWeightMode": 612,
        "pcdSourceA": 624,
        "pcdSourceB": 640,
        "pcdSourceC": 656,
        "motionBlurParams": 672,
        "returnRadEnabled": 688,
        "returnRadLut0": 704,
    ]
    guard MemoryLayout<PackedParams>.size == expectedSize else {
        throw NSError(domain: "Blackhole", code: 101, userInfo: [NSLocalizedDescriptionKey: "PackedParams size changed: \(MemoryLayout<PackedParams>.size) != \(expectedSize)"])
    }
    guard MemoryLayout<PackedParams>.stride == expectedStride else {
        throw NSError(domain: "Blackhole", code: 102, userInfo: [NSLocalizedDescriptionKey: "PackedParams stride changed: \(MemoryLayout<PackedParams>.stride) != \(expectedStride)"])
    }
    guard MemoryLayout<PackedParams>.alignment == expectedAlignment else {
        throw NSError(domain: "Blackhole", code: 103, userInfo: [NSLocalizedDescriptionKey: "PackedParams alignment changed: \(MemoryLayout<PackedParams>.alignment) != \(expectedAlignment)"])
    }
    let actualOffsets = packedParamsCriticalOffsets()
    for (name, expected) in expectedOffsets {
        guard actualOffsets[name] == expected else {
            throw NSError(domain: "Blackhole", code: 104, userInfo: [NSLocalizedDescriptionKey: "PackedParams offset \(name) changed: \(String(describing: actualOffsets[name])) != \(expected)"])
        }
    }
    guard MemoryLayout<CollisionInfo>.stride == 64 else {
        throw NSError(domain: "Blackhole", code: 105, userInfo: [NSLocalizedDescriptionKey: "CollisionInfo stride changed: \(MemoryLayout<CollisionInfo>.stride)"])
    }
    guard MemoryLayout<CollisionLite32>.stride == 32 else {
        throw NSError(domain: "Blackhole", code: 106, userInfo: [NSLocalizedDescriptionKey: "CollisionLite32 stride changed: \(MemoryLayout<CollisionLite32>.stride)"])
    }
    guard MemoryLayout<ComposeParams>.size == expectedComposeSize else {
        throw NSError(domain: "Blackhole", code: 107, userInfo: [NSLocalizedDescriptionKey: "ComposeParams size changed: \(MemoryLayout<ComposeParams>.size) != \(expectedComposeSize)"])
    }
    guard MemoryLayout<ComposeParams>.stride == expectedComposeStride else {
        throw NSError(domain: "Blackhole", code: 108, userInfo: [NSLocalizedDescriptionKey: "ComposeParams stride changed: \(MemoryLayout<ComposeParams>.stride) != \(expectedComposeStride)"])
    }
    guard MemoryLayout<ComposeParams>.alignment == expectedComposeAlignment else {
        throw NSError(domain: "Blackhole", code: 109, userInfo: [NSLocalizedDescriptionKey: "ComposeParams alignment changed: \(MemoryLayout<ComposeParams>.alignment) != \(expectedComposeAlignment)"])
    }
    let composeOffsets = composeParamsCriticalOffsets()
    let expectedComposeOffsets: [String: Int] = [
        "cameraFlags": 152,
        "cameraSceneR": 160,
        "cameraGlareParams": 304,
        "eyeParams": 320,
        "cameraPhotonParams": 336,
        "cameraDiffractionParams": 352,
        "skyCatalogLayout": 368,
        "skyCatalogAddress": 384,
        "skyCatalogStarColorOffset": 392,
        "skyCatalogGain": 396,
        "diskPrecisionTexture": 400,
        "cameraBloomStrength": 404,
        "cameraBloomRadiusPx": 408,
    ]
    for (name, expected) in expectedComposeOffsets {
        guard composeOffsets[name] == expected else {
            throw NSError(domain: "Blackhole", code: 110, userInfo: [NSLocalizedDescriptionKey: "ComposeParams offset \(name) changed: \(String(describing: composeOffsets[name])) != \(expected)"])
        }
    }
    guard MemoryLayout<ObserverStateV1>.size == expectedObserverSize else {
        throw NSError(domain: "Blackhole", code: 111, userInfo: [NSLocalizedDescriptionKey: "ObserverStateV1 size changed: \(MemoryLayout<ObserverStateV1>.size) != \(expectedObserverSize)"])
    }
    guard MemoryLayout<ObserverStateV1>.stride == expectedObserverStride else {
        throw NSError(domain: "Blackhole", code: 112, userInfo: [NSLocalizedDescriptionKey: "ObserverStateV1 stride changed: \(MemoryLayout<ObserverStateV1>.stride) != \(expectedObserverStride)"])
    }
    guard MemoryLayout<ObserverStateV1>.alignment == expectedObserverAlignment else {
        throw NSError(domain: "Blackhole", code: 113, userInfo: [NSLocalizedDescriptionKey: "ObserverStateV1 alignment changed: \(MemoryLayout<ObserverStateV1>.alignment) != \(expectedObserverAlignment)"])
    }
    let observerOffsets: [String: Int] = [
        "header": MemoryLayout<ObserverStateV1>.offset(of: \ObserverStateV1.header) ?? -1,
        "eventBL": MemoryLayout<ObserverStateV1>.offset(of: \ObserverStateV1.eventBL) ?? -1,
        "uBL": MemoryLayout<ObserverStateV1>.offset(of: \ObserverStateV1.uBL) ?? -1,
        "eRightBL": MemoryLayout<ObserverStateV1>.offset(of: \ObserverStateV1.eRightBL) ?? -1,
        "eUpBL": MemoryLayout<ObserverStateV1>.offset(of: \ObserverStateV1.eUpBL) ?? -1,
        "eBackBL": MemoryLayout<ObserverStateV1>.offset(of: \ObserverStateV1.eBackBL) ?? -1,
        "scales": MemoryLayout<ObserverStateV1>.offset(of: \ObserverStateV1.scales) ?? -1,
        "diagnostics": MemoryLayout<ObserverStateV1>.offset(of: \ObserverStateV1.diagnostics) ?? -1,
    ]
    let expectedObserverOffsets = [
        "header": 0, "eventBL": 16, "uBL": 32, "eRightBL": 48,
        "eUpBL": 64, "eBackBL": 80, "scales": 96, "diagnostics": 112,
    ]
    for (name, expected) in expectedObserverOffsets {
        guard observerOffsets[name] == expected else {
            throw NSError(domain: "Blackhole", code: 114, userInfo: [NSLocalizedDescriptionKey: "ObserverStateV1 offset \(name) changed: \(String(describing: observerOffsets[name])) != \(expected)"])
        }
    }
    guard MemoryLayout<GRMHDPhysicalUnitsV1>.size == expectedGRMHDUnitsSize else {
        throw NSError(domain: "Blackhole", code: 115, userInfo: [NSLocalizedDescriptionKey: "GRMHDPhysicalUnitsV1 size changed: \(MemoryLayout<GRMHDPhysicalUnitsV1>.size) != \(expectedGRMHDUnitsSize)"])
    }
    guard MemoryLayout<GRMHDPhysicalUnitsV1>.stride == expectedGRMHDUnitsStride else {
        throw NSError(domain: "Blackhole", code: 116, userInfo: [NSLocalizedDescriptionKey: "GRMHDPhysicalUnitsV1 stride changed: \(MemoryLayout<GRMHDPhysicalUnitsV1>.stride) != \(expectedGRMHDUnitsStride)"])
    }
    guard MemoryLayout<GRMHDPhysicalUnitsV1>.alignment == expectedGRMHDUnitsAlignment else {
        throw NSError(domain: "Blackhole", code: 117, userInfo: [NSLocalizedDescriptionKey: "GRMHDPhysicalUnitsV1 alignment changed: \(MemoryLayout<GRMHDPhysicalUnitsV1>.alignment) != \(expectedGRMHDUnitsAlignment)"])
    }
    let grmhdUnitsOffsets: [String: Int] = [
        "header": MemoryLayout<GRMHDPhysicalUnitsV1>.offset(of: \GRMHDPhysicalUnitsV1.header) ?? -1,
        "scales0": MemoryLayout<GRMHDPhysicalUnitsV1>.offset(of: \GRMHDPhysicalUnitsV1.scales0) ?? -1,
        "scales1": MemoryLayout<GRMHDPhysicalUnitsV1>.offset(of: \GRMHDPhysicalUnitsV1.scales1) ?? -1,
        "inputs": MemoryLayout<GRMHDPhysicalUnitsV1>.offset(of: \GRMHDPhysicalUnitsV1.inputs) ?? -1,
        "provenanceHash0": MemoryLayout<GRMHDPhysicalUnitsV1>.offset(of: \GRMHDPhysicalUnitsV1.provenanceHash0) ?? -1,
        "provenanceHash1": MemoryLayout<GRMHDPhysicalUnitsV1>.offset(of: \GRMHDPhysicalUnitsV1.provenanceHash1) ?? -1,
    ]
    let expectedGRMHDUnitsOffsets = [
        "header": 0, "scales0": 16, "scales1": 32, "inputs": 48,
        "provenanceHash0": 64, "provenanceHash1": 80,
    ]
    for (name, expected) in expectedGRMHDUnitsOffsets {
        guard grmhdUnitsOffsets[name] == expected else {
            throw NSError(domain: "Blackhole", code: 118, userInfo: [NSLocalizedDescriptionKey: "GRMHDPhysicalUnitsV1 offset \(name) changed: \(String(describing: grmhdUnitsOffsets[name])) != \(expected)"])
        }
    }
    guard MemoryLayout<GRMHDPhysicalUnitsReadbackV1>.size == expectedGRMHDReadbackSize,
          MemoryLayout<GRMHDPhysicalUnitsReadbackV1>.stride == expectedGRMHDReadbackStride,
          MemoryLayout<GRMHDPhysicalUnitsReadbackV1>.alignment == expectedGRMHDReadbackAlignment else {
        throw NSError(domain: "Blackhole", code: 119, userInfo: [NSLocalizedDescriptionKey: "GRMHDPhysicalUnitsReadbackV1 ABI changed"])
    }
    guard MemoryLayout<GRMHDPhysicalUnitsReadbackV1>.offset(of: \GRMHDPhysicalUnitsReadbackV1.consumedScales) == 96 else {
        throw NSError(domain: "Blackhole", code: 120, userInfo: [NSLocalizedDescriptionKey: "GRMHDPhysicalUnitsReadbackV1 consumedScales offset changed"])
    }
    guard MemoryLayout<GRMHDNativeGridV1>.size == expectedGRMHDNativeGridSize,
          MemoryLayout<GRMHDNativeGridV1>.stride == expectedGRMHDNativeGridStride,
          MemoryLayout<GRMHDNativeGridV1>.alignment == expectedGRMHDNativeGridAlignment else {
        throw NSError(domain: "Blackhole", code: 128, userInfo: [NSLocalizedDescriptionKey: "GRMHDNativeGridV1 ABI changed"])
    }
    let nativeGridOffsets: [String: Int] = [
        "header": MemoryLayout<GRMHDNativeGridV1>.offset(of: \GRMHDNativeGridV1.header) ?? -1,
        "layout": MemoryLayout<GRMHDNativeGridV1>.offset(of: \GRMHDNativeGridV1.layout) ?? -1,
        "gridStart": MemoryLayout<GRMHDNativeGridV1>.offset(of: \GRMHDNativeGridV1.gridStart) ?? -1,
        "gridStep": MemoryLayout<GRMHDNativeGridV1>.offset(of: \GRMHDNativeGridV1.gridStep) ?? -1,
        "fmks": MemoryLayout<GRMHDNativeGridV1>.offset(of: \GRMHDNativeGridV1.fmks) ?? -1,
        "closure": MemoryLayout<GRMHDNativeGridV1>.offset(of: \GRMHDNativeGridV1.closure) ?? -1,
        "constants": MemoryLayout<GRMHDNativeGridV1>.offset(of: \GRMHDNativeGridV1.constants) ?? -1,
        "support": MemoryLayout<GRMHDNativeGridV1>.offset(of: \GRMHDNativeGridV1.support) ?? -1,
    ]
    for (name, expected) in [
        "header": 0, "layout": 16, "gridStart": 32, "gridStep": 48,
        "fmks": 64, "closure": 80, "constants": 96, "support": 112,
    ] {
        guard nativeGridOffsets[name] == expected else {
            throw NSError(domain: "Blackhole", code: 130, userInfo: [NSLocalizedDescriptionKey: "GRMHDNativeGridV1 offset \(name) changed"])
        }
    }
    guard GRMHDPhysicalUnitsFlags.normalizationMdotDerived == 1 << 8,
          GRMHDPhysicalUnitsFlags.normalizationDirectRho0 == 1 << 9,
          GRMHDPhysicalUnitsFlags.normalizationDirectMUnit == 1 << 10,
          GRMHDPhysicalUnitsNormalizationBasis.mask == 0x700 else {
        throw NSError(domain: "Blackhole", code: 143, userInfo: [NSLocalizedDescriptionKey: "GRMHD normalization-basis flag ABI changed"])
    }
    guard MemoryLayout<ObserverWorldlineHeaderV1>.size == expectedWorldlineHeaderSize,
          MemoryLayout<ObserverWorldlineHeaderV1>.stride == expectedWorldlineHeaderSize,
          MemoryLayout<ObserverWorldlineHeaderV1>.alignment == 16 else {
        throw NSError(domain: "Blackhole", code: 123, userInfo: [NSLocalizedDescriptionKey: "ObserverWorldlineHeaderV1 ABI changed"])
    }
    guard MemoryLayout<ObserverWorldlineSampleV1>.size == expectedWorldlineSampleSize,
          MemoryLayout<ObserverWorldlineSampleV1>.stride == expectedWorldlineSampleSize,
          MemoryLayout<ObserverWorldlineSampleV1>.alignment == 16,
          MemoryLayout<ObserverWorldlineSampleV1>.offset(of: \ObserverWorldlineSampleV1.timing) == 128,
          MemoryLayout<ObserverWorldlineSampleV1>.offset(of: \ObserverWorldlineSampleV1.indices) == 144 else {
        throw NSError(domain: "Blackhole", code: 124, userInfo: [NSLocalizedDescriptionKey: "ObserverWorldlineSampleV1 ABI changed"])
    }
    guard MemoryLayout<ObserverWorldlineReadbackV1>.size == expectedWorldlineReadbackSize,
          MemoryLayout<ObserverWorldlineReadbackV1>.stride == expectedWorldlineReadbackSize,
          MemoryLayout<ObserverWorldlineReadbackV1>.alignment == 16 else {
        throw NSError(domain: "Blackhole", code: 125, userInfo: [NSLocalizedDescriptionKey: "ObserverWorldlineReadbackV1 ABI changed"])
    }
    guard MemoryLayout<ObserverStateKSV2>.size == expectedKSObserverSize,
          MemoryLayout<ObserverStateKSV2>.stride == expectedKSObserverSize,
          MemoryLayout<ObserverStateKSV2>.alignment == 16,
          MemoryLayout<ObserverStateKSV2>.offset(of: \ObserverStateKSV2.eventKS) == 16,
          MemoryLayout<ObserverStateKSV2>.offset(of: \ObserverStateKSV2.diagnostics) == 112 else {
        throw NSError(domain: "Blackhole", code: 153, userInfo: [
            NSLocalizedDescriptionKey: "ObserverStateKSV2 diagnostic ABI changed"
        ])
    }
    guard MemoryLayout<ObserverWorldlineHeaderKSV2>.size ==
            expectedKSWorldlineHeaderSize,
          MemoryLayout<ObserverWorldlineHeaderKSV2>.stride ==
            expectedKSWorldlineHeaderSize,
          MemoryLayout<ObserverWorldlineHeaderKSV2>.alignment == 16 else {
        throw NSError(domain: "Blackhole", code: 154, userInfo: [
            NSLocalizedDescriptionKey:
                "ObserverWorldlineHeaderKSV2 diagnostic ABI changed"
        ])
    }
    guard MemoryLayout<ObserverWorldlineSampleKSV2>.size ==
            expectedKSWorldlineSampleSize,
          MemoryLayout<ObserverWorldlineSampleKSV2>.stride ==
            expectedKSWorldlineSampleSize,
          MemoryLayout<ObserverWorldlineSampleKSV2>.alignment == 16,
          MemoryLayout<ObserverWorldlineSampleKSV2>.offset(
            of: \ObserverWorldlineSampleKSV2.timing
          ) == 128,
          MemoryLayout<ObserverWorldlineSampleKSV2>.offset(
            of: \ObserverWorldlineSampleKSV2.indices
          ) == 144 else {
        throw NSError(domain: "Blackhole", code: 155, userInfo: [
            NSLocalizedDescriptionKey:
                "ObserverWorldlineSampleKSV2 diagnostic ABI changed"
        ])
    }
    guard MemoryLayout<ObserverWorldlineReadbackEventKSV2>.size ==
            expectedKSWorldlineReadbackEventSize,
          MemoryLayout<ObserverWorldlineReadbackEventKSV2>.stride ==
            expectedKSWorldlineReadbackEventSize,
          MemoryLayout<ObserverWorldlineReadbackEventKSV2>.alignment == 16,
          MemoryLayout<ObserverWorldlineReadbackEventKSV2>.offset(
            of: \ObserverWorldlineReadbackEventKSV2.canonicalP
          ) == 32,
          MemoryLayout<ObserverWorldlineReadbackEventKSV2>.offset(
            of: \ObserverWorldlineReadbackEventKSV2.invariants0
          ) == 112,
          MemoryLayout<ObserverWorldlineReadbackEventKSV2>.offset(
            of: \ObserverWorldlineReadbackEventKSV2.sampleDigest
          ) == 176 else {
        throw NSError(domain: "Blackhole", code: 156, userInfo: [
            NSLocalizedDescriptionKey:
                "ObserverWorldlineReadbackEventKSV2 diagnostic ABI changed"
        ])
    }
    guard MemoryLayout<ObserverSlowLightRayRecordV1>.size ==
            expectedSlowLightRayRecordSize,
          MemoryLayout<ObserverSlowLightRayRecordV1>.stride ==
            expectedSlowLightRayRecordSize,
          MemoryLayout<ObserverSlowLightRayRecordV1>.alignment == 16,
          MemoryLayout<ObserverSlowLightRayRecordV1>.offset(
            of: \ObserverSlowLightRayRecordV1.timing
          ) == 0,
          MemoryLayout<ObserverSlowLightRayRecordV1>.offset(
            of: \ObserverSlowLightRayRecordV1.hit
          ) == 16,
          MemoryLayout<ObserverSlowLightRayRecordV1>.offset(
            of: \ObserverSlowLightRayRecordV1.indices
          ) == 32 else {
        throw NSError(domain: "Blackhole", code: 152, userInfo: [
            NSLocalizedDescriptionKey:
                "ObserverSlowLightRayRecordV1 diagnostic ABI changed"
        ])
    }
}

private func packedParamsCriticalOffsets() -> [String: Int] {
    [
        "camPos": MemoryLayout<PackedParams>.offset(of: \PackedParams.camPos) ?? -1,
        "rs": MemoryLayout<PackedParams>.offset(of: \PackedParams.rs) ?? -1,
        "metric": MemoryLayout<PackedParams>.offset(of: \PackedParams.metric) ?? -1,
        "diskPhysicsMode": MemoryLayout<PackedParams>.offset(of: \PackedParams.diskPhysicsMode) ?? -1,
        "diskPrecisionTexture": MemoryLayout<PackedParams>.offset(of: \PackedParams.diskPrecisionTexture) ?? -1,
        "diskVolumeMode": MemoryLayout<PackedParams>.offset(of: \PackedParams.diskVolumeMode) ?? -1,
        "visibleMode": MemoryLayout<PackedParams>.offset(of: \PackedParams.visibleMode) ?? -1,
        "visibleEmissionModel": MemoryLayout<PackedParams>.offset(of: \PackedParams.visibleEmissionModel) ?? -1,
        "coolAbsorptionMode": MemoryLayout<PackedParams>.offset(of: \PackedParams.coolAbsorptionMode) ?? -1,
        "visibleSynchScale": MemoryLayout<PackedParams>.offset(of: \PackedParams.visibleSynchScale) ?? -1,
        "thinPhotosphereEnabled": MemoryLayout<PackedParams>.offset(of: \PackedParams.thinPhotosphereEnabled) ?? -1,
        "coronaLayerEnabled": MemoryLayout<PackedParams>.offset(of: \PackedParams.coronaLayerEnabled) ?? -1,
        "visibleThermalTransferMode": MemoryLayout<PackedParams>.offset(of: \PackedParams.visibleThermalTransferMode) ?? -1,
        "grmhdBranchIsolationMode": MemoryLayout<PackedParams>.offset(of: \PackedParams.grmhdBranchIsolationMode) ?? -1,
        "grmhdSmoothWeightMode": MemoryLayout<PackedParams>.offset(of: \PackedParams.grmhdSmoothWeightMode) ?? -1,
        "pcdSourceA": MemoryLayout<PackedParams>.offset(of: \PackedParams.pcdSourceA) ?? -1,
        "pcdSourceB": MemoryLayout<PackedParams>.offset(of: \PackedParams.pcdSourceB) ?? -1,
        "pcdSourceC": MemoryLayout<PackedParams>.offset(of: \PackedParams.pcdSourceC) ?? -1,
        "motionBlurParams": MemoryLayout<PackedParams>.offset(of: \PackedParams.motionBlurParams) ?? -1,
        "returnRadEnabled": MemoryLayout<PackedParams>.offset(of: \PackedParams.returnRadEnabled) ?? -1,
        "returnRadLut0": MemoryLayout<PackedParams>.offset(of: \PackedParams.returnRadLut0) ?? -1,
    ]
}

private func composeParamsCriticalOffsets() -> [String: Int] {
    [
        "cameraFlags": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.cameraFlags) ?? -1,
        "cameraSceneR": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.cameraSceneR) ?? -1,
        "cameraGlareParams": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.cameraGlareParams) ?? -1,
        "eyeParams": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.eyeParams) ?? -1,
        "cameraPhotonParams": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.cameraPhotonParams) ?? -1,
        "cameraDiffractionParams": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.cameraDiffractionParams) ?? -1,
        "skyCatalogLayout": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.skyCatalogLayout) ?? -1,
        "skyCatalogAddress": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.skyCatalogAddress) ?? -1,
        "skyCatalogStarColorOffset": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.skyCatalogStarColorOffset) ?? -1,
        "skyCatalogGain": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.skyCatalogGain) ?? -1,
        "diskPrecisionTexture": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.diskPrecisionTexture) ?? -1,
        "cameraBloomStrength": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.cameraBloomStrength) ?? -1,
        "cameraBloomRadiusPx": MemoryLayout<ComposeParams>.offset(of: \ComposeParams.cameraBloomRadiusPx) ?? -1,
    ]
}
