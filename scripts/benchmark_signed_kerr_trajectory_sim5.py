#!/usr/bin/env python3
"""GPU/independent-code gate for signed-E Kerr trajectories in an ergoregion.

The project half is an opt-in Metal kernel generated under ``/private/tmp``.
It textually includes the current production translation unit and calls the
production observer-normalized launch, DP5(4) adaptive controller, Carter/null
diagnostics, and vacuum terminal helpers.  It is never added to the renderer.

The independent half is pinned SIM5's connection-based ``raytrace`` routine.
Both sides start from the same packed finite-radius ZAMO tetrad.  The scored
corpus contains positive, near-zero-positive, and negative conserved q_t.  An
exact q_t=0 ray is deliberately *not* sent to SIM5: the pinned integrator's
energy-error controller uses a relative error with q_t in the denominator.
That unsupported domain is declared before execution and remains visible in
the report.

This is a scoped regression gate, not scientific promotion.  It compares
three refinements, fixed-affine checkpoints, common safe Boyer-Lindquist
terminal surfaces, invariant histories, and the production vacuum terminal
class.  It does not validate horizon-penetrating coordinates, disk events,
radiative transfer, or exact-zero-E external propagation.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import argparse
import copy
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence


sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_signed_trajectory_frontier_sim5")
DEFAULT_SIM5 = Path("/private/tmp/sim5-blackhole-benchmark-clean")
DEFAULT_RENDERER = Path(
    "/private/tmp/BlackholeDD_endpoint_step_fix_v5/"
    "Build/Products/Release/Blackhole"
)
STAGE0_SCRIPT = ROOT / "scripts/validate_signed_kerr_ray_constants_reference.py"
SIM5_BENCHMARK = ROOT / "scripts/benchmark_geodesic_trajectory_sim5.py"
INTEGRAL_METAL = ROOT / "Blackhole/integral.metal"
GR_MATH = ROOT / "Blackhole/Metal/gr_math.metal"
VOLUME_RT = ROOT / "Blackhole/Metal/volume_rt.metal"
PAIR_INPUTS = ROOT / "scripts/renderer_product_pair_inputs.xcfilelist"

EXPECTED_SIM5_COMMIT = "0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3"
EXPECTED_SIM5_RAYTRACE_SHA256 = (
    "d37b54ffe789d89af492c98cdfd264a0c284e0cb7c2a6fe902ef14cf99a28c45"
)
EXPECTED_SIM5_KERR_SHA256 = (
    "fd2d52fb5e6807ea68dc80ab95e70f285ade151587600a045d65dc6df63a566d"
)

KERNEL = "traceSignedKerrTrajectoryFrontierV1"
INPUT_VERSION = 1
INPUT_SIZE = 192
OUTPUT_VERSION = 1
OUTPUT_SIZE = 160
STEP_VERSION = 1
STEP_SIZE = 64
TRACE_CAPACITY = 8192

MODE_CHECKPOINT = 0
MODE_COMMON_TERMINAL = 1
MODE_PRODUCTION_TERMINAL = 2
STATUS_CHECKPOINT = 7

RAY_TERMINAL_HORIZON = 2
RAY_TERMINAL_ESCAPE = 3
RAY_TERMINAL_INVALID = 4
RAY_TERMINAL_STEP_LIMIT = 5
RAY_TERMINAL_ADAPTIVE_REJECT = 6

SPIN = 0.99
EVENT_R = 1.5
EVENT_THETA = 0.5 * math.pi
EVENT_PHI = 0.0
N_THETA = 0.17
ZERO_NPHI = 0.3633995440973169

# Frozen corpus.  q_t is normalized by q.u_observer=1.  ``near_zero`` is
# intentionally finite because pinned SIM5 cannot score exact q_t=0.
CASE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "positive_qt",
        "nPhi": -0.45,
        "checkpointAffines": (2.0, 6.0, 10.0),
        "expectedTerminal": RAY_TERMINAL_ESCAPE,
        "domain": "positive-infinity-energy",
    },
    {
        "name": "near_zero_positive_qt",
        "nPhi": ZERO_NPHI - 0.005,
        "checkpointAffines": (2.0, 5.0, 8.0),
        "expectedTerminal": RAY_TERMINAL_HORIZON,
        "domain": "0 < q_t/(q.u_obs) <= 5e-3",
    },
    {
        "name": "negative_qt",
        "nPhi": 0.72,
        "checkpointAffines": (0.5, 1.25, 2.0),
        "expectedTerminal": RAY_TERMINAL_HORIZON,
        "domain": "negative-infinity-energy-inside-ergoregion",
    },
)

# Project and SIM5 refinement controls are independently tightened.  SIM5's
# maximum step is only a ceiling; its own curvature/error controller remains
# authoritative.
LEVELS: tuple[dict[str, float | str], ...] = (
    {"name": "coarse", "metalH": 0.04, "metalTol": 1.0e-4,
     "sim5MaxStep": 0.04, "sim5Precision": 4.0e-2},
    {"name": "medium", "metalH": 0.02, "metalTol": 2.5e-5,
     "sim5MaxStep": 0.02, "sim5Precision": 1.0e-2},
    {"name": "fine", "metalH": 0.01, "metalTol": 6.25e-6,
     "sim5MaxStep": 0.01, "sim5Precision": 2.5e-3},
)

MAX_STEPS = 12000
MAX_AFFINE = 80.0
COMMON_HORIZON_MARGIN_M = 0.05
COMMON_OUTER_RADIUS_M = 6.0

# Declared before external execution.  These are binary32-vs-binary64 chart
# comparison caps, not physical error estimates at the mathematical horizon.
TOLERANCES = {
    "launchScaled": 8.0e-5,
    "checkpointRAbs": 7.5e-3,
    "checkpointThetaAbs": 5.0e-3,
    "checkpointPhiWrappedAbs": 2.0e-2,
    "checkpointTScaled": 2.0e-2,
    "checkpointPrScaled": 3.0e-2,
    "checkpointPthetaScaled": 1.0e-2,
    "terminalAffineAbs": 2.0e-1,
    "terminalThetaAbs": 1.5e-2,
    "terminalPhiWrappedAbs": 7.5e-2,
    "metalMaxScaledNull": 1.5e-3,
    "metalMaxCarterAbsDrift": 3.0e-3,
    "sim5MaxScaledNull": 3.0e-4,
    "sim5MaxCarterAbsDrift": 3.0e-3,
    # These external-integrator diagnostics are regression hygiene, not a
    # formal global-error estimate.  The absolute energy cap remains regular
    # for the finite near-zero-q_t row; the reported-error cap is deliberately
    # a full decade above the historically observed ~1e-4 controller value.
    "sim5MaxEnergyAbsDrift": 1.0e-4,
    "sim5MaxReportedError": 1.0e-3,
    "strictRefinementMaxRatio": 0.8,
    "refinementFloor": 7.5e-4,
}

INPUT = struct.Struct("<8I36f4I")
OUTPUT = struct.Struct("<4I4f4f4f4f4f4f4f4I4f")
STEP = struct.Struct("<4I12f")


METAL_PROBE = r'''

constant uint SignedTrajectoryInputV1Version = 1u;
constant uint SignedTrajectoryInputV1ByteSize = 192u;
constant uint SignedTrajectoryOutputV1Version = 1u;
constant uint SignedTrajectoryOutputV1ByteSize = 160u;
constant uint SignedTrajectoryStepV1Version = 1u;
constant uint SignedTrajectoryStepV1ByteSize = 64u;
constant uint SignedTrajectoryStatusCheckpoint = 7u;

struct SignedTrajectoryInputV1 {
    uint4 header;             // version, bytes, row id, valid=1
    ObserverStateV1 observer; // exact packed production observer ABI
    float4 localAndH;         // n_right, n_up, n_back, initial h/M
    float4 controls;          // tolerance, target/max affine, common inner/outer r/M
    uint4 limits;             // max steps, mode, trace capacity, reserved=0
};

struct SignedTrajectoryOutputV1 {
    uint4 header;        // version, bytes, row id, terminal/checkpoint status
    float4 constants;    // q_t, q_phi, q.u_obs, Carter Q0
    float4 initial0;     // t, r, theta, phi
    float4 initial1;     // p_r, p_theta, initial scaled null, qObs/qZAMO
    float4 final0;       // t, r, theta, phi
    float4 final1;       // p_r, p_theta, final scaled null, final Carter Q
    float4 invariants;   // max scaled null, max |dQ|, max embedded error, last raw 2H
    float4 integration;  // affine, last h, h_min, h_max
    uint4 counts;        // accepted, rejected, guard, trace rows written
    float4 terminal;     // common status, production status, q^r final, trace truncated
};

struct SignedTrajectoryStepV1 {
    uint4 header;       // version, row id, accepted ordinal, status-after-step
    float4 coordinate; // affine, r, theta, phi
    float4 canonical;  // t, p_r, p_theta, h_used
    float4 invariants; // scaled null, Carter Q, |dQ|, embedded error
};

static inline KerrState signed_trajectory_lerp_state(
    thread const KerrState& left,
    thread const KerrState& right,
    float fraction)
{
    float f = clamp(fraction, 0.0, 1.0);
    KerrState out;
    out.t = mix(left.t, right.t, f);
    out.r = mix(left.r, right.r, f);
    out.theta = mix(left.theta, right.theta, f);
    out.phi = left.phi + f * (right.phi - left.phi);
    out.pr = mix(left.pr, right.pr, f);
    out.ptheta = mix(left.ptheta, right.ptheta, f);
    return out;
}

kernel void traceSignedKerrTrajectoryFrontierV1(
    constant Params& P [[buffer(0)]],
    device const SignedTrajectoryInputV1* inputs [[buffer(1)]],
    device SignedTrajectoryOutputV1* outputs [[buffer(2)]],
    device SignedTrajectoryStepV1* stepOutputs [[buffer(3)]],
    uint gid [[thread_position_in_grid]])
{
    SignedTrajectoryInputV1 input = inputs[gid];
    SignedTrajectoryOutputV1 value;
    value.header = uint4(SignedTrajectoryOutputV1Version,
                         SignedTrajectoryOutputV1ByteSize,
                         input.header.z, RayTerminalStatusInvalidState);
    value.constants = float4(0.0);
    value.initial0 = float4(0.0);
    value.initial1 = float4(0.0);
    value.final0 = float4(0.0);
    value.final1 = float4(0.0);
    value.invariants = float4(0.0);
    value.integration = float4(0.0);
    value.counts = uint4(0u);
    value.terminal = float4(0.0);

    ObserverStateV1 O = input.observer;
    uint mode = input.limits.y;
    uint traceCapacity = input.limits.z;
    if (input.header.x != SignedTrajectoryInputV1Version ||
        input.header.y != SignedTrajectoryInputV1ByteSize ||
        input.header.w != 1u || input.limits.x == 0u ||
        input.limits.w != 0u || traceCapacity == 0u ||
        !observer_state_v1_valid(O) ||
        (O.header.w & ObserverFlagExactAxisLimit) != 0u ||
        !all(isfinite(input.localAndH)) ||
        !all(isfinite(input.controls)) ||
        !(input.localAndH.w > 0.0) || !(input.controls.x > 0.0) ||
        !(input.controls.y > 0.0) ||
        !(input.controls.z > 1.0) ||
        !(input.controls.w > input.controls.z) || mode > 2u) {
        outputs[gid] = value;
        return;
    }

    float3 local = input.localAndH.xyz;
    float localNorm = length(local);
    if (!(localNorm > 1.0e-8)) {
        outputs[gid] = value;
        return;
    }
    float3 nLocal = local / localNorm;
    float4 q = -O.uBL + nLocal.x * O.eRightBL +
               nLocal.y * O.eUpBL + nLocal.z * O.eBackBL;
    float a = O.scales.y;
    KerrState state;
    KerrRayConstants rayConstants;
    if (!kerr_init_observer_normalized_canonical(
            q, a, O.eventBL.y, O.eventBL.z, O.eventBL.w,
            O, state, rayConstants)) {
        outputs[gid] = value;
        return;
    }

    float horizon = 1.0 + sqrt(max(0.0, 1.0 - a * a));
    float q0 = trace_kerr_carter_q(state, a, rayConstants);
    float initialNull = trace_kerr_scaled_null_residual(state, a, rayConstants);
    if (!isfinite(q0) || !isfinite(initialNull)) {
        outputs[gid] = value;
        return;
    }
    value.constants = float4(rayConstants.qT, rayConstants.qPhi,
                             rayConstants.qObs, q0);
    value.initial0 = float4(state.t, state.r, state.theta, state.phi);
    value.initial1 = float4(state.pr, state.ptheta, initialNull,
                            rayConstants.qObsOverZamo);

    float hStep = input.localAndH.w;
    float hMin = max(min(hStep * 0.00125, 6.25e-6), 1.0e-8);
    float hMax = max(hStep * 2.0, hMin);
    float tolerance = max(input.controls.x, 1.0e-6);
    float targetAffine = input.controls.y;
    float commonInner = input.controls.z;
    float commonOuter = input.controls.w;
    int targetSteps = min(int(input.limits.x), 40000);
    int accepted = 0;
    int rejected = 0;
    int guard = 0;
    uint traceWritten = 0u;
    bool traceTruncated = false;
    float affine = 0.0;
    float lastH = 0.0;
    float lastRawNull = 0.0;
    float maxNull = initialNull;
    float maxQDrift = 0.0;
    float maxEmbedded = 0.0;
    uint terminal = RayTerminalStatusStepLimit;
    uint commonStatus = RayTerminalStatusUnset;
    uint productionStatus = RayTerminalStatusUnset;

    while (accepted < targetSteps && guard < targetSteps * 12 &&
           affine < targetAffine) {
        if (mode == 2u && trace_kerr_certified_capture_excision(
                state, a, rayConstants, q0, horizon,
                BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE, P)) {
            terminal = RayTerminalStatusHorizonCapture;
            productionStatus = terminal;
            break;
        }
        guard += 1;
        float distH = max(state.r - horizon, 0.0);
        float nearH = clamp(distH / 0.8, 0.0, 1.0);
        float hMaxLocal = max(hMin, hMax * mix(0.08, 1.0, nearH * nearH));
        if (mode == 0u) {
            float remaining = targetAffine - affine;
            if (!(remaining > 0.0)) {
                terminal = SignedTrajectoryStatusCheckpoint;
                break;
            }
            hMaxLocal = max(hMin, min(hMaxLocal, remaining));
            hStep = min(hStep, remaining);
        }

        KerrState trial = state;
        float hUsed = hStep;
        float errNorm = 0.0;
        float rawNull = 0.0;
        uint stepResult = trace_kerr_adaptive_step(
            state, a, rayConstants, hMin, hMaxLocal, tolerance,
            hStep, trial, hUsed, errNorm, rawNull
        );
        lastH = hUsed;
        lastRawNull = rawNull;
        if (isfinite(errNorm)) maxEmbedded = max(maxEmbedded, errNorm);
        if (stepResult == RayTerminalStatusUnset) {
            rejected += 1;
            continue;
        }
        if (stepResult != RayTerminalStatusDiskHit) {
            if (stepResult == RayTerminalStatusAdaptiveRejectLimit) rejected += 1;
            terminal = stepResult;
            break;
        }

        uint trialHorizonStatus = RayTerminalStatusUnset;
        if (mode == 2u) {
            trialHorizonStatus = trace_kerr_horizon_boundary_status(
                trial, a, rayConstants, q0, horizon, P
            );
            if (trialHorizonStatus == RayTerminalStatusInvalidState) {
                if (hUsed > hMin * 1.01) {
                    rejected += 1;
                    hStep = max(hMin, 0.5 * hUsed);
                    continue;
                }
                terminal = RayTerminalStatusInvalidState;
                productionStatus = terminal;
                break;
            }
        }

        KerrState previous = state;
        float previousAffine = affine;
        state = trial;
        affine += hUsed;
        accepted += 1;

        if (mode == 0u && affine >= targetAffine) {
            float fraction = (targetAffine - previousAffine) /
                             max(affine - previousAffine, 1.0e-30);
            state = signed_trajectory_lerp_state(previous, state, fraction);
            affine = targetAffine;
            terminal = SignedTrajectoryStatusCheckpoint;
        } else if (mode == 1u) {
            if (previous.r > commonInner && state.r <= commonInner) {
                float fraction = (commonInner - previous.r) /
                                 (state.r - previous.r);
                state = signed_trajectory_lerp_state(previous, state, fraction);
                affine = previousAffine + fraction * hUsed;
                terminal = RayTerminalStatusHorizonCapture;
                commonStatus = terminal;
            } else {
                KerrInvMetric invNow = kerr_inv_metric(state.r, state.theta, a);
                float qRadial = invNow.grr * state.pr;
                if (previous.r < commonOuter && state.r >= commonOuter &&
                    isfinite(qRadial) && qRadial > 0.0) {
                    float fraction = (commonOuter - previous.r) /
                                     (state.r - previous.r);
                    state = signed_trajectory_lerp_state(previous, state, fraction);
                    affine = previousAffine + fraction * hUsed;
                    terminal = (rayConstants.qT > 0.0)
                        ? RayTerminalStatusOuterEscape
                        : RayTerminalStatusInvalidState;
                    commonStatus = terminal;
                }
            }
        } else if (mode == 2u) {
            if (trialHorizonStatus == RayTerminalStatusHorizonCapture) {
                terminal = trialHorizonStatus;
                productionStatus = terminal;
            } else {
                uint outerStatus = trace_kerr_outer_boundary_status(
                    state, a, rayConstants, 1.0, commonOuter
                );
                if (outerStatus != RayTerminalStatusUnset) {
                    terminal = outerStatus;
                    productionStatus = terminal;
                }
            }
        }

        float scaledNull = trace_kerr_scaled_null_residual(
            state, a, rayConstants
        );
        float currentQ = trace_kerr_carter_q(state, a, rayConstants);
        maxNull = max(maxNull, scaledNull);
        maxQDrift = max(maxQDrift, abs(currentQ - q0));

        if (traceWritten < traceCapacity) {
            uint stepIndex = gid * traceCapacity + traceWritten;
            SignedTrajectoryStepV1 sample;
            sample.header = uint4(SignedTrajectoryStepV1Version,
                                  input.header.z, uint(accepted), terminal);
            sample.coordinate = float4(affine, state.r, state.theta, state.phi);
            sample.canonical = float4(state.t, state.pr, state.ptheta, hUsed);
            sample.invariants = float4(scaledNull, currentQ,
                                       abs(currentQ - q0), errNorm);
            stepOutputs[stepIndex] = sample;
            traceWritten += 1u;
        } else {
            traceTruncated = true;
        }

        if (terminal != RayTerminalStatusStepLimit) break;

        if (state.theta < 1.0e-4) {
            state.theta = 1.0e-4;
            state.ptheta = abs(state.ptheta);
        } else if (state.theta > M_PI - 1.0e-4) {
            state.theta = M_PI - 1.0e-4;
            state.ptheta = -abs(state.ptheta);
        }
        state.phi = fmod(state.phi, 2.0 * M_PI);
        if (state.phi < 0.0) state.phi += 2.0 * M_PI;
    }

    if (terminal == RayTerminalStatusStepLimit && accepted < targetSteps &&
        guard >= targetSteps * 12) {
        terminal = RayTerminalStatusAdaptiveRejectLimit;
    }
    if (mode == 2u && productionStatus == RayTerminalStatusUnset &&
        terminal != RayTerminalStatusStepLimit) productionStatus = terminal;

    float finalNull = trace_kerr_scaled_null_residual(state, a, rayConstants);
    float finalQ = trace_kerr_carter_q(state, a, rayConstants);
    KerrInvMetric finalInv = kerr_inv_metric(state.r, state.theta, a);
    float finalQRadial = finalInv.grr * state.pr;
    value.header.w = terminal;
    value.final0 = float4(state.t, state.r, state.theta, state.phi);
    value.final1 = float4(state.pr, state.ptheta, finalNull, finalQ);
    value.invariants = float4(maxNull, maxQDrift, maxEmbedded, lastRawNull);
    value.integration = float4(affine, lastH, hMin, hMax);
    value.counts = uint4(uint(max(accepted, 0)), uint(max(rejected, 0)),
                         uint(max(guard, 0)), traceWritten);
    value.terminal = float4(float(commonStatus), float(productionStatus),
                            finalQRadial, traceTruncated ? 1.0 : 0.0);
    outputs[gid] = value;
}
'''


SWIFT_RUNNER = r'''import Foundation
import Metal

func die(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(2)
}

guard CommandLine.arguments.count == 8 else {
    die("usage: runner METALLIB PARAMS INPUT OUTPUT STEPS COUNT TRACE_CAPACITY")
}
guard let count = Int(CommandLine.arguments[6]), count > 0,
      let traceCapacity = Int(CommandLine.arguments[7]), traceCapacity > 0 else {
    die("invalid count/trace capacity")
}
guard let device = MTLCreateSystemDefaultDevice() else { die("Metal unavailable") }

do {
    let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
    let values = MTLFunctionConstantValues()
    var metric: Int32 = 1
    var physics: UInt32 = 0
    var visible: UInt32 = 0
    var debugOff: UInt32 = 0
    var weight: UInt32 = 0
    var emission: UInt32 = 0
    values.setConstantValue(&metric, type: .int, index: 0)
    values.setConstantValue(&physics, type: .uint, index: 1)
    values.setConstantValue(&visible, type: .uint, index: 2)
    values.setConstantValue(&debugOff, type: .uint, index: 3)
    values.setConstantValue(&weight, type: .uint, index: 4)
    values.setConstantValue(&emission, type: .uint, index: 5)
    let function = try library.makeFunction(
        name: "traceSignedKerrTrajectoryFrontierV1", constantValues: values
    )
    let pipeline = try device.makeComputePipelineState(function: function)
    let params = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
    let inputs = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[3]))
    guard params.count == 768 else { die("PackedParams size \(params.count) != 768") }
    guard inputs.count == count * 192 else { die("input size mismatch") }
    let outputBytes = count * 160
    let stepBytes = count * traceCapacity * 64
    guard let paramsBuffer = device.makeBuffer(bytes: [UInt8](params), length: params.count),
          let inputBuffer = device.makeBuffer(bytes: [UInt8](inputs), length: inputs.count),
          let outputBuffer = device.makeBuffer(length: outputBytes, options: .storageModeShared),
          let stepBuffer = device.makeBuffer(length: stepBytes, options: .storageModeShared),
          let queue = device.makeCommandQueue(),
          let command = queue.makeCommandBuffer(),
          let encoder = command.makeComputeCommandEncoder() else {
        die("Metal allocation failed")
    }
    memset(outputBuffer.contents(), 0, outputBytes)
    memset(stepBuffer.contents(), 0, stepBytes)
    encoder.setComputePipelineState(pipeline)
    encoder.setBuffer(paramsBuffer, offset: 0, index: 0)
    encoder.setBuffer(inputBuffer, offset: 0, index: 1)
    encoder.setBuffer(outputBuffer, offset: 0, index: 2)
    encoder.setBuffer(stepBuffer, offset: 0, index: 3)
    encoder.dispatchThreads(
        MTLSize(width: count, height: 1, depth: 1),
        threadsPerThreadgroup: MTLSize(
            width: min(count, pipeline.maxTotalThreadsPerThreadgroup), height: 1, depth: 1
        )
    )
    encoder.endEncoding()
    command.commit()
    command.waitUntilCompleted()
    guard command.status == .completed else {
        die("Metal command failed: \(String(describing: command.error))")
    }
    try Data(bytes: outputBuffer.contents(), count: outputBytes).write(
        to: URL(fileURLWithPath: CommandLine.arguments[4])
    )
    try Data(bytes: stepBuffer.contents(), count: stepBytes).write(
        to: URL(fileURLWithPath: CommandLine.arguments[5])
    )
    print("device=\(device.name)")
    print("rows=\(count) traceCapacity=\(traceCapacity)")
} catch {
    die("runner failed: \(error)")
}
'''


SIM5_HARNESS = r'''
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "src/sim5lib.h"

enum { MODE_CHECKPOINT = 0, MODE_TERMINAL = 1 };
enum { STATUS_CHECKPOINT = 7, STATUS_CAPTURE = 2, STATUS_ESCAPE = 3,
       STATUS_INVALID = 4, STATUS_LIMIT = 5 };

static double theta_of(const double x[4]) {
    double mu = x[2];
    if (mu < -1.0) mu = -1.0;
    if (mu > 1.0) mu = 1.0;
    return acos(mu);
}

static int finite4(const double v[4]) {
    return isfinite(v[0]) && isfinite(v[1]) && isfinite(v[2]) && isfinite(v[3]);
}

static double wrapped_lerp(double a, double b, double f) {
    return a + f * remainder(b - a, 2.0*M_PI);
}

static void diagnostics(double a, const double x[4], const double k[4],
                        double q0, double e0,
                        double *scaled_null, double *q_now,
                        double *q_drift, double *e_drift,
                        double *pr, double *ptheta, double *q_t, double *q_phi) {
    sim5metric m;
    kerr_metric(a, x[1], x[2], &m);
    *q_t = k[0]*m.g00 + k[3]*m.g03;
    *q_phi = k[3]*m.g33 + k[0]*m.g03;
    *pr = k[1]*m.g11;
    *ptheta = k[2]*m.g22;
    *q_now = photon_carter_const((double*)k, &m);
    double terms[4] = {(*q_t)*k[0], (*pr)*k[1], (*ptheta)*k[2], (*q_phi)*k[3]};
    double raw = terms[0] + terms[1] + terms[2] + terms[3];
    double scale = 1.0;
    for (int i=0; i<4; ++i) scale += fabs(terms[i]);
    *scaled_null = fabs(raw)/scale;
    *q_drift = fabs(*q_now-q0);       /* q.u_observer normalization is one */
    *e_drift = fabs(*q_t-e0);         /* absolute: regular at small finite E */
}

int main(void) {
    int idx, mode, max_passes, emit_steps;
    double a, r, theta, phi, q0v, q1v, q2v, q3v;
    double target, max_step, precision, inner, outer;
    while (scanf("%d %d %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %d %d",
                 &idx, &mode, &a, &r, &theta, &phi,
                 &q0v, &q1v, &q2v, &q3v, &target, &max_step, &precision,
                 &inner, &outer, &max_passes, &emit_steps) == 17) {
        double x[4] = {0.0, r, cos(theta), phi};
        double k[4] = {q0v, q1v, q2v, q3v};
        double prev_x[4], prev_k[4];
        raytrace_data rtd;
        raytrace_prepare(a, x, k, precision, RTOPT_NONE, &rtd);
        double e0 = rtd.E;
        double q_initial = rtd.Q;
        double affine = 0.0, prev_affine = 0.0;
        double max_null = 0.0, max_q_drift = 0.0, max_e_drift = 0.0;
        double max_reported = 0.0;
        int status = STATUS_LIMIT;

        for (int pass=0; pass<max_passes; ++pass) {
            for (int j=0; j<4; ++j) { prev_x[j]=x[j]; prev_k[j]=k[j]; }
            prev_affine = affine;
            double step = max_step;
            raytrace(x, k, &step, &rtd);
            affine += step;
            if (!finite4(x) || !finite4(k) || !isfinite(affine)) {
                status = STATUS_INVALID;
                break;
            }
            double sn, qn, qd, ed, pr, pth, qt, qp;
            diagnostics(a, x, k, q_initial, e0, &sn, &qn, &qd, &ed,
                        &pr, &pth, &qt, &qp);
            if (!isfinite(sn) || !isfinite(qn) || !isfinite(qd) ||
                !isfinite(ed) || !isfinite((double)rtd.error)) {
                max_null = NAN;
                max_q_drift = NAN;
                max_e_drift = NAN;
                max_reported = NAN;
                status = STATUS_INVALID;
                break;
            }
            if (sn > max_null) max_null = sn;
            if (qd > max_q_drift) max_q_drift = qd;
            if (ed > max_e_drift) max_e_drift = ed;
            if (fabs((double)rtd.error) > max_reported) max_reported=fabs((double)rtd.error);
            if (emit_steps) {
                printf("S %d %d %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g\n",
                       idx, pass+1, affine, x[1], theta_of(x), x[3], sn, qd, ed,
                       step, (double)rtd.error);
            }

            double f = -1.0;
            if (mode == MODE_CHECKPOINT && affine >= target) {
                f = (target-prev_affine)/fmax(affine-prev_affine, DBL_MIN);
                status = STATUS_CHECKPOINT;
            } else if (mode == MODE_TERMINAL) {
                if (prev_x[1] > inner && x[1] <= inner) {
                    f = (inner-prev_x[1])/(x[1]-prev_x[1]);
                    status = STATUS_CAPTURE;
                } else if (prev_x[1] < outer && x[1] >= outer && k[1] > 0.0) {
                    f = (outer-prev_x[1])/(x[1]-prev_x[1]);
                    status = (e0 > 0.0) ? STATUS_ESCAPE : STATUS_INVALID;
                }
            }
            if (f >= 0.0 && f <= 1.0) {
                double event_x[4], event_k[4];
                event_x[0] = prev_x[0] + f*(x[0]-prev_x[0]);
                event_x[1] = prev_x[1] + f*(x[1]-prev_x[1]);
                double th0=theta_of(prev_x), th1=theta_of(x);
                event_x[2] = cos(th0 + f*(th1-th0));
                event_x[3] = wrapped_lerp(prev_x[3], x[3], f);
                for (int j=0; j<4; ++j) event_k[j]=prev_k[j]+f*(k[j]-prev_k[j]);
                double sn2, qn2, qd2, ed2, pr2, pth2, qt2, qp2;
                diagnostics(a, event_x, event_k, q_initial, e0,
                            &sn2, &qn2, &qd2, &ed2, &pr2, &pth2, &qt2, &qp2);
                printf("R %d %d %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %d\n",
                       idx, status, prev_affine+f*(affine-prev_affine),
                       event_x[0], event_x[1], theta_of(event_x), event_x[3],
                       pr2, pth2, qt2, qp2, sn2, qn2,
                       max_null, max_q_drift, max_e_drift, max_reported, rtd.pass);
                goto next_case;
            }
            if (affine >= target) break;
        }

        {
            double sn, qn, qd, ed, pr, pth, qt, qp;
            diagnostics(a, x, k, q_initial, e0, &sn, &qn, &qd, &ed,
                        &pr, &pth, &qt, &qp);
            printf("R %d %d %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %.17g %d\n",
                   idx, status, affine, x[0], x[1], theta_of(x), x[3],
                   pr, pth, qt, qp, sn, qn,
                   max_null, max_q_drift, max_e_drift, max_reported, rtd.pass);
        }
next_case: ;
    }
    return 0;
}
'''


class ValidationError(RuntimeError):
    pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--sim5-root", type=Path, default=DEFAULT_SIM5)
    parser.add_argument("--renderer", type=Path, default=DEFAULT_RENDERER)
    parser.add_argument("--keep-build", action="store_true")
    return parser.parse_args()


def run(
    command: Sequence[str], *, cwd: Path = ROOT,
    input_text: str | None = None, check: bool = True,
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    developer = Path("/Applications/Xcode.app/Contents/Developer")
    if developer.is_dir():
        environment["DEVELOPER_DIR"] = str(developer)
    completed = subprocess.run(
        list(command), cwd=str(cwd), input=input_text, text=True,
        capture_output=True, env=environment,
    )
    if check and completed.returncode != 0:
        raise ValidationError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def preflight_sim5_checkout(root: Path) -> dict[str, Any]:
    """Fail before compilation unless the external reference is exact."""
    if not root.is_dir() or not (root / ".git").exists():
        raise ValidationError(f"SIM5 path is not a git checkout: {root}")
    commit = run(["git", "rev-parse", "HEAD"], cwd=root).stdout.strip()
    status = run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=root
    ).stdout.splitlines()
    ignored_status = run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all", "--ignored"],
        cwd=root,
    ).stdout.splitlines()
    raytrace = root / "src/sim5raytrace.c"
    kerr = root / "src/sim5kerr.c"
    config = root / "src/sim5config.h"
    config_default = root / "src/sim5config.h.default"
    required = (raytrace, kerr, config, config_default)
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise ValidationError(f"SIM5 preflight files missing: {missing}")
    observed = {
        "commit": commit,
        "worktreeStatus": status,
        "ignoredStatus": ignored_status,
        "sim5raytraceSha256": sha256(raytrace),
        "sim5kerrSha256": sha256(kerr),
        "configSha256": sha256(config),
        "configDefaultSha256": sha256(config_default),
        "configMatchesDefaultByteForByte": config.read_bytes() == config_default.read_bytes(),
    }
    failures: list[str] = []
    if commit != EXPECTED_SIM5_COMMIT:
        failures.append(f"commit={commit}")
    if status:
        failures.append(f"dirty-worktree={status}")
    # sim5config.h is intentionally ignored upstream.  It is the sole allowed
    # ignored path, and its bytes are independently required to equal the
    # tracked default below.
    if ignored_status != ["!! src/sim5config.h"]:
        failures.append(f"unexpected-ignored-paths={ignored_status}")
    if observed["sim5raytraceSha256"] != EXPECTED_SIM5_RAYTRACE_SHA256:
        failures.append(f"sim5raytrace-sha={observed['sim5raytraceSha256']}")
    if observed["sim5kerrSha256"] != EXPECTED_SIM5_KERR_SHA256:
        failures.append(f"sim5kerr-sha={observed['sim5kerrSha256']}")
    if not observed["configMatchesDefaultByteForByte"]:
        failures.append("sim5config.h differs from sim5config.h.default")
    if failures:
        raise ValidationError("SIM5 exact-reference preflight failed: " + "; ".join(failures))
    return observed


def renderer_source_ledger() -> tuple[list[dict[str, Any]], str]:
    if not PAIR_INPUTS.is_file():
        raise ValidationError(f"renderer source list missing: {PAIR_INPUTS}")
    entries = [
        line.strip() for line in PAIR_INPUTS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if entries != sorted(entries) or len(entries) != len(set(entries)):
        raise ValidationError("renderer product-pair source list is not sorted and unique")
    prefix = "$(SRCROOT)/"
    allowed_special = {
        "Blackhole.xcodeproj/project.pbxproj",
        "scripts/renderer_product_pair_inputs.xcfilelist",
        "scripts/write_renderer_product_pair_manifest.sh",
    }
    paths: list[Path] = []
    relative_paths: list[str] = []
    for entry in entries:
        if not entry.startswith(prefix):
            raise ValidationError(f"renderer source entry is outside SRCROOT: {entry}")
        relative = entry[len(prefix):]
        if ".." in Path(relative).parts or (
            relative not in allowed_special
            and not (
                relative.startswith("Blackhole/")
                and Path(relative).suffix.lower() in {".swift", ".metal", ".metalh"}
            )
        ):
            raise ValidationError(f"unsupported renderer source entry: {relative}")
        path = ROOT / relative
        if not path.is_file() or path.is_symlink() or ROOT not in path.resolve().parents:
            raise ValidationError(f"renderer source entry is invalid: {path}")
        paths.append(path)
        relative_paths.append(relative)
    actual = set(allowed_special)
    actual.update(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "Blackhole").rglob("*")
        if path.is_file() and path.suffix.lower() in {".swift", ".metal", ".metalh"}
    )
    if set(relative_paths) != actual:
        raise ValidationError(
            "renderer product-pair source list is incomplete; "
            f"missing={sorted(actual - set(relative_paths))}, "
            f"extra={sorted(set(relative_paths) - actual)}"
        )
    rows: list[dict[str, Any]] = []
    aggregate = hashlib.sha256()
    for path in paths:
        relative = path.relative_to(ROOT).as_posix()
        digest = sha256(path)
        size = path.stat().st_size
        rows.append({"path": relative, "sha256": digest, "bytes": size})
        aggregate.update(relative.encode("utf-8"))
        aggregate.update(b"\0")
        aggregate.update(digest.encode("ascii"))
        aggregate.update(b"\0")
        aggregate.update(str(size).encode("ascii"))
        aggregate.update(b"\n")
    return rows, aggregate.hexdigest()


def preflight_renderer_product(renderer: Path) -> dict[str, Any]:
    renderer = renderer.resolve()
    metallib = renderer.parent / "default.metallib"
    manifest_path = renderer.parent / "renderer_product_pair_v1.json"
    if not renderer.is_file() or not os.access(renderer, os.X_OK):
        raise ValidationError(f"renderer missing or not executable: {renderer}")
    if not metallib.is_file() or metallib.stat().st_size == 0:
        raise ValidationError(f"adjacent default.metallib missing or empty: {metallib}")
    if not manifest_path.is_file() or manifest_path.stat().st_size == 0:
        raise ValidationError(f"adjacent renderer pair manifest missing or empty: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValidationError(f"renderer pair manifest is invalid JSON: {error}") from error
    source_rows, source_aggregate = renderer_source_ledger()
    binary_hash = sha256(renderer)
    metallib_hash = sha256(metallib)
    required_manifest = {
        "schema": "blackhole-renderer-product-pair-v1",
        "executableFileName": renderer.name,
        "executableSHA256": binary_hash,
        "metalLibraryFileName": "default.metallib",
        "metalLibrarySHA256": metallib_hash,
        "metalLibraryLoadPolicy": "executable-adjacent-v1",
        "productPairPolicy": "adjacent-sha256-manifest-v1",
        "metalMathMode": "safe-precise",
        "sourceSelection": "renderer-product-pair-xcfilelist-v1",
        "sourceFileCount": len(source_rows),
        "sourceAggregateSHA256": source_aggregate,
    }
    mismatches = {
        key: {"expected": expected, "observed": manifest.get(key)}
        for key, expected in required_manifest.items()
        if manifest.get(key) != expected
    }
    build_contract_result = run([str(renderer), "--print-build-contract"])
    try:
        build_contract = json.loads(build_contract_result.stdout)
    except json.JSONDecodeError as error:
        raise ValidationError(f"renderer build contract is invalid JSON: {error}") from error
    manifest_hash = sha256(manifest_path)
    required_contract = {
        "schema": "blackhole-renderer-build-contract-v3",
        "productPairManifestSHA256": manifest_hash,
        "executableSHA256": binary_hash,
        "metalLibrarySHA256": metallib_hash,
        "metalMathMode": "safe-precise",
        "sourceFileCount": len(source_rows),
        "sourceAggregateSHA256": source_aggregate,
    }
    contract_mismatches = {
        key: {"expected": expected, "observed": build_contract.get(key)}
        for key, expected in required_contract.items()
        if build_contract.get(key) != expected
    }
    if mismatches or contract_mismatches:
        raise ValidationError(
            "renderer product-pair freshness preflight failed: "
            f"manifest={mismatches}; buildContract={contract_mismatches}"
        )
    return {
        "renderer": str(renderer),
        "rendererSha256": binary_hash,
        "metallib": str(metallib),
        "metallibSha256": metallib_hash,
        "manifest": str(manifest_path),
        "manifestSha256": manifest_hash,
        "manifestContract": manifest,
        "runtimeBuildContract": build_contract,
        "sourceFileCount": len(source_rows),
        "sourceAggregateSha256": source_aggregate,
        "sourceLedger": source_rows,
        "fresh": True,
    }


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def wrapped_abs(a: float, b: float) -> float:
    return abs(math.remainder(a - b, 2.0 * math.pi))


def scaled_abs(a: float, b: float) -> float:
    return abs(a - b) / max(1.0, abs(a), abs(b))


def import_module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValidationError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def make_observer(stage0: Any) -> dict[str, Any]:
    a = f32(SPIN)
    r = f32(EVENT_R)
    theta = f32(EVENT_THETA)
    tetrad = stage0.zamo_tetrad(a, r, theta)
    floats = [
        f32(0.0), r, theta, f32(EVENT_PHI),
        *[f32(x) for x in tetrad["u"]],
        *[f32(x) for x in tetrad["eR"]],
        *[f32(x) for x in tetrad["eTheta"]],
        *[f32(x) for x in tetrad["ePhi"]],
        f32(1.0), a, f32(1.0), f32(1.0),
        f32(0.0), f32(tetrad["gramMaxAbsError"]), f32(0.0), f32(1.0),
    ]
    if len(floats) != 28:
        raise AssertionError("ObserverStateV1 float count")
    return {
        "header": (1, 128, 2, (1 << 0) | (1 << 1) | (1 << 5)),
        "floats": floats,
        "tetrad": tetrad,
    }


def local_direction(n_phi: float) -> tuple[float, float, float]:
    n_r = math.sqrt(max(0.0, 1.0 - N_THETA * N_THETA - n_phi * n_phi))
    return tuple(f32(x) for x in (n_r, N_THETA, n_phi))


def independent_launch(stage0: Any, observer: dict[str, Any], local: Sequence[float]) -> dict[str, Any]:
    values = observer["floats"]
    u = values[4:8]
    e_right = values[8:12]
    e_up = values[12:16]
    e_back = values[16:20]
    norm = math.sqrt(sum(x * x for x in local))
    n = [x / norm for x in local]
    q = [
        -u[i] + n[0] * e_right[i] + n[1] * e_up[i] + n[2] * e_back[i]
        for i in range(4)
    ]
    metric = stage0.cov_metric(values[21], values[1], values[2])
    cov = list(stage0.covector_from_vector(metric, q))
    q_dot_observer = sum(cov[i] * u[i] for i in range(4))
    q = [x / q_dot_observer for x in q]
    cov = [x / q_dot_observer for x in cov]
    state = stage0.CanonicalState(
        t=0.0, r=values[1], theta=values[2], phi=values[3],
        pr=cov[1], ptheta=cov[2], qt=cov[0], qphi=cov[3],
    )
    return {
        "qContravariant": q,
        "canonical": cov,
        "qDotObserver": q_dot_observer,
        "carterQ": stage0.carter_q(values[21], state),
        "scaledNull": stage0.hamiltonian_terms(values[21], state)["scaledAbs"],
    }


def build_rows(stage0: Any, observer: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    horizon = 1.0 + math.sqrt(1.0 - SPIN * SPIN)
    common_inner = horizon + COMMON_HORIZON_MARGIN_M
    rows: list[dict[str, Any]] = []
    launches: dict[str, Any] = {}

    def add(case: dict[str, Any], level: dict[str, Any], mode: int, target: float, suffix: str) -> None:
        row_id = 1000 + len(rows)
        local = local_direction(float(case["nPhi"]))
        rows.append({
            "id": row_id,
            "name": f"{case['name']}:{suffix}:{level['name']}",
            "case": case["name"],
            "caseSpec": case,
            "level": level["name"],
            "mode": mode,
            "target": target,
            "local": local,
            "metalH": float(level["metalH"]),
            "metalTol": float(level["metalTol"]),
            "sim5MaxStep": float(level["sim5MaxStep"]),
            "sim5Precision": float(level["sim5Precision"]),
            "commonInner": common_inner,
            "commonOuter": COMMON_OUTER_RADIUS_M,
        })
        launches.setdefault(case["name"], independent_launch(stage0, observer, local))

    for case in CASE_SPECS:
        for level in LEVELS:
            for target in case["checkpointAffines"]:
                add(case, level, MODE_CHECKPOINT, float(target), f"checkpoint={target:g}")
            add(case, level, MODE_COMMON_TERMINAL, MAX_AFFINE, "common-terminal")
            add(case, level, MODE_PRODUCTION_TERMINAL, MAX_AFFINE, "production-terminal")
    return rows, launches


def pack_rows(rows: list[dict[str, Any]], observer: dict[str, Any], path: Path) -> None:
    payload = bytearray()
    for row in rows:
        payload.extend(INPUT.pack(
            INPUT_VERSION, INPUT_SIZE, row["id"], 1,
            *observer["header"], *observer["floats"],
            *row["local"], f32(row["metalH"]),
            f32(row["metalTol"]), f32(row["target"]),
            f32(row["commonInner"]), f32(row["commonOuter"]),
            MAX_STEPS, row["mode"], TRACE_CAPACITY, 0,
        ))
    path.write_bytes(payload)


def generate_params(renderer: Path, out_dir: Path) -> dict[str, Any]:
    if not renderer.is_file():
        raise ValidationError(f"renderer missing: {renderer}")
    abi = run([str(renderer), "--validate-packed-abi"])
    fixture = out_dir / "params-fixture"
    fixture.mkdir(exist_ok=True)
    command = [
        str(renderer), "--width", "8", "--height", "6", "--preset", "fast",
        "--kerr-chart", "bl",  # BL-integrator contract; KS is the render default
        "--metric", "kerr", "--spin", str(SPIN),
        "--camX", "10", "--camY", "0", "--camZ", "3",
        "--fov", "45", "--roll", "0", "--observer-frame", "zamo",
        "--disk-physics", "thin", "--teff-model", "nt", "--rcp", "3",
        "--kerr-escape-mult", "3", "--presentation-mode", "scientific",
        "--look", "linear", "--background", "off", "--debug",
        "--output", "params_fixture.png", "--dump-packed-params", "packed_params.bin",
        "--maxSteps", "3200", "--h", "0.02", "--kerr-tol", "0.0001",
    ]
    rendered = run(command, cwd=fixture)
    params = fixture / "packed_params.bin"
    if not params.is_file() or params.stat().st_size != 768:
        raise ValidationError("renderer did not produce 768-byte PackedParams")
    log = out_dir / "params_fixture_stdout.txt"
    log.write_text(rendered.stdout + rendered.stderr, encoding="utf-8")
    return {
        "renderer": str(renderer),
        "rendererSha256": sha256(renderer),
        "packedAbiStdout": abi.stdout.strip(),
        "command": command,
        "params": str(params),
        "paramsSha256": sha256(params),
        "stdout": str(log),
        "stdoutSha256": sha256(log),
    }


def build_metal(out_dir: Path) -> dict[str, Any]:
    build = out_dir / "metal-build"
    build.mkdir(exist_ok=True)
    source = build / "signed_trajectory_frontier.metal"
    air = build / "signed_trajectory_frontier.air"
    metallib = build / "signed_trajectory_frontier.metallib"
    source.write_text(
        f'#include "{INTEGRAL_METAL}"\n' + METAL_PROBE,
        encoding="utf-8",
    )
    metal_command = [
        "xcrun", "-sdk", "macosx", "metal", "-std=metal3.1",
        "-fno-fast-math", "-I", str(ROOT / "Blackhole"),
        "-c", str(source), "-o", str(air),
    ]
    link_command = [
        "xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(metallib),
    ]
    metal = run(metal_command)
    linked = run(link_command)
    return {
        "source": str(source), "sourceSha256": sha256(source),
        "air": str(air), "airSha256": sha256(air),
        "metallib": str(metallib), "metallibSha256": sha256(metallib),
        "metalCommand": metal_command, "metallibCommand": link_command,
        "metalStdout": metal.stdout.strip(), "metalStderr": metal.stderr.strip(),
        "linkStdout": linked.stdout.strip(), "linkStderr": linked.stderr.strip(),
        "safePrecise": True,
        "integralMetal": str(INTEGRAL_METAL),
        "integralMetalSha256": sha256(INTEGRAL_METAL),
    }


def build_runner(out_dir: Path) -> dict[str, Any]:
    source = out_dir / "metal_runner.swift"
    binary = out_dir / "metal_runner"
    source.write_text(SWIFT_RUNNER, encoding="utf-8")
    command = [
        "xcrun", "swiftc", str(source), "-O", "-framework", "Metal", "-o", str(binary),
    ]
    compiled = run(command)
    return {
        "source": str(source), "sourceSha256": sha256(source),
        "binary": str(binary), "binarySha256": sha256(binary),
        "command": command, "stdout": compiled.stdout.strip(),
        "stderr": compiled.stderr.strip(),
    }


def dispatch_metal(
    rows: list[dict[str, Any]], params: Path, metal: dict[str, Any],
    runner: dict[str, Any], input_path: Path, out_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    output = out_dir / "metal_outputs_v1.bin"
    steps = out_dir / "metal_steps_v1.bin"
    command = [
        runner["binary"], metal["metallib"], str(params), str(input_path),
        str(output), str(steps), str(len(rows)), str(TRACE_CAPACITY),
    ]
    completed = run(command)
    raw = output.read_bytes()
    step_raw = steps.read_bytes()
    if len(raw) != len(rows) * OUTPUT_SIZE:
        raise ValidationError("Metal output byte size mismatch")
    if len(step_raw) != len(rows) * TRACE_CAPACITY * STEP_SIZE:
        raise ValidationError("Metal step-history byte size mismatch")
    parsed: list[dict[str, Any]] = []
    trace_summary: dict[str, Any] = {}
    for index, row in enumerate(rows):
        data = OUTPUT.unpack_from(raw, index * OUTPUT_SIZE)
        cursor = 4
        constants = list(data[cursor:cursor + 4]); cursor += 4
        initial0 = list(data[cursor:cursor + 4]); cursor += 4
        initial1 = list(data[cursor:cursor + 4]); cursor += 4
        final0 = list(data[cursor:cursor + 4]); cursor += 4
        final1 = list(data[cursor:cursor + 4]); cursor += 4
        invariants = list(data[cursor:cursor + 4]); cursor += 4
        integration = list(data[cursor:cursor + 4]); cursor += 4
        counts = list(data[cursor:cursor + 4]); cursor += 4
        terminal = list(data[cursor:cursor + 4])
        record = {
            "row": row, "header": list(data[:4]), "constants": constants,
            "initial0": initial0, "initial1": initial1,
            "final0": final0, "final1": final1,
            "invariants": invariants, "integration": integration,
            "counts": counts, "terminal": terminal,
        }
        parsed.append(record)
        written = min(int(counts[3]), TRACE_CAPACITY)
        history: list[dict[str, Any]] = []
        base = index * TRACE_CAPACITY * STEP_SIZE
        for step_index in range(written):
            values = STEP.unpack_from(step_raw, base + step_index * STEP_SIZE)
            history.append({
                "header": list(values[:4]),
                "affine": values[4], "r": values[5], "theta": values[6],
                "phi": values[7], "t": values[8], "pr": values[9],
                "ptheta": values[10], "hUsed": values[11],
                "scaledNull": values[12], "carterQ": values[13],
                "carterAbsDrift": values[14], "embeddedError": values[15],
            })
        trace_summary[str(row["id"])] = {
            "name": row["name"], "accepted": counts[0], "written": written,
            "truncated": terminal[3] != 0.0,
            "first": history[0] if history else None,
            "last": history[-1] if history else None,
            "history": history,
        }
    history_path = out_dir / "metal_step_history.json"
    history_path.write_text(json.dumps(trace_summary, indent=2, sort_keys=True), encoding="utf-8")
    stdout = out_dir / "metal_runner_stdout.txt"
    stdout.write_text(completed.stdout + completed.stderr, encoding="utf-8")
    return parsed, {
        "command": command,
        "output": str(output), "outputSha256": sha256(output),
        "steps": str(steps), "stepsSha256": sha256(steps),
        "stepHistory": str(history_path), "stepHistorySha256": sha256(history_path),
        "stdout": str(stdout), "stdoutSha256": sha256(stdout),
        "deviceLines": completed.stdout.strip().splitlines(),
    }


def build_sim5(sim5: Any, root: Path, out_dir: Path) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    provenance = sim5.ensure_sim5(root)
    build = out_dir / "sim5-build"
    build.mkdir(exist_ok=True)
    minimal = build / "sim5_minimal.c"
    harness = build / "sim5_signed_trajectory_harness.c"
    obj = build / "sim5lib.o"
    binary = build / "sim5_signed_trajectory_harness"
    minimal.write_text(sim5.SIM5_MINIMAL_TRANSLATION_UNIT, encoding="utf-8")
    harness.write_text(SIM5_HARNESS, encoding="utf-8")
    clang = shutil.which("clang")
    if clang is None:
        raise ValidationError("clang unavailable")
    compile_command = [
        clang, "-O3", "-std=gnu11", "-fgnu89-inline", "-fno-fast-math",
        "-I", str(root), "-I", str(root / "src"), "-c", str(minimal), "-o", str(obj),
    ]
    link_command = [
        clang, "-O3", "-std=gnu11", "-fno-fast-math",
        "-I", str(root), "-I", str(root / "src"),
        str(harness), str(obj), "-lm", "-o", str(binary),
    ]
    run(compile_command)
    run(link_command)
    evidence = {
        "minimal": str(minimal), "minimalSha256": sha256(minimal),
        "harness": str(harness), "harnessSha256": sha256(harness),
        "object": str(obj), "objectSha256": sha256(obj),
        "binary": str(binary), "binarySha256": sha256(binary),
        "compileCommand": compile_command, "linkCommand": link_command,
        "compilerVersion": run([clang, "--version"]).stdout.splitlines()[0],
    }
    return binary, evidence, provenance


def sim5_input_line(row: dict[str, Any], launch: dict[str, Any]) -> str:
    sim_mode = 0 if row["mode"] == MODE_CHECKPOINT else 1
    values: list[int | float] = [
        row["id"], sim_mode, SPIN, EVENT_R, EVENT_THETA, EVENT_PHI,
        *launch["qContravariant"], row["target"], row["sim5MaxStep"],
        row["sim5Precision"], row["commonInner"], row["commonOuter"],
        1_000_000, 1,
    ]
    return " ".join(
        str(value) if isinstance(value, int) else f"{value:.17g}" for value in values
    )


def run_sim5(
    binary: Path, rows: list[dict[str, Any]], launches: dict[str, Any], out_dir: Path,
) -> tuple[dict[int, dict[str, Any]], dict[str, Any]]:
    scored_rows = [row for row in rows if row["mode"] != MODE_PRODUCTION_TERMINAL]
    payload = "\n".join(
        sim5_input_line(row, launches[row["case"]]) for row in scored_rows
    ) + "\n"
    input_path = out_dir / "sim5_input.txt"
    input_path.write_text(payload, encoding="utf-8")
    completed = run([str(binary)], input_text=payload)
    stdout = out_dir / "sim5_stdout.txt"
    stderr = out_dir / "sim5_stderr.txt"
    stdout.write_text(completed.stdout, encoding="utf-8")
    stderr.write_text(completed.stderr, encoding="utf-8")
    if completed.stderr.strip():
        raise ValidationError(f"SIM5 emitted diagnostics: {completed.stderr}")
    records: dict[int, dict[str, Any]] = {}
    step_counts: dict[int, int] = {}
    step_diagnostics_finite: dict[int, bool] = {}
    for line in completed.stdout.splitlines():
        fields = line.split()
        if not fields:
            continue
        if fields[0] == "S":
            if len(fields) != 12:
                raise ValidationError(f"bad SIM5 step line: {line}")
            row_id = int(fields[1])
            step_values = [float(value) for value in fields[3:]]
            step_counts[row_id] = step_counts.get(row_id, 0) + 1
            step_diagnostics_finite[row_id] = (
                step_diagnostics_finite.get(row_id, True)
                and all(math.isfinite(value) for value in step_values)
            )
            continue
        if fields[0] != "R" or len(fields) != 19:
            raise ValidationError(f"bad SIM5 result line: {line}")
        row_id = int(fields[1])
        if row_id in records:
            raise ValidationError(f"duplicate SIM5 result row: {row_id}")
        records[row_id] = {
            "status": int(fields[2]), "affine": float(fields[3]),
            "t": float(fields[4]), "r": float(fields[5]),
            "theta": float(fields[6]), "phi": float(fields[7]),
            "pr": float(fields[8]), "ptheta": float(fields[9]),
            "qT": float(fields[10]), "qPhi": float(fields[11]),
            "scaledNull": float(fields[12]), "carterQ": float(fields[13]),
            "maxScaledNull": float(fields[14]),
            "maxCarterAbsDrift": float(fields[15]),
            "maxEnergyAbsDrift": float(fields[16]),
            "maxReportedError": float(fields[17]), "passes": int(fields[18]),
        }
    missing = sorted(row["id"] for row in scored_rows if row["id"] not in records)
    if missing:
        raise ValidationError(f"SIM5 result rows missing: {missing}")
    for row_id, record in records.items():
        record["historyStepCount"] = step_counts.get(row_id, 0)
        record["stepDiagnosticsFinite"] = step_diagnostics_finite.get(row_id, False)
    return records, {
        "input": str(input_path), "inputSha256": sha256(input_path),
        "stdout": str(stdout), "stdoutSha256": sha256(stdout),
        "stderr": str(stderr), "stderrSha256": sha256(stderr),
        "rowCount": len(records), "stepLineCount": sum(step_counts.values()),
    }


def compare(
    rows: list[dict[str, Any]], metal: list[dict[str, Any]],
    sim5: dict[int, dict[str, Any]], launches: dict[str, Any],
) -> tuple[dict[str, bool], dict[str, Any]]:
    by_id = {record["row"]["id"]: record for record in metal}
    comparisons: list[dict[str, Any]] = []
    launch_errors: dict[str, Any] = {}
    for case, launch in launches.items():
        sample = next(record for record in metal if record["row"]["case"] == case)
        expected = [launch["canonical"][0], launch["canonical"][3],
                    launch["canonical"][1], launch["canonical"][2], launch["carterQ"]]
        actual = [sample["constants"][0], sample["constants"][1],
                  sample["initial1"][0], sample["initial1"][1], sample["constants"][3]]
        launch_errors[case] = {
            "qT": actual[0], "qTReference": expected[0],
            "maxScaled": max(scaled_abs(a, b) for a, b in zip(actual, expected)),
            "initialMetalScaledNull": sample["initial1"][2],
            "initialReferenceScaledNull": launch["scaledNull"],
        }

    for row in rows:
        project = by_id[row["id"]]
        if row["mode"] == MODE_PRODUCTION_TERMINAL:
            comparisons.append({
                "id": row["id"], "name": row["name"], "case": row["case"],
                "level": row["level"], "mode": "production-terminal",
                "metalStatus": project["header"][3],
                "expectedStatus": row["caseSpec"]["expectedTerminal"],
                "classMatch": project["header"][3] == row["caseSpec"]["expectedTerminal"],
                "maxMetalScaledNull": project["invariants"][0],
                "maxMetalCarterAbsDrift": project["invariants"][1],
                "metalTraceTruncated": project["terminal"][3] != 0.0,
                "metal": project,
            })
            continue
        reference = sim5[row["id"]]
        record = {
            "id": row["id"], "name": row["name"], "case": row["case"],
            "level": row["level"],
            "mode": "checkpoint" if row["mode"] == MODE_CHECKPOINT else "common-terminal",
            "target": row["target"],
            "metalStatus": project["header"][3], "sim5Status": reference["status"],
            "classMatch": project["header"][3] == reference["status"],
            "errors": {
                "affineAbs": abs(project["integration"][0] - reference["affine"]),
                "tScaled": scaled_abs(project["final0"][0], reference["t"]),
                "rAbs": abs(project["final0"][1] - reference["r"]),
                "thetaAbs": abs(project["final0"][2] - reference["theta"]),
                "phiWrappedAbs": wrapped_abs(project["final0"][3], reference["phi"]),
                "prScaled": scaled_abs(project["final1"][0], reference["pr"]),
                "pthetaScaled": scaled_abs(project["final1"][1], reference["ptheta"]),
            },
            "maxMetalScaledNull": project["invariants"][0],
            "maxMetalCarterAbsDrift": project["invariants"][1],
            "maxSIM5ScaledNull": reference["maxScaledNull"],
            "maxSIM5CarterAbsDrift": reference["maxCarterAbsDrift"],
            "maxSIM5EnergyAbsDrift": reference["maxEnergyAbsDrift"],
            "maxSIM5ReportedError": reference["maxReportedError"],
            "metalTraceTruncated": project["terminal"][3] != 0.0,
            "metal": project, "sim5": reference,
        }
        comparisons.append(record)

    scored = [row for row in comparisons if row["mode"] != "production-terminal"]
    checkpoint_fine = [
        row for row in scored if row["mode"] == "checkpoint" and row["level"] == "fine"
    ]
    terminal_fine = [
        row for row in scored if row["mode"] == "common-terminal" and row["level"] == "fine"
    ]
    production = [row for row in comparisons if row["mode"] == "production-terminal"]

    def convergence_for(side: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        groups: dict[tuple[str, str, float], dict[str, dict[str, Any]]] = {}
        for row in scored:
            key = (row["case"], row["mode"], row["target"])
            groups.setdefault(key, {})[row["level"]] = row
        for key, levels in groups.items():
            if set(levels) != {"coarse", "medium", "fine"}:
                continue
            if side == "metal":
                def state(item: dict[str, Any]) -> tuple[float, float, float]:
                    final = item["metal"]["final0"]
                    return final[1], final[2], final[3]
            else:
                def state(item: dict[str, Any]) -> tuple[float, float, float]:
                    ext = item["sim5"]
                    return ext["r"], ext["theta"], ext["phi"]
            c, m, f = state(levels["coarse"]), state(levels["medium"]), state(levels["fine"])
            cm = max(abs(c[0]-m[0]), abs(c[1]-m[1]), wrapped_abs(c[2], m[2]))
            mf = max(abs(m[0]-f[0]), abs(m[1]-f[1]), wrapped_abs(m[2], f[2]))
            floor = TOLERANCES["refinementFloor"]
            strict = (
                cm > floor
                and mf <= TOLERANCES["strictRefinementMaxRatio"] * cm
            )
            bounded = cm <= floor and mf <= floor
            classification = (
                "strict-demonstrated" if strict
                else "roundoff-limited-bounded-stability" if bounded
                else "not-demonstrated"
            )
            results.append({
                "case": key[0], "mode": key[1], "target": key[2],
                "coarseMediumMax": cm, "mediumFineMax": mf,
                "classification": classification,
                "strictDemonstrated": strict,
                "roundoffLimitedBoundedStable": bounded,
                "scopedGatePassed": strict or bounded,
            })
        return results

    metal_convergence = convergence_for("metal")
    sim5_convergence = convergence_for("sim5")
    checks = {
        "launchCommonPackedTetradAgreement": max(
            row["maxScaled"] for row in launch_errors.values()
        ) <= TOLERANCES["launchScaled"],
        "signedCorpusPresent": (
            launch_errors["positive_qt"]["qT"] > 0.0
            and 0.0 < launch_errors["near_zero_positive_qt"]["qT"] <= 5.0e-3
            and launch_errors["negative_qt"]["qT"] < 0.0
        ),
        "allCheckpointClassesMatch": all(row["classMatch"] for row in checkpoint_fine),
        "checkpointCoordinatesWithinCaps": all(
            row["errors"]["rAbs"] <= TOLERANCES["checkpointRAbs"]
            and row["errors"]["thetaAbs"] <= TOLERANCES["checkpointThetaAbs"]
            and row["errors"]["phiWrappedAbs"] <= TOLERANCES["checkpointPhiWrappedAbs"]
            and row["errors"]["tScaled"] <= TOLERANCES["checkpointTScaled"]
            and row["errors"]["prScaled"] <= TOLERANCES["checkpointPrScaled"]
            and row["errors"]["pthetaScaled"] <= TOLERANCES["checkpointPthetaScaled"]
            for row in checkpoint_fine
        ),
        "commonTerminalClassesMatch": all(row["classMatch"] for row in terminal_fine),
        "commonTerminalCoordinatesWithinCaps": all(
            row["errors"]["affineAbs"] <= TOLERANCES["terminalAffineAbs"]
            and row["errors"]["thetaAbs"] <= TOLERANCES["terminalThetaAbs"]
            and row["errors"]["phiWrappedAbs"] <= TOLERANCES["terminalPhiWrappedAbs"]
            for row in terminal_fine
        ),
        "productionVacuumTerminalClassesExpectedAllLevels": all(
            row["classMatch"] for row in production
        ),
        "metalSafeDomainInvariantHistoryBounded": all(
            row["maxMetalScaledNull"] <= TOLERANCES["metalMaxScaledNull"]
            and row["maxMetalCarterAbsDrift"] <= TOLERANCES["metalMaxCarterAbsDrift"]
            for row in scored
        ),
        "productionTerminalInvariantHistoryFiniteAndRecorded": all(
            math.isfinite(row["maxMetalScaledNull"])
            and math.isfinite(row["maxMetalCarterAbsDrift"])
            and row["metal"]["counts"][3] > 0
            for row in production
        ),
        "sim5InvariantHistoryBounded": all(
            row["maxSIM5ScaledNull"] <= TOLERANCES["sim5MaxScaledNull"]
            and row["maxSIM5CarterAbsDrift"] <= TOLERANCES["sim5MaxCarterAbsDrift"]
            for row in scored
        ),
        "sim5EnergyAndReportedErrorFinite": all(
            math.isfinite(row["maxSIM5EnergyAbsDrift"])
            and math.isfinite(row["maxSIM5ReportedError"])
            and row["sim5"]["stepDiagnosticsFinite"]
            for row in scored
        ),
        "sim5EnergyAndReportedErrorWithinPredeclaredCaps": all(
            row["maxSIM5EnergyAbsDrift"] <= TOLERANCES["sim5MaxEnergyAbsDrift"]
            and row["maxSIM5ReportedError"] <= TOLERANCES["sim5MaxReportedError"]
            for row in scored
        ),
        "metalStepHistoriesComplete": all(not row["metalTraceTruncated"] for row in comparisons),
        "sim5StepHistoriesComplete": all(
            row["sim5"]["historyStepCount"] > 0
            and row["sim5"]["historyStepCount"] == row["sim5"]["passes"]
            for row in scored
        ),
        "metalThreeLevelScopedStability": bool(metal_convergence) and all(
            row["scopedGatePassed"] for row in metal_convergence
        ),
        "sim5ThreeLevelScopedStability": bool(sim5_convergence) and all(
            row["scopedGatePassed"] for row in sim5_convergence
        ),
    }
    def convergence_summary(values: list[dict[str, Any]]) -> dict[str, Any]:
        strict_count = sum(bool(row["strictDemonstrated"]) for row in values)
        bounded_count = sum(bool(row["roundoffLimitedBoundedStable"]) for row in values)
        failed_count = len(values) - strict_count - bounded_count
        return {
            "groupCount": len(values),
            "strictDemonstratedCount": strict_count,
            "roundoffLimitedIndeterminateCount": bounded_count,
            "notDemonstratedCount": failed_count,
            "strictConvergenceDemonstratedForEveryGroup": (
                bool(values) and strict_count == len(values)
            ),
            "scopedBoundedStabilityPassedForEveryGroup": (
                bool(values) and failed_count == 0
            ),
        }
    metrics = {
        "launchErrors": launch_errors,
        "comparisons": comparisons,
        "metalConvergence": metal_convergence,
        "sim5Convergence": sim5_convergence,
        "convergenceSummary": {
            "metal": convergence_summary(metal_convergence),
            "sim5": convergence_summary(sim5_convergence),
            "interpretation": (
                "Groups whose two refinement deltas are both at or below the "
                "predeclared floor are bounded-stability observations, not strict "
                "convergence demonstrations."
            ),
        },
        "maxima": {
            "checkpointRAbs": max(row["errors"]["rAbs"] for row in checkpoint_fine),
            "checkpointThetaAbs": max(row["errors"]["thetaAbs"] for row in checkpoint_fine),
            "checkpointPhiWrappedAbs": max(row["errors"]["phiWrappedAbs"] for row in checkpoint_fine),
            "terminalAffineAbs": max(row["errors"]["affineAbs"] for row in terminal_fine),
            "terminalThetaAbs": max(row["errors"]["thetaAbs"] for row in terminal_fine),
            "terminalPhiWrappedAbs": max(row["errors"]["phiWrappedAbs"] for row in terminal_fine),
            "metalSafeDomainScaledNull": max(row["maxMetalScaledNull"] for row in scored),
            "metalSafeDomainCarterAbsDrift": max(
                row["maxMetalCarterAbsDrift"] for row in scored
            ),
            "metalProductionTerminalScaledNull": max(
                row["maxMetalScaledNull"] for row in production
            ),
            "metalProductionTerminalCarterAbsDrift": max(
                row["maxMetalCarterAbsDrift"] for row in production
            ),
            "sim5ScaledNull": max(row["maxSIM5ScaledNull"] for row in scored),
            "sim5CarterAbsDrift": max(row["maxSIM5CarterAbsDrift"] for row in scored),
            "sim5EnergyAbsDrift": max(row["maxSIM5EnergyAbsDrift"] for row in scored),
            "sim5ReportedError": max(row["maxSIM5ReportedError"] for row in scored),
        },
    }
    return checks, metrics


def comparator_mutation_self_tests(
    rows: list[dict[str, Any]],
    metal: list[dict[str, Any]],
    sim5: dict[int, dict[str, Any]],
    launches: dict[str, Any],
) -> dict[str, Any]:
    """Prove that four high-value report corruptions are not silently accepted.

    These are in-memory comparator mutations of an already executed real
    Metal/SIM5 corpus.  They validate the audit harness, not SIM5's equations;
    no modified external physics source is compiled by this self-test.
    """
    baseline_checks, _ = compare(rows, metal, sim5, launches)
    tests: list[dict[str, Any]] = []

    def evaluate(
        name: str,
        expected_failed_check: str,
        mutate: Any,
    ) -> None:
        mutated_metal = copy.deepcopy(metal)
        mutated_sim5 = copy.deepcopy(sim5)
        detail = mutate(mutated_metal, mutated_sim5)
        observed, _ = compare(rows, mutated_metal, mutated_sim5, launches)
        detected = (
            baseline_checks.get(expected_failed_check) is True
            and observed.get(expected_failed_check) is False
        )
        tests.append({
            "name": name,
            "expectedFailedCheck": expected_failed_check,
            "baselinePassed": baseline_checks.get(expected_failed_check),
            "mutatedPassed": observed.get(expected_failed_check),
            "detected": detected,
            "mutation": detail,
        })

    def mutate_qt_sign(metal_rows: list[dict[str, Any]], _: dict[int, dict[str, Any]]) -> dict[str, Any]:
        row = next(record for record in metal_rows if record["row"]["case"] == "positive_qt")
        before = row["constants"][0]
        row["constants"][0] = -abs(before)
        return {"rowId": row["row"]["id"], "before": before, "after": row["constants"][0]}

    def mutate_checkpoint(metal_rows: list[dict[str, Any]], _: dict[int, dict[str, Any]]) -> dict[str, Any]:
        row = next(
            record for record in metal_rows
            if record["row"]["mode"] == MODE_CHECKPOINT
            and record["row"]["level"] == "fine"
        )
        before = row["final0"][1]
        row["final0"][1] += 2.0 * TOLERANCES["checkpointRAbs"]
        return {"rowId": row["row"]["id"], "beforeR": before, "afterR": row["final0"][1]}

    def mutate_terminal(_: list[dict[str, Any]], sim5_rows: dict[int, dict[str, Any]]) -> dict[str, Any]:
        row = next(
            item for item in rows
            if item["mode"] == MODE_COMMON_TERMINAL and item["level"] == "fine"
        )
        before = sim5_rows[row["id"]]["status"]
        sim5_rows[row["id"]]["status"] = RAY_TERMINAL_INVALID
        return {"rowId": row["id"], "before": before, "after": RAY_TERMINAL_INVALID}

    def mutate_history(_: list[dict[str, Any]], sim5_rows: dict[int, dict[str, Any]]) -> dict[str, Any]:
        row = next(
            item for item in rows
            if item["mode"] == MODE_CHECKPOINT and item["level"] == "fine"
        )
        record = sim5_rows[row["id"]]
        before = record["historyStepCount"]
        record["historyStepCount"] = max(0, before - 1)
        return {
            "rowId": row["id"], "passes": record["passes"],
            "beforeHistoryRows": before,
            "afterHistoryRows": record["historyStepCount"],
        }

    evaluate("q_t-sign-corruption", "launchCommonPackedTetradAgreement", mutate_qt_sign)
    evaluate("checkpoint-coordinate-corruption", "checkpointCoordinatesWithinCaps", mutate_checkpoint)
    evaluate("terminal-class-corruption", "commonTerminalClassesMatch", mutate_terminal)
    evaluate("truncated-sim5-history", "sim5StepHistoriesComplete", mutate_history)
    return {
        "scope": (
            "in-memory comparator mutations after the real Metal/SIM5 execution; "
            "no modified SIM5 physics source was compiled"
        ),
        "externalPhysicsMutationExecuted": False,
        "tests": tests,
        "allDetectorsPassed": bool(tests) and all(test["detected"] for test in tests),
    }


def source_audit(sim5_root: Path) -> tuple[dict[str, bool], dict[str, Any]]:
    gr = GR_MATH.read_text(encoding="utf-8")
    volume = read_source(VOLUME_RT)
    swift = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in (ROOT / "Blackhole/Sources").rglob("*.swift")
    )
    sim5_raytrace = (sim5_root / "src/sim5raytrace.c").read_text(encoding="utf-8")
    probe_ratio = re.compile(r"(?:qPhi|q_phi)\s*/\s*(?:qT|q_t)")
    checks = {
        "productionObserverFrequencyLaunchPresent": all(
            token in gr for token in (
                "kerr_init_observer_normalized_canonical(",
                "float invObserverEnergy = 1.0 / qDotObserver;",
                "return {qT, qPhi, 1.0, qObsOverZamo};",
            )
        ),
        "productionAdaptiveAndTerminalHelpersPresent": all(
            token in volume for token in (
                "trace_kerr_adaptive_step(",
                "trace_kerr_certified_capture_excision(",
                "trace_kerr_horizon_boundary_status(",
                "trace_kerr_outer_boundary_status(",
            )
        ),
        "rendererTerminalTelemetryCarriesSignedConstants": all(
            token in volume for token in (
                "direct_world.w = isfinite(rayConstants.qT)",
                "info.noise = isfinite(carterQ)",
                "maxScaledNullResidual",
            )
        ),
        "existingReferenceKernelIsPositiveEOnly": (
            "rayConstants = kerr_ray_constants_phase1_adapter" in volume
            and "value.constants = float4(1.0" in volume
        ),
        "newProbeHasNoProductionDispatch": KERNEL not in volume and KERNEL not in swift,
        "newProbeNeverFormsSingularQPhiOverQT": probe_ratio.search(METAL_PROBE) is None,
        "sim5ExactZeroRelativeEnergyControllerFound": all(
            token in sim5_raytrace for token in (
                "#define frac_error(a,b)",
                "rtd->kt = rtd->E;",
                "frac_error(kt,rtd->kt)",
            )
        ),
        "sim5FiniteSignedEnergyHasNoSignBranch": (
            sim5_raytrace.count("rtd->E") == 2
            and re.search(r"rtd->(?:E|kt)\s*[<>]=?\s*0", sim5_raytrace) is None
            and re.search(r"0\s*[<>]=?\s*rtd->(?:E|kt)", sim5_raytrace) is None
        ),
    }
    hashes = {
        "integralMetalSha256": sha256(INTEGRAL_METAL),
        "grMathSha256": sha256(GR_MATH),
        "volumeRtSha256": sha256(VOLUME_RT),
        "volumeRTFragmentSha256": trace_fragment_hashes(VOLUME_RT),
        "metalProbeTemplateSha256": sha256_text(METAL_PROBE),
        "sim5RaytraceSha256": sha256(sim5_root / "src/sim5raytrace.c"),
        "sim5KerrSha256": sha256(sim5_root / "src/sim5kerr.c"),
    }
    return checks, hashes


def main() -> int:
    args = parse_args()
    sim5_root = args.sim5_root.resolve()
    renderer = args.renderer.resolve()
    # These gates run before any output-directory mutation, compilation, or
    # external-reference execution.
    sim5_preflight = preflight_sim5_checkout(sim5_root)
    renderer_preflight = preflight_renderer_product(renderer)
    out_dir = args.out_dir.resolve()
    if not out_dir.is_relative_to(Path("/private/tmp").resolve()):
        raise ValidationError("output directory must remain under /private/tmp")
    if out_dir.exists() and not args.keep_build:
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    stage0 = import_module(STAGE0_SCRIPT, "signed_trajectory_stage0")
    sim5_module = import_module(SIM5_BENCHMARK, "signed_trajectory_sim5_base")
    if sim5_module.SIM5_COMMIT != EXPECTED_SIM5_COMMIT:
        raise ValidationError(
            "imported SIM5 benchmark pin disagrees with this validator's exact pin"
        )
    observer = make_observer(stage0)
    rows, launches = build_rows(stage0, observer)
    input_path = out_dir / "metal_inputs_v1.bin"
    pack_rows(rows, observer, input_path)

    params = generate_params(renderer, out_dir)
    metal_build = build_metal(out_dir)
    runner = build_runner(out_dir)
    metal_rows, metal_dispatch = dispatch_metal(
        rows, Path(params["params"]), metal_build, runner, input_path, out_dir
    )
    sim5_binary, sim5_build, sim5_provenance = build_sim5(
        sim5_module, sim5_root, out_dir
    )
    sim5_rows, sim5_dispatch = run_sim5(sim5_binary, rows, launches, out_dir)

    runtime_checks, metrics = compare(rows, metal_rows, sim5_rows, launches)
    mutation_self_tests = comparator_mutation_self_tests(
        rows, metal_rows, sim5_rows, launches
    )
    source_checks, source_hashes = source_audit(sim5_root)
    # Catch a reference checkout or renderer/source pair that changed during
    # the run rather than allowing time-of-check/time-of-use provenance drift.
    sim5_postflight = preflight_sim5_checkout(sim5_root)
    renderer_postflight = preflight_renderer_product(renderer)
    production_terminal_null = metrics["maxima"]["metalProductionTerminalScaledNull"]
    production_terminal_carter = metrics["maxima"]["metalProductionTerminalCarterAbsDrift"]
    convergence_summary = metrics["convergenceSummary"]
    promotion_blockers = [
        "exact q_t=0 is outside pinned SIM5's finite relative-energy-error domain",
        "the common inner comparison surface is stretched outside the mathematical horizon; no horizon-penetrating chart was tested",
    ]
    if not (
        convergence_summary["metal"]["strictConvergenceDemonstratedForEveryGroup"]
        and convergence_summary["sim5"]["strictConvergenceDemonstratedForEveryGroup"]
    ):
        promotion_blockers.append(
            "three-level deltas do not strictly demonstrate convergence in every "
            "group; floor-limited groups count only as bounded stability and remain "
            "numerically indeterminate below the predeclared refinement floor"
        )
    if production_terminal_null > TOLERANCES["metalMaxScaledNull"]:
        promotion_blockers.append(
            "production Boyer-Lindquist terminal histories reach max scaled null "
            f"{production_terminal_null:.6e}, above the safe-domain regression cap "
            f"{TOLERANCES['metalMaxScaledNull']:.6e}; class agreement is not a near-horizon invariant promotion"
        )
    if production_terminal_carter > TOLERANCES["metalMaxCarterAbsDrift"]:
        promotion_blockers.append(
            "production terminal Carter drift exceeds the safe-domain regression cap"
        )
    support_matrix = {
        "positive_qt": {
            "scored": True,
            "reason": "finite positive E_infinity; supported by both integrators",
        },
        "near_zero_positive_qt": {
            "scored": True,
            "declaredBand": "0 < q_t/(q.u_obs) <= 5e-3",
            "reason": "finite denominator in pinned SIM5 relative-energy controller",
        },
        "negative_qt": {
            "scored": True,
            "domain": "finite trajectory inside Kerr ergoregion only",
            "reason": (
                "SIM5 raytrace equations are homogeneous and have no energy-sign branch; "
                "the comparison does not interpret negative E as asymptotic escape"
            ),
        },
        "exact_zero_qt": {
            "scored": False,
            "reason": (
                "pinned SIM5 computes frac_error(kt, initial_kt); initial_kt=0 makes "
                "its error controller singular. Exact-zero launch remains covered only "
                "by the separate production launch-local GPU/binary64 gate"
            ),
        },
    }
    checks = {
        **{f"source:{key}": value for key, value in source_checks.items()},
        **{f"runtime:{key}": value for key, value in runtime_checks.items()},
        **{
            f"selfTest:{test['name']}": test["detected"]
            for test in mutation_self_tests["tests"]
        },
        "support:exactZeroExplicitlyExcluded": support_matrix["exact_zero_qt"]["scored"] is False,
        "support:allScoredDomainsPredeclared": all(
            support_matrix[name]["scored"] for name in (
                "positive_qt", "near_zero_positive_qt", "negative_qt"
            )
        ),
        "build:metalSafePrecise": bool(metal_build["safePrecise"]),
        "build:sim5PinnedCommit": (
            sim5_preflight["commit"] == EXPECTED_SIM5_COMMIT
            and sim5_provenance.get("commit") == EXPECTED_SIM5_COMMIT
            and sim5_postflight["commit"] == EXPECTED_SIM5_COMMIT
        ),
        "build:sim5CleanBeforeAndAfter": (
            not sim5_preflight["worktreeStatus"]
            and not sim5_postflight["worktreeStatus"]
        ),
        "build:sim5ExactSourceHashes": (
            sim5_preflight["sim5raytraceSha256"] == EXPECTED_SIM5_RAYTRACE_SHA256
            and sim5_preflight["sim5kerrSha256"] == EXPECTED_SIM5_KERR_SHA256
            and sim5_postflight["sim5raytraceSha256"] == EXPECTED_SIM5_RAYTRACE_SHA256
            and sim5_postflight["sim5kerrSha256"] == EXPECTED_SIM5_KERR_SHA256
        ),
        "build:sim5ConfigMatchesDefaultBeforeAndAfter": (
            sim5_preflight["configMatchesDefaultByteForByte"]
            and sim5_postflight["configMatchesDefaultByteForByte"]
        ),
        "renderer:adjacentProductPairFresh": (
            renderer_preflight["fresh"] and renderer_postflight["fresh"]
        ),
        "renderer:productPairStableDuringRun": all(
            renderer_preflight[key] == renderer_postflight[key]
            for key in (
                "rendererSha256", "metallibSha256", "manifestSha256",
                "sourceFileCount", "sourceAggregateSha256",
            )
        ),
    }
    failed = sorted(key for key, value in checks.items() if not value)
    status = (
        "PASS-SCOPED-SIGNED-TRAJECTORY-BOUNDED-STABILITY-GATE"
        if not failed else "FAIL-SIGNED-TRAJECTORY-GATE"
    )
    report = {
        "schema": "blackhole.signed-kerr-trajectory-sim5.v2",
        "status": status,
        "scientificPromotion": False,
        "promotionBlockers": promotion_blockers,
        "failedChecks": failed,
        "checks": checks,
        "scope": {
            "proved": [
                "current production Metal observer-normalized launch and adaptive DP5(4) execute signed q_t without an Lz/E chart",
                "finest-level fixed-affine coordinates remain within predeclared cross-code caps for positive, finite near-zero-positive, and negative q_t",
                "three-level deltas satisfy the scoped bounded-stability gate; floor-limited groups are explicitly indeterminate rather than convergence passes",
                "common safe Boyer-Lindquist capture/escape class and endpoint agreement",
                "production vacuum terminal policy reaches the predeclared physical class at every refinement",
                "accepted-step null/Carter histories are recorded for Metal and SIM5",
            ],
            "notProved": [
                "exact q_t=0 external trajectory propagation",
                "a horizon-penetrating chart or the mathematical-horizon endpoint",
                "disk surface/root events, radiative transfer, images, spectra, or GRMHD",
                "all-sky/all-spin/all-observer coverage or separatrix behavior",
                "strict three-level convergence for any group classified below the numerical refinement floor",
                "validation of SIM5 physics by the in-memory comparator mutation self-tests",
                "paper-grade scientific promotion",
            ],
            "rendererDispatchChanged": False,
            "externalPromotion": False,
            "trajectoryMetallib": (
                "opt-in safe-precise metallib compiled from current production Metal "
                "translation units plus a validation-only kernel"
            ),
            "adjacentDefaultMetallibUsedForTrajectoryDispatch": False,
            "adjacentV5ProductPairRole": (
                "hard-gated fresh source/ABI/parameter fixture and provenance anchor; "
                "the trajectory dispatch itself uses the report-bound opt-in metallib"
            ),
        },
        "conventions": {
            "metric": "Kerr Boyer-Lindquist, G=M=c=1, signature (-,+,+,+)",
            "ray": "past-directed backward tangent q=-k",
            "normalization": "q/(q.u_observer), hence q.u_observer=1 and q_t is signed",
            "canonical": "(q_t,q_r,q_theta,q_phi); q_t=E_infinity of the future photon",
            "commonEvent": {
                "aOverM": SPIN, "rOverM": EVENT_R, "theta": EVENT_THETA,
                "horizonM": 1.0 + math.sqrt(1.0 - SPIN * SPIN),
                "stationaryLimitEquatorM": 2.0,
            },
            "commonTerminalSurfaces": {
                "innerM": 1.0 + math.sqrt(1.0 - SPIN * SPIN) + COMMON_HORIZON_MARGIN_M,
                "outerM": COMMON_OUTER_RADIUS_M,
                "note": "inner surface is outside the BL singular endpoint and is used only for cross-code comparison",
            },
        },
        "externalSupportMatrix": support_matrix,
        "corpus": list(CASE_SPECS),
        "levels": list(LEVELS),
        "tolerances": TOLERANCES,
        "diagnosticCapInterpretation": {
            "sim5EnergyAbsDrift": (
                "Absolute drift is used because the corpus deliberately approaches "
                "finite q_t=0. The 1e-4 cap is a dimensionless regression bound under "
                "q.u_observer=1, not a global truncation-error estimate."
            ),
            "sim5ReportedError": (
                "The 1e-3 cap checks that SIM5's finite internal controller diagnostic "
                "remains bounded. It does not convert that implementation-specific "
                "quantity into a coordinate or invariant error bar."
            ),
            "convergence": (
                "Strict demonstration requires a coarse-to-medium delta above the "
                "7.5e-4 floor and at least 20% medium-to-fine contraction. Groups with "
                "both deltas below the floor are reported as indeterminate bounded "
                "stability and never counted as strict convergence."
            ),
        },
        "metrics": metrics,
        "mutationSelfTests": mutation_self_tests,
        "sourceHashes": source_hashes,
        "artifacts": {
            "input": str(input_path), "inputSha256": sha256(input_path),
            "params": params,
            "metalBuild": metal_build,
            "metalRunner": runner,
            "metalDispatch": metal_dispatch,
            "sim5Build": sim5_build,
            "sim5Provenance": sim5_provenance,
            "sim5ExactPreflight": sim5_preflight,
            "sim5ExactPostflight": sim5_postflight,
            "sim5Dispatch": sim5_dispatch,
            "rendererProductPairPreflight": renderer_preflight,
            "rendererProductPairPostflight": renderer_postflight,
            "validator": str(Path(__file__).resolve()),
            "validatorSha256": sha256(Path(__file__).resolve()),
        },
        "environment": {
            "platform": platform.platform(), "python": sys.version,
            "xcode": run(["xcodebuild", "-version"]).stdout.strip(),
            "metal": run(["xcrun", "-sdk", "macosx", "metal", "--version"]).stdout.strip(),
        },
    }
    report_path = out_dir / "signed_kerr_trajectory_sim5_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    summary = {
        "status": status,
        "scientificPromotion": False,
        "failedChecks": failed,
        "report": str(report_path), "reportSha256": sha256(report_path),
        "maxima": metrics["maxima"],
        "qT": {key: value["qT"] for key, value in metrics["launchErrors"].items()},
        "convergenceSummary": metrics["convergenceSummary"],
        "metalDevice": metal_dispatch["deviceLines"],
        "sim5Commit": sim5_provenance.get("commit"),
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
