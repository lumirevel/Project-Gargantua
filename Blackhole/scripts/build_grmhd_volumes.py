#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np

try:
    import h5py  # type: ignore
except Exception:  # pragma: no cover - runtime dependency check
    h5py = None


PRIMITIVE_VECTOR_REFERENCE_PINS = {
    "pyharm": {
        "commit": "69bb1ddeb046f7cae620d3c02dc8cc8bd02ece48",
        "primitive4Vectors": (
            "https://github.com/AFD-Illinois/pyharm/blob/"
            "69bb1ddeb046f7cae620d3c02dc8cc8bd02ece48/pyharm/variables.py#L147-L180"
        ),
        "fmksJacobian": (
            "https://github.com/AFD-Illinois/pyharm/blob/"
            "69bb1ddeb046f7cae620d3c02dc8cc8bd02ece48/pyharm/coordinates.py#L640-L677"
        ),
    },
    "iharm3d": {
        "commit": "02f6dc8428a030f34a643290f6cdfad8a2c0e1ca",
        "primitive4Vectors": (
            "https://github.com/AFD-Illinois/iharm3d/blob/"
            "02f6dc8428a030f34a643290f6cdfad8a2c0e1ca/core/phys.c#L118-L171"
        ),
    },
    "kharma": {
        "commit": "0866de81df88113cc95472c073c3dab8458e1d39",
        "primitive4Vectors": (
            "https://github.com/AFD-Illinois/kharma/blob/"
            "0866de81df88113cc95472c073c3dab8458e1d39/kharma/grmhd/grmhd_functions.hpp#L79-L240"
        ),
        "fmksJacobian": (
            "https://github.com/AFD-Illinois/kharma/blob/"
            "0866de81df88113cc95472c073c3dab8458e1d39/kharma/coordinates/coordinate_systems.hpp#L620-L655"
        ),
        "magneticConvention": (
            "https://github.com/AFD-Illinois/kharma/blob/"
            "0866de81df88113cc95472c073c3dab8458e1d39/kharma/reductions/reductions_variables.hpp#L65-L73"
        ),
    },
}


# CODATA 2018 exact/standard values in Gaussian-cgs-compatible units.
G_CGS = 6.67430e-8  # cm^3 g^-1 s^-2
C_CGS = 2.99792458e10  # cm s^-1
M_PROTON_G = 1.67262192369e-24  # g
M_ELECTRON_G = 9.1093837015e-28  # g
SIGMA_T_CM2 = 6.6524587321e-25  # cm^2

EHT_RBETA_MODEL = "eht-r-beta-v1"
EHT_RBETA_SCHEMA = "ehtRBetaElectronClosureV1"
EHT_RBETA_GAMMA_E = 4.0 / 3.0
EHT_RBETA_GAMMA_I = 5.0 / 3.0
EHT_RBETA_BETA_CRIT = 1.0
EHT_RBETA_REFERENCE_PINS = {
    "ipole": {
        "commit": "7f7a482cf91125aeeeb9c431485bba680e8941d7",
        "file": "model/iharm/model.c",
        "fileSHA256": "2b6765ee3bfd439ec24a090dd27a79ad109f30540d1d84acc319906cfb26ff7c",
        "relevantLines": "633-654",
        "url": (
            "https://github.com/AFD-Illinois/ipole/blob/"
            "7f7a482cf91125aeeeb9c431485bba680e8941d7/model/iharm/model.c#L633-L654"
        ),
    },
    "blacklight": {
        "commit": "a7c721529d45a767ae51b9b965ebb93483fd1995",
        "file": "src/radiation_integrator/simulation_coefficients.cpp",
        "fileSHA256": "849396e42e9f748ccde1b23b93a5c41807c70ecc63f6885405207c1ac568088c",
        "relevantLines": "325-347",
        "url": (
            "https://github.com/c-white/blacklight/blob/"
            "a7c721529d45a767ae51b9b965ebb93483fd1995/"
            "src/radiation_integrator/simulation_coefficients.cpp#L325-L347"
        ),
    },
}

KS_BL_AZIMUTH_SCHEMA = "kerrSchildToBoyerLindquistAzimuthV1"
KS_BL_DIFFERENTIAL = "dphi_KS=dphi_BL+a/Delta dr"
KS_BL_SOURCE_QUERY = "phi_KS=phi_BL+G(r_M)"
KS_BL_SHIFT_DEFINITION = (
    "G(r_M)=a/(r_+-r_-)*ln((r_M-r_+)/(r_M-r_-)); "
    "r_+-r_-=2*sqrt(1-a^2)"
)
NATIVE_POSTINTERP_CLOSURE_SCHEMA = "nativeMKSPostInterpolationClosureV1"
NATIVE_POSTINTERP_QUERY = (
    "one common binary64 trilinear query on original HARM primitives at "
    "x1=ln(r_M), monotonic-inverse x2(theta;x1), and periodic "
    "x3=phi_KS=phi_BL+G(r_M)"
)
NATIVE_POSTINTERP_STORED_FRAME = (
    "spherical-KS normal-observer rotation-free orthonormal cylindrical "
    "beta and fluid-comoving b; unchanged RT-COV-1b texture ABI"
)
GRMHD_NORMALIZATION_BASIS_ABI = (
    "GRMHDPhysicalUnitsV1.header.flags.bits8-10/exactly-one-v1"
)
GRMHD_UNAVAILABLE_QUANTITY_ENCODING = "exact-binary32-zero-v1"
GRMHD_NORMALIZATION_BASIS_FLAGS = {
    "mdot-derived": 1 << 8,
    "direct-density-scale": 1 << 9,
    "direct-mass-unit": 1 << 10,
}


def _canonical_base_metric(raw: object) -> str:
    value = str(raw).strip().upper().replace("-", "_").replace(" ", "_")
    aliases = {
        "KS": "SPHERICAL_KS",
        "KERR_SCHILD": "SPHERICAL_KS",
        "SPHERICAL_KERR_SCHILD": "SPHERICAL_KS",
        "SPHERICALKS": "SPHERICAL_KS",
    }
    return aliases.get(value, value)


def _kerr_outer_horizon_radius(spin: float) -> float:
    """Return r_+/M for a dimensionless Kerr spin, rejecting invalid input."""
    a = float(spin)
    if not np.isfinite(a) or abs(a) > 1.0:
        raise ValueError(f"Kerr spin must be finite with |a|<=1; got {spin!r}")
    return 1.0 + float(np.sqrt(max(0.0, 1.0 - a * a)))


def _ks_to_bl_phi_shift(r_m: np.ndarray, spin: float) -> np.ndarray:
    """Infinity-zero spherical-KS azimuth shift ``G(r)`` in radians.

    The coordinate one-form contract is

        dphi_KS = dphi_BL + a/Delta dr,

    hence a BL texture query must read the frozen spherical-KS snapshot at
    ``phi_KS = phi_BL + G(r)``.  The direct logarithmic form loses precision
    as ``|a| -> 1``.  The atanh form below is stable there, with an explicit
    extremal series limit.  Boyer-Lindquist phi is not admitted at or inside
    the outer horizon, so every query fails closed unless ``r/M > r_+``.
    """
    radius = np.asarray(r_m, dtype=np.float64)
    a = float(spin)
    r_plus = _kerr_outer_horizon_radius(a)
    if np.any(~np.isfinite(radius)) or np.any(radius <= r_plus):
        bad = radius[(~np.isfinite(radius)) | (radius <= r_plus)]
        witness = float(bad.reshape(-1)[0]) if bad.size else float("nan")
        raise ValueError(
            "KS->BL azimuth mapping requires every query radius to satisfy "
            f"finite r/M > r_+={r_plus:.17g}; got {witness:.17g}"
        )
    if a == 0.0:
        return np.zeros_like(radius)

    extremality = float(np.sqrt(max(0.0, 1.0 - a * a)))
    distance = radius - 1.0
    ratio = extremality / distance
    if np.any(ratio < 0.0) or np.any(ratio >= 1.0):
        raise ValueError("KS->BL azimuth mapping reached an invalid atanh domain")

    # atanh(x)/s = 1/d + s^2/(3 d^3) + s^4/(5 d^5) + ... .  The exact-
    # extremal branch avoids 0/0.  For nonzero s, numpy's atanh is accurate
    # both for tiny x at fixed r and for x -> 1 just outside the horizon.
    if extremality == 0.0:
        inv_d = 1.0 / distance
        atanh_over_s = inv_d
    else:
        atanh_over_s = np.arctanh(ratio) / extremality
    shift = -a * atanh_over_s
    if np.any(~np.isfinite(shift)):
        raise ValueError("KS->BL azimuth mapping produced a non-finite shift")
    return shift


def _periodic_linear_resample_shift_rows(
    values: np.ndarray,
    out_nphi: int,
    shift_radians: np.ndarray,
) -> np.ndarray:
    """Resample and shift each row with one query on the original phi grid.

    For an input row with ``src_nphi`` cells, output cell ``j`` reads

        j * src_nphi / out_nphi + shift[row] * src_nphi / (2*pi).

    Combining these terms is essential when ``src_nphi != out_nphi``: first
    reducing the source to the output grid and then applying a second linear
    shift would erase resolved source morphology before the coordinate query.
    """
    rows = np.asarray(values, dtype=np.float64)
    shifts = np.asarray(shift_radians, dtype=np.float64).reshape(-1)
    if (
        rows.ndim != 2
        or rows.shape[0] != shifts.size
        or rows.shape[1] < 2
        or int(out_nphi) != out_nphi
        or out_nphi < 2
    ):
        raise ValueError(
            "periodic row query expects values[nrow,src_nphi>=2], "
            "out_nphi>=2, and one shift per row"
        )
    if np.any(~np.isfinite(rows)) or np.any(~np.isfinite(shifts)):
        raise ValueError("periodic row query rejects non-finite values or shifts")
    src_nphi = rows.shape[1]
    query = (
        np.arange(out_nphi, dtype=np.float64)[None, :]
        * (float(src_nphi) / float(out_nphi))
        + shifts[:, None] * (float(src_nphi) / (2.0 * np.pi))
    )
    lower_unwrapped = np.floor(query)
    lower = lower_unwrapped.astype(np.int64) % src_nphi
    upper = (lower + 1) % src_nphi
    fraction = query - lower_unwrapped
    return (
        np.take_along_axis(rows, lower, axis=1) * (1.0 - fraction)
        + np.take_along_axis(rows, upper, axis=1) * fraction
    )


def _periodic_linear_resample_native_cell_centers(
    values: np.ndarray,
    out_nphi: int,
    shift_radians: np.ndarray,
    startx3: float,
    dx3: float,
) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """Query a periodic HARM x3 cell-center grid at BL texture nodes.

    HARM primitive cell ``k`` is centered at
    ``x3_k=startx3+(k+1/2)dx3``.  Metal's volume sampler interprets output
    texel ``j`` as the periodic node ``phi_BL=2*pi*j/out_nphi``.  The source
    index is therefore

        (phi_BL + G(r) - (startx3 + dx3/2)) / dx3,

    not the legacy node-grid expression missing the half-cell origin.
    """
    rows = np.asarray(values, dtype=np.float64)
    shifts = np.asarray(shift_radians, dtype=np.float64).reshape(-1)
    if (
        rows.ndim != 2
        or rows.shape[0] != shifts.size
        or rows.shape[1] < 2
        or out_nphi < 2
        or int(out_nphi) != out_nphi
        or not np.isfinite(startx3)
        or not np.isfinite(dx3)
        or dx3 <= 0.0
    ):
        raise ValueError("native periodic query received invalid rows/grid metadata")
    source_span = float(rows.shape[1]) * float(dx3)
    if not np.isclose(source_span, 2.0 * np.pi, rtol=0.0, atol=2.0e-12):
        raise ValueError(
            "native periodic x3 grid must cover exactly one 2pi period; "
            f"n3*dx3={source_span:.17g}"
        )
    if np.any(~np.isfinite(rows)) or np.any(~np.isfinite(shifts)):
        raise ValueError("native periodic query rejects non-finite values or shifts")
    phi_bl = 2.0 * np.pi * np.arange(out_nphi, dtype=np.float64) / float(out_nphi)
    query = (
        phi_bl[None, :] + shifts[:, None] - (float(startx3) + 0.5 * float(dx3))
    ) / float(dx3)
    lower_unwrapped = np.floor(query)
    lower = lower_unwrapped.astype(np.int64) % rows.shape[1]
    upper = (lower + 1) % rows.shape[1]
    fraction = query - lower_unwrapped
    result = (
        np.take_along_axis(rows, lower, axis=1) * (1.0 - fraction)
        + np.take_along_axis(rows, upper, axis=1) * fraction
    )
    return result, {
        "lower": lower,
        "upper": upper,
        "fraction": fraction,
        "queryIndex": query,
    }


def _periodic_linear_shift_rows(values: np.ndarray, shift_radians: np.ndarray) -> np.ndarray:
    """Query each row at phi_j + shift[row] with periodic linear filtering."""
    rows = np.asarray(values, dtype=np.float64)
    if rows.ndim != 2:
        raise ValueError("periodic row shift expects a two-dimensional array")
    return _periodic_linear_resample_shift_rows(rows, rows.shape[1], shift_radians)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _physical_units_v1(
    *,
    requested_mode: str,
    black_hole_mass_kg: Optional[float],
    target_mdot_kg_s: Optional[float],
    target_mdot_edd: Optional[float],
    eddington_efficiency: Optional[float],
    mdot_code: Optional[float],
    mdot_code_provenance: str,
    composition_model: str,
    hydrogen_mass_fraction: Optional[float],
    electron_model: str,
    electron_r_low: float,
    electron_r_high: float,
    u_to_thetae: Optional[float],
    adiabatic_gamma: Optional[float],
    electron_inputs_explicit: bool,
    thetae_prescription: Dict[str, object],
    synthetic_b: bool,
    direct_density_scale_g_cm3: Optional[float] = None,
    mass_unit_g: Optional[float] = None,
) -> Dict[str, object]:
    """Return a host-side GRMHD code-unit normalization sidecar.

    `calibrated` means only that the conventional density/B/n_e scale is fully
    specified and hash-bound.  It never promotes the render to an absolute-flux
    or general scientific-GRRT claim.
    """

    missing: List[str] = []
    mass_valid = black_hole_mass_kg is not None and np.isfinite(black_hole_mass_kg) and black_hole_mass_kg > 0.0
    if not mass_valid:
        missing.append("positive blackHoleMassKg")
    target_count = int(target_mdot_kg_s is not None) + int(target_mdot_edd is not None)
    direct_count = int(direct_density_scale_g_cm3 is not None) + int(mass_unit_g is not None)
    direct_requested = direct_count > 0
    eta_valid = (
        eddington_efficiency is not None
        and np.isfinite(eddington_efficiency)
        and 0.0 < eddington_efficiency < 1.0
    )
    mdot_code_valid = mdot_code is not None and np.isfinite(mdot_code) and mdot_code > 0.0
    if direct_requested:
        if direct_count != 1:
            missing.append("exactly one of directDensityScaleGPerCm3 or massUnitG")
        if target_count != 0:
            missing.append("direct normalization cannot be mixed with a target Mdot")
        if mdot_code is not None or mdot_code_provenance.strip():
            missing.append("direct normalization requires null mdotCode and provenance")
        if eddington_efficiency is not None:
            missing.append("direct normalization requires null radiative efficiency eta")
        if direct_density_scale_g_cm3 is not None and (
            not np.isfinite(direct_density_scale_g_cm3) or direct_density_scale_g_cm3 <= 0.0
        ):
            missing.append("positive directDensityScaleGPerCm3")
        if mass_unit_g is not None and (not np.isfinite(mass_unit_g) or mass_unit_g <= 0.0):
            missing.append("positive massUnitG")
    else:
        if target_count != 1:
            missing.append("exactly one of targetMdotKgPerS or targetMdotEdd")
        elif target_mdot_kg_s is not None and (
            not np.isfinite(target_mdot_kg_s) or target_mdot_kg_s <= 0.0
        ):
            missing.append("positive targetMdotKgPerS")
        elif target_mdot_edd is not None and (
            not np.isfinite(target_mdot_edd) or target_mdot_edd <= 0.0
        ):
            missing.append("positive targetMdotEdd")
        if not eta_valid:
            missing.append("radiative efficiency eta in (0,1)")
        if not mdot_code_valid:
            missing.append("positive supplied/measured mdotCode")
        if not mdot_code_provenance.strip():
            missing.append("mdotCode measurement provenance")
    composition_valid = (
        composition_model == "fully-ionized-h-he"
        and hydrogen_mass_fraction is not None
        and np.isfinite(hydrogen_mass_fraction)
        and 0.0 <= hydrogen_mass_fraction <= 1.0
    )
    if not composition_valid:
        missing.append("fully-ionized-h-he composition with hydrogenMassFraction in [0,1]")
    exact_hydrogen_composition = (
        composition_valid
        and hydrogen_mass_fraction is not None
        and np.isclose(float(hydrogen_mass_fraction), 1.0, rtol=0.0, atol=1.0e-15)
    )
    if not exact_hydrogen_composition:
        missing.append("eht-r-beta-v1 composition fixed to fully ionized hydrogen X=1 (n_e=n_i)")
    closure_used = (
        electron_model == EHT_RBETA_MODEL
        and thetae_prescription.get("schema") == EHT_RBETA_SCHEMA
        and thetae_prescription.get("model") == EHT_RBETA_MODEL
        and thetae_prescription.get("resolvedModel") == EHT_RBETA_MODEL
        and thetae_prescription.get("appliedModel") == EHT_RBETA_MODEL
        and thetae_prescription.get("type") == "exact_eht_rbeta_electron_temperature"
        and electron_inputs_explicit
        and thetae_prescription.get("uToThetae") is None
        and thetae_prescription.get("betaConvention") == "beta=p_gas/p_mag"
        and thetae_prescription.get("pressureDefinition") == "p_gas=(gammaFluid-1)*u"
        and thetae_prescription.get("magneticPressureDefinition") == "p_mag=0.5*b_mu_b^mu"
        and thetae_prescription.get("magneticInvariantSource") == "b_mu_b^mu"
        and thetae_prescription.get("exactPrimitiveVectors") is True
        and thetae_prescription.get("sourceFieldsFaithful") is True
        and thetae_prescription.get("floorsApplied") is False
        and thetae_prescription.get("ceilingsApplied") is False
        and thetae_prescription.get("invalidCellPolicy") == "fail-closed"
        and np.isclose(float(thetae_prescription.get("gammaElectron", np.nan)), EHT_RBETA_GAMMA_E, rtol=0.0, atol=1e-15)
        and np.isclose(float(thetae_prescription.get("gammaIon", np.nan)), EHT_RBETA_GAMMA_I, rtol=0.0, atol=1e-15)
        and np.isclose(float(thetae_prescription.get("betaCritical", np.nan)), EHT_RBETA_BETA_CRIT, rtol=0.0, atol=1e-15)
        and np.isclose(float(thetae_prescription.get("protonMassG", np.nan)), M_PROTON_G, rtol=1e-15, atol=0.0)
        and np.isclose(float(thetae_prescription.get("electronMassG", np.nan)), M_ELECTRON_G, rtol=1e-15, atol=0.0)
        and np.isclose(float(thetae_prescription.get("rLow", np.nan)), electron_r_low, rtol=0.0, atol=0.0)
        and np.isclose(float(thetae_prescription.get("rHigh", np.nan)), electron_r_high, rtol=0.0, atol=0.0)
        and adiabatic_gamma is not None
        and np.isclose(
            float(thetae_prescription.get("gammaFluid", np.nan)),
            float(adiabatic_gamma),
            rtol=0.0,
            atol=0.0,
        )
    )
    if not closure_used:
        missing.append("explicit applied eht-r-beta-v1 exact closure with R_low/R_high and no uToThetae")
    if synthetic_b:
        missing.append("imported magnetic field (synthetic B is forbidden)")

    mass_g = float(black_hole_mass_kg) * 1.0e3 if mass_valid else None
    rg_cm = G_CGS * mass_g / (C_CGS * C_CGS) if mass_g is not None else None
    tg_s = rg_cm / C_CGS if rg_cm is not None else None
    mu_e = (
        2.0 / (1.0 + float(hydrogen_mass_fraction))
        if composition_valid and hydrogen_mass_fraction is not None
        else None
    )
    kappa_es = SIGMA_T_CM2 / (mu_e * M_PROTON_G) if mu_e is not None else None
    l_edd_erg_s = (
        4.0 * np.pi * G_CGS * mass_g * C_CGS / kappa_es
        if mass_g is not None and kappa_es is not None
        else None
    )
    mdot_edd_g_s = (
        l_edd_erg_s / (float(eddington_efficiency) * C_CGS * C_CGS)
        if l_edd_erg_s is not None and eta_valid and eddington_efficiency is not None
        else None
    )
    direct_density_valid = (
        direct_density_scale_g_cm3 is not None
        and np.isfinite(direct_density_scale_g_cm3)
        and direct_density_scale_g_cm3 > 0.0
    )
    mass_unit_valid = mass_unit_g is not None and np.isfinite(mass_unit_g) and mass_unit_g > 0.0
    if direct_density_valid:
        mdot_phys_g_s = None
        target_kind = "direct-density-scale"
    elif mass_unit_valid:
        mdot_phys_g_s = None
        target_kind = "direct-mass-unit"
    elif target_mdot_kg_s is not None and np.isfinite(target_mdot_kg_s) and target_mdot_kg_s > 0.0:
        mdot_phys_g_s = float(target_mdot_kg_s) * 1.0e3
        target_kind = "physical-mass-rate"
    elif (
        target_mdot_edd is not None
        and np.isfinite(target_mdot_edd)
        and target_mdot_edd > 0.0
        and mdot_edd_g_s is not None
    ):
        mdot_phys_g_s = float(target_mdot_edd) * mdot_edd_g_s
        target_kind = "eddington-ratio"
    else:
        mdot_phys_g_s = None
        target_kind = "missing"
    if target_kind in ("physical-mass-rate", "eddington-ratio"):
        normalization_basis = "mdot-derived"
    elif target_kind in ("direct-density-scale", "direct-mass-unit"):
        normalization_basis = target_kind
    else:
        normalization_basis = "unresolved"
    normalization_basis_flag = GRMHD_NORMALIZATION_BASIS_FLAGS.get(
        normalization_basis, 0
    )
    mdot_ratio = mdot_phys_g_s / mdot_edd_g_s if mdot_phys_g_s is not None and mdot_edd_g_s is not None else None
    if direct_density_valid:
        rho0_g_cm3 = float(direct_density_scale_g_cm3)
        resolved_mass_unit_g = rho0_g_cm3 * rg_cm**3 if rg_cm is not None else None
    elif mass_unit_valid and rg_cm is not None:
        resolved_mass_unit_g = float(mass_unit_g)
        rho0_g_cm3 = resolved_mass_unit_g / rg_cm**3
    else:
        rho0_g_cm3 = (
            mdot_phys_g_s / (float(mdot_code) * rg_cm * rg_cm * C_CGS)
            if mdot_phys_g_s is not None
            and mdot_code_valid
            and mdot_code is not None
            and rg_cm is not None
            else None
        )
        resolved_mass_unit_g = None
    b0_gauss = C_CGS * np.sqrt(4.0 * np.pi * rho0_g_cm3) if rho0_g_cm3 is not None else None
    ne0_cm3 = rho0_g_cm3 / (mu_e * M_PROTON_G) if rho0_g_cm3 is not None and mu_e is not None else None

    if direct_requested:
        for label, value in (
            ("resolved densityScaleGPerCm3", rho0_g_cm3),
            ("resolved massUnitG", resolved_mass_unit_g),
            ("resolved magneticScaleGauss", b0_gauss),
            ("resolved electronNumberScalePerCm3", ne0_cm3),
        ):
            if value is None or not np.isfinite(value) or value <= 0.0:
                missing.append(f"finite positive {label}")

    if thetae_prescription.get("schema") == EHT_RBETA_SCHEMA:
        electron_closure_metadata: Dict[str, object] = dict(thetae_prescription)
    else:
        electron_closure_metadata = {
            "schema": "legacyRBetaProxyV0",
            "model": str(thetae_prescription.get("resolvedModel", "unresolved")),
            "requestedModel": electron_model,
            "appliedModel": thetae_prescription.get("resolvedModel", "unresolved"),
            "inputsExplicit": bool(electron_inputs_explicit),
            "rLow": float(electron_r_low),
            "rHigh": float(electron_r_high),
            "uToThetae": float(u_to_thetae) if u_to_thetae is not None else None,
            "adiabaticGamma": float(adiabatic_gamma) if adiabatic_gamma is not None else None,
            "formula": (
                "legacy diagnostic proxy only: Ti/Te=(R_low+R_high*beta^2)/(1+beta^2); "
                "thetae=(uToThetae*u/rho)/(Ti/Te)"
            ),
        }

    calibrated = requested_mode == "calibrated" and not missing
    result: Dict[str, object] = {
        "schema": "physicalUnitsV1",
        "requestedMode": requested_mode,
        "calibrated": bool(calibrated),
        "calibrationScope": (
            "HARM/KHARMA density/composition/segment-length scale bridge only; "
            "emissivity, absorptivity, Faraday, and electron distributions remain diagnostic"
        ),
        "rendererConsumesPhysicalUnits": False,
        "rendererConsumesPhysicalUnitScaleBridge": True,
        "rendererScaleBridgeABI": "GRMHDPhysicalUnitsV1/96-byte/buffer5",
        "rendererNormalizationBasisABI": GRMHD_NORMALIZATION_BASIS_ABI,
        "rendererNormalizationBasisFlag": int(normalization_basis_flag),
        "rendererUnavailableQuantityEncoding": GRMHD_UNAVAILABLE_QUANTITY_ENCODING,
        "absoluteFluxClaimAllowed": False,
        "renderClassification": "diagnostic-code-unit-surrogate",
        "missingRequiredInputs": missing,
        "inputs": {
            "blackHoleMassKg": float(black_hole_mass_kg) if black_hole_mass_kg is not None else None,
            "targetKind": target_kind,
            "normalizationBasis": normalization_basis,
            "targetMdotKgPerS": float(target_mdot_kg_s) if target_mdot_kg_s is not None else None,
            "targetMdotEdd": float(target_mdot_edd) if target_mdot_edd is not None else None,
            "radiativeEfficiencyEta": (
                float(eddington_efficiency) if eddington_efficiency is not None else None
            ),
            "mdotCode": float(mdot_code) if mdot_code is not None else None,
            "mdotCodeProvenance": mdot_code_provenance.strip(),
            "mdotCodeRequirement": "must be supplied/measured from the source snapshot; never inferred from rho",
            "compositionModel": composition_model,
            "hydrogenMassFraction": (
                float(hydrogen_mass_fraction) if hydrogen_mass_fraction is not None else None
            ),
            "electronClosure": electron_closure_metadata,
        },
        "eddingtonConvention": {
            "name": "composition-aware electron-scattering Eddington rate",
            "formulae": [
                "mu_e=2/(1+X) for fully ionized H/He without pairs/metals",
                "kappa_es=sigma_T/(mu_e*m_p)",
                "L_Edd=4*pi*G*M*c/kappa_es",
                "Mdot_Edd=L_Edd/(eta*c^2)",
            ],
        },
        "formulae": {
            "gravitationalRadius": "r_g=G*M_BH/c^2",
            "gravitationalTime": "t_g=r_g/c=G*M_BH/c^3",
            "densityScale": "rho0=Mdot_phys/(mdot_code*r_g^2*c)",
            "magneticScaleGaussian": "B0=c*sqrt(4*pi*rho0)",
            "electronNumberScale": "n_e0=rho0/(mu_e*m_p)",
        },
        "derived": {
            "gravitationalRadiusCm": rg_cm,
            "gravitationalRadiusM": rg_cm * 1.0e-2 if rg_cm is not None else None,
            "gravitationalTimeS": tg_s,
            "meanMolecularWeightPerElectron": mu_e,
            "electronScatteringOpacityCm2PerG": kappa_es,
            "eddingtonLuminosityErgPerS": l_edd_erg_s,
            "eddingtonMdotGPerS": mdot_edd_g_s,
            "physicalMdotGPerS": mdot_phys_g_s,
            "physicalMdotKgPerS": mdot_phys_g_s * 1.0e-3 if mdot_phys_g_s is not None else None,
            "physicalMdotEddRatio": mdot_ratio,
            "densityScaleGPerCm3": rho0_g_cm3,
            "densityScaleKgPerM3": rho0_g_cm3 * 1.0e3 if rho0_g_cm3 is not None else None,
            "magneticScaleGauss": float(b0_gauss) if b0_gauss is not None else None,
            "magneticScaleTesla": float(b0_gauss) * 1.0e-4 if b0_gauss is not None else None,
            "electronNumberScalePerCm3": ne0_cm3,
            "electronNumberScalePerM3": ne0_cm3 * 1.0e6 if ne0_cm3 is not None else None,
        },
        "units": {
            "mass": "kg input, g internal cgs",
            "length": "cm and m",
            "time": "s",
            "massAccretionRate": "g s^-1 and kg s^-1",
            "density": "g cm^-3 and kg m^-3",
            "magneticField": "gauss (Gaussian cgs) and tesla",
            "electronNumberDensity": "cm^-3 and m^-3",
        },
        "assumptions": [
            "dimensionless GRMHD coordinates are measured in r_g=GM/c^2",
            "HARM magnetic code units absorb sqrt(4*pi); B0 restores Gaussian gauss",
            "composition is fully ionized hydrogen/helium with no pairs or metals",
            "mdot_code is independently measured/supplied for the selected snapshot and averaging convention",
            "volume channels remain code-unit values; the renderer applies audited scale factors without rewriting them",
        ],
        "blockers": [
            "uncalibrated diagnostic mode intentionally retains the legacy rhoCode*1e8 and 0.5 m fallbacks",
            "Metal synchrotron still uses fixed rhoRef/bRef/thetaRef and empirical jNorm",
            "the current GRMHD photon/fluid contraction is not yet a shared covariant tetrad implementation",
            "physical electron distributions and covariant emissivity/absorptivity/Faraday coefficients are not implemented",
            "the scale bridge alone cannot support an absolute-flux, spectrum, polarization, or photosphere claim",
        ],
    }
    if direct_requested:
        inputs = result["inputs"]
        derived = result["derived"]
        formulae = result["formulae"]
        assumptions = result["assumptions"]
        assert isinstance(inputs, dict)
        assert isinstance(derived, dict)
        assert isinstance(formulae, dict)
        assert isinstance(assumptions, list)
        inputs.update({
            "directDensityScaleGPerCm3": (
                float(direct_density_scale_g_cm3)
                if direct_density_scale_g_cm3 is not None
                else None
            ),
            "massUnitG": float(mass_unit_g) if mass_unit_g is not None else None,
            "mdotCodeRequirement": "must be null for a direct normalization basis",
        })
        derived["massUnitG"] = resolved_mass_unit_g
        formulae["densityScale"] = (
            "rho0=directDensityScaleGPerCm3; M_unit=rho0*r_g^3"
            if target_kind == "direct-density-scale"
            else "rho0=M_unit/r_g^3; M_unit=massUnitG"
        )
        result["absoluteMdotClaimAllowed"] = False
        result["scientificPromotionAllowed"] = False
        assumptions[:] = [
            item
            for item in assumptions
            if not str(item).startswith("mdot_code is independently")
        ]
        assumptions.append(
            "the direct rho0/M_unit basis makes no physical accretion-rate claim"
        )
    return result


def _collect_datasets(h5: "h5py.File") -> Dict[str, object]:
    out: Dict[str, object] = {}

    def visit(name: str, obj: object) -> None:
        if isinstance(obj, h5py.Dataset):
            out[name] = obj

    h5.visititems(visit)
    return out


def _matches(ds_map: Dict[str, object], key: str) -> List[str]:
    if key in ds_map:
        return [key]
    suffix = "/" + key
    return [name for name in ds_map.keys() if name.endswith(suffix) or name == key]


def _resolve_key(
    ds_map: Dict[str, object],
    explicit: str,
    candidates: Iterable[str],
    label: str,
) -> str:
    if explicit:
        m = _matches(ds_map, explicit)
        if len(m) == 1:
            return m[0]
        if len(m) > 1:
            raise ValueError(f"ambiguous {label} key '{explicit}': matches={m}")
        raise KeyError(f"{label} key '{explicit}' not found")

    for cand in candidates:
        m = _matches(ds_map, cand)
        if len(m) == 1:
            return m[0]
        if len(m) > 1:
            return sorted(m, key=len)[0]

    tried = ", ".join(candidates)
    raise KeyError(f"failed to auto-detect {label}; tried: {tried}")


def _resolve_optional_key(
    ds_map: Dict[str, object],
    explicit: str,
    candidates: Iterable[str],
) -> Optional[str]:
    if explicit:
        m = _matches(ds_map, explicit)
        if len(m) == 1:
            return m[0]
        if len(m) > 1:
            raise ValueError(f"ambiguous key '{explicit}': matches={m}")
        raise KeyError(f"key '{explicit}' not found")

    for cand in candidates:
        m = _matches(ds_map, cand)
        if len(m) == 1:
            return m[0]
        if len(m) > 1:
            return sorted(m, key=len)[0]
    return None


def _coord_1d(arr: np.ndarray, label: str) -> np.ndarray:
    a = np.asarray(arr, dtype=np.float64).squeeze()
    if a.ndim == 1:
        return a
    if a.ndim == 2:
        std0 = float(np.nanmean(np.nanstd(a, axis=0)))
        std1 = float(np.nanmean(np.nanstd(a, axis=1)))
        if std0 <= std1:
            return np.nanmean(a, axis=0)
        return np.nanmean(a, axis=1)
    raise ValueError(f"{label} coordinate must be 1D or 2D; got shape={a.shape}")


def _theta_coordinate(arr: np.ndarray, nr: int) -> np.ndarray:
    """Keep a native theta(r,x2) map when the source chart is radius dependent."""
    theta = np.asarray(arr, dtype=np.float64).squeeze()
    if theta.ndim == 1:
        return theta
    if theta.ndim != 2:
        raise ValueError(f"theta coordinate must be 1D or 2D; got shape={theta.shape}")
    if theta.shape[0] == nr:
        return theta
    if theta.shape[1] == nr:
        return theta.T
    raise ValueError(
        f"2D theta coordinate must include radius axis nr={nr}; got shape={theta.shape}"
    )


def _theta_size(theta: np.ndarray) -> int:
    if theta.ndim == 1:
        return int(theta.size)
    if theta.ndim == 2:
        return int(theta.shape[1])
    raise ValueError(f"theta coordinate must be 1D or 2D; got shape={theta.shape}")


def _decode_scalar(value: object) -> object:
    arr = np.asarray(value)
    if arr.shape == ():
        item = arr.item()
        if isinstance(item, bytes):
            return item.decode("utf-8", errors="replace").strip("\x00")
        if isinstance(item, np.generic):
            return item.item()
        return item
    return value


def _h5_value(h5: "h5py.File", key: str, default: object = None) -> object:
    if key not in h5:
        return default
    return _decode_scalar(h5[key][()])


def _h5_float(h5: "h5py.File", key: str, default: float) -> float:
    value = _h5_value(h5, key, default)
    try:
        return float(value)
    except Exception:
        return float(default)


def _h5_int(h5: "h5py.File", key: str, default: int) -> int:
    value = _h5_value(h5, key, default)
    try:
        return int(value)
    except Exception:
        return int(default)


def _metadata_values(
    h5: "h5py.File",
    dataset_keys: Iterable[str],
    attribute_keys: Iterable[str] = (),
) -> List[Tuple[str, object]]:
    """Collect scalar provenance values without silently choosing one."""
    out: List[Tuple[str, object]] = []
    for key in dataset_keys:
        if key in h5:
            out.append((key, _decode_scalar(h5[key][()])))
    for key in attribute_keys:
        if key in h5.attrs:
            out.append((f"@{key}", _decode_scalar(h5.attrs[key])))
    return out


def _consistent_float_metadata(
    values: List[Tuple[str, object]],
    label: str,
    atol: float = 1.0e-12,
) -> Tuple[Optional[float], List[str]]:
    parsed: List[Tuple[str, float]] = []
    for source, raw in values:
        try:
            value = float(raw)
        except Exception as exc:
            raise ValueError(f"invalid {label} metadata at {source}: {raw!r}") from exc
        if not np.isfinite(value):
            raise ValueError(f"non-finite {label} metadata at {source}: {raw!r}")
        parsed.append((source, value))
    if not parsed:
        return None, []
    reference = parsed[0][1]
    inconsistent = [(source, value) for source, value in parsed[1:] if abs(value - reference) > atol]
    if inconsistent:
        detail = ", ".join(f"{source}={value:.17g}" for source, value in parsed)
        raise ValueError(f"inconsistent {label} metadata: {detail}")
    return reference, [source for source, _ in parsed]


def _resolve_eht_rbeta_gammas(
    h5: "h5py.File",
    cli_gamma_fluid: Optional[float],
) -> Dict[str, object]:
    """Resolve the v1 gas gamma without silently overriding source metadata."""
    gamma_fluid, gamma_fluid_paths = _consistent_float_metadata(
        _metadata_values(h5, ["header/gam", "header/gamma"]),
        "fluid adiabatic gamma",
    )
    if gamma_fluid is None:
        if cli_gamma_fluid is None:
            raise ValueError(
                f"{EHT_RBETA_MODEL} requires HDF5 header/gam or header/gamma, "
                "or an explicit --adiabatic-gamma"
            )
        gamma_fluid = float(cli_gamma_fluid)
        gamma_fluid_source = "cli:--adiabatic-gamma"
    else:
        if cli_gamma_fluid is not None and not np.isclose(
            float(cli_gamma_fluid), gamma_fluid, rtol=0.0, atol=1.0e-12
        ):
            raise ValueError(
                "--adiabatic-gamma conflicts with HDF5 fluid gamma metadata: "
                f"cli={float(cli_gamma_fluid):.17g}, hdf5={gamma_fluid:.17g}"
            )
        gamma_fluid_source = "hdf5:" + ",".join(gamma_fluid_paths)
    if not np.isfinite(gamma_fluid) or not (1.0 < gamma_fluid <= 2.0):
        raise ValueError("resolved fluid adiabatic gamma must be finite and in (1,2]")

    gamma_e, gamma_e_paths = _consistent_float_metadata(
        _metadata_values(h5, ["header/gam_e", "header/gamma_e", "gam_e", "gamma_e"]),
        "electron adiabatic gamma",
    )
    gamma_i, gamma_i_paths = _consistent_float_metadata(
        _metadata_values(h5, ["header/gam_p", "header/gamma_p", "gam_p", "gamma_p"]),
        "ion adiabatic gamma",
    )
    if gamma_e is not None and not np.isclose(
        gamma_e, EHT_RBETA_GAMMA_E, rtol=0.0, atol=1.0e-12
    ):
        raise ValueError(
            f"{EHT_RBETA_MODEL} fixes gamma_e=4/3; HDF5 metadata gives {gamma_e:.17g}"
        )
    if gamma_i is not None and not np.isclose(
        gamma_i, EHT_RBETA_GAMMA_I, rtol=0.0, atol=1.0e-12
    ):
        raise ValueError(
            f"{EHT_RBETA_MODEL} fixes gamma_i=5/3; HDF5 metadata gives {gamma_i:.17g}"
        )
    return {
        "gammaFluid": float(gamma_fluid),
        "gammaFluidSource": gamma_fluid_source,
        "gammaFluidDatasetPaths": gamma_fluid_paths,
        "gammaElectron": EHT_RBETA_GAMMA_E,
        "gammaElectronSource": (
            "hdf5-validated-fixed-v1:" + ",".join(gamma_e_paths)
            if gamma_e_paths
            else "fixed:eht-r-beta-v1"
        ),
        "gammaElectronDatasetPaths": gamma_e_paths,
        "gammaIon": EHT_RBETA_GAMMA_I,
        "gammaIonSource": (
            "hdf5-validated-fixed-v1:" + ",".join(gamma_i_paths)
            if gamma_i_paths
            else "fixed:eht-r-beta-v1"
        ),
        "gammaIonDatasetPaths": gamma_i_paths,
    }


def _canonical_chart_name(raw: object) -> str:
    value = str(raw).strip().upper().replace("-", "_").replace(" ", "_")
    aliases = {
        "MODIFIED_KERR_SCHILD": "MKS",
        "MODIFIED_KS": "MKS",
        "FUNKY_MODIFIED_KERR_SCHILD": "FMKS",
        "FUNKY_MODIFIED_KS": "FMKS",
        "MKS3": "MMKS",
    }
    return aliases.get(value, value)


def _consistent_chart_metadata(
    values: List[Tuple[str, object]],
) -> Tuple[Optional[str], List[str]]:
    parsed = [(source, _canonical_chart_name(raw)) for source, raw in values if str(raw).strip()]
    if not parsed:
        return None, []
    reference = parsed[0][1]
    inconsistent = [(source, value) for source, value in parsed[1:] if value != reference]
    if inconsistent:
        detail = ", ".join(f"{source}={value}" for source, value in parsed)
        raise ValueError(f"inconsistent source chart metadata: {detail}")
    return reference, [source for source, _ in parsed]


def _canonical_radius_convention(raw: object) -> Optional[str]:
    value = str(raw).strip().lower().replace(" ", "").replace("_", "")
    if value in {"m", "rg", "r_g", "gm/c^2", "gmc-2", "geometricmass", "massunit"}:
        return "geometric_mass_M"
    if value in {"rs", "r_s", "2m", "2rg", "2r_g", "schwarzschildradius", "r/rs"}:
        return "schwarzschild_radius"
    if not value or value == "auto":
        return None
    raise ValueError(f"unrecognized source radius convention: {raw!r}")


def _radius_factor_for_convention(convention: str) -> float:
    if convention == "geometric_mass_M":
        return 0.5
    if convention == "schwarzschild_radius":
        return 1.0
    raise ValueError(f"unsupported radius convention: {convention}")


def _resolve_source_contract(
    h5: "h5py.File",
    primitive_dump: bool,
    cli_spin: Optional[float],
    cli_chart: str,
    cli_radius_convention: str,
    cli_r_to_rs: Optional[float],
) -> Dict[str, object]:
    """Resolve chart/spin/radius provenance and surface every assumption.

    KHARMA/IHARM native r=exp(x1) is measured in the geometric mass unit M,
    while this renderer stores r/r_s with r_s=2M.  Therefore the format-known
    default scale is 0.5, never 1.0.
    """
    spin_metadata, spin_sources = _consistent_float_metadata(
        _metadata_values(
            h5,
            ["header/a", "header/geom/fmks/a", "header/geom/mmks/a", "header/geom/mks/a"],
            ["a", "spin", "black_hole_spin"],
        ),
        "source spin",
    )
    if cli_spin is not None and spin_metadata is not None and abs(cli_spin - spin_metadata) > 1.0e-12:
        raise ValueError(
            f"--source-spin={cli_spin:.17g} conflicts with HDF5 spin={spin_metadata:.17g}"
        )
    spin = float(cli_spin if cli_spin is not None else spin_metadata) if (cli_spin is not None or spin_metadata is not None) else None
    if spin is not None and not (-0.999999 <= spin <= 0.999999):
        raise ValueError(f"source spin must lie in [-0.999999,0.999999]; got {spin}")

    chart_metadata, chart_sources = _consistent_chart_metadata(
        _metadata_values(
            h5,
            ["header/coordinates", "header/metric", "header/transform"],
            ["coordinates", "metric", "transform", "chart"],
        )
    )
    chart_cli = _canonical_chart_name(cli_chart) if cli_chart.strip() else None
    if chart_cli is not None and chart_metadata is not None and chart_cli != chart_metadata:
        raise ValueError(f"--source-chart={chart_cli} conflicts with HDF5 chart={chart_metadata}")
    chart = chart_cli if chart_cli is not None else chart_metadata

    radius_factor_metadata, radius_factor_sources = _consistent_float_metadata(
        _metadata_values(
            h5,
            ["header/r_to_rs", "header/geom/r_to_rs", "header/radius_to_rs"],
            ["r_to_rs", "radius_to_rs"],
        ),
        "radius-to-r_s factor",
    )
    radius_convention_values = _metadata_values(
        h5,
        ["header/radius_unit", "header/geom/radius_unit", "header/radius_convention"],
        ["radius_unit", "radius_convention"],
    )
    radius_conventions = [
        (source, _canonical_radius_convention(raw)) for source, raw in radius_convention_values
    ]
    radius_conventions = [(source, value) for source, value in radius_conventions if value is not None]
    radius_convention_metadata: Optional[str] = None
    radius_convention_sources: List[str] = []
    if radius_conventions:
        radius_convention_metadata = radius_conventions[0][1]
        if any(value != radius_convention_metadata for _, value in radius_conventions[1:]):
            detail = ", ".join(f"{source}={value}" for source, value in radius_conventions)
            raise ValueError(f"inconsistent source radius convention metadata: {detail}")
        radius_convention_sources = [source for source, _ in radius_conventions]
        convention_factor = _radius_factor_for_convention(radius_convention_metadata)
        if radius_factor_metadata is not None and abs(radius_factor_metadata - convention_factor) > 1.0e-12:
            raise ValueError(
                "radius convention metadata conflicts with numeric r_to_rs: "
                f"{radius_convention_metadata} implies {convention_factor}, got {radius_factor_metadata}"
            )

    cli_convention = _canonical_radius_convention(cli_radius_convention)
    if cli_convention is not None and cli_r_to_rs is not None:
        cli_factor = _radius_factor_for_convention(cli_convention)
        if abs(cli_factor - cli_r_to_rs) > 1.0e-12:
            raise ValueError(
                f"--source-radius-convention={cli_convention} implies --r-to-rs={cli_factor}, "
                f"but got {cli_r_to_rs}"
            )

    format_convention = "geometric_mass_M" if primitive_dump else None
    warnings: List[str] = []
    if cli_r_to_rs is not None:
        r_to_rs = float(cli_r_to_rs)
        factor_source = "cli:--r-to-rs"
        convention = cli_convention or radius_convention_metadata or format_convention
        expected = _radius_factor_for_convention(convention) if convention is not None else None
        if expected is not None and abs(expected - r_to_rs) > 1.0e-12:
            warnings.append(
                f"CLI r_to_rs={r_to_rs:.17g} overrides radius convention {convention} ({expected:.17g})"
            )
    elif cli_convention is not None:
        convention = cli_convention
        r_to_rs = _radius_factor_for_convention(convention)
        factor_source = "cli:--source-radius-convention"
    elif radius_factor_metadata is not None:
        r_to_rs = float(radius_factor_metadata)
        convention = radius_convention_metadata or format_convention
        factor_source = "+".join(radius_factor_sources)
        expected = _radius_factor_for_convention(convention) if convention is not None else None
        if expected is not None and abs(expected - r_to_rs) > 1.0e-12:
            warnings.append(
                f"HDF5 r_to_rs={r_to_rs:.17g} overrides format/convention {convention} ({expected:.17g})"
            )
    elif radius_convention_metadata is not None:
        convention = radius_convention_metadata
        r_to_rs = _radius_factor_for_convention(convention)
        factor_source = "+".join(radius_convention_sources)
    elif primitive_dump:
        convention = "geometric_mass_M"
        r_to_rs = 0.5
        factor_source = "KHARMA/IHARM format contract: r=exp(x1) in M; r_s=2M"
    else:
        convention = "unspecified_assumed_r_over_rs"
        r_to_rs = 1.0
        factor_source = "legacy explicit-dataset fallback"
        warnings.append(
            "source radius convention is missing; assumed source radius already stores r/r_s"
        )

    missing: List[str] = []
    if spin is None:
        missing.append("spin")
    if chart is None:
        missing.append("chart")
    if primitive_dump and missing:
        raise ValueError(
            "KHARMA/IHARM primitive import requires source metadata for "
            + ", ".join(missing)
            + "; provide --source-spin/--source-chart only when independently known"
        )
    if missing:
        warnings.append("source metadata missing: " + ", ".join(missing))

    return {
        "formatFamily": "KHARMA/IHARM" if primitive_dump else "explicit_datasets",
        "spin": {
            "value": spin,
            "sources": (["cli:--source-spin"] if cli_spin is not None else spin_sources),
            "status": "resolved" if spin is not None else "missing",
        },
        "chart": {
            "value": chart,
            "sources": (["cli:--source-chart"] if chart_cli is not None else chart_sources),
            "status": "resolved" if chart is not None else "missing",
        },
        "radius": {
            "convention": convention,
            "inputUnit": "M=GM/c^2" if convention == "geometric_mass_M" else ("r_s=2GM/c^2" if convention == "schwarzschild_radius" else "unspecified"),
            "outputUnit": "r/r_s with r_s=2GM/c^2",
            "rToRs": float(r_to_rs),
            "factorSource": factor_source,
            "metadataFactorSources": radius_factor_sources,
            "metadataConventionSources": radius_convention_sources,
        },
        "warnings": warnings,
        "scientificMetadataComplete": not missing and not warnings,
    }


def _native_theta_and_derivatives(
    h5: "h5py.File",
    chart: str,
    x1: np.ndarray,
    x2: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return theta, dtheta/dx1 and dtheta/dx2 for pinned HARM charts."""
    chart_name = _canonical_chart_name(chart)
    hslope_key = "header/geom/fmks/hslope" if chart_name == "FMKS" else "header/geom/mks/hslope"
    hslope = _h5_float(h5, hslope_key, _h5_float(h5, "header/hslope", 0.3))
    th_g = np.pi * x2 + ((1.0 - hslope) * 0.5) * np.sin(2.0 * np.pi * x2)
    dth_g_dx2 = np.pi + (1.0 - hslope) * np.pi * np.cos(2.0 * np.pi * x2)
    if chart_name == "MKS":
        return (
            np.clip(th_g, 1.0e-6, np.pi - 1.0e-6),
            np.zeros_like(th_g + x1),
            np.broadcast_to(dth_g_dx2, np.broadcast_shapes(np.shape(x1), np.shape(x2))),
        )
    if chart_name != "FMKS":
        raise ValueError(
            f"exact primitive vector transform supports FMKS and MKS; got chart={chart_name}"
        )

    mks_smooth = _h5_float(h5, "header/geom/fmks/mks_smooth", _h5_float(h5, "header/mks_smooth", 0.5))
    poly_alpha = _h5_float(h5, "header/geom/fmks/poly_alpha", _h5_float(h5, "header/poly_alpha", 14.0))
    poly_xt = _h5_float(h5, "header/geom/fmks/poly_xt", _h5_float(h5, "header/poly_xt", 0.82))
    startx1 = _h5_float(h5, "header/geom/startx1", _h5_float(h5, "header/startx1", float(np.min(x1))))
    poly_norm = 0.5 * np.pi / (1.0 + (1.0 / (poly_alpha + 1.0)) / np.power(poly_xt, poly_alpha))
    y = 2.0 * x2 - 1.0
    th_j = poly_norm * y * (1.0 + np.power(y / poly_xt, poly_alpha) / (poly_alpha + 1.0)) + 0.5 * np.pi
    dth_j_dx2 = 2.0 * poly_norm * (1.0 + np.power(y / poly_xt, poly_alpha))
    blend = np.exp(mks_smooth * (startx1 - x1))
    theta_unclipped = th_g + blend * (th_j - th_g)
    dtheta_dx1 = -mks_smooth * blend * (th_j - th_g)
    dtheta_dx2 = dth_g_dx2 + blend * (dth_j_dx2 - dth_g_dx2)
    if not (
        np.all(np.isfinite(theta_unclipped))
        and np.all(np.isfinite(dtheta_dx1))
        and np.all(np.isfinite(dtheta_dx2))
    ):
        raise ValueError("FMKS theta/Jacobian contains non-finite values")
    if np.any(dtheta_dx2 <= 0.0):
        raise ValueError("FMKS theta mapping is not monotonic: dtheta/dx2 <= 0")
    return (
        np.clip(theta_unclipped, 1.0e-6, np.pi - 1.0e-6),
        dtheta_dx1,
        dtheta_dx2,
    )


def _fmks_theta_from_native_x2(h5: "h5py.File", x1: np.ndarray, x2: np.ndarray) -> np.ndarray:
    """FMKS native x2 -> spherical Kerr-Schild theta from pinned pyharm/KHARMA."""
    theta, _, _ = _native_theta_and_derivatives(h5, "FMKS", x1, x2)
    return theta


def _kerr_schild_covariant_metric(
    r: np.ndarray,
    theta: np.ndarray,
    spin: float,
) -> np.ndarray:
    """Spherical ingoing Kerr-Schild metric, signature (-,+,+,+), M=1."""
    rr, th = np.broadcast_arrays(np.asarray(r, dtype=np.float64), np.asarray(theta, dtype=np.float64))
    a = float(spin)
    sin_th = np.sin(th)
    cos_th = np.cos(th)
    sin2 = sin_th * sin_th
    sigma = rr * rr + a * a * cos_th * cos_th
    if np.any(sigma <= 0.0):
        raise ValueError("invalid Kerr-Schild Sigma <= 0")
    f = 2.0 * rr / sigma
    metric = np.zeros((*rr.shape, 4, 4), dtype=np.float64)
    metric[..., 0, 0] = -1.0 + f
    metric[..., 0, 1] = metric[..., 1, 0] = f
    metric[..., 0, 3] = metric[..., 3, 0] = -a * f * sin2
    metric[..., 1, 1] = 1.0 + f
    metric[..., 1, 3] = metric[..., 3, 1] = -a * sin2 * (1.0 + f)
    metric[..., 2, 2] = sigma
    metric[..., 3, 3] = sin2 * (sigma + a * a * sin2 * (1.0 + f))
    return metric


def _native_to_ks_geometry(
    h5: "h5py.File",
    chart: str,
    x1: np.ndarray,
    x2: np.ndarray,
    spin: float,
) -> Dict[str, np.ndarray]:
    """Build exact native->spherical-KS Jacobian and both metrics on an r-theta grid."""
    x1_grid, x2_grid = np.broadcast_arrays(
        np.asarray(x1, dtype=np.float64), np.asarray(x2, dtype=np.float64)
    )
    radius = np.exp(x1_grid)
    theta, dtheta_dx1, dtheta_dx2 = _native_theta_and_derivatives(
        h5, chart, x1_grid, x2_grid
    )
    jacobian = np.zeros((*radius.shape, 4, 4), dtype=np.float64)
    jacobian[..., 0, 0] = 1.0
    jacobian[..., 1, 1] = radius
    jacobian[..., 2, 1] = dtheta_dx1
    jacobian[..., 2, 2] = dtheta_dx2
    jacobian[..., 3, 3] = 1.0
    ks_cov = _kerr_schild_covariant_metric(radius, theta, spin)
    native_cov = np.einsum(
        "...ma,...mn,...nb->...ab", jacobian, ks_cov, jacobian, optimize=True
    )
    try:
        native_con = np.linalg.inv(native_cov)
    except np.linalg.LinAlgError as exc:
        raise ValueError("native metric inversion failed") from exc
    ks_con = np.linalg.inv(ks_cov)
    return {
        "r": radius,
        "theta": theta,
        "jacobian": jacobian,
        "ksCov": ks_cov,
        "ksCon": ks_con,
        "nativeCov": native_cov,
        "nativeCon": native_con,
    }


def _ks_normal_observer_spatial_triad(ks_cov: np.ndarray) -> np.ndarray:
    """Right-handed orthonormal (r,theta,phi) triad on a KS t=constant slice.

    The radial and polar legs are anchored to +partial_r and +partial_theta.
    The azimuthal leg is Gram-Schmidt orthogonalized against the radial leg,
    which is required because spherical Kerr-Schild gamma_rphi is non-zero.
    Returned axes are contravariant coordinate components E[axis, i].
    """
    gamma_rr = ks_cov[..., 1, 1]
    gamma_tt = ks_cov[..., 2, 2]
    gamma_rp = ks_cov[..., 1, 3]
    gamma_pp = ks_cov[..., 3, 3]
    phi_norm2 = gamma_pp - gamma_rp * gamma_rp / gamma_rr
    if np.any(gamma_rr <= 0.0) or np.any(gamma_tt <= 0.0) or np.any(phi_norm2 <= 0.0):
        raise ValueError("Kerr-Schild spatial metric is not positive definite")
    triad = np.zeros((*ks_cov.shape[:-2], 3, 3), dtype=np.float64)
    triad[..., 0, 0] = 1.0 / np.sqrt(gamma_rr)
    triad[..., 1, 1] = 1.0 / np.sqrt(gamma_tt)
    phi_norm = np.sqrt(phi_norm2)
    triad[..., 2, 0] = -(gamma_rp / gamma_rr) / phi_norm
    triad[..., 2, 2] = 1.0 / phi_norm
    return triad


def _primitive_vector_mode(
    source_format: Dict[str, object],
    requested: str,
) -> Tuple[str, List[str]]:
    chart = _canonical_chart_name(source_format.get("coordinates", ""))
    version = str(source_format.get("codeVersion", "")).strip().upper()
    warnings: List[str] = []
    convention_known = version.startswith("KHARMA") or version.startswith("IHARM")
    chart_supported = chart in {"FMKS", "MKS"}
    eligible = convention_known and chart_supported
    if requested == "exact" and not eligible:
        reasons = []
        if not convention_known:
            reasons.append("header/version does not identify KHARMA or iharm")
        if not chart_supported:
            reasons.append(f"chart {chart or '<missing>'} is not FMKS/MKS")
        raise ValueError("exact primitive vector transform rejected: " + "; ".join(reasons))
    if requested == "diagnostic" or not eligible:
        if not eligible:
            warnings.append(
                "primitive U/B convention is not pinned for this source; retaining diagnostic proxy"
            )
        return "diagnostic", warnings
    return "exact-harm-utilde-ct-b", warnings


def _harm_native_primitive_four_vectors(
    native_cov: np.ndarray,
    native_con: np.ndarray,
    utilde: np.ndarray,
    b_primitive: np.ndarray,
) -> Dict[str, np.ndarray]:
    """Pinned pyharm/iharm/KHARMA primitive recovery in the native chart."""
    qsq = np.einsum(
        "...ij,...pi,...pj->...p",
        native_cov[..., 1:, 1:],
        utilde,
        utilde,
        optimize=True,
    )
    if np.any(~np.isfinite(qsq)) or np.any(qsq < -1.0e-11):
        raise ValueError("invalid HARM utilde: gamma^2-1 is non-finite or negative")
    gamma = np.sqrt(1.0 + np.maximum(qsq, 0.0))
    alpha = 1.0 / np.sqrt(-native_con[..., 0, 0])
    if np.any(~np.isfinite(alpha)) or np.any(alpha <= 0.0):
        raise ValueError("invalid native lapse in primitive vector transform")

    shape = utilde.shape[:-1]
    u_native = np.empty((*shape, 4), dtype=np.float64)
    u_native[..., 0] = gamma / alpha[..., None]
    u_native[..., 1:] = utilde - (
        gamma[..., None]
        * alpha[..., None, None]
        * native_con[..., 0, 1:][..., None, :]
    )
    u_native_cov = np.einsum(
        "...mn,...pn->...pm", native_cov, u_native, optimize=True
    )
    b_native = np.empty_like(u_native)
    b_native[..., 0] = np.sum(b_primitive * u_native_cov[..., 1:], axis=-1)
    b_native[..., 1:] = (
        b_primitive + b_native[..., 0, None] * u_native[..., 1:]
    ) / u_native[..., 0, None]
    return {
        "gamma": gamma,
        "alpha": alpha,
        "ucon": u_native,
        "ucov": u_native_cov,
        "bcon": b_native,
    }


def _harm_primitive_vectors_to_renderer(
    h5: "h5py.File",
    chart: str,
    spin: float,
    u1: np.ndarray,
    u2: np.ndarray,
    u3: np.ndarray,
    b1: np.ndarray,
    b2: np.ndarray,
    b3: np.ndarray,
    *,
    source_shape: Optional[Tuple[int, int, int]] = None,
    x1_offset: int = 0,
) -> Tuple[Tuple[np.ndarray, np.ndarray, np.ndarray], Tuple[np.ndarray, np.ndarray, np.ndarray], Dict[str, object]]:
    """Transform pinned HARM primitives to renderer-local orthonormal vectors.

    U1..U3 are HARM's utilde^i in the native coordinate basis.  B1..B3 are
    the constrained-transport primitive B^i = *F^{it}.  The stored velocity is
    the Eulerian/normal-observer 3-velocity in a local orthonormal cylindrical
    basis.  The stored magnetic vector is the spatial b-vector in the fluid
    frame obtained by a rotation-free boost of that same Eulerian triad; its
    Euclidean norm is therefore sqrt(b_mu b^mu).
    """
    arrays = [np.asarray(v, dtype=np.float64) for v in (u1, u2, u3, b1, b2, b3)]
    shape = arrays[0].shape
    if len(shape) != 3 or any(v.shape != shape for v in arrays[1:]):
        raise ValueError(f"primitive vector arrays must share (nr,nth,nphi); got {[v.shape for v in arrays]}")
    nr, nth, nphi = shape
    declared_shape = source_shape if source_shape is not None else shape
    source_nr, source_nth, source_nphi = declared_shape
    if x1_offset < 0 or x1_offset + nr > source_nr or nth != source_nth or nphi != source_nphi:
        raise ValueError(
            "primitive vector slab lies outside the declared source grid: "
            f"slab={(nr, nth, nphi)} offset={x1_offset} source={declared_shape}"
        )
    for key, actual in (("header/n1", source_nr), ("header/n2", source_nth), ("header/n3", source_nphi)):
        declared = _h5_int(h5, key, actual)
        if declared != actual:
            raise ValueError(
                f"exact primitive vector transform rejects grid-shape mismatch: {key}={declared}, data={actual}"
            )
    ghost_zones = _h5_int(h5, "header/ng", 0)
    if ghost_zones != 0:
        raise ValueError(
            f"exact primitive vector transform has not validated nonzero ghost-zone indexing (header/ng={ghost_zones})"
        )
    numlevel = _h5_int(h5, "header/numlevel", 1)
    if numlevel != 1:
        raise ValueError(
            f"exact primitive vector transform requires a uniform single-level dump; header/numlevel={numlevel}"
        )
    base_metric = str(_h5_value(h5, "header/base", "SPHERICAL_KS")).strip().upper()
    if base_metric not in {"SPHERICAL_KS", "KS", "KERR_SCHILD", "KERR-SCHILD"}:
        raise ValueError(
            f"exact primitive vector transform requires spherical Kerr-Schild embedding; header/base={base_metric}"
        )
    startx1 = _h5_float(h5, "header/geom/startx1", _h5_float(h5, "header/startx1", float("nan")))
    startx2 = _h5_float(h5, "header/geom/startx2", _h5_float(h5, "header/startx2", float("nan")))
    dx1 = _h5_float(h5, "header/geom/dx1", _h5_float(h5, "header/dx1", float("nan")))
    dx2 = _h5_float(h5, "header/geom/dx2", _h5_float(h5, "header/dx2", float("nan")))
    if not np.all(np.isfinite([startx1, startx2, dx1, dx2])) or dx1 <= 0.0 or dx2 <= 0.0:
        raise ValueError("exact primitive vector transform requires finite positive native startx/dx metadata")
    x1 = startx1 + (x1_offset + np.arange(nr, dtype=np.float64) + 0.5) * dx1
    x2 = startx2 + (np.arange(nth, dtype=np.float64) + 0.5) * dx2
    geometry = _native_to_ks_geometry(h5, chart, x1[:, None], x2[None, :], spin)
    native_cov = geometry["nativeCov"]
    native_con = geometry["nativeCon"]
    ks_cov = geometry["ksCov"]
    jacobian = geometry["jacobian"]
    theta = geometry["theta"]

    utilde = np.stack(arrays[:3], axis=-1)
    b_primitive = np.stack(arrays[3:], axis=-1)
    native_vectors = _harm_native_primitive_four_vectors(
        native_cov, native_con, utilde, b_primitive
    )
    gamma = native_vectors["gamma"]
    alpha = native_vectors["alpha"]
    u_native = native_vectors["ucon"]
    u_native_cov = native_vectors["ucov"]
    b_native = native_vectors["bcon"]

    u_ks = np.einsum("rtma,rtpa->rtpm", jacobian, u_native, optimize=True)
    b_ks = np.einsum("rtma,rtpa->rtpm", jacobian, b_native, optimize=True)
    u_ks_cov = np.einsum("rtmn,rtpn->rtpm", ks_cov, u_ks, optimize=True)
    b_ks_cov = np.einsum("rtmn,rtpn->rtpm", ks_cov, b_ks, optimize=True)

    triad = _ks_normal_observer_spatial_triad(ks_cov)
    triad_metric = np.einsum(
        "rtai,rtij,rtbj->rtab", triad, ks_cov[..., 1:, 1:], triad, optimize=True
    )
    u_spatial_hat = np.einsum(
        "rtpi,rtai->rtpa", u_ks_cov[..., 1:], triad, optimize=True
    )
    velocity_hat = u_spatial_hat / gamma[..., None]
    b_euler_hat = np.einsum(
        "rtpi,rtai->rtpa", b_ks_cov[..., 1:], triad, optimize=True
    )
    b_time_hat = alpha[..., None] * b_ks[..., 0]
    v_dot_b = np.sum(velocity_hat * b_euler_hat, axis=-1)
    boost_coefficient = gamma * gamma / (gamma + 1.0) * v_dot_b - gamma * b_time_hat
    b_comoving_hat = b_euler_hat + boost_coefficient[..., None] * velocity_hat

    sin_theta = np.sin(theta)[..., None]
    cos_theta = np.cos(theta)[..., None]
    velocity_r = velocity_hat[..., 0]
    velocity_theta = velocity_hat[..., 1]
    velocity_cyl_r = sin_theta * velocity_r + cos_theta * velocity_theta
    velocity_z = cos_theta * velocity_r - sin_theta * velocity_theta
    velocity_phi = velocity_hat[..., 2]
    b_r = b_comoving_hat[..., 0]
    b_theta = b_comoving_hat[..., 1]
    b_cyl_r = sin_theta * b_r + cos_theta * b_theta
    b_z = cos_theta * b_r - sin_theta * b_theta
    b_phi = b_comoving_hat[..., 2]

    u_norm = np.einsum("rtpm,rtpm->rtp", u_ks_cov, u_ks, optimize=True)
    u_dot_b = np.einsum("rtpm,rtpm->rtp", u_ks_cov, b_ks, optimize=True)
    b_sq = np.einsum("rtpm,rtpm->rtp", b_ks_cov, b_ks, optimize=True)
    b_comoving_sq = np.sum(b_comoving_hat * b_comoving_hat, axis=-1)
    velocity_sq = np.sum(velocity_hat * velocity_hat, axis=-1)
    utilde_recovered = u_native[..., 1:] + (
        gamma[..., None]
        * alpha[..., None, None]
        * native_con[..., 0, 1:][:, :, None, :]
    )
    b_recovered = (
        b_native[..., 1:] * u_native[..., 0, None]
        - b_native[..., 0, None] * u_native[..., 1:]
    )
    residuals = {
        "uNormMaxAbs": float(np.max(np.abs(u_norm + 1.0))),
        "uDotBMaxAbs": float(np.max(np.abs(u_dot_b))),
        "bNormFrameMaxAbs": float(np.max(np.abs(b_sq - b_comoving_sq))),
        "utildeRoundTripMaxAbs": float(np.max(np.abs(utilde_recovered - utilde))),
        "primitiveBRoundTripMaxAbs": float(np.max(np.abs(b_recovered - b_primitive))),
        "triadOrthonormalMaxAbs": float(
            np.max(np.abs(triad_metric - np.eye(3, dtype=np.float64)))
        ),
        "velocityIdentityMaxAbs": float(
            np.max(np.abs(velocity_sq - (1.0 - 1.0 / (gamma * gamma))))
        ),
        "comovingBTimeMaxAbs": float(np.max(np.abs(gamma * (b_time_hat - v_dot_b)))),
    }
    tolerances = {
        "uNormMaxAbs": 2.0e-9,
        "uDotBMaxAbs": 2.0e-8,
        "bNormFrameMaxAbs": 2.0e-8,
        "utildeRoundTripMaxAbs": 2.0e-10,
        "primitiveBRoundTripMaxAbs": 2.0e-10,
        "triadOrthonormalMaxAbs": 2.0e-10,
        "velocityIdentityMaxAbs": 2.0e-10,
        "comovingBTimeMaxAbs": 2.0e-8,
    }
    failures = [key for key, value in residuals.items() if not np.isfinite(value) or value > tolerances[key]]
    if failures:
        detail = ", ".join(f"{key}={residuals[key]:.6g}>{tolerances[key]:.6g}" for key in failures)
        raise ValueError("primitive vector invariant validation failed: " + detail)
    if np.any(velocity_sq >= 1.0 + 1.0e-12) or np.any(b_sq < -1.0e-10):
        raise ValueError("primitive vector transform produced superluminal velocity or spacelike-field failure")

    stats: Dict[str, object] = {
        "mode": "exact-harm-utilde-ct-b",
        "inputVelocityConvention": "HARM utilde^i in native coordinate basis",
        "inputMagneticConvention": "HARM constrained-transport B^i=*F^{it} in native coordinate basis",
        "velocityOutput": "normal-observer orthonormal cylindrical beta (R,phi,z)",
        "magneticOutput": (
            "fluid-comoving b spatial vector in the rotation-free boost of the normal-observer "
            "orthonormal cylindrical triad; norm=sqrt(b_mu b^mu); HARM code units with sqrt(4pi) absorbed"
        ),
        "triad": (
            "KS t-slice Gram-Schmidt triad: +partial_r, +partial_theta, then +partial_phi "
            "orthogonalized against radial"
        ),
        "residuals": residuals,
        "tolerances": tolerances,
        "gamma": _finite_stats(gamma),
        "speed": _finite_stats(np.sqrt(np.maximum(velocity_sq, 0.0))),
        "bComovingMagnitude": _finite_stats(np.sqrt(np.maximum(b_comoving_sq, 0.0))),
        "referencePins": PRIMITIVE_VECTOR_REFERENCE_PINS,
    }
    return (
        (velocity_cyl_r, velocity_phi, velocity_z),
        (b_cyl_r, b_phi, b_z),
        stats,
    )


def _harm_native_grid_coordinates(
    h5: "h5py.File",
    shape: Tuple[int, int, int],
) -> Tuple[np.ndarray, np.ndarray]:
    """Return validated HARM native cell-center x1/x2 coordinates.

    Exact primitive interpolation is defined in the coordinate basis in which
    HARM stores ``U1..U3`` and ``B1..B3``.  Interpolating already transformed
    components would mix vectors expressed in different local bases.
    """
    nr, nth, nphi = shape
    for key, actual in (("header/n1", nr), ("header/n2", nth), ("header/n3", nphi)):
        declared = _h5_int(h5, key, actual)
        if declared != actual:
            raise ValueError(
                "native post-interpolation closure rejects grid-shape mismatch: "
                f"{key}={declared}, data={actual}"
            )
    ghost_zones = _h5_int(h5, "header/ng", 0)
    if ghost_zones != 0:
        raise ValueError(
            "native post-interpolation closure has not validated nonzero ghost-zone "
            f"indexing (header/ng={ghost_zones})"
        )
    numlevel = _h5_int(h5, "header/numlevel", 1)
    if numlevel != 1:
        raise ValueError(
            "native post-interpolation closure requires a uniform single-level dump; "
            f"header/numlevel={numlevel}"
        )
    base_metric = _canonical_base_metric(_h5_value(h5, "header/base", "SPHERICAL_KS"))
    if base_metric != "SPHERICAL_KS":
        raise ValueError(
            "native post-interpolation closure requires spherical Kerr-Schild embedding; "
            f"header/base={base_metric}"
        )
    startx1 = _h5_float(
        h5, "header/geom/startx1", _h5_float(h5, "header/startx1", float("nan"))
    )
    startx2 = _h5_float(
        h5, "header/geom/startx2", _h5_float(h5, "header/startx2", float("nan"))
    )
    dx1 = _h5_float(
        h5, "header/geom/dx1", _h5_float(h5, "header/dx1", float("nan"))
    )
    dx2 = _h5_float(
        h5, "header/geom/dx2", _h5_float(h5, "header/dx2", float("nan"))
    )
    if not np.all(np.isfinite([startx1, startx2, dx1, dx2])) or dx1 <= 0.0 or dx2 <= 0.0:
        raise ValueError(
            "native post-interpolation closure requires finite positive native startx/dx metadata"
        )
    x1 = startx1 + (np.arange(nr, dtype=np.float64) + 0.5) * dx1
    x2 = startx2 + (np.arange(nth, dtype=np.float64) + 0.5) * dx2
    if np.any(np.diff(x1) <= 0.0) or np.any(np.diff(x2) <= 0.0):
        raise ValueError("native HARM cell-center coordinates must be strictly increasing")
    return x1, x2


def _harm_native_phi_grid(h5: "h5py.File", nphi: int) -> Tuple[float, float]:
    startx3 = _h5_float(
        h5, "header/geom/startx3", _h5_float(h5, "header/startx3", float("nan"))
    )
    dx3 = _h5_float(
        h5, "header/geom/dx3", _h5_float(h5, "header/dx3", float("nan"))
    )
    if not np.isfinite(startx3) or not np.isfinite(dx3) or dx3 <= 0.0:
        raise ValueError("native post-interpolation closure requires finite startx3 and dx3>0")
    span = float(nphi) * dx3
    if not np.isclose(span, 2.0 * np.pi, rtol=0.0, atol=2.0e-12):
        raise ValueError(
            "native HARM x3 cell centers must cover one complete periodic domain; "
            f"n3*dx3={span:.17g}"
        )
    return float(startx3), float(dx3)


def _invert_native_theta_at_x1(
    h5: "h5py.File",
    chart: str,
    x1_query: np.ndarray,
    theta_query: np.ndarray,
    x2_centers: np.ndarray,
) -> Tuple[np.ndarray, float]:
    """Invert monotonic theta(x1,x2) without a fitted or clipped inverse."""
    x1q, thetaq = np.broadcast_arrays(
        np.asarray(x1_query, dtype=np.float64),
        np.asarray(theta_query, dtype=np.float64),
    )
    if np.any(~np.isfinite(x1q)) or np.any(~np.isfinite(thetaq)):
        raise ValueError("native theta inverse rejects non-finite target coordinates")
    low = np.full(x1q.shape, float(x2_centers[0]), dtype=np.float64)
    high = np.full(x1q.shape, float(x2_centers[-1]), dtype=np.float64)
    theta_low = _native_theta_and_derivatives(h5, chart, x1q, low)[0]
    theta_high = _native_theta_and_derivatives(h5, chart, x1q, high)[0]
    contained = (thetaq >= theta_low) & (thetaq <= theta_high)
    if not np.all(contained):
        bad = int(np.flatnonzero(~contained)[0])
        raise ValueError(
            "native post-interpolation closure target theta is outside source cell-center "
            f"support at row {bad}: theta={thetaq.reshape(-1)[bad]:.17g}, "
            f"support=[{theta_low.reshape(-1)[bad]:.17g},"
            f"{theta_high.reshape(-1)[bad]:.17g}]"
        )
    # Fixed-iteration bisection is deterministic and uses the exact pinned
    # FMKS/MKS forward map at the target x1.  No extrapolation or boundary
    # floor is admitted.
    for _ in range(64):
        mid = 0.5 * (low + high)
        theta_mid = _native_theta_and_derivatives(h5, chart, x1q, mid)[0]
        lower_side = theta_mid < thetaq
        low = np.where(lower_side, mid, low)
        high = np.where(lower_side, high, mid)
    x2_query = 0.5 * (low + high)
    theta_reconstructed = _native_theta_and_derivatives(
        h5, chart, x1q, x2_query
    )[0]
    residual = float(np.max(np.abs(theta_reconstructed - thetaq)))
    if not np.isfinite(residual) or residual > 8.0e-13:
        raise ValueError(
            "native theta inverse did not converge to the physical target theta: "
            f"max residual={residual:.6g}"
        )
    return x2_query, residual


def _hash_native_query_plan(arrays: Iterable[Tuple[str, np.ndarray]], scalars: Iterable[Tuple[str, object]]) -> str:
    digest = hashlib.sha256()
    for label, value in scalars:
        digest.update(label.encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(value).encode("ascii"))
        digest.update(b"\0")
    for label, value in arrays:
        array = np.ascontiguousarray(value)
        digest.update(label.encode("utf-8"))
        digest.update(b"\0")
        digest.update(array.dtype.str.encode("ascii"))
        digest.update(b"\0")
        digest.update(np.asarray(array.shape, dtype="<i8").tobytes())
        digest.update(array.tobytes())
    return digest.hexdigest()


def _build_native_harm_rphiz_query_plan(
    h5: "h5py.File",
    chart: str,
    spin: float,
    source_shape: Tuple[int, int, int],
    source_r_normalized: np.ndarray,
    r_to_rs: float,
    r_dst: np.ndarray,
    z_dst: np.ndarray,
    out_nphi: int,
) -> Dict[str, object]:
    """Freeze one native-coordinate query plan shared by every HARM primitive."""
    if not np.isfinite(r_to_rs) or r_to_rs <= 0.0:
        raise ValueError("native HARM query requires finite positive rToRs")
    nr, nth, nphi = source_shape
    if nr < 2 or nth < 2 or nphi < 2 or out_nphi < 2:
        raise ValueError("native HARM query requires at least two cells on every interpolated axis")
    x1_centers, x2_centers = _harm_native_grid_coordinates(h5, source_shape)
    startx3, dx3 = _harm_native_phi_grid(h5, nphi)
    declared_r_m = np.exp(x1_centers)
    supplied_r_m = np.asarray(source_r_normalized, dtype=np.float64) / float(r_to_rs)
    if supplied_r_m.shape != (nr,) or not np.allclose(
        supplied_r_m, declared_r_m, rtol=2.0e-13, atol=0.0
    ):
        raise ValueError("native x1 cell centers disagree with the imported radius coordinate")

    r_target = np.asarray(r_dst, dtype=np.float64)
    z_target = np.asarray(z_dst, dtype=np.float64)
    r_cyl, z_cyl = np.meshgrid(r_target, z_target, indexing="xy")
    spherical_r_norm = np.sqrt(r_cyl * r_cyl + z_cyl * z_cyl).reshape(-1)
    r_query_m = spherical_r_norm / float(r_to_rs)
    theta_query = np.arctan2(np.maximum(r_cyl, 0.0), z_cyl).reshape(-1)
    if np.any(~np.isfinite(r_query_m)) or np.any(r_query_m <= 0.0):
        raise ValueError("native HARM query produced a non-finite/nonpositive spherical radius")
    # This is also the signed-spin/horizon admission gate for both the BL
    # position query and the post-interpolation vector closure.
    shift = _ks_to_bl_phi_shift(r_query_m, spin)
    x1_query = np.log(r_query_m)
    x1_support_tolerance = 32.0 * np.finfo(np.float64).eps * max(
        1.0, abs(float(x1_centers[0])), abs(float(x1_centers[-1]))
    )
    if (
        np.any(x1_query < x1_centers[0] - x1_support_tolerance)
        or np.any(x1_query > x1_centers[-1] + x1_support_tolerance)
    ):
        bad_mask = (
            (x1_query < x1_centers[0] - x1_support_tolerance)
            | (x1_query > x1_centers[-1] + x1_support_tolerance)
        )
        bad = int(np.flatnonzero(bad_mask)[0])
        raise ValueError(
            "native post-interpolation closure target radius is outside source cell-center "
            f"support at row {bad}: x1={x1_query[bad]:.17g}, "
            f"support=[{x1_centers[0]:.17g},{x1_centers[-1]:.17g}]"
        )
    # A target analytically on a source cell center can differ by one ulp
    # after exp/log and r_s<->M round trips.  Snap only this roundoff-width
    # neighborhood for weights; target metric reconstruction still uses the
    # physical x1_query below.
    x1_weight_query = np.clip(x1_query, x1_centers[0], x1_centers[-1])
    x2_query, inverse_residual = _invert_native_theta_at_x1(
        h5, chart, x1_query, theta_query, x2_centers
    )

    x1_hi = np.searchsorted(x1_centers, x1_weight_query, side="right")
    x1_hi = np.clip(x1_hi, 1, nr - 1)
    x1_lo = x1_hi - 1
    wx1 = (x1_weight_query - x1_centers[x1_lo]) / (
        x1_centers[x1_hi] - x1_centers[x1_lo]
    )
    x2_hi = np.searchsorted(x2_centers, x2_query, side="right")
    x2_hi = np.clip(x2_hi, 1, nth - 1)
    x2_lo = x2_hi - 1
    wx2 = (x2_query - x2_centers[x2_lo]) / (
        x2_centers[x2_hi] - x2_centers[x2_lo]
    )
    if (
        np.any(~np.isfinite(wx1))
        or np.any(~np.isfinite(wx2))
        or np.any(wx1 < 0.0)
        or np.any(wx1 > 1.0)
        or np.any(wx2 < 0.0)
        or np.any(wx2 > 1.0)
    ):
        raise ValueError("native HARM interpolation weights left the closed unit interval")

    # Freeze the absolute native cell-center origin and every periodic weight,
    # rather than only a relative spin-dependent phase difference.
    phi_probe_rows = np.zeros((r_query_m.size, nphi), dtype=np.float64)
    _, phi_weights = _periodic_linear_resample_native_cell_centers(
        phi_probe_rows, out_nphi, shift, startx3, dx3
    )
    digest = _hash_native_query_plan(
        (
            ("x1Lo", np.asarray(x1_lo, dtype="<i8")),
            ("x1Hi", np.asarray(x1_hi, dtype="<i8")),
            ("x2Lo", np.asarray(x2_lo, dtype="<i8")),
            ("x2Hi", np.asarray(x2_hi, dtype="<i8")),
            ("wx1", np.asarray(wx1, dtype="<f8")),
            ("wx2", np.asarray(wx2, dtype="<f8")),
            ("phiShift", np.asarray(shift, dtype="<f8")),
            ("phiLower", np.asarray(phi_weights["lower"], dtype="<i8")),
            ("phiUpper", np.asarray(phi_weights["upper"], dtype="<i8")),
            ("phiFraction", np.asarray(phi_weights["fraction"], dtype="<f8")),
            ("rM", np.asarray(r_query_m, dtype="<f8")),
            ("theta", np.asarray(theta_query, dtype="<f8")),
        ),
        (
            ("sourceShape", f"{nr},{nth},{nphi}"),
            ("outputShape", f"{z_target.size},{out_nphi},{r_target.size}"),
            ("spin", format(float(spin), ".17g")),
            ("startx3", format(startx3, ".17g")),
            ("dx3", format(dx3, ".17g")),
        ),
    )
    return {
        "sourceShape": source_shape,
        "outputShape": (int(z_target.size), int(out_nphi), int(r_target.size)),
        "x1Lo": x1_lo,
        "x1Hi": x1_hi,
        "x2Lo": x2_lo,
        "x2Hi": x2_hi,
        "wx1": wx1,
        "wx2": wx2,
        "phiShift": shift,
        "phiLower": phi_weights["lower"],
        "phiUpper": phi_weights["upper"],
        "phiFraction": phi_weights["fraction"],
        "startx3": startx3,
        "dx3": dx3,
        "rM": r_query_m,
        "theta": theta_query,
        "x1": x1_query,
        "x2": x2_query,
        "queryPlanSHA256": digest,
        "thetaInverseMaxAbsResidual": inverse_residual,
    }


def _sample_native_harm_primitive_with_plan(
    primitive: np.ndarray,
    plan: Dict[str, object],
) -> np.ndarray:
    """Apply one frozen native query plan without precomputing derived fields."""
    values = np.asarray(primitive, dtype=np.float64)
    source_shape = tuple(int(v) for v in plan["sourceShape"])  # type: ignore[arg-type]
    if values.shape != source_shape:
        raise ValueError(
            f"native primitive shape {values.shape} does not match query plan {source_shape}"
        )
    if np.any(~np.isfinite(values)):
        raise ValueError("native post-interpolation closure rejects non-finite primitive inputs")
    x1_lo = np.asarray(plan["x1Lo"], dtype=np.int64)
    x1_hi = np.asarray(plan["x1Hi"], dtype=np.int64)
    x2_lo = np.asarray(plan["x2Lo"], dtype=np.int64)
    x2_hi = np.asarray(plan["x2Hi"], dtype=np.int64)
    wx1 = np.asarray(plan["wx1"], dtype=np.float64)
    wx2 = np.asarray(plan["wx2"], dtype=np.float64)
    v00 = values[x1_lo, x2_lo, :]
    v10 = values[x1_hi, x2_lo, :]
    v01 = values[x1_lo, x2_hi, :]
    v11 = values[x1_hi, x2_hi, :]
    value_x2_lo = v00 * (1.0 - wx1[:, None]) + v10 * wx1[:, None]
    value_x2_hi = v01 * (1.0 - wx1[:, None]) + v11 * wx1[:, None]
    source_phi_rows = value_x2_lo * (1.0 - wx2[:, None]) + value_x2_hi * wx2[:, None]
    output_shape = tuple(int(v) for v in plan["outputShape"])  # type: ignore[arg-type]
    lower = np.asarray(plan["phiLower"], dtype=np.int64)
    upper = np.asarray(plan["phiUpper"], dtype=np.int64)
    fraction = np.asarray(plan["phiFraction"], dtype=np.float64)
    if lower.shape != (source_phi_rows.shape[0], output_shape[1]) or upper.shape != lower.shape or fraction.shape != lower.shape:
        raise ValueError("native periodic query weights do not match the target plan")
    sampled = (
        np.take_along_axis(source_phi_rows, lower, axis=1) * (1.0 - fraction)
        + np.take_along_axis(source_phi_rows, upper, axis=1) * fraction
    )
    return sampled.reshape(output_shape[0], output_shape[2], output_shape[1]).transpose(0, 2, 1)


def _boyer_lindquist_covariant_metric(
    r: np.ndarray,
    theta: np.ndarray,
    spin: float,
) -> np.ndarray:
    """Boyer-Lindquist Kerr metric, signature (-,+,+,+), M=1."""
    rr, th = np.broadcast_arrays(
        np.asarray(r, dtype=np.float64), np.asarray(theta, dtype=np.float64)
    )
    a = float(spin)
    sigma = rr * rr + a * a * np.cos(th) ** 2
    delta = rr * rr - 2.0 * rr + a * a
    if np.any(~np.isfinite(sigma)) or np.any(~np.isfinite(delta)) or np.any(sigma <= 0.0) or np.any(delta <= 0.0):
        raise ValueError("Boyer-Lindquist metric requires finite Sigma>0 and Delta>0")
    sin2 = np.sin(th) ** 2
    metric = np.zeros((*rr.shape, 4, 4), dtype=np.float64)
    metric[..., 0, 0] = -(1.0 - 2.0 * rr / sigma)
    metric[..., 0, 3] = metric[..., 3, 0] = -2.0 * a * rr * sin2 / sigma
    metric[..., 1, 1] = sigma / delta
    metric[..., 2, 2] = sigma
    metric[..., 3, 3] = sin2 * (
        rr * rr + a * a + 2.0 * a * a * rr * sin2 / sigma
    )
    return metric


def _ks_contravariant_vectors_to_bl(
    vectors: np.ndarray,
    r: np.ndarray,
    spin: float,
) -> np.ndarray:
    """Apply pinned pyharm/KHARMA spherical-KS -> BL vector basis map."""
    value = np.asarray(vectors, dtype=np.float64)
    radius = np.asarray(r, dtype=np.float64)
    a = float(spin)
    delta = radius * radius - 2.0 * radius + a * a
    if value.shape[:-2] != radius.shape or value.shape[-1] != 4 or np.any(delta <= 0.0):
        raise ValueError("KS->BL vector transform received incompatible/out-of-domain data")
    result = value.copy()
    radial = value[..., 1]
    result[..., 0] = value[..., 0] - (2.0 * radius[..., None] / delta[..., None]) * radial
    result[..., 3] = value[..., 3] - (a / delta[..., None]) * radial
    return result


def _harm_post_interpolation_closure_to_renderer(
    h5: "h5py.File",
    chart: str,
    spin: float,
    plan: Dict[str, object],
    u1: np.ndarray,
    u2: np.ndarray,
    u3: np.ndarray,
    b1: np.ndarray,
    b2: np.ndarray,
    b3: np.ndarray,
) -> Tuple[Tuple[np.ndarray, np.ndarray, np.ndarray], Tuple[np.ndarray, np.ndarray, np.ndarray], Dict[str, object]]:
    """Reconstruct all vector-derived fields only after primitive interpolation."""
    output_shape = tuple(int(v) for v in plan["outputShape"])  # type: ignore[arg-type]
    arrays = [np.asarray(v, dtype=np.float64) for v in (u1, u2, u3, b1, b2, b3)]
    if any(v.shape != output_shape for v in arrays):
        raise ValueError("post-interpolation primitive arrays do not share the target texture shape")
    nrow = output_shape[0] * output_shape[2]
    nphi = output_shape[1]

    def rows_phi(value: np.ndarray) -> np.ndarray:
        return value.transpose(0, 2, 1).reshape(nrow, nphi)

    utilde = np.stack([rows_phi(v) for v in arrays[:3]], axis=-1)
    b_primitive = np.stack([rows_phi(v) for v in arrays[3:]], axis=-1)
    geometry = _native_to_ks_geometry(
        h5,
        chart,
        np.asarray(plan["x1"], dtype=np.float64),
        np.asarray(plan["x2"], dtype=np.float64),
        spin,
    )
    native_vectors = _harm_native_primitive_four_vectors(
        geometry["nativeCov"], geometry["nativeCon"], utilde, b_primitive
    )
    gamma = native_vectors["gamma"]
    alpha_native = native_vectors["alpha"]
    u_native = native_vectors["ucon"]
    b_native = native_vectors["bcon"]
    jacobian = geometry["jacobian"]
    ks_cov = geometry["ksCov"]
    ks_con = geometry["ksCon"]
    u_ks = np.einsum("...ma,...pa->...pm", jacobian, u_native, optimize=True)
    b_ks = np.einsum("...ma,...pa->...pm", jacobian, b_native, optimize=True)
    u_ks_cov = np.einsum("...mn,...pn->...pm", ks_cov, u_ks, optimize=True)
    b_ks_cov = np.einsum("...mn,...pn->...pm", ks_cov, b_ks, optimize=True)

    triad = _ks_normal_observer_spatial_triad(ks_cov)
    triad_metric = np.einsum(
        "...ai,...ij,...bj->...ab", triad, ks_cov[..., 1:, 1:], triad, optimize=True
    )
    u_spatial_hat = np.einsum(
        "...pi,...ai->...pa", u_ks_cov[..., 1:], triad, optimize=True
    )
    velocity_hat = u_spatial_hat / gamma[..., None]
    b_euler_hat = np.einsum(
        "...pi,...ai->...pa", b_ks_cov[..., 1:], triad, optimize=True
    )
    lapse_ks = 1.0 / np.sqrt(-ks_con[..., 0, 0])
    b_time_hat = lapse_ks[..., None] * b_ks[..., 0]
    v_dot_b = np.sum(velocity_hat * b_euler_hat, axis=-1)
    boost_coefficient = gamma * gamma / (gamma + 1.0) * v_dot_b - gamma * b_time_hat
    b_comoving_hat = b_euler_hat + boost_coefficient[..., None] * velocity_hat

    normal = -lapse_ks[..., None] * ks_con[..., :, 0]
    spatial_axes = np.zeros((*triad.shape[:-2], 3, 4), dtype=np.float64)
    spatial_axes[..., :, 1:] = triad
    u_reconstructed = gamma[..., None] * (
        normal[..., None, :] + np.einsum(
            "...pa,...am->...pm", velocity_hat, spatial_axes, optimize=True
        )
    )
    rest_dot = np.sum(velocity_hat * b_comoving_hat, axis=-1)
    b_euler_time_reconstructed = gamma * rest_dot
    b_euler_space_reconstructed = b_comoving_hat + (
        gamma * gamma / (gamma + 1.0) * rest_dot
    )[..., None] * velocity_hat
    b_reconstructed = (
        b_euler_time_reconstructed[..., None] * normal[..., None, :]
        + np.einsum(
            "...pa,...am->...pm",
            b_euler_space_reconstructed,
            spatial_axes,
            optimize=True,
        )
    )

    r_m = np.asarray(plan["rM"], dtype=np.float64)
    theta = np.asarray(plan["theta"], dtype=np.float64)
    u_bl = _ks_contravariant_vectors_to_bl(u_ks, r_m, spin)
    b_bl = _ks_contravariant_vectors_to_bl(b_ks, r_m, spin)
    bl_cov = _boyer_lindquist_covariant_metric(r_m, theta, spin)
    u_bl_cov = np.einsum("...mn,...pn->...pm", bl_cov, u_bl, optimize=True)
    b_bl_cov = np.einsum("...mn,...pn->...pm", bl_cov, b_bl, optimize=True)

    u_norm_ks = np.einsum("...pm,...pm->...p", u_ks_cov, u_ks, optimize=True)
    u_dot_b_ks = np.einsum("...pm,...pm->...p", u_ks_cov, b_ks, optimize=True)
    b_sq_ks = np.einsum("...pm,...pm->...p", b_ks_cov, b_ks, optimize=True)
    u_norm_bl = np.einsum("...pm,...pm->...p", u_bl_cov, u_bl, optimize=True)
    u_dot_b_bl = np.einsum("...pm,...pm->...p", u_bl_cov, b_bl, optimize=True)
    b_sq_bl = np.einsum("...pm,...pm->...p", b_bl_cov, b_bl, optimize=True)
    b_comoving_sq = np.sum(b_comoving_hat * b_comoving_hat, axis=-1)
    velocity_sq = np.sum(velocity_hat * velocity_hat, axis=-1)
    expected_velocity_sq = 1.0 - 1.0 / (gamma * gamma)

    finite_arrays = (
        gamma, alpha_native, u_ks, b_ks, u_bl, b_bl, velocity_hat,
        b_comoving_hat, u_norm_ks, u_dot_b_ks, b_sq_ks, u_norm_bl,
        u_dot_b_bl, b_sq_bl,
    )
    if any(np.any(~np.isfinite(v)) for v in finite_arrays):
        raise ValueError("post-interpolation HARM closure produced a non-finite state")
    if np.any(u_ks[..., 0] <= 0.0) or np.any(u_bl[..., 0] <= 0.0):
        raise ValueError("post-interpolation HARM closure produced a non-future timelike state")
    if np.any(velocity_sq >= 1.0) or np.any(velocity_sq < 0.0):
        raise ValueError("post-interpolation HARM closure produced a superluminal local velocity")
    if np.any(b_sq_ks < -1.0e-10) or np.any(b_sq_bl < -1.0e-10):
        raise ValueError("post-interpolation HARM closure produced a non-spacelike magnetic four-vector")

    residuals = {
        "uNormKSMaxAbs": float(np.max(np.abs(u_norm_ks + 1.0))),
        "uDotBKSMaxAbs": float(np.max(np.abs(u_dot_b_ks))),
        "bNormComovingKSMaxAbs": float(np.max(np.abs(b_sq_ks - b_comoving_sq))),
        "uReconstructionKSMaxAbs": float(np.max(np.abs(u_reconstructed - u_ks))),
        "bReconstructionKSMaxAbs": float(np.max(np.abs(b_reconstructed - b_ks))),
        "uNormBLMaxAbs": float(np.max(np.abs(u_norm_bl + 1.0))),
        "uDotBBLMaxAbs": float(np.max(np.abs(u_dot_b_bl))),
        "bSquaredKSBLMaxAbs": float(np.max(np.abs(b_sq_ks - b_sq_bl))),
        "velocityIdentityMaxAbs": float(np.max(np.abs(velocity_sq - expected_velocity_sq))),
        "triadOrthonormalMaxAbs": float(
            np.max(np.abs(triad_metric - np.eye(3, dtype=np.float64)))
        ),
    }
    tolerances = {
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
    failed = [
        key for key, value in residuals.items()
        if not np.isfinite(value) or value > tolerances[key]
    ]
    if failed:
        raise ValueError(
            "post-interpolation primitive invariant validation failed: "
            + ", ".join(
                f"{key}={residuals[key]:.6g}>{tolerances[key]:.6g}" for key in failed
            )
        )

    sin_theta = np.sin(theta)[..., None]
    cos_theta = np.cos(theta)[..., None]
    velocity_cyl_r = sin_theta * velocity_hat[..., 0] + cos_theta * velocity_hat[..., 1]
    velocity_z = cos_theta * velocity_hat[..., 0] - sin_theta * velocity_hat[..., 1]
    velocity_phi = velocity_hat[..., 2]
    b_cyl_r = sin_theta * b_comoving_hat[..., 0] + cos_theta * b_comoving_hat[..., 1]
    b_z = cos_theta * b_comoving_hat[..., 0] - sin_theta * b_comoving_hat[..., 1]
    b_phi = b_comoving_hat[..., 2]

    def texture_shape(value: np.ndarray) -> np.ndarray:
        return value.reshape(output_shape[0], output_shape[2], output_shape[1]).transpose(0, 2, 1)

    velocity_output = tuple(texture_shape(v) for v in (velocity_cyl_r, velocity_phi, velocity_z))
    magnetic_output = tuple(texture_shape(v) for v in (b_cyl_r, b_phi, b_z))
    encoded_beta = np.stack(velocity_output, axis=-1).astype(np.float32)
    encoded_beta_sq = np.sum(encoded_beta.astype(np.float64) ** 2, axis=-1)
    if np.any(~np.isfinite(encoded_beta)) or np.any(encoded_beta_sq >= 1.0):
        raise ValueError("float32 stored beta would be non-finite or superluminal")

    stats: Dict[str, object] = {
        "mode": "exact-harm-utilde-ct-b",
        "closureSchema": NATIVE_POSTINTERP_CLOSURE_SCHEMA,
        "closureOrder": "interpolate rho,u,U1,U2,U3,B1,B2,B3 once, then reconstruct every derived field",
        "inputVelocityConvention": "HARM utilde^i in native coordinate basis",
        "inputMagneticConvention": "HARM constrained-transport B^i=*F^{it} in native coordinate basis",
        "velocityOutput": "normal-observer orthonormal cylindrical beta (R,phi,z)",
        "magneticOutput": (
            "fluid-comoving b spatial vector in the rotation-free boost of the normal-observer "
            "orthonormal cylindrical triad; norm=sqrt(b_mu b^mu); HARM code units with sqrt(4pi) absorbed"
        ),
        "storedFrame": NATIVE_POSTINTERP_STORED_FRAME,
        "ksToBLVectorBasisAudit": (
            "u_BL^t=u_KS^t-(2r/Delta)u_KS^r; "
            "u_BL^phi=u_KS^phi-(a/Delta)u_KS^r; same map for b^mu"
        ),
        "residuals": residuals,
        "tolerances": tolerances,
        "gamma": _finite_stats(gamma),
        "speed": _finite_stats(np.sqrt(np.maximum(velocity_sq, 0.0))),
        "float32StoredSpeed": _finite_stats(np.sqrt(np.maximum(encoded_beta_sq, 0.0))),
        "bComovingMagnitude": _finite_stats(np.sqrt(np.maximum(b_comoving_sq, 0.0))),
        "referencePins": PRIMITIVE_VECTOR_REFERENCE_PINS,
    }
    return velocity_output, magnetic_output, stats


def _inject_primitive_dump(
    h5: "h5py.File",
    ds_map: Dict[str, object],
    source_contract: Dict[str, object],
    *,
    lazy: bool = False,
) -> Dict[str, object]:
    """Expose KHARMA/IHARM primitive dumps as the generic datasets used below."""
    if "prims" not in ds_map or "header/prim_names" not in ds_map:
        return {"type": "explicit_datasets"}

    prims = ds_map["prims"] if lazy else np.asarray(ds_map["prims"])
    if prims.ndim != 4:
        return {"type": "explicit_datasets", "primitiveRejected": f"prims has shape {prims.shape}"}

    names_raw = np.asarray(ds_map["header/prim_names"])
    names = [
        (x.decode("utf-8", errors="replace") if isinstance(x, bytes) else str(x)).strip("\x00").strip().upper()
        for x in names_raw
    ]
    index = {name: i for i, name in enumerate(names)}
    required = ["RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3"]
    missing = [name for name in required if name not in index]
    if missing:
        return {"type": "explicit_datasets", "primitiveRejected": f"missing primitives: {missing}"}

    n1, n2, n3, _ = prims.shape
    startx1 = _h5_float(h5, "header/geom/startx1", _h5_float(h5, "header/startx1", 0.0))
    startx2 = _h5_float(h5, "header/geom/startx2", _h5_float(h5, "header/startx2", 0.0))
    startx3 = _h5_float(h5, "header/geom/startx3", _h5_float(h5, "header/startx3", 0.0))
    dx1 = _h5_float(h5, "header/geom/dx1", _h5_float(h5, "header/dx1", 1.0 / max(n1, 1)))
    dx2 = _h5_float(h5, "header/geom/dx2", _h5_float(h5, "header/dx2", 1.0 / max(n2, 1)))
    dx3 = _h5_float(h5, "header/geom/dx3", _h5_float(h5, "header/dx3", 2.0 * np.pi / max(n3, 1)))
    x1 = startx1 + (np.arange(n1, dtype=np.float64) + 0.5) * dx1
    x2 = startx2 + (np.arange(n2, dtype=np.float64) + 0.5) * dx2
    x3 = startx3 + (np.arange(n3, dtype=np.float64) + 0.5) * dx3

    coordinates = str(source_contract["chart"]["value"]).upper()  # type: ignore[index]
    base_raw = _h5_value(h5, "header/base", None)
    if base_raw is None and coordinates in {"FMKS", "MKS"}:
        # KHARMA/iharm MKS-family native charts are defined over spherical
        # ingoing Kerr-Schild.  Keep the inference explicit so the sidecar can
        # distinguish it from an HDF5-declared base chart.
        base_coordinates = "SPHERICAL_KS"
        base_coordinate_source = "KHARMA/IHARM FMKS/MKS format contract"
        base_coordinate_explicit = False
    else:
        base_coordinates = _canonical_base_metric(base_raw)
        base_coordinate_source = "hdf5:header/base" if base_raw is not None else "missing"
        base_coordinate_explicit = base_raw is not None
    r = np.exp(x1)
    if "FMKS" in coordinates:
        # FMKS is explicitly radius dependent.  Preserve theta(x1,x2) instead
        # of collapsing the chart to the median-x1 row.
        theta = _fmks_theta_from_native_x2(h5, x1[:, None], x2[None, :])
    else:
        hslope = _h5_float(h5, "header/hslope", 0.3)
        theta = np.pi * x2 + ((1.0 - hslope) * 0.5) * np.sin(2.0 * np.pi * x2)
        theta = np.clip(theta, 1.0e-6, np.pi - 1.0e-6)
    phi = np.mod(x3, 2.0 * np.pi)

    ds_map.setdefault("r", r)
    ds_map.setdefault("x1v", r)
    ds_map.setdefault("theta", theta)
    ds_map.setdefault("x2v", theta)
    ds_map.setdefault("phi", phi)
    ds_map.setdefault("x3v", phi)
    if not lazy:
        ds_map.setdefault("rho", prims[:, :, :, index["RHO"]])
        ds_map.setdefault("uu", prims[:, :, :, index["UU"]])
        ds_map.setdefault("vx1", prims[:, :, :, index["U1"]])
        ds_map.setdefault("vx2", prims[:, :, :, index["U2"]])
        ds_map.setdefault("vx3", prims[:, :, :, index["U3"]])
        ds_map.setdefault("B1", prims[:, :, :, index["B1"]])
        ds_map.setdefault("B2", prims[:, :, :, index["B2"]])
        ds_map.setdefault("B3", prims[:, :, :, index["B3"]])

    return {
        "type": "primitive_prims",
        "layout": "KHARMA/IHARM prims[n1,n2,n3,nprim]",
        "codeVersion": str(_h5_value(h5, "header/version", "unknown")),
        "coordinates": coordinates,
        "baseCoordinates": base_coordinates,
        "baseCoordinateSource": base_coordinate_source,
        "baseCoordinateExplicit": bool(base_coordinate_explicit),
        "azimuthCoordinate": (
            "spherical ingoing Kerr-Schild phi_KS=x3"
            if base_coordinates == "SPHERICAL_KS"
            else "unresolved/non-spherical-KS"
        ),
        "primitiveNames": names,
        "velocityInterpretation": (
            "diagnostic only: U1/U2/U3 are native-coordinate primitive components; "
            "the current proxy does not apply the complete chart Jacobian and orthonormal tetrad"
        ),
        "magneticInterpretation": (
            "diagnostic only: B1/B2/B3 remain native-coordinate components; "
            "no complete chart Jacobian or orthonormal tetrad is applied"
        ),
        "vectorTransformScientific": False,
        "coordinateMapping": (
            "r=exp(x1) in M; theta=MKS/FMKS native map; "
            "x3=phi_KS for spherical-KS base"
        ),
        "thetaCoordinateShape": [int(v) for v in np.asarray(theta).shape],
        "shape": [int(n1), int(n2), int(n3)],
        "spin": float(source_contract["spin"]["value"]),  # type: ignore[index]
    }


def _extract_rphi_plane(
    arr: np.ndarray,
    nr: int,
    nphi: int,
    theta_index: int,
    theta_average: bool,
    name: str,
) -> np.ndarray:
    x = np.asarray(arr, dtype=np.float64).squeeze()
    if x.ndim == 1 and x.size == nr * nphi:
        x = x.reshape(nr, nphi)
    if x.ndim < 2:
        raise ValueError(f"{name} must be >=2D or flattened nr*nphi; got shape={x.shape}")

    r_axes = [i for i, s in enumerate(x.shape) if s == nr]
    p_axes = [i for i, s in enumerate(x.shape) if s == nphi]
    if not r_axes or not p_axes:
        raise ValueError(f"{name}: cannot find r/phi axes for nr={nr}, nphi={nphi}, shape={x.shape}")

    pair: Optional[Tuple[int, int]] = None
    for ra in r_axes:
        for pa in p_axes:
            if ra != pa:
                pair = (ra, pa)
                break
        if pair is not None:
            break
    if pair is None:
        raise ValueError(f"{name}: ambiguous axis mapping for shape={x.shape}")

    r_axis, p_axis = pair
    x = np.moveaxis(x, [r_axis, p_axis], [0, 1])

    if x.ndim > 2:
        if theta_average:
            x = np.nanmean(x, axis=tuple(range(2, x.ndim)))
        else:
            slicer: List[object] = [slice(None), slice(None)]
            for ax in range(2, x.ndim):
                n = x.shape[ax]
                idx = theta_index if theta_index >= 0 else (n // 2)
                idx = max(0, min(n - 1, idx))
                slicer.append(idx)
            x = x[tuple(slicer)]

    if x.shape == (nr, nphi):
        return x
    if x.shape == (nphi, nr):
        return x.T
    raise ValueError(f"{name}: expected {(nr, nphi)} after reduction; got {x.shape}")


def _extract_rtheta_phi_cube(
    arr: np.ndarray,
    nr: int,
    nth: int,
    nphi: int,
    theta_index: int,
    theta_average: bool,
    name: str,
) -> np.ndarray:
    x = np.asarray(arr, dtype=np.float64).squeeze()
    if x.ndim == 1 and x.size == nr * nth * nphi:
        x = x.reshape(nr, nth, nphi)
    if x.ndim < 3:
        raise ValueError(f"{name} must be >=3D or flattened nr*nth*nphi; got shape={x.shape}")

    r_axes = [i for i, s in enumerate(x.shape) if s == nr]
    t_axes = [i for i, s in enumerate(x.shape) if s == nth]
    p_axes = [i for i, s in enumerate(x.shape) if s == nphi]
    if not r_axes or not t_axes or not p_axes:
        raise ValueError(
            f"{name}: cannot find r/theta/phi axes for "
            f"nr={nr}, nth={nth}, nphi={nphi}, shape={x.shape}"
        )

    triple: Optional[Tuple[int, int, int]] = None
    for ra in r_axes:
        for ta in t_axes:
            if ta == ra:
                continue
            for pa in p_axes:
                if pa != ra and pa != ta:
                    triple = (ra, ta, pa)
                    break
            if triple is not None:
                break
        if triple is not None:
            break
    if triple is None:
        raise ValueError(f"{name}: ambiguous axis mapping for shape={x.shape}")

    r_axis, t_axis, p_axis = triple
    x = np.moveaxis(x, [r_axis, t_axis, p_axis], [0, 1, 2])

    if x.ndim > 3:
        if theta_average:
            x = np.nanmean(x, axis=tuple(range(3, x.ndim)))
        else:
            slicer: List[object] = [slice(None), slice(None), slice(None)]
            for ax in range(3, x.ndim):
                n = x.shape[ax]
                idx = theta_index if theta_index >= 0 else (n // 2)
                idx = max(0, min(n - 1, idx))
                slicer.append(idx)
            x = x[tuple(slicer)]

    if x.shape == (nr, nth, nphi):
        return x
    raise ValueError(f"{name}: expected {(nr, nth, nphi)} after reduction; got {x.shape}")


def _load_optional_plane(
    ds_map: Dict[str, object],
    explicit: str,
    candidates: Iterable[str],
    nr: int,
    nphi: int,
    theta_index: int,
    theta_average: bool,
    label: str,
) -> Tuple[Optional[str], Optional[np.ndarray]]:
    key = _resolve_optional_key(ds_map, explicit, candidates)
    if key is None:
        return None, None
    arr = _extract_rphi_plane(np.asarray(ds_map[key]), nr, nphi, theta_index, theta_average, label)
    return key, arr


def _load_optional_cube(
    ds_map: Dict[str, object],
    explicit: str,
    candidates: Iterable[str],
    nr: int,
    nth: int,
    nphi: int,
    theta_index: int,
    theta_average: bool,
    label: str,
) -> Tuple[Optional[str], Optional[np.ndarray]]:
    key = _resolve_optional_key(ds_map, explicit, candidates)
    if key is None:
        return None, None
    arr = _extract_rtheta_phi_cube(
        np.asarray(ds_map[key]),
        nr,
        nth,
        nphi,
        theta_index,
        theta_average,
        label,
    )
    return key, arr


def _key_basename(key: Optional[str]) -> str:
    if not key:
        return ""
    return key.rsplit("/", 1)[-1].lower()


def _thetae_from_energy_density(u: np.ndarray, rho: np.ndarray, scale: float) -> np.ndarray:
    # GRMHD snapshots usually store internal energy/pressure as a density-like code-unit
    # quantity. A dimensionless temperature proxy should therefore be proportional to u/rho,
    # not u alone. A future electron model can replace this prescription.
    return scale * np.maximum(u, 1e-30) / np.maximum(rho, 1e-30)


def _electron_model_name(requested: str, has_b: bool) -> str:
    name = requested.lower()
    if name == "auto":
        return "r-beta" if has_b else "single-temp"
    return name


def _thetae_from_rbeta_prescription(
    u: np.ndarray,
    rho: np.ndarray,
    br: np.ndarray,
    bphi: np.ndarray,
    bz: np.ndarray,
    scale: float,
    gamma_ad: float,
    r_low: float,
    r_high: float,
) -> tuple[np.ndarray, Dict[str, float]]:
    """Derive an electron-temperature proxy using the common R_low/R_high model.

    The GRMHD primitive dump used here does not provide a fully covariant b^mu or
    electron entropy. This remains a code-unit bridge, but it is materially better
    than treating the total gas temperature u/rho as the electron temperature
    everywhere: high-beta disk material becomes ion-hot/electron-cool, while
    magnetized low-beta regions keep hotter electrons and preserve coronal
    structure for optically thin emission diagnostics.
    """
    gas_theta = _thetae_from_energy_density(u, rho, scale)
    p_gas = np.maximum((gamma_ad - 1.0) * np.asarray(u, dtype=np.float64), 0.0)
    b2 = (
        np.asarray(br, dtype=np.float64) * np.asarray(br, dtype=np.float64)
        + np.asarray(bphi, dtype=np.float64) * np.asarray(bphi, dtype=np.float64)
        + np.asarray(bz, dtype=np.float64) * np.asarray(bz, dtype=np.float64)
    )
    p_mag = np.maximum(0.5 * b2, 1e-300)
    plasma_beta = p_gas / p_mag
    beta2 = plasma_beta * plasma_beta
    ti_over_te = (r_low + r_high * beta2) / np.maximum(1.0 + beta2, 1e-300)
    thetae = gas_theta / np.maximum(ti_over_te, 1e-12)
    thetae = np.maximum(thetae, 1e-12)
    stats = {
        "gasThetaMedian": float(np.nanpercentile(gas_theta, 50.0)),
        "gasThetaP95": float(np.nanpercentile(gas_theta, 95.0)),
        "thetaeMedian": float(np.nanpercentile(thetae, 50.0)),
        "thetaeP95": float(np.nanpercentile(thetae, 95.0)),
        "plasmaBetaMedian": float(np.nanpercentile(plasma_beta, 50.0)),
        "plasmaBetaP95": float(np.nanpercentile(plasma_beta, 95.0)),
        "tiOverTeMedian": float(np.nanpercentile(ti_over_te, 50.0)),
        "tiOverTeP95": float(np.nanpercentile(ti_over_te, 95.0)),
    }
    return thetae, stats


def _thetae_from_eht_rbeta_v1(
    u: np.ndarray,
    rho: np.ndarray,
    br_comoving: np.ndarray,
    bphi_comoving: np.ndarray,
    bz_comoving: np.ndarray,
    gamma_fluid: float,
    r_low: float,
    r_high: float,
    beta_critical: float = EHT_RBETA_BETA_CRIT,
) -> tuple[np.ndarray, Dict[str, object]]:
    """Pinned IPOLE/Blacklight EHT R-beta closure in binary64.

    The magnetic components must be the builder's fluid-comoving orthonormal
    vector.  Its Euclidean norm is therefore exactly the imported invariant
    sqrt(b_mu b^mu).  This scientific lane deliberately applies no floors,
    ceilings, or invalid-cell repair.
    """
    arrays = {
        "rho": np.asarray(rho, dtype=np.float64),
        "u": np.asarray(u, dtype=np.float64),
        "b_comoving_R": np.asarray(br_comoving, dtype=np.float64),
        "b_comoving_phi": np.asarray(bphi_comoving, dtype=np.float64),
        "b_comoving_z": np.asarray(bz_comoving, dtype=np.float64),
    }
    shape = arrays["rho"].shape
    if any(value.shape != shape for value in arrays.values()):
        raise ValueError(f"{EHT_RBETA_MODEL} inputs must share one grid shape")
    for label, value in arrays.items():
        if not np.all(np.isfinite(value)):
            raise ValueError(f"{EHT_RBETA_MODEL} rejects non-finite {label}")
    if np.any(arrays["rho"] <= 0.0):
        raise ValueError(f"{EHT_RBETA_MODEL} rejects non-positive rho; no density floor is permitted")
    if np.any(arrays["u"] <= 0.0):
        raise ValueError(f"{EHT_RBETA_MODEL} rejects non-positive u; no internal-energy floor is permitted")
    for label, value in (
        ("gammaFluid", gamma_fluid),
        ("R_low", r_low),
        ("R_high", r_high),
        ("betaCritical", beta_critical),
    ):
        if not np.isfinite(value) or value <= 0.0:
            raise ValueError(f"{EHT_RBETA_MODEL} requires finite positive {label}")
    if not (1.0 < gamma_fluid <= 2.0):
        raise ValueError(f"{EHT_RBETA_MODEL} requires gammaFluid in (1,2]")

    # np.hypot avoids overflow in the norm for representable physical inputs;
    # squaring is then checked rather than saturated or clamped.
    b_norm = np.hypot(np.hypot(arrays["b_comoving_R"], arrays["b_comoving_phi"]), arrays["b_comoving_z"])
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        b_squared = b_norm * b_norm
        p_gas = (gamma_fluid - 1.0) * arrays["u"]
        p_mag = 0.5 * b_squared
    if not np.all(np.isfinite(b_squared)) or not np.all(np.isfinite(p_gas)) or not np.all(np.isfinite(p_mag)):
        raise ValueError(f"{EHT_RBETA_MODEL} rejects non-finite pressure or magnetic invariant")
    if np.any(p_gas < 0.0) or np.any(p_mag < 0.0) or np.any((p_gas == 0.0) & (p_mag == 0.0)):
        raise ValueError(f"{EHT_RBETA_MODEL} rejects invalid p_gas/p_mag, including p_gas=p_mag=0")

    # Algebraically w=x/(1+x), x=(beta/betaCritical)^2, but evaluated
    # without forming beta^2.  This preserves both beta=0 and beta=infinity
    # limits while avoiding overflow at large pressure ratios.
    scaled_pmag = beta_critical * p_mag
    scale = np.maximum(p_gas, scaled_pmag)
    if not np.all(np.isfinite(scale)) or np.any(scale <= 0.0):
        raise ValueError(f"{EHT_RBETA_MODEL} pressure weight has an invalid normalization")
    p_scaled = p_gas / scale
    b_scaled = scaled_pmag / scale
    denominator = p_scaled * p_scaled + b_scaled * b_scaled
    weight = (p_scaled * p_scaled) / denominator
    r_ratio = r_low * (1.0 - weight) + r_high * weight

    gamma_e_minus_one = EHT_RBETA_GAMMA_E - 1.0
    gamma_i_minus_one = EHT_RBETA_GAMMA_I - 1.0
    mass_ratio = M_PROTON_G / M_ELECTRON_G
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        u_over_rho = arrays["u"] / arrays["rho"]
        thetae = (
            mass_ratio
            * gamma_e_minus_one
            * gamma_i_minus_one
            / (gamma_i_minus_one + gamma_e_minus_one * r_ratio)
            * u_over_rho
        )
    for label, value in (("weight", weight), ("R", r_ratio), ("u/rho", u_over_rho), ("Thetae", thetae)):
        if not np.all(np.isfinite(value)):
            raise ValueError(f"{EHT_RBETA_MODEL} produced non-finite {label}")
    if np.any(thetae <= 0.0):
        raise ValueError(f"{EHT_RBETA_MODEL} produced non-positive Thetae")

    beta = np.divide(
        p_gas,
        p_mag,
        out=np.full_like(p_gas, np.inf),
        where=p_mag > 0.0,
    )
    finite_beta = beta[np.isfinite(beta)]
    stats: Dict[str, object] = {
        "thetaeMinimum": float(np.min(thetae)),
        "thetaeMedian": float(np.percentile(thetae, 50.0)),
        "thetaeP95": float(np.percentile(thetae, 95.0)),
        "thetaeMaximum": float(np.max(thetae)),
        "thetaeBelowOneFraction": float(np.mean(thetae < 1.0)),
        "rRatioMinimum": float(np.min(r_ratio)),
        "rRatioMedian": float(np.percentile(r_ratio, 50.0)),
        "rRatioMaximum": float(np.max(r_ratio)),
        "betaFiniteFraction": float(finite_beta.size / beta.size),
        "betaFiniteMedian": float(np.percentile(finite_beta, 50.0)) if finite_beta.size else None,
        "weightMinimum": float(np.min(weight)),
        "weightMaximum": float(np.max(weight)),
    }
    return thetae, stats


def _eht_rbeta_prescription_metadata(
    gamma_metadata: Dict[str, object],
    r_low: float,
    r_high: float,
    inputs_explicit: bool,
    stats: Dict[str, object],
) -> Dict[str, object]:
    """Single frozen metadata spelling for the exact EHT R-beta closure."""
    return {
        "schema": EHT_RBETA_SCHEMA,
        "model": EHT_RBETA_MODEL,
        "version": 1,
        "type": "exact_eht_rbeta_electron_temperature",
        "requestedModel": EHT_RBETA_MODEL,
        "resolvedModel": EHT_RBETA_MODEL,
        "appliedModel": EHT_RBETA_MODEL,
        "inputsExplicit": bool(inputs_explicit),
        "compositionAssumption": "fully-ionized-hydrogen-X1-ne-equals-ni",
        "exactFormula": (
            "beta=(gammaFluid-1)*u/(0.5*b_mu_b^mu); "
            "x=(beta/betaCritical)^2; R=(Rlow+Rhigh*x)/(1+x); "
            "Thetae=(m_p/m_e)*(gammaElectron-1)*(gammaIon-1)/"
            "((gammaIon-1)+(gammaElectron-1)*R)*(u/rho)"
        ),
        "evaluationFormula": (
            "p=(gammaFluid-1)*u; pmag=0.5*b_mu_b^mu; b=betaCritical*pmag; "
            "s=max(p,b); w=(p/s)^2/((p/s)^2+(b/s)^2); R=Rlow*(1-w)+Rhigh*w"
        ),
        "betaConvention": "beta=p_gas/p_mag",
        "pressureDefinition": "p_gas=(gammaFluid-1)*u",
        "magneticPressureDefinition": "p_mag=0.5*b_mu_b^mu",
        "magneticInvariantSource": "b_mu_b^mu",
        "gammaFluid": float(gamma_metadata["gammaFluid"]),
        "gammaFluidSource": gamma_metadata["gammaFluidSource"],
        "gammaFluidDatasetPaths": gamma_metadata["gammaFluidDatasetPaths"],
        "gammaElectron": float(gamma_metadata["gammaElectron"]),
        "gammaElectronSource": gamma_metadata["gammaElectronSource"],
        "gammaElectronDatasetPaths": gamma_metadata["gammaElectronDatasetPaths"],
        "gammaIon": float(gamma_metadata["gammaIon"]),
        "gammaIonSource": gamma_metadata["gammaIonSource"],
        "gammaIonDatasetPaths": gamma_metadata["gammaIonDatasetPaths"],
        "betaCritical": EHT_RBETA_BETA_CRIT,
        "protonMassG": M_PROTON_G,
        "electronMassG": M_ELECTRON_G,
        "protonToElectronMassRatio": M_PROTON_G / M_ELECTRON_G,
        "rLow": float(r_low),
        "rHigh": float(r_high),
        "uToThetae": None,
        "floorsApplied": False,
        "ceilingsApplied": False,
        "invalidCellPolicy": "fail-closed",
        "exactPrimitiveVectors": True,
        "sourceFieldsFaithful": True,
        "referencePins": EHT_RBETA_REFERENCE_PINS,
        "stats": stats,
    }


def _validate_eht_rbeta_resampling(
    rho_resampled: np.ndarray,
    thetae_resampled: np.ndarray,
) -> Dict[str, object]:
    """Prove that exact-lane interpolation needed no boundary/value floor."""
    rho = np.asarray(rho_resampled, dtype=np.float64)
    thetae = np.asarray(thetae_resampled, dtype=np.float64)
    if rho.shape != thetae.shape:
        raise ValueError(f"{EHT_RBETA_MODEL} resampled rho/Thetae shapes disagree")
    invalid_rho = ~np.isfinite(rho) | (rho <= 0.0)
    invalid_thetae = ~np.isfinite(thetae) | (thetae <= 0.0)
    if np.any(invalid_rho) or np.any(invalid_thetae):
        raise ValueError(
            f"{EHT_RBETA_MODEL} resampling left the imported domain or produced invalid cells; "
            f"rhoInvalid={int(np.count_nonzero(invalid_rho))}, "
            f"thetaeInvalid={int(np.count_nonzero(invalid_thetae))}. "
            "Scientific closure volumes forbid boundary floors."
        )
    return {
        "schema": "ehtRBetaResamplingValidationV1",
        "policy": "finite-positive-fail-closed-no-floor",
        "rhoInvalidCellCount": 0,
        "thetaeInvalidCellCount": 0,
        "rhoFloorApplied": False,
        "thetaeFloorApplied": False,
        "targetDomainContainedInSource": True,
        "minimumRho": float(np.min(rho)),
        "minimumThetae": float(np.min(thetae)),
    }


def _velocity_mode_for_key(key: Optional[str], requested: str) -> str:
    if requested != "auto":
        return requested
    base = _key_basename(key)
    if base in {"u1", "u2", "u3", "ur", "uth", "uphi"}:
        return "four-velocity"
    return "beta"


def _velocity_to_beta(
    v: Optional[np.ndarray],
    u0: Optional[np.ndarray],
    key: Optional[str],
    requested_mode: str,
    label: str,
) -> Tuple[np.ndarray, str]:
    if v is None:
        raise ValueError(f"{label} velocity array is missing")
    mode = _velocity_mode_for_key(key, requested_mode)
    out = np.asarray(v, dtype=np.float64)
    if mode == "four-velocity":
        if u0 is None:
            raise ValueError(
                f"{label} uses a four-velocity-like key '{key}', but u0/u^t is missing. "
                "Provide --u0-key or use --disk-grmhd-velocity-mode beta only for already-normalized 3-velocities."
            )
        out = out / np.maximum(np.asarray(u0, dtype=np.float64), 1e-30)
    return np.clip(out, -0.999, 0.999), mode


def _primitive_ks_u_to_cylindrical_beta(
    u1: np.ndarray,
    u2: np.ndarray,
    u3: np.ndarray,
    r: np.ndarray,
    theta: np.ndarray,
    spin: float,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Diagnostic KHARMA/IHARM primitive U1..U3 -> cylindrical beta proxies.

    This intentionally remains outside the scientific path.  U1/U2/U3 are
    native chart components, but this helper has neither the complete
    FMKS/MMKS-to-KS Jacobian nor an orthonormal fluid tetrad.  It only provides
    a bounded visualization proxy and metadata must disclose that limitation.
    """
    ur = np.asarray(u1, dtype=np.float64)
    uth = np.asarray(u2, dtype=np.float64)
    uph = np.asarray(u3, dtype=np.float64)
    rr = np.asarray(r, dtype=np.float64)[:, None, None]
    theta_arr = np.asarray(theta, dtype=np.float64)
    if theta_arr.ndim == 1:
        th = theta_arr[None, :, None]
    elif theta_arr.ndim == 2 and theta_arr.shape[0] == rr.shape[0]:
        th = theta_arr[:, :, None]
    else:
        raise ValueError(
            f"theta must have shape (nth,) or (nr,nth); got {theta_arr.shape} for nr={rr.shape[0]}"
        )
    a = float(np.clip(spin, -0.999, 0.999))

    sin_th = np.sin(th)
    cos_th = np.cos(th)
    sin2 = np.maximum(sin_th * sin_th, 1e-12)
    sigma = np.maximum(rr * rr + a * a * cos_th * cos_th, 1e-12)
    two_r_over_sigma = 2.0 * rr / sigma

    g_tt = -(1.0 - two_r_over_sigma)
    g_tr = two_r_over_sigma
    g_tphi = -2.0 * a * rr * sin2 / sigma
    g_rr = 1.0 + two_r_over_sigma
    g_rphi = -a * sin2 * (1.0 + two_r_over_sigma)
    g_thth = sigma
    g_phiphi = sin2 * (sigma + a * a * sin2 * (1.0 + two_r_over_sigma))

    b = 2.0 * (g_tr * ur + g_tphi * uph)
    c = (
        g_rr * ur * ur
        + g_thth * uth * uth
        + g_phiphi * uph * uph
        + 2.0 * g_rphi * ur * uph
        + 1.0
    )
    disc = np.maximum(b * b - 4.0 * g_tt * c, 1e-30)
    denom = 2.0 * g_tt
    denom = np.where(np.abs(denom) > 1e-30, denom, -1e-30)
    ut = (-b - np.sqrt(disc)) / denom
    ut = np.where(np.isfinite(ut) & (ut > 1e-12), ut, 1.0)

    drdt = ur / ut
    dthdt = uth / ut
    dphidt = uph / ut

    v_r_cyl = sin_th * drdt + rr * cos_th * dthdt
    v_z_cyl = cos_th * drdt - rr * sin_th * dthdt
    v_phi = rr * sin_th * dphidt

    beta2 = v_r_cyl * v_r_cyl + v_phi * v_phi + v_z_cyl * v_z_cyl
    scale = np.ones_like(beta2)
    mask = beta2 > (0.999 * 0.999)
    scale[mask] = 0.999 / np.sqrt(np.maximum(beta2[mask], 1e-30))
    return (
        np.clip(v_r_cyl * scale, -0.999, 0.999),
        np.clip(v_phi * scale, -0.999, 0.999),
        np.clip(v_z_cyl * scale, -0.999, 0.999),
    )


def _json_attr_value(value: object) -> object:
    arr = np.asarray(value)
    if arr.shape == ():
        item = arr.item()
        if isinstance(item, bytes):
            return item.decode("utf-8", errors="replace")
        if isinstance(item, np.generic):
            return item.item()
        return item
    return arr.tolist() if arr.size <= 16 else str(value)


def _finite_stats(x: np.ndarray) -> Dict[str, float]:
    arr = np.asarray(x, dtype=np.float64)
    arr = arr[np.isfinite(arr)]
    if arr.size == 0:
        return {"min": 0.0, "p01": 0.0, "median": 0.0, "p99": 0.0, "max": 0.0}
    return {
        "min": float(np.min(arr)),
        "p01": float(np.percentile(arr, 1.0)),
        "median": float(np.median(arr)),
        "p99": float(np.percentile(arr, 99.0)),
        "max": float(np.max(arr)),
    }


def _emissive_auto_r_max(
    r_norm_src: np.ndarray,
    rho: np.ndarray,
    thetae: np.ndarray,
    bmag: np.ndarray,
    source_format: Dict[str, object],
) -> Tuple[float, Dict[str, object]]:
    """Choose a useful default outer radius for wide primitive GRMHD dumps.

    Public KHARMA/IHARM dumps often extend to r~10^3 while the visible emitting
    structure is concentrated in the inner tens of rg. Even with radial warping,
    keeping the full simulation domain wastes most volume texels on faint outer
    flow. This crop only applies when the user did not pass --r-max.
    """
    r = np.asarray(r_norm_src, dtype=np.float64)
    src_r_min = float(np.nanmin(r))
    src_r_max = float(np.nanmax(r))
    reason = {
        "mode": "full-source",
        "sourceRMax": src_r_max,
        "selectedRMax": src_r_max,
    }
    if source_format.get("type") != "primitive_prims" or src_r_max <= 200.0:
        return src_r_max, reason

    # Thermal proxy is intentionally broader than synchrotron-like B-weighted
    # proxies, so the crop preserves lensed outer disk context while still
    # allocating most radial texels to the emitting inner flow.
    proxy = np.maximum(rho, 0.0) * np.maximum(thetae, 1e-12)
    if bmag.size == proxy.size:
        b_norm = bmag / max(float(np.nanpercentile(np.maximum(bmag, 0.0), 95.0)), 1e-30)
        proxy *= np.power(np.maximum(b_norm, 1e-6), 0.20)
    axes = tuple(range(1, proxy.ndim))
    prof = np.nanmean(np.maximum(proxy, 0.0), axis=axes)
    weight = np.maximum(prof, 0.0) * np.maximum(np.gradient(r), 1e-12)
    if not np.isfinite(weight).all() or float(np.sum(weight)) <= 0.0:
        selected = min(src_r_max, 96.0)
        reason.update({"mode": "primitive-default", "selectedRMax": selected})
        return selected, reason

    cdf = np.cumsum(weight) / max(float(np.sum(weight)), 1e-30)
    idx95 = int(np.searchsorted(cdf, 0.95, side="left"))
    idx98 = int(np.searchsorted(cdf, 0.98, side="left"))
    r95 = float(r[min(max(idx95, 0), r.size - 1)])
    r98 = float(r[min(max(idx98, 0), r.size - 1)])
    # Keep the crop tied to the measured emissive distribution. A hard 80rs
    # minimum preserves context, but it also lets faint, low-contrast outer
    # material dominate close-up visible renders as a broad pale slab. Use a
    # modest guard above r98 instead: enough room for lensed outer context, but
    # still mostly allocating samples to the radiating inner flow.
    selected = min(src_r_max, max(48.0, min(160.0, r98 * 1.08)))
    reason.update({
        "mode": "primitive-emissive-crop",
        "proxy": "mean(rho * thetae * normalized_B^0.20)",
        "r95": r95,
        "r98": r98,
        "selectedRMax": selected,
    })
    return selected, reason


def _warped_radial_grid(r_min: float, r_max: float, nr: int, r_warp: float) -> np.ndarray:
    """Renderer-matched radial grid for GRMHD volumes.

    r_warp < 1 allocates more texels to the inner flow. The Metal sampler maps
    physical radius back with ur_tex = ((r-r_min)/(r_max-r_min)) ** r_warp.
    """
    n = max(int(nr), 1)
    if n == 1:
        return np.array([0.5 * (float(r_min) + float(r_max))], dtype=np.float64)
    y = np.linspace(0.0, 1.0, n, dtype=np.float64)
    r01 = np.power(np.clip(y, 0.0, 1.0), 1.0 / max(float(r_warp), 1e-6))
    return float(r_min) + (float(r_max) - float(r_min)) * r01


def _phi_variation_stats(field: np.ndarray, phi_axis: int = 1) -> Dict[str, float]:
    """Relative phi contrast after import; near-zero means the source is effectively axisymmetric."""
    arr = np.asarray(field, dtype=np.float64)
    if arr.ndim < 2:
        return {"medianRelStd": 0.0, "p95RelStd": 0.0, "maxRelStd": 0.0, "profileRelStd": 0.0}
    arr = np.moveaxis(arr, phi_axis, -1)
    finite = np.isfinite(arr)
    safe = np.where(finite, arr, np.nan)
    mean_phi = np.nanmean(safe, axis=-1)
    std_phi = np.nanstd(safe, axis=-1)
    rel = std_phi / np.maximum(np.abs(mean_phi), 1e-30)
    rel = rel[np.isfinite(rel)]
    profile = np.nanmean(safe, axis=tuple(range(arr.ndim - 1)))
    profile_rel = float(np.nanstd(profile) / max(abs(np.nanmean(profile)), 1e-30)) if profile.size > 0 else 0.0
    if rel.size == 0:
        return {"medianRelStd": 0.0, "p95RelStd": 0.0, "maxRelStd": 0.0, "profileRelStd": profile_rel}
    return {
        "medianRelStd": float(np.percentile(rel, 50.0)),
        "p95RelStd": float(np.percentile(rel, 95.0)),
        "maxRelStd": float(np.max(rel)),
        "profileRelStd": profile_rel,
    }


def _phi_variation_band_stats(
    field: np.ndarray,
    r_values: np.ndarray,
    z_values: np.ndarray,
    phi_axis: int = 1,
    r_axis: int = 2,
    z_axis: int = 0,
) -> list[Dict[str, object]]:
    """Band-limited phi contrast after import for judging snapshot usefulness."""
    arr = np.asarray(field, dtype=np.float64)
    if arr.ndim != 3:
        return []
    arr = np.moveaxis(arr, (z_axis, phi_axis, r_axis), (0, 1, 2))
    safe = np.where(np.isfinite(arr), arr, np.nan)
    mean_phi = np.nanmean(safe, axis=1)
    std_phi = np.nanstd(safe, axis=1)
    rel = std_phi / np.maximum(np.abs(mean_phi), 1e-30)
    r = np.asarray(r_values, dtype=np.float64)
    z = np.asarray(z_values, dtype=np.float64)
    if r.size != rel.shape[1] or z.size != rel.shape[0]:
        return []

    r_bands = [(0.0, 0.25), (0.25, 0.50), (0.50, 0.75), (0.75, 1.0)]
    z_bands = [
        ("midplane", 0.00, 0.20),
        ("body", 0.20, 0.65),
        ("all_z", 0.00, 1.00),
    ]
    r_min = float(np.nanmin(r)) if r.size else 0.0
    r_max = float(np.nanmax(r)) if r.size else 1.0
    z_abs = np.abs(z)
    z_max = max(float(np.nanmax(z_abs)) if z_abs.size else 1.0, 1e-30)
    out: list[Dict[str, object]] = []
    for r0, r1 in r_bands:
        lo = r_min + (r_max - r_min) * r0
        hi = r_min + (r_max - r_min) * r1
        r_mask = (r >= lo) & (r <= hi)
        for label, z0, z1 in z_bands:
            z_mask = (z_abs / z_max >= z0) & (z_abs / z_max <= z1)
            vals = rel[np.ix_(z_mask, r_mask)]
            vals = vals[np.isfinite(vals)]
            if vals.size == 0:
                continue
            out.append(
                {
                    "rFrac": [float(r0), float(r1)],
                    "rRange": [float(lo), float(hi)],
                    "zBand": label,
                    "medianRelStd": float(np.percentile(vals, 50.0)),
                    "p95RelStd": float(np.percentile(vals, 95.0)),
                    "maxRelStd": float(np.max(vals)),
                    "cells": int(vals.size),
                }
            )
    return out


def _snapshot_suitability(phi_variation: Dict[str, Dict[str, float]], synthetic_b: bool, native_3d: bool) -> Dict[str, object]:
    """Conservative data-quality flags for visible GRMHD rendering."""
    rho_p95 = float(phi_variation.get("rho", {}).get("p95RelStd", 0.0))
    thetae_p95 = float(phi_variation.get("thetae", {}).get("p95RelStd", 0.0))
    beta_p95 = float(phi_variation.get("betaMagnitude", {}).get("p95RelStd", 0.0))
    b_p95 = float(phi_variation.get("bMagnitude", {}).get("p95RelStd", 0.0))
    flow_score = max(rho_p95, thetae_p95)
    dynamics_score = max(beta_p95, b_p95)
    warnings: list[str] = []
    if flow_score < 0.02:
        warnings.append("rho/thetae phi contrast is weak; visible turbulent structure will be intrinsically limited")
    if dynamics_score < 0.01:
        warnings.append("B/velocity phi contrast is weak; Doppler/synchrotron flow texture will look axisymmetric")
    if synthetic_b:
        warnings.append("magnetic field is synthetic; synchrotron and magnetization diagnostics are not predictive")
    if not native_3d:
        warnings.append("source was mapped through a 2D vertical fallback; vertical flow structure is inferred")
    if flow_score >= 0.08 and dynamics_score >= 0.03 and native_3d and not synthetic_b:
        rating = "good"
    elif flow_score >= 0.02 or dynamics_score >= 0.01:
        rating = "limited"
    else:
        rating = "poor"
    return {
        "rating": rating,
        "flowPhiP95": flow_score,
        "dynamicsPhiP95": dynamics_score,
        "warnings": warnings,
    }


def _amplify_phi_deviation_positive(
    field: np.ndarray,
    factor: float,
    phi_axis: int,
    floor: float,
    max_ratio: float,
    smooth_strength: float = 0.0,
    smooth_passes: int = 1,
    rz_smooth_strength: float = 0.0,
    rz_smooth_passes: int = 1,
) -> np.ndarray:
    """Amplify existing azimuthal deviations while preserving each cell's phi mean.

    The source snapshots used for the visible-flow path often have weak azimuthal
    contrast.  A hard-clipped linear boost makes high-contrast cells turn into
    flat plateaus that render as patchwork.  This keeps the old linear response
    for small deviations, but uses a smooth limiter before re-normalizing the
    phi-ring mean.
    """
    if abs(factor - 1.0) < 1e-12 and smooth_strength <= 0.0 and rz_smooth_strength <= 0.0:
        return np.asarray(field, dtype=np.float64)
    arr = np.moveaxis(np.asarray(field, dtype=np.float64), phi_axis, -1)
    floor_safe = max(float(floor), 1e-300)
    mean = np.nanmean(arr, axis=-1, keepdims=True)
    mean = np.maximum(mean, floor_safe)
    ratio = np.maximum(arr, floor_safe) / mean
    min_ratio = np.clip(floor_safe / mean, 1e-300, 1.0)
    pos_limit = max(float(max_ratio) - 1.0, 1e-12)
    neg_limit = np.maximum(1.0 - min_ratio, 1e-12)

    if abs(factor - 1.0) < 1e-12:
        ratio_amp = ratio
    else:
        delta = factor * (ratio - 1.0)
        ratio_amp = np.where(
            delta >= 0.0,
            1.0 + pos_limit * np.tanh(delta / pos_limit),
            1.0 - neg_limit * np.tanh((-delta) / neg_limit),
        )
    if smooth_strength > 0.0 and smooth_passes > 0:
        ratio_amp = 1.0 + _smooth_periodic_phi_residual(
            ratio_amp - 1.0,
            smooth_strength,
            smooth_passes,
        )
    if rz_smooth_strength > 0.0 and rz_smooth_passes > 0:
        ratio_amp = 1.0 + _smooth_nonperiodic_residual_axes(
            ratio_amp - 1.0,
            rz_smooth_strength,
            rz_smooth_passes,
            tuple(range(max(ratio_amp.ndim - 1, 0))),
        )
    # Preserve the original phi-ring average after the non-linear soft limit.
    ratio_mean = np.nanmean(ratio_amp, axis=-1, keepdims=True)
    ratio_amp = ratio_amp / np.maximum(ratio_mean, 1e-300)
    ratio_amp = np.clip(ratio_amp, min_ratio, max_ratio)
    out = mean * ratio_amp
    return np.moveaxis(np.maximum(out, floor_safe), -1, phi_axis)


def _amplify_phi_deviation_linear(
    field: np.ndarray,
    factor: float,
    phi_axis: int,
    limit: Optional[float] = None,
    smooth_strength: float = 0.0,
    smooth_passes: int = 1,
    rz_smooth_strength: float = 0.0,
    rz_smooth_passes: int = 1,
) -> np.ndarray:
    """Amplify existing signed azimuthal deviations around the phi mean."""
    if abs(factor - 1.0) < 1e-12 and smooth_strength <= 0.0 and rz_smooth_strength <= 0.0:
        return np.asarray(field, dtype=np.float64)
    arr = np.moveaxis(np.asarray(field, dtype=np.float64), phi_axis, -1)
    mean = np.nanmean(arr, axis=-1, keepdims=True)
    residual = arr - mean
    if smooth_strength > 0.0 and smooth_passes > 0:
        residual = _smooth_periodic_phi_residual(residual, smooth_strength, smooth_passes)
    if rz_smooth_strength > 0.0 and rz_smooth_passes > 0:
        residual = _smooth_nonperiodic_residual_axes(
            residual,
            rz_smooth_strength,
            rz_smooth_passes,
            tuple(range(max(residual.ndim - 1, 0))),
        )
    out = mean + factor * residual
    if limit is not None:
        out = np.clip(out, -limit, limit)
    return np.moveaxis(out, -1, phi_axis)


def _smooth_periodic_phi_residual(residual: np.ndarray, strength: float, passes: int) -> np.ndarray:
    """Band-limit phi residuals without changing each r-z phi-ring mean.

    This is a preprocessing-only diagnostic for coarse evolved snapshots: the
    zero-mean azimuthal residual is low-passed with periodic boundaries, then
    blended back.  It reduces cell-scale striping that gravitational lensing
    repeats into rings while preserving the large-scale GRMHD contrast.
    """
    strength = float(np.clip(strength, 0.0, 1.0))
    passes = max(int(passes), 0)
    if strength <= 0.0 or passes <= 0:
        return residual
    smoothed = np.asarray(residual, dtype=np.float64)
    for _ in range(passes):
        smoothed = (
            0.25 * np.roll(smoothed, 1, axis=-1)
            + 0.5 * smoothed
            + 0.25 * np.roll(smoothed, -1, axis=-1)
        )
    return residual * (1.0 - strength) + smoothed * strength


def _smooth_nonperiodic_residual_axes(
    residual: np.ndarray,
    strength: float,
    passes: int,
    axes: Tuple[int, ...],
) -> np.ndarray:
    """Band-limit non-periodic r/z residuals while preserving phi-ring means."""
    strength = float(np.clip(strength, 0.0, 1.0))
    passes = max(int(passes), 0)
    if strength <= 0.0 or passes <= 0 or not axes:
        return residual
    smoothed = np.asarray(residual, dtype=np.float64)
    for _ in range(passes):
        for axis in axes:
            if smoothed.shape[axis] <= 1:
                continue
            pad = [(0, 0)] * smoothed.ndim
            pad[axis] = (1, 1)
            padded = np.pad(smoothed, pad, mode="edge")
            center = [slice(None)] * smoothed.ndim
            prev = [slice(None)] * smoothed.ndim
            next_ = [slice(None)] * smoothed.ndim
            center[axis] = slice(1, -1)
            prev[axis] = slice(0, -2)
            next_[axis] = slice(2, None)
            smoothed = (
                0.25 * padded[tuple(prev)]
                + 0.5 * padded[tuple(center)]
                + 0.25 * padded[tuple(next_)]
            )
    return residual * (1.0 - strength) + smoothed * strength


def _resample_periodic_phi_2d(field: np.ndarray, out_nphi: int) -> np.ndarray:
    src_nphi = field.shape[1]
    if src_nphi == out_nphi:
        return field.copy()
    x_out = np.linspace(0.0, float(src_nphi), out_nphi, endpoint=False, dtype=np.float64)
    x0 = np.floor(x_out).astype(np.int64) % src_nphi
    x1 = (x0 + 1) % src_nphi
    t = x_out - np.floor(x_out)
    return field[:, x0] * (1.0 - t)[None, :] + field[:, x1] * t[None, :]


def _resample_rphi(field: np.ndarray, r_src: np.ndarray, r_dst: np.ndarray, out_nphi: int) -> np.ndarray:
    phi_resampled = _resample_periodic_phi_2d(field, out_nphi)
    if np.array_equal(r_src, r_dst):
        return phi_resampled
    out = np.empty((r_dst.size, out_nphi), dtype=np.float64)
    for j in range(out_nphi):
        out[:, j] = np.interp(
            r_dst,
            r_src,
            phi_resampled[:, j],
            left=phi_resampled[0, j],
            right=phi_resampled[-1, j],
        )
    return out


def _resample_periodic_phi_3d(cube: np.ndarray, out_nphi: int) -> np.ndarray:
    src_nphi = cube.shape[2]
    if src_nphi == out_nphi:
        return cube.copy()
    x_out = np.linspace(0.0, float(src_nphi), out_nphi, endpoint=False, dtype=np.float64)
    x0 = np.floor(x_out).astype(np.int64) % src_nphi
    x1 = (x0 + 1) % src_nphi
    t = x_out - np.floor(x_out)
    return cube[:, :, x0] * (1.0 - t)[None, None, :] + cube[:, :, x1] * t[None, None, :]


def _sample_cube_to_rphiz(
    cube: np.ndarray,
    r_src: np.ndarray,
    theta_src: np.ndarray,
    r_dst: np.ndarray,
    z_dst: np.ndarray,
    out_nphi: int,
    *,
    ks_to_bl_spin: Optional[float] = None,
    target_radius_to_m: Optional[float] = None,
    source_phi_startx3: Optional[float] = None,
    source_phi_dx3: Optional[float] = None,
) -> np.ndarray:
    """Sample a spherical-chart cube on the renderer's cylindrical (R,phi,z) grid.

    The target texture's radial coordinate is cylindrical R, not spherical r.
    Every target cell therefore queries

        r_sph = sqrt(R^2 + z^2), theta = atan2(R, z).

    ``theta_src`` may be either theta(x2) or the radius-dependent
    theta(r,x2) supplied by FMKS.  The latter is interpolated at the query
    spherical radius before finding the native x2 bracket.  When
    ``ks_to_bl_spin`` is supplied, the input x3 axis is spherical ingoing
    Kerr-Schild phi while the output texture axis is Boyer-Lindquist phi.  In
    that case every query row reads the periodic source cell-center field at
    ``phi_KS=phi_BL+G(r_M)`` after the common r/theta interpolation.  For an
    admitted mapped spherical-KS input, output resampling and the coordinate
    shift are one periodic-linear query on the original source-x3 grid; the
    source is never first reduced to ``out_nphi``.  When native startx3/dx3
    metadata is supplied, the absolute HARM cell-center origin is included;
    omitting it preserves the historical generic/non-KS node-grid behavior.
    """
    r_arr = np.asarray(r_src, dtype=np.float64)
    t_arr = np.asarray(theta_src, dtype=np.float64)
    f = np.asarray(cube, dtype=np.float64)

    if r_arr[0] > r_arr[-1]:
        r_arr = r_arr[::-1]
        f = f[::-1, :, :]
        if t_arr.ndim == 2:
            t_arr = t_arr[::-1, :]
    if np.any(np.diff(r_arr) <= 0.0):
        raise ValueError("source radius coordinate must be strictly monotonic")

    if t_arr.ndim == 1:
        if t_arr.size != f.shape[1]:
            raise ValueError(
                f"theta size {t_arr.size} does not match cube theta axis {f.shape[1]}"
            )
        theta_map = np.broadcast_to(t_arr[None, :], (r_arr.size, t_arr.size))
    elif t_arr.ndim == 2:
        if t_arr.shape != (r_arr.size, f.shape[1]):
            raise ValueError(
                f"theta(r,x2) shape must be {(r_arr.size, f.shape[1])}; got {t_arr.shape}"
            )
        theta_map = t_arr
    else:
        raise ValueError(f"theta coordinate must be 1D or 2D; got {t_arr.shape}")

    orientation = float(np.nanmedian(theta_map[:, -1] - theta_map[:, 0]))
    if orientation < 0.0:
        theta_map = theta_map[:, ::-1]
        f = f[:, ::-1, :]
    if np.any(np.diff(theta_map, axis=1) <= 0.0):
        raise ValueError("source theta(r,x2) mapping must be strictly monotonic in x2")

    # Generic inputs retain the historical resample-before-spatial-interpolate
    # path.  Every admitted spherical-KS input, including the exact G=0
    # Schwarzschild identity, keeps its original source-x3 samples until the
    # single combined output-grid + G(r) query below.
    direct_source_phi_query = ks_to_bl_spin is not None
    if not direct_source_phi_query:
        f = _resample_periodic_phi_3d(f, out_nphi)

    r_target = np.asarray(r_dst, dtype=np.float64)
    z_target = np.asarray(z_dst, dtype=np.float64)
    r_cyl, z_cyl = np.meshgrid(r_target, z_target, indexing="xy")
    r_query = np.sqrt(r_cyl * r_cyl + z_cyl * z_cyl).reshape(-1)
    theta_query = np.arctan2(np.maximum(r_cyl, 0.0), z_cyl).reshape(-1)

    radial_valid = (r_query >= r_arr[0]) & (r_query <= r_arr[-1])
    r_hi = np.searchsorted(r_arr, r_query, side="right")
    r_hi = np.clip(r_hi, 1, r_arr.size - 1)
    r_lo = r_hi - 1
    r_denom = np.maximum(r_arr[r_hi] - r_arr[r_lo], 1.0e-300)
    wr = np.clip((r_query - r_arr[r_lo]) / r_denom, 0.0, 1.0)

    theta_at_r = theta_map[r_lo, :] * (1.0 - wr[:, None]) + theta_map[r_hi, :] * wr[:, None]
    theta_valid = (theta_query >= theta_at_r[:, 0]) & (theta_query <= theta_at_r[:, -1])
    # Row-wise searchsorted for a radius-dependent theta map.
    theta_lo = np.sum(theta_at_r <= theta_query[:, None], axis=1) - 1
    theta_lo = np.clip(theta_lo, 0, theta_at_r.shape[1] - 2)
    theta_hi = theta_lo + 1
    rows = np.arange(r_query.size, dtype=np.int64)
    theta0 = theta_at_r[rows, theta_lo]
    theta1 = theta_at_r[rows, theta_hi]
    wt = np.clip((theta_query - theta0) / np.maximum(theta1 - theta0, 1.0e-300), 0.0, 1.0)

    # Bilinear interpolation in r and physical theta.  Advanced indexing keeps
    # phi vectorized and bounds peak working memory to a few output planes.
    v00 = f[r_lo, theta_lo, :]
    v10 = f[r_hi, theta_lo, :]
    v01 = f[r_lo, theta_hi, :]
    v11 = f[r_hi, theta_hi, :]
    value_lo = v00 * (1.0 - wr[:, None]) + v10 * wr[:, None]
    value_hi = v01 * (1.0 - wr[:, None]) + v11 * wr[:, None]
    out_flat = value_lo * (1.0 - wt[:, None]) + value_hi * wt[:, None]
    if ks_to_bl_spin is not None:
        if target_radius_to_m is None or not np.isfinite(target_radius_to_m) or target_radius_to_m <= 0.0:
            raise ValueError(
                "KS->BL azimuth mapping requires a finite positive target-radius-to-M factor"
            )
        shift = _ks_to_bl_phi_shift(r_query * float(target_radius_to_m), ks_to_bl_spin)
        if direct_source_phi_query:
            if (source_phi_startx3 is None) != (source_phi_dx3 is None):
                raise ValueError("native periodic mapping requires both startx3 and dx3")
            if source_phi_startx3 is not None and source_phi_dx3 is not None:
                out_flat, _ = _periodic_linear_resample_native_cell_centers(
                    out_flat,
                    out_nphi,
                    shift,
                    float(source_phi_startx3),
                    float(source_phi_dx3),
                )
            else:
                out_flat = _periodic_linear_resample_shift_rows(
                    out_flat,
                    out_nphi,
                    shift,
                )
        else:  # Defensive: the mapped path always selects the direct query.
            out_flat = _periodic_linear_shift_rows(out_flat, shift)
    out_flat[~(radial_valid & theta_valid), :] = 0.0
    return out_flat.reshape(z_target.size, r_target.size, out_nphi).transpose(0, 2, 1)


def _required_consistent_h5_float(
    h5: "h5py.File", keys: Iterable[str], label: str
) -> float:
    value, sources = _consistent_float_metadata(_metadata_values(h5, keys), label)
    if value is None or not sources or not np.isfinite(value):
        raise ValueError(
            f"runtime-native FMKS product requires explicit finite {label} metadata"
        )
    return float(value)


def _write_runtime_native_harm_product(
    h5: "h5py.File",
    ds_map: Dict[str, object],
    source_format: Dict[str, object],
    source_contract: Dict[str, object],
    electron_gamma_metadata: Dict[str, object],
    args: argparse.Namespace,
    in_path: Path,
    vol0_path: Path,
    vol1_path: Path,
    meta_path: Path,
) -> None:
    """Write the strict format-2 native primitive pair and its hash binding.

    No cylindrical resampling, source filtering, floor, vector closure, or
    electron closure is stored in the texture.  The expensive source-center
    closures below are admission audits only; production Metal repeats the
    nonlinear closure after its one common trilinear primitive lookup.
    """
    if bool(h5.attrs.get("blackholeTemporalBlendEnabled", False)):
        raise ValueError(
            "runtime-native source-faithful admission rejects pre-blended HDF5; "
            "slow-light/source-time primitive interpolation is not validated"
        )
    if any(str(key).startswith("blackhole_ic_perturb_") for key in h5.attrs.keys()):
        raise ValueError(
            "runtime-native source-faithful admission rejects locally perturbed HDF5 inputs"
        )
    if args.physical_units != "calibrated":
        raise ValueError("runtime-native primitives require --physical-units calibrated")
    if args.electron_model != EHT_RBETA_MODEL:
        raise ValueError(
            f"runtime-native primitives require --electron-model {EHT_RBETA_MODEL}"
        )
    if args.velocity_mode != "auto":
        raise ValueError("runtime-native primitives require --velocity-mode auto")
    if args.primitive_vector_mode not in {"auto", "exact"}:
        raise ValueError("runtime-native primitives require exact HARM primitive semantics")
    if args.allow_synthetic_b:
        raise ValueError("runtime-native primitives forbid synthetic magnetic fields")
    if (
        abs(float(args.phi_contrast) - 1.0) >= 1.0e-12
        or float(args.phi_residual_smooth) != 0.0
        or float(args.rz_residual_smooth) != 0.0
    ):
        raise ValueError("runtime-native primitives forbid all source-altering filters")
    if source_format.get("type") != "primitive_prims":
        raise ValueError("runtime-native primitives require prims plus header/prim_names")
    chart = _canonical_chart_name(source_format.get("coordinates", ""))
    base = _canonical_base_metric(source_format.get("baseCoordinates", ""))
    version = str(source_format.get("codeVersion", "")).strip().upper()
    if chart != "FMKS" or base != "SPHERICAL_KS":
        raise ValueError(
            f"runtime-native v1 requires FMKS over SPHERICAL_KS; got {chart}/{base}"
        )
    if not (version.startswith("KHARMA") or version.startswith("IHARM")):
        raise ValueError("runtime-native primitive convention is not pinned to KHARMA/iharm")
    if source_contract.get("formatFamily") != "KHARMA/IHARM":
        raise ValueError("runtime-native source format family is not KHARMA/IHARM")
    if source_contract.get("scientificMetadataComplete") is not True:
        raise ValueError("runtime-native source chart/spin/radius provenance is incomplete")

    prims = ds_map["prims"]
    names_raw = np.asarray(ds_map["header/prim_names"])
    names = [
        (x.decode("utf-8", errors="replace") if isinstance(x, bytes) else str(x))
        .strip("\x00")
        .strip()
        .upper()
        for x in names_raw
    ]
    if not hasattr(prims, "shape") or not hasattr(prims, "dtype"):
        raise ValueError("runtime-native prims must remain an HDF5 dataset")
    if prims.ndim != 4 or prims.shape[-1] != len(names):
        raise ValueError(
            f"runtime-native prims/name layout mismatch: prims={prims.shape}, names={len(names)}"
        )
    primitive_dtype = np.dtype(prims.dtype)
    if primitive_dtype.kind != "f" or primitive_dtype.itemsize != 4:
        raise ValueError(
            "runtime-native v1 requires a source prims float32 dataset; "
            f"got dtype={primitive_dtype.str}"
        )
    if len(set(names)) != len(names):
        raise ValueError("runtime-native primitive names must be unique")
    primitive_order = ["RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3"]
    index = {name: i for i, name in enumerate(names)}
    missing = [name for name in primitive_order if name not in index]
    if missing:
        raise ValueError(f"runtime-native product is missing primitives: {missing}")
    n1, n2, n3, _ = (int(v) for v in prims.shape)
    if n1 < 2 or n2 < 2 or n3 < 4:
        raise ValueError(f"runtime-native grid is too small: {(n1, n2, n3)}")
    for key, actual in (("header/n1", n1), ("header/n2", n2), ("header/n3", n3)):
        if _h5_int(h5, key, -1) != actual:
            raise ValueError(f"runtime-native grid shape disagrees with {key}")
    ghost_zones = _h5_int(h5, "header/ng", -1)
    numlevel = _h5_int(h5, "header/numlevel", -1)
    if ghost_zones != 0 or numlevel != 1:
        raise ValueError(
            "runtime-native v1 requires header/ng=0 and header/numlevel=1"
        )

    startx1 = _required_consistent_h5_float(
        h5, ["header/geom/startx1", "header/startx1"], "startx1"
    )
    startx2 = _required_consistent_h5_float(
        h5, ["header/geom/startx2", "header/startx2"], "startx2"
    )
    startx3 = _required_consistent_h5_float(
        h5, ["header/geom/startx3", "header/startx3"], "startx3"
    )
    dx1 = _required_consistent_h5_float(
        h5, ["header/geom/dx1", "header/dx1"], "dx1"
    )
    dx2 = _required_consistent_h5_float(
        h5, ["header/geom/dx2", "header/dx2"], "dx2"
    )
    dx3 = _required_consistent_h5_float(
        h5, ["header/geom/dx3", "header/dx3"], "dx3"
    )
    hslope = _required_consistent_h5_float(
        h5, ["header/geom/fmks/hslope", "header/hslope"], "FMKS hslope"
    )
    mks_smooth = _required_consistent_h5_float(
        h5,
        ["header/geom/fmks/mks_smooth", "header/mks_smooth"],
        "FMKS mks_smooth",
    )
    poly_alpha = _required_consistent_h5_float(
        h5, ["header/geom/fmks/poly_alpha", "header/poly_alpha"], "FMKS poly_alpha"
    )
    poly_xt = _required_consistent_h5_float(
        h5, ["header/geom/fmks/poly_xt", "header/poly_xt"], "FMKS poly_xt"
    )
    if not (dx1 > 0.0 and dx2 > 0.0 and dx3 > 0.0):
        raise ValueError("runtime-native grid spacing must be finite and positive")
    if not np.isclose(n3 * dx3, 2.0 * np.pi, rtol=2.0e-12, atol=2.0e-12):
        raise ValueError("runtime-native x3 grid must span exactly 2*pi")
    rounded_alpha = int(round(poly_alpha))
    if (
        not np.isclose(poly_alpha, rounded_alpha, rtol=0.0, atol=2.0e-12)
        or rounded_alpha < 2
        or rounded_alpha % 2 != 0
        or not (0.0 < hslope <= 1.0)
        or mks_smooth < 0.0
        or poly_xt <= 0.0
    ):
        raise ValueError("runtime-native FMKS parameters are outside the monotonic v1 domain")
    poly_norm = 0.5 * np.pi / (
        1.0 + 1.0 / ((poly_alpha + 1.0) * np.power(poly_xt, poly_alpha))
    )

    spin = float(source_contract["spin"]["value"])  # type: ignore[index]
    r_to_rs = float(source_contract["radius"]["rToRs"])  # type: ignore[index]
    if not (np.isfinite(spin) and 0.0 < abs(spin) < 1.0):
        raise ValueError("runtime-native strict Kerr path requires finite nonzero |a/M|<1")
    if not np.isclose(r_to_rs, 0.5, rtol=0.0, atol=1.0e-15):
        raise ValueError("runtime-native KHARMA/iharm radius must use rToRs=0.5")

    x1 = startx1 + (np.arange(n1, dtype=np.float64) + 0.5) * dx1
    x2 = startx2 + (np.arange(n2, dtype=np.float64) + 0.5) * dx2
    theta, _, dtheta_dx2 = _native_theta_and_derivatives(
        h5, "FMKS", x1[:, None], x2[None, :]
    )
    if (
        np.any(~np.isfinite(theta))
        or np.any(~np.isfinite(dtheta_dx2))
        or np.any(dtheta_dx2 <= 0.0)
        or np.any(np.diff(theta, axis=1) <= 0.0)
    ):
        raise ValueError("runtime-native FMKS theta map is not finite and monotonic")

    # Stream in x1 slabs.  A public KHARMA snapshot is large enough that one
    # eager prims read plus eight binary64 channel copies and two full output
    # products exceeds a gigabyte.  The scientific product is byte-identical,
    # but peak memory is bounded and no final path ever contains a partial file.
    vol0_path.parent.mkdir(parents=True, exist_ok=True)
    vol1_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_paths = {
        in_path.resolve(), vol0_path.resolve(), vol1_path.resolve(), meta_path.resolve()
    }
    if len(resolved_paths) != 4:
        raise ValueError(
            "runtime-native input, vol0, vol1, and metadata paths must all be distinct"
        )
    source_sha256 = _sha256_file(in_path)
    temporary0 = vol0_path.with_name(f".{vol0_path.name}.tmp.{os.getpid()}")
    temporary1 = vol1_path.with_name(f".{vol1_path.name}.tmp.{os.getpid()}")
    for temporary in (temporary0, temporary1):
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass

    expected_bytes = n1 * n2 * n3 * 4 * np.dtype("<f4").itemsize
    input_bytes_per_x1 = max(1, n2 * n3 * max(int(prims.shape[-1]), 8) * 8)
    slab_n1 = max(1, min(n1, (4 * 1024 * 1024) // input_bytes_per_x1))
    gamma_fluid = float(electron_gamma_metadata["gammaFluid"])
    digest0 = hashlib.sha256()
    digest1 = hashlib.sha256()
    residual_maxima: Dict[str, float] = {}
    vector_tolerances: Optional[Dict[str, float]] = None
    audit_samples: Dict[str, List[np.ndarray]] = {
        key: [] for key in ("gamma", "speed", "bMagnitude", "thetae", "rRatio", "beta", "weight")
    }
    total_cells = 0
    thetae_below_one_count = 0
    beta_finite_count = 0
    rho_minimum = float("inf")
    thetae_minimum = float("inf")
    thetae_maximum = 0.0
    r_ratio_minimum = float("inf")
    r_ratio_maximum = 0.0
    weight_minimum = float("inf")
    weight_maximum = 0.0

    def retain_audit_sample(label: str, value: np.ndarray) -> None:
        flat = np.asarray(value, dtype=np.float64).reshape(-1)
        flat = flat[np.isfinite(flat)]
        if flat.size == 0:
            return
        stride = max(1, int(np.ceil(flat.size / 2048.0)))
        audit_samples[label].append(np.array(flat[::stride], copy=True))

    try:
        with temporary0.open("wb") as stream0, temporary1.open("wb") as stream1:
            for lower in range(0, n1, slab_n1):
                upper = min(lower + slab_n1, n1)
                raw_slab = np.asarray(prims[lower:upper, :, :, :], dtype=np.float32)
                if raw_slab.shape != (upper - lower, n2, n3, int(prims.shape[-1])):
                    raise ValueError("runtime-native HDF5 slab read changed shape")
                if np.any(~np.isfinite(raw_slab)):
                    raise ValueError("runtime-native primitives contain non-finite values")
                arrays = {
                    name: np.asarray(raw_slab[..., index[name]], dtype=np.float64)
                    for name in primitive_order
                }
                if np.any(arrays["RHO"] <= 0.0) or np.any(arrays["UU"] <= 0.0):
                    raise ValueError(
                        "runtime-native RHO and UU must be positive in every source cell"
                    )

                velocity_output, magnetic_output, slab_vector_stats = (
                    _harm_primitive_vectors_to_renderer(
                        h5, "FMKS", spin,
                        arrays["U1"], arrays["U2"], arrays["U3"],
                        arrays["B1"], arrays["B2"], arrays["B3"],
                        source_shape=(n1, n2, n3), x1_offset=lower,
                    )
                )
                thetae, _ = _thetae_from_eht_rbeta_v1(
                    arrays["UU"], arrays["RHO"],
                    magnetic_output[0], magnetic_output[1], magnetic_output[2],
                    gamma_fluid, float(args.electron_r_low), float(args.electron_r_high),
                )
                for key, value in slab_vector_stats["residuals"].items():
                    residual_maxima[key] = max(residual_maxima.get(key, 0.0), float(value))
                slab_tolerances = {
                    key: float(value) for key, value in slab_vector_stats["tolerances"].items()
                }
                if vector_tolerances is None:
                    vector_tolerances = slab_tolerances
                elif vector_tolerances != slab_tolerances:
                    raise ValueError("runtime-native vector tolerances changed between slabs")

                speed_squared = sum(component * component for component in velocity_output)
                b_squared = sum(component * component for component in magnetic_output)
                gamma_values = 1.0 / np.sqrt(1.0 - speed_squared)
                b_magnitude = np.sqrt(b_squared)
                p_gas = (gamma_fluid - 1.0) * arrays["UU"]
                p_mag = 0.5 * b_squared
                scaled_pmag = EHT_RBETA_BETA_CRIT * p_mag
                pressure_scale = np.maximum(p_gas, scaled_pmag)
                p_scaled = p_gas / pressure_scale
                b_scaled = scaled_pmag / pressure_scale
                weight = (p_scaled * p_scaled) / (p_scaled * p_scaled + b_scaled * b_scaled)
                r_ratio = float(args.electron_r_low) * (1.0 - weight) + float(args.electron_r_high) * weight
                beta = np.divide(
                    p_gas, p_mag, out=np.full_like(p_gas, np.inf), where=p_mag > 0.0
                )
                finite_beta = beta[np.isfinite(beta)]
                for label, values in (
                    ("gamma", gamma_values), ("speed", np.sqrt(speed_squared)),
                    ("bMagnitude", b_magnitude), ("thetae", thetae),
                    ("rRatio", r_ratio), ("beta", finite_beta), ("weight", weight),
                ):
                    retain_audit_sample(label, values)
                slab_cells = int(thetae.size)
                total_cells += slab_cells
                thetae_below_one_count += int(np.count_nonzero(thetae < 1.0))
                beta_finite_count += int(finite_beta.size)
                rho_minimum = min(rho_minimum, float(np.min(arrays["RHO"])))
                thetae_minimum = min(thetae_minimum, float(np.min(thetae)))
                thetae_maximum = max(thetae_maximum, float(np.max(thetae)))
                r_ratio_minimum = min(r_ratio_minimum, float(np.min(r_ratio)))
                r_ratio_maximum = max(r_ratio_maximum, float(np.max(r_ratio)))
                weight_minimum = min(weight_minimum, float(np.min(weight)))
                weight_maximum = max(weight_maximum, float(np.max(weight)))

                product0 = np.stack(
                    [arrays[name] for name in ("RHO", "UU", "U1", "U2")], axis=-1
                ).astype("<f4", copy=False)
                product1 = np.stack(
                    [arrays[name] for name in ("U3", "B1", "B2", "B3")], axis=-1
                ).astype("<f4", copy=False)
                if np.any(~np.isfinite(product0)) or np.any(~np.isfinite(product1)):
                    raise ValueError(
                        "runtime-native primitives are not representable in binary32"
                    )
                bytes0 = product0.tobytes(order="C")
                bytes1 = product1.tobytes(order="C")
                stream0.write(bytes0)
                stream1.write(bytes1)
                digest0.update(bytes0)
                digest1.update(bytes1)
            stream0.flush()
            stream1.flush()
            os.fsync(stream0.fileno())
            os.fsync(stream1.fileno())
        if temporary0.stat().st_size != expected_bytes or temporary1.stat().st_size != expected_bytes:
            raise ValueError("runtime-native temporary product byte count is invalid")
        if _sha256_file(temporary0) != digest0.hexdigest() or _sha256_file(temporary1) != digest1.hexdigest():
            raise ValueError("runtime-native temporary product hash verification failed")
        if _sha256_file(in_path) != source_sha256:
            raise ValueError("runtime-native source HDF5 changed during slab construction")
        temporary0.replace(vol0_path)
        temporary1.replace(vol1_path)
    except BaseException:
        for temporary in (temporary0, temporary1):
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
        raise

    def combined_stats(label: str) -> Dict[str, float]:
        values = audit_samples[label]
        return _finite_stats(np.concatenate(values) if values else np.empty(0))

    vector_stats = {
        "mode": "exact-harm-utilde-ct-b",
        "inputVelocityConvention": "HARM utilde^i in native coordinate basis",
        "inputMagneticConvention": "HARM constrained-transport B^i=*F^{it} in native coordinate basis",
        "velocityOutput": "normal-observer orthonormal cylindrical beta (R,phi,z)",
        "magneticOutput": (
            "fluid-comoving b spatial vector in the rotation-free boost of the normal-observer "
            "orthonormal cylindrical triad; norm=sqrt(b_mu b^mu); HARM code units with sqrt(4pi) absorbed"
        ),
        "triad": (
            "KS t-slice Gram-Schmidt triad: +partial_r, +partial_theta, then +partial_phi "
            "orthogonalized against radial"
        ),
        "residuals": residual_maxima,
        "tolerances": vector_tolerances or {},
        "gamma": combined_stats("gamma"),
        "speed": combined_stats("speed"),
        "bComovingMagnitude": combined_stats("bMagnitude"),
        "statisticsSampling": {
            "mode": "deterministic-x1-slab-stride",
            "maximumRetainedPerSlabPerQuantity": 2048,
            "fullGridResidualExtrema": True,
        },
        "referencePins": PRIMITIVE_VECTOR_REFERENCE_PINS,
    }
    electron_stats = {
        "thetaeMinimum": thetae_minimum,
        "thetaeMedian": combined_stats("thetae")["median"],
        "thetaeP95": float(np.percentile(np.concatenate(audit_samples["thetae"]), 95.0)),
        "thetaeMaximum": thetae_maximum,
        "thetaeBelowOneFraction": float(thetae_below_one_count / total_cells),
        "rRatioMinimum": r_ratio_minimum,
        "rRatioMedian": combined_stats("rRatio")["median"],
        "rRatioMaximum": r_ratio_maximum,
        "betaFiniteFraction": float(beta_finite_count / total_cells),
        "betaFiniteMedian": combined_stats("beta")["median"] if beta_finite_count else None,
        "weightMinimum": weight_minimum,
        "weightMaximum": weight_maximum,
        "statisticsSampling": "deterministic-x1-slab-stride; extrema/fractions are full-grid",
    }
    thetae_prescription = _eht_rbeta_prescription_metadata(
        electron_gamma_metadata,
        float(args.electron_r_low),
        float(args.electron_r_high),
        True,
        electron_stats,
    )
    exact_validation = {
        "schema": "ehtRBetaResamplingValidationV1",
        "policy": "finite-positive-fail-closed-no-floor",
        "rhoInvalidCellCount": 0,
        "thetaeInvalidCellCount": 0,
        "rhoFloorApplied": False,
        "thetaeFloorApplied": False,
        "targetDomainContainedInSource": True,
        "minimumRho": rho_minimum,
        "minimumThetae": thetae_minimum,
    }
    physical_units = _physical_units_v1(
        requested_mode=args.physical_units,
        black_hole_mass_kg=args.black_hole_mass_kg,
        target_mdot_kg_s=args.target_mdot_kg_s,
        target_mdot_edd=args.target_mdot_edd,
        eddington_efficiency=args.eddington_efficiency,
        mdot_code=args.mdot_code,
        mdot_code_provenance=args.mdot_code_provenance,
        composition_model=args.composition,
        hydrogen_mass_fraction=args.hydrogen_mass_fraction,
        electron_model=args.electron_model,
        electron_r_low=args.electron_r_low,
        electron_r_high=args.electron_r_high,
        u_to_thetae=args.u_to_thetae,
        adiabatic_gamma=args.adiabatic_gamma,
        electron_inputs_explicit=True,
        thetae_prescription=thetae_prescription,
        synthetic_b=False,
        direct_density_scale_g_cm3=args.rho0_g_cm3,
        mass_unit_g=args.m_unit_g,
    )
    if physical_units.get("calibrated") is not True:
        raise ValueError(
            "runtime-native calibrated physical units failed: "
            + ", ".join(str(v) for v in physical_units.get("missingRequiredInputs", []))
        )

    provenance = {
        "schema": "grmhdVolumeProvenanceV1",
        "algorithm": "sha256",
        "vol0ByteCount": int(vol0_path.stat().st_size),
        "vol1ByteCount": int(vol1_path.stat().st_size),
        "vol0SHA256": digest0.hexdigest(),
        "vol1SHA256": digest1.hexdigest(),
        "binding": "hashes cover exact little-endian native HARM float4 products",
    }
    x1_min = float(x1[0])
    x1_max = float(x1[-1])
    x2_min = float(x2[0])
    x2_max = float(x2[-1])
    radius_max_rs = float(np.exp(x1_max) * r_to_rs)
    source_format = dict(source_format)
    source_format.update(
        {
            "vectorTransformResolved": "runtime-native-harm-utilde-ct-b",
            "vectorTransformScientific": True,
            "storedVectorSourceFaithful": True,
            "velocityInterpretation": "HARM utilde^i retained in native FMKS basis",
            "magneticInterpretation": "HARM constrained-transport B^i=*F^{it} retained in native FMKS basis",
            "vectorClosureOrder": "runtime interpolation first, then HARM four-vector closure",
            "derivedVectorFieldsInterpolated": False,
        }
    )
    gamma_fluid = float(electron_gamma_metadata["gammaFluid"])
    builder_path = Path(__file__).resolve()
    contract_path = builder_path.parents[2] / "docs" / "realism" / "native_hdf5_runtime_sampling_contract_v1.json"
    if not contract_path.is_file():
        raise ValueError(f"runtime-native contract file is missing: {contract_path}")
    source_provenance = {
        "schema": "grmhdNativeHDF5SourceProvenanceV1",
        "algorithm": "sha256",
        "sourcePath": str(in_path.resolve()),
        "sourceByteCount": int(in_path.stat().st_size),
        "sourceSHA256": source_sha256,
        "primitiveDatasetPath": "prims",
        "primitiveDatasetDType": primitive_dtype.str,
        "primitiveDatasetShape": [int(v) for v in prims.shape],
        "primitiveNamesDatasetPath": "header/prim_names",
        "primitiveOrder": primitive_order,
        "sourcePrimitiveNames": names,
    }
    producer_provenance = {
        "schema": "grmhdNativeProductProducerV1",
        "builderPath": str(builder_path),
        "builderSHA256": _sha256_file(builder_path),
        "contractPath": str(contract_path),
        "contractSHA256": _sha256_file(contract_path),
        "writeMode": "x1-slab-temporary-hash-verify-atomic-replace-metadata-last",
        "slabN1": slab_n1,
    }
    native_grid = {
        "schema": "GRMHDNativeGridV1",
        "version": 1,
        "byteSize": 128,
        "provenanceKind": 1,
        "primitiveOrderVersion": 1,
        "primitiveOrder": primitive_order,
        "n1": n1,
        "n2": n2,
        "n3": n3,
        "metalWidth": n3,
        "metalHeight": n2,
        "metalDepth": n1,
        "memoryOrder": ["x1", "x2", "x3", "channel"],
        "nativeShape": [n1, n2, n3],
        "metalExtent": {"width": n3, "height": n2, "depth": n1},
        "scalarEncoding": "little-endian-float32-no-log",
        "logEncoded": False,
        "floorsApplied": False,
        "clampsApplied": False,
        "smoothingApplied": False,
        "cropped": False,
        "resampled": False,
        "chart": "FMKS",
        "baseCoordinates": "SPHERICAL_KS",
        "startx1": startx1,
        "startx2": startx2,
        "startx3": startx3,
        "dx1": dx1,
        "dx2": dx2,
        "dx3": dx3,
        "sourceSpin": spin,
        "rToRs": r_to_rs,
        "hslope": hslope,
        "mksSmooth": mks_smooth,
        "polyAlpha": poly_alpha,
        "polyXt": poly_xt,
        "polyNorm": float(poly_norm),
        "gammaFluid": gamma_fluid,
        "rLow": float(args.electron_r_low),
        "rHigh": float(args.electron_r_high),
        "betaCritical": EHT_RBETA_BETA_CRIT,
        "gammaElectron": EHT_RBETA_GAMMA_E,
        "gammaIon": EHT_RBETA_GAMMA_I,
        "protonToElectronMassRatio": M_PROTON_G / M_ELECTRON_G,
        "x1CenterMin": x1_min,
        "x1CenterMax": x1_max,
        "x2CenterMin": x2_min,
        "x2CenterMax": x2_max,
        "uniformSingleLevel": True,
        "ghostZones": 0,
        "periodicX3": True,
        "fastLight": True,
        "primitiveFirstClosure": True,
        "sourceFieldsFaithful": True,
        "derivedFieldsStored": False,
    }
    meta = {
        "format": "grmhd_native_harm_dual_float4_v1",
        # Existing texture ABI names are physical extents: width, height,
        # depth.  For native C-order HARM this is x3, x2, x1 respectively.
        "r": n3,
        "phi": n2,
        "z": n1,
        "width": n3,
        "height": n2,
        "depth": n1,
        "memoryOrder": ["x1", "x2", "x3", "channel"],
        "nativeShape": [n1, n2, n3],
        "metalExtent": {"width": n3, "height": n2, "depth": n1},
        "nativeStoragePolicyV1": {
            "schema": "grmhdNativeStoragePolicyV1",
            "scalarEncoding": "little-endian-float32-no-log",
            "logEncoded": False,
            "floorsApplied": False,
            "clampsApplied": False,
            "smoothingApplied": False,
            "cropped": False,
            "resampled": False,
        },
        "rNormMin": 0.0,
        "rNormMax": radius_max_rs,
        "rNormWarp": 1.0,
        "zNormMax": radius_max_rs,
        "vol0": str(vol0_path),
        "vol1": str(vol1_path),
        "vol0Channels": ["RHO", "UU", "U1", "U2"],
        "vol1Channels": ["U3", "B1", "B2", "B3"],
        "source": str(in_path),
        "sourceSHA256": source_sha256,
        "sourceProvenanceV1": source_provenance,
        "producerProvenanceV1": producer_provenance,
        "rToRs": r_to_rs,
        "native3D": True,
        "nativeRuntimeGridV1": native_grid,
        "sourceFormat": source_format,
        "sourceContract": source_contract,
        "sourceFidelity": {
            "requestedPolicy": args.source_fidelity_policy,
            "resolvedPolicy": "source-faithful",
            "sourceFieldsFaithful": True,
            "postprocessModified": False,
            "exactPrimitiveClosureAtStoredNodes": False,
            # The builder proves the byte layout and closure inputs.  This
            # claim flips only after the per-product actual-Metal oracle and
            # all required compiled mutations pass and attest this sidecar.
            "sampledPrimitiveFieldRepresentationExact": False,
            "runtimePrimitiveFirstOrderingProven": False,
            "runtimeNumericAgreementWithinDeclaredBinary32Tolerance": False,
            "runtimeMathematicalExactness": False,
            "sampledPrimitiveFieldRepresentation": (
                "pending-actual-metal-attestation-for-one-common-native-trilinear-query"
            ),
        },
        "thetaePrescription": thetae_prescription,
        "ehtRBetaResamplingValidationV1": exact_validation,
        "physicalUnitsV1": physical_units,
        "volumeProvenanceV1": provenance,
        "runtimeAdmissionAudit": {
            "sourceCenterVectorClosure": vector_stats,
            "sourceCenterThetae": electron_stats,
            "fmksThetaMinimum": float(np.min(theta)),
            "fmksThetaMaximum": float(np.max(theta)),
            "fmksDThetaDx2Minimum": float(np.min(dtheta_dx2)),
            "storedDerivedFields": False,
            "scientificPromotion": False,
            "limitations": [
                "one frozen fast-light snapshot",
                "scalar Stokes-I only",
                "no Faraday or polarized transfer",
                "zero incident boundary radiance",
            ],
        },
    }
    temporary_meta = meta_path.with_name(f".{meta_path.name}.tmp.{os.getpid()}")
    try:
        with temporary_meta.open("w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=True, indent=2, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        # Decode once from the exact bytes that will become authoritative.
        with temporary_meta.open("r", encoding="utf-8") as f:
            decoded = json.load(f)
        if decoded.get("sourceSHA256") != source_sha256:
            raise ValueError("runtime-native temporary metadata source binding failed")
        temporary_meta.replace(meta_path)
    except BaseException:
        try:
            temporary_meta.unlink()
        except FileNotFoundError:
            pass
        raise



def main() -> None:
    ap = argparse.ArgumentParser(description="Build GRMHD dual volumes (vol0/vol1) for scalar GRRT rendering.")
    ap.add_argument("--input", required=True, help="input HDF5 snapshot path")
    ap.add_argument("--vol0", required=True, help="output vol0 .bin path (float4: log_rho, log_thetae, v_r, v_phi)")
    ap.add_argument("--vol1", required=True, help="output vol1 .bin path (float4: v_z, B_r, B_phi, B_z)")
    ap.add_argument("--meta", required=True, help="output metadata .json path")
    ap.add_argument(
        "--runtime-native-primitives",
        action="store_true",
        help=(
            "emit format-2 native FMKS HARM primitives with C-order "
            "width=x3,height=x2,depth=x1; this product is admitted only by "
            "the strict scalar fast-light covariant renderer"
        ),
    )
    ap.add_argument("--nr", type=int, default=128, help="output radial bins")
    ap.add_argument("--nphi", type=int, default=256, help="output azimuth bins")
    ap.add_argument("--nz", type=int, default=72, help="output vertical bins")
    ap.add_argument("--r-min", type=float, default=-1.0, help="minimum r/rs in output (default: auto)")
    ap.add_argument("--r-max", type=float, default=-1.0, help="maximum r/rs in output (default: auto)")
    ap.add_argument("--r-warp", type=float, default=0.65, help="radial texture warp; <1 allocates more bins to the inner flow")
    ap.add_argument("--z-max", type=float, default=0.35, help="maximum |z|/rs in output")
    ap.add_argument(
        "--r-to-rs",
        type=float,
        default=None,
        help=(
            "explicit multiplier converting input radius to r/r_s; default is read from HDF5, "
            "or 0.5 for KHARMA/IHARM r=exp(x1) measured in M"
        ),
    )
    ap.add_argument(
        "--source-radius-convention",
        choices=["auto", "geometric-mass", "schwarzschild-radius"],
        default="auto",
        help="explicit input-radius convention when HDF5 metadata is absent",
    )
    ap.add_argument("--source-spin", type=float, default=None, help="source Kerr a/M override; must agree with HDF5 metadata")
    ap.add_argument("--source-chart", default="", help="native source chart override; must agree with HDF5 metadata")
    ap.add_argument("--theta-index", type=int, default=-1, help="theta index for extra dimensions (-1=mid)")
    ap.add_argument("--theta-average", action="store_true", help="average extra axes instead of slicing")
    ap.add_argument("--theta-key", default="", help="theta/polar coordinate dataset key/path")
    ap.add_argument("--native-3d", choices=["auto", "on", "off"], default="auto", help="use native 3D (r,theta,phi) sampling path")
    ap.add_argument("--u-to-thetae", type=float, default=None, help="scale factor for thetae when deriving from internal energy u")
    ap.add_argument(
        "--electron-model",
        choices=["auto", "single-temp", "r-beta", EHT_RBETA_MODEL],
        default="auto",
        help=(
            "electron-temperature prescription; r-beta is the legacy diagnostic proxy, while "
            "eht-r-beta-v1 is the pinned IPOLE/Blacklight closure and requires exact HARM vectors"
        ),
    )
    ap.add_argument("--electron-r-low", type=float, default=None, help="R_low for R_low/R_high electron-temperature prescription")
    ap.add_argument("--electron-r-high", type=float, default=None, help="R_high for R_low/R_high electron-temperature prescription")
    ap.add_argument(
        "--adiabatic-gamma",
        type=float,
        default=None,
        help="fluid gamma override; eht-r-beta-v1 auto-loads header/gam or header/gamma and rejects disagreement",
    )
    ap.add_argument(
        "--physical-units",
        choices=["auto", "calibrated"],
        default="auto",
        help=(
            "write an uncalibrated diagnostic sidecar by default; calibrated requires a complete "
            "M_BH plus exactly one Mdot/mdot_code, direct rho0, or direct M_unit basis, "
            "together with X=1 composition and an explicit eht-r-beta-v1 closure contract"
        ),
    )
    ap.add_argument("--black-hole-mass-kg", type=float, default=None, help="authoritative M_BH in kg")
    ap.add_argument("--target-mdot-kg-s", type=float, default=None, help="target physical accretion rate in kg s^-1")
    ap.add_argument("--target-mdot-edd", type=float, default=None, help="target accretion rate in the declared Eddington convention")
    ap.add_argument("--eddington-efficiency", type=float, default=None, help="eta in Mdot_Edd=L_Edd/(eta c^2)")
    ap.add_argument("--mdot-code", type=float, default=None, help="supplied/measured dimensionless snapshot accretion rate")
    ap.add_argument("--mdot-code-provenance", default="", help="measurement surface/time-average/sign convention for mdot_code")
    ap.add_argument(
        "--rho0-g-cm3",
        type=float,
        default=None,
        help="direct density normalization rho0 in g cm^-3 (Blacklight-style basis)",
    )
    ap.add_argument(
        "--m-unit-g",
        type=float,
        default=None,
        help="direct mass normalization M_unit in g with rho0=M_unit/r_g^3 (IPOLE-style basis)",
    )
    ap.add_argument(
        "--composition",
        choices=["auto", "fully-ionized-h-he"],
        default="auto",
        help="composition used for mu_e, n_e and electron-scattering Eddington normalization",
    )
    ap.add_argument("--hydrogen-mass-fraction", type=float, default=None, help="hydrogen mass fraction X for fully ionized H/He")
    ap.add_argument(
        "--phi-contrast",
        type=float,
        default=1.0,
        help="diagnostic multiplier for existing phi deviations; 1 keeps source data unchanged",
    )
    ap.add_argument(
        "--source-fidelity-policy",
        choices=[
            "auto",
            "source-faithful",
            "diagnostic-filtered-surrogate",
            "diagnostic-filtered-surrogate-opt-in",
            "legacy-filtered",
        ],
        default="auto",
        help=(
            "provenance contract for source-altering bridge filters; source-faithful rejects "
            "non-neutral phi contrast or residual smoothing"
        ),
    )
    ap.add_argument(
        "--phi-contrast-max-ratio",
        type=float,
        default=64.0,
        help="safety clamp for positive-field phi contrast amplification",
    )
    ap.add_argument(
        "--phi-residual-smooth",
        type=float,
        default=0.0,
        help=(
            "blend amount in [0,1] for periodic low-pass filtering of phi residuals; "
            "preserves each r-z phi mean and reduces coarse-cell striping"
        ),
    )
    ap.add_argument(
        "--phi-residual-smooth-passes",
        type=int,
        default=1,
        help="number of [0.25,0.5,0.25] periodic low-pass passes applied to phi residuals",
    )
    ap.add_argument(
        "--rz-residual-smooth",
        type=float,
        default=0.0,
        help=(
            "blend amount in [0,1] for non-periodic low-pass filtering of r/z residuals; "
            "preserves phi-ring means and reduces radial/vertical coarse-cell banding"
        ),
    )
    ap.add_argument(
        "--rz-residual-smooth-passes",
        type=int,
        default=1,
        help="number of [0.25,0.5,0.25] edge-padded low-pass passes applied to r/z residuals",
    )
    ap.add_argument("--list-datasets", action="store_true", help="list dataset keys and exit")
    ap.add_argument("--r-key", default="", help="radius dataset key/path")
    ap.add_argument("--phi-key", default="", help="azimuth dataset key/path")
    ap.add_argument("--rho-key", default="", help="density dataset key/path")
    ap.add_argument("--thetae-key", default="", help="electron temperature dataset key/path")
    ap.add_argument("--u-key", default="", help="internal energy dataset key/path (used when thetae is absent)")
    ap.add_argument("--pressure-key", default="", help="gas pressure dataset key/path for diagnostics")
    ap.add_argument("--bsq-key", default="", help="b^2 dataset key/path for diagnostics")
    ap.add_argument("--sigma-key", default="", help="magnetization dataset key/path for diagnostics")
    ap.add_argument("--u0-key", default="", help="time component of four-velocity for u^i/u^0 conversion")
    ap.add_argument(
        "--velocity-mode",
        choices=["auto", "beta", "four-velocity"],
        default="auto",
        help="interpret velocity fields as normalized 3-velocity beta or contravariant four-velocity",
    )
    ap.add_argument(
        "--primitive-vector-mode",
        choices=["auto", "exact", "diagnostic"],
        default="auto",
        help=(
            "KHARMA/iharm primitive vector handling: auto uses the pinned HARM utilde/B convention "
            "only for identified FMKS/MKS sources; exact rejects unpinned inputs"
        ),
    )
    ap.add_argument("--vr-key", default="", help="radial velocity dataset key/path")
    ap.add_argument("--vphi-key", default="", help="azimuth velocity dataset key/path")
    ap.add_argument("--vz-key", default="", help="vertical velocity dataset key/path")
    ap.add_argument("--br-key", default="", help="radial magnetic field dataset key/path")
    ap.add_argument("--bphi-key", default="", help="azimuth magnetic field dataset key/path")
    ap.add_argument("--bz-key", default="", help="vertical magnetic field dataset key/path")
    ap.add_argument("--allow-synthetic-b", action="store_true", help="allow synthetic magnetic proxy if B fields are absent")
    ap.add_argument("--vertical-density-scale", type=float, default=0.34, help="(2D fallback only) vertical density profile scale")
    ap.add_argument("--vertical-thetae-drop", type=float, default=0.18, help="(2D fallback only) thetae reduction at |z|=zmax")
    ap.add_argument("--vertical-vphi-drop", type=float, default=0.18, help="(2D fallback only) v_phi reduction at |z|=zmax")
    ap.add_argument("--vertical-vel-scale", type=float, default=0.55, help="(2D fallback only) v_r/v_z attenuation scale")
    ap.add_argument("--vertical-b-scale", type=float, default=0.45, help="(2D fallback only) B-field attenuation scale")
    args = ap.parse_args()

    if h5py is None:
        raise RuntimeError("h5py is required. install with: python3 -m pip install h5py")
    u_to_thetae_supplied = args.u_to_thetae is not None
    electron_r_low_supplied = args.electron_r_low is not None
    electron_r_high_supplied = args.electron_r_high is not None
    adiabatic_gamma_supplied = args.adiabatic_gamma is not None
    exact_electron_requested = args.electron_model == EHT_RBETA_MODEL
    if exact_electron_requested and u_to_thetae_supplied:
        raise ValueError(f"{EHT_RBETA_MODEL} forbids --u-to-thetae; its normalization is fixed by the exact formula")
    electron_inputs_explicit = bool(
        exact_electron_requested
        and not u_to_thetae_supplied
        and electron_r_low_supplied
        and electron_r_high_supplied
    )
    if not exact_electron_requested:
        args.u_to_thetae = 1.0 if args.u_to_thetae is None else float(args.u_to_thetae)
        args.adiabatic_gamma = 4.0 / 3.0 if args.adiabatic_gamma is None else float(args.adiabatic_gamma)
    args.electron_r_low = 1.0 if args.electron_r_low is None else float(args.electron_r_low)
    args.electron_r_high = 20.0 if args.electron_r_high is None else float(args.electron_r_high)
    if args.nr < 2 or args.nphi < 4 or args.nz < 2:
        raise ValueError("nr/nphi/nz are too small")
    if args.r_to_rs is not None and args.r_to_rs <= 0:
        raise ValueError("r-to-rs must be > 0")
    if args.z_max <= 0:
        raise ValueError("z-max must be > 0")
    if args.u_to_thetae is not None and args.u_to_thetae <= 0:
        raise ValueError("u-to-thetae must be > 0")
    if args.electron_r_low <= 0 or args.electron_r_high <= 0:
        raise ValueError("electron R_low/R_high must be > 0")
    if args.adiabatic_gamma is not None and not (1.0 < args.adiabatic_gamma <= 2.0):
        raise ValueError("adiabatic-gamma must be in (1, 2]")
    if not np.isfinite(args.phi_contrast) or args.phi_contrast < 0.0:
        raise ValueError("phi-contrast must be finite and >= 0")
    if not np.isfinite(args.phi_contrast_max_ratio) or args.phi_contrast_max_ratio < 1.0:
        raise ValueError("phi-contrast-max-ratio must be finite and >= 1")
    if not np.isfinite(args.phi_residual_smooth) or not (0.0 <= args.phi_residual_smooth <= 1.0):
        raise ValueError("phi-residual-smooth must be finite and in [0, 1]")
    if args.phi_residual_smooth_passes < 0:
        raise ValueError("phi-residual-smooth-passes must be >= 0")
    if not np.isfinite(args.rz_residual_smooth) or not (0.0 <= args.rz_residual_smooth <= 1.0):
        raise ValueError("rz-residual-smooth must be finite and in [0, 1]")
    if args.rz_residual_smooth_passes < 0:
        raise ValueError("rz-residual-smooth-passes must be >= 0")
    target_count = int(args.target_mdot_kg_s is not None) + int(args.target_mdot_edd is not None)
    direct_count = int(args.rho0_g_cm3 is not None) + int(args.m_unit_g is not None)
    if target_count > 1:
        raise ValueError("provide only one of --target-mdot-kg-s or --target-mdot-edd")
    if direct_count > 1:
        raise ValueError("provide only one of --rho0-g-cm3 or --m-unit-g")
    if target_count and direct_count:
        raise ValueError("direct rho0/M_unit normalization cannot be mixed with target Mdot inputs")
    if direct_count and (
        args.mdot_code is not None
        or bool(args.mdot_code_provenance.strip())
        or args.eddington_efficiency is not None
    ):
        raise ValueError(
            "direct rho0/M_unit normalization cannot be mixed with mdot_code, "
            "mdot provenance, or Eddington efficiency"
        )
    for label, value in (
        ("black-hole-mass-kg", args.black_hole_mass_kg),
        ("target-mdot-kg-s", args.target_mdot_kg_s),
        ("target-mdot-edd", args.target_mdot_edd),
        ("mdot-code", args.mdot_code),
        ("rho0-g-cm3", args.rho0_g_cm3),
        ("m-unit-g", args.m_unit_g),
    ):
        if value is not None and (not np.isfinite(value) or value <= 0.0):
            raise ValueError(f"{label} must be finite and > 0")
    if args.eddington_efficiency is not None and (
        not np.isfinite(args.eddington_efficiency)
        or not (0.0 < args.eddington_efficiency < 1.0)
    ):
        raise ValueError("eddington-efficiency must be finite and in (0,1)")
    if args.hydrogen_mass_fraction is not None and (
        not np.isfinite(args.hydrogen_mass_fraction)
        or not (0.0 <= args.hydrogen_mass_fraction <= 1.0)
    ):
        raise ValueError("hydrogen-mass-fraction must be finite and in [0,1]")
    if args.physical_units == "calibrated":
        normalization_count = target_count + direct_count
        required = {
            "--black-hole-mass-kg": args.black_hole_mass_kg is not None,
            "exactly one normalization basis (target Mdot, rho0, or M_unit)": normalization_count == 1,
            "--composition fully-ionized-h-he": args.composition == "fully-ionized-h-he",
            "--hydrogen-mass-fraction 1.0 (v1 fully ionized hydrogen)": (
                args.hydrogen_mass_fraction is not None
                and np.isclose(args.hydrogen_mass_fraction, 1.0, rtol=0.0, atol=1.0e-15)
            ),
            "explicit --electron-model eht-r-beta-v1 with R_low/R_high and no uToThetae": electron_inputs_explicit,
        }
        if target_count:
            required.update({
                "--eddington-efficiency": args.eddington_efficiency is not None,
                "--mdot-code": args.mdot_code is not None,
                "--mdot-code-provenance": bool(args.mdot_code_provenance.strip()),
            })
        missing = [name for name, present in required.items() if not present]
        if missing:
            raise ValueError(
                "calibrated physical units require: " + ", ".join(missing)
            )
    source_postprocess_modified = bool(
        abs(args.phi_contrast - 1.0) >= 1e-12
        or args.phi_residual_smooth > 0.0
        or args.rz_residual_smooth > 0.0
    )
    if args.source_fidelity_policy == "source-faithful" and source_postprocess_modified:
        raise ValueError(
            "source-faithful preprocessing requires phi-contrast=1, "
            "phi-residual-smooth=0, and rz-residual-smooth=0"
        )

    in_path = Path(args.input).expanduser().resolve()
    vol0_path = Path(args.vol0).expanduser().resolve()
    vol1_path = Path(args.vol1).expanduser().resolve()
    meta_path = Path(args.meta).expanduser().resolve()

    thetae_key: Optional[str] = None
    u_key: Optional[str] = None
    pressure_key: Optional[str] = None
    bsq_key: Optional[str] = None
    sigma_key: Optional[str] = None
    u0_key: Optional[str] = None
    vr_key: Optional[str] = None
    vphi_key: Optional[str] = None
    vz_key: Optional[str] = None
    br_key: Optional[str] = None
    bphi_key: Optional[str] = None
    bz_key: Optional[str] = None
    synthetic_b = False
    use_native_3d = False
    native_3d_reason = ""
    theta_key_used: Optional[str] = None
    velocity_modes: Dict[str, str] = {}
    source_attrs: Dict[str, object] = {}
    source_format: Dict[str, object] = {}
    source_contract: Dict[str, object] = {}
    primitive_vector_mode = "not-applicable"
    primitive_vector_warnings: List[str] = []
    primitive_vector_stats: Dict[str, object] = {}
    vector_postprocess_modified = False
    r_to_rs = 1.0
    radial_range: Dict[str, object] = {}
    sidecar_stats: Dict[str, Dict[str, float]] = {}
    consistency_stats: Dict[str, Dict[str, float]] = {}
    thetae_prescription: Dict[str, object] = {}
    electron_gamma_metadata: Dict[str, object] = {}
    exact_resampling_validation: Dict[str, object] = {}
    native_postinterp_closure: Dict[str, object] = {}
    native_postinterp_pending = False
    ks_to_bl_spin: Optional[float] = None
    native_phi_startx3: Optional[float] = None
    native_phi_dx3: Optional[float] = None
    azimuth_mapping: Dict[str, object] = {
        "schema": KS_BL_AZIMUTH_SCHEMA,
        "applied": False,
        "reason": "input is not an identified KHARMA/IHARM spherical-KS native 3D primitive dump",
        "outputTextureAzimuth": "unchanged input azimuth convention",
        "fastLightFrozenSnapshotPositionMapping": False,
        "slowLightValidated": False,
    }

    with h5py.File(in_path, "r") as h5:
        source_attrs = {str(k): _json_attr_value(v) for k, v in h5.attrs.items()}
        ds_map = _collect_datasets(h5)
        if not ds_map:
            raise ValueError(f"no datasets found in {in_path}")
        if args.list_datasets:
            for name in sorted(ds_map.keys()):
                ds = ds_map[name]
                print(f"{name}\tshape={tuple(ds.shape)}\tdtype={ds.dtype}")
            return
        if exact_electron_requested:
            electron_gamma_metadata = _resolve_eht_rbeta_gammas(
                h5,
                float(args.adiabatic_gamma) if adiabatic_gamma_supplied else None,
            )
            args.adiabatic_gamma = float(electron_gamma_metadata["gammaFluid"])
        primitive_dump = "prims" in ds_map and "header/prim_names" in ds_map
        source_contract = _resolve_source_contract(
            h5,
            primitive_dump,
            args.source_spin,
            args.source_chart,
            args.source_radius_convention,
            args.r_to_rs,
        )
        r_to_rs = float(source_contract["radius"]["rToRs"])  # type: ignore[index]
        source_format = _inject_primitive_dump(
            h5, ds_map, source_contract, lazy=args.runtime_native_primitives
        )
        source_chart = _canonical_chart_name(source_format.get("coordinates", ""))
        source_base = _canonical_base_metric(source_format.get("baseCoordinates", ""))
        if (
            source_format.get("type") == "primitive_prims"
            and source_chart in {"FMKS", "MKS"}
            and source_base == "SPHERICAL_KS"
        ):
            resolved_spin = source_contract.get("spin", {}).get("value")  # type: ignore[union-attr]
            if resolved_spin is None:
                raise ValueError("spherical-KS azimuth mapping requires resolved source spin")
            ks_to_bl_spin = float(resolved_spin)
            horizon_m = _kerr_outer_horizon_radius(ks_to_bl_spin)
            azimuth_mapping = {
                "schema": KS_BL_AZIMUTH_SCHEMA,
                "applied": True,
                "sourceCoordinate": "spherical ingoing Kerr-Schild phi_KS=x3",
                "targetCoordinate": "Boyer-Lindquist phi_BL",
                "outputTextureAzimuth": "Boyer-Lindquist phi_BL",
                "differential": KS_BL_DIFFERENTIAL,
                "sourceQuery": KS_BL_SOURCE_QUERY,
                "shiftDefinition": KS_BL_SHIFT_DEFINITION,
                "equivalentStableForm": (
                    "G(r_M)=-a/sqrt(1-a^2)*atanh(sqrt(1-a^2)/(r_M-1)); "
                    "G_extremal(r_M)=-a/(r_M-1)"
                ),
                "infinityGauge": "G(infinity)=0",
                "spin": ks_to_bl_spin,
                "radiusUnit": "M=GM/c^2",
                "targetRadiusToM": float(1.0 / r_to_rs),
                "horizonRadiusM": horizon_m,
                "domain": "finite r_M>r_+=1+sqrt(1-a^2)",
                "interpolation": (
                    "one binary64 periodic-linear phi query from original source x3 grid per "
                    "target R-z row after common piecewise-bilinear source-r/physical-theta "
                    "interpolation"
                ),
                "preResampledSourceAzimuth": False,
                "allChannelsShareMapping": True,
                "sourceBaseCoordinates": source_base,
                "sourceBaseCoordinateProvenance": source_format.get("baseCoordinateSource", ""),
                "fastLightFrozenSnapshotPositionMapping": True,
                "slowLightValidated": False,
                "limitation": (
                    "position mapping for one frozen snapshot only; source coordinate time is not "
                    "transformed and this is not a slow-light proof"
                ),
            }
        if source_format.get("type") == "primitive_prims":
            primitive_vector_mode, primitive_vector_warnings = _primitive_vector_mode(
                source_format, args.primitive_vector_mode
            )
            if args.velocity_mode != "auto":
                if args.primitive_vector_mode == "exact":
                    raise ValueError(
                        "--primitive-vector-mode exact requires --velocity-mode auto; "
                        "generic velocity overrides do not define the HARM utilde/B transform"
                    )
                primitive_vector_mode = "diagnostic"
                primitive_vector_warnings.append(
                    f"--velocity-mode={args.velocity_mode} bypasses the pinned HARM primitive transform"
                )
            source_format["vectorTransformRequested"] = args.primitive_vector_mode
            source_format["vectorTransformResolved"] = primitive_vector_mode

        if args.runtime_native_primitives:
            if primitive_vector_mode != "exact-harm-utilde-ct-b":
                raise ValueError(
                    "runtime-native primitives require the pinned exact HARM utilde/CT-B convention"
                )
            _write_runtime_native_harm_product(
                h5,
                ds_map,
                source_format,
                source_contract,
                electron_gamma_metadata,
                args,
                in_path,
                vol0_path,
                vol1_path,
                meta_path,
            )
            return

        r_key = _resolve_key(ds_map, args.r_key, ["r", "radius", "x1v", "x1", "X1", "grid/r"], "radius")
        phi_key = _resolve_key(ds_map, args.phi_key, ["phi", "x3v", "x3", "X3", "grid/phi"], "phi")
        rho_key = _resolve_key(ds_map, args.rho_key, ["rho", "density", "dens", "RHO", "Density"], "density")
        theta_key = _resolve_optional_key(ds_map, args.theta_key, ["theta", "th", "x2v", "x2", "X2", "grid/theta"])
        theta_key_used = theta_key

        r = _coord_1d(np.asarray(ds_map[r_key]), "r")
        phi = _coord_1d(np.asarray(ds_map[phi_key]), "phi")
        nr_src = int(r.size)
        nphi_src = int(phi.size)
        theta = _theta_coordinate(np.asarray(ds_map[theta_key]), nr_src) if theta_key is not None else None
        if nr_src < 2 or nphi_src < 2:
            raise ValueError(f"invalid coordinate sizes: r={nr_src}, phi={nphi_src}")
        if ks_to_bl_spin is not None:
            native_phi_startx3, native_phi_dx3 = _harm_native_phi_grid(h5, nphi_src)
            azimuth_mapping.update({
                "sourcePhiGrid": "HARM cell centers x3_k=startx3+(k+1/2)dx3",
                "sourcePhiStartx3": native_phi_startx3,
                "sourcePhiDx3": native_phi_dx3,
                "sourcePhiSpan": float(nphi_src) * native_phi_dx3,
                "outputPhiGrid": "renderer periodic nodes phi_BL_j=2*pi*j/outputPhiBins",
                "sourceIndexQuery": (
                    "(phi_BL_j+G(r_M)-(startx3+0.5*dx3))/dx3 modulo sourcePhiBins"
                ),
                "sourceCellCenterOffsetApplied": True,
            })

        rho_3d: Optional[np.ndarray] = None
        if args.native_3d != "off":
            if theta is None:
                if args.native_3d == "on":
                    raise ValueError("native-3d=on requires a theta coordinate (use --theta-key)")
                native_3d_reason = "theta coordinate missing"
            else:
                nth_src = _theta_size(theta)
                if nth_src < 2:
                    if args.native_3d == "on":
                        raise ValueError("native-3d=on requires theta size >= 2")
                    native_3d_reason = "theta size < 2"
                else:
                    try:
                        rho_3d = _extract_rtheta_phi_cube(
                            np.asarray(ds_map[rho_key]),
                            nr_src,
                            nth_src,
                            nphi_src,
                            args.theta_index,
                            args.theta_average,
                            "rho",
                        )
                        use_native_3d = True
                    except Exception as exc:
                        if args.native_3d == "on":
                            raise
                        native_3d_reason = f"rho 3D mapping unavailable: {exc}"

        if use_native_3d:
            assert theta is not None
            nth_src = _theta_size(theta)
            assert rho_3d is not None

            thetae_key, thetae_3d = _load_optional_cube(
                ds_map,
                args.thetae_key,
                ["thetae", "theta_e", "Thetae", "Theta", "Te", "electron_temp", "temp_e"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "thetae",
            )
            u_key, u_3d = _load_optional_cube(
                ds_map,
                args.u_key,
                ["u", "uu", "internal_energy", "eps", "prs", "press", "pressure"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "u",
            )
            thetae_from_u_3d = thetae_3d is None and u_3d is not None
            if exact_electron_requested:
                if u_3d is None:
                    raise ValueError(f"{EHT_RBETA_MODEL} requires an imported internal-energy u primitive")
                thetae_from_u_3d = True
                # Exact Thetae is evaluated only after the HARM B primitive has
                # been converted to the fluid-comoving orthonormal frame.
                thetae_3d = np.ones_like(rho_3d, dtype=np.float64)
                thetae_prescription = {
                    "type": "pending_exact_eht_rbeta_v1",
                    "requestedModel": EHT_RBETA_MODEL,
                }
            elif thetae_3d is None:
                if u_3d is None:
                    thetae_3d = np.full((nr_src, nth_src, nphi_src), 0.08, dtype=np.float64)
                    thetae_prescription = {
                        "type": "constant_floor",
                        "description": "thetae fallback constant 0.08",
                    }
                else:
                    thetae_3d = _thetae_from_energy_density(u_3d, rho_3d, args.u_to_thetae)
                    thetae_prescription = {
                        "type": "u_over_rho",
                        "description": "thetae = u_to_thetae * max(u, floor) / max(rho, floor)",
                    }
            else:
                thetae_prescription = {
                    "type": "dataset",
                    "description": "thetae dataset used directly",
                }

            pressure_key, pressure_3d = _load_optional_cube(
                ds_map,
                args.pressure_key,
                ["p", "press", "pressure", "prs"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "pressure",
            )
            bsq_key, bsq_3d = _load_optional_cube(
                ds_map,
                args.bsq_key,
                ["bsq", "b2", "b_squared", "magnetic_pressure_2"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "bsq",
            )
            sigma_key, sigma_3d = _load_optional_cube(
                ds_map,
                args.sigma_key,
                ["sigma", "magnetization"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "sigma",
            )

            u0_key, u0_3d = _load_optional_cube(
                ds_map,
                args.u0_key,
                ["u0", "ut", "u_t", "ucon0"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "u0",
            )

            vr_key, vr_3d = _load_optional_cube(
                ds_map,
                args.vr_key,
                ["vr", "v_r", "vx1", "u1", "v1", "vel1"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "v_r",
            )
            vphi_key, vphi_3d = _load_optional_cube(
                ds_map,
                args.vphi_key,
                ["vphi", "v_phi", "vx3", "u3", "v3", "vel3"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "v_phi",
            )
            vz_key, vz_3d = _load_optional_cube(
                ds_map,
                args.vz_key,
                ["vz", "v_z", "vx2", "u2", "v2", "vel2"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "v_z",
            )
            br_key, br_3d = _load_optional_cube(
                ds_map,
                args.br_key,
                ["Br", "B_r", "B1", "bx1", "b1"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "B_r",
            )
            bphi_key, bphi_3d = _load_optional_cube(
                ds_map,
                args.bphi_key,
                ["Bphi", "B_phi", "B3", "bx3", "b3"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "B_phi",
            )
            bz_key, bz_3d = _load_optional_cube(
                ds_map,
                args.bz_key,
                ["Bz", "B_z", "B2", "bx2", "b2"],
                nr_src,
                nth_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "B_z",
            )

            vr_3d = np.zeros_like(rho_3d) if vr_3d is None else vr_3d
            vphi_3d = np.zeros_like(rho_3d) if vphi_3d is None else vphi_3d
            vz_3d = np.zeros_like(rho_3d) if vz_3d is None else vz_3d
            if br_3d is None and bphi_3d is None and bz_3d is None:
                if exact_electron_requested:
                    raise ValueError(f"{EHT_RBETA_MODEL} requires imported, non-synthetic HARM B primitives")
                if not args.allow_synthetic_b:
                    raise ValueError(
                        "magnetic datasets are missing (Br/Bphi/Bz). "
                        "Provide physically consistent B fields, or pass --allow-synthetic-b explicitly."
                    )
                synthetic_b = True
                b_eq = np.sqrt(np.maximum(np.maximum(rho_3d, 1e-30) * np.maximum(thetae_3d, 1e-8), 1e-20))
                br_3d = 0.02 * b_eq
                bphi_3d = 0.35 * b_eq
                bz_3d = 0.06 * b_eq
            else:
                br_3d = np.zeros_like(rho_3d) if br_3d is None else br_3d
                bphi_3d = np.zeros_like(rho_3d) if bphi_3d is None else bphi_3d
                bz_3d = np.zeros_like(rho_3d) if bz_3d is None else bz_3d

            exact_vector_applied = False
            if source_format.get("type") == "primitive_prims" and primitive_vector_mode == "exact-harm-utilde-ct-b":
                if synthetic_b:
                    if args.primitive_vector_mode == "exact":
                        raise ValueError("exact HARM primitive vector transform rejects synthetic magnetic fields")
                    primitive_vector_mode = "diagnostic"
                    primitive_vector_warnings.append(
                        "exact primitive vector transform rejects synthetic magnetic fields; using diagnostic fallback"
                    )
                    source_format["vectorTransformScientific"] = False
                elif not source_postprocess_modified:
                    # Preserve U1/U2/U3 and B1/B2/B3 in their native coordinate
                    # basis.  The strict path applies one common native-grid
                    # query first and reconstructs u^mu, b^mu and local frame
                    # components only at the target cell.  This prevents
                    # interpolation from mixing derived vectors expressed in
                    # different source-cell bases.
                    native_postinterp_pending = True
                    primitive_vector_stats = {
                        "mode": "pending-native-post-interpolation-closure",
                        "closureSchema": NATIVE_POSTINTERP_CLOSURE_SCHEMA,
                    }
                    source_format["vectorTransformScientific"] = False
                else:
                    try:
                        transformed_velocity, transformed_b, primitive_vector_stats = _harm_primitive_vectors_to_renderer(
                            h5,
                            str(source_format.get("coordinates", "")),
                            float(source_format.get("spin", 0.0)),
                            vr_3d,
                            vz_3d,
                            vphi_3d,
                            br_3d,
                            bz_3d,
                            bphi_3d,
                        )
                    except ValueError as exc:
                        if args.primitive_vector_mode == "exact":
                            raise
                        primitive_vector_mode = "diagnostic"
                        primitive_vector_warnings.append(
                            "exact primitive vector auto-detection was rejected; diagnostic fallback: "
                            + str(exc)
                        )
                        source_format["vectorTransformScientific"] = False
                    else:
                        vr_3d, vphi_3d, vz_3d = transformed_velocity
                        br_3d, bphi_3d, bz_3d = transformed_b
                        velocity_modes["vr"] = "normal-observer-orthonormal-cylindrical-beta"
                        velocity_modes["vphi"] = "normal-observer-orthonormal-cylindrical-beta"
                        velocity_modes["vz"] = "normal-observer-orthonormal-cylindrical-beta"
                        source_format["vectorTransformScientific"] = True
                        source_format["velocityInterpretation"] = primitive_vector_stats["velocityOutput"]
                        source_format["magneticInterpretation"] = primitive_vector_stats["magneticOutput"]
                        exact_vector_applied = True
            if native_postinterp_pending:
                pass
            elif exact_vector_applied:
                pass
            elif (
                source_format.get("type") == "primitive_prims"
                and args.velocity_mode == "auto"
                and u0_3d is None
            ):
                vr_3d, vphi_3d, vz_3d = _primitive_ks_u_to_cylindrical_beta(
                    vr_3d,
                    vz_3d,
                    vphi_3d,
                    np.asarray(r, dtype=np.float64),
                    np.asarray(theta, dtype=np.float64),
                    float(source_format.get("spin", 0.0)),
                )
                velocity_modes["vr"] = "diagnostic-native-components-as-ks-cylindrical-proxy"
                velocity_modes["vphi"] = "diagnostic-native-components-as-ks-cylindrical-proxy"
                velocity_modes["vz"] = "diagnostic-native-components-as-ks-cylindrical-proxy"
            else:
                vr_3d, velocity_modes["vr"] = _velocity_to_beta(vr_3d, u0_3d, vr_key, args.velocity_mode, "v_r")
                vphi_3d, velocity_modes["vphi"] = _velocity_to_beta(vphi_3d, u0_3d, vphi_key, args.velocity_mode, "v_phi")
                vz_3d, velocity_modes["vz"] = _velocity_to_beta(vz_3d, u0_3d, vz_key, args.velocity_mode, "v_z")

            if exact_electron_requested:
                if native_postinterp_pending:
                    thetae_prescription = {
                        "type": "pending_exact_eht_rbeta_v1_after_primitive_interpolation",
                        "requestedModel": EHT_RBETA_MODEL,
                    }
                elif not exact_vector_applied or not source_format.get("vectorTransformScientific", False):
                    raise ValueError(
                        f"{EHT_RBETA_MODEL} requires source-faithful exact HARM utilde/CT-B primitive vectors"
                    )
                elif synthetic_b:
                    raise ValueError(f"{EHT_RBETA_MODEL} forbids synthetic magnetic fields")
                elif source_postprocess_modified:
                    raise ValueError(
                        f"{EHT_RBETA_MODEL} forbids phi contrast and residual smoothing of source fields"
                    )
                else:
                    assert u_3d is not None
                    assert args.adiabatic_gamma is not None
                    thetae_3d, electron_stats = _thetae_from_eht_rbeta_v1(
                        u_3d,
                        rho_3d,
                        br_3d,
                        bphi_3d,
                        bz_3d,
                        float(args.adiabatic_gamma),
                        float(args.electron_r_low),
                        float(args.electron_r_high),
                    )
                    thetae_prescription = _eht_rbeta_prescription_metadata(
                        electron_gamma_metadata,
                        float(args.electron_r_low),
                        float(args.electron_r_high),
                        electron_inputs_explicit,
                        electron_stats,
                    )
            elif thetae_from_u_3d and u_3d is not None:
                electron_model = _electron_model_name(args.electron_model, not synthetic_b)
                if native_postinterp_pending:
                    thetae_prescription = {
                        "type": "pending_electron_closure_after_primitive_interpolation",
                        "requestedModel": args.electron_model,
                        "resolvedModel": electron_model,
                    }
                elif electron_model == "r-beta" and not synthetic_b:
                    thetae_3d, electron_stats = _thetae_from_rbeta_prescription(
                        u_3d,
                        rho_3d,
                        br_3d,
                        bphi_3d,
                        bz_3d,
                        args.u_to_thetae,
                        args.adiabatic_gamma,
                        args.electron_r_low,
                        args.electron_r_high,
                    )
                    thetae_prescription = {
                        "type": "r_beta_electron_temperature",
                        "description": (
                            "thetae = (u_to_thetae * u/rho) / (Ti/Te), "
                            "Ti/Te=(R_low + R_high*beta^2)/(1+beta^2), "
                            "beta=p_gas/(B^2/2) using imported primitive B as a code-unit proxy"
                        ),
                        "requestedModel": args.electron_model,
                        "resolvedModel": electron_model,
                        "rLow": float(args.electron_r_low),
                        "rHigh": float(args.electron_r_high),
                        "adiabaticGamma": float(args.adiabatic_gamma),
                        "stats": electron_stats,
                    }
                else:
                    thetae_prescription.update({
                        "requestedModel": args.electron_model,
                        "resolvedModel": electron_model,
                        "note": "single-temperature u/rho used because B fields are unavailable or model was requested",
                    })

            phi_filter_active = (
                abs(args.phi_contrast - 1.0) >= 1e-12
                or args.phi_residual_smooth > 0.0
                or args.rz_residual_smooth > 0.0
            )
            if phi_filter_active and source_format.get("vectorTransformScientific", False):
                vector_postprocess_modified = True
                primitive_vector_warnings.append(
                    "phi contrast/residual smoothing modifies exact source vectors after tetrad conversion; "
                    "stored vectors remain in the declared basis but are diagnostic, not source-faithful"
                )
            if phi_filter_active:
                rho_3d = _amplify_phi_deviation_positive(
                    rho_3d,
                    args.phi_contrast,
                    2,
                    1e-30,
                    args.phi_contrast_max_ratio,
                    args.phi_residual_smooth,
                    args.phi_residual_smooth_passes,
                    args.rz_residual_smooth,
                    args.rz_residual_smooth_passes,
                )
                thetae_3d = _amplify_phi_deviation_positive(
                    thetae_3d,
                    args.phi_contrast,
                    2,
                    1e-8,
                    args.phi_contrast_max_ratio,
                    args.phi_residual_smooth,
                    args.phi_residual_smooth_passes,
                    args.rz_residual_smooth,
                    args.rz_residual_smooth_passes,
                )
                if pressure_3d is not None:
                    pressure_3d = _amplify_phi_deviation_positive(
                        pressure_3d,
                        args.phi_contrast,
                        2,
                        0.0,
                        args.phi_contrast_max_ratio,
                        args.phi_residual_smooth,
                        args.phi_residual_smooth_passes,
                        args.rz_residual_smooth,
                        args.rz_residual_smooth_passes,
                    )
                if bsq_3d is not None:
                    bsq_3d = _amplify_phi_deviation_positive(
                        bsq_3d,
                        args.phi_contrast,
                        2,
                        0.0,
                        args.phi_contrast_max_ratio,
                        args.phi_residual_smooth,
                        args.phi_residual_smooth_passes,
                        args.rz_residual_smooth,
                        args.rz_residual_smooth_passes,
                    )
                if sigma_3d is not None:
                    sigma_3d = _amplify_phi_deviation_positive(
                        sigma_3d,
                        args.phi_contrast,
                        2,
                        0.0,
                        args.phi_contrast_max_ratio,
                        args.phi_residual_smooth,
                        args.phi_residual_smooth_passes,
                        args.rz_residual_smooth,
                        args.rz_residual_smooth_passes,
                    )
                vr_3d = _amplify_phi_deviation_linear(
                    vr_3d, args.phi_contrast, 2, 0.999, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )
                vphi_3d = _amplify_phi_deviation_linear(
                    vphi_3d, args.phi_contrast, 2, 0.999, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )
                vz_3d = _amplify_phi_deviation_linear(
                    vz_3d, args.phi_contrast, 2, 0.999, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )
                br_3d = _amplify_phi_deviation_linear(
                    br_3d, args.phi_contrast, 2, None, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )
                bphi_3d = _amplify_phi_deviation_linear(
                    bphi_3d, args.phi_contrast, 2, None, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )
                bz_3d = _amplify_phi_deviation_linear(
                    bz_3d, args.phi_contrast, 2, None, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )

            r_norm_src = np.asarray(r, dtype=np.float64) * r_to_rs
            src_r_min = float(np.nanmin(r_norm_src))
            src_r_max = float(np.nanmax(r_norm_src))
            r_min = src_r_min if args.r_min <= 0.0 else float(args.r_min)
            bl_inner_crop: Dict[str, object] = {}
            if ks_to_bl_spin is not None:
                horizon_norm = _kerr_outer_horizon_radius(ks_to_bl_spin) * r_to_rs
                valid_source_radii = r_norm_src[r_norm_src > horizon_norm]
                if valid_source_radii.size == 0:
                    raise ValueError(
                        "spherical-KS snapshot has no source-radius center outside the Kerr horizon"
                    )
                first_bl_source_radius = float(np.min(valid_source_radii))
                if args.r_min > 0.0 and not (r_min > horizon_norm):
                    raise ValueError(
                        "explicit output r-min is outside the KS->BL azimuth domain: "
                        f"r_min/r_s={r_min:.17g} must exceed r_+/r_s={horizon_norm:.17g}"
                    )
                if args.r_min <= 0.0 and not (r_min > horizon_norm):
                    r_min = first_bl_source_radius
                    bl_inner_crop = {
                        "preBoyerLindquistDomainRMin": src_r_min,
                        "boyerLindquistDomainRMin": r_min,
                        "horizonRadiusNormalized": horizon_norm,
                        "innerCropReason": (
                            "automatic default crop to first imported radial center with r_M>r_+; "
                            "Boyer-Lindquist phi is rejected at/inside the horizon"
                        ),
                    }
            if args.r_max <= 0.0:
                if native_postinterp_pending:
                    # A strict native lane must not choose its physical domain
                    # from a coordinate-basis |B| or a pending Theta_e
                    # placeholder.  Begin with imported cell-center support;
                    # the spherical-domain containment crop below is purely
                    # geometric and independent of emissivity.
                    r_max = src_r_max
                    radial_range = {
                        "mode": "native-source-cell-center-support",
                        "sourceRMax": src_r_max,
                        "selectedRMax": r_max,
                    }
                else:
                    bmag_3d = np.sqrt(br_3d * br_3d + bphi_3d * bphi_3d + bz_3d * bz_3d)
                    r_max, radial_range = _emissive_auto_r_max(
                        r_norm_src, rho_3d, thetae_3d, bmag_3d, source_format
                    )
            else:
                r_max = float(args.r_max)
                radial_range = {"mode": "explicit", "sourceRMax": src_r_max, "selectedRMax": r_max}
            radial_range.update(bl_inner_crop)
            if native_postinterp_pending or exact_electron_requested:
                if args.z_max >= src_r_max:
                    raise ValueError(
                        "strict native target z_max extends beyond the imported spherical "
                        "cell-center radial domain"
                    )
                domain_safe_r_max = float(np.nextafter(
                    np.sqrt(src_r_max * src_r_max - args.z_max * args.z_max),
                    -np.inf,
                ))
                if r_max > domain_safe_r_max:
                    radial_range["preExactDomainRMax"] = float(r_max)
                    radial_range["exactDomainSafeRMax"] = domain_safe_r_max
                    radial_range["mode"] = str(radial_range.get("mode", "auto")) + "-native-domain-crop"
                    r_max = domain_safe_r_max
                    radial_range["selectedRMax"] = r_max
            if not (r_max > r_min):
                raise ValueError(f"invalid radial range: r_min={r_min}, r_max={r_max}")
            r_dst = _warped_radial_grid(r_min, r_max, args.nr, args.r_warp)
            z_dst = np.linspace(-args.z_max, args.z_max, args.nz, dtype=np.float64)

            azimuth_sample_kwargs: Dict[str, object] = {}
            if ks_to_bl_spin is not None:
                if native_phi_startx3 is None or native_phi_dx3 is None:
                    raise ValueError("spherical-KS native mapping is missing validated x3 metadata")
                azimuth_sample_kwargs = {
                    "ks_to_bl_spin": ks_to_bl_spin,
                    "target_radius_to_m": float(1.0 / r_to_rs),
                    "source_phi_startx3": native_phi_startx3,
                    "source_phi_dx3": native_phi_dx3,
                }

            native_query_plan: Optional[Dict[str, object]] = None
            if native_postinterp_pending:
                if (
                    ks_to_bl_spin is None
                    or azimuth_mapping.get("applied") is not True
                    or source_postprocess_modified
                    or synthetic_b
                ):
                    raise ValueError(
                        "native post-interpolation closure requires an unfiltered, imported "
                        "spherical-KS HARM primitive dump with resolved signed spin"
                    )
                source_shape = tuple(int(v) for v in rho_3d.shape)
                native_query_plan = _build_native_harm_rphiz_query_plan(
                    h5,
                    str(source_format.get("coordinates", "")),
                    ks_to_bl_spin,
                    source_shape,
                    r_norm_src,
                    r_to_rs,
                    r_dst,
                    z_dst,
                    args.nphi,
                )
                # The exact lane rejects invalid primitive values rather than
                # inserting a boundary floor before interpolation.
                rho_dst = _sample_native_harm_primitive_with_plan(rho_3d, native_query_plan)
                u_dst = (
                    _sample_native_harm_primitive_with_plan(u_3d, native_query_plan)
                    if u_3d is not None else None
                )
                u1_dst = _sample_native_harm_primitive_with_plan(vr_3d, native_query_plan)
                u2_dst = _sample_native_harm_primitive_with_plan(vz_3d, native_query_plan)
                u3_dst = _sample_native_harm_primitive_with_plan(vphi_3d, native_query_plan)
                b1_dst = _sample_native_harm_primitive_with_plan(br_3d, native_query_plan)
                b2_dst = _sample_native_harm_primitive_with_plan(bz_3d, native_query_plan)
                b3_dst = _sample_native_harm_primitive_with_plan(bphi_3d, native_query_plan)
                if np.any(~np.isfinite(rho_dst)) or np.any(rho_dst <= 0.0):
                    raise ValueError("native post-interpolation closure requires rho>0 in every target cell")
                transformed_velocity, transformed_b, primitive_vector_stats = (
                    _harm_post_interpolation_closure_to_renderer(
                        h5,
                        str(source_format.get("coordinates", "")),
                        ks_to_bl_spin,
                        native_query_plan,
                        u1_dst,
                        u2_dst,
                        u3_dst,
                        b1_dst,
                        b2_dst,
                        b3_dst,
                    )
                )
                vr_dst, vphi_dst, vz_dst = transformed_velocity
                br_dst, bphi_dst, bz_dst = transformed_b
                exact_vector_applied = True
                native_postinterp_pending = False
                source_format["vectorTransformScientific"] = True
                source_format["velocityInterpretation"] = primitive_vector_stats["velocityOutput"]
                source_format["magneticInterpretation"] = primitive_vector_stats["magneticOutput"]
                source_format["vectorClosureOrder"] = "native-primitives-first-then-target-closure"
                source_format["derivedVectorFieldsInterpolated"] = False
                velocity_modes["vr"] = "normal-observer-orthonormal-cylindrical-beta"
                velocity_modes["vphi"] = "normal-observer-orthonormal-cylindrical-beta"
                velocity_modes["vz"] = "normal-observer-orthonormal-cylindrical-beta"

                electron_closure_after_interpolation = False
                if exact_electron_requested:
                    if u_dst is None or args.adiabatic_gamma is None:
                        raise ValueError(f"{EHT_RBETA_MODEL} requires imported u and resolved gamma")
                    thetae_dst, electron_stats = _thetae_from_eht_rbeta_v1(
                        u_dst,
                        rho_dst,
                        br_dst,
                        bphi_dst,
                        bz_dst,
                        float(args.adiabatic_gamma),
                        float(args.electron_r_low),
                        float(args.electron_r_high),
                    )
                    thetae_prescription = _eht_rbeta_prescription_metadata(
                        electron_gamma_metadata,
                        float(args.electron_r_low),
                        float(args.electron_r_high),
                        electron_inputs_explicit,
                        electron_stats,
                    )
                    electron_closure_after_interpolation = True
                    exact_resampling_validation = _validate_eht_rbeta_resampling(
                        rho_dst, thetae_dst
                    )
                elif thetae_key is not None:
                    thetae_dst = _sample_native_harm_primitive_with_plan(
                        thetae_3d, native_query_plan
                    )
                    if np.any(~np.isfinite(thetae_dst)) or np.any(thetae_dst <= 0.0):
                        raise ValueError("imported thetae must remain finite and positive after interpolation")
                elif u_dst is not None:
                    electron_model = _electron_model_name(args.electron_model, True)
                    if electron_model == "r-beta":
                        thetae_dst, electron_stats = _thetae_from_rbeta_prescription(
                            u_dst,
                            rho_dst,
                            br_dst,
                            bphi_dst,
                            bz_dst,
                            float(args.u_to_thetae),
                            float(args.adiabatic_gamma),
                            float(args.electron_r_low),
                            float(args.electron_r_high),
                        )
                        thetae_prescription = {
                            "type": "r_beta_electron_temperature",
                            "requestedModel": args.electron_model,
                            "resolvedModel": electron_model,
                            "evaluationOrder": "after common native primitive interpolation",
                            "rLow": float(args.electron_r_low),
                            "rHigh": float(args.electron_r_high),
                            "adiabaticGamma": float(args.adiabatic_gamma),
                            "stats": electron_stats,
                        }
                    else:
                        thetae_dst = _thetae_from_energy_density(
                            u_dst, rho_dst, float(args.u_to_thetae)
                        )
                        thetae_prescription = {
                            "type": "u_over_rho",
                            "requestedModel": args.electron_model,
                            "resolvedModel": electron_model,
                            "evaluationOrder": "after common native primitive interpolation",
                        }
                    electron_closure_after_interpolation = True
                else:
                    thetae_dst = np.full(rho_dst.shape, 0.08, dtype=np.float64)
                    thetae_prescription = {
                        "type": "constant_floor",
                        "description": "diagnostic thetae fallback constant 0.08",
                        "evaluationOrder": "after common native primitive interpolation",
                    }

                native_postinterp_closure = {
                    "schema": NATIVE_POSTINTERP_CLOSURE_SCHEMA,
                    "applied": True,
                    "validated": True,
                    "chart": str(source_format.get("coordinates", "")),
                    "sourceBasis": "HARM native coordinate-basis cell-center primitives",
                    "primitiveInputs": ["rho", "u", "U1", "U2", "U3", "B1", "B2", "B3"],
                    "query": NATIVE_POSTINTERP_QUERY,
                    "queryPlanSHA256": native_query_plan["queryPlanSHA256"],
                    "sameQueryCoordinatesAndWeightsForAllPrimitives": True,
                    "derivedFieldsInterpolated": False,
                    "metricAndJacobianReconstructedAtTarget": True,
                    "fourVelocityNormalizedAfterInterpolation": True,
                    "magneticFourVectorReconstructedAfterInterpolation": True,
                    "electronClosureAfterInterpolation": electron_closure_after_interpolation,
                    "storedFrame": NATIVE_POSTINTERP_STORED_FRAME,
                    "ksToBLVectorBasisInvariantAudit": True,
                    "sourcePhiCellCenters": "x3_k=startx3+(k+1/2)dx3",
                    "sourcePhiStartx3": native_query_plan["startx3"],
                    "sourcePhiDx3": native_query_plan["dx3"],
                    "sourceCellCenterOffsetApplied": True,
                    "thetaInverseMaxAbsResidual": native_query_plan["thetaInverseMaxAbsResidual"],
                    "filteringApplied": False,
                    "contrastApplied": False,
                    "diagnostics": primitive_vector_stats,
                    "fullVerticalDomainPreserved": False,
                    "slowLightValidated": False,
                    "fullNativeFMKSSnapshotParityClaim": False,
                    "scientificPromotion": False,
                    "limitations": [
                        "finite cylindrical R-phi-z target crop omits source polar/vertical extent",
                        "one frozen fast-light snapshot; source coordinate time is not transformed",
                        "no independent full-image IPOLE/Blacklight equality from this gate",
                    ],
                }
                azimuth_mapping["interpolation"] = NATIVE_POSTINTERP_QUERY
            elif exact_electron_requested:
                if ks_to_bl_spin is None or azimuth_mapping.get("applied") is not True:
                    raise ValueError(
                        f"{EHT_RBETA_MODEL} requires proven spherical-KS phi_KS to "
                        "Boyer-Lindquist phi_BL position mapping"
                    )
                rho_dst = _sample_cube_to_rphiz(
                    rho_3d, r_norm_src, theta, r_dst, z_dst, args.nphi,
                    **azimuth_sample_kwargs,
                )
                thetae_dst = _sample_cube_to_rphiz(
                    thetae_3d, r_norm_src, theta, r_dst, z_dst, args.nphi,
                    **azimuth_sample_kwargs,
                )
                exact_resampling_validation = _validate_eht_rbeta_resampling(rho_dst, thetae_dst)
            else:
                rho_dst = _sample_cube_to_rphiz(
                    np.maximum(rho_3d, 1e-30), r_norm_src, theta, r_dst, z_dst,
                    args.nphi, **azimuth_sample_kwargs,
                )
                thetae_dst = _sample_cube_to_rphiz(
                    np.maximum(thetae_3d, 1e-8), r_norm_src, theta, r_dst, z_dst,
                    args.nphi, **azimuth_sample_kwargs,
                )
            if native_query_plan is None:
                vr_dst = _sample_cube_to_rphiz(
                    vr_3d, r_norm_src, theta, r_dst, z_dst, args.nphi, **azimuth_sample_kwargs,
                )
                vphi_dst = _sample_cube_to_rphiz(
                    vphi_3d, r_norm_src, theta, r_dst, z_dst, args.nphi, **azimuth_sample_kwargs,
                )
                vz_dst = _sample_cube_to_rphiz(
                    vz_3d, r_norm_src, theta, r_dst, z_dst, args.nphi, **azimuth_sample_kwargs,
                )
                br_dst = _sample_cube_to_rphiz(
                    br_3d, r_norm_src, theta, r_dst, z_dst, args.nphi, **azimuth_sample_kwargs,
                )
                bphi_dst = _sample_cube_to_rphiz(
                    bphi_3d, r_norm_src, theta, r_dst, z_dst, args.nphi, **azimuth_sample_kwargs,
                )
                bz_dst = _sample_cube_to_rphiz(
                    bz_3d, r_norm_src, theta, r_dst, z_dst, args.nphi, **azimuth_sample_kwargs,
                )

            if pressure_3d is not None:
                pressure_dst = (
                    _sample_native_harm_primitive_with_plan(pressure_3d, native_query_plan)
                    if native_query_plan is not None
                    else _sample_cube_to_rphiz(
                        np.maximum(pressure_3d, 0.0), r_norm_src, theta, r_dst, z_dst,
                        args.nphi, **azimuth_sample_kwargs,
                    )
                )
                sidecar_stats["pressure"] = _finite_stats(pressure_dst)
                consistency_stats["thetae_vs_pressure_over_rho"] = _finite_stats(
                    thetae_dst / np.maximum(pressure_dst / np.maximum(rho_dst, 1e-30), 1e-30)
                )
            if bsq_3d is not None:
                bsq_dst = (
                    _sample_native_harm_primitive_with_plan(bsq_3d, native_query_plan)
                    if native_query_plan is not None
                    else _sample_cube_to_rphiz(
                        np.maximum(bsq_3d, 0.0), r_norm_src, theta, r_dst, z_dst,
                        args.nphi, **azimuth_sample_kwargs,
                    )
                )
                sidecar_stats["bsq"] = _finite_stats(bsq_dst)
            if sigma_3d is not None:
                sigma_dst = (
                    _sample_native_harm_primitive_with_plan(sigma_3d, native_query_plan)
                    if native_query_plan is not None
                    else _sample_cube_to_rphiz(
                        np.maximum(sigma_3d, 0.0), r_norm_src, theta, r_dst, z_dst,
                        args.nphi, **azimuth_sample_kwargs,
                    )
                )
                sidecar_stats["sigma"] = _finite_stats(sigma_dst)

            vol0 = np.zeros((args.nz, args.nphi, args.nr, 4), dtype=np.float32)
            vol1 = np.zeros((args.nz, args.nphi, args.nr, 4), dtype=np.float32)
            if exact_electron_requested:
                vol0[:, :, :, 0] = np.log(rho_dst).astype(np.float32)
                vol0[:, :, :, 1] = np.log(thetae_dst).astype(np.float32)
            else:
                vol0[:, :, :, 0] = np.log(np.maximum(rho_dst, 1e-30)).astype(np.float32)
                vol0[:, :, :, 1] = np.log(np.maximum(thetae_dst, 1e-8)).astype(np.float32)
            if native_query_plan is not None:
                # The target closure already proved the encoded vector norm is
                # finite and subluminal.  A component clamp here would silently
                # change a valid four-velocity and break the invariant ledger.
                vol0[:, :, :, 2] = vr_dst.astype(np.float32)
                vol0[:, :, :, 3] = vphi_dst.astype(np.float32)
                vol1[:, :, :, 0] = vz_dst.astype(np.float32)
            else:
                vol0[:, :, :, 2] = np.clip(vr_dst, -0.999, 0.999).astype(np.float32)
                vol0[:, :, :, 3] = np.clip(vphi_dst, -0.999, 0.999).astype(np.float32)
                vol1[:, :, :, 0] = np.clip(vz_dst, -0.999, 0.999).astype(np.float32)
            vol1[:, :, :, 1] = br_dst.astype(np.float32)
            vol1[:, :, :, 2] = bphi_dst.astype(np.float32)
            vol1[:, :, :, 3] = bz_dst.astype(np.float32)

        else:
            if exact_electron_requested:
                raise ValueError(
                    f"{EHT_RBETA_MODEL} requires native-3d mapping and exact HARM primitive vectors"
                )
            if source_format.get("type") == "primitive_prims" and primitive_vector_mode == "exact-harm-utilde-ct-b":
                if args.primitive_vector_mode == "exact":
                    raise ValueError("exact primitive vector transform requires native-3d mapping")
                primitive_vector_mode = "diagnostic"
                source_format["vectorTransformResolved"] = primitive_vector_mode
                primitive_vector_warnings.append(
                    "native-3d mapping is disabled/unavailable; primitive vectors remain diagnostic"
                )
            rho_2d = _extract_rphi_plane(np.asarray(ds_map[rho_key]), nr_src, nphi_src, args.theta_index, args.theta_average, "rho")

            thetae_key, thetae_2d = _load_optional_plane(
                ds_map,
                args.thetae_key,
                ["thetae", "theta_e", "Thetae", "Theta", "Te", "electron_temp", "temp_e"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "thetae",
            )
            u_key, u_2d = _load_optional_plane(
                ds_map,
                args.u_key,
                ["u", "uu", "internal_energy", "eps", "prs", "press", "pressure"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "u",
            )
            thetae_from_u_2d = thetae_2d is None and u_2d is not None
            if thetae_2d is None:
                if u_2d is None:
                    thetae_2d = np.full((nr_src, nphi_src), 0.08, dtype=np.float64)
                    thetae_prescription = {
                        "type": "constant_floor",
                        "description": "thetae fallback constant 0.08",
                    }
                else:
                    thetae_2d = _thetae_from_energy_density(u_2d, rho_2d, args.u_to_thetae)
                    thetae_prescription = {
                        "type": "u_over_rho",
                        "description": "thetae = u_to_thetae * max(u, floor) / max(rho, floor)",
                    }
            else:
                thetae_prescription = {
                    "type": "dataset",
                    "description": "thetae dataset used directly",
                }

            pressure_key, pressure_2d = _load_optional_plane(
                ds_map,
                args.pressure_key,
                ["p", "press", "pressure", "prs"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "pressure",
            )
            bsq_key, bsq_2d = _load_optional_plane(
                ds_map,
                args.bsq_key,
                ["bsq", "b2", "b_squared", "magnetic_pressure_2"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "bsq",
            )
            sigma_key, sigma_2d = _load_optional_plane(
                ds_map,
                args.sigma_key,
                ["sigma", "magnetization"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "sigma",
            )

            u0_key, u0_2d = _load_optional_plane(
                ds_map,
                args.u0_key,
                ["u0", "ut", "u_t", "ucon0"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "u0",
            )

            vr_key, vr_2d = _load_optional_plane(
                ds_map,
                args.vr_key,
                ["vr", "v_r", "vx1", "u1", "v1", "vel1"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "v_r",
            )
            vphi_key, vphi_2d = _load_optional_plane(
                ds_map,
                args.vphi_key,
                ["vphi", "v_phi", "vx3", "u3", "v3", "vel3"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "v_phi",
            )
            vz_key, vz_2d = _load_optional_plane(
                ds_map,
                args.vz_key,
                ["vz", "v_z", "vx2", "u2", "v2", "vel2"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "v_z",
            )
            br_key, br_2d = _load_optional_plane(
                ds_map,
                args.br_key,
                ["Br", "B_r", "B1", "bx1", "b1"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "B_r",
            )
            bphi_key, bphi_2d = _load_optional_plane(
                ds_map,
                args.bphi_key,
                ["Bphi", "B_phi", "B3", "bx3", "b3"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "B_phi",
            )
            bz_key, bz_2d = _load_optional_plane(
                ds_map,
                args.bz_key,
                ["Bz", "B_z", "B2", "bx2", "b2"],
                nr_src,
                nphi_src,
                args.theta_index,
                args.theta_average,
                "B_z",
            )

            vr_2d = np.zeros_like(rho_2d) if vr_2d is None else vr_2d
            vphi_2d = np.zeros_like(rho_2d) if vphi_2d is None else vphi_2d
            vz_2d = np.zeros_like(rho_2d) if vz_2d is None else vz_2d
            if source_format.get("type") == "primitive_prims" and args.velocity_mode == "auto":
                vr_2d = np.clip(vr_2d, -0.999, 0.999)
                vphi_2d = np.clip(vphi_2d, -0.999, 0.999)
                vz_2d = np.clip(vz_2d, -0.999, 0.999)
                velocity_modes["vr"] = "diagnostic-native-coordinate-component-clipped"
                velocity_modes["vphi"] = "diagnostic-native-coordinate-component-clipped"
                velocity_modes["vz"] = "diagnostic-native-coordinate-component-clipped"
            else:
                vr_2d, velocity_modes["vr"] = _velocity_to_beta(vr_2d, u0_2d, vr_key, args.velocity_mode, "v_r")
                vphi_2d, velocity_modes["vphi"] = _velocity_to_beta(vphi_2d, u0_2d, vphi_key, args.velocity_mode, "v_phi")
                vz_2d, velocity_modes["vz"] = _velocity_to_beta(vz_2d, u0_2d, vz_key, args.velocity_mode, "v_z")
            if br_2d is None and bphi_2d is None and bz_2d is None:
                if not args.allow_synthetic_b:
                    raise ValueError(
                        "magnetic datasets are missing (Br/Bphi/Bz). "
                        "Provide physically consistent B fields, or pass --allow-synthetic-b explicitly."
                    )
                synthetic_b = True
                b_eq = np.sqrt(np.maximum(np.maximum(rho_2d, 1e-30) * np.maximum(thetae_2d, 1e-8), 1e-20))
                br_2d = 0.02 * b_eq
                bphi_2d = 0.35 * b_eq
                bz_2d = 0.06 * b_eq
            else:
                br_2d = np.zeros_like(rho_2d) if br_2d is None else br_2d
                bphi_2d = np.zeros_like(rho_2d) if bphi_2d is None else bphi_2d
                bz_2d = np.zeros_like(rho_2d) if bz_2d is None else bz_2d

            if thetae_from_u_2d and u_2d is not None:
                electron_model = _electron_model_name(args.electron_model, not synthetic_b)
                if electron_model == "r-beta" and not synthetic_b:
                    thetae_2d, electron_stats = _thetae_from_rbeta_prescription(
                        u_2d,
                        rho_2d,
                        br_2d,
                        bphi_2d,
                        bz_2d,
                        args.u_to_thetae,
                        args.adiabatic_gamma,
                        args.electron_r_low,
                        args.electron_r_high,
                    )
                    thetae_prescription = {
                        "type": "r_beta_electron_temperature",
                        "description": (
                            "thetae = (u_to_thetae * u/rho) / (Ti/Te), "
                            "Ti/Te=(R_low + R_high*beta^2)/(1+beta^2), "
                            "beta=p_gas/(B^2/2) using imported primitive B as a code-unit proxy"
                        ),
                        "requestedModel": args.electron_model,
                        "resolvedModel": electron_model,
                        "rLow": float(args.electron_r_low),
                        "rHigh": float(args.electron_r_high),
                        "adiabaticGamma": float(args.adiabatic_gamma),
                        "stats": electron_stats,
                    }
                else:
                    thetae_prescription.update({
                        "requestedModel": args.electron_model,
                        "resolvedModel": electron_model,
                        "note": "single-temperature u/rho used because B fields are unavailable or model was requested",
                    })

            phi_filter_active = (
                abs(args.phi_contrast - 1.0) >= 1e-12
                or args.phi_residual_smooth > 0.0
                or args.rz_residual_smooth > 0.0
            )
            if phi_filter_active:
                rho_2d = _amplify_phi_deviation_positive(
                    rho_2d,
                    args.phi_contrast,
                    1,
                    1e-30,
                    args.phi_contrast_max_ratio,
                    args.phi_residual_smooth,
                    args.phi_residual_smooth_passes,
                    args.rz_residual_smooth,
                    args.rz_residual_smooth_passes,
                )
                thetae_2d = _amplify_phi_deviation_positive(
                    thetae_2d,
                    args.phi_contrast,
                    1,
                    1e-8,
                    args.phi_contrast_max_ratio,
                    args.phi_residual_smooth,
                    args.phi_residual_smooth_passes,
                    args.rz_residual_smooth,
                    args.rz_residual_smooth_passes,
                )
                if pressure_2d is not None:
                    pressure_2d = _amplify_phi_deviation_positive(
                        pressure_2d,
                        args.phi_contrast,
                        1,
                        0.0,
                        args.phi_contrast_max_ratio,
                        args.phi_residual_smooth,
                        args.phi_residual_smooth_passes,
                        args.rz_residual_smooth,
                        args.rz_residual_smooth_passes,
                    )
                if bsq_2d is not None:
                    bsq_2d = _amplify_phi_deviation_positive(
                        bsq_2d,
                        args.phi_contrast,
                        1,
                        0.0,
                        args.phi_contrast_max_ratio,
                        args.phi_residual_smooth,
                        args.phi_residual_smooth_passes,
                        args.rz_residual_smooth,
                        args.rz_residual_smooth_passes,
                    )
                if sigma_2d is not None:
                    sigma_2d = _amplify_phi_deviation_positive(
                        sigma_2d,
                        args.phi_contrast,
                        1,
                        0.0,
                        args.phi_contrast_max_ratio,
                        args.phi_residual_smooth,
                        args.phi_residual_smooth_passes,
                        args.rz_residual_smooth,
                        args.rz_residual_smooth_passes,
                    )
                vr_2d = _amplify_phi_deviation_linear(
                    vr_2d, args.phi_contrast, 1, 0.999, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )
                vphi_2d = _amplify_phi_deviation_linear(
                    vphi_2d, args.phi_contrast, 1, 0.999, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )
                vz_2d = _amplify_phi_deviation_linear(
                    vz_2d, args.phi_contrast, 1, 0.999, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )
                br_2d = _amplify_phi_deviation_linear(
                    br_2d, args.phi_contrast, 1, None, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )
                bphi_2d = _amplify_phi_deviation_linear(
                    bphi_2d, args.phi_contrast, 1, None, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )
                bz_2d = _amplify_phi_deviation_linear(
                    bz_2d, args.phi_contrast, 1, None, args.phi_residual_smooth,
                    args.phi_residual_smooth_passes, args.rz_residual_smooth,
                    args.rz_residual_smooth_passes
                )

            r_norm_src = np.asarray(r, dtype=np.float64) * r_to_rs
            src_r_min = float(np.nanmin(r_norm_src))
            src_r_max = float(np.nanmax(r_norm_src))
            r_min = src_r_min if args.r_min <= 0.0 else float(args.r_min)
            if args.r_max <= 0.0:
                bmag_2d = np.sqrt(br_2d * br_2d + bphi_2d * bphi_2d + bz_2d * bz_2d)
                r_max, radial_range = _emissive_auto_r_max(r_norm_src, rho_2d, thetae_2d, bmag_2d, source_format)
            else:
                r_max = float(args.r_max)
                radial_range = {"mode": "explicit", "sourceRMax": src_r_max, "selectedRMax": r_max}
            if not (r_max > r_min):
                raise ValueError(f"invalid radial range: r_min={r_min}, r_max={r_max}")

            r_dst = _warped_radial_grid(r_min, r_max, args.nr, args.r_warp)
            rho_dst = _resample_rphi(np.maximum(rho_2d, 1e-30), r_norm_src, r_dst, args.nphi)
            thetae_dst = _resample_rphi(np.maximum(thetae_2d, 1e-8), r_norm_src, r_dst, args.nphi)
            vr_dst = _resample_rphi(vr_2d, r_norm_src, r_dst, args.nphi)
            vphi_dst = _resample_rphi(vphi_2d, r_norm_src, r_dst, args.nphi)
            vz_dst = _resample_rphi(vz_2d, r_norm_src, r_dst, args.nphi)
            br_dst = _resample_rphi(br_2d, r_norm_src, r_dst, args.nphi)
            bphi_dst = _resample_rphi(bphi_2d, r_norm_src, r_dst, args.nphi)
            bz_dst = _resample_rphi(bz_2d, r_norm_src, r_dst, args.nphi)

            if pressure_2d is not None:
                pressure_dst = _resample_rphi(np.maximum(pressure_2d, 0.0), r_norm_src, r_dst, args.nphi)
                sidecar_stats["pressure"] = _finite_stats(pressure_dst)
                consistency_stats["thetae_vs_pressure_over_rho"] = _finite_stats(
                    thetae_dst / np.maximum(pressure_dst / np.maximum(rho_dst, 1e-30), 1e-30)
                )
            if bsq_2d is not None:
                sidecar_stats["bsq"] = _finite_stats(_resample_rphi(np.maximum(bsq_2d, 0.0), r_norm_src, r_dst, args.nphi))
            if sigma_2d is not None:
                sidecar_stats["sigma"] = _finite_stats(_resample_rphi(np.maximum(sigma_2d, 0.0), r_norm_src, r_dst, args.nphi))

            z = np.linspace(-args.z_max, args.z_max, args.nz, dtype=np.float64)
            z01 = np.clip(np.abs(z) / max(args.z_max, 1e-12), 0.0, 1.0)
            dens_scale = np.exp(-np.power(z01 / max(args.vertical_density_scale, 1e-3), 2.0))
            thetae_scale = 1.0 - np.clip(args.vertical_thetae_drop, 0.0, 0.95) * np.power(z01, 1.15)
            vphi_scale = 1.0 - np.clip(args.vertical_vphi_drop, 0.0, 0.95) * np.power(z01, 1.3)
            vel_scale = np.exp(-np.power(z01 / max(args.vertical_vel_scale, 1e-3), 2.0))
            b_scale = np.exp(-np.power(z01 / max(args.vertical_b_scale, 1e-3), 2.0))

            thetae_scale = np.clip(thetae_scale, 0.05, 4.0)
            vphi_scale = np.clip(vphi_scale, 0.05, 4.0)
            vel_scale = np.clip(vel_scale, 0.0, 1.0)
            b_scale = np.clip(b_scale, 0.0, 1.0)

            vol0 = np.zeros((args.nz, args.nphi, args.nr, 4), dtype=np.float32)
            vol1 = np.zeros((args.nz, args.nphi, args.nr, 4), dtype=np.float32)
            for k, z_val in enumerate(z):
                rho_k = np.maximum(rho_dst * dens_scale[k], 1e-30)
                thetae_k = np.maximum(thetae_dst * thetae_scale[k], 1e-8)
                vr_k = vr_dst * vel_scale[k]
                vphi_k = vphi_dst * vphi_scale[k]
                vz_k = vz_dst * vel_scale[k] + 0.02 * (z_val / max(args.z_max, 1e-9))
                br_k = br_dst * b_scale[k]
                bphi_k = bphi_dst * b_scale[k]
                bz_k = bz_dst * (0.88 + 0.12 * (1.0 - z01[k]))

                vol0[k, :, :, 0] = np.log(rho_k).T.astype(np.float32)
                vol0[k, :, :, 1] = np.log(thetae_k).T.astype(np.float32)
                vol0[k, :, :, 2] = np.clip(vr_k.T, -0.999, 0.999).astype(np.float32)
                vol0[k, :, :, 3] = np.clip(vphi_k.T, -0.999, 0.999).astype(np.float32)
                vol1[k, :, :, 0] = np.clip(vz_k.T, -0.999, 0.999).astype(np.float32)
                vol1[k, :, :, 1] = br_k.T.astype(np.float32)
                vol1[k, :, :, 2] = bphi_k.T.astype(np.float32)
                vol1[k, :, :, 3] = bz_k.T.astype(np.float32)

    if ks_to_bl_spin is not None and not use_native_3d:
        azimuth_mapping = {
            "schema": KS_BL_AZIMUTH_SCHEMA,
            "applied": False,
            "reason": (
                "identified spherical-KS input used the legacy 2D fallback; the required "
                "radius-dependent phi_KS->phi_BL map was not applied"
            ),
            "sourceCoordinate": "spherical ingoing Kerr-Schild phi_KS=x3",
            "outputTextureAzimuth": "unconverted phi_KS diagnostic",
            "fastLightFrozenSnapshotPositionMapping": False,
            "slowLightValidated": False,
        }
    elif azimuth_mapping.get("applied") is True:
        source_shape = source_format.get("shape")
        if not (
            isinstance(source_shape, list)
            and len(source_shape) == 3
            and int(source_shape[2]) >= 2
        ):
            raise ValueError(
                "KS->BL azimuth metadata requires the imported native source phi-bin count"
            )
        azimuth_mapping.update({
            "sourcePhiBins": int(source_shape[2]),
            "outputPhiBins": int(args.nphi),
            "cylindricalResamplingAndCropUnchanged": True,
            "outputCylindricalDomain": {
                "radialCoordinate": "R/r_s",
                "azimuthCoordinate": "Boyer-Lindquist phi_BL",
                "verticalCoordinate": "z/r_s",
                "rNormMin": float(r_min),
                "rNormMax": float(r_max),
                "zNormMax": float(args.z_max),
            },
            "fullNativeFMKSSnapshotParityClaim": False,
            "nativeFMKSPostInterpolationClosureValidated": bool(
                native_postinterp_closure.get("validated", False)
            ),
            "resamplingLimitation": (
                "the finite cylindrical R-phi-z crop remains and omits native FMKS polar/vertical "
                "extent; primitive-first closure does not prove full-snapshot or slow-light parity"
            ),
        })

    physical_units_v1 = _physical_units_v1(
        requested_mode=args.physical_units,
        black_hole_mass_kg=args.black_hole_mass_kg,
        target_mdot_kg_s=args.target_mdot_kg_s,
        target_mdot_edd=args.target_mdot_edd,
        eddington_efficiency=args.eddington_efficiency,
        mdot_code=args.mdot_code,
        mdot_code_provenance=args.mdot_code_provenance,
        composition_model=args.composition,
        hydrogen_mass_fraction=args.hydrogen_mass_fraction,
        electron_model=args.electron_model,
        electron_r_low=args.electron_r_low,
        electron_r_high=args.electron_r_high,
        u_to_thetae=args.u_to_thetae,
        adiabatic_gamma=args.adiabatic_gamma,
        electron_inputs_explicit=electron_inputs_explicit,
        thetae_prescription=thetae_prescription,
        synthetic_b=bool(synthetic_b),
        direct_density_scale_g_cm3=args.rho0_g_cm3,
        mass_unit_g=args.m_unit_g,
    )
    if args.physical_units == "calibrated" and not physical_units_v1["calibrated"]:
        missing = physical_units_v1.get("missingRequiredInputs", [])
        raise ValueError(
            "calibrated physical units could not be established: " + ", ".join(str(v) for v in missing)
        )

    vol0_path.parent.mkdir(parents=True, exist_ok=True)
    vol1_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.parent.mkdir(parents=True, exist_ok=True)

    vol0.tofile(vol0_path)
    vol1.tofile(vol1_path)
    volume_provenance_v1 = {
        "schema": "grmhdVolumeProvenanceV1",
        "algorithm": "sha256",
        "vol0ByteCount": int(vol0_path.stat().st_size),
        "vol1ByteCount": int(vol1_path.stat().st_size),
        "vol0SHA256": _sha256_file(vol0_path),
        "vol1SHA256": _sha256_file(vol1_path),
        "binding": "hashes cover the exact little-endian float4 files named by vol0/vol1",
    }

    keys = {
        "r": r_key,
        "theta": theta_key_used if theta_key_used is not None else "",
        "phi": phi_key,
        "rho": rho_key,
        "thetae": thetae_key if thetae_key is not None else "",
        "u": u_key if u_key is not None else "",
        "pressure": pressure_key if pressure_key is not None else "",
        "bsq": bsq_key if bsq_key is not None else "",
        "sigma": sigma_key if sigma_key is not None else "",
        "u0": u0_key if u0_key is not None else "",
        "vr": vr_key if vr_key is not None else "",
        "vphi": vphi_key if vphi_key is not None else "",
        "vz": vz_key if vz_key is not None else "",
        "br": br_key if br_key is not None else "",
        "bphi": bphi_key if bphi_key is not None else "",
        "bz": bz_key if bz_key is not None else "",
    }
    rho_stats_field = np.exp(np.clip(vol0[:, :, :, 0], -80.0, 80.0))
    thetae_stats_field = np.exp(np.clip(vol0[:, :, :, 1], -80.0, 80.0))
    beta_stats_field = np.sqrt(vol0[:, :, :, 2] ** 2 + vol0[:, :, :, 3] ** 2 + vol1[:, :, :, 0] ** 2)
    b_stats_field = np.sqrt(vol1[:, :, :, 1] ** 2 + vol1[:, :, :, 2] ** 2 + vol1[:, :, :, 3] ** 2)
    phi_variation_stats = {
        "rho": _phi_variation_stats(rho_stats_field),
        "thetae": _phi_variation_stats(thetae_stats_field),
        "betaMagnitude": _phi_variation_stats(beta_stats_field),
        "bMagnitude": _phi_variation_stats(b_stats_field),
    }
    r_dst_values = _warped_radial_grid(float(r_min), float(r_max), args.nr, args.r_warp)
    z_dst_values = np.linspace(-float(args.z_max), float(args.z_max), args.nz, dtype=np.float64)
    phi_variation_bands = {
        "rho": _phi_variation_band_stats(rho_stats_field, r_dst_values, z_dst_values),
        "thetae": _phi_variation_band_stats(thetae_stats_field, r_dst_values, z_dst_values),
        "betaMagnitude": _phi_variation_band_stats(beta_stats_field, r_dst_values, z_dst_values),
        "bMagnitude": _phi_variation_band_stats(b_stats_field, r_dst_values, z_dst_values),
    }
    suitability = _snapshot_suitability(phi_variation_stats, bool(synthetic_b), bool(use_native_3d))
    if source_format.get("type") == "primitive_prims":
        source_format["vectorTransformResolved"] = primitive_vector_mode
        source_format["vectorTransformWarnings"] = primitive_vector_warnings
        source_format["storedVectorSourceFaithful"] = bool(
            source_format.get("vectorTransformScientific", False) and not vector_postprocess_modified
        )

    meta = {
        "format": "grmhd_dual_float4_v1",
        "r": args.nr,
        "phi": args.nphi,
        "z": args.nz,
        "rNormMin": float(r_min),
        "rNormMax": float(r_max),
        "rNormWarp": float(max(args.r_warp, 1e-6)),
        "radialRange": radial_range,
        "zNormMax": float(args.z_max),
        "vol0": str(vol0_path),
        "vol1": str(vol1_path),
        "vol0Channels": (
            ["log_rho", "log_thetae", "beta_normal_R", "beta_normal_phi"]
            if source_format.get("vectorTransformScientific", False)
            else ["log_rho", "log_thetae", "v_r", "v_phi"]
        ),
        "vol1Channels": (
            ["beta_normal_z", "b_comoving_R", "b_comoving_phi", "b_comoving_z"]
            if source_format.get("vectorTransformScientific", False)
            else ["v_z", "B_r", "B_phi", "B_z"]
        ),
        "source": str(in_path),
        "rToRs": float(r_to_rs),
        "thetaIndex": int(args.theta_index),
        "thetaAverage": bool(args.theta_average),
        "uToThetae": float(args.u_to_thetae) if args.u_to_thetae is not None else None,
        "keys": keys,
        "sourceFormat": source_format,
        "sourceContract": source_contract,
        "sourceAttributes": source_attrs,
        "thetaePrescription": thetae_prescription,
        "ehtRBetaResamplingValidationV1": exact_resampling_validation,
        "physicalUnitsV1": physical_units_v1,
        "volumeProvenanceV1": volume_provenance_v1,
        "velocity": {
            "requestedMode": args.velocity_mode,
            "componentModes": velocity_modes,
            "storedChannels": (
                "dimensionless target-closure beta components; float32 norm revalidated subluminal, no component clamp"
                if native_postinterp_closure.get("validated", False)
                else "dimensionless beta-like components clipped to [-0.999,0.999]"
            ),
            "fourVelocityConversion": (
                "common native primitive interpolation -> target metric-normalized u^mu -> normal-observer orthonormal beta"
                if native_postinterp_closure.get("validated", False)
                else "pinned HARM utilde -> metric-normalized u^mu -> normal-observer orthonormal beta"
                if source_format.get("vectorTransformScientific", False)
                else "u^i/u^0 coordinate 3-velocity approximation when selected"
            ),
            "primitiveVectorTransformScientific": bool(source_format.get("vectorTransformScientific", True)),
            "primitiveVectorWarning": (
                ""
                if source_format.get("vectorTransformScientific", False)
                else "native primitive U^i/B^i lack a complete chart Jacobian and orthonormal tetrad transform; "
                "derived cylindrical vector channels are diagnostic only"
                if source_format.get("type") == "primitive_prims"
                else ""
            ),
        },
        "primitiveVectorTransform": {
            "requested": args.primitive_vector_mode,
            "resolved": primitive_vector_mode,
            "scientificPreprocess": bool(source_format.get("vectorTransformScientific", False)),
            "storedVectorSourceFaithful": bool(
                source_format.get("vectorTransformScientific", False) and not vector_postprocess_modified
            ),
            "postprocessModified": bool(vector_postprocess_modified),
            "warnings": primitive_vector_warnings,
            "details": primitive_vector_stats,
            "referencePins": PRIMITIVE_VECTOR_REFERENCE_PINS if source_format.get("type") == "primitive_prims" else {},
        },
        "sourceFidelity": {
            "requestedPolicy": args.source_fidelity_policy,
            "resolvedPolicy": (
                "source-faithful"
                if not source_postprocess_modified
                else "legacy-filtered"
                if args.source_fidelity_policy == "legacy-filtered"
                else "diagnostic-filtered-surrogate"
            ),
            "sourceFieldsFaithful": bool(not source_postprocess_modified),
            "postprocessModified": bool(source_postprocess_modified),
            "exactPrimitiveClosureAtStoredNodes": bool(
                source_format.get("vectorTransformScientific", False)
            ),
            # The production texture contains already-derived beta/B values.
            # Metal linearly interpolates those stored channels rather than
            # re-interpolating native HARM primitives and closing the state at
            # every ray sample, so external sampled-field identity is false.
            "sampledPrimitiveFieldRepresentationExact": False,
            "sampledPrimitiveFieldRepresentation": (
                "trilinear-sampling-of-derived-output-node-beta-and-b"
            ),
            "definition": (
                "sourceFieldsFaithful means that the coordinate/interpolation bridge applied no "
                "azimuthal contrast amplification and no phi or r-z residual smoothing; it does not "
                "claim physical-unit calibration or covariant radiative transfer. Required native "
                "coordinate transforms, including spherical-KS phi_KS to output BL phi, preserve "
                "source fidelity rather than counting as a source-altering filter"
            ),
        },
        "phiContrast": {
            "factor": float(args.phi_contrast),
            "maxPositiveRatio": float(args.phi_contrast_max_ratio),
            "residualSmooth": float(args.phi_residual_smooth),
            "residualSmoothPasses": int(args.phi_residual_smooth_passes),
            "rzResidualSmooth": float(args.rz_residual_smooth),
            "rzResidualSmoothPasses": int(args.rz_residual_smooth_passes),
            "description": (
                "diagnostic amplification of existing azimuthal deviations around each r-z phi mean; "
                "factor=1 preserves the imported source data unless residual smoothing is enabled; "
                "residualSmooth low-passes the zero-mean phi residual, and rzResidualSmooth low-passes "
                "non-periodic r/z residuals while preserving phi-ring means"
            ),
        },
        "stats": {
            "rho": _finite_stats(rho_stats_field),
            "thetae": _finite_stats(thetae_stats_field),
            "betaMagnitude": _finite_stats(beta_stats_field),
            "bMagnitude": _finite_stats(b_stats_field),
            "phiVariation": phi_variation_stats,
            "phiVariationBands": phi_variation_bands,
            "sidecar": sidecar_stats,
            "consistency": consistency_stats,
        },
        "suitability": suitability,
        "syntheticB": bool(synthetic_b),
        "native3D": bool(use_native_3d),
        "native3DMode": args.native_3d,
        "native3DReason": native_3d_reason,
    }
    if use_native_3d:
        meta["mapping"] = {
            "type": "native_r_theta_phi_to_r_phi_z",
            "targetCoordinateTransform": "r_sph=sqrt(R^2+z^2); theta=atan2(R,z)",
            "sourceTheta": (
                "target theta exactly inverted through theta(x1,x2) before native primitive interpolation"
                if native_postinterp_closure.get("validated", False)
                else "theta(r,x2) retained and interpolated at r_sph"
                if theta is not None and np.asarray(theta).ndim == 2
                else "theta(x2)"
            ),
            "scalarInterpolation": (
                NATIVE_POSTINTERP_QUERY
                if native_postinterp_closure.get("validated", False)
                else "piecewise bilinear in source r and physical theta; periodic linear phi"
            ),
            "azimuthTransform": azimuth_mapping,
            "postInterpolationClosure": native_postinterp_closure,
            "primitiveVectorStatus": (
                "exact and source-faithful: common native primitive query precedes target metric/vector/electron closure"
                if native_postinterp_closure.get("validated", False)
                else "exact and source-faithful: HARM utilde/B transformed through native->KS Jacobian and local tetrads"
                if source_format.get("vectorTransformScientific", False) and not vector_postprocess_modified
                else "exact basis conversion followed by diagnostic phi contrast/smoothing"
                if source_format.get("vectorTransformScientific", False)
                else "diagnostic: native U^i/B^i components are not covariantly transformed"
                if source_format.get("type") == "primitive_prims"
                else "depends on declared input component convention"
            ),
        }
    else:
        meta["verticalProfile"] = {
            "densityScale": float(args.vertical_density_scale),
            "thetaeDrop": float(args.vertical_thetae_drop),
            "vphiDrop": float(args.vertical_vphi_drop),
            "velScale": float(args.vertical_vel_scale),
            "bScale": float(args.vertical_b_scale),
        }
    with meta_path.open("w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=True, indent=2, sort_keys=True)

    print(f"saved vol0: {vol0_path}")
    print(f"saved vol1: {vol1_path}")
    print(f"saved meta: {meta_path}")
    print(f"grid: {args.nr}x{args.nphi}x{args.nz}, rNorm=[{r_min:.4f}, {r_max:.4f}], zNormMax={args.z_max:.4f}")
    if radial_range:
        mode = radial_range.get("mode", "unknown")
        src = float(radial_range.get("sourceRMax", r_max))
        sel = float(radial_range.get("selectedRMax", r_max))
        print(f"radial range: {mode}, sourceRMax={src:.4f}, selectedRMax={sel:.4f}")
    if use_native_3d:
        phi_label = (
            "; phi_KS source queried onto BL-phi output"
            if azimuth_mapping.get("applied") is True
            else ""
        )
        print(
            "mapping: native 3D r-theta-phi -> R-phi-z "
            f"(r_sph=hypot(R,z), theta=atan2(R,z){phi_label})"
        )
    elif native_3d_reason:
        print(f"mapping: fallback 2D profile ({native_3d_reason})")


if __name__ == "__main__":
    main()
