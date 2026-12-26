import Foundation
import Metal

/// Per-frame mri-eddy mode table (docs/realism/26_mri_eddy_mode_table_v1.md).
///
/// The KS volume march (`mri-eddy-volume-v1`) evaluates the mri-eddy field at
/// every sample; its per-mode constants (three hashes, exp, pow, cos / sin per
/// mode) depend only on (band, layer, generation, mode).  This texture holds
/// them for the generations of one frame, filled on the GPU by
/// `mriEddyModeTableV1` with the field's own expressions, so the field reads
/// the same binary32 values.  Samples outside the table compute them directly.
///
/// The table rides the disk-atlas slot (texture 0), which this route does not
/// otherwise use; its last row is a header (magic, frame time, generations,
/// physics version, spin, m_outer) that every ray checks, failing closed
/// (noise 36) on a mismatch, so a stale table cannot change the field.
/// `BH_MRI_EDDY_MODE_TABLE=0` turns it off (the field is computed directly).
final class MriEddyModeTableV1 {
    static let width = 48
    static let height = 2049

    let texture: MTLTexture
    private let pipeline: MTLComputePipelineState
    private var filledKey: [UInt32]?

    private init(texture: MTLTexture, pipeline: MTLComputePipelineState) {
        self.texture = texture
        self.pipeline = pipeline
    }

    /// The KS volume route with the mri-eddy field and the atlas slot free.
    static func applies(to params: PackedParams) -> Bool {
        params.metric == 1 &&
            params.pcdSourceC.z > 0 &&
            params.pcdSourceB.y == 0 &&   // --disk-box-light uses the slot and no waves
            params.mriEddyPhysicsVersion != 3 &&
            params.diskAtlasWidth <= 1 &&
            params.diskAtlasHeight <= 1
    }

    static func make(
        device: MTLDevice,
        library: MTLLibrary,
        params: PackedParams
    ) throws -> MriEddyModeTableV1? {
        guard applies(to: params) else { return nil }
        if ProcessInfo.processInfo.environment["BH_MRI_EDDY_MODE_TABLE"] == "0" {
            print("[swift] mri-eddy mode table: off (BH_MRI_EDDY_MODE_TABLE=0)")
            return nil
        }
        let desc = MTLTextureDescriptor.texture2DDescriptor(
            pixelFormat: .rgba32Float, width: width, height: height, mipmapped: false
        )
        desc.usage = [.shaderRead, .shaderWrite]
        desc.storageMode = .private
        guard let texture = device.makeTexture(descriptor: desc) else {
            fail("failed to create the mri-eddy mode table texture")
        }
        texture.label = "mriEddyModeTable"
        guard let function = library.makeFunction(name: "mriEddyModeTableV1") else {
            fail("failed to load mriEddyModeTableV1 from the selected default.metallib")
        }
        let pipeline = try device.makeComputePipelineState(function: function)
        print("[swift] mri-eddy mode table: on (\(width)x\(height) rgba32f, atlas slot)")
        return MriEddyModeTableV1(texture: texture, pipeline: pipeline)
    }

    /// Encodes a refill on `queue` when the frame's inputs changed.  With
    /// `confirm` (final renders) it waits, and fills again if macOS discarded
    /// the work.  Without (warm preview) no CPU wait: the trace command buffers on the same queue run after it, and a
    /// failed fill leaves a header that fails every ray closed.
    func refresh(params: PackedParams, queue: MTLCommandQueue, confirm: Bool = false) throws {
        let key: [UInt32] = [
            params.diskFlowTime.bitPattern, params.spin.bitPattern,
            UInt32(bitPattern: params.metric), params.mriEddyPhysicsVersion
        ]
        if key == filledKey { return }
        func encode(_ cmd: MTLCommandBuffer) {
            guard let enc = cmd.makeComputeCommandEncoder() else {
                fail("failed to encode the mri-eddy mode table refill")
            }
            cmd.label = "mriEddyModeTable"
            var p = params
            enc.setComputePipelineState(pipeline)
            enc.setBytes(&p, length: MemoryLayout<PackedParams>.stride, index: 0)
            enc.setTexture(texture, index: 0)
            enc.dispatchThreads(
                MTLSize(width: Self.width, height: Self.height, depth: 1),
                threadsPerThreadgroup: MTLSize(width: 16, height: 16, depth: 1)
            )
            enc.endEncoding()
        }
        if confirm {
            try RenderGPURecovery.run(queue, "mode-table", encode: encode)
        } else {
            guard let cmd = queue.makeCommandBuffer() else {
                fail("failed to encode the mri-eddy mode table refill")
            }
            encode(cmd)
            cmd.addCompletedHandler { done in
                if let error = done.error {
                    print("[swift] error: mri-eddy mode table refill failed: \(error.localizedDescription)")
                }
            }
            cmd.commit()
        }
        filledKey = key
    }
}
