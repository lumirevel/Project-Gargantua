import Foundation
import CryptoKit

struct RuntimeIOResolution {
    let composeGPU: Bool
    let gpuFullCompose: Bool
    let discardCollisionOutput: Bool
    let linear32Intermediate: Bool
    let linear32OutPath: String
    let composeHDRInputPath: String
    let outPath: String
    let imageOutPath: String
    let traceHDRDirectMode: String
}

struct DiskAtlasResourceResolution {
    let data: Data
    let width: Int
    let height: Int
    let rNormMin: Double?
    let rNormMax: Double?
    let rNormWarp: Double?
    /// True when the atlas carries a validated local-realization-mosaic-v1
    /// sidecar (atlas mode 3, docs/realism/mri_local_realization_mosaic_v1.md).
    var isMosaic: Bool = false
    /// Spin a Kerr relativistic-local-box mosaic was built for (nil for the
    /// Newtonian q = 1.5 tile scale).  The tile extents depend on the spin.
    var mosaicKerrSpin: Double? = nil
    /// True when the texture is a validated local-realization-mosaic-time-v1 or -v2
    /// library (atlas mode 4, docs/realism/mri_time_evolving_mosaic_v1_design.md):
    /// ln F is synthesised per hit at its emission time, so the field evolves.
    var isTimeMosaic: Bool = false
}

private struct MRIMosaicTimeSidecar: Decodable {
    struct Mapping: Decodable {
        let contract: String
        let kerrSpin: Double
        let sequences: Int
        let snapshotsPerSequence: Int
    }
    struct Source: Decodable {
        let path: String
        let sha256: String
    }
    struct Builder: Decodable {
        let name: String
        let scriptSHA256: String
    }
    let contract: String
    let schemaVersion: Int
    let model: String
    let width: Int
    let height: Int
    let format: String
    let atlasSHA256: String
    let scientificPromotion: Bool
    let arbitraryNoiseInjected: Bool
    let mapping: Mapping
    let sources: [Source]
    let builder: Builder
}

private struct MRIMosaicSidecar: Decodable {
    struct Mapping: Decodable {
        let contract: String
        let tiles: Int
        let kerrSpin: Double?
    }
    struct Guards: Decodable {
        let metricsScriptSHA256: String
        let mosaicFailures: [String]
        let negativeControlFailures: [String]
        let pass: Bool
    }
    struct Source: Decodable {
        let path: String
        let sha256: String
    }
    struct Builder: Decodable {
        let name: String
        let scriptSHA256: String
    }
    let contract: String
    let schemaVersion: Int
    let model: String
    let width: Int
    let height: Int
    let format: String
    let channels: [String]
    let rNormWarp: Double
    let atlasSHA256: String
    let scientificPromotion: Bool
    let arbitraryNoiseInjected: Bool
    let mapping: Mapping
    let guards: Guards
    let sources: [Source]
    let builder: Builder
}

private struct MRIAtlasContractProbe: Decodable {
    let contract: String?
}

private struct MRISimulationInitialPerturbation: Decodable {
    let type: String
    let amp: Double?
    let ipert: Int?
    let seedRule: String
    let deterministic: Bool

    var isOfficialStratSeed: Bool {
        guard let amp, let ipert else { return false }
        return type == "official-strat-random-density-velocity"
            && abs(amp - 0.025) <= 1.0e-15
            && ipert == 1
            && seedRule == "-1-meshblock_gid"
            && deterministic
    }

    var isDeclared: Bool { !type.isEmpty }
}

private struct MRISourceInterpretation: Decodable {
    let radiativePhotosphere: Bool
    let activity: String
    let activityIsTeff: Bool
    let temperatureIsTeff: Bool
    let temperatureUnits: String?
    let globalMorphologyProvided: Bool

    var isBootstrapAxisymmetricDiagnostic: Bool {
        !radiativePhotosphere
            && !activityIsTeff
            && !temperatureIsTeff
            && !globalMorphologyProvided
            && activity == "positive Maxwell-stress axisymmetric moment diagnostic max(-Bx*By,0)"
    }

    var isDeclaredSource: Bool {
        !activity.isEmpty
            && !activityIsTeff
            && !globalMorphologyProvided
            && radiativePhotosphere == temperatureIsTeff
            && (!temperatureIsTeff
                || !(temperatureUnits?.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ?? true))
    }

    var isCertifiedRadiativeTeff: Bool {
        radiativePhotosphere
            && temperatureIsTeff
            && !(temperatureUnits?.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ?? true)
    }
}

private struct MRIScientificIdentityRecord: Decodable {
    struct SourceBinding: Decodable {
        let mode: String
        let sourceSHA256: String
        let sidecarPath: String?
        let sidecarSHA256: String?
    }

    let contract: String
    let identitySHA256: String
    let identityCanonicalJSON: String
    let runIdentitySHA256: String
    let runIdentityCanonicalJSON: String
    let runID: String
    let seriesID: String
    let snapshotID: String
    let orbitsEvolved: Double
    let simulationTime: Double
    let timeUnits: String
    let sourceBinding: SourceBinding
}

private struct MRIStackScientificIdentity: Decodable {
    let contract: String
    let runIdentitySHA256: String
    let runIdentityCanonicalJSON: String
    let runID: String
    let seriesID: String
}

private struct DiskAtlasStackManifest: Decodable {
    struct Frame: Decodable {
        let path: String
        let sidecarPath: String
        let time: Double
        let orbit: Double
        let artifactVersion: String
        let atlasSHA256: String
        let sourceSHA256: String
        let metadataSHA256: String
        let identitySHA256: String?
        let runIdentitySHA256: String?
        let seriesID: String?
        let snapshotID: String?
    }
    struct BuilderConfig: Decodable {
        let width: Int
        let height: Int
        let rMin: Double
        let rMax: Double
        let rWarp: Double
        let sourceSHA256: [String]
        let sourceOrbits: [Double]
        let mappingContract: String
        let activityNormalization: Double
        let temperatureNormalization: Double?
        let runIdentitySHA256: String?
        let seriesID: String?
        let frameIdentitySHA256: [String]?
    }
    struct Builder: Decodable {
        let name: String
        let scriptSHA256: String
        let atlasBuilderSHA256: String
        let identityValidatorSHA256: String
        let config: BuilderConfig
    }
    let schemaVersion: Int
    let model: String
    let interpolation: String
    let sourceClass: String
    let scientificPromotion: Bool
    let scientificLabel: String
    let scientificIdentity: MRIStackScientificIdentity?
    let simulationInitialPerturbation: MRISimulationInitialPerturbation
    let sourceInterpretation: MRISourceInterpretation
    let mappingContract: String
    let width: Int
    let height: Int
    let frames: [Frame]
    let builder: Builder
}

private indirect enum MRIJSONValue: Decodable {
    case string(String), number(Double), bool(Bool), object([String: MRIJSONValue]), array([MRIJSONValue]), null

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if container.decodeNil() { self = .null }
        else if let value = try? container.decode(Bool.self) { self = .bool(value) }
        else if let value = try? container.decode(Double.self) { self = .number(value) }
        else if let value = try? container.decode(String.self) { self = .string(value) }
        else if let value = try? container.decode([String: MRIJSONValue].self) { self = .object(value) }
        else { self = .array(try container.decode([MRIJSONValue].self)) }
    }
}

private struct MRIAtlasSidecar: Decodable {
    struct Mapping: Decodable {
        let contract: String
        let globalAzimuthalMorphologyApplied: Bool
        let globalFourierPhaseSurrogateApplied: Bool
        let globalShearWindingApplied: Bool
        let correlationExtentPolicy: String
    }
    struct Builder: Decodable {
        let name: String
        let scriptSHA256: String
        let identityValidatorSHA256: String
        let config: [String: MRIJSONValue]
    }
    let schemaVersion: Int
    let model: String
    let width: Int
    let height: Int
    let format: String
    let channels: [String]
    let sourceSHA256: String
    let source: String
    let atlasSHA256: String
    let arbitraryNoiseInjected: Bool
    let sourceClass: String
    let scientificPromotion: Bool
    let scientificLabel: String
    let scientificIdentity: MRIScientificIdentityRecord?
    let simulationInitialPerturbation: MRISimulationInitialPerturbation
    let sourceInterpretation: MRISourceInterpretation
    let mapping: Mapping
    let builder: Builder
}

struct DiskAtlasStackResolution {
    let frames: [Data]
    let times: [Double]
}

struct DiskVolumeResourceResolution {
    let volume0Data: Data
    let volume1Data: Data
    let r: Int
    let phi: Int
    let z: Int
    let metaRMin: Double?
    let metaRMax: Double?
    let metaZMax: Double?
    let metaRWarp: Double?
    let metaFormat: String?
    let vol0PathResolved: String
    let vol1PathResolved: String
}

enum ParamsBuilderAssets {
    private static let mriAtlasChannels = [
        "temperature_multiplier",
        "mhd_activity",
        "vr_perturbation",
        "vphi_scale",
    ]

    private static func sha256Hex(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    private static func validSHA256(_ value: String) -> Bool {
        value.count == 64 && value.allSatisfy { $0.isHexDigit }
    }

    private static func repositoryRootContainingMRIBuilders() -> URL? {
        var starts: [URL] = []
        if let environmentRoot = ProcessInfo.processInfo.environment["BH_PROJECT_ROOT"],
           !environmentRoot.isEmpty {
            starts.append(URL(fileURLWithPath: environmentRoot, isDirectory: true))
        }
        starts.append(URL(fileURLWithPath: FileManager.default.currentDirectoryPath, isDirectory: true))
        starts.append(URL(fileURLWithPath: #filePath).deletingLastPathComponent())
        if let executable = Bundle.main.executableURL {
            starts.append(executable.deletingLastPathComponent())
        }

        var visited = Set<String>()
        for start in starts {
            var candidate = start.standardizedFileURL
            for _ in 0..<12 {
                let path = candidate.path
                if visited.insert(path).inserted {
                    let atlasBuilder = candidate.appendingPathComponent(
                        "Blackhole/scripts/build_shearing_box_atlas.py"
                    )
                    let stackBuilder = candidate.appendingPathComponent(
                        "Blackhole/scripts/build_shearing_box_atlas_stack.py"
                    )
                    let identityValidator = candidate.appendingPathComponent(
                        "Blackhole/scripts/mri_scientific_identity.py"
                    )
                    if FileManager.default.isReadableFile(atPath: atlasBuilder.path),
                       FileManager.default.isReadableFile(atPath: stackBuilder.path),
                       FileManager.default.isReadableFile(atPath: identityValidator.path) {
                        return candidate
                    }
                }
                let parent = candidate.deletingLastPathComponent()
                if parent.path == candidate.path { break }
                candidate = parent
            }
        }
        return nil
    }

    private static func activeMRIBuilderHashes() -> (
        atlas: String,
        stack: String,
        identity: String
    )? {
        guard let root = repositoryRootContainingMRIBuilders(),
              let atlasData = try? Data(
                contentsOf: root.appendingPathComponent("Blackhole/scripts/build_shearing_box_atlas.py"),
                options: [.mappedIfSafe]
              ),
              let stackData = try? Data(
                contentsOf: root.appendingPathComponent("Blackhole/scripts/build_shearing_box_atlas_stack.py"),
                options: [.mappedIfSafe]
              ),
              let identityData = try? Data(
                contentsOf: root.appendingPathComponent("Blackhole/scripts/mri_scientific_identity.py"),
                options: [.mappedIfSafe]
              ) else { return nil }
        return (
            sha256Hex(atlasData),
            sha256Hex(stackData),
            sha256Hex(identityData)
        )
    }

    private static let mriScientificIdentityContract =
        "blackhole-mri-scientific-identity-v1"
    private static let mriScientificIdentitySidecarContract =
        "blackhole-mri-scientific-identity-sidecar-v1"

    private static func validLowerSHA256(_ value: String) -> Bool {
        validSHA256(value) && value == value.lowercased()
    }

    private static func jsonObject(_ text: String) -> [String: Any]? {
        guard let data = text.data(using: .utf8),
              let value = try? JSONSerialization.jsonObject(with: data),
              let object = value as? [String: Any] else { return nil }
        return object
    }

    private static func identitySummaryMatches(
        _ object: [String: Any],
        record: MRIScientificIdentityRecord
    ) -> Bool {
        guard object["contract"] as? String == mriScientificIdentityContract,
              object["runIdentitySHA256"] as? String
                == record.runIdentitySHA256,
              let run = object["runIdentity"] as? [String: Any],
              run["runID"] as? String == record.runID,
              run["seriesID"] as? String == record.seriesID,
              let frame = object["frameIdentity"] as? [String: Any],
              frame["snapshotID"] as? String == record.snapshotID,
              let orbit = (frame["orbitsEvolved"] as? NSNumber)?.doubleValue,
              orbit.isFinite,
              abs(orbit - record.orbitsEvolved) <= 1.0e-12,
              let simulationTime = (frame["simulationTime"] as? NSNumber)?.doubleValue,
              simulationTime.isFinite,
              abs(simulationTime - record.simulationTime) <= 1.0e-12,
              frame["timeUnits"] as? String == record.timeUnits else {
            return false
        }
        return true
    }

    private static func validatedExternalScientificIdentity(
        _ record: MRIScientificIdentityRecord?,
        sourceURL: URL,
        sourceSHA256: String
    ) -> MRIScientificIdentityRecord? {
        guard let record,
              record.contract == mriScientificIdentityContract,
              !record.runID.isEmpty,
              !record.seriesID.isEmpty,
              !record.snapshotID.isEmpty,
              record.orbitsEvolved.isFinite,
              record.simulationTime.isFinite,
              !record.timeUnits.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              validLowerSHA256(record.identitySHA256),
              validLowerSHA256(record.runIdentitySHA256),
              validLowerSHA256(sourceSHA256),
              let identityData = record.identityCanonicalJSON.data(using: .utf8),
              let runData = record.runIdentityCanonicalJSON.data(using: .utf8),
              sha256Hex(identityData) == record.identitySHA256,
              sha256Hex(runData) == record.runIdentitySHA256,
              let identity = jsonObject(record.identityCanonicalJSON),
              let run = jsonObject(record.runIdentityCanonicalJSON),
              identitySummaryMatches(identity, record: record),
              run["runID"] as? String == record.runID,
              run["seriesID"] as? String == record.seriesID,
              record.sourceBinding.sourceSHA256 == sourceSHA256 else {
            return nil
        }

        switch record.sourceBinding.mode {
        case "embedded-hdf5-attribute":
            guard record.sourceBinding.sidecarPath == nil,
                  record.sourceBinding.sidecarSHA256 == nil else { return nil }
        case "sha256-bound-sidecar":
            guard let path = record.sourceBinding.sidecarPath,
                  let sidecarSHA256 = record.sourceBinding.sidecarSHA256,
                  validLowerSHA256(sidecarSHA256) else { return nil }
            let sidecarURL = URL(fileURLWithPath: path).standardizedFileURL
            let expected = URL(fileURLWithPath: sourceURL.path + ".mri-identity.json")
                .standardizedFileURL
            guard sidecarURL.path == expected.path,
                  let values = try? sidecarURL.resourceValues(
                    forKeys: [.isRegularFileKey, .isSymbolicLinkKey]
                  ),
                  values.isRegularFile == true,
                  values.isSymbolicLink != true,
                  let sidecarData = try? Data(
                    contentsOf: sidecarURL,
                    options: [.mappedIfSafe]
                  ),
                  sha256Hex(sidecarData) == sidecarSHA256,
                  let wrapper = try? JSONSerialization.jsonObject(
                    with: sidecarData
                  ) as? [String: Any],
                  wrapper["contract"] as? String
                    == mriScientificIdentitySidecarContract,
                  wrapper["sourceSHA256"] as? String == sourceSHA256,
                  let sidecarIdentity = wrapper["identity"] as? [String: Any],
                  identitySummaryMatches(sidecarIdentity, record: record) else {
                return nil
            }
        default:
            return nil
        }
        return record
    }

    private static func validExternalStackIdentity(
        _ identity: MRIStackScientificIdentity?
    ) -> Bool {
        guard let identity,
              identity.contract == mriScientificIdentityContract,
              validLowerSHA256(identity.runIdentitySHA256),
              !identity.runID.isEmpty,
              !identity.seriesID.isEmpty,
              let data = identity.runIdentityCanonicalJSON.data(using: .utf8),
              sha256Hex(data) == identity.runIdentitySHA256,
              let run = jsonObject(identity.runIdentityCanonicalJSON),
              run["runID"] as? String == identity.runID,
              run["seriesID"] as? String == identity.seriesID else {
            return false
        }
        return true
    }

    private static func validatedMRIAtlasActivity(
        _ data: Data,
        sourceClass: String,
        interpretation: MRISourceInterpretation
    ) -> Float? {
        let certifiedRadiativeTeff = sourceClass == "external-shearing-box"
            && interpretation.isCertifiedRadiativeTeff
        var temperatureBits: UInt32?
        var activityBits: UInt32?
        let payloadValid = data.withUnsafeBytes { raw -> Bool in
            guard raw.count > 0, raw.count % 16 == 0 else { return false }
            for byteOffset in stride(from: 0, to: raw.count, by: 16) {
                func channel(_ index: Int) -> (bits: UInt32, value: Float) {
                    let bits = UInt32(littleEndian: raw.loadUnaligned(
                        fromByteOffset: byteOffset + index * MemoryLayout<UInt32>.stride,
                        as: UInt32.self
                    ))
                    return (bits, Float(bitPattern: bits))
                }
                let x = channel(0)
                let y = channel(1)
                let z = channel(2)
                let w = channel(3)
                guard x.value.isFinite, y.value.isFinite,
                      y.value >= 0.0, y.value <= 1.0,
                      z.bits == Float(0).bitPattern,
                      w.bits == Float(1).bitPattern else { return false }
                if certifiedRadiativeTeff {
                    // This mapping carries one frame-wide radiative T_eff moment.
                    // Spatial T_eff needs a distinct, explicitly global contract.
                    guard x.value >= 0.65, x.value <= 1.80 else { return false }
                } else {
                    // Bootstrap and non-radiative local moments may not alter the
                    // analytic NT temperature or introduce any global phase.
                    guard x.bits == Float(1).bitPattern else { return false }
                }
                if let expected = temperatureBits {
                    guard x.bits == expected else { return false }
                } else {
                    temperatureBits = x.bits
                }
                if let expected = activityBits {
                    guard y.bits == expected else { return false }
                } else {
                    activityBits = y.bits
                }
            }
            return activityBits != nil
        }
        guard payloadValid, let activityBits else { return nil }
        return Float(bitPattern: activityBits)
    }

    private static func stackMemberURL(_ value: String, manifestURL: URL) -> URL? {
        guard !value.isEmpty, !value.hasPrefix("/"), !value.split(separator: "/").contains("..") else {
            return nil
        }
        let base = manifestURL.deletingLastPathComponent().standardizedFileURL
        let candidate = base.appendingPathComponent(value).standardizedFileURL
        let prefix = base.path.hasSuffix("/") ? base.path : base.path + "/"
        return candidate.path.hasPrefix(prefix) ? candidate : nil
    }

    // Resolve the same first frame used by the stack loader before selecting
    // the disk model, dimensions, radial mapping, or provenance metadata.
    static func resolveDiskAtlasBasePath(path: String, stackPath: String) -> String {
        guard !stackPath.isEmpty else { return path }
        do {
            let manifestURL = URL(fileURLWithPath: stackPath)
            let manifest = try JSONDecoder().decode(
                DiskAtlasStackManifest.self, from: Data(contentsOf: manifestURL)
            )
            guard manifest.schemaVersion == 3,
                  manifest.model == "mri-shearing-box-disk-v1",
                  manifest.frames.count >= 2,
                  manifest.frames.allSatisfy({ $0.time.isFinite }),
                  let first = manifest.frames.min(by: { $0.time < $1.time }),
                  let baseURL = stackMemberURL(first.path, manifestURL: manifestURL) else {
                fail("--disk-atlas-stack has no valid MRI base frame")
            }
            let canonicalBase = baseURL.standardizedFileURL.resolvingSymlinksInPath().path
            if !path.isEmpty && URL(fileURLWithPath: path)
                .standardizedFileURL.resolvingSymlinksInPath().path != canonicalBase {
                fail("--disk-atlas must be the first frame of --disk-atlas-stack")
            }
            return canonicalBase
        } catch {
            fail("failed to resolve --disk-atlas-stack base frame: \(error.localizedDescription)")
        }
    }

    static func loadDiskAtlasStack(
        path: String,
        expectedWidth: Int,
        expectedHeight: Int
    ) -> DiskAtlasStackResolution {
        if path.isEmpty { return DiskAtlasStackResolution(frames: [], times: []) }
        do {
            let manifestURL = URL(fileURLWithPath: path)
            let manifestData = try Data(contentsOf: manifestURL)
            let manifest = try JSONDecoder().decode(
                DiskAtlasStackManifest.self,
                from: manifestData
            )
            if manifest.schemaVersion != 3 || manifest.model != "mri-shearing-box-disk-v1" {
                fail("--disk-atlas-stack requires the hash-bound MRI schema v3 manifest")
            }
            if manifest.interpolation != "linear-clamped" {
                fail("--disk-atlas-stack interpolation must be linear-clamped")
            }
            let bootstrap = manifest.sourceClass == "bootstrap-athena-strat"
            let external = manifest.sourceClass == "external-shearing-box"
            if manifest.scientificPromotion
                || (!bootstrap && !external)
                || !manifest.simulationInitialPerturbation.isDeclared
                || !manifest.sourceInterpretation.isDeclaredSource
                || manifest.mappingContract != "axisymmetric-local-moments-v1"
                || (bootstrap && (
                    manifest.scientificLabel != "preview/bootstrap; Maxwell-stress axisymmetric statistics only; no radiative Teff or global MRI morphology"
                    || !manifest.simulationInitialPerturbation.isOfficialStratSeed
                    || !manifest.sourceInterpretation.isBootstrapAxisymmetricDiagnostic
                    || manifest.scientificIdentity != nil
                ))
                || (external && (
                    !manifest.scientificLabel.hasPrefix("external data-backed shearing-box;")
                    || !validExternalStackIdentity(manifest.scientificIdentity)
                )) {
                fail("--disk-atlas-stack source provenance is incomplete or scientifically overstated")
            }
            if manifest.width != expectedWidth || manifest.height != expectedHeight {
                fail("atlas stack manifest dimensions differ: \(manifest.width)x\(manifest.height), expected \(expectedWidth)x\(expectedHeight)")
            }
            guard let activeBuilderHashes = activeMRIBuilderHashes() else {
                fail("--disk-atlas-stack cannot locate the active MRI atlas builders for provenance verification")
            }
            if manifest.builder.name != "build_shearing_box_atlas_stack.py"
                || manifest.builder.scriptSHA256 != activeBuilderHashes.stack
                || manifest.builder.atlasBuilderSHA256 != activeBuilderHashes.atlas
                || manifest.builder.identityValidatorSHA256
                    != activeBuilderHashes.identity
                || manifest.builder.config.width != manifest.width
                || manifest.builder.config.height != manifest.height
                || manifest.builder.config.mappingContract != manifest.mappingContract
                || !manifest.builder.config.activityNormalization.isFinite
                || manifest.builder.config.activityNormalization <= 0.0
                || manifest.builder.config.rMax <= manifest.builder.config.rMin
                || manifest.builder.config.rWarp <= 0.0 {
                fail("--disk-atlas-stack builder provenance/configuration is incomplete")
            }
            if manifest.frames.count < 2 {
                fail("--disk-atlas-stack requires at least two frames")
            }
            var frames: [Data] = []
            var times: [Double] = []
            var framePaths = Set<String>()
            var artifactVersions = Set<String>()
            var sourceHashes: [String] = []
            var sourceOrbits: [Double] = []
            var frameIdentityHashes: [String] = []
            var snapshotIDs = Set<String>()
            for entry in manifest.frames.sorted(by: { $0.time < $1.time }) {
                if !entry.time.isFinite || entry.time < 0.0 || entry.time > 1.0 {
                    fail("--disk-atlas-stack frame times must be finite and in [0, 1]")
                }
                if let previous = times.last, entry.time <= previous {
                    fail("--disk-atlas-stack frame times must be strictly increasing")
                }
                if !entry.orbit.isFinite
                    || (sourceOrbits.last.map { entry.orbit <= $0 } ?? false) {
                    fail("--disk-atlas-stack source orbit times must be finite and strictly increasing")
                }
                guard let url = stackMemberURL(entry.path, manifestURL: manifestURL),
                      let sidecarURL = stackMemberURL(entry.sidecarPath, manifestURL: manifestURL),
                      sidecarURL.path == url.path + ".json",
                      framePaths.insert(url.path).inserted,
                      entry.artifactVersion.hasPrefix("mri-atlas-v3-"),
                      artifactVersions.insert(entry.artifactVersion).inserted,
                      validSHA256(entry.atlasSHA256),
                      validSHA256(entry.sourceSHA256),
                      validSHA256(entry.metadataSHA256) else {
                    fail("--disk-atlas-stack contains an invalid or duplicate versioned frame binding")
                }
                let loaded = try loadDiskAtlas(path: url.path, widthOverride: 0, heightOverride: 0)
                if loaded.width != expectedWidth || loaded.height != expectedHeight {
                    fail("atlas stack frame dimensions differ: \(loaded.width)x\(loaded.height), expected \(expectedWidth)x\(expectedHeight)")
                }
                if sha256Hex(loaded.data) != entry.atlasSHA256 {
                    fail("atlas stack frame SHA-256 mismatch: \(url.lastPathComponent)")
                }
                let sidecarData = try Data(contentsOf: sidecarURL)
                if sha256Hex(sidecarData) != entry.metadataSHA256 {
                    fail("atlas stack sidecar SHA-256 mismatch: \(sidecarURL.lastPathComponent)")
                }
                let sidecar = try JSONDecoder().decode(MRIAtlasSidecar.self, from: sidecarData)
                if sidecar.schemaVersion != 3
                    || sidecar.model != "mri-shearing-box-disk-v1"
                    || sidecar.width != expectedWidth
                    || sidecar.height != expectedHeight
                    || sidecar.format != "float4"
                    || sidecar.channels != mriAtlasChannels
                    || sidecar.atlasSHA256 != entry.atlasSHA256
                    || sidecar.sourceSHA256 != entry.sourceSHA256
                    || sidecar.arbitraryNoiseInjected
                    || sidecar.sourceClass != manifest.sourceClass
                    || sidecar.scientificPromotion
                    || !sidecar.simulationInitialPerturbation.isDeclared
                    || !sidecar.sourceInterpretation.isDeclaredSource
                    || sidecar.sourceInterpretation.radiativePhotosphere
                        != manifest.sourceInterpretation.radiativePhotosphere
                    || sidecar.sourceInterpretation.temperatureIsTeff
                        != manifest.sourceInterpretation.temperatureIsTeff
                    || (manifest.sourceInterpretation.temperatureIsTeff
                        && sidecar.sourceInterpretation.temperatureUnits?.trimmingCharacters(in: .whitespacesAndNewlines)
                            != manifest.sourceInterpretation.temperatureUnits?.trimmingCharacters(in: .whitespacesAndNewlines))
                    || (bootstrap && (
                        sidecar.scientificLabel != "preview/bootstrap; Maxwell-stress axisymmetric statistics only; no radiative Teff or global MRI morphology"
                        || !sidecar.simulationInitialPerturbation.isOfficialStratSeed
                        || !sidecar.sourceInterpretation.isBootstrapAxisymmetricDiagnostic
                    ))
                    || (external && !sidecar.scientificLabel.hasPrefix("external data-backed shearing-box;"))
                    || sidecar.mapping.contract != "axisymmetric-local-moments-v1"
                    || sidecar.mapping.globalAzimuthalMorphologyApplied
                    || sidecar.mapping.globalFourierPhaseSurrogateApplied
                    || sidecar.mapping.globalShearWindingApplied
                    || !sidecar.mapping.correlationExtentPolicy.contains("no local-box spatial phase is mapped")
                    || sidecar.builder.name != "build_shearing_box_atlas.py"
                    || sidecar.builder.scriptSHA256 != activeBuilderHashes.atlas
                    || sidecar.builder.identityValidatorSHA256
                        != activeBuilderHashes.identity
                    || sidecar.builder.config.isEmpty {
                    fail("atlas stack frame provenance is not the fail-closed MRI v3 contract: \(url.lastPathComponent)")
                }
                let sourceURL = URL(fileURLWithPath: sidecar.source)
                    .standardizedFileURL.resolvingSymlinksInPath()
                guard sidecar.source.hasPrefix("/"),
                      FileManager.default.isReadableFile(atPath: sourceURL.path),
                      let sourceData = try? Data(contentsOf: sourceURL, options: [.mappedIfSafe]),
                      sha256Hex(sourceData) == entry.sourceSHA256 else {
                    fail("atlas stack frame source SHA-256/provenance mismatch: \(url.lastPathComponent)")
                }
                if external {
                    guard let stackIdentity = manifest.scientificIdentity,
                          let identity = validatedExternalScientificIdentity(
                            sidecar.scientificIdentity,
                            sourceURL: sourceURL,
                            sourceSHA256: entry.sourceSHA256
                          ),
                          entry.identitySHA256 == identity.identitySHA256,
                          entry.runIdentitySHA256
                            == identity.runIdentitySHA256,
                          entry.seriesID == identity.seriesID,
                          entry.snapshotID == identity.snapshotID,
                          identity.runIdentitySHA256
                            == stackIdentity.runIdentitySHA256,
                          identity.runIdentityCanonicalJSON
                            == stackIdentity.runIdentityCanonicalJSON,
                          identity.runID == stackIdentity.runID,
                          identity.seriesID == stackIdentity.seriesID,
                          abs(identity.orbitsEvolved - entry.orbit) <= 1.0e-12,
                          snapshotIDs.insert(identity.snapshotID).inserted else {
                        fail("atlas stack frame external scientific identity differs: \(url.lastPathComponent)")
                    }
                    frameIdentityHashes.append(identity.identitySHA256)
                } else if sidecar.scientificIdentity != nil
                    || entry.identitySHA256 != nil
                    || entry.runIdentitySHA256 != nil
                    || entry.seriesID != nil
                    || entry.snapshotID != nil {
                    fail("bootstrap atlas stack must use its separate trusted identity path")
                }
                guard validatedMRIAtlasActivity(
                    loaded.data,
                    sourceClass: sidecar.sourceClass,
                    interpretation: sidecar.sourceInterpretation
                ) != nil else {
                    fail("atlas stack frame payload violates its MRI source-class contract: \(url.lastPathComponent)")
                }
                frames.append(loaded.data)
                times.append(entry.time)
                sourceHashes.append(entry.sourceSHA256)
                sourceOrbits.append(entry.orbit)
            }
            if sourceHashes != manifest.builder.config.sourceSHA256 {
                fail("atlas stack source hashes differ from the builder configuration")
            }
            if external {
                guard let stackIdentity = manifest.scientificIdentity,
                      manifest.builder.config.runIdentitySHA256
                        == stackIdentity.runIdentitySHA256,
                      manifest.builder.config.seriesID == stackIdentity.seriesID,
                      manifest.builder.config.frameIdentitySHA256
                        == frameIdentityHashes else {
                    fail("atlas stack builder identity configuration differs from frames")
                }
            } else if manifest.builder.config.runIdentitySHA256 != nil
                || manifest.builder.config.seriesID != nil
                || manifest.builder.config.frameIdentitySHA256 != nil {
                fail("bootstrap atlas stack unexpectedly carries external identity")
            }
            if sourceOrbits != manifest.builder.config.sourceOrbits
                || times.first != 0.0
                || times.last != 1.0 {
                fail("atlas stack normalized times/orbits differ from the clamped builder configuration")
            }
            return DiskAtlasStackResolution(frames: frames, times: times)
        } catch {
            fail("failed to load --disk-atlas-stack: \(error.localizedDescription)")
        }
    }

    static func interpolatedAtlasData(frames: [Data], times: [Double], time: Double) -> Data? {
        guard frames.count >= 2, frames.count == times.count, let first = frames.first else { return nil }
        guard time.isFinite else { return nil }
        let phase = min(max(time, times[0]), times[times.count - 1])
        if phase <= times[0] { return frames[0] }
        if phase >= times[times.count - 1] { return frames[frames.count - 1] }
        let lower: Int
        let upper: Int
        let lowerTime: Double
        let upperTime: Double
        var candidate = 1
        while candidate < times.count && times[candidate] <= phase { candidate += 1 }
        upper = min(candidate, times.count - 1)
        lower = upper - 1
        lowerTime = times[lower]
        upperTime = times[upper]
        let fraction = Float((phase - lowerTime) / max(upperTime - lowerTime, 1e-9))
        if fraction <= 1e-7 { return frames[lower] }
        if fraction >= 1.0 - 1e-7 { return frames[upper] }
        var output = Data(count: first.count)
        output.withUnsafeMutableBytes { dstRaw in
            frames[lower].withUnsafeBytes { lhsRaw in
                frames[upper].withUnsafeBytes { rhsRaw in
                    let dst = dstRaw.bindMemory(to: Float.self)
                    let lhs = lhsRaw.bindMemory(to: Float.self)
                    let rhs = rhsRaw.bindMemory(to: Float.self)
                    for index in 0..<dst.count {
                        dst[index] = lhs[index] + fraction * (rhs[index] - lhs[index])
                    }
                }
            }
        }
        return output
    }
    static func validateRemovedFlags(cliArguments: [String]) {
        if cliArguments.contains("--kerr-use-u") {
            FileHandle.standardError.write(Data("error: --kerr-use-u has been removed after validation tests showed no practical gain.\n".utf8))
            exit(2)
        }
        if cliArguments.contains("--sample") {
            FileHandle.standardError.write(Data("error: --sample has been removed. Use --ssaa (1, 2, 4) in run_pipeline.sh.\n".utf8))
            exit(2)
        }
    }

    static func resolveRuntimeIO(
        cliArguments: [String],
        rawOutputPath: String,
        explicitImageOutPath: String
    ) -> RuntimeIOResolution {
        let outputLooksLikeCollision = rawOutputPath.lowercased().hasSuffix(".bin")
        let composeGPU = true
        let composeHDRInputPath = stringArgAny(["--compose-hdr-in", "--compose-linear32-in"], default: "")
        let linear32Intermediate = flagArgAny(["--linear32-intermediate", "--hdr-intermediate"]) || !composeHDRInputPath.isEmpty
        let gpuFullCompose = !linear32Intermediate
        let discardCollisionOutput = !flagArgAny(["--debug"])
        let linear32OutPath = !composeHDRInputPath.isEmpty
            ? composeHDRInputPath
            : stringArgAny(["--linear32-out", "--hdr-out"], default: rawOutputPath + ".linear32f32")
        let outPath: String = {
            if !explicitImageOutPath.isEmpty { return rawOutputPath }
            if outputLooksLikeCollision { return rawOutputPath }
            if let dot = rawOutputPath.lastIndex(of: ".") {
                return String(rawOutputPath[..<dot]) + ".collisions.bin"
            }
            return rawOutputPath + ".collisions.bin"
        }()
        let imageOutPath: String = {
            if !explicitImageOutPath.isEmpty { return explicitImageOutPath }
            if outputLooksLikeCollision {
                let trimmed = String(rawOutputPath.dropLast(4))
                return trimmed.isEmpty ? "blackhole_gpu.png" : trimmed + ".png"
            }
            return rawOutputPath
        }()
        if flagArgAny(["--compose-gpu", "--gpu-compose", "--gpu-full-compose", "--compose-in-memory", "--discard-collisions", "--skip-collision-dump"]) {
            FileHandle.standardError.write(Data("warn: compose/intermediate runtime flags are deprecated and ignored; GPU full-compose with automatic memory management is now the default.\n".utf8))
        }
        let traceHDRDirectMode = stringArgAny(["--trace-hdr-direct", "--trace-linear-hdr"], default: "auto").lowercased()
        if !["auto", "on", "off"].contains(traceHDRDirectMode) {
            fail("invalid --trace-hdr-direct \(traceHDRDirectMode). use auto|on|off")
        }
        return RuntimeIOResolution(
            composeGPU: composeGPU,
            gpuFullCompose: gpuFullCompose,
            discardCollisionOutput: discardCollisionOutput,
            linear32Intermediate: linear32Intermediate,
            linear32OutPath: linear32OutPath,
            composeHDRInputPath: composeHDRInputPath,
            outPath: outPath,
            imageOutPath: imageOutPath,
            traceHDRDirectMode: traceHDRDirectMode
        )
    }

    private static func validateSingleMRIAtlasResource(
        path: String,
        data: Data,
        width: Int,
        height: Int
    ) {
        let atlasURL = URL(fileURLWithPath: path)
            .standardizedFileURL.resolvingSymlinksInPath()
        let sidecarURL = URL(fileURLWithPath: atlasURL.path + ".json")
        guard let sidecarData = try? Data(
                contentsOf: sidecarURL,
                options: [.mappedIfSafe]
              ),
              let sidecar = try? JSONDecoder().decode(
                MRIAtlasSidecar.self,
                from: sidecarData
              ),
              let activeHashes = activeMRIBuilderHashes(),
              sidecar.schemaVersion == 3,
              sidecar.model == "mri-shearing-box-disk-v1",
              sidecar.width == width,
              sidecar.height == height,
              sidecar.format == "float4",
              sidecar.channels == mriAtlasChannels,
              sidecar.atlasSHA256 == sha256Hex(data),
              validLowerSHA256(sidecar.sourceSHA256),
              sidecar.arbitraryNoiseInjected == false,
              sidecar.scientificPromotion == false,
              sidecar.sourceInterpretation.isDeclaredSource,
              sidecar.mapping.contract == "axisymmetric-local-moments-v1",
              sidecar.mapping.globalAzimuthalMorphologyApplied == false,
              sidecar.mapping.globalFourierPhaseSurrogateApplied == false,
              sidecar.mapping.globalShearWindingApplied == false,
              sidecar.mapping.correlationExtentPolicy.contains(
                "no local-box spatial phase is mapped"
              ),
              sidecar.builder.name == "build_shearing_box_atlas.py",
              sidecar.builder.scriptSHA256 == activeHashes.atlas,
              sidecar.builder.identityValidatorSHA256 == activeHashes.identity,
              !sidecar.builder.config.isEmpty else {
            fail("--realism-profile mri-shearing-box-data-v1 requires a hash-bound schema-v3 MRI atlas")
        }
        let sourceURL = URL(fileURLWithPath: sidecar.source)
            .standardizedFileURL.resolvingSymlinksInPath()
        guard sidecar.source.hasPrefix("/"),
              let sourceData = try? Data(
                contentsOf: sourceURL,
                options: [.mappedIfSafe]
              ),
              sha256Hex(sourceData) == sidecar.sourceSHA256 else {
            fail("MRI atlas source SHA-256/provenance binding failed")
        }
        switch sidecar.sourceClass {
        case "bootstrap-athena-strat":
            guard sidecar.scientificIdentity == nil,
                  sidecar.scientificLabel
                    == "preview/bootstrap; Maxwell-stress axisymmetric statistics only; no radiative Teff or global MRI morphology",
                  sidecar.simulationInitialPerturbation.isOfficialStratSeed,
                  sidecar.sourceInterpretation.isBootstrapAxisymmetricDiagnostic else {
                fail("bootstrap MRI atlas provenance is incomplete")
            }
        case "external-shearing-box":
            guard sidecar.scientificLabel.hasPrefix(
                    "external data-backed shearing-box;"
                  ),
                  validatedExternalScientificIdentity(
                    sidecar.scientificIdentity,
                    sourceURL: sourceURL,
                    sourceSHA256: sidecar.sourceSHA256
                  ) != nil else {
                fail("external MRI atlas scientific identity is missing or forged")
            }
        default:
            fail("MRI atlas source class is invalid")
        }
        guard validatedMRIAtlasActivity(
            data,
            sourceClass: sidecar.sourceClass,
            interpretation: sidecar.sourceInterpretation
        ) != nil else {
            fail("MRI atlas payload violates its source-class contract")
        }
    }

    static let mriMosaicContract = "local-realization-mosaic-v1"
    static let mriMosaicTimeContract = "local-realization-mosaic-time-v1"
    /// v2: same layout and synthesis, per-map normal scores + source quantile table.
    static let mriMosaicTimeContractV2 = "local-realization-mosaic-time-v2"
    static let mriMosaicTimeContracts: Set<String> = [mriMosaicTimeContract, mriMosaicTimeContractV2]

    /// Returns the declared sidecar contract.  A mosaic payload is validated by
    /// validateMRIMosaicAtlasResource / validateMRIMosaicTimeResource before use.
    private static func atlasDeclaredContract(path: String) -> String? {
        let url = URL(fileURLWithPath: path + ".json")
        guard let data = try? Data(contentsOf: url, options: [.mappedIfSafe]),
              let probe = try? JSONDecoder().decode(MRIAtlasContractProbe.self, from: data) else {
            return nil
        }
        return probe.contract
    }

    private static func activeMosaicTimeBuilderHash() -> String? {
        guard let root = repositoryRootContainingMRIBuilders(),
              let data = try? Data(
                contentsOf: root.appendingPathComponent("Blackhole/scripts/build_mri_mosaic_time_library.py"),
                options: [.mappedIfSafe]
              ) else { return nil }
        return sha256Hex(data)
    }

    /// Validates a mode-4 library and returns the spin it was built for.
    private static func validateMRIMosaicTimeResource(
        path: String,
        data: Data,
        width: Int,
        height: Int
    ) -> Double {
        let atlasURL = URL(fileURLWithPath: path)
            .standardizedFileURL.resolvingSymlinksInPath()
        let sidecarURL = URL(fileURLWithPath: atlasURL.path + ".json")
        guard let sidecarData = try? Data(contentsOf: sidecarURL, options: [.mappedIfSafe]),
              let sidecar = try? JSONDecoder().decode(MRIMosaicTimeSidecar.self, from: sidecarData),
              let activeBuilder = activeMosaicTimeBuilderHash(),
              mriMosaicTimeContracts.contains(sidecar.contract),
              sidecar.schemaVersion == 1,
              sidecar.model == "mri-shearing-box-disk-v1",
              sidecar.width == width, width == 4096,
              sidecar.height == height,
              sidecar.format == "float4",
              sidecar.atlasSHA256 == sha256Hex(data),
              sidecar.scientificPromotion == false,
              sidecar.arbitraryNoiseInjected == false,
              sidecar.mapping.contract == sidecar.contract,
              sidecar.builder.name == "build_mri_mosaic_time_library.py",
              sidecar.builder.scriptSHA256 == activeBuilder else {
            fail("MRI mosaic-time library requires a hash-bound local-realization-mosaic-time sidecar from the active builder")
        }
        guard sidecar.mapping.sequences >= 1, sidecar.mapping.snapshotsPerSequence >= 2,
              sidecar.sources.count == sidecar.mapping.sequences * sidecar.mapping.snapshotsPerSequence
                || sidecar.sources.count >= sidecar.mapping.sequences * sidecar.mapping.snapshotsPerSequence else {
            fail("MRI mosaic-time library records fewer source snapshots than it packs")
        }
        for source in sidecar.sources {
            guard source.path.hasPrefix("/"), validLowerSHA256(source.sha256),
                  let sourceData = try? Data(
                    contentsOf: URL(fileURLWithPath: source.path),
                    options: [.mappedIfSafe]
                  ),
                  sha256Hex(sourceData) == source.sha256 else {
                fail("MRI mosaic-time source snapshot is missing or changed: \(source.path)")
            }
        }
        // Header texel 0 carries the layout version and the packed counts;
        // texel 7.y the marginal convention (0: v1 ln + lnM, 1: v2 quantile table).
        let (header, header7) = data.withUnsafeBytes { raw -> (SIMD4<Float>, SIMD4<Float>) in
            let texels = raw.bindMemory(to: SIMD4<Float>.self)
            return (texels[0], texels[7])
        }
        let isV2 = sidecar.contract == mriMosaicTimeContractV2
        guard header.x == 4.0,
              Int(header.y) == sidecar.mapping.sequences,
              Int(header.z) == sidecar.mapping.snapshotsPerSequence,
              header7.y == (isV2 ? 1.0 : 0.0),
              !isV2 || (header7.w >= 2.0 && header7.w <= 4096.0) else {
            fail("MRI mosaic-time library header does not match its sidecar")
        }
        return sidecar.mapping.kerrSpin
    }

    private static func activeMosaicHashes() -> (builder: String, metrics: String)? {
        guard let root = repositoryRootContainingMRIBuilders(),
              let builderData = try? Data(
                contentsOf: root.appendingPathComponent("Blackhole/scripts/build_mri_mosaic_atlas.py"),
                options: [.mappedIfSafe]
              ),
              let metricsData = try? Data(
                contentsOf: root.appendingPathComponent("scripts/mri_morphology_metrics.py"),
                options: [.mappedIfSafe]
              ) else { return nil }
        return (sha256Hex(builderData), sha256Hex(metricsData))
    }

    @discardableResult
    private static func validateMRIMosaicAtlasResource(
        path: String,
        data: Data,
        width: Int,
        height: Int
    ) -> Double? {
        let atlasURL = URL(fileURLWithPath: path)
            .standardizedFileURL.resolvingSymlinksInPath()
        let sidecarURL = URL(fileURLWithPath: atlasURL.path + ".json")
        guard let sidecarData = try? Data(contentsOf: sidecarURL, options: [.mappedIfSafe]),
              let sidecar = try? JSONDecoder().decode(MRIMosaicSidecar.self, from: sidecarData),
              let active = activeMosaicHashes(),
              sidecar.contract == mriMosaicContract,
              sidecar.schemaVersion == 1,
              sidecar.model == "mri-shearing-box-disk-v1",
              sidecar.width == width,
              sidecar.height == height,
              sidecar.format == "float4",
              sidecar.channels == ["teffFactor", "zero", "zero", "one"],
              sidecar.rNormWarp == 1.0,
              sidecar.atlasSHA256 == sha256Hex(data),
              sidecar.scientificPromotion == false,
              sidecar.arbitraryNoiseInjected == false,
              sidecar.mapping.contract == mriMosaicContract,
              sidecar.builder.name == "build_mri_mosaic_atlas.py",
              sidecar.builder.scriptSHA256 == active.builder,
              sidecar.guards.metricsScriptSHA256 == active.metrics,
              sidecar.guards.pass,
              sidecar.guards.mosaicFailures.isEmpty,
              !sidecar.guards.negativeControlFailures.isEmpty else {
            fail("MRI mosaic atlas requires a hash-bound \(mriMosaicContract) sidecar with passing periodicity guards")
        }
        guard sidecar.sources.count >= 8,
              sidecar.mapping.tiles == sidecar.sources.count else {
            fail("MRI mosaic atlas needs at least 8 recorded source tiles")
        }
        for source in sidecar.sources {
            guard source.path.hasPrefix("/"), validLowerSHA256(source.sha256),
                  let sourceData = try? Data(
                    contentsOf: URL(fileURLWithPath: source.path),
                    options: [.mappedIfSafe]
                  ),
                  sha256Hex(sourceData) == source.sha256 else {
                fail("MRI mosaic source tile is missing or changed: \(source.path)")
            }
        }
        // The stored T_eff factor must lie inside the shader clamp so the
        // clamp never alters the field (contract gate M4).
        let lo = Float(exp(-1.5)), hi = Float(exp(1.5))
        let inRange = data.withUnsafeBytes { raw -> Bool in
            let texels = raw.bindMemory(to: SIMD4<Float>.self)
            for t in texels where !(t.x >= lo && t.x <= hi && t.x.isFinite) {
                return false
            }
            return true
        }
        guard inRange else {
            fail("MRI mosaic T_eff factor lies outside [e^-1.5, e^1.5]")
        }
        return sidecar.mapping.kerrSpin
    }

    static func loadDiskAtlasResource(
        enabled: Bool,
        path: String,
        widthOverride: Int,
        heightOverride: Int,
        requireMRIContract: Bool = false
    ) -> DiskAtlasResourceResolution {
        if enabled {
            do {
                let loaded = try loadDiskAtlas(path: path, widthOverride: widthOverride, heightOverride: heightOverride)
                let declared = requireMRIContract ? atlasDeclaredContract(path: path) : nil
                let isMosaic = declared == mriMosaicContract
                let isTimeMosaic = declared.map { mriMosaicTimeContracts.contains($0) } ?? false
                var mosaicKerrSpin: Double? = nil
                if isTimeMosaic {
                    mosaicKerrSpin = validateMRIMosaicTimeResource(
                        path: path,
                        data: loaded.data,
                        width: loaded.width,
                        height: loaded.height
                    )
                } else if isMosaic {
                    mosaicKerrSpin = validateMRIMosaicAtlasResource(
                        path: path,
                        data: loaded.data,
                        width: loaded.width,
                        height: loaded.height
                    )
                } else if requireMRIContract {
                    validateSingleMRIAtlasResource(
                        path: path,
                        data: loaded.data,
                        width: loaded.width,
                        height: loaded.height
                    )
                }
                return DiskAtlasResourceResolution(
                    data: loaded.data,
                    width: loaded.width,
                    height: loaded.height,
                    rNormMin: loaded.rNormMin,
                    rNormMax: loaded.rNormMax,
                    rNormWarp: loaded.rNormWarp,
                    isMosaic: isMosaic || isTimeMosaic,
                    mosaicKerrSpin: mosaicKerrSpin,
                    isTimeMosaic: isTimeMosaic
                )
            } catch {
                fail("failed to load --disk-atlas: \(error.localizedDescription)")
            }
        }

        var fallback = SIMD4<Float>(1.0, 0.0, 0.0, 1.0)
        return DiskAtlasResourceResolution(
            data: withUnsafeBytes(of: &fallback) { Data($0) },
            width: 1,
            height: 1,
            rNormMin: nil,
            rNormMax: nil,
            rNormWarp: nil
        )
    }

    static func loadDiskVolumeResources(
        legacyEnabled: Bool,
        grmhdEnabled: Bool,
        diskVolumePathArg: String,
        diskVol0PathArg: String,
        diskVol1PathArg: String,
        diskMetaPathArg: String,
        rOverride: Int,
        phiOverride: Int,
        zOverride: Int
    ) -> DiskVolumeResourceResolution {
        if grmhdEnabled && (diskVol0PathArg.isEmpty || diskVol1PathArg.isEmpty) {
            fail("grmhd mode requires --disk-vol0 <path> and --disk-vol1 <path>")
        }

        if legacyEnabled {
            do {
                let loaded = try loadDiskVolume(
                    path: diskVolumePathArg,
                    metaPath: diskMetaPathArg,
                    rOverride: rOverride,
                    phiOverride: phiOverride,
                    zOverride: zOverride
                )
                var empty = SIMD4<Float>(repeating: 0.0)
                return DiskVolumeResourceResolution(
                    volume0Data: loaded.data,
                    volume1Data: withUnsafeBytes(of: &empty) { Data($0) },
                    r: loaded.r,
                    phi: loaded.phi,
                    z: loaded.z,
                    metaRMin: loaded.rNormMin,
                    metaRMax: loaded.rNormMax,
                    metaZMax: loaded.zNormMax,
                    metaRWarp: loaded.rNormWarp,
                    metaFormat: loaded.format,
                    vol0PathResolved: diskVolumePathArg,
                    vol1PathResolved: ""
                )
            } catch {
                fail("failed to load --disk-volume: \(error.localizedDescription)")
            }
        }

        if grmhdEnabled {
            do {
                let loaded0 = try loadDiskVolume(
                    path: diskVol0PathArg,
                    metaPath: diskMetaPathArg,
                    rOverride: rOverride,
                    phiOverride: phiOverride,
                    zOverride: zOverride
                )
                let loaded1 = try loadDiskVolume(
                    path: diskVol1PathArg,
                    metaPath: diskMetaPathArg,
                    rOverride: rOverride,
                    phiOverride: phiOverride,
                    zOverride: zOverride
                )
                if loaded0.r != loaded1.r || loaded0.phi != loaded1.phi || loaded0.z != loaded1.z {
                    fail("grmhd volume dimensions mismatch: vol0=\(loaded0.r)x\(loaded0.phi)x\(loaded0.z), vol1=\(loaded1.r)x\(loaded1.phi)x\(loaded1.z)")
                }
                if loaded0.format != loaded1.format {
                    fail("grmhd volume metadata formats disagree between vol0 and vol1")
                }
                return DiskVolumeResourceResolution(
                    volume0Data: loaded0.data,
                    volume1Data: loaded1.data,
                    r: loaded0.r,
                    phi: loaded0.phi,
                    z: loaded0.z,
                    metaRMin: loaded0.rNormMin ?? loaded1.rNormMin,
                    metaRMax: loaded0.rNormMax ?? loaded1.rNormMax,
                    metaZMax: loaded0.zNormMax ?? loaded1.zNormMax,
                    metaRWarp: loaded0.rNormWarp ?? loaded1.rNormWarp,
                    metaFormat: loaded0.format ?? loaded1.format,
                    vol0PathResolved: diskVol0PathArg,
                    vol1PathResolved: diskVol1PathArg
                )
            } catch {
                fail("failed to load --disk-vol0/--disk-vol1: \(error.localizedDescription)")
            }
        }

        var empty = SIMD4<Float>(repeating: 0.0)
        let emptyData = withUnsafeBytes(of: &empty) { Data($0) }
        return DiskVolumeResourceResolution(
            volume0Data: emptyData,
            volume1Data: emptyData,
            r: 1,
            phi: 1,
            z: 1,
            metaRMin: nil,
            metaRMax: nil,
            metaZMax: nil,
            metaRWarp: nil,
            metaFormat: nil,
            vol0PathResolved: "",
            vol1PathResolved: ""
        )
    }

    static func clampPhotosphereThreshold(
        diskPhysicsModeID: UInt32,
        visibleModeEnabled: Bool,
        photosphereRhoThreshold: Double,
        diskVolumeFormatArg: UInt32,
        diskVolume0Data: Data
    ) -> Double {
        guard diskPhysicsModeID == 3, visibleModeEnabled, photosphereRhoThreshold > 0.0, diskVolumeFormatArg == 1 else {
            return photosphereRhoThreshold
        }

        let rhoMax = estimateGRMHDRhoMax(vol0Data: diskVolume0Data)
        guard rhoMax > 0.0, photosphereRhoThreshold > rhoMax else {
            return photosphereRhoThreshold
        }

        let clamped = max(rhoMax * 0.25, rhoMax * 1e-3)
        FileHandle.standardError.write(
            Data(
                String(
                    format: "warn: --photosphere-rho-threshold %.6e exceeds volume rho max %.6e; clamping to %.6e\n",
                    photosphereRhoThreshold,
                    rhoMax,
                    clamped
                ).utf8
            )
        )
        return clamped
    }
}
