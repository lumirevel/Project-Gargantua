#!/usr/bin/env python3
"""Deterministic validator fixture for execution-bundle hardening.

The fixture deliberately has no promotion semantics.  It consumes one
declared Python source dependency and one immutable JSON input, verifies the
sealed environment, proves that a network socket is denied, and creates its
report with O_EXCL.  It never reads a renderer product or an authority store.
"""

from __future__ import annotations

import errno
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import stat
import sys
from typing import Any, Dict, List, Tuple


EVIDENCE_ID = "NONPROMOTION_EXECUTION_FIXTURE"
INPUT_SCHEMA = "blackhole-validator-bundle-nonpromotion-input-v1"
REPORT_SCHEMA = "blackhole-validator-bundle-nonpromotion-report-v1"
MAX_SOURCE_BYTES = 64 * 1024
MAX_INPUT_BYTES = 64 * 1024


class FixtureError(RuntimeError):
    pass


def strict_pairs(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    value: Dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise FixtureError("duplicate JSON key: " + key)
        value[key] = item
    return value


def reject_constant(token: str) -> None:
    raise FixtureError("non-finite JSON constant: " + token)


def strict_json(data: bytes, label: str) -> Any:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise FixtureError(label + " is not UTF-8") from error
    try:
        return json.loads(
            text,
            object_pairs_hook=strict_pairs,
            parse_constant=reject_constant,
        )
    except (TypeError, ValueError, json.JSONDecodeError) as error:
        raise FixtureError(label + " is not strict JSON") from error


def file_stamp(value: os.stat_result) -> Tuple[int, int, int, int, int]:
    return (
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )


def read_regular(path: Path, maximum: int, label: str) -> bytes:
    try:
        before_path = path.lstat()
    except OSError as error:
        raise FixtureError(label + " cannot be inspected") from error
    if not stat.S_ISREG(before_path.st_mode):
        raise FixtureError(label + " is not a regular file")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(str(path), flags)
    except OSError as error:
        raise FixtureError(label + " cannot be opened safely") from error
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > maximum:
            raise FixtureError(label + " has an invalid type or size")
        chunks: List[bytes] = []
        remaining = maximum + 1
        while remaining > 0:
            chunk = os.read(descriptor, min(65536, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        data = b"".join(chunks)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    try:
        after_path = path.lstat()
    except OSError as error:
        raise FixtureError(label + " disappeared during read") from error
    if (
        len(data) > maximum
        or file_stamp(before) != file_stamp(after)
        or file_stamp(before) != file_stamp(before_path)
        or file_stamp(before) != file_stamp(after_path)
    ):
        raise FixtureError(label + " changed during read")
    return data


def exact_arguments(arguments: List[str]) -> Tuple[Path, Path, Path]:
    expected_flags = [
        "--evidence-id",
        "--dependency",
        "--immutable-input",
        "--science-evidence-report-out",
    ]
    if len(arguments) != 8:
        raise FixtureError("fixture argv does not have exactly eight tokens")
    values: Dict[str, str] = {}
    for index in range(0, len(arguments), 2):
        flag = arguments[index]
        value = arguments[index + 1]
        if flag != expected_flags[index // 2] or not value:
            raise FixtureError("fixture argv schema mismatch")
        values[flag] = value
    if values["--evidence-id"] != EVIDENCE_ID:
        raise FixtureError("fixture evidence ID mismatch")
    return (
        Path(values["--dependency"]),
        Path(values["--immutable-input"]),
        Path(values["--science-evidence-report-out"]),
    )


def load_dependency(source: bytes, path: Path) -> Dict[str, Any]:
    namespace: Dict[str, Any] = {
        "__builtins__": __builtins__,
        "__file__": str(path),
        "__name__": "sealed_nonpromotion_bundle_dependency",
    }
    try:
        code = compile(source, str(path), "exec", dont_inherit=True)
        exec(code, namespace, namespace)
    except Exception as error:
        raise FixtureError("declared dependency failed to load") from error
    if namespace.get("FIXTURE_DEPENDENCY_VERSION") != (
        "nonpromotion-bundle-dependency-v1"
    ):
        raise FixtureError("declared dependency version mismatch")
    if not callable(namespace.get("derive_fixture_value")):
        raise FixtureError("declared dependency function is absent")
    return namespace


def environment_is_sealed(cwd: Path) -> bool:
    expected = {
        "PATH": "/nonexistent",
        "PYTHONPATH": "",
        "HOME": str(cwd / "home"),
        "TMPDIR": str(cwd / "tmp"),
        "DEVELOPER_DIR": "",
        "SDKROOT": "",
        "LANG": "C",
        "LC_ALL": "C",
        "TZ": "UTC",
        "PYTHONHASHSEED": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
    }
    return dict(os.environ) == expected


def network_is_denied() -> bool:
    try:
        candidate = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    except PermissionError as error:
        return error.errno in {errno.EACCES, errno.EPERM}
    try:
        candidate.settimeout(0.1)
        candidate.connect(("127.0.0.1", 9))
    except PermissionError as error:
        return error.errno in {errno.EACCES, errno.EPERM}
    except OSError:
        return False
    finally:
        candidate.close()
    return False


def canonical_json(value: Any) -> bytes:
    def walk(item: Any) -> None:
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise FixtureError("report contains a non-string key")
                walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)
        elif isinstance(item, float) and not math.isfinite(item):
            raise FixtureError("report contains a non-finite number")

    walk(value)
    return (
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    ).encode("utf-8")


def write_report_exclusive(path: Path, data: bytes) -> None:
    parent = path.parent
    parent_stat = parent.lstat()
    if not stat.S_ISDIR(parent_stat.st_mode):
        raise FixtureError("report parent is not a directory")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(str(path), flags, 0o600)
    except OSError as error:
        raise FixtureError("report path was not nonexistent") from error
    try:
        written = 0
        while written < len(data):
            count = os.write(descriptor, data[written:])
            if count <= 0:
                raise FixtureError("short report write")
            written += count
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def main() -> int:
    dependency_path, input_path, report_path = exact_arguments(sys.argv[1:])
    dependency_source = read_regular(
        dependency_path, MAX_SOURCE_BYTES, "declared dependency"
    )
    input_bytes = read_regular(input_path, MAX_INPUT_BYTES, "immutable input")
    payload = strict_json(input_bytes, "immutable input")
    if (
        not isinstance(payload, dict)
        or set(payload) != {
            "attemptNetwork",
            "expectedDerivedValue",
            "payload",
            "schema",
        }
        or payload.get("schema") != INPUT_SCHEMA
        or payload.get("attemptNetwork") is not True
    ):
        raise FixtureError("immutable input contract mismatch")

    dependency = load_dependency(dependency_source, dependency_path)
    derived = dependency["derive_fixture_value"](payload["payload"])
    if derived != payload["expectedDerivedValue"]:
        raise FixtureError("dependency result mismatch")

    cwd = Path.cwd()
    sealed_environment = environment_is_sealed(cwd)
    denied_network = network_is_denied()
    if not sealed_environment or not denied_network:
        raise FixtureError("sealed execution policy was not enforced")

    report = {
        "checks": {
            "declaredDependencyExecuted": True,
            "environmentSealed": sealed_environment,
            "immutableInputConsumed": True,
            "networkDenied": denied_network,
            "reportCreatedExclusively": True,
        },
        "dependencySHA256": hashlib.sha256(dependency_source).hexdigest(),
        "evidenceID": EVIDENCE_ID,
        "fixtureVersion": "nonpromotion-bundle-validator-v1",
        "immutableInputSHA256": hashlib.sha256(input_bytes).hexdigest(),
        "scientificPromotionGranted": False,
        "schema": REPORT_SCHEMA,
        "status": "PASS-NONPROMOTION-FIXTURE",
        "wholeRendererPromotionAllowed": False,
    }
    write_report_exclusive(report_path, canonical_json(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
