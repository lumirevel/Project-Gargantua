import Foundation
import simd

struct PresetDefaults {
    let camX: Double
    let camY: Double
    let camZ: Double
    let fov: Double
    let roll: Double
    let rcp: Double
    let diskH: Double
    let maxSteps: Int
}

struct MetricSettings {
    let metricName: String
    let metricArg: Int32
    let hArg: Double
    let spinArg: Double
    let kerrSubstepsArg: Int
    let kerrTolArg: Double
    let kerrEscapeMultArg: Double
    let kerrRadialScaleArg: Double
    let kerrAzimuthScaleArg: Double
    let kerrImpactScaleArg: Double
}

enum ParamsBuilderRuntime {
    static func resolvePresetDefaults(preset: String) -> PresetDefaults {
        switch preset {
        case "realistic", "natural", "observational":
            return PresetDefaults(camX: 15.0, camY: 0.0, camZ: 0.65, fov: 46.0, roll: -12.0, rcp: 8.2, diskH: 0.035, maxSteps: 1800)
        case "interstellar":
            return PresetDefaults(camX: 4.8, camY: 0.0, camZ: 0.55, fov: 58.0, roll: -18.0, rcp: 9.0, diskH: 0.08, maxSteps: 1600)
        case "eht":
            return PresetDefaults(camX: 8.4, camY: 0.0, camZ: 0.10, fov: 30.0, roll: 0.0, rcp: 4.4, diskH: 0.20, maxSteps: 2000)
        case "thin-disk", "thin-observer", "accretion-disk":
            return PresetDefaults(camX: 0.0, camY: -18.0, camZ: 5.5, fov: 58.0, roll: -18.0, rcp: 9.0, diskH: 0.01, maxSteps: 1800)
        default:
            return PresetDefaults(camX: 22.0, camY: 0.0, camZ: 0.9, fov: 58.0, roll: -18.0, rcp: 9.0, diskH: 0.01, maxSteps: 1600)
        }
    }

    static func resolveMetricSettings() -> MetricSettings {
        let metricName = stringArg("--metric", default: "schwarzschild").lowercased()
        let spinArg = max(-0.999, min(0.999, doubleArg("--spin", default: 0.0)))
        // --h is Delta lambda / M for both metrics.  Preserve the previously
        // calibrated Schwarzschild physical step at the default mass while
        // keeping the adaptive Kerr Hamiltonian's smaller default.
        let defaultH = (metricName == "kerr" && spinArg != 0.0) ? 0.01 : 0.04
        let defaultKerrSubsteps = 4
        let defaultKerrRadialScale = 1.0
        let defaultKerrAzimuthScale = 1.0
        let defaultKerrImpactScale = 1.0
        return MetricSettings(
            metricName: metricName,
            metricArg: (metricName == "kerr") ? 1 : 0,
            hArg: max(1e-6, doubleArg("--h", default: defaultH)),
            spinArg: spinArg,
            kerrSubstepsArg: max(1, min(8, intArg("--kerr-substeps", default: defaultKerrSubsteps))),
            kerrTolArg: max(1e-6, doubleArg("--kerr-tol", default: 1e-5)),
            kerrEscapeMultArg: max(1.0, doubleArg("--kerr-escape-mult", default: 3.0)),
            kerrRadialScaleArg: max(0.01, doubleArg("--kerr-radial-scale", default: defaultKerrRadialScale)),
            kerrAzimuthScaleArg: max(0.01, doubleArg("--kerr-azimuth-scale", default: defaultKerrAzimuthScale)),
            kerrImpactScaleArg: max(0.1, doubleArg("--kerr-impact-scale", default: defaultKerrImpactScale))
        )
    }

    static func validateDownsample(_ downsample: Int) {
        if !(downsample == 1 || downsample == 2 || downsample == 4) {
            FileHandle.standardError.write(Data("error: --downsample must be one of 1, 2, 4\n".utf8))
            exit(2)
        }
    }

    static func resolveTileSize(width: Int, height: Int, metricArg: Int32, explicitTileSize: Int) -> Int {
        let pixelCount = width * height
        let collision64Bytes = pixelCount * MemoryLayout<CollisionInfo>.stride
        let autoTile = collision64Bytes >= 192 * 1024 * 1024 || (metricArg == 1 && pixelCount >= 4_000_000)
        return (explicitTileSize > 0) ? explicitTileSize : (autoTile ? 1024 : max(width, height))
    }

    static func resolveComposeLookID(
        cliArguments: [String],
        preset: String,
        diskPhysicsModeID: UInt32
    ) -> (composeLook: String, composeLookID: UInt32) {
        let hasLookArg = cliArguments.contains("--look")
        let presentationModeRaw = stringArg("--presentation-mode", default: "").lowercased()
        let scientificPresentation = ["scientific", "science", "master", "camera-raw", "raw", "camera_raw"].contains(presentationModeRaw)
        let defaultLookName: String = {
            if scientificPresentation && !hasLookArg { return "linear" }
            if (diskPhysicsModeID == 2 || diskPhysicsModeID == 3) && !hasLookArg { return "balanced" }
            return preset
        }()
        let composeLook = stringArg("--look", default: defaultLookName).lowercased()
        let composeLookID: UInt32
        switch composeLook {
        case "interstellar": composeLookID = 1
        case "eht": composeLookID = 2
        case "agx", "filmic": composeLookID = 3
        case "none", "linear": composeLookID = 4
        case "hdr", "hdr-rich", "hdrrich", "hdr-rich-bloom", "hdr-rich-mist": composeLookID = 5
        case "realistic", "natural", "observational": composeLookID = 6
        case "structure", "detail", "log-detail", "grmhd-detail": composeLookID = 7
        case "sensor", "sensor-filmic", "camera-filmic", "display-filmic": composeLookID = 8
        case "cinema-film": composeLookID = 9
        default: composeLookID = 0
        }
        return (composeLook, composeLookID)
    }
}

private struct ObserverMetricBL {
    let gtt: Double
    let gtphi: Double
    let grr: Double
    let gtheta: Double
    let gphi: Double
    let delta: Double
    let bigA: Double

    func dot(_ x: SIMD4<Double>, _ y: SIMD4<Double>) -> Double {
        gtt * x.x * y.x
        + gtphi * (x.x * y.w + x.w * y.x)
        + grr * x.y * y.y
        + gtheta * x.z * y.z
        + gphi * x.w * y.w
    }
}

struct ObserverStateResolution {
    let state: ObserverStateV1
    let requestedName: String
    let resolvedName: String
    let boostBaseName: String
    let betaR: Double
    let betaTheta: Double
    let betaPhi: Double
    let stability: String
}

/// CPU binary64 construction of the single observation-event rest frame.
/// Production Metal consumes only the validated, versioned packed result.
enum ObserverStateFactory {
    private static func reject(_ message: String) -> Never {
        FileHandle.standardError.write(Data("error: invalid observer state: \(message)\n".utf8))
        exit(2)
    }

    private static func metric(spin: Double, r: Double, theta: Double) -> ObserverMetricBL {
        let s = sin(theta)
        let c = cos(theta)
        let sigma = r * r + spin * spin * c * c
        let delta = r * r - 2.0 * r + spin * spin
        let bigA = (r * r + spin * spin) * (r * r + spin * spin)
            - spin * spin * delta * s * s
        guard sigma > 0.0, delta > 0.0, bigA > 0.0 else {
            reject("camera event is not on a regular exterior Boyer-Lindquist slice")
        }
        return ObserverMetricBL(
            gtt: -(1.0 - 2.0 * r / sigma),
            gtphi: -2.0 * spin * r * s * s / sigma,
            grr: sigma / delta,
            gtheta: sigma,
            gphi: bigA * s * s / sigma,
            delta: delta,
            bigA: bigA
        )
    }

    private static func baseObserver(
        _ mode: ObserverFrameMode,
        spin: Double,
        r: Double,
        theta: Double,
        metric g: ObserverMetricBL
    ) -> (SIMD4<Double>, String) {
        switch mode {
        case .staticCoordinate:
            guard g.gtt < 0.0 else {
                reject("static observer is unavailable on or inside the Kerr stationary-limit surface (g_tt >= 0)")
            }
            return (SIMD4<Double>(1.0 / sqrt(-g.gtt), 0.0, 0.0, 0.0), "accelerated")
        case .zamo:
            let alpha = sqrt((r * r + spin * spin * cos(theta) * cos(theta)) * g.delta / g.bigA)
            let omega = 2.0 * spin * r / g.bigA
            guard alpha.isFinite, alpha > 0.0 else { reject("ZAMO lapse is not finite and positive") }
            return (SIMD4<Double>(1.0 / alpha, 0.0, 0.0, omega / alpha), "accelerated")
        case .circularPrograde, .circularRetrograde:
            guard abs(theta - 0.5 * Double.pi) <= 1.0e-6 else {
                reject("circular geodesic observer requires an equatorial camera event (--camZ 0)")
            }
            let prograde = mode == .circularPrograde
            let orientation: Double
            if spin == 0.0 {
                orientation = prograde ? 1.0 : -1.0
            } else {
                let aligned = spin > 0.0 ? 1.0 : -1.0
                orientation = prograde ? aligned : -aligned
            }
            let denominator = pow(r, 1.5) + orientation * spin
            guard denominator > 0.0 else { reject("requested signed circular root is unavailable") }
            let omega = orientation / denominator
            let normDen = -(g.gtt + 2.0 * omega * g.gtphi + omega * omega * g.gphi)
            guard normDen.isFinite, normDen > 0.0 else {
                reject("requested circular geodesic observer is null or spacelike at this radius")
            }
            let ut = 1.0 / sqrt(normDen)
            let risco = iscoRadius(spin: spin, orientation: orientation)
            let stability: String
            if abs(r - risco) <= 2.0e-6 { stability = "marginal" }
            else { stability = r > risco ? "stable" : "unstable" }
            return (SIMD4<Double>(ut, 0.0, 0.0, omega * ut), stability)
        case .customLocalBoost, .radialFreefall, .customCircularAccelerated:
            reject("custom boost needs an explicit static/ZAMO base before frame construction")
        }
    }

    private static func iscoRadius(spin: Double, orientation: Double) -> Double {
        let z1 = 1.0 + pow(1.0 - spin * spin, 1.0 / 3.0)
            * (pow(1.0 + spin, 1.0 / 3.0) + pow(1.0 - spin, 1.0 / 3.0))
        let z2 = sqrt(3.0 * spin * spin + z1 * z1)
        let aligned = spin == 0.0 || orientation * spin > 0.0
        return 3.0 + z2 + (aligned ? -1.0 : 1.0)
            * sqrt(max((3.0 - z1) * (3.0 + z1 + 2.0 * z2), 0.0))
    }

    private static func axes(
        u: SIMD4<Double>,
        metric g: ObserverMetricBL
    ) -> (SIMD4<Double>, SIMD4<Double>, SIMD4<Double>) {
        let radial = SIMD4<Double>(0.0, 1.0 / sqrt(g.grr), 0.0, 0.0)
        let up = SIMD4<Double>(0.0, 0.0, -1.0 / sqrt(g.gtheta), 0.0)
        let phiSeed = SIMD4<Double>(0.0, 0.0, 0.0, 1.0)
        let projected = phiSeed + g.dot(phiSeed, u) * u
        let norm2 = g.dot(projected, projected)
        guard norm2.isFinite, norm2 > 0.0 else { reject("azimuthal camera-axis seed is degenerate") }
        return (projected / sqrt(norm2), up, radial)
    }

    private static func boosted(
        u: SIMD4<Double>,
        axes: (SIMD4<Double>, SIMD4<Double>, SIMD4<Double>),
        beta: SIMD3<Double>
    ) -> (SIMD4<Double>, SIMD4<Double>, SIMD4<Double>, SIMD4<Double>) {
        let beta2 = simd_dot(beta, beta)
        guard beta2.isFinite, beta2 < 1.0 else { reject("custom local boost must satisfy |beta| < 1") }
        if beta2 == 0.0 { return (u, axes.0, axes.1, axes.2) }
        let gamma = 1.0 / sqrt(1.0 - beta2)
        let spatial = beta.x * axes.0 + beta.y * axes.1 + beta.z * axes.2
        let boostedU = gamma * (u + spatial)
        let coefficient = (gamma - 1.0) / beta2
        let values = [beta.x, beta.y, beta.z]
        let base = [axes.0, axes.1, axes.2]
        var boostedAxes: [SIMD4<Double>] = []
        boostedAxes.reserveCapacity(3)
        for i in 0..<3 {
            boostedAxes.append(base[i] + coefficient * values[i] * spatial + gamma * values[i] * u)
        }
        return (boostedU, boostedAxes[0], boostedAxes[1], boostedAxes[2])
    }

    private static func determinant(_ columns: [SIMD4<Double>]) -> Double {
        var a = (0..<4).map { row in (0..<4).map { col in columns[col][row] } }
        var result = 1.0
        var sign = 1.0
        for col in 0..<4 {
            var pivot = col
            for row in (col + 1)..<4 where abs(a[row][col]) > abs(a[pivot][col]) { pivot = row }
            if a[pivot][col] == 0.0 { return 0.0 }
            if pivot != col { a.swapAt(pivot, col); sign = -sign }
            let value = a[col][col]
            result *= value
            for row in (col + 1)..<4 {
                let factor = a[row][col] / value
                for j in (col + 1)..<4 { a[row][j] -= factor * a[col][j] }
            }
        }
        return sign * result
    }

    static func build(
        metricName: String,
        spin: Double,
        massKg: Double,
        rsMeters: Double,
        camPosMeters: SIMD3<Float>,
        rollDegrees: Double
    ) -> ObserverStateResolution {
        let requestedRaw = stringArg("--observer-frame", default: "legacy").lowercased()
        let exactSchwarzschildChart = metricName != "kerr" || spin == 0.0
        // A Schwarzschild route has no physical Kerr-spin parameter even if a
        // caller supplies an irrelevant --spin value. Keep the observer metric
        // and its ABI scale synchronized with the metric actually integrated.
        let observerSpin = exactSchwarzschildChart ? 0.0 : spin
        let legacyMode: ObserverFrameMode = exactSchwarzschildChart ? .staticCoordinate : .zamo
        let selected: ObserverFrameMode
        let resolvedName: String
        switch requestedRaw {
        case "legacy", "default", "auto":
            selected = legacyMode
            resolvedName = exactSchwarzschildChart ? "static" : "zamo"
        case "static", "static-coordinate", "coordinate-static":
            selected = .staticCoordinate; resolvedName = "static"
        case "zamo", "lnrf", "locally-nonrotating":
            selected = .zamo; resolvedName = "zamo"
        case "circular-prograde", "prograde", "circular+":
            selected = .circularPrograde; resolvedName = "circular-prograde"
        case "circular-retrograde", "retrograde", "circular-":
            selected = .circularRetrograde; resolvedName = "circular-retrograde"
        case "custom", "custom-boost", "boost":
            selected = .customLocalBoost; resolvedName = "custom-boost"
        default:
            reject("--observer-frame must be legacy, static, zamo, circular-prograde, circular-retrograde, or custom-boost")
        }

        let rgMeters = 0.5 * rsMeters
        let camera = SIMD3<Double>(Double(camPosMeters.x), Double(camPosMeters.y), Double(camPosMeters.z))
        let radiusMeters = simd_length(camera)
        guard radiusMeters.isFinite, radiusMeters > 0.0, rgMeters > 0.0 else { reject("camera event has invalid radius or mass scale") }
        let r = radiusMeters / rgMeters
        let cosTheta = max(-1.0, min(1.0, camera.z / radiusMeters))
        let trueTheta = acos(cosTheta)
        let rho = hypot(camera.x, camera.y)
        let exactAxis = rho <= 1.0e-8 * radiusMeters
        if exactAxis && selected == .customLocalBoost {
            reject("custom local boosts at the exact Boyer-Lindquist axis require OBS-WORLDLINE's regular chart; move the camera off-axis")
        }
        let theta = max(1.0e-4, min(Double.pi - 1.0e-4, trueTheta))
        let phi: Double = exactAxis
            ? (camera.z >= 0.0 ? -0.5 * Double.pi : 0.5 * Double.pi)
            : atan2(camera.y, camera.x)
        let g = metric(spin: observerSpin, r: r, theta: theta)

        var flags = ObserverStateFlags.valid | ObserverStateFlags.boyerLindquist
        if ["legacy", "default", "auto"].contains(requestedRaw) { flags |= ObserverStateFlags.legacyDefaultAdapter }
        if exactAxis { flags |= ObserverStateFlags.exactAxisLimitPatch }
        if cliArguments.contains("--observer-ray-diagnostics") {
            flags |= ObserverStateFlags.rayInitializationDiagnostic
        }
        let invariantDebugNames = [
            "schwarzschild-invariants", "schwarzschild-hamiltonian",
            "geodesic-invariants", "null-invariants"
        ]
        if invariantDebugNames.contains(stringArg("--realism-debug", default: "off").lowercased()) {
            flags |= ObserverStateFlags.schwarzschildInvariantDiagnostic
        }

        var stability = "accelerated"
        let betaR = doubleArg("--observer-beta-r", default: 0.0)
        let betaTheta = doubleArg("--observer-beta-theta", default: 0.0)
        let betaPhi = doubleArg("--observer-beta-phi", default: 0.0)
        var beta2 = 0.0
        let u: SIMD4<Double>
        var right: SIMD4<Double>
        var up: SIMD4<Double>
        var back: SIMD4<Double>
        var boostBaseName = "none"

        if selected == .customLocalBoost {
            let rawBase = stringArg("--observer-boost-base", default: exactSchwarzschildChart ? "static" : "zamo").lowercased()
            let baseMode: ObserverFrameMode
            switch rawBase {
            case "static", "static-coordinate": baseMode = .staticCoordinate; boostBaseName = "static"
            case "zamo", "lnrf": baseMode = .zamo; boostBaseName = "zamo"; flags |= ObserverStateFlags.customBoostBaseZAMO
            default: reject("--observer-boost-base must be static or zamo")
            }
            let (baseU, baseStability) = baseObserver(baseMode, spin: observerSpin, r: r, theta: theta, metric: g)
            stability = baseStability
            let baseAxes = axes(u: baseU, metric: g)
            // CLI components are in the named orthonormal (e_r,e_theta,e_phi)
            // frame. Camera-axis order is (e_phi,-e_theta,e_r).
            let betaCamera = SIMD3<Double>(betaPhi, -betaTheta, betaR)
            beta2 = simd_dot(betaCamera, betaCamera)
            let result = boosted(u: baseU, axes: baseAxes, beta: betaCamera)
            u = result.0; right = result.1; up = result.2; back = result.3
        } else {
            if betaR != 0.0 || betaTheta != 0.0 || betaPhi != 0.0 || cliArguments.contains("--observer-boost-base") {
                reject("observer beta/base options require --observer-frame custom-boost")
            }
            let base = baseObserver(selected, spin: observerSpin, r: r, theta: theta, metric: g)
            u = base.0; stability = base.1
            let baseAxes = axes(u: u, metric: g)
            right = baseAxes.0; up = baseAxes.1; back = baseAxes.2
        }

        let roll = rollDegrees * Double.pi / 180.0
        let unrolledRight = right
        let unrolledUp = up
        right = cos(roll) * unrolledRight + sin(roll) * unrolledUp
        up = -sin(roll) * unrolledRight + cos(roll) * unrolledUp

        let tetrad = [u, right, up, back]
        let expected = [-1.0, 1.0, 1.0, 1.0]
        var gramError = 0.0
        for i in 0..<4 {
            for j in 0..<4 {
                let target = i == j ? expected[i] : 0.0
                gramError = max(gramError, abs(g.dot(tetrad[i], tetrad[j]) - target))
            }
        }
        let metricDet = (g.gtt * g.gphi - g.gtphi * g.gtphi) * g.grr * g.gtheta
        let handedness = determinant(tetrad) * sqrt(max(-metricDet, 0.0))
        let uResidual = abs(g.dot(u, u) + 1.0)
        guard u.x.isFinite, u.x > 0.0, uResidual <= 2.0e-10,
              gramError <= 2.0e-10, handedness.isFinite, handedness > 0.0 else {
            reject("metric normalization/tetrad validation failed (uResidual=\(uResidual), gram=\(gramError), handedness=\(handedness))")
        }

        func f4(_ v: SIMD4<Double>) -> SIMD4<Float> {
            SIMD4<Float>(Float(v.x), Float(v.y), Float(v.z), Float(v.w))
        }
        let solarMassKg = 1.98847e30
        let massSolar = massKg / solarMassKg
        let tgSeconds = rgMeters / 299_792_458.0
        let packedScales = SIMD4<Float>(
            Float(massSolar), Float(observerSpin), Float(rgMeters), Float(tgSeconds)
        )
        guard packedScales.x.isFinite, packedScales.x > 0.0,
              packedScales.y.isFinite,
              packedScales.z.isFinite, packedScales.z > 0.0,
              packedScales.w.isFinite, packedScales.w > 0.0 else {
            reject("observer mass/spin/geometrized-unit scales are not finite in ObserverStateV1")
        }
        let state = ObserverStateV1(
            header: SIMD4<UInt32>(1, UInt32(MemoryLayout<ObserverStateV1>.stride), selected.rawValue, flags),
            eventBL: SIMD4<Float>(0.0, Float(r), Float(theta), Float(phi)),
            uBL: f4(u),
            eRightBL: f4(right),
            eUpBL: f4(up),
            eBackBL: f4(back),
            scales: packedScales,
            diagnostics: SIMD4<Float>(0.0, Float(uResidual), Float(beta2), Float(handedness))
        )
        return ObserverStateResolution(
            state: state,
            requestedName: requestedRaw,
            resolvedName: resolvedName,
            boostBaseName: boostBaseName,
            betaR: betaR,
            betaTheta: betaTheta,
            betaPhi: betaPhi,
            stability: stability
        )
    }
}
