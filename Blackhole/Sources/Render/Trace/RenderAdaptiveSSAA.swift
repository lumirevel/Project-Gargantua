import Foundation
import Metal

/// Swift twin of `AdaptiveSSAAArgsV1` (Metal/Trace/Dispatch/render_kernels.metalh).
struct AdaptiveSSAAArgsV1 {
    var mode: UInt32
    var listOffset: UInt32
    var flaggedCount: UInt32
    var baseWidth: UInt32
}

/// What the assemble pass (mode 3) binds at indices 16...19 of
/// `renderBHClassicAdaptive`: base records (W x H), per-block refine index
/// (~0 = not refined) and refine records.
struct RenderAdaptiveSSAABindingV1 {
    let baseWidth: Int
    let base: MTLBuffer
    let blockRefine: MTLBuffer
    let refine: MTLBuffer

    func args(tile: RenderTraceTile, gridWidth: Int) -> AdaptiveSSAAArgsV1 {
        AdaptiveSSAAArgsV1(mode: 3, listOffset: 0, flaggedCount: 0, baseWidth: UInt32(baseWidth))
    }
}

/// Adaptive SSAA 2 (docs/realism/28, observation pipeline).
///
/// `--ssaa 2` traces a 2 x 2 grid of rays in every output pixel.  Here a base
/// pass traces one ray through the centre of each output pixel; pixels whose
/// base samples show a terminal boundary or sub-pixel contrast in their 3 x 3
/// neighbourhood (relative standard deviation of linear luminance above
/// `tau`), dilated by one pixel, are refined: their four raw rays are traced
/// exactly as `--ssaa 2` traces them.  An unrefined pixel's four raw records
/// are copies of its centre ray.  The raw grid then goes through the
/// unchanged trace ledger, linear HDR, downsample and compose.  Geodesics,
/// transfer and the per-ray physics are untouched.
///
/// Rays are traced in dense 1-D chunks (`chunkRays` per command buffer), not
/// per tile: a tile's GPU time follows its slowest rays, so a tile that
/// traces a quarter of its pixels costs nearly as much as a full one.  Tiled
/// assemble passes (copies only) then feed the normal per-tile writers.
enum RenderAdaptiveSSAA {
    static let chunkRays = Int(ProcessInfo.processInfo.environment["BH_ADAPTIVE_CHUNK"] ?? "") ?? 4096
    static let noRefine = UInt32.max
    /// Path-cache pool planned per ray slot in a sweep: S1 asked ~6.7 chunks
    /// (17 KB) per base ray and ~7 per refine ray.
    static let plannedPoolBytesPerRay = 24 * 1024

    static func run(
        tau: Double,
        params: PackedParams,
        width: Int,
        height: Int,
        linearStride: Int,
        linearURL: URL,
        linearOutHandle: FileHandle?,
        device: MTLDevice,
        quiet: Bool,
        makeTraceInput: (PackedParams) -> RenderTracePhaseInput
    ) throws -> RenderTracePhaseResult {
        guard let linearOutHandle else {
            fail("--adaptive-ssaa needs the HDR intermediate (linear32) path", code: 2)
        }
        guard linearStride == MemoryLayout<SIMD4<Float>>.stride else {
            fail("--adaptive-ssaa requires the float4 linear HDR layout (stride \(linearStride))", code: 2)
        }
        guard width % 2 == 0, height % 2 == 0 else {
            fail("--adaptive-ssaa needs an even SSAA 2 raw grid (\(width) x \(height))", code: 2)
        }
        let bw = width / 2
        let bh = height / 2
        let blocks = bw * bh
        let recordStride = MemoryLayout<CollisionInfo>.stride
        let untrackedPrivate: MTLResourceOptions = [.storageModePrivate, .hazardTrackingModeUntracked]
        let untrackedShared: MTLResourceOptions = [.storageModeShared, .hazardTrackingModeUntracked]
        guard let base = device.makeBuffer(length: blocks * recordStride, options: untrackedPrivate) else {
            fail("--adaptive-ssaa: cannot allocate the \(bw) x \(bh) base record buffer")
        }
        var blockRefine = [UInt32](repeating: noRefine, count: blocks)
        guard let refineNone = makeBuffer(device, blockRefine, untrackedShared),
              let refineDummy = device.makeBuffer(length: recordStride, options: untrackedPrivate) else {
            fail("--adaptive-ssaa: cannot allocate the refine index")
        }
        let template = makeTraceInput(params)
        guard !template.directLinearEnabled,
              !template.useInMemoryCollisions, template.params.rayBundleSSAA == 0 else {
            fail("--adaptive-ssaa needs the tiled collision64 trace path", code: 2)
        }

        let order = tileOrder(bw: bw, bh: bh)
        guard let orderBuf = makeBuffer(device, order, untrackedShared) else {
            fail("--adaptive-ssaa: cannot allocate the block order")
        }

        // Pass A: dense base rays, then assemble (every block = its centre ray).
        let startA = Date()
        RenderEvents.shared?.beginPhase(.trace, total: blocks)
        let cacheOff = try VolumePathCacheV1.offBinding(device: device)
        try dense(template: template, mode: 1, range: 0..<blocks, baseWidth: bw,
                  base: base, list: orderBuf, refine: refineDummy,
                  pathCache: cacheOff, subset: refineNone)
        var inputA = makeTraceInput(params)
        inputA.adaptive = RenderAdaptiveSSAABindingV1(
            baseWidth: bw, base: base, blockRefine: refineNone, refine: refineDummy
        )
        _ = try RenderTracePhase.execute(inputA)
        let secondsA = Date().timeIntervalSince(startA)

        // Flags from the base samples (top-left raw pixel of each block).
        let (lum, cls) = try baseSamples(linearOutHandle: linearOutHandle, linearURL: linearURL,
                                         width: width, height: height, linearStride: linearStride)
        let flags = flagBlocks(lum: lum, cls: cls, bw: bw, bh: bh, tau: tau)
        var flagged: [UInt32] = []
        flagged.reserveCapacity(blocks / 4)
        for b in order where flags[Int(b)] {
            blockRefine[Int(b)] = UInt32(4 * flagged.count)
            flagged.append(b)
        }

        // Pass B: dense refine rays, then assemble the final raw grid.
        let startB = Date()
        RenderEvents.shared?.beginPhase(.refine, total: 4 * flagged.count)
        guard let flaggedBuf = makeBuffer(device, flagged.isEmpty ? [0] : flagged, untrackedShared),
              let blockRefineBuf = makeBuffer(device, blockRefine, untrackedShared),
              let refine = device.makeBuffer(length: max(4 * flagged.count, 1) * recordStride,
                                             options: untrackedPrivate) else {
            fail("--adaptive-ssaa: cannot allocate \(4 * flagged.count) refine records")
        }
        try dense(template: template, mode: 2, range: 0..<(4 * flagged.count), baseWidth: bw,
                  base: base, list: flaggedBuf, refine: refine,
                  pathCache: cacheOff, subset: refineNone)
        var inputB = makeTraceInput(params)
        inputB.adaptive = RenderAdaptiveSSAABindingV1(
            baseWidth: bw, base: base, blockRefine: blockRefineBuf, refine: refine
        )
        let result = try RenderTracePhase.execute(inputB)
        let secondsB = Date().timeIntervalSince(startB)
        let rays = blocks + 4 * flagged.count
        print(String(
            format: "adaptive-ssaa: tau=%g refined %d of %d pixels (%.2f%%), rays %d = %.3f of --ssaa 2; base %.1fs refine %.1fs",
            tau, flagged.count, blocks, 100.0 * Double(flagged.count) / Double(blocks),
            rays, Double(rays) / Double(4 * blocks), secondsA, secondsB
        ))
        return result
    }

    /// One frame of a `--disk-time-sweep` batch (docs/realism/30).
    struct SweepFrame {
        let params: PackedParams
        let linearURL: URL
        let linearOutHandle: FileHandle?
        let makeTraceInput: (PackedParams) -> RenderTracePhaseInput
    }

    /// Adaptive SSAA 2 over a batch of frames of a static-camera disk-time
    /// sweep, with the KS volume path cache (docs/realism/30).  Every frame
    /// gets exactly what `run` gives it on its own: the same base rays, its
    /// own flags and its own refined blocks.  The rays are indexed by slot
    /// (base: position in tile order; refine: 4 x union index + sub-pixel,
    /// over the union of the batch's flagged blocks) and processed in bands
    /// of `cache.bandRows` slots: the first frame of the batch traces every
    /// slot of the band fresh and records it, the other frames replay their
    /// own rays.  `cache == nil` (BH_PATH_CACHE=0) traces every ray fresh.
    static func runSweepBatch(
        tau: Double,
        frames: [SweepFrame],
        width: Int,
        height: Int,
        linearStride: Int,
        device: MTLDevice,
        cache: VolumePathCacheV1?,
        refreshModeTable: (PackedParams) throws -> Void
    ) throws -> [RenderTracePhaseResult] {
        guard !frames.isEmpty else { return [] }
        guard linearStride == MemoryLayout<SIMD4<Float>>.stride else {
            fail("--adaptive-ssaa requires the float4 linear HDR layout (stride \(linearStride))", code: 2)
        }
        guard width % 2 == 0, height % 2 == 0 else {
            fail("--adaptive-ssaa needs an even SSAA 2 raw grid (\(width) x \(height))", code: 2)
        }
        let bw = width / 2
        let bh = height / 2
        let blocks = bw * bh
        let n = frames.count
        let recordStride = MemoryLayout<CollisionInfo>.stride
        let untrackedPrivate: MTLResourceOptions = [.storageModePrivate, .hazardTrackingModeUntracked]
        let untrackedShared: MTLResourceOptions = [.storageModeShared, .hazardTrackingModeUntracked]
        let templates = frames.map { $0.makeTraceInput($0.params) }
        for t in templates {
            guard !t.directLinearEnabled,
                  !t.useInMemoryCollisions, t.params.rayBundleSSAA == 0 else {
                fail("--adaptive-ssaa needs the tiled collision64 trace path", code: 2)
            }
        }
        let cacheOff = try VolumePathCacheV1.offBinding(device: device)
        let noneIndex = [UInt32](repeating: noRefine, count: blocks)
        guard let refineNone = makeBuffer(device, noneIndex, untrackedShared),
              let refineDummy = device.makeBuffer(length: recordStride, options: untrackedPrivate) else {
            fail("--adaptive-ssaa: cannot allocate the refine index")
        }
        var bases: [MTLBuffer] = []
        for _ in 0..<n {
            guard let b = device.makeBuffer(length: blocks * recordStride, options: untrackedPrivate) else {
                fail("--adaptive-ssaa: cannot allocate \(n) base record buffers of \(bw) x \(bh)")
            }
            bases.append(b)
        }
        let order = tileOrder(bw: bw, bh: bh)
        guard let orderBuf = makeBuffer(device, order, untrackedShared) else {
            fail("--adaptive-ssaa: cannot allocate the block order")
        }

        // Base rays: slot = position in tile order.
        let startA = Date()
        RenderEvents.shared?.beginPhase(.trace, total: blocks * n)
        if let cache {
            var bandStart = 0
            while bandStart < blocks {
                let bandEnd = min(bandStart + cache.bandRows, blocks)
                cache.resetPool()
                for j in 0..<n {
                    try refreshModeTable(frames[j].params)
                    try dense(template: templates[j], mode: 1, range: bandStart..<bandEnd,
                              baseWidth: bw, base: bases[j], list: orderBuf, refine: refineDummy,
                              pathCache: cache.binding(mode: j == 0 ? .record : .replay,
                                                       bandOriginY: bandStart,
                                                       bandHeight: bandEnd - bandStart),
                              subset: refineNone)
                }
                reportOverflow(cache, pass: "base", bandStart: bandStart)
                bandStart = bandEnd
            }
        } else {
            for j in 0..<n {
                try refreshModeTable(frames[j].params)
                try dense(template: templates[j], mode: 1, range: 0..<blocks, baseWidth: bw,
                          base: bases[j], list: orderBuf, refine: refineDummy,
                          pathCache: cacheOff, subset: refineNone)
            }
        }
        // Base assemble and flags, per frame.
        var flags: [[Bool]] = []
        for j in 0..<n {
            guard let handle = frames[j].linearOutHandle else {
                fail("--adaptive-ssaa needs the HDR intermediate (linear32) path", code: 2)
            }
            try refreshModeTable(frames[j].params)
            var input = frames[j].makeTraceInput(frames[j].params)
            input.adaptive = RenderAdaptiveSSAABindingV1(
                baseWidth: bw, base: bases[j], blockRefine: refineNone, refine: refineDummy
            )
            _ = try RenderTracePhase.execute(input)
            let (lum, cls) = try baseSamples(linearOutHandle: handle, linearURL: frames[j].linearURL,
                                             width: width, height: height, linearStride: linearStride)
            flags.append(flagBlocks(lum: lum, cls: cls, bw: bw, bh: bh, tau: tau))
        }
        let secondsA = Date().timeIntervalSince(startA)

        // Union of the batch's flagged blocks in tile order; per frame its
        // own subset (union indices, ascending) and block -> 4k index.
        var union: [UInt32] = []
        var unionIndex = [Int](repeating: -1, count: blocks)
        for b in order {
            let bi = Int(b)
            if flags.contains(where: { $0[bi] }) {
                unionIndex[bi] = union.count
                union.append(b)
            }
        }
        var subsets: [[UInt32]] = []
        var blockRefines: [[UInt32]] = []
        for j in 0..<n {
            var sub: [UInt32] = []
            var refineIndex = noneIndex
            for b in union where flags[j][Int(b)] {
                let k = unionIndex[Int(b)]
                sub.append(UInt32(k))
                refineIndex[Int(b)] = UInt32(4 * k)
            }
            subsets.append(sub)
            blockRefines.append(refineIndex)
        }
        let slots = 4 * union.count
        guard let unionBuf = makeBuffer(device, union.isEmpty ? [0] : union, untrackedShared) else {
            fail("--adaptive-ssaa: cannot allocate the union block list")
        }
        var subsetBufs: [MTLBuffer] = []
        var refines: [MTLBuffer] = []
        var blockRefineBufs: [MTLBuffer] = []
        for j in 0..<n {
            guard let sb = makeBuffer(device, subsets[j].isEmpty ? [0] : subsets[j], untrackedShared),
                  let rb = makeBuffer(device, blockRefines[j], untrackedShared),
                  let rr = device.makeBuffer(length: max(slots, 1) * recordStride,
                                             options: untrackedPrivate) else {
                fail("--adaptive-ssaa: cannot allocate \(slots) refine records for \(n) frames")
            }
            subsetBufs.append(sb)
            blockRefineBufs.append(rb)
            refines.append(rr)
        }

        // Refine rays: slot = 4 x union index + sub-pixel.
        let startB = Date()
        // With the cache, frame 0 records the whole union; the others trace their own.
        RenderEvents.shared?.beginPhase(.refine, total: subsets.enumerated().reduce(0) { sum, s in
            sum + (cache != nil && s.offset == 0 ? slots : 4 * s.element.count)
        })
        if let cache {
            var bandStart = 0
            while bandStart < slots {
                let bandEnd = min(bandStart + cache.bandRows, slots)
                cache.resetPool()
                for j in 0..<n {
                    try refreshModeTable(frames[j].params)
                    let binding = cache.binding(mode: j == 0 ? .record : .replay,
                                                bandOriginY: bandStart, bandHeight: bandEnd - bandStart)
                    if j == 0 {
                        // Record every union ray of the band (frame 0 keeps its own).
                        try dense(template: templates[j], mode: 2, range: bandStart..<bandEnd,
                                  baseWidth: bw, base: bases[j], list: unionBuf, refine: refines[j],
                                  pathCache: binding, subset: refineNone)
                    } else {
                        // Slots in [bandStart, bandEnd) <-> union index in
                        // [bandStart / 4, bandEnd / 4) (band edges are multiples of 4).
                        let lo = 4 * lowerBound(subsets[j], UInt32(bandStart / 4))
                        let hi = 4 * lowerBound(subsets[j], UInt32((bandEnd + 3) / 4))
                        try dense(template: templates[j], mode: 4, range: lo..<hi,
                                  baseWidth: bw, base: bases[j], list: unionBuf, refine: refines[j],
                                  pathCache: binding, subset: subsetBufs[j])
                    }
                }
                reportOverflow(cache, pass: "refine", bandStart: bandStart)
                bandStart = bandEnd
            }
        } else {
            for j in 0..<n {
                try refreshModeTable(frames[j].params)
                try dense(template: templates[j], mode: 4, range: 0..<(4 * subsets[j].count),
                          baseWidth: bw, base: bases[j], list: unionBuf, refine: refines[j],
                          pathCache: cacheOff, subset: subsetBufs[j])
            }
        }
        var results: [RenderTracePhaseResult] = []
        for j in 0..<n {
            try refreshModeTable(frames[j].params)
            var input = frames[j].makeTraceInput(frames[j].params)
            input.adaptive = RenderAdaptiveSSAABindingV1(
                baseWidth: bw, base: bases[j], blockRefine: blockRefineBufs[j], refine: refines[j]
            )
            results.append(try RenderTracePhase.execute(input))
        }
        let secondsB = Date().timeIntervalSince(startB)
        let refined = subsets.map { $0.count }
        print(String(
            format: "adaptive-ssaa sweep: tau=%g frames=%d union %d of %d pixels (%.2f%%), per frame %d-%d; cache %@; base %.1fs refine %.1fs",
            tau, n, union.count, blocks, 100.0 * Double(union.count) / Double(blocks),
            refined.min() ?? 0, refined.max() ?? 0, cache == nil ? "off" : "on", secondsA, secondsB
        ))
        for j in 0..<n {
            print(String(format: "adaptive-ssaa sweep: frame %d refined %d of %d pixels", j, refined[j], blocks))
        }
        return results
    }

    private static func reportOverflow(_ cache: VolumePathCacheV1, pass: String, bandStart: Int) {
        if cache.chunksRequested > cache.poolChunks {
            print("adaptive-ssaa sweep: \(pass) band at slot \(bandStart) asked for \(cache.chunksRequested) chunks, pool holds \(cache.poolChunks); rays beyond it trace fresh")
        }
    }

    /// First index of `a` (ascending) whose value is >= `v`.
    private static func lowerBound(_ a: [UInt32], _ v: UInt32) -> Int {
        var lo = 0
        var hi = a.count
        while lo < hi {
            let mid = (lo + hi) / 2
            if a[mid] < v { lo = mid + 1 } else { hi = mid }
        }
        return lo
    }

    /// Blocks in tile order (64 x 64 blocks per tile), so a dense chunk
    /// covers a compact patch of the image: a chunk's GPU time follows its
    /// slowest rays, and a chunk spanning whole rows would nearly always
    /// contain the most expensive region.
    static func tileOrder(bw: Int, bh: Int) -> [UInt32] {
        var order: [UInt32] = []
        order.reserveCapacity(bw * bh)
        let orderTile = 64
        for ty in stride(from: 0, to: bh, by: orderTile) {
            for tx in stride(from: 0, to: bw, by: orderTile) {
                for y in ty..<min(ty + orderTile, bh) {
                    for x in tx..<min(tx + orderTile, bw) {
                        order.append(UInt32(y * bw + x))
                    }
                }
            }
        }
        return order
    }

    /// Linear luminance and terminal class of every block's base sample (the
    /// top-left raw pixel after the base assemble) from the HDR intermediate.
    private static func baseSamples(
        linearOutHandle: FileHandle, linearURL: URL, width: Int, height: Int, linearStride: Int
    ) throws -> ([Double], [UInt8]) {
        let bw = width / 2
        let bh = height / 2
        try linearOutHandle.synchronize()
        let data = try Data(contentsOf: linearURL, options: .alwaysMapped)
        let expected = width * height * linearStride
        guard data.count >= expected else {
            fail("--adaptive-ssaa: base pass wrote \(data.count) bytes, expected \(expected)")
        }
        var lum = [Double](repeating: 0, count: bw * bh)
        var cls = [UInt8](repeating: 0, count: bw * bh)
        data.withUnsafeBytes { raw in
            let f = raw.bindMemory(to: Float.self)
            for by in 0..<bh {
                for bx in 0..<bw {
                    let i = ((2 * by) * width + 2 * bx) * 4
                    let r = Double(f[i]), g = Double(f[i + 1]), b = Double(f[i + 2])
                    let w = f[i + 3]
                    lum[by * bw + bx] = 0.2126 * r + 0.7152 * g + 0.0722 * b
                    cls[by * bw + bx] = w >= 0 ? 0 : (w <= -2.5 ? 2 : 1)
                }
            }
        }
        return (lum, cls)
    }

    private static func makeBuffer(_ device: MTLDevice, _ a: [UInt32],
                                   _ options: MTLResourceOptions) -> MTLBuffer? {
        a.withUnsafeBytes { raw in
            device.makeBuffer(bytes: raw.baseAddress!, length: raw.count, options: options)
        }
    }

    /// Trace `count` rays of a dense mode in chunks, two command buffers in
    /// flight, and wait for all of them.  A failed command buffer is retried
    /// (its rays write disjoint records, so a retry is idempotent): up to 20
    /// times when macOS discarded it, else three; then the render fails.
    private static func dense(
        template: RenderTracePhaseInput, mode: UInt32, range: Range<Int>, baseWidth: Int,
        base: MTLBuffer, list: MTLBuffer, refine: MTLBuffer,
        pathCache: RenderPathCacheBindingV1, subset: MTLBuffer
    ) throws {
        guard !range.isEmpty else { return }
        let count = range.upperBound
        var p = template.params
        p.width = UInt32(chunkRays)
        p.height = 1
        p.fullWidth = UInt32(template.width)
        p.fullHeight = UInt32(template.height)
        p.offsetX = 0
        p.offsetY = 0
        // A base ray stands for a whole output pixel, two raw rays wide, so its
        // --disk-detail-filter radius doubles; a refine ray keeps the raw one.
        if mode == 1, p.pcdSourceC.z > 0 { p.pcdSourceB.x *= 2 }
        guard let paramBuf = withUnsafeBytes(of: &p, { raw in
            template.queue.device.makeBuffer(bytes: raw.baseAddress!, length: raw.count,
                                             options: .storageModeShared)
        }) else {
            fail("--adaptive-ssaa: cannot allocate dense params")
        }
        let tgWidth = min(64, template.tracePipeline.maxTotalThreadsPerThreadgroup)
        let inFlight = DispatchSemaphore(value: 2)
        let group = DispatchGroup()
        let lock = NSLock()
        var failure: String?
        func encode(_ start: Int) -> MTLCommandBuffer {
            let cmd = template.queue.makeCommandBuffer()!
            let enc = cmd.makeComputeCommandEncoder()!
            enc.setComputePipelineState(template.tracePipeline)
            enc.setBuffer(paramBuf, offset: 0, index: 0)
            enc.setBuffer(base, offset: 0, index: 1)
            var observerState = template.observerState
            enc.setBytes(&observerState, length: MemoryLayout<ObserverStateV1>.stride, index: 4)
            var units = template.grmhdPhysicalUnits
            enc.setBytes(&units, length: MemoryLayout<GRMHDPhysicalUnitsV1>.stride, index: 5)
            var grid = template.grmhdNativeGrid
            enc.setBytes(&grid, length: MemoryLayout<GRMHDNativeGridV1>.stride, index: 8)
            var args = AdaptiveSSAAArgsV1(mode: mode, listOffset: UInt32(start),
                                          flaggedCount: UInt32(count), baseWidth: UInt32(baseWidth))
            enc.setBytes(&args, length: MemoryLayout<AdaptiveSSAAArgsV1>.stride, index: 16)
            enc.setBuffer(base, offset: 0, index: 17)
            enc.setBuffer(list, offset: 0, index: 18)
            enc.setBuffer(refine, offset: 0, index: 19)
            enc.setBuffer(subset, offset: 0, index: 20)
            var cacheArgs = pathCache.args
            enc.setBytes(&cacheArgs, length: MemoryLayout<PathCacheArgsV1>.stride, index: 12)
            enc.setBuffer(pathCache.rays, offset: 0, index: 13)
            enc.setBuffer(pathCache.pool, offset: 0, index: 14)
            enc.setBuffer(pathCache.top, offset: 0, index: 15)
            enc.setTexture(template.diskAtlasTex, index: 0)
            enc.setTexture(template.diskVol0Tex, index: 1)
            enc.setTexture(template.diskVol1Tex, index: 2)
            enc.dispatchThreads(MTLSize(width: chunkRays, height: 1, depth: 1),
                                threadsPerThreadgroup: MTLSize(width: tgWidth, height: 1, depth: 1))
            enc.endEncoding()
            return cmd
        }
        func submit(_ start: Int, attempt: Int) {
            let cmd = encode(start)
            cmd.addCompletedHandler { done in
                if done.status == .error {
                    FileHandle.standardError.write(Data(
                        "adaptive-ssaa: chunk at ray \(start) attempt \(attempt) error: \(done.error.map { "\($0)" } ?? "unknown")\n".utf8
                    ))
                    let discarded: Bool
                    if case .discarded = RenderGPURecovery.classify(done.error) { discarded = true } else { discarded = false }
                    if attempt < (discarded ? 20 : 3) {
                        RenderEvents.shared?.gpuRetry(
                            attempt: attempt + 1, message: done.error?.localizedDescription ?? "unknown GPU error"
                        )
                        DispatchQueue.global().asyncAfter(deadline: .now() + RenderGPURecovery.delay(attempt: attempt)) {
                            submit(start, attempt: attempt + 1)
                        }
                        return
                    }
                    lock.lock()
                    failure = "dense adaptive chunk at ray \(start) failed: \(done.error.map { "\($0)" } ?? "unknown")"
                    lock.unlock()
                } else {
                    RenderEvents.shared?.advance(by: min(chunkRays, count - start))
                }
                inFlight.signal()
                group.leave()
            }
            cmd.commit()
        }
        var start = range.lowerBound
        while start < count {
            inFlight.wait()
            group.enter()
            submit(start, attempt: 0)
            start += chunkRays
        }
        group.wait()
        if let failure { fail("--adaptive-ssaa: \(failure)") }
    }

    /// Refine flags per output pixel (block), from the base samples:
    /// terminal class differs from any in-frame 8-neighbour, or the relative
    /// standard deviation of linear luminance over the in-frame 3 x 3
    /// neighbourhood exceeds `tau` on a pixel above the dark floor
    /// (1e-3 x the 99th percentile of the lit base luminance); then dilated
    /// by one block.
    static func flagBlocks(lum: [Double], cls: [UInt8], bw: Int, bh: Int, tau: Double) -> [Bool] {
        var lit = lum.filter { $0 > 0 }
        var floorL = 0.0
        if !lit.isEmpty {
            lit.sort()
            let k = min(lit.count - 1, Int((Double(lit.count - 1) * 0.99).rounded()))
            floorL = 1e-3 * lit[k]
        }
        var raw = [Bool](repeating: false, count: bw * bh)
        for y in 0..<bh {
            for x in 0..<bw {
                let c = y * bw + x
                var boundary = false
                var n = 0.0, s1 = 0.0, s2 = 0.0
                for dy in -1...1 {
                    let yy = y + dy
                    if yy < 0 || yy >= bh { continue }
                    for dx in -1...1 {
                        let xx = x + dx
                        if xx < 0 || xx >= bw { continue }
                        let j = yy * bw + xx
                        if cls[j] != cls[c] { boundary = true }
                        let l = lum[j]
                        n += 1; s1 += l; s2 += l * l
                    }
                }
                var contrast = false
                if lum[c] > floorL {
                    let mean = s1 / n
                    let variance = max(s2 / n - mean * mean, 0)
                    contrast = variance.squareRoot() > tau * max(mean, Double.leastNormalMagnitude)
                }
                raw[c] = boundary || contrast
            }
        }
        var dilated = raw
        for y in 0..<bh {
            for x in 0..<bw where raw[y * bw + x] {
                for dy in -1...1 {
                    let yy = y + dy
                    if yy < 0 || yy >= bh { continue }
                    for dx in -1...1 {
                        let xx = x + dx
                        if xx < 0 || xx >= bw { continue }
                        dilated[yy * bw + xx] = true
                    }
                }
            }
        }
        return dilated
    }
}
