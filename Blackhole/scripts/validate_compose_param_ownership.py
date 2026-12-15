#!/usr/bin/env python3
"""Gate: compose-stage Metal functions keep physics and interpreter apart.

Every ComposeParams field has one owner:

  geometry     tile / image layout, owned by neither stage
  diagnostic   debug-output routing and histograms
  physics      inputs to the linear radiance frame
  interpreter  exposure, look, camera, eye, bloom, display

A Metal function that takes `constant ComposeParams&` may read physics
fields or interpreter fields, not both, unless it is listed in ALLOWED_MIXED
with the reason. The gate also fails when

  - a ComposeParams field (Swift or Metal mirror) has no owner,
  - the Swift and Metal field lists differ,
  - an ALLOWED_MIXED entry no longer mixes (stale allowance).

  validate_compose_param_ownership.py [--root DIR] [--self-test]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

GEOMETRY = {
    "tileWidth", "tileHeight", "downsample", "outTileWidth", "outTileHeight",
    "srcOffsetX", "srcOffsetY", "outOffsetX", "outOffsetY",
    "fullInputWidth", "fullInputHeight",
}
DIAGNOSTIC = {"analysisMode", "lumBins", "lumLogMin", "lumLogMax"}
PHYSICS = {
    "spectralStep", "cloudQ10", "cloudInvSpan", "cloudBins", "spectralEncoding",
    "precisionMode", "innerEdgeMult", "diskNoiseModel", "realismProfile",
    # Sky source: which sky exists, and the star catalog itself (Hipparcos
    # directions, V fluxes, temperatures) - source data in both sky modes.
    "diskPrecisionTexture", "backgroundMode", "skyCatalogLayout",
    "skyCatalogAddress", "skyCatalogStarColorOffset",
}
INTERPRETER = {
    "exposure", "dither", "look", "preserveHighlightColor",
    "cameraModel", "cameraPsfSigmaPx", "cameraReadNoise", "cameraShotNoise",
    "cameraFlareStrength", "cameraProfile", "cameraFlags",
    "cameraSceneR", "cameraSceneG", "cameraSceneB",
    "cameraDisplayR", "cameraDisplayG", "cameraDisplayB",
    "cameraSensorParams", "cameraNoiseParams", "cameraColorParams",
    "cameraGlareParams", "eyeParams", "cameraPhotonParams",
    "cameraDiffractionParams", "cameraBloomStrength", "cameraBloomRadiusPx",
    # Display-domain sky presentation gains (backgroundMode 1 only;
    # sky_absolute_radiance_v1.md rejects them in mode 2).
    "backgroundStarDensity", "backgroundStarStrength", "backgroundNebulaStrength",
    "skyCatalogGain",
}
OWNERS = {"geometry": GEOMETRY, "diagnostic": DIAGNOSTIC,
          "physics": PHYSICS, "interpreter": INTERPRETER}

# function name -> reason. Each is a known coupling recorded in
# docs/realism/physics_interpreter_boundary_v1.md.
ALLOWED_MIXED = {
    "comp_shade_linear":
        "realismProfile only selects which diagnostic maps bypass exposure/tone mapping",
    "comp_background_linear":
        "KNOWN COUPLING: procedural sky radiance = display-domain value / exposure",
    "comp_background_linear_footprint_v1":
        "KNOWN COUPLING: procedural sky radiance = display-domain value / exposure",
    "comp_background_starfield_display":
        "cameraGlareParams.x carries the pixel angular size (geometry) for the star footprint",
    "comp_background_starfield_footprint_display_v1":
        "cameraGlareParams.x carries the pixel angular size (geometry) for the star footprint",
    "comp_skycat_active_v1":
        "display-mode switch: catalog present (source data) and presentation gain > 0",
}

# Physical-sky functions (sky_absolute_radiance_v1.md, gate S5): they may read
# physics and geometry fields only, plus the listed carriers.
PHYSICS_PATH = {
    "comp_sky_absolute_active_v1": set(),
    "comp_sky_absolute_radiance_v1": {"cameraGlareParams"},  # .x = pixel angular size (geometry)
    "comp_skycat_flux_v1": set(),
    "comp_deferred_sky_w_v1": set(),
    "comp_background_linear_g_v1": set(),
}

METAL_ALIASES = {"skyCatalog": "skyCatalogAddress"}

SWIFT_ABI = "Blackhole/Sources/Core/ABI/PackedParams.swift"
METAL_ABI = "Blackhole/Metal/spectrum_visible.metal"


def struct_fields(text: str, header: str, swift: bool) -> list[str]:
    start = text.index(header)
    body = text[start:text.index("\n}", start)]
    if swift:
        return re.findall(r"^\s+var (\w+)\s*:", body, re.M)
    names = re.findall(r"^\s+(?:device\s+|constant\s+)?(?:const\s+)?[\w:<>]+\s*\*?\s+(\w+)\s*(?:\[\[[^\]]*\]\])?\s*;",
                       body, re.M)
    # Metal holds the catalog as a device pointer; Swift as its GPU address.
    return [METAL_ALIASES.get(n, n) for n in names]


def functions(text: str):
    """Yield (name, line, body) for top-level functions taking ComposeParams."""
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if line and not line[0].isspace() and not line.startswith(("#", "//", "}", "{")):
            sig_end = i
            sig = line
            while "{" not in sig and ";" not in sig and sig_end + 1 < len(lines) and sig_end - i < 40:
                sig_end += 1
                sig += "\n" + lines[sig_end]
            m = re.search(r"(\w+)\s*\(", sig)
            params = re.findall(r"constant\s+ComposeParams\s*&\s*(\w+)", sig)
            if m and params and "{" in sig and ";" not in sig.split("{")[0]:
                depth = 0
                j = i
                body = []
                started = False
                while j < len(lines):
                    body.append(lines[j])
                    depth += lines[j].count("{") - lines[j].count("}")
                    started |= "{" in lines[j]
                    if started and depth <= 0:
                        break
                    j += 1
                yield m.group(1), i + 1, params, "\n".join(body)
                i = j + 1
                continue
        i += 1


def audit(root: Path, extra_sources: dict[str, str] | None = None) -> list[str]:
    errors: list[str] = []
    swift = struct_fields((root / SWIFT_ABI).read_text(), "struct ComposeParams {", True)
    metal = struct_fields((root / METAL_ABI).read_text(), "struct ComposeParams {", False)
    if swift != metal:
        errors.append(f"Swift/Metal ComposeParams field lists differ: "
                      f"swift-only={sorted(set(swift) - set(metal))} metal-only={sorted(set(metal) - set(swift))}")
    owner = {}
    for name, fields in OWNERS.items():
        for f in fields:
            if f in owner:
                errors.append(f"field {f} has two owners: {owner[f]}, {name}")
            owner[f] = name
    for f in swift:
        if f not in owner:
            errors.append(f"ComposeParams.{f} has no owner; add it to one table")
    for f in owner:
        if f not in swift:
            errors.append(f"owner table names unknown field {f}")

    sources = {str(p.relative_to(root)): p.read_text(errors="ignore")
               for p in sorted((root / "Blackhole").rglob("*.metal*"))}
    sources.update(extra_sources or {})
    mixed_seen = set()
    physics_path_seen = set()
    n_funcs = 0
    for rel, text in sources.items():
        for name, line, params, body in functions(text):
            n_funcs += 1
            reads = set()
            for p in params:
                reads |= {METAL_ALIASES.get(f, f) for f in
                          re.findall(r"\b" + re.escape(p) + r"\s*\.\s*(\w+)", body)}
            kinds = {owner.get(f) for f in reads}
            if name in PHYSICS_PATH:
                physics_path_seen.add(name)
                bad = sorted(f for f in reads if owner.get(f) == "interpreter"
                             and f not in PHYSICS_PATH[name])
                if bad:
                    errors.append(f"{rel}:{line} physical-sky function {name} reads interpreter {bad}")
            if "physics" in kinds and "interpreter" in kinds:
                mixed_seen.add(name)
                if name not in ALLOWED_MIXED:
                    phys = sorted(f for f in reads if owner.get(f) == "physics")
                    interp = sorted(f for f in reads if owner.get(f) == "interpreter")
                    errors.append(f"{rel}:{line} {name} reads physics {phys} and interpreter {interp}")
    for name in sorted(set(PHYSICS_PATH) - physics_path_seen):
        errors.append(f"physical-sky function {name} not found (renamed?); update PHYSICS_PATH")
    for name in sorted(set(ALLOWED_MIXED) - mixed_seen):
        errors.append(f"stale allowance: {name} no longer mixes (or was renamed); remove it")
    print(f"compose param ownership: {len(swift)} fields, {n_funcs} functions, "
          f"{len(mixed_seen)} mixed ({len(mixed_seen & set(ALLOWED_MIXED))} allowed)")
    return errors


def self_test(root: Path) -> int:
    planted = {"<planted>.metal": (
        "static inline float3 planted_mix(float3 c, constant ComposeParams& P)\n"
        "{\n    return c * P.exposure * float(P.diskNoiseModel);\n}\n")}
    errs = audit(root, planted)
    hit = any("planted_mix" in e for e in errs)
    print("self-test: planted physics*exposure function", "DETECTED" if hit else "MISSED")
    # A physical-sky function that picks up a presentation gain must fail too.
    PHYSICS_PATH["planted_sky"] = set()
    try:
        errs = audit(root, {"<planted_sky>.metal": (
            "static inline float3 planted_sky(float3 c, constant ComposeParams& P)\n"
            "{\n    return c * P.skyCatalogGain;\n}\n")})
    finally:
        del PHYSICS_PATH["planted_sky"]
    hit2 = any("planted_sky" in e and "physical-sky" in e for e in errs)
    print("self-test: planted gain in a physical-sky function", "DETECTED" if hit2 else "MISSED")
    return 0 if (hit and hit2) else 1


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    root = Path(a.root)
    if a.self_test:
        sys.exit(self_test(root))
    errors = audit(root)
    for e in errors:
        print("FAIL", e)
    print("COMPOSE OWNERSHIP:", "FAIL" if errors else "PASS")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
