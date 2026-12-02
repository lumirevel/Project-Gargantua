import Foundation
import simd

/// Host-only binary64 evidence retained beside each packed diagnostic sample.
/// It is never uploaded and cannot repair or modify the GPU schedule.
struct KSTimelikeWorldlineHostEvidenceV1 {
    let spin: Double
    let spinIndex: Int
    let checkpoint: String
    let checkpointIndex: Int
    let tauM: Double
    let canonicalP: SIMD4<Double>
    let radiusM: Double
    let twoHPlusOne: Double
    let lz: Double
    let carterQ: Double
    let uNormPlusOne: Double
    let gramMax: Double
    let handedness: Double
    let futureSliceGamma: Double
    let acceptedSteps: Int
    let rejectedSteps: Int
}

struct KSTimelikeWorldlineDiagnosticResolution {
    let header: ObserverWorldlineHeaderKSV2
    let samples: [ObserverWorldlineSampleKSV2]
    let evidence: [KSTimelikeWorldlineHostEvidenceV1]
    let readbackPath: String
    let maxHamiltonianDrift: Double
    let maxGramDrift: Double
    let maxOrientationDrift: Double
    let totalAcceptedSteps: Int
    let totalRejectedSteps: Int
}

private typealias KSWLVector = SIMD4<Double>

private struct KSWLGeometry {
    let r: Double
    let factor: Double
    let n: SIMD3<Double>
    let dr: SIMD3<Double>
    let df: SIMD3<Double>
    let dn: [SIMD3<Double>]
    let metric: [[Double]]
    let inverse: [[Double]]
}

private struct KSWLState {
    var x: KSWLVector
    var p: KSWLVector
    var right: KSWLVector
    var up: KSWLVector
    var back: KSWLVector
}

private typealias KSWLDerivative = KSWLState

private struct KSWLEvent {
    let tau: Double
    let state: KSWLState
    let bracketWidth: Double
    let radiusResidual: Double
}

private struct KSWLQuality {
    let radius: Double
    let twoHPlusOne: Double
    let lz: Double
    let carterQ: Double
    let uNormPlusOne: Double
    let gramMax: Double
    let handedness: Double
    let futureSliceGamma: Double
}

private struct KSWLIntegration {
    let spin: Double
    let initial: KSWLState
    let horizon: KSWLEvent
    let inside: KSWLEvent
    let initialQuality: KSWLQuality
    let horizonQuality: KSWLQuality
    let insideQuality: KSWLQuality
    let maxHamiltonianDrift: Double
    let maxGramDrift: Double
    let maxOrientationDrift: Double
    let acceptedSteps: Int
    let rejectedSteps: Int
}

/// Fixed, explicit diagnostic corpus matching
/// `kerr_ks_timelike_worldline_contract_v1`. No production observer or source
/// option is read here.
enum KSTimelikeWorldlineDiagnosticFactory {
    private static let spins = [-0.998, -0.9, 0.0, 0.9, 0.998]
    private static let rStart = 8.0
    private static let insideDepth = 0.1
    private static let rtol = 2.5e-11
    private static let atol = 1.25e-13
    private static let maxStep = 0.01
    private static let eventBracketTarget = 5.0e-13
    private static let maxAcceptedSteps = 200_000
    private static let maxRejectedSteps = 10_000

    private static func reject(_ message: String) -> Never {
        fail("KS timelike observer diagnostic: \(message)", code: 2)
    }

    private static func finite(_ vector: KSWLVector) -> Bool {
        (0..<4).allSatisfy { vector[$0].isFinite }
    }

    private static func finite(_ state: KSWLState) -> Bool {
        finite(state.x) && finite(state.p) && finite(state.right) &&
            finite(state.up) && finite(state.back)
    }

    private static func dot3(
        _ left: SIMD3<Double>, _ right: SIMD3<Double>
    ) -> Double {
        left.x * right.x + left.y * right.y + left.z * right.z
    }

    private static func metricDot(
        _ metric: [[Double]], _ left: KSWLVector, _ right: KSWLVector
    ) -> Double {
        var terms: [Double] = []
        terms.reserveCapacity(16)
        for mu in 0..<4 {
            for nu in 0..<4 {
                terms.append(metric[mu][nu] * left[mu] * right[nu])
            }
        }
        return terms.reduce(0.0, +)
    }

    private static func matVec(
        _ matrix: [[Double]], _ vector: KSWLVector
    ) -> KSWLVector {
        var result = KSWLVector.zero
        for row in 0..<4 {
            var value = 0.0
            for column in 0..<4 {
                value += matrix[row][column] * vector[column]
            }
            result[row] = value
        }
        return result
    }

    private static func determinant4(_ matrix: [[Double]]) -> Double {
        var work = matrix
        var sign = 1.0
        var result = 1.0
        for column in 0..<4 {
            var pivot = column
            for row in (column + 1)..<4 where
                abs(work[row][column]) > abs(work[pivot][column]) {
                pivot = row
            }
            if work[pivot][column] == 0.0 { return 0.0 }
            if pivot != column {
                work.swapAt(pivot, column)
                sign = -sign
            }
            let value = work[column][column]
            result *= value
            if column < 3 {
                for row in (column + 1)..<4 {
                    let ratio = work[row][column] / value
                    for inner in (column + 1)..<4 {
                        work[row][inner] -= ratio * work[column][inner]
                    }
                }
            }
        }
        return sign * result
    }

    private static func basisDeterminant(
        _ u: KSWLVector,
        _ right: KSWLVector,
        _ up: KSWLVector,
        _ back: KSWLVector
    ) -> Double {
        determinant4([
            [u.x, u.y, u.z, u.w],
            [right.x, right.y, right.z, right.w],
            [up.x, up.y, up.z, up.w],
            [back.x, back.y, back.z, back.w],
        ])
    }

    private static func geometry(
        x: Double, y: Double, z: Double, spin: Double
    ) -> KSWLGeometry? {
        guard x.isFinite, y.isFinite, z.isFinite, spin.isFinite,
              abs(spin) < 1.0 else { return nil }
        let rho2 = x * x + y * y + z * z
        let b = rho2 - spin * spin
        let discriminant = hypot(b, 2.0 * spin * z)
        guard discriminant > 0.0, discriminant.isFinite else { return nil }
        let r2: Double
        if b >= 0.0 {
            r2 = 0.5 * (b + discriminant)
        } else {
            let numerator = 2.0 * spin * spin * z * z
            let denominator = discriminant - b
            guard numerator != 0.0, denominator > 0.0 else { return nil }
            r2 = numerator / denominator
        }
        guard r2 > 0.0, r2.isFinite else { return nil }
        let r = sqrt(r2)
        let gradR2 = SIMD3<Double>(
            2.0 * x * r2 / discriminant,
            2.0 * y * r2 / discriminant,
            2.0 * z * (r2 + spin * spin) / discriminant
        )
        let dr = gradR2 / (2.0 * r)
        let s = r2 + spin * spin
        let nxNumerator = r * x + spin * y
        let nyNumerator = r * y - spin * x
        let n = SIMD3<Double>(
            nxNumerator / s,
            nyNumerator / s,
            z / r
        )
        var dn: [SIMD3<Double>] = []
        dn.reserveCapacity(3)
        for axis in 0..<3 {
            let dx = axis == 0 ? 1.0 : 0.0
            let dy = axis == 1 ? 1.0 : 0.0
            let dz = axis == 2 ? 1.0 : 0.0
            let dNXNumerator = dr[axis] * x + r * dx + spin * dy
            let dNYNumerator = dr[axis] * y + r * dy - spin * dx
            let dNX = (dNXNumerator * s - nxNumerator * gradR2[axis]) /
                (s * s)
            let dNY = (dNYNumerator * s - nyNumerator * gradR2[axis]) /
                (s * s)
            let dNZ = dz / r - z * dr[axis] / r2
            dn.append(SIMD3<Double>(dNX, dNY, dNZ))
        }
        let denominator = r2 * r2 + spin * spin * z * z
        guard denominator > 0.0, denominator.isFinite else { return nil }
        let factor = 2.0 * r * r2 / denominator
        var df = SIMD3<Double>.zero
        for axis in 0..<3 {
            let dz = axis == 2 ? 1.0 : 0.0
            let dDenominator =
                2.0 * r2 * gradR2[axis] + 2.0 * spin * spin * z * dz
            df[axis] = factor * (
                3.0 * dr[axis] / r - dDenominator / denominator
            )
        }

        let lCov = KSWLVector(1.0, n.x, n.y, n.z)
        let lCon = KSWLVector(-1.0, n.x, n.y, n.z)
        let eta = [-1.0, 1.0, 1.0, 1.0]
        var metric = Array(
            repeating: Array(repeating: 0.0, count: 4), count: 4
        )
        var inverse = metric
        for mu in 0..<4 {
            for nu in mu..<4 {
                let flat = mu == nu ? eta[mu] : 0.0
                let cov = flat + factor * lCov[mu] * lCov[nu]
                let inv = flat - factor * lCon[mu] * lCon[nu]
                metric[mu][nu] = cov
                metric[nu][mu] = cov
                inverse[mu][nu] = inv
                inverse[nu][mu] = inv
            }
        }
        guard factor.isFinite, finite(lCov), finite(lCon),
              (0..<3).allSatisfy({
                  dr[$0].isFinite && df[$0].isFinite &&
                      dn[$0].x.isFinite && dn[$0].y.isFinite &&
                      dn[$0].z.isFinite
              }) else { return nil }
        return KSWLGeometry(
            r: r, factor: factor, n: n, dr: dr, df: df, dn: dn,
            metric: metric, inverse: inverse
        )
    }

    private static func twoHamiltonian(
        _ state: KSWLState, _ geometry: KSWLGeometry
    ) -> Double {
        let spatial = SIMD3<Double>(state.p.y, state.p.z, state.p.w)
        let lDotP = -state.p.x + dot3(geometry.n, spatial)
        return -state.p.x * state.p.x + dot3(spatial, spatial) -
            geometry.factor * lDotP * lDotP
    }

    private static func connection(
        _ geometry: KSWLGeometry
    ) -> [[[Double]]] {
        var derivative = Array(
            repeating: Array(
                repeating: Array(repeating: 0.0, count: 4), count: 4
            ),
            count: 4
        )
        let l = KSWLVector(
            1.0, geometry.n.x, geometry.n.y, geometry.n.z
        )
        for axis in 0..<3 {
            let dl = KSWLVector(
                0.0,
                geometry.dn[axis].x,
                geometry.dn[axis].y,
                geometry.dn[axis].z
            )
            for mu in 0..<4 {
                for nu in 0..<4 {
                    derivative[axis + 1][mu][nu] =
                        geometry.df[axis] * l[mu] * l[nu] +
                        geometry.factor * dl[mu] * l[nu] +
                        geometry.factor * l[mu] * dl[nu]
                }
            }
        }
        var result = derivative
        for mu in 0..<4 {
            for alpha in 0..<4 {
                for beta in 0..<4 {
                    var value = 0.0
                    for nu in 0..<4 {
                        value += 0.5 * geometry.inverse[mu][nu] * (
                            derivative[alpha][nu][beta] +
                            derivative[beta][nu][alpha] -
                            derivative[nu][alpha][beta]
                        )
                    }
                    result[mu][alpha][beta] = value
                }
            }
        }
        return result
    }

    private static func rhs(
        _ state: KSWLState, spin: Double
    ) -> KSWLDerivative? {
        guard finite(state),
              let geometry = geometry(
                x: state.x.y, y: state.x.z, z: state.x.w, spin: spin
              ) else { return nil }
        let u = matVec(geometry.inverse, state.p)
        let spatialP = SIMD3<Double>(state.p.y, state.p.z, state.p.w)
        let lDotP = -state.p.x + dot3(geometry.n, spatialP)
        let derivativeDotP = SIMD3<Double>(
            dot3(geometry.dn[0], spatialP),
            dot3(geometry.dn[1], spatialP),
            dot3(geometry.dn[2], spatialP)
        )
        let spatialDP =
            0.5 * geometry.df * (lDotP * lDotP) +
            geometry.factor * lDotP * derivativeDotP
        let dp = KSWLVector(0.0, spatialDP.x, spatialDP.y, spatialDP.z)
        let gamma = connection(geometry)

        func transport(_ axis: KSWLVector) -> KSWLVector {
            var result = KSWLVector.zero
            for mu in 0..<4 {
                var value = 0.0
                for alpha in 0..<4 {
                    for beta in 0..<4 {
                        value -= gamma[mu][alpha][beta] *
                            u[alpha] * axis[beta]
                    }
                }
                result[mu] = value
            }
            return result
        }

        let result = KSWLDerivative(
            x: u,
            p: dp,
            right: transport(state.right),
            up: transport(state.up),
            back: transport(state.back)
        )
        return finite(result) ? result : nil
    }

    private static func weighted(
        _ base: KSWLState,
        step: Double,
        terms: [(Double, KSWLDerivative)]
    ) -> KSWLState {
        var result = base
        for (weight, derivative) in terms {
            let scale = step * weight
            result.x += scale * derivative.x
            result.p += scale * derivative.p
            result.right += scale * derivative.right
            result.up += scale * derivative.up
            result.back += scale * derivative.back
        }
        return result
    }

    private static func subtract(
        _ left: KSWLState, _ right: KSWLState
    ) -> KSWLState {
        KSWLState(
            x: left.x - right.x,
            p: left.p - right.p,
            right: left.right - right.right,
            up: left.up - right.up,
            back: left.back - right.back
        )
    }

    private static func dp54(
        _ state: KSWLState, step: Double, spin: Double
    ) -> (fifth: KSWLState, fourth: KSWLState, error: KSWLState)? {
        guard let k1 = rhs(state, spin: spin),
              let k2 = rhs(
                weighted(state, step: step, terms: [(1.0 / 5.0, k1)]),
                spin: spin
              ),
              let k3 = rhs(
                weighted(state, step: step, terms: [
                    (3.0 / 40.0, k1), (9.0 / 40.0, k2),
                ]),
                spin: spin
              ),
              let k4 = rhs(
                weighted(state, step: step, terms: [
                    (44.0 / 45.0, k1),
                    (-56.0 / 15.0, k2),
                    (32.0 / 9.0, k3),
                ]),
                spin: spin
              ),
              let k5 = rhs(
                weighted(state, step: step, terms: [
                    (19372.0 / 6561.0, k1),
                    (-25360.0 / 2187.0, k2),
                    (64448.0 / 6561.0, k3),
                    (-212.0 / 729.0, k4),
                ]),
                spin: spin
              ),
              let k6 = rhs(
                weighted(state, step: step, terms: [
                    (9017.0 / 3168.0, k1),
                    (-355.0 / 33.0, k2),
                    (46732.0 / 5247.0, k3),
                    (49.0 / 176.0, k4),
                    (-5103.0 / 18656.0, k5),
                ]),
                spin: spin
              ) else { return nil }
        let fifth = weighted(state, step: step, terms: [
            (35.0 / 384.0, k1),
            (500.0 / 1113.0, k3),
            (125.0 / 192.0, k4),
            (-2187.0 / 6784.0, k5),
            (11.0 / 84.0, k6),
        ])
        guard let k7 = rhs(fifth, spin: spin) else { return nil }
        let fourth = weighted(state, step: step, terms: [
            (5179.0 / 57600.0, k1),
            (7571.0 / 16695.0, k3),
            (393.0 / 640.0, k4),
            (-92097.0 / 339200.0, k5),
            (187.0 / 2100.0, k6),
            (1.0 / 40.0, k7),
        ])
        return (fifth, fourth, subtract(fifth, fourth))
    }

    private static func errorNorm(
        base: KSWLState, candidate: KSWLState, error: KSWLState
    ) -> Double {
        let triples = [
            (base.x, candidate.x, error.x),
            (base.p, candidate.p, error.p),
            (base.right, candidate.right, error.right),
            (base.up, candidate.up, error.up),
            (base.back, candidate.back, error.back),
        ]
        var maximum = 0.0
        for (left, right, delta) in triples {
            for lane in 0..<4 {
                let scale = atol + rtol * max(abs(left[lane]), abs(right[lane]))
                maximum = max(maximum, abs(delta[lane]) / scale)
            }
        }
        return maximum
    }

    private static func radius(_ state: KSWLState, spin: Double) -> Double? {
        geometry(
            x: state.x.y, y: state.x.z, z: state.x.w, spin: spin
        )?.r
    }

    private static func radialVelocity(
        _ state: KSWLState, spin: Double
    ) -> Double? {
        guard let geometry = geometry(
            x: state.x.y, y: state.x.z, z: state.x.w, spin: spin
        ), let derivative = rhs(state, spin: spin) else { return nil }
        return geometry.dr.x * derivative.x.y +
            geometry.dr.y * derivative.x.z +
            geometry.dr.z * derivative.x.w
    }

    private static func projectedAxis(
        metric: [[Double]],
        u: KSWLVector,
        seed: KSWLVector,
        prior: [KSWLVector]
    ) -> KSWLVector? {
        var value = seed + metricDot(metric, seed, u) * u
        for axis in prior {
            value -= metricDot(metric, value, axis) * axis
        }
        let norm2 = metricDot(metric, value, value)
        guard norm2 > 0.0, norm2.isFinite else { return nil }
        return value / sqrt(norm2)
    }

    private static func initialState(spin: Double) -> KSWLState? {
        guard let geometry = geometry(
            x: rStart, y: spin, z: 0.0, spin: spin
        ) else { return nil }
        let gradient = geometry.dr

        func state(radialCovector: Double) -> KSWLState {
            KSWLState(
                x: KSWLVector(0.0, rStart, spin, 0.0),
                p: KSWLVector(
                    -1.0,
                    radialCovector * gradient.x,
                    radialCovector * gradient.y,
                    radialCovector * gradient.z
                ),
                right: .zero,
                up: .zero,
                back: .zero
            )
        }

        let c = twoHamiltonian(state(radialCovector: 0.0), geometry) + 1.0
        let plus = twoHamiltonian(state(radialCovector: 1.0), geometry) + 1.0
        let minus = twoHamiltonian(state(radialCovector: -1.0), geometry) + 1.0
        let aa = 0.5 * (plus + minus - 2.0 * c)
        let bb = 0.5 * (plus - minus)
        let discriminant = bb * bb - 4.0 * aa * c
        guard aa != 0.0, discriminant >= 0.0,
              discriminant.isFinite else { return nil }
        let squareRoot = sqrt(discriminant)
        let q = -0.5 * (bb + (bb >= 0.0 ? squareRoot : -squareRoot))
        guard q != 0.0 else { return nil }
        let roots = [q / aa, c / q]
        var selected: KSWLState?
        for root in roots {
            let candidate = state(radialCovector: root)
            if let dr = radialVelocity(candidate, spin: spin), dr < 0.0 {
                if selected != nil { return nil }
                selected = candidate
            }
        }
        guard var result = selected,
              let derivative = rhs(result, spin: spin) else { return nil }
        let u = derivative.x
        var axes: [KSWLVector] = []
        for seed in [
            KSWLVector(0.0, -spin, rStart, 0.0),
            KSWLVector(0.0, 0.0, 0.0, 1.0),
            KSWLVector(0.0, 1.0, 0.0, 0.0),
        ] {
            guard let axis = projectedAxis(
                metric: geometry.metric, u: u, seed: seed, prior: axes
            ) else { return nil }
            axes.append(axis)
        }
        result.right = axes[0]
        result.up = axes[1]
        result.back = axes[2]
        guard let quality = quality(result, spin: spin),
              quality.handedness > 0.0,
              quality.gramMax <= 5.0e-11,
              abs(quality.twoHPlusOne) <= 5.0e-12,
              quality.futureSliceGamma > 0.0 else { return nil }
        return result
    }

    private static func carterQ(
        _ state: KSWLState, geometry: KSWLGeometry, spin: Double
    ) -> Double {
        let cosine = state.x.w / geometry.r
        let sine2 = max(1.0 - cosine * cosine, 1.0e-300)
        let sine = sqrt(sine2)
        let pTheta =
            (state.p.y * state.x.y + state.p.z * state.x.z) *
                (cosine / sine) -
            state.p.w * geometry.r * sine
        let energy = -state.p.x
        let lz = state.x.y * state.p.z - state.x.z * state.p.y
        return pTheta * pTheta + cosine * cosine * (
            spin * spin * (1.0 - energy * energy) + lz * lz / sine2
        )
    }

    private static func quality(
        _ state: KSWLState, spin: Double
    ) -> KSWLQuality? {
        guard let geometry = geometry(
            x: state.x.y, y: state.x.z, z: state.x.w, spin: spin
        ), let derivative = rhs(state, spin: spin) else { return nil }
        let u = derivative.x
        let basis = [u, state.right, state.up, state.back]
        var gram = 0.0
        for row in 0..<4 {
            for column in 0..<4 {
                let expected =
                    row == 0 && column == 0 ? -1.0 :
                    (row == column ? 1.0 : 0.0)
                gram = max(
                    gram,
                    abs(
                        metricDot(
                            geometry.metric, basis[row], basis[column]
                        ) - expected
                    )
                )
            }
        }
        let metricDeterminant = determinant4(geometry.metric)
        guard metricDeterminant < 0.0, metricDeterminant.isFinite else {
            return nil
        }
        let handedness =
            sqrt(-metricDeterminant) *
            basisDeterminant(u, state.right, state.up, state.back)
        let lz = state.x.y * state.p.z - state.x.z * state.p.y
        let alpha = 1.0 / sqrt(1.0 + geometry.factor)
        return KSWLQuality(
            radius: geometry.r,
            twoHPlusOne: twoHamiltonian(state, geometry) + 1.0,
            lz: lz,
            carterQ: carterQ(state, geometry: geometry, spin: spin),
            uNormPlusOne: metricDot(geometry.metric, u, u) + 1.0,
            gramMax: gram,
            handedness: handedness,
            futureSliceGamma: alpha * u.x
        )
    }

    private static func refineEvent(
        fixedLeft: KSWLState,
        leftTau: Double,
        rightState: KSWLState,
        rightTau: Double,
        targetRadius: Double,
        spin: Double
    ) -> KSWLEvent? {
        guard let leftRadius = radius(fixedLeft, spin: spin),
              let rightRadius = radius(rightState, spin: spin) else {
            return nil
        }
        var lo = leftTau
        var hi = rightTau
        var fLo = leftRadius - targetRadius
        var fHi = rightRadius - targetRadius
        guard lo < hi, fLo > 0.0, fHi <= 0.0 else { return nil }
        for _ in 0..<96 {
            if hi - lo <= eventBracketTarget { break }
            let middleTau = 0.5 * (lo + hi)
            guard let trial = dp54(
                fixedLeft, step: middleTau - leftTau, spin: spin
            ), let middleRadius = radius(trial.fifth, spin: spin) else {
                return nil
            }
            let fMiddle = middleRadius - targetRadius
            if fMiddle > 0.0 {
                lo = middleTau
                fLo = fMiddle
            } else {
                hi = middleTau
                fHi = fMiddle
            }
        }
        guard fLo >= 0.0, fHi <= 0.0 else { return nil }
        let rootTau = 0.5 * (lo + hi)
        guard let root = dp54(
            fixedLeft, step: rootTau - leftTau, spin: spin
        )?.fifth, let rootRadius = radius(root, spin: spin) else {
            return nil
        }
        return KSWLEvent(
            tau: rootTau,
            state: root,
            bracketWidth: hi - lo,
            radiusResidual: abs(rootRadius - targetRadius)
        )
    }

    private static func integrate(spin: Double) -> KSWLIntegration? {
        guard let initial = initialState(spin: spin),
              let initialQuality = quality(initial, spin: spin) else {
            return nil
        }
        let rPlus = 1.0 + sqrt(1.0 - spin * spin)
        let insideRadius = rPlus - insideDepth
        guard insideRadius > 0.0 else { return nil }
        var state = initial
        var tau = 0.0
        var step = min(0.01, maxStep)
        var accepted = 0
        var rejected = 0
        var horizon: KSWLEvent?
        var inside: KSWLEvent?
        var maxHamiltonian = abs(initialQuality.twoHPlusOne)
        var maxGram = initialQuality.gramMax
        var maxOrientation = abs(initialQuality.handedness - 1.0)

        func accumulate(_ candidate: KSWLState) -> Bool {
            guard let value = quality(candidate, spin: spin) else {
                return false
            }
            maxHamiltonian = max(
                maxHamiltonian, abs(value.twoHPlusOne)
            )
            maxGram = max(maxGram, value.gramMax)
            maxOrientation = max(
                maxOrientation, abs(value.handedness - 1.0)
            )
            return value.futureSliceGamma > 0.0 &&
                value.handedness > 0.0 &&
                abs(value.lz) <= 2.0e-9 &&
                abs(value.carterQ) <= 2.0e-9
        }

        while inside == nil {
            guard accepted < maxAcceptedSteps,
                  rejected <= maxRejectedSteps,
                  step >= 1.0e-13,
                  tau + step <= 64.0,
                  let trial = dp54(state, step: step, spin: spin) else {
                return nil
            }
            let norm = errorNorm(
                base: state, candidate: trial.fifth, error: trial.error
            )
            guard norm.isFinite else { return nil }
            if norm > 1.0 {
                rejected += 1
                step *= max(0.1, min(0.5, 0.9 * pow(norm, -0.2)))
                continue
            }
            guard let currentRadius = radius(state, spin: spin),
                  let nextRadius = radius(trial.fifth, spin: spin),
                  nextRadius < currentRadius else { return nil }
            let nextTau = tau + step
            accepted += 1
            guard accumulate(trial.fifth) else { return nil }
            if horizon == nil, currentRadius > rPlus, nextRadius <= rPlus {
                horizon = refineEvent(
                    fixedLeft: state,
                    leftTau: tau,
                    rightState: trial.fifth,
                    rightTau: nextTau,
                    targetRadius: rPlus,
                    spin: spin
                )
                guard let horizon, accumulate(horizon.state) else { return nil }
            }
            if currentRadius > insideRadius, nextRadius <= insideRadius {
                inside = refineEvent(
                    fixedLeft: state,
                    leftTau: tau,
                    rightState: trial.fifth,
                    rightTau: nextTau,
                    targetRadius: insideRadius,
                    spin: spin
                )
                guard let inside, accumulate(inside.state) else { return nil }
                break
            }
            state = trial.fifth
            tau = nextTau
            let factor = norm == 0.0
                ? 5.0 : max(0.2, min(5.0, 0.9 * pow(norm, -0.2)))
            step = min(maxStep, step * factor)
        }
        guard let horizon, let inside,
              let horizonQuality = quality(horizon.state, spin: spin),
              let insideQuality = quality(inside.state, spin: spin),
              horizon.bracketWidth <= 1.0e-12,
              horizon.radiusResidual <= 2.0e-10,
              rPlus - insideQuality.radius >= insideDepth - 2.0e-10,
              maxHamiltonian <= 3.0e-10,
              maxGram <= 1.0e-9,
              maxOrientation <= 1.0e-9 else { return nil }
        return KSWLIntegration(
            spin: spin,
            initial: initial,
            horizon: horizon,
            inside: inside,
            initialQuality: initialQuality,
            horizonQuality: horizonQuality,
            insideQuality: insideQuality,
            maxHamiltonianDrift: maxHamiltonian,
            maxGramDrift: maxGram,
            maxOrientationDrift: maxOrientation,
            acceptedSteps: accepted,
            rejectedSteps: rejected
        )
    }

    private static func float4(_ value: KSWLVector) -> SIMD4<Float> {
        SIMD4<Float>(
            Float(value.x), Float(value.y), Float(value.z), Float(value.w)
        )
    }

    private static func packedGram(
        event: KSWLVector,
        u: KSWLVector,
        right: KSWLVector,
        up: KSWLVector,
        back: KSWLVector,
        spin: Double
    ) -> Double? {
        guard let geometry = geometry(
            x: event.y, y: event.z, z: event.w, spin: spin
        ) else { return nil }
        let basis = [u, right, up, back]
        var maximum = 0.0
        for row in 0..<4 {
            for column in 0..<4 {
                let expected =
                    row == 0 && column == 0 ? -1.0 :
                    (row == column ? 1.0 : 0.0)
                maximum = max(
                    maximum,
                    abs(
                        metricDot(
                            geometry.metric, basis[row], basis[column]
                        ) - expected
                    )
                )
            }
        }
        return maximum
    }

    private static func makeSample(
        integration: KSWLIntegration,
        spinIndex: Int,
        checkpoint: String,
        checkpointIndex: Int,
        tau: Double,
        state: KSWLState,
        quality: KSWLQuality
    ) -> (
        sample: ObserverWorldlineSampleKSV2,
        evidence: KSTimelikeWorldlineHostEvidenceV1,
        packedGram: Double
    )? {
        guard let derivative = rhs(state, spin: integration.spin) else {
            return nil
        }
        let observer = ObserverStateKSV2(
            header: SIMD4<UInt32>(2, 128, 0, 0),
            eventKS: float4(state.x),
            uKS: float4(derivative.x),
            rightKS: float4(state.right),
            upKS: float4(state.up),
            backKS: float4(state.back),
            scales: SIMD4<Float>(1, Float(integration.spin), 1, 1),
            diagnostics: SIMD4<Float>(
                Float(tau),
                Float(abs(quality.uNormPlusOne)),
                Float(quality.gramMax),
                Float(quality.handedness)
            )
        )
        let sample = ObserverWorldlineSampleKSV2(
            observer: observer,
            timing: SIMD4<Float>(
                Float(tau), Float(state.x.x), 0, 1
            ),
            indices: SIMD4<UInt32>(
                UInt32(spinIndex), UInt32(checkpointIndex), 1, 0
            )
        )
        let packedEvent = KSWLVector(
            Double(observer.eventKS.x), Double(observer.eventKS.y),
            Double(observer.eventKS.z), Double(observer.eventKS.w)
        )
        let packedU = KSWLVector(
            Double(observer.uKS.x), Double(observer.uKS.y),
            Double(observer.uKS.z), Double(observer.uKS.w)
        )
        let packedRight = KSWLVector(
            Double(observer.rightKS.x), Double(observer.rightKS.y),
            Double(observer.rightKS.z), Double(observer.rightKS.w)
        )
        let packedUp = KSWLVector(
            Double(observer.upKS.x), Double(observer.upKS.y),
            Double(observer.upKS.z), Double(observer.upKS.w)
        )
        let packedBack = KSWLVector(
            Double(observer.backKS.x), Double(observer.backKS.y),
            Double(observer.backKS.z), Double(observer.backKS.w)
        )
        guard let packedGram = packedGram(
            event: packedEvent,
            u: packedU,
            right: packedRight,
            up: packedUp,
            back: packedBack,
            spin: Double(observer.scales.y)
        ), packedGram <= 2.0e-5 else { return nil }
        let evidence = KSTimelikeWorldlineHostEvidenceV1(
            spin: integration.spin,
            spinIndex: spinIndex,
            checkpoint: checkpoint,
            checkpointIndex: checkpointIndex,
            tauM: tau,
            canonicalP: state.p,
            radiusM: quality.radius,
            twoHPlusOne: quality.twoHPlusOne,
            lz: quality.lz,
            carterQ: quality.carterQ,
            uNormPlusOne: quality.uNormPlusOne,
            gramMax: quality.gramMax,
            handedness: quality.handedness,
            futureSliceGamma: quality.futureSliceGamma,
            acceptedSteps: integration.acceptedSteps,
            rejectedSteps: integration.rejectedSteps
        )
        return (sample, evidence, packedGram)
    }

    private static func validateReadbackPath(_ path: String) {
        guard !path.isEmpty else { reject("readback path is empty") }
        guard !ObserverArtifactPathIdentity.containsParentTraversal(path) else {
            reject("--ks-observer-worldline-readback may not contain '..'")
        }
        let url = URL(fileURLWithPath: path)
        if FileManager.default.fileExists(atPath: path) {
            do {
                let values = try url.resourceValues(
                    forKeys: [.isRegularFileKey, .isSymbolicLinkKey]
                )
                guard values.isRegularFile == true,
                      values.isSymbolicLink != true else {
                    reject("existing readback target must be a regular non-symlink file")
                }
            } catch {
                reject("could not inspect existing readback target: \(error)")
            }
        }
        for option in ["--output", "--image-out"] where cliArguments.contains(option) {
            let other = stringArg(option, default: "")
            if !other.isEmpty,
               ObserverArtifactPathIdentity.comparisonKey(other) ==
                ObserverArtifactPathIdentity.comparisonKey(path) {
                reject("diagnostic readback must not alias a renderer output")
            }
        }
    }

    static func build() -> KSTimelikeWorldlineDiagnosticResolution? {
        let path = stringArg("--ks-observer-worldline-readback", default: "")
        guard !path.isEmpty else { return nil }
        validateReadbackPath(path)
        for incompatible in [
            "--observer-worldline",
            "--observer-worldline-readback",
            "--observer-slow-light-readback",
            "--grmhd-units-readback",
            "--serve",
        ] where cliArguments.contains(incompatible) {
            reject(
                "--ks-observer-worldline-readback cannot be combined with \(incompatible)"
            )
        }
        let unexpected = cliArguments.filter {
            $0.hasPrefix("--ks-observer-worldline-") &&
                $0 != "--ks-observer-worldline-readback"
        }
        guard unexpected.isEmpty else {
            reject("unknown KS observer diagnostic option \(unexpected)")
        }

        var integrations: [KSWLIntegration] = []
        integrations.reserveCapacity(spins.count)
        for spin in spins {
            guard let result = integrate(spin: spin) else {
                reject("binary64 integration failed closed for spin \(spin)")
            }
            integrations.append(result)
        }

        var samples: [ObserverWorldlineSampleKSV2] = []
        var evidence: [KSTimelikeWorldlineHostEvidenceV1] = []
        var maxPackedGram = 0.0
        for (spinIndex, integration) in integrations.enumerated() {
            let checkpoints: [(
                name: String, index: Int, tau: Double,
                state: KSWLState, quality: KSWLQuality
            )] = [
                (
                    "initial", 0, 0.0,
                    integration.initial, integration.initialQuality
                ),
                (
                    "outer-horizon", 1, integration.horizon.tau,
                    integration.horizon.state, integration.horizonQuality
                ),
                (
                    "inside-0.1M", 2, integration.inside.tau,
                    integration.inside.state, integration.insideQuality
                ),
            ]
            for checkpoint in checkpoints {
                guard let packed = makeSample(
                    integration: integration,
                    spinIndex: spinIndex,
                    checkpoint: checkpoint.name,
                    checkpointIndex: checkpoint.index,
                    tau: checkpoint.tau,
                    state: checkpoint.state,
                    quality: checkpoint.quality
                ) else {
                    reject(
                        "float32 packing failed closed for spin \(integration.spin) checkpoint \(checkpoint.name)"
                    )
                }
                samples.append(packed.sample)
                evidence.append(packed.evidence)
                maxPackedGram = max(maxPackedGram, packed.packedGram)
            }
        }
        guard samples.count == 15, evidence.count == samples.count else {
            reject("fixed diagnostic corpus must contain exactly 15 events")
        }
        let maxTau = evidence.map(\.tauM).max() ?? 0.0
        let maxHamiltonian = integrations.map(\.maxHamiltonianDrift).max() ?? 0.0
        let maxGram = integrations.map(\.maxGramDrift).max() ?? 0.0
        let maxOrientation =
            integrations.map(\.maxOrientationDrift).max() ?? 0.0
        let header = ObserverWorldlineHeaderKSV2(
            header: SIMD4<UInt32>(2, 64, 0, 0),
            layout: SIMD4<UInt32>(15, 5, 3, 160),
            properTime: SIMD4<Float>(0, Float(maxTau), 0, 0),
            diagnostics: SIMD4<Float>(
                Float(maxHamiltonian),
                Float(maxGram),
                Float(maxOrientation),
                Float(maxPackedGram)
            )
        )
        return KSTimelikeWorldlineDiagnosticResolution(
            header: header,
            samples: samples,
            evidence: evidence,
            readbackPath: path,
            maxHamiltonianDrift: maxHamiltonian,
            maxGramDrift: maxGram,
            maxOrientationDrift: maxOrientation,
            totalAcceptedSteps: integrations.map(\.acceptedSteps).reduce(0, +),
            totalRejectedSteps: integrations.map(\.rejectedSteps).reduce(0, +)
        )
    }
}
