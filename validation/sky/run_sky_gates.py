#!/usr/bin/env python3
"""Sky gates S1-S4 and S6 of docs/realism/sky_absolute_radiance_v1.md.

S5 is the static compose-param-ownership gate. Renders the W13 hero scene
with --background sky-absolute at a fixed exposure (--look none
--presentation-mode scientific) and measures star fluxes against the
Hipparcos prediction with validation/sky/measure_star_flux.py.

Environment: BH_BIN (renderer), BH_MRI_V2_LIBRARY, BH_SKY_CATALOG (the
sky-star-catalog-v1 .bin). Optional BH_REF_BIN, a renderer from before the
sky change, for S4; without it S4 is reported as skipped. OUT defaults to a
new directory under ~/bh_toolchain/sky_gates.

Thresholds are frozen in the contract (section 5); this script only
applies them.
"""
from __future__ import annotations

import datetime
import filecmp
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import measure_star_flux as msf  # noqa: E402

SCENE = "scenes/w13_hero_1080p.json"
FOV = 50.2
E1, E2 = 120.0, 480.0

# Frozen thresholds (contract section 5).
S1_MIN_STARS, S1_MEDIAN, S1_P10_MIN, S1_P90_MAX = 20, (0.97, 1.03), 0.95, 1.05
S2_TOL, S2_MIN_STARS = 0.02, 10
S3_TOL = 0.03
# A pixel collects a point star's whole flux, so its radiance is F/Omega_pix:
# the half-width frame (4x Omega_pix) shows each star 4x dimmer and is
# exposed at E1 * (1920/960)^2 to keep star peaks at the same display codes.
# It must match as many stars as S1 requires.
S3_WIDTH, S3_HEIGHT = 960, 540
S3_EXPOSURE = E1 * (1920.0 / S3_WIDTH) ** 2
S6_G_RELTOL = 1e-5


def render(binp: str, out: Path, name: str, extra: list[str]) -> Path:
    cmd = [binp, "--scene", SCENE, "--downsample", "1", "--tile-size", "64", "--linear32-intermediate",
           *extra, "--output", str(out / f"{name}.bin"), "--image-out", str(out / f"{name}.png"),
           "--hdr-out", str(out / f"{name}.f32")]
    with open(out / f"{name}.log", "w") as log:
        rc = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=REPO,
                            env=dict(os.environ, BH_PROJECT_ROOT=str(REPO))).returncode
    (out / f"{name}.bin").unlink(missing_ok=True)
    if rc != 0:
        raise SystemExit(f"render {name} failed rc={rc}; see {out / (name + '.log')}")
    return out / f"{name}.png"


def absolute(binp, out, name, width, height, exposure, extra=()):
    return render(binp, out, name, ["--width", str(width), "--height", str(height),
                                     "--sky-catalog", os.environ["BH_SKY_CATALOG"],
                                     "--background", "sky-absolute", "--look", "none",
                                     "--presentation-mode", "scientific", "--exposure-mode", "fixed",
                                     "--exposure", str(exposure), *extra])


def static_kerr_g(log_text: str) -> float:
    """1/sqrt(-g_tt) for a static observer at the logged camera event (BL r = |x|)."""
    m = re.search(r"cam=\(([-0-9.e]+),([-0-9.e]+),([-0-9.e]+)\)rs", log_text)
    a = float(re.search(r"spin=([-0-9.e]+)", log_text).group(1))
    x, y, z = (2.0 * float(v) for v in m.groups())  # rs -> M
    r = math.sqrt(x * x + y * y + z * z)
    cos_t = z / r
    sigma = r * r + a * a * cos_t * cos_t
    return 1.0 / math.sqrt(1.0 - 2.0 * r / sigma)


def main() -> int:
    for k in ("BH_BIN", "BH_MRI_V2_LIBRARY", "BH_SKY_CATALOG"):
        if not os.environ.get(k):
            raise SystemExit(f"set {k}")
    binp = os.environ["BH_BIN"]
    out = Path(os.environ.get("OUT") or Path.home() / "bh_toolchain/sky_gates" /
               datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True, exist_ok=False)
    catalog = msf.load_catalog(os.environ["BH_SKY_CATALOG"])
    meas = lambda png, e: msf.measure(str(png), str(png)[:-4] + ".f32", os.environ["BH_SKY_CATALOG"], e, FOV, catalog)

    res, ok = {}, True

    def gate(name, passed, detail):
        nonlocal ok
        ok &= bool(passed) if passed is not None else True
        res[name] = dict(result="PASS" if passed else ("SKIP" if passed is None else "FAIL"), **detail)
        print(f"{res[name]['result']:4} {name}  {json.dumps(detail)}")

    a = meas(absolute(binp, out, "zamo_e120", 1920, 1080, E1), E1)
    b = meas(absolute(binp, out, "zamo_e480", 1920, 1080, E2), E2)
    c = meas(absolute(binp, out, "zamo_960", S3_WIDTH, S3_HEIGHT, S3_EXPOSURE), S3_EXPOSURE)
    st_png = absolute(binp, out, "static_e120", 1920, 1080, E1, ["--observer-frame", "static"])
    d = meas(st_png, E1)
    e = meas(absolute(binp, out, "prograde_e120", 1920, 1080, E1,
                      ["--observer-frame", "circular-prograde", "--camZ", "0"]), E1)

    for tag, m in (("zamo", a), ("static", d), ("prograde", e)):
        s = m["summary"]
        gate(f"S1-flux-anchor-{tag}",
             s["matched"] >= S1_MIN_STARS and S1_MEDIAN[0] <= s["median"] <= S1_MEDIAN[1]
             and s["p10"] >= S1_P10_MIN and s["p90"] <= S1_P90_MAX,
             dict(matched=s["matched"], median=s["median"], p10=s["p10"], p90=s["p90"]))

    pa = {(r["x"], r["y"]): r["ratio"] for r in a["stars"]}
    pairs = [(pa[(r["x"], r["y"])], r["ratio"]) for r in b["stars"] if (r["x"], r["y"]) in pa]
    dev = np.array([abs(rb / ra - 1.0) for ra, rb in pairs])
    gate("S2-exposure-proportional",
         len(pairs) >= S2_MIN_STARS and bool((dev <= S2_TOL).all()),
         dict(pairs=len(pairs), within=float(np.mean(dev <= S2_TOL)) if pairs else 0.0,
              max_dev=float(dev.max()) if pairs else None))

    gate("S3-resolution-invariant",
         c["summary"]["matched"] >= S1_MIN_STARS and abs(c["summary"]["median"] / a["summary"]["median"] - 1.0) <= S3_TOL,
         dict(median_1920=a["summary"]["median"], median_960=c["summary"]["median"],
              matched_960=c["summary"]["matched"], exposure_960=S3_EXPOSURE))

    ref = os.environ.get("BH_REF_BIN")
    if ref:
        same = True
        for bg in ("stars", "off"):
            extra = ["--width", "1920", "--height", "1080", "--background", bg]
            if bg == "stars":
                extra += ["--sky-catalog", os.environ["BH_SKY_CATALOG"]]
            n1 = render(binp, out, f"s4_{bg}_new", extra)
            n0 = render(ref, out, f"s4_{bg}_ref", extra)
            same &= filecmp.cmp(n1, n0, shallow=False) and filecmp.cmp(
                str(n1)[:-4] + ".f32", str(n0)[:-4] + ".f32", shallow=False)
        gate("S4-display-modes-unchanged", same, dict(reference=ref))
    else:
        gate("S4-display-modes-unchanged", None, dict(reason="BH_REF_BIN not set"))

    g_expect = static_kerr_g((out / "static_e120.log").read_text())
    gd = d["g"]
    gate("S6-observer-shift",
         all(m["g"]["recorded"] == 1.0 for m in (a, b, c, d, e))
         and abs(gd["min"] / g_expect - 1) <= S6_G_RELTOL and abs(gd["max"] / g_expect - 1) <= S6_G_RELTOL,
         dict(recorded=[m["g"]["recorded"] for m in (a, b, c, d, e)], static_g=[gd["min"], gd["max"]],
              analytic=g_expect))

    report = dict(schema="sky-gates-v1", contract="docs/realism/sky_absolute_radiance_v1.md",
                  bin=binp, out=str(out), allPass=ok, gates=res)
    (out / "sky_gates.json").write_text(json.dumps(report, indent=1))
    print("SKY GATES:", "PASS" if ok else "FAIL", out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
