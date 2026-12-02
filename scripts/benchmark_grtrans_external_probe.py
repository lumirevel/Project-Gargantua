#!/usr/bin/env python3
"""Build and execute a pinned full grtrans THINDISK smoke benchmark.

This is deliberately a scoped external-executable gate.  It proves that the
exact pinned grtrans revision can be built without tracked-source patches and
that its 256-pixel unpolarized THINDISK fixture plus one selected geodesic
event execute reproducibly.  It does *not* compare Project-Gargantua's
production Metal renderer, image, spectrum, or transfer coefficients.

The reference is built in a digest-pinned Linux/arm64 container because the
installed macOS GNU Fortran 13 toolchain rejects the 2021 source's legacy
NAMELIST declaration order.  Evidence is written outside the repository.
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
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_grtrans_external_probe")

GRTRANS_URL = "https://github.com/jadexter/grtrans.git"
GRTRANS_COMMIT = "c76cb11fa1396516f38ba6f972c68fbb5b5ae984"
GRTRANS_GIT_ARCHIVE_SHA256 = (
    "252cb97c1a1353de24c01d281276d1f09155c3c057ffdcb26f285c6477ea8473"
)
# GitHub-generated archive recorded in the promotion matrix.  The executable
# gate uses the deterministic local git-archive identity above.
GRTRANS_MATRIX_SOURCE_ARCHIVE_SHA256 = (
    "2ef3209905662afc90f6b3cd50840238e7f16fac8a1fb0078fdafde834f63dd8"
)

BASE_IMAGE = (
    "ubuntu@sha256:8feb4d8ca5354def3d8fce243717141ce31e2c428701f6682bd2fafe15388214"
)
BASE_IMAGE_ID = (
    "sha256:674fd86895a6dffb4ee9bb0ffb45a993e135df0f9e6c6956460f305a8f540d9d"
)
CONTAINER_PLATFORM = "linux/arm64"

EXPECTED_PACKAGES = {
    "gfortran": "4:9.3.0-1ubuntu2",
    "gfortran-9": "9.4.0-1ubuntu1~20.04.2",
    "libcfitsio-dev": "3.470-3",
    "libcfitsio8": "3.470-3",
    "make": "4.2.1-1.2",
}

EXPECTED_HASHES = {
    "Makefile.top": "d9c5762f77a76bcfdd08d4b121f3fd5b68ef57b4ef12d6ae7811a10c82560e61",
    "inputs_min.in": "ee54767e0e8b0eb72e69ca9a616247b5dda796e499c7ff3f753fd23df8e8bc46",
    "inputs_geo.in": "d49faccd91b12e3cc0936d9c31cd1749444d18322a20ecb7401947dd47c62db2",
    "files_min.in": "dc6eabe6eee3c4af20c539435d380ae0ae3242c8f66e6a830fbe1cfa0e30bc98",
    "files_geo.in": "baa234631dbd0e4a4c01231f6d7c69ca90cc33083d54d3305c2c40b18248809f",
    "grtrans_binary": "b088fd8cc091263fe8b20c03c29701d4319fb5c106a6e361093eb5d5a6155bc9",
    "thin_min_raw": "1d21e43997d96d8de76a3dc92d54f8b08373bdec825570b005c48fdcce88e767",
}

# geo_ray.raw contains camera-coordinate slots for 255 pixels that grtrans does
# not initialize when i1=i2=89.  Consequently a whole-file hash would gate
# undefined bytes, not physics.  The selected, initialized ray is serialized
# below into a deterministic JSON record and that record is the hard gate.
EXPECTED_SELECTED_RAY_SHA256 = (
    "eba2bd1df39fb18fe91449a9f3db1b168036b26b3461487d1d99400f767377ff"
)


MAKEFILE_TOP = """# Reproducible Linux build configuration for the external grtrans probe.
USEINTEL=0
USEGNU=1
DEBUG=0
XEONPHI=0
PROFILE=0
CFITSIODIR=/usr/lib/aarch64-linux-gnu
GRTRANSDIR=/src
"""

INPUTS_MIN = """&geodata
 standard=2,
 mumin=0.5,
 mumax=0.5,
 nmu=1,
 phi0=-0.5,
 spin=0.9,
 uout=0.01,
 uin=1.0,
 rcut=1.0,
 nrotype=2,
 gridvals=-15.0,15.0,-15.0,15.0,
 nn=16,16,1,
 i1=1,
 i2=256,
 extra=0,
 debug=0,
/
&fluiddata
 fname='THINDISK',
 dt=5.0,
 nt=1,
 nload=1,
 nmdot=1,
 mdotmin=1.5e15,
 mdotmax=1.5e15,
 sigcut=1.0e10,
/
&emisdata
 ename='BB',
 mbh=10.0,
 nfreq=1,
 fmin=2.41e17,
 fmax=2.41e17,
 muval=0.25,
 gmin=100.0,
 gmax=1.0e5,
 p1=3.5,
 p2=3.5,
 jetalpha=0.02,
 stype='const',
 delta=1.0,
 nweights=1,
 coefindx=1,1,1,1,1,1,1,
/
&general
 use_geokerr=.true.,
 nvals=1,
 iname='lsoda',
 cflag=0,
/
&harm
 fdfile='unused',
 fgfile='unused',
 fhfile='unused',
 fnt=1,
 fnfiles=1,
 findf=1,
 fjonfix=1,
 foffset=0,
 fsim='unused',
 fdindf=1,
 fmagcrit=0,
 fscalefac=1.0,
/
&analytic
 fnw=500,
 fwmin=1.0e-4,
 fwmax=1.0e4,
 fnfreq_tab=100,
 ffmin=3.33333333333e16,
 ffmax=9.0e19,
 frmax=1.0e4,
 fnr=500,
 fsigt=0.4,
 ffcol=1.7,
 frspot=1.5,
 fr0spot=6.0,
 fn0spot=1.0e4,
 ftscl=1.0,
 frscl=6.0,
 fmdot=0.1,
 fnscl=3.0e7,
 fnnthscl=8.0e4,
 fnnthp=2.9,
 fbeta=10.0,
 fbl06=0,
 fnp=0.0,
 ftp=0.0,
 frin=-1.0,
 frout=1.0e8,
 fthin=-10.0,
 fthout=10.0,
 fphiin=0.0,
 fphiout=1.0e4,
/
"""

INPUTS_GEO = INPUTS_MIN.replace(
    " i1=1,\n i2=256,\n extra=0,\n debug=0,",
    " i1=89,\n i2=89,\n extra=0,\n debug=1,",
)

FILES_MIN = """&files
 ifile='inputs_min.in',
 ofile='/evidence/thin_min.out',
/
"""

FILES_GEO = """&files
 ifile='inputs_geo.in',
 ofile='/evidence/geo_ray.out',
/
"""

CONTAINER_SCRIPT = r'''#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

apt-get update > /evidence/apt.log 2>&1
apt-get install -y --no-install-recommends \
  ca-certificates \
  file \
  gfortran=4:9.3.0-1ubuntu2 \
  gfortran-9=9.4.0-1ubuntu1~20.04.2 \
  libcfitsio-dev=3.470-3 \
  libcfitsio8=3.470-3 \
  make=4.2.1-1.2 >> /evidence/apt.log 2>&1

{
  uname -a
  dpkg --print-architecture
  gfortran --version
  make --version
  dpkg-query -W -f='${Package} ${Version} ${Architecture}\n' \
    gfortran gfortran-9 libcfitsio-dev libcfitsio8 libgfortran5 make
} > /evidence/linux_environment.txt

make -C /src clean > /evidence/make_clean.log 2>&1
make -C /src grtrans > /evidence/linux_build.log 2>&1

{
  file /src/grtrans
  ldd /src/grtrans
  sha256sum /src/grtrans /evidence/linux_build.log
} > /evidence/linux_binary.txt

move_padded_output() {
  local prefix="$1"
  local destination="$2"
  local count=0
  while IFS= read -r -d '' candidate; do
    mv -- "$candidate" "$destination"
    count=$((count + 1))
  done < <(find /evidence -maxdepth 1 -type f -name "${prefix}*" -print0)
  if [[ "$count" -ne 1 ]]; then
    printf 'expected one padded output for %s; found %d\n' "$prefix" "$count" >&2
    return 41
  fi
}

cp /src/files_min.in /src/files.in
OMP_NUM_THREADS=1 /src/grtrans > /evidence/thin_min_stdout.log 2>&1
move_padded_output thin_min.out /evidence/thin_min.raw

OMP_NUM_THREADS=1 /src/grtrans > /evidence/thin_min_repeat_stdout.log 2>&1
move_padded_output thin_min.out /evidence/thin_min_repeat.raw

cp /src/files_geo.in /src/files.in
OMP_NUM_THREADS=1 /src/grtrans > /evidence/geo_ray_stdout.log 2>&1
move_padded_output geo_ray.out /evidence/geo_ray.raw
cp /src/geodebug.out /evidence/geodebug_ray89.txt

sha256sum \
  /evidence/thin_min.raw \
  /evidence/thin_min_repeat.raw \
  /evidence/geo_ray.raw \
  /evidence/geodebug_ray89.txt > /evidence/raw_sha256.txt
'''


class BenchmarkBlocked(RuntimeError):
    """Raised when the exact external execution cannot be established."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--docker", default="docker")
    parser.add_argument(
        "--reference-root",
        type=Path,
        help="Existing exact grtrans checkout; default is OUT/reference",
    )
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def run(
    command: Sequence[str],
    *,
    cwd: Path = ROOT,
    check: bool = True,
    input_bytes: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        list(command),
        cwd=str(cwd),
        input=input_bytes,
        capture_output=True,
        check=check,
    )


def run_text(
    command: Sequence[str],
    *,
    cwd: Path = ROOT,
    check: bool = True,
) -> str:
    return run(command, cwd=cwd, check=check).stdout.decode("utf-8", "replace").strip()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_exact(path: Path, text: str, expected_sha256: str) -> None:
    path.write_text(text, encoding="utf-8")
    actual = sha256_file(path)
    if actual != expected_sha256:
        raise BenchmarkBlocked(
            f"generated fixture hash mismatch for {path.name}: {actual} != {expected_sha256}"
        )


def project_identity() -> dict[str, Any]:
    head = run_text(["git", "rev-parse", "HEAD"])
    status = run(["git", "status", "--porcelain=v1", "-z"]).stdout
    diff = run(["git", "diff", "--binary", "HEAD"]).stdout
    return {
        "root": str(ROOT),
        "commit": head,
        "dirty": bool(status),
        "statusSha256": sha256_bytes(status),
        "statusEntryCount": len([entry for entry in status.split(b"\0") if entry]),
        "trackedDiffSha256": sha256_bytes(diff),
        "benchmarkScriptSha256": sha256_file(Path(__file__).resolve()),
    }


def ensure_reference(reference_root: Path) -> dict[str, Any]:
    if not reference_root.exists():
        reference_root.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--no-checkout", GRTRANS_URL, str(reference_root)])
        run(["git", "checkout", "--detach", GRTRANS_COMMIT], cwd=reference_root)
    if not (reference_root / ".git").exists():
        raise BenchmarkBlocked(f"not a git checkout: {reference_root}")

    head = run_text(["git", "rev-parse", "HEAD"], cwd=reference_root)
    if head != GRTRANS_COMMIT:
        raise BenchmarkBlocked(
            f"grtrans checkout is {head}, expected {GRTRANS_COMMIT}; refusing to mutate it"
        )
    tracked_diff = run(["git", "diff", "--binary", "HEAD"], cwd=reference_root).stdout
    if tracked_diff:
        raise BenchmarkBlocked("pinned grtrans checkout has tracked source modifications")
    archive = run(["git", "archive", "--format=tar", "HEAD"], cwd=reference_root).stdout
    archive_sha = sha256_bytes(archive)
    if archive_sha != GRTRANS_GIT_ARCHIVE_SHA256:
        raise BenchmarkBlocked(
            f"grtrans git archive mismatch: {archive_sha} != {GRTRANS_GIT_ARCHIVE_SHA256}"
        )
    remote = run_text(["git", "remote", "get-url", "origin"], cwd=reference_root)
    return {
        "root": str(reference_root),
        "repository": remote,
        "commit": head,
        "trackedSourceModified": False,
        "gitArchiveSha256": archive_sha,
        "matrixGithubArchiveSha256": GRTRANS_MATRIX_SOURCE_ARCHIVE_SHA256,
        "commitSubject": run_text(
            ["git", "log", "-1", "--format=%s"], cwd=reference_root
        ),
        "commitAuthorDate": run_text(
            ["git", "log", "-1", "--format=%aI"], cwd=reference_root
        ),
    }


def prepare_reference_files(reference_root: Path, out_dir: Path) -> dict[str, str]:
    generated = {
        "Makefile.top": (MAKEFILE_TOP, EXPECTED_HASHES["Makefile.top"]),
        "inputs_min.in": (INPUTS_MIN, EXPECTED_HASHES["inputs_min.in"]),
        "inputs_geo.in": (INPUTS_GEO, EXPECTED_HASHES["inputs_geo.in"]),
        "files_min.in": (FILES_MIN, EXPECTED_HASHES["files_min.in"]),
        "files_geo.in": (FILES_GEO, EXPECTED_HASHES["files_geo.in"]),
    }
    hashes: dict[str, str] = {}
    for name, (text, expected) in generated.items():
        path = reference_root / name
        write_exact(path, text, expected)
        hashes[name] = sha256_file(path)
    container_script = out_dir / "container_run.sh"
    container_script.write_text(CONTAINER_SCRIPT, encoding="utf-8")
    container_script.chmod(0o755)
    hashes["container_run.sh"] = sha256_file(container_script)
    return hashes


def clean_known_outputs(out_dir: Path) -> None:
    names = {
        "apt.log",
        "make_clean.log",
        "linux_environment.txt",
        "linux_build.log",
        "linux_binary.txt",
        "thin_min.raw",
        "thin_min_repeat.raw",
        "thin_min_stdout.log",
        "thin_min_repeat_stdout.log",
        "geo_ray.raw",
        "geo_ray_stdout.log",
        "geodebug_ray89.txt",
        "raw_sha256.txt",
        "docker_stdout.log",
        "docker_stderr.log",
        "grtrans_external_probe_metrics.json",
        "grtrans_external_probe_manifest.json",
        "GRTRANS_EXTERNAL_PROBE_REPORT.md",
        "geodesic_prefix.json",
        "selected_ray_record.json",
    }
    for child in out_dir.iterdir():
        if child.name in names or child.name.startswith("thin_min.out") or child.name.startswith(
            "geo_ray.out"
        ):
            if child.is_file() or child.is_symlink():
                child.unlink()


def execute_container(
    docker: str, reference_root: Path, out_dir: Path
) -> dict[str, Any]:
    try:
        version = run([docker, "version"])
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        raise BenchmarkBlocked(f"Docker daemon is unavailable: {exc}") from exc

    pull = run([docker, "pull", "--platform", CONTAINER_PLATFORM, BASE_IMAGE])
    inspect_raw = run([docker, "image", "inspect", BASE_IMAGE]).stdout
    inspect = json.loads(inspect_raw.decode("utf-8"))[0]
    image_id = str(inspect.get("Id", ""))
    repo_digests = [str(value) for value in inspect.get("RepoDigests", [])]
    if image_id != BASE_IMAGE_ID:
        raise BenchmarkBlocked(f"base image ID mismatch: {image_id} != {BASE_IMAGE_ID}")
    if BASE_IMAGE not in repo_digests:
        raise BenchmarkBlocked(
            f"base image RepoDigests do not contain the pin {BASE_IMAGE}: {repo_digests}"
        )

    command = [
        docker,
        "run",
        "--rm",
        "--platform",
        CONTAINER_PLATFORM,
        "-v",
        f"{reference_root.resolve()}:/src",
        "-v",
        f"{out_dir.resolve()}:/evidence",
        "-w",
        "/src",
        BASE_IMAGE,
        "/evidence/container_run.sh",
    ]
    completed = run(command, check=False)
    (out_dir / "docker_stdout.log").write_bytes(completed.stdout)
    (out_dir / "docker_stderr.log").write_bytes(completed.stderr)
    if completed.returncode != 0:
        raise BenchmarkBlocked(
            "pinned grtrans container failed with exit "
            f"{completed.returncode}; see docker_stdout.log/docker_stderr.log"
        )

    return {
        "dockerClientServer": version.stdout.decode("utf-8", "replace"),
        "pullStdoutSha256": sha256_bytes(pull.stdout),
        "baseImage": BASE_IMAGE,
        "baseImageId": image_id,
        "repoDigests": repo_digests,
        "platform": CONTAINER_PLATFORM,
        "dockerRunCommand": command,
        "dockerRunExitCode": completed.returncode,
        "dockerStdoutSha256": sha256_bytes(completed.stdout),
        "dockerStderrSha256": sha256_bytes(completed.stderr),
    }


def parse_packages(path: Path) -> dict[str, dict[str, str]]:
    packages: dict[str, dict[str, str]] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[0] in {
            "gfortran",
            "gfortran-9",
            "libcfitsio-dev",
            "libcfitsio8",
            "libgfortran5",
            "make",
        }:
            packages[fields[0]] = {"version": fields[1], "architecture": fields[2]}
    return packages


def read_record(blob: bytes, offset: int) -> tuple[bytes, int]:
    if offset + 8 > len(blob):
        raise BenchmarkBlocked("truncated Fortran sequential record")
    size = struct.unpack_from("<i", blob, offset)[0]
    if size < 0 or offset + 8 + size > len(blob):
        raise BenchmarkBlocked(f"invalid Fortran record size {size}")
    offset += 4
    payload = blob[offset : offset + size]
    offset += size
    closing = struct.unpack_from("<i", blob, offset)[0]
    offset += 4
    if closing != size:
        raise BenchmarkBlocked(f"Fortran record marker mismatch: {size} != {closing}")
    return payload, offset


def parse_grtrans_raw(path: Path) -> dict[str, Any]:
    blob = path.read_bytes()
    offset = 0
    payload, offset = read_record(blob, offset)
    nx, ny, nvals = struct.unpack("<3i", payload)
    payload, offset = read_record(blob, offset)
    nkey = struct.unpack("<i", payload)[0]
    keys: list[float] = []
    for _ in range(nkey):
        payload, offset = read_record(blob, offset)
        keys.append(float(struct.unpack("<f", payload)[0]))
    payload, offset = read_record(blob, offset)
    ab_values = struct.unpack(f"<{len(payload) // 4}f", payload)
    ab = [tuple(map(float, ab_values[index : index + 2])) for index in range(0, len(ab_values), 2)]
    payload, offset = read_record(blob, offset)
    intensity_values = struct.unpack(f"<{len(payload) // 4}f", payload)
    intensity = [
        tuple(map(float, intensity_values[index : index + nvals]))
        for index in range(0, len(intensity_values), nvals)
    ]
    if offset != len(blob):
        raise BenchmarkBlocked(f"unparsed trailing raw bytes: {len(blob) - offset}")
    if len(ab) != nx * ny or len(intensity) != nx * ny:
        raise BenchmarkBlocked("raw camera dimensions do not match record payload")
    da = ab[nx][0] - ab[0][0] if ny > 1 else ab[1][0] - ab[0][0]
    db = ab[1][1] - ab[0][1] if ny > 1 else 0.0
    return {
        "path": str(path),
        "nx": nx,
        "ny": ny,
        "nvals": nvals,
        "nkey": nkey,
        "keys": keys,
        "ab": ab,
        "intensity": intensity,
        "da": da,
        "db": db,
        "fileBytes": len(blob),
        "sha256": sha256_file(path),
    }


def parse_geodesic_prefix(path: Path) -> dict[str, Any]:
    tokens = path.read_text(encoding="utf-8", errors="replace").split()
    values: list[float] = []
    for token in tokens:
        try:
            values.append(float(token.replace("D", "E").replace("d", "e")))
        except ValueError:
            continue
    if len(values) < 22:
        raise BenchmarkBlocked("grtrans geodebug output lacks the frozen 22-value prefix")

    npts = int(values[0])
    nitems = int(values[1])
    alpha, beta = values[2:4]
    su, sm = values[4:6]
    source_mdot, mass_msun = values[6:8]
    spin, mu_obs = values[9:11]
    affine = values[11]
    t, radius, theta, phi = values[12:16]
    kt, kr, ktheta, kphi = values[16:20]
    tpr, tpm = values[20:22]

    sin_theta = math.sin(theta)
    cos_theta = math.cos(theta)
    sigma = radius * radius + spin * spin * cos_theta * cos_theta
    delta = radius * radius - 2.0 * radius + spin * spin
    gtt = -(1.0 - 2.0 * radius / sigma)
    gtphi = -2.0 * spin * radius * sin_theta * sin_theta / sigma
    grr = sigma / delta
    gtheta = sigma
    gphiphi = sin_theta * sin_theta * (
        radius * radius
        + spin * spin
        + 2.0 * spin * spin * radius * sin_theta * sin_theta / sigma
    )
    null_terms = [
        gtt * kt * kt,
        2.0 * gtphi * kt * kphi,
        grr * kr * kr,
        gtheta * ktheta * ktheta,
        gphiphi * kphi * kphi,
    ]
    null_residual = math.fsum(null_terms)
    scaled_null = abs(null_residual) / math.fsum(abs(value) for value in null_terms)
    p_t = gtt * kt + gtphi * kphi
    p_phi = gtphi * kt + gphiphi * kphi
    p_theta = gtheta * ktheta
    energy = -p_t
    carter = p_theta * p_theta + cos_theta * cos_theta * (
        p_phi * p_phi / (sin_theta * sin_theta) - spin * spin * energy * energy
    )
    expected_lz = -alpha * math.sqrt(1.0 - mu_obs * mu_obs)
    expected_q = beta * beta + mu_obs * mu_obs * (alpha * alpha - spin * spin)

    return {
        "rawPath": str(path),
        "rawSha256": sha256_file(path),
        "consumedPrefixValues": values[:22],
        "consumedPrefixValueCount": 22,
        "npts": npts,
        "nitemsHeader": nitems,
        "alphaBetaM": [alpha, beta],
        "suSm": [su, sm],
        "sourceMdotParameterGps": source_mdot,
        "blackHoleMassSolar": mass_msun,
        "spinAOverM": spin,
        "observerMuCosI": mu_obs,
        "affineValue": affine,
        "eventBL": {"tM": t, "rM": radius, "thetaRad": theta, "phiRad": phi},
        "futureDirectedKContravariantBL": [kt, kr, ktheta, kphi],
        "projectBackwardQContravariantBL": [-kt, -kr, -ktheta, -kphi],
        "turningPointFlagsTprTpm": [tpr, tpm],
        "metricSignature": "-+++",
        "energyMinusPt": energy,
        "lzPphi": p_phi,
        "lzOverE": p_phi / energy,
        "carterQOverE2": carter / (energy * energy),
        "screenExpectedLzOverE": expected_lz,
        "screenExpectedQOverE2": expected_q,
        "lzScreenAbsError": abs(p_phi / energy - expected_lz),
        "qScreenAbsError": abs(carter / (energy * energy) - expected_q),
        "nullResidual": null_residual,
        "scaledNullResidual": scaled_null,
        "scopeWarning": (
            "Only the first 22 scalar values are consumed. Later THINDISK debug slots "
            "include undefined magnetic/plasma fields and are not physical evidence."
        ),
    }


def canonical_selected_ray_record(
    thin: dict[str, Any], geo: dict[str, Any], prefix: dict[str, Any]
) -> dict[str, Any]:
    """Return only initialized, stable evidence for the selected ray.

    The full single-ray Fortran output is retained and hashed in the manifest,
    but it is intentionally not an equality gate because unselected camera
    coordinate slots are unwritten by this legacy output path.
    """

    pixel_index = 88
    return {
        "schema": "grtrans_selected_ray_record_v1",
        "referenceCommit": GRTRANS_COMMIT,
        "inputSha256": EXPECTED_HASHES["inputs_geo.in"],
        "pixelOneBased": pixel_index + 1,
        "rawHeader": {
            "nx": geo["nx"],
            "ny": geo["ny"],
            "nvals": geo["nvals"],
            "nkey": geo["nkey"],
            "keysFloat32": geo["keys"],
        },
        "selectedPixel": {
            "alphaBetaMFloat32": list(geo["ab"][pixel_index]),
            "intensityFloat32": list(geo["intensity"][pixel_index]),
        },
        "fullImageSelectedPixel": {
            "alphaBetaMFloat32": list(thin["ab"][pixel_index]),
            "intensityFloat32": list(thin["intensity"][pixel_index]),
        },
        "geodebugConsumedPrefixValues": prefix["consumedPrefixValues"],
        "scope": (
            "Initialized pixel 89 and the frozen first 22 geodebug scalars only; "
            "unselected camera-coordinate slots and later undefined plasma slots excluded."
        ),
    }


def common_event_contract(prefix: dict[str, Any]) -> dict[str, Any]:
    alpha, beta = prefix["alphaBetaM"]
    mu = prefix["observerMuCosI"]
    spin = prefix["spinAOverM"]
    # This is the exact finite truncation used by the pinned geokerr source for
    # the frozen +/-15M rectangular screen.  Its ABMAX expression squares the
    # extrema twice; the contract preserves what the reference executed.
    abmax = max(15.0**2, 15.0**2) ** 2 + max(15.0**2, 15.0**2) ** 2
    observer_u = min(1.0e-4, 1.0 / (100.0 * abmax))
    return {
        "name": "grtrans-c76cb11-screen-event-v1",
        "metric": "Kerr",
        "coordinates": "Boyer-Lindquist (t,r,theta,phi)",
        "signature": "-+++",
        "geometricUnits": "G=M=c=1",
        "spinAOverM": spin,
        "observer": {
            "rM": 1.0 / observer_u,
            "thetaRad": math.acos(mu),
            "phiRad": -0.5,
            "muCosI": mu,
            "geokerrU0Rule": "u0=min(1e-4,1/(FAC*ABMAX)); FAC=100",
            "rectangularGridBoundsM": [-15.0, 15.0, -15.0, 15.0],
        },
        "screen": {
            "alphaM": alpha,
            "betaM": beta,
            "mapping": [
                "Lz/E=-alpha*sqrt(1-mu^2)",
                "Q/E^2=beta^2-(a^2-alpha^2)*mu^2",
            ],
        },
        "futurePhotonConstants": {
            "E": prefix["energyMinusPt"],
            "LzOverE": prefix["lzOverE"],
            "QOverE2": prefix["carterQOverE2"],
            "radialPolarSignsSuSm": prefix["suSm"],
        },
        "projectBackwardConvention": {
            "traceTangent": "q=-k",
            "eventQContravariantBL": prefix["projectBackwardQContravariantBL"],
            "transferPhoton": "reconstruct future-directed k=-q before k.u",
        },
        "expectedFirstEquatorialEvent": {
            "rM": prefix["eventBL"]["rM"],
            "thetaRad": prefix["eventBL"]["thetaRad"],
            "phiRad": prefix["eventBL"]["phiRad"],
            "futureDirectedKContravariantBL": prefix[
                "futureDirectedKContravariantBL"
            ],
        },
        "productionMetalFollowUp": {
            "requiredInitializer": (
                "Construct the finite-observer ray from the frozen E,Lz,Q and signs; "
                "do not assume an ordinary finite-FOV pixel reproduces geokerr's "
                "asymptotic screen mapping."
            ),
            "requiredExports": [
                "initial observer event and tetrad",
                "q^mu and p_mu",
                "E, Lz, Q and k.k histories",
                "first equatorial event and interpolated future k=-q",
                "accepted/rejected step and local-error histories",
            ],
            "compare": ["terminal class", "r", "theta", "wrapped phi", "future k"],
            "doNotCompareUntilAligned": [
                "raw affine parameter normalization",
                "coordinate-time origin",
            ],
            "preliminaryNoncriticalEndpointCap": {
                "relativeR": 1.0e-5,
                "wrappedPhiRad": 1.0e-5,
                "condition": "three-level production convergence must also pass",
            },
        },
    }


def artifact_hashes(paths: Sequence[Path], base: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in paths:
        if path.exists() and path.is_file():
            try:
                key = str(path.relative_to(base))
            except ValueError:
                key = str(path)
            result[key] = sha256_file(path)
    return result


def write_report(metrics: dict[str, Any], path: Path) -> None:
    thin = metrics["thinDiskFixture"]
    geo = metrics["geodesicFixture"]
    gates = metrics["hardGates"]
    lines = [
        "# grtrans External Executable Probe",
        "",
        f"Result: **{metrics['status']}**",
        "",
        "The exact pinned full grtrans executable was built and run. This closes only",
        "the unpolarized 16x16 THINDISK smoke and one selected equatorial-event",
        "subdomain. Project-Gargantua production Metal equality remains false.",
        "",
        "## Reference and build",
        "",
        f"- grtrans commit: `{metrics['reference']['commit']}`",
        f"- base container: `{metrics['container']['baseImage']}`",
        f"- binary SHA-256: `{metrics['build']['binarySha256']}`",
        f"- tracked reference source modified: `{metrics['reference']['trackedSourceModified']}`",
        "- compiler: GNU Fortran 9.4.0; CFITSIO 3.47; Linux/arm64",
        "- legacy ODEPACK argument/rank warnings remain a risk for later volume-transfer tests",
        "",
        "## Executed evidence",
        "",
        f"- THINDISK pixels: `{thin['pixelCount']}`; all finite: `{thin['allFinite']}`",
        f"- positive pixels: `{thin['positivePixels']}`; raw SHA-256: `{thin['rawSha256']}`",
        f"- repeat byte-identical: `{thin['repeatByteIdentical']}`",
        f"- selected ray `(alpha,beta)=({geo['alphaBetaM'][0]}, {geo['alphaBetaM'][1]}) M`",
        f"- equatorial hit `r/M={geo['eventBL']['rM']}`, `phi={geo['eventBL']['phiRad']}`",
        f"- `Lz/E={geo['lzOverE']}`, `Q/E^2={geo['carterQOverE2']}`",
        f"- `k.k={geo['nullResidual']}`; full-image pixel match: `{geo['pixelIntensityMatchesFullImage']}`",
        f"- canonical selected-ray SHA-256: `{geo['canonicalSelectedRaySha256']}`",
        f"- whole `geo_ray.raw` SHA-256 (provenance only): `{geo['geoRawSha256']}`",
        "",
        "## Scope boundary",
        "",
        f"- external grtrans executable executed: `{metrics['claims']['externalGrtransExecutableExecuted']}`",
        f"- production renderer executed: `{metrics['claims']['productionRendererExecuted']}`",
        f"- production Metal ray compared: `{metrics['claims']['productionMetalRayCompared']}`",
        f"- production image/spectrum equality: `{metrics['claims']['projectRendererEquality']}`",
        f"- scientific promotion passed: `{metrics['claims']['scientificPromotionPassed']}`",
        "",
        "## Follow-up production event contract",
        "",
        "Use `commonObserverScreenEventV1` in the metrics. Initialize the production",
        "debug ray from the frozen `E,Lz,Q` and radial/polar signs at the finite",
        "observer, trace past-directed `q=-k`, export invariant histories, and compare",
        "the first equatorial event's `r,theta,wrapped phi,k=-q`. Raw affine parameter",
        "and coordinate time are excluded until both conventions are explicitly aligned.",
        "",
        "## Hard gates",
        "",
    ]
    lines.extend(f"- `{name}`: `{value}`" for name, value in gates.items())
    lines.extend(
        [
            "",
            "This result is `PASS-SCOPED`, not `GEO-2`, `NT-1`, or `RT-0/1` promotion.",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    args = parse_args()
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_known_outputs(out_dir)
    reference_root = (args.reference_root or (out_dir / "reference")).resolve()

    reference = ensure_reference(reference_root)
    fixture_hashes = prepare_reference_files(reference_root, out_dir)
    container = execute_container(args.docker, reference_root, out_dir)

    environment_path = out_dir / "linux_environment.txt"
    packages = parse_packages(environment_path)
    thin = parse_grtrans_raw(out_dir / "thin_min.raw")
    thin_repeat = parse_grtrans_raw(out_dir / "thin_min_repeat.raw")
    geo = parse_grtrans_raw(out_dir / "geo_ray.raw")
    prefix = parse_geodesic_prefix(out_dir / "geodebug_ray89.txt")
    (out_dir / "geodesic_prefix.json").write_text(
        json.dumps(prefix, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    selected_ray = canonical_selected_ray_record(thin, geo, prefix)
    selected_ray_path = out_dir / "selected_ray_record.json"
    selected_ray_path.write_text(
        json.dumps(selected_ray, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    selected_ray_sha256 = sha256_file(selected_ray_path)

    thin_values = [row[0] for row in thin["intensity"]]
    max_index = max(range(len(thin_values)), key=thin_values.__getitem__)
    geo_values = [row[0] for row in geo["intensity"]]
    geo_nonzero = [index for index, value in enumerate(geo_values) if value != 0.0]
    all_finite = all(math.isfinite(value) for value in thin_values)
    thin_summary = {
        "dimensions": [thin["nx"], thin["ny"], thin["nvals"]],
        "pixelCount": thin["nx"] * thin["ny"],
        "frequencyHzFloat32": thin["keys"][2],
        "allFinite": all_finite,
        "positivePixels": sum(value > 0.0 for value in thin_values),
        "zeroPixels": sum(value == 0.0 for value in thin_values),
        "intensityMin": min(thin_values),
        "intensityMax": max(thin_values),
        "intensitySum": math.fsum(thin_values),
        "imagePlaneIntegralINuDAlphaDBeta": math.fsum(thin_values)
        * thin["da"]
        * thin["db"],
        "pixelSpacingM": [thin["da"], thin["db"]],
        "maxPixelOneBased": max_index + 1,
        "maxPixelAlphaBetaM": list(thin["ab"][max_index]),
        "rawBytes": thin["fileBytes"],
        "rawSha256": thin["sha256"],
        "expectedRawSha256": EXPECTED_HASHES["thin_min_raw"],
        "repeatRawSha256": thin_repeat["sha256"],
        "repeatByteIdentical": (out_dir / "thin_min.raw").read_bytes()
        == (out_dir / "thin_min_repeat.raw").read_bytes(),
    }
    prefix["onlyPixel89Nonzero"] = geo_nonzero == [88]
    prefix["pixelIntensityMatchesFullImage"] = geo["intensity"][88] == thin[
        "intensity"
    ][88]
    prefix["geoRawSha256"] = geo["sha256"]
    prefix["wholeGeoRawHashIsHardGate"] = False
    prefix["wholeGeoRawHashScopeWarning"] = (
        "Recorded for provenance only: grtrans leaves the other 255 camera-coordinate "
        "slots unwritten when i1=i2=89, so whole-file equality would gate undefined bytes."
    )
    prefix["canonicalSelectedRayPath"] = str(selected_ray_path)
    prefix["canonicalSelectedRaySha256"] = selected_ray_sha256
    prefix["expectedCanonicalSelectedRaySha256"] = EXPECTED_SELECTED_RAY_SHA256

    package_gates = {
        name: packages.get(name, {}).get("version") == version
        for name, version in EXPECTED_PACKAGES.items()
    }
    hard_gates = {
        "pinnedCommitExact": reference["commit"] == GRTRANS_COMMIT,
        "trackedReferenceSourceClean": not reference["trackedSourceModified"],
        "gitArchiveExact": reference["gitArchiveSha256"]
        == GRTRANS_GIT_ARCHIVE_SHA256,
        "baseContainerDigestAndIdExact": container["baseImage"] == BASE_IMAGE
        and container["baseImageId"] == BASE_IMAGE_ID,
        "toolchainPackagesExact": all(package_gates.values()),
        "fixtureInputHashesExact": all(
            fixture_hashes.get(name) == expected
            for name, expected in EXPECTED_HASHES.items()
            if name in fixture_hashes
        ),
        "fullExecutableBuilt": (reference_root / "grtrans").is_file(),
        "binaryHashExact": sha256_file(reference_root / "grtrans")
        == EXPECTED_HASHES["grtrans_binary"],
        "externalExecutableRan": container["dockerRunExitCode"] == 0,
        "thinDiskIs256Pixels": thin_summary["pixelCount"] == 256,
        "thinDiskAllFinite": thin_summary["allFinite"],
        "thinDiskHasSignal": thin_summary["positivePixels"] > 0,
        "thinDiskRawHashExact": thin_summary["rawSha256"]
        == EXPECTED_HASHES["thin_min_raw"],
        "thinDiskRepeatByteExact": thin_summary["repeatByteIdentical"],
        "singleRayCanonicalHashExact": selected_ray_sha256
        == EXPECTED_SELECTED_RAY_SHA256,
        "singleRayOnlyPixel89": prefix["onlyPixel89Nonzero"],
        "singleRayMatchesFullImagePixel": prefix["pixelIntensityMatchesFullImage"],
        "singleRayNullResidual": abs(prefix["nullResidual"]) <= 1.0e-12,
        "screenConstantsExact": prefix["lzScreenAbsError"] <= 1.0e-12
        and prefix["qScreenAbsError"] <= 1.0e-12,
        "equatorialEventExact": abs(prefix["eventBL"]["rM"] - 3.7421350801672313)
        <= 1.0e-12
        and abs(prefix["eventBL"]["thetaRad"] - 0.5 * math.pi) <= 1.0e-12
        and abs(prefix["eventBL"]["phiRad"] + 3.6743494112834645) <= 1.0e-12,
    }
    scoped_pass = all(hard_gates.values())

    claims = {
        "externalGrtransCodeExecuted": True,
        "externalGrtransFullExecutableBuilt": True,
        "externalGrtransExecutableExecuted": True,
        "externalThindiskImageExecuted": True,
        "externalSelectedGeodesicExecuted": True,
        "productionRendererExecuted": False,
        "productionMetalRayCompared": False,
        "productionRendererImageCompared": False,
        "productionRendererSpectrumCompared": False,
        "projectRendererEquality": False,
        "polarizedTransferCompared": False,
        "volumeTransferCompared": False,
        "commonGrmhdSnapshotCompared": False,
        "scientificPromotionPassed": False,
    }

    project = project_identity()
    metrics: dict[str, Any] = {
        "schema": "grtrans_external_executable_probe_v1",
        "generatedAtUTC": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "PASS-SCOPED" if scoped_pass else "FAIL-RUN",
        "passed": scoped_pass,
        "scope": (
            "Full pinned grtrans executable build; one 16x16 unpolarized THINDISK "
            "image/transfer smoke; one selected direct-image equatorial geodesic event."
        ),
        "project": project,
        "reference": reference,
        "container": container,
        "toolchainPackages": packages,
        "expectedToolchainPackages": EXPECTED_PACKAGES,
        "fixtureHashes": fixture_hashes,
        "build": {
            "binaryPath": str(reference_root / "grtrans"),
            "binarySha256": sha256_file(reference_root / "grtrans"),
            "expectedBinarySha256": EXPECTED_HASHES["grtrans_binary"],
            "buildLogSha256": sha256_file(out_dir / "linux_build.log"),
            "sourcePatchApplied": False,
            "configurationOnlyFiles": sorted(fixture_hashes),
            "legacyOdepackWarningsRemain": True,
        },
        "thinDiskFixture": thin_summary,
        "geodesicFixture": prefix,
        "selectedRayCanonicalRecord": selected_ray,
        "commonObserverScreenEventV1": common_event_contract(prefix),
        "claims": claims,
        "hardGates": hard_gates,
        "packageGates": package_gates,
        "scientificPromotionPassed": False,
        "projectRendererEquality": False,
        "residualRisks": [
            "No Project-Gargantua production Swift/Metal ray or spectrum was executed.",
            "The 16x16 single-frequency THINDISK smoke has no three-level image/spectrum convergence study.",
            "Only the stable 22-value geodebug prefix is consumed; later THINDISK debug plasma slots are undefined.",
            "The full geo_ray.raw hash is provenance-only because 255 unselected camera-coordinate slots are unwritten; selected_ray_record.json is the deterministic hard gate.",
            "Legacy ODEPACK argument/rank warnings are outside this nn(3)=1 surface fixture and block inheritance to volume transfer.",
            "Polarization, Faraday coefficients, full grtrans analytic suites, and common GRMHD data remain untested.",
        ],
    }

    metrics_path = out_dir / "grtrans_external_probe_metrics.json"
    metrics_path.write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    report_path = out_dir / "GRTRANS_EXTERNAL_PROBE_REPORT.md"
    write_report(metrics, report_path)

    artifact_paths = [
        Path(__file__).resolve(),
        reference_root / "grtrans",
        reference_root / "Makefile.top",
        reference_root / "inputs_min.in",
        reference_root / "inputs_geo.in",
        reference_root / "files_min.in",
        reference_root / "files_geo.in",
        out_dir / "container_run.sh",
        out_dir / "apt.log",
        out_dir / "linux_environment.txt",
        out_dir / "linux_build.log",
        out_dir / "linux_binary.txt",
        out_dir / "thin_min.raw",
        out_dir / "thin_min_repeat.raw",
        out_dir / "geo_ray.raw",
        out_dir / "geodebug_ray89.txt",
        out_dir / "geodesic_prefix.json",
        selected_ray_path,
        metrics_path,
        report_path,
    ]
    manifest = {
        "schema": "grtrans_external_executable_probe_manifest_v1",
        "generatedAtUTC": metrics["generatedAtUTC"],
        "status": metrics["status"],
        "referenceCommit": GRTRANS_COMMIT,
        "baseContainerDigest": BASE_IMAGE,
        "artifactSha256": artifact_hashes(artifact_paths, out_dir),
        "metricsSha256": sha256_file(metrics_path),
        "reportSha256": sha256_file(report_path),
        "productionRendererEquality": False,
        "scientificPromotionPassed": False,
    }
    manifest_path = out_dir / "grtrans_external_probe_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    if not args.quiet:
        print(f"grtrans external executable probe: {metrics['status']}")
        print(f"metrics: {metrics_path}")
        print(f"manifest: {manifest_path}")
        print(f"report: {report_path}")
        print("project renderer equality: false")
        print("scientific promotion: false")
    if not scoped_pass:
        failed = [name for name, passed in hard_gates.items() if not passed]
        raise SystemExit("failed scoped gates: " + ", ".join(failed))


if __name__ == "__main__":
    try:
        main()
    except BenchmarkBlocked as exc:
        print(f"grtrans external executable probe blocked: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
