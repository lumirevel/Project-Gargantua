import Accelerate
import Foundation

/// Physical camera for the presentation path (docs/realism/
/// 31_physical_camera_v1.md): lens and sensor acting on exposed scene-linear
/// RGB at output resolution, before the tone curve. Interpreter only; it never
/// touches the traced radiance.
///
///   sensor = noise( cos4 * [ (1 - G) * ((1 - v) * K * L + v * mean(L)) + ghosts(L) ] )
///
/// K: on-axis aberration spot * [aperture diffraction + dust + surface
/// scatter + mist filter]; ghosts: two-reflection images of the traced lens
/// (total weight G); v: diffuse barrel veil.
/// Self-contained (Foundation + Accelerate) so it can be compiled and compared
/// with the reference on the CPU alone.
struct PhysicalCameraSpec: Equatable {
    enum Coating: Equatable { case multi, single, bare }
    var fNumber = 2.0
    var coating = Coating.single
    var dust = 0.003            // light fraction scattered by dust on the front element
    var polish = 0.003          // light fraction scattered by surface roughness (ABg)
    var veil = 0.004            // light fraction spread evenly by the barrel
    var mist = 0.10             // light fraction scattered by the diffusion filter
    var mistDiameter = 25e-6    // median particle diameter, m
    var pixelBlur = 0.36        // sensor stack blur, sigma in output pixels
    var blades = 7
    var rotation = 0.77
    var fan = 6.0 * Double.pi / 180    // blade edge spread
    var sensorWidth = 24.9e-3
    var noise = true
    var pixelPitch = 8.25e-6    // photosite of the declared sensor
    var fullWell = 33000.0      // electrons per photosite
    var saturation = 4.0        // exposed value at full well
    var readNoise = 4.5         // electrons per photosite
    var prnu = 0.005
}

/// Double-Gauss 50 mm prescription: paraxial two-reflection ghosts and traced
/// on-axis aberration.
enum DoubleGaussLens {
    struct Surface { let r, t, n, a: Double }   // radius (0 = stop), thickness, index after, semi-aperture; mm
    static let s: [Surface] = [
        .init(r: 29.475, t: 3.76, n: 1.67, a: 12.6), .init(r: 84.83, t: 0.12, n: 1, a: 12.6),
        .init(r: 19.275, t: 4.025, n: 1.67, a: 11.5), .init(r: 40.77, t: 3.275, n: 1.699, a: 11.5),
        .init(r: 12.75, t: 5.705, n: 1, a: 9), .init(r: 0, t: 4.5, n: 1, a: 8.55),
        .init(r: -14.495, t: 1.18, n: 1.603, a: 8.5), .init(r: 40.77, t: 6.065, n: 1.658, a: 10),
        .init(r: -20.385, t: 0.19, n: 1, a: 10), .init(r: 437.065, t: 3.22, n: 1.717, a: 10),
        .init(r: -39.73, t: 0, n: 1, a: 10),
    ]
    static let stop = 5
    typealias M = (a: Double, b: Double, c: Double, d: Double)
    static func mul(_ p: M, _ q: M) -> M {
        (p.a * q.a + p.b * q.c, p.a * q.b + p.b * q.d, p.c * q.a + p.d * q.c, p.c * q.b + p.d * q.d)
    }
    static func gap(_ t: Double) -> M { (1, t, 0, 1) }
    static func refract(_ r: Double, _ n1: Double, _ n2: Double) -> M { (1, 0, r != 0 ? (n1 - n2) / (n2 * r) : 0, n1 / n2) }
    static func reflect(_ r: Double) -> M { (1, 0, r != 0 ? 2 / r : 0, 1) }
    static func before(_ k: Int) -> Double { k == 0 ? 1 : s[k - 1].n }
    /// Ray matrix from just before surface i to just before surface j.
    static func forward(_ i: Int, _ j: Int, _ m0: M) -> M {
        var m = m0
        for k in i..<j { m = mul(gap(s[k].t), mul(refract(s[k].r, before(k), s[k].n), m)) }
        return m
    }
    static let system: M = {
        let l = s.count - 1
        return mul(refract(s[l].r, before(l), 1), forward(0, l, (1, 0, 0, 1)))
    }()
    static let efl = -1 / system.c
    static let bfd = -system.a / system.c
    static func toSensor(from i: Int) -> M {
        var m: M = (1, 0, 0, 1)
        for k in i..<s.count {
            let last = k == s.count - 1
            m = mul(gap(last ? bfd : s[k].t), mul(refract(s[k].r, before(k), last ? 1 : s[k].n), m))
        }
        return m
    }
    /// i, j: reflecting surfaces (j == count: the sensor); magnification
    /// relative to the direct image; blur radius / focal length.
    struct Ghost { let i, j: Int; let magnification, blur: Double }
    static func ghosts(fNumber: Double) -> [Ghost] {
        let l = s.count, ms = forward(0, stop, (1, 0, 0, 1)), idx = (0..<l).filter { $0 != stop }
        var out: [Ghost] = []
        for j in idx + [l] {
            for i in idx where i < j {
                var m: M
                let start: Int
                if j == l {
                    m = mul(gap(bfd), mul(reflect(0), toSensor(from: 0))); start = l - 1
                } else {
                    m = mul(gap(s[j - 1].t), mul(reflect(s[j].r), forward(0, j, (1, 0, 0, 1)))); start = j - 1
                }
                for q in stride(from: start, to: i, by: -1) {
                    m = mul(gap(s[q - 1].t), mul(refract(-s[q].r, q < l - 1 ? s[q].n : 1, before(q)), m))
                }
                m = mul(gap(i < l - 1 ? s[i].t : bfd), mul(reflect(-s[i].r), m))
                if i < l - 1 { m = mul(toSensor(from: i + 1), m) }
                out.append(Ghost(i: i, j: j, magnification: (m.b - m.a * ms.b / ms.a) / efl,
                                 blur: abs(m.a) / (2 * fNumber)))
            }
        }
        return out
    }
    /// Normal-incidence reflectance. Cemented faces are never coated; the
    /// sensor and cover glass reflect 3 % (declared).
    static func reflectance(_ q: Int, _ coating: PhysicalCameraSpec.Coating, nm: Double) -> Double {
        if q == s.count { return 0.03 }
        let a = before(q), b = q < s.count - 1 ? s[q].n : 1
        if a == b { return 0 }
        let bare = pow((a - b) / (a + b), 2)
        if min(a, b) > 1.01 { return bare }
        switch coating {
        case .bare: return bare
        case .multi: return 0.0025
        case .single:   // quarter-wave MgF2 at 550 nm
            let n1 = 1.38, g = max(a, b), r1 = (1 - n1) / (1 + n1), r2 = (n1 - g) / (n1 + g), c = cos(Double.pi * 550 / nm)
            return (r1 * r1 + r2 * r2 + 2 * r1 * r2 * c) / (1 + r1 * r1 * r2 * r2 + 2 * r1 * r2 * c)
        }
    }
    /// On-axis transverse aberration radii / focal length at best rms focus;
    /// every sample carries the same energy.
    static func spot(fNumber: Double, samples n: Int = 2000) -> [Double] {
        let ymax = efl / (2 * fNumber)
        let rays: [(y: Double, z: Double, t: Double)] = (0..<n).map { i in
            var y = ymax * ((Double(i) + 0.5) / Double(n)).squareRoot(), z = 0.0, u = 0.0
            for (k, f) in s.enumerated() {
                let n1 = before(k), n2 = k < s.count - 1 ? f.n : 1
                if f.r != 0 {
                    let c = cos(u), sn = sin(u), dz = z - f.r
                    let b = y * sn + dz * c, q = (b * b - (y * y + dz * dz - f.r * f.r)).squareRoot()
                    let d = -b - (f.r > 0 ? q : -q)
                    y += d * sn; z += d * c
                    let ny = y / f.r, nz = (z - f.r) / f.r
                    let ci = -(ny * sn + nz * c), sg = ci < 0 ? -1.0 : 1.0, ca = abs(ci), r = n1 / n2
                    let ct = (1 - r * r * (1 - ca * ca)).squareRoot()
                    u = atan2(r * sn + (r * ca - ct) * ny * sg, r * c + (r * ca - ct) * nz * sg)
                } else {
                    y += (0 - z) / cos(u) * sin(u); z = 0
                }
                z -= f.t
            }
            return (y, z, tan(u))
        }
        var best = (Double.infinity, bfd)
        for k in 0...900 {
            let x = bfd - 0.6 + 0.001 * Double(k)
            let e = rays.reduce(0) { let v = $1.y + (x - $1.z) * $1.t; return $0 + v * v }
            if e < best.0 { best = (e, x) }
        }
        let f = best.1
        return rays.map { abs($0.y + (f - $0.z) * $0.t) / efl }
    }
}

/// Deterministic generator: identical output for identical seeds, any thread count.
struct LensRandom {
    private var s0: UInt64, s1: UInt64
    static func mix(_ v: UInt64) -> UInt64 {
        var z = v &+ 0x9E37_79B9_7F4A_7C15
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }
    init(_ a: UInt64, _ b: UInt64) {
        s0 = Self.mix(a ^ Self.mix(b)); s1 = Self.mix(s0 ^ 0xD1B5_4A32_D192_ED03) | 1
    }
    mutating func next() -> UInt64 {   // xoroshiro128+
        let r = s0 &+ s1, t = s1 ^ s0
        s0 = ((s0 << 24) | (s0 >> 40)) ^ t ^ (t << 16)
        s1 = (t << 37) | (t >> 27)
        return r
    }
    /// Uniform in (0, 1).
    mutating func uniform() -> Float { (Float(next() >> 41) + 0.5) * 0x1p-23 }
    mutating func normals() -> (Float, Float) {
        let r = (-2 * logf(uniform())).squareRoot(), a = 2 * Float.pi * uniform()
        return (r * cosf(a), r * sinf(a))
    }
    /// Poisson count: exact below 30, rounded normal above.
    mutating func poisson(_ mean: Float, _ g: Float) -> Float {
        if mean >= 30 { return max((mean + mean.squareRoot() * g).rounded(), 0) }
        if !(mean > 0) { return 0 }
        let l = expf(-mean)
        var p = uniform(), k: Float = 0
        while p > l { p *= uniform(); k += 1 }
        return k
    }
}

/// Complex 2-D transform on split arrays, sizes f * 2^n (f = 1, 3, 5, 15).
private final class SplitDFT: @unchecked Sendable {
    let n: Int
    let forward, inverse: vDSP_DFT_Setup
    init(_ n: Int) {
        guard let f = vDSP_DFT_zop_CreateSetup(nil, vDSP_Length(n), .FORWARD),
              let i = vDSP_DFT_zop_CreateSetup(nil, vDSP_Length(n), .INVERSE) else {
            fatalError("physical camera: no DFT of length \(n)")
        }
        self.n = n; forward = f; inverse = i
    }
    deinit { vDSP_DFT_DestroySetup(forward); vDSP_DFT_DestroySetup(inverse) }
    static func size(atLeast m: Int) -> Int {
        var best = Int.max
        for f in [1, 3, 5, 15] { var v = f * 8; while v < m { v *= 2 }; best = min(best, v) }
        return best
    }
}

private struct Plane: @unchecked Sendable {   // caller frees
    let p: UnsafeMutablePointer<Float>
    let count: Int
    init(_ n: Int) { p = .allocate(capacity: n); p.initialize(repeating: 0, count: n); count = n }
    func free() { p.deallocate() }
}

final class PhysicalCameraLens: @unchecked Sendable {
    let width, height: Int
    let fovDegrees: Double
    let spec: PhysicalCameraSpec
    let focal, pixel: Double
    /// Total weight of the two-reflection ghosts per channel.
    let ghostWeight: [Float]
    /// Kernel sums (before the frame crops the wings), for the energy check.
    private(set) var kernelSums: [Double] = []

    /// Effective band per linear RGB channel, nm (approximation until
    /// spectral sensor curves are available).
    static let bands: [(Double, Double)] = [(610, 35), (540, 35), (455, 30)]

    private let nx, ny: Int
    private let fx, fy: SplitDFT
    /// Real, even transfer functions per channel for columns 0...nx/2, each
    /// column stored contiguously, scaled by 1/(nx*ny).
    private let transfer: [Plane]
    private let prnu: Plane?

    private struct GhostTerm { let m: Double; let weight: (Float, Float, Float); let disc: Plane }
    private let gw, gh, gnx, gny: Int
    private let gfx, gfy: SplitDFT
    private let ghostTerms: [GhostTerm]
    static let ghostScale = 4

    private static let cacheLock = NSLock()
    nonisolated(unsafe) private static var cache: [PhysicalCameraLens] = []
    static func shared(width: Int, height: Int, fovDegrees: Double, spec: PhysicalCameraSpec) -> PhysicalCameraLens {
        cacheLock.lock(); defer { cacheLock.unlock() }
        if let i = cache.firstIndex(where: { $0.width == width && $0.height == height && $0.fovDegrees == fovDegrees && $0.spec == spec }) {
            let hit = cache.remove(at: i); cache.append(hit); return hit
        }
        let lens = PhysicalCameraLens(width: width, height: height, fovDegrees: fovDegrees, spec: spec)
        if cache.count >= 2 { cache.removeFirst() }
        cache.append(lens)
        return lens
    }

    init(width: Int, height: Int, fovDegrees: Double, spec: PhysicalCameraSpec) {
        self.width = width; self.height = height; self.fovDegrees = fovDegrees; self.spec = spec
        pixel = spec.sensorWidth / Double(width)
        focal = spec.sensorWidth / 2 / tan(fovDegrees * .pi / 360)
        nx = SplitDFT.size(atLeast: 2 * width); ny = SplitDFT.size(atLeast: 2 * height)
        fx = SplitDFT(nx); fy = SplitDFT(ny)

        // ---- ghosts, on a reduced grid with a double-size canvas
        let q = Self.ghostScale
        gw = (width + q - 1) / q; gh = (height + q - 1) / q
        gnx = SplitDFT.size(atLeast: 2 * gw); gny = SplitDFT.size(atLeast: 2 * gh)
        gfx = SplitDFT(gnx); gfy = SplitDFT(gny)
        var weight = [0.0, 0.0, 0.0]
        var terms: [GhostTerm] = []
        for g in DoubleGaussLens.ghosts(fNumber: spec.fNumber) {
            let w = Self.bands.map { DoubleGaussLens.reflectance(g.i, spec.coating, nm: $0.0) * DoubleGaussLens.reflectance(g.j, spec.coating, nm: $0.0) }
            if w.max()! < 1e-9 { continue }
            for c in 0..<3 { weight[c] += w[c] }
            let disc = Self.discTransfer(radius: max(g.blur * focal / pixel / Double(q), 0.6), nx: gnx, ny: gny, fx: gfx, fy: gfy)
            terms.append(GhostTerm(m: g.magnification, weight: (Float(w[0]), Float(w[1]), Float(w[2])), disc: disc))
        }
        ghostTerms = terms; ghostWeight = weight.map(Float.init)

        // ---- point spread function
        var kernels: [Plane] = []
        for _ in 0..<3 { kernels.append(Plane(nx * ny)) }
        let spot = Plane(nx * ny)
        var sums = [0.0, 0.0, 0.0]
        for c in 0..<3 {
            sums[c] = Self.fillKernel(kernels[c].p, channel: c, spec: spec, width: width, height: height, nx: nx, ny: ny, focal: focal, pixel: pixel)
        }
        kernelSums = sums
        Self.fillSpot(spot.p, spec: spec, nx: nx, ny: ny, pixelsPerRadian: focal / pixel)
        // Both kernels are real and even, so FT(a + i b) = A + i B.
        Self.transform2D(kernels[0].p, kernels[1].p, nx: nx, ny: ny, fx: fx, fy: fy)
        Self.transform2D(kernels[2].p, spot.p, nx: nx, ny: ny, fx: fx, fy: fy)
        let half = nx / 2 + 1, nyL = ny, nxL = nx, norm = 1 / Float(nx * ny)
        var t: [Plane] = []
        for c in 0..<3 {
            let out = Plane(half * ny), k = kernels[c]
            DispatchQueue.concurrentPerform(iterations: half) { x in
                for y in 0..<nyL { out.p[x * nyL + y] = k.p[y * nxL + x] * spot.p[y * nxL + x] * norm }
            }
            t.append(out)
        }
        transfer = t
        kernels.forEach { $0.free() }; spot.free()

        if spec.noise {
            let p = Plane(3 * width * height), s = Float(spec.prnu * spec.pixelPitch / pixel)
            DispatchQueue.concurrentPerform(iterations: height) { y in
                var r = LensRandom(777, UInt64(y))
                let row = p.p + 3 * width * y
                var i = 0
                while i < 3 * width {
                    let g = r.normals(); row[i] = 1 + s * g.0
                    if i + 1 < 3 * width { row[i + 1] = 1 + s * g.1 }
                    i += 2
                }
            }
            prnu = p
        } else { prnu = nil }
    }

    deinit { transfer.forEach { $0.free() }; ghostTerms.forEach { $0.disc.free() }; prnu?.free() }

    /// 95th percentile of the luminance of the lit pixels: those above 1e-4 of
    /// the 99.9th percentile of all non-zero ones. nil for a black frame.
    /// Bins are equal steps of the float bit pattern, 0.05 % wide or finer.
    static func litLuminance(_ px: UnsafePointer<SIMD4<Float>>, count: Int) -> Float? {
        let shift: UInt32 = 12
        var bins = [Int](repeating: 0, count: Int(Float.infinity.bitPattern >> shift))
        for i in 0..<count {
            let l = 0.2126 * px[i].x + 0.7152 * px[i].y + 0.0722 * px[i].z
            if l > 0, l.isFinite { bins[Int(l.bitPattern >> shift)] += 1 }
        }
        func percentile(_ q: Double, from first: Int) -> Int {
            let rank = q * Double(bins[first...].reduce(0, +))
            var sum = 0
            for b in first..<bins.count where bins[b] > 0 {
                sum += bins[b]
                if Double(sum) >= rank { return b }
            }
            return 0
        }
        func value(_ b: Int) -> Float { Float(bitPattern: UInt32(b) << shift | 1 << (shift - 1)) }
        let top = percentile(0.999, from: 0)
        guard top > 0 else { return nil }
        return value(percentile(0.95, from: Int((1e-4 * value(top)).bitPattern >> shift)))
    }

    // MARK: Apply

    /// `rgba`: width * height exposed linear RGB + w, row order as traced.
    /// Replaces RGB in place; w is left alone.
    func apply(_ rgba: UnsafeMutablePointer<SIMD4<Float>>, frameSeed: UInt64) {
        nonisolated(unsafe) let px = rgba
        let w = width, h = height, n = nx
        var mean = SIMD3<Double>()
        for y in 0..<h {
            var row = SIMD3<Float>()
            for x in 0..<w { let v = px[y * w + x]; row += SIMD3(v.x, v.y, v.z) }
            mean += SIMD3<Double>(row)
        }
        let veil = Float(spec.veil), floor = SIMD3<Float>(mean / Double(w * h)) * veil
        let ghosts = ghostImage(px); defer { ghosts.free() }
        let a = Plane(nx * ny), b = Plane(nx * ny), c = Plane(nx * ny), d = Plane(nx * ny)
        defer { a.free(); b.free(); c.free(); d.free() }
        DispatchQueue.concurrentPerform(iterations: h) { y in
            for x in 0..<w { let v = px[y * w + x], i = y * n + x; a.p[i] = v.x; b.p[i] = v.y; c.p[i] = v.z }
        }
        Self.filter(a.p, b.p, transfer[0].p, transfer[1].p, rows: h, nx: nx, ny: ny, fx: fx, fy: fy)
        Self.filter(c.p, d.p, transfer[2].p, transfer[2].p, rows: h, nx: nx, ny: ny, fx: fx, fy: fy)

        let keep = SIMD3<Float>(1 - ghostWeight[0], 1 - ghostWeight[1], 1 - ghostWeight[2])
        let tanX = tan(fovDegrees * .pi / 360), q = Self.ghostScale, gw = self.gw, gh = self.gh
        let m = (pixel / spec.pixelPitch) * (pixel / spec.pixelPitch)
        let sat = Float(spec.saturation), perUnit = Float(spec.fullWell * m / spec.saturation), full = Float(spec.fullWell * m)
        let read = Float(spec.readNoise * m.squareRoot())
        DispatchQueue.concurrentPerform(iterations: h) { y in
            var rng = LensRandom(frameSeed, UInt64(y))
            let v = ((Double(y) + 0.5) / Double(h) * 2 - 1) * tanX * Double(h) / Double(w)
            let gy = min(max((Float(y) + 0.5) / Float(q) - 0.5, 0), Float(gh - 1)), y0 = Int(gy), y1 = min(y0 + 1, gh - 1), ty = gy - Float(y0)
            for x in 0..<w {
                let i = y * n + x
                var e = pointwiseMax(SIMD3(a.p[i], b.p[i], c.p[i]), SIMD3<Float>()) * (1 - veil) + floor
                let gx = min(max((Float(x) + 0.5) / Float(q) - 0.5, 0), Float(gw - 1)), x0 = Int(gx), x1 = min(x0 + 1, gw - 1), tx = gx - Float(x0)
                var g = SIMD3<Float>()
                for k in 0..<3 {
                    let r0 = ghosts.p + 3 * gw * y0 + k, r1 = ghosts.p + 3 * gw * y1 + k
                    g[k] = (r0[3 * x0] * (1 - tx) + r0[3 * x1] * tx) * (1 - ty) + (r1[3 * x0] * (1 - tx) + r1[3 * x1] * tx) * ty
                }
                e = e * keep + g
                let u = ((Double(x) + 0.5) / Double(w) * 2 - 1) * tanX, r2 = 1 + u * u + v * v
                e *= Float(1 / (r2 * r2))
                if let prnu {
                    let g0 = rng.normals(), g1 = rng.normals(), g2 = rng.normals()
                    let shot = SIMD3(g0.0, g1.0, g2.0), dark = SIMD3(g0.1, g1.1, g2.1), fixed = prnu.p + 3 * (y * w + x)
                    for k in 0..<3 {
                        let el = rng.poisson(min(e[k], sat) * perUnit * fixed[k], shot[k]) + read * dark[k]
                        e[k] = min(max(el, 0), full) / perUnit
                    }
                }
                let o = y * w + x
                px[o] = SIMD4(e.x, e.y, e.z, px[o].w)
            }
        }
    }

    /// Two-reflection ghosts on the reduced grid, 3 floats per texel.
    private func ghostImage(_ px: UnsafeMutablePointer<SIMD4<Float>>) -> Plane {
        let q = Self.ghostScale, gw = self.gw, gh = self.gh, w = width, h = height, nx = gnx, ny = gny
        let small = Plane(3 * gw * gh), out = Plane(3 * gw * gh)
        nonisolated(unsafe) let src = px
        DispatchQueue.concurrentPerform(iterations: gh) { y in
            for x in 0..<gw {
                var s = SIMD3<Float>(), n: Float = 0
                for j in (y * q)..<min(y * q + q, h) { for i in (x * q)..<min(x * q + q, w) { let v = src[j * w + i]; s += SIMD3(v.x, v.y, v.z); n += 1 } }
                s /= n
                for c in 0..<3 { small.p[3 * (y * gw + x) + c] = s[c] }
            }
        }
        defer { small.free() }
        // Spectra are summed over ghosts: (R + iG) and (B + i0).
        let sum = [Plane(nx * ny), Plane(nx * ny), Plane(nx * ny), Plane(nx * ny)]
        defer { sum.forEach { $0.free() } }
        let lock = NSLock(), terms = ghostTerms, fx = gfx, fy = gfy
        // The canvas origin keeps the optical axis on a fixed point: frame
        // centre at canvas (nx/2, ny/2).
        let cx = Double(nx) / 2 - 0.5, cy = Double(ny) / 2 - 0.5
        let workers = 8   // fixed: the summation order must not depend on the machine
        nonisolated(unsafe) var partial = [[Plane]](repeating: [], count: workers)
        DispatchQueue.concurrentPerform(iterations: workers) { worker in
            let acc = (0..<4).map { _ in Plane(nx * ny) }
            for t in stride(from: worker, to: terms.count, by: workers) {
                let term = terms[t], im = (0..<4).map { _ in Plane(nx * ny) }
                defer { im.forEach { $0.free() } }
                let wt = [term.weight.0, term.weight.1, term.weight.2]
                if abs(term.m) <= 1 {
                    for y in 0..<gh {
                        let py = term.m * (Double(y) - Double(gh - 1) / 2) + cy, iy = Int(floor(py)), ty = Float(py - Double(iy))
                        for x in 0..<gw {
                            let pxx = term.m * (Double(x) - Double(gw - 1) / 2) + cx, ix = Int(floor(pxx)), tx = Float(pxx - Double(ix))
                            let i = iy * nx + ix
                            for c in 0..<3 {
                                let v = small.p[3 * (y * gw + x) + c] * wt[c], p = im[c].p
                                p[i] += v * (1 - tx) * (1 - ty); p[i + 1] += v * tx * (1 - ty)
                                p[i + nx] += v * (1 - tx) * ty; p[i + nx + 1] += v * tx * ty
                            }
                        }
                    }
                } else {
                    let s = Float(1 / (term.m * term.m))
                    for y in 0..<ny {
                        let sy = (Double(y) - cy) / term.m + Double(gh - 1) / 2
                        if sy < 0 || sy > Double(gh - 1) { continue }
                        let y0 = Int(sy), y1 = min(y0 + 1, gh - 1), ty = Float(sy - Double(y0))
                        for x in 0..<nx {
                            let sx = (Double(x) - cx) / term.m + Double(gw - 1) / 2
                            if sx < 0 || sx > Double(gw - 1) { continue }
                            let x0 = Int(sx), x1 = min(x0 + 1, gw - 1), tx = Float(sx - Double(x0))
                            for c in 0..<3 {
                                let p = small.p + c
                                let u = p[3 * (y0 * gw + x0)] * (1 - tx) + p[3 * (y0 * gw + x1)] * tx
                                let v = p[3 * (y1 * gw + x0)] * (1 - tx) + p[3 * (y1 * gw + x1)] * tx
                                im[c].p[y * nx + x] = (u * (1 - ty) + v * ty) * s * wt[c]
                            }
                        }
                    }
                }
                Self.transform2D(im[0].p, im[1].p, nx: nx, ny: ny, fx: fx, fy: fy, parallel: false)
                Self.transform2D(im[2].p, im[3].p, nx: nx, ny: ny, fx: fx, fy: fy, parallel: false)
                for k in 0..<4 { vDSP_vma(im[k].p, 1, term.disc.p, 1, acc[k].p, 1, acc[k].p, 1, vDSP_Length(nx * ny)) }
            }
            // Per-worker sums are added in worker order below, so the rounding
            // does not depend on scheduling.
            lock.lock(); partial[worker] = acc; lock.unlock()
        }
        for acc in partial {
            for k in 0..<4 { vDSP_vadd(acc[k].p, 1, sum[k].p, 1, sum[k].p, 1, vDSP_Length(nx * ny)) }
            acc.forEach { $0.free() }
        }
        let norm = 1 / Float(nx * ny)
        for (k, pair) in [(0, 1), (2, 3)].enumerated() {
            let re = sum[pair.0].p, im = sum[pair.1].p
            // Inverse transform = forward transform with re and im swapped.
            Self.transform2D(im, re, nx: nx, ny: ny, fx: fx, fy: fy)
            for y in 0..<gh {
                let i0 = (y + (ny - gh) / 2) * nx + (nx - gw) / 2
                for x in 0..<gw {
                    out.p[3 * (y * gw + x) + 2 * k] = max(re[i0 + x] * norm, 0)
                    if k == 0 { out.p[3 * (y * gw + x) + 1] = max(im[i0 + x] * norm, 0) }
                }
            }
        }
        return out
    }

    // MARK: Transforms

    /// In-place forward complex DFT of an nx * ny array (row-major).
    private static func transform2D(_ re: UnsafeMutablePointer<Float>, _ im: UnsafeMutablePointer<Float>, nx: Int, ny: Int,
                                    fx: SplitDFT, fy: SplitDFT, parallel: Bool = true) {
        nonisolated(unsafe) let r = re, i = im
        func each(_ n: Int, _ f: @Sendable (Int) -> Void) {
            if parallel { DispatchQueue.concurrentPerform(iterations: n, execute: f) } else { for k in 0..<n { f(k) } }
        }
        each(ny) { y in let o = y * nx; vDSP_DFT_Execute(fx.forward, r + o, i + o, r + o, i + o) }
        let block = 16
        each((nx + block - 1) / block) { b in
            let x0 = b * block, m = min(block, nx - x0), t = Plane(2 * block * ny)
            defer { t.free() }
            for y in 0..<ny { for k in 0..<m { t.p[2 * k * ny + y] = r[y * nx + x0 + k]; t.p[(2 * k + 1) * ny + y] = i[y * nx + x0 + k] } }
            for k in 0..<m { let a = t.p + 2 * k * ny; vDSP_DFT_Execute(fy.forward, a, a + ny, a, a + ny) }
            for y in 0..<ny { for k in 0..<m { r[y * nx + x0 + k] = t.p[2 * k * ny + y]; i[y * nx + x0 + k] = t.p[(2 * k + 1) * ny + y] } }
        }
    }

    /// Convolves the real images re, im (packed as re + i im) with the kernels
    /// whose real, even transfer functions are k1, k2. Only the first `rows`
    /// rows hold data, and only they are valid afterwards.
    private static func filter(_ re: UnsafeMutablePointer<Float>, _ im: UnsafeMutablePointer<Float>,
                               _ k1: UnsafeMutablePointer<Float>, _ k2: UnsafeMutablePointer<Float>,
                               rows: Int, nx: Int, ny: Int, fx: SplitDFT, fy: SplitDFT) {
        nonisolated(unsafe) let r = re, i = im, t1 = k1, t2 = k2
        DispatchQueue.concurrentPerform(iterations: rows) { y in let o = y * nx; vDSP_DFT_Execute(fx.forward, r + o, i + o, r + o, i + o) }
        let half = nx / 2 + 1, block = 8
        DispatchQueue.concurrentPerform(iterations: (half + block - 1) / block) { b in
            let lo = b * block, m = min(block, half - lo), t = Plane(4 * block * ny)
            defer { t.free() }
            for y in 0..<rows {
                let o = y * nx
                for k in 0..<m {
                    let x = lo + k, z = (nx - x) % nx, q = t.p + 4 * k * ny
                    q[y] = r[o + x]; q[ny + y] = i[o + x]; q[2 * ny + y] = r[o + z]; q[3 * ny + y] = i[o + z]
                }
            }
            for k in 0..<m {
                let x = lo + k, selfPaired = (nx - x) % nx == x
                let ar = t.p + 4 * k * ny, ai = ar + ny, br = ai + ny, bi = br + ny
                vDSP_DFT_Execute(fy.forward, ar, ai, ar, ai)
                vDSP_DFT_Execute(fy.forward, br, bi, br, bi)
                let u = t1 + x * ny, v = t2 + x * ny
                // Column a at y pairs with column b at -y; the kernels are even.
                for y in 0..<ny {
                    let z = (ny - y) % ny, s = 0.5 * (u[y] + v[y]), d = 0.5 * (u[y] - v[y])
                    let pr = ar[y], pi = ai[y], qr = br[z], qi = bi[z]
                    ar[y] = pr * s + qr * d; ai[y] = pi * s - qi * d
                    if !selfPaired { br[z] = qr * s + pr * d; bi[z] = qi * s - pi * d }
                }
                vDSP_DFT_Execute(fy.inverse, ar, ai, ar, ai)
                if !selfPaired { vDSP_DFT_Execute(fy.inverse, br, bi, br, bi) }
            }
            for y in 0..<rows {
                let o = y * nx
                for k in 0..<m {
                    let x = lo + k, z = (nx - x) % nx, q = t.p + 4 * k * ny
                    r[o + x] = q[y]; i[o + x] = q[ny + y]
                    if z != x { r[o + z] = q[2 * ny + y]; i[o + z] = q[3 * ny + y] }
                }
            }
        }
        DispatchQueue.concurrentPerform(iterations: rows) { y in let o = y * nx; vDSP_DFT_Execute(fx.inverse, r + o, i + o, r + o, i + o) }
    }

    // MARK: Kernels

    private static func discTransfer(radius r: Double, nx: Int, ny: Int, fx: SplitDFT, fy: SplitDFT) -> Plane {
        let d = Plane(nx * ny), im = Plane(nx * ny); defer { im.free() }
        var sum = 0.0
        for y in 0..<ny { for x in 0..<nx {
            let v = min(max(r + 0.5 - hypot(Double(min(y, ny - y)), Double(min(x, nx - x))), 0), 1)
            d.p[y * nx + x] = Float(v); sum += v
        } }
        // Light that leaves the canvas is lost, not renormalised.
        var s = Float(1 / (r > 3 ? max(Double.pi * r * r, sum) : sum))
        vDSP_vsmul(d.p, 1, &s, d.p, 1, vDSP_Length(nx * ny))
        transform2D(d.p, im.p, nx: nx, ny: ny, fx: fx, fy: fy)
        return d
    }

    private static func fillSpot(_ out: UnsafeMutablePointer<Float>, spec: PhysicalCameraSpec, nx: Int, ny: Int, pixelsPerRadian: Double) {
        let radii = DoubleGaussLens.spot(fNumber: spec.fNumber).map { $0 * pixelsPerRadian }
        let gauss = spec.pixelBlur, g = max(1, Int((4 * gauss).rounded(.up)))
        let n = min(Int(radii.max()!.rounded(.up)) + 1, min(nx, ny) / 2 - g - 1), m = 2 * n + 1
        var k = [Double](repeating: 0, count: m * m)
        let angles = 64
        for r in radii { for a in 0..<angles {
            let t = 2 * Double.pi * Double(a) / Double(angles) + 0.05
            let x = r * cos(t) + Double(n), y = r * sin(t) + Double(n), i = Int(floor(x)), j = Int(floor(y))
            let u = x - Double(i), v = y - Double(j)
            for (dx, dy, w) in [(0, 0, (1 - u) * (1 - v)), (1, 0, u * (1 - v)), (0, 1, (1 - u) * v), (1, 1, u * v)]
            where (0..<m).contains(i + dx) && (0..<m).contains(j + dy) { k[(j + dy) * m + i + dx] += w }
        } }
        let total = k.reduce(0, +)
        var w1 = (-g...g).map { exp(-0.5 * pow(Double($0) / gauss, 2)) }
        let ws = w1.reduce(0, +); w1 = w1.map { $0 / ws }
        for j in 0..<m { for i in 0..<m where k[j * m + i] != 0 {
            let v = k[j * m + i] / total
            for b in -g...g { for a in -g...g {
                let x = (i - n + a + nx) % nx, y = (j - n + b + ny) % ny
                out[y * nx + x] += Float(v * w1[a + g] * w1[b + g])
            } }
        } }
        // Exactly even (the ray fan is sampled, not analytic).
        for y in 0...ny / 2 { for x in 0..<nx {
            let i = y * nx + x, j = ((ny - y) % ny) * nx + (nx - x) % nx
            if i < j { let v = 0.5 * (out[i] + out[j]); out[i] = v; out[j] = v }
        } }
    }

    private static func gaussianNodes(_ n: Int, _ span: Double) -> [(Double, Double)] {
        let z = (0..<n).map { -span + 2 * span * Double($0) / Double(n - 1) }, w = z.map { exp(-0.5 * $0 * $0) }, s = w.reduce(0, +)
        return zip(z, w).map { ($0, $1 / s) }
    }

    /// Aperture + dust + surface scatter + mist, unit energy, centred on
    /// (0, 0) with wrap-around. Returns the sum over the grid.
    private static func fillKernel(_ out: UnsafeMutablePointer<Float>, channel c: Int, spec: PhysicalCameraSpec,
                                   width: Int, height: Int, nx: Int, ny: Int, focal: Double, pixel: Double) -> Double {
        nonisolated(unsafe) let k = out
        let band = bands[c], pxAngle = pixel / focal
        let diameter = focal / spec.fNumber, blades = spec.blades, nb = Double(blades)
        let radius = diameter / 2 * (Double.pi / (nb / 2 * sin(2 * .pi / nb))).squareRoot()
        let vertex = (0..<blades).map { (radius * cos(spec.rotation + 2 * .pi * Double($0) / nb), radius * sin(spec.rotation + 2 * .pi * Double($0) / nb)) }
        let edges = (0..<blades).map { i -> (cx: Double, cy: Double, ex: Double, ey: Double) in
            let p = vertex[i], q = vertex[(i + 1) % blades]
            return ((p.0 + q.0) / 2, (p.1 + q.1) / 2, q.0 - p.0, q.1 - p.1)
        }
        let area = Double.pi * diameter * diameter / 4
        let waves = gaussianNodes(5, 1.6).map { (lambda: (band.0 + band.1 * $0.0) * 1e-9, weight: $0.1) }
        // Fraunhofer pattern of the straight-bladed aperture per output pixel
        // at offset (x, y) px, blade direction turned by `turn`.
        @Sendable func aperture(_ x: Double, _ y: Double, _ turn: Double) -> Double {
            let cs = cos(turn), sn = sin(turn), px = (x * cs - y * sn) * pixel, py = (x * sn + y * cs) * pixel
            var total = 0.0
            for w in waves {
                let f = 2 * Double.pi / (w.lambda * focal), qx = f * px, qy = f * py, q2 = max(qx * qx + qy * qy, 1e-6)
                var re = 0.0, im = 0.0
                for e in edges {
                    let h = (qx * e.ex + qy * e.ey) / 2, a = (e.ey * qx - e.ex * qy) * (abs(h) < 1e-6 ? 1 : sin(h) / h), ph = qx * e.cx + qy * e.cy
                    re += a * cos(ph); im += a * sin(ph)
                }
                total += w.weight * (re * re + im * im) / (q2 * q2) / area / pow(w.lambda * focal, 2) * pixel * pixel
            }
            return total
        }
        let r0 = 12, sub = 24
        // Core: pixel integration; the pattern is even, so half is computed.
        let side = 2 * r0 + 1, coreCount = (side * side + 1) / 2, core = UnsafeMutableBufferPointer<Double>.allocate(capacity: side * side)
        defer { core.deallocate() }
        nonisolated(unsafe) let coreP = core
        DispatchQueue.concurrentPerform(iterations: coreCount) { i in
            var rng = LensRandom(11, UInt64(i)), s = 0.0
            let x = Double(i % side - r0), y = Double(i / side - r0)
            for b in 0..<sub { for a in 0..<sub {
                let u = (Double(a) + Double(rng.uniform())) / Double(sub) - 0.5, v = (Double(b) + Double(rng.uniform())) / Double(sub) - 0.5
                s += aperture(x + u, y + v, (2 * Double(rng.uniform()) - 1) * spec.fan)
            } }
            s /= Double(sub * sub)
            coreP[i] = s; coreP[side * side - 1 - i] = s
        }
        // Outside: polar table over one symmetry period (an odd N-gon's
        // pattern repeats every pi / N), log radius, log value.
        let period = blades % 2 == 1 ? Double.pi / nb : 2 * .pi / nb
        let nr = 72, nt = 52, ns = 256, l0 = log(Double(r0) * 0.8), dl = (log(hypot(Double(width), Double(height))) - l0) / Double(nr - 1)
        let table = UnsafeMutableBufferPointer<Double>.allocate(capacity: nr * nt)
        defer { table.deallocate() }
        nonisolated(unsafe) let tab = table
        DispatchQueue.concurrentPerform(iterations: nr * nt) { i in
            var rng = LensRandom(13, UInt64(i)), s = 0.0
            for j in 0..<ns {
                let r = exp(l0 + dl * (Double(i / nt) + Double(rng.uniform()) - 0.5))
                let t = period * (Double(i % nt) + Double(rng.uniform()) - 0.5) / Double(nt)
                let turn = (2 * (Double(j) + Double(rng.uniform())) / Double(ns) - 1) * spec.fan
                s += aperture(r * cos(t), r * sin(t), turn)
            }
            tab[i] = log(max(s / Double(ns), 1e-30))
        }
        // Radial terms: incoherent Fraunhofer scatter by log-normal discs, and
        // ABg surface scatter, tabulated in pixel radius.
        func particles(_ median: Double, _ spread: Double) -> @Sendable (Double) -> Double {
            let sizes = gaussianNodes(24, 2.5).map { (d: median * exp(log(spread) * $0.0), w: $0.1) }
            let lam = gaussianNodes(3, 1.6).map { ((band.0 + band.1 * $0.0) * 1e-9, $0.1) }
            return { theta in
                var o = 0.0
                for s in sizes { for l in lam {
                    let v = Double.pi * s.d * max(theta, 1e-7) / l.0, j = 2 * j1(v) / v
                    o += s.w * l.1 * (Double.pi * s.d * s.d / 4) / (l.0 * l.0) * j * j
                } }
                return o
            }
        }
        let dust = particles(60e-6, 2.0), mist = particles(spec.mistDiameter, 1.6)
        let th0 = 0.01, abgP = 2.2
        @Sendable func abg(_ t: Double) -> Double { pow(1 + (t / th0) * (t / th0), -abgP / 2) }
        var abgNorm = 0.0
        do {
            let n = 4000, a = log(1e-5), d = (log(Double.pi / 2) - a) / Double(n - 1)
            var t0 = 1e-5, g0 = 2 * Double.pi * sin(t0) * abg(t0)
            for i in 1..<n { let t = exp(a + d * Double(i)), g = 2 * Double.pi * sin(t) * abg(t); abgNorm += (g + g0) / 2 * (t - t0); t0 = t; g0 = g }
        }
        let lost = spec.dust + spec.polish, open = 1 - spec.mist, abgN = abgNorm
        let nq = 8192, qMax = hypot(Double(width), Double(height)) + 2, dq = asinh(qMax) / Double(nq - 1)
        let radial = UnsafeMutableBufferPointer<Double>.allocate(capacity: nq)
        defer { radial.deallocate() }
        nonisolated(unsafe) let rad = radial
        DispatchQueue.concurrentPerform(iterations: nq) { i in
            let t = sinh(Double(i) * dq) * pxAngle
            var v = open * (spec.dust * dust(t) + spec.polish * abg(t) / abgN)
            if spec.mist > 0 { v += spec.mist * mist(t) }
            rad[i] = v * pxAngle * pxAngle
        }
        let apertureShare = open * (1 - lost)
        let rowSum = UnsafeMutableBufferPointer<Double>.allocate(capacity: ny), rowAp = UnsafeMutableBufferPointer<Double>.allocate(capacity: ny)
        defer { rowSum.deallocate(); rowAp.deallocate() }
        nonisolated(unsafe) let rs = rowSum, ra = rowAp
        DispatchQueue.concurrentPerform(iterations: ny) { row in
            let y = row < ny - row ? row : row - ny
            rs[row] = 0; ra[row] = 0
            guard abs(y) < height else { return }
            for col in 0..<nx {
                let x = col < nx - col ? col : col - nx
                guard abs(x) < width else { continue }
                var ap: Double
                if abs(x) <= r0 && abs(y) <= r0 {
                    ap = coreP[(y + r0) * side + x + r0]
                } else {
                    let q = (log(hypot(Double(x), Double(y))) - l0) / dl, i = min(max(Int(q), 0), nr - 2), t = q - Double(i)
                    var a = atan2(Double(y), Double(x)) / period
                    a = (a - floor(a)) * Double(nt)
                    let j = Int(a) % nt, v = a - floor(a), j2 = (j + 1) % nt
                    ap = exp((tab[i * nt + j] * (1 - v) + tab[i * nt + j2] * v) * (1 - t) + (tab[(i + 1) * nt + j] * (1 - v) + tab[(i + 1) * nt + j2] * v) * t)
                }
                let f = asinh(hypot(Double(x), Double(y))) / dq, n = min(Int(f), nq - 2), u = f - Double(n)
                let value = apertureShare * ap + rad[n] * (1 - u) + rad[n + 1] * u
                ra[row] += ap; rs[row] += value
                k[row * nx + col] = Float(value)
            }
        }
        // The Airy peak (lambda N << pixel) lies inside the centre pixel,
        // where sampling is noisy: close it by energy, less the light that
        // diffraction sends beyond the tabulated radius.
        let beyond = 2 * band.0 * 1e-9 * spec.fNumber / (Double.pi * Double.pi * hypot(Double(width), Double(height)) * pixel)
        let fix = apertureShare * (1 - beyond - ra.reduce(0, +))
        k[0] += Float(fix)
        return rs.reduce(0, +) + fix
    }
}
