import Foundation

var cliArguments: [String] = CommandLine.arguments

@inline(__always)
func setCLIArguments(_ args: [String]) {
    cliArguments = args
}

enum CLI {
    static func printUsage() {
        print("""
        Usage: Blackhole [render options]

        Recommended public interface:
          ./Blackhole/run_pipeline.sh --help
          ./Blackhole/run_pipeline.sh --help source-models
          ./Blackhole/run_pipeline.sh --help camera

        Direct renderer diagnostics:
          --print-build-contract   # host-only JSON; validates packed ABI, no Metal/render
          --validate-packed-abi
          --print-packed-layout
          --regression-run

        Common direct-render options:
          --width <pixels> --height <pixels>
          --metric <schwarzschild|kerr> --spin <dimensionless chi>
          --geodesic-integrator <legacy|cartesian-ks-candidate>
          --presentation-mode <scientific|eye|camera-raw|camera-rendered|cinema>
          --output <path>

        Default-off Cartesian-KS primary-ray candidate:
          --geodesic-integrator cartesian-ks-candidate
          --metric kerr --kerr-tol 1e-6
          --observer-frame static
          --presentation-mode scientific --realism-profile physical
          --realism-debug ray-terminal-diagnostics --background off
          --debug
        This source-free diagnostic traces one pinhole ray per pixel in the
        past-horizon-regular outgoing Kerr-Schild chart. It reports only
        horizon/escape terminals and conservation telemetry; it does not yet
        validate a disk source, radiative transfer, or scientific promotion.

        Scoped production observer worldline (physical thin surface):
          --observer-worldline <static|circular-prograde|circular-retrograde|freefall|accelerated>
          --observer-shutter <global|rolling>
          --observer-start-proper-seconds <proper seconds>
          --observer-shutter-proper-seconds <proper seconds>
          --observer-row-delay-proper-seconds <proper seconds>
          --observer-shutter-samples <1...16>
          --observer-worldline-omega <1/M>
          --observer-transport-step-m <Delta-tau/M>
          --observer-source-timing <fast-light|slow-light>

        The three *-proper-seconds values are SI seconds and are converted with
        t_g=GM/c^3. Slow light is admitted only for the stationary Page-Thorne
        thin surface; a validator-only spatially uniform clock is available as
        --observer-slow-light-periodic-fixture. The bounded, validation-only
        per-ray event export is --observer-slow-light-readback <path>.
        Worldline v1 rejects --serve.

        Validation-only Cartesian ingoing Kerr--Schild observer:
          --ks-observer-worldline-readback <absolute-or-relative-json-path>
        This fixed 5-spin x 3-checkpoint corpus runs a one-shot default-metallib
        ABI/invariant readback and exits before trace or compose. It is not a
        production observer, ray-launch, image, or scientific-promotion flag.

        Strict scalar GRMHD transfer selection:
          --grmhd-covariant-transfer <auto|off|on>
        Auto enables only for nonzero-spin Kerr, calibrated source-faithful
        exact HARM primitive vectors, unity GRMHD density/B/emission/absorption/
        velocity/transport scales, unpolarized single-frequency transfer, zero
        photosphere threshold, no ray bundle, and a zero-incident-radiance
        boundary (--background off). The verified volume must contain finite,
        positive, unclamped Theta_e. RT-COV-1b is explicitly a hot-electron-
        domain benchmark: after local interpolation, sigma=b_mu b^mu/rho>1 is
        source-excluded, then Dexter coefficients are evaluated only for
        Theta_e>3 and nu_emit/nu_c>1. Other finite samples contribute exact
        j_nu=alpha_nu=0 and are reported separately from invalid states via
        --disk-grmhd-debug coefficient-domain-excluded or
        --disk-grmhd-debug magnetization-excluded. Their CollisionInfo debug
        payload is fixed as noise=path fraction, emit_r_norm=excluded sample
        count, emit_phi=excluded path [Rs], emit_z_norm=total valid path [Rs].
        The analytic ne=0, B=0, or sin(theta_B)=0 boundary is a successful
        exact zero: the Dexter fit is not evaluated and no exclusion is counted.

        Direct low-level options are intentionally documented by
        run_pipeline.sh --help advanced so physics and interpreter controls
        remain visibly separated.
        """)
    }

    static func parse(arguments: [String]) -> LogicalParams {
        setCLIArguments(arguments)
        var dumpPath = ""
        if let idx = arguments.firstIndex(of: "--dump-packed-params"), idx + 1 < arguments.count {
            dumpPath = arguments[idx + 1]
        }
        return LogicalParams(
            rawArguments: arguments,
            runRegression: arguments.contains("--regression-run"),
            printPackedLayout: arguments.contains("--print-packed-layout"),
            validatePackedABI: arguments.contains("--validate-packed-abi"),
            dumpPackedParamsPath: dumpPath
        )
    }
}

func intArg(_ name: String, default defaultValue: Int) -> Int {
    guard let idx = cliArguments.firstIndex(of: name), idx + 1 < cliArguments.count else {
        return defaultValue
    }
    return Int(cliArguments[idx + 1]) ?? defaultValue
}

func flagArgAny(_ names: [String]) -> Bool {
    names.contains { cliArguments.contains($0) }
}

func intArgAny(_ names: [String], default defaultValue: Int) -> Int {
    for name in names {
        if let idx = cliArguments.firstIndex(of: name), idx + 1 < cliArguments.count {
            return Int(cliArguments[idx + 1]) ?? defaultValue
        }
    }
    return defaultValue
}

func doubleArg(_ name: String, default defaultValue: Double) -> Double {
    guard let idx = cliArguments.firstIndex(of: name), idx + 1 < cliArguments.count else {
        return defaultValue
    }
    return Double(cliArguments[idx + 1]) ?? defaultValue
}

func doubleArgAny(_ names: [String], default defaultValue: Double) -> Double {
    for name in names {
        if let idx = cliArguments.firstIndex(of: name), idx + 1 < cliArguments.count {
            return Double(cliArguments[idx + 1]) ?? defaultValue
        }
    }
    return defaultValue
}

/// `--look hdr-rich-bloom`: the hdr-rich tone curve (look 5) with the camera
/// defaults the user approved as candidate C1 (docs/realism/
/// interpreter_cinema_bloom_v1.md): bloom 0.22 at radius 32 px, flare 0.20,
/// no read/shot noise, exposure -0.15 EV. Explicit flags still win.
func cinemaBloomLookSelected() -> Bool {
    guard let idx = cliArguments.firstIndex(of: "--look"), idx + 1 < cliArguments.count else { return false }
    return cliArguments[idx + 1].lowercased() == "hdr-rich-bloom"
}

/// `--look hdr-rich-mist`: the hdr-rich tone curve (look 5) behind the
/// physical camera of docs/realism/31_physical_camera_v1.md (classic
/// single-coated lens, 10 % diffusion filter, sensor noise in linear light).
/// Same exposure default as hdr-rich-bloom; the older bloom, flare, PSF,
/// diffraction, display-side vignette and noise are replaced, not added.
/// `--look cinema-film` (docs/realism/32_cinema_film_look_v1.md) uses the same
/// lens with a wide-latitude sensor, its own light meter and a film curve.
func physicalCameraLookSelected() -> Bool {
    guard let idx = cliArguments.firstIndex(of: "--look"), idx + 1 < cliArguments.count else { return false }
    return ["hdr-rich-mist", "cinema-film"].contains(cliArguments[idx + 1].lowercased())
}

func cinemaFilmLookSelected() -> Bool {
    guard let idx = cliArguments.firstIndex(of: "--look"), idx + 1 < cliArguments.count else { return false }
    return cliArguments[idx + 1].lowercased() == "cinema-film"
}

func stringArg(_ name: String, default defaultValue: String) -> String {
    guard let idx = cliArguments.firstIndex(of: name), idx + 1 < cliArguments.count else {
        return defaultValue
    }
    return cliArguments[idx + 1]
}

func stringArgAny(_ names: [String], default defaultValue: String) -> String {
    for name in names {
        if let idx = cliArguments.firstIndex(of: name), idx + 1 < cliArguments.count {
            return cliArguments[idx + 1]
        }
    }
    return defaultValue
}

func parseDiskMode(_ raw: String) -> (id: UInt32, canonical: String)? {
    switch raw.lowercased() {
    case "thin", "nt", "strict":
        return (0, "thin")
    case "thick", "plasma", "riaf":
        return (1, "thick")
    case "precision", "analysis", "pt", "auto", "unified", "adaptive", "smart":
        return (2, "precision")
    case "grmhd", "rt", "volume-rt":
        return (3, "grmhd")
    default:
        return nil
    }
}

// Optional modern physics profile override.
// NOTE: for backward compatibility, internal mode IDs remain:
// 0=legacy(thin), 1=thick, 2=thinNT/precision, 3=eht(grmhd).
func parseDiskPhysicsProfile(_ raw: String) -> (id: UInt32, canonical: String)? {
    switch raw.lowercased() {
    case "legacy", "off", "default":
        return (0, "legacy")
    case "thin", "thinnt", "nt", "novikov-thorne", "novikov_thorne", "precision":
        return (2, "thin")
    case "thick", "plasma", "riaf-thick":
        return (1, "thick")
    case "eht", "eht-riaf", "riaf", "grmhd":
        return (3, "eht")
    default:
        return nil
    }
}

@inline(__always)
func smoothstepDouble(_ edge0: Double, _ edge1: Double, _ x: Double) -> Double {
    let den = max(edge1 - edge0, 1e-9)
    let t = min(max((x - edge0) / den, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)
}

@inline(__always)
func precisionThicknessBlend(diskH: Double) -> Double {
    // Blend thin -> thick behavior from geometric half-thickness ratio H/rs.
    // ~0 for very thin disks, ~1 for clearly puffed/plasma-like disks.
    return smoothstepDouble(0.015, 0.11, diskH)
}

@inline(__always)
func precisionAdaptiveDefaults(diskH: Double) -> (plungeFloor: Double, thickScale: Double) {
    let blend = precisionThicknessBlend(diskH: diskH)
    let plungeFloor = 0.12 * blend
    let thickScale = 1.0 + 0.8 * blend
    return (plungeFloor, thickScale)
}
