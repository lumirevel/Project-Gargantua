#!/usr/bin/env python3
"""Validator for contract 26 (docs/realism/26_schwarzschild_disk_orbit_and_plane_projection_v1.md).

Gates S-G1 .. S-G5 and S-G7 (S-G6 is the Gyoto/SIM5 benchmark, run on its own).
stdlib only.  Writes <out>/report.json.

  python3 -I scripts/validate_schwarzschild_orbit_v1.py --repo <this checkout> \
      --derived-data <product of this checkout> --parent-repo <fe13602 checkout> \
      --parent-derived-data <product of fe13602> --parent-commit fe13602 --out <dir>
"""
import argparse
import array
import json
import math
import os
import struct
import subprocess
import sys
from pathlib import Path

W, H = 640, 360
A0 = ["--bh-mass", "1.989e38", "--camX", "30", "--camZ", "8", "--fov", "40", "--rcp", "30",
      "--width", str(W), "--height", str(H), "--ssaa", "1", "--disk-time", "0", "--exposure-mode", "auto"]
THIN = ["--source-model", "thin-disk-visible-reference"]
THICK = ["--disk-mode", "thick"]
T3 = ("--maxSteps 20000 --preset realistic --bh-mass 1.989e38 --fcol 1.0 --background off --look linear "
      "--spin 0.8 --metric kerr --kerr-chart ks --source-model mri-eddy-volume-v1 --disk-mode thin "
      "--realism-profile mri-eddy-thin-disk-v1 --disk-volume-ks-v1 1 --thin-limb-law grey-eddington-mono-v1 "
      "--disk-model flow --disk-turbulence 0.8 --disk-precision-texture 0.0 --disk-cloud-coverage 0.0 "
      "--disk-cloud-optical-depth 10.0 --disk-cloud-aspect 1.5 --teff-model nt "
      "--presentation-mode camera-rendered --disk-cloud-porosity 0 --mri-eddy-physics v2 "
      "--disk-cloud-relief 1.0 --disk-mdot-edd 0.001 --camX 30 --camZ 0.4 --fov 57.3 --roll 7 --rcp 20 "
      "--width 640 --height 360 --ssaa 1 --disk-time 0 --exposure-mode auto").split()
METAL_FILES = {
    "Blackhole/Metal/disk_models.metal",
    "Blackhole/Metal/VolumeTransport/legacy.metal",
    "Blackhole/Metal/Trace/Dispatch/forward_declarations.metalh",
    "Blackhole/Metal/Trace/Geodesics/kerr_bl_volume.metalh",
    "Blackhole/Metal/Trace/Geodesics/schwarzschild.metalh",
    "Blackhole/Metal/Trace/Geodesics/surface_hit_commit.metalh",
    "Blackhole/Metal/Trace/Transport/volume_segment.metalh",
}


def render(root, dd, args, out, tag, hdr=True, collisions=False):
    env = dict(os.environ, BH_DERIVED_DATA_PATH=str(dd))
    extra = ["--output", str(out / f"{tag}.png")]
    if hdr:
        extra += ["--hdr-intermediate", "--hdr-out", str(out / f"{tag}.hdr.f32")]
    if collisions:
        extra += ["--collisions-out", str(out / f"{tag}.bin")]
    with open(out / f"{tag}.log", "w") as fh:
        rc = subprocess.run(["./Blackhole/run_pipeline.sh", "--no-build"] + args + extra, cwd=root, env=env,
                            stdout=fh, stderr=subprocess.STDOUT).returncode
    return rc


def load_f32(path):
    a = array.array("f")
    a.frombytes(Path(path).read_bytes())
    return a


def luminance(a):
    return [0.2126 * a[4 * i] + 0.7152 * a[4 * i + 1] + 0.0722 * a[4 * i + 2] for i in range(len(a) // 4)]


def mirror_lr(lum):
    return [lum[y * W + (W - 1 - x)] for y in range(H) for x in range(W)]


def compare(la, lb):
    """relL1 = sum|La - Lb| / sum|La| over Rec.709 luminance; coverage = pixels with L > 1e-3 p99(La)."""
    p99 = sorted(la)[int(0.99 * len(la))]
    thr = 1e-3 * p99
    sa = sum(abs(x) for x in la)
    sd = sum(abs(x - y) for x, y in zip(la, lb))
    cov = sum(1 for x, y in zip(la, lb) if (x > thr) != (y > thr))
    return {"relL1": sd / sa, "coverageDiff": cov}


def collisions(path):
    data = Path(path).read_bytes()
    rows = []
    for i in range(len(data) // 64):
        hit, = struct.unpack_from("<I", data, 64 * i)
        if hit != 1:
            continue
        g, = struct.unpack_from("<f", data, 64 * i + 16)
        r, phi = struct.unpack_from("<ff", data, 64 * i + 52)
        if g > 0 and math.isfinite(g):
            rows.append((i % W, r, phi, g))
    return rows


def band_means(rows):
    res = {}
    for lo, hi in ((3.1, 3.5), (5.0, 6.0), (10.0, 12.0)):
        for side in ("L", "R"):
            v = [g for x, r, _, g in rows if lo <= r < hi and ((x < W // 2) == (side == "L"))]
            res[f"{lo}-{hi}{side}"] = sum(v) / len(v) if v else float("nan")
    return res


def isco_corr(rows, r_isco=3.0, nb=24):
    ins = [[] for _ in range(nb)]
    outs = [[] for _ in range(nb)]
    for _, r, phi, g in rows:
        b = int((phi + math.pi) / (2 * math.pi) * nb) % nb
        if 0.85 * r_isco <= r < 0.98 * r_isco:
            ins[b].append(g)
        elif 1.02 * r_isco <= r < 1.15 * r_isco:
            outs[b].append(g)
    pairs = [(sum(a) / len(a), sum(c) / len(c)) for a, c in zip(ins, outs) if len(a) >= 5 and len(c) >= 5]
    if len(pairs) < 12:
        return float("nan"), len(pairs)
    mi = sum(p[0] for p in pairs) / len(pairs)
    mo = sum(p[1] for p in pairs) / len(pairs)
    cov = sum((p[0] - mi) * (p[1] - mo) for p in pairs)
    vi = sum((p[0] - mi) ** 2 for p in pairs)
    vo = sum((p[1] - mo) ** 2 for p in pairs)
    return cov / math.sqrt(vi * vo), len(pairs)


def terminal_counts(log_path):
    text = Path(log_path).read_text(errors="replace")
    i = text.find("failures=[")
    return text[i:text.find("]", i) + 1] if i >= 0 else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--derived-data", required=True)
    ap.add_argument("--parent-repo", required=True)
    ap.add_argument("--parent-derived-data", required=True)
    ap.add_argument("--parent-commit", required=True)
    ap.add_argument("--out", required=True)
    ns = ap.parse_args()
    out = Path(ns.out)
    out.mkdir(parents=True, exist_ok=True)
    new = (Path(ns.repo), Path(ns.derived_data))
    par = (Path(ns.parent_repo), Path(ns.parent_derived_data))
    rep = {}

    def lum(tag):
        return luminance(load_f32(out / f"{tag}.hdr.f32"))

    # S-G1
    rows, ok = [], True
    plan = [("S0", ["--roll", "0", "--metric", "schwarzschild"]), ("S20", ["--roll", "20", "--metric", "schwarzschild"])]
    for a in ("0.0001", "0.001", "0.01", "-0.0001"):
        plan.append((f"K0_{a}", ["--roll", "0", "--metric", "kerr", "--spin", a, "--kerr-chart", "ks"]))
    for a in ("0.0001", "0.001"):
        plan.append((f"K20_{a}", ["--roll", "20", "--metric", "kerr", "--spin", a, "--kerr-chart", "ks"]))
    rcs = {tag: render(*new, A0 + THIN + args, out, tag) for tag, args in plan}
    if any(rcs.values()):
        rep["S-G1"] = {"pass": False, "detail": {"rc": rcs}}
    else:
        s0, s20 = lum("S0"), lum("S20")
        for tag, base, lim in (("K0_0.0001", s0, 1e-4), ("K0_0.001", s0, 1e-3), ("K0_0.01", s0, 1e-2),
                               ("K0_-0.0001", s0, 1e-4), ("K20_0.0001", s20, 1e-4), ("K20_0.001", s20, 1e-3)):
            c = compare(base, lum(tag))
            good = c["relL1"] <= lim
            ok &= good
            rows.append({"kerr": tag, "limit": lim, **c, "pass": good})
        r = {x["kerr"]: x["relL1"] for x in rows}
        mono = r["K0_0.0001"] < r["K0_0.001"] < r["K0_0.01"] and r["K20_0.0001"] < r["K20_0.001"]
        ok &= mono
        rep["S-G1"] = {"pass": ok, "detail": {"rows": rows, "decreasingWithA": mono}}
    print("S-G1:", "PASS" if rep["S-G1"]["pass"] else "FAIL", flush=True)

    # S-G2
    rc = render(*par, A0 + THIN + ["--roll", "0", "--metric", "schwarzschild"], out, "S0_parent")
    if rc or rcs.get("S0"):
        rep["S-G2"] = {"pass": False, "detail": {"rcParent": rc}}
    else:
        c = compare(lum("S0"), mirror_lr(lum("S0_parent")))
        rep["S-G2"] = {"pass": c["relL1"] <= 1e-6 and c["coverageDiff"] == 0, "detail": c}
    print("S-G2:", "PASS" if rep["S-G2"]["pass"] else "FAIL", flush=True)

    # S-G3, S-G4
    rc_k = render(*new, A0 + THICK + ["--roll", "0", "--metric", "schwarzschild"], out, "thick", hdr=False,
                  collisions=True)
    rc_t = render(*new, A0 + THIN + ["--roll", "0", "--metric", "schwarzschild"], out, "thin_c", hdr=False,
                  collisions=True)
    if rc_k or rc_t:
        rep["S-G3"] = {"pass": False, "detail": {"rcThick": rc_k, "rcThin": rc_t}}
        rep["S-G4"] = {"pass": False, "detail": {"rcThick": rc_k}}
    else:
        thick_rows = collisions(out / "thick.bin")
        mk, mt = band_means(thick_rows), band_means(collisions(out / "thin_c.bin"))
        agree = {k: abs(mk[k] - mt[k]) / mt[k] for k in mk}
        asym = {b: abs(mk[b + "L"] - mk[b + "R"]) / max(mk[b + "L"], mk[b + "R"])
                for b in ("3.1-3.5", "5.0-6.0", "10.0-12.0")}
        good3 = all(v <= 0.01 for v in agree.values()) and all(v >= 0.10 for v in asym.values())
        rep["S-G3"] = {"pass": good3, "detail": {"thick": mk, "thin": mt, "relDiff": agree, "asymmetry": asym}}
        corr, nb = isco_corr(thick_rows)
        rep["S-G4"] = {"pass": nb >= 12 and corr >= 0.9, "detail": {"corr": corr, "bins": nb}}
    print("S-G3:", "PASS" if rep["S-G3"]["pass"] else "FAIL", flush=True)
    print("S-G4:", "PASS" if rep["S-G4"]["pass"] else "FAIL", flush=True)

    # S-G5
    rows, ok = [], True
    cases = [("kerr_ks_0.8", A0 + THIN + ["--roll", "0", "--metric", "kerr", "--spin", "0.8", "--kerr-chart", "ks"]),
             ("t3", T3),
             ("kerr_bl_thick_0.5", A0 + THICK + ["--roll", "0", "--metric", "kerr", "--spin", "0.5",
                                                 "--kerr-chart", "bl"])]
    for cid, args in cases:
        rn = render(*new, args, out, f"g5_{cid}_new")
        rp = render(*par, args, out, f"g5_{cid}_parent")
        tn, tp = terminal_counts(out / f"g5_{cid}_new.log"), terminal_counts(out / f"g5_{cid}_parent.log")
        if rn == 0 and rp == 0:
            same = (out / f"g5_{cid}_new.hdr.f32").read_bytes() == (out / f"g5_{cid}_parent.hdr.f32").read_bytes()
        else:
            same = rn == rp and tn == tp and tn is not None
        ok &= same
        rows.append({"case": cid, "rcNew": rn, "rcParent": rp, "failuresNew": tn, "failuresParent": tp,
                     "identical": same})
    rep["S-G5"] = {"pass": ok, "detail": rows}
    print("S-G5:", "PASS" if ok else "FAIL", flush=True)

    # S-G7
    names = subprocess.run(["git", "diff", "--name-only", f"{ns.parent_commit}..HEAD"], cwd=ns.repo,
                           capture_output=True, text=True, check=True).stdout.split()
    allowed = METAL_FILES | {"scripts/benchmark_nt_finite_observer_gyoto_sim5.py",
                             "scripts/validate_schwarzschild_orbit_v1.py"}
    bad = [n for n in names if n not in allowed and not n.startswith("docs/")]
    rep["S-G7"] = {"pass": not bad, "detail": {"files": names, "outside": bad}}
    print("S-G7:", "PASS" if not bad else "FAIL", flush=True)

    (out / "report.json").write_text(json.dumps(rep, indent=1) + "\n")
    return 0 if all(v["pass"] for v in rep.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
