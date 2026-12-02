#!/usr/bin/env python3
"""Benchmark the production Kerr Hamiltonian equations against pinned SIM5.

This is deliberately an equation-linked CPU mirror, not a Metal readback test.
It mirrors ``kerr_rhs_hamiltonian`` and ``kerr_dp45_trial`` from
``Blackhole/Metal/gr_math.metal`` in binary64, then compares affine trajectory
checkpoints and terminal-event surfaces with SIM5's independent
connection-based ``raytrace`` integrator.

The benchmark keeps two important limits explicit:

* Boyer-Lindquist coordinates are stopped at a declared stretched horizon;
  no statement is made about a coordinate endpoint at the mathematical
  horizon.
* Equatorial near-critical rays are outside a predeclared separatrix band and
  are scored categorically, but are reported separately from regular rays.

Evidence is written outside the repository by default.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_geodesic_trajectory_sim5")
DEFAULT_SIM5 = Path("/private/tmp/sim5-blackhole-benchmark-clean")
SIM5_URL = "https://github.com/mbursa/sim5.git"
SIM5_COMMIT = "0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3"
SIM5_SOURCE_ARCHIVE_SHA256 = "104eb6955c0fd3e1c12b41edc60ffd16b731ae8ba22cc0f9eaad02b5ed7888dd"
PRODUCTION_METAL = ROOT / "Blackhole" / "Metal" / "gr_math.metal"

# The regular corpus is selected in a finite-radius ZAMO tetrad.  The fourth
# ray crosses the equator; the other rays exercise capture and turning paths.
REGULAR_LOCAL_DIRECTIONS = (
    ("inward_low_l", (-1.0, 0.13, 0.18), "terminal"),
    ("azimuthal_turn", (-1.0, 0.05, 0.45), "terminal"),
    ("polar_turn", (-1.0, 0.42, -0.30), "terminal"),
    ("equator_cross", (-1.0, 0.35, 0.15), "equator"),
)
SPINS = (-0.9, 0.0, 0.9)
R0 = 18.0
THETA0 = 1.1
PHI0 = 0.23
CHECKPOINT_AFFINE = 10.0
NEAR_CRITICAL_CHECKPOINT_AFFINE = 17.0
EVENT_AFFINE_LIMIT = 220.0
ESCAPE_RADIUS = 27.0
HORIZON_MARGIN = 0.05
NEAR_CRITICAL_OFFSET = 0.005
SEPARATRIX_EXCLUSION_BAND = 0.001
LEVELS = (0.02, 0.01, 0.005)
PRODUCTION_TOL = 1.0e-5
SIM5_PRECISION_FACTOR = 1.0e-2

# Caps are declared before the run.  They are intentionally split between a
# regular corpus and near-critical rays rather than hiding separatrix
# sensitivity inside a single maximum.
REGULAR_CHECKPOINT_CAP = {
    "r": 2.0e-4,
    "theta": 2.0e-5,
    "phi": 2.0e-4,
}
REGULAR_EVENT_CAP = {
    "affine": 1.5e-2,
    "theta": 4.0e-4,
    "phi": 2.0e-3,
}
NEAR_CRITICAL_EVENT_CAP = {
    "affine": 8.0e-2,
    "theta": 2.0e-5,
    "phi": 1.5e-2,
}


SIM5_HARNESS = r'''
#include <float.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "src/sim5lib.h"

enum { MODE_CHECKPOINT = 0, MODE_TERMINAL = 1, MODE_EQUATOR = 2 };
enum { STATUS_CHECKPOINT = 0, STATUS_CAPTURE = 1, STATUS_ESCAPE = 2,
       STATUS_EQUATOR = 3, STATUS_LIMIT = 4, STATUS_INVALID = 5 };

static double clamp1(double x) {
    if (x < -1.0) return -1.0;
    if (x > 1.0) return 1.0;
    return x;
}

static double theta_of(const double x[4]) { return acos(clamp1(x[2])); }

static double lerp_phi(double a, double b, double f) {
    double d = remainder(b - a, 2.0*M_PI);
    return a + f*d;
}

static int finite4(const double v[4]) {
    return isfinite(v[0]) && isfinite(v[1]) && isfinite(v[2]) && isfinite(v[3]);
}

int main(void) {
    int idx, mode, max_passes;
    double a, r, theta, phi, q0, q1, q2, q3;
    double target, max_step, precision, rcap, rescape;
    while (scanf("%d %d %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %lf %d",
                 &idx, &mode, &a, &r, &theta, &phi,
                 &q0, &q1, &q2, &q3, &target, &max_step, &precision,
                 &rcap, &rescape, &max_passes) == 16) {
        double x[4] = {0.0, r, cos(theta), phi};
        double k[4] = {q0, q1, q2, q3};
        double prev_x[4], prev_k[4];
        double affine = 0.0, prev_affine = 0.0;
        double out_affine = NAN, out_t = NAN, out_r = NAN, out_theta = NAN, out_phi = NAN;
        double max_null = 0.0, max_e_drift = 0.0, max_q_drift = 0.0;
        double max_actual_step = 0.0, max_reported_error = 0.0;
        int status = STATUS_LIMIT;
        raytrace_data rtd;
        raytrace_prepare(a, x, k, precision, RTOPT_NONE, &rtd);
        double e0 = rtd.E;

        for (int pass = 0; pass < max_passes; ++pass) {
            for (int j=0; j<4; ++j) { prev_x[j] = x[j]; prev_k[j] = k[j]; }
            prev_affine = affine;
            double step = max_step;
            raytrace(x, k, &step, &rtd);
            affine += step;
            if (step > max_actual_step) max_actual_step = step;
            if (fabs((double)rtd.error) > max_reported_error) max_reported_error = fabs((double)rtd.error);

            if (!finite4(x) || !finite4(k) || !isfinite(affine)) {
                status = STATUS_INVALID;
                break;
            }

            sim5metric m;
            kerr_metric(a, x[1], x[2], &m);
            double null_now = fabs(dotprod(k, k, &m));
            double e_now = k[0]*m.g00 + k[3]*m.g03;
            double e_drift = fabs(e_now-e0)/fmax(fabs(e0), DBL_MIN);
            double q_now = photon_carter_const(k, &m);
            double q_drift = fabs(q_now-rtd.Q)/fmax(e0*e0, DBL_MIN);
            if (null_now > max_null) max_null = null_now;
            if (e_drift > max_e_drift) max_e_drift = e_drift;
            if (q_drift > max_q_drift) max_q_drift = q_drift;

            double prev_theta = theta_of(prev_x);
            double now_theta = theta_of(x);
            double best_f = 2.0;
            int candidate = -1;

            if (mode == MODE_CHECKPOINT && affine >= target) {
                double f = (target-prev_affine)/fmax(affine-prev_affine, DBL_MIN);
                if (f >= 0.0 && f <= 1.0) { best_f = f; candidate = STATUS_CHECKPOINT; }
            }
            if (mode == MODE_TERMINAL) {
                if (prev_x[1] > rcap && x[1] <= rcap) {
                    double f = (rcap-prev_x[1])/(x[1]-prev_x[1]);
                    if (f >= 0.0 && f <= 1.0 && f < best_f) { best_f = f; candidate = STATUS_CAPTURE; }
                }
                if (prev_x[1] < rescape && x[1] >= rescape && k[1] > 0.0) {
                    double f = (rescape-prev_x[1])/(x[1]-prev_x[1]);
                    if (f >= 0.0 && f <= 1.0 && f < best_f) { best_f = f; candidate = STATUS_ESCAPE; }
                }
            }
            if (mode == MODE_EQUATOR) {
                double p = prev_theta - 0.5*M_PI;
                double n = now_theta - 0.5*M_PI;
                if (p*n <= 0.0 && fabs(p-n) > DBL_MIN) {
                    double f = -p/(n-p);
                    if (f >= 0.0 && f <= 1.0 && f < best_f) { best_f = f; candidate = STATUS_EQUATOR; }
                }
            }

            if (candidate >= 0) {
                status = candidate;
                out_affine = prev_affine + best_f*(affine-prev_affine);
                out_t = prev_x[0] + best_f*(x[0]-prev_x[0]);
                out_r = prev_x[1] + best_f*(x[1]-prev_x[1]);
                out_theta = prev_theta + best_f*(now_theta-prev_theta);
                out_phi = lerp_phi(prev_x[3], x[3], best_f);
                break;
            }
            if (affine >= target) break;
        }

        if (!isfinite(out_affine)) {
            out_affine = affine;
            out_t = x[0]; out_r = x[1]; out_theta = theta_of(x); out_phi = x[3];
        }

        printf("%d %d %.17g %.17g %.17g %.17g %.17g %d %.17g %.17g %.17g %.17g %.17g %.17g\n",
               idx, status, out_affine, out_t, out_r, out_theta, out_phi, rtd.pass,
               max_actual_step, max_reported_error, max_null, max_e_drift, max_q_drift, rtd.kt);
    }
    return 0;
}
'''

# Pinned SIM5's ordinary CPU branch uses a GNU nested helper inside
# ``raytrace()``.  Apple Clang cannot parse that extension.  The same source
# file also contains a file-scope implementation of the identical helper for
# its CUDA build.  Defining CUDA only while including ``sim5raytrace.c`` selects
# that portable helper without enabling CUDA keywords (DEVICEFUNC was already
# resolved to empty by sim5config.h).  No SIM5 equation is copied or edited.
SIM5_MINIMAL_TRANSLATION_UNIT = r'''
#include "src/sim5lib.h"
#include "src/mt19937/mt19937.c"
#include "src/sim5math.c"
#include "src/sim5utils.c"
#include "src/sim5integration.c"
#include "src/sim5interpolation.c"
#include "src/sim5distributions.c"
#include "src/sim5roots.c"
#include "src/sim5elliptic.c"
#include "src/sim5polyroots.c"
#define CUDA
#include "src/sim5raytrace.c"
#undef CUDA
#include "src/sim5kerr.c"
'''


@dataclass(frozen=True)
class RayCase:
    name: str
    category: str
    spin: float
    mode: str
    state0: tuple[float, float, float, float, float, float]
    photon_lambda: float
    q0: tuple[float, float, float, float]
    checkpoint_affine: float
    expected_class: str | None = None
    critical_relative_offset: float | None = None
    critical_lambda: float | None = None
    critical_radius: float | None = None


def run(
    cmd: Sequence[str],
    *,
    cwd: Path | None = None,
    input_text: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        list(cmd), cwd=str(cwd or ROOT), input=input_text, text=True,
        capture_output=True, check=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return proc


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_archive_sha256(repo: Path, revision: str = "HEAD") -> str:
    proc = subprocess.run(
        ["git", "archive", "--format=tar", revision], cwd=str(repo),
        capture_output=True, check=True,
    )
    return sha256_bytes(proc.stdout)


def ensure_sim5(root: Path) -> dict[str, Any]:
    if not root.exists():
        run(["git", "clone", "--no-checkout", SIM5_URL, str(root)])
        run(["git", "checkout", "--detach", SIM5_COMMIT], cwd=root)
    if not (root / ".git").exists():
        raise RuntimeError(f"SIM5 path is not a git checkout: {root}")
    commit = run(["git", "rev-parse", "HEAD"], cwd=root).stdout.strip()
    if commit != SIM5_COMMIT:
        raise RuntimeError(f"SIM5 commit {commit} != pinned {SIM5_COMMIT}; refusing to mutate checkout")
    config = root / "src" / "sim5config.h"
    if not config.exists():
        shutil.copyfile(root / "src" / "sim5config.h.default", config)
    dirty = run(["git", "status", "--porcelain"], cwd=root).stdout.strip()
    return {
        "url": SIM5_URL,
        "root": str(root),
        "commit": commit,
        "remote": run(["git", "remote", "get-url", "origin"], cwd=root).stdout.strip(),
        "worktreeDirty": bool(dirty),
        "worktreeStatus": dirty.splitlines(),
        "localGitArchiveSha256": git_archive_sha256(root, commit),
        "documentedSourceArchiveSha256": SIM5_SOURCE_ARCHIVE_SHA256,
        "sim5raytraceSha256": sha256(root / "src" / "sim5raytrace.c"),
        "sim5kerrSha256": sha256(root / "src" / "sim5kerr.c"),
    }


def build_sim5(root: Path, out: Path) -> tuple[Path, dict[str, Any]]:
    clang = shutil.which("clang")
    if clang is None:
        raise RuntimeError("Apple/LLVM Clang is required for the SIM5 compatibility translation unit")
    minimal = out / "sim5_geodesic_trajectory_minimal.c"
    harness = out / "sim5_geodesic_trajectory_harness.c"
    obj = out / "sim5lib.o"
    binary = out / "sim5_geodesic_trajectory_harness"
    minimal.write_text(SIM5_MINIMAL_TRANSLATION_UNIT, encoding="utf-8")
    harness.write_text(SIM5_HARNESS, encoding="utf-8")
    compile_cmd = [
        clang, "-O3", "-std=gnu11", "-fgnu89-inline", "-fno-fast-math",
        "-I", str(root), "-I", str(root / "src"), "-c",
        str(minimal), "-o", str(obj),
    ]
    link_cmd = [
        clang, "-O3", "-std=gnu11", "-fno-fast-math",
        "-I", str(root), "-I", str(root / "src"),
        str(harness), str(obj), "-lm", "-o", str(binary),
    ]
    run(compile_cmd)
    run(link_cmd)
    version = run([clang, "--version"]).stdout.splitlines()[0]
    return binary, {
        "compiler": str(Path(clang).resolve()),
        "compilerVersion": version,
        "compileCommand": compile_cmd,
        "linkCommand": link_cmd,
        "compatibilityAdapter": (
            "define CUDA only around pinned sim5raytrace.c to select SIM5's "
            "file-scope k_deriv helper; DEVICEFUNC remains empty and no equations are edited"
        ),
        "minimalTranslationUnitSha256": sha256(minimal),
        "harnessSha256": sha256(harness),
        "binarySha256": sha256(binary),
    }


def normalize(v: Sequence[float]) -> tuple[float, float, float]:
    n = math.sqrt(sum(x * x for x in v))
    return (v[0] / n, v[1] / n, v[2] / n)


def cov_metric(a: float, r: float, theta: float) -> dict[str, float]:
    s = math.sin(theta)
    c = math.cos(theta)
    s2 = s * s
    sigma = r * r + a * a * c * c
    delta = r * r - 2.0 * r + a * a
    A = (r * r + a * a) ** 2 - a * a * delta * s2
    return {
        "gtt": -(1.0 - 2.0 * r / sigma),
        "gtphi": -2.0 * a * r * s2 / sigma,
        "gphiphi": A * s2 / sigma,
        "grr": sigma / delta,
        "gthetatheta": sigma,
        "sigma": sigma,
        "delta": delta,
        "A": A,
    }


def inv_metric(a: float, r: float, theta: float) -> tuple[float, float, float, float, float]:
    s = math.sin(theta)
    c = math.cos(theta)
    s2 = max(s * s, 1.0e-10)
    sigma = r * r + a * a * c * c
    delta = max(r * r - 2.0 * r + a * a, 1.0e-10)
    A = (r * r + a * a) ** 2 - a * a * delta * s2
    D = sigma * delta
    return (
        -A / D,
        -2.0 * a * r / D,
        (delta - a * a * s2) / (D * s2),
        delta / sigma,
        1.0 / sigma,
    )


def covariant(g: dict[str, float], q: Sequence[float]) -> tuple[float, float, float, float]:
    return (
        g["gtt"] * q[0] + g["gtphi"] * q[3],
        g["grr"] * q[1],
        g["gthetatheta"] * q[2],
        g["gtphi"] * q[0] + g["gphiphi"] * q[3],
    )


def zamo_case(spin: float, name: str, direction: Sequence[float], mode: str) -> RayCase:
    nr, nth, nphi = normalize(direction)
    g = cov_metric(spin, R0, THETA0)
    alpha = math.sqrt(g["sigma"] * g["delta"] / g["A"])
    omega = 2.0 * spin * R0 / g["A"]
    q_raw = (
        -1.0 / alpha,
        nr / math.sqrt(g["grr"]),
        nth / math.sqrt(g["gthetatheta"]),
        -omega / alpha + nphi / math.sqrt(g["gphiphi"]),
    )
    p_raw = covariant(g, q_raw)
    energy = p_raw[0]  # q_t=-k_t=E_physical > 0
    q = tuple(x / energy for x in q_raw)
    p = tuple(x / energy for x in p_raw)
    photon_lambda = -p[3]
    return RayCase(
        name=f"a{spin:+.1f}_{name}", category="regular", spin=spin, mode=mode,
        state0=(0.0, R0, THETA0, PHI0, p[1], p[2]),
        photon_lambda=photon_lambda, q0=q,
        checkpoint_affine=CHECKPOINT_AFFINE,
    )


def equatorial_photon_orbits(spin: float) -> list[tuple[str, float, float]]:
    if spin == 0.0:
        b = 3.0 * math.sqrt(3.0)
        return [("lambda_neg", 3.0, -b), ("lambda_pos", 3.0, b)]
    radii = (
        2.0 * (1.0 + math.cos((2.0 / 3.0) * math.acos(-spin))),
        2.0 * (1.0 + math.cos((2.0 / 3.0) * math.acos(spin))),
    )
    out: list[tuple[str, float, float]] = []
    for rph in radii:
        lam = (rph * rph * (rph - 3.0) + spin * spin * (rph + 1.0)) / (spin * (1.0 - rph))
        out.append(("lambda_neg" if lam < 0.0 else "lambda_pos", rph, lam))
    return sorted(out, key=lambda item: item[2])


def critical_case(spin: float, branch: str, rph: float, lam_critical: float, relative_offset: float) -> RayCase:
    lam = lam_critical * (1.0 + relative_offset)
    theta = math.pi / 2.0
    ginv = inv_metric(spin, R0, theta)
    p_t = 1.0
    p_phi = -lam
    rest = ginv[0] * p_t * p_t + 2.0 * ginv[1] * p_t * p_phi + ginv[2] * p_phi * p_phi
    pr2 = -rest / ginv[3]
    if pr2 <= 0.0:
        raise RuntimeError(f"nonphysical near-critical initializer a={spin} lambda={lam}: pr2={pr2}")
    pr = -math.sqrt(pr2)
    state = (0.0, R0, theta, PHI0, pr, 0.0)
    q = (
        ginv[0] * p_t + ginv[1] * p_phi,
        ginv[3] * pr,
        0.0,
        ginv[1] * p_t + ginv[2] * p_phi,
    )
    expected = "capture" if relative_offset < 0.0 else "escape"
    side = "inside" if relative_offset < 0.0 else "outside"
    return RayCase(
        name=f"a{spin:+.1f}_critical_{branch}_{side}", category="near_critical",
        spin=spin, mode="terminal", state0=state, photon_lambda=lam, q0=q,
        checkpoint_affine=NEAR_CRITICAL_CHECKPOINT_AFFINE, expected_class=expected,
        critical_relative_offset=relative_offset, critical_lambda=lam_critical,
        critical_radius=rph,
    )


def corpus() -> list[RayCase]:
    result: list[RayCase] = []
    for spin in SPINS:
        for name, direction, mode in REGULAR_LOCAL_DIRECTIONS:
            result.append(zamo_case(spin, name, direction, mode))
        for branch, rph, lam in equatorial_photon_orbits(spin):
            for offset in (-NEAR_CRITICAL_OFFSET, NEAR_CRITICAL_OFFSET):
                result.append(critical_case(spin, branch, rph, lam, offset))
    return result


def rhs(state: Sequence[float], spin: float, photon_lambda: float) -> tuple[tuple[float, ...], float]:
    """Binary64 transcription of production ``kerr_rhs_hamiltonian``."""
    _, r_in, theta_in, _, q_r, q_theta = state
    r = max(r_in, 1.0e-6)
    th = min(max(theta_in, 1.0e-5), math.pi - 1.0e-5)
    q_t = 1.0
    q_phi = -photon_lambda
    a2 = spin * spin
    r2 = r * r
    rp = r2 + a2
    sth = math.sin(th)
    cth = math.cos(th)
    s2 = max(sth * sth, 1.0e-10)
    sc = sth * cth
    sigma = r2 + a2 * cth * cth
    delta = max(r2 - 2.0 * r + a2, 1.0e-10)
    A = rp * rp - a2 * delta * s2
    D = max(sigma * delta, 1.0e-12)
    D2 = max(D * D, 1.0e-24)
    sigma2 = sigma * sigma
    gtt = -A / D
    gtphi = -(2.0 * spin * r) / D
    gphiphi = (delta - a2 * s2) / (D * s2)
    grr = delta / sigma
    gthth = 1.0 / sigma

    d_sigma_r = 2.0 * r
    d_sigma_t = -2.0 * a2 * sc
    d_delta_r = 2.0 * (r - 1.0)
    d_A_r = 4.0 * r * rp - 2.0 * a2 * (r - 1.0) * s2
    d_A_t = -2.0 * a2 * delta * sc
    d_D_r = d_sigma_r * delta + sigma * d_delta_r
    d_D_t = d_sigma_t * delta
    dr_gtt = -(d_A_r * D - A * d_D_r) / D2
    dt_gtt = -(d_A_t * D - A * d_D_t) / D2
    dr_gtp = -2.0 * spin * (D - r * d_D_r) / D2
    dt_gtp = 2.0 * spin * r * d_D_t / D2
    num_phi = delta - a2 * s2
    den_phi = max(D * s2, 1.0e-12)
    den_phi2 = max(den_phi * den_phi, 1.0e-24)
    d_num_r = d_delta_r
    d_num_t = -2.0 * a2 * sc
    d_den_r = d_D_r * s2
    d_den_t = d_D_t * s2 + D * 2.0 * sc
    dr_gpp = (d_num_r * den_phi - num_phi * d_den_r) / den_phi2
    dt_gpp = (d_num_t * den_phi - num_phi * d_den_t) / den_phi2
    dr_grr = (d_delta_r * sigma - delta * d_sigma_r) / sigma2
    dt_grr = -(delta * d_sigma_t) / sigma2
    dr_gth = -d_sigma_r / sigma2
    dt_gth = -d_sigma_t / sigma2
    pr2 = q_r * q_r
    pth2 = q_theta * q_theta
    term_r = (
        dr_gtt * q_t * q_t + 2.0 * dr_gtp * q_t * q_phi + dr_gpp * q_phi * q_phi
        + dr_grr * pr2 + dr_gth * pth2
    )
    term_t = (
        dt_gtt * q_t * q_t + 2.0 * dt_gtp * q_t * q_phi + dt_gpp * q_phi * q_phi
        + dt_grr * pr2 + dt_gth * pth2
    )
    deriv = (
        gtt * q_t + gtphi * q_phi,
        grr * q_r,
        gthth * q_theta,
        gtphi * q_t + gphiphi * q_phi,
        -0.5 * term_r,
        -0.5 * term_t,
    )
    null = gtt + 2.0 * gtphi * q_phi + gphiphi * q_phi * q_phi + grr * pr2 + gthth * pth2
    return deriv, null


def add_scaled(state: Sequence[float], terms: Sequence[tuple[float, Sequence[float]]], h: float) -> tuple[float, ...]:
    return tuple(state[i] + h * sum(c * k[i] for c, k in terms) for i in range(6))


def dp45_trial(state: Sequence[float], h: float, spin: float, photon_lambda: float) -> tuple[tuple[float, ...], float, float]:
    k1, _ = rhs(state, spin, photon_lambda)
    k2, _ = rhs(add_scaled(state, ((1.0 / 5.0, k1),), h), spin, photon_lambda)
    k3, _ = rhs(add_scaled(state, ((3.0 / 40.0, k1), (9.0 / 40.0, k2)), h), spin, photon_lambda)
    k4, _ = rhs(add_scaled(state, ((44.0 / 45.0, k1), (-56.0 / 15.0, k2), (32.0 / 9.0, k3)), h), spin, photon_lambda)
    k5, _ = rhs(add_scaled(state, ((19372.0 / 6561.0, k1), (-25360.0 / 2187.0, k2), (64448.0 / 6561.0, k3), (-212.0 / 729.0, k4)), h), spin, photon_lambda)
    k6, _ = rhs(add_scaled(state, ((9017.0 / 3168.0, k1), (-355.0 / 33.0, k2), (46732.0 / 5247.0, k3), (49.0 / 176.0, k4), (-5103.0 / 18656.0, k5)), h), spin, photon_lambda)
    y5 = add_scaled(state, ((35.0 / 384.0, k1), (500.0 / 1113.0, k3), (125.0 / 192.0, k4), (-2187.0 / 6784.0, k5), (11.0 / 84.0, k6)), h)
    k7, null7 = rhs(y5, spin, photon_lambda)
    y4 = add_scaled(state, ((5179.0 / 57600.0, k1), (7571.0 / 16695.0, k3), (393.0 / 640.0, k4), (-92097.0 / 339200.0, k5), (187.0 / 2100.0, k6), (1.0 / 40.0, k7)), h)
    errors = [abs(y5[i] - y4[i]) / max(1.0, abs(state[i]), abs(y5[i])) for i in range(6)]
    return y5, max(errors), null7


def angle_delta(a: float, b: float) -> float:
    return abs(math.remainder(a - b, 2.0 * math.pi))


def interpolate(prev: Sequence[float], cur: Sequence[float], fraction: float, affine: float) -> dict[str, float]:
    return {
        "affine": affine,
        "t": prev[0] + fraction * (cur[0] - prev[0]),
        "r": prev[1] + fraction * (cur[1] - prev[1]),
        "theta": prev[2] + fraction * (cur[2] - prev[2]),
        "phi": prev[3] + fraction * math.remainder(cur[3] - prev[3], 2.0 * math.pi),
    }


def cpu_integrate(case: RayCase, base_h: float) -> dict[str, Any]:
    state = case.state0
    horizon = 1.0 + math.sqrt(max(0.0, 1.0 - case.spin * case.spin))
    rcap = horizon + HORIZON_MARGIN
    h_step = max(base_h, 1.0e-6)
    h_min = max(base_h * 0.005, 1.0e-7)
    h_max = max(base_h * 2.0, h_min)
    target = case.checkpoint_affine if case.mode == "checkpoint" else EVENT_AFFINE_LIMIT
    accepted = 0
    rejected = 0
    guard_limit = 1_200_000
    affine = 0.0
    max_null = 0.0
    max_error = 0.0
    status = "limit"
    event: dict[str, float] | None = None

    for _ in range(guard_limit):
        dist_h = max(state[1] - horizon, 0.0)
        near_h = min(max(dist_h / 0.8, 0.0), 1.0)
        h_max_local = max(h_min, h_max * (0.08 + (1.0 - 0.08) * near_h * near_h))
        h_step = min(max(h_step, h_min), h_max_local)
        trial, error, null = dp45_trial(state, h_step, case.spin, case.photon_lambda)
        if not all(math.isfinite(x) for x in trial) or not math.isfinite(error) or not math.isfinite(null):
            status = "invalid"
            break
        dr_jump = abs(trial[1] - state[1])
        dtheta_jump = abs(trial[2] - state[2])
        dphi_jump = abs(trial[3] - state[3])
        if dr_jump > 0.20 * max(state[1], 1.0) or dtheta_jump > 0.12 or dphi_jump > 0.8:
            error = max(error, PRODUCTION_TOL * 32.0)
        max_error = max(max_error, error)
        if error <= PRODUCTION_TOL or h_step <= h_min * 1.01:
            prev = state
            prev_affine = affine
            used = h_step
            state = trial
            affine += used
            accepted += 1
            max_null = max(max_null, abs(null))

            theta_min = 1.0e-4
            if state[2] < theta_min:
                state = (state[0], state[1], theta_min, state[3], state[4], abs(state[5]))
            elif state[2] > math.pi - theta_min:
                state = (state[0], state[1], math.pi - theta_min, state[3], state[4], -abs(state[5]))
            state = (state[0], state[1], state[2], state[3] % (2.0 * math.pi), state[4], state[5])

            ratio = max(error / PRODUCTION_TOL, 1.0e-8)
            grow = min(max(0.9 * ratio ** -0.2, 0.25), 2.5)
            h_step = min(max(h_step * grow, h_min), h_max_local)
            if abs(null) > 1.0e-6:
                h_step = max(h_min, h_step * 0.5)

            candidate: tuple[str, float] | None = None
            if case.mode == "checkpoint" and affine >= target:
                candidate = ("checkpoint", (target - prev_affine) / (affine - prev_affine))
            elif case.mode == "terminal":
                hits: list[tuple[float, str]] = []
                if prev[1] > rcap and state[1] <= rcap:
                    hits.append(((rcap - prev[1]) / (state[1] - prev[1]), "capture"))
                radial_deriv, _ = rhs(state, case.spin, case.photon_lambda)
                if prev[1] < ESCAPE_RADIUS and state[1] >= ESCAPE_RADIUS and radial_deriv[1] > 0.0:
                    hits.append(((ESCAPE_RADIUS - prev[1]) / (state[1] - prev[1]), "escape"))
                valid_hits = [(f, name) for f, name in hits if 0.0 <= f <= 1.0]
                if valid_hits:
                    f, name = min(valid_hits)
                    candidate = (name, f)
            elif case.mode == "equator":
                p = prev[2] - 0.5 * math.pi
                n = state[2] - 0.5 * math.pi
                if p * n <= 0.0 and abs(p - n) > sys.float_info.min:
                    candidate = ("equator", -p / (n - p))
            if candidate is not None:
                status, f = candidate
                event = interpolate(prev, state, f, prev_affine + f * (affine - prev_affine))
                break
            if affine >= target:
                break
        else:
            rejected += 1
            ratio = max(error / PRODUCTION_TOL, 1.0e-8)
            shrink = min(max(0.9 * ratio ** -0.25, 0.1), 0.5)
            h_step = max(h_min, h_step * shrink)
    else:
        status = "guard_limit"

    if event is None:
        event = {"affine": affine, "t": state[0], "r": state[1], "theta": state[2], "phi": state[3]}
    return {
        "status": status,
        **event,
        "acceptedSteps": accepted,
        "rejectedSteps": rejected,
        "maxNullResidual": max_null,
        "maxEmbeddedError": max_error,
        "baseH": base_h,
        "tolerance": PRODUCTION_TOL,
    }


def sim5_input_line(index: int, case: RayCase, max_step: float) -> str:
    mode = {"checkpoint": 0, "terminal": 1, "equator": 2}[case.mode]
    horizon = 1.0 + math.sqrt(max(0.0, 1.0 - case.spin * case.spin))
    rcap = horizon + HORIZON_MARGIN
    target = case.checkpoint_affine if case.mode == "checkpoint" else EVENT_AFFINE_LIMIT
    # Pinned SIM5's analytic Kerr connection has one removable 0/0 expression
    # at exactly a=0.  Evaluate its unmodified code at a=1e-12 as a declared
    # Schwarzschild-limit reference; the project mirror remains exactly a=0.
    reference_spin = 1.0e-12 if case.spin == 0.0 else case.spin
    values: list[float | int] = [
        index, mode, reference_spin, case.state0[1], case.state0[2], case.state0[3],
        *case.q0, target, max_step, SIM5_PRECISION_FACTOR, rcap, ESCAPE_RADIUS, 1_000_000,
    ]
    return " ".join(str(x) if isinstance(x, int) else f"{x:.17g}" for x in values)


def query_sim5(binary: Path, cases: Sequence[RayCase], max_step: float) -> list[dict[str, Any]]:
    payload = "\n".join(sim5_input_line(i, case, max_step) for i, case in enumerate(cases)) + "\n"
    proc = run([str(binary)], input_text=payload)
    if proc.stderr.strip():
        # A non-null launch is a hard contract violation, not ignorable noise.
        raise RuntimeError(f"SIM5 harness stderr was nonempty:\n{proc.stderr}")
    status_names = {0: "checkpoint", 1: "capture", 2: "escape", 3: "equator", 4: "limit", 5: "invalid"}
    rows: list[dict[str, Any]] = []
    for line in proc.stdout.splitlines():
        v = line.split()
        if len(v) != 14:
            raise RuntimeError(f"unexpected SIM5 output: {line!r}")
        idx = int(v[0])
        status = int(v[1])
        rows.append({
            "index": idx,
            "referenceSpin": 1.0e-12 if cases[idx].spin == 0.0 else cases[idx].spin,
            "status": status_names[status],
            "affine": float(v[2]), "t": float(v[3]), "r": float(v[4]),
            "theta": float(v[5]), "phi": float(v[6]), "passes": int(v[7]),
            "maxActualStep": float(v[8]), "maxReportedError": float(v[9]),
            "maxNullResidual": float(v[10]), "maxEnergyRelativeDrift": float(v[11]),
            "maxCarterAbsoluteDriftOverE2": float(v[12]), "finalCovariantTimeMomentum": float(v[13]),
            "requestedMaxStep": max_step,
        })
    rows.sort(key=lambda row: row["index"])
    if [row["index"] for row in rows] != list(range(len(cases))):
        raise RuntimeError(f"SIM5 returned incomplete indices: {[row['index'] for row in rows]}")
    return rows


def compare_endpoint(cpu: dict[str, Any], ext: dict[str, Any]) -> dict[str, Any]:
    return {
        "classMatch": cpu["status"] == ext["status"],
        "affineAbs": abs(cpu["affine"] - ext["affine"]),
        "tAbs": abs(cpu["t"] - ext["t"]),
        "rAbs": abs(cpu["r"] - ext["r"]),
        "thetaAbs": abs(cpu["theta"] - ext["theta"]),
        "phiWrappedAbs": angle_delta(cpu["phi"], ext["phi"]),
    }


def convergence_delta(a: dict[str, Any], b: dict[str, Any]) -> dict[str, float | bool]:
    return {
        "classMatch": a["status"] == b["status"],
        "affineAbs": abs(a["affine"] - b["affine"]),
        "rAbs": abs(a["r"] - b["r"]),
        "thetaAbs": abs(a["theta"] - b["theta"]),
        "phiWrappedAbs": angle_delta(a["phi"], b["phi"]),
    }


def production_binding() -> dict[str, Any]:
    source = PRODUCTION_METAL.read_text(encoding="utf-8")
    required = [
        "static inline void kerr_rhs_hamiltonian",
        "float q_t = rayConstants.qT;",
        "float q_phi = rayConstants.qPhi;",
        "static inline void kerr_dp45_trial",
        "const float a21 = 1.0 / 5.0;",
        "const float a71 = 35.0 / 384.0",
        "const float b1 = 5179.0 / 57600.0",
    ]
    missing = [token for token in required if token not in source]
    if missing:
        raise RuntimeError(f"production equation binding tokens missing: {missing}")
    return {
        "path": str(PRODUCTION_METAL.relative_to(ROOT)),
        "sha256": sha256(PRODUCTION_METAL),
        "requiredTokens": required,
        "bindingPassed": True,
        "scope": (
            "binary64 equation/algorithm mirror in the positive-q_t affine subset; "
            "the production RHS now consumes generic signed q_t/q_phi constants. "
            "This is not Metal float execution or GPU readback"
        ),
    }


def project_provenance() -> dict[str, Any]:
    commit = run(["git", "rev-parse", "HEAD"]).stdout.strip()
    diff = subprocess.run(["git", "diff", "--binary", "HEAD", "--"], cwd=str(ROOT), capture_output=True, check=True).stdout
    status = run(["git", "status", "--porcelain"]).stdout.splitlines()
    untracked = run(["git", "ls-files", "--others", "--exclude-standard"]).stdout.splitlines()
    untracked_hashes: dict[str, str] = {}
    for rel in untracked:
        path = ROOT / rel
        if path.is_file() and path.stat().st_size <= 32 * 1024 * 1024:
            untracked_hashes[rel] = sha256(path)
        elif path.is_file():
            untracked_hashes[rel] = f"omitted-large:{path.stat().st_size}"
    return {
        "commit": commit,
        "dirty": bool(status),
        "status": status,
        "trackedDiffSha256": sha256_bytes(diff),
        "untrackedFileSha256": untracked_hashes,
    }


def maximum(rows: Iterable[dict[str, Any]], key: str, default: float = 0.0) -> float:
    values = [float(row[key]) for row in rows]
    return max(values, default=default)


def initial_invariants(case: RayCase) -> dict[str, float]:
    _, r, theta, _, pr, ptheta = case.state0
    g = inv_metric(case.spin, r, theta)
    pphi = -case.photon_lambda
    null = g[0] + 2.0 * g[1] * pphi + g[2] * pphi * pphi + g[3] * pr * pr + g[4] * ptheta * ptheta
    sine = math.sin(theta)
    cosine = math.cos(theta)
    eta = ptheta * ptheta + cosine * cosine * (
        case.photon_lambda * case.photon_lambda / (sine * sine) - case.spin * case.spin
    )
    return {"qTOverE": 1.0, "qPhiOverE": pphi, "nullOverE2": null, "carterEta": eta}


def evaluate(cases: Sequence[RayCase], cpu: dict[float, list[dict[str, Any]]], sim5: dict[float, list[dict[str, Any]]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    finest = LEVELS[-1]
    details: list[dict[str, Any]] = []
    for i, case in enumerate(cases):
        comparisons = {str(level): compare_endpoint(cpu[level][i], sim5[level][i]) for level in LEVELS}
        cpu_conv = {
            "coarseToMedium": convergence_delta(cpu[LEVELS[0]][i], cpu[LEVELS[1]][i]),
            "mediumToFine": convergence_delta(cpu[LEVELS[1]][i], cpu[LEVELS[2]][i]),
        }
        sim5_conv = {
            "coarseToMedium": convergence_delta(sim5[LEVELS[0]][i], sim5[LEVELS[1]][i]),
            "mediumToFine": convergence_delta(sim5[LEVELS[1]][i], sim5[LEVELS[2]][i]),
        }
        details.append({
            "name": case.name,
            "category": case.category,
            "spin": case.spin,
            "mode": case.mode,
            "initial": {
                "state": list(case.state0), "qContravariantOverE": list(case.q0),
                "photonLambda": case.photon_lambda,
                "criticalLambda": case.critical_lambda,
                "criticalRadius": case.critical_radius,
                "criticalRelativeOffset": case.critical_relative_offset,
                "expectedClass": case.expected_class,
                "invariants": initial_invariants(case),
            },
            "cpu": {str(level): cpu[level][i] for level in LEVELS},
            "sim5": {str(level): sim5[level][i] for level in LEVELS},
            "comparison": comparisons,
            "cpuConvergence": cpu_conv,
            "sim5Convergence": sim5_conv,
        })

    coordinate_keys = ("affineAbs", "rAbs", "thetaAbs", "phiWrappedAbs")
    for detail in details:
        # Event radius is the event surface by construction, so its exact zero
        # is not evidence of trajectory convergence and is not scored.
        keys = coordinate_keys[1:] if detail["mode"] == "checkpoint" else (
            "affineAbs", "thetaAbs", "phiWrappedAbs"
        )
        envelope: dict[str, Any] = {}
        for key in keys:
            cpu_epsilon = max(
                float(detail["cpuConvergence"]["coarseToMedium"][key]),
                float(detail["cpuConvergence"]["mediumToFine"][key]),
            )
            sim5_epsilon = max(
                float(detail["sim5Convergence"]["coarseToMedium"][key]),
                float(detail["sim5Convergence"]["mediumToFine"][key]),
            )
            allowance = 3.0 * math.hypot(cpu_epsilon, sim5_epsilon) + 1.0e-12
            observed = float(detail["comparison"][str(finest)][key])
            envelope[key] = {
                "observed": observed,
                "cpuAdjacentLevelEpsilon": cpu_epsilon,
                "sim5AdjacentLevelEpsilon": sim5_epsilon,
                "threeSigmaAllowance": allowance,
                "ratio": observed / allowance,
                "passed": observed <= allowance,
            }
        detail["convergenceEnvelope"] = envelope

    regular_checkpoints = [d["comparison"][str(finest)] for d in details if d["category"] == "regular" and d["mode"] == "checkpoint"]
    regular_events = [d["comparison"][str(finest)] for d in details if d["category"] == "regular" and d["mode"] != "checkpoint"]
    critical_checkpoints = [
        d["comparison"][str(finest)] for d in details
        if d["category"] == "near_critical" and d["mode"] == "checkpoint"
    ]
    critical_events = [
        d["comparison"][str(finest)] for d in details
        if d["category"] == "near_critical" and d["mode"] != "checkpoint"
    ]
    regular_class = all(row["classMatch"] for row in regular_events)
    critical_class = all(row["classMatch"] for row in critical_events)
    expected_critical = all(
        d["cpu"][str(finest)]["status"] == d["initial"]["expectedClass"]
        and d["sim5"][str(finest)]["status"] == d["initial"]["expectedClass"]
        for d in details if d["category"] == "near_critical" and d["mode"] != "checkpoint"
    )

    regular_checkpoint_metrics = {
        "count": len(regular_checkpoints),
        "maxRAbs": maximum(regular_checkpoints, "rAbs"),
        "maxThetaAbs": maximum(regular_checkpoints, "thetaAbs"),
        "maxPhiWrappedAbs": maximum(regular_checkpoints, "phiWrappedAbs"),
    }
    regular_event_metrics = {
        "count": len(regular_events),
        "classMatches": sum(bool(row["classMatch"]) for row in regular_events),
        "maxAffineAbs": maximum(regular_events, "affineAbs"),
        "maxThetaAbs": maximum(regular_events, "thetaAbs"),
        "maxPhiWrappedAbs": maximum(regular_events, "phiWrappedAbs"),
    }
    critical_checkpoint_metrics = {
        "count": len(critical_checkpoints),
        "maxRAbs": maximum(critical_checkpoints, "rAbs"),
        "maxThetaAbs": maximum(critical_checkpoints, "thetaAbs"),
        "maxPhiWrappedAbs": maximum(critical_checkpoints, "phiWrappedAbs"),
    }
    critical_metrics = {
        "count": len(critical_events),
        "classMatches": sum(bool(row["classMatch"]) for row in critical_events),
        "expectedClassMatchesBoth": expected_critical,
        "maxAffineAbs": maximum(critical_events, "affineAbs"),
        "maxThetaAbs": maximum(critical_events, "thetaAbs"),
        "maxPhiWrappedAbs": maximum(critical_events, "phiWrappedAbs"),
    }
    sim5_fine = sim5[finest]
    invariant_metrics = {
        "maxSIM5NullAbs": maximum(sim5_fine, "maxNullResidual"),
        "maxSIM5EnergyRelativeDrift": maximum(sim5_fine, "maxEnergyRelativeDrift"),
        "maxSIM5CarterAbsoluteDriftOverE2": maximum(sim5_fine, "maxCarterAbsoluteDriftOverE2"),
        "maxCPUNullAbs": maximum(cpu[finest], "maxNullResidual"),
    }
    all_envelopes = [entry for detail in details for entry in detail["convergenceEnvelope"].values()]
    monotonic_rows: list[dict[str, Any]] = []
    for detail in details:
        for key in detail["convergenceEnvelope"]:
            values = [float(detail["comparison"][str(level)][key]) for level in LEVELS]
            monotonic_rows.append({
                "name": detail["name"],
                "mode": detail["mode"],
                "coordinate": key,
                "coarseMediumFine": values,
                "nonIncreasing": values[2] <= values[1] <= values[0],
            })
    checkpoint_monotonic = [row for row in monotonic_rows if row["mode"] == "checkpoint"]
    event_monotonic = [row for row in monotonic_rows if row["mode"] != "checkpoint"]
    convergence_metrics = {
        "levels": list(LEVELS),
        "allLevelClassStable": all(
            len({detail["cpu"][str(level)]["status"] for level in LEVELS}) == 1
            and len({detail["sim5"][str(level)]["status"] for level in LEVELS}) == 1
            for detail in details
        ),
        "allCoordinatesInsideThreeSigmaEnvelope": all(entry["passed"] for entry in all_envelopes),
        "maxObservedToEnvelopeRatio": max((entry["ratio"] for entry in all_envelopes), default=0.0),
        "checkpointCoordinateMonotonicCount": sum(row["nonIncreasing"] for row in checkpoint_monotonic),
        "checkpointCoordinateCount": len(checkpoint_monotonic),
        "eventCoordinateMonotonicCount": sum(row["nonIncreasing"] for row in event_monotonic),
        "eventCoordinateCount": len(event_monotonic),
        "nonMonotonicEventCoordinates": [row for row in event_monotonic if not row["nonIncreasing"]],
        "maxCpuMediumToFine": {
            key: max((float(detail["cpuConvergence"]["mediumToFine"][key]) for detail in details), default=0.0)
            for key in coordinate_keys
        },
        "maxSIM5MediumToFine": {
            key: max((float(detail["sim5Convergence"]["mediumToFine"][key]) for detail in details), default=0.0)
            for key in coordinate_keys
        },
    }

    gates = {
        "regularCheckpointCoordinates": (
            regular_checkpoint_metrics["maxRAbs"] <= REGULAR_CHECKPOINT_CAP["r"]
            and regular_checkpoint_metrics["maxThetaAbs"] <= REGULAR_CHECKPOINT_CAP["theta"]
            and regular_checkpoint_metrics["maxPhiWrappedAbs"] <= REGULAR_CHECKPOINT_CAP["phi"]
        ),
        "regularEventClass": regular_class,
        "regularEventCoordinates": (
            regular_event_metrics["maxAffineAbs"] <= REGULAR_EVENT_CAP["affine"]
            and regular_event_metrics["maxThetaAbs"] <= REGULAR_EVENT_CAP["theta"]
            and regular_event_metrics["maxPhiWrappedAbs"] <= REGULAR_EVENT_CAP["phi"]
        ),
        "nearCriticalCheckpointCoordinates": (
            critical_checkpoint_metrics["maxRAbs"] <= REGULAR_CHECKPOINT_CAP["r"]
            and critical_checkpoint_metrics["maxThetaAbs"] <= REGULAR_CHECKPOINT_CAP["theta"]
            and critical_checkpoint_metrics["maxPhiWrappedAbs"] <= REGULAR_CHECKPOINT_CAP["phi"]
        ),
        "nearCriticalOutsideDeclaredBand": NEAR_CRITICAL_OFFSET > SEPARATRIX_EXCLUSION_BAND,
        "nearCriticalClass": critical_class and expected_critical,
        "nearCriticalEventCoordinates": (
            critical_metrics["maxAffineAbs"] <= NEAR_CRITICAL_EVENT_CAP["affine"]
            and critical_metrics["maxThetaAbs"] <= NEAR_CRITICAL_EVENT_CAP["theta"]
            and critical_metrics["maxPhiWrappedAbs"] <= NEAR_CRITICAL_EVENT_CAP["phi"]
        ),
        "threeLevelClassStability": convergence_metrics["allLevelClassStable"],
        "checkpointCoordinateConvergenceMonotonic": (
            convergence_metrics["checkpointCoordinateMonotonicCount"]
            == convergence_metrics["checkpointCoordinateCount"]
        ),
        "coordinateDifferenceWithinThreeLevelEnvelope": convergence_metrics["allCoordinatesInsideThreeSigmaEnvelope"],
        "noInvalidOrLimit": all(
            row["status"] not in ("invalid", "limit", "guard_limit")
            for level in LEVELS for row in cpu[level] + sim5[level]
        ),
    }
    failed = []
    for detail in details:
        fine_cmp = detail["comparison"][str(finest)]
        reasons = []
        if not fine_cmp["classMatch"]:
            reasons.append("terminal class mismatch")
        if detail["category"] == "near_critical" and detail["mode"] != "checkpoint" and (
            detail["cpu"][str(finest)]["status"] != detail["initial"]["expectedClass"]
            or detail["sim5"][str(finest)]["status"] != detail["initial"]["expectedClass"]
        ):
            reasons.append("analytic critical-side expectation mismatch")
        if detail["cpu"][str(finest)]["status"] in ("invalid", "limit", "guard_limit") or detail["sim5"][str(finest)]["status"] in ("invalid", "limit"):
            reasons.append("invalid or affine-limit endpoint")
        if not all(entry["passed"] for entry in detail["convergenceEnvelope"].values()):
            reasons.append("coordinate difference exceeds conservative three-level convergence envelope")
        cap = REGULAR_CHECKPOINT_CAP if detail["mode"] == "checkpoint" else (
            REGULAR_EVENT_CAP if detail["category"] == "regular" else NEAR_CRITICAL_EVENT_CAP
        )
        if detail["mode"] == "checkpoint":
            if (
                fine_cmp["rAbs"] > cap["r"] or fine_cmp["thetaAbs"] > cap["theta"]
                or fine_cmp["phiWrappedAbs"] > cap["phi"]
            ):
                reasons.append("checkpoint coordinate hard cap exceeded")
        elif (
            fine_cmp["affineAbs"] > cap["affine"] or fine_cmp["thetaAbs"] > cap["theta"]
            or fine_cmp["phiWrappedAbs"] > cap["phi"]
        ):
            reasons.append("event coordinate hard cap exceeded")
        if reasons:
            failed.append({"name": detail["name"], "reasons": reasons, "fineComparison": fine_cmp})
    scoped_passed = all(gates.values())
    event_coordinate_converged = (
        convergence_metrics["eventCoordinateMonotonicCount"]
        == convergence_metrics["eventCoordinateCount"]
    )
    return {
        "passed": scoped_passed,
        "scientificPromotionPassed": False,
        "scopeResults": {
            "affineTrajectoryCheckpoints": "PASS-SCOPED" if gates["checkpointCoordinateConvergenceMonotonic"] else "FAIL-RUN",
            "terminalEventClasses": "PASS-SCOPED" if gates["threeLevelClassStability"] else "FAIL-RUN",
            "terminalEventCoordinates": "PASS-SCOPED" if event_coordinate_converged else "FAIL-PROMOTION",
            "productionMetalTrajectory": "NOT-RUN",
            "secondExternalTrajectoryCode": "NOT-RUN",
        },
        "promotionBlockers": [
            "event coordinates are not monotonic across every refinement row"
            if not event_coordinate_converged else "event coordinates require an independent hard-cap derivation",
            "actual production Metal float trajectories/endpoints were not exported",
            "Gyoto or grtrans/geokerr trajectory comparison was not run",
            "SIM5 exact a=0 has a removable 0/0, so its unmodified a=1e-12 limit was used",
            "Boyer-Lindquist capture stops at a stretched horizon rather than crossing a regular horizon chart",
        ],
        "gates": gates,
        "regularCheckpoint": regular_checkpoint_metrics,
        "regularEvents": regular_event_metrics,
        "nearCriticalCheckpoints": critical_checkpoint_metrics,
        "nearCriticalEvents": critical_metrics,
        "invariants": invariant_metrics,
        "convergence": convergence_metrics,
        "failedCases": failed,
    }, details


def report_text(metrics: dict[str, Any], manifest: dict[str, Any]) -> str:
    s = metrics["summary"]
    lines = [
        "# Kerr trajectory benchmark: production-equation CPU mirror vs SIM5",
        "",
        f"Result: **{'PASS-SCOPED' if s['passed'] else 'FAIL-RUN'}**",
        f"Scientific promotion: **{'PASS' if s['scientificPromotionPassed'] else 'FAIL-PROMOTION'}**",
        "",
        "This result validates only a binary64 CPU transcription of the production Kerr Hamiltonian RHS and DP45 control against pinned SIM5. It is not a Metal float/GPU endpoint comparison and does not promote the full renderer.",
        "",
        "## Frozen mapping and limits",
        "",
        "- Coordinates: Boyer-Lindquist `(t,r,theta,phi)`, `G=M=c=1`; SIM5 receives `x[2]=cos(theta)`.",
        "- Backward tangent: `q=-k`, normalized by physical photon energy with `q_t/E=+1`, `q_phi/E=-lambda`, `lambda=Lz/E`.",
        "- Signed spins `a=+/-0.9` are passed unchanged to both implementations.",
        "- Exception at exact zero: the project mirror uses `a=0`; unmodified SIM5 uses the declared `a=1e-12` Schwarzschild limit because its connection contains a removable `0/0` at exactly zero.",
        f"- Capture is the stretched-chart surface `r=r_+ + {HORIZON_MARGIN}`; escape is the outward crossing `r={ESCAPE_RADIUS}`.",
        f"- Near-critical offsets are `+/-{NEAR_CRITICAL_OFFSET}` in `|lambda|`, outside the predeclared `+/-{SEPARATRIX_EXCLUSION_BAND}` separatrix exclusion band.",
        "- Event endpoints use within-step linear surface interpolation; chart/event error is reported separately from affine checkpoints.",
        "",
        "## Finest-level metrics",
        "",
        f"- Regular checkpoints: n={s['regularCheckpoint']['count']}, max `|dr|={s['regularCheckpoint']['maxRAbs']:.6e}`, `|dtheta|={s['regularCheckpoint']['maxThetaAbs']:.6e}`, wrapped `|dphi|={s['regularCheckpoint']['maxPhiWrappedAbs']:.6e}`.",
        f"- Regular events: classes {s['regularEvents']['classMatches']}/{s['regularEvents']['count']}, max `|dlambda_aff|={s['regularEvents']['maxAffineAbs']:.6e}`, `|dtheta|={s['regularEvents']['maxThetaAbs']:.6e}`, wrapped `|dphi|={s['regularEvents']['maxPhiWrappedAbs']:.6e}`.",
        f"- Near-critical checkpoints: n={s['nearCriticalCheckpoints']['count']}, max `|dr|={s['nearCriticalCheckpoints']['maxRAbs']:.6e}`, wrapped `|dphi|={s['nearCriticalCheckpoints']['maxPhiWrappedAbs']:.6e}`.",
        f"- Near-critical events: classes {s['nearCriticalEvents']['classMatches']}/{s['nearCriticalEvents']['count']}, analytic-side match={s['nearCriticalEvents']['expectedClassMatchesBoth']}, max `|dlambda_aff|={s['nearCriticalEvents']['maxAffineAbs']:.6e}`, wrapped `|dphi|={s['nearCriticalEvents']['maxPhiWrappedAbs']:.6e}`.",
        f"- Three-level convergence: class-stable={s['convergence']['allLevelClassStable']}, all scored coordinates inside the conservative `3*hypot(max adjacent CPU delta, max adjacent SIM5 delta)` envelope={s['convergence']['allCoordinatesInsideThreeSigmaEnvelope']}, maximum observed/envelope ratio={s['convergence']['maxObservedToEnvelopeRatio']:.6f}.",
        f"- Monotonic refinement: checkpoints {s['convergence']['checkpointCoordinateMonotonicCount']}/{s['convergence']['checkpointCoordinateCount']} coordinate rows; event endpoints {s['convergence']['eventCoordinateMonotonicCount']}/{s['convergence']['eventCoordinateCount']}. Event endpoint coordinates therefore remain a promotion blocker even though classes and hard-cap diagnostics pass.",
        f"- SIM5 invariant maxima: null={s['invariants']['maxSIM5NullAbs']:.6e}, energy drift={s['invariants']['maxSIM5EnergyRelativeDrift']:.6e}, absolute Carter drift `/E^2`={s['invariants']['maxSIM5CarterAbsoluteDriftOverE2']:.6e}.",
        f"- CPU mirror maximum null residual={s['invariants']['maxCPUNullAbs']:.6e}.",
        "",
        "## Gate results",
        "",
    ]
    lines.extend(f"- `{name}`: {'PASS' if passed else 'FAIL'}" for name, passed in s["gates"].items())
    lines += [
        "",
        "## Provenance",
        "",
        f"- SIM5: `{manifest['reference']['commit']}`; raytrace source SHA-256 `{manifest['reference']['sim5raytraceSha256']}`.",
        f"- Compiler: `{manifest['build']['compilerVersion']}`.",
        f"- Production equation file SHA-256: `{manifest['productionBinding']['sha256']}`.",
        "- Full per-case/three-level records are in `geodesic_trajectory_sim5_metrics.json`; build and worktree provenance are in `geodesic_trajectory_sim5_manifest.json`.",
        "",
        "## Remaining promotion blockers",
        "",
    ]
    lines.extend(f"- {blocker}." if not blocker.endswith(".") else f"- {blocker}" for blocker in s["promotionBlockers"])
    if s["failedCases"]:
        lines += ["", "## Failed cases", ""]
        lines.extend(f"- `{row['name']}`: {', '.join(row['reasons'])}" for row in s["failedCases"])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--sim5-root", type=Path, default=DEFAULT_SIM5)
    args = parser.parse_args()
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)

    reference = ensure_sim5(args.sim5_root.resolve())
    binary, build = build_sim5(args.sim5_root.resolve(), out)
    binding = production_binding()
    cases_base = corpus()
    # Every ray receives a fixed-affine checkpoint.  Event cases are separate
    # records so affine and event-surface errors cannot be conflated.
    checkpoints = [
        RayCase(
            name=case.name + "_checkpoint", category=case.category, spin=case.spin,
            mode="checkpoint", state0=case.state0, photon_lambda=case.photon_lambda,
            q0=case.q0, checkpoint_affine=case.checkpoint_affine,
            expected_class=None, critical_relative_offset=case.critical_relative_offset,
            critical_lambda=case.critical_lambda,
            critical_radius=case.critical_radius,
        )
        for case in cases_base
    ]
    cases = checkpoints + cases_base

    cpu: dict[float, list[dict[str, Any]]] = {}
    external: dict[float, list[dict[str, Any]]] = {}
    for level in LEVELS:
        cpu[level] = [cpu_integrate(case, level) for case in cases]
        external[level] = query_sim5(binary, cases, level)

    summary, details = evaluate(cases, cpu, external)
    manifest = {
        "schema": "blackhole.geodesic-trajectory-sim5-manifest.v1",
        "createdUTC": subprocess.run(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"], capture_output=True, text=True, check=True).stdout.strip(),
        "project": project_provenance(),
        "reference": reference,
        "build": build,
        "productionBinding": binding,
        "runtime": {
            "platform": platform.platform(), "machine": platform.machine(),
            "python": sys.version,
        },
        "conventions": {
            "units": "G=M=c=1",
            "chart": "Boyer-Lindquist t,r,theta,phi; SIM5 x[2]=cos(theta)",
            "integrationTangent": "past-directed q=-k",
            "normalization": "q_t/E=+1; q_phi/E=-lambda; lambda=Lz/E of future physical photon",
            "spinMapping": (
                "signed dimensionless a/M passed unchanged for +/-0.9; project a=0 is "
                "compared with unmodified SIM5 a=1e-12 because SIM5 kerr_connection "
                "contains a removable 0/0 at exact zero"
            ),
            "affineMapping": "both tangents normalized by the same physical E at launch",
            "zamoAxes": "+r,+theta,+phi in project initializer; SIM5 receives BL components so its local e_theta=-theta convention is bypassed",
        },
        "limits": {
            "horizonMargin": HORIZON_MARGIN, "escapeRadius": ESCAPE_RADIUS,
            "eventAffineLimit": EVENT_AFFINE_LIMIT,
            "regularCheckpointAffine": CHECKPOINT_AFFINE,
            "nearCriticalCheckpointAffine": NEAR_CRITICAL_CHECKPOINT_AFFINE,
            "nearCriticalRelativeOffset": NEAR_CRITICAL_OFFSET,
            "separatrixExclusionBand": SEPARATRIX_EXCLUSION_BAND,
            "levels": list(LEVELS), "productionTolerance": PRODUCTION_TOL,
            "sim5PrecisionFactor": SIM5_PRECISION_FACTOR,
            "caps": {
                "regularCheckpoint": REGULAR_CHECKPOINT_CAP,
                "regularEvent": REGULAR_EVENT_CAP,
                "nearCriticalEvent": NEAR_CRITICAL_EVENT_CAP,
            },
        },
    }
    metrics = {
        "schema": "blackhole.geodesic-trajectory-sim5-metrics.v1",
        "summary": summary,
        "caseCount": len(cases),
        "eventCaseCount": len(cases_base),
        "checkpointCaseCount": len(checkpoints),
        "levels": list(LEVELS),
        "cases": details,
    }
    manifest_path = out / "geodesic_trajectory_sim5_manifest.json"
    metrics_path = out / "geodesic_trajectory_sim5_metrics.json"
    report_path = out / "GEO_EXT_TRAJ_1_REPORT.md"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    metrics_path.write_text(json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report_path.write_text(report_text(metrics, manifest), encoding="utf-8")
    print(json.dumps({
        "passed": summary["passed"],
        "scientificPromotionPassed": summary["scientificPromotionPassed"],
        "scopeResults": summary["scopeResults"],
        "outDir": str(out),
        "manifest": str(manifest_path), "metrics": str(metrics_path), "report": str(report_path),
        "gates": summary["gates"],
    }, indent=2, sort_keys=True))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
