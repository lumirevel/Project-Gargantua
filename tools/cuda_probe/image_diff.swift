// Pixel statistics between two PNGs of the same size (8-bit RGBA).
// xcrun swiftc -O image_diff.swift -o image_diff
// usage: image_diff A.png B.png [DIFF_OUT.png]
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

func load(_ path: String) -> (Int, Int, [UInt8]) {
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
        FileHandle.standardError.write(Data("cannot read \(path)\n".utf8)); exit(2)
    }
    let w = img.width, h = img.height
    var px = [UInt8](repeating: 0, count: w * h * 4)
    let ctx = CGContext(data: &px, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                        space: CGColorSpace(name: CGColorSpace.sRGB)!,
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    ctx.draw(img, in: CGRect(x: 0, y: 0, width: w, height: h))
    return (w, h, px)
}

let args = CommandLine.arguments
guard args.count >= 3 else { print("usage: image_diff A.png B.png [DIFF.png]"); exit(2) }
let (wa, ha, a) = load(args[1])
let (wb, hb, b) = load(args[2])
guard wa == wb, ha == hb else { print("size mismatch \(wa)x\(ha) vs \(wb)x\(hb)"); exit(1) }
var hist = [Int](repeating: 0, count: 256)
var sumAbs = 0.0
var diff = [UInt8](repeating: 255, count: wa * ha * 4)
for i in 0..<(wa * ha) {
    var m = 0
    for c in 0..<3 {
        let d = abs(Int(a[i * 4 + c]) - Int(b[i * 4 + c]))
        m = max(m, d)
        sumAbs += Double(d)
    }
    hist[m] += 1
    let v = UInt8(255 - min(255, m * 16))
    diff[i * 4] = 255; diff[i * 4 + 1] = v; diff[i * 4 + 2] = v
}
let n = wa * ha
let maxDiff = hist.lastIndex { $0 > 0 } ?? 0
print("\(wa)x\(ha): identical pixels \(hist[0]) (\(String(format: "%.2f", 100.0 * Double(hist[0]) / Double(n)))%), " +
      "max channel diff \(maxDiff), mean abs diff \(String(format: "%.4f", sumAbs / Double(n * 3)))")
var line = "pixels by max channel diff:"
if maxDiff > 0 {
    for d in 1...maxDiff where hist[d] > 0 && (d <= 4 || d == maxDiff) { line += " \(d):\(hist[d])" }
}
let over4 = hist[5...].reduce(0, +)
print(line + (over4 > 0 ? "  (>4: \(over4))" : ""))
if args.count > 3 {
    let ctx = CGContext(data: &diff, width: wa, height: ha, bitsPerComponent: 8, bytesPerRow: wa * 4,
                        space: CGColorSpace(name: CGColorSpace.sRGB)!,
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    let dest = CGImageDestinationCreateWithURL(URL(fileURLWithPath: args[3]) as CFURL,
                                               UTType.png.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(dest, ctx.makeImage()!, nil)
    CGImageDestinationFinalize(dest)
}
