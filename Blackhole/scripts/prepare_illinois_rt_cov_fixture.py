#!/usr/bin/env python3
"""Prepare one pinned Illinois evolved-GRMHD snapshot for RT-COV benchmarks.

The 151 MB HDF5 file is cached outside the repository.  This tool binds that
cache to an exact URL, byte length, strong ETag, SHA-256 digest, and a strict
KHARMA primitive schema before writing a small evidence manifest.  In offline
mode the content is still authenticated by the pinned length and SHA-256, but
the manifest states explicitly that the remote ETag was not re-observed.

No simulation time is parsed from the filename.  Time is accepted only from
the scalar HDF5 datasets /t and /header/t.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


SOURCE_NAME = "Illinois Simulation Data Products v3 GRMHD"
SOURCE_PROJECT_URL = "https://thz.astro.illinois.edu/"
SOURCE_INDEX_URL = (
    "https://thz.astro.illinois.edu/v3_grmhd/SANE/a+0.5/288x128x128/"
)
SOURCE_URL = SOURCE_INDEX_URL + "torus.out0.05000.h5"
LICENSE_NAME = "Creative Commons Attribution 4.0 International"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
LICENSE_DECLARATION_URL = SOURCE_PROJECT_URL

# Observed from the official server and the complete object on 2026-07-21.
# A live run verifies the HTTP values again; an offline run discloses that it
# can verify only the cached bytes against this pin.
PINNED_SIZE_BYTES = 151_038_200
PINNED_ETAG = '"900a8f8-623e47ee2b4ac"'
PINNED_SHA256 = "80c258fbdae757409179b5dfcdb216ad33b9fc6d50866f441b36f08e950dc7ba"
PINNED_SPIN = 0.5
PINNED_COORDINATES = "FMKS"
PINNED_GRID = (288, 128, 128)
PINNED_PRIMITIVES = ("RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3")
PINNED_FLOW_REGIME = "SANE"
DEFAULT_CACHE = Path("/private/tmp/blackhole_external_grmhd/SANE_a+0.5_torus.out0.05000.h5")
CHUNK_BYTES = 1024 * 1024
USER_AGENT = "BlackholeRenderer/RT-COV-fixture-preparer-v1"


class PreparationError(RuntimeError):
    """A fail-closed preparation or validation error."""


def _json_scalar(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="strict").rstrip("\x00").strip()
    if hasattr(value, "item"):
        return _json_scalar(value.item())
    return value


def _decode_text(value: Any, *, dataset: str) -> str:
    decoded = _json_scalar(value)
    if not isinstance(decoded, str) or not decoded:
        raise PreparationError(f"{dataset} must be a non-empty scalar string")
    return decoded


def _scalar_float(h5: Any, dataset: str) -> float:
    if dataset not in h5:
        raise PreparationError(f"required HDF5 dataset is missing: /{dataset}")
    node = h5[dataset]
    if tuple(node.shape) != ():
        raise PreparationError(f"/{dataset} must be scalar, got shape {tuple(node.shape)}")
    try:
        value = float(_json_scalar(node[()]))
    except (TypeError, ValueError, OverflowError) as exc:
        raise PreparationError(f"/{dataset} is not a finite numeric scalar") from exc
    if not math.isfinite(value):
        raise PreparationError(f"/{dataset} is not finite")
    return value


def _scalar_int(h5: Any, dataset: str) -> int:
    value = _scalar_float(h5, dataset)
    integer = int(value)
    if float(integer) != value:
        raise PreparationError(f"/{dataset} must contain an integer, got {value}")
    return integer


def _scalar_text(h5: Any, dataset: str) -> str:
    if dataset not in h5:
        raise PreparationError(f"required HDF5 dataset is missing: /{dataset}")
    node = h5[dataset]
    if tuple(node.shape) != ():
        raise PreparationError(f"/{dataset} must be scalar, got shape {tuple(node.shape)}")
    return _decode_text(node[()], dataset=f"/{dataset}")


def _load_h5py() -> Any:
    try:
        import h5py  # type: ignore

        return h5py
    except (ImportError, ModuleNotFoundError) as original:
        if os.environ.get("BH_H5PY_REEXEC") != "1":
            candidates: list[Path] = []
            if os.environ.get("BH_PYTHON"):
                candidates.append(Path(os.environ["BH_PYTHON"]).expanduser())
            candidates.append(Path.home() / "opt/anaconda3/bin/python3")
            for candidate in candidates:
                if not candidate.is_file() or not os.access(candidate, os.X_OK):
                    continue
                if candidate.resolve() == Path(sys.executable).resolve():
                    continue
                probe = os.spawnve(
                    os.P_WAIT,
                    str(candidate),
                    [str(candidate), "-c", "import h5py"],
                    os.environ,
                )
                if probe == 0:
                    env = os.environ.copy()
                    env["BH_H5PY_REEXEC"] = "1"
                    os.execve(
                        str(candidate),
                        [str(candidate), str(Path(__file__).resolve()), *sys.argv[1:]],
                        env,
                    )
        raise PreparationError(
            "h5py is required for HDF5 validation. Set BH_PYTHON to a Python "
            "environment containing h5py, for example "
            f"BH_PYTHON={Path.home() / 'opt/anaconda3/bin/python3'}."
        ) from original


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(CHUNK_BYTES)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _validate_pin(expected_size: int, expected_etag: str, expected_sha256: str) -> None:
    if expected_size <= 0:
        raise PreparationError("--expected-size must be positive")
    if not expected_etag or expected_etag.startswith("W/"):
        raise PreparationError("--expected-etag must be a non-empty strong ETag")
    if re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None:
        raise PreparationError("--expected-sha256 must be 64 lowercase hexadecimal digits")


def _validate_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise PreparationError("--url must be an absolute HTTP(S) URL")


def _response_identity(response: Any, requested_url: str) -> dict[str, Any]:
    final_url = response.geturl()
    if final_url != requested_url:
        raise PreparationError(
            f"redirected source URL is not pinned: requested {requested_url}, got {final_url}"
        )
    raw_length = response.headers.get("Content-Length")
    etag = response.headers.get("ETag")
    if raw_length is None or etag is None:
        raise PreparationError("HTTP response lacks required Content-Length or ETag")
    try:
        length = int(raw_length)
    except ValueError as exc:
        raise PreparationError(f"invalid HTTP Content-Length: {raw_length!r}") from exc
    return {
        "url": final_url,
        "status": int(getattr(response, "status", response.getcode())),
        "contentLength": length,
        "etag": etag.strip(),
        "lastModified": response.headers.get("Last-Modified"),
    }


def _verify_remote(identity: dict[str, Any], expected_size: int, expected_etag: str) -> None:
    if identity["status"] != 200:
        raise PreparationError(f"unexpected HTTP status: {identity['status']}")
    if identity["contentLength"] != expected_size:
        raise PreparationError(
            f"remote Content-Length mismatch: expected {expected_size}, "
            f"got {identity['contentLength']}"
        )
    if identity["etag"] != expected_etag:
        raise PreparationError(
            f"remote ETag mismatch: expected {expected_etag!r}, got {identity['etag']!r}"
        )


def _head(url: str, timeout: float, expected_size: int, expected_etag: str) -> dict[str, Any]:
    request = Request(
        url,
        method="HEAD",
        headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            identity = _response_identity(response, url)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise PreparationError(f"remote HEAD failed for {url}: {exc}") from exc
    _verify_remote(identity, expected_size, expected_etag)
    return identity


def _fingerprint_cache(path: Path, expected_size: int, expected_sha256: str) -> dict[str, Any]:
    if not path.is_file():
        raise PreparationError(f"cached snapshot does not exist: {path}")
    size = path.stat().st_size
    if size != expected_size:
        raise PreparationError(
            f"cached snapshot length mismatch: expected {expected_size}, got {size}"
        )
    digest = _sha256(path)
    if digest != expected_sha256:
        raise PreparationError(
            f"cached snapshot SHA-256 mismatch: expected {expected_sha256}, got {digest}"
        )
    return {"path": str(path.resolve()), "sizeBytes": size, "sha256": digest}


def _download(
    url: str,
    cache: Path,
    timeout: float,
    expected_size: int,
    expected_etag: str,
    expected_sha256: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    cache.parent.mkdir(parents=True, exist_ok=True)
    part = cache.with_name(cache.name + ".part")
    part.unlink(missing_ok=True)
    request = Request(
        url,
        method="GET",
        headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
    )
    digest = hashlib.sha256()
    count = 0
    try:
        with urlopen(request, timeout=timeout) as response, part.open("wb") as handle:
            identity = _response_identity(response, url)
            _verify_remote(identity, expected_size, expected_etag)
            while True:
                chunk = response.read(CHUNK_BYTES)
                if not chunk:
                    break
                handle.write(chunk)
                digest.update(chunk)
                count += len(chunk)
            handle.flush()
            os.fsync(handle.fileno())
    except (HTTPError, URLError, TimeoutError, OSError, PreparationError) as exc:
        part.unlink(missing_ok=True)
        if isinstance(exc, PreparationError):
            raise
        raise PreparationError(f"snapshot download failed for {url}: {exc}") from exc
    actual_sha = digest.hexdigest()
    if count != expected_size or actual_sha != expected_sha256:
        part.unlink(missing_ok=True)
        raise PreparationError(
            "downloaded object failed its immutable pin: "
            f"bytes={count}/{expected_size}, sha256={actual_sha}/{expected_sha256}"
        )
    os.replace(part, cache)
    return identity, _fingerprint_cache(cache, expected_size, expected_sha256)


def _primitive_names(h5: Any) -> list[str]:
    dataset = "header/prim_names"
    if dataset not in h5:
        raise PreparationError("required HDF5 dataset is missing: /header/prim_names")
    node = h5[dataset]
    if len(node.shape) != 1:
        raise PreparationError(f"/header/prim_names must be rank 1, got {tuple(node.shape)}")
    raw = node[()].tolist()
    return [_decode_text(value, dataset="/header/prim_names") for value in raw]


def _inspect_hdf5(
    path: Path,
    *,
    expected_spin: float,
    expected_coordinates: str,
    expected_grid: tuple[int, int, int],
    expected_primitives: tuple[str, ...],
    expected_flow_regime: str,
) -> dict[str, Any]:
    h5py = _load_h5py()
    if not h5py.is_hdf5(path):
        raise PreparationError(f"cached object is not a readable HDF5 file: {path}")
    try:
        with h5py.File(path, "r") as h5:
            if "header" not in h5 or not isinstance(h5["header"], h5py.Group):
                raise PreparationError("required HDF5 group is missing: /header")
            time_root = _scalar_float(h5, "t")
            time_header = _scalar_float(h5, "header/t")
            if time_root <= 0.0:
                raise PreparationError("/t must be positive for the evolved-snapshot fixture")
            time_tolerance = 1.0e-12 * max(abs(time_root), abs(time_header), 1.0)
            if abs(time_root - time_header) > time_tolerance:
                raise PreparationError(
                    f"/t and /header/t disagree: {time_root} versus {time_header}"
                )

            spin = _scalar_float(h5, "header/a")
            spin_geom = _scalar_float(h5, "header/geom/fmks/a")
            if abs(spin - expected_spin) > 1.0e-12 or abs(spin_geom - expected_spin) > 1.0e-12:
                raise PreparationError(
                    f"HDF5 spin mismatch: expected {expected_spin}, "
                    f"got /header/a={spin}, /header/geom/fmks/a={spin_geom}"
                )
            coordinates = _scalar_text(h5, "header/coordinates").upper()
            metric = _scalar_text(h5, "header/metric").upper()
            if coordinates != expected_coordinates or metric != expected_coordinates:
                raise PreparationError(
                    f"coordinate contract mismatch: expected {expected_coordinates}, "
                    f"got coordinates={coordinates}, metric={metric}"
                )

            flow_regime = _scalar_text(h5, "header/type").upper()
            if flow_regime != expected_flow_regime:
                raise PreparationError(
                    f"flow regime mismatch: expected {expected_flow_regime}, got {flow_regime}"
                )
            code_version = _scalar_text(h5, "header/version")
            n_step = _scalar_int(h5, "header/n_step")
            n_dump = _scalar_int(h5, "header/n_dump")
            if n_step <= 0 or n_dump <= 0:
                raise PreparationError(
                    f"evolved-snapshot counters must be positive, got n_step={n_step}, n_dump={n_dump}"
                )

            if "prims" not in h5 or not isinstance(h5["prims"], h5py.Dataset):
                raise PreparationError("required HDF5 dataset is missing: /prims")
            prims = h5["prims"]
            expected_shape = (*expected_grid, len(expected_primitives))
            if tuple(prims.shape) != expected_shape:
                raise PreparationError(
                    f"/prims shape mismatch: expected {expected_shape}, got {tuple(prims.shape)}"
                )
            if prims.dtype.kind != "f":
                raise PreparationError(f"/prims must have a floating dtype, got {prims.dtype}")
            primitive_dtype = str(prims.dtype)
            names = _primitive_names(h5)
            if tuple(names) != expected_primitives:
                raise PreparationError(
                    f"primitive channel order mismatch: expected {list(expected_primitives)}, got {names}"
                )
            if len(set(names)) != len(names):
                raise PreparationError("primitive channel names contain duplicates")

            header_grid = tuple(_scalar_int(h5, f"header/n{i}") for i in (1, 2, 3))
            if header_grid != expected_grid:
                raise PreparationError(
                    f"header grid mismatch: expected {expected_grid}, got {header_grid}"
                )
            n_prim = _scalar_int(h5, "header/n_prim")
            if n_prim != len(names):
                raise PreparationError(
                    f"/header/n_prim={n_prim} does not match {len(names)} channel names"
                )
    except OSError as exc:
        raise PreparationError(f"failed to read HDF5 structure: {exc}") from exc

    return {
        "time": {
            "valueCodeUnits": time_root,
            "sourceDataset": "/t",
            "headerAgreementDataset": "/header/t",
            "filenameParsingUsed": False,
        },
        "evolvedEvidence": {
            "positiveDatasetTime": True,
            "nStep": n_step,
            "nDump": n_dump,
            "classification": "evolved-snapshot-input",
        },
        "header": {
            "spin": spin,
            "spinDatasets": ["/header/a", "/header/geom/fmks/a"],
            "coordinates": coordinates,
            "metric": metric,
            "flowRegime": flow_regime,
            "codeVersion": code_version,
            "grid": list(header_grid),
        },
        "primitives": {
            "dataset": "/prims",
            "shape": list(expected_shape),
            "dtype": primitive_dtype,
            "channelNamesDataset": "/header/prim_names",
            "channels": names,
        },
    }


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=True, allow_nan=False) + "\n"
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _parse_grid(value: str) -> tuple[int, int, int]:
    try:
        parts = tuple(int(item.strip()) for item in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("grid must be n1,n2,n3") from exc
    if len(parts) != 3 or any(item <= 0 for item in parts):
        raise argparse.ArgumentTypeError("grid must contain three positive integers")
    return parts


def _parse_primitives(value: str) -> tuple[str, ...]:
    names = tuple(item.strip().upper() for item in value.split(",") if item.strip())
    if not names or len(set(names)) != len(names):
        raise argparse.ArgumentTypeError("primitive list must contain unique channel names")
    return names


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=SOURCE_URL)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--expected-size", type=int, default=PINNED_SIZE_BYTES)
    parser.add_argument("--expected-etag", default=PINNED_ETAG)
    parser.add_argument("--expected-sha256", default=PINNED_SHA256)
    parser.add_argument("--expected-spin", type=float, default=PINNED_SPIN)
    parser.add_argument("--expected-coordinates", default=PINNED_COORDINATES)
    parser.add_argument("--expected-grid", type=_parse_grid, default=PINNED_GRID)
    parser.add_argument(
        "--expected-primitives", type=_parse_primitives, default=PINNED_PRIMITIVES
    )
    parser.add_argument("--expected-flow-regime", default=PINNED_FLOW_REGIME)
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument(
        "--offline", action="store_true", help="Forbid HTTP and authenticate an existing cache."
    )
    parser.add_argument(
        "--replace-invalid-cache",
        action="store_true",
        help="Online only: replace an existing cache after it fails its length or SHA pin.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the plan without HTTP, HDF5 reads, downloads, or manifest writes.",
    )
    return parser.parse_args()


def _pin_origin(args: argparse.Namespace) -> str:
    official = (
        args.url == SOURCE_URL
        and args.expected_size == PINNED_SIZE_BYTES
        and args.expected_etag == PINNED_ETAG
        and args.expected_sha256 == PINNED_SHA256
        and args.expected_spin == PINNED_SPIN
        and args.expected_coordinates.upper() == PINNED_COORDINATES
        and tuple(args.expected_grid) == PINNED_GRID
        and tuple(args.expected_primitives) == PINNED_PRIMITIVES
        and args.expected_flow_regime.upper() == PINNED_FLOW_REGIME
    )
    return "built-in-official-object-pin-v1" if official else "caller-supplied-test-or-alternate-pin"


def _source_provenance(args: argparse.Namespace) -> dict[str, Any]:
    if _pin_origin(args) == "built-in-official-object-pin-v1":
        return {
            "name": SOURCE_NAME,
            "fileURL": SOURCE_URL,
            "directoryIndexURL": SOURCE_INDEX_URL,
            "projectURL": SOURCE_PROJECT_URL,
            "license": {
                "assertedByPreparer": True,
                "name": LICENSE_NAME,
                "url": LICENSE_URL,
                "upstreamDeclarationURL": LICENSE_DECLARATION_URL,
                "note": "Attribution and upstream citation requirements remain the user's responsibility.",
            },
        }
    return {
        "name": "caller-supplied test or alternate HDF5 fixture",
        "fileURL": args.url,
        "canonicalIllinoisFileURL": SOURCE_URL,
        "projectURL": None,
        "license": {
            "assertedByPreparer": False,
            "name": None,
            "url": None,
            "upstreamDeclarationURL": None,
            "note": "License is deliberately not inferred for a caller-supplied URL or object pin.",
        },
    }


def main() -> int:
    args = _args()
    try:
        _validate_url(args.url)
        expected_sha256 = args.expected_sha256.lower()
        _validate_pin(args.expected_size, args.expected_etag, expected_sha256)
        if not math.isfinite(args.expected_spin) or abs(args.expected_spin) > 1.0:
            raise PreparationError("--expected-spin must be finite and lie in [-1, 1]")
        if not math.isfinite(args.timeout) or args.timeout <= 0.0:
            raise PreparationError("--timeout must be positive and finite")
        coordinates = args.expected_coordinates.upper()
        flow_regime = args.expected_flow_regime.upper()
        if args.offline and args.replace_invalid_cache:
            raise PreparationError("--replace-invalid-cache cannot be used with --offline")

        cache = args.cache.expanduser().resolve()
        manifest_path = args.manifest.expanduser().resolve()
        download_part = cache.with_name(cache.name + ".part")
        if manifest_path in {cache, download_part}:
            raise PreparationError("--manifest must not alias the cache or its temporary download path")

        plan = {
            "status": "DRY-RUN",
            "networkAllowed": not args.offline,
            "networkUsed": False,
            "willWriteManifest": False,
            "cache": str(cache),
            "cacheExists": cache.is_file(),
            "manifest": str(manifest_path),
            "sourceURL": args.url,
            "source": _source_provenance(args),
            "pinOrigin": _pin_origin(args),
            "note": "dry-run performs no HTTP, HDF5 read, download, or output write",
        }
        if args.dry_run:
            print(json.dumps(plan, indent=2, sort_keys=True))
            return 0

        remote: dict[str, Any] | None = None
        disposition = "validated-existing-cache"
        if args.offline:
            artifact = _fingerprint_cache(cache, args.expected_size, expected_sha256)
        else:
            remote = _head(args.url, args.timeout, args.expected_size, args.expected_etag)
            if cache.is_file():
                try:
                    artifact = _fingerprint_cache(cache, args.expected_size, expected_sha256)
                except PreparationError:
                    if not args.replace_invalid_cache:
                        raise
                    _, artifact = _download(
                        args.url,
                        cache,
                        args.timeout,
                        args.expected_size,
                        args.expected_etag,
                        expected_sha256,
                    )
                    disposition = "replaced-invalid-cache-after-explicit-request"
            else:
                get_identity, artifact = _download(
                    args.url,
                    cache,
                    args.timeout,
                    args.expected_size,
                    args.expected_etag,
                    expected_sha256,
                )
                if get_identity["etag"] != remote["etag"]:
                    raise PreparationError("HEAD and GET ETags changed during the download")
                disposition = "downloaded-and-atomically-installed"

        hdf5 = _inspect_hdf5(
            cache,
            expected_spin=args.expected_spin,
            expected_coordinates=coordinates,
            expected_grid=tuple(args.expected_grid),
            expected_primitives=tuple(args.expected_primitives),
            expected_flow_regime=flow_regime,
        )
        h5py = _load_h5py()
        payload = {
            "schemaVersion": "blackhole.external-grmhd-fixture-evidence.v1",
            "status": "PASS-OFFLINE-CACHE" if args.offline else "PASS-ONLINE-VERIFIED",
            "scope": "external evolved-GRMHD HDF5 input preparation for RT-COV benchmarking",
            "benchmarkInputPrepared": True,
            "generatedAtUTC": datetime.now(timezone.utc).isoformat(),
            "source": _source_provenance(args),
            "remoteIdentity": {
                "pinOrigin": _pin_origin(args),
                "expected": {
                    "contentLength": args.expected_size,
                    "etag": args.expected_etag,
                    "sha256": expected_sha256,
                },
                "observedByLiveHEAD": remote,
                "checks": {
                    "cacheContentLengthMatchesPin": True,
                    "cacheSHA256MatchesPin": True,
                    "remoteContentLengthLiveVerified": remote is not None,
                    "remoteETagLiveVerified": remote is not None,
                    "offlineETagDisclosureIsPinOnly": remote is None,
                },
            },
            "artifact": {**artifact, "cacheDisposition": disposition},
            "hdf5": hdf5,
            "runtime": {
                "pythonExecutable": sys.executable,
                "pythonVersion": sys.version.split()[0],
                "h5pyVersion": h5py.__version__,
                "preparerSHA256": _sha256(Path(__file__).resolve()),
            },
            "claimLimits": [
                "This authenticates and classifies a benchmark input; it does not validate renderer equality.",
                "The snapshot contains dimensionless GRMHD primitives, not a physical-unit or electron-temperature closure.",
                "Offline mode does not make a fresh observation of the remote HTTP ETag.",
            ],
        }
        _write_json_atomic(manifest_path, payload)
        print(json.dumps(payload, indent=2, sort_keys=True))
        print(f"manifest={manifest_path}")
        return 0
    except PreparationError as exc:
        failure = {"status": "FAIL", "error": str(exc)}
        print(json.dumps(failure, indent=2, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
