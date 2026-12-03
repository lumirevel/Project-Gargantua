import Foundation

// --disk-peak-temperature: choose the normalized accretion rate (mdot / mdot_Edd)
// so that the hottest annulus of the Page--Thorne thin disk has the requested
// effective temperature.
//
// For a thin disk T_eff^4 is proportional to mdot / M, and the image geometry is
// fixed in units of M, so the peak temperature is the single knob that sets the
// visible colour and contrast.  The solver reproduces exactly the shader's
// thin_teff (disk_models.metal):
//   flux = (3/8)(mdot/eta) c^3 / (kappa_es r_s) * (64 pi / 3) * f_PT(r_M)
// where f_PT is disk_nt_flux_shape (G = c = M = 1).  Returning radiation, the
// colour factor and the MRI eddy modulation are not included: the target is
// the backbone T_eff peak.

/// Page--Thorne flux shape, same normalisation as disk_nt_flux_shape.
func diskPageThorneFluxShape(rM: Double, rInM: Double, spin: Double) -> Double {
    guard rM > rInM, rInM > 0 else { return 0 }
    let a = min(max(spin, -0.999), 0.999)
    let x = rM.squareRoot()
    let x0 = rInM.squareRoot()
    let phi = acos(a) / 3.0
    let x1 = 2.0 * cos(phi - Double.pi / 3.0)
    let x2 = 2.0 * cos(phi + Double.pi / 3.0)
    let x3 = -2.0 * cos(phi)
    let t1 = 3.0 * (x1 - a) * (x1 - a) / (x1 * (x1 - x2) * (x1 - x3))
    let t2 = 3.0 * (x2 - a) * (x2 - a) / (x2 * (x2 - x1) * (x2 - x3))
    let t3 = 3.0 * (x3 - a) * (x3 - a) / (x3 * (x3 - x1) * (x3 - x2))
    let q = x - x0 - 1.5 * a * log(x / x0)
        - t1 * log((x - x1) / (x0 - x1))
        - t2 * log((x - x2) / (x0 - x2))
        - t3 * log((x - x3) / (x0 - x3))
    let den = 4.0 * Double.pi * rM * x * x * (x * x * x - 3.0 * x + 2.0 * a)
    let f = 1.5 * q / den
    return (f.isFinite && f > 0) ? f : 0
}

struct DiskPeakTemperatureSolution {
    let mdotEdd: Double
    let peakRadiusM: Double
}

/// Returns nil when the inputs do not admit a positive solution.
func diskMdotEddForPeakTemperature(
    targetKelvin: Double,
    massKg: Double,
    metric: Int32,
    spin: Double,
    radiativeEfficiency: Double
) -> DiskPeakTemperatureSolution? {
    let c = 299_792_458.0
    let G = 6.67430e-11
    let sigmaSB = 5.670374419e-8
    let kappaEs = 0.04
    guard targetKelvin > 0, massKg > 0 else { return nil }
    let rs = 2.0 * G * massKg / (c * c)
    let massLen = 0.5 * rs
    let a = (metric == 0) ? 0.0 : min(max(spin, -0.999), 0.999)
    let rInM = diskInnerRadiusM(metric: metric, spin: spin, rs: rs) / massLen
    // Dense log grid from just outside the inner edge to 60 r_in; the peak of
    // f_PT sits at 1.3-1.8 r_in for every admitted spin.
    let n = 20_000
    var best = 0.0
    var bestR = rInM
    let span = log(60.0)
    for i in 1...n {
        let rM = rInM * exp(span * Double(i) / Double(n))
        let f = diskPageThorneFluxShape(rM: rM, rInM: rInM, spin: a)
        if f > best { best = f; bestR = rM }
    }
    let eta = min(max(radiativeEfficiency, 0.01), 0.42)
    let fluxPerMdot = (3.0 / 8.0) * (1.0 / eta) * c * c * c / (kappaEs * rs)
        * (64.0 * Double.pi / 3.0) * best
    guard best > 0, fluxPerMdot.isFinite, fluxPerMdot > 0 else { return nil }
    let mdot = sigmaSB * pow(targetKelvin, 4.0) / fluxPerMdot
    guard mdot.isFinite, mdot > 0 else { return nil }
    return DiskPeakTemperatureSolution(mdotEdd: mdot, peakRadiusM: bestR)
}
