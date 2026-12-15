import Foundation
import Metal

enum ComposeStrategyPreference {
    case fullFrameFirst
    case tileFirst
}

struct RenderResourcePolicy {
    let count: Int
    let stride: Int
    let liteStride: Int
    let linearStride: Int
    let useInMemoryCollisions: Bool
    let collisionLite32Safe: Bool
    let directLinearTraceSafe: Bool
    let directLinearUnsafeReason: String
    let workingSetCap: Int
    let outWidth: Int
    let outHeight: Int
    let linearOutSize: Int
    let outSize: Int
    let fullComposeOutBytes: Int
    let approxTextureBytes: Int
    let directLinearThresholdBytes: Int
    let directLinearPreferred: Bool
    let projectedDirectLinearBytes: Int
    let projectedFullComposeBytes: Int
    let composeStrategyPreference: ComposeStrategyPreference

    init(config: ResolvedRenderConfig, params: PackedParams, device: MTLDevice) {
        count = config.width * config.height
        stride = MemoryLayout<CollisionInfo>.stride
        liteStride = MemoryLayout<CollisionLite32>.stride
        linearStride = MemoryLayout<SIMD4<Float>>.stride
        useInMemoryCollisions = config.composeGPU && config.gpuFullCompose
        collisionLite32Safe =
            !config.scientificAdmission.requested &&
            !config.rayBundleActive &&
            config.diskPhysicsModeID == 0 &&
            !config.visibleModeEnabled &&
            config.composeAnalysisMode == 0 &&
            config.diskGrmhdDebugID == 0 &&
            // Profile 8 reads emit_phi/ct, which the 32-byte record drops.
            config.realismProfileID != 8 &&
            // A disk-time sweep re-evaluates the profile-7 source on the cached
            // 64-byte records (refreshMRIAtlasSurfaceSource); keep them full
            // even when the frame is large enough to prefer the lite record.
            config.diskTimeSweepTimes.isEmpty
        let directLinearModelSafe =
            (config.diskPhysicsModeID == 0 && (config.diskModelResolved == "flow" || config.diskModelResolved == "atlas")) ||
            (config.diskPhysicsModeID == 3 &&
             (params.diskVolumeFormat == 1 || params.diskVolumeFormat == 2) &&
             params.diskVolumeMode != 0)
        let thinVisibleReferenceDebugSafe =
            (config.diskPhysicsModeID == 0 &&
             config.visibleTeffModelID == 3 &&
             config.composeAnalysisMode >= 31 &&
             config.composeAnalysisMode <= 44)
        let thinVisibleReferenceRayBundleDirectSafe =
            (config.diskPhysicsModeID == 0 &&
             config.visibleTeffModelID == 3 &&
             config.diskGrmhdDebugID == 0)
        directLinearUnsafeReason = {
            if config.rayBundleActive && !thinVisibleReferenceRayBundleDirectSafe { return "ray bundle requires collision fields" }
            if config.visibleModeEnabled { return "visible mode requires collision fields" }
            if config.composeAnalysisMode != 0 && !thinVisibleReferenceDebugSafe { return "analysis mode requires collision fields" }
            if config.diskGrmhdDebugID != 0 { return "GRMHD debug output requires collision fields" }
            if !directLinearModelSafe { return "disk model is not validated for direct HDR" }
            if !config.diskTimeSweepTimes.isEmpty { return "disk-time sweep re-composes from collision records" }
            return ""
        }()
        directLinearTraceSafe =
            useInMemoryCollisions &&
            config.discardCollisionOutput &&
            (!config.rayBundleActive || thinVisibleReferenceRayBundleDirectSafe) &&
            !config.visibleModeEnabled &&
            (config.composeAnalysisMode == 0 || thinVisibleReferenceDebugSafe) &&
            config.diskGrmhdDebugID == 0 &&
            directLinearModelSafe &&
            // A disk-time sweep re-composes every frame from the cached
            // collision records, so it needs the route that keeps them.
            config.diskTimeSweepTimes.isEmpty
        workingSetCap = Int(min(device.recommendedMaxWorkingSetSize, UInt64(Int.max)))
        outWidth = config.width / config.downsampleArg
        outHeight = config.height / config.downsampleArg
        linearOutSize = count * linearStride
        outSize = count * stride
        fullComposeOutBytes = outWidth * outHeight * MemoryLayout<UInt32>.stride
        let diskAssetBytes = config.uploadedDiskAssetBytes > 0
            ? config.uploadedDiskAssetBytes
            : (config.diskAtlasData.count + config.diskVolume0Data.count + config.diskVolume1Data.count)
        approxTextureBytes = diskAssetBytes
            + max(config.observerWorldlineScheduleBytes, 0)
            + max(config.observerSlowLightReadbackBytes, 0)
        directLinearThresholdBytes = 256 * 1024 * 1024
        let grmhdScalarDirectDefault =
            (config.diskPhysicsModeID == 3 && !config.visibleModeEnabled && config.diskGrmhdDebugID == 0)
        let thinVisibleReferenceDirectDefault =
            (config.diskPhysicsModeID == 0 &&
             config.visibleTeffModelID == 3 &&
             config.diskGrmhdDebugID == 0 &&
             (config.composeAnalysisMode == 0 || thinVisibleReferenceDebugSafe))
        directLinearPreferred =
            directLinearTraceSafe &&
            (
                config.traceHDRDirectMode == "on" ||
                (config.traceHDRDirectMode == "auto" && (grmhdScalarDirectDefault || thinVisibleReferenceDirectDefault || outSize >= directLinearThresholdBytes))
            )
        projectedDirectLinearBytes = approxTextureBytes + linearOutSize + fullComposeOutBytes
        projectedFullComposeBytes = approxTextureBytes + outSize + linearOutSize + fullComposeOutBytes
        composeStrategyPreference = {
            // Warm preview serve: always full-frame. The tiled route corrupts / hangs
            // the GPU when this warm runtime renders at a non-launch resolution.
            if config.serveFullFrameCompose {
                return .fullFrameFirst
            }
            if config.diskPhysicsModeID == 3 || config.rayBundleActive {
                return .fullFrameFirst
            }
            if config.diskPhysicsModeID == 1 {
                return .tileFirst
            }
            if config.diskPhysicsModeID == 0 && config.diskModelResolved.hasPrefix("perlin") {
                return .tileFirst
            }
            return .fullFrameFirst
        }()
    }

    func directLinearAllowed() -> Bool {
        directLinearPreferred &&
        (workingSetCap <= 0 || projectedDirectLinearBytes <= Int(Double(workingSetCap) * 0.92))
    }

    /// The 32-byte lite record is retired (docs/realism/route_consolidation_v1.md):
    /// every route keeps the 64-byte CollisionInfo record. These stay as
    /// constant-false functions until the lite code is deleted.
    func inMemoryCollisionLiteEnabled(directLinearEnabled: Bool) -> Bool {
        false
    }

    func collisionLite32Enabled(directLinearEnabled: Bool, useLinear32Intermediate: Bool) -> Bool {
        false
    }

    func traceStride(collisionLite32Enabled: Bool) -> Int {
        collisionLite32Enabled ? liteStride : stride
    }

    func collisionStorageSize(collisionLite32Enabled: Bool) -> Int {
        count * traceStride(collisionLite32Enabled: collisionLite32Enabled)
    }

    func tracePathSummary(
        directLinearEnabled: Bool,
        collisionLite32Enabled: Bool,
        inMemoryCollisionLiteEnabled: Bool,
        effectiveUseInMemoryCollisions: Bool,
        useLinear32Intermediate: Bool
    ) -> String {
        if directLinearEnabled {
            return "hdr32 direct full-frame (collision buffer elided)"
        }
        if collisionLite32Enabled {
            if inMemoryCollisionLiteEnabled {
                return "lite32 full-frame collision + gpu linear compose"
            }
            if useLinear32Intermediate {
                return "lite32 tile trace + hdr32 file intermediate"
            }
            return "lite32 tiled trace"
        }
        if effectiveUseInMemoryCollisions {
            return "collision64 full-frame"
        }
        if useLinear32Intermediate {
            return "collision64 tile trace + hdr32 file intermediate"
        }
        return "collision64 tile trace + collision file"
    }

    func inFlightBudget() -> Int {
        max(64 * 1024 * 1024, min(workingSetCap / 8, 768 * 1024 * 1024))
    }
}
