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
    ) throws -> (linear: MTLBuffer, params: ComposeParams, exposure: Float) {
        let start = Date()
        let ds = max(Int(params.downsample), 1)
        let width = Int(params.fullInputWidth) / ds, height = Int(params.fullInputHeight) / ds
        guard params.analysisMode == 0 else {
            fail("--look \(config.composeLook) cannot be used with an analysis view")
        }
        guard width * ds == Int(params.fullInputWidth), height * ds == Int(params.fullInputHeight) else {
            fail("--look \(config.composeLook) needs a frame size divisible by --downsample")
        }
        guard let pipeline = runtime.composeCameraExposePipeline,
              let exposed = runtime.device.makeBuffer(
                length: width * height * MemoryLayout<SIMD4<Float>>.stride, options: .storageModeShared
              ),
              let command = runtime.queue.makeCommandBuffer(),
              let encoder = command.makeComputeCommandEncoder() else {
            fail("failed to set up the physical camera input pass")
        }
        // Film look with auto exposure: read plain radiance, so that metering
        // does not depend on the exposure another solver found first.
        let metered = config.physicalCameraFilm && config.autoExposureEnabled
        var p = params
        if metered { p.exposure = 1 }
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

        let pixels = exposed.contents().bindMemory(to: SIMD4<Float>.self, capacity: width * height)
        var spec = PhysicalCameraSpec()
        var exposure = params.exposure
        if config.physicalCameraFilm {
            // The sensor clips 40x above exposure white at EI 800, as digital
            // cinema cameras do; a lower index collects more light per unit
            // of exposure, so it has less noise and less highlight latitude.
            spec.saturation = 40 * Double(config.cameraISOArg) / 800
            spec.fNumber = Double(config.cameraFNumberArg)
            // Cinema film look (doc 32): the camera meters the frame itself, so
            // the exposure does not depend on the histogram range of the route.
            // --exposure and the fixed modes keep their value.
            let p95 = metered || config.exposureModeID == 2 ? PhysicalCameraLens.litLuminance(pixels, count: width * height) ?? 1 : 1
            if metered {
                exposure = Float(3 * pow(2, config.exposureEVArg)) / p95
            }
            // What the meter says, in the settings of the manual mode (doc 33).
            let settings = String(format: "f/%g, 1/%g s, ISO %g", config.cameraFNumberArg, 1 / config.cameraShutterSecondsArg, config.cameraISOArg)
            if metered {
                let nd = log2(config.photographicExposureScale / exposure)
                print(String(format: "camera meter: this exposure is %@, ND %.2f stops", settings, nd))
                RenderEvents.shared?.reportMeteredND(Double(nd))
            } else if config.exposureModeID == 2 {
                let over = Double(log2(p95 / 3))
                print(String(format: "camera meter: %@, ND %.2f stops is %+.2f stops from the metered exposure (ND %.2f)",
                             settings, config.physicalCameraND, over, config.physicalCameraND + over))
            }
            let gain = metered ? exposure : 1, bound = SIMD4<Float>(repeating: 1e6)
            for i in 0..<(width * height) {
                let w = pixels[i].w
                pixels[i] = pointwiseMin(pixels[i] * gain, bound)
                pixels[i].w = w
            }
        }
        spec.mist = config.physicalCameraMist
        spec.noise = config.physicalCameraNoise
        let lens = PhysicalCameraLens.shared(width: width, height: height, fovDegrees: config.fovDeg, spec: spec)
        // Photon noise differs between frames and depends only on the frame's
        // source time, so a sweep frame equals the same frame rendered alone.
        lens.apply(pixels, frameSeed: config.diskFlowTimeArg.bitPattern)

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
        print(String(format: "physical camera: f/%.1f single-coated double Gauss, mist %.0f%%, noise %@, exposure %g, %dx%d in %.2fs",
                     spec.fNumber, 100 * spec.mist, spec.noise ? "on" : "off", exposure, width, height, Date().timeIntervalSince(start)))
        return (exposed, p, exposure)
    }
}
