#!/usr/bin/env python3
"""HERO-1 gate H-L3: the film fluctuation preserves the layer-1 mean.

Layer 2 multiplies the NT one-face flux by F = exp(sigma dn - sigma^2 vn / 2)
(`comp_mri_eddy_flux_factor_v1`).  The contract requires, on the HERO-1
frame (Schwarzschild, r_in = 6 M, r_out = 300 M, sigma = 0.8, disk time of
the frame):

L3a  azimuthal mean of F per radius = 1 within its sampling error;
L3b  bolometric source luminance of layer 2 = layer 1 within its sampling
     error;
L3c  the renderer's layer-2 frame applies that F: the raw HDR at each disk
     pixel equals the binary64 visible-band radiance with T -> T F^(1/4),
     from the pixel's own collision record (r, phi, emission time ct, g, mu).

Sampling error is measured, not assumed: the same ring statistic is
evaluated at N_T independent epochs spread over many field generations, and
its standard deviation across epochs is the sampling error of one epoch.

The field is evaluated with the binary64 port in
`Blackhole/scripts/validate_mri_eddy_field_v1.py` (Schwarzschild a = 0,
r_in = 6 M, mdot 0.1, eta from the scene).  L3c checks that the port and
the shader agree on the actual frame, so L3a/L3b speak for the frame.
Thresholds are fixed below before any run.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


layers = load("hero1_layers", ROOT / "scripts/validate_hero1_layers_v1.py")
field = load("mri_eddy_field", ROOT / "Blackhole/scripts/validate_mri_eddy_field_v1.py")
bench = load("nt_finite_bench", ROOT / "scripts/benchmark_nt_finite_observer_gyoto_sim5.py")
hp4 = load("hp4_visible", ROOT / "scripts/validate_renderer_visible_spectrum_v1.py")

SIGMA = 0.8
R_IN_M = 6.0
R_OUT_M = 300.0
MDOT = 0.1
ETA = 0.057190958417936644
SPIN = 0.0
THRESHOLDS = {
    # L3a: |<F>_phi(r, t_frame) - 1| <= 4 * SE(r) at every radius bin, and the
    # epoch-ensemble mean of the ring mean within 4 * SE(r) / sqrt(N_T).
    "L3a_sigmaMultiple": 4.0,
    # L3b: |L2/L1 - 1| <= 4 * SE_L (frame epoch) and ensemble mean within
    # 4 * SE_L / sqrt(N_T).
    "L3b_sigmaMultiple": 4.0,
    # L3c: renderer layer-2 HDR vs binary64 with the port's F (luminance).
    "L3c_pixelLuminanceRelativeP99": 1.0e-3,
    "L3c_pixelLuminanceRelativeMax": 1.0e-2,
    "L3c_significanceFloorOfFrameMax": 1.0e-6,
}
RADIUS_BINS = 48          # log-spaced ring radii in (r_in, r_out)
PHI_SAMPLES = 4096        # resolves |m| <= k_cut <= 80 with margin
N_EPOCHS = 64             # independent epochs for the sampling error
EPOCH_SPAN_M = 4.0e6      # >> field lifetime at r_out (~1.6e4 M)


def nt_flux_shape(r: np.ndarray) -> np.ndarray:
    """Schwarzschild NT one-face flux shape (Page-Thorne, a = 0), times the
    renderer's outer 20 % smoothstep taper.  Normalization cancels in L2/L1."""
    x = np.sqrt(r)
    x0 = math.sqrt(R_IN_M)
    x3 = math.sqrt(3.0)
    # vanishes as (x - x0)^2 at the ISCO (zero torque)
    f = (x - x0 + 0.5 * x3 * np.log(((x + x3) * (x0 - x3)) / ((x - x3) * (x0 + x3))))
    shape = np.maximum(f, 0.0) / (r**2.5 * (r - 3.0))  # ~ F_NT(r) up to constants
    return shape * bench.outer_taper(r, R_IN_M, R_OUT_M)


def ring_means(r: np.ndarray, t: float) -> np.ndarray:
    phi = np.linspace(-np.pi, np.pi, PHI_SAMPLES, endpoint=False)
    rr, pp = np.meshgrid(r, phi, indexing="ij")
    F, _, _ = field.flux_factor(rr, pp, np.full(rr.shape, t), a=SPIN, sigma=SIGMA,
                                rInM=R_IN_M, mdot=MDOT, eta=ETA)
    return F.mean(axis=1)


def luminance_ratio(r: np.ndarray, ring: np.ndarray, weights: np.ndarray) -> float:
    return float(np.sum(weights * ring) / np.sum(weights))


def render(repo: Path, out: Path, name: str, args: list[str], w: int, h: int, hdr: bool) -> dict:
    png = out / f"{name}.png"
    cmd = [str(repo / "Blackhole" / "run_pipeline.sh"), "--no-build", *layers.SCENE, *args,
           "--width", str(w), "--height", str(h), "--output", str(png)]
    target = out / (f"{name}.hdr.f32" if hdr else f"{name}.collisions.bin")
    cmd += (["--hdr-intermediate", "--hdr-out", str(target)] if hdr
            else ["--collisions-out", str(target)])
    log = out / f"{name}.log"
    with log.open("w") as handle:
        rc = subprocess.run(cmd, cwd=repo, stdout=handle, stderr=subprocess.STDOUT).returncode
    if rc != 0:
        raise SystemExit(f"{name}: render failed (exit {rc}), see {log}")
    return {"path": target, "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "meta": json.loads(Path(str(target) + ".json").read_text())}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=360)
    args = ap.parse_args()
    if not os.environ.get("BH_DERIVED_DATA_PATH"):
        raise SystemExit("set BH_DERIVED_DATA_PATH to an isolated build")
    args.out_dir.mkdir(parents=True, exist_ok=False)
    W, H = args.width, args.height
    film = layers.FILM_BASE + ["--disk-turbulence", str(SIGMA)] + layers.LIMB

    hdr_run = render(args.repo, args.out_dir, "film_sigma08", film, W, H, hdr=True)
    col_run = render(args.repo, args.out_dir, "film_sigma08", film, W, H, hdr=False)
    meta = col_run["meta"]
    records = np.fromfile(col_run["path"], dtype=bench.COLLISION_DTYPE)
    if records.size != W * H:
        raise SystemExit("collision64 size mismatch")
    hit = records["hit"] == 1
    rs_m = float(meta["observerRgMeters"]) * 2.0
    r_m = 2.0 * records["emit_r_norm"].astype(np.float64)
    phi = records["emit_phi"].astype(np.float64)
    # Field epoch as the shader forms it (disk_mri_eddy_field_v1):
    # tM = 2 sqrt(2) * diskFlowTime + ct / M, ct the (negative) retarded
    # coordinate time of the emission event.
    t_m = (2.8284271247 * float(meta["diskFlowTime"])
           + records["ct"].astype(np.float64) / (0.5 * rs_m))
    g = records["v_disk"][:, 0].astype(np.float64)
    mu = -records["direct_world"][:, 3].astype(np.float64) - 1.0
    teff = records["temperature"].astype(np.float64)
    scene_checks = {
        "sigma": float(meta.get("diskTurbulence", math.nan)) == SIGMA,
        "rcp": float(meta.get("rcp", math.nan)) * 2.0 == R_OUT_M,
        "spin": float(meta.get("spin", math.nan)) == SPIN,
        "mdot": abs(float(meta.get("diskMdotEdd", math.nan)) - MDOT) <= 2e-8,
        "eta": abs(float(meta.get("diskRadiativeEfficiency", math.nan)) - ETA) <= 2e-8,
        "realismProfile": meta.get("realismProfile"),
        "thinLimbLaw": meta.get("thinLimbLaw"),
    }
    t_frame = float(np.median(t_m[hit]))

    # --- L3a / L3b ----------------------------------------------------------
    edges = np.geomspace(R_IN_M * 1.02, R_OUT_M * 0.98, RADIUS_BINS + 1)
    r_ring = np.sqrt(edges[:-1] * edges[1:])
    area = (edges[1:] ** 2 - edges[:-1] ** 2) * np.pi / np.sqrt(1.0 - 2.0 / r_ring)
    lum_w = area * nt_flux_shape(r_ring)
    frame_ring = ring_means(r_ring, t_frame)
    frame_lum = luminance_ratio(r_ring, frame_ring, lum_w)
    epochs = np.linspace(-0.5 * EPOCH_SPAN_M, 0.5 * EPOCH_SPAN_M, N_EPOCHS) + 0.37 * math.pi
    ens = np.array([ring_means(r_ring, t) for t in epochs])
    ens_lum = np.array([luminance_ratio(r_ring, row, lum_w) for row in ens])
    se_ring = ens.std(axis=0, ddof=1)
    se_lum = float(ens_lum.std(ddof=1))
    k_a, k_b = THRESHOLDS["L3a_sigmaMultiple"], THRESHOLDS["L3b_sigmaMultiple"]
    l3a_frame = np.abs(frame_ring - 1.0) <= k_a * se_ring
    l3a_ens = np.abs(ens.mean(axis=0) - 1.0) <= k_a * se_ring / math.sqrt(N_EPOCHS)
    l3a = {
        "radiiM": r_ring.tolist(),
        "frameRingMean": frame_ring.tolist(),
        "samplingErrorPerEpoch": se_ring.tolist(),
        "frameZ": ((frame_ring - 1.0) / se_ring).tolist(),
        "ensembleMean": ens.mean(axis=0).tolist(),
        "ensembleZ": ((ens.mean(axis=0) - 1.0) / (se_ring / math.sqrt(N_EPOCHS))).tolist(),
        "frameBinsPassed": int(l3a_frame.sum()),
        "ensembleBinsPassed": int(l3a_ens.sum()),
        "bins": RADIUS_BINS,
        "passed": bool(l3a_frame.all() and l3a_ens.all()),
    }
    l3b = {
        "frameLuminanceRatio": frame_lum,
        "samplingErrorPerEpoch": se_lum,
        "frameZ": (frame_lum - 1.0) / se_lum,
        "ensembleMeanRatio": float(ens_lum.mean()),
        "ensembleZ": (float(ens_lum.mean()) - 1.0) / (se_lum / math.sqrt(N_EPOCHS)),
        "passed": bool(abs(frame_lum - 1.0) <= k_b * se_lum
                       and abs(float(ens_lum.mean()) - 1.0) <= k_b * se_lum / math.sqrt(N_EPOCHS)),
    }

    # --- L3c: renderer frame applies the port's F ---------------------------
    raw = np.fromfile(hdr_run["path"], "<f4").reshape(H, W, 4)
    orientation = None
    for name, cand in (("same", raw), ("flipped", raw[::-1])):
        if np.array_equal(cand.reshape(-1, 4)[:, 3] == 2.0, hit):
            orientation, flat = name, cand.reshape(-1, 4)
            break
    if orientation is None:
        l3c = {"passed": False, "reason": "HDR disk mask != collision hit mask"}
    else:
        F_hit, _, _ = field.flux_factor(r_m[hit], phi[hit], t_m[hit], a=SPIN, sigma=SIGMA,
                                        rInM=R_IN_M, mdot=MDOT, eta=ETA)
        nodes, values = hp4.load_cmf_table(hp4.CMF_PATH)
        lam, wts = hp4.renderer_grid(5.0)
        t_obs = np.maximum(teff[hit] * F_hit ** 0.25 * g[hit], 1.0)
        ref, _ = hp4.visible_rgb(t_obs, 1.0, mu[hit], lam, wts, nodes, values)
        lum = np.array([0.2126, 0.7152, 0.0722])
        ref_l = ref @ lum
        got_l = flat[hit, :3].astype(np.float64) @ lum
        sig = ref_l > THRESHOLDS["L3c_significanceFloorOfFrameMax"] * float(ref_l.max())
        rel = np.abs(got_l[sig] - ref_l[sig]) / ref_l[sig]
        p99, mx = float(np.quantile(rel, 0.99)), float(rel.max())
        band = float(abs(np.sum(got_l) / np.sum(ref_l) - 1.0))
        l3c = {
            "hdrOrientation": orientation,
            "diskPixels": int(hit.sum()),
            "significantPixels": int(sig.sum()),
            "pixelLuminanceRelativeP99": p99,
            "pixelLuminanceRelativeMax": mx,
            "frameLuminanceSumRelative": band,
            "fRange": [float(F_hit.min()), float(F_hit.max())],
            "passed": bool(p99 <= THRESHOLDS["L3c_pixelLuminanceRelativeP99"]
                           and mx <= THRESHOLDS["L3c_pixelLuminanceRelativeMax"]),
        }

    passed = (l3a["passed"] and l3b["passed"] and l3c["passed"]
              and all(v for k, v in scene_checks.items() if isinstance(v, bool)))
    report = {
        "schema": "hero1-mean-preservation-v1",
        "generatedUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "contract": "docs/realism/16_hero1_scene_contract_v1.md",
        "verdict": "PASS" if passed else "FAIL",
        "thresholds": THRESHOLDS,
        "sampling": {"radiusBins": RADIUS_BINS, "phiSamples": PHI_SAMPLES,
                     "epochs": N_EPOCHS, "epochSpanM": EPOCH_SPAN_M},
        "scene": layers.SCENE, "film": film, "resolution": [W, H],
        "sceneChecks": scene_checks,
        "frameEpochM": t_frame,
        "frameEpochSpreadM": [float(np.min(t_m[hit])), float(np.max(t_m[hit]))],
        "renders": {"hdr": {"path": str(hdr_run["path"]), "sha256": hdr_run["sha256"]},
                    "collision64": {"path": str(col_run["path"]), "sha256": col_run["sha256"]}},
        "H-L3a": l3a, "H-L3b": l3b, "H-L3c": l3c,
        "validatorSHA256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    path = args.out_dir / "report.json"
    path.write_text(json.dumps(report, indent=2))
    print(json.dumps({
        "verdict": report["verdict"],
        "sceneChecks": scene_checks,
        "L3a": [l3a["passed"], l3a["frameBinsPassed"], l3a["ensembleBinsPassed"],
                float(np.max(np.abs(l3a["frameZ"]))), float(np.max(np.abs(l3a["ensembleZ"])))],
        "L3b": [l3b["passed"], l3b["frameLuminanceRatio"], l3b["samplingErrorPerEpoch"],
                l3b["ensembleMeanRatio"]],
        "L3c": {k: v for k, v in l3c.items() if k not in ("hdrOrientation",)},
        "report": str(path),
        "reportSHA256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }, indent=1))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
