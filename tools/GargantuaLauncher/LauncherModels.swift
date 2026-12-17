import Foundation
import CryptoKit
import Darwin

struct MRIAtlasPlaybackFrame: Sendable {
    let time: Double
    let orbit: Double
    let activity: Double
}

enum MRIAtlasPlaybackMode: Sendable {
    /// A local one-point diagnostic can change with time, but it is not a
    /// radiative source term and therefore must not trigger a beauty re-render.
    case diagnosticStaticRadiance
    /// Reserved for stacks whose provenance explicitly certifies both a
    /// radiative photosphere and effective-temperature samples.
    case radiativeTeffTemporal
}

struct MRISourceFileStamp: Equatable, Sendable {
    let resolvedPath: String
    let device: UInt64
    let inode: UInt64
    let size: Int64
    let modifiedSeconds: Int64
    let modifiedNanoseconds: Int64
    let changedSeconds: Int64
    let changedNanoseconds: Int64

    /// Identity is path, device, inode, size and modification time.  The
    /// status-change time is recorded but not compared: it also moves on
    /// metadata-only events (extended attributes, permissions), which file
    /// providers such as iCloud Drive apply a moment after a file is written.
    /// Comparing it made a freshly prepared MRI manifest look replaced, which
    /// re-ran preparation, which rewrote the manifest, in a loop.  Content
    /// writes still change the modification time or, for atomic replaces, the
    /// inode; final-render admission re-hashes every file regardless.
    static func == (lhs: MRISourceFileStamp, rhs: MRISourceFileStamp) -> Bool {
        lhs.resolvedPath == rhs.resolvedPath
            && lhs.device == rhs.device
            && lhs.inode == rhs.inode
            && lhs.size == rhs.size
            && lhs.modifiedSeconds == rhs.modifiedSeconds
            && lhs.modifiedNanoseconds == rhs.modifiedNanoseconds
    }
}

struct MRIValidatedSourceBinding: Equatable, Sendable {
    let path: String
    let sourceSHA256: String
    let runIdentitySHA256: String
    let stamp: MRISourceFileStamp
}

struct MRIFileIntegrityBinding: Equatable, Sendable {
    let path: String
    let sha256: String
    let stamp: MRISourceFileStamp
}

/// Exact on-disk evidence admitted by the GUI after schema/provenance
/// validation. The token covers paths, SHA-256 values, and file stamps for the
/// selected atlas, optional stack manifest, every dependent frame/sidecar, and
/// all three active MRI preparation/identity scripts.
struct MRIArtifactAdmissionFingerprint: Equatable, Sendable {
    let atlas: MRIFileIntegrityBinding
    let manifest: MRIFileIntegrityBinding?
    let dependentArtifacts: [MRIFileIntegrityBinding]
    let atlasBuilder: MRIFileIntegrityBinding
    let stackBuilder: MRIFileIntegrityBinding
    let identityValidator: MRIFileIntegrityBinding
    let token: String

    var allBindings: [MRIFileIntegrityBinding] {
        [atlas]
            + (manifest.map { [$0] } ?? [])
            + dependentArtifacts
            + [atlasBuilder, stackBuilder, identityValidator]
    }
}

struct MRIValidatedAtlasAdmission: Sendable {
    let path: String
    let artifactAdmission: MRIArtifactAdmissionFingerprint
}

enum MRISemanticPreflightState: Equatable, Sendable {
    case notApplicable
    case preflighting(path: String)
    case validSingle(binding: MRIValidatedSourceBinding, detail: String)
    case validStack(binding: MRIValidatedSourceBinding)
    case invalid(path: String, reason: String)

    var allowsRender: Bool {
        switch self {
        case .validSingle, .validStack:
            return true
        case .notApplicable, .preflighting, .invalid:
            return false
        }
    }
}

struct MRIExternalPreparationReport: Decodable, Sendable {
    let status: String
    let selectedSource: String?
    let selectedSourceSHA256: String?
    let runIdentitySHA256: String?
    let singleAtlas: String?
    let manifest: String?
    let error: String?
    let stackError: String?
}

struct MRIAtlasPlaybackDescriptor: Sendable {
    let manifest: String
    let firstFrame: String
    let sourceClass: String
    let mappingContract: String
    let scientificPromotion: Bool
    let radiativePhotosphere: Bool
    let temperatureIsTeff: Bool
    let temperatureUnits: String?
    let selectedSourceSHA256: String?
    let runIdentitySHA256: String?
    let artifactAdmission: MRIArtifactAdmissionFingerprint?
    let frames: [MRIAtlasPlaybackFrame]

    init(
        manifest: String,
        firstFrame: String,
        sourceClass: String,
        mappingContract: String,
        scientificPromotion: Bool,
        radiativePhotosphere: Bool,
        temperatureIsTeff: Bool,
        temperatureUnits: String?,
        selectedSourceSHA256: String? = nil,
        runIdentitySHA256: String? = nil,
        artifactAdmission: MRIArtifactAdmissionFingerprint? = nil,
        frames: [MRIAtlasPlaybackFrame]
    ) {
        self.manifest = manifest
        self.firstFrame = firstFrame
        self.sourceClass = sourceClass
        self.mappingContract = mappingContract
        self.scientificPromotion = scientificPromotion
        self.radiativePhotosphere = radiativePhotosphere
        self.temperatureIsTeff = temperatureIsTeff
        self.temperatureUnits = temperatureUnits
        self.selectedSourceSHA256 = selectedSourceSHA256
        self.runIdentitySHA256 = runIdentitySHA256
        self.artifactAdmission = artifactAdmission
        self.frames = frames
    }

    var isAxisymmetricLocalMomentsDiagnostic: Bool {
        mappingContract == "axisymmetric-local-moments-v1"
            && !isCertifiedExternalRadiativeTeff
    }

    var isCertifiedExternalRadiativeTeff: Bool {
        sourceClass == "external-shearing-box"
            && mappingContract == "axisymmetric-local-moments-v1"
            && radiativePhotosphere
            && temperatureIsTeff
            && !(temperatureUnits?.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ?? true)
    }

    var mode: MRIAtlasPlaybackMode {
        isCertifiedExternalRadiativeTeff
            ? .radiativeTeffTemporal
            : .diagnosticStaticRadiance
    }

    var rendersTemporalRadiance: Bool { mode == .radiativeTeffTemporal }

    func sample(at requestedPhase: Double) -> (orbit: Double, activity: Double)? {
        guard let first = frames.first, let last = frames.last else { return nil }
        let phase = min(max(requestedPhase, first.time), last.time)
        if phase <= first.time { return (first.orbit, first.activity) }
        if phase >= last.time { return (last.orbit, last.activity) }
        guard let upperIndex = frames.firstIndex(where: { $0.time >= phase }), upperIndex > 0 else {
            return (last.orbit, last.activity)
        }
        let lower = frames[upperIndex - 1]
        let upper = frames[upperIndex]
        let span = upper.time - lower.time
        guard span > 0 else { return (lower.orbit, lower.activity) }
        let t = (phase - lower.time) / span
        return (
            lower.orbit + (upper.orbit - lower.orbit) * t,
            lower.activity + (upper.activity - lower.activity) * t
        )
    }
}

struct SourceModelOption: Identifiable, Hashable, Codable {
    let id: String
    let title: String
    let layer: String
    let status: String
    let intrinsicRealismProfile: String?
    let summary: String
    let requiresDiskHDF5: Bool?
    let defaultDiskHDF5: String?
    let args: [String]
}

struct RenderIntentOption: Identifiable, Hashable, Codable {
    let id: String
    let title: String
    let summary: String
}

/// A scientific evidence request is independent of observer/camera
/// presentation. In particular, selecting a linear/raw output never promotes a
/// source model, and a catalog label such as "recommended" is not
/// certification.
struct ScienceCertificationOption: Identifiable, Hashable, Codable {
    let id: String
    let title: String
    let admissionStatus: String
    let ledgerStatus: String
    let summary: String
    let blocker: String?

    static let launcherDefaults = [
        ScienceCertificationOption(
            id: "off",
            title: "Off",
            admissionStatus: "not-requested",
            ledgerStatus: "NOT_REQUESTED",
            summary: "No scientific certification is requested. Camera output and source catalog status remain presentation and discovery metadata, not scientific promotion.",
            blocker: nil
        ),
        ScienceCertificationOption(
            id: "paper-grade-scoped",
            title: "Paper-grade scoped (blocked)",
            admissionStatus: "blocked",
            ledgerStatus: "BLOCKED",
            summary: "Fail-closed request for source-to-product scientific evidence. The tracked scientific-promotion ledger is currently BLOCKED and no scoped claim is admitted, so neither preview nor final commands are generated.",
            blocker: "Required promoted evidence is not yet complete across source physics, transfer/geodesics, observer/camera, and the exact Release renderer product. PreviewRelease is non-evidentiary."
        )
    ]
}

struct LauncherOptionsManifest: Codable {
    let schemaVersion: Int
    let sourceModels: [SourceModelOption]
    let renderIntents: [RenderIntentOption]
    /// Optional keeps schema-v1 manifests from older installations readable.
    /// The launcher substitutes its fail-closed fallback options when absent.
    let scienceCertifications: [ScienceCertificationOption]?

    static func load() -> LauncherOptionsManifest {
        let decoder = JSONDecoder()
        for path in manifestSearchPaths() {
            let url = URL(fileURLWithPath: path)
            guard let data = try? Data(contentsOf: url),
                  let manifest = try? decoder.decode(LauncherOptionsManifest.self, from: data),
                  manifest.schemaVersion == 1,
                  !manifest.sourceModels.isEmpty,
                  !manifest.renderIntents.isEmpty else {
                continue
            }
            return manifest
        }
        return fallback
    }

    private static func manifestSearchPaths() -> [String] {
        ProjectPaths.manifestSearchPaths()
    }

    private static let fallback = LauncherOptionsManifest(
        schemaVersion: 1,
        sourceModels: [
            SourceModelOption(
                id: "canonical-visible-disk-v1",
                title: "Canonical Visible Disk Surrogate",
                layer: "SourceModels / ThinDisk",
                status: "production-candidate",
                intrinsicRealismProfile: "canonical-visible-disk-v1",
                summary: "Physics-informed visible surrogate with a non-bolometric hot-skin budget. Not the scientific reference.",
                requiresDiskHDF5: nil,
                defaultDiskHDF5: nil,
                args: ["--source-model", "canonical-visible-disk-v1"]
            ),
            SourceModelOption(
                id: "legacy-perlin",
                title: "Legacy Perlin",
                layer: "Legacy",
                status: "legacy",
                intrinsicRealismProfile: nil,
                summary: "Historic soft Perlin disk reproduction path.",
                requiresDiskHDF5: nil,
                defaultDiskHDF5: nil,
                args: ["--disk-mode", "thin", "--disk-model", "perlin"]
            ),
            SourceModelOption(
                id: "legacy-perlin-classic",
                title: "Legacy Perlin F552 Classic",
                layer: "Legacy",
                status: "legacy",
                intrinsicRealismProfile: nil,
                summary: "Historic F552/classic stripe-like disk reproduction path.",
                requiresDiskHDF5: nil,
                defaultDiskHDF5: nil,
                args: ["--disk-mode", "thin", "--disk-model", "perlin-classic"]
            ),
            SourceModelOption(
                id: "legacy-perlin-ec7",
                title: "Legacy Perlin EC7 Crisp",
                layer: "Legacy",
                status: "legacy",
                intrinsicRealismProfile: nil,
                summary: "Historic crisp EC7 Perlin reproduction path.",
                requiresDiskHDF5: nil,
                defaultDiskHDF5: nil,
                args: ["--disk-mode", "thin", "--disk-model", "perlin-ec7"]
            ),
            SourceModelOption(
                id: "legacy-bh-finish-grmhd",
                title: "Legacy bh_finish GRMHD",
                layer: "Legacy / GRMHD",
                status: "legacy",
                intrinsicRealismProfile: nil,
                summary: "Recovered bh_finish_cinema_1536.png family.",
                requiresDiskHDF5: true,
                defaultDiskHDF5: "data/grmhd/SANE_a0_torus.out0.05010.h5",
                args: ["--science-regime", "legacy-bh-finish-grmhd"]
            ),
            SourceModelOption(
                id: "legacy-thin-disk-preset-default",
                title: "Legacy Thin Disk Preset Default",
                layer: "Legacy / DNGR Volume",
                status: "legacy",
                intrinsicRealismProfile: nil,
                summary: "Recovered thin_disk_preset_default.png family.",
                requiresDiskHDF5: nil,
                defaultDiskHDF5: nil,
                args: ["--science-regime", "legacy-thin-disk-preset-default"]
            )
        ],
        renderIntents: [
            RenderIntentOption(
                id: "raw-like",
                title: "Scientific RAW / Linear Audit",
                summary: "Presentation-only identity-linear audit plus ideal RGGB float32 CFA RAW sidecar; it does not promote the selected source model."
            ),
            RenderIntentOption(
                id: "rendered",
                title: "Camera Rendered",
                summary: "Full-frame photographic exposure with restrained tone mapping."
            ),
            RenderIntentOption(
                id: "cinematic",
                title: "Cinematic Grade",
                summary: "Cinema profile, filmic look, flare, and optional depth of field."
            )
        ],
        scienceCertifications: ScienceCertificationOption.launcherDefaults
    )
}

enum ProjectPaths {
    static let sourceFilePath = String(#filePath)

    /// Resolve the one DerivedData root used for the non-scientific MRI
    /// PreviewRelease product. An explicit preview override wins, otherwise a
    /// caller-supplied shared DerivedData root is reused so a freshly built
    /// Release/PreviewRelease pair is not ignored by the GUI. Keep the legacy
    /// path as the no-environment fallback for existing launcher workflows.
    static func previewRendererDerivedDataPath(
        environment: [String: String] = ProcessInfo.processInfo.environment
    ) -> String {
        for key in ["BH_PREVIEW_DERIVED_DATA_PATH", "BH_DERIVED_DATA_PATH"] {
            let value = environment[key]?.trimmingCharacters(
                in: .whitespacesAndNewlines
            ) ?? ""
            if !value.isEmpty { return value }
        }
        return "/tmp/BlackholeDD_preview_fast"
    }

    static func mriSourceFileStamp(path: String) -> MRISourceFileStamp? {
        let resolved = URL(fileURLWithPath: path)
            .standardizedFileURL.resolvingSymlinksInPath().path
        var value = stat()
        guard Darwin.lstat(resolved, &value) == 0,
              (value.st_mode & S_IFMT) == S_IFREG else { return nil }
        return MRISourceFileStamp(
            resolvedPath: resolved,
            device: UInt64(value.st_dev),
            inode: UInt64(value.st_ino),
            size: Int64(value.st_size),
            modifiedSeconds: Int64(value.st_mtimespec.tv_sec),
            modifiedNanoseconds: Int64(value.st_mtimespec.tv_nsec),
            changedSeconds: Int64(value.st_ctimespec.tv_sec),
            changedNanoseconds: Int64(value.st_ctimespec.tv_nsec)
        )
    }

    /// Streaming SHA-256 for background preflight/command admission. Callers
    /// must not invoke this from MainActor for large HDF5 snapshots.
    static func mriSourceSHA256(path: String) -> String? {
        let resolved = URL(fileURLWithPath: path)
            .standardizedFileURL.resolvingSymlinksInPath()
        guard let handle = try? FileHandle(forReadingFrom: resolved) else {
            return nil
        }
        defer { try? handle.close() }
        var digest = SHA256()
        do {
            while let data = try handle.read(upToCount: 1024 * 1024),
                  !data.isEmpty {
                digest.update(data: data)
            }
        } catch {
            return nil
        }
        return digest.finalize().map { String(format: "%02x", $0) }.joined()
    }

    static func verifiedMRISourceBinding(
        path: String,
        expectedSHA256: String,
        runIdentitySHA256: String
    ) -> MRIValidatedSourceBinding? {
        guard expectedSHA256.count == 64,
              expectedSHA256.allSatisfy({ $0.isHexDigit }),
              let before = mriSourceFileStamp(path: path),
              let digest = mriSourceSHA256(path: before.resolvedPath),
              digest == expectedSHA256.lowercased(),
              let after = mriSourceFileStamp(path: path),
              after == before else { return nil }
        return MRIValidatedSourceBinding(
            path: before.resolvedPath,
            sourceSHA256: digest,
            runIdentitySHA256: runIdentitySHA256,
            stamp: before
        )
    }

    static func mriFileIntegrityBinding(path: String) -> MRIFileIntegrityBinding? {
        guard let before = mriSourceFileStamp(path: path),
              let digest = mriSourceSHA256(path: before.resolvedPath),
              let after = mriSourceFileStamp(path: before.resolvedPath),
              after == before else { return nil }
        return MRIFileIntegrityBinding(
            path: before.resolvedPath,
            sha256: digest,
            stamp: before
        )
    }

    private static func mriArtifactFingerprintToken(
        atlas: MRIFileIntegrityBinding,
        manifest: MRIFileIntegrityBinding?,
        dependentArtifacts: [MRIFileIntegrityBinding],
        atlasBuilder: MRIFileIntegrityBinding,
        stackBuilder: MRIFileIntegrityBinding,
        identityValidator: MRIFileIntegrityBinding
    ) -> String {
        func line(_ role: String, _ binding: MRIFileIntegrityBinding) -> String {
            let stamp = binding.stamp
            return [
                role,
                "\(binding.path.utf8.count):\(binding.path)",
                binding.sha256.lowercased(),
                String(stamp.device),
                String(stamp.inode),
                String(stamp.size),
                String(stamp.modifiedSeconds),
                String(stamp.modifiedNanoseconds),
                String(stamp.changedSeconds),
                String(stamp.changedNanoseconds),
            ].joined(separator: "\u{1f}")
        }
        var rows = [
            "blackhole-mri-artifact-admission-v1",
            line("atlas", atlas),
            manifest.map { line("manifest", $0) } ?? "manifest\u{1f}none",
        ]
        rows.append(contentsOf: dependentArtifacts.enumerated().map {
            line("dependent-\($0.offset)", $0.element)
        })
        rows.append(line("atlas-builder", atlasBuilder))
        rows.append(line("stack-builder", stackBuilder))
        rows.append(line("identity-validator", identityValidator))
        return sha256Hex(Data(rows.joined(separator: "\n").utf8))
    }

    static func mriArtifactAdmissionFingerprint(
        atlasPath: String,
        manifestPath: String?,
        dependentPaths: [String]
    ) -> MRIArtifactAdmissionFingerprint? {
        let scripts = repositoryRoot.appendingPathComponent("Blackhole/scripts")
        guard let atlas = mriFileIntegrityBinding(path: atlasPath),
              let atlasBuilder = mriFileIntegrityBinding(
                path: scripts.appendingPathComponent(
                    "build_shearing_box_atlas.py"
                ).path
              ),
              let stackBuilder = mriFileIntegrityBinding(
                path: scripts.appendingPathComponent(
                    "build_shearing_box_atlas_stack.py"
                ).path
              ),
              let identityValidator = mriFileIntegrityBinding(
                path: scripts.appendingPathComponent(
                    "mri_scientific_identity.py"
                ).path
              ) else { return nil }
        let manifest: MRIFileIntegrityBinding?
        if let manifestPath {
            guard let value = mriFileIntegrityBinding(path: manifestPath) else {
                return nil
            }
            manifest = value
        } else {
            manifest = nil
        }
        let reservedPaths = Set(
            [atlas.path, atlasBuilder.path, stackBuilder.path, identityValidator.path]
                + (manifest.map { [$0.path] } ?? [])
        )
        var seen = Set<String>()
        var dependencies: [MRIFileIntegrityBinding] = []
        for path in dependentPaths {
            guard let binding = mriFileIntegrityBinding(path: path) else {
                return nil
            }
            guard !reservedPaths.contains(binding.path),
                  seen.insert(binding.path).inserted else { continue }
            dependencies.append(binding)
        }
        dependencies.sort { $0.path < $1.path }
        let bindings = [atlas]
            + (manifest.map { [$0] } ?? [])
            + dependencies
            + [atlasBuilder, stackBuilder, identityValidator]
        guard bindings.allSatisfy({
            mriSourceFileStamp(path: $0.path) == $0.stamp
        }) else { return nil }
        let token = mriArtifactFingerprintToken(
            atlas: atlas,
            manifest: manifest,
            dependentArtifacts: dependencies,
            atlasBuilder: atlasBuilder,
            stackBuilder: stackBuilder,
            identityValidator: identityValidator
        )
        return MRIArtifactAdmissionFingerprint(
            atlas: atlas,
            manifest: manifest,
            dependentArtifacts: dependencies,
            atlasBuilder: atlasBuilder,
            stackBuilder: stackBuilder,
            identityValidator: identityValidator,
            token: token
        )
    }

    static func mriArtifactAdmissionIsCurrent(
        _ fingerprint: MRIArtifactAdmissionFingerprint,
        verifySHA256: Bool = false
    ) -> Bool {
        let bindings = fingerprint.allBindings
        guard fingerprint.token.count == 64,
              fingerprint.token.allSatisfy({ $0.isHexDigit }),
              fingerprint.token == mriArtifactFingerprintToken(
                atlas: fingerprint.atlas,
                manifest: fingerprint.manifest,
                dependentArtifacts: fingerprint.dependentArtifacts,
                atlasBuilder: fingerprint.atlasBuilder,
                stackBuilder: fingerprint.stackBuilder,
                identityValidator: fingerprint.identityValidator
              ),
              bindings.allSatisfy({
                mriSourceFileStamp(path: $0.path) == $0.stamp
              }) else { return false }
        guard verifySHA256 else { return true }

        guard bindings.allSatisfy({
            mriFileIntegrityBinding(path: $0.path) == $0
        }) else {
            return false
        }

        // Close the cross-file TOCTOU window: a file hashed early in the
        // collection must still have the admitted stamp after the final file
        // has been rehashed.
        return bindings.allSatisfy {
            mriSourceFileStamp(path: $0.path) == $0.stamp
        }
    }

    /// Persistent, user-owned cache for generated physics artifacts. MRI HDF5
    /// bridges can take long enough that a reboot or `/tmp` cleanup must not
    /// force the user to prepare the same content-addressed atlas again.
    /// `BH_CACHE_ROOT` remains the authoritative override for tests and custom
    /// deployments.
    static var physicsArtifactCacheRoot: URL {
        if let configured = ProcessInfo.processInfo.environment["BH_CACHE_ROOT"]?
            .trimmingCharacters(in: .whitespacesAndNewlines),
           !configured.isEmpty {
            return URL(fileURLWithPath: (configured as NSString).expandingTildeInPath)
                .standardizedFileURL
        }
        return FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Caches/Blackhole/physics-artifacts-v1", isDirectory: true)
            .standardizedFileURL
    }

    static var repositoryRoot: URL {
        if let envRoot = ProcessInfo.processInfo.environment["BH_PROJECT_ROOT"],
           let root = validateRepositoryRoot(URL(fileURLWithPath: envRoot)) {
            return root
        }

        let candidates = [
            URL(fileURLWithPath: FileManager.default.currentDirectoryPath),
            URL(fileURLWithPath: sourceFilePath).deletingLastPathComponent(),
            Bundle.main.resourceURL
        ].compactMap { $0 }

        for candidate in candidates {
            if let root = findRepositoryRoot(startingAt: candidate) {
                return root
            }
        }

        return URL(fileURLWithPath: FileManager.default.currentDirectoryPath)
    }

    static var runPipelineURL: URL {
        repositoryRoot.appendingPathComponent("Blackhole/run_pipeline.sh")
    }

    static func resolvedSourceDataPath(for source: SourceModelOption, explicitPath: String) -> String? {
        let environment = ProcessInfo.processInfo.environment
        var candidates: [String] = []
        let explicit = explicitPath.trimmingCharacters(in: .whitespacesAndNewlines)
        func resolvedCandidate(_ value: String) -> String {
            value.hasPrefix("/") ? value : repositoryRoot.appendingPathComponent(value).path
        }
        // A path typed or selected by the user is authoritative. Falling back
        // to the bundled bootstrap when that path is misspelled would render a
        // different dataset under the user's chosen-source label.
        if !explicit.isEmpty {
            let path = resolvedCandidate(explicit)
            if source.id == "mri-shearing-box-disk-v1",
               !isSupportedMRIHDF5Path(path) {
                return nil
            }
            return FileManager.default.isReadableFile(atPath: path) ? path : nil
        }
        if source.id == "mri-shearing-box-disk-v1",
           let value = environment["BH_MRI_SHEARING_BOX_HDF5"], !value.isEmpty {
            let path = resolvedCandidate(value)
            return isSupportedMRIHDF5Path(path)
                && FileManager.default.isReadableFile(atPath: path) ? path : nil
        }
        if source.id.contains("grmhd"),
           let value = environment["BH_GRMHD_HDF5"], !value.isEmpty {
            let path = resolvedCandidate(value)
            return FileManager.default.isReadableFile(atPath: path) ? path : nil
        }
        if let value = source.defaultDiskHDF5, !value.isEmpty {
            candidates.append(resolvedCandidate(value))
        }
        if source.id == "mri-shearing-box-disk-v1" {
            let directory = repositoryRoot.appendingPathComponent("data/mri")
            if let urls = try? FileManager.default.contentsOfDirectory(
                at: directory,
                includingPropertiesForKeys: [.contentModificationDateKey, .isRegularFileKey],
                options: [.skipsHiddenFiles]
            ) {
                let snapshots = urls.filter { ["h5", "hdf5", "athdf"].contains($0.pathExtension.lowercased()) }
                    .sorted {
                        let lhs = (try? $0.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? .distantPast
                        let rhs = (try? $1.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? .distantPast
                        return lhs > rhs
                    }
                candidates.append(contentsOf: snapshots.map(\.path))
            }
        }
        return candidates.first { FileManager.default.isReadableFile(atPath: $0) }
    }

    static func preparedMRIShearingBoxAtlasPath() -> String? {
        let environment = ProcessInfo.processInfo.environment
        var candidates: [URL] = []
        if let path = environment["BH_MRI_SHEARING_BOX_ATLAS"], !path.isEmpty {
            candidates.append(URL(fileURLWithPath: path))
        }
        for directory in [repositoryRoot.appendingPathComponent("data/mri"), physicsArtifactCacheRoot] {
            if let urls = try? FileManager.default.contentsOfDirectory(
                at: directory,
                includingPropertiesForKeys: [.contentModificationDateKey],
                options: [.skipsHiddenFiles]
            ) {
                candidates.append(contentsOf: urls.filter {
                    $0.pathExtension == "bin" && ($0.lastPathComponent.hasPrefix("mri_shearing_box_") || directory.lastPathComponent == "mri")
                })
            }
        }
        let sorted = candidates.sorted {
            let lhs = (try? $0.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? .distantPast
            let rhs = (try? $1.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? .distantPast
            return lhs > rhs
        }
        for atlas in sorted where FileManager.default.isReadableFile(atPath: atlas.path) {
            if let metadata = validateMRIAtlas(
                atlas,
                expectedWidth: nil,
                expectedHeight: nil,
                expectedFrame: nil
            ), metadata["sourceClass"] as? String == "bootstrap-athena-strat" {
                return atlas.path
            }
        }
        return nil
    }

    static func isBundledMRISnapshot(_ path: String) -> Bool {
        let selectedURL = path.hasPrefix("/")
            ? URL(fileURLWithPath: path)
            : repositoryRoot.appendingPathComponent(path)
        let selected = selectedURL.standardizedFileURL.resolvingSymlinksInPath()
        let bundled = repositoryRoot
            .appendingPathComponent("data/mri/shearing_box_snapshot.h5")
            .standardizedFileURL.resolvingSymlinksInPath()
        return selected.path == bundled.path
    }

    static func isSupportedMRIHDF5Path(_ path: String) -> Bool {
        ["h5", "hdf5", "athdf"].contains(
            URL(fileURLWithPath: path).pathExtension.lowercased()
        )
    }

    private static func sha256Hex(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    private static func validSHA256(_ value: Any?) -> String? {
        guard let value = value as? String,
              value.count == 64,
              value.allSatisfy({ $0.isHexDigit }) else { return nil }
        return value.lowercased()
    }

    private static let mriScientificIdentityContract =
        "blackhole-mri-scientific-identity-v1"
    private static let mriScientificIdentitySidecarContract =
        "blackhole-mri-scientific-identity-sidecar-v1"

    private static func jsonObject(_ text: String) -> [String: Any]? {
        guard let data = text.data(using: .utf8),
              let value = try? JSONSerialization.jsonObject(with: data),
              let object = value as? [String: Any] else { return nil }
        return object
    }

    private static func validExternalMRIScientificIdentity(
        _ value: Any?,
        sourceURL: URL,
        sourceSHA256: String
    ) -> [String: Any]? {
        guard let identityRecord = value as? [String: Any],
              identityRecord["contract"] as? String
                == mriScientificIdentityContract,
              let identityHash = validSHA256(
                identityRecord["identitySHA256"]
              ),
              let runHash = validSHA256(
                identityRecord["runIdentitySHA256"]
              ),
              let identityText = identityRecord[
                "identityCanonicalJSON"
              ] as? String,
              let runText = identityRecord[
                "runIdentityCanonicalJSON"
              ] as? String,
              let identityData = identityText.data(using: .utf8),
              let runData = runText.data(using: .utf8),
              sha256Hex(identityData) == identityHash,
              sha256Hex(runData) == runHash,
              let identity = jsonObject(identityText),
              let run = jsonObject(runText),
              identity["contract"] as? String
                == mriScientificIdentityContract,
              identity["runIdentitySHA256"] as? String == runHash,
              let embeddedRun = identity["runIdentity"] as? [String: Any],
              let frame = identity["frameIdentity"] as? [String: Any],
              let runID = identityRecord["runID"] as? String,
              !runID.isEmpty,
              let seriesID = identityRecord["seriesID"] as? String,
              !seriesID.isEmpty,
              let snapshotID = identityRecord["snapshotID"] as? String,
              !snapshotID.isEmpty,
              run["runID"] as? String == runID,
              run["seriesID"] as? String == seriesID,
              embeddedRun["runID"] as? String == runID,
              embeddedRun["seriesID"] as? String == seriesID,
              frame["snapshotID"] as? String == snapshotID,
              let orbit = (
                identityRecord["orbitsEvolved"] as? NSNumber
              )?.doubleValue,
              let frameOrbit = (
                frame["orbitsEvolved"] as? NSNumber
              )?.doubleValue,
              orbit.isFinite,
              frameOrbit.isFinite,
              abs(orbit - frameOrbit) <= 1.0e-12,
              let simulationTime = (
                identityRecord["simulationTime"] as? NSNumber
              )?.doubleValue,
              let frameSimulationTime = (
                frame["simulationTime"] as? NSNumber
              )?.doubleValue,
              simulationTime.isFinite,
              frameSimulationTime.isFinite,
              abs(simulationTime - frameSimulationTime) <= 1.0e-12,
              let timeUnits = identityRecord["timeUnits"] as? String,
              !timeUnits.isEmpty,
              frame["timeUnits"] as? String == timeUnits,
              let binding = identityRecord["sourceBinding"]
                as? [String: Any],
              binding["sourceSHA256"] as? String == sourceSHA256,
              let mode = binding["mode"] as? String else { return nil }
        switch mode {
        case "embedded-hdf5-attribute":
            guard binding["sidecarPath"] == nil,
                  binding["sidecarSHA256"] == nil else { return nil }
        case "sha256-bound-sidecar":
            guard let sidecarPath = binding["sidecarPath"] as? String,
                  let sidecarHash = validSHA256(
                    binding["sidecarSHA256"]
                  ) else { return nil }
            let sidecarURL = URL(fileURLWithPath: sidecarPath)
                .standardizedFileURL
            let expectedURL = URL(
                fileURLWithPath: sourceURL.path + ".mri-identity.json"
            ).standardizedFileURL
            guard sidecarURL.path == expectedURL.path,
                  let values = try? sidecarURL.resourceValues(
                    forKeys: [.isRegularFileKey, .isSymbolicLinkKey]
                  ),
                  values.isRegularFile == true,
                  values.isSymbolicLink != true,
                  let sidecarData = try? Data(
                    contentsOf: sidecarURL,
                    options: [.mappedIfSafe]
                  ),
                  sha256Hex(sidecarData) == sidecarHash,
                  let wrapper = try? JSONSerialization.jsonObject(
                    with: sidecarData
                  ) as? [String: Any],
                  wrapper["contract"] as? String
                    == mriScientificIdentitySidecarContract,
                  wrapper["sourceSHA256"] as? String == sourceSHA256,
                  let sidecarIdentity = wrapper["identity"]
                    as? [String: Any],
                  sidecarIdentity["contract"] as? String
                    == mriScientificIdentityContract,
                  sidecarIdentity["runIdentitySHA256"] as? String
                    == runHash,
                  let sidecarRun = sidecarIdentity["runIdentity"]
                    as? [String: Any],
                  sidecarRun["runID"] as? String == runID,
                  sidecarRun["seriesID"] as? String == seriesID,
                  let sidecarFrame = sidecarIdentity["frameIdentity"]
                    as? [String: Any],
                  sidecarFrame["snapshotID"] as? String
                    == snapshotID else { return nil }
        default:
            return nil
        }
        return identityRecord
    }

    private static func validMRIStackScientificIdentity(
        _ value: Any?
    ) -> [String: Any]? {
        guard let identity = value as? [String: Any],
              identity["contract"] as? String
                == mriScientificIdentityContract,
              let runHash = validSHA256(
                identity["runIdentitySHA256"]
              ),
              let runText = identity[
                "runIdentityCanonicalJSON"
              ] as? String,
              let runData = runText.data(using: .utf8),
              sha256Hex(runData) == runHash,
              let run = jsonObject(runText),
              let runID = identity["runID"] as? String,
              !runID.isEmpty,
              let seriesID = identity["seriesID"] as? String,
              !seriesID.isEmpty,
              run["runID"] as? String == runID,
              run["seriesID"] as? String == seriesID else {
            return nil
        }
        return identity
    }

    private static func stackMember(_ value: Any?, manifest: URL) -> URL? {
        guard let value = value as? String,
              !value.isEmpty,
              !value.hasPrefix("/"),
              !value.split(separator: "/").contains("..") else { return nil }
        let base = manifest.deletingLastPathComponent().standardizedFileURL
        let candidate = base.appendingPathComponent(value).standardizedFileURL
        let prefix = base.path.hasSuffix("/") ? base.path : base.path + "/"
        return candidate.path.hasPrefix(prefix) ? candidate : nil
    }

    private static let mriBootstrapScientificLabel =
        "preview/bootstrap; Maxwell-stress axisymmetric statistics only; no radiative Teff or global MRI morphology"

    private static func validMRIInitialPerturbation(_ value: Any?) -> Bool {
        guard let object = value as? [String: Any],
              object["type"] as? String == "official-strat-random-density-velocity",
              let amp = (object["amp"] as? NSNumber)?.doubleValue,
              abs(amp - 0.025) <= 1.0e-15,
              (object["ipert"] as? NSNumber)?.intValue == 1,
              object["seedRule"] as? String == "-1-meshblock_gid",
              object["deterministic"] as? Bool == true else { return false }
        return true
    }

    private static func validMRISourceInterpretation(_ value: Any?) -> Bool {
        guard let object = value as? [String: Any],
              object["radiativePhotosphere"] as? Bool == false,
              object["activityIsTeff"] as? Bool == false,
              object["temperatureIsTeff"] as? Bool == false,
              object["globalMorphologyProvided"] as? Bool == false,
              object["activity"] as? String
                == "positive Maxwell-stress axisymmetric moment diagnostic max(-Bx*By,0)" else { return false }
        return true
    }

    private static func validMRIAtlasSourceProvenance(_ metadata: [String: Any]) -> Bool {
        guard let sourceClass = metadata["sourceClass"] as? String,
              ["bootstrap-athena-strat", "external-shearing-box"].contains(sourceClass),
              metadata["scientificPromotion"] as? Bool == false,
              let label = metadata["scientificLabel"] as? String,
              let initial = metadata["simulationInitialPerturbation"] as? [String: Any],
              initial["type"] as? String != nil,
              let interpretation = metadata["sourceInterpretation"] as? [String: Any],
              let radiative = interpretation["radiativePhotosphere"] as? Bool,
              let temperatureIsTeff = interpretation["temperatureIsTeff"] as? Bool,
              interpretation["activityIsTeff"] as? Bool == false,
              interpretation["globalMorphologyProvided"] as? Bool == false,
              interpretation["activity"] as? String != nil,
              radiative == temperatureIsTeff else { return false }
        if sourceClass == "bootstrap-athena-strat" {
            return label == mriBootstrapScientificLabel
                && validMRIInitialPerturbation(initial)
                && validMRISourceInterpretation(interpretation)
                && metadata["scientificIdentity"] == nil
        }
        let temperatureUnits = (interpretation["temperatureUnits"] as? String)?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        return label.hasPrefix("external data-backed shearing-box;")
            && metadata["scientificIdentity"] is [String: Any]
            && (!temperatureIsTeff || !(temperatureUnits?.isEmpty ?? true))
    }

    private static func validateMRIAtlas(
        _ atlas: URL,
        expectedWidth: Int?,
        expectedHeight: Int?,
        expectedFrame: [String: Any]?
    ) -> [String: Any]? {
        let sidecar = URL(fileURLWithPath: atlas.path + ".json")
        guard let atlasData = try? Data(contentsOf: atlas, options: [.mappedIfSafe]),
              let metadataData = try? Data(contentsOf: sidecar),
              let metadata = try? JSONSerialization.jsonObject(with: metadataData) as? [String: Any],
              (metadata["schemaVersion"] as? NSNumber)?.intValue == 3,
              metadata["model"] as? String == "mri-shearing-box-disk-v1",
              metadata["format"] as? String == "float4",
              metadata["channels"] as? [String] == [
                "temperature_multiplier", "mhd_activity", "vr_perturbation", "vphi_scale"
              ],
              let width = (metadata["width"] as? NSNumber)?.intValue, width > 0, width <= 32768,
              let height = (metadata["height"] as? NSNumber)?.intValue, height > 0, height <= 32768,
              expectedWidth == nil || expectedWidth == width,
              expectedHeight == nil || expectedHeight == height,
              atlasData.count == width * height * 4 * MemoryLayout<Float>.stride,
              let atlasHash = validSHA256(metadata["atlasSHA256"]),
              atlasHash == sha256Hex(atlasData),
              let sourceHash = validSHA256(metadata["sourceSHA256"]),
              let sourcePath = metadata["source"] as? String, !sourcePath.isEmpty,
              sourcePath.hasPrefix("/"),
              let sourceData = try? Data(
                contentsOf: URL(fileURLWithPath: sourcePath)
                    .standardizedFileURL.resolvingSymlinksInPath(),
                options: [.mappedIfSafe]
              ),
              sha256Hex(sourceData) == sourceHash,
              metadata["arbitraryNoiseInjected"] as? Bool == false,
              validMRIAtlasSourceProvenance(metadata),
              let mapping = metadata["mapping"] as? [String: Any],
              mapping["contract"] as? String == "axisymmetric-local-moments-v1",
              mapping["globalAzimuthalMorphologyApplied"] as? Bool == false,
              mapping["globalFourierPhaseSurrogateApplied"] as? Bool == false,
              mapping["globalShearWindingApplied"] as? Bool == false,
              String(describing: mapping["correlationExtentPolicy"] ?? "")
                .contains("no local-box spatial phase is mapped"),
              let builder = metadata["builder"] as? [String: Any],
              builder["name"] as? String == "build_shearing_box_atlas.py",
              let builderHash = validSHA256(builder["scriptSHA256"]),
              let activeBuilder = try? Data(contentsOf: repositoryRoot.appendingPathComponent(
                "Blackhole/scripts/build_shearing_box_atlas.py"
              )),
              builderHash == sha256Hex(activeBuilder),
              let identityValidatorHash = validSHA256(
                builder["identityValidatorSHA256"]
              ),
              let activeIdentityValidator = try? Data(
                contentsOf: repositoryRoot.appendingPathComponent(
                    "Blackhole/scripts/mri_scientific_identity.py"
                )
              ),
              identityValidatorHash == sha256Hex(activeIdentityValidator),
              let config = builder["config"] as? [String: Any], !config.isEmpty else { return nil }
        let sourceURL = URL(fileURLWithPath: sourcePath)
            .standardizedFileURL.resolvingSymlinksInPath()
        let sourceClass = metadata["sourceClass"] as? String
        if sourceClass == "external-shearing-box" {
            guard validExternalMRIScientificIdentity(
                metadata["scientificIdentity"],
                sourceURL: sourceURL,
                sourceSHA256: sourceHash
            ) != nil else { return nil }
        } else if metadata["scientificIdentity"] != nil {
            return nil
        }
        if let expectedFrame {
            guard validSHA256(expectedFrame["atlasSHA256"]) == atlasHash,
                  validSHA256(expectedFrame["sourceSHA256"]) == sourceHash,
                  let metadataHash = validSHA256(expectedFrame["metadataSHA256"]),
                  metadataHash == sha256Hex(metadataData) else { return nil }
        }
        // Schema 3 stores one-point Maxwell-stress activity in channel 1 and
        // neutral velocity channels in z/w. Verify the COMPLETE float4 payload:
        // hashes prove identity, not that the sidecar truthfully describes its
        // contents. Bootstrap and external non-radiative sources must preserve
        // exact analytic NT temperature (x=1). A certified radiative source may
        // change the frame-wide x level, but axisymmetric-local-moments-v1 never
        // admits a spatial T_eff phase.
        let interpretation = metadata["sourceInterpretation"] as? [String: Any]
        let certifiedRadiativeTeff = sourceClass == "external-shearing-box"
            && (interpretation?["radiativePhotosphere"] as? Bool == true)
            && (interpretation?["temperatureIsTeff"] as? Bool == true)
            && !((interpretation?["temperatureUnits"] as? String)?
                .trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ?? true)
        var temperatureBits: UInt32?
        var activityBits: UInt32?
        let payloadValid = atlasData.withUnsafeBytes { raw -> Bool in
            guard raw.count % 16 == 0 else { return false }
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
                      y.value >= 0.0, y.value <= 1.0 else { return false }
                if certifiedRadiativeTeff {
                    guard x.value >= 0.65, x.value <= 1.80 else { return false }
                } else {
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
                guard z.bits == Float(0).bitPattern,
                      w.bits == Float(1).bitPattern else { return false }
            }
            return activityBits != nil
        }
        guard payloadValid, let activityBits else { return nil }
        let activity = Float(bitPattern: activityBits)
        var validated = metadata
        validated["_validatedAxisymmetricActivityLevel"] = NSNumber(value: Double(activity))
        validated["_validatedAtlasSHA256"] = atlasHash
        validated["_validatedMetadataSHA256"] = sha256Hex(metadataData)
        validated["_validatedAtlasBuilderSHA256"] = builderHash
        validated["_validatedIdentityValidatorSHA256"] = identityValidatorHash
        return validated
    }

    static func preparedMRIAtlasStack(sourceDataPath: String? = nil) -> MRIAtlasPlaybackDescriptor? {
        let selectedURL: URL? = sourceDataPath.flatMap { value in
            guard !value.isEmpty else { return nil }
            return (value.hasPrefix("/")
                ? URL(fileURLWithPath: value)
                : repositoryRoot.appendingPathComponent(value))
                .standardizedFileURL.resolvingSymlinksInPath()
        }
        let bundledSelection = selectedURL.map { isBundledMRISnapshot($0.path) } ?? true
        var manifests: [URL] = []
        if bundledSelection {
            manifests.append(repositoryRoot.appendingPathComponent("data/mri/atlas_stack/manifest.json"))
        } else {
            guard let selectedURL,
                  ["h5", "hdf5", "athdf"].contains(selectedURL.pathExtension.lowercased()),
                  FileManager.default.isReadableFile(atPath: selectedURL.path) else { return nil }
            let stacksRoot = physicsArtifactCacheRoot.appendingPathComponent("mri_atlas_stacks")
            if let directories = try? FileManager.default.contentsOfDirectory(
                at: stacksRoot,
                includingPropertiesForKeys: [.contentModificationDateKey],
                options: [.skipsHiddenFiles]
            ) {
                manifests = directories.map { $0.appendingPathComponent("manifest.json") }.filter {
                    FileManager.default.isReadableFile(atPath: $0.path)
                }
                manifests.sort {
                    let lhs = (try? $0.resourceValues(forKeys: [.contentModificationDateKey])
                        .contentModificationDate) ?? .distantPast
                    let rhs = (try? $1.resourceValues(forKeys: [.contentModificationDateKey])
                        .contentModificationDate) ?? .distantPast
                    return lhs > rhs
                }
            }
        }
        for manifest in manifests {
            if let descriptor = validateMRIAtlasStackManifest(
                manifest,
                selectedSource: selectedURL,
                requireBootstrap: bundledSelection
            ) {
                return descriptor
            }
        }
        return nil
    }

    static func validatedExternalMRISingleAtlasAdmission(
        _ atlasPath: String,
        selectedSourcePath: String
    ) -> MRIValidatedAtlasAdmission? {
        let atlas = URL(fileURLWithPath: atlasPath)
            .standardizedFileURL.resolvingSymlinksInPath()
        let selected = URL(fileURLWithPath: selectedSourcePath)
            .standardizedFileURL.resolvingSymlinksInPath()
        guard let metadata = validateMRIAtlas(
            atlas,
            expectedWidth: nil,
            expectedHeight: nil,
            expectedFrame: nil
        ),
        metadata["sourceClass"] as? String == "external-shearing-box",
        let source = metadata["source"] as? String,
        URL(fileURLWithPath: source)
            .standardizedFileURL.resolvingSymlinksInPath().path
            == selected.path,
        let artifactAdmission = mriArtifactAdmissionFingerprint(
            atlasPath: atlas.path,
            manifestPath: nil,
            dependentPaths: [atlas.path + ".json"]
        ),
        artifactAdmission.atlas.sha256
            == metadata["_validatedAtlasSHA256"] as? String,
        artifactAdmission.dependentArtifacts.first(where: {
            $0.path == URL(fileURLWithPath: atlas.path + ".json")
                .standardizedFileURL.resolvingSymlinksInPath().path
        })?.sha256 == metadata["_validatedMetadataSHA256"] as? String,
        artifactAdmission.atlasBuilder.sha256
            == metadata["_validatedAtlasBuilderSHA256"] as? String,
        artifactAdmission.identityValidator.sha256
            == metadata["_validatedIdentityValidatorSHA256"] as? String else {
            return nil
        }
        return MRIValidatedAtlasAdmission(
            path: atlas.path,
            artifactAdmission: artifactAdmission
        )
    }

    static func validatedExternalMRISingleAtlasPath(
        _ atlasPath: String,
        selectedSourcePath: String
    ) -> String? {
        validatedExternalMRISingleAtlasAdmission(
            atlasPath,
            selectedSourcePath: selectedSourcePath
        )?.path
    }

    private static func validateMRIAtlasStackManifest(
        _ manifest: URL,
        selectedSource: URL?,
        requireBootstrap: Bool
    ) -> MRIAtlasPlaybackDescriptor? {
        guard let data = try? Data(contentsOf: manifest),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              (json["schemaVersion"] as? NSNumber)?.intValue == 3,
              json["model"] as? String == "mri-shearing-box-disk-v1",
              json["interpolation"] as? String == "linear-clamped",
              let sourceClass = json["sourceClass"] as? String,
              ["bootstrap-athena-strat", "external-shearing-box"].contains(sourceClass),
              (requireBootstrap && sourceClass == "bootstrap-athena-strat")
                || (!requireBootstrap && sourceClass == "external-shearing-box"),
              json["scientificPromotion"] as? Bool == false,
              let scientificLabel = json["scientificLabel"] as? String,
              (sourceClass == "bootstrap-athena-strat"
                ? scientificLabel == mriBootstrapScientificLabel
                : scientificLabel.hasPrefix("external data-backed shearing-box;")),
              let initial = json["simulationInitialPerturbation"] as? [String: Any],
              initial["type"] as? String != nil,
              let interpretation = json["sourceInterpretation"] as? [String: Any],
              let radiativePhotosphere = interpretation["radiativePhotosphere"] as? Bool,
              let temperatureIsTeff = interpretation["temperatureIsTeff"] as? Bool,
              radiativePhotosphere == temperatureIsTeff,
              interpretation["activityIsTeff"] as? Bool == false,
              interpretation["globalMorphologyProvided"] as? Bool == false,
              interpretation["activity"] as? String != nil,
              sourceClass != "bootstrap-athena-strat" || validMRIInitialPerturbation(initial),
              sourceClass != "bootstrap-athena-strat" || validMRISourceInterpretation(interpretation),
              json["mappingContract"] as? String == "axisymmetric-local-moments-v1",
              let width = (json["width"] as? NSNumber)?.intValue, width > 0,
              let height = (json["height"] as? NSNumber)?.intValue, height > 0,
              let frames = json["frames"] as? [[String: Any]],
              frames.count >= (sourceClass == "bootstrap-athena-strat" ? 5 : 2),
              let stackBuilder = json["builder"] as? [String: Any],
              stackBuilder["name"] as? String == "build_shearing_box_atlas_stack.py",
              let stackBuilderHash = validSHA256(stackBuilder["scriptSHA256"]),
              let atlasBuilderHash = validSHA256(stackBuilder["atlasBuilderSHA256"]),
              let identityValidatorHash = validSHA256(
                stackBuilder["identityValidatorSHA256"]
              ),
              let activeStackBuilder = try? Data(contentsOf: repositoryRoot.appendingPathComponent(
                "Blackhole/scripts/build_shearing_box_atlas_stack.py"
              )),
              let activeAtlasBuilder = try? Data(contentsOf: repositoryRoot.appendingPathComponent(
                "Blackhole/scripts/build_shearing_box_atlas.py"
              )),
              let activeIdentityValidator = try? Data(contentsOf: repositoryRoot.appendingPathComponent(
                "Blackhole/scripts/mri_scientific_identity.py"
              )),
              stackBuilderHash == sha256Hex(activeStackBuilder),
              atlasBuilderHash == sha256Hex(activeAtlasBuilder),
              identityValidatorHash == sha256Hex(activeIdentityValidator),
              let stackConfig = stackBuilder["config"] as? [String: Any],
              (stackConfig["width"] as? NSNumber)?.intValue == width,
              (stackConfig["height"] as? NSNumber)?.intValue == height,
              stackConfig["mappingContract"] as? String == "axisymmetric-local-moments-v1",
              let activityNormalization = (stackConfig["activityNormalization"] as? NSNumber)?.doubleValue,
              activityNormalization.isFinite, activityNormalization > 0,
              let configuredSourceHashes = stackConfig["sourceSHA256"] as? [String],
              configuredSourceHashes.count == frames.count,
              let configuredSourceOrbits = stackConfig["sourceOrbits"] as? [NSNumber],
              configuredSourceOrbits.count == frames.count else { return nil }
        let stackIdentity: [String: Any]?
        if sourceClass == "external-shearing-box" {
            guard let identity = validMRIStackScientificIdentity(
                json["scientificIdentity"]
            ) else { return nil }
            stackIdentity = identity
        } else {
            guard json["scientificIdentity"] == nil else { return nil }
            stackIdentity = nil
        }
        let manifestTemperatureUnits = (interpretation["temperatureUnits"] as? String)?
            .trimmingCharacters(in: .whitespacesAndNewlines)
        if temperatureIsTeff && (manifestTemperatureUnits?.isEmpty ?? true) {
            return nil
        }
        if sourceClass == "bootstrap-athena-strat" {
            guard let status = json["preparationStatus"] as? [String: Any],
                  status["previewReady"] as? Bool == true,
                  status["scientificPromotion"] as? Bool == false,
                  status["morphologyArtifactGuardPassed"] as? Bool == true,
                  status["arbitraryNoiseInjected"] as? Bool == false,
                  status["scientificLabel"] as? String == mriBootstrapScientificLabel,
                  status["radiativePhotosphere"] as? Bool == false,
                  validMRIInitialPerturbation(status["simulationInitialPerturbation"]) else { return nil }
        } else if json["preparationStatus"] != nil {
            return nil
        }
        var lastTime = -Double.infinity
        var lastOrbit = -Double.infinity
        var resolvedFrames: [String] = []
        var resolvedSidecars: [String] = []
        var expectedArtifactHashes: [String: String] = [:]
        var sourceHashes: [String] = []
        var sourceOrbits: [Double] = []
        var playbackFrames: [MRIAtlasPlaybackFrame] = []
        var framePaths = Set<String>()
        var artifactVersions = Set<String>()
        var frameIdentityHashes: [String] = []
        var snapshotIDs = Set<String>()
        var certifiedTemperatureUnits: String?
        var selectedSourceBound = selectedSource == nil || sourceClass == "bootstrap-athena-strat"
        var selectedSourceSHA256: String?
        // The bundled bootstrap file (data/mri/shearing_box_snapshot.h5) is a
        // byte copy of the newest evolved snapshot, while the stack frames name
        // data/mri/snapshots/*.h5.  Bind it by content, not by path.
        let bootstrapSelectedHash: String? = (sourceClass == "bootstrap-athena-strat")
            ? selectedSource.flatMap { try? Data(contentsOf: $0) }.map { sha256Hex($0) }
            : nil
        for entry in frames {
            guard let frame = stackMember(entry["path"], manifest: manifest),
                  let sidecar = stackMember(entry["sidecarPath"], manifest: manifest),
                  sidecar.path == frame.path + ".json",
                  let time = (entry["time"] as? NSNumber)?.doubleValue,
                  time.isFinite, time >= 0, time <= 1, time > lastTime,
                  let orbit = (entry["orbit"] as? NSNumber)?.doubleValue,
                  orbit.isFinite, orbit > lastOrbit,
                  let artifactVersion = entry["artifactVersion"] as? String,
                  artifactVersion.hasPrefix("mri-atlas-v3-"),
                  frame.deletingPathExtension().lastPathComponent == artifactVersion,
                  framePaths.insert(frame.path).inserted,
                  artifactVersions.insert(artifactVersion).inserted,
                  let expectedAtlasHash = validSHA256(
                    entry["atlasSHA256"]
                  ),
                  let expectedMetadataHash = validSHA256(
                    entry["metadataSHA256"]
                  ),
                  let sourceHash = validSHA256(entry["sourceSHA256"]),
                  let frameMetadata = validateMRIAtlas(
                    frame,
                    expectedWidth: width,
                    expectedHeight: height,
                    expectedFrame: entry
                  ), frameMetadata["sourceClass"] as? String == sourceClass,
                  let frameInterpretation = frameMetadata["sourceInterpretation"] as? [String: Any],
                  frameInterpretation["radiativePhotosphere"] as? Bool == radiativePhotosphere,
                  frameInterpretation["temperatureIsTeff"] as? Bool == temperatureIsTeff,
                  let activity = (frameMetadata["_validatedAxisymmetricActivityLevel"] as? NSNumber)?.doubleValue,
                  activity.isFinite, activity >= 0 else { return nil }
            if sourceClass == "external-shearing-box" {
                guard let stackIdentity,
                      let sourcePath = frameMetadata["source"] as? String,
                      let identity = validExternalMRIScientificIdentity(
                        frameMetadata["scientificIdentity"],
                        sourceURL: URL(fileURLWithPath: sourcePath)
                            .standardizedFileURL.resolvingSymlinksInPath(),
                        sourceSHA256: sourceHash
                      ),
                      let identityHash = validSHA256(
                        identity["identitySHA256"]
                      ),
                      let runIdentityHash = validSHA256(
                        identity["runIdentitySHA256"]
                      ),
                      let stackRunIdentityHash = validSHA256(
                        stackIdentity["runIdentitySHA256"]
                      ),
                      runIdentityHash == stackRunIdentityHash,
                      identity["runIdentityCanonicalJSON"] as? String
                        == stackIdentity["runIdentityCanonicalJSON"] as? String,
                      identity["runID"] as? String
                        == stackIdentity["runID"] as? String,
                      identity["seriesID"] as? String
                        == stackIdentity["seriesID"] as? String,
                      validSHA256(entry["identitySHA256"]) == identityHash,
                      validSHA256(entry["runIdentitySHA256"])
                        == runIdentityHash,
                      entry["seriesID"] as? String
                        == identity["seriesID"] as? String,
                      let snapshotID = identity["snapshotID"] as? String,
                      entry["snapshotID"] as? String == snapshotID,
                      snapshotIDs.insert(snapshotID).inserted,
                      let identityOrbit = (
                        identity["orbitsEvolved"] as? NSNumber
                      )?.doubleValue,
                      identityOrbit.isFinite,
                      abs(identityOrbit - orbit) <= 1.0e-12 else {
                    return nil
                }
                frameIdentityHashes.append(identityHash)
            } else if frameMetadata["scientificIdentity"] != nil
                || entry["identitySHA256"] != nil
                || entry["runIdentitySHA256"] != nil
                || entry["seriesID"] != nil
                || entry["snapshotID"] != nil {
                return nil
            }
            if temperatureIsTeff {
                guard let units = frameInterpretation["temperatureUnits"] as? String,
                      !units.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                      units.trimmingCharacters(in: .whitespacesAndNewlines)
                        == manifestTemperatureUnits,
                      certifiedTemperatureUnits == nil || certifiedTemperatureUnits == units else { return nil }
                certifiedTemperatureUnits = units
            }
            if let selectedSource,
               let sourcePath = frameMetadata["source"] as? String,
               URL(fileURLWithPath: sourcePath).standardizedFileURL.resolvingSymlinksInPath().path
                == selectedSource.standardizedFileURL.resolvingSymlinksInPath().path {
                selectedSourceBound = true
                selectedSourceSHA256 = sourceHash
            } else if let bootstrapSelectedHash, bootstrapSelectedHash == sourceHash {
                selectedSourceSHA256 = sourceHash
            }
            lastTime = time
            lastOrbit = orbit
            resolvedFrames.append(frame.path)
            resolvedSidecars.append(sidecar.path)
            expectedArtifactHashes[frame.path] = expectedAtlasHash
            expectedArtifactHashes[sidecar.path] = expectedMetadataHash
            sourceHashes.append(sourceHash)
            sourceOrbits.append(orbit)
            playbackFrames.append(MRIAtlasPlaybackFrame(time: time, orbit: orbit, activity: activity))
        }
        guard selectedSourceBound, sourceHashes == configuredSourceHashes else { return nil }
        guard sourceOrbits == configuredSourceOrbits.map(\.doubleValue),
              (frames.first?["time"] as? NSNumber)?.doubleValue == 0.0,
              (frames.last?["time"] as? NSNumber)?.doubleValue == 1.0 else { return nil }
        if sourceClass == "external-shearing-box" {
            guard let stackIdentity,
                  let stackRunHash = validSHA256(
                    stackIdentity["runIdentitySHA256"]
                  ),
                  validSHA256(stackConfig["runIdentitySHA256"])
                    == stackRunHash,
                  stackConfig["seriesID"] as? String
                    == stackIdentity["seriesID"] as? String,
                  stackConfig["frameIdentitySHA256"] as? [String]
                    == frameIdentityHashes,
                  selectedSource == nil || selectedSourceSHA256 != nil else {
                return nil
            }
        } else if stackConfig["runIdentitySHA256"] != nil
            || stackConfig["seriesID"] != nil
            || stackConfig["frameIdentitySHA256"] != nil {
            return nil
        }
        guard let firstFrame = resolvedFrames.first,
              let artifactAdmission = mriArtifactAdmissionFingerprint(
                atlasPath: firstFrame,
                manifestPath: manifest.path,
                dependentPaths: resolvedFrames + resolvedSidecars
              ),
              artifactAdmission.manifest?.sha256 == sha256Hex(data),
              artifactAdmission.atlasBuilder.sha256 == atlasBuilderHash,
              artifactAdmission.stackBuilder.sha256 == stackBuilderHash,
              artifactAdmission.identityValidator.sha256
                == identityValidatorHash else { return nil }
        let admittedDataArtifacts = [artifactAdmission.atlas]
            + artifactAdmission.dependentArtifacts
        guard admittedDataArtifacts.count == expectedArtifactHashes.count,
              admittedDataArtifacts.allSatisfy({
                expectedArtifactHashes[$0.path] == $0.sha256
              }) else { return nil }
        return MRIAtlasPlaybackDescriptor(
            manifest: artifactAdmission.manifest?.path ?? manifest.path,
            firstFrame: artifactAdmission.atlas.path,
            sourceClass: sourceClass,
            mappingContract: "axisymmetric-local-moments-v1",
            scientificPromotion: false,
            radiativePhotosphere: radiativePhotosphere,
            temperatureIsTeff: temperatureIsTeff,
            temperatureUnits: certifiedTemperatureUnits,
            selectedSourceSHA256: selectedSourceSHA256,
            runIdentitySHA256: validSHA256(
                stackIdentity?["runIdentitySHA256"]
            ),
            artifactAdmission: artifactAdmission,
            frames: playbackFrames
        )
    }

    static func manifestSearchPaths() -> [String] {
        var paths = [
            repositoryRoot.appendingPathComponent("docs/realism/gui_option_manifest_v1.json").path
        ]
        if let bundleResource = Bundle.main.resourceURL {
            paths.append(bundleResource.appendingPathComponent("gui_option_manifest_v1.json").path)
        }
        return paths
    }

    private static func findRepositoryRoot(startingAt start: URL) -> URL? {
        var current = start.hasDirectoryPath ? start : start.deletingLastPathComponent()
        for _ in 0..<12 {
            if let root = validateRepositoryRoot(current) {
                return root
            }
            let parent = current.deletingLastPathComponent()
            if parent.path == current.path {
                break
            }
            current = parent
        }
        return nil
    }

    private static func validateRepositoryRoot(_ url: URL) -> URL? {
        let script = url.appendingPathComponent("Blackhole/run_pipeline.sh").path
        let manifest = url.appendingPathComponent("docs/realism/gui_option_manifest_v1.json").path
        guard FileManager.default.isExecutableFile(atPath: script),
              FileManager.default.fileExists(atPath: manifest) else {
            return nil
        }
        return url
    }
}

enum ObserverMode: String, CaseIterable, Identifiable {
    case eye
    case camera

    var id: String { rawValue }

    var title: String {
        switch self {
        case .eye: return "Human Eye"
        case .camera: return "Camera"
        }
    }
}

enum BlackHoleMetric: String, CaseIterable, Identifiable {
    case schwarzschild
    case kerr

    var id: String { rawValue }

    var title: String {
        switch self {
        case .schwarzschild: return "Schwarzschild"
        case .kerr: return "Kerr"
        }
    }
}

enum RenderQuality: String, CaseIterable, Identifiable {
    case preview
    case hq

    var id: String { rawValue }
}

enum ExposureControlGranularity: String, CaseIterable, Identifiable {
    case stops
    case fine

    var id: String { rawValue }

    var title: String {
        switch self {
        case .stops: return "Stops"
        case .fine: return "Fine"
        }
    }
}

enum RenderSampling: String, CaseIterable, Identifiable {
    case one = "1"
    case two = "2"
    case four = "4"

    var id: String { rawValue }

    var title: String {
        switch self {
        case .one: return "1x"
        case .two: return "2x"
        case .four: return "4x"
        }
    }

    var detail: String {
        switch self {
        case .one: return "fast"
        case .two: return "balanced"
        case .four: return "clean"
        }
    }
}

enum RayBundleMode: String, CaseIterable, Identifiable {
    case off
    case on
    case jacobian

    var id: String { rawValue }

    var title: String {
        switch self {
        case .off: return "Off"
        case .on: return "Bundle"
        case .jacobian: return "Jacobian"
        }
    }
}

enum OutputAspect: String, CaseIterable, Identifiable {
    case hd
    case square
    case small
    case custom

    var id: String { rawValue }

    var title: String {
        switch self {
        case .hd: return "1536 x 864"
        case .square: return "1024 x 1024"
        case .small: return "768 x 432"
        case .custom: return "Custom"
        }
    }

    func size(customWidth: Int, customHeight: Int) -> (width: Int, height: Int) {
        switch self {
        case .hd: return (1536, 864)
        case .square: return (1024, 1024)
        case .small: return (768, 432)
        case .custom:
            return (max(64, customWidth), max(64, customHeight))
        }
    }
}

enum CameraExposureProgram: String, CaseIterable, Identifiable {
    case manual
    case auto
    case aperturePriority
    case shutterPriority
    case fixedEV

    var id: String { rawValue }

    var title: String {
        switch self {
        case .manual: return "M"
        case .auto: return "Auto"
        case .aperturePriority: return "Av"
        case .shutterPriority: return "Tv"
        case .fixedEV: return "EV"
        }
    }

    var summary: String {
        switch self {
        case .manual: return "Manual photographic exposure: aperture, shutter, and ISO are explicit."
        case .auto: return "Automatic exposure with camera optics still visible for focus and diffraction."
        case .aperturePriority: return "Aperture-led workflow: f-number stays explicit, exposure uses auto plus EV compensation."
        case .shutterPriority: return "Shutter-led workflow: shutter/ISO stay explicit, exposure uses auto plus EV compensation."
        case .fixedEV: return "Fixed exposure value audit path for repeatable brightness comparisons."
        }
    }
}

enum EyePhotometricMode: String, CaseIterable, Identifiable {
    case auto
    case on
    case off

    var id: String { rawValue }
}

enum CameraPhotonNoiseMode: String, CaseIterable, Identifiable {
    case auto
    case on
    case off

    var id: String { rawValue }
}

enum CameraStopTables {
    static let fNumbers = [1.4, 2.0, 2.8, 4.0, 5.6, 8.0, 11.0, 16.0, 22.0]
    static let isoValues = [100.0, 200.0, 400.0, 800.0, 1600.0, 3200.0, 6400.0, 12800.0]
    static let shutters = ["1/1000", "1/500", "1/250", "1/125", "1/60", "1/30", "1/15", "1/8", "1/4", "1/2", "1"]

    static func nearestIndex(_ value: Double, in values: [Double]) -> Double {
        guard let best = values.enumerated().min(by: { abs($0.element - value) < abs($1.element - value) }) else {
            return 0
        }
        return Double(best.offset)
    }

    static func shutterIndex(_ value: String) -> Double {
        if let exact = shutters.firstIndex(of: value) {
            return Double(exact)
        }
        return Double(shutters.firstIndex(of: "1/60") ?? 4)
    }
}
