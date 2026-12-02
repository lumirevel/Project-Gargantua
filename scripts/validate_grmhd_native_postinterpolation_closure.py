#!/usr/bin/env python3
"""Independent FMKS primitive-first interpolation and closure validator.

The production builder is exercised only through its command-line interface.
This file independently implements the pinned FMKS coordinate map, native
trilinear query, HARM primitive four-vector recovery, spherical-KS normal-
observer triad, fluid-frame magnetic boost, and KS->BL invariant audit.  It
also constructs two deliberate legacy mutations: an omitted HARM half-cell
x3 origin and interpolation of already-derived vector components.

Scope is deliberately narrower than a full GRRT benchmark.  Passing proves
the imported primitive/coordinate closure for one frozen fast-light snapshot;
it does not prove slow light, preserve the full native polar domain, or claim
IPOLE/Blacklight image equality.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, Tuple

import h5py
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "Blackhole" / "scripts" / "build_grmhd_volumes.py"
SWIFT_GATE = ROOT / "Blackhole" / "Sources" / "Params" / "ParamsBuilderGRMHDUnits.swift"
DEFAULT_PUBLIC = Path("/private/tmp/blackhole_external_grmhd_v3/torus.out0.05000.h5")
PUBLIC_SHA256 = "80c258fbdae757409179b5dfcdb216ad33b9fc6d50866f441b36f08e950dc7ba"

CLOSURE_SCHEMA = "nativeMKSPostInterpolationClosureV1"
NATIVE_QUERY = (
    "one common binary64 trilinear query on original HARM primitives at "
    "x1=ln(r_M), monotonic-inverse x2(theta;x1), and periodic "
    "x3=phi_KS=phi_BL+G(r_M)"
)
STORED_FRAME = (
    "spherical-KS normal-observer rotation-free orthonormal cylindrical beta "
    "and fluid-comoving b; unchanged RT-COV-1b texture ABI"
)
PRIMITIVE_NAMES = ["rho", "u", "U1", "U2", "U3", "B1", "B2", "B3"]
RESIDUAL_TOLERANCES = {
    "uNormKSMaxAbs": 2.0e-9,
    "uDotBKSMaxAbs": 2.0e-8,
    "bNormComovingKSMaxAbs": 2.0e-8,
    "uReconstructionKSMaxAbs": 2.0e-9,
    "bReconstructionKSMaxAbs": 2.0e-8,
    "uNormBLMaxAbs": 5.0e-8,
    "uDotBBLMaxAbs": 5.0e-8,
    "bSquaredKSBLMaxAbs": 5.0e-8,
    "velocityIdentityMaxAbs": 2.0e-10,
    "triadOrthonormalMaxAbs": 2.0e-10,
}


@dataclass(frozen=True)
class FMKSConfig:
    n1: int = 7
    n2: int = 9
    n3: int = 13
    startx1: float = 0.0
    startx2: float = 0.0
    startx3: float = 0.371
    dx1: float = 0.0
    dx2: float = 1.0 / 9.0
    dx3: float = 2.0 * math.pi / 13.0
    hslope: float = 0.3
    mks_smooth: float = 0.5
    poly_alpha: float = 14.0
    poly_xt: float = 0.82


def fixture_config() -> FMKSConfig:
    n1 = 7
    dx1 = (math.log(8.0) - math.log(2.0)) / float(n1 - 1)
    return FMKSConfig(startx1=math.log(2.0) - 0.5 * dx1, dx1=dx1)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def fmks_theta_derivatives(
    x1: np.ndarray,
    x2: np.ndarray,
    cfg: FMKSConfig,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Independent transcription of the pinned KHARMA/pyharm FMKS map."""
    x1b, x2b = np.broadcast_arrays(
        np.asarray(x1, dtype=np.float64), np.asarray(x2, dtype=np.float64)
    )
    th_g = math.pi * x2b + 0.5 * (1.0 - cfg.hslope) * np.sin(2.0 * math.pi * x2b)
    dth_g = math.pi + (1.0 - cfg.hslope) * math.pi * np.cos(2.0 * math.pi * x2b)
    poly_norm = 0.5 * math.pi / (
        1.0 + (1.0 / (cfg.poly_alpha + 1.0)) / cfg.poly_xt ** cfg.poly_alpha
    )
    y = 2.0 * x2b - 1.0
    th_j = (
        poly_norm
        * y
        * (1.0 + (y / cfg.poly_xt) ** cfg.poly_alpha / (cfg.poly_alpha + 1.0))
        + 0.5 * math.pi
    )
    dth_j = 2.0 * poly_norm * (1.0 + (y / cfg.poly_xt) ** cfg.poly_alpha)
    blend = np.exp(cfg.mks_smooth * (cfg.startx1 - x1b))
    theta = th_g + blend * (th_j - th_g)
    dtheta_dx1 = -cfg.mks_smooth * blend * (th_j - th_g)
    dtheta_dx2 = dth_g + blend * (dth_j - dth_g)
    if np.any(~np.isfinite(theta)) or np.any(dtheta_dx2 <= 0.0):
        raise ValueError("independent FMKS oracle found non-monotonic/non-finite theta")
    return theta, dtheta_dx1, dtheta_dx2


def write_fmks_fixture(path: Path, spin: float, cfg: FMKSConfig) -> None:
    x1 = cfg.startx1 + (np.arange(cfg.n1, dtype=np.float64) + 0.5) * cfg.dx1
    x2 = cfg.startx2 + (np.arange(cfg.n2, dtype=np.float64) + 0.5) * cfg.dx2
    x3 = cfg.startx3 + (np.arange(cfg.n3, dtype=np.float64) + 0.5) * cfg.dx3
    xx1, xx2, phi = np.meshgrid(x1, x2, x3, indexing="ij")
    xn = (xx1 - np.mean(x1)) / max(float(np.ptp(x1)), 1.0e-12)
    yn = 2.0 * xx2 - 1.0

    rho = (
        1.45 + 0.18 * xn + 0.09 * yn
        + 0.21 * np.cos(phi + 0.37 * xx1)
        + 0.055 * np.sin(2.0 * phi - 0.42 * xx2)
    )
    uu = (
        0.42 + 0.045 * xn - 0.025 * yn
        + 0.075 * np.cos(phi - 0.29 * xx1)
        + 0.018 * np.sin(3.0 * phi + 0.31 * xx2)
    )
    u1 = 0.11 * np.sin(phi + 0.83 * xx1) + 0.035 * yn + 0.018 * xn * np.cos(2.0 * phi)
    u2 = 0.065 * np.cos(2.0 * phi - 0.47 * xx1) - 0.028 * xn + 0.014 * yn * np.sin(phi)
    u3 = 0.13 * np.sin(phi - 0.61 * xx2) + 0.045 * xn * yn + 0.022 * np.cos(3.0 * phi)
    b1 = 0.085 * np.cos(phi + 0.52 * xx1) + 0.021 * yn
    b2 = 0.073 * np.sin(2.0 * phi - 0.33 * xx1) + 0.019 * xn
    b3 = 0.096 * np.cos(phi + 0.71 * xx2) - 0.024 * xn * yn
    prims = np.stack((rho, uu, u1, u2, u3, b1, b2, b3), axis=-1).astype(np.float32)
    if np.any(prims[..., 0] <= 0.0) or np.any(prims[..., 1] <= 0.0):
        raise AssertionError("fixture thermodynamic primitives must be positive")

    path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(path, "w") as h5:
        h5.create_dataset("prims", data=prims)
        header = h5.create_group("header")
        header.create_dataset(
            "prim_names",
            data=np.asarray([b"RHO", b"UU", b"U1", b"U2", b"U3", b"B1", b"B2", b"B3"], dtype="S20"),
        )
        header.create_dataset("version", data=np.bytes_("KHARMA independent native closure fixture"))
        header.create_dataset("base", data=np.bytes_("SPHERICAL_KS"))
        for key in ("coordinates", "metric", "transform"):
            header.create_dataset(key, data=np.bytes_("FMKS"))
        for key, value in (
            ("a", spin), ("n1", cfg.n1), ("n2", cfg.n2), ("n3", cfg.n3),
            ("ng", 0), ("numlevel", 1), ("startx1", cfg.startx1),
            ("startx2", cfg.startx2), ("startx3", cfg.startx3),
            ("dx1", cfg.dx1), ("dx2", cfg.dx2), ("dx3", cfg.dx3),
            ("hslope", cfg.hslope), ("mks_smooth", cfg.mks_smooth),
            ("poly_alpha", cfg.poly_alpha), ("poly_xt", cfg.poly_xt),
        ):
            header.create_dataset(key, data=value)
        geom = header.create_group("geom")
        for key, value in (
            ("startx1", cfg.startx1), ("startx2", cfg.startx2),
            ("startx3", cfg.startx3), ("dx1", cfg.dx1),
            ("dx2", cfg.dx2), ("dx3", cfg.dx3),
        ):
            geom.create_dataset(key, data=value)
        fmks = geom.create_group("fmks")
        for key, value in (
            ("a", spin), ("hslope", cfg.hslope), ("mks_smooth", cfg.mks_smooth),
            ("poly_alpha", cfg.poly_alpha), ("poly_xt", cfg.poly_xt),
        ):
            fmks.create_dataset(key, data=value)


def kerr_shift(radius_m: np.ndarray, spin: float) -> np.ndarray:
    r = np.asarray(radius_m, dtype=np.float64)
    a = float(spin)
    if not math.isfinite(a) or abs(a) > 1.0:
        raise ValueError("independent shift requires finite |a|<=1")
    s = math.sqrt(max(0.0, 1.0 - a * a))
    r_plus = 1.0 + s
    if np.any(~np.isfinite(r)) or np.any(r <= r_plus):
        raise ValueError("Boyer-Lindquist position map is undefined at/inside r_+")
    if a == 0.0:
        return np.zeros_like(r)
    if s == 0.0:
        return -a / (r - 1.0)
    # Preserve the specified stable evaluation order because the sidecar hash
    # binds the actual binary64 query weights, not only the analytic identity.
    ratio = s / (r - 1.0)
    atanh_over_s = np.arctanh(ratio) / s
    return -a * atanh_over_s


def invert_fmks_theta(
    x1: np.ndarray,
    theta: np.ndarray,
    x2_centers: np.ndarray,
    cfg: FMKSConfig,
) -> Tuple[np.ndarray, float]:
    x1q, thq = np.broadcast_arrays(np.asarray(x1), np.asarray(theta))
    lo = np.full(x1q.shape, float(x2_centers[0]))
    hi = np.full(x1q.shape, float(x2_centers[-1]))
    th_lo = fmks_theta_derivatives(x1q, lo, cfg)[0]
    th_hi = fmks_theta_derivatives(x1q, hi, cfg)[0]
    if np.any(thq < th_lo) or np.any(thq > th_hi):
        raise ValueError("target theta is outside independent FMKS cell-center support")
    for _ in range(72):
        mid = 0.5 * (lo + hi)
        th_mid = fmks_theta_derivatives(x1q, mid, cfg)[0]
        take_lo = th_mid < thq
        lo = np.where(take_lo, mid, lo)
        hi = np.where(take_lo, hi, mid)
    result = 0.5 * (lo + hi)
    residual = float(np.max(np.abs(fmks_theta_derivatives(x1q, result, cfg)[0] - thq)))
    return result, residual


def query_plan(
    cfg: FMKSConfig,
    spin: float,
    nr: int,
    nphi: int,
    nz: int,
    r_min_rs: float,
    r_max_rs: float,
    z_max_rs: float,
) -> Dict[str, Any]:
    x1c = cfg.startx1 + (np.arange(cfg.n1, dtype=np.float64) + 0.5) * cfg.dx1
    x2c = cfg.startx2 + (np.arange(cfg.n2, dtype=np.float64) + 0.5) * cfg.dx2
    r = np.linspace(r_min_rs, r_max_rs, nr, dtype=np.float64)
    z = np.linspace(-z_max_rs, z_max_rs, nz, dtype=np.float64)
    rr, zz = np.meshgrid(r, z, indexing="xy")
    r_m = (2.0 * np.sqrt(rr * rr + zz * zz)).reshape(-1)
    theta = np.arctan2(np.maximum(rr, 0.0), zz).reshape(-1)
    x1q = np.log(r_m)
    if np.any(x1q < x1c[0]) or np.any(x1q > x1c[-1]):
        raise ValueError("target radius outside fixture cell-center support")
    x2q, theta_residual = invert_fmks_theta(x1q, theta, x2c, cfg)

    i1_hi = np.clip(np.searchsorted(x1c, x1q, side="right"), 1, cfg.n1 - 1)
    i1_lo = i1_hi - 1
    w1 = (x1q - x1c[i1_lo]) / (x1c[i1_hi] - x1c[i1_lo])
    i2_hi = np.clip(np.searchsorted(x2c, x2q, side="right"), 1, cfg.n2 - 1)
    i2_lo = i2_hi - 1
    w2 = (x2q - x2c[i2_lo]) / (x2c[i2_hi] - x2c[i2_lo])
    if np.any((w1 < 0.0) | (w1 > 1.0)) or np.any((w2 < 0.0) | (w2 > 1.0)):
        raise ValueError("independent native query attempted extrapolation")

    shift = kerr_shift(r_m, spin)
    phi_bl = 2.0 * math.pi * np.arange(nphi, dtype=np.float64) / float(nphi)
    q3 = (
        phi_bl[None, :] + shift[:, None] - (cfg.startx3 + 0.5 * cfg.dx3)
    ) / cfg.dx3
    q3_floor = np.floor(q3)
    i3_lo = q3_floor.astype(np.int64) % cfg.n3
    i3_hi = (i3_lo + 1) % cfg.n3
    w3 = q3 - q3_floor
    return {
        "sourceShape": (cfg.n1, cfg.n2, cfg.n3),
        "outputShape": (nz, nphi, nr),
        "x1Lo": i1_lo, "x1Hi": i1_hi, "x2Lo": i2_lo, "x2Hi": i2_hi,
        "wx1": w1, "wx2": w2, "phiShift": shift,
        "phiLower": i3_lo, "phiUpper": i3_hi, "phiFraction": w3,
        "rM": r_m, "theta": theta, "x1": x1q, "x2": x2q,
        "thetaInverseMaxAbsResidual": theta_residual,
        "startx3": cfg.startx3, "dx3": cfg.dx3,
    }


def hash_query_plan(plan: Dict[str, Any], spin: float) -> str:
    digest = hashlib.sha256()
    scalars: Iterable[Tuple[str, object]] = (
        ("sourceShape", ",".join(str(v) for v in plan["sourceShape"])),
        ("outputShape", ",".join(str(v) for v in plan["outputShape"])),
        ("spin", format(float(spin), ".17g")),
        ("startx3", format(float(plan["startx3"]), ".17g")),
        ("dx3", format(float(plan["dx3"]), ".17g")),
    )
    for label, value in scalars:
        digest.update(label.encode("utf-8")); digest.update(b"\0")
        digest.update(str(value).encode("ascii")); digest.update(b"\0")
    arrays: Iterable[Tuple[str, np.ndarray]] = (
        ("x1Lo", np.asarray(plan["x1Lo"], dtype="<i8")),
        ("x1Hi", np.asarray(plan["x1Hi"], dtype="<i8")),
        ("x2Lo", np.asarray(plan["x2Lo"], dtype="<i8")),
        ("x2Hi", np.asarray(plan["x2Hi"], dtype="<i8")),
        ("wx1", np.asarray(plan["wx1"], dtype="<f8")),
        ("wx2", np.asarray(plan["wx2"], dtype="<f8")),
        ("phiShift", np.asarray(plan["phiShift"], dtype="<f8")),
        ("phiLower", np.asarray(plan["phiLower"], dtype="<i8")),
        ("phiUpper", np.asarray(plan["phiUpper"], dtype="<i8")),
        ("phiFraction", np.asarray(plan["phiFraction"], dtype="<f8")),
        ("rM", np.asarray(plan["rM"], dtype="<f8")),
        ("theta", np.asarray(plan["theta"], dtype="<f8")),
    )
    for label, value in arrays:
        array = np.ascontiguousarray(value)
        digest.update(label.encode("utf-8")); digest.update(b"\0")
        digest.update(array.dtype.str.encode("ascii")); digest.update(b"\0")
        digest.update(np.asarray(array.shape, dtype="<i8").tobytes())
        digest.update(array.tobytes())
    return digest.hexdigest()


def sample_native(primitive: np.ndarray, plan: Dict[str, Any]) -> np.ndarray:
    values = np.asarray(primitive, dtype=np.float64)
    if values.shape != tuple(plan["sourceShape"]):
        raise ValueError("independent sampler source shape mismatch")
    l1, h1 = plan["x1Lo"], plan["x1Hi"]
    l2, h2 = plan["x2Lo"], plan["x2Hi"]
    w1, w2 = plan["wx1"], plan["wx2"]
    v0 = values[l1, l2, :] * (1.0 - w1[:, None]) + values[h1, l2, :] * w1[:, None]
    v1 = values[l1, h2, :] * (1.0 - w1[:, None]) + values[h1, h2, :] * w1[:, None]
    rows = v0 * (1.0 - w2[:, None]) + v1 * w2[:, None]
    sampled = (
        np.take_along_axis(rows, plan["phiLower"], axis=1) * (1.0 - plan["phiFraction"])
        + np.take_along_axis(rows, plan["phiUpper"], axis=1) * plan["phiFraction"]
    )
    nz, nphi, nr = plan["outputShape"]
    return sampled.reshape(nz, nr, nphi).transpose(0, 2, 1)


def ks_covariant_metric(r: np.ndarray, theta: np.ndarray, spin: float) -> np.ndarray:
    rr, th = np.broadcast_arrays(np.asarray(r), np.asarray(theta))
    a = float(spin)
    sin2 = np.sin(th) ** 2
    sigma = rr * rr + a * a * np.cos(th) ** 2
    f = 2.0 * rr / sigma
    g = np.zeros((*rr.shape, 4, 4), dtype=np.float64)
    g[..., 0, 0] = -1.0 + f
    g[..., 0, 1] = g[..., 1, 0] = f
    g[..., 0, 3] = g[..., 3, 0] = -a * f * sin2
    g[..., 1, 1] = 1.0 + f
    g[..., 1, 3] = g[..., 3, 1] = -a * sin2 * (1.0 + f)
    g[..., 2, 2] = sigma
    g[..., 3, 3] = sin2 * (sigma + a * a * sin2 * (1.0 + f))
    return g


def bl_covariant_metric(r: np.ndarray, theta: np.ndarray, spin: float) -> np.ndarray:
    rr, th = np.broadcast_arrays(np.asarray(r), np.asarray(theta))
    a = float(spin)
    sigma = rr * rr + a * a * np.cos(th) ** 2
    delta = rr * rr - 2.0 * rr + a * a
    sin2 = np.sin(th) ** 2
    g = np.zeros((*rr.shape, 4, 4), dtype=np.float64)
    g[..., 0, 0] = -(1.0 - 2.0 * rr / sigma)
    g[..., 0, 3] = g[..., 3, 0] = -2.0 * a * rr * sin2 / sigma
    g[..., 1, 1] = sigma / delta
    g[..., 2, 2] = sigma
    g[..., 3, 3] = sin2 * (rr * rr + a * a + 2.0 * a * a * rr * sin2 / sigma)
    return g


def native_geometry(
    x1: np.ndarray, x2: np.ndarray, spin: float, cfg: FMKSConfig
) -> Dict[str, np.ndarray]:
    x1b, x2b = np.broadcast_arrays(np.asarray(x1), np.asarray(x2))
    r = np.exp(x1b)
    theta, dth1, dth2 = fmks_theta_derivatives(x1b, x2b, cfg)
    jac = np.zeros((*r.shape, 4, 4), dtype=np.float64)
    jac[..., 0, 0] = 1.0
    jac[..., 1, 1] = r
    jac[..., 2, 1] = dth1
    jac[..., 2, 2] = dth2
    jac[..., 3, 3] = 1.0
    ks_cov = ks_covariant_metric(r, theta, spin)
    native_cov = np.einsum("...ma,...mn,...nb->...ab", jac, ks_cov, jac, optimize=True)
    return {
        "r": r, "theta": theta, "jacobian": jac, "ksCov": ks_cov,
        "ksCon": np.linalg.inv(ks_cov), "nativeCov": native_cov,
        "nativeCon": np.linalg.inv(native_cov),
    }


def normal_observer_triad(ks_cov: np.ndarray) -> np.ndarray:
    grr = ks_cov[..., 1, 1]
    gtt = ks_cov[..., 2, 2]
    grp = ks_cov[..., 1, 3]
    gpp = ks_cov[..., 3, 3]
    pnorm = np.sqrt(gpp - grp * grp / grr)
    triad = np.zeros((*ks_cov.shape[:-2], 3, 3), dtype=np.float64)
    triad[..., 0, 0] = 1.0 / np.sqrt(grr)
    triad[..., 1, 1] = 1.0 / np.sqrt(gtt)
    triad[..., 2, 0] = -(grp / grr) / pnorm
    triad[..., 2, 2] = 1.0 / pnorm
    return triad


def independent_closure(
    x1: np.ndarray,
    x2: np.ndarray,
    utilde: np.ndarray,
    b_primitive: np.ndarray,
    spin: float,
    cfg: FMKSConfig,
) -> Tuple[Tuple[np.ndarray, ...], Tuple[np.ndarray, ...], Dict[str, float]]:
    geom = native_geometry(x1, x2, spin, cfg)
    native_cov, native_con = geom["nativeCov"], geom["nativeCon"]
    qsq = np.einsum("...ij,...pi,...pj->...p", native_cov[..., 1:, 1:], utilde, utilde)
    gamma = np.sqrt(1.0 + qsq)
    alpha = 1.0 / np.sqrt(-native_con[..., 0, 0])
    u_native = np.empty((*utilde.shape[:-1], 4), dtype=np.float64)
    u_native[..., 0] = gamma / alpha[..., None]
    u_native[..., 1:] = utilde - (
        gamma[..., None] * alpha[..., None, None] * native_con[..., 0, 1:][..., None, :]
    )
    u_native_cov = np.einsum("...mn,...pn->...pm", native_cov, u_native)
    b_native = np.empty_like(u_native)
    b_native[..., 0] = np.sum(b_primitive * u_native_cov[..., 1:], axis=-1)
    b_native[..., 1:] = (
        b_primitive + b_native[..., 0, None] * u_native[..., 1:]
    ) / u_native[..., 0, None]

    jac, ks_cov, ks_con = geom["jacobian"], geom["ksCov"], geom["ksCon"]
    u_ks = np.einsum("...ma,...pa->...pm", jac, u_native)
    b_ks = np.einsum("...ma,...pa->...pm", jac, b_native)
    u_ks_cov = np.einsum("...mn,...pn->...pm", ks_cov, u_ks)
    b_ks_cov = np.einsum("...mn,...pn->...pm", ks_cov, b_ks)
    triad = normal_observer_triad(ks_cov)
    triad_metric = np.einsum("...ai,...ij,...bj->...ab", triad, ks_cov[..., 1:, 1:], triad)
    u_hat = np.einsum("...pi,...ai->...pa", u_ks_cov[..., 1:], triad)
    velocity = u_hat / gamma[..., None]
    b_euler = np.einsum("...pi,...ai->...pa", b_ks_cov[..., 1:], triad)
    lapse = 1.0 / np.sqrt(-ks_con[..., 0, 0])
    b_time = lapse[..., None] * b_ks[..., 0]
    v_dot_b = np.sum(velocity * b_euler, axis=-1)
    coefficient = gamma * gamma / (gamma + 1.0) * v_dot_b - gamma * b_time
    b_comoving = b_euler + coefficient[..., None] * velocity

    normal = -lapse[..., None] * ks_con[..., :, 0]
    axes = np.zeros((*triad.shape[:-2], 3, 4), dtype=np.float64)
    axes[..., :, 1:] = triad
    u_reconstructed = gamma[..., None] * (
        normal[..., None, :] + np.einsum("...pa,...am->...pm", velocity, axes)
    )
    rest_dot = np.sum(velocity * b_comoving, axis=-1)
    b_time_reconstructed = gamma * rest_dot
    b_space_reconstructed = b_comoving + (
        gamma * gamma / (gamma + 1.0) * rest_dot
    )[..., None] * velocity
    b_reconstructed = b_time_reconstructed[..., None] * normal[..., None, :] + np.einsum(
        "...pa,...am->...pm", b_space_reconstructed, axes
    )

    r, theta = geom["r"], geom["theta"]
    delta = r * r - 2.0 * r + spin * spin
    u_bl, b_bl = u_ks.copy(), b_ks.copy()
    u_bl[..., 0] = u_ks[..., 0] - (2.0 * r / delta)[..., None] * u_ks[..., 1]
    u_bl[..., 3] = u_ks[..., 3] - (spin / delta)[..., None] * u_ks[..., 1]
    b_bl[..., 0] = b_ks[..., 0] - (2.0 * r / delta)[..., None] * b_ks[..., 1]
    b_bl[..., 3] = b_ks[..., 3] - (spin / delta)[..., None] * b_ks[..., 1]
    bl_cov = bl_covariant_metric(r, theta, spin)
    u_bl_cov = np.einsum("...mn,...pn->...pm", bl_cov, u_bl)
    b_bl_cov = np.einsum("...mn,...pn->...pm", bl_cov, b_bl)
    b_sq_ks = np.einsum("...pm,...pm->...p", b_ks_cov, b_ks)
    b_sq_bl = np.einsum("...pm,...pm->...p", b_bl_cov, b_bl)
    v2 = np.sum(velocity * velocity, axis=-1)
    residuals = {
        "uNormKSMaxAbs": float(np.max(np.abs(np.einsum("...pm,...pm->...p", u_ks_cov, u_ks) + 1.0))),
        "uDotBKSMaxAbs": float(np.max(np.abs(np.einsum("...pm,...pm->...p", u_ks_cov, b_ks)))),
        "bNormComovingKSMaxAbs": float(np.max(np.abs(b_sq_ks - np.sum(b_comoving ** 2, axis=-1)))),
        "uReconstructionKSMaxAbs": float(np.max(np.abs(u_reconstructed - u_ks))),
        "bReconstructionKSMaxAbs": float(np.max(np.abs(b_reconstructed - b_ks))),
        "uNormBLMaxAbs": float(np.max(np.abs(np.einsum("...pm,...pm->...p", u_bl_cov, u_bl) + 1.0))),
        "uDotBBLMaxAbs": float(np.max(np.abs(np.einsum("...pm,...pm->...p", u_bl_cov, b_bl)))),
        "bSquaredKSBLMaxAbs": float(np.max(np.abs(b_sq_ks - b_sq_bl))),
        "velocityIdentityMaxAbs": float(np.max(np.abs(v2 - (1.0 - 1.0 / gamma ** 2)))),
        "triadOrthonormalMaxAbs": float(np.max(np.abs(triad_metric - np.eye(3)))),
    }
    sin_th, cos_th = np.sin(theta)[..., None], np.cos(theta)[..., None]
    velocity_cyl = (
        sin_th * velocity[..., 0] + cos_th * velocity[..., 1],
        velocity[..., 2],
        cos_th * velocity[..., 0] - sin_th * velocity[..., 1],
    )
    b_cyl = (
        sin_th * b_comoving[..., 0] + cos_th * b_comoving[..., 1],
        b_comoving[..., 2],
        cos_th * b_comoving[..., 0] - sin_th * b_comoving[..., 1],
    )
    return velocity_cyl, b_cyl, residuals


def target_closure(
    sampled: Dict[str, np.ndarray], plan: Dict[str, Any], spin: float, cfg: FMKSConfig
) -> Tuple[Dict[str, np.ndarray], Dict[str, float]]:
    nz, nphi, nr = plan["outputShape"]
    rows = lambda value: value.transpose(0, 2, 1).reshape(nz * nr, nphi)
    utilde = np.stack([rows(sampled[key]) for key in ("U1", "U2", "U3")], axis=-1)
    bprim = np.stack([rows(sampled[key]) for key in ("B1", "B2", "B3")], axis=-1)
    velocity, magnetic, residuals = independent_closure(
        plan["x1"], plan["x2"], utilde, bprim, spin, cfg
    )
    texture = lambda value: value.reshape(nz, nr, nphi).transpose(0, 2, 1)
    return {
        "betaR": texture(velocity[0]), "betaPhi": texture(velocity[1]),
        "betaZ": texture(velocity[2]), "bR": texture(magnetic[0]),
        "bPhi": texture(magnetic[1]), "bZ": texture(magnetic[2]),
    }, residuals


def prederived_mutation(
    primitives: Dict[str, np.ndarray], plan: Dict[str, Any], spin: float, cfg: FMKSConfig
) -> Dict[str, np.ndarray]:
    x1 = cfg.startx1 + (np.arange(cfg.n1, dtype=np.float64) + 0.5) * cfg.dx1
    x2 = cfg.startx2 + (np.arange(cfg.n2, dtype=np.float64) + 0.5) * cfg.dx2
    x1g, x2g = np.meshgrid(x1, x2, indexing="ij")
    utilde = np.stack([primitives[key] for key in ("U1", "U2", "U3")], axis=-1)
    bprim = np.stack([primitives[key] for key in ("B1", "B2", "B3")], axis=-1)
    velocity, magnetic, _ = independent_closure(x1g, x2g, utilde, bprim, spin, cfg)
    return {
        "betaR": sample_native(velocity[0], plan),
        "betaPhi": sample_native(velocity[1], plan),
        "betaZ": sample_native(velocity[2], plan),
        "bR": sample_native(magnetic[0], plan),
        "bPhi": sample_native(magnetic[1], plan),
        "bZ": sample_native(magnetic[2], plan),
    }


def run_builder(source: Path, output: Path, args: list[str]) -> Tuple[Dict[str, Any], list[str]]:
    output.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, str(BUILDER), "--input", str(source),
        "--vol0", str(output / "vol0.bin"), "--vol1", str(output / "vol1.bin"),
        "--meta", str(output / "meta.json"), *args,
    ]
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=False)
    (output / "builder.stdout.txt").write_text(proc.stdout, encoding="utf-8")
    (output / "builder.stderr.txt").write_text(proc.stderr, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"builder failed ({proc.returncode})\n{proc.stderr}")
    return json.loads((output / "meta.json").read_text(encoding="utf-8")), cmd


def run_builder_failure(source: Path, output: Path, args: list[str]) -> Tuple[bool, str]:
    output.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, str(BUILDER), "--input", str(source),
        "--vol0", str(output / "vol0.bin"), "--vol1", str(output / "vol1.bin"),
        "--meta", str(output / "meta.json"), *args,
    ]
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=False)
    (output / "builder.stdout.txt").write_text(proc.stdout, encoding="utf-8")
    (output / "builder.stderr.txt").write_text(proc.stderr, encoding="utf-8")
    return proc.returncode != 0, proc.stderr


def strict_metadata(meta: Dict[str, Any], spin: float) -> bool:
    try:
        source = meta["sourceFormat"]
        mapping = meta["mapping"]
        azimuth = mapping["azimuthTransform"]
        closure = mapping["postInterpolationClosure"]
        diagnostics = closure["diagnostics"]
        residuals = diagnostics["residuals"]
        tolerances = diagnostics["tolerances"]
        digest = closure["queryPlanSHA256"]
        residuals_valid = (
            set(residuals) == set(RESIDUAL_TOLERANCES)
            and set(tolerances) == set(RESIDUAL_TOLERANCES)
            and all(
                math.isfinite(float(residuals[key]))
                and 0.0 <= float(residuals[key]) <= float(tolerances[key])
                and float(tolerances[key]) == RESIDUAL_TOLERANCES[key]
                for key in RESIDUAL_TOLERANCES
            )
        )
        horizon = 1.0 + math.sqrt(max(0.0, 1.0 - spin * spin))
        return all((
            source["type"] == "primitive_prims",
            source["coordinates"] == "FMKS",
            source["baseCoordinates"] == "SPHERICAL_KS",
            source["spin"] == spin,
            source["vectorTransformScientific"] is True,
            source["vectorClosureOrder"] == "native-primitives-first-then-target-closure",
            source["derivedVectorFieldsInterpolated"] is False,
            mapping["sourceTheta"] == "target theta exactly inverted through theta(x1,x2) before native primitive interpolation",
            mapping["scalarInterpolation"] == NATIVE_QUERY,
            azimuth["spin"] == spin,
            math.isclose(float(azimuth["horizonRadiusM"]), horizon, rel_tol=0.0, abs_tol=2e-15),
            azimuth["interpolation"] == NATIVE_QUERY,
            azimuth["sourcePhiGrid"] == "HARM cell centers x3_k=startx3+(k+1/2)dx3",
            azimuth["sourceIndexQuery"] == "(phi_BL_j+G(r_M)-(startx3+0.5*dx3))/dx3 modulo sourcePhiBins",
            azimuth["sourceCellCenterOffsetApplied"] is True,
            azimuth["nativeFMKSPostInterpolationClosureValidated"] is True,
            azimuth["slowLightValidated"] is False,
            azimuth["fullNativeFMKSSnapshotParityClaim"] is False,
            closure["schema"] == CLOSURE_SCHEMA,
            closure["applied"] is True and closure["validated"] is True,
            closure["primitiveInputs"] == PRIMITIVE_NAMES,
            closure["query"] == NATIVE_QUERY,
            isinstance(digest, str) and len(digest) == 64
            and all(char in "0123456789abcdef" for char in digest),
            closure["sameQueryCoordinatesAndWeightsForAllPrimitives"] is True,
            closure["derivedFieldsInterpolated"] is False,
            closure["metricAndJacobianReconstructedAtTarget"] is True,
            closure["fourVelocityNormalizedAfterInterpolation"] is True,
            closure["magneticFourVectorReconstructedAfterInterpolation"] is True,
            closure["electronClosureAfterInterpolation"] is True,
            closure["storedFrame"] == STORED_FRAME,
            closure["ksToBLVectorBasisInvariantAudit"] is True,
            closure["sourceCellCenterOffsetApplied"] is True,
            closure["filteringApplied"] is False and closure["contrastApplied"] is False,
            diagnostics["closureSchema"] == CLOSURE_SCHEMA,
            diagnostics["storedFrame"] == STORED_FRAME,
            residuals_valid,
            closure["fullVerticalDomainPreserved"] is False,
            closure["slowLightValidated"] is False,
            closure["fullNativeFMKSSnapshotParityClaim"] is False,
            closure["scientificPromotion"] is False,
            meta["sourceFidelity"]["resolvedPolicy"] == "source-faithful",
            meta["sourceFidelity"]["postprocessModified"] is False,
        ))
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def mutate(meta: Dict[str, Any], path: Tuple[str, ...], value: Any) -> Dict[str, Any]:
    result = copy.deepcopy(meta)
    target = result
    for key in path[:-1]:
        target = target[key]
    if value is ...:
        target.pop(path[-1], None)
    else:
        target[path[-1]] = value
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="/private/tmp/bh_grmhd_native_postinterp_closure")
    parser.add_argument("--public-snapshot", default=str(DEFAULT_PUBLIC))
    parser.add_argument("--skip-public", action="store_true")
    args = parser.parse_args()
    out_dir = Path(args.out_dir).expanduser().resolve()
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = fixture_config()
    grid = {"nr": 6, "nphi": 11, "nz": 5, "rMin": 1.2, "rMax": 3.3, "zMax": 0.2}
    base_args = [
        "--nr", str(grid["nr"]), "--nphi", str(grid["nphi"]), "--nz", str(grid["nz"]),
        "--r-min", str(grid["rMin"]), "--r-max", str(grid["rMax"]),
        "--r-warp", "1", "--z-max", str(grid["zMax"]), "--native-3d", "on",
        "--primitive-vector-mode", "exact", "--source-fidelity-policy", "source-faithful",
        "--electron-model", "single-temp", "--u-to-thetae", "1",
    ]
    checks: Dict[str, bool] = {}
    details: Dict[str, Any] = {}

    fixture_p = out_dir / "synthetic_fmks_ap06.h5"
    fixture_n = out_dir / "synthetic_fmks_am06.h5"
    write_fmks_fixture(fixture_p, 0.6, cfg)
    write_fmks_fixture(fixture_n, -0.6, cfg)
    meta_p, cmd_p = run_builder(fixture_p, out_dir / "synthetic_ap06", base_args)
    meta_n, cmd_n = run_builder(fixture_n, out_dir / "synthetic_am06", base_args)
    checks["positive_and_negative_signed_spin_strict_metadata"] = (
        strict_metadata(meta_p, 0.6) and strict_metadata(meta_n, -0.6)
    )

    with h5py.File(fixture_p, "r") as h5:
        raw = np.asarray(h5["prims"], dtype=np.float64)
    primitives = {name: raw[..., index] for index, name in enumerate(PRIMITIVE_NAMES)}
    plan = query_plan(
        cfg, 0.6, grid["nr"], grid["nphi"], grid["nz"],
        grid["rMin"], grid["rMax"], grid["zMax"],
    )
    sampled = {name: sample_native(value, plan) for name, value in primitives.items()}
    expected_vectors, independent_residuals = target_closure(sampled, plan, 0.6, cfg)
    expected_channels = {
        "logRho": np.log(sampled["rho"]),
        "logThetae": np.log(sampled["u"] / sampled["rho"]),
        **expected_vectors,
    }
    shape = (grid["nz"], grid["nphi"], grid["nr"], 4)
    vol0 = np.fromfile(out_dir / "synthetic_ap06" / "vol0.bin", dtype=np.float32).reshape(shape)
    vol1 = np.fromfile(out_dir / "synthetic_ap06" / "vol1.bin", dtype=np.float32).reshape(shape)
    actual_channels = {
        "logRho": vol0[..., 0].astype(np.float64),
        "logThetae": vol0[..., 1].astype(np.float64),
        "betaR": vol0[..., 2].astype(np.float64),
        "betaPhi": vol0[..., 3].astype(np.float64),
        "betaZ": vol1[..., 0].astype(np.float64),
        "bR": vol1[..., 1].astype(np.float64),
        "bPhi": vol1[..., 2].astype(np.float64),
        "bZ": vol1[..., 3].astype(np.float64),
    }
    channel_errors = {
        key: float(np.max(np.abs(actual_channels[key] - expected_channels[key])))
        for key in expected_channels
    }
    checks["all_eight_texture_channels_match_independent_primitive_first_oracle"] = (
        max(channel_errors.values()) < 4.0e-7
    )
    checks["independent_ks_bl_invariant_residuals_within_contract"] = all(
        math.isfinite(independent_residuals[key])
        and independent_residuals[key] <= RESIDUAL_TOLERANCES[key]
        for key in RESIDUAL_TOLERANCES
    )
    sidecar_residuals = meta_p["mapping"]["postInterpolationClosure"]["diagnostics"]["residuals"]
    residual_deltas = {
        key: abs(float(sidecar_residuals[key]) - independent_residuals[key])
        for key in RESIDUAL_TOLERANCES
    }
    checks["sidecar_invariant_ledger_matches_independent_reconstruction"] = (
        max(residual_deltas.values()) < 2.0e-14
    )

    independent_hash = hash_query_plan(plan, 0.6)
    sidecar_hash = meta_p["mapping"]["postInterpolationClosure"]["queryPlanSHA256"]
    checks["query_plan_sha256_reproduced_independently"] = independent_hash == sidecar_hash
    checks["fmks_theta_inverse_is_absolute_and_converged"] = (
        plan["thetaInverseMaxAbsResidual"] <= 8.0e-13
        and abs(
            float(meta_p["mapping"]["postInterpolationClosure"]["thetaInverseMaxAbsResidual"])
            - plan["thetaInverseMaxAbsResidual"]
        ) < 2.0e-15
    )

    # Absolute x3-origin mutation: omit +1/2 dx3 while keeping all other query
    # coordinates fixed.  This cannot be hidden by a relative spin-phase test.
    wrong_plan = dict(plan)
    phi_bl = 2.0 * math.pi * np.arange(grid["nphi"], dtype=np.float64) / grid["nphi"]
    q_wrong = (
        phi_bl[None, :] + plan["phiShift"][:, None] - cfg.startx3
    ) / cfg.dx3
    q_floor = np.floor(q_wrong)
    wrong_plan["phiLower"] = q_floor.astype(np.int64) % cfg.n3
    wrong_plan["phiUpper"] = (wrong_plan["phiLower"] + 1) % cfg.n3
    wrong_plan["phiFraction"] = q_wrong - q_floor
    wrong_rho = sample_native(primitives["rho"], wrong_plan)
    half_cell_mutation_error = float(np.max(np.abs(wrong_rho - sampled["rho"])))
    checks["omitted_harm_half_cell_origin_mutation_detected"] = half_cell_mutation_error > 0.025

    prederived = prederived_mutation(primitives, plan, 0.6, cfg)
    prederived_errors = {
        key: float(np.max(np.abs(prederived[key] - expected_vectors[key])))
        for key in expected_vectors
    }
    checks["preinterpolate_derived_vector_mutation_detected"] = (
        max(prederived_errors.values()) > 2.0e-3
        and max(channel_errors[key] for key in expected_vectors) < 4.0e-7
    )

    # Negative spin must change the sign of G without an internal a>=0 clamp.
    plan_n = query_plan(
        cfg, -0.6, grid["nr"], grid["nphi"], grid["nz"],
        grid["rMin"], grid["rMax"], grid["zMax"],
    )
    checks["signed_spin_query_is_exactly_odd"] = np.array_equal(
        plan_n["phiShift"], -plan["phiShift"]
    )
    vol0_n = np.fromfile(out_dir / "synthetic_am06" / "vol0.bin", dtype=np.float32).reshape(shape)
    rho_n_expected = sample_native(primitives["rho"], plan_n)
    negative_rho_error = float(np.max(np.abs(np.exp(vol0_n[..., 0]) - rho_n_expected)))
    checks["negative_spin_actual_build_matches_signed_oracle"] = negative_rho_error < 4.0e-7

    horizon_norm = 0.5 * (1.0 + math.sqrt(1.0 - 0.6 * 0.6))
    horizon_args = base_args.copy()
    horizon_args[horizon_args.index("--r-min") + 1] = format(horizon_norm, ".17g")
    horizon_failed, horizon_stderr = run_builder_failure(
        fixture_p, out_dir / "horizon_rejection", horizon_args
    )
    checks["explicit_target_at_outer_horizon_fails_closed"] = (
        horizon_failed and "must exceed r_+/r_s" in horizon_stderr
    )

    filtered_args = base_args.copy()
    filtered_args[filtered_args.index("source-faithful")] = "diagnostic-filtered-surrogate-opt-in"
    filtered_args.extend(["--phi-contrast", "1.2"])
    filtered_meta, filtered_cmd = run_builder(
        fixture_p, out_dir / "filtered_mutation", filtered_args
    )
    checks["filtered_exact_lane_cannot_satisfy_native_closure_gate"] = (
        not strict_metadata(filtered_meta, 0.6)
        and filtered_meta["sourceFidelity"]["postprocessModified"] is True
        and not filtered_meta.get("mapping", {}).get("postInterpolationClosure", {}).get("validated", False)
    )

    mutations = {
        "missing_closure": (("mapping", "postInterpolationClosure"), ...),
        "wrong_query": (("mapping", "scalarInterpolation"), "physical-r interpolation"),
        "derived_fields_interpolated": (("mapping", "postInterpolationClosure", "derivedFieldsInterpolated"), True),
        "different_primitive_weights": (("mapping", "postInterpolationClosure", "sameQueryCoordinatesAndWeightsForAllPrimitives"), False),
        "half_cell_not_applied": (("mapping", "azimuthTransform", "sourceCellCenterOffsetApplied"), False),
        "bad_query_hash": (("mapping", "postInterpolationClosure", "queryPlanSHA256"), "0" * 63),
        "ks_bl_audit_missing": (("mapping", "postInterpolationClosure", "ksToBLVectorBasisInvariantAudit"), False),
        "observer_frame_abi_changed": (("mapping", "postInterpolationClosure", "storedFrame"), "BL ZAMO"),
        "electron_precomputed": (("mapping", "postInterpolationClosure", "electronClosureAfterInterpolation"), False),
        "filtering_hidden": (("mapping", "postInterpolationClosure", "filteringApplied"), True),
        "residual_over_tolerance": (("mapping", "postInterpolationClosure", "diagnostics", "residuals", "uNormBLMaxAbs"), 1.0),
        "slow_light_overclaim": (("mapping", "postInterpolationClosure", "slowLightValidated"), True),
        "scientific_promotion_overclaim": (("mapping", "postInterpolationClosure", "scientificPromotion"), True),
    }
    mutation_rejections = {
        name: not strict_metadata(mutate(meta_p, path, value), 0.6)
        for name, (path, value) in mutations.items()
    }
    checks["independent_metadata_mutation_gate_rejects_all"] = all(mutation_rejections.values())

    swift_text = SWIFT_GATE.read_text(encoding="utf-8")
    swift_needles = [
        "let postInterpolationClosure: PostInterpolationClosure?",
        'let nativeClosureSchema = "nativeMKSPostInterpolationClosureV1"',
        "mapping.scalarInterpolation == nativeQuery",
        "azimuth.sourceCellCenterOffsetApplied == true && phiGridValid",
        "azimuth.nativeFMKSPostInterpolationClosureValidated == true",
        "closure.sameQueryCoordinatesAndWeightsForAllPrimitives == true",
        "closure.derivedFieldsInterpolated == false",
        "closure.metricAndJacobianReconstructedAtTarget == true",
        "closure.electronClosureAfterInterpolation == true",
        "closure.ksToBLVectorBasisInvariantAudit == true",
        "closureResidualsValid",
        "closure.scientificPromotion == false",
    ]
    checks["swift_calibrated_loader_requires_native_closure_contract"] = all(
        needle in swift_text for needle in swift_needles
    )

    public = Path(args.public_snapshot).expanduser().resolve()
    public_details: Dict[str, Any] = {
        "path": str(public), "available": public.is_file(), "skipped": bool(args.skip_public)
    }
    if args.skip_public:
        checks["public_illinois_ap05_coarse_native_closure_build"] = True
        public_details["scope"] = "explicitly skipped by caller"
    elif not public.is_file():
        checks["public_illinois_ap05_coarse_native_closure_build"] = False
        public_details["error"] = "required pinned public snapshot is missing"
    else:
        public_args = [
            "--nr", "7", "--nphi", "8", "--nz", "5",
            "--r-min", "1", "--r-max", "100", "--r-warp", "1", "--z-max", "20",
            "--native-3d", "on", "--primitive-vector-mode", "exact",
            "--source-fidelity-policy", "source-faithful", "--physical-units", "calibrated",
            "--black-hole-mass-kg", "1e38", "--rho0-g-cm3", "2.5e-18",
            "--composition", "fully-ionized-h-he", "--hydrogen-mass-fraction", "1.0",
            "--electron-model", "eht-r-beta-v1", "--electron-r-low", "1", "--electron-r-high", "20",
        ]
        public_meta, public_cmd = run_builder(
            public, out_dir / "public_illinois_ap05", public_args
        )
        public_vol0 = out_dir / "public_illinois_ap05" / "vol0.bin"
        public_vol1 = out_dir / "public_illinois_ap05" / "vol1.bin"
        public_sha = sha256_file(public)
        checks["public_illinois_ap05_coarse_native_closure_build"] = all((
            public_sha == PUBLIC_SHA256,
            strict_metadata(public_meta, 0.5),
            public_meta["physicalUnitsV1"]["calibrated"] is True,
            public_meta["thetaePrescription"]["model"] == "eht-r-beta-v1",
            public_meta["mapping"]["postInterpolationClosure"]["scientificPromotion"] is False,
            public_meta["volumeProvenanceV1"]["vol0SHA256"] == sha256_file(public_vol0),
            public_meta["volumeProvenanceV1"]["vol1SHA256"] == sha256_file(public_vol1),
        ))
        public_details.update({
            "sha256": public_sha, "expectedSHA256": PUBLIC_SHA256,
            "command": public_cmd,
            "metadata": str(out_dir / "public_illinois_ap05" / "meta.json"),
            "metadataSHA256": sha256_file(out_dir / "public_illinois_ap05" / "meta.json"),
            "vol0SHA256": sha256_file(public_vol0), "vol1SHA256": sha256_file(public_vol1),
            "grid": [7, 8, 5], "scientificPromotion": False,
        })

    details.update({
        "synthetic": {
            "positiveCommand": cmd_p, "negativeCommand": cmd_n,
            "grid": [grid["nr"], grid["nphi"], grid["nz"]],
            "sourceShape": list(plan["sourceShape"]),
            "sourcePhiStartx3": cfg.startx3, "sourcePhiDx3": cfg.dx3,
            "thetaInverseMaxAbsResidual": plan["thetaInverseMaxAbsResidual"],
            "queryPlanSHA256Independent": independent_hash,
            "queryPlanSHA256Sidecar": sidecar_hash,
            "channelMaxAbsErrors": channel_errors,
            "independentInvariantResiduals": independent_residuals,
            "sidecarResidualDeltas": residual_deltas,
            "halfCellMutationMaxAbsError": half_cell_mutation_error,
            "prederivedVectorMutationMaxAbsErrors": prederived_errors,
            "negativeSpinRhoMaxAbsError": negative_rho_error,
        },
        "horizonFailureStderr": horizon_stderr,
        "filteredMutationCommand": filtered_cmd,
        "metadataMutationRejections": mutation_rejections,
        "publicIllinois": public_details,
    })
    passed = all(checks.values())
    report = {
        "schema": "grmhdNativeFMKSPostInterpolationClosureValidationV1",
        "status": "PASS-SCOPED-NATIVE-FMKS-POSTINTERPOLATION-CLOSURE" if passed else "FAIL",
        "passed": passed,
        "checksPassed": sum(bool(v) for v in checks.values()),
        "checksTotal": len(checks),
        "checks": checks,
        "details": details,
        "fileProvenance": {
            "builder": {"path": str(BUILDER), "sha256": sha256_file(BUILDER)},
            "swiftGate": {"path": str(SWIFT_GATE), "sha256": sha256_file(SWIFT_GATE)},
            "validator": {"path": str(Path(__file__).resolve()), "sha256": sha256_file(Path(__file__).resolve())},
            "syntheticPositive": {"path": str(fixture_p), "sha256": sha256_file(fixture_p)},
            "syntheticNegative": {"path": str(fixture_n), "sha256": sha256_file(fixture_n)},
        },
        "claims": {
            "primitiveInterpolationBasis": "native FMKS x1,x2,x3 cell-center basis",
            "closureOrder": "interpolate primitives once, reconstruct metric/u^mu/b^mu/electrons at target",
            "storedTextureFrame": STORED_FRAME,
            "ksToBLVectorTransformUse": "invariant audit only; runtime RT-COV ABI remains spherical-KS",
            "fastLightFrozenSnapshot": True,
            "fullVerticalDomainPreserved": False,
            "slowLightValidated": False,
            "fullImageExternalGRRTEquality": False,
            "scientificPromotion": False,
        },
    }
    report_path = out_dir / "grmhd_native_postinterpolation_closure_report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest = {
        "schema": "grmhdNativeFMKSPostInterpolationClosureArtifactsV1",
        "report": {"path": str(report_path), "sha256": sha256_file(report_path)},
        "passed": passed,
    }
    manifest_path = out_dir / "artifact_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"], "checks": f"{report['checksPassed']}/{report['checksTotal']}",
        "report": str(report_path), "reportSHA256": manifest["report"]["sha256"],
        "manifest": str(manifest_path),
    }, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
