import Foundation
import Metal

/// Runs the physical camera (docs/realism/31_physical_camera_v1.md) between
/// the exposure solve and composeBHLinear, for both full-frame linear routes.
enum RenderPhysicalCamera {
    /// Returns an output-resolution buffer of sensor-exposed linear RGB and the
    /// parameters with which composeBHLinear applies only its colour pipeline
    /// and tone curve to it. `params` must hold the solved exposure.
    static func expose(
        runtime: RenderRuntime,
        config: ResolvedRenderConfig,
        params: ComposeParams,
        linear: MTLBuffer
    ) throws -> (linear: MTLBuffer, params: ComposeParams) {
        let start = Date()
        let ds = max(Int(params.downsample), 1)
        let width = Int(params.fullInputWidth) / ds, height = Int(params.fullInputHeight) / ds
        guard params.analysisMode == 0 else {
            fail("--look hdr-rich-mist cannot be used with an analysis view")
        }
        guard width * ds == Int(params.fullInputWidth), height * ds == Int(params.fullInputHeight) else {
            fail("--look hdr-rich-mist needs a frame size divisible by --downsample")
        }
        guard let pipeline = runtime.composeCameraExposePipeline,
              let exposed = runtime.device.makeBuffer(
                length: width * height * MemoryLayout<SIMD4<Float>>.stride, options: .storageModeShared
              ),
              let command = runtime.queue.makeCommandBuffer(),
              let encoder = command.makeComputeCommandEncoder() else {
            fail("failed to set up the physical camera input pass")
        }
        var p = params
        encoder.setComputePipelineState(pipeline)
        encoder.setBytes(&p, length: MemoryLayout<ComposeParams>.stride, index: 0)
        encoder.setBuffer(linear, offset: 0, index: 1)
        encoder.setBuffer(exposed, offset: 0, index: 2)
        encoder.dispatchThreads(MTLSize(width: width, height: height, depth: 1),
                                threadsPerThreadgroup: RenderThreadgroups.twoDimensional(pipeline))
        encoder.endEncoding()
        command.commit()
        command.waitUntilCompleted()
        guard command.status == .completed else {
            throw command.error ?? NSError(domain: "Blackhole", code: 159, userInfo: [
                NSLocalizedDescriptionKey: "physical camera input pass failed",
            ])
        }

        var spec = PhysicalCameraSpec()
        spec.mist = config.physicalCameraMist
        spec.noise = config.physicalCameraNoise
        let lens = PhysicalCameraLens.shared(width: width, height: height, fovDegrees: config.fovDeg, spec: spec)
        // Photon noise differs between frames and depends only on the frame's
        // source time, so a sweep frame equals the same frame rendered alone.
        lens.apply(exposed.contents().bindMemory(to: SIMD4<Float>.self, capacity: width * height),
                   frameSeed: config.diskFlowTimeArg.bitPattern)

        p.downsample = 1
        p.tileWidth = UInt32(width); p.tileHeight = UInt32(height)
        p.fullInputWidth = UInt32(width); p.fullInputHeight = UInt32(height)
        p.outTileWidth = UInt32(width); p.outTileHeight = UInt32(height)
        p.srcOffsetX = 0; p.srcOffsetY = 0; p.outOffsetX = 0; p.outOffsetY = 0
        p.exposure = 1
        p.cameraPsfSigmaPx = 0
        p.cameraReadNoise = 0
        p.cameraShotNoise = 0
        p.cameraFlareStrength = 0
        p.cameraBloomStrength = 0
        p.cameraNoiseParams = .zero          // display-side vignette and noise
        p.cameraPhotonParams = .zero
        p.cameraDiffractionParams = .zero
        p.cameraFlags &= ~UInt32(0x00ff_0000) // depth of field
        print(String(format: "physical camera: f/%.1f single-coated double Gauss, mist %.0f%%, noise %@, %dx%d in %.2fs",
                     spec.fNumber, 100 * spec.mist, spec.noise ? "on" : "off", width, height, Date().timeIntervalSince(start)))
        return (exposed, p)
    }
}
