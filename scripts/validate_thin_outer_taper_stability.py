#!/usr/bin/env python3
"""Validate binary32-stable Page--Thorne outer-edge taper evaluation.

The physical taper is unchanged:

    1 - smoothstep(t) = (1 - t)^2 (1 + 2 t),  0 <= t <= 1.

The factored form avoids rounding ``smoothstep`` to exactly one before the
subtraction.  The runtime gate repeats the finite-observer 384x256 production
scene that previously produced four invalid disk hits just inside r=80M.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import stat
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
METAL_SOURCE = ROOT / "Blackhole" / "Metal" / "disk_models.metal"
PAIR_SCHEMA = "blackhole-renderer-product-pair-v1"
BUILD_SCHEMA = "blackhole-renderer-build-contract-v3"
COLLISION = struct.Struct("<IffI4f4f4f")
WIDTH = 384
HEIGHT = 256
PIXELS = WIDTH * HEIGHT
PREVIOUSLY_INVALID_PIXELS = ((2, 55), (381, 55), (47, 145), (336, 145))


class ValidationError(RuntimeError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def old_taper_f32(t_value: float) -> float:
    t = f32(t_value)
    smooth = f32(
        f32(t * t) * f32(f32(3.0) - f32(f32(2.0) * t))
    )
    return f32(f32(1.0) - smooth)


def stable_taper_f32(t_value: float) -> float:
    t = f32(t_value)
    one_minus_t = f32(f32(1.0) - t)
    return f32(
        f32(one_minus_t * one_minus_t)
        * f32(f32(1.0) + f32(f32(2.0) * t))
    )


def formula_validation() -> dict[str, Any]:
    source = METAL_SOURCE.read_text(encoding="utf-8")
    required = (
        "float t = clamp((u - 0.80) / 0.20, 0.0, 1.0);",
        "float oneMinusT = 1.0 - t;",
        "return oneMinusT * oneMinusT * (1.0 + 2.0 * t);",
    )
    check(
        all(token in source for token in required),
        "production Metal source does not contain the stable factored taper",
    )
    function_start = source.find(
        "static inline float disk_thin_outer_flux_taper"
    )
    function_end = source.find("\n}", function_start)
    check(
        function_start >= 0
        and function_end > function_start
        and "1.0 - smoothstep" not in source[function_start:function_end],
        "outer-taper function still evaluates one minus smoothstep directly",
    )

    representative_t = f32(0.9999358)
    old_value = old_taper_f32(representative_t)
    stable_value = stable_taper_f32(representative_t)
    reference_value = (
        (1.0 - float(representative_t)) ** 2
        * (1.0 + 2.0 * float(representative_t))
    )
    check(
        old_value == 0.0
        and stable_value > 0.0
        and reference_value > 0.0,
        "representative binary32 cancellation case was not reproduced",
    )
    representative_relative = abs(stable_value - reference_value) / reference_value
    check(
        representative_relative <= 2.0e-7,
        "factored binary32 taper disagrees with binary64 reference",
    )

    samples = [
        0.0,
        0.1,
        0.25,
        0.5,
        0.75,
        0.9,
        0.99,
        0.999,
        0.9999,
        0.9999358,
        0.99995,
        0.99999,
        math.nextafter(1.0, 0.0),
        1.0,
    ]
    rows: list[dict[str, float]] = []
    max_absolute = 0.0
    max_relative = 0.0
    for raw in samples:
        t = f32(raw)
        observed = stable_taper_f32(t)
        expected = (1.0 - float(t)) ** 2 * (1.0 + 2.0 * float(t))
        absolute = abs(observed - expected)
        relative = absolute / expected if expected > 0.0 else absolute
        max_absolute = max(max_absolute, absolute)
        max_relative = max(max_relative, relative)
        check(
            observed >= 0.0
            and observed <= 1.0
            and (t == 1.0 or observed > 0.0),
            f"stable taper lost positivity at t={t}",
        )
        rows.append(
            {
                "tBinary32": t,
                "stableBinary32": observed,
                "referenceBinary64": expected,
                "absoluteError": absolute,
                "relativeError": relative,
            }
        )
    check(
        max_absolute <= 8.0e-8 and max_relative <= 2.0e-7,
        "factored taper formula sweep exceeded binary32 tolerance",
    )
    return {
        "physicalIdentity": "1-smoothstep(t)=(1-t)^2*(1+2t)",
        "sourceSHA256": sha256(METAL_SOURCE),
        "representativeCancellation": {
            "tBinary32": representative_t,
            "oldDirectSubtraction": old_value,
            "stableFactored": stable_value,
            "referenceBinary64": reference_value,
            "stableRelativeError": representative_relative,
        },
        "sampleCount": len(rows),
        "maxAbsoluteError": max_absolute,
        "maxRelativeError": max_relative,
        "samples": rows,
        "passed": True,
    }


def private_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=False, mode=0o700)
    os.chmod(path, 0o700)
    info = path.lstat()
    check(
        stat.S_ISDIR(info.st_mode)
        and not stat.S_ISLNK(info.st_mode)
        and info.st_uid == os.getuid()
        and (stat.S_IMODE(info.st_mode) & 0o077) == 0,
        f"runtime directory is not private: {path}",
    )


def verify_product(
    binary: Path,
    *,
    expected_binary: str,
    expected_metallib: str,
    expected_manifest: str,
) -> dict[str, Any]:
    binary = binary.resolve()
    metallib = binary.parent / "default.metallib"
    manifest = binary.parent / "renderer_product_pair_v1.json"
    check(binary.is_file(), f"renderer binary missing: {binary}")
    check(metallib.is_file(), f"adjacent metallib missing: {metallib}")
    check(manifest.is_file(), f"pair manifest missing: {manifest}")
    observed = {
        "binarySHA256": sha256(binary),
        "metallibSHA256": sha256(metallib),
        "manifestSHA256": sha256(manifest),
    }
    check(
        observed["binarySHA256"] == expected_binary,
        "renderer binary hash does not match the explicit expected identity",
    )
    check(
        observed["metallibSHA256"] == expected_metallib,
        "renderer metallib hash does not match the explicit expected identity",
    )
    check(
        observed["manifestSHA256"] == expected_manifest,
        "renderer pair-manifest hash does not match the explicit expected identity",
    )
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    check(payload.get("schema") == PAIR_SCHEMA, "pair manifest schema mismatch")
    check(
        payload.get("executableSHA256") == expected_binary
        and payload.get("metalLibrarySHA256") == expected_metallib
        and payload.get("metalMathMode") == "safe-precise"
        and payload.get("metalLibraryLoadPolicy")
        == "executable-adjacent-v1",
        "pair manifest does not bind the expected safe-precise product",
    )
    build = subprocess.run(
        [str(binary), "--print-build-contract"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=30,
    )
    check(
        build.returncode == 0,
        "renderer failed to print its build contract: " + build.stderr,
    )
    build_payload = json.loads(build.stdout)
    check(
        build_payload.get("schema") == BUILD_SCHEMA
        and build_payload.get("productPairManifestSHA256")
        == expected_manifest
        and build_payload.get("executableSHA256") == expected_binary
        and build_payload.get("metalLibrarySHA256") == expected_metallib
        and build_payload.get("metalMathMode") == "safe-precise"
        and build_payload.get("sourceAggregateSHA256")
        == payload.get("sourceAggregateSHA256")
        and build_payload.get("sourceFileCount")
        == payload.get("sourceFileCount"),
        "runtime build contract disagrees with the adjacent pair manifest",
    )
    return {
        "binary": str(binary),
        "metallib": str(metallib),
        "manifest": str(manifest),
        **observed,
        "sourceFileCount": payload.get("sourceFileCount"),
        "sourceAggregateSHA256": payload.get("sourceAggregateSHA256"),
        "metalMathMode": payload.get("metalMathMode"),
    }


def render_command(binary: Path, collision: Path, image: Path) -> list[str]:
    return [
        str(binary),
        "--output",
        str(collision),
        "--image-out",
        str(image),
        "--debug",
        "--width",
        str(WIDTH),
        "--height",
        str(HEIGHT),
        "--preset",
        "balanced",
        "--rcp",
        "40",
        "--camX",
        "0",
        "--camY",
        "-35.35533905932738",
        "--camZ",
        "35.35533905932738",
        "--fov",
        "90",
        "--roll",
        "0",
        "--maxSteps",
        "12000",
        "--h",
        "0.01",
        "--metric",
        "schwarzschild",
        "--spin",
        "0",
        "--kerr-substeps",
        "4",
        "--kerr-tol",
        "1e-5",
        "--observer-frame",
        "static",
        "--diskH",
        "0",
        "--disk-mode",
        "thin",
        "--disk-model",
        "flow",
        "--teff-model",
        "nt",
        "--bh-mass",
        "1.98847e31",
        "--mdot-edd",
        "0.1",
        "--eta",
        "0.057190958417936644",
        "--fcol",
        "1",
        "--r-in",
        "0",
        "--disk-orbital-boost",
        "1",
        "--disk-orbital-boost-inner",
        "1",
        "--disk-orbital-boost-outer",
        "1",
        "--disk-radial-drift",
        "0",
        "--disk-radial-drift-inner",
        "0",
        "--disk-radial-drift-outer",
        "0",
        "--disk-turbulence",
        "0",
        "--disk-turbulence-inner",
        "0",
        "--disk-turbulence-outer",
        "0",
        "--disk-plunge-floor",
        "0",
        "--disk-returning-rad",
        "0",
        "--disk-return-bounces",
        "1",
        "--disk-rt-steps",
        "0",
        "--disk-scattering-albedo",
        "0",
        "--disk-precision-texture",
        "0",
        "--disk-precision-clouds",
        "off",
        "--disk-cloud-coverage",
        "0",
        "--disk-cloud-optical-depth",
        "0",
        "--disk-cloud-porosity",
        "0",
        "--disk-cloud-shadow-strength",
        "0",
        "--visible-mode",
        "off",
        "--ray-bundle",
        "off",
        "--motion-blur-samples",
        "1",
        "--taa-samples",
        "1",
        "--trace-hdr-direct",
        "off",
        "--background",
        "off",
        "--presentation-mode",
        "scientific",
        "--look",
        "linear",
        "--realism-profile",
        "physical",
    ]


def runtime_validation(
    product: dict[str, Any],
    out_dir: Path,
    timeout: float,
) -> dict[str, Any]:
    run_dir = out_dir / "runtime-384x256"
    private_directory(run_dir)
    collision = run_dir / "collisions.bin"
    image = run_dir / "preview.png"
    metadata = Path(str(collision) + ".json")
    command = render_command(Path(product["binary"]), collision, image)
    environment = os.environ.copy()
    environment.pop("BH_METALLIB_PATH", None)
    started = time.monotonic()
    completed = subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=timeout,
    )
    log = run_dir / "renderer.log"
    log.write_text(
        completed.stdout + "\n--- stderr ---\n" + completed.stderr,
        encoding="utf-8",
    )
    check(
        completed.returncode == 0,
        f"384x256 production guard failed ({completed.returncode}); see {log}",
    )
    check(
        collision.is_file()
        and collision.stat().st_size == PIXELS * COLLISION.size
        and metadata.is_file()
        and image.is_file(),
        "384x256 production guard did not create exact fresh artifacts",
    )
    raw = collision.read_bytes()
    terminal_counts: dict[str, int] = {}
    hit_count = 0
    invalid_count = 0
    nonpositive_hit_temperature = 0
    target_rows: list[dict[str, Any]] = []
    target_indices = {
        y * WIDTH + x: (x, y) for x, y in PREVIOUSLY_INVALID_PIXELS
    }
    for index, record in enumerate(COLLISION.iter_unpack(raw)):
        hit = int(record[0])
        temperature = float(record[2])
        terminal = int(record[3])
        emit_r_norm = float(record[13])
        terminal_counts[str(terminal)] = terminal_counts.get(str(terminal), 0) + 1
        if terminal not in (1, 2, 3):
            invalid_count += 1
        if hit == 1:
            hit_count += 1
            if not math.isfinite(temperature) or temperature <= 0.0:
                nonpositive_hit_temperature += 1
        if index in target_indices:
            x, y = target_indices[index]
            target_rows.append(
                {
                    "x": x,
                    "y": y,
                    "hit": hit,
                    "terminal": terminal,
                    "temperatureK": temperature,
                    "radiusM": 2.0 * emit_r_norm,
                }
            )
    check(invalid_count == 0, "runtime guard still emitted invalid terminals")
    check(
        nonpositive_hit_temperature == 0,
        "runtime guard retained a disk hit with non-positive T_eff",
    )
    check(
        len(target_rows) == len(PREVIOUSLY_INVALID_PIXELS)
        and all(
            row["hit"] == 1
            and row["terminal"] == 1
            and row["temperatureK"] > 0.0
            and 79.99 < row["radiusM"] < 80.0
            for row in target_rows
        ),
        "one or more previously invalid outer-edge pixels did not become "
        "finite physical disk hits",
    )
    payload = json.loads(metadata.read_text(encoding="utf-8"))
    check(
        payload.get("width") == WIDTH
        and payload.get("height") == HEIGHT
        and payload.get("rayTerminalLedgerComplete") is True
        and payload.get("rayTerminalConsistencyFailures") == 0
        and payload.get("rendererSourceAggregateSHA256")
        == product["sourceAggregateSHA256"]
        and payload.get("metalLibrarySHA256") == product["metallibSHA256"],
        "runtime metadata did not bind a complete terminal ledger to this product",
    )
    return {
        "passed": True,
        "width": WIDTH,
        "height": HEIGHT,
        "elapsedSeconds": time.monotonic() - started,
        "collisionStrideBytes": COLLISION.size,
        "collisionBytes": len(raw),
        "collisionSHA256": sha256(collision),
        "metadataSHA256": sha256(metadata),
        "previewSHA256": sha256(image),
        "rendererLog": str(log),
        "rendererLogSHA256": sha256(log),
        "terminalCounts": terminal_counts,
        "invalidTerminalCount": invalid_count,
        "hitCount": hit_count,
        "nonpositiveHitTemperatureCount": nonpositive_hit_temperature,
        "previouslyInvalidPixels": target_rows,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--formula-only", action="store_true")
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--expected-binary-sha256", default="")
    parser.add_argument("--expected-metallib-sha256", default="")
    parser.add_argument("--expected-pair-manifest-sha256", default="")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("/private/tmp/bh_thin_outer_taper_stability"),
    )
    parser.add_argument("--render-timeout", type=float, default=600.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    shutil.rmtree(args.out_dir, ignore_errors=True)
    private_directory(args.out_dir)
    report_path = args.out_dir / "thin_outer_taper_stability_validation.json"
    checks: dict[str, bool] = {}
    try:
        formula = formula_validation()
        checks["binary32_formula_and_source_contract"] = True
        product: dict[str, Any] | None = None
        runtime: dict[str, Any] | None = None
        if not args.formula_only:
            check(args.binary is not None, "--binary is required")
            for label, value in (
                ("--expected-binary-sha256", args.expected_binary_sha256),
                ("--expected-metallib-sha256", args.expected_metallib_sha256),
                (
                    "--expected-pair-manifest-sha256",
                    args.expected_pair_manifest_sha256,
                ),
            ):
                check(
                    len(value) == 64
                    and all(character in "0123456789abcdef" for character in value),
                    f"{label} must be an explicit lowercase SHA-256",
                )
            product = verify_product(
                args.binary,
                expected_binary=args.expected_binary_sha256,
                expected_metallib=args.expected_metallib_sha256,
                expected_manifest=args.expected_pair_manifest_sha256,
            )
            checks["explicit_product_identity"] = True
            runtime = runtime_validation(
                product,
                args.out_dir,
                args.render_timeout,
            )
            checks["production_384x256_outer_edge_guard"] = True
        report = {
            "schema": "blackhole-thin-outer-taper-stability-validation-v1",
            "status": "PASS" if runtime is not None else "PASS-FORMULA-ONLY",
            "scientificPromotionGranted": False,
            "scope": (
                "algebraically identical binary32-stable NT outer taper and "
                "384x256 Schwarzschild finite-observer production guard"
            ),
            "checks": checks,
            "formula": formula,
            "product": product,
            "runtime": runtime,
        }
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    except (
        ValidationError,
        OSError,
        subprocess.SubprocessError,
        json.JSONDecodeError,
    ) as error:
        report = {
            "schema": "blackhole-thin-outer-taper-stability-validation-v1",
            "status": "FAIL",
            "scientificPromotionGranted": False,
            "checks": checks,
            "error": str(error),
        }
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report, indent=2, sort_keys=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
