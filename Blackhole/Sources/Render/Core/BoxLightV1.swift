import CryptoKit
import Foundation
import Metal

/// EXPERIMENTAL `--disk-box-light FILE`: ln F_eff of the light leaving a
/// radiation-pressure shearing box, for several surfaces, view heights and
/// directions.  Little-endian: "BHBOXL1\0", 5 Int32 (surfaces, heights,
/// directions, ny, nx), Float32 heights (deg), 3 Float32 per surface (dx, dy
/// in H, shear shift in cells), Float32 [surface][height][y][x][direction].
/// The texture layout is in Metal/Trace/KerrSchild/ks_box_light.metalh.
struct BoxLightV1 {
    static let width = 2048, height = 334
    /// Rows of each radius table (width nodes per row).
    static let tableRows = 16
    static let magic: Float = 20_261_227
    static let surfaces = 16, heights = 5, directions = 8, ny = 64, nx = 32
    static let heightDegrees: [Float] = [6, 12, 22, 42, 90]

    struct LoadError: LocalizedError {
        let errorDescription: String?
    }

    let geometry: [Float]
    let light: [Float]
    let sha256: String
    /// 1 = the box pattern, 2 = with waves above 6.4 H at measured strength,
    /// 3 = also waves of 22 to 90 H, assumed as strong.
    let mode: Double
    /// Disk-wide ring waves: size of the swing in ln T (0 = off), and which
    /// set of random phases.
    var ringWaves = 0.0
    var ringSeed = 0
    /// Strength of the pattern at 80 M over that at 10 M, by height of view:
    /// boxes o8hf (orbits 7.5-10) and s8long (5-8.5), middle half of the box.
    static let outerGain: [Double] = [1.91, 1.74, 1.51, 1.33, 1.14]
    var outerStrength = false

    static func load(path: String, largeWaves: Int) throws -> BoxLightV1 {
        func bad(_ why: String) -> LoadError { LoadError(errorDescription: "--disk-box-light \(path): \(why)") }
        guard let data = FileManager.default.contents(atPath: (path as NSString).expandingTildeInPath) else {
            throw bad("cannot read the file")
        }
        let nGeo = heights + 3 * surfaces
        let nLight = surfaces * heights * ny * nx * directions
        guard data.count == 28 + 4 * (nGeo + nLight), data.prefix(8) == Data("BHBOXL1\0".utf8) else {
            throw bad("not a box light file of the supported size")
        }
        let dims = (0..<5).map { i in data.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 8 + 4 * i, as: Int32.self) } }
        guard dims == [surfaces, heights, directions, ny, nx].map(Int32.init) else { throw bad("unexpected dimensions \(dims)") }
        var values = [Float](repeating: 0, count: nGeo + nLight)
        values.withUnsafeMutableBytes { _ = data.copyBytes(to: $0, from: 28..<data.count) }
        guard values.allSatisfy(\.isFinite), Array(values[0..<heights]) == heightDegrees else { throw bad("bad values") }
        let geometry = Array(values[heights..<nGeo])
        for e in 0..<surfaces where !(geometry[3 * e] > 0 && geometry[3 * e + 1] > 0) { throw bad("bad cell size") }
        return BoxLightV1(geometry: geometry, light: Array(values[nGeo...]),
                          sha256: SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined(),
                          mode: Double(1 + largeWaves))
    }

    /// Mip levels, their variances, and the radius <-> distance-in-H tables.
    func makeTexture(device: MTLDevice, config: ResolvedRenderConfig, params: PackedParams) throws -> MTLTexture {
        var texels = [SIMD4<Float>](repeating: .zero, count: Self.width * Self.height)
        var variance = [Double](repeating: 0, count: Self.heights * 4)
        for e in 0..<Self.surfaces {
            for inc in 0..<Self.heights {
                var ny = Self.ny, nx = Self.nx, row0 = 60 * inc
                let start = ((e * Self.heights + inc) * Self.ny * Self.nx) * Self.directions
                var level = Array(light[start..<start + Self.ny * Self.nx * Self.directions])
                for l in 0..<4 {
                    var sum = 0.0
                    for y in 0..<ny {
                        for x in 0..<nx {
                            let i = (y * nx + x) * Self.directions
                            let at = (row0 + x) * Self.width + 128 * e + y
                            texels[at] = SIMD4(level[i], level[i + 1], level[i + 2], level[i + 3])
                            texels[at + 64] = SIMD4(level[i + 4], level[i + 5], level[i + 6], level[i + 7])
                            for d in 0..<Self.directions { sum += Double(level[i + d]) * Double(level[i + d]) }
                        }
                    }
                    variance[inc * 4 + l] += sum / Double(ny * nx * Self.directions * Self.surfaces)
                    row0 += nx
                    var next = [Float](repeating: 0, count: level.count / 4)
                    for y in 0..<ny / 2 {
                        for x in 0..<nx / 2 {
                            for d in 0..<Self.directions {
                                var s: Float = 0
                                for (dy, dx) in [(0, 0), (0, 1), (1, 0), (1, 1)] {
                                    s += level[((2 * y + dy) * nx + 2 * x + dx) * Self.directions + d]
                                }
                                next[(y * nx / 2 + x) * Self.directions + d] = 0.25 * s
                            }
                        }
                    }
                    level = next
                    ny /= 2
                    nx /= 2
                }
            }
        }
        for i in 0..<variance.count { texels[301 * Self.width + i].x = Float(variance[i]) }

        // H(r) of the volume layer (ks_medium_sample.metalh, physics v2).
        let rIn = max(config.diskInnerRadiusCompose / (max(config.rsD, 1e-30) * 0.5), 1.0)
        let a = Double(params.spin)
        let hScale = 1.5 * max(Double(params.diskMdotEdd), 0) / max(Double(params.diskRadiativeEfficiency), 0.03)
        func scaleHeight(_ r: Double) -> Double {
            let f = max(1 - (rIn / r).squareRoot(), 0)
            let newton = 3.0 / (8.0 * Double.pi) * pow(r, -3) * f
            let rel = newton > 0 ? diskPageThorneFluxShape(rM: r, rInM: rIn, spin: a) / newton : 0
            let x = pow(r, 1.5), om = x + a
            let vert = 1 - 4 * a / x + 3 * a * a / (r * r)
            let ratio = rel > 0 && vert > 0 ? rel * om * om / (r * r * r * vert) : 0
            return r * min(max(hScale * f / r * ratio, 0.005), 0.3)
        }
        let n = Self.width, nodes = n * Self.tableRows, sub = 4, fine = sub * (nodes - 1) + 1
        let ln0 = log(rIn * 1.0005), ln1 = log(2000.0)
        let radii = (0..<fine).map { exp(ln0 + (ln1 - ln0) * Double($0) / Double(fine - 1)) }
        let hs = radii.map(scaleHeight)
        var dist = [Double](repeating: 0, count: fine)
        for i in 1..<fine { dist[i] = dist[i - 1] + (radii[i] - radii[i - 1]) * 0.5 * (1 / hs[i] + 1 / hs[i - 1]) }
        guard let total = dist.last, total.isFinite, total > 1 else {
            throw LoadError(errorDescription: "--disk-box-light: no scale height for this disk")
        }
        var j = 0
        for i in 0..<nodes {
            texels[302 * n + i] = SIMD4(Float(dist[sub * i]), Float(hs[sub * i]), 0, 0)
            let want = total * Double(i) / Double(nodes - 1)
            while j < fine - 2 && dist[j + 1] < want { j += 1 }
            let f = min(max((want - dist[j]) / (dist[j + 1] - dist[j]), 0), 1)
            texels[(302 + Self.tableRows) * n + i] = SIMD4(Float(radii[j] + f * (radii[j + 1] - radii[j])), Float(hs[j] + f * (hs[j + 1] - hs[j])), 0, 0)
        }
        texels[300 * n] = SIMD4(Self.magic, Float(Self.surfaces), Float(ln0), Float(ln1))
        texels[300 * n + 1] = SIMD4(params.spin, params.diskMdotEdd, params.diskRadiativeEfficiency, Float(total))
        for e in 0..<Self.surfaces {
            texels[300 * n + 2 + e] = SIMD4(geometry[3 * e], geometry[3 * e + 1], geometry[3 * e + 2], 0)
        }
        if ringWaves > 0 {
            // Three waves around 0.5 dex in radius; together the sd of one
            // sine of this size.  Phases are random numbers, no meaning.
            for (k, dex) in [0.40, 0.50, 0.65].enumerated() {
                var h = UInt64(3 * ringSeed + k + 1) &* 0x9E37_79B9_7F4A_7C15   // SplitMix64
                h = (h ^ (h >> 30)) &* 0xBF58_476D_1CE4_E5B9
                h = (h ^ (h >> 27)) &* 0x94D0_49BB_1331_11EB
                let u = Double((h ^ (h >> 31)) >> 11) / Double(UInt64(1) << 53)
                texels[300 * n + 2 + Self.surfaces + k] = SIMD4(Float(2 * Double.pi / (dex * log(10))), Float(2 * Double.pi * u),
                                                               Float(ringWaves / 3.0.squareRoot()), 0)
            }
            print("[swift] disk ring waves: temperature +-\(ringWaves), phases \(ringSeed)")
        }
        if outerStrength {
            for (k, g) in Self.outerGain.enumerated() { texels[300 * n + 5 + Self.surfaces + k].x = Float(log(g)) }
            print("[swift] disk box light: strength grows from 10 M to 80 M")
        }
        print("[swift] disk box light: on (\(Self.surfaces) surfaces, large waves \(mode == 1 ? "off" : mode == 2 ? "measured strength" : "measured strength, assumed above 25 H"), sha256 \(sha256.prefix(12)))")
        let bytes = texels.withUnsafeBytes { Data($0) }
        return makeFloat4Texture2D(device: device, width: Self.width, height: Self.height, data: bytes, label: "diskBoxLight")
    }
}
