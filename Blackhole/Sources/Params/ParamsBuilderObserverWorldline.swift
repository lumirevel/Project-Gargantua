import Foundation
import simd

/// Filesystem-aware identity used only to prove that independently published
/// observer and renderer artifacts cannot alias each other. Parent traversal
/// is rejected by the callers before this helper runs: Foundation
/// standardizes `symlink/..` lexically, which is not the POSIX path meaning.
enum ObserverArtifactPathIdentity {
    static func containsParentTraversal(_ path: String) -> Bool {
        NSString(string: path).pathComponents.contains("..")
    }

    static func comparisonKey(_ path: String) -> String {
        let url = URL(fileURLWithPath: path)
            .resolvingSymlinksInPath()
            .standardizedFileURL
        var probe = url
        var caseSensitive = false
        while true {
            if let values = try? probe.resourceValues(
                forKeys: [.volumeSupportsCaseSensitiveNamesKey]
            ), let supported = values.volumeSupportsCaseSensitiveNames {
                caseSensitive = supported
                break
            }
            let parent = probe.deletingLastPathComponent()
            if parent.path == probe.path { break }
            probe = parent
        }
        let normalized = url.path.decomposedStringWithCanonicalMapping
        if caseSensitive { return normalized }
        return normalized.folding(
            options: [.caseInsensitive],
            locale: Locale(identifier: "en_US_POSIX")
        )
    }
}

/// Host-only observer-attitude diagnostic.  This is deliberately outside the
/// packed observer/worldline ABI: it describes how the transported camera
/// triad differs from an instantaneous coordinate-seed triad in the *same*
/// local rest space, and therefore cannot change a primary ray or source term.
struct ObserverApparentRotationSampleV1: Codable {
    let eventIndex: Int
    let row: Int
    let shutterSample: Int
    let properTimeM: Double
    let transportedAxesInReferenceBasisRowMajor: [Double]
    let determinant: Double
    let so3Residual: Double
    let principalRelativeRotationAngleRadians: Double
    let viewMisalignmentRadians: Double
    let transportRefinementLocalTetradError: Double
    let packedAttitudeRestSpaceError: Double
    let combinedAttitudeErrorEstimate: Double
    let signedImageRollRadians: Double?
    let signedImageRollEstimatedNumericalUncertaintyRadians: Double?
    let signedImageRollUndefinedReason: String?
    let equatorialDiskNormalPositionAngleRadians: Double?
    let diskNormalProjectionNorm: Double?
    let diskNormalPositionAngleEstimatedNumericalUncertaintyRadians: Double?
    let diskNormalUndefinedReason: String?
}

struct ObserverApparentRotationSummaryV1: Codable {
    let schema: String
    let physicalInterpretation: String
    let referenceFrame: String
    let matrixConvention: String
    let imageRollConvention: String
    let diskNormalConvention: String
    let eventsEvaluated: Int
    let minimumDeterminant: Double
    let maximumDeterminant: Double
    let maximumSO3Residual: Double
    let maximumPackedAttitudeRestSpaceError: Double
    let maximumPrincipalRelativeRotationAngleRadians: Double
    let maximumViewMisalignmentRadians: Double
    let maximumAbsoluteSignedImageRollRadians: Double?
    let signedImageRollDefinedEvents: Int
    let signedImageRollUndefinedEvents: Int
    let diskNormalDefinedEvents: Int
    let diskNormalUndefinedEvents: Int
    let blackHoleSpinParameterHeldConstantBySchedule: Bool
    let observerScheduleMutationOfIntrinsicSourceParametersAllowed: Bool
    let intrinsicSourceIdentityDigestAvailable: Bool
    let storedOutsidePackedObserverABI: Bool
    let checkpointSelection: String
    let checkpoints: [ObserverApparentRotationSampleV1]
}

private typealias OWVector = SIMD4<Double>
private typealias OWTriad = [OWVector]

private enum OWMetricFamily {
    case schwarzschild
    case kerr
}

private enum OWPathKind {
    case staticCoordinate
    case circularGeodesic(direction: Double)
    case radialFreefallE1
    case acceleratedCircular(omega: Double)
}

private struct OWGeometry {
    let metric: [[Double]]
    let connection: [[[Double]]]
}

private struct OWState {
    let tau: Double
    let x: OWVector
    let u: OWVector
    let a: OWVector
    let geometry: OWGeometry
}

private struct OWDefinition {
    let family: OWMetricFamily
    let spin: Double
    let kind: OWPathKind
    let r0: Double
    let theta0: Double
    let phi0: Double
    let uTime0: Double
    let uPhi0: Double
    let transport: ObserverTransportMode
    let mode: ObserverFrameMode
    let stability: String
    let initialTriad: OWTriad
    let rollDegrees: Double
    let massSolar: Double
    let rgMeters: Double
    let tgSeconds: Double
}

private struct OWEventRequest {
    let row: Int
    let sample: Int
    let tauM: Double
    let weightM: Double
    let normalizedWeight: Double
}

struct ObserverWorldlineResolution {
    let header: ObserverWorldlineHeaderV1
    let samples: [ObserverWorldlineSampleV1]
    let accelerationsBL: [SIMD4<Double>]
    let initialState: ObserverStateV1
    let modeName: String
    let attitudeName: String
    let shutterName: String
    let sourceTimingName: String
    let slowLightPeriodicFixtureEnabled: Bool
    let stability: String
    let tauOpenSeconds: Double
    let tauCloseSeconds: Double
    let acquisitionEndSeconds: Double
    let rowDelaySeconds: Double
    let samplesPerRow: Int
    let transportSteps: Int
    let transportValidationSteps: Int
    let transportRefinementMax: Double
    let apparentRotation: ObserverApparentRotationSummaryV1
    let apparentRotationEventsForReadback: [ObserverApparentRotationSampleV1]
    let readbackPath: String
    let radianceOutPath: String
    let slowLightReadbackPath: String
}

/// Binary64 proper-time worldline and attitude construction for the production
/// shutter path.  No source or presentation parameter is changed here.  Every
/// packed event is consumed by a separate primary-ray trace in the direct-linear
/// Metal kernel.
enum ObserverWorldlineFactory {
    private static let maxScheduleBytes = 256 * 1024 * 1024
    private static let maxDiagnosticReadbackEstimatedBytes = 32 * 1024 * 1024
    // Pretty JSON currently measures about 2--3 KiB/event, but the cap uses a
    // deliberately larger allowance so additive diagnostic fields cannot
    // silently exceed the separately enforced 32 MiB serialized-data limit.
    private static let estimatedDiagnosticReadbackBytesPerEvent = 4_096
    private static let maxDiagnosticReadbackEvents =
        maxDiagnosticReadbackEstimatedBytes / estimatedDiagnosticReadbackBytesPerEvent
    private static let floatGramTolerance = 2.0e-5
    private static let doubleGramTolerance = 1.0e-10

    private static func reject(_ message: String) -> Never {
        fail("invalid observer worldline: \(message)", code: 2)
    }

    private static func dot(_ g: [[Double]], _ a: OWVector, _ b: OWVector) -> Double {
        g[0][0] * a.x * b.x
            + g[0][3] * (a.x * b.w + a.w * b.x)
            + g[1][1] * a.y * b.y
            + g[2][2] * a.z * b.z
            + g[3][3] * a.w * b.w
    }

    private static func metric(
        family: OWMetricFamily,
        spin: Double,
        r: Double,
        theta: Double,
        validateDomain: Bool = true
    ) -> [[Double]] {
        guard r.isFinite, theta.isFinite, spin.isFinite,
              theta > 0.0, theta < Double.pi else {
            reject("non-finite or singular Boyer-Lindquist event")
        }
        let s = sin(theta)
        let c = cos(theta)
        switch family {
        case .schwarzschild:
            if validateDomain && r <= 2.0 { reject("Schwarzschild BL worldline requires r > 2M") }
            let f = 1.0 - 2.0 / r
            return [
                [-f, 0, 0, 0],
                [0, 1.0 / f, 0, 0],
                [0, 0, r * r, 0],
                [0, 0, 0, r * r * s * s],
            ]
        case .kerr:
            guard abs(spin) < 1.0 else { reject("Kerr spin must satisfy |chi| < 1") }
            let horizon = 1.0 + sqrt(1.0 - spin * spin)
            if validateDomain && r <= horizon { reject("Kerr BL worldline requires r > r_+") }
            let sigma = r * r + spin * spin * c * c
            let delta = r * r - 2.0 * r + spin * spin
            let bigA = pow(r * r + spin * spin, 2.0) - spin * spin * delta * s * s
            let gtt = -(1.0 - 2.0 * r / sigma)
            let gtp = -2.0 * spin * r * s * s / sigma
            return [
                [gtt, 0, 0, gtp],
                [0, sigma / delta, 0, 0],
                [0, 0, sigma, 0],
                [gtp, 0, 0, bigA * s * s / sigma],
            ]
        }
    }

    private static func inverseMetric(_ g: [[Double]]) -> [[Double]] {
        let determinant = g[0][0] * g[3][3] - g[0][3] * g[0][3]
        guard determinant.isFinite, abs(determinant) > 1.0e-30,
              g[1][1] > 0.0, g[2][2] > 0.0 else {
            reject("observer metric is singular or has an unsupported signature")
        }
        var inverse = Array(repeating: Array(repeating: 0.0, count: 4), count: 4)
        inverse[0][0] = g[3][3] / determinant
        inverse[0][3] = -g[0][3] / determinant
        inverse[3][0] = inverse[0][3]
        inverse[3][3] = g[0][0] / determinant
        inverse[1][1] = 1.0 / g[1][1]
        inverse[2][2] = 1.0 / g[2][2]
        return inverse
    }

    private static func geometry(
        family: OWMetricFamily,
        spin: Double,
        r: Double,
        theta: Double
    ) -> OWGeometry {
        let g = metric(family: family, spin: spin, r: r, theta: theta)
        let inverse = inverseMetric(g)
        var derivatives = Array(
            repeating: Array(repeating: Array(repeating: 0.0, count: 4), count: 4),
            count: 4
        )
        let horizon = family == .schwarzschild
            ? 2.0
            : 1.0 + sqrt(max(1.0 - spin * spin, 0.0))
        let hr = min(1.0e-4 * max(r, 1.0), max((r - horizon) * 0.08, 1.0e-8))
        let ht = min(1.0e-5, max(min(theta, Double.pi - theta) * 0.08, 1.0e-8))
        for coordinate in 1...2 {
            let h = coordinate == 1 ? hr : ht
            func shifted(_ multiplier: Double) -> [[Double]] {
                metric(
                    family: family,
                    spin: spin,
                    r: coordinate == 1 ? r + multiplier * h : r,
                    theta: coordinate == 2 ? theta + multiplier * h : theta,
                    validateDomain: false
                )
            }
            let mm = shifted(-2.0)
            let m = shifted(-1.0)
            let p = shifted(1.0)
            let pp = shifted(2.0)
            for i in 0..<4 {
                for j in 0..<4 {
                    derivatives[coordinate][i][j] =
                        (mm[i][j] - 8.0 * m[i][j] + 8.0 * p[i][j] - pp[i][j]) / (12.0 * h)
                }
            }
        }
        var gamma = Array(
            repeating: Array(repeating: Array(repeating: 0.0, count: 4), count: 4),
            count: 4
        )
        for mu in 0..<4 {
            for alpha in 0..<4 {
                for beta in 0..<4 {
                    var value = 0.0
                    for nu in 0..<4 {
                        value += 0.5 * inverse[mu][nu]
                            * (derivatives[alpha][nu][beta]
                               + derivatives[beta][nu][alpha]
                               - derivatives[nu][alpha][beta])
                    }
                    gamma[mu][alpha][beta] = value
                }
            }
        }
        return OWGeometry(metric: g, connection: gamma)
    }

    private static func connectionAcceleration(_ geometry: OWGeometry, _ u: OWVector) -> OWVector {
        var result = OWVector.zero
        for mu in 0..<4 {
            var value = 0.0
            for alpha in 0..<4 {
                for beta in 0..<4 {
                    value += geometry.connection[mu][alpha][beta] * u[alpha] * u[beta]
                }
            }
            result[mu] = value
        }
        return result
    }

    private static func determinant(_ matrix: [[Double]]) -> Double {
        var work = matrix
        var value = 1.0
        var sign = 1.0
        for column in 0..<4 {
            var pivot = column
            for row in (column + 1)..<4 where abs(work[row][column]) > abs(work[pivot][column]) {
                pivot = row
            }
            if abs(work[pivot][column]) <= 1.0e-300 { return 0.0 }
            if pivot != column { work.swapAt(pivot, column); sign = -sign }
            let divisor = work[column][column]
            value *= divisor
            for row in (column + 1)..<4 {
                let factor = work[row][column] / divisor
                for j in (column + 1)..<4 { work[row][j] -= factor * work[column][j] }
            }
        }
        return sign * value
    }

    private static func tetradQuality(
        state: OWState,
        triad: OWTriad
    ) -> (gram: Double, orientation: Double) {
        let basis = [state.u] + triad
        var gram = 0.0
        for i in 0..<4 {
            for j in 0..<4 {
                let expected = i == j ? (i == 0 ? -1.0 : 1.0) : 0.0
                gram = max(gram, abs(dot(state.geometry.metric, basis[i], basis[j]) - expected))
            }
        }
        let columns = (0..<4).map { row in (0..<4).map { column in basis[column][row] } }
        let detG = determinant(state.geometry.metric)
        guard detG < 0.0 else { reject("observer metric does not have (-,+,+,+) signature") }
        return (gram, sqrt(-detG) * determinant(columns))
    }

    private static func normalizedSpatialSeed(
        _ seed: OWVector,
        u: OWVector,
        prior: OWTriad,
        metric g: [[Double]]
    ) -> OWVector {
        var value = seed + dot(g, seed, u) * u
        for axis in prior { value -= dot(g, value, axis) * axis }
        let norm2 = dot(g, value, value)
        guard norm2.isFinite, norm2 > 1.0e-20 else { reject("camera-axis seed is degenerate") }
        return value / sqrt(norm2)
    }

    private static func initialTriad(
        u: OWVector,
        geometry: OWGeometry,
        rollDegrees: Double,
        radialMotion: Bool
    ) -> OWTriad {
        var triad: OWTriad
        if radialMotion {
            triad = []
            triad.append(normalizedSpatialSeed(OWVector(0, 0, 0, 1), u: u, prior: triad, metric: geometry.metric))
            triad.append(normalizedSpatialSeed(OWVector(0, 0, -1, 0), u: u, prior: triad, metric: geometry.metric))
            triad.append(normalizedSpatialSeed(OWVector(0, 1, 0, 0), u: u, prior: triad, metric: geometry.metric))
        } else {
            // Match ObserverStateFactory's single-event operation order so the
            // zero-duration shutter is byte-for-byte backward compatible.
            let radial = OWVector(0, 1.0 / sqrt(geometry.metric[1][1]), 0, 0)
            let up = OWVector(0, 0, -1.0 / sqrt(geometry.metric[2][2]), 0)
            let phiSeed = OWVector(0, 0, 0, 1)
            let projected = phiSeed + dot(geometry.metric, phiSeed, u) * u
            let right = projected / sqrt(dot(geometry.metric, projected, projected))
            triad = [right, up, radial]
        }
        let roll = rollDegrees * Double.pi / 180.0
        let right = cos(roll) * triad[0] + sin(roll) * triad[1]
        let up = -sin(roll) * triad[0] + cos(roll) * triad[1]
        triad[0] = right
        triad[1] = up
        return triad
    }

    private static func iscoRadius(spin: Double, direction: Double) -> Double {
        let z1 = 1.0 + pow(1.0 - spin * spin, 1.0 / 3.0)
            * (pow(1.0 + spin, 1.0 / 3.0) + pow(1.0 - spin, 1.0 / 3.0))
        let z2 = sqrt(3.0 * spin * spin + z1 * z1)
        let aligned = spin == 0.0 || direction * spin > 0.0
        return 3.0 + z2 + (aligned ? -1.0 : 1.0)
            * sqrt(max((3.0 - z1) * (3.0 + z1 + 2.0 * z2), 0.0))
    }

    private static func makeDefinition(
        modeName: String,
        metricName: String,
        spin: Double,
        massKg: Double,
        rsMeters: Double,
        camPosMeters: SIMD3<Float>,
        rollDegrees: Double
    ) -> OWDefinition {
        let family: OWMetricFamily = (metricName == "kerr" && spin != 0.0) ? .kerr : .schwarzschild
        let physicalSpin = family == .kerr ? spin : 0.0
        let rg = 0.5 * rsMeters
        let camera = SIMD3<Double>(Double(camPosMeters.x), Double(camPosMeters.y), Double(camPosMeters.z))
        let radiusMeters = simd_length(camera)
        guard radiusMeters.isFinite, radiusMeters > 0.0, rg.isFinite, rg > 0.0 else {
            reject("camera position and mass scale must be finite and positive")
        }
        let r = radiusMeters / rg
        let theta = acos(max(-1.0, min(1.0, camera.z / radiusMeters)))
        let phi = atan2(camera.y, camera.x)
        let rho = hypot(camera.x, camera.y)
        if rho <= 1.0e-8 * radiusMeters {
            reject("moving worldlines currently require an off-axis regular BL camera event")
        }
        let geo = geometry(family: family, spin: physicalSpin, r: r, theta: theta)
        let kind: OWPathKind
        let transport: ObserverTransportMode
        let mode: ObserverFrameMode
        let omega: Double
        let stability: String
        switch modeName {
        case "static":
            kind = .staticCoordinate
            transport = .fermiWalker
            mode = .staticCoordinate
            omega = 0.0
            stability = "accelerated"
            guard geo.metric[0][0] < 0.0 else {
                reject("static worldline is unavailable on or inside the stationary-limit surface")
            }
        case "circular-prograde", "circular-retrograde":
            guard abs(theta - 0.5 * Double.pi) <= 1.0e-6 else {
                reject("circular geodesic worldlines require --camZ 0")
            }
            let prograde = modeName == "circular-prograde"
            let aligned = physicalSpin >= 0.0 ? 1.0 : -1.0
            let direction = physicalSpin == 0.0
                ? (prograde ? 1.0 : -1.0)
                : (prograde ? aligned : -aligned)
            omega = direction / (pow(r, 1.5) + direction * physicalSpin)
            kind = .circularGeodesic(direction: direction)
            transport = .parallel
            mode = prograde ? .circularPrograde : .circularRetrograde
            let risco = family == .schwarzschild ? 6.0 : iscoRadius(spin: physicalSpin, direction: direction)
            stability = abs(r - risco) <= 2.0e-6 ? "marginal" : (r > risco ? "stable" : "unstable")
        case "freefall", "radial-freefall", "radial-freefall-e1":
            guard family == .schwarzschild else {
                reject("the reference-compatible E=1 radial freefall constructor is Schwarzschild-only")
            }
            guard r > 2.05 else { reject("radial freefall must start outside r=2.05M in the BL production chart") }
            kind = .radialFreefallE1
            transport = .parallel
            mode = .radialFreefall
            omega = 0.0
            stability = "geodesic-infall-E1"
        case "accelerated", "accelerated-circular", "custom-accelerated":
            omega = doubleArg("--observer-worldline-omega", default: 0.0)
            guard omega.isFinite else { reject("--observer-worldline-omega must be finite in dphi/dt [1/M]") }
            kind = .acceleratedCircular(omega: omega)
            transport = .fermiWalker
            mode = .customCircularAccelerated
            stability = "accelerated"
        default:
            reject("--observer-worldline must be off, static, circular-prograde, circular-retrograde, freefall, or accelerated")
        }
        let norm = -(geo.metric[0][0] + 2.0 * omega * geo.metric[0][3] + omega * omega * geo.metric[3][3])
        let u: OWVector
        let uTime: Double
        let uPhi: Double
        if caseRadialFreefall(kind) {
            let f = 1.0 - 2.0 / r
            u = OWVector(1.0 / f, -sqrt(2.0 / r), 0.0, 0.0)
            uTime = u.x
            uPhi = 0.0
        } else {
            guard norm.isFinite, norm > 0.0 else { reject("requested stationary worldline tangent is not timelike") }
            uTime = 1.0 / sqrt(norm)
            uPhi = omega * uTime
            u = OWVector(uTime, 0.0, 0.0, uPhi)
        }
        let triad = initialTriad(
            u: u,
            geometry: geo,
            rollDegrees: rollDegrees,
            radialMotion: caseRadialFreefall(kind)
        )
        let initial = OWState(tau: 0.0, x: OWVector(0, r, theta, phi), u: u, a: .zero, geometry: geo)
        let quality = tetradQuality(state: initial, triad: triad)
        guard abs(dot(geo.metric, u, u) + 1.0) <= 2.0e-10,
              quality.gram <= 2.0e-10, quality.orientation > 0.0 else {
            reject("initial worldline tetrad failed metric normalization")
        }
        let solarMassKg = 1.98847e30
        return OWDefinition(
            family: family,
            spin: physicalSpin,
            kind: kind,
            r0: r,
            theta0: theta,
            phi0: phi,
            uTime0: uTime,
            uPhi0: uPhi,
            transport: transport,
            mode: mode,
            stability: stability,
            initialTriad: triad,
            rollDegrees: rollDegrees,
            massSolar: massKg / solarMassKg,
            rgMeters: rg,
            tgSeconds: rg / 299_792_458.0
        )
    }

    private static func caseRadialFreefall(_ kind: OWPathKind) -> Bool {
        if case .radialFreefallE1 = kind { return true }
        return false
    }

    private static func freefallAdvancedPrimitive(_ s: Double) -> Double {
        4.0 * (log((1.0 + s) / s) - 1.0 / s + 0.5 / (s * s) - 1.0 / (3.0 * s * s * s))
    }

    private static func state(_ definition: OWDefinition, tau: Double) -> OWState {
        guard tau.isFinite, tau >= 0.0 else { reject("worldline proper time must be finite and nonnegative") }
        switch definition.kind {
        case .staticCoordinate, .circularGeodesic, .acceleratedCircular:
            let geo = geometry(
                family: definition.family,
                spin: definition.spin,
                r: definition.r0,
                theta: definition.theta0
            )
            let u = OWVector(definition.uTime0, 0.0, 0.0, definition.uPhi0)
            let acceleration: OWVector
            if case .circularGeodesic = definition.kind {
                acceleration = .zero
            } else {
                acceleration = connectionAcceleration(geo, u)
            }
            return OWState(
                tau: tau,
                x: OWVector(
                    definition.uTime0 * tau,
                    definition.r0,
                    definition.theta0,
                    definition.phi0 + definition.uPhi0 * tau
                ),
                u: u,
                a: acceleration,
                geometry: geo
            )
        case .radialFreefallE1:
            let radialPower = pow(definition.r0, 1.5) - 1.5 * sqrt(2.0) * tau
            guard radialPower > 0.0 else { reject("radial freefall reached the curvature singularity") }
            let r = pow(radialPower, 2.0 / 3.0)
            guard r > 2.02 else {
                reject("BL production freefall shutter would approach/cross r=2M; use a future horizon-regular trace chart")
            }
            let speed = sqrt(2.0 / r)
            let speed0 = sqrt(2.0 / definition.r0)
            let advanced = freefallAdvancedPrimitive(speed) - freefallAdvancedPrimitive(speed0)
            func tortoise(_ radius: Double) -> Double {
                radius + 2.0 * log(radius / 2.0 - 1.0)
            }
            let coordinateTime = advanced - (tortoise(r) - tortoise(definition.r0))
            let f = 1.0 - 2.0 / r
            let u = OWVector(1.0 / f, -speed, 0.0, 0.0)
            let geo = geometry(family: .schwarzschild, spin: 0.0, r: r, theta: definition.theta0)
            return OWState(
                tau: tau,
                x: OWVector(coordinateTime, r, definition.theta0, definition.phi0),
                u: u,
                a: .zero,
                geometry: geo
            )
        }
    }

    private static func transportRHS(
        definition: OWDefinition,
        tau: Double,
        triad: OWTriad
    ) -> OWTriad {
        let current = state(definition, tau: tau)
        return triad.map { axis in
            var rhs = OWVector.zero
            for mu in 0..<4 {
                var connectionTerm = 0.0
                for alpha in 0..<4 {
                    for beta in 0..<4 {
                        connectionTerm -= current.geometry.connection[mu][alpha][beta]
                            * current.u[alpha] * axis[beta]
                    }
                }
                rhs[mu] = connectionTerm
            }
            if definition.transport == .fermiWalker {
                let aDotAxis = dot(current.geometry.metric, current.a, axis)
                let uDotAxis = dot(current.geometry.metric, current.u, axis)
                rhs += aDotAxis * current.u - uDotAxis * current.a
            }
            return rhs
        }
    }

    private static func triadAdd(_ a: OWTriad, _ b: OWTriad, scale: Double) -> OWTriad {
        (0..<3).map { a[$0] + scale * b[$0] }
    }

    private static func integrateTriad(
        definition: OWDefinition,
        from tau0: Double,
        to tau1: Double,
        initial: OWTriad,
        maxStep: Double,
        stepBudget: inout Int
    ) -> OWTriad {
        guard tau1 >= tau0 else { reject("worldline target proper times are not ordered") }
        var tau = tau0
        var triad = initial
        while tau < tau1 {
            let h = min(maxStep, tau1 - tau)
            if h <= max(1.0e-14, 1.0e-14 * max(tau1, 1.0)) { break }
            stepBudget += 1
            if stepBudget > 200_000 {
                reject("worldline transport exceeded 200000 RK4 steps; shorten the proper shutter or increase --observer-transport-step-m after convergence study")
            }
            let k1 = transportRHS(definition: definition, tau: tau, triad: triad)
            let k2 = transportRHS(definition: definition, tau: tau + 0.5 * h, triad: triadAdd(triad, k1, scale: 0.5 * h))
            let k3 = transportRHS(definition: definition, tau: tau + 0.5 * h, triad: triadAdd(triad, k2, scale: 0.5 * h))
            let k4 = transportRHS(definition: definition, tau: tau + h, triad: triadAdd(triad, k3, scale: h))
            var advanced: OWTriad = []
            advanced.reserveCapacity(3)
            let scale = h / 6.0
            for axis in 0..<3 {
                let weighted12 = k1[axis] + 2.0 * k2[axis]
                let weighted34 = 2.0 * k3[axis] + k4[axis]
                advanced.append(triad[axis] + scale * (weighted12 + weighted34))
            }
            triad = advanced
            tau += h
        }
        return triad
    }

    /// Coordinate-component differences can become misleading near a BL chart
    /// singularity.  Resolve the coarse/fine difference on the refined local
    /// tetrad instead: the four projections form an orthonormal-frame error
    /// norm at the same observation event.
    private static func transportRefinementError(
        state current: OWState,
        coarse: OWTriad,
        refined: OWTriad
    ) -> Double {
        let basis = [current.u] + refined
        var maximum = 0.0
        for axis in 0..<3 {
            let delta = coarse[axis] - refined[axis]
            var sum = 0.0
            for reference in basis {
                let projection = dot(current.geometry.metric, delta, reference)
                sum += projection * projection
            }
            maximum = max(maximum, sqrt(sum))
        }
        return maximum
    }

    private static func determinant3(_ m: [Double]) -> Double {
        precondition(m.count == 9)
        return m[0] * (m[4] * m[8] - m[5] * m[7])
            - m[1] * (m[3] * m[8] - m[5] * m[6])
            + m[2] * (m[3] * m[7] - m[4] * m[6])
    }

    /// Resolve the transported attitude against a fresh coordinate-seed triad
    /// constructed at the same event and with the same four-velocity.  The
    /// resulting 3x3 matrix is a genuine rest-space SO(3) comparison; a ZAMO
    /// or any other differently moving reference would not have this property.
    private static func apparentRotationSample(
        definition: OWDefinition,
        current: OWState,
        transported: OWTriad,
        request: OWEventRequest,
        eventIndex: Int,
        transportRefinementError: Double,
        packedAttitudeError: Double
    ) -> ObserverApparentRotationSampleV1 {
        let attitudeErrorEstimate = max(
            transportRefinementError, packedAttitudeError
        )
        guard transportRefinementError.isFinite,
              transportRefinementError >= 0.0 else {
            reject("apparent-rotation transport-refinement error is invalid")
        }
        guard packedAttitudeError.isFinite, packedAttitudeError >= 0.0 else {
            reject("apparent-rotation packed-attitude error is invalid")
        }
        guard attitudeErrorEstimate.isFinite, attitudeErrorEstimate >= 0.0 else {
            reject("apparent-rotation attitude error estimate is invalid")
        }
        let reference = initialTriad(
            u: current.u,
            geometry: current.geometry,
            rollDegrees: definition.rollDegrees,
            radialMotion: caseRadialFreefall(definition.kind)
        )
        var rotation = Array(repeating: 0.0, count: 9)
        for row in 0..<3 {
            for column in 0..<3 {
                rotation[3 * row + column] = dot(
                    current.geometry.metric, reference[row], transported[column]
                )
            }
        }
        guard rotation.allSatisfy({ $0.isFinite }) else {
            reject("apparent-rotation matrix contains a non-finite component")
        }
        let determinant = determinant3(rotation)
        var orthogonalityResidual = 0.0
        for i in 0..<3 {
            for j in 0..<3 {
                var value = 0.0
                for k in 0..<3 { value += rotation[3 * k + i] * rotation[3 * k + j] }
                orthogonalityResidual = max(
                    orthogonalityResidual,
                    abs(value - (i == j ? 1.0 : 0.0))
                )
            }
        }
        let so3Residual = max(orthogonalityResidual, abs(determinant - 1.0))
        guard determinant.isFinite, determinant > 0.0,
              so3Residual.isFinite, so3Residual <= 1.0e-8 else {
            reject("apparent-rotation frame comparison is not SO(3) (det=\(determinant), residual=\(so3Residual))")
        }

        func unitArgument(_ value: Double, label: String) -> Double {
            guard value.isFinite, value >= -1.0 - 1.0e-8, value <= 1.0 + 1.0e-8 else {
                reject("\(label) lies outside the roundoff-tolerant unit interval: \(value)")
            }
            return max(-1.0, min(1.0, value))
        }
        let trace = rotation[0] + rotation[4] + rotation[8]
        let relativeRotationAngle = acos(unitArgument(
            0.5 * (trace - 1.0), label: "SO(3) principal-angle cosine"
        ))

        // Rotation columns are the transported axes expressed in the
        // reference basis.  Compare the optical-axis carrier `back`; rays use
        // the opposite sight direction, so their unsigned separation is the
        // same angle.
        var transportedBack3 = SIMD3<Double>(rotation[2], rotation[5], rotation[8])
        let backNorm = simd_length(transportedBack3)
        guard backNorm.isFinite, backNorm > 1.0e-12 else {
            reject("apparent-rotation transported back axis is degenerate")
        }
        transportedBack3 /= backNorm
        let referenceBack3 = SIMD3<Double>(0.0, 0.0, 1.0)
        let viewMisalignment = acos(unitArgument(
            simd_dot(referenceBack3, transportedBack3), label: "view-axis cosine"
        ))

        // Define screen roll by first applying the unique shortest (swing)
        // rotation that carries reference-back to transported-back, then
        // measuring the remaining twist about transported-back.  The
        // antipodal case has no unique shortest swing and is explicitly null.
        let backCosine = unitArgument(
            simd_dot(referenceBack3, transportedBack3), label: "screen-swing cosine"
        )
        var signedImageRoll: Double?
        var signedImageRollUncertainty: Double?
        var signedImageRollUndefinedReason: String?
        // The shortest-swing construction is ill-conditioned near the
        // antipode: its Rodrigues denominator is 1+cos(theta), while a frame
        // perturbation moves the back axis by O(attitudeErrorEstimate).  Gate
        // on the chordal distance from the antipode, not a fixed cosine, and
        // require a 32:1 separation/error ratio before exporting a roll.
        let antipodalChord = sqrt(max(0.0, 2.0 * (1.0 + backCosine)))
        let minimumAntipodalChord = max(1.0e-8, 32.0 * attitudeErrorEstimate)
        if antipodalChord <= minimumAntipodalChord {
            signedImageRoll = nil
            signedImageRollUncertainty = nil
            signedImageRollUndefinedReason =
                "antipodal-back-axis-shortest-swing-is-below-32x-attitude-error"
        } else {
            let swingVector = simd_cross(referenceBack3, transportedBack3)
            func swung(_ axis: SIMD3<Double>) -> SIMD3<Double> {
                axis + simd_cross(swingVector, axis)
                    + simd_cross(swingVector, simd_cross(swingVector, axis))
                        / (1.0 + backCosine)
            }
            var swingRight = swung(SIMD3<Double>(1.0, 0.0, 0.0))
            var swingUp = swung(SIMD3<Double>(0.0, 1.0, 0.0))
            var transportedUp = SIMD3<Double>(rotation[1], rotation[4], rotation[7])
            transportedUp -= simd_dot(transportedUp, transportedBack3) * transportedBack3
            let rightNorm = simd_length(swingRight)
            let upNorm = simd_length(swingUp)
            let transportedUpNorm = simd_length(transportedUp)
            if !rightNorm.isFinite || !upNorm.isFinite || !transportedUpNorm.isFinite
                || min(rightNorm, min(upNorm, transportedUpNorm)) <= 1.0e-12 {
                signedImageRoll = nil
                signedImageRollUncertainty = nil
                signedImageRollUndefinedReason = "screen-up-projection-is-degenerate"
            } else {
                swingRight /= rightNorm
                swingUp /= upNorm
                transportedUp /= transportedUpNorm
                // Positive follows the renderer's roll convention:
                // right'=cos(a) right+sin(a) up,
                // up'=-sin(a) right+cos(a) up.
                signedImageRoll = atan2(
                    -simd_dot(transportedUp, swingRight),
                    simd_dot(transportedUp, swingUp)
                )
                // Declared first-order conditioning bound, not a statistical
                // confidence interval.  One term covers transported-up
                // perturbation and the second covers the shortest-swing basis,
                // whose sensitivity grows as the antipodal chord shrinks.
                signedImageRollUncertainty = min(
                    Double.pi,
                    asin(min(1.0, attitudeErrorEstimate))
                        + 2.0 * asin(min(
                            1.0, attitudeErrorEstimate / antipodalChord
                        ))
                )
                signedImageRollUndefinedReason = nil
            }
        }

        // At the equatorial reflection plane, -partial_theta is the local +z
        // disk normal.  Away from that plane this coordinate seed is not a
        // globally defined Kerr spin-axis vector, so the diagnostic declines
        // to invent an angle.
        var diskNormalPA: Double?
        var diskNormalProjectionNorm: Double?
        var diskNormalPAUncertainty: Double?
        var diskNormalUndefinedReason: String?
        if abs(current.x.z - 0.5 * Double.pi) <= 1.0e-8 {
            let diskNormal = normalizedSpatialSeed(
                OWVector(0, 0, -1, 0),
                u: current.u,
                prior: [],
                metric: current.geometry.metric
            )
            var projected = diskNormal
                - dot(current.geometry.metric, diskNormal, transported[2]) * transported[2]
            let projectedNorm2 = dot(current.geometry.metric, projected, projected)
            let minimumProjectionNorm = max(1.0e-10, 32.0 * attitudeErrorEstimate)
            if projectedNorm2.isFinite,
               projectedNorm2 > minimumProjectionNorm * minimumProjectionNorm {
                let projectionNorm = sqrt(projectedNorm2)
                projected /= projectionNorm
                diskNormalProjectionNorm = projectionNorm
                // This is a declared conditioning estimate, not a statistical
                // confidence interval. It maps the measured local-tetrad
                // refinement/packing error to the first-order angular scale of
                // a normalized screen projection. Requiring S/N > 32 prevents
                // a numerically unresolved face-on direction from becoming PA.
                diskNormalPAUncertainty = asin(max(
                    0.0, min(1.0, attitudeErrorEstimate / projectionNorm)
                ))
                diskNormalPA = atan2(
                    dot(current.geometry.metric, projected, transported[0]),
                    dot(current.geometry.metric, projected, transported[1])
                )
                diskNormalUndefinedReason = nil
            } else {
                diskNormalPA = nil
                diskNormalProjectionNorm = projectedNorm2.isFinite
                    ? sqrt(max(projectedNorm2, 0.0)) : nil
                diskNormalPAUncertainty = nil
                diskNormalUndefinedReason =
                    "face-on-disk-normal-screen-projection-is-below-32x-attitude-error"
            }
        } else {
            diskNormalPA = nil
            diskNormalProjectionNorm = nil
            diskNormalPAUncertainty = nil
            diskNormalUndefinedReason = "outside-equatorial-disk-normal-scope"
        }

        return ObserverApparentRotationSampleV1(
            eventIndex: eventIndex,
            row: request.row,
            shutterSample: request.sample,
            properTimeM: request.tauM,
            transportedAxesInReferenceBasisRowMajor: rotation,
            determinant: determinant,
            so3Residual: so3Residual,
            principalRelativeRotationAngleRadians: relativeRotationAngle,
            viewMisalignmentRadians: viewMisalignment,
            transportRefinementLocalTetradError: transportRefinementError,
            packedAttitudeRestSpaceError: packedAttitudeError,
            combinedAttitudeErrorEstimate: attitudeErrorEstimate,
            signedImageRollRadians: signedImageRoll,
            signedImageRollEstimatedNumericalUncertaintyRadians:
                signedImageRollUncertainty,
            signedImageRollUndefinedReason: signedImageRollUndefinedReason,
            equatorialDiskNormalPositionAngleRadians: diskNormalPA,
            diskNormalProjectionNorm: diskNormalProjectionNorm,
            diskNormalPositionAngleEstimatedNumericalUncertaintyRadians:
                diskNormalPAUncertainty,
            diskNormalUndefinedReason: diskNormalUndefinedReason
        )
    }

    private static func finiteFloat4(_ value: OWVector, label: String) -> SIMD4<Float> {
        let packed = SIMD4<Float>(Float(value.x), Float(value.y), Float(value.z), Float(value.w))
        guard packed.x.isFinite, packed.y.isFinite, packed.z.isFinite, packed.w.isFinite else {
            reject("\(label) is not representable in the production binary32 observer ABI")
        }
        return packed
    }

    private static func packedGram(
        state: OWState,
        observer: ObserverStateV1
    ) -> Double {
        let basis = [observer.uBL, observer.eRightBL, observer.eUpBL, observer.eBackBL].map {
            OWVector(Double($0.x), Double($0.y), Double($0.z), Double($0.w))
        }
        var maximum = 0.0
        for i in 0..<4 {
            for j in 0..<4 {
                let expected = i == j ? (i == 0 ? -1.0 : 1.0) : 0.0
                maximum = max(maximum, abs(dot(state.geometry.metric, basis[i], basis[j]) - expected))
            }
        }
        return maximum
    }

    private static func packedAttitudeRestSpaceError(
        state: OWState,
        transported: OWTriad,
        observer: ObserverStateV1
    ) -> Double {
        let packed = [observer.eRightBL, observer.eUpBL, observer.eBackBL].map {
            OWVector(Double($0.x), Double($0.y), Double($0.z), Double($0.w))
        }
        let basis = [state.u] + transported
        var maximum = 0.0
        for axis in 0..<3 {
            let delta = packed[axis] - transported[axis]
            var coefficientNorm2 = 0.0
            for reference in basis {
                let coefficient = dot(state.geometry.metric, delta, reference)
                coefficientNorm2 += coefficient * coefficient
            }
            maximum = max(maximum, sqrt(coefficientNorm2))
        }
        return maximum
    }

    private static func packObserver(
        definition: OWDefinition,
        state current: OWState,
        triad: OWTriad,
        quality: (gram: Double, orientation: Double)
    ) -> ObserverStateV1 {
        // The schedule buffer carries the worldline identity.  Keep the nested
        // ObserverStateV1 byte-identical to the corresponding single-event
        // state when tau=0 so the instantaneous compatibility gate is strict.
        let flags = ObserverStateFlags.valid | ObserverStateFlags.boyerLindquist
        let scales = SIMD4<Float>(
            Float(definition.massSolar), Float(definition.spin),
            Float(definition.rgMeters), Float(definition.tgSeconds)
        )
        guard scales.x.isFinite, scales.x > 0.0, scales.y.isFinite,
              scales.z.isFinite, scales.z > 0.0, scales.w.isFinite, scales.w > 0.0 else {
            reject("worldline mass/spin scales are not representable in ObserverStateV1")
        }
        let residual = abs(dot(current.geometry.metric, current.u, current.u) + 1.0)
        let referenceOmega: Double
        switch definition.family {
        case .schwarzschild:
            referenceOmega = 0.0
        case .kerr:
            referenceOmega = -current.geometry.metric[0][3] / current.geometry.metric[3][3]
        }
        let referenceNorm = -(current.geometry.metric[0][0]
            + 2.0 * referenceOmega * current.geometry.metric[0][3]
            + referenceOmega * referenceOmega * current.geometry.metric[3][3])
        guard referenceNorm.isFinite, referenceNorm > 0.0 else {
            reject("diagnostic static/ZAMO reference is not timelike")
        }
        let referenceU = OWVector(1.0 / sqrt(referenceNorm), 0.0, 0.0,
                                  referenceOmega / sqrt(referenceNorm))
        let gammaRelative = -dot(current.geometry.metric, current.u, referenceU)
        guard gammaRelative.isFinite, gammaRelative >= 1.0 - 1.0e-10 else {
            reject("worldline local-speed diagnostic is invalid")
        }
        let betaSquared = max(0.0, min(1.0, 1.0 - 1.0 / (gammaRelative * gammaRelative)))
        let observer = ObserverStateV1(
            header: SIMD4<UInt32>(1, 128, definition.mode.rawValue, flags),
            eventBL: finiteFloat4(current.x, label: "observer event"),
            uBL: finiteFloat4(current.u, label: "observer four-velocity"),
            eRightBL: finiteFloat4(triad[0], label: "observer right axis"),
            eUpBL: finiteFloat4(triad[1], label: "observer up axis"),
            eBackBL: finiteFloat4(triad[2], label: "observer back axis"),
            scales: scales,
            diagnostics: SIMD4<Float>(
                Float(current.tau), Float(residual), Float(betaSquared), Float(quality.orientation)
            )
        )
        let packedError = packedGram(state: current, observer: observer)
        guard residual <= doubleGramTolerance,
              quality.gram <= doubleGramTolerance,
              quality.orientation > 0.0,
              packedError <= floatGramTolerance else {
            reject("worldline tetrad quality failed (u=\(residual), gram=\(quality.gram), orientation=\(quality.orientation), packedGram=\(packedError))")
        }
        return observer
    }

    static func build(
        metricName: String,
        spin: Double,
        massKg: Double,
        rsMeters: Double,
        camPosMeters: SIMD3<Float>,
        rollDegrees: Double,
        imageHeight: Int
    ) -> ObserverWorldlineResolution? {
        let rawMode = stringArg("--observer-worldline", default: "off").lowercased()
        let disabled = ["off", "none", "single", "single-event", "legacy"].contains(rawMode)
        let worldlineOptions = [
            "--observer-shutter", "--observer-shutter-samples",
            "--observer-start-proper-seconds", "--observer-shutter-proper-seconds",
            "--observer-row-delay-proper-seconds", "--observer-proper-time-seconds",
            "--observer-shutter-seconds", "--observer-rolling-row-delay-seconds",
            "--observer-source-timing", "--observer-worldline-omega",
            "--observer-transport-step-m", "--observer-worldline-readback",
            "--observer-worldline-radiance-out",
            "--observer-slow-light-periodic-fixture",
            "--observer-slow-light-readback",
        ]
        if disabled {
            if worldlineOptions.contains(where: cliArguments.contains) {
                reject("worldline/shutter options require a non-off --observer-worldline mode")
            }
            return nil
        }
        let modeName: String
        switch rawMode {
        case "static", "coordinate-static": modeName = "static"
        case "circular-prograde", "prograde", "circular+": modeName = "circular-prograde"
        case "circular-retrograde", "retrograde", "circular-": modeName = "circular-retrograde"
        case "freefall", "radial-freefall", "radial-freefall-e1": modeName = "freefall"
        case "accelerated", "accelerated-circular", "custom-accelerated": modeName = "accelerated"
        default:
            reject("--observer-worldline must be off, static, circular-prograde, circular-retrograde, freefall, or accelerated")
        }
        let sourceTiming = stringArg("--observer-source-timing", default: "fast-light").lowercased()
        let fastLight = ["fast-light", "fast", "frozen"].contains(sourceTiming)
        let slowLight = ["slow-light", "slow", "retarded"].contains(sourceTiming)
        guard fastLight || slowLight else {
            reject("--observer-source-timing must be fast-light or slow-light")
        }
        let slowLightPeriodicFixture = cliArguments.contains(
            "--observer-slow-light-periodic-fixture"
        )
        if slowLightPeriodicFixture && !slowLight {
            reject("--observer-slow-light-periodic-fixture requires --observer-source-timing slow-light")
        }
        let slowLightReadbackPath = stringArg(
            "--observer-slow-light-readback", default: ""
        )
        if !slowLightReadbackPath.isEmpty && !slowLight {
            reject("--observer-slow-light-readback requires --observer-source-timing slow-light")
        }
        let shutter = stringArg("--observer-shutter", default: "global").lowercased()
        guard ["global", "rolling"].contains(shutter) else {
            reject("--observer-shutter must be global or rolling")
        }
        for aliases in [
            ["--observer-start-proper-seconds", "--observer-proper-time-seconds"],
            ["--observer-shutter-proper-seconds", "--observer-shutter-seconds"],
            ["--observer-row-delay-proper-seconds", "--observer-rolling-row-delay-seconds"],
        ] where aliases.allSatisfy(cliArguments.contains) {
            reject("do not pass both observer proper-second aliases \(aliases.joined(separator: " and "))")
        }
        let tauOpenSeconds = doubleArgAny(
            ["--observer-start-proper-seconds", "--observer-proper-time-seconds"],
            default: 0.0
        )
        let durationSeconds = doubleArgAny(
            ["--observer-shutter-proper-seconds", "--observer-shutter-seconds"],
            default: 0.0
        )
        let rowDelaySeconds = doubleArgAny(
            ["--observer-row-delay-proper-seconds", "--observer-rolling-row-delay-seconds"],
            default: 0.0
        )
        guard tauOpenSeconds.isFinite, tauOpenSeconds >= 0.0,
              durationSeconds.isFinite, durationSeconds >= 0.0,
              rowDelaySeconds.isFinite, rowDelaySeconds >= 0.0 else {
            reject("observer proper/shutter/row-delay seconds must be finite and nonnegative")
        }
        if shutter == "global" && rowDelaySeconds != 0.0 {
            reject("--observer-row-delay-proper-seconds is only valid with a rolling shutter")
        }
        if shutter == "rolling" && imageHeight > 1 && rowDelaySeconds <= 0.0 {
            reject("a rolling shutter with multiple rows requires a positive row delay")
        }
        let requestedSamples = intArg("--observer-shutter-samples", default: durationSeconds == 0.0 ? 1 : 4)
        guard requestedSamples >= 1, requestedSamples <= 16 else {
            reject("--observer-shutter-samples must lie in 1...16")
        }
        let samplesPerRow = durationSeconds == 0.0 ? 1 : requestedSamples
        let rowCount = shutter == "rolling" ? imageHeight : 1
        let (totalEvents, eventOverflow) = rowCount.multipliedReportingOverflow(by: samplesPerRow)
        let (scheduleBytes, byteOverflow) = totalEvents.multipliedReportingOverflow(
            by: MemoryLayout<ObserverWorldlineSampleV1>.stride
        )
        guard !eventOverflow, !byteOverflow, totalEvents > 0,
              scheduleBytes <= maxScheduleBytes else {
            reject("worldline schedule size overflows or exceeds the 256 MiB bounded-memory limit")
        }
        let readbackPath = stringArg("--observer-worldline-readback", default: "")
        let radianceOutPath = stringArg(
            "--observer-worldline-radiance-out", default: ""
        )
        // These diagnostics are published at different phases of a render.
        // Reject aliases before the schedule writer can overwrite (or be
        // overwritten by) the slow-light raw/sidecar pair. Standardization and
        // symlink resolution and volume-aware case folding also catch
        // syntactically different aliases.
        var artifactPaths: [(option: String, path: String)] = []
        if !readbackPath.isEmpty {
            if ObserverArtifactPathIdentity.containsParentTraversal(
                readbackPath
            ) {
                reject("observer artifact paths may not contain a '..' component")
            }
            artifactPaths.append((
                "--observer-worldline-readback",
                ObserverArtifactPathIdentity.comparisonKey(readbackPath)
            ))
        }
        if !radianceOutPath.isEmpty {
            if ObserverArtifactPathIdentity.containsParentTraversal(
                radianceOutPath
            ) {
                reject("observer artifact paths may not contain a '..' component")
            }
            artifactPaths.append((
                "--observer-worldline-radiance-out",
                ObserverArtifactPathIdentity.comparisonKey(radianceOutPath)
            ))
        }
        if !slowLightReadbackPath.isEmpty {
            if ObserverArtifactPathIdentity.containsParentTraversal(
                slowLightReadbackPath
            ) {
                reject("observer artifact paths may not contain a '..' component")
            }
            let slowRaw = ObserverArtifactPathIdentity.comparisonKey(
                slowLightReadbackPath
            )
            artifactPaths.append((
                "--observer-slow-light-readback", slowRaw
            ))
            artifactPaths.append((
                "--observer-slow-light-readback sidecar",
                ObserverArtifactPathIdentity.comparisonKey(
                    slowLightReadbackPath + ".json"
                )
            ))
        }
        var artifactOwnerByPath = [String: String]()
        for artifact in artifactPaths {
            if let existing = artifactOwnerByPath[artifact.path] {
                reject(
                    "diagnostic output paths must be distinct; "
                    + "\(existing) and \(artifact.option) resolve to "
                    + artifact.path
                )
            }
            artifactOwnerByPath[artifact.path] = artifact.option
        }
        if !readbackPath.isEmpty && totalEvents > maxDiagnosticReadbackEvents {
            reject("--observer-worldline-readback is limited to \(maxDiagnosticReadbackEvents) events (estimated JSON ceiling \(maxDiagnosticReadbackEstimatedBytes / (1024 * 1024)) MiB at \(estimatedDiagnosticReadbackBytesPerEvent) bytes/event) because full binary64 JSON diagnostics are validation-only; normal rendering retains the 256 MiB schedule bound")
        }
        let definition = makeDefinition(
            modeName: modeName,
            metricName: metricName,
            spin: spin,
            massKg: massKg,
            rsMeters: rsMeters,
            camPosMeters: camPosMeters,
            rollDegrees: rollDegrees
        )
        let tauOpenM = tauOpenSeconds / definition.tgSeconds
        let durationM = durationSeconds / definition.tgSeconds
        let rowDelayM = rowDelaySeconds / definition.tgSeconds
        guard tauOpenM.isFinite, durationM.isFinite, rowDelayM.isFinite else {
            reject("proper seconds do not map to finite geometrized time")
        }
        let maxTransportStep = doubleArg("--observer-transport-step-m", default: 0.05)
        guard maxTransportStep.isFinite, maxTransportStep > 0.0, maxTransportStep <= 0.25 else {
            reject("--observer-transport-step-m must be finite in (0,0.25]")
        }
        var requests: [OWEventRequest] = []
        requests.reserveCapacity(totalEvents)
        for row in 0..<rowCount {
            let rowOffset = Double(row) * rowDelayM
            for sample in 0..<samplesPerRow {
                let localTau = durationM == 0.0
                    ? 0.0
                    : (Double(sample) + 0.5) * durationM / Double(samplesPerRow)
                requests.append(OWEventRequest(
                    row: row,
                    sample: sample,
                    tauM: tauOpenM + rowOffset + localTau,
                    weightM: durationM == 0.0 ? 0.0 : durationM / Double(samplesPerRow),
                    normalizedWeight: 1.0 / Double(samplesPerRow)
                ))
            }
        }
        let order = requests.indices.sorted {
            if requests[$0].tauM == requests[$1].tauM { return $0 < $1 }
            return requests[$0].tauM < requests[$1].tauM
        }
        func integrateSchedule(maxStep: Double) -> (triads: [OWTriad], steps: Int) {
            var result = Array(repeating: OWTriad(), count: requests.count)
            var currentTau = 0.0
            var currentTriad = definition.initialTriad
            var steps = 0
            for index in order {
                let target = requests[index].tauM
                currentTriad = integrateTriad(
                    definition: definition,
                    from: currentTau,
                    to: target,
                    initial: currentTriad,
                    maxStep: maxStep,
                    stepBudget: &steps
                )
                currentTau = target
                result[index] = currentTriad
            }
            return (result, steps)
        }

        // Every production schedule carries an internal RK4 step-halving gate.
        // The refined solution is uploaded; the coarse solution exists only to
        // measure orientation convergence and is never substituted for a bad
        // frame by re-orthonormalization.
        let coarseTransport = integrateSchedule(maxStep: maxTransportStep)
        let refinedTransport = integrateSchedule(maxStep: 0.5 * maxTransportStep)
        let triads = refinedTransport.triads
        var transportRefinementMax = 0.0
        var transportRefinementErrors = Array(
            repeating: 0.0, count: requests.count
        )
        for index in requests.indices {
            let current = state(definition, tau: requests[index].tauM)
            let error = transportRefinementError(
                state: current,
                coarse: coarseTransport.triads[index],
                refined: refinedTransport.triads[index]
            )
            transportRefinementErrors[index] = error
            transportRefinementMax = max(transportRefinementMax, error)
        }
        let transportRefinementTolerance = 2.0e-6
        guard transportRefinementMax.isFinite,
              transportRefinementMax <= transportRefinementTolerance else {
            reject("worldline attitude failed RK4 step-halving convergence (max local-tetrad error=\(transportRefinementMax), tolerance=\(transportRefinementTolerance)); reduce --observer-transport-step-m")
        }

        var maxUNorm = 0.0
        var maxGram = 0.0
        var maxOrientationDrift = 0.0
        var maxPackedGram = 0.0
        var samples: [ObserverWorldlineSampleV1] = []
        var accelerationsBL: [SIMD4<Double>] = []
        var rotationMinimumDeterminant = Double.infinity
        var rotationMaximumDeterminant = -Double.infinity
        var rotationMaximumSO3Residual = 0.0
        var rotationMaximumPackedAttitudeError = 0.0
        var rotationMaximumRelativeAngle = 0.0
        var rotationMaximumViewMisalignment = 0.0
        var rotationMaximumAbsoluteRoll: Double?
        var rotationRollDefinedEvents = 0
        var rotationRollUndefinedEvents = 0
        var rotationDiskNormalDefinedEvents = 0
        var rotationDiskNormalUndefinedEvents = 0
        var maximumSO3Sample: ObserverApparentRotationSampleV1?
        var maximumRelativeAngleSample: ObserverApparentRotationSampleV1?
        var maximumViewSample: ObserverApparentRotationSampleV1?
        var maximumRollSample: ObserverApparentRotationSampleV1?
        var rotationCheckpoints: [ObserverApparentRotationSampleV1] = []
        var rotationEventsForReadback: [ObserverApparentRotationSampleV1] = []
        let scheduledCheckpointIndices = Set([
            order[0], order[order.count / 2], order[order.count - 1],
        ])
        rotationCheckpoints.reserveCapacity(7)
        if !readbackPath.isEmpty {
            rotationEventsForReadback.reserveCapacity(requests.count)
        }
        samples.reserveCapacity(requests.count)
        accelerationsBL.reserveCapacity(requests.count)
        for index in requests.indices {
            let current = state(definition, tau: requests[index].tauM)
            let quality = tetradQuality(state: current, triad: triads[index])
            let observer = packObserver(definition: definition, state: current, triad: triads[index], quality: quality)
            let packedQuality = packedGram(state: current, observer: observer)
            let packedAttitudeError = packedAttitudeRestSpaceError(
                state: current, transported: triads[index], observer: observer
            )
            let rotationDiagnostic = apparentRotationSample(
                definition: definition,
                current: current,
                transported: triads[index],
                request: requests[index],
                eventIndex: index,
                transportRefinementError: transportRefinementErrors[index],
                packedAttitudeError: packedAttitudeError
            )
            if !readbackPath.isEmpty {
                rotationEventsForReadback.append(rotationDiagnostic)
            }
            maxUNorm = max(maxUNorm, abs(dot(current.geometry.metric, current.u, current.u) + 1.0))
            maxGram = max(maxGram, quality.gram)
            maxOrientationDrift = max(maxOrientationDrift, abs(quality.orientation - 1.0))
            maxPackedGram = max(maxPackedGram, packedQuality)
            rotationMaximumPackedAttitudeError = max(
                rotationMaximumPackedAttitudeError, packedAttitudeError
            )
            rotationMinimumDeterminant = min(
                rotationMinimumDeterminant, rotationDiagnostic.determinant
            )
            rotationMaximumDeterminant = max(
                rotationMaximumDeterminant, rotationDiagnostic.determinant
            )
            if maximumSO3Sample == nil
                || rotationDiagnostic.so3Residual > rotationMaximumSO3Residual {
                rotationMaximumSO3Residual = rotationDiagnostic.so3Residual
                maximumSO3Sample = rotationDiagnostic
            }
            if maximumRelativeAngleSample == nil
                || rotationDiagnostic.principalRelativeRotationAngleRadians > rotationMaximumRelativeAngle {
                rotationMaximumRelativeAngle = rotationDiagnostic.principalRelativeRotationAngleRadians
                maximumRelativeAngleSample = rotationDiagnostic
            }
            if maximumViewSample == nil
                || rotationDiagnostic.viewMisalignmentRadians > rotationMaximumViewMisalignment {
                rotationMaximumViewMisalignment = rotationDiagnostic.viewMisalignmentRadians
                maximumViewSample = rotationDiagnostic
            }
            if let roll = rotationDiagnostic.signedImageRollRadians {
                rotationRollDefinedEvents += 1
                let magnitude = abs(roll)
                if rotationMaximumAbsoluteRoll == nil
                    || magnitude > rotationMaximumAbsoluteRoll! {
                    rotationMaximumAbsoluteRoll = magnitude
                    maximumRollSample = rotationDiagnostic
                }
            } else {
                rotationRollUndefinedEvents += 1
            }
            if rotationDiagnostic.equatorialDiskNormalPositionAngleRadians != nil {
                rotationDiskNormalDefinedEvents += 1
            } else {
                rotationDiskNormalUndefinedEvents += 1
            }
            if scheduledCheckpointIndices.contains(index) {
                rotationCheckpoints.append(rotationDiagnostic)
            }
            let timing = SIMD4<Float>(
                Float(requests[index].tauM), Float(current.x.x),
                Float(requests[index].weightM), Float(requests[index].normalizedWeight)
            )
            guard timing.x.isFinite, timing.y.isFinite, timing.z.isFinite, timing.z >= 0.0,
                  timing.w.isFinite, timing.w > 0.0 else {
                reject("shutter event timing is not representable in binary32")
            }
            samples.append(ObserverWorldlineSampleV1(
                observer: observer,
                timing: timing,
                indices: SIMD4<UInt32>(
                    UInt32(requests[index].row), UInt32(requests[index].sample),
                    definition.transport.rawValue, 0
                )
            ))
            accelerationsBL.append(current.a)
        }
        var checkpointIndices = Set(rotationCheckpoints.map(\.eventIndex))
        let extrema: [ObserverApparentRotationSampleV1?] = [
            maximumSO3Sample, maximumRelativeAngleSample,
            maximumViewSample, maximumRollSample,
        ]
        for case let checkpoint? in extrema {
            if checkpointIndices.insert(checkpoint.eventIndex).inserted {
                rotationCheckpoints.append(checkpoint)
            }
        }
        rotationCheckpoints.sort {
            if $0.properTimeM == $1.properTimeM {
                return $0.eventIndex < $1.eventIndex
            }
            return $0.properTimeM < $1.properTimeM
        }
        let packedSpin = Float(definition.spin)
        let spinHeldConstant = samples.allSatisfy {
            $0.observer.scales.y.bitPattern == packedSpin.bitPattern
        }
        guard spinHeldConstant else {
            reject("observer schedule changed the packed black-hole spin parameter")
        }
        guard rotationMaximumPackedAttitudeError.isFinite,
              rotationMaximumPackedAttitudeError <= floatGramTolerance else {
            reject("binary32 packed camera attitude differs excessively from the refined binary64 triad (rest-space error=\(rotationMaximumPackedAttitudeError))")
        }
        let apparentRotation = ObserverApparentRotationSummaryV1(
            schema: "observerApparentRotationV1",
            physicalInterpretation: "transported camera attitude relative to a same-event, same-four-velocity coordinate-seed rest triad; observer motion does not rotate the spacetime, black-hole spin, or intrinsic source",
            referenceFrame: "instantaneous comoving coordinate-seed Gram-Schmidt triad with configured roll; axes=[right,up,back]",
            matrixConvention: "row-major R_ij=g(e_reference_i,e_transported_j); columns are transported axes in the reference basis; optical sight direction is -back",
            imageRollConvention: "shortest-swing reference-back to transported-back followed by residual twist; positive uses renderer roll convention; antipodal back is undefined",
            diskNormalConvention: "equatorial reflection plane only: +z disk normal=-partial_theta; position angle=atan2(n_screen dot right,n_screen dot up), positive screen-up toward screen-right; not a signed Kerr spin vector",
            eventsEvaluated: requests.count,
            minimumDeterminant: rotationMinimumDeterminant,
            maximumDeterminant: rotationMaximumDeterminant,
            maximumSO3Residual: rotationMaximumSO3Residual,
            maximumPackedAttitudeRestSpaceError: rotationMaximumPackedAttitudeError,
            maximumPrincipalRelativeRotationAngleRadians: rotationMaximumRelativeAngle,
            maximumViewMisalignmentRadians: rotationMaximumViewMisalignment,
            maximumAbsoluteSignedImageRollRadians: rotationMaximumAbsoluteRoll,
            signedImageRollDefinedEvents: rotationRollDefinedEvents,
            signedImageRollUndefinedEvents: rotationRollUndefinedEvents,
            diskNormalDefinedEvents: rotationDiskNormalDefinedEvents,
            diskNormalUndefinedEvents: rotationDiskNormalUndefinedEvents,
            blackHoleSpinParameterHeldConstantBySchedule: spinHeldConstant,
            observerScheduleMutationOfIntrinsicSourceParametersAllowed: false,
            intrinsicSourceIdentityDigestAvailable: false,
            storedOutsidePackedObserverABI: true,
            checkpointSelection: "proper-time-ordered first,middle,last plus distinct maxima of SO(3) residual, principal full rotation angle, view misalignment, and absolute defined image roll",
            checkpoints: rotationCheckpoints
        )
        var flags = ObserverWorldlineFlags.valid
            | ObserverWorldlineFlags.primaryRayRetrace
            | ObserverWorldlineFlags.noReorthonormalization
        flags |= slowLight
            ? ObserverWorldlineFlags.slowLight
            : ObserverWorldlineFlags.fastLight
        if slowLightPeriodicFixture {
            flags |= ObserverWorldlineFlags.periodicTimeFixture
        }
        if !slowLightReadbackPath.isEmpty {
            flags |= ObserverWorldlineFlags.slowLightReadback
        }
        flags |= shutter == "rolling" ? ObserverWorldlineFlags.rollingShutter : ObserverWorldlineFlags.globalShutter
        if durationM == 0.0 { flags |= ObserverWorldlineFlags.instantaneous }
        let header = ObserverWorldlineHeaderV1(
            header: SIMD4<UInt32>(1, 64, flags, UInt32(samplesPerRow)),
            layout: SIMD4<UInt32>(UInt32(samples.count), UInt32(rowCount), UInt32(samplesPerRow), 160),
            properTime: SIMD4<Float>(
                Float(tauOpenM), Float(tauOpenM + durationM), Float(rowDelayM),
                Float(durationM)
            ),
            diagnostics: SIMD4<Float>(
                Float(maxUNorm), Float(maxGram), Float(maxOrientationDrift), Float(maxPackedGram)
            )
        )
        guard header.properTime.x.isFinite, header.properTime.y.isFinite,
              header.properTime.z.isFinite, header.properTime.w.isFinite else {
            reject("worldline header timing is not representable in binary32")
        }
        let initial = state(definition, tau: 0.0)
        let initialQuality = tetradQuality(state: initial, triad: definition.initialTriad)
        let initialState = packObserver(
            definition: definition,
            state: initial,
            triad: definition.initialTriad,
            quality: initialQuality
        )
        let attitude = definition.transport == .parallel ? "parallel" : "fermi-walker"
        return ObserverWorldlineResolution(
            header: header,
            samples: samples,
            accelerationsBL: accelerationsBL,
            initialState: initialState,
            modeName: modeName,
            attitudeName: attitude,
            shutterName: shutter,
            sourceTimingName: slowLight ? "slow-light" : "fast-light",
            slowLightPeriodicFixtureEnabled: slowLightPeriodicFixture,
            stability: definition.stability,
            tauOpenSeconds: tauOpenSeconds,
            tauCloseSeconds: tauOpenSeconds + durationSeconds,
            acquisitionEndSeconds: tauOpenSeconds + durationSeconds
                + Double(max(rowCount - 1, 0)) * rowDelaySeconds,
            rowDelaySeconds: rowDelaySeconds,
            samplesPerRow: samplesPerRow,
            transportSteps: refinedTransport.steps,
            transportValidationSteps: coarseTransport.steps,
            transportRefinementMax: transportRefinementMax,
            apparentRotation: apparentRotation,
            apparentRotationEventsForReadback: rotationEventsForReadback,
            readbackPath: readbackPath,
            radianceOutPath: radianceOutPath,
            slowLightReadbackPath: slowLightReadbackPath
        )
    }
}
