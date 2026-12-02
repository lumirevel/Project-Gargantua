import Foundation
import CryptoKit
import Darwin

struct ScientificQuarantineArtifact {
    let label: String
    let requestedPath: String
}

struct ScientificQuarantinedArtifactRecord: Codable {
    var requestedPath: String
    var path: String
    var sizeBytes: UInt64
    var sha256: String
    var status: String
}

struct ScientificOutputQuarantineOutcome {
    var schema: String
    var runID: String
    var status: String
    var records: [String: ScientificQuarantinedArtifactRecord]
    var blockers: [String]
}

private struct ScientificRenderFailureCustodyManifestV1: Codable {
    var schema: String
    var status: String
    var quarantineSchema: String
    var quarantineStatus: String
    var quarantineRunID: String
    var records: [String: ScientificQuarantinedArtifactRecord]
    var blockers: [String]
    var fullRendererPromotion: Bool
    var wholeRendererPromotionAllowed: Bool
}

/// Keeps a render that failed post-render scientific completion checks from
/// remaining under ordinary image/HDR/collision names.
///
/// This is artifact custody only. It does not alter radiance, physical state,
/// presentation, admission, or completion. In particular, quarantine can
/// never upgrade an incomplete render into a completed scientific result.
enum ScientificOutputQuarantine {
    static let schema = "blackhole-scientific-output-quarantine-v1"
    static let namespaceMarker = ".incomplete-scoped."

    private static let regularFileType = mode_t(S_IFREG)
    private static let directoryFileType = mode_t(S_IFDIR)
    private static let writeMask = mode_t(S_IWGRP | S_IWOTH)

    private struct ParentPath {
        var path: String
        var leaf: String
        var descriptor: Int32
        var device: dev_t
        var inode: ino_t
    }

    private struct DescriptorDigest {
        var sizeBytes: UInt64
        var sha256: String
        var statValue: stat
    }

    private static func posixError(
        _ code: Int,
        _ message: String
    ) -> NSError {
        let errorNumber = errno
        return NSError(
            domain: "Blackhole.ScientificOutputQuarantine",
            code: code,
            userInfo: [
                NSLocalizedDescriptionKey:
                    "\(message) (errno=\(errorNumber): " +
                    String(cString: strerror(errorNumber)) + ")",
            ]
        )
    }

    private static func contractError(
        _ code: Int,
        _ message: String
    ) -> NSError {
        NSError(
            domain: "Blackhole.ScientificOutputQuarantine",
            code: code,
            userInfo: [NSLocalizedDescriptionKey: message]
        )
    }

    private static func normalizedLabel(_ label: String) -> String {
        let scalars = label.uppercased().unicodeScalars.map { scalar in
            CharacterSet.alphanumerics.contains(scalar)
                ? Character(String(scalar))
                : "_"
        }
        return String(scalars)
    }

    private static func validateRunID(_ runID: String) throws {
        let allowed = CharacterSet(
            charactersIn:
                "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
        )
        guard !runID.isEmpty,
              runID.utf8.count <= 80,
              runID.unicodeScalars.allSatisfy({
                  allowed.contains($0)
              }) else {
            throw contractError(1, "unsafe scientific quarantine run ID")
        }
    }

    private static func openStableParent(
        for path: String,
        requirePrivateWritableParent: Bool
    ) throws -> ParentPath {
        let url = URL(fileURLWithPath: path, isDirectory: false)
            .standardizedFileURL
        guard NSString(string: path).isAbsolutePath,
              url.path == path else {
            throw contractError(
                2,
                "scientific artifact path must be canonical and absolute: \(path)"
            )
        }
        let parentURL = url.deletingLastPathComponent().standardizedFileURL
        let leaf = url.lastPathComponent
        guard !leaf.isEmpty,
              leaf != ".",
              leaf != "..",
              !leaf.contains("/") else {
            throw contractError(3, "unsafe scientific artifact leaf: \(path)")
        }
        guard parentURL.resolvingSymlinksInPath().path == parentURL.path else {
            throw contractError(
                4,
                "scientific artifact parent contains a symlink: \(parentURL.path)"
            )
        }
        let parentDescriptor = Darwin.open(
            parentURL.path,
            O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC
        )
        guard parentDescriptor >= 0 else {
            throw posixError(
                5,
                "failed to open scientific artifact parent \(parentURL.path)"
            )
        }
        var parentStat = stat()
        guard fstat(parentDescriptor, &parentStat) == 0,
              (parentStat.st_mode & S_IFMT) == directoryFileType else {
            let savedErrno = errno
            Darwin.close(parentDescriptor)
            errno = savedErrno
            throw posixError(
                6,
                "scientific artifact parent is not a directory \(parentURL.path)"
            )
        }
        if requirePrivateWritableParent {
            guard parentStat.st_uid == getuid(),
                  (parentStat.st_mode & writeMask) == 0 else {
                Darwin.close(parentDescriptor)
                throw contractError(
                    7,
                    "paper-grade output parent must be current-account owned " +
                    "and not group/world writable: \(parentURL.path)"
                )
            }
        }
        return ParentPath(
            path: parentURL.path,
            leaf: leaf,
            descriptor: parentDescriptor,
            device: parentStat.st_dev,
            inode: parentStat.st_ino
        )
    }

    private static func pathStat(
        parentDescriptor: Int32,
        leaf: String
    ) -> stat? {
        var value = stat()
        let result = leaf.withCString {
            fstatat(
                parentDescriptor,
                $0,
                &value,
                AT_SYMLINK_NOFOLLOW
            )
        }
        if result == 0 {
            return value
        }
        return nil
    }

    private static func stableDigest(
        descriptor: Int32,
        label: String
    ) throws -> DescriptorDigest {
        var before = stat()
        guard fstat(descriptor, &before) == 0,
              (before.st_mode & S_IFMT) == regularFileType,
              before.st_size > 0,
              before.st_uid == getuid(),
              before.st_nlink == 1 else {
            throw posixError(
                8,
                "\(label) is not a nonempty current-account regular file"
            )
        }
        guard lseek(descriptor, 0, SEEK_SET) == 0 else {
            throw posixError(9, "failed to rewind \(label)")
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
            guard count > 0 else {
                if errno == EINTR {
                    continue
                }
                throw posixError(10, "failed while hashing \(label)")
            }
            hasher.update(data: Data(buffer[0..<Int(count)]))
            bytesRead += UInt64(count)
        }
        var after = stat()
        guard fstat(descriptor, &after) == 0,
              before.st_dev == after.st_dev,
              before.st_ino == after.st_ino,
              before.st_nlink == after.st_nlink,
              after.st_nlink == 1,
              before.st_size == after.st_size,
              before.st_mtimespec.tv_sec == after.st_mtimespec.tv_sec,
              before.st_mtimespec.tv_nsec == after.st_mtimespec.tv_nsec,
              before.st_ctimespec.tv_sec == after.st_ctimespec.tv_sec,
              before.st_ctimespec.tv_nsec == after.st_ctimespec.tv_nsec,
              bytesRead == UInt64(after.st_size) else {
            throw contractError(11, "\(label) changed while it was hashed")
        }
        let digest = hasher.finalize().map {
            String(format: "%02x", $0)
        }.joined()
        return DescriptorDigest(
            sizeBytes: bytesRead,
            sha256: digest,
            statValue: after
        )
    }

    private static func renameExclusive(
        parentDescriptor: Int32,
        sourceLeaf: String,
        destinationLeaf: String
    ) -> Bool {
        sourceLeaf.withCString { sourcePointer in
            destinationLeaf.withCString { destinationPointer in
                renameatx_np(
                    parentDescriptor,
                    sourcePointer,
                    parentDescriptor,
                    destinationPointer,
                    UInt32(RENAME_EXCL)
                ) == 0
            }
        }
    }

    private static func unlinkEntry(
        parentDescriptor: Int32,
        leaf: String
    ) {
        _ = leaf.withCString {
            unlinkat(parentDescriptor, $0, 0)
        }
    }

    private static func pathByAppendingLeaf(
        parentPath: String,
        leaf: String
    ) -> String {
        URL(
            fileURLWithPath: parentPath,
            isDirectory: true
        ).appendingPathComponent(leaf, isDirectory: false)
            .standardizedFileURL.path
    }

    private static func verifiedDestinationPath(
        parent: ParentPath,
        leaf: String
    ) throws -> String {
        let reopened = Darwin.open(
            parent.path,
            O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC
        )
        guard reopened >= 0 else {
            throw posixError(
                33,
                "failed to reopen scientific artifact parent path"
            )
        }
        defer { Darwin.close(reopened) }
        var reopenedStat = stat()
        guard fstat(reopened, &reopenedStat) == 0,
              (reopenedStat.st_mode & S_IFMT) == directoryFileType,
              reopenedStat.st_dev == parent.device,
              reopenedStat.st_ino == parent.inode else {
            throw contractError(
                34,
                "scientific artifact parent path identity changed"
            )
        }
        return pathByAppendingLeaf(parentPath: parent.path, leaf: leaf)
    }

    private static func paperGradeOutputArtifacts(
        collisionPath: String,
        hdr32Path: String,
        imagePath: String
    ) -> [ScientificQuarantineArtifact] {
        [
            ScientificQuarantineArtifact(
                label: "collision64",
                requestedPath: collisionPath
            ),
            ScientificQuarantineArtifact(
                label: "hdr32",
                requestedPath: hdr32Path
            ),
            ScientificQuarantineArtifact(
                label: "image",
                requestedPath: imagePath
            ),
            ScientificQuarantineArtifact(
                label: "hdr32Metadata",
                requestedPath: hdr32Path + ".json"
            ),
            ScientificQuarantineArtifact(
                label: "collisionMetadata",
                requestedPath: collisionPath + ".json"
            ),
            ScientificQuarantineArtifact(
                label: "imagePhysicsMetadata",
                requestedPath: imagePath + ".physics.json"
            ),
            ScientificQuarantineArtifact(
                label: "exposureDiagnostics",
                requestedPath: imagePath + ".exposure_debug.json"
            ),
            ScientificQuarantineArtifact(
                label: "ordinaryScienceResult",
                requestedPath: imagePath + ".science-result.json"
            ),
        ]
    }

    private static func copyRegularArtifactToEmergencyQuarantine(
        sourceDescriptor: Int32,
        sourceDigest: DescriptorDigest,
        label: String
    ) throws -> ScientificQuarantinedArtifactRecord {
        var template = Array(
            (
                "/private/tmp/blackhole-incomplete-scoped." +
                "XXXXXX"
            ).utf8CString
        )
        guard mkdtemp(&template) != nil else {
            throw posixError(
                25,
                "failed to create emergency scientific quarantine directory"
            )
        }
        let directoryPath = String(cString: template)
        _ = chmod(directoryPath, S_IRWXU)
        var keepDirectory = true
        defer {
            if keepDirectory {
                _ = directoryPath.withCString { Darwin.rmdir($0) }
            }
        }
        let directoryDescriptor = Darwin.open(
            directoryPath,
            O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC
        )
        guard directoryDescriptor >= 0 else {
            throw posixError(
                26,
                "failed to open emergency scientific quarantine directory"
            )
        }
        defer { Darwin.close(directoryDescriptor) }
        let leaf = label.lowercased() + ".incomplete"
        let destinationDescriptor = leaf.withCString {
            openat(
                directoryDescriptor,
                $0,
                O_RDWR | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC,
                S_IRUSR | S_IWUSR
            )
        }
        guard destinationDescriptor >= 0 else {
            throw posixError(
                27,
                "failed to create emergency scientific quarantine artifact"
            )
        }
        var keepDestination = true
        defer {
            Darwin.close(destinationDescriptor)
            if keepDestination {
                unlinkEntry(
                    parentDescriptor: directoryDescriptor,
                    leaf: leaf
                )
            }
        }

        var offset: UInt64 = 0
        var buffer = [UInt8](repeating: 0, count: 1024 * 1024)
        while offset < sourceDigest.sizeBytes {
            let requested = min(
                buffer.count,
                Int(sourceDigest.sizeBytes - offset)
            )
            let count = buffer.withUnsafeMutableBytes { rawBuffer in
                pread(
                    sourceDescriptor,
                    rawBuffer.baseAddress,
                    requested,
                    off_t(offset)
                )
            }
            if count < 0, errno == EINTR {
                continue
            }
            guard count > 0 else {
                throw posixError(
                    28,
                    "failed to copy emergency scientific quarantine artifact"
                )
            }
            var writtenOffset = 0
            while writtenOffset < count {
                let written = buffer.withUnsafeBytes { rawBuffer in
                    Darwin.write(
                        destinationDescriptor,
                        rawBuffer.baseAddress!.advanced(
                            by: writtenOffset
                        ),
                        count - writtenOffset
                    )
                }
                if written < 0, errno == EINTR {
                    continue
                }
                guard written > 0 else {
                    throw posixError(
                        29,
                        "failed to write emergency quarantine artifact"
                    )
                }
                writtenOffset += written
            }
            offset += UInt64(count)
        }
        guard fsync(destinationDescriptor) == 0 else {
            throw posixError(
                30,
                "failed to sync emergency quarantine artifact"
            )
        }
        let copiedDigest = try stableDigest(
            descriptor: destinationDescriptor,
            label: label + "_EMERGENCY_QUARANTINE"
        )
        guard copiedDigest.sizeBytes == sourceDigest.sizeBytes,
              copiedDigest.sha256 == sourceDigest.sha256 else {
            throw contractError(
                31,
                "emergency scientific quarantine copy hash mismatch"
            )
        }
        guard fsync(directoryDescriptor) == 0 else {
            throw posixError(
                32,
                "failed to sync emergency scientific quarantine directory"
            )
        }
        keepDestination = false
        keepDirectory = false
        let path = URL(
            fileURLWithPath: directoryPath,
            isDirectory: true
        ).appendingPathComponent(leaf, isDirectory: false).path
        return ScientificQuarantinedArtifactRecord(
            requestedPath: "",
            path: path,
            sizeBytes: copiedDigest.sizeBytes,
            sha256: copiedDigest.sha256,
            status: "QUARANTINED-HASHED-EMERGENCY"
        )
    }

    private static func moveEntryFailClosed(
        parent: ParentPath,
        sourceStat: stat,
        label: String,
        runID: String,
        blockers: inout [String]
    ) -> String? {
        let primaryLeaf = parent.leaf + namespaceMarker + runID
        if renameExclusive(
            parentDescriptor: parent.descriptor,
            sourceLeaf: parent.leaf,
            destinationLeaf: primaryLeaf
        ) {
            return primaryLeaf
        }
        blockers.append("\(label)_PRIMARY_QUARANTINE_MOVE_FAILED")

        // A pre-existing quarantine entry is never replaced. Roll forward to
        // an exclusive recovery name so a partial move cannot leave this
        // render under its ordinary source name.
        for _ in 0..<8 {
            let recoveryLeaf = primaryLeaf + ".recovery." +
                UUID().uuidString.lowercased()
            if renameExclusive(
                parentDescriptor: parent.descriptor,
                sourceLeaf: parent.leaf,
                destinationLeaf: recoveryLeaf
            ) {
                blockers.append("\(label)_QUARANTINED_TO_RECOVERY_NAME")
                return recoveryLeaf
            }
        }

        // If an entry was concurrently swapped, do not remove it. The original
        // renderer-owned inode remains available through its open descriptor,
        // and the unresolved ordinary path is a hard blocker.
        if let current = pathStat(
            parentDescriptor: parent.descriptor,
            leaf: parent.leaf
        ), current.st_dev != sourceStat.st_dev ||
            current.st_ino != sourceStat.st_ino {
            blockers.append("\(label)_SOURCE_ENTRY_CHANGED_DURING_QUARANTINE")
        } else {
            blockers.append("\(label)_ORDINARY_PATH_COULD_NOT_BE_QUARANTINED")
        }
        return nil
    }

    private static func quarantineOne(
        _ artifact: ScientificQuarantineArtifact,
        runID: String
    ) -> (
        record: ScientificQuarantinedArtifactRecord,
        blockers: [String]
    ) {
        let label = normalizedLabel(artifact.label)
        var blockers = [String]()
        var parent: ParentPath
        do {
            parent = try openStableParent(
                for: artifact.requestedPath,
                requirePrivateWritableParent: true
            )
        } catch {
            blockers.append("\(label)_UNSAFE_PARENT_OR_PATH")
            return (
                ScientificQuarantinedArtifactRecord(
                    requestedPath: artifact.requestedPath,
                    path: "",
                    sizeBytes: 0,
                    sha256: "",
                    status: "UNQUARANTINED-INVALID"
                ),
                blockers
            )
        }
        defer { Darwin.close(parent.descriptor) }

        guard let sourceStat = pathStat(
            parentDescriptor: parent.descriptor,
            leaf: parent.leaf
        ) else {
            blockers.append("\(label)_SOURCE_MISSING")
            return (
                ScientificQuarantinedArtifactRecord(
                    requestedPath: artifact.requestedPath,
                    path: "",
                    sizeBytes: 0,
                    sha256: "",
                    status: "MISSING"
                ),
                blockers
            )
        }

        let sourceType = sourceStat.st_mode & S_IFMT
        var sourceDescriptor: Int32 = -1
        var sourceDigest: DescriptorDigest?
        if sourceType == regularFileType {
            if sourceStat.st_nlink != 1 {
                blockers.append("\(label)_SOURCE_LINK_COUNT_NOT_ONE")
            }
            sourceDescriptor = parent.leaf.withCString {
                openat(
                    parent.descriptor,
                    $0,
                    O_RDONLY | O_NOFOLLOW | O_CLOEXEC
                )
            }
            if sourceDescriptor >= 0,
               sourceStat.st_nlink == 1 {
                do {
                    sourceDigest = try stableDigest(
                        descriptor: sourceDescriptor,
                        label: label
                    )
                } catch {
                    blockers.append("\(label)_SOURCE_HASH_FAILED")
                }
            } else if sourceDescriptor < 0 {
                blockers.append("\(label)_SOURCE_OPEN_FAILED")
            }
        } else if sourceType == mode_t(S_IFLNK) {
            blockers.append("\(label)_SOURCE_WAS_SYMLINK")
        } else {
            blockers.append("\(label)_SOURCE_WAS_NONREGULAR")
        }
        defer {
            if sourceDescriptor >= 0 {
                Darwin.close(sourceDescriptor)
            }
        }

        guard let movedLeaf = moveEntryFailClosed(
            parent: parent,
            sourceStat: sourceStat,
            label: label,
            runID: runID,
            blockers: &blockers
        ) else {
            if sourceType == regularFileType,
               sourceDescriptor >= 0,
               let sourceDigest {
                do {
                    var emergency =
                        try copyRegularArtifactToEmergencyQuarantine(
                            sourceDescriptor: sourceDescriptor,
                            sourceDigest: sourceDigest,
                            label: label
                        )
                    emergency.requestedPath = artifact.requestedPath
                    if let current = pathStat(
                        parentDescriptor: parent.descriptor,
                        leaf: parent.leaf
                    ), current.st_dev == sourceStat.st_dev,
                       current.st_ino == sourceStat.st_ino {
                        unlinkEntry(
                            parentDescriptor: parent.descriptor,
                            leaf: parent.leaf
                        )
                    }
                    if let current = pathStat(
                        parentDescriptor: parent.descriptor,
                        leaf: parent.leaf
                    ), current.st_dev == sourceStat.st_dev,
                       current.st_ino == sourceStat.st_ino {
                        blockers.append(
                            "\(label)_ORDINARY_RENDERER_INODE_REMAINS_" +
                            "AFTER_EMERGENCY_COPY"
                        )
                        emergency.status =
                            "QUARANTINED-HASHED-EMERGENCY-" +
                            "ORDINARY-PATH-BLOCKED"
                    } else {
                        blockers.append(
                            "\(label)_EMERGENCY_COPY_PRESERVED_AND_" +
                            "ORDINARY_RENDERER_INODE_REMOVED"
                        )
                    }
                    return (emergency, blockers)
                } catch {
                    blockers.append(
                        "\(label)_EMERGENCY_QUARANTINE_COPY_FAILED"
                    )
                }
            }

            // Last-resort revocation: if the exact renderer-owned directory
            // entry still exists, remove that name rather than leave a
            // plausibly scientific artifact in the ordinary namespace. This
            // is reached only after exclusive rename and preservation-copy
            // attempts failed, and is itself recorded as evidence loss.
            if let current = pathStat(
                parentDescriptor: parent.descriptor,
                leaf: parent.leaf
            ), current.st_dev == sourceStat.st_dev,
               current.st_ino == sourceStat.st_ino,
               sourceType != directoryFileType {
                unlinkEntry(
                    parentDescriptor: parent.descriptor,
                    leaf: parent.leaf
                )
            }
            if let current = pathStat(
                parentDescriptor: parent.descriptor,
                leaf: parent.leaf
            ), current.st_dev == sourceStat.st_dev,
               current.st_ino == sourceStat.st_ino {
                blockers.append("\(label)_ORDINARY_RENDERER_INODE_REMAINS")
            } else {
                blockers.append(
                    "\(label)_ORDINARY_PATH_REVOKED_WITHOUT_" +
                    "PRESERVED_COPY"
                )
            }
            return (
                ScientificQuarantinedArtifactRecord(
                    requestedPath: artifact.requestedPath,
                    path: "",
                    sizeBytes: 0,
                    sha256: "",
                    status: "QUARANTINE-FAILED-OUTPUT-REVOKED"
                ),
                blockers
            )
        }
        var movedPath = ""
        do {
            movedPath = try verifiedDestinationPath(
                parent: parent,
                leaf: movedLeaf
            )
        } catch {
            blockers.append("\(label)_PARENT_PATH_IDENTITY_CHANGED")
        }
        if pathStat(
            parentDescriptor: parent.descriptor,
            leaf: parent.leaf
        ) != nil {
            blockers.append("\(label)_ORDINARY_PATH_REMAINS")
        }

        guard let movedStat = pathStat(
            parentDescriptor: parent.descriptor,
            leaf: movedLeaf
        ) else {
            blockers.append("\(label)_QUARANTINE_ENTRY_MISSING")
            return (
                ScientificQuarantinedArtifactRecord(
                    requestedPath: artifact.requestedPath,
                    path: movedPath,
                    sizeBytes: 0,
                    sha256: "",
                    status: "QUARANTINE-MISSING"
                ),
                blockers
            )
        }
        guard movedStat.st_dev == sourceStat.st_dev,
              movedStat.st_ino == sourceStat.st_ino else {
            blockers.append("\(label)_QUARANTINE_IDENTITY_MISMATCH")
            return (
                ScientificQuarantinedArtifactRecord(
                    requestedPath: artifact.requestedPath,
                    path: movedPath,
                    sizeBytes: 0,
                    sha256: "",
                    status: "QUARANTINED-INVALID"
                ),
                blockers
            )
        }
        guard movedStat.st_nlink == 1 else {
            blockers.append("\(label)_SOURCE_LINK_COUNT_NOT_ONE")
            return (
                ScientificQuarantinedArtifactRecord(
                    requestedPath: artifact.requestedPath,
                    path: movedPath,
                    sizeBytes: 0,
                    sha256: "",
                    status: "QUARANTINED-LINKED-INVALID"
                ),
                blockers
            )
        }
        guard sourceType == regularFileType,
              let sourceDigest else {
            return (
                ScientificQuarantinedArtifactRecord(
                    requestedPath: artifact.requestedPath,
                    path: movedPath,
                    sizeBytes: 0,
                    sha256: "",
                    status: "QUARANTINED-NONREGULAR-INVALID"
                ),
                blockers
            )
        }

        let destinationDescriptor = movedLeaf.withCString {
            openat(
                parent.descriptor,
                $0,
                O_RDONLY | O_NOFOLLOW | O_CLOEXEC
            )
        }
        guard destinationDescriptor >= 0 else {
            blockers.append("\(label)_QUARANTINE_OPEN_FAILED")
            return (
                ScientificQuarantinedArtifactRecord(
                    requestedPath: artifact.requestedPath,
                    path: movedPath,
                    sizeBytes: sourceDigest.sizeBytes,
                    sha256: "",
                    status: "QUARANTINED-INVALID"
                ),
                blockers
            )
        }
        defer { Darwin.close(destinationDescriptor) }
        do {
            let destinationDigest = try stableDigest(
                descriptor: destinationDescriptor,
                label: label + "_QUARANTINE"
            )
            guard destinationDigest.statValue.st_dev ==
                    sourceDigest.statValue.st_dev,
                  destinationDigest.statValue.st_ino ==
                    sourceDigest.statValue.st_ino,
                  destinationDigest.sizeBytes == sourceDigest.sizeBytes,
                  destinationDigest.sha256 == sourceDigest.sha256 else {
                blockers.append("\(label)_QUARANTINE_HASH_MISMATCH")
                return (
                    ScientificQuarantinedArtifactRecord(
                        requestedPath: artifact.requestedPath,
                        path: movedPath,
                        sizeBytes: destinationDigest.sizeBytes,
                        sha256: destinationDigest.sha256,
                        status: "QUARANTINED-INVALID"
                    ),
                    blockers
                )
            }
            guard fsync(parent.descriptor) == 0 else {
                blockers.append(
                    "\(label)_QUARANTINE_DIRECTORY_SYNC_FAILED"
                )
                return (
                    ScientificQuarantinedArtifactRecord(
                        requestedPath: artifact.requestedPath,
                        path: movedPath,
                        sizeBytes: destinationDigest.sizeBytes,
                        sha256: destinationDigest.sha256,
                        status: "QUARANTINED-INVALID"
                    ),
                    blockers
                )
            }
            return (
                ScientificQuarantinedArtifactRecord(
                    requestedPath: artifact.requestedPath,
                    path: movedPath,
                    sizeBytes: destinationDigest.sizeBytes,
                    sha256: destinationDigest.sha256,
                    status: movedPath.isEmpty
                        ? "QUARANTINED-HASHED-PATH-BLOCKED"
                        : "QUARANTINED-HASHED"
                ),
                blockers
            )
        } catch {
            blockers.append("\(label)_QUARANTINE_HASH_FAILED")
            return (
                ScientificQuarantinedArtifactRecord(
                    requestedPath: artifact.requestedPath,
                    path: movedPath,
                    sizeBytes: sourceDigest.sizeBytes,
                    sha256: "",
                    status: "QUARANTINED-INVALID"
                ),
                blockers
            )
        }
    }

    static func validateFreshPaperGradeOutputs(
        collisionPath: String,
        hdr32Path: String,
        imagePath: String
    ) throws {
        let paths = paperGradeOutputArtifacts(
            collisionPath: collisionPath,
            hdr32Path: hdr32Path,
            imagePath: imagePath
        ).map(\.requestedPath)
        guard Set(paths).count == paths.count else {
            throw contractError(
                12,
                "paper-grade primary and derived output paths must be distinct"
            )
        }
        for path in paths {
            let parent = try openStableParent(
                for: path,
                requirePrivateWritableParent: true
            )
            defer { Darwin.close(parent.descriptor) }
            errno = 0
            if pathStat(
                parentDescriptor: parent.descriptor,
                leaf: parent.leaf
            ) != nil {
                throw contractError(
                    13,
                    "paper-grade output would overwrite an existing path: \(path)"
                )
            }
            guard errno == ENOENT else {
                throw posixError(
                    14,
                    "failed to establish fresh paper-grade output path \(path)"
                )
            }
        }
    }

    /// Roll forward every known ordinary paper-grade output name after any
    /// render-path error. Missing files are recorded rather than synthesized;
    /// every artifact that exists uses the same descriptor-relative,
    /// no-replace quarantine path as the normal completion gate.
    static func quarantinePaperGradeOutputsAfterFailure(
        collisionPath: String,
        hdr32Path: String,
        imagePath: String,
        runID: String = UUID().uuidString.lowercased()
    ) throws -> ScientificOutputQuarantineOutcome {
        try quarantine(
            artifacts: paperGradeOutputArtifacts(
                collisionPath: collisionPath,
                hdr32Path: hdr32Path,
                imagePath: imagePath
            ),
            runID: runID
        )
    }

    static func quarantine(
        artifacts: [ScientificQuarantineArtifact],
        runID: String = UUID().uuidString.lowercased()
    ) throws -> ScientificOutputQuarantineOutcome {
        try validateRunID(runID)
        guard !artifacts.isEmpty else {
            throw contractError(15, "scientific quarantine artifact set is empty")
        }
        let normalizedLabels = artifacts.map {
            normalizedLabel($0.label)
        }
        guard Set(normalizedLabels).count == normalizedLabels.count,
              Set(artifacts.map(\.requestedPath)).count == artifacts.count else {
            throw contractError(
                16,
                "scientific quarantine labels and paths must be unique"
            )
        }
        var records = [String: ScientificQuarantinedArtifactRecord]()
        var blockers = [String]()
        for artifact in artifacts {
            let result = quarantineOne(artifact, runID: runID)
            records[artifact.label] = result.record
            blockers.append(contentsOf: result.blockers)
        }
        let quarantineFailed = records.values.contains {
            $0.status.hasPrefix("UNQUARANTINED") ||
                $0.status.hasPrefix("QUARANTINE-FAILED") ||
                $0.status.contains("ORDINARY-PATH-BLOCKED")
        } || blockers.contains {
            $0.contains("ORDINARY_PATH_REMAINS") ||
                $0.contains("ORDINARY_RENDERER_INODE_REMAINS") ||
                $0.contains("ORDINARY_PATH_COULD_NOT_BE_QUARANTINED") ||
                $0.contains("SOURCE_ENTRY_CHANGED_DURING_QUARANTINE") ||
                $0.contains("PARENT_PATH_IDENTITY_CHANGED") ||
                $0.contains("SOURCE_LINK_COUNT_NOT_ONE")
        }
        return ScientificOutputQuarantineOutcome(
            schema: schema,
            runID: runID,
            status: quarantineFailed
                ? "QUARANTINE-INCOMPLETE-FAIL-CLOSED"
                : (blockers.isEmpty
                    ? "QUARANTINED-INCOMPLETE-SCOPED"
                    : "QUARANTINED-WITH-INVALID-ARTIFACTS"),
            records: records,
            blockers: Array(Set(blockers)).sorted()
        )
    }

    static func resultSidecarPath(
        requestedImagePath: String,
        runID: String
    ) throws -> String {
        try validateRunID(runID)
        let parent = try openStableParent(
            for: requestedImagePath,
            requirePrivateWritableParent: true
        )
        defer { Darwin.close(parent.descriptor) }
        let leaf = parent.leaf + namespaceMarker + runID +
            ".science-result.json"
        return try verifiedDestinationPath(parent: parent, leaf: leaf)
    }

    private static func writeSidecarExclusive(
        data: Data,
        requestedImagePath: String,
        runID: String,
        fileNameSuffix: String
    ) throws -> String {
        guard !data.isEmpty else {
            throw contractError(17, "scientific result sidecar is empty")
        }
        try validateRunID(runID)
        guard fileNameSuffix == ".science-result.json" ||
                fileNameSuffix == ".render-failure-custody.json" else {
            throw contractError(
                35,
                "unknown scientific custody sidecar suffix"
            )
        }
        let parent = try openStableParent(
            for: requestedImagePath,
            requirePrivateWritableParent: true
        )
        defer { Darwin.close(parent.descriptor) }
        let destinationLeaf = parent.leaf + namespaceMarker + runID +
            fileNameSuffix
        let temporaryLeaf = "." + destinationLeaf + ".tmp." +
            UUID().uuidString.lowercased()
        let expectedSHA256 = SHA256.hash(data: data).map {
            String(format: "%02x", $0)
        }.joined()
        let descriptor = temporaryLeaf.withCString {
            openat(
                parent.descriptor,
                $0,
                O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC,
                S_IRUSR | S_IWUSR
            )
        }
        guard descriptor >= 0 else {
            throw posixError(
                18,
                "failed to create exclusive scientific result temporary file"
            )
        }
        var keepTemporary = true
        defer {
            Darwin.close(descriptor)
            if keepTemporary {
                unlinkEntry(
                    parentDescriptor: parent.descriptor,
                    leaf: temporaryLeaf
                )
            }
        }
        try data.withUnsafeBytes { rawBuffer in
            var offset = 0
            while offset < rawBuffer.count {
                let written = Darwin.write(
                    descriptor,
                    rawBuffer.baseAddress!.advanced(by: offset),
                    rawBuffer.count - offset
                )
                if written < 0, errno == EINTR {
                    continue
                }
                guard written > 0 else {
                    throw posixError(
                        19,
                        "failed to write scientific result sidecar"
                    )
                }
                offset += written
            }
        }
        guard fsync(descriptor) == 0 else {
            throw posixError(20, "failed to sync scientific result sidecar")
        }
        guard renameExclusive(
            parentDescriptor: parent.descriptor,
            sourceLeaf: temporaryLeaf,
            destinationLeaf: destinationLeaf
        ) else {
            throw posixError(
                21,
                "scientific result sidecar destination already exists or " +
                "cannot be published"
            )
        }
        keepTemporary = false
        guard fsync(parent.descriptor) == 0 else {
            throw posixError(
                22,
                "failed to sync scientific result sidecar directory"
            )
        }
        let sidecarPath = try verifiedDestinationPath(
            parent: parent,
            leaf: destinationLeaf
        )
        let sidecarDescriptor = destinationLeaf.withCString {
            openat(
                parent.descriptor,
                $0,
                O_RDONLY | O_NOFOLLOW | O_CLOEXEC
            )
        }
        guard sidecarDescriptor >= 0 else {
            throw posixError(
                23,
                "published scientific result sidecar is unreadable"
            )
        }
        defer { Darwin.close(sidecarDescriptor) }
        let digest = try stableDigest(
            descriptor: sidecarDescriptor,
            label: "SCIENTIFIC_RESULT_SIDECAR"
        )
        guard digest.sizeBytes == UInt64(data.count),
              digest.sha256 == expectedSHA256 else {
            throw contractError(
                24,
                "published scientific result sidecar content mismatch"
            )
        }
        return sidecarPath
    }

    static func writeResultSidecarExclusive(
        data: Data,
        requestedImagePath: String,
        runID: String
    ) throws -> String {
        try writeSidecarExclusive(
            data: data,
            requestedImagePath: requestedImagePath,
            runID: runID,
            fileNameSuffix: ".science-result.json"
        )
    }

    static func writeRenderFailureCustodyManifestExclusive(
        outcome: ScientificOutputQuarantineOutcome,
        requestedImagePath: String
    ) throws -> String {
        let manifest = ScientificRenderFailureCustodyManifestV1(
            schema:
                "blackhole-scientific-render-failure-custody-v1",
            status: outcome.status ==
                "QUARANTINE-INCOMPLETE-FAIL-CLOSED"
                    ? "RENDER-FAILED-CUSTODY-INCOMPLETE"
                    : "RENDER-FAILED-QUARANTINED",
            quarantineSchema: outcome.schema,
            quarantineStatus: outcome.status,
            quarantineRunID: outcome.runID,
            records: outcome.records,
            blockers: outcome.blockers,
            fullRendererPromotion: false,
            wholeRendererPromotionAllowed: false
        )
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let data = try encoder.encode(manifest)
        return try writeSidecarExclusive(
            data: data,
            requestedImagePath: requestedImagePath,
            runID: outcome.runID,
            fileNameSuffix: ".render-failure-custody.json"
        )
    }
}
