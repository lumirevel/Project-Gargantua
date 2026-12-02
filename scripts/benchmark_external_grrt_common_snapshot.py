#!/usr/bin/env python3
"""Run a provenance-locked IPOLE/Blacklight common-snapshot GRRT diagnostic.

This harness executes the public Illinois/KHARMA SANE a=+0.5 snapshot with
pinned IPOLE and Blacklight binaries under a deliberately narrow common
configuration.  It is an *external-code diagnostic*, not a production-renderer
promotion gate.

The image orientation is fixed from source storage conventions before any
comparison is evaluated:

* IPOLE stores ``image[i * ny + j]`` and writes HDF5 as ``[i, j]``, where
  ``i`` is camera-horizontal and ``j`` is camera-vertical/north.
* Blacklight maps ``m1`` to horizontal ``u``, ``m2`` to vertical ``v``, and
  writes NPY/NPZ as ``[m2, m1]``.

Consequently the sole declared comparison is ``ipole_unpol.T`` against
``blacklight_I_nu``.  No rotation/reflection search is performed.

Important coefficient disclosure: in pinned IPOLE, unpolarized thermal
transport sets ``dexter_fit = 2`` (the Leung+ fit) regardless of whether
``emission_type`` requested Pandya or Dexter.  This harness therefore labels
the scalar IPOLE lane "Leung-effective".  A full polarized Dexter run is made
as a separate coefficient/solver diagnostic and is never compared as scalar
equality against Blacklight.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Iterable

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from validate_blacklight_checkpoint_framing import (
    parse_checkpoint_pair,
    run_checkpoint_mutation_controls,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_external_grrt_common_snapshot")
DEFAULT_SNAPSHOT = Path("/private/tmp/blackhole_external_grmhd_v3/torus.out0.05000.h5")
DEFAULT_IPOLE_ARCHIVE = Path(
    "/private/tmp/bh_reference_pins/"
    "ipole-7f7a482cf91125aeeeb9c431485bba680e8941d7.tar.gz"
)
DEFAULT_BLACKLIGHT_ARCHIVE = Path("/private/tmp/bh_rt_ext_scout/blacklight.tar.gz")
DEFAULT_IPOLE_EXE = Path("/private/tmp/blackhole_external_grmhd_v3/ipole_build/ipole")
DEFAULT_BLACKLIGHT_EXE = Path(
    "/private/tmp/bh_rt_ext_scout/"
    "blacklight-a7c721529d45a767ae51b9b965ebb93483fd1995/bin/blacklight"
)

IPOLE_COMMIT = "7f7a482cf91125aeeeb9c431485bba680e8941d7"
BLACKLIGHT_COMMIT = "a7c721529d45a767ae51b9b965ebb93483fd1995"

EXPECTED = {
    "snapshotSha256": "80c258fbdae757409179b5dfcdb216ad33b9fc6d50866f441b36f08e950dc7ba",
    "snapshotSizeBytes": 151038200,
    "ipoleArchiveSha256": "ad91d68f7fdbf5be89d393f2c8db964e43f3b0849bdd2b166be94ddacf9e6527",
    "blacklightArchiveSha256": "d5643533025b97209b83287bd7e4ca04652f0eabea2056f2143f4396f5c7eee0",
    "ipoleExecutableSha256": "11ab0c93de31acbe21a5651dd37fd60a917cb2dfbe007653fd1b36a986dceba5",
    "blacklightExecutableSha256": "2a8637bfbee075da3540bcd6f4d012502ece761014f259f23895d99d2fd6c0bc",
    "ipoleImageId": "sha256:4996006a8dbd8cf2e7134578ea401dd074ee8136f01c97c7479cab089500f2d4",
    "blacklightImageId": "sha256:388c574685896bff29791f3801cf134499412097b66be7c68698ec3a88897238",
    "ipolePackageInventorySha256": "7e258b817bd0579b8fe1e2e4854f0f4a35a249a1247121629cdf86d241e5a176",
    "blacklightPackageInventorySha256": "00fd5bcb25a504d663c9de75919b50beb63475dec8ff5a285d6fada6131de00a",
}

IPOLE_SOURCE_HASHES = {
    "src/model_geodesics.c": "88d8436cce7e541be689dc1dff60835bc1d69b444293056a923e7ac5d6c047cd",
    "src/model_tetrads.c": "20048337bd6145448aefdd7a11b47acb9b75df906adb0bffde416d669d98d910",
    "src/main.c": "3792f48f1ddd3cd944ef0b2ab6fb6d6738eece91bed80fa28dbc38fb894a71d1",
    "src/io.c": "b4e58cb94f4a0094184982db7b26f310ec97f3f00e977d4c289c406a662e4def",
    "src/model_radiation.c": "28ef301c0966ba944e859fc70c838713a56650bffd84cbdb5723098014adf9ec",
    "src/constants.h": "c22778d2278f55509c0462b9352d83da6b4fa6bcdebd95aeda29d600fcbe11b1",
    "model/iharm/model.c": "2b6765ee3bfd439ec24a090dd27a79ad109f30540d1d84acc319906cfb26ff7c",
}

BLACKLIGHT_SOURCE_HASHES = {
    "src/geodesic_integrator/camera.cpp": "90a403c9a023fed4a09eafbfa793ef01646422b0d092c8d34aab27dd4c98391d",
    "src/geodesic_integrator/geodesic_checkpoint.cpp": "7363e7043348adc747c445d5587bbad339da85904b964a0af0db26123180fb31",
    "src/geodesic_integrator/geodesic_integrator.cpp": "ecd7c95e5975fcb6b5fb62eff8788264b0033aaf23636c1bff7782bab209c29f",
    "src/input_reader/input_reader.cpp": "32f37e265d85402e7994467235a997d1e7e7c0904d21e1ae0861afe19f639fcd",
    "src/output_writer/numpy_format.cpp": "b4540f4f095caf79de56b46af8864039eceb7671616e029b8caaf5beca1f379f",
    "src/output_writer/output_writer.cpp": "e7d201192e52e7b8096401f65c0279ff272770f039c5729fe4a4c4ebf069afb6",
    "src/radiation_integrator/sample_checkpoint.cpp": "4c328f541b2822e50bf1b365fa328bf8c2b3d95f672771f66283bf13761ce859",
    "src/radiation_integrator/radiation_integrator.cpp": "12e317bd6aed92b477b7dc8b07916683522ca72817f62d7d91dd228cfad1faca",
    "src/radiation_integrator/simulation_sampling.cpp": "88f5113d3b2d7fe96283d2c3d734f5fa15e9f383deba809e9dec0fee8859d2d3",
    "src/radiation_integrator/simulation_coefficients.cpp": "849396e42e9f748ccde1b23b93a5c41807c70ecc63f6885405207c1ac568088c",
    "src/radiation_integrator/unpolarized.cpp": "885a4b7716f4680e5faffd1b3eb431620e415794a1548b0109aab65da4397150",
    "src/blacklight.hpp": "77dc3faeb67c91401097deb48edd8b27780e68eb970e608019bd50cde933644f",
    "src/utils/array.cpp": "5c1ff23256fc930b54751e0950e717ef2fea13ceb540bad40f02e746238b371c",
    "src/utils/array.hpp": "f63c34c08d5950bd66dfb54a5ebd5316c813ee2f5424e55586c364b03ddc9445",
    "src/utils/file_io.cpp": "5a36ceca3c36babb58c3d0bd1dca74089cd95bcd0affab40c926dbb30f22363f",
    "src/utils/file_io.hpp": "f217686353757f0f6b1df715e71d21d17c9bd634a91b730141642857aa792183",
}

# Common physical configuration.  IPOLE's historical constants require the
# slightly different solar-mass number below to equal Blacklight's r_g.
BLACKLIGHT_MASS_MSUN = 6.2e9
IPOLE_MASS_MSUN = 6198253350.121601
M_UNIT_G = 1.0e25
RHO_UNIT_CGS = 1.3032095289704872e-20
B_UNIT_GAUSS = 12.132009964984707
FREQUENCY_HZ = 2.3e11
DISTANCE_PC = 16.9e6
CAMERA_R_M = 1000.0
CAMERA_THETA_DEG = 17.0
CAMERA_PHI_DEG = 0.0
CAMERA_WIDTH_M = 40.0
R_LOW = 1.0
R_HIGH = 20.0
BETA_CRIT = 1.0
SIGMA_CUT = 1.0
THREADS = 4
RAY_MAX_STEPS = 16000
SNAPSHOT_GAMMA = 1.333333
ION_GAMMA = 1.6666666666666667
ELECTRON_GAMMA = 1.3333333333333333

# These are screening targets written into the harness, not blinded
# publication thresholds: exploratory 16x16 outputs existed before this file.
SCREENING_LIMITS = {
    "maxIntensityNMSEIpolReference": 0.02,
    "maxTauNMSEIpolReference": 0.02,
    "maxFluxRelativeDifferenceIpolReference": 0.10,
    "minIntensityPearsonCorrelation": 0.99,
}

IPOLE_IMAGE = "ipole-probe-env:7f7a482"
BLACKLIGHT_IMAGE = "blacklight-probe-env:a7c721"
CONTAINER_PLATFORM = "linux/arm64"
IPOLE_BUILD_NOTES = "external_v3"
IPOLE_BUILD_CFLAGS = (
    "-std=gnu99 -O3 -march=native -mtune=native "
    "-fopenmp -funroll-loops"
)


def _load_numeric_modules() -> tuple[Any, Any]:
    try:
        import h5py  # type: ignore
        import numpy  # type: ignore

        return h5py, numpy
    except (ImportError, ModuleNotFoundError):
        if os.environ.get("BH_EXTERNAL_GRRT_REEXEC") != "1":
            candidates: list[Path] = []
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
                    env["BH_EXTERNAL_GRRT_REEXEC"] = "1"
                    os.execve(
                        str(candidate),
                        [str(candidate), str(Path(__file__).resolve()), *sys.argv[1:]],
                        env,
                    )
        raise RuntimeError(
            "benchmark requires h5py and numpy; set BH_PYTHON to a compatible Python"
        )


h5py, np = _load_numeric_modules()


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def capture_file_identity(path: Path) -> dict[str, Any]:
    """Hash one resolved regular file while proving its stat did not change."""

    resolved = path.expanduser().resolve(strict=True)
    before = resolved.stat()
    require(resolved.is_file(), f"identity input is not a regular file: {resolved}")
    digest = sha256_file(resolved)
    after = resolved.stat()
    stat_fields = (
        "st_dev",
        "st_ino",
        "st_mode",
        "st_size",
        "st_mtime_ns",
        "st_ctime_ns",
    )
    require(
        all(getattr(before, field) == getattr(after, field) for field in stat_fields),
        f"file changed while hashing: {resolved}",
    )
    return {
        "path": str(resolved),
        "sha256": digest,
        "sizeBytes": after.st_size,
        "stat": {
            "device": after.st_dev,
            "inode": after.st_ino,
            "mode": after.st_mode,
            "mtimeNs": after.st_mtime_ns,
            "ctimeNs": after.st_ctime_ns,
        },
    }


def require_file_identities_unchanged(
    before: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    after = {
        label: capture_file_identity(Path(identity["path"]))
        for label, identity in sorted(before.items())
    }
    require(after == before, "one or more runtime identity inputs changed")
    return after


def canonical_json(payload: Any) -> bytes:
    return (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def write_json(path: Path, payload: Any) -> None:
    path.write_bytes(json.dumps(payload, indent=2, sort_keys=True).encode("utf-8") + b"\n")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def relative_difference(value: float, reference: float) -> float:
    if reference == 0.0:
        return 0.0 if value == 0.0 else math.inf
    return abs(value - reference) / abs(reference)


def find_tar_member(archive: Path, suffix: str) -> tuple[str, bytes]:
    with tarfile.open(archive, "r:gz") as bundle:
        matches = [member for member in bundle.getmembers() if member.isfile() and member.name.endswith(suffix)]
        require(len(matches) == 1, f"archive {archive} must contain exactly one *{suffix}, found {len(matches)}")
        extracted = bundle.extractfile(matches[0])
        require(extracted is not None, f"could not read {matches[0].name}")
        return matches[0].name, extracted.read()


def source_manifest(archive: Path, expected_hashes: dict[str, str]) -> tuple[dict[str, Any], dict[str, str]]:
    manifest: dict[str, Any] = {}
    texts: dict[str, str] = {}
    for suffix, expected_hash in sorted(expected_hashes.items()):
        member, payload = find_tar_member(archive, "/" + suffix)
        observed = sha256_bytes(payload)
        require(observed == expected_hash, f"source provenance mismatch for {suffix}: {observed}")
        manifest[suffix] = {
            "archiveMember": member,
            "sha256": observed,
            "sizeBytes": len(payload),
        }
        texts[suffix] = payload.decode("utf-8")
    return manifest, texts


def source_hash_mutation_control(
    archive: Path,
    expected_hashes: dict[str, str],
    *,
    target: str,
) -> dict[str, Any]:
    """Prove the source ledger rejects a one-nibble checkpoint-source mutation."""

    require(target in expected_hashes, f"source-hash mutation target is not pinned: {target}")
    mutated_hashes = dict(expected_hashes)
    expected = mutated_hashes[target]
    mutated_hashes[target] = ("0" if expected[0] != "0" else "1") + expected[1:]
    detected = False
    error = ""
    try:
        source_manifest(archive, mutated_hashes)
    except RuntimeError as caught:
        detected = True
        error = str(caught)
    require(detected, "checkpoint source-hash mutation was not detected")
    return {
        "checkpoint_source_hash_mismatch_detected": detected,
        "target": target,
        "expectedSha256": expected,
        "mutatedExpectedSha256": mutated_hashes[target],
        "detectorError": error,
    }


def blacklight_checkpoint_source_evidence(
    blacklight_text: dict[str, str],
) -> dict[str, Any]:
    return {
        "externalSourcePatched": False,
        "geodesicWriteOrder": excerpt(
            blacklight_text["src/geodesic_integrator/geodesic_checkpoint.cpp"],
            "WriteBinary(&checkpoint_stream, cam_x, 4);",
            "WriteBinary(&checkpoint_stream, sample_len[0]);",
        ),
        "geodesicSaveGate": excerpt(
            blacklight_text["src/geodesic_integrator/geodesic_integrator.cpp"],
            "if (checkpoint_geodesic_save)",
            "SaveGeodesics();",
        ),
        "sampleWriteOrder": excerpt(
            blacklight_text["src/radiation_integrator/sample_checkpoint.cpp"],
            "WriteBinary(&checkpoint_stream, sample_inds[0]);",
            "WriteBinary(&checkpoint_stream, sample_fallback[0]);",
        ),
        "sampleSaveGate": excerpt(
            blacklight_text["src/radiation_integrator/radiation_integrator.cpp"],
            "if (checkpoint_sample_save)",
            "SaveSampling();",
        ),
        "nativeArrayFraming": excerpt(
            blacklight_text["src/utils/file_io.cpp"],
            "template<typename type> void WriteBinary(std::ofstream *p_stream, const Array<type> &array)",
            "p_stream->write(data_pointer, data_size);",
        ),
        "nativeArrayReadOrder": excerpt(
            blacklight_text["src/utils/file_io.cpp"],
            "template<typename type> void ReadBinary(std::ifstream *p_stream, Array<type> *p_array)",
            "p_stream->read(data_pointer, data_size);",
        ),
        "samplingArrayShapes": excerpt(
            blacklight_text["src/radiation_integrator/simulation_sampling.cpp"],
            "int num_interp_inds = 4;",
            "sample_fallback[adaptive_level].Allocate(num_pix, geodesic_num_steps[adaptive_level]);",
        ),
        "inputKeys": excerpt(
            blacklight_text["src/input_reader/input_reader.cpp"],
            'else if (key == "checkpoint_geodesic_save")',
            'else if (key == "checkpoint_sample_file")',
        ),
        "diagnosticOutputSwitches": excerpt(
            blacklight_text["src/output_writer/numpy_format.cpp"],
            "if (image_lambda)",
            'data_lengths[array_offset], "tau", &local_header_buffers[array_offset]);',
        ),
    }


def excerpt(text: str, start_marker: str, end_marker: str | None = None, line_count: int = 12) -> dict[str, Any]:
    lines = text.splitlines()
    starts = [index for index, line in enumerate(lines) if start_marker in line]
    require(len(starts) >= 1, f"source marker not found: {start_marker}")
    start = starts[0]
    if end_marker is not None:
        ends = [index for index in range(start, len(lines)) if end_marker in lines[index]]
        require(len(ends) >= 1, f"source end marker not found: {end_marker}")
        end = ends[0] + 1
    else:
        end = min(len(lines), start + line_count)
    selected = "\n".join(lines[start:end])
    return {
        "startLine": start + 1,
        "endLine": end,
        "text": selected,
        "excerptSha256": sha256_bytes((selected + "\n").encode("utf-8")),
    }


def inspect_snapshot(path: Path) -> dict[str, Any]:
    with h5py.File(path, "r") as handle:
        prims = handle["prims"]
        channels = [
            item.decode("utf-8") if isinstance(item, bytes) else str(item)
            for item in handle["header/prim_names"][()]
        ]
        coordinates_raw = handle["header/coordinates"][()]
        metric_raw = handle["header/metric"][()]
        type_raw = handle["header/type"][()]
        version_raw = handle["header/version"][()]
        decode = lambda value: value.decode("utf-8") if isinstance(value, bytes) else str(value)
        payload = {
            "shape": list(prims.shape),
            "dtype": str(prims.dtype),
            "channels": channels,
            "spin": float(handle["header/a"][()]),
            "fmksSpin": float(handle["header/geom/fmks/a"][()]),
            "coordinates": decode(coordinates_raw),
            "metric": decode(metric_raw),
            "flowRegime": decode(type_raw),
            "codeVersion": decode(version_raw),
            "time": float(handle["t"][()]),
            "headerTime": float(handle["header/t"][()]),
            "nStep": int(handle["header/n_step"][()]),
            "nDump": int(handle["header/n_dump"][()]),
            "gamma": float(handle["header/gam"][()]),
            "gammaAlias": float(handle["header/gamma"][()]),
        }
    require(payload["shape"] == [288, 128, 128, 8], f"unexpected snapshot shape {payload['shape']}")
    require(payload["dtype"] == "float32", f"unexpected primitive dtype {payload['dtype']}")
    require(payload["channels"] == ["RHO", "UU", "U1", "U2", "U3", "B1", "B2", "B3"], "unexpected primitive channels")
    require(payload["spin"] == 0.5 and payload["fmksSpin"] == 0.5, "snapshot spin mismatch")
    require(payload["coordinates"] == "FMKS" and payload["metric"] == "FMKS", "snapshot coordinates mismatch")
    require(payload["flowRegime"] == "SANE", "snapshot is not SANE")
    require(payload["time"] > 0.0 and payload["time"] == payload["headerTime"], "snapshot time mismatch")
    require(payload["nStep"] > 0 and payload["nDump"] == 5000, "snapshot is not the pinned evolved dump")
    require(
        payload["gamma"] == SNAPSHOT_GAMMA and payload["gammaAlias"] == SNAPSHOT_GAMMA,
        "snapshot adiabatic-index closure mismatch",
    )
    return payload


def run_checked(command: list[str], *, stdout_path: Path | None = None, stderr_path: Path | None = None) -> dict[str, Any]:
    started = time.monotonic()
    completed = subprocess.run(command, text=False, capture_output=True, check=False)
    elapsed = time.monotonic() - started
    if stdout_path is not None:
        stdout_path.write_bytes(completed.stdout)
    if stderr_path is not None:
        stderr_path.write_bytes(completed.stderr)
    record = {
        "argv": command,
        "returnCode": completed.returncode,
        "elapsedSeconds": elapsed,
        "stdoutSha256": sha256_bytes(completed.stdout),
        "stderrSha256": sha256_bytes(completed.stderr),
        "stdoutBytes": len(completed.stdout),
        "stderrBytes": len(completed.stderr),
    }
    if completed.returncode != 0:
        stderr_tail = completed.stderr.decode("utf-8", errors="replace")[-4000:]
        raise RuntimeError(f"command failed ({completed.returncode}): {command}\n{stderr_tail}")
    record["stdout"] = completed.stdout
    record["stderr"] = completed.stderr
    return record


def public_run_record(record: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key not in {"stdout", "stderr"}}


def inspect_container(
    *, image: str, expected_id: str, expected_packages_sha: str, executable: Path,
    label: str, provenance_dir: Path,
) -> dict[str, Any]:
    inspect = run_checked(["docker", "image", "inspect", image])
    raw = inspect["stdout"]
    (provenance_dir / f"{label}_image_inspect.json").write_bytes(raw)
    parsed = json.loads(raw)
    require(isinstance(parsed, list) and len(parsed) == 1, f"unexpected docker inspect result for {image}")
    image_info = parsed[0]
    require(image_info.get("Id") == expected_id, f"container image provenance mismatch for {image}: {image_info.get('Id')}")
    require(image_info.get("Os") == "linux" and image_info.get("Architecture") == "arm64", f"unexpected platform for {image}")
    exact_image_id = str(image_info["Id"])

    packages = run_checked(
        ["docker", "run", "--rm", "--network", "none", "--platform", CONTAINER_PLATFORM,
         exact_image_id, "dpkg-query", "-W", "-f=${binary:Package}=${Version}\\n"]
    )
    package_lines = sorted(packages["stdout"].decode("utf-8").splitlines())
    package_payload = ("\n".join(package_lines) + "\n").encode("utf-8")
    package_hash = sha256_bytes(package_payload)
    (provenance_dir / f"{label}_packages.txt").write_bytes(package_payload)
    require(package_hash == expected_packages_sha, f"package provenance mismatch for {image}: {package_hash}")

    runtime_probe = run_checked(
        ["docker", "run", "--rm", "--network", "none", "--platform", CONTAINER_PLATFORM,
         "-v", f"{executable.resolve()}:/opt/reference-executable:ro", exact_image_id, "sh", "-lc",
         "sha256sum /opt/reference-executable; file /opt/reference-executable; ldd /opt/reference-executable; "
         "gcc --version | head -1; g++ --version | head -1"],
        stdout_path=provenance_dir / f"{label}_runtime_probe.stdout",
        stderr_path=provenance_dir / f"{label}_runtime_probe.stderr",
    )
    return {
        "tag": image,
        "id": exact_image_id,
        "contentAddressedRuntimeReference": exact_image_id,
        "created": image_info.get("Created"),
        "os": image_info.get("Os"),
        "architecture": image_info.get("Architecture"),
        "packageCount": len(package_lines),
        "packageInventorySha256": package_hash,
        "runtimeProbe": public_run_record(runtime_probe),
        "inspectSha256": sha256_bytes(raw),
    }


def attest_blacklight_checkpoint_abi(
    *, image: str, provenance_dir: Path,
) -> dict[str, Any]:
    """Measure the native C++ ABI used by pristine checkpoint serialization."""

    source_path = provenance_dir / "blacklight_checkpoint_abi_probe.cpp"
    stdout_path = provenance_dir / "blacklight_checkpoint_abi_probe.stdout"
    stderr_path = provenance_dir / "blacklight_checkpoint_abi_probe.stderr"
    source_path.write_text(
        """#include <cstdint>
#include <cstring>
#include <iostream>
int main() {
  std::uint32_t marker = 0x01020304u;
  unsigned char bytes[sizeof(marker)] = {};
  std::memcpy(bytes, &marker, sizeof(marker));
  const char *endianness =
      bytes[0] == 0x04 ? "little" : (bytes[0] == 0x01 ? "big" : "unknown");
  std::cout << "{\\\"intBytes\\\":" << sizeof(int)
            << ",\\\"doubleBytes\\\":" << sizeof(double)
            << ",\\\"boolBytes\\\":" << sizeof(bool)
            << ",\\\"endianness\\\":\\\"" << endianness << "\\\"}\\n";
  return 0;
}
""",
        encoding="utf-8",
    )
    command = [
        "docker", "run", "--rm", "--network", "none", "--read-only",
        "--security-opt", "no-new-privileges", "--platform", CONTAINER_PLATFORM,
        "--tmpfs", "/tmp:rw,exec,nosuid,nodev,size=64m",
        "-v", f"{source_path.resolve()}:/work/abi_probe.cpp:ro",
        "--workdir", "/work", image, "sh", "-lc",
        "g++ -std=c++17 -O2 /work/abi_probe.cpp -o /tmp/abi_probe && /tmp/abi_probe",
    ]
    run = run_checked(
        command,
        stdout_path=stdout_path,
        stderr_path=stderr_path,
    )
    try:
        observed = json.loads(run["stdout"].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(f"invalid Blacklight ABI probe output: {error}") from error
    expected = {
        "intBytes": 4,
        "doubleBytes": 8,
        "boolBytes": 1,
        "endianness": "little",
    }
    require(observed == expected, f"unexpected Blacklight checkpoint ABI: {observed}")
    return {
        "status": "PASS-NATIVE-ABI",
        "scope": (
            "harness-owned probe compiled in the pinned Blacklight container; "
            "no Blacklight source member is modified or linked"
        ),
        "observed": observed,
        "expected": expected,
        "probeSourcePath": str(source_path),
        "probeSourceSha256": sha256_file(source_path),
        "stdoutPath": str(stdout_path),
        "stdoutSha256": sha256_file(stdout_path),
        "stderrPath": str(stderr_path),
        "stderrSha256": sha256_file(stderr_path),
        "actualRun": public_run_record(run),
    }


def attest_ipole_source_build(
    *, archive: Path, supplied_executable: Path, image: str, provenance_dir: Path,
) -> dict[str, Any]:
    """Rebuild pristine IPOLE and require byte identity with the frozen binary.

    The historical pinned executable was built from a read-only ``/src`` into
    a separate ``/build`` directory with an explicit non-LTO flag set.  The
    default Makefile includes ``-flto``; silently using that default produces a
    different binary and is not an attestation of the frozen executable.
    """

    stdout_path = provenance_dir / "ipole_rebuild.stdout"
    stderr_path = provenance_dir / "ipole_rebuild.stderr"
    rebuilt_copy = provenance_dir / "ipole_rebuilt_executable"
    with tempfile.TemporaryDirectory(prefix="bh_ipole_source_build_") as temporary:
        temporary_root = Path(temporary)
        extracted_parent = temporary_root / "source"
        build_dir = temporary_root / "build"
        extracted_parent.mkdir()
        build_dir.mkdir()
        with tarfile.open(archive, "r:gz") as bundle:
            members = bundle.getmembers()
            require(bool(members), "IPOLE source archive is empty")
            for member in members:
                member_path = Path(member.name)
                require(
                    not member_path.is_absolute() and ".." not in member_path.parts,
                    f"unsafe IPOLE archive member {member.name}",
                )
                require(
                    member.isfile() or member.isdir(),
                    f"unsupported IPOLE archive member type {member.name}",
                )
            bundle.extractall(extracted_parent, members=members)
        roots = sorted(path for path in extracted_parent.iterdir() if path.is_dir())
        require(len(roots) == 1, f"IPOLE archive must have one source root, found {len(roots)}")
        source_root = roots[0]
        require((source_root / "makefile").is_file(), "IPOLE source makefile is missing")

        command = [
            "docker", "run", "--rm", "--network", "none",
            "--platform", CONTAINER_PLATFORM, "--cpus=4", "--memory=8g",
            "-v", f"{source_root.resolve()}:/src:ro",
            "-v", f"{build_dir.resolve()}:/build",
            "-w", "/build", image,
            "make", "-j4", "-f", "/src/makefile",
            "MODEL=iharm", "CC=h5cc", f"NOTES={IPOLE_BUILD_NOTES}",
            f"CFLAGS={IPOLE_BUILD_CFLAGS}",
        ]
        run = run_checked(
            command,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
        )
        rebuilt = build_dir / "ipole"
        require(rebuilt.is_file(), "IPOLE source rebuild did not produce /build/ipole")
        rebuilt_hash = sha256_file(rebuilt)
        supplied_hash = sha256_file(supplied_executable)
        require(
            rebuilt_hash == EXPECTED["ipoleExecutableSha256"],
            f"IPOLE source rebuild hash mismatch: {rebuilt_hash}",
        )
        require(
            supplied_hash == rebuilt_hash,
            "IPOLE source rebuild is not byte-identical to the supplied executable",
        )
        shutil.copyfile(rebuilt, rebuilt_copy)
        rebuilt_copy.chmod(0o755)

    return {
        "status": "PASS-BYTE-IDENTICAL",
        "sourceArchive": str(archive),
        "sourceArchiveSha256": sha256_file(archive),
        "containerImage": image,
        "containerImageId": EXPECTED["ipoleImageId"],
        "canonicalContainerPaths": {
            "source": "/src:ro",
            "build": "/build:rw",
            "workingDirectory": "/build",
        },
        "makeArguments": [
            "-j4", "-f", "/src/makefile", "MODEL=iharm", "CC=h5cc",
            f"NOTES={IPOLE_BUILD_NOTES}", f"CFLAGS={IPOLE_BUILD_CFLAGS}",
        ],
        "defaultMakefileLTOUsed": False,
        "actualRun": public_run_record(run),
        "stdoutPath": str(stdout_path),
        "stdoutSha256": sha256_file(stdout_path),
        "stderrPath": str(stderr_path),
        "stderrSha256": sha256_file(stderr_path),
        "suppliedExecutable": str(supplied_executable),
        "suppliedExecutableSha256": sha256_file(supplied_executable),
        "rebuiltExecutable": str(rebuilt_copy),
        "rebuiltExecutableSha256": sha256_file(rebuilt_copy),
        "byteIdentical": rebuilt_copy.read_bytes() == supplied_executable.read_bytes(),
    }


def attest_blacklight_source_build(
    *, archive: Path, supplied_executable: Path, image: str, provenance_dir: Path,
) -> dict[str, Any]:
    """Rebuild pristine Blacklight and require byte identity with the pin."""

    stdout_path = provenance_dir / "blacklight_rebuild.stdout"
    stderr_path = provenance_dir / "blacklight_rebuild.stderr"
    rebuilt_copy = provenance_dir / "blacklight_rebuilt_executable"
    with tempfile.TemporaryDirectory(prefix="bh_blacklight_source_build_") as temporary:
        source_root = Path(temporary) / "source"
        source_root.mkdir()
        with tarfile.open(archive, "r:gz") as bundle:
            members = bundle.getmembers()
            require(bool(members), "Blacklight source archive is empty")
            for member in members:
                member_path = Path(member.name)
                require(
                    not member_path.is_absolute() and ".." not in member_path.parts,
                    f"unsafe Blacklight archive member {member.name}",
                )
                require(
                    member.isfile() or member.isdir(),
                    f"unsupported Blacklight archive member type {member.name}",
                )
            top_level = {Path(member.name).parts[0] for member in members}
            require(len(top_level) == 1, "Blacklight archive must have one source root")
            bundle.extractall(source_root, members=members)
        extracted = source_root / next(iter(top_level))
        require((extracted / "Makefile").is_file(), "Blacklight source Makefile is missing")

        command = [
            "docker", "run", "--rm", "--network", "none",
            "--platform", CONTAINER_PLATFORM, "--cpus=2", "--memory=8g",
            "-v", f"{extracted.resolve()}:/src:rw",
            "-w", "/src", image,
            "make", "-C", "/src", "-j2",
        ]
        run = run_checked(
            command,
            stdout_path=stdout_path,
            stderr_path=stderr_path,
        )
        rebuilt = extracted / "bin" / "blacklight"
        require(rebuilt.is_file(), "Blacklight source rebuild did not produce /src/bin/blacklight")
        rebuilt_hash = sha256_file(rebuilt)
        supplied_hash = sha256_file(supplied_executable)
        require(
            rebuilt_hash == EXPECTED["blacklightExecutableSha256"],
            f"Blacklight source rebuild hash mismatch: {rebuilt_hash}",
        )
        require(
            supplied_hash == rebuilt_hash,
            "Blacklight source rebuild is not byte-identical to the supplied executable",
        )
        shutil.copyfile(rebuilt, rebuilt_copy)
        rebuilt_copy.chmod(0o755)

    return {
        "status": "PASS-BYTE-IDENTICAL",
        "sourceArchive": str(archive),
        "sourceArchiveSha256": sha256_file(archive),
        "containerImage": image,
        "containerImageId": EXPECTED["blacklightImageId"],
        "canonicalContainerPaths": {
            "sourceAndBuild": "/src:rw",
            "workingDirectory": "/src",
        },
        "makeArguments": ["-C", "/src", "-j2"],
        "actualRun": public_run_record(run),
        "stdoutPath": str(stdout_path),
        "stdoutSha256": sha256_file(stdout_path),
        "stderrPath": str(stderr_path),
        "stderrSha256": sha256_file(stderr_path),
        "suppliedExecutable": str(supplied_executable),
        "suppliedExecutableSha256": sha256_file(supplied_executable),
        "rebuiltExecutable": str(rebuilt_copy),
        "rebuiltExecutableSha256": sha256_file(rebuilt_copy),
        "byteIdentical": rebuilt_copy.read_bytes() == supplied_executable.read_bytes(),
    }


def blacklight_checkpoint_names(output_name: str) -> tuple[str, str]:
    require(output_name.endswith(".npz"), "Blacklight output name must end in .npz")
    stem = output_name[:-4]
    return f"{stem}.geodesic.chk", f"{stem}.sample.chk"


def blacklight_input(resolution: int, output_name: str) -> str:
    geodesic_checkpoint, sample_checkpoint = blacklight_checkpoint_names(output_name)
    return f"""# Pinned common evolved SANE a=+0.5 external-code diagnostic.
model_type  = simulation
num_threads = {THREADS}

output_format = npz
output_file   = /out/{output_name}
output_camera = true

checkpoint_geodesic_save = true
checkpoint_geodesic_load = false
checkpoint_geodesic_file = /out/{geodesic_checkpoint}
checkpoint_sample_save   = true
checkpoint_sample_load   = false
checkpoint_sample_file   = /out/{sample_checkpoint}

simulation_format       = iharm3d
simulation_file         = /data/torus.out0.05000.h5
simulation_multiple     = false
simulation_coord        = fmks
simulation_a            = 0.5
simulation_m_msun       = {BLACKLIGHT_MASS_MSUN:.17g}
simulation_rho_cgs      = {RHO_UNIT_CGS:.17g}
simulation_interp       = true

camera_type       = pinhole
camera_r          = {CAMERA_R_M:.17g}
camera_th         = {CAMERA_THETA_DEG:.17g}
camera_ph         = {CAMERA_PHI_DEG:.17g}
camera_urn        = 0.0
camera_uthn       = 0.0
camera_uphn       = 0.0
camera_k_r        = 1.0
camera_k_th       = 0.0
camera_k_ph       = 0.0
camera_rotation   = 0.0
camera_width      = {CAMERA_WIDTH_M:.17g}
camera_resolution = {resolution}

ray_flat        = false
ray_terminate   = additive
ray_factor      = 5.0e-4
ray_integrator  = dp
ray_step        = 0.01
ray_max_steps   = {RAY_MAX_STEPS}
ray_max_retries = 20
ray_tol_abs     = 1.0e-8
ray_tol_rel     = 1.0e-8

image_light           = true
image_num_frequencies = 1
image_frequency       = {FREQUENCY_HZ:.17g}
image_normalization   = camera
image_polarization    = false
image_rotation_split  = false
image_time            = false
image_length          = false
image_lambda          = true
image_emission        = true
image_tau             = true
image_lambda_ave      = false
image_emission_ave    = false
image_tau_int         = false
image_crossings       = false

render_num_images = 0
slow_light_on = false
adaptive_max_level = 0

plasma_mu         = 0.5
plasma_ne_ni      = 1.0
plasma_model      = ti_te_beta
plasma_use_p      = false
plasma_gamma      = {SNAPSHOT_GAMMA:.17g}
plasma_gamma_i    = {ION_GAMMA:.17g}
plasma_gamma_e    = {ELECTRON_GAMMA:.17g}
plasma_rat_low    = {R_LOW:.17g}
plasma_rat_high   = {R_HIGH:.17g}
plasma_power_frac = 0.0
plasma_kappa_frac = 0.0

cut_rho_min          = -1.0
cut_rho_max          = -1.0
cut_n_e_min          = -1.0
cut_n_e_max          = -1.0
cut_p_gas_min        = -1.0
cut_p_gas_max        = -1.0
cut_theta_e_min      = -1.0
cut_theta_e_max      = -1.0
cut_b_min            = -1.0
cut_b_max            = -1.0
cut_sigma_min        = -1.0
cut_sigma_max        = {SIGMA_CUT:.17g}
cut_beta_inverse_min = -1.0
cut_beta_inverse_max = -1.0
cut_omit_near        = false
cut_omit_far         = false
cut_omit_in          = -1.0
cut_omit_out         = -1.0
cut_midplane_theta   = 0.0
cut_midplane_z       = 0.0
cut_plane            = false

fallback_nan = true
"""


def attest_blacklight_input_diagnostics(
    text: str,
    *,
    output_name: str,
) -> dict[str, Any]:
    assignments: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        require("=" in line, f"invalid Blacklight assignment line: {raw_line}")
        key, value = (item.strip() for item in line.split("=", 1))
        require(key not in assignments, f"duplicate Blacklight input key: {key}")
        assignments[key] = value
    geodesic_checkpoint, sample_checkpoint = blacklight_checkpoint_names(output_name)
    expected = {
        "output_format": "npz",
        "output_file": f"/out/{output_name}",
        "output_camera": "true",
        "checkpoint_geodesic_save": "true",
        "checkpoint_geodesic_load": "false",
        "checkpoint_geodesic_file": f"/out/{geodesic_checkpoint}",
        "checkpoint_sample_save": "true",
        "checkpoint_sample_load": "false",
        "checkpoint_sample_file": f"/out/{sample_checkpoint}",
        "simulation_interp": "true",
        "image_lambda": "true",
        "image_emission": "true",
        "image_tau": "true",
        "slow_light_on": "false",
        "adaptive_max_level": "0",
    }
    observed = {key: assignments.get(key) for key in expected}
    require(observed == expected, f"Blacklight diagnostic input mismatch: {observed}")
    return {
        "status": "PASS-UNPATCHED-CONFIGURATION",
        "requiredAssignments": expected,
        "observedAssignments": observed,
        "externalSourcePatched": False,
    }


def ipole_input(
    resolution: int, output_name: str, *, emission_type: int, only_unpolarized: bool,
) -> str:
    return f"""# Pinned common evolved SANE a=+0.5 external-code diagnostic.
dump /data/torus.out0.05000.h5
outfile /out/{output_name}
nx {resolution}
ny {resolution}
emission_type {emission_type}
MBH {IPOLE_MASS_MSUN:.17g}
dsource {DISTANCE_PC:.17g}
freqcgs {FREQUENCY_HZ:.17g}
M_unit {M_UNIT_G:.17g}
trat_small {R_LOW:.17g}
trat_large {R_HIGH:.17g}
beta_crit {BETA_CRIT:.17g}
sigma_cut {SIGMA_CUT:.17g}
rcam {CAMERA_R_M:.17g}
thetacam {CAMERA_THETA_DEG:.17g}
phicam {CAMERA_PHI_DEG:.17g}
rotcam 0
dx {CAMERA_WIDTH_M:.17g}
dy {CAMERA_WIDTH_M:.17g}
# Cancels pinned IPOLE's historical hard-coded -0.01 pixel offset.
xoff 0.01
yoff 0
eps 0.01
maxnstep 50000
qu_conv 0
quench_output 0
add_ppm 0
only_unpolarized {1 if only_unpolarized else 0}
counterjet 0
trace 0
histo 0
"""


def docker_execution_prefix(
    *, image: str, executable: Path, inputs: Path, outputs: Path, snapshot: Path,
) -> list[str]:
    return [
        "docker", "run", "--rm", "--network", "none", "--read-only",
        "--security-opt", "no-new-privileges", "--platform", CONTAINER_PLATFORM,
        "--tmpfs", "/tmp:rw,nosuid,nodev,size=64m",
        "--env", f"OMP_NUM_THREADS={THREADS}",
        "--user", f"{os.getuid()}:{os.getgid()}",
        "--workdir", "/work",
        "-v", f"{inputs.resolve()}:/work:ro",
        "-v", f"{outputs.resolve()}:/out:rw",
        "-v", f"{snapshot.resolve()}:/data/torus.out0.05000.h5:ro",
        "-v", f"{executable.resolve()}:/opt/reference-executable:ro",
        image,
        "/opt/reference-executable",
    ]


def execute_case(
    *, label: str, image: str, executable: Path, input_path: Path, output_path: Path,
    snapshot: Path, inputs_dir: Path, outputs_dir: Path, logs_dir: Path, ipole: bool,
) -> dict[str, Any]:
    require(not output_path.exists(), f"refusing to overwrite {output_path}")
    command = docker_execution_prefix(
        image=image, executable=executable, inputs=inputs_dir, outputs=outputs_dir,
        snapshot=snapshot,
    )
    if ipole:
        command.extend(["-par", f"/work/{input_path.name}"])
    else:
        command.append(f"/work/{input_path.name}")
    run = run_checked(
        command,
        stdout_path=logs_dir / f"{label}.stdout",
        stderr_path=logs_dir / f"{label}.stderr",
    )
    require(output_path.is_file(), f"{label} did not produce {output_path}")
    return {
        **public_run_record(run),
        "inputPath": str(input_path),
        "inputSha256": sha256_file(input_path),
        "outputPath": str(output_path),
        "outputSha256": sha256_file(output_path),
        "outputBytes": output_path.stat().st_size,
    }


def array_hash(array: Any) -> str:
    value = np.asarray(array)
    if value.dtype.byteorder == ">" or (value.dtype.byteorder == "=" and sys.byteorder == "big"):
        value = value.byteswap().newbyteorder("<")
    value = np.ascontiguousarray(value)
    prefix = canonical_json({"dtype": value.dtype.str, "shape": list(value.shape)})
    return sha256_bytes(prefix + value.tobytes(order="C"))


def npz_numeric_members(path: Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    with np.load(path, allow_pickle=False) as bundle:
        for key in sorted(bundle.files):
            value = np.asarray(bundle[key])
            if np.issubdtype(value.dtype, np.number) or np.issubdtype(value.dtype, np.bool_):
                result[key] = {
                    "shape": list(value.shape),
                    "dtype": str(value.dtype),
                    "sha256": array_hash(value),
                }
    return result


def h5_numeric_members(path: Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    with h5py.File(path, "r") as handle:
        def visitor(name: str, obj: Any) -> None:
            if not isinstance(obj, h5py.Dataset):
                return
            value = np.asarray(obj[()])
            if np.issubdtype(value.dtype, np.number) or np.issubdtype(value.dtype, np.bool_):
                result["/" + name] = {
                    "shape": list(value.shape),
                    "dtype": str(value.dtype),
                    "sha256": array_hash(value),
                }
        handle.visititems(visitor)
    return result


def compare_member_manifests(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    first_keys = set(first)
    second_keys = set(second)
    mismatches = sorted(key for key in first_keys & second_keys if first[key] != second[key])
    return {
        "exact": first_keys == second_keys and not mismatches,
        "missingFromFirst": sorted(second_keys - first_keys),
        "missingFromSecond": sorted(first_keys - second_keys),
        "mismatchedMembers": mismatches,
        "memberCount": len(first_keys & second_keys),
    }


def stats(array: Any) -> dict[str, Any]:
    value = np.asarray(array, dtype=np.float64)
    finite = np.isfinite(value)
    finite_values = value[finite]
    payload: dict[str, Any] = {
        "shape": list(value.shape),
        "count": int(value.size),
        "finiteCount": int(finite.sum()),
        "nonfiniteCount": int((~finite).sum()),
    }
    if finite_values.size:
        payload.update({
            "min": float(finite_values.min()),
            "max": float(finite_values.max()),
            "mean": float(finite_values.mean()),
            "sum": float(finite_values.sum()),
            "nonzeroCount": int(np.count_nonzero(finite_values)),
            "p50": float(np.percentile(finite_values, 50.0)),
            "p90": float(np.percentile(finite_values, 90.0)),
            "p99": float(np.percentile(finite_values, 99.0)),
        })
    return payload


def compare_arrays(ipole_array: Any, blacklight_array: Any) -> dict[str, Any]:
    ipole_value = np.asarray(ipole_array, dtype=np.float64)
    blacklight_value = np.asarray(blacklight_array, dtype=np.float64)
    require(ipole_value.shape == blacklight_value.shape, "comparison shape mismatch")
    difference = ipole_value - blacklight_value
    square_error = float(np.sum(difference * difference))
    ipole_power = float(np.sum(ipole_value * ipole_value))
    blacklight_power = float(np.sum(blacklight_value * blacklight_value))
    centered_ipole = ipole_value.ravel() - float(ipole_value.mean())
    centered_blacklight = blacklight_value.ravel() - float(blacklight_value.mean())
    corr_denom = math.sqrt(float(np.sum(centered_ipole**2) * np.sum(centered_blacklight**2)))
    correlation = float(np.sum(centered_ipole * centered_blacklight) / corr_denom)
    return {
        "nmseIpolReference": square_error / ipole_power,
        "nmseBlacklightReference": square_error / blacklight_power,
        "symmetricNMSE": 2.0 * square_error / (ipole_power + blacklight_power),
        "nrmseIpolReference": math.sqrt(square_error / ipole_power),
        "pearsonCorrelation": correlation,
        "maxAbsoluteDifference": float(np.max(np.abs(difference))),
        "sumRelativeDifferenceIpolReference": relative_difference(
            float(blacklight_value.sum()), float(ipole_value.sum())
        ),
        "ipoleSum": float(ipole_value.sum()),
        "blacklightSum": float(blacklight_value.sum()),
    }


def read_blacklight(path: Path, resolution: int) -> dict[str, Any]:
    with np.load(path, allow_pickle=False) as bundle:
        required_members = {
            "I_nu", "tau", "emission", "lambda", "mass_msun", "width",
            "frequency", "directions",
        }
        missing_members = sorted(required_members - set(bundle.files))
        require(
            not missing_members,
            f"Blacklight diagnostic output is missing members {missing_members}",
        )
        image = np.asarray(bundle["I_nu"], dtype=np.float64)
        tau = np.asarray(bundle["tau"], dtype=np.float64)
        emission = np.asarray(bundle["emission"], dtype=np.float64)
        affine_lambda = np.asarray(bundle["lambda"], dtype=np.float64)
        mass = float(np.asarray(bundle["mass_msun"]).reshape(-1)[0])
        width = float(np.asarray(bundle["width"]).reshape(-1)[0])
        frequency = float(np.asarray(bundle["frequency"]).reshape(-1)[0])
        directions = np.asarray(bundle["directions"], dtype=np.float64)
    require(image.shape == (resolution, resolution), f"unexpected Blacklight image shape {image.shape}")
    require(tau.shape == image.shape, "Blacklight tau shape mismatch")
    require(emission.shape == image.shape, "Blacklight emission shape mismatch")
    require(affine_lambda.shape == image.shape, "Blacklight lambda shape mismatch")
    require(directions.shape == (resolution, resolution, 4), "Blacklight direction shape mismatch")
    require(mass == BLACKLIGHT_MASS_MSUN and width == CAMERA_WIDTH_M and frequency == FREQUENCY_HZ, "Blacklight output metadata mismatch")
    return {
        "image": image,
        "tau": tau,
        "emission": emission,
        "lambda": affine_lambda,
        "directions": directions,
        "mass": mass,
        "width": width,
        "frequency": frequency,
    }


def read_ipole(path: Path, resolution: int, *, polarized: bool) -> dict[str, Any]:
    with h5py.File(path, "r") as handle:
        image_native = np.asarray(handle["unpol"][()], dtype=np.float64)
        tau_native = np.asarray(handle["tau"][()], dtype=np.float64)
        scale = float(handle["header/scale"][()])
        flux_unpolarized = float(handle["Ftot_unpol"][()])
        header = {
            "frequency": float(handle["header/freqcgs"][()]),
            "rcam": float(handle["header/camera/rcam"][()]),
            "theta": float(handle["header/camera/thetacam"][()]),
            "phi": float(handle["header/camera/phicam"][()]),
            "dx": float(handle["header/camera/dx"][()]),
            "dy": float(handle["header/camera/dy"][()]),
            "nx": int(handle["header/camera/nx"][()]),
            "ny": int(handle["header/camera/ny"][()]),
            "mUnit": float(handle["header/units/M_unit"][()]),
            "lUnit": float(handle["header/units/L_unit"][()]),
            "sigmaCut": float(handle["header/sigma_cut"][()]),
            "rLow": float(handle["header/electrons/rlow"][()]),
            "rHigh": float(handle["header/electrons/rhigh"][()]),
            "betaCrit": float(handle["header/electrons/beta_crit"][()]),
        }
        pol_native = np.asarray(handle["pol"][()], dtype=np.float64) if polarized else None
        polarized_flux = float(handle["Ftot"][()]) if polarized else None
    require(image_native.shape == (resolution, resolution), f"unexpected IPOLE image shape {image_native.shape}")
    require(tau_native.shape == image_native.shape, "IPOLE tau shape mismatch")
    require(header["nx"] == resolution and header["ny"] == resolution, "IPOLE resolution mismatch")
    require(header["frequency"] == FREQUENCY_HZ, "IPOLE frequency mismatch")
    require(header["rcam"] == CAMERA_R_M and header["theta"] == CAMERA_THETA_DEG and header["phi"] == CAMERA_PHI_DEG, "IPOLE camera mismatch")
    require(
        relative_difference(header["dx"], CAMERA_WIDTH_M) <= 2.0e-15
        and relative_difference(header["dy"], CAMERA_WIDTH_M) <= 2.0e-15,
        "IPOLE FOV mismatch",
    )
    require(header["mUnit"] == M_UNIT_G and header["sigmaCut"] == SIGMA_CUT, "IPOLE normalization mismatch")
    require(header["rLow"] == R_LOW and header["rHigh"] == R_HIGH and header["betaCrit"] == BETA_CRIT, "IPOLE electron closure mismatch")
    if polarized:
        require(pol_native is not None and pol_native.shape == (resolution, resolution, 5), "IPOLE polarized shape mismatch")
    return {
        "imageNative": image_native,
        "tauNative": tau_native,
        # Source-declared, preselected orientation: no flips, transpose only.
        "imageComparison": image_native.T,
        "tauComparison": tau_native.T,
        "scale": scale,
        "fluxUnpolarized": flux_unpolarized,
        "header": header,
        "polNative": pol_native,
        "fluxPolarized": polarized_flux,
    }


def artifact_manifest(root: Path, *, exclusions: Iterable[str]) -> dict[str, Any]:
    excluded = set(exclusions)
    entries: list[dict[str, Any]] = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        if relative in excluded:
            continue
        entries.append({"path": relative, "sizeBytes": path.stat().st_size, "sha256": sha256_file(path)})
    return {"files": entries, "fileCount": len(entries)}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    parser.add_argument("--ipole-archive", type=Path, default=DEFAULT_IPOLE_ARCHIVE)
    parser.add_argument("--blacklight-archive", type=Path, default=DEFAULT_BLACKLIGHT_ARCHIVE)
    parser.add_argument("--ipole-executable", type=Path, default=DEFAULT_IPOLE_EXE)
    parser.add_argument("--blacklight-executable", type=Path, default=DEFAULT_BLACKLIGHT_EXE)
    parser.add_argument("--ipole-image", default=IPOLE_IMAGE)
    parser.add_argument("--blacklight-image", default=BLACKLIGHT_IMAGE)
    parser.add_argument("--resolution", type=int, default=16)
    parser.add_argument("--repeat-count", type=int, default=2)
    parser.add_argument(
        "--blacklight-checkpoint-identity-only",
        action="store_true",
        help=(
            "run only the pristine Blacklight checkpoint/diagnostic identity "
            "gate; do not execute IPOLE or evaluate cross-code numeric thresholds"
        ),
    )
    parser.add_argument(
        "--attest-ipole-build",
        action="store_true",
        help=(
            "rebuild pristine IPOLE in the pinned container with the historical "
            "non-LTO flags and require byte identity with the frozen executable"
        ),
    )
    parser.add_argument(
        "--attest-blacklight-build",
        action="store_true",
        help=(
            "rebuild pristine Blacklight in the pinned container and require "
            "byte identity with the frozen executable"
        ),
    )
    return parser.parse_args()


def benchmark_blacklight_checkpoint_identity(
    args: argparse.Namespace,
) -> tuple[int, Path]:
    """Run GRRT-P0-01 without entering any cross-code numeric score path."""

    require(args.resolution > 0, "resolution must be positive")
    require(args.repeat_count >= 2, "repeat-count must be at least two")
    require(shutil.which("docker") is not None, "docker is required")
    require(
        not args.attest_ipole_build,
        "--attest-ipole-build is outside the Blacklight identity-only lane",
    )
    out = args.out.expanduser().resolve()
    if out.exists():
        require(
            not any(out.iterdir()),
            f"refusing to overwrite nonempty evidence directory {out}",
        )
    out.mkdir(parents=True, exist_ok=True)
    inputs_dir = out / "inputs"
    outputs_dir = out / "outputs"
    logs_dir = out / "logs"
    provenance_dir = out / "provenance"
    for directory in (inputs_dir, outputs_dir, logs_dir, provenance_dir):
        directory.mkdir()
    require(
        args.attest_blacklight_build,
        "GRRT-P0-01 identity admission requires --attest-blacklight-build",
    )

    snapshot = args.snapshot.expanduser().resolve()
    blacklight_archive = args.blacklight_archive.expanduser().resolve()
    blacklight_exe = args.blacklight_executable.expanduser().resolve()
    contract_path = (
        ROOT / "docs/realism/external_grrt_comparator_contract_v1.json"
    ).resolve()
    parser_path = (
        ROOT / "scripts/validate_blacklight_checkpoint_framing.py"
    ).resolve()
    script_path = Path(__file__).resolve()
    for path in (
        snapshot,
        blacklight_archive,
        blacklight_exe,
        contract_path,
        parser_path,
        script_path,
    ):
        require(path.is_file(), f"missing required input {path}")
    runtime_input_identity_before = {
        "snapshot": capture_file_identity(snapshot),
        "blacklightArchive": capture_file_identity(blacklight_archive),
        "blacklightExecutable": capture_file_identity(blacklight_exe),
        "contract": capture_file_identity(contract_path),
        "parser": capture_file_identity(parser_path),
        "script": capture_file_identity(script_path),
    }
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    require(
        contract.get("schema")
        == "blackhole-external-grrt-comparator-contract-v1",
        "external GRRT comparator contract schema mismatch",
    )
    required_checkpoint_checks = {
        "blacklightCheckpointDiagnosticOutputsAvailable",
        "blacklightCheckpointNativeABIExact",
        "blacklightCheckpointSourceLedgerExact",
        "blacklightCheckpointStrictFraming",
        "contentAddressedContainerRuntimeExact",
        "runtimeInputIdentityUnchanged",
    }
    require(
        required_checkpoint_checks.issubset(
            set(contract.get("identityGateChecks", []))
        ),
        "external GRRT comparator contract omits checkpoint identity checks",
    )
    required_mutation_checks = {
        "checkpoint_truncation_detected",
        "checkpoint_endianness_mismatch_detected",
        "checkpoint_source_hash_mismatch_detected",
        "checkpoint_trailing_bytes_detected",
        "checkpoint_header_dimension_mismatch_detected",
        "checkpoint_geodesic_sample_slot_mismatch_detected",
        "checkpoint_invalid_bool_representation_detected",
    }
    require(
        required_mutation_checks.issubset(
            set(contract.get("mutationControlChecks", []))
        ),
        "external GRRT comparator contract omits checkpoint mutations",
    )
    observed_provenance = {
        "snapshotSha256": runtime_input_identity_before["snapshot"]["sha256"],
        "snapshotSizeBytes": runtime_input_identity_before["snapshot"]["sizeBytes"],
        "blacklightArchiveSha256": runtime_input_identity_before[
            "blacklightArchive"
        ]["sha256"],
        "blacklightExecutableSha256": runtime_input_identity_before[
            "blacklightExecutable"
        ]["sha256"],
    }
    for key, observed in observed_provenance.items():
        require(observed == EXPECTED[key], f"provenance mismatch for {key}: {observed}")

    blacklight_sources, blacklight_text = source_manifest(
        blacklight_archive,
        BLACKLIGHT_SOURCE_HASHES,
    )
    source_hash_mutation = source_hash_mutation_control(
        blacklight_archive,
        BLACKLIGHT_SOURCE_HASHES,
        target="src/geodesic_integrator/geodesic_checkpoint.cpp",
    )
    source_evidence = {
        "blacklight": blacklight_sources,
        "aggregateSha256": sha256_bytes(canonical_json(blacklight_sources)),
        "checkpointFraming": blacklight_checkpoint_source_evidence(
            blacklight_text
        ),
    }
    write_json(provenance_dir / "source_evidence.json", source_evidence)

    snapshot_info = inspect_snapshot(snapshot)
    docker_version = run_checked(["docker", "version", "--format", "{{json .}}"])
    (provenance_dir / "docker_version.json").write_bytes(docker_version["stdout"])
    blacklight_container = inspect_container(
        image=args.blacklight_image,
        expected_id=EXPECTED["blacklightImageId"],
        expected_packages_sha=EXPECTED["blacklightPackageInventorySha256"],
        executable=blacklight_exe,
        label="blacklight",
        provenance_dir=provenance_dir,
    )
    exact_blacklight_image = blacklight_container[
        "contentAddressedRuntimeReference"
    ]
    checkpoint_abi = attest_blacklight_checkpoint_abi(
        image=exact_blacklight_image,
        provenance_dir=provenance_dir,
    )
    build_attestation = attest_blacklight_source_build(
        archive=blacklight_archive,
        supplied_executable=blacklight_exe,
        image=exact_blacklight_image,
        provenance_dir=provenance_dir,
    )

    case_specs: list[dict[str, Any]] = []
    for index in range(1, args.repeat_count + 1):
        output_name = f"blacklight_identity_r{index}.npz"
        geodesic_name, sample_name = blacklight_checkpoint_names(output_name)
        input_text = blacklight_input(args.resolution, output_name)
        configuration = attest_blacklight_input_diagnostics(
            input_text,
            output_name=output_name,
        )
        input_path = inputs_dir / f"blacklight_identity_r{index}.input"
        input_path.write_text(input_text, encoding="utf-8")
        case_specs.append({
            "label": f"blacklight_identity_r{index}",
            "image": exact_blacklight_image,
            "executable": blacklight_exe,
            "input": input_path,
            "output": outputs_dir / output_name,
            "geodesicCheckpoint": outputs_dir / geodesic_name,
            "sampleCheckpoint": outputs_dir / sample_name,
            "configuration": configuration,
        })

    runs: dict[str, Any] = {}
    checkpoint_attestations: dict[str, Any] = {}
    numeric_members: dict[str, Any] = {}
    output_diagnostics: dict[str, Any] = {}
    for spec in case_specs:
        record = execute_case(
            label=spec["label"],
            image=spec["image"],
            executable=spec["executable"],
            input_path=spec["input"],
            output_path=spec["output"],
            snapshot=snapshot,
            inputs_dir=inputs_dir,
            outputs_dir=outputs_dir,
            logs_dir=logs_dir,
            ipole=False,
        )
        geodesic_checkpoint = spec["geodesicCheckpoint"]
        sample_checkpoint = spec["sampleCheckpoint"]
        require(
            geodesic_checkpoint.is_file(),
            f"{spec['label']} did not produce {geodesic_checkpoint}",
        )
        require(
            sample_checkpoint.is_file(),
            f"{spec['label']} did not produce {sample_checkpoint}",
        )
        checkpoint = parse_checkpoint_pair(
            geodesic_checkpoint,
            sample_checkpoint,
            resolution=args.resolution,
            num_frequencies=1,
            ray_max_steps=RAY_MAX_STEPS,
            simulation_interp=True,
            slow_light_on=False,
            slow_interp=False,
            abi_mapping=checkpoint_abi["observed"],
        )
        checkpoint["configuration"] = {
            **spec["configuration"],
            "inputPath": str(spec["input"]),
            "inputSha256": sha256_file(spec["input"]),
        }
        checkpoint_attestations[spec["label"]] = checkpoint
        record.update({
            "geodesicCheckpointPath": str(geodesic_checkpoint),
            "geodesicCheckpointSha256": sha256_file(geodesic_checkpoint),
            "geodesicCheckpointBytes": geodesic_checkpoint.stat().st_size,
            "sampleCheckpointPath": str(sample_checkpoint),
            "sampleCheckpointSha256": sha256_file(sample_checkpoint),
            "sampleCheckpointBytes": sample_checkpoint.stat().st_size,
            "checkpointFramingStatus": checkpoint["status"],
        })
        runs[spec["label"]] = record
        numeric_members[spec["label"]] = npz_numeric_members(spec["output"])
        output = read_blacklight(spec["output"], args.resolution)
        for label in ("image", "tau", "emission", "lambda", "directions"):
            require(
                bool(np.all(np.isfinite(output[label]))),
                f"nonfinite Blacklight identity diagnostic {label}",
            )
        require(bool(np.all(output["image"] >= 0.0)), "negative Blacklight I_nu")
        require(bool(np.all(output["tau"] >= 0.0)), "negative Blacklight tau")
        output_diagnostics[spec["label"]] = {
            "members": sorted(numeric_members[spec["label"]]),
            "I_nu": stats(output["image"]),
            "tau": stats(output["tau"]),
            "emission": stats(output["emission"]),
            "lambda": stats(output["lambda"]),
            "directions": stats(output["directions"]),
        }

    first_label = case_specs[0]["label"]
    first_checkpoint = case_specs[0]
    checkpoint_mutations = run_checkpoint_mutation_controls(
        first_checkpoint["geodesicCheckpoint"],
        first_checkpoint["sampleCheckpoint"],
        resolution=args.resolution,
        num_frequencies=1,
        ray_max_steps=RAY_MAX_STEPS,
        simulation_interp=True,
        slow_light_on=False,
        slow_interp=False,
        abi_mapping=checkpoint_abi["observed"],
    )
    checkpoint_mutations.update(source_hash_mutation)
    require(
        checkpoint_mutations["allDetected"]
        and checkpoint_mutations["checkpoint_source_hash_mismatch_detected"],
        f"Blacklight identity mutation controls failed: {checkpoint_mutations}",
    )
    mutation_artifact_path = (
        out / "blacklight_checkpoint_mutation_controls.json"
    )
    write_json(mutation_artifact_path, {
        "schemaVersion": (
            "blackhole.blacklight-checkpoint-mutation-controls.v1"
        ),
        "status": "PASS-ALL-MUTATIONS-REJECTED",
        "claim": (
            "One-byte truncation, trailing data, opposite-endian parsing, "
            "header dimensions, geodesic/sample slots, invalid bool object "
            "representation, and a one-nibble expected source-hash mutation "
            "all fail closed."
        ),
        "controls": checkpoint_mutations,
        "baseline": {
            "sourceArchivePath": str(blacklight_archive),
            "sourceArchiveSha256": sha256_file(blacklight_archive),
            "geodesicCheckpointPath": str(
                first_checkpoint["geodesicCheckpoint"]
            ),
            "geodesicCheckpointSha256": sha256_file(
                first_checkpoint["geodesicCheckpoint"]
            ),
            "sampleCheckpointPath": str(
                first_checkpoint["sampleCheckpoint"]
            ),
            "sampleCheckpointSha256": sha256_file(
                first_checkpoint["sampleCheckpoint"]
            ),
        },
    })
    repeat_results = {
        spec["label"]: compare_member_manifests(
            numeric_members[first_label],
            numeric_members[spec["label"]],
        )
        for spec in case_specs[1:]
    }
    require(
        all(result["exact"] for result in repeat_results.values()),
        f"Blacklight identity output repeat mismatch: {repeat_results}",
    )
    write_json(out / "numeric_member_manifest.json", numeric_members)

    c_cgs = 2.99792458e10
    geometrized_length_cm = (
        1.32712440018e26 / (c_cgs * c_cgs) * BLACKLIGHT_MASS_MSUN
    )
    source_binary_attested = (
        build_attestation is not None
        and build_attestation.get("byteIdentical") is True
    )
    require(
        source_binary_attested,
        "Blacklight source-to-binary byte attestation is required",
    )
    runtime_input_identity_after = require_file_identities_unchanged(
        runtime_input_identity_before
    )
    artifact_payload = artifact_manifest(
        out,
        exclusions={
            "artifact_manifest.json",
            "blacklight_checkpoint_identity_report.json",
            "final_manifest.json",
        },
    )
    write_json(out / "artifact_manifest.json", artifact_payload)
    report = {
        "schemaVersion": "blackhole.blacklight-checkpoint-identity-gate.v1",
        "generatedAtUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PASS-IDENTITY-GATE",
        "harnessExecutionPassed": True,
        "scientificPromotion": False,
        "scope": "GRRT-P0-01 pristine Blacklight artifact identity only",
        "claimBoundary": {
            "crossCodeNumericScoringExecuted": False,
            "screeningThresholdsEvaluated": False,
            "screeningThresholdsModified": False,
            "projectEqualityEstablished": False,
            "externalSourcePatched": False,
        },
        "codePin": {"blacklight": BLACKLIGHT_COMMIT},
        "provenance": {
            "expected": {
                key: EXPECTED[key] for key in observed_provenance
            },
            "observed": observed_provenance,
            "source": source_evidence,
            "container": blacklight_container,
            "sourceToBinaryAttestation": build_attestation,
            "checkpointNativeABI": checkpoint_abi,
            "runtimeInputIdentity": {
                "before": runtime_input_identity_before,
                "after": runtime_input_identity_after,
                "unchanged": True,
            },
            "scriptPath": runtime_input_identity_before["script"]["path"],
            "scriptSha256": runtime_input_identity_before["script"]["sha256"],
            "parserPath": runtime_input_identity_before["parser"]["path"],
            "parserSha256": runtime_input_identity_before["parser"]["sha256"],
            "contractPath": str(contract_path),
            "contractSha256": runtime_input_identity_before["contract"]["sha256"],
            "dockerVersionSha256": sha256_bytes(docker_version["stdout"]),
            "artifactManifestSha256": sha256_file(
                out / "artifact_manifest.json"
            ),
        },
        "snapshot": {
            "path": str(snapshot),
            "sha256": observed_provenance["snapshotSha256"],
            "sizeBytes": observed_provenance["snapshotSizeBytes"],
            "hdf5": snapshot_info,
        },
        "referenceConfiguration": {
            "resolution": [args.resolution, args.resolution],
            "fastLight": True,
            "nativeSnapshotQueryConvention": (
                "pristine FMKS CalculateSimulationSampling indices and "
                "fractions at each saved geodesic sample; no resampled "
                "cylindrical phi grid is claimed identical"
            ),
            "blackHoleGeometrizedLengthScale": {
                "value": geometrized_length_cm,
                "unit": "cm",
                "identityQuantity": "G M / c^2",
                "physicalMassKgEqualityClaimed": False,
            },
            "transferIdentityTerm": (
                "invariant transfer equation, incident boundary condition, "
                "and affine orientation; numerical solver identity is not "
                "claimed by GRRT-P0-01"
            ),
        },
        "runs": runs,
        "checkpointAttestations": checkpoint_attestations,
        "diagnosticOutputs": output_diagnostics,
        "determinism": {
            "definition": (
                "exact equality of every numeric member in repeated pristine "
                "NPZ outputs; native checkpoint framing is strictly parsed "
                "per run but uninitialized inactive storage is not compared"
            ),
            "comparisonsToFirstRun": repeat_results,
        },
        "mutationControls": checkpoint_mutations,
        "mutationControlArtifact": {
            "path": str(mutation_artifact_path),
            "sha256": sha256_file(mutation_artifact_path),
        },
        "identityChecks": {
            "blacklightCheckpointDiagnosticOutputsAvailable": True,
            "blacklightCheckpointNativeABIExact": True,
            "blacklightCheckpointSourceLedgerExact": True,
            "blacklightCheckpointStrictFraming": True,
            "contentAddressedContainerRuntimeExact": (
                exact_blacklight_image == EXPECTED["blacklightImageId"]
            ),
            "pristineReferenceSourceAndBinaryAttested": (
                source_binary_attested
            ),
            "checkpointEndiannessMutationDetected": checkpoint_mutations[
                "checkpoint_endianness_mismatch_detected"
            ],
            "checkpointSourceHashMutationDetected": checkpoint_mutations[
                "checkpoint_source_hash_mismatch_detected"
            ],
            "checkpointTruncationMutationDetected": checkpoint_mutations[
                "checkpoint_truncation_detected"
            ],
            "checkpointTrailingBytesMutationDetected": checkpoint_mutations[
                "checkpoint_trailing_bytes_detected"
            ],
            "checkpointHeaderDimensionMutationDetected": checkpoint_mutations[
                "checkpoint_header_dimension_mismatch_detected"
            ],
            "checkpointGeodesicSampleSlotMutationDetected": checkpoint_mutations[
                "checkpoint_geodesic_sample_slot_mismatch_detected"
            ],
            "checkpointInvalidBoolMutationDetected": checkpoint_mutations[
                "checkpoint_invalid_bool_representation_detected"
            ],
            "runtimeInputIdentityUnchanged": True,
        },
        "remainingDependencies": [
            (
                "The full comparator must export the project ray/tetrad and "
                "native-query records before cross-code identity can be tested."
            ),
            (
                "Coefficient, invariant-equation/boundary/orientation, terminal "
                "map, source-location, solid-angle, and Jy identities remain "
                "outside GRRT-P0-01."
            ),
        ],
    }
    report_path = out / "blacklight_checkpoint_identity_report.json"
    write_json(report_path, report)
    final_payload = artifact_manifest(out, exclusions={"final_manifest.json"})
    write_json(out / "final_manifest.json", final_payload)
    print(json.dumps({
        "status": report["status"],
        "crossCodeNumericScoringExecuted": False,
        "screeningThresholdsEvaluated": False,
        "report": str(report_path),
        "reportSha256": sha256_file(report_path),
        "finalManifest": str(out / "final_manifest.json"),
        "finalManifestSha256": sha256_file(out / "final_manifest.json"),
    }, indent=2, sort_keys=True))
    return 0, report_path


def benchmark(args: argparse.Namespace) -> tuple[int, Path]:
    require(args.resolution > 0, "resolution must be positive")
    require(args.repeat_count >= 2, "repeat-count must be at least two")
    require(shutil.which("docker") is not None, "docker is required")

    out = args.out.expanduser().resolve()
    if out.exists():
        require(not any(out.iterdir()), f"refusing to overwrite nonempty evidence directory {out}")
    out.mkdir(parents=True, exist_ok=True)
    inputs_dir = out / "inputs"
    outputs_dir = out / "outputs"
    logs_dir = out / "logs"
    provenance_dir = out / "provenance"
    for directory in (inputs_dir, outputs_dir, logs_dir, provenance_dir):
        directory.mkdir()

    snapshot = args.snapshot.expanduser().resolve()
    ipole_archive = args.ipole_archive.expanduser().resolve()
    blacklight_archive = args.blacklight_archive.expanduser().resolve()
    ipole_exe = args.ipole_executable.expanduser().resolve()
    blacklight_exe = args.blacklight_executable.expanduser().resolve()
    for path in (snapshot, ipole_archive, blacklight_archive, ipole_exe, blacklight_exe):
        require(path.is_file(), f"missing required input {path}")

    observed_provenance = {
        "snapshotSha256": sha256_file(snapshot),
        "snapshotSizeBytes": snapshot.stat().st_size,
        "ipoleArchiveSha256": sha256_file(ipole_archive),
        "blacklightArchiveSha256": sha256_file(blacklight_archive),
        "ipoleExecutableSha256": sha256_file(ipole_exe),
        "blacklightExecutableSha256": sha256_file(blacklight_exe),
    }
    for key in (
        "snapshotSha256", "snapshotSizeBytes", "ipoleArchiveSha256",
        "blacklightArchiveSha256", "ipoleExecutableSha256", "blacklightExecutableSha256",
    ):
        require(observed_provenance[key] == EXPECTED[key], f"provenance mismatch for {key}: {observed_provenance[key]}")

    ipole_sources, ipole_text = source_manifest(ipole_archive, IPOLE_SOURCE_HASHES)
    blacklight_sources, blacklight_text = source_manifest(blacklight_archive, BLACKLIGHT_SOURCE_HASHES)
    source_hash_mutation = source_hash_mutation_control(
        blacklight_archive,
        BLACKLIGHT_SOURCE_HASHES,
        target="src/geodesic_integrator/geodesic_checkpoint.cpp",
    )
    source_evidence = {
        "ipole": ipole_sources,
        "blacklight": blacklight_sources,
        "aggregateSha256": sha256_bytes(canonical_json({"ipole": ipole_sources, "blacklight": blacklight_sources})),
        "orientation": {
            "declaredTransform": "blacklight[v,u] = ipole[i=u,j=v].T",
            "transpose": True,
            "flipVertical": False,
            "flipHorizontal": False,
            "selectionMethod": "pinned-source-storage-and-camera-direction-convention",
            "residualOptimizationUsed": False,
            "alternateTransformSearchPerformed": False,
            "ipoleStorage": excerpt(
                ipole_text["src/main.c"],
                "static inline size_t imgindex",
            ),
            "ipolePixelAxes": excerpt(
                ipole_text["src/model_geodesics.c"],
                "double dxoff =",
                "Kcon_tetrad[3] = 1.;",
            ),
            "ipoleCameraBasis": excerpt(
                ipole_text["src/model_tetrads.c"],
                "e^2 toward north pole",
                "e^1 in the remaining direction",
            ),
            "ipoleHDF5Shape": excerpt(
                ipole_text["src/io.c"],
                "hsize_t unpol_mdim[2] = {nx, ny};",
                "hdf5_write_array(image, \"unpol\"",
            ),
            "blacklightPixelAxes": excerpt(
                blacklight_text["src/geodesic_integrator/camera.cpp"],
                "int m2 = m / camera_resolution;",
                "SetPixelPinhole(u_ind, v_ind",
            ),
            "blacklightAxisDocumentation": excerpt(
                blacklight_text["src/geodesic_integrator/camera.cpp"],
                "u_ind: fractional horizontal coordinate",
                "v_ind: fractional vertical coordinate",
            ),
            "blacklightNPYStorage": excerpt(
                blacklight_text["src/output_writer/numpy_format.cpp"],
                "Write root intensity image data",
                '"I_nu"',
            ),
        },
        "ipoleUnpolarizedCoefficientOverride": {
            "effectiveModel": "thermal-Maxwell-Juettner-Leung+-fit",
            "requestedEmissionTypeDoesNotSelectDexterForScalarLane": True,
            "evidence": excerpt(
                ipole_text["src/model_radiation.c"],
                "if (!pol || dist == E_UNPOL)",
                "*aI = *jI / Bnuinv;",
            ),
        },
        "electronDensityNormalization": {
            "ipole": excerpt(
                ipole_text["model/iharm/model.c"],
                "data[n]->ne[i][j][k] =",
            ),
            "blacklight": excerpt(
                blacklight_text["src/radiation_integrator/simulation_coefficients.cpp"],
                "double n_cgs = rho_cgs /",
                "double n_e_cgs =",
            ),
        },
        "blacklightCheckpointFraming": (
            blacklight_checkpoint_source_evidence(blacklight_text)
        ),
    }
    write_json(provenance_dir / "source_evidence.json", source_evidence)

    snapshot_info = inspect_snapshot(snapshot)

    docker_version = run_checked(["docker", "version", "--format", "{{json .}}"])
    (provenance_dir / "docker_version.json").write_bytes(docker_version["stdout"])
    ipole_container = inspect_container(
        image=args.ipole_image,
        expected_id=EXPECTED["ipoleImageId"],
        expected_packages_sha=EXPECTED["ipolePackageInventorySha256"],
        executable=ipole_exe,
        label="ipole",
        provenance_dir=provenance_dir,
    )
    blacklight_container = inspect_container(
        image=args.blacklight_image,
        expected_id=EXPECTED["blacklightImageId"],
        expected_packages_sha=EXPECTED["blacklightPackageInventorySha256"],
        executable=blacklight_exe,
        label="blacklight",
        provenance_dir=provenance_dir,
    )
    exact_ipole_image = ipole_container["contentAddressedRuntimeReference"]
    exact_blacklight_image = blacklight_container[
        "contentAddressedRuntimeReference"
    ]
    blacklight_checkpoint_abi = attest_blacklight_checkpoint_abi(
        image=exact_blacklight_image,
        provenance_dir=provenance_dir,
    )
    ipole_build_attestation = (
        attest_ipole_source_build(
            archive=ipole_archive,
            supplied_executable=ipole_exe,
            image=exact_ipole_image,
            provenance_dir=provenance_dir,
        )
        if args.attest_ipole_build
        else None
    )
    blacklight_build_attestation = (
        attest_blacklight_source_build(
            archive=blacklight_archive,
            supplied_executable=blacklight_exe,
            image=exact_blacklight_image,
            provenance_dir=provenance_dir,
        )
        if args.attest_blacklight_build
        else None
    )

    # Derive and verify the shared length, density, and magnetic scales from
    # each code's pinned constants.
    c_cgs = 2.99792458e10
    blacklight_l_unit = 1.32712440018e26 / (c_cgs * c_cgs) * BLACKLIGHT_MASS_MSUN
    ipole_l_unit = 6.6742e-8 * 1.989e33 / (c_cgs * c_cgs) * IPOLE_MASS_MSUN
    derived_rho = M_UNIT_G / (ipole_l_unit**3)
    derived_b = c_cgs * math.sqrt(4.0 * math.pi * derived_rho)
    ipole_proton_mass_g = 1.67262171e-24
    ipole_electron_mass_g = 9.1093826e-28
    blacklight_proton_mass_g = 1.67262192369e-24
    ipole_ne_per_rho = 1.0 / (ipole_proton_mass_g + ipole_electron_mass_g)
    blacklight_ne_per_rho = 1.0 / blacklight_proton_mass_g
    ne_ratio_ipole_to_blacklight = ipole_ne_per_rho / blacklight_ne_per_rho
    require(relative_difference(ipole_l_unit, blacklight_l_unit) <= 2.0e-15, "r_g equalization failed")
    require(relative_difference(derived_rho, RHO_UNIT_CGS) <= 2.0e-15, "rho normalization failed")
    require(relative_difference(derived_b, B_UNIT_GAUSS) <= 2.0e-15, "B normalization failed")

    case_specs: list[dict[str, Any]] = []
    for index in range(1, args.repeat_count + 1):
        output_name = f"blacklight_scalar_r{index}.npz"
        input_path = inputs_dir / f"blacklight_scalar_r{index}.input"
        input_text = blacklight_input(args.resolution, output_name)
        input_attestation = attest_blacklight_input_diagnostics(
            input_text,
            output_name=output_name,
        )
        input_path.write_text(input_text, encoding="utf-8")
        geodesic_checkpoint, sample_checkpoint = blacklight_checkpoint_names(
            output_name
        )
        case_specs.append({
            "label": f"blacklight_scalar_r{index}", "image": exact_blacklight_image,
            "executable": blacklight_exe, "input": input_path,
            "output": outputs_dir / output_name, "ipole": False,
            "geodesicCheckpoint": outputs_dir / geodesic_checkpoint,
            "sampleCheckpoint": outputs_dir / sample_checkpoint,
            "inputDiagnosticAttestation": input_attestation,
        })
    for index in range(1, args.repeat_count + 1):
        output_name = f"ipole_scalar_dexter_request_r{index}.h5"
        input_path = inputs_dir / f"ipole_scalar_dexter_request_r{index}.par"
        input_path.write_text(
            ipole_input(args.resolution, output_name, emission_type=4, only_unpolarized=True),
            encoding="utf-8",
        )
        case_specs.append({
            "label": f"ipole_scalar_dexter_request_r{index}", "image": exact_ipole_image,
            "executable": ipole_exe, "input": input_path,
            "output": outputs_dir / output_name, "ipole": True,
        })
    pandya_probe_name = "ipole_scalar_pandya_request_probe.h5"
    pandya_probe_input = inputs_dir / "ipole_scalar_pandya_request_probe.par"
    pandya_probe_input.write_text(
        ipole_input(args.resolution, pandya_probe_name, emission_type=1, only_unpolarized=True),
        encoding="utf-8",
    )
    case_specs.append({
        "label": "ipole_scalar_pandya_request_probe", "image": exact_ipole_image,
        "executable": ipole_exe, "input": pandya_probe_input,
        "output": outputs_dir / pandya_probe_name, "ipole": True,
    })
    for index in range(1, args.repeat_count + 1):
        output_name = f"ipole_polarized_dexter_r{index}.h5"
        input_path = inputs_dir / f"ipole_polarized_dexter_r{index}.par"
        input_path.write_text(
            ipole_input(args.resolution, output_name, emission_type=4, only_unpolarized=False),
            encoding="utf-8",
        )
        case_specs.append({
            "label": f"ipole_polarized_dexter_r{index}", "image": exact_ipole_image,
            "executable": ipole_exe, "input": input_path,
            "output": outputs_dir / output_name, "ipole": True,
        })

    runs: dict[str, Any] = {}
    for spec in case_specs:
        runs[spec["label"]] = execute_case(
            label=spec["label"], image=spec["image"], executable=spec["executable"],
            input_path=spec["input"], output_path=spec["output"], snapshot=snapshot,
            inputs_dir=inputs_dir, outputs_dir=outputs_dir, logs_dir=logs_dir,
            ipole=spec["ipole"],
        )

    blacklight_checkpoint_attestations: dict[str, Any] = {}
    for spec in case_specs:
        if spec["ipole"]:
            continue
        geodesic_checkpoint = spec["geodesicCheckpoint"]
        sample_checkpoint = spec["sampleCheckpoint"]
        require(
            geodesic_checkpoint.is_file(),
            f"{spec['label']} did not produce {geodesic_checkpoint}",
        )
        require(
            sample_checkpoint.is_file(),
            f"{spec['label']} did not produce {sample_checkpoint}",
        )
        checkpoint_attestation = parse_checkpoint_pair(
            geodesic_checkpoint,
            sample_checkpoint,
            resolution=args.resolution,
            num_frequencies=1,
            ray_max_steps=RAY_MAX_STEPS,
            simulation_interp=True,
            slow_light_on=False,
            slow_interp=False,
            abi_mapping=blacklight_checkpoint_abi["observed"],
        )
        checkpoint_attestation["configuration"] = {
            **spec["inputDiagnosticAttestation"],
            "inputPath": str(spec["input"]),
            "inputSha256": sha256_file(spec["input"]),
        }
        blacklight_checkpoint_attestations[spec["label"]] = (
            checkpoint_attestation
        )
        runs[spec["label"]].update({
            "geodesicCheckpointPath": str(geodesic_checkpoint),
            "geodesicCheckpointSha256": sha256_file(geodesic_checkpoint),
            "geodesicCheckpointBytes": geodesic_checkpoint.stat().st_size,
            "sampleCheckpointPath": str(sample_checkpoint),
            "sampleCheckpointSha256": sha256_file(sample_checkpoint),
            "sampleCheckpointBytes": sample_checkpoint.stat().st_size,
            "checkpointFramingStatus": checkpoint_attestation["status"],
        })

    first_blacklight_spec = next(
        spec for spec in case_specs if not spec["ipole"]
    )
    checkpoint_mutations = run_checkpoint_mutation_controls(
        first_blacklight_spec["geodesicCheckpoint"],
        first_blacklight_spec["sampleCheckpoint"],
        resolution=args.resolution,
        num_frequencies=1,
        ray_max_steps=RAY_MAX_STEPS,
        simulation_interp=True,
        slow_light_on=False,
        slow_interp=False,
        abi_mapping=blacklight_checkpoint_abi["observed"],
    )
    require(
        checkpoint_mutations["allDetected"],
        f"checkpoint framing mutation controls failed: {checkpoint_mutations}",
    )
    checkpoint_mutations.update(source_hash_mutation)

    numeric_members: dict[str, Any] = {}
    for spec in case_specs:
        output = spec["output"]
        numeric_members[spec["label"]] = (
            h5_numeric_members(output) if spec["ipole"] else npz_numeric_members(output)
        )
    write_json(out / "numeric_member_manifest.json", numeric_members)

    blacklight_repeat = compare_member_manifests(
        numeric_members["blacklight_scalar_r1"],
        numeric_members["blacklight_scalar_r2"],
    )
    ipole_scalar_repeat = compare_member_manifests(
        numeric_members["ipole_scalar_dexter_request_r1"],
        numeric_members["ipole_scalar_dexter_request_r2"],
    )
    ipole_polarized_repeat = compare_member_manifests(
        numeric_members["ipole_polarized_dexter_r1"],
        numeric_members["ipole_polarized_dexter_r2"],
    )
    require(blacklight_repeat["exact"], "Blacklight numeric repeat is not exact")
    require(ipole_scalar_repeat["exact"], "IPOLE scalar numeric repeat is not exact")
    require(ipole_polarized_repeat["exact"], "IPOLE polarized numeric repeat is not exact")

    blacklight = read_blacklight(outputs_dir / "blacklight_scalar_r1.npz", args.resolution)
    ipole = read_ipole(outputs_dir / "ipole_scalar_dexter_request_r1.h5", args.resolution, polarized=False)
    ipole_pandya = read_ipole(outputs_dir / pandya_probe_name, args.resolution, polarized=False)
    ipole_polarized = read_ipole(outputs_dir / "ipole_polarized_dexter_r1.h5", args.resolution, polarized=True)

    scalar_override_equal = (
        np.array_equal(ipole["imageNative"], ipole_pandya["imageNative"])
        and np.array_equal(ipole["tauNative"], ipole_pandya["tauNative"])
        and ipole["fluxUnpolarized"] == ipole_pandya["fluxUnpolarized"]
    )
    require(scalar_override_equal, "IPOLE scalar emission_type override probe was not exact")

    scientific_arrays = {
        "blacklightI": blacklight["image"],
        "blacklightTau": blacklight["tau"],
        "ipoleI": ipole["imageComparison"],
        "ipoleTau": ipole["tauComparison"],
    }
    for label, value in scientific_arrays.items():
        require(bool(np.all(np.isfinite(value))), f"nonfinite value in {label}")
        require(bool(np.all(value >= 0.0)), f"negative value in {label}")
        require(bool(np.any(value > 0.0)), f"no positive signal in {label}")
    for label, value in {
        "blacklightEmission": blacklight["emission"],
        "blacklightLambda": blacklight["lambda"],
    }.items():
        require(bool(np.all(np.isfinite(value))), f"nonfinite value in {label}")

    pol = np.asarray(ipole_polarized["polNative"], dtype=np.float64)
    require(bool(np.all(np.isfinite(pol))), "nonfinite IPOLE polarized result")
    require(bool(np.all(pol[..., 0] >= 0.0)), "negative polarized Stokes I")
    polarized_magnitude = np.sqrt(np.sum(pol[..., 1:4] ** 2, axis=-1))
    stokes_bound_violations = int(np.count_nonzero(polarized_magnitude > pol[..., 0] * (1.0 + 1.0e-10)))
    require(stokes_bound_violations == 0, "polarized solution violates sqrt(Q^2+U^2+V^2) <= I")

    intensity_comparison = compare_arrays(ipole["imageComparison"], blacklight["image"])
    tau_comparison = compare_arrays(ipole["tauComparison"], blacklight["tau"])
    analytic_scale = (
        (CAMERA_WIDTH_M * ipole_l_unit / args.resolution) ** 2
        / ((DISTANCE_PC * 3.085678e18) ** 2)
        / 1.0e-23
    )
    require(relative_difference(ipole["scale"], analytic_scale) <= 2.0e-15, "IPOLE pixel flux scale mismatch")
    require(
        relative_difference(
            float(np.sum(ipole["imageNative"])) * ipole["scale"],
            ipole["fluxUnpolarized"],
        ) <= 2.0e-15,
        "IPOLE raw intensity does not reproduce Ftot_unpol",
    )
    blacklight_flux_jy = float(np.sum(blacklight["image"])) * analytic_scale
    flux_comparison = {
        "ipoleJy": ipole["fluxUnpolarized"],
        "blacklightJyUsingCommonPixelSolidAngle": blacklight_flux_jy,
        "relativeDifferenceIpolReference": relative_difference(blacklight_flux_jy, ipole["fluxUnpolarized"]),
        "relativeDifferenceBlacklightReference": relative_difference(ipole["fluxUnpolarized"], blacklight_flux_jy),
        "commonIntensityToJyPerPixel": analytic_scale,
    }

    stokes_names = ["I", "Q", "U", "V", "faradayDepth"]
    polarized_stats = {name: stats(pol[..., index]) for index, name in enumerate(stokes_names)}
    polarized_stats.update({
        "stokesPhysicalBoundViolations": stokes_bound_violations,
        "polarizedFluxJy": ipole_polarized["fluxPolarized"],
        "scalarUnpolarizedFluxJyInSameRun": ipole_polarized["fluxUnpolarized"],
        "usedInBlacklightScalarEquality": False,
        "claim": "separate full-polarized Dexter coefficient/parallel-transport/solver diagnostic only",
    })

    screening = {
        "intensityNMSE": intensity_comparison["nmseIpolReference"] <= SCREENING_LIMITS["maxIntensityNMSEIpolReference"],
        "tauNMSE": tau_comparison["nmseIpolReference"] <= SCREENING_LIMITS["maxTauNMSEIpolReference"],
        "flux": flux_comparison["relativeDifferenceIpolReference"] <= SCREENING_LIMITS["maxFluxRelativeDifferenceIpolReference"],
        "correlation": intensity_comparison["pearsonCorrelation"] >= SCREENING_LIMITS["minIntensityPearsonCorrelation"],
    }
    promotion_blockers = [
        "16x16 smoke only: no spatial-resolution or integrator convergence sweep",
        "screening thresholds were encoded after exploratory outputs existed, so this is not a blinded publication gate",
        "IPOLE scalar thermal lane forcibly uses Leung+ regardless of requested Pandya/Dexter emission_type",
        "with common rho0, IPOLE divides by m_p+m_e while Blacklight's pure-H closure divides by m_p; electron density differs by about 5.44e-4",
        "the full polarized Dexter lane is a separate diagnostic and has no Blacklight scalar-equality interpretation",
        "no common per-geodesic coefficient trace isolates interpolation, geodesic, coefficient, and transfer-solver differences",
    ]
    if ipole_build_attestation is None:
        promotion_blockers.append(
            "the frozen IPOLE executable was not source-rebuilt during this run; "
            "rerun with --attest-ipole-build for byte-identity attestation"
        )
    if blacklight_build_attestation is None:
        promotion_blockers.append(
            "the frozen Blacklight executable was not source-rebuilt during this run; "
            "rerun with --attest-blacklight-build for byte-identity attestation"
        )
    if not screening["intensityNMSE"]:
        promotion_blockers.append(
            f"intensity NMSE {intensity_comparison['nmseIpolReference']:.9g} exceeds screening limit "
            f"{SCREENING_LIMITS['maxIntensityNMSEIpolReference']:.9g}"
        )
    if not screening["tauNMSE"]:
        promotion_blockers.append(
            f"tau NMSE {tau_comparison['nmseIpolReference']:.9g} exceeds screening limit "
            f"{SCREENING_LIMITS['maxTauNMSEIpolReference']:.9g}"
        )
    if not screening["flux"]:
        promotion_blockers.append(
            f"total intensity/flux differs by {flux_comparison['relativeDifferenceIpolReference']:.3%} "
            "relative to IPOLE"
        )
    if not screening["correlation"]:
        promotion_blockers.append("intensity morphology correlation misses the screening target")

    run_records = {label: record for label, record in sorted(runs.items())}
    process_execution_ledger = {
        "expectedRunCount": len(case_specs),
        "completedRunCount": len(run_records),
        "zeroReturnCodeCount": sum(
            int(record["returnCode"] == 0) for record in run_records.values()
        ),
        "nonzeroReturnCodeCount": sum(
            int(record["returnCode"] != 0) for record in run_records.values()
        ),
        "allExpectedOutputsExist": all(
            Path(record["outputPath"]).is_file()
            and (
                "geodesicCheckpointPath" not in record
                or (
                    Path(record["geodesicCheckpointPath"]).is_file()
                    and Path(record["sampleCheckpointPath"]).is_file()
                )
            )
            for record in run_records.values()
        ),
        "allRunsSucceeded": all(
            record["returnCode"] == 0 for record in run_records.values()
        ),
    }
    artifact_payload = artifact_manifest(
        out,
        exclusions={
            "artifact_manifest.json", "external_grrt_common_snapshot_report.json", "final_manifest.json"
        },
    )
    write_json(out / "artifact_manifest.json", artifact_payload)

    report = {
        "schemaVersion": "blackhole.external-grrt-common-snapshot.v1",
        "generatedAtUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "FAIL-PROMOTION",
        "harnessExecutionPassed": True,
        "scientificPromotion": False,
        "scope": "pinned external IPOLE/Blacklight evolved-SANE common-input diagnostic",
        "claim": (
            "The pinned codes execute deterministically with finite nonnegative scalar I_nu/tau, "
            "and their source-declared image orientation is strongly correlated. The observed "
            "normalization/NMSE disagreement and missing convergence/build attestation prohibit promotion."
        ),
        "codePins": {"ipole": IPOLE_COMMIT, "blacklight": BLACKLIGHT_COMMIT},
        "provenance": {
            "expected": EXPECTED,
            "observed": observed_provenance,
            "source": source_evidence,
            "containers": {"ipole": ipole_container, "blacklight": blacklight_container},
            "ipoleSourceToBinaryAttestation": ipole_build_attestation,
            "blacklightSourceToBinaryAttestation": blacklight_build_attestation,
            "blacklightCheckpointNativeABI": blacklight_checkpoint_abi,
            "dockerVersionSha256": sha256_bytes(docker_version["stdout"]),
            "scriptPath": str(Path(__file__).resolve()),
            "scriptSha256": sha256_file(Path(__file__).resolve()),
            "artifactManifestSha256": sha256_file(out / "artifact_manifest.json"),
            "binarySourceLinkage": (
                "both exact source archives plus pinned containers rebuilt byte-identically in this run"
                if (
                    ipole_build_attestation is not None
                    and blacklight_build_attestation is not None
                )
                else (
                    "hash-pinned supplied binaries plus exact source archives; "
                    "one or more rebuild attestations were not requested"
                )
            ),
        },
        "snapshot": {
            "path": str(snapshot),
            "sha256": observed_provenance["snapshotSha256"],
            "sizeBytes": observed_provenance["snapshotSizeBytes"],
            "hdf5": snapshot_info,
            "classification": "public evolved Illinois/KHARMA SANE a=+0.5 GRMHD snapshot",
        },
        "commonConfiguration": {
            "resolution": [args.resolution, args.resolution],
            "frequencyHz": FREQUENCY_HZ,
            "camera": {
                "type": "pinhole",
                "rM": CAMERA_R_M,
                "thetaDeg": CAMERA_THETA_DEG,
                "phiDeg": CAMERA_PHI_DEG,
                "fovWidthM": CAMERA_WIDTH_M,
                "fastLight": True,
                "blacklightFrequencyNormalization": "camera",
                "distancePcUsedOnlyForSolidAngleFluxIntegration": DISTANCE_PC,
            },
            "electronClosure": {
                "Rlow": R_LOW,
                "Rhigh": R_HIGH,
                "betaCrit": BETA_CRIT,
                "snapshotGamma": SNAPSHOT_GAMMA,
                "ionGamma": ION_GAMMA,
                "electronGamma": ELECTRON_GAMMA,
                "plasmaMu": 0.5,
                "electronToIonNumberRatio": 1.0,
                "compositionInterpretation": "fully-ionized-hydrogen-X=1",
                "localPlasmaScalarsBitIdentical": False,
            },
            "sigmaCut": SIGMA_CUT,
            "blacklightPlasmaUseP": False,
            "units": {
                "blacklightMassMsun": BLACKLIGHT_MASS_MSUN,
                "ipoleMassMsun": IPOLE_MASS_MSUN,
                "mUnitG": M_UNIT_G,
                "rhoUnitGPerCm3": RHO_UNIT_CGS,
                "bUnitGauss": B_UNIT_GAUSS,
                "blacklightLengthUnitCm": blacklight_l_unit,
                "ipoleLengthUnitCm": ipole_l_unit,
                "lengthUnitRelativeDifference": relative_difference(ipole_l_unit, blacklight_l_unit),
                "derivedRhoUnitGPerCm3": derived_rho,
                "derivedBUnitGauss": derived_b,
            },
        },
        "orientationContract": source_evidence["orientation"],
        "coefficientDisclosure": {
            **source_evidence["ipoleUnpolarizedCoefficientOverride"],
            "emissionType1Vs4ScalarNumericEquality": scalar_override_equal,
            "scalarComparisonLane": "IPOLE Leung-effective unpolarized vs Blacklight thermal Stokes-I implementation",
            "polarizedDexterLaneUsedForScalarEquality": False,
            "electronDensityNormalization": {
                "intendedComposition": "fully-ionized-hydrogen-X=1",
                "commonRhoUnit": True,
                "localElectronDensityBitIdentical": False,
                "ipoleFormula": "n_e = rho_cgs / (m_p_IPOLE + m_e_IPOLE), Ne_factor=1 for this snapshot",
                "blacklightFormula": "n_e = rho_cgs / m_p_Blacklight for mu=0.5 and n_e/n_i=1",
                "ipoleProtonMassG": ipole_proton_mass_g,
                "ipoleElectronMassG": ipole_electron_mass_g,
                "blacklightProtonMassG": blacklight_proton_mass_g,
                "ipoleToBlacklightRatio": ne_ratio_ipole_to_blacklight,
                "relativeDeficit": 1.0 - ne_ratio_ipole_to_blacklight,
                "sourceEvidence": source_evidence["electronDensityNormalization"],
            },
            "scalarLogNaNDisclosure": (
                "IPOLE's only_unpolarized lane prints LP/CP=nan because polarized Ftot is intentionally zero; "
                "the HDF5 scalar I_nu and tau arrays are independently required finite and nonnegative"
            ),
        },
        "runs": run_records,
        "blacklightPristineCheckpointIdentity": {
            "status": "PASS-IDENTITY-ARTIFACTS",
            "scientificEqualityScoreAuthorized": False,
            "externalSourcePatched": False,
            "configurationMechanism": (
                "pristine documented input keys only: checkpoint_geodesic_save, "
                "checkpoint_sample_save, output_camera, image_tau, image_emission, "
                "and image_lambda"
            ),
            "nativeABI": blacklight_checkpoint_abi,
            "sourceFramingEvidence": source_evidence[
                "blacklightCheckpointFraming"
            ],
            "checkpointAttestations": blacklight_checkpoint_attestations,
            "mutationControls": checkpoint_mutations,
            "outputMembersRequired": [
                "directions",
                "tau",
                "emission",
                "lambda",
            ],
            "claimBoundary": (
                "These artifacts expose pristine Blacklight camera rays, geodesic "
                "samples, native snapshot-query indices/fractions, optical depth, "
                "emission, and affine parameter. They do not establish equality "
                "with project rays, primitives, coefficients, or transfer."
            ),
        },
        "terminalLedger": {
            "processExecution": process_execution_ledger,
            "rayTerminalClassification": {
                "ipoleAvailable": False,
                "blacklightAvailable": False,
                "commonCategoricalMapAvailable": False,
                "reason": (
                    "these pristine output modes export I_nu/tau but no shared "
                    "per-pixel capture/escape/step-limit classification"
                ),
            },
            "exactCrossCodeRayTerminalComparisonAuthorized": False,
        },
        "determinism": {
            "definition": "exact equality of every numeric NPZ/HDF5 member; container bytes may include format metadata",
            "blacklightScalar": blacklight_repeat,
            "ipoleScalar": ipole_scalar_repeat,
            "ipolePolarizedDexter": ipole_polarized_repeat,
            "numericMemberManifestPath": str(out / "numeric_member_manifest.json"),
            "numericMemberManifestSha256": sha256_file(out / "numeric_member_manifest.json"),
        },
        "scalarDiagnostics": {
            "finiteNonnegative": True,
            "rawSpecificIntensityCgs": {
                "units": "erg s^-1 cm^-2 Hz^-1 sr^-1",
                "sumMeaning": "raw sum over pixels; not a flux until multiplied by the separately reported common pixel solid angle",
                "ipoleSourceNative": stats(ipole["imageNative"]),
                "ipoleComparisonOrientation": stats(ipole["imageComparison"]),
                "blacklight": stats(blacklight["image"]),
            },
            "opticalDepth": {
                "ipoleSourceNative": stats(ipole["tauNative"]),
                "ipoleComparisonOrientation": stats(ipole["tauComparison"]),
                "blacklight": stats(blacklight["tau"]),
            },
            "intensityComparison": intensity_comparison,
            "tauComparison": tau_comparison,
            "fluxComparison": flux_comparison,
        },
        "observableCompatibility": {
            "rawSpecificIntensity": {
                "nominalUnitsAndPixelOrientationCompatible": True,
                "coefficientAndPlasmaDefinitionExact": False,
                "scientificEqualityScoreAuthorized": False,
            },
            "opticalDepth": {
                "nominalDimensionlessObservableCompatible": True,
                "coefficientAndElectronDensityDefinitionExact": False,
                "scientificEqualityScoreAuthorized": False,
            },
            "integratedFluxDensity": {
                "commonPixelSolidAngleApplied": True,
                "absoluteEqualityScoreAuthorized": False,
            },
            "polarization": {
                "ipoleDexterDiagnosticAvailable": True,
                "matchingBlacklightLaneExecuted": False,
                "crossCodeEqualityScoreAuthorized": False,
            },
            "rayTerminalMap": {
                "matchingCategoricalObservableAvailable": False,
                "crossCodeEqualityScoreAuthorized": False,
            },
        },
        "polarizedDexterDiagnostic": polarized_stats,
        "screening": {
            "limits": SCREENING_LIMITS,
            "limitsDeclaredBeforeThisHarnessExecution": True,
            "historicalExploratoryOutputsExisted": True,
            "publicationThresholdPredeclaredBeforeAllObservations": False,
            "checks": screening,
        },
        "promotionBlockers": promotion_blockers,
    }
    report_path = out / "external_grrt_common_snapshot_report.json"
    write_json(report_path, report)

    final_payload = artifact_manifest(out, exclusions={"final_manifest.json"})
    write_json(out / "final_manifest.json", final_payload)

    print(json.dumps({
        "status": report["status"],
        "harnessExecutionPassed": True,
        "report": str(report_path),
        "reportSha256": sha256_file(report_path),
        "finalManifest": str(out / "final_manifest.json"),
        "finalManifestSha256": sha256_file(out / "final_manifest.json"),
        "intensityNMSEIpolReference": intensity_comparison["nmseIpolReference"],
        "intensityPearsonCorrelation": intensity_comparison["pearsonCorrelation"],
        "fluxRelativeDifferenceIpolReference": flux_comparison["relativeDifferenceIpolReference"],
        "tauNMSEIpolReference": tau_comparison["nmseIpolReference"],
    }, indent=2, sort_keys=True))
    return 0, report_path


def main() -> int:
    args = parse_args()
    try:
        if args.blacklight_checkpoint_identity_only:
            return benchmark_blacklight_checkpoint_identity(args)[0]
        return benchmark(args)[0]
    except Exception as error:
        out = args.out.expanduser().resolve()
        if out.is_dir():
            failure = {
                "schemaVersion": "blackhole.external-grrt-common-snapshot.failure.v1",
                "generatedAtUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
                "status": "FAIL-EXECUTION",
                "error": str(error),
                "traceback": traceback.format_exc(),
                "scriptSha256": sha256_file(Path(__file__).resolve()),
            }
            write_json(out / "failure_report.json", failure)
            print(f"failure report: {out / 'failure_report.json'}", file=sys.stderr)
        print(f"FAIL-EXECUTION: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
