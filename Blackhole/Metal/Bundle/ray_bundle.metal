#if defined(BH_INCLUDE_VOLUME_RT_BUNDLE) && (BH_INCLUDE_VOLUME_RT_BUNDLE)
static inline bool ray_bundle_can_use_emit_pos(constant Params& P) {
    bool grmhdRawDebug = grmhd_raw_debug_enabled(P);
    bool grmhdPolDebug = grmhd_pol_debug_enabled(P);
    bool grmhdVisibleVolumetric = (FC_PHYSICS_MODE == 3u &&
                                   visible_mode_enabled_fc() &&
                                   P.visiblePhotosphereRhoThreshold <= 0.0);
    return !(grmhdRawDebug || grmhdPolDebug || grmhdVisibleVolumetric);
}

static inline float3 ray_bundle_view_dir(constant Params& P, float x, float y) {
    // Same observer->scene n_LOS convention as trace_single_ray. The shared
    // metric initializers construct q=-k, including all canonical signs.
    return normalize(x * P.planeX + y * P.planeY - P.d * P.z);
}

static inline float ray_bundle_apply_magnification_controls(constant Params& P,
                                                            float magnification) {
    if (!(magnification > 0.0) || !isfinite(magnification)) return 1.0;
    float clampStops = max(P.rayBundleFootprintClamp, 0.0);
    if (clampStops > 0.0) {
        float logMag = clamp(log2(max(magnification, 1e-20)), -clampStops, clampStops);
        magnification = exp2(logMag);
    }

    float strength = max(P.rayBundleJacobianStrength, 0.0);
    if (strength <= 0.0) return 1.0;
    float weight = pow(max(magnification, 1e-20), strength);
    if (!isfinite(weight)) return 1.0;
    return clamp(weight, 1e-4, 1e4);
}

static inline float ray_bundle_weight_from_hits(constant Params& P,
                                                float3 hitCenter,
                                                float3 hitDx,
                                                float3 hitDy,
                                                float diffOffset) {
    float3 eX = hitDx - hitCenter;
    float3 eY = hitDy - hitCenter;
    float footprintArea = length(cross(eX, eY));
    if (!(footprintArea > 1e-30) || !isfinite(footprintArea)) return 1.0;

    float rEmit = max(length(float2(hitCenter.x, hitCenter.y)), max(P.rs, 1e-6));
    float ang = max(abs(diffOffset) / max(P.d, 1e-6), 1e-8);
    float referenceArea = max((rEmit * ang) * (rEmit * ang), 1e-24);
    float magnification = footprintArea / referenceArea;
    return ray_bundle_apply_magnification_controls(P, magnification);
}

static inline bool ray_bundle_schwarzschild_first_hit(constant Params& P,
                                                      float x,
                                                      float y,
                                                      thread float3& hitPos) {
    float3 basisX = normalize(P.camPos);
    float3 dir = ray_bundle_view_dir(P, x, y);
    float3 basisZ = cross(basisX, dir);
    if (dot(basisZ, basisZ) <= 1.0e-20) {
        basisZ = cross(basisX, float3(0.0, 0.0, 1.0));
        if (dot(basisZ, basisZ) <= 1.0e-20) {
            basisZ = cross(basisX, float3(0.0, 1.0, 0.0));
        }
    }
    basisZ = normalize(basisZ);
    float3 basisY = cross(basisZ, basisX);
    float3 local = float3(dot(basisX, dir), dot(basisY, dir), dot(basisZ, dir));

    SchwarzschildState state;
    float backwardQPhiOverE = 0.0;
    float affineScale = 0.0;
    float initialNull = 0.0;
    if (!schwarzschild_init_backward_hamiltonian(
            length(P.camPos), local, P, state,
            backwardQPhiOverE, affineScale, initialNull)) return false;

    float massLen = 0.5 * P.rs;
    float horizonRadiusM = 2.0 * (1.0 + P.eps);
    float escapeRadius = trace_outer_escape_radius_m(P);
    float diskEmitMin = disk_emit_min_radius_m(P);
    float hStep = max(P.h, 1.0e-6);
    float hMin = max(min(P.h * 0.00125, 6.25e-6), 1.0e-8);
    float hMax = max(P.h * 2.0, hMin);
    float tolerance = max(P.kerrTol, 1.0e-6);
    int accepted = 0;
    int guard = 0;
    bool hasPrev = false;
    float3 worldPrev = float3(0.0);

    while (accepted < P.maxSteps && guard < P.maxSteps * 12) {
        guard += 1;
        float distH = max(state.r - horizonRadiusM, 0.0);
        float nearH = clamp(distH / 0.8, 0.0, 1.0);
        float hMaxLocal = max(hMin, hMax * mix(0.08, 1.0, nearH * nearH));
        SchwarzschildState trial = state;
        float hUsed = hStep;
        float errNorm = 0.0;
        float nullResidual = 0.0;
        uint stepResult = trace_schwarzschild_adaptive_step(
            state, backwardQPhiOverE,
            hMin, hMaxLocal, tolerance,
            hStep, trial, hUsed, errNorm, nullResidual
        );
        if (stepResult == RayTerminalStatusUnset) continue;
        if (stepResult != RayTerminalStatusDiskHit) break;

        SchwarzschildState statePrev = state;
        bool crossedHorizon = trial.r <= horizonRadiusM;
        if (crossedHorizon) {
            SchwarzschildState eventState = trial;
            float eventH = hUsed;
            float eventNull = nullResidual;
            if (!trace_schwarzschild_refine_horizon_event(
                    statePrev, trial, hUsed, backwardQPhiOverE,
                    horizonRadiusM, eventState, eventH, eventNull)) break;
            trial = eventState;
            hUsed = eventH;
        }
        state = trial;
        accepted += 1;
        float3 worldNow = schwarzschild_hamiltonian_world_pos(state, basisX, basisY, P);
        if (hasPrev) {
            SchwarzschildSurfaceHitState hit = trace_refine_schwarzschild_surface_hit_state(
                worldPrev, worldNow, basisX, basisY,
                statePrev, state, hUsed, backwardQPhiOverE, affineScale,
                diskEmitMin, P
            );
            if (hit.valid) {
                hitPos = hit.hitPos;
                return true;
            }
        }
        hasPrev = true;
        worldPrev = worldNow;
        if (crossedHorizon ||
            trace_schwarzschild_outer_escape(
                state, backwardQPhiOverE, massLen, escapeRadius)) break;
    }
    return false;
}

static inline float ray_bundle_lockstep_weight_schwarzschild(constant Params& P,
                                                             float x,
                                                             float y,
                                                             float diffOffset) {
    float3 hitC, hitDx, hitDy;
    if (ray_bundle_schwarzschild_first_hit(P, x, y, hitC) &&
        ray_bundle_schwarzschild_first_hit(P, x + diffOffset, y, hitDx) &&
        ray_bundle_schwarzschild_first_hit(P, x, y + diffOffset, hitDy)) {
        return ray_bundle_weight_from_hits(P, hitC, hitDx, hitDy, diffOffset);
    }
    return 1.0;
}

static inline void ray_bundle_wrap_kerr_state(thread KerrState& s) {
    float thetaMin = 1e-4;
    if (s.theta < thetaMin) {
        s.theta = thetaMin;
        s.ptheta = abs(s.ptheta);
    } else if (s.theta > M_PI - thetaMin) {
        s.theta = M_PI - thetaMin;
        s.ptheta = -abs(s.ptheta);
    }
    s.phi = fmod(s.phi, 2.0 * M_PI);
    if (s.phi < 0.0) s.phi += 2.0 * M_PI;
}

static inline float3 ray_bundle_kerr_world_pos(thread const KerrState& s, float massLen) {
    return conv(max(s.r, 0.0) * massLen, s.theta, s.phi);
}

static inline bool ray_bundle_kerr_state_finite(thread const KerrState& s) {
    return isfinite(s.t) && isfinite(s.r) && isfinite(s.theta) && isfinite(s.phi) &&
           isfinite(s.pr) && isfinite(s.ptheta);
}

static inline float ray_bundle_kerr_state_maxabs(thread const KerrState& s) {
    float m = abs(s.t);
    m = max(m, abs(s.r));
    m = max(m, abs(s.theta));
    m = max(m, abs(s.phi));
    m = max(m, abs(s.pr));
    m = max(m, abs(s.ptheta));
    return m;
}

static inline KerrState ray_bundle_kerr_state_delta(thread const KerrState& a,
                                                    thread const KerrState& b) {
    KerrState d;
    d.t = a.t - b.t;
    d.r = a.r - b.r;
    d.theta = a.theta - b.theta;
    d.phi = a.phi - b.phi;
    d.pr = a.pr - b.pr;
    d.ptheta = a.ptheta - b.ptheta;
    return d;
}

static inline KerrDeriv ray_bundle_kerr_variational_rhs(thread const KerrState& base,
                                                        float a,
                                                        KerrRayConstants rayConstants,
                                                        thread const KerrState& dState,
                                                        KerrRayConstants dConstants) {
    // The geodesic variational equation depends only on the conserved
    // canonical q_t and q_phi. Observer contractions belong to transfer and
    // must neither perturb the RHS nor select its finite-difference epsilon.
    float constantsMagnitude = max(abs(dConstants.qT), abs(dConstants.qPhi));
    float mag = max(ray_bundle_kerr_state_maxabs(dState), constantsMagnitude);
    float eps = clamp(1e-4 / max(mag, 1e-6), 1e-6, 2e-2);

    KerrState sPlus = base;
    sPlus.t += eps * dState.t;
    sPlus.r += eps * dState.r;
    sPlus.theta += eps * dState.theta;
    sPlus.phi += eps * dState.phi;
    sPlus.pr += eps * dState.pr;
    sPlus.ptheta += eps * dState.ptheta;
    ray_bundle_wrap_kerr_state(sPlus);

    KerrState sMinus = base;
    sMinus.t -= eps * dState.t;
    sMinus.r -= eps * dState.r;
    sMinus.theta -= eps * dState.theta;
    sMinus.phi -= eps * dState.phi;
    sMinus.pr -= eps * dState.pr;
    sMinus.ptheta -= eps * dState.ptheta;
    ray_bundle_wrap_kerr_state(sMinus);

    KerrDeriv kPlus;
    KerrDeriv kMinus;
    float nr = 0.0;
    KerrRayConstants constantsPlus = rayConstants;
    KerrRayConstants constantsMinus = rayConstants;
    constantsPlus.qT += eps * dConstants.qT;
    constantsPlus.qPhi += eps * dConstants.qPhi;
    constantsMinus.qT -= eps * dConstants.qT;
    constantsMinus.qPhi -= eps * dConstants.qPhi;
    kerr_rhs_hamiltonian(sPlus, a, constantsPlus, kPlus, nr);
    kerr_rhs_hamiltonian(sMinus, a, constantsMinus, kMinus, nr);

    float inv = 1.0 / (2.0 * eps);
    KerrDeriv out;
    out.t = (kPlus.t - kMinus.t) * inv;
    out.r = (kPlus.r - kMinus.r) * inv;
    out.theta = (kPlus.theta - kMinus.theta) * inv;
    out.phi = (kPlus.phi - kMinus.phi) * inv;
    out.pr = (kPlus.pr - kMinus.pr) * inv;
    out.ptheta = (kPlus.ptheta - kMinus.ptheta) * inv;
    return out;
}

static inline void ray_bundle_kerr_variational_step(thread const KerrState& base0,
                                                    thread const KerrState& base1,
                                                    float a,
                                                    KerrRayConstants rayConstants,
                                                    float h,
                                                    thread KerrState& dState,
                                                    KerrRayConstants dConstants) {
    KerrDeriv k0 = ray_bundle_kerr_variational_rhs(base0, a, rayConstants, dState, dConstants);
    KerrState pred = kerr_state_add(dState, k0, h);
    KerrDeriv k1 = ray_bundle_kerr_variational_rhs(base1, a, rayConstants, pred, dConstants);
    dState.t += 0.5 * h * (k0.t + k1.t);
    dState.r += 0.5 * h * (k0.r + k1.r);
    dState.theta += 0.5 * h * (k0.theta + k1.theta);
    dState.phi += 0.5 * h * (k0.phi + k1.phi);
    dState.pr += 0.5 * h * (k0.pr + k1.pr);
    dState.ptheta += 0.5 * h * (k0.ptheta + k1.ptheta);
}

static inline float3 ray_bundle_kerr_world_offset(thread const KerrState& base,
                                                  thread const KerrState& dState,
                                                  float massLen) {
    float th = clamp(base.theta, 1e-5, M_PI - 1e-5);
    float ph = base.phi;
    float sth = sin(th);
    float cth = cos(th);
    float sph = sin(ph);
    float cph = cos(ph);
    float rWorld = max(base.r, 0.0) * massLen;
    float drWorld = dState.r * massLen;
    float dTh = dState.theta;
    float dPh = dState.phi;

    float3 eR = float3(sth * cph, sth * sph, cth);
    float3 eTh = float3(cth * cph, cth * sph, -sth);
    float3 ePh = float3(-sth * sph, sth * cph, 0.0);
    float3 dWorld = drWorld * eR + (rWorld * dTh) * eTh + (rWorld * dPh) * ePh;
    if (!(isfinite(dWorld.x) && isfinite(dWorld.y) && isfinite(dWorld.z))) return float3(0.0);
    return dWorld;
}

static inline float ray_bundle_lockstep_weight_kerr(constant Params& P,
                                                    ObserverStateV1 O,
                                                    float x,
                                                    float y,
                                                    float diffOffset) {
    float a = clamp(P.spin, -0.999, 0.999);
    float massLen = 0.5 * P.rs;
    float escapeRadius = trace_outer_escape_radius_m(P);
    float diskEmitMin = disk_emit_min_radius_m(P);

    float3 dirC = ray_bundle_view_dir(P, x, y);
    float3 dirDx = ray_bundle_view_dir(P, x + diffOffset, y);
    float3 dirDy = ray_bundle_view_dir(P, x, y + diffOffset);

    KerrState stateC, stateDx, stateDy;
    KerrRayConstants constantsC, constantsDx, constantsDy;
    float horizonC = 0.0, horizonDx = 0.0, horizonDy = 0.0;
    if (!kerr_init_backward_hamiltonian(P.camPos, dirC, a, P, O, stateC, constantsC, horizonC)) return 1.0;
    if (!kerr_init_backward_hamiltonian(P.camPos, dirDx, a, P, O, stateDx, constantsDx, horizonDx)) return 1.0;
    if (!kerr_init_backward_hamiltonian(P.camPos, dirDy, a, P, O, stateDy, constantsDy, horizonDy)) return 1.0;
    KerrState dX = ray_bundle_kerr_state_delta(stateDx, stateC);
    KerrState dY = ray_bundle_kerr_state_delta(stateDy, stateC);
    KerrRayConstants dConstantsX = {
        constantsDx.qT - constantsC.qT,
        constantsDx.qPhi - constantsC.qPhi,
        0.0,
        0.0
    };
    KerrRayConstants dConstantsY = {
        constantsDy.qT - constantsC.qT,
        constantsDy.qPhi - constantsC.qPhi,
        0.0,
        0.0
    };
    // Phase 1 produces d(q_t)=0 exactly and d(q_phi)=-d(Lz/E). Keeping those
    // two canonical components explicit is the bundle contract for Phase 2;
    // observer contractions are deliberately excluded from the Jacobi RHS.
    float carterQC = trace_kerr_carter_q(stateC, a, constantsC);
    if (!isfinite(carterQC)) return 1.0;

    bool hasPrev = false;
    float3 prevWC = float3(0.0);
    float3 prevWDx = float3(0.0);
    float3 prevWDy = float3(0.0);

    float hStep = max(P.h, 1e-6);
    float hMin = max(min(P.h * 0.00125, 6.25e-6), 1e-8);
    float hMax = max(P.h * 2.0, hMin);
    float tol = max(P.kerrTol, 1e-6);
    int stepMul = max(P.kerrSubsteps, 1);
    int targetSteps = min(P.maxSteps * stepMul, 40000);
    int accepted = 0;
    int guard = 0;

    while (accepted < targetSteps && guard < targetSteps * 12) {
        // A Jacobian estimate has no authority to invent a ray continuation.
        // At the certified capture boundary the physically neutral Jacobian
        // weight is returned; outside it, a rejected center trial likewise
        // returns neutral instead of accepting an over-tolerance step.
        if (trace_kerr_certified_capture_excision(
                stateC, a, constantsC, carterQC, horizonC,
                BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE, P)) break;
        guard += 1;
        float distH = max(stateC.r - horizonC, 0.0);
        float nearH = clamp(distH / 0.8, 0.0, 1.0);
        float hMaxLocal = max(hMin, hMax * mix(0.08, 1.0, nearH * nearH));
        KerrState trialC = stateC;
        float hUsed = hStep;
        float errNorm = 0.0;
        float nullResidual = 0.0;
        uint stepResult = trace_kerr_adaptive_step(
            stateC, a, constantsC, hMin, hMaxLocal, tol,
            hStep, trialC, hUsed, errNorm, nullResidual
        );
        if (stepResult == RayTerminalStatusUnset) continue;
        if (stepResult != RayTerminalStatusDiskHit) break;

        uint trialHorizonStatus = trace_kerr_horizon_boundary_status(
            trialC, a, constantsC, carterQC, horizonC, P
        );
        if (trialHorizonStatus == RayTerminalStatusInvalidState) {
            if (hUsed > hMin * 1.01) {
                hStep = max(hMin, 0.5 * hUsed);
                continue;
            }
            break;
        }

        {
            KerrState prevC = stateC;
            KerrState prevDX = dX;
            KerrState prevDY = dY;

            stateC = trialC;
            accepted += 1;

            ray_bundle_wrap_kerr_state(stateC);

            ray_bundle_kerr_variational_step(prevC, stateC, a, constantsC, hUsed, dX, dConstantsX);
            ray_bundle_kerr_variational_step(prevC, stateC, a, constantsC, hUsed, dY, dConstantsY);
            if (!ray_bundle_kerr_state_finite(dX) || !ray_bundle_kerr_state_finite(dY)) {
                break;
            }

            float3 worldC = ray_bundle_kerr_world_pos(stateC, massLen);
            float3 worldDx = worldC + ray_bundle_kerr_world_offset(stateC, dX, massLen);
            float3 worldDy = worldC + ray_bundle_kerr_world_offset(stateC, dY, massLen);

            if (hasPrev) {
                float tEnter = 0.0;
                int hitSegment = -1;

                KerrState midC;
                KerrState midDX = prevDX;
                KerrState midDY = prevDY;
                float midErr = 0.0;
                float midNull = 0.0;
                kerr_dp45_trial(prevC, 0.5 * hUsed, a, constantsC, midC, midErr, midNull);
                bool validMid = isfinite(midC.r) && isfinite(midC.theta) && isfinite(midC.phi);
                float3 worldMidC = worldC;
                float3 worldMidDx = worldDx;
                float3 worldMidDy = worldDy;
                if (validMid) {
                    ray_bundle_wrap_kerr_state(midC);
                    ray_bundle_kerr_variational_step(prevC, midC, a, constantsC, 0.5 * hUsed, midDX, dConstantsX);
                    ray_bundle_kerr_variational_step(prevC, midC, a, constantsC, 0.5 * hUsed, midDY, dConstantsY);
                    worldMidC = ray_bundle_kerr_world_pos(midC, massLen);
                    worldMidDx = worldMidC + ray_bundle_kerr_world_offset(midC, midDX, massLen);
                    worldMidDy = worldMidC + ray_bundle_kerr_world_offset(midC, midDY, massLen);

                    if (segment_enter_disk(prevWC, worldMidC, P, tEnter)) {
                        hitSegment = 0;
                    } else if (segment_enter_disk(worldMidC, worldC, P, tEnter)) {
                        hitSegment = 1;
                    }
                }
                if (hitSegment < 0 && segment_enter_disk(prevWC, worldC, P, tEnter)) {
                    hitSegment = 2;
                }

                if (hitSegment >= 0) {
                    float3 c0 = prevWC;
                    float3 c1 = worldC;
                    float3 dx0 = prevWDx;
                    float3 dx1 = worldDx;
                    float3 dy0 = prevWDy;
                    float3 dy1 = worldDy;
                    if (hitSegment == 0 && validMid) {
                        c1 = worldMidC;
                        dx1 = worldMidDx;
                        dy1 = worldMidDy;
                    } else if (hitSegment == 1 && validMid) {
                        c0 = worldMidC;
                        dx0 = worldMidDx;
                        dy0 = worldMidDy;
                    }
                    float3 hitC = mix(c0, c1, tEnter);
                    float dxy = length(float2(hitC.x, hitC.y));
                    if (dxy > diskEmitMin && dxy < P.re) {
                        float3 hitDx = mix(dx0, dx1, tEnter);
                        float3 hitDy = mix(dy0, dy1, tEnter);
                        return ray_bundle_weight_from_hits(P, hitC, hitDx, hitDy, diffOffset);
                    }
                }
            }

            hasPrev = true;
            prevWC = worldC;
            prevWDx = worldDx;
            prevWDy = worldDy;

            if (trace_kerr_outer_boundary_status(
                    stateC, a, constantsC, massLen, escapeRadius) !=
                RayTerminalStatusUnset) break;
            if (trace_kerr_horizon_boundary_status(
                    stateC, a, constantsC, carterQC, horizonC, P) !=
                RayTerminalStatusUnset) break;
            if (!(isfinite(stateC.r) && isfinite(stateC.theta) && isfinite(stateC.phi) && isfinite(stateC.t))) break;
        }
    }

    return 1.0;
}

static inline float ray_bundle_compute_jacobian_weight(constant Params& P,
                                                       ObserverStateV1 O,
                                                       float x,
                                                       float y,
                                                       float diffOffset,
                                                       thread const CollisionInfo& centerInfo) {
    if (P.rayBundleJacobian == 0u || centerInfo.hit == 0u) return 1.0;
    if (!ray_bundle_can_use_emit_pos(P)) return 1.0;
    // The variational shortcut below is retained only for the exact legacy
    // adapter. Explicit moving/circular observer modes already trace their
    // physical center/differential rays; if those hits are unavailable, a
    // neutral weight is safer than applying the legacy frame's Jacobian.
    if ((O.header.w & ObserverFlagLegacyDefault) == 0u) return 1.0;
    // Match trace_single_ray's exact Kerr a=0 specialization.  The two metrics
    // are identical in this limit and the Schwarzschild chart is regular for a
    // camera on the rotation axis.
    if (metric_uses_schwarzschild_chart(P)) {
        return ray_bundle_lockstep_weight_schwarzschild(P, x, y, diffOffset);
    }
    return ray_bundle_lockstep_weight_kerr(P, O, x, y, diffOffset);
}

static inline bool ray_bundle_emit_pos_from_collision(constant Params& P,
                                                      thread const CollisionInfo& rec,
                                                      thread float3& emitPos) {
    bool useVolumetricEmitPos = (FC_PHYSICS_MODE == 3u &&
                                 FC_VISIBLE_MODE != 0u &&
                                 P.visiblePhotosphereRhoThreshold <= 0.0 &&
                                 P.rayBundleJacobian != 0u);
    if (rec.hit == 0u || !(ray_bundle_can_use_emit_pos(P) || useVolumetricEmitPos)) return false;
    if (useVolumetricEmitPos) {
        float rEmitStored = max(rec.v_disk.y, 0.0);
        float phiEmitStored = rec.direct_world.w;
        emitPos = float3(rEmitStored * cos(phiEmitStored),
                         rEmitStored * sin(phiEmitStored),
                         rec.ct);
        float rEmit = length(emitPos.xy);
        if (!(rEmit > 0.0) || !isfinite(rEmit) ||
            !isfinite(emitPos.x) || !isfinite(emitPos.y) || !isfinite(emitPos.z)) {
            return false;
        }
        return true;
    }
    float rEmit = rec.emit_r_norm * P.rs;
    float phiEmit = rec.emit_phi;
    float zEmit = rec.emit_z_norm * P.rs;
    if (!(rEmit > 0.0) || !isfinite(rEmit) || !isfinite(phiEmit) || !isfinite(zEmit)) return false;
    emitPos = float3(rEmit * cos(phiEmit), rEmit * sin(phiEmit), zEmit);
    if (!(isfinite(emitPos.x) && isfinite(emitPos.y) && isfinite(emitPos.z))) return false;
    return true;
}

static inline bool ray_bundle_compute_emitpos_bundle_weight(constant Params& P,
                                                            thread const CollisionInfo sampleInfos[4],
                                                            thread const uint sampleHits[4],
                                                            thread float& outWeight) {
    bool useVolumetricEmitPos = (FC_PHYSICS_MODE == 3u &&
                                 FC_VISIBLE_MODE != 0u &&
                                 P.visiblePhotosphereRhoThreshold <= 0.0 &&
                                 P.rayBundleJacobian != 0u);
    if (P.rayBundleJacobian == 0u || !(ray_bundle_can_use_emit_pos(P) || useVolumetricEmitPos)) return false;
    float3 emitPos[4];
    for (uint i = 0u; i < 4u; ++i) {
        if (sampleHits[i] == 0u) return false;
        if (!ray_bundle_emit_pos_from_collision(P, sampleInfos[i], emitPos[i])) return false;
    }

    // The 4 bundle rays already sample the actual emissive surface. Use that quadrilateral
    // directly instead of re-estimating a separate thin-disk crossing Jacobian.
    float3 eX = 0.5 * ((emitPos[1] - emitPos[0]) + (emitPos[3] - emitPos[2]));
    float3 eY = 0.5 * ((emitPos[2] - emitPos[0]) + (emitPos[3] - emitPos[1]));
    float footprintArea = length(cross(eX, eY));
    if (!(footprintArea > 1e-30) || !isfinite(footprintArea)) return false;

    float rMean = 0.25 * (
        length(emitPos[0].xy) +
        length(emitPos[1].xy) +
        length(emitPos[2].xy) +
        length(emitPos[3].xy)
    );
    float bundleSpan = 0.5;
    float ang = max(bundleSpan / max(P.d, 1e-6), 1e-8);
    float referenceArea = max((rMean * ang) * (rMean * ang), 1e-24);
    float magnification = footprintArea / referenceArea;
    outWeight = ray_bundle_apply_magnification_controls(P, magnification);
    return isfinite(outWeight) && (outWeight > 0.0);
}

static inline bool ray_bundle_compute_center_diff_weight(constant Params& P,
                                                         thread const CollisionInfo& centerInfo,
                                                         thread const CollisionInfo& dxInfo,
                                                         thread const CollisionInfo& dyInfo,
                                                         float diffSpan,
                                                         thread float& outWeight) {
    if (P.rayBundleJacobian == 0u) return false;
    float3 emitCenter, emitDx, emitDy;
    if (!ray_bundle_emit_pos_from_collision(P, centerInfo, emitCenter)) return false;
    if (!ray_bundle_emit_pos_from_collision(P, dxInfo, emitDx)) return false;
    if (!ray_bundle_emit_pos_from_collision(P, dyInfo, emitDy)) return false;

    float3 eX = emitDx - emitCenter;
    float3 eY = emitDy - emitCenter;
    float footprintArea = length(cross(eX, eY));
    if (!(footprintArea > 1e-30) || !isfinite(footprintArea)) return false;

    float rMean = max(length(emitCenter.xy), 1e-6);
    float ang = max(diffSpan / max(P.d, 1e-6), 1e-8);
    float referenceArea = max((rMean * ang) * (rMean * ang), 1e-24);
    float magnification = footprintArea / referenceArea;
    outWeight = ray_bundle_apply_magnification_controls(P, magnification);
    return isfinite(outWeight) && (outWeight > 0.0);
}

#endif
