// Auto-split from integral.metal (Phase 2 refactor).
#if defined(BH_INCLUDE_DISK_MODELS) && (BH_INCLUDE_DISK_MODELS)
static inline float disk_kerr_isco_M(float a) {
    float aSafe = clamp(a, -0.999, 0.999);
    float a2 = aSafe * aSafe;
    float z1 = 1.0 + pow(max(1.0 - a2, 0.0), 1.0 / 3.0) * (pow(1.0 + aSafe, 1.0 / 3.0) + pow(1.0 - aSafe, 1.0 / 3.0));
    float z2 = sqrt(max(3.0 * a2 + z1 * z1, 0.0));
    float sgn = (aSafe >= 0.0) ? 1.0 : -1.0;
    return 3.0 + z2 - sgn * sqrt(max((3.0 - z1) * (3.0 + z1 + 2.0 * z2), 0.0));
}

static inline float disk_horizon_radius_m(constant Params& P);

static inline float disk_inner_radius_m(constant Params& P) {
    if (FC_METRIC == 0) {
        // Schwarzschild prograde ISCO = 6M = 3rs.
        return 3.0 * P.rs;
    }
    float massLen = 0.5 * P.rs;
    float rI = disk_kerr_isco_M(clamp(P.spin, -0.999, 0.999)) * massLen;
    float rH = disk_horizon_radius_m(P);
    // Keep ISCO physically valid even when r_isco < rs at high prograde spin.
    return max(rI, rH * (1.0 + 32.0 * P.eps));
}

static inline float disk_horizon_radius_m(constant Params& P) {
    if (FC_METRIC == 0) return P.rs;
    float a = clamp(abs(P.spin), 0.0, 0.999);
    float massLen = 0.5 * P.rs;
    float rPlusM = 1.0 + sqrt(max(1.0 - a * a, 0.0));
    return max(rPlusM * massLen, 0.25 * P.rs);
}

// Smallest admissible source radius in units of r_s: the event horizon.
// r_s = 2M is the Schwarzschild horizon only.  For prograde Kerr spins above
// a ~ 0.943 the ISCO lies inside 2M, so flooring source radii at r_s silently
// moved the inner edge outwards and returned T = 0 for every valid hit between
// the ISCO and 2M.  Exactly 1 for Schwarzschild, so that route is unchanged.
static inline float disk_source_floor_norm(constant Params& P) {
    return disk_horizon_radius_m(P) / max(P.rs, 1e-6);
}

static inline float disk_emit_min_radius_m(constant Params& P) {
    float rIn = disk_inner_radius_m(P);
    if (FC_PHYSICS_MODE == 2u) {
        float plungeFloor = clamp(P.diskPlungeFloor, 0.0, 1.0);
        if (!(plungeFloor > 1e-6)) return rIn;
        float rH = disk_horizon_radius_m(P);
        float rPlungeMin = max(rH * (1.0 + 32.0 * P.eps), 0.90 * P.rs);
        float w = clamp(plungeFloor * 1.8, 0.0, 1.0);
        return mix(rIn, rPlungeMin, w);
    }
    if (FC_PHYSICS_MODE != 1u) return rIn;
    float rH = disk_horizon_radius_m(P);
    // Thick mode can emit inside ISCO, but avoid pushing too close to horizon by default.
    return max(rH * (1.0 + 32.0 * P.eps), 0.80 * P.rs);
}

static inline float disk_half_thickness_m(float rEmitM, constant Params& P) {
    if (FC_PHYSICS_MODE == 0u) return P.he;
    float rr = rEmitM / max(P.rs, 1e-6);
    // Thicker around inner/mid disk, taper near horizon and far outer edge.
    float innerRamp = smoothstep(0.9, 1.6, rr);
    float outerRamp = 1.0 - smoothstep(4.0, 9.0, rr);
    float band = clamp(innerRamp * outerRamp, 0.0, 1.0);
    float thickMul = 1.0 + (max(P.diskThickScale, 1.0) - 1.0) * band;
    if (FC_PHYSICS_MODE == 1u) {
        // Thick mode: diskThickScale should dominate geometry explicitly.
        return max(P.he * thickMul, P.he);
    }
    if (FC_PHYSICS_MODE == 2u) {
        // Precision mode uses a continuous thin->thick blend keyed by geometric H/rs.
        float hOverRs = clamp(P.he / max(P.rs, 1e-6), 0.0, 0.5);
        float geomBlend = smoothstep(0.015, 0.11, hOverRs);
        thickMul = mix(1.0, thickMul, geomBlend);
        return max(P.he * thickMul, P.he);
    }
    return P.he;
}

// --- Physical atmosphere / turbulence helpers ----------------------------------

// Complementary error function via Abramowitz & Stegun 7.1.26 (max error < 1.5e-7).
static inline float disk_erfc_approx(float x) {
    float t = 1.0 / (1.0 + 0.3275911 * x);
    float poly = t * (0.254829592 + t * (-0.284496736 + t * (1.421413741
                + t * (-1.453152027 + t * 1.061405429))));
    return clamp(poly * exp(-x * x), 0.0, 1.0);
}

// Cumulative optical depth from the disk surface (|z| → ∞) down to height hNorm = |z|/H.
// Assumes Gaussian vertical density: ρ(z) = ρ_mid exp(-z²/2H²).
// τ(hNorm) = τ_mid/2 × erfc(hNorm/√2), where τ_mid is the full column (midplane to ∞).
static inline float disk_tau_from_surface(float hNorm, float tauMid) {
    float x = max(hNorm, 0.0) * 0.7071067811865f; // hNorm / sqrt(2)
    return clamp(tauMid * 0.5 * disk_erfc_approx(x), 0.0, tauMid);
}

// Eddington atmosphere temperature at optical depth τ(z), with MRI magnetic surface heating.
//
// Physical basis:
//   Eddington (1926): T⁴(τ) = (3/4) T_eff⁴ × (τ + 2/3)  → T = T_eff at τ = 2/3
//   MRI buoyancy concentrates ~30 % of viscous dissipation near the photosphere
//   (Hirose et al. 2006, Blaes et al. 2011), producing a temperature excess at τ ~ 0.3–1.
//
// T_col_photo: color temperature at the photosphere = f_col × T_eff (caller-supplied).
// Returns the color temperature at height hNorm = |z|/H using tauMid for the column.
static inline float disk_eddington_atmosphere_temp(float hNorm, float tauMid,
                                                    float T_col_photo) {
    float tau = disk_tau_from_surface(hNorm, tauMid);

    // Eddington profile (normalised so that h = 1 at τ = 2/3, i.e. at the photosphere).
    float eddNorm = pow(max(0.75 * (tau + 2.0/3.0), 1e-8), 0.25);

    // Magnetic surface heating: Gaussian peak at τ_peak ≈ 0.5 in log-τ space.
    float tau_peak = 0.5;
    float log_tau_ratio = log(max(tau, 1e-5) / tau_peak);
    float f_heat = 0.32 * exp(-0.5 * log_tau_ratio * log_tau_ratio / 0.64);

    return max(T_col_photo * eddNorm * pow(1.0 + f_heat, 0.25), 0.0);
}

// MRI-motivated turbulent heating fluctuation – physically replaces Perlin FBM texture.
//
// Physical basis (α-disk + MRI theory):
//   δT/T ~ (α × H/r)^(1/4)   (thermal fluctuation amplitude from stress-to-flux relation)
//   turbulence is represented as deterministic disk-coordinate shearing modes,
//   not as screen-space or material texture.  Modes live in (log r, phi) and
//   advect with Omega_K(r), approximating MRI/stress fluctuations that survive
//   photospheric averaging.
//
// Spectral content (same physics as the compose-side heating field): radial
// wavenumbers log-uniform from disk-scale waves down to the MRI driving scale
// (radial wavelength ~ 2H), shear anisotropy m ~ kr / elongation with
// elongation 3-11 (lambda_phi/lambda_r), Kolmogorov E(k) ~ k^-5/3 under
// log-density sampling (per-mode amplitude ~ k^-1/3), and a thermalization
// smoothing of ~0.6 H/r. The field is mapped through the standard log-normal
// intermittency closure for turbulent dissipation, so the heating is carried
// by sheared filament tails rather than a flat mean.
//
// flowTimeOffset shifts the advection time (slow light: pass the per-sample
// -|ct| / (sqrt(2) rs) so each fluid parcel is seen as it was when its light
// left). diskTurbulence is the alpha proxy. hScale is the local scale height H,
// so volume models with radius-dependent hydrostatic thickness can use the same
// H for vertical support, atmosphere depth, and MRI correlation/vertical gates.
static inline float disk_mri_heating_factor_amp_h(float dxy, float phi, float z,
                                                  float amp, float flowTimeOffset,
                                                  float hScale,
                                                  constant Params& P) {
    amp = clamp(amp, 0.0, 1.0);
    if (!(amp > 1e-6)) return 1.0;

    float H   = max(hScale, 1e-6);
    float rs  = max(P.rs, 1e-6);
    float rRs = max(dxy / rs, 1.0001);

    float HoverR = clamp(H / max(dxy, 1e-6), 0.002, 0.25);
    float logR = log(max(rRs, 1.0001));
    float omegaK = 1.0 / max(pow(rRs, 1.5), 1e-6);
    float timeRs = P.diskFlowTime + flowTimeOffset;
    float sigmaLog = 0.6 * HoverR;
    constexpr float twoPi = 6.283185307179586;

    float fluct = 0.0;
    float norm2 = 0.0;
    constexpr uint modeCount = 48u;
    for (uint i = 0u; i < modeCount; ++i) {
        float id = float(i) + 1.0;
        float h0 = fract(id * 0.754877666 + 0.113);
        float h1 = fract(id * 0.569840291 + 0.217);
        float h2 = fract(id * 0.438572245 + 0.431);
        float h3 = fract(id * 0.318309886 + 0.173);
        float h4 = fract(id * 0.221033321 + 0.619);

        float kr = 0.85 * pow(140.0, h1); // log-uniform 0.85 .. ~119 per ln r
        float elong = mix(3.0, 11.0, h0);
        float m = max(2.0, floor(kr / elong + 0.5));
        kr *= (h2 < 0.5) ? -1.0 : 1.0;
        float kMag = sqrt(kr * kr + m * m);
        float ampMode = pow(max(kMag, 1.0), -0.3333333) * mix(0.78, 1.22, h3);
        ampMode *= exp(-0.5 * kr * kr * sigmaLog * sigmaLog);
        // The advection-rate jitter must multiply only the time term: the
        // azimuthal coefficient has to stay the integer harmonic m, or the
        // field is not 2pi-periodic and a seam appears at phi = 0.
        float phase = kr * logR + m * (phi - timeRs * omegaK * mix(0.82, 1.18, h4)) + twoPi * h3;
        fluct += ampMode * cos(phase);
        norm2 += ampMode * ampMode;
    }

    // Unit-variance Gaussian proxy (random-phase variance of sum(a_i cos) is
    // sum(a_i^2)/2), then the mean-one log-normal dissipation closure with
    // the alpha- and H/r-scaled fluctuation amplitude.
    float gauss = fluct / max(sqrt(0.5 * norm2), 1e-6);
    float radialGate = smoothstep(1.05, 1.9, rRs) * (1.0 - smoothstep(10.0, 18.0, rRs));
    float verticalGate = exp(-z * z / max(2.0 * H * H, 1e-12));
    float sigmaT = clamp(0.9 * amp * pow(HoverR, 0.25), 0.0, 0.55)
                 * radialGate * verticalGate;
    return clamp(exp(sigmaT * gauss - 0.5 * sigmaT * sigmaT), 0.42, 2.4);
}

static inline float disk_mri_heating_factor_amp(float dxy, float phi, float z,
                                                  float amp, float flowTimeOffset,
                                                  constant Params& P) {
    return disk_mri_heating_factor_amp_h(dxy, phi, z, amp, flowTimeOffset, P.he, P);
}

// --- End physical atmosphere helpers -------------------------------------------

// Two-float arithmetic used only by the cancellation-conditioned NT inner
// edge.  Apple GPU Metal does not expose portable float64, but fma lets us
// retain the rounding residual of a binary32 product or sum.  The stored result
// remains binary32; this is not a hidden precision/ABI change.
struct DiskNTFloat2 {
    float hi;
    float lo;
};

static inline DiskNTFloat2 disk_nt_float2(float hi, float lo) {
    DiskNTFloat2 value;
    value.hi = hi;
    value.lo = lo;
    return value;
}

static inline DiskNTFloat2 disk_nt_two_sum(float a, float b) {
#pragma clang fp reassociate(off)
    float hi = a + b;
    float bb = hi - a;
    float lo = (a - (hi - bb)) + (b - bb);
    return disk_nt_float2(hi, lo);
}

static inline DiskNTFloat2 disk_nt_two_product(float a, float b) {
    float hi = a * b;
    return disk_nt_float2(hi, precise::fma(a, b, -hi));
}

static inline DiskNTFloat2 disk_nt_ds_normalize(DiskNTFloat2 value) {
    return disk_nt_two_sum(value.hi, value.lo);
}

static inline DiskNTFloat2 disk_nt_ds_add(DiskNTFloat2 a, DiskNTFloat2 b) {
    DiskNTFloat2 leading = disk_nt_two_sum(a.hi, b.hi);
    DiskNTFloat2 trailing = disk_nt_two_sum(leading.hi, a.lo + b.lo);
    return disk_nt_ds_normalize(
        disk_nt_float2(trailing.hi, leading.lo + trailing.lo)
    );
}

static inline DiskNTFloat2 disk_nt_ds_mul(DiskNTFloat2 a, DiskNTFloat2 b) {
    float hi = a.hi * b.hi;
    float lo = precise::fma(a.hi, b.hi, -hi);
    lo = precise::fma(a.hi, b.lo, lo);
    lo = precise::fma(a.lo, b.hi, lo);
    lo = precise::fma(a.lo, b.lo, lo);
    return disk_nt_ds_normalize(disk_nt_float2(hi, lo));
}

static inline DiskNTFloat2 disk_nt_ds_scale(DiskNTFloat2 a, float b) {
    return disk_nt_ds_mul(a, disk_nt_float2(b, 0.0));
}

static inline float disk_nt_ds_value(DiskNTFloat2 value) {
    return value.hi + value.lo;
}

static inline DiskNTFloat2 disk_nt_sqrt_ds(float value) {
    float hi = precise::sqrt(max(value, 1e-12));
    float residual = precise::fma(-hi, hi, value);
    return disk_nt_ds_normalize(
        disk_nt_float2(hi, residual / max(2.0 * hi, 1e-12))
    );
}

static inline float disk_nt_poly4(float c0, float c1, float c2,
                                  float c3, float c4, float x) {
    return precise::fma(
        precise::fma(precise::fma(precise::fma(c4, x, c3), x, c2), x, c1),
        x, c0
    );
}

// Stable log(1+z) for the positive arguments used by the NT solution.  Metal's
// portable shader surface does not guarantee log1p, so small z uses the atanh
// series with y=z/(2+z); larger z is safe with log(1+z).
static inline float disk_nt_log1p_positive(float z) {
    z = max(z, 0.0);
    if (z >= 0.125) return precise::log(1.0 + z);
    float y = z / (2.0 + z);
    float y2 = y * y;
    float p = 1.0 / 11.0;
    p = precise::fma(p, y2, 1.0 / 9.0);
    p = precise::fma(p, y2, 1.0 / 7.0);
    p = precise::fma(p, y2, 1.0 / 5.0);
    p = precise::fma(p, y2, 1.0 / 3.0);
    p = precise::fma(p, y2, 1.0);
    return 2.0 * y * p;
}

// q'(x) has the cancellation-free rational form
//
//   (x^4 - 6x^2 + 8ax - 3a^2) / (x^4 - 3x^2 + 2ax).
//
// Integrating this form near x0 avoids subtracting four O(delta-x) logarithms
// to obtain an O(delta-x^2) zero-torque result.  Polynomial coefficients are
// formed around a two-float sqrt(r_ms); an 8-point Gauss--Legendre rule then
// integrates the smooth rational function on [x0,x].
static inline float disk_nt_q_inner(float rM, float rMsM, float a,
                                    bool exactIscoBoundary) {
    DiskNTFloat2 X = disk_nt_sqrt_ds(rMsM);
    DiskNTFloat2 XR = disk_nt_sqrt_ds(rM);
    DiskNTFloat2 A = disk_nt_float2(a, 0.0);
    DiskNTFloat2 x2 = disk_nt_ds_mul(X, X);
    DiskNTFloat2 x3 = disk_nt_ds_mul(x2, X);
    DiskNTFloat2 x4 = disk_nt_ds_mul(x2, x2);
    DiskNTFloat2 ax = disk_nt_ds_mul(A, X);
    DiskNTFloat2 a2 = disk_nt_ds_mul(A, A);

    DiskNTFloat2 n0ds = disk_nt_ds_add(
        disk_nt_ds_add(disk_nt_ds_add(x4, disk_nt_ds_scale(x2, -6.0)),
                       disk_nt_ds_scale(ax, 8.0)),
        disk_nt_ds_scale(a2, -3.0)
    );
    DiskNTFloat2 d0ds = disk_nt_ds_add(
        disk_nt_ds_add(x4, disk_nt_ds_scale(x2, -3.0)),
        disk_nt_ds_scale(ax, 2.0)
    );
    DiskNTFloat2 n1ds = disk_nt_ds_add(
        disk_nt_ds_add(disk_nt_ds_scale(x3, 4.0), disk_nt_ds_scale(X, -12.0)),
        disk_nt_ds_scale(A, 8.0)
    );
    DiskNTFloat2 n2ds = disk_nt_ds_add(disk_nt_ds_scale(x2, 6.0),
                                       disk_nt_float2(-6.0, 0.0));
    DiskNTFloat2 d1ds = disk_nt_ds_add(
        disk_nt_ds_add(disk_nt_ds_scale(x3, 4.0), disk_nt_ds_scale(X, -6.0)),
        disk_nt_ds_scale(A, 2.0)
    );
    DiskNTFloat2 d2ds = disk_nt_ds_add(disk_nt_ds_scale(x2, 6.0),
                                       disk_nt_float2(-3.0, 0.0));

    float n0 = exactIscoBoundary ? 0.0 : disk_nt_ds_value(n0ds);
    float n1 = disk_nt_ds_value(n1ds);
    float n2 = disk_nt_ds_value(n2ds);
    float n3 = disk_nt_ds_value(disk_nt_ds_scale(X, 4.0));
    float d0 = disk_nt_ds_value(d0ds);
    float d1 = disk_nt_ds_value(d1ds);
    float d2 = disk_nt_ds_value(d2ds);
    float d3 = n3;

    float radialDelta = rM - rMsM; // exact by Sterbenz for this near branch
    float dx = radialDelta / max(disk_nt_ds_value(disk_nt_ds_add(XR, X)), 1e-12);
    float halfDx = 0.5 * dx;
    constexpr float nodes[4] = {
        0.1834346424956498, 0.5255324099163290,
        0.7966664774136267, 0.9602898564975363
    };
    constexpr float weights[4] = {
        0.3626837833783620, 0.3137066458778873,
        0.2223810344533745, 0.1012285362903763
    };
    DiskNTFloat2 integral = disk_nt_float2(0.0, 0.0);
    for (uint i = 0u; i < 4u; ++i) {
        float offset = halfDx * nodes[i];
        float s0 = halfDx - offset;
        float s1 = halfDx + offset;
        float r0 = disk_nt_poly4(n0, n1, n2, n3, 1.0, s0)
                 / disk_nt_poly4(d0, d1, d2, d3, 1.0, s0);
        float r1 = disk_nt_poly4(n0, n1, n2, n3, 1.0, s1)
                 / disk_nt_poly4(d0, d1, d2, d3, 1.0, s1);
        integral = disk_nt_ds_add(integral, disk_nt_two_product(weights[i], r0));
        integral = disk_nt_ds_add(integral, disk_nt_two_product(weights[i], r1));
    }
    return disk_nt_ds_value(disk_nt_ds_scale(integral, halfDx));
}

static inline float disk_nt_q_outer(float rM, float rMsM, float a,
                                    DiskNTFloat2 X, DiskNTFloat2 XR) {
    float x0 = disk_nt_ds_value(X);
    float dx = (rM - rMsM)
             / max(disk_nt_ds_value(disk_nt_ds_add(XR, X)), 1e-12);
    float psi = precise::acos(clamp(a, -0.999999, 0.999999)) / 3.0;
    float x1 =  2.0 * precise::cos(psi - M_PI / 3.0);
    float x2 =  2.0 * precise::cos(psi + M_PI / 3.0);
    float x3 = -2.0 * precise::cos(psi);
    float d1 = x1 * (x1 - x2) * (x1 - x3);
    float d2 = x2 * (x2 - x1) * (x2 - x3);
    float d3 = x3 * (x3 - x1) * (x3 - x2);
    d1 = (abs(d1) > 1e-12) ? d1 : copysign(1e-12, d1);
    d2 = (abs(d2) > 1e-12) ? d2 : copysign(1e-12, d2);
    d3 = (abs(d3) > 1e-12) ? d3 : copysign(1e-12, d3);
    float t1 = 3.0 * (x1 - a) * (x1 - a) / d1;
    float t2 = 3.0 * (x2 - a) * (x2 - a) / d2;
    float t3 = 3.0 * (x3 - a) * (x3 - a) / d3;
    float e1 = max(x0 - x1, 1e-12);
    float e2 = max(x0 - x2, 1e-12);
    float e3 = max(x0 - x3, 1e-12);

    DiskNTFloat2 q = disk_nt_float2(dx, 0.0);
    q = disk_nt_ds_add(q, disk_nt_two_product(
        -1.5 * a, disk_nt_log1p_positive(dx / max(x0, 1e-12))
    ));
    q = disk_nt_ds_add(q, disk_nt_two_product(-t1, disk_nt_log1p_positive(dx / e1)));
    q = disk_nt_ds_add(q, disk_nt_two_product(-t2, disk_nt_log1p_positive(dx / e2)));
    q = disk_nt_ds_add(q, disk_nt_two_product(-t3, disk_nt_log1p_positive(dx / e3)));
    return disk_nt_ds_value(q);
}

static inline float disk_nt_flux_shape(float rM, float rMsM, float a) {
    if (!(rM > rMsM)) return 0.0;
    float aSafe = clamp(a, -0.999, 0.999);
    DiskNTFloat2 X = disk_nt_sqrt_ds(max(rMsM, 1e-12));
    DiskNTFloat2 XR = disk_nt_sqrt_ds(max(rM, 1e-12));
    float x0 = disk_nt_ds_value(X);
    float x = disk_nt_ds_value(XR);
    float dx = (rM - rMsM) / max(x + x0, 1e-12);

    // The production disk passes disk_kerr_isco_M(a) exactly.  Treat that
    // intended physical boundary as the exact ISCO (q'=0).  A deliberately
    // shifted edge such as SIM5's r_ms+1e-3 M stays outside this tolerance and
    // retains its small, nonzero linear term.
    float intendedIsco = disk_kerr_isco_M(aSafe);
    bool exactIscoBoundary = abs(rMsM - intendedIsco)
                           <= 8e-7 * max(intendedIsco, 1.0);
    float q = (dx <= 0.20 * x0)
            ? disk_nt_q_inner(rM, rMsM, aSafe, exactIscoBoundary)
            : disk_nt_q_outer(rM, rMsM, aSafe, X, XR);
    float den = max(4.0 * M_PI * rM * x * x * (x * x * x - 3.0 * x + 2.0 * aSafe), 1e-12);
    float fpt = 1.5 * q / den;
    return (isfinite(fpt) && (fpt > 0.0)) ? fpt : 0.0;
}

static inline float disk_nt_flux_correction(float rM, float rMsM, float a) {
    if (!(rM > rMsM)) return 0.0;
    float fpt = disk_nt_flux_shape(rM, rMsM, a);
    if (!(fpt > 0.0)) return 0.0;
    float fnt = (3.0 / (8.0 * M_PI)) * pow(max(rM, 1e-9), -3.0) * max(1.0 - sqrt(rMsM / rM), 0.0);
    if (!(fnt > 0.0)) return 0.0;
    float corr = fpt / fnt;
    // A failed or out-of-contract relativistic correction must never turn into
    // an apparently valid Newtonian source pixel.  The admitted NT domain is
    // validated independently; values outside it fail dark so they remain
    // detectable instead of being silently clamped into the science result.
    return (isfinite(corr) && corr > 0.0 && corr <= 8.0) ? corr : 0.0;
}

// Returning-radiation (disk self-irradiation) temperature enhancement E(r).
// The profile is computed once per config by the experimental Carter-separated
// Kerr transfer in ReturningRadiation.swift, default off, and packed as a 16-sample log-r
// lookup; T_tot = T * E with E = (1 + s*F_ret/F_NT)^(1/4), so the returned flux
// flows through emission, redshift, and color temperature like any other
// heating. Applied INSIDE each disk temperature producer (thin/legacy/thick/
// visible) so every consumer inherits it exactly once. Disabled (the strict
// scientific default) or below the razor-thin receiving surface's inner edge
// (no local landing/deposition is represented there) => exactly 1.
static inline float disk_returning_rad_enhancement(float rEmitM, constant Params& P) {
    if (P.returnRadEnabled == 0u) return 1.0;
    float rIn = max(P.returnRadRInM, 1e-6);
    float x = log(max(rEmitM / rIn, 1e-9)) * P.returnRadInvLogSpan;
    if (x < 0.0) return 1.0;
    float t = min(x, 1.0) * 15.0;
    uint i = min(uint(t), 14u);
    float f = t - float(i);
    float4 luts[4] = { P.returnRadLut0, P.returnRadLut1, P.returnRadLut2, P.returnRadLut3 };
    float e0 = luts[i >> 2][i & 3u];
    float e1 = luts[(i + 1u) >> 2][(i + 1u) & 3u];
    return mix(e0, e1, f);
}

// The geometric source is explicitly truncated at P.re.  Keep this taper in
// the source/trace layer so every observer and every spectral export receives
// the same local bolometric flux; Compose must never invent a second radial
// heating/cooling law from presentation state.
static inline float disk_thin_outer_flux_taper(float rNorm, constant Params& P) {
    float rs = max(P.rs, 1e-6);
    float rInNorm = max(disk_inner_radius_m(P) / rs, disk_source_floor_norm(P) * 1.0001);
    float rOutNorm = max(P.re / rs, rInNorm + 1e-4);
    float u = clamp((rNorm - rInNorm) / max(rOutNorm - rInNorm, 1e-4), 0.0, 1.0);
    float t = clamp((u - 0.80) / 0.20, 0.0, 1.0);
    float oneMinusT = 1.0 - t;
    // Exactly 1 - t^2(3 - 2t), evaluated without subtracting a value that
    // rounds to one.  The direct `1 - smoothstep` form loses positive outer-
    // edge flux in binary32 before the geometric source reaches P.re.
    return oneMinusT * oneMinusT * (1.0 + 2.0 * t);
}

static inline float thin_teff(float r_norm, constant Params& P) {
    const float sigmaSB = 5.670374419e-8;
    const float kappaEs = 0.04;

    float sourceFloor = disk_source_floor_norm(P);
    float rr = max(r_norm, sourceFloor * (1.0 + 1e-6));
    float rsSafe = max(P.rs, 1e-6);
    float rInNorm = max(disk_inner_radius_m(P) / rsSafe, sourceFloor * (1.0 + 1e-6));
    if (!(rr > rInNorm)) return 0.0;

    float eta = clamp(P.diskRadiativeEfficiency, 0.01, 0.42);
    float mdotNorm = max(P.diskMdotEdd, 1e-10);
    float pref = (3.0 / 8.0) * (mdotNorm / eta) * (P.c * P.c * P.c) / max(kappaEs * rsSafe, 1e-20);
    float boundary = max(1.0 - sqrt(rInNorm / rr), 0.0);
    float flux = pref * pow(rr, -3.0) * boundary;

    float massLen = max(0.5 * rsSafe, 1e-12);
    float rM = rr * rsSafe / massLen;
    float rMsM = rInNorm * rsSafe / massLen;
    float a = (FC_METRIC == 0) ? 0.0 : clamp(P.spin, -0.999, 0.999);
    float rel = disk_nt_flux_correction(rM, rMsM, a);
    // No Newtonian fallback: a non-positive correction means this sample is
    // outside the numerically admitted Page--Thorne domain.
    if (!(rel > 0.0)) return 0.0;
    flux *= rel;
    flux *= disk_thin_outer_flux_taper(rr, P);

    float t4 = flux / sigmaSB;
    if (!(t4 > 0.0) || !isfinite(t4)) return 0.0;
    float teff = pow(t4, 0.25);
    return (isfinite(teff) && teff > 0.0)
        ? teff * disk_returning_rad_enhancement(rr * rsSafe, P)
        : 0.0;
}

static inline float thin_tcol(float r_norm, constant Params& P) {
    return max(P.diskColorFactor, 1.0) * thin_teff(r_norm, P);
}

static inline float disk_teff_legacy(float rEmitM, float rInnerM, constant Params& P) {
    const float sigmaSB = 5.670374419e-8;
    const float kappaEs = 0.04;
    float eta = clamp(P.diskRadiativeEfficiency, 0.01, 0.42);
    float mdotNorm = max(P.diskMdotEdd, 1e-10);
    float rsSafe = max(P.rs, 1e-6);
    float sourceFloor = disk_source_floor_norm(P);
    float rr = max(rEmitM / rsSafe, sourceFloor * (1.0 + 1e-6));
    float rrIn = max(rInnerM / rsSafe, sourceFloor);
    float pref = (3.0 / 8.0) * (mdotNorm / eta) * (P.c * P.c * P.c) / max(kappaEs * rsSafe, 1e-20);
    if (!(rr > rrIn)) return 0.0;
    float boundary = max(1.0 - sqrt(rrIn / rr), 0.0);
    float flux = pref * pow(rr, -3.0) * boundary;
    float t4 = flux / sigmaSB;
    if (!(t4 > 0.0) || !isfinite(t4)) return 0.0;
    return pow(t4, 0.25) * disk_returning_rad_enhancement(rEmitM, P);
}

static inline float disk_teff_thin_nt(float rEmitM, float rInnerM, constant Params& P) {
    const float sigmaSB = 5.670374419e-8;
    const float kappaEs = 0.04;
    float eta = clamp(P.diskRadiativeEfficiency, 0.01, 0.42);
    float mdotNorm = max(P.diskMdotEdd, 1e-10);
    float rsSafe = max(P.rs, 1e-6);
    float sourceFloor = disk_source_floor_norm(P);
    float rr = max(rEmitM / rsSafe, sourceFloor * (1.0 + 1e-6));
    float rrIn = max(rInnerM / rsSafe, sourceFloor);
    float pref = (3.0 / 8.0) * (mdotNorm / eta) * (P.c * P.c * P.c) / max(kappaEs * rsSafe, 1e-20);
    if (rr > rrIn) {
        // Thin NT profile opt-in path (keeps legacy precision behavior when
        // precision texture is enabled).
        if (!(P.diskPrecisionTexture > 1e-6)) {
            return thin_tcol(rr, P);
        }
        float boundary = max(1.0 - sqrt(rrIn / rr), 0.0);
        float flux = pref * pow(rr, -3.0) * boundary;
        float massLen = 0.5 * rsSafe;
        float rM = rEmitM / max(massLen, 1e-12);
        float rMsM = rInnerM / max(massLen, 1e-12);
        float a = (FC_METRIC == 0) ? 0.0 : clamp(P.spin, -0.999, 0.999);
        float rel = disk_nt_flux_correction(rM, rMsM, a);
        flux *= rel;
        float t4 = flux / sigmaSB;
        if (!(t4 > 0.0) || !isfinite(t4)) return 0.0;
        float tEff = pow(t4, 0.25) * disk_returning_rad_enhancement(rEmitM, P);
        float fCol = max(P.diskColorFactor, 1.0);
        return tEff * fCol;
    }

    float plungeFloor = clamp(P.diskPlungeFloor, 0.0, 1.0);
    if (!(plungeFloor > 1e-6)) return 0.0;

    // Precision mode: allow weak plunging emission continuation inside ISCO.
    // This keeps NT-like behavior outside ISCO while avoiding an artificial hard void.
    float rH = disk_horizon_radius_m(P) * (1.0 + 2.0 * P.eps);
    float rrH = max(rH / rsSafe, 0.2);
    float rrAnchor = rrIn * 1.02;
    float boundaryAnchor = max(1.0 - sqrt(rrIn / rrAnchor), 0.0);
    float fluxAnchor = pref * pow(rrAnchor, -3.0) * boundaryAnchor;
    float tAnchor = pow(max(fluxAnchor / sigmaSB, 1e-20), 0.25);
    if (!isfinite(tAnchor)) tAnchor = 0.0;

    float x = clamp((rr - rrH) / max(rrIn - rrH, 1e-6), 0.0, 1.0);
    float xSoft = smoothstep(0.0, 1.0, x);
    float captureProfile = pow(max(xSoft, 1e-4), 2.8);
    float floorProfile = pow(max(xSoft, 1e-4), 1.1);
    float plungeMix = plungeFloor * floorProfile + (1.0 - plungeFloor) * captureProfile;
    float advectiveCool = pow(max(rr / max(rrIn, 1e-4), 1e-4), 1.35);
    float captureFade = smoothstep(0.20, 0.90, xSoft);

    float fCol = max(P.diskColorFactor, 1.0);
    float tPlunge = max(tAnchor * plungeMix * advectiveCool * captureFade * fCol, 0.0);
    return isfinite(tPlunge) ? tPlunge : 0.0;
}

static inline float disk_teff_thick(float rEmitM, float rInnerM, constant Params& P) {
    const float sigmaSB = 5.670374419e-8;
    const float kappaEs = 0.04;
    float eta = clamp(P.diskRadiativeEfficiency, 0.01, 0.42);
    float mdotNorm = max(P.diskMdotEdd, 1e-10);
    float rsSafe = max(P.rs, 1e-6);
    float sourceFloor = disk_source_floor_norm(P);
    float rr = max(rEmitM / rsSafe, sourceFloor * (1.0 + 1e-6));
    float rrIn = max(rInnerM / rsSafe, sourceFloor);
    float pref = (3.0 / 8.0) * (mdotNorm / eta) * (P.c * P.c * P.c) / max(kappaEs * rsSafe, 1e-20);

    if (rr > rrIn) {
        float boundary = max(1.0 - sqrt(rrIn / rr), 0.0);
        float flux = pref * pow(rr, -3.0) * boundary;
        float t4 = flux / sigmaSB;
        if (!(t4 > 0.0) || !isfinite(t4)) return 0.0;
        return pow(t4, 0.25) * disk_returning_rad_enhancement(rEmitM, P);
    }

    // Thick mode: finite but smooth plunging emissivity continuation inside ISCO.
    // (No returning-radiation enhancement here: the CPU transfer has no
    // receiving surface inside the configured inner edge, and the LUT guard
    // therefore represents no local deposition in this phenomenological
    // plunging continuation.)
    float rH = disk_horizon_radius_m(P) * (1.0 + 2.0 * P.eps);
    float rrH = max(rH / rsSafe, 0.2);
    float rrAnchor = rrIn * 1.03;
    float boundaryAnchor = max(1.0 - sqrt(rrIn / rrAnchor), 0.0);
    float fluxAnchor = pref * pow(rrAnchor, -3.0) * boundaryAnchor;
    float tAnchor = pow(max(fluxAnchor / sigmaSB, 1e-20), 0.25);
    if (!isfinite(tAnchor)) tAnchor = 0.0;

    float x = clamp((rr - rrH) / max(rrIn - rrH, 1e-6), 0.0, 1.0);
    float xSoft = smoothstep(0.0, 1.0, x);
    float plungeFloor = clamp(P.diskPlungeFloor, 0.0, 1.0);
    // Suppress horizon-proximate emission more strongly, while keeping a tunable floor.
    float captureProfile = pow(max(xSoft, 1e-4), 2.3);
    float floorProfile = max(xSoft, 1e-4);
    float plungeMix = plungeFloor * floorProfile + (1.0 - plungeFloor) * captureProfile;
    float advectiveCool = pow(max(rr / max(rrIn, 1e-4), 1e-4), 1.1);
    float captureFade = smoothstep(0.15, 0.80, xSoft);
    float thickT = max(tAnchor * plungeMix * advectiveCool * captureFade, 0.0);
    return isfinite(thickT) ? thickT : 0.0;
}

static inline float disk_effective_temperature(float rEmitM, float rInnerM, constant Params& P) {
    // Choke-point #1: explicit disk physics routing for temperature model.
    // 0=legacy, 1=thick, 2=thinNT/precision, 3=eht(legacy-safe fallback here).
    // Returning radiation is applied inside each temperature producer
    // (disk_returning_rad_enhancement), so every route inherits it exactly once.
    if (FC_PHYSICS_MODE == 2u) {
        return disk_teff_thin_nt(rEmitM, rInnerM, P);
    }
    if (FC_PHYSICS_MODE == 1u) {
        return disk_teff_thick(rEmitM, rInnerM, P);
    }
    return disk_teff_legacy(rEmitM, rInnerM, P);
}

static inline float disk_visible_teff_base(float rEmitM, constant Params& P) {
    const float sigmaSB = 5.670374419e-8;
    float rsGeom = max(P.rs, 1e-6);
    float sourceFloor = disk_source_floor_norm(P);
    float r = max(rEmitM, rsGeom * sourceFloor * 1.0001);
    float rNorm = max(r / rsGeom, sourceFloor * 1.0001);
    float rInAuto = max(disk_inner_radius_m(P), rsGeom * sourceFloor * 1.0001);
    float rIn = (P.visibleRIn > 0.0) ? max(P.visibleRIn, rsGeom * sourceFloor * 1.0001) : rInAuto;
    float rInNorm = max(rIn / rsGeom, sourceFloor * 1.0001);

    if (P.visibleTeffModel == 0u) {
        float t0 = max(P.visibleTeffT0, 100.0);
        float r0 = max(P.visibleTeffR0, P.rs * 1.0001);
        float p = clamp(P.visibleTeffP, 0.05, 3.0);
        float ratio = max(r / r0, 1e-6);
        return max(t0 * pow(ratio, -p), 1.0);
    }

    if (P.visibleTeffModel == 4u) {
        // Slim disk (super-Eddington, advection-dominated; Abramowicz et al.
        // 1988, Watarai et al. 2000): radiation is advected with the flow, so
        // the effective temperature follows T_eff ~ r^-1/2 - much flatter
        // than the NT r^-3/4 - and flattens to a plateau inside the photon
        // trapping radius instead of dropping to zero at a zero-torque inner
        // edge. T0 is the user-facing calibration at r0, the trapping
        // plateau is anchored to ~1.5x the inner emission radius.
        float t0 = max(P.visibleTeffT0, 100.0);
        float r0 = max(P.visibleTeffR0, rsGeom * 1.0001);
        float rTrap = max(1.5 * rIn, rsGeom * 1.05);
        float x = max(r / r0, 1e-6);
        float xTrap = max(rTrap / r0, 1e-6);
        // Smooth r^-1/2 envelope with a flat core: (x^2 + xTrap^2)^(-1/4),
        // normalized so T(r0) = t0 when r0 >> rTrap.
        float norm = pow(1.0 + xTrap * xTrap, 0.25);
        float tSlim = t0 * norm * pow(x * x + xTrap * xTrap, -0.25);
        return max(tSlim, 1.0);
    }

    if (P.visibleTeffModel == 3u) {
        // GRMHD-hybrid visible temperature backbone: use the NT flux shape,
        // normalized to the user-facing T0 at r0. This keeps a physically
        // motivated inner-edge/relativistic radial shape without requiring the
        // public code-unit snapshot to carry calibrated Mdot/SI density units.
        float t0 = max(P.visibleTeffT0, 100.0);
        float r0 = max(P.visibleTeffR0, rIn * 1.35);
        if (!(r > rIn)) return 0.0;

        float rsSafe = max(P.rs, 1e-6);
        float massLen = max(0.5 * rsSafe, 1e-12);
        float a = (FC_METRIC == 0) ? 0.0 : clamp(P.spin, -0.999, 0.999);
        float rM = r / massLen;
        float rInM = rIn / massLen;
        float r0M = max(r0 / massLen, rInM * 1.05);
        float f = disk_nt_flux_shape(rM, rInM, a);
        float f0 = disk_nt_flux_shape(r0M, rInM, a);
        if (!(f > 0.0) || !(f0 > 0.0) || !isfinite(f) || !isfinite(f0)) {
            float p = clamp(P.visibleTeffP, 0.05, 3.0);
            return max(t0 * pow(max(r / max(r0, 1e-6), 1e-6), -p), 1.0);
        }
        return max(t0 * pow(max(f / f0, 1e-12), 0.25), 1.0);
    }

    // Simplified thin-disk Teff profile:
    // Teff ~ [ 3 G M dotM / (8 pi sigma r^3) * (1 - sqrt(r_in / r)) ]^(1/4)
    float m = max(P.visibleBhMass, 1e20);
    float mdot = max(P.visibleMdot, 0.0);
    if (!(rNorm > rInNorm) || !(mdot > 0.0)) return 0.0;
    // The ray tracer is scale-free in r/rs. For physical visible color, convert
    // that dimensionless radius with the same authoritative M_BH used by the
    // geometry and observer time scale.
    float rsPhysical = max(2.0 * P.G * m / max(P.c * P.c, 1e-30), 1e-12);
    float rPhysical = rNorm * rsPhysical;
    float rInPhysical = rInNorm * rsPhysical;
    float boundary = max(1.0 - sqrt(rInPhysical / rPhysical), 0.0);
    float flux = (3.0 * P.G * m * mdot) / max(8.0 * M_PI * sigmaSB * pow(rPhysical, 3.0), 1e-30);
    flux *= boundary;

    if (P.visibleTeffModel == 2u) {
        float rM = 2.0 * rNorm;
        float rInM = 2.0 * rInNorm;
        float a = (FC_METRIC == 0) ? 0.0 : clamp(P.spin, -0.999, 0.999);
        float rel = disk_nt_flux_correction(rM, rInM, a);
        flux *= rel;
    }

    float teff4 = max(flux, 0.0);
    if (!(teff4 > 0.0) || !isfinite(teff4)) return 0.0;
    return max(pow(teff4, 0.25), 1.0);
}

// Public visible-Teff entry: whichever calibration backbone is selected
// (parametric, thin-disk, NT-corrected, GRMHD-hybrid, slim), returning
// radiation heats the same photosphere, so the geodesic-transfer enhancement
// multiplies the result exactly once here. (The E(r) profile is derived from
// the NT flux shape; for non-NT backbones it is the same bounded, inner-peaked
// heating applied as an approximation, and it is off unless
// --disk-returning-rad is set.)
static inline float disk_visible_teff(float rEmitM, constant Params& P) {
    return disk_visible_teff_base(rEmitM, P) * disk_returning_rad_enhancement(rEmitM, P);
}

// Authoritative effective temperature stored by a clean thin-surface
// collision. Physical Page--Thorne mode is already outer-tapered inside
// thin_teff; the explicitly parametric visible/slim surrogate backbones need
// the same finite-source taper here. Color correction is intentionally absent.
static inline float disk_thin_surface_teff(float rEmitM, constant Params& P) {
    float rs = max(P.rs, 1e-6);
    float rNorm = rEmitM / rs;
    if (P.visibleTeffModel == 3u || P.visibleTeffModel == 4u) {
        float taper = disk_thin_outer_flux_taper(rNorm, P);
        return disk_visible_teff(rEmitM, P) * pow(max(taper, 0.0), 0.25);
    }
    return thin_teff(rNorm, P);
}

static inline bool disk_schwarzschild_circular_constants(float rM,
                                                         thread float& E,
                                                         thread float& L)
{
    if (!(rM > 3.01)) return false;
    float den = sqrt(max(rM * (rM - 3.0), 1e-12));
    E = (rM - 2.0) / den;
    L = rM / sqrt(max(rM - 3.0, 1e-12));
    return isfinite(E) && isfinite(L) && (E > 0.0);
}

static inline bool disk_schwarzschild_plunge_local_beta(float rM,
                                                        float rMsM,
                                                        thread float& betaR,
                                                        thread float& betaPhi)
{
    betaR = 0.0;
    betaPhi = 0.0;
    float Ems = 0.0;
    float Lms = 0.0;
    if (!disk_schwarzschild_circular_constants(rMsM, Ems, Lms)) return false;
    float w = 1.0 - 2.0 / max(rM, 1e-6);
    if (!(w > 1e-8)) return false;
    float ur2 = Ems * Ems - w * (1.0 + (Lms * Lms) / max(rM * rM, 1e-12));
    if (!(ur2 >= 0.0)) ur2 = 0.0;
    float ur = -sqrt(max(ur2, 0.0)); // inward plunge
    float ut = Ems / w;
    if (!(ut > 1e-8)) return false;
    float uphi = Lms / max(rM * rM, 1e-12);
    float drdt = ur / ut;
    betaR = drdt / w;
    betaPhi = (rM * uphi / ut) / sqrt(max(w, 1e-12));
    float beta2 = betaR * betaR + betaPhi * betaPhi;
    if (!isfinite(beta2)) return false;
    if (beta2 > 0.999 * 0.999) {
        float scale = 0.999 / sqrt(max(beta2, 1e-12));
        betaR *= scale;
        betaPhi *= scale;
    }
    return true;
}

static inline bool disk_kerr_circular_constants(float rM,
                                                float a,
                                                thread float& E,
                                                thread float& L)
{
    float rr = max(rM, 1e-6);
    float x = sqrt(rr);
    float denTerm = rr * x - 3.0 * x + 2.0 * a;
    if (!(denTerm > 1e-10)) return false;
    float den = pow(rr, 0.75) * sqrt(denTerm);
    if (!(den > 1e-12)) return false;
    E = (rr * x - 2.0 * x + a) / den;
    L = (rr * rr - 2.0 * a * x + a * a) / den;
    return isfinite(E) && isfinite(L) && (E > 0.0);
}

static inline bool disk_kerr_plunge_kinematics(float rM,
                                               float rMsM,
                                               float a,
                                               thread float& omega,
                                               thread float& drdt,
                                               thread float& vrRatioOut)
{
    float Ems = 0.0;
    float Lms = 0.0;
    if (!disk_kerr_circular_constants(rMsM, a, Ems, Lms)) return false;
    KerrCovMetric cov = kerr_cov_metric(rM, 0.5 * M_PI, a);
    float det = cov.gtphi * cov.gtphi - cov.gtt * cov.gphiphi;
    if (!(det > 1e-12)) return false;
    float ut = (Ems * cov.gphiphi + Lms * cov.gtphi) / det;
    float uphi = (-Ems * cov.gtphi - Lms * cov.gtt) / det;
    if (!(ut > 1e-8) || !isfinite(uphi)) return false;
    float ur2Num = -1.0
                 - cov.gtt * ut * ut
                 - 2.0 * cov.gtphi * ut * uphi
                 - cov.gphiphi * uphi * uphi;
    float ur2 = ur2Num / max(cov.grr, 1e-12);
    float ur = -sqrt(max(ur2, 0.0)); // inward plunge
    omega = uphi / ut;
    drdt = ur / ut;
    if (!isfinite(omega) || !isfinite(drdt)) return false;
    float vrRef = sqrt(max(1.0 / max(rM, 1e-6), 1e-8));
    vrRatioOut = clamp(drdt / max(vrRef, 1e-6), -1.0, 1.0);
    return true;
}

// Invariant g-factor evaluation for Schwarzschild using direct 4-vector
// contraction: g=(u_obs.k)/(u_emit.k). The geodesic state is the
// past-directed q=-k, so every covariant photon component below is formed
// from the physical future-directed k=-q before either contraction.
//
// The photon state lives in the ray's own orbital plane: spherical radius
// r = |x| and phi measured from newX toward newY, with plane normal
// n = newX x newY (rayPlaneNormal).  The emitter moves in the disk frame:
// betaRCoord along the cylindrical radial direction rho_hat and
// betaPhiCoord along z_hat x rho_hat (+phi about world +z), both local
// static-observer speeds.  The photon has no component normal to its plane
// (k^theta = 0 there), so k.u needs only the emitter velocity's projections
// on the plane's r_hat and e_phi = n x r_hat; this is exact at any height.
// gamma keeps the full speed.
static inline bool disk_schwarzschild_direct_gfactor(float3 emitPos,
                                                     float rObs,
                                                     float4 backwardQDeriv,
                                                     float betaRCoord,
                                                     float betaPhiCoord,
                                                     float3 rayPlaneNormal,
                                                     float observerEnergyScale,
                                                     constant Params& P,
                                                     thread float& gOut)
{
    float rSph = length(emitPos);
    float rE = max(rSph, 1.0001 * P.rs);
    float wE = clamp(1.0 - P.rs / rE, 1e-8, 1.0);

    float br = clamp(betaRCoord, -0.9999, 0.9999);
    float bp = clamp(betaPhiCoord, -0.9999, 0.9999);
    float b2 = br * br + bp * bp;
    if (b2 > 0.999999) {
        float scale = 0.999999 / sqrt(max(b2, 1e-12));
        br *= scale;
        bp *= scale;
        b2 = br * br + bp * bp;
    }
    float gamma = 1.0 / sqrt(max(1.0 - b2, 1e-12));

    float rho = length(emitPos.xy);
    float3 rhoHat = (rho > 1e-12) ? float3(emitPos.xy / rho, 0.0) : float3(1.0, 0.0, 0.0);
    float3 zCrossRho = float3(-rhoHat.y, rhoHat.x, 0.0);
    float3 betaWorld = br * rhoHat + bp * zCrossRho;
    float3 rHat = emitPos / max(rSph, 1e-12);
    float3 ePhiPlane = cross(rayPlaneNormal, rHat);
    float brPlane = dot(betaWorld, rHat);
    float bpPlane = dot(betaWorld, ePhiPlane);

    float u_t = gamma / sqrt(wE);
    float u_r = gamma * (brPlane * P.c) * sqrt(wE);
    float u_phi = gamma * (bpPlane * P.c) / max(rE, 1e-9);

    float k_t = wE * P.c * P.c * backwardQDeriv.x;
    float k_r = -backwardQDeriv.y / wE;
    float k_phi = -rE * rE * backwardQDeriv.w;

    // The ray initializer rescales q to unit static-observer frequency. Keep
    // the requested observer's invariant numerator through that affine scale.
    // Default static Schwarzschild has observerEnergyScale == 1 exactly.
    float eObs = observerEnergyScale * P.c * P.c;
    float eEmit = -(u_t * k_t + u_r * k_r + u_phi * k_phi);
    if (!(eObs > 1e-20) || !(eEmit > 1e-20) || !isfinite(eObs) || !isfinite(eEmit)) {
        return false;
    }
    gOut = eObs / eEmit;
    return isfinite(gOut) && gOut > 0.0;
}

// Invariant Kerr redshift factor for an equatorial emitter and the finite-radius
// observer used by kerr_init_backward_hamiltonian. The Hamiltonian state and
// KerrRayConstants share one affine normalization. Production uses the
// observer-frequency gauge and consumes q_t/q_phi independently; only the
// frozen Phase-1 compatibility probe supplies q_t=1 and q_phi=-Lz/E.
static inline bool disk_kerr_flow_gfactor(float rM,
                                          float a,
                                          float omega,
                                          float drdt,
                                          KerrRayConstants rayConstants,
                                          float backwardQPrOverE,
                                          constant Params& P,
                                          thread float& gOut)
{
    KerrCovMetric cov = kerr_cov_metric(max(rM, 1.0001), 0.5 * M_PI, a);
    float uDen = -(cov.gtt
                 + 2.0 * omega * cov.gtphi
                 + omega * omega * cov.gphiphi
                 + cov.grr * drdt * drdt);
    if (!(uDen > 1e-12) || !isfinite(uDen)) return false;

    float uTime = 1.0 / sqrt(max(uDen, 1e-12));
    float eEmit = uTime * (
        rayConstants.qT + omega * rayConstants.qPhi +
        drdt * backwardQPrOverE
    );
    if (!(eEmit > 1e-8) || !isfinite(eEmit)) return false;

    // Per-ray numerator from q^(a)=(-1,n_LOS) and the actual packed observer
    // tetrad. It includes radial/polar custom boosts and signed circular
    // observers; reducing it to the old ZAMO-only (E-omega L)/alpha identity
    // would discard those physical terms.
    float eObs = rayConstants.qObs;
    if (!(eObs > 1e-8) || !isfinite(eObs)) return false;

    gOut = eObs / eEmit;
    return isfinite(gOut) && gOut > 0.0;
}

static inline bool inside_disk_volume(float3 pos, constant Params& P) {
    float dxy = length(float2(pos.x, pos.y));
    float rMin = disk_emit_min_radius_m(P);
    float rMax = P.re;
    float halfH = disk_half_thickness_m(dxy, P);
    // Choke-point #2: explicit mode routing for where volume effects are permitted.
    bool useVolumeBounds = false;
    if (P.diskVolumeMode != 0u) {
        if (FC_PHYSICS_MODE == 3u || FC_PHYSICS_MODE == 2u) {
            useVolumeBounds = true;
        } else if (FC_PHYSICS_MODE == 1u) {
            float tauCtrl = max(P.diskCloudOpticalDepth, 0.0) * max(P.diskVolumeTauScale, 0.0);
            useVolumeBounds = (tauCtrl > 1e-8);
        }
    }
    if (useVolumeBounds) {
        float rs = max(P.rs, 1e-6);
        float volHalfH = max(P.diskVolumeZNormMax * rs, 1e-6);
        float volRMin = max(P.diskVolumeRNormMin * rs, rMin);
        float volRMax = max(P.diskVolumeRNormMax * rs, volRMin + 1e-6);
        rMin = max(rMin, volRMin);
        rMax = min(P.re, volRMax);
        halfH = max(halfH, volHalfH);
    }
    return (dxy > rMin && dxy < rMax && abs(pos.z) < halfH);
}

static inline bool segment_enter_disk(float3 p0,
                                      float3 p1,
                                      constant Params& P,
                                      thread float& tEnter)
{
    // The analytic thin source is a zero-thickness equatorial photosphere.
    // P.he remains available to volume/cloud surrogates, but must not move the
    // scientific emitting event off theta=pi/2 or turn a circular equatorial
    // emitter into an unphysical constant-z orbit.
    if (FC_PHYSICS_MODE == 0u) {
        if (p0.z * p1.z > 0.0 || abs(p0.z - p1.z) <= 1.0e-20) return false;
        float tZ = clamp(p0.z / (p0.z - p1.z), 0.0, 1.0);
        float3 crossPos = mix(p0, p1, tZ);
        float dxy = length(crossPos.xy);
        if (dxy > disk_emit_min_radius_m(P) && dxy < P.re) {
            tEnter = tZ;
            return true;
        }
        return false;
    }

    bool in0 = inside_disk_volume(p0, P);
    bool in1 = inside_disk_volume(p1, P);

    if (!in0 && in1) {
        float lo = 0.0;
        float hi = 1.0;
        for (int i = 0; i < 10; ++i) {
            float mid = 0.5 * (lo + hi);
            bool inMid = inside_disk_volume(mix(p0, p1, mid), P);
            if (inMid) hi = mid;
            else lo = mid;
        }
        tEnter = hi;
        return true;
    }

    // Outside -> outside: fast thin-disk midplane crossing check.
    // For thin disks (halfH << segment length), the ray crosses z = 0 (equatorial
    // plane) without either endpoint landing inside the volume box. Solve
    //   t_cross = p0.z / (p0.z - p1.z)   (linear zero of z along segment)
    // analytically and validate against radial disk bounds. This replaces the
    // 48-step coarse scan for the dominant thin-disk skip-through case.
    if (p0.z * p1.z < 0.0) {
        float tZ = clamp(p0.z / (p0.z - p1.z), 0.0, 1.0);
        float3 crossPos = mix(p0, p1, tZ);
        if (inside_disk_volume(crossPos, P)) {
            tEnter = tZ;
            return true;
        }
    }

    // Fallback coarse scan for thick-disk radial entry (segment approaches from
    // the side without crossing the midplane, e.g. near-equatorial grazing rays).
    // Reduced to 16 steps; the midplane fast path above handles the thin-disk case.
    const int coarse = 16;
    bool prevIn = in0;
    float prevT = 0.0;
    for (int i = 1; i <= coarse; ++i) {
        float t = float(i) / float(coarse);
        bool nowIn = inside_disk_volume(mix(p0, p1, t), P);
        if (!prevIn && nowIn) {
            float lo = prevT;
            float hi = t;
            for (int j = 0; j < 10; ++j) {
                float mid = 0.5 * (lo + hi);
                bool inMid = inside_disk_volume(mix(p0, p1, mid), P);
                if (inMid) hi = mid;
                else lo = mid;
            }
            tEnter = hi;
            return true;
        }
        prevIn = nowIn;
        prevT = t;
    }
    return false;
}

static inline float hash13(float3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

static inline float2 hash23(float2 p) {
    float3 p3 = fract(float3(p.x, p.y, p.x) * float3(0.1031, 0.1030, 0.0973));
    p3 += dot(p3, p3.yzx + 33.33);
    return fract(float2((p3.x + p3.y) * p3.z,
                        (p3.x + p3.z) * p3.y));
}

static inline float noise3D(float3 p) {
    float3 i = floor(p);
    float3 f = fract(p);
    float3 u = f * f * (3.0 - 2.0 * f);

    float n000 = hash13(i + float3(0.0, 0.0, 0.0));
    float n100 = hash13(i + float3(1.0, 0.0, 0.0));
    float n010 = hash13(i + float3(0.0, 1.0, 0.0));
    float n110 = hash13(i + float3(1.0, 1.0, 0.0));
    float n001 = hash13(i + float3(0.0, 0.0, 1.0));
    float n101 = hash13(i + float3(1.0, 0.0, 1.0));
    float n011 = hash13(i + float3(0.0, 1.0, 1.0));
    float n111 = hash13(i + float3(1.0, 1.0, 1.0));

    float nx00 = mix(n000, n100, u.x);
    float nx10 = mix(n010, n110, u.x);
    float nx01 = mix(n001, n101, u.x);
    float nx11 = mix(n011, n111, u.x);
    float nxy0 = mix(nx00, nx10, u.y);
    float nxy1 = mix(nx01, nx11, u.y);
    return mix(nxy0, nxy1, u.z);
}

static inline float fbm(float3 p) {
    float total = 0.0;
    float amplitude = 0.5;
    float frequency = 1.0;
    for (int i = 0; i < 4; ++i) {
        total += noise3D(p * frequency) * amplitude;
        amplitude *= 0.5;
        frequency *= 2.0;
        p += float3(0.25);
    }
    return total;
}

static inline float2 disk_div_free_turbulence(float2 q, float phase) {
    const float eps = 0.07;
    float3 base = float3(q * 4.5, phase * 0.3);
    float psiXm = noise3D(base + float3(-eps, 0.0, 0.0));
    float psiXp = noise3D(base + float3( eps, 0.0, 0.0));
    float psiYm = noise3D(base + float3(0.0, -eps, 0.0));
    float psiYp = noise3D(base + float3(0.0,  eps, 0.0));
    float dpsiDx = (psiXp - psiXm) / (2.0 * eps);
    float dpsiDy = (psiYp - psiYm) / (2.0 * eps);
    return float2(dpsiDy, -dpsiDx);
}

static inline float disk_particle_cell_density(float2 uv, float phase) {
    float2 cell = floor(uv);
    float2 f = fract(uv);
    float bestD2 = 1e9;
    for (int oy = -1; oy <= 1; ++oy) {
        for (int ox = -1; ox <= 1; ++ox) {
            float2 g = float2(float(ox), float(oy));
            float2 id = cell + g;
            float2 jitter = hash23(id + float2(phase * 0.37, -phase * 0.23));
            float2 center = g + jitter;
            float2 d = f - center;
            bestD2 = min(bestD2, dot(d, d));
        }
    }
    float dist = sqrt(bestD2);
    return smoothstep(0.62, 0.10, dist);
}

static inline float perlin_fade(float t) {
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0);
}

static inline float perlin_lerp(float a, float b, float t) {
    return a + t * (b - a);
}

static inline uint perlin_hash2(uint x, uint y, uint seed) {
    uint h = x * 374761393u + y * 668265263u + seed * 2246822519u + 3266489917u;
    h ^= (h >> 13);
    h *= 1274126177u;
    h ^= (h >> 16);
    return h;
}

static inline float perlin_grad2(uint h, float x, float y) {
    switch (h & 7u) {
        case 0u: return  x + y;
        case 1u: return -x + y;
        case 2u: return  x - y;
        case 3u: return -x - y;
        case 4u: return  x;
        case 5u: return -x;
        case 6u: return  y;
        default: return -y;
    }
}

static inline int perlin_pos_mod(int x, int m) {
    int r = x % m;
    return (r < 0) ? (r + m) : r;
}

static inline float perlin2_repeat(float x, float y, int repeatX, int repeatY, uint base) {
    int x0 = int(floor(x));
    int y0 = int(floor(y));
    int x1 = x0 + 1;
    int y1 = y0 + 1;

    float xf = x - float(x0);
    float yf = y - float(y0);

    int rx0 = perlin_pos_mod(x0, repeatX);
    int ry0 = perlin_pos_mod(y0, repeatY);
    int rx1 = perlin_pos_mod(x1, repeatX);
    int ry1 = perlin_pos_mod(y1, repeatY);

    float n00 = perlin_grad2(perlin_hash2(uint(rx0), uint(ry0), base), xf, yf);
    float n10 = perlin_grad2(perlin_hash2(uint(rx1), uint(ry0), base), xf - 1.0, yf);
    float n01 = perlin_grad2(perlin_hash2(uint(rx0), uint(ry1), base), xf, yf - 1.0);
    float n11 = perlin_grad2(perlin_hash2(uint(rx1), uint(ry1), base), xf - 1.0, yf - 1.0);

    float u = perlin_fade(xf);
    float v = perlin_fade(yf);
    float nx0 = perlin_lerp(n00, n10, u);
    float nx1 = perlin_lerp(n01, n11, u);
    return perlin_lerp(nx0, nx1, v);
}

static inline float disk_feb24_raw_perlin_texture_noise(float dxy, float phi, float z, constant Params& P) {
    float denom = max(P.re - P.rs, 1e-6);
    float u = clamp((dxy - P.rs) / denom, 0.0, 1.0);

    float spiral = phi + 1.8 * log(max(dxy / P.rs, 1.0));
    float c = cos(spiral);
    float s = sin(spiral);

    float bx = 12.0 * u + 2.6 * c;
    float by = 2.6 * s;

    float w1 = perlin2_repeat(96.0 * bx, 96.0 * by, 8192, 8192, 23u);
    float w2 = perlin2_repeat(144.0 * bx + 1.6 * w1, 144.0 * by - 1.1 * w1, 8192, 8192, 71u);

    float fbmVal = 0.0;
    float amp = 1.0;
    float freq = 1.0;
    float ampSum = 0.0;
    for (int i = 0; i < 5; ++i) {
        float nx = (bx + 0.20 * w1) * freq;
        float ny = (by + 0.18 * w2) * freq;
        float n = perlin2_repeat(128.0 * nx, 128.0 * ny, 8192, 8192, 101u + uint(i * 53));
        fbmVal += amp * n;
        ampSum += amp;
        amp *= 0.55;
        freq *= 2.0;
    }
    fbmVal = (ampSum > 0.0) ? (fbmVal / ampSum) : 0.0;

    float zFade = exp(-abs(z) / max(1.25 * P.he, 1e-6));
    float edgeIn = smoothstep(0.01, 0.08, u);
    float edgeOut = 1.0 - smoothstep(0.94, 0.998, u);
    float radialFade = edgeIn * edgeOut;
    return clamp(3.2 * fbmVal * zFade * radialFade, -1.0, 1.0);
}

static inline float disk_perlin_texture_noise(float dxy, float phi, float z, constant Params& P) {
    float denom = max(P.re - P.rs, 1e-6);
    float u = clamp((dxy - P.rs) / denom, 0.0, 1.0);

    float spiral = phi + 1.8 * log(max(dxy / P.rs, 1.0));
    float c = cos(spiral);
    float s = sin(spiral);

    if (P.diskNoiseModel == 2u) {
        // ec7c7cd legacy perlin path (returns [0,1]) for crisp stripe-like texture.
        float bx = 12.0 * u + 2.6 * c;
        float by = 2.6 * s;

        float w1 = perlin2_repeat(96.0 * bx, 96.0 * by, 8192, 8192, 23u);
        float w2 = perlin2_repeat(144.0 * bx + 1.6 * w1, 144.0 * by - 1.1 * w1, 8192, 8192, 71u);

        float fbmVal = 0.0;
        float amp = 1.0;
        float freq = 1.0;
        float ampSum = 0.0;
        for (int i = 0; i < 5; ++i) {
            float nx = (bx + 0.20 * w1) * freq;
            float ny = (by + 0.18 * w2) * freq;
            float n = perlin2_repeat(128.0 * nx, 128.0 * ny, 8192, 8192, 101u + uint(i * 53));
            fbmVal += amp * n;
            ampSum += amp;
            amp *= 0.55;
            freq *= 2.0;
        }
        fbmVal = (ampSum > 0.0) ? (fbmVal / ampSum) : 0.0;

        float zFade = exp(-abs(z) / max(1.25 * P.he, 1e-6));
        float edgeIn = smoothstep(0.01, 0.08, u);
        float edgeOut = 1.0 - smoothstep(0.94, 0.998, u);
        float radialFade = edgeIn * edgeOut;
        float n = clamp(3.2 * fbmVal * zFade * radialFade, -1.0, 1.0);
        return 0.5 + 0.5 * n;
    }

    float bx = 3.4 * u + 1.0 * c;
    float by = 1.0 * s;

    float w1 = perlin2_repeat(18.0 * bx, 18.0 * by, 4096, 4096, 23u);
    float w2 = perlin2_repeat(27.0 * bx + 0.9 * w1, 27.0 * by - 0.6 * w1, 4096, 4096, 71u);

    float fbmVal = 0.0;
    float amp = 1.0;
    float freq = 1.0;
    float ampSum = 0.0;
    for (int i = 0; i < 4; ++i) {
        float nx = (bx + 0.20 * w1 + 0.06 * w2) * freq;
        float ny = (by + 0.19 * w2 - 0.04 * w1) * freq;
        float n = perlin2_repeat(24.0 * nx, 24.0 * ny, 4096, 4096, 101u + uint(i * 53));
        fbmVal += amp * n;
        ampSum += amp;
        amp *= 0.60;
        freq *= 1.72;
    }
    fbmVal = (ampSum > 0.0) ? (fbmVal / ampSum) : 0.0;

    float laneCoord = 8.6 * u + 1.7 * spiral + 0.7 * w1 + 0.35 * w2;
    float filaments = 0.5 + 0.5 * sin(laneCoord);
    float coarse = 0.5 + 0.5 * fbmVal;
    float field = mix(coarse, filaments, 0.16);

    float zFade = exp(-abs(z) / max(1.25 * P.he, 1e-6));
    float edgeIn = smoothstep(0.01, 0.08, u);
    float edgeOut = 1.0 - smoothstep(0.94, 0.998, u);
    float radialFade = edgeIn * edgeOut;

    float centered = 2.0 * field - 1.0;
    centered *= 0.70 * zFade * radialFade;
    return clamp(centered, -1.0, 1.0);
}

// Classic stripe-style cloud texture from f552e72 era.
static inline float disk_classic_stripe_noise(float r, float phi, float z, constant Params& P) {
    float rNorm = (r - P.rs) / max(P.re - P.rs, 1e-6);
    float hNorm = z / max(P.he, 1e-6);

    float shearSpeed = 15.0 / (sqrt(max(rNorm, 0.0)) + 0.1);
    float angle = phi + shearSpeed;

    float3 pos = float3(rNorm * 4.0 * cos(angle),
                        rNorm * 4.0 * sin(angle),
                        hNorm * 1.5);

    float3 warp;
    warp.x = fbm(pos + float3(1.2, 3.4, 0.0));
    warp.y = fbm(pos + float3(8.3, 0.7, 0.0));
    warp.z = fbm(pos + float3(0.1, 5.2, 0.0));

    float n = fbm(pos + warp * 1.8);
    float radialEdge = smoothstep(0.0, 0.1, rNorm) * (1.0 - smoothstep(0.9, 1.0, rNorm));
    float verticalEdge = 1.0 - smoothstep(0.8, 1.6, abs(hNorm));
    n = (n - 0.4) * 2.5;
    return clamp(n * radialEdge * verticalEdge, 0.0, 1.0);
}

// NOTE: This function previously applied Perlin FBM + phase-wave texture to temperature.
// It is now replaced by disk_mri_heating_factor(), which derives fluctuation amplitude
// and correlation length from α-disk / MRI physics (H scale, α proxy) rather than from
// an arbitrary noise frequency. The diskPrecisionTexture parameter continues to gate it.
static inline float disk_precision_texture_factor(float dxy, float phi, float z, constant Params& P) {
    float amp = clamp(P.diskPrecisionTexture, 0.0, 1.0);
    if (!(amp > 1e-6)) return 1.0;
    // Pass diskPrecisionTexture as the amplitude so the caller-controlled strength
    // is preserved, while the spatial structure is now physically derived from MRI.
    return disk_mri_heating_factor_amp(dxy, phi, z, amp, 0.0, P);
}

static inline float disk_flow_radial_mix(float rRs, constant Params& P) {
    float reRs = max(P.re / max(P.rs, 1e-6), 1.02);
    float x = clamp((rRs - 1.0) / max(reRs - 1.0, 1e-6), 0.0, 1.0);
    return smoothstep(0.0, 1.0, x);
}

static inline float disk_orbital_boost_at_r(float rRs, constant Params& P) {
    float t = disk_flow_radial_mix(rRs, P);
    return mix(P.diskOrbitalBoostInner, P.diskOrbitalBoostOuter, t);
}

static inline float disk_radial_drift_at_r(float rRs, constant Params& P) {
    float t = disk_flow_radial_mix(rRs, P);
    return mix(P.diskRadialDriftInner, P.diskRadialDriftOuter, t);
}

static inline float disk_turbulence_at_r(float rRs, constant Params& P) {
    float t = disk_flow_radial_mix(rRs, P);
    return mix(P.diskTurbulenceInner, P.diskTurbulenceOuter, t);
}

static inline float disk_kepler_omega(float rRs, constant Params& P) {
    float rr = max(rRs, 1.0001);
    float omega = 1.0 / max(pow_1p5(rr), 1e-6);
    if (FC_METRIC == 1) {
        float a = clamp(P.spin, -0.999, 0.999);
        omega = 1.0 / max(pow_1p5(rr) + a, 1e-6);
    }
    return disk_orbital_boost_at_r(rr, P) * omega;
}

static inline float disk_cloud_noise(float r, float phi, float z, float ctLen, constant Params& P) {
    float rs = max(P.rs, 1e-6);
    float reRs = max(P.re / rs, 1.02);
    float heRs = max(P.he / rs, 1e-5);
    float heRsSafe = max(heRs, 1e-6);
    float spanRs = max(reRs - 1.0, 1e-6);

    float rRs = clamp(r / rs, 1.0005, reRs * 1.10);
    float phiFlow = phi;
    float zRs = z / rs;

    float accum = 0.0;
    float wsum = 0.0;
    float phase = P.diskFlowTime + 0.28 * (ctLen / rs);
    int streamSteps = clamp((int)round(P.diskFlowSteps), 2, 24);
    float baseDt = clamp(P.diskFlowStep, 0.02, 0.60);
    const float invTwoPi = 0.5 / M_PI;

    for (int i = 0; i < streamSteps; ++i) {
        float radialNorm = clamp((rRs - 1.0) / spanRs, 0.0, 1.0);
        float dt = baseDt * mix(0.55, 1.0, radialNorm);
        float2 er = float2(cos(phiFlow), sin(phiFlow));
        float2 ephi = float2(-er.y, er.x);
        float2 q = radialNorm * er;
        float localPhase = phase - float(i) * dt;

        float2 turbPlane = disk_div_free_turbulence(q + 0.35 * ephi, localPhase);
        float turbR = dot(turbPlane, er);
        float turbPhi = dot(turbPlane, ephi);
        float turbZ = 2.0 * noise3D(float3(q * 5.0, localPhase * 0.8 + 17.0)) - 1.0;
        float turbAmp = disk_turbulence_at_r(rRs, P);

        float omega = disk_kepler_omega(rRs, P);
        omega += (0.18 * turbAmp * turbPhi) / max(rRs, 1.0);

        float inward = disk_radial_drift_at_r(rRs, P) * (0.35 + 0.65 * sqrt(1.0 / max(rRs, 1.0)));
        float vR = -inward + 0.28 * turbAmp * turbR;
        float vZ = -0.30 * (zRs / heRsSafe) + 0.22 * turbAmp * turbZ;

        // Backtrace streamline so local density reflects particles flowing from upstream.
        rRs = clamp(rRs - vR * dt, 1.0005, reRs * 1.15);
        phiFlow -= omega * dt;
        zRs -= vZ * dt * heRs;

        float phiWrap = phiFlow * invTwoPi;
        float azCells = mix(48.0, 180.0, 1.0 - radialNorm);
        float2 uv = float2(radialNorm * 14.0,
                           phiWrap * azCells + localPhase * (2.0 + 3.0 * (1.0 - radialNorm)));
        float particle = disk_particle_cell_density(uv, localPhase + 19.3 * radialNorm);

        float3 filPos = float3(q * (8.0 + 4.0 * (1.0 - radialNorm)),
                               (zRs / heRsSafe) * 0.9);
        filPos.z += localPhase * 0.33;
        float fil = fbm(filPos);
        float ridge = 1.0 - abs(2.0 * fil - 1.0);
        float filament = smoothstep(0.38, 0.86, ridge);

        float radialEdge = smoothstep(0.00, 0.13, radialNorm) * (1.0 - smoothstep(0.78, 1.0, radialNorm));
        float verticalEdge = 1.0 - smoothstep(0.75, 1.9, abs(zRs) / heRsSafe);
        float sample = mix(particle, filament, 0.35) * radialEdge * verticalEdge;

        float w = pow(0.74, float(i));
        accum += sample * w;
        wsum += w;
    }

    if (!(wsum > 0.0)) return 0.0;
    float density = accum / wsum;
    density = pow(clamp(density, 0.0, 1.0), 0.85);
    return density;
}

constexpr sampler ATLAS_CLAMP_SAMPLER(coord::normalized,
                                      s_address::clamp_to_edge,
                                      t_address::clamp_to_edge,
                                      filter::linear);
constexpr sampler ATLAS_REPEAT_PHI_SAMPLER(coord::normalized,
                                           s_address::repeat,
                                           t_address::clamp_to_edge,
                                           filter::linear);
// Mosaic footprint filtering: trilinear + anisotropic sampling of
// a mipmapped MRI mosaic atlas.  Only used when the atlas texture carries mip
// levels; every other route keeps the base-level samplers above.
constexpr sampler ATLAS_MIP_REPEAT_PHI_SAMPLER(coord::normalized,
                                               s_address::repeat,
                                               t_address::clamp_to_edge,
                                               filter::linear,
                                               mip_filter::linear,
                                               max_anisotropy(16));
constexpr sampler VOLUME_SAMPLER(coord::normalized,
                                 s_address::clamp_to_edge,
                                 t_address::repeat,
                                 r_address::clamp_to_edge,
                                 filter::linear);

static inline float4 disk_sample_atlas(float r,
                                       float phi,
                                       constant Params& P,
                                       texture2d<float, access::sample> diskAtlasTex) {
    // Mode 4 textures are a mosaic-time library, not an (r, phi) atlas.
    if (P.diskAtlasMode == 0u || P.diskAtlasMode == 4u || P.diskAtlasWidth == 0u || P.diskAtlasHeight == 0u) {
        return float4(1.0, 0.0, 0.0, 1.0);
    }

    float rs = max(P.rs, 1e-6);
    float reRs = max(P.re / rs, 1.0001);
    float atlasRMin = max(P.diskAtlasRNormMin, 0.0);
    float atlasRMax = max(P.diskAtlasRNormMax, atlasRMin + 1e-6);
    if (!(atlasRMax > atlasRMin)) {
        atlasRMin = 1.0;
        atlasRMax = reRs;
    }
    float r01 = clamp((r / rs - atlasRMin) / max(atlasRMax - atlasRMin, 1e-6), 0.0, 1.0);
    float rWarp = max(P.diskAtlasRNormWarp, 1e-3);
    float rNorm = pow(r01, rWarp);
    float phiNorm = phi * (0.5 / M_PI);
    if (P.diskAtlasWrapPhi != 0u) {
        phiNorm = fract(phiNorm);
    } else {
        phiNorm = clamp(phiNorm, 0.0, 1.0);
    }

    float atlasX = phiNorm * float(max(P.diskAtlasWidth - 1u, 0u));
    float atlasY = rNorm * float(max(P.diskAtlasHeight - 1u, 0u));
    // Keep +0.5 pixel-center mapping so texture filtering matches legacy manual bilinear.
    float u = (atlasX + 0.5) / max(float(P.diskAtlasWidth), 1.0);
    float v = (atlasY + 0.5) / max(float(P.diskAtlasHeight), 1.0);
    if (P.diskAtlasWrapPhi != 0u) {
        return diskAtlasTex.sample(ATLAS_REPEAT_PHI_SAMPLER, float2(u, v));
    }
    return diskAtlasTex.sample(ATLAS_CLAMP_SAMPLER, float2(u, v));
}

static inline float4 disk_sample_atlas_source_filtered(float r,
                                                       float phi,
                                                       constant Params& P,
                                                       texture2d<float, access::sample> diskAtlasTex)
{
    float4 c = disk_sample_atlas(r, phi, P, diskAtlasTex);
    if (P.diskAtlasMode == 0u || P.diskAtlasWidth <= 1u || P.diskAtlasHeight <= 1u) {
        return c;
    }

    float rs = max(P.rs, 1e-6);
    float rRs = max(r / rs, 1.0);
    float atlasRSpan = max(P.diskAtlasRNormMax - P.diskAtlasRNormMin, 1e-4);
    float texelR = atlasRSpan / max(float(P.diskAtlasHeight), 1.0);
    float texelPhi = 6.283185307179586 / max(float(P.diskAtlasWidth), 1.0);
    float hOverR = clamp((P.he / rs) / max(rRs, 1.0), 0.002, 0.080);

    // Fixed source-space footprint for unresolved photospheric heating.  The
    // footprint is an intrinsic disk-coordinate scale set only by the atlas
    // resolution and H/r.  Image-order/path-length dependent averaging belongs
    // to ray differentials or pixel integration; feeding ct into this function
    // would make the same comoving disk cell have a different temperature for
    // different observers.
    float sigmaRrs = max(1.25 * texelR, 0.42 * hOverR * rRs);
    float sigmaPhi = max(1.25 * texelPhi, 0.42 * hOverR);

    float dr = sigmaRrs * rs;
    float dp = sigmaPhi;
    float4 sum = c * 0.36;
    sum += disk_sample_atlas(r + dr, phi, P, diskAtlasTex) * 0.12;
    sum += disk_sample_atlas(r - dr, phi, P, diskAtlasTex) * 0.12;
    sum += disk_sample_atlas(r, phi + dp, P, diskAtlasTex) * 0.12;
    sum += disk_sample_atlas(r, phi - dp, P, diskAtlasTex) * 0.12;
    sum += disk_sample_atlas(r + dr, phi + dp, P, diskAtlasTex) * 0.04;
    sum += disk_sample_atlas(r + dr, phi - dp, P, diskAtlasTex) * 0.04;
    sum += disk_sample_atlas(r - dr, phi + dp, P, diskAtlasTex) * 0.04;
    sum += disk_sample_atlas(r - dr, phi - dp, P, diskAtlasTex) * 0.04;

    // Estimate the local low-frequency atlas background in disk coordinates.
    // For hot-skin activity, compare primarily along phi at fixed radius. A
    // radial mean would mistake the physical radial flux/column gradient for a
    // heating excess and paint ring-like contours onto the photosphere.
    float bp = max(3.8 * sigmaPhi, 0.020);

    float4 azMean = sum * 0.22;
    azMean += disk_sample_atlas(r, phi + 1.7 * bp, P, diskAtlasTex) * 0.18;
    azMean += disk_sample_atlas(r, phi - 1.7 * bp, P, diskAtlasTex) * 0.18;
    azMean += disk_sample_atlas(r, phi + 3.4 * bp, P, diskAtlasTex) * 0.13;
    azMean += disk_sample_atlas(r, phi - 3.4 * bp, P, diskAtlasTex) * 0.13;
    azMean += disk_sample_atlas(r, phi + 5.1 * bp, P, diskAtlasTex) * 0.08;
    azMean += disk_sample_atlas(r, phi - 5.1 * bp, P, diskAtlasTex) * 0.08;

    float posColumn = max(sum.y - azMean.y, 0.0);
    float posTemp = max(sum.x - azMean.x, 0.0);
    float shearLike = abs(sum.z - azMean.z);
    float hotExcess = posColumn + 0.75 * posTemp + 0.55 * shearLike;
    float hotActivity = smoothstep(0.006, 0.058, hotExcess);

    sum.y = hotActivity;
    return sum;
}

// Authoritative profile-7 thin-surface atlas source.  Both the geodesic trace
// and the fixed-transport playback refresh kernel call this exact helper so
// temperature/activity filtering, clamps, and texture addressing cannot drift
// between a full retrace and a cached-source update.
static inline float2 disk_mri_atlas_surface_source(float r,
                                                   float phi,
                                                   constant Params& P,
                                                   texture2d<float, access::sample> diskAtlasTex)
{
    if (P.diskAtlasMode == 3u) {
        // Local-realization mosaic: x is the T_eff factor F^(1/4) of an
        // already photospherically filtered, ring-mean-preserving flux map.
        // Sample it directly; the axisymmetric-moment footprint and the
        // certified-Teff clamp below do not apply (ln F is bounded by +-6
        // as in the profile-8 flux factor).
        float x = disk_sample_atlas(r, phi, P, diskAtlasTex).x;
        return float2(clamp(x, exp(-1.5), exp(1.5)), 0.0);
    }
    float4 filtered = disk_sample_atlas_source_filtered(
        r, phi, P, diskAtlasTex
    );
    // Profile 7 stores a measured local-box activity moment as a deliberately
    // axisymmetric scalar.  Subtracting an azimuthal mean therefore erases the
    // signal exactly.  Preserve only that raw G lane for the dedicated MRI
    // mode; profiles 5/6 retain their source-space positive-excess filter.
    float activity = P.diskAtlasMode == 2u
        ? disk_sample_atlas(r, phi, P, diskAtlasTex).y
        : filtered.y;
    return float2(clamp(filtered.x, 0.65, 1.80),
                  clamp(activity, 0.0, 1.0));
}

// Mosaic footprint filtering (docs/realism/mri_local_realization_mosaic_v1.md).
// Mode-3 mosaic sample prefiltered
// over the pixel footprint on the disk plane.  The footprint is a ray cone of
// angular width pixelAngle evaluated at the emission event (width = angle *
// path length; lensing magnification is ignored), projected onto the disk:
// minor axis w across the in-plane photon direction, major axis w/mu along it.
// The two axes become texture-space derivatives for hardware anisotropic
// trilinear filtering of the mipmapped atlas.  Falls back to the point sample
// when the atlas has no mip chain.
static inline float2 disk_mri_atlas_surface_source_footprint(float r,
                                                             float phi,
                                                             float pathLen,
                                                             float3 toObserver,
                                                             constant Params& P,
                                                             texture2d<float, access::sample> diskAtlasTex)
{
    if (P.diskAtlasMode != 3u || diskAtlasTex.get_num_mip_levels() <= 1u ||
        P.diskAtlasWrapPhi == 0u || !(P.d > 0.0)) {
        return disk_mri_atlas_surface_source(r, phi, P, diskAtlasTex);
    }
    float rs = max(P.rs, 1e-6);
    float atlasRMin = max(P.diskAtlasRNormMin, 0.0);
    float atlasRMax = max(P.diskAtlasRNormMax, atlasRMin + 1e-6);
    float r01 = clamp((r / rs - atlasRMin) / max(atlasRMax - atlasRMin, 1e-6), 0.0, 1.0);
    float rWarp = max(P.diskAtlasRNormWarp, 1e-3);
    float rNorm = pow(r01, rWarp);
    float W = float(max(P.diskAtlasWidth, 1u));
    float H = float(max(P.diskAtlasHeight, 1u));
    float u = (fract(phi * (0.5 / M_PI)) * (W - 1.0) + 0.5) / W;
    float v = (rNorm * (H - 1.0) + 0.5) / H;

    float pixelAngle = length(P.planeX) / P.d;
    // The trace stores coordinate time with the backward-integration sign, so
    // the cone length is its magnitude.
    float w = pixelAngle * abs(pathLen);
    if (!isfinite(w)) w = 0.0;
    float3 d = normalize(toObserver);
    float mu = clamp(abs(d.z), 0.02, 1.0);
    float2 dp = d.xy;
    float dpLen = length(dp);
    float2 major = (dpLen > 1e-6) ? dp / dpLen : float2(1.0, 0.0);
    float2 minor = float2(-major.y, major.x);
    float2 er = float2(cos(phi), sin(phi));
    float2 ephi = float2(-er.y, er.x);
    // d(rNorm)/d(r) for the warp, then texel-space scale factors.
    float dRNormDr = rWarp * pow(max(r01, 1e-6), rWarp - 1.0) / (rs * max(atlasRMax - atlasRMin, 1e-6));
    float duDphi = (W - 1.0) / (W * 2.0 * M_PI);
    float dvDr = (H - 1.0) / H * dRNormDr;
    float rSafe = max(r, 1e-6);
    float2 a = major * (w / mu);
    float2 b = minor * w;
    float2 ga = float2(dot(a, ephi) / rSafe * duDphi, dot(a, er) * dvDr);
    float2 gb = float2(dot(b, ephi) / rSafe * duDphi, dot(b, er) * dvDr);
    float x = diskAtlasTex.sample(ATLAS_MIP_REPEAT_PHI_SAMPLER, float2(u, v), gradient2d(ga, gb)).x;
    return float2(clamp(x, exp(-1.5), exp(1.5)), 0.0);
}

// ---------------------------------------------------------------------------
// Atlas mode 4: local-realization-mosaic-time-v1 / -v2
// (docs/realism/mri_time_evolving_mosaic_v1_design.md).  The texture is a
// library, not an atlas: header / radial s(r) / inverse r(s) / lnM(w,f) /
// shearing-periodic wrap / snapshot blocks (lnM per snapshot pair), written by
// Blackhole/scripts/build_mri_mosaic_time_library.py, whose reference_ln_f is
// the exact CPU mirror of disk_mri_mosaic_time_ln_f below.  ln F is
// synthesised per disk hit at its BL emission time; no point-sample footprint
// filter is applied yet (SSAA is the reference).
// ---------------------------------------------------------------------------
#define MOSAIC_TIME_TEX_W 4096u

static inline uint mosaic_time_lowbias32(uint x) {
    x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; x ^= x >> 16;
    return x;
}

static inline float mosaic_time_hash01(int a, int b, int c, int d) {
    uint h = mosaic_time_lowbias32(uint(d) + 0x9E3779B9u);
    h = mosaic_time_lowbias32(uint(c) ^ h);
    h = mosaic_time_lowbias32(uint(b) ^ h);
    h = mosaic_time_lowbias32(uint(a) ^ h);
    return float(h >> 8) * (1.0 / 16777216.0);
}

static inline float4 mosaic_time_texel(texture2d<float, access::sample> tex, uint row, uint index) {
    return tex.read(uint2(index % MOSAIC_TIME_TEX_W, row + index / MOSAIC_TIME_TEX_W));
}

// Linear table interpolation, u in [0,1] over n entries (clamped).
static inline float4 mosaic_time_table(texture2d<float, access::sample> tex, uint row, uint n, float u) {
    float x = clamp(u, 0.0, 1.0) * float(n - 1u);
    uint i0 = min(uint(floor(x)), n - 2u);
    float f = x - float(i0);
    return mix(mosaic_time_texel(tex, row, i0), mosaic_time_texel(tex, row, i0 + 1u), f);
}

struct MosaicTimeHeader {
    uint nSeq, nSnap, tileNY, tileNX;
    float dtSnap, qBox, rho1, life, spin, rIscoM;
    uint nR, nS, nW, nF;
    float rNormMin, rNormMax, sMax, zMax;
    uint rowRadial, rowInverse, rowLnM, rowLib, rowWrap, blocksPerRow;
    uint marginal, rowQuantile, nQ;   // marginal 0: v1 ln blend + lnM; 1: v2 anamorphosis
    float boxLx, boxLy;
};

static inline MosaicTimeHeader mosaic_time_header(texture2d<float, access::sample> tex) {
    float4 h0 = tex.read(uint2(0, 0)), h1 = tex.read(uint2(1, 0)), h2 = tex.read(uint2(2, 0));
    float4 h3 = tex.read(uint2(3, 0)), h4 = tex.read(uint2(4, 0)), h5 = tex.read(uint2(5, 0));
    float4 h6 = tex.read(uint2(6, 0)), h7 = tex.read(uint2(7, 0));
    MosaicTimeHeader H;
    H.nSeq = uint(h0.y); H.nSnap = uint(h0.z); H.tileNY = uint(h0.w);
    H.tileNX = uint(h1.x); H.dtSnap = h1.y; H.qBox = h1.z; H.rho1 = h1.w;
    H.life = h2.x; H.spin = h2.y; H.rIscoM = h2.w;
    H.nR = uint(h3.x); H.rNormMin = h3.y; H.rNormMax = h3.z; H.nS = uint(h3.w);
    H.zMax = h4.x; H.sMax = h4.y; H.nW = uint(h4.z); H.nF = uint(h4.w);
    H.rowRadial = uint(h5.x); H.rowInverse = uint(h5.y); H.rowLnM = uint(h5.z); H.rowLib = uint(h5.w);
    H.boxLx = h6.x; H.boxLy = h6.y; H.blocksPerRow = uint(h6.z);
    H.rowWrap = uint(h7.x); H.marginal = uint(h7.y); H.rowQuantile = uint(h7.z); H.nQ = uint(h7.w);
    return H;
}

static inline float mosaic_time_snapshot_texel(texture2d<float, access::sample> tex,
                                               thread const MosaicTimeHeader& H,
                                               uint g, int iy, uint ix) {
    uint bx = g % H.blocksPerRow, by = g / H.blocksPerRow;
    int ny = int(H.tileNY);
    uint y = uint(((iy % ny) + ny) % ny);
    return tex.read(uint2(bx * H.tileNX + ix, H.rowLib + by * H.tileNY + y)).x;
}

// ln of the bilinear F sample at tile fraction (fy, fx), fx in [0, 2);
// columns beyond the box edge go through F(x + Lx, y) = F(x, y + wrap Ly).
static inline float mosaic_time_ln_bilinear(texture2d<float, access::sample> tex,
                                            thread const MosaicTimeHeader& H,
                                            uint seq, uint snap, float fy, float fx) {
    uint g = seq * H.nSnap + snap;
    float wrap = mosaic_time_texel(tex, H.rowWrap, g).x;
    int nx = int(H.tileNX);
    float x = fx * float(nx) - 0.5;
    int x0 = int(floor(x));
    float tx = x - float(x0);
    float col[2];
    for (int c = 0; c < 2; ++c) {
        int i = x0 + c;
        int k = (i >= 0) ? (i / nx) : -((-i + nx - 1) / nx);
        float y = (fy + float(k) * wrap) * float(H.tileNY) - 0.5;
        float yf = floor(y);
        float ty = y - yf;
        int y0 = int(yf);
        uint ic = uint(i - k * nx);
        col[c] = (1.0 - ty) * mosaic_time_snapshot_texel(tex, H, g, y0, ic)
               + ty * mosaic_time_snapshot_texel(tex, H, g, y0 + 1, ic);
    }
    return log((1.0 - tx) * col[0] + tx * col[1]);
}

// ln E[exp(w v) | seq, n0, f]: one nF x nW block per snapshot pair.
static inline float mosaic_time_lnm(texture2d<float, access::sample> tex,
                                    thread const MosaicTimeHeader& H, float w, float f,
                                    uint seq, uint n0) {
    float xw = clamp(w, 0.0, 1.0) * float(H.nW - 1u);
    float xf = clamp(f, 0.0, 1.0) * float(H.nF - 1u);
    uint iw = min(uint(floor(xw)), H.nW - 2u);
    uint jf = min(uint(floor(xf)), H.nF - 2u);
    float a = xw - float(iw), b = xf - float(jf);
    uint base = (seq * (H.nSnap - 1u) + n0) * H.nF * H.nW;
    float t00 = mosaic_time_texel(tex, H.rowLnM, base + jf * H.nW + iw).x;
    float t01 = mosaic_time_texel(tex, H.rowLnM, base + jf * H.nW + iw + 1u).x;
    float t10 = mosaic_time_texel(tex, H.rowLnM, base + (jf + 1u) * H.nW + iw).x;
    float t11 = mosaic_time_texel(tex, H.rowLnM, base + (jf + 1u) * H.nW + iw + 1u).x;
    return (1.0 - a) * (1.0 - b) * t00 + a * (1.0 - b) * t01 + (1.0 - a) * b * t10 + a * b * t11;
}

// ln F at (r/r_s, BL phi, BL time tM in M).  v1: expectation-normalised ln F blend;
// v2: the blend of per-map normal scores is mapped through the source quantile table.
static inline float disk_mri_mosaic_time_ln_f(float rNorm, float phi, float tM,
                                              texture2d<float, access::sample> tex) {
    MosaicTimeHeader H = mosaic_time_header(tex);
    const float twoPi = 2.0 * M_PI;
    float a = H.spin, T = H.life, dt = H.dtSnap, q = H.qBox;
    float usable = float(H.nSnap - 1u) * dt - T;
    float s = mosaic_time_table(tex, H.rowRadial, H.nR,
                                (rNorm - H.rNormMin) / (H.rNormMax - H.rNormMin)).x;
    float omRow = 1.0 / (pow(max(2.0 * rNorm, H.rIscoM), 1.5) + a);
    float acc = 0.0, lnn = 0.0;
    for (int db = 0; db > -2; --db) {
        int n = int(floor(2.0 * s)) + db;
        float su = s - 0.5 * float(n);
        float4 inv = mosaic_time_table(tex, H.rowInverse, H.nS, (0.5 * float(n) + 0.5) / H.sMax);
        float nphi = max(rint(twoPi / inv.y), 1.0);
        float dphi = twoPi / nphi;
        float rcm = max(2.0 * inv.x, H.rIscoM);
        float rc15 = pow(rcm, 1.5);
        float omC = 1.0 / (rc15 + a);
        float ut = (rc15 + a) / sqrt(rcm * rcm * rcm - 3.0 * rcm * rcm + 2.0 * a * rc15);
        float beta = 1.0 / (rc15 * ut);
        float ws = sin(M_PI * su);
        float tau = beta * tM;
        for (int de = 0; de > -2; --de) {
            int e = int(floor(tau / (0.5 * T))) + de;
            float st = (tau - float(e) * 0.5 * T) / T;
            float wt = sin(M_PI * st);
            float tb = float(e) * 0.5 * T / beta;
            float rowOff = mosaic_time_hash01(n, e, -1, 1) * dphi;
            float ang = phi - omC * tb - omRow * (tM - tb) - rowOff;
            float pp = (ang - twoPi * floor(ang / twoPi)) / dphi;
            int twoN = int(2.0 * nphi);
            for (int dk = 0; dk > -2; --dk) {
                int k = int(floor(2.0 * pp)) + dk;
                float sp = pp - 0.5 * float(k);
                int kk = ((k % twoN) + twoN) % twoN;
                float wp = sin(M_PI * sp);
                uint seq = min(uint(floor(mosaic_time_hash01(n, e, kk, 4) * float(H.nSeq))), H.nSeq - 1u);
                float shift = mosaic_time_hash01(n, e, kk, 2);
                float start = mosaic_time_hash01(n, e, kk, 3) * usable;
                float xshift = mosaic_time_hash01(n, e, kk, 5);
                float tauRel = st * T;
                float fxc = su + xshift;
                float x = (fxc - 0.5) * H.boxLx;
                float ybox = sp + shift - q * x * tauRel / H.boxLy;
                float idx = (start + tauRel) / dt;
                uint n0 = uint(clamp(floor(idx), 0.0, float(H.nSnap - 2u)));
                float f = clamp(idx - float(n0), 0.0, 1.0);
                float ya = ybox + q * x * f * dt / H.boxLy;
                float yb = ybox - q * x * (1.0 - f) * dt / H.boxLy;
                float va = mosaic_time_ln_bilinear(tex, H, seq, n0, ya - floor(ya), fxc);
                float vb = mosaic_time_ln_bilinear(tex, H, seq, n0 + 1u, yb - floor(yb), fxc);
                float v = ((1.0 - f) * va + f * vb) / sqrt((1.0 - f) * (1.0 - f) + f * f + 2.0 * f * (1.0 - f) * H.rho1);
                float w = ws * wt * wp;
                acc += w * v;
                if (H.marginal == 0u) {
                    lnn += mosaic_time_lnm(tex, H, w, f, seq, n0);
                }
            }
        }
    }
    if (H.marginal != 0u) {
        float lnF = mosaic_time_table(tex, H.rowQuantile, H.nQ, (acc + H.zMax) / (2.0 * H.zMax)).x;
        return clamp(lnF, -6.0, 6.0);
    }
    return clamp(acc - lnn, -6.0, 6.0);
}

// T_eff factor F^(1/4) at a disk hit.  tSlow is the record's coordinate-time
// offset (ctLen, backward-integration sign) converted to M; the emission time
// is t_obs + tSlow with t_obs = 2 sqrt(2) diskFlowTime (the profile-8 convention).
static inline float disk_mri_mosaic_time_teff_factor(float rNorm, float phi, float ctLen,
                                                     constant Params& P,
                                                     texture2d<float, access::sample> tex) {
    float tSlow = isfinite(ctLen) ? ctLen / (0.5 * max(P.rs, 1e-6)) : 0.0;
    float tM = 2.8284271247 * P.diskFlowTime + tSlow;
    float lnF = disk_mri_mosaic_time_ln_f(rNorm, phi, tM, tex);
    return clamp(exp(0.25 * lnF), exp(-1.5), exp(1.5));
}

static inline float4 disk_sample_volume_grid(float rNorm,
                                             float phi,
                                             float zNorm,
                                             uint nr,
                                             uint nphi,
                                             uint nz,
                                             constant Params& P,
                                             texture3d<float, access::sample> diskVolumeTex)
{
    if (P.diskVolumeMode == 0u || nr == 0u || nphi == 0u || nz == 0u) {
        return float4(0.0);
    }
    if (nr == 1u || nphi == 1u || nz == 1u) {
        return diskVolumeTex.sample(VOLUME_SAMPLER, float3(0.5, 0.5, 0.5));
    }

    float rMin = max(P.diskVolumeRNormMin, 0.2);
    float rMax = max(P.diskVolumeRNormMax, rMin + 1e-6);
    float zMax = max(P.diskVolumeZNormMax, 1e-6);

    float ur = (rNorm - rMin) / max(rMax - rMin, 1e-6);
    float uz = (zNorm + zMax) / max(2.0 * zMax, 1e-6);
    if (!(ur >= 0.0 && ur <= 1.0 && uz >= 0.0 && uz <= 1.0)) {
        return float4(0.0);
    }
    if (P.diskVolumeFormat == 1u) {
        // GRMHD volume metadata may use the packed atlas radial-warp slot to
        // allocate more samples to the inner flow. Older volumes omit the field
        // and therefore keep the linear mapping with warp=1.
        ur = pow(clamp(ur, 0.0, 1.0), max(P.diskAtlasRNormWarp, 1e-3));
    }
    float up = fract(phi * (0.5 / M_PI));

    float xr = ur * float(nr - 1u);
    float yp = up * float(nphi);
    float zz = uz * float(nz - 1u);

    // Keep +0.5 voxel-center mapping so texture filtering matches legacy manual trilinear.
    float u = (xr + 0.5) / max(float(nr), 1.0);
    float v = (yp + 0.5) / max(float(nphi), 1.0);
    float w = (zz + 0.5) / max(float(nz), 1.0);
    return diskVolumeTex.sample(VOLUME_SAMPLER, float3(u, v, w));
}

static inline float4 disk_sample_volume_legacy(float rNorm,
                                               float phi,
                                               float zNorm,
                                               constant Params& P,
                                               texture3d<float, access::sample> diskVolumeTex)
{
    return disk_sample_volume_grid(rNorm, phi, zNorm, P.diskVolumeR, P.diskVolumePhi, P.diskVolumeZ, P, diskVolumeTex);
}

static inline float4 disk_sample_vol0(float rNorm,
                                      float phi,
                                      float zNorm,
                                      constant Params& P,
                                      texture3d<float, access::sample> diskVol0Tex)
{
    return disk_sample_volume_grid(rNorm, phi, zNorm, P.diskVolumeR0, P.diskVolumePhi0, P.diskVolumeZ0, P, diskVol0Tex);
}

static inline float4 disk_sample_vol1(float rNorm,
                                      float phi,
                                      float zNorm,
                                      constant Params& P,
                                      texture3d<float, access::sample> diskVol1Tex)
{
    return disk_sample_volume_grid(rNorm, phi, zNorm, P.diskVolumeR1, P.diskVolumePhi1, P.diskVolumeZ1, P, diskVol1Tex);
}


// ---------------------------------------------------------------------------
// mri-eddy-thin-disk-v1 dissipation field, shared by the compose stage
// (comp_mri_eddy_flux_factor_v1: flux modulation) and the KS thin-surface
// tracer (disk gaps, --disk-cloud-porosity).  Both must see the same field at
// the same (r, phi_BL, retarded t), so the core lives here, ahead of both in
// integral.metal.  See docs/realism/mri_eddy_thin_disk_v1.md.
static inline float disk_mri_eddy_hash01(uint x, uint y, uint salt) {
    uint h = x * 0x9E3779B1u ^ (y + 0x7F4A7C15u) * 0x85EBCA77u ^ (salt + 0x165667B1u) * 0xC2B2AE3Du;
    h ^= h >> 15u; h *= 0x2C1B3C6Du;
    h ^= h >> 12u; h *= 0x297A2D39u;
    h ^= h >> 15u;
    return float(h & 0x00FFFFFFu) * (1.0 / 16777216.0);
}

// EXPERIMENTAL (exp/mri-eddy-calibrated-v2): relativistic correction to the
// radiation-pressure scale height, H = kappa F / (c omega_z^2), relative to
// the Newtonian H_N = 1.5 (mdot/eta)(1 - sqrt(r_in/r)) M:
//   R = (F_PT / F_N) * Omega_N^2 / omega_z^2,
//   omega_z^2 = Omega^2 (1 - 4 a r^-1.5 + 3 a^2 r^-2),  Omega = 1/(r^1.5 + a)
// (prograde Kerr circular orbit, BL r in M).  F_PT / F_N is
// disk_nt_flux_correction; 0 where that fails dark.  Reference and the
// envelope bound: scripts/kerr_scale_height_ratio_v1.py.
static inline float disk_mri_eddy_h_ratio_v2(float rM, float rInM, float a) {
    float rel = disk_nt_flux_correction(rM, rInM, a);
    float x = pow(rM, 1.5);
    float vert = 1.0 - 4.0 * a / x + 3.0 * a * a / (rM * rM);
    if (!(rel > 0.0) || !(vert > 0.0)) return 0.0;
    float om = x + a;
    float kz = om * om / (rM * rM * rM * vert);
    float R = rel * kz;
    return isfinite(R) ? R : 0.0;
}

#ifndef BH_MRI_EDDY_M_OUTER
#define BH_MRI_EDDY_M_OUTER 4.0
#endif
// Per-mode constants of the mri-eddy field (docs/realism/26): they depend only
// on (band, layer, generation, n).  The field body and the per-frame table
// kernel both call this, so the table holds the same binary32 values.
static inline float4 disk_mri_eddy_mode_v1(uint gen, uint key, uint n, bool physV2,
                                           float kPhiScale, float mOuter) {
    constexpr float twoPi = 6.283185307179586;
    constexpr float kLo = 2.0;
    constexpr float logKSpan = 4.1588830834; // ln(128 / 2)
    float hK = disk_mri_eddy_hash01(gen, key, n * 4u + 0u);
    float hA = disk_mri_eddy_hash01(gen, key, n * 4u + 1u);
    float hP = disk_mri_eddy_hash01(gen, key, n * 4u + 2u);
    float k = kLo * exp(hK * logKSpan);
    float ang = twoPi * hA;
    float kr = k * cos(ang);
    float m = physV2 ? floor(kPhiScale * k * sin(ang) + 0.5)
                     : floor(k * sin(ang) + 0.5);
    if (abs(m) < 1.0) m = (sin(ang) >= 0.0) ? 1.0 : -1.0;
    float w = pow(k, -0.3333333) * (k * k / (k * k + kLo * kLo))
            * (m * m / (m * m + mOuter * mOuter));
    return float4(kr, m, w, hP);
}

// The same spectrum continued above k = 128, up to the waves the density cut
// still keeps at that radius: lnSpan is ln(k_max / 128) (--disk-cloud-detail).  Not in the mode table.
constant uint kMriEddyFineModes = 40u;   // 16 leave parallel hatching up close (docs/realism/35)
constant float kMriEddyFineLife = 0.5;       // orbits
constant float kMriEddyFineKPhiScale = 0.5;
static inline float4 disk_mri_eddy_fine_mode_v1(uint gen, uint key, uint n,
                                                float mOuter, float lnSpan) {
    uint i = (24u + n) * 4u;
    float lnk = disk_mri_eddy_hash01(gen, key, i) * lnSpan;
    float k = 128.0 * exp(lnk);
    float cosA, sinA = sincos(6.283185307179586 * disk_mri_eddy_hash01(gen, key, i + 1u), cosA);
    float mx = kMriEddyFineKPhiScale * k * sinA + 0.5;
    float m = floor(mx);
    // A wave within 1/32 of a rounding tie fades to nothing at the tie, so float error
    // cannot pick another full-strength wave (docs/realism/35).
    float tie = min(32.0 * min(mx - m, 1.0 - (mx - m)), 1.0);
    if (abs(m) < 1.0) m = (sinA >= 0.0) ? 1.0 : -1.0;
    // same power per octave as the 24 table modes over 6 octaves
    float w = 0.1984251315 * exp(-0.3333333 * lnk) * sqrt(lnSpan * (4.0 / 0.6931471806 / float(kMriEddyFineModes)))
            * (m * m / (m * m + mOuter * mOuter)) * tie;
    return float4(k * cosA, m, w, disk_mri_eddy_hash01(gen, key, i + 2u));
}

// Lifetime pi (exp(0.9 band) + a) M of a small eddy in units of 2^-20 M, bands 0 to 12
// (r up to 1800 M).  A float clock at t = 5000 M is off by 2e-4 M, 0.1 rad for the finest
// waves near the hole (docs/realism/35), so their age is an exact 64-bit difference.
constant long kMriEddyFineLifeFx[13] = {
    3294199L, 8102421L, 19928741L, 49016792L, 120561855L,
    296534313L, 729356719L, 1793928056L, 4412351027L, 10852632314L,
    26693168203L, 65654599558L, 161484257334L};
// Age (M) and generation of the small eddies at time t0M + tSlowM.
static inline float disk_mri_eddy_fine_age_v1(int bandI, uint layer, float bandOffset, float a,
                                              float t0M, float tSlowM, thread int& gen, thread float& tauF) {
    long tau = kMriEddyFineLifeFx[bandI] + ((long(rint(a * 16777216.0)) * 3294199L) >> 24);
    tauF = float(tau) * 9.5367431640625e-7;
    long t = long(rint(t0M * 1048576.0)) + long(rint(tSlowM * 1048576.0))
           + ((long(rint(bandOffset * 16777216.0)) * tau) >> 24) + (layer != 0u ? tau >> 1 : 0L);
    gen = int(floor((t0M + tSlowM) / tauF + bandOffset + 0.5 * float(layer)));
    long age = t - long(gen) * tau;
    if (age < 0L) { age += tau; gen -= 1; } else if (age >= tau) { age -= tau; gen += 1; }
    return float(age) * 9.5367431640625e-7;
}

// Vertical wavenumber of an eddy: uniform within +- four times its horizontal one at birth
// for the density (shear shortens the horizontal waves afterwards), once for the heating.  Waves
// of 1/2 to 1 H are then half decorrelated after 0.16 H and 0.42 H (boxes: 0.11 to 0.18 H and
// 0.38 H; docs/realism/35).
constant float kSmallHeatKz = 0.25;
// Pixel filter: length of the footprint along the line of sight for the density, against
// the heating.  A slanted ray already crosses many density waves and averages them itself.
constant float kMriEddyPixelDensityLength = 0.5;
static inline float disk_mri_eddy_kz_v3(uint gen, uint key, uint i, float k) {
    return 4.0 * k * (2.0 * disk_mri_eddy_hash01(gen, key, i) - 1.0);
}

// Per-frame mode table (texture, rgba32f, kMriEddyModeTableWidth x
// kMriEddyModeTableHeight): texel (layer * 24 + n, band * G + gi) holds
// disk_mri_eddy_mode_v1 of generation genHi - G + 1 + gi, genHi the
// generation at retarded time 0 (+1); the last row is the header.
constant uint kMriEddyModeTableModes = 24u;
constant int kMriEddyModeTableBands = 16;
constant int kMriEddyModeTableGens = 128;
constant uint kMriEddyModeTableWidth = 48u;
constant uint kMriEddyModeTableHeight = 2049u;   // 16 * 128 rows + header
constant float kMriEddyModeTableMagic = 2611.0;

static inline float disk_mri_eddy_mode_table_t0_v1(constant Params& P) {
    return 2.8284271247 * P.diskFlowTime;
}
static inline int disk_mri_eddy_mode_table_row_v1(int bandI, uint layer, float genF, float tau,
                                                  float bandOffset, constant Params& P) {
    if (bandI < 0 || bandI >= kMriEddyModeTableBands) return -1;
    int genHi = int(floor(disk_mri_eddy_mode_table_t0_v1(P) / tau + bandOffset
                          + 0.5 * float(layer))) + 1;
    int gi = int(genF) - (genHi - kMriEddyModeTableGens + 1);
    return (gi >= 0 && gi < kMriEddyModeTableGens) ? bandI * kMriEddyModeTableGens + gi : -1;
}
// Header texels: (magic, t0, G, physics version), (spin, m_outer, 0, 0).
static inline float4 disk_mri_eddy_mode_table_header0_v1(constant Params& P) {
    return float4(kMriEddyModeTableMagic, disk_mri_eddy_mode_table_t0_v1(P),
                  float(kMriEddyModeTableGens), float(P.mriEddyPhysicsVersion));
}
static inline float4 disk_mri_eddy_mode_table_header1_v1(constant Params& P) {
    float a = (P.metric == 1) ? clamp(P.spin, -0.9999, 0.9999) : 0.0;
    return float4(a, BH_MRI_EDDY_M_OUTER, 0.0, 0.0);
}

#define MRI_EDDY_FIELD_TABLE 0
#include "mri_eddy_field_body.metalh"
#undef MRI_EDDY_FIELD_TABLE
#define MRI_EDDY_FIELD_TABLE 1
#include "mri_eddy_field_body.metalh"
#undef MRI_EDDY_FIELD_TABLE

#if defined(BH_MRI_EDDY_MODE_TABLE_KERNEL) && (BH_MRI_EDDY_MODE_TABLE_KERNEL)
#if BH_MRI_EDDY_FAST
// Present only in a fast-math build (docs/realism/29): the host checks the
// loaded library for it and logs which field math the renderer runs.
kernel void mriEddyFastMathMarkerV1(device uint* out [[buffer(0)]]) { out[0] = 29u; }
#endif
// Fills the per-frame mode table (docs/realism/26), one thread per texel.
kernel void mriEddyModeTableV1(constant Params& P [[buffer(0)]],
                               texture2d<float, access::write> outTex [[texture(0)]],
                               uint2 gid [[thread_position_in_grid]]) {
    if (gid.x >= kMriEddyModeTableWidth || gid.y >= kMriEddyModeTableHeight) return;
    int rows = kMriEddyModeTableBands * kMriEddyModeTableGens;
    if (int(gid.y) == rows) {
        float4 h = (gid.x == 0u) ? disk_mri_eddy_mode_table_header0_v1(P)
                 : (gid.x == 1u) ? disk_mri_eddy_mode_table_header1_v1(P) : float4(0.0);
        outTex.write(h, gid);
        return;
    }
    // The same band / generation arithmetic as the field body.
    constexpr float twoPi = 6.283185307179586;
    constexpr float bandWidth = 0.6;
    bool physV2 = P.mriEddyPhysicsVersion == 2u;
    float lifeOrbits = physV2 ? 2.0 : 0.5;
    float kPhiScale = physV2 ? 0.2 : 1.0;
    constexpr float mOuter = BH_MRI_EDDY_M_OUTER;
    float a = (P.metric == 1) ? clamp(P.spin, -0.9999, 0.9999) : 0.0;
    uint layer = gid.x / kMriEddyModeTableModes, n = gid.x % kMriEddyModeTableModes;
    int bandI = int(gid.y) / kMriEddyModeTableGens, gi = int(gid.y) % kMriEddyModeTableGens;
    float bandF = float(bandI);
    float rBand = exp(bandF * bandWidth);
    float omegaBand = 1.0 / (pow(max(rBand, 1.0), 1.5) + a);
    float tau = lifeOrbits * twoPi / max(omegaBand, 1e-6);
    float bandOffset = disk_mri_eddy_hash01(as_type<uint>(bandI), 0x51u, 0x7Bu);
    int genHi = int(floor(disk_mri_eddy_mode_table_t0_v1(P) / tau + bandOffset
                          + 0.5 * float(layer))) + 1;
    uint gen = as_type<uint>(genHi - kMriEddyModeTableGens + 1 + gi);
    uint key = as_type<uint>(bandI) * 2654435761u + layer * 0x632BE5ABu;
    outTex.write(disk_mri_eddy_mode_v1(gen, key, n, physV2, kPhiScale, mOuter), gid);
}
#endif


// Standard normal CDF and its inverse (Abramowitz & Stegun 7.1.26 and
// 26.2.23; |error| < 1.5e-7 and < 4.5e-4).  Used only for the gap threshold
// and its flux normalisation.
static inline float disk_std_normal_cdf(float x) {
    float z = abs(x) * 0.70710678;
    float t = 1.0 / (1.0 + 0.3275911 * z);
    float y = 1.0 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t
                      - 0.284496736) * t + 0.254829592) * t * exp(-z * z);
    return 0.5 * (1.0 + (x >= 0.0 ? y : -y));
}
static inline float disk_std_normal_quantile(float p) {
    float q = clamp(p, 1e-6, 1.0 - 1e-6);
    float pp = (q < 0.5) ? q : 1.0 - q;
    float t = sqrt(-2.0 * log(pp));
    float x = t - (2.515517 + 0.802853 * t + 0.010328 * t * t)
                / (1.0 + 1.432788 * t + 0.189269 * t * t + 0.001308 * t * t * t);
    return (q < 0.5) ? -x : x;
}

// Gap model (--disk-cloud-porosity p, KS thin surface, mri-eddy only).  The
// lowest-p quantile of g = dn/sqrt(vn) is optically thin gas: no thermal
// emission, the ray passes through.  Opacity ramps over |g - z_p| < half
// width; inside the ramp a per-ray hash decides, so supersampling resolves
// translucent edges.  Returns the clump opacity in [0, 1].
constant float kDiskGapRampHalfWidth = 0.35;
static inline float disk_mri_eddy_clump_opacity_v1(float g, float porosity) {
    float z = disk_std_normal_quantile(porosity);
    return smoothstep(z - kDiskGapRampHalfWidth, z + kDiskGapRampHalfWidth, g);
}

#endif
