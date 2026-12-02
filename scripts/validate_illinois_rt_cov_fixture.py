#!/usr/bin/env python3
"""Network-free regression test for prepare_illinois_rt_cov_fixture.py."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PREPARER = ROOT / "Blackhole/scripts/prepare_illinois_rt_cov_fixture.py"
DEFAULT_OUT = Path("/private/tmp/bh_illinois_rt_cov_fixture_validation")
ETAG = '"tiny-fixture-v1"'


def _load_hdf5_modules() -> tuple[object, object]:
    try:
        import h5py  # type: ignore
        import numpy  # type: ignore

        return h5py, numpy
    except (ImportError, ModuleNotFoundError):
        if os.environ.get("BH_H5PY_VALIDATOR_REEXEC") != "1":
            candidates = []
            if os.environ.get("BH_PYTHON"):
                candidates.append(Path(os.environ["BH_PYTHON"]).expanduser())
            candidates.append(Path.home() / "opt/anaconda3/bin/python3")
            for candidate in candidates:
                if not candidate.is_file() or not os.access(candidate, os.X_OK):
                    continue
                probe = subprocess.run(
                    [str(candidate), "-c", "import h5py, numpy"],
                    text=True,
                    capture_output=True,
                    check=False,
                )
                if probe.returncode == 0:
                    env = os.environ.copy()
                    env["BH_H5PY_VALIDATOR_REEXEC"] = "1"
                    os.execve(
                        str(candidate),
                        [str(candidate), str(Path(__file__).resolve()), *sys.argv[1:]],
                        env,
                    )
        raise RuntimeError(
            "validator requires h5py and numpy; set BH_PYTHON to a compatible Python"
        )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _write_fixture(path: Path, *, include_time: bool = True, header_time: float = 1234.5) -> None:
    h5py, np = _load_hdf5_modules()
    primitives = np.arange(4 * 3 * 2 * 8, dtype=np.float32).reshape(4, 3, 2, 8)
    with h5py.File(path, "w") as h5:
        if include_time:
            h5.create_dataset("t", data=1234.5)
        h5.create_dataset("prims", data=primitives)
        header = h5.create_group("header")
        header.create_dataset("t", data=header_time)
        header.create_dataset("a", data=0.5)
        header.create_dataset("coordinates", data=np.bytes_("FMKS"))
        header.create_dataset("metric", data=np.bytes_("FMKS"))
        header.create_dataset("type", data=np.bytes_("SANE"))
        header.create_dataset("version", data=np.bytes_("KHARMA-TEST"))
        header.create_dataset("n1", data=4)
        header.create_dataset("n2", data=3)
        header.create_dataset("n3", data=2)
        header.create_dataset("n_prim", data=8)
        header.create_dataset("n_step", data=42)
        header.create_dataset("n_dump", data=7)
        header.create_dataset(
            "prim_names",
            data=np.asarray([b"RHO", b"UU", b"U1", b"U2", b"U3", b"B1", b"B2", b"B3"]),
        )
        fmks = header.create_group("geom").create_group("fmks")
        fmks.create_dataset("a", data=0.5)


class _FixtureHandler(BaseHTTPRequestHandler):
    fixture: Path
    etag: str

    def _headers(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/x-hdf5")
        self.send_header("Content-Length", str(self.fixture.stat().st_size))
        self.send_header("ETag", self.etag)
        self.send_header("Last-Modified", "Tue, 21 Jul 2026 00:00:00 GMT")
        self.end_headers()

    def do_HEAD(self) -> None:  # noqa: N802
        self._headers()

    def do_GET(self) -> None:  # noqa: N802
        self._headers()
        with self.fixture.open("rb") as handle:
            shutil.copyfileobj(handle, self.wfile)

    def log_message(self, format: str, *args: object) -> None:
        del format, args


def _run(
    *,
    url: str,
    cache: Path,
    manifest: Path,
    source: Path,
    extra: list[str] | None = None,
) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        str(PREPARER),
        "--url",
        url,
        "--cache",
        str(cache),
        "--manifest",
        str(manifest),
        "--expected-size",
        str(source.stat().st_size),
        "--expected-etag",
        ETAG,
        "--expected-sha256",
        _sha256(source),
        "--expected-grid",
        "4,3,2",
        "--timeout",
        "5",
    ]
    if extra:
        command.extend(extra)
    env = os.environ.copy()
    env["BH_PYTHON"] = sys.executable
    return subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )


def _official_dry_run(manifest: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(PREPARER),
            "--dry-run",
            "--manifest",
            str(manifest),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def main() -> int:
    out = Path(os.environ.get("BH_ILLINOIS_FIXTURE_VALIDATION_OUT", DEFAULT_OUT)).resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    fixture = out / "torus.out0.99999.h5"
    _write_fixture(fixture)

    _FixtureHandler.fixture = fixture
    _FixtureHandler.etag = ETAG
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/torus.out0.99999.h5"
    cache = out / "cache/snapshot.h5"
    online_manifest = out / "online.json"
    online = _run(
        url=url, cache=cache, manifest=online_manifest, source=fixture
    )
    wrong_etag = _run(
        url=url,
        cache=cache,
        manifest=out / "wrong_etag.json",
        source=fixture,
        extra=["--expected-etag", '"wrong-etag"'],
    )
    server.shutdown()
    server.server_close()
    thread.join(timeout=5.0)

    online_payload = (
        json.loads(online_manifest.read_text(encoding="utf-8"))
        if online_manifest.is_file()
        else {}
    )
    offline_manifest = out / "offline.json"
    offline = _run(
        url=url,
        cache=cache,
        manifest=offline_manifest,
        source=fixture,
        extra=["--offline"],
    )
    offline_payload = (
        json.loads(offline_manifest.read_text(encoding="utf-8"))
        if offline_manifest.is_file()
        else {}
    )

    dry_manifest = out / "dry_run_must_not_exist.json"
    dry = _run(
        url="http://127.0.0.1:1/unreachable.h5",
        cache=out / "missing-cache.h5",
        manifest=dry_manifest,
        source=fixture,
        extra=["--dry-run"],
    )
    official_dry_manifest = out / "official_dry_run_must_not_exist.json"
    official_dry = _official_dry_run(official_dry_manifest)
    official_dry_payload = json.loads(official_dry.stdout) if official_dry.returncode == 0 else {}

    bad_cache = out / "cache/corrupt.h5"
    bad_cache.write_bytes(fixture.read_bytes()[:-1] + b"X")
    corrupt_manifest = out / "corrupt_must_not_exist.json"
    corrupt = _run(
        url=url,
        cache=bad_cache,
        manifest=corrupt_manifest,
        source=fixture,
        extra=["--offline"],
    )

    missing_time = out / "missing-time.h5"
    _write_fixture(missing_time, include_time=False)
    missing_time_manifest = out / "missing_time_must_not_exist.json"
    missing_time_result = _run(
        url=url,
        cache=missing_time,
        manifest=missing_time_manifest,
        source=missing_time,
        extra=["--offline"],
    )

    inconsistent_time = out / "inconsistent-time.h5"
    _write_fixture(inconsistent_time, header_time=1235.5)
    inconsistent_manifest = out / "inconsistent_time_must_not_exist.json"
    inconsistent_result = _run(
        url=url,
        cache=inconsistent_time,
        manifest=inconsistent_manifest,
        source=inconsistent_time,
        extra=["--offline"],
    )

    wrong_spin_manifest = out / "wrong_spin_must_not_exist.json"
    wrong_spin = _run(
        url=url,
        cache=cache,
        manifest=wrong_spin_manifest,
        source=fixture,
        extra=["--offline", "--expected-spin", "0.6"],
    )
    cache_before_alias_probe = _sha256(cache)
    alias_manifest = _run(
        url=url,
        cache=cache,
        manifest=cache,
        source=fixture,
        extra=["--offline"],
    )

    online_hdf5 = online_payload.get("hdf5", {})
    online_time = online_hdf5.get("time", {}) if isinstance(online_hdf5, dict) else {}
    online_remote = online_payload.get("remoteIdentity", {})
    online_checks = online_remote.get("checks", {}) if isinstance(online_remote, dict) else {}
    offline_remote = offline_payload.get("remoteIdentity", {})
    offline_checks = offline_remote.get("checks", {}) if isinstance(offline_remote, dict) else {}
    source_info = online_payload.get("source", {})
    license_info = source_info.get("license", {}) if isinstance(source_info, dict) else {}
    primitives = online_hdf5.get("primitives", {}) if isinstance(online_hdf5, dict) else {}
    checks = {
        "onlinePreparationPassed": online.returncode == 0 and online_payload.get("status") == "PASS-ONLINE-VERIFIED",
        "downloadedCacheMatchesFixture": cache.is_file() and _sha256(cache) == _sha256(fixture),
        "contentLengthETagAndSHAAllBound": (
            online_remote.get("expected", {}).get("contentLength") == fixture.stat().st_size
            and online_remote.get("expected", {}).get("etag") == ETAG
            and online_remote.get("expected", {}).get("sha256") == _sha256(fixture)
            and online_checks.get("remoteContentLengthLiveVerified") is True
            and online_checks.get("remoteETagLiveVerified") is True
        ),
        "timeComesOnlyFromHDF5": (
            online_time.get("valueCodeUnits") == 1234.5
            and online_time.get("sourceDataset") == "/t"
            and online_time.get("filenameParsingUsed") is False
        ),
        "spinCoordinatesShapeAndChannelsInspected": (
            online_hdf5.get("header", {}).get("spin") == 0.5
            and online_hdf5.get("header", {}).get("coordinates") == "FMKS"
            and primitives.get("shape") == [4, 3, 2, 8]
            and primitives.get("channels") == ["RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3"]
        ),
        "callerSuppliedSourceIsNotMisattributed": (
            source_info.get("fileURL") == url
            and license_info.get("assertedByPreparer") is False
            and license_info.get("name") is None
        ),
        "officialSourceAndLicenseDisclosedInDryRun": (
            official_dry.returncode == 0
            and not official_dry_manifest.exists()
            and official_dry_payload.get("source", {}).get("fileURL")
            == "https://thz.astro.illinois.edu/v3_grmhd/SANE/a+0.5/288x128x128/torus.out0.05000.h5"
            and official_dry_payload.get("source", {}).get("license", {}).get("assertedByPreparer")
            is True
            and official_dry_payload.get("source", {}).get("license", {}).get("name")
            == "Creative Commons Attribution 4.0 International"
            and official_dry_payload.get("source", {}).get("license", {}).get("url")
            == "https://creativecommons.org/licenses/by/4.0/"
        ),
        "offlineCachePassedWithoutServer": (
            offline.returncode == 0
            and offline_payload.get("status") == "PASS-OFFLINE-CACHE"
            and offline_remote.get("observedByLiveHEAD") is None
            and offline_checks.get("offlineETagDisclosureIsPinOnly") is True
            and offline_checks.get("remoteETagLiveVerified") is False
        ),
        "dryRunDidNoNetworkOrWrites": (
            dry.returncode == 0
            and not dry_manifest.exists()
            and json.loads(dry.stdout).get("networkUsed") is False
        ),
        "wrongRemoteETagFailsClosed": wrong_etag.returncode == 2 and not (out / "wrong_etag.json").exists(),
        "corruptCacheFailsClosed": corrupt.returncode == 2 and not corrupt_manifest.exists(),
        "missingRootTimeFailsClosed": missing_time_result.returncode == 2 and not missing_time_manifest.exists(),
        "inconsistentHeaderTimeFailsClosed": inconsistent_result.returncode == 2 and not inconsistent_manifest.exists(),
        "wrongSpinFailsClosed": wrong_spin.returncode == 2 and not wrong_spin_manifest.exists(),
        "manifestCannotOverwriteCache": (
            alias_manifest.returncode == 2
            and cache.is_file()
            and _sha256(cache) == cache_before_alias_probe
        ),
    }
    failures = [name for name, passed in checks.items() if not passed]
    report = {
        "status": "PASS" if not failures else "FAIL",
        "scope": "network-free synthetic HDF5 and loopback HTTP regression",
        "checks": checks,
        "failures": failures,
        "onlineManifest": str(online_manifest),
        "offlineManifest": str(offline_manifest),
        "preparerSHA256": _sha256(PREPARER),
        "diagnostics": {
            "onlineStderr": online.stderr[-2000:],
            "wrongETagStderr": wrong_etag.stderr[-2000:],
            "corruptStderr": corrupt.stderr[-2000:],
            "missingTimeStderr": missing_time_result.stderr[-2000:],
            "inconsistentTimeStderr": inconsistent_result.stderr[-2000:],
            "wrongSpinStderr": wrong_spin.stderr[-2000:],
            "aliasManifestStderr": alias_manifest.stderr[-2000:],
        },
    }
    report_path = out / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
