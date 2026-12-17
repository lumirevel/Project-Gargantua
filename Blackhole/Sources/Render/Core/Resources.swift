import Foundation
import Metal
import zlib

struct DiskAtlasMeta: Codable {
    var width: Int
    var height: Int
    var format: String?
    var channels: [String]?
    var rNormMin: Double?
    var rNormMax: Double?
    var rNormWarp: Double?
}

struct DiskVolumeMeta: Codable {
    var r: Int?
    var phi: Int?
    var z: Int?
    var nr: Int?
    var nphi: Int?
    var nz: Int?
    var width: Int?
    var height: Int?
    var depth: Int?
    var format: String?
    var channels: [String]?
    var rNormMin: Double?
    var rNormMax: Double?
    var zNormMax: Double?
    var rNormWarp: Double?
}

enum Resources {
    static func ensureParentDirectory(_ path: String) throws {
        let url = URL(fileURLWithPath: path)
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
    }
}

struct InFlightTraceSlot {
    let traceParamBuf: MTLBuffer
    let traceTileBuf: MTLBuffer?
    let linearParamBuf: MTLBuffer?
    let linearTileBuf: MTLBuffer?
}

struct RenderFrameResources {
    let outputURL: URL
    let linearOutputURL: URL
    let collisionBuffer: MTLBuffer?
    let collisionBase: UnsafeMutableRawPointer?
    let directLinearTraceBuf: MTLBuffer?
    let directLinearHitCountBuf: MTLBuffer?
    let directLinearParamBuf: MTLBuffer?
    let observerWorldlineSampleBufs: [MTLBuffer]
    let observerSlowLightReadbackBuf: MTLBuffer?
    let composeBaseBufForLinear: MTLBuffer?
    let traceSlots: [InFlightTraceSlot]
    let traceStride: Int
    let collisionStorageSize: Int
    let maxInFlight: Int
    let slotBytes: Int
}

extension Resources {
    static func makeFrameResources(
        device: MTLDevice,
        config: ResolvedRenderConfig,
        params: PackedParams,
        policy: RenderResourcePolicy,
        useDirectLinear: Bool,
        useInMemoryCollisions: Bool,
        useLinear32Intermediate: Bool,
        width: Int,
        height: Int,
        composeExposure: Float,
        composeLookID: UInt32,
        spectralEncodingID: UInt32,
        composePrecisionID: UInt32,
        composeAnalysisMode: UInt32,
        composeCameraModelID: UInt32,
        cameraProfileID: UInt32,
        realismProfileID: UInt32,
        composeCameraPsfSigmaArg: Float,
        composeCameraReadNoiseArg: Float,
        composeCameraShotNoiseArg: Float,
        composeCameraFlareStrengthArg: Float,
        backgroundModeID: UInt32,
        backgroundStarDensityArg: Float,
        backgroundStarStrengthArg: Float,
        backgroundNebulaStrengthArg: Float,
        preserveHighlightColor: UInt32,
        downsampleArg: Int,
        composeDitherArg: Float,
        composeInnerEdgeArg: Float,
        composeSpectralStepArg: Float,
        tileSize: Int,
        traceInFlightOverrideArg: Int
    ) -> RenderFrameResources {
        let directLinearTraceBuf: MTLBuffer? =
            useDirectLinear
            ? device.makeBuffer(length: policy.linearOutSize, options: .storageModePrivate)
            : nil
        let directLinearEnabled = directLinearTraceBuf != nil
        if useDirectLinear, directLinearTraceBuf == nil {
            fail("failed to allocate direct HDR trace buffer (\(policy.linearOutSize) bytes)")
        }
        // The existing 9-lane counter is also required by collision ray-bundle
        // kernels: their aggregate CollisionInfo cannot retain all center,
        // differential, and SSAA terminal states. Classic one-ray collision
        // paths are accounted exactly by host payload scans instead.
        let needsGPUTraceCounters = directLinearEnabled || config.rayBundleActive
        let directLinearHitCountBuf: MTLBuffer? = needsGPUTraceCounters
            ? device.makeBuffer(
                length: ObserverWorldlineCounterLayout.count * MemoryLayout<UInt32>.stride,
                options: .storageModeShared
            )
            : nil
        if needsGPUTraceCounters, directLinearHitCountBuf == nil {
            fail("failed to allocate traced-ray terminal counter buffer")
        }
        if let directLinearHitCountBuf {
            memset(directLinearHitCountBuf.contents(), 0, directLinearHitCountBuf.length)
        }

        let traceStride = policy.stride
        let collisionStorageSize = policy.collisionStorageSize

        let collisionBuffer: MTLBuffer? = (useInMemoryCollisions && !directLinearEnabled)
            ? device.makeBuffer(length: collisionStorageSize, options: .storageModeShared)
            : nil
        if useInMemoryCollisions, collisionBuffer == nil, !directLinearEnabled {
            fail("failed to allocate in-memory collision buffer (\(collisionStorageSize) bytes)")
        }
        let collisionBase = collisionBuffer?.contents()

        let outputURL = URL(fileURLWithPath: config.executionOutPath)
        let linearOutputURL = URL(
            fileURLWithPath: config.executionLinear32OutPath
        )

        var composeParamsBase = params
        let composeBaseBufForLinear: MTLBuffer? = useLinear32Intermediate
            ? device.makeBuffer(bytes: &composeParamsBase, length: MemoryLayout<PackedParams>.stride, options: [])
            : nil
        if useLinear32Intermediate, composeBaseBufForLinear == nil {
            fail("failed to allocate linear32 base param buffer")
        }

        let directLinearParamBuf: MTLBuffer?
        if directLinearEnabled {
            var directLinearParams = ComposeParams(
                tileWidth: UInt32(width),
                tileHeight: UInt32(height),
                downsample: 1,
                outTileWidth: 0,
                outTileHeight: 0,
                srcOffsetX: 0,
                srcOffsetY: 0,
                outOffsetX: 0,
                outOffsetY: 0,
                fullInputWidth: UInt32(width),
                fullInputHeight: UInt32(height),
                exposure: composeExposure,
                dither: composeDitherArg,
                innerEdgeMult: composeInnerEdgeArg,
                spectralStep: composeSpectralStepArg,
                cloudQ10: 0.0,
                cloudInvSpan: 1.0,
                look: composeLookID,
                spectralEncoding: spectralEncodingID,
                precisionMode: composePrecisionID,
                analysisMode: composeAnalysisMode,
                cloudBins: 0,
                lumBins: 0,
                lumLogMin: 0.0,
                lumLogMax: 0.0,
                cameraModel: composeCameraModelID,
                cameraPsfSigmaPx: composeCameraPsfSigmaArg,
                cameraReadNoise: composeCameraReadNoiseArg,
                cameraShotNoise: composeCameraShotNoiseArg,
                cameraFlareStrength: composeCameraFlareStrengthArg,
                backgroundMode: backgroundModeID,
                backgroundStarDensity: backgroundStarDensityArg,
                backgroundStarStrength: backgroundStarStrengthArg,
                backgroundNebulaStrength: backgroundNebulaStrengthArg,
                preserveHighlightColor: preserveHighlightColor,
                diskNoiseModel: params.diskNoiseModel,
                cameraProfile: cameraProfileID,
                realismProfile: realismProfileID,
                cameraFlags: config.cameraFlags,
                cameraSceneR: config.cameraSceneR,
                cameraSceneG: config.cameraSceneG,
                cameraSceneB: config.cameraSceneB,
                cameraDisplayR: config.cameraDisplayR,
                cameraDisplayG: config.cameraDisplayG,
                cameraDisplayB: config.cameraDisplayB,
                cameraSensorParams: config.cameraSensorParams,
                cameraNoiseParams: config.cameraNoiseParams,
                cameraColorParams: config.cameraColorParams,
                cameraGlareParams: config.cameraGlareParams
            )
            directLinearParams.diskPrecisionTexture = params.diskPrecisionTexture
            directLinearParamBuf = device.makeBuffer(bytes: &directLinearParams, length: MemoryLayout<ComposeParams>.stride, options: [])
            if directLinearParamBuf == nil {
                fail("failed to allocate direct linear compose param buffer")
            }
        } else {
            directLinearParamBuf = nil
        }

        let dsForTile = config.composeGPU ? downsampleArg : 1
        let baseTile = max(1, tileSize)
        let alignedTile = max(dsForTile, (baseTile / dsForTile) * dsForTile)
        let effectiveTile = alignedTile
        let maxTraceTilePixels = effectiveTile * effectiveTile
        let traceTileTotal = max(1, ((width + effectiveTile - 1) / effectiveTile) * ((height + effectiveTile - 1) / effectiveTile))

        var observerWorldlineSampleBufs: [MTLBuffer] = []
        var observerSlowLightReadbackBuf: MTLBuffer?
        if config.observerWorldlineEnabled {
            let stride = MemoryLayout<ObserverWorldlineSampleV1>.stride
            let (bytes, overflow) = config.observerWorldlineSamplesV1.count
                .multipliedReportingOverflow(by: stride)
            guard !overflow, bytes > 0,
                  bytes == config.observerWorldlineScheduleBytes,
                  bytes <= 256 * 1024 * 1024 else {
                fail("observer worldline trace buffer violates the 256 MiB schedule bound")
            }
            let buffer = config.observerWorldlineSamplesV1.withUnsafeBufferPointer { raw -> MTLBuffer? in
                guard let base = raw.baseAddress else { return nil }
                return device.makeBuffer(bytes: base, length: bytes, options: .storageModeShared)
            }
            guard let buffer else {
                fail("failed to allocate observer worldline schedule (\(bytes) bytes)")
            }
            observerWorldlineSampleBufs = [buffer]
            let readbackBytes = max(
                config.observerSlowLightReadbackBytes,
                MemoryLayout<ObserverSlowLightRayRecordV1>.stride
            )
            observerSlowLightReadbackBuf = device.makeBuffer(
                length: readbackBytes, options: .storageModePrivate
            )
            guard observerSlowLightReadbackBuf != nil else {
                fail("failed to allocate observer slow-light timing buffer (\(readbackBytes) bytes)")
            }
        } else {
            observerSlowLightReadbackBuf = nil
        }

        let slotTraceParamBytes = MemoryLayout<PackedParams>.stride
        let slotTraceTileBytes = maxTraceTilePixels * traceStride
        let slotLinearParamBytes = useLinear32Intermediate ? MemoryLayout<ComposeParams>.stride : 0
        let slotLinearTileBytes = useLinear32Intermediate ? (maxTraceTilePixels * policy.linearStride) : 0
        let needsTraceTile = !(useInMemoryCollisions && !useLinear32Intermediate) && !directLinearEnabled
        let slotBytes = slotTraceParamBytes
            + (needsTraceTile ? slotTraceTileBytes : 0)
            + slotLinearParamBytes
            + slotLinearTileBytes

        let inFlightBudget = policy.inFlightBudget()
        var maxInFlight = 2
        if slotBytes > 0 && slotBytes * 3 <= inFlightBudget {
            maxInFlight = 3
        }
        if traceInFlightOverrideArg > 0 {
            maxInFlight = traceInFlightOverrideArg
        } else if useLinear32Intermediate {
            maxInFlight = min(maxInFlight, 2)
        }
        maxInFlight = min(maxInFlight, traceTileTotal)
        maxInFlight = max(1, maxInFlight)

        var traceSlots: [InFlightTraceSlot] = []
        traceSlots.reserveCapacity(maxInFlight)
        for _ in 0..<maxInFlight {
            guard let traceParamBuf = device.makeBuffer(length: slotTraceParamBytes, options: .storageModeShared) else {
                fail("failed to allocate trace param buffer slot")
            }
            let traceTileBuf: MTLBuffer?
            if needsTraceTile {
                guard let buf = device.makeBuffer(length: slotTraceTileBytes, options: .storageModeShared) else {
                    fail("failed to allocate trace tile buffer slot")
                }
                traceTileBuf = buf
            } else {
                traceTileBuf = nil
            }

            let linearParamBuf: MTLBuffer?
            let linearTileBuf: MTLBuffer?
            if useLinear32Intermediate {
                guard let lp = device.makeBuffer(length: MemoryLayout<ComposeParams>.stride, options: .storageModeShared) else {
                    fail("failed to allocate linear32 compose param buffer slot")
                }
                guard let lt = device.makeBuffer(length: maxTraceTilePixels * policy.linearStride, options: .storageModeShared) else {
                    fail("failed to allocate linear32 tile buffer slot")
                }
                linearParamBuf = lp
                linearTileBuf = lt
            } else {
                linearParamBuf = nil
                linearTileBuf = nil
            }

            traceSlots.append(
                InFlightTraceSlot(
                    traceParamBuf: traceParamBuf,
                    traceTileBuf: traceTileBuf,
                    linearParamBuf: linearParamBuf,
                    linearTileBuf: linearTileBuf
                )
            )
        }

        return RenderFrameResources(
            outputURL: outputURL,
            linearOutputURL: linearOutputURL,
            collisionBuffer: collisionBuffer,
            collisionBase: collisionBase,
            directLinearTraceBuf: directLinearTraceBuf,
            directLinearHitCountBuf: directLinearHitCountBuf,
            directLinearParamBuf: directLinearParamBuf,
            observerWorldlineSampleBufs: observerWorldlineSampleBufs,
            observerSlowLightReadbackBuf: observerSlowLightReadbackBuf,
            composeBaseBufForLinear: composeBaseBufForLinear,
            traceSlots: traceSlots,
            traceStride: traceStride,
            collisionStorageSize: collisionStorageSize,
            maxInFlight: maxInFlight,
            slotBytes: slotBytes
        )
    }
}

func writePPM(path: String, width: Int, height: Int, rgb: [UInt8]) throws {
    let header = "P6\n\(width) \(height)\n255\n"
    let url = URL(fileURLWithPath: path)
    var data = Data(header.utf8)
    data.append(contentsOf: rgb)
    try data.write(to: url, options: .atomic)
}

/// 8-bit RGB PNG written in-process: filter 0 on every row, one zlib stream
/// at level 6, chunks IHDR / IDAT / IEND only.  The byte layout matches
/// Blackhole/scripts/ppm_to_png.py (same zlib), which every PNG used to pass
/// through as a child process (about 0.5 s per 4K frame).
func writePNG(path: String, width: Int, height: Int, rgb: [UInt8]) throws {
    let rowBytes = width * 3
    guard width > 0, height > 0, rgb.count == rowBytes * height else {
        throw NSError(domain: "Blackhole", code: 3, userInfo: [
            NSLocalizedDescriptionKey: "PNG write: \(rgb.count) bytes for \(width) x \(height) RGB"])
    }
    var raw = [UInt8](repeating: 0, count: (rowBytes + 1) * height)
    raw.withUnsafeMutableBufferPointer { dst in
        rgb.withUnsafeBufferPointer { src in
            for y in 0..<height {
                let d = dst.baseAddress! + y * (rowBytes + 1) + 1
                d.update(from: src.baseAddress! + y * rowBytes, count: rowBytes)
            }
        }
    }
    try writePNGFiltered(path: path, width: width, height: height, bitDepth: 8, raw: raw)
}

/// 16-bit-per-channel RGB PNG (samples big-endian, filter 0 rows).
func writePNG16(path: String, width: Int, height: Int, rgb16: [UInt16], hdrPQ: Bool = false) throws {
    let rowBytes = width * 6
    guard width > 0, height > 0, rgb16.count == width * 3 * height else {
        throw NSError(domain: "Blackhole", code: 3, userInfo: [
            NSLocalizedDescriptionKey: "PNG write: \(rgb16.count) samples for \(width) x \(height) RGB16"])
    }
    var raw = [UInt8](repeating: 0, count: (rowBytes + 1) * height)
    raw.withUnsafeMutableBufferPointer { dst in
        rgb16.withUnsafeBufferPointer { src in
            for y in 0..<height {
                var d = y * (rowBytes + 1) + 1
                var i = y * width * 3
                for _ in 0..<(width * 3) {
                    let v = src[i]
                    dst[d] = UInt8(v >> 8); dst[d + 1] = UInt8(v & 0xff)
                    d += 2; i += 1
                }
            }
        }
    }
    // cICP: Rec.2020 primaries (9), PQ transfer (16), RGB (0), full range.
    try writePNGFiltered(path: path, width: width, height: height, bitDepth: 16, raw: raw,
                         cicp: hdrPQ ? [9, 16, 0, 1] : nil)
}

private func writePNGFiltered(path: String, width: Int, height: Int, bitDepth: UInt8, raw: [UInt8],
                              cicp: [UInt8]? = nil) throws {
    var zLen = compressBound(uLong(raw.count))
    var z = [UInt8](repeating: 0, count: Int(zLen))
    let zrc = compress2(&z, &zLen, raw, uLong(raw.count), 6)
    guard zrc == Z_OK else {
        throw NSError(domain: "Blackhole", code: 3, userInfo: [
            NSLocalizedDescriptionKey: "PNG write: zlib compress2 failed (\(zrc))"])
    }
    func be32(_ v: UInt32) -> [UInt8] {
        [UInt8(v >> 24), UInt8((v >> 16) & 0xff), UInt8((v >> 8) & 0xff), UInt8(v & 0xff)]
    }
    var out = Data([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
    func chunk(_ type: String, _ payload: UnsafeBufferPointer<UInt8>) {
        let t = Array(type.utf8)
        var crc = crc32(0, t, uInt(t.count))
        if payload.count > 0 { crc = crc32(crc, payload.baseAddress, uInt(payload.count)) }
        out.append(contentsOf: be32(UInt32(payload.count)))
        out.append(contentsOf: t)
        if payload.count > 0 { out.append(payload) }
        out.append(contentsOf: be32(UInt32(truncatingIfNeeded: crc)))
    }
    let ihdr = be32(UInt32(width)) + be32(UInt32(height)) + [bitDepth, 2, 0, 0, 0]
    ihdr.withUnsafeBufferPointer { chunk("IHDR", $0) }
    if let cicp { cicp.withUnsafeBufferPointer { chunk("cICP", $0) } }
    z.withUnsafeBufferPointer { chunk("IDAT", UnsafeBufferPointer(rebasing: $0[0..<Int(zLen)])) }
    [UInt8]().withUnsafeBufferPointer { chunk("IEND", $0) }
    try out.write(to: URL(fileURLWithPath: path), options: .atomic)
}

@discardableResult
func runProcess(_ launchPath: String, _ args: [String]) -> Int32 {
    let proc = Process()
    proc.executableURL = URL(fileURLWithPath: launchPath)
    proc.arguments = args
    do {
        try proc.run()
        proc.waitUntilExit()
        return proc.terminationStatus
    } catch {
        return -1
    }
}

func updateBuffer<T>(_ buffer: MTLBuffer, with value: inout T) {
    withUnsafeBytes(of: &value) { raw in
        guard let base = raw.baseAddress else { return }
        memcpy(buffer.contents(), base, raw.count)
    }
}

func writeRawBuffer(
    to url: URL,
    sourceBase: UnsafeRawPointer,
    byteCount: Int,
    scientificTransaction: ScientificOutputTransaction? = nil
) throws {
    let handle: FileHandle
    if let scientificTransaction {
        handle = try scientificTransaction.openPrimaryArtifactExclusive(
            executionPath: url.path,
            expectedBytes: UInt64(byteCount)
        )
    } else {
        _ = FileManager.default.createFile(
            atPath: url.path,
            contents: nil
        )
        handle = try FileHandle(forWritingTo: url)
    }
    defer { try? handle.close() }
    try handle.truncate(atOffset: UInt64(byteCount))
    try handle.seek(toOffset: 0)
    let chunkBytes = 4 * 1024 * 1024
    var offset = 0
    while offset < byteCount {
        let count = min(chunkBytes, byteCount - offset)
        let ptr = sourceBase.advanced(by: offset)
        try handle.write(contentsOf: Data(bytes: ptr, count: count))
        offset += count
    }
    try handle.synchronize()
}

func makeFloat4Texture2D(device: MTLDevice,
                         width: Int,
                         height: Int,
                         data: Data,
                         label: String,
                         mipmappedWrapX: Bool = false) -> MTLTexture {
    let w = max(width, 1)
    let h = max(height, 1)
    let expectedBytes = w * h * MemoryLayout<SIMD4<Float>>.stride
    if data.count != expectedBytes {
        fail("\(label) size mismatch: got \(data.count), expected \(expectedBytes) for \(w)x\(h) float4")
    }
    let desc = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba32Float, width: w, height: h, mipmapped: mipmappedWrapX)
    desc.usage = [.shaderRead]
    desc.storageMode = .shared
    guard let tex = device.makeTexture(descriptor: desc) else {
        fail("failed to create texture: \(label)")
    }
    let rowBytes = w * MemoryLayout<SIMD4<Float>>.stride
    data.withUnsafeBytes { raw in
        guard let base = raw.baseAddress else { return }
        tex.replace(region: MTLRegionMake2D(0, 0, w, h), mipmapLevel: 0, withBytes: base, bytesPerRow: rowBytes)
    }
    if mipmappedWrapX && tex.mipmapLevelCount > 1 {
        // Mosaic footprint filtering: 2x2 box-filtered mip chain,
        // periodic in x (azimuth) and clamped in y (radius).  Built on the CPU
        // once at setup so no blit encoder or GPU sync is added to the frame.
        var src = [SIMD4<Float>](repeating: .zero, count: w * h)
        src.withUnsafeMutableBytes { dst in
            data.withUnsafeBytes { raw in dst.copyMemory(from: raw) }
        }
        var sw = w, sh = h
        for level in 1..<tex.mipmapLevelCount {
            let dw = max(sw / 2, 1), dh = max(sh / 2, 1)
            var dstLevel = [SIMD4<Float>](repeating: .zero, count: dw * dh)
            for j in 0..<dh {
                let y0 = min(2 * j, sh - 1), y1 = min(2 * j + 1, sh - 1)
                for i in 0..<dw {
                    let x0 = (2 * i) % sw, x1 = (2 * i + 1) % sw
                    let sum = src[y0 * sw + x0] + src[y0 * sw + x1] + src[y1 * sw + x0] + src[y1 * sw + x1]
                    dstLevel[j * dw + i] = sum * 0.25
                }
            }
            dstLevel.withUnsafeBytes { raw in
                tex.replace(region: MTLRegionMake2D(0, 0, dw, dh), mipmapLevel: level,
                            withBytes: raw.baseAddress!, bytesPerRow: dw * MemoryLayout<SIMD4<Float>>.stride)
            }
            src = dstLevel; sw = dw; sh = dh
        }
    }
    return tex
}

func makeFloat4Texture3D(device: MTLDevice,
                         width: Int,
                         height: Int,
                         depth: Int,
                         data: Data,
                         label: String) -> MTLTexture {
    let w = max(width, 1)
    let h = max(height, 1)
    let d = max(depth, 1)
    let expectedBytes = w * h * d * MemoryLayout<SIMD4<Float>>.stride
    if data.count != expectedBytes {
        fail("\(label) size mismatch: got \(data.count), expected \(expectedBytes) for \(w)x\(h)x\(d) float4")
    }
    let desc = MTLTextureDescriptor()
    desc.textureType = .type3D
    desc.pixelFormat = .rgba32Float
    desc.width = w
    desc.height = h
    desc.depth = d
    desc.mipmapLevelCount = 1
    desc.usage = [.shaderRead]
    desc.storageMode = .shared
    guard let tex = device.makeTexture(descriptor: desc) else {
        fail("failed to create 3D texture: \(label)")
    }
    let rowBytes = w * MemoryLayout<SIMD4<Float>>.stride
    let imageBytes = rowBytes * h
    data.withUnsafeBytes { raw in
        guard let base = raw.baseAddress else { return }
        tex.replace(region: MTLRegionMake3D(0, 0, 0, w, h, d), mipmapLevel: 0, slice: 0, withBytes: base, bytesPerRow: rowBytes, bytesPerImage: imageBytes)
    }
    return tex
}

func loadDiskAtlas(path: String, widthOverride: Int, heightOverride: Int) throws -> (data: Data, width: Int, height: Int, rNormMin: Double?, rNormMax: Double?, rNormWarp: Double?) {
    let atlasURL = URL(fileURLWithPath: path)
    let atlasData = try Data(contentsOf: atlasURL, options: [.mappedIfSafe])

    var width = widthOverride
    var height = heightOverride
    var rNormMin: Double? = nil
    var rNormMax: Double? = nil
    var rNormWarp: Double? = nil
    if width <= 0 || height <= 0 {
        let metaURL = URL(fileURLWithPath: path + ".json")
        if FileManager.default.fileExists(atPath: metaURL.path) {
            let metaData = try Data(contentsOf: metaURL)
            let meta = try JSONDecoder().decode(DiskAtlasMeta.self, from: metaData)
            width = meta.width
            height = meta.height
            rNormMin = meta.rNormMin
            rNormMax = meta.rNormMax
            rNormWarp = meta.rNormWarp
        }
    } else {
        let metaURL = URL(fileURLWithPath: path + ".json")
        if FileManager.default.fileExists(atPath: metaURL.path) {
            let metaData = try Data(contentsOf: metaURL)
            let meta = try JSONDecoder().decode(DiskAtlasMeta.self, from: metaData)
            rNormMin = meta.rNormMin
            rNormMax = meta.rNormMax
            rNormWarp = meta.rNormWarp
        }
    }

    if width <= 0 || height <= 0 {
        throw NSError(domain: "Blackhole", code: 10, userInfo: [NSLocalizedDescriptionKey: "disk atlas needs width/height (pass --disk-atlas-width/--disk-atlas-height or provide <atlas>.json)"])
    }

    let expectedBytes = width * height * MemoryLayout<SIMD4<Float>>.stride
    if atlasData.count != expectedBytes {
        throw NSError(domain: "Blackhole", code: 11, userInfo: [NSLocalizedDescriptionKey: "disk atlas size mismatch: got \(atlasData.count), expected \(expectedBytes) for \(width)x\(height) float4"])
    }

    return (atlasData, width, height, rNormMin, rNormMax, rNormWarp)
}

func loadDiskVolume(path: String, metaPath: String, rOverride: Int, phiOverride: Int, zOverride: Int) throws -> (data: Data, r: Int, phi: Int, z: Int, rNormMin: Double?, rNormMax: Double?, zNormMax: Double?, rNormWarp: Double?, format: String?) {
    let volumeURL = URL(fileURLWithPath: path)
    let volumeData = try Data(contentsOf: volumeURL, options: [.mappedIfSafe])

    var r = rOverride
    var phi = phiOverride
    var z = zOverride
    var rNormMin: Double? = nil
    var rNormMax: Double? = nil
    var zNormMax: Double? = nil
    var rNormWarp: Double? = nil
    var format: String? = nil

    let metaURL = URL(fileURLWithPath: metaPath.isEmpty ? (path + ".json") : metaPath)
    if FileManager.default.fileExists(atPath: metaURL.path) {
        let metaData = try Data(contentsOf: metaURL)
        let meta = try JSONDecoder().decode(DiskVolumeMeta.self, from: metaData)
        if r <= 0 {
            r = meta.r ?? meta.nr ?? meta.width ?? 0
        }
        if phi <= 0 {
            phi = meta.phi ?? meta.nphi ?? meta.height ?? 0
        }
        if z <= 0 {
            z = meta.z ?? meta.nz ?? meta.depth ?? 0
        }
        rNormMin = meta.rNormMin
        rNormMax = meta.rNormMax
        zNormMax = meta.zNormMax
        rNormWarp = meta.rNormWarp
        format = meta.format
    }

    if r <= 0 || phi <= 0 || z <= 0 {
        throw NSError(
            domain: "Blackhole",
            code: 12,
            userInfo: [NSLocalizedDescriptionKey: "disk volume needs dimensions (pass --disk-volume-r/--disk-volume-phi/--disk-volume-z or provide <volume>.json)"]
        )
    }

    let expectedBytes = r * phi * z * MemoryLayout<SIMD4<Float>>.stride
    if volumeData.count != expectedBytes {
        throw NSError(
            domain: "Blackhole",
            code: 13,
            userInfo: [NSLocalizedDescriptionKey: "disk volume size mismatch: got \(volumeData.count), expected \(expectedBytes) for \(r)x\(phi)x\(z) float4"]
        )
    }

    return (volumeData, r, phi, z, rNormMin, rNormMax, zNormMax, rNormWarp, format)
}
