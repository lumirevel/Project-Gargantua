// Drives the renderer's own event code (RenderEvents.swift) without a render.
import Foundation

let mode = CommandLine.arguments[1]
guard let events = RenderEvents.shared else {
    print("no events")
    exit(0)
}
if mode == "flood" {  // nobody reads: every write past the pipe's size is dropped
    events.beginRun(first: 0, total: 20_000)
    events.beginBatch(first: 0, last: 19_999)
    for i in 0..<20_000 { events.frameCompleted(i, path: "f.png") }
    print("rendered")
    exit(0)
}
events.beginRun(first: 24, total: 4)
events.conditions(["spin": RenderEvents.number(Double(Float(0.9))), "solarMasses": RenderEvents.number(4e10),
                   "look": "cinema-film", "cameraUsed": true, "iso": RenderEvents.number(.nan)])
for first in [24, 26] {
    events.beginBatch(first: first, last: first + 1)
    events.beginPhase(.trace, total: 40_000)
    // Completion handlers of several command buffers at once.
    DispatchQueue.concurrentPerform(iterations: 400) { _ in
        events.advance(by: 100)
        usleep(5_000)
    }
    if first == 26 {
        events.gpuRetry(attempt: 1, message: String(repeating: "\"오류\"\n", count: 100))
    }
    events.beginPhase(.refine, total: first == 24 ? 0 : 10)  // nothing to refine in the first batch
    events.advance(by: 15)
    events.beginPhase(.compose, total: 2)
    for frame in first...(first + 1) { events.frameCompleted(frame, path: "/some/where/f0\(frame).png") }
    events.endBatch()
}
