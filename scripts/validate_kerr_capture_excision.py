#!/usr/bin/env python3
"""Validate the production Kerr capture-excision conditioning bracket.

This is a terminal-class gate, not a near-horizon trajectory-invariant
promotion.  It builds the real safe/precise Release Metal renderer at the production
default ``32 * epsilon_h`` and at validation-only lower factors 8 and 16, executes
the same MRI camera rays in settled and fast profiles, and independently checks
the conserved radial-potential no-turn certificate in binary64 and pinned SIM5.

The lower-factor builds expose the current binary32/BL conditioning floor.
Factors 16 and 32 must have identical complete terminal
maps.  Calling this a three-level trajectory convergence test would be wrong:
lower-factor near-horizon BL null residuals are reported, not promoted.
"""
from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import argparse
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "Blackhole.xcodeproj"
RUN_PIPELINE = ROOT / "Blackhole" / "run_pipeline.sh"
VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
BUNDLE_RT = ROOT / "Blackhole" / "Metal" / "Bundle" / "ray_bundle.metal"
VOLUME_COMMIT = ROOT / "Blackhole" / "Metal" / "VolumeTransport" / "commit.metal"
PARAMS_PACKING = ROOT / "Blackhole" / "Sources" / "Params" / "ParamsBuilderPacking.swift"
RENDER_OUTPUTS = ROOT / "Blackhole" / "Sources" / "Render" / "Core" / "RenderOutputs.swift"
MRI_MANIFEST = ROOT / "data" / "mri" / "atlas_stack" / "manifest.json"
SIM5_COMMIT = "0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3"
SIM5_URL = "https://github.com/mbursa/sim5.git"
SIM5_SOURCE_ARCHIVE_SHA256 = "104eb6955c0fd3e1c12b41edc60ffd16b731ae8ba22cc0f9eaad02b5ed7888dd"
SIM5_LOCAL_GIT_ARCHIVE_SHA256 = "ad78cc7443f164e140f7c4e37b12aadfa1baa7d76ea755928d288e5cec7669d4"
FLOAT_EPS = 2.0 ** -23
_EPS_MATCH = __import__("re").search(
    r"\beps\s*:\s*([0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+))\s*,",
    PARAMS_PACKING.read_text(encoding="utf-8"),
)
if _EPS_MATCH is None:
    raise RuntimeError(f"cannot audit packed horizon-padding epsilon in {PARAMS_PACKING}")
HORIZON_PADDING_EPSILON = float(_EPS_MATCH.group(1))
SPIN = 0.6
HORIZON = 1.0 + math.sqrt(1.0 - SPIN * SPIN)
OBSERVER_THETA = 1.2722193002700806
STATUS_NAMES = (
    "unset", "diskHit", "horizonCapture", "outerEscape",
    "invalidState", "stepLimit", "adaptiveRejectLimit",
)
FROZEN_WIDTH = 144
FROZEN_HEIGHT = 80
FROZEN_RELEASE_LEDGERS = {
    # Declared independently of the render performed by this validator.  Keep
    # every validation factor explicit even while the ledgers agree: deleting
    # or changing one factor must require an intentional corpus update.
    8: {
        "unset": 0, "diskHit": 6266, "horizonCapture": 565,
        "outerEscape": 4689, "invalidState": 0, "stepLimit": 0,
        "adaptiveRejectLimit": 0,
    },
    16: {
        "unset": 0, "diskHit": 6266, "horizonCapture": 565,
        "outerEscape": 4689, "invalidState": 0, "stepLimit": 0,
        "adaptiveRejectLimit": 0,
    },
    32: {
        "unset": 0, "diskHit": 6266, "horizonCapture": 565,
        "outerEscape": 4689, "invalidState": 0, "stepLimit": 0,
        "adaptiveRejectLimit": 0,
    },
}


SIM5_MINIMAL = r'''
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
#include "src/sim5kerr.c"
#include "src/sim5kerr-geod.c"
'''


SIM5_HARNESS = r'''
#include <math.h>
#include <stdio.h>
#include "src/sim5lib.h"

int main(void) {
  int index;
  double lambda, q;
  const double spin = 0.6;
  const double incl = 1.2722193002700806;
  const double horizon = 1.8;
  while (scanf("%d %lf %lf", &index, &lambda, &q) == 3) {
    double alpha = -lambda / sin(incl);
    double beta2 = q - cos(incl)*cos(incl) * (alpha*alpha - spin*spin);
    geodesic g;
    int error = 0;
    int ok = 0;
    if (beta2 >= 0.0 && isfinite(beta2)) {
      ok = geodesic_init_inf(incl, spin, alpha, sqrt(beta2), &g, &error);
    }
    int captured = ok && isfinite(g.rp) && g.rp <= horizon * (1.0 + 1e-12);
    printf("%d %d %d %d %d %.17e %.17e %.17e %.17e\n",
           index, ok, error, ok ? g.type : -1, captured,
           ok ? g.l : NAN, ok ? g.q : NAN, ok ? g.rp : NAN, beta2);
  }
  return 0;
}
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=Path("/private/tmp/bh_kerr_capture_excision"))
    parser.add_argument("--derived-root", type=Path, default=Path("/private/tmp/bh_kerr_capture_excision_dd"))
    parser.add_argument("--sim5-root", type=Path, default=Path("/private/tmp/sim5-blackhole-benchmark-clean"))
    parser.add_argument("--width", type=int, default=144)
    parser.add_argument("--height", type=int, default=80)
    parser.add_argument("--no-build", action="store_true")
    return parser.parse_args()


def run(command: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=ROOT, text=True, check=True, **kwargs)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def git_archive_sha256(repo: Path, revision: str) -> str:
    completed = subprocess.run(
        ["git", "archive", "--format=tar", revision], cwd=repo,
        capture_output=True, check=True,
    )
    return hashlib.sha256(completed.stdout).hexdigest()


def stage_xcode_project(out_dir: Path) -> Path:
    """Copy only the project wrapper outside File Provider coordination.

    Source files remain the authoritative workspace files through a directory
    symlink.  This avoids a macOS File Provider read-claim stall on the
    ``.xcodeproj`` wrapper without making a second source checkout.
    """
    shadow_root = out_dir / "xcode_shadow"
    shadow_project = shadow_root / PROJECT.name
    shadow_root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        PROJECT, shadow_project, dirs_exist_ok=True,
        copy_function=shutil.copyfile,
    )
    source_link = shadow_root / "Blackhole"
    if not source_link.exists() and not source_link.is_symlink():
        source_link.symlink_to(ROOT / "Blackhole", target_is_directory=True)
    return shadow_project


def ensure_sim5(root: Path) -> dict[str, Any]:
    if not root.exists():
        run(["git", "clone", "--no-checkout", SIM5_URL, str(root)], capture_output=True)
        run(["git", "-C", str(root), "checkout", "--detach", SIM5_COMMIT], capture_output=True)
    if not (root / ".git").is_dir():
        raise RuntimeError(f"SIM5 path is not a git checkout: {root}")
    commit = run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True).stdout.strip()
    dirty = run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True).stdout.strip()
    remote = run(["git", "-C", str(root), "remote", "get-url", "origin"], capture_output=True).stdout.strip()
    archive_hash = git_archive_sha256(root, commit)
    if commit != SIM5_COMMIT or dirty or archive_hash != SIM5_LOCAL_GIT_ARCHIVE_SHA256:
        raise RuntimeError(
            "SIM5 checkout does not match the pinned pristine source: "
            f"commit={commit} dirty={dirty!r} archive={archive_hash}"
        )
    return {
        "url": SIM5_URL,
        "remote": remote,
        "commit": commit,
        "checkout": str(root),
        "worktreeDirty": False,
        "localGitArchiveSHA256": archive_hash,
        "expectedLocalGitArchiveSHA256": SIM5_LOCAL_GIT_ARCHIVE_SHA256,
        "documentedDownloadedSourceArchiveSHA256": SIM5_SOURCE_ARCHIVE_SHA256,
    }


def build_variant(
    factor: int,
    derived: Path,
    out_dir: Path,
    project: Path,
    no_build: bool,
) -> dict[str, Any]:
    binary = derived / "Build/Products/Release/Blackhole"
    command = [
        "xcodebuild", "-project", str(project), "-scheme", "Blackhole",
        "-configuration", "Release", "-derivedDataPath", str(derived),
    ]
    validation_only = factor != 32
    if validation_only:
        command.append(
            "MTL_PREPROCESSOR_DEFINITIONS=$(inherited) "
            f"BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE={factor}.0"
        )
    command.append("build")
    log = out_dir / f"build_factor_{factor}.log"
    if not no_build:
        with log.open("w", encoding="utf-8") as handle:
            run(command, stdout=handle, stderr=subprocess.STDOUT)
    if not binary.is_file():
        raise RuntimeError(f"missing factor-{factor} binary: {binary}")
    return {
        "factor": factor,
        "validationOnlyMacroOverride": validation_only,
        "command": command,
        "log": str(log),
        "binary": str(binary),
        "binarySHA256": sha256(binary),
    }


def render_variant(
    factor: int,
    profile: str,
    h: float,
    max_steps: int,
    derived: Path,
    out_dir: Path,
    atlas: Path,
    manifest: Path,
    width: int,
    height: int,
) -> dict[str, Any]:
    case_dir = out_dir / f"factor_{factor}" / profile
    case_dir.mkdir(parents=True, exist_ok=True)
    collisions = case_dir / "collisions.bin"
    image = case_dir / "frame.ppm"
    command = [
        "bash", str(RUN_PIPELINE),
        "--source-model", "mri-shearing-box-disk-v1",
        "--disk-atlas", str(atlas),
        "--disk-atlas-stack", str(manifest),
        "--quality", "preview", "--width", str(width), "--height", str(height),
        "--ssaa", "1", "--maxSteps", str(max_steps), "--h", str(h),
        "--kerr-chart", "bl",  # BL-integrator contract; KS is the render default
        "--metric", "kerr", "--spin", str(SPIN),
        "--camX", "0", "--camY", "-18.0", "--camZ", "5.54",
        "--fov", "58", "--roll", "0", "--presentation", "eye",
        "--camera-model", "eye", "--realism-profile", "mri-shearing-box-data-v1",
        "--look", "realistic", "--eye-photometric", "auto",
        "--collisions-out", str(collisions), "--output", str(image), "--no-build",
    ]
    env = os.environ.copy()
    env.update({
        "BH_DERIVED_DATA_PATH": str(derived),
        "BH_BUILD_CONFIGURATION": "Release",
        "BH_ETA_RELAY": "none",
    })
    env.pop("BH_ALLOW_PREVIEW_FAST_MATH", None)
    start = time.perf_counter()
    completed = run(command, env=env, capture_output=True)
    elapsed = time.perf_counter() - start
    (case_dir / "command.json").write_text(json.dumps(command, indent=2), encoding="utf-8")
    (case_dir / "stdout.log").write_text(completed.stdout + completed.stderr, encoding="utf-8")
    parsed = parse_collisions(collisions, width, height)
    metadata = json.loads(Path(str(collisions) + ".json").read_text(encoding="utf-8"))
    parsed.update({
        "profile": profile,
        "h": h,
        "maxSteps": max_steps,
        "seconds": elapsed,
        "collisions": str(collisions),
        "collisionSHA256": sha256(collisions),
        "image": str(image),
        "imageSHA256": sha256(image),
        "metadata": str(collisions) + ".json",
        "metadataMetalMathMode": metadata.get("metalMathMode"),
        "metadataKerrHorizonPaddingEpsilon": metadata.get("kerrHorizonPaddingEpsilon"),
        "metadataKerrCaptureExcisionProductionDefaultFactor": metadata.get(
            "kerrCaptureExcisionProductionDefaultFactor"
        ),
        "metadataKerrCaptureExcisionProductionPolicy": metadata.get(
            "kerrCaptureExcisionProductionPolicy"
        ),
    })
    return parsed


def parse_collisions(path: Path, width: int, height: int) -> dict[str, Any]:
    metadata = json.loads(Path(str(path) + ".json").read_text(encoding="utf-8"))
    stride = int(metadata["collisionStride"])
    payload = path.read_bytes()
    if stride != 64 or len(payload) != width * height * stride:
        raise ValueError(f"unexpected collision shape/stride: {path}")
    statuses: list[int] = []
    hits: list[int] = []
    telemetry: list[dict[str, Any]] = []
    fmt = "<IffI4f4fffff"
    for index in range(width * height):
        values = struct.unpack_from(fmt, payload, index * stride)
        hit, r_m, theta, status = int(values[0]), values[1], values[2], int(values[3])
        tail = values[4:]
        hits.append(hit)
        statuses.append(status)
        if status in (2, 6):
            telemetry.append({
                "x": index % width, "y": index // width, "hit": hit,
                "status": status, "rM": r_m, "theta": theta,
                "lastAttemptedHM": tail[0], "lastEmbeddedError": tail[1],
                "maxScaledNullResidual": tail[2], "rejectedTrials": tail[3],
                "photonLzOverE": tail[7], "carterQOverE2": tail[8],
                "rOverEscape": tail[9], "acceptedSteps": tail[10],
                "affineSpanM": tail[11],
            })
    counts = {name: statuses.count(index) for index, name in enumerate(STATUS_NAMES)}
    return {
        "statuses": statuses,
        "hits": hits,
        "statusMapSHA256": hashlib.sha256(bytes(statuses)).hexdigest(),
        "counts": counts,
        "telemetry": telemetry,
    }


def read_ppm(path: Path) -> bytes:
    data = path.read_bytes()
    index = 0
    tokens: list[bytes] = []
    while len(tokens) < 4:
        while index < len(data) and data[index] in b" \t\r\n":
            index += 1
        start = index
        while index < len(data) and data[index] not in b" \t\r\n":
            index += 1
        tokens.append(data[start:index])
    while index < len(data) and data[index] in b" \t\r\n":
        index += 1
    if tokens[0] != b"P6" or tokens[3] != b"255":
        raise ValueError(f"unsupported PPM: {path}")
    expected = int(tokens[1]) * int(tokens[2]) * 3
    if len(data) - index != expected:
        raise ValueError(f"wrong PPM payload: {path}")
    return data[index:]


def nrmse(left: Path, right: Path) -> float:
    a, b = read_ppm(left), read_ppm(right)
    if len(a) != len(b):
        return math.inf
    signal = sum(value * value for value in a)
    error = sum((x - y) * (x - y) for x, y in zip(a, b))
    return math.sqrt(error / max(signal, 1))


def float32_adjacent(value: float, upward: bool) -> float:
    bits = struct.unpack("<I", struct.pack("<f", value))[0]
    if math.isnan(value):
        return value
    if value == 0.0:
        return struct.unpack("<f", struct.pack("<I", 1 if upward else 0x80000001))[0]
    bits += 1 if ((value > 0.0) == upward) else -1
    return struct.unpack("<f", struct.pack("<I", bits))[0]


def radial_certificate(r: float, lam: float, q: float) -> dict[str, float | bool]:
    separation = q + (lam - SPIN) ** 2
    a_hi = r * r + SPIN * SPIN - SPIN * lam
    a_lo = HORIZON * HORIZON + SPIN * SPIN - SPIN * lam
    delta = r * r - 2.0 * r + SPIN * SPIN
    potential = a_hi * a_hi - delta * separation
    derivative = 4.0 * r * max(abs(a_hi), abs(a_lo)) + (
        2.0 * max(abs(r - 1.0), abs(HORIZON - 1.0)) * separation
    )
    interval = r - HORIZON
    scale = max(a_hi * a_hi + abs(delta * separation), 1.0)
    roundoff = 64.0 * FLOAT_EPS * scale
    lower = potential - derivative * interval - roundoff
    return {
        "passed": all(map(math.isfinite, (potential, derivative, interval, lower)))
            and separation >= 0.0 and interval > 0.0 and lower > 0.0,
        "potential": potential,
        "derivativeBound": derivative,
        "intervalM": interval,
        "roundoffMargin64FloatEpsilon": roundoff,
        "certifiedLowerBound": lower,
        "marginRatio": potential / max(derivative * interval + roundoff, 1.0e-300),
    }


def ulp_envelope(row: dict[str, Any]) -> dict[str, Any]:
    r = float(row["rM"])
    lam = float(row["photonLzOverE"])
    q = float(row["carterQOverE2"])
    r_values = (float32_adjacent(r, False), r, float32_adjacent(r, True))
    l_values = (float32_adjacent(lam, False), lam, float32_adjacent(lam, True))
    q_values = (float32_adjacent(q, False), q, float32_adjacent(q, True))
    corners = [radial_certificate(rv, lv, qv) for rv in r_values for lv in l_values for qv in q_values]
    return {
        "passed": all(bool(item["passed"]) for item in corners),
        "cornerCount": len(corners),
        "minCertifiedLowerBound": min(float(item["certifiedLowerBound"]) for item in corners),
        "minMarginRatio": min(float(item["marginRatio"]) for item in corners),
        "rULP": max(abs(r_values[0] - r), abs(r_values[2] - r)),
        "lambdaULP": max(abs(l_values[0] - lam), abs(l_values[2] - lam)),
        "qULP": max(abs(q_values[0] - q), abs(q_values[2] - q)),
    }


def build_sim5(root: Path, out_dir: Path) -> dict[str, Any]:
    provenance = ensure_sim5(root)
    clang = shutil.which("clang")
    if not clang:
        raise RuntimeError("clang is required for the pinned SIM5 gate")
    minimal, harness = out_dir / "sim5_minimal.c", out_dir / "sim5_harness.c"
    obj, binary = out_dir / "sim5_minimal.o", out_dir / "sim5_capture_class"
    minimal.write_text(SIM5_MINIMAL, encoding="utf-8")
    harness.write_text(SIM5_HARNESS, encoding="utf-8")
    common = [
        clang, "-O2", "-std=gnu11", "-fno-fast-math", "-ffp-contract=off",
        "-I", str(root), "-I", str(root / "src"),
    ]
    compile_command = [*common, "-fgnu89-inline", "-c", str(minimal), "-o", str(obj)]
    link_command = [*common, str(harness), str(obj), "-lm", "-o", str(binary)]
    run(compile_command, capture_output=True)
    run(link_command, capture_output=True)
    return {
        **provenance,
        "minimalSHA256": sha256(minimal), "harnessSHA256": sha256(harness),
        "binary": str(binary), "binarySHA256": sha256(binary),
        "compileCommand": compile_command, "linkCommand": link_command,
    }


def run_sim5(build: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    unique: dict[tuple[int, int], dict[str, Any]] = {}
    for row in rows:
        key = (
            struct.unpack("<I", struct.pack("<f", float(row["photonLzOverE"])))[0],
            struct.unpack("<I", struct.pack("<f", float(row["carterQOverE2"])))[0],
        )
        unique.setdefault(key, row)
    ordered = list(unique.values())
    payload = "".join(
        f"{index} {row['photonLzOverE']:.17g} {row['carterQOverE2']:.17g}\n"
        for index, row in enumerate(ordered)
    )
    completed = subprocess.run(
        [str(build["binary"])], input=payload, text=True,
        capture_output=True, check=True, cwd=ROOT,
    )
    output: list[dict[str, Any]] = []
    for line in completed.stdout.splitlines():
        fields = line.split()
        if len(fields) != 9:
            raise RuntimeError(f"bad SIM5 output: {line}")
        index, ok, error, kind, captured = map(int, fields[:5])
        l_out, q_out, rp, beta2 = map(float, fields[5:])
        source = ordered[index]
        output.append({
            "index": index, "ok": bool(ok), "error": error, "type": kind,
            "captured": bool(captured), "turningRadiusM": rp, "beta2": beta2,
            "lambdaAbsError": abs(l_out - float(source["photonLzOverE"])),
            "qAbsError": abs(q_out - float(source["carterQOverE2"])),
        })
    return {
        "inputUniqueRayCount": len(ordered), "outputRayCount": len(output),
        "allPublicInitializersSucceeded": len(output) == len(ordered) and all(row["ok"] for row in output),
        "allClassifiedCaptured": len(output) == len(ordered) and all(row["captured"] for row in output),
        "maxLambdaAbsError": max((row["lambdaAbsError"] for row in output), default=math.inf),
        "maxQAbsError": max((row["qAbsError"] for row in output), default=math.inf),
        "rows": output,
    }


def source_audit() -> dict[str, bool]:
    trace = read_source(VOLUME_RT)
    bundle = BUNDLE_RT.read_text(encoding="utf-8")
    commit = VOLUME_COMMIT.read_text(encoding="utf-8")
    packing = PARAMS_PACKING.read_text(encoding="utf-8")
    outputs = RENDER_OUTPUTS.read_text(encoding="utf-8")
    return {
        "packed_horizon_padding_epsilon_is_declared_1e_minus_5": (
            HORIZON_PADDING_EPSILON == 1.0e-5
            and _EPS_MATCH is not None
            and _EPS_MATCH.group(0) in packing
        ),
        "production_default_factor_is_32_times_declared_horizon_padding": (
            "#define BH_KERR_CAPTURE_EXCISION_EPS_MULTIPLE 32.0" in trace
        ),
        "render_metadata_discloses_epsilon_and_production_default_not_active_override": all(
            token in outputs
            for token in (
                "kerrHorizonPaddingEpsilon: 1.0e-5",
                "kerrCaptureExcisionProductionDefaultFactor: 32.0",
                "validation-only Metal macro overrides are recorded by benchmark manifest",
            )
        ),
        "certified_excision_reaches_surface_thick_volume_reference_and_bundle": (
            trace.count("trace_kerr_certified_capture_excision(") >= 5
            and "trace_kerr_certified_capture_excision(" in bundle
        ),
        "post_step_horizon_boundary_cannot_bypass_certificate": (
            trace.count("trace_kerr_horizon_boundary_status(") == 7
            and trace.count("trialHorizonStatus == RayTerminalStatusInvalidState") == 3
            and "trace_kerr_horizon_boundary_status(" in bundle
            and "trialHorizonStatus == RayTerminalStatusInvalidState" in bundle
            and "state.r <= horizonGeom * (1.0 + P.eps)" not in trace.replace(
                "state.r <= horizonGeom * (1.0 + P.eps)))", ""
            )
            and "RayTerminalStatusHorizonCapture : RayTerminalStatusInvalidState" in trace
        ),
        "failure_to_capture_heuristic_removed": "trace_kerr_last_finite_capture" not in trace,
        "bundle_never_accepts_over_tolerance_hmin_trial": "errNorm <= tol || hStep <= hMin" not in bundle,
        "bundle_uses_shared_strict_adaptive_controller": "trace_kerr_adaptive_step(" in bundle,
        "volume_partial_transfer_commit_is_terminal_gated": trace.count("bool physicalTerminal =") >= 2,
        "volume_hit_preserves_radial_terminal": "info.terminalStatus = RayTerminalStatusDiskHit" not in commit,
    }


def main() -> None:
    args = parse_args()
    if (args.width, args.height) != (FROZEN_WIDTH, FROZEN_HEIGHT):
        raise SystemExit(
            f"frozen capture corpus requires {FROZEN_WIDTH}x{FROZEN_HEIGHT}; "
            f"got {args.width}x{args.height}"
        )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    build_project = stage_xcode_project(args.out_dir)
    manifest_payload = json.loads(MRI_MANIFEST.read_text(encoding="utf-8"))
    frames = manifest_payload.get("frames", [])
    if not frames or not isinstance(frames[0].get("path"), str):
        raise SystemExit(f"MRI manifest has no first frame: {MRI_MANIFEST}")
    atlas = MRI_MANIFEST.parent / frames[0]["path"]
    if not atlas.is_file():
        raise SystemExit(f"MRI manifest first frame is missing: {atlas}")
    builds: dict[int, dict[str, Any]] = {}
    cases: dict[int, dict[str, dict[str, Any]]] = {}
    profiles = {"settled": (0.02, 1600), "fast": (0.08, 400)}
    for factor in (8, 16, 32):
        derived = Path(f"{args.derived_root}_factor{factor}")
        builds[factor] = build_variant(
            factor, derived, args.out_dir, build_project, args.no_build
        )
        cases[factor] = {}
        for profile, (h, steps) in profiles.items():
            cases[factor][profile] = render_variant(
                factor, profile, h, steps, derived, args.out_dir,
                atlas, MRI_MANIFEST,
                args.width, args.height,
            )

    proof_rows: list[dict[str, Any]] = []
    for factor in (8, 16, 32):
        for profile in profiles:
            for row in cases[factor][profile]["telemetry"]:
                if row["status"] in (2, 6):
                    row_copy = dict(row)
                    row_copy.update({"factor": factor, "profile": profile})
                    row_copy["binary64"] = radial_certificate(
                        float(row["rM"]), float(row["photonLzOverE"]),
                        float(row["carterQOverE2"]),
                    )
                    row_copy["binary32InputULPEnvelope"] = ulp_envelope(row)
                    proof_rows.append(row_copy)

    sim5_build = build_sim5(args.sim5_root, args.out_dir)
    sim5 = run_sim5(sim5_build, proof_rows)
    audits = source_audit()
    failure_names = ("unset", "invalidState", "stepLimit", "adaptiveRejectLimit")
    factor8_failure_counts = {
        name: sum(cases[8][profile]["counts"][name] for profile in profiles)
        for name in failure_names
    }
    factor8_failure_total = sum(factor8_failure_counts.values())
    factor8_adaptive_rejects = factor8_failure_counts["adaptiveRejectLimit"]
    factor16_failures = sum(
        cases[16][profile]["counts"][name]
        for profile in profiles for name in ("unset", "invalidState", "stepLimit", "adaptiveRejectLimit")
    )
    factor32_failures = sum(
        cases[32][profile]["counts"][name]
        for profile in profiles for name in ("unset", "invalidState", "stepLimit", "adaptiveRejectLimit")
    )
    comparisons = {
        "factor16SettledFastTerminalMapExact": cases[16]["settled"]["statuses"] == cases[16]["fast"]["statuses"],
        "factor32SettledFastTerminalMapExact": cases[32]["settled"]["statuses"] == cases[32]["fast"]["statuses"],
        "factor16To32SettledTerminalMapExact": cases[16]["settled"]["statuses"] == cases[32]["settled"]["statuses"],
        "factor16To32FastTerminalMapExact": cases[16]["fast"]["statuses"] == cases[32]["fast"]["statuses"],
        "factor16SettledFastDisplayNRMSE": nrmse(
            Path(cases[16]["settled"]["image"]), Path(cases[16]["fast"]["image"])
        ),
        "factor16To32SettledDisplayNRMSE": nrmse(
            Path(cases[16]["settled"]["image"]), Path(cases[32]["settled"]["image"])
        ),
    }
    gates = {
        **audits,
        "all_status_ledgers_sum_to_frozen_pixel_count": all(
            sum(cases[factor][profile]["counts"].values()) == FROZEN_WIDTH * FROZEN_HEIGHT
            for factor in (8, 16, 32) for profile in profiles
        ),
        "all_release_factors_match_predeclared_frozen_ledgers": all(
            cases[factor][profile]["counts"] == FROZEN_RELEASE_LEDGERS[factor]
            for factor in (8, 16, 32) for profile in profiles
        ),
        "factor8_terminal_ledger_complete": factor8_failure_total == 0,
        "factor16_terminal_ledger_complete": factor16_failures == 0,
        "factor32_terminal_ledger_complete": factor32_failures == 0,
        "factor16_32_terminal_plateau_exact": all(
            comparisons[key] for key in comparisons if key.endswith("TerminalMapExact")
        ),
        "factor16_fast_settled_display_nrmse_bounded": comparisons["factor16SettledFastDisplayNRMSE"] <= 1.0e-3,
        "factor16_32_display_nrmse_bounded": comparisons["factor16To32SettledDisplayNRMSE"] <= 1.0e-3,
        "all_binary64_no_turn_certificates_pass": all(bool(row["binary64"]["passed"]) for row in proof_rows),
        "all_lz_q_r_float32_ulp_envelopes_pass": all(
            bool(row["binary32InputULPEnvelope"]["passed"]) for row in proof_rows
        ),
        "pinned_sim5_public_geodesic_initializers_pass": sim5["allPublicInitializersSucceeded"],
        "pinned_sim5_classifies_every_proof_ray_captured": sim5["allClassifiedCaptured"],
        "sim5_constants_match_collision_telemetry": (
            sim5["maxLambdaAbsError"] <= 2.0e-12 and sim5["maxQAbsError"] <= 2.0e-12
        ),
        "release_variants_declare_safe_precise_math": all(
            cases[factor][profile]["metadataMetalMathMode"] == "safe-precise"
            for factor in (8, 16, 32) for profile in profiles
        ),
        "runtime_metadata_matches_packed_epsilon_and_production_default": all(
            cases[factor][profile]["metadataKerrHorizonPaddingEpsilon"]
                == HORIZON_PADDING_EPSILON
            and cases[factor][profile]["metadataKerrCaptureExcisionProductionDefaultFactor"]
                == 32.0
            and "validation-only Metal macro overrides" in str(
                cases[factor][profile]["metadataKerrCaptureExcisionProductionPolicy"]
            )
            for factor in (8, 16, 32) for profile in profiles
        ),
    }
    for factor in cases:
        for profile in cases[factor]:
            cases[factor][profile].pop("statuses", None)
            cases[factor][profile].pop("hits", None)
    report = {
        "schema": "blackhole.kerr-capture-excision.v1",
        "passed": all(gates.values()),
        "claimScope": "Kerr terminal capture classification only; near-horizon BL trajectory invariants remain unpromoted",
        "coordinateChart": "Boyer-Lindquist outside a certified radial-potential excision surface",
        "surfaceFormula": "r_excision = r_+ * (1 + factor * epsilon_h)",
        "declaredHorizonPaddingEpsilon": HORIZON_PADDING_EPSILON,
        "productionDefaultFactor": 32,
        "frozenResolution": [FROZEN_WIDTH, FROZEN_HEIGHT],
        "frozenReleaseLedgersDeclaredBeforeRun": FROZEN_RELEASE_LEDGERS,
        "roundoffMargin": "64 * FLT_EPSILON * radial-potential term scale; distinct from epsilon_h",
        "conditioningBracket": "safe-precise Release factors 8, 16, and 32 share an exact frozen terminal-map plateau; production uses the predeclared factor-32 binary32 BL conditioning boundary",
        "factor8FailureCounts": factor8_failure_counts,
        "sourceProvenance": {
            "mriManifest": str(MRI_MANIFEST),
            "mriManifestSHA256": sha256(MRI_MANIFEST),
            "mriFirstFrame": str(atlas),
            "mriFirstFrameSHA256": sha256(atlas),
            "paramsPacking": str(PARAMS_PACKING),
            "paramsPackingSHA256": sha256(PARAMS_PACKING),
            "packedEpsilonToken": _EPS_MATCH.group(0),
            "volumeRT": str(VOLUME_RT),
            "volumeRTSHA256": sha256(VOLUME_RT),
            "volumeRTFragmentSha256": trace_fragment_hashes(VOLUME_RT),
            "rayBundle": str(BUNDLE_RT),
            "rayBundleSHA256": sha256(BUNDLE_RT),
            "volumeCommit": str(VOLUME_COMMIT),
            "volumeCommitSHA256": sha256(VOLUME_COMMIT),
            "renderOutputs": str(RENDER_OUTPUTS),
            "renderOutputsSHA256": sha256(RENDER_OUTPUTS),
        },
        "gates": gates,
        "builds": builds,
        "cases": cases,
        "comparisons": comparisons,
        "binary64AndULPProof": {
            "rowCount": len(proof_rows),
            "minMarginRatio": min(float(row["binary64"]["marginRatio"]) for row in proof_rows),
            "minULPEnvelopeMarginRatio": min(
                float(row["binary32InputULPEnvelope"]["minMarginRatio"]) for row in proof_rows
            ),
            "rows": proof_rows,
        },
        "sim5Build": sim5_build,
        "sim5": sim5,
        "risks": [
            "The frozen corpus has an exact terminal-map plateau at factors 8, 16, and 32, but the signed extreme-spin trajectory invariant exceeds its cap at factor 16; production therefore uses the predeclared factor-32 conditioning boundary.",
            "Scaled near-horizon null residual telemetry is retained; this gate does not promote the BL trajectory inside the excision surface.",
            "The excision proof certifies radial no-turn capture, not radiative-transfer completeness for unfinished source models.",
        ],
    }
    report_path = args.out_dir / "kerr_capture_excision_metrics.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({
        "passed": report["passed"],
        "failedGates": [name for name, passed in gates.items() if not passed],
        "factor8AdaptiveRejects": factor8_adaptive_rejects,
        "factor16Failures": factor16_failures,
        "factor32Failures": factor32_failures,
        "sim5RayCount": sim5["inputUniqueRayCount"],
        "report": str(report_path),
    }, indent=2, sort_keys=True))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
