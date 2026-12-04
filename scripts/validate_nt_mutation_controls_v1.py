#!/usr/bin/env python3
"""H-P5: mutation controls for the NT benchmark lane, extended to H-P4.

Document 15 item 7 requires proof that a sign error, a stale product, a
wrong unit, an omitted event, an observer-dependent source and an altered
comparator are rejected.  The frozen benchmark self-test covers synthetic
spectrum / normalization / limb / taper / terminal / Gyoto-orbit-sign
mutations.  This script applies mutations to a *passed* benchmark run
(frozen corpus or a case run) and to the H-P4 renderer visible-spectrum
comparison, using the same scoring functions and the same hard thresholds:

    collision-primitive lane : bench.direct_fine_score, bench.spectrum_score
    renderer-spectrum lane   : H-P4 A (implementation) and B (end-to-end)

Renderer-side mutations re-run the production binary with one changed flag;
data-side mutations change one array.  Each control passes only if the
unmutated baseline passes and the mutant is rejected by at least one of the
declared gates.  Nothing is fitted; no threshold is changed.
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "nt-mutation-controls-v1"


def load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


bench = load("nt_finite_bench", ROOT / "scripts/benchmark_nt_finite_observer_gyoto_sim5.py")
hp4 = load("hp4_visible", ROOT / "scripts/validate_renderer_visible_spectrum_v1.py")
LUM = np.array([0.2126, 0.7152, 0.0722])


def production_arrays(collision: Path) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    records = np.fromfile(collision, dtype=bench.COLLISION_DTYPE)
    metadata = json.loads(Path(str(collision) + ".json").read_text())
    return (
        {
            "terminal": records["terminal_status"].astype(np.int64),
            "hit": records["hit"] == 1,
            "radiusM": 2.0 * records["emit_r_norm"].astype(np.float64),
            "gFactor": records["v_disk"][:, 0].astype(np.float64),
            "muEmit": -records["direct_world"][:, 3].astype(np.float64) - 1.0,
            "teffK": records["temperature"].astype(np.float64),
        },
        metadata,
    )


def external_arrays(external: dict[str, Any], r_in: float, r_out: float, n: int) -> dict[str, np.ndarray]:
    rows = bench.parse_gyoto_rows(Path(external["gyoto"]["stdout"]).read_text())
    sim5 = bench.parse_sim5_rows(Path(external["sim5"]["stdout"]).read_text())
    status = np.asarray([row["status"] for row in rows], dtype=np.int64)
    hit = status == 1
    radius = np.asarray([row["eventRadiusM"] for row in rows])
    flux = np.asarray([row["fluxErgCmMinus2SMinus1"] for row in sim5]) * bench.SIM5_CGS_TO_SI_FLUX
    teff = np.zeros(n)
    teff[hit] = (flux * bench.outer_taper(radius[hit], r_in, r_out) / bench.SIGMA_SB) ** 0.25
    return {
        "terminal": status,
        "hit": hit,
        "radiusM": radius,
        "gFactor": np.asarray([row["gFactor"] for row in rows]),
        "muEmit": np.asarray([row["muEmit"] for row in rows]),
        "teffK": teff,
    }


def primitive_lane(prod: dict, ext: dict, width: int, height: int, thresholds: dict) -> dict[str, Any]:
    direct = bench.direct_fine_score(prod, ext, thresholds)
    out: dict[str, Any] = {"directPassed": bool(direct["passed"])}
    if np.array_equal(prod["hit"], ext["hit"]):
        spectrum = bench.spectrum_score(
            bench.radiometry_for_arrays(prod, width=width, height=height, order=4),
            bench.radiometry_for_arrays(ext, width=width, height=height, order=4),
            thresholds,
        )
        out["spectrumPassed"] = bool(spectrum["passed"])
    else:
        out["spectrumPassed"] = False
    out["passed"] = out["directPassed"] and out["spectrumPassed"]
    return out


class Spectral:
    def __init__(self, nodes: np.ndarray, values: np.ndarray) -> None:
        self.nodes, self.values = nodes, values
        self.lam, self.w = hp4.renderer_grid(5.0)

    def rgb(self, prim: dict, mask: np.ndarray, f_col: float, nodes: np.ndarray | None = None) -> np.ndarray:
        dilution = 1.0 if f_col <= 1.0 else f_col**-4
        t_obs = np.maximum(prim["teffK"][mask] * f_col * prim["gFactor"][mask], 1.0)
        out, _ = hp4.visible_rgb(
            t_obs, dilution, prim["muEmit"][mask], self.lam, self.w,
            self.nodes if nodes is None else nodes, self.values,
        )
        return out


def spectrum_lane(hdr: np.ndarray, hdr_mask: np.ndarray, prod: dict, ext: dict,
                  omega_full: np.ndarray, f_col: float, spec: Spectral,
                  nodes: np.ndarray | None = None) -> dict[str, Any]:
    th = hp4.THRESHOLDS
    if not np.array_equal(hdr_mask, prod["hit"]):
        return {"maskPassed": False, "APassed": False, "BPassed": False, "passed": False}
    mask = prod["hit"]
    omega = omega_full[mask]
    hdr_rgb = hdr[mask, :3].astype(np.float64)
    ref_a = spec.rgb(prod, mask, f_col, nodes)
    pixel_max = np.max(ref_a, axis=1)
    sig = pixel_max > th["pixelSignificanceFloorOfFrameMax"] * float(np.max(pixel_max))
    a_pixel = float(np.max(np.max(np.abs(hdr_rgb - ref_a), axis=1)[sig] / pixel_max[sig]))
    a_band = float(np.max(hp4.relative(hp4.band_flux(hdr_rgb, omega), hp4.band_flux(ref_a, omega))))
    a_ok = a_pixel <= th["A_pixelMaxChannelErrorOverPixelMaxChannel"] and a_band <= th["A_bandFluxRelative"]
    if np.array_equal(ext["hit"], mask):
        ref_b = spec.rgb(ext, mask, f_col, nodes)
        b_band = float(np.max(hp4.relative(hp4.band_flux(hdr_rgb, omega), hp4.band_flux(ref_b, omega))))
        b_ok = b_band <= th["B_bandFluxRelative"]
    else:
        b_band, b_ok = math.nan, False
    return {
        "maskPassed": True,
        "APixel": a_pixel, "ABand": a_band, "APassed": bool(a_ok),
        "BBand": b_band, "BPassed": bool(b_ok),
        "passed": bool(a_ok and b_ok),
    }


def render(command: list[str], out: Path, extra: list[str], hdr: bool) -> tuple[Path, Path | None]:
    out.mkdir(parents=True, exist_ok=False)
    cmd = list(command)
    collision = out / "collisions.bin"
    cmd[cmd.index("--output") + 1] = str(collision)
    cmd[cmd.index("--image-out") + 1] = str(out / "preview.png")
    # later occurrences of a flag win in the renderer's argument parser? Do not
    # rely on it: replace in place when present.
    tail: list[str] = []
    i = 0
    while i < len(extra):
        flag, value = extra[i], extra[i + 1]
        if flag in cmd:
            cmd[cmd.index(flag) + 1] = value
        else:
            tail += [flag, value]
        i += 2
    cmd += tail
    hdr_path = None
    if hdr:
        hdr_path = out / "raw.hdr.f32"
        cmd += ["--hdr-intermediate", "--hdr-out", str(hdr_path)]
    env = dict(os.environ)
    env.pop("BH_METALLIB_PATH", None)
    done = subprocess.run(cmd, cwd=str(ROOT), env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=1800)
    (out / "renderer.log").write_text(done.stdout + "\n--- stderr ---\n" + done.stderr)
    if done.returncode != 0:
        raise RuntimeError(f"render failed in {out}")
    return collision, hdr_path


def load_hdr(path: Path, width: int, height: int, hit: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    raw = np.fromfile(path, dtype="<f4").reshape(height, width, 4)
    for candidate in (raw, raw[::-1]):
        flat = candidate.reshape(-1, 4)
        if np.array_equal(flat[:, 3] == 2.0, hit):
            return flat, flat[:, 3] == 2.0
    flat = raw.reshape(-1, 4)
    return flat, flat[:, 3] == 2.0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--benchmark-report", type=Path, required=True)
    parser.add_argument("--run", default="pixel_fine")
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--expected-binary-sha256", required=True)
    parser.add_argument("--expected-metallib-sha256", required=True)
    parser.add_argument("--expected-pair-manifest-sha256", required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--r-in-m", type=float, default=6.0)
    args = parser.parse_args()

    product = bench.renderer_product_state(
        args.binary,
        expected_binary_sha256=args.expected_binary_sha256,
        expected_metallib_sha256=args.expected_metallib_sha256,
        expected_manifest_sha256=args.expected_pair_manifest_sha256,
    )
    report = json.loads(args.benchmark_report.read_text())
    full = report["fullComparison"]
    thresholds = json.loads(bench.CONTRACT_PATH.read_text())["hardThresholds"]
    production = full["productionRuns"][args.run]
    external = full["externalRuns"][args.run]
    width, height = int(production["width"]), int(production["height"])
    collision = Path(production["collision64"])
    if hp4.sha256_file(collision) != production["collision64SHA256"]:
        raise SystemExit("benchmark collision64 changed since the report")
    prod, metadata = production_arrays(collision)
    r_out = 2.0 * float(metadata["rcp"])
    ext = external_arrays(external, args.r_in_m, r_out, width * height)
    omega = bench.pixel_solid_angles(width, height, float(metadata["fov"])).reshape(-1)
    f_col = max(float(metadata["diskColorFactor"]), 1.0)
    nodes, values = hp4.load_cmf_table(hp4.CMF_PATH)
    spec = Spectral(nodes, values)
    command = list(production["command"])
    args.out_dir.mkdir(parents=True, exist_ok=False)

    _, base_hdr_path = render(command, args.out_dir / "baseline_hdr", [], hdr=True)
    base_hdr, base_mask = load_hdr(base_hdr_path, width, height, prod["hit"])
    baseline = {
        "primitive": primitive_lane(prod, ext, width, height, thresholds),
        "spectrum": spectrum_lane(base_hdr, base_mask, prod, ext, omega, f_col, spec),
    }

    def mutated(arrays: dict, **changes: np.ndarray) -> dict:
        out = {key: value.copy() for key, value in arrays.items()}
        out.update(changes)
        return out

    controls: list[dict[str, Any]] = []

    def control(cid: str, family: str, fn: Callable[[], dict[str, Any]]) -> None:
        try:
            result = fn()
            rejected = not result.get("passed", True)
            controls.append({"id": cid, "family": family, "rejected": bool(rejected), "result": result})
        except bench.PreparationError as error:
            controls.append({"id": cid, "family": family, "rejected": True,
                             "result": {"raised": type(error).__name__, "message": str(error)[:300]}})
        except Exception as error:  # an unexpected crash is not a rejection
            controls.append({"id": cid, "family": family, "rejected": False,
                             "result": {"crashed": type(error).__name__, "message": str(error)[:300]}})

    # --- stale product -----------------------------------------------------
    def stale(kind: str) -> dict[str, Any]:
        expected = {
            "expected_binary_sha256": args.expected_binary_sha256,
            "expected_metallib_sha256": args.expected_metallib_sha256,
            "expected_manifest_sha256": args.expected_pair_manifest_sha256,
        }
        expected[kind] = "0" * 64
        bench.renderer_product_state(args.binary, **expected)
        return {"passed": True}

    control("STALE_PRODUCT_BINARY_REJECTED", "stale product", lambda: stale("expected_binary_sha256"))
    control("STALE_PRODUCT_METALLIB_REJECTED", "stale product", lambda: stale("expected_metallib_sha256"))
    control("STALE_PRODUCT_MANIFEST_REJECTED", "stale product", lambda: stale("expected_manifest_sha256"))

    # --- wrong unit: mass in grams (1000x heavier hole, cooler disk) -------
    def wrong_unit_mass() -> dict[str, Any]:
        mass_kg = float(command[command.index("--bh-mass") + 1])
        grams = ["--bh-mass", f"{mass_kg * 1000.0:.17g}"]
        # the HDR (lite32) route writes no collision64: render each separately
        mut_collision, _ = render(command, args.out_dir / "mut_mass_grams", grams, hdr=False)
        _, mut_hdr = render(command, args.out_dir / "mut_mass_grams_hdr", grams, hdr=True)
        mprod, mmeta = production_arrays(mut_collision)
        mass_gate = abs(float(mmeta["observerMassSolar"]) / float(metadata["observerMassSolar"]) - 1.0) <= 2.0e-7
        hdr, mask = load_hdr(mut_hdr, width, height, mprod["hit"])
        lane = primitive_lane(mprod, ext, width, height, thresholds)
        # the end-to-end spectrum lane compares the mutant HDR with primitives
        # of the declared (unmutated) case
        spec_lane = spectrum_lane(hdr, mask, prod, ext, omega, f_col, spec)
        return {"metadataMassGate": mass_gate, "primitive": lane, "spectrum": spec_lane,
                "passed": mass_gate and lane["passed"] and spec_lane["passed"]}

    control("WRONG_UNIT_MASS_GRAMS_REJECTED", "wrong unit", wrong_unit_mass)

    # --- sign / kinematics errors -------------------------------------------
    def mirrored_renderer() -> dict[str, Any]:
        # left-right parity error: approaching and receding sides swapped
        def mirror(a: np.ndarray) -> np.ndarray:
            return a.reshape(height, width)[:, ::-1].reshape(-1)
        mprod = {key: mirror(value) for key, value in prod.items()}
        hdr = base_hdr.reshape(height, width, 4)[:, ::-1].reshape(-1, 4)
        return {"primitive": primitive_lane(mprod, ext, width, height, thresholds),
                "spectrumB": spectrum_lane(hdr, hdr[:, 3] == 2.0, mprod, ext, omega, f_col, spec),
                "passed": primitive_lane(mprod, ext, width, height, thresholds)["passed"]
                and spectrum_lane(hdr, hdr[:, 3] == 2.0, mprod, ext, omega, f_col, spec)["BPassed"]}

    control("RENDERER_PARITY_SIGN_ERROR_REJECTED", "sign error", mirrored_renderer)

    def g_inverted() -> dict[str, Any]:
        # sign error in the redshift exponent: g -> 1/g on the renderer side
        mprod = mutated(prod, gFactor=np.where(prod["hit"], 1.0 / np.maximum(prod["gFactor"], 1e-30), prod["gFactor"]))
        return primitive_lane(mprod, ext, width, height, thresholds)

    control("REDSHIFT_EXPONENT_SIGN_ERROR_REJECTED", "sign error", g_inverted)

    def static_disk() -> dict[str, Any]:
        mut_collision, _ = render(command, args.out_dir / "mut_orbital_boost_0",
                                  ["--disk-orbital-boost", "0", "--disk-orbital-boost-inner", "0",
                                   "--disk-orbital-boost-outer", "0"], hdr=False)
        mprod, _ = production_arrays(mut_collision)
        return primitive_lane(mprod, ext, width, height, thresholds)

    control("RENDERER_NONROTATING_DISK_REJECTED", "sign error", static_disk)

    # --- omitted event ------------------------------------------------------
    hit_indices = np.flatnonzero(prod["hit"])
    drop = int(hit_indices[len(hit_indices) // 2])

    def omitted_event_primitive() -> dict[str, Any]:
        hit = prod["hit"].copy(); hit[drop] = False
        terminal = prod["terminal"].copy(); terminal[drop] = 3
        return primitive_lane(mutated(prod, hit=hit, terminal=terminal), ext, width, height, thresholds)

    def omitted_event_hdr() -> dict[str, Any]:
        hdr = base_hdr.copy(); hdr[drop] = (0.0, 0.0, 0.0, -2.0)
        return spectrum_lane(hdr, hdr[:, 3] == 2.0, prod, ext, omega, f_col, spec)

    control("OMITTED_EVENT_PRIMITIVE_REJECTED", "omitted event", omitted_event_primitive)
    control("OMITTED_EVENT_HDR_REJECTED", "omitted event", omitted_event_hdr)

    # --- observer-dependent source -----------------------------------------
    # source T_eff that depends on the viewing direction (1% per unit mu)
    def observer_dependent(scale: float) -> dict[str, Any]:
        teff = np.where(prod["hit"], prod["teffK"] * (1.0 + scale * prod["muEmit"]), prod["teffK"])
        mprod = mutated(prod, teffK=teff)
        lane = primitive_lane(mprod, ext, width, height, thresholds)
        # a renderer shading that source writes this HDR:
        hdr = base_hdr.copy()
        hdr[prod["hit"], :3] = spec.rgb(mprod, prod["hit"], f_col)
        sl = spectrum_lane(hdr, prod["hit"], prod, ext, omega, f_col, spec)
        return {"primitive": lane, "spectrum": sl, "passed": lane["passed"] and sl["passed"]}

    control("OBSERVER_DEPENDENT_SOURCE_REJECTED", "observer-dependent source", lambda: observer_dependent(0.01))

    def doppler_double_count() -> dict[str, Any]:
        # source temperature boosted by g on top of T_obs = g T (double counting)
        teff = np.where(prod["hit"], prod["teffK"] * prod["gFactor"], prod["teffK"])
        return primitive_lane(mutated(prod, teffK=teff), ext, width, height, thresholds)

    control("DOPPLER_DOUBLE_COUNT_REJECTED", "observer-dependent source", doppler_double_count)

    # --- altered comparator -------------------------------------------------
    def altered_sim5() -> dict[str, Any]:
        mext = mutated(ext, teffK=ext["teffK"] * 1.002)
        lane = primitive_lane(prod, mext, width, height, thresholds)
        sl = spectrum_lane(base_hdr, base_mask, prod, mext, omega, f_col, spec)
        return {"primitive": lane, "spectrumB": sl, "passed": lane["passed"] and sl["BPassed"]}

    def altered_gyoto_g() -> dict[str, Any]:
        return primitive_lane(prod, mutated(ext, gFactor=ext["gFactor"] * (1.0 + 1.0e-3)), width, height, thresholds)

    def altered_cmf() -> dict[str, Any]:
        return spectrum_lane(base_hdr, base_mask, prod, ext, omega, f_col, spec, nodes=nodes + 2.0)

    control("ALTERED_COMPARATOR_SIM5_FLUX_REJECTED", "altered comparator", altered_sim5)
    control("ALTERED_COMPARATOR_GYOTO_G_REJECTED", "altered comparator", altered_gyoto_g)
    control("ALTERED_COMPARATOR_CIE_TABLE_REJECTED", "altered comparator", altered_cmf)

    # --- H-P4 renderer-spectrum mutations ----------------------------------
    def renderer_flag(name: str, extra: list[str]) -> dict[str, Any]:
        _, hdr_path = render(command, args.out_dir / name, extra, hdr=True)
        hdr, mask = load_hdr(hdr_path, width, height, prod["hit"])
        return spectrum_lane(hdr, mask, prod, ext, omega, f_col, spec)

    control("RENDERER_GREY_EDDINGTON_LIMB_LAW_REJECTED", "renderer spectrum",
            lambda: renderer_flag("mut_limb_grey", ["--thin-limb-law", "grey-eddington-mono-v1"]))
    control("RENDERER_COLOR_FACTOR_REJECTED", "renderer spectrum",
            lambda: renderer_flag("mut_fcol_1p7", ["--fcol", "1.7"]))
    control("RENDERER_COARSE_SPECTRAL_STEP_REJECTED", "renderer spectrum",
            lambda: renderer_flag("mut_spectral_step_25", ["--spectral-step", "25"]))

    baseline_ok = baseline["primitive"]["passed"] and baseline["spectrum"]["passed"]
    families = sorted({c["family"] for c in controls})
    passed = baseline_ok and all(c["rejected"] for c in controls)
    out = {
        "schema": SCHEMA,
        "generatedUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PASS-MUTATION-CONTROLS" if passed else "FAIL-MUTATION-CONTROLS",
        "passed": passed,
        "benchmarkReport": str(args.benchmark_report),
        "benchmarkReportSHA256": hp4.sha256_file(args.benchmark_report),
        "run": args.run,
        "rendererProduct": {"binarySHA256": product["binarySHA256"] if "binarySHA256" in product else args.expected_binary_sha256},
        "contractThresholds": thresholds,
        "hp4Thresholds": hp4.THRESHOLDS,
        "baseline": baseline,
        "baselinePassed": baseline_ok,
        "families": families,
        "controls": controls,
        "validatorSHA256": hp4.sha256_file(Path(__file__).resolve()),
    }
    path = args.out_dir / "nt_mutation_controls.json"
    path.write_text(json.dumps(out, indent=2, sort_keys=True, default=float) + "\n")
    print(json.dumps({
        "status": out["status"],
        "baselinePassed": baseline_ok,
        "controls": {c["id"]: c["rejected"] for c in controls},
        "report": str(path),
        "reportSHA256": hp4.sha256_file(path),
    }, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
