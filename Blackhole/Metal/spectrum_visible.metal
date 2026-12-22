// Auto-split from integral.metal (Phase 2 refactor).
#if defined(BH_INCLUDE_SPECTRUM_VISIBLE) && (BH_INCLUDE_SPECTRUM_VISIBLE)
struct ComposeParams {
    uint  tileWidth;
    uint  tileHeight;
    uint  downsample;
    uint  outTileWidth;
    uint  outTileHeight;
    uint  srcOffsetX;
    uint  srcOffsetY;
    uint  outOffsetX;
    uint  outOffsetY;
    uint  fullInputWidth;
    uint  fullInputHeight;
    float exposure;
    float dither;
    float innerEdgeMult;
    float spectralStep;
    float cloudQ10;
    float cloudInvSpan;
    uint  look;
    uint  spectralEncoding;
    uint  precisionMode;
    uint  analysisMode;
    uint  cloudBins;
    uint  lumBins;
    float lumLogMin;
    float lumLogMax;
    uint  cameraModel; // 0=legacy, 1=scientific sensor, 2=cinematic camera, 3=human eye
    float cameraPsfSigmaPx;
    float cameraReadNoise;
    float cameraShotNoise;
    float cameraFlareStrength;
    uint  backgroundMode; // 0=off, 1=stars
    float backgroundStarDensity;
    float backgroundStarStrength;
    float backgroundNebulaStrength;
    uint  preserveHighlightColor; // 1=reduce highlight desaturation to keep visible chroma
    uint  diskNoiseModel; // 0=streamline, 1=perlin soft, 2=legacy ec7, 3=legacy f552, 4=legacy periodic thin, 5=legacy feb24 raw perlin
    uint  cameraProfile; // 0=ideal, 1=scientific, 2=cinema digital, 3=full-frame photo
    uint  realismProfile; // 0=off, 1=physical, 2=observational, 3=cinematic
    uint  cameraFlags; // bits: aperture blades, rotation byte, DOF strength byte
    float4 cameraSceneR;
    float4 cameraSceneG;
    float4 cameraSceneB;
    float4 cameraDisplayR;
    float4 cameraDisplayG;
    float4 cameraDisplayB;
    float4 cameraSensorParams; // gain, fullWell, shoulderMix, blackLevel
    float4 cameraNoiseParams; // vignette, chromaNoiseMix, rowNoiseScale, toeStrength
    float4 cameraColorParams; // saturation, displayShoulder, lens f-number, focus depth
    float4 cameraGlareParams; // pixelAngleDeg, minGlareAngleDeg, angularFalloff, maxSampleMix
    // Physically anchored human-eye observer. x = adaptation luminance L_a in
    // cd/m^2 (0 disables the physiological path), y = absolute luminance per
    // CIE-Y unit after exposure (683.002 * cameraLuminanceScale; the neutral
    // density safe-viewing filter is folded into C.exposure), z = display
    // white anchor as a multiple of L_a, w = reserved.
    float4 eyeParams;
    // Photon-statistics sensor noise. x = photoelectrons at saturation for the
    // active ISO, y = effective read noise in electrons (read + dark + DSNU in
    // quadrature), z = PRNU fraction, w > 0.5 enables the physical noise model
    // (heuristic display-domain noise is disabled by the host when set).
    float4 cameraPhotonParams;
    // Fraunhofer diffraction of the polygonal iris. x = spike energy fraction
    // (0 disables), y = spike count (2N for odd blade counts, N for even),
    // z = spike rotation in radians, w = core falloff scale d0 in pixels
    // (grows with f-number: lobe spacing is proportional to lambda * N).
    float4 cameraDiffractionParams;
    // Catalog starfield (sky-star-catalog-v1, interpreter). skyCatalog is the
    // GPU address of the whole catalog file (nullptr = hash starfield).
    // Layout x = star count, y = cube-map cells per face edge, z = cellSum
    // offset, w = starDirFlux offset (both in float4 units from the file start).
    uint4 skyCatalogLayout;
    device const float4* skyCatalog;
    uint  skyCatalogStarColorOffset; // float4 units from the file start
    float skyCatalogGain; // display-like integrated flux of a V = 0 star at unit strength
    // --disk-precision-texture strength for the GRMHD (FC3) visible cloud
    // texture in comp_apply_linear_cloud_from_raw.  Mirrors
    // Params.diskPrecisionTexture so the cloud resolve needs only C.
    float diskPrecisionTexture;
    // Camera bloom (interpreter, full-frame compose routes only): energy-
    // conserving wide scatter of the exposed image, out = mix(img, K * img, s).
    // Strength s = 0 disables; radius is the kernel core width in output px.
    float cameraBloomStrength;
    float cameraBloomRadiusPx;
};

struct ComposeSolveParams {
    float cloudQuantileLow;
    float cloudQuantileHigh;
    float lumQuantile;
    float targetWhite;
    float pFloor;
    float lumMidQuantile;
    float targetMid;
    float maxExposureBoost;
};

struct ComposeSolveResult {
    float cloudQ10;
    float cloudQ90;
    float p50;
    float p995;
    float exposure;
    float pMid;
    uint  cloudSamples;
    uint  lumSamples;
};

constant ushort BAYER8_LUT[64] = {
     0,48,12,60, 3,51,15,63,
    32,16,44,28,35,19,47,31,
     8,56, 4,52,11,59, 7,55,
    40,24,36,20,43,27,39,23,
     2,50,14,62, 1,49,13,61,
    34,18,46,30,33,17,45,29,
    10,58, 6,54, 9,57, 5,53,
    42,26,38,22,41,25,37,21
};

static inline float3 comp_xyz_to_rgb(float3 xyz) {
    float3 r;
    r.x =  3.2406 * xyz.x + -1.5372 * xyz.y + -0.4986 * xyz.z;
    r.y = -0.9689 * xyz.x +  1.8758 * xyz.y +  0.0415 * xyz.z;
    r.z =  0.0557 * xyz.x + -0.2040 * xyz.y +  1.0570 * xyz.z;
    return max(r, 0.0);
}

static inline float comp_aces(float x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

static inline float comp_agx_like(float x) {
    float xb = min(max(x, 0.0), 1e12);
    float logv = log2(1.0 + xb);
    if (!isfinite(logv)) return 1.0;
    float t = logv / max(1.0 + logv, 1e-6);
    // smooth shoulder in display domain
    return clamp(t * t * (3.0 - 2.0 * t), 0.0, 1.0);
}

static inline float comp_hdr_like(float x) {
    float xb = min(max(x, 0.0), 1e12);
    // Slightly wider shoulder than ACES to preserve highlight color separation.
    const float a = 2.00;
    const float b = 0.020;
    const float c = 1.80;
    const float d = 0.240;
    const float e = 0.020;
    float y = (xb * (a * xb + b)) / max(xb * (c * xb + d) + e, 1e-8);
    y = clamp(y, 0.0, 1.0);
    // Keep mid-high contrast gentle while retaining brightness.
    return clamp(precise::pow(y, 0.92), 0.0, 1.0);
}

static inline float comp_realistic_like(float x) {
    float xb = min(max(x, 0.0), 1e12);
    // Neutral filmic curve: soft toe for faint sky, slower shoulder for hot disk highlights.
    const float a = 1.82;
    const float b = 0.030;
    const float c = 1.62;
    const float d = 0.310;
    const float e = 0.045;
    float y = (xb * (a * xb + b)) / max(xb * (c * xb + d) + e, 1e-8);
    y = clamp(y, 0.0, 1.0);
    float toe = smoothstep(0.0, 0.18, y);
    y = mix(0.72 * y, y, toe);
    return clamp(precise::pow(y, 0.98), 0.0, 1.0);
}

static inline float comp_sensor_filmic_like(float x) {
    float xb = min(max(x, 0.0), 1e12);
    // Camera-display comparison curve: a Hable-style filmic response with a
    // modest exposure-domain scale. It preserves midtone contrast and rolls
    // bright values into white without changing source radiance or bloom.
    const float A = 0.22;
    const float B = 0.30;
    const float C = 0.10;
    const float D = 0.20;
    const float E = 0.01;
    const float F = 0.30;
    float z = 2.2 * xb;
    float y = ((z * (A * z + C * B) + D * E) / max(z * (A * z + B) + D * F, 1e-8)) - E / F;
    const float W = 11.2;
    const float white = ((W * (A * W + C * B) + D * E) / max(W * (A * W + B) + D * F, 1e-8)) - E / F;
    y = clamp(y / max(white, 1e-8), 0.0, 1.0);
    return clamp(precise::pow(y, 0.99), 0.0, 1.0);
}

static inline float comp_structure_like(float x) {
    float xb = min(max(x, 0.0), 1e12);
    // Presentation-only log luma mapping for GRMHD hot-flow inspection.
    // It keeps radiance untouched before compose, but makes faint optically
    // thin structure visible without using false-color debug output.
    float y = log2(1.0 + 9.0 * xb) / log2(10.0);
    y = clamp(y, 0.0, 1.0);
    float toe = smoothstep(0.0, 0.08, y);
    y = mix(0.48 * y, y, toe);
    return clamp(precise::pow(y, 0.74), 0.0, 1.0);
}

// --look cinema-film (docs/realism/32_cinema_film_look_v1.md): log encoding over
// 16.5 stops, a sixth-order fit of the AgX default contrast curve, and the AgX
// inset matrix, which bleeds saturated light into the other channels so that
// overexposed colour turns white as on film. Results are display-encoded.
static inline float3 comp_film_curve(float3 v) {
    float3 x = clamp((precise::log2(max(v, float3(1e-10))) + 12.47393) / 16.5, 0.0, 1.0);
    float3 x2 = x * x, x4 = x2 * x2;
    return 15.5 * x4 * x2 - 40.14 * x4 * x + 31.96 * x4 - 6.868 * x2 * x + 0.4298 * x2 + 0.1191 * x - 0.00232;
}

static inline float3 comp_film_display(float3 rgb) {
    const float3x3 inset = float3x3(float3(0.842479062253094, 0.0423282422610123, 0.0423756549057051),
                                    float3(0.0784335999999992, 0.878468636469772, 0.0784336),
                                    float3(0.0792237451477643, 0.0791661274605434, 0.879142973793104));
    const float3x3 outset = float3x3(float3(1.196879005, -0.052896852, -0.052971636),
                                              float3(-0.098020881, 1.151903130, -0.098043450),
                                              float3(-0.099029744, -0.098961177, 1.151073673));
    float3 y = clamp(outset * comp_film_curve(inset * rgb), 0.0, 1.0);
    float l = dot(y, float3(0.2126, 0.7152, 0.0722));
    return clamp(l + (y - l) * 1.15, 0.0, 1.0);
}

static inline float comp_tonemap_luma(float x, uint look) {
    if (look == 9u) return precise::pow(clamp(comp_film_curve(float3(x)).x, 0.0, 1.0), 2.2); // --look cinema-film
    if (look == 7u) return comp_structure_like(x); // --look structure
    if (look == 6u) return comp_realistic_like(x); // --look realistic
    if (look == 5u) return comp_hdr_like(x); // --look hdr
    if (look == 3u) return comp_agx_like(x); // --look agx
    if (look == 8u) return comp_sensor_filmic_like(x); // --look sensor-filmic
    if (look == 4u) return clamp(x, 0.0, 1.0); // --look none
    return comp_aces(x); // default
}

static inline float3 comp_apply_look(float3 rgb, uint look) {
    if (look == 1u) { // interstellar
        float3 out;
        out.x = 1.08 * rgb.x + 0.03 * rgb.y - 0.03 * rgb.z;
        out.y = 0.02 * rgb.x + 1.02 * rgb.y - 0.01 * rgb.z;
        out.z = -0.03 * rgb.x + 0.00 * rgb.y + 0.90 * rgb.z;
        out = clamp(out, 0.0, 1.0);
        out = precise::pow(out, float3(0.95));
        return clamp(out, 0.0, 1.0);
    }
    if (look == 2u) { // eht
        float3 out;
        out.x = 1.30 * rgb.x + 0.22 * rgb.y - 0.02 * rgb.z;
        out.y = 0.18 * rgb.x + 1.03 * rgb.y - 0.07 * rgb.z;
        out.z = -0.06 * rgb.x + 0.02 * rgb.y + 0.52 * rgb.z;
        out = clamp(out, 0.0, 1.0);
        float y = dot(out, float3(0.2126, 0.7152, 0.0722));
        out = 0.75 * out + 0.25 * float3(y);
        out = precise::pow(out, float3(1.05));
        return clamp(out, 0.0, 1.0);
    }
    if (look == 5u) { // hdr
        float y = dot(rgb, float3(0.2126, 0.7152, 0.0722));
        float satBoost = 1.18 + 0.10 * smoothstep(0.05, 0.55, y) - 0.08 * smoothstep(0.82, 1.0, y);
        float3 out = mix(float3(y), rgb, satBoost);
        // Mild warm-cool separation for richer perceptual depth.
        out.x *= 1.03;
        out.z *= 0.98;
        out = clamp(out, 0.0, 1.0);
        out = precise::pow(out, float3(0.97));
        return clamp(out, 0.0, 1.0);
    }
    if (look == 6u) { // realistic
        float y = dot(rgb, float3(0.2126, 0.7152, 0.0722));
        float sat = 1.04 - 0.18 * smoothstep(0.62, 1.0, y);
        float3 out = mix(float3(y), rgb, sat);
        // Small daylight-like white balance; avoids the synthetic orange-only look.
        out *= float3(1.012, 1.000, 0.990);
        float contrast = smoothstep(0.02, 0.92, y);
        out = mix(out, out * (0.96 + 0.08 * contrast), 0.45);
        out = precise::pow(clamp(out, 0.0, 1.0), float3(1.01));
        return clamp(out, 0.0, 1.0);
    }
    if (look == 7u) { // structure
        float y = dot(rgb, float3(0.2126, 0.7152, 0.0722));
        float sat = 1.02 - 0.20 * smoothstep(0.72, 1.0, y);
        float3 out = mix(float3(y), rgb, sat);
        out = precise::pow(clamp(out, 0.0, 1.0), float3(0.92));
        return clamp(out, 0.0, 1.0);
    }
    if (look == 8u) { // sensor-filmic
        float y = dot(rgb, float3(0.2126, 0.7152, 0.0722));
        float sat = 1.03 - 0.15 * smoothstep(0.64, 1.0, y);
        float3 out = mix(float3(y), rgb, sat);
        // Slightly compress near-white chroma in a display-like way without a
        // stylized grade; hue stays tied to the tone-mapped RGB ratio.
        out = mix(out, out / (1.0 + 0.10 * out), 0.28 * smoothstep(0.78, 1.0, y));
        return clamp(out, 0.0, 1.0);
    }
    return clamp(rgb, 0.0, 1.0);
}

static inline float3 comp_apply_highlight_desaturation(float3 rgb, float lumTm, uint look, uint preserveHighlightColor) {
    if (look == 4u) return rgb;
    float shoulder = smoothstep(0.55, 1.0, lumTm);
    float gray = dot(rgb, float3(0.2126, 0.7152, 0.0722));
    float desat;
    if (preserveHighlightColor != 0u) {
        desat = (look == 5u) ? 0.03 : ((look == 8u) ? 0.05 : 0.08);
    } else {
        desat = (look == 5u) ? 0.08 : ((look == 8u) ? 0.14 : 0.24);
    }
    return mix(rgb, float3(gray), desat * shoulder);
}

static inline void comp_cie_xyz_bar(float lam, thread float& x_bar, thread float& y_bar, thread float& z_bar) {
    float3 bar = bh_cie1931_xyz_bar(lam);
    x_bar = bar.x;
    y_bar = bar.y;
    z_bar = bar.z;
}


static inline float comp_planck_lambda(float lam_m, float T) {
    const float C1 = 1.1910429e-16;
    const float C2 = 1.4387769e-2;
    float x = C2 / max(lam_m * T, 1e-30);
    x = clamp(x, 1e-8, 700.0);
    if (x > 80.0) {
        // For large x, exp(x) is enormous and radiance is effectively zero.
        return 0.0;
    }
    float denom = max(precise::exp(x) - 1.0, 1e-20);
    return C1 / (pow(lam_m, 5.0) * denom);
}

static inline float comp_planck_nu(float nu_hz, float T, constant Params& P) {
    const float H = 6.62607015e-34;
    float x = (H * nu_hz) / max(P.k * T, 1e-30);
    x = clamp(x, 1e-8, 700.0);
    if (x > 80.0) {
        return 0.0;
    }
    float denom = max(precise::exp(x) - 1.0, 1e-20);
    float num = 2.0 * H * nu_hz * nu_hz * nu_hz / max(P.c * P.c, 1e-30);
    return num / denom;
}

static inline float comp_visible_iNu_emit(float nuEm, float te, constant Params& P) {
    if (P.visibleEmissionModel == 1u) {
        // Synchrotron-inspired power-law spectrum:
        // I_nu ~ nu^{-alpha}, anchored to thermal scale at a visible pivot.
        float alpha = clamp(P.visibleEmissionAlpha, 0.0, 4.0);
        float nuPivot = 5.0e14;
        float pivot = comp_planck_nu(nuPivot, te, P);
        float ratio = max(nuEm / nuPivot, 1e-8);
        return pivot * pow(ratio, -alpha);
    }
    return comp_planck_nu(nuEm, te, P);
}

// Visible-spectrum integration using invariant I_nu / nu^3 transport:
// nu_em = nu_obs / g, I_nu_obs = g^3 I_nu_em(nu_em).
static inline void comp_visible_xyz_from_spectrum(float T_emit,
                                                  float g_total,
                                                  constant Params& P,
                                                  thread float& X,
                                                  thread float& Y,
                                                  thread float& Z,
                                                  thread float& yLum,
                                                  thread float& peakLamNm)
{
    X = 0.0;
    Y = 0.0;
    Z = 0.0;
    yLum = 0.0;
    peakLamNm = 380.0;
    float peakIlam = 0.0;

    float g = clamp(g_total, 1e-4, 1e4);
    float te = max(T_emit, 1.0);
    uint n = clamp(P.visibleSamples, 8u, 128u);
    float lamMin = 380.0;
    float lamMax = 780.0;
    float dLamNm = (n > 1u) ? ((lamMax - lamMin) / float(n - 1u)) : 0.0;
    float dLamM = dLamNm * 1e-9;
    float g3 = g * g * g;
    for (uint i = 0u; i < 128u; ++i) {
        if (i >= n) break;
        float lamNm = lamMin + dLamNm * float(i);
        float lamM = lamNm * 1e-9;
        float nuObs = P.c / max(lamM, 1e-30);
        float nuEm = nuObs / max(g, 1e-8);
        float iNuEm = comp_visible_iNu_emit(nuEm, te, P);
        float iNuObs = g3 * iNuEm;
        float iLamObs = iNuObs * P.c / max(lamM * lamM, 1e-30);

        float xBar, yBar, zBar;
        comp_cie_xyz_bar(lamNm, xBar, yBar, zBar);
        X += iLamObs * xBar * dLamM;
        Y += iLamObs * yBar * dLamM;
        Z += iLamObs * zBar * dLamM;
        yLum += iLamObs * dLamM;
        if (iLamObs > peakIlam) {
            peakIlam = iLamObs;
            peakLamNm = lamNm;
        }
    }
}

static inline void comp_visible_xyz_from_three_band_inu(float3 iNuVisObs,
                                                        float colorDilution,
                                                        constant Params& P,
                                                        thread float& X,
                                                        thread float& Y,
                                                        thread float& Z,
                                                        thread float& yLum,
                                                        thread float& peakLamNm)
{
    X = 0.0;
    Y = 0.0;
    Z = 0.0;
    yLum = 0.0;
    peakLamNm = 380.0;
    float peakIlam = 0.0;

    float3 iNuClamped = max(iNuVisObs, float3(0.0));
    if (dot(iNuClamped, float3(1.0)) <= 1e-30) {
        return;
    }

    // CIE-fit spectral anchors, not display RGB primaries. A grid search over
    // 2500K-50000K blackbodies reduced RMS xy chromaticity error by ~7x versus
    // the old 650/550/450nm anchors under this same CIE approximation.
    const float3 lamNm3 = float3(650.0, 520.0, 425.0);
    const float3 lamM3 = lamNm3 * 1e-9;
    float3 iLam3 = iNuClamped * P.c / max(lamM3 * lamM3, float3(1e-30));

    float xR = log(lamNm3.x);
    float xG = log(lamNm3.y);
    float xB = log(lamNm3.z);
    float yR = log(max(iLam3.x, 1e-38));
    float yG = log(max(iLam3.y, 1e-38));
    float yB = log(max(iLam3.z, 1e-38));
    float slopeBG = (yG - yB) / max(xG - xB, 1e-12);
    float slopeGR = (yR - yG) / max(xR - xG, 1e-12);

    uint n = clamp(P.visibleSamples, 8u, 128u);
    float lamMin = 380.0;
    float lamMax = 780.0;
    float dLamNm = (n > 1u) ? ((lamMax - lamMin) / float(n - 1u)) : 0.0;
    float dLamM = dLamNm * 1e-9;
    for (uint i = 0u; i < 128u; ++i) {
        if (i >= n) break;
        float lamNm = lamMin + dLamNm * float(i);
        float xLam = log(max(lamNm, 1e-9));
        float logILam = (lamNm <= lamNm3.y)
            ? (yB + slopeBG * (xLam - xB))
            : (yG + slopeGR * (xLam - xG));
        float iLamObs = exp(clamp(logILam, -90.0, 90.0)) * colorDilution;

        float xBar, yBar, zBar;
        comp_cie_xyz_bar(lamNm, xBar, yBar, zBar);
        X += iLamObs * xBar * dLamM;
        Y += iLamObs * yBar * dLamM;
        Z += iLamObs * zBar * dLamM;
        yLum += iLamObs * dLamM;
        if (iLamObs > peakIlam) {
            peakIlam = iLamObs;
            peakLamNm = lamNm;
        }
    }
}


static inline float comp_synthetic_noise(float3 v_disk, constant Params& P) {
    float2 vxy = v_disk.xy;
    float speed = length(vxy);
    float r_emit = (P.G * P.M) / max(speed * speed, 1e-30);
    float u = clamp((r_emit - P.rs) / max(P.re - P.rs, 1e-12), 0.0, 1.0);
    float phi = atan2(-vxy.x, vxy.y);
    float theta = phi + 1.9 * log(max(r_emit / max(P.rs, 1e-6), 1.0));
    float cloud = 0.65 * sin(18.0 * u + 3.0 * cos(theta)) + 0.35 * cos(11.0 * theta);
    return clamp(cloud, -1.0, 1.0);
}

static inline float comp_cloud_raw(const CollisionInfo rec, constant Params& P, constant ComposeParams& C) {
    float n = rec.noise;
    // FC0 surface tracing owns rec.noise at the refined emission event. A zero
    // is a valid source value; rebuilding it from v_disk would couple local
    // structure to the record g/observer transfer lanes.
    if (FC_PHYSICS_MODE != 0u && abs(n) < 1e-6 && C.spectralEncoding == 0u) {
        n = comp_synthetic_noise(rec.v_disk.xyz, P);
    }
    n = clamp(n, -1.0, 1.0);
    float raw = (n < -1e-6) ? clamp(0.5 + 0.5 * n, 0.0, 1.0) : clamp(n, 0.0, 1.0);
    if (P.diskNoiseModel == 1u) {
        // Keep perlin disk soft by compressing cloud contrast before histogram normalization.
        raw = 0.5 + (raw - 0.5) * 0.46;
        raw = smoothstep(0.10, 0.90, raw);
        raw = 0.5 + (raw - 0.5) * 0.55;
    }
    return raw;
}

static inline float comp_cloud_norm_from_raw(float cloudRaw, constant ComposeParams& C) {
    float cloud = clamp((cloudRaw - C.cloudQ10) * C.cloudInvSpan, 0.0, 1.0);
    return 0.18 + 0.82 * cloud;
}

static inline float3 comp_apply_cloud_to_rgb(float3 rgb, float cloudNorm) {
    float core = precise::pow(cloudNorm, 1.15);
    float clump = precise::pow(core, 2.2);
    float vvoid = precise::pow(1.0 - cloudNorm, 1.8);
    float density = 0.62 + 1.28 * core;
    rgb *= density;
    rgb *= (1.0 + 0.34 * clump);
    rgb *= (1.0 - 0.14 * vvoid);
    rgb.x *= (1.0 + 0.12 * clump);
    rgb.z *= (1.0 - 0.08 * clump);
    return rgb;
}

static inline float comp_hash13(float3 p) {
    float h = sin(dot(p, float3(12.9898, 78.233, 37.719)));
    return fract(h * 43758.5453);
}

static inline float comp_limb_factor(float mu, constant Params& P) {
    float m = clamp(mu, 0.0, 1.0);
    if (FC_PHYSICS_MODE == 2u) {
        // Scattering-dominated atmosphere (Chandrasekhar H-function linearized form).
        return (3.0 / 7.0) * (1.0 + 2.0 * m);
    }
    // Flux-normalized linear limb darkening.  Since T_eff is defined by the
    // one-face bolometric flux F=sigma*T_eff^4, the angular law must satisfy
    // 2*integral_0^1 mu*L(mu)dmu=1.  The former 0.4+0.6*mu shape had the same
    // relative angular form but integrated to 0.8, silently losing 20%.
    return 0.5 + 0.75 * m;
}

// Grey-Eddington monochromatic limb law v1
// (docs/realism/thin_limb_grey_eddington_mono_v1.md).  Emergent intensity of
// a grey atmosphere T^4(tau) = 3/4 T_eff^4 (tau + 2/3), per wavelength:
//   I_lambda(mu) = int_0^inf B_lambda(T(mu x)) e^{-x} dx
// on 6-node Gauss-Laguerre.  T scales homogeneously, so tScale is the
// observed (g f_col T_eff) temperature.  Bolometrically sum_i w_i s_i^4 =
// 0.5 + 0.75 mu exactly (T^4 is linear in x), i.e. comp_limb_factor.
constant float kThinLimbGLX[6] = {
    0.22284660417926068f, 1.1889321016726230f, 2.9927363260593141f,
    5.7751435691045105f, 9.8374674183825899f, 15.982873980601702f };
constant float kThinLimbGLW[6] = {
    0.45896467394996360f, 0.41700083077212099f, 0.11337338207404498f,
    0.010399197453149075f, 2.6101720281493206e-4f, 8.9854790642962124e-7f };

// Depth-to-temperature scale s_i = (3/4 (mu x_i + 2/3))^{1/4} at each node.
static inline void comp_thin_limb_grey_scales_v1(float mu, thread float* s) {
    float m = clamp(mu, 0.0, 1.0);
    for (uint i = 0u; i < 6u; ++i) {
        s[i] = precise::sqrt(precise::sqrt(0.75 * (m * kThinLimbGLX[i] + (2.0 / 3.0))));
    }
}

// sum_i w_i B_lambda(tScale s_i): monochromatic emergent intensity, in the
// same units as comp_planck_lambda.
static inline float comp_thin_limb_grey_planck_lambda_v1(float lamM, float tScale,
                                                          thread const float* s) {
    float b = 0.0;
    for (uint i = 0u; i < 6u; ++i) {
        b += kThinLimbGLW[i] * comp_planck_lambda(lamM, tScale * s[i]);
    }
#if defined(BH_THIN_LIMB_MUTATE_BOLOMETRIC) && (BH_THIN_LIMB_MUTATE_BOLOMETRIC)
    // Validation mutation: the bolometric law per wavelength (must fail L1).
    b = 0.0;
    for (uint i = 0u; i < 6u; ++i) {
        b += kThinLimbGLW[i] * s[i] * s[i] * s[i] * s[i];
    }
    b *= comp_planck_lambda(lamM, tScale);
#endif
    return b;
}

#if defined(BH_ENABLE_THIN_LIMB_PROBE) && (BH_ENABLE_THIN_LIMB_PROBE)
// Validation-only probe (gates L1/L2): I_lambda(mu), B_lambda(T) and
// sum_i w_i s_i^4 for (lambda, T, mu) rows.  Isolated from PackedParams.
struct ThinLimbProbeInputV1 {
    uint4 header;    // row id, 0, 0, 0
    float4 row;      // lambda (nm), T (K), mu, 0
};

struct ThinLimbProbeOutputV1 {
    uint4 header;    // marker "TLMB", row id, 0, 0
    float4 value;    // I_lambda, B_lambda(T), sum w s^4, 0.5 + 0.75 mu
};

kernel void thinLimbGreyEddingtonProbeV1(
    device const ThinLimbProbeInputV1* inputs [[buffer(0)]],
    device ThinLimbProbeOutputV1* outputs [[buffer(1)]],
    constant uint& rowCount [[buffer(2)]],
    uint gid [[thread_position_in_grid]]) {
    if (gid >= rowCount) return;
    ThinLimbProbeInputV1 input = inputs[gid];
    float lamM = input.row.x * 1e-9;
    float T = input.row.y;
    float mu = input.row.z;
    float s[6];
    comp_thin_limb_grey_scales_v1(mu, s);
    float bol = 0.0;
    for (uint i = 0u; i < 6u; ++i) {
        float s2 = s[i] * s[i];
        bol += kThinLimbGLW[i] * s2 * s2;
    }
    ThinLimbProbeOutputV1 o;
    o.header = uint4(0x544C4D42u, input.header.x, 0u, 0u);
    o.value = float4(comp_thin_limb_grey_planck_lambda_v1(lamM, T, s),
                     comp_planck_lambda(lamM, T), bol,
                     0.5 + 0.75 * clamp(mu, 0.0, 1.0));
    outputs[gid] = o;
}
#endif
#endif
