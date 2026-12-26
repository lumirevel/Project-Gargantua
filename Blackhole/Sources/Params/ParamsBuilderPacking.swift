import Foundation
import simd

extension ParamsBuilder {
    static func buildPackedParams(from config: ResolvedRenderConfig) -> PackedParams {
        var visibleFlags: UInt32 = 0
        if config.diskPhysicsModeID == 3 && config.visibleModeEnabled && config.visibleExpressiveMode {
            visibleFlags |= 1
        }
        let diskGrmhdTraceDebugView: UInt32 = {
            switch config.diskGrmhdDebugID {
            case 59: return 20 // raw-radiance-detail displays the existing raw radiance payload.
            case 60: return 23 // source-detail displays the existing source-function payload.
            case 61: return 39 // emissivity-detail displays the existing weighted-emissivity payload.
            case 62: return 48 // radiance-post-transfer-detail displays the existing thermal-radiance payload.
            default: return config.diskGrmhdDebugID
            }
        }()

        return PackedParams(
            width: UInt32(config.width),
            height: UInt32(config.height),
            fullWidth: UInt32(config.width),
            fullHeight: UInt32(config.height),
            offsetX: 0,
            offsetY: 0,
            camPos: config.camPos,
            planeX: config.planeX,
            planeY: config.planeY,
            z: config.z,
            d: config.d,
            rs: Float(config.rsD),
            re: Float(config.reD),
            he: Float(config.heD),
            M: Float(config.M),
            G: Float(config.G),
            c: Float(config.c),
            k: Float(config.k),
            h: Float(config.hArg),
            maxSteps: Int32(config.maxStepsArg),
            eps: 1e-5,
            metric: config.metricArg,
            spin: Float(config.spinArg),
            kerrSubsteps: Int32(config.kerrSubstepsArg),
            kerrTol: Float(config.kerrTolArg),
            kerrEscapeMult: Float(config.kerrEscapeMultArg),
            kerrRadialScale: Float(config.kerrRadialScaleArg),
            kerrAzimuthScale: Float(config.kerrAzimuthScaleArg),
            kerrImpactScale: Float(config.kerrImpactScaleArg),
            diskFlowTime: Float(config.diskFlowTimeArg),
            diskOrbitalBoost: Float(config.diskOrbitalBoostArg),
            diskRadialDrift: Float(config.diskRadialDriftArg),
            diskTurbulence: Float(config.diskTurbulenceArg),
            diskOrbitalBoostInner: Float(config.diskOrbitalBoostInnerArg),
            diskOrbitalBoostOuter: Float(config.diskOrbitalBoostOuterArg),
            diskRadialDriftInner: Float(config.diskRadialDriftInnerArg),
            diskRadialDriftOuter: Float(config.diskRadialDriftOuterArg),
            diskTurbulenceInner: Float(config.diskTurbulenceInnerArg),
            diskTurbulenceOuter: Float(config.diskTurbulenceOuterArg),
            diskFlowStep: Float(config.diskFlowStepArg),
            diskFlowSteps: Float(config.diskFlowStepsArg),
            // Mode 2 is reserved for the scientifically constrained MRI
            // shearing-box route.  Its atlas G lane is an axisymmetric,
            // data-backed activity diagnostic and must not pass through the
            // azimuthal high-pass filter used by the phenomenological
            // profile-5/6 hot-skin source.
            diskAtlasMode: config.diskAtlasEnabled
                ? (config.realismProfileID == 7
                    ? (config.diskAtlasTimeMosaic ? 4 : (config.diskAtlasMosaic ? 3 : 2))
                    : 1)
                : 0,
            diskAtlasWidth: UInt32(config.diskAtlasWidth),
            diskAtlasHeight: UInt32(config.diskAtlasHeight),
            diskAtlasWrapPhi: config.diskAtlasWrapPhi,
            diskAtlasTempScale: Float(config.diskAtlasTempScaleArg),
            diskAtlasDensityBlend: Float(config.diskAtlasDensityBlendArg),
            diskAtlasVrScale: Float(config.diskAtlasVrScaleArg),
            diskAtlasVphiScale: Float(config.diskAtlasVphiScaleArg),
            diskAtlasRNormMin: Float(config.diskAtlasRMin),
            diskAtlasRNormMax: Float(config.diskAtlasRMax),
            diskAtlasRNormWarp: Float(config.diskAtlasRWarp),
            diskNoiseModel: config.diskNoiseModel,
            diskMdotEdd: Float(config.diskMdotEddArg),
            diskRadiativeEfficiency: Float(config.diskRadiativeEfficiencyArg),
            diskPhysicsMode: config.diskPhysicsModeID,
            diskPlungeFloor: Float(config.diskPlungeFloorArg),
            diskThickScale: Float(config.diskThickScaleArg),
            diskColorFactor: Float(config.diskColorFactorArg),
            diskReturningRad: Float(config.diskReturningRadArg),
            diskPrecisionTexture: Float(config.diskPrecisionTextureArg),
            diskCloudCoverage: Float(config.diskCloudCoverageArg),
            diskCloudOpticalDepth: Float(config.diskCloudOpticalDepthArg),
            diskCloudPorosity: Float(config.diskCloudPorosityArg),
            diskCloudShadowStrength: Float(config.diskCloudShadowStrengthArg),
            diskReturnBounces: UInt32(config.diskReturnBouncesArg),
            diskRTSteps: UInt32(config.diskRTStepsArg),
            diskScatteringAlbedo: Float(config.diskScatteringAlbedoArg),
            kerrChartMode: config.kerrChartMode,
            diskVolumeMode: config.diskSpectralVolumeEnabled ? 2 : (config.diskVolumeEnabled ? 1 : 0),
            diskVolumeR: UInt32(config.diskVolumeR),
            diskVolumePhi: UInt32(config.diskVolumePhi),
            diskVolumeZ: UInt32(config.diskVolumeZ),
            diskVolumeRNormMin: Float(config.diskVolumeRMin),
            diskVolumeRNormMax: Float(config.diskVolumeRMax),
            diskVolumeZNormMax: Float(config.diskVolumeZMax),
            diskVolumeTauScale: Float(config.diskVolumeTauScaleArg),
            diskVolumeFormat: config.diskVolumeFormatArg,
            diskVolumeR0: UInt32(config.diskVolumeR),
            diskVolumePhi0: UInt32(config.diskVolumePhi),
            diskVolumeZ0: UInt32(config.diskVolumeZ),
            diskVolumeR1: config.diskVolumeGRMHDEnabled ? UInt32(config.diskVolumeR) : 1,
            diskVolumePhi1: config.diskVolumeGRMHDEnabled ? UInt32(config.diskVolumePhi) : 1,
            diskVolumeZ1: config.diskVolumeGRMHDEnabled ? UInt32(config.diskVolumeZ) : 1,
            diskNuObsHz: Float(config.diskNuObsHzArg),
            diskGrmhdDensityScale: Float(config.diskGrmhdDensityScaleArg),
            diskGrmhdBScale: Float(config.diskGrmhdBScaleArg),
            diskGrmhdEmissionScale: Float(config.diskGrmhdEmissionScaleArg),
            diskGrmhdAbsorptionScale: Float(config.diskGrmhdAbsorptionScaleArg),
            diskGrmhdVelScale: Float(config.diskGrmhdVelScaleArg),
            diskGrmhdDebugView: diskGrmhdTraceDebugView,
            diskPolarizedRT: (config.diskPhysicsModeID == 3 && config.diskPolarizedRTEnabled) ? 1 : 0,
            diskPolarizationFrac: Float(config.diskPolarizationFracArg),
            diskFaradayRotScale: Float(config.diskFaradayRotScaleArg),
            diskFaradayConvScale: Float(config.diskFaradayConvScaleArg),
            visibleMode: (config.diskPhysicsModeID == 3 && config.visibleModeEnabled) ? 1 : 0,
            visibleSamples: UInt32(config.visibleSamplesArg),
            visibleTeffModel: config.visibleTeffModelID,
            visiblePad0: visibleFlags,
            visibleTeffT0: Float(config.visibleTeffT0Arg),
            visibleTeffR0: Float(config.visibleTeffR0Meters),
            visibleTeffP: Float(config.visibleTeffPArg),
            visiblePhotosphereRhoThreshold: Float(config.photosphereRhoThresholdResolved),
            visibleBhMass: Float(config.visibleBhMassArg),
            visibleMdot: Float(config.visibleMdotArg),
            visibleRIn: Float(config.visibleRInMeters),
            visibleKappa: Float(config.visibleKappaArg),
            visibleEmissionModel: config.visibleEmissionModelID,
            visibleEmissionAlpha: Float(config.visibleSynchAlphaArg),
            rayBundleSSAA: config.rayBundleActive ? 1 : 0,
            rayBundleJacobian: config.rayBundleJacobianActive ? 1 : 0,
            rayBundleJacobianStrength: Float(config.rayBundleJacobianStrengthArg),
            rayBundleFootprintClamp: Float(config.rayBundleFootprintClampArg),
            coolAbsorptionMode: (config.diskPhysicsModeID == 3 && config.visibleModeEnabled && config.coolAbsorptionEnabled) ? 1 : 0,
            coolDustToGas: Float(config.coolDustToGasArg),
            coolDustKappaV: Float(config.coolDustKappaVArg),
            coolDustBeta: Float(config.coolDustBetaArg),
            coolDustTSub: Float(config.coolDustTSubArg),
            coolDustTWidth: Float(config.coolDustTWidthArg),
            coolGasKappa0: Float(config.coolGasKappa0Arg),
            coolGasNuSlope: Float(config.coolGasNuSlopeArg),
            coolClumpStrength: Float(config.coolClumpStrengthArg),
            visibleSynchScale: Float(config.visibleSynchScaleArg),
            thinPhotosphereEnabled: config.thinPhotosphereEnabled ? 1 : 0,
            thinRadialTaperEnabled: config.thinRadialTaperEnabled ? 1 : 0,
            thinHOverRBase: Float(config.thinHOverRBaseArg),
            thinHOverRInner: Float(config.thinHOverRInnerArg),
            thinHOverROuter: Float(config.thinHOverROuterArg),
            thinWeightPowerEmission: Float(config.thinWeightPowerEmissionArg),
            thinWeightPowerAbsorption: Float(config.thinWeightPowerAbsorptionArg),
            thinLimbLawMode: config.thinLimbLawMode,
            coronaLayerEnabled: config.coronaLayerEnabled ? 1 : 0,
            coronaHOverR: Float(config.coronaHOverRArg),
            coronaWeightPower: Float(config.coronaWeightPowerArg),
            visibleThermalTransferMode: config.visibleThermalTransferModeID,
            grmhdBranchIsolationMode: config.grmhdBranchIsolationID,
            grmhdTransportAlphaScale: Float(config.grmhdTransportAlphaScaleArg),
            grmhdSmoothEmissionScale: Float(config.grmhdSmoothEmissionScaleArg),
            grmhdCloudEmissionScale: Float(config.grmhdCloudEmissionScaleArg),
            grmhdSmoothWeightMode: config.grmhdSmoothWeightModeID,
            pcdSourceA: SIMD4<Float>(
                Float(config.pcdDensityExpArg),
                Float(config.pcdEmissivityScaleArg),
                Float(config.pcdOpacityScaleArg),
                Float(config.pcdSeedArg)
            ),
            pcdSourceB: SIMD4<Float>(
                // Profile 6 only elsewhere; the KS volume route carries
                // --disk-detail-filter here.
                Float(config.ksVolumeAspect > 0.0 ? config.ksVolumeDetailFilter : config.pcdStructureScaleArg),
                // KS volume route: --disk-box-light (1, or 2 with large waves).
                Float(config.ksVolumeAspect > 0.0 ? (config.boxLight?.mode ?? 0) : config.pcdSpiralAmpArg),
                Float(config.pcdSpiralPitchArg),
                Float(config.pcdClumpContrastArg)
            ),
            pcdSourceC: SIMD4<Float>(
                // EXPERIMENTAL: the KS volume route (profile 8, which never
                // reads the hot crescent) carries --disk-cloud-relief here.
                Float(config.ksVolumeAspect > 0.0 ? config.ksVolumeRelief : config.pcdHotCrescentArg),
                // The debug selector is profile 6 only; this route carries
                // --disk-cloud-detail here.
                Float(config.ksVolumeAspect > 0.0 ? config.ksVolumeDetail : Double(config.pcdDebugFieldID)),
                Float(config.ksVolumeAspect),      // KS-VOL-4 kappa_c (0 = off)
                Float(config.ksVolumeColumnNorm)   // KS-VOL-4 tau0 * w
            ),
            motionBlurParams: SIMD4<Float>(
                Float(config.motionBlurSamplesArg),
                Float(config.shutterFlowTimeSpan),
                0.0,
                0.0
            ),
            // Returning radiation is filled in after the accretion-model pack step
            // (ParamsBuilder.build), once the resolved strength/bounces are final.
            returnRadEnabled: 0,
            returnRadRInM: 0,
            returnRadInvLogSpan: 0,
            mriEddyPhysicsVersion: UInt32(config.mriEddyPhysicsVersion),
            returnRadLut0: SIMD4<Float>(repeating: 1.0),
            returnRadLut1: SIMD4<Float>(repeating: 1.0),
            returnRadLut2: SIMD4<Float>(repeating: 1.0),
            returnRadLut3: SIMD4<Float>(repeating: 1.0)
        )
    }
}
