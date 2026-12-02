#!/usr/bin/env python3
"""Compare the circular-orbit kernel with Cunningham (1976) Tables 1-3."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_returning_radiation_cunningham")

# Flux transfer function Tf(y_o, y_e), isotropic emission. Values were visually
# checked against the rendered ADS PDF tables; only the circular/circular
# submatrix outside r_ms is scored because this renderer does not implement
# Cunningham's plunging-gas emitter/receiver world lines.
TABLES = {
    0.9: [
        [.333,.322,.321,.337,.378,.405,.295,.095,.007,.000],
        [.222,.226,.228,.245,.289,.351,.325,.134,.012,.000],
        [.194,.197,.193,.201,.239,.304,.320,.154,.015,.000],
        [.188,.186,.178,.180,.206,.267,.304,.169,.019,.000],
        [.191,.187,.172,.168,.189,.241,.289,.182,.022,.000],
        [.198,.193,.173,.165,.179,.228,.280,.197,.026,.000],
        [.206,.202,.178,.166,.175,.195,.275,.211,.031,.000],
        [.214,.211,.184,.169,.173,.210,.270,.224,.036,.000],
        [.223,.221,.192,.173,.174,.207,.267,.237,.041,.000],
        [.231,.232,.199,.178,.176,.206,.265,.248,.047,.000],
    ],
    0.99: [
        [.441,.411,.413,.432,.458,.479,.470,.314,.064,.001],
        [.315,.295,.297,.322,.362,.416,.478,.450,.143,.001],
        [.292,.262,.254,.268,.303,.358,.442,.509,.234,.003],
        [.297,.257,.236,.241,.267,.313,.396,.518,.327,.005],
        [.321,.270,.236,.230,.243,.275,.352,.496,.415,.008],
        [.361,.298,.249,.230,.234,.256,.314,.461,.487,.013],
        [.423,.345,.279,.245,.234,.246,.294,.418,.530,.020],
        [.494,.404,.319,.272,.251,.250,.279,.394,.569,.031],
        [.578,.476,.372,.311,.277,.265,.282,.234,.600,.050],
        [.683,.567,.440,.361,.316,.291,.294,.375,.613,.078],
    ],
    0.9981: [
        [.482,.450,.459,.486,.513,.520,.472,.331,.088,.001],
        [.351,.324,.331,.366,.418,.481,.534,.509,.226,.003],
        [.334,.291,.283,.303,.351,.419,.512,.589,.398,.008],
        [.351,.290,.270,.273,.303,.365,.466,.603,.572,.021],
        [.388,.309,.268,.263,.280,.323,.412,.575,.702,.044],
        [.450,.351,.288,.265,.269,.303,.374,.521,.787,.088],
        [.548,.424,.335,.296,.280,.296,.344,.469,.795,.170],
        [.715,.551,.423,.352,.317,.310,.336,.440,.750,.303],
        [.957,.743,.564,.457,.394,.363,.363,.414,.683,.582],
        [1.228,.977,.758,.618,.524,.466,.440,.456,.658,1.056],
    ],
}

SWIFT_SOURCE = r'''
import Foundation
let spins=[0.9,0.99,0.9981], dy=0.1, sourceDy=0.04
let ys=(0..<10).map{0.05+0.1*Double($0)}
let n=50000,ga=0.6180339887498949
for a in spins {let rp=ReturningRadiation.horizonRadius(a),risco=diskKerrISCOM(a),radii=ys.map{rp/sqrt($0)}
 for (oi,ro) in radii.enumerated(){let receiver=ReturningRadiation.EmitterFrame(r:ro,a:a);var sums=[Double](repeating:0,count:10)
  let phase=Double(oi)*0.137+Double(Int(a*10000)%97)*0.001
  for i in 0..<n {let ca=(Double(i)+0.5)/Double(n),alpha=acos(ca),sa=sqrt(max(1-ca*ca,0)),beta=2*Double.pi*((Double(i)*ga+phase).truncatingRemainder(dividingBy:1));let m=receiver.photon(alpha:alpha,beta:beta,cosA:ca,sinA:sa,up:true)
    let o=ReturningRadiation.integrate(a:a,rHorizon:rp,rIn:rp*1.001,rOut:100,r0:ro,E:m.E,L:m.L,pr0:m.pr,ptheta0:m.ptheta,up:true)
    if case .returned=o.kind {let y=pow(rp/o.rLand,2),ei=Int(round((y-0.05)/dy));if ei>=0&&ei<10&&o.rLand>risco*1.0001&&abs(y-ys[ei])<=0.5*sourceDy {let source=ReturningRadiation.OrbitFrame(r:o.rLand,a:a);let grev=max(m.E*source.ut-m.L*source.uphi,1e-12),g=1/grev;sums[ei]+=2*Double.pi/Double(n)*ca*pow(g,4)}}
  }
  let pref=pow(ro,3)/(2*Double.pi*rp*rp)
  for ei in 0..<10 {let dre=0.5*rp/pow(ys[ei],1.5)*sourceDy;print("\(a) \(oi) \(ei) \(pref*sums[ei]/dre) \(ro) \(radii[ei]) \(risco)")}
 }
}
'''


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    position = q * (len(ordered) - 1)
    lo, hi = int(position), min(int(position) + 1, len(ordered) - 1)
    t = position - lo
    return ordered[lo] * (1.0 - t) + ordered[hi] * t


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    harness = OUT / "main.swift"
    binary = OUT / "benchmark"
    harness.write_text(SWIFT_SOURCE, encoding="utf-8")
    swift_prefix, swift_env = swift_compile_prefix()
    subprocess.run(swift_prefix + [
        str(ROOT / "Blackhole/Sources/Core/Physics/ReturningRadiation.swift"),
        str(ROOT / "Blackhole/Sources/Core/Physics/DiskOrbit.swift"),
        str(harness), "-O", "-o", str(binary),
    ], cwd=ROOT, env=swift_env, check=True)
    completed = subprocess.run([str(binary)], cwd=ROOT, check=True, text=True, capture_output=True)
    errors_by_spin: dict[float, list[float]] = {spin: [] for spin in TABLES}
    cells_by_spin: dict[float, int] = {spin: 0 for spin in TABLES}
    cell_rows: list[dict[str, float | int]] = []
    for line in completed.stdout.splitlines():
        spin_s, oi_s, ei_s, value_s, ro_s, re_s, risco_s = line.split()
        spin, oi, ei = float(spin_s), int(oi_s), int(ei_s)
        value, ro, re, risco = float(value_s), float(ro_s), float(re_s), float(risco_s)
        if ro <= risco * 1.0001 or re <= risco * 1.0001:
            continue
        reference = TABLES[spin][oi][ei]
        if reference < 0.05:
            continue
        relative_error = abs(value - reference) / reference
        errors_by_spin[spin].append(relative_error)
        cell_rows.append({"spin": spin, "receiverIndex": oi, "emitterIndex": ei,
                          "actual": value, "reference": reference,
                          "relativeError": relative_error})
        cells_by_spin[spin] += 1
    rows = []
    for spin, errors in errors_by_spin.items():
        rows.append({
            "spin": spin, "scoredCells": cells_by_spin[spin],
            "medianRelativeError": percentile(errors, 0.5),
            "p90RelativeError": percentile(errors, 0.9),
            "maxRelativeError": max(errors),
        })
    passed = all(
        row["scoredCells"] >= 16
        and row["medianRelativeError"] < 0.06
        and row["p90RelativeError"] < 0.13
        and row["maxRelativeError"] < 0.18
        for row in rows
    )
    report = {
        "executed": True, "passed": passed, "rows": rows,
        "reference": "Cunningham 1976 Tables 1-3, isotropic Tf",
        "scoredDomain": "receiver and emitter both outside r_ms; Tf >= 0.05",
        "estimator": "receiver-sky deterministic low-discrepancy quadrature of equation (7a), 50000 directions, source-y window 0.04",
        "excludedDomain": "Cunningham plunging-gas world lines inside r_ms are not implemented by this renderer",
        "worstCells": sorted(cell_rows, key=lambda cell: float(cell["relativeError"]), reverse=True)[:10],
    }
    report_path = OUT / "cunningham_benchmark.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
