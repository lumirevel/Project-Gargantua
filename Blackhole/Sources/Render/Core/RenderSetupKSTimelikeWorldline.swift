import Foundation
import Metal
import CryptoKit

extension RenderSetup {
    private static func ksObserverSHA256(_ data: Data) -> String {
        SHA256.hash(data: data).map {
            String(format: "%02x", $0)
        }.joined()
    }

    private static func ksObserverArray(_ value: SIMD4<Float>) -> [Double] {
        [value.x, value.y, value.z, value.w].map(Double.init)
    }

    private static func ksObserverArray(_ value: SIMD4<Double>) -> [Double] {
        [value.x, value.y, value.z, value.w]
    }

    private static func ksObserverArray(_ value: SIMD4<UInt32>) -> [UInt32] {
        [value.x, value.y, value.z, value.w]
    }

    private static func ksObserverNear(
        _ value: Float,
        _ expected: Double,
        absolute: Double,
        relative: Double = 0.0
    ) -> Bool {
        let lhs = Double(value)
        guard lhs.isFinite, expected.isFinite else { return false }
        return abs(lhs - expected) <=
            absolute + relative * max(abs(lhs), abs(expected))
    }

    private static func ksObserverNear(
        _ value: SIMD4<Float>,
        _ expected: SIMD4<Double>,
        absolute: Double,
        relative: Double = 0.0
    ) -> Bool {
        (0..<4).allSatisfy {
            ksObserverNear(
                value[$0], expected[$0],
                absolute: absolute, relative: relative
            )
        }
    }

    private static func ksObserverSampleDigest(
        _ input: ObserverWorldlineSampleKSV2
    ) -> SIMD4<UInt32> {
        var sample = input
        return withUnsafeBytes(of: &sample) { raw in
            precondition(
                raw.count ==
                    MemoryLayout<ObserverWorldlineSampleKSV2>.stride
            )
            let words = raw.baseAddress!.assumingMemoryBound(to: UInt32.self)
            var digest = SIMD4<UInt32>(
                2166136261, 2246822519, 3266489917, 668265263
            )
            for block in 0..<10 {
                let salt = UInt32(0x9e3779b9) &* UInt32(block + 1)
                var advanced = SIMD4<UInt32>.zero
                for lane in 0..<4 {
                    advanced[lane] =
                        (
                            digest[lane] ^
                            (words[4 * block + lane] ^ salt)
                        ) &* UInt32(16_777_619)
                }
                digest = SIMD4<UInt32>(
                    advanced.x ^ advanced.y,
                    advanced.y ^ advanced.z,
                    advanced.z ^ advanced.w,
                    advanced.w ^ advanced.x
                )
            }
            return digest
        }
    }

    /// Executes the fixed Cartesian ingoing Kerr--Schild observer corpus
    /// through one kernel from the exact default.metallib selected by
    /// `prepare`. It exits before trace/compose and cannot promote or bind this
    /// V2 schedule to a production observer.
    static func writeKSTimelikeObserverWorldlineReadback(
        config: ResolvedRenderConfig,
        runtime: RenderRuntime
    ) throws {
        let path = config.ksObserverWorldlineReadbackPath
        guard !path.isEmpty else { return }
        guard config.ksObserverWorldlineDiagnosticEnabled,
              let pipeline =
                runtime.ksObserverWorldlineReadbackPipeline else {
            fail(
                "KS observer readback requires the explicit diagnostic flag " +
                "and its default-metallib pipeline"
            )
        }
        let samples = config.ksObserverWorldlineSamplesV2
        let evidence = config.ksObserverWorldlineEvidenceV1
        let header = config.ksObserverWorldlineHeaderV2
        guard samples.count == 15,
              evidence.count == samples.count,
              header.header == SIMD4<UInt32>(2, 64, 0, 0),
              header.layout == SIMD4<UInt32>(15, 5, 3, 160) else {
            fail(
                "KS observer readback requires the immutable 5-spin x " +
                "3-checkpoint corpus"
            )
        }
        guard MemoryLayout<ObserverStateKSV2>.stride == 128,
              MemoryLayout<ObserverWorldlineHeaderKSV2>.stride == 64,
              MemoryLayout<ObserverWorldlineSampleKSV2>.stride == 160,
              MemoryLayout<ObserverWorldlineReadbackEventKSV2>.stride ==
                192 else {
            fail("KS observer diagnostic Swift ABI layout changed")
        }

        let reportURL = URL(fileURLWithPath: path)
        try FileManager.default.createDirectory(
            at: reportURL.deletingLastPathComponent(),
            withIntermediateDirectories: true
        )
        if FileManager.default.fileExists(atPath: reportURL.path) {
            let values = try reportURL.resourceValues(
                forKeys: [.isRegularFileKey, .isSymbolicLinkKey]
            )
            guard values.isRegularFile == true,
                  values.isSymbolicLink != true else {
                fail(
                    "KS observer diagnostic refuses a non-regular or symlink " +
                    "readback target"
                )
            }
            // A failed GPU run must not leave a stale PASS report in place.
            try FileManager.default.removeItem(at: reportURL)
        }

        let sampleBytes =
            samples.count * MemoryLayout<ObserverWorldlineSampleKSV2>.stride
        let sampleBuffer = samples.withUnsafeBytes { raw -> MTLBuffer? in
            guard let base = raw.baseAddress else { return nil }
            return runtime.device.makeBuffer(
                bytes: base,
                length: sampleBytes,
                options: .storageModeShared
            )
        }
        let outputBytes =
            samples.count *
            MemoryLayout<ObserverWorldlineReadbackEventKSV2>.stride
        guard let sampleBuffer,
              let outputBuffer = runtime.device.makeBuffer(
                length: outputBytes, options: .storageModeShared
              ) else {
            fail("failed to allocate KS observer diagnostic Metal buffers")
        }
        memset(outputBuffer.contents(), 0, outputBuffer.length)
        guard let command = runtime.queue.makeCommandBuffer(),
              let encoder = command.makeComputeCommandEncoder() else {
            fail("failed to create KS observer diagnostic Metal command")
        }
        var uploadedHeader = header
        encoder.setComputePipelineState(pipeline)
        encoder.setBytes(
            &uploadedHeader,
            length: MemoryLayout<ObserverWorldlineHeaderKSV2>.stride,
            index: 0
        )
        encoder.setBuffer(sampleBuffer, offset: 0, index: 1)
        encoder.setBuffer(outputBuffer, offset: 0, index: 2)
        encoder.dispatchThreads(
            MTLSize(width: samples.count, height: 1, depth: 1),
            threadsPerThreadgroup: MTLSize(
                width: min(
                    samples.count,
                    max(
                        1,
                        min(
                            pipeline.threadExecutionWidth,
                            pipeline.maxTotalThreadsPerThreadgroup
                        )
                    )
                ),
                height: 1,
                depth: 1
            )
        )
        encoder.endEncoding()
        command.commit()
        command.waitUntilCompleted()
        guard command.status == .completed else {
            throw command.error ?? NSError(
                domain: "Blackhole",
                code: 157,
                userInfo: [
                    NSLocalizedDescriptionKey:
                        "KS observer diagnostic Metal command failed"
                ]
            )
        }

        let pointer = outputBuffer.contents().bindMemory(
            to: ObserverWorldlineReadbackEventKSV2.self,
            capacity: samples.count
        )
        let metal = Array(
            UnsafeBufferPointer(start: pointer, count: samples.count)
        )
        var eventReports: [[String: Any]] = []
        eventReports.reserveCapacity(samples.count)
        for index in samples.indices {
            let sample = samples[index]
            let host = evidence[index]
            let gpu = metal[index]
            let expectedDigest = ksObserverSampleDigest(sample)
            guard host.spinIndex == index / 3,
                  host.checkpointIndex == index % 3,
                  gpu.header ==
                    SIMD4<UInt32>(1, 192, UInt32(index), 0),
                  gpu.eventKS == sample.observer.eventKS,
                  gpu.uKS == sample.observer.uKS,
                  gpu.rightKS == sample.observer.rightKS,
                  gpu.upKS == sample.observer.upKS,
                  gpu.backKS == sample.observer.backKS,
                  gpu.timing == sample.timing,
                  gpu.indices == sample.indices,
                  gpu.sampleDigest == expectedDigest else {
                fail(
                    "KS observer Metal readback differs from uploaded event " +
                    "\(index)"
                )
            }
            guard ksObserverNear(
                    gpu.canonicalP, host.canonicalP,
                    absolute: 8.0e-5, relative: 3.0e-5
                  ),
                  ksObserverNear(
                    gpu.invariants0.x, host.radiusM,
                    absolute: 2.0e-4
                  ),
                  ksObserverNear(
                    gpu.invariants0.y, host.twoHPlusOne,
                    absolute: 4.0e-5
                  ),
                  ksObserverNear(
                    gpu.invariants0.z, host.canonicalP.x + 1.0,
                    absolute: 4.0e-5
                  ),
                  ksObserverNear(
                    gpu.invariants0.w, host.lz,
                    absolute: 4.0e-5
                  ),
                  ksObserverNear(
                    gpu.invariants1.x, host.uNormPlusOne,
                    absolute: 4.0e-5
                  ),
                  ksObserverNear(
                    gpu.invariants1.y, host.gramMax,
                    absolute: 4.0e-5
                  ),
                  ksObserverNear(
                    gpu.invariants1.z, host.handedness,
                    absolute: 4.0e-5
                  ),
                  ksObserverNear(
                    gpu.invariants1.w, host.futureSliceGamma,
                    absolute: 8.0e-5, relative: 3.0e-5
                  ) else {
                fail(
                    "KS observer Metal invariants differ from the binary64 " +
                    "host reference at event \(index)"
                )
            }
            eventReports.append([
                "index": index,
                "spin": host.spin,
                "spinIndex": host.spinIndex,
                "checkpoint": host.checkpoint,
                "checkpointIndex": host.checkpointIndex,
                "hostBinary64": [
                    "eventKS": ksObserverArray(
                        SIMD4<Double>(
                            Double(sample.observer.eventKS.x),
                            Double(sample.observer.eventKS.y),
                            Double(sample.observer.eventKS.z),
                            Double(sample.observer.eventKS.w)
                        )
                    ),
                    "canonicalP": ksObserverArray(host.canonicalP),
                    "uKS": ksObserverArray(
                        SIMD4<Double>(
                            Double(sample.observer.uKS.x),
                            Double(sample.observer.uKS.y),
                            Double(sample.observer.uKS.z),
                            Double(sample.observer.uKS.w)
                        )
                    ),
                    "rightKS": ksObserverArray(
                        SIMD4<Double>(
                            Double(sample.observer.rightKS.x),
                            Double(sample.observer.rightKS.y),
                            Double(sample.observer.rightKS.z),
                            Double(sample.observer.rightKS.w)
                        )
                    ),
                    "upKS": ksObserverArray(
                        SIMD4<Double>(
                            Double(sample.observer.upKS.x),
                            Double(sample.observer.upKS.y),
                            Double(sample.observer.upKS.z),
                            Double(sample.observer.upKS.w)
                        )
                    ),
                    "backKS": ksObserverArray(
                        SIMD4<Double>(
                            Double(sample.observer.backKS.x),
                            Double(sample.observer.backKS.y),
                            Double(sample.observer.backKS.z),
                            Double(sample.observer.backKS.w)
                        )
                    ),
                    "tauM": host.tauM,
                    "radiusM": host.radiusM,
                    "twoHPlusOne": host.twoHPlusOne,
                    "lz": host.lz,
                    "carterQ": host.carterQ,
                    "uNormPlusOne": host.uNormPlusOne,
                    "gramMax": host.gramMax,
                    "handedness": host.handedness,
                    "futureSliceGamma": host.futureSliceGamma,
                    "acceptedSteps": host.acceptedSteps,
                    "rejectedSteps": host.rejectedSteps,
                ],
                "packedUpload": [
                    "eventKS": ksObserverArray(sample.observer.eventKS),
                    "uKS": ksObserverArray(sample.observer.uKS),
                    "rightKS": ksObserverArray(sample.observer.rightKS),
                    "upKS": ksObserverArray(sample.observer.upKS),
                    "backKS": ksObserverArray(sample.observer.backKS),
                    "timing": ksObserverArray(sample.timing),
                    "indices": ksObserverArray(sample.indices),
                    "sampleDigest": ksObserverArray(expectedDigest),
                ],
                "metal": [
                    "eventKS": ksObserverArray(gpu.eventKS),
                    "canonicalP": ksObserverArray(gpu.canonicalP),
                    "uKS": ksObserverArray(gpu.uKS),
                    "rightKS": ksObserverArray(gpu.rightKS),
                    "upKS": ksObserverArray(gpu.upKS),
                    "backKS": ksObserverArray(gpu.backKS),
                    "invariants0": ksObserverArray(gpu.invariants0),
                    "invariants1": ksObserverArray(gpu.invariants1),
                    "timing": ksObserverArray(gpu.timing),
                    "indices": ksObserverArray(gpu.indices),
                    "sampleDigest": ksObserverArray(gpu.sampleDigest),
                    "status": gpu.header.w,
                ],
            ])
        }

        var scheduleHasher = SHA256()
        samples.withUnsafeBytes {
            scheduleHasher.update(bufferPointer: $0)
        }
        let scheduleSHA256 = scheduleHasher.finalize().map {
            String(format: "%02x", $0)
        }.joined()
        let report: [String: Any] = [
            "schema": "ksObserverWorldlineMetalReadbackV1",
            "status": "PASS-SCOPED",
            "contract": "KS-OBS-WL-1c-METAL",
            "coordinateSystem":
                "Cartesian ingoing Kerr-Schild, signature -+++, G=c=M=1",
            "kernel": "readObserverWorldlineKSV2",
            "fixedCorpus": [
                "spins": [-0.998, -0.9, 0.0, 0.9, 0.998],
                "checkpoints": [
                    "initial-r=8M", "outer-horizon", "inside-rplus-0.1M",
                ],
                "eventCount": samples.count,
            ],
            "abi": [
                "ObserverStateKSV2Bytes": 128,
                "ObserverWorldlineHeaderKSV2Bytes": 64,
                "ObserverWorldlineSampleKSV2Bytes": 160,
                "ObserverWorldlineReadbackEventKSV2Bytes": 192,
                "hostAndMetalLayoutChecks": true,
            ],
            "header": [
                "header": ksObserverArray(header.header),
                "layout": ksObserverArray(header.layout),
                "properTime": ksObserverArray(header.properTime),
                "diagnostics": ksObserverArray(header.diagnostics),
            ],
            "hostIntegrator": [
                "precision": "binary64",
                "scheme": "coupled-Dormand-Prince-5(4)",
                "attitudeTransport": "parallel-no-reorthonormalization",
                "acceptedSteps":
                    config.ksObserverWorldlineAcceptedSteps,
                "rejectedSteps":
                    config.ksObserverWorldlineRejectedSteps,
                "maxHamiltonianDrift":
                    config.ksObserverWorldlineMaxHamiltonianDrift,
                "maxGramDrift":
                    config.ksObserverWorldlineMaxGramDrift,
                "maxOrientationDrift":
                    config.ksObserverWorldlineMaxOrientationDrift,
            ],
            "rendererProductPair": [
                "policy": runtime.productPairPolicy,
                "manifestSHA256": runtime.productPairManifestSHA256,
                "sourceFileCount": runtime.rendererSourceFileCount,
                "sourceAggregateSHA256":
                    runtime.rendererSourceAggregateSHA256,
                "metalLibraryLoadPolicy":
                    runtime.metalLibraryLoadPolicy,
                "metalLibraryPath": runtime.metalLibraryPath,
                "metalLibrarySHA256":
                    runtime.metalLibrarySHA256,
            ],
            "scheduleSHA256": scheduleSHA256,
            "events": eventReports,
            "claimBoundary": [
                "diagnosticOnly": true,
                "traceBinding": "none",
                "defaultRayLaunchChanged": false,
                "visibleRenderExecuted": false,
                "productionCutover": false,
                "scientificPromotion": false,
                "absoluteFluxClaimAllowed": false,
                "externalComparatorPassed": false,
            ],
            "remainingBlockers": [
                "V2 is not bound to the production camera or trace ABI",
                "null-ray launch from the transported tetrad remains separately validated",
                "independent external-code worldline equality is not established by this Metal readback",
            ],
        ]
        let reportData = try JSONSerialization.data(
            withJSONObject: report,
            options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        )
        guard !reportData.isEmpty,
              ksObserverSHA256(reportData).count == 64 else {
            fail("failed to serialize KS observer diagnostic evidence")
        }
        try reportData.write(to: reportURL, options: .atomic)
    }
}
