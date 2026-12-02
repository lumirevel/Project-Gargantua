#!/usr/bin/env python3
"""Validate the narrow OBS-SLOWLIGHT-TIME-1 production contract.

The admitted claim is intentionally small: a primary-ray, FC0 analytic thin
surface may evaluate a spatially uniform validation source clock at the signed
null-geodesic emission time.  This script does not promote volumetric,
returning-radiation, atlas, GRMHD, or general time-dependent source transport.
"""

from __future__ import annotations

import argparse
import array
import hashlib
import json
import math
import os
import platform
import shutil
import stat
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_PATH = Path(__file__).resolve()
PAIR_INPUTS = ROOT / "scripts/renderer_product_pair_inputs.xcfilelist"
DEFAULT_OUT = Path("/private/tmp/bh_observer_slow_light_time")
DEFAULT_DERIVED = Path("/private/tmp/BlackholeDD_slowlight_impl")
RECORD = struct.Struct("<8f4I")
RECORD_STRIDE = 48
FAST_LIGHT_FLAG = 1 << 1
SLOW_LIGHT_FLAG = 1 << 7
PERIODIC_FIXTURE_FLAG = 1 << 8
SLOW_LIGHT_READBACK_FLAG = 1 << 9
TERMINAL_NAMES = (
    "unset",
    "diskHit",
    "horizonCapture",
    "outerEscape",
    "invalidState",
    "stepLimit",
    "adaptiveRejectLimit",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--derived-data", type=Path, default=DEFAULT_DERIVED)
    parser.add_argument("--binary", type=Path, default=None)
    parser.add_argument(
        "--build",
        action="store_true",
        help="Build Release before validation (the default consumes --binary).",
    )
    return parser.parse_args()


def run(
    command: list[str],
    *,
    log: Path,
    expect_success: bool,
    timeout: float = 300.0,
) -> tuple[subprocess.CompletedProcess[str], float]:
    print("+", " ".join(command), flush=True)
    start = time.perf_counter()
    completed = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
        check=False,
    )
    elapsed = time.perf_counter() - start
    log.write_text(completed.stdout, encoding="utf-8")
    if expect_success and completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}); see {log}\n"
            f"{completed.stdout[-3000:]}"
        )
    if not expect_success and completed.returncode == 0:
        raise RuntimeError(f"command unexpectedly succeeded; see {log}")
    return completed, elapsed


def build_or_locate_binary(args: argparse.Namespace) -> Path:
    binary = args.binary or args.derived_data / "Build/Products/Release/Blackhole"
    if args.build:
        run(
            [
                "xcodebuild",
                "-project",
                "Blackhole.xcodeproj",
                "-scheme",
                "Blackhole",
                "-configuration",
                "Release",
                "-derivedDataPath",
                str(args.derived_data),
                "CODE_SIGNING_ALLOWED=NO",
                "build",
            ],
            log=args.out_dir / "build.log",
            expect_success=True,
            timeout=900.0,
        )
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise FileNotFoundError(f"Release renderer missing: {binary}")
    run(
        [str(binary), "--validate-packed-abi"],
        log=args.out_dir / "abi.log",
        expect_success=True,
    )
    return binary


def base_command(
    binary: Path,
    *,
    image: Path,
    raw: Path,
    timing: str,
    teff_model: str = "nt",
    schedule: Path | None = None,
    ray_readback: Path | None = None,
    fixture: bool = False,
    max_steps: int = 3200,
) -> list[str]:
    command = [
        str(binary),
        "--width",
        "16",
        "--height",
        "10",
        "--metric",
        "schwarzschild",
        "--spin",
        "0",
        "--camX",
        "12",
        "--camY",
        "0",
        "--camZ",
        "0",
        "--fov",
        "45",
        "--roll",
        "0",
        "--observer-worldline",
        "circular-prograde",
        "--observer-start-proper-seconds",
        "0.02",
        "--observer-shutter",
        "global",
        "--observer-shutter-proper-seconds",
        "0.01",
        "--observer-shutter-samples",
        "1",
        "--observer-transport-step-m",
        "0.05",
        "--observer-source-timing",
        timing,
        "--observer-worldline-radiance-out",
        str(raw),
        "--presentation-mode",
        "scientific",
        "--look",
        "linear",
        "--realism-profile",
        "physical",
        "--background",
        "off",
        "--disk-mode",
        "thin",
        "--teff-model",
        teff_model,
        "--output",
        str(image),
        "--maxSteps",
        str(max_steps),
        "--h",
        "0.04",
        "--kerr-tol",
        "1e-5",
    ]
    if schedule is not None:
        command += ["--observer-worldline-readback", str(schedule)]
    if ray_readback is not None:
        command += ["--observer-slow-light-readback", str(ray_readback)]
    if fixture:
        command += ["--observer-slow-light-periodic-fixture"]
    return command


def replace_option(command: list[str], option: str, value: str) -> None:
    index = command.index(option)
    command[index + 1] = value


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def meta_path(image: Path) -> Path:
    return Path(str(image.with_suffix("")) + ".collisions.bin.json")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def renderer_source_aggregate() -> tuple[int, str]:
    entries = PAIR_INPUTS.read_text(encoding="utf-8").splitlines()
    prefix = "$(SRCROOT)/"
    if (
        not entries
        or entries != sorted(entries)
        or len(entries) != len(set(entries))
        or any(not entry.startswith(prefix) for entry in entries)
    ):
        raise RuntimeError("renderer product-pair input ledger is invalid")
    expected_relative = {
        "Blackhole.xcodeproj/project.pbxproj",
        "scripts/renderer_product_pair_inputs.xcfilelist",
        "scripts/write_renderer_product_pair_manifest.sh",
    }
    expected_relative.update(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "Blackhole").rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".swift", ".metal", ".metalh"}
    )
    ledger_relative = [entry[len(prefix):] for entry in entries]
    if ledger_relative != sorted(expected_relative):
        missing = sorted(expected_relative - set(ledger_relative))
        extra = sorted(set(ledger_relative) - expected_relative)
        raise RuntimeError(
            "renderer product-pair ledger does not enumerate the exact "
            f"Swift/Metal source set; missing={missing}, extra={extra}"
        )
    aggregate = hashlib.sha256()
    for relative in ledger_relative:
        path = ROOT / relative
        if not path.is_file() or path.is_symlink():
            raise RuntimeError(f"renderer source input is unsafe: {path}")
        digest = sha256(path)
        size = path.stat().st_size
        aggregate.update(relative.encode("utf-8"))
        aggregate.update(b"\0")
        aggregate.update(digest.encode("ascii"))
        aggregate.update(b"\0")
        aggregate.update(str(size).encode("ascii"))
        aggregate.update(b"\n")
    return len(entries), aggregate.hexdigest()


def volume_is_case_sensitive(directory: Path) -> bool:
    """Probe the evidence volume without relying on Python's lexical normcase."""

    upper = directory / "BH_SLOW_LIGHT_CASE_PROBE"
    lower = directory / "bh_slow_light_case_probe"
    upper.write_bytes(b"case-probe")
    try:
        return not lower.exists()
    finally:
        upper.unlink(missing_ok=True)


def load_float4(path: Path, count: int = 160) -> list[tuple[float, ...]]:
    payload = path.read_bytes()
    if len(payload) != count * 16:
        raise ValueError(
            f"{path}: got {len(payload)} bytes, expected {count * 16}"
        )
    values = array.array("f")
    values.frombytes(payload)
    if sys.byteorder != "little":
        values.byteswap()
    pixels = [
        tuple(values[offset : offset + 4])
        for offset in range(0, len(values), 4)
    ]
    if not all(math.isfinite(lane) for pixel in pixels for lane in pixel):
        raise ValueError(f"{path}: non-finite radiance")
    return pixels


def complete_ledger(meta: dict[str, Any]) -> bool:
    ledger = meta.get("observerWorldlineTerminalCounts", {})
    accepted = sum(
        int(ledger.get(name, 0))
        for name in ("diskHit", "horizonCapture", "outerEscape")
    )
    return (
        meta.get("observerWorldlineTerminalLedgerComplete") is True
        and accepted == 160
        and all(
            int(ledger.get(name, -1)) == 0
            for name in (
                "unset",
                "invalidState",
                "stepLimit",
                "adaptiveRejectLimit",
            )
        )
    )


def parse_records(
    path: Path,
    sidecar_path: Path,
    *,
    fixture: bool,
    expected_t_obs: float,
) -> tuple[list[tuple[Any, ...]], dict[str, Any], dict[str, float | int]]:
    payload = path.read_bytes()
    if len(payload) != 160 * RECORD_STRIDE:
        raise ValueError(
            f"{path}: got {len(payload)} bytes, expected {160 * RECORD_STRIDE}"
        )
    records = list(RECORD.iter_unpack(payload))
    sidecar = load_json(sidecar_path)
    if sidecar.get("schema") != "observerSlowLightRayReadbackV1":
        raise ValueError("unexpected slow-light readback schema")
    if int(sidecar.get("version", -1)) != 1:
        raise ValueError("unexpected slow-light readback version")
    if int(sidecar.get("recordStrideBytes", -1)) != RECORD_STRIDE:
        raise ValueError("unexpected slow-light readback stride")
    if sidecar.get("byteOrder") != "little-endian":
        raise ValueError("unexpected slow-light readback byte order")
    if sidecar.get("binarySHA256") != hashlib.sha256(payload).hexdigest():
        raise ValueError("slow-light sidecar hash does not bind the raw file")
    if sidecar.get("coordinateTimeUnit") != "M":
        raise ValueError("slow-light readback lost its coordinate-time unit")
    if sidecar.get("scientificPromotion") is not False:
        raise ValueError("narrow validation readback was scientifically promoted")
    if sidecar.get("periodicFixtureHeatingAllowed") is not False:
        raise ValueError("validation clock was mislabeled as a heating source")

    disk_hits = 0
    negative_delays = 0
    maximum_closure = 0.0
    maximum_gain_error = 0.0
    minimum_gain = math.inf
    maximum_gain = -math.inf
    for index, record in enumerate(records):
        timing = record[0:4]
        hit = record[4:8]
        pixel_x, pixel_y, sample_index, terminal = record[8:12]
        if (
            pixel_x != index % 16
            or pixel_y != index // 16
            or sample_index != 0
        ):
            raise ValueError(f"record {index}: row-major/sample index mismatch")
        if terminal not in (1, 2, 3):
            raise ValueError(f"record {index}: non-accepted terminal {terminal}")
        t_obs, delta_t, t_emit, gain = timing
        scale = max(abs(t_obs), abs(expected_t_obs), 1.0)
        if not math.isfinite(t_obs) or abs(t_obs - expected_t_obs) > 3e-5 * scale:
            raise ValueError(f"record {index}: t_obs schedule mismatch")
        if terminal == 1:
            disk_hits += 1
            if not all(math.isfinite(value) for value in timing + hit):
                raise ValueError(f"record {index}: non-finite disk event")
            if delta_t < 0.0:
                negative_delays += 1
            closure = abs(t_obs + delta_t - t_emit)
            closure_scale = max(abs(t_obs), abs(delta_t), abs(t_emit), 1.0)
            if closure > 4e-5 * closure_scale:
                raise ValueError(f"record {index}: emission-time closure failure")
            maximum_closure = max(maximum_closure, closure)
            expected_gain = (
                1.0
                - 0.5
                * 0.08
                * (1.0 - math.cos(2.0 * math.pi * t_emit / 32.0))
                if fixture
                else 1.0
            )
            gain_error = abs(gain - expected_gain)
            if gain_error > 3e-6 or gain < 0.92 - 2e-6 or gain > 1.0 + 2e-6:
                raise ValueError(f"record {index}: periodic gain mismatch")
            maximum_gain_error = max(maximum_gain_error, gain_error)
            minimum_gain = min(minimum_gain, gain)
            maximum_gain = max(maximum_gain, gain)
            radius_m, theta, phi, g_factor = hit
            if (
                radius_m <= 0.0
                or abs(theta - 0.5 * math.pi) > 2e-6
                or not math.isfinite(phi)
                or g_factor <= 0.0
            ):
                raise ValueError(f"record {index}: invalid BL hit/g payload")
        elif (
            delta_t != 0.0
            or t_emit != 0.0
            or gain != 1.0
            or hit != (0.0, 0.0, 0.0, 0.0)
        ):
            raise ValueError(f"record {index}: non-source lanes are not gated")
    if disk_hits <= 0 or negative_delays != disk_hits:
        raise ValueError("signed backward-ray delays are not strictly past-directed")
    return records, sidecar, {
        "recordCount": len(records),
        "diskHitCount": disk_hits,
        "negativeDelayCount": negative_delays,
        "maximumTimingClosureAbsM": maximum_closure,
        "maximumFixtureGainAbsError": maximum_gain_error,
        "minimumFixtureGain": minimum_gain,
        "maximumFixtureGain": maximum_gain,
    }


def timing_flags(schedule: dict[str, Any]) -> dict[str, bool | int]:
    flags = int(schedule["header"][2])
    fast = bool(flags & FAST_LIGHT_FLAG)
    slow = bool(flags & SLOW_LIGHT_FLAG)
    return {
        "raw": flags,
        "fast": fast,
        "slow": slow,
        "exactlyOneFastOrSlow": fast != slow,
        "fixture": bool(flags & PERIODIC_FIXTURE_FLAG),
        "readback": bool(flags & SLOW_LIGHT_READBACK_FLAG),
    }


def static_source_contract() -> dict[str, bool]:
    metal = (ROOT / "Blackhole/Metal/Compose/kernels.metalh").read_text(
        encoding="utf-8"
    )
    swift = (ROOT / "Blackhole/Sources/Params/ParamsBuilder.swift").read_text(
        encoding="utf-8"
    )
    worldline_swift = (
        ROOT
        / "Blackhole/Sources/Params/ParamsBuilderObserverWorldline.swift"
    ).read_text(encoding="utf-8")
    execution_swift = (
        ROOT / "Blackhole/Sources/Render/Core/RenderExecution.swift"
    ).read_text(encoding="utf-8")
    outputs_swift = (
        ROOT / "Blackhole/Sources/Render/Core/RenderOutputs.swift"
    ).read_text(encoding="utf-8")
    renderer_swift = (
        ROOT / "Blackhole/Sources/Render/Support/Renderer.swift"
    ).read_text(encoding="utf-8")
    start = metal.index("static inline bool observer_slow_light_emission_time_m(")
    end = metal.index(
        "static inline float observer_slow_light_periodic_fixture_gain", start
    )
    emission_body = metal[start:end]
    fixture_start = end
    fixture_end = metal.index(
        "static inline float3 observer_worldline_event_cartesian_m", fixture_start
    )
    fixture_body = metal[fixture_start:fixture_end]
    return {
        "signed_collision_time_divided_by_one_M":
            "deltaTRayM = rec.ct / massLength;" in emission_body
            and "float massLength = 0.5 * P.rs;" in emission_body,
        "emission_time_is_observation_plus_signed_delay":
            "tEmitM = O.eventBL.x + deltaTRayM;" in emission_body,
        "emission_helper_rejects_every_nonpast_delay":
            "deltaTRayM < 0.0" in emission_body,
        "no_absolute_value_in_executable_emission_helper":
            "abs(" not in emission_body,
        "fixture_accepts_only_emission_time":
            "periodic_fixture_gain(float tEmitM)" in fixture_body,
        "fixture_equation_is_frozen":
            "return 1.0 - 0.5 * ObserverSlowLightPeriodicFixtureEpsilon"
            in fixture_body
            and "(1.0 - cos(phase))" in fixture_body,
        "fixture_has_no_spatial_or_observer_argument":
            all(
                token not in fixture_body
                for token in (
                    "emit_r",
                    "emit_phi",
                    "theta",
                    "camera",
                    "ObserverState",
                    "CollisionInfo",
                )
            ),
        "slow_light_rejects_returning_radiation":
            "slow-light rejects returning radiation" in swift
            and "diskReturningRadArg != 0.0" in swift,
        "slow_light_rejects_disk_atlas":
            "disk atlases are outside OBS-SLOWLIGHT-TIME-1" in swift,
        "slow_light_requires_nt_temperature_model":
            "slow-light requires --teff-model nt" in swift,
        "diagnostic_artifact_paths_are_preflighted":
            "diagnostic output paths must be distinct" in worldline_swift
            and "diagnostic output paths must be distinct from renderer output paths"
            in swift
            and "volumeSupportsCaseSensitiveNamesKey" in worldline_swift
            and "containsParentTraversal" in worldline_swift,
        "active_renderer_artifacts_are_pairwise_distinct":
            "all active renderer artifacts must be distinct" in swift
            and "systemFileNumber" in swift
            and "must not be hard links" in swift
            and "symbolic links and special files are rejected" in swift,
        "existing_directory_cleanup_is_forbidden":
            "type == .typeRegular || type == .typeSymbolicLink"
            in execution_swift
            and "Preflight every entry before deleting any one of them"
            in execution_swift
            and "unlinkObserverArtifactFile" in execution_swift
            and "FileManager.default.removeItem(at: url)"
            not in execution_swift,
        "image_temporary_is_unique_and_nonrecursive":
            "UUID().uuidString" in outputs_swift
            and "Darwin.unlink" in outputs_swift
            and 'path + ".tmp.ppm"' not in outputs_swift
            and "removeItem(atPath: tmpPPM)" not in outputs_swift,
        "post_publication_metadata_failure_removes_pass_pair":
            "try? invalidateObserverSlowLightReadbackArtifacts" in execution_swift
            and "slowLightScheduleBackup" in execution_swift,
        "stale_pair_is_invalidated_before_render_setup":
            0
            <= renderer_swift.find(
                "invalidateObserverSlowLightReadbackArtifacts"
            )
            < renderer_swift.find("RenderSetup.prepare"),
        "readback_requires_hits_and_all_delays_past":
            "diskHitCount > 0" in execution_swift
            and "negativeDelayCount == diskHitCount" in execution_swift,
    }


def main() -> int:
    validator_sha256 = sha256(VALIDATOR_PATH)
    args = parse_args()
    if args.out_dir.exists():
        shutil.rmtree(args.out_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    binary = build_or_locate_binary(args)
    build_contract_run, _ = run(
        [str(binary), "--print-build-contract"],
        log=args.out_dir / "build_contract.log",
        expect_success=True,
    )
    build_contract = json.loads(
        next(
            line for line in reversed(build_contract_run.stdout.splitlines())
            if line.strip()
        )
    )
    source_file_count, source_aggregate_sha256 = (
        renderer_source_aggregate()
    )

    run_times: dict[str, float] = {}

    def render(
        label: str,
        *,
        timing: str,
        readback: bool = False,
        fixture: bool = False,
    ) -> dict[str, Any]:
        image = args.out_dir / f"{label}.png"
        raw = args.out_dir / f"{label}.linear-f32x4"
        schedule = args.out_dir / f"{label}.schedule.json"
        events = args.out_dir / f"{label}.events.bin" if readback else None
        _, elapsed = run(
            base_command(
                binary,
                image=image,
                raw=raw,
                timing=timing,
                schedule=schedule,
                ray_readback=events,
                fixture=fixture,
            ),
            log=args.out_dir / f"{label}.log",
            expect_success=True,
        )
        run_times[label] = elapsed
        return {
            "image": image,
            "raw": raw,
            "schedulePath": schedule,
            "schedule": load_json(schedule),
            "meta": load_json(meta_path(image)),
            "events": events,
        }

    fast = render("fast_static", timing="fast-light")
    slow = render("slow_static", timing="slow-light")
    slow_readback = render(
        "slow_static_readback", timing="slow-light", readback=True
    )
    fixture = render(
        "slow_periodic_fixture",
        timing="slow-light",
        readback=True,
        fixture=True,
    )

    slow_schedule_t_obs = float(
        slow_readback["schedule"]["events"][0]["eventBL"][0]
    )
    static_records, static_sidecar, static_metrics = parse_records(
        slow_readback["events"],
        Path(str(slow_readback["events"]) + ".json"),
        fixture=False,
        expected_t_obs=slow_schedule_t_obs,
    )
    fixture_t_obs = float(fixture["schedule"]["events"][0]["eventBL"][0])
    fixture_records, fixture_sidecar, fixture_metrics = parse_records(
        fixture["events"],
        Path(str(fixture["events"]) + ".json"),
        fixture=True,
        expected_t_obs=fixture_t_obs,
    )

    baseline_pixels = load_float4(slow["raw"])
    fixture_pixels = load_float4(fixture["raw"])
    maximum_radiance_gain_error = 0.0
    attenuated_disk_lanes = 0
    non_source_byte_mismatches = 0
    for index, (record, baseline, varied) in enumerate(
        zip(fixture_records, baseline_pixels, fixture_pixels)
    ):
        terminal = int(record[11])
        gain = float(record[3])
        if terminal == 1:
            if baseline[3] != varied[3]:
                raise ValueError(f"pixel {index}: fixture changed the hit sentinel")
            for lane in range(3):
                expected = baseline[lane] * gain
                error = abs(varied[lane] - expected)
                scale = max(abs(expected), abs(varied[lane]), 1.0)
                maximum_radiance_gain_error = max(
                    maximum_radiance_gain_error, error / scale
                )
                if error > 2e-6 * scale:
                    raise ValueError(
                        f"pixel {index}/{lane}: radiance is not source*gain"
                    )
                if varied[lane] < baseline[lane]:
                    attenuated_disk_lanes += 1
        elif struct.pack("<4f", *baseline) != struct.pack("<4f", *varied):
            non_source_byte_mismatches += 1

    # Admission must fail before an unsupported source can render.
    fast_fixture, _ = run(
        base_command(
            binary,
            image=args.out_dir / "reject_fast_fixture.png",
            raw=args.out_dir / "reject_fast_fixture.raw",
            timing="fast-light",
            fixture=True,
        ),
        log=args.out_dir / "reject_fast_fixture.log",
        expect_success=False,
    )
    fast_readback, _ = run(
        base_command(
            binary,
            image=args.out_dir / "reject_fast_readback.png",
            raw=args.out_dir / "reject_fast_readback.raw",
            timing="fast-light",
            ray_readback=args.out_dir / "reject_fast_readback.events.bin",
        ),
        log=args.out_dir / "reject_fast_readback.log",
        expect_success=False,
    )
    returning, _ = run(
        base_command(
            binary,
            image=args.out_dir / "reject_returning.png",
            raw=args.out_dir / "reject_returning.raw",
            timing="slow-light",
        )
        + ["--disk-returning-rad", "0.1"],
        log=args.out_dir / "reject_returning.log",
        expect_success=False,
    )
    returning_boundary, _ = run(
        base_command(
            binary,
            image=args.out_dir / "reject_returning_boundary.png",
            raw=args.out_dir / "reject_returning_boundary.raw",
            timing="slow-light",
        )
        + ["--disk-returning-rad", "5e-9"],
        log=args.out_dir / "reject_returning_boundary.log",
        expect_success=False,
    )
    rejected_teff_runs: dict[str, subprocess.CompletedProcess[str]] = {}
    for teff_model in ("parametric", "thin-disk", "slim", "grmhd-hybrid"):
        rejected, _ = run(
            base_command(
                binary,
                image=args.out_dir / f"reject_teff_{teff_model}.png",
                raw=args.out_dir / f"reject_teff_{teff_model}.raw",
                timing="slow-light",
                teff_model=teff_model,
            ),
            log=args.out_dir / f"reject_teff_{teff_model}.log",
            expect_success=False,
        )
        rejected_teff_runs[teff_model] = rejected

    # Schedule JSON, radiance, timing raw, and timing sidecar are separate
    # publication phases. Aliases must fail before any one of them is written.
    duplicate_raw = args.out_dir / "reject_duplicate_raw.artifact"
    duplicate_raw_run, _ = run(
        base_command(
            binary,
            image=args.out_dir / "reject_duplicate_raw.png",
            raw=args.out_dir / "reject_duplicate_raw.radiance",
            timing="slow-light",
            schedule=duplicate_raw,
            ray_readback=duplicate_raw,
        ),
        log=args.out_dir / "reject_duplicate_raw.log",
        expect_success=False,
    )
    duplicate_sidecar_raw = (
        args.out_dir / "reject_duplicate_sidecar.events.bin"
    )
    duplicate_sidecar = Path(str(duplicate_sidecar_raw) + ".json")
    duplicate_sidecar_run, _ = run(
        base_command(
            binary,
            image=args.out_dir / "reject_duplicate_sidecar.png",
            raw=args.out_dir / "reject_duplicate_sidecar.radiance",
            timing="slow-light",
            schedule=duplicate_sidecar,
            ray_readback=duplicate_sidecar_raw,
        ),
        log=args.out_dir / "reject_duplicate_sidecar.log",
        expect_success=False,
    )

    # The timing raw artifact must never alias the primary PNG. This was an
    # adversarially reproduced corruption mode: a nominally successful render
    # replaced the image with binary timing records.
    duplicate_image = args.out_dir / "reject_duplicate_image.png"
    duplicate_image_sidecar = Path(str(duplicate_image) + ".json")
    duplicate_image_run, _ = run(
        base_command(
            binary,
            image=duplicate_image,
            raw=args.out_dir / "reject_duplicate_image.radiance",
            timing="slow-light",
            schedule=args.out_dir / "reject_duplicate_image.schedule.json",
            ray_readback=duplicate_image,
        ),
        log=args.out_dir / "reject_duplicate_image.log",
        expect_success=False,
    )

    # Active renderer products must also be mutually distinct. With an
    # explicit image path, --output remains the collision/meta base; choosing
    # output+".json" as the image would otherwise let final metadata replace
    # an already written image.
    main_alias_output = args.out_dir / "reject_main_alias.png"
    main_alias_image = Path(str(main_alias_output) + ".json")
    main_alias_run, _ = run(
        base_command(
            binary,
            image=main_alias_output,
            raw=args.out_dir / "reject_main_alias.radiance",
            timing="slow-light",
        )
        + ["--image-out", str(main_alias_image)],
        log=args.out_dir / "reject_main_alias.log",
        expect_success=False,
    )

    # Distinct path strings can still name the same regular file through hard
    # links. The image and renderer metadata writers must never share an inode.
    hardlink_output = args.out_dir / "reject_hardlink_output.bin"
    hardlink_metadata = Path(str(hardlink_output) + ".json")
    hardlink_image = args.out_dir / "reject_hardlink_image.png"
    hardlink_image.write_bytes(b"hardlink-sentinel")
    os.link(hardlink_image, hardlink_metadata)
    hardlink_run, _ = run(
        base_command(
            binary,
            image=hardlink_output,
            raw=args.out_dir / "reject_hardlink.radiance",
            timing="slow-light",
        )
        + ["--image-out", str(hardlink_image)],
        log=args.out_dir / "reject_hardlink.log",
        expect_success=False,
    )

    # Foundation's lexical standardization is not a POSIX-safe interpretation
    # of symlink/.. paths. The admitted validation path rejects parent
    # traversal rather than guessing an identity.
    traversal_raw = (
        args.out_dir / "unused_parent" / ".." / "reject_traversal.events.bin"
    )
    traversal_run, _ = run(
        base_command(
            binary,
            image=args.out_dir / "reject_traversal.png",
            raw=args.out_dir / "reject_traversal.radiance",
            timing="slow-light",
            ray_readback=traversal_raw,
        ),
        log=args.out_dir / "reject_traversal.log",
        expect_success=False,
    )

    case_sensitive_volume = volume_is_case_sensitive(args.out_dir)
    case_alias_run: subprocess.CompletedProcess[str] | None = None
    case_alias_image = args.out_dir / "Reject_Case_Alias.PNG"
    case_alias_raw = args.out_dir / "reject_case_alias.png"
    if not case_sensitive_volume:
        case_alias_run, _ = run(
            base_command(
                binary,
                image=case_alias_image,
                raw=args.out_dir / "reject_case_alias.radiance",
                timing="slow-light",
                ray_readback=case_alias_raw,
            ),
            log=args.out_dir / "reject_case_alias.log",
            expect_success=False,
        )

    unicode_alias_image = args.out_dir / "Reject_Caf\u00e9.png"
    unicode_alias_raw = args.out_dir / "Reject_Cafe\u0301.png"
    unicode_alias_run, _ = run(
        base_command(
            binary,
            image=unicode_alias_image,
            raw=args.out_dir / "reject_unicode_alias.radiance",
            timing="slow-light",
            ray_readback=unicode_alias_raw,
        ),
        log=args.out_dir / "reject_unicode_alias.log",
        expect_success=False,
    )

    # A stale-artifact cleanup may unlink files, never recursively remove a
    # directory or another special filesystem object.
    directory_readback = args.out_dir / "reject_directory_readback"
    directory_readback.mkdir()
    directory_marker = directory_readback / "must-survive.txt"
    directory_marker.write_text("preserve", encoding="utf-8")
    directory_run, _ = run(
        base_command(
            binary,
            image=args.out_dir / "reject_directory_readback.png",
            raw=args.out_dir / "reject_directory_readback.radiance",
            timing="slow-light",
            ray_readback=directory_readback,
        ),
        log=args.out_dir / "reject_directory_readback.log",
        expect_success=False,
    )

    fifo_target = args.out_dir / "reject_fifo_target"
    fifo_link = args.out_dir / "reject_fifo_link"
    os.mkfifo(fifo_target)
    fifo_link.symlink_to(fifo_target)
    fifo_run, _ = run(
        base_command(
            binary,
            image=args.out_dir / "reject_fifo.png",
            raw=args.out_dir / "reject_fifo.radiance",
            timing="slow-light",
            ray_readback=fifo_link,
        ),
        log=args.out_dir / "reject_fifo.log",
        expect_success=False,
    )

    # Force a failure after timing publication: an ordinary read-only file can
    # still be atomically replaced by rename when its parent is writable, so
    # use the macOS user-immutable flag on an otherwise regular metadata
    # target. The render must fail and the fresh raw/PASS timing pair must be
    # removed in the metadata catch path.
    post_failure_output = args.out_dir / "reject_post_publication.png"
    post_failure_metadata = (
        args.out_dir / "reject_post_publication.collisions.bin.json"
    )
    post_failure_metadata.write_text("immutable", encoding="utf-8")
    os.chflags(post_failure_metadata, stat.UF_IMMUTABLE)
    post_failure_raw = args.out_dir / "reject_post_publication.events.bin"
    post_failure_sidecar = Path(str(post_failure_raw) + ".json")
    try:
        post_failure_run, _ = run(
            base_command(
                binary,
                image=post_failure_output,
                raw=args.out_dir / "reject_post_publication.radiance",
                timing="slow-light",
                schedule=args.out_dir / "reject_post_publication.schedule.json",
                ray_readback=post_failure_raw,
            ),
            log=args.out_dir / "reject_post_publication.log",
            expect_success=False,
        )
    finally:
        os.chflags(post_failure_metadata, 0)
    post_failure_schedule = load_json(
        args.out_dir / "reject_post_publication.schedule.json"
    )

    # A valid physical terminal ledger with no source event must not publish a
    # PASS timing artifact. This narrow sightline captures every ray before it
    # reaches the finite disk support.
    no_hit_raw = args.out_dir / "reject_no_hit.events.bin"
    no_hit_sidecar = Path(str(no_hit_raw) + ".json")
    no_hit_command = base_command(
        binary,
        image=args.out_dir / "reject_no_hit.png",
        raw=args.out_dir / "reject_no_hit.radiance",
        timing="slow-light",
        schedule=args.out_dir / "reject_no_hit.schedule.json",
        ray_readback=no_hit_raw,
    )
    for option, value in (
        ("--width", "4"),
        ("--height", "4"),
        ("--camX", "0.1"),
        ("--camY", "0"),
        ("--camZ", "12"),
        ("--fov", "1"),
        ("--observer-worldline", "static"),
        ("--observer-start-proper-seconds", "0.02"),
        ("--observer-shutter-proper-seconds", "0"),
    ):
        replace_option(no_hit_command, option, value)
    no_hit_run, _ = run(
        no_hit_command,
        log=args.out_dir / "reject_no_hit.log",
        expect_success=False,
    )

    # A failed trace must invalidate an earlier raw/sidecar pair.
    stale_raw = args.out_dir / "stale_failure.events.bin"
    stale_sidecar = Path(str(stale_raw) + ".json")
    stale_raw.write_bytes(b"stale raw timing artifact")
    stale_sidecar.write_text('{"status":"STALE"}', encoding="utf-8")
    stale_failure, _ = run(
        base_command(
            binary,
            image=args.out_dir / "stale_failure.png",
            raw=args.out_dir / "stale_failure.raw",
            timing="slow-light",
            ray_readback=stale_raw,
            max_steps=1,
        ),
        log=args.out_dir / "stale_failure.log",
        expect_success=False,
    )

    # Stale evidence must be removed before RenderSetup or the schedule writer
    # can fail. A read-only parent makes the schedule publication fail after
    # config admission but before RenderExecution.execute.
    pre_setup_raw = args.out_dir / "stale_pre_setup.events.bin"
    pre_setup_sidecar = Path(str(pre_setup_raw) + ".json")
    pre_setup_raw.write_bytes(b"stale pre-setup raw")
    pre_setup_sidecar.write_text('{"status":"STALE"}', encoding="utf-8")
    pre_setup_blocked = args.out_dir / "stale_pre_setup_blocked"
    pre_setup_blocked.mkdir()
    pre_setup_blocked.chmod(0o555)
    pre_setup_failure, _ = run(
        base_command(
            binary,
            image=args.out_dir / "stale_pre_setup.png",
            raw=args.out_dir / "stale_pre_setup.radiance",
            timing="slow-light",
            schedule=pre_setup_blocked / "schedule.json",
            ray_readback=pre_setup_raw,
        ),
        log=args.out_dir / "stale_pre_setup.log",
        expect_success=False,
    )
    pre_setup_blocked.chmod(0o755)

    flags = {
        "fast": timing_flags(fast["schedule"]),
        "slow": timing_flags(slow["schedule"]),
        "slowReadback": timing_flags(slow_readback["schedule"]),
        "fixture": timing_flags(fixture["schedule"]),
    }
    static_checks = static_source_contract()
    source_file_count_after, source_aggregate_sha256_after = (
        renderer_source_aggregate()
    )
    validator_sha256_after = sha256(VALIDATOR_PATH)
    ledgers = {
        label: result["meta"].get("observerWorldlineTerminalCounts", {})
        for label, result in (
            ("fast", fast),
            ("slow", slow),
            ("slowReadback", slow_readback),
            ("fixture", fixture),
        )
    }
    checks = {
        "runtime_product_is_bound_to_current_renderer_sources":
            build_contract.get("schema")
            == "blackhole-renderer-build-contract-v3"
            and build_contract.get("metalMathMode") == "safe-precise"
            and build_contract.get("sourceFileCount") == source_file_count
            and build_contract.get("sourceAggregateSHA256")
            == source_aggregate_sha256
            and source_file_count_after == source_file_count
            and source_aggregate_sha256_after
            == source_aggregate_sha256,
        "validator_is_immutable_during_runtime_tests":
            validator_sha256_after == validator_sha256,
        "packed_abi_48_byte_record_and_16_byte_alignment_passed":
            "PackedParams ABI validation passed"
            in (args.out_dir / "abi.log").read_text(encoding="utf-8"),
        "all_terminal_ledgers_are_complete":
            all(
                complete_ledger(result["meta"])
                for result in (fast, slow, slow_readback, fixture)
            ),
        "terminal_ledgers_are_identical": len(
            {json.dumps(value, sort_keys=True) for value in ledgers.values()}
        )
        == 1,
        "stationary_fast_and_slow_radiance_are_byte_identical":
            fast["raw"].read_bytes() == slow["raw"].read_bytes(),
        "stationary_fast_and_slow_images_are_byte_identical":
            fast["image"].read_bytes() == slow["image"].read_bytes(),
        "readback_on_off_radiance_is_byte_identical":
            slow["raw"].read_bytes() == slow_readback["raw"].read_bytes(),
        "readback_on_off_image_is_byte_identical":
            slow["image"].read_bytes() == slow_readback["image"].read_bytes(),
        "stationary_source_is_frozen_in_fast_and_slow_modes":
            all(
                result["meta"].get("observerSourceFrozenAcrossShutter") is True
                for result in (fast, slow, slow_readback)
            ),
        "fixture_is_the_only_exercised_dynamic_source":
            fixture["meta"].get("observerSourceFrozenAcrossShutter") is False
            and fixture["meta"].get(
                "observerDynamicSourceSlowLightExercised"
            )
            is True
            and all(
                result["meta"].get(
                    "observerDynamicSourceSlowLightExercised"
                )
                is False
                for result in (fast, slow, slow_readback)
            ),
        "exactly_one_fast_or_slow_flag_in_every_schedule":
            all(bool(value["exactlyOneFastOrSlow"]) for value in flags.values()),
        "timing_feature_flags_match_each_run":
            flags["fast"]["fast"]
            and not flags["fast"]["slow"]
            and flags["slow"]["slow"]
            and not flags["slow"]["fast"]
            and not flags["slow"]["readback"]
            and flags["slowReadback"]["slow"]
            and flags["slowReadback"]["readback"]
            and not flags["slowReadback"]["fixture"]
            and flags["fixture"]["slow"]
            and flags["fixture"]["readback"]
            and flags["fixture"]["fixture"],
        "readback_schema_is_hash_bound_and_48_bytes":
            static_sidecar.get("recordStrideBytes") == RECORD_STRIDE
            and fixture_sidecar.get("recordStrideBytes") == RECORD_STRIDE
            and slow_readback["schedule"].get("slowLightReadbackSHA256")
            == sha256(slow_readback["events"])
            and fixture["schedule"].get("slowLightReadbackSHA256")
            == sha256(fixture["events"]),
        "all_source_delays_are_signed_past_delays":
            static_metrics["negativeDelayCount"]
            == static_metrics["diskHitCount"]
            and fixture_metrics["negativeDelayCount"]
            == fixture_metrics["diskHitCount"],
        "emission_time_closure_passes":
            static_metrics["maximumTimingClosureAbsM"] <= 2e-5
            and fixture_metrics["maximumTimingClosureAbsM"] <= 2e-5,
        "fixture_gain_matches_frozen_equation":
            fixture_metrics["maximumFixtureGainAbsError"] <= 3e-6
            and 0.92 - 2e-6
            <= fixture_metrics["minimumFixtureGain"]
            <= fixture_metrics["maximumFixtureGain"]
            <= 1.0 + 2e-6,
        "fixture_changes_only_disk_source_amplitude":
            fixture["raw"].read_bytes() != slow["raw"].read_bytes()
            and attenuated_disk_lanes > 0
            and non_source_byte_mismatches == 0
            and maximum_radiance_gain_error <= 2e-6,
        "unsupported_fast_fixture_fails_closed":
            fast_fixture.returncode == 2
            and "requires --observer-source-timing slow-light"
            in fast_fixture.stdout,
        "unsupported_fast_readback_fails_closed":
            fast_readback.returncode == 2
            and "requires --observer-source-timing slow-light"
            in fast_readback.stdout,
        "returning_radiation_fails_closed":
            returning.returncode == 2
            and "rejects returning radiation" in returning.stdout,
        "returning_radiation_activation_boundary_fails_closed":
            returning_boundary.returncode == 2
            and "rejects returning radiation"
            in returning_boundary.stdout,
        "successful_runs_report_nt_page_thorne_source_identity":
            all(
                result["meta"].get("visibleTeffModel") == "nt"
                and result["meta"].get("collisionTemperatureModel")
                == "page_thorne_teff_mdot_edd_outer_taper_v1"
                for result in (fast, slow, slow_readback, fixture)
            ),
        "non_nt_temperature_models_fail_closed":
            all(
                result.returncode == 2
                and "requires --teff-model nt" in result.stdout
                for result in rejected_teff_runs.values()
            ),
        "diagnostic_raw_path_alias_fails_before_publication":
            duplicate_raw_run.returncode == 2
            and "diagnostic output paths must be distinct"
            in duplicate_raw_run.stdout
            and not duplicate_raw.exists()
            and not Path(str(duplicate_raw) + ".json").exists(),
        "diagnostic_sidecar_path_alias_fails_before_publication":
            duplicate_sidecar_run.returncode == 2
            and "diagnostic output paths must be distinct"
            in duplicate_sidecar_run.stdout
            and not duplicate_sidecar_raw.exists()
            and not duplicate_sidecar.exists(),
        "diagnostic_cannot_overwrite_primary_image":
            duplicate_image_run.returncode == 2
            and "distinct from renderer output paths"
            in duplicate_image_run.stdout
            and not duplicate_image.exists()
            and not duplicate_image_sidecar.exists(),
        "active_renderer_products_cannot_overwrite_each_other":
            main_alias_run.returncode == 2
            and "all active renderer artifacts must be distinct"
            in main_alias_run.stdout
            and not main_alias_image.exists(),
        "hard_linked_renderer_products_fail_closed":
            hardlink_run.returncode == 2
            and "must not be hard links"
            in hardlink_run.stdout
            and hardlink_image.read_bytes() == b"hardlink-sentinel"
            and hardlink_metadata.read_bytes() == b"hardlink-sentinel",
        "parent_traversal_artifact_path_fails_closed":
            traversal_run.returncode == 2
            and "may not contain a '..' component"
            in traversal_run.stdout,
        "case_variant_alias_fails_on_case_insensitive_volume":
            case_sensitive_volume
            or (
                case_alias_run is not None
                and case_alias_run.returncode == 2
                and "must be distinct"
                in case_alias_run.stdout
                and not case_alias_image.exists()
                and not case_alias_raw.exists()
            ),
        "unicode_normalization_alias_fails_closed":
            unicode_alias_run.returncode == 2
            and "must be distinct" in unicode_alias_run.stdout
            and not unicode_alias_image.exists()
            and not unicode_alias_raw.exists(),
        "existing_directory_is_preserved":
            directory_run.returncode == 2
            and "must be regular files"
            in directory_run.stdout
            and directory_readback.is_dir()
            and directory_marker.read_text(encoding="utf-8") == "preserve",
        "symlink_to_special_file_fails_before_io":
            fifo_run.returncode == 2
            and "symbolic links and special files are rejected"
            in fifo_run.stdout
            and fifo_target.exists()
            and fifo_link.is_symlink(),
        "metadata_failure_removes_fresh_pass_pair":
            post_failure_run.returncode != 0
            and "Saved observer slow-light readback at:"
            in post_failure_run.stdout
            and "Saved observer slow-light readback metadata at:"
            in post_failure_run.stdout
            and not post_failure_raw.exists()
            and not post_failure_sidecar.exists()
            and "slowLightReadbackSHA256"
            not in post_failure_schedule
            and post_failure_metadata.read_text(encoding="utf-8")
            == "immutable",
        "zero_hit_readback_fails_without_pass_artifact":
            no_hit_run.returncode != 0
            and "contains no admitted disk emission event"
            in no_hit_run.stdout
            and not no_hit_raw.exists()
            and not no_hit_sidecar.exists()
            and not meta_path(
                args.out_dir / "reject_no_hit.png"
            ).exists(),
        "failed_render_cannot_leave_stale_readback":
            stale_failure.returncode != 0
            and "failed closed" in stale_failure.stdout
            and not stale_raw.exists()
            and not stale_sidecar.exists(),
        "pre_setup_failure_cannot_leave_stale_readback":
            pre_setup_failure.returncode != 0
            and not pre_setup_raw.exists()
            and not pre_setup_sidecar.exists(),
        "static_source_contract_passes": all(static_checks.values()),
        "full_renderer_scientific_promotion_remains_false":
            all(
                result["meta"].get(
                    "observerSlowLightScientificPromotionAllowed"
                )
                is False
                for result in (fast, slow, slow_readback, fixture)
            )
            and static_sidecar.get("fullRendererScientificPromotionAllowed")
            is False
            and fixture_sidecar.get("fullRendererScientificPromotionAllowed")
            is False,
    }
    passed = all(checks.values())
    report = {
        "schema": "observer_slow_light_time_validation_v1",
        "status": "PASS-SCOPED" if passed else "FAIL",
        "binary": str(binary),
        "binarySHA256": sha256(binary),
        "validator": {
            "path": str(VALIDATOR_PATH),
            "sha256": validator_sha256,
            "sha256AfterRuntimeTests": validator_sha256_after,
        },
        "rendererBuildContract": build_contract,
        "currentRendererSourceAggregate": {
            "fileCount": source_file_count,
            "sha256": source_aggregate_sha256,
            "fileCountAfterRuntimeTests": source_file_count_after,
            "sha256AfterRuntimeTests": source_aggregate_sha256_after,
        },
        "platform": {
            "python": platform.python_version(),
            "machine": platform.machine(),
            "evidenceVolumeCaseSensitive": case_sensitive_volume,
        },
        "claimScope":
            "signed retarded emission time for the admitted FC0 analytic "
            "Page-Thorne thin surface and a spatially uniform validation clock",
        "scientificPromotion": False,
        "fullRendererScientificPromotionAllowed": False,
        "checks": checks,
        "staticSourceContract": static_checks,
        "timingFlags": flags,
        "terminalLedgers": ledgers,
        "stationaryIdentity": {
            "fastRawSHA256": sha256(fast["raw"]),
            "slowRawSHA256": sha256(slow["raw"]),
            "slowReadbackRawSHA256": sha256(slow_readback["raw"]),
        },
        "readback": {
            "schema": "observerSlowLightRayReadbackV1",
            "recordFormat": "<8f4I",
            "recordStrideBytes": RECORD_STRIDE,
            "rawBytes": slow_readback["events"].stat().st_size,
            "static": static_metrics,
            "fixture": fixture_metrics,
        },
        "fixtureRadiance": {
            "maximumRelativeGainApplicationError":
                maximum_radiance_gain_error,
            "attenuatedDiskRGBLanes": attenuated_disk_lanes,
            "nonSourceByteMismatches": non_source_byte_mismatches,
        },
        "performance": {
            "wallSeconds": run_times,
            "optionalReadbackBytes": slow_readback["events"].stat().st_size,
            "bytesPerPrimaryRay": RECORD_STRIDE,
            "normalRenderReadbackBytes": 0,
        },
        "exclusions": [
            "disk atlas and HDF5 source stacks",
            "returning radiation and retarded multi-bounce transfer",
            "volumetric and GRMHD transfer",
            "ray bundles, TAA, and warm serve",
            "general dynamic morphology or source evolution",
            "full-renderer scientific promotion",
        ],
    }
    report_path = args.out_dir / "observer_slow_light_time_validation.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        f"observer slow-light time validation: {report['status']} "
        f"({report_path})"
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
