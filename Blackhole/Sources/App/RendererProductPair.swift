import CryptoKit
import Darwin
import Foundation

enum RendererProductPairContract {
    static let manifestSchema = "blackhole-renderer-product-pair-v1"
    static let manifestFileName = "renderer_product_pair_v1.json"
    static let metalLibraryLoadPolicy = "executable-adjacent-v1"
    static let productPairPolicy = "adjacent-sha256-manifest-v1"
    static let sourceSelection = "renderer-product-pair-xcfilelist-v1"
    static let atlasStackProtocol = "schema-v3-linear-clamped-axisymmetric-local-moments-v1"
    static let serveTimeProtocol = "time-phase-seq-fast-v1"
    static let scienceLedgerSchema = "blackhole-scientific-promotion-ledger-v1"
    static let scienceSignatureSchema = "blackhole-science-admission-signature-v1"
    static let scienceResolvedConfigSchema = "blackhole-scientific-resolved-config-v1"
    static let scienceArchitectKeyID = "blackhole-science-architect-v1"
    static let scienceArchitectPublicKeyHex =
        "473e0652ef05ce7dc2570bfb1b16244707b7c17b69a1da7b70c4cd03ae8a03b5"
    static let paperGradeClaimProfile =
        "analytic-thin-schwarzschild-static-v1"
    static let paperGradeRadialWindow =
        "finite-r_out-outer-20-percent-smoothstep-flux-taper-v1"
    static let paperGradeEmissionAngularLaw =
        "flux-normalized-linear-limb-0.5-plus-0.75-mu-v1"
    static let paperGradeScopedAllowedClaim =
        "Scoped only to one safe-precise Release render of a Schwarzschild (chi=0) " +
        "Page--Thorne/Novikov--Thorne razor-thin equatorial disk on a finite outer " +
        "annulus with its implemented outer-20%-smoothstep flux taper and " +
        "flux-normalized linear limb law (0.5 + 0.75 mu), a static instantaneous " +
        "fast-light observer, circular source orbital scale 1, no radial/turbulent/" +
        "procedural/volumetric/returning/polarized/camera/cinematic effects, and " +
        "linear fixed-EV0 collision64 plus HDR32 provenance; this is not " +
        "whole-renderer promotion."
}

struct RendererProductPairManifest: Decodable {
    let schema: String
    let executableFileName: String
    let executableSHA256: String
    let metalLibraryFileName: String
    let metalLibrarySHA256: String
    let metalLibraryLoadPolicy: String
    let productPairPolicy: String
    let metalMathMode: String
    let atlasStackProtocol: String
    let serveTimeProtocol: String
    let sourceSelection: String
    let sourceFileCount: Int
    let sourceAggregateSHA256: String
}

struct VerifiedRendererProductPair {
    let executableURL: URL
    let manifestURL: URL
    let metalLibraryURL: URL
    let manifest: RendererProductPairManifest
    let manifestSHA256: String
    let executableSHA256: String
    let metalLibrarySHA256: String
    let metalLibraryData: Data
}

private struct SecureOwnedFileSnapshot {
    let data: Data
    let device: dev_t
    let inode: ino_t
    let size: Int
    let owner: uid_t
    let mode: mode_t
}

/// Open a regular file without following the leaf symlink, copy every byte
/// into owned Data, and prove identity/size/timestamps did not change across
/// the read. Callers separately enforce canonical parent-component policy.
private func secureOwnedRegularFileSnapshot(
    path: String,
    maximumBytes: Int,
    label: String
) throws -> SecureOwnedFileSnapshot {
    let descriptor = Darwin.open(
        path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC
    )
    guard descriptor >= 0 else {
        throw NSError(
            domain: "Blackhole.SecureFileSnapshot",
            code: 1,
            userInfo: [
                NSLocalizedDescriptionKey:
                    "\(label) cannot be opened without following symlinks",
            ]
        )
    }
    defer { Darwin.close(descriptor) }
    var before = stat()
    guard fstat(descriptor, &before) == 0,
          (before.st_mode & S_IFMT) == S_IFREG,
          before.st_size > 0,
          before.st_size <= off_t(maximumBytes) else {
        throw NSError(
            domain: "Blackhole.SecureFileSnapshot",
            code: 2,
            userInfo: [
                NSLocalizedDescriptionKey:
                    "\(label) is not a bounded non-empty regular file",
            ]
        )
    }
    var owned = Data()
    owned.reserveCapacity(Int(before.st_size))
    var buffer = [UInt8](repeating: 0, count: 1024 * 1024)
    while true {
        let count: Int = buffer.withUnsafeMutableBytes { bytes in
            while true {
                let result = Darwin.read(
                    descriptor, bytes.baseAddress, bytes.count
                )
                if result < 0 && errno == EINTR { continue }
                return result
            }
        }
        guard count >= 0 else {
            throw NSError(
                domain: "Blackhole.SecureFileSnapshot",
                code: 3,
                userInfo: [
                    NSLocalizedDescriptionKey:
                        "\(label) failed while copying owned bytes",
                ]
            )
        }
        if count == 0 { break }
        guard owned.count <= maximumBytes - count else {
            throw NSError(
                domain: "Blackhole.SecureFileSnapshot",
                code: 4,
                userInfo: [
                    NSLocalizedDescriptionKey:
                        "\(label) exceeded its byte bound while being read",
                ]
            )
        }
        buffer.withUnsafeBytes { bytes in
            guard let base = bytes.bindMemory(to: UInt8.self).baseAddress else {
                return
            }
            owned.append(base, count: count)
        }
    }
    var after = stat()
    guard fstat(descriptor, &after) == 0,
          before.st_dev == after.st_dev,
          before.st_ino == after.st_ino,
          before.st_size == after.st_size,
          before.st_mtimespec.tv_sec == after.st_mtimespec.tv_sec,
          before.st_mtimespec.tv_nsec == after.st_mtimespec.tv_nsec,
          before.st_ctimespec.tv_sec == after.st_ctimespec.tv_sec,
          before.st_ctimespec.tv_nsec == after.st_ctimespec.tv_nsec,
          owned.count == Int(after.st_size) else {
        throw NSError(
            domain: "Blackhole.SecureFileSnapshot",
            code: 5,
            userInfo: [
                NSLocalizedDescriptionKey:
                    "\(label) changed identity, size, or timestamps while read",
            ]
        )
    }
    return SecureOwnedFileSnapshot(
        data: owned,
        device: after.st_dev,
        inode: after.st_ino,
        size: owned.count,
        owner: after.st_uid,
        mode: after.st_mode
    )
}

struct ScientificAdmissionMetadata {
    var requested: Bool = false
    var certification: String = "none"
    var status: String = "NOT_REQUESTED"
    var claimProfile: String = ""
    var ledgerPath: String = ""
    var ledgerSHA256: String = ""
    var signaturePath: String = ""
    var signatureSHA256: String = ""
    var signatureSchema: String = ""
    var signatureAlgorithm: String = ""
    var signatureKeyID: String = ""
    var productPairManifestSHA256: String = ""
    var executableSHA256: String = ""
    var metalLibrarySHA256: String = ""
    var rendererSourceFileCount: Int = 0
    var rendererSourceAggregateSHA256: String = ""
    var resolvedConfigSHA256: String = ""
    var resolvedConfigSchema: String = ""
    var packedParamsSchema: String = ""
    var packedParamsFieldCount: Int = 0
    var packedParamsCanonicalSHA256: String = ""
    var scopedAllowedClaim: String = ""
    var sourceRadialWindow: String = ""
    var emissionAngularLaw: String = ""
    var evidenceCount: Int = 0
    var fullRendererPromotion: Bool = false
    var wholeRendererPromotionAllowed: Bool = false

    static let notRequested = ScientificAdmissionMetadata()
}

struct ScientificAdmissionRequest {
    let certification: String
    let ledgerPath: String
    let signaturePath: String
    let claimProfile: String
    let candidateOnly: Bool

    var isPaperGrade: Bool { certification == "paper-grade" }

    private static let valueOptions: Set<String> = [
        "--science-certification", "--promotion-ledger",
        "--science-evidence-signature", "--claim-profile",
        "--width", "--height", "--preset",
        "--output", "--image-out", "--hdr-out",
        "--metric", "--spin", "--h", "--maxSteps",
        "--kerr-substeps", "--kerr-tol", "--kerr-escape-mult",
        "--kerr-radial-scale", "--kerr-azimuth-scale",
        "--kerr-impact-scale",
        "--camX", "--camY", "--camZ", "--fov", "--roll",
        "--rcp", "--diskH", "--observer-frame",
        "--disk-mode", "--disk-model", "--disk-time",
        "--disk-orbital-boost", "--disk-orbital-boost-inner",
        "--disk-orbital-boost-outer", "--disk-radial-drift",
        "--disk-radial-drift-inner", "--disk-radial-drift-outer",
        "--disk-turbulence", "--disk-turbulence-inner",
        "--disk-turbulence-outer", "--disk-flow-step",
        "--disk-flow-steps", "--disk-rt-steps",
        "--mdot-edd", "--eta", "--fcol",
        "--disk-plunge-floor", "--thick-scale",
        "--disk-returning-rad", "--disk-return-bounces",
        "--disk-precision-texture", "--disk-precision-clouds",
        "--disk-cloud-coverage", "--disk-cloud-optical-depth",
        "--disk-cloud-porosity", "--disk-cloud-shadow-strength",
        "--disk-scattering-albedo", "--disk-spectral-volume",
        "--visible-mode", "--visible-policy",
        "--visible-emission-model", "--teff-model", "--bh-mass",
        "--mdot", "--r-in", "--thin-photosphere",
        "--corona-layer", "--disk-polarized-rt",
        "--disk-faraday-rot", "--disk-faraday-conv",
        "--grmhd-covariant-transfer", "--ray-bundle",
        "--ray-bundle-jacobian", "--tile-size", "--trace-inflight",
        "--presentation-mode", "--look", "--realism-profile",
        "--realism-debug", "--background", "--dither",
        "--exposure-mode", "--exposure-ev", "--exposure",
        "--compose-precision", "--camera-model", "--camera-profile",
        "--camera-psf-sigma", "--camera-read-noise",
        "--camera-shot-noise", "--camera-flare",
        "--camera-bloom", "--camera-bloom-radius",
        "--lens-mist", "--lens-noise", "--camera-nd",
        "--camera-dof-strength", "--camera-diffraction",
        "--camera-photon-noise", "--motion-blur-samples",
        "--motion-blur-time-lapse", "--taa-samples", "--downsample",
        "--trace-hdr-direct",
    ]

    private static let flagOptions: Set<String> = [
        "--debug", "--hdr-intermediate",
        "--print-science-admission-candidate",
    ]
    private static let requiredExecutionFlags: Set<String> = [
        "--debug", "--hdr-intermediate",
    ]

    private static let requiredExactValues: [String: String] = [
        "--science-certification": "paper-grade",
        "--claim-profile": RendererProductPairContract.paperGradeClaimProfile,
        "--metric": "schwarzschild",
        "--spin": "0",
        "--observer-frame": "static",
        "--disk-mode": "thin",
        "--disk-model": "flow",
        "--teff-model": "nt",
        "--presentation-mode": "scientific",
        "--look": "linear",
        "--realism-profile": "physical",
        "--exposure-mode": "fixed",
        "--exposure-ev": "0",
        "--background": "off",
    ]

    private static func error(_ code: Int, _ message: String) -> NSError {
        NSError(
            domain: "Blackhole.ScientificAdmission.Arguments",
            code: code,
            userInfo: [NSLocalizedDescriptionKey: message]
        )
    }

    private static func normalizedExactValue(
        option: String,
        value: String
    ) -> String {
        switch option {
        case "--spin", "--exposure-ev":
            guard let number = Double(value), number.isFinite else {
                return value.lowercased()
            }
            return number == 0.0 ? "0" : String(number)
        default:
            return value.lowercased()
        }
    }

    static func parse(arguments: [String]) throws -> ScientificAdmissionRequest {
        let scienceOptionNames = [
            "--science-certification", "--promotion-ledger",
            "--science-evidence-signature", "--claim-profile",
        ]
        if let equalsAlias = arguments.first(where: { token in
            scienceOptionNames.contains {
                token.hasPrefix($0 + "=")
            }
        }) {
            throw error(
                13,
                "science admission rejects --option=value aliases: \(equalsAlias)"
            )
        }
        let certificationIndices = arguments.indices.filter {
            arguments[$0] == "--science-certification"
        }
        let candidateIndices = arguments.indices.filter {
            arguments[$0] == "--print-science-admission-candidate"
        }
        guard candidateIndices.count <= 1 else {
            throw error(
                14,
                "duplicate --print-science-admission-candidate is forbidden"
            )
        }
        let candidateOnly = candidateIndices.count == 1
        guard certificationIndices.count <= 1 else {
            throw error(1, "duplicate --science-certification is forbidden")
        }
        let auxiliaryNames = [
            "--promotion-ledger", "--science-evidence-signature",
            "--claim-profile",
        ]
        let auxiliaryPresent = auxiliaryNames.contains {
            arguments.contains($0)
        }
        guard let certificationIndex = certificationIndices.first else {
            if auxiliaryPresent || candidateOnly {
                throw error(
                    2,
                    "science candidate/ledger/signature/claim options require " +
                    "--science-certification paper-grade"
                )
            }
            return ScientificAdmissionRequest(
                certification: "none",
                ledgerPath: "",
                signaturePath: "",
                claimProfile: "",
                candidateOnly: false
            )
        }
        guard certificationIndex + 1 < arguments.count,
              !arguments[certificationIndex + 1].hasPrefix("--") else {
            throw error(3, "--science-certification requires a value")
        }
        let certification = arguments[certificationIndex + 1].lowercased()
        if certification == "none" || certification == "off" {
            if auxiliaryPresent {
                throw error(
                    4,
                    "science ledger/signature/claim options are forbidden when " +
                    "certification is off"
                )
            }
            if candidateOnly {
                throw error(
                    15,
                    "science admission candidate is forbidden when certification is off"
                )
            }
            return ScientificAdmissionRequest(
                certification: "none",
                ledgerPath: "",
                signaturePath: "",
                claimProfile: "",
                candidateOnly: false
            )
        }
        guard certification == "paper-grade" else {
            throw error(
                5,
                "unknown --science-certification \(certification); use none|off|paper-grade"
            )
        }

        var parsedValues = [String: String]()
        var seenOptions = Set<String>()
        var index = arguments.first?.hasPrefix("--") == true ? 0 : 1
        while index < arguments.count {
            let token = arguments[index]
            guard token.hasPrefix("--"), !token.contains("=") else {
                throw error(
                    6,
                    "paper-grade certification rejects positional arguments and " +
                    "--option=value syntax: \(token)"
                )
            }
            guard valueOptions.contains(token) || flagOptions.contains(token) else {
                throw error(
                    7,
                    "paper-grade certification rejects unrecognized, aliased, or " +
                    "out-of-scope option \(token)"
                )
            }
            guard seenOptions.insert(token).inserted else {
                throw error(
                    8,
                    "paper-grade certification forbids duplicate option \(token)"
                )
            }
            if valueOptions.contains(token) {
                guard index + 1 < arguments.count,
                      !arguments[index + 1].hasPrefix("--") else {
                    throw error(9, "\(token) requires exactly one value")
                }
                parsedValues[token] = arguments[index + 1]
                index += 2
            } else {
                index += 1
            }
        }

        for (option, expected) in requiredExactValues {
            guard let value = parsedValues[option],
                  normalizedExactValue(option: option, value: value) ==
                    normalizedExactValue(option: option, value: expected) else {
                throw error(
                    10,
                    "paper-grade claim requires explicit \(option) \(expected)"
                )
            }
        }
        for requiredFlag in requiredExecutionFlags
        where !seenOptions.contains(requiredFlag) {
            throw error(
                11,
                "paper-grade claim requires explicit \(requiredFlag)"
            )
        }
        guard let claimProfile = parsedValues["--claim-profile"] else {
            throw error(
                12,
                "paper-grade certification requires a claim profile"
            )
        }
        if candidateOnly {
            guard parsedValues["--promotion-ledger"] == nil,
                  parsedValues["--science-evidence-signature"] == nil else {
                throw error(
                    16,
                    "unadmitted candidate mode forbids ledger and signature inputs"
                )
            }
            return ScientificAdmissionRequest(
                certification: certification,
                ledgerPath: "",
                signaturePath: "",
                claimProfile: claimProfile,
                candidateOnly: true
            )
        }
        guard let ledgerPath = parsedValues["--promotion-ledger"],
              let signaturePath =
                parsedValues["--science-evidence-signature"] else {
            throw error(
                17,
                "paper-grade admission requires promotion ledger and detached signature"
            )
        }
        return ScientificAdmissionRequest(
            certification: certification,
            ledgerPath: ledgerPath,
            signaturePath: signaturePath,
            claimProfile: claimProfile,
            candidateOnly: false
        )
    }
}

private struct ScientificPromotionProduct: Decodable {
    let buildConfiguration: String
    let manifestPath: String
    let manifestSHA256: String
    let executablePath: String
    let executableSHA256: String
    let metalLibraryPath: String
    let metalLibrarySHA256: String
    let metalLibraryLoadPolicy: String
    let productPairPolicy: String
    let metalMathMode: String
    let sourceSelection: String
    let sourceFileCount: Int
    let sourceAggregateSHA256: String
}

private struct ScientificPromotionEvidence: Decodable {
    let id: String
    let path: String
    let sha256: String
    let status: String
    let claimProfile: String
}

private struct ScientificPromotionLedger: Decodable {
    let schema: String
    let status: String
    let claimProfile: String
    let scientificPromotionPassed: Bool
    let fullRendererPromotion: Bool
    let wholeRendererPromotionAllowed: Bool
    let allowedResolvedConfigSHA256: String
    let scopedAllowedClaim: String
    let product: ScientificPromotionProduct
    let evidence: [ScientificPromotionEvidence]
}

private struct ScientificAdmissionSignature: Decodable {
    let schema: String
    let algorithm: String
    let keyID: String
    let ledgerSHA256: String
    let signatureBase64: String
}

enum ScientificAdmissionVerifier {
    private static let maximumLedgerBytes = 512 * 1024
    private static let maximumSignatureBytes = 16 * 1024
    private static let maximumEvidenceBytes = 64 * 1024 * 1024
    private static let maximumTotalEvidenceBytes = 512 * 1024 * 1024
    private static let authorityStoreVersion = "v1"
    private static let mandatoryEvidenceIDs: Set<String> = [
        "SCHWARZSCHILD_GEODESIC_REFERENCE",
        "SCHWARZSCHILD_GEODESIC_CONVERGENCE",
        "NULL_TERMINAL_LEDGER",
        "NT_FLUX_SIM5",
        "NT_LUMINOSITY_SIM5",
        "NT_OBSERVER_SPECTRUM_EXTERNAL",
        "INTRINSIC_SOURCE_OBSERVER_INDEPENDENCE",
        "SCIENTIFIC_RAW_PURITY",
        "NT_CORRECTION_DOMAIN_NO_FALLBACK",
        "FINITE_ANNULUS_LIMB_LAW_REFERENCE",
        "RELEASE_PRODUCT_REPRODUCIBILITY",
    ]

    private static let ledgerKeys: Set<String> = [
        "schema", "status", "claimProfile", "scientificPromotionPassed",
        "fullRendererPromotion", "wholeRendererPromotionAllowed",
        "allowedResolvedConfigSHA256", "scopedAllowedClaim", "product",
        "evidence",
    ]
    private static let productKeys: Set<String> = [
        "buildConfiguration", "manifestPath", "manifestSHA256",
        "executablePath", "executableSHA256", "metalLibraryPath",
        "metalLibrarySHA256", "metalLibraryLoadPolicy", "productPairPolicy",
        "metalMathMode", "sourceSelection", "sourceFileCount",
        "sourceAggregateSHA256",
    ]
    private static let evidenceKeys: Set<String> = [
        "id", "path", "sha256", "status", "claimProfile",
    ]
    private static let signatureKeys: Set<String> = [
        "schema", "algorithm", "keyID", "ledgerSHA256", "signatureBase64",
    ]

    private static func error(_ code: Int, _ message: String) -> NSError {
        NSError(
            domain: "Blackhole.ScientificAdmission",
            code: code,
            userInfo: [NSLocalizedDescriptionKey: message]
        )
    }

    private static func sha256Hex(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    private static func isLowercaseSHA256(_ value: String) -> Bool {
        value.utf8.count == 64 && value.utf8.allSatisfy {
            (48...57).contains($0) || (97...102).contains($0)
        }
    }

    private static func canonicalRegularFile(
        path: String,
        maximumBytes: Int,
        label: String
    ) throws -> (url: URL, data: Data) {
        guard !path.isEmpty, NSString(string: path).isAbsolutePath else {
            throw error(20, "\(label) path must be absolute")
        }
        let inputURL = URL(fileURLWithPath: path, isDirectory: false)
        let standardizedURL = inputURL.standardizedFileURL
        guard standardizedURL.path == path,
              standardizedURL.resolvingSymlinksInPath().path == path else {
            throw error(
                21,
                "\(label) path must be canonical and contain no symbolic-link component"
            )
        }
        let values = try standardizedURL.resourceValues(
            forKeys: [
                .isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey,
            ]
        )
        guard values.isRegularFile == true,
              values.isSymbolicLink != true,
              let size = values.fileSize,
              size > 0,
              size <= maximumBytes else {
            throw error(
                22,
                "\(label) must be a non-empty non-symlink regular file no larger " +
                "than \(maximumBytes) bytes"
            )
        }
        var status = stat()
        guard lstat(path, &status) == 0,
              (status.st_mode & S_IFMT) == S_IFREG else {
            throw error(23, "\(label) failed the non-symlink regular-file lstat gate")
        }
        let snapshot = try secureOwnedRegularFileSnapshot(
            path: path,
            maximumBytes: maximumBytes,
            label: label
        )
        let data = snapshot.data
        guard data.count == size, !data.isEmpty, data.count <= maximumBytes else {
            throw error(24, "\(label) changed while being read")
        }
        let postValues = try standardizedURL.resourceValues(
            forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey]
        )
        guard postValues.isRegularFile == true,
              postValues.isSymbolicLink != true,
              postValues.fileSize == size else {
            throw error(25, "\(label) changed identity or size while being read")
        }
        return (standardizedURL, data)
    }

    private static func requireAuthorityStorePath(
        _ url: URL,
        directory: String,
        leaf: String,
        label: String
    ) throws {
        let home = FileManager.default.homeDirectoryForCurrentUser
            .standardizedFileURL
        guard home.resolvingSymlinksInPath().path == home.path else {
            throw error(
                41,
                "current-user home directory contains a symbolic-link component"
            )
        }
        var expectedDirectory = home
        for component in [
            "Library", "Application Support", "Blackhole",
            "ScienceCertification", authorityStoreVersion, directory,
        ] {
            var directoryStatus = stat()
            guard lstat(expectedDirectory.path, &directoryStatus) == 0,
                  (directoryStatus.st_mode & S_IFMT) == S_IFDIR,
                  directoryStatus.st_uid == geteuid(),
                  (directoryStatus.st_mode &
                    mode_t(S_IWGRP | S_IWOTH)) == 0 else {
                throw error(
                    44,
                    "every science authority-store directory from the current " +
                    "user home downward must be current-user owned, non-symlink, " +
                    "and not group/world writable: \(expectedDirectory.path)"
                )
            }
            expectedDirectory = expectedDirectory
                .appendingPathComponent(component, isDirectory: true)
                .standardizedFileURL
        }
        var finalDirectoryStatus = stat()
        guard lstat(expectedDirectory.path, &finalDirectoryStatus) == 0,
              (finalDirectoryStatus.st_mode & S_IFMT) == S_IFDIR,
              finalDirectoryStatus.st_uid == geteuid(),
              (finalDirectoryStatus.st_mode &
                mode_t(S_IWGRP | S_IWOTH)) == 0 else {
            throw error(
                45,
                "science authority-store leaf directory must be current-user " +
                "owned, non-symlink, and not group/world writable: " +
                expectedDirectory.path
            )
        }
        guard expectedDirectory.resolvingSymlinksInPath().path ==
                expectedDirectory.path,
              url.deletingLastPathComponent().path ==
                expectedDirectory.path,
              url.lastPathComponent == leaf else {
            throw error(
                42,
                "\(label) must be the content-addressed current-user authority " +
                "store file \(expectedDirectory.path)/\(leaf)"
            )
        }
        var status = stat()
        guard lstat(url.path, &status) == 0,
              status.st_uid == geteuid(),
              (status.st_mode & mode_t(S_IWGRP | S_IWOTH)) == 0 else {
            throw error(
                43,
                "\(label) must be current-user owned and not group/world writable " +
                "in the science certification authority store"
            )
        }
    }

    private static func exactObject(
        _ value: Any,
        keys: Set<String>,
        label: String
    ) throws -> [String: Any] {
        guard let object = value as? [String: Any],
              Set(object.keys) == keys else {
            throw error(26, "\(label) JSON key set does not match its exact schema")
        }
        return object
    }

    private static func validateExactJSONShapes(
        ledgerData: Data,
        signatureData: Data
    ) throws {
        let ledgerValue = try JSONSerialization.jsonObject(
            with: ledgerData, options: []
        )
        let ledgerObject = try exactObject(
            ledgerValue, keys: ledgerKeys, label: "promotion ledger"
        )
        _ = try exactObject(
            ledgerObject["product"] as Any,
            keys: productKeys,
            label: "promotion ledger product"
        )
        guard let evidence = ledgerObject["evidence"] as? [Any] else {
            throw error(27, "promotion ledger evidence must be an array")
        }
        for (index, item) in evidence.enumerated() {
            _ = try exactObject(
                item,
                keys: evidenceKeys,
                label: "promotion ledger evidence[\(index)]"
            )
        }

        let signatureValue = try JSONSerialization.jsonObject(
            with: signatureData, options: []
        )
        _ = try exactObject(
            signatureValue,
            keys: signatureKeys,
            label: "science signature"
        )
    }

    private static func validateDetachedSignature(
        ledgerData: Data,
        signature: ScientificAdmissionSignature
    ) throws {
        let ledgerSHA256 = sha256Hex(ledgerData)
        guard signature.schema ==
                RendererProductPairContract.scienceSignatureSchema,
              signature.algorithm == "Ed25519",
              signature.keyID ==
                RendererProductPairContract.scienceArchitectKeyID,
              signature.ledgerSHA256 == ledgerSHA256,
              isLowercaseSHA256(signature.ledgerSHA256),
              let signatureData = Data(
                base64Encoded: signature.signatureBase64
              ),
              signatureData.count == 64,
              signatureData.base64EncodedString() ==
                signature.signatureBase64 else {
            throw error(28, "science signature envelope contract mismatch")
        }
        var publicKeyBytes = Data()
        publicKeyBytes.reserveCapacity(32)
        let publicKeyHex =
            RendererProductPairContract.scienceArchitectPublicKeyHex
        var index = publicKeyHex.startIndex
        while index < publicKeyHex.endIndex {
            let next = publicKeyHex.index(index, offsetBy: 2)
            guard let byte = UInt8(publicKeyHex[index..<next], radix: 16) else {
                throw error(29, "compiled science architect public key is invalid")
            }
            publicKeyBytes.append(byte)
            index = next
        }
        let publicKey = try Curve25519.Signing.PublicKey(
            rawRepresentation: publicKeyBytes
        )
        guard publicKey.isValidSignature(signatureData, for: ledgerData) else {
            throw error(
                30,
                "detached Ed25519 signature does not authenticate the exact " +
                "promotion-ledger bytes"
            )
        }
    }

    private static func validateLedgerProduct(
        _ product: ScientificPromotionProduct,
        pair: VerifiedRendererProductPair
    ) throws {
#if DEBUG
        throw error(
            49,
            "paper-grade admission is compile-time disabled in DEBUG builds"
        )
#endif
        let manifest = pair.manifest
        guard product.buildConfiguration == "Release",
              product.manifestPath == pair.manifestURL.path,
              product.manifestSHA256 == pair.manifestSHA256,
              product.executablePath == pair.executableURL.path,
              product.executableSHA256 == pair.executableSHA256,
              product.metalLibraryPath == pair.metalLibraryURL.path,
              product.metalLibrarySHA256 == pair.metalLibrarySHA256,
              product.metalLibraryLoadPolicy ==
                RendererProductPairContract.metalLibraryLoadPolicy,
              product.productPairPolicy ==
                RendererProductPairContract.productPairPolicy,
              product.metalMathMode == "safe-precise",
              compiledMetalMathMode == "safe-precise",
              manifest.metalMathMode == "safe-precise",
              product.sourceSelection ==
                RendererProductPairContract.sourceSelection,
              product.sourceFileCount == manifest.sourceFileCount,
              product.sourceAggregateSHA256 ==
                manifest.sourceAggregateSHA256,
              product.sourceFileCount > 0,
              product.sourceFileCount <= 4096,
              isLowercaseSHA256(product.manifestSHA256),
              isLowercaseSHA256(product.executableSHA256),
              isLowercaseSHA256(product.metalLibrarySHA256),
              isLowercaseSHA256(product.sourceAggregateSHA256) else {
            throw error(
                31,
                "promotion ledger does not bind the exact safe-precise Release " +
                "renderer product pair"
            )
        }
        for (path, expected, label) in [
            (product.manifestPath, product.manifestSHA256, "product manifest"),
            (product.executablePath, product.executableSHA256, "renderer executable"),
            (product.metalLibraryPath, product.metalLibrarySHA256, "Metal library"),
        ] {
            let maximum = label == "product manifest"
                ? 16 * 1024
                : 1024 * 1024 * 1024
            let read = try canonicalRegularFile(
                path: path, maximumBytes: maximum, label: label
            )
            guard sha256Hex(read.data) == expected else {
                throw error(32, "\(label) hash changed during science admission")
            }
        }
    }

    private static func validateEvidence(
        _ evidence: [ScientificPromotionEvidence],
        claimProfile: String
    ) throws {
        guard !evidence.isEmpty, evidence.count <= 64 else {
            throw error(33, "promotion ledger must bind 1...64 evidence files")
        }
        var ids = Set<String>()
        var paths = Set<String>()
        var totalBytes = 0
        for item in evidence {
            guard item.id.range(
                    of: #"^[A-Z0-9][A-Z0-9._-]{1,127}$"#,
                    options: .regularExpression
                  ) != nil,
                  ids.insert(item.id).inserted,
                  paths.insert(item.path).inserted,
                  item.status == "PASS-SCOPED",
                  item.claimProfile == claimProfile,
                  isLowercaseSHA256(item.sha256) else {
                throw error(
                    34,
                    "promotion evidence identity/status/claim/hash contract mismatch"
                )
            }
            let read = try canonicalRegularFile(
                path: item.path,
                maximumBytes: maximumEvidenceBytes,
                label: "promotion evidence \(item.id)"
            )
            try requireAuthorityStorePath(
                read.url,
                directory: "evidence",
                leaf: item.sha256,
                label: "promotion evidence \(item.id)"
            )
            totalBytes += read.data.count
            guard totalBytes <= maximumTotalEvidenceBytes,
                  sha256Hex(read.data) == item.sha256 else {
                throw error(
                    35,
                    "promotion evidence \(item.id) changed or exceeds the " +
                    "aggregate evidence bound"
                )
            }
        }
        guard ids == mandatoryEvidenceIDs else {
            let missing = mandatoryEvidenceIDs.subtracting(ids).sorted()
            let extra = ids.subtracting(mandatoryEvidenceIDs).sorted()
            throw error(
                46,
                "promotion ledger evidence ID set is not the exact scoped set; " +
                "missing=[\(missing.joined(separator: ","))], " +
                "extra=[\(extra.joined(separator: ","))]"
            )
        }
    }

    private static func doubleHex(_ value: Double) -> String {
        String(value.bitPattern, radix: 16).leftPadding(toLength: 16, withPad: "0")
    }

    private static func floatHex(_ value: Float) -> String {
        String(value.bitPattern, radix: 16).leftPadding(toLength: 8, withPad: "0")
    }

    private static func vectorHex(_ value: SIMD4<Float>) -> String {
        [value.x, value.y, value.z, value.w].map(floatHex).joined(separator: ",")
    }

    private static func vector3Hex(_ value: SIMD3<Float>) -> String {
        [value.x, value.y, value.z].map(floatHex).joined(separator: ",")
    }

    private static func uintVectorHex(_ value: SIMD4<UInt32>) -> String {
        [value.x, value.y, value.z, value.w].map {
            String($0, radix: 16).leftPadding(toLength: 8, withPad: "0")
        }.joined(separator: ",")
    }

    private static func boolString(_ value: Bool) -> String {
        value ? "true" : "false"
    }

    private static func firstNonFinitePath(
        _ value: Any,
        path: String,
        depth: Int = 0
    ) -> String? {
        if let value = value as? Double {
            return value.isFinite ? nil : path
        }
        if let value = value as? Float {
            return value.isFinite ? nil : path
        }
        if let value = value as? SIMD2<Float> {
            return [value.x, value.y].allSatisfy(\.isFinite) ? nil : path
        }
        if let value = value as? SIMD3<Float> {
            return [value.x, value.y, value.z].allSatisfy(\.isFinite)
                ? nil : path
        }
        if let value = value as? SIMD4<Float> {
            return [value.x, value.y, value.z, value.w]
                .allSatisfy(\.isFinite) ? nil : path
        }
        if let value = value as? SIMD2<Double> {
            return [value.x, value.y].allSatisfy(\.isFinite) ? nil : path
        }
        if let value = value as? SIMD3<Double> {
            return [value.x, value.y, value.z].allSatisfy(\.isFinite)
                ? nil : path
        }
        if let value = value as? SIMD4<Double> {
            return [value.x, value.y, value.z, value.w]
                .allSatisfy(\.isFinite) ? nil : path
        }
        if value is String || value is Data || value is Bool ||
            value is Int || value is Int32 || value is UInt ||
            value is UInt32 || value is UInt64 {
            return nil
        }
        guard depth < 12 else { return path + ".reflection-depth" }
        let mirror = Mirror(reflecting: value)
        for (index, child) in mirror.children.enumerated() {
            let childLabel = child.label ?? String(index)
            if let failure = firstNonFinitePath(
                child.value,
                path: path + "." + childLabel,
                depth: depth + 1
            ) {
                return failure
            }
        }
        return nil
    }

    private static func appendPackedCanonicalFields(
        _ value: Any,
        path: String,
        into fields: inout [String: String]
    ) {
        if let value = value as? Float {
            fields[path] = value.isFinite
                ? floatHex(value)
                : "NONFINITE:" + floatHex(value)
            return
        }
        if let value = value as? UInt32 {
            fields[path] = String(
                value, radix: 16
            ).leftPadding(toLength: 8, withPad: "0")
            return
        }
        if let value = value as? Int32 {
            fields[path] = String(
                UInt32(bitPattern: value), radix: 16
            ).leftPadding(toLength: 8, withPad: "0")
            return
        }
        if let value = value as? SIMD3<Float> {
            for (index, component) in [value.x, value.y, value.z].enumerated() {
                fields["\(path).\(index)"] = component.isFinite
                    ? floatHex(component)
                    : "NONFINITE:" + floatHex(component)
            }
            return
        }
        if let value = value as? SIMD2<Float> {
            for (index, component) in [value.x, value.y].enumerated() {
                fields["\(path).\(index)"] = component.isFinite
                    ? floatHex(component)
                    : "NONFINITE:" + floatHex(component)
            }
            return
        }
        if let value = value as? SIMD4<Float> {
            for (index, component) in [
                value.x, value.y, value.z, value.w,
            ].enumerated() {
                fields["\(path).\(index)"] = component.isFinite
                    ? floatHex(component)
                    : "NONFINITE:" + floatHex(component)
            }
            return
        }
        if let value = value as? SIMD2<UInt32> {
            for (index, component) in [value.x, value.y].enumerated() {
                fields["\(path).\(index)"] = String(
                    component, radix: 16
                ).leftPadding(toLength: 8, withPad: "0")
            }
            return
        }
        if let value = value as? SIMD3<UInt32> {
            for (index, component) in [
                value.x, value.y, value.z,
            ].enumerated() {
                fields["\(path).\(index)"] = String(
                    component, radix: 16
                ).leftPadding(toLength: 8, withPad: "0")
            }
            return
        }
        if let value = value as? SIMD4<UInt32> {
            for (index, component) in [
                value.x, value.y, value.z, value.w,
            ].enumerated() {
                fields["\(path).\(index)"] = String(
                    component, radix: 16
                ).leftPadding(toLength: 8, withPad: "0")
            }
            return
        }
        let children = Array(Mirror(reflecting: value).children)
        guard !children.isEmpty else {
            fields[path] = "UNSUPPORTED:" + String(reflecting: type(of: value))
            return
        }
        for (index, child) in children.enumerated() {
            appendPackedCanonicalFields(
                child.value,
                path: path + "." + (child.label ?? String(index)),
                into: &fields
            )
        }
    }

    static func packedParamsClaimVector(
        _ params: PackedParams
    ) -> [String: String] {
        var fields = [String: String]()
        appendPackedCanonicalFields(
            params, path: "packedParams", into: &fields
        )
        return fields
    }

    private static func packedParamsCanonicalSHA256(
        _ params: PackedParams
    ) throws -> String {
        let vector = packedParamsClaimVector(params)
        guard !vector.values.contains(where: {
            $0.hasPrefix("UNSUPPORTED:") || $0.hasPrefix("NONFINITE:")
        }) else {
            throw error(
                47,
                "PackedParams canonical field vector contains an unsupported " +
                "or non-finite leaf"
            )
        }
        let data = try JSONSerialization.data(
            withJSONObject: vector, options: [.sortedKeys]
        )
        return sha256Hex(data)
    }

    private static func validatePackedExecutionIdentity(
        config: ResolvedRenderConfig,
        params: PackedParams
    ) throws {
        try validatePackedParamsABIOrThrow()
        let actual = packedParamsClaimVector(params)
        let rebuilt = packedParamsClaimVector(
            ParamsBuilder.buildPackedParams(from: config)
        )
        guard actual == rebuilt,
              !actual.values.contains(where: {
                $0.hasPrefix("UNSUPPORTED:") ||
                    $0.hasPrefix("NONFINITE:")
              }) else {
            throw error(
                48,
                "final PackedParams does not exactly match the canonical " +
                "resolved-config reconstruction"
            )
        }
    }

    static func resolvedConfigClaimVector(
        _ config: ResolvedRenderConfig
    ) -> [String: String] {
        [
            "schema": RendererProductPairContract.scienceResolvedConfigSchema,
            "claimProfile": RendererProductPairContract.paperGradeClaimProfile,
            "sourceRadialWindow":
                RendererProductPairContract.paperGradeRadialWindow,
            "emissionAngularLaw":
                RendererProductPairContract.paperGradeEmissionAngularLaw,
            "width": String(config.width),
            "height": String(config.height),
            "preset": config.preset,
            "outPath": config.outPath,
            "linear32OutPath": config.linear32OutPath,
            "imageOutPath": config.imageOutPath,
            "composeGPU": boolString(config.composeGPU),
            "gpuFullCompose": boolString(config.gpuFullCompose),
            "serveFullFrameCompose":
                boolString(config.serveFullFrameCompose),
            "discardCollisionOutput": boolString(config.discardCollisionOutput),
            "linear32IntermediateRequested":
                boolString(config.linear32IntermediateRequested),
            "useLinear32Intermediate":
                boolString(config.useLinear32Intermediate),
            "traceHDRDirectMode": config.traceHDRDirectMode,
            "downsample": String(config.downsampleArg),
            "taaSamples": String(config.taaSamplesArg),
            "metricName": config.metricName,
            "metricArg": String(config.metricArg),
            "spectralEncoding": config.spectralEncoding,
            "spectralEncodingID": String(config.spectralEncodingID),
            "spin": doubleHex(config.spinArg),
            "h": doubleHex(config.hArg),
            "maxSteps": String(config.maxStepsArg),
            "kerrSubsteps": String(config.kerrSubstepsArg),
            "kerrTol": doubleHex(config.kerrTolArg),
            "kerrEscapeMult": doubleHex(config.kerrEscapeMultArg),
            "kerrRadialScale": doubleHex(config.kerrRadialScaleArg),
            "kerrAzimuthScale": doubleHex(config.kerrAzimuthScaleArg),
            "kerrImpactScale": doubleHex(config.kerrImpactScaleArg),
            "camX": doubleHex(config.camXFactor),
            "camY": doubleHex(config.camYFactor),
            "camZ": doubleHex(config.camZFactor),
            "fov": doubleHex(config.fovDeg),
            "roll": doubleHex(config.rollDeg),
            "rcp": doubleHex(config.rcp),
            "diskH": doubleHex(config.diskHFactor),
            "observerFrameRequested": config.observerFrameRequested,
            "observerFrameResolved": config.observerFrameResolved,
            "observerBoostBase": config.observerBoostBase,
            "observerBetaR": doubleHex(config.observerBetaR),
            "observerBetaTheta": doubleHex(config.observerBetaTheta),
            "observerBetaPhi": doubleHex(config.observerBetaPhi),
            "observerWorldlineEnabled":
                boolString(config.observerWorldlineEnabled),
            "observerShutterMode": config.observerShutterMode,
            "observerSourceTiming": config.observerSourceTiming,
            "observerStateEventBL": vectorHex(config.observerStateV1.eventBL),
            "observerStateUBL": vectorHex(config.observerStateV1.uBL),
            "observerStateRightBL": vectorHex(config.observerStateV1.eRightBL),
            "observerStateUpBL": vectorHex(config.observerStateV1.eUpBL),
            "observerStateBackBL": vectorHex(config.observerStateV1.eBackBL),
            "observerStateHeader":
                uintVectorHex(config.observerStateV1.header),
            "observerStateScales": vectorHex(config.observerStateV1.scales),
            "observerStateDiagnostics":
                vectorHex(config.observerStateV1.diagnostics),
            "diskPhysicsModeID": String(config.diskPhysicsModeID),
            "diskPhysicsMode": config.diskPhysicsModeArg,
            "diskModel": config.diskModelResolved,
            "diskNoiseModel": String(config.diskNoiseModel),
            "diskFlowTime": doubleHex(config.diskFlowTimeArg),
            "diskOrbitalBoost": doubleHex(config.diskOrbitalBoostArg),
            "diskOrbitalBoostInner":
                doubleHex(config.diskOrbitalBoostInnerArg),
            "diskOrbitalBoostOuter":
                doubleHex(config.diskOrbitalBoostOuterArg),
            "diskRadialDrift": doubleHex(config.diskRadialDriftArg),
            "diskRadialDriftInner":
                doubleHex(config.diskRadialDriftInnerArg),
            "diskRadialDriftOuter":
                doubleHex(config.diskRadialDriftOuterArg),
            "diskTurbulence": doubleHex(config.diskTurbulenceArg),
            "diskTurbulenceInner":
                doubleHex(config.diskTurbulenceInnerArg),
            "diskTurbulenceOuter":
                doubleHex(config.diskTurbulenceOuterArg),
            "diskFlowStep": doubleHex(config.diskFlowStepArg),
            "diskFlowSteps": String(config.diskFlowStepsArg),
            "diskMdotEdd": doubleHex(config.diskMdotEddArg),
            "diskRadiativeEfficiency":
                doubleHex(config.diskRadiativeEfficiencyArg),
            "diskPlungeFloor": doubleHex(config.diskPlungeFloorArg),
            "diskThickScale": doubleHex(config.diskThickScaleArg),
            "diskColorFactor": doubleHex(config.diskColorFactorArg),
            "diskReturningRadiation":
                doubleHex(config.diskReturningRadArg),
            "diskReturnBounces": String(config.diskReturnBouncesArg),
            "diskPrecisionTexture":
                doubleHex(config.diskPrecisionTextureArg),
            "diskPrecisionClouds":
                boolString(config.diskPrecisionCloudsEnabled),
            "diskCloudCoverage": doubleHex(config.diskCloudCoverageArg),
            "diskCloudOpticalDepth":
                doubleHex(config.diskCloudOpticalDepthArg),
            "diskCloudPorosity": doubleHex(config.diskCloudPorosityArg),
            "diskCloudShadowStrength":
                doubleHex(config.diskCloudShadowStrengthArg),
            "diskRTSteps": String(config.diskRTStepsArg),
            "diskScatteringAlbedo":
                doubleHex(config.diskScatteringAlbedoArg),
            "diskAtlasEnabled": boolString(config.diskAtlasEnabled),
            "diskVolumeEnabled": boolString(config.diskVolumeEnabled),
            "diskSpectralVolumeEnabled":
                boolString(config.diskSpectralVolumeEnabled),
            "diskVolumeGRMHDEnabled":
                boolString(config.diskVolumeGRMHDEnabled),
            "grmhdCovariantTransferEnabled":
                boolString(config.grmhdCovariantTransferEnabled),
            "visibleModeEnabled": boolString(config.visibleModeEnabled),
            "visibleTeffModel": config.visibleTeffModelName,
            "visibleTeffModelID": String(config.visibleTeffModelID),
            "visibleTeffT0": doubleHex(config.visibleTeffT0Arg),
            "visibleTeffR0Rs": doubleHex(config.visibleTeffR0RsArg),
            "visibleTeffP": doubleHex(config.visibleTeffPArg),
            "blackHoleMassKg": doubleHex(config.visibleBhMassArg),
            "visibleMdotKgPerSecond": doubleHex(config.visibleMdotArg),
            "visibleRInRs": doubleHex(config.visibleRInRsArg),
            "visibleRInMeters": doubleHex(config.visibleRInMeters),
            "visibleTeffR0Meters":
                doubleHex(config.visibleTeffR0Meters),
            "visiblePolicy": config.visiblePolicyName,
            "visibleEmissionModel": config.visibleEmissionModelName,
            "visibleEmissionModelID": String(config.visibleEmissionModelID),
            "thinPhotosphere": boolString(config.thinPhotosphereEnabled),
            "coronaLayer": boolString(config.coronaLayerEnabled),
            "polarizedRT": boolString(config.diskPolarizedRTEnabled),
            "rayBundleEnabled": boolString(config.rayBundleEnabled),
            "rayBundleActive": boolString(config.rayBundleActive),
            "presentationMode": config.presentationModeName,
            "presentationModeID": String(config.presentationModeID),
            "look": config.composeLook,
            "lookID": String(config.composeLookID),
            "realismProfile": config.realismProfileName,
            "realismProfileID": String(config.realismProfileID),
            "exposureMode": config.exposureModeName,
            "exposureModeID": String(config.exposureModeID),
            "exposureEV": doubleHex(config.exposureEVArg),
            "composeExposure": floatHex(config.composeExposure),
            "autoExposure": boolString(config.autoExposureEnabled),
            "composePrecision": config.composePrecisionName,
            "composePrecisionID": String(config.composePrecisionID),
            "composeAnalysisMode": String(config.composeAnalysisMode),
            "dither": floatHex(config.composeDitherArg),
            "cameraModel": config.cameraModelName,
            "cameraModelID": String(config.cameraModelID),
            "cameraProfile": config.cameraProfileName,
            "cameraProfileID": String(config.cameraProfileID),
            "cameraProfileJSONPath": config.cameraProfileJSONPath,
            "cameraPsf": floatHex(config.cameraPsfSigmaArg),
            "cameraReadNoise": floatHex(config.cameraReadNoiseArg),
            "cameraShotNoise": floatHex(config.cameraShotNoiseArg),
            "cameraFlare": floatHex(config.cameraFlareStrengthArg),
            "cameraBloom": floatHex(config.cameraBloomStrengthArg),
            "cameraBloomRadius": floatHex(config.cameraBloomRadiusArg),
            "physicalCamera": boolString(config.physicalCameraEnabled),
            "physicalCameraFilm": boolString(config.physicalCameraFilm),
            "physicalCameraMist": doubleHex(config.physicalCameraMist),
            "physicalCameraND": doubleHex(config.physicalCameraND),
            "physicalCameraNoise": boolString(config.physicalCameraNoise),
            "cameraPhotonNoise": boolString(config.cameraPhotonNoiseEnabled),
            "cameraPhotonParams": vectorHex(config.cameraPhotonParams),
            "cameraDiffractionParams":
                vectorHex(config.cameraDiffractionParams),
            "composeCameraModelID": String(config.composeCameraModelID),
            "composeCameraPsf": floatHex(config.composeCameraPsfSigmaArg),
            "composeCameraReadNoise":
                floatHex(config.composeCameraReadNoiseArg),
            "composeCameraShotNoise":
                floatHex(config.composeCameraShotNoiseArg),
            "composeCameraFlare":
                floatHex(config.composeCameraFlareStrengthArg),
            "motionBlurSamples": String(config.motionBlurSamplesArg),
            "shutterFlowTimeSpan": doubleHex(config.shutterFlowTimeSpan),
            "tileSize": String(config.tileSize),
            "traceInFlightOverride":
                String(config.traceInFlightOverrideArg),
            "backgroundMode": config.backgroundModeName,
            "backgroundModeID": String(config.backgroundModeID),
            "backgroundStarDensity":
                floatHex(config.backgroundStarDensityArg),
            "backgroundStarStrength":
                floatHex(config.backgroundStarStrengthArg),
            "backgroundNebulaStrength":
                floatHex(config.backgroundNebulaStrengthArg),
            "speedOfLightSI": doubleHex(config.c),
            "gravitationalConstantSI": doubleHex(config.G),
            "boltzmannConstantSI": doubleHex(config.k),
            "authoritativeMassKg": doubleHex(config.M),
            "schwarzschildRadiusMeters": doubleHex(config.rsD),
            "outerRadiusMeters": doubleHex(config.reD),
            "halfThicknessMeters": doubleHex(config.heD),
            "diskInnerRadiusMeters":
                doubleHex(config.diskInnerRadiusCompose),
            "diskHorizonRadiusMeters":
                doubleHex(config.diskHorizonRadiusCompose),
            "cameraPositionMeters": vector3Hex(config.camPos),
            "cameraOpticalAxis": vector3Hex(config.z),
            "cameraPlaneX": vector3Hex(config.planeX),
            "cameraPlaneY": vector3Hex(config.planeY),
            "cameraFocalDistancePixels": floatHex(config.d),
            "renderConfigLineSHA256":
                sha256Hex(Data(config.renderConfigLine.utf8)),
            "visibleConfigLineSHA256":
                sha256Hex(Data(config.visibleConfigLine.utf8)),
            "grmhdConfigLineSHA256":
                sha256Hex(Data(config.grmhdConfigLine.utf8)),
        ]
    }

    static func resolvedConfigSHA256(
        _ config: ResolvedRenderConfig,
        packedParams: PackedParams
    ) throws -> String {
        try validatePackedExecutionIdentity(
            config: config, params: packedParams
        )
        var object = resolvedConfigClaimVector(config)
        let packedVector = packedParamsClaimVector(packedParams)
        object["packedParams.schema"] =
            "blackhole-packed-params-canonical-fields-v1"
        object["packedParams.fieldCount"] = String(packedVector.count)
        object["packedParams.abiSize"] =
            String(MemoryLayout<PackedParams>.size)
        object["packedParams.abiStride"] =
            String(MemoryLayout<PackedParams>.stride)
        object["packedParams.canonicalSHA256"] =
            try packedParamsCanonicalSHA256(packedParams)
        for (key, value) in packedVector {
            object[key] = value
        }
        let data = try JSONSerialization.data(
            withJSONObject: object, options: [.sortedKeys]
        )
        return sha256Hex(data)
    }

    static func candidateReferenceData(
        config: ResolvedRenderConfig,
        packedParams: PackedParams
    ) throws -> Data {
        try validateClaimScope(config: config)
        try validatePackedExecutionIdentity(
            config: config, params: packedParams
        )
        var vector = resolvedConfigClaimVector(config)
        let packedVector = packedParamsClaimVector(packedParams)
        vector["packedParams.schema"] =
            "blackhole-packed-params-canonical-fields-v1"
        vector["packedParams.fieldCount"] = String(packedVector.count)
        vector["packedParams.abiSize"] =
            String(MemoryLayout<PackedParams>.size)
        vector["packedParams.abiStride"] =
            String(MemoryLayout<PackedParams>.stride)
        vector["packedParams.canonicalSHA256"] =
            try packedParamsCanonicalSHA256(packedParams)
        for (key, value) in packedVector {
            vector[key] = value
        }
        let object: [String: Any] = [
            "schema": "blackhole-science-admission-candidate-v1",
            "status": "CANDIDATE-UNADMITTED",
            "claimProfile":
                RendererProductPairContract.paperGradeClaimProfile,
            "scopedAllowedClaim":
                RendererProductPairContract.paperGradeScopedAllowedClaim,
            "resolvedConfigSchema":
                RendererProductPairContract.scienceResolvedConfigSchema,
            "allowedResolvedConfigSHA256":
                try resolvedConfigSHA256(
                    config, packedParams: packedParams
                ),
            "resolvedConfigVector": vector,
            "admissionGranted": false,
            "renderStarted": false,
            "wholeRendererPromotionAllowed": false,
        ]
        return try JSONSerialization.data(
            withJSONObject: object, options: [.prettyPrinted, .sortedKeys]
        )
    }

    private static func validateClaimScope(
        config: ResolvedRenderConfig
    ) throws {
        var failures = [String]()
        func require(_ condition: @autoclosure () -> Bool, _ label: String) {
            if !condition() { failures.append(label) }
        }
        func zero(_ value: Double) -> Bool { value.isFinite && value == 0.0 }
        func zero(_ value: Float) -> Bool { value.isFinite && value == 0.0 }
        func near(
            _ lhs: Double,
            _ rhs: Double,
            relativeTolerance: Double = 1.0e-10
        ) -> Bool {
            lhs.isFinite && rhs.isFinite &&
                abs(lhs - rhs) <= relativeTolerance *
                    max(abs(lhs), abs(rhs), 1.0)
        }

        if let nonFinite = firstNonFinitePath(
            config, path: "ResolvedRenderConfig"
        ) {
            failures.append(
                "all resolved floating-point values finite (\(nonFinite))"
            )
        }
        require(
            (1...16_384).contains(config.width) &&
                (1...16_384).contains(config.height),
            "bounded positive render dimensions"
        )
        require(!config.serveFullFrameCompose, "warm serve path off")
        require(config.metricName == "schwarzschild", "metric=schwarzschild")
        require(config.metricArg == 0, "metric specialization=0")
        require(
            config.spectralEncoding == "gfactor_v1" &&
                config.spectralEncodingID == 1,
            "invariant g-factor spectral encoding"
        )
        require(zero(config.spinArg), "spin=0")
        require(
            config.hArg >= 1.0e-6 && config.hArg <= 0.05 &&
                config.maxStepsArg >= 256 &&
                config.maxStepsArg <= 10_000_000 &&
                (1...8).contains(config.kerrSubstepsArg) &&
                config.kerrTolArg >= 1.0e-10 &&
                config.kerrTolArg <= 1.0e-3 &&
                config.kerrEscapeMultArg >= 1.0 &&
                config.kerrEscapeMultArg <= 100.0,
            "sane geodesic step/tolerance/terminal bounds"
        )
        require(
            config.kerrRadialScaleArg == 1.0 &&
                config.kerrAzimuthScaleArg == 1.0 &&
                config.kerrImpactScaleArg == 1.0,
            "all geodesic empirical scale knobs neutral"
        )
        require(
            config.observerFrameRequested == "static" &&
                config.observerFrameResolved == "static",
            "static single-event observer"
        )
        let requiredObserverFlags =
            ObserverStateFlags.valid |
            ObserverStateFlags.boyerLindquist
        require(
            config.observerStateV1.header.x == 1 &&
                config.observerStateV1.header.y ==
                    UInt32(MemoryLayout<ObserverStateV1>.stride) &&
                config.observerStateV1.header.z ==
                    ObserverFrameMode.staticCoordinate.rawValue &&
                (config.observerStateV1.header.w & requiredObserverFlags) ==
                    requiredObserverFlags &&
                config.observerStateV1.diagnostics.y <= 1.0e-5 &&
                zero(config.observerStateV1.diagnostics.z) &&
                config.observerStateV1.diagnostics.w > 0.999,
            "normalized right-handed static observer tetrad"
        )
        require(config.observerBoostBase == "none", "observer boost off")
        require(
            zero(config.observerBetaR) && zero(config.observerBetaTheta) &&
                zero(config.observerBetaPhi),
            "observer velocity perturbations off"
        )
        require(!config.observerWorldlineEnabled, "observer worldline off")
        require(
            config.observerWorldlineMode == "off" &&
                config.observerWorldlineAttitude == "none" &&
                !config.observerSlowLightPeriodicFixtureEnabled &&
                config.observerWorldlineSamplesV1.isEmpty &&
                config.observerWorldlineAccelerationsBL.isEmpty &&
                config.observerApparentRotationV1 == nil &&
                config.observerApparentRotationEventsV1.isEmpty &&
                config.observerWorldlineReadbackPath.isEmpty &&
                config.observerWorldlineRadianceOutPath.isEmpty &&
                config.observerSlowLightReadbackPath.isEmpty,
            "worldline/slow-light/apparent-rotation artifacts off"
        )
        require(
            config.observerShutterMode == "instantaneous",
            "instantaneous shutter"
        )
        require(
            config.observerSourceTiming == "fast-light",
            "fast-light source timing"
        )
        require(
            config.observerShutterSamplesPerRow == 1,
            "one instantaneous observer sample"
        )
        require(config.diskPhysicsModeID == 0, "thin surface physics mode")
        require(config.diskPhysicsModeArg == "thin", "canonical thin mode")
        require(zero(config.diskHFactor), "razor-thin H=0 source geometry")
        require(config.diskModelResolved == "flow", "analytic flow source")
        require(config.diskNoiseModel == 0, "procedural disk noise off")
        require(config.visibleTeffModelID == 2, "Page--Thorne/NT Teff")
        require(config.visibleTeffModelName == "nt", "canonical NT model name")
        require(
            config.visiblePolicyName == "physical" &&
                !config.visibleExpressiveMode,
            "physical source policy"
        )
        require(
            config.visibleEmissionModelID == 0 &&
                config.visibleEmissionModelName == "blackbody",
            "thermal blackbody source"
        )
        let schwarzschildEfficiency = 1.0 - sqrt(8.0 / 9.0)
        require(
            config.diskMdotEddArg > 0.0 &&
                config.diskMdotEddArg <= 0.3,
            "positive thin-regime normalized accretion rate"
        )
        require(
            near(
                config.diskRadiativeEfficiencyArg,
                schwarzschildEfficiency,
                relativeTolerance: 1.0e-9
            ),
            "Schwarzschild ISCO radiative efficiency"
        )
        require(
            config.visibleBhMassArg >= 1.0e20 &&
                config.visibleBhMassArg <= 1.0e38 &&
                config.M == config.visibleBhMassArg,
            "finite authoritative black-hole mass"
        )
        let expectedVisibleMdot =
            config.diskMdotEddArg * 4.0 * Double.pi * config.G *
            config.visibleBhMassArg /
            (config.diskRadiativeEfficiencyArg * 0.04 * config.c)
        require(
            config.visibleMdotArg > 0.0 &&
                near(
                    config.visibleMdotArg,
                    expectedVisibleMdot,
                    relativeTolerance: 1.0e-6
                ),
            "Mdot consistent with mdot_Edd, eta, M, and kappa_es"
        )
        require(
            zero(config.visibleRInRsArg) &&
                zero(config.visibleRInMeters),
            "automatic Schwarzschild ISCO inner-edge policy"
        )
        require(
            config.rcp > 3.0 && config.rcp <= 1.0e4 &&
                near(config.reD, config.rcp * config.rsD) &&
                config.reD > config.diskInnerRadiusCompose,
            "finite outer annulus and r_out derivation"
        )
        require(
            config.c == 299_792_458.0 &&
                config.G == 6.67430e-11 &&
                config.k == 1.380649e-23 &&
                near(
                    config.rsD,
                    2.0 * config.G * config.M / (config.c * config.c)
                ) &&
                near(config.diskInnerRadiusCompose, 3.0 * config.rsD) &&
                near(
                    config.diskHorizonRadiusCompose,
                    config.rsD * (1.0 + 2.0e-5)
                ) &&
                zero(config.heD),
            "SI constants and Schwarzschild derived radii"
        )
        let cameraRadiusRs = sqrt(
            config.camXFactor * config.camXFactor +
                config.camYFactor * config.camYFactor +
                config.camZFactor * config.camZFactor
        )
        require(
            cameraRadiusRs > config.rcp &&
                config.fovDeg > 0.0 && config.fovDeg < 180.0,
            "static observer outside annulus with valid field of view"
        )
        require(!config.visibleModeEnabled, "GRMHD visible path off")
        require(zero(config.diskFlowTimeArg), "stationary source time")
        require(config.diskOrbitalBoostArg == 1.0, "circular orbital scale=1")
        require(
            config.diskOrbitalBoostInnerArg == 1.0 &&
                config.diskOrbitalBoostOuterArg == 1.0,
            "inner/outer circular orbital scale=1"
        )
        require(
            zero(config.diskRadialDriftArg) &&
                zero(config.diskRadialDriftInnerArg) &&
                zero(config.diskRadialDriftOuterArg),
            "radial source drift off"
        )
        require(
            zero(config.diskTurbulenceArg) &&
                zero(config.diskTurbulenceInnerArg) &&
                zero(config.diskTurbulenceOuterArg),
            "turbulent source perturbation off"
        )
        require(zero(config.diskPlungeFloorArg), "plunge emission off")
        require(config.diskThickScaleArg == 1.0, "thick surrogate off")
        require(config.diskColorFactorArg == 1.0, "color hardening neutral")
        require(zero(config.diskReturningRadArg), "returning radiation off")
        require(zero(config.diskPrecisionTextureArg), "precision texture off")
        require(!config.diskPrecisionCloudsEnabled, "precision clouds off")
        require(
            zero(config.diskCloudCoverageArg) &&
                zero(config.diskCloudOpticalDepthArg) &&
                zero(config.diskCloudPorosityArg) &&
                zero(config.diskCloudShadowStrengthArg),
            "cloud source/transfer off"
        )
        require(config.diskRTStepsArg == 0, "experimental disk RT off")
        require(
            zero(config.diskScatteringAlbedoArg),
            "disk scattering surrogate off"
        )
        var inertAtlasTexel = SIMD4<Float>(1.0, 0.0, 0.0, 1.0)
        let inertAtlasData = withUnsafeBytes(of: &inertAtlasTexel) {
            Data($0)
        }
        require(
            !config.diskAtlasEnabled &&
                config.diskAtlasWidth == 1 &&
                config.diskAtlasHeight == 1 &&
                config.diskAtlasData == inertAtlasData &&
                config.diskAtlasStackFrames.isEmpty &&
                config.diskAtlasStackTimes.isEmpty &&
                config.diskAtlasPathArg.isEmpty &&
                config.uploadedDiskAssetBytes == 0,
            "atlas/HDF5/MRI source off"
        )
        require(
            !config.diskVolumeEnabled &&
                !config.diskSpectralVolumeEnabled &&
                !config.diskVolumeLegacyEnabled &&
                !config.diskVolumeGRMHDEnabled &&
                !config.diskVolumeThickEnabled &&
                config.diskVolumeR == 1 &&
                config.diskVolumePhi == 1 &&
                config.diskVolumeZ == 1 &&
                config.diskVolume0Data.count == 16 &&
                config.diskVolume1Data.count == 16 &&
                config.diskVolume0Data.allSatisfy { $0 == 0 } &&
                config.diskVolume1Data.allSatisfy { $0 == 0 } &&
                config.diskVolumePathArg.isEmpty &&
                config.diskVol0PathResolved.isEmpty &&
                config.diskVol1PathResolved.isEmpty &&
                config.diskVolumeFormatArg == 0,
            "volume/GRMHD source off"
        )
        require(
            !config.grmhdCovariantTransferEnabled,
            "GRMHD transfer candidate off"
        )
        require(
            config.grmhdBranchIsolationID == 0 &&
                config.diskGrmhdDebugID == 0 &&
                !config.grmhdRuntimeNativePrimitiveSampling &&
                !config.grmhdPhysicalUnitsCalibrated &&
                !config.grmhdAbsoluteFluxClaimAllowed &&
                config.grmhdUnitsReadbackPath.isEmpty,
            "GRMHD diagnostic branches off"
        )
        require(
            config.realismProfileID == 1 &&
                config.realismProfileName == "physical",
            "physical realism profile"
        )
        require(
            config.pcdDebugFieldID == 0 &&
                config.realismProfileID != 5 &&
                config.realismProfileID != 6 &&
                config.realismProfileID != 7,
            "PCD/profile5/6/7 branches off"
        )
        require(!config.thinPhotosphereEnabled, "volume photosphere off")
        require(!config.coronaLayerEnabled, "corona off")
        require(!config.coolAbsorptionEnabled, "cool absorption off")
        require(
            !config.diskPolarizedRTEnabled &&
                zero(config.diskFaradayRotScaleArg) &&
                zero(config.diskFaradayConvScaleArg),
            "polarization/Faraday off"
        )
        require(
            !config.rayBundleEnabled && !config.rayBundleActive &&
                !config.rayBundleJacobianActive,
            "ray bundle off"
        )
        require(
            config.presentationModeID == 1 &&
                config.presentationModeName == "scientific",
            "scientific presentation"
        )
        require(
            config.composeLookID == 4 && config.composeLook == "linear",
            "linear presentation"
        )
        require(
            config.exposureModeID == 1 &&
                config.exposureModeName == "fixed" &&
                zero(config.exposureEVArg) &&
                config.composeExposure == 1.0 &&
                !config.autoExposureEnabled,
            "fixed EV0 exposure"
        )
        require(config.composeAnalysisMode == 0, "debug display off")
        require(zero(config.composeDitherArg), "dither off")
        require(
            config.composePrecisionID == 1 &&
                config.composePrecisionName == "precise",
            "precise compose"
        )
        require(
            config.cameraModelID == 0 &&
                config.composeCameraModelID == 0 &&
                (config.cameraModelName == "legacy" ||
                    config.cameraModelName == "none") &&
                config.cameraProfileID == 0 &&
                (config.cameraProfileName == "ideal" ||
                    config.cameraProfileName == "none" ||
                    config.cameraProfileName == "off") &&
                config.cameraProfileJSONPath.isEmpty,
            "camera interpretation off"
        )
        require(
            zero(config.cameraPsfSigmaArg) &&
                zero(config.cameraReadNoiseArg) &&
                zero(config.cameraShotNoiseArg) &&
                zero(config.cameraFlareStrengthArg) &&
                zero(config.cameraBloomStrengthArg) &&
                !config.physicalCameraEnabled &&
                zero(config.composeCameraPsfSigmaArg) &&
                zero(config.composeCameraReadNoiseArg) &&
                zero(config.composeCameraShotNoiseArg) &&
                zero(config.composeCameraFlareStrengthArg),
            "camera PSF/noise/flare off"
        )
        require(!config.cameraPhotonNoiseEnabled, "camera photon model off")
        require(
            config.cameraPhotonParams == .zero &&
                config.cameraDiffractionParams == .zero,
            "camera photon/diffraction payload off"
        )
        require(config.motionBlurSamplesArg == 1, "motion blur off")
        require(zero(config.shutterFlowTimeSpan), "shutter source motion off")
        require(config.taaSamplesArg == 1, "TAA off")
        require(config.downsampleArg == 1, "downsample off")
        require(
            config.tileSize > 0 && config.tileSize <= 16_384 &&
                config.traceInFlightOverrideArg >= 0 &&
                config.traceInFlightOverrideArg <= 64,
            "bounded tile and trace-inflight execution policy"
        )
        require(
            config.backgroundModeID == 0 &&
                config.backgroundModeName == "off" &&
                zero(config.backgroundStarDensityArg) &&
                zero(config.backgroundStarStrengthArg) &&
                zero(config.backgroundNebulaStrengthArg) &&
                config.skyCatalogPath.isEmpty,
            "background off"
        )
        require(config.composeHDRInputPath.isEmpty, "compose input off")
        require(!config.composeExternalHDRInput, "external HDR compose off")
        require(config.composeGPU, "GPU compose enabled")
        require(!config.gpuFullCompose, "HDR32 provenance path selected")
        require(!config.discardCollisionOutput, "collision64 provenance retained")
        require(
            config.linear32IntermediateRequested &&
                config.useLinear32Intermediate &&
                !config.linear32OutPath.isEmpty,
            "HDR32 provenance retained"
        )
        require(!config.outPath.isEmpty, "collision output path present")
        require(!config.imageOutPath.isEmpty, "image output path present")
        let outputPaths = [
            config.outPath, config.linear32OutPath, config.imageOutPath,
        ]
        require(
            Set(outputPaths).count == outputPaths.count &&
                outputPaths.allSatisfy {
                    NSString(string: $0).isAbsolutePath &&
                        URL(fileURLWithPath: $0).standardizedFileURL.path == $0
                },
            "distinct canonical absolute output paths"
        )
        let environment = ProcessInfo.processInfo.environment
        for variable in [
            "BH_METALLIB_PATH", "BH_TRACE_TG_WIDTH",
            "BH_TRACE_TG_HEIGHT", "BH_TRACE_PIPELINES",
            "BH_MRI_DISABLE_TRANSPORT_CACHE",
            "BH_MRI_TRANSPORT_AUDIT_LINEAR_OUT",
            "BH_PROJECT_ROOT",
        ] {
            require(
                environment[variable] == nil,
                "\(variable) environment override absent"
            )
        }
        guard failures.isEmpty else {
            throw error(
                36,
                "paper-grade claim is outside its only admitted scope: " +
                failures.joined(separator: "; ")
            )
        }
    }

    private static func verify(
        request: ScientificAdmissionRequest,
        config: ResolvedRenderConfig,
        packedParams: PackedParams,
        pair: VerifiedRendererProductPair
    ) throws -> ScientificAdmissionMetadata {
        guard request.isPaperGrade,
              request.claimProfile ==
                RendererProductPairContract.paperGradeClaimProfile else {
            throw error(37, "unknown or inactive scientific claim profile")
        }
        try validateClaimScope(config: config)
        let ledgerRead = try canonicalRegularFile(
            path: request.ledgerPath,
            maximumBytes: maximumLedgerBytes,
            label: "promotion ledger"
        )
        let signatureRead = try canonicalRegularFile(
            path: request.signaturePath,
            maximumBytes: maximumSignatureBytes,
            label: "science evidence signature"
        )
        let ledgerFileSHA256 = sha256Hex(ledgerRead.data)
        let signatureFileSHA256 = sha256Hex(signatureRead.data)
        try requireAuthorityStorePath(
            ledgerRead.url,
            directory: "ledgers",
            leaf: ledgerFileSHA256 + ".json",
            label: "promotion ledger"
        )
        try requireAuthorityStorePath(
            signatureRead.url,
            directory: "signatures",
            leaf: signatureFileSHA256 + ".json",
            label: "science evidence signature"
        )
        try validateExactJSONShapes(
            ledgerData: ledgerRead.data,
            signatureData: signatureRead.data
        )
        let decoder = JSONDecoder()
        let ledger = try decoder.decode(
            ScientificPromotionLedger.self, from: ledgerRead.data
        )
        let signature = try decoder.decode(
            ScientificAdmissionSignature.self, from: signatureRead.data
        )
        try validateDetachedSignature(
            ledgerData: ledgerRead.data, signature: signature
        )
        let resolvedConfigSHA256 = try resolvedConfigSHA256(
            config, packedParams: packedParams
        )
        let packedParamsSHA256 = try packedParamsCanonicalSHA256(
            packedParams
        )
        guard ledger.schema ==
                RendererProductPairContract.scienceLedgerSchema,
              ledger.status == "PROMOTED",
              ledger.claimProfile == request.claimProfile,
              ledger.scientificPromotionPassed,
              !ledger.fullRendererPromotion,
              !ledger.wholeRendererPromotionAllowed,
              ledger.allowedResolvedConfigSHA256 ==
                resolvedConfigSHA256,
              isLowercaseSHA256(ledger.allowedResolvedConfigSHA256),
              ledger.scopedAllowedClaim ==
                RendererProductPairContract.paperGradeScopedAllowedClaim else {
            throw error(
                38,
                "signed promotion ledger does not promote this exact scoped " +
                "resolved configuration"
            )
        }
        try validateLedgerProduct(ledger.product, pair: pair)
        try validateEvidence(
            ledger.evidence, claimProfile: request.claimProfile
        )
        return ScientificAdmissionMetadata(
            requested: true,
            certification: "paper-grade",
            status: "ADMITTED-SCOPED",
            claimProfile: request.claimProfile,
            ledgerPath: ledgerRead.url.path,
            ledgerSHA256: ledgerFileSHA256,
            signaturePath: signatureRead.url.path,
            signatureSHA256: signatureFileSHA256,
            signatureSchema: signature.schema,
            signatureAlgorithm: signature.algorithm,
            signatureKeyID: signature.keyID,
            productPairManifestSHA256: pair.manifestSHA256,
            executableSHA256: pair.executableSHA256,
            metalLibrarySHA256: pair.metalLibrarySHA256,
            rendererSourceFileCount: pair.manifest.sourceFileCount,
            rendererSourceAggregateSHA256:
                pair.manifest.sourceAggregateSHA256,
            resolvedConfigSHA256: resolvedConfigSHA256,
            resolvedConfigSchema:
                RendererProductPairContract.scienceResolvedConfigSchema,
            packedParamsSchema:
                "blackhole-packed-params-canonical-fields-v1",
            packedParamsFieldCount:
                packedParamsClaimVector(packedParams).count,
            packedParamsCanonicalSHA256: packedParamsSHA256,
            scopedAllowedClaim: ledger.scopedAllowedClaim,
            sourceRadialWindow:
                RendererProductPairContract.paperGradeRadialWindow,
            emissionAngularLaw:
                RendererProductPairContract.paperGradeEmissionAngularLaw,
            evidenceCount: ledger.evidence.count,
            fullRendererPromotion: false,
            wholeRendererPromotionAllowed: false
        )
    }

    static func admit(
        request: ScientificAdmissionRequest,
        config: inout ResolvedRenderConfig,
        packedParams: PackedParams,
        pair: VerifiedRendererProductPair
    ) throws {
        config.scientificAdmission = try verify(
            request: request,
            config: config,
            packedParams: packedParams,
            pair: pair
        )
    }

    static func revalidateAtMetalLoad(
        config: ResolvedRenderConfig,
        packedParams: PackedParams,
        pair: VerifiedRendererProductPair
    ) throws {
        let retained = config.scientificAdmission
        guard retained.requested,
              retained.certification == "paper-grade",
              retained.status == "ADMITTED-SCOPED",
              !retained.wholeRendererPromotionAllowed else {
            throw error(39, "paper-grade admission metadata is missing or widened")
        }
        let request = ScientificAdmissionRequest(
            certification: "paper-grade",
            ledgerPath: retained.ledgerPath,
            signaturePath: retained.signaturePath,
            claimProfile: retained.claimProfile,
            candidateOnly: false
        )
        let current = try verify(
            request: request,
            config: config,
            packedParams: packedParams,
            pair: pair
        )
        guard current.ledgerSHA256 == retained.ledgerSHA256,
              current.signatureSHA256 == retained.signatureSHA256,
              current.productPairManifestSHA256 ==
                retained.productPairManifestSHA256,
              current.executableSHA256 == retained.executableSHA256,
              current.metalLibrarySHA256 == retained.metalLibrarySHA256,
              current.rendererSourceFileCount ==
                retained.rendererSourceFileCount,
              current.rendererSourceAggregateSHA256 ==
                retained.rendererSourceAggregateSHA256,
              current.resolvedConfigSHA256 ==
                retained.resolvedConfigSHA256,
              current.packedParamsSchema == retained.packedParamsSchema,
              current.packedParamsFieldCount ==
                retained.packedParamsFieldCount,
              current.packedParamsCanonicalSHA256 ==
                retained.packedParamsCanonicalSHA256,
              current.scopedAllowedClaim == retained.scopedAllowedClaim,
              current.sourceRadialWindow == retained.sourceRadialWindow,
              current.emissionAngularLaw == retained.emissionAngularLaw,
              current.evidenceCount == retained.evidenceCount else {
            throw error(
                40,
                "paper-grade admission changed between configuration and Metal load"
            )
        }
    }

    static func schemaReferenceData() throws -> Data {
        let defaultConfig = ResolvedRenderConfig()
        var digestFieldSet = Set(
            resolvedConfigClaimVector(defaultConfig).keys
        )
        let defaultPackedVector = packedParamsClaimVector(
            ParamsBuilder.buildPackedParams(from: defaultConfig)
        )
        digestFieldSet.formUnion(defaultPackedVector.keys)
        digestFieldSet.formUnion([
            "packedParams.schema", "packedParams.fieldCount",
            "packedParams.abiSize", "packedParams.abiStride",
            "packedParams.canonicalSHA256",
        ])
        let digestFields = digestFieldSet.sorted()
        let object: [String: Any] = [
            "schema": "blackhole-science-admission-schema-reference-v1",
            "ledgerSchema": RendererProductPairContract.scienceLedgerSchema,
            "ledgerExactKeys": ledgerKeys.sorted(),
            "productExactKeys": productKeys.sorted(),
            "evidenceExactKeys": evidenceKeys.sorted(),
            "signatureSchema":
                RendererProductPairContract.scienceSignatureSchema,
            "signatureExactKeys": signatureKeys.sorted(),
            "signatureAlgorithm": "Ed25519",
            "signaturePayload": "exact raw promotion-ledger file bytes",
            "signatureKeyID":
                RendererProductPairContract.scienceArchitectKeyID,
            "publicKeyHex":
                RendererProductPairContract.scienceArchitectPublicKeyHex,
            "claimProfile":
                RendererProductPairContract.paperGradeClaimProfile,
            "scopedAllowedClaim":
                RendererProductPairContract.paperGradeScopedAllowedClaim,
            "sourceRadialWindow":
                RendererProductPairContract.paperGradeRadialWindow,
            "emissionAngularLaw":
                RendererProductPairContract.paperGradeEmissionAngularLaw,
            "resolvedConfigSchema":
                RendererProductPairContract.scienceResolvedConfigSchema,
            "resolvedConfigCanonicalization":
                "JSONSerialization sortedKeys over a [String:String] vector; " +
                "Double/Float values are lowercase zero-padded IEEE-754 bit hex; " +
                "the vector includes every final PackedParams field by name " +
                "without ABI padding plus its canonical field SHA-256",
            "resolvedConfigDigestFields": digestFields,
            "maximumLedgerBytes": maximumLedgerBytes,
            "maximumSignatureBytes": maximumSignatureBytes,
            "maximumEvidenceFiles": 64,
            "mandatoryEvidenceIDs": mandatoryEvidenceIDs.sorted(),
            "maximumEvidenceBytesEach": maximumEvidenceBytes,
            "maximumEvidenceBytesTotal": maximumTotalEvidenceBytes,
            "authorityStoreRoot":
                "$HOME/Library/Application Support/Blackhole/" +
                "ScienceCertification/v1",
            "ledgerAuthorityLeaf": "<sha256-of-ledger-file-bytes>.json",
            "signatureAuthorityLeaf":
                "<sha256-of-signature-envelope-file-bytes>.json",
            "evidenceAuthorityLeaf": "<declared-evidence-sha256>",
            "authorityStorePolicy":
                "canonical non-symlink regular files owned by current user",
            "wholeRendererPromotionAllowed": false,
        ]
        return try JSONSerialization.data(
            withJSONObject: object, options: [.prettyPrinted, .sortedKeys]
        )
    }
}

enum RendererProductPairVerifier {
    private static func error(_ code: Int, _ message: String) -> NSError {
        NSError(
            domain: "Blackhole.RendererProductPair",
            code: code,
            userInfo: [NSLocalizedDescriptionKey: message]
        )
    }

    private static func sha256Hex(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    private static func isLowercaseSHA256(_ value: String) -> Bool {
        value.utf8.count == 64 && value.utf8.allSatisfy {
            (48...57).contains($0) || (97...102).contains($0)
        }
    }

    /// Verify the executable, its adjacent manifest, and the exact adjacent
    /// Metal bytes as one build product. Resolving symlinks is deliberately
    /// conservative: the manifest must live beside, and name, the canonical
    /// executable that will actually run.
    static func verifyAdjacent(executableURL inputExecutableURL: URL) throws -> VerifiedRendererProductPair {
        let executableURL = inputExecutableURL.standardizedFileURL.resolvingSymlinksInPath()
        let productDirectoryURL = executableURL.deletingLastPathComponent()
        let manifestURL = productDirectoryURL
            .appendingPathComponent(RendererProductPairContract.manifestFileName, isDirectory: false)
            .standardizedFileURL
        guard manifestURL.resolvingSymlinksInPath().path == manifestURL.path else {
            throw error(
                1,
                "renderer product-pair manifest path contains a symbolic-link component"
            )
        }
        let manifestSnapshot = try secureOwnedRegularFileSnapshot(
            path: manifestURL.path,
            maximumBytes: 16 * 1024,
            label: "renderer product-pair manifest"
        )
        let manifestData = manifestSnapshot.data
        let manifest = try JSONDecoder().decode(RendererProductPairManifest.self, from: manifestData)
        guard manifest.schema == RendererProductPairContract.manifestSchema,
              manifest.executableFileName == executableURL.lastPathComponent,
              manifest.metalLibraryFileName == "default.metallib",
              manifest.metalLibraryLoadPolicy == RendererProductPairContract.metalLibraryLoadPolicy,
              manifest.productPairPolicy == RendererProductPairContract.productPairPolicy,
              manifest.metalMathMode == compiledMetalMathMode,
              manifest.atlasStackProtocol == RendererProductPairContract.atlasStackProtocol,
              manifest.serveTimeProtocol == RendererProductPairContract.serveTimeProtocol,
              manifest.sourceSelection == RendererProductPairContract.sourceSelection,
              manifest.sourceFileCount > 0,
              isLowercaseSHA256(manifest.sourceAggregateSHA256),
              isLowercaseSHA256(manifest.executableSHA256),
              isLowercaseSHA256(manifest.metalLibrarySHA256) else {
            throw error(2, "renderer product-pair manifest contract mismatch")
        }

        let metalLibraryURL = productDirectoryURL
            .appendingPathComponent(manifest.metalLibraryFileName, isDirectory: false)
            .standardizedFileURL
        guard metalLibraryURL.resolvingSymlinksInPath().path ==
                metalLibraryURL.path else {
            throw error(
                3,
                "manifest-bound Metal library path contains a symbolic-link component"
            )
        }
        let executableSnapshot = try secureOwnedRegularFileSnapshot(
            path: executableURL.path,
            maximumBytes: 1024 * 1024 * 1024,
            label: "renderer executable"
        )
        let metalLibrarySnapshot = try secureOwnedRegularFileSnapshot(
            path: metalLibraryURL.path,
            maximumBytes: 1024 * 1024 * 1024,
            label: "renderer Metal library"
        )
        let executableData = executableSnapshot.data
        let metalLibraryData = metalLibrarySnapshot.data
        let executableSHA256 = sha256Hex(executableData)
        let metalLibrarySHA256 = sha256Hex(metalLibraryData)
        guard manifest.executableSHA256 == executableSHA256,
              manifest.metalLibrarySHA256 == metalLibrarySHA256 else {
            throw error(5, "renderer executable/metallib content does not match the final build manifest")
        }

        return VerifiedRendererProductPair(
            executableURL: executableURL,
            manifestURL: manifestURL,
            metalLibraryURL: metalLibraryURL,
            manifest: manifest,
            manifestSHA256: sha256Hex(manifestData),
            executableSHA256: executableSHA256,
            metalLibrarySHA256: metalLibrarySHA256,
            metalLibraryData: metalLibraryData
        )
    }
}

private extension String {
    func leftPadding(toLength: Int, withPad pad: Character) -> String {
        guard count < toLength else { return self }
        return String(repeating: String(pad), count: toLength - count) + self
    }
}
