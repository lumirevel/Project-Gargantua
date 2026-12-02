#!/usr/bin/env python3
"""Benchmark the integrated Novikov--Thorne energy ledger against SIM5.

The observable is the two-face luminosity at infinity before photon capture or
returning radiation,

    L / (Mdot c^2) = 4 pi integral r F_PT(r) (-u_t) dr.

SIM5 supplies the absolute, un-normalized local comoving flux at each radius.
The script divides out only SIM5's published cgs unit factor, integrates that
external curve, and compares it with the operation-linked production float
equation and with the zero-torque analytic efficiency ``1-E_ISCO``.  No peak
normalization, observed spectrum, camera transfer, or returning-radiation
claim is made here.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import benchmark_nt_flux_sim5 as nt  # noqa: E402


DEFAULT_OUT = Path("/private/tmp/bh_nt_luminosity_sim5")
OUTER_RADIUS_M = 1.0e5
FINE_POINTS = 16385
CONVERGENCE_STRIDES = (8, 4, 2, 1)
INTEGRATED_FLOAT_RELATIVE_GATE = 2.0e-6
SIM5_BOUNDARY_EFFICIENCY_ABSOLUTE_GATE = 3.0e-7
PRODUCTION_ISCO_EFFICIENCY_ABSOLUTE_GATE = 5.0e-7
FINAL_QUADRATURE_RELATIVE_GATE = 2.0e-7


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--sim5-root", default=str(nt.DEFAULT_SIM5))
    parser.add_argument("--points", type=int, default=FINE_POINTS)
    return parser.parse_args()


def minus_u_t(radius: float, spin: float) -> float:
    gtt = -1.0 + 2.0 / radius
    gtphi = -2.0 * spin / radius
    gphiphi = radius * radius + spin * spin + 2.0 * spin * spin / radius
    omega = 1.0 / (spin + radius ** 1.5)
    normalization = -(gtt + 2.0 * omega * gtphi + omega * omega * gphiphi)
    if not normalization > 0.0:
        raise ValueError(f"non-timelike circular orbit at r={radius}, a={spin}")
    u_time = 1.0 / math.sqrt(normalization)
    return -u_time * (gtt + omega * gtphi)


def luminosity_log_integrand(radius: float, flux_shape: float, spin: float) -> float:
    # dr = r d(ln r); two faces supply 2 * 2pi.
    return 4.0 * math.pi * radius * radius * minus_u_t(radius, spin) * flux_shape


def trapz_log_radius(radii: list[float], values: list[float], stride: int) -> float:
    indices = list(range(0, len(radii), stride))
    if indices[-1] != len(radii) - 1:
        indices.append(len(radii) - 1)
    total = 0.0
    for left, right in zip(indices, indices[1:]):
        delta = math.log(radii[right]) - math.log(radii[left])
        total += 0.5 * (values[left] + values[right]) * delta
    return total


def circular_specific_energy(radius: float, spin: float) -> float:
    root = math.sqrt(radius)
    numerator = radius ** 1.5 - 2.0 * root + spin
    denominator = radius ** 0.75 * math.sqrt(
        radius ** 1.5 - 3.0 * root + 2.0 * spin
    )
    return numerator / denominator


def isco_specific_energy(spin: float) -> float:
    return circular_specific_energy(nt.kerr_isco(spin), spin)


def main() -> None:
    args = parse_args()
    if args.points < 2049 or (args.points - 1) % max(CONVERGENCE_STRIDES) != 0:
        raise SystemExit("--points must be >=2049 and points-1 divisible by 8")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    source_identity = nt.repository_source_identity()
    sim5 = nt.ensure_sim5(Path(args.sim5_root))
    harness = nt.build_sim5_harness(sim5, out_dir)

    inner_rows = nt.query_sim5(harness, [(spin, -1.0) for spin in nt.SPINS])
    normalization = (
        nt.SIM5_CGS_FACTOR
        * nt.f32(nt.SIM5_MDOT_EDD)
        / nt.f32(nt.SIM5_MASS_MSUN)
    )
    per_spin: list[dict[str, Any]] = []
    max_float_error = 0.0
    max_sim5_boundary_efficiency_error = 0.0
    max_production_isco_efficiency_error = 0.0
    max_final_change = 0.0

    for requested_spin, inner_row in zip(nt.SPINS, inner_rows):
        spin = float(inner_row["spin"])
        inner = float(inner_row["innerRadiusM"])
        log_lo = math.log(inner * (1.0 + 1.0e-7))
        log_hi = math.log(OUTER_RADIUS_M)
        radii = [
            nt.f32(math.exp(log_lo + (log_hi - log_lo) * i / (args.points - 1)))
            for i in range(args.points)
        ]
        external_rows = nt.query_sim5(harness, [(spin, radius) for radius in radii])
        external_flux = [row["fluxCgs"] / normalization for row in external_rows]
        production_flux = [
            nt.repo_nt_flux_float(radius, inner, spin) for radius in radii
        ]
        external_integrand = [
            luminosity_log_integrand(radius, flux, spin)
            for radius, flux in zip(radii, external_flux)
        ]
        production_integrand = [
            luminosity_log_integrand(radius, flux, spin)
            for radius, flux in zip(radii, production_flux)
        ]

        levels: list[dict[str, Any]] = []
        previous_external: float | None = None
        for stride in CONVERGENCE_STRIDES:
            external_luminosity = trapz_log_radius(radii, external_integrand, stride)
            production_luminosity = trapz_log_radius(radii, production_integrand, stride)
            change = (
                None
                if previous_external is None
                else abs(external_luminosity - previous_external) / external_luminosity
            )
            levels.append(
                {
                    "points": (args.points - 1) // stride + 1,
                    "sim5LuminosityOverMdotC2": external_luminosity,
                    "productionFloatLuminosityOverMdotC2": production_luminosity,
                    "crossCodeRelativeDifference": abs(
                        production_luminosity - external_luminosity
                    )
                    / external_luminosity,
                    "sim5ChangeFromPrevious": change,
                }
            )
            previous_external = external_luminosity

        finest = levels[-1]
        # At large r the two-face Newtonian tail is 3/(2 r_max) in these
        # dimensionless units. Add only that analytic missing tail when
        # comparing the finite numerical integral with the infinite-disk
        # binding-energy identity.
        tail_correction = 1.5 / OUTER_RADIUS_M
        # Pinned SIM5 deliberately shifts its zero-torque inner edge by
        # +1e-3 M. Its exact binding-energy comparison is therefore 1-E at
        # that returned boundary, not 1-E at the mathematical ISCO. The
        # distinction is material for a=0.998 and is reported explicitly.
        sim5_boundary_efficiency = 1.0 - circular_specific_energy(inner, spin)
        exact_isco_efficiency = 1.0 - isco_specific_energy(spin)
        corrected_external = (
            float(finest["sim5LuminosityOverMdotC2"]) + tail_correction
        )
        sim5_boundary_efficiency_abs_error = abs(
            corrected_external - sim5_boundary_efficiency
        )

        # Production uses the exact float ISCO rather than SIM5's shifted
        # benchmark edge. Integrate that operation-linked production branch
        # separately and gate it against the exact analytic efficiency.
        production_inner = nt.repo_kerr_isco_float(spin)
        exact_log_lo = math.log(production_inner * (1.0 + 1.0e-7))
        exact_radii = [
            nt.f32(
                math.exp(
                    exact_log_lo
                    + (log_hi - exact_log_lo) * i / (args.points - 1)
                )
            )
            for i in range(args.points)
        ]
        production_exact_integrand = [
            luminosity_log_integrand(
                radius,
                nt.repo_nt_flux_float(radius, production_inner, spin),
                spin,
            )
            for radius in exact_radii
        ]
        production_exact_luminosity = trapz_log_radius(
            exact_radii, production_exact_integrand, 1
        )
        production_exact_corrected = production_exact_luminosity + tail_correction
        production_isco_efficiency_abs_error = abs(
            production_exact_corrected - exact_isco_efficiency
        )
        float_relative_error = float(finest["crossCodeRelativeDifference"])
        final_change = float(finest["sim5ChangeFromPrevious"] or 0.0)
        max_float_error = max(max_float_error, float_relative_error)
        max_sim5_boundary_efficiency_error = max(
            max_sim5_boundary_efficiency_error,
            sim5_boundary_efficiency_abs_error,
        )
        max_production_isco_efficiency_error = max(
            max_production_isco_efficiency_error,
            production_isco_efficiency_abs_error,
        )
        max_final_change = max(max_final_change, final_change)
        per_spin.append(
            {
                "requestedSpin": requested_spin,
                "actualSim5Binary32Spin": spin,
                "sim5DocumentedSpinDomain": spin >= 0.0,
                "sim5InnerRadiusM": inner,
                "exactIscoM": nt.kerr_isco(spin),
                "levels": levels,
                "outerTailCorrection": tail_correction,
                "tailCorrectedSim5LuminosityOverMdotC2": corrected_external,
                "analyticOneMinusEAtSim5Boundary": sim5_boundary_efficiency,
                "sim5BoundaryEfficiencyAbsoluteError": sim5_boundary_efficiency_abs_error,
                "productionExactIscoBinary32M": production_inner,
                "productionTailCorrectedLuminosityOverMdotC2": production_exact_corrected,
                "analyticOneMinusEisco": exact_isco_efficiency,
                "productionIscoEfficiencyAbsoluteError": production_isco_efficiency_abs_error,
                "sim5ShiftedBoundaryEfficiencyDifferenceFromExactIsco": (
                    sim5_boundary_efficiency - exact_isco_efficiency
                ),
            }
        )

    gates = {
        "repository_flux_equation_operation_linked": bool(source_identity["linked"]),
        "integrated_production_float_matches_sim5": (
            max_float_error <= INTEGRATED_FLOAT_RELATIVE_GATE
        ),
        "tail_corrected_sim5_matches_its_shifted_boundary_efficiency": (
            max_sim5_boundary_efficiency_error
            <= SIM5_BOUNDARY_EFFICIENCY_ABSOLUTE_GATE
        ),
        "production_exact_isco_matches_one_minus_eisco": (
            max_production_isco_efficiency_error
            <= PRODUCTION_ISCO_EFFICIENCY_ABSOLUTE_GATE
        ),
        "log_radius_quadrature_converged": (
            max_final_change <= FINAL_QUADRATURE_RELATIVE_GATE
        ),
    }
    report = {
        "phase": "NT-ENERGY-1 integrated two-face Page-Thorne luminosity",
        "passed": all(gates.values()),
        "gates": gates,
        "thresholds": {
            "integratedFloatRelative": INTEGRATED_FLOAT_RELATIVE_GATE,
            "sim5BoundaryEfficiencyAbsolute": SIM5_BOUNDARY_EFFICIENCY_ABSOLUTE_GATE,
            "productionIscoEfficiencyAbsolute": PRODUCTION_ISCO_EFFICIENCY_ABSOLUTE_GATE,
            "finalQuadratureRelative": FINAL_QUADRATURE_RELATIVE_GATE,
        },
        "summary": {
            "maxIntegratedProductionFloatRelativeDifference": max_float_error,
            "maxTailCorrectedSim5BoundaryEfficiencyAbsoluteError": max_sim5_boundary_efficiency_error,
            "maxProductionExactIscoEfficiencyAbsoluteError": max_production_isco_efficiency_error,
            "maxFinalQuadratureRelativeChange": max_final_change,
        },
        "repository": source_identity,
        "externalReference": {
            key: value for key, value in sim5.items() if key != "source"
        },
        "observable": "L/(Mdot c^2) = 4 pi integral r F_PT(r) (-u_t) dr over both disk faces",
        "perSpin": per_spin,
        "limitations": [
            "This is the local NT source energy ledger before photon capture, light bending, returning radiation, limb darkening, and observer transfer.",
            "SIM5 documents its NT model for non-negative spin; negative-spin rows are signed-spin implementation probes and are labeled as such.",
            "The external curve is sampled from compiled pinned SIM5 disk_nt_flux; the log-radius quadrature and analytic tail are independent benchmark bookkeeping.",
            "The test does not yet prove the renderer's body/skin/corona spectral branches integrate to this bolometric budget.",
        ],
    }
    report_path = out_dir / "nt_luminosity_sim5_benchmark.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps({
        "passed": report["passed"],
        "gates": gates,
        "summary": report["summary"],
        "report": str(report_path),
    }, indent=2, sort_keys=True))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
