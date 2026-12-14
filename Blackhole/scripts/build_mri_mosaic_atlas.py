#!/usr/bin/env python3
"""Build a local-realization-mosaic-v1 MRI surface atlas.

Contract: docs/realism/mri_local_realization_mosaic_v1.md

Inputs are upper-half-column cooling-flux maps F(y, x) of a stratified
shearing box (one .npz per snapshot with keys t, F; y azimuthal, x radial),
e.g. the AthenaK strat_cool post-processor output.  Every saturated snapshot
becomes one zero-mean ln F tile.  Tiles are laid out in disk coordinates
(u = ln r, phi): a box of Lx x Ly scale heights covers du = Lx*h and
dphi = Ly*h with h = H/r.  Tiles overlap by half in both directions with sin
windows, so sum(w^2) = 1 and independent tiles keep the one-point variance of
ln F.  Each tile draws a random snapshot and a random periodic azimuthal shift;
each radial row gets a random phi offset so no global lattice is imposed.

The atlas stores x = F^(1/4) (the T_eff factor) with the ring mean of F equal
to one, so the analytic radial flux profile is preserved on every ring.
Channels: (teffFactor, 0, 0, 1).  The atlas is written only if the high-order
periodicity guards of scripts/mri_morphology_metrics.py pass on the built map
and fail on a repeated-single-tile negative control.

With --kerr-spin A the tile extents follow the Kerr relativistic-local-box
mapping (docs/realism/mri_relativistic_local_box_v1_design.md): H = c_s/nu_z,
proper radial length and the ZAMO-frame Lorentz contraction of the orbiting
box.  Tiles are then uniform in the stretched radial coordinate
s(r) = int du / du_tile(r), and each tile row takes its azimuthal tile count
from its centre radius.  Without --kerr-spin the Newtonian q = 1.5 mapping is
used unchanged.

With --texel-filter area each tile contribution is the area mean of F over
the atlas texel footprint in tile cells (exact box integral of the
cell-constant F via summed-area tables, periodic in azimuth, edge-clamped in
radius), and ln of that mean enters the sin-window sum.  The default
(--texel-filter point) samples ln F bilinearly at the texel centre, which
aliases where a texel covers many tile cells.  Footprints narrower than one
cell use a one-cell box, i.e. linear interpolation of F.  The area path is
checked against an independent exact cell-overlap integration on sample
texels before the atlas is written.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np

CONTRACT = "local-realization-mosaic-v1"
MODEL = "mri-shearing-box-disk-v1"
X_MIN, X_MAX = float(np.exp(-1.5)), float(np.exp(1.5))
REPO = Path(__file__).resolve().parents[2]
METRICS_PATH = REPO / "scripts" / "mri_morphology_metrics.py"
KERR_PATH = Path(__file__).resolve().parent / "kerr_local_box_params.py"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def bilinear_periodic(img: np.ndarray, fy: np.ndarray, fx: np.ndarray) -> np.ndarray:
    """Bilinear sample, periodic in y (azimuth), clamped in x (radius)."""
    ny, nx = img.shape
    y = fy * ny - 0.5
    x = fx * nx - 0.5
    y0 = np.floor(y).astype(int)
    x0 = np.floor(x).astype(int)
    ty = y - y0
    tx = x - x0

    def at(j, i):
        return img[np.mod(j, ny), np.clip(i, 0, nx - 1)]

    return ((1 - ty) * (1 - tx) * at(y0, x0) + (1 - ty) * tx * at(y0, x0 + 1)
            + ty * (1 - tx) * at(y0 + 1, x0) + ty * tx * at(y0 + 1, x0 + 1))


class AreaSampler:
    """Exact box mean of the cell-constant F = exp(tile) over a footprint."""

    def __init__(self, tiles: np.ndarray):
        n, ny, nx = tiles.shape
        self.ny, self.nx, self.pad = ny, nx, nx
        F = np.exp(tiles)
        ext = np.concatenate([F, F, F], axis=1)                       # periodic in y
        ext = np.concatenate([np.repeat(ext[:, :, :1], nx, axis=2), ext,
                              np.repeat(ext[:, :, -1:], nx, axis=2)], axis=2)  # clamp in x
        self.sat = np.zeros((n, ext.shape[1] + 1, ext.shape[2] + 1))
        self.sat[:, 1:, 1:] = ext.cumsum(axis=1).cumsum(axis=2)
        self.F = F

    def _c(self, S, y, x):
        i = np.clip(np.floor(y).astype(int), 0, S.shape[0] - 2)
        j = np.clip(np.floor(x).astype(int), 0, S.shape[1] - 2)
        a, b = y - i, x - j
        return (S[i, j] * (1 - a) * (1 - b) + S[i + 1, j] * a * (1 - b)
                + S[i, j + 1] * (1 - a) * b + S[i + 1, j + 1] * a * b)

    def box(self, ti: int, fy, fx, wy, wx):
        """(y-centre, x-centre, widths) in cell units; returns (y1, y2, x1, x2) in edge coordinates."""
        hy = np.minimum(np.maximum(wy, 1.0), self.ny) / 2
        hx = np.minimum(np.maximum(wx, 1.0), 2 * self.nx) / 2
        y, x = fy * self.ny, fx * self.nx
        return y - hy, y + hy, x - hx, x + hx

    def ln_mean(self, ti: int, fy, fx, wy, wx):
        y1, y2, x1, x2 = self.box(ti, fy, fx, wy, wx)
        S, oy, ox = self.sat[ti], self.ny, self.pad
        tot = (self._c(S, y2 + oy, x2 + ox) - self._c(S, y1 + oy, x2 + ox)
               - self._c(S, y2 + oy, x1 + ox) + self._c(S, y1 + oy, x1 + ox))
        return np.log(tot / ((y2 - y1) * (x2 - x1)))

    def ln_mean_exact(self, ti: int, fy: float, fx: float, wy: float, wx: float) -> float:
        """Independent check: explicit cell-overlap weights, one texel."""
        y1, y2, x1, x2 = (float(v) for v in self.box(ti, fy, fx, wy, wx))

        def weights(lo, hi):
            cells = np.arange(int(np.floor(lo)), int(np.ceil(hi)))
            return cells, np.clip(np.minimum(hi, cells + 1) - np.maximum(lo, cells), 0, None)

        cy, wyv = weights(y1, y2)
        cx, wxv = weights(x1, x2)
        sub = self.F[ti][np.mod(cy, self.ny)][:, np.clip(cx, 0, self.nx - 1)]
        return float(np.log(wyv @ sub @ wxv / (wyv.sum() * wxv.sum())))


def _sample(tiles, ti, fy, fx, sampler, wy, wx):
    if sampler is None:
        return bilinear_periodic(tiles[ti], fy, fx)
    return sampler.ln_mean(ti, fy, fx, wy, wx)


def mosaic(tiles: np.ndarray, u: np.ndarray, phi: np.ndarray, h: float,
           lx: float, ly: float, rng, sampler=None, log=None) -> tuple[np.ndarray, int]:
    U, P = np.meshgrid(u, phi, indexing="ij")
    du = lx * h
    nphi = max(int(round(2 * np.pi / (ly * h))), 1)
    dphi = 2 * np.pi / nphi
    out = np.zeros_like(U)
    uses = 0
    ny, nx = tiles.shape[1:]
    wx_rows = nx * np.abs(np.gradient(u)) / du
    WX = np.broadcast_to(wx_rows[:, None], U.shape)
    wy = ny * (phi[1] - phi[0]) / dphi
    for u0 in np.arange(u[0] - du, u[-1] + du, du / 2):
        su = (U - u0) / du
        inu = (su >= 0) & (su < 1)
        if not inu.any():
            continue
        wu = np.where(inu, np.sin(np.pi * su), 0.0)
        row_off = rng.uniform(0, dphi)
        for k in range(2 * nphi):
            sp = np.mod(P - (row_off + k * dphi / 2), 2 * np.pi) / dphi
            m = inu & (sp < 1)
            if not m.any():
                continue
            ti = int(rng.integers(len(tiles)))
            shift = rng.uniform()
            out[m] += wu[m] * np.sin(np.pi * sp[m]) * _sample(
                tiles, ti, np.mod(sp[m] + shift, 1.0), su[m], sampler, wy, WX[m])
            uses += 1
            if log is not None:
                log.append((u0 / du, row_off + k * dphi / 2, dphi, ti, shift))
    return out, uses


def kerr_tile_rows(r_rs: np.ndarray, h: float, lx: float, ly: float, spin: float):
    """Per-row stretched tile coordinate s and azimuthal tile period (Kerr)."""
    sys.path.insert(0, str(KERR_PATH.parent))
    import kerr_local_box_params as K  # noqa: E402
    fu, fp, _ = K.tile_scale_factors(2.0 * r_rs, spin)   # atlas radii are in r_s; BL r in M
    du_tile = lx * h * fu
    u = np.log(r_rs)
    # s(r) = int du / du_tile, trapezoid on the atlas rows (smooth, slowly varying)
    ds = 0.5 * (1 / du_tile[1:] + 1 / du_tile[:-1]) * np.diff(u)
    s = np.concatenate([[0.0], np.cumsum(ds)])
    dphi_tile = ly * h * fp
    return s, dphi_tile


def mosaic_kerr(tiles: np.ndarray, s: np.ndarray, dphi_tile: np.ndarray, phi: np.ndarray,
                rng, sampler=None, log=None) -> tuple[np.ndarray, int]:
    """Variable-scale mosaic: unit tiles in s, row-wise azimuthal periods."""
    S, P = np.meshgrid(s, phi, indexing="ij")
    out = np.zeros_like(S)
    uses = 0
    ny, nx = tiles.shape[1:]
    WX = np.broadcast_to((nx * np.abs(np.gradient(s)))[:, None], S.shape)
    for s0 in np.arange(s[0] - 1.0, s[-1] + 1.0, 0.5):
        su = S - s0
        inu = (su >= 0) & (su < 1)
        if not inu.any():
            continue
        wu = np.where(inu, np.sin(np.pi * su), 0.0)
        centre = float(np.interp(s0 + 0.5, s, dphi_tile))
        nphi = max(int(round(2 * np.pi / centre)), 1)
        dphi = 2 * np.pi / nphi
        row_off = rng.uniform(0, dphi)
        wy = ny * (phi[1] - phi[0]) / dphi
        for k in range(2 * nphi):
            sp = np.mod(P - (row_off + k * dphi / 2), 2 * np.pi) / dphi
            m = inu & (sp < 1)
            if not m.any():
                continue
            ti = int(rng.integers(len(tiles)))
            shift = rng.uniform()
            out[m] += wu[m] * np.sin(np.pi * sp[m]) * _sample(
                tiles, ti, np.mod(sp[m] + shift, 1.0), su[m], sampler, wy, WX[m])
            uses += 1
            if log is not None:
                log.append((s0, row_off + k * dphi / 2, dphi, ti, shift))
    return out, uses


def verify_area_filter(sampler: AreaSampler, log, srow: np.ndarray, phi: np.ndarray,
                       delta: np.ndarray, rows, cols) -> float:
    """Recompute sample texels with exact cell-overlap integration; return max abs error."""
    ny, nx = sampler.ny, sampler.nx
    wx_rows = nx * np.abs(np.gradient(srow))
    worst = 0.0
    for i in rows:
        for c in cols:
            acc = 0.0
            for s0, off, dphi, ti, shift in log:
                su = srow[i] - s0
                if not (0 <= su < 1):
                    continue
                sp = np.mod(phi[c] - off, 2 * np.pi) / dphi
                if sp >= 1:
                    continue
                acc += np.sin(np.pi * su) * np.sin(np.pi * sp) * sampler.ln_mean_exact(
                    ti, np.mod(sp + shift, 1.0), su, ny * (phi[1] - phi[0]) / dphi, wx_rows[i])
            worst = max(worst, abs(acc - delta[i, c]))
    return worst


class _FixedRng:
    """Negative control: one tile, no shifts, no row offsets."""

    def uniform(self, a=0.0, b=1.0):
        return a

    def integers(self, n):
        return 0


def load_metrics():
    sys.path.insert(0, str(METRICS_PATH.parent))
    import mri_morphology_metrics as M  # noqa: E402
    return M


def guard_report(M, field_ln: np.ndarray, radii: np.ndarray, mapping: dict, label: str):
    metrics = M.high_order_periodicity_metrics(field_ln, radii, mapping)
    failures = M.high_order_failures(metrics, label)
    return {k: float(v) for k, v in metrics.items()}, failures


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--flux", nargs="+", required=True,
                    help="DIR:ORBIT_MIN:ORBIT_MAX, DIR holding flux/flux.*.npz (or *.npz)")
    ap.add_argument("--source-provenance", required=True,
                    help="JSON file describing the simulation (code, version, problem, resolution, physics)")
    ap.add_argument("--h-over-r", type=float, required=True)
    ap.add_argument("--tile-lx-h", type=float, default=2.0)
    ap.add_argument("--tile-ly-h", type=float, default=4.0)
    ap.add_argument("--rmin", type=float, required=True, help="atlas inner radius in r_s")
    ap.add_argument("--rmax", type=float, required=True, help="atlas outer radius in r_s")
    ap.add_argument("--width", type=int, default=4096)
    ap.add_argument("--height", type=int, default=1536)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--kerr-spin", type=float, default=None,
                    help="use the Kerr relativistic-local-box tile mapping for this prograde spin")
    ap.add_argument("--texel-filter", choices=("point", "area"), default="point",
                    help="point: bilinear ln F at texel centres (v1); area: area mean of F over the texel footprint")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    tiles, sources = [], []
    for spec in a.flux:
        d, omin, omax = spec.rsplit(":", 2)
        omin, omax = float(omin), float(omax)
        files = sorted(glob.glob(os.path.join(d, "flux", "flux.*.npz"))) or sorted(glob.glob(os.path.join(d, "*.npz")))
        for p in files:
            z = np.load(p)
            orbit = float(z["t"]) / (2 * np.pi)
            F = np.asarray(z["F"], dtype=np.float64)
            if not (omin <= orbit < omax) or not np.all(np.isfinite(F)) or F.mean() <= 0:
                continue
            ln = np.log(np.maximum(F / F.mean(), 1e-4))
            tiles.append(ln - ln.mean())
            sources.append({"path": str(Path(p).resolve()), "sha256": sha256_file(Path(p)), "orbit": orbit})
    if len(tiles) < 8:
        print(f"error: only {len(tiles)} saturated tiles; need at least 8", file=sys.stderr)
        return 2
    shapes = {t.shape for t in tiles}
    if len(shapes) != 1:
        print(f"error: tiles have different shapes {shapes}", file=sys.stderr)
        return 2
    tiles = np.array(tiles)

    r = np.linspace(a.rmin, a.rmax, a.height)
    phi = np.arange(a.width) / (a.width - 1) * 2 * np.pi  # texel centres of disk_sample_atlas
    sampler = AreaSampler(tiles) if a.texel_filter == "area" else None
    log = [] if sampler is not None else None
    if a.kerr_spin is None:
        delta, uses = mosaic(tiles, np.log(r), phi, a.h_over_r, a.tile_lx_h, a.tile_ly_h,
                             np.random.default_rng(a.seed), sampler, log)
        srow = np.log(r) / (a.tile_lx_h * a.h_over_r)
    else:
        s_rows, dphi_rows = kerr_tile_rows(r, a.h_over_r, a.tile_lx_h, a.tile_ly_h, a.kerr_spin)
        delta, uses = mosaic_kerr(tiles, s_rows, dphi_rows, phi, np.random.default_rng(a.seed), sampler, log)
        srow = s_rows
    filter_check = None
    if sampler is not None:
        rows = np.unique(np.linspace(0, a.height - 1, 9).astype(int))
        cols = np.unique(np.linspace(0, a.width - 1, 24).astype(int))
        err = verify_area_filter(sampler, log, srow, phi, delta, rows, cols)
        filter_check = {"texels": int(rows.size * cols.size), "maxAbsLnError": err}
        if not err <= 1e-9:
            print(f"error: area texel filter disagrees with exact integration (max {err:.3e})", file=sys.stderr)
            return 2
    F = np.exp(delta)
    F /= F.mean(axis=1, keepdims=True)
    x = F ** 0.25
    if x.min() < X_MIN or x.max() > X_MAX:
        print(f"error: T_eff factor range [{x.min():.3f}, {x.max():.3f}] exceeds [{X_MIN:.3f}, {X_MAX:.3f}]", file=sys.stderr)
        return 2

    M = load_metrics()
    mapping = {"r0": float(np.sqrt(a.rmin * a.rmax)), "hOverR": a.h_over_r, "hPower": 0.0,
               "lxH": a.tile_lx_h, "lyH": a.tile_ly_h}
    guard_mapping = dict(mapping)
    if a.kerr_spin is not None:
        guard_mapping["tileCoordinateRows"] = s_rows.tolist()
        guard_mapping["predictedBoxModeRows"] = (2 * np.pi / dphi_rows).tolist()
    built_metrics, built_fail = guard_report(M, np.log(F), r, guard_mapping, "mosaic")
    if a.kerr_spin is None:
        control, _ = mosaic(tiles[:1], np.log(r), phi, a.h_over_r, a.tile_lx_h, a.tile_ly_h, _FixedRng(), sampler)
    else:
        control, _ = mosaic_kerr(tiles[:1], s_rows, dphi_rows, phi, _FixedRng(), sampler)
        mapping["kerrSpin"] = a.kerr_spin
        mapping["tileScale"] = "kerr-relativistic-local-box-v1"
        mapping["kerrParamsSHA256"] = sha256_file(KERR_PATH)
        mapping["tileCoordinateSpan"] = float(s_rows[-1] - s_rows[0])
        mapping["predictedBoxModeRange"] = [float((2 * np.pi / dphi_rows).min()),
                                            float((2 * np.pi / dphi_rows).max())]
    control_metrics, control_fail = guard_report(M, control, r, guard_mapping, "negative-control")
    if built_fail or not control_fail:
        print("error: periodicity guards rejected the mosaic" if built_fail else
              "error: negative control passed the guards; guards are not sensitive", file=sys.stderr)
        for f in built_fail:
            print("  " + f, file=sys.stderr)
        return 3

    atlas = np.zeros((a.height, a.width, 4), np.float32)
    atlas[..., 0] = x
    atlas[..., 3] = 1.0
    ring_err = float(np.abs((atlas[..., 0].astype(np.float64) ** 4).mean(axis=1) - 1.0).max())
    if ring_err > 1e-4 or atlas[..., 0].min() < X_MIN or atlas[..., 0].max() > X_MAX:
        print(f"error: stored atlas violates ring flux (max err {ring_err:.2e}) or range gates", file=sys.stderr)
        return 2
    out = Path(a.out)
    atlas.tofile(out)
    provenance = json.loads(Path(a.source_provenance).read_text())
    sidecar = {
        "contract": CONTRACT,
        "schemaVersion": 1,
        "model": MODEL,
        "width": a.width,
        "height": a.height,
        "format": "float4",
        "channels": ["teffFactor", "zero", "zero", "one"],
        "rNormMin": a.rmin,
        "rNormMax": a.rmax,
        "rNormWarp": 1.0,
        "atlasSHA256": sha256_file(out),
        "scientificPromotion": False,
        "arbitraryNoiseInjected": False,
        "scientificLabel": "local-realization mosaic of shearing-box cooling-flux maps; "
                           "one-point and local two-point statistics of the boxes, not a global disk simulation",
        "mapping": {
            "contract": CONTRACT,
            "coordinates": "u = ln r, phi",
            "hOverR": a.h_over_r,
            "tileLxH": a.tile_lx_h,
            "tileLyH": a.tile_ly_h,
            "tileScale": ("newtonian-q1.5" if a.kerr_spin is None
                          else "kerr-relativistic-local-box-v1: H = c_s/nu_z, c_s = (H/r)_N r^-1/2, "
                               "proper radial length, ZAMO Lorentz contraction; ISCO values inside the ISCO"),
            "kerrSpin": a.kerr_spin,
            "texelFilter": ("point-bilinear-lnF" if sampler is None else "area-mean-F-v1"),
            "window": "sin, half overlap, sum w^2 = 1",
            "ringMeanFluxNormalized": True,
            "seed": a.seed,
            "tiles": len(tiles),
            "tileUses": uses,
        },
        "statistics": {
            "tileSdLnFMean": float(tiles.std(axis=(1, 2)).mean()),
            "atlasSdLnF": float(np.log(F).std()),
            "teffFactorRange": [float(x.min()), float(x.max())],
            "ringMeanFluxMaxError": ring_err,
            "texelFilterCheck": filter_check,
        },
        "guards": {
            "metricsScriptSHA256": sha256_file(METRICS_PATH),
            "thresholds": dict(M.HIGH_MODE_THRESHOLDS),
            "mapping": mapping,
            "mosaic": built_metrics,
            "mosaicFailures": built_fail,
            "negativeControl": control_metrics,
            "negativeControlFailures": control_fail,
            "pass": True,
        },
        "sourceProvenance": provenance,
        "sources": sources,
        "builder": {
            "name": "build_mri_mosaic_atlas.py",
            "scriptSHA256": sha256_file(Path(__file__).resolve()),
            "config": {k: v for k, v in vars(a).items() if k != "out"},
        },
    }
    Path(str(out) + ".json").write_text(json.dumps(sidecar, indent=1) + "\n")
    print(json.dumps({"tiles": len(tiles), "tileUses": uses, "atlasSdLnF": sidecar["statistics"]["atlasSdLnF"],
                      "teffFactorRange": sidecar["statistics"]["teffFactorRange"],
                      "negativeControlFailures": len(control_fail)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
