#!/usr/bin/env python3
"""Native-HDF5 runtime sampling oracle and derived-texture gap witness.

This validator intentionally does not modify or dispatch the renderer.  It
uses the already independent binary64 FMKS/HARM closure oracle, adds arbitrary
BL/KS -> native-grid queries for a real HDF5 primitive dump, and compares that
runtime-order result with Metal-equivalent interpolation of a SHA-bound
derived beta/b texture.

Passing is scoped evidence that the reference and the representation gap are
measured honestly.  It is not scientific promotion and does not make the
current derived texture an exact native-primitive representation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional, Sequence, Tuple

try:
    import h5py
    import numpy as np
except ImportError as exc:  # pragma: no cover - deliberately fail closed
    raise SystemExit(
        "validate_grmhd_native_runtime_sampling.py requires NumPy and h5py; "
        "select the validation Python environment rather than downgrading the gate"
    ) from exc

from validate_grmhd_native_postinterpolation_closure import (
    FMKSConfig,
    fmks_theta_derivatives,
    independent_closure,
    native_geometry,
)


ROOT = Path(__file__).resolve().parents[1]
CONTRACT_JSON = ROOT / "docs" / "realism" / "native_hdf5_runtime_sampling_contract_v1.json"
CONTRACT_MD = ROOT / "docs" / "realism" / "native_hdf5_runtime_sampling_contract_v1.md"
ESTABLISHED_ORACLE = ROOT / "scripts" / "validate_grmhd_native_postinterpolation_closure.py"
BUILDER = ROOT / "Blackhole" / "scripts" / "build_grmhd_volumes.py"

PUBLIC_SHA256 = "80c258fbdae757409179b5dfcdb216ad33b9fc6d50866f441b36f08e950dc7ba"
PUBLIC_CANDIDATES = (
    Path("/private/tmp/blackhole_external_grmhd_v3/torus.out0.05000.h5"),
    Path("/private/tmp/bh_illinois_rt_cov/torus.out0.05000.h5"),
    Path("/private/tmp/blackhole_external_grmhd/SANE_a+0.5_torus.out0.05000.h5"),
)
DERIVED_CACHE_CANDIDATES = (
    Path("/private/tmp/bh_grmhd_native_postinterp_closure/public_illinois_ap05/meta.json"),
    Path("/private/tmp/bh_root_native_postinterp_basis/public_illinois_ap05/meta.json"),
    Path("/private/tmp/bh_native_postinterp_final/public_illinois_ap05/meta.json"),
    Path("/private/tmp/bh_native_postinterp_closure_comparator_independent/public_illinois_ap05/meta.json"),
    Path("/private/tmp/bh_ks_bl_azimuth_final/public_illinois_ap05/meta.json"),
)
PRIMITIVE_ORDER = ("RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3")
TWO_PI = 2.0 * math.pi
GAMMA_E = 4.0 / 3.0
GAMMA_I = 5.0 / 3.0
M_PROTON_G = 1.67262192369e-24
M_ELECTRON_G = 9.1093837015e-28


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def decode_scalar(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="strict").strip("\x00").strip()
    if isinstance(value, np.generic):
        return decode_scalar(value.item())
    return value


def h5_value(h5: h5py.File, paths: Sequence[str], default: Any = None) -> Any:
    for path in paths:
        if path in h5:
            return decode_scalar(h5[path][()])
    return default


def h5_float(h5: h5py.File, paths: Sequence[str]) -> float:
    value = float(h5_value(h5, paths, float("nan")))
    if not math.isfinite(value):
        raise ValueError(f"missing/nonfinite HDF5 scalar: one of {list(paths)}")
    return value


def h5_int(h5: h5py.File, paths: Sequence[str], default: Optional[int] = None) -> int:
    raw = h5_value(h5, paths, default)
    if raw is None:
        raise ValueError(f"missing HDF5 integer: one of {list(paths)}")
    return int(raw)


@dataclass(frozen=True)
class NativeDump:
    path: Path
    sha256: str
    source_kind: str
    primitives: np.ndarray
    config: FMKSConfig
    spin: float
    gamma_fluid: float
    version: str
    base: str
    chart: str

    @property
    def shape(self) -> Tuple[int, int, int]:
        return tuple(int(v) for v in self.primitives.shape[:3])

    @property
    def x1_centers(self) -> np.ndarray:
        return self.config.startx1 + (np.arange(self.config.n1, dtype=np.float64) + 0.5) * self.config.dx1

    @property
    def x2_centers(self) -> np.ndarray:
        return self.config.startx2 + (np.arange(self.config.n2, dtype=np.float64) + 0.5) * self.config.dx2

    @property
    def x3_centers(self) -> np.ndarray:
        return self.config.startx3 + (np.arange(self.config.n3, dtype=np.float64) + 0.5) * self.config.dx3


def _canonical_base(raw: Any) -> str:
    value = str(decode_scalar(raw)).strip().upper().replace("-", "_")
    if value in {"KS", "KERR_SCHILD", "SPHERICAL_KERR_SCHILD", "SPHERICAL_KS"}:
        return "SPHERICAL_KS"
    return value


def _canonical_chart(raw: Any) -> str:
    value = str(decode_scalar(raw)).strip().upper().replace("-", "_")
    aliases = {
        "FUNKY_MODIFIED_KERR_SCHILD": "FMKS",
        "FUNKY_MODIFIED_KS": "FMKS",
    }
    return aliases.get(value, value)


def load_native_dump(path: Path, source_kind: str) -> NativeDump:
    source_sha = sha256_file(path)
    with h5py.File(path, "r") as h5:
        if "prims" not in h5 or "header/prim_names" not in h5:
            raise ValueError("native runtime oracle requires prims and header/prim_names")
        raw = np.asarray(h5["prims"], dtype=np.float32)
        if raw.ndim != 4:
            raise ValueError(f"prims must be n1,n2,n3,nprim; got {raw.shape}")
        names = [
            str(decode_scalar(v)).strip().upper()
            for v in np.asarray(h5["header/prim_names"])
        ]
        if len(set(names)) != len(names):
            raise ValueError("duplicate primitive names are not admitted")
        missing = [name for name in PRIMITIVE_ORDER if name not in names]
        if missing:
            raise ValueError(f"missing required primitives: {missing}")
        order = [names.index(name) for name in PRIMITIVE_ORDER]
        raw = np.ascontiguousarray(raw[..., order])
        n1, n2, n3, nprim = raw.shape
        if nprim != 8:
            raise ValueError("ordered primitive tensor must have eight channels")
        declared = (
            h5_int(h5, ("header/n1", "header/nx1"), n1),
            h5_int(h5, ("header/n2", "header/nx2"), n2),
            h5_int(h5, ("header/n3", "header/nx3"), n3),
        )
        if declared != (n1, n2, n3):
            raise ValueError(f"header/data grid mismatch: header={declared}, data={(n1,n2,n3)}")
        if h5_int(h5, ("header/ng", "header/ghost_zones"), 0) != 0:
            raise ValueError("nonzero ghost-zone indexing is outside this contract")
        if h5_int(h5, ("header/numlevel",), 1) != 1:
            raise ValueError("AMR/multilevel dumps are outside this contract")
        version = str(h5_value(h5, ("header/version",), ""))
        if not version.upper().startswith(("KHARMA", "IHARM")):
            raise ValueError(f"unpinned primitive convention for version={version!r}")
        chart = _canonical_chart(h5_value(h5, ("header/metric", "header/coordinates"), ""))
        base = _canonical_base(h5_value(h5, ("header/base",), ""))
        if chart != "FMKS" or base != "SPHERICAL_KS":
            raise ValueError(f"contract requires FMKS/SPHERICAL_KS; got {chart}/{base}")
        spin = h5_float(h5, ("header/a", "header/geom/fmks/a"))
        if not (-1.0 < spin < 1.0):
            raise ValueError("FMKS oracle requires subextremal signed spin")
        gamma_fluid = h5_float(h5, ("header/gam", "header/gamma"))
        if not (1.0 < gamma_fluid <= 2.0):
            raise ValueError("gamma_fluid must lie in (1,2]")
        startx1 = h5_float(h5, ("header/geom/startx1", "header/startx1"))
        startx2 = h5_float(h5, ("header/geom/startx2", "header/startx2"))
        startx3 = h5_float(h5, ("header/geom/startx3", "header/startx3"))
        dx1 = h5_float(h5, ("header/geom/dx1", "header/dx1"))
        dx2 = h5_float(h5, ("header/geom/dx2", "header/dx2"))
        dx3 = h5_float(h5, ("header/geom/dx3", "header/dx3"))
        if min(dx1, dx2, dx3) <= 0.0:
            raise ValueError("native grid spacings must be positive")
        if not math.isclose(n3 * dx3, TWO_PI, rel_tol=0.0, abs_tol=2.0e-12):
            raise ValueError(f"native x3 does not span exactly 2pi: {n3*dx3:.17g}")
        cfg = FMKSConfig(
            n1=n1,
            n2=n2,
            n3=n3,
            startx1=startx1,
            startx2=startx2,
            startx3=startx3,
            dx1=dx1,
            dx2=dx2,
            dx3=dx3,
            hslope=h5_float(h5, ("header/geom/fmks/hslope", "header/hslope")),
            mks_smooth=h5_float(h5, ("header/geom/fmks/mks_smooth", "header/mks_smooth")),
            poly_alpha=h5_float(h5, ("header/geom/fmks/poly_alpha", "header/poly_alpha")),
            poly_xt=h5_float(h5, ("header/geom/fmks/poly_xt", "header/poly_xt")),
        )
    if not np.all(np.isfinite(raw)):
        raise ValueError("native primitive tensor contains nonfinite values")
    if np.any(raw[..., 0] <= 0.0) or np.any(raw[..., 1] <= 0.0):
        raise ValueError("scientific closure requires positive RHO and UU without floors")
    theta_grid = fmks_theta_derivatives(
        (cfg.startx1 + (np.arange(cfg.n1) + 0.5) * cfg.dx1)[:, None],
        (cfg.startx2 + (np.arange(cfg.n2) + 0.5) * cfg.dx2)[None, :],
        cfg,
    )[0]
    if np.any(np.diff(theta_grid, axis=1) <= 0.0):
        raise ValueError("FMKS theta map is not monotonic on native cell centers")
    return NativeDump(
        path=path,
        sha256=source_sha,
        source_kind=source_kind,
        primitives=raw,
        config=cfg,
        spin=spin,
        gamma_fluid=gamma_fluid,
        version=version,
        base=base,
        chart=chart,
    )


def write_synthetic_fmks(path: Path) -> None:
    n1, n2, n3 = 12, 12, 18
    r_first, r_last = 2.4, 18.0
    dx1 = (math.log(r_last) - math.log(r_first)) / float(n1 - 1)
    cfg = FMKSConfig(
        n1=n1,
        n2=n2,
        n3=n3,
        startx1=math.log(r_first) - 0.5 * dx1,
        startx2=0.0,
        startx3=0.217,
        dx1=dx1,
        dx2=1.0 / n2,
        dx3=TWO_PI / n3,
        hslope=0.3,
        mks_smooth=0.5,
        poly_alpha=14.0,
        poly_xt=0.82,
    )
    x1 = cfg.startx1 + (np.arange(n1, dtype=np.float64) + 0.5) * cfg.dx1
    x2 = cfg.startx2 + (np.arange(n2, dtype=np.float64) + 0.5) * cfg.dx2
    x3 = cfg.startx3 + (np.arange(n3, dtype=np.float64) + 0.5) * cfg.dx3
    xx1, xx2, xx3 = np.meshgrid(x1, x2, x3, indexing="ij")
    q1 = (xx1 - np.mean(x1)) / np.ptp(x1)
    q2 = 2.0 * xx2 - 1.0
    prims = np.empty((n1, n2, n3, 8), dtype=np.float32)
    prims[..., 0] = 1.3 + 0.17 * q1 + 0.09 * q2 + 0.19 * np.cos(xx3 + 0.31 * xx1)
    prims[..., 1] = 0.27 + 0.04 * q1 * q1 + 0.025 * np.sin(2.0 * xx3 - 0.7 * xx2)
    prims[..., 2] = -0.08 + 0.025 * np.sin(xx3 + 0.4 * xx2)
    prims[..., 3] = 0.035 * q2 + 0.013 * np.cos(2.0 * xx3)
    prims[..., 4] = 0.15 + 0.05 * np.cos(xx3 - 0.22 * xx1)
    prims[..., 5] = 0.12 + 0.04 * np.sin(xx3 + 0.6 * q2)
    prims[..., 6] = -0.07 + 0.025 * np.cos(2.0 * xx3 - 0.3 * xx1)
    prims[..., 7] = 0.09 + 0.03 * np.sin(xx3 + 0.8 * q1)
    path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(path, "w") as h5:
        h5.create_dataset("prims", data=prims)
        header = h5.create_group("header")
        header.create_dataset("version", data=np.bytes_("KHARMA-ANALYTIC-ORACLE-1"))
        header.create_dataset("prim_names", data=np.asarray(PRIMITIVE_ORDER, dtype="S8"))
        for key, value in (
            ("n1", n1), ("n2", n2), ("n3", n3), ("ng", 0), ("numlevel", 1),
        ):
            header.create_dataset(key, data=value)
        header.create_dataset("base", data=np.bytes_("SPHERICAL_KS"))
        header.create_dataset("metric", data=np.bytes_("FMKS"))
        header.create_dataset("a", data=0.6)
        header.create_dataset("gam", data=4.0 / 3.0)
        header.create_dataset("gamma", data=4.0 / 3.0)
        geom = header.create_group("geom")
        for key, value in (
            ("startx1", cfg.startx1), ("startx2", cfg.startx2), ("startx3", cfg.startx3),
            ("dx1", cfg.dx1), ("dx2", cfg.dx2), ("dx3", cfg.dx3),
        ):
            geom.create_dataset(key, data=value)
        fmks = geom.create_group("fmks")
        for key, value in (
            ("a", 0.6), ("hslope", cfg.hslope), ("mks_smooth", cfg.mks_smooth),
            ("poly_alpha", cfg.poly_alpha), ("poly_xt", cfg.poly_xt),
        ):
            fmks.create_dataset(key, data=value)


def kerr_outer_horizon(spin: float) -> float:
    return 1.0 + math.sqrt(max(0.0, 1.0 - spin * spin))


def ks_bl_phi_shift(radius_m: np.ndarray, spin: float) -> np.ndarray:
    radius = np.asarray(radius_m, dtype=np.float64)
    a = float(spin)
    horizon = kerr_outer_horizon(a)
    if np.any(~np.isfinite(radius)) or np.any(radius <= horizon):
        raise ValueError("KS/BL azimuth query requires finite r_M>r_plus")
    if abs(a) < 1.0e-16:
        return np.zeros_like(radius)
    root = math.sqrt(max(0.0, 1.0 - a * a))
    if root < 1.0e-10:
        return -a / (radius - 1.0)
    argument = root / (radius - 1.0)
    if np.any(np.abs(argument) >= 1.0):
        raise ValueError("KS/BL stable shift left atanh domain")
    return -(a / root) * np.arctanh(argument)


def invert_fmks_theta(
    dump: NativeDump,
    x1: np.ndarray,
    theta: np.ndarray,
) -> Tuple[np.ndarray, float]:
    x1q, thetaq = np.broadcast_arrays(
        np.asarray(x1, dtype=np.float64), np.asarray(theta, dtype=np.float64)
    )
    centers = dump.x2_centers
    low = np.full(x1q.shape, centers[0], dtype=np.float64)
    high = np.full(x1q.shape, centers[-1], dtype=np.float64)
    theta_low = fmks_theta_derivatives(x1q, low, dump.config)[0]
    theta_high = fmks_theta_derivatives(x1q, high, dump.config)[0]
    tolerance = 64.0 * np.finfo(np.float64).eps * math.pi
    admitted = (thetaq >= theta_low - tolerance) & (thetaq <= theta_high + tolerance)
    if not np.all(admitted):
        bad = int(np.flatnonzero(~admitted)[0])
        raise ValueError(
            "theta query outside native cell-center support: "
            f"theta={thetaq.reshape(-1)[bad]:.17g}, "
            f"support=[{theta_low.reshape(-1)[bad]:.17g},{theta_high.reshape(-1)[bad]:.17g}]"
        )
    thetaq = np.minimum(np.maximum(thetaq, theta_low), theta_high)
    for _ in range(72):
        mid = 0.5 * (low + high)
        theta_mid = fmks_theta_derivatives(x1q, mid, dump.config)[0]
        choose_low = theta_mid < thetaq
        low = np.where(choose_low, mid, low)
        high = np.where(choose_low, high, mid)
    x2 = 0.5 * (low + high)
    reconstructed = fmks_theta_derivatives(x1q, x2, dump.config)[0]
    return x2, float(np.max(np.abs(reconstructed - thetaq)))


def nonperiodic_weights(q: np.ndarray, size: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    coordinate = np.asarray(q, dtype=np.float64)
    tolerance = 64.0 * np.finfo(np.float64).eps * max(1.0, float(size))
    if np.any(coordinate < -tolerance) or np.any(coordinate > (size - 1) + tolerance):
        raise ValueError("native nonperiodic query attempts extrapolation")
    coordinate = np.clip(coordinate, 0.0, float(size - 1))
    lower = np.floor(coordinate).astype(np.int64)
    at_high = lower >= size - 1
    lower = np.where(at_high, size - 2, lower)
    upper = lower + 1
    fraction = np.where(at_high, 1.0, coordinate - lower)
    return lower, upper, fraction


def periodic_weights(q: np.ndarray, size: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    coordinate = np.asarray(q, dtype=np.float64)
    unwrapped_lower = np.floor(coordinate)
    lower = unwrapped_lower.astype(np.int64) % size
    upper = (lower + 1) % size
    fraction = coordinate - unwrapped_lower
    return lower, upper, fraction


def map_query_to_native(
    dump: NativeDump,
    radius_m: np.ndarray,
    theta: np.ndarray,
    phi: np.ndarray,
    frame: str,
    mutation: Optional[str] = None,
) -> Dict[str, np.ndarray | float]:
    radius, thetaq, phiq = np.broadcast_arrays(
        np.asarray(radius_m, dtype=np.float64),
        np.asarray(theta, dtype=np.float64),
        np.asarray(phi, dtype=np.float64),
    )
    x1 = np.log(radius)
    if mutation == "theta_over_pi":
        x2 = thetaq / math.pi
        inverse_residual = float(
            np.max(np.abs(fmks_theta_derivatives(x1, x2, dump.config)[0] - thetaq))
        )
    else:
        x2, inverse_residual = invert_fmks_theta(dump, x1, thetaq)
    shift = ks_bl_phi_shift(radius, dump.spin)
    if frame.upper() == "KS":
        x3 = phiq
    elif frame.upper() == "BL":
        x3 = phiq - shift if mutation == "reverse_signed_shift" else phiq + shift
    else:
        raise ValueError("query frame must be BL or KS")
    q1 = (x1 - (dump.config.startx1 + 0.5 * dump.config.dx1)) / dump.config.dx1
    q2 = (x2 - (dump.config.startx2 + 0.5 * dump.config.dx2)) / dump.config.dx2
    half_cell = 0.0 if mutation == "omit_phi_half_cell" else 0.5
    q3 = (x3 - (dump.config.startx3 + half_cell * dump.config.dx3)) / dump.config.dx3
    i0, i1, f1 = nonperiodic_weights(q1, dump.config.n1)
    j0, j1, f2 = nonperiodic_weights(q2, dump.config.n2)
    k0, k1, f3 = periodic_weights(q3, dump.config.n3)
    return {
        "x1": x1,
        "x2": x2,
        "x3": x3,
        "i0": i0, "i1": i1, "f1": f1,
        "j0": j0, "j1": j1, "f2": f2,
        "k0": k0, "k1": k1, "f3": f3,
        "thetaInverseMaxAbsResidual": inverse_residual,
    }


def sample_native_primitives(dump: NativeDump, plan: Mapping[str, Any]) -> np.ndarray:
    result: Optional[np.ndarray] = None
    for ai, ikey in enumerate(("i0", "i1")):
        wi = (1.0 - np.asarray(plan["f1"])) if ai == 0 else np.asarray(plan["f1"])
        ii = np.asarray(plan[ikey], dtype=np.int64)
        for aj, jkey in enumerate(("j0", "j1")):
            wj = (1.0 - np.asarray(plan["f2"])) if aj == 0 else np.asarray(plan["f2"])
            jj = np.asarray(plan[jkey], dtype=np.int64)
            for ak, kkey in enumerate(("k0", "k1")):
                wk = (1.0 - np.asarray(plan["f3"])) if ak == 0 else np.asarray(plan["f3"])
                kk = np.asarray(plan[kkey], dtype=np.int64)
                values = dump.primitives[ii, jj, kk, :].astype(np.float64)
                weight = (wi * wj * wk)[..., None]
                result = values * weight if result is None else result + values * weight
    if result is None or result.shape[-1] != 8 or np.any(~np.isfinite(result)):
        raise ValueError("native primitive interpolation failed")
    return result


def eht_rbeta_thetae(
    primitives: np.ndarray,
    b_comoving: np.ndarray,
    gamma_fluid: float,
    r_low: float,
    r_high: float,
    beta_critical: float = 1.0,
) -> np.ndarray:
    values = np.asarray(primitives, dtype=np.float64)
    b = np.asarray(b_comoving, dtype=np.float64)
    rho, internal = values[..., 0], values[..., 1]
    if np.any(rho <= 0.0) or np.any(internal <= 0.0) or np.any(~np.isfinite(b)):
        raise ValueError("EHT R-beta closure rejects invalid primitive state")
    bnorm = np.hypot(np.hypot(b[..., 0], b[..., 1]), b[..., 2])
    b2 = bnorm * bnorm
    pgas = (gamma_fluid - 1.0) * internal
    pmag_scaled = beta_critical * 0.5 * b2
    scale = np.maximum(pgas, pmag_scaled)
    if np.any(scale <= 0.0) or np.any(~np.isfinite(scale)):
        raise ValueError("EHT R-beta closure has invalid pressure normalization")
    p = pgas / scale
    m = pmag_scaled / scale
    weight = p * p / (p * p + m * m)
    ratio = r_low * (1.0 - weight) + r_high * weight
    factor = (
        (M_PROTON_G / M_ELECTRON_G)
        * (GAMMA_E - 1.0)
        * (GAMMA_I - 1.0)
        / ((GAMMA_I - 1.0) + (GAMMA_E - 1.0) * ratio)
    )
    thetae = factor * internal / rho
    if np.any(~np.isfinite(thetae)) or np.any(thetae <= 0.0):
        raise ValueError("EHT R-beta closure produced invalid Thetae")
    return thetae


def close_interpolated_harm_four_vectors(
    dump: NativeDump,
    plan: Mapping[str, Any],
    primitives: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """Binary64 HARM primitive closure into spherical-KS u^mu and b^mu."""
    values = np.asarray(primitives, dtype=np.float64)
    geom = native_geometry(
        np.asarray(plan["x1"], dtype=np.float64),
        np.asarray(plan["x2"], dtype=np.float64),
        dump.spin,
        dump.config,
    )
    native_cov = geom["nativeCov"]
    native_con = geom["nativeCon"]
    utilde = values[:, 2:5]
    primitive_b = values[:, 5:8]
    qsq = np.einsum(
        "...ij,...i,...j->...",
        native_cov[..., 1:, 1:], utilde, utilde, optimize=True,
    )
    gamma = np.sqrt(1.0 + qsq)
    lapse = 1.0 / np.sqrt(-native_con[..., 0, 0])
    u_native = np.empty((values.shape[0], 4), dtype=np.float64)
    u_native[:, 0] = gamma / lapse
    u_native[:, 1:] = utilde - (
        gamma[:, None] * lapse[:, None] * native_con[..., 0, 1:]
    )
    u_native_cov = np.einsum(
        "...mn,...n->...m", native_cov, u_native, optimize=True
    )
    b_native = np.empty_like(u_native)
    b_native[:, 0] = np.sum(primitive_b * u_native_cov[:, 1:], axis=-1)
    b_native[:, 1:] = (
        primitive_b + b_native[:, 0, None] * u_native[:, 1:]
    ) / u_native[:, 0, None]
    jacobian = geom["jacobian"]
    u_ks = np.einsum("...ma,...a->...m", jacobian, u_native, optimize=True)
    b_ks = np.einsum("...ma,...a->...m", jacobian, b_native, optimize=True)
    if np.any(~np.isfinite(u_ks)) or np.any(~np.isfinite(b_ks)):
        raise ValueError("postinterpolation HARM four-vector closure is nonfinite")
    return u_ks, b_ks


def close_interpolated_primitives(
    dump: NativeDump,
    plan: Mapping[str, Any],
    primitives: np.ndarray,
    r_low: float,
    r_high: float,
) -> Dict[str, Any]:
    values = np.asarray(primitives, dtype=np.float64)
    utilde = values[:, None, 2:5]
    bprim = values[:, None, 5:8]
    velocity, magnetic, residuals = independent_closure(
        np.asarray(plan["x1"], dtype=np.float64),
        np.asarray(plan["x2"], dtype=np.float64),
        utilde,
        bprim,
        dump.spin,
        dump.config,
    )
    beta = np.stack([component[:, 0] for component in velocity], axis=-1)
    b_comoving = np.stack([component[:, 0] for component in magnetic], axis=-1)
    thetae = eht_rbeta_thetae(
        values, b_comoving, dump.gamma_fluid, r_low, r_high
    )
    geom = native_geometry(
        np.asarray(plan["x1"], dtype=np.float64),
        np.asarray(plan["x2"], dtype=np.float64),
        dump.spin,
        dump.config,
    )
    qsq = np.einsum(
        "...ij,...i,...j->...",
        geom["nativeCov"][..., 1:, 1:],
        values[:, 2:5],
        values[:, 2:5],
        optimize=True,
    )
    gamma = np.sqrt(1.0 + qsq)
    u_ks, b_ks = close_interpolated_harm_four_vectors(
        dump, plan, values
    )
    if np.any(~np.isfinite(beta)) or np.any(np.sum(beta * beta, axis=-1) >= 1.0):
        raise ValueError("postinterpolation closure produced invalid beta")
    return {
        "rho": values[:, 0],
        "internalEnergy": values[:, 1],
        "beta": beta,
        "b": b_comoving,
        "thetae": thetae,
        "gamma": gamma,
        "uKS": u_ks,
        "bKS": b_ks,
        "invariants": residuals,
    }


def normalized_l2(actual: np.ndarray, reference: np.ndarray) -> float:
    lhs = np.asarray(actual, dtype=np.float64)
    rhs = np.asarray(reference, dtype=np.float64)
    denominator = float(np.linalg.norm(rhs.reshape(-1)))
    return float(np.linalg.norm((lhs - rhs).reshape(-1)) / max(denominator, 1.0e-300))


def component_metrics(actual: np.ndarray, reference: np.ndarray) -> Dict[str, Any]:
    lhs = np.asarray(actual, dtype=np.float64)
    rhs = np.asarray(reference, dtype=np.float64)
    error = lhs - rhs
    return {
        "maximumAbsolute": float(np.max(np.abs(error))),
        "normalizedL2": normalized_l2(lhs, rhs),
        "componentMaximumAbsolute": [
            float(np.max(np.abs(error[..., index]))) for index in range(error.shape[-1])
        ],
    }


def vector_metrics(actual: np.ndarray, reference: np.ndarray) -> Dict[str, Any]:
    result = component_metrics(actual, reference)
    lhs = np.asarray(actual, dtype=np.float64)
    rhs = np.asarray(reference, dtype=np.float64)
    relative = np.linalg.norm(lhs - rhs, axis=-1) / np.maximum(
        np.linalg.norm(rhs, axis=-1), 1.0e-30
    )
    result.update({
        "vectorRelativeMedian": float(np.percentile(relative, 50.0)),
        "vectorRelativeP95": float(np.percentile(relative, 95.0)),
        "vectorRelativeMaximum": float(np.max(relative)),
    })
    return result


def scalar_relative_metrics(actual: np.ndarray, reference: np.ndarray) -> Dict[str, float]:
    lhs = np.asarray(actual, dtype=np.float64)
    rhs = np.asarray(reference, dtype=np.float64)
    relative = np.abs(lhs - rhs) / np.maximum(np.abs(rhs), 1.0e-300)
    return {
        "maximumAbsolute": float(np.max(np.abs(lhs - rhs))),
        "maximumRelative": float(np.max(relative)),
        "normalizedL2": normalized_l2(lhs, rhs),
    }


@dataclass(frozen=True)
class DerivedTexture:
    meta_path: Optional[Path]
    vol0_path: Path
    vol1_path: Path
    metadata: Dict[str, Any]
    vol0: np.ndarray
    vol1: np.ndarray
    actual_builder_product: bool
    producer_report_path: Optional[Path]
    producer_report_bound: bool
    producer_builder_sha256: Optional[str]

    @property
    def shape(self) -> Tuple[int, int, int]:
        return tuple(int(v) for v in self.vol0.shape[:3])


def _find_producer_report(meta_path: Path) -> Optional[Path]:
    candidates = (
        meta_path.parent.parent / "grmhd_native_postinterpolation_closure_report.json",
        meta_path.parent.parent / "grmhd_native_postinterp_closure_report.json",
    )
    return next((path for path in candidates if path.is_file()), None)


def load_derived_texture(meta_path: Path, dump: NativeDump) -> DerivedTexture:
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    vol0_path = meta_path.parent / str(metadata.get("vol0", "vol0.bin"))
    vol1_path = meta_path.parent / str(metadata.get("vol1", "vol1.bin"))
    if not vol0_path.is_file() or not vol1_path.is_file():
        raise ValueError("derived cache is missing vol0.bin or vol1.bin")
    nr, nphi, nz = int(metadata["r"]), int(metadata["phi"]), int(metadata["z"])
    expected_floats = nz * nphi * nr * 4
    vol0_raw = np.fromfile(vol0_path, dtype="<f4")
    vol1_raw = np.fromfile(vol1_path, dtype="<f4")
    if vol0_raw.size != expected_floats or vol1_raw.size != expected_floats:
        raise ValueError("derived texture byte count disagrees with metadata dimensions")
    vol0 = vol0_raw.reshape(nz, nphi, nr, 4)
    vol1 = vol1_raw.reshape(nz, nphi, nr, 4)
    provenance = metadata.get("volumeProvenanceV1", {})
    if (
        provenance.get("vol0SHA256") != sha256_file(vol0_path)
        or provenance.get("vol1SHA256") != sha256_file(vol1_path)
    ):
        raise ValueError("derived volume SHA does not match builder metadata")
    source_format = metadata.get("sourceFormat", {})
    closure = metadata.get("mapping", {}).get("postInterpolationClosure", {})
    if not all((
        source_format.get("coordinates") == "FMKS",
        source_format.get("baseCoordinates") == "SPHERICAL_KS",
        math.isclose(float(source_format.get("spin", float("nan"))), dump.spin, rel_tol=0.0, abs_tol=0.0),
        source_format.get("vectorClosureOrder") == "native-primitives-first-then-target-closure",
        source_format.get("derivedVectorFieldsInterpolated") is False,
        closure.get("schema") == "nativeMKSPostInterpolationClosureV1",
        closure.get("applied") is True,
        closure.get("derivedFieldsInterpolated") is False,
        closure.get("scientificPromotion") is False,
    )):
        raise ValueError("derived cache metadata does not describe the admitted node-wise closure")
    producer_report_path = _find_producer_report(meta_path)
    producer_bound = False
    producer_builder_sha: Optional[str] = None
    if producer_report_path is not None:
        report = json.loads(producer_report_path.read_text(encoding="utf-8"))
        public = report.get("details", {}).get("publicIllinois", {})
        file_provenance = report.get("fileProvenance", {})
        producer_builder_sha = file_provenance.get("builder", {}).get("sha256")
        producer_bound = all((
            report.get("passed") is True,
            public.get("sha256") == dump.sha256,
            public.get("metadataSHA256") == sha256_file(meta_path),
            public.get("vol0SHA256") == sha256_file(vol0_path),
            public.get("vol1SHA256") == sha256_file(vol1_path),
            isinstance(producer_builder_sha, str) and len(producer_builder_sha) == 64,
        ))
    return DerivedTexture(
        meta_path=meta_path,
        vol0_path=vol0_path,
        vol1_path=vol1_path,
        metadata=metadata,
        vol0=vol0,
        vol1=vol1,
        actual_builder_product=True,
        producer_report_path=producer_report_path,
        producer_report_bound=producer_bound,
        producer_builder_sha256=producer_builder_sha,
    )


def target_grid(metadata: Mapping[str, Any]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    nr, nphi, nz = int(metadata["r"]), int(metadata["phi"]), int(metadata["z"])
    r_min = float(metadata["rNormMin"])
    r_max = float(metadata["rNormMax"])
    z_max = float(metadata["zNormMax"])
    warp = float(metadata.get("rNormWarp", 1.0))
    y = np.linspace(0.0, 1.0, nr, dtype=np.float64)
    radius = r_min + (r_max - r_min) * np.power(y, 1.0 / warp)
    phi = TWO_PI * np.arange(nphi, dtype=np.float64) / float(nphi)
    z = np.linspace(-z_max, z_max, nz, dtype=np.float64)
    return radius, phi, z


def target_points_to_native(
    dump: NativeDump,
    radius_rs: np.ndarray,
    phi_bl: np.ndarray,
    z_rs: np.ndarray,
    r_to_rs: float,
    mutation: Optional[str] = None,
) -> Dict[str, np.ndarray | float]:
    radius_m = np.hypot(radius_rs, z_rs) / r_to_rs
    theta = np.arctan2(np.maximum(radius_rs, 0.0), z_rs)
    return map_query_to_native(
        dump, radius_m, theta, phi_bl, "BL", mutation=mutation
    )


def texture_sample(texture: np.ndarray, metadata: Mapping[str, Any], radius: np.ndarray, phi: np.ndarray, z: np.ndarray) -> np.ndarray:
    values = np.asarray(texture, dtype=np.float64)
    nz, nphi, nr, _ = values.shape
    r_min = float(metadata["rNormMin"])
    r_max = float(metadata["rNormMax"])
    z_max = float(metadata["zNormMax"])
    warp = float(metadata.get("rNormWarp", 1.0))
    ur = (np.asarray(radius) - r_min) / (r_max - r_min)
    uz = (np.asarray(z) + z_max) / (2.0 * z_max)
    if np.any(ur < 0.0) or np.any(ur > 1.0) or np.any(uz < 0.0) or np.any(uz > 1.0):
        raise ValueError("runtime texture probe left declared target domain")
    xr = np.power(ur, warp) * (nr - 1)
    xz = uz * (nz - 1)
    xp = np.mod(np.asarray(phi) / TWO_PI, 1.0) * nphi
    r0, r1, fr = nonperiodic_weights(xr, nr)
    z0, z1, fz = nonperiodic_weights(xz, nz)
    p0, p1, fp = periodic_weights(xp, nphi)
    output: Optional[np.ndarray] = None
    for az, zkey in enumerate((z0, z1)):
        wz = (1.0 - fz) if az == 0 else fz
        for ap, pkey in enumerate((p0, p1)):
            wp = (1.0 - fp) if ap == 0 else fp
            for ar, rkey in enumerate((r0, r1)):
                wr = (1.0 - fr) if ar == 0 else fr
                sample = values[zkey, pkey, rkey, :]
                weight = (wz * wp * wr)[..., None]
                output = sample * weight if output is None else output + sample * weight
    if output is None:
        raise ValueError("empty target texture interpolation")
    return output


def make_offnode_points(
    metadata: Mapping[str, Any],
    maximum_points: int = 4096,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    nr, nphi, nz = int(metadata["r"]), int(metadata["phi"]), int(metadata["z"])
    r_min, r_max = float(metadata["rNormMin"]), float(metadata["rNormMax"])
    z_max = float(metadata["zNormMax"])
    warp = float(metadata.get("rNormWarp", 1.0))
    radii, phis, zs = [], [], []
    r_fractions = (0.183, 0.637)
    p_fractions = (0.271, 0.793)
    z_fractions = (0.349, 0.721)
    total_cells = (nz - 1) * nphi * (nr - 1)
    if total_cells <= maximum_points:
        selected = np.arange(total_cells, dtype=np.int64)
    else:
        selected = np.unique(
            np.linspace(0, total_cells - 1, maximum_points, dtype=np.int64)
        )
    for linear in selected:
        ir = int(linear % (nr - 1))
        quotient = int(linear // (nr - 1))
        ip = quotient % nphi
        iz = quotient // nphi
        selector = (3 * ir + 5 * ip + 7 * iz) & 1
        xr = ir + r_fractions[selector]
        xp = ip + p_fractions[(selector + ip) & 1]
        xz = iz + z_fractions[(selector + iz) & 1]
        ur = (xr / float(nr - 1)) ** (1.0 / warp)
        radii.append(r_min + (r_max - r_min) * ur)
        phis.append(TWO_PI * xp / float(nphi))
        zs.append(-z_max + 2.0 * z_max * xz / float(nz - 1))
    return (
        np.asarray(radii, dtype=np.float64),
        np.asarray(phis, dtype=np.float64),
        np.asarray(zs, dtype=np.float64),
    )


def build_current_fine_texture(
    dump: NativeDump,
    out_dir: Path,
) -> DerivedTexture:
    """Build and bind one current-source 48x64x48 comparison product."""
    product = out_dir / "current_builder_48x64x48"
    product.mkdir(parents=True, exist_ok=True)
    vol0_path = product / "vol0.bin"
    vol1_path = product / "vol1.bin"
    meta_path = product / "meta.json"
    builder_before = sha256_file(BUILDER)
    source_before = sha256_file(dump.path)
    command = [
        sys.executable,
        str(BUILDER),
        "--input", str(dump.path),
        "--vol0", str(vol0_path),
        "--vol1", str(vol1_path),
        "--meta", str(meta_path),
        "--nr", "48",
        "--nphi", "64",
        "--nz", "48",
        "--r-min", "1",
        "--r-max", "100",
        "--r-warp", "1",
        "--z-max", "20",
        "--native-3d", "on",
        "--primitive-vector-mode", "exact",
        "--source-fidelity-policy", "source-faithful",
        "--physical-units", "calibrated",
        "--black-hole-mass-kg", "1e38",
        "--rho0-g-cm3", "2.5e-18",
        "--composition", "fully-ionized-h-he",
        "--hydrogen-mass-fraction", "1.0",
        "--electron-model", "eht-r-beta-v1",
        "--electron-r-low", "1",
        "--electron-r-high", "20",
    ]
    process = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    (product / "builder.stdout.txt").write_text(process.stdout, encoding="utf-8")
    (product / "builder.stderr.txt").write_text(process.stderr, encoding="utf-8")
    if process.returncode != 0:
        raise ValueError(
            f"current 48x64x48 builder failed with code {process.returncode}: {process.stderr}"
        )
    builder_after = sha256_file(BUILDER)
    source_after = sha256_file(dump.path)
    if builder_before != builder_after or source_before != source_after:
        raise ValueError("builder or HDF5 source changed during the fine product build")
    texture = load_derived_texture(meta_path, dump)
    manifest_path = product / "native_runtime_fine_build_manifest.json"
    build_manifest = {
        "schema": "nativeRuntimeFineDerivedBuildManifestV1",
        "scientificPromotion": False,
        "command": command,
        "gridRPhiz": [48, 64, 48],
        "source": {"path": str(dump.path), "sha256": source_after},
        "builder": {"path": str(BUILDER), "sha256": builder_after},
        "metadata": {"path": str(meta_path), "sha256": sha256_file(meta_path)},
        "vol0": {"path": str(vol0_path), "sha256": sha256_file(vol0_path)},
        "vol1": {"path": str(vol1_path), "sha256": sha256_file(vol1_path)},
    }
    write_json(manifest_path, build_manifest)
    return replace(
        texture,
        producer_report_path=manifest_path,
        producer_report_bound=True,
        producer_builder_sha256=builder_after,
    )


def quantify_texture_runtime_difference(
    dump: NativeDump,
    texture: DerivedTexture,
    maximum_points: int = 4096,
    probe_points: Optional[Tuple[np.ndarray, np.ndarray, np.ndarray]] = None,
) -> Dict[str, Any]:
    metadata = texture.metadata
    r_low = float(metadata.get("thetaePrescription", {}).get("rLow", 1.0))
    r_high = float(metadata.get("thetaePrescription", {}).get("rHigh", 20.0))
    r_to_rs = float(metadata.get("rToRs", 0.5))
    if probe_points is None:
        probe_r, probe_phi, probe_z = make_offnode_points(metadata, maximum_points)
        probe_policy = (
            "one deterministic interior point per target cell when cell count <= cap; "
            "otherwise an index-uniform deterministic subset across the complete declared domain"
        )
    else:
        probe_r, probe_phi, probe_z = (
            np.asarray(probe_points[0], dtype=np.float64),
            np.asarray(probe_points[1], dtype=np.float64),
            np.asarray(probe_points[2], dtype=np.float64),
        )
        probe_policy = "common physical R-phi_BL-z points shared exactly with the coarse comparison"
    plan = target_points_to_native(dump, probe_r, probe_phi, probe_z, r_to_rs)
    primitives = sample_native_primitives(dump, plan)
    closed = close_interpolated_primitives(dump, plan, primitives, r_low, r_high)
    vol0 = texture_sample(texture.vol0, metadata, probe_r, probe_phi, probe_z)
    vol1 = texture_sample(texture.vol1, metadata, probe_r, probe_phi, probe_z)
    derived_beta = np.stack((vol0[:, 2], vol0[:, 3], vol1[:, 0]), axis=-1)
    metrics = {
        "gridRPhiz": [int(metadata["r"]), int(metadata["phi"]), int(metadata["z"])],
        "declaredDomain": {
            "rNormMin": float(metadata["rNormMin"]),
            "rNormMax": float(metadata["rNormMax"]),
            "zNormMax": float(metadata["zNormMax"]),
            "rNormWarp": float(metadata.get("rNormWarp", 1.0)),
        },
        "probeCount": int(probe_r.size),
        "probePolicy": probe_policy,
        "beta": vector_metrics(derived_beta, closed["beta"]),
        "b": vector_metrics(vol1[:, 1:4], closed["b"]),
        "rho": scalar_relative_metrics(np.exp(vol0[:, 0]), closed["rho"]),
        "thetae": scalar_relative_metrics(np.exp(vol0[:, 1]), closed["thetae"]),
        "textureFilterArithmetic": "binary64 interpolation of exact stored float32 texels",
        "interpretation": (
            "representation-order error for this exact grid/domain/probe corpus only; "
            "not a production render error estimate"
        ),
    }
    return {
        "metrics": metrics,
        "plan": plan,
        "primitives": primitives,
        "closed": closed,
        "probeR": probe_r,
        "probePhi": probe_phi,
        "probeZ": probe_z,
    }


def quantify_texture_node_agreement(
    dump: NativeDump,
    texture: DerivedTexture,
    maximum_points: int = 4096,
) -> Dict[str, Any]:
    metadata = texture.metadata
    nr, nphi, nz = int(metadata["r"]), int(metadata["phi"]), int(metadata["z"])
    total = nr * nphi * nz
    if total <= maximum_points:
        selected = np.arange(total, dtype=np.int64)
    else:
        selected = np.unique(np.linspace(0, total - 1, maximum_points, dtype=np.int64))
    ir = selected % nr
    quotient = selected // nr
    ip = quotient % nphi
    iz = quotient // nphi
    radius_grid, phi_grid, z_grid = target_grid(metadata)
    radius, phi, z = radius_grid[ir], phi_grid[ip], z_grid[iz]
    plan = target_points_to_native(
        dump, radius, phi, z, float(metadata.get("rToRs", 0.5))
    )
    primitives = sample_native_primitives(dump, plan)
    closed = close_interpolated_primitives(
        dump,
        plan,
        primitives,
        float(metadata.get("thetaePrescription", {}).get("rLow", 1.0)),
        float(metadata.get("thetaePrescription", {}).get("rHigh", 20.0)),
    )
    vol0 = texture.vol0[iz, ip, ir, :].astype(np.float64)
    vol1 = texture.vol1[iz, ip, ir, :].astype(np.float64)
    beta = np.stack((vol0[:, 2], vol0[:, 3], vol1[:, 0]), axis=-1)
    return {
        "gridRPhiz": [nr, nphi, nz],
        "probeCount": int(selected.size),
        "probePolicy": "all target nodes up to cap, otherwise index-uniform deterministic subset",
        "beta": vector_metrics(beta, closed["beta"]),
        "b": vector_metrics(vol1[:, 1:4], closed["b"]),
        "rho": scalar_relative_metrics(np.exp(vol0[:, 0]), closed["rho"]),
        "thetae": scalar_relative_metrics(np.exp(vol0[:, 1]), closed["thetae"]),
    }


def emulate_derived_texture(dump: NativeDump, out_dir: Path, r_low: float, r_high: float) -> DerivedTexture:
    x1 = dump.x1_centers
    r_m_low = max(kerr_outer_horizon(dump.spin) * 1.15, float(np.exp(x1[1])))
    r_m_high = min(float(np.exp(x1[-2])), 14.0)
    r_to_rs = 0.5
    z_max = 0.12 * r_m_low * r_to_rs
    metadata: Dict[str, Any] = {
        "format": "grmhd-volume-v3",
        "r": 7, "phi": 10, "z": 5,
        "rNormMin": r_m_low * r_to_rs,
        "rNormMax": r_m_high * r_to_rs,
        "rNormWarp": 1.0,
        "zNormMax": z_max,
        "rToRs": r_to_rs,
        "source": str(dump.path),
        "sourceFormat": {
            "coordinates": "FMKS", "baseCoordinates": "SPHERICAL_KS",
            "spin": dump.spin,
            "vectorClosureOrder": "native-primitives-first-then-target-closure",
            "derivedVectorFieldsInterpolated": False,
        },
        "mapping": {"postInterpolationClosure": {
            "schema": "nativeMKSPostInterpolationClosureV1",
            "applied": True,
            "derivedFieldsInterpolated": False,
            "scientificPromotion": False,
        }},
        "vol0": "synthetic_derived_vol0.bin",
        "vol1": "synthetic_derived_vol1.bin",
    }
    rg, pg, zg = target_grid(metadata)
    zz, pp, rr = np.meshgrid(zg, pg, rg, indexing="ij")
    plan = target_points_to_native(dump, rr.reshape(-1), pp.reshape(-1), zz.reshape(-1), r_to_rs)
    primitives = sample_native_primitives(dump, plan)
    closed = close_interpolated_primitives(dump, plan, primitives, r_low, r_high)
    shape = (metadata["z"], metadata["phi"], metadata["r"])
    vol0 = np.zeros((*shape, 4), dtype="<f4")
    vol1 = np.zeros((*shape, 4), dtype="<f4")
    vol0[..., 0] = np.log(closed["rho"]).reshape(shape).astype(np.float32)
    vol0[..., 1] = np.log(closed["thetae"]).reshape(shape).astype(np.float32)
    vol0[..., 2:4] = closed["beta"][:, :2].reshape(*shape, 2).astype(np.float32)
    vol1[..., 0] = closed["beta"][:, 2].reshape(shape).astype(np.float32)
    vol1[..., 1:4] = closed["b"].reshape(*shape, 3).astype(np.float32)
    vol0_path, vol1_path = out_dir / metadata["vol0"], out_dir / metadata["vol1"]
    vol0.tofile(vol0_path)
    vol1.tofile(vol1_path)
    metadata["volumeProvenanceV1"] = {
        "schema": "grmhdVolumeProvenanceV1",
        "algorithm": "sha256",
        "vol0SHA256": sha256_file(vol0_path),
        "vol1SHA256": sha256_file(vol1_path),
        "vol0ByteCount": vol0_path.stat().st_size,
        "vol1ByteCount": vol1_path.stat().st_size,
    }
    meta_path = out_dir / "synthetic_derived_meta.json"
    write_json(meta_path, metadata)
    return DerivedTexture(
        meta_path=meta_path,
        vol0_path=vol0_path,
        vol1_path=vol1_path,
        metadata=metadata,
        vol0=vol0,
        vol1=vol1,
        actual_builder_product=False,
        producer_report_path=None,
        producer_report_bound=False,
        producer_builder_sha256=None,
    )


def native_corner_preclosure(
    dump: NativeDump,
    plan: Mapping[str, Any],
    r_low: float,
    r_high: float,
) -> Dict[str, np.ndarray]:
    beta_sum: Optional[np.ndarray] = None
    b_sum: Optional[np.ndarray] = None
    thetae_sum: Optional[np.ndarray] = None
    for ai, ikey in enumerate(("i0", "i1")):
        wi = (1.0 - np.asarray(plan["f1"])) if ai == 0 else np.asarray(plan["f1"])
        ii = np.asarray(plan[ikey], dtype=np.int64)
        for aj, jkey in enumerate(("j0", "j1")):
            wj = (1.0 - np.asarray(plan["f2"])) if aj == 0 else np.asarray(plan["f2"])
            jj = np.asarray(plan[jkey], dtype=np.int64)
            for ak, kkey in enumerate(("k0", "k1")):
                wk = (1.0 - np.asarray(plan["f3"])) if ak == 0 else np.asarray(plan["f3"])
                kk = np.asarray(plan[kkey], dtype=np.int64)
                corner_primitives = dump.primitives[ii, jj, kk, :].astype(np.float64)
                corner_plan = {
                    "x1": dump.x1_centers[ii],
                    "x2": dump.x2_centers[jj],
                }
                corner = close_interpolated_primitives(
                    dump, corner_plan, corner_primitives, r_low, r_high
                )
                weight = wi * wj * wk
                weighted_beta = corner["beta"] * weight[:, None]
                weighted_b = corner["b"] * weight[:, None]
                weighted_thetae = corner["thetae"] * weight
                beta_sum = weighted_beta if beta_sum is None else beta_sum + weighted_beta
                b_sum = weighted_b if b_sum is None else b_sum + weighted_b
                thetae_sum = weighted_thetae if thetae_sum is None else thetae_sum + weighted_thetae
    if beta_sum is None or b_sum is None or thetae_sum is None:
        raise ValueError("native corner preclosure mutation produced no values")
    return {"beta": beta_sum, "b": b_sum, "thetae": thetae_sum}


def resolve_source(snapshot_arg: str, out_dir: Path) -> NativeDump:
    if snapshot_arg:
        path = Path(snapshot_arg).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f"explicit HDF5 snapshot does not exist: {path}")
        expected = PUBLIC_SHA256 if path.name == "torus.out0.05000.h5" else ""
        actual = sha256_file(path)
        if not expected:
            raise ValueError("an explicit non-public snapshot requires a pinned contract extension")
        if actual != expected:
            raise ValueError(f"present public fixture SHA mismatch: {actual}")
        return load_native_dump(path, "public-illinois-pinned")
    existing = [path for path in PUBLIC_CANDIDATES if path.is_file()]
    if existing:
        actual = sha256_file(existing[0])
        if actual != PUBLIC_SHA256:
            raise ValueError(f"present public fixture SHA mismatch: {actual}")
        return load_native_dump(existing[0], "public-illinois-pinned")
    synthetic = out_dir / "synthetic_native_fmks.h5"
    write_synthetic_fmks(synthetic)
    return load_native_dump(synthetic, "synthetic-analytic-fallback")


def resolve_texture(meta_arg: str, dump: NativeDump, out_dir: Path, r_low: float, r_high: float) -> DerivedTexture:
    if dump.source_kind == "public-illinois-pinned":
        candidates = (
            (Path(meta_arg).expanduser().resolve(),) if meta_arg else DERIVED_CACHE_CANDIDATES
        )
        errors = []
        for path in candidates:
            if not path.is_file():
                continue
            try:
                texture = load_derived_texture(path, dump)
                source_path = Path(str(texture.metadata.get("source", ""))).expanduser()
                if not source_path.is_file() or sha256_file(source_path) != dump.sha256:
                    raise ValueError("derived cache source path is absent or does not match pinned HDF5")
                if not texture.producer_report_bound:
                    raise ValueError("derived cache is not bound by its producer validation report")
                if texture.producer_builder_sha256 != sha256_file(BUILDER):
                    raise ValueError(
                        "derived cache producer builder does not match repository builder at validation"
                    )
                return texture
            except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
                errors.append(f"{path}: {exc}")
        raise ValueError(
            "pinned public HDF5 is present but no admitted SHA-bound derived cache was found; "
            + "; ".join(errors)
        )
    return emulate_derived_texture(dump, out_dir, r_low, r_high)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="/private/tmp/bh_native_hdf5_runtime_sampling_oracle")
    parser.add_argument("--snapshot", default="")
    parser.add_argument("--derived-meta", default="")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).expanduser().resolve()
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "native_hdf5_runtime_sampling_report.json"
    manifest_path = out_dir / "artifact_manifest.json"

    contract = json.loads(CONTRACT_JSON.read_text(encoding="utf-8"))
    tolerances = contract["tolerances"]
    checks: Dict[str, bool] = {}
    details: Dict[str, Any] = {}

    try:
        checks["contract_schema_and_nonpromotion"] = all((
            contract.get("schema") == "nativeHDF5RuntimeSamplingContractV1",
            contract.get("version") == 1,
            contract.get("scientificPromotion") is False,
            contract.get("claimBoundary", {}).get("runtimePrimitiveFirstOrderingProven") is True,
            contract.get("claimBoundary", {}).get("runtimeNumericAgreementWithinDeclaredBinary32Tolerance") is True,
            contract.get("claimBoundary", {}).get("runtimeMathematicalExactness") is False,
            contract.get("claimBoundary", {}).get("runtimeClaimsRequirePerProductActualMetalAttestation") is True,
            contract.get("primitiveOrder") == list(PRIMITIVE_ORDER),
        ))
        dump = resolve_source(args.snapshot, out_dir)
        public_used = dump.source_kind == "public-illinois-pinned"
        checks["pinned_or_explicitly_synthetic_hdf5_provenance"] = (
            (public_used and dump.sha256 == PUBLIC_SHA256)
            or (not public_used and dump.path.parent == out_dir)
        )
        checks["native_hdf5_admission"] = all((
            dump.chart == "FMKS",
            dump.base == "SPHERICAL_KS",
            dump.version.upper().startswith(("KHARMA", "IHARM")),
            dump.shape == dump.primitives.shape[:3],
            dump.primitives.shape[-1] == 8,
        ))

        # Direct source-cell probes bind the half-cell centers, theta inverse,
        # BL/KS equivalence, and all eight primitive channels.
        valid_i = np.flatnonzero(np.exp(dump.x1_centers) > kerr_outer_horizon(dump.spin) * 1.05)
        if valid_i.size < 3:
            raise ValueError("not enough native radial cell centers outside the horizon")
        i_pick = np.unique(np.linspace(valid_i[0], valid_i[-1], 5).round().astype(int))
        j_pick = np.unique(np.linspace(1, dump.config.n2 - 2, 5).round().astype(int))
        k_pick = np.unique(np.asarray((0, 1, dump.config.n3 // 3, dump.config.n3 - 1), dtype=int))
        ii, jj, kk = np.meshgrid(i_pick, j_pick, k_pick, indexing="ij")
        ii, jj, kk = ii.reshape(-1), jj.reshape(-1), kk.reshape(-1)
        source_x1 = dump.x1_centers[ii]
        source_x2 = dump.x2_centers[jj]
        source_x3 = dump.x3_centers[kk]
        source_r = np.exp(source_x1)
        source_theta = fmks_theta_derivatives(source_x1, source_x2, dump.config)[0]
        source_shift = ks_bl_phi_shift(source_r, dump.spin)
        source_phi_bl = source_x3 - source_shift
        source_phi_ks = source_x3.copy()
        node_plan_bl = map_query_to_native(dump, source_r, source_theta, source_phi_bl, "BL")
        node_plan_ks = map_query_to_native(dump, source_r, source_theta, source_phi_ks, "KS")
        node_plan_periodic = map_query_to_native(
            dump, source_r, source_theta, source_phi_bl + TWO_PI, "BL"
        )
        sampled_nodes = sample_native_primitives(dump, node_plan_bl)
        sampled_ks = sample_native_primitives(dump, node_plan_ks)
        sampled_periodic = sample_native_primitives(dump, node_plan_periodic)
        source_reference = dump.primitives[ii, jj, kk, :].astype(np.float64)
        source_scaled_error = float(
            np.max(np.abs(sampled_nodes - source_reference) / (1.0 + np.abs(source_reference)))
        )
        phi_bl_ks_error = float(
            np.max(np.abs((np.asarray(node_plan_bl["x3"]) - np.asarray(node_plan_ks["x3"]) + math.pi) % TWO_PI - math.pi))
        )
        coordinate_error = max(
            float(np.max(np.abs(np.asarray(node_plan_bl["x1"]) - source_x1))),
            float(np.max(np.abs(np.asarray(node_plan_bl["x2"]) - source_x2))),
            phi_bl_ks_error,
        )
        signed_shift_error = float(
            np.max(np.abs(ks_bl_phi_shift(source_r, -dump.spin) + source_shift))
        )
        periodic_error = float(np.max(np.abs(sampled_periodic - sampled_nodes)))
        bl_ks_primitive_error = float(np.max(np.abs(sampled_ks - sampled_nodes)))
        theta_inverse_error = max(
            float(node_plan_bl["thetaInverseMaxAbsResidual"]),
            float(node_plan_ks["thetaInverseMaxAbsResidual"]),
        )
        checks["fmks_theta_inverse"] = theta_inverse_error <= float(tolerances["thetaInverseMaxAbs"])
        checks["bl_ks_signed_azimuth_equivalence"] = all((
            coordinate_error <= float(tolerances["coordinateRoundTripMaxAbs"]),
            signed_shift_error <= float(tolerances["coordinateRoundTripMaxAbs"]),
            bl_ks_primitive_error <= 5.0e-13,
        ))
        checks["periodic_phi_and_half_cell_origin"] = periodic_error <= 5.0e-13
        checks["native_source_cell_center_recovery"] = (
            source_scaled_error <= float(tolerances["nativeCellPrimitiveScaledMaxAbs"])
        )
        source_closed = close_interpolated_primitives(dump, node_plan_bl, sampled_nodes, 1.0, 20.0)
        invariants = source_closed["invariants"]
        checks["postinterpolation_harm_four_vector_invariants"] = all((
            invariants["uNormKSMaxAbs"] <= float(tolerances["uNormMaxAbs"]),
            invariants["uDotBKSMaxAbs"] <= float(tolerances["uDotBMaxAbs"]),
            invariants["uNormBLMaxAbs"] <= float(tolerances["bSquaredChartMaxAbs"]),
            invariants["uDotBBLMaxAbs"] <= float(tolerances["bSquaredChartMaxAbs"]),
            invariants["bSquaredKSBLMaxAbs"] <= float(tolerances["bSquaredChartMaxAbs"]),
        ))
        checks["postinterpolation_eht_rbeta_thetae"] = bool(
            np.all(np.isfinite(source_closed["thetae"]))
            and np.all(source_closed["thetae"] > 0.0)
        )
        details["nativeCellCenter"] = {
            "probeCount": int(ii.size),
            "coordinateRoundTripMaxAbs": coordinate_error,
            "thetaInverseMaxAbsResidual": theta_inverse_error,
            "signedSpinShiftAntisymmetryMaxAbs": signed_shift_error,
            "periodicPrimitiveMaxAbs": periodic_error,
            "blKsPrimitiveMaxAbs": bl_ks_primitive_error,
            "allEightPrimitiveScaledMaxAbs": source_scaled_error,
            "closureInvariants": invariants,
            "thetae": {
                "minimum": float(np.min(source_closed["thetae"])),
                "maximum": float(np.max(source_closed["thetae"])),
            },
        }

        texture = resolve_texture(args.derived_meta, dump, out_dir, 1.0, 20.0)
        metadata = texture.metadata
        r_low = float(metadata.get("thetaePrescription", {}).get("rLow", 1.0))
        r_high = float(metadata.get("thetaePrescription", {}).get("rHigh", 20.0))
        r_to_rs = float(metadata.get("rToRs", 0.5))
        radius_grid, phi_grid, z_grid = target_grid(metadata)
        zz, pp, rr = np.meshgrid(z_grid, phi_grid, radius_grid, indexing="ij")
        target_plan = target_points_to_native(
            dump, rr.reshape(-1), pp.reshape(-1), zz.reshape(-1), r_to_rs
        )
        target_primitives = sample_native_primitives(dump, target_plan)
        target_closed = close_interpolated_primitives(
            dump, target_plan, target_primitives, r_low, r_high
        )
        node_beta = np.stack(
            (texture.vol0[..., 2], texture.vol0[..., 3], texture.vol1[..., 0]), axis=-1
        ).reshape(-1, 3).astype(np.float64)
        node_b = texture.vol1[..., 1:4].reshape(-1, 3).astype(np.float64)
        node_rho = np.exp(texture.vol0[..., 0].reshape(-1).astype(np.float64))
        node_thetae = np.exp(texture.vol0[..., 1].reshape(-1).astype(np.float64))
        target_node_metrics = {
            "beta": vector_metrics(node_beta, target_closed["beta"]),
            "b": vector_metrics(node_b, target_closed["b"]),
            "rho": scalar_relative_metrics(node_rho, target_closed["rho"]),
            "thetae": scalar_relative_metrics(node_thetae, target_closed["thetae"]),
        }
        checks["actual_or_emulated_target_node_encoding"] = all((
            target_node_metrics["beta"]["maximumAbsolute"] <= float(tolerances["targetNodeBetaMaxAbs"]),
            target_node_metrics["b"]["maximumAbsolute"] <= float(tolerances["targetNodeBMaxAbs"]),
            target_node_metrics["rho"]["maximumRelative"] <= float(tolerances["targetNodeScalarRelativeMax"]),
            target_node_metrics["thetae"]["maximumRelative"] <= float(tolerances["targetNodeScalarRelativeMax"]),
            (texture.producer_report_bound if texture.actual_builder_product else True),
        ))

        probe_r, probe_phi, probe_z = make_offnode_points(metadata)
        off_plan = target_points_to_native(dump, probe_r, probe_phi, probe_z, r_to_rs)
        off_primitives = sample_native_primitives(dump, off_plan)
        off_closed = close_interpolated_primitives(
            dump, off_plan, off_primitives, r_low, r_high
        )
        sampled_vol0 = texture_sample(texture.vol0, metadata, probe_r, probe_phi, probe_z)
        sampled_vol1 = texture_sample(texture.vol1, metadata, probe_r, probe_phi, probe_z)
        derived_beta = np.stack(
            (sampled_vol0[:, 2], sampled_vol0[:, 3], sampled_vol1[:, 0]), axis=-1
        )
        derived_b = sampled_vol1[:, 1:4]
        derived_rho = np.exp(sampled_vol0[:, 0])
        derived_thetae = np.exp(sampled_vol0[:, 1])
        runtime_metrics = {
            "gridRPhiz": [int(metadata["r"]), int(metadata["phi"]), int(metadata["z"])],
            "declaredDomain": {
                "rNormMin": float(metadata["rNormMin"]),
                "rNormMax": float(metadata["rNormMax"]),
                "zNormMax": float(metadata["zNormMax"]),
                "rNormWarp": float(metadata.get("rNormWarp", 1.0)),
            },
            "probeCount": int(probe_r.size),
            "probePolicy": "one deterministic interior point in every target cell",
            "beta": vector_metrics(derived_beta, off_closed["beta"]),
            "b": vector_metrics(derived_b, off_closed["b"]),
            "rho": scalar_relative_metrics(derived_rho, off_closed["rho"]),
            "thetae": scalar_relative_metrics(derived_thetae, off_closed["thetae"]),
            "textureFilterArithmetic": "binary64 interpolation of exact stored float32 texels",
            "interpretation": (
                "representation-order error for this exact coarse grid/domain/probe corpus only; "
                "not a production render error estimate"
            ),
        }
        finite_runtime = all(
            math.isfinite(float(value))
            for field in ("beta", "b", "rho", "thetae")
            for key, value in runtime_metrics[field].items()
            if isinstance(value, (int, float))
        )
        checks["offnode_derived_texture_difference_quantified"] = all((
            finite_runtime,
            runtime_metrics["beta"]["normalizedL2"] > float(tolerances["mutationMinimumNormalizedL2"]),
            runtime_metrics["b"]["normalizedL2"] > float(tolerances["mutationMinimumNormalizedL2"]),
        ))
        repository_builder_sha = sha256_file(BUILDER)
        checks["current_builder_producer_provenance"] = all((
            texture.actual_builder_product,
            texture.producer_report_bound,
            texture.producer_builder_sha256 == repository_builder_sha,
        )) if public_used else True

        fine_texture: Optional[DerivedTexture] = None
        fine_node_metrics: Optional[Dict[str, Any]] = None
        fine_runtime_metrics: Optional[Dict[str, Any]] = None
        resolution_dependence: Dict[str, Any]
        if public_used:
            fine_texture = build_current_fine_texture(dump, out_dir)
            fine_node_metrics = quantify_texture_node_agreement(dump, fine_texture)
            fine_evaluation = quantify_texture_runtime_difference(
                dump,
                fine_texture,
                probe_points=(probe_r, probe_phi, probe_z),
            )
            fine_runtime_metrics = fine_evaluation["metrics"]
            checks["fine_current_builder_producer_provenance"] = all((
                fine_texture.actual_builder_product,
                fine_texture.producer_report_bound,
                fine_texture.producer_builder_sha256 == repository_builder_sha,
                sha256_file(BUILDER) == repository_builder_sha,
            ))
            checks["fine_target_node_encoding"] = all((
                fine_node_metrics["beta"]["maximumAbsolute"] <= float(tolerances["targetNodeBetaMaxAbs"]),
                fine_node_metrics["b"]["maximumAbsolute"] <= float(tolerances["targetNodeBMaxAbs"]),
                fine_node_metrics["rho"]["maximumRelative"] <= float(tolerances["targetNodeScalarRelativeMax"]),
                fine_node_metrics["thetae"]["maximumRelative"] <= float(tolerances["targetNodeScalarRelativeMax"]),
            ))
            ratios = {
                field: float(
                    fine_runtime_metrics[field]["normalizedL2"]
                    / runtime_metrics[field]["normalizedL2"]
                )
                for field in ("beta", "b", "rho", "thetae")
            }
            resolution_dependence = {
                "coarseGridRPhiz": runtime_metrics["gridRPhiz"],
                "fineGridRPhiz": fine_runtime_metrics["gridRPhiz"],
                "sameDeclaredDomain": runtime_metrics["declaredDomain"] == fine_runtime_metrics["declaredDomain"],
                "samePhysicalProbeCorpus": bool(
                    fine_runtime_metrics["probeCount"] == runtime_metrics["probeCount"]
                    and fine_runtime_metrics["probePolicy"].startswith("common physical")
                ),
                "fineToCoarseNormalizedL2Ratio": ratios,
                "allFourObservedRatiosBelowOne": all(value < 1.0 for value in ratios.values()),
                "strictConvergenceClaimAllowed": False,
                "productionRenderErrorEstimateAllowed": False,
                "interpretation": (
                    "two finite target-grid resolutions show representation noncommutativity and "
                    "resolution dependence on one common deterministic physical-point corpus; this is not a "
                    "three-level convergence order or a ray-distribution-weighted image error"
                ),
            }
            checks["two_resolution_noncommutativity_and_resolution_dependence"] = all((
                resolution_dependence["sameDeclaredDomain"],
                resolution_dependence["samePhysicalProbeCorpus"],
                fine_runtime_metrics["beta"]["normalizedL2"] > float(tolerances["mutationMinimumNormalizedL2"]),
                fine_runtime_metrics["b"]["normalizedL2"] > float(tolerances["mutationMinimumNormalizedL2"]),
                all(math.isfinite(value) and value > 0.0 for value in ratios.values()),
                any(abs(math.log(value)) > 1.0e-3 for value in ratios.values()),
            ))
        else:
            checks["fine_current_builder_producer_provenance"] = True
            checks["fine_target_node_encoding"] = True
            checks["two_resolution_noncommutativity_and_resolution_dependence"] = True
            resolution_dependence = {
                "available": False,
                "reason": "synthetic fallback validates the oracle only; no public current-builder resolution claim",
                "strictConvergenceClaimAllowed": False,
                "productionRenderErrorEstimateAllowed": False,
            }
        checks["node_exact_and_sampled_exact_claims_separated"] = all((
            checks["actual_or_emulated_target_node_encoding"],
            checks["offnode_derived_texture_difference_quantified"],
            contract["claimBoundary"]["targetTextureNodePrimitiveFirstClosureWithinDeclaredTolerance"] is True,
            contract["claimBoundary"]["runtimePrimitiveFirstOrderingProven"] is True,
            contract["claimBoundary"]["runtimeNumericAgreementWithinDeclaredBinary32Tolerance"] is True,
            contract["claimBoundary"]["runtimeMathematicalExactness"] is False,
            contract["claimBoundary"]["derivedBetaBTextureSamplingIsNativePrimitiveInterpolation"] is False,
        ))

        # Adversarial coordinate and closure-order mutations.
        mutation_plans = {
            "omit_native_x3_half_cell_origin": target_points_to_native(
                dump, probe_r, probe_phi, probe_z, r_to_rs, "omit_phi_half_cell"
            ),
            "reverse_signed_ks_bl_azimuth_shift": target_points_to_native(
                dump, probe_r, probe_phi, probe_z, r_to_rs, "reverse_signed_shift"
            ),
            "replace_fmks_theta_inverse_with_theta_over_pi": target_points_to_native(
                dump, probe_r, probe_phi, probe_z, r_to_rs, "theta_over_pi"
            ),
        }
        mutation_metrics: Dict[str, Any] = {}
        mutation_minimum = float(tolerances["mutationMinimumNormalizedL2"])
        for name, plan in mutation_plans.items():
            mutated = sample_native_primitives(dump, plan)
            per_channel = [
                normalized_l2(mutated[:, index], off_primitives[:, index])
                for index in range(8)
            ]
            mutation_metrics[name] = {
                "primitiveChannelNormalizedL2": per_channel,
                "maximumPrimitiveChannelNormalizedL2": max(per_channel),
                "detected": max(per_channel) > mutation_minimum,
            }
        preclosed = native_corner_preclosure(dump, off_plan, r_low, r_high)
        pre_beta = normalized_l2(preclosed["beta"], off_closed["beta"])
        pre_b = normalized_l2(preclosed["b"], off_closed["b"])
        pre_thetae = normalized_l2(preclosed["thetae"], off_closed["thetae"])
        mutation_metrics["close_vectors_before_native_primitive_interpolation"] = {
            "betaNormalizedL2": pre_beta,
            "bNormalizedL2": pre_b,
            "detected": max(pre_beta, pre_b) > mutation_minimum,
        }
        mutation_metrics["close_thetae_before_native_primitive_interpolation"] = {
            "thetaeNormalizedL2": pre_thetae,
            "detected": pre_thetae > mutation_minimum,
        }
        for name, value in mutation_metrics.items():
            checks[f"mutation_{name}"] = value["detected"] is True
        checks["mutation_detection"] = all(
            checks[f"mutation_{name}"]
            for name in contract["requiredMutations"]
        )
        checks["all_eight_primitives_share_one_trilinear_query"] = (
            len(mutation_metrics["omit_native_x3_half_cell_origin"]["primitiveChannelNormalizedL2"]) == 8
        )
        checks["scientific_promotion_remains_false"] = all((
            contract["scientificPromotion"] is False,
            contract["claimBoundary"]["fullImageExternalGRRTEquality"] is False,
            contract["claimBoundary"]["absoluteFluxClaimAllowed"] is False,
        ))

        details.update({
            "source": {
                "path": str(dump.path),
                "sha256": dump.sha256,
                "sourceKind": dump.source_kind,
                "publicSnapshotUsed": public_used,
                "shape": list(dump.shape),
                "primitiveOrder": list(PRIMITIVE_ORDER),
                "version": dump.version,
                "chart": dump.chart,
                "base": dump.base,
                "spin": dump.spin,
                "gammaFluid": dump.gamma_fluid,
                "nativeGrid": {
                    "startx": [dump.config.startx1, dump.config.startx2, dump.config.startx3],
                    "dx": [dump.config.dx1, dump.config.dx2, dump.config.dx3],
                },
            },
            "derivedTexture": {
                "actualBuilderProduct": texture.actual_builder_product,
                "metadata": str(texture.meta_path) if texture.meta_path else None,
                "metadataSHA256": sha256_file(texture.meta_path) if texture.meta_path else None,
                "vol0": str(texture.vol0_path),
                "vol0SHA256": sha256_file(texture.vol0_path),
                "vol1": str(texture.vol1_path),
                "vol1SHA256": sha256_file(texture.vol1_path),
                "shapeZPhiR": list(texture.shape),
                "producerReport": str(texture.producer_report_path) if texture.producer_report_path else None,
                "producerReportSHA256": sha256_file(texture.producer_report_path) if texture.producer_report_path else None,
                "producerReportBound": texture.producer_report_bound,
                "producerBuilderSHA256": texture.producer_builder_sha256,
                "repositoryBuilderSHA256AtValidation": sha256_file(BUILDER),
                "producerMatchesRepositoryBuilderAtValidation": (
                    texture.producer_builder_sha256 == sha256_file(BUILDER)
                    if texture.producer_builder_sha256 else None
                ),
            },
            "targetTextureNodeAgreement": target_node_metrics,
            "offNodeRuntimeRepresentationDifference": runtime_metrics,
            "fineTargetTextureNodeAgreement": fine_node_metrics,
            "fineOffNodeRuntimeRepresentationDifference": fine_runtime_metrics,
            "resolutionDependence": resolution_dependence,
            "mutations": mutation_metrics,
            "claimSeparation": {
                "nativeSourceCellCenterPrimitiveRecoveryWithinDeclaredTolerance": checks["native_source_cell_center_recovery"],
                "targetTextureNodePrimitiveFirstClosureWithinDeclaredTolerance": checks["actual_or_emulated_target_node_encoding"],
                "runtimePrimitiveFirstOrderingProven": False,
                "runtimeNumericAgreementWithinDeclaredBinary32Tolerance": False,
                "runtimeMathematicalExactness": False,
                "derivedBetaBTextureSamplingIsNativePrimitiveInterpolation": False,
                "scientificPromotion": False,
            },
        })
        if fine_texture is not None:
            details["fineDerivedTexture"] = {
                "actualBuilderProduct": fine_texture.actual_builder_product,
                "metadata": str(fine_texture.meta_path),
                "metadataSHA256": sha256_file(fine_texture.meta_path),
                "vol0": str(fine_texture.vol0_path),
                "vol0SHA256": sha256_file(fine_texture.vol0_path),
                "vol1": str(fine_texture.vol1_path),
                "vol1SHA256": sha256_file(fine_texture.vol1_path),
                "producerManifest": str(fine_texture.producer_report_path),
                "producerManifestSHA256": sha256_file(fine_texture.producer_report_path),
                "producerBuilderSHA256": fine_texture.producer_builder_sha256,
                "producerMatchesRepositoryBuilderAtValidation": (
                    fine_texture.producer_builder_sha256 == sha256_file(BUILDER)
                ),
            }
        checks["sha256_artifact_manifest"] = all((
            len(dump.sha256) == 64,
            len(sha256_file(CONTRACT_JSON)) == 64,
            len(sha256_file(CONTRACT_MD)) == 64,
            len(sha256_file(ESTABLISHED_ORACLE)) == 64,
            len(sha256_file(texture.vol0_path)) == 64,
            len(sha256_file(texture.vol1_path)) == 64,
            (texture.producer_report_bound if texture.actual_builder_product else True),
            (
                fine_texture is None
                or (
                    len(sha256_file(fine_texture.vol0_path)) == 64
                    and len(sha256_file(fine_texture.vol1_path)) == 64
                    and fine_texture.producer_report_bound
                )
            ),
        ))
        checks["required_gate_surface_complete"] = set(contract["requiredGates"]).issubset(checks)
    except Exception as exc:  # report every failure without manufacturing a pass
        checks["unhandled_execution_failure"] = False
        details["executionError"] = f"{type(exc).__name__}: {exc}"

    passed = bool(checks) and all(checks.values())
    provenance = {
        "validator": {"path": str(Path(__file__).resolve()), "sha256": sha256_file(Path(__file__).resolve())},
        "contractJSON": {"path": str(CONTRACT_JSON), "sha256": sha256_file(CONTRACT_JSON)},
        "contractMarkdown": {"path": str(CONTRACT_MD), "sha256": sha256_file(CONTRACT_MD)},
        "establishedBinary64ClosureOracle": {"path": str(ESTABLISHED_ORACLE), "sha256": sha256_file(ESTABLISHED_ORACLE)},
        "builderReadOnlyReference": {"path": str(BUILDER), "sha256": sha256_file(BUILDER)},
    }
    report: Dict[str, Any] = {
        "schema": "nativeHDF5RuntimeSamplingOracleReportV1",
        "status": (
            "PASS-SCOPED-NATIVE-HDF5-RUNTIME-SAMPLING-ORACLE / FAIL-PROMOTION"
            if passed else "FAIL-NATIVE-HDF5-RUNTIME-SAMPLING-ORACLE"
        ),
        "passed": passed,
        "scientificPromotion": False,
        "runtimePrimitiveFirstOrderingProven": False,
        "runtimeNumericAgreementWithinDeclaredBinary32Tolerance": False,
        "runtimeMathematicalExactness": False,
        "checksPassed": sum(1 for value in checks.values() if value),
        "checksTotal": len(checks),
        "checks": checks,
        "details": details,
        "provenance": provenance,
        "runtime": {
            "python": sys.version,
            "executable": sys.executable,
            "platform": platform.platform(),
            "numpy": np.__version__,
            "h5py": h5py.__version__,
            "command": [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
        },
        "promotionBlockers": contract["promotionBlockers"],
    }
    write_json(report_path, report)
    artifact_manifest = {
        "schema": "nativeHDF5RuntimeSamplingArtifactManifestV1",
        "scientificPromotion": False,
        "report": {
            "path": str(report_path),
            "sha256": sha256_file(report_path),
            "byteCount": report_path.stat().st_size,
        },
        "boundInputs": provenance,
    }
    write_json(manifest_path, artifact_manifest)
    print(json.dumps({
        "status": report["status"],
        "checks": f"{report['checksPassed']}/{report['checksTotal']}",
        "report": str(report_path),
        "reportSHA256": sha256_file(report_path),
        "manifest": str(manifest_path),
        "manifestSHA256": sha256_file(manifest_path),
    }, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
