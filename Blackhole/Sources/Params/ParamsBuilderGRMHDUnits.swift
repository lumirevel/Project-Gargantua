import CryptoKit
import Foundation

struct GRMHDPhysicalUnitsResolution {
    let payload: GRMHDPhysicalUnitsV1
    let nativeGrid: GRMHDNativeGridV1
    let runtimeNativePrimitiveSampling: Bool
    let calibrated: Bool
    let exactPrimitiveVectors: Bool
    let finitePositiveThetaeField: Bool
    let thetaeMinimum: Double
    let thetaeMaximum: Double
    let sidecarRenderClassification: String
    let sidecarCalibrationScope: String
    let metadataSHA256: String
    let nativeRendererSourceFileCount: Int
    let nativeRendererSourceAggregateSHA256: String
    let status: String
    let absoluteFluxClaimAllowed: Bool
}

struct GRMHDCovariantTransferResolution {
    let requested: String
    let enabled: Bool
    let status: String
}

private struct GRMHDUnitsMetadataRoot: Decodable {
    struct NativeSourceProvenance: Decodable {
        let schema: String
        let algorithm: String
        let sourcePath: String
        let sourceByteCount: Int
        let sourceSHA256: String
        let primitiveDatasetPath: String
        let primitiveDatasetDType: String
        let primitiveDatasetShape: [Int]
        let primitiveNamesDatasetPath: String
        let primitiveOrder: [String]
        let sourcePrimitiveNames: [String]
    }

    struct NativeProducerProvenance: Decodable {
        let schema: String
        let builderPath: String
        let builderSHA256: String
        let contractPath: String
        let contractSHA256: String
        let writeMode: String
        let slabN1: Int
    }

    struct NativeMetalAttestation: Decodable {
        let schema: String
        let reportPath: String
        let reportByteCount: Int
        let reportSHA256: String
        let validationSchema: String
        let actualMetalReadbackPassed: Bool
        let diagnosticProbeKernel: String
        let diagnosticProbeVersion: Int
        let diagnosticProbeOutputStrideBytes: Int
        let directRawEightPrimitiveReadbackPassed: Bool
        let multidirectionTransportReadbackPassed: Bool
        let runtimePrimitiveFirstOrderingProven: Bool
        let runtimeNumericAgreementWithinDeclaredBinary32Tolerance: Bool
        let runtimeMathematicalExactness: Bool
        let requiredMutationNames: [String]
        let queryCount: Int
        let rendererSourceFileCount: Int
        let rendererSourceAggregateSHA256: String
        let scientificPromotionPassed: Bool
    }

    struct NativeMetalValidationReport: Decodable {
        struct Product: Decodable {
            struct Dimensions: Decodable {
                let widthX3: Int
                let heightX2: Int
                let depthX1: Int
            }
            let source: String
            let sourceSHA256: String
            let sourceSpin: Double
            let vol0: String
            let vol0SHA256: String
            let vol1: String
            let vol1SHA256: String
            let dimensions: Dimensions
        }
        struct Artifact: Decodable {
            let path: String
            let sha256: String
            let byteCount: Int?
        }
        struct Device: Decodable { let rows: Int }
        struct RendererProductPairSource: Decodable {
            let schema: String
            let sourceSelection: String
            let sourceFileCount: Int
            let sourceAggregateSHA256: String
            let sourceListPath: String
            let sourceListSHA256: String
        }
        struct MutationWitness: Decodable {
            let detected: Bool
        }
        struct DiagnosticProbeABI: Decodable {
            let inputStrideBytes: Int
            let kernel: String
            let outputStrideBytes: Int
            let productionPackedParamsChanged: Bool
            let version: Int
        }
        let schema: String
        let status: String
        let passed: Bool
        let scientificPromotionPassed: Bool
        let runtimePrimitiveFirstOrderingProven: Bool
        let runtimeNumericAgreementWithinDeclaredBinary32Tolerance: Bool
        let runtimeMathematicalExactness: Bool
        let queryCount: Int
        let checks: [String: Bool]
        let metalMutationWitnesses: [String: MutationWitness]
        let product: Product
        let artifacts: [String: Artifact]
        let device: Device
        let diagnosticProbeABI: DiagnosticProbeABI
        let rendererProductPairSource: RendererProductPairSource
    }

    struct NativeRuntimeGrid: Decodable {
        struct MetalExtent: Decodable {
            let width: Int
            let height: Int
            let depth: Int
        }
        let schema: String
        let version: Int
        let byteSize: Int
        let provenanceKind: UInt32
        let primitiveOrderVersion: UInt32
        let primitiveOrder: [String]
        let n1: Int
        let n2: Int
        let n3: Int
        let metalWidth: Int
        let metalHeight: Int
        let metalDepth: Int
        let memoryOrder: [String]
        let nativeShape: [Int]
        let metalExtent: MetalExtent
        let scalarEncoding: String
        let logEncoded: Bool
        let floorsApplied: Bool
        let clampsApplied: Bool
        let smoothingApplied: Bool
        let cropped: Bool
        let resampled: Bool
        let chart: String
        let baseCoordinates: String
        let startx1: Double
        let startx2: Double
        let startx3: Double
        let dx1: Double
        let dx2: Double
        let dx3: Double
        let sourceSpin: Double
        let rToRs: Double
        let hslope: Double
        let mksSmooth: Double
        let polyAlpha: Double
        let polyXt: Double
        let polyNorm: Double
        let gammaFluid: Double
        let rLow: Double
        let rHigh: Double
        let betaCritical: Double
        let gammaElectron: Double
        let gammaIon: Double
        let protonToElectronMassRatio: Double
        let x1CenterMin: Double
        let x1CenterMax: Double
        let x2CenterMin: Double
        let x2CenterMax: Double
        let uniformSingleLevel: Bool
        let ghostZones: Int
        let periodicX3: Bool
        let fastLight: Bool
        let primitiveFirstClosure: Bool
        let sourceFieldsFaithful: Bool
        let derivedFieldsStored: Bool
    }

    struct SourceFidelity: Decodable {
        let resolvedPolicy: String
        let sourceFieldsFaithful: Bool
        let postprocessModified: Bool
        let exactPrimitiveClosureAtStoredNodes: Bool?
        let sampledPrimitiveFieldRepresentationExact: Bool?
        let runtimePrimitiveFirstOrderingProven: Bool?
        let runtimeNumericAgreementWithinDeclaredBinary32Tolerance: Bool?
        let runtimeMathematicalExactness: Bool?
        let sampledPrimitiveFieldRepresentation: String?
    }

    struct VolumeProvenance: Decodable {
        let schema: String
        let algorithm: String
        let vol0ByteCount: Int
        let vol1ByteCount: Int
        let vol0SHA256: String
        let vol1SHA256: String
    }

    struct NativeStoragePolicy: Decodable {
        let schema: String
        let scalarEncoding: String
        let logEncoded: Bool
        let floorsApplied: Bool
        let clampsApplied: Bool
        let smoothingApplied: Bool
        let cropped: Bool
        let resampled: Bool
    }

    struct SourceFormat: Decodable {
        let type: String?
        let coordinates: String?
        let baseCoordinates: String?
        let baseCoordinateSource: String?
        let azimuthCoordinate: String?
        let spin: Double?
        let vectorTransformResolved: String?
        let vectorTransformScientific: Bool?
        let storedVectorSourceFaithful: Bool?
        let vectorTransformWarnings: [String]?
        let velocityInterpretation: String?
        let magneticInterpretation: String?
    }

    struct Velocity: Decodable {
        let componentModes: [String: String]?
        let primitiveVectorTransformScientific: Bool?
    }

    struct PrimitiveVectorTransform: Decodable {
        struct Details: Decodable {
            let mode: String?
            let velocityOutput: String?
            let magneticOutput: String?
        }

        let resolved: String?
        let scientificPreprocess: Bool?
        let storedVectorSourceFaithful: Bool?
        let postprocessModified: Bool?
        let warnings: [String]?
        let details: Details?
    }

    struct SourceContract: Decodable {
        struct ResolvedString: Decodable {
            let status: String?
            let value: String?
        }

        struct ResolvedSpin: Decodable {
            let status: String?
            let value: Double?
        }

        struct Radius: Decodable {
            let convention: String?
            let inputUnit: String?
            let outputUnit: String?
            let rToRs: Double?
        }

        let formatFamily: String?
        let chart: ResolvedString?
        let radius: Radius?
        let scientificMetadataComplete: Bool?
        let spin: ResolvedSpin?
        let warnings: [String]?
    }

    struct Mapping: Decodable {
        struct AzimuthTransform: Decodable {
            struct OutputCylindricalDomain: Decodable {
                let radialCoordinate: String?
                let azimuthCoordinate: String?
                let verticalCoordinate: String?
                let rNormMin: Double?
                let rNormMax: Double?
                let zNormMax: Double?
            }

            let schema: String?
            let applied: Bool?
            let sourceCoordinate: String?
            let targetCoordinate: String?
            let outputTextureAzimuth: String?
            let differential: String?
            let sourceQuery: String?
            let shiftDefinition: String?
            let equivalentStableForm: String?
            let infinityGauge: String?
            let spin: Double?
            let radiusUnit: String?
            let targetRadiusToM: Double?
            let horizonRadiusM: Double?
            let domain: String?
            let interpolation: String?
            let preResampledSourceAzimuth: Bool?
            let sourcePhiBins: Int?
            let outputPhiBins: Int?
            let sourcePhiGrid: String?
            let sourcePhiStartx3: Double?
            let sourcePhiDx3: Double?
            let sourcePhiSpan: Double?
            let outputPhiGrid: String?
            let sourceIndexQuery: String?
            let sourceCellCenterOffsetApplied: Bool?
            let allChannelsShareMapping: Bool?
            let sourceBaseCoordinates: String?
            let sourceBaseCoordinateProvenance: String?
            let fastLightFrozenSnapshotPositionMapping: Bool?
            let slowLightValidated: Bool?
            let limitation: String?
            let cylindricalResamplingAndCropUnchanged: Bool?
            let outputCylindricalDomain: OutputCylindricalDomain?
            let fullNativeFMKSSnapshotParityClaim: Bool?
            let nativeFMKSPostInterpolationClosureValidated: Bool?
            let resamplingLimitation: String?
        }

        struct PostInterpolationClosure: Decodable {
            struct Diagnostics: Decodable {
                let mode: String?
                let closureSchema: String?
                let closureOrder: String?
                let storedFrame: String?
                let residuals: [String: Double]?
                let tolerances: [String: Double]?
            }

            let schema: String?
            let applied: Bool?
            let validated: Bool?
            let chart: String?
            let sourceBasis: String?
            let primitiveInputs: [String]?
            let query: String?
            let queryPlanSHA256: String?
            let sameQueryCoordinatesAndWeightsForAllPrimitives: Bool?
            let derivedFieldsInterpolated: Bool?
            let metricAndJacobianReconstructedAtTarget: Bool?
            let fourVelocityNormalizedAfterInterpolation: Bool?
            let magneticFourVectorReconstructedAfterInterpolation: Bool?
            let electronClosureAfterInterpolation: Bool?
            let storedFrame: String?
            let ksToBLVectorBasisInvariantAudit: Bool?
            let sourcePhiCellCenters: String?
            let sourcePhiStartx3: Double?
            let sourcePhiDx3: Double?
            let sourceCellCenterOffsetApplied: Bool?
            let thetaInverseMaxAbsResidual: Double?
            let filteringApplied: Bool?
            let contrastApplied: Bool?
            let diagnostics: Diagnostics?
            let fullVerticalDomainPreserved: Bool?
            let slowLightValidated: Bool?
            let fullNativeFMKSSnapshotParityClaim: Bool?
            let scientificPromotion: Bool?
            let limitations: [String]?
        }

        let type: String?
        let targetCoordinateTransform: String?
        let sourceTheta: String?
        let scalarInterpolation: String?
        let primitiveVectorStatus: String?
        let azimuthTransform: AzimuthTransform?
        let postInterpolationClosure: PostInterpolationClosure?
    }

    struct EHTRBetaResamplingValidation: Decodable {
        let schema: String?
        let policy: String?
        let rhoInvalidCellCount: Int?
        let thetaeInvalidCellCount: Int?
        let rhoFloorApplied: Bool?
        let thetaeFloorApplied: Bool?
        let targetDomainContainedInSource: Bool?
        let minimumRho: Double?
        let minimumThetae: Double?
    }

    struct PhysicalUnits: Decodable {
        struct ElectronClosure: Decodable {
            struct ReferencePin: Decodable {
                let commit: String
                let file: String
                let fileSHA256: String
                let relevantLines: String
                let url: String
            }

            struct ReferencePins: Decodable {
                let ipole: ReferencePin?
                let blacklight: ReferencePin?
            }

            let schema: String?
            let model: String?
            let version: Int?
            let type: String?
            let requestedModel: String
            let appliedModel: String
            let inputsExplicit: Bool
            let rLow: Double
            let rHigh: Double
            let uToThetae: Double?
            let adiabaticGamma: Double?
            let compositionAssumption: String?
            let exactFormula: String?
            let evaluationFormula: String?
            let betaConvention: String?
            let pressureDefinition: String?
            let magneticPressureDefinition: String?
            let magneticInvariantSource: String?
            let gammaFluid: Double?
            let gammaFluidSource: String?
            let gammaFluidDatasetPaths: [String]?
            let gammaElectron: Double?
            let gammaElectronSource: String?
            let gammaElectronDatasetPaths: [String]?
            let gammaIon: Double?
            let gammaIonSource: String?
            let gammaIonDatasetPaths: [String]?
            let betaCritical: Double?
            let protonMassG: Double?
            let electronMassG: Double?
            let protonToElectronMassRatio: Double?
            let floorsApplied: Bool?
            let ceilingsApplied: Bool?
            let invalidCellPolicy: String?
            let exactPrimitiveVectors: Bool?
            let sourceFieldsFaithful: Bool?
            let referencePins: ReferencePins?
        }

        struct Inputs: Decodable {
            let blackHoleMassKg: Double?
            let targetKind: String
            let targetMdotKgPerS: Double?
            let targetMdotEdd: Double?
            let radiativeEfficiencyEta: Double?
            let mdotCode: Double?
            let mdotCodeProvenance: String
            let normalizationBasis: String?
            let directDensityScaleGPerCm3: Double?
            let massUnitG: Double?
            let compositionModel: String
            let hydrogenMassFraction: Double?
            let electronClosure: ElectronClosure
        }

        struct Derived: Decodable {
            let gravitationalRadiusCm: Double?
            let gravitationalRadiusM: Double?
            let gravitationalTimeS: Double?
            let meanMolecularWeightPerElectron: Double?
            let electronScatteringOpacityCm2PerG: Double?
            let eddingtonLuminosityErgPerS: Double?
            let eddingtonMdotGPerS: Double?
            let physicalMdotGPerS: Double?
            let physicalMdotKgPerS: Double?
            let physicalMdotEddRatio: Double?
            let densityScaleGPerCm3: Double?
            let magneticScaleGauss: Double?
            let electronNumberScalePerCm3: Double?
            let massUnitG: Double?
        }

        let schema: String
        let requestedMode: String
        let calibrated: Bool
        let rendererConsumesPhysicalUnits: Bool
        let rendererConsumesPhysicalUnitScaleBridge: Bool?
        let rendererScaleBridgeABI: String?
        let rendererNormalizationBasisABI: String?
        let rendererNormalizationBasisFlag: UInt32?
        let rendererUnavailableQuantityEncoding: String?
        let absoluteFluxClaimAllowed: Bool
        let absoluteMdotClaimAllowed: Bool?
        let scientificPromotionAllowed: Bool?
        let renderClassification: String
        let calibrationScope: String?
        let missingRequiredInputs: [String]
        let inputs: Inputs
        let derived: Derived
    }

    let format: String
    let r: Int
    let phi: Int
    let z: Int
    let vol0: String
    let vol1: String
    let source: String?
    let sourceSHA256: String?
    let sourceProvenanceV1: NativeSourceProvenance?
    let producerProvenanceV1: NativeProducerProvenance?
    let runtimeMetalValidationV1: NativeMetalAttestation?
    let rNormMin: Double?
    let rNormMax: Double?
    let zNormMax: Double?
    let vol0Channels: [String]?
    let vol1Channels: [String]?
    let native3D: Bool?
    let memoryOrder: [String]?
    let nativeShape: [Int]?
    let metalExtent: NativeRuntimeGrid.MetalExtent?
    let nativeStoragePolicyV1: NativeStoragePolicy?
    let sourceFormat: SourceFormat?
    let sourceContract: SourceContract?
    let mapping: Mapping?
    let velocity: Velocity?
    let primitiveVectorTransform: PrimitiveVectorTransform?
    let sourceFidelity: SourceFidelity?
    /// Top-level electron prescription.  build_grmhd_volumes.py also writes
    /// non-closure shapes here ({"type": "dataset" | "u_over_rho" |
    /// "constant_floor", ...}); those decode to `closure == nil`, which the
    /// calibrated path still refuses (it requires the eht-r-beta-v1 closure).
    let thetaePrescription: LenientElectronClosure?

    struct LenientElectronClosure: Decodable {
        let closure: PhysicalUnits.ElectronClosure?
        init(from decoder: Decoder) throws {
            closure = try? PhysicalUnits.ElectronClosure(from: decoder)
        }
    }
    let ehtRBetaResamplingValidationV1: EHTRBetaResamplingValidation?
    let physicalUnitsV1: PhysicalUnits?
    let volumeProvenanceV1: VolumeProvenance?
    let nativeRuntimeGridV1: NativeRuntimeGrid?
}

enum ParamsBuilderGRMHDUnits {
    private static let version: UInt32 = 1
    private static let byteSize: UInt32 = 96
    private static let cCGS = 2.99792458e10
    private static let gCGS = 6.67430e-8
    private static let protonMassG = 1.67262192369e-24
    private static let electronMassG = 9.1093837015e-28
    private static let sigmaTCm2 = 6.6524587321e-25
    private static let solarMassKg = 1.98847e30
    private static let normalizationBasisABI =
        "GRMHDPhysicalUnitsV1.header.flags.bits8-10/exactly-one-v1"
    private static let unavailableQuantityEncoding = "exact-binary32-zero-v1"

    static func resolve(
        enabled: Bool,
        metadataPath: String,
        vol0Path: String,
        vol1Path: String,
        vol0Data: Data,
        vol1Data: Data,
        r: Int,
        phi: Int,
        z: Int,
        blackHoleMassKg: Double,
        gravitationalRadiusM: Double,
        rendererSpin: Double
    ) -> GRMHDPhysicalUnitsResolution {
        let fallback = GRMHDPhysicalUnitsResolution(
            payload: .diagnosticCodeUnitDefault,
            nativeGrid: .invalid,
            runtimeNativePrimitiveSampling: false,
            calibrated: false,
            exactPrimitiveVectors: false,
            finitePositiveThetaeField: false,
            thetaeMinimum: 0.0,
            thetaeMaximum: 0.0,
            sidecarRenderClassification: "not-applicable",
            sidecarCalibrationScope: "",
            metadataSHA256: "",
            nativeRendererSourceFileCount: 0,
            nativeRendererSourceAggregateSHA256: "",
            status: enabled ? "uncalibrated-code-unit-fallback" : "not-applicable",
            absoluteFluxClaimAllowed: false
        )
        guard enabled else { return fallback }
        guard !metadataPath.isEmpty, FileManager.default.fileExists(atPath: metadataPath) else {
            return fallback
        }

        let metadataData: Data
        let root: GRMHDUnitsMetadataRoot
        do {
            metadataData = try Data(contentsOf: URL(fileURLWithPath: metadataPath), options: .mappedIfSafe)
            root = try JSONDecoder().decode(GRMHDUnitsMetadataRoot.self, from: metadataData)
        } catch {
            fail("failed to decode GRMHD physicalUnitsV1 metadata: \(error.localizedDescription)")
        }
        guard let units = root.physicalUnitsV1 else { return fallback }
        if units.absoluteFluxClaimAllowed {
            fail("GRMHD metadata illegally enables absoluteFluxClaimAllowed before physical emissivity/absorption is implemented")
        }
        if !units.calibrated {
            if units.requestedMode == "calibrated" {
                fail("GRMHD physicalUnitsV1 requested calibrated mode but metadata is not calibrated")
            }
            return fallback
        }

        guard units.schema == "physicalUnitsV1",
              units.requestedMode == "calibrated",
              units.missingRequiredInputs.isEmpty,
              units.rendererConsumesPhysicalUnits == false,
              units.rendererConsumesPhysicalUnitScaleBridge == true,
              units.rendererScaleBridgeABI == "GRMHDPhysicalUnitsV1/96-byte/buffer5",
              units.rendererNormalizationBasisABI == normalizationBasisABI,
              units.rendererUnavailableQuantityEncoding == unavailableQuantityEncoding,
              units.renderClassification == "diagnostic-code-unit-surrogate" else {
            fail("calibrated GRMHD metadata does not satisfy the strict physicalUnitsV1 scale-bridge contract")
        }
        let runtimeNative = root.format == "grmhd_native_harm_dual_float4_v1"
        guard (runtimeNative || root.format == "grmhd_dual_float4_v1"),
              root.r == r, root.phi == phi, root.z == z else {
            fail("calibrated GRMHD metadata format/dimensions do not match the loaded volume")
        }
        guard canonicalPath(root.vol0) == canonicalPath(vol0Path),
              canonicalPath(root.vol1) == canonicalPath(vol1Path) else {
            fail("calibrated GRMHD metadata vol0/vol1 paths do not bind the loaded volume files")
        }

        guard let provenance = root.volumeProvenanceV1,
              provenance.schema == "grmhdVolumeProvenanceV1",
              provenance.algorithm.lowercased() == "sha256" else {
            fail("calibrated GRMHD metadata requires grmhdVolumeProvenanceV1 SHA-256 hashes")
        }
        let expectedByteCount = r.multipliedReportingOverflow(by: phi)
        guard !expectedByteCount.overflow else { fail("GRMHD volume dimensions overflow") }
        let expectedVoxelCount = expectedByteCount.partialValue.multipliedReportingOverflow(by: z)
        guard !expectedVoxelCount.overflow else { fail("GRMHD volume dimensions overflow") }
        let expectedBytes = expectedVoxelCount.partialValue.multipliedReportingOverflow(by: 16)
        guard !expectedBytes.overflow,
              expectedBytes.partialValue == vol0Data.count,
              expectedBytes.partialValue == vol1Data.count,
              provenance.vol0ByteCount == vol0Data.count,
              provenance.vol1ByteCount == vol1Data.count else {
            fail("calibrated GRMHD volume byte counts do not match r*phi*z*float4")
        }
        let vol0SHA = sha256(vol0Data)
        let vol1SHA = sha256(vol1Data)
        guard constantTimeHexEqual(vol0SHA.hex, provenance.vol0SHA256),
              constantTimeHexEqual(vol1SHA.hex, provenance.vol1SHA256) else {
            fail("calibrated GRMHD volume SHA-256 verification failed")
        }
        if runtimeNative {
            validateNativeSourceAndProducerProvenance(root)
        }
        let nativeGrid = runtimeNative
            ? validateNativeRuntimeGrid(root, rendererSpin: rendererSpin)
            : GRMHDNativeGridV1.invalid
        let nativeMetalBinding = runtimeNative
            ? validateNativeMetalAttestation(root, nativeGrid: nativeGrid)
            : (sourceFileCount: 0, sourceAggregateSHA256: "")
        let thermalDomain = runtimeNative
            ? (valid: false, minimum: 0.0, maximum: 0.0)
            : scanFinitePositiveThetaeField(vol0Data)
        let exactPrimitiveVectors = runtimeNative
            ? false
            : exactPrimitiveVectorContract(root, rendererSpin: rendererSpin)
        let primitiveClosureProven = exactPrimitiveVectors || runtimeNative

        let input = units.inputs
        let derived = units.derived
        guard let massKg = input.blackHoleMassKg,
              let hydrogenFraction = input.hydrogenMassFraction,
              let rgCm = derived.gravitationalRadiusCm,
              let rgM = derived.gravitationalRadiusM,
              let tgS = derived.gravitationalTimeS,
              let muE = derived.meanMolecularWeightPerElectron,
              let kappaES = derived.electronScatteringOpacityCm2PerG,
              let lEdd = derived.eddingtonLuminosityErgPerS,
              let rho0 = derived.densityScaleGPerCm3,
              let b0 = derived.magneticScaleGauss,
              let ne0 = derived.electronNumberScalePerCm3 else {
            fail("calibrated GRMHD physicalUnitsV1 is missing a required derived scalar")
        }
        guard input.compositionModel == "fully-ionized-h-he",
              massKg.isFinite, massKg > 0,
              hydrogenFraction == 1.0,
              validateEHTRBetaClosure(
                input.electronClosure,
                topLevelClosure: root.thetaePrescription?.closure,
                exactPrimitiveVectors: primitiveClosureProven,
                sourceFidelity: root.sourceFidelity,
                resampling: root.ehtRBetaResamplingValidationV1
              ) else {
            fail("calibrated GRMHD physicalUnitsV1 requires the strict X=1 eht-r-beta-v1 closure contract")
        }
        guard close(massKg, blackHoleMassKg, rel: 2e-12) else {
            fail("GRMHD metadata black-hole mass does not match the authoritative renderer --bh-mass")
        }

        let massG = massKg * 1.0e3
        let expectedRgCm = gCGS * massG / (cCGS * cCGS)
        let expectedRgM = expectedRgCm * 1.0e-2
        let expectedTgS = expectedRgCm / cCGS
        let expectedMuE = 2.0 / (1.0 + hydrogenFraction)
        let expectedKappaES = sigmaTCm2 / (expectedMuE * protonMassG)
        let expectedLEdd = 4.0 * Double.pi * gCGS * massG * cCGS / expectedKappaES
        let directBasis = input.targetKind == "direct-density-scale" || input.targetKind == "direct-mass-unit"
        let expectedRho0: Double
        let mdotPayloadGPerS: Double
        let mdotPayloadRatio: Double
        let mdotCodePayload: Double
        let etaPayload: Double
        let normalizationBasisFlag: UInt32
        var branchEquationChecks: [(String, Double, Double)] = []
        switch input.targetKind {
        case "physical-mass-rate":
            guard input.normalizationBasis == "mdot-derived",
                  let eta = input.radiativeEfficiencyEta,
                  let mdotCode = input.mdotCode,
                  let mdotEdd = derived.eddingtonMdotGPerS,
                  let mdotGPerS = derived.physicalMdotGPerS,
                  let mdotKgPerS = derived.physicalMdotKgPerS,
                  let mdotRatio = derived.physicalMdotEddRatio,
                  let target = input.targetMdotKgPerS,
                  target > 0,
                  input.targetMdotEdd == nil,
                  input.directDensityScaleGPerCm3 == nil,
                  input.massUnitG == nil,
                  derived.massUnitG == nil,
                  eta > 0, eta < 1,
                  mdotCode > 0,
                  !input.mdotCodeProvenance.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                fail("physical-mass-rate GRMHD calibration requires exactly targetMdotKgPerS")
            }
            let expectedMdotEdd = expectedLEdd / (eta * cCGS * cCGS)
            let expectedMdotGPerS = target * 1.0e3
            expectedRho0 = expectedMdotGPerS / (mdotCode * expectedRgCm * expectedRgCm * cCGS)
            mdotPayloadGPerS = mdotGPerS
            mdotPayloadRatio = mdotRatio
            mdotCodePayload = mdotCode
            etaPayload = eta
            normalizationBasisFlag = GRMHDPhysicalUnitsFlags.normalizationMdotDerived
            branchEquationChecks = [
                ("Mdot_Edd", mdotEdd, expectedMdotEdd),
                ("Mdot", mdotGPerS, expectedMdotGPerS),
                ("Mdot kg/s", mdotKgPerS, expectedMdotGPerS * 1.0e-3),
                ("Mdot ratio", mdotRatio, expectedMdotGPerS / expectedMdotEdd),
            ]
        case "eddington-ratio":
            guard input.normalizationBasis == "mdot-derived",
                  let eta = input.radiativeEfficiencyEta,
                  let mdotCode = input.mdotCode,
                  let mdotEdd = derived.eddingtonMdotGPerS,
                  let mdotGPerS = derived.physicalMdotGPerS,
                  let mdotKgPerS = derived.physicalMdotKgPerS,
                  let mdotRatio = derived.physicalMdotEddRatio,
                  let target = input.targetMdotEdd,
                  target > 0,
                  input.targetMdotKgPerS == nil,
                  input.directDensityScaleGPerCm3 == nil,
                  input.massUnitG == nil,
                  derived.massUnitG == nil,
                  eta > 0, eta < 1,
                  mdotCode > 0,
                  !input.mdotCodeProvenance.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                fail("eddington-ratio GRMHD calibration requires exactly targetMdotEdd")
            }
            let expectedMdotEdd = expectedLEdd / (eta * cCGS * cCGS)
            let expectedMdotGPerS = target * expectedMdotEdd
            expectedRho0 = expectedMdotGPerS / (mdotCode * expectedRgCm * expectedRgCm * cCGS)
            mdotPayloadGPerS = mdotGPerS
            mdotPayloadRatio = mdotRatio
            mdotCodePayload = mdotCode
            etaPayload = eta
            normalizationBasisFlag = GRMHDPhysicalUnitsFlags.normalizationMdotDerived
            branchEquationChecks = [
                ("Mdot_Edd", mdotEdd, expectedMdotEdd),
                ("Mdot", mdotGPerS, expectedMdotGPerS),
                ("Mdot kg/s", mdotKgPerS, expectedMdotGPerS * 1.0e-3),
                ("Mdot ratio", mdotRatio, expectedMdotGPerS / expectedMdotEdd),
            ]
        case "direct-density-scale":
            guard input.normalizationBasis == input.targetKind,
                  let directRho0 = input.directDensityScaleGPerCm3,
                  input.massUnitG == nil,
                  let resolvedMassUnit = derived.massUnitG,
                  directRho0.isFinite, directRho0 > 0,
                  input.targetMdotKgPerS == nil,
                  input.targetMdotEdd == nil,
                  input.radiativeEfficiencyEta == nil,
                  input.mdotCode == nil,
                  input.mdotCodeProvenance.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                  derived.eddingtonMdotGPerS == nil,
                  derived.physicalMdotGPerS == nil,
                  derived.physicalMdotKgPerS == nil,
                  derived.physicalMdotEddRatio == nil,
                  units.absoluteMdotClaimAllowed == false,
                  units.scientificPromotionAllowed == false else {
                fail("direct-density-scale GRMHD calibration contains mixed or claimed Mdot state")
            }
            expectedRho0 = directRho0
            branchEquationChecks = [
                ("M_unit", resolvedMassUnit, directRho0 * expectedRgCm * expectedRgCm * expectedRgCm),
            ]
            mdotPayloadGPerS = 0
            mdotPayloadRatio = 0
            mdotCodePayload = 0
            etaPayload = 0
            normalizationBasisFlag = GRMHDPhysicalUnitsFlags.normalizationDirectRho0
        case "direct-mass-unit":
            guard input.normalizationBasis == input.targetKind,
                  input.directDensityScaleGPerCm3 == nil,
                  let directMassUnit = input.massUnitG,
                  let resolvedMassUnit = derived.massUnitG,
                  directMassUnit.isFinite, directMassUnit > 0,
                  input.targetMdotKgPerS == nil,
                  input.targetMdotEdd == nil,
                  input.radiativeEfficiencyEta == nil,
                  input.mdotCode == nil,
                  input.mdotCodeProvenance.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                  derived.eddingtonMdotGPerS == nil,
                  derived.physicalMdotGPerS == nil,
                  derived.physicalMdotKgPerS == nil,
                  derived.physicalMdotEddRatio == nil,
                  units.absoluteMdotClaimAllowed == false,
                  units.scientificPromotionAllowed == false else {
                fail("direct-mass-unit GRMHD calibration contains mixed or claimed Mdot state")
            }
            expectedRho0 = directMassUnit / (expectedRgCm * expectedRgCm * expectedRgCm)
            branchEquationChecks = [("M_unit", resolvedMassUnit, directMassUnit)]
            mdotPayloadGPerS = 0
            mdotPayloadRatio = 0
            mdotCodePayload = 0
            etaPayload = 0
            normalizationBasisFlag = GRMHDPhysicalUnitsFlags.normalizationDirectMUnit
        default:
            fail("calibrated GRMHD metadata has an unknown targetKind")
        }
        guard units.rendererNormalizationBasisFlag == normalizationBasisFlag else {
            fail("calibrated GRMHD metadata normalization-basis flag disagrees with targetKind")
        }
        let expectedB0 = cCGS * sqrt(4.0 * Double.pi * expectedRho0)
        let expectedNe0 = expectedRho0 / (expectedMuE * protonMassG)
        let equationChecks: [(String, Double, Double)] = [
            ("r_g cm", rgCm, expectedRgCm),
            ("r_g m", rgM, expectedRgM),
            ("t_g", tgS, expectedTgS),
            ("mu_e", muE, expectedMuE),
            ("kappa_es", kappaES, expectedKappaES),
            ("L_Edd", lEdd, expectedLEdd),
            ("rho0", rho0, expectedRho0),
            ("B0", b0, expectedB0),
            ("ne0", ne0, expectedNe0),
            ("authoritative r_g", rgM, gravitationalRadiusM),
        ] + branchEquationChecks
        for (label, actual, expected) in equationChecks {
            guard close(actual, expected, rel: 2e-10) else {
                fail("calibrated GRMHD \(label) fails independent host recomputation")
            }
        }

        if directBasis && units.absoluteFluxClaimAllowed {
            fail("direct GRMHD normalization illegally enables an absolute-flux claim")
        }
        let metadataSHA = sha256(metadataData)
        var flags = GRMHDPhysicalUnitsFlags.valid
            | GRMHDPhysicalUnitsFlags.calibrated
            | GRMHDPhysicalUnitsFlags.volumeSHA256Verified
            | GRMHDPhysicalUnitsFlags.metadataPathBound
            | GRMHDPhysicalUnitsFlags.diagnosticOnly
            | GRMHDPhysicalUnitsFlags.scaleBridgeConsumedByMetal
            | normalizationBasisFlag
        if root.sourceFidelity?.resolvedPolicy == "source-faithful",
           root.sourceFidelity?.sourceFieldsFaithful == true,
           root.sourceFidelity?.postprocessModified == false {
            flags |= GRMHDPhysicalUnitsFlags.sourceFieldsFaithful
        }
        if runtimeNative {
            flags |= GRMHDPhysicalUnitsFlags.runtimeNativePrimitiveSampling
        } else if exactPrimitiveVectors {
            flags |= GRMHDPhysicalUnitsFlags.exactPrimitiveVectors
        }
        guard (flags & GRMHDPhysicalUnitsFlags.exactPrimitiveVectors == 0) ||
                (flags & GRMHDPhysicalUnitsFlags.runtimeNativePrimitiveSampling == 0) else {
            fail("GRMHD physical-unit flags 7 and 11 are mutually exclusive")
        }
        let massSolar = massKg / solarMassKg
        let payload = GRMHDPhysicalUnitsV1(
            header: SIMD4<UInt32>(
                version, byteSize, flags,
                GRMHDPhysicalUnitsProvenanceKind.metadataAndVolumeSHA256
            ),
            scales0: SIMD4<Float>(
                checkedFloat(rgM, label: "r_g m"),
                checkedFloat(tgS, label: "t_g s"),
                checkedFloat(rho0, label: "rho0 cgs"),
                checkedFloat(b0, label: "B0 gauss")
            ),
            scales1: SIMD4<Float>(
                checkedFloat(ne0, label: "ne0 cgs"),
                checkedFloat(massSolar, label: "M/M_sun"),
                checkedNonnegativeFloat(mdotPayloadGPerS, label: directBasis ? "unavailable Mdot exact-zero" : "Mdot g/s"),
                checkedNonnegativeFloat(mdotPayloadRatio, label: directBasis ? "unavailable Mdot-ratio exact-zero" : "Mdot/Mdot_Edd")
            ),
            inputs: SIMD4<Float>(
                checkedFloat(muE, label: "mu_e"),
                checkedNonnegativeFloat(mdotCodePayload, label: directBasis ? "unavailable mdot_code exact-zero" : "mdot_code"),
                checkedNonnegativeFloat(etaPayload, label: directBasis ? "unavailable eta exact-zero" : "eta"),
                checkedNonnegativeFloat(hydrogenFraction, label: "hydrogen mass fraction")
            ),
            provenanceHash0: SIMD4<UInt32>(
                metadataSHA.words[0], metadataSHA.words[1], metadataSHA.words[2], metadataSHA.words[3]
            ),
            provenanceHash1: SIMD4<UInt32>(
                metadataSHA.words[4], metadataSHA.words[5], metadataSHA.words[6], metadataSHA.words[7]
            )
        )
        guard GRMHDPhysicalUnitsNormalizationBasis.name(for: payload.header.z) == input.normalizationBasis,
              GRMHDPhysicalUnitsNormalizationBasis.scalarContractValid(payload) else {
            fail("calibrated GRMHD payload violates its normalization-basis scalar contract")
        }
        return GRMHDPhysicalUnitsResolution(
            payload: payload,
            nativeGrid: nativeGrid,
            runtimeNativePrimitiveSampling: runtimeNative,
            calibrated: true,
            exactPrimitiveVectors: exactPrimitiveVectors,
            finitePositiveThetaeField: thermalDomain.valid,
            thetaeMinimum: thermalDomain.minimum,
            thetaeMaximum: thermalDomain.maximum,
            sidecarRenderClassification: units.renderClassification,
            sidecarCalibrationScope: units.calibrationScope ?? "unspecified-by-sidecar",
            metadataSHA256: metadataSHA.hex,
            nativeRendererSourceFileCount: nativeMetalBinding.sourceFileCount,
            nativeRendererSourceAggregateSHA256:
                nativeMetalBinding.sourceAggregateSHA256,
            status: directBasis
                ? "calibrated-direct-scale-bridge-diagnostic-only"
                : "calibrated-scale-bridge-diagnostic-only",
            absoluteFluxClaimAllowed: false
        )
    }

    /// Resolve the host half of RT-COV-1b without widening PackedParams.  Auto
    /// is deliberately conservative: it selects the strict lane only when the
    /// complete source/unit/vector/scalar-transfer domain is already proven.
    static func resolveCovariantTransfer(
        requestedRaw: String,
        diskPhysicsModeID: UInt32,
        diskVolumeFormatArg: UInt32,
        metricArg: Int32,
        spinArg: Double,
        physicalUnits: GRMHDPhysicalUnitsResolution,
        diskGrmhdVelScaleArg: Double,
        diskGrmhdDensityScaleArg: Double,
        diskGrmhdBScaleArg: Double,
        diskGrmhdEmissionScaleArg: Double,
        diskGrmhdAbsorptionScaleArg: Double,
        grmhdTransportAlphaScaleArg: Double,
        diskGrmhdDebugID: UInt32,
        diskPolarizedRTEnabled: Bool,
        visibleModeEnabled: Bool,
        photosphereRhoThresholdResolved: Double,
        rayBundleEnabled: Bool,
        rayBundleActive: Bool,
        grmhdBranchIsolationID: UInt32,
        grmhdSmoothWeightModeID: UInt32,
        grmhdSmoothEmissionScaleArg: Double,
        grmhdCloudEmissionScaleArg: Double,
        diskAtlasEnabled: Bool,
        diskPrecisionTextureArg: Double,
        diskPrecisionCloudsEnabled: Bool,
        diskCloudCoverageArg: Double,
        diskCloudOpticalDepthArg: Double,
        diskCloudPorosityArg: Double,
        diskCloudShadowStrengthArg: Double,
        backgroundModeID: UInt32,
        backgroundStarDensityArg: Float,
        backgroundStarStrengthArg: Float,
        backgroundNebulaStrengthArg: Float
    ) -> GRMHDCovariantTransferResolution {
        let requested: String
        switch requestedRaw.lowercased() {
        case "auto":
            requested = "auto"
        case "off", "false", "0", "no":
            requested = "off"
        case "on", "true", "1", "yes", "strict", "v1":
            requested = "on"
        default:
            fail("invalid --grmhd-covariant-transfer \(requestedRaw). use auto|off|on")
        }

        if requested == "off" {
            if diskVolumeFormatArg == 2 {
                fail("native HARM format 2 is only valid with strict scalar --grmhd-covariant-transfer on/auto")
            }
            return GRMHDCovariantTransferResolution(
                requested: requested,
                enabled: false,
                status: "explicit-off"
            )
        }

        var blockers: [String] = []
        if diskPhysicsModeID != 3 { blockers.append("disk physics mode is not GRMHD (3)") }
        if diskVolumeFormatArg != 1 && diskVolumeFormatArg != 2 {
            blockers.append("GRMHD volume format is neither derived-v1 nor native-HARM-v2")
        }
        if metricArg != 1 || !spinArg.isFinite || spinArg == 0.0 || Float(spinArg) == 0.0 {
            blockers.append("nonzero Kerr metric specialization is required")
        }
        if !physicalUnits.calibrated { blockers.append("physicalUnitsV1 is not calibrated") }
        if diskVolumeFormatArg == 2 {
            if !physicalUnits.runtimeNativePrimitiveSampling {
                blockers.append("native HARM primitive sampling metadata/buffer-8 is not proven")
            }
            if physicalUnits.exactPrimitiveVectors {
                blockers.append("native bit 11 must be mutually exclusive with derived-vector bit 7")
            }
        } else {
            if !physicalUnits.exactPrimitiveVectors {
                blockers.append("exact source-faithful HARM primitive vectors are not proven")
            }
            if !physicalUnits.finitePositiveThetaeField {
                blockers.append("verified vol0 must contain finite positive Theta_e in every voxel")
            }
        }
        if diskGrmhdVelScaleArg != 1.0 { blockers.append("--disk-grmhd-vel-scale must equal exactly 1") }
        if diskGrmhdDensityScaleArg != 1.0 || diskGrmhdBScaleArg != 1.0 ||
            diskGrmhdEmissionScaleArg != 1.0 || diskGrmhdAbsorptionScaleArg != 1.0 ||
            grmhdTransportAlphaScaleArg != 1.0 {
            blockers.append("all GRMHD density/B/emission/absorption/transport scales must equal exactly 1")
        }
        let allowedStrictDiagnosticLedgers: Set<UInt32> = [66, 67, 68, 69]
        if diskGrmhdDebugID != 0 &&
            !allowedStrictDiagnosticLedgers.contains(diskGrmhdDebugID) {
            blockers.append("GRMHD debug output is neither scalar Stokes-I radiance nor an allowed invariant/coefficient/sigma ledger")
        }
        if diskPolarizedRTEnabled { blockers.append("polarized transfer is outside scalar Stokes-I v1") }
        if visibleModeEnabled { blockers.append("visible multi-band mode is outside single-frequency scalar v1") }
        if photosphereRhoThresholdResolved != 0.0 {
            blockers.append("visible photosphere density threshold must be exactly 0")
        }
        if rayBundleEnabled || rayBundleActive {
            blockers.append("ray-bundle tracing must not be requested for scalar v1")
        }
        if grmhdBranchIsolationID != 0 || grmhdSmoothWeightModeID != 0 ||
            grmhdSmoothEmissionScaleArg != 1.0 || grmhdCloudEmissionScaleArg != 1.0 {
            blockers.append("GRMHD branch isolation/weight/emission modifiers must be neutral")
        }
        if diskAtlasEnabled || diskPrecisionTextureArg != 0.0 || diskPrecisionCloudsEnabled ||
            diskCloudCoverageArg != 0.0 || diskCloudOpticalDepthArg != 0.0 ||
            diskCloudPorosityArg != 0.0 || diskCloudShadowStrengthArg != 0.0 {
            blockers.append("atlas, precision texture, and cloud source modifiers must be disabled")
        }
        if backgroundModeID != 0 || backgroundStarDensityArg != 0.0 ||
            backgroundStarStrengthArg != 0.0 || backgroundNebulaStrengthArg != 0.0 {
            blockers.append("far-boundary incident radiance is not implemented; background must be off")
        }

        if !blockers.isEmpty {
            if requested == "on" || diskVolumeFormatArg == 2 {
                fail(
                    "--grmhd-covariant-transfer on failed its strict RT-COV-1b host gate: "
                    + blockers.joined(separator: "; ")
                )
            }
            return GRMHDCovariantTransferResolution(
                requested: requested,
                enabled: false,
                status: "auto-off: " + blockers.joined(separator: "; ")
            )
        }

        return GRMHDCovariantTransferResolution(
            requested: requested,
            enabled: true,
            status: requested == "auto" ? "auto-enabled-strict-v1" : "explicit-enabled-strict-v1"
        )
    }

    /// RT-COV-1b is a single-event, fast-light scalar transfer contract.  Keep
    /// the temporal observer gate separate from the source/unit gate because
    /// the worldline schedule is resolved later in ParamsBuilder.
    static func restrictCovariantTransferToInstantaneousObserver(
        _ resolution: GRMHDCovariantTransferResolution,
        runtimeNativePrimitiveSampling: Bool,
        observerWorldlinePresent: Bool,
        observerShutterMode: String,
        observerShutterDurationSeconds: Double,
        observerAcquisitionSpanSeconds: Double,
        observerRowDelaySeconds: Double,
        motionBlurSamples: Int,
        shutterFlowTimeSpan: Double
    ) -> GRMHDCovariantTransferResolution {
        guard resolution.enabled else { return resolution }

        var blockers: [String] = []
        if observerWorldlinePresent {
            blockers.append("observer worldlines are outside the single instantaneous observer scope")
        }
        if motionBlurSamples != 1 {
            blockers.append("--motion-blur-samples must equal exactly 1")
        }
        if shutterFlowTimeSpan != 0.0 {
            blockers.append("the source shutter-flow time span must equal exactly 0")
        }
        if observerShutterMode != "instantaneous" {
            blockers.append("observer shutter mode must be instantaneous")
        }
        if observerShutterDurationSeconds != 0.0 ||
            observerAcquisitionSpanSeconds != 0.0 ||
            observerRowDelaySeconds != 0.0 {
            blockers.append("observer shutter duration, acquisition span, and row delay must equal exactly 0")
        }
        guard !blockers.isEmpty else { return resolution }

        if resolution.requested == "on" || runtimeNativePrimitiveSampling {
            fail(
                "--grmhd-covariant-transfer on failed its strict RT-COV-1b temporal gate: "
                + blockers.joined(separator: "; ")
            )
        }
        return GRMHDCovariantTransferResolution(
            requested: resolution.requested,
            enabled: false,
            status: "auto-off: " + blockers.joined(separator: "; ")
        )
    }

    private static func validateEHTRBetaClosure(
        _ closure: GRMHDUnitsMetadataRoot.PhysicalUnits.ElectronClosure,
        topLevelClosure: GRMHDUnitsMetadataRoot.PhysicalUnits.ElectronClosure?,
        exactPrimitiveVectors: Bool,
        sourceFidelity: GRMHDUnitsMetadataRoot.SourceFidelity?,
        resampling: GRMHDUnitsMetadataRoot.EHTRBetaResamplingValidation?
    ) -> Bool {
        let exactFormula =
            "beta=(gammaFluid-1)*u/(0.5*b_mu_b^mu); "
            + "x=(beta/betaCritical)^2; R=(Rlow+Rhigh*x)/(1+x); "
            + "Thetae=(m_p/m_e)*(gammaElectron-1)*(gammaIon-1)/"
            + "((gammaIon-1)+(gammaElectron-1)*R)*(u/rho)"
        let evaluationFormula =
            "p=(gammaFluid-1)*u; pmag=0.5*b_mu_b^mu; b=betaCritical*pmag; "
            + "s=max(p,b); w=(p/s)^2/((p/s)^2+(b/s)^2); R=Rlow*(1-w)+Rhigh*w"
        guard closure.schema == "ehtRBetaElectronClosureV1",
              closure.model == "eht-r-beta-v1",
              closure.version == 1,
              closure.type == "exact_eht_rbeta_electron_temperature",
              closure.requestedModel == "eht-r-beta-v1",
              closure.appliedModel == "eht-r-beta-v1",
              closure.inputsExplicit,
              closure.compositionAssumption == "fully-ionized-hydrogen-X1-ne-equals-ni",
              closure.exactFormula == exactFormula,
              closure.evaluationFormula == evaluationFormula,
              closure.betaConvention == "beta=p_gas/p_mag",
              closure.pressureDefinition == "p_gas=(gammaFluid-1)*u",
              closure.magneticPressureDefinition == "p_mag=0.5*b_mu_b^mu",
              closure.magneticInvariantSource == "b_mu_b^mu",
              closure.uToThetae == nil,
              closure.adiabaticGamma == nil,
              closure.floorsApplied == false,
              closure.ceilingsApplied == false,
              closure.invalidCellPolicy == "fail-closed",
              closure.exactPrimitiveVectors == true,
              closure.sourceFieldsFaithful == true,
              topLevelClosure.map({ sameEHTRBetaClosure(closure, $0) }) == true,
              exactPrimitiveVectors,
              sourceFidelity?.resolvedPolicy == "source-faithful",
              sourceFidelity?.sourceFieldsFaithful == true,
              sourceFidelity?.postprocessModified == false,
              resampling?.schema == "ehtRBetaResamplingValidationV1",
              resampling?.policy == "finite-positive-fail-closed-no-floor",
              resampling?.rhoInvalidCellCount == 0,
              resampling?.thetaeInvalidCellCount == 0,
              resampling?.rhoFloorApplied == false,
              resampling?.thetaeFloorApplied == false,
              resampling?.targetDomainContainedInSource == true,
              let minimumRho = resampling?.minimumRho,
              minimumRho.isFinite, minimumRho > 0,
              let minimumThetae = resampling?.minimumThetae,
              minimumThetae.isFinite, minimumThetae > 0,
              closure.rLow.isFinite, closure.rLow > 0,
              closure.rHigh.isFinite, closure.rHigh > 0,
              let gammaFluid = closure.gammaFluid,
              gammaFluid.isFinite, gammaFluid > 1.0, gammaFluid <= 2.0,
              let gammaElectron = closure.gammaElectron,
              close(gammaElectron, 4.0 / 3.0, rel: 2.0e-15),
              let gammaIon = closure.gammaIon,
              close(gammaIon, 5.0 / 3.0, rel: 2.0e-15),
              let betaCritical = closure.betaCritical,
              close(betaCritical, 1.0, rel: 2.0e-15),
              let sidecarProtonMassG = closure.protonMassG,
              close(sidecarProtonMassG, protonMassG, rel: 2.0e-15),
              let sidecarElectronMassG = closure.electronMassG,
              close(sidecarElectronMassG, electronMassG, rel: 2.0e-15),
              let massRatio = closure.protonToElectronMassRatio,
              close(massRatio, protonMassG / electronMassG, rel: 2.0e-15),
              validateGammaProvenance(closure),
              validateEHTRBetaReferencePins(closure.referencePins) else {
            return false
        }
        return true
    }

    /// The builder intentionally emits the closure twice: once beside the
    /// resampled field for data provenance and once inside physicalUnitsV1 for
    /// the runtime scale bridge.  Treat disagreement as metadata corruption;
    /// accepting either copy alone would let R/gamma/source provenance be
    /// changed without changing the volume bytes or the other authoritative
    /// declaration.
    private static func sameEHTRBetaClosure(
        _ lhs: GRMHDUnitsMetadataRoot.PhysicalUnits.ElectronClosure,
        _ rhs: GRMHDUnitsMetadataRoot.PhysicalUnits.ElectronClosure
    ) -> Bool {
        func same(_ a: Double?, _ b: Double?) -> Bool {
            switch (a, b) {
            case (nil, nil): return true
            case let (.some(x), .some(y)): return x == y
            default: return false
            }
        }
        func samePin(
            _ a: GRMHDUnitsMetadataRoot.PhysicalUnits.ElectronClosure.ReferencePin?,
            _ b: GRMHDUnitsMetadataRoot.PhysicalUnits.ElectronClosure.ReferencePin?
        ) -> Bool {
            switch (a, b) {
            case (nil, nil): return true
            case let (.some(x), .some(y)):
                return x.commit == y.commit && x.file == y.file &&
                    x.fileSHA256 == y.fileSHA256 &&
                    x.relevantLines == y.relevantLines && x.url == y.url
            default: return false
            }
        }
        return lhs.schema == rhs.schema && lhs.model == rhs.model &&
            lhs.version == rhs.version && lhs.type == rhs.type &&
            lhs.requestedModel == rhs.requestedModel &&
            lhs.appliedModel == rhs.appliedModel &&
            lhs.inputsExplicit == rhs.inputsExplicit &&
            same(lhs.rLow, rhs.rLow) && same(lhs.rHigh, rhs.rHigh) &&
            same(lhs.uToThetae, rhs.uToThetae) &&
            same(lhs.adiabaticGamma, rhs.adiabaticGamma) &&
            lhs.compositionAssumption == rhs.compositionAssumption &&
            lhs.exactFormula == rhs.exactFormula &&
            lhs.evaluationFormula == rhs.evaluationFormula &&
            lhs.betaConvention == rhs.betaConvention &&
            lhs.pressureDefinition == rhs.pressureDefinition &&
            lhs.magneticPressureDefinition == rhs.magneticPressureDefinition &&
            lhs.magneticInvariantSource == rhs.magneticInvariantSource &&
            same(lhs.gammaFluid, rhs.gammaFluid) &&
            lhs.gammaFluidSource == rhs.gammaFluidSource &&
            lhs.gammaFluidDatasetPaths == rhs.gammaFluidDatasetPaths &&
            same(lhs.gammaElectron, rhs.gammaElectron) &&
            lhs.gammaElectronSource == rhs.gammaElectronSource &&
            lhs.gammaElectronDatasetPaths == rhs.gammaElectronDatasetPaths &&
            same(lhs.gammaIon, rhs.gammaIon) &&
            lhs.gammaIonSource == rhs.gammaIonSource &&
            lhs.gammaIonDatasetPaths == rhs.gammaIonDatasetPaths &&
            same(lhs.betaCritical, rhs.betaCritical) &&
            same(lhs.protonMassG, rhs.protonMassG) &&
            same(lhs.electronMassG, rhs.electronMassG) &&
            same(lhs.protonToElectronMassRatio, rhs.protonToElectronMassRatio) &&
            lhs.floorsApplied == rhs.floorsApplied &&
            lhs.ceilingsApplied == rhs.ceilingsApplied &&
            lhs.invalidCellPolicy == rhs.invalidCellPolicy &&
            lhs.exactPrimitiveVectors == rhs.exactPrimitiveVectors &&
            lhs.sourceFieldsFaithful == rhs.sourceFieldsFaithful &&
            samePin(lhs.referencePins?.ipole, rhs.referencePins?.ipole) &&
            samePin(lhs.referencePins?.blacklight, rhs.referencePins?.blacklight)
    }

    private static func validateGammaProvenance(
        _ closure: GRMHDUnitsMetadataRoot.PhysicalUnits.ElectronClosure
    ) -> Bool {
        guard let fluidSource = closure.gammaFluidSource,
              let fluidPaths = closure.gammaFluidDatasetPaths,
              let electronSource = closure.gammaElectronSource,
              let electronPaths = closure.gammaElectronDatasetPaths,
              let ionSource = closure.gammaIonSource,
              let ionPaths = closure.gammaIonDatasetPaths else {
            return false
        }
        let validFluidPaths = fluidPaths == ["header/gam"] ||
            fluidPaths == ["header/gamma"] ||
            fluidPaths == ["header/gam", "header/gamma"]
        let validFluidSource = (
            fluidPaths.isEmpty && fluidSource == "cli:--adiabatic-gamma"
        ) || (
            validFluidPaths && fluidSource == "hdf5:" + fluidPaths.joined(separator: ",")
        )
        let allowedElectronPaths = ["header/gam_e", "header/gamma_e", "gam_e", "gamma_e"]
        let allowedIonPaths = ["header/gam_p", "header/gamma_p", "gam_p", "gamma_p"]
        let validElectronPaths = electronPaths == allowedElectronPaths.filter { electronPaths.contains($0) }
        let validIonPaths = ionPaths == allowedIonPaths.filter { ionPaths.contains($0) }
        let validElectronSource = electronPaths.isEmpty
            ? electronSource == "fixed:eht-r-beta-v1"
            : electronSource == "hdf5-validated-fixed-v1:" + electronPaths.joined(separator: ",")
        let validIonSource = ionPaths.isEmpty
            ? ionSource == "fixed:eht-r-beta-v1"
            : ionSource == "hdf5-validated-fixed-v1:" + ionPaths.joined(separator: ",")
        return validFluidSource && validElectronPaths && validIonPaths &&
            validElectronSource && validIonSource
    }

    private static func validateEHTRBetaReferencePins(
        _ pins: GRMHDUnitsMetadataRoot.PhysicalUnits.ElectronClosure.ReferencePins?
    ) -> Bool {
        guard let ipole = pins?.ipole, let blacklight = pins?.blacklight else { return false }
        return ipole.commit == "7f7a482cf91125aeeeb9c431485bba680e8941d7" &&
            ipole.file == "model/iharm/model.c" &&
            ipole.fileSHA256 == "2b6765ee3bfd439ec24a090dd27a79ad109f30540d1d84acc319906cfb26ff7c" &&
            ipole.relevantLines == "633-654" &&
            ipole.url == "https://github.com/AFD-Illinois/ipole/blob/7f7a482cf91125aeeeb9c431485bba680e8941d7/model/iharm/model.c#L633-L654" &&
            blacklight.commit == "a7c721529d45a767ae51b9b965ebb93483fd1995" &&
            blacklight.file == "src/radiation_integrator/simulation_coefficients.cpp" &&
            blacklight.fileSHA256 == "849396e42e9f748ccde1b23b93a5c41807c70ecc63f6885405207c1ac568088c" &&
            blacklight.relevantLines == "325-347" &&
            blacklight.url == "https://github.com/c-white/blacklight/blob/a7c721529d45a767ae51b9b965ebb93483fd1995/src/radiation_integrator/simulation_coefficients.cpp#L325-L347"
    }

    /// Admit only the exact, hash-bound native HARM layout.  Native products
    /// deliberately keep bit 7 clear: no derived beta/B field is stored.
    /// Bit 11 instead proves that the renderer will interpolate all eight
    /// primitives at one common coordinate and close the state afterward.
    private static func validateNativeSourceAndProducerProvenance(
        _ root: GRMHDUnitsMetadataRoot
    ) {
        let requiredOrder = ["RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3"]
        guard let source = root.source,
              let sourceSHA = root.sourceSHA256,
              let provenance = root.sourceProvenanceV1,
              let producer = root.producerProvenanceV1,
              provenance.schema == "grmhdNativeHDF5SourceProvenanceV1",
              provenance.algorithm.lowercased() == "sha256",
              canonicalPath(source) == canonicalPath(provenance.sourcePath),
              constantTimeHexEqual(sourceSHA, provenance.sourceSHA256),
              provenance.primitiveDatasetPath == "prims",
              provenance.primitiveNamesDatasetPath == "header/prim_names",
              ["<f4", ">f4", "=f4"].contains(provenance.primitiveDatasetDType),
              provenance.primitiveDatasetShape.count == 4,
              Array(provenance.primitiveDatasetShape.prefix(3)) == [root.z, root.phi, root.r],
              provenance.primitiveDatasetShape[3] == provenance.sourcePrimitiveNames.count,
              provenance.primitiveOrder == requiredOrder,
              provenance.sourcePrimitiveNames.count >= requiredOrder.count,
              Set(provenance.sourcePrimitiveNames).count == provenance.sourcePrimitiveNames.count,
              Set(provenance.sourcePrimitiveNames).isSuperset(of: Set(requiredOrder)),
              producer.schema == "grmhdNativeProductProducerV1",
              producer.writeMode == "x1-slab-temporary-hash-verify-atomic-replace-metadata-last",
              producer.slabN1 >= 1, producer.slabN1 <= root.z else {
            fail("runtime-native source/dataset/producer provenance is incomplete")
        }
        let sourcePath = canonicalPath(source)
        guard FileManager.default.fileExists(atPath: sourcePath),
              let attributes = try? FileManager.default.attributesOfItem(atPath: sourcePath),
              let sourceBytes = attributes[.size] as? NSNumber,
              sourceBytes.intValue == provenance.sourceByteCount,
              let actualSourceSHA = sha256File(sourcePath),
              constantTimeHexEqual(actualSourceSHA, provenance.sourceSHA256) else {
            fail("runtime-native source HDF5 path/size/SHA-256 binding is stale")
        }
        for (label, path, expectedSHA) in [
            ("builder", producer.builderPath, producer.builderSHA256),
            ("contract", producer.contractPath, producer.contractSHA256),
        ] {
            guard let actualSHA = sha256File(canonicalPath(path)),
                  constantTimeHexEqual(actualSHA, expectedSHA) else {
                fail("runtime-native \(label) provenance is stale; rebuild the cache")
            }
        }
    }

    private static func validateNativeMetalAttestation(
        _ root: GRMHDUnitsMetadataRoot,
        nativeGrid: GRMHDNativeGridV1
    ) -> (sourceFileCount: Int, sourceAggregateSHA256: String) {
        let mutations = [
            "axis_transpose", "channel_swap", "omit_x3_half_cell",
            "reverse_phi_shift", "theta_over_pi",
        ]
        let oracleChecks = [
            "actualMetalReadbackHeadersValid", "actualMetalReadbackFinite",
            "diagnosticProbeV2StrideMatches",
            "rawInterpolatedPrimitiveRHOMatchesBinary64Oracle",
            "rawInterpolatedPrimitiveUUMatchesBinary64Oracle",
            "rawInterpolatedPrimitiveU1MatchesBinary64Oracle",
            "rawInterpolatedPrimitiveU2MatchesBinary64Oracle",
            "rawInterpolatedPrimitiveU3MatchesBinary64Oracle",
            "rawInterpolatedPrimitiveB1MatchesBinary64Oracle",
            "rawInterpolatedPrimitiveB2MatchesBinary64Oracle",
            "rawInterpolatedPrimitiveB3MatchesBinary64Oracle",
            "rhoMatchesBinary64Oracle", "thetaeMatchesBinary64Oracle",
            "betaMatchesBinary64Oracle", "bMatchesBinary64Oracle",
            "bSquaredMatchesBinary64Oracle", "nativeCoordinateMappingMatches",
            "uKSMatchesBinary64Oracle", "bKSMatchesBinary64Oracle",
            "binary64TransportDirectionsAreNull",
            "nativeTransportRadialMatchesBinary64Oracle",
            "nativeTransportTangentialMatchesBinary64Oracle",
            "nativeTransportPolarMatchesBinary64Oracle",
            "nativeTransportNearBMatchesBinary64Oracle",
            "metalClosureInvariantsWithinTolerance",
            "oracleMutationDetected_close_vectors_before_interpolation",
            "oracleMutationDetected_close_thetae_before_interpolation",
        ]
        guard let attestation = root.runtimeMetalValidationV1,
              attestation.schema == "grmhdNativeRuntimeMetalAttestationV1",
              attestation.validationSchema == "grmhdNativeRuntimeMetalValidationV1",
              attestation.actualMetalReadbackPassed,
              attestation.diagnosticProbeKernel == "grmhdNativeRuntimeProbeV2",
              attestation.diagnosticProbeVersion == 2,
              attestation.diagnosticProbeOutputStrideBytes == 208,
              attestation.directRawEightPrimitiveReadbackPassed,
              attestation.multidirectionTransportReadbackPassed,
              attestation.runtimePrimitiveFirstOrderingProven,
              attestation.runtimeNumericAgreementWithinDeclaredBinary32Tolerance,
              !attestation.runtimeMathematicalExactness,
              !attestation.scientificPromotionPassed,
              attestation.requiredMutationNames == mutations,
              attestation.queryCount >= 96,
              attestation.rendererSourceFileCount > 0,
              root.sourceFidelity?.sampledPrimitiveFieldRepresentationExact == false,
              root.sourceFidelity?.runtimePrimitiveFirstOrderingProven == true,
              root.sourceFidelity?.runtimeNumericAgreementWithinDeclaredBinary32Tolerance == true,
              root.sourceFidelity?.runtimeMathematicalExactness == false,
              root.sourceFidelity?.sampledPrimitiveFieldRepresentation ==
                "actual-metal-validated-common-float-trilinear-native-primitives-then-harm-and-eht-rbeta-closure-within-declared-binary32-tolerance" else {
            fail("runtime-native product lacks the required per-product actual-Metal attestation")
        }
        let reportPath = canonicalPath(attestation.reportPath)
        guard let attributes = try? FileManager.default.attributesOfItem(atPath: reportPath),
              let byteCount = attributes[.size] as? NSNumber,
              byteCount.intValue == attestation.reportByteCount,
              let reportSHA = sha256File(reportPath),
              constantTimeHexEqual(reportSHA, attestation.reportSHA256),
              let reportData = try? Data(contentsOf: URL(fileURLWithPath: reportPath)),
              let report = try? JSONDecoder().decode(
                GRMHDUnitsMetadataRoot.NativeMetalValidationReport.self,
                from: reportData
              ),
              report.schema == attestation.validationSchema,
              report.status == "PASS-SCOPED", report.passed,
              report.runtimePrimitiveFirstOrderingProven,
              report.runtimeNumericAgreementWithinDeclaredBinary32Tolerance,
              !report.runtimeMathematicalExactness,
              report.queryCount == attestation.queryCount,
              report.device.rows == report.queryCount,
              report.queryCount >= 96,
              !report.scientificPromotionPassed,
              report.diagnosticProbeABI.kernel == attestation.diagnosticProbeKernel,
              report.diagnosticProbeABI.version == attestation.diagnosticProbeVersion,
              report.diagnosticProbeABI.outputStrideBytes ==
                attestation.diagnosticProbeOutputStrideBytes,
              report.diagnosticProbeABI.inputStrideBytes == 16,
              !report.diagnosticProbeABI.productionPackedParamsChanged,
              report.rendererProductPairSource.schema ==
                "rendererProductPairSourceAggregateV1",
              report.rendererProductPairSource.sourceSelection ==
                RendererProductPairContract.sourceSelection,
              report.rendererProductPairSource.sourceFileCount ==
                attestation.rendererSourceFileCount,
              constantTimeHexEqual(
                report.rendererProductPairSource.sourceAggregateSHA256,
                attestation.rendererSourceAggregateSHA256
              ),
              let sourceListSHA = sha256File(canonicalPath(
                report.rendererProductPairSource.sourceListPath
              )),
              constantTimeHexEqual(
                sourceListSHA,
                report.rendererProductPairSource.sourceListSHA256
              ),
              oracleChecks.allSatisfy({ report.checks[$0] == true }),
              report.checks.values.allSatisfy({ $0 }),
              mutations.allSatisfy({
                report.checks["metalMutationDetected_\($0)"] == true &&
                report.metalMutationWitnesses[$0]?.detected == true
              }),
              canonicalPath(report.product.source) == canonicalPath(root.source ?? ""),
              constantTimeHexEqual(
                report.product.sourceSHA256,
                root.sourceProvenanceV1?.sourceSHA256 ?? ""
              ),
              report.product.sourceSpin.isFinite,
              abs(report.product.sourceSpin - Double(nativeGrid.gridStart.w)) <= 2.0e-7,
              canonicalPath(report.product.vol0) == canonicalPath(root.vol0),
              canonicalPath(report.product.vol1) == canonicalPath(root.vol1),
              constantTimeHexEqual(
                report.product.vol0SHA256,
                root.volumeProvenanceV1?.vol0SHA256 ?? ""
              ),
              constantTimeHexEqual(
                report.product.vol1SHA256,
                root.volumeProvenanceV1?.vol1SHA256 ?? ""
              ),
              report.product.dimensions.widthX3 == root.r,
              report.product.dimensions.heightX2 == root.phi,
              report.product.dimensions.depthX1 == root.z else {
            fail("runtime-native actual-Metal report is missing, stale, or failed")
        }
        var gridBytes = nativeGrid
        let gridData = withUnsafeBytes(of: &gridBytes) { Data($0) }
        guard gridData.count == 128,
              let gridArtifact = report.artifacts["nativeGrid"],
              constantTimeHexEqual(sha256(gridData).hex, gridArtifact.sha256) else {
            fail("runtime-native actual-Metal report does not bind the current 128-byte grid payload")
        }
        guard let queryArtifact = report.artifacts["queries"],
              queryArtifact.byteCount == report.queryCount * 16,
              let queryAttributes = try? FileManager.default.attributesOfItem(
                atPath: canonicalPath(queryArtifact.path)
              ),
              let queryBytes = queryAttributes[.size] as? NSNumber,
              queryBytes.intValue == queryArtifact.byteCount,
              let querySHA = sha256File(canonicalPath(queryArtifact.path)),
              constantTimeHexEqual(querySHA, queryArtifact.sha256) else {
            fail("runtime-native actual-Metal query corpus is missing or stale")
        }
        for name in [
            "integralMetal", "volumeRTMetal", "grMathMetal", "validator",
            "binary64Oracle", "contract",
        ] {
            guard let artifact = report.artifacts[name],
                  let actualSHA = sha256File(canonicalPath(artifact.path)),
                  constantTimeHexEqual(actualSHA, artifact.sha256) else {
                fail("runtime-native actual-Metal \(name) source provenance is stale")
            }
        }
        return (
            attestation.rendererSourceFileCount,
            attestation.rendererSourceAggregateSHA256.lowercased()
        )
    }

    private static func validateNativeRuntimeGrid(
        _ root: GRMHDUnitsMetadataRoot,
        rendererSpin: Double
    ) -> GRMHDNativeGridV1 {
        guard let grid = root.nativeRuntimeGridV1,
              grid.schema == "GRMHDNativeGridV1",
              grid.version == 1,
              grid.byteSize == 128,
              grid.provenanceKind == GRMHDNativeGridProvenanceKind.metadataAndVolumeSHA256,
              grid.primitiveOrderVersion == 1,
              grid.primitiveOrder == ["RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3"],
              root.vol0Channels == ["RHO", "UU", "U1", "U2"],
              root.vol1Channels == ["U3", "B1", "B2", "B3"],
              root.native3D == true,
              grid.n1 >= 2, grid.n2 >= 2, grid.n3 >= 4,
              grid.metalWidth == grid.n3,
              grid.metalHeight == grid.n2,
              grid.metalDepth == grid.n1,
              grid.memoryOrder == ["x1", "x2", "x3", "channel"],
              grid.nativeShape == [grid.n1, grid.n2, grid.n3],
              grid.metalExtent.width == grid.n3,
              grid.metalExtent.height == grid.n2,
              grid.metalExtent.depth == grid.n1,
              grid.scalarEncoding == "little-endian-float32-no-log",
              !grid.logEncoded, !grid.floorsApplied, !grid.clampsApplied,
              !grid.smoothingApplied, !grid.cropped, !grid.resampled,
              root.memoryOrder == grid.memoryOrder,
              root.nativeShape == grid.nativeShape,
              root.metalExtent?.width == grid.n3,
              root.metalExtent?.height == grid.n2,
              root.metalExtent?.depth == grid.n1,
              root.nativeStoragePolicyV1?.schema ==
                "grmhdNativeStoragePolicyV1",
              root.nativeStoragePolicyV1?.scalarEncoding ==
                "little-endian-float32-no-log",
              root.nativeStoragePolicyV1?.logEncoded == false,
              root.nativeStoragePolicyV1?.floorsApplied == false,
              root.nativeStoragePolicyV1?.clampsApplied == false,
              root.nativeStoragePolicyV1?.smoothingApplied == false,
              root.nativeStoragePolicyV1?.cropped == false,
              root.nativeStoragePolicyV1?.resampled == false,
              root.r == grid.n3, root.phi == grid.n2, root.z == grid.n1,
              grid.chart == "FMKS",
              grid.baseCoordinates == "SPHERICAL_KS",
              grid.uniformSingleLevel,
              grid.ghostZones == 0,
              grid.periodicX3,
              grid.fastLight,
              grid.primitiveFirstClosure,
              grid.sourceFieldsFaithful,
              !grid.derivedFieldsStored,
              let source = root.sourceFormat,
              source.type == "primitive_prims",
              source.coordinates == "FMKS",
              source.baseCoordinates == "SPHERICAL_KS",
              source.azimuthCoordinate == "spherical ingoing Kerr-Schild phi_KS=x3",
              source.spin.map({ closeSigned($0, rendererSpin, rel: 2.0e-12) }) == true,
              let contract = root.sourceContract,
              contract.formatFamily == "KHARMA/IHARM",
              contract.chart?.status == "resolved",
              contract.chart?.value == "FMKS",
              contract.scientificMetadataComplete == true,
              contract.spin?.status == "resolved",
              contract.spin?.value.map({ closeSigned($0, rendererSpin, rel: 2.0e-12) }) == true,
              contract.radius?.inputUnit == "M=GM/c^2",
              contract.radius?.outputUnit == "r/r_s with r_s=2GM/c^2",
              contract.radius?.rToRs.map({ close($0, grid.rToRs, rel: 2.0e-15) }) == true,
              root.sourceFidelity?.resolvedPolicy == "source-faithful",
              root.sourceFidelity?.sourceFieldsFaithful == true,
              root.sourceFidelity?.postprocessModified == false else {
            fail("native GRMHD metadata does not satisfy the source/layout fidelity contract")
        }

        let scalars = [
            grid.startx1, grid.startx2, grid.startx3,
            grid.dx1, grid.dx2, grid.dx3, grid.sourceSpin, grid.rToRs,
            grid.hslope, grid.mksSmooth, grid.polyAlpha, grid.polyXt,
            grid.polyNorm, grid.gammaFluid, grid.rLow, grid.rHigh,
            grid.betaCritical, grid.gammaElectron, grid.gammaIon,
            grid.protonToElectronMassRatio, grid.x1CenterMin,
            grid.x1CenterMax, grid.x2CenterMin, grid.x2CenterMax,
        ]
        guard scalars.allSatisfy(\.isFinite),
              grid.dx1 > 0, grid.dx2 > 0, grid.dx3 > 0,
              grid.rToRs > 0,
              abs(grid.sourceSpin) < 1,
              closeSigned(grid.sourceSpin, rendererSpin, rel: 2.0e-12),
              grid.hslope > 0, grid.hslope <= 1,
              grid.mksSmooth >= 0,
              grid.polyXt > 0,
              grid.gammaFluid > 1, grid.gammaFluid <= 2,
              grid.rLow > 0, grid.rHigh > 0, grid.betaCritical > 0,
              close(grid.gammaElectron, 4.0 / 3.0, rel: 2.0e-15),
              close(grid.gammaIon, 5.0 / 3.0, rel: 2.0e-15),
              close(grid.protonToElectronMassRatio, protonMassG / electronMassG, rel: 2.0e-15) else {
            fail("native GRMHD grid contains invalid coordinate or closure scalars")
        }
        let roundedAlpha = grid.polyAlpha.rounded()
        guard close(grid.polyAlpha, roundedAlpha, rel: 2.0e-15),
              roundedAlpha >= 2,
              Int(roundedAlpha).isMultiple(of: 2) else {
            fail("native FMKS polyAlpha must be an even integer")
        }
        let expectedPolyNorm = 0.5 * Double.pi /
            (1.0 + 1.0 / ((grid.polyAlpha + 1.0) * pow(grid.polyXt, grid.polyAlpha)))
        let expectedX1Min = grid.startx1 + 0.5 * grid.dx1
        let expectedX1Max = grid.startx1 + (Double(grid.n1) - 0.5) * grid.dx1
        let expectedX2Min = grid.startx2 + 0.5 * grid.dx2
        let expectedX2Max = grid.startx2 + (Double(grid.n2) - 0.5) * grid.dx2
        guard close(grid.polyNorm, expectedPolyNorm, rel: 2.0e-13),
              close(grid.x1CenterMin, expectedX1Min, rel: 2.0e-13),
              close(grid.x1CenterMax, expectedX1Max, rel: 2.0e-13),
              close(grid.x2CenterMin, expectedX2Min, rel: 2.0e-13),
              close(grid.x2CenterMax, expectedX2Max, rel: 2.0e-13),
              close(Double(grid.n3) * grid.dx3, 2.0 * Double.pi, rel: 2.0e-12),
              grid.x1CenterMax > grid.x1CenterMin,
              grid.x2CenterMax > grid.x2CenterMin else {
            fail("native GRMHD grid support, periodic span, or FMKS normalization is inconsistent")
        }
        guard let n1 = UInt32(exactly: grid.n1),
              let n2 = UInt32(exactly: grid.n2),
              let n3 = UInt32(exactly: grid.n3) else {
            fail("native GRMHD dimensions exceed the buffer-8 ABI")
        }

        let flags = GRMHDNativeGridFlags.valid |
            GRMHDNativeGridFlags.fmks |
            GRMHDNativeGridFlags.sphericalKS |
            GRMHDNativeGridFlags.uniformSingleLevel |
            GRMHDNativeGridFlags.periodicX3 |
            GRMHDNativeGridFlags.fastLight |
            GRMHDNativeGridFlags.primitiveFirstClosure |
            GRMHDNativeGridFlags.metadataSHA256Bound
        return GRMHDNativeGridV1(
            header: SIMD4<UInt32>(1, 128, flags, grid.provenanceKind),
            layout: SIMD4<UInt32>(n1, n2, n3, grid.primitiveOrderVersion),
            gridStart: SIMD4<Float>(
                checkedFiniteFloat(grid.startx1, label: "native startx1"),
                checkedFiniteFloat(grid.startx2, label: "native startx2"),
                checkedFiniteFloat(grid.startx3, label: "native startx3"),
                checkedFiniteFloat(grid.sourceSpin, label: "native source spin")
            ),
            gridStep: SIMD4<Float>(
                checkedFloat(grid.dx1, label: "native dx1"),
                checkedFloat(grid.dx2, label: "native dx2"),
                checkedFloat(grid.dx3, label: "native dx3"),
                checkedFloat(grid.rToRs, label: "native r-to-rs")
            ),
            fmks: SIMD4<Float>(
                checkedFloat(grid.hslope, label: "native hslope"),
                checkedNonnegativeFloat(grid.mksSmooth, label: "native mksSmooth"),
                checkedFloat(grid.polyAlpha, label: "native polyAlpha"),
                checkedFloat(grid.polyXt, label: "native polyXt")
            ),
            closure: SIMD4<Float>(
                checkedFloat(grid.gammaFluid, label: "native gammaFluid"),
                checkedFloat(grid.rLow, label: "native Rlow"),
                checkedFloat(grid.rHigh, label: "native Rhigh"),
                checkedFloat(grid.betaCritical, label: "native betaCritical")
            ),
            constants: SIMD4<Float>(
                checkedFloat(grid.gammaElectron, label: "native gammaElectron"),
                checkedFloat(grid.gammaIon, label: "native gammaIon"),
                checkedFloat(grid.protonToElectronMassRatio, label: "native mp/me"),
                checkedFloat(grid.polyNorm, label: "native polyNorm")
            ),
            support: SIMD4<Float>(
                checkedFloat(grid.x1CenterMin, label: "native x1 min"),
                checkedFloat(grid.x1CenterMax, label: "native x1 max"),
                checkedFloat(grid.x2CenterMin, label: "native x2 min"),
                checkedFloat(grid.x2CenterMax, label: "native x2 max")
            )
        )
    }

    private static func exactPrimitiveVectorContract(
        _ root: GRMHDUnitsMetadataRoot,
        rendererSpin: Double
    ) -> Bool {
        let componentMode = "normal-observer-orthonormal-cylindrical-beta"
        let interpretation = "normal-observer orthonormal cylindrical beta (R,phi,z)"
        let magneticInterpretation =
            "fluid-comoving b spatial vector in the rotation-free boost of the "
            + "normal-observer orthonormal cylindrical triad; norm=sqrt(b_mu b^mu); "
            + "HARM code units with sqrt(4pi) absorbed"
        let nativeClosureSchema = "nativeMKSPostInterpolationClosureV1"
        let nativeQuery =
            "one common binary64 trilinear query on original HARM primitives at "
            + "x1=ln(r_M), monotonic-inverse x2(theta;x1), and periodic "
            + "x3=phi_KS=phi_BL+G(r_M)"
        let storedFrame =
            "spherical-KS normal-observer rotation-free orthonormal cylindrical "
            + "beta and fluid-comoving b; unchanged RT-COV-1b texture ABI"
        guard let source = root.sourceFormat,
              let velocity = root.velocity,
              let primitive = root.primitiveVectorTransform,
              let sourceContract = root.sourceContract,
              let chart = sourceContract.chart,
              let radius = sourceContract.radius,
              let contractSpin = sourceContract.spin,
              let mapping = root.mapping,
              let azimuth = mapping.azimuthTransform,
              let closure = mapping.postInterpolationClosure,
              let closureDiagnostics = closure.diagnostics,
              let closureResiduals = closureDiagnostics.residuals,
              let closureTolerances = closureDiagnostics.tolerances,
              let outputDomain = azimuth.outputCylindricalDomain,
              let rootRMin = root.rNormMin,
              let rootRMax = root.rNormMax,
              let rootZMax = root.zNormMax,
              let outputRMin = outputDomain.rNormMin,
              let outputRMax = outputDomain.rNormMax,
              let outputZMax = outputDomain.zNormMax,
              let sourcePhiBins = azimuth.sourcePhiBins,
              let outputPhiBins = azimuth.outputPhiBins,
              let sourcePhiStartx3 = azimuth.sourcePhiStartx3,
              let sourcePhiDx3 = azimuth.sourcePhiDx3,
              let sourcePhiSpan = azimuth.sourcePhiSpan,
              let closurePhiStartx3 = closure.sourcePhiStartx3,
              let closurePhiDx3 = closure.sourcePhiDx3,
              let thetaInverseResidual = closure.thetaInverseMaxAbsResidual,
              let queryPlanSHA256 = closure.queryPlanSHA256,
              let components = velocity.componentModes else {
            return false
        }
        let recognizedChart = chart.value == "FMKS" || chart.value == "MKS"
        let spinMatches = source.spin.map {
            closeSigned($0, rendererSpin, rel: 2.0e-12)
        } == true && contractSpin.value.map {
            closeSigned($0, rendererSpin, rel: 2.0e-12)
        } == true
        let horizonRadius = 1.0 + sqrt(max(0.0, 1.0 - rendererSpin * rendererSpin))
        let validBaseSource = source.baseCoordinateSource == "hdf5:header/base" ||
            source.baseCoordinateSource == "KHARMA/IHARM FMKS/MKS format contract"
        let finiteOutputDomain = rootRMin.isFinite && rootRMax.isFinite && rootZMax.isFinite &&
            outputRMin.isFinite && outputRMax.isFinite && outputZMax.isFinite &&
            rootRMin > 0.0 && rootRMax > rootRMin && rootZMax > 0.0 &&
            outputRMin == rootRMin && outputRMax == rootRMax && outputZMax == rootZMax &&
            rootRMin * 2.0 > horizonRadius
        let requiredResidualKeys: Set<String> = [
            "uNormKSMaxAbs", "uDotBKSMaxAbs", "bNormComovingKSMaxAbs",
            "uReconstructionKSMaxAbs", "bReconstructionKSMaxAbs",
            "uNormBLMaxAbs", "uDotBBLMaxAbs", "bSquaredKSBLMaxAbs",
            "velocityIdentityMaxAbs", "triadOrthonormalMaxAbs",
        ]
        let closureResidualsValid = Set(closureResiduals.keys) == requiredResidualKeys &&
            Set(closureTolerances.keys) == requiredResidualKeys &&
            requiredResidualKeys.allSatisfy { key in
                guard let residual = closureResiduals[key],
                      let tolerance = closureTolerances[key] else { return false }
                return residual.isFinite && tolerance.isFinite && tolerance > 0.0 &&
                    residual >= 0.0 && residual <= tolerance
            }
        let queryHashValid = queryPlanSHA256.utf8.count == 64 &&
            queryPlanSHA256.utf8.allSatisfy { byte in
                (byte >= 48 && byte <= 57) || (byte >= 97 && byte <= 102)
            }
        let phiGridValid = sourcePhiStartx3.isFinite && sourcePhiDx3.isFinite &&
            sourcePhiSpan.isFinite && sourcePhiDx3 > 0.0 &&
            abs(sourcePhiSpan - 2.0 * Double.pi) <= 2.0e-12 &&
            abs(Double(sourcePhiBins) * sourcePhiDx3 - sourcePhiSpan) <= 2.0e-12 &&
            closurePhiStartx3 == sourcePhiStartx3 && closurePhiDx3 == sourcePhiDx3
        return source.type == "primitive_prims" &&
            source.coordinates == chart.value &&
            source.baseCoordinates == "SPHERICAL_KS" && validBaseSource &&
            source.azimuthCoordinate == "spherical ingoing Kerr-Schild phi_KS=x3" &&
            source.vectorTransformWarnings?.isEmpty == true &&
            source.vectorTransformResolved == "exact-harm-utilde-ct-b" &&
            source.vectorTransformScientific == true &&
            source.storedVectorSourceFaithful == true &&
            source.velocityInterpretation == interpretation &&
            source.magneticInterpretation == magneticInterpretation &&
            velocity.primitiveVectorTransformScientific == true &&
            components.count == 3 &&
            components["vr"] == componentMode &&
            components["vphi"] == componentMode &&
            components["vz"] == componentMode &&
            primitive.resolved == "exact-harm-utilde-ct-b" &&
            primitive.scientificPreprocess == true &&
            primitive.storedVectorSourceFaithful == true &&
            primitive.postprocessModified == false &&
            primitive.details?.mode == "exact-harm-utilde-ct-b" &&
            primitive.details?.velocityOutput == interpretation &&
            primitive.details?.magneticOutput == magneticInterpretation &&
            primitive.warnings?.isEmpty == true &&
            root.vol0Channels == ["log_rho", "log_thetae", "beta_normal_R", "beta_normal_phi"] &&
            root.vol1Channels == ["beta_normal_z", "b_comoving_R", "b_comoving_phi", "b_comoving_z"] &&
            root.native3D == true &&
            sourceContract.formatFamily == "KHARMA/IHARM" &&
            sourceContract.scientificMetadataComplete == true &&
            sourceContract.warnings?.isEmpty == true &&
            chart.status == "resolved" && recognizedChart &&
            contractSpin.status == "resolved" && spinMatches &&
            radius.convention == "geometric_mass_M" &&
            radius.inputUnit == "M=GM/c^2" &&
            radius.outputUnit == "r/r_s with r_s=2GM/c^2" &&
            radius.rToRs == 0.5 &&
            mapping.type == "native_r_theta_phi_to_r_phi_z" &&
            mapping.targetCoordinateTransform == "r_sph=sqrt(R^2+z^2); theta=atan2(R,z)" &&
            mapping.sourceTheta == "target theta exactly inverted through theta(x1,x2) before native primitive interpolation" &&
            mapping.scalarInterpolation == nativeQuery &&
            azimuth.schema == "kerrSchildToBoyerLindquistAzimuthV1" &&
            azimuth.applied == true &&
            azimuth.sourceCoordinate == "spherical ingoing Kerr-Schild phi_KS=x3" &&
            azimuth.targetCoordinate == "Boyer-Lindquist phi_BL" &&
            azimuth.outputTextureAzimuth == "Boyer-Lindquist phi_BL" &&
            azimuth.differential == "dphi_KS=dphi_BL+a/Delta dr" &&
            azimuth.sourceQuery == "phi_KS=phi_BL+G(r_M)" &&
            azimuth.shiftDefinition == "G(r_M)=a/(r_+-r_-)*ln((r_M-r_+)/(r_M-r_-)); r_+-r_-=2*sqrt(1-a^2)" &&
            azimuth.equivalentStableForm == "G(r_M)=-a/sqrt(1-a^2)*atanh(sqrt(1-a^2)/(r_M-1)); G_extremal(r_M)=-a/(r_M-1)" &&
            azimuth.infinityGauge == "G(infinity)=0" &&
            azimuth.spin.map({ closeSigned($0, rendererSpin, rel: 2.0e-12) }) == true &&
            azimuth.radiusUnit == "M=GM/c^2" &&
            azimuth.targetRadiusToM.map({ close($0, 2.0, rel: 2.0e-15) }) == true &&
            azimuth.horizonRadiusM.map({ close($0, horizonRadius, rel: 2.0e-15) }) == true &&
            azimuth.domain == "finite r_M>r_+=1+sqrt(1-a^2)" &&
            azimuth.interpolation == nativeQuery &&
            azimuth.preResampledSourceAzimuth == false &&
            sourcePhiBins >= 2 && outputPhiBins >= 2 && outputPhiBins == root.phi &&
            azimuth.sourcePhiGrid == "HARM cell centers x3_k=startx3+(k+1/2)dx3" &&
            azimuth.outputPhiGrid == "renderer periodic nodes phi_BL_j=2*pi*j/outputPhiBins" &&
            azimuth.sourceIndexQuery == "(phi_BL_j+G(r_M)-(startx3+0.5*dx3))/dx3 modulo sourcePhiBins" &&
            azimuth.sourceCellCenterOffsetApplied == true && phiGridValid &&
            azimuth.allChannelsShareMapping == true &&
            azimuth.sourceBaseCoordinates == "SPHERICAL_KS" &&
            azimuth.sourceBaseCoordinateProvenance == source.baseCoordinateSource &&
            azimuth.fastLightFrozenSnapshotPositionMapping == true &&
            azimuth.slowLightValidated == false &&
            azimuth.limitation == "position mapping for one frozen snapshot only; source coordinate time is not transformed and this is not a slow-light proof" &&
            azimuth.cylindricalResamplingAndCropUnchanged == true &&
            outputDomain.radialCoordinate == "R/r_s" &&
            outputDomain.azimuthCoordinate == "Boyer-Lindquist phi_BL" &&
            outputDomain.verticalCoordinate == "z/r_s" &&
            finiteOutputDomain &&
            azimuth.fullNativeFMKSSnapshotParityClaim == false &&
            azimuth.nativeFMKSPostInterpolationClosureValidated == true &&
            azimuth.resamplingLimitation == "the finite cylindrical R-phi-z crop remains and omits native FMKS polar/vertical extent; primitive-first closure does not prove full-snapshot or slow-light parity" &&
            closure.schema == nativeClosureSchema &&
            closure.applied == true && closure.validated == true &&
            closure.chart == chart.value &&
            closure.sourceBasis == "HARM native coordinate-basis cell-center primitives" &&
            closure.primitiveInputs == ["rho", "u", "U1", "U2", "U3", "B1", "B2", "B3"] &&
            closure.query == nativeQuery && queryHashValid &&
            closure.sameQueryCoordinatesAndWeightsForAllPrimitives == true &&
            closure.derivedFieldsInterpolated == false &&
            closure.metricAndJacobianReconstructedAtTarget == true &&
            closure.fourVelocityNormalizedAfterInterpolation == true &&
            closure.magneticFourVectorReconstructedAfterInterpolation == true &&
            closure.electronClosureAfterInterpolation == true &&
            closure.storedFrame == storedFrame &&
            closure.ksToBLVectorBasisInvariantAudit == true &&
            closure.sourcePhiCellCenters == "x3_k=startx3+(k+1/2)dx3" &&
            closure.sourceCellCenterOffsetApplied == true &&
            thetaInverseResidual.isFinite && thetaInverseResidual >= 0.0 &&
            thetaInverseResidual <= 8.0e-13 &&
            closure.filteringApplied == false && closure.contrastApplied == false &&
            closureDiagnostics.mode == "exact-harm-utilde-ct-b" &&
            closureDiagnostics.closureSchema == nativeClosureSchema &&
            closureDiagnostics.closureOrder == "interpolate rho,u,U1,U2,U3,B1,B2,B3 once, then reconstruct every derived field" &&
            closureDiagnostics.storedFrame == storedFrame && closureResidualsValid &&
            closure.fullVerticalDomainPreserved == false &&
            closure.slowLightValidated == false &&
            closure.fullNativeFMKSSnapshotParityClaim == false &&
            closure.scientificPromotion == false &&
            closure.limitations?.contains("finite cylindrical R-phi-z target crop omits source polar/vertical extent") == true &&
            closure.limitations?.contains("one frozen fast-light snapshot; source coordinate time is not transformed") == true &&
            mapping.primitiveVectorStatus?.hasPrefix("exact and source-faithful:") == true &&
            root.sourceFidelity?.resolvedPolicy == "source-faithful" &&
            root.sourceFidelity?.sourceFieldsFaithful == true &&
            root.sourceFidelity?.postprocessModified == false &&
            root.sourceFidelity?.exactPrimitiveClosureAtStoredNodes == true &&
            root.sourceFidelity?.sampledPrimitiveFieldRepresentationExact == false &&
            root.sourceFidelity?.sampledPrimitiveFieldRepresentation ==
                "trilinear-sampling-of-derived-output-node-beta-and-b"
    }

    private static func canonicalPath(_ path: String) -> String {
        URL(fileURLWithPath: path).standardizedFileURL.resolvingSymlinksInPath().path
    }

    /// Validate only the imported thermodynamic field domain here. Local
    /// emissivity/coefficient fits own their narrower Theta_e support and must
    /// exclude unsupported cells explicitly; the host must not clamp or reject
    /// an otherwise valid snapshot globally. vol0 is interleaved little-endian
    /// float4 array whose y component is natural-log(theta_e). The volume hash
    /// is verified before this scan, so the result is bound to the exact bytes
    /// later uploaded to Metal and requires no second copy of a large snapshot.
    private static func scanFinitePositiveThetaeField(
        _ vol0Data: Data
    ) -> (valid: Bool, minimum: Double, maximum: Double) {
        guard !vol0Data.isEmpty, vol0Data.count.isMultiple(of: 16) else {
            return (false, 0.0, 0.0)
        }
        var minimum = Double.infinity
        var maximum = 0.0
        var allFinite = true
        var allPositive = true
        vol0Data.withUnsafeBytes { raw in
            for offset in stride(from: 4, to: raw.count, by: 16) {
                let nativeWord = raw.loadUnaligned(
                    fromByteOffset: offset, as: UInt32.self
                )
                let logThetae = Float(
                    bitPattern: UInt32(littleEndian: nativeWord)
                )
                let thetae = exp(Double(logThetae))
                guard logThetae.isFinite, thetae.isFinite else {
                    allFinite = false
                    break
                }
                minimum = min(minimum, thetae)
                maximum = max(maximum, thetae)
                if thetae <= 0.0 { allPositive = false }
            }
        }
        guard allFinite, minimum.isFinite, maximum.isFinite else {
            return (false, 0.0, 0.0)
        }
        return (allPositive, minimum, maximum)
    }

    private static func closeSigned(_ actual: Double, _ expected: Double, rel: Double) -> Bool {
        actual.isFinite && expected.isFinite &&
            abs(actual - expected) <= rel * max(max(abs(actual), abs(expected)), 1.0)
    }

    private static func close(_ actual: Double, _ expected: Double, rel: Double) -> Bool {
        actual.isFinite && expected.isFinite && actual > 0 && expected > 0 &&
            abs(actual - expected) <= rel * max(abs(actual), abs(expected))
    }

    private static func checkedFloat(_ value: Double, label: String) -> Float {
        let converted = Float(value)
        guard value.isFinite, value > 0, converted.isFinite, converted > 0 else {
            fail("calibrated GRMHD \(label) is not finite positive binary32")
        }
        return converted
    }

    private static func checkedFiniteFloat(_ value: Double, label: String) -> Float {
        let converted = Float(value)
        guard value.isFinite, converted.isFinite else {
            fail("calibrated GRMHD \(label) is not finite binary32")
        }
        return converted
    }

    private static func checkedNonnegativeFloat(_ value: Double, label: String) -> Float {
        let converted = Float(value)
        guard value.isFinite, value >= 0, converted.isFinite, converted >= 0 else {
            fail("calibrated GRMHD \(label) is not finite nonnegative binary32")
        }
        return converted
    }

    private static func constantTimeHexEqual(_ lhs: String, _ rhs: String) -> Bool {
        let a = Array(lhs.lowercased().utf8)
        let b = Array(rhs.lowercased().utf8)
        guard a.count == 64, b.count == 64 else { return false }
        var difference: UInt8 = 0
        for index in 0..<a.count { difference |= a[index] ^ b[index] }
        return difference == 0
    }

    private static func sha256(_ data: Data) -> (hex: String, words: [UInt32]) {
        let bytes = Array(SHA256.hash(data: data))
        let hex = bytes.map { String(format: "%02x", $0) }.joined()
        var words: [UInt32] = []
        words.reserveCapacity(8)
        for base in stride(from: 0, to: bytes.count, by: 4) {
            words.append(
                (UInt32(bytes[base]) << 24)
                | (UInt32(bytes[base + 1]) << 16)
                | (UInt32(bytes[base + 2]) << 8)
                | UInt32(bytes[base + 3])
            )
        }
        return (hex, words)
    }

    private static func sha256File(_ path: String) -> String? {
        guard let handle = FileHandle(forReadingAtPath: path) else { return nil }
        defer { try? handle.close() }
        var hasher = SHA256()
        do {
            while let chunk = try handle.read(upToCount: 1024 * 1024), !chunk.isEmpty {
                hasher.update(data: chunk)
            }
        } catch {
            return nil
        }
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }
}
