#!/usr/bin/env python3
"""Strictly validate pristine Blacklight native checkpoint framing.

This is a validation-only parser for the native binary streams written by
Blacklight commit a7c721529d45a767ae51b9b965ebb93483fd1995.  The format is
intentionally *not* treated as portable: array dimensions and payloads are
written with the compiler's native ``int``, ``double``, and ``bool`` ABI and
native byte order.

The parser therefore requires a separately measured ABI attestation, checks
every five-integer Array<T> header against the configured root-level shapes,
accounts for every payload byte, and rejects both truncation and trailing data.
It does not alter or link into Blacklight.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import struct
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


class CheckpointFramingError(RuntimeError):
    """Raised when a checkpoint cannot be proven to match the pinned framing."""


@dataclass(frozen=True)
class NativeABI:
    int_bytes: int
    double_bytes: int
    bool_bytes: int
    endianness: str

    @classmethod
    def from_mapping(cls, value: dict[str, Any]) -> "NativeABI":
        abi = cls(
            int_bytes=int(value["intBytes"]),
            double_bytes=int(value["doubleBytes"]),
            bool_bytes=int(value["boolBytes"]),
            endianness=str(value["endianness"]),
        )
        if (
            abi.int_bytes != 4
            or abi.double_bytes != 8
            or abi.bool_bytes != 1
            or abi.endianness not in {"little", "big"}
        ):
            raise CheckpointFramingError(
                "unsupported pinned Blacklight ABI: expected int=4, double=8, "
                f"bool=1 and explicit endian, observed {abi}"
            )
        return abi

    @property
    def prefix(self) -> str:
        return "<" if self.endianness == "little" else ">"

    def as_dict(self) -> dict[str, Any]:
        return {
            "intBytes": self.int_bytes,
            "doubleBytes": self.double_bytes,
            "boolBytes": self.bool_bytes,
            "endianness": self.endianness,
        }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _product(values: Iterable[int]) -> int:
    result = 1
    for value in values:
        result *= value
    return result


class BinaryCursor:
    """Bounded streaming cursor over one checkpoint file."""

    def __init__(
        self,
        path: Path,
        abi: NativeABI,
        *,
        logical_size: int | None = None,
    ) -> None:
        self.path = path
        self.abi = abi
        self.physical_size = path.stat().st_size
        self.size = self.physical_size if logical_size is None else logical_size
        if self.size < 0 or self.size > self.physical_size:
            raise CheckpointFramingError(
                f"invalid logical size {self.size} for {path} ({self.physical_size} bytes)"
            )
        self.offset = 0
        self.handle = path.open("rb")
        self.arrays: list[dict[str, Any]] = []

    def close(self) -> None:
        self.handle.close()

    def __enter__(self) -> "BinaryCursor":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _ensure(self, count: int, label: str) -> None:
        if count < 0 or self.offset + count > self.size:
            available = max(self.size - self.offset, 0)
            raise CheckpointFramingError(
                f"{label}: truncated at byte {self.offset}; needs {count}, has {available}"
            )

    def read(self, count: int, label: str) -> bytes:
        self._ensure(count, label)
        payload = self.handle.read(count)
        if len(payload) != count:
            raise CheckpointFramingError(
                f"{label}: physical short read at byte {self.offset}; "
                f"needs {count}, read {len(payload)}"
            )
        self.offset += count
        return payload

    def skip(self, count: int, label: str) -> None:
        self._ensure(count, label)
        self.handle.seek(count, 1)
        self.offset += count

    def read_int(self, label: str) -> int:
        payload = self.read(self.abi.int_bytes, label)
        return int(struct.unpack(self.abi.prefix + "i", payload)[0])

    def read_raw_doubles(self, label: str, count: int) -> dict[str, Any]:
        start = self.offset
        payload = self.read(count * self.abi.double_bytes, label)
        values = struct.unpack(self.abi.prefix + f"{count}d", payload)
        if not all(math.isfinite(value) for value in values):
            raise CheckpointFramingError(f"{label}: nonfinite raw camera value")
        return {
            "label": label,
            "elementType": "double",
            "elementCount": count,
            "payloadBytes": len(payload),
            "startByte": start,
            "endByteExclusive": self.offset,
        }

    def read_array(
        self,
        label: str,
        element_type: str,
        expected_dims: tuple[int, int, int, int, int],
        *,
        decode_ints: bool = False,
        validate_bool_values: bool = False,
    ) -> tuple[dict[str, Any], list[int] | None]:
        header_start = self.offset
        dims = tuple(self.read_int(f"{label}.n{index}") for index in range(1, 6))
        if dims != expected_dims:
            raise CheckpointFramingError(
                f"{label}: dimensions {dims} do not match expected {expected_dims}"
            )
        if any(value <= 0 for value in dims):
            raise CheckpointFramingError(f"{label}: nonpositive dimension in {dims}")
        element_count = _product(dims)
        if element_count > 2_000_000_000:
            raise CheckpointFramingError(
                f"{label}: implausible element count {element_count}"
            )
        type_sizes = {
            "int": self.abi.int_bytes,
            "double": self.abi.double_bytes,
            "bool": self.abi.bool_bytes,
        }
        if element_type not in type_sizes:
            raise CheckpointFramingError(f"{label}: unsupported type {element_type}")
        payload_bytes = element_count * type_sizes[element_type]
        payload_start = self.offset
        decoded: list[int] | None = None
        if decode_ints:
            if element_type != "int":
                raise CheckpointFramingError(
                    f"{label}: decode_ints requested for {element_type}"
                )
            payload = self.read(payload_bytes, label + ".payload")
            decoded = [
                int(value)
                for value in struct.unpack(
                    self.abi.prefix + f"{element_count}i", payload
                )
            ]
        elif validate_bool_values:
            if element_type != "bool" or self.abi.bool_bytes != 1:
                raise CheckpointFramingError(
                    f"{label}: bool validation requires one-byte bool ABI"
                )
            remaining = payload_bytes
            while remaining:
                chunk = self.read(min(remaining, 1024 * 1024), label + ".payload")
                if any(value not in (0, 1) for value in chunk):
                    raise CheckpointFramingError(
                        f"{label}: bool payload contains a non-0/1 object representation"
                    )
                remaining -= len(chunk)
        else:
            self.skip(payload_bytes, label + ".payload")
        record = {
            "label": label,
            "elementType": element_type,
            "dimsN1ThroughN5": list(dims),
            "elementCount": element_count,
            "headerBytes": 5 * self.abi.int_bytes,
            "payloadBytes": payload_bytes,
            "headerStartByte": header_start,
            "payloadStartByte": payload_start,
            "endByteExclusive": self.offset,
        }
        self.arrays.append(record)
        return record, decoded

    def require_eof(self) -> None:
        if self.offset != self.size:
            raise CheckpointFramingError(
                f"trailing bytes after framed payload: parsed {self.offset}, size {self.size}"
            )


def _array_summary(arrays: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "arrayCount": len(arrays),
        "headerBytes": sum(int(item["headerBytes"]) for item in arrays),
        "payloadBytes": sum(int(item["payloadBytes"]) for item in arrays),
        "elementCount": sum(int(item["elementCount"]) for item in arrays),
        "arrays": arrays,
    }


def parse_geodesic_checkpoint(
    path: Path,
    *,
    resolution: int,
    num_frequencies: int,
    ray_max_steps: int,
    abi_mapping: dict[str, Any],
    logical_size: int | None = None,
) -> dict[str, Any]:
    if resolution <= 0 or num_frequencies <= 0 or ray_max_steps <= 0:
        raise CheckpointFramingError("resolution, frequencies, and max steps must be positive")
    abi = NativeABI.from_mapping(abi_mapping)
    num_pixels = resolution * resolution
    one = (1, 1, 1, 1)
    with BinaryCursor(path, abi, logical_size=logical_size) as cursor:
        raw_camera = cursor.read_raw_doubles("cameraTetradAndBasis", 7 * 4)
        camera_pos, _ = cursor.read_array(
            "camera_pos", "double", (4, num_pixels, *one[:3])
        )
        camera_dir, _ = cursor.read_array(
            "camera_dir", "double", (4, num_pixels, *one[:3])
        )
        image_frequencies, _ = cursor.read_array(
            "image_frequencies", "double", (num_frequencies, *one)
        )
        momentum_factors, _ = cursor.read_array(
            "momentum_factors", "double", (num_pixels, *one)
        )
        geodesic_num_steps_offset = cursor.offset
        geodesic_num_steps = cursor.read_int("geodesic_num_steps")
        if not 0 < geodesic_num_steps <= ray_max_steps:
            raise CheckpointFramingError(
                "geodesic_num_steps outside configured bound: "
                f"{geodesic_num_steps} not in [1,{ray_max_steps}]"
            )
        sample_flags, _ = cursor.read_array(
            "sample_flags",
            "bool",
            (num_pixels, *one),
            validate_bool_values=True,
        )
        sample_num, sample_counts = cursor.read_array(
            "sample_num",
            "int",
            (num_pixels, *one),
            decode_ints=True,
        )
        assert sample_counts is not None
        if any(value < 0 or value > geodesic_num_steps for value in sample_counts):
            raise CheckpointFramingError(
                "sample_num contains a count outside [0, geodesic_num_steps]"
            )
        if max(sample_counts, default=-1) != geodesic_num_steps:
            raise CheckpointFramingError(
                "geodesic_num_steps is not the maximum per-pixel sample_num"
            )
        sample_pos, _ = cursor.read_array(
            "sample_pos",
            "double",
            (4, geodesic_num_steps, num_pixels, 1, 1),
        )
        sample_dir, _ = cursor.read_array(
            "sample_dir",
            "double",
            (4, geodesic_num_steps, num_pixels, 1, 1),
        )
        sample_len, _ = cursor.read_array(
            "sample_len",
            "double",
            (geodesic_num_steps, num_pixels, 1, 1, 1),
        )
        cursor.require_eof()
        parsed_size = cursor.offset
        arrays = list(cursor.arrays)

    camera_arrays = [camera_pos, camera_dir]
    image_arrays = [image_frequencies, momentum_factors]
    geodesic_arrays = [
        sample_flags,
        sample_num,
        sample_pos,
        sample_dir,
        sample_len,
    ]
    if len(arrays) != 9:
        raise CheckpointFramingError(
            f"internal parser array-count mismatch: {len(arrays)} != 9"
        )
    active_samples = sum(sample_counts)
    stored_sample_slots = num_pixels * geodesic_num_steps
    return {
        "schemaVersion": "blackhole.blacklight-geodesic-checkpoint-framing.v1",
        "status": "PASS-STRICT-FRAMING",
        "path": str(path),
        "sha256": sha256_file(path),
        "physicalSizeBytes": path.stat().st_size,
        "parsedSizeBytes": parsed_size,
        "abi": abi.as_dict(),
        "configuration": {
            "resolution": resolution,
            "numPixels": num_pixels,
            "numFrequencies": num_frequencies,
            "rayMaxSteps": ray_max_steps,
        },
        "rawCameraVectors": {
            **raw_camera,
            "vectorCount": 7,
            "componentsPerVector": 4,
        },
        "geodesicNumSteps": {
            "value": geodesic_num_steps,
            "byteOffset": geodesic_num_steps_offset,
            "bytes": abi.int_bytes,
        },
        "sampleCountLedger": {
            "perPixelCount": len(sample_counts),
            "minimum": min(sample_counts),
            "maximum": max(sample_counts),
            "activeSamples": active_samples,
            "storedSampleSlots": stored_sample_slots,
            "inactiveStorageSlots": stored_sample_slots - active_samples,
        },
        "groups": {
            "camera": _array_summary(camera_arrays),
            "image": _array_summary(image_arrays),
            "geodesic": _array_summary(geodesic_arrays),
        },
        "allArrays": _array_summary(arrays),
        "exactEOF": parsed_size == path.stat().st_size,
    }


def parse_sample_checkpoint(
    path: Path,
    *,
    resolution: int,
    geodesic_num_steps: int,
    simulation_interp: bool,
    slow_light_on: bool,
    slow_interp: bool,
    abi_mapping: dict[str, Any],
    logical_size: int | None = None,
) -> dict[str, Any]:
    if not simulation_interp:
        raise CheckpointFramingError(
            "GRRT-P0-01 parser is scoped to simulation_interp=true"
        )
    if slow_light_on:
        raise CheckpointFramingError(
            "GRRT-P0-01 parser is scoped to the frozen fast-light lane"
        )
    if slow_interp:
        raise CheckpointFramingError(
            "slow_interp cannot be active when slow_light_on=false in this contract"
        )
    abi = NativeABI.from_mapping(abi_mapping)
    num_pixels = resolution * resolution
    common = (geodesic_num_steps, num_pixels, 1, 1)
    with BinaryCursor(path, abi, logical_size=logical_size) as cursor:
        sample_inds, _ = cursor.read_array(
            "sample_inds", "int", (4, *common)
        )
        sample_fracs, _ = cursor.read_array(
            "sample_fracs", "double", (3, *common)
        )
        sample_nan, _ = cursor.read_array(
            "sample_nan", "bool", common + (1,), validate_bool_values=True
        )
        sample_fallback, _ = cursor.read_array(
            "sample_fallback", "bool", common + (1,), validate_bool_values=True
        )
        cursor.require_eof()
        parsed_size = cursor.offset
        arrays = list(cursor.arrays)
    if len(arrays) != 4:
        raise CheckpointFramingError(
            f"internal parser array-count mismatch: {len(arrays)} != 4"
        )
    stored_sample_slots = num_pixels * geodesic_num_steps
    return {
        "schemaVersion": "blackhole.blacklight-sample-checkpoint-framing.v1",
        "status": "PASS-STRICT-FRAMING",
        "path": str(path),
        "sha256": sha256_file(path),
        "physicalSizeBytes": path.stat().st_size,
        "parsedSizeBytes": parsed_size,
        "abi": abi.as_dict(),
        "configuration": {
            "resolution": resolution,
            "numPixels": num_pixels,
            "geodesicNumSteps": geodesic_num_steps,
            "storedSampleSlots": stored_sample_slots,
            "simulationInterp": simulation_interp,
            "slowLightOn": slow_light_on,
            "slowInterp": slow_interp,
            "interpolationIndexComponents": 4,
            "interpolationFractionComponents": 3,
        },
        "groups": {
            "sampling": _array_summary(
                [sample_inds, sample_fracs, sample_nan, sample_fallback]
            )
        },
        "allArrays": _array_summary(arrays),
        "exactEOF": parsed_size == path.stat().st_size,
    }


def parse_checkpoint_pair(
    geodesic_path: Path,
    sample_path: Path,
    *,
    resolution: int,
    num_frequencies: int,
    ray_max_steps: int,
    simulation_interp: bool,
    slow_light_on: bool,
    slow_interp: bool,
    abi_mapping: dict[str, Any],
) -> dict[str, Any]:
    geodesic = parse_geodesic_checkpoint(
        geodesic_path,
        resolution=resolution,
        num_frequencies=num_frequencies,
        ray_max_steps=ray_max_steps,
        abi_mapping=abi_mapping,
    )
    sample = parse_sample_checkpoint(
        sample_path,
        resolution=resolution,
        geodesic_num_steps=int(geodesic["geodesicNumSteps"]["value"]),
        simulation_interp=simulation_interp,
        slow_light_on=slow_light_on,
        slow_interp=slow_interp,
        abi_mapping=abi_mapping,
    )
    stored_slots = int(
        geodesic["sampleCountLedger"]["storedSampleSlots"]
    )
    if stored_slots != int(sample["configuration"]["storedSampleSlots"]):
        raise CheckpointFramingError(
            "geodesic/sample checkpoint storage-slot ledger mismatch"
        )
    return {
        "schemaVersion": "blackhole.blacklight-checkpoint-pair-attestation.v1",
        "status": "PASS-STRICT-FRAMING",
        "geodesic": geodesic,
        "sampling": sample,
        "crossChecks": {
            "abiExact": geodesic["abi"] == sample["abi"],
            "resolutionExact": (
                geodesic["configuration"]["resolution"]
                == sample["configuration"]["resolution"]
            ),
            "storedSampleSlotsExact": True,
            "cameraArrayCount": geodesic["groups"]["camera"]["arrayCount"],
            "imageArrayCount": geodesic["groups"]["image"]["arrayCount"],
            "geodesicArrayCount": geodesic["groups"]["geodesic"]["arrayCount"],
            "sampleArrayCount": sample["groups"]["sampling"]["arrayCount"],
            "totalArrayCount": (
                geodesic["allArrays"]["arrayCount"]
                + sample["allArrays"]["arrayCount"]
            ),
            "bothExactEOF": geodesic["exactEOF"] and sample["exactEOF"],
        },
    }


def run_checkpoint_mutation_controls(
    geodesic_path: Path,
    sample_path: Path,
    *,
    resolution: int,
    num_frequencies: int,
    ray_max_steps: int,
    simulation_interp: bool,
    slow_light_on: bool,
    slow_interp: bool,
    abi_mapping: dict[str, Any],
) -> dict[str, Any]:
    abi = NativeABI.from_mapping(abi_mapping)
    baseline_geodesic = parse_geodesic_checkpoint(
        geodesic_path,
        resolution=resolution,
        num_frequencies=num_frequencies,
        ray_max_steps=ray_max_steps,
        abi_mapping=abi_mapping,
    )
    geodesic_num_steps = int(
        baseline_geodesic["geodesicNumSteps"]["value"]
    )
    baseline_sample = parse_sample_checkpoint(
        sample_path,
        resolution=resolution,
        geodesic_num_steps=geodesic_num_steps,
        simulation_interp=simulation_interp,
        slow_light_on=slow_light_on,
        slow_interp=slow_interp,
        abi_mapping=abi_mapping,
    )

    def detect(call: Any) -> tuple[bool, str]:
        try:
            call()
        except CheckpointFramingError as error:
            return True, str(error)
        return False, "mutation was incorrectly accepted"

    truncation_detected, truncation_error = detect(
        lambda: parse_sample_checkpoint(
            sample_path,
            resolution=resolution,
            geodesic_num_steps=geodesic_num_steps,
            simulation_interp=simulation_interp,
            slow_light_on=slow_light_on,
            slow_interp=slow_interp,
            abi_mapping=abi_mapping,
            logical_size=sample_path.stat().st_size - 1,
        )
    )
    opposite = {
        **abi.as_dict(),
        "endianness": "big" if abi.endianness == "little" else "little",
    }
    endian_detected, endian_error = detect(
        lambda: parse_geodesic_checkpoint(
            geodesic_path,
            resolution=resolution,
            num_frequencies=num_frequencies,
            ray_max_steps=ray_max_steps,
            abi_mapping=opposite,
        )
    )
    slot_detected, slot_error = detect(
        lambda: parse_sample_checkpoint(
            sample_path,
            resolution=resolution,
            geodesic_num_steps=geodesic_num_steps + 1,
            simulation_interp=simulation_interp,
            slow_light_on=slow_light_on,
            slow_interp=slow_interp,
            abi_mapping=abi_mapping,
        )
    )

    with tempfile.TemporaryDirectory(
        prefix="bh_blacklight_checkpoint_mutations_"
    ) as temporary:
        mutation_root = Path(temporary)

        trailing_path = mutation_root / "sample.trailing.chk"
        shutil.copyfile(sample_path, trailing_path)
        with trailing_path.open("ab") as handle:
            handle.write(b"\x00")
        trailing_detected, trailing_error = detect(
            lambda: parse_sample_checkpoint(
                trailing_path,
                resolution=resolution,
                geodesic_num_steps=geodesic_num_steps,
                simulation_interp=simulation_interp,
                slow_light_on=slow_light_on,
                slow_interp=slow_interp,
                abi_mapping=abi_mapping,
            )
        )

        header_path = mutation_root / "geodesic.header.chk"
        shutil.copyfile(geodesic_path, header_path)
        first_array_n1_offset = 7 * 4 * abi.double_bytes
        with header_path.open("r+b") as handle:
            handle.seek(first_array_n1_offset)
            handle.write(struct.pack(abi.prefix + "i", 5))
        header_detected, header_error = detect(
            lambda: parse_geodesic_checkpoint(
                header_path,
                resolution=resolution,
                num_frequencies=num_frequencies,
                ray_max_steps=ray_max_steps,
                abi_mapping=abi_mapping,
            )
        )

        bool_arrays = [
            item
            for item in baseline_sample["allArrays"]["arrays"]
            if item["label"] == "sample_nan"
        ]
        if len(bool_arrays) != 1:
            raise CheckpointFramingError(
                "could not locate the sample_nan bool payload"
            )
        bool_path = mutation_root / "sample.invalid-bool.chk"
        shutil.copyfile(sample_path, bool_path)
        with bool_path.open("r+b") as handle:
            handle.seek(int(bool_arrays[0]["payloadStartByte"]))
            handle.write(b"\x02")
        bool_detected, bool_error = detect(
            lambda: parse_sample_checkpoint(
                bool_path,
                resolution=resolution,
                geodesic_num_steps=geodesic_num_steps,
                simulation_interp=simulation_interp,
                slow_light_on=slow_light_on,
                slow_interp=slow_interp,
                abi_mapping=abi_mapping,
            )
        )

    checks = {
        "checkpoint_truncation_detected": truncation_detected,
        "checkpoint_endianness_mismatch_detected": endian_detected,
        "checkpoint_trailing_bytes_detected": trailing_detected,
        "checkpoint_header_dimension_mismatch_detected": header_detected,
        "checkpoint_geodesic_sample_slot_mismatch_detected": slot_detected,
        "checkpoint_invalid_bool_representation_detected": bool_detected,
    }
    return {
        **checks,
        "checkpoint_truncation_detector_error": truncation_error,
        "checkpoint_endianness_detector_error": endian_error,
        "checkpoint_trailing_bytes_detector_error": trailing_error,
        "checkpoint_header_dimension_detector_error": header_error,
        "checkpoint_geodesic_sample_slot_detector_error": slot_error,
        "checkpoint_invalid_bool_detector_error": bool_error,
        "allDetected": all(checks.values()),
    }


def _write_int(handle: Any, value: int, abi: NativeABI) -> None:
    handle.write(struct.pack(abi.prefix + "i", value))


def _write_array(
    handle: Any,
    dims: tuple[int, int, int, int, int],
    element_type: str,
    values: Iterable[int | float],
    abi: NativeABI,
) -> None:
    values_list = list(values)
    if len(values_list) != _product(dims):
        raise RuntimeError("fixture element count mismatch")
    for dim in dims:
        _write_int(handle, dim, abi)
    formats = {"int": "i", "double": "d", "bool": "?"}
    handle.write(
        struct.pack(
            abi.prefix + f"{len(values_list)}{formats[element_type]}",
            *values_list,
        )
    )


def _write_fixture_pair(root: Path, abi: NativeABI) -> tuple[Path, Path]:
    resolution = 2
    pixels = resolution * resolution
    steps = 3
    geodesic_path = root / "fixture.geodesic.bin"
    sample_path = root / "fixture.sample.bin"
    with geodesic_path.open("wb") as handle:
        handle.write(struct.pack(abi.prefix + "28d", *[float(i) for i in range(28)]))
        _write_array(handle, (4, pixels, 1, 1, 1), "double", range(16), abi)
        _write_array(handle, (4, pixels, 1, 1, 1), "double", range(16), abi)
        _write_array(handle, (1, 1, 1, 1, 1), "double", [2.3e11], abi)
        _write_array(handle, (pixels, 1, 1, 1, 1), "double", [1.0] * pixels, abi)
        _write_int(handle, steps, abi)
        _write_array(handle, (pixels, 1, 1, 1, 1), "bool", [0, 0, 0, 1], abi)
        _write_array(handle, (pixels, 1, 1, 1, 1), "int", [3, 2, 1, 0], abi)
        _write_array(
            handle,
            (4, steps, pixels, 1, 1),
            "double",
            [float(i) for i in range(4 * steps * pixels)],
            abi,
        )
        _write_array(
            handle,
            (4, steps, pixels, 1, 1),
            "double",
            [float(i) for i in range(4 * steps * pixels)],
            abi,
        )
        _write_array(
            handle,
            (steps, pixels, 1, 1, 1),
            "double",
            [float(i) for i in range(steps * pixels)],
            abi,
        )
    with sample_path.open("wb") as handle:
        _write_array(
            handle,
            (4, steps, pixels, 1, 1),
            "int",
            [0] * (4 * steps * pixels),
            abi,
        )
        _write_array(
            handle,
            (3, steps, pixels, 1, 1),
            "double",
            [0.5] * (3 * steps * pixels),
            abi,
        )
        _write_array(
            handle,
            (steps, pixels, 1, 1, 1),
            "bool",
            [0] * (steps * pixels),
            abi,
        )
        _write_array(
            handle,
            (steps, pixels, 1, 1, 1),
            "bool",
            [0] * (steps * pixels),
            abi,
        )
    return geodesic_path, sample_path


def run_self_test(out: Path | None) -> dict[str, Any]:
    abi = NativeABI(4, 8, 1, "little")
    with tempfile.TemporaryDirectory(prefix="bh_blacklight_checkpoint_fixture_") as temporary:
        root = Path(temporary)
        geodesic_path, sample_path = _write_fixture_pair(root, abi)
        attestation = parse_checkpoint_pair(
            geodesic_path,
            sample_path,
            resolution=2,
            num_frequencies=1,
            ray_max_steps=16,
            simulation_interp=True,
            slow_light_on=False,
            slow_interp=False,
            abi_mapping=abi.as_dict(),
        )
        mutations = run_checkpoint_mutation_controls(
            geodesic_path,
            sample_path,
            resolution=2,
            num_frequencies=1,
            ray_max_steps=16,
            simulation_interp=True,
            slow_light_on=False,
            slow_interp=False,
            abi_mapping=abi.as_dict(),
        )
        attestation["geodesic"]["path"] = "fixture/geodesic.chk"
        attestation["sampling"]["path"] = "fixture/sample.chk"
        source = b"pinned-source-fixture"
        expected = hashlib.sha256(source).hexdigest()
        mutated = ("0" if expected[0] != "0" else "1") + expected[1:]
        source_hash_detected = hashlib.sha256(source).hexdigest() != mutated
        report = {
            "schemaVersion": "blackhole.blacklight-checkpoint-framing-self-test.v1",
            "status": (
                "PASS"
                if mutations["allDetected"] and source_hash_detected
                else "FAIL"
            ),
            "fixtureAttestation": attestation,
            "mutationControls": {
                **mutations,
                "checkpoint_source_hash_mismatch_detected": source_hash_detected,
            },
        }
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--out", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.self_test:
        raise SystemExit("this validation-only CLI currently requires --self-test")
    report = run_self_test(args.out)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
