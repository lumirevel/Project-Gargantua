#!/usr/bin/env python3
"""Gate thin-source state against observer, path, and GUI-intent feedback.

The clean thin profile may use ``g`` only to evaluate the transferred spectrum.
Profiles 5/6 remain visible surrogates, but their heating, branch fractions, and
emitted-frame spectral normalizations must be fixed before that transfer.  The
GUI must preserve the source-owned profile for every public source model.
"""
from __future__ import annotations

from metal_trace_source import read_source, trace_fragment_hashes

import copy
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from gargantua_gui_contract import (  # noqa: E402
    COMMAND_MATRIX_MODES,
    command_for,
    intrinsic_source_realism_profile,
    load_manifest,
)


SOURCES = {
    "compose": ROOT / "Blackhole/Metal/Compose/helpers.metalh",
    "disk-models": ROOT / "Blackhole/Metal/disk_models.metal",
    "surface-trace": ROOT / "Blackhole/Metal/volume_rt.metal",
    "planner": ROOT / "tools/GargantuaLauncher/RenderCommandPlanner.swift",
}
OUT = Path("/private/tmp/bh_intrinsic_source_observer_independence.json")
ISOLATION_SOURCE_IDS = {
    "canonical-visible-disk-v1",
    "physics-constrained-cinematic-disk-v1",
    "thin-disk-visible-reference",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def function_text(source: str, signature: str) -> str:
    start = source.find(signature)
    if start < 0:
        raise ValueError(f"missing function signature: {signature}")
    brace = source.find("{", start)
    if brace < 0:
        raise ValueError(f"missing function body: {signature}")
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise ValueError(f"unterminated function body: {signature}")


def code_without_line_comments(source: str) -> str:
    return "\n".join(line.split("//", 1)[0] for line in source.splitlines())


def evaluate_source_texts(texts: dict[str, str]) -> list[str]:
    failures: list[str] = []
    combined = "\n".join(texts[name] for name in ("compose", "disk-models", "surface-trace"))
    for token in ("gBoost", "unresolvedAverage", "unresolvedHighOrder", "highOrderVisibility"):
        if token in combined:
            failures.append(f"observer/path-dependent source token remains: {token}")

    compose = texts["compose"]
    spectral = function_text(
        compose,
        "static inline ThinSpectralEmission comp_thin_spectral_emission",
    )
    spectral_code = code_without_line_comments(spectral)
    hybrid = function_text(
        compose,
        "static inline ThinHybridRealismSample comp_thin_hybrid_sample",
    )
    hybrid_code = code_without_line_comments(hybrid)
    heating = function_text(
        compose,
        "static inline ThinSpectralHeatingField comp_thin_spectral_heating_field",
    )
    heating_code = code_without_line_comments(heating)
    emit_phi = function_text(
        compose,
        "static inline float comp_emit_phi(const CollisionInfo rec)",
    )
    emit_phi_code = code_without_line_comments(emit_phi)

    if "direct_world" in emit_phi_code:
        failures.append("production emit phi falls back to observer-ray direction")
    if re.search(r"abs\s*\(\s*rec\.emit_phi\s*\)", emit_phi_code):
        failures.append("physical phi=0 seam is treated as a missing emission coordinate")
    required_emit_phi_contract = {
        "FC0 authoritative emission coordinate": "FC_PHYSICS_MODE == 0u" in emit_phi_code,
        "non-finite neutral handling": "!isfinite(rec.emit_phi)" in emit_phi_code,
        "periodic authoritative wrap": "atan2(sin(rec.emit_phi), cos(rec.emit_phi))" in emit_phi_code,
        "legacy fallback occurs after FC0 return": (
            emit_phi_code.find("return comp_emit_phi_legacy_record(rec);")
            > emit_phi_code.find("FC_PHYSICS_MODE == 0u")
        ),
    }
    for label, present in required_emit_phi_contract.items():
        if not present:
            failures.append(f"missing emission-azimuth contract: {label}")

    heating_forbidden_patterns = {
        "P.camPos": r"\bP\.camPos\b",
        "P.d": r"\bP\.d\b",
        "observer": r"\bobserver\b",
        "camera": r"\bcamera\b",
        "rec.ct": r"\brec\.ct\b",
    }
    for label, pattern in heating_forbidden_patterns.items():
        if re.search(pattern, heating_code, flags=re.IGNORECASE):
            failures.append(f"profile 5/6 heating field consumes observer/path input: {label}")

    required_heating_contract = {
        "declared H/R cutoff": "hOverR = clamp((P.he / rs)" in heating_code,
        "fixed azimuthal spectral floor": "sourceSigmaPhiFloor" in heating_code,
        "fixed radial spectral floor": "sourceSigmaLogFloor" in heating_code,
    }
    for label, present in required_heating_contract.items():
        if not present:
            failures.append(f"missing profile 5/6 heating contract: {label}")

    direct_patterns = {
        "pcdHot from redshift": r"pcdHot\s*=[^;]*\be\.g\b",
        "fSkin from redshift": r"fSkin[^;]*\be\.g\b",
        "fCorona from redshift": r"fCorona[^;]*\be\.g\b",
        "source activity from path length": r"activity\s*\*=.*\brec\.ct\b",
    }
    for label, pattern in direct_patterns.items():
        if re.search(pattern, spectral_code, flags=re.DOTALL):
            failures.append(label)

    if "rec.ct" in spectral_code:
        failures.append("profile 5/6 source consumes per-ray rec.ct")
    if re.search(r"\bbodyLum0\b", spectral_code):
        failures.append("profile 5/6 amplitude uses observer-shifted bodyLum0")
    if re.search(r"bodyEmitLum0\s*=.*\be\.bodyRgb\b", spectral_code):
        failures.append("profile 5/6 emitted ledger uses observer-shifted body spectrum")
    if "skinVisibleGain" in spectral_code:
        failures.append("profile 5/6 amplitude uses observer-band skinVisibleGain")
    if re.search(r"skinSourceNormalization\s*=.*\bskinObserved", spectral_code):
        failures.append("profile 5/6 skin normalization uses observed spectrum")
    if re.search(r"skinSourceNormalization\s*=.*\be\.g\b", spectral_code):
        failures.append("profile 5/6 skin normalization depends on observer redshift")
    if re.search(r"coronaSourceNormalization\s*=.*\bcoronaObserved", spectral_code):
        failures.append("profile 5/6 corona normalization uses observed spectrum")

    required_spectral_contract = {
        "emitted body normalization": "bodyEmitLum0 = dot(max(bodyEmitRgb" in spectral_code,
        "skin emitted temperature": "skinEmitTemp = e.tEmit * skinTemperatureRatio" in spectral_code,
        "skin transfer applied last": "skinObservedTemp = skinEmitTemp * e.g" in spectral_code,
        "skin emitted normalization": "skinSourceNormalization = bodyEmitLum0 / max(skinEmitLum" in spectral_code,
        "corona emitted temperature": "coronaEmitTemp = e.tEmit *" in spectral_code,
        "corona transfer applied last": "coronaObservedTemp = coronaEmitTemp * e.g" in spectral_code,
        "corona emitted normalization": "coronaSourceNormalization = bodyEmitLum0 / max(coronaEmitLum" in spectral_code,
        "fast-light source phase": "Fast-light source contract" in spectral,
    }
    for label, present in required_spectral_contract.items():
        if not present:
            failures.append(f"missing profile 5/6 contract: {label}")

    for forbidden in ("baseLum0", "skinShape", "coronaShape"):
        if forbidden in hybrid_code:
            failures.append(f"legacy profile-5 hybrid retains observer-band amplitude: {forbidden}")
    if "sourceColorTemp = max(baseTeff * fCol * tempShift" not in hybrid_code:
        failures.append("legacy profile-5 hybrid lacks emitted source temperature")
    if "skinSourceNormalization = bodyEmitLum0 / max(skinEmitLum" not in hybrid_code:
        failures.append("legacy profile-5 hybrid lacks emitted skin normalization")
    if "coronaSourceNormalization = bodyEmitLum0 / max(coronaEmitLum" not in hybrid_code:
        failures.append("legacy profile-5 hybrid lacks emitted corona normalization")

    disk = texts["disk-models"]
    atlas = code_without_line_comments(
        function_text(disk, "static inline float4 disk_sample_atlas_source_filtered")
    )
    for token in ("pathRs", "ctLen", "rec.ct", "P.camPos", "observer", "camera"):
        if re.search(rf"\b{re.escape(token)}\b", atlas):
            failures.append(f"atlas source filter accepts observer/path input: {token}")

    trace = texts["surface-trace"]
    if re.search(r"disk_sample_atlas_source_filtered\s*\([^;]*\bctLen\b", trace, re.DOTALL):
        failures.append("surface trace passes ct length into atlas source filter")

    strict = function_text(compose, "static inline float3 comp_linear_rgb(const CollisionInfo")
    if "C.realismProfile == 1u" not in strict or "return strictThin.bodyRgb;" not in strict:
        failures.append("strict profile-1 body choke is missing")
    return failures


def profile_values(args: list[str]) -> list[str]:
    return [
        args[index + 1]
        for index, token in enumerate(args[:-1])
        if token == "--realism-profile"
    ]


def evaluate_gui_isolation(
    manifest: dict[str, Any],
    builder: Callable[[dict[str, Any], str], list[str]] = command_for,
) -> tuple[list[str], list[dict[str, Any]]]:
    failures: list[str] = []
    rows: list[dict[str, Any]] = []
    isolation_rows = 0
    for source in manifest["sourceModels"]:
        source_profile = intrinsic_source_realism_profile(source)
        if source.get("status") != "legacy" and source_profile is None:
            failures.append(f"public source lacks intrinsicRealismProfile: {source.get('id')}")
        if source.get("status") == "legacy" and source_profile is not None:
            failures.append(f"legacy source unexpectedly owns profile: {source.get('id')}")
        for mode in COMMAND_MATRIX_MODES:
            args = builder(source, mode)
            values = profile_values(args)
            invariant = source_profile is None or values == [source_profile]
            rows.append(
                {
                    "source": source.get("id"),
                    "mode": mode,
                    "expectedProfile": source_profile,
                    "resolvedProfiles": values,
                    "sourceInvariant": invariant,
                }
            )
            if source.get("status") != "legacy" and not invariant:
                failures.append(
                    f"{source.get('id')} {mode}: expected one source-owned profile "
                    f"{source_profile!r}, got {values!r}"
                )
            if source.get("id") in ISOLATION_SOURCE_IDS:
                isolation_rows += 1
    if isolation_rows != 12:
        failures.append(f"expected 12 canonical/PCD/thin GUI isolation rows, got {isolation_rows}")
    return failures, rows


def evaluate_planner(text: str) -> list[str]:
    failures: list[str] = []
    if "inputs.source.intrinsicRealismProfile" not in text:
        failures.append("Swift planner does not read manifest-owned source profile")
    if "args.append(contentsOf: [\"--realism-profile\", sourceProfile])" not in text:
        failures.append("Swift planner does not bind source profile before observer intent")
    ownership = function_text(text, "private static func intrinsicSourceRealismProfile")
    if "switch inputs.source.id" in ownership:
        failures.append("Swift planner hard-codes only a subset of source profiles")
    return failures


def run_negative_controls(texts: dict[str, str], manifest: dict[str, Any]) -> list[dict[str, Any]]:
    controls: list[dict[str, Any]] = []
    baseline_failures = evaluate_source_texts(texts)

    def source_control(name: str, target: str, old: str, new: str, expected: str) -> None:
        mutated = dict(texts)
        if old not in mutated[target]:
            controls.append({"name": name, "detected": False, "reason": "mutation anchor missing"})
            return
        mutated[target] = mutated[target].replace(old, new, 1)
        failures = evaluate_source_texts(mutated)
        new_failures = [failure for failure in failures if failure not in baseline_failures]
        controls.append(
            {
                "name": name,
                "baselineFailures": baseline_failures,
                "expectedFailure": expected,
                "failures": failures,
                "newFailures": new_failures,
                "detected": not baseline_failures and expected in new_failures,
            }
        )

    source_control(
        "direct_redshift_fraction",
        "compose",
        "float fSkin = radialGate",
        "float fSkin = e.g * radialGate",
        "fSkin from redshift",
    )
    source_control(
        "per_ray_path_heating",
        "compose",
        """float flowOffset = (mbSamples > 1u)
                    ? mbSpan * ((float(mb) + 0.5) * invSamples - 0.5)
                    : 0.0;""",
        """float flowOffset = rec.ct + ((mbSamples > 1u)
                    ? mbSpan * ((float(mb) + 0.5) * invSamples - 0.5)
                    : 0.0);""",
        "profile 5/6 source consumes per-ray rec.ct",
    )
    source_control(
        "heating_camera_footprint",
        "compose",
        """float sigmaPhiSrc = clamp(max(1.05 * hOverR, sourceSigmaPhiFloor),
                              sourceSigmaPhiFloor,""",
        """float sigmaPhiSrc = clamp(max(max(1.05 * hOverR, sourceSigmaPhiFloor),
                                  length(P.camPos) / max(P.rs * P.d, 1.0)),
                              sourceSigmaPhiFloor,""",
        "profile 5/6 heating field consumes observer/path input: P.camPos",
    )
    source_control(
        "phi_zero_observer_ray_fallback",
        "compose",
        "if (FC_PHYSICS_MODE == 0u) {",
        "if (abs(rec.emit_phi) <= 1e-7) return atan2(rec.direct_world.y, rec.direct_world.x);\n    if (FC_PHYSICS_MODE == 0u) {",
        "production emit phi falls back to observer-ray direction",
    )
    source_control(
        "observer_band_body_normalization",
        "compose",
        "float bodyEmitLum0 = dot(max(bodyEmitRgb",
        "float bodyEmitLum0 = dot(max(e.bodyRgb",
        "profile 5/6 emitted ledger uses observer-shifted body spectrum",
    )
    source_control(
        "observer_band_skin_gain",
        "compose",
        "float skinSourceNormalization = bodyEmitLum0 / max(skinEmitLum, 1e-30);",
        "float skinSourceNormalization = e.g * bodyEmitLum0 / max(skinEmitLum, 1e-30);",
        "profile 5/6 skin normalization depends on observer redshift",
    )
    source_control(
        "atlas_path_argument",
        "disk-models",
        "float sigmaPhi = max(1.25 * texelPhi, 0.42 * hOverR);",
        "float sigmaPhi = max(max(1.25 * texelPhi, 0.42 * hOverR), length(P.camPos) / max(P.rs * P.d, 1.0));",
        "atlas source filter accepts observer/path input: P.camPos",
    )

    def bad_builder(source: dict[str, Any], mode: str) -> list[str]:
        args = command_for(source, mode)
        if source.get("id") == "canonical-visible-disk-v1" and mode == "eye":
            index = args.index("--realism-profile")
            args[index + 1] = "physical"
        return args

    gui_failures, _ = evaluate_gui_isolation(copy.deepcopy(manifest), bad_builder)
    expected_gui = (
        "canonical-visible-disk-v1 eye: expected one source-owned profile "
        "'canonical-visible-disk-v1', got ['physical']"
    )
    controls.append(
        {
            "name": "gui_observer_profile_override",
            "expectedFailure": expected_gui,
            "failures": gui_failures,
            "detected": expected_gui in gui_failures,
        }
    )

    # Detector-sensitivity illustrations show the direction of the regression
    # each compile-shaped mutation represents. They are not Metal execution,
    # renderer benchmarks, or claims of physical calibration.
    def planck_proxy(temperature: float, wavelength: float = 550.0e-9) -> float:
        h = 6.62607015e-34
        c = 299792458.0
        k = 1.380649e-23
        x = h * c / (wavelength * k * temperature)
        return 1.0 / math.expm1(x)

    numeric_sweeps: dict[str, dict[str, Any]] = {
        "direct_redshift_fraction": {
            "inputs": {"g": [0.7, 1.0, 1.4]},
            "outputs": [0.2 * g for g in (0.7, 1.0, 1.4)],
        },
        "per_ray_path_heating": {
            "inputs": {"rec.ct": [0.0, 0.7, 1.4]},
            "outputs": [math.cos(0.9 * ct + 0.2) for ct in (0.0, 0.7, 1.4)],
        },
        "heating_camera_footprint": {
            "inputs": {"cameraRadiusRs": [20.0, 80.0, 240.0]},
            "outputs": [max(0.021, radius / 1536.0) for radius in (20.0, 80.0, 240.0)],
        },
        "phi_zero_observer_ray_fallback": {
            "inputs": {"observerRayPhi": [0.0, 0.8, 1.6]},
            "outputs": [math.cos(phi + 0.3) for phi in (0.0, 0.8, 1.6)],
        },
        "observer_band_body_normalization": {
            "inputs": {"g": [0.7, 1.0, 1.4]},
            "outputs": [planck_proxy(18000.0 * g) for g in (0.7, 1.0, 1.4)],
        },
        "observer_band_skin_gain": {
            "inputs": {"g": [0.7, 1.0, 1.4]},
            "outputs": [g for g in (0.7, 1.0, 1.4)],
        },
    }
    for control in controls:
        sweep = numeric_sweeps.get(str(control.get("name")))
        if sweep is None:
            continue
        outputs = [float(value) for value in sweep["outputs"]]
        detected = max(outputs) - min(outputs) > 1.0e-12
        control["detectorSensitivityIllustration"] = {**sweep, "regressionDetected": detected}
        control["detected"] = bool(control.get("detected")) and detected
    return controls


def main() -> None:
    texts = {name: read_source(path) for name, path in SOURCES.items()}
    manifest = load_manifest()
    failures = evaluate_source_texts(texts)
    planner_failures = evaluate_planner(texts["planner"])
    gui_failures, gui_rows = evaluate_gui_isolation(manifest)
    negative_controls = run_negative_controls(texts, manifest)
    negative_failures = [row["name"] for row in negative_controls if not row.get("detected")]
    all_failures = failures + planner_failures + gui_failures
    if negative_failures:
        all_failures.append(f"negative controls not detected: {negative_failures}")

    scoped_rows = [row for row in gui_rows if row["source"] in ISOLATION_SOURCE_IDS]
    report = {
        "schema": "intrinsic_source_observer_independence_v2",
        "status": "PASS-STATIC" if not all_failures else "FAIL-RUN",
        "passed": not all_failures,
        "scientificPromotionPassed": False,
        "scope": "strict thin profile 1, visible-surrogate profiles 5/6, MRI atlas profile 7, and GUI source-profile ownership",
        "inspectedFiles": {
            name: {"path": str(path), "sha256": sha256(path),
                   **({"fragmentSha256": trace_fragment_hashes(path)}
                      if path.name == "volume_rt.metal" else {})}
            for name, path in SOURCES.items()
        },
        "allowed": [
            "T_observed = g * T_emit as the final branch spectral transfer",
            "source-owned exposure averaging around P.diskFlowTime",
            "source-coordinate smoothing from declared H/R and fixed source spectral cutoffs",
            "atlas smoothing from declared H and texel scale",
        ],
        "forbidden": [
            "redshift-dependent heating, branch fractions, or branch normalization",
            "per-ray rec.ct changes to profile-5/6 source phase",
            "camera distance, FOV, or pixel width changes to profile-5/6 intrinsic smoothing",
            "image-order/path-length changes to atlas temperature or activity",
            "observer/camera intent replacing a public source model profile",
        ],
        "guiSourceIsolationRows": scoped_rows,
        "guiSourceIsolationRowCount": len(scoped_rows),
        "negativeControls": negative_controls,
        "failures": all_failures,
        "limitations": [
            "Profiles 5/6 remain explicitly phenomenological visible surrogates without a bolometric energy ledger.",
            "Non-FC0 compact legacy collision records retain their documented ray-direction azimuth fallback.",
            "This static gate does not promote slow light, volume GRMHD transfer, or external-code agreement.",
        ],
    }
    OUT.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={OUT}")
    if all_failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
