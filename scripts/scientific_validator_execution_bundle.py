#!/usr/bin/env python3
"""Pack, verify, and execute a sealed validator execution bundle v1.

The only reviewed v1 argv registry entry is a lightweight non-promotion
fixture.  No production evidence ID is registered here, this module does not
read a science-authority key/store, and it does not remove the scientific
signer's intentional EVIDENCE_SIGNING_BLOCKER.

Security properties exercised by the companion self-test:

* the manifest and every staged artifact are content-addressed;
* validator argv is an exact, ID-specific reviewed token sequence;
* the Python interpreter, standard library tree, sandbox executable, and
  execution bootstrap are pinned and rechecked before and after execution;
* caller environment is replaced by an exact environment;
* execution uses a new mode-0700 directory and a nonexistent report path;
* symlinks, path collisions, changed files, extra argv, undeclared files,
  network access, and pre-authored reports fail closed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import selectors
import signal
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Set, Tuple


ROOT = Path(__file__).resolve().parents[1]
BUNDLE_SCHEMA = "blackhole-scientific-validator-execution-bundle-v1"
DEFINITION_SCHEMA = "blackhole-scientific-validator-execution-definition-v1"
ARGV_SCHEMA = "blackhole-scientific-validator-argv-schema-v1"
ENVIRONMENT_SCHEMA = "blackhole-scientific-validator-sealed-environment-v1"
BUNDLE_FORMAT_VERSION = 1
FIXTURE_EVIDENCE_ID = "NONPROMOTION_EXECUTION_FIXTURE"
FIXTURE_REPORT_SCHEMA = "blackhole-validator-bundle-nonpromotion-report-v1"
BOOTSTRAP_SOURCE = ROOT / "scripts/scientific_validator_bundle_bootstrap.py"
DEFINITION_SOURCE = (
    ROOT / "scripts/fixtures/nonpromotion_bundle_definition.json"
)
FIXTURE_VALIDATOR_SOURCE = (
    ROOT / "scripts/fixtures/nonpromotion_bundle_validator.py"
)
FIXTURE_DEPENDENCY_SOURCE = (
    ROOT / "scripts/fixtures/nonpromotion_bundle_dependency.py"
)
FIXTURE_INPUT_SOURCE = (
    ROOT / "scripts/fixtures/nonpromotion_bundle_input.json"
)

SHA256_LENGTH = 64
MAX_MANIFEST_BYTES = 2 * 1024 * 1024
MAX_ARTIFACT_BYTES = 64 * 1024 * 1024
MAX_TOOL_BYTES = 256 * 1024 * 1024
MAX_REPORT_BYTES = 64 * 1024
MAX_STDOUT_BYTES = 64 * 1024
MAX_STDERR_BYTES = 64 * 1024
PRIVATE_TMP = Path("/private/tmp")

# This v1 registry is intentionally a single, non-promotion, host-pinned
# executor.  A different Xcode/Python or sandbox-exec update must be reviewed
# and entered here before any bundle bytes are probed or executed.
REVIEWED_PYTHON_EXECUTORS: Dict[str, str] = {
    (
        "/Applications/Xcode.app/Contents/Developer/Library/Frameworks/"
        "Python3.framework/Versions/3.9/bin/python3.9"
    ): "271143990bc83af0fb2404a255038f5faafb96df1584ed7f085e5018c0f33ffb",
}
REVIEWED_PYTHON_NATIVE_RUNTIMES: Dict[str, str] = {
    (
        "/Applications/Xcode.app/Contents/Developer/Library/Frameworks/"
        "Python3.framework/Versions/3.9/Python3"
    ): "e631cdd2553d2c52fa9df3da34b7b751a47369428da9ef2b7625de0085c74ffe",
}
REVIEWED_PYTHON_RUNTIME_EXECUTORS: Dict[str, str] = {
    (
        "/Applications/Xcode.app/Contents/Developer/Library/Frameworks/"
        "Python3.framework/Versions/3.9/Resources/Python.app/Contents/"
        "MacOS/Python"
    ): "057446db49d0bb2e41903364c55c7bfee7ac04d17f60c20cea044f59d0b84e00",
}
REVIEWED_SANDBOX_EXECUTORS: Dict[str, str] = {
    "/usr/bin/sandbox-exec":
        "4b65c7cbdfb11fd6199b8587d6f0334fe9277958be55d0168e29836d867b4866",
}
REVIEWED_SOURCE_DIGESTS: Dict[str, str] = {
    "definition":
        "d2e64c2c56a537c23795b2726d6baf9a1d9c5c81f1e647c26cdb5eef79623c66",
    "validator":
        "7eaacf57a897b1564fcbf66eac5b497dbac30c5cde28a8504f29ef15764eeab9",
    "dependency":
        "3844c59681fac5e06bc0e03ba3463999d09d4dbda7468547fff8a757227c4a66",
    "input":
        "0414ba8a6c16619ddfb34342d0589be25d0835aa3b699251dae5f2b419221f09",
    # Updated deliberately whenever the reviewed bootstrap changes.
    "bootstrap":
        "5e1f8fe7356d82f5cef01ad30f56bcda9e9e5f0cb64042ce7c9065f579a3c5b3",
}
SYSTEM_LOADER_READ_ROOTS: Tuple[str, ...] = (
    "/System/Library",
    "/usr/lib",
    "/Library/Apple/usr/libexec/oah",
)
SENSITIVE_READ_DENY_PATHS: Tuple[str, ...] = (
    str(
        Path.home()
        / "Library/Application Support/Blackhole/ScienceAuthority"
    ),
    str(
        Path.home()
        / "Library/Application Support/Blackhole/ScienceCertification"
    ),
)


class BundleError(RuntimeError):
    pass


EXPECTED_DEFINITION: Dict[str, Any] = {
    "schema": DEFINITION_SCHEMA,
    "purpose": "validator-execution-nonpromotion-fixture",
    "evidenceID": FIXTURE_EVIDENCE_ID,
    "claimProfile": "nonpromotion-validator-execution-fixture-v1",
    "argvSchemaID": "nonpromotion-execution-fixture-argv-v1",
    "validator": {
        "name": "nonpromotion_bundle_validator.py",
        "version": "nonpromotion-bundle-validator-v1",
        "sourcePath": "scripts/fixtures/nonpromotion_bundle_validator.py",
        "mountPath": "validator.py",
    },
    "dependencies": [
        {
            "name": "fixture_dependency",
            "kind": "python-source",
            "sourcePath":
                "scripts/fixtures/nonpromotion_bundle_dependency.py",
            "mountPath": "fixture_dependency.py",
        }
    ],
    "immutableInputs": [
        {
            "name": "fixture_input",
            "kind": "json",
            "sourcePath": "scripts/fixtures/nonpromotion_bundle_input.json",
            "mountPath": "inputs/fixture_input.json",
        }
    ],
}

EXPECTED_ARGV_TOKENS: List[Dict[str, str]] = [
    {"kind": "validator"},
    {"kind": "literal", "value": "--evidence-id"},
    {"kind": "literal", "value": FIXTURE_EVIDENCE_ID},
    {"kind": "literal", "value": "--dependency"},
    {"kind": "dependency", "name": "fixture_dependency"},
    {"kind": "literal", "value": "--immutable-input"},
    {"kind": "immutable-input", "name": "fixture_input"},
    {"kind": "literal", "value": "--science-evidence-report-out"},
    {"kind": "report"},
]

SEALED_ENVIRONMENT: Dict[str, str] = {
    "PATH": "/nonexistent",
    "PYTHONPATH": "",
    "HOME": "${WORKDIR}/home",
    "TMPDIR": "${WORKDIR}/tmp",
    "DEVELOPER_DIR": "",
    "SDKROOT": "",
    "LANG": "C",
    "LC_ALL": "C",
    "TZ": "UTC",
    "PYTHONHASHSEED": "0",
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONNOUSERSITE": "1",
}

EXPECTED_EXECUTION: Dict[str, Any] = {
    "freshWorkingDirectory": True,
    "workingDirectoryMode": "0700",
    "reportMustNotExist": True,
    "timeoutSeconds": 10,
    "expectedExitCode": 0,
}

EXPECTED_REPORT: Dict[str, Any] = {
    "mountPath": "outputs/report.json",
    "maxBytes": MAX_REPORT_BYTES,
    "semanticConstants": {
        "schema": FIXTURE_REPORT_SCHEMA,
        "evidenceID": FIXTURE_EVIDENCE_ID,
        "status": "PASS-NONPROMOTION-FIXTURE",
        "scientificPromotionGranted": False,
        "wholeRendererPromotionAllowed": False,
    },
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(value: Any) -> bytes:
    def walk(item: Any) -> None:
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise BundleError("canonical JSON contains a non-string key")
                walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)
        elif isinstance(item, float) and not math.isfinite(item):
            raise BundleError("canonical JSON contains a non-finite number")

    walk(value)
    return (
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    ).encode("utf-8")


def strict_object_pairs(
    pairs: List[Tuple[str, Any]],
) -> Dict[str, Any]:
    value: Dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise BundleError("duplicate JSON key: " + key)
        value[key] = item
    return value


def reject_json_constant(token: str) -> None:
    raise BundleError("non-finite JSON constant: " + token)


def strict_json_bytes(data: bytes, label: str) -> Any:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise BundleError(label + " is not UTF-8") from error
    try:
        return json.loads(
            text,
            object_pairs_hook=strict_object_pairs,
            parse_constant=reject_json_constant,
        )
    except BundleError:
        raise
    except (TypeError, ValueError, json.JSONDecodeError) as error:
        raise BundleError(label + " is not strict JSON") from error


def exact_keys(
    value: Any, expected: Iterable[str], label: str
) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise BundleError(label + " must be an object")
    expected_set = set(expected)
    actual_set = set(value)
    if actual_set != expected_set:
        raise BundleError(
            "{} key mismatch; missing={}, extra={}".format(
                label,
                sorted(expected_set - actual_set),
                sorted(actual_set - expected_set),
            )
        )
    return value


def is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == SHA256_LENGTH
        and all(character in "0123456789abcdef" for character in value)
    )


def file_stamp(value: os.stat_result) -> Tuple[int, int, int, int, int]:
    return (
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )


def require_directory(
    path: Path,
    *,
    label: str,
    mode: Optional[int] = None,
    owner_uid: Optional[int] = None,
) -> os.stat_result:
    try:
        value = path.lstat()
    except OSError as error:
        raise BundleError(label + " cannot be inspected") from error
    if not stat.S_ISDIR(value.st_mode):
        raise BundleError(label + " is not a directory")
    if mode is not None and stat.S_IMODE(value.st_mode) != mode:
        raise BundleError(
            "{} mode is {:04o}, expected {:04o}".format(
                label, stat.S_IMODE(value.st_mode), mode
            )
        )
    if owner_uid is not None and value.st_uid != owner_uid:
        raise BundleError(label + " has an unexpected owner")
    return value


def secure_read_regular(
    path: Path,
    *,
    label: str,
    maximum: int,
    allowed_uids: Optional[Set[int]] = None,
    required_mode: Optional[int] = None,
    required_nlink: Optional[int] = None,
) -> Tuple[bytes, os.stat_result]:
    try:
        path_before = path.lstat()
    except OSError as error:
        raise BundleError(label + " cannot be inspected") from error
    if not stat.S_ISREG(path_before.st_mode):
        raise BundleError(label + " is not a regular file")
    if allowed_uids is not None and path_before.st_uid not in allowed_uids:
        raise BundleError(label + " has an unexpected owner")
    if required_nlink is not None and path_before.st_nlink != required_nlink:
        raise BundleError(
            "{} link count is {}, expected {}".format(
                label, path_before.st_nlink, required_nlink
            )
        )
    if (
        required_mode is not None
        and stat.S_IMODE(path_before.st_mode) != required_mode
    ):
        raise BundleError(
            "{} mode is {:04o}, expected {:04o}".format(
                label, stat.S_IMODE(path_before.st_mode), required_mode
            )
        )
    if path_before.st_size < 0 or path_before.st_size > maximum:
        raise BundleError(label + " exceeds its byte limit")

    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(str(path), flags)
    except OSError as error:
        raise BundleError(label + " cannot be opened without following links") from error
    try:
        descriptor_before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(descriptor_before.st_mode)
            or descriptor_before.st_size > maximum
            or (
                required_nlink is not None
                and descriptor_before.st_nlink != required_nlink
            )
        ):
            raise BundleError(label + " changed type or size")
        chunks: List[bytes] = []
        remaining = maximum + 1
        while remaining > 0:
            chunk = os.read(descriptor, min(1024 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        data = b"".join(chunks)
        descriptor_after = os.fstat(descriptor)
    finally:
        os.close(descriptor)

    try:
        path_after = path.lstat()
    except OSError as error:
        raise BundleError(label + " disappeared during read") from error
    if (
        len(data) > maximum
        or file_stamp(path_before) != file_stamp(descriptor_before)
        or file_stamp(descriptor_before) != file_stamp(descriptor_after)
        or file_stamp(descriptor_after) != file_stamp(path_after)
        or (
            required_nlink is not None
            and (
                descriptor_after.st_nlink != required_nlink
                or path_after.st_nlink != required_nlink
            )
        )
    ):
        raise BundleError(label + " changed during its owned read")
    return data, descriptor_after


def reject_symlink_components(path: Path, root: Path, label: str) -> None:
    try:
        relative = path.relative_to(root)
    except ValueError as error:
        raise BundleError(label + " is outside the repository root") from error
    current = root
    root_stat = current.lstat()
    if not stat.S_ISDIR(root_stat.st_mode):
        raise BundleError("repository root is not a directory")
    for part in relative.parts:
        if part in {"", ".", ".."}:
            raise BundleError(label + " has an invalid path component")
        current = current / part
        try:
            value = current.lstat()
        except OSError as error:
            raise BundleError(label + " path component is absent") from error
        if stat.S_ISLNK(value.st_mode):
            raise BundleError(label + " contains a symlink component")


def resolve_repository_source(raw: str, label: str) -> Path:
    if not isinstance(raw, str) or not raw:
        raise BundleError(label + " sourcePath is invalid")
    pure = PurePosixPath(raw)
    if pure.is_absolute() or any(part in {"", ".", ".."} for part in pure.parts):
        raise BundleError(label + " sourcePath is not canonical relative")
    path = ROOT.joinpath(*pure.parts)
    reject_symlink_components(path, ROOT, label)
    secure_read_regular(
        path,
        label=label,
        maximum=MAX_ARTIFACT_BYTES,
        allowed_uids={os.getuid(), 0},
    )
    return path


def validate_mount_path(raw: Any, label: str) -> str:
    if not isinstance(raw, str) or not raw or len(raw) > 512:
        raise BundleError(label + " mount path is invalid")
    path = PurePosixPath(raw)
    if (
        path.is_absolute()
        or str(path) != raw
        or any(part in {"", ".", ".."} for part in path.parts)
    ):
        raise BundleError(label + " mount path is not canonical relative")
    return raw


def executable_identity(path: Path, label: str) -> Dict[str, Any]:
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise BundleError(label + " path must be absolute, resolved, and non-symlink")
    data, value = secure_read_regular(
        path,
        label=label,
        maximum=MAX_TOOL_BYTES,
        allowed_uids={os.getuid(), 0},
    )
    mode = stat.S_IMODE(value.st_mode)
    if mode & 0o022:
        raise BundleError(label + " is group/world writable")
    if not mode & 0o100:
        raise BundleError(label + " is not owner executable")
    return {
        "path": str(path),
        "sha256": sha256_bytes(data),
        "size": len(data),
        "ownerUID": value.st_uid,
        "groupID": value.st_gid,
        "mode": "{:04o}".format(mode),
        "device": value.st_dev,
        "inode": value.st_ino,
        "mtimeNS": value.st_mtime_ns,
        "ctimeNS": value.st_ctime_ns,
        "linkCount": value.st_nlink,
    }


def validate_executable_identity(identity: Any, label: str) -> Dict[str, Any]:
    row = exact_keys(
        identity,
        {
            "path",
            "sha256",
            "size",
            "ownerUID",
            "groupID",
            "mode",
            "device",
            "inode",
            "mtimeNS",
            "ctimeNS",
            "linkCount",
        },
        label,
    )
    path_raw = row["path"]
    if not isinstance(path_raw, str) or not path_raw.startswith("/"):
        raise BundleError(label + ".path is invalid")
    actual = executable_identity(Path(path_raw), label)
    if actual != row:
        raise BundleError(label + " identity changed")
    return row


def require_reviewed_executable(
    path: Path,
    registry: Mapping[str, str],
    label: str,
) -> Dict[str, Any]:
    if str(path) not in registry:
        raise BundleError(label + " is absent from the closed v1 registry")
    identity = executable_identity(path, label)
    if (
        identity["sha256"] != registry[str(path)]
        or identity["linkCount"] != 1
    ):
        raise BundleError(label + " does not match the reviewed registry")
    return identity


def directory_identity(path: Path, label: str) -> Dict[str, Any]:
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise BundleError(label + " path must be absolute and resolved")
    value = require_directory(path, label=label, owner_uid=0)
    mode = stat.S_IMODE(value.st_mode)
    if mode & 0o022:
        raise BundleError(label + " is group/world writable")
    return {
        "path": str(path),
        "ownerUID": value.st_uid,
        "groupID": value.st_gid,
        "mode": "{:04o}".format(mode),
        "device": value.st_dev,
        "inode": value.st_ino,
        "mtimeNS": value.st_mtime_ns,
        "ctimeNS": value.st_ctime_ns,
    }


def validate_directory_identity(identity: Any, label: str) -> Dict[str, Any]:
    row = exact_keys(
        identity,
        {
            "path",
            "ownerUID",
            "groupID",
            "mode",
            "device",
            "inode",
            "mtimeNS",
            "ctimeNS",
        },
        label,
    )
    path_raw = row["path"]
    if not isinstance(path_raw, str) or not path_raw.startswith("/"):
        raise BundleError(label + ".path is invalid")
    if directory_identity(Path(path_raw), label) != row:
        raise BundleError(label + " identity changed")
    return row


PYTHON_PROBE = r"""
import json
import os
import sys
import sysconfig
u = os.uname()
value = {
    "basePrefix": sys.base_prefix,
    "cacheTag": sys.implementation.cache_tag,
    "executable": sys.executable,
    "hexVersion": sys.hexversion,
    "implementation": sys.implementation.name,
    "platform": sysconfig.get_platform(),
    "prefix": sys.prefix,
    "stdlibRoot": sysconfig.get_path("stdlib"),
    "unameMachine": u.machine,
    "unameRelease": u.release,
    "unameSystem": u.sysname,
    "version": sys.version,
    "versionInfo": list(sys.version_info),
}
print(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
""".strip()


def probe_environment() -> Dict[str, str]:
    return {
        "PATH": "/nonexistent",
        "PYTHONPATH": "",
        "HOME": "/private/tmp",
        "TMPDIR": "/private/tmp",
        "DEVELOPER_DIR": "",
        "SDKROOT": "",
        "LANG": "C",
        "LC_ALL": "C",
        "TZ": "UTC",
        "PYTHONHASHSEED": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
    }


def probe_python(path: Path) -> Dict[str, Any]:
    try:
        result = subprocess.run(
            [str(path), "-I", "-S", "-B", "-c", PYTHON_PROBE],
            cwd=str(PRIVATE_TMP),
            env=probe_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise BundleError("pinned Python probe could not execute") from error
    if result.returncode != 0 or result.stderr:
        raise BundleError(
            "pinned Python probe failed: "
            + result.stderr[:1024].decode("utf-8", errors="replace")
        )
    value = strict_json_bytes(result.stdout, "pinned Python probe")
    expected_keys = {
        "basePrefix",
        "cacheTag",
        "executable",
        "hexVersion",
        "implementation",
        "platform",
        "prefix",
        "stdlibRoot",
        "unameMachine",
        "unameRelease",
        "unameSystem",
        "version",
        "versionInfo",
    }
    row = exact_keys(value, expected_keys, "pinned Python probe")
    if row["executable"] != str(path):
        raise BundleError("pinned Python probe executable path mismatch")
    if row["implementation"] != "cpython":
        raise BundleError("v1 supports only CPython")
    if (
        not isinstance(row["versionInfo"], list)
        or len(row["versionInfo"]) != 5
        or row["versionInfo"][0] < 3
        or row["versionInfo"][1] < 9
    ):
        raise BundleError("v1 requires CPython 3.9 or newer")
    stdlib = Path(row["stdlibRoot"])
    if not stdlib.is_absolute():
        raise BundleError("pinned Python stdlib root is not absolute")
    return row


TREE_EXCLUDED_DIRS = {"__pycache__"}
TREE_EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


def aggregate_tree(root: Path, label: str) -> Dict[str, Any]:
    if not root.is_absolute() or root.resolve(strict=True) != root:
        raise BundleError(label + " root must be absolute and resolved")
    root_before = require_directory(root, label=label)
    digest = hashlib.sha256()
    file_count = 0
    directory_count = 0
    symlink_count = 0
    total_bytes = 0
    resolved_symlink_targets: Dict[str, Dict[str, Any]] = {}

    def add_record(record: Dict[str, Any]) -> None:
        digest.update(
            json.dumps(
                record,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            ).encode("utf-8")
        )
        digest.update(b"\n")

    def visit(directory: Path, relative: PurePosixPath) -> None:
        nonlocal file_count, directory_count, symlink_count, total_bytes
        before = directory.lstat()
        if not stat.S_ISDIR(before.st_mode):
            raise BundleError(label + " directory changed type")
        directory_count += 1
        add_record({"kind": "directory", "path": str(relative)})
        try:
            entries = sorted(os.scandir(str(directory)), key=lambda item: item.name)
        except OSError as error:
            raise BundleError(label + " directory cannot be scanned") from error
        for entry in entries:
            if entry.name in {"", ".", ".."}:
                raise BundleError(label + " has an invalid entry name")
            child_relative = relative / entry.name
            child_path = directory / entry.name
            try:
                child_stat = child_path.lstat()
            except OSError as error:
                raise BundleError(label + " entry disappeared") from error
            if stat.S_ISDIR(child_stat.st_mode):
                if entry.name in TREE_EXCLUDED_DIRS:
                    continue
                visit(child_path, child_relative)
            elif stat.S_ISREG(child_stat.st_mode):
                if child_path.suffix in TREE_EXCLUDED_SUFFIXES:
                    continue
                data, final_stat = secure_read_regular(
                    child_path,
                    label=label + "/" + str(child_relative),
                    maximum=MAX_TOOL_BYTES,
                    allowed_uids={os.getuid(), 0},
                )
                file_count += 1
                total_bytes += len(data)
                add_record(
                    {
                        "kind": "file",
                        "path": str(child_relative),
                        "mode": "{:04o}".format(
                            stat.S_IMODE(final_stat.st_mode)
                        ),
                        "sha256": sha256_bytes(data),
                        "size": len(data),
                    }
                )
            elif stat.S_ISLNK(child_stat.st_mode):
                try:
                    target = os.readlink(str(child_path))
                    resolved = child_path.resolve(strict=True)
                except OSError as error:
                    raise BundleError(label + " symlink cannot be read") from error
                symlink_count += 1
                resolved_stat = resolved.lstat()
                if stat.S_ISREG(resolved_stat.st_mode):
                    target_bytes, target_stat = secure_read_regular(
                        resolved,
                        label=(
                            label + "/resolved-symlink/" + str(child_relative)
                        ),
                        maximum=MAX_TOOL_BYTES,
                        allowed_uids={os.getuid(), 0},
                    )
                    target_record = {
                        "path": str(resolved),
                        "kind": "file",
                        "mode": "{:04o}".format(
                            stat.S_IMODE(target_stat.st_mode)
                        ),
                        "sha256": sha256_bytes(target_bytes),
                        "size": len(target_bytes),
                        "device": target_stat.st_dev,
                        "inode": target_stat.st_ino,
                        "mtimeNS": target_stat.st_mtime_ns,
                        "ctimeNS": target_stat.st_ctime_ns,
                        "linkCount": target_stat.st_nlink,
                    }
                elif stat.S_ISDIR(resolved_stat.st_mode):
                    target_record = {
                        "path": str(resolved),
                        "kind": "directory",
                        "mode": "{:04o}".format(
                            stat.S_IMODE(resolved_stat.st_mode)
                        ),
                        "device": resolved_stat.st_dev,
                        "inode": resolved_stat.st_ino,
                        "mtimeNS": resolved_stat.st_mtime_ns,
                        "ctimeNS": resolved_stat.st_ctime_ns,
                    }
                else:
                    raise BundleError(
                        label + " symlink resolves to an unsupported type"
                    )
                previous = resolved_symlink_targets.get(str(resolved))
                if previous is not None and previous != target_record:
                    raise BundleError(
                        label + " resolved symlink target changed"
                    )
                resolved_symlink_targets[str(resolved)] = target_record
                add_record(
                    {
                        "kind": "symlink",
                        "path": str(child_relative),
                        "target": target,
                        "resolvedTarget": target_record,
                    }
                )
            else:
                raise BundleError(label + " contains a non-file entry")
        after = directory.lstat()
        if file_stamp(before) != file_stamp(after):
            raise BundleError(label + " directory changed during aggregation")

    visit(root, PurePosixPath("."))
    root_after = root.lstat()
    if file_stamp(root_before) != file_stamp(root_after):
        raise BundleError(label + " root changed during aggregation")
    return {
        "path": str(root),
        "aggregateSHA256": digest.hexdigest(),
        "fileCount": file_count,
        "directoryCount": directory_count,
        "symlinkCount": symlink_count,
        "totalBytes": total_bytes,
        "rootDevice": root_after.st_dev,
        "rootInode": root_after.st_ino,
        "exclusions": ["__pycache__", "*.pyc", "*.pyo"],
        "resolvedSymlinkTargets": [
            resolved_symlink_targets[key]
            for key in sorted(resolved_symlink_targets)
        ],
    }


def validate_tree_identity(identity: Any, label: str) -> Dict[str, Any]:
    row = exact_keys(
        identity,
        {
            "path",
            "aggregateSHA256",
            "fileCount",
            "directoryCount",
            "symlinkCount",
            "totalBytes",
            "rootDevice",
            "rootInode",
            "exclusions",
            "resolvedSymlinkTargets",
        },
        label,
    )
    if row["exclusions"] != ["__pycache__", "*.pyc", "*.pyo"]:
        raise BundleError(label + " exclusions changed")
    if not is_sha256(row["aggregateSHA256"]):
        raise BundleError(label + " aggregate digest is invalid")
    actual = aggregate_tree(Path(row["path"]), label)
    if actual != row:
        raise BundleError(label + " aggregate identity changed")
    return row


def artifact_record(data: bytes) -> Dict[str, Any]:
    digest = sha256_bytes(data)
    return {
        "path": "objects/" + digest,
        "sha256": digest,
        "size": len(data),
    }


def validate_artifact_record(value: Any, label: str) -> Dict[str, Any]:
    row = exact_keys(value, {"path", "sha256", "size"}, label)
    digest = row["sha256"]
    if (
        not is_sha256(digest)
        or row["path"] != "objects/" + digest
        or type(row["size"]) is not int
        or row["size"] < 0
        or row["size"] > MAX_ARTIFACT_BYTES
    ):
        raise BundleError(label + " artifact record is invalid")
    return row


def load_definition(path: Path) -> Dict[str, Any]:
    data, _ = secure_read_regular(
        path,
        label="bundle definition",
        maximum=MAX_MANIFEST_BYTES,
        allowed_uids={os.getuid(), 0},
        required_nlink=1,
    )
    if sha256_bytes(data) != REVIEWED_SOURCE_DIGESTS["definition"]:
        raise BundleError("bundle definition is not the reviewed source bytes")
    value = strict_json_bytes(data, "bundle definition")
    if value != EXPECTED_DEFINITION:
        raise BundleError(
            "definition is not the reviewed non-promotion fixture registry entry"
        )
    return value


def require_reviewed_source(
    path: Path,
    registry_key: str,
    label: str,
) -> bytes:
    data, _ = secure_read_regular(
        path,
        label=label,
        maximum=MAX_ARTIFACT_BYTES,
        allowed_uids={os.getuid(), 0},
        required_nlink=1,
    )
    if sha256_bytes(data) != REVIEWED_SOURCE_DIGESTS[registry_key]:
        raise BundleError(label + " is not the reviewed source bytes")
    return data


def ensure_private_output_root(path: Path) -> None:
    if path.exists():
        require_directory(path, label="bundle output root", mode=0o700,
                          owner_uid=os.getuid())
        return
    try:
        path.mkdir(mode=0o700, parents=False)
    except OSError as error:
        raise BundleError("bundle output root cannot be created") from error
    require_directory(path, label="bundle output root", mode=0o700,
                      owner_uid=os.getuid())


def write_file_exclusive(path: Path, data: bytes, mode: int) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(str(path), flags, mode)
    except OSError as error:
        raise BundleError("cannot create " + str(path)) from error
    try:
        written = 0
        while written < len(data):
            count = os.write(descriptor, data[written:])
            if count <= 0:
                raise BundleError("short write to " + str(path))
            written += count
        os.fsync(descriptor)
        os.fchmod(descriptor, mode)
        final_stat = os.fstat(descriptor)
        if (
            not stat.S_ISREG(final_stat.st_mode)
            or final_stat.st_nlink != 1
        ):
            raise BundleError("new file has an invalid link count")
    finally:
        os.close(descriptor)


def build_manifest(
    definition: Dict[str, Any],
    python_executable: Path,
    sandbox_executable: Path,
) -> Tuple[Dict[str, Any], Dict[str, bytes]]:
    if definition != EXPECTED_DEFINITION:
        raise BundleError("unsupported bundle definition")

    validator_source = resolve_repository_source(
        definition["validator"]["sourcePath"], "fixture validator"
    )
    validator_bytes = require_reviewed_source(
        validator_source,
        "validator",
        "fixture validator",
    )

    dependencies: List[Dict[str, Any]] = []
    immutable_inputs: List[Dict[str, Any]] = []
    object_bytes: Dict[str, bytes] = {}

    validator_artifact = artifact_record(validator_bytes)
    object_bytes[validator_artifact["sha256"]] = validator_bytes

    for raw in definition["dependencies"]:
        source = resolve_repository_source(
            raw["sourcePath"], "dependency " + raw["name"]
        )
        data = require_reviewed_source(
            source,
            "dependency",
            "dependency " + raw["name"],
        )
        artifact = artifact_record(data)
        object_bytes[artifact["sha256"]] = data
        dependencies.append(
            {
                "name": raw["name"],
                "kind": raw["kind"],
                "mountPath": validate_mount_path(
                    raw["mountPath"], "dependency " + raw["name"]
                ),
                "artifact": artifact,
            }
        )

    for raw in definition["immutableInputs"]:
        source = resolve_repository_source(
            raw["sourcePath"], "immutable input " + raw["name"]
        )
        data = require_reviewed_source(
            source,
            "input",
            "immutable input " + raw["name"],
        )
        artifact = artifact_record(data)
        object_bytes[artifact["sha256"]] = data
        immutable_inputs.append(
            {
                "name": raw["name"],
                "kind": raw["kind"],
                "mountPath": validate_mount_path(
                    raw["mountPath"], "immutable input " + raw["name"]
                ),
                "artifact": artifact,
            }
        )

    bootstrap_bytes = require_reviewed_source(
        BOOTSTRAP_SOURCE,
        "bootstrap",
        "reviewed execution bootstrap",
    )
    bootstrap_artifact = artifact_record(bootstrap_bytes)
    object_bytes[bootstrap_artifact["sha256"]] = bootstrap_bytes

    python_identity = require_reviewed_executable(
        python_executable,
        REVIEWED_PYTHON_EXECUTORS,
        "pinned Python interpreter",
    )
    sandbox_identity = require_reviewed_executable(
        sandbox_executable,
        REVIEWED_SANDBOX_EXECUTORS,
        "pinned sandbox-exec",
    )
    probe = probe_python(python_executable)
    stdlib_identity = aggregate_tree(
        Path(probe["stdlibRoot"]), "pinned Python standard library"
    )
    native_runtime_path = (
        Path(probe["basePrefix"]) / "Python3"
    ).resolve(strict=True)
    native_runtime_identity = require_reviewed_executable(
        native_runtime_path,
        REVIEWED_PYTHON_NATIVE_RUNTIMES,
        "pinned Python native runtime",
    )
    runtime_executable_path = (
        Path(probe["basePrefix"])
        / "Resources/Python.app/Contents/MacOS/Python"
    ).resolve(strict=True)
    runtime_executable_identity = require_reviewed_executable(
        runtime_executable_path,
        REVIEWED_PYTHON_RUNTIME_EXECUTORS,
        "pinned Python runtime executable",
    )
    system_loader_identities = [
        directory_identity(Path(path), "system loader read root " + path)
        for path in SYSTEM_LOADER_READ_ROOTS
    ]
    sandbox_profile_bytes = sandbox_profile_template(
        python_identity,
        runtime_executable_identity,
        native_runtime_identity,
        stdlib_identity,
        system_loader_identities,
        SENSITIVE_READ_DENY_PATHS,
    )
    sandbox_profile_artifact = artifact_record(sandbox_profile_bytes)
    object_bytes[
        sandbox_profile_artifact["sha256"]
    ] = sandbox_profile_bytes

    manifest = {
        "schema": BUNDLE_SCHEMA,
        "bundleFormatVersion": BUNDLE_FORMAT_VERSION,
        "purpose": definition["purpose"],
        "evidenceID": definition["evidenceID"],
        "claimProfile": definition["claimProfile"],
        "scientificPromotionGranted": False,
        "wholeRendererPromotionAllowed": False,
        "validator": {
            "name": definition["validator"]["name"],
            "version": definition["validator"]["version"],
            "mountPath": definition["validator"]["mountPath"],
            "artifact": validator_artifact,
        },
        "dependencies": dependencies,
        "immutableInputs": immutable_inputs,
        "toolchain": {
            "executionKind": "python3-isolated-sandbox-exec-v1",
            "python": python_identity,
            "pythonProbe": probe,
            "pythonStandardLibrary": stdlib_identity,
            "pythonRuntimeExecutable": runtime_executable_identity,
            "pythonNativeRuntime": native_runtime_identity,
            "systemLoaderReadRoots": system_loader_identities,
            "sandboxExec": sandbox_identity,
            "pythonFlags": ["-I", "-S", "-B"],
            "bootstrap": {
                "mountPath": "_sealed_bootstrap.py",
                "artifact": bootstrap_artifact,
            },
            "sandboxProfile": {
                "mountPath": "_sealed_sandbox.sb",
                "artifact": sandbox_profile_artifact,
                "workspaceParameter": "WORKDIR",
                "outputsParameter": "OUTPUTS",
                "temporaryParameter": "TMP",
                "homeParameter": "HOME_DIR",
            },
        },
        "argvSchema": {
            "schema": ARGV_SCHEMA,
            "id": definition["argvSchemaID"],
            "evidenceID": definition["evidenceID"],
            "allowExtraArguments": False,
            "tokens": EXPECTED_ARGV_TOKENS,
        },
        "environment": {
            "schema": ENVIRONMENT_SCHEMA,
            "clearCallerEnvironment": True,
            "networkPolicy": "deny",
            "filesystemWritePolicy": "fresh-workspace-output-only",
            "variables": SEALED_ENVIRONMENT,
        },
        "execution": EXPECTED_EXECUTION,
        "report": EXPECTED_REPORT,
    }
    return manifest, object_bytes


def pack_bundle(
    definition_path: Path,
    output_root: Path,
    python_executable: Path,
    sandbox_executable: Path,
) -> Path:
    definition = load_definition(definition_path)
    python_path = python_executable.resolve(strict=True)
    sandbox_path = sandbox_executable.resolve(strict=True)
    manifest, objects = build_manifest(
        definition, python_path, sandbox_path
    )
    manifest_bytes = canonical_json(manifest)
    bundle_digest = sha256_bytes(manifest_bytes)

    ensure_private_output_root(output_root)
    staging = Path(
        tempfile.mkdtemp(prefix=".bundle-staging-", dir=str(output_root))
    )
    os.chmod(str(staging), 0o700)
    try:
        object_dir = staging / "objects"
        object_dir.mkdir(mode=0o700)
        for digest, data in sorted(objects.items()):
            if sha256_bytes(data) != digest:
                raise BundleError("artifact digest changed before packaging")
            write_file_exclusive(object_dir / digest, data, 0o400)
        write_file_exclusive(staging / "bundle.json", manifest_bytes, 0o400)
        destination = output_root / bundle_digest
        if destination.exists():
            verified = verify_bundle(destination, verify_toolchain=True)
            if verified["manifest"] != manifest:
                raise BundleError("existing bundle digest has different content")
            shutil.rmtree(staging)
        else:
            os.rename(str(staging), str(destination))
        verify_bundle(destination, verify_toolchain=True)
        return destination
    except Exception:
        if staging.exists():
            shutil.rmtree(staging)
        raise


def reviewed_digest(path: Path, label: str, registry_key: str) -> str:
    data, _ = secure_read_regular(
        path,
        label=label,
        maximum=MAX_ARTIFACT_BYTES,
        allowed_uids={os.getuid(), 0},
        required_nlink=1,
    )
    digest = sha256_bytes(data)
    if digest != REVIEWED_SOURCE_DIGESTS[registry_key]:
        raise BundleError(label + " does not match the closed source registry")
    return digest


def validate_manifest_registry(manifest: Any) -> Dict[str, Any]:
    row = exact_keys(
        manifest,
        {
            "schema",
            "bundleFormatVersion",
            "purpose",
            "evidenceID",
            "claimProfile",
            "scientificPromotionGranted",
            "wholeRendererPromotionAllowed",
            "validator",
            "dependencies",
            "immutableInputs",
            "toolchain",
            "argvSchema",
            "environment",
            "execution",
            "report",
        },
        "bundle manifest",
    )
    fixed = {
        "schema": BUNDLE_SCHEMA,
        "bundleFormatVersion": BUNDLE_FORMAT_VERSION,
        "purpose": EXPECTED_DEFINITION["purpose"],
        "evidenceID": FIXTURE_EVIDENCE_ID,
        "claimProfile": EXPECTED_DEFINITION["claimProfile"],
        "scientificPromotionGranted": False,
        "wholeRendererPromotionAllowed": False,
    }
    for key, expected in fixed.items():
        if row[key] != expected:
            raise BundleError("bundle manifest " + key + " is unsupported")

    validator = exact_keys(
        row["validator"],
        {"name", "version", "mountPath", "artifact"},
        "validator",
    )
    expected_validator = EXPECTED_DEFINITION["validator"]
    if {
        "name": validator["name"],
        "version": validator["version"],
        "mountPath": validator["mountPath"],
    } != {
        "name": expected_validator["name"],
        "version": expected_validator["version"],
        "mountPath": expected_validator["mountPath"],
    }:
        raise BundleError("validator registry entry mismatch")
    validate_mount_path(validator["mountPath"], "validator")
    validator_artifact = validate_artifact_record(
        validator["artifact"], "validator artifact"
    )
    if validator_artifact["sha256"] != reviewed_digest(
        FIXTURE_VALIDATOR_SOURCE, "reviewed fixture validator", "validator"
    ):
        raise BundleError("validator is not the reviewed fixture source")

    dependencies = row["dependencies"]
    if not isinstance(dependencies, list) or len(dependencies) != 1:
        raise BundleError("dependency set is not the reviewed direct set")
    dependency = exact_keys(
        dependencies[0],
        {"name", "kind", "mountPath", "artifact"},
        "dependency",
    )
    expected_dependency = EXPECTED_DEFINITION["dependencies"][0]
    if {
        "name": dependency["name"],
        "kind": dependency["kind"],
        "mountPath": dependency["mountPath"],
    } != {
        "name": expected_dependency["name"],
        "kind": expected_dependency["kind"],
        "mountPath": expected_dependency["mountPath"],
    }:
        raise BundleError("dependency registry entry mismatch")
    validate_mount_path(dependency["mountPath"], "dependency")
    dependency_artifact = validate_artifact_record(
        dependency["artifact"], "dependency artifact"
    )
    if dependency_artifact["sha256"] != reviewed_digest(
        FIXTURE_DEPENDENCY_SOURCE,
        "reviewed fixture dependency",
        "dependency",
    ):
        raise BundleError("dependency is not the reviewed direct source")

    inputs = row["immutableInputs"]
    if not isinstance(inputs, list) or len(inputs) != 1:
        raise BundleError("immutable input set is not the reviewed set")
    immutable_input = exact_keys(
        inputs[0],
        {"name", "kind", "mountPath", "artifact"},
        "immutable input",
    )
    expected_input = EXPECTED_DEFINITION["immutableInputs"][0]
    if {
        "name": immutable_input["name"],
        "kind": immutable_input["kind"],
        "mountPath": immutable_input["mountPath"],
    } != {
        "name": expected_input["name"],
        "kind": expected_input["kind"],
        "mountPath": expected_input["mountPath"],
    }:
        raise BundleError("immutable input registry entry mismatch")
    validate_mount_path(immutable_input["mountPath"], "immutable input")
    input_artifact = validate_artifact_record(
        immutable_input["artifact"], "immutable input artifact"
    )
    if input_artifact["sha256"] != reviewed_digest(
        FIXTURE_INPUT_SOURCE, "reviewed fixture immutable input", "input"
    ):
        raise BundleError("immutable input is not the reviewed fixture input")

    toolchain = exact_keys(
        row["toolchain"],
        {
            "executionKind",
            "python",
            "pythonProbe",
            "pythonStandardLibrary",
            "pythonRuntimeExecutable",
            "pythonNativeRuntime",
            "systemLoaderReadRoots",
            "sandboxExec",
            "pythonFlags",
            "bootstrap",
            "sandboxProfile",
        },
        "toolchain",
    )
    if (
        toolchain["executionKind"] != "python3-isolated-sandbox-exec-v1"
        or toolchain["pythonFlags"] != ["-I", "-S", "-B"]
    ):
        raise BundleError("toolchain execution policy mismatch")
    python_row = exact_keys(
        toolchain["python"],
        {
            "path",
            "sha256",
            "size",
            "ownerUID",
            "groupID",
            "mode",
            "device",
            "inode",
            "mtimeNS",
            "ctimeNS",
            "linkCount",
        },
        "pinned Python interpreter",
    )
    if REVIEWED_PYTHON_EXECUTORS.get(python_row["path"]) != python_row["sha256"]:
        raise BundleError("Python interpreter is absent from the closed registry")
    native_runtime_row = exact_keys(
        toolchain["pythonNativeRuntime"],
        set(python_row),
        "pinned Python native runtime",
    )
    if (
        REVIEWED_PYTHON_NATIVE_RUNTIMES.get(native_runtime_row["path"])
        != native_runtime_row["sha256"]
    ):
        raise BundleError("Python native runtime is absent from the closed registry")
    runtime_executable_row = exact_keys(
        toolchain["pythonRuntimeExecutable"],
        set(python_row),
        "pinned Python runtime executable",
    )
    if (
        REVIEWED_PYTHON_RUNTIME_EXECUTORS.get(
            runtime_executable_row["path"]
        )
        != runtime_executable_row["sha256"]
    ):
        raise BundleError(
            "Python runtime executable is absent from the closed registry"
        )
    sandbox_exec_row = exact_keys(
        toolchain["sandboxExec"],
        set(python_row),
        "pinned sandbox-exec",
    )
    if (
        REVIEWED_SANDBOX_EXECUTORS.get(sandbox_exec_row["path"])
        != sandbox_exec_row["sha256"]
    ):
        raise BundleError("sandbox-exec is absent from the closed registry")
    loader_roots = toolchain["systemLoaderReadRoots"]
    if (
        not isinstance(loader_roots, list)
        or len(loader_roots) != len(SYSTEM_LOADER_READ_ROOTS)
        or any(not isinstance(item, dict) for item in loader_roots)
    ):
        raise BundleError("system loader read roots changed")
    if [item["path"] for item in loader_roots] != list(
        SYSTEM_LOADER_READ_ROOTS
    ):
        raise BundleError("system loader read roots changed")
    for index, loader_root in enumerate(loader_roots):
        exact_keys(
            loader_root,
            {
                "path",
                "ownerUID",
                "groupID",
                "mode",
                "device",
                "inode",
                "mtimeNS",
                "ctimeNS",
            },
            "system loader read root {}".format(index),
        )
    bootstrap = exact_keys(
        toolchain["bootstrap"], {"mountPath", "artifact"}, "bootstrap"
    )
    if bootstrap["mountPath"] != "_sealed_bootstrap.py":
        raise BundleError("bootstrap mount path mismatch")
    bootstrap_artifact = validate_artifact_record(
        bootstrap["artifact"], "bootstrap artifact"
    )
    if bootstrap_artifact["sha256"] != reviewed_digest(
        BOOTSTRAP_SOURCE, "reviewed execution bootstrap", "bootstrap"
    ):
        raise BundleError("bootstrap is not the reviewed execution source")
    sandbox_profile = exact_keys(
        toolchain["sandboxProfile"],
        {
            "mountPath",
            "artifact",
            "workspaceParameter",
            "outputsParameter",
            "temporaryParameter",
            "homeParameter",
        },
        "sandbox profile",
    )
    if {
        key: sandbox_profile[key]
        for key in {
            "mountPath",
            "workspaceParameter",
            "outputsParameter",
            "temporaryParameter",
            "homeParameter",
        }
    } != {
        "mountPath": "_sealed_sandbox.sb",
        "workspaceParameter": "WORKDIR",
        "outputsParameter": "OUTPUTS",
        "temporaryParameter": "TMP",
        "homeParameter": "HOME_DIR",
    }:
        raise BundleError("sandbox profile registry entry mismatch")
    validate_artifact_record(
        sandbox_profile["artifact"], "sandbox profile artifact"
    )

    argv_schema = exact_keys(
        row["argvSchema"],
        {"schema", "id", "evidenceID", "allowExtraArguments", "tokens"},
        "argv schema",
    )
    if argv_schema != {
        "schema": ARGV_SCHEMA,
        "id": EXPECTED_DEFINITION["argvSchemaID"],
        "evidenceID": FIXTURE_EVIDENCE_ID,
        "allowExtraArguments": False,
        "tokens": EXPECTED_ARGV_TOKENS,
    }:
        raise BundleError("argv is not the exact reviewed ID-specific schema")

    environment = exact_keys(
        row["environment"],
        {
            "schema",
            "clearCallerEnvironment",
            "networkPolicy",
            "filesystemWritePolicy",
            "variables",
        },
        "sealed environment",
    )
    if environment != {
        "schema": ENVIRONMENT_SCHEMA,
        "clearCallerEnvironment": True,
        "networkPolicy": "deny",
        "filesystemWritePolicy": "fresh-workspace-output-only",
        "variables": SEALED_ENVIRONMENT,
    }:
        raise BundleError("sealed environment policy mismatch")
    if row["execution"] != EXPECTED_EXECUTION:
        raise BundleError("execution policy mismatch")
    if row["report"] != EXPECTED_REPORT:
        raise BundleError("report policy mismatch")

    all_mounts = [
        validator["mountPath"],
        dependency["mountPath"],
        immutable_input["mountPath"],
        bootstrap["mountPath"],
        sandbox_profile["mountPath"],
        row["report"]["mountPath"],
    ]
    if len(all_mounts) != len(set(all_mounts)):
        raise BundleError("bundle mount paths collide")
    report_path = PurePosixPath(row["report"]["mountPath"])
    for mount in all_mounts[:-1]:
        candidate = PurePosixPath(mount)
        if candidate == report_path or report_path in candidate.parents:
            raise BundleError("artifact overlaps the report path")
    return row


def verify_bundle(
    bundle_root: Path, *, verify_toolchain: bool = True
) -> Dict[str, Any]:
    owner = os.getuid()
    require_directory(
        bundle_root, label="bundle root", mode=0o700, owner_uid=owner
    )
    if not is_sha256(bundle_root.name):
        raise BundleError("bundle directory name is not a SHA-256 digest")
    root_entries = {item.name for item in os.scandir(str(bundle_root))}
    if root_entries != {"bundle.json", "objects"}:
        raise BundleError("bundle root contains undeclared entries")
    manifest_bytes, _ = secure_read_regular(
        bundle_root / "bundle.json",
        label="bundle manifest",
        maximum=MAX_MANIFEST_BYTES,
        allowed_uids={owner},
        required_mode=0o400,
        required_nlink=1,
    )
    if sha256_bytes(manifest_bytes) != bundle_root.name:
        raise BundleError("bundle directory does not address manifest bytes")
    manifest = strict_json_bytes(manifest_bytes, "bundle manifest")
    if canonical_json(manifest) != manifest_bytes:
        raise BundleError("bundle manifest is not canonical JSON")
    manifest = validate_manifest_registry(manifest)

    object_dir = bundle_root / "objects"
    require_directory(
        object_dir, label="bundle object directory", mode=0o700,
        owner_uid=owner
    )
    artifact_rows = [
        manifest["validator"]["artifact"],
        manifest["dependencies"][0]["artifact"],
        manifest["immutableInputs"][0]["artifact"],
        manifest["toolchain"]["bootstrap"]["artifact"],
        manifest["toolchain"]["sandboxProfile"]["artifact"],
    ]
    expected_names = {row["sha256"] for row in artifact_rows}
    actual_names = {item.name for item in os.scandir(str(object_dir))}
    if actual_names != expected_names:
        raise BundleError(
            "bundle object set mismatch; missing={}, extra={}".format(
                sorted(expected_names - actual_names),
                sorted(actual_names - expected_names),
            )
        )
    objects: Dict[str, bytes] = {}
    for artifact in artifact_rows:
        path = object_dir / artifact["sha256"]
        data, _ = secure_read_regular(
            path,
            label="bundle object " + artifact["sha256"],
            maximum=MAX_ARTIFACT_BYTES,
            allowed_uids={owner},
            required_mode=0o400,
            required_nlink=1,
        )
        if (
            len(data) != artifact["size"]
            or sha256_bytes(data) != artifact["sha256"]
        ):
            raise BundleError("bundle object content-address mismatch")
        objects[artifact["sha256"]] = data

    profile_artifact = manifest["toolchain"]["sandboxProfile"]["artifact"]
    expected_profile = sandbox_profile_template(
        manifest["toolchain"]["python"],
        manifest["toolchain"]["pythonRuntimeExecutable"],
        manifest["toolchain"]["pythonNativeRuntime"],
        manifest["toolchain"]["pythonStandardLibrary"],
        manifest["toolchain"]["systemLoaderReadRoots"],
        SENSITIVE_READ_DENY_PATHS,
    )
    if (
        objects[profile_artifact["sha256"]] != expected_profile
        or sha256_bytes(expected_profile) != profile_artifact["sha256"]
    ):
        raise BundleError("sandbox profile is not the exact reviewed policy")

    if verify_toolchain:
        python_identity = manifest["toolchain"]["python"]
        if require_reviewed_executable(
            Path(python_identity["path"]),
            REVIEWED_PYTHON_EXECUTORS,
            "pinned Python interpreter",
        ) != python_identity:
            raise BundleError("pinned Python interpreter identity changed")
        sandbox_identity = manifest["toolchain"]["sandboxExec"]
        if require_reviewed_executable(
            Path(sandbox_identity["path"]),
            REVIEWED_SANDBOX_EXECUTORS,
            "pinned sandbox-exec",
        ) != sandbox_identity:
            raise BundleError("pinned sandbox-exec identity changed")
        native_identity = manifest["toolchain"]["pythonNativeRuntime"]
        if require_reviewed_executable(
            Path(native_identity["path"]),
            REVIEWED_PYTHON_NATIVE_RUNTIMES,
            "pinned Python native runtime",
        ) != native_identity:
            raise BundleError("pinned Python native runtime identity changed")
        runtime_executable = manifest["toolchain"][
            "pythonRuntimeExecutable"
        ]
        if require_reviewed_executable(
            Path(runtime_executable["path"]),
            REVIEWED_PYTHON_RUNTIME_EXECUTORS,
            "pinned Python runtime executable",
        ) != runtime_executable:
            raise BundleError(
                "pinned Python runtime executable identity changed"
            )
        python_path = Path(manifest["toolchain"]["python"]["path"])
        if probe_python(python_path) != manifest["toolchain"]["pythonProbe"]:
            raise BundleError("pinned Python probe identity changed")
        validate_tree_identity(
            manifest["toolchain"]["pythonStandardLibrary"],
            "pinned Python standard library",
        )
        for index, loader_root in enumerate(
            manifest["toolchain"]["systemLoaderReadRoots"]
        ):
            validate_directory_identity(
                loader_root,
                "system loader read root {}".format(index),
            )
    return {
        "bundleSHA256": bundle_root.name,
        "manifest": manifest,
        "manifestBytes": manifest_bytes,
        "objects": objects,
    }


def expand_environment(workspace: Path) -> Dict[str, str]:
    expanded: Dict[str, str] = {}
    for key, value in SEALED_ENVIRONMENT.items():
        expanded[key] = value.replace("${WORKDIR}", str(workspace))
    return expanded


def mounted_path(workspace: Path, raw: str) -> Path:
    validate_mount_path(raw, "staged")
    pure = PurePosixPath(raw)
    return workspace.joinpath(*pure.parts)


def ensure_parent_directories(workspace: Path, path: Path) -> None:
    try:
        relative = path.parent.relative_to(workspace)
    except ValueError as error:
        raise BundleError("staged path escaped the workspace") from error
    current = workspace
    for part in relative.parts:
        current = current / part
        if current.exists():
            require_directory(
                current,
                label="staged directory " + str(current),
                mode=0o700,
                owner_uid=os.getuid(),
            )
        else:
            current.mkdir(mode=0o700)


def stage_artifact(
    workspace: Path,
    mount_path: str,
    artifact: Dict[str, Any],
    objects: Mapping[str, bytes],
) -> Path:
    path = mounted_path(workspace, mount_path)
    ensure_parent_directories(workspace, path)
    data = objects[artifact["sha256"]]
    if sha256_bytes(data) != artifact["sha256"]:
        raise BundleError("owned object bytes changed before staging")
    write_file_exclusive(path, data, 0o400)
    return path


def expand_argv(
    manifest: Dict[str, Any],
    workspace: Path,
    mounted: Mapping[str, Path],
    report_path: Path,
) -> List[str]:
    arguments: List[str] = []
    for token in manifest["argvSchema"]["tokens"]:
        kind = token["kind"]
        if kind == "validator":
            if set(token) != {"kind"}:
                raise BundleError("validator argv token has extra fields")
            arguments.append(str(mounted["validator"]))
        elif kind == "literal":
            if set(token) != {"kind", "value"} or not token["value"]:
                raise BundleError("literal argv token is invalid")
            arguments.append(token["value"])
        elif kind == "dependency":
            if set(token) != {"kind", "name"}:
                raise BundleError("dependency argv token is invalid")
            arguments.append(str(mounted["dependency:" + token["name"]]))
        elif kind == "immutable-input":
            if set(token) != {"kind", "name"}:
                raise BundleError("input argv token is invalid")
            arguments.append(str(mounted["input:" + token["name"]]))
        elif kind == "report":
            if set(token) != {"kind"}:
                raise BundleError("report argv token has extra fields")
            arguments.append(str(report_path))
        else:
            raise BundleError("unsupported argv token kind")
    expected = [
        str(mounted["validator"]),
        "--evidence-id",
        FIXTURE_EVIDENCE_ID,
        "--dependency",
        str(mounted["dependency:fixture_dependency"]),
        "--immutable-input",
        str(mounted["input:fixture_input"]),
        "--science-evidence-report-out",
        str(report_path),
    ]
    if arguments != expected:
        raise BundleError("expanded argv differs from reviewed exact argv")
    return arguments


def sandbox_string(value: str) -> str:
    if "\x00" in value or "\n" in value or "\r" in value:
        raise BundleError("sandbox path contains a control character")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def sandbox_profile_template(
    python_identity: Mapping[str, Any],
    runtime_executable_identity: Mapping[str, Any],
    native_runtime_identity: Mapping[str, Any],
    stdlib_identity: Mapping[str, Any],
    system_loader_identities: Iterable[Mapping[str, Any]],
    sensitive_paths: Iterable[str],
) -> bytes:
    read_filters = [
        '(literal "/")',
        '(literal "/dev")',
        '(literal "/dev/urandom")',
        '(subpath (param "WORKDIR"))',
        "(literal {})".format(sandbox_string(python_identity["path"])),
        "(literal {})".format(
            sandbox_string(runtime_executable_identity["path"])
        ),
        "(literal {})".format(
            sandbox_string(native_runtime_identity["path"])
        ),
        "(subpath {})".format(sandbox_string(stdlib_identity["path"])),
    ]
    ancestor_paths: Set[str] = set()
    for raw_path in (
        python_identity["path"],
        runtime_executable_identity["path"],
        native_runtime_identity["path"],
        stdlib_identity["path"],
    ):
        for parent in Path(raw_path).parents:
            if str(parent) != "/":
                ancestor_paths.add(str(parent))
    for parent in sorted(ancestor_paths):
        read_filters.append(
            "(literal {})".format(sandbox_string(parent))
        )
    for target in stdlib_identity["resolvedSymlinkTargets"]:
        filter_kind = "literal" if target["kind"] == "file" else "subpath"
        read_filters.append(
            "({} {})".format(
                filter_kind, sandbox_string(target["path"])
            )
        )
    for row in system_loader_identities:
        read_filters.append(
            "(subpath {})".format(sandbox_string(row["path"]))
        )
    deny_filters = [
        "(subpath {})".format(sandbox_string(path))
        for path in sensitive_paths
    ]
    lines = [
        "(version 1)",
        "(deny default)",
        "(allow sysctl-read)",
        "(allow process-exec (literal {}) (literal {}))".format(
            sandbox_string(python_identity["path"]),
            sandbox_string(runtime_executable_identity["path"]),
        ),
        "(deny process-fork)",
        "(allow file-read* {})".format(" ".join(read_filters)),
        (
            '(allow file-write* (subpath (param "OUTPUTS")) '
            '(subpath (param "TMP")) (subpath (param "HOME_DIR")))'
        ),
        "(deny file-read* {})".format(" ".join(deny_filters)),
        "(deny network*)",
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def sandbox_parameters(workspace: Path) -> List[str]:
    return [
        "-D",
        "WORKDIR=" + str(workspace),
        "-D",
        "OUTPUTS=" + str(workspace / "outputs"),
        "-D",
        "TMP=" + str(workspace / "tmp"),
        "-D",
        "HOME_DIR=" + str(workspace / "home"),
    ]


def verify_staged_file(path: Path, digest: str, label: str) -> None:
    data, _ = secure_read_regular(
        path,
        label=label,
        maximum=MAX_ARTIFACT_BYTES,
        allowed_uids={os.getuid()},
        required_mode=0o400,
        required_nlink=1,
    )
    if sha256_bytes(data) != digest:
        raise BundleError(label + " changed after staging")


def require_report_absent(path: Path) -> None:
    try:
        path.lstat()
    except FileNotFoundError:
        return
    except OSError as error:
        raise BundleError("report path cannot be inspected") from error
    raise BundleError("report path was pre-authored")


def validate_report(
    data: bytes, manifest: Dict[str, Any]
) -> Dict[str, Any]:
    report = strict_json_bytes(data, "generated report")
    if canonical_json(report) != data:
        raise BundleError("generated report is not canonical JSON")
    if not isinstance(report, dict):
        raise BundleError("generated report is not an object")
    expected_keys = {
        "checks",
        "dependencySHA256",
        "evidenceID",
        "fixtureVersion",
        "immutableInputSHA256",
        "scientificPromotionGranted",
        "schema",
        "status",
        "wholeRendererPromotionAllowed",
    }
    if set(report) != expected_keys:
        raise BundleError(
            "generated report top-level key set changed; missing={}, extra={}"
            .format(
                sorted(expected_keys - set(report)),
                sorted(set(report) - expected_keys),
            )
        )
    for key, expected in manifest["report"]["semanticConstants"].items():
        if report.get(key) != expected:
            raise BundleError("generated report semantic constant mismatch: " + key)
    checks = report.get("checks")
    if not isinstance(checks, dict) or set(checks) != {
        "declaredDependencyExecuted",
        "environmentSealed",
        "immutableInputConsumed",
        "networkDenied",
        "reportCreatedExclusively",
    } or any(value is not True for value in checks.values()):
        raise BundleError("generated fixture checks did not all pass")
    if (
        report["dependencySHA256"]
        != manifest["dependencies"][0]["artifact"]["sha256"]
        or report["immutableInputSHA256"]
        != manifest["immutableInputs"][0]["artifact"]["sha256"]
        or report["fixtureVersion"]
        != manifest["validator"]["version"]
    ):
        raise BundleError("generated report input/dependency binding mismatch")
    return report


def workspace_entries(workspace: Path) -> Set[str]:
    entries: Set[str] = set()
    for current_raw, directory_names, file_names in os.walk(
        str(workspace), topdown=True, followlinks=False
    ):
        current = Path(current_raw)
        current_stat = current.lstat()
        if not stat.S_ISDIR(current_stat.st_mode):
            raise BundleError("workspace path changed type")
        if stat.S_IMODE(current_stat.st_mode) != 0o700:
            raise BundleError("workspace directory mode changed")
        for name in list(directory_names):
            child = current / name
            child_stat = child.lstat()
            if stat.S_ISLNK(child_stat.st_mode):
                raise BundleError("workspace contains a symlink directory")
            entries.add(str(child.relative_to(workspace)) + "/")
        for name in file_names:
            child = current / name
            child_stat = child.lstat()
            if not stat.S_ISREG(child_stat.st_mode):
                raise BundleError("workspace contains a non-regular file")
            if child_stat.st_nlink != 1:
                raise BundleError("workspace contains a hard-linked file")
            entries.add(str(child.relative_to(workspace)))
    return entries


def terminate_process_group(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (OSError, ProcessLookupError):
        try:
            process.kill()
        except OSError:
            pass


def run_bounded_process(
    command: List[str],
    *,
    cwd: Path,
    environment: Mapping[str, str],
    timeout_seconds: int,
) -> subprocess.CompletedProcess[bytes]:
    try:
        process = subprocess.Popen(
            command,
            cwd=str(cwd),
            env=dict(environment),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except OSError as error:
        raise BundleError("sealed validator process could not start") from error
    if process.stdout is None or process.stderr is None:
        terminate_process_group(process)
        raise BundleError("sealed validator pipes were not created")
    selector = selectors.DefaultSelector()
    streams = {
        process.stdout.fileno(): ("stdout", process.stdout),
        process.stderr.fileno(): ("stderr", process.stderr),
    }
    buffers: Dict[str, bytearray] = {
        "stdout": bytearray(),
        "stderr": bytearray(),
    }
    for descriptor, (name, _) in streams.items():
        os.set_blocking(descriptor, False)
        selector.register(descriptor, selectors.EVENT_READ, name)
    deadline = time.monotonic() + timeout_seconds
    failure: Optional[str] = None
    try:
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                failure = "sealed validator execution timed out"
                break
            events = selector.select(min(remaining, 0.1))
            for key, _ in events:
                descriptor = key.fd
                try:
                    chunk = os.read(descriptor, 8192)
                except BlockingIOError:
                    continue
                if not chunk:
                    selector.unregister(descriptor)
                    continue
                name = key.data
                buffers[name].extend(chunk)
                limit = (
                    MAX_STDOUT_BYTES
                    if name == "stdout"
                    else MAX_STDERR_BYTES
                )
                if len(buffers[name]) > limit:
                    failure = (
                        "validator {} exceeded its streaming byte limit"
                        .format(name)
                    )
                    break
            if failure is not None:
                break
        if failure is not None:
            terminate_process_group(process)
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                terminate_process_group(process)
            raise BundleError(failure)
        try:
            return_code = process.wait(timeout=max(0.1, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as error:
            terminate_process_group(process)
            raise BundleError("sealed validator execution timed out") from error
        return subprocess.CompletedProcess(
            command,
            return_code,
            bytes(buffers["stdout"]),
            bytes(buffers["stderr"]),
        )
    finally:
        selector.close()
        process.stdout.close()
        process.stderr.close()


def run_bundle(
    bundle_root: Path,
    *,
    _pre_exec_test_hook: Optional[Callable[[Path], None]] = None,
) -> Dict[str, Any]:
    verified = verify_bundle(bundle_root, verify_toolchain=True)
    manifest = verified["manifest"]
    objects = verified["objects"]
    workspace = Path(
        tempfile.mkdtemp(prefix="blackhole-validator-bundle-", dir=str(PRIVATE_TMP))
    )
    os.chmod(str(workspace), 0o700)
    try:
        mounted: Dict[str, Path] = {}
        mounted["validator"] = stage_artifact(
            workspace,
            manifest["validator"]["mountPath"],
            manifest["validator"]["artifact"],
            objects,
        )
        for dependency in manifest["dependencies"]:
            mounted["dependency:" + dependency["name"]] = stage_artifact(
                workspace,
                dependency["mountPath"],
                dependency["artifact"],
                objects,
            )
        for immutable_input in manifest["immutableInputs"]:
            mounted["input:" + immutable_input["name"]] = stage_artifact(
                workspace,
                immutable_input["mountPath"],
                immutable_input["artifact"],
                objects,
            )
        bootstrap = manifest["toolchain"]["bootstrap"]
        mounted["bootstrap"] = stage_artifact(
            workspace, bootstrap["mountPath"], bootstrap["artifact"], objects
        )
        sandbox_profile = manifest["toolchain"]["sandboxProfile"]
        mounted["sandboxProfile"] = stage_artifact(
            workspace,
            sandbox_profile["mountPath"],
            sandbox_profile["artifact"],
            objects,
        )

        for name in ("home", "tmp", "outputs"):
            path = workspace / name
            if not path.exists():
                path.mkdir(mode=0o700)
            require_directory(
                path, label="sealed " + name, mode=0o700,
                owner_uid=os.getuid()
            )
        report_path = mounted_path(workspace, manifest["report"]["mountPath"])
        require_report_absent(report_path)

        if _pre_exec_test_hook is not None:
            _pre_exec_test_hook(workspace)

        verify_staged_file(
            mounted["validator"],
            manifest["validator"]["artifact"]["sha256"],
            "staged validator",
        )
        verify_staged_file(
            mounted["dependency:fixture_dependency"],
            manifest["dependencies"][0]["artifact"]["sha256"],
            "staged dependency",
        )
        verify_staged_file(
            mounted["input:fixture_input"],
            manifest["immutableInputs"][0]["artifact"]["sha256"],
            "staged immutable input",
        )
        verify_staged_file(
            mounted["bootstrap"],
            manifest["toolchain"]["bootstrap"]["artifact"]["sha256"],
            "staged bootstrap",
        )
        verify_staged_file(
            mounted["sandboxProfile"],
            sandbox_profile["artifact"]["sha256"],
            "staged sandbox profile",
        )
        require_report_absent(report_path)

        validator_argv = expand_argv(
            manifest, workspace, mounted, report_path
        )
        python_path = manifest["toolchain"]["python"]["path"]
        sandbox_path = manifest["toolchain"]["sandboxExec"]["path"]
        command = [
            sandbox_path,
            *sandbox_parameters(workspace),
            "-f",
            str(mounted["sandboxProfile"]),
            python_path,
            *manifest["toolchain"]["pythonFlags"],
            str(mounted["bootstrap"]),
            *validator_argv,
        ]
        environment = expand_environment(workspace)
        result = run_bounded_process(
            command,
            cwd=workspace,
            environment=environment,
            timeout_seconds=manifest["execution"]["timeoutSeconds"],
        )
        if result.returncode != manifest["execution"]["expectedExitCode"]:
            raise BundleError(
                "validator exit code {} != {}; stderr={}".format(
                    result.returncode,
                    manifest["execution"]["expectedExitCode"],
                    result.stderr[:2048].decode("utf-8", errors="replace"),
                )
            )
        if result.stdout or result.stderr:
            raise BundleError("fixture validator emitted unexpected stdout/stderr")

        report_bytes, report_stat = secure_read_regular(
            report_path,
            label="generated report",
            maximum=manifest["report"]["maxBytes"],
            allowed_uids={os.getuid()},
            required_mode=0o600,
            required_nlink=1,
        )
        if not report_bytes or report_stat.st_size != len(report_bytes):
            raise BundleError("generated report is empty or changed")
        report = validate_report(report_bytes, manifest)

        verify_staged_file(
            mounted["validator"],
            manifest["validator"]["artifact"]["sha256"],
            "post-run staged validator",
        )
        verify_staged_file(
            mounted["dependency:fixture_dependency"],
            manifest["dependencies"][0]["artifact"]["sha256"],
            "post-run staged dependency",
        )
        verify_staged_file(
            mounted["input:fixture_input"],
            manifest["immutableInputs"][0]["artifact"]["sha256"],
            "post-run staged immutable input",
        )
        verify_staged_file(
            mounted["bootstrap"],
            manifest["toolchain"]["bootstrap"]["artifact"]["sha256"],
            "post-run staged bootstrap",
        )
        verify_staged_file(
            mounted["sandboxProfile"],
            sandbox_profile["artifact"]["sha256"],
            "post-run staged sandbox profile",
        )

        expected_entries = {
            "_sealed_bootstrap.py",
            "_sealed_sandbox.sb",
            "fixture_dependency.py",
            "home/",
            "inputs/",
            "inputs/fixture_input.json",
            "outputs/",
            "outputs/report.json",
            "tmp/",
            "validator.py",
        }
        actual_entries = workspace_entries(workspace)
        if actual_entries != expected_entries:
            raise BundleError(
                "workspace contains undeclared entries; missing={}, extra={}".format(
                    sorted(expected_entries - actual_entries),
                    sorted(actual_entries - expected_entries),
                )
            )

        if require_reviewed_executable(
            Path(python_path),
            REVIEWED_PYTHON_EXECUTORS,
            "post-run pinned Python interpreter",
        ) != manifest["toolchain"]["python"]:
            raise BundleError("post-run Python interpreter identity changed")
        if require_reviewed_executable(
            Path(sandbox_path),
            REVIEWED_SANDBOX_EXECUTORS,
            "post-run pinned sandbox-exec",
        ) != manifest["toolchain"]["sandboxExec"]:
            raise BundleError("post-run sandbox-exec identity changed")
        native_runtime = manifest["toolchain"]["pythonNativeRuntime"]
        if require_reviewed_executable(
            Path(native_runtime["path"]),
            REVIEWED_PYTHON_NATIVE_RUNTIMES,
            "post-run pinned Python native runtime",
        ) != native_runtime:
            raise BundleError("post-run Python native runtime identity changed")
        runtime_executable = manifest["toolchain"][
            "pythonRuntimeExecutable"
        ]
        if require_reviewed_executable(
            Path(runtime_executable["path"]),
            REVIEWED_PYTHON_RUNTIME_EXECUTORS,
            "post-run pinned Python runtime executable",
        ) != runtime_executable:
            raise BundleError(
                "post-run Python runtime executable identity changed"
            )
        if probe_python(Path(python_path)) != manifest["toolchain"]["pythonProbe"]:
            raise BundleError("post-run Python probe changed")
        validate_tree_identity(
            manifest["toolchain"]["pythonStandardLibrary"],
            "post-run pinned Python standard library",
        )
        for index, loader_root in enumerate(
            manifest["toolchain"]["systemLoaderReadRoots"]
        ):
            validate_directory_identity(
                loader_root,
                "post-run system loader read root {}".format(index),
            )
        post_verified = verify_bundle(bundle_root, verify_toolchain=True)
        if (
            post_verified["bundleSHA256"] != verified["bundleSHA256"]
            or post_verified["manifestBytes"] != verified["manifestBytes"]
        ):
            raise BundleError("bundle identity changed across execution")
        return {
            "schema": "blackhole-scientific-validator-execution-result-v1",
            "bundleSHA256": verified["bundleSHA256"],
            "evidenceID": manifest["evidenceID"],
            "status": report["status"],
            "scientificPromotionGranted": False,
            "wholeRendererPromotionAllowed": False,
            "reportSHA256": sha256_bytes(report_bytes),
            "reportBytes": report_bytes,
            "report": report,
            "sealedEnvironmentSHA256": sha256_bytes(
                canonical_json(SEALED_ENVIRONMENT)
            ),
            "networkPolicy": "deny",
        }
    finally:
        shutil.rmtree(workspace)


def copy_report_exclusive(path: Path, data: bytes) -> None:
    parent = path.parent
    require_directory(
        parent, label="report copy parent", mode=0o700, owner_uid=os.getuid()
    )
    write_file_exclusive(path, data, 0o600)


def default_python() -> Path:
    preferred = Path(
        "/Applications/Xcode.app/Contents/Developer/Library/Frameworks/"
        "Python3.framework/Versions/3.9/bin/python3"
    )
    if preferred.exists():
        return preferred.resolve(strict=True)
    return Path(sys.executable).resolve(strict=True)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Pack/verify/run a non-promotion validator bundle v1"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    pack = subparsers.add_parser("pack")
    pack.add_argument("--definition", type=Path, default=DEFINITION_SOURCE)
    pack.add_argument("--out-root", type=Path, required=True)
    pack.add_argument("--python-executable", type=Path, default=default_python())
    pack.add_argument(
        "--sandbox-executable", type=Path, default=Path("/usr/bin/sandbox-exec")
    )

    verify = subparsers.add_parser("verify")
    verify.add_argument("--bundle", type=Path, required=True)

    run = subparsers.add_parser("run")
    run.add_argument("--bundle", type=Path, required=True)
    run.add_argument("--copy-report-out", type=Path)
    return parser.parse_args()


def main() -> int:
    arguments = parse_arguments()
    try:
        if arguments.command == "pack":
            bundle = pack_bundle(
                arguments.definition,
                arguments.out_root,
                arguments.python_executable,
                arguments.sandbox_executable,
            )
            payload = {
                "schema": "blackhole-scientific-validator-bundle-pack-v1",
                "bundlePath": str(bundle),
                "bundleSHA256": bundle.name,
                "scientificPromotionGranted": False,
            }
        elif arguments.command == "verify":
            verified = verify_bundle(arguments.bundle, verify_toolchain=True)
            payload = {
                "schema": "blackhole-scientific-validator-bundle-verify-v1",
                "bundleSHA256": verified["bundleSHA256"],
                "evidenceID": verified["manifest"]["evidenceID"],
                "status": "PASS-NONPROMOTION-FIXTURE",
                "scientificPromotionGranted": False,
            }
        else:
            result = run_bundle(arguments.bundle)
            if arguments.copy_report_out is not None:
                copy_report_exclusive(
                    arguments.copy_report_out, result["reportBytes"]
                )
            payload = {
                key: value
                for key, value in result.items()
                if key not in {"reportBytes", "report"}
            }
        sys.stdout.buffer.write(canonical_json(payload))
        return 0
    except BundleError as error:
        sys.stderr.write("validator execution bundle rejected: " + str(error) + "\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
