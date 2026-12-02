#!/usr/bin/env python3
"""Explicitly sign an already-reviewed scientific-promotion ledger.

This is an authority tool, not a promotion generator.  It never changes the
ledger and it refuses to sign unless the caller supplies the explicit
authorization flag.  Ed25519 signs the exact ledger bytes; JSON
canonicalization is intentionally not part of the protocol.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from typing import Any

import validate_scientific_promotion_ledger as ledger_validation


SIGNATURE_SCHEMA = "blackhole-science-admission-signature-v1"
ALGORITHM = "Ed25519"
KEY_ID = "blackhole-science-architect-v1"
PUBLIC_RAW_HEX = "473e0652ef05ce7dc2570bfb1b16244707b7c17b69a1da7b70c4cd03ae8a03b5"
ED25519_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")
DEFAULT_PRIVATE_KEY = (
    Path.home()
    / "Library"
    / "Application Support"
    / "Blackhole"
    / "ScienceAuthority"
    / "science_architect_ed25519_private.pem"
)


class SigningError(RuntimeError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _reject_symlink_components(path: Path) -> None:
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            # The output leaf may not exist yet.  Its existing parent chain was
            # still checked component by component.
            break
        if stat.S_ISLNK(mode):
            raise SigningError(f"symlink path component is forbidden: {current}")


def secure_existing_file(raw: str | Path, *, label: str) -> Path:
    path = Path(raw)
    if not path.is_absolute() or ".." in path.parts:
        raise SigningError(f"{label} must be an absolute traversal-free path")
    _reject_symlink_components(path)
    try:
        info = path.stat()
    except OSError as error:
        raise SigningError(f"{label} is unavailable: {path}: {error}") from error
    if not stat.S_ISREG(info.st_mode):
        raise SigningError(f"{label} is not a regular file: {path}")
    if info.st_uid != os.getuid():
        raise SigningError(f"{label} is not owned by the current account: {path}")
    if info.st_mode & 0o022:
        raise SigningError(f"{label} is group/world writable: {path}")
    return path


def secure_output_path(raw: str | Path) -> Path:
    path = Path(raw)
    if not path.is_absolute() or ".." in path.parts:
        raise SigningError("signature output must be an absolute traversal-free path")
    _reject_symlink_components(path)
    parent = path.parent
    if not parent.is_dir():
        raise SigningError(f"signature output parent does not exist: {parent}")
    parent_info = parent.stat()
    if parent_info.st_uid != os.getuid() or parent_info.st_mode & 0o022:
        raise SigningError(
            "signature output parent must be current-account owned and not "
            f"group/world writable: {parent}"
        )
    if path.exists():
        raise SigningError(f"refusing to replace existing signature: {path}")
    return path


def load_promoted_ledger(path: Path, authority_store: Path) -> bytes:
    raw = path.read_bytes()
    if not raw or len(raw) > ledger_validation.MAX_LEDGER_BYTES:
        raise SigningError(
            "ledger must contain "
            f"1..{ledger_validation.MAX_LEDGER_BYTES} exact bytes"
        )
    try:
        ledger: Any = ledger_validation.strict_json_loads(raw, label="ledger")
    except ledger_validation.LedgerError as error:
        raise SigningError(f"ledger is not strict JSON: {error}") from error
    if not isinstance(ledger, dict):
        raise SigningError("ledger root must be an object")
    if ledger.get("schema") != "blackhole-scientific-promotion-ledger-v1":
        raise SigningError("ledger schema is not scientific-promotion-ledger-v1")
    if (
        ledger.get("status") != "PROMOTED"
        or ledger.get("scientificPromotionPassed") is not True
    ):
        raise SigningError("authority tool signs only an explicitly PROMOTED ledger")
    try:
        _, product, evidence = ledger_validation.validate_ledger_structure(
            raw,
            ledger,
            require_promoted=True,
            expected_claim_profile=None,
            expected_resolved_config_sha256=None,
            expected_scoped_claim=None,
        )
        assert product is not None
        ledger_validation.validate_product_artifacts(product)
        ledger_validation.validate_evidence_artifacts(
            evidence,
            authority_store,
            product,
            ledger["allowedResolvedConfigSHA256"],
            reexecute_validators=True,
        )
        source_count, source_hash = ledger_validation.current_source_ledger(
            ledger_validation.ROOT
        )
        if (
            source_count != product["sourceFileCount"]
            or source_hash != product["sourceAggregateSHA256"]
        ):
            raise ledger_validation.LedgerError(
                "current renderer source ledger does not match promoted product"
            )
    except ledger_validation.LedgerError as error:
        raise SigningError(f"ledger is not structurally admissible: {error}") from error
    return raw


def validate_private_key_identity(private_key: Path) -> None:
    result = subprocess.run(
        [
            "openssl",
            "pkey",
            "-in",
            str(private_key),
            "-pubout",
            "-outform",
            "DER",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=10,
    )
    expected = ED25519_SPKI_PREFIX + bytes.fromhex(PUBLIC_RAW_HEX)
    if result.returncode != 0 or result.stdout != expected:
        raise SigningError(
            "private key does not correspond to "
            f"{KEY_ID}; OpenSSL details intentionally withheld"
        )


def sign_exact_bytes(private_key: Path, ledger: Path) -> bytes:
    with tempfile.TemporaryDirectory(prefix="blackhole-science-sign-") as temp_raw:
        temp = Path(temp_raw)
        signature_path = temp / "signature.bin"
        result = subprocess.run(
            [
                "openssl",
                "pkeyutl",
                "-sign",
                "-inkey",
                str(private_key),
                "-rawin",
                "-in",
                str(ledger),
                "-out",
                str(signature_path),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=False,
            timeout=10,
        )
        if result.returncode != 0:
            raise SigningError("OpenSSL Ed25519 signing failed; details withheld")
        signature = signature_path.read_bytes()
    if len(signature) != 64:
        raise SigningError("OpenSSL returned a non-Ed25519 signature length")
    return signature


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", required=True)
    parser.add_argument(
        "--output",
        help=(
            "optional exact content-addressed destination; when omitted, the "
            "v1 authority-store signature path is derived automatically"
        ),
    )
    parser.add_argument(
        "--private-key",
        default=str(DEFAULT_PRIVATE_KEY),
        help="authority key path; key material is never printed",
    )
    parser.add_argument(
        "--authority-store",
        help=(
            "test/authority root; omit for the fixed per-user "
            "ScienceCertification/v1 store"
        ),
    )
    parser.add_argument(
        "--authorize-scientific-promotion-signature",
        action="store_true",
        help="required explicit acknowledgement that this creates an authority signature",
    )
    args = parser.parse_args()

    try:
        if not args.authorize_scientific_promotion_signature:
            raise SigningError(
                "refusing to sign without "
                "--authorize-scientific-promotion-signature"
            )
        # No real key is opened while the standardized evidence generators,
        # exact argv/input schemas, and sealed content-addressed execution
        # bundle remain incomplete.
        if ledger_validation.EVIDENCE_SIGNING_BLOCKER:
            raise SigningError(ledger_validation.EVIDENCE_SIGNING_BLOCKER)
        authority_store = ledger_validation.validate_store_root(args.authority_store)
        ledger_validation.validate_authority_store_layout(
            authority_store, include_artifact_dirs=True
        )
        ledger_path = secure_existing_file(args.ledger, label="ledger")
        private_key = secure_existing_file(args.private_key, label="private key")
        validate_private_key_identity(private_key)
        ledger_raw = load_promoted_ledger(ledger_path, authority_store)
        ledger_digest = sha256_bytes(ledger_raw)
        if ledger_path != authority_store / "ledgers" / f"{ledger_digest}.json":
            raise SigningError(
                "ledger must use its SHA-256 filename in the authority store"
            )
        signature = sign_exact_bytes(private_key, ledger_path)
        payload = {
            "schema": SIGNATURE_SCHEMA,
            "algorithm": ALGORITHM,
            "keyID": KEY_ID,
            "ledgerSHA256": ledger_digest,
            "signatureBase64": base64.b64encode(signature).decode("ascii"),
        }
        encoded = (
            json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
        ).encode("utf-8")
        signature_file_digest = sha256_bytes(encoded)
        expected_output = (
            authority_store / "signatures" / f"{signature_file_digest}.json"
        )
        output = secure_output_path(args.output or expected_output)
        if output != expected_output:
            raise SigningError(
                "signature output must use the SHA-256 of its exact JSON bytes "
                "as its filename in the authority store"
            )
        fd = os.open(output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            output.unlink(missing_ok=True)
            raise
        print(output)
        print(f"ledgerSHA256={payload['ledgerSHA256']}")
        print(f"keyID={KEY_ID}")
        return 0
    except (
        OSError,
        subprocess.SubprocessError,
        SigningError,
        ledger_validation.LedgerError,
    ) as error:
        print(f"error: {error}", file=os.sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
