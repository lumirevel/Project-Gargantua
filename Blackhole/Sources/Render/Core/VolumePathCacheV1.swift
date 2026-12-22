import Foundation
import Metal

/// Swift twin of `KSPathCacheArgsV1` (Metal/Trace/KerrSchild/ks_path_cache.metalh).
struct PathCacheArgsV1 {
    var mode: UInt32
    var bandOriginY: UInt32
    var bandWidth: UInt32
    var bandHeight: UInt32
    var poolChunks: UInt32
    var pad0: UInt32 = 0
    var pad1: UInt32 = 0
    var pad2: UInt32 = 0
}

/// The buffers one trace pass binds at indices 12...15 of
/// `renderBHClassicPathCache`.
struct RenderPathCacheBindingV1 {
    let args: PathCacheArgsV1
    let rays: MTLBuffer
    let pool: MTLBuffer
    let top: MTLBuffer
}

/// KS volume path cache (docs/realism/27).  With a fixed camera the outer
/// geodesic of every ray is the same in each frame of a disk-time sweep; a
/// record pass stores the accepted slab segments and the end state, the other
/// frames of the batch replay them.  The cache covers one band of tile rows at
/// a time: per-ray headers for the band plus a chunk pool shared by its rays.
/// A ray whose segments do not fit the pool is traced fresh in every frame.
final class VolumePathCacheV1 {
    enum Mode: UInt32 {
        case off = 0
        case record = 1
        case replay = 2
    }

    /// `KSPathCacheRayV1`: 7 float4 + 2 uint4.
    static let rayBytes = 144
    /// `KSPathCacheChunkFloat4V1` float4: 32 segments x 5 + one link.
    static let chunkBytes = (32 * 5 + 1) * 16
    /// Pool bytes planned per ray; only sets the band height.  The dev
    /// camera asked for ~4.5 chunks (11.6 KB) per ray; rays that miss the
    /// pool are traced fresh, so this is a speed knob, not a correctness one.
    static let plannedPoolBytesPerRay = 16 * 1024

    /// Untracked: every tile of a pass binds the same buffers, and Metal's
    /// hazard tracking would serialize the in-flight tiles.  Tiles write
    /// disjoint ray headers, the pool is taken with an atomic, and
    /// RenderTracePhase.execute waits for every tile before the next pass
    /// (record -> replay) or a CPU read of `top`.
    static let privateUntracked: MTLResourceOptions = [.storageModePrivate, .hazardTrackingModeUntracked]
    static let sharedUntracked: MTLResourceOptions = [.storageModeShared, .hazardTrackingModeUntracked]

    let width: Int
    let bandRows: Int
    let poolChunks: Int
    let rays: MTLBuffer
    let pool: MTLBuffer
    let top: MTLBuffer

    init(device: MTLDevice, width: Int, height: Int, tile: Int, budgetMiB: Int,
         poolBytesPerRay: Int = VolumePathCacheV1.plannedPoolBytesPerRay) throws {
        let budget = max(budgetMiB, 64) << 20
        let perRow = width * (Self.rayBytes + poolBytesPerRay)
        let tileRows = max(tile, 1)
        var rows = max(budget / max(perRow, 1), 1)
        rows = max((rows / tileRows) * tileRows, tileRows)
        rows = min(rows, height)
        let rayBytes = width * rows * Self.rayBytes
        let poolBytes = max(budget - rayBytes, Self.chunkBytes)
        guard let raysBuf = device.makeBuffer(length: rayBytes, options: Self.privateUntracked),
              let poolBuf = device.makeBuffer(length: poolBytes, options: Self.privateUntracked),
              let topBuf = device.makeBuffer(length: 16, options: Self.sharedUntracked) else {
            throw NSError(domain: "Blackhole", code: 160, userInfo: [NSLocalizedDescriptionKey:
                "volume path cache: cannot allocate \(budgetMiB) MiB"])
        }
        self.width = width
        self.bandRows = rows
        self.poolChunks = poolBytes / Self.chunkBytes
        self.rays = raysBuf
        self.pool = poolBuf
        self.top = topBuf
        resetPool()
    }

    /// Empty the pool before a band's record.  Only called between trace
    /// passes (RenderTracePhase.execute waits for every tile).
    func resetPool() {
        top.contents().storeBytes(of: UInt32(0), as: UInt32.self)
    }

    /// Chunks the last record asked for (can exceed the capacity: the rays
    /// that missed a chunk are traced fresh).
    var chunksRequested: Int {
        Int(top.contents().load(as: UInt32.self))
    }

    /// Binding for a sweep with the cache off: the kernel reads only the
    /// mode word, the buffers are placeholders.
    static func offBinding(device: MTLDevice) throws -> RenderPathCacheBindingV1 {
        guard let placeholder = device.makeBuffer(length: 256, options: Self.privateUntracked),
              let top = device.makeBuffer(length: 16, options: Self.sharedUntracked) else {
            throw NSError(domain: "Blackhole", code: 160, userInfo: [NSLocalizedDescriptionKey:
                "volume path cache: cannot allocate placeholder buffers"])
        }
        return RenderPathCacheBindingV1(
            args: PathCacheArgsV1(mode: Mode.off.rawValue, bandOriginY: 0, bandWidth: 0,
                                  bandHeight: 0, poolChunks: 0),
            rays: placeholder, pool: placeholder, top: top
        )
    }

    func binding(mode: Mode, bandOriginY: Int, bandHeight: Int) -> RenderPathCacheBindingV1 {
        RenderPathCacheBindingV1(
            args: PathCacheArgsV1(
                mode: mode.rawValue,
                bandOriginY: UInt32(bandOriginY),
                bandWidth: UInt32(width),
                bandHeight: UInt32(bandHeight),
                poolChunks: UInt32(poolChunks)
            ),
            rays: rays, pool: pool, top: top
        )
    }
}
