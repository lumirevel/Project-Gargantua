import Foundation

// EXPERIMENTAL (exp/mri-eddy-calibrated-v2).  Render-metadata ledger of the
// mri-eddy-volume-v1 cloud look: every input that shapes the clouds is filed
// as
//   scienceCalibrated  - matched to a published measurement,
//   physicalDeclared   - the mechanism is physical, the coefficient is chosen,
//   declaredLook       - no literature support; an aesthetic choice that a
//                        science-only render turns off,
// with its value and basis (docs/realism/mri_eddy_v2_science_ledger_v1.md).
// It also reports the relativistic scale-height envelope the shader computes
// per ray (host mirror, same formula, finer radial sampling) and whether the
// thin-disk model is still valid there.
struct MriEddyVolumeLedgerV2: Codable {
    struct Entry: Codable {
        var name: String
        var value: Double
        var basis: String
    }

    var ledger: String
    var scienceCalibrated: [Entry]
    var physicalDeclared: [Entry]
    var declaredLook: [Entry]
    var scienceOnly: Bool               // no active declaredLook entry
    var scaleHeightEnvelope: Double     // max H_phys / H_N (shader: 128 nodes, 5 % margin)
    var maxPhysicalHOverR: Double
    var thinDiskValid: Bool             // max H/r <= 0.1
    var hOverRCapReached: Bool          // H/r hit the 0.3 cap somewhere

    static func make(config: ResolvedRenderConfig) -> MriEddyVolumeLedgerV2? {
        guard config.ksVolumeAspect > 0, config.mriEddyPhysicsVersion == 2 else { return nil }
        let porosity = min(max(config.diskCloudPorosityArg, 0), 0.95)
        let sigma = min(max(config.diskTurbulenceArg, 0), 1.5)
        let clumpy = porosity > 1e-4 && sigma > 1e-4

        var science: [Entry] = [
            Entry(name: "eddyLifetimeOrbits", value: 2.0,
                  basis: "measured co-moving correlation time 0.56-0.71 orbits; MRI turbulence ~1 orbit (Hirose 2009; Lee & Gammie 2021: 2 pi / Omega)"),
            Entry(name: "azimuthalWavenumberScale", value: 0.2,
                  basis: "measured anisotropy 4-7:1, trailing tilt 9-12 deg; MRI correlation ellipse 5-10:1 at 7-20 deg (Guan 2009; Ryan 2017; Lee & Gammie 2021)"),
            Entry(name: "turbulenceSigma", value: sigma,
                  basis: "at 0.8: rms log T_eff 0.03-0.04 dex, between gas-T fluctuations 2-4 % (Kaul 2025) and simulated T_eff spread 0.1-0.2 dex (Dexter & Agol 2011)"),
            Entry(name: "relativisticScaleHeight", value: 1.0,
                  basis: "H = H_N (F_PT / F_N) Omega_N^2 / omega_z^2 with the Kerr vertical epicyclic frequency; no clamp on H / H_N"),
            Entry(name: "radiativeEfficiency", value: config.diskRadiativeEfficiencyArg,
                  basis: "eta = 1 - E_isco(spin), Novikov-Thorne; derived from the spin, a disagreeing --disk-radiative-efficiency is refused"),
            Entry(name: "colourCorrection", value: 1.0,
                  basis: "f_col(T_eff) of Done et al. 2012 eq. 1, diluted blackbody f^-4 B(f T); may overestimate (the paper notes it at 2e8 Msun, 5 % Eddington)"),
        ]
        var physical: [Entry] = [
            Entry(name: "alphaViscosity", value: 0.1,
                  basis: "column tau = kappa_es Sigma / 2 of a radiation-dominated alpha-disk; alpha 0.1 assumed (simulations give 0.01-0.1); valid only where radiation pressure dominates"),
            Entry(name: "columnTauMultiplier", value: config.ksVolumeTau0,
                  basis: "--disk-cloud-optical-depth multiplies the alpha-disk column; 1 = alpha 0.1"),
            Entry(name: "photosphericFilterInH", value: 2.0,
                  basis: "radiative diffusion through the tau ~ 1 layer smooths horizontal structure below ~H; the factor 2 and the Gaussian cut are chosen"),
            Entry(name: "spectralSlope", value: -1.0 / 3.0,
                  basis: "mode amplitude k^-1/3 per log k = E(k) ~ k^-5/3 (Kolmogorov); MRI spectra are k^-3/2 .. k^-5/3"),
        ]
        if config.ksVolumeRelief > 1e-4 && !clumpy {
            physical.append(Entry(name: "surfaceRelief", value: config.ksVolumeRelief,
                                  basis: "mean-preserving log-normal rho above 2H in the MRI field, no holes; radiation-MHD shearing boxes show ~10x density fluctuations above and below the mean outside ~2H (Blaes, Hirose & Krolik 2007 Sec. 5); the sigma, the 1-2H ramp and the density-dissipation correlation (same field) are chosen"))
        }
        if config.ksVolumeDetail > 0 {
            physical.append(Entry(name: "smallestDensityStructureInH", value: config.ksVolumeDetail,
                                  basis: "--disk-cloud-detail: radiative diffusion smooths temperature, not density; stratified MRI boxes (32 cells/H, q = 1.9) keep ~95 % of the density variance below 2H and resolve waves to ~H/4; the cut is the resolution limit of those boxes"))
            physical.append(Entry(name: "smallEddyLifetimeOrbits", value: 0.5,
                                  basis: "waves above k = 128 per radian; tuned with smallEddyAzimuthalScale to the tilt and axis ratio of one MRI box (docs/realism/34); the small heating waves share it and are about twice as elongated as the flux in the radiation-pressure box (docs/realism/35)"))
            physical.append(Entry(name: "smallEddyAzimuthalScale", value: 0.5,
                                  basis: "see smallEddyLifetimeOrbits"))
            physical.append(Entry(name: "smallEddyVerticalWavenumber", value: 4.0,
                                  basis: "kz uniform within +- four times the birth horizontal wavenumber for the density, once for the heating; waves of 1/2-1 H are half decorrelated after 0.16 H and 0.42 H, boxes 0.11-0.18 H (density) and 0.38 H (flux) (docs/realism/35)"))
            physical.append(Entry(name: "smallHeatingSd", value: 0.15,
                                  basis: "sd of ln flux in the waves the photospheric filter removes and L keeps; flux at scattering depth 1 in one radiation-pressure box (docs/realism/35)"))
            physical.append(Entry(name: "reliefFollowsScatteringDepth", value: 1.0,
                                  basis: "with --disk-cloud-detail surfaceRelief multiplies sd(ln rho) = 0.90, 0.71, 0.49, 0.37, 0.36 at vertical scattering depth 3, 10, 30, 100, 300, instead of the 1-2H ramp; one radiation-pressure box, not in equilibrium, one state, one seed (docs/realism/34, 35)"))
        }
        if config.ksVolumeDetailFilter > 0 {
            science.append(Entry(name: "pixelFilterRadiusInRaySpacings", value: config.ksVolumeDetailFilter,
                                 basis: "--disk-detail-filter 1: numerical, not physics; waves are averaged over the pixel before the light is computed, with the lost mean light put back (column exponent 0.7 chosen from flat-patch tests); prototype, not validated"))
        }
        if let box = config.boxLight {
            physical.append(Entry(name: "boxSurfaceLight", value: 1.0,
                                  basis: "--disk-box-light \(box.sha256): light leaving one radiation-pressure shearing box (one state, one seed, not in equilibrium) by view height and direction, on rigid 3 H patches that turn with their ring and live 0.7 orbit; replaces all heating and density waves; the light below 6 deg is that at 6 deg; validated in docs/realism/36 together with --disk-box-large-waves 1 and --disk-box-outer-strength 1, for one disk (4e10 solar masses, 0.1 Eddington)"))
        }
        var look: [Entry] = []
        if let mode = config.boxLight?.mode, mode >= 2 {
            science.append(Entry(name: "largeWaveLight", value: 0.045,
                                 basis: "--disk-box-large-waves: waves above 6.4 H, sd of ln light 0.045 at 12 deg and 0.068 from above, from one 12.7 x 25 H radiation box (orbits 5 to 9, still growing slowly, steady rings left out as a grid artefact); shape borrowed from the small box enlarged 4x; validated in docs/realism/36 with --disk-box-outer-strength 1"))
        }
        if let box = config.boxLight, box.outerStrength {
            look.append(Entry(name: "diskBoxOuterStrength", value: 1,
                              basis: "--disk-box-outer-strength: pattern 1.14 (from above) to 1.91 times (6 deg) stronger at 80 M than at 10 M, from a radiation box at 80 M with hydrogen opacity; one box size and resolution, statistical error about 10 %; the shape is still that of the 10 M box"))
        }
        if let box = config.boxLight, box.ringWaves > 0 {
            look.append(Entry(name: "diskRingWaves", value: box.ringWaves,
                              basis: "--disk-ring-waves: rings of temperature about 0.5 dex wide in radius, size and width from light curves of 100 quasars (arXiv 2210.07452) with far lighter black holes and a method that assumes rings; places are arbitrary (seed \(box.ringSeed)); an assumption for this disk, not a result; no motion yet"))
        }
        if config.boxLight?.mode == 3 {
            look.append(Entry(name: "assumedLargeWaves", value: 1.0,
                              basis: "--disk-box-large-waves 2: waves of 22 to 90 H as strong as the measured ones; no simulation covers them"))
        }
#if BH_MRI_EDDY_NO_M_ATTEN
        look.append(Entry(name: "lowAzimuthalModeAttenuation", value: 0.0,
                          basis: "attenuation OFF: measured trailing tilt 4-5 deg (literature 7-20 deg) and lambda_phi ~ r (rings); a departure from the calibration"))
#else
        science.append(Entry(name: "lowAzimuthalModeAttenuation", value: 4.0,
                             basis: "finite-basis calibration: with m^2/(m^2+16) the field measures tilt 8-12 deg, lambda_phi 1.2-3.6 H; without it tilt 4-5 deg and lambda_phi ~ r (sheared m <= 3 rings), outside Guan 2009 / Ryan 2017"))
#endif
        if clumpy {
            look.append(Entry(name: "porosity", value: porosity,
                              basis: "void fraction of the clumpy layer; MRI simulations report no such fraction (photon-bubble contrasts > 100, Turner 2005, motivate clumps but not this value); 0 = science-only"))
            look.append(Entry(name: "clumpAspect", value: config.ksVolumeAspect,
                              basis: "clump vertical extent kappa_c in H; not measured"))
        }

        // Host mirror of the shader's envelope (volume_rt.metal medium builder).
        let mM = max(config.rsD, 1e-30) * 0.5
        let rIn = max(config.diskInnerRadiusCompose / mM, 1.0)
        let a = config.spinArg
        let eta = max(config.diskRadiativeEfficiencyArg, 0.03)
        let hScale = 1.5 * max(config.diskMdotEddArg, 0) / eta
        let hFloor = 0.005, hCap = 0.3
        var envelope = 1.0, maxHR = 0.0
        var capped = false
        let rA = rIn * (1 + 1e-3), rB = max(1000.0, rA * 1.01)
        let n = 2048
        for i in 0..<n {
            let r = rA * exp(log(rB / rA) * Double(i) / Double(n - 1))
            let qN = hScale * max(1 - (rIn / r).squareRoot(), 0) / r
            let fN = (3.0 / (8.0 * Double.pi)) * pow(r, -3) * max(1 - (rIn / r).squareRoot(), 0)
            let rel = fN > 0 ? diskPageThorneFluxShape(rM: r, rInM: rIn, spin: a) / fN : 0
            let x = pow(r, 1.5)
            let vert = 1 - 4 * a / x + 3 * a * a / (r * r)
            let om = x + a
            let R = (rel > 0 && rel <= 8 && vert > 0) ? rel * om * om / (r * r * r * vert) : 0
            let hr = min(max(qN * R, hFloor), hCap)
            if qN * R >= hCap { capped = true }
            maxHR = max(maxHR, hr)
            let need = hr / min(max(qN, hFloor), hCap)
            if need.isFinite { envelope = max(envelope, need) }
        }
        return MriEddyVolumeLedgerV2(
            ledger: "mri-eddy-volume-v1 / exp-mri-eddy-calibrated-v2",
            scienceCalibrated: science,
            physicalDeclared: physical,
            declaredLook: look,
            scienceOnly: look.isEmpty,
            scaleHeightEnvelope: envelope,
            maxPhysicalHOverR: maxHR,
            thinDiskValid: maxHR <= 0.1,
            hOverRCapReached: capped)
    }
}
