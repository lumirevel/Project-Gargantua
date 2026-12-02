import Foundation

/// Experimental returning-radiation (disk self-irradiation) transfer.
///
/// A luminous accretion disk emits photons that do not all escape: a fraction
/// follow bent, out-of-plane null geodesics and strike the disk again at another
/// radius, adding to the local heating. This is a real GR effect (Cunningham
/// 1976) that brightens and hardens the inner disk and scales strongly with spin.
///
/// This module computes the axisymmetric returning-radiation transfer by
/// integrating Carter-separated Kerr null geodesics in Mino time on the CPU,
/// then folds the returned flux into the
/// Novikov-Thorne flux profile. It is pure and deterministic: given (a, r_in,
/// r_out, F_NT), it returns the radial temperature-enhancement ratio
/// `E(r) = T_tot/T_NT` plus energy-budget diagnostics. It runs once per render
/// config (spin/r_in fixed), like the disk atlas.
///
/// Units: geometric M = 1 (so the horizon is r_+ = 1 + sqrt(1-a^2), the
/// Schwarzschild ISCO is 6). Spin `a` is prograde-positive, matching
/// `diskKerrISCOM` in DiskOrbit.swift.
enum ReturningRadiation {

    /// One row of the radius-resolved reprocessing recurrence. Every power is
    /// normalized by the primary (Novikov-Thorne) proper-power quadrature.
    struct GenerationDiagnostic {
        let bounce: Int
        let emittedPowerFraction: Double
        let returningPathPowerFraction: Double
        let incidentPowerFraction: Double
        let reprocessedPowerFraction: Double
        let capturedPathPowerFraction: Double
        let escapedPathPowerFraction: Double
        let invalidPathPowerFraction: Double
        let directionalLedgerResidual: Double
        let radialDepositionResidual: Double
    }

    struct Result {
        /// Radial grid (r/M), log-spaced over [r_in, r_out].
        let radii: [Double]
        /// Enhancement ratio E(r) = T_tot/T_NT >= 1 on `radii`.
        let enhancement: [Double]
        /// Fraction of emitted luminosity that returns to the disk (first bounce).
        let returningFraction: Double
        /// Returned incident power divided by emitted proper power, including
        /// the g^2 energy/arrival-rate transfer used by the landing kernel.
        let returnedIncidentPowerFraction: Double
        /// Fraction captured by the horizon.
        let capturedFraction: Double
        /// Fraction that escapes to infinity / outer boundary.
        let escapedFraction: Double
        /// Fraction rejected because the geodesic integrator or landing
        /// transfer could not satisfy its local-error, finite-state, or
        /// future-directed frequency contract.
        let invalidFraction: Double
        /// Invalid-ray fractions split by failure mode. A step-limit ray may be
        /// a long-lived near-critical orbit; the other categories are numerical
        /// contract failures and must always remain zero for promotion.
        let invalidStepLimitFraction: Double
        let invalidAdaptiveStepFraction: Double
        let invalidForbiddenPotentialFraction: Double
        let invalidProjectionFraction: Double
        /// Fraction rejected after a geometrically valid landing because the
        /// emitter/receiver frequency contraction or g^2 transfer coefficient
        /// was non-positive or non-finite. This must be exactly zero for any
        /// scientific use; it is never repaired with a redshift floor.
        let invalidTransferFraction: Double
        /// Radius-resolved diagnostics for every requested return generation.
        let generations: [GenerationDiagnostic]
        /// Sum of incident g^2-weighted power over all requested generations,
        /// divided by the primary emitted proper power.
        let totalReturnedIncidentPowerFraction: Double
        /// Sum of locally thermalized/re-emitted power over all generations,
        /// divided by the primary emitted proper power.
        let totalReprocessedPowerFraction: Double
        /// `strength` interpreted as the local thermalization/reprocessing
        /// fraction. The unthermalized remainder is outside this thermal model.
        let reprocessingFraction: Double
        /// Primary proper-power quadrature in the arbitrary normalization of
        /// `fluxNT`; useful for independently reconstructing normalized power.
        let primaryEmittedPower: Double
        /// Proper control-volume areas and the reconstructed reprocessed flux on
        /// the output radial grid. Their product integrates back to deposited
        /// thermal power within `controlVolumeEnergyResidual`.
        let outputControlAreas: [Double]
        let reprocessedFlux: [Double]
        let controlVolumeEnergyResidual: Double
        /// First-bounce directional ledger and transfer-column closure checks.
        let firstBounceLedgerResidual: Double
        let transferColumnResidual: Double
        /// Number of bins where multiplicative E=T_tot/T_NT is undefined because
        /// F_NT=0 and was represented by explicit log-radius extrapolation.
        let extrapolatedEnhancementBinCount: Int
        /// Peak finite enhancement on the represented radial grid.
        let peakEnhancement: Double
        /// Maximum absolute null Hamiltonian residual seen by any sampled ray,
        /// measured on the raw accepted RK state before constraint projection.
        let maxHamiltonianResidual: Double
        /// Maximum relative Carter-constant drift seen by any sampled ray,
        /// measured on the raw accepted RK state before constraint projection.
        let maxCarterDrift: Double
        /// Maximum relative velocity correction required by a raw accepted RK
        /// state before projecting it back onto the separated R/Theta first
        /// integrals. This is also the explicit pre-projection constraint audit.
        let maxConstraintCorrection: Double
    }

    struct Config {
        var spin: Double
        var rInner: Double          // r_in / M (ISCO or given inner edge)
        var rOuter: Double          // r_out / M
        var strength: Double        // thermalization/reprocessing fraction in [0, 1]
        var bounces: Int            // return generations (>=1)
        var radialSamples: Int      // enhancement grid resolution
        var emitterSamples: Int     // log-r emitters used to build the transfer
        var polarSamples: Int       // comoving polar-angle samples per emitter
        var azimuthSamples: Int     // comoving azimuth samples per emitter
    }

    // MARK: - Public entry

    /// Novikov-Thorne flux shape closure returns F_NT(r)/F_ref on r/M (any
    /// positive scale; only ratios matter for the enhancement).
    static func compute(config c: Config, fluxNT: (Double) -> Double) -> Result {
        // Preserve the renderer's signed-spin convention. Negative spin means
        // the disk orbit is retrograde relative to the hole, not Schwarzschild.
        let a = min(max(c.spin, -0.9985), 0.9985)
        let rIn = max(c.rInner, horizonRadius(a) * 1.0005)
        let rOut = max(c.rOuter, rIn * 1.5)
        let nR = max(c.radialSamples, 16)

        // Output radial grid (log-spaced).
        var radii = [Double](repeating: 0, count: nR)
        for i in 0..<nR {
            let t = Double(i) / Double(nR - 1)
            radii[i] = rIn * pow(rOut / rIn, t)
        }

        // Absent strength, the effect is identically off (byte-safe off switch).
        if !(c.strength > 1e-9) {
            return Result(radii: radii, enhancement: [Double](repeating: 1.0, count: nR),
                          returningFraction: 0, returnedIncidentPowerFraction: 0,
                          capturedFraction: 0, escapedFraction: 1,
                          invalidFraction: 0, invalidStepLimitFraction: 0,
                          invalidAdaptiveStepFraction: 0, invalidForbiddenPotentialFraction: 0,
                          invalidProjectionFraction: 0, invalidTransferFraction: 0,
                          generations: [],
                          totalReturnedIncidentPowerFraction: 0, totalReprocessedPowerFraction: 0,
                          reprocessingFraction: 0, primaryEmittedPower: 0,
                          outputControlAreas: [Double](repeating: 0, count: nR),
                          reprocessedFlux: [Double](repeating: 0, count: nR),
                          controlVolumeEnergyResidual: 0, firstBounceLedgerResidual: 0,
                          transferColumnResidual: 0, extrapolatedEnhancementBinCount: 0,
                          peakEnhancement: 1.0, maxHamiltonianResidual: 0,
                          maxCarterDrift: 0, maxConstraintCorrection: 0)
        }
        let reprocessingFraction = min(max(c.strength, 0.0), 1.0)

        // Emitter log-r grid; each emitter carries local NT flux F_NT(r_e).
        let nE = max(c.emitterSamples, 24)
        var emitR = [Double](repeating: 0, count: nE)
        var emitF = [Double](repeating: 0, count: nE)
        var emitArea = [Double](repeating: 0, count: nE)
        for i in 0..<nE {
            let t = (Double(i) + 0.5) / Double(nE)
            let r = rIn * pow(rOut / rIn, t)
            emitR[i] = r
            emitF[i] = max(fluxNT(r), 0.0)
            // d(r) for a log grid: r * d(ln r); ln-step = ln(rOut/rIn)/nE.
            let dlnr = log(rOut / rIn) / Double(nE)
            emitArea[i] = properAnnulusArea(r: r, a: a, dlnr: dlnr)
        }

        let primarySource = zip(emitF, emitArea).map { $0 * $1 }
        let primaryPower = primarySource.reduce(0.0, +)
        if !(primaryPower > 0.0) || !primaryPower.isFinite {
            return Result(radii: radii, enhancement: [Double](repeating: 1.0, count: nR),
                          returningFraction: 0, returnedIncidentPowerFraction: 0,
                          capturedFraction: 0, escapedFraction: 1,
                          invalidFraction: 0, invalidStepLimitFraction: 0,
                          invalidAdaptiveStepFraction: 0, invalidForbiddenPotentialFraction: 0,
                          invalidProjectionFraction: 0, invalidTransferFraction: 0,
                          generations: [],
                          totalReturnedIncidentPowerFraction: 0, totalReprocessedPowerFraction: 0,
                          reprocessingFraction: reprocessingFraction, primaryEmittedPower: 0,
                          outputControlAreas: [Double](repeating: 0, count: nR),
                          reprocessedFlux: [Double](repeating: 0, count: nR),
                          controlVolumeEnergyResidual: 0, firstBounceLedgerResidual: 0,
                          transferColumnResidual: 0, extrapolatedEnhancementBinCount: 0,
                          peakEnhancement: 1.0, maxHamiltonianResidual: 0,
                          maxCarterDrift: 0, maxConstraintCorrection: 0)
        }

        // Build a radius-resolved linear transfer operator. For source bin i,
        // incidentToEmitters[j,i] is the received proper power in disk bin j per
        // unit emitted proper power in i, including the landing g^2 factor. A
        // second projection onto the renderer's output grid avoids discarding
        // the radial information when constructing the LUT.
        var incidentToEmitters = [Double](repeating: 0, count: nE * nE)
        var incidentToOutput = [Double](repeating: 0, count: nR * nE)
        var returnedPath = [Double](repeating: 0, count: nE)
        var capturedPath = [Double](repeating: 0, count: nE)
        var escapedPath = [Double](repeating: 0, count: nE)
        var invalidPath = [Double](repeating: 0, count: nE)

        // Direct first-bounce accumulators intentionally preserve the previous
        // summation order, making the one-bounce kernel a numerical regression
        // oracle while later generations use the transfer matrices above.
        var landDep = [Double](repeating: 0, count: nR)
        var totalEmitted = 0.0
        var totalReturned = 0.0
        var totalDeposited = 0.0
        var totalCaptured = 0.0
        var totalEscaped = 0.0
        var totalInvalid = 0.0
        var invalidByReason: [InvalidReason: Double] = [:]
        var maxHamiltonianResidual = 0.0
        var maxCarterDrift = 0.0
        var maxConstraintCorrection = 0.0

        let nPolar = max(c.polarSamples, 6)
        let nAzim = max(c.azimuthSamples, 8)

        for ie in 0..<nE {
            let re = emitR[ie]
            let emitLuminosity = primarySource[ie]
            let emit = EmitterFrame(r: re, a: a)
            var emitterLandingColumn = [Double](repeating: 0, count: nE)
            var outputLandingColumn = [Double](repeating: 0, count: nR)

            // Hemisphere emission (upper); the lower hemisphere is symmetric and
            // deposits the same way, so we integrate one and the flux weights
            // already represent the full surface emission normalized to 1.
            var dirWeightSum = 0.0
            // First pass: normalization of the flux weight over the hemisphere so
            // sum(weight) == 1 (isotropic comoving surface brightness -> flux ~ cos).
            var samples: [(E: Double, L: Double, pr: Double, ptheta: Double, w: Double, up: Bool)] = []
            samples.reserveCapacity(nPolar * nAzim * 2)
            for ip in 0..<nPolar {
                // polar angle alpha in (0, pi/2): cos-weighted for flux through the
                // surface with isotropic comoving intensity (Lambertian).
                let ua = (Double(ip) + 0.5) / Double(nPolar)
                let alpha = 0.5 * Double.pi * ua
                let cosA = cos(alpha), sinA = sin(alpha)
                let fluxW = cosA * sinA           // cos(theta) * sin(theta) d(theta)
                for ja in 0..<nAzim {
                    let beta = 2.0 * Double.pi * (Double(ja) + 0.5) / Double(nAzim)
                    for up in [true, false] {
                        let mom = emit.photon(alpha: alpha, beta: beta, cosA: cosA, sinA: sinA, up: up)
                        samples.append((mom.E, mom.L, mom.pr, mom.ptheta, fluxW, up))
                        dirWeightSum += fluxW
                    }
                }
            }
            let wNorm = (dirWeightSum > 0) ? (1.0 / dirWeightSum) : 0.0

            for s in samples {
                let frac = s.w * wNorm                    // fraction of this emitter's flux
                let dLum = emitLuminosity * frac
                totalEmitted += dLum
                let outcome = integrate(a: a, rHorizon: horizonRadius(a),
                                        rIn: rIn, rOut: rOut,
                                        r0: re, E: s.E, L: s.L, pr0: s.pr, ptheta0: s.ptheta,
                                        up: s.up)
                maxHamiltonianResidual = max(maxHamiltonianResidual, outcome.maxHamiltonianResidual)
                maxCarterDrift = max(maxCarterDrift, outcome.maxCarterDrift)
                maxConstraintCorrection = max(maxConstraintCorrection, outcome.maxConstraintCorrection)
                switch outcome.kind {
                case .captured:
                    capturedPath[ie] += frac
                    totalCaptured += dLum
                case .escaped:
                    escapedPath[ie] += frac
                    totalEscaped += dLum
                case .invalid:
                    invalidPath[ie] += frac
                    totalInvalid += dLum
                    invalidByReason[outcome.invalidReason, default: 0.0] += dLum
                case .returned:
                    // Redshift of the bundle between emitter and lander (both on
                    // circular geodesics). g = (p.u)_land / (p.u)_emit; p.u_emit = -1
                    // by tetrad construction, so g = -(p.u)_land.
                    let land = OrbitFrame(r: outcome.rLand, a: a)
                    let pu = -(s.E) * land.ut + (s.L) * land.uphi   // p.u = p_t u^t + p_phi u^phi = -E u^t + L u^phi
                    let g = -pu
                    guard g.isFinite && g > 0.0 else {
                        invalidPath[ie] += frac
                        totalInvalid += dLum
                        invalidByReason[.transfer, default: 0.0] += dLum
                        continue
                    }
                    // dLum is emitted power per emitter proper time. Received
                    // power therefore carries one g for photon energy and one g
                    // for the arrival-rate conversion. The solid-angle sampling
                    // is already represented by `frac`; landing-bin proper area
                    // is applied below.
                    let incidentCoefficient = frac * g * g
                    guard incidentCoefficient.isFinite &&
                          incidentCoefficient > 0.0 else {
                        invalidPath[ie] += frac
                        totalInvalid += dLum
                        invalidByReason[.transfer, default: 0.0] += dLum
                        continue
                    }
                    let deposited = emitLuminosity * incidentCoefficient
                    guard deposited.isFinite && deposited > 0.0 else {
                        invalidPath[ie] += frac
                        totalInvalid += dLum
                        invalidByReason[.transfer, default: 0.0] += dLum
                        continue
                    }
                    returnedPath[ie] += frac
                    accumulateLanding(&emitterLandingColumn, radii: emitR,
                                      rLand: outcome.rLand, energy: incidentCoefficient)
                    accumulateLanding(&outputLandingColumn, radii: radii,
                                      rLand: outcome.rLand, energy: incidentCoefficient)
                    totalReturned += dLum
                    totalDeposited += deposited
                    accumulateLanding(&landDep, radii: radii, rLand: outcome.rLand, energy: deposited)
                }
            }

            for receiver in 0..<nE {
                incidentToEmitters[receiver * nE + ie] = emitterLandingColumn[receiver]
            }
            for receiver in 0..<nR {
                incidentToOutput[receiver * nE + ie] = outputLandingColumn[receiver]
            }
        }

        let returningFraction = (totalEmitted > 0) ? totalReturned / totalEmitted : 0
        let returnedIncidentPowerFraction = (totalEmitted > 0) ? totalDeposited / totalEmitted : 0
        let capturedFraction = (totalEmitted > 0) ? totalCaptured / totalEmitted : 0
        let escapedFraction = (totalEmitted > 0) ? totalEscaped / totalEmitted : 0
        let invalidFraction = (totalEmitted > 0) ? totalInvalid / totalEmitted : 0
        func fractionInvalid(for reason: InvalidReason) -> Double {
            (totalEmitted > 0) ? invalidByReason[reason, default: 0.0] / totalEmitted : 0
        }

        let kernel = RadialTransferKernel(
            emitterBinCount: nE, outputBinCount: nR,
            incidentToEmitters: incidentToEmitters,
            incidentToOutput: incidentToOutput,
            returnedPath: returnedPath, capturedPath: capturedPath,
            escapedPath: escapedPath, invalidPath: invalidPath)
        let iteration = iterateTransfer(
            kernel: kernel, primarySource: primarySource,
            reprocessingFraction: reprocessingFraction,
            bounces: max(c.bounces, 1), firstBounceOutput: landDep)

        // Both radial projections of the same transfer column must reconstruct
        // the same incident power. Include the direct one-bounce oracle in this
        // closure diagnostic.
        var transferColumnResidual = 0.0
        for source in 0..<nE {
            var emitterColumnSum = 0.0
            var outputColumnSum = 0.0
            for receiver in 0..<nE {
                emitterColumnSum += incidentToEmitters[receiver * nE + source]
            }
            for receiver in 0..<nR {
                outputColumnSum += incidentToOutput[receiver * nE + source]
            }
            let directional = returnedPath[source] + capturedPath[source]
                            + escapedPath[source] + invalidPath[source]
            transferColumnResidual = max(transferColumnResidual, abs(directional - 1.0))
            transferColumnResidual = max(
                transferColumnResidual,
                abs(emitterColumnSum - outputColumnSum) / max(abs(emitterColumnSum), 1e-30))
        }
        let firstBounceFromMatrix = applyTransfer(
            incidentToOutput, rows: nR, columns: nE, source: primarySource)
        let firstBounceMatrixScale = max(landDep.reduce(0.0) { $0 + abs($1) }, 1e-30)
        let firstBounceMatrixResidual = zip(firstBounceFromMatrix, landDep)
            .reduce(0.0) { $0 + abs($1.0 - $1.1) } / firstBounceMatrixScale
        transferColumnResidual = max(transferColumnResidual, firstBounceMatrixResidual)

        // The endpoint nodes own half-width log-r control volumes; interior nodes
        // own the half distance to each neighbour. This partitions [r_in,r_out]
        // exactly instead of over-counting both endpoints as full annuli.
        let logWidths = logControlWidths(radii)
        var outputAreas = [Double](repeating: 0, count: nR)
        var reprocessedFlux = [Double](repeating: 0, count: nR)
        for j in 0..<nR {
            outputAreas[j] = properAnnulusArea(r: radii[j], a: a, dlnr: logWidths[j])
            if outputAreas[j] > 0.0 {
                reprocessedFlux[j] = iteration.reprocessedOutputPower[j] / outputAreas[j]
            }
        }
        let reconstructedPower = zip(reprocessedFlux, outputAreas).reduce(0.0) { $0 + $1.0 * $1.1 }
        let depositedPower = iteration.reprocessedOutputPower.reduce(0.0, +)
        let controlVolumeEnergyResidual = abs(reconstructedPower - depositedPower)
                                        / max(abs(depositedPower), 1e-30)

        // E=T_tot/T_NT is undefined at a zero-torque boundary where F_NT=0.
        // Keep the physical additive returned flux above, and only extrapolate
        // the multiplicative representation in log radius. No NT floor or hard
        // temperature cap enters the scientific result.
        var enhancement = [Double](repeating: .nan, count: nR)
        for j in 0..<nR {
            let f = fluxNT(radii[j])
            if f.isFinite && f > 0.0 {
                enhancement[j] = pow(max((f + reprocessedFlux[j]) / f, 1.0), 0.25)
            }
        }
        let extrapolatedBins = extrapolateUndefinedEnhancement(&enhancement, radii: radii)
        let peak = enhancement.max() ?? 1.0
        let firstBounceLedgerResidual = abs(
            returningFraction + capturedFraction + escapedFraction + invalidFraction - 1.0)

        return Result(radii: radii, enhancement: enhancement,
                      returningFraction: returningFraction,
                      returnedIncidentPowerFraction: returnedIncidentPowerFraction,
                      capturedFraction: capturedFraction,
                      escapedFraction: escapedFraction,
                      invalidFraction: invalidFraction,
                      invalidStepLimitFraction: fractionInvalid(for: .stepLimit),
                      invalidAdaptiveStepFraction: fractionInvalid(for: .adaptiveStep),
                      invalidForbiddenPotentialFraction: fractionInvalid(for: .forbiddenPotential),
                      invalidProjectionFraction: fractionInvalid(for: .projection),
                      invalidTransferFraction: fractionInvalid(for: .transfer),
                      generations: iteration.generations,
                      totalReturnedIncidentPowerFraction: iteration.totalIncidentPowerFraction,
                      totalReprocessedPowerFraction: iteration.totalReprocessedPowerFraction,
                      reprocessingFraction: reprocessingFraction,
                      primaryEmittedPower: primaryPower,
                      outputControlAreas: outputAreas,
                      reprocessedFlux: reprocessedFlux,
                      controlVolumeEnergyResidual: controlVolumeEnergyResidual,
                      firstBounceLedgerResidual: firstBounceLedgerResidual,
                      transferColumnResidual: transferColumnResidual,
                      extrapolatedEnhancementBinCount: extrapolatedBins,
                      peakEnhancement: peak,
                      maxHamiltonianResidual: maxHamiltonianResidual,
                      maxCarterDrift: maxCarterDrift,
                      maxConstraintCorrection: maxConstraintCorrection)
    }

    // MARK: - Radius-resolved reprocessing recurrence

    /// Row-major transfer matrices plus per-source directional outcomes. The
    /// incident matrices include g^2; the path arrays intentionally do not.
    struct RadialTransferKernel {
        let emitterBinCount: Int
        let outputBinCount: Int
        let incidentToEmitters: [Double]
        let incidentToOutput: [Double]
        let returnedPath: [Double]
        let capturedPath: [Double]
        let escapedPath: [Double]
        let invalidPath: [Double]
    }

    struct TransferIteration {
        let reprocessedOutputPower: [Double]
        let generations: [GenerationDiagnostic]
        let totalIncidentPowerFraction: Double
        let totalReprocessedPowerFraction: Double
    }

    /// Matrix-vector application kept internal so the standalone validator can
    /// exercise the exact recurrence without launching geodesics.
    static func applyTransfer(_ matrix: [Double], rows: Int, columns: Int,
                              source: [Double]) -> [Double] {
        precondition(rows >= 0 && columns >= 0)
        precondition(matrix.count == rows * columns && source.count == columns)
        var result = [Double](repeating: 0.0, count: rows)
        for row in 0..<rows {
            var sum = 0.0
            let offset = row * columns
            for column in 0..<columns {
                sum += matrix[offset + column] * source[column]
            }
            result[row] = sum
        }
        return result
    }

    private static func weightedSum(_ coefficient: [Double], _ source: [Double]) -> Double {
        precondition(coefficient.count == source.count)
        var sum = 0.0
        for i in coefficient.indices { sum += coefficient[i] * source[i] }
        return sum
    }

    /// Iterate K on the local reprocessed source:
    ///
    ///     I_n = K S_(n-1),  S_n = epsilon I_n
    ///
    /// where epsilon is `reprocessingFraction`. `firstBounceOutput` is optional
    /// only to retain the historical ray-by-ray accumulation order for the
    /// one-bounce numerical regression; all later generations use K directly.
    static func iterateTransfer(kernel: RadialTransferKernel,
                                primarySource: [Double],
                                reprocessingFraction: Double,
                                bounces: Int,
                                firstBounceOutput: [Double]? = nil) -> TransferIteration {
        let nE = kernel.emitterBinCount
        let nR = kernel.outputBinCount
        precondition(primarySource.count == nE)
        precondition(kernel.incidentToEmitters.count == nE * nE)
        precondition(kernel.incidentToOutput.count == nR * nE)
        precondition(kernel.returnedPath.count == nE)
        precondition(kernel.capturedPath.count == nE)
        precondition(kernel.escapedPath.count == nE)
        precondition(kernel.invalidPath.count == nE)
        if let firstBounceOutput { precondition(firstBounceOutput.count == nR) }

        let epsilon = min(max(reprocessingFraction, 0.0), 1.0)
        let primaryPower = primarySource.reduce(0.0, +)
        guard primaryPower > 0.0, primaryPower.isFinite else {
            return TransferIteration(reprocessedOutputPower: [Double](repeating: 0.0, count: nR),
                                     generations: [], totalIncidentPowerFraction: 0.0,
                                     totalReprocessedPowerFraction: 0.0)
        }

        var source = primarySource
        var deposited = [Double](repeating: 0.0, count: nR)
        var generations: [GenerationDiagnostic] = []
        var totalIncidentFraction = 0.0
        var totalReprocessedFraction = 0.0

        for bounce in 1...max(bounces, 1) {
            let incidentEmitter = applyTransfer(
                kernel.incidentToEmitters, rows: nE, columns: nE, source: source)
            let matrixOutput = applyTransfer(
                kernel.incidentToOutput, rows: nR, columns: nE, source: source)
            let incidentOutput = (bounce == 1 && firstBounceOutput != nil)
                ? firstBounceOutput! : matrixOutput

            let emittedPower = source.reduce(0.0, +)
            let returnedPower = weightedSum(kernel.returnedPath, source)
            let capturedPower = weightedSum(kernel.capturedPath, source)
            let escapedPower = weightedSum(kernel.escapedPath, source)
            let invalidPower = weightedSum(kernel.invalidPath, source)
            let incidentEmitterPower = incidentEmitter.reduce(0.0, +)
            let incidentOutputPower = incidentOutput.reduce(0.0, +)
            let reprocessedPower = epsilon * incidentEmitterPower
            let directionalLedgerResidual = abs(
                emittedPower - returnedPower - capturedPower - escapedPower - invalidPower)
                / primaryPower
            let radialDepositionResidual = abs(incidentEmitterPower - incidentOutputPower)
                / max(abs(incidentEmitterPower), 1e-30)

            generations.append(GenerationDiagnostic(
                bounce: bounce,
                emittedPowerFraction: emittedPower / primaryPower,
                returningPathPowerFraction: returnedPower / primaryPower,
                incidentPowerFraction: incidentEmitterPower / primaryPower,
                reprocessedPowerFraction: reprocessedPower / primaryPower,
                capturedPathPowerFraction: capturedPower / primaryPower,
                escapedPathPowerFraction: escapedPower / primaryPower,
                invalidPathPowerFraction: invalidPower / primaryPower,
                directionalLedgerResidual: directionalLedgerResidual,
                radialDepositionResidual: radialDepositionResidual))

            totalIncidentFraction += incidentEmitterPower / primaryPower
            totalReprocessedFraction += reprocessedPower / primaryPower
            for j in 0..<nR { deposited[j] += epsilon * incidentOutput[j] }
            source = incidentEmitter.map { epsilon * $0 }
        }

        return TransferIteration(reprocessedOutputPower: deposited,
                                 generations: generations,
                                 totalIncidentPowerFraction: totalIncidentFraction,
                                 totalReprocessedPowerFraction: totalReprocessedFraction)
    }

    /// Lumped log-radius control widths for a nodal grid. The endpoint cells own
    /// half an interval, so the widths sum exactly to ln(r_out/r_in).
    static func logControlWidths(_ radii: [Double]) -> [Double] {
        guard radii.count > 1 else { return [Double](repeating: 0.0, count: radii.count) }
        let x = radii.map { log(max($0, 1e-300)) }
        var widths = [Double](repeating: 0.0, count: radii.count)
        widths[0] = 0.5 * (x[1] - x[0])
        for i in 1..<(radii.count - 1) { widths[i] = 0.5 * (x[i + 1] - x[i - 1]) }
        widths[radii.count - 1] = 0.5 * (x[radii.count - 1] - x[radii.count - 2])
        return widths
    }

    /// Fill only bins where the multiplicative enhancement is undefined. This is
    /// a representation bridge at F_NT=0, not a floor on the additive flux and
    /// not a cap on the physical temperature response.
    @discardableResult
    static func extrapolateUndefinedEnhancement(_ values: inout [Double],
                                                 radii: [Double]) -> Int {
        precondition(values.count == radii.count)
        let missing = values.indices.filter { !values[$0].isFinite || values[$0] < 1.0 }
        guard !missing.isEmpty else { return 0 }
        let valid = values.indices.filter { values[$0].isFinite && values[$0] >= 1.0 }
        guard !valid.isEmpty else {
            for i in values.indices { values[i] = 1.0 }
            return missing.count
        }

        let x = radii.map { log(max($0, 1e-300)) }
        for i in missing {
            let lower = valid.last { $0 < i }
            let upper = valid.first { $0 > i }
            let pair: (Int, Int)?
            if let lower, let upper {
                pair = (lower, upper)
            } else if upper != nil && valid.count >= 2 {
                pair = (valid[0], valid[1])
            } else if lower != nil && valid.count >= 2 {
                pair = (valid[valid.count - 2], valid[valid.count - 1])
            } else {
                pair = nil
            }

            if let (i0, i1) = pair {
                let y0 = log(max(values[i0], 1.0))
                let y1 = log(max(values[i1], 1.0))
                let t = (x[i] - x[i0]) / max(x[i1] - x[i0], 1e-30)
                let candidate = exp(max(y0 + t * (y1 - y0), 0.0))
                values[i] = candidate.isFinite ? candidate : values[i0]
            } else {
                values[i] = values[valid[0]]
            }
        }
        return missing.count
    }

    // MARK: - Kerr helpers (M = 1)

    static func horizonRadius(_ a: Double) -> Double { 1.0 + sqrt(max(1.0 - a * a, 0.0)) }

    /// Circular equatorial geodesic orbit frame. The orbit direction stays
    /// positive while signed `a` selects prograde/retrograde relative to the hole.
    struct OrbitFrame {
        let ut: Double     // u^t
        let uphi: Double   // u^phi
        let omega: Double  // d(phi)/dt
        init(r: Double, a: Double) {
            let rr = max(r, 1e-6)
            let omega = 1.0 / (pow(rr, 1.5) + a)
            let gtt = -(1.0 - 2.0 / rr)
            let gtp = -2.0 * a / rr
            let gpp = rr * rr + a * a + 2.0 * a * a / rr
            let norm = -(gtt + 2.0 * omega * gtp + omega * omega * gpp)
            let ut = 1.0 / sqrt(max(norm, 1e-12))
            self.omega = omega
            self.ut = ut
            self.uphi = omega * ut
        }

        func normalizationResidual(r: Double, a: Double) -> Double {
            let rr = max(r, 1e-6)
            let gtt = -(1.0 - 2.0 / rr)
            let gtp = -2.0 * a / rr
            let gpp = rr * rr + a * a + 2.0 * a * a / rr
            return gtt * ut * ut + 2.0 * gtp * ut * uphi + gpp * uphi * uphi + 1.0
        }
    }

    /// Proper area of a comoving equatorial annulus. The spatial projector in
    /// the azimuthal direction is h_phi_phi = g_phi_phi + u_phi^2.
    static func properAnnulusArea(r: Double, a: Double, dlnr: Double) -> Double {
        let rr = max(r, horizonRadius(a) * 1.000001)
        let delta = rr * rr - 2.0 * rr + a * a
        let grr = rr * rr / max(delta, 1e-12)
        let gtp = -2.0 * a / rr
        let gpp = rr * rr + a * a + 2.0 * a * a / rr
        let orbit = OrbitFrame(r: rr, a: a)
        let uPhi = gtp * orbit.ut + gpp * orbit.uphi
        let radialWidth = rr * dlnr
        return 2.0 * Double.pi * sqrt(max(grr * (gpp + uPhi * uPhi), 0.0)) * radialWidth
    }

    /// Orthonormal comoving tetrad of a circular equatorial emitter and the map
    /// from a comoving emission direction to Boyer-Lindquist photon momenta.
    struct EmitterFrame {
        let r: Double, a: Double
        let orbit: OrbitFrame
        // e_(phi) = A d_t + B d_phi (unit, orthogonal to u, in the t-phi plane).
        let ephiT: Double, ephiP: Double
        // metric (equator, M=1)
        let gtt: Double, gtp: Double, gpp: Double, grr: Double, gthth: Double
        let deltaOverR: Double  // sqrt(Delta)/r for the radial leg

        init(r: Double, a: Double) {
            self.r = r; self.a = a
            self.orbit = OrbitFrame(r: r, a: a)
            let rr = r
            let delta = rr * rr - 2.0 * rr + a * a
            gtt = -(1.0 - 2.0 / rr)
            gtp = -2.0 * a / rr
            gpp = rr * rr + a * a + 2.0 * a * a / rr
            grr = rr * rr / max(delta, 1e-9)
            gthth = rr * rr
            deltaOverR = sqrt(max(delta, 0.0)) / rr

            // Solve e_(phi) = A d_t + B d_phi with e_(phi).u = 0, |e_(phi)| = 1.
            let ut = orbit.ut, up = orbit.uphi
            // u.e = A(gtt ut + gtp up) + B(gtp ut + gpp up) = 0  -> A/B = -(gtp ut+gpp up)/(gtt ut+gtp up)
            let c1 = gtt * ut + gtp * up
            let c2 = gtp * ut + gpp * up
            // choose B, A along the orthogonal direction
            var A = c2
            var B = -c1
            // normalize: gtt A^2 + 2 gtp A B + gpp B^2 = 1
            let norm2 = gtt * A * A + 2.0 * gtp * A * B + gpp * B * B
            let inv = 1.0 / sqrt(max(norm2, 1e-12))
            A *= inv; B *= inv
            self.ephiT = A; self.ephiP = B
        }

        /// Comoving direction (alpha from disk normal, beta azimuth) -> conserved
        /// (E, L) and initial momenta (p_r, p_theta). `up` selects the hemisphere.
        func photon(alpha: Double, beta: Double, cosA: Double, sinA: Double, up: Bool)
            -> (E: Double, L: Double, pr: Double, ptheta: Double) {
            // Contravariant momentum in BL from the tetrad legs (E_com = 1):
            //   p = e_(t) + sinA cosB e_(r) + sinA sinB e_(phi) + cosA e_(zhat)
            // e_(t) = u ; e_(r)^r = sqrt(Delta)/r ; e_(phi) = A d_t + B d_phi ;
            // e_(zhat) = -e_(theta) = -(1/r) d_theta  (upward = decreasing theta).
            let zsign = up ? 1.0 : -1.0
            let pt = orbit.ut + sinA * sin(beta) * ephiT
            let pph = orbit.uphi + sinA * sin(beta) * ephiP
            let pr_con = sinA * cos(beta) * deltaOverR            // p^r
            let pth_con = zsign * cosA * (-1.0 / r)               // p^theta
            // Lower indices.
            let p_t = gtt * pt + gtp * pph
            let p_ph = gtp * pt + gpp * pph
            let p_r = grr * pr_con
            let p_th = gthth * pth_con
            let E = -p_t
            let L = p_ph
            return (E, L, p_r, p_th)
        }
    }

    // MARK: - Geodesic integration (Carter-separated, Mino time)

    enum OutcomeKind { case captured, escaped, returned, invalid }
    enum InvalidReason: Hashable {
        case none
        case stepLimit
        case adaptiveStep
        case forbiddenPotential
        case projection
        case transfer
    }
    struct Outcome {
        let kind: OutcomeKind
        let invalidReason: InvalidReason
        let rLand: Double
        let maxHamiltonianResidual: Double
        let maxCarterDrift: Double
        let maxConstraintCorrection: Double
    }

    /// Inverse-metric components (Boyer-Lindquist, M=1).
    private static func invMetric(_ r: Double, _ theta: Double, _ a: Double)
        -> (gtt: Double, gtp: Double, gpp: Double, grr: Double, gthth: Double) {
        let sin2 = max(sin(theta) * sin(theta), 1e-12)
        let cos2 = cos(theta) * cos(theta)
        let sigma = r * r + a * a * cos2
        let delta = r * r - 2.0 * r + a * a
        let sd = max(sigma * delta, 1e-12)
        let gtt = -((r * r + a * a) * (r * r + a * a) - a * a * delta * sin2) / sd
        let gtp = -(2.0 * a * r) / sd
        let gpp = (delta - a * a * sin2) / (sd * sin2)
        let grr = delta / sigma
        let gthth = 1.0 / sigma
        return (gtt, gtp, gpp, grr, gthth)
    }

    static func hamiltonian(_ r: Double, _ theta: Double, _ pr: Double, _ ptheta: Double,
                            E: Double, L: Double, a: Double) -> Double {
        let m = invMetric(r, theta, a)
        return 0.5 * (m.gtt * E * E - 2.0 * m.gtp * E * L + m.gpp * L * L
                    + m.grr * pr * pr + m.gthth * ptheta * ptheta)
    }

    static func carterConstant(_ theta: Double, _ ptheta: Double,
                               E: Double, L: Double, a: Double) -> Double {
        let sin2 = max(sin(theta) * sin(theta), 1e-12)
        let cos2 = cos(theta) * cos(theta)
        return ptheta * ptheta + cos2 * (L * L / sin2 - a * a * E * E)
    }

    struct MinoState {
        var r: Double
        var radialVelocity: Double
        var theta: Double
        var polarVelocity: Double
    }

    static func radialPotential(_ r: Double, E: Double, L: Double, Q: Double, a: Double) -> Double {
        let delta = r * r - 2.0 * r + a * a
        let p = E * (r * r + a * a) - a * L
        let k = Q + (L - a * E) * (L - a * E)
        return p * p - delta * k
    }

    static func polarPotential(_ theta: Double, E: Double, L: Double, Q: Double, a: Double) -> Double {
        let sin2 = max(sin(theta) * sin(theta), 1e-14)
        let cos2 = cos(theta) * cos(theta)
        return Q + a * a * E * E * cos2 - L * L * cos2 / sin2
    }

    private static func minoDerivative(_ s: MinoState, E: Double, L: Double, Q: Double, a: Double) -> MinoState {
        let p = E * (s.r * s.r + a * a) - a * L
        let k = Q + (L - a * E) * (L - a * E)
        let radialAcceleration = 2.0 * E * s.r * p - (s.r - 1.0) * k
        let sinTheta = sin(s.theta)
        let cosTheta = cos(s.theta)
        let sin3 = max(abs(sinTheta * sinTheta * sinTheta), 1e-14)
        let signedSin3 = (sinTheta < 0.0) ? -sin3 : sin3
        let polarAcceleration = -a * a * E * E * cosTheta * sinTheta
                              + L * L * cosTheta / signedSin3
        return MinoState(r: s.radialVelocity,
                         radialVelocity: radialAcceleration,
                         theta: s.polarVelocity,
                         polarVelocity: polarAcceleration)
    }

    private static func add(_ s: MinoState, _ k: MinoState, _ scale: Double) -> MinoState {
        MinoState(r: s.r + scale * k.r,
                  radialVelocity: s.radialVelocity + scale * k.radialVelocity,
                  theta: s.theta + scale * k.theta,
                  polarVelocity: s.polarVelocity + scale * k.polarVelocity)
    }

    private static func minoRK4(_ s: MinoState, step h: Double,
                                E: Double, L: Double, Q: Double, a: Double) -> MinoState {
        let k1 = minoDerivative(s, E: E, L: L, Q: Q, a: a)
        let k2 = minoDerivative(add(s, k1, 0.5 * h), E: E, L: L, Q: Q, a: a)
        let k3 = minoDerivative(add(s, k2, 0.5 * h), E: E, L: L, Q: Q, a: a)
        let k4 = minoDerivative(add(s, k3, h), E: E, L: L, Q: Q, a: a)
        return MinoState(
            r: s.r + h * (k1.r + 2.0 * k2.r + 2.0 * k3.r + k4.r) / 6.0,
            radialVelocity: s.radialVelocity + h * (k1.radialVelocity + 2.0 * k2.radialVelocity + 2.0 * k3.radialVelocity + k4.radialVelocity) / 6.0,
            theta: s.theta + h * (k1.theta + 2.0 * k2.theta + 2.0 * k3.theta + k4.theta) / 6.0,
            polarVelocity: s.polarVelocity + h * (k1.polarVelocity + 2.0 * k2.polarVelocity + 2.0 * k3.polarVelocity + k4.polarVelocity) / 6.0
        )
    }

    private static func minoRelativeError(_ lhs: MinoState, _ rhs: MinoState) -> Double {
        let er = abs(lhs.r - rhs.r) / max(abs(rhs.r), 1.0)
        let evr = abs(lhs.radialVelocity - rhs.radialVelocity) / max(abs(rhs.radialVelocity), 1.0)
        let et = abs(lhs.theta - rhs.theta)
        let evt = abs(lhs.polarVelocity - rhs.polarVelocity) / max(abs(rhs.polarVelocity), 1.0)
        return max(max(er, evr), max(et, evt))
    }

    /// Cubic-Hermite dense output for one accepted Mino-time step. Endpoint
    /// velocities are derivatives with respect to Mino time, while `t` is the
    /// normalized interval coordinate in [0,1].
    static func minoHermitePosition(_ p0: Double, _ v0: Double,
                                    _ p1: Double, _ v1: Double,
                                    step h: Double, at t: Double) -> Double {
        let x = min(max(t, 0.0), 1.0)
        let x2 = x * x
        let x3 = x2 * x
        let h00 = 2.0 * x3 - 3.0 * x2 + 1.0
        let h10 = x3 - 2.0 * x2 + x
        let h01 = -2.0 * x3 + 3.0 * x2
        let h11 = x3 - x2
        return h00 * p0 + h10 * h * v0 + h01 * p1 + h11 * h * v1
    }

    static func minoHermiteVelocity(_ p0: Double, _ v0: Double,
                                    _ p1: Double, _ v1: Double,
                                    step h: Double, at t: Double) -> Double {
        guard h > 0.0 else { return v0 }
        let x = min(max(t, 0.0), 1.0)
        let x2 = x * x
        let dh00 = 6.0 * x2 - 6.0 * x
        let dh10 = 3.0 * x2 - 4.0 * x + 1.0
        let dh01 = -6.0 * x2 + 6.0 * x
        let dh11 = 3.0 * x2 - 2.0 * x
        return (dh00 * p0 + dh01 * p1) / h + dh10 * v0 + dh11 * v1
    }

    /// Locate a bracketed event on the Hermite dense output. This deliberately
    /// requires an endpoint bracket: no unbracketed polynomial root is allowed
    /// to create a physical terminal classification.
    static func minoHermiteRoot(_ p0: Double, _ v0: Double,
                               _ p1: Double, _ v1: Double,
                               step h: Double, target: Double) -> Double? {
        let f0 = p0 - target
        let f1 = p1 - target
        if f0 == 0.0 { return 0.0 }
        if f1 == 0.0 { return 1.0 }
        guard f0.isFinite, f1.isFinite, (f0 < 0.0) != (f1 < 0.0) else { return nil }
        var lo = 0.0
        var hi = 1.0
        var flo = f0
        let scale = max(max(abs(p0), abs(p1)), max(abs(target), 1.0))
        for _ in 0..<64 {
            let mid = 0.5 * (lo + hi)
            let fm = minoHermitePosition(p0, v0, p1, v1, step: h, at: mid) - target
            if !fm.isFinite { return nil }
            if abs(fm) <= 1e-13 * scale || hi - lo <= 1e-13 {
                return mid
            }
            if (flo < 0.0) != (fm < 0.0) {
                hi = mid
            } else {
                lo = mid
                flo = fm
            }
        }
        return 0.5 * (lo + hi)
    }

    static func integrate(a: Double, rHorizon: Double, rIn: Double, rOut: Double,
                          r0: Double, E: Double, L: Double, pr0: Double, ptheta0: Double,
                          up: Bool) -> Outcome {
        let theta0 = Double.pi / 2.0
        let delta0 = r0 * r0 - 2.0 * r0 + a * a
        let q = carterConstant(theta0, ptheta0, E: E, L: L, a: a)
        var state = MinoState(r: r0,
                              radialVelocity: delta0 * pr0,
                              theta: theta0,
                              polarVelocity: ptheta0)
        let escapeStop = max(rOut * 1.35, r0 * 1.35)
        // The disk is razor-thin; a photon has genuinely "left" it (rather than
        // skimmed the surface at emission) only once its latitude excursion is
        // numerically resolvable. A former 0.05-rad threshold incorrectly
        // removed shallow rays that Cunningham's razor-thin transfer kernel
        // counts as nearby returns. The prior-step `hasLeft` gate already keeps
        // the emission point from being mistaken for a landing.
        let excursionThresh = 1e-8
        var hasLeft = false
        let maxSteps = 100000
        let carterScale = max(abs(q), E * E, 1.0)
        var maxHamiltonianResidual = 0.0
        var maxCarterDrift = 0.0
        var maxConstraintCorrection = 0.0

        func finished(_ kind: OutcomeKind, _ radius: Double,
                      reason: InvalidReason = .none) -> Outcome {
            Outcome(kind: kind, invalidReason: reason, rLand: radius,
                    maxHamiltonianResidual: maxHamiltonianResidual,
                    maxCarterDrift: maxCarterDrift,
                    maxConstraintCorrection: maxConstraintCorrection)
        }

        for _ in 0..<maxSteps {
            let previous = state
            var h = 0.005 / max(abs(state.r), 1.0)
            var accepted: MinoState? = nil
            // Near a radial/polar turning point the embedded comparison can
            // require a much smaller Mino step. Keep the same error tolerance
            // and permit deeper subdivision instead of accepting a loose step.
            for _ in 0..<24 {
                let full = minoRK4(state, step: h, E: E, L: L, Q: q, a: a)
                let half0 = minoRK4(state, step: 0.5 * h, E: E, L: L, Q: q, a: a)
                let half1 = minoRK4(half0, step: 0.5 * h, E: E, L: L, Q: q, a: a)
                if minoRelativeError(full, half1) <= 1e-11 {
                    accepted = half1
                    break
                }
                h *= 0.5
            }
            guard var rawNext = accepted,
                  rawNext.r.isFinite, rawNext.radialVelocity.isFinite,
                  rawNext.theta.isFinite, rawNext.polarVelocity.isFinite else {
                return finished(.invalid, state.r, reason: .adaptiveStep)
            }
            var reflectedAtPole = false
            if rawNext.theta < 0.0 {
                rawNext.theta = -rawNext.theta
                rawNext.polarVelocity = -rawNext.polarVelocity
                reflectedAtPole = true
            } else if rawNext.theta > Double.pi {
                rawNext.theta = 2.0 * Double.pi - rawNext.theta
                rawNext.polarVelocity = -rawNext.polarVelocity
                reflectedAtPole = true
            }

            // Audit the raw accepted RK state before any constraint projection.
            // A projection must never make a drifting geodesic appear conserved.
            let rPotential = radialPotential(rawNext.r, E: E, L: L, Q: q, a: a)
            let tPotential = polarPotential(rawNext.theta, E: E, L: L, Q: q, a: a)
            let rScale = max(abs(rPotential), rawNext.radialVelocity * rawNext.radialVelocity, 1.0)
            let tScale = max(abs(tPotential), rawNext.polarVelocity * rawNext.polarVelocity, 1.0)
            if rPotential < -1e-10 * rScale || tPotential < -1e-10 * tScale {
                return finished(.invalid, state.r, reason: .forbiddenPotential)
            }
            let radialMagnitude = sqrt(max(rPotential, 0.0))
            let polarMagnitude = sqrt(max(tPotential, 0.0))
            let radialCorrection = abs(abs(rawNext.radialVelocity) - radialMagnitude) / sqrt(rScale)
            let polarCorrection = abs(abs(rawNext.polarVelocity) - polarMagnitude) / sqrt(tScale)
            let correction = max(radialCorrection, polarCorrection)
            maxConstraintCorrection = max(maxConstraintCorrection, correction)
            if correction > 1e-4 { return finished(.invalid, state.r, reason: .projection) }

            // Boyer-Lindquist inverse-metric components become ill-conditioned
            // at Delta=0, so the Hamiltonian audit is evaluated only on the
            // exterior raw endpoint. The separated R/Theta residual above
            // remains regular and is audited through an actual horizon crossing.
            let rawDelta = rawNext.r * rawNext.r - 2.0 * rawNext.r + a * a
            if rawNext.r > rHorizon && abs(rawDelta) > 1e-10 {
                let rawPr = rawNext.radialVelocity / rawDelta
                let hResidual = abs(hamiltonian(rawNext.r, rawNext.theta, rawPr,
                                                rawNext.polarVelocity,
                                                E: E, L: L, a: a)) / max(E * E, 1.0)
                if !hResidual.isFinite {
                    return finished(.invalid, state.r, reason: .adaptiveStep)
                }
                maxHamiltonianResidual = max(maxHamiltonianResidual, hResidual)
            }
            let qNow = carterConstant(rawNext.theta, rawNext.polarVelocity,
                                      E: E, L: L, a: a)
            let qDrift = abs(qNow - q) / carterScale
            if !qDrift.isFinite {
                return finished(.invalid, state.r, reason: .adaptiveStep)
            }
            maxCarterDrift = max(maxCarterDrift, qDrift)

            // Build bracketed dense-output terminal candidates and select the
            // earliest event in this accepted step. The old r_+*1.001 excision
            // and linear landing interpolation systematically biased capture and
            // return radii; the physical boundaries are r=r_+, theta=pi/2, and
            // the configured escape surface.
            var terminalKind: OutcomeKind? = nil
            var terminalT = Double.infinity
            var terminalRadius = rawNext.r

            if previous.r > rHorizon && rawNext.r <= rHorizon,
               let t = minoHermiteRoot(previous.r, previous.radialVelocity,
                                       rawNext.r, rawNext.radialVelocity,
                                       step: h, target: rHorizon) {
                terminalKind = .captured
                terminalT = t
                terminalRadius = rHorizon
            }

            // Genuine equatorial re-crossing: only once the ray has actually
            // left the disk (hasLeft, set from PRIOR steps). A step reflected at
            // a coordinate pole cannot also supply a continuous theta Hermite
            // segment, so it is deliberately excluded from this event test.
            let d0 = previous.theta - Double.pi / 2.0
            let d1 = rawNext.theta - Double.pi / 2.0
            if hasLeft && !reflectedAtPole && d0 != 0.0 && ((d0 < 0) != (d1 < 0)),
               let t = minoHermiteRoot(previous.theta, previous.polarVelocity,
                                       rawNext.theta, rawNext.polarVelocity,
                                       step: h, target: Double.pi / 2.0) {
                let rLand = minoHermitePosition(previous.r, previous.radialVelocity,
                                                rawNext.r, rawNext.radialVelocity,
                                                step: h, at: t)
                if rLand.isFinite && rLand >= rIn && rLand <= rOut && t < terminalT {
                    terminalKind = .returned
                    terminalT = t
                    terminalRadius = min(max(rLand, rIn), rOut)
                }
                // Crossing the equatorial plane where no disk is present is not
                // capture or escape. Continue until a later disk intersection,
                // actual horizon crossing, or outward escape boundary.
            }

            if previous.r < escapeStop && rawNext.r >= escapeStop,
               let t = minoHermiteRoot(previous.r, previous.radialVelocity,
                                       rawNext.r, rawNext.radialVelocity,
                                       step: h, target: escapeStop),
               minoHermiteVelocity(previous.r, previous.radialVelocity,
                                   rawNext.r, rawNext.radialVelocity,
                                   step: h, at: t) > 0.0,
               t < terminalT {
                terminalKind = .escaped
                terminalT = t
                terminalRadius = escapeStop
            }

            if let terminalKind {
                return finished(terminalKind, terminalRadius)
            }

            // Only a non-terminal state is projected back onto the separated
            // first integrals. Its pre-projection correction has already been
            // recorded and gated above.
            var next = rawNext
            next.radialVelocity = (next.radialVelocity < 0.0) ? -radialMagnitude : radialMagnitude
            next.polarVelocity = (next.polarVelocity < 0.0) ? -polarMagnitude : polarMagnitude
            state = next
            if abs(state.theta - Double.pi / 2.0) > excursionThresh { hasLeft = true }
        }
        return finished(.invalid, state.r, reason: .stepLimit)
    }

    // MARK: - Novikov-Thorne flux shape (Page-Thorne), Swift port

    /// Relativistic NT flux shape f(r) (Page & Thorne 1974), mirroring the Metal
    /// implementation `disk_nt_flux_shape` in disk_models.metal so the CPU
    /// transfer uses the same emission-weighting as the GPU temperature.
    /// r, rms in M units; returns 0 outside the disk.
    static func ntFluxShape(_ rM: Double, rms rMsM: Double, a: Double) -> Double {
        guard rM > rMsM else { return 0 }
        let aSafe = min(max(a, -0.999), 0.999)
        let x = sqrt(max(rM, 1e-12))
        let x0 = sqrt(max(rMsM, 1e-12))
        let psi = acos(min(max(aSafe, -0.999999), 0.999999)) / 3.0
        let x1 = 2.0 * cos(psi - Double.pi / 3.0)
        let x2 = 2.0 * cos(psi + Double.pi / 3.0)
        let x3 = -2.0 * cos(psi)
        let f0 = x - x0 - 1.5 * aSafe * log(max(x / max(x0, 1e-12), 1e-12))
        func safeDen(_ v: Double) -> Double { abs(v) > 1e-12 ? v : (v < 0 ? -1e-12 : 1e-12) }
        let d1 = safeDen(x1 * (x1 - x2) * (x1 - x3))
        let d2 = safeDen(x2 * (x2 - x1) * (x2 - x3))
        let d3 = safeDen(x3 * (x3 - x1) * (x3 - x2))
        let t1 = 3.0 * pow(x1 - aSafe, 2.0) / d1
        let t2 = 3.0 * pow(x2 - aSafe, 2.0) / d2
        let t3 = 3.0 * pow(x3 - aSafe, 2.0) / d3
        let e1 = safeDen(x0 - x1), e2 = safeDen(x0 - x2), e3 = safeDen(x0 - x3)
        let l1 = log(max((x - x1) / e1, 1e-12))
        let l2 = log(max((x - x2) / e2, 1e-12))
        let l3 = log(max((x - x3) / e3, 1e-12))
        let q = f0 - t1 * l1 - t2 * l2 - t3 * l3
        let den = max(4.0 * Double.pi * rM * x * x * (x * x * x - 3.0 * x + 2.0 * aSafe), 1e-12)
        let fpt = 1.5 * q / den
        return (fpt.isFinite && fpt > 0) ? fpt : 0
    }

    // MARK: - PackedParams LUT

    struct PackedProfile {
        var rInMeters: Float
        var invLogSpan: Float
        var lut: [Float]        // exactly 16 E samples, log-r spaced [rIn, rOut]
        var result: Result      // diagnostics for logging/validation
    }

    /// Compute the enhancement profile for a render config and shape it into the
    /// 16-sample log-r LUT the GPU consumes. Returns nil when the effect is off
    /// or out of scope (GRMHD physics mode has its own transfer).
    static func packedProfile(metric: Int32, spin: Double, rsMeters: Double,
                              rInMeters: Double, rOutMeters: Double,
                              strength: Double, bounces: Int,
                              physicsModeID: UInt32) -> PackedProfile? {
        guard strength > 1e-9, physicsModeID != 3 else { return nil }
        guard rsMeters > 0, rOutMeters > rInMeters, rInMeters > 0 else { return nil }
        let a = (metric == 0) ? 0.0 : min(max(spin, -0.9985), 0.9985)
        let massLen = 0.5 * rsMeters
        let rInM = rInMeters / massLen
        let rOutM = min(rOutMeters / massLen, rInM * 400.0)
        // This kernel emits from circular equatorial geodesics. It is not a
        // plunging-flow model, so never manufacture a tetrad below the signed
        // Kerr ISCO by relying on denominator floors in OrbitFrame.
        let circularOrbitInnerM = diskKerrISCOM(a)
        guard rInM >= circularOrbitInnerM * (1.0 - 1.0e-10) else {
            return nil
        }
        let cfg = Config(spin: a, rInner: rInM, rOuter: rOutM,
                         strength: strength, bounces: max(bounces, 1),
                         radialSamples: 16, emitterSamples: 48,
                         polarSamples: 10, azimuthSamples: 14)
        let res = compute(config: cfg) { r in ntFluxShape(r, rms: rInM, a: a) }
        guard res.enhancement.count == 16 else { return nil }
        // Fail closed: the adaptive Carter-separated integrator is not allowed
        // to affect renderer physics unless every sampled ray stays
        // within the explicit null-Hamiltonian and Carter-drift gates.
        guard res.maxHamiltonianResidual < 1e-6,
              res.maxCarterDrift < 1e-5,
              res.maxConstraintCorrection < 1e-4,
              res.invalidFraction < 1e-6,
              res.invalidAdaptiveStepFraction == 0.0,
              res.invalidForbiddenPotentialFraction == 0.0,
              res.invalidProjectionFraction == 0.0,
              res.invalidTransferFraction == 0.0,
              res.firstBounceLedgerResidual < 1e-9,
              res.transferColumnResidual < 1e-9,
              res.controlVolumeEnergyResidual < 1e-9,
              res.generations.count == max(bounces, 1),
              res.generations.allSatisfy({ generation in
                  generation.emittedPowerFraction.isFinite
                  && generation.incidentPowerFraction.isFinite
                  && generation.reprocessedPowerFraction.isFinite
                  && generation.directionalLedgerResidual < 1e-9
                  && generation.radialDepositionResidual < 1e-9
              }) else { return nil }
        let span = log(rOutM / rInM)
        guard span > 1e-6 else { return nil }
        // `compute` already performs an explicit log-radius representation
        // extrapolation only where F_NT=0. Do not reintroduce an NT floor or an
        // arbitrary enhancement ceiling while packing the scientific LUT.
        let lut = res.enhancement
        guard lut.allSatisfy({ $0.isFinite && $0 >= 1.0 }) else { return nil }
        let packedLUT = lut.map { Float($0) }
        guard packedLUT.allSatisfy({ $0.isFinite && $0 >= 1.0 }) else { return nil }
        return PackedProfile(rInMeters: Float(rInM * massLen),
                             invLogSpan: Float(1.0 / span),
                             lut: packedLUT,
                             result: res)
    }

    /// Deposit returning energy into the two nearest output bins (linear in log r).
    private static func accumulateLanding(_ dep: inout [Double], radii: [Double],
                                          rLand: Double, energy: Double) {
        let n = radii.count
        if n == 0 { return }
        if rLand <= radii[0] { dep[0] += energy; return }
        if rLand >= radii[n - 1] { dep[n - 1] += energy; return }
        // binary search
        var lo = 0, hi = n - 1
        while hi - lo > 1 {
            let mid = (lo + hi) / 2
            if radii[mid] <= rLand { lo = mid } else { hi = mid }
        }
        let t = (log(rLand) - log(radii[lo])) / max(log(radii[hi]) - log(radii[lo]), 1e-12)
        dep[lo] += energy * (1.0 - t)
        dep[hi] += energy * t
    }
}
