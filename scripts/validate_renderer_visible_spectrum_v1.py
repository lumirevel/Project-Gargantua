#!/usr/bin/env python3
"""H-P4: compare the renderer's own spectral (visible-band) output.

The NT finite-observer benchmark compares collision primitives (terminal,
radius, g, mu, T_eff) and builds both spectra with one common binary64
radiometry.  It does not test the compose shader that turns those primitives
into radiance.  This validator does, on the raw linear HDR the renderer writes
(`--hdr-intermediate --hdr-out`, float4 linear sRGB, w = 2 on disk pixels):

    RGB(pixel) = clamp0( M_sRGB * sum_{lambda=380..750 nm, step s}
                 B_lambda(g f_col T_eff) f_col^-4 cmf(lambda) dlambda ) * L(mu)

with L(mu) = 0.5 + 0.75 mu (bolometric-linear-v1) and the CIE 1931 2-degree
table read from `Blackhole/Metal/cie_cmf.metalh` (shared data, independent
binary64 code).

For each benchmark run it re-renders the identical command with the HDR output
added.  That selects the lite32 trace + HDR-file route (the film route), which
writes no collision64, so primitives come from the benchmark's own collision64
(hash-checked) and ray identity is gated by an exact HDR disk-mask == hit-mask
match.  It scores three predeclared comparisons:

A  implementation: renderer HDR vs the binary64 formula on the renderer's own
   primitives (same discretization).  Tests the shader arithmetic.
B  end-to-end: renderer HDR vs the binary64 formula on Gyoto geodesic
   primitives (g, mu, radius) and SIM5 T_eff (outer taper), i.e. the external
   pipeline carried into the same colorimetric observable.
C  colorimetry: the binary64 formula at the renderer discretization (5 nm,
   380-750 nm) vs a fine 0.5 nm 380-780 nm integral on the renderer
   primitives.  Measures the band-quadrature / truncation bias.

Band flux of channel c = sum over pixels of Omega_pixel * RGB_c (pinhole pixel
solid angles, same as the benchmark).  No normalization is fitted anywhere.
Thresholds are fixed below before any result and are never relaxed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BENCH_PATH = ROOT / "scripts/benchmark_nt_finite_observer_gyoto_sim5.py"
CMF_PATH = ROOT / "Blackhole/Metal/cie_cmf.metalh"
SCHEMA = "renderer-visible-spectrum-validation-v1"

# Constants used by the shader (`spectrum_visible.metal`) are NOT reused: the
# reference uses CODATA 2018 exact h, c, k.
PLANCK = 6.62607015e-34
LIGHT = 299_792_458.0
BOLTZMANN = 1.380649e-23
XYZ_TO_SRGB = np.array(
    [
        [3.2406, -1.5372, -0.4986],
        [-0.9689, 1.8758, 0.0415],
        [0.0557, -0.2040, 1.0570],
    ],
    dtype=np.float64,
)

THRESHOLDS = {
    # A: shader arithmetic (binary32) vs binary64, same primitives.
    "A_pixelMaxChannelErrorOverPixelMaxChannel": 1.0e-4,
    "A_bandFluxRelative": 1.0e-5,
    # B: end-to-end against Gyoto + SIM5 primitives (the contract's integrated
    # flux cap, applied per visible channel).
    "B_hitMaskMismatchCount": 0,
    "B_bandFluxRelative": 2.0e-3,
    # C: renderer band quadrature vs fine colorimetric integral.
    "C_bandFluxRelative": 2.0e-3,
    # Significance floor for per-pixel A metrics (fraction of the frame's
    # maximum channel value); dimmer pixels are reported, not scored.
    "pixelSignificanceFloorOfFrameMax": 1.0e-6,
}


def load_benchmark() -> Any:
    spec = importlib.util.spec_from_file_location("nt_finite_bench", BENCH_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_cmf_table(path: Path) -> tuple[np.ndarray, np.ndarray]:
    pattern = re.compile(
        r"float3\(\s*([0-9.eE+-]+),\s*([0-9.eE+-]+),\s*([0-9.eE+-]+)\s*\),\s*//\s*(\d+)\s*nm"
    )
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = pattern.search(line)
        if match:
            rows.append(
                (int(match.group(4)), *(float(match.group(i)) for i in (1, 2, 3)))
            )
    table = np.asarray(rows, dtype=np.float64)
    if table.shape != (81, 4) or not np.array_equal(
        table[:, 0], np.arange(380, 785, 5, dtype=np.float64)
    ):
        raise ValueError("CIE table parse failed (expected 81 rows, 380..780 nm)")
    return table[:, 0], table[:, 1:]


def cmf_at(lam_nm: np.ndarray, nodes: np.ndarray, values: np.ndarray) -> np.ndarray:
    out = np.zeros((lam_nm.size, 3), dtype=np.float64)
    inside = (lam_nm >= nodes[0]) & (lam_nm <= nodes[-1])
    for c in range(3):
        out[inside, c] = np.interp(lam_nm[inside], nodes, values[:, c])
    return out


def planck_lambda(lam_m: np.ndarray, temperature: np.ndarray) -> np.ndarray:
    """Spectral radiance B_lambda [W m^-2 sr^-1 m^-1], shape (pixels, lambdas)."""
    lam = lam_m[None, :]
    t = temperature[:, None]
    x = PLANCK * LIGHT / (lam * BOLTZMANN * t)
    return 2.0 * PLANCK * LIGHT**2 / lam**5 / np.expm1(np.minimum(x, 700.0))


def visible_rgb(
    temperature_observed: np.ndarray,
    color_dilution: float,
    mu: np.ndarray,
    lam_nm: np.ndarray,
    dlam_nm: np.ndarray,
    nodes: np.ndarray,
    values: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (clamped RGB, unclamped RGB) per pixel."""
    cmf = cmf_at(lam_nm, nodes, values)
    weights = cmf * (dlam_nm * 1.0e-9)[:, None]
    radiance = planck_lambda(lam_nm * 1.0e-9, temperature_observed) * color_dilution
    xyz = radiance @ weights
    rgb = xyz @ XYZ_TO_SRGB.T
    limb = 0.5 + 0.75 * np.clip(mu, 0.0, 1.0)
    unclamped = rgb * limb[:, None]
    return np.maximum(rgb, 0.0) * limb[:, None], unclamped


def renderer_grid(step_nm: float) -> tuple[np.ndarray, np.ndarray]:
    # Shader loop: for (lam = 380; lam <= 750.001; lam += step), binary32.
    lam = []
    value = np.float32(380.0)
    step = np.float32(step_nm)
    while value <= np.float32(750.001):
        lam.append(float(value))
        value = np.float32(value + step)
    lam_arr = np.asarray(lam, dtype=np.float64)
    return lam_arr, np.full(lam_arr.size, float(step_nm))


def fine_grid() -> tuple[np.ndarray, np.ndarray]:
    lam = np.arange(380.0, 780.0 + 1e-9, 0.5)
    weights = np.full(lam.size, 0.5)
    weights[0] = weights[-1] = 0.25  # trapezoid
    return lam, weights


def band_flux(rgb: np.ndarray, omega: np.ndarray) -> np.ndarray:
    return np.sum(rgb * omega[:, None], axis=0)


def relative(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.abs(a - b) / np.maximum(np.abs(b), 1e-300)


def run_one(
    bench: Any,
    run_id: str,
    production: dict[str, Any],
    external: dict[str, Any],
    binary: Path,
    out_dir: Path,
    nodes: np.ndarray,
    values: np.ndarray,
    r_in_m: float,
    timeout: float,
) -> dict[str, Any]:
    run_dir = out_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    command = list(production["command"])
    collision = run_dir / "collisions.bin"
    image = run_dir / "preview.png"
    hdr = run_dir / "raw.hdr.f32"
    for flag, value in (("--output", collision), ("--image-out", image)):
        command[command.index(flag) + 1] = str(value)
    if Path(command[0]).resolve() != binary.resolve():
        raise ValueError("benchmark command used a different binary")
    command += ["--hdr-intermediate", "--hdr-out", str(hdr)]
    env = dict(os.environ)
    env.pop("BH_METALLIB_PATH", None)
    completed = subprocess.run(
        command, cwd=str(ROOT), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
    )
    (run_dir / "renderer.log").write_text(
        completed.stdout + "\n--- stderr ---\n" + completed.stderr, encoding="utf-8"
    )
    if completed.returncode != 0:
        raise RuntimeError(f"{run_id}: renderer failed ({completed.returncode})")

    width, height = int(production["width"]), int(production["height"])
    # `--hdr-intermediate` selects the lite32 trace + HDR-file route (the film
    # route) and writes no collision64.  Primitives therefore come from the
    # benchmark's own collision64 (hash-checked), and the ray identity gate is
    # an exact disk-mask == hit-mask match below.  Classic vs ClassicLite
    # rounding differences are part of comparison A.
    benchmark_collision = Path(production["collision64"])
    collision_sha = sha256_file(benchmark_collision)
    collision_intact = collision_sha == production["collision64SHA256"]
    trace_path = next(
        (line.split("=", 1)[1] for line in completed.stdout.splitlines()
         if line.startswith("trace path=")),
        "unknown",
    )
    metadata = json.loads(Path(str(benchmark_collision) + ".json").read_text())
    records = np.fromfile(benchmark_collision, dtype=bench.COLLISION_DTYPE)
    hit = records["hit"] == 1
    g_r = records["v_disk"][:, 0].astype(np.float64)
    mu_r = -records["direct_world"][:, 3].astype(np.float64) - 1.0
    teff_r = records["temperature"].astype(np.float64)

    raw = np.fromfile(hdr, dtype="<f4")
    if raw.size != width * height * 4:
        raise RuntimeError(f"{run_id}: HDR size {raw.size} != {width * height * 4}")
    raw = raw.reshape(height, width, 4)
    orientation = None
    mismatch_by_orientation = {}
    for name, candidate in (("same", raw), ("flipped", raw[::-1])):
        disk = candidate.reshape(-1, 4)[:, 3] == 2.0
        mismatch_by_orientation[name] = int(np.count_nonzero(disk != hit))
        if mismatch_by_orientation[name] == 0 and orientation is None:
            orientation, raw_flat = name, candidate.reshape(-1, 4)
    same_rays = collision_intact and orientation is not None
    if orientation is None:
        raise RuntimeError(
            f"{run_id}: HDR disk mask != collision hit mask {mismatch_by_orientation}"
        )
    hdr_rgb = raw_flat[hit, :3].astype(np.float64)

    color_factor = float(metadata["diskColorFactor"])
    f_col = max(color_factor, 1.0)
    dilution = 1.0 if f_col <= 1.0 else f_col**-4
    step_nm = 5.0
    lam_r, w_r = renderer_grid(step_nm)
    lam_f, w_f = fine_grid()
    omega = bench.pixel_solid_angles(width, height, float(metadata["fov"])).reshape(-1)[hit]

    t_obs_r = np.maximum(teff_r[hit] * f_col * g_r[hit], 1.0)
    ref_a, ref_a_unclamped = visible_rgb(t_obs_r, dilution, mu_r[hit], lam_r, w_r, nodes, values)
    fine_c, _ = visible_rgb(t_obs_r, dilution, mu_r[hit], lam_f, w_f, nodes, values)

    # External primitives: Gyoto geodesics + SIM5 one-face flux with taper.
    gyoto_rows = bench.parse_gyoto_rows(Path(external["gyoto"]["stdout"]).read_text())
    sim5_rows = bench.parse_sim5_rows(Path(external["sim5"]["stdout"]).read_text())
    status = np.asarray([row["status"] for row in gyoto_rows])
    hit_x = status == 1
    radius_x = np.asarray([row["eventRadiusM"] for row in gyoto_rows])
    g_x = np.asarray([row["gFactor"] for row in gyoto_rows])
    mu_x = np.asarray([row["muEmit"] for row in gyoto_rows])
    r_out_m = 2.0 * float(metadata["rcp"])
    flux = np.asarray([row["fluxErgCmMinus2SMinus1"] for row in sim5_rows]) * bench.SIM5_CGS_TO_SI_FLUX
    teff_x = np.zeros(width * height)
    teff_x[hit_x] = (flux * bench.outer_taper(radius_x[hit_x], r_in_m, r_out_m) / bench.SIGMA_SB) ** 0.25
    mask_mismatch = int(np.count_nonzero(hit_x != hit))
    if mask_mismatch == 0:
        t_obs_x = np.maximum(teff_x[hit] * f_col * g_x[hit], 1.0)
        ref_b, _ = visible_rgb(t_obs_x, dilution, mu_x[hit], lam_r, w_r, nodes, values)
    else:
        ref_b = None

    pixel_max = np.max(ref_a, axis=1)
    significant = pixel_max > THRESHOLDS["pixelSignificanceFloorOfFrameMax"] * float(np.max(pixel_max))
    a_pixel = np.max(np.abs(hdr_rgb - ref_a), axis=1)[significant] / pixel_max[significant]
    flux_hdr = band_flux(hdr_rgb, omega)
    flux_a = band_flux(ref_a, omega)
    flux_c = band_flux(fine_c, omega)
    result: dict[str, Any] = {
        "width": width,
        "height": height,
        "hitCount": int(np.count_nonzero(hit)),
        "collision64SHA256": collision_sha,
        "benchmarkCollision64SHA256": production["collision64SHA256"],
        "benchmarkCollisionIntact": collision_intact,
        "hdrTracePath": trace_path,
        "hdrDiskMaskMismatchByOrientation": mismatch_by_orientation,
        "sameRaysAsBenchmark": same_rays,
        "hdrSHA256": sha256_file(hdr),
        "hdrRowOrientationVsCollision": orientation,
        "spectralStepNm": step_nm,
        "rendererWavelengthCount": int(lam_r.size),
        "colorFactor": f_col,
        "negativeChannelPixelsBeforeClamp": int(np.count_nonzero(np.any(ref_a_unclamped < 0.0, axis=1))),
        "bandFluxRendererHDR": flux_hdr.tolist(),
        "bandFluxReferenceA": flux_a.tolist(),
        "bandFluxFineColorimetryC": flux_c.tolist(),
        "A": {
            "significantPixels": int(np.count_nonzero(significant)),
            "pixelMaxChannelErrorOverPixelMax": float(np.max(a_pixel)) if a_pixel.size else math.nan,
            "pixelP99": float(np.quantile(a_pixel, 0.99)) if a_pixel.size else math.nan,
            "bandFluxRelative": relative(flux_hdr, flux_a).tolist(),
        },
        "C": {
            "bandFluxRelative": relative(flux_a, flux_c).tolist(),
            "pixelMaxLuminanceRelativeDiagnostic": float(np.max(relative(
                ref_a @ np.array([0.2126, 0.7152, 0.0722]),
                np.maximum(fine_c @ np.array([0.2126, 0.7152, 0.0722]), 1e-300),
            ))),
        },
    }
    result["A"]["passed"] = bool(
        a_pixel.size > 0
        and result["A"]["pixelMaxChannelErrorOverPixelMax"]
        <= THRESHOLDS["A_pixelMaxChannelErrorOverPixelMaxChannel"]
        and max(result["A"]["bandFluxRelative"]) <= THRESHOLDS["A_bandFluxRelative"]
    )
    result["C"]["passed"] = bool(
        max(result["C"]["bandFluxRelative"]) <= THRESHOLDS["C_bandFluxRelative"]
    )
    if ref_b is not None:
        flux_b = band_flux(ref_b, omega)
        lum = np.array([0.2126, 0.7152, 0.0722])
        result["B"] = {
            "hitMaskMismatchCount": mask_mismatch,
            "bandFluxExternal": flux_b.tolist(),
            "bandFluxRelative": relative(flux_hdr, flux_b).tolist(),
            "pixelLuminanceRelativeDiagnostic": {
                "max": float(np.max(relative(hdr_rgb @ lum, np.maximum(ref_b @ lum, 1e-300)))),
                "p99": float(np.quantile(relative(hdr_rgb @ lum, np.maximum(ref_b @ lum, 1e-300)), 0.99)),
                "scored": False,
            },
        }
        result["B"]["passed"] = bool(
            max(result["B"]["bandFluxRelative"]) <= THRESHOLDS["B_bandFluxRelative"]
        )
    else:
        result["B"] = {"hitMaskMismatchCount": mask_mismatch, "passed": False}
    result["passed"] = bool(
        same_rays and result["A"]["passed"] and result["B"]["passed"] and result["C"]["passed"]
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--benchmark-report", type=Path, required=True,
                        help="frozen benchmark or case-run report with fullComparison")
    parser.add_argument("--runs", default="pixel_fine,pixel_convergence_fine")
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--expected-binary-sha256", required=True)
    parser.add_argument("--expected-metallib-sha256", required=True)
    parser.add_argument("--expected-pair-manifest-sha256", required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--r-in-m", type=float, default=6.0)
    parser.add_argument("--render-timeout", type=float, default=900.0)
    args = parser.parse_args()

    bench = load_benchmark()
    product = bench.renderer_product_state(
        args.binary,
        expected_binary_sha256=args.expected_binary_sha256,
        expected_metallib_sha256=args.expected_metallib_sha256,
        expected_manifest_sha256=args.expected_pair_manifest_sha256,
    )
    report = json.loads(args.benchmark_report.read_text())
    full = report["fullComparison"]
    if not full.get("executed") or not full.get("passed"):
        raise SystemExit("benchmark report did not pass; nothing to extend")
    nodes, values = load_cmf_table(CMF_PATH)
    args.out_dir.mkdir(parents=True, exist_ok=False)
    runs: dict[str, Any] = {}
    failure = None
    try:
        for run_id in [item for item in args.runs.split(",") if item]:
            runs[run_id] = run_one(
                bench, run_id,
                full["productionRuns"][run_id], full["externalRuns"][run_id],
                Path(product["binary"]), args.out_dir, nodes, values,
                args.r_in_m, args.render_timeout,
            )
    except Exception as error:
        failure = {"type": type(error).__name__, "message": str(error)}
    passed = failure is None and bool(runs) and all(r["passed"] for r in runs.values())
    out = {
        "schema": SCHEMA,
        "generatedUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PASS-RENDERER-VISIBLE-SPECTRUM" if passed else "FAIL-RENDERER-VISIBLE-SPECTRUM",
        "passed": passed,
        "productionRendererSpectrumCompared": bool(runs) and failure is None,
        "normalizationFitted": False,
        "thresholds": THRESHOLDS,
        "benchmarkReport": str(args.benchmark_report),
        "benchmarkReportSHA256": sha256_file(args.benchmark_report),
        "benchmarkStatus": report.get("status"),
        "cmfTable": str(CMF_PATH),
        "cmfTableSHA256": sha256_file(CMF_PATH),
        "validatorSHA256": sha256_file(Path(__file__).resolve()),
        "rendererProduct": {
            "binarySHA256": args.expected_binary_sha256,
            "metallibSHA256": args.expected_metallib_sha256,
            "pairManifestSHA256": args.expected_pair_manifest_sha256,
        },
        "runs": runs,
        "failure": failure,
    }
    path = args.out_dir / "renderer_visible_spectrum_validation.json"
    path.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {
        "status": out["status"],
        "report": str(path),
        "reportSHA256": sha256_file(path),
        "runs": {
            key: {
                "sameRays": value["sameRaysAsBenchmark"],
                "A": [value["A"]["pixelMaxChannelErrorOverPixelMax"], max(value["A"]["bandFluxRelative"])],
                "B": max(value["B"].get("bandFluxRelative", [math.nan])),
                "C": max(value["C"]["bandFluxRelative"]),
                "passed": value["passed"],
            }
            for key, value in runs.items()
        },
        "failure": failure,
    }
    print(json.dumps(summary, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
