#!/usr/bin/env python3
"""KS-VOL-1: validate certified slab entry/exit events against binary64.

Compiles ``Blackhole/integral.metal`` with ``BH_ENABLE_KS_SLAB_EVENT_PROBE``
(validation-only kernel ``kerrKSSlabEventProbeV1``), dispatches a fixed case
matrix of cubic Hermite segments through ``kerr_ks_slab_events_v1`` and
compares every row with an independent binary64 reference:

* a certified Lipschitz enumeration at depth 30 (the same bound derivation,
  evaluated in binary64 with a 1e-11 evaluation slack), and
* a dense 4001-point sign scan that sanity-checks the reference itself.

Pass rules (docs/realism/kerr_ks_volume_clouds_v1.md, ticket KS-VOL-1):

1. Every reference crossing that Metal could resolve is reported once, with
   the right direction, within 2^-13 + 4 eps32/|G'| in s.
2. No Metal event lacks a reference crossing, except rounding-level events
   where |G_ref(s)| <= 2 eps32.
3. Reference crossings Metal does not report come in adjacent pairs whose
   excursion depth is <= the Metal bound max(grazingMargin, L 2^-15) + 2 eps32.
4. Metal events alternate with the start/end inside flags; endpoint flags
   agree with the reference unless |G_ref| <= 2 eps32.
5. Fail-closed flags (budget/overflow/invalid) appear only on rows tagged as
   allowed (grazing/invalid families) and every tagged invalid row is flagged.

``--mutation lipschitz`` builds with an unsound bound (L x 0.05); the run must
then FAIL, which shows the checks can see missed crossings.

Pure Python (no NumPy).  Writes a JSON report to --out-dir.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INTEGRAL = ROOT / "Blackhole" / "integral.metal"
DEFAULT_OUT = Path("/private/tmp/bh_ks_slab_events")
ENABLE_MACRO = "BH_ENABLE_KS_SLAB_EVENT_PROBE"
MUTATIONS = {"lipschitz": "BH_KS_SLAB_EVENT_PROBE_MUTATE_LIPSCHITZ"}
KERNEL = "kerrKSSlabEventProbeV1"
IN_BYTES = 128
OUT_BYTES = 80
MARKER = 0x4B535345
METAL_DEPTH = 14
FLAG_START, FLAG_END, FLAG_GRAZE, FLAG_OVERFLOW, FLAG_BUDGET, FLAG_INVALID = (
    1, 2, 4, 8, 16, 32)
FAIL_CLOSED = FLAG_OVERFLOW | FLAG_BUDGET | FLAG_INVALID
REF_DEPTH = 30
REF_BUDGET = 400_000


class ValidationError(RuntimeError):
    pass


def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


# --------------------------------------------------------------- geometry
SHAPES = {
    # a, rLo, rHi, rInH, hScale, hFloor, hCap, zMaxInH, rFloor
    "kerr092_mixed": (0.92, 2.18, 40.0, 2.18, 1.5 * 0.3 / 0.17, 0.02, 0.3, 4.0, 1.2),
    "schw_cap": (0.0, 6.0, 60.0, 6.0, 1.5 * 1.0 / 0.057, 0.02, 0.3, 4.0, 1.5),
    "retro_floor": (-0.6, 3.8, 25.0, 3.8, 0.5, 0.02, 0.3, 4.0, 1.2),
}


def shape_f32(shape):
    return tuple(f32(v) for v in shape)


def radius(x, y, z, a):
    b = x * x + y * y + z * z - a * a
    disc = math.hypot(b, 2.0 * a * z)
    if not disc > 0.0:
        return None
    if b >= 0.0:
        u = 0.5 * (b + disc)
    else:
        den = disc - b
        if not den > 0.0:
            return None
        u = 2.0 * (a * z) ** 2 / den
    if not u > 0.0:
        return None
    return math.sqrt(u)


def scale_height(r, shape):
    a, rlo, rhi, rinh, hs, hf, hc, zm, rfl = shape
    hm = hs * max(1.0 - math.sqrt(rinh / r), 0.0)
    return min(max(hm / r, hf), hc) * r


def level(xyz, shape):
    a, rlo, rhi = shape[0], shape[1], shape[2]
    r = radius(xyz[0], xyz[1], xyz[2], a)
    if r is None:
        return None
    zmax = shape[7] * scale_height(r, shape)
    return max(abs(xyz[2]) - zmax, rlo - r, r - rhi)


def coeffs(x0, x1, m0, m1):
    return (x0, m0, -3.0 * x0 - 2.0 * m0 + 3.0 * x1 - m1,
            2.0 * x0 + m0 - 2.0 * x1 + m1)


def hval(c, s):
    return ((c[3] * s + c[2]) * s + c[1]) * s + c[0]


def point(cs, s):
    return (hval(cs[0], s), hval(cs[1], s), hval(cs[2], s))


def deriv_bound(c):
    q0, q1, q2 = c[1], 2.0 * c[2], 3.0 * c[3]
    m = max(abs(q0), abs(q0 + q1 + q2))
    if q2 != 0.0:
        sv = -q1 / (2.0 * q2)
        if 0.0 < sv < 1.0:
            m = max(m, abs(q0 + sv * (q1 + sv * q2)))
    return m


def lipschitz(cs, shape):
    a, rinh, hs, hc, zm, rfl = shape[0], shape[3], shape[4], shape[6], shape[7], shape[8]
    bx, by, bz = (deriv_bound(c) for c in cs)
    dx = math.sqrt(bx * bx + by * by + bz * bz)
    lr = math.sqrt(1.0 + a * a / (rfl * rfl))
    lh = max(hc, 0.5 * hs / rinh)
    return max(bz + zm * lh * lr * dx, lr * dx)


def eps32(shape):
    return 1.0e-5 * max(1.0, shape[2])


# -------------------------------------------------------------- reference
def reference(cs, shape):
    """Certified binary64 enumeration.  Returns dict or raises on bad geometry."""
    lip = lipschitz(cs, shape) * (1.0 + 1e-9)
    eps = 1.0e-11 * max(1.0, shape[2])
    evals = 0

    def g(s):
        nonlocal evals
        evals += 1
        v = level(point(cs, s), shape)
        if v is None:
            raise ValidationError("reference radius failure")
        return v

    g0, g1 = g(0.0), g(1.0)
    roots = []          # (s, entering)
    tangents = []       # (s, slack)
    unresolved = False
    stack = [(0.0, 1.0, g0, g1, 0)]
    while stack:
        lo, hi, gl, gh, d = stack.pop()
        il, ih = gl < 0.0, gh < 0.0
        w = hi - lo
        if il == ih:
            slack = lip * w + 2.0 * eps - (abs(gl) + abs(gh))
            if slack < 0.0:
                continue
            if d >= REF_DEPTH:
                tangents.append((0.5 * (lo + hi), 0.5 * slack))
                continue
        elif d >= REF_DEPTH:
            left, right = lo, hi
            for _ in range(40):
                mid = 0.5 * (left + right)
                if (g(mid) < 0.0) == il:
                    left = mid
                else:
                    right = mid
            roots.append((0.5 * (left + right), ih))
            continue
        if evals > REF_BUDGET:
            unresolved = True
            break
        mid = 0.5 * (lo + hi)
        gm = g(mid)
        stack.append((mid, hi, gm, gh, d + 1))
        stack.append((lo, mid, gl, gm, d + 1))
    out = []
    for s, ent in roots:
        h = 1e-7
        lo_s, hi_s = max(0.0, s - h), min(1.0, s + h)
        gp = (level(point(cs, hi_s), shape) - level(point(cs, lo_s), shape)) / (hi_s - lo_s)
        out.append({"s": s, "entering": ent, "gprime": gp})
    return {"g0": g0, "g1": g1, "roots": out, "tangents": tangents,
            "unresolved": unresolved, "evaluations": evals, "lipschitz": lip}


def dense_sign_changes(cs, shape, n=4000):
    prev = None
    count = 0
    for i in range(n + 1):
        v = level(point(cs, i / n), shape)
        if v is None:
            return None
        side = v < 0.0
        if prev is not None and side != prev:
            count += 1
        prev = side
    return count


def excursion_depth(cs, shape, s_a, s_b, n=64):
    depth = 0.0
    ref_side = level(point(cs, 0.5 * (s_a + s_b)), shape) < 0.0
    for i in range(1, n):
        v = level(point(cs, s_a + (s_b - s_a) * i / n), shape)
        if (v < 0.0) == ref_side:
            depth = max(depth, abs(v))
    return depth


# ------------------------------------------------------------------- cases
def min_radius(x0, x1, m0, m1, a, n=200):
    cs = [coeffs(x0[i], x1[i], m0[i], m1[i]) for i in range(3)]
    best = math.inf
    for k in range(n + 1):
        p = point(cs, k / n)
        r = radius(p[0], p[1], p[2], a)
        if r is None:
            return 0.0
        best = min(best, r)
    return best


def make_cases(seed: int):
    rng = random.Random(seed)
    cases = []

    def add(name, family, key, x0, x1, m0=None, m1=None, *,
            allow_fail_closed=False, expect_invalid=False, valid=True,
            check_floor=True):
        shape = SHAPES[key]
        if m0 is None:
            m0 = tuple(x1[i] - x0[i] for i in range(3))
        if m1 is None:
            m1 = m0
        x0, x1, m0, m1 = (tuple(f32(v) for v in t) for t in (x0, x1, m0, m1))
        if check_floor and valid and not expect_invalid:
            if min_radius(x0, x1, m0, m1, shape[0]) < shape[8] + 0.05:
                return False
        cases.append({
            "name": name, "family": family, "shape": key,
            "X0": x0, "X1": x1, "M0": m0, "M1": m1,
            "allowFailClosed": allow_fail_closed,
            "expectInvalid": expect_invalid, "valid": valid,
        })
        return True

    for key, shape in SHAPES.items():
        rlo, rhi = shape[1], shape[2]
        zm = shape[7]

        def rand_point(zspread):
            r = rng.uniform(0.5 * rlo, 1.15 * rhi)
            ph = rng.uniform(0.0, 2.0 * math.pi)
            h = scale_height(max(r, 1e-3), shape_f32(shape))
            z = rng.gauss(0.0, zspread * zm * h)
            return (r * math.cos(ph), r * math.sin(ph), z)

        n = 0
        while n < 120:
            p = rand_point(1.2)
            d = [rng.gauss(0.0, 1.0) for _ in range(3)]
            d[2] *= rng.choice([0.05, 0.3, 1.0])
            nd = math.sqrt(sum(v * v for v in d))
            length = math.exp(rng.uniform(math.log(0.2), math.log(25.0)))
            q = tuple(p[i] + length * d[i] / nd for i in range(3))
            n += add(f"{key}/line{n}", "line", key, p, q)
        n = 0
        while n < 80:
            p, q = rand_point(1.0), rand_point(1.0)
            chord = tuple(q[i] - p[i] for i in range(3))
            ln = math.sqrt(sum(v * v for v in chord))
            m0 = tuple(chord[i] + rng.gauss(0.0, 0.3 * ln) for i in range(3))
            m1 = tuple(chord[i] + rng.gauss(0.0, 0.3 * ln) for i in range(3))
            m0 = (m0[0], m0[1], m0[2] + rng.uniform(-3.0, 3.0) * ln * 0.2)
            m1 = (m1[0], m1[1], m1[2] + rng.uniform(-3.0, 3.0) * ln * 0.2)
            n += add(f"{key}/curve{n}", "curve", key, p, q, m0, m1)
        # Wiggly: z oscillates through the slab several times.
        for k in range(12):
            r0 = rng.uniform(1.3 * rlo, 0.9 * rhi)
            h = scale_height(r0, shape_f32(shape)) * zm
            p = (r0, -1.0, rng.uniform(-0.5, 0.5) * h)
            q = (r0 + 0.5, 1.0, rng.uniform(-0.5, 0.5) * h)
            amp = rng.uniform(4.0, 12.0) * h
            add(f"{key}/wiggle{k}", "wiggle", key, p, q,
                (0.5, 2.0, amp), (0.5, 2.0, -amp))
        # Grazing family: horizontal line at x = r0 tangent to |z| = z_max.
        for r0 in (1.4 * rlo, 0.3 * rhi, 0.6 * rhi, 0.9 * rhi):
            zt = zm * scale_height(r0, shape_f32(shape))
            half = 0.4 * r0
            for delta in (0.3, 3e-2, 3e-3, 3e-4, 3e-5, 0.0):
                for sgn in ((1.0, -1.0) if delta else (1.0,)):
                    z0 = zt * (1.0 + sgn * delta)
                    add(f"{key}/graze_r{r0:.2f}_d{sgn * delta:g}", "graze",
                        key, (r0, -half, z0), (r0, half, z0),
                        allow_fail_closed=(delta <= 3e-4))
        # Rims: radial midplane lines and vertical lines through the slab.
        for rr in (rlo, rhi):
            add(f"{key}/rim_radial_{rr:g}", "rim", key,
                (rr - 1.0, 0.1, 0.0), (rr + 1.0, 0.1, 0.0))
            zt = zm * scale_height(rr + 0.2, shape_f32(shape))
            add(f"{key}/rim_vertical_{rr:g}", "rim", key,
                (rr + 0.2, 0.0, 2.0 * zt + 1.0), (rr + 0.2, 0.0, -2.0 * zt - 1.0))
        # Rim-hugging: short midplane chords tangent to r = rr + delta, so
        # the whole segment stays within the binary32 evaluation band of a
        # rim.  Subdivision cannot certify these (a full-frame ray stalled
        # here at every step size); they must resolve without fail-closed.
        e32r = 1.0e-5 * max(1.0, rhi)
        for rr in (rlo, rhi):
            for delta in (-2.0, -0.5, 0.0, 0.5, 2.0):
                for ln in (1e-3, 1e-2, 0.1):
                    x0 = rr + delta * e32r
                    add(f"{key}/rimhug_{rr:g}_d{delta:g}_l{ln:g}", "rimhug", key,
                        (x0, -0.5 * ln, 0.0), (x0, 0.5 * ln, 0.0))
        for k, r0 in enumerate((1.1 * rlo, 0.25 * rhi, 0.75 * rhi)):
            add(f"{key}/faceon{k}", "faceon", key,
                (r0 * 0.6, r0 * 0.8, 30.0), (r0 * 0.6, r0 * 0.8, -30.0))
        add(f"{key}/far_outside", "trivial", key,
            (2.5 * rhi, 0.0, 5.0), (2.5 * rhi, 3.0, 5.0))
        mid = 0.5 * (rlo + rhi)
        add(f"{key}/inside", "trivial", key, (mid, 0.0, 0.0), (mid, 0.3, 0.01))
    # Fail-closed rows.
    add("invalid/nan", "invalid", "kerr092_mixed", (math.nan, 0.0, 0.0),
        (5.0, 0.0, 0.0), allow_fail_closed=True, expect_invalid=True,
        check_floor=False)
    add("invalid/flag_off", "invalid", "kerr092_mixed", (5.0, 0.0, 0.0),
        (6.0, 0.0, 0.0), allow_fail_closed=True, expect_invalid=True,
        valid=False, check_floor=False)
    add("invalid/ring", "invalid", "kerr092_mixed", (0.92, 0.0, 0.5),
        (0.92, 0.0, -0.5), allow_fail_closed=True, expect_invalid=True,
        check_floor=False)
    return cases


def pack_inputs(cases) -> bytes:
    buf = bytearray()
    for i, c in enumerate(cases):
        sh = SHAPES[c["shape"]]
        buf += struct.pack("<4I", i, 1 if c["valid"] else 0, 0, 0)
        for t in (c["X0"], c["X1"], c["M0"], c["M1"]):
            buf += struct.pack("<4f", t[0], t[1], t[2], 0.0)
        buf += struct.pack("<4f", *sh[0:4])
        buf += struct.pack("<4f", *sh[4:8])
        buf += struct.pack("<4f", sh[8], 0.0, 0.0, 0.0)
    assert len(buf) == IN_BYTES * len(cases)
    return bytes(buf)


def decode_outputs(data: bytes, count: int):
    if len(data) != OUT_BYTES * count:
        raise ValidationError("output size mismatch")
    rows = []
    for i in range(count):
        o = data[i * OUT_BYTES:(i + 1) * OUT_BYTES]
        marker, n, flags, evals = struct.unpack_from("<4I", o, 0)
        entering, row = struct.unpack_from("<2I", o, 16)
        s = struct.unpack_from("<8f", o, 32)
        lip, margin, g0, g1 = struct.unpack_from("<4f", o, 64)
        if marker != MARKER or row != i:
            raise ValidationError(f"row {i}: bad marker/row id")
        rows.append({"count": n, "flags": flags, "evaluations": evals,
                     "events": [(s[k], bool(entering >> k & 1))
                                for k in range(min(n, 8))],
                     "lipschitz": lip, "grazingMargin": margin,
                     "g0": g0, "g1": g1})
    return rows


# ------------------------------------------------------------------ metal
RUNNER_SWIFT = r"""
import Foundation
import Metal
func die(_ m: String) -> Never { FileHandle.standardError.write((m + "\n").data(using: .utf8)!); exit(2) }
let args = CommandLine.arguments
guard args.count == 5, let count = Int(args[4]), count > 0 else { die("usage: lib in out count") }
let input = try Data(contentsOf: URL(fileURLWithPath: args[2]))
guard input.count == count * __IN__ else { die("input stride") }
guard let device = MTLCreateSystemDefaultDevice(), let queue = device.makeCommandQueue() else { die("no Metal device") }
let library = try device.makeLibrary(URL: URL(fileURLWithPath: args[1]))
guard let generic = library.makeFunction(name: "__KERNEL__") else { die("kernel missing") }
// Render options off, at the indices of MetalPipelines.makeFunctionConstants:
// 9 = pixel filter, 10 = box light.  Metal does not report a required constant
// that is left unset, so refuse a kernel that needs any other one.
let offIndices = [9, 10]
let unset = generic.functionConstantsDictionary.values.filter { $0.required && !offIndices.contains($0.index) }
guard unset.isEmpty else { die("unset function constants: \(unset.map { $0.name })") }
let constants = MTLFunctionConstantValues()
var off: UInt32 = 0
for index in offIndices { constants.setConstantValue(&off, type: .uint, index: index) }
let fn = try library.makeFunction(name: "__KERNEL__", constantValues: constants)
let pso = try device.makeComputePipelineState(function: fn)
let inBuf = input.withUnsafeBytes { device.makeBuffer(bytes: $0.baseAddress!, length: input.count, options: .storageModeShared)! }
let outBuf = device.makeBuffer(length: count * __OUT__, options: .storageModeShared)!
var n = UInt32(count)
let cb = queue.makeCommandBuffer()!
let enc = cb.makeComputeCommandEncoder()!
enc.setComputePipelineState(pso)
enc.setBuffer(inBuf, offset: 0, index: 0)
enc.setBuffer(outBuf, offset: 0, index: 1)
enc.setBytes(&n, length: 4, index: 2)
let tg = min(pso.maxTotalThreadsPerThreadgroup, 64)
enc.dispatchThreads(MTLSize(width: count, height: 1, depth: 1), threadsPerThreadgroup: MTLSize(width: tg, height: 1, depth: 1))
enc.endEncoding()
let t0 = Date()
cb.commit(); cb.waitUntilCompleted()
if let e = cb.error { die("command buffer: \(e)") }
let gpu = Date().timeIntervalSince(t0)
try Data(bytes: outBuf.contents(), count: count * __OUT__).write(to: URL(fileURLWithPath: args[3]))
print("{\"device\": \"\(device.name)\", \"rows\": \(count), \"seconds\": \(gpu)}")
"""


def run(cmd, log: Path):
    p = subprocess.run(cmd, capture_output=True, text=True)
    log.write_text(" ".join(map(str, cmd)) + "\n" + p.stdout + p.stderr)
    if p.returncode != 0:
        raise ValidationError(f"command failed ({p.returncode}): see {log}")
    return p


def build_runner(out: Path) -> Path:
    src = out / "slab_runner.swift"
    exe = out / "slab_runner"
    src.write_text(RUNNER_SWIFT.replace("__IN__", str(IN_BYTES))
                   .replace("__OUT__", str(OUT_BYTES)).replace("__KERNEL__", KERNEL))
    run(["xcrun", "swiftc", "-O", str(src), "-o", str(exe)], out / "swiftc.log")
    return exe


def build_metallib(out: Path, mutation: str | None) -> Path:
    label = mutation or "sound"
    air, lib = out / f"slab_{label}.air", out / f"slab_{label}.metallib"
    cmd = ["xcrun", "-sdk", "macosx", "metal", "-std=metal3.1", "-fno-fast-math",
           f"-D{ENABLE_MACRO}=1"]
    if mutation:
        cmd.append(f"-D{MUTATIONS[mutation]}=1")
    cmd += ["-I", str(ROOT / "Blackhole"), "-c", str(INTEGRAL), "-o", str(air)]
    run(cmd, out / f"metal_{label}.log")
    run(["xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(lib)],
        out / f"metallib_{label}.log")
    return lib


# ------------------------------------------------------------- comparison
def compare_row(case, got, ref, problems):
    name = case["name"]
    flags = got["flags"]
    fail_closed = flags & FAIL_CLOSED
    if case["expectInvalid"]:
        if not flags & FLAG_INVALID:
            problems.append(f"{name}: invalid row not flagged invalid")
        return "fail_closed"
    if fail_closed:
        if not case["allowFailClosed"]:
            problems.append(f"{name}: unexpected fail-closed flags {flags}")
        return "fail_closed"
    sh = shape_f32(SHAPES[case["shape"]])
    e32 = eps32(sh)
    # 4. internal consistency and endpoint flags.
    inside = bool(flags & FLAG_START)
    for s, ent in got["events"]:
        if ent == inside:
            problems.append(f"{name}: event at {s:.6f} does not alternate")
        inside = not inside
    if inside != bool(flags & FLAG_END):
        problems.append(f"{name}: events disagree with end flag")
    for key, bit in (("g0", FLAG_START), ("g1", FLAG_END)):
        if (ref[key] < 0.0) != bool(flags & bit) and abs(ref[key]) > 2 * e32:
            problems.append(f"{name}: endpoint {key} side differs ({ref[key]:.3e})")
    # 1-2. matching.
    roots = ref["roots"]
    matched = [False] * len(roots)
    for s, ent in got["events"]:
        best, best_d = None, math.inf
        for i, rt in enumerate(roots):
            if matched[i] or rt["entering"] != ent:
                continue
            tol = 2.0 ** -13 + 4.0 * e32 / max(abs(rt["gprime"]), 1e-30)
            d = abs(rt["s"] - s)
            if d <= min(tol, 0.02) and d < best_d:
                best, best_d = i, d
        if best is not None:
            matched[best] = True
            continue
        cs = [coeffs(case["X0"][i], case["X1"][i], case["M0"][i], case["M1"][i])
              for i in range(3)]
        gv = level(point(cs, s), sh)
        if gv is None or abs(gv) > 2 * e32:
            problems.append(f"{name}: spurious event s={s:.6f} G_ref={gv}")
    # 3. unreported reference crossings must be shallow adjacent pairs.
    bound = max(got["grazingMargin"], got["lipschitz"] * 2.0 ** -(METAL_DEPTH + 1)) + 2 * e32
    i = 0
    worst = 0.0
    while i < len(roots):
        if matched[i]:
            i += 1
            continue
        if i + 1 >= len(roots) or matched[i + 1]:
            problems.append(f"{name}: lone missed crossing at s={roots[i]['s']:.6f}")
            i += 1
            continue
        cs = [coeffs(case["X0"][k], case["X1"][k], case["M0"][k], case["M1"][k])
              for k in range(3)]
        depth = excursion_depth(cs, sh, roots[i]["s"], roots[i + 1]["s"])
        worst = max(worst, depth / bound)
        if depth > bound:
            problems.append(f"{name}: missed pair depth {depth:.3e} > bound {bound:.3e}")
        i += 2
    return "missed_pair" if worst > 0.0 else "ok"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--seed", type=int, default=20261204)
    ap.add_argument("--mutation", choices=sorted(MUTATIONS))
    ap.add_argument("--metallib", type=Path, help="reuse a built probe library")
    args = ap.parse_args()
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    cases = make_cases(args.seed)
    (out / "inputs.bin").write_bytes(pack_inputs(cases))
    runner = build_runner(out)
    t_build = time.time()
    lib = args.metallib or build_metallib(out, args.mutation)
    t_lib = time.time()
    p = run([str(runner), str(lib), str(out / "inputs.bin"), str(out / "outputs.bin"),
             str(len(cases))], out / "dispatch.log")
    dispatch = json.loads(p.stdout.strip().splitlines()[-1])
    got_rows = decode_outputs((out / "outputs.bin").read_bytes(), len(cases))

    problems: list[str] = []
    status_counts: dict[str, int] = {}
    family = {}
    max_evals = 0
    ref_evals = 0
    for case, got in zip(cases, got_rows):
        fam = family.setdefault(case["family"], {"rows": 0, "events": 0,
                                                 "grazing": 0, "failClosed": 0})
        fam["rows"] += 1
        fam["events"] += got["count"]
        if got["flags"] & FLAG_GRAZE:
            fam["grazing"] += 1
        if got["flags"] & FAIL_CLOSED:
            fam["failClosed"] += 1
        max_evals = max(max_evals, got["evaluations"])
        if case["expectInvalid"]:
            st = compare_row(case, got, None, problems)
        else:
            sh = shape_f32(SHAPES[case["shape"]])
            cs = [coeffs(case["X0"][i], case["X1"][i], case["M0"][i], case["M1"][i])
                  for i in range(3)]
            ref = reference(cs, sh)
            ref_evals += ref["evaluations"]
            if not ref["unresolved"] and not ref["tangents"]:
                dense = dense_sign_changes(cs, sh)
                nref = len(ref["roots"])
                if dense is None or dense > nref or (nref - dense) % 2:
                    problems.append(f"{case['name']}: reference self-check failed "
                                    f"(dense {dense}, certified {nref})")
            if ref["unresolved"]:
                st = "ref_unresolved"
                if not got["flags"] & (FLAG_GRAZE | FAIL_CLOSED):
                    problems.append(f"{case['name']}: reference unresolved but Metal certain")
            else:
                st = compare_row(case, got, ref, problems)
        status_counts[st] = status_counts.get(st, 0) + 1

    passed = not problems
    report = {
        "ticket": "KS-VOL-1",
        "mutation": args.mutation,
        "passed": passed,
        "rows": len(cases),
        "status": status_counts,
        "families": family,
        "maxMetalEvaluations": max_evals,
        "referenceEvaluations": ref_evals,
        "problemCount": len(problems),
        "problems": problems[:60],
        "dispatch": dispatch,
        "seconds": {"runner": round(t_build - t0, 1), "metallib": round(t_lib - t_build, 1),
                    "total": round(time.time() - t0, 1)},
        "metallib": str(lib),
    }
    (out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ("passed", "mutation", "rows", "status",
                                             "problemCount", "maxMetalEvaluations",
                                             "seconds")}))
    for p_ in problems[:8]:
        print("  ", p_)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
