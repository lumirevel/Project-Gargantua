#!/usr/bin/env python3
"""Validator for contract 25 (docs/realism/25_accretion_regime_selector_v1.md).

Runs gates R-G1 .. R-G6 and writes <out>/report.json.  stdlib only.

  python3 -I scripts/validate_accretion_regime_selector_v1.py \
      --repo <this checkout> --parent-repo <checkout at the parent commit> \
      --parent-commit fe13602 --derived-data <DerivedData of a built product> --out <dir>
"""
import argparse
import array
import importlib.util
import json
import math
import os
import subprocess
import sys
from pathlib import Path

MSUN_KG = 1.989e30


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rel(a, b):
    if a == b:
        return 0.0
    return abs(a - b) / max(abs(a), abs(b))


# Design-doc table (P1 values): regime and boundary per case, in prototype CASES order.
EXPECTED = [
    ("hot-adaf", []), ("hot-adaf", []), ("thin", ["hot|thin"]), ("thin", ["thin|slim"]),
    ("thin", ["thin|slim"]), ("super-eddington", []), ("super-eddington", []), ("hot-adaf", ["adaf|lhaf"]),
]


def feeding_text(f):
    if f["kind"] == "agn":
        return "nucleus"
    if f["kind"] == "explicit":
        return f"rout:{f['r_out_rs']!r}"
    if f.get("wind_fed"):
        return "wind"
    return f"binary:{f['p_orb_days']!r},{f['donor_msun']!r}"


def gate_rg1(proto, sel):
    rows, ok = [], True
    for case, (exp_reg, exp_bnd) in zip(proto.CASES, EXPECTED):
        name, m, mdot, mdot_yr, a, alpha, feeding = case
        p = proto.run(*case)
        rec = sel.evaluate(m * MSUN_KG, mdot, mdot_yr, a, "kerr", alpha, feeding_text(feeding), None, strict=False)
        d = rec["derived"]
        pairs = [("mdot", p["mdot"], rec["inputs"]["mdot"]), ("eta", p["eta"], d["eta"]["value"]),
                 ("rIsco", p["r_isco_rs"], d["rIscoRs"]["value"]),
                 ("l", p["L_over_LEdd_if_thin"], d["lOverLEdd"]["value"])]
        if "rOutRs" in d and d["rOutRs"]["value"] is not None:
            pairs.append(("rOut", p["r_out_rs"], d["rOutRs"]["value"]))
        if "maxHOverRRad" in d:
            pairs.append(("maxHOverR", p["max_HoverR_rad"], d["maxHOverRRad"]["value"]))
            pairs.append(("tPeak", p["Teff_peak_K"], d["tPeakK"]["value"]))
        worst = max(rel(x, y) for _, x, y in pairs)
        good = (rec["regime"] == exp_reg == p["regime"] and rec["boundary"] == exp_bnd == p["boundary"]
                and worst <= 1e-12)
        ok &= good
        rows.append({"case": name, "regime": rec["regime"], "boundary": rec["boundary"],
                     "worstRel": worst, "pass": good})
    return ok, rows


ANCHORS = [
    # (name, computed by, hand/literature value, relative tolerance)
    ("MdotEdd(1 Msun) g/s, 10 L_Edd/c^2, kappa 0.4", lambda sel: sel.l_edd(1.0) / (0.1 * sel.C ** 2), 1.39e18, 5e-3),
    ("eta(a=0) = 1 - sqrt(8/9)", lambda sel: sel.eta_nt(0.0), 1 - math.sqrt(8 / 9), 1e-12),
    ("eta(a=0.8), NT table 0.1221", lambda sel: sel.eta_nt(0.8), 0.1221, 1e-3),
    ("r_isco(a=-1 limit) 9 M", lambda sel: sel.r_isco_m(-0.999999), 9.0, 1e-4),
    ("r_sg quasar 1e8 Msun l 0.1 alpha 0.1 [r_s]", lambda sel: 0.5 * 2150 * 0.1 ** (-2 / 9) * 0.1 ** (4 / 9) * 0.1 ** (2 / 9), 386.3, 1e-3),
]


def gate_rg1_anchors(sel):
    rows, ok = [], True
    for name, fn, ref, tol in ANCHORS:
        v = fn(sel)
        good = rel(v, ref) <= tol
        ok &= good
        rows.append({"anchor": name, "value": v, "reference": ref, "tol": tol, "pass": good})
    # Selector paths for the two hand-checked radii.
    q = sel.evaluate(1e8 * MSUN_KG, 0.1 * 0.1 / sel.eta_nt(0.8), None, 0.8, "kerr", 0.1, "nucleus", None, strict=False)
    lmc = sel.evaluate(7 * MSUN_KG, 0.1 * 0.1 / sel.eta_nt(0.25), None, 0.25, "kerr", 0.1, "binary:1.7,3.6", None,
                       strict=False)
    for name, v, ref, tol in (("selector r_out quasar", q["derived"]["rOutRs"]["value"], 386.3, 1e-3),
                              ("selector r_out LMC X-3 (Eggleton by hand)", lmc["derived"]["rOutRs"]["value"], 1.745e5, 5e-3)):
        good = rel(v, ref) <= tol
        ok &= good
        rows.append({"anchor": name, "value": v, "reference": ref, "tol": tol, "pass": good})
    return ok, rows


def gate_rg2(sel):
    rows, ok = [], True
    eps = 1e-9
    for alpha in (0.05, 0.1, 0.3):
        for a in (0.0, 0.8):
            eta = sel.eta_nt(a)
            edges = [("adaf", 0.2 * alpha ** 2, "hot-adaf", "hot-lhaf", "adaf|lhaf"),
                     ("lhaf", 0.07 * alpha, "hot-lhaf", "thin", "hot|thin"),
                     ("thin", 0.3 * 0.1 / eta, "thin", "slim", "thin|slim"),
                     ("slim", 1.0 * 0.1 / eta, "slim", "super-eddington", "slim|super")]
            for tag, x0, below, above, bname in edges:
                rb = sel.classify(x0 * (1 - eps), a, alpha)[0]
                ra = sel.classify(x0 * (1 + eps), a, alpha)[0]
                b_in = [bname in sel.classify(x0 * f, a, alpha)[1] for f in
                        (3 * (1 - eps), 3 * (1 + eps), (1 / 3) * (1 + eps), (1 / 3) * (1 - eps))]
                good = rb == below and ra == above and b_in == [True, False, True, False]
                ok &= good
                rows.append({"alpha": alpha, "a": a, "edge": tag, "below": rb, "above": ra,
                             "band": b_in, "pass": good})
    return ok, rows


def pipeline(repo, dd, args, log):
    env = dict(os.environ, BH_DERIVED_DATA_PATH=str(dd))
    with open(log, "w") as fh:
        r = subprocess.run(["./Blackhole/run_pipeline.sh", "--no-build"] + args, cwd=repo, env=env,
                           stdout=fh, stderr=subprocess.STDOUT)
    return r.returncode, Path(log).read_text(errors="replace")


def eta_of(sel, a):
    return sel.eta_nt(a)


def gate_rg3(repo, dd, out, sel):
    m8, m7 = str(1e8 * MSUN_KG), str(7 * MSUN_KG)
    q_mdot = repr(0.08 * 0.1 / sel.eta_nt(0.8))
    x_mdot = repr(0.08 * 0.1 / sel.eta_nt(0.25))
    q = ["--bh-mass", m8, "--metric", "kerr", "--spin", "0.8", "--accretion-feeding", "nucleus"]
    qt = q + ["--accretion-mdot", q_mdot]
    x = ["--bh-mass", m7, "--metric", "kerr", "--spin", "0.25", "--accretion-mdot", x_mdot,
         "--accretion-feeding", "binary:1.7,3.6"]
    # (case, args, expected substring of the refusal message)
    cases = [
        ("hot-adaf", q + ["--accretion-mdot", "1e-4"], "regime hot-adaf"),
        ("hot-lhaf", q + ["--accretion-mdot", "0.004"], "regime hot-lhaf"),
        ("slim", q + ["--accretion-mdot", repr(0.5 * 0.1 / sel.eta_nt(0.8))], "regime slim"),
        ("super-eddington", q + ["--accretion-mdot", "50"], "regime super-eddington"),
        ("wind", x[:-2] + ["--accretion-feeding", "wind"], "wind-fed"),
        ("binary-no-override", x, "exceeds the Kerr-Schild thin route limit"),
        ("override-20000", x + ["--accretion-override", "rcp=20000"], "exceeds the Kerr-Schild thin route limit"),
        ("override-below-isco", x + ["--accretion-override", "rcp=0.5"], "must exceed 1.5 r_isco"),
        ("schwarzschild-auto", ["--bh-mass", m8, "--metric", "schwarzschild", "--accretion-feeding", "nucleus",
                                "--accretion-mdot", repr(0.08 * 0.1 / sel.eta_nt(0.0))], "render needs --metric kerr"),
        ("kerr-spin-0", ["--bh-mass", m8, "--metric", "kerr", "--spin", "0", "--accretion-feeding", "nucleus",
                         "--accretion-mdot", repr(0.08 * 0.1 / sel.eta_nt(0.0))], "render needs --metric kerr"),
        ("mdot-0", q + ["--accretion-mdot", "0"], "--accretion-mdot must be finite and > 0"),
        ("mdot-negative", q + ["--accretion-mdot", "-1"], "--accretion-mdot must be finite and > 0"),
        ("mdot-not-number", q + ["--accretion-mdot", "abc"], "is not a number"),
        ("spin-0.9995", ["--bh-mass", m8, "--metric", "kerr", "--spin", "0.9995", "--accretion-feeding", "nucleus",
                         "--accretion-mdot", q_mdot], "--spin must satisfy"),
        ("spin-minus-1", ["--bh-mass", m8, "--metric", "kerr", "--spin", "-1", "--accretion-feeding", "nucleus",
                          "--accretion-mdot", q_mdot], "--spin must satisfy"),
        ("alpha-0.005", qt + ["--accretion-alpha", "0.005"], "--accretion-alpha must lie"),
        ("missing-mass", ["--metric", "kerr", "--spin", "0.8", "--accretion-feeding", "nucleus",
                          "--accretion-mdot", q_mdot], "--bh-mass <kg> is required"),
        ("missing-metric", ["--bh-mass", m8, "--spin", "0.8", "--accretion-feeding", "nucleus",
                            "--accretion-mdot", q_mdot], "--metric kerr|schwarzschild is required"),
        ("both-rates", qt + ["--accretion-mdot-msun-yr", "1.0"], "exactly one of"),
        ("duplicate-spin", qt + ["--spin", "0.3"], "--spin given more than once"),
        ("missing-output", qt, "--output <path> is required"),
        ("image-out-alias", qt + ["--image-out", str(out / "rg3_alias.png")], "--image-out"),
        ("kerr-chart-bl", qt + ["--kerr-chart", "bl"], "--kerr-chart bl"),
        ("teff-model", qt + ["--teff-model", "power"], "--teff-model power"),
        ("disk-mode-thick", qt + ["--disk-mode", "thick"], "--disk-mode thick"),
        ("source-model", qt + ["--source-model", "grmhd-hot-flow-diagnostic"], "is not a thin route"),
    ]
    for flag, val in (("--disk-mdot-edd", "0.1"), ("--mdot-edd", "0.1"), ("--rcp", "20"),
                      ("--disk-radiative-efficiency", "0.1"), ("--eta", "0.1"), ("--disk-peak-temperature", "1e7"),
                      ("--disk-physics", "thin"), ("--disk-physics-mode", "thin"), ("--science-regime", "x")):
        cases.append((f"conflict{flag}", qt + [flag, val], f"{flag} conflicts with --accretion auto"))
    rows, ok = [], True
    for name, args, expect in cases:
        png = out / f"rg3_{name}.png"
        for stale in (png, Path(str(png) + ".accretion.json")):
            if stale.exists():
                stale.unlink()
        extra = [] if name in ("missing-output", "image-out-alias") else ["--output", str(png)]
        rc, text = pipeline(repo, Path(dd), ["--accretion", "auto"] + args + ["--width", "64", "--height", "36"]
                            + extra, out / f"rg3_{name}.log")
        msg = next((ln for ln in text.splitlines() if "error: accretion:" in ln), "")
        good = rc == 2 and expect in msg and not png.exists() and not (out / "rg3_alias.png").exists()
        ok &= good
        rows.append({"case": name, "rc": rc, "expect": expect, "message": msg, "pass": good})
    return ok, rows


def hdr_nonfinite(path):
    a = array.array("f")
    with open(path, "rb") as fh:
        a.frombytes(fh.read())
    return sum(1 for v in a if not math.isfinite(v)), len(a)


# Contract 25, R-G5: verbatim.
R_G5_T3 = ("--maxSteps 20000 --preset realistic --bh-mass 1.989e38 --fcol 1.0 --background off --look linear "
           "--spin 0.8 --metric kerr --kerr-chart ks --source-model mri-eddy-volume-v1 --disk-mode thin "
           "--realism-profile mri-eddy-thin-disk-v1 --disk-volume-ks-v1 1 --thin-limb-law grey-eddington-mono-v1 "
           "--disk-model flow --disk-turbulence 0.8 --disk-precision-texture 0.0 --disk-cloud-coverage 0.0 "
           "--disk-cloud-optical-depth 10.0 --disk-cloud-aspect 1.5 --teff-model nt "
           "--presentation-mode camera-rendered --disk-cloud-porosity 0 --mri-eddy-physics v2 "
           "--disk-cloud-relief 1.0 --disk-mdot-edd 0.001 --camX 30 --camZ 0.4 --fov 57.3 --roll 7 --rcp 20 "
           "--tile-size 64 --width 640 --height 360 --ssaa 1 --disk-time 0 --exposure-mode auto "
           "--hdr-intermediate")

SCENE = ["--camX", "30", "--camZ", "3", "--fov", "60", "--roll", "0", "--width", "640", "--height", "360",
         "--ssaa", "1", "--disk-time", "0", "--exposure-mode", "auto", "--hdr-intermediate", "--tile-size", "64"]
SIDECAR_FIELDS = ("schema", "selectorSHA256", "inputs", "conventions", "regime", "boundary", "thresholds",
                  "derived", "emittedFlags", "departures", "renderOutput", "sourceModel")


def gate_rg4(repo, dd, out, sel):
    scenes = {
        "Q": ["--bh-mass", str(1e8 * MSUN_KG), "--metric", "kerr", "--spin", "0.8",
              "--accretion-mdot", repr(0.08 * 0.1 / sel.eta_nt(0.8)), "--accretion-feeding", "nucleus"],
        "X": ["--bh-mass", str(7 * MSUN_KG), "--metric", "kerr", "--spin", "0.25",
              "--accretion-mdot", repr(0.08 * 0.1 / sel.eta_nt(0.25)), "--accretion-feeding", "binary:1.7,3.6",
              "--accretion-override", "rcp=5000"],
    }
    rows, ok = [], True
    for sid, args in scenes.items():
        png, hdr = out / f"rg4_{sid}.png", out / f"rg4_{sid}.hdr.f32"
        rc, _ = pipeline(repo, Path(dd), ["--accretion", "auto"] + args + SCENE +
                         ["--hdr-out", str(hdr), "--output", str(png)], out / f"rg4_{sid}.log")
        row = {"scene": sid, "rc": rc}
        good = rc == 0
        if good:
            meta = json.loads(Path(str(hdr) + ".json").read_text())
            acc = json.loads(Path(str(png) + ".accretion.json").read_text())
            counts = meta.get("rayTerminalCounts", {})
            nonfinite, n = hdr_nonfinite(hdr)
            flags = acc["emittedFlags"]
            fv = {flags[i]: flags[i + 1] for i in range(0, len(flags) - 1, 2)}
            checks = {
                "ledgerComplete": meta.get("rayTerminalLedgerComplete") is True,
                "invalid0": counts.get("invalidState") == 0,
                "stepLimit0": counts.get("stepLimit") == 0,
                "nonfinite0": nonfinite == 0,
                "mdotEdd": rel(float(meta["diskMdotEdd"]), float(fv["--disk-mdot-edd"])) <= 1e-6,
                "rcp": rel(float(meta["rcp"]), float(fv["--rcp"])) <= 1e-6,
                "eta": rel(float(meta["diskRadiativeEfficiency"]), float(fv["--disk-radiative-efficiency"])) <= 1e-6,
                "etaIsco": rel(float(fv["--disk-radiative-efficiency"]), sel.eta_nt(float(meta["spin"]))) <= 1e-6,
                "kerrChartKS": meta.get("kerrChart") == "outgoing-cartesian-kerr-schild-thin-surface-v1",
                "noBoundary": acc["boundary"] == [],
                "sidecarFields": all(k in acc for k in SIDECAR_FIELDS),
                "departures": (len(acc["departures"]) == 1 and acc["departures"][0]["used"] == 5000.0
                               and acc["departures"][0]["derived"] > 1e5) if sid == "X" else acc["departures"] == [],
            }
            good = all(checks.values())
            row.update(checks=checks, counts=counts, hdrFloats=n, regime=acc["regime"], boundary=acc["boundary"],
                       emitted=flags)
        ok &= good
        row["pass"] = good
        rows.append(row)
    return ok, rows


def gate_rg5(repo, parent, dd, out):
    cmds = {
        "t3": R_G5_T3.split(),
        "thinref": ["--source-model", "thin-disk-visible-reference", "--width", "640", "--height", "360",
                    "--hdr-intermediate"],
    }
    rows, ok = [], True
    for cid, args in cmds.items():
        res = {}
        for tag, root in (("new", repo), ("parent", parent)):
            hdr = out / f"rg5_{cid}_{tag}.hdr.f32"
            rc, _ = pipeline(root, Path(dd), args + ["--hdr-out", str(hdr),
                                                    "--output", str(out / f"rg5_{cid}_{tag}.png")],
                             out / f"rg5_{cid}_{tag}.log")
            res[tag] = (rc, hdr)
        same = (res["new"][0] == 0 and res["parent"][0] == 0
                and res["new"][1].read_bytes() == res["parent"][1].read_bytes())
        ok &= same
        rows.append({"command": cid, "rcNew": res["new"][0], "rcParent": res["parent"][0], "identical": same})
    return ok, rows


def gate_rg6(repo, parent_commit):
    names = subprocess.run(["git", "diff", "--name-only", f"{parent_commit}..HEAD"], cwd=repo,
                           capture_output=True, text=True, check=True).stdout.split()
    bad = [n for n in names if not (n.startswith("scripts/") or n.startswith("docs/")
                                    or n == "Blackhole/run_pipeline.sh")]
    return not bad, {"files": names, "outside": bad}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--parent-repo", required=True)
    ap.add_argument("--parent-commit", required=True)
    ap.add_argument("--derived-data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--gates", default="1,2,3,4,5,6")
    ns = ap.parse_args()
    repo, out = Path(ns.repo), Path(ns.out)
    out.mkdir(parents=True, exist_ok=True)
    proto = load("proto", repo / "scripts/accretion_regime_selector_proto_v1.py")
    sel = load("sel", repo / "scripts/accretion_regime_selector_v1.py")
    want = set(ns.gates.split(","))
    report = {}
    def rg1():
        ok1, parity = gate_rg1(proto, sel)
        ok2, anchors = gate_rg1_anchors(sel)
        return ok1 and ok2, {"parity": parity, "anchors": anchors}
    runs = [("R-G1", "1", rg1), ("R-G2", "2", lambda: gate_rg2(sel)),
            ("R-G3", "3", lambda: gate_rg3(repo, ns.derived_data, out, sel)),
            ("R-G4", "4", lambda: gate_rg4(repo, ns.derived_data, out, sel)),
            ("R-G5", "5", lambda: gate_rg5(repo, Path(ns.parent_repo), ns.derived_data, out)),
            ("R-G6", "6", lambda: gate_rg6(repo, ns.parent_commit))]
    for gid, key, fn in runs:
        if key not in want:
            continue
        ok, detail = fn()
        report[gid] = {"pass": ok, "detail": detail}
        print(f"{gid}: {'PASS' if ok else 'FAIL'}", flush=True)
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    return 0 if all(v["pass"] for v in report.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
