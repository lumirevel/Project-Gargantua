#!/usr/bin/env python3
"""Independent gate for spherical-KS x3 -> Boyer-Lindquist phi textures.

This validator intentionally separates the analytic coordinate identity from
the production builder implementation.  It checks frozen binary64 witnesses,
the derivative, signed-spin symmetry, the extremal limit, horizon rejection,
periodic row filtering, a source-grid single-query regression with unequal phi
resolutions and high-m structure, an absolute non-zero-x3 HARM cell-center
origin oracle, deliberate no-shift/sign/double-resample/half-cell mutations, a
full synthetic KHARMA HDF5 build, strict post-interpolation-closure sidecar
provenance, and (when present) the public Illinois SANE a=+0.5 snapshot.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

import h5py
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "Blackhole" / "scripts" / "build_grmhd_volumes.py"
SWIFT_VALIDATOR = ROOT / "Blackhole" / "Sources" / "Params" / "ParamsBuilderGRMHDUnits.swift"
DEFAULT_PUBLIC = Path("/private/tmp/blackhole_external_grmhd_v3/torus.out0.05000.h5")
PUBLIC_SHA256 = "80c258fbdae757409179b5dfcdb216ad33b9fc6d50866f441b36f08e950dc7ba"

SCHEMA = "kerrSchildToBoyerLindquistAzimuthV1"
DIFFERENTIAL = "dphi_KS=dphi_BL+a/Delta dr"
SOURCE_QUERY = "phi_KS=phi_BL+G(r_M)"
SHIFT_DEFINITION = (
    "G(r_M)=a/(r_+-r_-)*ln((r_M-r_+)/(r_M-r_-)); "
    "r_+-r_-=2*sqrt(1-a^2)"
)
STABLE_FORM = (
    "G(r_M)=-a/sqrt(1-a^2)*atanh(sqrt(1-a^2)/(r_M-1)); "
    "G_extremal(r_M)=-a/(r_M-1)"
)
NATIVE_CLOSURE_SCHEMA = "nativeMKSPostInterpolationClosureV1"
NATIVE_QUERY = (
    "one common binary64 trilinear query on original HARM primitives at "
    "x1=ln(r_M), monotonic-inverse x2(theta;x1), and periodic "
    "x3=phi_KS=phi_BL+G(r_M)"
)
STORED_FRAME = (
    "spherical-KS normal-observer rotation-free orthonormal cylindrical beta "
    "and fluid-comoving b; unchanged RT-COV-1b texture ABI"
)

# Decimal-80 reference values rounded once to binary64.  Negative-spin values
# are their exact odd-symmetry partners because r_+ depends on a^2.
FROZEN_VALUES = {
    0.5: {
        3.0: -0.2676588313787479661339847720532399340,
        5.0: -0.1270099656029355602988101522050390713,
        1000.0: -0.0005005006258763082845041974297016170760,
    },
    0.9: {
        3.0: -0.4573352169604941721177384854971664593,
        5.0: -0.2258970250302997558620300009557840215,
        1000.0: -0.0009009009580722500023456854540623177925,
    },
    0.998: {
        3.0: -0.4991662666716271391032852078233607683,
        5.0: -0.2495207739880709771835950620927663961,
        1000.0: -0.0009989990003323309995315269950694553148,
    },
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_builder() -> Any:
    spec = importlib.util.spec_from_file_location("build_grmhd_volumes_ks_bl", BUILDER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"failed to import {BUILDER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def analytic_shift_log(r_m: np.ndarray, spin: float) -> np.ndarray:
    """Independent direct-log equation; used away from its extremal 0/0."""
    radius = np.asarray(r_m, dtype=np.float64)
    a = float(spin)
    s = math.sqrt(max(0.0, 1.0 - a * a))
    r_plus = 1.0 + s
    r_minus = 1.0 - s
    if np.any(~np.isfinite(radius)) or np.any(radius <= r_plus):
        raise ValueError("independent oracle requires r/M > r_+")
    if a == 0.0:
        return np.zeros_like(radius)
    if s == 0.0:
        return -a / (radius - 1.0)
    return a / (2.0 * s) * np.log((radius - r_plus) / (radius - r_minus))


def wrapped_delta(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.arctan2(np.sin(a - b), np.cos(a - b))


def independent_periodic_linear_query_rows(
    values: np.ndarray,
    out_nphi: int,
    shifts: np.ndarray,
    *,
    startx3: float = 0.0,
    dx3: float | None = None,
    cell_centers: bool = False,
) -> np.ndarray:
    """Independent source-grid oracle for one periodic linear phi query."""
    rows = np.asarray(values, dtype=np.float64)
    offsets = np.asarray(shifts, dtype=np.float64).reshape(-1)
    if rows.ndim != 2 or rows.shape[0] != offsets.size:
        raise ValueError("oracle expects rows and one shift per row")
    src_nphi = rows.shape[1]
    spacing = 2.0 * math.pi / float(src_nphi) if dx3 is None else float(dx3)
    if not math.isfinite(startx3) or not math.isfinite(spacing) or spacing <= 0.0:
        raise ValueError("oracle requires finite startx3 and dx3>0")
    phi_bl = 2.0 * math.pi * np.arange(out_nphi, dtype=np.float64) / float(out_nphi)
    source_origin = float(startx3) + (0.5 * spacing if cell_centers else 0.0)
    query = (phi_bl[None, :] + offsets[:, None] - source_origin) / spacing
    lower_unwrapped = np.floor(query)
    lower = lower_unwrapped.astype(np.int64) % src_nphi
    upper = (lower + 1) % src_nphi
    fraction = query - lower_unwrapped
    return (
        np.take_along_axis(rows, lower, axis=1) * (1.0 - fraction)
        + np.take_along_axis(rows, upper, axis=1) * fraction
    )


def write_kharma_morphology_fixture(path: Path, spin: float) -> None:
    n1, n2, n3 = 10, 10, 64
    r0, r1 = 2.1, 8.0
    x10, x11 = math.log(r0), math.log(r1)
    dx1 = (x11 - x10) / float(n1 - 1)
    startx1 = x10 - 0.5 * dx1
    dx2 = 1.0 / n2
    dx3 = 2.0 * math.pi / n3
    # Deliberately non-zero and non-cell-aligned.  Relative a=0/a!=0 phase
    # comparisons cannot detect an omitted HARM +1/2-cell center offset; this
    # absolute origin does.
    startx3 = 0.371
    phi_ks = startx3 + (np.arange(n3, dtype=np.float64) + 0.5) * dx3
    rho_phi = 2.0 + 0.45 * np.cos(phi_ks) + 0.08 * np.sin(2.0 * phi_ks)
    prims = np.zeros((n1, n2, n3, 8), dtype=np.float32)
    prims[..., 0] = rho_phi[None, None, :]
    prims[..., 1] = (0.38 + 0.07 * np.cos(phi_ks - 0.21))[None, None, :]
    prims[..., 2] = 0.05 * np.cos(phi_ks + 0.15)[None, None, :]
    prims[..., 3] = 0.04 * np.cos(phi_ks + 0.35)[None, None, :]
    prims[..., 4] = 0.06 * np.cos(phi_ks - 0.25)[None, None, :]
    prims[..., 5] = 0.06 * np.cos(phi_ks + 0.55)[None, None, :]
    prims[..., 6] = 0.05 * np.cos(phi_ks - 0.45)[None, None, :]
    prims[..., 7] = 0.07 * np.cos(phi_ks + 0.85)[None, None, :]

    with h5py.File(path, "w") as h5:
        h5.create_dataset("prims", data=prims)
        header = h5.create_group("header")
        header.create_dataset(
            "prim_names",
            data=np.asarray(
                [b"RHO", b"UU", b"U1", b"U2", b"U3", b"B1", b"B2", b"B3"],
                dtype="S20",
            ),
        )
        header.create_dataset("version", data=np.bytes_("KHARMA synthetic KS-BL azimuth fixture"))
        header.create_dataset("base", data=np.bytes_("SPHERICAL_KS"))
        for key in ("coordinates", "metric", "transform"):
            header.create_dataset(key, data=np.bytes_("MKS"))
        header.create_dataset("a", data=spin)
        header.create_dataset("n1", data=n1)
        header.create_dataset("n2", data=n2)
        header.create_dataset("n3", data=n3)
        header.create_dataset("ng", data=0)
        header.create_dataset("numlevel", data=1)
        header.create_dataset("startx1", data=startx1)
        header.create_dataset("startx2", data=0.0)
        header.create_dataset("startx3", data=startx3)
        header.create_dataset("dx1", data=dx1)
        header.create_dataset("dx2", data=dx2)
        header.create_dataset("dx3", data=dx3)
        header.create_dataset("hslope", data=0.3)
        geom = header.create_group("geom")
        geom.create_dataset("startx1", data=startx1)
        geom.create_dataset("startx2", data=0.0)
        geom.create_dataset("startx3", data=startx3)
        geom.create_dataset("dx1", data=dx1)
        geom.create_dataset("dx2", data=dx2)
        geom.create_dataset("dx3", data=dx3)
        mks = geom.create_group("mks")
        mks.create_dataset("a", data=spin)
        mks.create_dataset("hslope", data=0.3)


def run_builder(source: Path, out_dir: Path, extra: list[str]) -> tuple[Dict[str, Any], list[str]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        str(BUILDER),
        "--input", str(source),
        "--vol0", str(out_dir / "vol0.bin"),
        "--vol1", str(out_dir / "vol1.bin"),
        "--meta", str(out_dir / "meta.json"),
        *extra,
    ]
    proc = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=False)
    (out_dir / "builder.stdout.txt").write_text(proc.stdout, encoding="utf-8")
    (out_dir / "builder.stderr.txt").write_text(proc.stderr, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(
            f"builder failed ({proc.returncode})\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
        )
    return json.loads((out_dir / "meta.json").read_text(encoding="utf-8")), cmd


def strict_mapping_contract(meta: Dict[str, Any], expected_spin: float) -> bool:
    source = meta.get("sourceFormat", {})
    mapping = meta.get("mapping", {})
    azimuth = mapping.get("azimuthTransform", {})
    closure = mapping.get("postInterpolationClosure", {})
    diagnostics = closure.get("diagnostics", {})
    output_domain = azimuth.get("outputCylindricalDomain", {})
    residuals = diagnostics.get("residuals", {})
    tolerances = diagnostics.get("tolerances", {})
    required_residuals = {
        "uNormKSMaxAbs", "uDotBKSMaxAbs", "bNormComovingKSMaxAbs",
        "uReconstructionKSMaxAbs", "bReconstructionKSMaxAbs",
        "uNormBLMaxAbs", "uDotBBLMaxAbs", "bSquaredKSBLMaxAbs",
        "velocityIdentityMaxAbs", "triadOrthonormalMaxAbs",
    }
    horizon = 1.0 + math.sqrt(max(0.0, 1.0 - expected_spin * expected_spin))
    try:
        root_r_min = float(meta["rNormMin"])
        root_r_max = float(meta["rNormMax"])
        root_z_max = float(meta["zNormMax"])
        output_r_min = float(output_domain["rNormMin"])
        output_r_max = float(output_domain["rNormMax"])
        output_z_max = float(output_domain["zNormMax"])
        source_phi_bins = int(azimuth["sourcePhiBins"])
        output_phi_bins = int(azimuth["outputPhiBins"])
        startx3 = float(azimuth["sourcePhiStartx3"])
        dx3 = float(azimuth["sourcePhiDx3"])
        span = float(azimuth["sourcePhiSpan"])
        inverse_residual = float(closure["thetaInverseMaxAbsResidual"])
        closure_startx3 = float(closure["sourcePhiStartx3"])
        closure_dx3 = float(closure["sourcePhiDx3"])
        finite_output_domain = all(math.isfinite(value) for value in (
            root_r_min, root_r_max, root_z_max,
            output_r_min, output_r_max, output_z_max,
        ))
        domain_consistent = all((
            finite_output_domain,
            root_r_min > 0.0,
            root_r_max > root_r_min,
            root_z_max > 0.0,
            output_r_min == root_r_min,
            output_r_max == root_r_max,
            output_z_max == root_z_max,
            root_r_min * 2.0 > horizon,
            source_phi_bins >= 2,
            output_phi_bins >= 2,
            output_phi_bins == int(meta["phi"]),
            math.isfinite(startx3),
            math.isfinite(dx3),
            dx3 > 0.0,
            math.isclose(span, 2.0 * math.pi, rel_tol=0.0, abs_tol=2e-12),
            math.isclose(source_phi_bins * dx3, span, rel_tol=0.0, abs_tol=2e-12),
            closure_startx3 == startx3,
            closure_dx3 == dx3,
            math.isfinite(inverse_residual),
            0.0 <= inverse_residual <= 8e-13,
        ))
    except (KeyError, TypeError, ValueError, OverflowError):
        domain_consistent = False
    residuals_valid = (
        set(residuals) == required_residuals
        and set(tolerances) == required_residuals
        and all(
            isinstance(residuals[key], (int, float))
            and isinstance(tolerances[key], (int, float))
            and math.isfinite(float(residuals[key]))
            and math.isfinite(float(tolerances[key]))
            and 0.0 <= float(residuals[key]) <= float(tolerances[key])
            and float(tolerances[key]) > 0.0
            for key in required_residuals
        )
    )
    query_hash = closure.get("queryPlanSHA256", "")
    hash_valid = (
        isinstance(query_hash, str)
        and len(query_hash) == 64
        and all(char in "0123456789abcdef" for char in query_hash)
    )
    return all(
        (
            source.get("type") == "primitive_prims",
            source.get("baseCoordinates") == "SPHERICAL_KS",
            source.get("azimuthCoordinate") == "spherical ingoing Kerr-Schild phi_KS=x3",
            azimuth.get("schema") == SCHEMA,
            azimuth.get("applied") is True,
            azimuth.get("sourceCoordinate") == "spherical ingoing Kerr-Schild phi_KS=x3",
            azimuth.get("targetCoordinate") == "Boyer-Lindquist phi_BL",
            azimuth.get("outputTextureAzimuth") == "Boyer-Lindquist phi_BL",
            azimuth.get("differential") == DIFFERENTIAL,
            azimuth.get("sourceQuery") == SOURCE_QUERY,
            azimuth.get("shiftDefinition") == SHIFT_DEFINITION,
            azimuth.get("equivalentStableForm") == STABLE_FORM,
            azimuth.get("infinityGauge") == "G(infinity)=0",
            math.isclose(float(azimuth.get("spin", math.nan)), expected_spin, rel_tol=2e-12),
            azimuth.get("radiusUnit") == "M=GM/c^2",
            math.isclose(float(azimuth.get("targetRadiusToM", math.nan)), 2.0, rel_tol=2e-15),
            math.isclose(float(azimuth.get("horizonRadiusM", math.nan)), horizon, rel_tol=2e-15),
            azimuth.get("domain") == "finite r_M>r_+=1+sqrt(1-a^2)",
            azimuth.get("interpolation") == NATIVE_QUERY,
            azimuth.get("preResampledSourceAzimuth") is False,
            azimuth.get("sourcePhiGrid")
            == "HARM cell centers x3_k=startx3+(k+1/2)dx3",
            azimuth.get("outputPhiGrid")
            == "renderer periodic nodes phi_BL_j=2*pi*j/outputPhiBins",
            azimuth.get("sourceIndexQuery")
            == "(phi_BL_j+G(r_M)-(startx3+0.5*dx3))/dx3 modulo sourcePhiBins",
            azimuth.get("sourceCellCenterOffsetApplied") is True,
            azimuth.get("allChannelsShareMapping") is True,
            azimuth.get("sourceBaseCoordinates") == "SPHERICAL_KS",
            azimuth.get("sourceBaseCoordinateProvenance") == source.get("baseCoordinateSource"),
            azimuth.get("fastLightFrozenSnapshotPositionMapping") is True,
            azimuth.get("slowLightValidated") is False,
            azimuth.get("limitation")
            == "position mapping for one frozen snapshot only; source coordinate time is not transformed and this is not a slow-light proof",
            azimuth.get("cylindricalResamplingAndCropUnchanged") is True,
            output_domain.get("radialCoordinate") == "R/r_s",
            output_domain.get("azimuthCoordinate") == "Boyer-Lindquist phi_BL",
            output_domain.get("verticalCoordinate") == "z/r_s",
            domain_consistent,
            azimuth.get("fullNativeFMKSSnapshotParityClaim") is False,
            azimuth.get("nativeFMKSPostInterpolationClosureValidated") is True,
            azimuth.get("resamplingLimitation")
            == "the finite cylindrical R-phi-z crop remains and omits native FMKS polar/vertical extent; primitive-first closure does not prove full-snapshot or slow-light parity",
            mapping.get("sourceTheta")
            == "target theta exactly inverted through theta(x1,x2) before native primitive interpolation",
            mapping.get("scalarInterpolation") == NATIVE_QUERY,
            closure.get("schema") == NATIVE_CLOSURE_SCHEMA,
            closure.get("applied") is True,
            closure.get("validated") is True,
            closure.get("sourceBasis")
            == "HARM native coordinate-basis cell-center primitives",
            closure.get("primitiveInputs")
            == ["rho", "u", "U1", "U2", "U3", "B1", "B2", "B3"],
            closure.get("query") == NATIVE_QUERY,
            hash_valid,
            closure.get("sameQueryCoordinatesAndWeightsForAllPrimitives") is True,
            closure.get("derivedFieldsInterpolated") is False,
            closure.get("metricAndJacobianReconstructedAtTarget") is True,
            closure.get("fourVelocityNormalizedAfterInterpolation") is True,
            closure.get("magneticFourVectorReconstructedAfterInterpolation") is True,
            closure.get("electronClosureAfterInterpolation") is True,
            closure.get("storedFrame") == STORED_FRAME,
            closure.get("ksToBLVectorBasisInvariantAudit") is True,
            closure.get("sourcePhiCellCenters") == "x3_k=startx3+(k+1/2)dx3",
            closure.get("sourceCellCenterOffsetApplied") is True,
            closure.get("filteringApplied") is False,
            closure.get("contrastApplied") is False,
            diagnostics.get("mode") == "exact-harm-utilde-ct-b",
            diagnostics.get("closureSchema") == NATIVE_CLOSURE_SCHEMA,
            diagnostics.get("closureOrder")
            == "interpolate rho,u,U1,U2,U3,B1,B2,B3 once, then reconstruct every derived field",
            diagnostics.get("storedFrame") == STORED_FRAME,
            residuals_valid,
            closure.get("fullVerticalDomainPreserved") is False,
            closure.get("slowLightValidated") is False,
            closure.get("fullNativeFMKSSnapshotParityClaim") is False,
            closure.get("scientificPromotion") is False,
            "finite cylindrical R-phi-z target crop omits source polar/vertical extent"
            in closure.get("limitations", []),
            "one frozen fast-light snapshot; source coordinate time is not transformed"
            in closure.get("limitations", []),
            source.get("vectorTransformScientific") is True,
            source.get("derivedVectorFieldsInterpolated") is False,
            source.get("storedVectorSourceFaithful") is True,
            meta.get("sourceFidelity", {}).get("resolvedPolicy") == "source-faithful",
            meta.get("sourceFidelity", {}).get("postprocessModified") is False,
        )
    )


def mutation_rejected(meta: Dict[str, Any], spin: float, path: tuple[str, ...], value: Any) -> bool:
    mutated = copy.deepcopy(meta)
    target: Dict[str, Any] = mutated
    for key in path[:-1]:
        target = target[key]
    if value is ...:
        target.pop(path[-1], None)
    else:
        target[path[-1]] = value
    return not strict_mapping_contract(mutated, spin)


def m1_phase(field: np.ndarray) -> np.ndarray:
    nphi = field.shape[1]
    phase = 2.0 * np.pi * np.arange(nphi, dtype=np.float64) / nphi
    centered = field - np.mean(field, axis=1, keepdims=True)
    coefficient = np.sum(centered * np.exp(-1j * phase)[None, :], axis=1)
    return np.angle(coefficient)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="/private/tmp/bh_grmhd_ks_bl_azimuth_mapping")
    parser.add_argument("--public-snapshot", default=str(DEFAULT_PUBLIC))
    parser.add_argument("--skip-public", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).expanduser().resolve()
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    builder = load_builder()
    checks: Dict[str, bool] = {}
    details: Dict[str, Any] = {}

    frozen_errors: Dict[str, float] = {}
    for spin, rows in FROZEN_VALUES.items():
        radii = np.asarray(sorted(rows), dtype=np.float64)
        expected = np.asarray([rows[float(r)] for r in radii], dtype=np.float64)
        actual = builder._ks_to_bl_phi_shift(radii, spin)
        negative = builder._ks_to_bl_phi_shift(radii, -spin)
        frozen_errors[f"a={spin:g}"] = float(np.max(np.abs(actual - expected)))
        frozen_errors[f"a={-spin:g}"] = float(np.max(np.abs(negative + expected)))
    checks["binary64_frozen_analytic_values_r3_r5_r1000_signed"] = max(frozen_errors.values()) < 3e-16
    details["frozenAnalyticMaxAbsErrors"] = frozen_errors

    derivative_errors: Dict[str, float] = {}
    for spin in (-0.998, -0.9, -0.5, 0.5, 0.9, 0.998):
        s = math.sqrt(1.0 - spin * spin)
        for radius in (3.0, 5.0, 1000.0):
            h = 2e-6 * max(1.0, radius)
            numeric = float(
                (builder._ks_to_bl_phi_shift(np.asarray([radius + h]), spin)[0]
                 - builder._ks_to_bl_phi_shift(np.asarray([radius - h]), spin)[0])
                / (2.0 * h)
            )
            expected = spin / ((radius - 1.0 - s) * (radius - 1.0 + s))
            derivative_errors[f"a={spin:g},r={radius:g}"] = abs(numeric - expected)
    checks["derivative_is_a_over_delta"] = max(derivative_errors.values()) < 2e-10
    details["derivativeMaxAbsError"] = max(derivative_errors.values())

    radii = np.asarray([3.0, 5.0, 1000.0])
    symmetry_error = max(
        float(np.max(np.abs(
            builder._ks_to_bl_phi_shift(radii, spin)
            + builder._ks_to_bl_phi_shift(radii, -spin)
        )))
        for spin in (0.2, 0.5, 0.9, 0.998)
    )
    checks["signed_spin_odd_symmetry"] = symmetry_error == 0.0
    zero = builder._ks_to_bl_phi_shift(radii, 0.0)
    checks["schwarzschild_a0_identity"] = np.array_equal(zero, np.zeros_like(zero))
    near_spin = float(np.nextafter(1.0, 0.0))
    near_actual = builder._ks_to_bl_phi_shift(radii, near_spin)
    near_limit = -near_spin / (radii - 1.0)
    near_error = float(np.max(np.abs(near_actual - near_limit)))
    extremal_actual = builder._ks_to_bl_phi_shift(radii, 1.0)
    checks["near_and_exact_extremal_are_stable"] = (
        np.all(np.isfinite(near_actual))
        and near_error < 2e-15
        and np.allclose(extremal_actual, -1.0 / (radii - 1.0), rtol=0.0, atol=0.0)
    )
    details["nearExtremalLimitMaxAbsError"] = near_error

    horizon_rejections = []
    for spin in (0.0, 0.5, -0.9, 1.0):
        rp = 1.0 + math.sqrt(max(0.0, 1.0 - spin * spin))
        for radius in (rp, float(np.nextafter(rp, -math.inf))):
            try:
                builder._ks_to_bl_phi_shift(np.asarray([radius]), spin)
                horizon_rejections.append(False)
            except ValueError:
                horizon_rejections.append(True)
    checks["r_at_or_inside_outer_horizon_fails_closed"] = all(horizon_rejections)

    nphi = 128
    phi = 2.0 * np.pi * np.arange(nphi, dtype=np.float64) / nphi
    rows = np.stack((np.cos(phi), np.sin(2.0 * phi) + 0.3 * np.cos(3.0 * phi)))
    shifts = np.asarray([-0.31, 0.77])
    shifted = builder._periodic_linear_shift_rows(rows, shifts)
    shifted_turn = builder._periodic_linear_shift_rows(rows, shifts + 4.0 * np.pi)
    periodic_error = float(np.max(np.abs(shifted - shifted_turn)))
    checks["periodic_phi_shift_invariant_under_integer_turns"] = periodic_error < 2e-13
    details["periodicIntegerTurnMaxAbsError"] = periodic_error

    # The coordinate query must be evaluated on the 128-cell source row.  A
    # legacy two-stage 128->8 reduction followed by a shift substantially
    # damps/aliases even resolved low-order structure and is a hard mutation.
    out_nphi = 8
    high_m_rows = np.stack((
        np.cos(phi) + 0.4 * np.cos(3.0 * phi) + 0.25 * np.sin(5.0 * phi),
        0.7 * np.sin(phi) + 0.3 * np.cos(3.0 * phi) - 0.35 * np.cos(5.0 * phi),
    ))
    non_grid_shifts = np.asarray([0.31, -0.47])
    direct_oracle = independent_periodic_linear_query_rows(
        high_m_rows,
        out_nphi,
        non_grid_shifts,
    )
    direct_production = builder._periodic_linear_resample_shift_rows(
        high_m_rows,
        out_nphi,
        non_grid_shifts,
    )
    prematurely_reduced = independent_periodic_linear_query_rows(
        high_m_rows,
        out_nphi,
        np.zeros(high_m_rows.shape[0]),
    )
    double_resample_mutation = independent_periodic_linear_query_rows(
        prematurely_reduced,
        out_nphi,
        non_grid_shifts,
    )
    direct_grid_error = float(np.max(np.abs(direct_production - direct_oracle)))
    double_resample_error = float(np.max(np.abs(double_resample_mutation - direct_oracle)))
    checks["source128_to_output8_is_one_original_grid_query"] = direct_grid_error < 1e-14
    checks["double_resample_high_m_mutation_detected"] = double_resample_error > 0.3
    details["singleSourceGridQuery"] = {
        "sourcePhiBins": nphi,
        "outputPhiBins": out_nphi,
        "nonGridShiftsRadians": non_grid_shifts.tolist(),
        "modes": [1, 3, 5],
        "productionVsIndependentMaxAbsError": direct_grid_error,
        "legacyDoubleResampleVsDirectMaxAbsError": double_resample_error,
    }

    cube = np.broadcast_to(np.cos(phi)[None, None, :], (3, 5, nphi)).copy()
    r_src = np.asarray([2.5, 5.0, 9.0])
    theta_src = np.linspace(0.2, math.pi - 0.2, 5)
    r_dst = np.asarray([3.0, 5.0])
    z_dst = np.asarray([0.0])
    mapped = builder._sample_cube_to_rphiz(
        cube, r_src, theta_src, r_dst, z_dst, nphi,
        ks_to_bl_spin=0.5, target_radius_to_m=1.0,
    )[0].T
    unshifted = builder._sample_cube_to_rphiz(
        cube, r_src, theta_src, r_dst, z_dst, nphi,
    )[0].T
    expected_shift = analytic_shift_log(r_dst, 0.5)
    measured_shift = wrapped_delta(m1_phase(mapped), m1_phase(unshifted))
    correct_sign_error = float(np.max(np.abs(wrapped_delta(measured_shift, expected_shift))))
    wrong_sign_error = float(np.max(np.abs(wrapped_delta(measured_shift, -expected_shift))))
    checks["sampler_source_query_sign_is_phi_ks_equals_phi_bl_plus_G"] = correct_sign_error < 2e-3
    checks["wrong_sign_mutation_detected"] = wrong_sign_error > 0.2
    checks["no_shift_mutation_detected"] = float(np.max(np.abs(mapped - unshifted))) > 0.1
    zero_mapped = builder._sample_cube_to_rphiz(
        cube, r_src, theta_src, r_dst, z_dst, nphi,
        ks_to_bl_spin=0.0, target_radius_to_m=1.0,
    )
    checks["schwarzschild_a0_sampler_is_byte_identical_to_unshifted"] = np.array_equal(
        zero_mapped,
        builder._sample_cube_to_rphiz(cube, r_src, theta_src, r_dst, z_dst, nphi),
    )
    details["samplerPhase"] = {
        "expectedG": expected_shift.tolist(),
        "measured": measured_shift.tolist(),
        "correctSignMaxWrappedError": correct_sign_error,
        "wrongSignMaxWrappedError": wrong_sign_error,
    }

    high_m_cube = np.broadcast_to(high_m_rows[0][None, None, :], (3, 5, nphi)).copy()
    mapped_coarse = builder._sample_cube_to_rphiz(
        high_m_cube, r_src, theta_src, r_dst, z_dst, out_nphi,
        ks_to_bl_spin=0.5, target_radius_to_m=1.0,
    )[0].T
    coarse_shifts = analytic_shift_log(r_dst, 0.5)
    coarse_source_rows = np.broadcast_to(high_m_rows[0][None, :], (r_dst.size, nphi))
    coarse_oracle = independent_periodic_linear_query_rows(
        coarse_source_rows,
        out_nphi,
        coarse_shifts,
    )
    coarse_pre_resampled = independent_periodic_linear_query_rows(
        coarse_source_rows,
        out_nphi,
        np.zeros(r_dst.size),
    )
    coarse_double_mutation = independent_periodic_linear_query_rows(
        coarse_pre_resampled,
        out_nphi,
        coarse_shifts,
    )
    coarse_direct_error = float(np.max(np.abs(mapped_coarse - coarse_oracle)))
    coarse_double_error = float(np.max(np.abs(coarse_double_mutation - coarse_oracle)))
    checks["full_sampler_source128_to_output8_matches_direct_oracle"] = coarse_direct_error < 1e-13
    checks["full_sampler_rejects_pre_resample_then_shift_mutation"] = coarse_double_error > 0.2
    details["coarseSamplerSingleQuery"] = {
        "sourcePhiBins": nphi,
        "outputPhiBins": out_nphi,
        "GOfRadius": coarse_shifts.tolist(),
        "productionVsIndependentMaxAbsError": coarse_direct_error,
        "legacyDoubleResampleVsDirectMaxAbsError": coarse_double_error,
    }

    fixture0 = out_dir / "synthetic_kharma_a0.h5"
    fixturep = out_dir / "synthetic_kharma_ap05.h5"
    write_kharma_morphology_fixture(fixture0, 0.0)
    write_kharma_morphology_fixture(fixturep, 0.5)
    synthetic_args = [
        "--nr", "7", "--nphi", "64", "--nz", "3",
        "--r-min", "1.1", "--r-max", "3.5", "--r-warp", "1",
        "--z-max", "0.1", "--native-3d", "on",
        "--primitive-vector-mode", "exact",
        "--electron-model", "single-temp", "--u-to-thetae", "1",
        "--source-fidelity-policy", "source-faithful",
    ]
    meta0, cmd0 = run_builder(fixture0, out_dir / "synthetic_a0", synthetic_args)
    metap, cmdp = run_builder(fixturep, out_dir / "synthetic_ap05", synthetic_args)
    shape = (3, 64, 7, 4)
    volume0_a0 = np.fromfile(out_dir / "synthetic_a0" / "vol0.bin", dtype=np.float32).reshape(shape)
    volume0_ap = np.fromfile(out_dir / "synthetic_ap05" / "vol0.bin", dtype=np.float32).reshape(shape)
    volume1_a0 = np.fromfile(out_dir / "synthetic_a0" / "vol1.bin", dtype=np.float32).reshape(shape)
    volume1_ap = np.fromfile(out_dir / "synthetic_ap05" / "vol1.bin", dtype=np.float32).reshape(shape)
    rho0 = np.exp(volume0_a0[1, :, :, 0].astype(np.float64)).T
    rhop = np.exp(volume0_ap[1, :, :, 0].astype(np.float64)).T
    r_texture = np.linspace(1.1, 3.5, 7)
    expected_hdf5 = analytic_shift_log(2.0 * r_texture, 0.5)
    measured_hdf5 = wrapped_delta(m1_phase(rhop), m1_phase(rho0))
    hdf5_phase_error = float(np.max(np.abs(wrapped_delta(measured_hdf5, expected_hdf5))))
    checks["actual_hdf5_output_morphology_has_radius_dependent_bl_shift"] = hdf5_phase_error < 5e-5
    checks["actual_hdf5_a0_metadata_declares_identity_bl_mapping"] = (
        meta0["mapping"]["azimuthTransform"]["applied"] is True
        and meta0["mapping"]["azimuthTransform"]["spin"] == 0.0
        and meta0["mapping"]["azimuthTransform"]["outputTextureAzimuth"] == "Boyer-Lindquist phi_BL"
    )
    with h5py.File(fixture0, "r") as fixture_h5:
        source_rho_row = np.asarray(fixture_h5["prims"])[0, 0, :, 0].astype(np.float64)
        startx3 = float(np.asarray(fixture_h5["header/startx3"]))
        dx3 = float(np.asarray(fixture_h5["header/dx3"]))
    expected_absolute_rho = independent_periodic_linear_query_rows(
        source_rho_row[None, :],
        64,
        np.asarray([0.0]),
        startx3=startx3,
        dx3=dx3,
        cell_centers=True,
    )[0]
    measured_absolute_rho = rho0[0]
    absolute_origin_error = float(np.max(np.abs(measured_absolute_rho - expected_absolute_rho)))
    omitted_half_cell_mutation = independent_periodic_linear_query_rows(
        source_rho_row[None, :],
        64,
        np.asarray([0.0]),
        startx3=startx3,
        dx3=dx3,
        cell_centers=False,
    )[0]
    omitted_half_cell_error = float(
        np.max(np.abs(omitted_half_cell_mutation - expected_absolute_rho))
    )
    checks["nonzero_startx3_absolute_cell_center_origin"] = absolute_origin_error < 4e-7
    checks["omitted_half_cell_origin_mutation_detected"] = omitted_half_cell_error > 0.02
    channel_pairs = {
        "rho": (np.exp(volume0_a0[1, :, :, 0].astype(np.float64)).T,
                np.exp(volume0_ap[1, :, :, 0].astype(np.float64)).T),
        "thetae": (np.exp(volume0_a0[1, :, :, 1].astype(np.float64)).T,
                   np.exp(volume0_ap[1, :, :, 1].astype(np.float64)).T),
    }
    channel_phase_errors = {
        name: float(np.max(np.abs(wrapped_delta(
            wrapped_delta(m1_phase(spun), m1_phase(base)),
            expected_hdf5,
        ))))
        for name, (base, spun) in channel_pairs.items()
    }
    checks["actual_hdf5_scalar_primitives_share_absolute_native_query"] = (
        max(channel_phase_errors.values()) < 2e-4
    )
    checks["actual_hdf5_closure_declares_all_primitives_share_query"] = (
        metap["mapping"]["postInterpolationClosure"]
        ["sameQueryCoordinatesAndWeightsForAllPrimitives"] is True
    )
    checks["synthetic_sidecar_strict_mapping_contract"] = (
        strict_mapping_contract(meta0, 0.0) and strict_mapping_contract(metap, 0.5)
    )
    details["syntheticHDF5Morphology"] = {
        "rTextureInRs": r_texture.tolist(),
        "rQueryInM": (2.0 * r_texture).tolist(),
        "expectedG": expected_hdf5.tolist(),
        "measuredPhaseDelta": measured_hdf5.tolist(),
        "maxWrappedError": hdf5_phase_error,
        "perChannelMaxWrappedErrors": channel_phase_errors,
        "sourcePhiStartx3": startx3,
        "sourcePhiDx3": dx3,
        "absoluteOriginMaxAbsError": absolute_origin_error,
        "omittedHalfCellMutationMaxAbsError": omitted_half_cell_error,
        "a0Command": cmd0,
        "ap05Command": cmdp,
    }

    mutations = {
        "missing_transform": (("mapping", "azimuthTransform"), ...),
        "applied_false": (("mapping", "azimuthTransform", "applied"), False),
        "no_shift_query": (("mapping", "azimuthTransform", "sourceQuery"), "phi_KS=phi_BL"),
        "wrong_sign": (("mapping", "azimuthTransform", "sourceQuery"), "phi_KS=phi_BL-G(r_M)"),
        "spin_mismatch": (("mapping", "azimuthTransform", "spin"), -0.5),
        "pre_resampled_source": (("mapping", "azimuthTransform", "preResampledSourceAzimuth"), True),
        "missing_source_phi_bins": (("mapping", "azimuthTransform", "sourcePhiBins"), ...),
        "output_phi_bins_mismatch": (("mapping", "azimuthTransform", "outputPhiBins"), 63),
        "per_channel_unproven": (("mapping", "azimuthTransform", "allChannelsShareMapping"), False),
        "slow_light_overclaim": (("mapping", "azimuthTransform", "slowLightValidated"), True),
        "output_still_ks": (("mapping", "azimuthTransform", "outputTextureAzimuth"), "phi_KS"),
        "crop_disclosure_missing": (("mapping", "azimuthTransform", "cylindricalResamplingAndCropUnchanged"), ...),
        "full_snapshot_parity_overclaim": (("mapping", "azimuthTransform", "fullNativeFMKSSnapshotParityClaim"), True),
        "native_fmks_closure_missing": (("mapping", "azimuthTransform", "nativeFMKSPostInterpolationClosureValidated"), False),
        "cell_center_offset_missing": (("mapping", "azimuthTransform", "sourceCellCenterOffsetApplied"), False),
        "wrong_absolute_source_query": (("mapping", "azimuthTransform", "sourceIndexQuery"), "(phi_BL_j+G(r_M)-startx3)/dx3 modulo sourcePhiBins"),
        "native_query_replaced": (("mapping", "scalarInterpolation"), "interpolate derived fields"),
        "closure_derived_fields_interpolated": (("mapping", "postInterpolationClosure", "derivedFieldsInterpolated"), True),
        "closure_query_hash_missing": (("mapping", "postInterpolationClosure", "queryPlanSHA256"), ...),
        "closure_residual_over_tolerance": (("mapping", "postInterpolationClosure", "diagnostics", "residuals", "uNormKSMaxAbs"), 1.0),
        "output_domain_mismatch": (("mapping", "azimuthTransform", "outputCylindricalDomain", "rNormMin"), 1.2),
        "resampling_limitation_missing": (("mapping", "azimuthTransform", "resamplingLimitation"), ...),
    }
    mutation_results = {
        name: mutation_rejected(metap, 0.5, path, value)
        for name, (path, value) in mutations.items()
    }
    checks["strict_metadata_mutations_rejected"] = all(mutation_results.values())
    details["metadataMutationRejections"] = mutation_results

    swift_text = SWIFT_VALIDATOR.read_text(encoding="utf-8")
    swift_needles = [
        "let azimuthTransform: AzimuthTransform?",
        "let postInterpolationClosure: PostInterpolationClosure?",
        'azimuth.schema == "kerrSchildToBoyerLindquistAzimuthV1"',
        'azimuth.sourceQuery == "phi_KS=phi_BL+G(r_M)"',
        "azimuth.interpolation == nativeQuery",
        "azimuth.preResampledSourceAzimuth == false",
        "sourcePhiBins >= 2 && outputPhiBins >= 2 && outputPhiBins == root.phi",
        "azimuth.sourceCellCenterOffsetApplied == true && phiGridValid",
        "azimuth.allChannelsShareMapping == true",
        "azimuth.fastLightFrozenSnapshotPositionMapping == true",
        "azimuth.slowLightValidated == false",
        "azimuth.cylindricalResamplingAndCropUnchanged == true",
        "azimuth.fullNativeFMKSSnapshotParityClaim == false",
        "azimuth.nativeFMKSPostInterpolationClosureValidated == true",
        "closure.derivedFieldsInterpolated == false",
        "closure.sameQueryCoordinatesAndWeightsForAllPrimitives == true",
        "closureResidualsValid",
    ]
    checks["swift_calibrated_lane_requires_mapping_provenance"] = all(
        needle in swift_text for needle in swift_needles
    )

    public = Path(args.public_snapshot).expanduser().resolve()
    public_details: Dict[str, Any] = {
        "path": str(public),
        "available": public.is_file(),
        "skipped": bool(args.skip_public),
    }
    if args.skip_public:
        checks["public_illinois_a_plus_0p5_coarse_build"] = True
        public_details["scope"] = "explicitly skipped by caller"
    elif not public.is_file():
        checks["public_illinois_a_plus_0p5_coarse_build"] = False
        public_details["error"] = "required public snapshot is missing"
    else:
        public_sha = sha256_file(public)
        public_args = [
            "--nr", "7", "--nphi", "8", "--nz", "5",
            "--r-min", "1", "--r-max", "100", "--r-warp", "1",
            "--z-max", "20", "--native-3d", "on",
            "--primitive-vector-mode", "exact",
            "--source-fidelity-policy", "source-faithful",
            "--physical-units", "calibrated",
            "--black-hole-mass-kg", "1e38",
            "--rho0-g-cm3", "2.5e-18",
            "--composition", "fully-ionized-h-he",
            "--hydrogen-mass-fraction", "1.0",
            "--electron-model", "eht-r-beta-v1",
            "--electron-r-low", "1", "--electron-r-high", "20",
        ]
        public_meta, public_cmd = run_builder(public, out_dir / "public_illinois_ap05", public_args)
        public_mapping = public_meta["mapping"]["azimuthTransform"]
        vol0_path = out_dir / "public_illinois_ap05" / "vol0.bin"
        vol1_path = out_dir / "public_illinois_ap05" / "vol1.bin"
        checks["public_illinois_a_plus_0p5_coarse_build"] = all(
            (
                public_sha == PUBLIC_SHA256,
                strict_mapping_contract(public_meta, 0.5),
                public_meta["physicalUnitsV1"]["calibrated"] is True,
                public_meta["thetaePrescription"]["model"] == "eht-r-beta-v1",
                public_mapping["sourceBaseCoordinateProvenance"] == "hdf5:header/base",
                public_meta["volumeProvenanceV1"]["vol0SHA256"] == sha256_file(vol0_path),
                public_meta["volumeProvenanceV1"]["vol1SHA256"] == sha256_file(vol1_path),
            )
        )
        public_details.update({
            "sha256": public_sha,
            "expectedSHA256": PUBLIC_SHA256,
            "command": public_cmd,
            "metadataPath": str(out_dir / "public_illinois_ap05" / "meta.json"),
            "metadataSHA256": sha256_file(out_dir / "public_illinois_ap05" / "meta.json"),
            "vol0SHA256": sha256_file(vol0_path),
            "vol1SHA256": sha256_file(vol1_path),
            "azimuthTransform": public_mapping,
            "grid": [7, 8, 5],
            "classification": "fast-light frozen-snapshot position mapping only",
            "slowLightValidated": False,
        })
    details["publicIllinois"] = public_details

    file_provenance = {
        "builder": {"path": str(BUILDER), "sha256": sha256_file(BUILDER)},
        "swiftMetadataValidator": {
            "path": str(SWIFT_VALIDATOR),
            "sha256": sha256_file(SWIFT_VALIDATOR),
        },
        "validator": {"path": str(Path(__file__).resolve()), "sha256": sha256_file(Path(__file__).resolve())},
        "syntheticA0HDF5": {"path": str(fixture0), "sha256": sha256_file(fixture0)},
        "syntheticAP05HDF5": {"path": str(fixturep), "sha256": sha256_file(fixturep)},
    }
    passed = all(checks.values())
    report = {
        "schema": "grmhdKSBLPositionMappingValidationV1",
        "status": "PASS-SCOPED-KS-BL-FAST-LIGHT-POSITION-MAPPING" if passed else "FAIL",
        "passed": passed,
        "checksPassed": sum(bool(value) for value in checks.values()),
        "checksTotal": len(checks),
        "checks": checks,
        "details": details,
        "fileProvenance": file_provenance,
        "claims": {
            "outputTextureAzimuth": "Boyer-Lindquist phi_BL for admitted spherical-KS native-3D inputs",
            "azimuthInterpolation": NATIVE_QUERY,
            "preResampledSourceAzimuth": False,
            "allVolumeChannelsSharePositionMapping": True,
            "fastLightFrozenSnapshotPositionMapping": True,
            "slowLightValidated": False,
            "cylindricalResamplingAndCropUnchanged": True,
            "fullNativeFMKSSnapshotParityClaim": False,
            "nativeFMKSPostInterpolationClosureValidated": True,
            "scientificPromotion": False,
            "limitation": (
                "the source coordinate-time transformation and retarded-time evolution are not "
                "implemented; the existing finite cylindrical crop also remains, so this validates "
                "only the spatial azimuth mapping of one frozen snapshot and not full native-FMKS parity"
            ),
        },
    }
    report_path = out_dir / "grmhd_ks_bl_azimuth_mapping_report.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest = {
        "schema": "grmhdKSBLPositionMappingArtifactsV1",
        "report": {"path": str(report_path), "sha256": sha256_file(report_path)},
        "passed": passed,
    }
    manifest_path = out_dir / "artifact_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "checks": f"{report['checksPassed']}/{report['checksTotal']}",
        "report": str(report_path),
        "reportSHA256": manifest["report"]["sha256"],
        "manifest": str(manifest_path),
    }, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
