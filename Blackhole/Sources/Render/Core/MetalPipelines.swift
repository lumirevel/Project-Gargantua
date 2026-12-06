import Foundation
import Metal

struct RenderPipelines {
    let tracePipeline: MTLComputePipelineState
    let traceLitePipeline: MTLComputePipelineState
    let traceLinearPipeline: MTLComputePipelineState
    let composePipeline: MTLComputePipelineState
    let composeLinearPipeline: MTLComputePipelineState
    let composeLinearLitePipeline: MTLComputePipelineState
    let composeLinearTilePipeline: MTLComputePipelineState
    let composeLinearTileLitePipeline: MTLComputePipelineState
    let composeBHLinearPipeline: MTLComputePipelineState
    let composeBHLinearTilePipeline: MTLComputePipelineState
    let cloudHistPipeline: MTLComputePipelineState
    let cloudHistLitePipeline: MTLComputePipelineState
    let cloudHistLinearPipeline: MTLComputePipelineState
    let lumHistPipeline: MTLComputePipelineState
    let lumHistLinearPipeline: MTLComputePipelineState
    let lumHistLinearTileCloudPipeline: MTLComputePipelineState
    let solveCloudStatsPipeline: MTLComputePipelineState
    let solveExposurePipeline: MTLComputePipelineState
    let composePyrBuild0Pipeline: MTLComputePipelineState
    let composePyrDownPipeline: MTLComputePipelineState
    let composePyrUpAddPipeline: MTLComputePipelineState
    let mriAtlasSourceRefreshPipeline: MTLComputePipelineState?
    /// nil: all three trace kernels were compiled. Otherwise only this one
    /// was, and the other two trace fields alias it and must not be dispatched.
    let compiledTraceKind: TraceKernelKind?
}

/// The three geodesic trace kernels a render can dispatch (see
/// RenderExecutionPlan.activeTracePipeline). Each is a full trace
/// specialization costing ~30-60 s of cold backend compile.
enum TraceKernelKind: Equatable {
    case full     // collision payload (traceKernelName)
    case lite     // collision lite32 payload
    case linear   // direct-linear HDR
}

enum MetalPipelines {
    /// Match only the observed Apple compiler-service transport failure.  In
    /// particular, do not key a retry on numeric code 141: the renderer also
    /// owns an unrelated Blackhole-domain code 141.
    static func isCompilerServiceUnavailable(_ error: Error) -> Bool {
        var pending: [NSError] = [error as NSError]
        var visited = Set<ObjectIdentifier>()
        while let current = pending.popLast() {
            let identity = ObjectIdentifier(current)
            guard visited.insert(identity).inserted else { continue }

            let text = [
                current.domain,
                current.localizedDescription,
                current.localizedFailureReason ?? "",
                current.localizedRecoverySuggestion ?? ""
            ].joined(separator: " ").lowercased()
            if text.contains("mtlcompilerservice")
                && (text.contains("unable to reach")
                    || text.contains("reentrancy avoided")) {
                return true
            }
            if let underlying = current.userInfo[NSUnderlyingErrorKey] as? NSError {
                pending.append(underlying)
            }
            for value in current.userInfo.values {
                if let nested = value as? NSError {
                    pending.append(nested)
                } else if let nested = value as? [NSError] {
                    pending.append(contentsOf: nested)
                }
            }
        }
        return false
    }

    static func makeFunctionConstants(
        metric: Int32,
        physicsMode: UInt32,
        visibleMode: UInt32,
        traceDebugOff: UInt32,
        grmhdWeightMode: UInt32,
        visibleEmissionMode: UInt32,
        covariantGRMHDRT: UInt32,
        kerrChart: UInt32
    ) -> MTLFunctionConstantValues {
        let fc = MTLFunctionConstantValues()
        var m = metric
        var p = physicsMode
        var v = visibleMode
        var d = traceDebugOff
        var w = grmhdWeightMode
        var e = visibleEmissionMode
        var c = covariantGRMHDRT
        fc.setConstantValue(&m, type: .int, index: 0)
        fc.setConstantValue(&p, type: .uint, index: 1)
        fc.setConstantValue(&v, type: .uint, index: 2)
        fc.setConstantValue(&d, type: .uint, index: 3)
        fc.setConstantValue(&w, type: .uint, index: 4)
        fc.setConstantValue(&e, type: .uint, index: 5)
        fc.setConstantValue(&c, type: .uint, index: 6)
        var r = traceRoute
        fc.setConstantValue(&r, type: .uint, index: 7)
        var k = kerrChart
        fc.setConstantValue(&k, type: .uint, index: 8)
        return fc
    }

    /// Trace route (FC_TRACE_ROUTE), doc 21: 1 = Binet skip-ahead for the
    /// Schwarzschild thin surface (default; the kernel engages it only for the
    /// thin source with an exact plane launch), 0 = integrated route
    /// (BH_TRACE_ROUTE=integrated, the pre-doc-21 default).
    static let traceRoute: UInt32 = {
        switch ProcessInfo.processInfo.environment["BH_TRACE_ROUTE"] {
        case nil, "", "binet":
            return 1
        case "integrated":
            FileHandle.standardError.write(Data("note: trace route integrated (BH_TRACE_ROUTE)\n".utf8))
            return 0
        case let other?:
            FileHandle.standardError.write(Data("error: unknown BH_TRACE_ROUTE \(other) (use binet or integrated)\n".utf8))
            exit(2)
        }
    }()

    static func makeRenderPipelines(
        device: MTLDevice,
        library: MTLLibrary,
        traceKernelName: String,
        traceLinearKernelName: String,
        composeLinearTileKernelName: String,
        metric: Int32,
        physicsMode: UInt32,
        visibleMode: UInt32,
        traceDebugOff: UInt32,
        grmhdWeightMode: UInt32,
        visibleEmissionMode: UInt32,
        covariantGRMHDRT: UInt32,
        kerrChart: UInt32 = 0,
        scientificLinearCompose: Bool = false,
        mriPreviewEyeCompose: Bool = false,
        normalizedCollisionDiagnosticCompose: Bool = false,
        onlyTrace: TraceKernelKind? = nil,
        compileCollisionCompose: Bool = true,
        compileCollisionFinalCompose: Bool = true,
        compileBHLinearTileCompose: Bool = true,
        compileMRIAtlasSourceRefresh: Bool = false,
        archiveLibrarySHA256: String = ""
    ) throws -> RenderPipelines {
        let tracePipelines = ProcessInfo.processInfo.environment["BH_TRACE_PIPELINES"] == "1"
        let archiveCache = PipelineArchiveCache(
            device: device, librarySHA256: archiveLibrarySHA256, trace: tracePipelines
        )
        let constantsKey = "m\(metric)p\(physicsMode)v\(visibleMode)d\(traceDebugOff)"
            + "w\(grmhdWeightMode)e\(visibleEmissionMode)c\(covariantGRMHDRT)"
            + (traceRoute != 0 ? "r\(traceRoute)" : "")
            + (kerrChart != 0 ? "k\(kerrChart)" : "")
        let ksPrimaryCandidate =
            traceKernelName.hasPrefix("renderBHKSCartesianPrimaryCandidate")
        let traceLiteName: String
        if ksPrimaryCandidate {
            traceLiteName = traceKernelName.hasSuffix("Global")
                ? "renderBHKSCartesianPrimaryCandidateLiteGlobal"
                : "renderBHKSCartesianPrimaryCandidateLite"
        } else {
            traceLiteName = traceKernelName.hasSuffix("Global")
                ? "renderBHClassicLiteGlobal" : "renderBHClassicLite"
        }

        // Kernels to compile for this configuration. Disabled compose variants fall
        // back to an already-compiled pipeline below, so they are not listed here.
        // (The full collision compose kernel pulls in the entire legacy/material
        // shader surface; direct-linear HDR paths never call it, so it is only
        // compiled when the execution plan can actually reach it.)
        let collisionFinalComposeName =
            normalizedCollisionDiagnosticCompose
            ? "composeBHNormalizedDiagnostic"
            : (scientificLinearCompose
                ? "composeBHScientificLinear" : "composeBH")
        let linearFullFinalComposeName = scientificLinearCompose
            ? "composeBHLinearScientificLinear"
            : (mriPreviewEyeCompose
                ? "composeBHLinearMRIPreviewEye" : "composeBHLinear")
        let linearTileFinalComposeName = scientificLinearCompose
            ? "composeBHLinearTileScientificLinear"
            : (mriPreviewEyeCompose
                ? "composeBHLinearTileMRIPreviewEye" : "composeBHLinearTile")

        // Only one trace kernel is dispatched per render; when the caller knows
        // which (onlyTrace), compile just that one instead of all three.
        func traceName(_ kind: TraceKernelKind) -> String {
            switch kind {
            case .full: return traceKernelName
            case .lite: return traceLiteName
            case .linear: return traceLinearKernelName
            }
        }
        var names: Set<String> = [
            "composeLinearRGB", "composeLinearRGBLite",
            composeLinearTileKernelName, "composeLinearRGBTileLite",
            linearFullFinalComposeName,
            "composeCloudHistLinear", "composeLumHistLinear", "composeLumHistLinearTileCloud",
            "composeSolveCloudStats", "composeSolveExposure",
            "composePyrBuild0", "composePyrDown", "composePyrUpAdd"
        ]
        if let only = onlyTrace {
            names.insert(traceName(only))
        } else {
            names.insert(traceKernelName)
            names.insert(traceLiteName)
            names.insert(traceLinearKernelName)
        }
        if compileBHLinearTileCompose { names.insert(linearTileFinalComposeName) }
        if compileCollisionFinalCompose { names.insert(collisionFinalComposeName) }
        if compileCollisionCompose {
            names.insert("composeCloudHist")
            names.insert("composeCloudHistLite")
            names.insert("composeLumHist")
        }
        if compileMRIAtlasSourceRefresh {
            names.insert("refreshMRIAtlasSurfaceSource")
        }

        // Compile the unique kernels concurrently. Each specialization receives
        // its own immutable function-constant object. If and only if every
        // observed failure is the identified MTLCompilerService transport error,
        // discard the partial set and make one bounded serial attempt. This avoids
        // turning source, ABI, or admission errors into apparently successful
        // retries.
        let nameList = names.sorted()
        var compiled = [String: MTLComputePipelineState]()
        let lock = NSLock()
        func compileOne(_ name: String, attempt: String) throws -> MTLComputePipelineState {
            let pipelineStart = ProcessInfo.processInfo.systemUptime
            if tracePipelines {
                FileHandle.standardError.write(Data(
                    "pipeline-start \(name) attempt=\(attempt)\n".utf8
                ))
            }
            defer {
                if tracePipelines {
                    let elapsed = ProcessInfo.processInfo.systemUptime - pipelineStart
                    let elapsedText = String(format: "%.6f", elapsed)
                    FileHandle.standardError.write(Data(
                        "pipeline-done \(name) attempt=\(attempt) seconds=\(elapsedText)\n".utf8
                    ))
                }
            }
            let constants = makeFunctionConstants(
                metric: metric,
                physicsMode: physicsMode,
                visibleMode: visibleMode,
                traceDebugOff: traceDebugOff,
                grmhdWeightMode: grmhdWeightMode,
                visibleEmissionMode: visibleEmissionMode,
                covariantGRMHDRT: covariantGRMHDRT,
                kerrChart: kerrChart
            )
            let function = try library.makeFunction(
                name: name,
                constantValues: constants
            )
            if let archiveCache {
                return try archiveCache.pipeline(
                    device: device, function: function,
                    name: name, constantsKey: constantsKey
                )
            }
            return try device.makeComputePipelineState(function: function)
        }

        var concurrentErrors = [Error]()
        DispatchQueue.concurrentPerform(iterations: nameList.count) { idx in
            let name = nameList[idx]
            do {
                let pipeline = try compileOne(name, attempt: "concurrent")
                lock.lock(); compiled[name] = pipeline; lock.unlock()
            } catch {
                lock.lock(); concurrentErrors.append(error); lock.unlock()
            }
        }
        if !concurrentErrors.isEmpty {
            let retryable = concurrentErrors.allSatisfy(isCompilerServiceUnavailable)
            guard retryable else { throw concurrentErrors[0] }

            FileHandle.standardError.write(Data(
                "pipeline-retry mode=serial reason=MTLCompilerService-unavailable attempts=1\n".utf8
            ))
            compiled.removeAll(keepingCapacity: true)
            for name in nameList {
                compiled[name] = try compileOne(name, attempt: "serial-retry")
            }
        }
        func pipeline(_ name: String) -> MTLComputePipelineState {
            guard let p = compiled[name] else {
                fail("Metal pipeline \(name) missing after concurrent compile")
            }
            return p
        }

        func compiledTrace(_ kind: TraceKernelKind) -> MTLComputePipelineState {
            pipeline(traceName(onlyTrace ?? kind))
        }
        let tracePipeline = compiledTrace(.full)
        let traceLitePipeline = compiledTrace(.lite)
        let traceLinearPipeline = compiledTrace(.linear)
        let composeLinearPipeline = pipeline("composeLinearRGB")
        let composeLinearLitePipeline = pipeline("composeLinearRGBLite")
        let composeLinearTilePipeline = pipeline(composeLinearTileKernelName)
        let composeLinearTileLitePipeline = pipeline("composeLinearRGBTileLite")
        let composeBHLinearPipeline = pipeline(linearFullFinalComposeName)
        let composeBHLinearTilePipeline = compileBHLinearTileCompose
            ? pipeline(linearTileFinalComposeName) : composeBHLinearPipeline
        let cloudHistLinearPipeline = pipeline("composeCloudHistLinear")
        let lumHistLinearPipeline = pipeline("composeLumHistLinear")
        let lumHistLinearTileCloudPipeline = pipeline("composeLumHistLinearTileCloud")
        let solveCloudStatsPipeline = pipeline("composeSolveCloudStats")
        let solveExposurePipeline = pipeline("composeSolveExposure")

        let composePipeline = compileCollisionFinalCompose
            ? pipeline(collisionFinalComposeName) : composeBHLinearPipeline
        let cloudHistPipeline = compileCollisionCompose ? pipeline("composeCloudHist") : cloudHistLinearPipeline
        let cloudHistLitePipeline = compileCollisionCompose ? pipeline("composeCloudHistLite") : cloudHistLinearPipeline
        let lumHistPipeline = compileCollisionCompose ? pipeline("composeLumHist") : lumHistLinearPipeline

        return RenderPipelines(
            tracePipeline: tracePipeline,
            traceLitePipeline: traceLitePipeline,
            traceLinearPipeline: traceLinearPipeline,
            composePipeline: composePipeline,
            composeLinearPipeline: composeLinearPipeline,
            composeLinearLitePipeline: composeLinearLitePipeline,
            composeLinearTilePipeline: composeLinearTilePipeline,
            composeLinearTileLitePipeline: composeLinearTileLitePipeline,
            composeBHLinearPipeline: composeBHLinearPipeline,
            composeBHLinearTilePipeline: composeBHLinearTilePipeline,
            cloudHistPipeline: cloudHistPipeline,
            cloudHistLitePipeline: cloudHistLitePipeline,
            cloudHistLinearPipeline: cloudHistLinearPipeline,
            lumHistPipeline: lumHistPipeline,
            lumHistLinearPipeline: lumHistLinearPipeline,
            lumHistLinearTileCloudPipeline: lumHistLinearTileCloudPipeline,
            solveCloudStatsPipeline: solveCloudStatsPipeline,
            solveExposurePipeline: solveExposurePipeline,
            composePyrBuild0Pipeline: pipeline("composePyrBuild0"),
            composePyrDownPipeline: pipeline("composePyrDown"),
            composePyrUpAddPipeline: pipeline("composePyrUpAdd"),
            mriAtlasSourceRefreshPipeline: compileMRIAtlasSourceRefresh
                ? pipeline("refreshMRIAtlasSurfaceSource") : nil,
            compiledTraceKind: onlyTrace
        )
    }
}
