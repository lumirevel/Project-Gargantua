#!/usr/bin/env python3
"""Build the GPU sky-star catalog (sky-star-catalog-v1) from Hipparcos.

Input: a VizieR I/239 (Hipparcos main catalogue) TSV with the columns
HIP, RAICRS, DEICRS, Vmag, B-V, e.g.

  https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?-source=I/239/hip_main
      &-out=HIP,RAICRS,DEICRS,Vmag,B-V&-out.max=unlimited

Output (little-endian, outside the repository):
  <out>.bin   header, cube-map cell index, per-cell flux sums, stars
  <out>.json  provenance and layout

Sky frame: world directions are galactic (z = north galactic pole, x =
galactic centre), from the Hipparcos ICRS->galactic matrix.  How that frame
is placed around the black hole is a renderer-side declaration.

Per star:
  dirFlux = (unit direction, F)   F = 10^(-0.4 V), relative to V = 0
  color   = (linear sRGB per unit CIE Y, T)   T from B-V (Ballesteros 2012),
            color = blackbody(T) integrated against the repository's CIE
            1931 table (Blackhole/Metal/cie_cmf.metalh), normalized to Y = 1.
Stars without a position or V are dropped; without B-V they get T = 6500 K.

Index: an equal-angle cube map (6 faces x N x N cells, u' = (4/pi) atan(u)).
cellStart[c] .. cellStart[c+1] are the stars of cell c (sorted by cell);
cellSum[c] = (sum F color.rgb, star count) is the cell's integrated flux, the
surface-brightness limit used when a pixel footprint covers many cells.

The flux scale is relative.  At a disk-driven exposure real stars render
black; the absolute star gain is a declared presentation setting.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CMF_PATH = ROOT / "Blackhole/Metal/cie_cmf.metalh"
SCHEMA = "sky-star-catalog-v1"
MAGIC = b"BHSKYCAT"
HEADER_BYTES = 64
FRAME_GALACTIC = 1

# Hipparcos (ESA 1997, vol. 1, sect. 1.5.3): r_gal = A_G^T r_icrs.
A_G_T = np.array(
    [
        [-0.0548755604, -0.8734370902, -0.4838350155],
        [+0.4941094279, -0.4448296300, +0.7469822445],
        [-0.8676661490, -0.1980763734, +0.4559837762],
    ],
    dtype=np.float64,
)
XYZ_TO_SRGB = np.array(
    [[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]],
    dtype=np.float64,
)
PLANCK, LIGHT, BOLTZMANN = 6.62607015e-34, 299_792_458.0, 1.380649e-23
DEFAULT_T_K = 6500.0


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_tsv(path: Path) -> np.ndarray:
    rows = []
    for line in path.read_text(encoding="ascii").splitlines():
        if not line.strip() or line.startswith("#") or not line.strip()[0].isdigit():
            continue
        cells = line.split("\t")
        if len(cells) != 5:
            raise ValueError(f"expected 5 columns, got {len(cells)}: {line!r}")
        rows.append([float(c) if c.strip() else math.nan for c in cells])
    return np.asarray(rows, dtype=np.float64)


def icrs_to_galactic(ra_deg: np.ndarray, de_deg: np.ndarray) -> np.ndarray:
    ra, de = np.radians(ra_deg), np.radians(de_deg)
    icrs = np.stack((np.cos(de) * np.cos(ra), np.cos(de) * np.sin(ra), np.sin(de)), axis=1)
    gal = icrs @ A_G_T.T
    return gal / np.linalg.norm(gal, axis=1, keepdims=True)


def bv_to_temperature(bv: np.ndarray) -> np.ndarray:
    """Ballesteros (2012, EPL 97, 34008) blackbody fit to B-V."""
    t = 4600.0 * (1.0 / (0.92 * bv + 1.7) + 1.0 / (0.92 * bv + 0.62))
    return np.where(np.isfinite(t), t, DEFAULT_T_K)


def load_cmf() -> tuple[np.ndarray, np.ndarray]:
    import re
    pattern = re.compile(
        r"float3\(\s*([0-9.eE+-]+),\s*([0-9.eE+-]+),\s*([0-9.eE+-]+)\s*\),\s*//\s*(\d+)\s*nm"
    )
    rows = []
    for line in CMF_PATH.read_text(encoding="utf-8").splitlines():
        m = pattern.search(line)
        if m:
            rows.append((int(m.group(4)), float(m.group(1)), float(m.group(2)), float(m.group(3))))
    table = np.asarray(rows, dtype=np.float64)
    if table.shape != (81, 4):
        raise ValueError("CIE table parse failed")
    return table[:, 0], table[:, 1:]


def blackbody_srgb_per_y(temperature: np.ndarray) -> np.ndarray:
    lam_nm, cmf = load_cmf()
    lam = lam_nm * 1e-9
    t = temperature[:, None]
    x = PLANCK * LIGHT / (lam[None, :] * BOLTZMANN * t)
    b = (2.0 * PLANCK * LIGHT**2 / lam[None, :] ** 5) / np.expm1(x)
    xyz = b @ cmf
    xyz /= xyz[:, 1:2]
    return xyz @ XYZ_TO_SRGB.T


def cube_cell(direction: np.ndarray, n: int) -> np.ndarray:
    a = np.abs(direction)
    axis = np.argmax(a, axis=1)
    rows = np.arange(direction.shape[0])
    major = direction[rows, axis]
    face = 2 * axis + (major < 0.0)
    # The two remaining axes, in increasing index order, define (u, v).
    others = np.array([[1, 2], [0, 2], [0, 1]])[axis]
    u = direction[rows, others[:, 0]] / a[rows, axis]
    v = direction[rows, others[:, 1]] / a[rows, axis]
    uu = (4.0 / math.pi) * np.arctan(u)
    vv = (4.0 / math.pi) * np.arctan(v)
    ix = np.clip(((uu + 1.0) * 0.5 * n).astype(np.int64), 0, n - 1)
    iy = np.clip(((vv + 1.0) * 0.5 * n).astype(np.int64), 0, n - 1)
    return (face * n + iy) * n + ix


def pad16(raw: bytes) -> bytes:
    return raw + b"\0" * (-len(raw) % 16)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tsv", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="output path without extension")
    ap.add_argument("--face-cells", type=int, default=64)
    a = ap.parse_args()
    if str(a.out.resolve()).startswith(str(ROOT.resolve())):
        raise SystemExit("write the catalog outside the repository")
    n = a.face_cells

    table = read_tsv(a.tsv)
    hip, ra, de, vmag, bv = table.T
    keep = np.isfinite(ra) & np.isfinite(de) & np.isfinite(vmag)
    dropped = int((~keep).sum())
    hip, ra, de, vmag, bv = hip[keep], ra[keep], de[keep], vmag[keep], bv[keep]
    no_bv = int((~np.isfinite(bv)).sum())

    direction = icrs_to_galactic(ra, de)
    flux = 10.0 ** (-0.4 * vmag)
    temperature = bv_to_temperature(bv)
    rgb = blackbody_srgb_per_y(temperature)

    cell = cube_cell(direction, n)
    order = np.lexsort((-flux, cell))  # by cell, brightest first within a cell
    direction, flux, temperature, rgb, cell, hip, vmag = (
        x[order] for x in (direction, flux, temperature, rgb, cell, hip, vmag)
    )
    cell_count = 6 * n * n
    counts = np.bincount(cell, minlength=cell_count)
    cell_start = np.concatenate(([0], np.cumsum(counts))).astype(np.uint32)
    cell_sum = np.zeros((cell_count, 4), dtype=np.float64)
    np.add.at(cell_sum[:, :3], cell, flux[:, None] * rgb)
    cell_sum[:, 3] = counts

    star_count = direction.shape[0]
    header = struct.pack(
        "<8sIIIIIIf", MAGIC, 1, star_count, n, cell_count, HEADER_BYTES, FRAME_GALACTIC, 1.0
    )
    header += b"\0" * (HEADER_BYTES - len(header))
    blocks = [
        ("cellStart", pad16(cell_start.astype("<u4").tobytes())),
        ("cellSum", cell_sum.astype("<f4").tobytes()),
        ("starDirFlux", np.column_stack((direction, flux)).astype("<f4").tobytes()),
        ("starColor", np.column_stack((rgb, temperature)).astype("<f4").tobytes()),
    ]
    offsets, cursor = {}, HEADER_BYTES
    for name, raw in blocks:
        offsets[name] = cursor
        cursor += len(raw)
    bin_path = a.out.with_suffix(".bin")
    bin_path.parent.mkdir(parents=True, exist_ok=True)
    with bin_path.open("wb") as handle:
        handle.write(header)
        for _, raw in blocks:
            handle.write(raw)

    # Self-checks on what was written.
    blob = bin_path.read_bytes()
    stars = np.frombuffer(blob, "<f4", star_count * 4, offsets["starDirFlux"]).reshape(-1, 4)
    starts = np.frombuffer(blob, "<u4", cell_count + 1, offsets["cellStart"])
    sums = np.frombuffer(blob, "<f4", cell_count * 4, offsets["cellSum"]).reshape(-1, 4)
    ngp = icrs_to_galactic(np.array([192.85948]), np.array([27.12825]))[0]
    gc = icrs_to_galactic(np.array([266.40500]), np.array([-28.93617]))[0]
    sun_t = float(bv_to_temperature(np.array([0.65]))[0])
    brightest = int(np.argmax(flux))
    checks = {
        "cell_index_complete": int(starts[-1]) == star_count and bool(np.all(np.diff(starts.astype(np.int64)) >= 0)),
        "stars_in_their_cells": bool(np.array_equal(cube_cell(stars[:, :3].astype(np.float64), n),
                                                    np.repeat(np.arange(cell_count), np.diff(starts.astype(np.int64))))),
        "unit_directions": bool(np.max(np.abs(np.linalg.norm(stars[:, :3], axis=1) - 1.0)) < 1e-6),
        "galactic_pole_maps_to_z": bool(ngp[2] > 1.0 - 1e-9),
        "galactic_centre_maps_to_x": bool(gc[0] > 1.0 - 1e-6),
        "cell_sums_match_stars": bool(abs(float(sums[:, :3].sum()) / float((flux[:, None] * rgb).sum()) - 1.0) < 1e-5),
        "sun_bv_gives_5700_to_5900_K": 5700.0 < sun_t < 5900.0,
        "brightest_is_sirius_hip32349": int(hip[brightest]) == 32349,
    }
    record = {
        "schema": SCHEMA,
        "source": {"catalogue": "Hipparcos main catalogue, VizieR I/239/hip_main",
                   "columns": ["HIP", "RAICRS", "DEICRS", "Vmag", "B-V"],
                   "file": str(a.tsv), "sha256": sha256_file(a.tsv),
                   "rows": int(table.shape[0]), "droppedNoPositionOrV": dropped,
                   "defaultTemperatureNoBV": no_bv},
        "frame": {"code": FRAME_GALACTIC, "name": "galactic (z = NGP, x = galactic centre)",
                  "icrsToGalacticRows": A_G_T.tolist()},
        "flux": "F = 10^(-0.4 V), relative to V = 0; absolute gain is a declared presentation setting",
        "color": {"temperature": "Ballesteros 2012 from B-V", "rgb": "blackbody x CIE 1931 (repository table), linear sRGB, Y = 1",
                  "cmfTable": str(CMF_PATH.relative_to(ROOT)), "cmfTableSHA256": sha256_file(CMF_PATH)},
        "index": {"kind": "equal-angle cube map", "faceCells": n, "cellCount": cell_count,
                  "starsPerCell": {"mean": float(counts.mean()), "max": int(counts.max()),
                                   "empty": int((counts == 0).sum())}},
        "layout": {"headerBytes": HEADER_BYTES, "offsets": offsets, "bytes": len(blob),
                   "cellStart": "uint32[cellCount + 1]", "cellSum": "float4[cellCount] (rgb flux, count)",
                   "starDirFlux": "float4[starCount] (dir, F)", "starColor": "float4[starCount] (rgb per Y, T)"},
        "starCount": star_count,
        "binSHA256": hashlib.sha256(blob).hexdigest(),
        "checks": checks,
        "passed": all(checks.values()),
    }
    bin_path.with_suffix(".json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: record[k] for k in ("starCount", "binSHA256", "checks", "passed")}, indent=1))
    print(json.dumps(record["index"]))
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
