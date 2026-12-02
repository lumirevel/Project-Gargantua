import Foundation
import CryptoKit
import Darwin
import Security

@_silgen_name("flock")
private func scientificTransactionFlock(
    _ descriptor: Int32,
    _ operation: Int32
) -> Int32

struct ScientificRequestedOutputPaths: Codable, Equatable {
    let collision64: String
    let hdr32: String
    let image: String
}

struct ScientificExecutionOutputPaths: Codable, Equatable {
    let collision64: String
    let hdr32: String
    let image: String
}

/// Immutable inputs that bind one admitted scientific configuration to its
/// requested output names. `attemptID` and wall-clock state are deliberately
/// absent: retries of the same admitted run must have the same binding ID.
struct ScientificRunBindingV1: Codable, Equatable {
    let schema: String
    let claimProfile: String
    let scopedAllowedClaim: String
    let sourceRadialWindow: String
    let emissionAngularLaw: String
    let admissionLedgerSHA256: String
    let admissionSignatureSHA256: String
    let productPairManifestSHA256: String
    let executableSHA256: String
    let metalLibrarySHA256: String
    let rendererSourceFileCount: Int
    let rendererSourceAggregateSHA256: String
    let resolvedConfigSchema: String
    let resolvedConfigSHA256: String
    let packedParamsSchema: String
    let packedParamsFieldCount: Int
    let packedParamsCanonicalSHA256: String
    let requestedOutputs: ScientificRequestedOutputPaths

    func canonicalData() throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        return try encoder.encode(self)
    }

    func deterministicID() throws -> String {
        SHA256.hash(data: try canonicalData()).map {
            String(format: "%02x", $0)
        }.joined()
    }
}

struct ScientificStagedArtifact {
    let label: String
    let requestedPath: String
    let executionPath: String
}

struct ScientificStagedArtifactRecord: Codable {
    let requestedPath: String
    let path: String
    let sizeBytes: UInt64
    let sha256: String
    let status: String
}

struct ScientificStagedArtifactInventory {
    let records: [String: ScientificStagedArtifactRecord]
    let blockers: [String]
}

private struct ScientificFailedRenderTransactionManifestV1: Codable {
    let schema: String
    let status: String
    let transactionSchema: String
    let runBindingID: String
    let attemptID: String
    let requestedOutputs: ScientificRequestedOutputPaths
    let executionOutputs: ScientificExecutionOutputPaths
    let records: [String: ScientificStagedArtifactRecord]
    let blockers: [String]
    let errorDomain: String
    let errorCode: Int
    let errorDescription: String
    let aliasesPublished: Bool
    let resultSigned: Bool
    let fullRendererPromotion: Bool
    let wholeRendererPromotionAllowed: Bool
}

private struct ScientificStartedRenderTransactionManifestV1: Codable {
    let schema: String
    let status: String
    let transactionSchema: String
    let runBindingID: String
    let attemptID: String
    let requestedOutputs: ScientificRequestedOutputPaths
    let executionOutputs: ScientificExecutionOutputPaths
    let blockers: [String]
    let aliasesPublished: Bool
    let resultSigned: Bool
    let fullRendererPromotion: Bool
    let wholeRendererPromotionAllowed: Bool
}

private struct ScientificReservedRenderTransactionManifestV1: Codable {
    let schema: String
    let transactionSchema: String
    let runBindingID: String
    let attemptID: String
    let requestedOutputs: ScientificRequestedOutputPaths
    let blockers: [String]
    let aliasesPublished: Bool
    let resultSigned: Bool
    let fullRendererPromotion: Bool
    let wholeRendererPromotionAllowed: Bool
}

private struct ScientificProcessCrashRecoveryManifestV1: Codable {
    let schema: String
    let status: String
    let transactionSchema: String
    let runBindingID: String
    let attemptID: String
    let requestedOutputs: ScientificRequestedOutputPaths
    let beginMarkerPresent: Bool
    let recoveryReason: String
    let blockers: [String]
    let aliasesPublished: Bool
    let resultSigned: Bool
    let fullRendererPromotion: Bool
    let wholeRendererPromotionAllowed: Bool
    let processCrashRecoveryOnly: Bool
    let powerLossSurvivalClaimed: Bool
}

struct ScientificProcessCrashRecoveryRecord: Codable, Equatable {
    let attemptID: String
    let runBindingID: String
    let status: String
    let terminalJournalPath: String
    let beginMarkerPresent: Bool
    let journalDirectoryDurabilityReestablished: Bool
    let processCrashRecoveryOnly: Bool
    let powerLossSurvivalClaimed: Bool
}

/// SCI-OUT-STAGE-1: an admitted paper-grade run writes only into a private,
/// same-device attempt directory from the first output byte.
///
/// This type does not seal, sign, publish, or promote a result. The only
/// terminal state implemented in this ticket is `incompleteClosed`.
final class ScientificOutputTransaction {
    static let schema = "blackhole-scientific-output-transaction-v1"
    static let runBindingSchema = "blackhole-scientific-run-binding-v1"
    static let namespace = ".blackhole-science-v1"
    static let currentBlockers = [
        "RUNTIME_NULL_INVARIANT_SUMMARY_UNAVAILABLE",
        "RUNTIME_DEVICE_IDENTITY_ATTESTATION_UNAVAILABLE",
        "CONTENT_ADDRESSED_RESULT_SEAL_UNAVAILABLE",
        "RESULT_SIGNATURE_AND_INDEPENDENT_VERIFICATION_UNAVAILABLE",
        "PREVIEW_ENCODER_PRODUCT_BINDING_UNAVAILABLE",
    ]

    private static let regularFileType = mode_t(S_IFREG)
    private static let directoryFileType = mode_t(S_IFDIR)
    private static let unsafeWriteMask = mode_t(S_IWGRP | S_IWOTH)
    private static let privateDirectoryMode = mode_t(
        S_IRWXU
    )
    private static let privateFileMode = mode_t(
        S_IRUSR | S_IWUSR
    )

    private struct StableParent {
        let path: String
        let leaf: String
        let descriptor: Int32
        let device: dev_t
        let inode: ino_t
    }

    private struct StableDirectory {
        let path: String
        let descriptor: Int32
        let device: dev_t
        let inode: ino_t
    }

    private struct DescriptorDigest {
        let sizeBytes: UInt64
        let sha256: String
    }

    private struct FileIdentity {
        let device: dev_t
        let inode: ino_t
    }

    private enum State: String {
        case writing
        case incompleteClosed
    }

    let requestedPaths: ScientificRequestedOutputPaths
    let executionPaths: ScientificExecutionOutputPaths
    let runBinding: ScientificRunBindingV1
    let runBindingID: String
    let attemptID: String
    let attemptDirectoryPath: String
    let workDirectoryPath: String
    let journalDirectoryPath: String
    let processCrashRecoveryRecords: [
        ScientificProcessCrashRecoveryRecord
    ]

    var incompleteResultPath: String {
        journalDirectoryPath + "/incomplete-scoped-result.json"
    }

    var terminalJournalDurabilityIsConfirmed: Bool {
        stateLock.lock()
        defer { stateLock.unlock() }
        return state == .incompleteClosed &&
            terminalJournalPath != nil &&
            terminalJournalDurabilityConfirmed
    }

    private let requestedEntries: [StableParent]
    private let storeRoot: StableDirectory
    private let attemptsDirectory: StableDirectory
    private let attemptDirectory: StableDirectory
    private let workDirectory: StableDirectory
    private let journalDirectory: StableDirectory
    private var bindingLockDescriptor: Int32
    private let stateLock = NSLock()
    private var state: State = .writing
    private var terminalJournalPath: String?
    private var terminalJournalDurabilityConfirmed = false
    private var transactionCreatedArtifactIdentities = [
        String: FileIdentity
    ]()
    private var retainedPrimaryHandles = [FileHandle]()
    private var retainedPrimaryHandlesByExecutionPath = [
        String: FileHandle
    ]()

    private init(
        requestedPaths: ScientificRequestedOutputPaths,
        executionPaths: ScientificExecutionOutputPaths,
        runBinding: ScientificRunBindingV1,
        runBindingID: String,
        attemptID: String,
        requestedEntries: [StableParent],
        storeRoot: StableDirectory,
        attemptsDirectory: StableDirectory,
        attemptDirectory: StableDirectory,
        workDirectory: StableDirectory,
        journalDirectory: StableDirectory,
        bindingLockDescriptor: Int32,
        processCrashRecoveryRecords: [
            ScientificProcessCrashRecoveryRecord
        ]
    ) {
        self.requestedPaths = requestedPaths
        self.executionPaths = executionPaths
        self.runBinding = runBinding
        self.runBindingID = runBindingID
        self.attemptID = attemptID
        self.requestedEntries = requestedEntries
        self.storeRoot = storeRoot
        self.attemptsDirectory = attemptsDirectory
        self.attemptDirectory = attemptDirectory
        self.workDirectory = workDirectory
        self.journalDirectory = journalDirectory
        self.bindingLockDescriptor = bindingLockDescriptor
        self.processCrashRecoveryRecords = processCrashRecoveryRecords
        self.attemptDirectoryPath = attemptDirectory.path
        self.workDirectoryPath = workDirectory.path
        self.journalDirectoryPath = journalDirectory.path
    }

    deinit {
        closeRetainedPrimaryHandles()
        releaseBindingLock()
        for entry in requestedEntries {
            Darwin.close(entry.descriptor)
        }
        Darwin.close(journalDirectory.descriptor)
        Darwin.close(workDirectory.descriptor)
        Darwin.close(attemptDirectory.descriptor)
        Darwin.close(attemptsDirectory.descriptor)
        Darwin.close(storeRoot.descriptor)
    }

    private func releaseBindingLock() {
        if bindingLockDescriptor >= 0 {
            _ = scientificTransactionFlock(
                bindingLockDescriptor,
                LOCK_UN
            )
            Darwin.close(bindingLockDescriptor)
            bindingLockDescriptor = -1
        }
    }

    /// Primary artifacts stay transaction-owned until a terminal journal is
    /// committed. Closing the retained FileHandle objects invalidates every
    /// renderer alias to the same descriptors, so a future warm/retry path
    /// cannot mutate bytes that an incomplete result has already inventoried.
    private func closeRetainedPrimaryHandles() {
        for handle in retainedPrimaryHandles {
            try? handle.close()
        }
        retainedPrimaryHandles.removeAll(keepingCapacity: false)
        retainedPrimaryHandlesByExecutionPath.removeAll(
            keepingCapacity: false
        )
    }

    private static func contractError(
        _ code: Int,
        _ message: String
    ) -> NSError {
        NSError(
            domain: "Blackhole.ScientificOutputTransaction",
            code: code,
            userInfo: [NSLocalizedDescriptionKey: message]
        )
    }

    private static func posixError(
        _ code: Int,
        _ message: String
    ) -> NSError {
        let errorNumber = errno
        return NSError(
            domain: "Blackhole.ScientificOutputTransaction",
            code: code,
            userInfo: [
                NSLocalizedDescriptionKey:
                    "\(message) (errno=\(errorNumber): " +
                    String(cString: strerror(errorNumber)) + ")",
            ]
        )
    }

    private static func safeLeaf(_ leaf: String) -> Bool {
        !leaf.isEmpty &&
            leaf != "." &&
            leaf != ".." &&
            !leaf.contains("/") &&
            !leaf.contains("\0")
    }

    /// A deliberately conservative component key for names that could alias
    /// on a default macOS filesystem. APFS/HFS volume settings differ in case
    /// sensitivity, while both Foundation and the filesystem may accept
    /// canonically equivalent Unicode spellings. Rejecting the wider
    /// case/diacritic/width-folded equivalence class is safer than creating the
    /// reserved namespace and discovering the collision afterwards.
    private static func filesystemCollisionKey(
        _ component: String
    ) -> String {
        component
            .precomposedStringWithCanonicalMapping
            .folding(
                options: [
                    .caseInsensitive,
                    .diacriticInsensitive,
                    .widthInsensitive,
                ],
                locale: Locale(identifier: "en_US_POSIX")
            )
            .decomposedStringWithCanonicalMapping
    }

    private static func pathIsWithinReservedNamespace(
        _ path: String,
        imageParentPath: String
    ) -> Bool {
        let pathComponents = (path as NSString).pathComponents.map {
            filesystemCollisionKey($0)
        }
        let reservedPath = (imageParentPath as NSString)
            .appendingPathComponent(namespace)
        let reservedComponents = (reservedPath as NSString).pathComponents.map {
            filesystemCollisionKey($0)
        }
        guard pathComponents.count >= reservedComponents.count else {
            return false
        }
        return zip(
            pathComponents.prefix(reservedComponents.count),
            reservedComponents
        ).allSatisfy { $0.0 == $0.1 }
    }

    private static func validateNoExtendedACL(
        descriptor: Int32,
        label: String,
        code: Int
    ) throws {
        errno = 0
        guard let acl = acl_get_fd_np(
            descriptor,
            ACL_TYPE_EXTENDED
        ) else {
            if errno == ENOENT {
                return
            }
            throw posixError(
                code,
                "failed to inspect extended ACL on \(label)"
            )
        }
        defer {
            acl_free(UnsafeMutableRawPointer(acl))
        }
        throw contractError(
            code,
            "\(label) has an extended ACL and is not private by the " +
                "paper-grade custody contract"
        )
    }

    private static func canonicalAbsolutePath(_ path: String) throws -> URL {
        let url = URL(fileURLWithPath: path, isDirectory: false)
            .standardizedFileURL
        guard NSString(string: path).isAbsolutePath,
              url.path == path else {
            throw contractError(
                1,
                "scientific output path must be canonical and absolute: \(path)"
            )
        }
        return url
    }

    private static func openStableParent(
        for path: String
    ) throws -> StableParent {
        let url = try canonicalAbsolutePath(path)
        let parentURL = url.deletingLastPathComponent().standardizedFileURL
        let leaf = url.lastPathComponent
        guard safeLeaf(leaf) else {
            throw contractError(2, "unsafe scientific output leaf: \(path)")
        }
        guard parentURL.resolvingSymlinksInPath().path == parentURL.path else {
            throw contractError(
                3,
                "scientific output parent contains a symlink: \(parentURL.path)"
            )
        }
        let descriptor = Darwin.open(
            parentURL.path,
            O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC
        )
        guard descriptor >= 0 else {
            throw posixError(
                4,
                "failed to open scientific output parent \(parentURL.path)"
            )
        }
        var value = stat()
        guard fstat(descriptor, &value) == 0,
              (value.st_mode & S_IFMT) == directoryFileType,
              value.st_uid == getuid(),
              (value.st_mode & unsafeWriteMask) == 0 else {
            let savedErrno = errno
            Darwin.close(descriptor)
            errno = savedErrno
            throw contractError(
                5,
                "paper-grade output parent must be current-account owned " +
                "and not group/world writable: \(parentURL.path)"
            )
        }
        do {
            try validateNoExtendedACL(
                descriptor: descriptor,
                label: "paper-grade output parent \(parentURL.path)",
                code: 50
            )
        } catch {
            Darwin.close(descriptor)
            throw error
        }
        return StableParent(
            path: parentURL.path,
            leaf: leaf,
            descriptor: descriptor,
            device: value.st_dev,
            inode: value.st_ino
        )
    }

    private static func validateAbsent(_ entry: StableParent) throws {
        var value = stat()
        errno = 0
        let result = entry.leaf.withCString {
            fstatat(
                entry.descriptor,
                $0,
                &value,
                AT_SYMLINK_NOFOLLOW
            )
        }
        guard result != 0, errno == ENOENT else {
            if result == 0 {
                throw contractError(
                    6,
                    "paper-grade ordinary output path already exists: " +
                    entry.path + "/" + entry.leaf
                )
            }
            throw posixError(
                7,
                "failed to establish absence of ordinary output path"
            )
        }
    }

    private static func openOrCreatePrivateDirectory(
        parentDescriptor: Int32,
        parentPath: String,
        parentDevice: dev_t,
        leaf: String,
        mustBeNew: Bool
    ) throws -> StableDirectory {
        guard safeLeaf(leaf) else {
            throw contractError(8, "unsafe scientific staging directory leaf")
        }
        errno = 0
        let made = leaf.withCString {
            mkdirat(parentDescriptor, $0, privateDirectoryMode)
        }
        if made != 0 {
            if mustBeNew || errno != EEXIST {
                throw posixError(
                    9,
                    "failed to create scientific staging directory \(leaf)"
                )
            }
        }
        let descriptor = leaf.withCString {
            openat(
                parentDescriptor,
                $0,
                O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC
            )
        }
        guard descriptor >= 0 else {
            throw posixError(
                10,
                "failed to open scientific staging directory \(leaf)"
            )
        }
        var value = stat()
        guard fstat(descriptor, &value) == 0,
              (value.st_mode & S_IFMT) == directoryFileType,
              value.st_uid == getuid(),
              value.st_dev == parentDevice,
              (value.st_mode & mode_t(0o077)) == 0 else {
            let savedErrno = errno
            Darwin.close(descriptor)
            errno = savedErrno
            throw contractError(
                11,
                "scientific staging directory is not private, owned, and " +
                "same-device: \(parentPath)/\(leaf)"
            )
        }
        do {
            try validateNoExtendedACL(
                descriptor: descriptor,
                label: "scientific staging directory \(parentPath)/\(leaf)",
                code: 51
            )
        } catch {
            let savedErrno = errno
            Darwin.close(descriptor)
            errno = savedErrno
            throw error
        }
        if made == 0, fsync(parentDescriptor) != 0 {
            let savedErrno = errno
            Darwin.close(descriptor)
            errno = savedErrno
            throw posixError(
                42,
                "failed to make scientific staging directory entry durable"
            )
        }
        return StableDirectory(
            path: parentPath + "/" + leaf,
            descriptor: descriptor,
            device: value.st_dev,
            inode: value.st_ino
        )
    }

    private static func cryptographicAttemptID() throws -> String {
        var bytes = [UInt8](repeating: 0, count: 24)
        let status = bytes.withUnsafeMutableBytes { rawBuffer in
            SecRandomCopyBytes(
                kSecRandomDefault,
                rawBuffer.count,
                rawBuffer.baseAddress!
            )
        }
        guard status == errSecSuccess else {
            throw contractError(
                12,
                "cryptographic scientific attempt nonce generation failed"
            )
        }
        return bytes.map { String(format: "%02x", $0) }.joined()
    }

    private static func imageExecutionLeaf(
        requestedImagePath: String
    ) -> String {
        let rawExtension = URL(fileURLWithPath: requestedImagePath)
            .pathExtension.lowercased()
        let allowed = CharacterSet.alphanumerics
        let safeExtension =
            !rawExtension.isEmpty &&
            rawExtension.utf8.count <= 12 &&
            rawExtension.unicodeScalars.allSatisfy {
                allowed.contains($0)
            }
                ? rawExtension
                : "png"
        return "image." + safeExtension
    }

    private static let terminalJournalLeaves = [
        "incomplete-scoped-result.json",
        "render-failure-custody.json",
        "process-crash-recovery.json",
    ]

    #if SCIENTIFIC_OUTPUT_TRANSACTION_TEST_HOOKS
    private static func testSIGKILLCheckpoint(_ name: String) {
        guard let value = getenv(
            "BH_SCIENTIFIC_TRANSACTION_TEST_SIGKILL_CHECKPOINT"
        ), String(cString: value) == name else {
            return
        }
        _ = Darwin.kill(getpid(), SIGKILL)
        Darwin._exit(137)
    }
    #else
    private static func testSIGKILLCheckpoint(_ name: String) {
        _ = name
    }
    #endif

    private static func writeAll(
        descriptor: Int32,
        data: Data,
        code: Int,
        label: String
    ) throws {
        try data.withUnsafeBytes { rawBuffer in
            var offset = 0
            while offset < rawBuffer.count {
                let count = Darwin.write(
                    descriptor,
                    rawBuffer.baseAddress!.advanced(by: offset),
                    rawBuffer.count - offset
                )
                if count < 0, errno == EINTR {
                    continue
                }
                guard count > 0 else {
                    throw posixError(
                        code,
                        "failed to write \(label)"
                    )
                }
                offset += count
            }
        }
    }

    private static func readBoundedRegularFile(
        directory: StableDirectory,
        leaf: String,
        maximumBytes: Int,
        code: Int,
        label: String
    ) throws -> Data {
        guard safeLeaf(leaf), maximumBytes > 0 else {
            throw contractError(code, "\(label) path or size bound is invalid")
        }
        let descriptor = leaf.withCString {
            openat(
                directory.descriptor,
                $0,
                O_RDONLY | O_NOFOLLOW | O_CLOEXEC
            )
        }
        guard descriptor >= 0 else {
            throw posixError(code, "failed to open \(label)")
        }
        defer { Darwin.close(descriptor) }
        var value = stat()
        guard fstat(descriptor, &value) == 0,
              (value.st_mode & S_IFMT) == regularFileType,
              value.st_uid == getuid(),
              value.st_dev == directory.device,
              value.st_nlink == 1,
              (value.st_mode & mode_t(0o077)) == 0,
              value.st_size > 0,
              value.st_size <= off_t(maximumBytes) else {
            throw contractError(
                code,
                "\(label) is not a bounded private regular file"
            )
        }
        try validateNoExtendedACL(
            descriptor: descriptor,
            label: label,
            code: code
        )
        var entry = stat()
        let entryResult = leaf.withCString {
            fstatat(
                directory.descriptor,
                $0,
                &entry,
                AT_SYMLINK_NOFOLLOW
            )
        }
        guard entryResult == 0,
              entry.st_dev == value.st_dev,
              entry.st_ino == value.st_ino,
              entry.st_nlink == 1 else {
            throw contractError(
                code,
                "\(label) directory entry changed before read"
            )
        }
        var data = Data()
        data.reserveCapacity(Int(value.st_size))
        var buffer = [UInt8](
            repeating: 0,
            count: min(64 * 1024, Int(value.st_size))
        )
        while data.count < Int(value.st_size) {
            let count = buffer.withUnsafeMutableBytes { rawBuffer in
                Darwin.read(
                    descriptor,
                    rawBuffer.baseAddress,
                    min(
                        rawBuffer.count,
                        Int(value.st_size) - data.count
                    )
                )
            }
            if count < 0, errno == EINTR {
                continue
            }
            guard count > 0 else {
                throw posixError(code, "failed while reading \(label)")
            }
            data.append(buffer, count: Int(count))
        }
        var after = stat()
        guard fstat(descriptor, &after) == 0,
              after.st_dev == value.st_dev,
              after.st_ino == value.st_ino,
              after.st_nlink == 1,
              after.st_size == value.st_size,
              after.st_mtimespec.tv_sec == value.st_mtimespec.tv_sec,
              after.st_mtimespec.tv_nsec == value.st_mtimespec.tv_nsec,
              after.st_ctimespec.tv_sec == value.st_ctimespec.tv_sec,
              after.st_ctimespec.tv_nsec == value.st_ctimespec.tv_nsec else {
            throw contractError(code, "\(label) changed while it was read")
        }
        return data
    }

    private static func atomicWriteExclusive(
        data: Data,
        directory: StableDirectory,
        leaf: String,
        checkpointPrefix: String,
        code: Int,
        label: String
    ) throws -> String {
        guard !data.isEmpty, safeLeaf(leaf) else {
            throw contractError(code, "\(label) is empty or unsafe")
        }
        let temporaryLeaf = "." + leaf + ".tmp." +
            UUID().uuidString.lowercased()
        let descriptor = temporaryLeaf.withCString {
            openat(
                directory.descriptor,
                $0,
                O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC,
                privateFileMode
            )
        }
        guard descriptor >= 0 else {
            throw posixError(code, "failed to create \(label) temporary")
        }
        var keepTemporary = true
        defer {
            Darwin.close(descriptor)
            if keepTemporary {
                _ = temporaryLeaf.withCString {
                    unlinkat(directory.descriptor, $0, 0)
                }
            }
        }
        try writeAll(
            descriptor: descriptor,
            data: data,
            code: code,
            label: label
        )
        guard fsync(descriptor) == 0 else {
            throw posixError(code, "failed to sync \(label) temporary")
        }
        testSIGKILLCheckpoint(checkpointPrefix + "-before-rename")
        let renamed = temporaryLeaf.withCString { sourcePointer in
            leaf.withCString { destinationPointer in
                renameatx_np(
                    directory.descriptor,
                    sourcePointer,
                    directory.descriptor,
                    destinationPointer,
                    UInt32(RENAME_EXCL)
                ) == 0
            }
        }
        guard renamed else {
            throw posixError(
                code,
                "\(label) destination exists or cannot be committed"
            )
        }
        keepTemporary = false
        testSIGKILLCheckpoint(checkpointPrefix + "-after-rename")
        guard fsync(directory.descriptor) == 0 else {
            throw posixError(code, "failed to sync \(label) directory")
        }
        return directory.path + "/" + leaf
    }

    private static func acquireBindingLock(
        directory: StableDirectory,
        runBindingID: String
    ) throws -> Int32 {
        guard runBindingID.utf8.count == 64,
              runBindingID.unicodeScalars.allSatisfy({
                  ("0"..."9").contains(Character(String($0))) ||
                    ("a"..."f").contains(Character(String($0)))
              }) else {
            throw contractError(100, "scientific run binding ID is not hex")
        }
        let leaf = runBindingID + ".lock"
        let descriptor = leaf.withCString {
            openat(
                directory.descriptor,
                $0,
                O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC,
                privateFileMode
            )
        }
        guard descriptor >= 0 else {
            throw posixError(101, "failed to open scientific binding lock")
        }
        var keepDescriptor = false
        defer {
            if !keepDescriptor {
                Darwin.close(descriptor)
            }
        }
        var value = stat()
        guard fstat(descriptor, &value) == 0,
              (value.st_mode & S_IFMT) == regularFileType,
              value.st_uid == getuid(),
              value.st_dev == directory.device,
              value.st_nlink == 1,
              (value.st_mode & mode_t(0o077)) == 0 else {
            throw contractError(
                102,
                "scientific binding lock is not a private regular file"
            )
        }
        try validateNoExtendedACL(
            descriptor: descriptor,
            label: "scientific binding lock",
            code: 103
        )
        guard fsync(directory.descriptor) == 0 else {
            throw posixError(
                104,
                "failed to make scientific binding lock entry durable"
            )
        }
        while scientificTransactionFlock(
            descriptor,
            LOCK_EX | LOCK_NB
        ) != 0 {
            if errno == EINTR {
                continue
            }
            if errno == EWOULDBLOCK || errno == EAGAIN {
                throw contractError(
                    105,
                    "another live scientific attempt owns this run binding"
                )
            }
            throw posixError(106, "failed to acquire scientific binding lock")
        }
        keepDescriptor = true
        return descriptor
    }

    private static func reservationLeaf(attemptID: String) throws -> String {
        guard attemptID.utf8.count == 48,
              attemptID.unicodeScalars.allSatisfy({
                  ("0"..."9").contains(Character(String($0))) ||
                    ("a"..."f").contains(Character(String($0)))
              }) else {
            throw contractError(
                107,
                "scientific attempt ID is not 48 hex bytes"
            )
        }
        return attemptID + ".json"
    }

    private static func terminalEntry(
        in journal: StableDirectory
    ) throws -> String? {
        var present = [String]()
        for leaf in terminalJournalLeaves {
            var value = stat()
            errno = 0
            let result = leaf.withCString {
                fstatat(
                    journal.descriptor,
                    $0,
                    &value,
                    AT_SYMLINK_NOFOLLOW
                )
            }
            if result != 0, errno == ENOENT {
                continue
            }
            guard result == 0,
                  (value.st_mode & S_IFMT) == regularFileType,
                  value.st_uid == getuid(),
                  value.st_dev == journal.device,
                  value.st_nlink == 1,
                  (value.st_mode & mode_t(0o077)) == 0,
                  value.st_size > 0 else {
                throw contractError(
                    108,
                    "scientific terminal journal entry is invalid"
                )
            }
            present.append(leaf)
        }
        guard present.count <= 1 else {
            throw contractError(
                109,
                "scientific attempt has contradictory terminal journals"
            )
        }
        return present.first
    }

    private static func markerIsPresent(
        leaf: String,
        directory: StableDirectory
    ) throws -> Bool {
        var value = stat()
        errno = 0
        let result = leaf.withCString {
            fstatat(
                directory.descriptor,
                $0,
                &value,
                AT_SYMLINK_NOFOLLOW
            )
        }
        if result != 0, errno == ENOENT {
            return false
        }
        guard result == 0,
              (value.st_mode & S_IFMT) == regularFileType,
              value.st_uid == getuid(),
              value.st_dev == directory.device,
              value.st_nlink == 1,
              (value.st_mode & mode_t(0o077)) == 0,
              value.st_size > 0 else {
            throw contractError(110, "scientific begin marker is invalid")
        }
        return true
    }

    private static func reestablishTerminalDurability(
        leaf: String,
        journal: StableDirectory
    ) throws {
        let descriptor = leaf.withCString {
            openat(
                journal.descriptor,
                $0,
                O_RDONLY | O_NOFOLLOW | O_CLOEXEC
            )
        }
        guard descriptor >= 0 else {
            throw posixError(111, "failed to reopen terminal journal")
        }
        defer { Darwin.close(descriptor) }
        var value = stat()
        guard fstat(descriptor, &value) == 0,
              (value.st_mode & S_IFMT) == regularFileType,
              value.st_uid == getuid(),
              value.st_dev == journal.device,
              value.st_nlink == 1,
              (value.st_mode & mode_t(0o077)) == 0,
              value.st_size > 0,
              fsync(descriptor) == 0,
              fsync(journal.descriptor) == 0 else {
            throw posixError(
                112,
                "failed to reestablish terminal journal durability"
            )
        }
    }

    private static func recoverCrashedAttempts(
        reservationsDirectory: StableDirectory,
        attemptsDirectory: StableDirectory,
        runBindingID: String,
        requestedPaths: ScientificRequestedOutputPaths
    ) throws -> [ScientificProcessCrashRecoveryRecord] {
        let names = try FileManager.default.contentsOfDirectory(
            atPath: reservationsDirectory.path
        ).sorted()
        var records = [ScientificProcessCrashRecoveryRecord]()
        let decoder = JSONDecoder()
        for leaf in names where !leaf.hasPrefix(".") {
            guard leaf.hasSuffix(".json") else {
                throw contractError(
                    113,
                    "unexpected scientific reservation directory entry"
                )
            }
            let data = try readBoundedRegularFile(
                directory: reservationsDirectory,
                leaf: leaf,
                maximumBytes: 1024 * 1024,
                code: 114,
                label: "scientific attempt reservation"
            )
            let reservation: ScientificReservedRenderTransactionManifestV1
            do {
                reservation = try decoder.decode(
                    ScientificReservedRenderTransactionManifestV1.self,
                    from: data
                )
            } catch {
                throw contractError(
                    115,
                    "scientific attempt reservation is not valid canonical JSON"
                )
            }
            guard reservation.schema ==
                    "blackhole-scientific-render-reservation-v1",
                  reservation.transactionSchema == schema,
                  try reservationLeaf(attemptID: reservation.attemptID) == leaf,
                  reservation.aliasesPublished == false,
                  reservation.resultSigned == false,
                  reservation.fullRendererPromotion == false,
                  reservation.wholeRendererPromotionAllowed == false else {
                throw contractError(
                    116,
                    "scientific attempt reservation violates fail-closed schema"
                )
            }
            guard reservation.runBindingID == runBindingID else {
                continue
            }
            guard reservation.requestedOutputs == requestedPaths else {
                throw contractError(
                    117,
                    "same scientific run binding has different requested outputs"
                )
            }
            let attempt = try openOrCreatePrivateDirectory(
                parentDescriptor: attemptsDirectory.descriptor,
                parentPath: attemptsDirectory.path,
                parentDevice: attemptsDirectory.device,
                leaf: reservation.attemptID,
                mustBeNew: false
            )
            defer { Darwin.close(attempt.descriptor) }
            let journal = try openOrCreatePrivateDirectory(
                parentDescriptor: attempt.descriptor,
                parentPath: attempt.path,
                parentDevice: attempt.device,
                leaf: "journal",
                mustBeNew: false
            )
            defer { Darwin.close(journal.descriptor) }
            let beginPresent = try markerIsPresent(
                leaf: "begin.json",
                directory: journal
            )
            if let terminalLeaf = try terminalEntry(in: journal) {
                try reestablishTerminalDurability(
                    leaf: terminalLeaf,
                    journal: journal
                )
                records.append(
                    ScientificProcessCrashRecoveryRecord(
                        attemptID: reservation.attemptID,
                        runBindingID: runBindingID,
                        status:
                            "ALREADY-TERMINAL-DURABILITY-REESTABLISHED",
                        terminalJournalPath:
                            journal.path + "/" + terminalLeaf,
                        beginMarkerPresent: beginPresent,
                        journalDirectoryDurabilityReestablished: true,
                        processCrashRecoveryOnly: true,
                        powerLossSurvivalClaimed: false
                    )
                )
                continue
            }
            let recovery = ScientificProcessCrashRecoveryManifestV1(
                schema:
                    "blackhole-scientific-process-crash-recovery-v1",
                status: "PROCESS-CRASHED-STAGED-INCOMPLETE",
                transactionSchema: schema,
                runBindingID: runBindingID,
                attemptID: reservation.attemptID,
                requestedOutputs: requestedPaths,
                beginMarkerPresent: beginPresent,
                recoveryReason:
                    beginPresent
                        ? "NO_TERMINAL_JOURNAL_AFTER_PROCESS_EXIT"
                        : "PROCESS_EXITED_BEFORE_DURABLE_BEGIN_MARKER",
                blockers: Array(Set(
                    currentBlockers + [
                        "PROCESS_CRASH_RECOVERED_AS_INCOMPLETE",
                    ]
                )).sorted(),
                aliasesPublished: false,
                resultSigned: false,
                fullRendererPromotion: false,
                wholeRendererPromotionAllowed: false,
                processCrashRecoveryOnly: true,
                powerLossSurvivalClaimed: false
            )
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
            let path = try atomicWriteExclusive(
                data: try encoder.encode(recovery),
                directory: journal,
                leaf: "process-crash-recovery.json",
                checkpointPrefix: "recovery-terminal",
                code: 118,
                label: "scientific process-crash recovery journal"
            )
            records.append(
                ScientificProcessCrashRecoveryRecord(
                    attemptID: reservation.attemptID,
                    runBindingID: runBindingID,
                    status: "PROCESS-CRASH-RECOVERED-INCOMPLETE",
                    terminalJournalPath: path,
                    beginMarkerPresent: beginPresent,
                    journalDirectoryDurabilityReestablished: true,
                    processCrashRecoveryOnly: true,
                    powerLossSurvivalClaimed: false
                )
            )
        }
        return records
    }

    static func begin(
        requestedPaths: ScientificRequestedOutputPaths,
        runBinding: ScientificRunBindingV1
    ) throws -> ScientificOutputTransaction {
        guard runBinding.schema == runBindingSchema,
              runBinding.requestedOutputs == requestedPaths,
              !runBinding.claimProfile.isEmpty,
              !runBinding.admissionLedgerSHA256.isEmpty,
              !runBinding.admissionSignatureSHA256.isEmpty,
              !runBinding.productPairManifestSHA256.isEmpty,
              !runBinding.executableSHA256.isEmpty,
              !runBinding.metalLibrarySHA256.isEmpty,
              !runBinding.resolvedConfigSHA256.isEmpty,
              !runBinding.packedParamsCanonicalSHA256.isEmpty else {
            throw contractError(
                13,
                "scientific run binding is incomplete or does not bind " +
                "the requested outputs"
            )
        }
        let ordinaryPaths = [
            requestedPaths.collision64,
            requestedPaths.hdr32,
            requestedPaths.image,
            requestedPaths.collision64 + ".json",
            requestedPaths.hdr32 + ".json",
            requestedPaths.image + ".physics.json",
            requestedPaths.image + ".exposure_debug.json",
            requestedPaths.image + ".science-result.json",
        ]
        guard Set(ordinaryPaths).count == ordinaryPaths.count else {
            throw contractError(
                14,
                "scientific primary and derived output paths must be distinct"
            )
        }

        var entries = [StableParent]()
        var openedDirectories = [StableDirectory]()
        var transientDirectories = [StableDirectory]()
        var bindingLockDescriptor: Int32 = -1
        var bindingLockOwnershipTransferred = false
        var ownershipTransferred = false
        defer {
            for directory in transientDirectories.reversed() {
                Darwin.close(directory.descriptor)
            }
            if bindingLockDescriptor >= 0 &&
                !bindingLockOwnershipTransferred {
                _ = scientificTransactionFlock(
                    bindingLockDescriptor,
                    LOCK_UN
                )
                Darwin.close(bindingLockDescriptor)
            }
            if !ownershipTransferred {
                for directory in openedDirectories.reversed() {
                    Darwin.close(directory.descriptor)
                }
                for entry in entries {
                    Darwin.close(entry.descriptor)
                }
            }
        }
        do {
            for path in ordinaryPaths {
                let entry = try openStableParent(for: path)
                entries.append(entry)
                try validateAbsent(entry)
            }
            guard Set(entries.map(\.device)).count == 1 else {
                throw contractError(
                    15,
                    "all paper-grade output parents and staging must be on " +
                    "one filesystem device"
                )
            }
            // `standardizedFileURL` may represent macOS' `/private/tmp`
            // parent through the `/tmp` compatibility spelling.  Select the
            // image parent by the order of the already validated request
            // vector, not by a second textual path comparison.
            guard entries.count == ordinaryPaths.count else {
                throw contractError(16, "image output parent is unavailable")
            }
            let imageEntry = entries[2]
            let ordinaryCanonicalPaths = entries.map {
                $0.path + "/" + $0.leaf
            }
            guard ordinaryCanonicalPaths.allSatisfy({
                !pathIsWithinReservedNamespace(
                    $0,
                    imageParentPath: imageEntry.path
                )
            }) else {
                throw contractError(
                    41,
                    "requested or derived ordinary output path overlaps the " +
                    "reserved scientific staging namespace"
                )
            }
            let runBindingID = try runBinding.deterministicID()
            let storeRoot = try openOrCreatePrivateDirectory(
                parentDescriptor: imageEntry.descriptor,
                parentPath: imageEntry.path,
                parentDevice: imageEntry.device,
                leaf: namespace,
                mustBeNew: false
            )
            openedDirectories.append(storeRoot)
            let bindingLocks = try openOrCreatePrivateDirectory(
                parentDescriptor: storeRoot.descriptor,
                parentPath: storeRoot.path,
                parentDevice: storeRoot.device,
                leaf: "binding-locks",
                mustBeNew: false
            )
            transientDirectories.append(bindingLocks)
            let reservations = try openOrCreatePrivateDirectory(
                parentDescriptor: storeRoot.descriptor,
                parentPath: storeRoot.path,
                parentDevice: storeRoot.device,
                leaf: "reservations",
                mustBeNew: false
            )
            transientDirectories.append(reservations)
            let attempts = try openOrCreatePrivateDirectory(
                parentDescriptor: storeRoot.descriptor,
                parentPath: storeRoot.path,
                parentDevice: storeRoot.device,
                leaf: "attempts",
                mustBeNew: false
            )
            openedDirectories.append(attempts)
            bindingLockDescriptor = try acquireBindingLock(
                directory: bindingLocks,
                runBindingID: runBindingID
            )
            let recoveryRecords = try recoverCrashedAttempts(
                reservationsDirectory: reservations,
                attemptsDirectory: attempts,
                runBindingID: runBindingID,
                requestedPaths: requestedPaths
            )
            let attemptID = try cryptographicAttemptID()
            let reservation = ScientificReservedRenderTransactionManifestV1(
                schema: "blackhole-scientific-render-reservation-v1",
                transactionSchema: Self.schema,
                runBindingID: runBindingID,
                attemptID: attemptID,
                requestedOutputs: requestedPaths,
                blockers: Self.currentBlockers.sorted(),
                aliasesPublished: false,
                resultSigned: false,
                fullRendererPromotion: false,
                wholeRendererPromotionAllowed: false
            )
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
            _ = try atomicWriteExclusive(
                data: try encoder.encode(reservation),
                directory: reservations,
                leaf: try reservationLeaf(attemptID: attemptID),
                checkpointPrefix: "reservation",
                code: 119,
                label: "scientific attempt reservation"
            )
            let attempt = try openOrCreatePrivateDirectory(
                parentDescriptor: attempts.descriptor,
                parentPath: attempts.path,
                parentDevice: attempts.device,
                leaf: attemptID,
                mustBeNew: true
            )
            openedDirectories.append(attempt)
            testSIGKILLCheckpoint("attempt-directory-created")
            let work = try openOrCreatePrivateDirectory(
                parentDescriptor: attempt.descriptor,
                parentPath: attempt.path,
                parentDevice: attempt.device,
                leaf: "work",
                mustBeNew: true
            )
            openedDirectories.append(work)
            let journal = try openOrCreatePrivateDirectory(
                parentDescriptor: attempt.descriptor,
                parentPath: attempt.path,
                parentDevice: attempt.device,
                leaf: "journal",
                mustBeNew: true
            )
            openedDirectories.append(journal)
            let execution = ScientificExecutionOutputPaths(
                collision64: work.path + "/collision64.bin",
                hdr32: work.path + "/radiance.hdr32",
                image:
                    work.path + "/" +
                    imageExecutionLeaf(
                        requestedImagePath: requestedPaths.image
                    )
            )
            let transaction = ScientificOutputTransaction(
                requestedPaths: requestedPaths,
                executionPaths: execution,
                runBinding: runBinding,
                runBindingID: runBindingID,
                attemptID: attemptID,
                requestedEntries: entries,
                storeRoot: storeRoot,
                attemptsDirectory: attempts,
                attemptDirectory: attempt,
                workDirectory: work,
                journalDirectory: journal,
                bindingLockDescriptor: bindingLockDescriptor,
                processCrashRecoveryRecords: recoveryRecords
            )
            bindingLockOwnershipTransferred = true
            ownershipTransferred = true
            try transaction.validateOutputIsolation()
            try transaction.validateStagingIdentity()
            let started = ScientificStartedRenderTransactionManifestV1(
                schema:
                    "blackhole-scientific-render-started-transaction-v1",
                status: "STARTED-STAGED-INCOMPLETE",
                transactionSchema: Self.schema,
                runBindingID: transaction.runBindingID,
                attemptID: transaction.attemptID,
                requestedOutputs: requestedPaths,
                executionOutputs: execution,
                blockers: Self.currentBlockers.sorted(),
                aliasesPublished: false,
                resultSigned: false,
                fullRendererPromotion: false,
                wholeRendererPromotionAllowed: false
            )
            _ = try transaction.writeJournalExclusive(
                data: try encoder.encode(started),
                leaf: "begin.json"
            )
            return transaction
        } catch {
            throw error
        }
    }

    private func validateDirectoryIdentity(
        _ directory: StableDirectory
    ) throws {
        var held = stat()
        guard fstat(directory.descriptor, &held) == 0,
              (held.st_mode & S_IFMT) ==
                ScientificOutputTransaction.directoryFileType,
              held.st_uid == getuid(),
              held.st_dev == directory.device,
              held.st_ino == directory.inode,
              (held.st_mode & mode_t(0o077)) == 0 else {
            throw Self.contractError(
                17,
                "held scientific staging directory identity is invalid"
            )
        }
        try Self.validateNoExtendedACL(
            descriptor: directory.descriptor,
            label: "held scientific staging directory \(directory.path)",
            code: 52
        )
        let reopened = Darwin.open(
            directory.path,
            O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC
        )
        guard reopened >= 0 else {
            throw Self.posixError(
                18,
                "failed to reopen scientific staging directory"
            )
        }
        defer { Darwin.close(reopened) }
        var current = stat()
        guard fstat(reopened, &current) == 0,
              current.st_dev == directory.device,
              current.st_ino == directory.inode else {
            throw Self.contractError(
                19,
                "scientific staging directory path identity changed"
            )
        }
        try Self.validateNoExtendedACL(
            descriptor: reopened,
            label: "reopened scientific staging directory \(directory.path)",
            code: 53
        )
    }

    private func validateRequestedParentIdentity(
        _ entry: StableParent
    ) throws {
        let reopened = Darwin.open(
            entry.path,
            O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC
        )
        guard reopened >= 0 else {
            throw Self.posixError(
                20,
                "failed to reopen requested output parent"
            )
        }
        defer { Darwin.close(reopened) }
        var value = stat()
        guard fstat(reopened, &value) == 0,
              (value.st_mode & S_IFMT) ==
                ScientificOutputTransaction.directoryFileType,
              value.st_uid == getuid(),
              value.st_dev == entry.device,
              value.st_ino == entry.inode,
              (value.st_mode &
                ScientificOutputTransaction.unsafeWriteMask) == 0 else {
            throw Self.contractError(
                21,
                "requested output parent path identity or permissions changed"
            )
        }
        try Self.validateNoExtendedACL(
            descriptor: reopened,
            label: "reopened requested output parent \(entry.path)",
            code: 54
        )
    }

    func validateOutputIsolation() throws {
        for entry in requestedEntries {
            try validateRequestedParentIdentity(entry)
            try Self.validateAbsent(entry)
        }
    }

    func validateStagingIdentity() throws {
        try validateDirectoryIdentity(storeRoot)
        try validateDirectoryIdentity(attemptsDirectory)
        try validateDirectoryIdentity(attemptDirectory)
        try validateDirectoryIdentity(workDirectory)
        try validateDirectoryIdentity(journalDirectory)
        guard storeRoot.device == attemptsDirectory.device,
              attemptsDirectory.device == attemptDirectory.device,
              attemptDirectory.device == workDirectory.device,
              workDirectory.device == journalDirectory.device,
              requestedEntries.allSatisfy({
                  $0.device == workDirectory.device
              }) else {
            throw Self.contractError(
                22,
                "scientific output transaction crossed a filesystem device"
            )
        }
    }

    func openPrimaryArtifactExclusive(
        executionPath: String,
        expectedBytes: UInt64
    ) throws -> FileHandle {
        stateLock.lock()
        defer { stateLock.unlock() }
        guard state == .writing else {
            throw Self.contractError(
                45,
                "scientific transaction is closed before primary output open"
            )
        }
        guard executionPath == executionPaths.collision64 ||
                executionPath == executionPaths.hdr32,
              expectedBytes <= UInt64(Int64.max) else {
            throw Self.contractError(
                46,
                "scientific primary output path or byte count is invalid"
            )
        }
        try validateStagingIdentity()
        try validateOutputIsolation()
        let url = try Self.canonicalAbsolutePath(executionPath)
        guard url.deletingLastPathComponent().path == workDirectory.path,
              Self.safeLeaf(url.lastPathComponent) else {
            throw Self.contractError(
                47,
                "scientific primary output escaped the transaction work directory"
            )
        }
        let descriptor = url.lastPathComponent.withCString {
            openat(
                workDirectory.descriptor,
                $0,
                O_RDWR | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC,
                ScientificOutputTransaction.privateFileMode
            )
        }
        guard descriptor >= 0 else {
            throw Self.posixError(
                48,
                "failed to create scientific primary output exclusively"
            )
        }
        var keepDescriptor = false
        defer {
            if !keepDescriptor {
                Darwin.close(descriptor)
                _ = url.lastPathComponent.withCString {
                    unlinkat(workDirectory.descriptor, $0, 0)
                }
            }
        }
        var value = stat()
        guard fstat(descriptor, &value) == 0,
              (value.st_mode & S_IFMT) ==
                ScientificOutputTransaction.regularFileType,
              value.st_uid == getuid(),
              value.st_dev == workDirectory.device,
              value.st_nlink == 1,
              (value.st_mode & mode_t(0o077)) == 0,
              ftruncate(descriptor, off_t(expectedBytes)) == 0,
              fsync(workDirectory.descriptor) == 0 else {
            throw Self.posixError(
                49,
                "scientific primary output identity, size, or directory " +
                "durability check failed"
            )
        }
        try Self.validateNoExtendedACL(
            descriptor: descriptor,
            label: "scientific primary output \(url.path)",
            code: 55
        )
        try validateDirectoryEntryIdentity(
            directoryDescriptor: workDirectory.descriptor,
            leaf: url.lastPathComponent,
            expected: value,
            label: "scientific primary output"
        )
        try validateStagingIdentity()
        try validateOutputIsolation()
        transactionCreatedArtifactIdentities[executionPath] = FileIdentity(
            device: value.st_dev,
            inode: value.st_ino
        )
        keepDescriptor = true
        let handle = FileHandle(
            fileDescriptor: descriptor,
            closeOnDealloc: true
        )
        retainedPrimaryHandles.append(handle)
        retainedPrimaryHandlesByExecutionPath[executionPath] = handle
        return handle
    }

    /// Read and then seal one primary artifact through the exact descriptor
    /// retained when the transaction created it. The callback must use
    /// descriptor-relative reads such as `pread`; reopening `executionPath`
    /// would reintroduce mutable-path authority after rendering.
    ///
    /// The renderer-facing FileHandle is closed on every exit. A successful
    /// semantic scan therefore leaves no writable alias that can change the
    /// bytes before the terminal incomplete journal is committed.
    func withSealedPrimaryArtifactReadDescriptor<T>(
        executionPath: String,
        expectedBytes: UInt64,
        _ body: (Int32) throws -> T
    ) throws -> T {
        stateLock.lock()
        defer { stateLock.unlock() }
        guard state == .writing else {
            throw Self.contractError(
                87,
                "scientific transaction is closed before primary semantic scan"
            )
        }
        guard executionPath == executionPaths.collision64 ||
                executionPath == executionPaths.hdr32,
              expectedBytes <= UInt64(Int64.max),
              let retained =
                retainedPrimaryHandlesByExecutionPath[executionPath] else {
            throw Self.contractError(
                88,
                "scientific primary semantic scan has no retained descriptor"
            )
        }
        try retained.synchronize()
        let retainedDescriptor = retained.fileDescriptor
        var before = stat()
        guard retainedDescriptor >= 0,
              fstat(retainedDescriptor, &before) == 0,
              (before.st_mode & S_IFMT) ==
                ScientificOutputTransaction.regularFileType,
              before.st_uid == getuid(),
              before.st_dev == workDirectory.device,
              before.st_nlink == 1,
              (before.st_mode & mode_t(0o077)) == 0,
              before.st_size == off_t(expectedBytes),
              let expectedIdentity =
                transactionCreatedArtifactIdentities[executionPath],
              before.st_dev == expectedIdentity.device,
              before.st_ino == expectedIdentity.inode else {
            throw Self.contractError(
                89,
                "scientific primary descriptor identity or size changed before semantic scan"
            )
        }
        let duplicateDescriptor = Darwin.fcntl(
            retainedDescriptor,
            F_DUPFD_CLOEXEC,
            0
        )
        guard duplicateDescriptor >= 0 else {
            throw Self.posixError(
                90,
                "failed to duplicate retained scientific primary descriptor"
            )
        }
        defer {
            Darwin.close(duplicateDescriptor)
            try? retained.close()
            retainedPrimaryHandlesByExecutionPath.removeValue(
                forKey: executionPath
            )
        }
        var duplicateIdentity = stat()
        guard fstat(duplicateDescriptor, &duplicateIdentity) == 0,
              duplicateIdentity.st_dev == before.st_dev,
              duplicateIdentity.st_ino == before.st_ino,
              duplicateIdentity.st_size == before.st_size else {
            throw Self.contractError(
                91,
                "duplicated scientific primary descriptor changed identity"
            )
        }
        let result = try body(duplicateDescriptor)
        var after = stat()
        guard fstat(duplicateDescriptor, &after) == 0,
              after.st_dev == before.st_dev,
              after.st_ino == before.st_ino,
              after.st_nlink == before.st_nlink,
              after.st_size == before.st_size,
              after.st_mtimespec.tv_sec == before.st_mtimespec.tv_sec,
              after.st_mtimespec.tv_nsec == before.st_mtimespec.tv_nsec,
              after.st_ctimespec.tv_sec == before.st_ctimespec.tv_sec,
              after.st_ctimespec.tv_nsec == before.st_ctimespec.tv_nsec else {
            throw Self.contractError(
                92,
                "scientific primary artifact changed during semantic scan"
            )
        }
        try validateDirectoryEntryIdentity(
            directoryDescriptor: workDirectory.descriptor,
            leaf: URL(fileURLWithPath: executionPath).lastPathComponent,
            expected: after,
            label: "sealed scientific primary artifact"
        )
        return result
    }

    func writeMetadataArtifactExclusive(
        data: Data,
        executionPath: String
    ) throws {
        stateLock.lock()
        defer { stateLock.unlock() }
        guard state == .writing, !data.isEmpty else {
            throw Self.contractError(
                50,
                "scientific metadata write requires an open transaction " +
                "and non-empty payload"
            )
        }
        let allowedPaths = Set([
            executionPaths.collision64 + ".json",
            executionPaths.hdr32 + ".json",
            executionPaths.image + ".physics.json",
            executionPaths.image + ".exposure_debug.json",
        ])
        guard allowedPaths.contains(executionPath) else {
            throw Self.contractError(
                51,
                "scientific metadata output path is not transaction-owned"
            )
        }
        try validateStagingIdentity()
        try validateOutputIsolation()
        let url = try Self.canonicalAbsolutePath(executionPath)
        guard url.deletingLastPathComponent().path == workDirectory.path,
              Self.safeLeaf(url.lastPathComponent) else {
            throw Self.contractError(
                52,
                "scientific metadata escaped the transaction work directory"
            )
        }
        let descriptor = url.lastPathComponent.withCString {
            openat(
                workDirectory.descriptor,
                $0,
                O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC,
                ScientificOutputTransaction.privateFileMode
            )
        }
        guard descriptor >= 0 else {
            throw Self.posixError(
                53,
                "failed to create scientific metadata exclusively"
            )
        }
        var keepFile = false
        defer {
            Darwin.close(descriptor)
            if !keepFile {
                _ = url.lastPathComponent.withCString {
                    unlinkat(workDirectory.descriptor, $0, 0)
                }
            }
        }
        var value = stat()
        guard fstat(descriptor, &value) == 0,
              (value.st_mode & S_IFMT) ==
                ScientificOutputTransaction.regularFileType,
              value.st_uid == getuid(),
              value.st_dev == workDirectory.device,
              value.st_nlink == 1,
              (value.st_mode & mode_t(0o077)) == 0 else {
            throw Self.contractError(
                54,
                "scientific metadata file identity is invalid"
            )
        }
        try Self.validateNoExtendedACL(
            descriptor: descriptor,
            label: "scientific metadata \(url.path)",
            code: 59
        )
        try validateDirectoryEntryIdentity(
            directoryDescriptor: workDirectory.descriptor,
            leaf: url.lastPathComponent,
            expected: value,
            label: "scientific metadata"
        )
        try data.withUnsafeBytes { rawBuffer in
            var offset = 0
            while offset < rawBuffer.count {
                let count = Darwin.write(
                    descriptor,
                    rawBuffer.baseAddress!.advanced(by: offset),
                    rawBuffer.count - offset
                )
                if count < 0, errno == EINTR {
                    continue
                }
                guard count > 0 else {
                    throw Self.posixError(
                        55,
                        "failed to write scientific metadata"
                    )
                }
                offset += count
            }
        }
        guard fsync(descriptor) == 0,
              fsync(workDirectory.descriptor) == 0 else {
            throw Self.posixError(
                56,
                "failed to make scientific metadata durable"
            )
        }
        var finalValue = stat()
        guard fstat(descriptor, &finalValue) == 0 else {
            throw Self.posixError(
                60,
                "failed to restat scientific metadata"
            )
        }
        try Self.validateNoExtendedACL(
            descriptor: descriptor,
            label: "scientific metadata after write \(url.path)",
            code: 61
        )
        try validateDirectoryEntryIdentity(
            directoryDescriptor: workDirectory.descriptor,
            leaf: url.lastPathComponent,
            expected: finalValue,
            label: "scientific metadata after write"
        )
        try validateStagingIdentity()
        try validateOutputIsolation()
        transactionCreatedArtifactIdentities[executionPath] = FileIdentity(
            device: finalValue.st_dev,
            inode: finalValue.st_ino
        )
        keepFile = true
    }

    private func validateDirectoryEntryIdentity(
        directoryDescriptor: Int32,
        leaf: String,
        expected: stat,
        label: String
    ) throws {
        var current = stat()
        let result = leaf.withCString {
            fstatat(
                directoryDescriptor,
                $0,
                &current,
                AT_SYMLINK_NOFOLLOW
            )
        }
        guard result == 0,
              (current.st_mode & S_IFMT) ==
                ScientificOutputTransaction.regularFileType,
              current.st_uid == getuid(),
              current.st_dev == expected.st_dev,
              current.st_ino == expected.st_ino,
              current.st_nlink == 1 else {
            throw Self.contractError(
                56,
                "\(label) directory entry no longer names the verified file"
            )
        }
    }

    private func stableDigest(
        descriptor: Int32,
        leaf: String,
        label: String,
        expectedIdentity: FileIdentity?
    ) throws -> DescriptorDigest {
        var initial = stat()
        guard fstat(descriptor, &initial) == 0,
              (initial.st_mode & S_IFMT) ==
                ScientificOutputTransaction.regularFileType,
              initial.st_uid == getuid(),
              initial.st_nlink == 1,
              initial.st_dev == workDirectory.device else {
            throw Self.contractError(
                23,
                "\(label) is not a current-account, single-link, " +
                "same-device regular staging file"
            )
        }
        if let expectedIdentity {
            guard initial.st_dev == expectedIdentity.device,
                  initial.st_ino == expectedIdentity.inode else {
                throw Self.contractError(
                    62,
                    "\(label) no longer names the file created by the " +
                        "scientific output transaction"
                )
            }
        }
        try Self.validateNoExtendedACL(
            descriptor: descriptor,
            label: "\(label) staging file",
            code: 57
        )
        try validateDirectoryEntryIdentity(
            directoryDescriptor: workDirectory.descriptor,
            leaf: leaf,
            expected: initial,
            label: "\(label) staging file"
        )
        guard fchmod(
            descriptor,
            ScientificOutputTransaction.privateFileMode
        ) == 0 else {
            throw Self.posixError(
                24,
                "failed to make \(label) staging file private"
            )
        }
        var before = stat()
        guard fstat(descriptor, &before) == 0,
              (before.st_mode & S_IFMT) ==
                ScientificOutputTransaction.regularFileType,
              before.st_uid == initial.st_uid,
              before.st_dev == initial.st_dev,
              before.st_ino == initial.st_ino,
              before.st_nlink == 1,
              (before.st_mode & mode_t(0o077)) == 0 else {
            throw Self.contractError(
                44,
                "\(label) identity changed while it was made private"
            )
        }
        guard fsync(descriptor) == 0,
              lseek(descriptor, 0, SEEK_SET) == 0 else {
            throw Self.posixError(
                25,
                "failed to sync or rewind \(label) staging file"
            )
        }
        var hasher = SHA256()
        var bytesRead: UInt64 = 0
        var buffer = [UInt8](repeating: 0, count: 1024 * 1024)
        while true {
            let count = buffer.withUnsafeMutableBytes { rawBuffer in
                Darwin.read(
                    descriptor,
                    rawBuffer.baseAddress,
                    rawBuffer.count
                )
            }
            if count == 0 {
                break
            }
            if count < 0, errno == EINTR {
                continue
            }
            guard count > 0 else {
                throw Self.posixError(
                    26,
                    "failed while hashing \(label) staging file"
                )
            }
            hasher.update(data: Data(buffer[0..<Int(count)]))
            bytesRead += UInt64(count)
        }
        var after = stat()
        guard fstat(descriptor, &after) == 0,
              (after.st_mode & mode_t(0o077)) == 0,
              after.st_dev == before.st_dev,
              after.st_ino == before.st_ino,
              after.st_nlink == 1,
              after.st_size == before.st_size,
              after.st_mtimespec.tv_sec == before.st_mtimespec.tv_sec,
              after.st_mtimespec.tv_nsec == before.st_mtimespec.tv_nsec,
              after.st_ctimespec.tv_sec == before.st_ctimespec.tv_sec,
              after.st_ctimespec.tv_nsec == before.st_ctimespec.tv_nsec,
              bytesRead == UInt64(max(after.st_size, 0)) else {
            throw Self.contractError(
                27,
                "\(label) staging file changed while it was verified"
            )
        }
        try Self.validateNoExtendedACL(
            descriptor: descriptor,
            label: "\(label) staging file after hashing",
            code: 58
        )
        try validateDirectoryEntryIdentity(
            directoryDescriptor: workDirectory.descriptor,
            leaf: leaf,
            expected: after,
            label: "\(label) staging file after hashing"
        )
        return DescriptorDigest(
            sizeBytes: bytesRead,
            sha256: hasher.finalize().map {
                String(format: "%02x", $0)
            }.joined()
        )
    }

    private func normalizedBlockerLabel(_ label: String) -> String {
        String(label.uppercased().map {
            $0.isLetter || $0.isNumber ? $0 : "_"
        })
    }

    private func recordArtifact(
        _ artifact: ScientificStagedArtifact
    ) throws -> (
        record: ScientificStagedArtifactRecord,
        blocker: String?
    ) {
        try validateStagingIdentity()
        try validateOutputIsolation()
        let url = try Self.canonicalAbsolutePath(artifact.executionPath)
        guard url.deletingLastPathComponent().path ==
                workDirectory.path,
              Self.safeLeaf(url.lastPathComponent) else {
            throw Self.contractError(
                28,
                "scientific artifact escaped the transaction work directory"
            )
        }
        let descriptor = url.lastPathComponent.withCString {
            openat(
                workDirectory.descriptor,
                $0,
                O_RDONLY | O_NOFOLLOW | O_CLOEXEC
            )
        }
        if descriptor < 0, errno == ENOENT {
            return (
                ScientificStagedArtifactRecord(
                    requestedPath: artifact.requestedPath,
                    path: artifact.executionPath,
                    sizeBytes: 0,
                    sha256: "",
                    status: "MISSING-INCOMPLETE"
                ),
                normalizedBlockerLabel(artifact.label) +
                    "_STAGED_ARTIFACT_MISSING"
            )
        }
        guard descriptor >= 0 else {
            throw Self.posixError(
                29,
                "failed to open staged \(artifact.label) without following links"
            )
        }
        defer { Darwin.close(descriptor) }
        let digest = try stableDigest(
            descriptor: descriptor,
            leaf: url.lastPathComponent,
            label: artifact.label,
            expectedIdentity:
                transactionCreatedArtifactIdentities[
                    artifact.executionPath
                ]
        )
        try validateStagingIdentity()
        try validateOutputIsolation()
        return (
            ScientificStagedArtifactRecord(
                requestedPath: artifact.requestedPath,
                path: artifact.executionPath,
                sizeBytes: digest.sizeBytes,
                sha256: digest.sha256,
                status: "STAGED-HASHED-INCOMPLETE"
            ),
            nil
        )
    }

    func inventory(
        artifacts: [ScientificStagedArtifact]
    ) throws -> ScientificStagedArtifactInventory {
        stateLock.lock()
        defer { stateLock.unlock() }
        guard state == .writing else {
            throw Self.contractError(
                63,
                "scientific transaction is closed before artifact inventory"
            )
        }
        return try inventoryUnlocked(artifacts: artifacts)
    }

    /// Caller must hold `stateLock` and establish `state == .writing`.
    private func inventoryUnlocked(
        artifacts: [ScientificStagedArtifact]
    ) throws -> ScientificStagedArtifactInventory {
        guard !artifacts.isEmpty,
              Set(artifacts.map(\.label)).count == artifacts.count,
              Set(artifacts.map(\.requestedPath)).count ==
                artifacts.count,
              Set(artifacts.map(\.executionPath)).count ==
                artifacts.count else {
            throw Self.contractError(
                30,
                "scientific staged artifact inventory is empty or ambiguous"
            )
        }
        var records = [String: ScientificStagedArtifactRecord]()
        var blockers = [String]()
        for artifact in artifacts {
            let result = try recordArtifact(artifact)
            records[artifact.label] = result.record
            if let blocker = result.blocker {
                blockers.append(blocker)
            }
        }
        guard fsync(workDirectory.descriptor) == 0 else {
            throw Self.posixError(
                43,
                "failed to make scientific work-directory entries durable"
            )
        }
        return ScientificStagedArtifactInventory(
            records: records,
            blockers: Array(Set(blockers)).sorted()
        )
    }

    private func writeJournalExclusive(
        data: Data,
        leaf: String,
        terminalStateOnCommit: State? = nil
    ) throws -> String {
        guard !data.isEmpty, Self.safeLeaf(leaf) else {
            throw Self.contractError(
                31,
                "scientific transaction journal entry is empty or unsafe"
            )
        }
        try validateStagingIdentity()
        try validateOutputIsolation()
        let publishedPath = journalDirectory.path + "/" + leaf
        let temporaryLeaf = "." + leaf + ".tmp." +
            UUID().uuidString.lowercased()
        let descriptor = temporaryLeaf.withCString {
            openat(
                journalDirectory.descriptor,
                $0,
                O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC,
                ScientificOutputTransaction.privateFileMode
            )
        }
        guard descriptor >= 0 else {
            throw Self.posixError(
                32,
                "failed to create scientific transaction journal temporary"
            )
        }
        var keepTemporary = true
        defer {
            Darwin.close(descriptor)
            if keepTemporary {
                _ = temporaryLeaf.withCString {
                    unlinkat(journalDirectory.descriptor, $0, 0)
                }
            }
        }
        try data.withUnsafeBytes { rawBuffer in
            var offset = 0
            while offset < rawBuffer.count {
                let count = Darwin.write(
                    descriptor,
                    rawBuffer.baseAddress!.advanced(by: offset),
                    rawBuffer.count - offset
                )
                if count < 0, errno == EINTR {
                    continue
                }
                guard count > 0 else {
                    throw Self.posixError(
                        33,
                        "failed to write scientific transaction journal"
                    )
                }
                offset += count
            }
        }
        guard fsync(descriptor) == 0 else {
            throw Self.posixError(
                34,
                "failed to sync scientific transaction journal"
            )
        }
        let checkpointPrefix =
            leaf == "begin.json" ? "begin-journal" : "terminal-journal"
        Self.testSIGKILLCheckpoint(checkpointPrefix + "-before-rename")
        let renamed = temporaryLeaf.withCString { sourcePointer in
            leaf.withCString { destinationPointer in
                renameatx_np(
                    journalDirectory.descriptor,
                    sourcePointer,
                    journalDirectory.descriptor,
                    destinationPointer,
                    UInt32(RENAME_EXCL)
                ) == 0
            }
        }
        guard renamed else {
            throw Self.posixError(
                35,
                "scientific transaction journal destination exists or " +
                "cannot be published"
            )
        }
        keepTemporary = false
        Self.testSIGKILLCheckpoint(checkpointPrefix + "-after-rename")
        // renameatx_np(RENAME_EXCL) is the journal commit point. A later
        // directory-sync or postcondition error must not leave a terminal
        // transaction writable, because that could publish a second,
        // contradictory terminal journal beside the committed first one.
        if let terminalStateOnCommit {
            state = terminalStateOnCommit
            terminalJournalPath = publishedPath
            closeRetainedPrimaryHandles()
            releaseBindingLock()
        }
        guard fsync(journalDirectory.descriptor) == 0 else {
            throw Self.posixError(
                36,
                "failed to sync scientific transaction journal directory"
            )
        }
        if terminalStateOnCommit != nil {
            terminalJournalDurabilityConfirmed = true
        }
        try validateStagingIdentity()
        try validateOutputIsolation()
        return publishedPath
    }

    func writeIncompleteResultExclusive(data: Data) throws -> String {
        stateLock.lock()
        defer { stateLock.unlock() }
        if state == .incompleteClosed,
           let terminalJournalPath {
            return terminalJournalPath
        }
        guard state == .writing else {
            throw Self.contractError(
                37,
                "scientific transaction is already closed"
            )
        }
        let path = try writeJournalExclusive(
            data: data,
            leaf: "incomplete-scoped-result.json",
            terminalStateOnCommit: .incompleteClosed
        )
        assert(path == incompleteResultPath)
        return path
    }

    private func failureArtifacts() -> [ScientificStagedArtifact] {
        [
            ScientificStagedArtifact(
                label: "collision64",
                requestedPath: requestedPaths.collision64,
                executionPath: executionPaths.collision64
            ),
            ScientificStagedArtifact(
                label: "hdr32",
                requestedPath: requestedPaths.hdr32,
                executionPath: executionPaths.hdr32
            ),
            ScientificStagedArtifact(
                label: "image",
                requestedPath: requestedPaths.image,
                executionPath: executionPaths.image
            ),
            ScientificStagedArtifact(
                label: "collisionMetadata",
                requestedPath: requestedPaths.collision64 + ".json",
                executionPath: executionPaths.collision64 + ".json"
            ),
            ScientificStagedArtifact(
                label: "hdr32Metadata",
                requestedPath: requestedPaths.hdr32 + ".json",
                executionPath: executionPaths.hdr32 + ".json"
            ),
            ScientificStagedArtifact(
                label: "imagePhysicsMetadata",
                requestedPath: requestedPaths.image + ".physics.json",
                executionPath: executionPaths.image + ".physics.json"
            ),
            ScientificStagedArtifact(
                label: "exposureDiagnostics",
                requestedPath:
                    requestedPaths.image + ".exposure_debug.json",
                executionPath:
                    executionPaths.image + ".exposure_debug.json"
            ),
        ]
    }

    func closeIncompleteAfterFailure(
        _ renderError: Error
    ) throws -> String {
        stateLock.lock()
        defer { stateLock.unlock() }
        if state == .incompleteClosed,
           let terminalJournalPath {
            return terminalJournalPath
        }
        guard state == .writing else {
            throw Self.contractError(
                39,
                "scientific transaction is already closed"
            )
        }
        let inventory = try inventoryUnlocked(
            artifacts: failureArtifacts()
        )
        let nsError = renderError as NSError
        let blockers = Array(Set(
            Self.currentBlockers +
            inventory.blockers +
            ["RENDER_EXECUTION_FAILED"]
        )).sorted()
        let manifest = ScientificFailedRenderTransactionManifestV1(
            schema:
                "blackhole-scientific-render-failure-transaction-v1",
            status: "RENDER-FAILED-STAGED-INCOMPLETE",
            transactionSchema: Self.schema,
            runBindingID: runBindingID,
            attemptID: attemptID,
            requestedOutputs: requestedPaths,
            executionOutputs: executionPaths,
            records: inventory.records,
            blockers: blockers,
            errorDomain: nsError.domain,
            errorCode: nsError.code,
            errorDescription: nsError.localizedDescription,
            aliasesPublished: false,
            resultSigned: false,
            fullRendererPromotion: false,
            wholeRendererPromotionAllowed: false
        )
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let path = try writeJournalExclusive(
            data: try encoder.encode(manifest),
            leaf: "render-failure-custody.json",
            terminalStateOnCommit: .incompleteClosed
        )
        return path
    }
}
