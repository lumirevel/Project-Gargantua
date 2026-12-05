import CryptoKit
import Foundation
import Metal

/// sky-star-catalog-v1 (scripts/build_sky_star_catalog_v1.py) made resident
/// for the compose shaders. Interpreter only: the catalog sets what the
/// deferred sky looks like, never the traced radiance.
///
/// The whole file is one shared buffer; the shaders reach it through
/// ComposeParams.skyCatalogAddress (its GPU address), so no kernel signature
/// changes. Residency comes from a residency set attached to the compose
/// queue for the lifetime of the phase.
final class RenderSkyCatalogV1 {
    static let headerBytes = 64
    static let frameGalactic: UInt32 = 1

    let path: String
    let buffer: MTLBuffer
    let starCount: Int
    let faceCells: Int
    let cellCount: Int
    let cellSumOffset: Int       // bytes
    let starDirFluxOffset: Int   // bytes
    let starColorOffset: Int     // bytes
    let sha256: String
    private let residency: MTLResidencySet
    private weak var queue: MTLCommandQueue?

    private init(path: String, buffer: MTLBuffer, starCount: Int, faceCells: Int,
                 cellCount: Int, cellSumOffset: Int, starDirFluxOffset: Int,
                 starColorOffset: Int, sha256: String, residency: MTLResidencySet) {
        self.path = path
        self.buffer = buffer
        self.starCount = starCount
        self.faceCells = faceCells
        self.cellCount = cellCount
        self.cellSumOffset = cellSumOffset
        self.starDirFluxOffset = starDirFluxOffset
        self.starColorOffset = starColorOffset
        self.sha256 = sha256
        self.residency = residency
    }

    /// Loads and validates the catalog and attaches it to `queue`.
    static func attach(path: String, device: MTLDevice, queue: MTLCommandQueue) throws -> RenderSkyCatalogV1 {
        func reject(_ why: String) -> NSError {
            NSError(domain: "Blackhole", code: 140,
                    userInfo: [NSLocalizedDescriptionKey: "sky catalog \(path): \(why)"])
        }
        let data = try Data(contentsOf: URL(fileURLWithPath: path), options: .mappedIfSafe)
        guard data.count >= headerBytes else { throw reject("shorter than the header") }
        func u32(_ at: Int) -> UInt32 {
            data.withUnsafeBytes { UInt32(littleEndian: $0.loadUnaligned(fromByteOffset: at, as: UInt32.self)) }
        }
        let magic = String(decoding: data.prefix(8), as: UTF8.self)
        guard magic == "BHSKYCAT" else { throw reject("bad magic \(magic)") }
        guard u32(8) == 1 else { throw reject("unsupported version \(u32(8))") }
        let starCount = Int(u32(12))
        let n = Int(u32(16))
        let cellCount = Int(u32(20))
        guard n > 0, cellCount == 6 * n * n else { throw reject("cell count \(cellCount) != 6 n^2 (n = \(n))") }
        guard Int(u32(24)) == headerBytes else { throw reject("header bytes \(u32(24))") }
        guard u32(28) == frameGalactic else { throw reject("frame \(u32(28)) is not galactic") }
        guard starCount > 0, starCount < (1 << 24) else { throw reject("star count \(starCount)") }

        let cellStartBytes = ((cellCount + 1) * 4 + 15) / 16 * 16
        let cellSumOffset = headerBytes + cellStartBytes
        let starDirFluxOffset = cellSumOffset + cellCount * 16
        let starColorOffset = starDirFluxOffset + starCount * 16
        let total = starColorOffset + starCount * 16
        guard data.count == total else { throw reject("size \(data.count) != layout \(total)") }

        // Cell index sanity: monotone, complete.
        var previous: UInt32 = 0
        for c in 0...cellCount {
            let start = u32(headerBytes + 4 * c)
            guard start >= previous, Int(start) <= starCount else { throw reject("cellStart not monotone at \(c)") }
            previous = start
        }
        guard u32(headerBytes) == 0, Int(previous) == starCount else { throw reject("cellStart does not cover the stars") }

        let digest = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
        guard let buffer = data.withUnsafeBytes({ raw in
            device.makeBuffer(bytes: raw.baseAddress!, length: total, options: .storageModeShared)
        }) else { throw reject("buffer allocation failed (\(total) bytes)") }
        buffer.label = "sky-star-catalog-v1"

        let descriptor = MTLResidencySetDescriptor()
        descriptor.label = "sky-star-catalog-v1"
        descriptor.initialCapacity = 1
        let residency = try device.makeResidencySet(descriptor: descriptor)
        residency.addAllocation(buffer)
        residency.commit()
        residency.requestResidency()
        queue.addResidencySet(residency)

        let catalog = RenderSkyCatalogV1(
            path: path, buffer: buffer, starCount: starCount, faceCells: n,
            cellCount: cellCount, cellSumOffset: cellSumOffset,
            starDirFluxOffset: starDirFluxOffset, starColorOffset: starColorOffset,
            sha256: digest, residency: residency
        )
        catalog.queue = queue
        return catalog
    }

    /// Points the compose parameters at the catalog.
    func apply(to params: inout ComposeParams, gain: Float) {
        params.skyCatalogLayout = SIMD4<UInt32>(
            UInt32(starCount), UInt32(faceCells),
            UInt32(cellSumOffset / 16), UInt32(starDirFluxOffset / 16)
        )
        params.skyCatalogAddress = buffer.gpuAddress
        params.skyCatalogStarColorOffset = UInt32(starColorOffset / 16)
        params.skyCatalogGain = gain
    }

    func detach() {
        queue?.removeResidencySet(residency)
        residency.endResidency()
        queue = nil
    }

    var summary: String {
        "sky catalog=sky-star-catalog-v1 path=\(path) sha256=\(sha256) stars=\(starCount) faceCells=\(faceCells)"
    }
}
