#!/usr/bin/env python3
"""Freeze a renderer executable/metallib/manifest triplet with exact source provenance.

DerivedData paths are mutable and may be replaced by concurrent validation
builds.  This tool validates the packed ABI, hashes every authoritative renderer
source/configuration input, and copies the executable-adjacent product triplet
into a content-addressed directory before an external benchmark may bind to it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_inputs() -> list[Path]:
    file_list = ROOT / "scripts/renderer_product_pair_inputs.xcfilelist"
    entries = file_list.read_text(encoding="utf-8").splitlines()
    if not entries or any(not entry for entry in entries):
        raise SystemExit("renderer product-pair xcfilelist contains a blank entry")
    if entries != sorted(entries) or len(entries) != len(set(entries)):
        raise SystemExit("renderer product-pair xcfilelist is not unique and sorted")
    prefix = "$(SRCROOT)/"
    allowed_special = {
        "Blackhole.xcodeproj/project.pbxproj",
        "scripts/renderer_product_pair_inputs.xcfilelist",
        "scripts/write_renderer_product_pair_manifest.sh",
    }
    relative_paths: list[str] = []
    for entry in entries:
        if not entry.startswith(prefix):
            raise SystemExit(f"renderer input is outside SRCROOT: {entry}")
        relative = entry[len(prefix):]
        if ".." in Path(relative).parts or (
            relative not in allowed_special
            and not (
                relative.startswith("Blackhole/")
                and Path(relative).suffix.lower() in {".swift", ".metal", ".metalh"}
            )
        ):
            raise SystemExit(f"unsupported renderer input: {relative}")
        path = ROOT / relative
        if path.is_symlink() or not path.is_file() or ROOT not in path.resolve().parents:
            raise SystemExit(f"renderer input is missing, non-regular, or outside root: {path}")
        relative_paths.append(relative)

    actual = set(allowed_special)
    actual.update(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "Blackhole").rglob("*")
        if path.is_file() and path.suffix.lower() in {".swift", ".metal", ".metalh"}
    )
    if set(relative_paths) != actual:
        missing = sorted(actual - set(relative_paths))
        extra = sorted(set(relative_paths) - actual)
        raise SystemExit(
            f"renderer product-pair xcfilelist mismatch; missing={missing}, extra={extra}"
        )
    return [ROOT / relative for relative in relative_paths]


def source_ledger(paths: list[Path]) -> tuple[list[dict[str, Any]], str]:
    rows: list[dict[str, Any]] = []
    aggregate = hashlib.sha256()
    for path in paths:
        relative = path.relative_to(ROOT).as_posix()
        digest = sha256(path)
        size = path.stat().st_size
        rows.append({"path": relative, "sha256": digest, "bytes": size})
        aggregate.update(relative.encode("utf-8"))
        aggregate.update(b"\0")
        aggregate.update(digest.encode("ascii"))
        aggregate.update(b"\0")
        aggregate.update(str(size).encode("ascii"))
        aggregate.update(b"\n")
    return rows, aggregate.hexdigest()


def git_value(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def validate_frozen(directory: Path, expected: dict[str, str]) -> bool:
    binary = directory / "Blackhole"
    metallib = directory / "default.metallib"
    pair_manifest = directory / "renderer_product_pair_v1.json"
    manifest = directory / "renderer_product_manifest.json"
    if (
        not binary.is_file()
        or not metallib.is_file()
        or not pair_manifest.is_file()
        or not manifest.is_file()
    ):
        return False
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return (
        sha256(binary) == expected["binary"]
        and sha256(metallib) == expected["metallib"]
        and sha256(pair_manifest) == expected["pair_manifest"]
        and data.get("product", {}).get("binarySHA256") == expected["binary"]
        and data.get("product", {}).get("metallibSHA256") == expected["metallib"]
        and data.get("product", {}).get("pairManifestSHA256") == expected["pair_manifest"]
        and data.get("sources", {}).get("aggregateSHA256") == expected["sources"]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument(
        "--out-root",
        type=Path,
        default=Path("/private/tmp/blackhole_frozen_products"),
    )
    parser.add_argument("--configuration", default="Release")
    args = parser.parse_args()

    binary = args.binary.expanduser().resolve()
    metallib = binary.parent / "default.metallib"
    pair_manifest = binary.parent / "renderer_product_pair_v1.json"
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise SystemExit(f"renderer is missing or not executable: {binary}")
    if not metallib.is_file() or metallib.stat().st_size == 0:
        raise SystemExit(f"executable-adjacent metallib is missing or empty: {metallib}")
    if not pair_manifest.is_file() or pair_manifest.stat().st_size == 0:
        raise SystemExit(f"renderer product-pair manifest is missing or empty: {pair_manifest}")

    abi = subprocess.run(
        [str(binary), "--validate-packed-abi"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        timeout=30,
    )
    if abi.returncode != 0 or "PackedParams ABI validation passed" not in abi.stdout:
        raise SystemExit("renderer packed-ABI validation failed:\n" + abi.stdout)

    contract_query = subprocess.run(
        [str(binary), "--print-build-contract"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        timeout=5,
    )
    if contract_query.returncode != 0:
        raise SystemExit("renderer product-pair contract validation failed:\n" + contract_query.stdout)
    try:
        build_contract = json.loads(contract_query.stdout)
        pair_contract = json.loads(pair_manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise SystemExit(f"renderer product-pair contract is not valid JSON: {error}") from error
    if build_contract.get("schema") != "blackhole-renderer-build-contract-v3":
        raise SystemExit("renderer build-contract schema mismatch")
    if build_contract.get("productPairManifestSHA256") != sha256(pair_manifest):
        raise SystemExit("renderer build contract does not bind the adjacent pair manifest")

    binary_hash_before = sha256(binary)
    metallib_hash_before = sha256(metallib)
    pair_manifest_hash_before = sha256(pair_manifest)
    rows, source_hash = source_ledger(source_inputs())
    if (
        pair_contract.get("sourceSelection")
        != "renderer-product-pair-xcfilelist-v1"
        or pair_contract.get("sourceFileCount") != len(rows)
        or pair_contract.get("sourceAggregateSHA256") != source_hash
    ):
        raise SystemExit("renderer pair manifest does not match the current source aggregate")
    product_id = (
        f"{binary_hash_before[:16]}-"
        f"{metallib_hash_before[:16]}-"
        f"{pair_manifest_hash_before[:16]}-"
        f"{source_hash[:16]}"
    )
    out_root = args.out_root.expanduser().resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    destination = out_root / product_id
    expected = {
        "binary": binary_hash_before,
        "metallib": metallib_hash_before,
        "pair_manifest": pair_manifest_hash_before,
        "sources": source_hash,
    }

    if destination.exists():
        if not validate_frozen(destination, expected):
            raise SystemExit(f"existing frozen product is incomplete or inconsistent: {destination}")
        print(destination)
        return 0

    temporary = out_root / f".{product_id}.partial-{os.getpid()}"
    if temporary.exists():
        raise SystemExit(f"temporary freeze path already exists: {temporary}")
    temporary.mkdir()
    frozen_binary = temporary / "Blackhole"
    frozen_metallib = temporary / "default.metallib"
    frozen_pair_manifest = temporary / "renderer_product_pair_v1.json"
    shutil.copy2(binary, frozen_binary)
    shutil.copy2(metallib, frozen_metallib)
    shutil.copy2(pair_manifest, frozen_pair_manifest)
    frozen_binary.chmod(frozen_binary.stat().st_mode | 0o111)

    # Detect replacement of either mutable source product while it was copied.
    binary_hash_after = sha256(binary)
    metallib_hash_after = sha256(metallib)
    pair_manifest_hash_after = sha256(pair_manifest)
    if (
        binary_hash_after != binary_hash_before
        or metallib_hash_after != metallib_hash_before
        or pair_manifest_hash_after != pair_manifest_hash_before
        or sha256(frozen_binary) != binary_hash_before
        or sha256(frozen_metallib) != metallib_hash_before
        or sha256(frozen_pair_manifest) != pair_manifest_hash_before
    ):
        raise SystemExit("renderer product changed during freeze; no manifest was published")

    frozen_query = subprocess.run(
        [str(frozen_binary), "--print-build-contract"],
        cwd=temporary,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        timeout=5,
    )
    if frozen_query.returncode != 0:
        raise SystemExit("frozen renderer triplet is not self-contained:\n" + frozen_query.stdout)

    manifest = {
        "schema": "blackhole-frozen-renderer-product-v1",
        "status": "FROZEN",
        "claim": (
            "Exact executable/metallib/pair-manifest/source-input provenance only; "
            "this manifest does not itself promote any physics result."
        ),
        "productID": product_id,
        "configuration": args.configuration,
        "product": {
            "sourceBinaryPath": str(binary),
            "sourceMetallibPath": str(metallib),
            "binarySHA256": binary_hash_before,
            "metallibSHA256": metallib_hash_before,
            "pairManifestPath": str(pair_manifest),
            "pairManifestSHA256": pair_manifest_hash_before,
            "binaryBytes": frozen_binary.stat().st_size,
            "metallibBytes": frozen_metallib.stat().st_size,
            "pairManifestBytes": frozen_pair_manifest.stat().st_size,
            "packedABIOutput": abi.stdout.strip(),
            "buildContract": build_contract,
        },
        "repository": {
            "root": str(ROOT),
            "head": git_value("rev-parse", "HEAD"),
            "branch": git_value("branch", "--show-current"),
            "statusPorcelainSHA256": sha256_bytes(
                git_value("status", "--porcelain=v1", "--untracked-files=all").encode("utf-8")
            ),
            "dirty": bool(git_value("status", "--porcelain=v1", "--untracked-files=all")),
        },
        "sources": {
            "selection": "renderer-product-pair-xcfilelist-v1",
            "fileList": "scripts/renderer_product_pair_inputs.xcfilelist",
            "count": len(rows),
            "aggregateSHA256": source_hash,
            "files": rows,
        },
    }
    manifest_path = temporary / "renderer_product_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest_hash = sha256(manifest_path)
    (temporary / "SHA256SUMS").write_text(
        f"{binary_hash_before}  Blackhole\n"
        f"{metallib_hash_before}  default.metallib\n"
        f"{pair_manifest_hash_before}  renderer_product_pair_v1.json\n"
        f"{manifest_hash}  renderer_product_manifest.json\n",
        encoding="utf-8",
    )
    temporary.rename(destination)
    if not validate_frozen(destination, expected):
        raise SystemExit(f"published frozen product did not verify: {destination}")
    print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
