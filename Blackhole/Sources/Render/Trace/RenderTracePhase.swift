import Foundation
import Metal

struct RenderTracePhaseInput {
    let queue: MTLCommandQueue
    let params: PackedParams
    let observerState: ObserverStateV1
    let ksPrimaryCandidateEnabled: Bool
    let observerWorldlineEnabled: Bool
    let observerWorldlineHeader: ObserverWorldlineHeaderV1
    let observerWorldlineSampleBuffers: [MTLBuffer]
    let observerSlowLightReadbackBuffer: MTLBuffer?
    let grmhdPhysicalUnits: GRMHDPhysicalUnitsV1
    let grmhdNativeGrid: GRMHDNativeGridV1
    let width: Int
    let height: Int
    let effectiveTile: Int
    let traceTileTotal: Int
    let traceTilesX: Int
    let traceTilesY: Int
    let tg: MTLSize
    let tgLinearTile1D: MTLSize
    let traceSlots: [InFlightTraceSlot]
    let maxInFlight: Int
    let totalPixels: Int
    let totalOps: Int
    let progressStep: Int
    let useLinear32Intermediate: Bool
    let useInMemoryCollisions: Bool
    let directLinearEnabled: Bool
    let discardCollisionOutput: Bool
    let traceStride: Int
    let linearStride: Int
    let linearCloudBins: Int
    let linearLumBins: Int
    let linearLumLogMin: Float
    let linearLumLogMax: Float
    let composeExposure: Float
    let composeDitherArg: Float
    let composeInnerEdgeArg: Float
    let composeSpectralStepArg: Float
    let composeLookID: UInt32
    let spectralEncodingID: UInt32
    let composePrecisionID: UInt32
    let composeAnalysisMode: UInt32
    let composeCameraModelID: UInt32
    let cameraProfileID: UInt32
    let realismProfileID: UInt32
    let cameraSceneR: SIMD4<Float>
    let cameraSceneG: SIMD4<Float>
    let cameraSceneB: SIMD4<Float>
    let cameraDisplayR: SIMD4<Float>
    let cameraDisplayG: SIMD4<Float>
    let cameraDisplayB: SIMD4<Float>
    let cameraSensorParams: SIMD4<Float>
    let cameraNoiseParams: SIMD4<Float>
    let cameraColorParams: SIMD4<Float>
    let cameraGlareParams: SIMD4<Float>
    let cameraFlags: UInt32
    let composeCameraPsfSigmaArg: Float
    let composeCameraReadNoiseArg: Float
    let composeCameraShotNoiseArg: Float
    let composeCameraFlareStrengthArg: Float
    let backgroundModeID: UInt32
    let backgroundStarDensityArg: Float
    let backgroundStarStrengthArg: Float
    let backgroundNebulaStrengthArg: Float
    let preserveHighlightColor: UInt32
    let directLinearParamBuf: MTLBuffer?
    let directLinearTraceBuf: MTLBuffer?
    let directLinearHitCountBuf: MTLBuffer?
    let composeBaseBufForLinear: MTLBuffer?
    let collisionBuffer: MTLBuffer?
    let collisionBase: UnsafeMutableRawPointer?
    let outHandle: FileHandle?
    let linearOutHandle: FileHandle?
    let tracePipeline: MTLComputePipelineState
    let composeLinearTilePipeline: MTLComputePipelineState
    let diskAtlasTex: MTLTexture
    let diskVol0Tex: MTLTexture
    let diskVol1Tex: MTLTexture
    /// Volume path-cache sweep (docs/realism/27): trace only the tile rows
    /// [bandOriginY, bandOriginY + bandHeight) (0 = whole frame) and bind the
    /// cache.  The ledger expects the band's rays.
    var bandOriginY: Int = 0
    var bandHeight: Int = 0
    var pathCache: RenderPathCacheBindingV1? = nil
    /// Adaptive SSAA pass (docs/realism/28): binds renderBHClassicAdaptive's
    /// arguments, base records and refine list.
    var adaptive: RenderAdaptiveSSAABindingV1? = nil
    /// Finished tiles on disk, for a one-shot single-pass render.
    var journal: RenderTraceJournal? = nil
}

struct RenderTracePhaseResult {
    let hitCount: Int
    let donePixels: Int
    let nextProgressMark: Int
    let lastProgressPrint: TimeInterval
    let linearCloudHistGlobal: [UInt32]
    let linearCloudSampleCount: UInt64
    /// Per actual primary/subray terminal counts for statuses
    /// unset...adaptiveReject. This is populated for single-event, SSAA, TAA
    /// passes, and worldline shutters alike.
    let worldlineTerminalCounts: [UInt32]
    let terminalExpectedRays: UInt64
    let terminalConsistencyFailures: UInt32
    let terminalLedgerComplete: Bool
    let terminalLedgerDiagnosticExemption: String
    let terminalAccountingScope: String
}

enum RenderTracePhase {
    static func execute(_ input: RenderTracePhaseInput) throws -> RenderTracePhaseResult {
        let raysPerPixel: UInt64
        if input.observerWorldlineEnabled {
            raysPerPixel = UInt64(input.observerWorldlineHeader.header.w)
        } else if input.directLinearEnabled && input.params.rayBundleSSAA != 0 {
            raysPerPixel = 4
        } else if input.params.rayBundleSSAA != 0 {
            raysPerPixel = input.params.rayBundleJacobian != 0 ? 7 : 5
        } else {
            raysPerPixel = 1
        }
        guard input.width > 0, input.height > 0 else {
            throw NSError(
                domain: "Blackhole", code: 129,
                userInfo: [NSLocalizedDescriptionKey:
                    "traced-ray terminal expectation overflowed UInt64"]
            )
        }
        let tracedRows = input.bandHeight > 0 ? input.bandHeight : input.height
        let (pixels, pixelOverflow) = UInt64(input.width)
            .multipliedReportingOverflow(by: UInt64(tracedRows))
        let (expected, rayOverflow) = pixels.multipliedReportingOverflow(
            by: raysPerPixel
        )
        guard !pixelOverflow, !rayOverflow, expected > 0 else {
            throw NSError(
                domain: "Blackhole", code: 129,
                userInfo: [NSLocalizedDescriptionKey:
                    "traced-ray terminal expectation overflowed UInt64"]
            )
        }
        // A frame resource can be reused by TAA passes. Each pass owns an
        // independent ledger, so stale counts must never make pass N look like
        // N times as many traced rays.
        if let counters = input.directLinearHitCountBuf {
            memset(counters.contents(), 0, counters.length)
        }
        let runtime = RenderTraceRuntime(
            linearCloudBins: input.linearCloudBins,
            totalOps: input.totalOps,
            totalPixels: input.totalPixels,
            progressStep: input.progressStep,
            useLinear32Intermediate: input.useLinear32Intermediate
        )

        emitETAProgress(0, input.totalOps, "swift_trace", "task=trace tile=0/\(input.traceTileTotal)")

        let inFlightSemaphore = DispatchSemaphore(value: input.maxInFlight)
        let inFlightBackoff = TraceInFlightBackoff(maxInFlight: input.maxInFlight)
        runtime.inFlightBackoff = inFlightBackoff
        let traceDispatchGroup = DispatchGroup()
        defer {
            // No tile may still hold a permit when the withheld ones return.
            traceDispatchGroup.wait()
            inFlightBackoff.restore(inFlightSemaphore)
        }
        let ioQueue = DispatchQueue(label: "blackhole.trace.io")
        var tiles = RenderTraceTraversal.tiles(input)
        if let journal = input.journal, !journal.isEmpty {
            let pixels = journal.restore(into: runtime, tiles: tiles, cloudBins: input.linearCloudBins)
            RenderEvents.shared?.advance(by: pixels)
            let all = tiles.count
            tiles.removeAll { journal.contains($0.ordinal) }
            print("trace continues: \(all - tiles.count) of \(all) tiles were already finished")
        }
        try RenderTraceTraversal.forEachTile(
            tiles,
            input: input,
            runtime: runtime,
            inFlightSemaphore: inFlightSemaphore,
            traceDispatchGroup: traceDispatchGroup,
            ioQueue: ioQueue
        )

        traceDispatchGroup.wait()
        if let e = runtime.currentError() {
            throw e
        }
        let finalHitCount = input.directLinearEnabled
            ? runtime.finalizeHitCount(from: input.directLinearHitCountBuf)
            : runtime.hitCount
        let usesGPUCounters = input.directLinearEnabled || input.params.rayBundleSSAA != 0
        let counters = usesGPUCounters
            ? runtime.gpuTraceCounters(from: input.directLinearHitCountBuf)
            : runtime.hostTraceCounters()
        guard counters.count == ObserverWorldlineCounterLayout.count else {
            throw NSError(
                domain: "Blackhole", code: 126,
                userInfo: [NSLocalizedDescriptionKey:
                    "traced-ray terminal counter buffer is missing"]
            )
        }
        let terminalCounts = (0...Int(RayTerminalStatus.adaptiveRejectLimit.rawValue)).map {
            counters[ObserverWorldlineCounterLayout.terminalBase + $0]
        }

        let terminalTotal = terminalCounts.reduce(UInt64(0)) { $0 + UInt64($1) }
        let accepted = UInt64(terminalCounts[Int(RayTerminalStatus.diskHit.rawValue)])
            + UInt64(terminalCounts[Int(RayTerminalStatus.horizonCapture.rawValue)])
            + UInt64(terminalCounts[Int(RayTerminalStatus.outerEscape.rawValue)])
        let consistencyFailures = counters[ObserverWorldlineCounterLayout.consistencyFailureRays]
        let failures = [
            "unset": terminalCounts[Int(RayTerminalStatus.unset.rawValue)],
            "invalid": terminalCounts[Int(RayTerminalStatus.invalidState.rawValue)],
            "stepLimit": terminalCounts[Int(RayTerminalStatus.stepLimit.rawValue)],
            "adaptiveReject": terminalCounts[Int(RayTerminalStatus.adaptiveRejectLimit.rawValue)],
            input.observerWorldlineEnabled ? "scheduleInvalidPixels" : "consistencyFailures": consistencyFailures,
        ]
        let ledgerComplete = terminalTotal == expected && accepted == expected &&
            failures.values.allSatisfy({ $0 == 0 })
        let observerFlags = input.observerState.header.w
        let diagnosticExemption: String = {
            if input.composeAnalysisMode == 73 || input.composeAnalysisMode == 74 {
                return "ray-terminal-debug-only"
            }
            if (observerFlags & ObserverStateFlags.rayInitializationDiagnostic) != 0 {
                return "observer-ray-initialization-debug-only"
            }
            if (observerFlags & ObserverStateFlags.schwarzschildInvariantDiagnostic) != 0 {
                return "schwarzschild-invariant-debug-only"
            }
            return "none"
        }()
        if !ledgerComplete {
            let rendererKind = input.observerWorldlineEnabled ? "observer worldline" : "single-event"
            let failedRaySamples: String = {
                // CollisionInfo64 already carries the terminal-only Kerr
                // convergence payload.  When a one-primary-ray in-memory frame
                // fails closed, surface a few exact pixel coordinates and their
                // existing telemetry in the error itself.  This is read-only
                // diagnostics: it neither exempts the failure nor changes the
                // trace/compose result.  Other layouts (lite/direct/bundled)
                // need their own explicitly reviewed diagnostic contract.
                guard raysPerPixel == 1,
                      input.useInMemoryCollisions,
                      !input.directLinearEnabled,
                      let collisionBase = input.collisionBase else { return "" }
                let records = collisionBase.bindMemory(
                    to: CollisionInfo.self,
                    capacity: input.totalPixels
                )
                var rows: [String] = []
                rows.reserveCapacity(4)
                for index in 0..<input.totalPixels {
                    let record = records[index]
                    guard record.terminalStatus == RayTerminalStatus.invalidState.rawValue ||
                          record.terminalStatus == RayTerminalStatus.stepLimit.rawValue ||
                          record.terminalStatus == RayTerminalStatus.adaptiveRejectLimit.rawValue ||
                          record.terminalStatus == RayTerminalStatus.unset.rawValue else { continue }
                    let x = index % input.width
                    let y = index / input.width
                    if input.ksPrimaryCandidateEnabled {
                        // KSPrimaryCandidateTerminalV2 preserves the exact
                        // binary32 launch X/P in v_disk/direct_world.  Any
                        // failed terminal therefore stores only its fail-closed
                        // stage in `noise`; successful terminals use that lane
                        // for the maximum Killing-vector drift.
                        let stageRaw = record.noise
                        let stage = Int(stageRaw.rounded(.towardZero))
                        rows.append(
                            "(x=\(x),y=\(y),status=\(record.terminalStatus)," +
                            "ksStage=\(stage)," +
                            "rM=\(record.ct),maxH=\(record.T)," +
                            "initialX=\(record.v_disk)," +
                            "initialP=\(record.direct_world)," +
                            "maxKillingTensorDrift=\(record.emit_r_norm)," +
                            "maxErr=\(record.emit_phi)," +
                            "affineM=\(record.emit_z_norm))"
                        )
                        if rows.count == 4 { break }
                        continue
                    }
                    let reasonRaw = record.direct_world.x
                    let reasonCode = floor(reasonRaw)
                    let failureFraction = max(2 * (reasonRaw - reasonCode), 0)
                    let invariantDetails: String
                    if Int(reasonCode) == 18 {
                        invariantDetails =
                            "endpointSelector=\(failureFraction)," +
                            "endpointNull0=\(record.direct_world.y)," +
                            "endpointNull1=\(record.direct_world.z)," +
                            "endpointNullCap=\(record.emit_r_norm)"
                    } else {
                        invariantDetails =
                            "f=\(failureFraction)," +
                            "localNullBL=\(record.direct_world.y)," +
                            "localNullKS=\(record.direct_world.z)," +
                            "endpointNull=\(record.emit_r_norm)"
                    }
                    rows.append(
                        "(x=\(x),y=\(y),status=\(record.terminalStatus)," +
                        "reason=\(reasonCode),\(invariantDetails)," +
                        "rM=\(record.ct),theta=\(record.T)," +
                        "h=\(record.v_disk.x),err=\(record.v_disk.y)," +
                        "null=\(record.v_disk.z),rejected=\(record.v_disk.w)," +
                        "qT=\(record.direct_world.w),Q=\(record.noise)," +
                        "accepted=\(record.emit_phi))"
                    )
                    if rows.count == 4 { break }
                }
                return rows.isEmpty ? "" : ", failedRaySamples=[\(rows.joined(separator: ", "))]"
            }()
            let message = "\(rendererKind) trace failed closed: expected=\(expected), " +
                "terminalTotal=\(terminalTotal), accepted=\(accepted), " +
                "raysPerPixel=\(raysPerPixel), failures=\(failures)" + failedRaySamples
            if diagnosticExemption == "none" {
                throw NSError(
                    domain: "Blackhole", code: 127,
                    userInfo: [NSLocalizedDescriptionKey: message]
                )
            }
            FileHandle.standardError.write(Data(
                "warning: terminal-ledger diagnostic exemption=\(diagnosticExemption): \(message)\n".utf8
            ))
        }
        let accountingScope: String = {
            if input.observerWorldlineEnabled {
                return "worldline-direct-linear-every-shutter-ray-v1"
            }
            if input.directLinearEnabled && input.params.rayBundleSSAA != 0 {
                return "direct-linear-four-radiance-subrays-per-pixel-v1"
            }
            if input.params.rayBundleSSAA != 0 {
                return input.params.rayBundleJacobian != 0
                    ? "collision-bundle-center-plus-four-radiance-plus-two-differential-rays-v1"
                    : "collision-bundle-center-plus-four-radiance-rays-v1"
            }
            if input.directLinearEnabled {
                return "direct-linear-one-primary-ray-per-pixel-v1"
            }
            return "collision64-host-scan-one-primary-ray-per-pixel-v1"
        }()
        return runtime.makeResult(
            overridingHitCount: finalHitCount,
            worldlineTerminalCounts: terminalCounts,
            terminalExpectedRays: expected,
            terminalConsistencyFailures: consistencyFailures,
            terminalLedgerComplete: ledgerComplete,
            terminalLedgerDiagnosticExemption: diagnosticExemption,
            terminalAccountingScope: accountingScope
        )
    }
}
