#!/usr/bin/env python3
"""Compare returning-radiation trends with the official HEASARC KERRBB model.

This is deliberately a trend gate, not a pointwise spectrum-equality claim:
KERRBB predicts a fully observer-transferred X-ray spectrum, while the Swift
kernel in this repository produces a local radial heating LUT consumed later
by the renderer.  The radius-resolved equality gate lives in the Cunningham
benchmark; this companion check verifies the expected spectral hardening.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_returning_radiation_kerrbb")
DEFAULT_PREFIX = Path(
    os.environ.get("BH_XSPEC_PREFIX", "/private/tmp/xspec-heasarc-env")
)

SWIFT_SOURCE = r'''
import Foundation
var rows: [[String: Any]] = []
for spin in [0.9, 0.99, 0.9981] {
    let rIn = diskKerrISCOM(spin)
    let rOut = 40.0
    let result = ReturningRadiation.compute(
        config: .init(spin: spin, rInner: rIn, rOuter: rOut,
                      strength: 1.0, bounces: 1, radialSamples: 96,
                      emitterSamples: 48, polarSamples: 10, azimuthSamples: 14),
        fluxNT: { ReturningRadiation.ntFluxShape($0, rms: rIn, a: spin) })
    let dlnr = log(rOut / rIn) / Double(result.radii.count - 1)
    let peakNT = result.radii.map { ReturningRadiation.ntFluxShape($0, rms: rIn, a: spin) }.max() ?? 0.0
    var off = 0.0, on = 0.0, maxWeightedEnhancement = 1.0
    for i in result.radii.indices {
        let r = result.radii[i]
        let localNT = ReturningRadiation.ntFluxShape(r, rms: rIn, a: spin)
        let weight = localNT
            * ReturningRadiation.properAnnulusArea(r: r, a: spin, dlnr: dlnr)
        off += weight
        on += weight * pow(result.enhancement[i], 4.0)
        if localNT > 1e-3 * peakNT {
            maxWeightedEnhancement = max(maxWeightedEnhancement, result.enhancement[i])
        }
    }
    rows.append(["spin": spin, "localFluxRatio": on / max(off, 1e-30),
                 "returnedIncidentPowerFraction": result.returnedIncidentPowerFraction,
                 "maxTemperatureEnhancementWhereNTIsResolved": maxWeightedEnhancement])
}
let data = try! JSONSerialization.data(withJSONObject: rows, options: [.prettyPrinted, .sortedKeys])
print(String(data: data, encoding: .utf8)!)
'''


def strictly_increasing(values: list[float]) -> bool:
    return all(b > a for a, b in zip(values, values[1:]))


def worker(swift_json: Path) -> int:
    import numpy as np
    from xspec import AllData, AllModels, Model, Plot, Xset

    Xset.chatter = 0
    AllData.dummyrsp(0.01, 20.0, 1600, "log")
    Plot.device = "/null"
    Plot.xAxis = "keV"
    local = {float(row["spin"]): row for row in json.loads(swift_json.read_text())}
    rows = []
    for spin in [0.9, 0.99, 0.9981]:
        model = Model("kerrbb")
        # eta=0, inclination=45 deg, 10 Msun, Mdot=1e18 g/s, 10 kpc,
        # f_col=1.7, isotropic emission (lflag=0), unit normalization.
        model.setPars({1: 0.0, 2: spin, 3: 45.0, 4: 10.0, 5: 1.0,
                       6: 10.0, 7: 1.7, 8: 0.0, 9: 0.0, 10: 1.0})
        Plot("model")
        energy = np.asarray(Plot.x(), dtype=float)
        off = np.asarray(Plot.model(), dtype=float)
        model(8).values = 1.0
        Plot("model")
        on = np.asarray(Plot.model(), dtype=float)
        width = np.gradient(energy)
        bolometric_ratio = float(np.sum(energy * on * width) / np.sum(energy * off * width))
        low = (energy >= 0.2) & (energy <= 0.5)
        high = (energy >= 3.0) & (energy <= 10.0)
        low_ratio = float(np.sum(on[low] * width[low]) / np.sum(off[low] * width[low]))
        high_ratio = float(np.sum(on[high] * width[high]) / np.sum(off[high] * width[high]))
        row = dict(local[spin])
        row.update({"kerrbbBolometricRatio": bolometric_ratio,
                    "kerrbbLowEnergyRatio": low_ratio,
                    "kerrbbHighEnergyRatio": high_ratio})
        rows.append(row)
        AllModels.clear()

    kerrbb_bolometric = [row["kerrbbBolometricRatio"] for row in rows]
    local_flux = [row["localFluxRatio"] for row in rows]
    passed = (
        strictly_increasing(kerrbb_bolometric)
        and strictly_increasing(local_flux)
        and all(row["kerrbbHighEnergyRatio"] > row["kerrbbLowEnergyRatio"] > 1.0 for row in rows)
        and all(1.0 < ratio < 2.0 for ratio in local_flux)
    )
    report = {
        "executed": True,
        "passed": passed,
        "rows": rows,
        "xspecVersion": Xset.version[1],
        "reference": "official HEASARC XSPEC KERRBB, rflag=0 versus rflag=1",
        "scope": "spectral hardening and spin trend only",
        "nonEqualityReason": "KERRBB is an observer-transferred X-ray spectrum; the Swift value is local emitted flux before the renderer's observer transfer.",
    }
    report_path = OUT / "kerrbb_benchmark.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    return 0 if passed else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--xspec-prefix", type=Path, default=DEFAULT_PREFIX)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--swift-json", type=Path)
    args = parser.parse_args()
    if args.worker:
        if args.swift_json is None:
            parser.error("--worker requires --swift-json")
        return worker(args.swift_json)

    OUT.mkdir(parents=True, exist_ok=True)
    headas = args.xspec_prefix / "heasoft"
    xspec_python = args.xspec_prefix / "bin/python"
    model_data = headas / "spectral/modelData/kerrbb.fits"
    if not xspec_python.exists() or not model_data.exists():
        raise SystemExit(
            "XSPEC/KERRBB not found. Install the official HEASARC XSPEC package "
            "and kerrbb.fits, then pass --xspec-prefix."
        )
    harness = OUT / "main.swift"
    binary = OUT / "swift_kernel"
    swift_json = OUT / "swift_kernel.json"
    harness.write_text(SWIFT_SOURCE, encoding="utf-8")
    swift_prefix, swift_env = swift_compile_prefix()
    subprocess.run(swift_prefix + [
        str(ROOT / "Blackhole/Sources/Core/Physics/ReturningRadiation.swift"),
        str(ROOT / "Blackhole/Sources/Core/Physics/DiskOrbit.swift"),
        str(harness), "-O", "-o", str(binary),
    ], cwd=ROOT, env=swift_env, check=True)
    completed = subprocess.run([str(binary)], cwd=ROOT, check=True, text=True, capture_output=True)
    swift_json.write_text(completed.stdout, encoding="utf-8")

    env = os.environ.copy()
    env["HEADAS"] = str(headas)
    env["PATH"] = f"{headas / 'bin'}:{args.xspec_prefix / 'bin'}:{env.get('PATH', '')}"
    env["PYTHONPATH"] = f"{headas / 'lib/python'}:{env.get('PYTHONPATH', '')}"
    env["DYLD_LIBRARY_PATH"] = f"{headas / 'lib'}:{args.xspec_prefix / 'lib'}:{env.get('DYLD_LIBRARY_PATH', '')}"
    env["LD_LIBRARY_PATH"] = str(headas / "lib")
    env["LHEA_HELP"] = str(headas / "help")
    env["PGPLOT_FONT"] = str(headas / "lib/grfont.dat")
    env["PGPLOT_RGB"] = str(headas / "lib/rgb.txt")
    env["PFILES"] = f"{Path.home() / 'pfiles'};{headas / 'syspfiles'}"
    return subprocess.run([
        str(xspec_python), str(Path(__file__).resolve()), "--worker",
        "--swift-json", str(swift_json), "--xspec-prefix", str(args.xspec_prefix),
    ], cwd=ROOT, env=env, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
