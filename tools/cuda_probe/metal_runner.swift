// Metal side of the CUDA probe: dispatch traceKerrReferenceCorpusV2 from a
// Release default.metallib built with BH_ENABLE_KERR_REFERENCE_KERNEL=1, in
// batches (one command buffer each, to stay well under the macOS GPU
// watchdog), and report GPU time from the command buffers.
//
// xcrun swiftc -O -framework Metal metal_runner.swift -o metal_runner
// usage: metal_runner METALLIB PARAMS INPUTS OUTPUTS [repeat] [batch]
import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

let args = CommandLine.arguments
guard args.count >= 5 else { die("usage: metal_runner METALLIB PARAMS INPUTS OUTPUTS [repeat] [batch]") }
let repeatCount = args.count > 5 ? Int(args[5]) ?? 3 : 3
let batch = args.count > 6 ? Int(args[6]) ?? 16384 : 16384
guard let device = MTLCreateSystemDefaultDevice() else { die("Metal unavailable") }

do {
    let library = try device.makeLibrary(URL: URL(fileURLWithPath: args[1]))
    let constants = MTLFunctionConstantValues()
    var metric: Int32 = 1
    var zero: UInt32 = 0
    constants.setConstantValue(&metric, type: .int, index: 0)
    for index in 1...6 { constants.setConstantValue(&zero, type: .uint, index: index) }
    let function = try library.makeFunction(name: "traceKerrReferenceCorpusV2", constantValues: constants)
    let pipeline = try device.makeComputePipelineState(function: function)
    let params = try Data(contentsOf: URL(fileURLWithPath: args[2]))
    let inputs = try Data(contentsOf: URL(fileURLWithPath: args[3]))
    guard params.count == 768 else { die("PackedParams byte count \(params.count) != 768") }
    guard inputs.count > 0, inputs.count % 96 == 0 else { die("input size not a multiple of 96") }
    let count = inputs.count / 96
    guard let paramsBuffer = device.makeBuffer(bytes: [UInt8](params), length: params.count),
          let inputBuffer = device.makeBuffer(bytes: [UInt8](inputs), length: inputs.count),
          let outputBuffer = device.makeBuffer(length: count * 176, options: .storageModeShared),
          let queue = device.makeCommandQueue() else { die("Metal allocation failed") }
    print("device: \(device.name), threadgroup \(min(64, pipeline.maxTotalThreadsPerThreadgroup))")

    func pass() -> Double {
        memset(outputBuffer.contents(), 0, count * 176)
        var gpu = 0.0
        var start = 0
        while start < count {
            let n = min(batch, count - start)
            guard let command = queue.makeCommandBuffer(),
                  let encoder = command.makeComputeCommandEncoder() else { die("encode failed") }
            encoder.setComputePipelineState(pipeline)
            encoder.setBuffer(paramsBuffer, offset: 0, index: 0)
            encoder.setBuffer(inputBuffer, offset: start * 96, index: 1)
            encoder.setBuffer(outputBuffer, offset: start * 176, index: 2)
            let tg = min(64, pipeline.maxTotalThreadsPerThreadgroup)
            encoder.dispatchThreads(MTLSize(width: n, height: 1, depth: 1),
                                    threadsPerThreadgroup: MTLSize(width: tg, height: 1, depth: 1))
            encoder.endEncoding()
            command.commit()
            command.waitUntilCompleted()
            guard command.status == .completed else {
                die("Metal command failed: \(String(describing: command.error))")
            }
            gpu += command.gpuEndTime - command.gpuStartTime
            start += n
        }
        return gpu
    }

    _ = pass()  // warm-up
    var best = Double.infinity
    for r in 0..<repeatCount {
        let t = pass()
        print(String(format: "run %d: %.3f ms (GPU time, batches of %d)", r, t * 1e3, batch))
        best = min(best, t)
    }
    let output = Data(bytes: outputBuffer.contents(), count: count * 176)
    try output.write(to: URL(fileURLWithPath: args[4]))
    var steps: UInt64 = 0
    output.withUnsafeBytes { raw in
        for i in 0..<count {
            let base = i * 176 + 128  // counts: accepted, rejected
            steps += UInt64(raw.load(fromByteOffset: base, as: UInt32.self))
            steps += UInt64(raw.load(fromByteOffset: base + 4, as: UInt32.self))
        }
    }
    print(String(format: "rays %d, best %.3f ms, %.2f Mrays/s, %.1f M steps/s",
                 count, best * 1e3, Double(count) / best / 1e6, Double(steps) / best / 1e6))
} catch {
    die("runner failed: \(error)")
}
