#!/usr/bin/env python3
"""Benchmark the renderer's Page--Thorne local flux against pinned SIM5.

This is the bounded NT-REF-1b *local source* benchmark.  It does not trace an
observer ray and it does not compare an observed spectrum.  The observable is
the dimensionless, one-face, fluid-comoving Page--Thorne flux

    f_PT(r) = F_local(r) G^2 M_BH^2 / (Mdot c^6).

SIM5 returns ``F_local`` in erg cm^-2 s^-1.  Its own published conversion
factor is divided out exactly; neither curve is peak-normalized.  SIM5 places
its zero-torque edge at r_ISCO + 1e-3 M, so the code-to-code comparison passes
that same returned edge into the repository equation.  The exact-ISCO limit is
reported separately.

The repository mirror is deliberately linked to the token checksum of
``disk_nt_flux_shape``.  A semantic source edit therefore blocks this script
until the mirror is reviewed, instead of silently benchmarking stale Python.
The independent side is compiled from the exact ``disk_nt_r_min`` and
``disk_nt_flux`` function bodies read from the pinned SIM5 git object.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
METAL_SOURCE = ROOT / "Blackhole" / "Metal" / "disk_models.metal"
DEFAULT_OUT = Path("/private/tmp/bh_nt_flux_sim5")
DEFAULT_SIM5 = Path("/private/tmp/sim5-blackhole-benchmark-clean")
SIM5_URL = "https://github.com/mbursa/sim5.git"
SIM5_COMMIT = "0234bfbcef1e14c1f67fc22859ab1606b1bfb1b3"

# Canonical lexical checksum of disk_nt_flux_shape and all of its numerical
# stability helpers at the time this mirror was audited.  Whitespace-only
# edits do not invalidate it; any token change does.
EXPECTED_REPO_TOKEN_SHA256 = (
    "728293720f410ee82f74ad27cb37680473ccad82ef8aaa6ca8a3f7c739c269da"
)
EXPECTED_REPO_TOKEN_COUNT = 2127

# Literal in pinned SIM5 src/sim5disk-nt.c.  For M in solar masses and mdot in
# SIM5 Eddington units, SIM5 returns F_cgs = C * f_PT * mdot / M.
SIM5_CGS_FACTOR = 9.1721376255e28
SIM5_MASS_MSUN = 10.0
SIM5_MDOT_EDD = 0.1

SPINS = (-0.998, -0.9, 0.0, 0.9, 0.998)
PRIMARY_POINTS = 513
CONVERGENCE_POINTS = (129, 257, 513, 1025, 2049)
GRID_EDGE_OFFSET = 1.0e-4
GRID_OUTER_RADIUS_M = 100.0

# Promotion-matrix local-flux gates.  The peak is used only to distinguish the
# relative-error and absolute-error regimes; values are never rescaled before
# comparison.
RELATIVE_GATE = 1.0e-5
RELATIVE_GATE_FRACTION_OF_PEAK = 1.0e-6
EDGE_ABSOLUTE_GATE_FRACTION_OF_PEAK = 1.0e-10


TOKEN_RE = re.compile(
    r"[A-Za-z_]\w*|(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?|"
    r"==|!=|<=|>=|&&|\|\||[+\-*/%<>=!?:,;(){}\[\].]"
)


class BenchmarkBlocked(RuntimeError):
    """Raised when source identity or the external pin cannot be established."""


def run(
    command: list[str],
    *,
    cwd: Path = ROOT,
    input_text: str | None = None,
    capture: bool = True,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=str(cwd),
        input=input_text,
        text=True,
        capture_output=capture,
        check=True,
    )


def extract_braced_function(source: str, name: str, *, prefix: str = "") -> str:
    signature = (
        rf"\b{re.escape(prefix)}\s+{name}\s*\("
        if prefix
        else rf"\b(?:DEVICEFUNC\s+)?double\s+{name}\s*\("
    )
    match = re.search(signature, source)
    if match is None:
        raise BenchmarkBlocked(f"function {name} not found")
    start = match.start()
    brace = source.find("{", match.end())
    if brace < 0:
        raise BenchmarkBlocked(f"opening brace for {name} not found")
    depth = 0
    for index in range(brace, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise BenchmarkBlocked(f"closing brace for {name} not found")


def repository_source_identity() -> dict[str, Any]:
    source = METAL_SOURCE.read_text(encoding="utf-8")
    start = source.find("struct DiskNTFloat2")
    if start < 0:
        raise BenchmarkBlocked("DiskNTFloat2 stability helper block not found")
    function = extract_braced_function(
        source, "disk_nt_flux_shape", prefix="static inline float"
    )
    function_start = source.find(function)
    implementation = source[start : function_start + len(function)]
    tokens = TOKEN_RE.findall(implementation)
    canonical = " ".join(tokens)
    token_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    raw_hash = hashlib.sha256(implementation.encode("utf-8")).hexdigest()
    identity = {
        "path": str(METAL_SOURCE.relative_to(ROOT)),
        "implementationSurface": "DiskNTFloat2 through disk_nt_flux_shape",
        "tokenCount": len(tokens),
        "tokenSha256": token_hash,
        "rawFunctionSha256": raw_hash,
        "expectedTokenCount": EXPECTED_REPO_TOKEN_COUNT,
        "expectedTokenSha256": EXPECTED_REPO_TOKEN_SHA256,
        "linked": (
            len(tokens) == EXPECTED_REPO_TOKEN_COUNT
            and token_hash == EXPECTED_REPO_TOKEN_SHA256
        ),
    }
    if not identity["linked"]:
        raise BenchmarkBlocked(
            "disk_nt_flux_shape tokens changed; review and relink the CPU mirror"
        )
    return identity


def ensure_sim5(sim5_root: Path) -> dict[str, Any]:
    if not sim5_root.exists():
        run(["git", "clone", "--no-checkout", SIM5_URL, str(sim5_root)])
        run(["git", "checkout", "--detach", SIM5_COMMIT], cwd=sim5_root)
    if not (sim5_root / ".git").exists():
        raise BenchmarkBlocked(f"SIM5 path is not a git checkout: {sim5_root}")
    head = run(["git", "rev-parse", "HEAD"], cwd=sim5_root).stdout.strip()
    if head != SIM5_COMMIT:
        raise BenchmarkBlocked(
            f"SIM5 checkout is {head}, expected pinned {SIM5_COMMIT}; refusing to mutate it"
        )
    source_bytes = subprocess.run(
        ["git", "show", f"{SIM5_COMMIT}:src/sim5disk-nt.c"],
        cwd=str(sim5_root),
        capture_output=True,
        check=True,
    ).stdout
    source = source_bytes.decode("utf-8")
    blob = run(
        ["git", "rev-parse", f"{SIM5_COMMIT}:src/sim5disk-nt.c"], cwd=sim5_root
    ).stdout.strip()
    remote = run(["git", "remote", "get-url", "origin"], cwd=sim5_root).stdout.strip()
    return {
        "root": str(sim5_root),
        "remote": remote,
        "commit": head,
        "diskSourceGitBlob": blob,
        "diskSourceSha256": hashlib.sha256(source_bytes).hexdigest(),
        "source": source,
    }


def build_sim5_harness(sim5: dict[str, Any], out_dir: Path) -> Path:
    source = str(sim5["source"])
    declarations_match = re.search(
        r"static float disk_nt_bh_mass[\s\S]*?static int\s+disk_nt_options\s*=\s*0\s*;",
        source,
    )
    if declarations_match is None:
        raise BenchmarkBlocked("SIM5 NT static state declarations not found")
    declarations = declarations_match.group(0)
    rmin = extract_braced_function(source, "disk_nt_r_min")
    flux = extract_braced_function(source, "disk_nt_flux")
    extracted = declarations + "\n" + rmin + "\n" + flux
    sim5["compiledExtractSha256"] = hashlib.sha256(
        extracted.encode("utf-8")
    ).hexdigest()
    sim5["compiledFunctions"] = ["disk_nt_r_min", "disk_nt_flux"]

    harness = f"""
#include <math.h>
#include <stdio.h>
#define DEVICEFUNC
#define sqr(x) ((x) * (x))

{declarations}

{rmin}

{flux}

int main(void) {{
    double requested_spin, radius;
    while (scanf("%lf %lf", &requested_spin, &radius) == 2) {{
        disk_nt_bh_mass = {SIM5_MASS_MSUN:.17g};
        disk_nt_disk_mdot = {SIM5_MDOT_EDD:.17g};
        disk_nt_bh_spin = (float)requested_spin;
        double raw_inner = disk_nt_r_min();
        disk_nt_disk_rms = (float)raw_inner;
        double flux_cgs = disk_nt_flux(radius);
        printf("%.17g %.17g %.17g %.17g\\n",
               (double)disk_nt_bh_spin, (double)disk_nt_disk_rms,
               radius, flux_cgs);
    }}
    return 0;
}}
"""
    c_path = out_dir / "sim5_nt_flux_harness.c"
    binary = out_dir / "sim5_nt_flux_harness"
    c_path.write_text(harness, encoding="utf-8")
    compiler = shutil.which("clang")
    if compiler is None:
        raise BenchmarkBlocked("clang is required to compile the pinned SIM5 functions")
    run([compiler, "-O2", "-std=gnu11", str(c_path), "-lm", "-o", str(binary)])
    return binary


def f32(value: float) -> float:
    return struct.unpack("!f", struct.pack("!f", float(value)))[0]


def fadd(a: float, b: float) -> float:
    return f32(f32(a) + f32(b))


def fsub(a: float, b: float) -> float:
    return f32(f32(a) - f32(b))


def fmul(a: float, b: float) -> float:
    return f32(f32(a) * f32(b))


def fdiv(a: float, b: float) -> float:
    return f32(f32(a) / f32(b))


def fsqrt(a: float) -> float:
    return f32(math.sqrt(f32(a)))


def facos(a: float) -> float:
    return f32(math.acos(f32(a)))


def fcos(a: float) -> float:
    return f32(math.cos(f32(a)))


def flog(a: float) -> float:
    return f32(math.log(f32(a)))


def fpow(a: float, b: float) -> float:
    return f32(math.pow(f32(a), f32(b)))


def ffma(a: float, b: float, c: float) -> float:
    """One correctly rounded binary32 fused multiply-add for binary32 inputs."""

    # A binary64 product and sum represent the exact binary32 product/sum here
    # (at most 49 significant bits), then the final f32 conversion mirrors fma.
    return f32(float(f32(a)) * float(f32(b)) + float(f32(c)))


def f_two_sum(a: float, b: float) -> tuple[float, float]:
    hi = fadd(a, b)
    bb = fsub(hi, a)
    lo = fadd(fsub(a, fsub(hi, bb)), fsub(b, bb))
    return hi, lo


def f_two_product(a: float, b: float) -> tuple[float, float]:
    hi = fmul(a, b)
    return hi, ffma(a, b, -hi)


def fds_normalize(value: tuple[float, float]) -> tuple[float, float]:
    return f_two_sum(value[0], value[1])


def fds_add(
    a: tuple[float, float], b: tuple[float, float]
) -> tuple[float, float]:
    leading = f_two_sum(a[0], b[0])
    trailing = f_two_sum(leading[0], fadd(a[1], b[1]))
    return fds_normalize((trailing[0], fadd(leading[1], trailing[1])))


def fds_mul(
    a: tuple[float, float], b: tuple[float, float]
) -> tuple[float, float]:
    hi = fmul(a[0], b[0])
    lo = ffma(a[0], b[0], -hi)
    lo = ffma(a[0], b[1], lo)
    lo = ffma(a[1], b[0], lo)
    lo = ffma(a[1], b[1], lo)
    return fds_normalize((hi, lo))


def fds_scale(a: tuple[float, float], b: float) -> tuple[float, float]:
    return fds_mul(a, (f32(b), f32(0.0)))


def fds_value(value: tuple[float, float]) -> float:
    return fadd(value[0], value[1])


def f_sqrt_ds(value: float) -> tuple[float, float]:
    hi = fsqrt(max(f32(value), f32(1.0e-12)))
    residual = ffma(-hi, hi, value)
    lo = fdiv(residual, max(fmul(f32(2.0), hi), f32(1.0e-12)))
    return fds_normalize((hi, lo))


def f_poly4(c0: float, c1: float, c2: float, c3: float, c4: float, x: float) -> float:
    return ffma(ffma(ffma(ffma(c4, x, c3), x, c2), x, c1), x, c0)


def f_log1p_positive(z: float) -> float:
    z = max(f32(z), f32(0.0))
    if z >= f32(0.125):
        return flog(fadd(f32(1.0), z))
    y = fdiv(z, fadd(f32(2.0), z))
    y2 = fmul(y, y)
    p = fdiv(f32(1.0), f32(11.0))
    for coefficient in (1.0 / 9.0, 1.0 / 7.0, 1.0 / 5.0, 1.0 / 3.0, 1.0):
        p = ffma(p, y2, f32(coefficient))
    return fmul(fmul(f32(2.0), y), p)


def repo_kerr_isco_float(spin: float) -> float:
    a = min(max(f32(spin), f32(-0.999)), f32(0.999))
    a2 = fmul(a, a)
    one_third = fdiv(f32(1.0), f32(3.0))
    term = fpow(max(fsub(f32(1.0), a2), f32(0.0)), one_third)
    roots = fadd(
        fpow(fadd(f32(1.0), a), one_third),
        fpow(fsub(f32(1.0), a), one_third),
    )
    z1 = fadd(f32(1.0), fmul(term, roots))
    z2 = fsqrt(max(fadd(fmul(f32(3.0), a2), fmul(z1, z1)), f32(0.0)))
    sign = f32(1.0 if a >= 0.0 else -1.0)
    radical = fsqrt(
        max(
            fmul(
                fsub(f32(3.0), z1),
                fadd(fadd(f32(3.0), z1), fmul(f32(2.0), z2)),
            ),
            f32(0.0),
        )
    )
    return fsub(fadd(f32(3.0), z2), fmul(sign, radical))


def repo_nt_q_inner_float(
    r_m: float, r_ms_m: float, spin: float, exact_isco_boundary: bool
) -> float:
    x = f_sqrt_ds(r_ms_m)
    xr = f_sqrt_ds(r_m)
    a = (f32(spin), f32(0.0))
    x2 = fds_mul(x, x)
    x3 = fds_mul(x2, x)
    x4 = fds_mul(x2, x2)
    ax = fds_mul(a, x)
    a2 = fds_mul(a, a)
    n0ds = fds_add(
        fds_add(fds_add(x4, fds_scale(x2, -6.0)), fds_scale(ax, 8.0)),
        fds_scale(a2, -3.0),
    )
    d0ds = fds_add(fds_add(x4, fds_scale(x2, -3.0)), fds_scale(ax, 2.0))
    n1ds = fds_add(
        fds_add(fds_scale(x3, 4.0), fds_scale(x, -12.0)), fds_scale(a, 8.0)
    )
    n2ds = fds_add(fds_scale(x2, 6.0), (f32(-6.0), f32(0.0)))
    d1ds = fds_add(
        fds_add(fds_scale(x3, 4.0), fds_scale(x, -6.0)), fds_scale(a, 2.0)
    )
    d2ds = fds_add(fds_scale(x2, 6.0), (f32(-3.0), f32(0.0)))
    n0 = f32(0.0) if exact_isco_boundary else fds_value(n0ds)
    n1, n2 = fds_value(n1ds), fds_value(n2ds)
    n3 = fds_value(fds_scale(x, 4.0))
    d0, d1, d2, d3 = fds_value(d0ds), fds_value(d1ds), fds_value(d2ds), n3
    radial_delta = fsub(r_m, r_ms_m)
    dx = fdiv(radial_delta, max(fds_value(fds_add(xr, x)), f32(1.0e-12)))
    half = fmul(f32(0.5), dx)
    nodes = (
        0.1834346424956498,
        0.5255324099163290,
        0.7966664774136267,
        0.9602898564975363,
    )
    weights = (
        0.3626837833783620,
        0.3137066458778873,
        0.2223810344533745,
        0.1012285362903763,
    )
    integral = (f32(0.0), f32(0.0))
    for node, weight in zip(nodes, weights):
        offset = fmul(half, f32(node))
        s0, s1 = fsub(half, offset), fadd(half, offset)
        ratio0 = fdiv(
            f_poly4(n0, n1, n2, n3, f32(1.0), s0),
            f_poly4(d0, d1, d2, d3, f32(1.0), s0),
        )
        ratio1 = fdiv(
            f_poly4(n0, n1, n2, n3, f32(1.0), s1),
            f_poly4(d0, d1, d2, d3, f32(1.0), s1),
        )
        integral = fds_add(integral, f_two_product(f32(weight), ratio0))
        integral = fds_add(integral, f_two_product(f32(weight), ratio1))
    return fds_value(fds_scale(integral, half))


def repo_nt_q_outer_float(r_m: float, r_ms_m: float, spin: float) -> float:
    x0ds, xds = f_sqrt_ds(r_ms_m), f_sqrt_ds(r_m)
    x0 = fds_value(x0ds)
    dx = fdiv(
        fsub(r_m, r_ms_m), max(fds_value(fds_add(xds, x0ds)), f32(1.0e-12))
    )
    a = f32(spin)
    psi = fdiv(facos(min(max(a, f32(-0.999999)), f32(0.999999))), f32(3.0))
    pi = f32(math.pi)
    x1 = fmul(f32(2.0), fcos(fsub(psi, fdiv(pi, f32(3.0)))))
    x2 = fmul(f32(2.0), fcos(fadd(psi, fdiv(pi, f32(3.0)))))
    x3 = fmul(f32(-2.0), fcos(psi))
    roots = (x1, x2, x3)
    terms: list[tuple[float, float]] = [(dx, f32(0.0))]
    terms.append(f_two_product(fmul(f32(-1.5), a), f_log1p_positive(fdiv(dx, x0))))
    for index, xi in enumerate(roots):
        xj, xk = [roots[j] for j in range(3) if j != index]
        denominator = fmul(fmul(xi, fsub(xi, xj)), fsub(xi, xk))
        denominator = (
            denominator
            if abs(denominator) > f32(1.0e-12)
            else f32(math.copysign(f32(1.0e-12), denominator))
        )
        delta = fsub(xi, a)
        coefficient = fdiv(fmul(f32(3.0), fmul(delta, delta)), denominator)
        edge_delta = max(fsub(x0, xi), f32(1.0e-12))
        terms.append(
            f_two_product(-coefficient, f_log1p_positive(fdiv(dx, edge_delta)))
        )
    q = (f32(0.0), f32(0.0))
    for term in terms:
        q = fds_add(q, term)
    return fds_value(q)


def repo_nt_flux_float(r_m: float, r_ms_m: float, spin: float) -> float:
    """Operation-rounded binary32 mirror of disk_nt_flux_shape."""

    r_m, r_ms_m, spin = f32(r_m), f32(r_ms_m), f32(spin)
    if not r_m > r_ms_m:
        return 0.0
    eps = f32(1.0e-12)
    a = min(max(spin, f32(-0.999)), f32(0.999))
    xds, x0ds = f_sqrt_ds(r_m), f_sqrt_ds(r_ms_m)
    x, x0 = fds_value(xds), fds_value(x0ds)
    dx = fdiv(fsub(r_m, r_ms_m), max(fadd(x, x0), eps))
    intended_isco = repo_kerr_isco_float(a)
    exact_isco_boundary = abs(fsub(r_ms_m, intended_isco)) <= fmul(
        f32(8.0e-7), max(intended_isco, f32(1.0))
    )
    q = (
        repo_nt_q_inner_float(r_m, r_ms_m, a, exact_isco_boundary)
        if dx <= fmul(f32(0.20), x0)
        else repo_nt_q_outer_float(r_m, r_ms_m, a)
    )
    pi = f32(math.pi)
    x3term = fmul(fmul(x, x), x)
    orbit_den = fadd(
        fsub(x3term, fmul(f32(3.0), x)), fmul(f32(2.0), a)
    )
    den = fmul(fmul(fmul(fmul(f32(4.0), pi), r_m), x), x)
    den = max(fmul(den, orbit_den), eps)
    fpt = fdiv(fmul(f32(1.5), q), den)
    return fpt if math.isfinite(fpt) and fpt > 0.0 else 0.0


def repo_nt_flux_double(r_m: float, r_ms_m: float, spin: float) -> float:
    """Binary64 evaluation of the same repository equation."""

    if not r_m > r_ms_m:
        return 0.0
    a = min(max(spin, -0.999), 0.999)
    x, x0 = math.sqrt(max(r_m, 1e-12)), math.sqrt(max(r_ms_m, 1e-12))
    psi = math.acos(min(max(a, -0.999999), 0.999999)) / 3.0
    x1 = 2.0 * math.cos(psi - math.pi / 3.0)
    x2 = 2.0 * math.cos(psi + math.pi / 3.0)
    x3 = -2.0 * math.cos(psi)
    f0 = x - x0 - 1.5 * a * math.log(max(x / max(x0, 1e-12), 1e-12))

    def safe(value: float) -> float:
        return value if abs(value) > 1e-12 else math.copysign(1e-12, value)

    d1 = safe(x1 * (x1 - x2) * (x1 - x3))
    d2 = safe(x2 * (x2 - x1) * (x2 - x3))
    d3 = safe(x3 * (x3 - x1) * (x3 - x2))
    t1 = 3.0 * (x1 - a) ** 2 / d1
    t2 = 3.0 * (x2 - a) ** 2 / d2
    t3 = 3.0 * (x3 - a) ** 2 / d3
    e1, e2, e3 = safe(x0 - x1), safe(x0 - x2), safe(x0 - x3)
    l1 = math.log(max((x - x1) / e1, 1e-12))
    l2 = math.log(max((x - x2) / e2, 1e-12))
    l3 = math.log(max((x - x3) / e3, 1e-12))
    q = f0 - t1 * l1 - t2 * l2 - t3 * l3
    den = max(4.0 * math.pi * r_m * x * x * (x**3 - 3.0 * x + 2.0 * a), 1e-12)
    fpt = 1.5 * q / den
    return fpt if math.isfinite(fpt) and fpt > 0.0 else 0.0


def page_thorne_q_cancellation_condition(r_m: float, r_ms_m: float, spin: float) -> float:
    """Return sum(abs(q terms))/abs(q) for the Page--Thorne bracket."""

    a = min(max(spin, -0.999), 0.999)
    x, x0 = math.sqrt(r_m), math.sqrt(r_ms_m)
    psi = math.acos(a) / 3.0
    x1 = 2.0 * math.cos(psi - math.pi / 3.0)
    x2 = 2.0 * math.cos(psi + math.pi / 3.0)
    x3 = -2.0 * math.cos(psi)
    f0 = x - x0 - 1.5 * a * math.log(x / x0)
    terms = [f0]
    for xi, xj, xk in ((x1, x2, x3), (x2, x1, x3), (x3, x1, x2)):
        coefficient = 3.0 * (xi - a) ** 2 / (xi * (xi - xj) * (xi - xk))
        terms.append(-coefficient * math.log((x - xi) / (x0 - xi)))
    q = sum(terms)
    return sum(abs(term) for term in terms) / max(abs(q), 1e-300)


def query_sim5(binary: Path, pairs: Iterable[tuple[float, float]]) -> list[dict[str, float]]:
    pair_list = list(pairs)
    input_text = "".join(f"{spin:.17g} {radius:.17g}\n" for spin, radius in pair_list)
    completed = run([str(binary)], input_text=input_text)
    rows: list[dict[str, float]] = []
    for line in completed.stdout.splitlines():
        fields = line.split()
        if len(fields) != 4:
            raise BenchmarkBlocked(f"unexpected SIM5 harness row: {line!r}")
        rows.append(
            {
                "spin": float(fields[0]),
                "innerRadiusM": float(fields[1]),
                "radiusM": float(fields[2]),
                "fluxCgs": float(fields[3]),
            }
        )
    if len(rows) != len(pair_list):
        raise BenchmarkBlocked(
            f"SIM5 harness row mismatch: expected {len(pair_list)}, got {len(rows)}"
        )
    return rows


def log_grid(lo: float, hi: float, count: int) -> list[float]:
    log_lo, log_hi = math.log(lo), math.log(hi)
    return [math.exp(log_lo + (log_hi - log_lo) * i / (count - 1)) for i in range(count)]


def quantile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    lo = int(math.floor(position))
    hi = min(lo + 1, len(ordered) - 1)
    weight = position - lo
    return ordered[lo] * (1.0 - weight) + ordered[hi] * weight


def trapz_log_radius(radii: list[float], values: list[float]) -> float:
    total = 0.0
    for i in range(1, len(radii)):
        dx = math.log(radii[i]) - math.log(radii[i - 1])
        total += 0.5 * (values[i] + values[i - 1]) * dx
    return total


def kerr_isco(spin: float) -> float:
    a = min(max(spin, -0.999), 0.999)
    z1 = 1.0 + (1.0 - a * a) ** (1.0 / 3.0) * (
        (1.0 + a) ** (1.0 / 3.0) + (1.0 - a) ** (1.0 / 3.0)
    )
    z2 = math.sqrt(3.0 * a * a + z1 * z1)
    sign = 1.0 if a >= 0.0 else -1.0
    return 3.0 + z2 - sign * math.sqrt((3.0 - z1) * (3.0 + z1 + 2.0 * z2))


def fit_log_slope(offsets: list[float], values: list[float]) -> float | None:
    points = [(math.log(x), math.log(y)) for x, y in zip(offsets, values) if x > 0 and y > 0]
    if len(points) < 2:
        return None
    mean_x = sum(x for x, _ in points) / len(points)
    mean_y = sum(y for _, y in points) / len(points)
    den = sum((x - mean_x) ** 2 for x, _ in points)
    return sum((x - mean_x) * (y - mean_y) for x, y in points) / den


def temperature_scaling_check() -> dict[str, Any]:
    # SI form corresponding to the dimensionless observable above.
    grav = 6.67430e-11
    light = 299_792_458.0
    sigma_sb = 5.670374419e-8
    solar_mass = 1.98847e30
    shape = repo_nt_flux_double(12.0, 6.0, 0.0)
    cases = [
        ("mass_x10_fixed_mdot", 10.0, 1.0e15, 100.0, 1.0e15),
        ("mdot_x16_fixed_mass", 10.0, 1.0e15, 10.0, 1.6e16),
        ("combined", 10.0, 1.0e15, 1.0e6, 3.0e20),
    ]
    rows = []
    errors = []
    for name, m1_solar, mdot1, m2_solar, mdot2 in cases:
        m1, m2 = m1_solar * solar_mass, m2_solar * solar_mass
        f1 = mdot1 * light**6 / (grav**2 * m1**2) * shape
        f2 = mdot2 * light**6 / (grav**2 * m2**2) * shape
        t1, t2 = (f1 / sigma_sb) ** 0.25, (f2 / sigma_sb) ** 0.25
        measured = t2 / t1
        expected = ((mdot2 / m2**2) / (mdot1 / m1**2)) ** 0.25
        error = abs(measured - expected) / max(abs(expected), 1e-300)
        errors.append(error)
        rows.append(
            {
                "name": name,
                "mass1Solar": m1_solar,
                "mass2Solar": m2_solar,
                "mdot1KgPerS": mdot1,
                "mdot2KgPerS": mdot2,
                "temperature1K": t1,
                "temperature2K": t2,
                "measuredRatio": measured,
                "expectedRatio": expected,
                "relativeError": error,
            }
        )
    return {
        "law": "T_eff proportional to (Mdot_kg_s / M_BH_kg^2)^(1/4) at fixed r/(GM/c^2)",
        "physicalFluxSI": "F_local[W m^-2] = Mdot c^6/(G^2 M_BH^2) * f_PT",
        "fixedDimensionlessRadiusM": 12.0,
        "shape": shape,
        "cases": rows,
        "maxRelativeError": max(errors),
        "passed": max(errors) < 1.0e-12,
    }


def benchmark(args: argparse.Namespace) -> dict[str, Any]:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    repo_identity = repository_source_identity()
    sim5 = ensure_sim5(Path(args.sim5_root))
    binary = build_sim5_harness(sim5, out_dir)

    inner_query = query_sim5(binary, [(spin, -1.0) for spin in SPINS])
    spin_states = [
        {
            "requested": requested,
            "actualBinary32": row["spin"],
            "innerRadiusM": row["innerRadiusM"],
            "documentedSim5Domain": row["spin"] >= 0.0,
        }
        for requested, row in zip(SPINS, inner_query)
    ]

    pointwise_path = out_dir / "nt_flux_pointwise.csv"
    pointwise_rows: list[dict[str, Any]] = []
    per_spin = []
    # The pinned SIM5 state is binary32.  Divide out the *stored* values, not
    # their requested decimal spellings, or a spurious 1.49e-8 offset remains.
    sim5_mass_actual = f32(SIM5_MASS_MSUN)
    sim5_mdot_actual = f32(SIM5_MDOT_EDD)
    normalization = SIM5_CGS_FACTOR * sim5_mdot_actual / sim5_mass_actual

    for state in spin_states:
        spin = float(state["actualBinary32"])
        inner = float(state["innerRadiusM"])
        # The production Metal function receives binary32 coordinates.  Give
        # SIM5 the exact same representable radius instead of comparing its
        # binary64 radius against a silently rounded repository coordinate.
        radii = [
            f32(radius)
            for radius in log_grid(
                inner * (1.0 + GRID_EDGE_OFFSET),
                GRID_OUTER_RADIUS_M,
                PRIMARY_POINTS,
            )
        ]
        external = query_sim5(binary, [(spin, radius) for radius in radii])
        sim_values = [row["fluxCgs"] / normalization for row in external]
        float_values = [repo_nt_flux_float(radius, inner, spin) for radius in radii]
        double_values = [repo_nt_flux_double(radius, inner, spin) for radius in radii]
        peak = max(sim_values)
        relative_errors = []
        double_errors = []
        science_errors = []
        edge_absolute_errors = []
        double_science_errors = []
        double_edge_absolute_errors = []
        local_rows = []
        for radius, sim_value, float_value, double_value in zip(
            radii, sim_values, float_values, double_values
        ):
            absolute = abs(float_value - sim_value)
            relative = absolute / max(abs(sim_value), 1e-300)
            double_relative = abs(double_value - sim_value) / max(abs(sim_value), 1e-300)
            fraction_peak = sim_value / peak
            regime = (
                "relative" if fraction_peak >= RELATIVE_GATE_FRACTION_OF_PEAK else "edge-absolute"
            )
            relative_errors.append(relative)
            double_errors.append(double_relative)
            if regime == "relative":
                science_errors.append(relative)
                double_science_errors.append(double_relative)
            else:
                edge_absolute_errors.append(absolute / peak)
                double_edge_absolute_errors.append(abs(double_value - sim_value) / peak)
            row = {
                "sampleSet": "primary-log-grid",
                "spin": spin,
                "sim5DocumentedSpinDomain": spin >= 0.0,
                "innerRadiusM": inner,
                "radiusM": radius,
                "sim5FluxCgs": sim_value * normalization,
                "sim5DimensionlessFlux": sim_value,
                "repoFloatDimensionlessFlux": float_value,
                "repoDoubleDimensionlessFlux": double_value,
                "absoluteError": absolute,
                "relativeError": relative,
                "doubleMirrorRelativeError": double_relative,
                "sim5FluxFractionOfPeak": fraction_peak,
                "gateRegime": regime,
            }
            pointwise_rows.append(row)
            local_rows.append(row)
        worst = max(local_rows, key=lambda row: row["relativeError"])
        above_1e5_peak = [
            row for row in local_rows if row["sim5FluxFractionOfPeak"] >= 1.0e-5
        ]
        failed_above_1e5_peak = [
            row for row in above_1e5_peak if row["relativeError"] > RELATIVE_GATE
        ]
        last_failure = (
            max(failed_above_1e5_peak, key=lambda row: row["radiusM"])
            if failed_above_1e5_peak
            else None
        )
        per_spin.append(
            {
                **state,
                "points": len(radii),
                "radiusRangeM": [radii[0], radii[-1]],
                "sim5DimensionlessPeak": peak,
                "floatMirror": {
                    "medianRelativeError": quantile(relative_errors, 0.5),
                    "p95RelativeError": quantile(relative_errors, 0.95),
                    "maxRelativeErrorAllPoints": max(relative_errors),
                    "maxRelativeErrorAboveFluxGate": max(science_errors, default=0.0),
                    "maxAbsoluteErrorOverPeakBelowFluxGate": max(
                        edge_absolute_errors, default=0.0
                    ),
                    "worstPoint": {
                        key: worst[key]
                        for key in (
                            "radiusM",
                            "sim5DimensionlessFlux",
                            "repoFloatDimensionlessFlux",
                            "relativeError",
                            "sim5FluxFractionOfPeak",
                        )
                    },
                    "worstPointCancellationCondition": page_thorne_q_cancellation_condition(
                        worst["radiusM"], inner, spin
                    ),
                    "failureExtentAbove1e5Peak": {
                        "eligiblePoints": len(above_1e5_peak),
                        "failedPoints": len(failed_above_1e5_peak),
                        "maxRelativeError": max(
                            (row["relativeError"] for row in above_1e5_peak),
                            default=0.0,
                        ),
                        "lastFailureRadiusM": None
                        if last_failure is None
                        else last_failure["radiusM"],
                        "lastFailureRadiusOverInner": None
                        if last_failure is None
                        else last_failure["radiusM"] / inner,
                        "lastFailureFluxFractionOfPeak": None
                        if last_failure is None
                        else last_failure["sim5FluxFractionOfPeak"],
                        "lastFailureRelativeError": None
                        if last_failure is None
                        else last_failure["relativeError"],
                        "lastFailureCancellationCondition": None
                        if last_failure is None
                        else page_thorne_q_cancellation_condition(
                            last_failure["radiusM"], inner, spin
                        ),
                    },
                },
                "doubleMirror": {
                    "maxRelativeErrorAboveFluxGate": max(
                        double_science_errors, default=0.0
                    ),
                    "maxAbsoluteErrorOverPeakBelowFluxGate": max(
                        double_edge_absolute_errors, default=0.0
                    ),
                    "medianRelativeError": quantile(double_errors, 0.5),
                },
            }
        )

    edge_offsets = (0.0, 1e-8, 3e-8, 1e-7, 3e-7, 1e-6, 3e-6, 1e-5, 3e-5, 1e-4, 3e-4, 1e-3, 3e-3, 1e-2)
    edge_reports = []
    for state in spin_states:
        spin = float(state["actualBinary32"])
        sim_inner = float(state["innerRadiusM"])
        exact_inner = kerr_isco(spin)
        repo_exact_inner = repo_kerr_isco_float(spin)
        spin_summary = next(item for item in per_spin if item["actualBinary32"] == spin)
        peak = float(spin_summary["sim5DimensionlessPeak"])
        edge_radii = [f32(sim_inner * (1.0 + offset)) for offset in edge_offsets]
        sim_pairs = [(spin, radius) for radius in edge_radii]
        sim_rows = query_sim5(binary, sim_pairs)
        sim_dimensionless = [row["fluxCgs"] / normalization for row in sim_rows]
        repo_float = [
            repo_nt_flux_float(sim_inner * (1.0 + offset), sim_inner, spin)
            for offset in edge_offsets
        ]
        sim_edge_double = [
            repo_nt_flux_double(radius, sim_inner, spin) for radius in edge_radii
        ]
        exact_double = [
            repo_nt_flux_double(exact_inner * (1.0 + offset), exact_inner, spin)
            for offset in edge_offsets
        ]
        repo_exact_radii = [
            f32(repo_exact_inner * (1.0 + offset)) for offset in edge_offsets
        ]
        repo_exact_float = [
            repo_nt_flux_float(radius, repo_exact_inner, spin)
            for radius in repo_exact_radii
        ]
        fit_offsets = list(edge_offsets[9:])
        fit_values = exact_double[9:]
        first_positive = next(
            (offset for offset, value in zip(edge_offsets, repo_float) if value > 0.0), None
        )
        edge_relative_errors: list[float] = []
        edge_absolute_over_peak: list[float] = []
        edge_double_relative: list[float] = []
        edge_double_absolute_over_peak: list[float] = []
        probe_rows = []
        for offset, sim_value, float_value, sim_double, exact_value, sim_row in zip(
            edge_offsets,
            sim_dimensionless,
            repo_float,
            sim_edge_double,
            exact_double,
            sim_rows,
        ):
            fraction_peak = sim_value / peak
            absolute = abs(float_value - sim_value)
            relative = absolute / max(abs(sim_value), 1e-300)
            double_relative = abs(sim_double - sim_value) / max(abs(sim_value), 1e-300)
            regime = (
                "relative"
                if fraction_peak >= RELATIVE_GATE_FRACTION_OF_PEAK
                else "edge-absolute"
            )
            if regime == "relative":
                edge_relative_errors.append(relative)
                edge_double_relative.append(double_relative)
            else:
                edge_absolute_over_peak.append(absolute / peak)
                edge_double_absolute_over_peak.append(abs(sim_double - sim_value) / peak)
            pointwise_rows.append(
                {
                    "sampleSet": "zero-torque-edge",
                    "spin": spin,
                    "sim5DocumentedSpinDomain": spin >= 0.0,
                    "innerRadiusM": sim_inner,
                    "radiusM": sim_row["radiusM"],
                    "sim5FluxCgs": sim_row["fluxCgs"],
                    "sim5DimensionlessFlux": sim_value,
                    "repoFloatDimensionlessFlux": float_value,
                    "repoDoubleDimensionlessFlux": sim_double,
                    "absoluteError": absolute,
                    "relativeError": relative if sim_value > 0.0 else 0.0,
                    "doubleMirrorRelativeError": double_relative if sim_value > 0.0 else 0.0,
                    "sim5FluxFractionOfPeak": fraction_peak,
                    "gateRegime": regime,
                }
            )
            probe_rows.append(
                {
                    "deltaOverInner": offset,
                    "evaluatedBinary32DeltaOverInner": (
                        sim_row["radiusM"] - sim_inner
                    )
                    / sim_inner,
                    "sim5Dimensionless": sim_value,
                    "repoFloatAtSim5Edge": float_value,
                    "repoDoubleAtSim5Edge": sim_double,
                    "repoDoubleAtExactIsco": exact_value,
                    "relativeErrorAtSim5Edge": relative if sim_value > 0.0 else 0.0,
                    "absoluteErrorOverPeak": absolute / peak,
                    "gateRegime": regime,
                }
            )
        spin_summary["floatMirror"]["maxRelativeErrorAboveFluxGate"] = max(
            float(spin_summary["floatMirror"]["maxRelativeErrorAboveFluxGate"]),
            max(edge_relative_errors, default=0.0),
        )
        spin_summary["floatMirror"]["maxAbsoluteErrorOverPeakBelowFluxGate"] = max(
            float(spin_summary["floatMirror"]["maxAbsoluteErrorOverPeakBelowFluxGate"]),
            max(edge_absolute_over_peak, default=0.0),
        )
        spin_summary["doubleMirror"]["maxRelativeErrorAboveFluxGate"] = max(
            float(spin_summary["doubleMirror"]["maxRelativeErrorAboveFluxGate"]),
            max(edge_double_relative, default=0.0),
        )
        spin_summary["doubleMirror"]["maxAbsoluteErrorOverPeakBelowFluxGate"] = max(
            float(spin_summary["doubleMirror"]["maxAbsoluteErrorOverPeakBelowFluxGate"]),
            max(edge_double_absolute_over_peak, default=0.0),
        )
        edge_reports.append(
            {
                "spin": spin,
                "sim5InnerRadiusM": sim_inner,
                "sim5InnerOffsetFromExactIscoM": sim_inner - exact_inner,
                "exactIscoM": exact_inner,
                "repositoryIntendedExactIscoBinary32M": repo_exact_inner,
                "boundaryValues": {
                    "sim5Dimensionless": sim_dimensionless[0],
                    "repoFloat": repo_float[0],
                    "repoDoubleExactIsco": exact_double[0],
                    "repoFloatIntendedExactIsco": repo_exact_float[0],
                },
                "repoFloatFirstPositiveDeltaOverInner": first_positive,
                "exactIscoLogSlopeFitDelta1e-4To1e-2": fit_log_slope(
                    fit_offsets, fit_values
                ),
                "repoFloatIntendedExactIscoLogSlopeFitDelta1e-4To1e-2": fit_log_slope(
                    fit_offsets, repo_exact_float[9:]
                ),
                "repoFloatIntendedExactIscoProbes": [
                    {
                        "requestedDeltaOverInner": offset,
                        "evaluatedBinary32DeltaOverInner": (radius - repo_exact_inner)
                        / repo_exact_inner,
                        "flux": value,
                    }
                    for offset, radius, value in zip(
                        edge_offsets, repo_exact_radii, repo_exact_float
                    )
                ],
                "probes": probe_rows,
            }
        )

    with pointwise_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(pointwise_rows[0].keys()))
        writer.writeheader()
        writer.writerows(pointwise_rows)

    convergence = []
    for state in spin_states:
        spin = float(state["actualBinary32"])
        inner = float(state["innerRadiusM"])
        levels = []
        previous_sim: float | None = None
        previous_repo: float | None = None
        for count in CONVERGENCE_POINTS:
            radii = [
                f32(radius)
                for radius in log_grid(
                    inner * (1.0 + GRID_EDGE_OFFSET), GRID_OUTER_RADIUS_M, count
                )
            ]
            rows = query_sim5(binary, [(spin, radius) for radius in radii])
            sim_values = [row["fluxCgs"] / normalization for row in rows]
            repo_values = [repo_nt_flux_float(radius, inner, spin) for radius in radii]
            sim_integral = trapz_log_radius(radii, sim_values)
            repo_integral = trapz_log_radius(radii, repo_values)
            levels.append(
                {
                    "points": count,
                    "integralDefinition": "integral f_PT d(ln r); numerical convergence diagnostic only",
                    "sim5Integral": sim_integral,
                    "repoFloatIntegral": repo_integral,
                    "crossCodeRelativeDifference": abs(repo_integral - sim_integral)
                    / abs(sim_integral),
                    "sim5ChangeFromPrevious": None
                    if previous_sim is None
                    else abs(sim_integral - previous_sim) / abs(sim_integral),
                    "repoChangeFromPrevious": None
                    if previous_repo is None
                    else abs(repo_integral - previous_repo) / abs(repo_integral),
                }
            )
            previous_sim, previous_repo = sim_integral, repo_integral
        convergence.append({"spin": spin, "levels": levels})

    scaling = temperature_scaling_check()
    max_float_relative = max(
        row["floatMirror"]["maxRelativeErrorAboveFluxGate"] for row in per_spin
    )
    max_edge_absolute = max(
        row["floatMirror"]["maxAbsoluteErrorOverPeakBelowFluxGate"] for row in per_spin
    )
    max_double_relative = max(
        row["doubleMirror"]["maxRelativeErrorAboveFluxGate"] for row in per_spin
    )
    max_double_edge_absolute = max(
        row["doubleMirror"]["maxAbsoluteErrorOverPeakBelowFluxGate"] for row in per_spin
    )
    convergence_final = max(
        item["levels"][-1]["sim5ChangeFromPrevious"] for item in convergence
    )
    edge_zero_passed = all(
        all(abs(value) == 0.0 for value in report["boundaryValues"].values())
        for report in edge_reports
    )
    shifted_edge_distinguished = all(
        abs(report["sim5InnerRadiusM"] - report["repositoryIntendedExactIscoBinary32M"])
        > 8.0e-7 * max(report["repositoryIntendedExactIscoBinary32M"], 1.0)
        for report in edge_reports
    )
    intended_isco_quadratic = all(
        report["repoFloatIntendedExactIscoLogSlopeFitDelta1e-4To1e-2"] is not None
        and 1.9
        <= report["repoFloatIntendedExactIscoLogSlopeFitDelta1e-4To1e-2"]
        <= 2.05
        for report in edge_reports
    )
    gates = {
        "repositoryMirrorSourceLinked": repo_identity["linked"],
        "sim5PinnedCommit": sim5["commit"] == SIM5_COMMIT,
        "signedSpinGridCovered": all(any(abs(float(s["actualBinary32"]) - a) < 1e-6 for s in spin_states) for a in SPINS),
        # The independent path converts dimensionless F to a large cgs value
        # and back, and the near-edge formula is cancellation-conditioned.
        # 1e-9 is still four orders tighter than the scientific float gate.
        "doubleEquationRelativeErrorLe1e9": max_double_relative <= 1.0e-9,
        "doubleEquationEdgeAbsoluteErrorLe1e14Peak": max_double_edge_absolute <= 1.0e-14,
        "floatRelativeErrorLe1e5Above1e6Peak": max_float_relative <= RELATIVE_GATE,
        "floatAbsoluteErrorLe1e10PeakNearEdge": max_edge_absolute
        <= EDGE_ABSOLUTE_GATE_FRACTION_OF_PEAK,
        "zeroTorqueBoundaryExactlyZero": edge_zero_passed,
        "sim5ShiftedEdgeDistinctFromIntendedExactIsco": shifted_edge_distinguished,
        "intendedExactIscoQuadraticApproach": intended_isco_quadratic,
        "quadratureRefinementLe1e6": convergence_final <= 1.0e-6,
        "temperatureScaling": scaling["passed"],
    }

    report = {
        "benchmark": "NT-REF-1b",
        "executed": True,
        "passed": all(gates.values()),
        "scope": {
            "observable": "dimensionless local one-face fluid-comoving Page-Thorne flux f_PT(r)",
            "included": "closed analytic radial source profile outside the zero-torque edge",
            "excluded": [
                "observer transfer",
                "KERRBB or grtrans spectrum equality",
                "returning radiation",
                "limb darkening",
                "proper annular luminosity and global efficiency",
                "direct production-GPU scalar readback of disk_nt_flux_shape",
                "downstream disk_nt_flux_correction clamp and temperature normalization",
            ],
            "signedSpinCaveat": (
                "Pinned SIM5 source explicitly implements the negative-spin ISCO branch and "
                "accepts negative a without rejection, but its generated API documentation "
                "labels the public setup parameter [0,1]. Negative-spin rows are therefore "
                "reported as source-level cross-checks, not documented-SIM5-domain promotion."
            ),
        },
        "numericalInterpretation": {
            "diagnosis": (
                "The Page--Thorne q bracket subtracts four individually larger terms. "
                "Near the zero-torque edge q approaches zero quadratically, so binary32 "
                "loses significant digits (catastrophic cancellation). Operation ordering "
                "changes the residual but cannot restore the discarded precision."
            ),
            "implementedProductionFix": (
                "The Metal path now integrates the cancellation-free rational q'(x) with "
                "an 8-point Gauss--Legendre rule for delta-x <= 0.2 x0. FMA residuals form "
                "two-float polynomial coefficients without using float64. Outside that "
                "region it uses a stable positive log1p construction and compensated sum."
            ),
            "cpuDoubleLutContingency": (
                "A CPU binary64 LUT is not required for this local-flux gate. Keep it only "
                "as a contingency if future direct GPU readback under a changed Metal fast-"
                "math toolchain or a wider near-extremal spin domain fails the same thresholds."
            ),
            "float64GpuNote": (
                "Do not assume native Metal float64: Apple GPU Metal shading paths do not "
                "provide a portable high-throughput double-precision solution. CPU binary64 "
                "precomputation or a stable binary32 formula is required."
            ),
        },
        "unitsAndNormalization": {
            "repositoryOutput": "dimensionless f_PT",
            "sim5Output": "erg cm^-2 s^-1, local one-face comoving flux",
            "sim5Configuration": {
                "requestedMassSolar": SIM5_MASS_MSUN,
                "requestedMdotEddington": SIM5_MDOT_EDD,
                "storedBinary32MassSolar": sim5_mass_actual,
                "storedBinary32MdotEddington": sim5_mdot_actual,
            },
            "conversion": (
                "f_PT = F_SIM5_cgs / (9.1721376255e28 * mdot_Edd / M_solar)"
            ),
            "numericDivisor": normalization,
            "peakNormalized": False,
            "innerBoundaryConvention": (
                "SIM5 disk_nt_r_min returns exact Kerr ISCO + 1e-3 M and stores it in float; "
                "the same returned binary32 radius is passed to the repository equation."
            ),
            "radiusEvaluationConvention": (
                "Every comparison radius is rounded once to binary32 before being passed "
                "to either implementation, matching the production Metal coordinate and "
                "preventing a binary64-vs-binary32 abscissa mismatch near the edge."
            ),
            "cgsToSI": "1 erg cm^-2 s^-1 = 1e-3 W m^-2",
        },
        "repositorySource": repo_identity,
        "independentReference": {key: value for key, value in sim5.items() if key != "source"},
        "grid": {
            "spinsRequested": list(SPINS),
            "pointsPerSpin": PRIMARY_POINTS,
            "innerStart": f"r_inner * (1 + {GRID_EDGE_OFFSET})",
            "outerRadiusM": GRID_OUTER_RADIUS_M,
            "spacing": "logarithmic",
            "evaluatedCoordinate": "shared binary32 radius for SIM5 and repository",
        },
        "thresholds": {
            "relativeError": RELATIVE_GATE,
            "relativeRegimeMinFluxOverPeak": RELATIVE_GATE_FRACTION_OF_PEAK,
            "edgeAbsoluteErrorOverPeak": EDGE_ABSOLUTE_GATE_FRACTION_OF_PEAK,
            "binary64EquationRelativeError": 1.0e-9,
            "binary64EdgeAbsoluteErrorOverPeak": 1.0e-14,
            "intendedExactIscoLogSlope": [1.9, 2.05],
        },
        "summary": {
            "maxFloatRelativeErrorAboveFluxGate": max_float_relative,
            "maxFloatAbsoluteErrorOverPeakBelowFluxGate": max_edge_absolute,
            "maxDoubleMirrorRelativeError": max_double_relative,
            "maxDoubleMirrorAbsoluteErrorOverPeakNearEdge": max_double_edge_absolute,
            "maxFinalQuadratureRefinementChange": convergence_final,
        },
        "perSpin": per_spin,
        "zeroTorqueEdge": edge_reports,
        "convergence": convergence,
        "temperatureScaling": scaling,
        "gates": gates,
        "artifacts": {
            "pointwiseCsv": str(pointwise_path),
            "compiledHarness": str(binary),
        },
    }
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--sim5-root", default=str(DEFAULT_SIM5))
    return parser.parse_args()


def write_markdown_report(report: dict[str, Any], path: Path) -> None:
    if not report.get("executed"):
        path.write_text(
            "# NT-REF-1b\n\n"
            f"BLOCKED: {report.get('reason', 'unknown reason')}\n",
            encoding="utf-8",
        )
        return
    summary = report["summary"]
    lines = [
        "# NT-REF-1b: repository Page--Thorne flux vs pinned SIM5",
        "",
        f"Overall result: **{'PASS' if report['passed'] else 'FAIL'}**.",
        "",
        "## Exact scope and independence",
        "",
        "The compared observable is the dimensionless local, one-face, fluid-comoving "
        "Page--Thorne flux `f_PT(r)`. The external values come from the exact "
        "`disk_nt_r_min` and `disk_nt_flux` bodies extracted from the pinned SIM5 git "
        f"object at `{report['independentReference']['commit']}` and compiled as C. The "
        "repository side is a manually reviewed binary32 operation mirror whose token "
        "checksum is tied to `disk_nt_flux_shape`. These are independently maintained "
        "implementations; the harness does not copy SIM5's result into the repository path.",
        "",
        "This is not an observer spectrum, ray-transfer, KERRBB, grtrans, returning-radiation, "
        "proper-annular-luminosity, or production-GPU validation.",
        "",
        "## Units and normalization",
        "",
        "SIM5 returns `erg cm^-2 s^-1`. The harness divides by exactly "
        "`9.1721376255e28 * stored_mdot_Edd / stored_M_solar` to recover `f_PT`. "
        "There is no peak normalization. SIM5's binary32-stored setup values and its "
        "`r_ISCO + 1e-3 M` edge are used verbatim.",
        "",
        "## Pointwise result",
        "",
        "| spin a | SIM5 documented domain | max float rel. error | max edge abs./peak | "
        "last failed r/r_in (F/F_peak >= 1e-5) |",
        "| ---: | :---: | ---: | ---: | ---: |",
    ]
    for item in report["perSpin"]:
        floating = item["floatMirror"]
        extent = floating["failureExtentAbove1e5Peak"]
        last = extent["lastFailureRadiusOverInner"]
        lines.append(
            f"| {item['actualBinary32']:.9g} | "
            f"{'yes' if item['documentedSim5Domain'] else 'no (source path only)'} | "
            f"{floating['maxRelativeErrorAboveFluxGate']:.6g} | "
            f"{floating['maxAbsoluteErrorOverPeakBelowFluxGate']:.6g} | "
            f"{'none' if last is None else f'{last:.6g}'} |"
        )
    lines.extend(
        [
            "",
            f"The binary64 equation mirror agrees to {summary['maxDoubleMirrorRelativeError']:.3g} "
            "relative in the gated region. The binary32 mirror reaches "
            f"{summary['maxFloatRelativeErrorAboveFluxGate']:.3g} relative error and "
            f"{summary['maxFloatAbsoluteErrorOverPeakBelowFluxGate']:.3g} of peak in the "
            "near-edge absolute regime.",
            "",
            "## Diagnosis and remedy",
            "",
            report["numericalInterpretation"]["diagnosis"],
            "",
            report["numericalInterpretation"]["implementedProductionFix"],
            "",
            report["numericalInterpretation"]["cpuDoubleLutContingency"],
            "",
            report["numericalInterpretation"]["float64GpuNote"],
            "",
            "## Other gates",
            "",
            f"The exact boundary is zero for every spin. The exact-ISCO log-slope fits are "
            "approximately two, consistent with the quadratic zero-torque approach. "
            f"The finest quadrature refinement change is "
            f"{summary['maxFinalQuadratureRefinementChange']:.3g}. The analytic physical "
            "temperature scaling `T_eff proportional to (Mdot/M_BH^2)^(1/4)` passes with "
            f"maximum relative error {report['temperatureScaling']['maxRelativeError']:.3g}.",
            "",
            f"Pointwise CSV: `{report['artifacts']['pointwiseCsv']}`",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "nt_flux_sim5_benchmark.json"
    try:
        report = benchmark(args)
    except (BenchmarkBlocked, subprocess.CalledProcessError, OSError, ValueError) as error:
        report = {
            "benchmark": "NT-REF-1b",
            "executed": False,
            "passed": False,
            "blocked": True,
            "reason": str(error),
        }
        if isinstance(error, subprocess.CalledProcessError):
            report["command"] = error.cmd
            report["stdout"] = error.stdout
            report["stderr"] = error.stderr
    markdown_path = out_dir / "nt_flux_sim5_benchmark.md"
    if report.get("executed"):
        report.setdefault("artifacts", {})["markdownReport"] = str(markdown_path)
    write_markdown_report(report, markdown_path)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    console = {
        "benchmark": report.get("benchmark"),
        "executed": report.get("executed"),
        "passed": report.get("passed"),
        "blocked": report.get("blocked", False),
        "reason": report.get("reason"),
        "summary": report.get("summary"),
        "gates": report.get("gates"),
    }
    print(json.dumps(console, indent=2, sort_keys=True))
    print(f"report={report_path}")
    raise SystemExit(0 if report.get("passed") else 1)


if __name__ == "__main__":
    main()
