#!/usr/bin/env python3
"""HERO-1 film frame: compose a look from a fixed raw HDR and record it.

Gates (docs/realism/16_hero1_scene_contract_v1.md, film finish line):

H-F1  the raw HDR radiance is byte-identical before and after every compose
      (sha256 recorded before and after; the run fails if it changes).
H-F2  the observer model is named: camera model/profile, ISO, shutter,
      f-number, exposure mode, EV offset and the resolved exposure, read back
      from the compose exposure record, plus the raw-layer identity (mass,
      limb law, fluctuation) from the raw HDR metadata.
H-F3  diagnostics for the chosen look:
        raw_log_luminance.png   log10 luminance of the raw HDR (disk pixels)
        tone_mapped_no_glare.png  same look, PSF/flare/diffraction/DOF/noise off
        glare_only.png          positive display difference final - no_glare (x4)
        exposure_histogram.png  log10 luminance histogram of the compose input
        final.png               the film frame
      and a shadow check: horizon-capture pixels (raw w = -2) must be black
      (<= 1/255) in tone_mapped_no_glare.

--ssaa s (1, 2, 4): the raw HDR is s times the output size per axis (a film
render with --ssaa s writes it so); compose resolves every raw pixel by its
own terminal code, shades it and averages the s x s block (the pipeline's
--ssaa compose).  The PSF sigma is given in output pixels and multiplied by
s for the compose, which works in raw pixels.  Orientation uses the block
majority of the disk mask; the shadow check uses blocks that are captured in
every sub-pixel.

Compose is interpreter-only; nothing here re-renders the raw HDR.

Usage (system python with numpy + PIL):
  BH_DERIVED_DATA_PATH=<dd> /usr/bin/python3 scripts/compose_hero1_film_v1.py \
      --repo <checkout> --raw <film>.hdr.f32 --out-dir /private/tmp/hero1_film \
      --exposure-ev -0.5
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

TERMINAL_DISK = 2.0
TERMINAL_CAPTURED = -2.0
# Linear sRGB -> relative luminance (the raw HDR is linear sRGB from CIE XYZ).
LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float64)
NO_GLARE = ["--camera-psf-sigma", "0", "--camera-flare", "0", "--camera-diffraction", "0",
            "--camera-dof-strength", "0", "--camera-read-noise", "0", "--camera-shot-noise", "0"]
RAW_IDENTITY_KEYS = ["observerMassSolar", "visibleBhMass", "thinLimbLaw", "realismProfile",
                     "diskTurbulence", "diskFlowTime", "roll", "width", "height", "backgroundMode"]
EXPOSURE_KEYS = ["cameraModel", "cameraProfile", "cameraISO", "cameraShutterSeconds",
                 "cameraFNumber", "cameraReadNoise", "cameraShotNoise", "exposureMode",
                 "exposureEV", "exposureDriver", "highQuantile", "resolvedExposure",
                 "resolvedExposureEV", "look", "presentationMode", "layer", "version"]


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def compose(repo: Path, raw: Path, out: Path, w: int, h: int, args: list[str]) -> dict:
    cmd = [str(repo / "Blackhole" / "run_pipeline.sh"), "--no-build", "--compose-hdr-in", str(raw),
           "--width", str(w), "--height", str(h), *args, "--output", str(out)]
    with out.with_suffix(".log").open("w") as f:
        rc = subprocess.run(cmd, cwd=repo, stdout=f, stderr=subprocess.STDOUT).returncode
    if rc != 0:
        raise SystemExit(f"compose failed (exit {rc}): {out.with_suffix('.log')}")
    rec = json.loads(Path(str(out) + ".exposure_debug.json").read_text())
    return {"args": args, "png": out.name, "pngSha256": sha256(out),
            "exposure": {k: rec.get(k) for k in EXPOSURE_KEYS}}


def load_rgb(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("RGB"), dtype=np.int16)


def save_rgb(p: Path, rgb: np.ndarray) -> None:
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB").save(p)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", type=Path, required=True)
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, default=Path("/private/tmp/hero1_film"))
    ap.add_argument("--presentation", default="camera-rendered")
    ap.add_argument("--look", default="hdr")
    ap.add_argument("--background", default="stars")
    ap.add_argument("--exposure-ev", type=float, default=0.0)
    ap.add_argument("--camera-flare", type=float, default=0.25)
    ap.add_argument("--camera-psf-sigma", type=float, default=1.2)
    ap.add_argument("--camera-diffraction", type=float, default=0.5)
    # Declared background layer (H-F4); None keeps the renderer default.
    ap.add_argument("--ssaa", type=int, default=1, choices=(1, 2, 4))
    ap.add_argument("--ssaa-integrate", default="display", choices=("display", "linear"),
                    help="combine the ssaa samples as shaded values (display) or as irradiance (linear, doc 18)")
    ap.add_argument("--bg-star-density", type=float, default=None)
    ap.add_argument("--bg-star-strength", type=float, default=None)
    ap.add_argument("--bg-nebula-strength", type=float, default=None)
    ap.add_argument("--sky-catalog", type=Path, default=None,
                    help="sky-star-catalog-v1 .bin (catalog starfield instead of the hash starfield)")
    ap.add_argument("--sky-catalog-gain", type=float, default=None)
    a = ap.parse_args()
    if not os.environ.get("BH_DERIVED_DATA_PATH"):
        raise SystemExit("set BH_DERIVED_DATA_PATH to an isolated build")
    out = a.out_dir
    out.mkdir(parents=True, exist_ok=True)

    raw_meta = json.loads(Path(str(a.raw) + ".json").read_text())
    RW, RH = int(raw_meta["width"]), int(raw_meta["height"])
    S = a.ssaa
    if RW % S or RH % S:
        raise SystemExit(f"raw {RW}x{RH} is not a multiple of --ssaa {S}")
    W, H = RW // S, RH // S
    raw_sha_before = sha256(a.raw)

    # The compose camera is the traced camera: its pixel angle sets the lensed
    # starfield magnification and the glare angular scale.
    look = ["--fov", repr(float(raw_meta["fov"])),
            "--presentation", a.presentation, "--look", a.look, "--background", a.background,
            "--exposure-ev", repr(a.exposure_ev)]
    for flag, val in (("--bg-star-density", a.bg_star_density), ("--bg-star-strength", a.bg_star_strength),
                      ("--bg-nebula-strength", a.bg_nebula_strength)):
        if val is not None:
            look += [flag, repr(val)]
    if a.sky_catalog is not None:
        look += ["--sky-catalog", str(a.sky_catalog)]
        if a.sky_catalog_gain is not None:
            look += ["--sky-catalog-gain", repr(a.sky_catalog_gain)]
    glare = ["--camera-flare", repr(a.camera_flare), "--camera-psf-sigma", repr(a.camera_psf_sigma * S),
             "--camera-diffraction", repr(a.camera_diffraction)]
    if S > 1:
        look += ["--ssaa", str(S), "--ssaa-integrate", a.ssaa_integrate]
    final = compose(a.repo, a.raw, out / "final.png", W, H, look + glare)
    no_glare = compose(a.repo, a.raw, out / "tone_mapped_no_glare.png", W, H, look + NO_GLARE)

    raw_sha_after = sha256(a.raw)

    # Raw HDR: rows are stored bottom-up relative to the PNG; pick the
    # orientation from the data (disk mask vs lit no-glare pixels) and record it.
    hdr = np.fromfile(a.raw, "<f4").reshape(RH, RW, 4)
    term = hdr[..., 3]
    ng = load_rgb(out / "tone_mapped_no_glare.png")
    fin = load_rgb(out / "final.png")
    lit = ng.max(-1) > 0

    def blocks(m: np.ndarray) -> np.ndarray:  # (H, W, S*S) sub-pixel view
        return m.reshape(H, S, W, S).transpose(0, 2, 1, 3).reshape(H, W, S * S)

    disk_full = term == TERMINAL_DISK
    disk = blocks(disk_full).mean(-1) >= 0.5
    agree = {flip: float(((disk[::-1] if flip else disk) == lit).mean()) for flip in (False, True)}
    flip = agree[True] > agree[False]
    orient = (lambda m: m[::-1]) if flip else (lambda m: m)

    # H-F3 raw log-luminance (disk pixels only, display-mapped over the p0.1..max range).
    Y = (hdr[..., :3].astype(np.float64) @ LUMA)
    logY = np.full(Y.shape, np.nan)
    pos = disk_full & (Y > 0)
    logY[pos] = np.log10(Y[pos])
    lo, hi = np.nanpercentile(logY, 0.1), np.nanmax(logY)
    v = np.where(pos, np.clip((logY - lo) / max(hi - lo, 1e-9), 0, 1), 0.0)
    save_rgb(out / "raw_log_luminance.png", orient(np.repeat((v * 255)[..., None], 3, -1)))

    # Glare-only proxy (display space; glare redistributes, so record both signs).
    delta = fin - ng
    save_rgb(out / "glare_only.png", np.maximum(delta, 0) * 4)
    pos_l = np.maximum(delta, 0) @ LUMA / 255.0
    neg_l = np.maximum(-delta, 0) @ LUMA / 255.0

    # Exposure histogram of the compose input (w >= 0 only, as compose does).
    valid = term >= 0
    hist, edges = np.histogram(np.log10(np.maximum(Y[valid], 1e-30)), bins=64)
    hist_img = Image.new("RGB", (640, 220), (18, 18, 18))
    d = ImageDraw.Draw(hist_img)
    m = max(hist.max(), 1)
    for i, c in enumerate(hist):
        x0 = 10 + i * 9.7
        d.rectangle([x0, 200 - 180 * c / m, x0 + 8, 200], fill=(200, 200, 200))
    d.text((10, 204), f"log10 Y  {edges[0]:.2f} .. {edges[-1]:.2f}", fill=(230, 230, 230))
    hist_img.save(out / "exposure_histogram.png")

    # Shadow check (the 3b571e0 compose fix): captures are black without glare.
    cap = orient(blocks(term == TERMINAL_CAPTURED).all(-1))
    shadow = {"capturedPixels": int(cap.sum()),
              "noGlareMax": int(ng[cap].max()) if cap.any() else None,
              "noGlareMean": float(ng[cap].mean()) if cap.any() else None,
              "finalMean": float(fin[cap].mean()) if cap.any() else None}
    shadow_ok = (not cap.any()) or shadow["noGlareMax"] <= 1

    # Contact sheet.
    tiles = ["raw_log_luminance", "tone_mapped_no_glare", "glare_only", "final"]
    sheet = Image.new("RGB", (2 * 480, 2 * 294), (20, 20, 20))
    for i, t in enumerate(tiles):
        im = Image.open(out / f"{t}.png").convert("RGB").resize((480, 270))
        x, y = (i % 2) * 480, (i // 2) * 294
        sheet.paste(im, (x, y + 24))
        ImageDraw.Draw(sheet).text((x + 6, y + 6), t, fill=(235, 235, 235))
    sheet.save(out / "film_stage_sheet.png")

    hf1 = raw_sha_before == raw_sha_after
    report = {
        "schema": "hero1-film-record-v1",
        "contract": "docs/realism/16_hero1_scene_contract_v1.md",
        "ssaa": {"factor": S, "integrate": a.ssaa_integrate if S > 1 else "n/a",
                 "outputSize": [W, H], "rawSize": [RW, RH],
                 "psfSigmaOutputPx": a.camera_psf_sigma, "psfSigmaRawPx": a.camera_psf_sigma * S},
        "raw": {"path": str(a.raw), "sha256Before": raw_sha_before, "sha256After": raw_sha_after,
                "identity": {k: raw_meta.get(k) for k in RAW_IDENTITY_KEYS},
                "terminalCounts": {str(float(k)): int(c) for k, c in zip(*np.unique(term, return_counts=True))},
                "pngRowsFlippedRelativeToRaw": bool(flip), "orientationAgreement": agree},
        "skyCatalog": None if a.sky_catalog is None else {
            "path": str(a.sky_catalog), "sha256": sha256(a.sky_catalog), "gain": a.sky_catalog_gain},
        "H-F1": {"pass": hf1},
        "H-F2": {"final": final, "toneMappedNoGlare": no_glare,
                 "sameResolvedExposure": final["exposure"]["resolvedExposure"]
                 == no_glare["exposure"]["resolvedExposure"]},
        "H-F3": {"outputs": {t: f"{t}.png" for t in tiles + ["exposure_histogram"]},
                 "glare": {"positiveLumaMean": float(pos_l.mean()), "negativeLumaMean": float(neg_l.mean()),
                           "positiveLumaP99": float(np.percentile(pos_l, 99)),
                           "coverageGt0p01": float((pos_l > 0.01).mean())},
                 "clippedFractionFinal": float((fin.max(-1) >= 254).mean()),
                 "histogram": {"log10Edges": [float(edges[0]), float(edges[-1])], "counts": hist.tolist()},
                 "shadow": shadow, "shadowBlack": shadow_ok},
        "outputsSha256": {p.name: sha256(p) for p in sorted(out.glob("*.png"))},
    }
    ok = hf1 and shadow_ok and report["H-F2"]["sameResolvedExposure"]
    report["verdict"] = "PASS" if ok else "FAIL"
    (out / "film_record.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({"verdict": report["verdict"], "H-F1 raw unchanged": hf1,
                      "resolvedExposureEV": final["exposure"]["resolvedExposureEV"],
                      "shadow": shadow, "glare": report["H-F3"]["glare"],
                      "clipped": report["H-F3"]["clippedFractionFinal"],
                      "pngFlipped": bool(flip)}, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
